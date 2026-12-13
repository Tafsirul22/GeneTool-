"""Table-driven accession classifier for RefSeq, GenBank/ENA/DDBJ, UniProt, and legacy GIs."""

from __future__ import annotations
import re
from typing import List, Optional, Tuple
from pydantic import BaseModel
from genetool.core.models import AccessionClass, MoleculeType


class ClassificationResult(BaseModel):
    raw_token: str
    cleaned_token: str
    accession: str
    version: Optional[str] = None
    accession_class: AccessionClass
    molecule_type: MoleculeType
    confidence: float
    is_valid: bool
    rejection_reason: Optional[str] = None
    candidate_providers: List[str]  # e.g. ["ncbi"], ["uniprot"]


# RefSeq prefixes: (prefix, AccessionClass, MoleculeType, confidence)
REFSEQ_PREFIXES = {
    # Genomic
    "NC_": (AccessionClass.REFSEQ_GENOMIC, MoleculeType.DNA, 0.99),
    "NG_": (AccessionClass.REFSEQ_GENOMIC, MoleculeType.DNA, 0.99),
    "NT_": (AccessionClass.REFSEQ_GENOMIC, MoleculeType.DNA, 0.99),
    "NW_": (AccessionClass.REFSEQ_GENOMIC, MoleculeType.DNA, 0.99),
    "AC_": (AccessionClass.REFSEQ_GENOMIC, MoleculeType.DNA, 0.99),
    # mRNA / Non-coding RNA
    "NM_": (AccessionClass.REFSEQ_MRNA, MoleculeType.RNA, 0.99),
    "NR_": (AccessionClass.REFSEQ_MRNA, MoleculeType.RNA, 0.99),
    "XM_": (AccessionClass.REFSEQ_MRNA, MoleculeType.RNA, 0.95),
    "XR_": (AccessionClass.REFSEQ_MRNA, MoleculeType.RNA, 0.95),
    # Protein
    "NP_": (AccessionClass.REFSEQ_PROTEIN, MoleculeType.PROTEIN, 0.99),
    "XP_": (AccessionClass.REFSEQ_PROTEIN, MoleculeType.PROTEIN, 0.95),
    "WP_": (AccessionClass.REFSEQ_PROTEIN, MoleculeType.PROTEIN, 0.99),
    "YP_": (AccessionClass.REFSEQ_PROTEIN, MoleculeType.PROTEIN, 0.99),
    "AP_": (AccessionClass.REFSEQ_PROTEIN, MoleculeType.PROTEIN, 0.99),
}

# Regex patterns for GenBank, UniProt, GI
RE_REFSEQ = re.compile(r"^([A-Z]{2}_[0-9]{6,12})(?:\.([0-9]+))?$", re.IGNORECASE)
RE_GI = re.compile(r"^(?:GI:?)?([0-9]{4,12})$", re.IGNORECASE)

# GenBank protein: 3 letters + 5 digits
RE_GB_PROTEIN = re.compile(r"^([A-Z]{3}[0-9]{5})(?:\.([0-9]+))?$", re.IGNORECASE)

# GenBank / ENA / DDBJ nucleotide
# 1 letter + 5 digits (e.g. U12345, M12345, J01415)
RE_GB_NUCL_1_5 = re.compile(r"^([A-Z][0-9]{5})(?:\.([0-9]+))?$", re.IGNORECASE)
# 2 letters + 6 digits (e.g. AF123456, AY123456)
RE_GB_NUCL_2_6 = re.compile(r"^([A-Z]{2}[0-9]{6})(?:\.([0-9]+))?$", re.IGNORECASE)
# 4 letters + 8-10 digits (e.g. CP000001, AL12345678)
RE_GB_NUCL_4_8 = re.compile(r"^([A-Z]{4}[0-9]{8,10})(?:\.([0-9]+))?$", re.IGNORECASE)
# WGS contig: 4 letters + 2 digits (version) + 6-8 digits (e.g. AAAA01000001)
RE_GB_WGS = re.compile(r"^([A-Z]{4}[0-9]{2}[0-9]{6,8})(?:\.([0-9]+))?$", re.IGNORECASE)

# UniProt regex
# Standard 6-character: [OPQ][0-9][A-Z0-9]{3}[0-9] or [A-NR-Z][0-9][A-Z][A-Z0-9]{2}[0-9]
# Standard 10-character: [A-Z0-9]{10}
# Optional isoform: -[0-9]+
RE_UNIPROT_6 = re.compile(
    r"^([OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9][A-Z][A-Z0-9]{2}[0-9])(?:-([0-9]+))?$",
    re.IGNORECASE
)
RE_UNIPROT_10 = re.compile(
    r"^([A-NR-Z][0-9][A-Z][A-Z0-9]{2}[0-9][A-Z0-9]{3}[0-9])(?:-([0-9]+))?$",
    re.IGNORECASE
)


class AccessionClassifier:
    """Table-driven classifier for biological sequence accessions."""

    @classmethod
    def classify(cls, token: str) -> ClassificationResult:
        raw_token = token
        cleaned = token.strip()

        if not cleaned:
            return ClassificationResult(
                raw_token=raw_token,
                cleaned_token=cleaned,
                accession="",
                version=None,
                accession_class=AccessionClass.UNKNOWN,
                molecule_type=MoleculeType.UNKNOWN,
                confidence=0.0,
                is_valid=False,
                rejection_reason="Empty token",
                candidate_providers=[]
            )

        # Check for legacy GI numbers
        m_gi = RE_GI.match(cleaned)
        if m_gi and not any(cleaned.upper().startswith(p) for p in ["NC_", "NG_", "NT_", "NW_", "NM_", "NR_", "XM_", "XR_", "NP_", "XP_", "WP_", "YP_", "AP_"]):
            # Pure integer or GI:123456
            gi_num = m_gi.group(1)
            return ClassificationResult(
                raw_token=raw_token,
                cleaned_token=cleaned,
                accession=gi_num,
                version=None,
                accession_class=AccessionClass.GI_OBSOLETE,
                molecule_type=MoleculeType.UNKNOWN,
                confidence=1.0,
                is_valid=False,
                rejection_reason=(
                    f"Numeric GI identifier '{cleaned}' is rejected: NCBI retired GI numbers "
                    "in September 2016 in favor of accession.version format. Please use the "
                    "corresponding RefSeq or GenBank accession number (e.g., NC_... or NM_...)."
                ),
                candidate_providers=[]
            )

        # Check RefSeq
        m_refseq = RE_REFSEQ.match(cleaned)
        if m_refseq:
            acc_base = m_refseq.group(1).upper()
            ver = m_refseq.group(2)
            prefix = acc_base[:3]
            if prefix in REFSEQ_PREFIXES:
                acc_cls, mol_type, conf = REFSEQ_PREFIXES[prefix]
                return ClassificationResult(
                    raw_token=raw_token,
                    cleaned_token=cleaned,
                    accession=acc_base,
                    version=ver,
                    accession_class=acc_cls,
                    molecule_type=mol_type,
                    confidence=conf,
                    is_valid=True,
                    rejection_reason=None,
                    candidate_providers=["ncbi"]
                )

        # Check GenBank Protein (3 letters + 5 digits, e.g. AAA12345)
        m_gb_prot = RE_GB_PROTEIN.match(cleaned)
        if m_gb_prot:
            acc_base = m_gb_prot.group(1).upper()
            ver = m_gb_prot.group(2)
            # Make sure it does not conflict with UniProt
            return ClassificationResult(
                raw_token=raw_token,
                cleaned_token=cleaned,
                accession=acc_base,
                version=ver,
                accession_class=AccessionClass.GENBANK_PROTEIN,
                molecule_type=MoleculeType.PROTEIN,
                confidence=0.90,
                is_valid=True,
                rejection_reason=None,
                candidate_providers=["ncbi"]
            )

        # Check UniProt (P01308, Q9Y6K1, etc.)
        m_uni6 = RE_UNIPROT_6.match(cleaned)
        if m_uni6:
            acc_base = m_uni6.group(1).upper()
            isoform = m_uni6.group(2)
            return ClassificationResult(
                raw_token=raw_token,
                cleaned_token=cleaned,
                accession=acc_base,
                version=isoform,
                accession_class=AccessionClass.UNIPROT_PROTEIN,
                molecule_type=MoleculeType.PROTEIN,
                confidence=0.95,
                is_valid=True,
                rejection_reason=None,
                candidate_providers=["uniprot", "ncbi"]
            )

        m_uni10 = RE_UNIPROT_10.match(cleaned)
        if m_uni10:
            acc_base = m_uni10.group(1).upper()
            isoform = m_uni10.group(2)
            return ClassificationResult(
                raw_token=raw_token,
                cleaned_token=cleaned,
                accession=acc_base,
                version=isoform,
                accession_class=AccessionClass.UNIPROT_PROTEIN,
                molecule_type=MoleculeType.PROTEIN,
                confidence=0.95,
                is_valid=True,
                rejection_reason=None,
                candidate_providers=["uniprot"]
            )

        # Check GenBank / ENA / DDBJ Nucleotide formats
        for regex, conf in [
            (RE_GB_NUCL_1_5, 0.85),
            (RE_GB_NUCL_2_6, 0.90),
            (RE_GB_NUCL_4_8, 0.90),
            (RE_GB_WGS, 0.85),
        ]:
            m = regex.match(cleaned)
            if m:
                acc_base = m.group(1).upper()
                ver = m.group(2)
                return ClassificationResult(
                    raw_token=raw_token,
                    cleaned_token=cleaned,
                    accession=acc_base,
                    version=ver,
                    accession_class=AccessionClass.GENBANK_NUCLEOTIDE,
                    molecule_type=MoleculeType.DNA,
                    confidence=conf,
                    is_valid=True,
                    rejection_reason=None,
                    candidate_providers=["ncbi"]
                )

        # If not matching any recognized pattern
        return ClassificationResult(
            raw_token=raw_token,
            cleaned_token=cleaned,
            accession=cleaned,
            version=None,
            accession_class=AccessionClass.UNKNOWN,
            molecule_type=MoleculeType.UNKNOWN,
            confidence=0.1,
            is_valid=False,
            rejection_reason=(
                f"Unrecognized accession format: '{cleaned}'. "
                "Expected RefSeq (e.g. NM_000546), GenBank (e.g. U12345, AF123456), "
                "or UniProt (e.g. P01308)."
            ),
            candidate_providers=["ncbi"]
        )
