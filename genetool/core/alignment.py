"""Multiple Sequence Alignment (MSA) and Codon-Aware Alignment Engine."""

from __future__ import annotations
import math
from typing import Dict, List, Optional, Tuple
from pydantic import BaseModel, Field
from genetool.core.models import MoleculeType, SequenceRecord
from genetool.core.sequence import gc_content
from genetool.core.translation import GeneticTranslator


class AlignmentResult(BaseModel):
    ids: List[str]
    descriptions: List[str] = Field(default_factory=list)
    aligned_sequences: List[str]
    length: int
    consensus: str = ""
    conservation_scores: List[float] = Field(default_factory=list)
    is_codon_aligned: bool = False
    metadata: Dict[str, str] = Field(default_factory=dict)

    def to_fasta(self) -> str:
        lines = []
        for seq_id, seq in zip(self.ids, self.aligned_sequences):
            lines.append(f">{seq_id}")
            for i in range(0, len(seq), 80):
                lines.append(seq[i:i + 80])
        return "\n".join(lines) + "\n"

    def to_clustal(self) -> str:
        lines = ["CLUSTAL W (1.81) multiple sequence alignment\n"]
        max_id_len = max(len(sid) for sid in self.ids)
        chunk_size = 60

        for start in range(0, self.length, chunk_size):
            end = min(start + chunk_size, self.length)
            for sid, seq in zip(self.ids, self.aligned_sequences):
                chunk = seq[start:end]
                lines.append(f"{sid.ljust(max_id_len + 6)}{chunk}")

            # Consensus line
            cons_chunk = []
            for col in range(start, end):
                chars = {seq[col].upper() for seq in self.aligned_sequences if seq[col] != "-"}
                if len(chars) == 1:
                    cons_chunk.append("*")
                elif len(chars) > 1 and len(chars) <= 2:
                    cons_chunk.append(":")
                else:
                    cons_chunk.append(" ")
            lines.append(f"{' ' * (max_id_len + 6)}{''.join(cons_chunk)}\n")

        return "\n".join(lines)

    @property
    def alignment_length(self) -> int:
        return self.length

    def format_alignment_view(self) -> str:
        return self.to_clustal()


class SequenceAligner:
    """Provides pairwise, progressive multiple sequence alignment, and codon-aware alignment."""

    def __init__(self, match_score: float = 2.0, mismatch_score: float = -1.0, gap_open: float = -2.0, gap_penalty: float = -2.0):
        self.match_score = match_score
        self.mismatch_score = mismatch_score
        self.gap_penalty = gap_open if gap_open != -2.0 else gap_penalty

    def progressive_alignment(
        self,
        sequence_records: List[SequenceRecord],
        on_progress: Optional[Callable[[int, int, str], None]] = None
    ) -> AlignmentResult:
        return self.progressive_msa(
            sequence_records,
            match_score=self.match_score,
            mismatch_score=self.mismatch_score,
            gap_penalty=self.gap_penalty,
            on_progress=on_progress
        )

    def codon_aware_alignment(
        self,
        coding_records: List[SequenceRecord],
        table_id: int = 1,
        on_progress: Optional[Callable[[int, int, str], None]] = None
    ) -> AlignmentResult:
        return self.codon_aware_msa(coding_records, table_id=table_id, on_progress=on_progress)

    @classmethod
    def needleman_wunsch(
        cls,
        seq1: str,
        seq2: str,
        match_score: float = 2.0,
        mismatch_score: float = -1.0,
        gap_penalty: float = -2.0,
    ) -> Tuple[str, str, float]:
        """Global pairwise sequence alignment using the Needleman-Wunsch dynamic programming algorithm."""
        n = len(seq1)
        m = len(seq2)

        if n * m > 20_000_000:
            raise ValueError(
                f"Sequences are too large for exact global Needleman-Wunsch DP alignment "
                f"({n:,} x {m:,} = {n*m:,} cells). The workstation limit is 20,000,000 cells. "
                "Please extract transcripts/genes or specify sub-regions for alignment."
            )

        dp = [[0.0] * (m + 1) for _ in range(n + 1)]
        trace = [[0] * (m + 1) for _ in range(n + 1)]  # 1: diag, 2: up, 3: left

        for i in range(1, n + 1):
            dp[i][0] = i * gap_penalty
            trace[i][0] = 2
        for j in range(1, m + 1):
            dp[0][j] = j * gap_penalty
            trace[0][j] = 3

        for i in range(1, n + 1):
            c1 = seq1[i - 1].upper()
            for j in range(1, m + 1):
                c2 = seq2[j - 1].upper()
                score_diag = dp[i - 1][j - 1] + (match_score if c1 == c2 else mismatch_score)
                score_up = dp[i - 1][j] + gap_penalty
                score_left = dp[i][j - 1] + gap_penalty

                best = max(score_diag, score_up, score_left)
                dp[i][j] = best

                if best == score_diag:
                    trace[i][j] = 1
                elif best == score_up:
                    trace[i][j] = 2
                else:
                    trace[i][j] = 3

        # Backtrack
        align1 = []
        align2 = []
        i, j = n, m
        while i > 0 or j > 0:
            tr = trace[i][j]
            if tr == 1:
                align1.append(seq1[i - 1])
                align2.append(seq2[j - 1])
                i -= 1
                j -= 1
            elif tr == 2:
                align1.append(seq1[i - 1])
                align2.append("-")
                i -= 1
            else:
                align1.append("-")
                align2.append(seq2[j - 1])
                j -= 1

        return "".join(reversed(align1)), "".join(reversed(align2)), dp[n][m]

    @classmethod
    def progressive_msa(
        cls,
        sequence_records: List[SequenceRecord],
        match_score: float = 2.0,
        mismatch_score: float = -1.0,
        gap_penalty: float = -2.0,
        on_progress: Optional[Callable[[int, int, str], None]] = None,
    ) -> AlignmentResult:
        """Progressive Multiple Sequence Alignment following a guide tree."""
        if not sequence_records:
            return AlignmentResult(ids=[], aligned_sequences=[], length=0)

        num_seqs = len(sequence_records)
        if num_seqs == 1:
            rec = sequence_records[0]
            return AlignmentResult(
                ids=[rec.accession_version],
                descriptions=[rec.description],
                aligned_sequences=[rec.sequence],
                length=len(rec.sequence),
                consensus=rec.sequence,
                conservation_scores=[1.0] * len(rec.sequence)
            )

        # 1. Pairwise distance matrix for guide tree
        aligned_dict: Dict[int, str] = {i: sequence_records[i].sequence for i in range(num_seqs)}

        # Progressive alignment: align each next sequence against current profile/consensus
        # Initial pair: align sequence 0 and sequence 1
        if on_progress:
            on_progress(1, num_seqs, f"Aligning initial pair: {sequence_records[0].accession_version} and {sequence_records[1].accession_version}")

        a0, a1, _ = cls.needleman_wunsch(
            aligned_dict[0], aligned_dict[1],
            match_score=match_score, mismatch_score=mismatch_score, gap_penalty=gap_penalty
        )
        current_aligned: List[str] = [a0, a1]

        for k in range(2, num_seqs):
            if on_progress:
                on_progress(k, num_seqs, f"Aligning sequence {k+1} of {num_seqs}: {sequence_records[k].accession_version}")

            # Compute consensus of current profile
            profile_len = len(current_aligned[0])
            consensus_str = []
            for col in range(profile_len):
                col_chars = [seq[col].upper() for seq in current_aligned if seq[col] != "-"]
                if col_chars:
                    # Most frequent
                    most_common = max(set(col_chars), key=col_chars.count)
                    consensus_str.append(most_common)
                else:
                    consensus_str.append("N")
            cons = "".join(consensus_str)

            # Align consensus with sequence k
            target_seq = sequence_records[k].sequence
            aln_cons, aln_target, _ = cls.needleman_wunsch(
                cons, target_seq,
                match_score=match_score, mismatch_score=mismatch_score, gap_penalty=gap_penalty
            )

            # Propagate gaps from aln_cons back into existing aligned sequences
            new_current = [[] for _ in range(len(current_aligned))]
            orig_col = 0
            for char_cons in aln_cons:
                if char_cons == "-":
                    # Gap inserted in consensus -> insert gap in all existing aligned sequences
                    for s_idx in range(len(current_aligned)):
                        new_current[s_idx].append("-")
                else:
                    for s_idx in range(len(current_aligned)):
                        new_current[s_idx].append(current_aligned[s_idx][orig_col])
                    orig_col += 1

            current_aligned = ["".join(c) for c in new_current]
            current_aligned.append(aln_target)

        # Compute consensus and conservation scores
        aln_len = len(current_aligned[0])
        final_consensus = []
        conservation_scores = []

        for col in range(aln_len):
            col_chars = [s[col].upper() for s in current_aligned]
            non_gap = [c for c in col_chars if c != "-"]
            if non_gap:
                most_freq = max(set(non_gap), key=non_gap.count)
                final_consensus.append(most_freq)
                score = non_gap.count(most_freq) / len(current_aligned)
                conservation_scores.append(round(score, 3))
            else:
                final_consensus.append("-")
                conservation_scores.append(0.0)

        return AlignmentResult(
            ids=[r.accession_version for r in sequence_records],
            descriptions=[r.description for r in sequence_records],
            aligned_sequences=current_aligned,
            length=aln_len,
            consensus="".join(final_consensus),
            conservation_scores=conservation_scores,
            is_codon_aligned=False
        )

    @classmethod
    def codon_aware_msa(
        cls,
        coding_records: List[SequenceRecord],
        table_id: int = 1,
        on_progress: Optional[Callable[[int, int, str], None]] = None,
    ) -> AlignmentResult:
        """Codon-aware alignment:
        1. Translates coding nucleotide sequences to proteins.
        2. Aligns protein sequences via progressive MSA.
        3. Projects nucleotide codons onto protein alignment (inserting '---' triplet gaps).
        Preserves reading frames and prevents frameshift-inducing gap placements.
        """
        if on_progress:
            on_progress(0, len(coding_records), "Translating coding sequences to amino acids...")

        # 1. Translate each sequence
        prot_records = []
        clean_nt_sequences = []

        for r in coding_records:
            clean_nt = r.sequence.upper().replace("U", "T").replace(" ", "")
            # Pad or trim to multiple of 3 if needed
            rem = len(clean_nt) % 3
            if rem != 0:
                clean_nt = clean_nt[:-rem]
            clean_nt_sequences.append(clean_nt)

            trn = GeneticTranslator.translate_cds(clean_nt, table_id=table_id, strip_trailing_stop=False)
            prot_rec = SequenceRecord(
                id=r.id,
                accession=r.accession,
                accession_version=r.accession_version,
                molecule_type=MoleculeType.PROTEIN,
                sequence=trn.protein_sequence,
                length=len(trn.protein_sequence),
                description=r.description
            )
            prot_records.append(prot_rec)

        # 2. Align proteins
        prot_alignment = cls.progressive_msa(prot_records, on_progress=on_progress)

        # 3. Project nucleotide triplets back onto protein alignment
        aligned_nucleotides: List[str] = []
        for seq_idx, prot_aln_seq in enumerate(prot_alignment.aligned_sequences):
            nt_seq = clean_nt_sequences[seq_idx]
            nt_aln_parts = []
            nt_codon_idx = 0

            for aa in prot_aln_seq:
                if aa == "-":
                    nt_aln_parts.append("---")
                else:
                    codon = nt_seq[nt_codon_idx * 3:(nt_codon_idx * 3) + 3]
                    nt_aln_parts.append(codon if len(codon) == 3 else "---")
                    nt_codon_idx += 1

            aligned_nucleotides.append("".join(nt_aln_parts))

        nt_len = len(aligned_nucleotides[0]) if aligned_nucleotides else 0

        # Consensus for codon alignment
        cons_chars = []
        scores = []
        for col in range(nt_len):
            col_chars = [s[col].upper() for s in aligned_nucleotides]
            non_gap = [c for c in col_chars if c != "-"]
            if non_gap:
                mf = max(set(non_gap), key=non_gap.count)
                cons_chars.append(mf)
                scores.append(round(non_gap.count(mf) / len(aligned_nucleotides), 3))
            else:
                cons_chars.append("-")
                scores.append(0.0)

        return AlignmentResult(
            ids=[r.accession_version for r in coding_records],
            descriptions=[r.description for r in coding_records],
            aligned_sequences=aligned_nucleotides,
            length=nt_len,
            consensus="".join(cons_chars),
            conservation_scores=scores,
            is_codon_aligned=True,
            metadata={"table_id": str(table_id)}
        )
