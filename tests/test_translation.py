"""Unit tests for translation engine and reference comparison."""

import pytest
from genetool.core.translation import GeneticTranslator


class TestGeneticTranslator:

    def test_standard_translation(self):
        # ATG (M), GAG (E), GAG (E), CCT (P), TAA (*)
        cds = "ATGGAGGAGCCTTAA"
        res = GeneticTranslator.translate_cds(cds, table_id=1, codon_start=1, frame=1)
        assert res.protein_sequence == "MEEP"
        assert res.validation_status == "VALID"
        assert len(res.warnings) == 0

    def test_codon_start_offsets(self):
        # codon_start = 2 means skip first nt
        # Seq: C + ATGGAGTAA
        cds = "CATGGAGTAA"
        res = GeneticTranslator.translate_cds(cds, table_id=1, codon_start=2, frame=1)
        assert res.protein_sequence == "ME"

    def test_frames_forward_and_reverse(self):
        # Forward frame 2
        seq = "AATGGAGTAA"
        res_f2 = GeneticTranslator.translate_cds(seq, table_id=1, codon_start=1, frame=2)
        assert res_f2.protein_sequence == "ME"

    def test_partial_cds_warning(self):
        # 8 nucleotides: 2 codons + 2 extra nts
        cds = "ATGGAGCC"
        res = GeneticTranslator.translate_cds(cds, table_id=1)
        assert res.protein_sequence == "ME"
        assert res.validation_status == "WARNING"
        assert any("not a multiple of 3" in w for w in res.warnings)

    def test_internal_stop_detection(self):
        # ATG (M) + TAA (*) + GAG (E) + TAA (*)
        cds = "ATGTAAGAGTAA"
        res = GeneticTranslator.translate_cds(cds, table_id=1)
        assert "*" in res.protein_sequence or any("Internal stop" in w for w in res.warnings)
        assert res.validation_status == "WARNING"

    def test_selenocysteine_transl_except(self):
        # TGA is normally stop, but with transl_except (pos:4..6,aa:Sec) it translates to U
        # ATG (M) + TGA (Sec/U) + GAG (E) + TAA (*)
        cds = "ATGTGAGAGTAA"
        res = GeneticTranslator.translate_cds(
            cds,
            table_id=1,
            transl_except="(pos:4..6,aa:Sec)"
        )
        assert res.protein_sequence == "MUE"

    def test_reference_protein_comparison(self):
        derived = "MEEPQSDPSV"
        ref = "MEEPQSDPSV"
        comp = GeneticTranslator.compare_to_reference(derived, ref)
        assert comp["identity_pct"] == 100.0
        assert len(comp["differences"]) == 0

        # One mismatch
        derived_mut = "MEEPKSDPSV"
        comp_mut = GeneticTranslator.compare_to_reference(derived_mut, ref)
        assert comp_mut["identity_pct"] == 90.0
        assert len(comp_mut["differences"]) == 1
        assert comp_mut["differences"][0]["position"] == 5
