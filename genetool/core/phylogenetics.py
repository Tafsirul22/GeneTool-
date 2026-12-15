"""Phylogenetics engine: Distance matrices, Neighbor-Joining, UPGMA, Bootstrap, and Maximum Likelihood."""

from __future__ import annotations
import math
import random
import re
from typing import Any, Dict, List, Optional, Set, Tuple
from pydantic import BaseModel, Field
from genetool.core.alignment import AlignmentResult


class PhyloNode:
    """Node in a phylogenetic tree."""

    def __init__(
        self,
        name: Optional[str] = None,
        branch_length: float = 0.0,
        bootstrap: Optional[float] = None,
        children: Optional[List[PhyloNode]] = None
    ):
        self.name = name
        self.branch_length = max(0.0, branch_length)
        self.bootstrap = bootstrap
        self.children: List[PhyloNode] = children or []
        self.parent: Optional[PhyloNode] = None
        for ch in self.children:
            ch.parent = self

    @property
    def is_leaf(self) -> bool:
        return len(self.children) == 0

    def add_child(self, child: PhyloNode) -> None:
        self.children.append(child)
        child.parent = self

    def get_leaves(self) -> List[PhyloNode]:
        if self.is_leaf:
            return [self]
        leaves = []
        for ch in self.children:
            leaves.extend(ch.get_leaves())
        return leaves

    def get_clade_names(self) -> Set[str]:
        return {leaf.name for leaf in self.get_leaves() if leaf.name}

    def to_newick(self, include_branch_lengths: bool = True, include_bootstrap: bool = True) -> str:
        """Serializes tree to standard Newick format."""
        if self.is_leaf:
            res = self.name or ""
            # Quote labels other programs would misread: unquoted "_" means a
            # space in Newick, and ":,;()[]'" or spaces would break the file.
            if res and not all(c.isalnum() or c in ".-" for c in res):
                res = "'" + res.replace("'", "''") + "'"
        else:
            sub = ",".join(ch.to_newick(include_branch_lengths, include_bootstrap) for ch in self.children)
            res = f"({sub})"
            if include_bootstrap and self.bootstrap is not None:
                res += f"{int(self.bootstrap) if self.bootstrap.is_integer() else f'{self.bootstrap:.1f}'}"

        if include_branch_lengths and self.branch_length is not None and self.parent is not None:
            res += f":{self.branch_length:.6f}"

        return res

    @classmethod
    def from_newick(cls, newick_str: str) -> PhyloNode:
        """Parses a Newick format string into a PhyloNode tree."""
        s = newick_str.strip().rstrip(";")
        return cls._parse_newick_token(s)

    @classmethod
    def _parse_newick_token(cls, token: str) -> PhyloNode:
        token = token.strip()
        if not token.startswith("("):
            # Leaf node: e.g. "TaxonA:0.123" or "'NM_000546.6':0.123".
            # Newick quotes labels that contain underscores or punctuation
            # ('' is an escaped quote). Keeping the quotes made every leaf
            # name differ from its alignment ID, so likelihoods came out 0.
            if token.startswith("'"):
                i, name_chars = 1, []
                while i < len(token):
                    if token[i] == "'":
                        if token[i + 1:i + 2] == "'":
                            name_chars.append("'")
                            i += 2
                            continue
                        break
                    name_chars.append(token[i])
                    i += 1
                name = "".join(name_chars)
                rest = token[i + 1:].strip()
                bl_text = rest[1:].strip() if rest.startswith(":") else ""
            else:
                parts = token.split(":")
                name = parts[0].strip()
                bl_text = parts[1].strip() if len(parts) > 1 else ""
            bl = float(bl_text) if bl_text else 0.0
            return PhyloNode(name=name, branch_length=bl)

        # Internal node: e.g. "(A:0.1, B:0.2)95:0.05"
        # Find matching closing parenthesis
        level = 0
        split_pos = -1
        children_tokens = []
        inner_start = 1
        for idx, char in enumerate(token):
            if char == "(":
                level += 1
            elif char == ")":
                level -= 1
                if level == 0:
                    split_pos = idx
                    break

        inner = token[1:split_pos]
        after = token[split_pos + 1:].strip()

        # Split inner by comma at level 0
        current = []
        in_level = 0
        for char in inner:
            if char == "(":
                in_level += 1
                current.append(char)
            elif char == ")":
                in_level -= 1
                current.append(char)
            elif char == "," and in_level == 0:
                children_tokens.append("".join(current).strip())
                current = []
            else:
                current.append(char)
        if current:
            children_tokens.append("".join(current).strip())

        # Parse bootstrap and branch length after ')'
        bootstrap = None
        branch_len = 0.0
        if after:
            parts = after.split(":")
            boot_str = parts[0].strip()
            if boot_str:
                try:
                    bootstrap = float(boot_str)
                except ValueError:
                    pass
            if len(parts) > 1:
                try:
                    branch_len = float(parts[1].strip())
                except ValueError:
                    pass

        node = PhyloNode(branch_length=branch_len, bootstrap=bootstrap)
        for child_token in children_tokens:
            ch_node = cls._parse_newick_token(child_token)
            node.add_child(ch_node)
        return node


class DistanceMatrix(BaseModel):
    taxa: List[str]
    matrix: List[List[float]]
    model: str = "p-distance"

    def get_distance(self, taxon1: str, taxon2: str) -> float:
        i = self.taxa.index(taxon1)
        j = self.taxa.index(taxon2)
        return self.matrix[i][j]


class PhylogeneticsEngine:
    """Computes genetic distance matrices, constructs trees (NJ, UPGMA), runs Bootstrap and Maximum Likelihood."""

    @classmethod
    def calculate_distance_matrix(
        cls,
        alignment: AlignmentResult,
        model: str = "p-distance",
    ) -> DistanceMatrix:
        """Calculates pairwise distance matrix from an alignment.
        Supported models:
        - 'p-distance': Uncorrected proportional sequence difference
        - 'jc69': Jukes-Cantor (1969) nucleotide substitution model
        - 'k2p': Kimura 2-Parameter (1980) model (transitions vs transversions)
        - 'poisson': Poisson correction for protein sequences
        """
        seqs = alignment.aligned_sequences
        taxa = alignment.ids
        n = len(seqs)
        aln_len = alignment.length

        matrix = [[0.0] * n for _ in range(n)]

        model_lower = model.lower()
        is_protein_model = model_lower == "poisson"
        valid_alphabet = "ACDEFGHIKLMNPQRSTVWYBXZ" if is_protein_model else "ACGTURYWSKMDVHB"

        for i in range(n):
            for j in range(i + 1, n):
                s1 = seqs[i].upper()
                s2 = seqs[j].upper()

                diffs = 0
                valid_sites = 0
                transitions = 0
                transversions = 0

                for col in range(aln_len):
                    c1 = s1[col]
                    c2 = s2[col]
                    if c1 == "-" or c2 == "-" or c1 not in valid_alphabet or c2 not in valid_alphabet:
                        continue

                    valid_sites += 1
                    if c1 != c2:
                        diffs += 1
                        if not is_protein_model:
                            is_ts = (c1 in "AG" and c2 in "AG") or (c1 in "CTU" and c2 in "CTU")
                            if is_ts:
                                transitions += 1
                            else:
                                transversions += 1

                if valid_sites == 0:
                    dist = 0.0
                else:
                    p = diffs / valid_sites

                    if model_lower == "jc69":
                        # d = -3/4 ln(1 - 4/3 p)
                        if p >= 0.75:
                            dist = 3.0  # Saturation ceiling
                        else:
                            dist = -0.75 * math.log(max(1e-10, 1.0 - (4.0 / 3.0) * p))

                    elif model_lower == "k2p":
                        P = transitions / valid_sites
                        Q = transversions / valid_sites
                        val1 = 1.0 - 2.0 * P - Q
                        val2 = 1.0 - 2.0 * Q
                        if val1 <= 0.0 or val2 <= 0.0:
                            dist = 3.0  # Saturation
                        else:
                            dist = -0.5 * math.log(max(1e-10, val1)) - 0.25 * math.log(max(1e-10, val2))

                    elif model_lower == "poisson":
                        # d = -ln(1 - p)
                        if p >= 0.99:
                            dist = 5.0
                        else:
                            dist = -math.log(max(1e-10, 1.0 - p))

                    else:  # p-distance
                        dist = p

                matrix[i][j] = round(max(0.0, dist), 6)
                matrix[j][i] = matrix[i][j]

        return DistanceMatrix(taxa=taxa, matrix=matrix, model=model)

    @classmethod
    def neighbor_joining(cls, dist_matrix: DistanceMatrix) -> PhyloNode:
        """Constructs a phylogenetic tree using the Neighbor-Joining (NJ) algorithm (Saitou & Nei 1987)."""
        taxa = list(dist_matrix.taxa)
        n = len(taxa)

        if n == 0:
            return PhyloNode(name="Empty")
        if n == 1:
            return PhyloNode(name=taxa[0], branch_length=0.0)
        if n == 2:
            root = PhyloNode()
            d = dist_matrix.matrix[0][1]
            root.add_child(PhyloNode(name=taxa[0], branch_length=d / 2.0))
            root.add_child(PhyloNode(name=taxa[1], branch_length=d / 2.0))
            return root

        # Active nodes and distance dictionary
        nodes = {t: PhyloNode(name=t) for t in taxa}
        active_taxa = list(taxa)
        d_table: Dict[Tuple[str, str], float] = {}

        for i in range(n):
            for j in range(n):
                d_table[(taxa[i], taxa[j])] = dist_matrix.matrix[i][j]

        cluster_id = 1
        while len(active_taxa) > 2:
            k = len(active_taxa)

            # 1. Net divergence r_i
            r: Dict[str, float] = {}
            for t_i in active_taxa:
                r[t_i] = sum(d_table[(t_i, t_j)] for t_j in active_taxa if t_j != t_i)

            # 2. Transformed matrix M_ij
            min_m = float("inf")
            best_pair = (active_taxa[0], active_taxa[1])

            for i in range(k):
                t_i = active_taxa[i]
                for j in range(i + 1, k):
                    t_j = active_taxa[j]
                    m_val = (k - 2) * d_table[(t_i, t_j)] - r[t_i] - r[t_j]
                    if m_val < min_m:
                        min_m = m_val
                        best_pair = (t_i, t_j)

            ti, tj = best_pair

            # 3. Branch lengths to new internal node
            d_ij = d_table[(ti, tj)]
            v_i = 0.5 * d_ij + (r[ti] - r[tj]) / (2.0 * (k - 2))
            v_j = d_ij - v_i

            # Ensure non-negative branch lengths
            v_i = max(0.0001, v_i)
            v_j = max(0.0001, v_j)

            new_name = f"Node_{cluster_id}"
            cluster_id += 1

            new_node = PhyloNode(name=new_name)
            node_i = nodes[ti]
            node_j = nodes[tj]
            node_i.branch_length = v_i
            node_j.branch_length = v_j
            new_node.add_child(node_i)
            new_node.add_child(node_j)
            nodes[new_name] = new_node

            # 4. Update distance table for new node
            for tk in active_taxa:
                if tk not in (ti, tj):
                    d_uk = 0.5 * (d_table[(ti, tk)] + d_table[(tj, tk)] - d_ij)
                    d_table[(new_name, tk)] = max(0.0, d_uk)
                    d_table[(tk, new_name)] = d_table[(new_name, tk)]

            active_taxa.remove(ti)
            active_taxa.remove(tj)
            active_taxa.append(new_name)

        # Final 2 taxa connected to root
        t1, t2 = active_taxa[0], active_taxa[1]
        final_d = d_table[(t1, t2)]
        root = PhyloNode(name="Root")
        n1 = nodes[t1]
        n2 = nodes[t2]
        n1.branch_length = max(0.0001, final_d / 2.0)
        n2.branch_length = max(0.0001, final_d / 2.0)
        root.add_child(n1)
        root.add_child(n2)
        return root

    @classmethod
    def upgma(cls, dist_matrix: DistanceMatrix) -> PhyloNode:
        """Constructs a phylogenetic tree using UPGMA (Unweighted Pair Group Method with Arithmetic Mean)."""
        taxa = list(dist_matrix.taxa)
        n = len(taxa)

        if n <= 2:
            return cls.neighbor_joining(dist_matrix)

        clusters: Dict[str, List[str]] = {t: [t] for t in taxa}
        nodes: Dict[str, PhyloNode] = {t: PhyloNode(name=t) for t in taxa}
        node_heights: Dict[str, float] = {t: 0.0 for t in taxa}

        d_table: Dict[Tuple[str, str], float] = {}
        for i in range(n):
            for j in range(n):
                d_table[(taxa[i], taxa[j])] = dist_matrix.matrix[i][j]

        cluster_names = list(taxa)
        cluster_id = 1

        while len(cluster_names) > 1:
            # Find closest pair
            min_d = float("inf")
            best_pair = (cluster_names[0], cluster_names[1])

            for i in range(len(cluster_names)):
                c1 = cluster_names[i]
                for j in range(i + 1, len(cluster_names)):
                    c2 = cluster_names[j]
                    if d_table[(c1, c2)] < min_d:
                        min_d = d_table[(c1, c2)]
                        best_pair = (c1, c2)

            c1, c2 = best_pair
            new_height = min_d / 2.0
            new_name = f"Cluster_{cluster_id}"
            cluster_id += 1

            new_node = PhyloNode(name=new_name)
            node1 = nodes[c1]
            node2 = nodes[c2]
            node1.branch_length = max(0.0001, new_height - node_heights[c1])
            node2.branch_length = max(0.0001, new_height - node_heights[c2])
            new_node.add_child(node1)
            new_node.add_child(node2)

            nodes[new_name] = new_node
            node_heights[new_name] = new_height
            clusters[new_name] = clusters[c1] + clusters[c2]

            # Calculate distances to new cluster
            for c_k in cluster_names:
                if c_k not in (c1, c2):
                    len_c1 = len(clusters[c1])
                    len_c2 = len(clusters[c2])
                    d_new_k = (len_c1 * d_table[(c1, c_k)] + len_c2 * d_table[(c2, c_k)]) / (len_c1 + len_c2)
                    d_table[(new_name, c_k)] = d_new_k
                    d_table[(c_k, new_name)] = d_new_k

            cluster_names.remove(c1)
            cluster_names.remove(c2)
            cluster_names.append(new_name)

        return nodes[cluster_names[0]]

    @classmethod
    def bootstrap_tree(
        cls,
        alignment: AlignmentResult,
        method: str = "nj",
        model: str = "p-distance",
        replicates: int = 100,
        use_skbio: bool = False,
    ) -> PhyloNode:
        """Estimates branch support by non-parametric bootstrap resampling of alignment columns."""
        m_key = method.lower()

        def _build(aln: AlignmentResult) -> PhyloNode:
            if use_skbio or m_key == "bme":
                from genetool.core.phylo_adapter import build_trees, compute_distance_matrix
                d_res = compute_distance_matrix(aln, metric=model)
                return build_trees(d_res.matrix, methods=(m_key,))[m_key]
            dm = cls.calculate_distance_matrix(aln, model=model)
            return cls.neighbor_joining(dm) if m_key == "nj" else cls.upgma(dm)

        # 1. Build original tree
        main_tree = _build(alignment)

        if replicates <= 0 or len(alignment.ids) <= 3:
            return main_tree

        # Collect clades from main tree
        clades_count: Dict[frozenset, int] = {}
        all_main_nodes = cls._get_all_nodes(main_tree)

        # 2. Resample alignment columns with replacement
        aln_len = alignment.length
        num_seqs = len(alignment.ids)

        for _ in range(replicates):
            col_indices = [random.randint(0, aln_len - 1) for _ in range(aln_len)]
            pseudo_seqs = ["".join(alignment.aligned_sequences[s_idx][col] for col in col_indices) for s_idx in range(num_seqs)]

            pseudo_aln = AlignmentResult(
                ids=alignment.ids,
                aligned_sequences=pseudo_seqs,
                length=aln_len,
                metadata=dict(alignment.metadata),
            )
            rep_tree = _build(pseudo_aln)

            # Record clades in replicate tree
            rep_nodes = cls._get_all_nodes(rep_tree)
            for rnode in rep_nodes:
                if not rnode.is_leaf:
                    clade = frozenset(rnode.get_clade_names())
                    clades_count[clade] = clades_count.get(clade, 0) + 1

        # 3. Assign bootstrap percentages to main tree nodes
        for node in all_main_nodes:
            if not node.is_leaf and node.parent is not None:
                clade = frozenset(node.get_clade_names())
                cnt = clades_count.get(clade, 0)
                node.bootstrap = round((cnt / replicates) * 100.0, 1)

        return main_tree

    @classmethod
    def _get_all_nodes(cls, root: PhyloNode) -> List[PhyloNode]:
        nodes = [root]
        for ch in root.children:
            nodes.extend(cls._get_all_nodes(ch))
        return nodes

    @classmethod
    def calculate_tree_log_likelihood(
        cls,
        tree: PhyloNode,
        alignment: AlignmentResult,
        mu: float = 1.0
    ) -> Dict[str, Any]:
        """Calculates Maximum Likelihood log-likelihood (ln L) using Felsenstein's Pruning Algorithm under JC69.
        Returns {log_likelihood: float, aic: float, bic: float, num_taxa: int, num_sites: int, num_branches: int}.
        """
        taxa = alignment.ids
        taxa_seq_map = {t: s.upper() for t, s in zip(taxa, alignment.aligned_sequences)}
        aln_len = alignment.length

        # Count total branches for AIC/BIC
        all_nodes = cls._get_all_nodes(tree)
        num_branches = sum(1 for n in all_nodes if n.parent is not None)

        bases = ["A", "C", "G", "T"]
        log_likelihood = 0.0

        for col in range(aln_len):
            col_chars = {t: taxa_seq_map[t][col] for t in taxa}

            # Felsenstein pruning post-order evaluation
            site_lhood_dict = cls._compute_site_likelihood(tree, col_chars, mu)
            # Prior base frequencies: pi = 0.25 for JC69
            site_prob = 0.25 * sum(site_lhood_dict[b] for b in bases)
            if site_prob > 0.0:
                log_likelihood += math.log(site_prob)
            else:
                log_likelihood += math.log(1e-15)

        # Information criteria: k = num_branches
        k_params = max(1, num_branches)
        aic = 2 * k_params - 2 * log_likelihood
        bic = k_params * math.log(max(1, aln_len)) - 2 * log_likelihood

        return {
            "log_likelihood": round(log_likelihood, 4),
            "aic": round(aic, 4),
            "bic": round(bic, 4),
            "num_taxa": len(taxa),
            "num_sites": aln_len,
            "num_branches": num_branches,
            "substitution_model": "JC69 (Jukes-Cantor 1969)"
        }

    @classmethod
    def _compute_site_likelihood(
        cls,
        node: PhyloNode,
        col_chars: Dict[str, str],
        mu: float
    ) -> Dict[str, float]:
        bases = ["A", "C", "G", "T"]
        if node.is_leaf:
            # Leaf: 1.0 for matching observed base, 0.0 otherwise; if gap/ambiguity: 1.0 for all
            obs = col_chars.get(node.name, "-")
            if obs in bases:
                return {b: (1.0 if b == obs else 0.0) for b in bases}
            return {b: 1.0 for b in bases}

        # Internal node: product over children
        # P_ij(t) for JC69:
        # Match: 0.25 + 0.75 * exp(-4/3 * t)
        # Change: 0.25 - 0.25 * exp(-4/3 * t)
        child_vectors = []
        for ch in node.children:
            ch_vec = cls._compute_site_likelihood(ch, col_chars, mu)
            t = max(0.0001, ch.branch_length)
            exp_term = math.exp(-4.0 / 3.0 * mu * t)
            p_match = 0.25 + 0.75 * exp_term
            p_diff = 0.25 - 0.25 * exp_term

            # Transition sum for parent state
            parent_probs = {}
            for b_parent in bases:
                sum_p = 0.0
                for b_child in bases:
                    trans_p = p_match if b_parent == b_child else p_diff
                    sum_p += trans_p * ch_vec[b_child]
                parent_probs[b_parent] = sum_p

            child_vectors.append(parent_probs)

        # Multiply over all children
        result = {}
        for b in bases:
            prod = 1.0
            for cv in child_vectors:
                prod *= cv[b]
            result[b] = prod

        return result
