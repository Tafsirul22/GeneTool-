"""SQLite database interface with WAL mode, foreign keys, schema migrations, and transaction management."""

from __future__ import annotations
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional
from genetool.core.models import (
    DerivationRecord,
    Feature,
    JobItem,
    JobStatus,
    LocationSpan,
    MoleculeType,
    SequenceRecord,
)

SCHEMA_VERSION = 1

CREATE_TABLES_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS records (
    id TEXT PRIMARY KEY,
    accession TEXT NOT NULL,
    version TEXT,
    accession_version TEXT NOT NULL,
    molecule_type TEXT NOT NULL,
    topology TEXT NOT NULL DEFAULT 'linear',
    organism TEXT,
    taxon_id TEXT,
    description TEXT,
    sequence TEXT NOT NULL,
    length INTEGER NOT NULL,
    source_database TEXT NOT NULL,
    is_predicted INTEGER NOT NULL DEFAULT 0,
    checksum_sha256 TEXT NOT NULL,
    retrieved_at TEXT,
    raw_filename TEXT,
    metadata_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_records_accession ON records(accession);
CREATE INDEX IF NOT EXISTS idx_records_acc_ver ON records(accession_version);
CREATE INDEX IF NOT EXISTS idx_records_mol_type ON records(molecule_type);

CREATE TABLE IF NOT EXISTS features (
    id TEXT PRIMARY KEY,
    record_id TEXT NOT NULL,
    feature_type TEXT NOT NULL,
    location_json TEXT NOT NULL,
    qualifiers_json TEXT NOT NULL,
    FOREIGN KEY(record_id) REFERENCES records(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_features_record ON features(record_id);
CREATE INDEX IF NOT EXISTS idx_features_type ON features(feature_type);

CREATE TABLE IF NOT EXISTS derivations (
    id TEXT PRIMARY KEY,
    source_record_id TEXT NOT NULL,
    derivation_type TEXT NOT NULL,
    feature_id TEXT,
    settings_json TEXT,
    output_sequence TEXT NOT NULL,
    is_predicted INTEGER NOT NULL DEFAULT 0,
    warnings_json TEXT,
    validation_status TEXT NOT NULL DEFAULT 'VALID',
    reference_comparison_json TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(source_record_id) REFERENCES records(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_derivations_source ON derivations(source_record_id);

CREATE TABLE IF NOT EXISTS record_links (
    id TEXT PRIMARY KEY,
    source_record_id TEXT NOT NULL,
    target_record_id TEXT NOT NULL,
    link_type TEXT NOT NULL,
    FOREIGN KEY(source_record_id) REFERENCES records(id) ON DELETE CASCADE,
    FOREIGN KEY(target_record_id) REFERENCES records(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS datasets (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dataset_members (
    dataset_id TEXT NOT NULL,
    record_id TEXT NOT NULL,
    added_at TEXT NOT NULL,
    PRIMARY KEY(dataset_id, record_id),
    FOREIGN KEY(dataset_id) REFERENCES datasets(id) ON DELETE CASCADE,
    FOREIGN KEY(record_id) REFERENCES records(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    finished_at TEXT,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS job_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload_json TEXT,
    FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


class DatabaseManager:
    """Encapsulates SQLite access for a project or global library."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._init_db()

    @contextmanager
    def _connection(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connection() as conn:
            conn.executescript(CREATE_TABLES_SQL)
            cur = conn.cursor()
            cur.execute("SELECT MAX(version) FROM schema_version")
            row = cur.fetchone()
            current_ver = row[0] if row and row[0] is not None else 0
            if current_ver < SCHEMA_VERSION:
                cur.execute(
                    "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
                    (SCHEMA_VERSION, datetime.now(timezone.utc).isoformat())
                )
                conn.commit()

    def close(self) -> None:
        """Explicit close hook."""
        pass

    # Record operations
    def save_record(self, record: SequenceRecord) -> None:
        with self._connection() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT OR REPLACE INTO records (
                    id, accession, version, accession_version, molecule_type,
                    topology, organism, taxon_id, description, sequence,
                    length, source_database, is_predicted, checksum_sha256,
                    retrieved_at, raw_filename, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.id,
                    record.accession,
                    record.version,
                    record.accession_version,
                    record.molecule_type.value,
                    record.topology,
                    record.organism,
                    record.taxon_id,
                    record.description,
                    record.sequence,
                    record.length,
                    record.source_database,
                    1 if record.is_predicted else 0,
                    record.checksum_sha256,
                    record.retrieved_at.isoformat() if record.retrieved_at else None,
                    record.raw_filename,
                    json.dumps(record.metadata, default=str)
                )
            )

            cur.execute("DELETE FROM features WHERE record_id = ?", (record.id,))
            for f_idx, f in enumerate(record.features):
                feat_db_id = f.id if f.id.startswith(record.id) else f"{record.id}_{f.id}_{f_idx}"
                cur.execute(
                    """
                    INSERT OR REPLACE INTO features (id, record_id, feature_type, location_json, qualifiers_json)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        feat_db_id,
                        record.id,
                        f.feature_type,
                        f.location.model_dump_json(),
                        json.dumps(f.qualifiers, default=str)
                    )
                )
            conn.commit()

    def get_record(self, record_id: str) -> Optional[SequenceRecord]:
        with self._connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM records WHERE id = ? OR accession_version = ? OR accession = ?", (record_id, record_id, record_id))
            row = cur.fetchone()
            if not row:
                return None
            return self._row_to_record(conn, row)

    def list_records(
        self,
        query: Optional[str] = None,
        molecule_type: Optional[str] = None,
        limit: int = 1000
    ) -> List[SequenceRecord]:
        with self._connection() as conn:
            cur = conn.cursor()
            sql = "SELECT * FROM records WHERE 1=1"
            params: List[Any] = []
            if query:
                sql += " AND (accession LIKE ? OR accession_version LIKE ? OR organism LIKE ? OR description LIKE ?)"
                q_wild = f"%{query}%"
                params.extend([q_wild, q_wild, q_wild, q_wild])
            if molecule_type and molecule_type != "ALL":
                sql += " AND molecule_type = ?"
                params.append(molecule_type)
            sql += " ORDER BY accession ASC LIMIT ?"
            params.append(limit)

            cur.execute(sql, params)
            rows = cur.fetchall()
            return [self._row_to_record(conn, r) for r in rows]

    def _row_to_record(self, conn: sqlite3.Connection, row: sqlite3.Row) -> SequenceRecord:
        cur = conn.cursor()
        cur.execute("SELECT * FROM features WHERE record_id = ?", (row["id"],))
        feat_rows = cur.fetchall()
        features: List[Feature] = []
        for fr in feat_rows:
            loc_data = json.loads(fr["location_json"])
            if "parts" in loc_data:
                from genetool.core.models import CompoundLocation
                loc = CompoundLocation(**loc_data)
            else:
                loc = LocationSpan(**loc_data)
            features.append(Feature(
                id=fr["id"],
                feature_type=fr["feature_type"],
                location=loc,
                qualifiers=json.loads(fr["qualifiers_json"])
            ))

        retrieved_at = datetime.fromisoformat(row["retrieved_at"]) if row["retrieved_at"] else None

        return SequenceRecord(
            id=row["id"],
            accession=row["accession"],
            version=row["version"],
            accession_version=row["accession_version"],
            molecule_type=MoleculeType(row["molecule_type"]),
            topology=row["topology"],
            organism=row["organism"] or "Unknown",
            taxon_id=row["taxon_id"],
            description=row["description"] or "",
            sequence=row["sequence"],
            length=row["length"],
            features=features,
            source_database=row["source_database"],
            is_predicted=bool(row["is_predicted"]),
            checksum_sha256=row["checksum_sha256"],
            retrieved_at=retrieved_at,
            raw_filename=row["raw_filename"],
            metadata=json.loads(row["metadata_json"]) if row["metadata_json"] else {}
        )

    # Derivations
    def save_derivation(self, derivation: DerivationRecord) -> None:
        with self._connection() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT OR REPLACE INTO derivations (
                    id, source_record_id, derivation_type, feature_id,
                    settings_json, output_sequence, is_predicted, warnings_json,
                    validation_status, reference_comparison_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    derivation.id,
                    derivation.source_record_id,
                    derivation.derivation_type,
                    derivation.feature_id,
                    json.dumps(derivation.settings, default=str),
                    derivation.output_sequence,
                    1 if derivation.is_predicted else 0,
                    json.dumps(derivation.warnings, default=str),
                    derivation.validation_status,
                    json.dumps(derivation.reference_comparison, default=str) if derivation.reference_comparison else None,
                    derivation.created_at.isoformat()
                )
            )
            conn.commit()

    def list_derivations(self, source_record_id: Optional[str] = None) -> List[DerivationRecord]:
        with self._connection() as conn:
            cur = conn.cursor()
            if source_record_id:
                cur.execute("SELECT * FROM derivations WHERE source_record_id = ? ORDER BY created_at DESC", (source_record_id,))
            else:
                cur.execute("SELECT * FROM derivations ORDER BY created_at DESC")
            rows = cur.fetchall()
            results: List[DerivationRecord] = []
            for r in rows:
                results.append(DerivationRecord(
                    id=r["id"],
                    source_record_id=r["source_record_id"],
                    derivation_type=r["derivation_type"],
                    feature_id=r["feature_id"],
                    settings=json.loads(r["settings_json"]) if r["settings_json"] else {},
                    output_sequence=r["output_sequence"],
                    is_predicted=bool(r["is_predicted"]),
                    warnings=json.loads(r["warnings_json"]) if r["warnings_json"] else [],
                    validation_status=r["validation_status"],
                    reference_comparison=json.loads(r["reference_comparison_json"]) if r["reference_comparison_json"] else None,
                    created_at=datetime.fromisoformat(r["created_at"])
                ))
            return results

    # Record links
    def add_link(self, source_id: str, target_id: str, link_type: str) -> None:
        with self._connection() as conn:
            cur = conn.cursor()
            link_id = f"{source_id}_{target_id}_{link_type}"
            cur.execute(
                "INSERT OR REPLACE INTO record_links (id, source_record_id, target_record_id, link_type) VALUES (?, ?, ?, ?)",
                (link_id, source_id, target_id, link_type)
            )
            conn.commit()

    def get_links(self, record_id: str) -> List[Dict[str, str]]:
        with self._connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT * FROM record_links WHERE source_record_id = ? OR target_record_id = ?",
                (record_id, record_id)
            )
            return [dict(r) for r in cur.fetchall()]

    # Settings
    def set_setting(self, key: str, value: Any) -> None:
        with self._connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT OR REPLACE INTO settings (key, value_json, updated_at) VALUES (?, ?, ?)",
                (key, json.dumps(value), datetime.now(timezone.utc).isoformat())
            )
            conn.commit()

    def get_setting(self, key: str, default: Any = None) -> Any:
        with self._connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT value_json FROM settings WHERE key = ?", (key,))
            row = cur.fetchone()
            if row:
                return json.loads(row["value_json"])
            return default

    # Safe delete preview and execution
    def preview_delete(self, record_id: str) -> Dict[str, Any]:
        with self._connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT accession_version FROM records WHERE id = ?", (record_id,))
            rec = cur.fetchone()
            if not rec:
                return {"exists": False}
            cur.execute("SELECT COUNT(*) FROM features WHERE record_id = ?", (record_id,))
            feat_count = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM derivations WHERE source_record_id = ?", (record_id,))
            deriv_count = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM record_links WHERE source_record_id = ? OR target_record_id = ?", (record_id, record_id))
            link_count = cur.fetchone()[0]
            return {
                "exists": True,
                "record_id": record_id,
                "accession_version": rec["accession_version"],
                "features_to_remove": feat_count,
                "derivations_to_remove": deriv_count,
                "links_to_remove": link_count
            }

    def delete_record(self, record_id: str) -> bool:
        with self._connection() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM records WHERE id = ?", (record_id,))
            conn.commit()
            return cur.rowcount > 0
