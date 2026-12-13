"""Resolution policy engine enforcing deterministic molecule resolution and candidate discovery."""

from __future__ import annotations
import logging
from typing import List, Optional, Tuple
from genetool.core.accession import AccessionClassifier
from genetool.core.models import (
    AccessionClass,
    CandidateOption,
    ErrorCode,
    MoleculeType,
    SequenceRecord,
    TargetChoice,
)
from genetool.providers.base import FetchResult
from genetool.providers.ncbi import NCBIProvider
from genetool.providers.uniprot import UniProtProvider

logger = logging.getLogger(__name__)


class ResolutionPolicy:
    """Enforces resolution rules according to Section 4.4."""

    def __init__(self, ncbi_provider: NCBIProvider, uniprot_provider: UniProtProvider):
        self.ncbi = ncbi_provider
        self.uniprot = uniprot_provider

    def resolve(
        self,
        accession: str,
        target_choice: TargetChoice = TargetChoice.AUTO,
        rna_as_u: bool = True
    ) -> FetchResult:
        """Resolves an accession and target choice according to resolution rules.
        Never substitutes genomic DNA for mRNA or protein.
        """
        classification = AccessionClassifier.classify(accession)
        if not classification.is_valid:
            return FetchResult(
                success=False,
                error_code=ErrorCode.MALFORMED,
                error_message=classification.rejection_reason or "Invalid accession",
                suggested_action="Verify the accession syntax."
            )

        acc_class = classification.accession_class
        acc_token = classification.accession + (f".{classification.version}" if classification.version else "")

        # 1. UniProt Protein
        if acc_class == AccessionClass.UNIPROT_PROTEIN:
            if target_choice in (TargetChoice.AUTO, TargetChoice.PROTEIN):
                res = self.uniprot.fetch_record(acc_token, target_choice)
                return res
            else:
                # Target is mRNA or Genomic for UniProt accession
                # Fetch UniProt record first to get cross references
                uni_res = self.uniprot.fetch_record(acc_token, target_choice)
                if not uni_res.success or not uni_res.record:
                    return uni_res

                xrefs = uni_res.record.metadata.get("uniprot_xrefs", [])
                candidates: List[CandidateOption] = []
                for xref in xrefs:
                    db_name = xref.get("db", "")
                    x_id = xref.get("id", "")
                    if db_name in ("RefSeq", "EMBL", "Ensembl"):
                        mol = MoleculeType.RNA if x_id.startswith("NM_") else MoleculeType.DNA
                        candidates.append(CandidateOption(
                            candidate_id=x_id,
                            accession=x_id,
                            database=db_name.lower(),
                            molecule_type=mol,
                            description=f"Nucleotide cross-reference from UniProt {acc_token}",
                            confidence=0.9
                        ))

                if candidates:
                    return FetchResult(
                        success=False,
                        error_code=ErrorCode.AMBIGUOUS,
                        error_message=f"UniProt protein '{acc_token}' references {len(candidates)} nucleotide cross-references.",
                        suggested_action="Choose desired nucleotide candidate from the list below.",
                        candidates=candidates,
                        database="uniprot"
                    )
                else:
                    return FetchResult(
                        success=False,
                        error_code=ErrorCode.WRONG_MOLECULE_TYPE,
                        error_message=f"Cannot resolve {target_choice.value} from UniProt protein '{acc_token}': No nucleotide cross-references found.",
                        suggested_action="Provide a genomic or transcript accession directly.",
                        database="uniprot"
                    )

        # 2. RefSeq mRNA (NM_, NR_, XM_, XR_)
        if acc_class == AccessionClass.REFSEQ_MRNA:
            if target_choice in (TargetChoice.AUTO, TargetChoice.MRNA):
                res = self.ncbi.fetch_record(acc_token, target_choice)
                if res.success and res.record and not rna_as_u:
                    res.record.sequence = res.record.sequence.replace("U", "T")
                return res

            elif target_choice == TargetChoice.PROTEIN:
                # Follow linked protein(s) via elink
                return self._resolve_mrna_to_protein(acc_token)

            elif target_choice == TargetChoice.GENOMIC:
                # Find genomic record / locus
                return self._resolve_mrna_to_genomic(acc_token)

        # 3. RefSeq / GenBank Protein (NP_, XP_, WP_, YP_, AP_, GenBank protein)
        if acc_class in (AccessionClass.REFSEQ_PROTEIN, AccessionClass.GENBANK_PROTEIN):
            if target_choice in (TargetChoice.AUTO, TargetChoice.PROTEIN):
                return self.ncbi.fetch_record(acc_token, target_choice)

            elif target_choice in (TargetChoice.MRNA, TargetChoice.GENOMIC):
                # Resolve via coded_by
                return self._resolve_protein_to_nucleotide(acc_token, target_choice)

        # 4. RefSeq Genomic (NC_, NG_, NT_, NW_) or GenBank Nucleotide
        if acc_class in (AccessionClass.REFSEQ_GENOMIC, AccessionClass.GENBANK_NUCLEOTIDE):
            if target_choice in (TargetChoice.AUTO, TargetChoice.GENOMIC):
                return self.ncbi.fetch_record(acc_token, target_choice)

            elif target_choice == TargetChoice.PROTEIN:
                # Genomic -> Protein: fetch annotated CDS proteins, list all, user selects
                # Rule: Never substitute genomic DNA for protein!
                return self._resolve_genomic_to_proteins(acc_token)

            elif target_choice == TargetChoice.MRNA:
                # Genomic -> mRNA: fetch annotated transcripts, list candidates
                return self._resolve_genomic_to_mrna(acc_token)

        # Fallback direct fetch
        return self.ncbi.fetch_record(acc_token, target_choice)

    def _resolve_mrna_to_protein(self, mrna_acc: str) -> FetchResult:
        """Resolves NM_ mRNA to linked protein(s). If multiple, returns candidates."""
        # First fetch the mRNA record to inspect CDS / protein_id feature
        mrna_res = self.ncbi.fetch_record(mrna_acc)
        if not mrna_res.success or not mrna_res.record:
            return mrna_res

        protein_ids = []
        for feat in mrna_res.record.features:
            if feat.feature_type == "CDS":
                pid = feat.protein_id
                if pid:
                    protein_ids.append((pid, feat.product or feat.gene_name or ""))

        if len(protein_ids) == 1:
            # Unambiguous: fetch linked protein
            prot_acc, _ = protein_ids[0]
            logger.info(f"Unambiguous protein link found for {mrna_acc}: {prot_acc}")
            return self.ncbi.fetch_record(prot_acc, TargetChoice.PROTEIN)

        elif len(protein_ids) > 1:
            # Ambiguous: list candidates for user choice
            candidates = [
                CandidateOption(
                    candidate_id=pid,
                    accession=pid,
                    database="ncbi",
                    molecule_type=MoleculeType.PROTEIN,
                    description=desc,
                    confidence=0.95
                )
                for pid, desc in protein_ids
            ]
            return FetchResult(
                success=False,
                error_code=ErrorCode.AMBIGUOUS,
                error_message=f"mRNA '{mrna_acc}' annotates {len(candidates)} linked proteins.",
                suggested_action="Select which protein to download from candidates.",
                candidates=candidates,
                database="ncbi"
            )

        # Fallback to elink
        try:
            links = self.ncbi.esearch("protein", f"{mrna_acc}[Nucleotide Accession]")
            if len(links) == 1:
                return self.ncbi.fetch_record(links[0], TargetChoice.PROTEIN)
        except Exception as e:
            logger.warning("NCBI elink protein lookup failed for %s: %s", mrna_acc, e)

        return FetchResult(
            success=False,
            error_code=ErrorCode.WRONG_MOLECULE_TYPE,
            error_message=f"No linked protein found for mRNA '{mrna_acc}'.",
            suggested_action="Check if mRNA is a non-coding RNA (e.g. NR_).",
            database="ncbi"
        )

    def _resolve_mrna_to_genomic(self, mrna_acc: str) -> FetchResult:
        """Finds genomic record/locus for an mRNA, offering region download."""
        try:
            uids = self.ncbi.esearch("nuccore", f"{mrna_acc}[Title] OR {mrna_acc}[Cross Reference]")
            candidates: List[CandidateOption] = []
            for uid in uids[:5]:
                summary = self.ncbi.esummary("nuccore", uid)
                title = summary.get("Title", "")
                acc = summary.get("Caption", uid)
                length_str = summary.get("Length")
                length = int(length_str) if length_str and length_str.isdigit() else None
                candidates.append(CandidateOption(
                    candidate_id=acc,
                    accession=acc,
                    database="ncbi",
                    molecule_type=MoleculeType.DNA,
                    description=title,
                    length=length,
                    confidence=0.8
                ))

            if candidates:
                return FetchResult(
                    success=False,
                    error_code=ErrorCode.AMBIGUOUS,
                    error_message=f"Found {len(candidates)} candidate genomic loci for mRNA '{mrna_acc}'.",
                    suggested_action="Select genomic candidate and specify region or whole chromosome.",
                    candidates=candidates,
                    database="ncbi"
                )
        except Exception as e:
            logger.debug(f"Genomic resolution search error: {e}")

        return FetchResult(
            success=False,
            error_code=ErrorCode.WRONG_MOLECULE_TYPE,
            error_message=f"Cannot automatically determine genomic chromosome for '{mrna_acc}'.",
            suggested_action="Specify chromosome accession directly (e.g. NC_...).",
            database="ncbi"
        )

    def _resolve_protein_to_nucleotide(self, prot_acc: str, target: TargetChoice) -> FetchResult:
        """Resolves NP_ protein to mRNA or genomic via coded_by / elink."""
        prot_res = self.ncbi.fetch_record(prot_acc, TargetChoice.PROTEIN)
        if not prot_res.success or not prot_res.record:
            return prot_res

        # Check coded_by qualifier in CDS feature if available
        coded_by_candidates: List[str] = []
        for feat in prot_res.record.features:
            coded_by = feat.get_qualifier("coded_by")
            if coded_by:
                # E.g. NM_000546.6:100..1200
                acc_part = coded_by.split(":")[0]
                coded_by_candidates.append(acc_part)

        if coded_by_candidates:
            target_acc = coded_by_candidates[0]
            return self.ncbi.fetch_record(target_acc, target)

        return FetchResult(
            success=False,
            error_code=ErrorCode.WRONG_MOLECULE_TYPE,
            error_message=f"No 'coded_by' nucleotide cross-reference found on protein record '{prot_acc}'.",
            suggested_action="Provide nucleotide accession directly.",
            database="ncbi"
        )

    def _resolve_genomic_to_proteins(self, genomic_acc: str) -> FetchResult:
        """Extracts annotated CDS proteins from a genomic record and presents candidates.
        Rule: NEVER substitute genomic DNA for protein!
        """
        genomic_res = self.ncbi.fetch_record(genomic_acc, TargetChoice.GENOMIC)
        if not genomic_res.success or not genomic_res.record:
            return genomic_res

        candidates: List[CandidateOption] = []
        for feat in genomic_res.record.features:
            if feat.feature_type == "CDS":
                pid = feat.protein_id or feat.id
                desc = feat.product or feat.gene_name or "CDS protein"
                candidates.append(CandidateOption(
                    candidate_id=pid,
                    accession=pid,
                    database="ncbi",
                    molecule_type=MoleculeType.PROTEIN,
                    description=desc,
                    length=len(feat.translation) if feat.translation else None,
                    confidence=0.95
                ))

        if candidates:
            return FetchResult(
                success=False,
                error_code=ErrorCode.AMBIGUOUS,
                error_message=f"Genomic record '{genomic_acc}' contains {len(candidates)} annotated CDS proteins.",
                suggested_action="Select which CDS protein to download from candidates below.",
                candidates=candidates,
                database="ncbi"
            )

        return FetchResult(
            success=False,
            error_code=ErrorCode.WRONG_MOLECULE_TYPE,
            error_message=f"Genomic record '{genomic_acc}' contains no annotated CDS protein features.",
            suggested_action="Use Local Derivation to predict ORFs or provide a protein accession.",
            database="ncbi"
        )

    def _resolve_genomic_to_mrna(self, genomic_acc: str) -> FetchResult:
        """Finds annotated mRNA features in genomic record."""
        genomic_res = self.ncbi.fetch_record(genomic_acc, TargetChoice.GENOMIC)
        if not genomic_res.success or not genomic_res.record:
            return genomic_res

        candidates: List[CandidateOption] = []
        for feat in genomic_res.record.features:
            if feat.feature_type in ("mRNA", "transcript"):
                acc = feat.get_qualifier("transcript_id") or feat.id
                desc = feat.product or feat.gene_name or "mRNA transcript"
                candidates.append(CandidateOption(
                    candidate_id=acc,
                    accession=acc,
                    database="ncbi",
                    molecule_type=MoleculeType.RNA,
                    description=desc,
                    confidence=0.9
                ))

        if candidates:
            return FetchResult(
                success=False,
                error_code=ErrorCode.AMBIGUOUS,
                error_message=f"Genomic record '{genomic_acc}' contains {len(candidates)} annotated transcripts.",
                suggested_action="Select transcript from candidates below.",
                candidates=candidates,
                database="ncbi"
            )

        return FetchResult(
            success=False,
            error_code=ErrorCode.WRONG_MOLECULE_TYPE,
            error_message=f"No annotated transcripts found on genomic record '{genomic_acc}'.",
            suggested_action="Extract CDS features or use Local Derivation.",
            database="ncbi"
        )
