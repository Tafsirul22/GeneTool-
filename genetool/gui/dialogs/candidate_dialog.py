"""Candidate selection dialog when accession resolution is ambiguous."""

from __future__ import annotations
from typing import List, Optional
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)
from genetool.core.models import CandidateOption


class CandidateSelectionDialog(QDialog):
    """Dialog allowing user to choose from candidate sequence matches."""

    def __init__(self, accession: str, candidates: List[CandidateOption], parent=None):
        super().__init__(parent)
        self.accession = accession
        self.candidates = candidates
        self.selected_candidate: Optional[CandidateOption] = None

        self.setWindowTitle(f"Choose Candidate for {accession}")
        self.resize(700, 350)
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)

        lbl_info = QLabel(
            f"Accession <b>{self.accession}</b> resolved to multiple candidate matches. "
            "Please select the specific record you wish to download:"
        )
        lbl_info.setWordWrap(True)
        layout.addWidget(lbl_info)

        self.table = QTableWidget(len(self.candidates), 5)
        self.table.setHorizontalHeaderLabels(["Accession", "Database", "Molecule", "Length", "Description"])
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)

        for row, c in enumerate(self.candidates):
            self.table.setItem(row, 0, QTableWidgetItem(c.accession))
            self.table.setItem(row, 1, QTableWidgetItem(c.database.upper()))
            self.table.setItem(row, 2, QTableWidgetItem(c.molecule_type.value))
            len_str = f"{c.length:,}" if c.length is not None else "-"
            self.table.setItem(row, 3, QTableWidgetItem(len_str))
            self.table.setItem(row, 4, QTableWidgetItem(c.description))

        if self.candidates:
            self.table.selectRow(0)

        layout.addWidget(self.table)

        btn_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btn_box.accepted.connect(self._on_accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _on_accept(self) -> None:
        sel = self.table.currentRow()
        if 0 <= sel < len(self.candidates):
            self.selected_candidate = self.candidates[sel]
            self.accept()
        else:
            self.reject()
