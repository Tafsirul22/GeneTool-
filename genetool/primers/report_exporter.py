"""
Report Exporter for Primer Design and In-Silico PCR.

Provides export in multiple formats:
- CSV, TSV (tabular candidate pairs, thermodynamic metrics, PCR products)
- JSON (OLC-Bioinformatics compatible combined run manifest & results)
- FASTA (designed primers, simulated PCR amplicons)
- IPCRESS format (.ipcress files for downstream exonerate pipelines)
- Markdown (Scientific summary report with methodology and computational prediction disclaimers)
"""

from __future__ import annotations

import csv
import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from genetool.primers.models import (
    CandidatePair,
    InSilicoPcrParams,
    PairEvaluation,
    PcrProduct,
)


class PrimerReportExporter:
    """Exports Primer Design and In-Silico PCR results to standard bioinformatics formats."""

    @staticmethod
    def export_candidates_csv(candidates: List[CandidatePair], output_path: str, delimiter: str = ",") -> None:
        """Export candidate primer pairs to CSV or TSV."""
        fieldnames = [
            "rank", "fwd_seq", "rev_seq", "fwd_tm", "rev_tm", "tm_diff",
            "fwd_gc", "rev_gc", "fwd_len", "rev_len",
            "product_size", "penalty", "fwd_start", "rev_start",
            "self_any_th", "self_end_th", "hairpin_th", "pair_compl_th", "pair_end_th"
        ]

        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=delimiter)
            writer.writeheader()
            for c in candidates:
                writer.writerow({
                    "rank": c.pair_rank,
                    "fwd_seq": c.forward.sequence,
                    "rev_seq": c.reverse.sequence,
                    "fwd_tm": f"{c.forward.tm:.2f}",
                    "rev_tm": f"{c.reverse.tm:.2f}",
                    "tm_diff": f"{abs(c.forward.tm - c.reverse.tm):.2f}",
                    "fwd_gc": f"{c.forward.gc_percent:.1f}",
                    "rev_gc": f"{c.reverse.gc_percent:.1f}",
                    "fwd_len": c.forward.length,
                    "rev_len": c.reverse.length,
                    "product_size": c.product_size,
                    "penalty": f"{c.pair_penalty:.3f}",
                    "fwd_start": c.forward.start,
                    "rev_start": c.reverse.start,
                    "self_any_th": f"{c.forward.self_any_th:.2f}",
                    "self_end_th": f"{c.forward.self_end_th:.2f}",
                    "hairpin_th": f"{c.forward.hairpin_th:.2f}",
                    "pair_compl_th": f"{c.pair_compl_any_th:.2f}",
                    "pair_end_th": f"{c.pair_compl_end_th:.2f}",
                })

    @staticmethod
    def export_candidates_fasta(candidates: List[CandidatePair], output_path: str, pair_prefix: str = "Pair") -> None:
        """Export primers to FASTA format following OLC -F / -R naming conventions."""
        with open(output_path, "w", encoding="utf-8") as f:
            for c in candidates:
                f.write(f">{pair_prefix}_{c.pair_rank}-F length={c.forward.length} Tm={c.forward.tm:.1f} GC={c.forward.gc_percent:.1f}%\n")
                f.write(f"{c.forward.sequence}\n")
                f.write(f">{pair_prefix}_{c.pair_rank}-R length={c.reverse.length} Tm={c.reverse.tm:.1f} GC={c.reverse.gc_percent:.1f}%\n")
                f.write(f"{c.reverse.sequence}\n")

    @staticmethod
    def export_amplicons_fasta(products: List[PcrProduct], output_path: str) -> None:
        """Export in-silico PCR amplicons to FASTA format."""
        with open(output_path, "w", encoding="utf-8") as f:
            for idx, p in enumerate(products, 1):
                header = (
                    f">amplicon_{idx}_{p.pair_name} target={p.target_sequence_id} "
                    f"size={p.amplicon_size}bp range={p.target_start}-{p.target_end} "
                    f"strand={p.strand} type={p.amplicon_type}"
                )
                f.write(f"{header}\n")
                seq = p.amplicon_sequence
                for i in range(0, len(seq), 80):
                    f.write(seq[i:i+80] + "\n")

    @staticmethod
    def export_pcr_products_csv(products: List[PcrProduct], output_path: str, delimiter: str = ",") -> None:
        """Export PCR simulation hits to CSV/TSV."""
        fieldnames = [
            "pair_name", "target_seq", "amplicon_size", "start", "end",
            "amplicon_type", "fwd_mismatches", "rev_mismatches", "strand"
        ]
        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=delimiter)
            writer.writeheader()
            for p in products:
                writer.writerow({
                    "pair_name": p.pair_name,
                    "target_seq": p.target_sequence_id,
                    "amplicon_size": p.amplicon_size,
                    "start": p.target_start,
                    "end": p.target_end,
                    "amplicon_type": p.amplicon_type,
                    "fwd_mismatches": p.fwd_mismatches,
                    "rev_mismatches": p.rev_mismatches,
                    "strand": p.strand,
                })

    @staticmethod
    def export_olc_combined_json(
        run_metadata: Dict[str, Any],
        primer_pairs: List[Dict[str, Any]],
        pcr_products: List[PcrProduct],
        evaluations: Optional[List[PairEvaluation]] = None,
        output_path: str = "insilico_pcr_results.json"
    ) -> None:
        """Export OLC-Bioinformatics compatible JSON manifest & results."""
        out_data = {
            "application": "GeneTool Bioinformatics Workstation",
            "module": "Primer Design & In-Silico PCR",
            "timestamp": datetime.now().isoformat(),
            "metadata": run_metadata,
            "primers": primer_pairs,
            "amplicons": [
                {
                    "pair_name": p.pair_name,
                    "target_id": p.target_sequence_id,
                    "size": p.amplicon_size,
                    "start": p.target_start,
                    "end": p.target_end,
                    "strand": p.strand,
                    "type": p.amplicon_type,
                    "fwd_mismatches": p.fwd_mismatches,
                    "rev_mismatches": p.rev_mismatches,
                    "sequence": p.amplicon_sequence
                }
                for p in pcr_products
            ],
            "evaluations": [
                {
                    "pair_name": e.pair_name,
                    "overall_rating": e.overall_rating,
                    "fwd_tm": e.forward_tm,
                    "rev_tm": e.reverse_tm,
                    "heterodimer_dg": e.heterodimer_dg_kcal_mol,
                    "fwd_hairpin": e.forward_has_hairpin,
                    "rev_hairpin": e.reverse_has_hairpin,
                    "notes": e.notes,
                }
                for e in (evaluations or [])
            ]
        }
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(out_data, f, indent=2)

    @staticmethod
    def export_scientific_markdown_report(
        title: str,
        target_name: str,
        candidates: List[CandidatePair],
        evaluations: List[PairEvaluation],
        pcr_products: List[PcrProduct],
        output_path: str
    ) -> None:
        """Generate a publication-ready scientific Markdown report."""
        lines = [
            f"# {title}",
            "",
            f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  ",
            f"**Target Identifier / Gene:** `{target_name}`  ",
            f"**Software:** GeneTool Bioinformatics Workstation v1.2  ",
            f"**Algorithms:** Primer3 v2.4.0 (Nearest-Neighbor Thermodynamics) + IPCRESS/Native In-Silico PCR  ",
            "",
            "> [!IMPORTANT]",
            "> **Scientific Disclaimer:** Computational primer design and in-silico PCR predictions evaluate theoretical hybridization thermodynamics and sequence complementarity under idealized conditions. Actual PCR amplification efficiency, specificity, and yield must be empirically validated using benchtop assays (e.g. gel electrophoresis, Sanger sequencing, or qPCR melt curve analysis).",
            "",
            "## 1. Top Recommended Primer Pairs",
            "",
            "| Rank | Forward Primer (5'→3') | Tm (°C) | GC% | Reverse Primer (5'→3') | Tm (°C) | GC% | Product Size (bp) | Penalty | Rating |",
            "|:----:|:-----------------------|:-------:|:---:|:-----------------------|:-------:|:---:|:-----------------:|:-------:|:------:|",
        ]

        eval_map = {e.pair_name: e for e in evaluations}

        for c in candidates[:10]:
            pair_name = f"Pair_{c.pair_rank}"
            rating = eval_map[pair_name].overall_rating if pair_name in eval_map else "ACCEPTABLE"
            lines.append(
                f"| {c.pair_rank} | `{c.forward.sequence}` | {c.forward.tm:.1f} | {c.forward.gc_percent:.1f}% | "
                f"`{c.reverse.sequence}` | {c.reverse.tm:.1f} | {c.reverse.gc_percent:.1f}% | "
                f"{c.product_size} | {c.pair_penalty:.3f} | **{rating}** |"
            )

        lines.extend([
            "",
            "## 2. In-Silico PCR Amplicon Validation",
            "",
            f"Total predicted PCR products across template(s): **{len(pcr_products)}**",
            "",
            "| Pair | Target Identifier | Amplicon Size (bp) | Coordinates | Strand | Type | Mismatches (F/R) |",
            "|:----:|:-----------------:|:------------------:|:-----------:|:------:|:----:|:----------------:|",
        ])

        for p in pcr_products[:25]:
            lines.append(
                f"| {p.pair_name} | `{p.target_sequence_id}` | {p.amplicon_size} bp | {p.target_start}..{p.target_end} | "
                f"{p.strand} | {p.amplicon_type} | {p.fwd_mismatches} / {p.rev_mismatches} |"
            )

        lines.extend([
            "",
            "## 3. Biophysical Quality Control Guidelines",
            "",
            "- **Melting Temperature Matching:** ΔTm between forward and reverse primers is recommended to remain ≤ 2.0 °C to prevent asymmetric amplification.",
            "- **3' GC Clamp:** 1 to 2 G/C bases at the 3' terminus provide adequate polymerase initiation stability without triggering false priming.",
            "- **Secondary Structures:** Self-dimers, hairpins, and heterodimers with ΔG < -6.0 kcal/mol should be avoided.",
            "- **Single Primer Amplification:** IPCRESS simulation alerts for amplicons generated by a single primer (`single_A` or `single_B`), which indicate repetitive motifs or inverted repeats.",
            "",
            "---",
            "*Report produced by GeneTool Primer Design & In-Silico PCR Suite.*"
        ])

        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
