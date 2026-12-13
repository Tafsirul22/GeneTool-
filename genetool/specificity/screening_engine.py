"""Genome-Wide Primer Specificity Screening Engine for GeneTool.

Orchestrates binding site discovery, paired amplicon analysis, allele-specificity
evaluation, and standardized result classification.
"""

from __future__ import annotations
import collections
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set, Tuple

from genetool.specificity.indexing.base import BaseSearchBackend
from genetool.specificity.indexing.factory import SearchBackendFactory
from genetool.specificity.models import (
    CandidateAmplicon,
    PrimerHit,
    PrimerPair,
    PrimerRecord,
    PrimerRole,
    PrimerSpecificitySummary,
    ReferenceGenomeMetadata,
    ScreeningResultStatus,
    SearchConfiguration,
)

logger = logging.getLogger(__name__)

# RefSeq chromosome mapping dictionary for human GRCh38
GRCH38_CHROMOSOME_MAP = {
    "chr1": "NC_000001.11",
    "chr2": "NC_000002.12",
    "chr3": "NC_000003.12",
    "chr4": "NC_000004.12",
    "chr5": "NC_000005.10",
    "chr6": "NC_000006.12",
    "chr7": "NC_000007.14",
    "chr8": "NC_000008.11",
    "chr9": "NC_000009.12",
    "chr10": "NC_000010.11",
    "chr11": "NC_000011.10",
    "chr12": "NC_000012.12",
    "chr13": "NC_000013.11",
    "chr14": "NC_000014.9",
    "chr15": "NC_000015.10",
    "chr16": "NC_000016.10",
    "chr17": "NC_000017.11",
    "chr18": "NC_000018.10",
    "chr19": "NC_000019.10",
    "chr20": "NC_000020.11",
    "chr21": "NC_000021.9",
    "chr22": "NC_000022.11",
    "chrX": "NC_000023.11",
    "chrY": "NC_000024.10",
    "chrM": "NC_012920.1",
}


def normalize_chrom_name(chr_name: str) -> str:
    """Normalizes chromosome identifiers across UCSC, Ensembl, and NCBI RefSeq accessions."""
    c = chr_name.strip()
    if c in GRCH38_CHROMOSOME_MAP:
        return c
    # Check inverse map
    for u_name, nc_acc in GRCH38_CHROMOSOME_MAP.items():
        if c.startswith(nc_acc) or nc_acc.startswith(c) or c == u_name or c == u_name.replace("chr", ""):
            return u_name
    return c


def chromosomes_match(chr1: str, chr2: str) -> bool:
    """Checks whether two chromosome notations refer to the same physical contig."""
    if not chr1 or not chr2:
        return False
    if chr1 == chr2:
        return True
    n1 = normalize_chrom_name(chr1)
    n2 = normalize_chrom_name(chr2)
    if n1 == n2:
        return True
    # Strip prefixes
    c1 = n1.replace("chr", "").upper()
    c2 = n2.replace("chr", "").upper()
    if c1 == c2:
        return True
    # Interval contigs: e.g. chr7_BRAF_interval or chr7:100-200 matching chr7
    if c1.startswith(c2 + "_") or c1.startswith(c2 + ":") or c2.startswith(c1 + "_") or c2.startswith(c1 + ":"):
        return True
    return False


class SpecificityScreeningEngine:
    """Full pipeline execution for genome-wide primer screening and amplicon calling."""

    def __init__(self, backend: Optional[BaseSearchBackend] = None):
        self.backend = backend or SearchBackendFactory.create_backend("auto")

    def run_screening(
        self,
        primers: List[PrimerRecord],
        pairs: List[PrimerPair],
        reference_meta: ReferenceGenomeMetadata,
        index_dir: Path,
        config: SearchConfiguration,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
    ) -> Tuple[List[PrimerHit], List[CandidateAmplicon], List[PrimerSpecificitySummary]]:
        """Executes the complete in-silico PCR screening workflow."""
        if not primers:
            return [], [], []

        # -------------------------------------------------------------
        # Stage A: Individual Primer Binding-Site Discovery
        # -------------------------------------------------------------
        if progress_callback:
            progress_callback(5.0, f"Stage A: Discovering binding sites for {len(primers)} primers...")

        hits = self.backend.search_primers(
            primers=primers,
            reference_meta=reference_meta,
            index_dir=index_dir,
            config=config,
            progress_callback=lambda pct, msg: progress_callback(5.0 + (pct * 0.55), msg) if progress_callback else None,
            is_cancelled=is_cancelled,
        )

        # -------------------------------------------------------------
        # Stage B: Paired-Primer Amplicon Calling
        # -------------------------------------------------------------
        if progress_callback:
            progress_callback(65.0, f"Stage B: Predicting amplicons from {len(hits)} binding sites...")

        amplicons = self._call_paired_amplicons(
            pairs=pairs,
            hits=hits,
            config=config,
            progress_callback=lambda pct, msg: progress_callback(65.0 + (pct * 0.20), msg) if progress_callback else None,
            is_cancelled=is_cancelled,
        )

        # -------------------------------------------------------------
        # Stage C & D: Allele Specificity, Intended Locus & Summary Compilation
        # -------------------------------------------------------------
        if progress_callback:
            progress_callback(88.0, "Stage C & D: Compiling specificity summaries and status classifications...")

        summaries = self._compile_summaries(
            primers=primers,
            pairs=pairs,
            hits=hits,
            amplicons=amplicons,
            reference_meta=reference_meta,
            config=config,
        )

        if progress_callback:
            progress_callback(100.0, f"Screening complete: {len(hits)} binding sites, {len(amplicons)} amplicons predicted.")

        return hits, amplicons, summaries

    def _call_paired_amplicons(
        self,
        pairs: List[PrimerPair],
        hits: List[PrimerHit],
        config: SearchConfiguration,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
    ) -> List[CandidateAmplicon]:
        """Identifies candidate PCR amplicons between compatible forward and reverse hits."""
        # Index hits by primer_id and contig
        hits_by_primer_and_chrom: Dict[str, Dict[str, List[PrimerHit]]] = collections.defaultdict(
            lambda: collections.defaultdict(list)
        )
        for h in hits:
            hits_by_primer_and_chrom[h.primer_id][h.chromosome].append(h)

        amplicons: List[CandidateAmplicon] = []
        total_pairs = len(pairs)

        for p_idx, pair in enumerate(pairs):
            if is_cancelled and is_cancelled():
                raise InterruptedError("Amplicon calling cancelled by user.")

            fwd_id = pair.forward_primer.primer_id
            rev_id = pair.reverse_primer.primer_id

            fwd_chroms = set(hits_by_primer_and_chrom[fwd_id].keys())
            rev_chroms = set(hits_by_primer_and_chrom[rev_id].keys())

            shared_chroms = fwd_chroms.intersection(rev_chroms)

            for chrom in shared_chroms:
                f_hits = hits_by_primer_and_chrom[fwd_id][chrom]
                r_hits = hits_by_primer_and_chrom[rev_id][chrom]

                for f_hit in f_hits:
                    for r_hit in r_hits:
                        amplicon = self._evaluate_amplicon_pair(pair, f_hit, r_hit, config)
                        if amplicon:
                            amplicons.append(amplicon)

            if progress_callback and total_pairs > 0:
                pct = ((p_idx + 1) / total_pairs) * 100.0
                progress_callback(pct, f"Evaluated pair {p_idx+1}/{total_pairs} ({len(amplicons)} amplicons)...")

        return amplicons

    def _evaluate_amplicon_pair(
        self,
        pair: PrimerPair,
        f_hit: PrimerHit,
        r_hit: PrimerHit,
        config: SearchConfiguration,
    ) -> Optional[CandidateAmplicon]:
        """Evaluates whether two hits form a valid exponential PCR product."""
        # Must be on the same chromosome/contig
        if f_hit.chromosome != r_hit.chromosome:
            return None

        # Compatible orientations in PCR: primers must face toward each other
        # Orientation 1: FWD on (+), REV on (-)
        # FWD start <= REV end, amplicon span [FWD start, REV end]
        is_facing = False
        amp_start = 0
        amp_end = 0

        f_gstart, f_gend = f_hit.genomic_start, f_hit.genomic_end
        r_gstart, r_gend = r_hit.genomic_start, r_hit.genomic_end

        if f_hit.strand == "+" and r_hit.strand == "-":
            if f_gstart <= r_gend:
                amp_start = f_gstart
                amp_end = r_gend
                is_facing = True
        # Orientation 2: REV on (+), FWD on (-) [inverted genomic locus]
        elif r_hit.strand == "+" and f_hit.strand == "-":
            if r_gstart <= f_gend:
                amp_start = r_gstart
                amp_end = f_gend
                is_facing = True

        if not is_facing:
            return None

        product_size = amp_end - amp_start + 1

        # Check product size bounds
        if product_size < config.min_product_size or product_size > config.max_product_size:
            return None

        # Check if intended target locus
        is_intended = False
        reasons = []

        if pair.expected_chromosome:
            if chromosomes_match(f_hit.chromosome, pair.expected_chromosome):
                if pair.expected_start and pair.expected_end:
                    # Check overlap with expected window
                    overlap = max(0, min(amp_end, pair.expected_end) - max(amp_start, pair.expected_start))
                    if overlap > 0:
                        is_intended = True
                        reasons.append("Coordinates overlap expected target window.")
                    else:
                        dist = min(abs(amp_start - pair.expected_start), abs(amp_end - pair.expected_end))
                        if dist <= config.max_product_size * 2:
                            is_intended = True
                            reasons.append(f"Proximal to target locus (distance {dist} bp).")
                else:
                    is_intended = True
                    reasons.append("Matches expected target chromosome.")

        if is_intended:
            status = ScreeningResultStatus.INTENDED_TARGET_CANDIDATE
            is_off_target = False
            reasons.append(f"Amplicon length {product_size} bp fits expected window.")
        else:
            status = ScreeningResultStatus.POTENTIAL_OFF_TARGET_AMPLICON
            is_off_target = True
            reasons.append(
                f"Predicted {product_size} bp amplicon at unintended locus {f_hit.chromosome}:{amp_start}-{amp_end}."
            )

        amplicon_id = f"amp_{pair.pair_id}_{f_hit.chromosome}_{amp_start}_{amp_end}"
        return CandidateAmplicon(
            amplicon_id=amplicon_id,
            pair_id=pair.pair_id,
            gene=pair.gene,
            variant_id=pair.variant_id,
            allele_class=pair.allele_class,
            chromosome=f_hit.chromosome,
            start=amp_start,
            end=amp_end,
            product_size=product_size,
            fwd_hit=f_hit,
            rev_hit=r_hit,
            classification=status,
            classification_reasons=reasons,
            is_intended_target=is_intended,
            is_off_target=is_off_target,
        )

    def _compile_summaries(
        self,
        primers: List[PrimerRecord],
        pairs: List[PrimerPair],
        hits: List[PrimerHit],
        amplicons: List[CandidateAmplicon],
        reference_meta: ReferenceGenomeMetadata,
        config: SearchConfiguration,
    ) -> List[PrimerSpecificitySummary]:
        """Compiles overall specificity classification per primer."""
        hits_by_primer: Dict[str, List[PrimerHit]] = collections.defaultdict(list)
        for h in hits:
            hits_by_primer[h.primer_id].append(h)

        amplicons_by_primer: Dict[str, List[CandidateAmplicon]] = collections.defaultdict(list)
        for a in amplicons:
            amplicons_by_primer[a.fwd_hit.primer_id].append(a)
            amplicons_by_primer[a.rev_hit.primer_id].append(a)

        summaries: List[PrimerSpecificitySummary] = []
        is_interval = reference_meta.is_interval_limited

        for primer in primers:
            p_hits = hits_by_primer[primer.primer_id]
            p_amps = amplicons_by_primer[primer.primer_id]

            off_target_amps = [a for a in p_amps if a.is_off_target]
            intended_amps = [a for a in p_amps if a.is_intended_target]

            intended_status = "INTENDED_LOCUS_MATCH" if intended_amps else "INTENDED_LOCUS_NOT_DETECTED"
            notes = []

            if is_interval:
                notes.append("INTERVAL-LIMITED EVALUATION: Screened against targeted intervals; results do NOT represent genome-wide specificity.")

            # Determine classification
            if off_target_amps:
                classification = ScreeningResultStatus.POTENTIAL_OFF_TARGET_AMPLICON
                notes.append(f"{len(off_target_amps)} off-target amplicons predicted.")
            elif len(p_hits) > 1:
                classification = ScreeningResultStatus.POTENTIAL_OFF_TARGET_BINDING
                notes.append(f"{len(p_hits) - 1} secondary binding site(s) found without paired amplicon partner.")
            elif len(p_hits) == 1 and intended_amps:
                classification = ScreeningResultStatus.NO_OFF_TARGET_DETECTED_UNDER_CONFIGURED_SEARCH
                notes.append("Single intended target match. Zero off-target amplicons detected.")
            elif len(p_hits) == 0:
                classification = ScreeningResultStatus.NO_OFF_TARGET_DETECTED_UNDER_CONFIGURED_SEARCH
                notes.append("No genomic binding sites detected under configured thresholds.")
            else:
                classification = ScreeningResultStatus.NO_OFF_TARGET_DETECTED_UNDER_CONFIGURED_SEARCH
                notes.append("Zero off-target amplicons detected under search constraints.")

            summary = PrimerSpecificitySummary(
                primer_id=primer.primer_id,
                pair_id=primer.pair_id,
                gene=primer.gene,
                variant_id=primer.variant_id,
                allele_class=primer.allele_class,
                primer_role=primer.primer_role,
                sequence=primer.sequence,
                binding_site_count=len(p_hits),
                off_target_amplicon_count=len(off_target_amps),
                intended_status=intended_status,
                search_completeness="COMPLETE" if not is_interval else "INTERVAL_LIMITED",
                classification=classification,
                notes="; ".join(notes),
            )
            summaries.append(summary)

        return summaries

    def enrich_amplicons_with_ucsc_annotations(
        self,
        amplicons: List[CandidateAmplicon],
        provider: Optional[Any] = None,
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> None:
        """Enriches candidate amplicons with UCSC track annotations (genes, cytoband, feature context)."""
        from genetool.providers.ucsc import UcscGenomeProvider
        p = provider or UcscGenomeProvider()
        total = len(amplicons)
        for idx, amp in enumerate(amplicons):
            try:
                st_0based = max(0, amp.start - 1)
                en_0based = amp.end
                ann = p.annotate_interval(chrom=amp.chromosome, start=st_0based, end=en_0based)
                amp.ucsc_annotations = ann
            except Exception as e:
                logger.warning(f"Could not fetch UCSC annotations for {amp.amplicon_id}: {e}")
            if progress_callback and total > 0:
                pct = ((idx + 1) / total) * 100.0
                progress_callback(pct, f"Annotated amplicon {idx+1}/{total} via UCSC...")

