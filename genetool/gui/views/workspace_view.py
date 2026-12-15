"""Sequence Workspace screen view for sequence inspection, editing, and feature derivation.
Styled with the botanical scientific design system (Deep Forest Green, Deep Teal, Blue Module Accent, Donut GC% gauge).
"""

from __future__ import annotations
from pathlib import Path
from typing import Optional
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QCursor
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTableView,
    QVBoxLayout,
    QWidget,
)
from genetool.core.models import Feature, MoleculeType, SequenceRecord
from genetool.core.sequence import gc_content, reverse_complement, validate_iupac
from genetool.gui.dialogs.library_picker_dialog import LibraryPickerDialog
from genetool.gui.models import FeatureTableModel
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
    ACCENT_SEQUENCE,
    BG_SEQUENCE,
    BORDER_SEQUENCE,
    STATUS_SUCCESS,
    STATUS_WARNING,
    STATUS_ERROR,
    CircularGaugeWidget,
)
from genetool.services.derivation_pipeline import DerivationPipeline
from genetool.services.export import ExportService
from genetool.services.library_service import LibraryService
from genetool.storage.project import Project


class WorkspaceView(QWidget):
    """Sequence Workspace view for examining records and initiating derivations."""

    send_to_tools = Signal(str, str)  # (record_id, feature_id_or_empty)

    def __init__(self, project: Project, parent=None):
        super().__init__(parent)
        self.project = project
        self.deriv_pipe = DerivationPipeline(project)
        self.current_record: Optional[SequenceRecord] = None
        self.display_as_rna = False
        self.display_rev_comp = False

        self._init_ui()

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(28, 20, 28, 20)
        main_layout.setSpacing(14)

        # ====================================================================
        # 1. Header Banner & Top Action Toolbar (Mockup 4)
        # ====================================================================
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(14)

        icon_box = QLabel()
        icon_box.setPixmap(icon("align", role="brand").pixmap(16, 16))
        themed(icon_box, """
            background-color: {BG_SEQUENCE};
            color: {ACCENT_SEQUENCE};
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

        lbl_head = QLabel("Sequence Workspace")
        themed(lbl_head, "font-size: {TEXT_XL}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; letter-spacing: -0.5px;")

        lbl_sub = QLabel("Inspect, edit, and analyze your sequence records with 0-based exact derivations")
        themed(lbl_sub, "color: {TEXT_SECONDARY}; font-size: {TEXT_BASE};")

        title_box.addWidget(lbl_head)
        title_box.addWidget(lbl_sub)
        hdr_row.addLayout(title_box)
        hdr_row.addStretch()

        # Action toolbar buttons: [+ New] [📂 Open] [💾 Save] [+ Add Sequence] [🗑 Remove] [✓ Validate]
        tb_layout = QHBoxLayout()
        tb_layout.setSpacing(6)

        btn_add = QPushButton("+ Add Sequence")
        btn_add.setObjectName("secondaryBtn")
        btn_add.clicked.connect(self._on_add_sequence)
        tb_layout.addWidget(btn_add)

        btn_save = icon_button("Save Record", "save")
        btn_save.setObjectName("secondaryBtn")
        btn_save.clicked.connect(self._on_save_record)
        tb_layout.addWidget(btn_save)

        btn_validate = icon_button("Validate IUPAC", "check")
        btn_validate.setObjectName("secondaryBtn")
        btn_validate.clicked.connect(self._on_validate_seq)
        tb_layout.addWidget(btn_validate)

        btn_use_lib = icon_button("Use Local Library", "library", role="on-dark")
        btn_use_lib.setObjectName("useLibraryBtn")
        btn_use_lib.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_use_lib.clicked.connect(self._on_use_library)
        tb_layout.addWidget(btn_use_lib)

        hdr_row.addLayout(tb_layout)
        main_layout.addLayout(hdr_row)

        # ====================================================================
        # 2. Main Workstation Splitter: Left Sidebar + Right Editor
        # ====================================================================
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left Panel: Sequence List & Statistics Card
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(12)

        # Sequence Selection Card
        seq_card = QFrame()
        seq_card.setObjectName("workspaceSeqCard")
        themed(seq_card, """
            QFrame#workspaceSeqCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 12px;
                padding: {SPACE_3};
            }}
            QFrame#workspaceSeqCard QLabel {{
                background: transparent;
                border: none;
                padding: 0px;
            }}
        """)
        s_layout = QVBoxLayout(seq_card)
        s_layout.setContentsMargins(4, 4, 4, 4)
        s_layout.setSpacing(8)

        lbl_seq_title = QLabel("Available Sequences")
        themed(lbl_seq_title, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        s_layout.addWidget(lbl_seq_title)

        self.table_seqs = QTableWidget()
        self.table_seqs.setObjectName("workspaceSeqTable")
        self.table_seqs.setColumnCount(3)
        self.table_seqs.setHorizontalHeaderLabels(["Accession", "Type", "Length"])
        self.table_seqs.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table_seqs.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table_seqs.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table_seqs.verticalHeader().setDefaultSectionSize(26)
        self.table_seqs.verticalHeader().setVisible(False)
        self.table_seqs.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table_seqs.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table_seqs.setAlternatingRowColors(True)
        self.table_seqs.setMinimumHeight(180)
        themed(self.table_seqs, """
            QTableWidget#workspaceSeqTable {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
                gridline-color: transparent;
            }}
            QTableWidget#workspaceSeqTable::item {{
                padding: {SPACE_1} {SPACE_2};
                border-bottom: 1px solid {GRID_LINE};
            }}
            QTableWidget#workspaceSeqTable::item:selected {{
                background-color: {SELECTION_BG};
                color: {TEXT_BRAND};
                font-weight: {WEIGHT_MEDIUM};
            }}
        """)
        self.table_seqs.itemSelectionChanged.connect(self._on_table_row_changed)
        s_layout.addWidget(self.table_seqs)

        btn_refresh_list = icon_button("Refresh Sequences", "refresh")
        btn_refresh_list.setObjectName("secondaryBtn")
        btn_refresh_list.clicked.connect(self.reload_record_list)
        s_layout.addWidget(btn_refresh_list)

        left_layout.addWidget(seq_card, stretch=3)

        # Sequence Statistics Card with Circular GC Gauge (Mockup 4)
        stats_card = QFrame()
        stats_card.setObjectName("workspaceStatsCard")
        themed(stats_card, """
            QFrame#workspaceStatsCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 12px;
                padding: {SPACE_3};
            }}
            QFrame#workspaceStatsCard QLabel {{
                background: transparent;
                border: none;
                padding: 0px;
            }}
        """)
        st_layout = QVBoxLayout(stats_card)
        st_layout.setContentsMargins(4, 4, 4, 4)
        st_layout.setSpacing(8)

        lbl_stat_title = QLabel("Sequence Statistics")
        themed(lbl_stat_title, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        st_layout.addWidget(lbl_stat_title)

        # Circular Gauge
        gauge_box = QHBoxLayout()
        gauge_box.addStretch()
        self.workspace_gauge = CircularGaugeWidget(gc_pct=38.7, size=105)
        gauge_box.addWidget(self.workspace_gauge)
        gauge_box.addStretch()
        st_layout.addLayout(gauge_box)

        # Statistics Metrics - explicitly styled badges with no vertical text clipping
        self.lbl_stat_len = QLabel("Length: -")
        self.lbl_stat_gc = QLabel("GC Content: -")
        self.lbl_stat_a = QLabel("A: -")
        self.lbl_stat_t = QLabel("T: -")
        self.lbl_stat_g = QLabel("G: -")
        self.lbl_stat_c = QLabel("C: -")
        stat_badge_style = """
            QLabel {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                padding: 4px 8px;
                font-size: {TEXT_XS};
                font-weight: {WEIGHT_STRONG};
                color: {TEXT_PRIMARY};
                min-height: 22px;
            }}
        """
        for lbl in (self.lbl_stat_len, self.lbl_stat_gc, self.lbl_stat_a, self.lbl_stat_t, self.lbl_stat_g, self.lbl_stat_c):
            themed(lbl, stat_badge_style)

        metrics_grid = QGridLayout()
        metrics_grid.setSpacing(6)
        metrics_grid.addWidget(self.lbl_stat_len, 0, 0, 1, 2)
        metrics_grid.addWidget(self.lbl_stat_gc, 1, 0, 1, 2)
        metrics_grid.addWidget(self.lbl_stat_a, 2, 0)
        metrics_grid.addWidget(self.lbl_stat_t, 2, 1)
        metrics_grid.addWidget(self.lbl_stat_g, 3, 0)
        metrics_grid.addWidget(self.lbl_stat_c, 3, 1)
        st_layout.addLayout(metrics_grid)

        # Validation pill status
        self.lbl_val_pill = QLabel("● Validated: Ready")
        themed(self.lbl_val_pill, """
            color: {SUCCESS_TEXT_DEEP};
            background-color: {SELECTION_BG};
            font-size: {TEXT_XS};
            font-weight: {WEIGHT_STRONG};
            padding: {SPACE_1} {SPACE_3};
            border-radius: 8px;
            border: 1px solid {MINT_BG};
            min-height: 20px;
        """)
        self.lbl_val_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        st_layout.addWidget(self.lbl_val_pill)

        left_layout.addWidget(stats_card, stretch=2)
        splitter.addWidget(left_widget)

        # Right Panel: Tabs (Sequence View, Statistics, Annotations, Translation)
        right_card = QFrame()
        right_card.setObjectName("workspaceRightCard")
        themed(right_card, """
            QFrame#workspaceRightCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 12px;
                padding: {SPACE_3};
            }}
            QFrame#workspaceRightCard QLabel {{
                background: transparent;
                border: none;
                padding: 0px;
            }}
        """)
        r_layout = QVBoxLayout(right_card)
        r_layout.setContentsMargins(0, 0, 0, 0)
        r_layout.setSpacing(10)

        # Tab widget
        self.editor_tabs = QTabWidget()

        # Tab 1: Sequence View
        tab_seq = QWidget()
        ts_layout = QVBoxLayout(tab_seq)
        ts_layout.setContentsMargins(4, 8, 4, 4)
        ts_layout.setSpacing(8)

        # Editor toolbar
        ed_tools = QHBoxLayout()
        ed_tools.setSpacing(8)

        self.btn_dna_rna = QPushButton("Toggle DNA ↔ RNA")
        self.btn_dna_rna.setObjectName("secondaryBtn")
        self.btn_dna_rna.clicked.connect(self._on_toggle_rna)
        ed_tools.addWidget(self.btn_dna_rna)

        self.btn_rev_comp = QPushButton("Reverse Complement")
        self.btn_rev_comp.setObjectName("secondaryBtn")
        self.btn_rev_comp.clicked.connect(self._on_toggle_rev_comp)
        ed_tools.addWidget(self.btn_rev_comp)

        btn_copy = icon_button("Copy Sequence", "clipboard", role="on-dark")
        btn_copy.setObjectName("secondaryBtn")
        btn_copy.clicked.connect(self._on_copy_seq)
        ed_tools.addWidget(btn_copy)

        btn_tools = QPushButton("Send to Tools →")
        themed(btn_tools, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_4};
                font-weight: {WEIGHT_MEDIUM};
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        btn_tools.clicked.connect(self._on_send_to_tools)
        ed_tools.addWidget(btn_tools)

        ed_tools.addStretch()
        ts_layout.addLayout(ed_tools)

        # Sequence Monospace Text View with Cascadia Mono
        self.txt_seq = QPlainTextEdit()
        themed(self.txt_seq, """
            QPlainTextEdit {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                font-family: 'Cascadia Mono', 'Consolas', monospace;
                font-size: {TEXT_BASE};
                line-height: 1.5;
                padding: {SPACE_3};
                color: {TEXT_PRIMARY};
            }}
        """)
        ts_layout.addWidget(self.txt_seq)
        self.editor_tabs.addTab(tab_seq, "Sequence View")

        # Tab 2: Feature Annotations
        tab_feat = QWidget()
        tf_layout = QVBoxLayout(tab_feat)
        tf_layout.setContentsMargins(4, 8, 4, 4)

        self.table_features = QTableView()
        self.feat_model = FeatureTableModel()
        self.table_features.setModel(self.feat_model)
        self.table_features.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table_features.verticalHeader().setDefaultSectionSize(28)
        self.table_features.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        tf_layout.addWidget(self.table_features)
        self.editor_tabs.addTab(tab_feat, "Annotations && Features")

        # Tab 3: Detailed Statistics & Composition
        tab_st = QWidget()
        tst_layout = QVBoxLayout(tab_st)
        self.txt_detailed_stats = QPlainTextEdit()
        self.txt_detailed_stats.setReadOnly(True)
        themed(self.txt_detailed_stats, """
            background-color: {SURFACE_APP};
            border: 1px solid {BORDER_DEFAULT};
            border-radius: 6px;
            font-family: 'Consolas', monospace;
            font-size: {TEXT_SM};
            padding: {SPACE_3};
        """)
        tst_layout.addWidget(self.txt_detailed_stats)
        self.editor_tabs.addTab(tab_st, "Detailed Statistics")

        r_layout.addWidget(self.editor_tabs)
        splitter.addWidget(right_card)

        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)
        main_layout.addWidget(splitter, stretch=1)

        self.reload_record_list()

    def reload_record_list(self) -> None:
        records = self.project.db.list_records()
        self.table_seqs.setRowCount(len(records))
        self.cached_records = records

        for row, rec in enumerate(records):
            item_id = QTableWidgetItem(rec.accession_version or rec.id)
            item_type = QTableWidgetItem(str(rec.molecule_type or "DNA"))
            item_len = QTableWidgetItem(f"{rec.length:,}")
            self.table_seqs.setItem(row, 0, item_id)
            self.table_seqs.setItem(row, 1, item_type)
            self.table_seqs.setItem(row, 2, item_len)

        if records:
            self.table_seqs.selectRow(0)
            self._load_record(records[0])
        else:
            self.txt_seq.setPlainText("No sequence records in project. Fetch sequences or import records to view.")

    def _on_table_row_changed(self) -> None:
        rows = self.table_seqs.selectionModel().selectedRows()
        if rows:
            idx = rows[0].row()
            if 0 <= idx < len(self.cached_records):
                self._load_record(self.cached_records[idx])

    def set_active_record(self, record_id: str) -> None:
        self.load_record_by_id(record_id)

    def load_record_by_id(self, record_id: str) -> None:
        self.reload_record_list()
        for row, rec in enumerate(self.cached_records):
            if rec.id == record_id or rec.accession_version == record_id or rec.accession == record_id:
                self.table_seqs.selectRow(row)
                self._load_record(rec)
                return

    def _on_use_library(self) -> None:
        dlg = LibraryPickerDialog(self, title="Select Record from Local Library", multi_select=False)
        if dlg.exec():
            record_id = dlg.selected_record_id()
            if record_id:
                svc = LibraryService()
                rec = svc.get_record(record_id)
                if rec:
                    self.project.db.save_record(rec)
                self.load_record_by_id(record_id)

    def _load_record(self, record: SequenceRecord) -> None:
        self.current_record = record
        self.display_as_rna = False
        self.display_rev_comp = False

        seq = record.sequence or ""
        self._format_and_display_sequence(seq)

        # Update Features Table
        self.feat_model.set_features(record.features)

        # Calculate Statistics & Donut Gauge
        if record.molecule_type != MoleculeType.PROTEIN and seq:
            upper_s = seq.upper()
            total = len(upper_s) or 1
            a_cnt = upper_s.count("A")
            t_cnt = upper_s.count("T") + upper_s.count("U")
            g_cnt = upper_s.count("G")
            c_cnt = upper_s.count("C")
            gc_pct_val = ((g_cnt + c_cnt) / total) * 100.0

            self.workspace_gauge.set_gc(gc_pct_val)
            self.lbl_stat_len.setText(f"Length: {len(seq):,} bp")
            self.lbl_stat_gc.setText(f"GC Content: {gc_pct_val:.1f}%")
            self.lbl_stat_a.setText(f"A: {(a_cnt/total)*100.0:.1f}% ({a_cnt:,})")
            self.lbl_stat_t.setText(f"T: {(t_cnt/total)*100.0:.1f}% ({t_cnt:,})")
            self.lbl_stat_g.setText(f"G: {(g_cnt/total)*100.0:.1f}% ({g_cnt:,})")
            self.lbl_stat_c.setText(f"C: {(c_cnt/total)*100.0:.1f}% ({c_cnt:,})")

            # Detailed statistics tab text
            detailed = [
                f"RECORD: {record.accession_version} ({record.organism})",
                f"LENGTH: {len(seq):,} bp",
                f"GC CONTENT: {gc_pct_val:.2f}%",
                "--------------------------------------------------",
                f"A: {a_cnt:,} ({(a_cnt/total)*100.0:.2f}%)",
                f"T: {t_cnt:,} ({(t_cnt/total)*100.0:.2f}%)",
                f"G: {g_cnt:,} ({(g_cnt/total)*100.0:.2f}%)",
                f"C: {c_cnt:,} ({(c_cnt/total)*100.0:.2f}%)",
                f"Ambiguous / IUPAC N: {upper_s.count('N')}",
                "--------------------------------------------------",
                f"Annotated Features: {len(record.features)}",
                f"Topology: {record.topology}",
                f"Database Source: {record.database_source}"
            ]
            self.txt_detailed_stats.setPlainText("\n".join(detailed))

            # Validate IUPAC
            valid, unknown = validate_iupac(seq, record.molecule_type)
            if valid:
                self.lbl_val_pill.setText("● Validated: IUPAC Standard")
                themed(self.lbl_val_pill, "color: {SUCCESS_TEXT_DEEP}; background-color: {SELECTION_BG}; border: 1px solid {MINT_BG}; font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; padding: {SPACE_1} {SPACE_3}; border-radius: 8px; min-height: 20px;")
            else:
                self.lbl_val_pill.setText(f"● Warning: {len(unknown)} Issues")
                themed(self.lbl_val_pill, "color: {STATUS_WARNING}; background-color: {BORDER_PROTEIN}; border: 1px solid {WARN_BORDER_SOFT}; font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; padding: {SPACE_1} {SPACE_3}; border-radius: 8px; min-height: 20px;")
        else:
            self.workspace_gauge.set_gc(0.0)
            self.lbl_stat_len.setText(f"Length: {len(seq):,} aa")
            self.lbl_stat_gc.setText("GC Content: N/A (Protein)")
            self.lbl_stat_a.setText("A: N/A")
            self.lbl_stat_t.setText("T: N/A")
            self.lbl_stat_g.setText("G: N/A")
            self.lbl_stat_c.setText("C: N/A")
            self.lbl_val_pill.setText("● Validated: Amino Acid Sequence")
            themed(self.lbl_val_pill, "color: {BRAND_TEAL}; background-color: {SELECTION_BG}; border: 1px solid {MINT_BG}; font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; padding: {SPACE_1} {SPACE_3}; border-radius: 8px; min-height: 20px;")

    def _format_and_display_sequence(self, raw_seq: str) -> None:
        seq = raw_seq
        if self.display_as_rna:
            seq = seq.replace("T", "U").replace("t", "u")
        if self.display_rev_comp:
            seq = reverse_complement(seq)

        # Format with line numbers (Mockup 4 style: 1, 61, 121, 181...)
        lines = []
        chunk_size = 60
        for i in range(0, len(seq), chunk_size):
            chunk = seq[i : i + chunk_size]
            spaced = " ".join([chunk[j : j + 10] for j in range(0, len(chunk), 10)])
            line_num = str(i + 1).rjust(6, " ")
            lines.append(f"{line_num}  {spaced}")

        self.txt_seq.setPlainText("\n".join(lines) if lines else "")

    def _on_toggle_rna(self) -> None:
        if not self.current_record or not self.current_record.sequence:
            return
        self.display_as_rna = not self.display_as_rna
        self._format_and_display_sequence(self.current_record.sequence)

    def _on_toggle_rev_comp(self) -> None:
        if not self.current_record or not self.current_record.sequence:
            return
        self.display_rev_comp = not self.display_rev_comp
        self._format_and_display_sequence(self.current_record.sequence)

    def _on_copy_seq(self) -> None:
        if self.current_record and self.current_record.sequence:
            from PySide6.QtWidgets import QApplication
            QApplication.clipboard().setText(self.current_record.sequence)
            QMessageBox.information(self, "Copied", "Full sequence copied to clipboard.")

    def _on_validate_seq(self) -> None:
        if not self.current_record:
            return
        valid, unknowns = validate_iupac(self.current_record.sequence or "", self.current_record.molecule_type)
        if valid:
            QMessageBox.information(self, "Validation Passed", "Sequence complies 100% with IUPAC molecular alphabet.")
        else:
            QMessageBox.warning(self, "Validation Issues", f"Found {len(unknowns)} non-standard characters: {', '.join(unknowns)}")

    def _on_send_to_tools(self) -> None:
        if self.current_record:
            self.send_to_tools.emit(self.current_record.id, "")

    def _on_add_sequence(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "Import Sequence File", "", "FASTA / GenBank Files (*.fasta *.fa *.gb *.gbk);;All Files (*)")
        if file_path:
            p = Path(file_path)
            content = p.read_text(encoding="utf-8", errors="replace")
            from genetool.core.parsers.fasta import parse_fasta
            recs = parse_fasta(content)
            for r in recs:
                self.project.db.save_record(r)
            self.reload_record_list()
            QMessageBox.information(self, "Import Complete", f"Imported {len(recs)} sequence records.")

    def _on_save_record(self) -> None:
        if self.current_record:
            self.project.db.save_record(self.current_record)
            QMessageBox.information(self, "Record Saved", f"Record {self.current_record.accession_version} saved to project.")
