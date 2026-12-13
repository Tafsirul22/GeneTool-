"""Genetic code translation engine with codon_start, transl_table, transl_except, and reference comparison."""

from __future__ import annotations
import re
from typing import Any, Dict, List, Optional, Tuple
from Bio.Data import CodonTable
from genetool.core.models import DerivationRecord, Feature
from genetool.core.sequence import reverse_complement


class TranslationError(Exception):
    pass


class TranslationResult:
    def __init__(
        self,
        protein_sequence: str,
        warnings: List[str],
        validation_status: str,
        reference_comparison: Optional[Dict[str, Any]] = None,
        frame: int = 1,
        codon_start: int = 1,
        transl_table: int = 1,
    ):
        self.protein_sequence = protein_sequence
        self.warnings = warnings
        self.validation_status = validation_status
        self.reference_comparison = reference_comparison
        self.frame = frame
        self.codon_start = codon_start
        self.transl_table = transl_table


class GeneticTranslator:
    """Translates nucleotide sequences to protein sequences adhering strictly to NCBI genetic codes."""

    @classmethod
    def get_codon_table(cls, table_id: int = 1) -> CodonTable.NCBICodonTableDNA:
        try:
            return CodonTable.unambiguous_dna_by_id[table_id]
        except KeyError:
            # Fall back to standard table 1
            return CodonTable.unambiguous_dna_by_id[1]

    @classmethod
    def translate_cds(
        cls,
        nucleotide_seq: str,
        table_id: int = 1,
        codon_start: int = 1,
        frame: int = 1,
        strip_trailing_stop: bool = True,
        alternative_start_to_met: bool = True,
        transl_except: Optional[str] = None,
        reference_protein: Optional[str] = None
    ) -> TranslationResult:
        """Translates a CDS nucleotide sequence according to specified parameters.
        - nucleotide_seq: Cleaned nucleotide string (DNA or RNA)
        - table_id: NCBI genetic code table (default 1: Standard)
        - codon_start: 1, 2, or 3 (specifies reading frame offset 0, 1, or 2)
        - frame: +1, +2, +3, -1, -2, -3
        - strip_trailing_stop: If True, removes trailing '*'
        - alternative_start_to_met: If True, translates valid initiation codon at pos 0 as 'M'
        - transl_except: NCBI qualifier string, e.g. '(pos:123..125,aa:Sec)' or '(pos:123,aa:U)'
        - reference_protein: Database-annotated /translation sequence for identity comparison
        """
        warnings: List[str] = []
        validation_status = "VALID"

        seq_clean = nucleotide_seq.upper().replace("U", "T").replace(" ", "").replace("\n", "")
        if not seq_clean:
            return TranslationResult(
                protein_sequence="",
                warnings=["Empty nucleotide sequence provided for translation."],
                validation_status="INVALID",
                frame=frame,
                codon_start=codon_start,
                transl_table=table_id
            )

        # Handle reverse strand frames (-1, -2, -3)
        if frame < 0:
            seq_clean = reverse_complement(seq_clean)
            offset = abs(frame) - 1
        else:
            # Frame 1..3 with codon_start (1..3)
            # codon_start 1 -> 0 offset, 2 -> 1 offset, 3 -> 2 offset
            offset = (codon_start - 1) + (abs(frame) - 1)

        if offset >= len(seq_clean):
            return TranslationResult(
                protein_sequence="",
                warnings=[f"Offset {offset} (from frame {frame}, codon_start {codon_start}) exceeds sequence length {len(seq_clean)}."],
                validation_status="INVALID",
                frame=frame,
                codon_start=codon_start,
                transl_table=table_id
            )

        working_seq = seq_clean[offset:]

        # Validate length multiple of 3
        remainder = len(working_seq) % 3
        if remainder != 0:
            warnings.append(
                f"CDS length ({len(working_seq)} nt) after offset {offset} is not a multiple of 3 "
                f"(trailing {remainder} nt ignored as partial codon)."
            )
            validation_status = "WARNING"
            working_seq = working_seq[:-remainder]

        table = cls.get_codon_table(table_id)
        forward_table = table.forward_table
        stop_codons = set(table.stop_codons)
        start_codons = set(table.start_codons)

        # Parse transl_except if present (e.g. (pos:123..125,aa:Sec))
        except_positions: Dict[int, str] = {}
        if transl_except:
            m = re.search(r"pos:(\d+)(?:\.\.(\d+))?,\s*aa:([A-Za-z]+)", transl_except)
            if m:
                p_start = int(m.group(1)) - 1  # 1-based to 0-based
                aa_code = m.group(3).upper()
                # Map Sec to U
                aa_char = "U" if aa_code in ("SEC", "U") else aa_code[0]
                codon_idx = (p_start - offset) // 3
                if codon_idx >= 0:
                    except_positions[codon_idx] = aa_char

        amino_acids: List[str] = []
        num_codons = len(working_seq) // 3

        for i in range(num_codons):
            codon = working_seq[i * 3:(i * 3) + 3]
            # Check transl_except
            if i in except_positions:
                amino_acids.append(except_positions[i])
                continue

            # First codon alternative start handling
            if i == 0 and alternative_start_to_met and codon in start_codons:
                amino_acids.append("M")
                continue

            if codon in forward_table:
                amino_acids.append(forward_table[codon])
            elif codon in stop_codons:
                amino_acids.append("*")
            else:
                # Ambiguous or unknown codon
                # Simple degenerate check
                aa = cls._translate_ambiguous_codon(codon, forward_table, stop_codons)
                amino_acids.append(aa)
                if aa == "X":
                    warnings.append(f"Ambiguous codon '{codon}' at codon position {i + 1} translated to 'X'.")
                    if validation_status == "VALID":
                        validation_status = "WARNING"

        protein = "".join(amino_acids)

        # Check for internal stop codons
        if "*" in protein:
            stop_indices = [idx for idx, ch in enumerate(protein) if ch == "*"]
            # If stop is only at the very end
            if stop_indices == [len(protein) - 1]:
                if strip_trailing_stop:
                    protein = protein[:-1]
            else:
                # Internal stops exist
                internal_stops = [idx + 1 for idx in stop_indices if idx < len(protein) - 1]
                if internal_stops:
                    warnings.append(
                        f"Internal stop codon(s) detected at residue position(s): {internal_stops}. "
                        "May indicate pseudogene, alternative reading frame, or sequencing error."
                    )
                    validation_status = "WARNING"
                if strip_trailing_stop and protein.endswith("*"):
                    protein = protein[:-1]

        # Compare with reference protein if provided
        ref_comp = None
        if reference_protein:
            ref_clean = reference_protein.strip().upper().rstrip("*")
            ref_comp = cls.compare_to_reference(protein, ref_clean)
            if ref_comp["identity_pct"] < 100.0:
                warnings.append(
                    f"Translated protein differs from reference protein ({ref_comp['identity_pct']}% identity, "
                    f"{len(ref_comp['differences'])} mismatches)."
                )

        return TranslationResult(
            protein_sequence=protein,
            warnings=warnings,
            validation_status=validation_status,
            reference_comparison=ref_comp,
            frame=frame,
            codon_start=codon_start,
            transl_table=table_id
        )

    @classmethod
    def _translate_ambiguous_codon(
        cls,
        codon: str,
        forward_table: Dict[str, str],
        stop_codons: set
    ) -> str:
        """Translates degenerate codons where all combinations yield the same amino acid."""
        iupac_map = {
            "R": ["A", "G"], "Y": ["C", "T"], "S": ["C", "G"], "W": ["A", "T"],
            "K": ["G", "T"], "M": ["A", "C"], "B": ["C", "G", "T"], "D": ["A", "G", "T"],
            "H": ["A", "C", "T"], "V": ["A", "C", "G"], "N": ["A", "C", "G", "T"]
        }
        possibilities = [""]
        for base in codon:
            options = iupac_map.get(base, [base])
            new_poss = []
            for p in possibilities:
                for opt in options:
                    new_poss.append(p + opt)
            possibilities = new_poss

        aas = set()
        for p in possibilities:
            if p in forward_table:
                aas.add(forward_table[p])
            elif p in stop_codons:
                aas.add("*")
            else:
                return "X"

        if len(aas) == 1:
            return next(iter(aas))
        return "X"

    @classmethod
    def compare_to_reference(cls, derived: str, reference: str) -> Dict[str, Any]:
        """Compares derived protein to reference protein, computing % identity and mismatch list."""
        max_len = max(len(derived), len(reference))
        if max_len == 0:
            return {"identity_pct": 100.0, "differences": [], "length_difference": 0}

        min_len = min(len(derived), len(reference))
        matches = 0
        differences = []

        for i in range(min_len):
            d_char = derived[i]
            r_char = reference[i]
            if d_char == r_char:
                matches += 1
            else:
                differences.append({
                    "position": i + 1,
                    "derived": d_char,
                    "reference": r_char
                })

        # Length mismatch
        len_diff = len(derived) - len(reference)
        if len_diff != 0:
            differences.append({
                "position": min_len + 1,
                "derived": f"Length {len(derived)}",
                "reference": f"Length {len(reference)}"
            })

        identity_pct = round((matches / max_len) * 100.0, 2)
        return {
            "identity_pct": identity_pct,
            "differences": differences,
            "length_difference": len_diff,
            "derived_length": len(derived),
            "reference_length": len(reference)
        }
