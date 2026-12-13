"""Core domain models for GeneTool.

Internal coordinate convention:
- All coordinates are 0-based half-open: [start, end)
- start is inclusive (0-indexed)
- end is exclusive (0-indexed)
- strand: 1 for forward (+), -1 for reverse (-), 0 for unknown/unstranded
"""

from __future__ import annotations
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, Field


class MoleculeType(str, Enum):
    DNA = "DNA"
    RNA = "RNA"
    PROTEIN = "PROTEIN"
    UNKNOWN = "UNKNOWN"


class TargetChoice(str, Enum):
    AUTO = "auto"
    GENOMIC = "genomic"
    MRNA = "mrna"
    PROTEIN = "protein"


class AccessionClass(str, Enum):
    REFSEQ_GENOMIC = "refseq_genomic"
    REFSEQ_MRNA = "refseq_mrna"
    REFSEQ_PROTEIN = "refseq_protein"
    GENBANK_NUCLEOTIDE = "genbank_nucleotide"
    GENBANK_PROTEIN = "genbank_protein"
    UNIPROT_PROTEIN = "uniprot_protein"
    GI_OBSOLETE = "gi_obsolete"
    UNKNOWN = "unknown"


class JobStatus(str, Enum):
    PENDING = "pending"
    FETCHING = "fetching"
    CACHED = "cached"
    COMPLETED = "completed"
    FAILED = "failed"
    NEEDS_CHOICE = "needs-choice"
    CANCELLED = "cancelled"


class ErrorCode(str, Enum):
    MALFORMED = "MALFORMED"
    NOT_FOUND = "NOT_FOUND"
    RETIRED_REPLACED = "RETIRED/REPLACED"
    WRONG_MOLECULE_TYPE = "WRONG_MOLECULE_TYPE"
    AMBIGUOUS = "AMBIGUOUS"
    TOO_LARGE = "TOO_LARGE"
    ENDPOINT_UNAVAILABLE = "ENDPOINT_UNAVAILABLE"
    NETWORK_FAILURE = "NETWORK_FAILURE"
    RATE_LIMITED = "RATE_LIMITED"
    PARSE_ERROR = "PARSE_ERROR"
    CANCELLED = "CANCELLED"


class LocationSpan(BaseModel):
    """A contiguous span in 0-based half-open coordinates [start, end)."""
    start: int
    end: int
    strand: int = 1  # 1 for +, -1 for -, 0 for unstranded
    is_start_fuzzy: bool = False  # e.g. <1 in GenBank (5' partial)
    is_end_fuzzy: bool = False    # e.g. >100 in GenBank (3' partial)
    ref_record: Optional[str] = None  # Remote accession if cross-reference (e.g. NC_1234:100..200)

    @property
    def length(self) -> int:
        return max(0, self.end - self.start)

    def to_1based_string(self) -> str:
        s = f"<{self.start + 1}" if self.is_start_fuzzy else f"{self.start + 1}"
        e = f">{self.end}" if self.is_end_fuzzy else f"{self.end}"
        base = f"{s}..{e}"
        if self.ref_record:
            base = f"{self.ref_record}:{base}"
        return f"complement({base})" if self.strand == -1 else base


class CompoundLocation(BaseModel):
    """Compound location containing multiple spans (e.g. join, order)."""
    operator: str = "join"  # "join", "order", "complement"
    parts: List[LocationSpan] = Field(default_factory=list)
    strand: int = 1
    circular_origin: bool = False  # True if span wraps over circular genome origin (e.g. len-50..50)

    @property
    def length(self) -> int:
        return sum(part.length for part in self.parts)

    def to_1based_string(self) -> str:
        inner = ",".join(p.to_1based_string() for p in self.parts)
        res = f"{self.operator}({inner})"
        if self.strand == -1:
            res = f"complement({res})"
        return res


FeatureLocation = Union[LocationSpan, CompoundLocation]


class Feature(BaseModel):
    """Annotated sequence feature (e.g. CDS, mRNA, gene, exon)."""
    id: str
    feature_type: str  # "CDS", "gene", "mRNA", "exon", etc.
    location: FeatureLocation
    qualifiers: Dict[str, List[str]] = Field(default_factory=dict)

    def get_qualifier(self, key: str, default: Optional[str] = None) -> Optional[str]:
        vals = self.qualifiers.get(key, [])
        return vals[0] if vals else default

    @property
    def gene_name(self) -> Optional[str]:
        return self.get_qualifier("gene") or self.get_qualifier("locus_tag")

    @property
    def product(self) -> Optional[str]:
        return self.get_qualifier("product")

    @property
    def protein_id(self) -> Optional[str]:
        return self.get_qualifier("protein_id")

    @property
    def translation(self) -> Optional[str]:
        return self.get_qualifier("translation")

    @property
    def codon_start(self) -> int:
        val = self.get_qualifier("codon_start", "1")
        try:
            return int(val)
        except ValueError:
            return 1

    @property
    def feature_id(self) -> str:
        return self.id

    @property
    def start(self) -> int:
        if isinstance(self.location, LocationSpan):
            return self.location.start
        elif isinstance(self.location, CompoundLocation) and self.location.parts:
            return min(p.start for p in self.location.parts)
        return 0

    @property
    def end(self) -> int:
        if isinstance(self.location, LocationSpan):
            return self.location.end
        elif isinstance(self.location, CompoundLocation) and self.location.parts:
            return max(p.end for p in self.location.parts)
        return 0

    @property
    def strand(self) -> int:
        return self.location.strand

    @property
    def transl_table(self) -> int:
        val = self.get_qualifier("transl_table", "1")
        try:
            return int(val)
        except ValueError:
            return 1


class SequenceRecord(BaseModel):
    """Canonical sequence record in GeneTool."""
    id: str
    accession: str
    version: Optional[str] = None
    accession_version: str
    molecule_type: MoleculeType = MoleculeType.UNKNOWN
    topology: str = "linear"  # "linear" or "circular"
    organism: str = "Unknown"
    taxon_id: Optional[str] = None
    description: str = ""
    sequence: str = ""
    length: int = 0
    features: List[Feature] = Field(default_factory=list)
    source_database: str = "local"  # "ncbi", "uniprot", "local", "derived"
    is_predicted: bool = False
    checksum_sha256: str = ""
    retrieved_at: Optional[datetime] = None
    raw_filename: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @property
    def database_source(self) -> str:
        return self.source_database

    @property
    def sha256_checksum(self) -> str:
        return self.checksum_sha256


class DerivationRecord(BaseModel):
    """Derived sequence (CDS extraction, mature mRNA, protein translation, predicted ORF)."""
    id: str
    source_record_id: str
    derivation_type: str  # "annotated_cds", "annotated_transcript", "translation", "orf_prediction", "gff_extraction"
    feature_id: Optional[str] = None
    settings: Dict[str, Any] = Field(default_factory=dict)
    output_sequence: str
    is_predicted: bool = False  # Set to True for predicted ORFs
    warnings: List[str] = Field(default_factory=list)
    validation_status: str = "VALID"  # "VALID", "WARNING", "INVALID"
    reference_comparison: Optional[Dict[str, Any]] = None  # {identity_pct: float, differences: [...]}
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CandidateOption(BaseModel):
    """Candidate match when accession or query is ambiguous."""
    candidate_id: str
    accession: str
    database: str
    molecule_type: MoleculeType
    description: str
    length: Optional[int] = None
    organism: Optional[str] = None
    confidence: float = 1.0
    extra: Dict[str, Any] = Field(default_factory=dict)


class JobItem(BaseModel):
    """A single accession item in a retrieval or derivation job."""
    input_text: str
    line_number: int
    cleaned_accession: str
    target_choice: TargetChoice = TargetChoice.AUTO
    resolved_accession_version: Optional[str] = None
    database: Optional[str] = None
    organism: Optional[str] = None
    description: Optional[str] = None
    molecule_type: Optional[MoleculeType] = None
    length: Optional[int] = None
    status: JobStatus = JobStatus.PENDING
    error_code: Optional[ErrorCode] = None
    error_details: Optional[str] = None
    suggested_action: Optional[str] = None
    source: str = "pending"  # "remote", "cached", "local"
    retrieved_at: Optional[datetime] = None
    candidates: List[CandidateOption] = Field(default_factory=list)
    record_id: Optional[str] = None
