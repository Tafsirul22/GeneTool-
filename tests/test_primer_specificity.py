"""Comprehensive Unit and Integration Tests for Genome-Wide Primer Specificity Screening.

Tests all algorithmic requirements, coordinate conversions, mismatch handling,
paired amplicon calling, audit exports, and synthetic genome screening.
"""

import json
from pathlib import Path
import tempfile
import pytest

from genetool.specificity.audit_exporter import AuditExporter
from genetool.specificity.indexing.base import BaseSearchBackend
from genetool.specificity.indexing.blast_backend import parse_btop
from genetool.specificity.indexing.factory import SearchBackendFactory
from genetool.specificity.indexing.kmer_backend import KmerSearchBackend, revcomp
from genetool.specificity.models import (
    CandidateAmplicon,
    PrimerHit,
    PrimerPair,
    PrimerRecord,
    PrimerRole,
    PrimerSpecificitySummary,
    ReferenceGenomeMetadata,
    ScreeningResultStatus,
    SearchConfiguration,
)
from genetool.specificity.panel_importer import PanelImporter, PanelValidationResult
from genetool.specificity.reference_manager import (
    ReferenceGenomeManager,
    compute_file_sha256,
    validate_fasta_format,
)
from genetool.specificity.screening_engine import (
    SpecificityScreeningEngine,
    chromosomes_match,
    normalize_chrom_name,
)


# =============================================================================
# 1. BTOP Parsing & Mismatch Calculations
# =============================================================================

def test_btop_parsing_exact_match():
    # 20 matches
    mismatches, three_p_mm, term_mm = parse_btop("20", qstart=1, primer_len=20, three_prime_window=5)
    assert mismatches == []
    assert three_p_mm == 0
    assert term_mm is False


def test_btop_parsing_internal_mismatch():
    # 10 matches, query A vs subject G at position 11, then 9 matches
    mismatches, three_p_mm, term_mm = parse_btop("10AG9", qstart=1, primer_len=20, three_prime_window=5)
    assert mismatches == [11]
    assert three_p_mm == 0
    assert term_mm is False


def test_btop_parsing_three_prime_terminal_mismatch():
    # 19 matches, query T vs subject C at terminal base (position 20)
    mismatches, three_p_mm, term_mm = parse_btop("19TC", qstart=1, primer_len=20, three_prime_window=5)
    assert mismatches == [20]
    assert three_p_mm == 1
    assert term_mm is True


def test_btop_parsing_multiple_mismatches_with_offsets():
    # Query start = 3, 5 matches, AC (pos 8), 10 matches, GT (pos 19)
    mismatches, three_p_mm, term_mm = parse_btop("5AC10GT", qstart=3, primer_len=20, three_prime_window=5)
    assert mismatches == [8, 19]
    assert three_p_mm == 1
    assert term_mm is False


# =============================================================================
# 2. Panel Importer & Validation Tests
# =============================================================================

def test_panel_importer_valid_csv():
    csv_content = (
        "primer_id,pair_id,gene,variant_id,allele_class,primer_role,sequence,expected_chromosome,expected_start,expected_end\n"
        "TEST_FWD,pair1,BRAF,BRAF_V600E,MUTANT,FORWARD,GACCCACTCCATCGAGATTTCT,chr7,140753300,140753321\n"
        "TEST_REV,pair1,BRAF,BRAF_V600E,MUTANT,REVERSE,TGCTTGCTCTGATAGGAAAATGAG,chr7,140753412,140753435\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
        f.write(csv_content)
        f_path = Path(f.name)

    try:
        res = PanelImporter.import_file(f_path)
        assert res.is_valid
        assert len(res.primers) == 2
        assert len(res.pairs) == 1
        pair = res.pairs[0]
        assert pair.pair_id == "pair1"
        assert pair.forward_primer.primer_id == "TEST_FWD"
        assert pair.reverse_primer.primer_id == "TEST_REV"
        assert pair.expected_chromosome == "chr7"
    finally:
        f_path.unlink()


def test_panel_importer_detects_duplicate_ids():
    csv_content = (
        "primer_id,pair_id,gene,primer_role,sequence\n"
        "P1,pair1,KRAS,FORWARD,GCTGTATCGTCAAGGCACTCT\n"
        "P1,pair1,KRAS,REVERSE,AGGCCTGCTGAAAATGACTGA\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
        f.write(csv_content)
        f_path = Path(f.name)

    try:
        res = PanelImporter.import_file(f_path)
        assert "P1" in res.duplicate_ids
        assert len(res.warnings) >= 1
    finally:
        f_path.unlink()


def test_panel_importer_detects_invalid_nucleotides():
    csv_content = (
        "primer_id,pair_id,gene,primer_role,sequence\n"
        "BAD_PRIMER,pair1,KRAS,FORWARD,GCTGTATCGT1234XYZ\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
        f.write(csv_content)
        f_path = Path(f.name)

    try:
        res = PanelImporter.import_file(f_path)
        assert not res.is_valid
        assert len(res.errors) >= 1
        assert "BAD_PRIMER" in res.invalid_sequence_primers
    finally:
        f_path.unlink()


def test_panel_importer_detects_incomplete_pairs():
    csv_content = (
        "primer_id,pair_id,gene,primer_role,sequence\n"
        "SOLO_FWD,pair_orphan,BRAF,FORWARD,GACCCACTCCATCGAGATTTCT\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
        f.write(csv_content)
        f_path = Path(f.name)

    try:
        res = PanelImporter.import_file(f_path)
        assert "pair_orphan" in res.incomplete_pairs
        assert len(res.pairs) == 0
    finally:
        f_path.unlink()


def test_panel_importer_fasta_with_suffixes():
    fasta_content = (
        ">NRAS_Q61K_F gene=NRAS\n"
        "ACATACTGGATACAGCTGGA\n"
        ">NRAS_Q61K_R gene=NRAS\n"
        "TGCTTGCTCTGATAGGAAAATGAG\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".fasta", delete=False) as f:
        f.write(fasta_content)
        f_path = Path(f.name)

    try:
        res = PanelImporter.import_file(f_path)
        assert res.is_valid
        assert len(res.primers) == 2
        assert len(res.pairs) == 1
        assert res.pairs[0].pair_id == "NRAS_Q61K"
    finally:
        f_path.unlink()


# =============================================================================
# 3. Reference Genome Management & Index Invalidation
# =============================================================================

def test_reference_validation_and_sha256():
    with tempfile.TemporaryDirectory() as td:
        fasta_path = Path(td) / "test_ref.fasta"
        fasta_path.write_text(
            ">chr1 Test contig\n"
            "ACGTACGTACGTACGTACGT\n"
            ">chr2 Second contig\n"
            "TGCATGCATGCATGCA\n"
        )

        is_valid, msg, count, total_bp = validate_fasta_format(fasta_path)
        assert is_valid
        assert count == 2
        assert total_bp == 36

        sha1 = compute_file_sha256(fasta_path)
        assert len(sha1) == 64

        # Invalidate by modifying file
        fasta_path.write_text(fasta_path.read_text() + "AAAA\n")
        sha2 = compute_file_sha256(fasta_path)
        assert sha1 != sha2


def test_kmer_index_build_and_validation():
    with tempfile.TemporaryDirectory() as td:
        ref_path = Path(td) / "test_ref.fasta"
        ref_path.write_text(
            ">chrSynthetic\n"
            "ACGTACGTACGTACGTACGTACGTACGTACGTACGTACGT\n"
        )
        meta = ReferenceGenomeMetadata(
            name="TestSynth",
            accession="SYNTH_01",
            release="1.0",
            source="Local",
            scope="Complete",
            file_path=str(ref_path),
            sha256=compute_file_sha256(ref_path),
            sequence_count=1,
            total_bp=40,
        )

        idx_dir = Path(td) / "kmer_idx"
        backend = KmerSearchBackend(kmer_size=8)
        backend.build_index(meta, idx_dir)

        is_valid, msg = backend.validate_index(meta, idx_dir)
        assert is_valid, msg

        # Tamper checksum to test index invalidation
        meta.sha256 = "0000000000000000000000000000000000000000000000000000000000000000"
        is_valid_bad, msg_bad = backend.validate_index(meta, idx_dir)
        assert not is_valid_bad
        assert "SHA-256 does not match" in msg_bad


# =============================================================================
# 4. In-Silico PCR Screening on Synthetic Genome with Known Products
# =============================================================================

@pytest.fixture
def synthetic_screening_setup():
    """Builds a deterministic synthetic genome with:
    1. Intended PCR target for Pair 1 at coords 200..340 (amplicon 140 bp)
    2. Off-target amplicon for Pair 1 at coords 1000..1140 (amplicon 140 bp)
    3. Isolated off-target binding site for Forward Primer at coord 1600 (no partner)
    """
    fwd_seq = "GACCCACTCCATCGAGATTTCT"     # 22 nt
    rev_seq = "TGCTTGCTCTGATAGGAAAAT"      # 20 nt
    rev_rc = revcomp(rev_seq)

    # Use a non-repetitive background that contains no matches for fwd or rev
    background_pattern = "TTATACCGATCGGCTAATTAG" * 120
    genome_list = list(background_pattern[:2000])

    # Intended target at 200..340
    for i, b in enumerate(fwd_seq):
        genome_list[200 + i] = b
    for i, b in enumerate(rev_rc):
        genome_list[320 + i] = b

    # Off-target amplicon at 1000..1140
    for i, b in enumerate(fwd_seq):
        genome_list[1000 + i] = b
    for i, b in enumerate(rev_rc):
        genome_list[1120 + i] = b

    # Isolated FWD binding site at 1600 (no reverse primer nearby)
    for i, b in enumerate(fwd_seq):
        genome_list[1600 + i] = b

    full_seq = "".join(genome_list)
    return fwd_seq, rev_seq, full_seq


def test_synthetic_insilico_pcr_screening(synthetic_screening_setup):
    fwd_seq, rev_seq, chrom_seq = synthetic_screening_setup

    with tempfile.TemporaryDirectory() as td:
        ref_path = Path(td) / "synth_chr.fasta"
        ref_path.write_text(f">chrSynthetic\n{chrom_seq}\n")

        meta = ReferenceGenomeMetadata(
            name="Synthetic Test Genome",
            accession="SYNTH_CHR",
            release="1.0",
            source="Synthetic",
            scope="Complete",
            file_path=str(ref_path),
            sha256=compute_file_sha256(ref_path),
            sequence_count=1,
            total_bp=len(chrom_seq),
        )

        idx_dir = Path(td) / "kmer_idx"
        backend = KmerSearchBackend(kmer_size=10)
        backend.build_index(meta, idx_dir)

        # Build Primers & Pair
        p_fwd = PrimerRecord(
            primer_id="TEST_F",
            sequence=fwd_seq,
            primer_role=PrimerRole.FORWARD,
            pair_id="PAIR_01",
            gene="SYNTH_GENE",
            variant_id="VAR_01",
            expected_chromosome="chrSynthetic",
            expected_start=201,     # 1-based start
            expected_end=340,       # 1-based end
        )
        p_rev = PrimerRecord(
            primer_id="TEST_R",
            sequence=rev_seq,
            primer_role=PrimerRole.REVERSE,
            pair_id="PAIR_01",
            gene="SYNTH_GENE",
            variant_id="VAR_01",
            expected_chromosome="chrSynthetic",
            expected_start=201,
            expected_end=340,
        )
        pair = PrimerPair(
            pair_id="PAIR_01",
            forward_primer=p_fwd,
            reverse_primer=p_rev,
            gene="SYNTH_GENE",
            variant_id="VAR_01",
            expected_chromosome="chrSynthetic",
            expected_start=201,
            expected_end=340,
            expected_product_size=140,
        )

        config = SearchConfiguration(
            max_mismatches=1,
            max_three_prime_mismatches=1,
            min_product_size=80,
            max_product_size=250,
            backend_type="kmer",
        )

        engine = SpecificityScreeningEngine(backend=backend)
        hits, amplicons, summaries = engine.run_screening(
            primers=[p_fwd, p_rev],
            pairs=[pair],
            reference_meta=meta,
            index_dir=idx_dir,
            config=config,
        )

        # Verification 1: Binding hits count
        # FWD hits: at 200, at 1000, and at 1600 -> exactly 3 hits!
        # REV hits: at 320, at 1120 -> exactly 2 hits!
        fwd_hits = [h for h in hits if h.primer_id == "TEST_F"]
        rev_hits = [h for h in hits if h.primer_id == "TEST_R"]
        assert len(fwd_hits) == 3, f"Expected 3 FWD hits, got {len(fwd_hits)}"
        assert len(rev_hits) == 2, f"Expected 2 REV hits, got {len(rev_hits)}"

        # Verification 2: Amplicon calling
        # Exactly 2 amplicons: 1 intended (201..340) and 1 off-target (1001..1140)!
        # The 1600 FWD hit must NOT be called as an amplicon because it has no reverse partner!
        assert len(amplicons) == 2, f"Expected exactly 2 amplicons, got {len(amplicons)}"

        intended = [a for a in amplicons if a.is_intended_target]
        off_target = [a for a in amplicons if a.is_off_target]
        assert len(intended) == 1
        assert len(off_target) == 1
        assert intended[0].classification == ScreeningResultStatus.INTENDED_TARGET_CANDIDATE
        assert off_target[0].classification == ScreeningResultStatus.POTENTIAL_OFF_TARGET_AMPLICON

        # Verification 3: Classification in summaries
        summary_fwd = next(s for s in summaries if s.primer_id == "TEST_F")
        assert summary_fwd.off_target_amplicon_count == 1
        assert summary_fwd.classification == ScreeningResultStatus.POTENTIAL_OFF_TARGET_AMPLICON

        # Verification 4: Audit Export
        out_dir = Path(td) / "audit_out"
        manifest = AuditExporter.export_all(
            output_dir=out_dir,
            reference_meta=meta,
            search_backend_name=backend.name,
            search_backend_version=backend.version,
            config=config,
            primers=[p_fwd, p_rev],
            pairs=[pair],
            hits=hits,
            amplicons=amplicons,
            summaries=summaries,
        )

        # Check that all 6 files are created with valid cryptographic hashes
        assert (out_dir / "primer_binding_hits.csv").exists()
        assert (out_dir / "paired_amplicon_results.csv").exists()
        assert (out_dir / "primer_specificity_summary.csv").exists()
        assert (out_dir / "primer_panel_validation.csv").exists()
        assert (out_dir / "specificity_run_manifest.json").exists()
        assert (out_dir / "screening_report.md").exists()

        assert len(manifest.output_checksums) == 5
        assert manifest.intended_amplicons_found == 1
        assert manifest.off_target_amplicons_found == 1


def test_blast_backend_screening_if_available(synthetic_screening_setup):
    """Tests the NCBI BLAST+ backend end-to-end if blastn and makeblastdb are installed."""
    from genetool.specificity.indexing.blast_backend import BlastSearchBackend

    blast_backend = BlastSearchBackend()
    is_avail, msg = blast_backend.is_available()
    if not is_avail:
        pytest.skip(f"NCBI BLAST+ not available: {msg}")

    fwd_seq, rev_seq, chrom_seq = synthetic_screening_setup

    with tempfile.TemporaryDirectory() as td:
        ref_path = Path(td) / "synth_chr.fasta"
        ref_path.write_text(f">chrSynthetic\n{chrom_seq}\n")

        meta = ReferenceGenomeMetadata(
            name="Synthetic BLAST Test Genome",
            accession="SYNTH_BLAST",
            release="1.0",
            source="Synthetic",
            scope="Complete",
            file_path=str(ref_path),
            sha256=compute_file_sha256(ref_path),
            sequence_count=1,
            total_bp=len(chrom_seq),
        )

        idx_dir = Path(td) / "blast_idx"
        blast_backend.build_index(meta, idx_dir)

        p_fwd = PrimerRecord(
            primer_id="TEST_F",
            sequence=fwd_seq,
            primer_role=PrimerRole.FORWARD,
            pair_id="PAIR_01",
            gene="SYNTH_GENE",
            variant_id="VAR_01",
            expected_chromosome="chrSynthetic",
            expected_start=201,
            expected_end=340,
        )
        p_rev = PrimerRecord(
            primer_id="TEST_R",
            sequence=rev_seq,
            primer_role=PrimerRole.REVERSE,
            pair_id="PAIR_01",
            gene="SYNTH_GENE",
            variant_id="VAR_01",
            expected_chromosome="chrSynthetic",
            expected_start=201,
            expected_end=340,
        )
        pair = PrimerPair(
            pair_id="PAIR_01",
            forward_primer=p_fwd,
            reverse_primer=p_rev,
            gene="SYNTH_GENE",
            variant_id="VAR_01",
            expected_chromosome="chrSynthetic",
            expected_start=201,
            expected_end=340,
            expected_product_size=140,
        )

        config = SearchConfiguration(
            max_mismatches=1,
            max_three_prime_mismatches=1,
            min_product_size=80,
            max_product_size=250,
            backend_type="blastn",
        )

        engine = SpecificityScreeningEngine(backend=blast_backend)
        hits, amplicons, summaries = engine.run_screening(
            primers=[p_fwd, p_rev],
            pairs=[pair],
            reference_meta=meta,
            index_dir=idx_dir,
            config=config,
        )

        assert len(hits) >= 4
        assert len(amplicons) >= 1
        intended = [a for a in amplicons if a.is_intended_target]
        assert len(intended) == 1
        assert intended[0].classification == ScreeningResultStatus.INTENDED_TARGET_CANDIDATE
