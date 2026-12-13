"""
Comprehensive Automated Test Suite for Primer Design & In-Silico PCR Suite.

Tests:
1. Engine Detection & Diagnostics
2. Primer3 Thermodynamic Oligonucleotide Design
3. Primer & Dimer Biophysical Evaluation
4. In-Silico PCR Simulation (IPCRESS-compliant Native Engine)
5. Inclusion / Exclusion Multi-Genome Cohort Analysis
6. Hybridization Probe Evaluation (BLAST+ & Native Fallback)
7. Report Exporters (CSV, TSV, FASTA, OLC JSON, Markdown)
8. PySide6 GUI Integration & PrimerDesignView instantiation
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from genetool.primers.engine_manager import EngineManager
from genetool.primers.inclusion_exclusion import InclusionExclusionEvaluator
from genetool.primers.insilico_pcr_runner import InSilicoPcrRunner
from genetool.primers.models import (
    CandidatePair,
    InSilicoPcrParams,
    Primer3DesignParams,
)
from genetool.primers.primer3_runner import Primer3Runner
from genetool.primers.primer3_service import Primer3Service
from genetool.primers.primer_evaluation import PrimerEvaluator
from genetool.primers.probe_evaluator import ProbeEvaluator
from genetool.primers.reference_dataset_manager import ReferenceDatasetManager
from genetool.primers.report_exporter import PrimerReportExporter
from genetool.primers.science_assistant import ScienceMethodologyAssistant


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


# Sample target sequence: TP53 exon region (250 bp)
TP53_EXON = (
    "ATGGAGGAGCCGCAGTCAGATCCTAGCGTCGAGCCCCCTCTGAGTCAGGAAACATTTTCAGACCTATGGAAACTACTTC"
    "CTGAAAACAACGTTCTGTCCCCCTTGCCGTCCCAAGCAATGGATGATTTGATGCTGTCCCCGGACGATATTGAACAATG"
    "GTTCACTGAAGACCCAGGTCCAGATGAAGCTCCCAGAATGCCAGAGGCTGCTCCCCGCGTGGCCCCTGCACCAGCAGCTC"
    "CTACACCGGCGG"
)


def test_engine_manager_diagnostics():
    mgr = EngineManager()
    diag = mgr.get_full_diagnostic()

    assert diag.primer3_available is True
    assert diag.primer3_version != ""

    res_p3 = mgr.test_primer3()
    assert res_p3["success"] is True

    res_pcr = mgr.test_native_pcr()
    assert res_pcr["success"] is True


def test_primer3_design():
    runner = Primer3Runner()
    params = Primer3DesignParams(
        primer_min_size=18,
        primer_opt_size=20,
        primer_max_size=24,
        primer_min_tm=55.0,
        primer_opt_tm=60.0,
        primer_max_tm=65.0,
        product_size_min=80,
        product_size_max=200,
        num_return=3,
    )

    candidates = runner.design_primers(TP53_EXON, params)
    assert len(candidates) > 0
    c0 = candidates[0]
    assert c0.pair_rank == 1
    assert 18 <= c0.forward.length <= 24
    assert 18 <= c0.reverse.length <= 24
    assert 80 <= c0.product_size <= 200
    assert c0.forward.sequence in TP53_EXON


def test_primer_biophysical_evaluation():
    evaluator = PrimerEvaluator()
    fwd = "ATGGAGGAGCCGCAGTCAGA"
    rev = "CCGCCGGTGTAGGAGCTGCT"

    peval = evaluator.evaluate_pair(fwd, rev, "TP53_Test_Pair")
    assert peval.forward_primer == fwd
    assert peval.reverse_primer == rev
    assert peval.forward_len == 20
    assert peval.reverse_len == 20
    assert 50.0 <= peval.forward_tm <= 75.0
    assert 50.0 <= peval.reverse_tm <= 75.0
    assert peval.overall_rating in ("EXCELLENT", "GOOD", "ACCEPTABLE", "POOR")


def test_native_insilico_pcr_simulation():
    runner = InSilicoPcrRunner()
    fwd = "ATGGAGGAGCCGCAGTCAGA"   # Pos 1..20
    rev = "CCGCCGGTGTAGGAGCTGCT"   # Revcomp of AGCTCCTACACCGGCGG at pos 233..252

    with tempfile.NamedTemporaryFile("w", suffix=".fasta", delete=False) as tf:
        tf.write(f">TP53_Target\n{TP53_EXON}\n")
        fasta_path = tf.name

    try:
        params = InSilicoPcrParams(max_mismatches=0, min_amplicon_size=50, max_amplicon_size=300)
        products = runner.run_insilico_pcr(
            fwd_primer=fwd,
            rev_primer=rev,
            pair_name="TP53_Pair1",
            template_fasta_path=fasta_path,
            params=params,
        )

        assert len(products) == 1
        p = products[0]
        assert p.pair_name == "TP53_Pair1"
        assert p.target_sequence_id == "TP53_Target"
        assert p.target_start == 1
        assert p.target_end == len(TP53_EXON)
        assert p.amplicon_size == len(TP53_EXON)
        assert p.strand == "+"
        assert p.fwd_mismatches == 0
        assert p.rev_mismatches == 0
    finally:
        if os.path.exists(fasta_path):
            os.remove(fasta_path)


def test_single_primer_inverted_repeat_detection():
    runner = InSilicoPcrRunner()
    # Construct sequence with inverted repeats of FWD primer
    # 5'-ATGCGATCG-3' ... 200 bp ... 5'-CGATCGCAT-3' (revcomp of ATGCGATCG)
    fwd = "ATGCGATCGATCGATCG"
    revcomp_fwd = "CGATCGATCGATCGCAT"
    middle = "A" * 150
    template_seq = f"{fwd}{middle}{revcomp_fwd}"

    with tempfile.NamedTemporaryFile("w", suffix=".fasta", delete=False) as tf:
        tf.write(f">Inverted_Repeat_Target\n{template_seq}\n")
        fasta_path = tf.name

    try:
        # Give dummy reverse that doesn't match
        products = runner.run_insilico_pcr(
            fwd_primer=fwd,
            rev_primer="CCCCCCCCCCCCCCCCC",
            pair_name="Inverted_Test",
            template_fasta_path=fasta_path,
            params=InSilicoPcrParams(allow_single_primer=True),
        )
        assert len(products) >= 1
        assert products[0].amplicon_type == "single_A"
    finally:
        if os.path.exists(fasta_path):
            os.remove(fasta_path)


def test_inclusion_exclusion_cohort_analysis():
    cohort_eval = InclusionExclusionEvaluator()
    fwd = "ATGGAGGAGCCGCAGTCAGA"
    rev = "CCGCCGGTGTAGGAGCTGCT"

    with tempfile.TemporaryDirectory() as tmpdir:
        inc_path = os.path.join(tmpdir, "target_genome.fasta")
        with open(inc_path, "w") as f:
            f.write(f">Positive_Target\n{TP53_EXON}\n")

        exc_path = os.path.join(tmpdir, "nontarget_genome.fasta")
        with open(exc_path, "w") as f:
            f.write(f">Negative_NonTarget\n{'G' * 300}\n")

        summaries = cohort_eval.evaluate_cohorts(
            primer_pairs=[{"name": "Pair_1", "forward": fwd, "reverse": rev}],
            inclusion_files=[inc_path],
            exclusion_files=[exc_path],
        )

        assert len(summaries) == 1
        s = summaries[0]
        assert s.inclusion_total == 1
        assert s.inclusion_amplified == 1
        assert s.sensitivity_pct == 100.0

        assert s.exclusion_total == 1
        assert s.exclusion_amplified == 0
        assert s.cross_reactivity_pct == 0.0
        assert s.specificity_pct == 100.0


def test_probe_evaluation():
    evaluator = ProbeEvaluator()
    probe_seq = "TCAGGAAACATTTTCAGACCT"
    target_amp = TP53_EXON

    res = evaluator.evaluate_probe("Probe_TP53", probe_seq, target_amp)
    assert res.is_bound is True
    assert res.identity_pct == 100.0
    assert res.mismatches == 0
    assert res.alignment_length == len(probe_seq)


def test_report_exporter():
    with tempfile.TemporaryDirectory() as tmpdir:
        # Mock candidate
        runner = Primer3Runner()
        cands = runner.design_primers(TP53_EXON, Primer3DesignParams(num_return=2))

        csv_path = os.path.join(tmpdir, "candidates.csv")
        PrimerReportExporter.export_candidates_csv(cands, csv_path)
        assert os.path.exists(csv_path)
        assert os.path.getsize(csv_path) > 0

        fasta_path = os.path.join(tmpdir, "primers.fasta")
        PrimerReportExporter.export_candidates_fasta(cands, fasta_path)
        assert os.path.exists(fasta_path)
        with open(fasta_path, "r") as f:
            content = f.read()
            assert ">Pair_1-F" in content
            assert ">Pair_1-R" in content

        json_path = os.path.join(tmpdir, "results.json")
        PrimerReportExporter.export_olc_combined_json(
            run_metadata={"test": "pytest"},
            primer_pairs=[{"name": "Pair_1", "fwd": cands[0].forward.sequence, "rev": cands[0].reverse.sequence}],
            pcr_products=[],
            output_path=json_path
        )
        assert os.path.exists(json_path)

        md_path = os.path.join(tmpdir, "report.md")
        PrimerReportExporter.export_scientific_markdown_report(
            title="PyTest PCR Report",
            target_name="TP53",
            candidates=cands,
            evaluations=[],
            pcr_products=[],
            output_path=md_path
        )
        assert os.path.exists(md_path)
        with open(md_path, "r", encoding="utf-8") as f:
            md_content = f.read()
            assert "Scientific Disclaimer" in md_content


def test_primer_design_gui_view(qapp):
    from genetool.gui.views.primer_design_view import PrimerDesignView

    view = PrimerDesignView()
    assert view.tabs.count() == 8
    assert view.tabs.tabText(0) == "🎯  Primer Design"
    assert view.tabs.tabText(2) == "🧪  In-Silico PCR"
    assert view.tabs.tabText(7) == "📚  Guidance"

    # Test populating demo sequence
    view._on_load_demo_sequence()
    assert "NM_000546.6" in view.txt_template.toPlainText()
