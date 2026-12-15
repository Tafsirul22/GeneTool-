"""Sequence Fetcher screen view with background downloading, progress table, and controls.
Styled with the botanical scientific design system (Deep Forest Green, Deep Teal, Emerald, Mint).
"""

from __future__ import annotations
import logging
from pathlib import Path
from typing import List, Optional
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QCursor
from genetool.gui.dialogs.ncbi_access_dialog import ensure_ncbi_contact
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTableView,
    QVBoxLayout,
    QWidget,
)
from genetool.core.importer import AccessionImporter
from genetool.core.models import ErrorCode, JobItem, JobStatus, TargetChoice
from genetool.gui.dialogs.candidate_dialog import CandidateSelectionDialog
from genetool.gui.dialogs.export_dialog import SequenceExportDialog
from genetool.gui.dialogs.large_record_dialog import LargeRecordDialog
from genetool.gui.dialogs.library_picker_dialog import LibraryPickerDialog
from genetool.gui.models import JobItemTableModel
from genetool.gui.icons import icon, icon_button, set_icon_text
from genetool.gui.theme import themed
from genetool.gui.theme import (
    BRAND_FOREST,
    BRAND_TEAL,
    BRAND_EMERALD,
    BRAND_MINT,
    SURFACE_APP,
    SURFACE_CARD,
    SURFACE_SAGE,
    BORDER_DEFAULT,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    TEXT_MUTED,
    STATUS_SUCCESS,
)
from genetool.gui.workers import FetchWorker
from genetool.services.export import ExportService
from genetool.services.fetch_pipeline import FetchPipeline
from genetool.services.library_service import LibraryService
from genetool.storage.project import Project


class FetcherView(QWidget):
    """Sequence Fetcher view with batch input, progress table, and resolution controls."""

    send_to_workspace = Signal(str)  # Emits record_id to open in workspace
    send_to_library = Signal()       # Navigates to local library view

    def __init__(self, project: Project, fetch_pipeline: FetchPipeline, parent=None):
        super().__init__(parent)
        self.project = project
        self.pipeline = fetch_pipeline
        self.worker: Optional[FetchWorker] = None
        self.items: List[JobItem] = []

        self.setAcceptDrops(True)
        self._init_ui()

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(28, 20, 28, 20)
        main_layout.setSpacing(16)

        # ====================================================================
        # 1. Header Banner
        # ====================================================================
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(14)

        icon_box = QLabel()
        icon_box.setPixmap(icon("download", role="brand").pixmap(16, 16))
        themed(icon_box, """
            background-color: {SELECTION_BG};
            color: {BRAND_TEAL};
            font-size: {TEXT_XL};
            font-weight: {WEIGHT_STRONG};
            border-radius: 10px;
            min-width: 26px;
            max-width: 26px;
            min-height: 26px;
            max-height: 26px;
        """)
        icon_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hdr_row.addWidget(icon_box)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)

        lbl_head = QLabel("Sequence Fetcher")
        themed(lbl_head, "font-size: {TEXT_XL}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; letter-spacing: -0.5px;")

        lbl_sub = QLabel("Download sequences from NCBI Entrez and UniProt REST with zero silent substitutions")
        themed(lbl_sub, "color: {TEXT_SECONDARY}; font-size: {TEXT_BASE};")

        title_box.addWidget(lbl_head)
        title_box.addWidget(lbl_sub)
        hdr_row.addLayout(title_box)
        hdr_row.addStretch()

        # Provider Pill Tabs
        self.provider_btns = {}
        prov_box = QHBoxLayout()
        prov_box.setSpacing(6)
        for p_name in ["Auto-detect", "NCBI", "UniProt"]:
            p_btn = QPushButton(p_name)
            p_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            p_btn.clicked.connect(lambda checked=False, name=p_name: self._on_provider_pill_clicked(name))
            self.provider_btns[p_name] = p_btn
            prov_box.addWidget(p_btn)
        hdr_row.addLayout(prov_box)
        self._update_provider_pills("Auto-detect")

        main_layout.addLayout(hdr_row)

        # ====================================================================
        # 2. Dual Pane: Input Card (Left) & Options Card (Right)
        # ====================================================================
        input_panels = QHBoxLayout()
        input_panels.setSpacing(14)

        # Left Card: Input Accessions
        card_input = QFrame()
        card_input.setObjectName("inputCard")
        themed(card_input, """
            QFrame#inputCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 14px;
                padding: {SPACE_4};
            }}
            QFrame#inputCard QLabel {{
                background: transparent;
                border: none;
            }}
        """)
        left_layout = QVBoxLayout(card_input)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)

        lbl_in_title = QLabel("Input Accessions")
        themed(lbl_in_title, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        left_layout.addWidget(lbl_in_title)

        self.txt_input = QPlainTextEdit()
        self.txt_input.setPlaceholderText(
            "Paste accessions here (separated by newlines, commas, semicolons, or tabs).\n"
            "Example: NM_000546.6, NP_000537.3, P01308, NC_045512\n"
            "Or click 'Load File' to import .txt / .csv."
        )
        self.txt_input.setFixedHeight(95)
        themed(self.txt_input, """
            QPlainTextEdit {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                font-family: 'Consolas', 'Segoe UI', monospace;
                font-size: {TEXT_SM};
                padding: {SPACE_2};
                color: {TEXT_PRIMARY};
            }}
            QPlainTextEdit:focus {{
                border: 1px solid {BRAND_TEAL};
                background-color: {SURFACE_CARD};
            }}
        """)
        left_layout.addWidget(self.txt_input)

        btn_row_left = QHBoxLayout()
        btn_row_left.setSpacing(8)

        btn_load_file = icon_button("Load File", "folder")
        btn_load_file.setObjectName("secondaryBtn")
        btn_load_file.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_load_file.clicked.connect(self._on_load_file)
        btn_row_left.addWidget(btn_load_file)

        btn_clear = icon_button("Clear", "eraser")
        btn_clear.setObjectName("secondaryBtn")
        btn_clear.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_clear.clicked.connect(self._on_clear)
        btn_row_left.addWidget(btn_clear)

        btn_example = icon_button("Example", "sparkle")
        btn_example.setObjectName("secondaryBtn")
        btn_example.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_example.clicked.connect(self._on_load_example)
        btn_row_left.addWidget(btn_example)

        btn_use_lib = icon_button("Use Local Library", "library", role="on-dark")
        btn_use_lib.setObjectName("useLibraryBtn")
        btn_use_lib.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_use_lib.clicked.connect(self._on_use_library)
        btn_row_left.addWidget(btn_use_lib)

        self.txt_accessions = self.txt_input

        btn_row_left.addStretch()
        left_layout.addLayout(btn_row_left)
        input_panels.addWidget(card_input, stretch=3)

        # Right Card: Retrieval Options & Fetch Button
        card_opts = QFrame()
        card_opts.setObjectName("optsCard")
        themed(card_opts, """
            QFrame#optsCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 14px;
                padding: {SPACE_4};
            }}
            QFrame#optsCard QLabel {{
                background: transparent;
                border: none;
            }}
        """)
        right_layout = QVBoxLayout(card_opts)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)

        lbl_opt_title = QLabel("Options & Molecule Type")
        themed(lbl_opt_title, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        right_layout.addWidget(lbl_opt_title)

        target_row = QHBoxLayout()
        target_row.setSpacing(6)
        lbl_tgt = QLabel("Sequence Type:")
        themed(lbl_tgt, "font-size: {TEXT_SM}; color: {TEXT_SECONDARY}; font-weight: {WEIGHT_MEDIUM};")
        self.combo_target = QComboBox()
        self.combo_target.addItem("Auto-detect (recommended)", TargetChoice.AUTO)
        self.combo_target.addItem("Genomic DNA", TargetChoice.GENOMIC)
        self.combo_target.addItem("mRNA / Transcript", TargetChoice.MRNA)
        self.combo_target.addItem("Protein (Amino acid)", TargetChoice.PROTEIN)
        target_row.addWidget(lbl_tgt)
        target_row.addWidget(self.combo_target, stretch=1)
        right_layout.addLayout(target_row)

        chk_row = QHBoxLayout()
        chk_row.setSpacing(12)
        self.chk_dedup = QCheckBox("Remove duplicates")
        self.chk_dedup.setChecked(True)
        self.chk_versions = QCheckBox("Include version numbers")
        self.chk_versions.setChecked(True)
        self.chk_annotations = QCheckBox("Fetch annotations (features)")
        self.chk_annotations.setChecked(True)
        chk_row.addWidget(self.chk_dedup)
        chk_row.addWidget(self.chk_versions)
        chk_row.addWidget(self.chk_annotations)
        chk_row.addStretch()
        right_layout.addLayout(chk_row)

        # Big Fetch Action Button
        btn_action_row = QHBoxLayout()
        btn_action_row.setSpacing(8)

        btn_parse = QPushButton("Parse List")
        btn_parse.setObjectName("secondaryBtn")
        btn_parse.clicked.connect(self._on_parse_input)
        btn_action_row.addWidget(btn_parse)

        btn_fetch = icon_button("Fetch Sequences", "download", role="on-dark")
        themed(btn_fetch, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                border: 1px solid {PRIMARY_HOVER};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_5};
                font-size: {TEXT_BASE};
                font-weight: {WEIGHT_STRONG};
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        btn_fetch.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_fetch.clicked.connect(self._on_parse_and_fetch)
        btn_action_row.addWidget(btn_fetch, stretch=1)
        right_layout.addLayout(btn_action_row)

        input_panels.addWidget(card_opts, stretch=3)
        main_layout.addLayout(input_panels)

        # ====================================================================
        # 3. Retrieval Results Table & Progress Controls
        # ====================================================================
        results_card = QFrame()
        results_card.setObjectName("resultsCard")
        themed(results_card, """
            QFrame#resultsCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 14px;
                padding: {SPACE_4} {SPACE_5};
            }}
            QFrame#resultsCard QLabel {{
                background: transparent;
                border: none;
            }}
        """)
        res_layout = QVBoxLayout(results_card)
        res_layout.setContentsMargins(0, 0, 0, 0)
        res_layout.setSpacing(10)

        # Header row of results
        res_top = QHBoxLayout()
        res_top.setSpacing(10)

        self.lbl_results_hdr = QLabel("Retrieval Results")
        themed(self.lbl_results_hdr, "font-size: {TEXT_MD}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        res_top.addWidget(self.lbl_results_hdr)

        self.lbl_stats = QLabel("(No batch loaded)")
        themed(self.lbl_stats, "color: {TEXT_MUTED}; font-size: {TEXT_SM}; font-weight: {WEIGHT_MEDIUM};")
        res_top.addWidget(self.lbl_stats)
        res_top.addStretch()

        # Action Buttons Row (Lifecycle)
        self.btn_start = icon_button("Start Download", "play")
        self.btn_start.setObjectName("successBtn")
        self.btn_start.setMinimumWidth(125)
        self.btn_start.clicked.connect(self._on_start_download)
        res_top.addWidget(self.btn_start)

        self.btn_pause = icon_button("Pause", "pause")
        self.btn_pause.setObjectName("secondaryBtn")
        self.btn_pause.setMinimumWidth(80)
        self.btn_pause.setEnabled(False)
        self.btn_pause.clicked.connect(self._on_pause_download)
        res_top.addWidget(self.btn_pause)

        self.btn_cancel = icon_button("Cancel", "stop")
        self.btn_cancel.setObjectName("dangerBtn")
        self.btn_cancel.setMinimumWidth(85)
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self._on_cancel_download)
        res_top.addWidget(self.btn_cancel)

        self.btn_retry = icon_button("Retry Failed", "refresh")
        self.btn_retry.setObjectName("warningBtn")
        self.btn_retry.setMinimumWidth(110)
        self.btn_retry.clicked.connect(self._on_retry_failed)
        res_top.addWidget(self.btn_retry)

        res_layout.addLayout(res_top)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        # Tall enough for the percentage it prints inside itself.
        self.progress_bar.setFixedHeight(22)
        res_layout.addWidget(self.progress_bar)

        # Action Toolbar Row 1: Local Library & Workspace Integration
        res_actions_1 = QHBoxLayout()
        res_actions_1.setSpacing(8)

        self.btn_add_selected_lib = icon_button("Add Selected to Local Library", "library", role="on-dark")
        themed(self.btn_add_selected_lib, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                font-weight: {WEIGHT_STRONG};
                font-size: {TEXT_SM};
                border: 1px solid {PRIMARY_HOVER};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_4};
                min-height: 32px;
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        self.btn_add_selected_lib.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_add_selected_lib.setToolTip("Save selected sequence records into GeneTool's centralized Local Library")
        self.btn_add_selected_lib.clicked.connect(self._on_add_selected_to_library)
        res_actions_1.addWidget(self.btn_add_selected_lib)

        self.btn_add_all_lib = icon_button("Add All Successful to Library", "library")
        themed(self.btn_add_all_lib, """
            QPushButton {{
                background-color: {SURFACE_SAGE};
                color: {BRAND_TEAL};
                border: 1px solid {MINT_BG};
                font-weight: {WEIGHT_MEDIUM};
                font-size: {TEXT_SM};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_4};
                min-height: 32px;
            }}
            QPushButton:hover {{
                background-color: {TAB_HOVER_BG};
            }}
        """)
        self.btn_add_all_lib.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_add_all_lib.setToolTip("Save all successfully retrieved sequences from this batch into the Local Library")
        self.btn_add_all_lib.clicked.connect(self._on_add_all_successful_to_library)
        res_actions_1.addWidget(self.btn_add_all_lib)

        self.btn_workspace = icon_button("Open in Workspace →", "dna")
        self.btn_workspace.setObjectName("secondaryBtn")
        self.btn_workspace.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_workspace.clicked.connect(self._on_open_in_workspace)
        res_actions_1.addWidget(self.btn_workspace)

        self.btn_choose = icon_button("Resolve Candidate...", "target")
        self.btn_choose.setObjectName("secondaryBtn")
        self.btn_choose.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_choose.clicked.connect(self._on_choose_candidate)
        res_actions_1.addWidget(self.btn_choose)

        res_actions_1.addStretch()
        res_layout.addLayout(res_actions_1)

        # Action Toolbar Row 2: Table Selection & Multi-format Export
        res_actions_2 = QHBoxLayout()
        res_actions_2.setSpacing(8)

        self.btn_select_all = icon_button("Select All", "check")
        self.btn_select_all.setObjectName("secondaryBtn")
        self.btn_select_all.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_select_all.clicked.connect(self._on_select_all)
        res_actions_2.addWidget(self.btn_select_all)

        self.btn_clear_sel = icon_button("Clear Selection", "square")
        self.btn_clear_sel.setObjectName("secondaryBtn")
        self.btn_clear_sel.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_clear_sel.clicked.connect(self._on_clear_selection)
        res_actions_2.addWidget(self.btn_clear_sel)

        self.btn_export_seqs = icon_button("Export Sequences...", "upload")
        self.btn_export_seqs.setObjectName("secondaryBtn")
        self.btn_export_seqs.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_export_seqs.setToolTip("Export sequences to FASTA, GenBank, Plain Text, CSV, or TSV formats")
        self.btn_export_seqs.clicked.connect(self._on_export_sequences)
        res_actions_2.addWidget(self.btn_export_seqs)

        self.btn_export_table = icon_button("Export Results Table...", "chart")
        self.btn_export_table.setObjectName("secondaryBtn")
        self.btn_export_table.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_export_table.setToolTip("Export batch retrieval metadata table to CSV or TSV")
        self.btn_export_table.clicked.connect(self._on_export_table)
        res_actions_2.addWidget(self.btn_export_table)

        res_actions_2.addStretch()
        res_layout.addLayout(res_actions_2)

        # Table View with sensible column widths and header visibility
        self.table_model = JobItemTableModel()
        self.table_view = QTableView()
        self.table_view.setModel(self.table_model)

        header = self.table_view.horizontalHeader()
        header.setMinimumHeight(36)
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.table_view.setColumnWidth(0, 115)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.table_view.setColumnWidth(1, 125)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self.table_view.setColumnWidth(2, 75)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        self.table_view.setColumnWidth(3, 155)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Interactive)
        self.table_view.setColumnWidth(5, 80)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.Interactive)
        self.table_view.setColumnWidth(6, 85)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.Interactive)
        self.table_view.setColumnWidth(7, 110)
        header.setSectionResizeMode(8, QHeaderView.ResizeMode.Interactive)
        self.table_view.setColumnWidth(8, 160)
        header.setSectionResizeMode(9, QHeaderView.ResizeMode.Interactive)
        self.table_view.setColumnWidth(9, 75)
        header.setSectionResizeMode(10, QHeaderView.ResizeMode.Interactive)
        self.table_view.setColumnWidth(10, 130)

        header.setStretchLastSection(False)
        self.table_view.verticalHeader().setDefaultSectionSize(32)
        self.table_view.setAlternatingRowColors(True)
        self.table_view.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table_view.setSelectionMode(QTableView.SelectionMode.ExtendedSelection)
        res_layout.addWidget(self.table_view)

        main_layout.addWidget(results_card, stretch=1)

    # Drag and drop support
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls() or event.mimeData().hasText():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                p = Path(url.toLocalFile())
                if p.is_file() and p.suffix.lower() in (".txt", ".csv"):
                    content = p.read_text(encoding="utf-8", errors="replace")
                    self._parse_and_load(content, filename=p.name)
                    break
        elif event.mimeData().hasText():
            text = event.mimeData().text()
            self.txt_input.setPlainText(text)
            self._on_parse_input()

    def _on_load_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "Load Accession File", "", "Text and CSV Files (*.txt *.csv);;All Files (*)")
        if file_path:
            p = Path(file_path)
            content = p.read_text(encoding="utf-8", errors="replace")
            self._parse_and_load(content, filename=p.name)

    def _on_load_example(self) -> None:
        example_accs = "NM_000546.6, NP_000537.3, P01308, NC_045512.2, M10098.1"
        self.txt_input.setPlainText(example_accs)
        self._on_parse_input()

    def _on_use_library(self) -> None:
        dlg = LibraryPickerDialog(self, title="Select Records from Local Library", multi_select=True)
        if dlg.exec():
            selected_ids = dlg.selected_record_ids()
            if not selected_ids:
                return
            svc = LibraryService()
            accs = []
            for rid in selected_ids:
                rec = svc.get_record(rid)
                if rec:
                    accs.append(rec.accession_version or rec.accession)
                else:
                    accs.append(rid)
            if accs:
                curr = self.txt_accessions.toPlainText().strip()
                new_text = ", ".join(accs)
                if curr:
                    self.txt_accessions.setPlainText(f"{curr}, {new_text}")
                else:
                    self.txt_accessions.setPlainText(new_text)
                self._on_parse_input()

    def _on_clear(self) -> None:
        self.txt_input.clear()
        self.items.clear()
        self.table_model.set_items([])
        self.lbl_stats.setText("(No batch loaded)")
        self.progress_bar.setValue(0)

    def _on_parse_input(self) -> None:
        content = self.txt_input.toPlainText()
        if not content.strip():
            QMessageBox.information(self, "Empty Input", "Please enter or paste accession numbers.")
            return
        self._parse_and_load(content, filename=None)

    def _on_parse_and_fetch(self) -> None:
        self._on_parse_input()
        if self.items:
            self._on_start_download()

    def _parse_and_load(self, content: str, filename: Optional[str]) -> None:
        target_choice = self.combo_target.currentData()
        dedup = self.chk_dedup.isChecked()

        result = AccessionImporter.parse_text_or_file(
            content=content,
            filename=filename,
            target_choice=target_choice,
            remove_duplicates=dedup,
        )

        if result.issues:
            err_msg = "\n".join([f"Line {iss.line_number}: {iss.raw_token} ({iss.message})" for iss in result.issues[:5]])
            if len(result.issues) > 5:
                err_msg += f"\n... and {len(result.issues) - 5} more."
            QMessageBox.warning(self, "Accession Parsing Warnings", f"Some tokens were flagged:\n{err_msg}")

        self.items = result.items
        self.table_model.set_items(self.items)
        self.progress_bar.setValue(0)
        self.progress_bar.setMaximum(len(self.items) if self.items else 1)
        self._update_stats_label()

    def _update_stats_label(self) -> None:
        if not self.items:
            self.lbl_stats.setText("(No batch loaded)")
            return
        total = len(self.items)
        completed = sum(1 for i in self.items if i.status in (JobStatus.COMPLETED, JobStatus.CACHED))
        failed = sum(1 for i in self.items if i.status == JobStatus.FAILED)
        needs_choice = sum(1 for i in self.items if i.status == JobStatus.NEEDS_CHOICE)
        self.lbl_stats.setText(f"({completed}/{total} completed · {failed} failed · {needs_choice} choices pending)")

    def _on_start_download(self) -> None:
        if not self.items:
            QMessageBox.information(self, "No Items", "Please load accession numbers first.")
            return

        # NCBI refuses anonymous traffic, and the limit is per identity, so the
        # address has to be the user's own rather than one GeneTool ships.
        if not self.pipeline.offline_mode and not ensure_ncbi_contact(
            self,
            reason="NCBI needs a contact address before GeneTool can download on your behalf.",
        ):
            return

        if self.pipeline.offline_mode:
            QMessageBox.warning(
                self,
                "Offline Mode Active",
                "Workstation is currently in Offline Mode. Remote downloads from NCBI and UniProt are disabled.\n"
                "Cached records in the local library will still be loaded offline."
            )

        self.btn_start.setEnabled(False)
        self.btn_pause.setEnabled(True)
        self.btn_cancel.setEnabled(True)

        self.worker = FetchWorker(self.pipeline, self.items)
        self.worker.item_updated.connect(self._on_item_updated)
        self.worker.large_record_detected.connect(self._on_large_record_prompt)
        self.worker.batch_finished.connect(self._on_batch_finished)
        self.worker.start()

    def _on_pause_download(self) -> None:
        is_p = self.pipeline.is_paused() if callable(self.pipeline.is_paused) else self.pipeline.is_paused
        if is_p:
            self.pipeline.resume()
            set_icon_text(self.btn_pause, "pause", "Pause")
        else:
            self.pipeline.pause()
            set_icon_text(self.btn_pause, "play", "Resume")

    def _on_cancel_download(self) -> None:
        if self.worker and self.worker.isRunning():
            self.pipeline.cancel()
            self.worker.wait(2000)
            self._on_batch_finished()

    def _on_retry_failed(self) -> None:
        failed_items = [item for item in self.items if item.status == JobStatus.FAILED]
        if not failed_items:
            QMessageBox.information(self, "No Failed Items", "There are no failed items to retry.")
            return
        for item in failed_items:
            item.status = JobStatus.PENDING
            item.error_code = None
            item.error_details = None
        self.table_model.set_items(self.items)
        self._on_start_download()

    def _on_item_updated(self, idx: int, item: JobItem) -> None:
        self.table_model.update_item(idx, item)
        completed = sum(1 for i in self.items if i.status in (JobStatus.COMPLETED, JobStatus.CACHED))
        self.progress_bar.setValue(completed)
        self._update_stats_label()

    def _on_large_record_prompt(self, idx: int, item: JobItem, size_bytes: int) -> None:
        dlg = LargeRecordDialog(item.resolved_accession_version or item.cleaned_accession or item.input_text, size_bytes, parent=self)
        if dlg.exec():
            strategy, start, stop, strand = dlg.get_choice()
            item.large_record_strategy = strategy
            if strategy == "region":
                item.region_start = start
                item.region_stop = stop
                item.region_strand = strand
            if self.worker:
                self.worker.set_prompt_response(item)
        else:
            item.status = JobStatus.FAILED
            item.error_code = ErrorCode.TOO_LARGE
            item.error_details = "Download cancelled by user due to large record size"
            if self.worker:
                self.worker.set_prompt_response(item)

    def _on_choose_candidate(self) -> None:
        selected_indexes = self.table_view.selectionModel().selectedRows()
        if not selected_indexes:
            QMessageBox.information(self, "No Selection", "Please select a row that needs candidate choice.")
            return

        row = selected_indexes[0].row()
        item = self.items[row]

        if item.status != JobStatus.NEEDS_CHOICE or not item.candidates:
            QMessageBox.information(self, "Choice Not Required", "The selected item does not have pending candidate options.")
            return

        dlg = CandidateSelectionDialog(item.cleaned_accession or item.input_text, item.candidates, parent=self)
        if dlg.exec():
            selected_cand = dlg.get_selected_candidate()
            if selected_cand:
                item.cleaned_accession = selected_cand.accession
                item.resolved_accession_version = selected_cand.accession
                item.description = selected_cand.title or item.description
                item.organism = selected_cand.organism or item.organism
                item.status = JobStatus.PENDING
                item.candidates = []
                self.table_model.update_item(row, item)
                self._update_stats_label()

    def _on_open_in_workspace(self) -> None:
        selected_indexes = self.table_view.selectionModel().selectedRows()
        if not selected_indexes:
            QMessageBox.information(self, "No Selection", "Please select a completed row to open in workspace.")
            return

        row = selected_indexes[0].row()
        item = self.items[row]
        if item.status not in (JobStatus.COMPLETED, JobStatus.CACHED):
            QMessageBox.warning(self, "Item Not Ready", "Only completed or cached items can be opened in the workspace.")
            return

        rec_id = item.record_id or item.resolved_accession_version or item.cleaned_accession
        self.send_to_workspace.emit(rec_id)

    def _on_select_all(self) -> None:
        self.table_view.selectAll()

    def _on_clear_selection(self) -> None:
        self.table_view.clearSelection()

    def _get_record_for_item(self, item: JobItem) -> Optional[SequenceRecord]:
        """Retrieves the SequenceRecord corresponding to a JobItem from project or library database."""
        candidates = [
            item.record_id,
            item.resolved_accession_version,
            item.cleaned_accession,
            item.input_text
        ]
        for c in candidates:
            if not c:
                continue
            rec = self.project.db.get_record(c)
            if rec and rec.sequence:
                return rec
            rec = self.project.library.get_record(c)
            if rec and rec.sequence:
                return rec
            try:
                rec = LibraryService().get_record(c)
                if rec and rec.sequence:
                    return rec
            except Exception as e:
                # Harmless fallback when record is not yet in central library
                logging.getLogger(__name__).debug("LibraryService lookup failed for %s: %s", c, e)
        return None

    def _on_add_selected_to_library(self) -> None:
        selected_indexes = self.table_view.selectionModel().selectedRows()
        if not selected_indexes:
            QMessageBox.information(
                self,
                "No Selection",
                "Please select one or more completed rows to add to the Local Library."
            )
            return

        selected_items = [self.items[idx.row()] for idx in selected_indexes]
        self._add_items_to_library(selected_items)

    def _on_add_all_successful_to_library(self) -> None:
        successful_items = [
            item for item in self.items
            if item.status in (JobStatus.COMPLETED, JobStatus.CACHED)
        ]
        if not successful_items:
            QMessageBox.information(
                self,
                "No Successful Items",
                "There are no successfully retrieved sequences in this batch to add to the Local Library."
            )
            return

        self._add_items_to_library(successful_items)

    def _add_items_to_library(self, items: List[JobItem], prompt_user: bool = True) -> tuple[int, int, int]:
        if not items:
            return 0, 0, 0

        added_count = 0
        already_count = 0
        failed_count = 0
        svc = LibraryService()

        for item in items:
            rec = self._get_record_for_item(item)
            if not rec or not rec.sequence:
                failed_count += 1
                continue

            # Check if record already exists in Local Library
            check_key = rec.accession_version or rec.accession or rec.id
            existing = None
            try:
                existing = svc.get_record(check_key)
            except Exception as e:
                # Record may not exist yet in Local Library before insertion
                logging.getLogger(__name__).debug("LibraryService existence check failed for %s: %s", check_key, e)

            if existing:
                already_count += 1
            else:
                try:
                    svc.add_record(rec)
                    # Also persist to library database and raw store if available
                    if hasattr(self.project, "library") and self.project.library:
                        self.project.library.db.save_record(rec)
                    added_count += 1
                except Exception:
                    failed_count += 1

        if not prompt_user:
            return added_count, already_count, failed_count

        msg = (
            f"<b>Local Library Synchronization Summary:</b><br><br>"
            f"• <b>{added_count}</b> record(s) successfully added to Local Library.<br>"
            f"• <b>{already_count}</b> record(s) already existed in Local Library.<br>"
        )
        if failed_count > 0:
            msg += f"• <b>{failed_count}</b> record(s) could not be saved (missing sequence or error).<br>"

        box = QMessageBox(self)
        box.setWindowTitle("Local Library Integration")
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(msg + "<br>Would you like to open the Local Library now to inspect your saved records?")
        btn_open = box.addButton("📚 Open Local Library", QMessageBox.ButtonRole.AcceptRole)
        themed(btn_open, "background-color: {PRIMARY_FILL}; color: white; font-weight: {WEIGHT_STRONG}; padding: {SPACE_2} {SPACE_4}; border-radius: 6px;")
        btn_stay = box.addButton("Stay in Fetcher", QMessageBox.ButtonRole.RejectRole)
        btn_stay.setStyleSheet("padding: 8px 16px; border-radius: 6px;")
        box.setDefaultButton(btn_open)
        box.exec()

        if box.clickedButton() == btn_open:
            self.send_to_library.emit()

        return added_count, already_count, failed_count

    def _on_export_sequences(self) -> None:
        selected_indexes = self.table_view.selectionModel().selectedRows()
        selected_records: List[SequenceRecord] = []
        for idx in selected_indexes:
            item = self.items[idx.row()]
            rec = self._get_record_for_item(item)
            if rec and rec.sequence:
                selected_records.append(rec)

        all_successful_records: List[SequenceRecord] = []
        for item in self.items:
            if item.status in (JobStatus.COMPLETED, JobStatus.CACHED):
                rec = self._get_record_for_item(item)
                if rec and rec.sequence:
                    all_successful_records.append(rec)

        if not selected_records and not all_successful_records:
            QMessageBox.information(
                self,
                "No Sequences Available",
                "There are no successfully retrieved sequence records to export yet.\n"
                "Please download records first or select completed rows."
            )
            return

        dlg = SequenceExportDialog(
            selected_records=selected_records,
            all_successful_records=all_successful_records,
            parent=self,
            default_scope_all=(len(selected_records) == 0)
        )
        dlg.exec()

    def _on_export_table(self) -> None:
        if not self.items:
            QMessageBox.information(self, "No Data", "There are no batch items to export.")
            return

        selected_indexes = self.table_view.selectionModel().selectedRows()
        selected_items = [self.items[idx.row()] for idx in selected_indexes] if selected_indexes else []

        target_items = self.items
        if selected_items and len(selected_items) < len(self.items):
            ret = QMessageBox.question(
                self,
                "Export Table Scope",
                f"You have {len(selected_items)} row(s) selected in the table.\n\n"
                "Do you want to export only the selected rows?\n"
                "(Click 'Yes' for Selected Rows, 'No' for All Rows)",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel
            )
            if ret == QMessageBox.StandardButton.Cancel:
                return
            elif ret == QMessageBox.StandardButton.Yes:
                target_items = selected_items

        file_path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export Results Table",
            "retrieval_results.csv",
            "CSV Files (*.csv);;TSV Files (*.tsv);;All Files (*)"
        )
        if not file_path:
            return

        p = Path(file_path)
        export_svc = ExportService(self.project)
        if p.suffix.lower() == ".tsv" or "tsv" in selected_filter.lower():
            export_svc.export_job_summary_tsv(target_items, p)
            fmt_name = "TSV"
        else:
            export_svc.export_job_summary_csv(target_items, p)
            fmt_name = "CSV"

        QMessageBox.information(
            self,
            "Export Complete",
            f"Successfully exported {len(target_items)} table row(s) to {p.name} ({fmt_name} format)."
        )

    def _on_batch_finished(self) -> None:
        self.btn_start.setEnabled(True)
        self.btn_pause.setEnabled(False)
        self.btn_cancel.setEnabled(False)
        set_icon_text(self.btn_pause, "pause", "Pause")
        self._update_stats_label()

    def _on_provider_pill_clicked(self, name: str) -> None:
        self._update_provider_pills(name)
        if name == "NCBI":
            self.combo_target.setCurrentIndex(1)
        elif name == "UniProt":
            self.combo_target.setCurrentIndex(3)
        else:
            self.combo_target.setCurrentIndex(0)

    def _update_provider_pills(self, active_name: str) -> None:
        for name, btn in self.provider_btns.items():
            if name == active_name:
                themed(btn, """
                    background-color: {PRIMARY_FILL};
                    color: {TEXT_ON_DARK};
                    border: 1px solid {PRIMARY_HOVER};
                    border-radius: 14px;
                    padding: {SPACE_1} {SPACE_4};
                    font-size: {TEXT_XS};
                    font-weight: {WEIGHT_STRONG};
                """)
            else:
                themed(btn, """
                    background-color: {SURFACE_SAGE};
                    color: {TEXT_PRIMARY};
                    border: 1px solid {BORDER_DEFAULT};
                    border-radius: 14px;
                    padding: {SPACE_1} {SPACE_4};
                    font-size: {TEXT_XS};
                    font-weight: {WEIGHT_MEDIUM};
                """)
