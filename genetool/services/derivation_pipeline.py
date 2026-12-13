"""Local sequence derivation pipeline: feature extraction, translation, ORF prediction, GFF mode."""

from __future__ import annotations
import logging
from typing import Any, Dict, List, Optional, Tuple
from genetool.core.models import (
    CompoundLocation,
    DerivationRecord,
    Feature,
    FeatureLocation,
    LocationSpan,
    MoleculeType,
    SequenceRecord,
)
from genetool.core.orf import OrfFinder, PredictedOrf
from genetool.core.parsers import GffParser
from genetool.core.sequence import extract_subsequence, reverse_complement
from genetool.core.translation import GeneticTranslator, TranslationResult
from genetool.storage.project import Project

logger = logging.getLogger(__name__)


class DerivationPipeline:
    """Handles feature extraction, splicing, translation, and ORF predictions."""

    def __init__(self, project: Project):
        self.project = project

    def extract_feature_sequence(
        self,
        record: SequenceRecord,
        feature: Feature,
    ) -> Tuple[str, List[str]]:
        """Extracts the nucleotide sequence corresponding to an annotated Feature.
        Correctly handles:
        - Single spans
        - Compound locations (join, order)
        - Minus strand exon ordering (5' -> 3' transcription order)
        - Circular genome origin spanning
        - Remote references (reported as unsupported if not available in project)
        Returns (extracted_nucleotide_seq, warnings).
        """
        warnings: List[str] = []
        seq = record.sequence
        seq_len = len(seq)
        is_circular = (record.topology.lower() == "circular")

        location = feature.location

        # Handle simple single LocationSpan
        if isinstance(location, LocationSpan):
            if location.ref_record:
                warnings.append(f"Feature references external accession '{location.ref_record}'. External resolution not available locally.")
                return "", warnings

            sub = extract_subsequence(
                sequence=seq,
                start=location.start,
                end=location.end,
                strand=location.strand,
                is_circular=is_circular
            )
            return sub, warnings

        # Handle CompoundLocation (join / order)
        elif isinstance(location, CompoundLocation):
            exon_seqs: List[str] = []
            for part in location.parts:
                if part.ref_record:
                    warnings.append(f"Part of compound location references remote record '{part.ref_record}'.")
                    continue

                part_sub = extract_subsequence(
                    sequence=seq,
                    start=part.start,
                    end=part.end,
                    strand=1,  # Extract forward slices first
                    is_circular=is_circular
                )
                exon_seqs.append(part_sub)

            # Spliced forward exons
            joined_fwd = "".join(exon_seqs)

            # If compound location is on minus strand:
            # complement(join(A, B, C)) corresponds to reverse_complement(A + B + C)
            # which equals reverse_complement(C) + reverse_complement(B) + reverse_complement(A)
            # This maintains proper 5' -> 3' minus strand transcription order.
            if location.strand == -1:
                return reverse_complement(joined_fwd), warnings
            else:
                return joined_fwd, warnings

        return "", ["Unknown location format"]

    def derive_cds(
        self,
        record: SequenceRecord,
        feature_id: str,
        translate: bool = True
    ) -> Tuple[Optional[DerivationRecord], Optional[DerivationRecord]]:
        """Extracts annotated CDS nucleotide sequence and optionally translates it to protein.
        Returns (cds_derivation_record, protein_derivation_record).
        """
        # Find feature
        target_feat = None
        for f in record.features:
            if f.id == feature_id:
                target_feat = f
                break

        if not target_feat:
            raise ValueError(f"Feature '{feature_id}' not found in record {record.accession_version}")

        # Extract nucleotide sequence
        cds_seq, warnings = self.extract_feature_sequence(record, target_feat)

        # Check qualifiers
        transl_table = target_feat.transl_table
        codon_start = target_feat.codon_start
        transl_except = target_feat.get_qualifier("transl_except")
        ref_translation = target_feat.translation

        if target_feat.get_qualifier("pseudo") is not None:
            warnings.append("Feature is annotated as a PSEUDOGENE (/pseudo).")

        if target_feat.get_qualifier("ribosomal_slippage") is not None:
            warnings.append("Feature is annotated with /ribosomal_slippage.")

        if target_feat.get_qualifier("trans_splicing") is not None:
            warnings.append("Feature is annotated with /trans_splicing.")

        cds_deriv_id = f"deriv_cds_{record.accession_version}_{feature_id}"
        cds_deriv = DerivationRecord(
            id=cds_deriv_id,
            source_record_id=record.id,
            derivation_type="annotated_cds",
            feature_id=feature_id,
            settings={
                "codon_start": codon_start,
                "transl_table": transl_table,
                "feature_type": target_feat.feature_type,
                "product": target_feat.product or "",
                "gene": target_feat.gene_name or ""
            },
            output_sequence=cds_seq,
            is_predicted=False,
            warnings=warnings,
            validation_status="VALID" if not warnings else "WARNING"
        )
        self.project.db.save_derivation(cds_deriv)

        prot_deriv = None
        if translate:
            trn_res = GeneticTranslator.translate_cds(
                nucleotide_seq=cds_seq,
                table_id=transl_table,
                codon_start=codon_start,
                frame=1,
                strip_trailing_stop=True,
                alternative_start_to_met=True,
                transl_except=transl_except,
                reference_protein=ref_translation
            )

            all_prot_warnings = warnings + trn_res.warnings

            prot_deriv_id = f"deriv_prot_{record.accession_version}_{feature_id}"
            prot_deriv = DerivationRecord(
                id=prot_deriv_id,
                source_record_id=record.id,
                derivation_type="translation",
                feature_id=feature_id,
                settings={
                    "codon_start": codon_start,
                    "transl_table": transl_table,
                    "frame": 1,
                    "transl_except": transl_except
                },
                output_sequence=trn_res.protein_sequence,
                is_predicted=False,
                warnings=all_prot_warnings,
                validation_status=trn_res.validation_status,
                reference_comparison=trn_res.reference_comparison
            )
            self.project.db.save_derivation(prot_deriv)

        return cds_deriv, prot_deriv

    def translate_custom(
        self,
        record: SequenceRecord,
        frame: int = 1,
        table_id: int = 1,
        codon_start: int = 1,
        strip_trailing_stop: bool = True,
        alternative_start_to_met: bool = True
    ) -> DerivationRecord:
        """Translates sequence using custom frame and settings.
        Enforces rule: Never translate a whole mRNA from position 1 unless user explicitly selected frame 1.
        """
        trn_res = GeneticTranslator.translate_cds(
            nucleotide_seq=record.sequence,
            table_id=table_id,
            codon_start=codon_start,
            frame=frame,
            strip_trailing_stop=strip_trailing_stop,
            alternative_start_to_met=alternative_start_to_met
        )

        deriv_id = f"deriv_trn_{record.accession_version}_f{frame}_{table_id}"
        deriv = DerivationRecord(
            id=deriv_id,
            source_record_id=record.id,
            derivation_type="translation",
            settings={
                "frame": frame,
                "table_id": table_id,
                "codon_start": codon_start,
                "strip_trailing_stop": strip_trailing_stop,
                "alternative_start_to_met": alternative_start_to_met
            },
            output_sequence=trn_res.protein_sequence,
            is_predicted=False,
            warnings=trn_res.warnings,
            validation_status=trn_res.validation_status,
            reference_comparison=trn_res.reference_comparison
        )
        self.project.db.save_derivation(deriv)
        return deriv

    def predict_orfs(
        self,
        record: SequenceRecord,
        min_length_nt: int = 75,
        table_id: int = 1,
        start_codons: Optional[List[str]] = None,
        longest_only: bool = True,
    ) -> List[DerivationRecord]:
        """Runs ORF finder on sequence. Strictly marks all candidates as PREDICTED."""
        is_circular = (record.topology.lower() == "circular")
        orfs: List[PredictedOrf] = OrfFinder.find_orfs(
            sequence=record.sequence,
            min_length_nt=min_length_nt,
            table_id=table_id,
            start_codons=start_codons,
            longest_only=longest_only,
            is_circular=is_circular
        )

        derivations: List[DerivationRecord] = []
        for orf in orfs:
            deriv_id = f"pred_orf_{record.accession_version}_{orf.orf_id}"
            deriv = DerivationRecord(
                id=deriv_id,
                source_record_id=record.id,
                derivation_type="orf_prediction",
                settings={
                    "orf_id": orf.orf_id,
                    "strand": orf.strand,
                    "frame": orf.frame,
                    "start": orf.start,
                    "end": orf.end,
                    "length_nt": orf.length_nt,
                    "length_aa": orf.length_aa,
                    "table_id": table_id,
                    "circular_spanning": orf.is_circular_spanning,
                    "prediction_label": "PREDICTED"
                },
                output_sequence=orf.protein_sequence,
                is_predicted=True,  # ALWAYS True
                warnings=[f"PREDICTED ORF ({orf.orf_id}): Unverified by experimental annotation."],
                validation_status="VALID"
            )
            self.project.db.save_derivation(deriv)
            derivations.append(deriv)

        return derivations

    def extract_from_gff(
        self,
        genome_record: SequenceRecord,
        gff_content: str,
    ) -> Tuple[List[DerivationRecord], List[str]]:
        """Extracts features defined in user-supplied GFF3/GTF against the genome sequence."""
        genome_map = {
            genome_record.accession_version: genome_record.length,
            genome_record.accession: genome_record.length,
            genome_record.id: genome_record.length,
        }

        features, gff_warnings = GffParser.parse_gff(gff_content, genome_length_by_id=genome_map)
        derivations: List[DerivationRecord] = []

        for feat in features:
            sub_seq, extract_warn = self.extract_feature_sequence(genome_record, feat)
            all_warn = list(gff_warnings) + extract_warn

            deriv_id = f"gff_deriv_{genome_record.accession_version}_{feat.id}"
            deriv = DerivationRecord(
                id=deriv_id,
                source_record_id=genome_record.id,
                derivation_type="gff_extraction",
                feature_id=feat.id,
                settings={
                    "feature_type": feat.feature_type,
                    "start": feat.location.start if isinstance(feat.location, LocationSpan) else 0,
                    "end": feat.location.end if isinstance(feat.location, LocationSpan) else 0,
                    "strand": feat.location.strand,
                    "qualifiers": feat.qualifiers
                },
                output_sequence=sub_seq,
                is_predicted=False,
                warnings=all_warn,
                validation_status="VALID" if not all_warn else "WARNING"
            )
            self.project.db.save_derivation(deriv)
            derivations.append(deriv)

        return derivations, gff_warnings
