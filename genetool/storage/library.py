"""Global library manager with refresh checks, safe deletion, and integrity verification."""

from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional
from genetool.core.models import SequenceRecord
from genetool.storage.db import DatabaseManager
from genetool.storage.paths import get_global_library_dir
from genetool.storage.raw_store import RawRecordStore


@dataclass
class RefreshCheckResult:
    accession: str
    current_version: str
    remote_version: Optional[str]
    status: str  # "UNCHANGED", "NEW_VERSION", "RETIRED", "ERROR"
    details: str


@dataclass
class IntegrityReport:
    total_records: int
    valid_records: int
    missing_files: List[str]
    checksum_mismatches: List[str]

    @property
    def is_intact(self) -> bool:
        return len(self.missing_files) == 0 and len(self.checksum_mismatches) == 0


class LibraryManager:
    """Manages the persistent offline library."""

    def __init__(self, library_dir: Optional[Path] = None):
        self.library_dir = library_dir or get_global_library_dir()
        self.library_dir.mkdir(parents=True, exist_ok=True)
        self.db = DatabaseManager(self.library_dir / "library.sqlite")
        self.raw_store = RawRecordStore(self.library_dir / "raw")

    def add_record(self, record: SequenceRecord, raw_bytes: Optional[bytes] = None) -> None:
        """Stores a record into the library. If raw_bytes provided, stores immutably."""
        if raw_bytes:
            filename = record.raw_filename or f"{record.accession_version}.txt"
            path, checksum = self.raw_store.store_raw(filename, raw_bytes)
            record.raw_filename = filename
            record.checksum_sha256 = checksum

        self.db.save_record(record)

    def get_record(self, record_id: str) -> Optional[SequenceRecord]:
        return self.db.get_record(record_id)

    def search_records(
        self,
        query: Optional[str] = None,
        molecule_type: Optional[str] = None,
        limit: int = 1000
    ) -> List[SequenceRecord]:
        return self.db.list_records(query=query, molecule_type=molecule_type, limit=limit)

    def check_integrity(self) -> IntegrityReport:
        """Verifies that all stored records have raw files present with matching SHA-256."""
        records = self.db.list_records(limit=100000)
        missing: List[str] = []
        mismatches: List[str] = []
        valid_cnt = 0

        for r in records:
            if not r.raw_filename:
                continue
            raw_path = self.raw_store.raw_dir / r.raw_filename
            if not raw_path.exists():
                missing.append(f"{r.accession_version} (file: {r.raw_filename})")
                continue

            disk_hash = self.raw_store.compute_sha256(raw_path.read_bytes())
            if r.checksum_sha256 and disk_hash != r.checksum_sha256:
                mismatches.append(
                    f"{r.accession_version} (expected: {r.checksum_sha256[:8]}, found: {disk_hash[:8]})"
                )
            else:
                valid_cnt += 1

        return IntegrityReport(
            total_records=len(records),
            valid_records=valid_cnt,
            missing_files=missing,
            checksum_mismatches=mismatches
        )

    def safe_delete(self, record_id: str) -> Dict[str, Any]:
        """Safely deletes record from library with preview information."""
        preview = self.db.preview_delete(record_id)
        if not preview.get("exists", False):
            return {"deleted": False, "reason": "Record not found"}

        # Perform deletion
        success = self.db.delete_record(record_id)
        return {
            "deleted": success,
            "preview": preview
        }
