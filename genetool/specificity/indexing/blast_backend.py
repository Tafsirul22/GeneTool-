"""NCBI BLAST+ sequence search and indexing backend for Windows 11."""

from __future__ import annotations
import gzip
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from genetool.specificity.indexing.base import BaseSearchBackend
from genetool.specificity.models import (
    PrimerHit,
    PrimerRecord,
    ReferenceGenomeMetadata,
    SearchConfiguration,
)
from genetool.storage.paths import normalize_long_path

logger = logging.getLogger(__name__)


def parse_btop(btop_str: str, qstart: int, primer_len: int, three_prime_window: int = 5) -> Tuple[List[int], int, bool]:
    """Parses BLAST BTOP string to derive exact 1-based mismatch positions, 3' mismatches, and terminal mismatch.

    Args:
        btop_str: BLAST BTOP trace string (e.g. '15', '12AG4', '20', '8CT-A5')
        qstart: 1-based query start position in alignment
        primer_len: full length of primer sequence
        three_prime_window: size of 3' end window (default 5 bp)

    Returns:
        (mismatch_positions, three_prime_mismatches, terminal_base_mismatch)
    """
    mismatch_positions: List[int] = []
    qpos = qstart

    # Regex tokens: either run of digits (\d+) or pair of characters ([A-Za-z\-]{2})
    tokens = re.findall(r"\d+|[A-Za-z\-]{2}", btop_str)
    for token in tokens:
        if token.isdigit():
            qpos += int(token)
        else:
            q_char, s_char = token[0], token[1]
            if q_char != "-" and s_char != "-":
                # Mismatch at qpos
                mismatch_positions.append(qpos)
                qpos += 1
            elif q_char == "-":
                # Deletion in query / insertion in subject
                pass
            elif s_char == "-":
                # Insertion in query / deletion in subject
                mismatch_positions.append(qpos)
                qpos += 1

    # Terminal 3' calculation (relative to 3' end: primer_len)
    three_prime_threshold = primer_len - three_prime_window + 1
    three_prime_mismatches = sum(1 for p in mismatch_positions if p >= three_prime_threshold)
    terminal_base_mismatch = (primer_len in mismatch_positions)

    return mismatch_positions, three_prime_mismatches, terminal_base_mismatch


class BlastSearchBackend(BaseSearchBackend):
    """High-performance NCBI BLAST+ backend utilizing makeblastdb and blastn-short."""

    backend_id: str = "blastn"
    name: str = "NCBI BLAST+ (Short-Sequence Engine)"

    def __init__(self, blast_bin_dir: Optional[Path] = None):
        self.blast_bin_dir = blast_bin_dir
        self._version_cache: Optional[str] = None

    def _resolve_exe(self, exe_name: str) -> Optional[Path]:
        """Finds executable in blast_bin_dir or on system PATH."""
        if self.blast_bin_dir:
            candidate = self.blast_bin_dir / f"{exe_name}.exe" if os.name == "nt" else self.blast_bin_dir / exe_name
            if candidate.exists():
                return candidate
        which = shutil.which(exe_name)
        return Path(which) if which else None

    def is_available(self) -> Tuple[bool, str]:
        blastn = self._resolve_exe("blastn")
        makeblastdb = self._resolve_exe("makeblastdb")

        if not blastn or not makeblastdb:
            return False, (
                "NCBI BLAST+ executables (blastn, makeblastdb) not found on PATH or configured directory. "
                "Install NCBI BLAST+ or use the Native K-mer Search Engine."
            )

        try:
            res = subprocess.run([str(blastn), "-version"], capture_output=True, text=True, timeout=10)
            if res.returncode == 0:
                first_line = res.stdout.strip().splitlines()[0]
                self._version_cache = first_line
                return True, f"Found {first_line}"
            return False, f"blastn returned error code {res.returncode}: {res.stderr}"
        except Exception as e:
            return False, f"Failed to execute blastn: {e}"

    @property
    def version(self) -> str:
        if self._version_cache:
            return self._version_cache
        ok, msg = self.is_available()
        return self._version_cache or "Unknown BLAST+"

    def build_index(
        self,
        reference_meta: ReferenceGenomeMetadata,
        output_dir: Path,
        force_rebuild: bool = False,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
    ) -> Path:
        output_dir = normalize_long_path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        db_prefix = output_dir / "blast_db"
        manifest_path = output_dir / "index_manifest.json"

        if not force_rebuild and manifest_path.exists():
            is_valid, _ = self.validate_index(reference_meta, output_dir)
            if is_valid:
                if progress_callback:
                    progress_callback(100.0, "Reusing validated BLAST database index.")
                return db_prefix

        makeblastdb = self._resolve_exe("makeblastdb")
        if not makeblastdb:
            raise RuntimeError("makeblastdb executable not available.")

        ref_path = normalize_long_path(Path(reference_meta.file_path))
        if not ref_path.exists():
            raise FileNotFoundError(f"Reference FASTA not found: {ref_path}")

        # Check if reference is gzipped. makeblastdb needs uncompressed input on standard Windows
        uncompressed_ref: Optional[Path] = None
        input_for_blast = ref_path
        if reference_meta.is_compressed:
            if progress_callback:
                progress_callback(10.0, "Decompressing reference genome for BLAST indexing...")
            uncompressed_ref = output_dir / "reference_uncompressed.fna"
            with gzip.open(ref_path, "rb") as gz_in, open(uncompressed_ref, "wb") as f_out:
                shutil.copyfileobj(gz_in, f_out)
            input_for_blast = uncompressed_ref

        if progress_callback:
            progress_callback(30.0, "Building NCBI BLAST database (makeblastdb)...")

        cmd = [
            str(makeblastdb),
            "-in", str(input_for_blast),
            "-dbtype", "nucl",
            "-title", reference_meta.name,
            "-out", str(db_prefix),
        ]

        logger.info(f"Running makeblastdb: {' '.join(cmd)}")
        proc = subprocess.run(cmd, capture_output=True, text=True)

        # Clean temporary uncompressed file if created
        if uncompressed_ref and uncompressed_ref.exists():
            try:
                uncompressed_ref.unlink()
            except Exception as e:
                # Harmless temp file cleanup failure on Windows file lock
                logger.debug("Failed to remove temporary uncompressed reference %s: %s", uncompressed_ref, e)

        if proc.returncode != 0:
            raise RuntimeError(f"makeblastdb failed ({proc.returncode}): {proc.stderr}\n{proc.stdout}")

        # Write manifest
        manifest = {
            "backend": self.backend_id,
            "backend_version": self.version,
            "reference_name": reference_meta.name,
            "reference_sha256": reference_meta.sha256,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "db_prefix": str(db_prefix.name),
        }
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)

        if progress_callback:
            progress_callback(100.0, "BLAST database index successfully built.")

        return db_prefix

    def validate_index(
        self,
        reference_meta: ReferenceGenomeMetadata,
        index_dir: Path,
    ) -> Tuple[bool, str]:
        index_dir = normalize_long_path(index_dir)
        manifest_path = index_dir / "index_manifest.json"
        if not manifest_path.exists():
            return False, "Index manifest missing."

        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if data.get("backend") != self.backend_id:
                return False, f"Index was created with different backend: {data.get('backend')}"
            if reference_meta.sha256 and data.get("reference_sha256"):
                if data.get("reference_sha256").lower() != reference_meta.sha256.lower():
                    return False, "Reference genome SHA-256 does not match index manifest."

            # Check that database files exist (.nhr, .nin, .nsq)
            db_prefix = index_dir / data.get("db_prefix", "blast_db")
            has_db_files = any(
                index_dir.glob(f"{db_prefix.name}.*")
            )
            if not has_db_files:
                return False, f"BLAST database files for '{db_prefix.name}' not found."

            return True, "BLAST index is valid and matches reference checksum."
        except Exception as e:
            return False, f"Error validating index: {e}"

    def search_primers(
        self,
        primers: List[PrimerRecord],
        reference_meta: ReferenceGenomeMetadata,
        index_dir: Path,
        config: SearchConfiguration,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
    ) -> List[PrimerHit]:
        blastn = self._resolve_exe("blastn")
        if not blastn:
            raise RuntimeError("blastn executable not found.")

        index_dir = normalize_long_path(index_dir)
        db_prefix = index_dir / "blast_db"

        if not primers:
            return []

        primer_map = {p.primer_id: p for p in primers}

        # Create temporary query FASTA
        with tempfile.NamedTemporaryFile("w", suffix=".fasta", delete=False) as q_file:
            query_path = Path(q_file.name)
            for p in primers:
                q_file.write(f">{p.primer_id}\n{p.sequence}\n")

        outfmt = "6 qseqid sseqid pident length mismatch gapopen qstart qend sstart send evalue bitscore btop sstrand"

        cmd = [
            str(blastn),
            "-db", str(db_prefix),
            "-query", str(query_path),
            "-task", "blastn-short",
            "-word_size", str(config.blast_word_size),
            "-dust", "no",
            "-evalue", str(config.blast_evalue),
            "-max_target_seqs", str(config.max_hits_per_primer),
            "-perc_identity", str(config.min_identity_pct),
            "-num_threads", str(max(1, config.threads)),
            "-outfmt", outfmt,
        ]

        logger.info(f"Running blastn-short search for {len(primers)} primers...")
        if progress_callback:
            progress_callback(10.0, f"Executing BLAST short-alignment for {len(primers)} primers...")

        hits: List[PrimerHit] = []
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
            output_lines = proc.stdout.strip().splitlines()

            total_lines = len(output_lines)
            for idx, line in enumerate(output_lines):
                if is_cancelled and is_cancelled():
                    raise InterruptedError("Search cancelled by user.")

                parts = line.split("\t")
                if len(parts) < 14:
                    continue

                (
                    qseqid, sseqid, pident_str, length_str, mismatch_str,
                    gapopen_str, qstart_str, qend_str, sstart_str, send_str,
                    evalue_str, bitscore_str, btop_str, sstrand_str
                ) = parts[:14]

                primer = primer_map.get(qseqid)
                if not primer:
                    continue

                qstart = int(qstart_str)
                qend = int(qend_str)
                sstart = int(sstart_str)
                send = int(send_str)
                aln_len = int(length_str)
                mismatches = int(mismatch_str)
                gaps = int(gapopen_str)
                pident = float(pident_str)
                bitscore = float(bitscore_str)

                # Primer coverage percentage
                cov_pct = (aln_len / primer.length) * 100.0
                if cov_pct < config.min_coverage_pct:
                    continue

                # Strand representation
                strand = "+" if sstrand_str in ("plus", "+") else "-"

                # Parse BTOP for exact mismatch positions relative to 5' end
                mismatch_pos, three_p_mismatches, terminal_mm = parse_btop(
                    btop_str, qstart=qstart, primer_len=primer.length, three_prime_window=config.three_prime_window
                )

                # Filter by max mismatch constraints
                if mismatches > config.max_mismatches:
                    continue
                if three_p_mismatches > config.max_three_prime_mismatches:
                    continue

                hit_id = f"hit_{qseqid}_{sseqid}_{min(sstart, send)}_{strand}"
                hit = PrimerHit(
                    hit_id=hit_id,
                    primer_id=qseqid,
                    chromosome=sseqid,
                    start=sstart,
                    end=send,
                    strand=strand,
                    identity_pct=pident,
                    coverage_pct=cov_pct,
                    mismatches=mismatches,
                    gaps=gaps,
                    mismatch_positions=mismatch_pos,
                    three_prime_mismatches=three_p_mismatches,
                    terminal_base_mismatch=terminal_mm,
                    alignment_score=bitscore,
                    primer_sequence=primer.sequence,
                    search_engine="blastn-short",
                )
                hits.append(hit)

                if progress_callback and total_lines > 0 and idx % 200 == 0:
                    pct = 10.0 + (idx / total_lines) * 85.0
                    progress_callback(pct, f"Processed {idx}/{total_lines} raw alignments ({len(hits)} candidates)...")

        finally:
            if query_path.exists():
                try:
                    query_path.unlink()
                except Exception as e:
                    # Harmless temp file cleanup failure
                    logger.debug("Failed to remove temporary BLAST query %s: %s", query_path, e)

        if progress_callback:
            progress_callback(100.0, f"Discovered {len(hits)} candidate primer binding sites.")

        return hits
