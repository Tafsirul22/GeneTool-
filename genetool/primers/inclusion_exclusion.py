"""
Inclusion / Exclusion Analysis Module for GeneTool.

Implements multi-genome cohort evaluation patterned after OLC-Bioinformatics in_silico_PCR:
- Evaluates primer pairs across:
  * Inclusion cohort (positive controls / targets: expected amplification)
  * Exclusion cohort (negative controls / near-neighbors: expected NO amplification)
- Computes analytical metrics:
  * Sensitivity (%) = (True Positives / Total Inclusion) * 100
  * Specificity (%) = (True Negatives / Total Exclusion) * 100
  * Cross-reactivity (%) = (False Positives / Total Exclusion) * 100
  * Allele drop-out / false negative detection
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional

from genetool.primers.insilico_pcr_runner import InSilicoPcrRunner
from genetool.primers.models import InSilicoPcrParams, PcrProduct

logger = logging.getLogger(__name__)


@dataclass
class GenomeCohortResult:
    genome_name: str
    file_path: str
    cohort_type: str  # 'inclusion' or 'exclusion'
    amplified: bool
    products: List[PcrProduct] = field(default_factory=list)
    product_sizes: List[int] = field(default_factory=list)


@dataclass
class PrimerPairCohortSummary:
    pair_name: str
    forward_primer: str
    reverse_primer: str
    inclusion_total: int = 0
    inclusion_amplified: int = 0
    exclusion_total: int = 0
    exclusion_amplified: int = 0
    sensitivity_pct: float = 0.0
    specificity_pct: float = 0.0
    cross_reactivity_pct: float = 0.0
    inclusion_results: List[GenomeCohortResult] = field(default_factory=list)
    exclusion_results: List[GenomeCohortResult] = field(default_factory=list)


class InclusionExclusionEvaluator:
    """Evaluates primer cohorts across inclusion and exclusion genome collections."""

    def __init__(self, pcr_runner: Optional[InSilicoPcrRunner] = None):
        self.pcr_runner = pcr_runner or InSilicoPcrRunner()

    def evaluate_cohorts(
        self,
        primer_pairs: List[Dict[str, str]],
        inclusion_files: List[str],
        exclusion_files: List[str],
        pcr_params: Optional[InSilicoPcrParams] = None,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> List[PrimerPairCohortSummary]:
        """
        Evaluate primer pairs against sets of inclusion and exclusion genome files.

        primer_pairs: list of dicts with keys 'name', 'forward', 'reverse'
        inclusion_files: paths to FASTA files representing targets
        exclusion_files: paths to FASTA files representing non-targets
        """
        params = pcr_params or InSilicoPcrParams()
        summaries: List[PrimerPairCohortSummary] = []

        total_steps = len(primer_pairs) * (len(inclusion_files) + len(exclusion_files))
        current_step = 0

        for pair in primer_pairs:
            pair_name = pair.get("name", "Unnamed_Pair")
            fwd = pair.get("forward", "")
            rev = pair.get("reverse", "")

            summary = PrimerPairCohortSummary(
                pair_name=pair_name,
                forward_primer=fwd,
                reverse_primer=rev,
                inclusion_total=len(inclusion_files),
                exclusion_total=len(exclusion_files),
            )

            # Test inclusion cohort
            for inc_file in inclusion_files:
                if cancel_check and cancel_check():
                    return summaries

                current_step += 1
                genome_name = Path(inc_file).stem
                if progress_callback:
                    progress_callback(current_step, total_steps, f"Testing {pair_name} against {genome_name} (Inclusion)")

                products = self._test_single_genome(fwd, rev, pair_name, inc_file, params)
                amplified = len(products) > 0
                if amplified:
                    summary.inclusion_amplified += 1

                summary.inclusion_results.append(
                    GenomeCohortResult(
                        genome_name=genome_name,
                        file_path=inc_file,
                        cohort_type="inclusion",
                        amplified=amplified,
                        products=products,
                        product_sizes=[p.amplicon_size for p in products],
                    )
                )

            # Test exclusion cohort
            for exc_file in exclusion_files:
                if cancel_check and cancel_check():
                    return summaries

                current_step += 1
                genome_name = Path(exc_file).stem
                if progress_callback:
                    progress_callback(current_step, total_steps, f"Testing {pair_name} against {genome_name} (Exclusion)")

                products = self._test_single_genome(fwd, rev, pair_name, exc_file, params)
                amplified = len(products) > 0
                if amplified:
                    summary.exclusion_amplified += 1

                summary.exclusion_results.append(
                    GenomeCohortResult(
                        genome_name=genome_name,
                        file_path=exc_file,
                        cohort_type="exclusion",
                        amplified=amplified,
                        products=products,
                        product_sizes=[p.amplicon_size for p in products],
                    )
                )

            # Calculate metrics
            if summary.inclusion_total > 0:
                summary.sensitivity_pct = round((summary.inclusion_amplified / summary.inclusion_total) * 100.0, 2)
            else:
                summary.sensitivity_pct = 100.0

            if summary.exclusion_total > 0:
                summary.cross_reactivity_pct = round((summary.exclusion_amplified / summary.exclusion_total) * 100.0, 2)
                summary.specificity_pct = round(100.0 - summary.cross_reactivity_pct, 2)
            else:
                summary.cross_reactivity_pct = 0.0
                summary.specificity_pct = 100.0

            summaries.append(summary)

        return summaries

    def _test_single_genome(
        self,
        fwd: str,
        rev: str,
        pair_name: str,
        genome_file: str,
        params: InSilicoPcrParams,
    ) -> List[PcrProduct]:
        """Run single PCR against one genome FASTA."""
        try:
            return self.pcr_runner.run_insilico_pcr(
                fwd_primer=fwd,
                rev_primer=rev,
                pair_name=pair_name,
                template_fasta_path=genome_file,
                params=params,
            )
        except Exception as e:
            logger.error(f"In-silico PCR failed for {pair_name} on {genome_file}: {e}")
            return []
