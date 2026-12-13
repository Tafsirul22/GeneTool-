"""Phylogenetics & Alignment Engine Adapter (powered by scikit-bio).

Provides a reversible adapter around scikit-bio (`multi_align_prot`,
`multi_align_nucl`, `align_dists`, `nj`, `upgma`, `bme`) and matplotlib
300 DPI tree rendering, while returning GeneTool-native types (`AlignmentResult`,
`DistanceMatrix`, `PhyloNode`).

All heavy scientific imports (`skbio`, `matplotlib`) are loaded lazily on first
use so GeneTool workstation startup remains fast.

Ported and adapted from PhyloTree (BSD-3-Clause) with:
- All NCBI network calls routed through GeneTool's `NCBIProvider`
  (token-bucket rate limiting, Windows Credential Manager API key,
  exponential backoff, and `defusedxml`).
- Explicit, non-silent warnings when a distance metric falls back due to NaN/Inf.
"""

from __future__ import annotations
import csv
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from genetool.core.alignment import AlignmentResult
from genetool.core.models import MoleculeType, SequenceRecord
from genetool.core.phylogenetics import DistanceMatrix, PhyloNode

logger = logging.getLogger(__name__)

PROTEIN_PREFIXES = ("NP_", "XP_", "WP_", "AP_", "YP_", "ZP_")
NUCCORE_PREFIXES = ("NM_", "XM_", "NR_", "XR_", "NC_", "NG_", "NT_", "NW_", "NZ_")


@dataclass
class AccessionEntry:
    accession: str
    label: Optional[str] = None


@dataclass
class DistanceResult:
    """Adapter distance result carrying explicit fallback warnings."""
    matrix: DistanceMatrix
    metric_used: str
    requested_metric: str
    warnings: List[str] = field(default_factory=list)


def parse_accession_lines(text: str) -> List[AccessionEntry]:
    """Parse lines of 'ACCESSION' or 'ACCESSION,Label' / 'ACCESSION Label'."""
    entries: List[AccessionEntry] = []
    seen: set[str] = set()
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = re.split(r"[\s,;]+", line, maxsplit=1)
        acc = parts[0].strip()
        if not acc:
            continue
        label = parts[1].strip() if len(parts) > 1 and parts[1].strip() else None
        if acc not in seen:
            seen.add(acc)
            entries.append(AccessionEntry(accession=acc, label=label))
    return entries


def parse_species_lines(text: str) -> List[str]:
    """Parse one species name per line."""
    species: List[str] = []
    seen: set[str] = set()
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower() not in seen:
            seen.add(line.lower())
            species.append(line)
    return species


def infer_seq_type(entries: List[AccessionEntry]) -> str:
    """Infer 'protein' or 'dna' from accession prefixes."""
    prot_hits = sum(1 for e in entries if e.accession.upper().startswith(PROTEIN_PREFIXES))
    nucl_hits = sum(1 for e in entries if e.accession.upper().startswith(NUCCORE_PREFIXES))
    if prot_hits > nucl_hits:
        return "protein"
    if nucl_hits > prot_hits:
        return "dna"
    prot_genbank = sum(1 for e in entries if re.match(r"^[A-Z]{3}\d{5}(\.\d+)?$", e.accession.upper()))
    return "protein" if prot_genbank > len(entries) / 2 else "dna"


def _parse_fasta_blocks(fasta_text: str) -> List[Tuple[str, str]]:
    records: List[Tuple[str, str]] = []
    header: Optional[str] = None
    seq_chunks: List[str] = []
    for line in fasta_text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith(">"):
            if header is not None:
                records.append((header, "".join(seq_chunks)))
            header = line[1:].strip()
            seq_chunks = []
        else:
            seq_chunks.append(line)
    if header is not None:
        records.append((header, "".join(seq_chunks)))
    return records


def _extract_label_from_header(header: str, fallback_acc: str) -> str:
    m_org = re.search(r"\[([^\[\]]+)\]\s*$", header)
    if m_org:
        org = re.sub(r"\s+", "_", m_org.group(1).strip())
        return f"{org}_{fallback_acc}"
    parts = header.split()
    if len(parts) >= 3 and parts[1][0].isupper() and parts[2][0].islower():
        return f"{parts[1]}_{parts[2]}_{fallback_acc}"
    return fallback_acc


def _extract_longest_orf(seq_str: str) -> str:
    seq_upper = seq_str.upper().replace("U", "T")
    best = ""
    for frame in range(3):
        for m in re.finditer(r"ATG(?:[ACGT]{3})*?(?:TAA|TAG|TGA)", seq_upper[frame:]):
            if m.start() % 3 == 0 and len(m.group(0)) > len(best):
                best = m.group(0)
    return best


def _get_ncbi_provider(provider: Any = None) -> Any:
    if provider is not None:
        return provider
    from genetool.providers.ncbi import NCBIProvider
    return NCBIProvider(offline_mode=False)


def resolve_species_gene_to_accessions(
    gene_name: str,
    species_list: List[str],
    seq_type: str = "protein",
    provider: Any = None,
    log: Callable[[str], None] = logger.info,
) -> List[AccessionEntry]:
    """Search NCBI Protein or Nucleotide for each species + gene via GeneTool's NCBIProvider."""
    gene = gene_name.strip()
    if not gene:
        raise ValueError("Please enter a gene name (e.g. NRIP1).")
    if len(species_list) < 3:
        raise ValueError("Please enter at least 3 species names.")

    ncbi = _get_ncbi_provider(provider)
    from genetool.providers.ncbi import NCBI_BASE_URL

    db = "protein" if seq_type == "protein" else "nuccore"
    preferred_prefixes = ("NP_", "XP_") if db == "protein" else ("NM_", "XM_")
    entries: List[AccessionEntry] = []

    log(f"Searching NCBI {db} for gene '{gene}' across {len(species_list)} species...")
    for sp in species_list:
        base_term = f'{gene}[Gene] AND "{sp}"[Organism]'
        if db == "nuccore":
            base_term += " AND biomol_mrna[PROP]"

        ids: List[str] = []
        for term in (f"{base_term} AND refseq[filter]", base_term):
            resp = ncbi._request_with_backoff(
                f"{NCBI_BASE_URL}/esearch.fcgi",
                {"db": db, "term": term, "retmode": "json", "retmax": "10"},
            )
            ids = resp.json().get("esearchresult", {}).get("idlist", [])
            if ids:
                break

        if not ids:
            log(f"  {sp}: NOT FOUND (skipped)")
            continue

        s_resp = ncbi._request_with_backoff(
            f"{NCBI_BASE_URL}/esummary.fcgi",
            {"db": db, "id": ",".join(ids), "retmode": "json"},
        )
        summary_res = s_resp.json().get("result", {})

        candidates: List[Tuple[int, int, str]] = []
        for uid in ids:
            doc = summary_res.get(uid)
            if not isinstance(doc, dict):
                continue
            acc = doc.get("accessionversion") or doc.get("caption") or ""
            slen = int(doc.get("slen") or 0)
            if not acc:
                continue
            if acc.startswith(preferred_prefixes[0]):
                tier = 2
            elif acc.startswith(preferred_prefixes[1]):
                tier = 1
            else:
                tier = 0
            candidates.append((tier, slen, acc))

        if not candidates:
            log(f"  {sp}: no valid accession summary (skipped)")
            continue

        candidates.sort(reverse=True)
        _, best_len, best_acc = candidates[0]
        sp_label = re.sub(r"\s+", "_", sp)
        unit = "aa" if db == "protein" else "nt"
        log(f"  {sp} -> {best_acc} ({best_len} {unit})")
        entries.append(AccessionEntry(accession=best_acc, label=sp_label))

    if len(entries) < 3:
        raise ValueError(f"Only {len(entries)} species returned valid sequences; at least 3 are required.")
    return entries


def fetch_sequences_from_ncbi(
    entries: List[AccessionEntry],
    seq_type: str,
    auto_cds: bool = True,
    provider: Any = None,
    log: Callable[[str], None] = logger.info,
) -> List[Tuple[str, str, str]]:
    """Fetch sequences from NCBI E-utilities efetch via GeneTool's NCBIProvider."""
    ncbi = _get_ncbi_provider(provider)
    from genetool.providers.ncbi import NCBI_BASE_URL

    db = "protein" if seq_type == "protein" else "nuccore"
    accs = [e.accession for e in entries]
    label_map = {e.accession.split(".")[0].upper(): e.label for e in entries}

    log(f"Fetching {len(accs)} {db} accession(s) from NCBI...")
    params = {
        "db": db,
        "id": ",".join(accs),
        "rettype": "fasta",
        "retmode": "text",
    }
    resp = ncbi._request_with_backoff(f"{NCBI_BASE_URL}/efetch.fcgi", params)
    raw_records = _parse_fasta_blocks(resp.text)
    if not raw_records:
        raise RuntimeError(
            "NCBI returned no sequences. Check that the accession numbers match the selected sequence type."
        )

    cds_by_parent: Dict[str, str] = {}
    if db == "nuccore" and auto_cds and any(len(seq) > 5000 for _, seq in raw_records):
        log("Long mRNA/nucleotide records (>5,000 nt) detected; fetching annotated CDS from NCBI...")
        cds_params = {**params, "rettype": "fasta_cds_na"}
        cds_resp = ncbi._request_with_backoff(f"{NCBI_BASE_URL}/efetch.fcgi", cds_params)
        if cds_resp.status_code == 200:
            for hdr, seq in _parse_fasta_blocks(cds_resp.text):
                m_acc = re.search(r"lcl\|([A-Za-z0-9_]+?)(?:\.\d+)?_cds_", hdr)
                if m_acc:
                    parent = m_acc.group(1).upper()
                    if parent not in cds_by_parent or len(seq) > len(cds_by_parent[parent]):
                        cds_by_parent[parent] = seq

    results: List[Tuple[str, str, str]] = []
    used_labels: Dict[str, int] = {}

    for header, seq in raw_records:
        acc_token = header.split()[0].split("|")[-1]
        acc_base = acc_token.split(".")[0].upper()
        custom_label = label_map.get(acc_base)
        final_label = custom_label or _extract_label_from_header(header, acc_token)

        if final_label in used_labels:
            used_labels[final_label] += 1
            final_label = f"{final_label}_{used_labels[final_label]}"
        else:
            used_labels[final_label] = 1

        final_seq = seq.upper()
        if db == "nuccore":
            final_seq = final_seq.replace("U", "T")
            if auto_cds and len(final_seq) > 5000:
                if acc_base in cds_by_parent and len(cds_by_parent[acc_base]) >= 150:
                    final_seq = cds_by_parent[acc_base].upper().replace("U", "T")
                    log(f"  {final_label}: using NCBI annotated CDS ({len(final_seq)} nt)")
                else:
                    orf = _extract_longest_orf(final_seq)
                    if len(orf) >= 150:
                        final_seq = orf
                        log(f"  {final_label}: extracted longest ORF ({len(final_seq)} nt)")
                    else:
                        log(f"  {final_label}: no long ORF found, using full sequence ({len(final_seq)} nt)")
            else:
                log(f"  {final_label}: {len(final_seq)} nt")
        else:
            log(f"  {final_label}: {len(final_seq)} aa")

        results.append((final_label, acc_token, final_seq))

    return results


# =============================================================================
# Engine Adapter: Alignment, Distances, and Trees (Lazy scikit-bio)
# =============================================================================

def align(
    records: Sequence[SequenceRecord],
    on_progress: Optional[Callable[[int, int, str], None]] = None,
) -> AlignmentResult:
    """Aligns 2+ DNA/RNA or Protein SequenceRecords using scikit-bio multi_align."""
    if len(records) < 2:
        raise ValueError("At least 2 sequences are required for multiple sequence alignment.")

    from skbio import DNA, Protein, TabularMSA
    from skbio.alignment import multi_align_nucl, multi_align_prot

    is_prot = any(
        r.molecule_type == MoleculeType.PROTEIN or str(r.molecule_type).upper() == "PROTEIN"
        for r in records
    )
    seq_cls = Protein if is_prot else DNA

    if on_progress:
        on_progress(1, 3, f"Preparing {len(records)} sequences for scikit-bio alignment...")

    skbio_seqs = []
    ids: List[str] = []
    descriptions: List[str] = []
    seen_ids: Dict[str, int] = {}

    for rec in records:
        base_id = (rec.accession_version or rec.accession or rec.id or "seq").strip()
        if base_id in seen_ids:
            seen_ids[base_id] += 1
            uid = f"{base_id}_{seen_ids[base_id]}"
        else:
            seen_ids[base_id] = 1
            uid = base_id
        ids.append(uid)
        descriptions.append(rec.description or "")
        seq_str = rec.sequence.upper().replace("-", "").replace(".", "")
        if not is_prot:
            seq_str = seq_str.replace("U", "T")
        skbio_seqs.append(seq_cls(seq_str, metadata={"id": uid}))

    if on_progress:
        on_progress(2, 3, f"Running scikit-bio {'protein' if is_prot else 'nucleotide'} MSA...")

    align_res = multi_align_prot(skbio_seqs) if is_prot else multi_align_nucl(skbio_seqs)
    msa = TabularMSA.from_path_seqs(align_res.path, skbio_seqs)
    msa.index = ids

    aligned_seqs = [str(row) for row in msa]
    aln_len = len(aligned_seqs[0]) if aligned_seqs else 0

    # Compute consensus and conservation scores
    consensus_chars: List[str] = []
    conservation_scores: List[float] = []
    for col in range(aln_len):
        col_chars = [s[col] for s in aligned_seqs if s[col] != "-"]
        if not col_chars:
            consensus_chars.append("-")
            conservation_scores.append(0.0)
        else:
            counts: Dict[str, int] = {}
            for c in col_chars:
                counts[c] = counts.get(c, 0) + 1
            top_char, top_cnt = max(counts.items(), key=lambda kv: kv[1])
            consensus_chars.append(top_char)
            conservation_scores.append(top_cnt / len(aligned_seqs))

    if on_progress:
        on_progress(3, 3, "Alignment complete.")

    return AlignmentResult(
        ids=ids,
        descriptions=descriptions,
        aligned_sequences=aligned_seqs,
        length=aln_len,
        consensus="".join(consensus_chars),
        conservation_scores=conservation_scores,
        is_codon_aligned=False,
        metadata={
            "engine": "scikit-bio",
            "seq_type": "protein" if is_prot else "dna",
        },
    )


def _alignment_to_skbio_msa(alignment: AlignmentResult):
    """Converts GeneTool AlignmentResult to scikit-bio TabularMSA."""
    from skbio import DNA, Protein, TabularMSA

    seq_type = alignment.metadata.get("seq_type", "")
    if not seq_type:
        # Infer from alphabet
        sample = "".join(alignment.aligned_sequences).upper().replace("-", "")
        nuc_chars = set("ACGTUN")
        is_prot = any(ch not in nuc_chars for ch in sample)
    else:
        is_prot = (seq_type == "protein")

    seq_cls = Protein if is_prot else DNA
    seqs = []
    for sid, aseq in zip(alignment.ids, alignment.aligned_sequences):
        s_clean = aseq.upper()
        if not is_prot:
            s_clean = s_clean.replace("U", "T")
        seqs.append(seq_cls(s_clean, metadata={"id": sid}))
    return TabularMSA(seqs, index=alignment.ids), is_prot


def compute_distance_matrix(
    alignment: AlignmentResult,
    metric: str = "auto",
) -> DistanceResult:
    """Computes pairwise distance matrix with explicit, non-silent NaN fallback warnings."""
    import numpy as np
    from skbio import DistanceMatrix as SkbioDM
    from skbio.alignment import align_dists
    from skbio.sequence.distance import kmer_distance

    msa, is_prot = _alignment_to_skbio_msa(alignment)

    # Map GeneTool UI model names to skbio align_dists metric names
    metric_norm = (metric or "auto").lower()
    if metric_norm == "auto":
        requested = "pdist" if is_prot else "jc69"
    elif metric_norm in ("p-distance", "pdist"):
        requested = "pdist"
    elif metric_norm in ("k2p", "jc69", "jukes-cantor"):
        requested = "jc69" if not is_prot else "pdist"
    else:
        requested = metric_norm

    warnings: List[str] = []
    resolved = requested
    dm = align_dists(msa, metric=resolved, shared_by_all=False)

    if not np.isfinite(dm.data).all() and resolved != "pdist":
        warn_msg = (
            f"Distance metric '{resolved}' produced NaN/Inf because sequences share too little overlap "
            "or are saturated; check that they are the same gene. Falling back to 'pdist'."
        )
        logger.warning(warn_msg)
        warnings.append(warn_msg)
        resolved = "pdist"
        dm = align_dists(msa, metric=resolved, shared_by_all=False)

    if not np.isfinite(dm.data).all():
        warn_msg = (
            f"Distance metric '{resolved}' still produced NaN/Inf because sequences share too little "
            "overlap; check that they are the same gene. Falling back to alignment-free k-mer distance (k=5)."
        )
        logger.warning(warn_msg)
        warnings.append(warn_msg)
        resolved = "kmer (k=5)"
        ungapped = [s.degap() for s in msa]
        dm = SkbioDM.from_iterable(
            ungapped,
            metric=lambda a, b: kmer_distance(a, b, k=5),
            keys=list(msa.index),
        )

    gt_dm = DistanceMatrix(
        taxa=list(dm.ids),
        matrix=[[float(v) for v in row] for row in dm.data],
        model=resolved,
    )
    return DistanceResult(
        matrix=gt_dm,
        metric_used=resolved,
        requested_metric=requested,
        warnings=warnings,
    )


def build_trees(
    dm: DistanceMatrix,
    methods: Sequence[str] = ("nj", "upgma", "bme"),
) -> Dict[str, PhyloNode]:
    """Builds phylogenetic trees from a GeneTool DistanceMatrix using scikit-bio."""
    import numpy as np
    from skbio import DistanceMatrix as SkbioDM
    from skbio.tree import bme, nj, upgma

    sk_dm = SkbioDM(np.array(dm.matrix, dtype=float), ids=dm.taxa)
    builders = {
        "nj": nj,
        "upgma": upgma,
        "bme": bme,
    }
    out: Dict[str, PhyloNode] = {}
    for m in methods:
        key = m.lower()
        if key not in builders:
            raise ValueError(f"Unsupported tree method: {m}")
        sk_tree = builders[key](sk_dm)
        nwk = str(sk_tree).strip()
        out[key] = PhyloNode.from_newick(nwk)
    return out


def _layout_tree(tree: PhyloNode) -> Tuple[Dict[PhyloNode, float], Dict[PhyloNode, float]]:
    tips = tree.get_leaves()
    y_coords: Dict[PhyloNode, float] = {tip: float(i) for i, tip in enumerate(tips)}
    x_coords: Dict[PhyloNode, float] = {tree: 0.0}

    def _assign_x(node: PhyloNode) -> None:
        for ch in node.children:
            x_coords[ch] = x_coords[node] + max(0.0, float(ch.branch_length or 0.0))
            _assign_x(ch)

    def _assign_y(node: PhyloNode) -> float:
        if node.is_leaf:
            return y_coords[node]
        ys = [_assign_y(ch) for ch in node.children]
        y_coords[node] = sum(ys) / len(ys)
        return y_coords[node]

    _assign_x(tree)
    _assign_y(tree)
    return x_coords, y_coords


def _draw_tree_on_ax(ax, tree: PhyloNode, title: str, xlabel: str) -> None:
    x_coords, y_coords = _layout_tree(tree)
    max_x = max(x_coords.values()) if x_coords else 1.0
    if max_x == 0:
        max_x = 1.0

    def _draw_edges(node: PhyloNode) -> None:
        px, py = x_coords[node], y_coords[node]
        for ch in node.children:
            cx, cy = x_coords[ch], y_coords[ch]
            ax.plot([px, px], [py, cy], color="#2c3e50", linewidth=1.6, solid_capstyle="round")
            ax.plot([px, cx], [cy, cy], color="#2c3e50", linewidth=1.6, solid_capstyle="round")
            if not ch.is_leaf and ch.bootstrap is not None:
                ax.text(
                    cx - max_x * 0.015,
                    cy - 0.15,
                    f"{int(round(ch.bootstrap))}",
                    fontsize=7.5,
                    color="#0B5D4B",
                    ha="right",
                    va="bottom",
                )
            _draw_edges(ch)

    _draw_edges(tree)

    pad = max_x * 0.02
    tips = tree.get_leaves()
    for tip in tips:
        tx, ty = x_coords[tip], y_coords[tip]
        label = (tip.name or "").replace("_", " ")
        ax.scatter([tx], [ty], color="#1f77b4", s=24, zorder=3)
        ax.text(tx + pad, ty, label, va="center", ha="left", fontsize=9.5, color="#111111")

    ax.set_title(title, fontsize=12, fontweight="bold", pad=10, color="#1a252f")
    ax.set_xlabel(xlabel, fontsize=9.5, color="#333333")
    ax.set_xlim(-max_x * 0.03, max_x * 1.50)
    ax.set_ylim(-0.7, len(tips) - 0.3)
    ax.invert_yaxis()
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(False)
    ax.yaxis.set_visible(False)
    ax.grid(axis="x", linestyle="--", alpha=0.35, color="#888888")


def export_tree_jpg(
    tree: PhyloNode,
    output_path: Path,
    title: str = "Phylogenetic Tree",
    xlabel: str = "Distance",
    dpi: int = 300,
) -> Path:
    """Exports a single phylogenetic tree to a 300 DPI JPG image."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    n_tips = max(3, len(tree.get_leaves()))
    fig, ax = plt.subplots(figsize=(8.5, max(5.0, n_tips * 0.45)), dpi=dpi)
    _draw_tree_on_ax(ax, tree, title, xlabel=xlabel)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, format="jpeg", dpi=dpi, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return output_path


def export_combined_3panel_jpg(
    trees: Dict[str, PhyloNode],
    output_path: Path,
    suptitle: str = "Phylogenetic Trees (UPGMA / NJ / BME)",
    xlabel: str = "Distance",
    dpi: int = 300,
) -> Path:
    """Exports a combined 3-panel (UPGMA, NJ, BME) 300 DPI JPG figure."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ordered_keys = [k for k in ("upgma", "nj", "bme") if k in trees]
    if not ordered_keys:
        ordered_keys = list(trees.keys())[:3]
    n_panels = max(1, len(ordered_keys))
    n_tips = max(3, len(trees[ordered_keys[0]].get_leaves()))

    fig, axes = plt.subplots(1, n_panels, figsize=(7.5 * n_panels, max(5.5, n_tips * 0.48)), dpi=dpi)
    if n_panels == 1:
        axes = [axes]
    for ax, key in zip(axes, ordered_keys):
        _draw_tree_on_ax(ax, trees[key], key.upper(), xlabel=xlabel)
    fig.suptitle(suptitle, fontsize=14, fontweight="bold", y=1.02)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, format="jpeg", dpi=dpi, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return output_path
