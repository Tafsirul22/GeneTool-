"""Project bundle manager (.gtproj archive or project folder) with Zip Slip defense."""

from __future__ import annotations
import json
import os
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from genetool.core.models import SequenceRecord
from genetool.storage.db import DatabaseManager
from genetool.storage.paths import normalize_long_path
from genetool.storage.raw_store import RawRecordStore

CURRENT_FORMAT_VERSION = 1
APP_VERSION = "1.0.0"


class ZipSlipError(Exception):
    pass


class NewerVersionError(Exception):
    pass


class Project:
    """Represents an active GeneTool workspace project."""

    def __init__(self, project_dir: Path):
        self.project_dir = normalize_long_path(project_dir)
        self.db_path = self.project_dir / "project.sqlite"
        self.raw_dir = self.project_dir / "raw"
        self.derived_dir = self.project_dir / "derived"
        self.reports_dir = self.project_dir / "reports"
        self.logs_dir = self.project_dir / "logs"
        self.manifest_path = self.project_dir / "manifest.json"

        # Create subdirectories
        for d in [self.raw_dir, self.derived_dir, self.reports_dir, self.logs_dir]:
            d.mkdir(parents=True, exist_ok=True)

        self.db = DatabaseManager(self.db_path)
        self.raw_store = RawRecordStore(self.raw_dir)
        self._ensure_manifest()

    def _ensure_manifest(self) -> None:
        if not self.manifest_path.exists():
            manifest = {
                "format_version": CURRENT_FORMAT_VERSION,
                "app_version": APP_VERSION,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "name": self.project_dir.name
            }
            self.manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        else:
            self.check_version()

    def check_version(self) -> Dict[str, Any]:
        """Reads manifest and warns/errors if project was created with a newer format version."""
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            fmt = data.get("format_version", 1)
            if fmt > CURRENT_FORMAT_VERSION:
                raise NewerVersionError(
                    f"Project was created by a newer version of GeneTool (format {fmt} > supported {CURRENT_FORMAT_VERSION}). "
                    "Opening this project may cause data loss or incompatibility."
                )
            return data
        except json.JSONDecodeError:
            return {"format_version": 1, "app_version": "unknown"}

    def update_manifest(self) -> None:
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except Exception:
            data = {"format_version": CURRENT_FORMAT_VERSION, "app_version": APP_VERSION}

        data["updated_at"] = datetime.now(timezone.utc).isoformat()
        records = self.db.list_records(limit=100000)
        data["record_count"] = len(records)
        self.manifest_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    @classmethod
    def create_new(cls, directory: Path, name: str) -> Project:
        proj_dir = directory / name
        proj_dir.mkdir(parents=True, exist_ok=True)
        return cls(proj_dir)

    @classmethod
    def open_from_directory(cls, directory: Path) -> Project:
        return cls(directory)

    @classmethod
    def open_from_gtproj(cls, bundle_path: Path, target_extract_dir: Optional[Path] = None) -> Project:
        """Extracts and opens a .gtproj bundle with strict Zip Slip validation."""
        bundle_path = Path(bundle_path)
        if not bundle_path.exists():
            raise FileNotFoundError(f"Bundle file not found: {bundle_path}")

        if target_extract_dir is None:
            target_extract_dir = bundle_path.parent / bundle_path.stem

        target_extract_dir = normalize_long_path(target_extract_dir)
        target_extract_dir.mkdir(parents=True, exist_ok=True)

        target_root = target_extract_dir.resolve()

        with zipfile.ZipFile(bundle_path, "r") as zf:
            # Defend against Zip Slip
            for member in zf.infolist():
                member_path = (target_root / member.filename).resolve()
                try:
                    member_path.relative_to(target_root)
                except ValueError:
                    raise ZipSlipError(
                        f"Zip Slip security breach detected! Archive contains file '{member.filename}' "
                        f"attempting path traversal outside target directory {target_root}"
                    )
            zf.extractall(target_extract_dir)

        proj = cls(target_extract_dir)
        proj.check_version()
        return proj

    def export_as_gtproj(self, output_path: Path) -> Path:
        """Packages the project folder into a standalone .gtproj zip archive."""
        self.update_manifest()
        output_path = Path(output_path)
        if not output_path.name.lower().endswith(".gtproj"):
            output_path = output_path.with_suffix(".gtproj")

        temp_zip = output_path.with_suffix(".tmp.zip")
        with zipfile.ZipFile(temp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(self.project_dir):
                for f in files:
                    full_p = Path(root) / f
                    # Skip temporary files
                    if f.endswith(".tmp") or f.endswith("-journal") or f.endswith("-wal") or f.endswith("-shm"):
                        continue
                    arcname = full_p.relative_to(self.project_dir)
                    zf.write(full_p, arcname)

        if output_path.exists():
            output_path.unlink()
        temp_zip.replace(output_path)
        return output_path
