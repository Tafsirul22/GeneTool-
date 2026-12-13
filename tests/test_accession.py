"""Unit and property tests for table-driven accession classifier."""

import pytest
from hypothesis import given, strategies as st
from genetool.core.accession import AccessionClassifier
from genetool.core.models import AccessionClass, MoleculeType


class TestAccessionClassifier:

    def test_refseq_mrna(self):
        res = AccessionClassifier.classify("NM_000546.6")
        assert res.is_valid
        assert res.accession == "NM_000546"
        assert res.version == "6"
        assert res.accession_class == AccessionClass.REFSEQ_MRNA
        assert res.molecule_type == MoleculeType.RNA
        assert res.confidence >= 0.95

    def test_refseq_genomic(self):
        res = AccessionClassifier.classify("NC_045512.2")
        assert res.is_valid
        assert res.accession == "NC_045512"
        assert res.version == "2"
        assert res.accession_class == AccessionClass.REFSEQ_GENOMIC
        assert res.molecule_type == MoleculeType.DNA

    def test_refseq_protein(self):
        res = AccessionClassifier.classify("NP_000537.3")
        assert res.is_valid
        assert res.accession == "NP_000537"
        assert res.version == "3"
        assert res.accession_class == AccessionClass.REFSEQ_PROTEIN
        assert res.molecule_type == MoleculeType.PROTEIN

    def test_uniprot_6char(self):
        res = AccessionClassifier.classify("P01308")
        assert res.is_valid
        assert res.accession == "P01308"
        assert res.accession_class == AccessionClass.UNIPROT_PROTEIN
        assert res.molecule_type == MoleculeType.PROTEIN

    def test_uniprot_isoform(self):
        res = AccessionClassifier.classify("P01308-1")
        assert res.is_valid
        assert res.accession == "P01308"
        assert res.version == "1"
        assert res.accession_class == AccessionClass.UNIPROT_PROTEIN

    def test_genbank_nucleotide(self):
        res = AccessionClassifier.classify("U12345.1")
        assert res.is_valid
        assert res.accession == "U12345"
        assert res.version == "1"
        assert res.accession_class == AccessionClass.GENBANK_NUCLEOTIDE
        assert res.molecule_type == MoleculeType.DNA

    def test_legacy_gi_rejection(self):
        res = AccessionClassifier.classify("1234567")
        assert not res.is_valid
        assert res.accession_class == AccessionClass.GI_OBSOLETE
        assert "retired" in res.rejection_reason.lower()

    def test_malformed_token(self):
        res = AccessionClassifier.classify("!@#$%^&*")
        assert not res.is_valid
        assert res.accession_class == AccessionClass.UNKNOWN
        assert res.rejection_reason is not None

    @given(st.text())
    def test_hypothesis_never_crashes(self, s: str):
        """Property test: Classifier must never crash on arbitrary unicode input."""
        res = AccessionClassifier.classify(s)
        assert res is not None
        assert isinstance(res.is_valid, bool)
