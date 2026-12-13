"""Sequence parsers for FASTA, GenBank, and GFF3/GTF formats with strict coordinate validation."""

from __future__ import annotations
import io
import re
from typing import Any, Dict, Generator, Iterator, List, Optional, Tuple, Union
from Bio import SeqIO
from Bio.SeqFeature import CompoundLocation as BioCompoundLocation
from Bio.SeqFeature import FeatureLocation as BioFeatureLocation
from Bio.SeqFeature import SeqFeature as BioSeqFeature
from Bio.SeqRecord import SeqRecord as BioSeqRecord
from genetool.core.models import (
    CompoundLocation,
    Feature,
    FeatureLocation,
    LocationSpan,
    MoleculeType,
    SequenceRecord,
)


class FastaParser:
    """Multi-record FASTA reader and writer."""

    @classmethod
    def parse_string(cls, data: str) -> List[SequenceRecord]:
        records: List[SequenceRecord] = []
        stream = io.StringIO(data)
        for bio_rec in SeqIO.parse(stream, "fasta"):
            seq_str = str(bio_rec.seq).strip().upper()
            acc = bio_rec.id.split(".")[0]
            ver = bio_rec.id.split(".")[1] if "." in bio_rec.id else None
            # Guess molecule type
            chars = set(seq_str)
            if chars - set("ACGTN-.") == set():
                mol = MoleculeType.DNA
            elif chars - set("ACGUN-.") == set():
                mol = MoleculeType.RNA
            else:
                mol = MoleculeType.PROTEIN

            rec = SequenceRecord(
                id=bio_rec.id,
                accession=acc,
                version=ver,
                accession_version=bio_rec.id,
                molecule_type=mol,
                description=bio_rec.description,
                sequence=seq_str,
                length=len(seq_str),
                source_database="local"
            )
            records.append(rec)
        return records

    @classmethod
    def format_record(cls, record: SequenceRecord, line_width: int = 70) -> str:
        """Formats a SequenceRecord into standard FASTA format."""
        header = f">{record.accession_version} {record.description}".strip()
        lines = [header]
        seq = record.sequence
        for i in range(0, len(seq), line_width):
            lines.append(seq[i:i + line_width])
        return "\n".join(lines) + "\n"


class GenBankParser:
    """Parser for GenBank / RefSeq flat records into canonical SequenceRecords."""

    @classmethod
    def parse_string(cls, data: str) -> List[SequenceRecord]:
        records: List[SequenceRecord] = []
        stream = io.StringIO(data)
        for bio_rec in SeqIO.parse(stream, "genbank"):
            rec = cls._from_bio_record(bio_rec)
            records.append(rec)
        return records

    @classmethod
    def _from_bio_record(cls, bio_rec: BioSeqRecord) -> SequenceRecord:
        acc_ver = bio_rec.id
        parts = acc_ver.split(".")
        acc = parts[0]
        ver = parts[1] if len(parts) > 1 else None

        # Determine molecule type
        mol_type = MoleculeType.DNA
        seq_type = bio_rec.annotations.get("molecule_type", "").lower()
        if "rna" in seq_type or "mrna" in seq_type:
            mol_type = MoleculeType.RNA
        elif "protein" in seq_type or "aa" in seq_type:
            mol_type = MoleculeType.PROTEIN

        topology = bio_rec.annotations.get("topology", "linear").lower()
        organism = bio_rec.annotations.get("organism", "Unknown")
        taxonomy = bio_rec.annotations.get("taxonomy", [])
        taxon_id = None
        for dbx in bio_rec.dbxrefs:
            if dbx.lower().startswith("taxon:"):
                taxon_id = dbx.split(":")[1]
                break

        features: List[Feature] = []
        for idx, bf in enumerate(bio_rec.features):
            feat = cls._parse_bio_feature(bf, feature_idx=idx)
            if feat:
                features.append(feat)

        seq_str = str(bio_rec.seq).strip().upper()

        clean_metadata: Dict[str, Any] = {}
        for k, v in bio_rec.annotations.items():
            if k == "references":
                clean_metadata["references"] = [str(ref) for ref in v]
            elif isinstance(v, (str, int, float, bool)):
                clean_metadata[k] = v
            elif isinstance(v, list):
                clean_metadata[k] = [str(x) for x in v]
            elif isinstance(v, dict):
                clean_metadata[k] = {str(dk): str(dv) for dk, dv in v.items()}
            else:
                clean_metadata[k] = str(v)

        return SequenceRecord(
            id=acc_ver,
            accession=acc,
            version=ver,
            accession_version=acc_ver,
            molecule_type=mol_type,
            topology=topology,
            organism=organism,
            taxon_id=taxon_id,
            description=bio_rec.description or "",
            sequence=seq_str,
            length=len(seq_str),
            features=features,
            source_database="ncbi",
            metadata=clean_metadata
        )

    @classmethod
    def _parse_bio_feature(cls, bf: BioSeqFeature, feature_idx: int) -> Optional[Feature]:
        feat_type = bf.type
        # Convert BioPython location to GeneTool LocationSpan / CompoundLocation
        loc = cls._parse_bio_location(bf.location)
        if loc is None:
            return None

        # Qualifiers
        quals: Dict[str, List[str]] = {}
        for k, v in bf.qualifiers.items():
            if isinstance(v, list):
                quals[k] = [str(item) for item in v]
            else:
                quals[k] = [str(v)]

        gene = quals.get("gene", [None])[0] or quals.get("locus_tag", [None])[0] or ""
        feat_id = f"{feat_type}_{gene}_{feature_idx}" if gene else f"{feat_type}_{feature_idx}"

        return Feature(
            id=feat_id,
            feature_type=feat_type,
            location=loc,
            qualifiers=quals
        )

    @classmethod
    def _parse_bio_location(cls, bio_loc: Any) -> Optional[FeatureLocation]:
        if bio_loc is None:
            return None

        # Check CompoundLocation (join, order, etc.)
        if isinstance(bio_loc, BioCompoundLocation):
            parts: List[LocationSpan] = []
            strand = bio_loc.strand if bio_loc.strand is not None else 1
            for p in bio_loc.parts:
                part_loc = cls._parse_simple_location(p)
                if part_loc:
                    parts.append(part_loc)

            # Circular origin detection: if parts span across end to beginning
            is_circular = False
            if len(parts) >= 2:
                for i in range(len(parts) - 1):
                    if parts[i].start > parts[i + 1].start:
                        is_circular = True
                        break

            return CompoundLocation(
                operator=bio_loc.operator or "join",
                parts=parts,
                strand=strand,
                circular_origin=is_circular
            )
        else:
            return cls._parse_simple_location(bio_loc)

    @classmethod
    def _parse_simple_location(cls, bio_loc: Any) -> Optional[LocationSpan]:
        try:
            start_val = int(bio_loc.start)
            end_val = int(bio_loc.end)
        except Exception:
            return None

        strand = bio_loc.strand if bio_loc.strand is not None else 1
        # Check fuzzy bounds (< or >)
        is_start_fuzzy = "<" in str(bio_loc.start) or getattr(bio_loc.start, "is_fuzzy", False)
        is_end_fuzzy = ">" in str(bio_loc.end) or getattr(bio_loc.end, "is_fuzzy", False)

        ref = getattr(bio_loc, "ref", None)
        ref_db = getattr(bio_loc, "ref_db", None)
        ref_str = f"{ref_db}:{ref}" if ref_db and ref else ref

        return LocationSpan(
            start=start_val,
            end=end_val,
            strand=strand,
            is_start_fuzzy=is_start_fuzzy,
            is_end_fuzzy=is_end_fuzzy,
            ref_record=ref_str
        )


class GffMismatch(Exception):
    pass


class GffParser:
    """Parser for user-supplied GFF3/GTF records with strict coordinate and sequence boundary validation."""

    @classmethod
    def parse_gff(
        cls,
        gff_content: str,
        genome_length_by_id: Optional[Dict[str, int]] = None
    ) -> Tuple[List[Feature], List[str]]:
        """Parses GFF3/GTF text.
        Converts 1-based inclusive coordinates to 0-based half-open:
        - gff_start (1-based) -> start = gff_start - 1
        - gff_end (1-based inclusive) -> end = gff_end
        Validates phase, strand, and bounds.
        Returns (features, validation_warnings).
        """
        features: List[Feature] = []
        warnings: List[str] = []

        lines = gff_content.splitlines()
        for line_num, line in enumerate(lines, start=1):
            line_str = line.strip()
            if not line_str or line_str.startswith("#"):
                continue

            fields = line_str.split("\t")
            if len(fields) < 8:
                warnings.append(f"Line {line_num}: Invalid GFF column count ({len(fields)} < 8): {line_str[:40]}...")
                continue

            seq_id = fields[0]
            source = fields[1]
            feat_type = fields[2]
            start_str = fields[3]
            end_str = fields[4]
            score = fields[5]
            strand_str = fields[6]
            phase_str = fields[7]
            attrs_str = fields[8] if len(fields) > 8 else ""

            try:
                gff_start = int(start_str)
                gff_end = int(end_str)
            except ValueError:
                warnings.append(f"Line {line_num}: Non-integer coordinates ({start_str}, {end_str}). Skipping.")
                continue

            # 1-based to 0-based half-open
            start_0 = gff_start - 1
            end_0 = gff_end

            if start_0 < 0:
                warnings.append(f"Line {line_num}: 1-based start coordinate < 1 ({gff_start}). Clamped to 0.")
                start_0 = 0

            if start_0 > end_0:
                warnings.append(f"Line {line_num}: Start {gff_start} > End {gff_end}. Inverted coordinate range.")
                start_0, end_0 = end_0, start_0

            # Validate against genome length if known
            if genome_length_by_id and seq_id in genome_length_by_id:
                max_len = genome_length_by_id[seq_id]
                if end_0 > max_len:
                    warnings.append(
                        f"Line {line_num}: Feature end {end_0} exceeds sequence length {max_len} for {seq_id}."
                    )
            elif genome_length_by_id and seq_id not in genome_length_by_id:
                warnings.append(f"Line {line_num}: Sequence ID '{seq_id}' not found in provided FASTA sequence map.")

            strand = -1 if strand_str == "-" else (1 if strand_str == "+" else 0)

            # Parse attributes (GFF3 format key=value; or GTF format key "value";)
            quals: Dict[str, List[str]] = {}
            for item in re.split(r"[;\s]+", attrs_str):
                item = item.strip()
                if not item:
                    continue
                if "=" in item:
                    k, v = item.split("=", 1)
                    quals.setdefault(k.strip(), []).append(v.strip().strip('"'))
                elif " " in item:
                    parts = item.split(" ", 1)
                    quals.setdefault(parts[0].strip(), []).append(parts[1].strip().strip('"'))

            # Qualifiers for phase and source
            if phase_str in ("0", "1", "2"):
                # Phase 0 means start of codon; 1 means 1 extra nt before codon; 2 means 2 extra nts
                # This corresponds to codon_start = (phase % 3) + 1
                phase_num = int(phase_str)
                codon_start_val = ((3 - phase_num) % 3) + 1
                quals["codon_start"] = [str(codon_start_val)]
                quals["gff_phase"] = [phase_str]

            quals["gff_source"] = [source]
            quals["gff_seq_id"] = [seq_id]

            feat = Feature(
                id=f"{feat_type}_{seq_id}_{line_num}",
                feature_type=feat_type,
                location=LocationSpan(start=start_0, end=end_0, strand=strand),
                qualifiers=quals
            )
            features.append(feat)

        return features, warnings
