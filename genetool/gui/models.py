"""Qt table and list models for JobItems, Library records, Features, and ORFs."""

from __future__ import annotations
from typing import Any, List, Optional
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QBrush, QColor
from genetool.core.models import Feature, JobItem, LocationSpan, SequenceRecord
from genetool.core.orf import PredictedOrf
from genetool.gui.theme import get_status_color


class JobItemTableModel(QAbstractTableModel):
    """Table model for Sequence Fetcher progress and results."""

    COLUMNS = [
        "Input Accession",
        "Resolved Acc.Ver",
        "Database",
        "Organism",
        "Description",
        "Molecule",
        "Length",
        "Status",
        "Error / Notes",
        "Source",
        "Retrieved At"
    ]

    def __init__(self, items: Optional[List[JobItem]] = None):
        super().__init__()
        self.items: List[JobItem] = items or []

    def set_items(self, items: List[JobItem]) -> None:
        self.beginResetModel()
        self.items = items
        self.endResetModel()

    def update_item(self, row: int, item: JobItem) -> None:
        if 0 <= row < len(self.items):
            self.items[row] = item
            top_left = self.index(row, 0)
            bottom_right = self.index(row, len(self.COLUMNS) - 1)
            self.dataChanged.emit(top_left, bottom_right)

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self.items)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self.COLUMNS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.COLUMNS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or not (0 <= index.row() < len(self.items)):
            return None

        item = self.items[index.row()]
        col = index.column()

        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return item.input_text
            elif col == 1:
                return item.resolved_accession_version or "-"
            elif col == 2:
                return (item.database or "-").upper()
            elif col == 3:
                return item.organism or "-"
            elif col == 4:
                return item.description or "-"
            elif col == 5:
                return item.molecule_type.value if item.molecule_type else "-"
            elif col == 6:
                return f"{item.length:,}" if item.length is not None else "-"
            elif col == 7:
                return item.status.value.upper()
            elif col == 8:
                if item.error_details:
                    err = f"[{item.error_code.value}] " if item.error_code else ""
                    return f"{err}{item.error_details}"
                return ""
            elif col == 9:
                return item.source.capitalize()
            elif col == 10:
                return item.retrieved_at.strftime("%Y-%m-%d %H:%M:%S") if item.retrieved_at else "-"

        elif role == Qt.ItemDataRole.ForegroundRole:
            if col == 7:
                color_hex = get_status_color(item.status.value)
                return QBrush(QColor(color_hex))

        elif role == Qt.ItemDataRole.TextAlignmentRole:
            if col in (2, 5, 6, 7, 9):
                return int(Qt.AlignmentFlag.AlignCenter)

        elif role == Qt.ItemDataRole.ToolTipRole:
            if col == 0:
                return f"Input Accession: {item.input_text}"
            elif col == 1:
                return f"Resolved Accession.Version: {item.resolved_accession_version or 'Pending'}"
            elif col == 2:
                return f"Source Database: {item.database or 'Auto'}"
            elif col == 3:
                return f"Organism: {item.organism or 'Unknown'}"
            elif col == 4:
                return f"Description: {item.description or 'No description'}"
            elif col == 5:
                return f"Molecule Type: {item.molecule_type.value if item.molecule_type else 'Unknown'}"
            elif col == 6:
                return f"Sequence Length: {item.length:,} bp/aa" if item.length is not None else "Length: Pending"
            elif col == 7:
                return f"Status: {item.status.value}"
            elif col == 8:
                if item.error_details:
                    err = f"[{item.error_code.value}] " if item.error_code else ""
                    return f"{err}{item.error_details}"
                return "No errors / OK"
            elif col == 9:
                return f"Source Origin: {item.source}"
            elif col == 10:
                return f"Retrieved Timestamp: {item.retrieved_at.strftime('%Y-%m-%d %H:%M:%S UTC') if item.retrieved_at else 'Pending'}"

        return None


class LibraryTableModel(QAbstractTableModel):
    """Table model for stored library records."""

    COLUMNS = [
        "Accession.Version",
        "Molecule",
        "Topology",
        "Length (bp/aa)",
        "Organism",
        "Description",
        "Database",
        "Checksum (SHA-256)",
        "Retrieved At"
    ]

    def __init__(self, records: Optional[List[SequenceRecord]] = None):
        super().__init__()
        self.records: List[SequenceRecord] = records or []

    def set_records(self, records: List[SequenceRecord]) -> None:
        self.beginResetModel()
        self.records = records
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self.records)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self.COLUMNS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.COLUMNS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or not (0 <= index.row() < len(self.records)):
            return None

        rec = self.records[index.row()]
        col = index.column()

        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return rec.accession_version
            elif col == 1:
                return rec.molecule_type.value
            elif col == 2:
                return rec.topology.capitalize()
            elif col == 3:
                return f"{rec.length:,}"
            elif col == 4:
                return rec.organism
            elif col == 5:
                return rec.description
            elif col == 6:
                return rec.source_database.upper()
            elif col == 7:
                return rec.checksum_sha256[:12] + "..." if rec.checksum_sha256 else "-"
            elif col == 8:
                return rec.retrieved_at.strftime("%Y-%m-%d %H:%M") if rec.retrieved_at else "-"

        elif role == Qt.ItemDataRole.TextAlignmentRole:
            if col in (1, 2, 3):
                return int(Qt.AlignmentFlag.AlignCenter)

        return None


class FeatureTableModel(QAbstractTableModel):
    """Table model for record features."""

    COLUMNS = [
        "Feature ID",
        "Type",
        "Gene / Locus",
        "Product",
        "Protein ID",
        "Location (1-based)",
        "Codon Start",
        "Table"
    ]

    def __init__(self, features: Optional[List[Feature]] = None):
        super().__init__()
        self.features: List[Feature] = features or []

    def set_features(self, features: List[Feature]) -> None:
        self.beginResetModel()
        self.features = features
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self.features)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self.COLUMNS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.COLUMNS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or not (0 <= index.row() < len(self.features)):
            return None

        feat = self.features[index.row()]
        col = index.column()

        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return feat.id
            elif col == 1:
                return feat.feature_type
            elif col == 2:
                return feat.gene_name or "-"
            elif col == 3:
                return feat.product or "-"
            elif col == 4:
                return feat.protein_id or "-"
            elif col == 5:
                return feat.location.to_1based_string()
            elif col == 6:
                return str(feat.codon_start) if feat.feature_type == "CDS" else "-"
            elif col == 7:
                return str(feat.transl_table) if feat.feature_type == "CDS" else "-"

        return None
