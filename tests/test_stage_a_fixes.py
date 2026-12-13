"""Regression and acceptance tests for Stage A correctness and reliability fixes."""

from __future__ import annotations
import logging
import random
import tempfile
from pathlib import Path

import pytest

from genetool.primers.engine_manager import EngineManager
from genetool.primers.insilico_pcr_runner import InSilicoPcrRunner
from genetool.primers.models import InSilicoPcrParameters
from genetool.specificity.indexing.blast_backend import BlastSearchBackend
from genetool.specificity.indexing.factory import SearchBackendFactory
from genetool.specificity.indexing.kmer_backend import KmerSearchBackend
from genetool.specificity.models import ReferenceGenomeMetadata
from genetool.specificity.reference_manager import compute_file_sha256
from genetool.storage.logging_config import get_log_file_path, setup_logging
from genetool.storage.settings import get_setting, set_setting


def _brute_force_binding_sites(primer: str, target: str, max_mm: int) -> list[tuple[int, int]]:
    """Reference brute-force matcher for exact ACGT strings."""
    p = primer.upper()
    t = target.upper()
    L = len(p)
    out = []
    for st in range(len(t) - L + 1):
        w = t[st : st + L]
        mm = sum(1 for a, b in zip(p, w) if (b == "N" or a != b))
        if mm <= max_mm:
            out.append((st, mm))
    return out


# =============================================================================
# A1: In-Silico PCR Mismatch Completeness
# =============================================================================

def test_a1_exact_plus_mismatched_site_both_found():
    p = "ACGTACGTTGCAGGCATCCA"
    t = "TTTT" + p + "GGGG" + "ACGTACGTTGCAGGCATCCT" + "CCCC"
    hits = InSilicoPcrRunner._find_binding_sites(p, t, 1)
    assert hits == [(4, 0), (28, 1)]


def test_a1_zero_exact_with_two_mismatch_site():
    p = "ACGTACGTTGCAGGCATCCA"
    # Mutate 2 bases (positions 0 and 19)
    mutated = "TCGTACGTTGCAGGCATCCC"
    t = "GGGG" + mutated + "TTTT"
    assert InSilicoPcrRunner._find_binding_sites(p, t, 1) == []
    assert InSilicoPcrRunner._find_binding_sites(p, t, 2) == [(4, 2)]


def test_a1_max_mismatches_zero_only_exact():
    p = "ACGTACGTTGCAGGCATCCA"
    t = "TTTT" + p + "GGGG" + "ACGTACGTTGCAGGCATCCT" + "CCCC"
    assert InSilicoPcrRunner._find_binding_sites(p, t, 0) == [(4, 0)]


@pytest.mark.parametrize("max_mm", [0, 1, 2, 3])
def test_a1_matches_brute_force_reference(max_mm: int):
    rng = random.Random(12345 + max_mm)
    primer = "ACGTACGTTGCAGGCATCCA"
    contig_chars = rng.choices("ACGT", k=4000)
    # Plant exact, 1-mm, 2-mm, 3-mm sites at distinct locations
    variants = [
        (100, "ACGTACGTTGCAGGCATCCA"),  # 0 mm
        (500, "TCGTACGTTGCAGGCATCCA"),  # 1 mm (5' end)
        (900, "ACGTACGTTGCAGGCATCCT"),  # 1 mm (3' end)
        (1300, "TCGTACGTTGCAGGCATCCT"), # 2 mm
        (1700, "TCGTACTTTGCAGGCATCCT"), # 3 mm
    ]
    for pos, seq in variants:
        contig_chars[pos : pos + len(seq)] = list(seq)
    template = "".join(contig_chars)

    expected = _brute_force_binding_sites(primer, template, max_mm)
    actual = InSilicoPcrRunner._find_binding_sites(primer, template, max_mm)
    assert actual == expected


# =============================================================================
# A2: Degenerate IUPAC Primers & Genomic N Handling
# =============================================================================

def test_a2_degenerate_n_primer_matches_exact():
    t = "TTTTACGTACGTTGCAGGCATCCACCCC"
    hits = InSilicoPcrRunner._find_binding_sites("ACGTNCGTTGCAGGCATCCA", t, 0)
    assert hits == [(4, 0)]


def test_a2_iupac_codes_r_y_s_w():
    # R={A,G}, Y={C,T}, S={G,C}, W={A,T}
    primer = "ACGTACGTACGTACGTACGT"
    # Replace last 4 bases with R, Y, S, W
    deg_primer = "ACGTACGTACGTACGTRYSW"
    for b_r in ("A", "G"):
        for b_y in ("C", "T"):
            for b_s in ("G", "C"):
                for b_w in ("A", "T"):
                    target = "AAAA" + "ACGTACGTACGTACGT" + b_r + b_y + b_s + b_w + "TTTT"
                    hits = InSilicoPcrRunner._find_binding_sites(deg_primer, target, 0)
                    assert hits == [(4, 0)], f"Failed for {b_r}{b_y}{b_s}{b_w}"


def test_a2_genomic_n_run_produces_no_spurious_hits():
    n_genome = "N" * 100
    assert InSilicoPcrRunner._find_binding_sites("ACGTACGTTGCAGGCATCCA", n_genome, 3) == []
    assert InSilicoPcrRunner._find_binding_sites("ACGTNCGTTGCAGGCATCCA", n_genome, 3) == []


# =============================================================================
# A3: Progress, Cancellation & Performance
# =============================================================================

def test_a3_progress_and_cancellation():
    rng = random.Random(99)
    contig = "".join(rng.choices("ACGT", k=100_000))
    progress_calls = []

    hits = InSilicoPcrRunner._find_binding_sites(
        "ACGTACGTTGCAGGCATCCA",
        contig,
        max_mismatches=2,
        progress_callback=lambda pct, msg: progress_calls.append((pct, msg)),
    )
    assert isinstance(hits, list)
    assert len(progress_calls) >= 1

    with pytest.raises(InterruptedError):
        InSilicoPcrRunner._find_binding_sites(
            "ACGTACGTTGCAGGCATCCA",
            contig,
            max_mismatches=2,
            is_cancelled=lambda: True,
        )


# =============================================================================
# A4: Bounded Binding Sites & Product Caps with Explicit Warning
# =============================================================================

def test_a4_repetitive_primer_hits_cap_and_warns():
    fwd = "ACGTACGTACGTACGTACGT"
    rev = "TGCATGCATGCATGCATGCA"
    from Bio.Seq import Seq
    rev_rc = str(Seq(rev).reverse_complement())

    # Build a repetitive contig with 12 forward sites followed by 12 reverse sites
    unit = fwd + ("A" * 40) + rev_rc + ("C" * 40)
    contig = unit * 12

    with tempfile.TemporaryDirectory() as td:
        fa = Path(td) / "rep.fasta"
        fa.write_text(f">rep_chr\n{contig}\n", encoding="utf-8")

        runner = InSilicoPcrRunner()
        params = InSilicoPcrParameters(
            min_product_size=50,
            max_product_size=2000,
            max_mismatches=0,
            detect_single_primer_amplicons=False,
            engine_choice="native",
            max_products=10,
        )
        products = runner.run_insilico_pcr(fwd, rev, "REP", str(fa), params)
        assert len(products) == 10
        assert products.truncated is True
        assert any("10 products" in w and "repetitive" in w for w in products.warnings)
        assert runner.last_truncated is True


# =============================================================================
# A5: K-mer Backend Memory Refusal, BLAST+ Default, No Pickle
# =============================================================================

def test_a5_kmer_refuses_multi_gb_reference():
    meta = ReferenceGenomeMetadata(
        name="GRCh38_Full",
        accession="GCF_000001405.40",
        release="GRCh38.p14",
        source="NCBI",
        scope="Complete",
        file_path="E:/nonexistent_grch38.fna",
        sha256="abc",
        sequence_count=24,
        total_bp=3_100_000_000,
    )
    backend = KmerSearchBackend()
    with tempfile.TemporaryDirectory() as td:
        with pytest.raises(ValueError, match="BLAST\\+"):
            backend.build_index(meta, Path(td) / "idx")


def test_a5_blast_selected_automatically_for_large_reference():
    meta = ReferenceGenomeMetadata(
        name="GRCh38_Full",
        accession="GCF_000001405.40",
        release="GRCh38.p14",
        source="NCBI",
        scope="Complete",
        file_path="E:/nonexistent_grch38.fna",
        sha256="abc",
        sequence_count=24,
        total_bp=3_100_000_000,
    )
    blast = BlastSearchBackend()
    avail, _ = blast.is_available()
    if avail:
        selected = SearchBackendFactory.create_backend("auto", reference_meta=meta)
        assert isinstance(selected, BlastSearchBackend)
    else:
        with pytest.raises(RuntimeError, match="BLAST\\+"):
            SearchBackendFactory.create_backend("auto", reference_meta=meta)


def test_a5_kmer_uses_npy_and_verifies_checksum_no_pickle():
    with tempfile.TemporaryDirectory() as td:
        ref = Path(td) / "small.fa"
        ref.write_text(">c1\nACGTACGTACGTACGTACGTACGTACGTACGT\n", encoding="utf-8")
        meta = ReferenceGenomeMetadata(
            name="Small",
            accession="SMALL_1",
            release="1.0",
            source="Local",
            scope="Complete",
            file_path=str(ref),
            sha256=compute_file_sha256(ref),
            sequence_count=1,
            total_bp=32,
        )
        idx_dir = Path(td) / "idx"
        backend = KmerSearchBackend(kmer_size=8)
        backend.build_index(meta, idx_dir)

        assert not (idx_dir / "kmer_index.pkl").exists()
        assert (idx_dir / "kmer_codes.npy").exists()
        assert (idx_dir / "index_manifest.json").exists()

        # Tamper with npy file -> validate_index must reject it
        (idx_dir / "kmer_codes.npy").write_bytes(b"corrupted")
        valid, msg = backend.validate_index(meta, idx_dir)
        assert not valid
        assert "integrity" in msg.lower() or "corrupted" in msg.lower()


# =============================================================================
# A6, A7, A8: Persistence, Logging, Cleanliness
# =============================================================================

def test_a6_qsettings_persistence():
    set_setting("test_stage_a/sample_key", "persisted_val")
    assert get_setting("test_stage_a/sample_key") == "persisted_val"

    EngineManager.set_custom_path("test_engine", "C:/Tools/test_bin.exe")
    EngineManager._paths_loaded = False
    EngineManager._custom_paths.clear()
    assert EngineManager.get_custom_path("test_engine") == "C:/Tools/test_bin.exe"
    EngineManager.set_custom_path("test_engine", "")


def test_a7_rotating_file_logging():
    log_path = setup_logging()
    assert log_path == get_log_file_path()
    logging.getLogger("genetool.test_stage_a").info("Stage A log verification entry")
    assert log_path.exists()
    content = log_path.read_text(encoding="utf-8", errors="replace")
    assert "Stage A log verification entry" in content


def test_a8_no_double_v_in_primer3_version():
    info = EngineManager.check_primer3_status()
    assert "vv" not in info.version.lower()
