"""Genome-Wide Primer Specificity Screening View for GeneTool.

Provides an interactive 5-stage workflow:
1. Reference Genome Management
2. Primer Panel Import & Validation
3. Search Configuration & Backend Setup
4. Screening Results & Evidence Inspector
5. Audit & Compliance Export
"""

from __future__ import annotations
import os
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, QThread, Signal, Slot
from PySide6.QtGui import QColor, QCursor, QFont
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from genetool.gui.icons import icon, icon_button
from genetool.gui.layout_utils import scrollable
from genetool.gui.theme import themed
from genetool.gui.theme import (
    BRAND_EMERALD,
    BRAND_FOREST,
    BRAND_MINT,
    BRAND_SAGE,
    BRAND_TEAL,
    BORDER_DEFAULT,
    SURFACE_APP,
    SURFACE_CARD,
    SURFACE_SAGE,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    STATUS_ERROR,
    STATUS_SUCCESS,
    STATUS_WARNING,
)
from genetool.services.task_manager import AppTaskManager
from genetool.specificity.audit_exporter import AuditExporter
from genetool.specificity.indexing.base import BaseSearchBackend
from genetool.specificity.indexing.factory import SearchBackendFactory
from genetool.specificity.models import (
    CandidateAmplicon,
    PrimerHit,
    PrimerPair,
    PrimerRecord,
    PrimerRole,
    PrimerSpecificitySummary,
    ReferenceGenomeMetadata,
    ScreeningResultStatus,
    SearchConfiguration,
    SpecificityRunManifest,
)
from genetool.specificity.panel_importer import PanelImporter, PanelValidationResult
from genetool.specificity.reference_manager import (
    NCBI_GRCH38_REFSEQ_PRIMARY_URL,
    ReferenceGenomeManager,
    get_reference_genomes_dir,
)
from genetool.specificity.screening_engine import SpecificityScreeningEngine
from genetool.storage.paths import normalize_long_path


class SpecificityWorkerThread(QThread):
    """Background worker for long-running indexing, downloads, and in-silico PCR searches."""

    progress_sig = Signal(float, str)
    finished_sig = Signal(object)
    error_sig = Signal(str)

    def __init__(self, target_fn, *args, **kwargs):
        super().__init__()
        self.target_fn = target_fn
        self.args = args
        self.kwargs = kwargs
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        try:
            res = self.target_fn(
                *self.args,
                progress_callback=self._on_progress,
                is_cancelled=lambda: self._is_cancelled,
                **self.kwargs,
            )
            self.finished_sig.emit(res)
        except Exception as e:
            self.error_sig.emit(str(e))

    def _on_progress(self, pct: float, msg: str):
        self.progress_sig.emit(pct, msg)


class SpecificityView(QWidget):
    """Primary GUI container for Genome-Wide Primer Specificity Screening."""

    def __init__(self, project_dir: Optional[Path] = None, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.project_dir = project_dir or Path.cwd()
        self.ref_manager = ReferenceGenomeManager()
        self.current_reference: Optional[ReferenceGenomeMetadata] = None
        self.current_primers: List[PrimerRecord] = []
        self.current_pairs: List[PrimerPair] = []
        self.current_hits: List[PrimerHit] = []
        self.current_amplicons: List[CandidateAmplicon] = []
        self.current_summaries: List[PrimerSpecificitySummary] = []
        self.current_manifest: Optional[SpecificityRunManifest] = None
        self.worker: Optional[SpecificityWorkerThread] = None

        self._init_ui()
        self._populate_references()
        self._check_and_load_default_panel()
        self._check_ucsc_status()

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 16, 20, 16)
        main_layout.setSpacing(12)

        # 1. Header Banner
        header = QFrame()
        header.setObjectName("specHeader")
        themed(header, """
            QFrame#specHeader {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 10px;
                padding: {SPACE_3} {SPACE_5};
            }}
        """)
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(0, 0, 0, 0)
        h_layout.setSpacing(12)

        lbl_icon = QLabel()
        lbl_icon.setPixmap(icon("target", role="brand").pixmap(16, 16))
        lbl_icon.setStyleSheet("font-size: 22px;")
        h_layout.addWidget(lbl_icon)

        t_col = QVBoxLayout()
        t_col.setSpacing(2)
        lbl_title = QLabel("Genome-Wide Primer Specificity Screening")
        themed(lbl_title, "font-size: {TEXT_MD}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
        lbl_sub = QLabel(
            "Evaluate cancer hotspot PCR panels against complete human GRCh38 reference genomes with in-silico PCR and audit reporting."
        )
        themed(lbl_sub, "font-size: {TEXT_XS}; color: {TEXT_SECONDARY};")
        t_col.addWidget(lbl_title)
        t_col.addWidget(lbl_sub)
        h_layout.addLayout(t_col)
        h_layout.addStretch()

        self.lbl_global_status = QLabel("● Ready")
        themed(self.lbl_global_status, """
            background-color: {BRAND_MINT};
            color: {TEXT_BRAND};
            font-size: {TEXT_XS};
            font-weight: {WEIGHT_STRONG};
            padding: {SPACE_1} {SPACE_3};
            border-radius: 6px;
            border: 1px solid {BRAND_SAGE};
        """)
        h_layout.addWidget(self.lbl_global_status)
        main_layout.addWidget(header)

        # 2. Stage Progress Bar / Tab Bar
        self.stage_tabs = QTabWidget()
        themed(self.stage_tabs, """
            QTabWidget::pane {{
                border: 1px solid {BORDER_DEFAULT};
                background: {SURFACE_CARD};
                border-radius: 8px;
            }}
            QTabBar::tab {{
                background: {SURFACE_SAGE};
                color: {TEXT_SECONDARY};
                font-size: {TEXT_SM};
                font-weight: {WEIGHT_STRONG};
                padding: {SPACE_2} {SPACE_5};
                margin-right: {SPACE_1};
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
            }}
            QTabBar::tab:selected {{
                background: {BRAND_FOREST};
                color: {TEXT_ON_DARK};
            }}
            QTabBar::tab:hover:!selected {{
                background: {MINT_SOFT};
                color: {TEXT_BRAND};
            }}
        """)

        # Build 5 stages
        self.stage1_widget = self._create_stage1_reference()
        self.stage2_widget = self._create_stage2_panel()
        self.stage3_widget = self._create_stage3_search()
        self.stage4_widget = self._create_stage4_results()
        self.stage5_widget = self._create_stage5_audit()

        # Each stage scrolls: these panels are taller than the window on a
        # laptop screen, and without this Qt squeezes fixed-height children
        # until they overlap.
        self.stage_tabs.addTab(scrollable(self.stage1_widget), "1. Reference Genome")
        self.stage_tabs.addTab(scrollable(self.stage2_widget), "2. Primer Panel")
        self.stage_tabs.addTab(scrollable(self.stage3_widget), "3. Search Configuration")
        self.stage_tabs.addTab(scrollable(self.stage4_widget), "4. Screening Results")
        self.stage_tabs.addTab(scrollable(self.stage5_widget), "5. Audit and Export")

        main_layout.addWidget(self.stage_tabs)

        # Bottom Progress Console (Global)
        self.progress_frame = QFrame()
        self.progress_frame.setObjectName("progressFrame")
        themed(self.progress_frame, """
            QFrame#progressFrame {{ background-color: {SURFACE_APP}; border: 1px solid {BORDER_DEFAULT}; border-radius: 8px; padding: {SPACE_2} {SPACE_3}; }}
        """)
        pf_layout = QVBoxLayout(self.progress_frame)
        pf_layout.setContentsMargins(6, 4, 6, 4)
        pf_layout.setSpacing(6)

        pr_row = QHBoxLayout()
        pr_row.setSpacing(10)
        self.lbl_task_desc = QLabel("System idle.")
        themed(self.lbl_task_desc, "font-size: {TEXT_XS}; font-weight: {WEIGHT_MEDIUM}; color: {TEXT_PRIMARY};")
        pr_row.addWidget(self.lbl_task_desc)
        pr_row.addStretch()

        self.btn_cancel = QPushButton("Cancel Operation")
        self.btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #FEE2E2;
                color: #991B1B;
                border: 1px solid #F87171;
                border-radius: 4px;
                padding: 4px 12px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #EF4444;
                color: #FFFFFF;
            }
        """)
        self.btn_cancel.clicked.connect(self._on_cancel_task)
        self.btn_cancel.hide()
        pr_row.addWidget(self.btn_cancel)
        pf_layout.addLayout(pr_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        # A slim track: too short to print a percentage inside it legibly.
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(12)
        themed(self.progress_bar, """
            QProgressBar {{
                background-color: {NEUTRAL_BORDER};
                border-radius: 6px;
                text-align: center;
                font-size: {TEXT_XS};
            }}
            QProgressBar::chunk {{
                background-color: {BRAND_EMERALD};
                border-radius: 6px;
            }}
        """)
        pf_layout.addWidget(self.progress_bar)
        main_layout.addWidget(self.progress_frame)

    # =========================================================================
    # STAGE 1: Reference Genome Management
    # =========================================================================
    def _create_stage1_reference(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        # Source Selection Card
        card = QFrame()
        card.setObjectName("card")
        themed(card, """
            QFrame#card {{ background-color: {SURFACE_APP}; border: 1px solid {BORDER_DEFAULT}; border-radius: 8px; padding: {SPACE_3}; }}
        """)
        c_layout = QVBoxLayout(card)
        c_layout.setSpacing(10)

        lbl_section = QLabel("SELECT OR DOWNLOAD COMPLETE REFERENCE GENOME")
        themed(lbl_section, "font-size: {TEXT_SM}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
        c_layout.addWidget(lbl_section)

        # Mode Selection Row
        mode_box = QHBoxLayout()
        mode_box.setSpacing(16)
        lbl_mode = QLabel("Acquisition Mode:")
        themed(lbl_mode, "font-weight: {WEIGHT_STRONG}; font-size: {TEXT_XS}; color: {TEXT_PRIMARY};")
        self.radio_mode_local = QRadioButton("Local reference — genome-wide (recommended)")
        self.radio_mode_local.setChecked(True)
        self.radio_mode_ucsc = QRadioButton("UCSC-assisted — specific locus intervals")
        mode_box.addWidget(lbl_mode)
        mode_box.addWidget(self.radio_mode_local)
        mode_box.addWidget(self.radio_mode_ucsc)
        mode_box.addStretch()

        self.lbl_ucsc_pill = QLabel("UCSC API: Checking...")
        themed(self.lbl_ucsc_pill, "font-size: {TEXT_XS}; font-weight: {WEIGHT_MEDIUM}; color: {TEXT_MUTED}; background: {NEUTRAL_BG}; border-radius: 4px; padding: {SPACE_1} {SPACE_2};")
        mode_box.addWidget(self.lbl_ucsc_pill)
        c_layout.addLayout(mode_box)

        # Existing Registered Genomes Dropdown
        row_sel = QHBoxLayout()
        row_sel.setSpacing(10)
        lbl_pick = QLabel("Registered References:")
        themed(lbl_pick, "font-weight: {WEIGHT_MEDIUM}; font-size: {TEXT_SM}; color: {TEXT_PRIMARY};")
        self.combo_references = QComboBox()
        self.combo_references.setMinimumWidth(240)
        self.combo_references.currentIndexChanged.connect(self._on_reference_selected)
        row_sel.addWidget(lbl_pick)
        row_sel.addWidget(self.combo_references, 1)
        c_layout.addLayout(row_sel)

        # The four acquisition buttons get their own row: on one line with the
        # combo they pushed the card wider than the window.
        row_actions = QHBoxLayout()
        row_actions.setSpacing(8)

        btn_browse = icon_button("Browse Local FASTA...", "folder", role="on-dark")
        themed(btn_browse, "background: {PRIMARY_FILL}; color: {TEXT_ON_DARK}; font-weight: {WEIGHT_MEDIUM}; padding: {SPACE_2} {SPACE_3}; border-radius: 6px; font-size: {TEXT_XS};")
        btn_browse.clicked.connect(self._on_browse_local_reference)
        row_actions.addWidget(btn_browse)

        btn_dl = icon_button("NCBI GRCh38.p14", "download", role="on-dark")
        themed(btn_dl, "background: {ACCENT_GREEN_FILL}; color: {TEXT_ON_DARK}; font-weight: {WEIGHT_MEDIUM}; padding: {SPACE_2} {SPACE_3}; border-radius: 6px; font-size: {TEXT_XS};")
        btn_dl.clicked.connect(self._on_guided_download_grch38)
        row_actions.addWidget(btn_dl)

        btn_dl_ucsc = icon_button("UCSC hg38 BigZips", "download", role="on-dark")
        themed(btn_dl_ucsc, "background: {ACCENT_CYAN_FILL}; color: {TEXT_ON_DARK}; font-weight: {WEIGHT_MEDIUM}; padding: {SPACE_2} {SPACE_3}; border-radius: 6px; font-size: {TEXT_XS};")
        btn_dl_ucsc.clicked.connect(self._on_guided_download_ucsc_hg38)
        row_actions.addWidget(btn_dl_ucsc)

        btn_fetch_ucsc = icon_button("Fetch UCSC Intervals...", "globe", role="on-dark")
        themed(btn_fetch_ucsc, "background: {ACCENT_VIOLET_FILL}; color: {TEXT_ON_DARK}; font-weight: {WEIGHT_MEDIUM}; padding: {SPACE_2} {SPACE_3}; border-radius: 6px; font-size: {TEXT_XS};")
        btn_fetch_ucsc.clicked.connect(self._on_fetch_ucsc_intervals)
        row_actions.addWidget(btn_fetch_ucsc)
        row_actions.addStretch()

        c_layout.addLayout(row_actions)

        layout.addWidget(card)

        # Reference Metadata Details Card
        self.ref_details_card = QFrame()
        self.ref_details_card.setObjectName("refDetailsCard")
        themed(self.ref_details_card, """
            QFrame#refDetailsCard {{ background-color: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 8px; padding: {SPACE_4}; }}
        """)
        rd_layout = QVBoxLayout(self.ref_details_card)
        rd_layout.setSpacing(8)

        lbl_md_title = QLabel("CURRENT REFERENCE ASSEMBLY METADATA")
        themed(lbl_md_title, "font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND}; letter-spacing: 0.5px;")
        rd_layout.addWidget(lbl_md_title)

        self.txt_ref_metadata = QTextEdit()
        self.txt_ref_metadata.setReadOnly(True)
        self.txt_ref_metadata.setFixedHeight(120)
        self.txt_ref_metadata.setFont(QFont("Consolas", 10))
        themed(self.txt_ref_metadata, "background: {SURFACE_APP}; border: 1px solid {BORDER_DEFAULT}; border-radius: 6px; padding: {SPACE_2};")
        rd_layout.addWidget(self.txt_ref_metadata)

        # Index verification card
        idx_row = QHBoxLayout()
        idx_row.setSpacing(12)
        self.lbl_index_status = QLabel("Index Status: Not Checked")
        themed(self.lbl_index_status, "font-weight: {WEIGHT_STRONG}; font-size: {TEXT_SM}; color: {TEXT_SECONDARY};")
        idx_row.addWidget(self.lbl_index_status)
        idx_row.addStretch()

        self.btn_build_index = icon_button("Build / Verify Search Index", "bolt", role="on-dark")
        themed(self.btn_build_index, "background: {BRAND_FOREST}; color: {TEXT_ON_DARK}; font-weight: {WEIGHT_STRONG}; padding: {SPACE_2} {SPACE_4}; border-radius: 6px;")
        self.btn_build_index.clicked.connect(self._on_build_or_verify_index)
        idx_row.addWidget(self.btn_build_index)
        rd_layout.addLayout(idx_row)

        layout.addWidget(self.ref_details_card)
        layout.addStretch()

        # Step navigation buttons
        nav_row = QHBoxLayout()
        nav_row.addStretch()
        btn_next = QPushButton("Proceed to Primer Panel →")
        themed(btn_next, "background: {BRAND_FOREST}; color: {TEXT_ON_DARK}; font-weight: {WEIGHT_STRONG}; padding: {SPACE_2} {SPACE_5}; border-radius: 6px;")
        btn_next.clicked.connect(lambda: self.stage_tabs.setCurrentIndex(1))
        nav_row.addWidget(btn_next)
        layout.addLayout(nav_row)

        return w

    # =========================================================================
    # STAGE 2: Primer Panel Import & Validation
    # =========================================================================
    def _create_stage2_panel(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        # Actions Row
        act_row = QHBoxLayout()
        act_row.setSpacing(10)

        btn_import = icon_button("Import Panel (CSV / TSV / FASTA)...", "folder", role="on-dark")
        themed(btn_import, "background: {PRIMARY_FILL}; color: {TEXT_ON_DARK}; font-weight: {WEIGHT_MEDIUM}; padding: {SPACE_2} {SPACE_4}; border-radius: 6px;")
        btn_import.clicked.connect(self._on_import_panel_file)
        act_row.addWidget(btn_import)

        btn_load_crc = icon_button("Load CRC Cancer Hotspots Panel (KRAS/BRAF/NRAS/PIK3CA)", "dna", role="on-dark")
        themed(btn_load_crc, "background: {ACCENT_CYAN_FILL}; color: {TEXT_ON_DARK}; font-weight: {WEIGHT_MEDIUM}; padding: {SPACE_2} {SPACE_4}; border-radius: 6px;")
        btn_load_crc.clicked.connect(self._on_load_builtin_crc_panel)
        act_row.addWidget(btn_load_crc)

        btn_tpl = icon_button("Download CSV Template", "file")
        themed(btn_tpl, "background: transparent; color: {BRAND_TEAL}; border: 1px solid {BORDER_DEFAULT}; font-weight: {WEIGHT_MEDIUM}; padding: {SPACE_2} {SPACE_4}; border-radius: 6px;")
        btn_tpl.clicked.connect(self._on_download_csv_template)
        act_row.addWidget(btn_tpl)

        act_row.addStretch()
        layout.addLayout(act_row)

        # Validation Stat Cards
        stat_bar = QHBoxLayout()
        stat_bar.setSpacing(10)

        self.pill_primers = self._create_stat_pill("PRIMERS", "0 oligos", BRAND_MINT, BRAND_FOREST)
        self.pill_pairs = self._create_stat_pill("PAIRS", "0 assays", "#EFF6FF", "#1D4ED8")
        self.pill_duplicates = self._create_stat_pill("DUPLICATE IDS", "0", "#FEF3C7", "#B45309")
        self.pill_warnings = self._create_stat_pill("WARNINGS", "0", "#FEE2E2", "#B91C1C")

        stat_bar.addWidget(self.pill_primers)
        stat_bar.addWidget(self.pill_pairs)
        stat_bar.addWidget(self.pill_duplicates)
        stat_bar.addWidget(self.pill_warnings)
        layout.addLayout(stat_bar)

        # Search Filter
        sf_row = QHBoxLayout()
        sf_row.setSpacing(10)
        self.txt_filter_primers = QLineEdit()
        self.txt_filter_primers.setPlaceholderText("Filter primers by Primer ID, Pair ID, Gene, or Variant...")
        self.txt_filter_primers.addAction(icon("search", role="muted"), QLineEdit.ActionPosition.LeadingPosition)
        themed(self.txt_filter_primers, "background: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 6px; padding: {SPACE_1} {SPACE_3};")
        self.txt_filter_primers.textChanged.connect(self._filter_primers_table)
        sf_row.addWidget(self.txt_filter_primers)
        layout.addLayout(sf_row)

        # Table
        self.table_primers = QTableWidget()
        self.table_primers.setColumnCount(9)
        self.table_primers.setHorizontalHeaderLabels([
            "Primer ID", "Pair ID", "Gene", "Variant ID", "Allele", "Role", "Sequence", "Len", "Tm (°C)"
        ])
        self.table_primers.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table_primers.horizontalHeader().setStretchLastSection(True)
        self.table_primers.setAlternatingRowColors(True)
        themed(self.table_primers, """
            QTableWidget {{
                background-color: {SURFACE_CARD};
                alternate-background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                gridline-color: {NEUTRAL_BORDER};
                font-size: {TEXT_XS};
            }}
            QHeaderView::section {{
                background-color: {NEUTRAL_BG};
                color: {TEXT_SLATE};
                font-weight: {WEIGHT_STRONG};
                padding: {SPACE_2};
                border: none;
                border-bottom: 1px solid {NEUTRAL_BORDER2};
            }}
        """)
        layout.addWidget(self.table_primers)

        # Step navigation
        nav_row = QHBoxLayout()
        btn_back = icon_button("Back to Reference", "arrow-left", role="on-dark")
        themed(btn_back, "background: transparent; color: {TEXT_PRIMARY}; border: 1px solid {BORDER_DEFAULT}; padding: {SPACE_2} {SPACE_4}; border-radius: 6px;")
        btn_back.clicked.connect(lambda: self.stage_tabs.setCurrentIndex(0))
        nav_row.addWidget(btn_back)
        nav_row.addStretch()

        btn_next = QPushButton("Proceed to Search Configuration →")
        themed(btn_next, "background: {BRAND_FOREST}; color: {TEXT_ON_DARK}; font-weight: {WEIGHT_STRONG}; padding: {SPACE_2} {SPACE_5}; border-radius: 6px;")
        btn_next.clicked.connect(lambda: self.stage_tabs.setCurrentIndex(2))
        nav_row.addWidget(btn_next)
        layout.addLayout(nav_row)

        return w

    # =========================================================================
    # STAGE 3: Search Configuration
    # =========================================================================
    def _create_stage3_search(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        # Engine Selection Card
        card_eng = QFrame()
        card_eng.setObjectName("cardEng")
        themed(card_eng, """
            QFrame#cardEng {{ background-color: {SURFACE_APP}; border: 1px solid {BORDER_DEFAULT}; border-radius: 8px; padding: {SPACE_3}; }}
        """)
        ce_layout = QVBoxLayout(card_eng)
        ce_layout.setSpacing(8)

        lbl_eng_title = QLabel("SEARCH BACKEND ENGINE")
        themed(lbl_eng_title, "font-size: {TEXT_SM}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
        ce_layout.addWidget(lbl_eng_title)

        self.combo_backend = QComboBox()
        backends = SearchBackendFactory.get_available_backends()
        for b in backends:
            status_text = "Ready" if b["available"] else "Not Available"
            self.combo_backend.addItem(f"{b['name']} ({status_text})", b["id"])
        self.combo_backend.currentIndexChanged.connect(self._on_backend_changed)
        ce_layout.addWidget(self.combo_backend)

        self.lbl_backend_desc = QLabel("Loading engine details...")
        themed(self.lbl_backend_desc, "font-size: {TEXT_XS}; color: {TEXT_SECONDARY};")
        ce_layout.addWidget(self.lbl_backend_desc)
        layout.addWidget(card_eng)

        # Search Parameters Card
        card_params = QFrame()
        card_params.setObjectName("cardParams")
        themed(card_params, """
            QFrame#cardParams {{ background-color: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 8px; padding: {SPACE_4}; }}
        """)
        cp_layout = QVBoxLayout(card_params)
        cp_layout.setSpacing(12)

        lbl_p_title = QLabel("PCR SCREENING & MISMATCH PARAMETERS")
        themed(lbl_p_title, "font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND}; letter-spacing: 0.5px;")
        cp_layout.addWidget(lbl_p_title)

        grid = QHBoxLayout()
        grid.setSpacing(20)

        # Column 1
        col1 = QVBoxLayout()
        col1.setSpacing(8)
        lbl_mm = QLabel("Max Mismatches per Primer:")
        lbl_mm.setStyleSheet("font-weight: 600; font-size: 11px;")
        self.spin_max_mismatches = QSpinBox()
        self.spin_max_mismatches.setRange(0, 5)
        self.spin_max_mismatches.setValue(2)
        col1.addWidget(lbl_mm)
        col1.addWidget(self.spin_max_mismatches)

        lbl_3p = QLabel("Max 3′-End Mismatches:")
        lbl_3p.setStyleSheet("font-weight: 600; font-size: 11px;")
        self.spin_3p_mismatches = QSpinBox()
        self.spin_3p_mismatches.setRange(0, 3)
        self.spin_3p_mismatches.setValue(1)
        col1.addWidget(lbl_3p)
        col1.addWidget(self.spin_3p_mismatches)

        lbl_win = QLabel("3′-End Strict Window (bp):")
        lbl_win.setStyleSheet("font-weight: 600; font-size: 11px;")
        self.spin_3p_window = QSpinBox()
        self.spin_3p_window.setRange(3, 10)
        self.spin_3p_window.setValue(5)
        col1.addWidget(lbl_win)
        col1.addWidget(self.spin_3p_window)
        grid.addLayout(col1)

        # Column 2
        col2 = QVBoxLayout()
        col2.setSpacing(8)
        lbl_pmin = QLabel("Min Product Size (bp):")
        lbl_pmin.setStyleSheet("font-weight: 600; font-size: 11px;")
        self.spin_min_product = QSpinBox()
        self.spin_min_product.setRange(40, 1000)
        self.spin_min_product.setValue(80)
        col2.addWidget(lbl_pmin)
        col2.addWidget(self.spin_min_product)

        lbl_pmax = QLabel("Max Product Size (bp):")
        lbl_pmax.setStyleSheet("font-weight: 600; font-size: 11px;")
        self.spin_max_product = QSpinBox()
        self.spin_max_product.setRange(80, 5000)
        self.spin_max_product.setValue(250)
        col2.addWidget(lbl_pmax)
        col2.addWidget(self.spin_max_product)

        lbl_hits = QLabel("Max Binding Hits per Primer:")
        lbl_hits.setStyleSheet("font-weight: 600; font-size: 11px;")
        self.spin_max_hits = QSpinBox()
        self.spin_max_hits.setRange(100, 50000)
        self.spin_max_hits.setValue(2000)
        col2.addWidget(lbl_hits)
        col2.addWidget(self.spin_max_hits)
        grid.addLayout(col2)

        # Column 3
        col3 = QVBoxLayout()
        col3.setSpacing(8)
        lbl_cov = QLabel("Min Primer Coverage (%):")
        lbl_cov.setStyleSheet("font-weight: 600; font-size: 11px;")
        self.spin_min_cov = QSpinBox()
        self.spin_min_cov.setRange(50, 100)
        self.spin_min_cov.setValue(90)
        col3.addWidget(lbl_cov)
        col3.addWidget(self.spin_min_cov)

        lbl_ident = QLabel("Min Identity (%):")
        lbl_ident.setStyleSheet("font-weight: 600; font-size: 11px;")
        self.spin_min_ident = QSpinBox()
        self.spin_min_ident.setRange(60, 100)
        self.spin_min_ident.setValue(80)
        col3.addWidget(lbl_ident)
        col3.addWidget(self.spin_min_ident)

        lbl_th = QLabel("CPU Threads:")
        lbl_th.setStyleSheet("font-weight: 600; font-size: 11px;")
        self.spin_threads = QSpinBox()
        self.spin_threads.setRange(1, 16)
        self.spin_threads.setValue(4)
        col3.addWidget(lbl_th)
        col3.addWidget(self.spin_threads)
        grid.addLayout(col3)

        cp_layout.addLayout(grid)
        layout.addWidget(card_params)

        # Action Button: Run Screening
        run_box = QHBoxLayout()
        run_box.setSpacing(12)
        self.btn_run_screening = icon_button("Run Genome-Wide Primer Specificity Screening", "play", role="on-dark")
        themed(self.btn_run_screening, """
            QPushButton {{
                background-color: {BRAND_FOREST};
                color: {TEXT_ON_DARK};
                font-size: {TEXT_BASE};
                font-weight: {WEIGHT_STRONG};
                padding: {SPACE_3} {SPACE_6};
                border-radius: 8px;
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        self.btn_run_screening.clicked.connect(self._on_start_screening)
        run_box.addWidget(self.btn_run_screening)
        layout.addLayout(run_box)

        layout.addStretch()

        # Step navigation
        nav_row = QHBoxLayout()
        btn_back = icon_button("Back to Primer Panel", "arrow-left", role="on-dark")
        themed(btn_back, "background: transparent; color: {TEXT_PRIMARY}; border: 1px solid {BORDER_DEFAULT}; padding: {SPACE_2} {SPACE_4}; border-radius: 6px;")
        btn_back.clicked.connect(lambda: self.stage_tabs.setCurrentIndex(1))
        nav_row.addWidget(btn_back)
        nav_row.addStretch()

        btn_next = QPushButton("Proceed to Screening Results →")
        themed(btn_next, "background: {BRAND_FOREST}; color: {TEXT_ON_DARK}; font-weight: {WEIGHT_STRONG}; padding: {SPACE_2} {SPACE_5}; border-radius: 6px;")
        btn_next.clicked.connect(lambda: self.stage_tabs.setCurrentIndex(3))
        nav_row.addWidget(btn_next)
        layout.addLayout(nav_row)

        self._on_backend_changed()
        return w

    # =========================================================================
    # STAGE 4: Screening Results & Evidence Inspector
    # =========================================================================
    def _create_stage4_results(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        # Top Filter Bar
        f_bar = QHBoxLayout()
        f_bar.setSpacing(8)

        lbl_f = QLabel("Filter Status:")
        lbl_f.setStyleSheet("font-weight: 700; font-size: 11px;")
        f_bar.addWidget(lbl_f)

        self.combo_status_filter = QComboBox()
        self.combo_status_filter.addItem("All Statuses", "ALL")
        for st in ScreeningResultStatus:
            self.combo_status_filter.addItem(st.value, st.value)
        self.combo_status_filter.currentIndexChanged.connect(self._filter_results_tables)
        f_bar.addWidget(self.combo_status_filter)

        self.txt_filter_results = QLineEdit()
        self.txt_filter_results.setPlaceholderText("Search Gene, Variant, Primer, Chromosome...")
        self.txt_filter_results.addAction(icon("search", role="muted"), QLineEdit.ActionPosition.LeadingPosition)
        themed(self.txt_filter_results, "background: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 6px; padding: {SPACE_1} {SPACE_2}; font-size: {TEXT_XS};")
        self.txt_filter_results.textChanged.connect(self._filter_results_tables)
        f_bar.addWidget(self.txt_filter_results)

        self.btn_annotate_ucsc = icon_button("Annotate Loci via UCSC API", "globe", role="on-dark")
        themed(self.btn_annotate_ucsc, "background: {ACCENT_CYAN_FILL}; color: {TEXT_ON_DARK}; font-weight: {WEIGHT_MEDIUM}; padding: {SPACE_1} {SPACE_3}; border-radius: 6px; font-size: {TEXT_XS};")
        self.btn_annotate_ucsc.clicked.connect(self._on_annotate_off_targets_ucsc)
        f_bar.addWidget(self.btn_annotate_ucsc)

        layout.addLayout(f_bar)

        # Interval-limited alert banner
        self.banner_interval_limited = QFrame()
        self.banner_interval_limited.setObjectName("bannerIntervalLimited")
        themed(self.banner_interval_limited, """
            QFrame#bannerIntervalLimited {{ background-color: {WARN_BG}; border: 1px solid {STATUS_WARNING}; border-radius: 6px; padding: {SPACE_2} {SPACE_3}; }}
        """)
        b_lay = QHBoxLayout(self.banner_interval_limited)
        b_lay.setContentsMargins(0, 0, 0, 0)
        lbl_b = QLabel("INTERVAL-LIMITED SEARCH: Screened against specific target intervals. Negative findings do NOT confirm genome-wide specificity.")
        themed(lbl_b, "color: {WARN_TEXT_DEEP}; font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG};")
        b_lay.addWidget(lbl_b)
        self.banner_interval_limited.hide()
        layout.addWidget(self.banner_interval_limited)

        # Sub-tabs: 1. Primer Specificity Summary, 2. Candidate Amplicons, 3. Raw Binding Hits
        splitter = QSplitter(Qt.Orientation.Vertical)

        self.results_subtabs = QTabWidget()
        themed(self.results_subtabs, """
            QTabBar::tab {{
                background: {SURFACE_SAGE};
                font-size: {TEXT_XS};
                font-weight: {WEIGHT_STRONG};
                padding: {SPACE_2} {SPACE_4};
            }}
            QTabBar::tab:selected {{
                background: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
            }}
        """)

        # Tab 1: Primer Specificity Summary
        self.table_summary = QTableWidget()
        self.table_summary.setColumnCount(9)
        self.table_summary.setHorizontalHeaderLabels([
            "Primer ID", "Pair ID", "Gene", "Variant ID", "Role", "Binding Sites", "Off-Target Amplicons", "Intended Status", "Overall Classification"
        ])
        self.table_summary.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table_summary.horizontalHeader().setStretchLastSection(True)
        self.table_summary.setAlternatingRowColors(True)
        self.table_summary.itemSelectionChanged.connect(self._on_summary_row_selected)
        self.results_subtabs.addTab(self.table_summary, "Primer Specificity Summary")

        # Tab 2: Candidate Amplicons
        self.table_amplicons = QTableWidget()
        self.table_amplicons.setColumnCount(11)
        self.table_amplicons.setHorizontalHeaderLabels([
            "Amplicon ID", "Pair ID", "Gene", "Contig / Chr", "Start", "End", "Size (bp)", "Classification", "Target Type", "UCSC Cytoband", "UCSC Context"
        ])
        self.table_amplicons.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table_amplicons.horizontalHeader().setStretchLastSection(True)
        self.table_amplicons.setAlternatingRowColors(True)
        self.table_amplicons.itemSelectionChanged.connect(self._on_amplicon_row_selected)
        self.results_subtabs.addTab(self.table_amplicons, "Predicted PCR Amplicons")

        # Tab 3: All Genomic Binding Sites
        self.table_hits = QTableWidget()
        self.table_hits.setColumnCount(9)
        self.table_hits.setHorizontalHeaderLabels([
            "Hit ID", "Primer ID", "Contig", "Strand", "Start", "End", "Mismatches", "3' Mismatches", "Score"
        ])
        self.table_hits.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table_hits.horizontalHeader().setStretchLastSection(True)
        self.table_hits.setAlternatingRowColors(True)
        self.results_subtabs.addTab(self.table_hits, "All Discovered Binding Sites")

        splitter.addWidget(self.results_subtabs)

        # Bottom Evidence Inspector Panel
        evidence_frame = QFrame()
        evidence_frame.setObjectName("evidenceFrame")
        themed(evidence_frame, """
            QFrame#evidenceFrame {{ background-color: {SURFACE_APP}; border: 1px solid {BORDER_DEFAULT}; border-radius: 8px; padding: {SPACE_3}; }}
        """)
        ev_layout = QVBoxLayout(evidence_frame)
        ev_layout.setContentsMargins(6, 6, 6, 6)
        ev_layout.setSpacing(6)

        lbl_ev_title = QLabel("EVIDENCE INSPECTOR & CLASSIFICATION RATIONALE")
        themed(lbl_ev_title, "font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
        ev_layout.addWidget(lbl_ev_title)

        self.txt_evidence = QTextEdit()
        self.txt_evidence.setReadOnly(True)
        self.txt_evidence.setFixedHeight(110)
        self.txt_evidence.setFont(QFont("Consolas", 10))
        themed(self.txt_evidence, "background: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 6px; padding: {SPACE_2};")
        ev_layout.addWidget(self.txt_evidence)

        splitter.addWidget(evidence_frame)
        splitter.setSizes([320, 140])
        layout.addWidget(splitter)

        # Step navigation
        nav_row = QHBoxLayout()
        btn_back = icon_button("Back to Search Config", "arrow-left", role="on-dark")
        themed(btn_back, "background: transparent; color: {TEXT_PRIMARY}; border: 1px solid {BORDER_DEFAULT}; padding: {SPACE_2} {SPACE_4}; border-radius: 6px;")
        btn_back.clicked.connect(lambda: self.stage_tabs.setCurrentIndex(2))
        nav_row.addWidget(btn_back)
        nav_row.addStretch()

        btn_next = QPushButton("Proceed to Audit and Export →")
        themed(btn_next, "background: {BRAND_FOREST}; color: {TEXT_ON_DARK}; font-weight: {WEIGHT_STRONG}; padding: {SPACE_2} {SPACE_5}; border-radius: 6px;")
        btn_next.clicked.connect(lambda: self.stage_tabs.setCurrentIndex(4))
        nav_row.addWidget(btn_next)
        layout.addLayout(nav_row)

        return w

    # =========================================================================
    # STAGE 5: Audit & Compliance Export
    # =========================================================================
    def _create_stage5_audit(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        # Export Action Card
        card = QFrame()
        card.setObjectName("card")
        themed(card, """
            QFrame#card {{ background-color: {SURFACE_APP}; border: 1px solid {BORDER_DEFAULT}; border-radius: 8px; padding: {SPACE_3}; }}
        """)
        c_layout = QVBoxLayout(card)
        c_layout.setSpacing(8)

        lbl_aud_title = QLabel("STANDARDIZED AUDIT & REGULATORY EXPORT")
        themed(lbl_aud_title, "font-size: {TEXT_SM}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
        c_layout.addWidget(lbl_aud_title)

        row_dest = QHBoxLayout()
        row_dest.setSpacing(10)
        lbl_dir = QLabel("Export Directory:")
        lbl_dir.setStyleSheet("font-weight: 600; font-size: 12px;")
        self.txt_export_dir = QLineEdit()
        default_export = str(self.project_dir / "specificity_audit_exports")
        self.txt_export_dir.setText(default_export)
        themed(self.txt_export_dir, "background: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 6px; padding: {SPACE_1};")
        row_dest.addWidget(lbl_dir)
        row_dest.addWidget(self.txt_export_dir)

        btn_ch_dir = QPushButton("Browse...")
        themed(btn_ch_dir, "background: transparent; color: {TEXT_PRIMARY}; border: 1px solid {BORDER_DEFAULT}; padding: {SPACE_1} {SPACE_3}; border-radius: 6px;")
        btn_ch_dir.clicked.connect(self._on_browse_export_dir)
        row_dest.addWidget(btn_ch_dir)

        btn_export = icon_button("Generate All 6 Audit Artifacts", "play", role="on-dark")
        themed(btn_export, "background: {BRAND_FOREST}; color: {TEXT_ON_DARK}; font-weight: {WEIGHT_STRONG}; padding: {SPACE_2} {SPACE_4}; border-radius: 6px;")
        btn_export.clicked.connect(self._on_export_audit_artifacts)
        row_dest.addWidget(btn_export)

        c_layout.addLayout(row_dest)
        layout.addWidget(card)

        # Artifacts Checklist and Live Report Preview
        rep_box = QGroupBox("Generated Audit Report Preview (screening_report.md)")
        themed(rep_box, "font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND}; font-size: {TEXT_XS};")
        rb_layout = QVBoxLayout(rep_box)
        self.txt_report_preview = QTextEdit()
        self.txt_report_preview.setReadOnly(True)
        self.txt_report_preview.setFont(QFont("Consolas", 10))
        themed(self.txt_report_preview, "background: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 6px; padding: {SPACE_2};")
        self.txt_report_preview.setPlaceholderText("Report preview will appear after exporting audit files or running a screening.")
        rb_layout.addWidget(self.txt_report_preview)
        layout.addWidget(rep_box)

        # Step navigation
        nav_row = QHBoxLayout()
        btn_back = icon_button("Back to Screening Results", "arrow-left", role="on-dark")
        themed(btn_back, "background: transparent; color: {TEXT_PRIMARY}; border: 1px solid {BORDER_DEFAULT}; padding: {SPACE_2} {SPACE_4}; border-radius: 6px;")
        btn_back.clicked.connect(lambda: self.stage_tabs.setCurrentIndex(3))
        nav_row.addWidget(btn_back)
        nav_row.addStretch()

        btn_open_folder = icon_button("Open Export Folder in Explorer", "folder", role="on-dark")
        themed(btn_open_folder, "background: {PRIMARY_FILL}; color: {TEXT_ON_DARK}; font-weight: {WEIGHT_STRONG}; padding: {SPACE_2} {SPACE_5}; border-radius: 6px;")
        btn_open_folder.clicked.connect(self._on_open_export_folder)
        nav_row.addWidget(btn_open_folder)
        layout.addLayout(nav_row)

        return w

    # =========================================================================
    # Helpers & Business Logic
    # =========================================================================
    def _create_stat_pill(self, label: str, val: str, bg: str, fg: str) -> QFrame:
        f = QFrame()
        f.setStyleSheet(f"background-color: {bg}; border-radius: 8px; padding: 8px 12px;")
        l = QVBoxLayout(f)
        l.setContentsMargins(4, 4, 4, 4)
        l.setSpacing(2)
        lbl_t = QLabel(label)
        lbl_t.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {fg};")
        lbl_v = QLabel(val)
        lbl_v.setObjectName("valLabel")
        lbl_v.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {fg};")
        l.addWidget(lbl_t)
        l.addWidget(lbl_v)
        return f

    def _update_stat_pill(self, pill: QFrame, val: str) -> None:
        lbl = pill.findChild(QLabel, "valLabel")
        if lbl:
            lbl.setText(val)

    def _populate_references(self) -> None:
        self.combo_references.clear()
        refs = self.ref_manager.get_all_references()
        for r in refs:
            self.combo_references.addItem(f"{r.name} ({r.scope})", r.name)

        # If empty, add placeholder
        if not refs:
            self.combo_references.addItem("No reference registered yet", "")
            self.txt_ref_metadata.setText(
                "No reference genome currently registered.\n\n"
                "• Click 'Browse Local FASTA' to select an existing genome file.\n"
                "• Or click 'Guided NCBI GRCh38 Download' to fetch human GRCh38 primary assembly."
            )
        else:
            self._on_reference_selected()

    def _on_reference_selected(self) -> None:
        ref_name = self.combo_references.currentData()
        if not ref_name:
            return
        meta = self.ref_manager.get_reference_by_name(ref_name)
        if not meta:
            return
        self.current_reference = meta

        sz_mb = meta.file_size_bytes / (1024 * 1024)
        interval_tag = " [INTERVAL-LIMITED]" if meta.is_interval_limited else " [FULL GENOME]"
        text = (
            f"Name:               {meta.name}{interval_tag}\n"
            f"Accession:          {meta.accession} (Release: {meta.release})\n"
            f"Source & Scope:     {meta.source} | {meta.scope}\n"
            f"Provider:           {meta.provider or 'Local'}\n"
            f"Interval-Limited:   {'YES — Specific Loci Only' if meta.is_interval_limited else 'NO — Full Assembly'}\n"
            f"Contig Count:       {meta.sequence_count:,} contigs\n"
            f"Total Sequence:     {meta.total_bp:,} bp (~{sz_mb:.1f} MB)\n"
            f"File Path:          {meta.file_path}\n"
            f"SHA-256 Checksum:   {meta.sha256 or 'Not Computed'}"
        )
        self.txt_ref_metadata.setText(text)

        if meta.is_interval_limited:
            self.radio_mode_ucsc.setChecked(True)
        else:
            self.radio_mode_local.setChecked(True)

        # Check index status
        self._check_index_status()

    def _check_index_status(self) -> None:
        if not self.current_reference:
            self.lbl_index_status.setText("Index Status: No Reference Selected")
            return

        b_id = self.combo_backend.currentData() or "auto"
        backend = SearchBackendFactory.create_backend(b_id)
        idx_dir = get_reference_genomes_dir() / f"index_{self.current_reference.accession}_{backend.backend_id}"

        is_valid, msg = backend.validate_index(self.current_reference, idx_dir)
        if is_valid:
            self.lbl_index_status.setText(f"Index Status: Ready & Validated ({backend.name})")
            themed(self.lbl_index_status, "font-weight: {WEIGHT_STRONG}; font-size: {TEXT_SM}; color: {SUCCESS_TEXT_DEEP};")
        else:
            self.lbl_index_status.setText(f"Index Status: Needs Indexing ({msg})")
            themed(self.lbl_index_status, "font-weight: {WEIGHT_STRONG}; font-size: {TEXT_SM}; color: {WARN_TEXT_MID};")

    def _on_browse_local_reference(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Reference Genome FASTA",
            str(self.project_dir),
            "FASTA Files (*.fasta *.fa *.fna *.fasta.gz *.fna.gz);;All Files (*.*)",
        )
        if not path:
            return
        self.register_reference_path(Path(path))

    def register_reference_path(self, fpath: Path) -> None:
        """Registers a local FASTA as a reference genome (used by the file picker and by examples)."""
        fpath = Path(fpath)
        name = f"Local Reference ({fpath.stem})"

        self._start_task(
            name=f"Registering reference {fpath.name}",
            fn=lambda progress_callback, is_cancelled: self.ref_manager.register_local_genome(
                file_path=fpath,
                name=name,
                compute_checksum=True,
                progress_callback=progress_callback,
                is_cancelled=is_cancelled,
            ),
            on_finished=self._on_reference_registered,
        )

    def _on_guided_download_grch38(self) -> None:
        reply = QMessageBox.question(
            self,
            "Download NCBI GRCh38 Primary Assembly",
            f"Download official NCBI RefSeq GRCh38.p14 primary assembly?\n\n"
            f"URL: {NCBI_GRCH38_REFSEQ_PRIMARY_URL}\n\n"
            "The download will be streamed into local app data with integrity verification.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._start_task(
            name="Downloading NCBI GRCh38.p14",
            fn=lambda progress_callback, is_cancelled: self.ref_manager.download_ncbi_grch38(
                progress_callback=progress_callback,
                is_cancelled=is_cancelled,
            ),
            on_finished=self._on_reference_registered,
        )

    def _on_reference_registered(self, meta: ReferenceGenomeMetadata) -> None:
        self._populate_references()
        # Select newly registered reference
        idx = self.combo_references.findData(meta.name)
        if idx >= 0:
            self.combo_references.setCurrentIndex(idx)
        QMessageBox.information(
            self,
            "Reference Genome Ready",
            f"Reference '{meta.name}' successfully registered!\n"
            f"Contigs: {meta.sequence_count:,}\n"
            f"Total Length: {meta.total_bp:,} bp\n"
            f"SHA-256: {meta.sha256[:16]}...",
        )

    def _check_ucsc_status(self) -> None:
        """Pings UCSC REST API in a background worker to update the UI status pill."""
        def _check(progress_callback, is_cancelled):
            from genetool.providers.ucsc import UcscGenomeProvider
            p = UcscGenomeProvider()
            return p.is_online()

        def _on_done(res):
            online, msg = res
            if online:
                self.lbl_ucsc_pill.setText("UCSC API: Connected (hg38)")
                themed(self.lbl_ucsc_pill, "font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; color: {SUCCESS_TEXT_DEEP}; background: {SUCCESS_BG}; border-radius: 4px; padding: {SPACE_1} {SPACE_2};")
            else:
                self.lbl_ucsc_pill.setText("UCSC API: Offline")
                themed(self.lbl_ucsc_pill, "font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; color: {WARN_TEXT_MID}; background: {WARN_BG}; border-radius: 4px; padding: {SPACE_1} {SPACE_2};")

        t = SpecificityWorkerThread(target_fn=_check)
        t.finished_sig.connect(_on_done)
        t.start()
        self._ucsc_check_thread = t

    def _on_guided_download_ucsc_hg38(self) -> None:
        """Guides user to download full UCSC hg38 BigZips reference genome."""
        from genetool.specificity.reference_manager import UCSC_HG38_BIGZIPS_URL
        reply = QMessageBox.question(
            self,
            "Download UCSC hg38 BigZips Reference",
            f"Download official UCSC hg38 BigZips primary reference genome?\n\n"
            f"URL: {UCSC_HG38_BIGZIPS_URL}\n\n"
            "This downloads the full hg38.fa.gz sequence archive and registers it locally for genome-wide screening.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._start_task(
            name="Downloading UCSC hg38 BigZips Reference",
            fn=lambda progress_callback, is_cancelled: self.ref_manager.download_ucsc_hg38(
                progress_callback=progress_callback,
                is_cancelled=is_cancelled,
            ),
            on_finished=self._on_reference_registered,
        )

    def _on_fetch_ucsc_intervals(self) -> None:
        """Allows fetching target oncogene locus intervals via UCSC REST API."""
        default_intervals = (
            "chr7:140719327-140781274:BRAF\n"
            "chr12:25204789-25250929:KRAS\n"
            "chr1:114704000-114717000:NRAS\n"
            "chr3:179198000-179240000:PIK3CA"
        )
        text, ok = QInputDialog.getMultiLineText(
            self,
            "Fetch UCSC Target Intervals (hg38)",
            "Enter genomic intervals to retrieve via UCSC REST API:\n"
            "Format: chrom:start-end:label (1-based inclusive, one per line)",
            default_intervals,
        )
        if not ok or not text.strip():
            return

        parsed_intervals = []
        for line in text.strip().splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(":")
            if len(parts) >= 2:
                chrom = parts[0].strip()
                coords = parts[1].strip()
                label = parts[2].strip() if len(parts) > 2 else f"{chrom}_{coords}"
                if "-" in coords:
                    c_parts = coords.split("-")
                    try:
                        st = max(0, int(c_parts[0].replace(",", "")) - 1)  # convert 1-based to 0-based
                        en = int(c_parts[1].replace(",", ""))
                        parsed_intervals.append((chrom, st, en, label))
                    except ValueError:
                        continue

        if not parsed_intervals:
            QMessageBox.warning(self, "Invalid Input", "Could not parse any valid intervals (chrom:start-end:label).")
            return

        ref_name, ok_name = QInputDialog.getText(
            self,
            "Reference Name",
            "Enter a name for this interval reference dataset:",
            text="UCSC hg38 Oncogene Hotspot Intervals",
        )
        if not ok_name or not ref_name.strip():
            ref_name = "UCSC hg38 Interval Reference"

        self._start_task(
            name=f"Fetching {len(parsed_intervals)} intervals via UCSC REST API",
            fn=lambda progress_callback, is_cancelled: self.ref_manager.create_ucsc_interval_reference(
                intervals=parsed_intervals,
                name=ref_name.strip(),
                genome="hg38",
                progress_callback=progress_callback,
                is_cancelled=is_cancelled,
            ),
            on_finished=self._on_reference_registered,
        )

    def _on_annotate_off_targets_ucsc(self) -> None:
        """Enriches discovered amplicons with UCSC genes, cytobands, and track context."""
        if not self.current_amplicons:
            QMessageBox.warning(self, "No Amplicons", "Run a screening first to generate candidate amplicons.")
            return

        engine = SpecificityScreeningEngine()
        self._start_task(
            name=f"Querying UCSC API for locus annotations ({len(self.current_amplicons)} amplicons)",
            fn=lambda progress_callback, is_cancelled: engine.enrich_amplicons_with_ucsc_annotations(
                amplicons=self.current_amplicons,
                progress_callback=progress_callback,
            ),
            on_finished=lambda res: (
                self._populate_results_tables(),
                QMessageBox.information(
                    self,
                    "Annotations Retrieved",
                    f"Successfully enriched {len(self.current_amplicons)} amplicons with UCSC genes, cytobands, and genomic context."
                )
            ),
        )

    def _on_build_or_verify_index(self) -> None:
        if not self.current_reference:
            QMessageBox.warning(self, "No Reference", "Please select a reference genome first.")
            return

        b_id = self.combo_backend.currentData() or "auto"
        backend = SearchBackendFactory.create_backend(b_id)
        idx_dir = get_reference_genomes_dir() / f"index_{self.current_reference.accession}_{backend.backend_id}"

        self._start_task(
            name=f"Building search index using {backend.name}",
            fn=lambda progress_callback, is_cancelled: backend.build_index(
                reference_meta=self.current_reference,
                output_dir=idx_dir,
                force_rebuild=True,
                progress_callback=progress_callback,
                is_cancelled=is_cancelled,
            ),
            on_finished=lambda res: (
                self._check_index_status(),
                QMessageBox.information(self, "Index Complete", f"Search index successfully built for {self.current_reference.name}!")
            ),
        )

    def _on_import_panel_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Primer Panel File",
            str(self.project_dir),
            "Primer Files (*.csv *.tsv *.tab *.fasta *.fa);;All Files (*.*)",
        )
        if not path:
            return
        self.import_panel_path(Path(path))

    def import_panel_path(self, path: Path) -> None:
        """Loads a primer panel file (used by the file picker and by examples)."""
        res = PanelImporter.import_file(Path(path))
        self._apply_panel_result(res)

    def _check_and_load_default_panel(self) -> None:
        # Check if CRC hotspot primer files exist in the project
        candidates = [
            self.project_dir / "allele_specific_primer_pipeline" / "output" / "primer_pairs.csv",
            self.project_dir / "allele_specific_primer_pipeline" / "output" / "gene_wise_primers" / "all_allele_specific_primers.csv",
        ]
        for c in candidates:
            if c.exists():
                res = PanelImporter.import_file(c)
                if res.is_valid:
                    self._apply_panel_result(res)
                    break

    def _on_load_builtin_crc_panel(self) -> None:
        p_pairs = self.project_dir / "allele_specific_primer_pipeline" / "output" / "primer_pairs.csv"
        if p_pairs.exists():
            res = PanelImporter.import_file(p_pairs)
            self._apply_panel_result(res)
            QMessageBox.information(
                self,
                "Panel Loaded",
                f"Loaded {len(res.primers)} CRC cancer hotspot primers ({len(res.pairs)} pairs) from existing pipeline output."
            )
        else:
            QMessageBox.warning(self, "File Not Found", f"Expected primer pairs file not found at: {p_pairs}")

    def _on_download_csv_template(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Primer Panel CSV Template",
            str(self.project_dir / "primer_panel_template.csv"),
            "CSV Files (*.csv)",
        )
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write(PanelImporter.generate_csv_template())
        QMessageBox.information(self, "Template Saved", f"Saved standard primer panel CSV template to:\n{path}")

    def _apply_panel_result(self, res: PanelValidationResult) -> None:
        self.current_primers = res.primers
        self.current_pairs = res.pairs

        self._update_stat_pill(self.pill_primers, f"{len(res.primers)} oligos")
        self._update_stat_pill(self.pill_pairs, f"{len(res.pairs)} assays")
        self._update_stat_pill(self.pill_duplicates, str(len(res.duplicate_ids)))
        self._update_stat_pill(self.pill_warnings, str(len(res.warnings)))

        self.table_primers.setRowCount(len(res.primers))
        for row, p in enumerate(res.primers):
            self.table_primers.setItem(row, 0, QTableWidgetItem(p.primer_id))
            self.table_primers.setItem(row, 1, QTableWidgetItem(p.pair_id))
            self.table_primers.setItem(row, 2, QTableWidgetItem(p.gene))
            self.table_primers.setItem(row, 3, QTableWidgetItem(p.variant_id))
            self.table_primers.setItem(row, 4, QTableWidgetItem(p.allele_class))
            self.table_primers.setItem(row, 5, QTableWidgetItem(p.primer_role.value if hasattr(p.primer_role, "value") else str(p.primer_role)))
            self.table_primers.setItem(row, 6, QTableWidgetItem(p.sequence))
            self.table_primers.setItem(row, 7, QTableWidgetItem(str(p.length)))
            self.table_primers.setItem(row, 8, QTableWidgetItem(f"{p.tm:.1f}" if p.tm else "-"))

        if res.errors:
            QMessageBox.critical(self, "Import Errors", "\n".join(res.errors[:5]))
        elif res.warnings:
            self.lbl_task_desc.setText(f"Panel imported with {len(res.warnings)} warnings.")

    def _filter_primers_table(self, query: str) -> None:
        q = query.strip().lower()
        for r in range(self.table_primers.rowCount()):
            match = False
            for col in range(4):
                item = self.table_primers.item(r, col)
                if item and q in item.text().lower():
                    match = True
                    break
            self.table_primers.setRowHidden(r, not match if q else False)

    def _on_backend_changed(self) -> None:
        b_id = self.combo_backend.currentData() or "auto"
        backends = SearchBackendFactory.get_available_backends()
        for b in backends:
            if b["id"] == b_id:
                self.lbl_backend_desc.setText(f"{b['description']} (Version: {b['version']})")
                break
        self._check_index_status()

    # =========================================================================
    # Screening Execution
    # =========================================================================
    def _on_start_screening(self) -> None:
        if not self.current_reference:
            QMessageBox.warning(self, "No Reference", "Please select or download a reference genome in Stage 1.")
            self.stage_tabs.setCurrentIndex(0)
            return

        if not self.current_primers:
            QMessageBox.warning(self, "No Primers", "Please import a primer panel in Stage 2.")
            self.stage_tabs.setCurrentIndex(1)
            return

        config = SearchConfiguration(
            max_mismatches=self.spin_max_mismatches.value(),
            max_three_prime_mismatches=self.spin_3p_mismatches.value(),
            three_prime_window=self.spin_3p_window.value(),
            min_identity_pct=float(self.spin_min_ident.value()),
            min_coverage_pct=float(self.spin_min_cov.value()),
            min_product_size=self.spin_min_product.value(),
            max_product_size=self.spin_max_product.value(),
            max_hits_per_primer=self.spin_max_hits.value(),
            backend_type=self.combo_backend.currentData() or "auto",
            threads=self.spin_threads.value(),
        )

        b_id = config.backend_type
        backend = SearchBackendFactory.create_backend(b_id)
        idx_dir = get_reference_genomes_dir() / f"index_{self.current_reference.accession}_{backend.backend_id}"

        # Ensure index exists before searching
        is_valid, _ = backend.validate_index(self.current_reference, idx_dir)
        if not is_valid:
            idx_dir = backend.build_index(self.current_reference, idx_dir, force_rebuild=False)

        engine = SpecificityScreeningEngine(backend=backend)

        self._start_task(
            name=f"Genome-wide specificity screening ({len(self.current_primers)} primers)",
            fn=lambda progress_callback, is_cancelled: engine.run_screening(
                primers=self.current_primers,
                pairs=self.current_pairs,
                reference_meta=self.current_reference,
                index_dir=idx_dir,
                config=config,
                progress_callback=progress_callback,
                is_cancelled=is_cancelled,
            ),
            on_finished=self._on_screening_finished,
        )

    def _on_screening_finished(self, results: Tuple[List[PrimerHit], List[CandidateAmplicon], List[PrimerSpecificitySummary]]) -> None:
        hits, amplicons, summaries = results
        self.current_hits = hits
        self.current_amplicons = amplicons
        self.current_summaries = summaries

        self._populate_results_tables()
        self.stage_tabs.setCurrentIndex(3)

        off_targets = sum(1 for a in amplicons if a.is_off_target)
        intended = sum(1 for a in amplicons if a.is_intended_target)

        msg = (
            f"Screening completed!\n\n"
            f"• Genomic Binding Sites Discovered: {len(hits)}\n"
            f"• Intended Target Amplicons: {intended}\n"
            f"• Potential Off-Target Amplicons: {off_targets}\n\n"
            f"Review the results tables and proceed to Stage 5 to export audit artifacts."
        )
        if off_targets > 0:
            QMessageBox.warning(self, "Potential Off-Target Products Found", msg)
        else:
            QMessageBox.information(self, "Specificity Screening Complete", msg)

    def _populate_results_tables(self) -> None:
        # 1. Summary Table
        self.table_summary.setRowCount(len(self.current_summaries))
        for row, s in enumerate(self.current_summaries):
            self.table_summary.setItem(row, 0, QTableWidgetItem(s.primer_id))
            self.table_summary.setItem(row, 1, QTableWidgetItem(s.pair_id))
            self.table_summary.setItem(row, 2, QTableWidgetItem(s.gene))
            self.table_summary.setItem(row, 3, QTableWidgetItem(s.variant_id))
            self.table_summary.setItem(row, 4, QTableWidgetItem(s.primer_role.value if hasattr(s.primer_role, "value") else str(s.primer_role)))
            self.table_summary.setItem(row, 5, QTableWidgetItem(str(s.binding_site_count)))
            self.table_summary.setItem(row, 6, QTableWidgetItem(str(s.off_target_amplicon_count)))
            self.table_summary.setItem(row, 7, QTableWidgetItem(s.intended_status))

            item_class = QTableWidgetItem(s.classification.value)
            if s.classification == ScreeningResultStatus.POTENTIAL_OFF_TARGET_AMPLICON:
                item_class.setForeground(QColor("#991B1B"))
                item_class.setBackground(QColor("#FEE2E2"))
            elif s.classification == ScreeningResultStatus.NO_OFF_TARGET_DETECTED_UNDER_CONFIGURED_SEARCH:
                item_class.setForeground(QColor("#065F46"))
                item_class.setBackground(QColor("#D1FAE5"))
            self.table_summary.setItem(row, 8, item_class)

        # 2. Amplicons Table
        self.table_amplicons.setRowCount(len(self.current_amplicons))
        for row, a in enumerate(self.current_amplicons):
            self.table_amplicons.setItem(row, 0, QTableWidgetItem(a.amplicon_id))
            self.table_amplicons.setItem(row, 1, QTableWidgetItem(a.pair_id))
            self.table_amplicons.setItem(row, 2, QTableWidgetItem(a.gene))
            self.table_amplicons.setItem(row, 3, QTableWidgetItem(a.chromosome))
            self.table_amplicons.setItem(row, 4, QTableWidgetItem(f"{a.start:,}"))
            self.table_amplicons.setItem(row, 5, QTableWidgetItem(f"{a.end:,}"))
            self.table_amplicons.setItem(row, 6, QTableWidgetItem(f"{a.product_size} bp"))

            item_cls = QTableWidgetItem(a.classification.value)
            if a.is_off_target:
                item_cls.setForeground(QColor("#991B1B"))
                item_cls.setBackground(QColor("#FEE2E2"))
            else:
                item_cls.setForeground(QColor("#065F46"))
                item_cls.setBackground(QColor("#D1FAE5"))
            self.table_amplicons.setItem(row, 7, item_cls)

            target_type = "INTENDED" if a.is_intended_target else "OFF-TARGET"
            self.table_amplicons.setItem(row, 8, QTableWidgetItem(target_type))

            # Populate UCSC Cytoband and Context
            ucsc_ann = a.ucsc_annotations or {}
            cytoband = ucsc_ann.get("cytoband", "") or "-"
            context = ucsc_ann.get("feature_type", "") or ucsc_ann.get("gene_symbol", "") or "-"
            self.table_amplicons.setItem(row, 9, QTableWidgetItem(cytoband))
            self.table_amplicons.setItem(row, 10, QTableWidgetItem(context))

        # Show or hide interval-limited alert banner
        if self.current_reference and self.current_reference.is_interval_limited:
            self.banner_interval_limited.show()
        else:
            self.banner_interval_limited.hide()

        # 3. Hits Table
        self.table_hits.setRowCount(len(self.current_hits))
        for row, h in enumerate(self.current_hits):
            self.table_hits.setItem(row, 0, QTableWidgetItem(h.hit_id))
            self.table_hits.setItem(row, 1, QTableWidgetItem(h.primer_id))
            self.table_hits.setItem(row, 2, QTableWidgetItem(h.chromosome))
            self.table_hits.setItem(row, 3, QTableWidgetItem(h.strand))
            self.table_hits.setItem(row, 4, QTableWidgetItem(f"{h.start:,}"))
            self.table_hits.setItem(row, 5, QTableWidgetItem(f"{h.end:,}"))
            self.table_hits.setItem(row, 6, QTableWidgetItem(str(h.mismatches)))
            self.table_hits.setItem(row, 7, QTableWidgetItem(str(h.three_prime_mismatches)))
            self.table_hits.setItem(row, 8, QTableWidgetItem(f"{h.alignment_score:.1f}"))

    def _filter_results_tables(self) -> None:
        filter_status = self.combo_status_filter.currentData()
        q = self.txt_filter_results.text().strip().lower()

        # Filter summary table
        for r in range(self.table_summary.rowCount()):
            item_status = self.table_summary.item(r, 8)
            status_match = (filter_status == "ALL" or (item_status and item_status.text() == filter_status))

            text_match = True
            if q:
                text_match = False
                for c in range(5):
                    it = self.table_summary.item(r, c)
                    if it and q in it.text().lower():
                        text_match = True
                        break
            self.table_summary.setRowHidden(r, not (status_match and text_match))

        # Filter amplicons table
        for r in range(self.table_amplicons.rowCount()):
            it_cls = self.table_amplicons.item(r, 7)
            status_match = (filter_status == "ALL" or (it_cls and it_cls.text() == filter_status))

            text_match = True
            if q:
                text_match = False
                for c in range(4):
                    it = self.table_amplicons.item(r, c)
                    if it and q in it.text().lower():
                        text_match = True
                        break
            self.table_amplicons.setRowHidden(r, not (status_match and text_match))

    def _on_summary_row_selected(self) -> None:
        rows = self.table_summary.selectionModel().selectedRows()
        if not rows:
            return
        row = rows[0].row()
        primer_id = self.table_summary.item(row, 0).text()

        summary = next((s for s in self.current_summaries if s.primer_id == primer_id), None)
        if not summary:
            return

        primer = next((p for p in self.current_primers if p.primer_id == primer_id), None)
        text = (
            f"=== EVIDENCE SUMMARY: {summary.primer_id} ({summary.gene}) ===\n"
            f"Classification:         {summary.classification.value}\n"
            f"Primer Sequence:        {summary.sequence} (Length: {len(summary.sequence)} bp)\n"
            f"Role:                   {summary.primer_role}\n"
            f"Genomic Binding Sites:  {summary.binding_site_count}\n"
            f"Off-Target Amplicons:   {summary.off_target_amplicon_count}\n"
            f"Intended Target Status: {summary.intended_status}\n"
            f"Notes & Diagnostics:    {summary.notes or 'None'}\n"
        )
        self.txt_evidence.setText(text)

    def _on_amplicon_row_selected(self) -> None:
        rows = self.table_amplicons.selectionModel().selectedRows()
        if not rows:
            return
        row = rows[0].row()
        amp_id = self.table_amplicons.item(row, 0).text()

        amplicon = next((a for a in self.current_amplicons if a.amplicon_id == amp_id), None)
        if not amplicon:
            return

        ucsc_info = amplicon.ucsc_annotations or {}
        ucsc_lines = ""
        if ucsc_info:
            ucsc_lines = (
                f"UCSC Cytoband:          {ucsc_info.get('cytoband', 'N/A')}\n"
                f"UCSC Gene Symbol:       {ucsc_info.get('gene_symbol', 'N/A')}\n"
                f"UCSC Feature Context:   {ucsc_info.get('feature_type', 'N/A')} ({ucsc_info.get('transcript_id', 'N/A')})\n"
            )

        text = (
            f"=== CANDIDATE AMPLICON: {amplicon.amplicon_id} ===\n"
            f"Assay / Pair ID:        {amplicon.pair_id} ({amplicon.gene})\n"
            f"Genomic Coordinates:    {amplicon.chromosome}:{amplicon.start:,}-{amplicon.end:,} (Size: {amplicon.product_size} bp)\n"
            f"Forward Primer Hit:     {amplicon.fwd_hit.primer_id} ({amplicon.fwd_hit.strand} strand, {amplicon.fwd_hit.mismatches} mismatches, 3' mm: {amplicon.fwd_hit.three_prime_mismatches})\n"
            f"Reverse Primer Hit:     {amplicon.rev_hit.primer_id} ({amplicon.rev_hit.strand} strand, {amplicon.rev_hit.mismatches} mismatches, 3' mm: {amplicon.rev_hit.three_prime_mismatches})\n"
            f"Classification:         {amplicon.classification.value}\n"
            f"Classification Reasons: {'; '.join(amplicon.classification_reasons)}\n"
            f"{ucsc_lines}"
        )
        self.txt_evidence.setText(text)

    # =========================================================================
    # Export Actions
    # =========================================================================
    def _on_browse_export_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Select Export Directory", self.txt_export_dir.text())
        if d:
            self.txt_export_dir.setText(d)

    def _on_export_audit_artifacts(self) -> None:
        if not self.current_reference or not self.current_primers:
            QMessageBox.warning(self, "Cannot Export", "Complete specificity screening before generating audit files.")
            return

        out_dir = Path(self.txt_export_dir.text())
        b_id = self.combo_backend.currentData() or "auto"
        backend = SearchBackendFactory.create_backend(b_id)

        config = SearchConfiguration(
            max_mismatches=self.spin_max_mismatches.value(),
            max_three_prime_mismatches=self.spin_3p_mismatches.value(),
            three_prime_window=self.spin_3p_window.value(),
            min_identity_pct=float(self.spin_min_ident.value()),
            min_coverage_pct=float(self.spin_min_cov.value()),
            min_product_size=self.spin_min_product.value(),
            max_product_size=self.spin_max_product.value(),
            max_hits_per_primer=self.spin_max_hits.value(),
            backend_type=b_id,
            threads=self.spin_threads.value(),
        )

        manifest = AuditExporter.export_all(
            output_dir=out_dir,
            reference_meta=self.current_reference,
            search_backend_name=backend.name,
            search_backend_version=backend.version,
            config=config,
            primers=self.current_primers,
            pairs=self.current_pairs,
            hits=self.current_hits,
            amplicons=self.current_amplicons,
            summaries=self.current_summaries,
            primer_input_path=str(self.project_dir),
        )
        self.current_manifest = manifest

        # Update report preview
        report_path = out_dir / "screening_report.md"
        if report_path.exists():
            self.txt_report_preview.setText(report_path.read_text(encoding="utf-8"))

        QMessageBox.information(
            self,
            "Audit Artifacts Generated",
            f"All 6 standardized audit artifacts successfully created in:\n{out_dir}\n\n"
            f"Manifest Run ID: {manifest.run_id}\n"
            f"Cryptographic SHA-256 checksums recorded."
        )

    def _on_open_export_folder(self) -> None:
        out_dir = Path(self.txt_export_dir.text())
        if not out_dir.exists():
            out_dir.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(str(out_dir))
        else:
            subprocess.run(["xdg-open", str(out_dir)])

    # =========================================================================
    # Background Task Runner
    # =========================================================================
    def _start_task(self, name: str, fn, on_finished: Optional[Any] = None) -> None:
        self.lbl_task_desc.setText(f"Running: {name}...")
        self.lbl_global_status.setText("● Working...")
        themed(self.lbl_global_status, "background-color: {WARN_BG}; color: {WARN_TEXT_MID}; padding: {SPACE_1} {SPACE_3}; border-radius: 6px;")
        self.progress_bar.setValue(0)
        self.btn_cancel.show()

        self.worker = SpecificityWorkerThread(target_fn=fn)
        self.worker.progress_sig.connect(self._on_worker_progress)
        self.worker.finished_sig.connect(lambda res: self._on_worker_finished(res, on_finished))
        self.worker.error_sig.connect(self._on_worker_error)
        self.worker.start()

    def _on_worker_progress(self, pct: float, msg: str) -> None:
        self.progress_bar.setValue(int(pct))
        self.lbl_task_desc.setText(msg)

    def _on_worker_finished(self, res: Any, callback: Optional[Any] = None) -> None:
        self.progress_bar.setValue(100)
        self.lbl_task_desc.setText("Operation completed successfully.")
        self.lbl_global_status.setText("● Ready")
        themed(self.lbl_global_status, "background-color: {BRAND_MINT}; color: {TEXT_BRAND}; padding: {SPACE_1} {SPACE_3}; border-radius: 6px;")
        self.btn_cancel.hide()
        if callback:
            callback(res)

    def _on_worker_error(self, err: str) -> None:
        self.progress_bar.setValue(0)
        self.lbl_task_desc.setText(f"Error: {err}")
        self.lbl_global_status.setText("● Error")
        themed(self.lbl_global_status, "background-color: {ERROR_BG}; color: {ERROR_TEXT_DEEP}; padding: {SPACE_1} {SPACE_3}; border-radius: 6px;")
        self.btn_cancel.hide()
        QMessageBox.critical(self, "Task Error", f"An error occurred during execution:\n{err}")

    def _on_cancel_task(self) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.lbl_task_desc.setText("Cancelling task...")
