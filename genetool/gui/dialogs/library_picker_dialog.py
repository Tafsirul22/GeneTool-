"""Reusable Library Record Picker Dialog - opens from any module to select records from the Local Library."""

from __future__ import annotations
from typing import List, Optional
from PySide6.QtCore import Qt, Signal
from genetool.gui.icons import icon, icon_button
from genetool.gui.theme import themed
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFrame,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)
from genetool.services.library_service import LibraryService


class LibraryPickerDialog(QDialog):
    """Modal dialog to pick one or more records from the Local Library."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        title: str = "Select Records from Local Library",
        multi_select: bool = False,
        molecule_type_filter: Optional[str] = None,
    ):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumSize(800, 500)
        self.multi_select = multi_select
        self.molecule_type_filter = molecule_type_filter
        self._selected_record_ids: List[str] = []
        self._svc = LibraryService()
        self._init_ui()
        self._load_records()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 16, 20, 16)

        # Title
        lbl_title = QLabel("Local Library — Select Records")
        themed(lbl_title, "font-size: {TEXT_MD}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
        layout.addWidget(lbl_title)

        # Search bar
        search_row = QHBoxLayout()
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Search by accession, organism, description...")
        self.txt_search.addAction(icon("search", role="muted"), QLineEdit.ActionPosition.LeadingPosition)
        self.txt_search.setMinimumHeight(34)
        self.txt_search.textChanged.connect(self._load_records)
        search_row.addWidget(self.txt_search, stretch=3)

        self.combo_type = QComboBox()
        self.combo_type.addItems(["All Types", "GENOMIC", "MRNA", "CDS", "PROTEIN", "RNA"])
        if self.molecule_type_filter:
            idx = self.combo_type.findText(self.molecule_type_filter)
            if idx >= 0:
                self.combo_type.setCurrentIndex(idx)
        self.combo_type.currentTextChanged.connect(self._load_records)
        search_row.addWidget(self.combo_type)
        layout.addLayout(search_row)

        # Table
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Accession", "Description", "Organism", "Type", "Length"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        if self.multi_select:
            self.table.setSelectionMode(QTableWidget.SelectionMode.MultiSelection)
        else:
            self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.doubleClicked.connect(self._on_accept)
        layout.addWidget(self.table)

        # Count label
        self.lbl_count = QLabel("0 records")
        themed(self.lbl_count, "color: {TEXT_MUTED3}; font-size: {TEXT_SM};")
        layout.addWidget(self.lbl_count)

        # Buttons
        btn_box = QDialogButtonBox()
        btn_use = icon_button("Use Selected", "check")
        themed(btn_use, "background-color: {BRAND_TEAL_DEEP}; color: white; font-weight: {WEIGHT_STRONG}; padding: {SPACE_2} {SPACE_5}; border-radius: 6px; min-height: 32px;")
        btn_cancel = QPushButton("Cancel")
        btn_cancel.setStyleSheet("padding: 8px 16px; border-radius: 6px; min-height: 32px;")
        btn_box.addButton(btn_use, QDialogButtonBox.ButtonRole.AcceptRole)
        btn_box.addButton(btn_cancel, QDialogButtonBox.ButtonRole.RejectRole)
        btn_box.accepted.connect(self._on_accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

        self._records = []

    def _load_records(self) -> None:
        query = self.txt_search.text().strip() or None
        mol_sel = self.combo_type.currentText()
        mol = None if mol_sel == "All Types" else mol_sel

        try:
            records = self._svc.search_records(query=query, molecule_type=mol, limit=500)
        except Exception:
            records = []

        self._records = records
        self.table.setRowCount(len(records))
        for r, rec in enumerate(records):
            self.table.setItem(r, 0, QTableWidgetItem(rec.accession_version or rec.accession))
            self.table.setItem(r, 1, QTableWidgetItem((rec.description or "")[:80]))
            self.table.setItem(r, 2, QTableWidgetItem(rec.organism or ""))
            mol_type = rec.molecule_type.value if hasattr(rec.molecule_type, 'value') else str(rec.molecule_type)
            self.table.setItem(r, 3, QTableWidgetItem(mol_type))
            unit = "aa" if mol_type == "PROTEIN" else "bp"
            self.table.setItem(r, 4, QTableWidgetItem(f"{rec.length:,} {unit}"))
            self.table.item(r, 0).setData(Qt.ItemDataRole.UserRole, rec.id)

        self.lbl_count.setText(f"{len(records)} record{'s' if len(records) != 1 else ''} found")

    def _on_accept(self) -> None:
        selected_rows = {idx.row() for idx in self.table.selectionModel().selectedRows()}
        ids = []
        for row in sorted(selected_rows):
            item = self.table.item(row, 0)
            if item:
                rid = item.data(Qt.ItemDataRole.UserRole)
                if rid:
                    ids.append(rid)
        if not ids:
            QMessageBox.information(self, "No Selection", "Please select at least one record.")
            return
        self._selected_record_ids = ids
        self.accept()

    def selected_record_ids(self) -> List[str]:
        return self._selected_record_ids

    def selected_record_id(self) -> Optional[str]:
        return self._selected_record_ids[0] if self._selected_record_ids else None
