"""Open Reading Frame (ORF) prediction engine across six frames with circular origin support."""

from __future__ import annotations
from typing import List, Optional
from pydantic import BaseModel, Field
from genetool.core.models import LocationSpan
from genetool.core.sequence import reverse_complement
from genetool.core.translation import GeneticTranslator


class PredictedOrf(BaseModel):
    orf_id: str
    strand: int  # 1 for +, -1 for -
    frame: int   # +1, +2, +3, -1, -2, -3
    start: int   # 0-based inclusive
    end: int     # 0-based exclusive
    length_nt: int
    length_aa: int
    nucleotide_sequence: str
    protein_sequence: str
    is_circular_spanning: bool = False
    is_predicted: bool = True  # Always True for ORF predictions


class OrfFinder:
    """Predicts open reading frames across 6 frames on linear and circular sequences."""

    @classmethod
    def find_orfs(
        cls,
        sequence: str,
        min_length_nt: int = 75,
        table_id: int = 1,
        start_codons: Optional[List[str]] = None,
        longest_only: bool = True,
        is_circular: bool = False,
    ) -> List[PredictedOrf]:
        """Finds open reading frames in all 6 frames.
        - sequence: Nucleotide sequence string
        - min_length_nt: Minimum nucleotide length (default 75 nt = 25 aa)
        - table_id: NCBI genetic code table id (default 1: standard)
        - start_codons: List of allowed start codons (default ["ATG"])
        - longest_only: If True, nested ORFs sharing the same stop codon are collapsed to the longest
        - is_circular: If True, search wraps around circular sequence origin
        """
        if start_codons is None:
            start_codons = ["ATG"]
        start_codons = [s.upper().replace("U", "T") for s in start_codons]

        table = GeneticTranslator.get_codon_table(table_id)
        stop_codons = set(s.upper() for s in table.stop_codons)

        seq_clean = sequence.upper().replace("U", "T")
        seq_len = len(seq_clean)
        if seq_len < min_length_nt:
            return []

        results: List[PredictedOrf] = []

        # Forward strand (+1, +2, +3)
        for frame_offset in [0, 1, 2]:
            frame_num = frame_offset + 1
            fwd_orfs = cls._scan_strand(
                seq=seq_clean,
                strand=1,
                frame_num=frame_num,
                frame_offset=frame_offset,
                table_id=table_id,
                start_codons=start_codons,
                stop_codons=stop_codons,
                min_len_nt=min_length_nt,
                longest_only=longest_only,
                is_circular=is_circular
            )
            results.extend(fwd_orfs)

        # Reverse strand (-1, -2, -3)
        rev_seq = reverse_complement(seq_clean)
        for frame_offset in [0, 1, 2]:
            frame_num = -(frame_offset + 1)
            rev_orfs = cls._scan_strand(
                seq=rev_seq,
                strand=-1,
                frame_num=frame_num,
                frame_offset=frame_offset,
                table_id=table_id,
                start_codons=start_codons,
                stop_codons=stop_codons,
                min_len_nt=min_length_nt,
                longest_only=longest_only,
                is_circular=is_circular,
                original_len=seq_len
            )
            results.extend(rev_orfs)

        # Sort by start coordinate, then descending length
        results.sort(key=lambda x: (x.start, -x.length_nt))
        return results

    @classmethod
    def _scan_strand(
        cls,
        seq: str,
        strand: int,
        frame_num: int,
        frame_offset: int,
        table_id: int,
        start_codons: List[str],
        stop_codons: set,
        min_len_nt: int,
        longest_only: bool,
        is_circular: bool,
        original_len: Optional[int] = None
    ) -> List[PredictedOrf]:
        seq_len = len(seq)
        if original_len is None:
            original_len = seq_len

        # If circular, duplicate sequence to allow origin wrap-around scanning
        search_seq = seq + seq if is_circular else seq
        search_len = len(search_seq)

        orfs: List[PredictedOrf] = []
        open_starts: List[int] = []

        for i in range(frame_offset, search_len - 2, 3):
            codon = search_seq[i:i + 3]

            if codon in start_codons:
                open_starts.append(i)

            elif codon in stop_codons:
                if open_starts:
                    # Found stop codon
                    if longest_only:
                        # Pick the earliest start (longest ORF)
                        candidate_starts = [open_starts[0]]
                    else:
                        candidate_starts = list(open_starts)

                    for start_pos in candidate_starts:
                        # Exclude duplicate wrap-around beyond original sequence length
                        if start_pos >= seq_len and is_circular:
                            continue

                        orf_nt_len = (i + 3) - start_pos
                        if orf_nt_len >= min_len_nt and orf_nt_len <= seq_len:
                            orf_nt_seq = search_seq[start_pos:i + 3]
                            # Translate
                            trn = GeneticTranslator.translate_cds(
                                nucleotide_seq=orf_nt_seq,
                                table_id=table_id,
                                codon_start=1,
                                frame=1,
                                strip_trailing_stop=True,
                                alternative_start_to_met=True
                            )

                            is_origin_spanning = (start_pos < seq_len and (start_pos + orf_nt_len) > seq_len)

                            # Calculate true coordinates on the original genome record
                            if strand == 1:
                                orig_start = start_pos % seq_len
                                orig_end = (start_pos + orf_nt_len) % seq_len if is_origin_spanning else (start_pos + orf_nt_len)
                            else:
                                # Reverse strand coordinates relative to original 5' -> 3'
                                orig_end = original_len - (start_pos % seq_len)
                                orig_start = orig_end - orf_nt_len
                                if orig_start < 0:
                                    orig_start = (orig_start + original_len) % original_len

                            orf_id = f"PREDICTED_ORF_{'FWD' if strand == 1 else 'REV'}_F{abs(frame_num)}_{start_pos}"
                            orfs.append(PredictedOrf(
                                orf_id=orf_id,
                                strand=strand,
                                frame=frame_num,
                                start=orig_start,
                                end=orig_end,
                                length_nt=orf_nt_len,
                                length_aa=len(trn.protein_sequence),
                                nucleotide_sequence=orf_nt_seq,
                                protein_sequence=trn.protein_sequence,
                                is_circular_spanning=is_origin_spanning,
                                is_predicted=True
                            ))

                    open_starts.clear()

        return orfs
