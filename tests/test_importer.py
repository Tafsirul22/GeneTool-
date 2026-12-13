"""Unit tests for Accession list importer."""

import pytest
from genetool.core.importer import AccessionImporter
from genetool.core.models import ErrorCode, JobStatus, TargetChoice


class TestAccessionImporter:

    def test_plain_text_with_blanks_and_comments(self):
        text = """
        # Comment at top
        NM_000546.6

        # Another comment
        NP_000537.3
        P01308
        """
        res = AccessionImporter.parse_text_or_file(text)
        assert res.valid_count == 3
        assert len(res.items) == 3
        assert res.items[0].cleaned_accession == "NM_000546.6"
        assert res.items[1].cleaned_accession == "NP_000537.3"
        assert res.items[2].cleaned_accession == "P01308"

    def test_utf8_bom_handling(self):
        bom_text = "\ufeffNM_000546.6\nNP_000537.3"
        res = AccessionImporter.parse_text_or_file(bom_text)
        assert res.valid_count == 2
        assert res.items[0].cleaned_accession == "NM_000546.6"

    def test_deduplication_toggle(self):
        text = "NM_000546.6\nNM_000546.6\nNP_000537.3"
        # Deduplication enabled
        res_dedup = AccessionImporter.parse_text_or_file(text, remove_duplicates=True)
        assert len(res_dedup.items) == 2
        assert res_dedup.duplicates_found == 1

        # Deduplication disabled
        res_keep = AccessionImporter.parse_text_or_file(text, remove_duplicates=False)
        assert len(res_keep.items) == 3
        assert res_keep.duplicates_found == 1

    def test_malformed_tokens_flagged_individually(self):
        text = "NM_000546.6\nINVALID_TOKEN_XYZ!!!\nNP_000537.3"
        res = AccessionImporter.parse_text_or_file(text)
        assert len(res.items) == 3
        assert res.valid_count == 2
        assert res.invalid_count == 1
        assert res.items[1].status == JobStatus.FAILED
        assert res.items[1].error_code == ErrorCode.MALFORMED
        # Verify batch continues without aborting
        assert res.items[2].status == JobStatus.PENDING

    def test_csv_delimiter_and_column_detection(self):
        csv_text = "Accession,Organism,Notes\nNM_000546.6,Human,TP53\nNP_000537.3,Human,p53"
        res = AccessionImporter.parse_text_or_file(csv_text, filename="test.csv")
        assert len(res.items) == 2
        assert res.items[0].cleaned_accession == "NM_000546.6"
        assert res.items[1].cleaned_accession == "NP_000537.3"

    def test_semicolon_csv(self):
        csv_text = "ID;Description\nNM_000546.6;TP53\nNP_000537.3;p53"
        res = AccessionImporter.parse_text_or_file(csv_text, filename="test.csv")
        assert len(res.items) == 2
        assert res.items[0].cleaned_accession == "NM_000546.6"
