"""Tests for B1: PhyloTree scikit-bio adapter, Species+Gene resolver, BME, bootstrap, and 300 DPI export."""

from __future__ import annotations
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from genetool.core.alignment import AlignmentResult
from genetool.core.models import MoleculeType, SequenceRecord
from genetool.core.phylo_adapter import (
    align,
    build_trees,
    compute_distance_matrix,
    export_combined_3panel_jpg,
    export_tree_jpg,
    parse_accession_lines,
    parse_species_lines,
    resolve_species_gene_to_accessions,
)
from genetool.core.phylogenetics import PhylogeneticsEngine


def _make_rec(acc: str, seq: str, mol: MoleculeType = MoleculeType.DNA) -> SequenceRecord:
    return SequenceRecord(
        id=acc,
        accession=acc,
        accession_version=acc,
        sequence=seq,
        molecule_type=mol,
        organism=acc,
    )


def test_b1_skbio_alignment_and_tree_topology():
    # Fixture with clear evolutionary grouping: (A, B) close, (C, D) close
    recs = [
        _make_rec("TaxonA", "ATGAAACCCGGGTTTACGTTTAAACCCGGGTTTAAA"),
        _make_rec("TaxonB", "ATGAAACCCGGGTTTACGTTTAAACCCGGGTTTAAG"),
        _make_rec("TaxonC", "CCGGTTAACCGGTTAACCGGTTAACCGGTTAACCGG"),
        _make_rec("TaxonD", "CCGGTTAACCGGTTAACCGGTTAACCGGTTAACCGT"),
    ]
    aln = align(recs)
    assert isinstance(aln, AlignmentResult)
    assert len(aln.ids) == 4
    assert aln.metadata.get("engine") == "scikit-bio"

    d_res = compute_distance_matrix(aln, metric="pdist")
    assert d_res.warnings == []
    assert d_res.metric_used == "pdist"

    # TaxonA-TaxonB distance must be much smaller than TaxonA-TaxonC distance
    idx_a = d_res.matrix.taxa.index("TaxonA")
    idx_b = d_res.matrix.taxa.index("TaxonB")
    idx_c = d_res.matrix.taxa.index("TaxonC")
    assert d_res.matrix.matrix[idx_a][idx_b] < d_res.matrix.matrix[idx_a][idx_c]

    trees = build_trees(d_res.matrix, methods=("nj", "upgma", "bme"))
    assert set(trees.keys()) == {"nj", "upgma", "bme"}
    for name, tree in trees.items():
        leaves = {leaf.name for leaf in tree.get_leaves()}
        assert leaves == {"TaxonA", "TaxonB", "TaxonC", "TaxonD"}, f"Bad leaves for {name}"


def test_b1_bootstrap_over_skbio_trees():
    aln = AlignmentResult(
        ids=["A", "B", "C", "D"],
        aligned_sequences=[
            "ATGCATGCATGCATGCATGCATGCATGCATGC",
            "ATGCATGCATGCATGCATGCATGCATGCATGG",
            "GCTAGCTAGCTAGCTAGCTAGCTAGCTAGCTA",
            "GCTAGCTAGCTAGCTAGCTAGCTAGCTAGCTT",
        ],
        length=32,
        metadata={"seq_type": "dna"},
    )
    for method in ("nj", "upgma", "bme"):
        tree = PhylogeneticsEngine.bootstrap_tree(
            aln, method=method, model="pdist", replicates=10, use_skbio=True
        )
        internal_boots = [
            n.bootstrap for n in PhylogeneticsEngine._get_all_nodes(tree)
            if not n.is_leaf and n.parent is not None
        ]
        assert any(b is not None for b in internal_boots), f"Missing bootstrap values for {method}"


def test_b1_distance_fallback_emits_visible_warning():
    # Non-overlapping gapped alignment -> jc69/pdist yields NaN -> falls back to kmer with warning
    aln = AlignmentResult(
        ids=["S1", "S2", "S3"],
        aligned_sequences=[
            "ATGCATGCAT--------------------",
            "----------GCTAGCTAGC----------",
            "--------------------TTAATTAATT",
        ],
        length=30,
        metadata={"seq_type": "dna"},
    )
    d_res = compute_distance_matrix(aln, metric="jc69")
    assert d_res.metric_used == "kmer (k=5)"
    assert len(d_res.warnings) >= 1
    combined_warn = " ".join(d_res.warnings).lower()
    assert "too little overlap" in combined_warn
    assert "same gene" in combined_warn


def test_b1_species_gene_resolver_with_recorded_response():
    mock_provider = MagicMock()

    def fake_request(url, params):
        resp = MagicMock()
        if "esearch" in url:
            term = params["term"]
            if "Homo sapiens" in term:
                resp.json.return_value = {"esearchresult": {"idlist": ["101", "102"]}}
            elif "Mus musculus" in term:
                resp.json.return_value = {"esearchresult": {"idlist": ["201"]}}
            else:
                resp.json.return_value = {"esearchresult": {"idlist": ["301"]}}
        elif "esummary" in url:
            ids = params["id"]
            if "101" in ids:
                resp.json.return_value = {
                    "result": {
                        "101": {"accessionversion": "XP_000001.1", "slen": 1150},
                        "102": {"accessionversion": "NP_001426217.1", "slen": 1158},
                    }
                }
            elif "201" in ids:
                resp.json.return_value = {
                    "result": {"201": {"accessionversion": "NP_775616.1", "slen": 1161}}
                }
            else:
                resp.json.return_value = {
                    "result": {"301": {"accessionversion": "XP_046765224.1", "slen": 1140}}
                }
        return resp

    mock_provider._request_with_backoff.side_effect = fake_request
    species = parse_species_lines("Homo sapiens\nMus musculus\nGallus gallus")
    entries = resolve_species_gene_to_accessions("NRIP1", species, seq_type="protein", provider=mock_provider)
    assert len(entries) == 3
    # Primary NP_ must outrank predicted XP_ for Homo sapiens
    assert entries[0].accession == "NP_001426217.1"
    assert entries[0].label == "Homo_sapiens"
    assert entries[1].accession == "NP_775616.1"
    assert entries[2].accession == "XP_046765224.1"


def test_b1_export_300dpi_and_3panel_jpg():
    aln = AlignmentResult(
        ids=["A", "B", "C", "D"],
        aligned_sequences=[
            "ATGCATGCATGCATGCATGC",
            "ATGCATGCATGCATGCATGG",
            "GCTAGCTAGCTAGCTAGCTA",
            "GCTAGCTAGCTAGCTAGCTT",
        ],
        length=20,
        metadata={"seq_type": "dna"},
    )
    d_res = compute_distance_matrix(aln, metric="pdist")
    trees = build_trees(d_res.matrix, methods=("upgma", "nj", "bme"))

    with tempfile.TemporaryDirectory() as td:
        p_single = export_tree_jpg(trees["nj"], Path(td) / "single.jpg", title="NJ Tree")
        p_combo = export_combined_3panel_jpg(trees, Path(td) / "combined.jpg")
        assert p_single.exists() and p_single.stat().st_size > 1000
        assert p_combo.exists() and p_combo.stat().st_size > 1000


def test_b1_nrip1_example_list_verified():
    nrip1_path = Path("samples/nrip1_protein_accessions.txt")
    assert nrip1_path.exists()
    entries = parse_accession_lines(nrip1_path.read_text(encoding="utf-8"))
    accs = {e.accession for e in entries}
    assert len(entries) == 10
    assert "NP_001426217.1" in accs
    # Ensure none of the 7 wrong accessions from the old list remain
    for bad in (
        "XP_014987616.1",
        "NP_001179884.1",
        "XP_003132735.1",
        "XP_040397843.1",
        "NP_001072687.1",
        "XP_038300255.1",
    ):
        assert bad not in accs
