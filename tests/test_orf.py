"""Unit tests for ORF prediction engine."""

import pytest
from genetool.core.orf import OrfFinder


class TestOrfFinder:

    def test_forward_frame_orf(self):
        # Frame 1: ATG GAG CCT TAA (12 nt = 4 codons: M E P *)
        seq = "ATGGAGCCTTAA"
        orfs = OrfFinder.find_orfs(seq, min_length_nt=12, start_codons=["ATG"])
        assert len(orfs) >= 1
        assert orfs[0].protein_sequence == "MEP"
        assert orfs[0].is_predicted is True
        assert orfs[0].frame == 1

    def test_reverse_strand_orf(self):
        # Forward: TTAAGGCTCCAT -> Reverse complement: ATGGAGCCTTAA
        seq = "TTAAGGCTCCAT"
        orfs = OrfFinder.find_orfs(seq, min_length_nt=12, start_codons=["ATG"])
        rev_orfs = [o for o in orfs if o.strand == -1]
        assert len(rev_orfs) >= 1
        assert rev_orfs[0].protein_sequence == "MEP"
        assert rev_orfs[0].is_predicted is True

    def test_nested_orf_policy(self):
        # Nested starts: ATG ... ATG ... TAA
        seq = "ATGGCCATGGCCAAGTAA"
        # Longest only
        orfs_longest = OrfFinder.find_orfs(seq, min_length_nt=12, longest_only=True)
        assert len(orfs_longest) == 1
        assert orfs_longest[0].length_nt == len(seq)

        # Allow nested
        orfs_all = OrfFinder.find_orfs(seq, min_length_nt=12, longest_only=False)
        assert len(orfs_all) == 2

    def test_circular_origin_spanning(self):
        # Sequence of length 20. An ORF starts at pos 15 and ends at pos 5
        # Start at 15: ATG + GCC (pos 18..20) + TTA + AGG + TAA (pos 0..9)
        seq_end = "ATGGCC"  # 6 nt at end
        seq_mid = "NNNNNNNN"  # 8 nt
        seq_start = "TTAAGGTAA"  # 9 nt at start
        # Full seq: TTAAGGTAA + NNNNNNNN + ATGGCC = 23 nt
        # Total length = 23
        seq = seq_start + seq_mid + seq_end
        orfs = OrfFinder.find_orfs(seq, min_length_nt=12, is_circular=True)
        circ_orfs = [o for o in orfs if o.is_circular_spanning]
        assert len(circ_orfs) >= 1
        assert circ_orfs[0].is_predicted is True
