"""Audit-Ready Exporter for GeneTool Genome-Wide Specificity Screening.

Produces all 6 mandatory audit artifacts:
1. primer_binding_hits.csv
2. paired_amplicon_results.csv
3. primer_specificity_summary.csv
4. primer_panel_validation.csv
5. specificity_run_manifest.json
6. screening_report.md
"""

from __future__ import annotations
import csv
import hashlib
import json
import logging
import platform
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from genetool.specificity.models import (
    CandidateAmplicon,
    PrimerHit,
    PrimerPair,
    PrimerRecord,
    PrimerSpecificitySummary,
    ReferenceGenomeMetadata,
    ScreeningResultStatus,
    SearchConfiguration,
    SpecificityRunManifest,
)
from genetool.storage.paths import normalize_long_path

logger = logging.getLogger(__name__)


def compute_bytes_sha256(data: bytes) -> str:
    """Computes SHA-256 of bytes."""
    return hashlib.sha256(data).hexdigest()


class AuditExporter:
    """Exports standardized audit reports and computes cryptographic manifests."""

    @classmethod
    def export_all(
        cls,
        output_dir: Path,
        reference_meta: ReferenceGenomeMetadata,
        search_backend_name: str,
        search_backend_version: str,
        config: SearchConfiguration,
        primers: List[PrimerRecord],
        pairs: List[PrimerPair],
        hits: List[PrimerHit],
        amplicons: List[CandidateAmplicon],
        summaries: List[PrimerSpecificitySummary],
        primer_input_path: str = "",
        primer_input_sha256: str = "",
        run_id: Optional[str] = None,
    ) -> SpecificityRunManifest:
        """Writes all 6 audit files into output_dir and returns the finalized manifest."""
        output_dir = normalize_long_path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        if not run_id:
            run_id = f"RUN_SPEC_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{str(uuid.uuid4())[:6]}"

        output_checksums: Dict[str, str] = {}

        # 1. primer_binding_hits.csv
        p_hits_file = output_dir / "primer_binding_hits.csv"
        cls._export_hits_csv(p_hits_file, hits)
        output_checksums["primer_binding_hits.csv"] = compute_bytes_sha256(p_hits_file.read_bytes())

        # 2. paired_amplicon_results.csv
        p_amps_file = output_dir / "paired_amplicon_results.csv"
        cls._export_amplicons_csv(p_amps_file, amplicons)
        output_checksums["paired_amplicon_results.csv"] = compute_bytes_sha256(p_amps_file.read_bytes())

        # 3. primer_specificity_summary.csv
        p_sum_file = output_dir / "primer_specificity_summary.csv"
        cls._export_summary_csv(p_sum_file, summaries)
        output_checksums["primer_specificity_summary.csv"] = compute_bytes_sha256(p_sum_file.read_bytes())

        # 4. primer_panel_validation.csv
        p_val_file = output_dir / "primer_panel_validation.csv"
        cls._export_panel_validation_csv(p_val_file, pairs, amplicons)
        output_checksums["primer_panel_validation.csv"] = compute_bytes_sha256(p_val_file.read_bytes())

        # 5. screening_report.md
        p_rep_file = output_dir / "screening_report.md"
        cls._export_markdown_report(
            p_rep_file,
            run_id=run_id,
            reference_meta=reference_meta,
            backend_name=search_backend_name,
            backend_version=search_backend_version,
            config=config,
            primers=primers,
            pairs=pairs,
            hits=hits,
            amplicons=amplicons,
            summaries=summaries,
            output_checksums=output_checksums,
        )
        output_checksums["screening_report.md"] = compute_bytes_sha256(p_rep_file.read_bytes())

        # Count metrics
        intended_amps = sum(1 for a in amplicons if a.is_intended_target)
        off_target_amps = sum(1 for a in amplicons if a.is_off_target)

        warnings_and_limitations = [
            f"Screening conducted against reference assembly: {reference_meta.name} ({reference_meta.scope}).",
            f"Search backend: {search_backend_name} v{search_backend_version}.",
            f"Configured mismatch criteria: max {config.max_mismatches} total mismatches, max {config.max_three_prime_mismatches} mismatches in terminal {config.three_prime_window} nt.",
            f"Configured amplicon product size bounds: {config.min_product_size} - {config.max_product_size} bp.",
            "Negative results indicate no off-targets detected under configured search constraints; biological variations and alternate alleles outside reference genome require separate validation.",
        ]

        # 6. specificity_run_manifest.json
        manifest = SpecificityRunManifest(
            run_id=run_id,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            genetool_version="1.2.0",
            os_info=f"{platform.system()} {platform.release()} ({platform.machine()})",
            reference_name=reference_meta.name,
            reference_accession=reference_meta.accession,
            reference_scope=reference_meta.scope,
            reference_sha256=reference_meta.sha256,
            search_backend=search_backend_name,
            backend_version=search_backend_version,
            index_checksum=reference_meta.index_checksum,
            primer_input_path=primer_input_path,
            primer_input_sha256=primer_input_sha256,
            total_primers_screened=len(primers),
            total_pairs_screened=len(pairs),
            search_parameters=config.to_dict(),
            product_size_limits=(config.min_product_size, config.max_product_size),
            completed_primers_count=len(primers),
            failed_primers_count=0,
            excluded_primers_count=0,
            unresolved_primers_count=sum(1 for s in summaries if s.classification == ScreeningResultStatus.UNRESOLVED),
            intended_amplicons_found=intended_amps,
            off_target_amplicons_found=off_target_amps,
            reference_provider=reference_meta.provider,
            reference_mode=reference_meta.acquisition_mode,
            ucsc_assembly_id=reference_meta.ucsc_assembly_id,
            is_interval_limited=reference_meta.is_interval_limited,
            output_checksums=output_checksums,
            warnings_and_limitations=warnings_and_limitations,
        )

        p_man_file = output_dir / "specificity_run_manifest.json"
        with open(p_man_file, "w", encoding="utf-8") as f:
            json.dump(manifest.to_dict(), f, indent=2)

        return manifest

    @classmethod
    def _export_hits_csv(cls, path: Path, hits: List[PrimerHit]) -> None:
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "hit_id",
                "primer_id",
                "chromosome",
                "start",
                "end",
                "strand",
                "identity_pct",
                "coverage_pct",
                "mismatches",
                "gaps",
                "mismatch_positions",
                "three_prime_mismatches",
                "terminal_base_mismatch",
                "alignment_score",
                "primer_sequence",
                "search_engine",
            ])
            for h in hits:
                writer.writerow([
                    h.hit_id,
                    h.primer_id,
                    h.chromosome,
                    h.start,
                    h.end,
                    h.strand,
                    h.identity_pct,
                    h.coverage_pct,
                    h.mismatches,
                    h.gaps,
                    ";".join(str(p) for p in h.mismatch_positions),
                    h.three_prime_mismatches,
                    h.terminal_base_mismatch,
                    h.alignment_score,
                    h.primer_sequence,
                    h.search_engine,
                ])

    @classmethod
    def _export_amplicons_csv(cls, path: Path, amplicons: List[CandidateAmplicon]) -> None:
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "amplicon_id",
                "pair_id",
                "gene",
                "variant_id",
                "allele_class",
                "chromosome",
                "start",
                "end",
                "product_size",
                "fwd_primer_id",
                "fwd_strand",
                "fwd_mismatches",
                "fwd_3p_mismatches",
                "rev_primer_id",
                "rev_strand",
                "rev_mismatches",
                "rev_3p_mismatches",
                "classification",
                "is_intended_target",
                "is_off_target",
                "reasons",
                "notes",
                "ucsc_gene",
                "ucsc_cytoband",
                "ucsc_context",
            ])
            for a in amplicons:
                d = a.to_dict()
                writer.writerow([
                    d["amplicon_id"],
                    d["pair_id"],
                    d["gene"],
                    d["variant_id"],
                    d["allele_class"],
                    d["chromosome"],
                    d["start"],
                    d["end"],
                    d["product_size"],
                    d["fwd_primer_id"],
                    d["fwd_strand"],
                    d["fwd_mismatches"],
                    d["fwd_3p_mismatches"],
                    d["rev_primer_id"],
                    d["rev_strand"],
                    d["rev_mismatches"],
                    d["rev_3p_mismatches"],
                    d["classification"],
                    d["is_intended_target"],
                    d["is_off_target"],
                    d["reasons"],
                    d["notes"],
                    d.get("ucsc_gene", ""),
                    d.get("ucsc_cytoband", ""),
                    d.get("ucsc_context", ""),
                ])

    @classmethod
    def _export_summary_csv(cls, path: Path, summaries: List[PrimerSpecificitySummary]) -> None:
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "primer_id",
                "pair_id",
                "gene",
                "variant_id",
                "allele_class",
                "primer_role",
                "sequence",
                "binding_site_count",
                "off_target_amplicon_count",
                "intended_status",
                "search_completeness",
                "classification",
                "notes",
            ])
            for s in summaries:
                d = s.to_dict()
                writer.writerow([
                    d["primer_id"],
                    d["pair_id"],
                    d["gene"],
                    d["variant_id"],
                    d["allele_class"],
                    d["primer_role"],
                    d["sequence"],
                    d["binding_site_count"],
                    d["off_target_amplicon_count"],
                    d["intended_status"],
                    d["search_completeness"],
                    d["classification"],
                    d["notes"],
                ])

    @classmethod
    def _export_panel_validation_csv(
        cls,
        path: Path,
        pairs: List[PrimerPair],
        amplicons: List[CandidateAmplicon],
    ) -> None:
        amps_by_pair: Dict[str, List[CandidateAmplicon]] = {}
        for a in amplicons:
            amps_by_pair.setdefault(a.pair_id, []).append(a)

        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "pair_id",
                "gene",
                "variant_id",
                "allele_class",
                "forward_id",
                "reverse_id",
                "expected_product_size",
                "predicted_amplicons_count",
                "intended_amplicon_found",
                "off_target_amplicons_count",
                "panel_validation_status",
                "warnings",
            ])
            for pair in pairs:
                p_amps = amps_by_pair.get(pair.pair_id, [])
                intended = any(a.is_intended_target for a in p_amps)
                off_targets = sum(1 for a in p_amps if a.is_off_target)

                if off_targets > 0:
                    status = "FAIL_OFF_TARGETS_PREDICTED"
                    warn = f"{off_targets} off-target amplicons predicted in reference genome."
                elif intended:
                    status = "PASS_SPECIFIC_UNDER_CONSTRAINTS"
                    warn = "None"
                elif not p_amps:
                    status = "WARN_NO_AMPLICON_PREDICTED"
                    warn = "No amplicon formed in reference genome (check if mutation-specific primer or target missing)."
                else:
                    status = "REVIEW_REQUIRED"
                    warn = "Amplicon detected without confirmed target coordinates."

                writer.writerow([
                    pair.pair_id,
                    pair.gene,
                    pair.variant_id,
                    pair.allele_class,
                    pair.forward_primer.primer_id,
                    pair.reverse_primer.primer_id,
                    pair.expected_product_size or "",
                    len(p_amps),
                    intended,
                    off_targets,
                    status,
                    warn,
                ])

    @classmethod
    def _export_markdown_report(
        cls,
        path: Path,
        run_id: str,
        reference_meta: ReferenceGenomeMetadata,
        backend_name: str,
        backend_version: str,
        config: SearchConfiguration,
        primers: List[PrimerRecord],
        pairs: List[PrimerPair],
        hits: List[PrimerHit],
        amplicons: List[CandidateAmplicon],
        summaries: List[PrimerSpecificitySummary],
        output_checksums: Dict[str, str],
    ) -> None:
        """Generates comprehensive markdown audit report."""
        intended_amps = [a for a in amplicons if a.is_intended_target]
        off_target_amps = [a for a in amplicons if a.is_off_target]

        lines = [
            f"# GeneTool Genome-Wide Primer Specificity Screening Report",
            f"",
            f"**Run Identifier:** `{run_id}`  ",
            f"**Generated:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}  ",
            f"**Application:** GeneTool Workstation v1.2.0  ",
            f"**Platform:** {platform.system()} {platform.release()} ({platform.machine()})  ",
            f"",
            f"---",
            f"",
            f"## 1. Executive Summary",
            f"",
            f"| Metric | Value |",
            f"|---|---|",
            f"| Reference Genome | **{reference_meta.name}** (`{reference_meta.accession}`) |",
            f"| Reference Mode | **{reference_meta.acquisition_mode}** |",
            f"| Reference Provider | **{reference_meta.provider}** (UCSC Assembly: `{reference_meta.ucsc_assembly_id}`) |",
            f"| Reference Scope | {reference_meta.scope} ({reference_meta.sequence_count:,} contigs, {reference_meta.total_bp:,} bp) |",
            f"| Search Engine | **{backend_name}** (`{backend_version}`) |",
            f"| Primers Screened | **{len(primers)}** individual oligos |",
            f"| Primer Pairs Analyzed | **{len(pairs)}** PCR assays |",
            f"| Genomic Binding Sites Discovered | **{len(hits)}** candidate hits |",
            f"| Intended Target Amplicons | **{len(intended_amps)}** |",
            f"| Potential Off-Target Amplicons | **{len(off_target_amps)}** |",
            f"",
            f"---",
            f"",
        ]

        if reference_meta.is_interval_limited:
            lines.extend([
                f"> [!WARNING]",
                f"> **INTERVAL-LIMITED SCREENING CAVEAT:** Screening was conducted against targeted interval sequences rather than a complete reference genome. Negative findings in this mode do NOT confirm genome-wide specificity.",
                f"",
                f"---",
                f"",
            ])

        lines.extend([
            f"## 2. Search & Filter Parameters",
            f"",
            f"- **Maximum Allowed Mismatches:** `{config.max_mismatches}` nt",
            f"- **3′-End Strict Window Size:** `{config.three_prime_window}` nt",
            f"- **Maximum 3′-End Mismatches:** `{config.max_three_prime_mismatches}` nt",
            f"- **Minimum Primer Alignment Coverage:** `{config.min_coverage_pct}%`",
            f"- **Minimum Primer Identity:** `{config.min_identity_pct}%`",
            f"- **Amplicon Size Boundaries:** `{config.min_product_size}` to `{config.max_product_size}` bp",
            f"- **Maximum Hits per Primer:** `{config.max_hits_per_primer}`",
            f"",
            f"---",
            f"",
            f"## 3. Discovered Candidate Off-Target Amplicons",
            f"",
        ])

        if off_target_amps:
            lines.extend([
                f"> [!WARNING]",
                f"> **{len(off_target_amps)} candidate off-target PCR product(s) predicted.** Review the table below for genomic locations and mismatch profiles.",
                f"",
                f"| Amplicon ID | Pair ID | Gene / Variant | Genomic Coordinates | Size | FWD Mismatches | REV Mismatches |",
                f"|---|---|---|---|---|---|---|",
            ])
            for a in off_target_amps[:50]:
                lines.append(
                    f"| `{a.amplicon_id}` | `{a.pair_id}` | {a.gene} ({a.variant_id}) | `{a.chromosome}:{a.start}-{a.end}` | {a.product_size} bp | {a.fwd_hit.mismatches} (3': {a.fwd_hit.three_prime_mismatches}) | {a.rev_hit.mismatches} (3': {a.rev_hit.three_prime_mismatches}) |"
                )
            if len(off_target_amps) > 50:
                lines.append(f"\n*... and {len(off_target_amps) - 50} additional off-target amplicons (see `paired_amplicon_results.csv` for complete list).*")
        else:
            lines.extend([
                f"> [!NOTE]",
                f"> **Zero candidate off-target amplicons detected** across the entire reference genome within the configured product size limits ({config.min_product_size}–{config.max_product_size} bp) and mismatch tolerance.",
            ])

        lines.extend([
            f"",
            f"---",
            f"",
            f"## 4. Intended Target Amplicon Confirmation",
            f"",
            f"| Pair ID | Gene | Variant ID | Allele Class | Product Size | Status |",
            f"|---|---|---|---|---|---|",
        ])
        for a in intended_amps[:30]:
            lines.append(
                f"| `{a.pair_id}` | {a.gene} | {a.variant_id} | {a.allele_class} | {a.product_size} bp | `{a.classification.value}` |"
            )

        lines.extend([
            f"",
            f"---",
            f"",
            f"## 5. Audit Checksums & Integrity",
            f"",
            f"| Artifact File | Cryptographic SHA-256 Checksum |",
            f"|---|---|",
            f"| Reference Genome (`{Path(reference_meta.file_path).name}`) | `{reference_meta.sha256}` |",
        ])
        for fname, csum in output_checksums.items():
            lines.append(f"| `{fname}` | `{csum}` |")

        lines.extend([
            f"",
            f"---",
            f"",
            f"## 6. Scientific Limitations & Edge Cases",
            f"",
            f"1. **Reference Scope Limitation:** Screening was performed strictly against assembly `{reference_meta.name}`. Unplaced scaffolds or novel individual alleles present in patient populations may harbor variation not represented in this reference.",
            f"2. **Short-Primer Sensitivity:** Alignment backends evaluate candidate primer binding using configured word-size seeds ({config.blast_word_size} bp for BLAST+, {config.min_coverage_pct}% coverage). Sites with higher cumulative divergence or large indels outside the seed model are excluded by design.",
            f"3. **Allele Specificity vs Off-Target:** Allele-specific primers targeting single nucleotide variants (SNVs) inherently bind the corresponding wild-type or alternative reference locus with a single 3' mismatch. Such matches are evaluated separately and do not represent non-specific genomic off-target amplicons.",
            f"4. **Experimental Amplification Conditions:** In-silico PCR assumes ideal reaction buffer conditions. High primer concentration, low annealing temperatures, or excessive cycle numbers can trigger non-specific amplification at sites with multiple mismatches.",
            f"",
            f"*(Report generated by GeneTool Workstation)*",
        ])

        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
