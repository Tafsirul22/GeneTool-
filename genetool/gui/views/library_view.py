"""Local Library screen view for persistent offline sequence repository.
Styled with the botanical scientific design system, detailed sequence inspector, and circular GC% donut gauge.
"""

from __future__ import annotations
from pathlib import Path
from typing import Optional
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)
from genetool.core.sequence import gc_content
from genetool.gui.dialogs.safe_delete_dialog import SafeDeleteDialog
from genetool.gui.models import LibraryTableModel
from genetool.gui.icons import icon, icon_button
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
    ACCENT_LIBRARY,
    BG_LIBRARY,
    STATUS_SUCCESS,
    CircularGaugeWidget,
)
from genetool.services.export import ExportService
from genetool.services.library_service import LibraryService
from genetool.storage.library import LibraryManager


class LibraryView(QWidget):
    """Local Library view for offline records with search, refresh checks, and integrity audits."""

    open_in_workspace = Signal(str)  # Emits record_id
    send_to_tools = Signal(str)      # Emits record_id
    send_to_phylo = Signal(str)      # Emits record_id

    def __init__(self, library_manager: LibraryManager, parent=None):
        super().__init__(parent)
        self.library = library_manager
        self._init_ui()
        self.refresh_table()
        LibraryService().add_listener(self.refresh_table)

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(28, 20, 28, 20)
        main_layout.setSpacing(14)

        # ====================================================================
        # 1. Header Banner
        # ====================================================================
        hdr_box = QHBoxLayout()
        hdr_box.setSpacing(14)

        icon_box = QLabel()
        icon_box.setPixmap(icon("library", role="brand").pixmap(16, 16))
        themed(icon_box, """
            background-color: {BG_LIBRARY};
            color: {ACCENT_LIBRARY};
            font-size: {TEXT_XL};
            font-weight: {WEIGHT_STRONG};
            border-radius: 10px;
            min-width: 26px;
            max-width: 26px;
            min-height: 26px;
            max-height: 26px;
        """)
        icon_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hdr_box.addWidget(icon_box)

        hdr_text = QVBoxLayout()
        hdr_text.setSpacing(2)

        lbl_head = QLabel("Local Sequence Library")
        themed(lbl_head, "font-size: {TEXT_XL}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; letter-spacing: -0.5px;")

        lbl_sub = QLabel("Browse, search and manage your offline sequence database with SHA-256 integrity verification")
        themed(lbl_sub, "color: {TEXT_SECONDARY}; font-size: {TEXT_BASE};")

        hdr_text.addWidget(lbl_head)
        hdr_text.addWidget(lbl_sub)
        hdr_box.addLayout(hdr_text)
        hdr_box.addStretch()
        main_layout.addLayout(hdr_box)

        # ====================================================================
        # 2. Search & Filter Bar
        # ====================================================================
        search_card = QFrame()
        search_card.setObjectName("searchCard")
        themed(search_card, """
            QFrame#searchCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 10px;
                padding: {SPACE_2} {SPACE_3};
            }}
            QFrame#searchCard QLabel {{
                background: transparent;
                border: none;
            }}
        """)
        search_layout = QHBoxLayout(search_card)
        search_layout.setContentsMargins(0, 0, 0, 0)
        search_layout.setSpacing(10)

        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Search by accession, organism, description, or keyword...")
        self.txt_search.addAction(icon("search", role="muted"), QLineEdit.ActionPosition.LeadingPosition)
        self.txt_search.textChanged.connect(self._on_search_changed)
        search_layout.addWidget(self.txt_search, stretch=3)

        search_layout.addWidget(QLabel("Type:"))
        self.combo_mol = QComboBox()
        self.combo_mol.addItems(["All Types", "GENOMIC", "MRNA", "PROTEIN"])
        self.combo_mol.currentTextChanged.connect(self._on_search_changed)
        search_layout.addWidget(self.combo_mol)

        btn_reload = icon_button("Reload", "refresh")
        btn_reload.setObjectName("secondaryBtn")
        btn_reload.clicked.connect(self.refresh_table)
        search_layout.addWidget(btn_reload)

        main_layout.addWidget(search_card)

        # ====================================================================
        # 3. Main Splitter: Sequence Table (Top) / Details & GC Gauge (Bottom)
        # ====================================================================
        splitter = QSplitter(Qt.Orientation.Vertical)

        # Top: Table Card
        table_card = QFrame()
        table_card.setObjectName("tableCard")
        themed(table_card, """
            QFrame#tableCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 12px;
                padding: {SPACE_3};
            }}
        """)
        t_layout = QVBoxLayout(table_card)
        t_layout.setContentsMargins(0, 0, 0, 0)

        self.table_model = LibraryTableModel()
        self.table_view = QTableView()
        self.table_view.setModel(self.table_model)
        self.table_view.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.table_view.verticalHeader().setDefaultSectionSize(32)
        self.table_view.setAlternatingRowColors(True)
        self.table_view.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table_view.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.table_view.selectionModel().selectionChanged.connect(self._on_row_selected)
        t_layout.addWidget(self.table_view)
        splitter.addWidget(table_card)

        # Bottom: Record Preview & GC Donut Gauge (Matching Mockup 3)
        bottom_card = QFrame()
        bottom_card.setObjectName("detailsCard")
        themed(bottom_card, """
            QFrame#detailsCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 12px;
                padding: {SPACE_4};
            }}
            QFrame#detailsCard QLabel {{
                background: transparent;
                border: none;
            }}
        """)
        b_layout = QHBoxLayout(bottom_card)
        b_layout.setContentsMargins(0, 0, 0, 0)
        b_layout.setSpacing(14)

        # Left of bottom: Tabbed viewer (Sequence, Annotations, Metadata)
        self.bottom_tabs = QTabWidget()
        self.txt_seq_preview = QPlainTextEdit()
        self.txt_seq_preview.setReadOnly(True)
        themed(self.txt_seq_preview, """
            QPlainTextEdit {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                font-family: 'Cascadia Mono', 'Consolas', monospace;
                font-size: {TEXT_SM};
                color: {TEXT_PRIMARY};
            }}
        """)
        self.bottom_tabs.addTab(self.txt_seq_preview, "Sequence View")

        self.txt_anno_preview = QPlainTextEdit()
        self.txt_anno_preview.setReadOnly(True)
        themed(self.txt_anno_preview, """
            QPlainTextEdit {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                font-family: 'Segoe UI', sans-serif;
                font-size: {TEXT_SM};
                color: {TEXT_PRIMARY};
            }}
        """)
        self.bottom_tabs.addTab(self.txt_anno_preview, "Annotations")

        self.txt_meta_preview = QPlainTextEdit()
        self.txt_meta_preview.setReadOnly(True)
        themed(self.txt_meta_preview, """
            QPlainTextEdit {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                font-family: 'Segoe UI', sans-serif;
                font-size: {TEXT_SM};
                color: {TEXT_PRIMARY};
            }}
        """)
        self.bottom_tabs.addTab(self.txt_meta_preview, "Metadata")

        b_layout.addWidget(self.bottom_tabs, stretch=3)

        # Right of bottom: Donut Gauge & Nucleotide Composition Card
        gauge_card = QFrame()
        gauge_card.setObjectName("gaugeCard")
        themed(gauge_card, """
            QFrame#gaugeCard {{ background-color: {SURFACE_APP}; border: 1px solid {BORDER_DEFAULT}; border-radius: 10px; padding: {SPACE_3}; }}
        """)
        g_layout = QVBoxLayout(gauge_card)
        g_layout.setContentsMargins(4, 4, 4, 4)
        g_layout.setSpacing(6)

        lbl_summary_title = QLabel("Composition Summary")
        themed(lbl_summary_title, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        lbl_summary_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        g_layout.addWidget(lbl_summary_title)

        gauge_center = QHBoxLayout()
        gauge_center.addStretch()
        self.gauge_widget = CircularGaugeWidget(gc_pct=41.2, size=105)
        gauge_center.addWidget(self.gauge_widget)
        gauge_center.addStretch()
        g_layout.addLayout(gauge_center)

        # Nucleotide Breakdown Labels
        self.lbl_comp_a = QLabel("A: -")
        self.lbl_comp_t = QLabel("T: -")
        self.lbl_comp_g = QLabel("G: -")
        self.lbl_comp_c = QLabel("C: -")
        for lbl in (self.lbl_comp_a, self.lbl_comp_t, self.lbl_comp_g, self.lbl_comp_c):
            themed(lbl, "font-size: {TEXT_XS}; font-weight: {WEIGHT_MEDIUM}; color: {TEXT_SECONDARY};")

        comp_grid = QGridLayout()
        comp_grid.addWidget(self.lbl_comp_a, 0, 0)
        comp_grid.addWidget(self.lbl_comp_t, 0, 1)
        comp_grid.addWidget(self.lbl_comp_g, 1, 0)
        comp_grid.addWidget(self.lbl_comp_c, 1, 1)
        g_layout.addLayout(comp_grid)

        b_layout.addWidget(gauge_card, stretch=1)
        splitter.addWidget(bottom_card)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        main_layout.addWidget(splitter, stretch=1)

        # ====================================================================
        # 4. Action Toolbar
        # ====================================================================
        act_bar = QHBoxLayout()
        act_bar.setSpacing(10)

        btn_open = icon_button("Open in Workspace →", "check")
        themed(btn_open, "background-color: {PRIMARY_FILL}; color: white; font-weight: {WEIGHT_STRONG}; padding: {SPACE_2} {SPACE_5}; border-radius: 6px; min-height: 32px;")
        btn_open.clicked.connect(self._on_open_workspace)
        act_bar.addWidget(btn_open)

        btn_send_tools = icon_button("Send to Tools →", "upload")
        btn_send_tools.setObjectName("secondaryBtn")
        btn_send_tools.clicked.connect(self._on_send_to_tools)
        act_bar.addWidget(btn_send_tools)

        btn_send_phylo = icon_button("Send to Phylogenetics →", "chart")
        btn_send_phylo.setObjectName("secondaryBtn")
        btn_send_phylo.clicked.connect(self._on_send_to_phylo)
        act_bar.addWidget(btn_send_phylo)

        btn_refresh_remote = QPushButton("Check for Updates (NCBI)")
        btn_refresh_remote.setObjectName("secondaryBtn")
        btn_refresh_remote.clicked.connect(self._on_check_remote_update)
        act_bar.addWidget(btn_refresh_remote)

        btn_integrity = QPushButton("Integrity Audit")
        btn_integrity.setObjectName("secondaryBtn")
        btn_integrity.clicked.connect(self._on_check_integrity)
        act_bar.addWidget(btn_integrity)

        btn_delete = QPushButton("Safe Delete...")
        btn_delete.setObjectName("dangerBtn")
        btn_delete.clicked.connect(self._on_safe_delete)
        act_bar.addWidget(btn_delete)

        btn_export = QPushButton("Export Records...")
        btn_export.setObjectName("secondaryBtn")
        btn_export.clicked.connect(self._on_export)
        act_bar.addWidget(btn_export)

        act_bar.addStretch()
        main_layout.addLayout(act_bar)

    def refresh_table(self) -> None:
        query = self.txt_search.text().strip() or None
        mol_sel = self.combo_mol.currentText()
        mol = None if mol_sel == "All Types" else mol_sel
        records = self.library.search_records(query=query, molecule_type=mol)
        self.table_model.set_records(records)
        if records:
            self.table_view.selectRow(0)
            self._update_preview(records[0])

    def _on_search_changed(self) -> None:
        self.refresh_table()

    def _get_selected_record(self):
        indexes = self.table_view.selectionModel().selectedRows()
        if indexes:
            row = indexes[0].row()
            if 0 <= row < len(self.table_model.records):
                return self.table_model.records[row]
        return None

    def _on_row_selected(self) -> None:
        rec = self._get_selected_record()
        if rec:
            self._update_preview(rec)

    def _update_preview(self, rec) -> None:
        # Load sequence data
        seq_str = rec.sequence or ""
        self.txt_seq_preview.setPlainText(
            f">{rec.accession_version} | {rec.organism} | {rec.molecule_type} | Length: {rec.length:,} bp\n\n"
            f"{seq_str[:5000]}" + ("\n... [truncated for display]" if len(seq_str) > 5000 else "")
        )

        # Metadata preview
        meta_lines = [
            f"Accession:       {rec.accession_version}",
            f"Database:        {rec.database_source}",
            f"Organism:        {rec.organism}",
            f"Molecule Type:   {rec.molecule_type}",
            f"Topology:        {rec.topology}",
            f"Length:          {rec.length:,} {'aa' if rec.molecule_type == 'PROTEIN' else 'bp'}",
            f"Description:     {rec.description}",
            f"SHA-256 Hash:    {rec.sha256_checksum or 'N/A'}",
            f"Retrieved:       {rec.retrieved_at}",
        ]
        self.txt_meta_preview.setPlainText("\n".join(meta_lines))

        # Annotations preview
        annos = [
            f"Record Features: {len(rec.features)} annotated features found.",
            "--------------------------------------------------"
        ]
        for f in rec.features[:25]:
            annos.append(f"• {f.feature_type.upper()}: [{f.start}..{f.end}] (strand: {f.strand}) - {f.qualifiers.get('gene', [''])[0] if f.qualifiers else ''}")
        if len(rec.features) > 25:
            annos.append(f"... and {len(rec.features) - 25} more features.")
        self.txt_anno_preview.setPlainText("\n".join(annos))

        # Update Donut Gauge & Composition
        if rec.molecule_type in ("DNA", "RNA", "GENOMIC", "MRNA") and seq_str:
            upper_s = seq_str.upper()
            total = len(upper_s) or 1
            a_cnt = upper_s.count("A")
            t_cnt = upper_s.count("T") + upper_s.count("U")
            g_cnt = upper_s.count("G")
            c_cnt = upper_s.count("C")
            gc_val = ((g_cnt + c_cnt) / total) * 100.0

            self.gauge_widget.set_gc(gc_val)
            self.lbl_comp_a.setText(f"A: {(a_cnt/total)*100.0:.1f}%")
            self.lbl_comp_t.setText(f"T: {(t_cnt/total)*100.0:.1f}%")
            self.lbl_comp_g.setText(f"G: {(g_cnt/total)*100.0:.1f}%")
            self.lbl_comp_c.setText(f"C: {(c_cnt/total)*100.0:.1f}%")
        else:
            self.gauge_widget.set_gc(0.0)
            self.lbl_comp_a.setText("A: N/A")
            self.lbl_comp_t.setText("T: N/A")
            self.lbl_comp_g.setText("G: N/A")
            self.lbl_comp_c.setText("C: N/A")

    def _on_open_workspace(self) -> None:
        rec = self._get_selected_record()
        if rec:
            self.open_in_workspace.emit(rec.id)
        else:
            QMessageBox.information(self, "No Selection", "Please select a record from the table.")

    def _on_send_to_tools(self) -> None:
        rec = self._get_selected_record()
        if rec:
            self.send_to_tools.emit(rec.id)
        else:
            QMessageBox.information(self, "No Selection", "Please select a record from the table.")

    def _on_send_to_phylo(self) -> None:
        rec = self._get_selected_record()
        if rec:
            self.send_to_phylo.emit(rec.id)
        else:
            QMessageBox.information(self, "No Selection", "Please select a record from the table.")

    def _on_check_remote_update(self) -> None:
        rec = self._get_selected_record()
        if not rec:
            QMessageBox.information(self, "No Selection", "Please select a record to check.")
            return

        from genetool.providers.ncbi import NCBIProvider
        prov = NCBIProvider()
        try:
            summary = prov.esummary("nuccore" if rec.molecule_type != "PROTEIN" else "protein", rec.accession)
            caption = summary.get("Caption", "")
            extra = summary.get("Extra", "")
            remote_ver = extra.split(".")[1] if "." in extra else None
            curr_ver = rec.version

            if remote_ver and curr_ver and int(remote_ver) > int(curr_ver):
                msg = (
                    f"New version found for {rec.accession}!\n"
                    f"Local version: {rec.accession_version}\n"
                    f"Remote version: {caption}\n\n"
                    "Downloading the new version will create a new distinct record without overwriting."
                )
                QMessageBox.information(self, "New Version Available", msg)
            else:
                QMessageBox.information(
                    self,
                    "Record Up-To-Date",
                    f"Record {rec.accession_version} is unchanged on remote database."
                )
        except Exception as e:
            QMessageBox.warning(self, "Check Failed", f"Could not contact remote provider: {e}")

    def _on_check_integrity(self) -> None:
        report = self.library.check_integrity()
        if report.is_intact:
            QMessageBox.information(
                self,
                "Integrity Verified",
                f"Library integrity check PASSED.\nAll {report.valid_records} records have valid, verified immutable raw files on disk."
            )
        else:
            err = (
                f"Integrity check found issues!\n"
                f"Valid records: {report.valid_records}/{report.total_records}\n"
                f"Missing files ({len(report.missing_files)}): {', '.join(report.missing_files[:5])}\n"
                f"Checksum mismatches ({len(report.checksum_mismatches)}): {', '.join(report.checksum_mismatches[:5])}"
            )
            QMessageBox.critical(self, "Integrity Check Failed", err)

    def _on_safe_delete(self) -> None:
        rec = self._get_selected_record()
        if not rec:
            QMessageBox.information(self, "No Selection", "Please select a record to delete.")
            return

        preview = self.library.db.preview_delete(rec.id)
        dlg = SafeDeleteDialog(preview, self)
        if dlg.exec():
            res = self.library.safe_delete(rec.id)
            if res.get("deleted", False):
                QMessageBox.information(self, "Deleted", f"Record {rec.accession_version} deleted from library.")
                self.refresh_table()
            else:
                QMessageBox.warning(self, "Delete Failed", f"Could not delete record: {res.get('reason')}")

    def _on_export(self) -> None:
        records = self.table_model.records
        if not records:
            QMessageBox.information(self, "No Records", "No records to export.")
            return

        file_path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export Library Records",
            "library_export",
            "FASTA Files (*.fasta);;CSV Summary (*.csv)"
        )
        if file_path:
            p = Path(file_path)
            if "fasta" in selected_filter.lower() or p.suffix.lower() == ".fasta":
                ExportService.export_fasta(records, p)
            else:
                ExportService.export_csv(records, None, p)
            QMessageBox.information(self, "Export Successful", f"Exported {len(records)} records to {p.name}.")
