"""Unit and acceptance tests for Alignment, Distance Matrices, Tree Reconstruction, Bootstrap, and ML."""

import math
import pytest
from genetool.core.alignment import AlignmentResult, SequenceAligner
from genetool.core.models import MoleculeType, SequenceRecord
from genetool.core.phylogenetics import DistanceMatrix, PhylogeneticsEngine, PhyloNode


class TestAlignmentAndPhylogenetics:

    def test_needleman_wunsch_alignment(self):
        """Tests global pairwise Needleman-Wunsch algorithm."""
        s1 = "GATTACA"
        s2 = "GCATGCU"
        aln1, aln2, score = SequenceAligner.needleman_wunsch(
            s1, s2, match_score=2.0, mismatch_score=-1.0, gap_penalty=-2.0
        )
        assert len(aln1) == len(aln2)
        assert len(aln1) >= 7
        assert aln1.replace("-", "") == s1
        assert aln2.replace("-", "") == s2

        # Exact match test
        a1, a2, sc = SequenceAligner.needleman_wunsch("AAAA", "AAAA")
        assert a1 == "AAAA"
        assert a2 == "AAAA"
        assert sc == 8.0

    def test_progressive_msa(self):
        """Tests progressive multiple sequence alignment with profile consensus."""
        r1 = SequenceRecord(
            id="SEQ1", accession="SEQ1", accession_version="SEQ1.1",
            molecule_type=MoleculeType.DNA, sequence="ATGCGATCG", length=9, description="Seq 1"
        )
        r2 = SequenceRecord(
            id="SEQ2", accession="SEQ2", accession_version="SEQ2.1",
            molecule_type=MoleculeType.DNA, sequence="ATGCGATCG", length=9, description="Seq 2"
        )
        r3 = SequenceRecord(
            id="SEQ3", accession="SEQ3", accession_version="SEQ3.1",
            molecule_type=MoleculeType.DNA, sequence="ATGTGATCG", length=9, description="Seq 3"
        )

        res = SequenceAligner.progressive_msa([r1, r2, r3])
        assert res.length == 9
        assert len(res.aligned_sequences) == 3
        assert res.aligned_sequences[0] == "ATGCGATCG"
        assert res.aligned_sequences[2] == "ATGTGATCG"
        # Consensus at position 4 should be G (2/3 frequency)
        assert res.consensus[4] == "G"
        assert res.conservation_scores[0] == 1.0  # All 'A'

        # Test formats
        fasta_out = res.to_fasta()
        assert ">SEQ1.1" in fasta_out
        clustal_out = res.to_clustal()
        assert "CLUSTAL" in clustal_out

    def test_codon_aware_msa(self):
        """Tests codon-aware alignment preserving triplet reading frames."""
        # Frame 1 CDS sequences: 12 nt (4 codons)
        # Seq 1: ATG GAG CAG TAA (M E Q *)
        # Seq 2: ATG GAA CAG TAA (M E Q *) - synonymous mutation in codon 2
        # Seq 3: ATG TAA         (M *)     - deletion of 2 codons (6 nt)
        r1 = SequenceRecord(
            id="CDS1", accession="CDS1", accession_version="CDS1.1",
            molecule_type=MoleculeType.DNA, sequence="ATGGAGCAGTAA", length=12
        )
        r2 = SequenceRecord(
            id="CDS2", accession="CDS2", accession_version="CDS2.1",
            molecule_type=MoleculeType.DNA, sequence="ATGGAACAGTAA", length=12
        )
        r3 = SequenceRecord(
            id="CDS3", accession="CDS3", accession_version="CDS3.1",
            molecule_type=MoleculeType.DNA, sequence="ATGTAA", length=6
        )

        res = SequenceAligner.codon_aware_msa([r1, r2, r3], table_id=1)
        assert res.is_codon_aligned is True
        assert res.length % 3 == 0, "Codon alignment length must be a multiple of 3"
        for s in res.aligned_sequences:
            assert len(s) == res.length
        # Seq3 must have a 6-nucleotide gap "------" (two codon triplet gaps), not an arbitrary gap
        assert "------" in res.aligned_sequences[2]

    def test_distance_matrix_calculations(self):
        """Tests p-distance, Jukes-Cantor 1969, Kimura 2-Parameter, and Poisson models."""
        aln = AlignmentResult(
            ids=["TaxonA", "TaxonB", "TaxonC"],
            aligned_sequences=[
                "AAAA",  # TaxonA
                "AAAT",  # TaxonB: 1 difference (p = 0.25)
                "TTTT",  # TaxonC: 4 differences (p = 1.0)
            ],
            length=4
        )

        # 1. p-distance
        dm_p = PhylogeneticsEngine.calculate_distance_matrix(aln, model="p-distance")
        assert dm_p.matrix[0][0] == 0.0
        assert dm_p.matrix[0][1] == 0.25
        assert dm_p.matrix[1][0] == 0.25

        # 2. JC69: d = -3/4 * ln(1 - 4/3 * 0.25) = -0.75 * ln(1 - 0.333333) = -0.75 * ln(0.666667) = ~0.3041
        dm_jc = PhylogeneticsEngine.calculate_distance_matrix(aln, model="jc69")
        expected_jc = -0.75 * math.log(1.0 - (4.0 / 3.0) * 0.25)
        assert abs(dm_jc.matrix[0][1] - expected_jc) < 1e-4

        # 3. K2P: transition vs transversion
        aln_k2p = AlignmentResult(
            ids=["T1", "T2"],
            aligned_sequences=[
                "AGCT",  # T1
                "GGCT",  # T2: A->G transition (P = 1/4 = 0.25, Q = 0)
            ],
            length=4
        )
        dm_k2p = PhylogeneticsEngine.calculate_distance_matrix(aln_k2p, model="k2p")
        assert dm_k2p.matrix[0][1] > 0.0

        # 4. Poisson distance for protein
        prot_aln = AlignmentResult(
            ids=["P1", "P2"],
            aligned_sequences=["MEEQ", "MEEK"],  # 1 diff in 4 aa (p = 0.25)
            length=4
        )
        dm_poiss = PhylogeneticsEngine.calculate_distance_matrix(prot_aln, model="poisson")
        expected_poiss = -math.log(1.0 - 0.25)
        assert abs(dm_poiss.matrix[0][1] - expected_poiss) < 1e-4

    def test_neighbor_joining_and_newick(self):
        """Tests Neighbor-Joining tree construction and Newick round-trip."""
        taxa = ["A", "B", "C", "D"]
        # Additive tree where ((A:0.1, B:0.1):0.2, (C:0.1, D:0.1):0.2)
        # d(A,B) = 0.2, d(C,D) = 0.2
        # d(A,C) = 0.1 + 0.2 + 0.2 + 0.1 = 0.6
        matrix = [
            [0.0, 0.2, 0.6, 0.6],
            [0.2, 0.0, 0.6, 0.6],
            [0.6, 0.6, 0.0, 0.2],
            [0.6, 0.6, 0.2, 0.0],
        ]
        dm = DistanceMatrix(taxa=taxa, matrix=matrix, model="JC69")
        tree = PhylogeneticsEngine.neighbor_joining(dm)

        # Check leaves
        leaves = tree.get_leaves()
        leaf_names = {l.name for l in leaves}
        assert leaf_names == {"A", "B", "C", "D"}

        # Export Newick
        newick_str = tree.to_newick()
        assert "A" in newick_str and "B" in newick_str and "C" in newick_str and "D" in newick_str

        # Import Newick back
        parsed_tree = PhyloNode.from_newick(newick_str)
        parsed_leaf_names = {l.name for l in parsed_tree.get_leaves()}
        assert parsed_leaf_names == {"A", "B", "C", "D"}

    def test_upgma_reconstruction(self):
        """Tests UPGMA ultrametric tree reconstruction."""
        taxa = ["Human", "Chimp", "Gorilla"]
        matrix = [
            [0.0, 0.02, 0.06],
            [0.02, 0.0, 0.06],
            [0.06, 0.06, 0.0],
        ]
        dm = DistanceMatrix(taxa=taxa, matrix=matrix, model="p-distance")
        tree = PhylogeneticsEngine.upgma(dm)
        assert len(tree.get_leaves()) == 3

    def test_bootstrap_tree(self):
        """Tests non-parametric bootstrap resampling for tree support."""
        aln = AlignmentResult(
            ids=["Taxon1", "Taxon2", "Taxon3", "Taxon4"],
            aligned_sequences=[
                "ATGCATGCATGCATGC",
                "ATGCATGCATGCATGC",  # Identical to Taxon1
                "CCGTCCGTCCGTCCGT",
                "CCGTCCGTCCGTCCGT",  # Identical to Taxon3
            ],
            length=16
        )
        boot_tree = PhylogeneticsEngine.bootstrap_tree(aln, method="nj", model="p-distance", replicates=15)
        assert len(boot_tree.get_leaves()) == 4
        # Verify bootstrap values exist on at least one internal node
        all_nodes = PhylogeneticsEngine._get_all_nodes(boot_tree)
        internal_nodes = [n for n in all_nodes if not n.is_leaf and n.parent is not None]
        assert any(n.bootstrap is not None for n in internal_nodes)

    def test_maximum_likelihood_felsenstein(self):
        """Tests Felsenstein's pruning algorithm for tree log-likelihood evaluation and AIC/BIC."""
        aln = AlignmentResult(
            ids=["A", "B", "C"],
            aligned_sequences=[
                "ACGTACGT",
                "ACGTACGT",
                "TCGTACGA",
            ],
            length=8
        )
        dm = PhylogeneticsEngine.calculate_distance_matrix(aln, model="jc69")
        tree = PhylogeneticsEngine.neighbor_joining(dm)

        ml_res = PhylogeneticsEngine.calculate_tree_log_likelihood(tree, aln)
        assert "log_likelihood" in ml_res
        assert ml_res["log_likelihood"] < 0.0, "Log-likelihood of alignment under JC69 must be negative"
        assert ml_res["aic"] > 0.0
        assert ml_res["bic"] > 0.0
        assert ml_res["num_taxa"] == 3
        assert ml_res["num_sites"] == 8


def test_newick_quoted_leaf_names_round_trip():
    """Quoted labels (any name with "_") must lose their quotes when parsed.

    The quotes used to stay in the leaf names, so no leaf matched its
    alignment ID and the maximum-likelihood score was always 0.
    """
    from genetool.core.phylogenetics import PhyloNode

    tree = PhyloNode.from_newick("(('NM_000546.6':0.1,'O''Brien_seq':0.2)80:0.05,Plain:0.3);")
    names = sorted(leaf.name for leaf in tree.get_leaves())
    assert names == ["NM_000546.6", "O'Brien_seq", "Plain"]
    again = PhyloNode.from_newick(tree.to_newick())
    assert sorted(leaf.name for leaf in again.get_leaves()) == names


def test_log_likelihood_is_negative_for_real_alignment():
    from genetool.core.alignment import AlignmentResult  # noqa: F401  (import path check)
    from genetool.core.parsers import FastaParser
    from genetool.core.phylo_adapter import align, build_trees, compute_distance_matrix
    from genetool.core.phylogenetics import PhylogeneticsEngine

    fasta = (
        ">seq_A\nATGACCAACATCCGAAAATCACACCCACTAATAAAAATTATCAACCACTCATTCATCGACCTCCCCACCCCATCCAAC\n"
        ">seq_B\nATGACCAACATCCGAAAAACCCACCCACTAATAAAAATTATCAACCACTCATTCATCGACCTCCCCACCCCATCCAAC\n"
        ">seq_C\nATGACCCCAATACGCAAAACCAACCCCCTAATAAAATTAATTAACCACTCATTCATCGACCTCCCCACCCCATCCAAC\n"
        ">seq_D\nATGACAAACATTCGAAAAACCCACCCCCTAATAAAAATTGTAAACAACTCATTTATTGACCTCCCAGCCCCATCTAAT\n"
    )
    aln = align(FastaParser.parse_string(fasta))
    tree = build_trees(compute_distance_matrix(aln, metric="jc69").matrix, methods=("nj",))["nj"]
    assert {leaf.name for leaf in tree.get_leaves()} == set(aln.ids)
    lnl = PhylogeneticsEngine.calculate_tree_log_likelihood(tree, aln)["log_likelihood"]
    assert lnl < -10.0
