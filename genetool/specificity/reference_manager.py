"""Reference Genome Manager for GeneTool Specificity Screening.

Handles loading, validating, checksumming, downloading, and cataloging
complete reference genomes (such as human GRCh38 / hg38).
"""

from __future__ import annotations
import gzip
import hashlib
import json
import logging
import os
import shutil
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Generator, List, Optional, Tuple

from genetool.specificity.models import ReferenceGenomeMetadata
from genetool.storage.paths import get_local_appdata_dir, normalize_long_path

logger = logging.getLogger(__name__)

# Trusted official NCBI RefSeq download targets
NCBI_GRCH38_REFSEQ_PRIMARY_URL = (
    "https://ftp.ncbi.nlm.nih.gov/genomes/all/GCF/000/001/405/"
    "GCF_000001405.40_GRCh38.p14/GCF_000001405.40_GRCh38.p14_genomic.fna.gz"
)
NCBI_GRCH38_PRIMARY_ASSEMBLY_ACCESSION = "GCF_000001405.40"
NCBI_GRCH38_RELEASE = "GRCh38.p14"

# Official UCSC Genome Browser hg38 bulk download target (BigZips)
UCSC_HG38_BIGZIPS_URL = "https://hgdownload.soe.ucsc.edu/goldenPath/hg38/bigZips/hg38.fa.gz"
UCSC_HG38_ASSEMBLY_ACCESSION = "hg38"
UCSC_HG38_RELEASE = "GRCh38/hg38"


def get_reference_genomes_dir() -> Path:
    """Returns directory where downloaded/cached reference genomes and metadata reside."""
    p = get_local_appdata_dir() / "ReferenceGenomes"
    p.mkdir(parents=True, exist_ok=True)
    return p


def compute_file_sha256(
    file_path: Path,
    chunk_size: int = 1024 * 1024 * 4,  # 4 MB chunks
    progress_callback: Optional[Callable[[float], None]] = None,
    is_cancelled: Optional[Callable[[], bool]] = None,
) -> str:
    """Computes SHA-256 hash in streaming chunks to support multi-gigabyte genomes."""
    file_path = normalize_long_path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"Reference genome file not found: {file_path}")

    total_bytes = file_path.stat().st_size
    bytes_read = 0
    sha = hashlib.sha256()

    with open(file_path, "rb") as f:
        while True:
            if is_cancelled and is_cancelled():
                raise InterruptedError("SHA-256 computation cancelled by user.")
            chunk = f.read(chunk_size)
            if not chunk:
                break
            sha.update(chunk)
            bytes_read += len(chunk)
            if progress_callback and total_bytes > 0:
                progress_callback(min(99.9, (bytes_read / total_bytes) * 100.0))

    if progress_callback:
        progress_callback(100.0)
    return sha.hexdigest()


def is_gzip_file(file_path: Path) -> bool:
    """Detects if a file is gzip-compressed by magic bytes."""
    with open(file_path, "rb") as f:
        return f.read(2) == b"\x1f\x8b"


def open_fasta_stream(file_path: Path):
    """Opens a FASTA file for reading text, transparently handling gzip."""
    file_path = normalize_long_path(file_path)
    if is_gzip_file(file_path):
        return gzip.open(file_path, "rt", encoding="utf-8", errors="replace")
    return open(file_path, "rt", encoding="utf-8", errors="replace")


def validate_fasta_format(
    file_path: Path,
    max_check_records: int = 500,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> Tuple[bool, str, int, int]:
    """Validates that a file is a valid FASTA reference and calculates sequence count and total bp.

    Returns:
        (is_valid, message, sequence_count, total_bp)
    """
    file_path = normalize_long_path(file_path)
    if not file_path.exists():
        return False, f"File does not exist: {file_path}", 0, 0

    if file_path.stat().st_size == 0:
        return False, "File is completely empty (0 bytes).", 0, 0

    seq_count = 0
    total_bp = 0
    first_char_checked = False
    in_header = False
    has_seq_for_curr_header = False

    try:
        with open_fasta_stream(file_path) as f:
            for line_idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue

                if not first_char_checked:
                    first_char_checked = True
                    if not line.startswith(">"):
                        return False, f"Invalid FASTA format: First non-empty line does not start with '>' (line 1: {line[:40]!r})", 0, 0

                if line.startswith(">"):
                    if in_header and not has_seq_for_curr_header:
                        return False, f"Invalid FASTA format: Header followed immediately by another header without sequence at line {line_idx + 1}.", 0, 0
                    seq_count += 1
                    in_header = True
                    has_seq_for_curr_header = False
                    if progress_callback and seq_count % 100 == 0:
                        progress_callback(f"Scanned {seq_count} reference contigs...")
                else:
                    in_header = False
                    has_seq_for_curr_header = True
                    total_bp += len(line)

            if in_header and not has_seq_for_curr_header:
                return False, "Invalid FASTA format: Final header has no associated sequence content.", 0, 0

        if seq_count == 0:
            return False, "No FASTA records found in reference file.", 0, 0

        return True, f"Valid FASTA reference: {seq_count} contigs, {total_bp:,} total bp.", seq_count, total_bp

    except Exception as e:
        return False, f"Error reading reference FASTA: {e}", 0, 0


class ReferenceGenomeManager:
    """Manages registered reference genomes, guided downloads, and catalog persistence."""

    def __init__(self, storage_dir: Optional[Path] = None):
        self.storage_dir = normalize_long_path(storage_dir or get_reference_genomes_dir())
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.catalog_file = self.storage_dir / "reference_catalog.json"
        self._catalog: Dict[str, ReferenceGenomeMetadata] = {}
        self._load_catalog()

    def _load_catalog(self) -> None:
        if not self.catalog_file.exists():
            return
        try:
            with open(self.catalog_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                for k, v in data.items():
                    self._catalog[k] = ReferenceGenomeMetadata.from_dict(v)
        except Exception as e:
            logger.warning(f"Could not load reference catalog: {e}")

    def _save_catalog(self) -> None:
        try:
            data = {k: v.to_dict() for k, v in self._catalog.items()}
            with open(self.catalog_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save reference catalog: {e}")

    def get_all_references(self) -> List[ReferenceGenomeMetadata]:
        return list(self._catalog.values())

    def get_reference_by_name(self, name: str) -> Optional[ReferenceGenomeMetadata]:
        return self._catalog.get(name)

    def register_local_genome(
        self,
        file_path: Path,
        name: str,
        accession: str = "GRCh38",
        release: str = "GRCh38.p14",
        source: str = "Local File",
        scope: str = "Primary Assembly",
        provider: str = "Local",
        is_interval_limited: bool = False,
        acquisition_mode: str = "LOCAL_REFERENCE",
        ucsc_assembly_id: str = "hg38",
        compute_checksum: bool = True,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
    ) -> ReferenceGenomeMetadata:
        """Validates and registers an existing local FASTA reference."""
        file_path = normalize_long_path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"Reference file does not exist: {file_path}")

        if progress_callback:
            progress_callback(10.0, "Validating FASTA format and contig count...")

        is_valid, msg, seq_count, total_bp = validate_fasta_format(file_path)
        if not is_valid:
            raise ValueError(f"Reference validation failed: {msg}")

        sha256 = ""
        if compute_checksum:
            if progress_callback:
                progress_callback(30.0, "Computing SHA-256 checksum for audit trail...")
            def _sub_cb(pct: float):
                if progress_callback:
                    progress_callback(30.0 + (pct * 0.65), f"Computing SHA-256 ({pct:.1f}%)...")

            sha256 = compute_file_sha256(file_path, progress_callback=_sub_cb, is_cancelled=is_cancelled)

        compressed = is_gzip_file(file_path)
        meta = ReferenceGenomeMetadata(
            name=name,
            accession=accession,
            release=release,
            source=source,
            scope=scope,
            file_path=str(file_path),
            file_size_bytes=file_path.stat().st_size,
            sha256=sha256,
            sequence_count=seq_count,
            total_bp=total_bp,
            indexed_date="",
            indexing_engine="",
            index_path="",
            index_checksum="",
            is_compressed=compressed,
            provider=provider,
            is_interval_limited=is_interval_limited,
            acquisition_mode=acquisition_mode,
            ucsc_assembly_id=ucsc_assembly_id,
        )

        self._catalog[name] = meta
        self._save_catalog()

        if progress_callback:
            progress_callback(100.0, f"Registered reference '{name}' ({seq_count} contigs, {total_bp:,} bp).")

        return meta

    def download_ncbi_grch38(
        self,
        dest_filename: str = "GRCh38_p14_genomic.fna.gz",
        name: str = "Human GRCh38.p14 Primary Assembly",
        url: str = NCBI_GRCH38_REFSEQ_PRIMARY_URL,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
    ) -> ReferenceGenomeMetadata:
        """Performs a guided, resumable/streamed download of GRCh38 from NCBI."""
        dest_path = normalize_long_path(self.storage_dir / dest_filename)
        temp_dest = normalize_long_path(self.storage_dir / (dest_filename + ".part"))

        if progress_callback:
            progress_callback(0.0, f"Connecting to NCBI RefSeq: {url}...")

        req = urllib.request.Request(
            url,
            headers={"User-Agent": "GeneTool-Workstation/1.2 (Bioinformatics Specificity Screening; contact: genetool@local)"}
        )

        with urllib.request.urlopen(req, timeout=60) as response:
            content_length = response.headers.get("Content-Length")
            total_bytes = int(content_length) if content_length else 0

            downloaded = 0
            chunk_size = 1024 * 1024  # 1 MB

            with open(temp_dest, "wb") as out_f:
                while True:
                    if is_cancelled and is_cancelled():
                        if temp_dest.exists():
                            temp_dest.unlink()
                        raise InterruptedError("Download cancelled by user.")

                    chunk = response.read(chunk_size)
                    if not chunk:
                        break

                    out_f.write(chunk)
                    downloaded += len(chunk)

                    if progress_callback:
                        if total_bytes > 0:
                            pct = min(99.0, (downloaded / total_bytes) * 100.0)
                            progress_callback(
                                pct,
                                f"Downloaded {downloaded / (1024*1024):.1f} MB / {total_bytes / (1024*1024):.1f} MB ({pct:.1f}%)"
                            )
                        else:
                            progress_callback(50.0, f"Downloaded {downloaded / (1024*1024):.1f} MB...")

        # Atomically move temp to target
        if dest_path.exists():
            dest_path.unlink()
        temp_dest.rename(dest_path)

        if progress_callback:
            progress_callback(99.0, "Download finished. Validating and registering reference...")

        return self.register_local_genome(
            file_path=dest_path,
            name=name,
            accession=NCBI_GRCH38_PRIMARY_ASSEMBLY_ACCESSION,
            release=NCBI_GRCH38_RELEASE,
            source="NCBI RefSeq",
            scope="Primary Assembly",
            provider="NCBI",
            is_interval_limited=False,
            acquisition_mode="LOCAL_REFERENCE",
            compute_checksum=True,
            progress_callback=progress_callback,
            is_cancelled=is_cancelled,
        )

    def download_ucsc_hg38(
        self,
        dest_filename: str = "hg38_ucsc_genomic.fa.gz",
        name: str = "Human UCSC hg38 Full Genome (BigZips)",
        url: str = UCSC_HG38_BIGZIPS_URL,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
    ) -> ReferenceGenomeMetadata:
        """Performs a bulk download of the complete UCSC hg38 reference assembly."""
        dest_path = normalize_long_path(self.storage_dir / dest_filename)
        temp_dest = normalize_long_path(self.storage_dir / (dest_filename + ".part"))

        if progress_callback:
            progress_callback(0.0, f"Connecting to UCSC BigZips: {url}...")

        req = urllib.request.Request(
            url,
            headers={"User-Agent": "GeneTool-Workstation/1.2 (Bioinformatics Specificity Screening; contact: genetool@local)"}
        )

        with urllib.request.urlopen(req, timeout=60) as response:
            content_length = response.headers.get("Content-Length")
            total_bytes = int(content_length) if content_length else 0

            downloaded = 0
            chunk_size = 1024 * 1024  # 1 MB

            with open(temp_dest, "wb") as out_f:
                while True:
                    if is_cancelled and is_cancelled():
                        if temp_dest.exists():
                            temp_dest.unlink()
                        raise InterruptedError("Download cancelled by user.")

                    chunk = response.read(chunk_size)
                    if not chunk:
                        break

                    out_f.write(chunk)
                    downloaded += len(chunk)

                    if progress_callback:
                        if total_bytes > 0:
                            pct = min(99.0, (downloaded / total_bytes) * 100.0)
                            progress_callback(
                                pct,
                                f"Downloaded {downloaded / (1024*1024):.1f} MB / {total_bytes / (1024*1024):.1f} MB ({pct:.1f}%)"
                            )
                        else:
                            progress_callback(50.0, f"Downloaded {downloaded / (1024*1024):.1f} MB...")

        if dest_path.exists():
            dest_path.unlink()
        temp_dest.rename(dest_path)

        return self.register_local_genome(
            file_path=dest_path,
            name=name,
            accession=UCSC_HG38_ASSEMBLY_ACCESSION,
            release=UCSC_HG38_RELEASE,
            source="UCSC Genome Browser",
            scope="Complete Assembly",
            provider="UCSC",
            is_interval_limited=False,
            acquisition_mode="LOCAL_REFERENCE",
            ucsc_assembly_id="hg38",
            compute_checksum=True,
            progress_callback=progress_callback,
            is_cancelled=is_cancelled,
        )

    def create_ucsc_interval_reference(
        self,
        intervals: List[Tuple[str, int, int, str]],  # List of (chrom, start, end, label)
        name: str = "UCSC hg38 Target Intervals",
        genome: str = "hg38",
        provider: Optional[Any] = None,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
    ) -> ReferenceGenomeMetadata:
        """Retrieves specific genomic intervals via UCSC REST API and creates a registered interval-limited reference.

        Args:
            intervals: List of (chrom, start_0based, end_0based, label)
            name: Descriptive reference name
            genome: UCSC genome assembly (default 'hg38')
            provider: Optional pre-configured UcscGenomeProvider instance

        Note: Results from this mode are explicitly marked as interval-limited and NOT genome-wide.
        """
        from genetool.providers.ucsc import UcscGenomeProvider

        if not intervals:
            raise ValueError("No intervals provided for UCSC-assisted reference creation.")

        if len(intervals) > 200:
            raise ValueError(
                f"Too many intervals requested ({len(intervals)}). To screen against a complete reference, "
                "download the full genome instead of making hundreds of API calls."
            )

        provider = provider or UcscGenomeProvider(default_genome=genome)
        dest_filename = f"ucsc_intervals_{genome}_{int(time.time())}.fasta"
        dest_path = normalize_long_path(self.storage_dir / dest_filename)

        total_int = len(intervals)
        fasta_records = []

        for idx, (chrom, st, en, label) in enumerate(intervals):
            if is_cancelled and is_cancelled():
                raise InterruptedError("Interval retrieval cancelled by user.")

            if en - st > 500000:
                raise ValueError(
                    f"Interval {chrom}:{st}-{en} is too large ({en - st:,} bp). "
                    "UCSC API is designed for locus intervals (<500 kb). Use bulk genome download for large regions."
                )

            res = provider.get_sequence(chrom=chrom, start=st, end=en, genome=genome)
            if not res.success:
                raise RuntimeError(f"Failed to retrieve {chrom}:{st}-{en} from UCSC: {res.error}")

            header = f">{chrom}:{st}-{en}|{genome}|{label}|UCSC_REST_API"
            fasta_records.append(f"{header}\n{res.sequence}\n")

            if progress_callback:
                pct = ((idx + 1) / total_int) * 90.0
                progress_callback(pct, f"Fetched interval {idx+1}/{total_int}: {chrom}:{st}-{en} ({label})...")

        with open(dest_path, "w", encoding="utf-8") as f_out:
            f_out.writelines(fasta_records)

        return self.register_local_genome(
            file_path=dest_path,
            name=name,
            accession=genome,
            release=genome,
            source="UCSC Genome Browser REST API",
            scope="Target Intervals Only (Interval-Limited)",
            provider="UCSC",
            is_interval_limited=True,
            acquisition_mode="UCSC_ASSISTED_INTERVAL",
            ucsc_assembly_id=genome,
            compute_checksum=True,
            progress_callback=progress_callback,
            is_cancelled=is_cancelled,
        )

    def verify_reference_integrity(self, meta: ReferenceGenomeMetadata) -> Tuple[bool, str]:
        """Checks if reference file exists and has unaltered SHA-256."""
        path = normalize_long_path(meta.file_path)
        if not path.exists():
            return False, f"Reference file missing on disk: {path}"

        if not meta.sha256:
            return True, "Reference exists on disk (no stored checksum)."

        current_sha = compute_file_sha256(path)
        if current_sha.lower() != meta.sha256.lower():
            return False, (
                f"Checksum mismatch for '{meta.name}'! "
                f"Expected {meta.sha256[:16]}..., found {current_sha[:16]}... "
                "The file has been modified or corrupted."
            )

        return True, "Reference integrity verified (SHA-256 match)."
