"""Data models for Genome-Wide Primer Specificity Screening."""

from __future__ import annotations
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class ScreeningResultStatus(str, Enum):
    """Standardized result statuses for primer specificity screening."""
    INTENDED_TARGET_CANDIDATE = "INTENDED_TARGET_CANDIDATE"
    POTENTIAL_OFF_TARGET_BINDING = "POTENTIAL_OFF_TARGET_BINDING"
    POTENTIAL_OFF_TARGET_AMPLICON = "POTENTIAL_OFF_TARGET_AMPLICON"
    NO_OFF_TARGET_DETECTED_UNDER_CONFIGURED_SEARCH = "NO_OFF_TARGET_DETECTED_UNDER_CONFIGURED_SEARCH"
    INCOMPLETE_SEARCH = "INCOMPLETE_SEARCH"
    UNRESOLVED = "UNRESOLVED"
    INVALID_INPUT = "INVALID_INPUT"


class PrimerRole(str, Enum):
    """Orientation / role of a primer within a PCR reaction."""
    FORWARD = "FORWARD"
    REVERSE = "REVERSE"
    PROBE = "PROBE"


class AlleleClass(str, Enum):
    """Target allele classification."""
    MUTANT = "MUTANT"
    WT = "WT"
    CONVENTIONAL = "CONVENTIONAL"
    BOTH = "BOTH"
    UNKNOWN = "UNKNOWN"


class ReferenceAcquisitionMode(str, Enum):
    """Reference genome acquisition and screening mode."""
    LOCAL_REFERENCE = "LOCAL_REFERENCE"                 # Comprehensive genome-wide (Recommended)
    UCSC_ASSISTED_INTERVAL = "UCSC_ASSISTED_INTERVAL"   # Target intervals only (Interval-limited)


@dataclass
class PrimerRecord:
    """Represents an individual primer oligo within a panel."""
    primer_id: str
    sequence: str
    primer_role: PrimerRole = PrimerRole.FORWARD
    pair_id: str = ""
    gene: str = ""
    variant_id: str = ""
    allele_class: str = "CONVENTIONAL"
    selection_status: str = "ACTIVE"
    expected_chromosome: str = ""
    expected_start: Optional[int] = None   # 1-based start
    expected_end: Optional[int] = None     # 1-based end
    tm: Optional[float] = None
    gc_pct: Optional[float] = None
    length: int = 0
    discriminating_base: str = ""          # For allele-specific 3' base
    raw_metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.sequence = self.sequence.strip().upper()
        if not self.length:
            self.length = len(self.sequence)
        if isinstance(self.primer_role, str):
            r = self.primer_role.upper()
            if "REV" in r:
                self.primer_role = PrimerRole.REVERSE
            elif "PROBE" in r:
                self.primer_role = PrimerRole.PROBE
            else:
                self.primer_role = PrimerRole.FORWARD


@dataclass
class PrimerPair:
    """Represents a paired forward and reverse PCR primer assay."""
    pair_id: str
    forward_primer: PrimerRecord
    reverse_primer: PrimerRecord
    gene: str = ""
    variant_id: str = ""
    allele_class: str = "CONVENTIONAL"
    expected_product_size: Optional[int] = None
    expected_chromosome: str = ""
    expected_start: Optional[int] = None
    expected_end: Optional[int] = None
    probe_primer: Optional[PrimerRecord] = None


@dataclass
class PrimerHit:
    """Represents an individual primer-binding site identified in the reference genome."""
    hit_id: str
    primer_id: str
    chromosome: str
    start: int                             # 1-based coordinate (5' end on + strand, 3' end on - strand)
    end: int                               # 1-based coordinate (3' end on + strand, 5' end on - strand)
    strand: str                            # "+" or "-"
    identity_pct: float
    coverage_pct: float
    mismatches: int
    gaps: int
    mismatch_positions: List[int] = field(default_factory=list)  # 1-based relative to primer 5' end (1..len)
    three_prime_mismatches: int = 0        # Mismatches in the terminal 3' window (e.g. last 5 bp)
    terminal_base_mismatch: bool = False   # True if 3'-most base mismatches
    alignment_score: float = 0.0
    binding_sequence: str = ""             # Genomic sequence at target
    primer_sequence: str = ""              # Primer sequence
    search_engine: str = ""
    ucsc_annotations: Dict[str, Any] = field(default_factory=dict)

    @property
    def genomic_start(self) -> int:
        """Normalized 1-based genomic start (min coordinate)."""
        return min(self.start, self.end)

    @property
    def genomic_end(self) -> int:
        """Normalized 1-based genomic end (max coordinate)."""
        return max(self.start, self.end)


@dataclass
class CandidateAmplicon:
    """Represents a predicted PCR product formed by compatible forward and reverse hits."""
    amplicon_id: str
    pair_id: str
    gene: str
    variant_id: str
    allele_class: str
    chromosome: str
    start: int                             # 1-based genomic start of amplicon
    end: int                               # 1-based genomic end of amplicon
    product_size: int                      # Amplicon size in bp (inclusive)
    fwd_hit: PrimerHit
    rev_hit: PrimerHit
    classification: ScreeningResultStatus
    classification_reasons: List[str] = field(default_factory=list)
    is_intended_target: bool = False
    is_off_target: bool = False
    probe_hit: Optional[PrimerHit] = None
    notes: str = ""
    ucsc_annotations: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "amplicon_id": self.amplicon_id,
            "pair_id": self.pair_id,
            "gene": self.gene,
            "variant_id": self.variant_id,
            "allele_class": self.allele_class,
            "chromosome": self.chromosome,
            "start": self.start,
            "end": self.end,
            "product_size": self.product_size,
            "fwd_primer_id": self.fwd_hit.primer_id,
            "fwd_strand": self.fwd_hit.strand,
            "fwd_mismatches": self.fwd_hit.mismatches,
            "fwd_3p_mismatches": self.fwd_hit.three_prime_mismatches,
            "rev_primer_id": self.rev_hit.primer_id,
            "rev_strand": self.rev_hit.strand,
            "rev_mismatches": self.rev_hit.mismatches,
            "rev_3p_mismatches": self.rev_hit.three_prime_mismatches,
            "classification": self.classification.value,
            "is_intended_target": self.is_intended_target,
            "is_off_target": self.is_off_target,
            "reasons": "; ".join(self.classification_reasons),
            "notes": self.notes,
            "ucsc_gene": self.ucsc_annotations.get("gene_symbol") or (self.ucsc_annotations.get("genes", [""])[0] if self.ucsc_annotations.get("genes") else ""),
            "ucsc_cytoband": self.ucsc_annotations.get("cytoband", ""),
            "ucsc_context": self.ucsc_annotations.get("feature_context") or self.ucsc_annotations.get("feature_type", ""),
        }


@dataclass
class PrimerSpecificitySummary:
    """Aggregated specificity assessment for an individual primer."""
    primer_id: str
    pair_id: str
    gene: str
    variant_id: str
    allele_class: str
    primer_role: PrimerRole
    sequence: str
    binding_site_count: int = 0
    off_target_amplicon_count: int = 0
    intended_status: str = "NOT_EVALUATED"
    search_completeness: str = "COMPLETE"
    classification: ScreeningResultStatus = ScreeningResultStatus.UNRESOLVED
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "primer_id": self.primer_id,
            "pair_id": self.pair_id,
            "gene": self.gene,
            "variant_id": self.variant_id,
            "allele_class": self.allele_class,
            "primer_role": self.primer_role.value if hasattr(self.primer_role, "value") else str(self.primer_role),
            "sequence": self.sequence,
            "binding_site_count": self.binding_site_count,
            "off_target_amplicon_count": self.off_target_amplicon_count,
            "intended_status": self.intended_status,
            "search_completeness": self.search_completeness,
            "classification": self.classification.value,
            "notes": self.notes,
        }


@dataclass
class ReferenceGenomeMetadata:
    """Metadata describing a reference genome and its search index."""
    name: str
    accession: str
    release: str
    source: str
    scope: str                             # e.g., "Primary Assembly", "Complete Assembly"
    file_path: str
    file_size_bytes: int = 0
    sha256: str = ""
    sequence_count: int = 0
    total_bp: int = 0
    indexed_date: str = ""
    indexing_engine: str = ""
    index_path: str = ""
    index_checksum: str = ""
    is_compressed: bool = False
    provider: str = "Local"                # "NCBI", "UCSC", "Local"
    is_interval_limited: bool = False
    acquisition_mode: str = "LOCAL_REFERENCE"
    ucsc_assembly_id: str = "hg38"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ReferenceGenomeMetadata':
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class SearchConfiguration:
    """Configuration parameters for in-silico PCR search and amplicon analysis."""
    max_mismatches: int = 2
    max_three_prime_mismatches: int = 1
    three_prime_window: int = 5            # Size in nt of 3' terminal window
    min_identity_pct: float = 80.0
    min_coverage_pct: float = 90.0
    min_product_size: int = 80
    max_product_size: int = 250
    max_hits_per_primer: int = 2000
    backend_type: str = "auto"             # "auto", "blastn", "kmer"
    blast_word_size: int = 7
    blast_evalue: float = 1000.0
    threads: int = 4
    allow_degenerate: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SpecificityRunManifest:
    """Audit manifest documenting an entire specificity screening run."""
    run_id: str
    timestamp_utc: str
    genetool_version: str
    os_info: str
    reference_name: str
    reference_accession: str
    reference_scope: str
    reference_sha256: str
    search_backend: str
    backend_version: str
    index_checksum: str
    primer_input_path: str
    primer_input_sha256: str
    total_primers_screened: int
    total_pairs_screened: int
    search_parameters: Dict[str, Any]
    product_size_limits: Tuple[int, int]
    completed_primers_count: int
    failed_primers_count: int
    excluded_primers_count: int
    unresolved_primers_count: int
    intended_amplicons_found: int
    off_target_amplicons_found: int
    reference_provider: str = "Local"
    reference_mode: str = "LOCAL_REFERENCE"
    ucsc_assembly_id: str = "hg38"
    is_interval_limited: bool = False
    ucsc_provider_metadata: Dict[str, Any] = field(default_factory=dict)
    output_checksums: Dict[str, str] = field(default_factory=dict)
    warnings_and_limitations: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
