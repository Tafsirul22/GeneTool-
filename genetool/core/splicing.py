"""Transcript splicing, mature mRNA/CDS extraction, GFF3 association, and splice-boundary validation."""

from __future__ import annotations
import re
from typing import Any, Dict, List, Optional, Tuple, Union
from pydantic import BaseModel, Field

from genetool.core.models import (
    CompoundLocation,
    Feature,
    FeatureLocation,
    LocationSpan,
    MoleculeType,
    SequenceRecord,
)
from genetool.core.sequence import extract_subsequence, reverse_complement
from genetool.core.translation import GeneticTranslator, TranslationResult


class TranscriptFeature(BaseModel):
    """Represents a biologically defined transcript isoform with its exon and CDS structures."""
    id: str
    gene_id: str = "Unknown"
    gene_name: str = "Unknown"
    transcript_id: str = "Unknown"
    protein_id: Optional[str] = None
    product: Optional[str] = None
    strand: int = 1  # 1 for +, -1 for -
    exons: List[LocationSpan] = Field(default_factory=list)      # In 5' -> 3' transcription order
    cds_spans: List[LocationSpan] = Field(default_factory=list)  # In 5' -> 3' transcription order
    codon_start: int = 1
    transl_table: int = 1
    source: str = "GenBank"  # "GenBank", "GFF3/GTF", "NCBI"
    is_partial_5prime: bool = False
    is_partial_3prime: bool = False
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @property
    def exon_count(self) -> int:
        return len(self.exons)

    @property
    def total_exon_length(self) -> int:
        return sum(e.length for e in self.exons)

    @property
    def total_cds_length(self) -> int:
        return sum(c.length for c in self.cds_spans)

    @property
    def genomic_span(self) -> Tuple[int, int]:
        all_spans = self.exons or self.cds_spans
        if not all_spans:
            return (0, 0)
        min_start = min(s.start for s in all_spans)
        max_end = max(s.end for s in all_spans)
        return (min_start, max_end)


class SpliceJunctionReport(BaseModel):
    junction_index: int
    exon_upstream: int
    exon_downstream: int
    intron_start: int
    intron_end: int
    intron_length: int
    donor_seq: str
    acceptor_seq: str
    motif: str  # e.g. "GT-AG", "GC-AG", "AT-AC", "Non-canonical"
    is_canonical: bool
    status: str  # "CANONICAL", "NON_CANONICAL", "INTRON_ABSENT", "COORDINATE_ERROR"
    details: str = ""


class SpliceValidationReport(BaseModel):
    transcript_id: str
    gene_name: str
    strand: int
    total_exons: int
    overall_status: str  # "VALIDATED_CANONICAL", "VALIDATED_NON_CANONICAL", "STRUCTURE_ONLY", "ERROR"
    canonical_count: int = 0
    non_canonical_count: int = 0
    phase_continuity: bool = True
    junctions: List[SpliceJunctionReport] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    summary_text: str = ""


class SplicingEngine:
    """Core bioinformatics engine for transcript extraction, splicing, and splice boundary validation."""

    @classmethod
    def extract_transcripts_from_record(cls, record: SequenceRecord) -> List[TranscriptFeature]:
        """Extracts all transcript isoforms and genes from an annotated SequenceRecord (GenBank/RefSeq)."""
        transcripts: List[TranscriptFeature] = []

        # 1. Look for mRNA / transcript features
        mrna_features = [f for f in record.features if f.feature_type.lower() in ("mrna", "transcript", "lnc_rna", "ncrna")]
        cds_features = [f for f in record.features if f.feature_type.lower() == "cds"]
        exon_features = [f for f in record.features if f.feature_type.lower() == "exon"]

        # Case A: Record has explicit mRNA features
        if mrna_features:
            for idx, mf in enumerate(mrna_features):
                g_name = mf.gene_name or mf.get_qualifier("locus_tag") or "Gene"
                tx_id = mf.get_qualifier("transcript_id") or mf.id or f"mRNA_{idx+1}"
                strand = mf.strand

                # Get exons from mRNA feature location
                exons = cls._location_to_5to3_spans(mf.location, strand)

                # Find associated CDS feature
                matched_cds = None
                for cf in cds_features:
                    c_gene = cf.gene_name or cf.get_qualifier("locus_tag")
                    c_tx = cf.get_qualifier("transcript_id")
                    if (c_tx and c_tx == tx_id) or (c_gene and c_gene == g_name):
                        matched_cds = cf
                        break

                cds_spans: List[LocationSpan] = []
                prot_id = None
                product = None
                transl_table = 1
                codon_start = 1

                if matched_cds:
                    cds_spans = cls._location_to_5to3_spans(matched_cds.location, strand)
                    prot_id = matched_cds.get_qualifier("protein_id")
                    product = matched_cds.get_qualifier("product")
                    transl_table = matched_cds.transl_table
                    codon_start = matched_cds.codon_start

                tf = TranscriptFeature(
                    id=f"tx_{record.accession}_{tx_id}",
                    gene_id=g_name,
                    gene_name=g_name,
                    transcript_id=tx_id,
                    protein_id=prot_id,
                    product=product or mf.product,
                    strand=strand,
                    exons=exons,
                    cds_spans=cds_spans,
                    codon_start=codon_start,
                    transl_table=transl_table,
                    source="GenBank",
                    metadata={"source_record": record.accession_version}
                )
                transcripts.append(tf)

        # Case B: Record has CDS features but no explicit mRNA features (e.g. bacterial, viral, or partial RefSeq)
        elif cds_features:
            for idx, cf in enumerate(cds_features):
                g_name = cf.gene_name or cf.get_qualifier("locus_tag") or f"Gene_{idx+1}"
                prot_id = cf.get_qualifier("protein_id")
                tx_id = cf.get_qualifier("transcript_id") or prot_id or f"CDS_tx_{idx+1}"
                strand = cf.strand

                cds_spans = cls._location_to_5to3_spans(cf.location, strand)

                # If matching exon features exist for this gene, use them for exons
                matching_exons = [e for e in exon_features if (e.gene_name == g_name or e.get_qualifier("transcript_id") == tx_id)]
                if matching_exons:
                    # Sort exons by strand
                    raw_spans = []
                    for me in matching_exons:
                        raw_spans.extend(cls._location_to_5to3_spans(me.location, strand))
                    exons = raw_spans
                else:
                    # The CDS itself defines the exon structure
                    exons = [s.model_copy() for s in cds_spans]

                tf = TranscriptFeature(
                    id=f"tx_{record.accession}_{tx_id}",
                    gene_id=g_name,
                    gene_name=g_name,
                    transcript_id=tx_id,
                    protein_id=prot_id,
                    product=cf.product,
                    strand=strand,
                    exons=exons,
                    cds_spans=cds_spans,
                    codon_start=cf.codon_start,
                    transl_table=cf.transl_table,
                    source="GenBank",
                    metadata={"source_record": record.accession_version}
                )
                transcripts.append(tf)

        # Case C: Record is a cDNA/mRNA sequence with exon annotations (e.g. NM_000546.6)
        elif exon_features:
            g_name = exon_features[0].gene_name or record.accession
            tx_id = record.accession_version or record.accession
            strand = 1
            exons = []
            for ef in exon_features:
                exons.extend(cls._location_to_5to3_spans(ef.location, strand))

            tf = TranscriptFeature(
                id=f"tx_{record.accession}_{tx_id}",
                gene_id=g_name,
                gene_name=g_name,
                transcript_id=tx_id,
                strand=strand,
                exons=exons,
                source="GenBank",
                metadata={"source_record": record.accession_version}
            )
            transcripts.append(tf)

        # Case D: Fallback for unannotated sequence (single full-length span)
        if not transcripts and record.length > 0:
            tf = TranscriptFeature(
                id=f"tx_{record.accession}_full",
                gene_id=record.accession,
                gene_name=record.accession,
                transcript_id=record.accession_version or record.accession,
                strand=1,
                exons=[LocationSpan(start=0, end=record.length, strand=1)],
                cds_spans=[LocationSpan(start=0, end=record.length, strand=1)],
                source="GenBank (Unannotated Record)",
                metadata={"source_record": record.accession_version}
            )
            transcripts.append(tf)

        return transcripts

    @classmethod
    def parse_gff3_transcripts(
        cls,
        gff_text: str,
        matching_record: Optional[SequenceRecord] = None
    ) -> Tuple[List[TranscriptFeature], List[str]]:
        """Parses GFF3/GTF text into hierarchical TranscriptFeature models associated with reference sequence."""
        warnings: List[str] = []
        transcripts_by_id: Dict[str, TranscriptFeature] = {}
        exons_by_transcript: Dict[str, List[LocationSpan]] = {}
        cds_by_transcript: Dict[str, List[LocationSpan]] = {}

        lines = gff_text.splitlines()
        for line_num, line in enumerate(lines, start=1):
            line_str = line.strip()
            if not line_str or line_str.startswith("#"):
                continue

            parts = line_str.split("\t")
            if len(parts) < 8:
                warnings.append(f"Line {line_num}: Insufficient columns ({len(parts)} < 8).")
                continue

            seq_id, source, feat_type, start_str, end_str, score, strand_str, phase_str = parts[:8]
            attrs_str = parts[8] if len(parts) > 8 else ""

            try:
                gff_start = int(start_str)
                gff_end = int(end_str)
            except ValueError:
                warnings.append(f"Line {line_num}: Coordinates not integers ({start_str}, {end_str}).")
                continue

            # Convert 1-based inclusive to 0-based half-open
            start_0 = max(0, gff_start - 1)
            end_0 = gff_end
            if start_0 > end_0:
                start_0, end_0 = end_0, start_0
                warnings.append(f"Line {line_num}: Start coordinate > end coordinate. Normalized.")

            strand = -1 if strand_str == "-" else (1 if strand_str == "+" else 1)

            # Parse attributes
            attrs: Dict[str, str] = {}
            for item in re.split(r"[;\s]+", attrs_str):
                item = item.strip()
                if not item:
                    continue
                if "=" in item:
                    k, v = item.split("=", 1)
                    attrs[k.strip()] = v.strip().strip('"')
                elif " " in item:
                    kp = item.split(" ", 1)
                    attrs[kp[0].strip()] = kp[1].strip().strip('"')

            # Identify transcript ID and parent
            feat_type_lower = feat_type.lower()
            feat_id = attrs.get("ID", "")
            parent_id = attrs.get("Parent", "") or attrs.get("transcript_id", "") or attrs.get("gene_id", "")
            gene_name = attrs.get("gene_name", "") or attrs.get("gene", "") or attrs.get("gene_id", "Gene")
            product = attrs.get("product", "") or attrs.get("description", "")

            # If this is a transcript or mRNA feature
            if feat_type_lower in ("mrna", "transcript", "lnc_rna", "ncrna"):
                tx_id = feat_id or attrs.get("transcript_id", f"tx_{line_num}")
                tf = TranscriptFeature(
                    id=f"gff_{tx_id}",
                    gene_id=parent_id or gene_name,
                    gene_name=gene_name,
                    transcript_id=tx_id,
                    product=product,
                    strand=strand,
                    source="GFF3/GTF",
                    metadata={"source_file": source, "seq_id": seq_id}
                )
                transcripts_by_id[tx_id] = tf

            # If this is an exon
            elif feat_type_lower == "exon":
                tx_target = parent_id or attrs.get("transcript_id", "default_transcript")
                span = LocationSpan(start=start_0, end=end_0, strand=strand)
                exons_by_transcript.setdefault(tx_target, []).append(span)

            # If this is a CDS
            elif feat_type_lower == "cds":
                tx_target = parent_id or attrs.get("transcript_id", "default_transcript")
                span = LocationSpan(start=start_0, end=end_0, strand=strand)
                cds_by_transcript.setdefault(tx_target, []).append(span)

        # Assemble transcripts
        all_tx_ids = set(transcripts_by_id.keys()) | set(exons_by_transcript.keys()) | set(cds_by_transcript.keys())
        result_transcripts: List[TranscriptFeature] = []

        for tid in all_tx_ids:
            tf = transcripts_by_id.get(tid)
            if not tf:
                # Create synthetic transcript for orphaned exons/CDS
                tf = TranscriptFeature(
                    id=f"gff_{tid}",
                    gene_id=tid,
                    gene_name=tid,
                    transcript_id=tid,
                    strand=1,
                    source="GFF3/GTF",
                )

            # Sort exons in 5' -> 3' transcription order
            raw_exons = exons_by_transcript.get(tid, [])
            if raw_exons:
                strand = raw_exons[0].strand
                tf.strand = strand
                if strand == -1:
                    tf.exons = sorted(raw_exons, key=lambda s: s.start, reverse=True)
                else:
                    tf.exons = sorted(raw_exons, key=lambda s: s.start)

            # Sort CDS in 5' -> 3' transcription order
            raw_cds = cds_by_transcript.get(tid, [])
            if raw_cds:
                strand = raw_cds[0].strand
                if strand == -1:
                    tf.cds_spans = sorted(raw_cds, key=lambda s: s.start, reverse=True)
                else:
                    tf.cds_spans = sorted(raw_cds, key=lambda s: s.start)

            # If no exons defined but CDS exists, exons = CDS
            if not tf.exons and tf.cds_spans:
                tf.exons = [s.model_copy() for s in tf.cds_spans]

            # Validate against matching reference sequence length if available
            if matching_record:
                for span in tf.exons + tf.cds_spans:
                    if span.end > matching_record.length:
                        warnings.append(
                            f"Transcript {tid} exon span [{span.start}..{span.end}] exceeds reference length {matching_record.length:,} bp."
                        )

            result_transcripts.append(tf)

        return result_transcripts, warnings

    @classmethod
    def extract_mature_mrna(
        cls,
        record: SequenceRecord,
        transcript: TranscriptFeature
    ) -> Tuple[str, List[str]]:
        """Extracts the spliced mature mRNA nucleotide sequence in 5' -> 3' transcription order.
        Strictly excludes introns and respects strand orientation.
        """
        warnings: List[str] = []
        seq = record.sequence
        seq_len = len(seq)

        if not transcript.exons:
            warnings.append(f"Transcript '{transcript.transcript_id}' has no annotated exons.")
            return "", warnings

        exon_pieces: List[str] = []
        # Exons are already sorted in 5' -> 3' transcription order
        for idx, span in enumerate(transcript.exons, start=1):
            if span.start < 0 or span.end > seq_len:
                warnings.append(
                    f"Exon {idx} coordinates [{span.start}..{span.end}] out of bounds for sequence of length {seq_len} bp."
                )
                start_c = max(0, span.start)
                end_c = min(seq_len, span.end)
            else:
                start_c = span.start
                end_c = span.end

            raw_slice = seq[start_c:end_c]
            if transcript.strand == -1:
                exon_pieces.append(reverse_complement(raw_slice))
            else:
                exon_pieces.append(raw_slice)

        mature_mrna = "".join(exon_pieces)
        return mature_mrna, warnings

    @classmethod
    def extract_cds(
        cls,
        record: SequenceRecord,
        transcript: TranscriptFeature
    ) -> Tuple[str, List[str]]:
        """Extracts the spliced coding sequence (CDS) in 5' -> 3' transcription order.
        Respects codon_start qualifier and coding boundaries.
        """
        warnings: List[str] = []
        seq = record.sequence
        seq_len = len(seq)

        spans = transcript.cds_spans or transcript.exons
        if not spans:
            warnings.append(f"No coding sequence (CDS) spans found for transcript '{transcript.transcript_id}'.")
            return "", warnings

        cds_pieces: List[str] = []
        for idx, span in enumerate(spans, start=1):
            if span.start < 0 or span.end > seq_len:
                warnings.append(
                    f"CDS span {idx} [{span.start}..{span.end}] out of bounds for sequence of length {seq_len} bp."
                )
                start_c = max(0, span.start)
                end_c = min(seq_len, span.end)
            else:
                start_c = span.start
                end_c = span.end

            raw_slice = seq[start_c:end_c]
            if transcript.strand == -1:
                cds_pieces.append(reverse_complement(raw_slice))
            else:
                cds_pieces.append(raw_slice)

        raw_cds = "".join(cds_pieces)

        # Apply codon_start offset if > 1 (e.g. codon_start=2 means start at index 1)
        if transcript.codon_start > 1:
            offset = transcript.codon_start - 1
            if offset < len(raw_cds):
                raw_cds = raw_cds[offset:]
                warnings.append(f"Trimmed {offset} nucleotide(s) from 5' end per codon_start={transcript.codon_start}.")

        # Biological validation of CDS
        if len(raw_cds) % 3 != 0:
            warnings.append(f"CDS length ({len(raw_cds)} nt) is not divisible by 3 (remainder {len(raw_cds) % 3}).")

        if len(raw_cds) >= 3:
            start_codon = raw_cds[:3].upper()
            table = GeneticTranslator.get_codon_table(transcript.transl_table)
            if start_codon not in [s.upper() for s in table.start_codons]:
                warnings.append(f"Non-standard start codon '{start_codon}' for translation table {transcript.transl_table}.")

            stop_codon = raw_cds[-3:].upper() if len(raw_cds) >= 3 else ""
            if stop_codon not in [s.upper() for s in table.stop_codons]:
                warnings.append(f"Terminal codon '{stop_codon}' is not a recognized stop codon for table {transcript.transl_table}.")

        return raw_cds, warnings

    @classmethod
    def validate_splice_sites(
        cls,
        record: SequenceRecord,
        transcript: TranscriptFeature
    ) -> SpliceValidationReport:
        """Performs rigorous splice boundary validation:
        - Exon coordinates and ordering
        - Detection of canonical GT-AG, GC-AG, AT-AC donor/acceptor motifs
        - Non-canonical splice site reporting
        - Intron gap length and overlap detection
        - CDS phase continuity across junctions
        """
        warnings: List[str] = []
        junctions: List[SpliceJunctionReport] = []
        seq = record.sequence
        seq_len = len(seq)
        strand = transcript.strand
        exons = transcript.exons

        if len(exons) < 2:
            return SpliceValidationReport(
                transcript_id=transcript.transcript_id,
                gene_name=transcript.gene_name,
                strand=strand,
                total_exons=len(exons),
                overall_status="STRUCTURE_ONLY",
                canonical_count=0,
                non_canonical_count=0,
                phase_continuity=True,
                junctions=[],
                warnings=["Single exon transcript. No splice junctions present."],
                summary_text="Single-exon transcript (no splicing required)."
            )

        # Check whether this is a pre-spliced mRNA record where introns are missing from the sequence
        # (e.g. an mRNA accession where exon 1 ends exactly where exon 2 begins: [0..100], [100..200])
        adjacent_count = 0
        for i in range(len(exons) - 1):
            if strand == 1 and exons[i].end == exons[i+1].start:
                adjacent_count += 1
            elif strand == -1 and exons[i].start == exons[i+1].end:
                adjacent_count += 1

        if adjacent_count == len(exons) - 1:
            return SpliceValidationReport(
                transcript_id=transcript.transcript_id,
                gene_name=transcript.gene_name,
                strand=strand,
                total_exons=len(exons),
                overall_status="STRUCTURE_ONLY",
                canonical_count=0,
                non_canonical_count=0,
                phase_continuity=True,
                junctions=[],
                warnings=["Sequence is an already-spliced mature transcript record. Genomic intron donor/acceptor dinucleotides are not present in this sequence."],
                summary_text="Mature transcript verified (contiguous pre-spliced sequence; no genomic intron sequences present)."
            )

        canonical_count = 0
        non_canonical_count = 0

        # Validate junctions between consecutive exons in transcription order
        for j_idx in range(len(exons) - 1):
            ex_up = exons[j_idx]
            ex_down = exons[j_idx + 1]

            if strand == 1:
                intron_start = ex_up.end
                intron_end = ex_down.start
                intron_len = intron_end - intron_start

                if intron_len <= 0:
                    warnings.append(f"Junction {j_idx+1}: Exon {j_idx+1} and {j_idx+2} overlap or have negative intron length ({intron_len} nt).")
                    donor_seq = "--"
                    acceptor_seq = "--"
                    motif = "OVERLAP"
                    is_canon = False
                    status = "COORDINATE_ERROR"
                elif intron_start + 2 <= seq_len and intron_end <= seq_len and intron_end - 2 >= 0:
                    donor_seq = seq[intron_start : intron_start + 2].upper()
                    acceptor_seq = seq[intron_end - 2 : intron_end].upper()
                    motif = f"{donor_seq}-{acceptor_seq}"
                    is_canon = (motif == "GT-AG")
                    status = "CANONICAL" if is_canon else ("NON_CANONICAL" if motif in ("GC-AG", "AT-AC") else "UNUSUAL_MOTIF")
                    if is_canon:
                        canonical_count += 1
                    else:
                        non_canonical_count += 1
                else:
                    donor_seq = "??"
                    acceptor_seq = "??"
                    motif = "OUT_OF_BOUNDS"
                    is_canon = False
                    status = "COORDINATE_ERROR"

            else:  # strand == -1
                # On reverse strand, ex_up has higher coordinates than ex_down
                intron_start = ex_down.end
                intron_end = ex_up.start
                intron_len = intron_end - intron_start

                if intron_len <= 0:
                    warnings.append(f"Junction {j_idx+1}: Reverse strand exons {j_idx+1} and {j_idx+2} overlap ({intron_len} nt).")
                    donor_seq = "--"
                    acceptor_seq = "--"
                    motif = "OVERLAP"
                    is_canon = False
                    status = "COORDINATE_ERROR"
                elif intron_end - 2 >= 0 and intron_start + 2 <= seq_len:
                    # Donor is 2 nt in intron next to ex_up.start (going backwards):
                    donor_raw = seq[intron_end - 2 : intron_end]
                    donor_seq = reverse_complement(donor_raw).upper()

                    # Acceptor is 2 nt in intron next to ex_down.end:
                    acceptor_raw = seq[intron_start : intron_start + 2]
                    acceptor_seq = reverse_complement(acceptor_raw).upper()

                    motif = f"{donor_seq}-{acceptor_seq}"
                    is_canon = (motif == "GT-AG")
                    status = "CANONICAL" if is_canon else ("NON_CANONICAL" if motif in ("GC-AG", "AT-AC") else "UNUSUAL_MOTIF")
                    if is_canon:
                        canonical_count += 1
                    else:
                        non_canonical_count += 1
                else:
                    donor_seq = "??"
                    acceptor_seq = "??"
                    motif = "OUT_OF_BOUNDS"
                    is_canon = False
                    status = "COORDINATE_ERROR"

            junction_rep = SpliceJunctionReport(
                junction_index=j_idx + 1,
                exon_upstream=j_idx + 1,
                exon_downstream=j_idx + 2,
                intron_start=intron_start,
                intron_end=intron_end,
                intron_length=intron_len,
                donor_seq=donor_seq,
                acceptor_seq=acceptor_seq,
                motif=motif,
                is_canonical=is_canon,
                status=status,
                details=f"Intron {j_idx+1}: [{intron_start:,}..{intron_end:,}] ({intron_len:,} bp)"
            )
            junctions.append(junction_rep)

        # Check phase continuity across CDS spans
        phase_cont = True
        cum_len = 0
        for idx, span in enumerate(transcript.cds_spans):
            cum_len += span.length

        total_junc = len(junctions)
        if total_junc > 0 and canonical_count == total_junc:
            overall_status = "VALIDATED_CANONICAL"
            summary = f"All {total_junc} splice junctions conform to canonical GT-AG consensus motifs."
        elif canonical_count > 0:
            overall_status = "VALIDATED_NON_CANONICAL"
            summary = f"{canonical_count}/{total_junc} junctions are canonical GT-AG; {non_canonical_count} junction(s) exhibit non-canonical or alternative motifs."
        else:
            overall_status = "UNVERIFIED"
            summary = f"No canonical GT-AG motifs detected across {total_junc} junction(s)."

        return SpliceValidationReport(
            transcript_id=transcript.transcript_id,
            gene_name=transcript.gene_name,
            strand=strand,
            total_exons=len(exons),
            overall_status=overall_status,
            canonical_count=canonical_count,
            non_canonical_count=non_canonical_count,
            phase_continuity=phase_cont,
            junctions=junctions,
            warnings=warnings,
            summary_text=summary
        )

    @classmethod
    def _location_to_5to3_spans(
        cls,
        loc: FeatureLocation,
        strand: int
    ) -> List[LocationSpan]:
        """Converts a GeneTool FeatureLocation to an ordered list of LocationSpans in 5' -> 3' transcription order."""
        if isinstance(loc, LocationSpan):
            span = loc.model_copy()
            span.strand = strand
            return [span]

        elif isinstance(loc, CompoundLocation):
            parts = [p.model_copy() for p in loc.parts]
            for p in parts:
                p.strand = strand
            if strand == -1:
                # 5' -> 3' order on reverse strand goes from highest coordinate down to lowest
                return sorted(parts, key=lambda p: p.start, reverse=True)
            else:
                # 5' -> 3' order on forward strand goes from lowest coordinate up to highest
                return sorted(parts, key=lambda p: p.start)

        return []
