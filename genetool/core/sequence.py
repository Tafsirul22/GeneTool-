"""Basic sequence operations, IUPAC validation, reverse complement, codon usage, and composition."""

from __future__ import annotations
from typing import Dict, List, Tuple
from genetool.core.models import MoleculeType

# IUPAC DNA degenerate complement map
DNA_COMPLEMENT = {
    "A": "T", "T": "A", "G": "C", "C": "G",
    "U": "A", "R": "Y", "Y": "R", "S": "S",
    "W": "W", "K": "M", "M": "K", "B": "V",
    "D": "H", "H": "D", "V": "B", "N": "N",
    "-": "-", ".": ".",
    # Lowercase
    "a": "t", "t": "a", "g": "c", "c": "g",
    "u": "a", "r": "y", "y": "r", "s": "s",
    "w": "w", "k": "m", "m": "k", "b": "v",
    "d": "h", "h": "d", "v": "b", "n": "n",
}

# IUPAC RNA degenerate complement map
RNA_COMPLEMENT = {
    "A": "U", "U": "A", "G": "C", "C": "G",
    "T": "A", "R": "Y", "Y": "R", "S": "S",
    "W": "W", "K": "M", "M": "K", "B": "V",
    "D": "H", "H": "D", "V": "B", "N": "N",
    "-": "-", ".": ".",
    # Lowercase
    "a": "u", "u": "a", "g": "c", "c": "g",
    "t": "a", "r": "y", "y": "r", "s": "s",
    "w": "w", "k": "m", "m": "k", "b": "v",
    "d": "h", "h": "d", "v": "b", "n": "n",
}

VALID_DNA_CHARS = set("ATGCRYWSKMDVHBNatgcrywskmdvhbn-.")
VALID_RNA_CHARS = set("AUGCRYWSKMDVHBNaugcrywskmdvhbn-.")
VALID_PROTEIN_CHARS = set("ACDEFGHIKLMNPQRSTVWYUBZXJ*acdefghiklmnpqrstvwyubzxj-.")


def reverse_complement(sequence: str, is_rna: bool = False) -> str:
    """Computes the reverse complement of a nucleotide sequence using full IUPAC rules."""
    cmap = RNA_COMPLEMENT if is_rna else DNA_COMPLEMENT
    rev = reversed(sequence)
    return "".join(cmap.get(b, b) for b in rev)


def dna_to_rna(sequence: str) -> str:
    """Converts thymine (T/t) to uracil (U/u)."""
    return sequence.replace("T", "U").replace("t", "u")


def rna_to_dna(sequence: str) -> str:
    """Converts uracil (U/u) to thymine (T/t)."""
    return sequence.replace("U", "T").replace("u", "t")


def gc_content(sequence: str) -> float:
    """Calculates GC percentage (0.0 to 100.0). Returns 0.0 for empty sequences."""
    if not sequence:
        return 0.0
    seq_upper = sequence.upper()
    gc_count = seq_upper.count("G") + seq_upper.count("C") + seq_upper.count("S")
    total_valid = sum(1 for b in seq_upper if b in "ATGCRYWSKMDVHBUN")
    if total_valid == 0:
        return 0.0
    return round((gc_count / total_valid) * 100.0, 2)


def codon_usage(cds_sequence: str) -> Dict[str, int]:
    """Counts frequencies of each 3-letter codon across a CDS nucleotide sequence."""
    seq_upper = cds_sequence.upper().replace("U", "T")
    counts: Dict[str, int] = {}
    for i in range(0, len(seq_upper) - 2, 3):
        codon = seq_upper[i:i + 3]
        if len(codon) == 3:
            counts[codon] = counts.get(codon, 0) + 1
    return counts


def amino_acid_composition(protein_sequence: str) -> Dict[str, float]:
    """Calculates the percentage of each amino acid in a protein sequence."""
    if not protein_sequence:
        return {}
    seq_upper = protein_sequence.upper()
    total = len(seq_upper)
    comp: Dict[str, float] = {}
    for aa in sorted(set(seq_upper)):
        count = seq_upper.count(aa)
        comp[aa] = round((count / total) * 100.0, 2)
    return comp


def validate_iupac(sequence: str, molecule_type: MoleculeType) -> Tuple[bool, List[str]]:
    """Validates sequence against standard IUPAC alphabet.
    Returns (is_valid, list_of_warning_messages).
    """
    if not sequence:
        return True, []

    warnings: List[str] = []
    if molecule_type == MoleculeType.PROTEIN:
        invalid = set(sequence) - VALID_PROTEIN_CHARS
        if invalid:
            warnings.append(f"Invalid amino acid characters found: {sorted(invalid)}")
    elif molecule_type == MoleculeType.RNA:
        invalid = set(sequence) - VALID_RNA_CHARS
        if invalid:
            warnings.append(f"Invalid RNA characters found: {sorted(invalid)}")
        if "T" in sequence.upper():
            warnings.append("Thymine (T) found in designated RNA sequence.")
    else:  # DNA or default
        invalid = set(sequence) - VALID_DNA_CHARS
        if invalid:
            warnings.append(f"Invalid DNA characters found: {sorted(invalid)}")
        if "U" in sequence.upper():
            warnings.append("Uracil (U) found in designated DNA sequence.")

    return len(warnings) == 0, warnings


def are_sequences_identical(seq1: str, seq2: str) -> bool:
    """Checks whether two sequences are identical ignoring case and whitespace."""
    s1 = "".join(seq1.split()).upper()
    s2 = "".join(seq2.split()).upper()
    return s1 == s2


def extract_subsequence(
    sequence: str,
    start: int,
    end: int,
    strand: int = 1,
    is_circular: bool = False,
    is_rna: bool = False
) -> str:
    """Extracts a slice from sequence using 0-based half-open coordinates [start, end).
    Handles circular origin spanning when start > end and is_circular is True.
    Applies reverse complement if strand == -1.
    """
    seq_len = len(sequence)
    if seq_len == 0:
        return ""

    if is_circular and start > end:
        # Origin-spanning slice: [start, seq_len) + [0, end)
        sub = sequence[start:seq_len] + sequence[0:end]
    else:
        # Standard contiguous slice clamped to sequence bounds
        clamped_start = max(0, min(start, seq_len))
        clamped_end = max(clamped_start, min(end, seq_len))
        sub = sequence[clamped_start:clamped_end]

    if strand == -1:
        return reverse_complement(sub, is_rna=is_rna)
    return sub
