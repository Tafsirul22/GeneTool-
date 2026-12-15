"""Primer panel CSV import."""

from pathlib import Path

from genetool.specificity.panel_importer import PanelImporter


def test_paired_csv_with_punctuation_in_notes(tmp_path: Path) -> None:
    """A notes column with commas and semicolons used to crash the importer.

    The CSV sniffer could not settle on a delimiter, and its fallback then
    referred to an undefined name. The extension's delimiter is now used
    whenever the header row contains it.
    """
    csv_file = tmp_path / "panel.csv"
    csv_file.write_text(
        "pair_id,gene,forward_sequence,reverse_sequence,product_size,note\n"
        'P1,N,GCAGTCAAGCCTCTTCTCGT,CAAGCAGCAGCAAAGCAAGA,138,"one amplicon; expected"\n'
        'P2,TP53,TGAAGCTCCCAGAATGCCAG,GGGAGTACGTGCAAGTCACA,200,"control, no product"\n',
        encoding="utf-8",
    )
    res = PanelImporter.import_file(csv_file)
    assert not res.errors
    assert len(res.pairs) == 2
    assert len(res.primers) == 4
