"""
Probe Evaluator Module for GeneTool.

Evaluates internal hybridization probes (e.g. TaqMan, hydrolysis probes, beacon probes)
against PCR amplicons or target sequences, following OLC-Bioinformatics conventions:
- Probe names typically follow the `-P` or `-P1` convention matching `-F` and `-R` primers.
- Evaluation via local BLAST+ (`blastn-short`) when available, or robust Biopython/Python
  local alignment fallback when BLAST+ is not present.
"""

from __future__ import annotations

import logging
import os
import subprocess
import tempfile
from dataclasses import dataclass
from typing import List, Optional, Tuple

from genetool.primers.engine_manager import EngineManager
from genetool.primers.models import ProbeResult

logger = logging.getLogger(__name__)


class ProbeEvaluator:
    """Evaluates hybridization probes against target amplicons or templates."""

    def __init__(self, engine_manager: Optional[EngineManager] = None):
        self.engine_manager = engine_manager or EngineManager()

    def evaluate_probe(
        self,
        probe_name: str,
        probe_seq: str,
        amplicon_seq: str,
        min_identity_pct: float = 85.0,
        min_coverage_pct: float = 80.0,
    ) -> ProbeResult:
        """
        Evaluate a single probe against an amplicon sequence.
        Uses BLAST+ (blastn-short) if available, otherwise native fallback alignment.
        """
        probe_seq = probe_seq.strip().upper()
        amplicon_seq = amplicon_seq.strip().upper()

        if not probe_seq or not amplicon_seq:
            return ProbeResult(
                probe_name=probe_name,
                probe_seq=probe_seq,
                amplicon_seq=amplicon_seq,
                is_bound=False,
                identity_pct=0.0,
                alignment_length=0,
                start_pos=0,
                end_pos=0,
                mismatches=0,
                strand="+",
                details="Empty probe or amplicon sequence provided."
            )

        blastn_path = self.engine_manager.get_blastn_path()
        if blastn_path and os.path.exists(blastn_path):
            try:
                return self._evaluate_with_blastn(
                    blastn_path, probe_name, probe_seq, amplicon_seq, min_identity_pct, min_coverage_pct
                )
            except Exception as e:
                logger.warning(f"BLAST+ probe evaluation failed ({e}), falling back to native alignment: {e}")

        # Fallback to native alignment
        return self._evaluate_native(
            probe_name, probe_seq, amplicon_seq, min_identity_pct, min_coverage_pct
        )

    def _evaluate_with_blastn(
        self,
        blastn_path: str,
        probe_name: str,
        probe_seq: str,
        amplicon_seq: str,
        min_identity_pct: float,
        min_coverage_pct: float,
    ) -> ProbeResult:
        """Run blastn-short with amplicon as subject and probe as query."""
        with tempfile.TemporaryDirectory() as tmpdir:
            query_path = os.path.join(tmpdir, "probe.fasta")
            subject_path = os.path.join(tmpdir, "amplicon.fasta")
            out_path = os.path.join(tmpdir, "blast_out.tsv")

            with open(query_path, "w", encoding="utf-8") as f:
                f.write(f">{probe_name}\n{probe_seq}\n")
            with open(subject_path, "w", encoding="utf-8") as f:
                f.write(f">amplicon\n{amplicon_seq}\n")

            # OLC-Bioinformatics style parameters for short oligonucleotides
            cmd = [
                blastn_path,
                "-query", query_path,
                "-subject", subject_path,
                "-task", "blastn-short",
                "-dust", "no",
                "-evalue", "1000",
                "-outfmt", "6 qseqid sseqid pident length mismatch gapopen qstart qend sstart send evalue bitscore sstrand",
                "-out", out_path,
            ]

            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=15)
            if res.returncode != 0:
                raise RuntimeError(f"blastn failed with code {res.returncode}: {res.stderr}")

            if not os.path.exists(out_path) or os.path.getsize(out_path) == 0:
                return ProbeResult(
                    probe_name=probe_name,
                    probe_seq=probe_seq,
                    amplicon_seq=amplicon_seq,
                    is_bound=False,
                    identity_pct=0.0,
                    alignment_length=0,
                    start_pos=0,
                    end_pos=0,
                    mismatches=len(probe_seq),
                    strand="+",
                    details="No BLAST hit found for probe on target amplicon."
                )

            with open(out_path, "r", encoding="utf-8") as f:
                lines = [l.strip() for l in f if l.strip()]

            if not lines:
                return ProbeResult(
                    probe_name=probe_name,
                    probe_seq=probe_seq,
                    amplicon_seq=amplicon_seq,
                    is_bound=False,
                    identity_pct=0.0,
                    alignment_length=0,
                    start_pos=0,
                    end_pos=0,
                    mismatches=len(probe_seq),
                    strand="+",
                    details="Empty BLAST output."
                )

            # Pick best hit
            best_hit = lines[0].split("\t")
            pident = float(best_hit[2])
            length = int(best_hit[3])
            mismatches = int(best_hit[4])
            sstart = int(best_hit[8])
            send = int(best_hit[9])
            sstrand = best_hit[12] if len(best_hit) > 12 else ("plus" if sstart <= send else "minus")

            strand_char = "+" if sstrand.lower() in ("plus", "+") else "-"
            start = min(sstart, send)
            end = max(sstart, send)

            coverage_pct = (length / len(probe_seq)) * 100.0
            is_bound = (pident >= min_identity_pct) and (coverage_pct >= min_coverage_pct)

            details = f"BLAST+ match: {pident:.1f}% identity, {length}/{len(probe_seq)} bp cov, pos {start}..{end} ({strand_char})"

            return ProbeResult(
                probe_name=probe_name,
                probe_seq=probe_seq,
                amplicon_seq=amplicon_seq,
                is_bound=is_bound,
                identity_pct=pident,
                alignment_length=length,
                start_pos=start,
                end_pos=end,
                mismatches=mismatches,
                strand=strand_char,
                details=details
            )

    def _evaluate_native(
        self,
        probe_name: str,
        probe_seq: str,
        amplicon_seq: str,
        min_identity_pct: float,
        min_coverage_pct: float,
    ) -> ProbeResult:
        """Native local sliding-window alignment (forward and reverse-complement)."""
        probe_len = len(probe_seq)
        amp_len = len(amplicon_seq)

        if probe_len > amp_len:
            return ProbeResult(
                probe_name=probe_name,
                probe_seq=probe_seq,
                amplicon_seq=amplicon_seq,
                is_bound=False,
                identity_pct=0.0,
                alignment_length=0,
                start_pos=0,
                end_pos=0,
                mismatches=probe_len,
                strand="+",
                details="Probe length exceeds amplicon length."
            )

        def revcomp(s: str) -> str:
            tr = str.maketrans("ACGTUWSMKRYBDHVNacgtuwsmkrybdhvn", "TGCAAWSKMYRVHDBNtgcaawskmyrvhdbn")
            return s.translate(tr)[::-1]

        best_score = -1.0
        best_pident = 0.0
        best_mm = probe_len
        best_start = 0
        best_strand = "+"

        # Forward scan
        for i in range(amp_len - probe_len + 1):
            sub = amplicon_seq[i : i + probe_len]
            matches = sum(1 for a, b in zip(probe_seq, sub) if a == b)
            pident = (matches / probe_len) * 100.0
            if pident > best_pident:
                best_pident = pident
                best_mm = probe_len - matches
                best_start = i + 1
                best_strand = "+"

        # Reverse complement scan
        probe_rc = revcomp(probe_seq)
        for i in range(amp_len - probe_len + 1):
            sub = amplicon_seq[i : i + probe_len]
            matches = sum(1 for a, b in zip(probe_rc, sub) if a == b)
            pident = (matches / probe_len) * 100.0
            if pident > best_pident:
                best_pident = pident
                best_mm = probe_len - matches
                best_start = i + 1
                best_strand = "-"

        is_bound = best_pident >= min_identity_pct
        details = (
            f"Native alignment: {best_pident:.1f}% identity, {probe_len} bp, "
            f"pos {best_start}..{best_start + probe_len - 1} ({best_strand})"
        )

        return ProbeResult(
            probe_name=probe_name,
            probe_seq=probe_seq,
            amplicon_seq=amplicon_seq,
            is_bound=is_bound,
            identity_pct=best_pident,
            alignment_length=probe_len,
            start_pos=best_start,
            end_pos=best_start + probe_len - 1,
            mismatches=best_mm,
            strand=best_strand,
            details=details
        )
