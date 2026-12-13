"""GUI & integration tests for B2: Computational Cloning Designer PySide6 Wizard."""

from __future__ import annotations
import tempfile
from pathlib import Path

import pytest

from genetool.gui.views.cloning_view import CloningDesignerView
from genetool.storage.project import Project


def test_b2_wizard_reproduces_bte401_corrected_and_surfaces_flag_g07(qtbot):
    with tempfile.TemporaryDirectory() as td:
        proj = Project(Path(td) / "proj")
        view = CloningDesignerView(proj)
        qtbot.addWidget(view)

        view._load_preset("bte401-corrected")
        out_dir = Path(td) / "out_corrected"
        view.txt_outdir.setText(str(out_dir))

        req = view.build_request()
        assert req.gene_symbol == "TMEM43"
        assert req.keep_native_stop is False
        assert req.forward_enzyme == ""

        # Execute pipeline synchronously via worker.run() or _on_cloning_finished
        from genetool.cloning.ccd.pipeline import run as run_ccd_pipeline
        result = run_ccd_pipeline(req, progress=lambda *a, **k: None)
        view.show()
        view._on_cloning_finished(result, "")

        assert result["chosen_passed"] is True
        assert Path(result["zip"]).exists()
        assert Path(result["report"]).exists()
        assert not view.lbl_block_banner.isVisible()
        # Restriction route must still surface Gap G-07 notice
        assert view.lbl_flag_banner.isVisible()
        assert "G-07" in view.lbl_flag_banner.text()
        assert view.combo_figures.count() >= 5
        assert view.combo_tables.count() >= 5


def test_b2_wizard_surfaces_block_when_vector_missing(qtbot):
    with tempfile.TemporaryDirectory() as td:
        proj = Project(Path(td) / "proj")
        view = CloningDesignerView(proj)
        qtbot.addWidget(view)
        view.show()

        view._load_preset("bte401-corrected")
        view.txt_vector_file.setText("")  # omit vector -> must trigger BLOCK
        out_dir = Path(td) / "out_blocked"
        view.txt_outdir.setText(str(out_dir))

        req = view.build_request()
        from genetool.cloning.ccd.pipeline import run as run_ccd_pipeline
        result = run_ccd_pipeline(req, progress=lambda *a, **k: None)
        view._on_cloning_finished(result, "")

        assert len(result["blocking"]) > 0
        assert view.lbl_block_banner.isVisible()
        assert "BLOCK" in view.lbl_block_banner.text()


def test_b2_wizard_surfaces_flag_on_bte401_dual_fixture(qtbot):
    with tempfile.TemporaryDirectory() as td:
        proj = Project(Path(td) / "proj")
        view = CloningDesignerView(proj)
        qtbot.addWidget(view)
        view.show()

        view._load_preset("bte401")
        out_dir = Path(td) / "out_dual"
        view.txt_outdir.setText(str(out_dir))

        req = view.build_request()
        from genetool.cloning.ccd.pipeline import run as run_ccd_pipeline
        result = run_ccd_pipeline(req, progress=lambda *a, **k: None)
        view._on_cloning_finished(result, "")

        assert result["chosen_passed"] is False
        assert view.lbl_flag_banner.isVisible()
        assert "FAILED" in view.lbl_flag_banner.text() or "Failed" in view.lbl_flag_banner.text()
