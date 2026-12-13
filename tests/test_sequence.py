"""Unit tests for sequence operations and IUPAC validation."""

import pytest
from genetool.core.models import MoleculeType
from genetool.core.sequence import (
    amino_acid_composition,
    are_sequences_identical,
    codon_usage,
    dna_to_rna,
    extract_subsequence,
    gc_content,
    reverse_complement,
    rna_to_dna,
    validate_iupac,
)


class TestSequenceOps:

    def test_reverse_complement_standard(self):
        assert reverse_complement("ATGC") == "GCAT"
        assert reverse_complement("AATTGGCC") == "GGCCAATT"

    def test_reverse_complement_iupac_degenerate(self):
        # R->Y, Y->R, W->W, S->S, K->M, M->K, D->H, V->B, H->D, B->V, N->N in reverse order
        assert reverse_complement("RYWSKMDVHBN") == "NVDBHKMSWRY"

    def test_reverse_complement_rna(self):
        assert reverse_complement("AUGC", is_rna=True) == "GCAU"

    def test_dna_to_rna_and_back(self):
        dna = "ATGCTAGCTA"
        rna = dna_to_rna(dna)
        assert rna == "AUGCUAGCUA"
        assert rna_to_dna(rna) == dna

    def test_gc_content(self):
        assert gc_content("") == 0.0
        assert gc_content("AAAA") == 0.0
        assert gc_content("GGCC") == 100.0
        assert gc_content("ATGC") == 50.0

    def test_codon_usage(self):
        cds = "ATGGCCGGTTAA"
        counts = codon_usage(cds)
        assert counts.get("ATG") == 1
        assert counts.get("GCC") == 1
        assert counts.get("GGT") == 1
        assert counts.get("TAA") == 1

    def test_amino_acid_composition(self):
        prot = "MEEP"
        comp = amino_acid_composition(prot)
        assert comp.get("M") == 25.0
        assert comp.get("E") == 50.0
        assert comp.get("P") == 25.0

    def test_validate_iupac(self):
        valid, warns = validate_iupac("ATGCAGTCG", MoleculeType.DNA)
        assert valid and len(warns) == 0

        valid2, warns2 = validate_iupac("AUGCAGUCG", MoleculeType.RNA)
        assert valid2 and len(warns2) == 0

        # DNA with invalid char 'Z'
        valid3, warns3 = validate_iupac("ATGCZ", MoleculeType.DNA)
        assert not valid3
        assert any("Invalid" in w for w in warns3)

    def test_extract_subsequence_circular(self):
        # Sequence of length 10: "0123456789"
        seq = "0123456789"
        # Normal slice [2, 5) -> "234"
        assert extract_subsequence(seq, 2, 5) == "234"
        # Origin-spanning circular slice [8, 3) -> [8, 10) + [0, 3) = "89012"
        sub_circ = extract_subsequence(seq, 8, 3, is_circular=True)
        assert sub_circ == "89012"
