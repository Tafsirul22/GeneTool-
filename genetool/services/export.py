"""Export service for FASTA, GenBank, and CSV formats."""

from __future__ import annotations
import csv
import io
from pathlib import Path
from typing import List, Optional, Union
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation as BioLocation, SeqFeature as BioFeature
from Bio.SeqRecord import SeqRecord as BioSeqRecord
from genetool.core.models import DerivationRecord, JobItem, LocationSpan, SequenceRecord
from genetool.core.parsers import FastaParser


class ExportService:
    """Exports records and derivations to FASTA, GenBank, and CSV formats."""

    def __init__(self, project=None):
        self.project = project

    @classmethod
    def export_job_summary_csv(
        cls,
        items: List[JobItem],
        output_path: Path
    ) -> Path:
        """Exports batch retrieval job table to CSV."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "Line",
                "InputAccession",
                "CleanedAccession",
                "ResolvedAccessionVersion",
                "Status",
                "Database",
                "MoleculeType",
                "Length",
                "Organism",
                "Description",
                "Source",
                "ErrorCode",
                "ErrorDetails",
                "SuggestedAction"
            ])
            for it in items:
                writer.writerow([
                    it.line_number,
                    it.input_text,
                    it.cleaned_accession,
                    it.resolved_accession_version or "",
                    it.status.value if hasattr(it.status, "value") else str(it.status),
                    it.database or "",
                    it.molecule_type.value if it.molecule_type else "",
                    it.length or "",
                    it.organism or "",
                    it.description or "",
                    it.source or "",
                    it.error_code.value if it.error_code else "",
                    it.error_details or "",
                    it.suggested_action or ""
                ])

        return output_path

    @classmethod
    def export_job_summary_tsv(
        cls,
        items: List[JobItem],
        output_path: Path
    ) -> Path:
        """Exports batch retrieval job table to TSV (Tab-Separated Values)."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, delimiter="\t")
            writer.writerow([
                "Line",
                "InputAccession",
                "CleanedAccession",
                "ResolvedAccessionVersion",
                "Status",
                "Database",
                "MoleculeType",
                "Length",
                "Organism",
                "Description",
                "Source",
                "ErrorCode",
                "ErrorDetails",
                "SuggestedAction"
            ])
            for it in items:
                writer.writerow([
                    it.line_number,
                    it.input_text,
                    it.cleaned_accession,
                    it.resolved_accession_version or "",
                    it.status.value if hasattr(it.status, "value") else str(it.status),
                    it.database or "",
                    it.molecule_type.value if it.molecule_type else "",
                    it.length or "",
                    it.organism or "",
                    it.description or "",
                    it.source or "",
                    it.error_code.value if it.error_code else "",
                    it.error_details or "",
                    it.suggested_action or ""
                ])

        return output_path

    @classmethod
    def export_fasta(
        cls,
        items: List[Union[SequenceRecord, DerivationRecord]],
        output_path: Path,
        line_width: int = 70
    ) -> Path:
        """Exports sequence records or derivations to a multi-FASTA file."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        lines: List[str] = []
        for item in items:
            if isinstance(item, SequenceRecord):
                pred_tag = " [PREDICTED]" if item.is_predicted else ""
                header = f">{item.accession_version} {item.description}{pred_tag}".strip()
                seq = item.sequence
            elif isinstance(item, DerivationRecord):
                pred_tag = " [PREDICTED]" if item.is_predicted else ""
                header = f">{item.id} {item.derivation_type}{pred_tag}".strip()
                seq = item.output_sequence
            else:
                continue

            lines.append(header)
            for i in range(0, len(seq), line_width):
                lines.append(seq[i:i + line_width])

        output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return output_path

    @classmethod
    def export_csv(
        cls,
        records: List[SequenceRecord],
        derivations: Optional[List[DerivationRecord]],
        output_path: Path
    ) -> Path:
        """Exports record and derivation summaries to CSV."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "Type",
                "Identifier",
                "Accession",
                "Version",
                "MoleculeType",
                "Length",
                "Organism",
                "Description",
                "Database",
                "Predicted",
                "ChecksumSHA256",
                "RetrievedAt",
                "DerivationType",
                "ValidationStatus",
                "Warnings"
            ])

            for r in records:
                writer.writerow([
                    "Record",
                    r.id,
                    r.accession,
                    r.version or "",
                    r.molecule_type.value,
                    r.length,
                    r.organism,
                    r.description,
                    r.source_database,
                    "Yes" if r.is_predicted else "No",
                    r.checksum_sha256,
                    r.retrieved_at.isoformat() if r.retrieved_at else "",
                    "",
                    "VALID",
                    ""
                ])

            if derivations:
                for d in derivations:
                    writer.writerow([
                        "Derivation",
                        d.id,
                        d.source_record_id,
                        "",
                        "PROTEIN" if d.derivation_type in ("translation", "orf_prediction") else "DNA",
                        len(d.output_sequence),
                        "",
                        f"Derived from {d.source_record_id}",
                        "local",
                        "Yes" if d.is_predicted else "No",
                        "",
                        d.created_at.isoformat(),
                        d.derivation_type,
                        d.validation_status,
                        "; ".join(d.warnings)
                    ])

        return output_path

    @classmethod
    def export_genbank(
        cls,
        record: SequenceRecord,
        output_path: Path
    ) -> Path:
        """Exports a single SequenceRecord into a valid GenBank flat file."""
        return cls.export_genbank_multi([record], output_path)

    @classmethod
    def export_genbank_multi(
        cls,
        records: List[SequenceRecord],
        output_path: Path
    ) -> Path:
        """Exports one or more SequenceRecords into a multi-record GenBank flat file."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        bio_recs = []
        for record in records:
            bio_seq = Seq(record.sequence)
            acc_name = (record.accession or record.id or "UNK")[:16].replace(" ", "_")
            acc_ver = record.accession_version or record.accession or record.id or "UNK"
            bio_rec = BioSeqRecord(
                seq=bio_seq,
                id=acc_ver,
                name=acc_name,
                description=record.description or ""
            )

            # Molecule type annotation
            mol_str = record.molecule_type.value if hasattr(record.molecule_type, 'value') else str(record.molecule_type)
            if mol_str.upper() in ("PROTEIN", "AA"):
                bio_rec.annotations["molecule_type"] = "protein"
            elif "RNA" in mol_str.upper():
                bio_rec.annotations["molecule_type"] = "mRNA"
            else:
                bio_rec.annotations["molecule_type"] = "DNA"

            bio_rec.annotations["topology"] = record.topology or "linear"
            bio_rec.annotations["organism"] = record.organism or "Unknown organism"
            bio_rec.annotations["data_file_division"] = "CON"

            for feat in record.features:
                loc = feat.location
                if isinstance(loc, LocationSpan):
                    bio_loc = BioLocation(loc.start, loc.end, strand=loc.strand)
                else:
                    bio_loc = BioLocation(0, record.length, strand=1)

                bf = BioFeature(
                    location=bio_loc,
                    type=feat.feature_type,
                    qualifiers=feat.qualifiers or {}
                )
                bio_rec.features.append(bf)

            bio_recs.append(bio_rec)

        with open(output_path, "w", encoding="utf-8") as out_f:
            SeqIO.write(bio_recs, out_f, "genbank")

        return output_path

    @classmethod
    def export_plain_text(
        cls,
        records: List[SequenceRecord],
        output_path: Path,
        line_width: int = 70
    ) -> Path:
        """Exports sequence records into a human-readable plain text report."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        lines: List[str] = []
        for i, rec in enumerate(records):
            mol = rec.molecule_type.value if hasattr(rec.molecule_type, 'value') else str(rec.molecule_type)
            unit = "aa" if mol.upper() == "PROTEIN" else "bp"
            lines.append("=" * 80)
            lines.append(f"RECORD {i + 1} OF {len(records)}")
            lines.append(f"Accession:   {rec.accession_version or rec.accession}")
            lines.append(f"Organism:    {rec.organism or 'Unknown'}")
            lines.append(f"Molecule:    {mol}")
            lines.append(f"Length:      {rec.length:,} {unit}")
            lines.append(f"Description: {rec.description or 'No description'}")
            lines.append(f"Database:    {rec.source_database or 'local'}")
            lines.append(f"Checksum:    {rec.checksum_sha256 or 'N/A'}")
            if rec.retrieved_at:
                lines.append(f"Retrieved:   {rec.retrieved_at.strftime('%Y-%m-%d %H:%M:%S UTC')}")
            lines.append("-" * 80)
            lines.append("SEQUENCE:")

            seq = rec.sequence
            for pos in range(0, len(seq), line_width):
                chunk = seq[pos:pos + line_width]
                lines.append(f"{pos + 1:>8}  {chunk}")

            lines.append("")

        output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return output_path

    @classmethod
    def export_sequences_csv(
        cls,
        records: List[SequenceRecord],
        output_path: Path,
        delimiter: str = ","
    ) -> Path:
        """Exports raw sequences with full accession metadata to CSV or TSV."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, delimiter=delimiter)
            writer.writerow([
                "Accession",
                "Version",
                "Organism",
                "MoleculeType",
                "Length",
                "Description",
                "Database",
                "ChecksumSHA256",
                "RetrievedAt",
                "Sequence"
            ])
            for r in records:
                mol = r.molecule_type.value if hasattr(r.molecule_type, 'value') else str(r.molecule_type)
                writer.writerow([
                    r.accession,
                    r.version or "",
                    r.organism or "",
                    mol,
                    r.length,
                    r.description or "",
                    r.source_database or "",
                    r.checksum_sha256 or "",
                    r.retrieved_at.isoformat() if r.retrieved_at else "",
                    r.sequence
                ])

        return output_path

    @classmethod
    def export_sequences_tsv(
        cls,
        records: List[SequenceRecord],
        output_path: Path
    ) -> Path:
        """Exports raw sequences with full accession metadata to TSV."""
        return cls.export_sequences_csv(records, output_path, delimiter="\t")

    @classmethod
    def partition_records_by_molecule_type(
        cls,
        records: List[SequenceRecord]
    ) -> tuple[List[SequenceRecord], List[SequenceRecord]]:
        """Partitions records into (nucleotide_records, protein_records)."""
        nucl: List[SequenceRecord] = []
        prot: List[SequenceRecord] = []
        for r in records:
            mol = r.molecule_type.value if hasattr(r.molecule_type, 'value') else str(r.molecule_type)
            if mol.upper() in ("PROTEIN", "AA"):
                prot.append(r)
            else:
                nucl.append(r)
        return nucl, prot
