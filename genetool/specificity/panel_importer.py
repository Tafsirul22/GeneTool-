"""Primer Panel Importer and Validator for GeneTool.

Imports existing primer files (CSV, TSV, FASTA, manifests) from GeneTool,
validates nucleotide syntax, pair completeness, duplicate IDs, and provides
template export.
"""

from __future__ import annotations
import collections
import csv
import io
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from genetool.specificity.models import (
    AlleleClass,
    PrimerPair,
    PrimerRecord,
    PrimerRole,
)
from genetool.storage.paths import normalize_long_path

logger = logging.getLogger(__name__)

# Valid IUPAC nucleotide characters
VALID_NUCLEOTIDES = set("ACGTURYKMSWBDHVN")


class PanelValidationResult:
    """Stores parsed primer records, assembled pairs, warnings, and error diagnostics."""

    def __init__(self):
        self.primers: List[PrimerRecord] = []
        self.pairs: List[PrimerPair] = []
        self.warnings: List[str] = []
        self.errors: List[str] = []
        self.duplicate_ids: Set[str] = set()
        self.incomplete_pairs: Set[str] = set()
        self.invalid_sequence_primers: List[str] = []
        self.unresolved_variants: List[str] = []
        self.input_format_detected: str = "Unknown"
        self.total_rows_read: int = 0

    @property
    def is_valid(self) -> bool:
        return len(self.primers) > 0 and len(self.errors) == 0

    def summary_dict(self) -> Dict[str, Any]:
        return {
            "total_primers": len(self.primers),
            "total_pairs": len(self.pairs),
            "format": self.input_format_detected,
            "warnings_count": len(self.warnings),
            "errors_count": len(self.errors),
            "duplicate_ids_count": len(self.duplicate_ids),
            "incomplete_pairs_count": len(self.incomplete_pairs),
            "invalid_seq_count": len(self.invalid_sequence_primers),
        }


class PanelImporter:
    """Imports, parses, normalizes, and validates primer panels from various formats."""

    @staticmethod
    def generate_csv_template() -> str:
        """Returns standard CSV template content for user download."""
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "primer_id",
            "pair_id",
            "gene",
            "variant_id",
            "allele_class",
            "primer_role",
            "sequence",
            "selection_status",
            "expected_chromosome",
            "expected_start",
            "expected_end",
            "expected_product_size",
        ])
        writer.writerow([
            "BRAF_V600E_FWD",
            "BRAF_V600E_pair1",
            "BRAF",
            "BRAF_V600E_1799T_A",
            "MUTANT",
            "FORWARD",
            "GACCCACTCCATCGAGATTTCT",
            "DESIGNED",
            "chr7",
            "140753300",
            "140753321",
            "135",
        ])
        writer.writerow([
            "BRAF_V600E_REV",
            "BRAF_V600E_pair1",
            "BRAF",
            "BRAF_V600E_1799T_A",
            "MUTANT",
            "REVERSE",
            "TGCTTGCTCTGATAGGAAAATGAG",
            "DESIGNED",
            "chr7",
            "140753412",
            "140753435",
            "135",
        ])
        return output.getvalue()

    @classmethod
    def import_file(cls, file_path: Path) -> PanelValidationResult:
        """Auto-detects format and imports primer panel from file."""
        file_path = normalize_long_path(file_path)
        if not file_path.exists():
            res = PanelValidationResult()
            res.errors.append(f"File not found: {file_path}")
            return res

        suffix = file_path.suffix.lower()
        if suffix in (".fasta", ".fa", ".fna"):
            return cls.import_fasta(file_path)
        elif suffix in (".tsv", ".tab"):
            return cls.import_delimited(file_path, delimiter="\t")
        else:
            # Default to CSV or auto-detect delimiter
            return cls.import_delimited(file_path, delimiter=",")

    @classmethod
    def import_fasta(cls, file_path: Path) -> PanelValidationResult:
        """Imports primers from FASTA with support for metadata header tags or -F / -R naming."""
        res = PanelValidationResult()
        res.input_format_detected = "FASTA"

        curr_id = ""
        curr_seq: List[str] = []
        raw_headers: Dict[str, str] = {}

        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                if line.startswith(">"):
                    if curr_id and curr_seq:
                        cls._process_raw_primer(
                            primer_id=curr_id,
                            seq="".join(curr_seq),
                            raw_header=raw_headers.get(curr_id, ""),
                            res=res,
                        )
                    raw_h = line[1:].strip()
                    curr_id = raw_h.split()[0].split("|")[0]
                    raw_headers[curr_id] = raw_h
                    curr_seq = []
                else:
                    curr_seq.append(line)

            if curr_id and curr_seq:
                cls._process_raw_primer(
                    primer_id=curr_id,
                    seq="".join(curr_seq),
                    raw_header=raw_headers.get(curr_id, ""),
                    res=res,
                )

        cls._assemble_and_validate_pairs(res)
        return res

    @classmethod
    def import_delimited(cls, file_path: Path, delimiter: str = ",") -> PanelValidationResult:
        """Imports primers from CSV/TSV table."""
        res = PanelValidationResult()
        res.input_format_detected = "TSV" if delimiter == "\t" else "CSV"

        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            sample = f.read(4096)
            f.seek(0)
            if not sample.strip():
                res.errors.append("Input file is empty.")
                return res

            # Determine dialect. The extension's delimiter wins when the header
            # row uses it: the sniffer can mistake punctuation inside a notes
            # column (";" or ",") for the separator.
            header_line = sample.splitlines()[0] if sample.splitlines() else ""
            if delimiter not in header_line:
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
                    delimiter = dialect.delimiter
                except csv.Error as e:
                    logger.debug("CSV Sniffer fallback to default delimiter for %s: %s", file_path.name, e)

            reader = csv.DictReader(f, delimiter=delimiter)
            if not reader.fieldnames:
                res.errors.append("No header row found in delimited file.")
                return res

            # Normalize column names
            field_map = {fn.strip().lower(): fn for fn in reader.fieldnames}

            # Check if this is a paired file (contains forward_sequence & reverse_sequence)
            is_paired_table = "forward_sequence" in field_map and "reverse_sequence" in field_map

            for row_idx, row in enumerate(reader):
                res.total_rows_read += 1
                if is_paired_table:
                    cls._parse_paired_table_row(row, field_map, row_idx + 1, res)
                else:
                    cls._parse_single_primer_row(row, field_map, row_idx + 1, res)

        cls._assemble_and_validate_pairs(res)
        return res

    @classmethod
    def _parse_paired_table_row(
        cls,
        row: Dict[str, str],
        field_map: Dict[str, str],
        row_num: int,
        res: PanelValidationResult,
    ) -> None:
        """Parses a row from GeneTool's primer_pairs.csv containing both forward and reverse oligos."""
        get_val = lambda key: row.get(field_map.get(key, ""), "").strip()

        pair_id = get_val("pair_id") or f"pair_{row_num}"
        gene = get_val("gene")
        variant_id = get_val("variant_id")
        allele_class = get_val("allele_class") or get_val("pair_type") or "CONVENTIONAL"

        fwd_seq = get_val("forward_sequence")
        rev_seq = get_val("reverse_sequence")

        expected_size = None
        for sz_col in ("product_size", "expected_product_size", "amplicon_size"):
            if get_val(sz_col):
                try:
                    expected_size = int(float(get_val(sz_col)))
                    break
                except ValueError:
                    pass

        fwd_tm = None
        for tm_col in ("forward_tm", "fwd_tm"):
            if get_val(tm_col):
                try:
                    fwd_tm = float(get_val(tm_col))
                    break
                except ValueError:
                    pass

        rev_tm = None
        for tm_col in ("reverse_tm", "rev_tm"):
            if get_val(tm_col):
                try:
                    rev_tm = float(get_val(tm_col))
                    break
                except ValueError:
                    pass

        expected_chr = get_val("expected_chromosome") or get_val("chr") or get_val("chromosome")
        expected_start = None
        if get_val("expected_start"):
            try:
                expected_start = int(get_val("expected_start"))
            except ValueError:
                pass

        expected_end = None
        if get_val("expected_end"):
            try:
                expected_end = int(get_val("expected_end"))
            except ValueError:
                pass

        # Create Forward Primer
        fwd_id = f"{pair_id}_FWD"
        p_fwd = PrimerRecord(
            primer_id=fwd_id,
            sequence=fwd_seq,
            primer_role=PrimerRole.FORWARD,
            pair_id=pair_id,
            gene=gene,
            variant_id=variant_id,
            allele_class=allele_class,
            expected_chromosome=expected_chr,
            expected_start=expected_start,
            expected_end=expected_end,
            tm=fwd_tm,
            raw_metadata=row,
        )

        # Create Reverse Primer
        rev_id = f"{pair_id}_REV"
        p_rev = PrimerRecord(
            primer_id=rev_id,
            sequence=rev_seq,
            primer_role=PrimerRole.REVERSE,
            pair_id=pair_id,
            gene=gene,
            variant_id=variant_id,
            allele_class=allele_class,
            expected_chromosome=expected_chr,
            expected_start=expected_start,
            expected_end=expected_end,
            tm=rev_tm,
            raw_metadata=row,
        )

        cls._validate_and_add_primer(p_fwd, res)
        cls._validate_and_add_primer(p_rev, res)

    @classmethod
    def _parse_single_primer_row(
        cls,
        row: Dict[str, str],
        field_map: Dict[str, str],
        row_num: int,
        res: PanelValidationResult,
    ) -> None:
        """Parses a row representing a single primer oligo."""
        get_val = lambda key: row.get(field_map.get(key, ""), "").strip()

        primer_id = get_val("primer_id") or get_val("id") or get_val("name") or f"primer_{row_num}"
        seq = get_val("sequence") or get_val("seq") or get_val("primer_seq")
        pair_id = get_val("pair_id") or get_val("pair") or ""
        gene = get_val("gene")
        variant_id = get_val("variant_id") or get_val("variant")
        allele_class = get_val("allele_class") or get_val("allele") or "CONVENTIONAL"

        role_str = get_val("primer_role") or get_val("role") or get_val("direction") or "FORWARD"
        expected_chr = get_val("expected_chromosome") or get_val("chr") or get_val("chromosome")

        expected_start = None
        if get_val("expected_start") or get_val("start"):
            try:
                expected_start = int(get_val("expected_start") or get_val("start"))
            except ValueError:
                pass

        expected_end = None
        if get_val("expected_end") or get_val("end"):
            try:
                expected_end = int(get_val("expected_end") or get_val("end"))
            except ValueError:
                pass

        tm_val = None
        if get_val("tm"):
            try:
                tm_val = float(get_val("tm"))
            except ValueError:
                pass

        p = PrimerRecord(
            primer_id=primer_id,
            sequence=seq,
            primer_role=PrimerRole.FORWARD if "REV" not in role_str.upper() else PrimerRole.REVERSE,
            pair_id=pair_id,
            gene=gene,
            variant_id=variant_id,
            allele_class=allele_class,
            expected_chromosome=expected_chr,
            expected_start=expected_start,
            expected_end=expected_end,
            tm=tm_val,
            raw_metadata=row,
        )
        cls._validate_and_add_primer(p, res)

    @classmethod
    def _process_raw_primer(
        cls,
        primer_id: str,
        seq: str,
        raw_header: str,
        res: PanelValidationResult,
    ) -> None:
        """Extracts attributes from FASTA headers or ID suffixes."""
        # Detect role from name suffix (e.g. -F, -R, _FWD, _REV)
        role = PrimerRole.FORWARD
        clean_id = primer_id
        pair_id = primer_id

        if primer_id.endswith(("-F", "_F", "_fwd", "_FWD")):
            role = PrimerRole.FORWARD
            pair_id = re.sub(r"(-F|_F|_fwd|_FWD)$", "", primer_id)
        elif primer_id.endswith(("-R", "_R", "_rev", "_REV")):
            role = PrimerRole.REVERSE
            pair_id = re.sub(r"(-R|_R|_rev|_REV)$", "", primer_id)

        # Parse bracket tags if present (e.g. [gene=KRAS] [pair=pair1])
        gene = ""
        m_gene = re.search(r"gene=([A-Za-z0-9_-]+)", raw_header, re.IGNORECASE)
        if m_gene:
            gene = m_gene.group(1)

        p = PrimerRecord(
            primer_id=clean_id,
            sequence=seq,
            primer_role=role,
            pair_id=pair_id,
            gene=gene,
            raw_metadata={"raw_header": raw_header},
        )
        cls._validate_and_add_primer(p, res)

    @classmethod
    def _validate_and_add_primer(cls, primer: PrimerRecord, res: PanelValidationResult) -> None:
        """Validates primer attributes and records duplicates / errors."""
        # Duplicate ID check
        if any(p.primer_id == primer.primer_id for p in res.primers):
            res.duplicate_ids.add(primer.primer_id)
            res.warnings.append(f"Duplicate primer ID detected: '{primer.primer_id}'. Subsequent occurrence skipped.")
            return

        # Sequence content validation
        if not primer.sequence:
            res.errors.append(f"Primer '{primer.primer_id}' has an empty sequence.")
            res.invalid_sequence_primers.append(primer.primer_id)
            return

        invalid_chars = set(primer.sequence) - VALID_NUCLEOTIDES
        if invalid_chars:
            res.errors.append(
                f"Primer '{primer.primer_id}' contains invalid nucleotide characters: {sorted(list(invalid_chars))}"
            )
            res.invalid_sequence_primers.append(primer.primer_id)
            return

        # Length validation
        if primer.length < 12 or primer.length > 40:
            res.warnings.append(
                f"Primer '{primer.primer_id}' length is {primer.length} bp (typical PCR primers are 18-30 bp)."
            )

        # Flag unresolved variant if no variant ID or coordinates provided
        if not primer.variant_id and not primer.gene:
            res.unresolved_variants.append(primer.primer_id)

        res.primers.append(primer)

    @classmethod
    def _assemble_and_validate_pairs(cls, res: PanelValidationResult) -> None:
        """Groups forward and reverse primers into PCR assays and flags incomplete pairs."""
        by_pair: Dict[str, Dict[PrimerRole, PrimerRecord]] = collections.defaultdict(dict)

        for p in res.primers:
            p_id = p.pair_id or p.primer_id
            by_pair[p_id][p.primer_role] = p

        for pair_id, p_dict in by_pair.items():
            fwd = p_dict.get(PrimerRole.FORWARD)
            rev = p_dict.get(PrimerRole.REVERSE)

            if fwd and rev:
                pair = PrimerPair(
                    pair_id=pair_id,
                    forward_primer=fwd,
                    reverse_primer=rev,
                    gene=fwd.gene or rev.gene,
                    variant_id=fwd.variant_id or rev.variant_id,
                    allele_class=fwd.allele_class or rev.allele_class,
                    expected_chromosome=fwd.expected_chromosome or rev.expected_chromosome,
                    expected_start=fwd.expected_start or rev.expected_start,
                    expected_end=fwd.expected_end or rev.expected_end,
                )
                res.pairs.append(pair)
            else:
                res.incomplete_pairs.add(pair_id)
                missing = "REVERSE" if not rev else "FORWARD"
                res.warnings.append(f"Pair '{pair_id}' is incomplete (missing {missing} primer).")
