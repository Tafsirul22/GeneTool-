"""Tests for UCSC Genome Browser REST API Provider and UCSC-assisted specificity screening."""

from __future__ import annotations
import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from genetool.providers.ucsc import (
    UcscCacheManager,
    UcscGenomeProvider,
    UcscSequenceResult,
    UcscTrackAnnotation,
)
from genetool.specificity.audit_exporter import AuditExporter
from genetool.specificity.indexing.kmer_backend import KmerSearchBackend
from genetool.specificity.models import (
    CandidateAmplicon,
    PrimerHit,
    PrimerPair,
    PrimerRecord,
    PrimerRole,
    ReferenceAcquisitionMode,
    ReferenceGenomeMetadata,
    ScreeningResultStatus,
    SearchConfiguration,
)
from genetool.specificity.reference_manager import ReferenceGenomeManager
from genetool.specificity.screening_engine import SpecificityScreeningEngine


def test_ucsc_cache_manager_sequences(tmp_path: Path):
    """Verifies SQLite persistent caching for genomic sequences and assembly isolation."""
    db_file = tmp_path / "test_cache.db"
    cache = UcscCacheManager(db_path=db_file)

    # Empty cache returns None
    assert cache.get_sequence("hg38", "chr7", 100, 200) is None

    # Put sequence for hg38
    cache.put_sequence("hg38", "chr7", 100, 200, "A" * 100, "dummy_sha_hg38")
    hit = cache.get_sequence("hg38", "chr7", 100, 200)
    assert hit is not None
    seq, sha, ts = hit
    assert seq == "A" * 100
    assert sha == "dummy_sha_hg38"

    # Assembly isolation: hg19 querying same coordinates must return None
    assert cache.get_sequence("hg19", "chr7", 100, 200) is None

    # Chromosome isolation: chr12 querying same coordinates must return None
    assert cache.get_sequence("hg38", "chr12", 100, 200) is None

    # Clear hg38 cache
    cache.clear_cache(genome="hg38")
    assert cache.get_sequence("hg38", "chr7", 100, 200) is None


def test_ucsc_cache_manager_tracks_and_metadata(tmp_path: Path):
    """Verifies SQLite caching for track data and endpoint metadata."""
    db_file = tmp_path / "test_cache.db"
    cache = UcscCacheManager(db_path=db_file)

    # Track cache
    track_items = [{"name": "NM_004333", "chrom": "chr7", "txStart": 140719327, "name2": "BRAF"}]
    cache.put_track_data("hg38", "ncbiRefSeq", "chr7", 140700000, 140800000, track_items)
    retrieved_track = cache.get_track_data("hg38", "ncbiRefSeq", "chr7", 140700000, 140800000)
    assert retrieved_track is not None
    assert len(retrieved_track) == 1
    assert retrieved_track[0]["name2"] == "BRAF"

    # Metadata cache
    meta_dict = {"hg38": "Human Dec. 2013 (GRCh38/hg38)"}
    cache.put_metadata("/list/ucscGenomes", "", meta_dict)
    cached_meta = cache.get_metadata("/list/ucscGenomes", "")
    assert cached_meta is not None
    assert cached_meta.get("hg38") == "Human Dec. 2013 (GRCh38/hg38)"


def test_ucsc_coordinate_validation():
    """Verifies 0-based half-open interval coordinate conventions and error handling."""
    provider = UcscGenomeProvider()

    # Inverted coordinates: start > end
    res_inv = provider.get_sequence(chrom="chr7", start=500, end=400)
    assert not res_inv.success
    assert "Invalid interval coordinates" in res_inv.error

    # Equal coordinates: end == start (0 bp)
    res_zero = provider.get_sequence(chrom="chr7", start=100, end=100)
    assert not res_zero.success

    # Negative coordinates
    res_neg = provider.get_sequence(chrom="chr7", start=-10, end=50)
    assert not res_neg.success


def test_ucsc_provider_mock_sequence_and_tracks(tmp_path: Path):
    """Verifies mock network fetching, normalization, and track parsing."""
    db_file = tmp_path / "mock_cache.db"
    cache = UcscCacheManager(db_path=db_file)
    provider = UcscGenomeProvider(cache_manager=cache)

    mock_seq_payload = {
        "genome": "hg38",
        "chrom": "chr7",
        "start": 1000,
        "end": 1030,
        "dna": "actggatcgactggatcgactggatcgact",  # 30 bp lowercase
    }

    with patch.object(provider, "_make_request", return_value=mock_seq_payload):
        res = provider.get_sequence("chr7", 1000, 1030, use_cache=True)
        assert res.success
        assert res.sequence == "ACTGGATCGACTGGATCGACTGGATCGACT"
        assert res.length == 30
        assert res.sha256 != ""
        assert not res.is_cached

        # Subsequent fetch should be served from SQLite cache without invoking _make_request
        with patch.object(provider, "_make_request", side_effect=AssertionError("Should not call API")):
            res_cached = provider.get_sequence("chr7", 1000, 1030, use_cache=True)
            assert res_cached.success
            assert res_cached.is_cached
            assert res_cached.sequence == "ACTGGATCGACTGGATCGACTGGATCGACT"


def test_ucsc_annotate_interval(tmp_path: Path):
    """Verifies interval annotation helper pulling cytoband and gene features."""
    cache = UcscCacheManager(db_path=tmp_path / "ann_cache.db")
    provider = UcscGenomeProvider(cache_manager=cache)

    def mock_request(endpoint: str, params=None, **kwargs):
        if "cytoBand" in str(params):
            return {"cytoBand": [{"chrom": "chr7", "chromStart": 140000000, "chromEnd": 145000000, "name": "q34"}]}
        if "ncbiRefSeq" in str(params):
            return {
                "ncbiRefSeq": [{
                    "chrom": "chr7",
                    "txStart": 140719327,
                    "txEnd": 140924764,
                    "name": "NM_004333.6",
                    "name2": "BRAF",
                    "strand": "-",
                    "exonStarts": "140719327,140726493,",
                    "exonEnds": "140719445,140726615,",
                }]
            }
        return {}

    with patch.object(provider, "_make_request", side_effect=mock_request):
        ann = provider.annotate_interval("chr7", 140719330, 140719400)
        assert ann["cytoband"] == "7q34"
        assert ann["gene_symbol"] == "BRAF"
        assert ann["transcript_id"] == "NM_004333.6"
        assert "exon" in ann["feature_type"].lower()


def test_create_ucsc_interval_reference(tmp_path: Path):
    """Verifies creating an interval-limited registered reference genome."""
    manager = ReferenceGenomeManager(storage_dir=tmp_path / "refs")

    mock_intervals = [
        ("chr7", 100, 200, "BRAF_hotspot"),
        ("chr12", 500, 700, "KRAS_hotspot"),
    ]

    mock_seq_responses = {
        ("chr7", 100, 200): "A" * 100,
        ("chr12", 500, 700): "C" * 200,
    }

    provider = UcscGenomeProvider(cache_manager=UcscCacheManager(tmp_path / "dummy.db"))

    def mock_get_seq(chrom, start, end, genome=None, use_cache=True):
        seq = mock_seq_responses.get((chrom, start, end), "G" * (end - start))
        return UcscSequenceResult(
            success=True,
            genome="hg38",
            chrom=chrom,
            start=start,
            end=end,
            sequence=seq,
            length=len(seq),
            sha256="abc",
        )

    with patch.object(provider, "get_sequence", side_effect=mock_get_seq):
        ref_meta = manager.create_ucsc_interval_reference(
            intervals=mock_intervals,
            name="UCSC Test Hotspots",
            genome="hg38",
            provider=provider,
        )

        assert ref_meta.is_interval_limited is True
        assert ref_meta.provider == "UCSC"
        assert ref_meta.ucsc_assembly_id == "hg38"
        assert ref_meta.sequence_count == 2
        assert ref_meta.total_bp == 300
        assert Path(ref_meta.file_path).exists()


def test_interval_limited_screening_and_audit(tmp_path: Path):
    """Verifies that in-silico PCR on interval-limited references flags results properly."""
    # Build synthetic reference FASTA tagged as interval-limited
    ref_dir = tmp_path / "test_ref"
    ref_dir.mkdir(parents=True, exist_ok=True)
    fasta_file = ref_dir / "interval_ref.fasta"

    # Chromosome sequence with intended pair binding sites
    # Forward: ATGCGATCGATCGA
    # Reverse complementary for reverse primer: TGCTAAGCTAGCTA
    fwd_seq = "ATGCGATCGATCGA"
    rev_seq = "TGCTAAGCTAGCTA"
    rev_comp = "TAGCTAGCTTAGCA"
    chrom_seq = "N" * 50 + fwd_seq + "A" * 100 + rev_comp + "N" * 50

    fasta_file.write_text(f">chr7_BRAF_interval\n{chrom_seq}\n", encoding="utf-8")

    meta = ReferenceGenomeMetadata(
        name="UCSC BRAF Target Interval",
        accession="UCSC_INTERVAL_hg38",
        release="hg38",
        source="UCSC Genome Browser REST API",
        scope="target_intervals",
        file_path=str(fasta_file),
        file_size_bytes=len(chrom_seq),
        sha256="fake_sha",
        sequence_count=1,
        total_bp=len(chrom_seq),
        provider="UCSC",
        is_interval_limited=True,
        acquisition_mode="ucsc_assisted_interval",
        ucsc_assembly_id="hg38",
    )

    primers = [
        PrimerRecord(primer_id="P_FWD", pair_id="PAIR_BRAF", gene="BRAF", sequence=fwd_seq, length=len(fwd_seq), primer_role=PrimerRole.FORWARD),
        PrimerRecord(primer_id="P_REV", pair_id="PAIR_BRAF", gene="BRAF", sequence=rev_seq, length=len(rev_seq), primer_role=PrimerRole.REVERSE),
    ]
    pairs = [PrimerPair(pair_id="PAIR_BRAF", gene="BRAF", expected_chromosome="chr7", forward_primer=primers[0], reverse_primer=primers[1])]

    backend = KmerSearchBackend()
    idx_dir = tmp_path / "idx"
    backend.build_index(meta, idx_dir)

    cfg = SearchConfiguration(
        max_mismatches=0,
        min_product_size=50,
        max_product_size=300,
        backend_type="simple_kmer",
    )

    engine = SpecificityScreeningEngine(backend=backend)
    hits, amplicons, summaries = engine.run_screening(
        primers=primers,
        pairs=pairs,
        reference_meta=meta,
        index_dir=idx_dir,
        config=cfg,
    )

    assert len(amplicons) == 1
    assert amplicons[0].is_intended_target is True

    # Summaries must reflect INTERVAL_LIMITED completeness
    for s in summaries:
        assert s.search_completeness == "INTERVAL_LIMITED"
        assert "INTERVAL-LIMITED" in s.notes

    # Add mock UCSC annotations
    amplicons[0].ucsc_annotations = {
        "cytoband": "7q34",
        "gene_symbol": "BRAF",
        "transcript_id": "NM_004333.6",
        "feature_type": "exon 15",
    }

    # Export audit artifacts
    out_dir = tmp_path / "audit_out"
    manifest = AuditExporter.export_all(
        output_dir=out_dir,
        reference_meta=meta,
        search_backend_name=backend.name,
        search_backend_version=backend.version,
        config=cfg,
        primers=primers,
        pairs=pairs,
        hits=hits,
        amplicons=amplicons,
        summaries=summaries,
    )

    # Verify manifest fields
    assert manifest.reference_provider == "UCSC"
    assert manifest.reference_mode == "ucsc_assisted_interval"
    assert manifest.is_interval_limited is True
    assert manifest.ucsc_assembly_id == "hg38"

    # Verify manifest JSON on disk
    manifest_json = json.loads((out_dir / "specificity_run_manifest.json").read_text(encoding="utf-8"))
    assert manifest_json["is_interval_limited"] is True
    assert manifest_json["reference_provider"] == "UCSC"

    # Verify CSV has cytoband and gene context columns
    csv_text = (out_dir / "paired_amplicon_results.csv").read_text(encoding="utf-8")
    assert "ucsc_cytoband" in csv_text
    assert "7q34" in csv_text
    assert "exon 15" in csv_text

    # Verify screening report markdown has prominent INTERVAL-LIMITED warning
    report_md = (out_dir / "screening_report.md").read_text(encoding="utf-8")
    assert "INTERVAL-LIMITED SCREENING CAVEAT" in report_md
    assert "do NOT confirm genome-wide specificity" in report_md
