"""Guards the credit list and the packaging of dynamically imported modules."""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from genetool.credits import DATA_SOURCES, ENGINES, engines_for, powered_by, summary_line

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "packaging" / "genetool.spec"


def test_every_engine_is_installed_and_names_a_real_version():
    for engine in ENGINES:
        assert engine.version(), f"{engine.name} ({engine.dist}) reports no version"


def test_every_engine_carries_a_licence_and_a_home():
    for engine in ENGINES:
        assert engine.licence.strip(), f"{engine.name} has no licence recorded"
        assert engine.url.startswith("https://"), f"{engine.name} has no https home"
        assert engine.what.strip(), f"{engine.name} does not say what it does"


def test_engine_pages_exist_in_the_window():
    from genetool.gui.main_window import MainWindow

    for engine in ENGINES:
        if engine.page:
            assert engine.page in MainWindow.PAGES, f"{engine.name} credits an unknown page"


def test_primer_design_credits_primer3():
    line = powered_by("primer_design")
    assert "Primer3" in line
    assert engines_for("primer_design")


def test_summary_line_names_several_projects():
    assert summary_line().startswith("Built on ")
    assert summary_line().count(",") >= 3


def test_data_sources_are_named_with_terms():
    assert DATA_SOURCES
    for name, what, url in DATA_SOURCES:
        assert name and what and url.startswith("https://")


def test_notices_file_is_current():
    """THIRD_PARTY_NOTICES.md is generated; a stale one would mislead."""
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    for engine in ENGINES:
        assert engine.name in notices, f"{engine.name} is missing from the notices"


@pytest.mark.parametrize("module", [
    "skbio.io.format.fasta",
    "skbio.io.format.newick",
    "skbio.io.format.clustal",
])
def test_skbio_dynamic_formats_import(module):
    """The frozen build failed on these: skbio imports them only at runtime."""
    assert importlib.import_module(module) is not None


def test_spec_collects_skbio():
    """Without this the packaged app raises No module named 'skbio.io.format'."""
    spec = SPEC.read_text(encoding="utf-8")
    assert "collect_submodules('skbio')" in spec
    assert "collect_data_files('skbio')" in spec
