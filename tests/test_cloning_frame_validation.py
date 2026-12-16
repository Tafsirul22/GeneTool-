"""Regression tests for Cloning Designer construct frame validation and detail wording."""

from __future__ import annotations
import csv
import sys
import tempfile
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "ccd" / "marker" / "fixtures"
CLONING_ROOT = Path(__file__).resolve().parent.parent / "genetool" / "cloning"
if str(CLONING_ROOT) not in sys.path:
    sys.path.insert(0, str(CLONING_ROOT))


def _read_validation_csv(outdir: str | Path) -> dict[str, tuple[str, str]]:
    csv_path = Path(outdir) / "tables" / "construct_validation.csv"
    rows: dict[str, tuple[str, str]] = {}
    with open(csv_path, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rows[row["check"]] = (row["result"], row["detail"])
    return rows


def test_bte401_marker_preset_fails_frame_and_tags():
    from ccd.inputs import CloningRequest
    from ccd.pipeline import run

    with tempfile.TemporaryDirectory() as td:
        req = CloningRequest(
            project_name="bte401_marker_reg",
            gene_symbol="TMEM43",
            organism="Homo sapiens",
            accession=str(FIXTURES / "NM_024334.gb"),
            vector_name="pET-28a(+) derivative",
            vector_file=str(FIXTURES / "OL989372_pET28a_derivative.gb"),
            forward_enzyme="XbaI",
            reverse_enzyme="XhoI",
            keep_native_stop=True,
            outdir=td,
        )
        res = run(req, progress=lambda *a, **k: None)
        checks = _read_validation_csv(res["outdir"])

        assert checks["open reading frame"][0] == "FAIL"
        assert "0 bp short of insert end" not in checks["open reading frame"][1]
        assert checks["insert translated in frame"][0] == "FAIL"
        assert checks["insert protein present in the reading frame"][0] == "FAIL"
        assert checks["N-terminal tag in frame"][0] == "FAIL"
        assert checks["C-terminal tag fused"][0] == "FAIL"


def test_bte401_corrected_preset_passes_frame_and_protein():
    from ccd.inputs import CloningRequest
    from ccd.pipeline import run

    with tempfile.TemporaryDirectory() as td:
        req = CloningRequest(
            project_name="bte401_corrected_reg",
            gene_symbol="TMEM43",
            organism="Homo sapiens",
            accession=str(FIXTURES / "NM_024334.gb"),
            vector_name="pET-28a(+) derivative",
            vector_file=str(FIXTURES / "OL989372_pET28a_derivative.gb"),
            forward_enzyme="",
            reverse_enzyme="",
            keep_native_stop=False,
            outdir=td,
        )
        res = run(req, progress=lambda *a, **k: None)
        checks = _read_validation_csv(res["outdir"])

        assert checks["open reading frame"][0] == "PASS"
        assert checks["insert translated in frame"][0] == "PASS"
        assert checks["insert protein present in the reading frame"][0] == "PASS"
        assert checks["N-terminal tag in frame"][0] == "PASS"
        assert checks["C-terminal tag fused"][0] == "PASS"


def test_downstream_orf_start_reports_truthfully_without_zero_bp_short():
    from ccd.assemble import Construct, validate

    # Construct with insert at 100..219, and a downstream start+stop at 500..562
    insert = "ATG" + ("GCT" * 38) + "TGA"
    prefix = "A" * 99
    middle = "C" * (500 - 1 - (99 + len(insert)))
    downstream_orf = "ATG" + ("GCA" * 19) + "TAA" + ("T" * 100)
    seq = prefix + insert + middle + downstream_orf
    c = Construct(
        name="synthetic_downstream_orf",
        sequence=seq,
        insert_start=100,
        insert_end=99 + len(insert),
        excised="A" * 50,
        excised_len=50,
        upstream_enzyme="XbaI",
        downstream_enzyme="XhoI",
        junction_5="AAAA|ATGG",
        junction_3="TGAC|CCCC",
    )
    validate(
        c,
        vector="A" * 500,
        insert=insert,
        expect_n_tag=False,
        expect_c_tag=False,
        orf_start=500,
    )
    by_name = {row[0]: (row[1], row[2]) for row in c.checks}
    assert by_name["open reading frame"][0] == "FAIL"
    assert "0 bp short of insert end" not in by_name["open reading frame"][1]
    assert "downstream of the insert" in by_name["open reading frame"][1]
    assert by_name["insert translated in frame"][0] == "FAIL"
    assert "upstream of the insert" in by_name["insert translated in frame"][1]
