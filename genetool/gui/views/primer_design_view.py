"""
Primer Design & In-Silico PCR View for GeneTool.

Unified workspace providing:
1. Primer3 Thermodynamic Primer Design (parameters, target/excluded regions, candidate table)
2. Primer & Probe Biophysical Evaluation (Tm, GC, delta G, hairpins, homodimers, heterodimers)
3. In-Silico PCR Simulation (IPCRESS / Native Windows engine, amplicons, mismatches, single-primer amplification)
4. Inclusion / Exclusion Analysis (Multi-genome cohorts, sensitivity % on targets, cross-reactivity % on non-targets)
5. Probe Evaluation (Internal hybridization probe evaluation with BLAST+ / native alignment)
6. Results & Reports Export (CSV, TSV, FASTA, OLC JSON, and Scientific Markdown)
7. Engine & Dependency Diagnostics (Live health checks for Primer3, BLAST+, IPCRESS, Native PCR)
8. Scientific Guidance & Methodology Assistant (DeepMind Science Skills guidance layer)
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, QThread, Signal, Slot
from PySide6.QtGui import QColor, QCursor, QFont
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from genetool.gui.icons import icon, icon_button
from genetool.gui.layout_utils import scrollable, select_tab
from genetool.gui.theme import active_tokens, themed
from genetool.gui.theme import (
    BORDER_DEFAULT,
    BRAND_EMERALD,
    BRAND_FOREST,
    BRAND_MINT,
    BRAND_SAGE,
    BRAND_TEAL,
    STATUS_ERROR,
    STATUS_SUCCESS,
    SURFACE_APP,
    SURFACE_CARD,
    SURFACE_SAGE,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)
from genetool.primers.engine_manager import EngineManager
from genetool.primers.inclusion_exclusion import InclusionExclusionEvaluator, PrimerPairCohortSummary
from genetool.primers.insilico_pcr_runner import InSilicoPcrRunner
from genetool.primers.models import (
    CandidatePair,
    InSilicoPcrParams,
    PairEvaluation,
    PcrProduct,
    Primer3DesignParams,
    PrimerEvaluation,
    ProbeResult,
)
from genetool.primers.primer3_runner import Primer3Runner
from genetool.primers.primer3_service import Primer3Service
from genetool.primers.primer_evaluation import PrimerEvaluator
from genetool.primers.probe_evaluator import ProbeEvaluator
from genetool.primers.reference_dataset_manager import ReferenceDatasetManager
from genetool.primers.report_exporter import PrimerReportExporter
from genetool.primers.science_assistant import ScienceMethodologyAssistant
from genetool.services.library_service import LibraryService


# -----------------------------------------------------------------------------
# Background Worker Threads for Non-Blocking UI
# -----------------------------------------------------------------------------

class Primer3Worker(QThread):
    finished_signal = Signal(list, str)

    def __init__(self, service: Primer3Service, template: str, params: Primer3DesignParams):
        super().__init__()
        self.service = service
        self.template = template
        self.params = params

    def run(self):
        try:
            candidates = self.service.design(self.template, self.params)
            self.finished_signal.emit(candidates, "")
        except Exception as e:
            self.finished_signal.emit([], str(e))


class InSilicoPcrWorker(QThread):
    finished_signal = Signal(list, str)

    def __init__(
        self,
        runner: InSilicoPcrRunner,
        fwd: str,
        rev: str,
        pair_name: str,
        fasta_path: str,
        params: InSilicoPcrParams,
    ):
        super().__init__()
        self.runner = runner
        self.fwd = fwd
        self.rev = rev
        self.pair_name = pair_name
        self.fasta_path = fasta_path
        self.params = params

    def run(self):
        try:
            products = self.runner.run_insilico_pcr(
                fwd_primer=self.fwd,
                rev_primer=self.rev,
                pair_name=self.pair_name,
                template_fasta_path=self.fasta_path,
                params=self.params,
            )
            self.finished_signal.emit(products, "")
        except Exception as e:
            self.finished_signal.emit([], str(e))


class CohortWorker(QThread):
    progress_signal = Signal(int, int, str)
    finished_signal = Signal(list, str)

    def __init__(
        self,
        evaluator: InclusionExclusionEvaluator,
        primer_pairs: List[Dict[str, str]],
        inc_files: List[str],
        exc_files: List[str],
        pcr_params: InSilicoPcrParams,
    ):
        super().__init__()
        self.evaluator = evaluator
        self.primer_pairs = primer_pairs
        self.inc_files = inc_files
        self.exc_files = exc_files
        self.pcr_params = pcr_params
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        try:
            results = self.evaluator.evaluate_cohorts(
                self.primer_pairs,
                self.inc_files,
                self.exc_files,
                self.pcr_params,
                progress_callback=lambda cur, tot, msg: self.progress_signal.emit(cur, tot, msg),
                cancel_check=lambda: self._cancelled,
            )
            self.finished_signal.emit(results, "")
        except Exception as e:
            self.finished_signal.emit([], str(e))


# -----------------------------------------------------------------------------
# Main View Class
# -----------------------------------------------------------------------------

class PrimerDesignView(QWidget):
    """Integrated Primer Design & In-Silico PCR Workstation View."""

    def __init__(self, project_dir: Optional[Path] = None, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.project_dir = Path(project_dir) if project_dir else Path.cwd()

        # Backend engines & services
        self.engine_mgr = EngineManager()
        self.primer3_service = Primer3Service(engine_manager=self.engine_mgr)
        self.evaluator = PrimerEvaluator()
        self.pcr_runner = InSilicoPcrRunner(engine_manager=self.engine_mgr)
        self.probe_evaluator = ProbeEvaluator(engine_manager=self.engine_mgr)
        self.cohort_evaluator = InclusionExclusionEvaluator(pcr_runner=self.pcr_runner)
        self.dataset_mgr = ReferenceDatasetManager()
        self.library_service = LibraryService()

        # Session data
        self.current_candidates: List[CandidatePair] = []
        self.current_evaluations: List[PairEvaluation] = []
        self.current_pcr_products: List[PcrProduct] = []
        self.current_cohort_results: List[PrimerPairCohortSummary] = []

        self._init_ui()
        self._check_engine_status_initial()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 16, 20, 16)
        main_layout.setSpacing(12)

        # 1. Header Card
        header_card = QFrame()
        header_card.setObjectName("pd_header_card")
        themed(header_card, """
            QFrame#pd_header_card {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 10px;
                padding: {SPACE_3} {SPACE_4};
            }}
        """)
        hdr_layout = QHBoxLayout(header_card)
        hdr_layout.setContentsMargins(4, 4, 4, 4)
        hdr_layout.setSpacing(12)

        # Title col
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        lbl_title = QLabel("Primer Design & In-Silico PCR Suite")
        themed(lbl_title, "font-size: {TEXT_MD}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        lbl_sub = QLabel("Thermodynamic Primer3 design, OLC IPCRESS simulation, multi-genome cohorts, and probe evaluation")
        themed(lbl_sub, "font-size: {TEXT_XS}; color: {TEXT_SECONDARY};")
        title_box.addWidget(lbl_title)
        title_box.addWidget(lbl_sub)
        hdr_layout.addLayout(title_box)

        hdr_layout.addStretch()

        # Status pills
        self.lbl_pill_primer3 = QLabel("Primer3: Checking...")
        themed(self.lbl_pill_primer3, """
            background-color: {BRAND_MINT};
            color: {TEXT_BRAND};
            font-size: {TEXT_XS};
            font-weight: {WEIGHT_STRONG};
            padding: {SPACE_1} {SPACE_3};
            border-radius: 6px;
        """)
        hdr_layout.addWidget(self.lbl_pill_primer3, 0, Qt.AlignmentFlag.AlignVCenter)

        self.lbl_pill_pcr = QLabel("PCR: Native Engine Active")
        themed(self.lbl_pill_pcr, """
            background-color: {INFO_BG};
            color: {INFO_TEXT_DEEP};
            font-size: {TEXT_XS};
            font-weight: 700;
            padding: 4px 12px;
            border-radius: 6px;
        """)
        hdr_layout.addWidget(self.lbl_pill_pcr, 0, Qt.AlignmentFlag.AlignVCenter)

        main_layout.addWidget(header_card)

        # 2. Main Tab Widget
        self.tabs = QTabWidget()
        self.tabs.setUsesScrollButtons(True)
        if self.tabs.tabBar():
            self.tabs.tabBar().setElideMode(Qt.TextElideMode.ElideNone)
        themed(self.tabs, """
            QTabWidget::pane {{
                border: 1px solid {BORDER_DEFAULT};
                background: {SURFACE_CARD};
                border-radius: 8px;
            }}
            QTabBar::tab {{
                background: {SURFACE_SUBTLE2};
                color: {TEXT_SECONDARY};
                padding: {SPACE_2} {SPACE_3};
                font-weight: {WEIGHT_MEDIUM};
                font-size: {TEXT_XS};
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                margin-right: {SPACE_1};
            }}
            QTabBar::tab:selected {{
                background: {SURFACE_CARD};
                color: {TEXT_BRAND};
                border-top: 2px solid {BRAND_TEAL};
                font-weight: {WEIGHT_STRONG};
            }}
            QTabBar::tab:hover:!selected {{
                background: {MINT_SOFT};
            }}
            QTabBar QToolButton {{
                background-color: {SURFACE_SUBTLE2};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 4px;
                margin: 1px;
                padding: 1px;
            }}
            QTabBar QToolButton:hover {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
            }}
        """)

        # Add tabs
        self.tab_design = self._create_tab_design()
        self.tab_eval = self._create_tab_evaluation()
        self.tab_insilico = self._create_tab_insilico()
        self.tab_cohort = self._create_tab_cohort()
        self.tab_probe = self._create_tab_probe()
        self.tab_reports = self._create_tab_reports()
        self.tab_diag = self._create_tab_diagnostics()
        self.tab_science = self._create_tab_science()

        self.tabs.addTab(scrollable(self.tab_design), icon("target"), "Primer Design")
        self.tabs.addTab(scrollable(self.tab_eval), icon("search"), "Evaluation")
        self.tabs.addTab(scrollable(self.tab_insilico), icon("flask"), "In-Silico PCR")
        self.tabs.addTab(scrollable(self.tab_cohort), icon("users"), "Cohorts")
        self.tabs.addTab(scrollable(self.tab_probe), icon("dna"), "Probe Binding")
        self.tabs.addTab(scrollable(self.tab_reports), icon("file"), "Reports")
        self.tabs.addTab(scrollable(self.tab_diag), icon("settings"), "Diagnostics")
        self.tabs.addTab(scrollable(self.tab_science), icon("library"), "Guidance")

        self.tabs.setTabToolTip(0, "Automated oligonucleotide design via Primer3 nearest-neighbor thermodynamics")
        self.tabs.setTabToolTip(1, "Individual and primer-pair biophysical stability and dimerization evaluation")
        self.tabs.setTabToolTip(2, "In-silico PCR experiment simulation (IPCRESS / Native Windows engine)")
        self.tabs.setTabToolTip(3, "Multi-genome inclusion and exclusion cohort sensitivity/specificity testing")
        self.tabs.setTabToolTip(4, "Internal hybridization probe (e.g. TaqMan) binding evaluation via BLAST+")
        self.tabs.setTabToolTip(5, "Tabular CSV/TSV, FASTA amplicons, OLC JSON, and scientific report exports")
        self.tabs.setTabToolTip(6, "Health checks and independent self-tests for external engines and dependencies")
        self.tabs.setTabToolTip(7, "DeepMind Science Skills biophysical guidelines, dbSNP masking, and citations")

        main_layout.addWidget(self.tabs)

    # -------------------------------------------------------------------------
    # TAB 1: Primer Design (Primer3)
    # -------------------------------------------------------------------------
    def _create_tab_design(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # Upper splitter: Left = Sequence & Parameters, Right = Candidate Table
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(8)
        themed(splitter, """
            QSplitter::handle:horizontal {{
                background-color: {BORDER_DEFAULT};
                border-radius: 3px;
                margin: 4px 1px;
            }}
            QSplitter::handle:horizontal:hover {{
                background-color: {PRIMARY_FILL};
            }}
        """)

        # --- Left Panel: Inputs & Parameters inside Scroll Area ("slider for access") ---
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        left_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        left_scroll.setMinimumWidth(500)
        themed(left_scroll, """
            QScrollArea {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
            }}
            QScrollArea > QWidget > QWidget {{
                background-color: {SURFACE_CARD};
            }}
            QScrollBar:vertical {{
                background: {SURFACE_SUBTLE};
                width: 9px;
                border-radius: 4px;
            }}
            QScrollBar::handle:vertical {{
                background: {MINT_BORDER};
                min-height: 28px;
                border-radius: 4px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {BRAND_TEAL};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
        """)

        left_card = QWidget()
        left_card.setObjectName("primerLeftCard")
        themed(left_card, """
            QWidget#primerLeftCard {{
                background-color: {SURFACE_CARD};
            }}
        """)
        left_layout = QVBoxLayout(left_card)
        left_layout.setContentsMargins(8, 8, 8, 8)
        left_layout.setSpacing(6)

        # Template Sequence Input
        lbl_seq = QLabel("Target DNA Template Sequence (5' → 3'):")
        themed(lbl_seq, "font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; font-size: {TEXT_SM}; background: transparent;")
        left_layout.addWidget(lbl_seq)

        self.txt_template = QTextEdit()
        self.txt_template.setPlaceholderText("Paste target DNA sequence in plain text or FASTA format (e.g. >gene_1\nATGCGATCG...)...")
        self.txt_template.setFont(QFont("Consolas", 10))
        themed(self.txt_template, """
            QTextEdit {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                padding: {SPACE_2};
                color: {TEXT_PRIMARY};
            }}
            QTextEdit:focus {{
                border: 1px solid {BRAND_TEAL};
                background: {SURFACE_CARD};
            }}
        """)
        self.txt_template.setMinimumHeight(70)
        self.txt_template.setMaximumHeight(90)
        left_layout.addWidget(self.txt_template)

        # Template Quick Action Buttons
        btn_box = QHBoxLayout()
        btn_box.setSpacing(6)
        btn_load_file = icon_button("Load FASTA", "folder")
        btn_load_file.setMinimumHeight(28)
        themed(btn_load_file, """
            QPushButton {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 5px;
                padding: {SPACE_1} {SPACE_2};
                font-size: {TEXT_XS};
                font-weight: {WEIGHT_MEDIUM};
                color: {TEXT_PRIMARY};
            }}
            QPushButton:hover {{
                background-color: {MINT_SOFT};
                border-color: {BRAND_TEAL};
            }}
        """)
        btn_load_file.clicked.connect(self._on_load_template_file)
        btn_box.addWidget(btn_load_file)

        btn_load_lib = icon_button("Local Library", "library")
        btn_load_lib.setMinimumHeight(28)
        themed(btn_load_lib, """
            QPushButton {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 5px;
                padding: {SPACE_1} {SPACE_2};
                font-size: {TEXT_XS};
                font-weight: {WEIGHT_MEDIUM};
                color: {TEXT_PRIMARY};
            }}
            QPushButton:hover {{
                background-color: {MINT_SOFT};
                border-color: {BRAND_TEAL};
            }}
        """)
        btn_load_lib.clicked.connect(self._on_load_template_from_library)
        btn_box.addWidget(btn_load_lib)

        btn_demo = icon_button("Load Demo", "bulb")
        btn_demo.setMinimumHeight(28)
        themed(btn_demo, """
            QPushButton {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 5px;
                padding: {SPACE_1} {SPACE_2};
                font-size: {TEXT_XS};
                font-weight: {WEIGHT_MEDIUM};
                color: {TEXT_PRIMARY};
            }}
            QPushButton:hover {{
                background-color: {MINT_SOFT};
                border-color: {BRAND_TEAL};
            }}
        """)
        btn_demo.clicked.connect(self._on_load_demo_sequence)
        btn_box.addWidget(btn_demo)
        left_layout.addLayout(btn_box)

        # Parameter Accordion / GroupBox
        params_group = QGroupBox("Primer3 Biophysical Parameters")
        themed(params_group, """
            QGroupBox {{
                background-color: {SURFACE_CARD};
                font-weight: {WEIGHT_STRONG};
                font-size: {TEXT_XS};
                color: {TEXT_BRAND};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                margin-top: {SPACE_2};
                padding-top: {SPACE_2};
                padding-bottom: {SPACE_2};
                padding-left: {SPACE_2};
                padding-right: {SPACE_2};
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
                background-color: {SURFACE_CARD};
            }}
            QLabel {{
                background: transparent;
            }}
        """)
        grid = QGridLayout(params_group)
        grid.setVerticalSpacing(8)
        grid.setHorizontalSpacing(8)
        grid.setColumnStretch(0, 0)
        grid.setColumnStretch(1, 1)

        # 1. Primer Size
        lbl_size = QLabel("Primer Size (bp):")
        themed(lbl_size, "font-size: {TEXT_XS}; color: {TEXT_PRIMARY};")
        grid.addWidget(lbl_size, 0, 0)
        size_box = QHBoxLayout()
        size_box.setSpacing(4)
        lbl_smin = QLabel("Min:")
        themed(lbl_smin, "font-size: {TEXT_XS}; color: {TEXT_MUTED};")
        self.spin_size_min = QSpinBox()
        self.spin_size_min.setRange(10, 60)
        self.spin_size_min.setValue(18)
        lbl_sopt = QLabel("Opt:")
        themed(lbl_sopt, "font-size: {TEXT_XS}; color: {TEXT_MUTED};")
        self.spin_size_opt = QSpinBox()
        self.spin_size_opt.setRange(10, 60)
        self.spin_size_opt.setValue(20)
        lbl_smax = QLabel("Max:")
        themed(lbl_smax, "font-size: {TEXT_XS}; color: {TEXT_MUTED};")
        self.spin_size_max = QSpinBox()
        self.spin_size_max.setRange(10, 60)
        self.spin_size_max.setValue(25)
        size_box.addWidget(lbl_smin)
        size_box.addWidget(self.spin_size_min)
        size_box.addWidget(lbl_sopt)
        size_box.addWidget(self.spin_size_opt)
        size_box.addWidget(lbl_smax)
        size_box.addWidget(self.spin_size_max)
        grid.addLayout(size_box, 0, 1)

        # 2. Melting Temp (Tm)
        lbl_tm = QLabel("Melting Temp (°C):")
        themed(lbl_tm, "font-size: {TEXT_XS}; color: {TEXT_PRIMARY};")
        grid.addWidget(lbl_tm, 1, 0)
        tm_box = QHBoxLayout()
        tm_box.setSpacing(4)
        lbl_tmin = QLabel("Min:")
        themed(lbl_tmin, "font-size: {TEXT_XS}; color: {TEXT_MUTED};")
        self.spin_tm_min = QDoubleSpinBox()
        self.spin_tm_min.setRange(30.0, 90.0)
        self.spin_tm_min.setDecimals(1)
        self.spin_tm_min.setValue(57.0)
        lbl_topt = QLabel("Opt:")
        themed(lbl_topt, "font-size: {TEXT_XS}; color: {TEXT_MUTED};")
        self.spin_tm_opt = QDoubleSpinBox()
        self.spin_tm_opt.setRange(30.0, 90.0)
        self.spin_tm_opt.setDecimals(1)
        self.spin_tm_opt.setValue(60.0)
        lbl_tmax = QLabel("Max:")
        themed(lbl_tmax, "font-size: {TEXT_XS}; color: {TEXT_MUTED};")
        self.spin_tm_max = QDoubleSpinBox()
        self.spin_tm_max.setRange(30.0, 90.0)
        self.spin_tm_max.setDecimals(1)
        self.spin_tm_max.setValue(63.0)
        tm_box.addWidget(lbl_tmin)
        tm_box.addWidget(self.spin_tm_min)
        tm_box.addWidget(lbl_topt)
        tm_box.addWidget(self.spin_tm_opt)
        tm_box.addWidget(lbl_tmax)
        tm_box.addWidget(self.spin_tm_max)
        grid.addLayout(tm_box, 1, 1)

        # 3. Product Size Range
        lbl_prod = QLabel("Product Size (bp):")
        themed(lbl_prod, "font-size: {TEXT_XS}; color: {TEXT_PRIMARY};")
        grid.addWidget(lbl_prod, 2, 0)
        prod_box = QHBoxLayout()
        prod_box.setSpacing(4)
        lbl_pmin = QLabel("Min:")
        themed(lbl_pmin, "font-size: {TEXT_XS}; color: {TEXT_MUTED};")
        self.spin_prod_min = QSpinBox()
        self.spin_prod_min.setRange(30, 20000)
        self.spin_prod_min.setValue(100)
        lbl_pto = QLabel("to")
        themed(lbl_pto, "font-size: {TEXT_XS}; color: {TEXT_MUTED};")
        lbl_pmax = QLabel("Max:")
        themed(lbl_pmax, "font-size: {TEXT_XS}; color: {TEXT_MUTED};")
        self.spin_prod_max = QSpinBox()
        self.spin_prod_max.setRange(30, 20000)
        self.spin_prod_max.setValue(500)
        prod_box.addWidget(lbl_pmin)
        prod_box.addWidget(self.spin_prod_min)
        prod_box.addWidget(lbl_pto)
        prod_box.addWidget(lbl_pmax)
        prod_box.addWidget(self.spin_prod_max)
        grid.addLayout(prod_box, 2, 1)

        # 4. GC% & Max Tm Diff
        lbl_gc = QLabel("GC% & Max ΔTm:")
        themed(lbl_gc, "font-size: {TEXT_XS}; color: {TEXT_PRIMARY};")
        grid.addWidget(lbl_gc, 3, 0)
        gc_box = QHBoxLayout()
        gc_box.setSpacing(4)
        lbl_gmin = QLabel("Min:")
        themed(lbl_gmin, "font-size: {TEXT_XS}; color: {TEXT_MUTED};")
        self.spin_gc_min = QDoubleSpinBox()
        self.spin_gc_min.setDecimals(1)
        self.spin_gc_min.setValue(30.0)
        lbl_gmax = QLabel("Max:")
        themed(lbl_gmax, "font-size: {TEXT_XS}; color: {TEXT_MUTED};")
        self.spin_gc_max = QDoubleSpinBox()
        self.spin_gc_max.setDecimals(1)
        self.spin_gc_max.setValue(70.0)
        lbl_dtm = QLabel("ΔTm:")
        themed(lbl_dtm, "font-size: {TEXT_XS}; color: {TEXT_MUTED};")
        self.spin_tm_diff = QDoubleSpinBox()
        self.spin_tm_diff.setDecimals(1)
        self.spin_tm_diff.setValue(2.0)
        self.spin_tm_diff.setToolTip("Maximum allowed Tm difference between forward and reverse primers")
        gc_box.addWidget(lbl_gmin)
        gc_box.addWidget(self.spin_gc_min)
        gc_box.addWidget(lbl_gmax)
        gc_box.addWidget(self.spin_gc_max)
        gc_box.addWidget(lbl_dtm)
        gc_box.addWidget(self.spin_tm_diff)
        grid.addLayout(gc_box, 3, 1)

        # 5. Salt Concentrations
        lbl_salt = QLabel("Salts (Na / Mg / dNTP):")
        themed(lbl_salt, "font-size: {TEXT_XS}; color: {TEXT_PRIMARY};")
        grid.addWidget(lbl_salt, 4, 0)
        salt_box = QHBoxLayout()
        salt_box.setSpacing(4)
        lbl_na = QLabel("Na:")
        themed(lbl_na, "font-size: {TEXT_XS}; color: {TEXT_MUTED};")
        self.spin_mono = QDoubleSpinBox()
        self.spin_mono.setDecimals(1)
        self.spin_mono.setValue(50.0)
        self.spin_mono.setSuffix("mM")
        lbl_mg = QLabel("Mg:")
        themed(lbl_mg, "font-size: {TEXT_XS}; color: {TEXT_MUTED};")
        self.spin_diva = QDoubleSpinBox()
        self.spin_diva.setDecimals(1)
        self.spin_diva.setValue(1.5)
        self.spin_diva.setSuffix("mM")
        lbl_dntp = QLabel("dNTP:")
        themed(lbl_dntp, "font-size: {TEXT_XS}; color: {TEXT_MUTED};")
        self.spin_dntp = QDoubleSpinBox()
        self.spin_dntp.setDecimals(2)
        self.spin_dntp.setValue(0.6)
        self.spin_dntp.setSuffix("mM")
        salt_box.addWidget(lbl_na)
        salt_box.addWidget(self.spin_mono)
        salt_box.addWidget(lbl_mg)
        salt_box.addWidget(self.spin_diva)
        salt_box.addWidget(lbl_dntp)
        salt_box.addWidget(self.spin_dntp)
        grid.addLayout(salt_box, 4, 1)

        # 6. Target Region
        lbl_tgt = QLabel("Target Region:")
        themed(lbl_tgt, "font-size: {TEXT_XS}; color: {TEXT_PRIMARY};")
        grid.addWidget(lbl_tgt, 5, 0)
        self.txt_target_region = QLineEdit()
        self.txt_target_region.setPlaceholderText("start,length e.g. 100,50")
        grid.addWidget(self.txt_target_region, 5, 1)

        # 7. Excluded Regions
        lbl_excl = QLabel("Excluded Regions:")
        themed(lbl_excl, "font-size: {TEXT_XS}; color: {TEXT_PRIMARY};")
        grid.addWidget(lbl_excl, 6, 0)
        self.txt_excluded_regions = QLineEdit()
        self.txt_excluded_regions.setPlaceholderText("e.g. 50,20 200,30")
        grid.addWidget(self.txt_excluded_regions, 6, 1)

        # 8. Candidates to return
        lbl_ret = QLabel("Candidates to Return:")
        themed(lbl_ret, "font-size: {TEXT_XS}; color: {TEXT_PRIMARY};")
        grid.addWidget(lbl_ret, 7, 0)
        self.spin_num_return = QSpinBox()
        self.spin_num_return.setRange(1, 20)
        self.spin_num_return.setValue(5)
        self.spin_num_return.setFixedWidth(70)
        grid.addWidget(self.spin_num_return, 7, 1)

        left_layout.addWidget(params_group)

        # Big Design Button
        self.btn_design = icon_button("Design Primers with Primer3", "play", role="on-dark")
        self.btn_design.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_design.setMinimumHeight(38)
        themed(self.btn_design, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                font-size: {TEXT_BASE};
                font-weight: {WEIGHT_STRONG};
                padding: 9px;
                border-radius: 6px;
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
            QPushButton:disabled {{
                background-color: {TEXT_MUTED2};
            }}
        """)
        self.btn_design.clicked.connect(self._on_run_primer3_design)
        left_layout.addWidget(self.btn_design)

        left_scroll.setWidget(left_card)
        splitter.addWidget(left_scroll)

        # --- Right Panel: Candidate Pairs Table & Action Grid ---
        right_card = QFrame()
        right_card.setMinimumWidth(440)
        right_layout = QVBoxLayout(right_card)
        right_layout.setContentsMargins(6, 4, 4, 4)
        right_layout.setSpacing(8)

        lbl_results = QLabel("Candidate Primer Pairs (Sorted by Primer3 Penalty Score):")
        themed(lbl_results, "font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; font-size: {TEXT_SM};")
        right_layout.addWidget(lbl_results)

        self.table_candidates = QTableWidget()
        self.table_candidates.setColumnCount(10)
        self.table_candidates.setHorizontalHeaderLabels([
            "#", "Forward Primer (5'→3')", "Tm", "GC%",
            "Reverse Primer (5'→3')", "Tm", "GC%",
            "Product", "Penalty", "Rating"
        ])
        self.table_candidates.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table_candidates.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table_candidates.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.table_candidates.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        themed(self.table_candidates, """
            QTableWidget {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                gridline-color: {GRID_LINE};
                font-size: {TEXT_XS};
            }}
            QHeaderView::section {{
                background-color: {SELECTION_BG};
                color: {TEXT_BRAND};
                font-weight: {WEIGHT_STRONG};
                font-size: {TEXT_XS};
                padding: {SPACE_2} {SPACE_1};
                border: none;
                border-right: 1px solid {DIALOG_FIELD_BORDER};
                border-bottom: 1px solid {DIALOG_FIELD_BORDER};
            }}
            QTableWidget::item:selected {{
                background-color: {MINT_SOFT};
                color: {TEXT_BRAND};
            }}
        """)

        hdr = self.table_candidates.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(7, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(8, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(9, QHeaderView.ResizeMode.Stretch)

        self.table_candidates.setColumnWidth(0, 32)
        self.table_candidates.setColumnWidth(1, 160)
        self.table_candidates.setColumnWidth(4, 160)
        self.table_candidates.itemSelectionChanged.connect(self._on_candidate_selected)
        right_layout.addWidget(self.table_candidates)

        # Action buttons in a 2x2 grid (prevents clipping & overlapping)
        actions_grid = QGridLayout()
        actions_grid.setSpacing(6)
        actions_grid.setContentsMargins(0, 2, 0, 0)

        # One shared template for the four result actions, so they stay in
        # step with each other and with the theme.
        btn_style = """
            QPushButton {{
                background-color: {SURFACE_APP};
                color: {TEXT_BRAND};
                border: 1px solid {MINT_BORDER};
                border-radius: 6px;
                font-size: {TEXT_XS};
                font-weight: {WEIGHT_STRONG};
                padding: {SPACE_2} {SPACE_3};
            }}
            QPushButton:hover {{
                background-color: {MINT_SOFT};
                border-color: {BRAND_TEAL};
                color: {BRAND_TEAL};
            }}
            QPushButton:disabled {{
                background-color: {DISABLED_BG};
                color: {TEXT_MUTED2};
                border-color: {BORDER_DEFAULT};
            }}
        """

        self.btn_send_pcr = icon_button("Send to In-Silico PCR", "flask")
        self.btn_send_pcr.setMinimumHeight(32)
        themed(self.btn_send_pcr, btn_style)
        self.btn_send_pcr.setEnabled(False)
        self.btn_send_pcr.clicked.connect(self._on_send_selected_to_pcr)
        actions_grid.addWidget(self.btn_send_pcr, 0, 0)

        self.btn_send_eval = icon_button("Send to Evaluation", "search")
        self.btn_send_eval.setMinimumHeight(32)
        themed(self.btn_send_eval, btn_style)
        self.btn_send_eval.setEnabled(False)
        self.btn_send_eval.clicked.connect(self._on_send_selected_to_eval)
        actions_grid.addWidget(self.btn_send_eval, 0, 1)

        self.btn_save_lib = icon_button("Save to Local Library", "library")
        self.btn_save_lib.setMinimumHeight(32)
        themed(self.btn_save_lib, btn_style)
        self.btn_save_lib.setEnabled(False)
        self.btn_save_lib.clicked.connect(self._on_save_selected_to_library)
        actions_grid.addWidget(self.btn_save_lib, 1, 0)

        self.btn_export_cands = icon_button("Export CSV / FASTA", "save")
        self.btn_export_cands.setMinimumHeight(32)
        themed(self.btn_export_cands, btn_style)
        self.btn_export_cands.setEnabled(False)
        self.btn_export_cands.clicked.connect(self._on_export_candidates)
        actions_grid.addWidget(self.btn_export_cands, 1, 1)

        right_layout.addLayout(actions_grid)
        splitter.addWidget(right_card)

        # The parameter grid needs ~610 px to show Min/Opt/Max without clipping.
        splitter.setSizes([620, 640])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter)

        return widget

    # -------------------------------------------------------------------------
    # TAB 2: Primer Evaluation (Thermodynamics)
    # -------------------------------------------------------------------------
    def _create_tab_evaluation(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        # Inputs Card
        in_card = QFrame()
        in_card.setObjectName("pd_in_card")
        themed(in_card, """
            QFrame#pd_in_card {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
                padding: {SPACE_3};
            }}
        """)
        in_layout = QGridLayout(in_card)
        in_layout.setSpacing(8)

        in_layout.addWidget(QLabel("Forward Primer (5'→3'):"), 0, 0)
        self.txt_eval_fwd = QLineEdit()
        self.txt_eval_fwd.setFont(QFont("Consolas", 10))
        self.txt_eval_fwd.setPlaceholderText("e.g. TGACGTCGATGCTAGCTAGC")
        in_layout.addWidget(self.txt_eval_fwd, 0, 1)

        in_layout.addWidget(QLabel("Reverse Primer (5'→3'):"), 1, 0)
        self.txt_eval_rev = QLineEdit()
        self.txt_eval_rev.setFont(QFont("Consolas", 10))
        self.txt_eval_rev.setPlaceholderText("e.g. ATAGCGCTAGCTAGCTGATC")
        in_layout.addWidget(self.txt_eval_rev, 1, 1)

        in_layout.addWidget(QLabel("Internal Probe (Optional 5'→3'):"), 2, 0)
        self.txt_eval_probe = QLineEdit()
        self.txt_eval_probe.setFont(QFont("Consolas", 10))
        self.txt_eval_probe.setPlaceholderText("e.g. CCGTCGATCGATCGAAC (TaqMan probe)")
        in_layout.addWidget(self.txt_eval_probe, 2, 1)

        btn_eval = icon_button("Compute Biophysical Thermodynamics", "microscope", role="on-dark")
        themed(btn_eval, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                font-weight: {WEIGHT_STRONG};
                padding: {SPACE_2};
                border-radius: 6px;
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        btn_eval.clicked.connect(self._on_run_primer_evaluation)
        in_layout.addWidget(btn_eval, 3, 0, 1, 2)

        layout.addWidget(in_card)

        # Output Display
        self.eval_output_card = QTextEdit()
        self.eval_output_card.setReadOnly(True)
        self.eval_output_card.setFont(QFont("Consolas", 10))
        themed(self.eval_output_card, """
            QTextEdit {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
                padding: {SPACE_3};
            }}
        """)
        layout.addWidget(self.eval_output_card)

        return widget

    # -------------------------------------------------------------------------
    # TAB 3: In-Silico PCR
    # -------------------------------------------------------------------------
    def _create_tab_insilico(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        # Config Card
        cfg_card = QFrame()
        cfg_card.setObjectName("pd_cfg_card")
        themed(cfg_card, """
            QFrame#pd_cfg_card {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
                padding: {SPACE_3};
            }}
        """)
        cfg_layout = QGridLayout(cfg_card)
        cfg_layout.setSpacing(8)

        # Primers
        cfg_layout.addWidget(QLabel("Pair Name:"), 0, 0)
        self.txt_pcr_pair_name = QLineEdit("Assay_Pair_1")
        cfg_layout.addWidget(self.txt_pcr_pair_name, 0, 1)

        cfg_layout.addWidget(QLabel("Forward Primer (5'→3'):"), 1, 0)
        self.txt_pcr_fwd = QLineEdit()
        self.txt_pcr_fwd.setFont(QFont("Consolas", 10))
        cfg_layout.addWidget(self.txt_pcr_fwd, 1, 1)

        cfg_layout.addWidget(QLabel("Reverse Primer (5'→3'):"), 2, 0)
        self.txt_pcr_rev = QLineEdit()
        self.txt_pcr_rev.setFont(QFont("Consolas", 10))
        cfg_layout.addWidget(self.txt_pcr_rev, 2, 1)

        # Template Selection
        cfg_layout.addWidget(QLabel("Target Genome / Template FASTA:"), 3, 0)
        tmpl_row = QHBoxLayout()
        self.txt_pcr_fasta_path = QLineEdit()
        self.txt_pcr_fasta_path.setPlaceholderText("Select reference genome or target FASTA file...")
        tmpl_row.addWidget(self.txt_pcr_fasta_path)
        btn_browse_pcr_fasta = icon_button("Browse...", "folder")
        btn_browse_pcr_fasta.clicked.connect(self._on_browse_pcr_fasta)
        tmpl_row.addWidget(btn_browse_pcr_fasta)
        cfg_layout.addLayout(tmpl_row, 3, 1)

        # Parameters
        cfg_layout.addWidget(QLabel("Max Mismatches per Primer:"), 4, 0)
        mm_box = QHBoxLayout()
        mm_box.setSpacing(6)
        self.spin_pcr_mismatch = QSpinBox()
        self.spin_pcr_mismatch.setRange(0, 5)
        self.spin_pcr_mismatch.setValue(0)
        self.spin_pcr_mismatch.setFixedWidth(60)
        mm_box.addWidget(self.spin_pcr_mismatch)
        mm_box.addWidget(QLabel("Amplicon Size:"))
        self.spin_pcr_min_size = QSpinBox()
        self.spin_pcr_min_size.setRange(30, 100000)
        self.spin_pcr_min_size.setValue(50)
        self.spin_pcr_min_size.setFixedWidth(75)
        self.spin_pcr_min_size.setSuffix(" bp")
        mm_box.addWidget(self.spin_pcr_min_size)
        mm_box.addWidget(QLabel("to"))
        self.spin_pcr_max_size = QSpinBox()
        self.spin_pcr_max_size.setRange(30, 100000)
        self.spin_pcr_max_size.setValue(2000)
        self.spin_pcr_max_size.setFixedWidth(75)
        self.spin_pcr_max_size.setSuffix(" bp")
        mm_box.addWidget(self.spin_pcr_max_size)
        mm_box.addStretch()
        cfg_layout.addLayout(mm_box, 4, 1)

        self.btn_run_pcr = icon_button("Run In-Silico PCR Simulation", "flask", role="on-dark")
        self.btn_run_pcr.setMinimumHeight(34)
        themed(self.btn_run_pcr, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                font-weight: {WEIGHT_STRONG};
                padding: {SPACE_2};
                border-radius: 6px;
                font-size: {TEXT_SM};
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        self.btn_run_pcr.clicked.connect(self._on_run_insilico_pcr)
        cfg_layout.addWidget(self.btn_run_pcr, 5, 0, 1, 2)

        layout.addWidget(cfg_card)

        # Products Table
        lbl_hits = QLabel("Predicted In-Silico PCR Amplicons:")
        themed(lbl_hits, "font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; font-size: {TEXT_SM};")
        layout.addWidget(lbl_hits)

        self.table_pcr_hits = QTableWidget()
        self.table_pcr_hits.setColumnCount(8)
        self.table_pcr_hits.setHorizontalHeaderLabels([
            "Pair", "Target Sequence ID", "Amplicon Size", "Coordinates",
            "Strand", "Product Type", "Mismatches (F/R)", "Inspect"
        ])
        self.table_pcr_hits.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table_pcr_hits.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.table_pcr_hits.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        themed(self.table_pcr_hits, """
            QTableWidget {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                gridline-color: {GRID_LINE};
                font-size: {TEXT_XS};
            }}
            QHeaderView::section {{
                background-color: {SELECTION_BG};
                color: {TEXT_BRAND};
                font-weight: {WEIGHT_STRONG};
                font-size: {TEXT_XS};
                padding: {SPACE_2} {SPACE_1};
                border: none;
                border-right: 1px solid {DIALOG_FIELD_BORDER};
                border-bottom: 1px solid {DIALOG_FIELD_BORDER};
            }}
        """)
        hdr_pcr = self.table_pcr_hits.horizontalHeader()
        hdr_pcr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr_pcr.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        hdr_pcr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr_pcr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr_pcr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr_pcr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        hdr_pcr.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        hdr_pcr.setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        self.table_pcr_hits.itemSelectionChanged.connect(self._on_pcr_product_selected)
        layout.addWidget(self.table_pcr_hits)

        # Amplicon Sequence Viewer
        lbl_amp = QLabel("Amplicon Sequence Inspector (5'→3'):")
        themed(lbl_amp, "font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; font-size: {TEXT_XS};")
        layout.addWidget(lbl_amp)

        self.txt_amplicon_view = QTextEdit()
        self.txt_amplicon_view.setReadOnly(True)
        self.txt_amplicon_view.setFont(QFont("Consolas", 10))
        self.txt_amplicon_view.setMaximumHeight(100)
        layout.addWidget(self.txt_amplicon_view)

        return widget

    # -------------------------------------------------------------------------
    # TAB 4: Inclusion / Exclusion Analysis
    # -------------------------------------------------------------------------
    def _create_tab_cohort(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        # Cohort Folder Setup
        setup_card = QFrame()
        setup_card.setObjectName("pd_setup_card")
        themed(setup_card, """
            QFrame#pd_setup_card {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
                padding: {SPACE_3};
            }}
        """)
        grid = QGridLayout(setup_card)
        grid.setSpacing(8)

        grid.addWidget(QLabel("Inclusion Cohort Directory (Positive Targets):"), 0, 0)
        inc_row = QHBoxLayout()
        self.txt_inc_dir = QLineEdit()
        inc_row.addWidget(self.txt_inc_dir)
        btn_inc_browse = icon_button("Browse...", "folder")
        btn_inc_browse.clicked.connect(self._on_browse_inc_dir)
        inc_row.addWidget(btn_inc_browse)
        grid.addLayout(inc_row, 0, 1)

        grid.addWidget(QLabel("Exclusion Cohort Directory (Negative Controls):"), 1, 0)
        exc_row = QHBoxLayout()
        self.txt_exc_dir = QLineEdit()
        exc_row.addWidget(self.txt_exc_dir)
        btn_exc_browse = icon_button("Browse...", "folder", role="on-dark")
        btn_exc_browse.clicked.connect(self._on_browse_exc_dir)
        exc_row.addWidget(btn_exc_browse)
        grid.addLayout(exc_row, 1, 1)

        # Run button & progress
        self.btn_run_cohort = icon_button("Run Multi-Genome Cohort Screening", "users", role="on-dark")
        themed(self.btn_run_cohort, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                font-weight: {WEIGHT_STRONG};
                padding: 9px;
                border-radius: 6px;
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        self.btn_run_cohort.clicked.connect(self._on_run_cohort_screening)
        grid.addWidget(self.btn_run_cohort, 2, 0, 1, 2)

        self.cohort_progress = QProgressBar()
        self.cohort_progress.setVisible(False)
        grid.addWidget(self.cohort_progress, 3, 0, 1, 2)

        layout.addWidget(setup_card)

        # Cohort Summary Table
        lbl_sum = QLabel("Cohort Screening Analytical Metrics:")
        themed(lbl_sum, "font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; font-size: {TEXT_SM};")
        layout.addWidget(lbl_sum)

        self.table_cohort_summary = QTableWidget()
        self.table_cohort_summary.setColumnCount(8)
        self.table_cohort_summary.setHorizontalHeaderLabels([
            "Primer Pair", "Inclusion Total", "Inclusion Amplified", "Sensitivity (%)",
            "Exclusion Total", "Exclusion Amplified", "Cross-Reactivity (%)", "Specificity (%)"
        ])
        self.table_cohort_summary.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table_cohort_summary)

        return widget

    # -------------------------------------------------------------------------
    # TAB 5: Probe Evaluation
    # -------------------------------------------------------------------------
    def _create_tab_probe(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        p_card = QFrame()
        p_card.setObjectName("pd_p_card")
        themed(p_card, """
            QFrame#pd_p_card {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
                padding: {SPACE_3};
            }}
        """)
        grid = QGridLayout(p_card)
        grid.setSpacing(8)

        grid.addWidget(QLabel("Probe Name:"), 0, 0)
        self.txt_probe_name = QLineEdit("Assay_Probe_1")
        grid.addWidget(self.txt_probe_name, 0, 1)

        grid.addWidget(QLabel("Probe Sequence (5'→3'):"), 1, 0)
        self.txt_probe_seq = QLineEdit()
        self.txt_probe_seq.setFont(QFont("Consolas", 10))
        self.txt_probe_seq.setPlaceholderText("e.g. CCGTCGATCGATCGAAC")
        grid.addWidget(self.txt_probe_seq, 1, 1)

        grid.addWidget(QLabel("Target Amplicon / Template:"), 2, 0)
        self.txt_probe_target = QTextEdit()
        self.txt_probe_target.setFont(QFont("Consolas", 10))
        self.txt_probe_target.setMaximumHeight(80)
        self.txt_probe_target.setPlaceholderText("Paste target amplicon or genomic sequence...")
        grid.addWidget(self.txt_probe_target, 2, 1)

        btn_eval_probe = icon_button("Evaluate Probe Hybridization", "dna", role="on-dark")
        themed(btn_eval_probe, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                font-weight: {WEIGHT_STRONG};
                padding: {SPACE_2};
                border-radius: 6px;
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        btn_eval_probe.clicked.connect(self._on_evaluate_probe)
        grid.addWidget(btn_eval_probe, 3, 0, 1, 2)

        layout.addWidget(p_card)

        # Output Text
        self.txt_probe_output = QTextEdit()
        self.txt_probe_output.setReadOnly(True)
        self.txt_probe_output.setFont(QFont("Consolas", 10))
        layout.addWidget(self.txt_probe_output)

        return widget

    # -------------------------------------------------------------------------
    # TAB 6: Results & Reports
    # -------------------------------------------------------------------------
    def _create_tab_reports(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        # Export Buttons Row
        exp_bar = QHBoxLayout()
        exp_bar.setSpacing(8)

        btn_exp_csv = icon_button("Export Candidates CSV", "chart")
        btn_exp_csv.clicked.connect(self._on_export_csv)
        exp_bar.addWidget(btn_exp_csv)

        btn_exp_olc = icon_button("Export OLC JSON", "clipboard")
        btn_exp_olc.clicked.connect(self._on_export_olc_json)
        exp_bar.addWidget(btn_exp_olc)

        btn_exp_fasta = icon_button("Export Amplicons FASTA", "dna")
        btn_exp_fasta.clicked.connect(self._on_export_amplicons_fasta)
        exp_bar.addWidget(btn_exp_fasta)

        btn_exp_md = icon_button("Export Scientific Markdown", "file")
        btn_exp_md.clicked.connect(self._on_export_markdown)
        exp_bar.addWidget(btn_exp_md)

        layout.addLayout(exp_bar)

        # Report Preview
        lbl_prev = QLabel("Report Preview:")
        themed(lbl_prev, "font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; font-size: {TEXT_SM};")
        layout.addWidget(lbl_prev)

        self.txt_report_preview = QTextEdit()
        self.txt_report_preview.setFont(QFont("Consolas", 10))
        self.txt_report_preview.setReadOnly(True)
        layout.addWidget(self.txt_report_preview)

        return widget

    # -------------------------------------------------------------------------
    # TAB 7: Engine Diagnostics
    # -------------------------------------------------------------------------
    def _create_tab_diagnostics(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        lbl_desc = QLabel("Computational Engines & External Dependency Health Status:")
        themed(lbl_desc, "font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; font-size: {TEXT_BASE};")
        layout.addWidget(lbl_desc)

        diag_card = QFrame()
        diag_card.setObjectName("pd_diag_card")
        themed(diag_card, """
            QFrame#pd_diag_card {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
                padding: {SPACE_3};
            }}
        """)
        grid = QGridLayout(diag_card)
        grid.setSpacing(10)

        # Primer3
        grid.addWidget(QLabel("Primer3 Thermodynamic Engine:"), 0, 0)
        self.lbl_diag_primer3 = QLabel("Detecting...")
        grid.addWidget(self.lbl_diag_primer3, 0, 1)
        btn_test_p3 = QPushButton("Test Primer3")
        btn_test_p3.clicked.connect(self._on_test_primer3)
        grid.addWidget(btn_test_p3, 0, 2)

        # BLAST+
        grid.addWidget(QLabel("NCBI BLAST+ (blastn):"), 1, 0)
        self.lbl_diag_blast = QLabel("Detecting...")
        grid.addWidget(self.lbl_diag_blast, 1, 1)
        btn_test_blast = QPushButton("Test BLAST+")
        btn_test_blast.clicked.connect(self._on_test_blast)
        grid.addWidget(btn_test_blast, 1, 2)

        # IPCRESS / Native PCR
        grid.addWidget(QLabel("IPCRESS / Native PCR Engine:"), 2, 0)
        self.lbl_diag_pcr = QLabel("Detecting...")
        grid.addWidget(self.lbl_diag_pcr, 2, 1)
        btn_test_pcr = QPushButton("Test Native PCR")
        btn_test_pcr.clicked.connect(self._on_test_native_pcr)
        grid.addWidget(btn_test_pcr, 2, 2)

        layout.addWidget(diag_card)

        # Diagnostic Log
        lbl_log = QLabel("Engine Diagnostic Log:")
        themed(lbl_log, "font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; font-size: {TEXT_XS};")
        layout.addWidget(lbl_log)

        self.txt_diag_log = QTextEdit()
        self.txt_diag_log.setReadOnly(True)
        self.txt_diag_log.setFont(QFont("Consolas", 10))
        layout.addWidget(self.txt_diag_log)

        return widget

    # -------------------------------------------------------------------------
    # TAB 8: Scientific Guidance
    # -------------------------------------------------------------------------
    def _create_tab_science(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        c_layout = QVBoxLayout(content)
        c_layout.setSpacing(12)

        # Disclaimer banner
        disclaimer = QFrame()
        disclaimer.setObjectName("pd_disclaimer")
        themed(disclaimer, """
            QFrame#pd_disclaimer {{
                background-color: {WARN_BG};
                border: 1px solid {WARN_BORDER};
                border-radius: 8px;
                padding: 12px;
            }}
        """)
        d_layout = QVBoxLayout(disclaimer)
        lbl_d_title = QLabel("Scientific Disclaimer: Computational Prediction vs. Empirical Validation")
        themed(lbl_d_title, "font-weight: {WEIGHT_STRONG}; color: {WARN_TEXT_DEEP}; font-size: {TEXT_SM};")
        lbl_d_body = QLabel(
            "Computational primer design and in-silico PCR predictions evaluate theoretical thermodynamic stability "
            "and sequence complementarity under idealized salt and temperature conditions. Actual PCR amplification "
            "efficiency, specificity, and yield are subject to chromatin structure, template secondary structures, "
            "and experimental conditions, and must be empirically validated on the bench."
        )
        lbl_d_body.setWordWrap(True)
        themed(lbl_d_body, "color: {WARN_TEXT_DEEP}; font-size: {TEXT_XS};")
        d_layout.addWidget(lbl_d_title)
        d_layout.addWidget(lbl_d_body)
        c_layout.addWidget(disclaimer)

        # DeepMind Science Principles
        principles_card = QFrame()
        principles_card.setObjectName("pd_principles_card")
        themed(principles_card, """
            QFrame#pd_principles_card {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
                padding: {SPACE_3};
            }}
        """)
        p_layout = QVBoxLayout(principles_card)
        p_layout.setSpacing(8)

        lbl_p_title = QLabel("Grounded DeepMind Science Guidance & Quality Checks")
        themed(lbl_p_title, "font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND}; font-size: {TEXT_BASE};")
        p_layout.addWidget(lbl_p_title)

        guidance_text = (
            "<b>1. Biopython Foundations (IUPAC & Sequence Integrity)</b><br>"
            "All candidate primers and templates are strictly validated against standard IUPAC nucleotide codes. "
            "Degenerate bases are accommodated during thermodynamic and in-silico PCR alignment.<br><br>"
            "<b>2. dbSNP Masking Advisory (Preventing 3' Allele Drop-Out)</b><br>"
            "Ensure the 3' terminal 5 nucleotides of both forward and reverse primers are free of high-frequency "
            "single-nucleotide polymorphisms (SNPs with MAF &gt; 0.01). Mismatches at the 3'-OH terminus destabilize "
            "Taq polymerase extension by up to 1000-fold, causing complete allele drop-out in diagnostic assays.<br><br>"
            "<b>3. UCSC Evolutionary Conservation</b><br>"
            "When designing universal or cross-species primers, anchor the primer binding regions across ultra-conserved "
            "genomic positions (e.g. vertebrate phyloP / phastCons tracks from UCSC) to avoid mutation sensitivity.<br><br>"
            "<b>4. Single-Primer Amplification Detection</b><br>"
            "The in-silico PCR engine specifically monitors for single-primer amplification products (IPCRESS single_A / single_B). "
            "Amplicons generated by a single primer indicate inverted repeats or repetitive elements that can cause PCR artifacts."
        )
        lbl_p_body = QLabel(guidance_text)
        lbl_p_body.setTextFormat(Qt.TextFormat.RichText)
        lbl_p_body.setWordWrap(True)
        themed(lbl_p_body, "color: {TEXT_PRIMARY}; font-size: {TEXT_XS}; line-height: 1.4;")
        p_layout.addWidget(lbl_p_body)

        c_layout.addWidget(principles_card)

        # Citations
        citations_card = QFrame()
        citations_card.setObjectName("pd_citations_card")
        themed(citations_card, """
            QFrame#pd_citations_card {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
                padding: {SPACE_3};
            }}
        """)
        cits_layout = QVBoxLayout(citations_card)
        lbl_c_title = QLabel("Authoritative Literature References & Citations")
        themed(lbl_c_title, "font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND}; font-size: {TEXT_BASE};")
        cits_layout.addWidget(lbl_c_title)

        for cit in ScienceMethodologyAssistant.get_citations():
            lbl_c = QLabel(
                f"• <b>{cit.title}</b><br>"
                f"  <i>{cit.authors}</i> — {cit.journal} ({cit.year}). DOI: {cit.doi}<br>"
                f"  <span style='color: {TEXT_SECONDARY};'>{cit.summary}</span>"
            )
            lbl_c.setTextFormat(Qt.TextFormat.RichText)
            lbl_c.setWordWrap(True)
            lbl_c.setStyleSheet(f"font-size: 11px; margin-bottom: 4px;")
            cits_layout.addWidget(lbl_c)

        c_layout.addWidget(citations_card)
        scroll.setWidget(content)
        layout.addWidget(scroll)

        return widget

    # -------------------------------------------------------------------------
    # Initial Status Check & Diagnostics
    # -------------------------------------------------------------------------
    def _check_engine_status_initial(self):
        diag = self.engine_mgr.get_full_diagnostic()

        # Primer3
        if diag.primer3_available:
            self.lbl_pill_primer3.setText(f"Primer3: Ready ({diag.primer3_version})")
            self.lbl_diag_primer3.setText(f"Ready ({diag.primer3_version})")
        else:
            self.lbl_pill_primer3.setText("Primer3: Missing")
            self.lbl_diag_primer3.setText("Not Available")

        # BLAST+
        if diag.blastn_available:
            self.lbl_diag_blast.setText(f"Available ({diag.blastn_path})")
        else:
            self.lbl_diag_blast.setText("Not Found (Native alignment fallback active)")

        # IPCRESS / Native PCR
        if diag.ipcress_available:
            self.lbl_pill_pcr.setText("PCR: IPCRESS Binary Active")
            self.lbl_diag_pcr.setText(f"IPCRESS Binary ({diag.ipcress_path})")
        else:
            self.lbl_pill_pcr.setText("PCR: Native Engine Active")
            self.lbl_diag_pcr.setText("Native Windows PCR Engine Active (0 external deps)")

        self.txt_diag_log.append("GeneTool Primer Engine initialized.")
        self.txt_diag_log.append(f"• Primer3: {diag.primer3_version} ({'Available' if diag.primer3_available else 'Not installed'})")
        self.txt_diag_log.append(f"• BLAST+: {diag.blastn_path or 'Not in PATH'}")
        self.txt_diag_log.append(f"• IPCRESS: {diag.ipcress_path or 'Native Fallback Engine active'}")

    # -------------------------------------------------------------------------
    # Event Handlers: Tab 1 Primer Design
    # -------------------------------------------------------------------------
    def _on_load_template_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Template FASTA File", str(self.project_dir), "FASTA Files (*.fasta *.fa *.fna);;All Files (*.*)"
        )
        if path:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    self.txt_template.setText(f.read())
            except Exception as e:
                QMessageBox.warning(self, "Read Error", f"Could not read file: {e}")

    def _on_load_template_from_library(self):
        try:
            records = self.library_service.list_records(limit=100)
            if not records:
                QMessageBox.information(self, "Local Library", "No sequences currently stored in Local Library.")
                return

            items = [f"{r.get('accession', '')} - {r.get('description', '')[:50]}" for r in records]
            from PySide6.QtWidgets import QInputDialog
            item, ok = QInputDialog.getItem(self, "Local Library", "Select sequence to design primers for:", items, 0, False)
            if ok and item:
                acc = item.split(" - ")[0].strip()
                match = next((r for r in records if r.get("accession") == acc), None)
                if match:
                    seq = match.get("sequence", "")
                    self.txt_template.setText(f">{acc}\n{seq}")
        except Exception as e:
            QMessageBox.warning(self, "Library Error", f"Failed to load from library: {e}")

    def _on_load_demo_sequence(self):
        demo = (
            ">NM_000546.6 Homo sapiens tumor protein p53 (TP53), transcript variant 1, mRNA\n"
            "GATGGGATTGGGGTTTTCCCCTCCCATGTGCTCAAGACTGGCGCTAAAAGTTTTGAGCTTCTCAAAAGTCTAGAGCCAC\n"
            "CGTCCAGGGAGCAGGTAGCTGCTGGGCTCCGGGGACACTTTGCGTTCGGGCTGGGAGCGTGCTTTCCACGACGGTGACA\n"
            "CGCTTCCCTGGATTGGCAGCCAGACTGCCTTCCGGGTCACTGCCATGGAGGAGCCGCAGTCAGATCCTAGCGTCGAGCC\n"
            "CCCTCTGAGTCAGGAAACATTTTCAGACCTATGGAAACTACTTCCTGAAAACAACGTTCTGTCCCCCTTGCCGTCCCAA\n"
            "GCAATGGATGATTTGATGCTGTCCCCGGACGATATTGAACAATGGTTCACTGAAGACCCAGGTCCAGATGAAGCTCCCA\n"
            "GAATGCCAGAGGCTGCTCCCCGCGTGGCCCCTGCACCAGCAGCTCCTACACCGGCGGCCCCTGCACCAGCCCCCTCCTG\n"
            "GCCCCTGTCATCTTCTGTCCCTTCCCAGAAAACCTACCAGGGCAGCTACGGTTTCCGTCTGGGCTTCTTGCATTCTGGG\n"
            "ACAGCCAAGTCTGTGACTTGCACGTACTCCCCTGCCCTCAACAAGATGTTTTGCCAACTGGCCAAGACCTGCACTGCGA\n"
        )
        self.txt_template.setText(demo)

    def _on_run_primer3_design(self):
        template_text = self.txt_template.toPlainText().strip()
        if not template_text:
            QMessageBox.warning(self, "Input Error", "Please provide a target DNA template sequence.")
            return

        # Extract sequence from FASTA if needed
        lines = [l.strip() for l in template_text.splitlines() if l.strip()]
        seq_parts = []
        for l in lines:
            if not l.startswith(">"):
                seq_parts.append(l)
        raw_seq = "".join(seq_parts)

        # Build parameters
        params = Primer3DesignParams(
            primer_min_size=self.spin_size_min.value(),
            primer_opt_size=self.spin_size_opt.value(),
            primer_max_size=self.spin_size_max.value(),
            primer_min_tm=self.spin_tm_min.value(),
            primer_opt_tm=self.spin_tm_opt.value(),
            primer_max_tm=self.spin_tm_max.value(),
            primer_max_tm_diff=self.spin_tm_diff.value(),
            primer_min_gc=self.spin_gc_min.value(),
            primer_max_gc=self.spin_gc_max.value(),
            product_size_min=self.spin_prod_min.value(),
            product_size_max=self.spin_prod_max.value(),
            primer_monovalent_conc_mm=self.spin_mono.value(),
            primer_divalent_conc_mm=self.spin_diva.value(),
            primer_dntp_conc_mm=self.spin_dntp.value(),
            num_return=self.spin_num_return.value(),
        )

        target_str = self.txt_target_region.text().strip()
        if target_str:
            try:
                parts = [int(p.strip()) for p in target_str.split(",")]
                if len(parts) == 2:
                    params.target_regions = [(parts[0], parts[1])]
                else:
                    raise ValueError("Expected 'start,length'")
            except Exception as e:
                logging.getLogger(__name__).warning("Invalid target region '%s': %s", target_str, e)
                QMessageBox.warning(self, "Invalid Target Region", f"Could not parse Target Region '{target_str}'. Use 'start,length'.")
                return

        excl_str = self.txt_excluded_regions.text().strip()
        if excl_str:
            try:
                excl_list = []
                for chunk in excl_str.split():
                    parts = [int(p.strip()) for p in chunk.split(",")]
                    if len(parts) == 2:
                        excl_list.append((parts[0], parts[1]))
                    else:
                        raise ValueError("Expected 'start,length'")
                if excl_list:
                    params.excluded_regions = excl_list
            except Exception as e:
                logging.getLogger(__name__).warning("Invalid excluded regions '%s': %s", excl_str, e)
                QMessageBox.warning(self, "Invalid Excluded Regions", f"Could not parse Excluded Regions '{excl_str}'. Use 'start,length'.")
                return

        self.btn_design.setEnabled(False)
        self.btn_design.setText("Designing Primers...")

        self.worker_p3 = Primer3Worker(self.primer3_service, raw_seq, params)
        self.worker_p3.finished_signal.connect(self._on_primer3_finished)
        self.worker_p3.start()

    def _on_primer3_finished(self, candidates: List[CandidatePair], error_msg: str):
        self.btn_design.setEnabled(True)
        self.btn_design.setText("Design Primers with Primer3")

        if error_msg:
            QMessageBox.critical(self, "Primer3 Error", f"Primer design failed: {error_msg}")
            return

        if not candidates:
            QMessageBox.information(
                self, "Primer3 Results",
                "No primer pairs satisfied the current parameter constraints. Try widening the product size or Tm ranges."
            )
            return

        self.current_candidates = candidates
        self._populate_candidates_table(candidates)

    def _populate_candidates_table(self, candidates: List[CandidatePair]):
        self.table_candidates.setRowCount(0)
        evaluator = PrimerEvaluator()
        self.current_evaluations = []

        for c in candidates:
            row = self.table_candidates.rowCount()
            self.table_candidates.insertRow(row)

            # Evaluate biophysical parameters
            peval = evaluator.evaluate_pair(
                fwd_seq=c.forward.sequence,
                rev_seq=c.reverse.sequence,
                pair_name=f"Pair_{c.pair_rank}"
            )
            self.current_evaluations.append(peval)

            self.table_candidates.setItem(row, 0, QTableWidgetItem(str(c.pair_rank)))
            self.table_candidates.setItem(row, 1, QTableWidgetItem(c.forward.sequence))
            self.table_candidates.setItem(row, 2, QTableWidgetItem(f"{c.forward.tm:.1f}"))
            self.table_candidates.setItem(row, 3, QTableWidgetItem(f"{c.forward.gc_percent:.1f}%"))
            self.table_candidates.setItem(row, 4, QTableWidgetItem(c.reverse.sequence))
            self.table_candidates.setItem(row, 5, QTableWidgetItem(f"{c.reverse.tm:.1f}"))
            self.table_candidates.setItem(row, 6, QTableWidgetItem(f"{c.reverse.gc_percent:.1f}%"))
            self.table_candidates.setItem(row, 7, QTableWidgetItem(f"{c.product_size} bp"))
            self.table_candidates.setItem(row, 8, QTableWidgetItem(f"{c.pair_penalty:.3f}"))

            rating_item = QTableWidgetItem(peval.overall_rating)
            if peval.overall_rating == "EXCELLENT":
                rating_item.setForeground(QColor(active_tokens()['SUCCESS_TEXT_DEEP']))
            elif peval.overall_rating == "GOOD":
                rating_item.setForeground(QColor(BRAND_TEAL))
            else:
                rating_item.setForeground(QColor("#D97706"))
            self.table_candidates.setItem(row, 9, rating_item)

        self.btn_export_cands.setEnabled(True)

    def _on_candidate_selected(self):
        selected_rows = self.table_candidates.selectedIndexes()
        has_sel = len(selected_rows) > 0
        self.btn_send_pcr.setEnabled(has_sel)
        self.btn_send_eval.setEnabled(has_sel)
        self.btn_save_lib.setEnabled(has_sel)

    def _on_send_selected_to_pcr(self):
        row = self.table_candidates.currentRow()
        if 0 <= row < len(self.current_candidates):
            c = self.current_candidates[row]
            self.txt_pcr_pair_name.setText(f"Pair_{c.pair_rank}")
            self.txt_pcr_fwd.setText(c.forward.sequence)
            self.txt_pcr_rev.setText(c.reverse.sequence)
            select_tab(self.tabs, self.tab_insilico)

    def _on_send_selected_to_eval(self):
        row = self.table_candidates.currentRow()
        if 0 <= row < len(self.current_candidates):
            c = self.current_candidates[row]
            self.txt_eval_fwd.setText(c.forward.sequence)
            self.txt_eval_rev.setText(c.reverse.sequence)
            select_tab(self.tabs, self.tab_eval)
            self._on_run_primer_evaluation()

    def _on_save_selected_to_library(self):
        row = self.table_candidates.currentRow()
        if 0 <= row < len(self.current_candidates):
            c = self.current_candidates[row]
            try:
                # Store forward primer
                fwd_acc = f"P3_Pair{c.pair_rank}_FWD"
                self.library_service.add_sequence(
                    accession=fwd_acc,
                    description=f"Primer3 Forward Primer (Tm={c.forward.tm:.1f}C, GC={c.forward.gc_percent:.1f}%)",
                    sequence=c.forward.sequence,
                    sequence_type="primer",
                    source="Primer3",
                )
                # Store reverse primer
                rev_acc = f"P3_Pair{c.pair_rank}_REV"
                self.library_service.add_sequence(
                    accession=rev_acc,
                    description=f"Primer3 Reverse Primer (Tm={c.reverse.tm:.1f}C, GC={c.reverse.gc_percent:.1f}%)",
                    sequence=c.reverse.sequence,
                    sequence_type="primer",
                    source="Primer3",
                )
                QMessageBox.information(
                    self, "Local Library",
                    f"Successfully saved Pair {c.pair_rank} ({fwd_acc} and {rev_acc}) to Local Library."
                )
            except Exception as e:
                QMessageBox.warning(self, "Save Failed", f"Could not save primers to Local Library: {e}")

    def _on_export_candidates(self):
        if not self.current_candidates:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Candidate Primers", str(self.project_dir / "candidate_primers.csv"),
            "CSV Files (*.csv);;FASTA Files (*.fasta);;TSV Files (*.tsv)"
        )
        if path:
            if path.endswith(".fasta") or path.endswith(".fa"):
                PrimerReportExporter.export_candidates_fasta(self.current_candidates, path)
            elif path.endswith(".tsv"):
                PrimerReportExporter.export_candidates_csv(self.current_candidates, path, delimiter="\t")
            else:
                PrimerReportExporter.export_candidates_csv(self.current_candidates, path, delimiter=",")
            QMessageBox.information(self, "Export Complete", f"Candidate primers saved to:\n{path}")

    # -------------------------------------------------------------------------
    # Event Handlers: Tab 2 Primer Evaluation
    # -------------------------------------------------------------------------
    def _on_run_primer_evaluation(self):
        fwd = self.txt_eval_fwd.text().strip().upper()
        rev = self.txt_eval_rev.text().strip().upper()
        probe = self.txt_eval_probe.text().strip().upper()

        if not fwd or not rev:
            QMessageBox.warning(self, "Input Error", "Please provide both Forward and Reverse primer sequences.")
            return

        peval = self.evaluator.evaluate_pair(fwd, rev, pair_name="Evaluation_Pair")
        self.txt_eval_probe.text()

        lines = [
            f"=== Primer Pair Biophysical Evaluation ===",
            f"Overall Quality Rating: {peval.overall_rating}",
            "",
            f"Forward Primer: {peval.forward_primer}",
            f"  • Length: {peval.forward_len} bp | GC: {peval.forward_gc_pct:.1f}% | 3' GC Clamp: {'Yes' if peval.forward_has_gc_clamp else 'No'}",
            f"  • Melting Temperature (Tm): {peval.forward_tm:.2f} °C",
            f"  • Homopolymers: {peval.forward_homopolymer_len} nt max run",
            f"  • Hairpin Formation: {'DETECTED (Tm=' + str(round(peval.forward_hairpin_tm, 1)) + '°C, ΔG=' + str(round(peval.forward_hairpin_dg, 2)) + ' kcal/mol)' if peval.forward_has_hairpin else 'None / Minimal'}",
            f"  • Homodimer Formation: {'DETECTED (Tm=' + str(round(peval.forward_homodimer_tm, 1)) + '°C, ΔG=' + str(round(peval.forward_homodimer_dg, 2)) + ' kcal/mol)' if peval.forward_has_homodimer else 'None / Minimal'}",
            "",
            f"Reverse Primer: {peval.reverse_primer}",
            f"  • Length: {peval.reverse_len} bp | GC: {peval.reverse_gc_pct:.1f}% | 3' GC Clamp: {'Yes' if peval.reverse_has_gc_clamp else 'No'}",
            f"  • Melting Temperature (Tm): {peval.reverse_tm:.2f} °C",
            f"  • Homopolymers: {peval.reverse_homopolymer_len} nt max run",
            f"  • Hairpin Formation: {'DETECTED (Tm=' + str(round(peval.reverse_hairpin_tm, 1)) + '°C, ΔG=' + str(round(peval.reverse_hairpin_dg, 2)) + ' kcal/mol)' if peval.reverse_has_hairpin else 'None / Minimal'}",
            f"  • Homodimer Formation: {'DETECTED (Tm=' + str(round(peval.reverse_homodimer_tm, 1)) + '°C, ΔG=' + str(round(peval.reverse_homodimer_dg, 2)) + ' kcal/mol)' if peval.reverse_has_homodimer else 'None / Minimal'}",
            "",
            f"Pair Cross-Hybridization (Heterodimer & ΔTm):",
            f"  • Tm Disparity (|Tm_F - Tm_R|): {peval.tm_difference:.2f} °C",
            f"  • Heterodimer Stability: Tm = {peval.heterodimer_tm_c:.2f} °C, ΔG = {peval.heterodimer_dg_kcal_mol:.2f} kcal/mol",
            f"  • Cross-Annealing Dimer: {'SIGNIFICANT RISK' if peval.has_cross_dimer else 'Low / Acceptable'}",
        ]

        if peval.notes:
            lines.append("")
            lines.append("Warnings & Advisories:")
            for n in peval.notes:
                lines.append(f"  ⚠️ {n}")

        # DeepMind Science Guidance on dbSNP 3' masking
        lines.append("")
        lines.append("--- DeepMind Science SNP Masking Advisory ---")
        lines.append(f"Forward: {ScienceMethodologyAssistant.check_snp_masking_advisory(fwd)}")
        lines.append(f"Reverse: {ScienceMethodologyAssistant.check_snp_masking_advisory(rev)}")

        self.eval_output_card.setText("\n".join(lines))

    # -------------------------------------------------------------------------
    # Event Handlers: Tab 3 In-Silico PCR
    # -------------------------------------------------------------------------
    def _on_browse_pcr_fasta(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Genome or Target FASTA", str(self.project_dir), "FASTA Files (*.fasta *.fa *.fna);;All Files (*.*)"
        )
        if path:
            self.txt_pcr_fasta_path.setText(path)

    def _on_run_insilico_pcr(self):
        fwd = self.txt_pcr_fwd.text().strip().upper()
        rev = self.txt_pcr_rev.text().strip().upper()
        fasta_path = self.txt_pcr_fasta_path.text().strip()
        pair_name = self.txt_pcr_pair_name.text().strip() or "Pair_1"

        if not fwd or not rev:
            QMessageBox.warning(self, "Input Error", "Please provide both Forward and Reverse primer sequences.")
            return

        # If fasta_path is empty, check if we have a template in Tab 1 to write as temp FASTA
        if not fasta_path or not os.path.exists(fasta_path):
            template_text = self.txt_template.toPlainText().strip()
            if template_text:
                tmp_dir = self.project_dir / ".cache"
                tmp_dir.mkdir(parents=True, exist_ok=True)
                fasta_path = str(tmp_dir / "active_template.fasta")
                with open(fasta_path, "w", encoding="utf-8") as f:
                    if not template_text.startswith(">"):
                        f.write(f">Active_Template\n{template_text}\n")
                    else:
                        f.write(template_text)
                self.txt_pcr_fasta_path.setText(fasta_path)
            else:
                QMessageBox.warning(self, "Input Error", "Please specify a target FASTA file or enter a sequence in Tab 1.")
                return

        params = InSilicoPcrParams(
            max_mismatches=self.spin_pcr_mismatch.value(),
            min_amplicon_size=self.spin_pcr_min_size.value(),
            max_amplicon_size=self.spin_pcr_max_size.value(),
            allow_single_primer=True,
        )

        self.btn_run_pcr.setEnabled(False)
        self.btn_run_pcr.setText("Simulating In-Silico PCR...")

        self.worker_pcr = InSilicoPcrWorker(
            self.pcr_runner, fwd, rev, pair_name, fasta_path, params
        )
        self.worker_pcr.finished_signal.connect(self._on_insilico_pcr_finished)
        self.worker_pcr.start()

    def _on_insilico_pcr_finished(self, products: List[PcrProduct], error_msg: str):
        self.btn_run_pcr.setEnabled(True)
        self.btn_run_pcr.setText("Run In-Silico PCR Simulation")

        if error_msg:
            QMessageBox.critical(self, "PCR Simulation Error", f"In-silico PCR failed: {error_msg}")
            return

        self.current_pcr_products = products
        self.table_pcr_hits.setRowCount(0)

        pcr_warnings = getattr(products, "warnings", []) or getattr(self.pcr_runner, "last_warnings", [])
        if pcr_warnings:
            QMessageBox.warning(
                self,
                "In-Silico PCR Warnings",
                "\n".join(pcr_warnings),
            )

        if not products:
            QMessageBox.information(
                self, "In-Silico PCR Results",
                "No PCR products were amplified. Check primer orientations, mismatch tolerance, or amplicon size limits."
            )
            return

        for p in products:
            row = self.table_pcr_hits.rowCount()
            self.table_pcr_hits.insertRow(row)

            self.table_pcr_hits.setItem(row, 0, QTableWidgetItem(p.pair_name))
            self.table_pcr_hits.setItem(row, 1, QTableWidgetItem(p.target_sequence_id))
            self.table_pcr_hits.setItem(row, 2, QTableWidgetItem(f"{p.amplicon_size} bp"))
            self.table_pcr_hits.setItem(row, 3, QTableWidgetItem(f"{p.target_start}..{p.target_end}"))
            self.table_pcr_hits.setItem(row, 4, QTableWidgetItem(p.strand))

            type_item = QTableWidgetItem(p.amplicon_type)
            if p.amplicon_type.startswith("single_"):
                type_item.setForeground(QColor("#DC2626"))
            else:
                type_item.setForeground(QColor(active_tokens()['SUCCESS_TEXT_DEEP']))
            self.table_pcr_hits.setItem(row, 5, type_item)

            self.table_pcr_hits.setItem(row, 6, QTableWidgetItem(f"{p.fwd_mismatches} / {p.rev_mismatches}"))
            self.table_pcr_hits.setItem(row, 7, QTableWidgetItem("View Details"))

        self.table_pcr_hits.selectRow(0)

    def _on_pcr_product_selected(self):
        row = self.table_pcr_hits.currentRow()
        if 0 <= row < len(self.current_pcr_products):
            p = self.current_pcr_products[row]
            self.txt_amplicon_view.setText(
                f">{p.pair_name} | {p.target_sequence_id} | {p.amplicon_size}bp | {p.target_start}..{p.target_end} ({p.strand})\n"
                f"{p.amplicon_sequence}"
            )

    # -------------------------------------------------------------------------
    # Event Handlers: Tab 4 Inclusion / Exclusion
    # -------------------------------------------------------------------------
    def _on_browse_inc_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Select Inclusion Cohort Folder", str(self.project_dir))
        if d:
            self.txt_inc_dir.setText(d)

    def _on_browse_exc_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Select Exclusion Cohort Folder", str(self.project_dir))
        if d:
            self.txt_exc_dir.setText(d)

    def _on_run_cohort_screening(self):
        inc_dir = self.txt_inc_dir.text().strip()
        exc_dir = self.txt_exc_dir.text().strip()

        inc_files = [r.path for r in self.dataset_mgr.scan_directory(inc_dir)] if inc_dir else []
        exc_files = [r.path for r in self.dataset_mgr.scan_directory(exc_dir)] if exc_dir else []

        if not inc_files and not exc_files:
            QMessageBox.warning(self, "Input Error", "Please provide at least one directory containing FASTA files.")
            return

        # Build primer pair list
        pairs = []
        if self.current_candidates:
            for c in self.current_candidates:
                pairs.append({
                    "name": f"Pair_{c.pair_rank}",
                    "forward": c.forward.sequence,
                    "reverse": c.reverse.sequence
                })
        else:
            fwd = self.txt_pcr_fwd.text().strip()
            rev = self.txt_pcr_rev.text().strip()
            if fwd and rev:
                pairs.append({
                    "name": self.txt_pcr_pair_name.text().strip() or "Pair_1",
                    "forward": fwd,
                    "reverse": rev
                })
            else:
                QMessageBox.warning(self, "Input Error", "No primer pairs available. Design or enter primers first.")
                return

        self.cohort_progress.setVisible(True)
        self.cohort_progress.setRange(0, len(pairs) * (len(inc_files) + len(exc_files)))
        self.cohort_progress.setValue(0)
        self.btn_run_cohort.setEnabled(False)

        self.worker_cohort = CohortWorker(
            self.cohort_evaluator,
            pairs,
            inc_files,
            exc_files,
            InSilicoPcrParams(max_mismatches=self.spin_pcr_mismatch.value())
        )
        self.worker_cohort.progress_signal.connect(self._on_cohort_progress)
        self.worker_cohort.finished_signal.connect(self._on_cohort_finished)
        self.worker_cohort.start()

    def _on_cohort_progress(self, current: int, total: int, msg: str):
        self.cohort_progress.setValue(current)

    def _on_cohort_finished(self, results: List[PrimerPairCohortSummary], error_msg: str):
        self.cohort_progress.setVisible(False)
        self.btn_run_cohort.setEnabled(True)

        if error_msg:
            QMessageBox.critical(self, "Cohort Screening Error", f"Screening failed: {error_msg}")
            return

        self.current_cohort_results = results
        self.table_cohort_summary.setRowCount(0)

        for s in results:
            row = self.table_cohort_summary.rowCount()
            self.table_cohort_summary.insertRow(row)

            self.table_cohort_summary.setItem(row, 0, QTableWidgetItem(s.pair_name))
            self.table_cohort_summary.setItem(row, 1, QTableWidgetItem(str(s.inclusion_total)))
            self.table_cohort_summary.setItem(row, 2, QTableWidgetItem(str(s.inclusion_amplified)))

            sens_item = QTableWidgetItem(f"{s.sensitivity_pct:.1f}%")
            if s.sensitivity_pct >= 95.0:
                sens_item.setForeground(QColor(active_tokens()['SUCCESS_TEXT_DEEP']))
            self.table_cohort_summary.setItem(row, 3, sens_item)

            self.table_cohort_summary.setItem(row, 4, QTableWidgetItem(str(s.exclusion_total)))
            self.table_cohort_summary.setItem(row, 5, QTableWidgetItem(str(s.exclusion_amplified)))

            cr_item = QTableWidgetItem(f"{s.cross_reactivity_pct:.1f}%")
            if s.cross_reactivity_pct == 0.0:
                cr_item.setForeground(QColor(active_tokens()['SUCCESS_TEXT_DEEP']))
            else:
                cr_item.setForeground(QColor("#DC2626"))
            self.table_cohort_summary.setItem(row, 6, cr_item)

            spec_item = QTableWidgetItem(f"{s.specificity_pct:.1f}%")
            self.table_cohort_summary.setItem(row, 7, spec_item)

    # -------------------------------------------------------------------------
    # Event Handlers: Tab 5 Probe Evaluation
    # -------------------------------------------------------------------------
    def _on_evaluate_probe(self):
        p_name = self.txt_probe_name.text().strip() or "Probe_1"
        p_seq = self.txt_probe_seq.text().strip().upper()
        # txt_probe_target is a QTextEdit (it has no .text()); accept FASTA too.
        target = "".join(
            l.strip() for l in self.txt_probe_target.toPlainText().splitlines()
            if l.strip() and not l.startswith(">")
        ).upper()

        if not p_seq or not target:
            QMessageBox.warning(self, "Input Error", "Please provide both probe sequence and target sequence.")
            return

        res = self.probe_evaluator.evaluate_probe(p_name, p_seq, target)

        lines = [
            f"=== Probe Hybridization Analysis ===",
            f"Probe: {res.probe_name} ({len(res.probe_seq)} bp)",
            f"Sequence: {res.probe_seq}",
            "",
            f"Hybridization Result: {'BOUND / SPECIFIC' if res.is_bound else 'UNBOUND / INSUFFICIENT MATCH'}",
            f"  • Sequence Identity: {res.identity_pct:.1f}%",
            f"  • Alignment Length: {res.alignment_length} bp",
            f"  • Binding Position: {res.start_pos}..{res.end_pos} (Strand: {res.strand})",
            f"  • Mismatches: {res.mismatches} bp",
            f"  • Execution Details: {res.details}",
        ]
        self.txt_probe_output.setText("\n".join(lines))

    # -------------------------------------------------------------------------
    # Event Handlers: Tab 6 Reports & Exports
    # -------------------------------------------------------------------------
    def _on_export_csv(self):
        if not self.current_candidates:
            QMessageBox.information(self, "Export", "No candidate pairs to export.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export Candidates CSV", str(self.project_dir / "primers.csv"), "CSV Files (*.csv)")
        if path:
            PrimerReportExporter.export_candidates_csv(self.current_candidates, path)
            QMessageBox.information(self, "Exported", f"Exported to {path}")

    def _on_export_olc_json(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export OLC JSON", str(self.project_dir / "insilico_pcr_results.json"), "JSON Files (*.json)")
        if path:
            PrimerReportExporter.export_olc_combined_json(
                run_metadata={"template": "GeneTool PCR Run"},
                primer_pairs=[{"name": f"Pair_{c.pair_rank}", "fwd": c.forward.sequence, "rev": c.reverse.sequence} for c in self.current_candidates],
                pcr_products=self.current_pcr_products,
                evaluations=self.current_evaluations,
                output_path=path
            )
            QMessageBox.information(self, "Exported", f"OLC JSON saved to {path}")

    def _on_export_amplicons_fasta(self):
        if not self.current_pcr_products:
            QMessageBox.information(self, "Export", "No PCR products to export.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export Amplicons FASTA", str(self.project_dir / "amplicons.fasta"), "FASTA Files (*.fasta)")
        if path:
            PrimerReportExporter.export_amplicons_fasta(self.current_pcr_products, path)
            QMessageBox.information(self, "Exported", f"FASTA saved to {path}")

    def _on_export_markdown(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Scientific Markdown", str(self.project_dir / "primer_report.md"), "Markdown Files (*.md)")
        if path:
            PrimerReportExporter.export_scientific_markdown_report(
                title="PCR Primer Panel & In-Silico Specificity Report",
                target_name=self.txt_pcr_pair_name.text().strip() or "Target_Gene",
                candidates=self.current_candidates,
                evaluations=self.current_evaluations,
                pcr_products=self.current_pcr_products,
                output_path=path
            )
            try:
                with open(path, "r", encoding="utf-8") as f:
                    self.txt_report_preview.setText(f.read())
            except Exception as e:
                logging.getLogger(__name__).warning("Failed to load report preview from %s: %s", path, e)
            QMessageBox.information(self, "Exported", f"Report saved to {path}")

    # -------------------------------------------------------------------------
    # Event Handlers: Tab 7 Diagnostics
    # -------------------------------------------------------------------------
    def _on_test_primer3(self):
        res = self.engine_mgr.test_primer3()
        self.txt_diag_log.append(f"\n[TEST] Primer3 Test Result:")
        self.txt_diag_log.append(f"  Success: {res.get('success')}")
        self.txt_diag_log.append(f"  Details: {res.get('details')}")

    def _on_test_blast(self):
        res = self.engine_mgr.test_blastn()
        self.txt_diag_log.append(f"\n[TEST] BLAST+ Test Result:")
        self.txt_diag_log.append(f"  Success: {res.get('success')}")
        self.txt_diag_log.append(f"  Details: {res.get('details')}")

    def _on_test_native_pcr(self):
        res = self.engine_mgr.test_native_pcr()
        self.txt_diag_log.append(f"\n[TEST] Native PCR Test Result:")
        self.txt_diag_log.append(f"  Success: {res.get('success')}")
        self.txt_diag_log.append(f"  Details: {res.get('details')}")
