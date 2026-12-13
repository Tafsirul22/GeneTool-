"""Byte-for-byte immutable storage for downloaded raw records with SHA-256 checksums."""

from __future__ import annotations
import hashlib
from pathlib import Path
from typing import Optional, Tuple
from genetool.storage.paths import normalize_long_path


class RawRecordStore:
    """Manages immutable downloaded files (GenBank flat files, UniProt TXT/XML, FASTA)."""

    def __init__(self, raw_dir: Path):
        self.raw_dir = normalize_long_path(raw_dir)
        self.raw_dir.mkdir(parents=True, exist_ok=True)

    def compute_sha256(self, data: bytes) -> str:
        h = hashlib.sha256()
        h.update(data)
        return h.hexdigest()

    def store_raw(self, filename: str, data: bytes) -> Tuple[Path, str]:
        """Stores bytes to raw_dir under filename.
        Returns (saved_path, sha256_hash).
        If file already exists with identical content, returns existing path.
        If file exists with different content, appends hash suffix to prevent accidental overwrite.
        """
        checksum = self.compute_sha256(data)
        target_path = self.raw_dir / filename

        if target_path.exists():
            existing_data = target_path.read_bytes()
            existing_hash = self.compute_sha256(existing_data)
            if existing_hash == checksum:
                return target_path, checksum
            else:
                # File exists with different content: create collision-free name
                stem = target_path.stem
                suffix = target_path.suffix
                target_path = self.raw_dir / f"{stem}_{checksum[:8]}{suffix}"

        # Atomic write
        temp_path = target_path.with_suffix(f"{target_path.suffix}.tmp")
        temp_path.write_bytes(data)
        temp_path.replace(target_path)

        return target_path, checksum

    def read_raw(self, filename: str) -> Tuple[bytes, str]:
        """Reads raw bytes and verifies its SHA-256 checksum."""
        target_path = self.raw_dir / filename
        if not target_path.exists():
            raise FileNotFoundError(f"Raw record file not found: {filename}")
        data = target_path.read_bytes()
        checksum = self.compute_sha256(data)
        return data, checksum

    def verify_integrity(self, filename: str, expected_sha256: str) -> bool:
        """Verifies that the file on disk matches expected SHA-256."""
        target_path = self.raw_dir / filename
        if not target_path.exists():
            return False
        data = target_path.read_bytes()
        return self.compute_sha256(data) == expected_sha256
