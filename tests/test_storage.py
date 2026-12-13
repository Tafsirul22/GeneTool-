"""Unit tests for SQLite storage, raw store, and project bundles."""

import io
import tempfile
import zipfile
from pathlib import Path
import pytest
from genetool.core.models import LocationSpan, MoleculeType, SequenceRecord
from genetool.storage.db import DatabaseManager
from genetool.storage.library import LibraryManager
from genetool.storage.project import NewerVersionError, Project, ZipSlipError
from genetool.storage.raw_store import RawRecordStore


class TestStorage:

    def test_sqlite_wal_mode_and_crud(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_p = Path(tmp_dir) / "test.sqlite"
            db = DatabaseManager(db_p)

            # Check journal mode
            with db._connection() as conn:
                cur = conn.cursor()
                cur.execute("PRAGMA journal_mode")
                mode = cur.fetchone()[0]
                assert mode.lower() == "wal"

            # Create and save a record
            rec = SequenceRecord(
                id="TEST_REC_1",
                accession="TEST_REC_1",
                version="1",
                accession_version="TEST_REC_1.1",
                molecule_type=MoleculeType.DNA,
                sequence="ATGCTAGCTA",
                length=10,
                source_database="ncbi",
                checksum_sha256="abc123hash"
            )
            db.save_record(rec)

            fetched = db.get_record("TEST_REC_1.1")
            assert fetched is not None
            assert fetched.sequence == "ATGCTAGCTA"
            assert fetched.length == 10

    def test_raw_store_immutable_hash(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            store = RawRecordStore(Path(tmp_dir))
            data = b">test\nATGCTAGCTA\n"
            saved_p, sha256 = store.store_raw("test.fasta", data)
            assert saved_p.exists()
            assert store.verify_integrity("test.fasta", sha256)

            # Re-read
            r_data, r_hash = store.read_raw("test.fasta")
            assert r_data == data
            assert r_hash == sha256

    def test_zip_slip_defense(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            zip_p = Path(tmp_dir) / "evil.gtproj"
            # Create a zip containing a traversal path (e.g. ../evil.txt)
            with zipfile.ZipFile(zip_p, "w") as zf:
                zf.writestr("../evil.txt", "malicious payload")

            extract_target = Path(tmp_dir) / "extracted"
            with pytest.raises(ZipSlipError):
                Project.open_from_gtproj(zip_p, extract_target)

    def test_newer_version_project_warning(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            proj_dir = Path(tmp_dir) / "FutureProj"
            proj_dir.mkdir()
            manifest_p = proj_dir / "manifest.json"
            manifest_p.write_text('{"format_version": 999, "app_version": "99.0"}')
            (proj_dir / "raw").mkdir()
            (proj_dir / "derived").mkdir()
            (proj_dir / "reports").mkdir()
            (proj_dir / "logs").mkdir()

            with pytest.raises(NewerVersionError):
                Project(proj_dir)

    def test_safe_delete_preview(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            lib = LibraryManager(Path(tmp_dir))
            rec = SequenceRecord(
                id="DEL_REC_1",
                accession="DEL_REC_1",
                version="1",
                accession_version="DEL_REC_1.1",
                molecule_type=MoleculeType.DNA,
                sequence="ATGCTAGCTA",
                length=10,
                source_database="local"
            )
            lib.add_record(rec)

            preview = lib.db.preview_delete("DEL_REC_1")
            assert preview["exists"] is True
            assert preview["record_id"] == "DEL_REC_1"

            del_res = lib.safe_delete("DEL_REC_1")
            assert del_res["deleted"] is True
            assert lib.get_record("DEL_REC_1") is None
