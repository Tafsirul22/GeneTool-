"""Unit tests for FASTA, GenBank, and GFF3/GTF parsers."""

from pathlib import Path
import pytest
from genetool.core.models import LocationSpan
from genetool.core.parsers import FastaParser, GenBankParser, GffParser


class TestParsers:

    def test_fasta_round_trip(self):
        fasta_str = ">TEST_01 Description of record\nATGCTAGCTA\nGGCCAATT\n"
        records = FastaParser.parse_string(fasta_str)
        assert len(records) == 1
        assert records[0].accession == "TEST_01"
        assert records[0].sequence == "ATGCTAGCTAGGCCAATT"

        formatted = FastaParser.format_record(records[0])
        assert ">TEST_01" in formatted
        assert "ATGCTAGCTAGGCCAATT" in formatted

    def test_genbank_sample_parsing(self):
        sample_path = Path("samples") / "NM_000546.6.gb"
        if not sample_path.exists():
            pytest.skip("Sample file not found")

        content = sample_path.read_text(encoding="utf-8")
        records = GenBankParser.parse_string(content)
        assert len(records) == 1
        rec = records[0]
        assert rec.accession == "NM_000546"
        assert rec.version == "6"
        assert rec.length == len(rec.sequence)
        assert len(rec.features) > 0

        # Check CDS feature
        cds_feats = [f for f in rec.features if f.feature_type == "CDS"]
        assert len(cds_feats) >= 1
        cds = cds_feats[0]
        assert cds.translation is not None
        assert cds.protein_id is not None
        assert isinstance(cds.location, LocationSpan)

    def test_gff3_parser_boundary_and_phase(self):
        gff_data = (
            "##gff-version 3\n"
            "seqA\tRefSeq\tgene\t10\t50\t.\t+\t.\tID=gene1\n"
            "seqA\tRefSeq\tCDS\t10\t48\t.\t+\t0\tID=cds1;Parent=gene1;codon_start=1\n"
            "seqA\tRefSeq\tCDS\t80\t120\t.\t+\t0\tID=cds2;Parent=gene1\n"
        )
        genome_lens = {"seqA": 100}
        feats, warns = GffParser.parse_gff(gff_data, genome_length_by_id=genome_lens)

        # Total 3 features parsed
        assert len(feats) == 3
        # 1-based to 0-based conversion for gene: 10..50 -> [9, 50)
        assert feats[0].location.start == 9
        assert feats[0].location.end == 50
        # Check boundary warning on cds2: end 120 exceeds genome length 100
        assert any("exceeds sequence length 100" in w for w in warns)
