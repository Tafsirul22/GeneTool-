"""Transcript & Protein Tools screen view: Spliced transcript extraction, separate mature mRNA and CDS,
automatic translation, six-frame ORF prediction, splice-boundary validation, and GFF3/GTF association.
Styled with the botanical scientific design system (Deep Forest Green, Deep Teal, Amber Module Accent, Exon Diagram).
"""

from __future__ import annotations
import logging
import math
from pathlib import Path
import time
from typing import Dict, List, Optional, Tuple
import uuid

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QCursor, QFont
from PySide6.QtWidgets import (
    QSizePolicy,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from genetool.core.models import LocationSpan, MoleculeType, SequenceRecord
from genetool.core.orf import OrfFinder, PredictedOrf
from genetool.core.parsers import GffParser
from genetool.core.sequence import gc_content, reverse_complement
from genetool.core.splicing import (
    SplicingEngine,
    SpliceJunctionReport,
    SpliceValidationReport,
    TranscriptFeature,
)
from genetool.core.translation import GeneticTranslator, TranslationResult
from genetool.gui.dialogs.library_picker_dialog import LibraryPickerDialog
from genetool.gui.icons import icon, icon_button
from genetool.gui.layout_utils import fit_cell_widget, pill_strip, scrollable
from genetool.gui.theme import active_tokens, themed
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
    ACCENT_PROTEIN,
    BG_PROTEIN,
    BORDER_PROTEIN,
    STATUS_SUCCESS,
    STATUS_WARNING,
    STATUS_ERROR,
    ExonDiagramWidget,
)
from genetool.services.derivation_pipeline import DerivationPipeline
from genetool.services.export import ExportService
from genetool.services.library_service import LibraryService
from genetool.storage.project import Project


def format_sequence_with_line_numbers(seq: str, line_length: int = 60, chunk_size: int = 10) -> str:
    """Formats a nucleotide or protein sequence with 1-based line numbers and spaced chunks."""
    if not seq:
        return ""
    seq = seq.strip()
    lines = []
    total = len(seq)
    pad = max(6, len(str(total)) + 1)
    for i in range(0, total, line_length):
        chunk = seq[i : i + line_length]
        spaced = " ".join(chunk[j : j + chunk_size] for j in range(0, len(chunk), chunk_size))
        line_num = str(i + 1).rjust(pad)
        lines.append(f"{line_num}  {spaced}")
    return "\n".join(lines)


def make_type_badge(badge_type: str) -> QWidget:
    """A rounded pill naming a feature's type, tinted from the theme."""
    w = QWidget()
    w.setStyleSheet("background: transparent;")
    lay = QHBoxLayout(w)
    lay.setContentsMargins(4, 2, 4, 2)
    lbl = QLabel(badge_type)
    palette = {
        "mrna": ("MINT_SOFT", "TEXT_BRAND", "MINT_BORDER"),
        "gene": ("BG_SEQUENCE", "ACCENT_SEQUENCE", "BORDER_SEQUENCE"),
        "cds": ("WARN_BG", "WARN_TEXT_MID", "WARN_BORDER_SOFT"),
        "exon": ("BG_PHYLOGENY", "ACCENT_PHYLOGENY", "BORDER_PHYLOGENY"),
    }
    bg, fg, border = palette.get(
        badge_type.lower(), ("NEUTRAL_BG", "TEXT_SECONDARY", "NEUTRAL_BORDER2")
    )
    themed(
        lbl,
        """
        background-color: {%s};
        color: {%s};
        border: 1px solid {%s};
        border-radius: 4px;
        padding: 2px 8px;
        font-size: {TEXT_XS};
        font-weight: {WEIGHT_MEDIUM};
        """
        % (bg, fg, border),
    )
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lay.addWidget(lbl)
    lay.addStretch()
    return w


class ToolsView(QWidget):
    """Workstation for transcript extraction, mature mRNA/CDS separation, translation, ORF prediction, and GFF mode."""

    def __init__(self, project: Project, parent=None):
        super().__init__(parent)
        self.project = project
        self.deriv_pipe = DerivationPipeline(project)

        # State caches
        self._current_record: Optional[SequenceRecord] = None
        self._transcripts: List[TranscriptFeature] = []
        self._selected_transcript: Optional[TranscriptFeature] = None

        self._current_mrna: str = ""
        self._current_cds: str = ""
        self._current_protein: str = ""
        self._current_splice_report: Optional[SpliceValidationReport] = None
        self._current_orfs: List[PredictedOrf] = []

        self._init_ui()

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(28, 20, 28, 20)
        main_layout.setSpacing(14)

        # Header banner
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(14)

        icon_box = QLabel()
        icon_box.setPixmap(icon("dna", role="brand").pixmap(16, 16))
        themed(icon_box, """
            background-color: {BG_PROTEIN};
            color: {ACCENT_PROTEIN};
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

        lbl_head = QLabel("Transcript & Protein Tools")
        themed(lbl_head, "font-size: {TEXT_XL}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; letter-spacing: -0.5px;")

        lbl_sub = QLabel("Extract mature transcripts, separate CDS, validate splice junctions, translate proteins, and predict ORFs")
        themed(lbl_sub, "color: {TEXT_SECONDARY}; font-size: {TEXT_BASE};")

        title_box.addWidget(lbl_head)
        title_box.addWidget(lbl_sub)
        hdr_row.addLayout(title_box)
        hdr_row.addStretch()

        btn_use_lib = icon_button("Use Local Library", "library", role="brand")
        btn_use_lib.setObjectName("useLibraryBtn")
        btn_use_lib.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        themed(btn_use_lib, """
            QPushButton {{
                background-color: {SURFACE_CARD};
                color: {BRAND_TEAL};
                border: 1px solid {BRAND_TEAL};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_4};
                font-weight: {WEIGHT_STRONG};
                font-size: {TEXT_SM};
                min-height: 28px;
            }}
            QPushButton:hover {{
                background-color: {SURFACE_SAGE};
            }}
        """)
        btn_use_lib.clicked.connect(self._on_use_library)
        hdr_row.addWidget(btn_use_lib)

        main_layout.addLayout(hdr_row)

        self.tabs = QTabWidget()

        # Tab 1: Transcript & CDS Extraction (Separate panels)
        tab_exon = self._create_transcript_extraction_tab()
        self.tabs.addTab(scrollable(tab_exon), "Transcript && CDS Extraction")

        # Tab 2: Translation Workstation
        tab_trn = self._create_translation_tab()
        self.tabs.addTab(scrollable(tab_trn), "Translation Engine")

        # Tab 3: ORF Finder (Prediction)
        tab_orf = self._create_orf_tab()
        self.tabs.addTab(scrollable(tab_orf), "Six-Frame ORF Prediction")

        # Tab 4: GFF3 / GTF Mode
        tab_gff = self._create_gff_tab()
        self.tabs.addTab(scrollable(tab_gff), "GFF3 / GTF Annotation Mode")

        main_layout.addWidget(self.tabs)
        self.reload_sequences()

    # ========================================================================
    # TAB 1: TRANSCRIPT & CDS EXTRACTION
    # ========================================================================

    def _make_stat_pill(self, title: str, default_val: str = "-") -> QFrame:
        """Helper to create a 2-line stat pill card for sequence metadata."""
        pill = QFrame()
        pill.setObjectName("statPill")
        themed(pill, """
            QFrame#statPill {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
                min-height: 48px;
            }}
            QLabel {{
                background: transparent;
                border: none;
                padding: 0px;
            }}
        """)
        lay = QVBoxLayout(pill)
        lay.setContentsMargins(8, 4, 8, 4)
        lay.setSpacing(1)
        t_lbl = QLabel(title)
        themed(t_lbl, "font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; color: {TEXT_MUTED}; letter-spacing: 0.5px; background: transparent; border: none;")
        v_lbl = QLabel(default_val)
        themed(v_lbl, "font-size: {TEXT_SM}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; background: transparent; border: none;")
        lay.addWidget(t_lbl)
        lay.addWidget(v_lbl)
        pill.t_lbl = t_lbl
        pill.v_lbl = v_lbl
        return pill

    def _create_transcript_extraction_tab(self) -> QWidget:
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(10, 14, 10, 10)
        layout.setSpacing(14)

        # Left Column: Controls & Feature Selector Card (Matching Reference Layout)
        left_card = QFrame()
        left_card.setObjectName("toolsLeftCard")
        themed(left_card, """
            QFrame#toolsLeftCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 12px;
                padding: {SPACE_3};
            }}
            QLabel {{
                background: transparent;
                border: none;
                padding: 0px;
            }}
        """)
        left_layout = QVBoxLayout(left_card)
        left_layout.setSpacing(10)

        # Card 1: Input Sequence & Annotation Source
        lbl_in_title = QLabel("Input Sequence & Annotation Source")
        themed(lbl_in_title, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        left_layout.addWidget(lbl_in_title)

        lbl_seq = QLabel("Reference Sequence:")
        themed(lbl_seq, "font-size: {TEXT_SM}; font-weight: {WEIGHT_MEDIUM}; color: {TEXT_PRIMARY}; margin-top: {SPACE_1};")
        self.exon_combo_rec = QComboBox()
        self.exon_combo_rec.setMinimumHeight(38)
        self.exon_combo_rec.currentIndexChanged.connect(self._on_exon_rec_changed)
        left_layout.addWidget(lbl_seq)
        left_layout.addWidget(self.exon_combo_rec)

        lbl_src = QLabel("Annotation Source:")
        themed(lbl_src, "font-size: {TEXT_SM}; font-weight: {WEIGHT_MEDIUM}; color: {TEXT_PRIMARY}; margin-top: {SPACE_1};")
        self.exon_combo_source = QComboBox()
        self.exon_combo_source.setMinimumHeight(38)
        self.exon_combo_source.addItem("GenBank Features (Embedded)", "genbank")
        self.exon_combo_source.addItem("Import GFF3 / GTF File...", "gff")
        self.exon_combo_source.addItem("Retrieve RefSeq Transcript from NCBI...", "ncbi")
        self.exon_combo_source.currentIndexChanged.connect(self._on_annotation_source_changed)
        left_layout.addWidget(lbl_src)
        left_layout.addWidget(self.exon_combo_source)

        # Record details card
        self.rec_details_card = QFrame()
        self.rec_details_card.setObjectName("recDetailsCard")
        themed(self.rec_details_card, """
            QFrame#recDetailsCard {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
                padding: {SPACE_2} {SPACE_3};
            }}
            QLabel {{
                background: transparent;
                border: none;
                padding: 0px;
            }}
        """)
        rd_layout = QVBoxLayout(self.rec_details_card)
        rd_layout.setContentsMargins(6, 4, 6, 4)
        self.lbl_rec_details = QLabel("Organism: - | Length: - bp | Features: -")
        themed(self.lbl_rec_details, "font-size: {TEXT_XS}; color: {TEXT_SECONDARY};")
        self.lbl_rec_details.setWordWrap(True)
        rd_layout.addWidget(self.lbl_rec_details)
        left_layout.addWidget(self.rec_details_card)

        # Card 2: Select Gene / Transcript Isoform
        lbl_select_gene = QLabel("Select Gene / Transcript Isoform")
        themed(lbl_select_gene, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; margin-top: {SPACE_1};")
        left_layout.addWidget(lbl_select_gene)

        # Search filter
        self.txt_filter_isoforms = QLineEdit()
        self.txt_filter_isoforms.setPlaceholderText("Filter transcripts or genes...")
        self.txt_filter_isoforms.addAction(icon("search", role="muted"), QLineEdit.ActionPosition.LeadingPosition)
        self.txt_filter_isoforms.setMinimumHeight(30)
        themed(self.txt_filter_isoforms, """
            QLineEdit {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                padding: {SPACE_1} {SPACE_3};
                font-size: {TEXT_SM};
                color: {TEXT_PRIMARY};
            }}
            QLineEdit:focus {{
                border: 1px solid {BRAND_TEAL};
                background-color: {SURFACE_CARD};
            }}
        """)
        self.txt_filter_isoforms.textChanged.connect(self._on_filter_genes_changed)
        left_layout.addWidget(self.txt_filter_isoforms)

        # Isoforms Table matching Reference (Columns: Type, Feature ID, Gene, Span / Exons)
        self.list_genes = QTableWidget()
        self.list_genes.setColumnCount(4)
        self.list_genes.setHorizontalHeaderLabels(["Type", "Feature ID", "Gene", "Span / Exons"])
        self.list_genes.setColumnWidth(0, 68)
        self.list_genes.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.list_genes.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.list_genes.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.list_genes.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.list_genes.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.list_genes.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.list_genes.setAlternatingRowColors(True)
        self.list_genes.setMinimumHeight(150)
        self.list_genes.verticalHeader().setVisible(False)
        self.list_genes.itemSelectionChanged.connect(self._on_gene_selected)
        left_layout.addWidget(self.list_genes)

        # Selected Isoform Summary Box (Mint background card)
        self.summary_box = QFrame()
        self.summary_box.setObjectName("summaryBox")
        themed(self.summary_box, """
            QFrame#summaryBox {{
                background-color: {SURFACE_SAGE};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
                padding: {SPACE_2} {SPACE_3};
                min-height: 48px;
            }}
            QLabel {{
                background: transparent;
                border: none;
                padding: 0px;
            }}
        """)
        sb_layout = QVBoxLayout(self.summary_box)
        sb_layout.setContentsMargins(8, 6, 8, 6)
        sb_layout.setSpacing(4)
        self.lbl_summary_title = QLabel("Selected: -")
        themed(self.lbl_summary_title, "font-size: {TEXT_SM}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
        self.lbl_summary_sub = QLabel("No isoform selected")
        themed(self.lbl_summary_sub, "font-size: {TEXT_XS}; color: {TEXT_SECONDARY};")
        sb_layout.addWidget(self.lbl_summary_title)
        sb_layout.addWidget(self.lbl_summary_sub)
        left_layout.addWidget(self.summary_box)

        # Primary Action Button (Prominent Emerald/Teal)
        btn_extract = icon_button("Extract Spliced Sequences (mRNA && CDS)", "play", role="on-dark")
        themed(btn_extract, """
            QPushButton {{
                background-color: {BRAND_FOREST};
                color: {TEXT_ON_DARK};
                border-radius: 8px;
                padding: {SPACE_3} {SPACE_4};
                font-weight: {WEIGHT_STRONG};
                font-size: {TEXT_BASE};
                min-height: 40px;
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
            QPushButton:pressed {{
                background-color: {BRAND_FOREST};
            }}
        """)
        btn_extract.clicked.connect(self._on_extract_spliced)
        left_layout.addWidget(btn_extract)

        # Secondary Actions Row
        act_row = QHBoxLayout()
        act_row.setSpacing(8)
        btn_auto_trn = icon_button("Auto-Translate CDS", "bolt")
        btn_auto_trn.setObjectName("secondaryBtn")
        btn_auto_trn.setMinimumHeight(34)
        btn_auto_trn.clicked.connect(self._on_auto_translate_cds)

        btn_val_splice = icon_button("Validate Splice Sites", "search")
        btn_val_splice.setObjectName("secondaryBtn")
        btn_val_splice.setMinimumHeight(34)
        btn_val_splice.clicked.connect(self._on_validate_splice_sites)

        act_row.addWidget(btn_auto_trn)
        act_row.addWidget(btn_val_splice)
        left_layout.addLayout(act_row)

        layout.addWidget(left_card, stretch=2)

        # Right Column: Results Subtabs (Mature mRNA, CDS, Splice Validation)
        right_card = QFrame()
        right_card.setObjectName("toolsRightCard")
        themed(right_card, """
            QFrame#toolsRightCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 12px;
                padding: {SPACE_3};
            }}
            QLabel {{
                background: transparent;
                border: none;
                padding: 0px;
            }}
        """)
        right_layout = QVBoxLayout(right_card)
        right_layout.setSpacing(10)

        self.extract_subtabs = QTabWidget()

        # Subtab 1: Mature mRNA
        tab_mrna = self._create_mature_mrna_subtab()
        self.extract_subtabs.addTab(tab_mrna, "Mature mRNA (Spliced)")

        # Subtab 2: CDS (Coding Sequence)
        tab_cds = self._create_cds_subtab()
        self.extract_subtabs.addTab(tab_cds, "Coding Sequence (CDS)")

        # Subtab 3: Splice Boundary Validation
        tab_splice = self._create_splice_validation_subtab()
        self.extract_subtabs.addTab(tab_splice, "Splice Junctions")

        right_layout.addWidget(self.extract_subtabs)
        layout.addWidget(right_card, stretch=3)
        return widget

    def _create_mature_mrna_subtab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # Action Header Row
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(8)
        lbl_card_title = QLabel("Mature mRNA")
        themed(lbl_card_title, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
        hdr_row.addWidget(lbl_card_title)
        hdr_row.addStretch()

        btn_copy = icon_button("Copy", "clipboard")
        btn_copy.setObjectName("secondaryBtn")
        btn_copy.setMinimumHeight(28)
        btn_copy.clicked.connect(lambda: self._copy_text(self._current_mrna or self.txt_mature_mrna.toPlainText()))
        hdr_row.addWidget(btn_copy)

        btn_save = icon_button("Save", "save")
        btn_save.setObjectName("useLibraryBtn")
        btn_save.setMinimumHeight(28)
        btn_save.clicked.connect(self._on_save_mrna_to_library)
        hdr_row.addWidget(btn_save)

        btn_export = icon_button("Export ▾", "download")
        btn_export.setObjectName("secondaryBtn")
        btn_export.setMinimumHeight(28)
        exp_menu = QMenu(self)
        act_fa = exp_menu.addAction("Export FASTA (.fa)...")
        act_fa.triggered.connect(self._on_export_mrna_fasta)
        act_raw = exp_menu.addAction("Export Plain Text (.txt)...")
        act_raw.triggered.connect(self._on_export_mrna_raw)
        btn_export.setMenu(exp_menu)
        hdr_row.addWidget(btn_export)
        layout.addLayout(hdr_row)

        # Six metadata tiles in a 3 x 2 grid: in one row they were wider
        # than the panel at 1536 px and the last ones scrolled out of sight.
        stats_grid = QGridLayout()
        stats_grid.setHorizontalSpacing(8)
        stats_grid.setVerticalSpacing(8)
        self.pill_mrna_tx_id = self._make_stat_pill("TRANSCRIPT ID", "-")
        self.pill_mrna_gene = self._make_stat_pill("GENE", "-")
        self.pill_mrna_org = self._make_stat_pill("ORGANISM", "-")
        self.pill_mrna_len = self._make_stat_pill("LENGTH", "-")
        self.pill_mrna_exons = self._make_stat_pill("EXONS", "-")
        self.pill_mrna_strand = self._make_stat_pill("STRAND", "-")
        for i, pill in enumerate((self.pill_mrna_tx_id, self.pill_mrna_gene, self.pill_mrna_org,
                                  self.pill_mrna_len, self.pill_mrna_exons, self.pill_mrna_strand)):
            stats_grid.addWidget(pill, i // 3, i % 3)
        for col in range(3):
            stats_grid.setColumnStretch(col, 1)
        layout.addLayout(stats_grid)

        # Labels for backward compatibility
        self.lbl_tx_id = QLabel()
        self.lbl_tx_gene = QLabel()
        self.lbl_tx_org = QLabel()
        self.lbl_tx_len = QLabel()

        # Exon Structure Diagram
        lbl_diag = QLabel("Exon Structure Diagram (Proportional 5' → 3' Exons):")
        themed(lbl_diag, "font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; color: {TEXT_MUTED};")
        layout.addWidget(lbl_diag)

        self.exon_diagram = ExonDiagramWidget()
        layout.addWidget(self.exon_diagram)

        # Sequence Display
        lbl_seq_title = QLabel("Spliced Sequence (5' → 3', Monospace 60 bp/line):")
        themed(lbl_seq_title, "font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; color: {TEXT_MUTED};")
        layout.addWidget(lbl_seq_title)

        self.txt_mature_mrna = QPlainTextEdit()
        self.txt_mature_mrna.setReadOnly(True)
        self.txt_mature_mrna.setPlaceholderText("Extracted spliced mature mRNA sequence will appear here...")
        themed(self.txt_mature_mrna, """
            QPlainTextEdit {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
                font-family: 'Cascadia Mono', 'Consolas', 'Courier New', monospace;
                font-size: {TEXT_SM};
                padding: {SPACE_3};
                color: {TEXT_PRIMARY};
            }}
        """)
        self.txt_extracted_seq = self.txt_mature_mrna
        layout.addWidget(self.txt_mature_mrna, stretch=1)

        # Sequence Stats Footer
        self.lbl_mrna_stats_footer = QLabel("GC Content: -%  |  A: -  |  C: -  |  G: -  |  T/U: -  |  Length: - bp")
        themed(self.lbl_mrna_stats_footer, """
            background-color: {SURFACE_APP};
            border: 1px solid {BORDER_DEFAULT};
            border-radius: 6px;
            padding: {SPACE_2} {SPACE_3};
            font-size: {TEXT_XS};
            font-weight: {WEIGHT_MEDIUM};
            color: {TEXT_SECONDARY};
        """)
        layout.addWidget(self.lbl_mrna_stats_footer)

        # Bottom Card: "Sequence Information & Annotations" (2 Columns)
        info_card = QFrame()
        info_card.setObjectName("mrnaInfoCard")
        themed(info_card, """
            QFrame#mrnaInfoCard {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
                padding: {SPACE_2};
            }}
            QLabel {{
                background: transparent;
                border: none;
                padding: 0px;
            }}
        """)
        info_layout = QHBoxLayout(info_card)
        info_layout.setContentsMargins(8, 8, 8, 8)
        info_layout.setSpacing(12)

        # Left Column: Exon Coordinates
        exon_col = QVBoxLayout()
        lbl_ec_title = QLabel("Exon Coordinates (Genomic Boundaries)")
        themed(lbl_ec_title, "font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
        exon_col.addWidget(lbl_ec_title)

        self.table_mrna_exons = QTableWidget(0, 4)
        self.table_mrna_exons.setHorizontalHeaderLabels(["Exon", "Start", "End", "Length"])
        self.table_mrna_exons.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table_mrna_exons.verticalHeader().setVisible(False)
        self.table_mrna_exons.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table_mrna_exons.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table_mrna_exons.setMaximumHeight(90)
        exon_col.addWidget(self.table_mrna_exons)
        info_layout.addLayout(exon_col, stretch=1)

        # Right Column: CDS Properties
        cds_col = QVBoxLayout()
        lbl_cp_title = QLabel("Coding Sequence (CDS) & Translation Properties")
        themed(lbl_cp_title, "font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
        cds_col.addWidget(lbl_cp_title)

        self.lbl_mrna_cds_props = QLabel("Select an isoform and extract to view CDS and translation properties.")
        themed(self.lbl_mrna_cds_props, "font-size: {TEXT_XS}; color: {TEXT_SECONDARY}; line-height: 1.4;")
        self.lbl_mrna_cds_props.setWordWrap(True)
        cds_col.addWidget(self.lbl_mrna_cds_props)
        cds_col.addStretch()
        info_layout.addLayout(cds_col, stretch=1)

        layout.addWidget(info_card)
        return widget

    def _create_cds_subtab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # Action Header Row
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(8)
        lbl_card_title = QLabel("Coding Sequence")
        themed(lbl_card_title, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
        hdr_row.addWidget(lbl_card_title)
        hdr_row.addStretch()

        btn_copy = icon_button("Copy CDS", "clipboard")
        btn_copy.setObjectName("secondaryBtn")
        btn_copy.setMinimumHeight(28)
        btn_copy.clicked.connect(lambda: self._copy_text(self._current_cds or self.txt_cds_seq.toPlainText()))
        hdr_row.addWidget(btn_copy)

        btn_save = icon_button("Save", "save")
        btn_save.setObjectName("useLibraryBtn")
        btn_save.setMinimumHeight(28)
        btn_save.clicked.connect(self._on_save_cds_to_library)
        hdr_row.addWidget(btn_save)

        btn_to_trn = icon_button("Translate to Protein →", "bolt")
        btn_to_trn.setObjectName("secondaryBtn")
        btn_to_trn.setMinimumHeight(28)
        btn_to_trn.clicked.connect(self._on_auto_translate_cds)
        hdr_row.addWidget(btn_to_trn)

        btn_export = icon_button("Export ▾", "download")
        btn_export.setObjectName("secondaryBtn")
        btn_export.setMinimumHeight(28)
        exp_menu = QMenu(self)
        act_fa = exp_menu.addAction("Export CDS as FASTA (.fa)...")
        act_fa.triggered.connect(self._on_export_cds_fasta)
        act_raw = exp_menu.addAction("Export CDS as Plain Text (.txt)...")
        act_raw.triggered.connect(self._on_export_cds_raw)
        btn_export.setMenu(exp_menu)
        hdr_row.addWidget(btn_export)
        layout.addLayout(hdr_row)

        # 6-Stat Metadata Row
        stats_row = QHBoxLayout()
        stats_row.setSpacing(8)
        self.pill_cds_id = self._make_stat_pill("CDS ID", "-")
        self.pill_cds_gene = self._make_stat_pill("GENE", "-")
        self.pill_cds_prot = self._make_stat_pill("PROTEIN ID", "-")
        self.pill_cds_len = self._make_stat_pill("CDS LENGTH", "-")
        self.pill_cds_codons = self._make_stat_pill("CODONS", "-")
        self.pill_cds_complete = self._make_stat_pill("STATUS", "-")
        stats_row.addWidget(self.pill_cds_id)
        stats_row.addWidget(self.pill_cds_gene)
        stats_row.addWidget(self.pill_cds_prot)
        stats_row.addWidget(self.pill_cds_len)
        stats_row.addWidget(self.pill_cds_codons)
        stats_row.addWidget(self.pill_cds_complete)
        layout.addWidget(pill_strip(stats_row))

        # Backward compatibility labels
        self.lbl_cds_id = QLabel()
        self.lbl_cds_prot = QLabel()
        self.lbl_cds_len = QLabel()
        self.lbl_cds_status = QLabel()

        # Sequence Display
        lbl_seq_title = QLabel("Coding Sequence (5' → 3' Reading Frame, Monospace 60 bp/line):")
        themed(lbl_seq_title, "font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; color: {TEXT_MUTED};")
        layout.addWidget(lbl_seq_title)

        self.txt_cds_seq = QPlainTextEdit()
        self.txt_cds_seq.setReadOnly(True)
        self.txt_cds_seq.setPlaceholderText("Extracted coding sequence (CDS) will appear here...")
        themed(self.txt_cds_seq, """
            QPlainTextEdit {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
                font-family: 'Cascadia Mono', 'Consolas', 'Courier New', monospace;
                font-size: {TEXT_SM};
                padding: {SPACE_3};
                color: {TEXT_PRIMARY};
            }}
        """)
        layout.addWidget(self.txt_cds_seq, stretch=1)

        # Sequence Stats Footer
        self.lbl_cds_stats_footer = QLabel("GC Content: -%  |  A: -  |  C: -  |  G: -  |  T: -  |  Length: - bp")
        themed(self.lbl_cds_stats_footer, """
            background-color: {SURFACE_APP};
            border: 1px solid {BORDER_DEFAULT};
            border-radius: 6px;
            padding: {SPACE_2} {SPACE_3};
            font-size: {TEXT_XS};
            font-weight: {WEIGHT_MEDIUM};
            color: {TEXT_SECONDARY};
        """)
        layout.addWidget(self.lbl_cds_stats_footer)

        # Bottom Card: CDS Properties (2 Columns)
        info_card = QFrame()
        info_card.setObjectName("cdsInfoCard")
        themed(info_card, """
            QFrame#cdsInfoCard {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
                padding: {SPACE_2};
            }}
            QLabel {{
                background: transparent;
                border: none;
                padding: 0px;
            }}
        """)
        info_layout = QHBoxLayout(info_card)
        info_layout.setContentsMargins(8, 8, 8, 8)
        info_layout.setSpacing(12)

        left_col = QVBoxLayout()
        lbl_trans_title = QLabel("Translation & Reading Frame Properties")
        themed(lbl_trans_title, "font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
        left_col.addWidget(lbl_trans_title)
        self.lbl_cds_frame_props = QLabel("Reading frame: Frame +1 | Table: 1 (Standard) | Initiation Codon: -")
        themed(self.lbl_cds_frame_props, "font-size: {TEXT_XS}; color: {TEXT_SECONDARY};")
        left_col.addWidget(self.lbl_cds_frame_props)
        info_layout.addLayout(left_col, stretch=1)

        right_col = QVBoxLayout()
        lbl_pep_title = QLabel("Predicted Peptide")
        themed(lbl_pep_title, "font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
        right_col.addWidget(lbl_pep_title)
        self.lbl_cds_pep_props = QLabel("Peptide: - aa | Molecular Weight: - kDa")
        themed(self.lbl_cds_pep_props, "font-size: {TEXT_XS}; color: {TEXT_SECONDARY};")
        right_col.addWidget(self.lbl_cds_pep_props)
        info_layout.addLayout(right_col, stretch=1)

        layout.addWidget(info_card)
        return widget

    def _create_splice_validation_subtab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)

        # Status summary banner
        self.lbl_splice_banner = QLabel("Select a multi-exon transcript and click 'Validate Splice Sites'.")
        themed(self.lbl_splice_banner, """
            background-color: {SURFACE_SAGE};
            color: {TEXT_BRAND};
            border: 1px solid {BORDER_DEFAULT};
            border-radius: 8px;
            padding: {SPACE_2} {SPACE_3};
            font-size: {TEXT_SM};
            font-weight: {WEIGHT_MEDIUM};
        """)
        layout.addWidget(self.lbl_splice_banner)

        # Junctions Table
        self.table_junctions = QTableWidget()
        self.table_junctions.setColumnCount(8)
        self.table_junctions.setHorizontalHeaderLabels([
            "Junction #", "Upstream", "Downstream", "Intron Span", "Length", "Donor Site", "Acceptor Site", "Status"
        ])
        self.table_junctions.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table_junctions.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table_junctions.setAlternatingRowColors(True)
        self.table_junctions.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table_junctions)

        # Detailed Report Area
        self.txt_splice_report = QPlainTextEdit()
        self.txt_splice_report.setReadOnly(True)
        themed(self.txt_splice_report, """
            background-color: {SURFACE_APP};
            border: 1px solid {BORDER_DEFAULT};
            border-radius: 6px;
            font-family: 'Cascadia Mono', 'Consolas', monospace;
            font-size: {TEXT_XS};
            padding: {SPACE_2};
            color: {TEXT_PRIMARY};
            max-height: 120px;
        """)
        layout.addWidget(self.txt_splice_report)

        # Actions
        btn_bar = QHBoxLayout()
        btn_copy_rep = icon_button("Copy Validation Report", "clipboard")
        btn_copy_rep.setObjectName("secondaryBtn")
        btn_copy_rep.clicked.connect(lambda: self._copy_text(self.txt_splice_report.toPlainText()))
        btn_bar.addWidget(btn_copy_rep)

        btn_exp_rep = icon_button("Export Report (.txt)...", "upload")
        btn_exp_rep.setObjectName("secondaryBtn")
        btn_exp_rep.clicked.connect(self._on_export_splice_report)
        btn_bar.addWidget(btn_exp_rep)

        btn_bar.addStretch()
        layout.addLayout(btn_bar)
        return widget

    # ========================================================================
    # TAB 2: TRANSLATION ENGINE
    # ========================================================================

    def _create_translation_tab(self) -> QWidget:
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(10, 14, 10, 10)
        layout.setSpacing(14)

        # Left: Translation Parameters Card
        left_card = QFrame()
        left_card.setObjectName("leftCard")
        themed(left_card, """
            QFrame#leftCard {{ background-color: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 12px; padding: {SPACE_3}; }}
        """)
        left_layout = QVBoxLayout(left_card)
        left_layout.setSpacing(10)

        lbl_trn_params = QLabel("Input mRNA / CDS & Options")
        themed(lbl_trn_params, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        left_layout.addWidget(lbl_trn_params)

        form = QFormLayout()
        self.trn_combo_rec = QComboBox()
        form.addRow("Input Sequence:", self.trn_combo_rec)

        self.trn_combo_frame = QComboBox()
        self.trn_combo_frame.addItem("Frame +1 (Standard 5'->3')", 1)
        self.trn_combo_frame.addItem("Frame +2 (+1 nt offset)", 2)
        self.trn_combo_frame.addItem("Frame +3 (+2 nt offset)", 3)
        self.trn_combo_frame.addItem("Frame -1 (Reverse complement)", -1)
        self.trn_combo_frame.addItem("Frame -2 (Reverse complement +1 nt)", -2)
        self.trn_combo_frame.addItem("Frame -3 (Reverse complement +2 nt)", -3)
        form.addRow("Reading Frame:", self.trn_combo_frame)

        self.trn_spin_codon_start = QSpinBox()
        self.trn_spin_codon_start.setRange(1, 3)
        self.trn_spin_codon_start.setValue(1)
        form.addRow("codon_start Qualifier:", self.trn_spin_codon_start)

        self.trn_combo_table = QComboBox()
        self.trn_combo_table.addItem("1: Standard (Nuclear Eukaryotic & Bacterial)", 1)
        self.trn_combo_table.addItem("2: Vertebrate Mitochondrial", 2)
        self.trn_combo_table.addItem("3: Yeast Mitochondrial", 3)
        self.trn_combo_table.addItem("4: Mold, Protozoan, Coelenterate Mitochondrial", 4)
        self.trn_combo_table.addItem("5: Invertebrate Mitochondrial", 5)
        self.trn_combo_table.addItem("6: Ciliate, Dasycladacean Nuclear", 6)
        self.trn_combo_table.addItem("9: Echinoderm & Flatworm Mitochondrial", 9)
        self.trn_combo_table.addItem("11: Bacterial, Archaeal & Plant Plastid", 11)
        form.addRow("Genetic Code:", self.trn_combo_table)

        self.chk_strip_stop = QCheckBox("Strip Trailing Stop (*)")
        self.chk_strip_stop.setChecked(True)
        form.addRow("", self.chk_strip_stop)

        self.chk_alt_start = QCheckBox("Translate Alternative Initiation Codons as Met (M)")
        self.chk_alt_start.setChecked(True)
        form.addRow("", self.chk_alt_start)
        left_layout.addLayout(form)

        btn_run_trn = icon_button("Translate to Protein", "play", role="on-dark")
        themed(btn_run_trn, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                border-radius: 6px;
                padding: 9px 16px;
                font-weight: {WEIGHT_STRONG};
                font-size: {TEXT_BASE};
                min-height: 34px;
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        btn_run_trn.clicked.connect(self._on_execute_translation)
        left_layout.addWidget(btn_run_trn)
        left_layout.addStretch()

        layout.addWidget(left_card, stretch=2)

        # Right: Translation Result Card
        right_card = QFrame()
        right_card.setObjectName("rightCard")
        themed(right_card, """
            QFrame#rightCard {{ background-color: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 12px; padding: {SPACE_4}; }}
        """)
        right_layout = QVBoxLayout(right_card)
        right_layout.setSpacing(10)

        lbl_res_title = QLabel("Translation Result")
        themed(lbl_res_title, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        right_layout.addWidget(lbl_res_title)

        # Result metrics
        self.lbl_prot_id = QLabel("Protein ID: -")
        self.lbl_prot_len = QLabel("Length: -")
        self.lbl_prot_mw = QLabel("Molecular Weight: -")
        self.lbl_prot_start = QLabel("Start Codon: -")
        self.lbl_prot_stop = QLabel("Stop Codon: -")
        self.lbl_prot_internal = QLabel("Internal Stops: None")
        for l in (self.lbl_prot_id, self.lbl_prot_len, self.lbl_prot_mw, self.lbl_prot_start, self.lbl_prot_stop, self.lbl_prot_internal):
            themed(l, "font-size: {TEXT_SM}; color: {TEXT_SECONDARY};")

        grid_prot = QGridLayout()
        grid_prot.addWidget(self.lbl_prot_id, 0, 0)
        grid_prot.addWidget(self.lbl_prot_len, 0, 1)
        grid_prot.addWidget(self.lbl_prot_mw, 1, 0)
        grid_prot.addWidget(self.lbl_prot_start, 1, 1)
        grid_prot.addWidget(self.lbl_prot_stop, 2, 0)
        grid_prot.addWidget(self.lbl_prot_internal, 2, 1)
        right_layout.addLayout(grid_prot)

        self.txt_trn_out = QPlainTextEdit()
        self.txt_trn_out.setReadOnly(True)
        themed(self.txt_trn_out, """
            background-color: {SURFACE_APP};
            border: 1px solid {BORDER_DEFAULT};
            border-radius: 6px;
            font-family: 'Cascadia Mono', 'Consolas', monospace;
            font-size: {TEXT_SM};
            padding: {SPACE_3};
            color: {TEXT_PRIMARY};
        """)
        right_layout.addWidget(self.txt_trn_out)

        btn_row_prot = QHBoxLayout()
        btn_copy_prot = icon_button("Copy Protein", "clipboard", role="on-dark")
        btn_copy_prot.setObjectName("secondaryBtn")
        btn_copy_prot.clicked.connect(lambda: self._copy_text(self.txt_trn_out.toPlainText()))
        btn_row_prot.addWidget(btn_copy_prot)

        btn_save_prot = icon_button("Add Protein to Local Library", "save", role="on-dark")
        themed(btn_save_prot, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_3};
                font-weight: {WEIGHT_STRONG};
                font-size: {TEXT_XS};
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        btn_save_prot.clicked.connect(self._on_save_prot_to_library)
        btn_row_prot.addWidget(btn_save_prot)

        btn_save_fasta = icon_button("Export FASTA...", "upload")
        btn_save_fasta.setObjectName("secondaryBtn")
        btn_save_fasta.clicked.connect(self._on_save_prot_fasta)
        btn_row_prot.addWidget(btn_save_fasta)
        btn_row_prot.addStretch()
        right_layout.addLayout(btn_row_prot)

        layout.addWidget(right_card, stretch=3)
        return widget

    # ========================================================================
    # TAB 3: SIX-FRAME ORF PREDICTION
    # ========================================================================

    def _create_orf_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(10, 14, 10, 10)
        layout.setSpacing(12)

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(10)

        ctrl_row.addWidget(QLabel("Sequence:"))
        self.orf_combo_rec = QComboBox()
        # Record names run to ~35 characters; a fixed 220px cut them off.
        self.orf_combo_rec.setMinimumWidth(300)
        self.orf_combo_rec.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        ctrl_row.addWidget(self.orf_combo_rec)

        ctrl_row.addWidget(QLabel("Min Length (nt):"))
        self.orf_spin_len = QSpinBox()
        self.orf_spin_len.setRange(15, 30000)
        self.orf_spin_len.setValue(90)
        ctrl_row.addWidget(self.orf_spin_len)

        ctrl_row.addWidget(QLabel("Starts:"))
        self.orf_combo_starts = QComboBox()
        self.orf_combo_starts.addItem("ATG only", ("ATG",))
        self.orf_combo_starts.addItem("ATG, CTG, TTG (Alternative)", ("ATG", "CTG", "TTG"))
        ctrl_row.addWidget(self.orf_combo_starts)

        self.orf_chk_longest = QCheckBox("Longest ORF per stop")
        self.orf_chk_longest.setChecked(True)
        ctrl_row.addWidget(self.orf_chk_longest)

        self.orf_chk_circular = QCheckBox("Circular origin")
        ctrl_row.addWidget(self.orf_chk_circular)

        btn_find_orf = icon_button("Predict ORFs (PREDICTED)", "play", role="on-dark")
        themed(btn_find_orf, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_4};
                font-weight: {WEIGHT_STRONG};
                min-height: 28px;
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        btn_find_orf.clicked.connect(self._on_execute_orf_search)
        ctrl_row.addWidget(btn_find_orf)
        ctrl_row.addStretch()
        layout.addLayout(ctrl_row)

        splitter = QSplitter(Qt.Orientation.Vertical)

        # ORF Table
        self.orf_table = QTableWidget()
        self.orf_table.setColumnCount(8)
        self.orf_table.setHorizontalHeaderLabels([
            "Status", "ORF ID", "Strand", "Frame", "Start", "End", "Length (nt)", "Length (aa)"
        ])
        self.orf_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.orf_table.verticalHeader().setDefaultSectionSize(28)
        self.orf_table.setAlternatingRowColors(True)
        self.orf_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.orf_table.itemSelectionChanged.connect(self._on_orf_selection_changed)
        splitter.addWidget(self.orf_table)

        # ORF Detail Card
        detail_card = QFrame()
        detail_card.setObjectName("detailCard")
        themed(detail_card, """
            QFrame#detailCard {{ background-color: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 8px; padding: {SPACE_3}; }}
        """)
        d_layout = QVBoxLayout(detail_card)
        d_layout.setSpacing(6)

        self.lbl_orf_info = QLabel("Select an ORF from the table to inspect predicted protein translation.")
        themed(self.lbl_orf_info, "font-size: {TEXT_SM}; font-weight: {WEIGHT_MEDIUM}; color: {TEXT_PRIMARY};")
        d_layout.addWidget(self.lbl_orf_info)

        self.txt_orf_prot = QPlainTextEdit()
        self.txt_orf_prot.setReadOnly(True)
        self.txt_orf_prot.setPlaceholderText("Predicted ORF protein translation will appear here...")
        themed(self.txt_orf_prot, """
            background-color: {SURFACE_APP};
            border: 1px solid {BORDER_DEFAULT};
            border-radius: 6px;
            font-family: 'Cascadia Mono', 'Consolas', monospace;
            font-size: {TEXT_XS};
            padding: {SPACE_2};
            color: {TEXT_PRIMARY};
            max-height: 100px;
        """)
        d_layout.addWidget(self.txt_orf_prot)

        orf_btn_bar = QHBoxLayout()
        btn_copy_orf = icon_button("Copy Selected ORF Protein", "clipboard", role="on-dark")
        btn_copy_orf.setObjectName("secondaryBtn")
        btn_copy_orf.clicked.connect(lambda: self._copy_text(self.txt_orf_prot.toPlainText()))
        orf_btn_bar.addWidget(btn_copy_orf)

        btn_save_orf = icon_button("Add Selected ORF to Local Library", "save", role="on-dark")
        themed(btn_save_orf, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                border-radius: 6px;
                padding: {SPACE_1} {SPACE_3};
                font-weight: {WEIGHT_STRONG};
                font-size: {TEXT_XS};
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        btn_save_orf.clicked.connect(self._on_save_selected_orf_to_library)
        orf_btn_bar.addWidget(btn_save_orf)

        btn_exp_orf = icon_button("Export Selected ORF FASTA...", "upload")
        btn_exp_orf.setObjectName("secondaryBtn")
        btn_exp_orf.clicked.connect(self._on_export_selected_orf_fasta)
        orf_btn_bar.addWidget(btn_exp_orf)

        btn_exp_all_orfs = icon_button("Export All ORFs (FASTA)...", "upload")
        btn_exp_all_orfs.setObjectName("secondaryBtn")
        btn_exp_all_orfs.clicked.connect(self._on_export_all_orfs_fasta)
        orf_btn_bar.addWidget(btn_exp_all_orfs)

        orf_btn_bar.addStretch()
        d_layout.addLayout(orf_btn_bar)

        splitter.addWidget(detail_card)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter)
        return widget

    # ========================================================================
    # TAB 4: GFF3 / GTF ANNOTATION MODE
    # ========================================================================

    def _create_gff_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(10, 14, 10, 10)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        top_row.setSpacing(10)

        top_row.addWidget(QLabel("Matching Genomic Record:"))
        self.gff_combo_rec = QComboBox()
        self.gff_combo_rec.setMinimumWidth(260)
        # Takes the row's spare width so the record name is not cut short.
        top_row.addWidget(self.gff_combo_rec, 1)

        btn_load_gff = QPushButton("Load GFF3/GTF File...")
        btn_load_gff.setObjectName("secondaryBtn")
        btn_load_gff.clicked.connect(self._on_load_gff_file)
        top_row.addWidget(btn_load_gff)

        btn_run_gff = icon_button("Parse && Validate Boundaries", "play", role="on-dark")
        themed(btn_run_gff, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_4};
                font-weight: {WEIGHT_STRONG};
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        btn_run_gff.clicked.connect(self._on_execute_gff_extract)
        top_row.addWidget(btn_run_gff)

        btn_send_to_ext = QPushButton("Load into Transcript Extractor →")
        btn_send_to_ext.setObjectName("secondaryBtn")
        btn_send_to_ext.clicked.connect(self._on_send_gff_to_extractor)
        top_row.addWidget(btn_send_to_ext)

        top_row.addStretch()
        layout.addLayout(top_row)

        splitter = QSplitter(Qt.Orientation.Vertical)
        gff_box = QGroupBox("GFF3 / GTF File Content")
        gb_layout = QVBoxLayout(gff_box)
        self.txt_gff = QPlainTextEdit()
        self.txt_gff.setPlaceholderText("Paste or load GFF3/GTF records here...")
        self.txt_gff.setStyleSheet(f"""
            font-family: 'Cascadia Mono', 'Consolas', monospace;
            font-size: 11px;
        """)
        gb_layout.addWidget(self.txt_gff)
        splitter.addWidget(gff_box)

        rep_box = QGroupBox("Coordinate Validation && Transcript Assembly Report")
        rb_layout = QVBoxLayout(rep_box)
        self.txt_gff_report = QPlainTextEdit()
        self.txt_gff_report.setReadOnly(True)
        self.txt_gff_report.setStyleSheet(f"""
            font-family: 'Cascadia Mono', 'Consolas', monospace;
            font-size: 11px;
        """)
        rb_layout.addWidget(self.txt_gff_report)
        splitter.addWidget(rep_box)
        layout.addWidget(splitter)
        return widget

    # ========================================================================
    # DATA LOADING & SELECTION LOGIC
    # ========================================================================

    def reload_sequences(self) -> None:
        records = self.project.db.list_records(limit=1000)
        for combo in (self.exon_combo_rec, self.trn_combo_rec, self.orf_combo_rec, self.gff_combo_rec):
            combo.blockSignals(True)
            combo.clear()
            for r in records:
                combo.addItem(f"{r.accession_version} - {r.organism} ({r.length:,} bp/aa)", r.id)
            combo.blockSignals(False)

        if records:
            self._on_exon_rec_changed()

    def _on_use_library(self) -> None:
        dlg = LibraryPickerDialog(self, title="Select Record from Local Library", multi_select=False)
        if dlg.exec():
            record_id = dlg.selected_record_id()
            if record_id:
                svc = LibraryService()
                rec = svc.get_record(record_id)
                if rec:
                    self.project.db.save_record(rec)
                self.reload_sequences()
                for combo in (self.exon_combo_rec, self.trn_combo_rec, self.orf_combo_rec, self.gff_combo_rec):
                    idx = combo.findData(record_id)
                    if idx >= 0:
                        combo.setCurrentIndex(idx)

    def _on_annotation_source_changed(self) -> None:
        src = self.exon_combo_source.currentData()
        if src == "gff":
            # Switch to GFF tab to load GFF
            self.tabs.setCurrentIndex(3)
        elif src == "ncbi":
            # Prompt for NCBI RefSeq transcript accession
            acc, ok = QInputDialog.getText(
                self,
                "Retrieve RefSeq Transcript from NCBI",
                "Enter RefSeq Transcript Accession (e.g. NM_000546.6) or Gene ID:",
                text="NM_000546.6"
            )
            if ok and acc.strip():
                self._fetch_ncbi_transcript(acc.strip())
        else:
            self._on_exon_rec_changed()

    def _fetch_ncbi_transcript(self, accession_or_gene: str) -> None:
        try:
            from genetool.providers.ncbi import NCBIProvider
            provider = NCBIProvider()
            res = provider.fetch(accession_or_gene)
            if res.success and res.record:
                LibraryService().add_record(res.record, res.raw_bytes)
                self.project.db.save_record(res.record)
                self.reload_sequences()
                idx = self.exon_combo_rec.findData(res.record.id)
                if idx >= 0:
                    self.exon_combo_rec.setCurrentIndex(idx)
                QMessageBox.information(
                    self,
                    "Transcript Retrieved",
                    f"Successfully retrieved {res.record.accession_version} from NCBI.\n"
                    f"Organism: {res.record.organism}\n"
                    f"Features: {len(res.record.features)}"
                )
            else:
                QMessageBox.warning(
                    self,
                    "Retrieval Failed",
                    f"Could not retrieve transcript '{accession_or_gene}' from NCBI:\n{res.error_details}"
                )
        except Exception as e:
            QMessageBox.critical(self, "Network Error", f"NCBI Retrieval Error: {e}")

    def _on_filter_genes_changed(self, text: str) -> None:
        """Filters isoform table rows in real-time by search query."""
        query = text.lower().strip()
        for row in range(self.list_genes.rowCount()):
            match = False
            if not query:
                match = True
            else:
                for col in range(self.list_genes.columnCount()):
                    item = self.list_genes.item(row, col)
                    if item and query in item.text().lower():
                        match = True
                        break
            self.list_genes.setRowHidden(row, not match)

    def _on_exon_rec_changed(self) -> None:
        rec_id = self.exon_combo_rec.currentData()
        if not rec_id:
            return
        rec = self.project.db.get_record(rec_id)
        if not rec:
            return

        self._current_record = rec
        feat_cnt = len(rec.features) if rec.features else 0
        self.lbl_rec_details.setText(f"Organism: {rec.organism}  |  Accession: {rec.accession_version}  |  Length: {rec.length:,} bp  |  Features: {feat_cnt}")

        self._transcripts = SplicingEngine.extract_transcripts_from_record(rec)

        self.list_genes.setRowCount(len(self._transcripts))
        for row, tf in enumerate(self._transcripts):
            # Col 0: Type badge (mRNA)
            badge = make_type_badge("mRNA")
            self.list_genes.setCellWidget(row, 0, badge)
            fit_cell_widget(self.list_genes, 0, badge)
            item_t = QTableWidgetItem("mRNA")
            item_t.setData(Qt.ItemDataRole.UserRole, tf.transcript_id)
            self.list_genes.setItem(row, 0, item_t)

            # Col 1: Feature ID (Transcript ID)
            self.list_genes.setItem(row, 1, QTableWidgetItem(tf.transcript_id))

            # Col 2: Gene Name
            self.list_genes.setItem(row, 2, QTableWidgetItem(tf.gene_name or "-"))

            # Col 3: Span / Exons
            span_text = f"{tf.exon_count} exons ({tf.total_exon_length:,} bp)"
            self.list_genes.setItem(row, 3, QTableWidgetItem(span_text))

        if self._transcripts:
            self.list_genes.selectRow(0)
            self._on_gene_selected()

    def _on_gene_selected(self) -> None:
        rows = self.list_genes.selectionModel().selectedRows()
        if not rows:
            return
        idx = rows[0].row()
        if idx >= len(self._transcripts):
            return

        tf = self._transcripts[idx]
        if tf is not self._selected_transcript:
            # Results belong to the transcript they were extracted from. Keeping
            # them made Auto-Translate CDS translate the previous transcript.
            self._current_mrna = ""
            self._current_cds = ""
            self._current_protein = ""
        self._selected_transcript = tf
        rec = self._current_record
        org = rec.organism if rec else "Homo sapiens"

        # Update metadata pills in Mature mRNA subtab
        self.pill_mrna_tx_id.v_lbl.setText(tf.transcript_id)
        self.pill_mrna_gene.v_lbl.setText(tf.gene_name or "-")
        self.pill_mrna_org.v_lbl.setText(org)
        self.pill_mrna_len.v_lbl.setText(f"{tf.total_exon_length:,} bp")
        self.pill_mrna_exons.v_lbl.setText(str(tf.exon_count))
        self.pill_mrna_strand.v_lbl.setText("+" if tf.strand == 1 else "-")

        # Update metadata pills in CDS subtab
        self.pill_cds_id.v_lbl.setText(f"{tf.transcript_id}_cds")
        self.pill_cds_gene.v_lbl.setText(tf.gene_name or "-")
        self.pill_cds_prot.v_lbl.setText(tf.protein_id or "Unassigned")
        self.pill_cds_len.v_lbl.setText(f"{tf.total_cds_length:,} bp")
        codons = tf.total_cds_length // 3 if tf.total_cds_length else 0
        self.pill_cds_codons.v_lbl.setText(f"{codons:,}")
        self.pill_cds_complete.v_lbl.setText("Divisible by 3" if tf.total_cds_length % 3 == 0 else "Incomplete")

        # Update Selected Summary Box
        gene_desc = f" ({tf.gene_name})" if tf.gene_name else ""
        self.lbl_summary_title.setText(f"Selected: {tf.transcript_id}{gene_desc}")
        cds_len = tf.total_cds_length
        aa_len = cds_len // 3 if cds_len else 0
        self.lbl_summary_sub.setText(f"{tf.exon_count} exons • {tf.total_exon_length:,} bp mature mRNA • CDS: {cds_len:,} bp ({aa_len:,} aa)")

        # Exon diagram boxes
        if tf.exons:
            exons_coords = [(span.start, span.end) for span in tf.exons]
            self.exon_diagram.set_exons(exons_coords)
        else:
            self.exon_diagram.set_exons([(1, 100)])

        # Populate Exon Coordinates table
        if hasattr(self, "table_mrna_exons"):
            self.table_mrna_exons.setRowCount(len(tf.exons))
            for e_idx, span in enumerate(tf.exons):
                self.table_mrna_exons.setItem(e_idx, 0, QTableWidgetItem(f"Exon {e_idx + 1}"))
                self.table_mrna_exons.setItem(e_idx, 1, QTableWidgetItem(f"{span.start:,}"))
                self.table_mrna_exons.setItem(e_idx, 2, QTableWidgetItem(f"{span.end:,}"))
                self.table_mrna_exons.setItem(e_idx, 3, QTableWidgetItem(f"{span.length:,} bp"))

        # Backward compatibility labels
        self.lbl_tx_id.setText(f"Transcript ID: {tf.transcript_id}")
        self.lbl_tx_gene.setText(f"Gene: {tf.gene_name}")
        self.lbl_tx_org.setText(f"Organism: {org}")
        self.lbl_tx_len.setText(f"Exons: {tf.exon_count} | Total mRNA: {tf.total_exon_length:,} bp | Strand: {'+' if tf.strand == 1 else '-'}")
        self.lbl_cds_id.setText(f"CDS ID: {tf.transcript_id}_cds")
        self.lbl_cds_prot.setText(f"Protein ID: {tf.protein_id or 'Unassigned'}")
        self.lbl_cds_len.setText(f"CDS Length: {tf.total_cds_length:,} bp (Table {tf.transl_table})")

    def _on_extract_spliced(self) -> None:
        if not self._current_record or not self._selected_transcript:
            QMessageBox.information(self, "No Transcript", "Please select a sequence and transcript isoform.")
            return

        rec = self._current_record
        tf = self._selected_transcript

        # 1. Extract Mature mRNA
        mrna, mrna_warn = SplicingEngine.extract_mature_mrna(rec, tf)
        self._current_mrna = mrna
        formatted_mrna = format_sequence_with_line_numbers(mrna)
        self.txt_mature_mrna.setPlainText(formatted_mrna)

        # 2. Extract CDS
        cds, cds_warn = SplicingEngine.extract_cds(rec, tf)
        self._current_cds = cds
        formatted_cds = format_sequence_with_line_numbers(cds)
        self.txt_cds_seq.setPlainText(formatted_cds)

        # Update stats footers
        gc_mrna = gc_content(mrna)
        a_m = mrna.upper().count("A")
        c_m = mrna.upper().count("C")
        g_m = mrna.upper().count("G")
        t_m = mrna.upper().count("T") + mrna.upper().count("U")
        tot_m = max(1, len(mrna))
        self.lbl_mrna_stats_footer.setText(
            f"GC Content: {gc_mrna:.1f}%  |  "
            f"A: {a_m:,} ({a_m/tot_m*100:.1f}%)  |  "
            f"C: {c_m:,} ({c_m/tot_m*100:.1f}%)  |  "
            f"G: {g_m:,} ({g_m/tot_m*100:.1f}%)  |  "
            f"T/U: {t_m:,} ({t_m/tot_m*100:.1f}%)  |  "
            f"Length: {len(mrna):,} bp"
        )

        gc_cds = gc_content(cds)
        a_c = cds.upper().count("A")
        c_c = cds.upper().count("C")
        g_c = cds.upper().count("G")
        t_c = cds.upper().count("T")
        tot_c = max(1, len(cds))
        self.lbl_cds_stats_footer.setText(
            f"GC Content: {gc_cds:.1f}%  |  "
            f"A: {a_c:,} ({a_c/tot_c*100:.1f}%)  |  "
            f"C: {c_c:,} ({c_c/tot_c*100:.1f}%)  |  "
            f"G: {g_c:,} ({g_c/tot_c*100:.1f}%)  |  "
            f"T: {t_c:,} ({t_c/tot_c*100:.1f}%)  |  "
            f"Length: {len(cds):,} bp"
        )

        # Update CDS & Translation properties
        comp_parts = []
        if len(cds) % 3 == 0:
            comp_parts.append("Divisible by 3 (✓)")
        else:
            comp_parts.append(f"Incomplete ({len(cds) % 3} nt rem)")
        has_start = len(cds) >= 3 and cds[:3].upper() in ("ATG", "GTG", "TTG", "CTG")
        has_stop = len(cds) >= 3 and cds[-3:].upper() in ("TAA", "TAG", "TGA")
        if has_start:
            comp_parts.append("Start Codon (✓)")
        if has_stop:
            comp_parts.append("Stop Codon (✓)")
        self.lbl_cds_status.setText(f"Status: {', '.join(comp_parts)}")
        self.pill_cds_complete.v_lbl.setText("Complete" if (has_start and has_stop and len(cds) % 3 == 0) else "Partial")

        aa_cnt = len(cds) // 3
        mw = aa_cnt * 0.11
        self.lbl_mrna_cds_props.setText(
            f"• Reading Frame: +1 (Codon start: {tf.codon_start})\n"
            f"• Start Codon: {cds[:3].upper() if len(cds) >= 3 else 'N/A'} at 1 bp\n"
            f"• Stop Codon: {cds[-3:].upper() if len(cds) >= 3 else 'N/A'} at {len(cds)} bp\n"
            f"• Translated Peptide: {aa_cnt:,} aa (~{mw:.1f} kDa)\n"
            f"• Genetic Code: Table {tf.transl_table} (Standard Nuclear)"
        )
        self.lbl_cds_frame_props.setText(f"Reading Frame: Frame +1 | Table {tf.transl_table} | Start: {cds[:3].upper() if len(cds) >= 3 else 'N/A'}")
        self.lbl_cds_pep_props.setText(f"Peptide: {aa_cnt:,} aa | Molecular Weight: ~{mw:.1f} kDa")

        # 3. Validate Splice Boundaries
        report = SplicingEngine.validate_splice_sites(rec, tf)
        self._current_splice_report = report
        self._display_splice_report(report)

        # Feedback
        msg = f"Extracted:\n• Mature mRNA: {len(mrna):,} bp across {tf.exon_count} exons\n• Coding Sequence (CDS): {len(cds):,} bp"
        if mrna_warn or cds_warn:
            all_w = mrna_warn + cds_warn
            msg += f"\n\nValidation notes:\n• " + "\n• ".join(all_w[:4])
        QMessageBox.information(self, "Extraction Complete", msg)

    def _on_auto_translate_cds(self) -> None:
        if not self._current_cds:
            # Extract first
            self._on_extract_spliced()

        if not self._current_cds:
            QMessageBox.warning(self, "No CDS", "No valid coding sequence (CDS) available to translate.")
            return

        tf = self._selected_transcript
        table_id = tf.transl_table if tf else 1
        codon_start = tf.codon_start if tf else 1

        trn_res = GeneticTranslator.translate_cds(
            nucleotide_seq=self._current_cds,
            table_id=table_id,
            codon_start=codon_start,
            frame=1,
            strip_trailing_stop=True,
            alternative_start_to_met=True
        )

        prot_seq = trn_res.protein_sequence
        self._current_protein = prot_seq

        # Update Translation Tab controls and fields
        self.lbl_prot_id.setText(f"Protein ID: {tf.protein_id or (tf.transcript_id + '_prot')}")
        self.lbl_prot_len.setText(f"Length: {len(prot_seq):,} aa")
        mw = len(prot_seq) * 0.11
        self.lbl_prot_mw.setText(f"Molecular Weight: {mw:.1f} kDa")
        self.lbl_prot_start.setText(f"Start Codon: {self._current_cds[:3].upper() if len(self._current_cds) >= 3 else 'N/A'}")
        self.lbl_prot_stop.setText(f"Stop Codon: {self._current_cds[-3:].upper() if len(self._current_cds) >= 3 else 'N/A'}")
        internal_stops = prot_seq.count("*")
        self.lbl_prot_internal.setText(f"Internal Stops: {'None' if internal_stops == 0 else f'{internal_stops} STOPS'}")

        # Format with line numbers (Mockup 6 style)
        lines = []
        chunk_size = 60
        for i in range(0, len(prot_seq), chunk_size):
            chunk = prot_seq[i : i + chunk_size]
            spaced = " ".join([chunk[j : j + 10] for j in range(0, len(chunk), 10)])
            line_num = str(i + 1).rjust(5, " ")
            lines.append(f"{line_num}  {spaced}")
        self.txt_trn_out.setPlainText("\n".join(lines))

        # Switch to Translation Tab
        self.tabs.setCurrentIndex(1)

    def _on_validate_splice_sites(self) -> None:
        if not self._current_record or not self._selected_transcript:
            QMessageBox.information(self, "No Transcript", "Please select a sequence and transcript isoform.")
            return
        report = SplicingEngine.validate_splice_sites(self._current_record, self._selected_transcript)
        self._current_splice_report = report
        self._display_splice_report(report)
        self.extract_subtabs.setCurrentIndex(2)

    def _display_splice_report(self, report: SpliceValidationReport) -> None:
        self.lbl_splice_banner.setText(f"{report.summary_text}")
        if report.overall_status == "VALIDATED_CANONICAL":
            themed(self.lbl_splice_banner, "background-color: {SELECTION_BG}; color: {BRAND_TEAL}; border: 1px solid {MINT_BG}; border-radius: 8px; padding: {SPACE_2} {SPACE_3}; font-weight: {WEIGHT_STRONG};")
        elif report.overall_status == "VALIDATED_NON_CANONICAL":
            themed(self.lbl_splice_banner, "background-color: {WARN_BG_SOFT}; color: {STATUS_WARNING}; border: 1px solid {WARN_BORDER}; border-radius: 8px; padding: {SPACE_2} {SPACE_3}; font-weight: {WEIGHT_STRONG};")
        else:
            themed(self.lbl_splice_banner, "background-color: {SURFACE_SAGE}; color: {TEXT_BRAND}; border: 1px solid {BORDER_DEFAULT}; border-radius: 8px; padding: {SPACE_2} {SPACE_3}; font-weight: {WEIGHT_MEDIUM};")

        self.table_junctions.setRowCount(len(report.junctions))
        for row, j in enumerate(report.junctions):
            self.table_junctions.setItem(row, 0, QTableWidgetItem(f"Junction {j.junction_index}"))
            self.table_junctions.setItem(row, 1, QTableWidgetItem(f"Exon {j.exon_upstream}"))
            self.table_junctions.setItem(row, 2, QTableWidgetItem(f"Exon {j.exon_downstream}"))
            self.table_junctions.setItem(row, 3, QTableWidgetItem(f"[{j.intron_start:,}..{j.intron_end:,}]"))
            self.table_junctions.setItem(row, 4, QTableWidgetItem(f"{j.intron_length:,} bp"))
            self.table_junctions.setItem(row, 5, QTableWidgetItem(j.donor_seq))
            self.table_junctions.setItem(row, 6, QTableWidgetItem(j.acceptor_seq))
            status_item = QTableWidgetItem(j.motif)
            if j.is_canonical:
                status_item.setForeground(QColor(active_tokens()['SUCCESS_TEXT_DEEP']))
            else:
                status_item.setForeground(QColor(active_tokens()['WARN_TEXT_DEEP']))
            self.table_junctions.setItem(row, 7, status_item)

        report_lines = [
            f"Splice Boundary Validation for Transcript: {report.transcript_id} ({report.gene_name})",
            f"Strand: {'+' if report.strand == 1 else '-'} | Exons: {report.total_exons} | Junctions Analyzed: {len(report.junctions)}",
            f"Canonical GT-AG Junctions: {report.canonical_count} | Non-canonical: {report.non_canonical_count}",
            "--------------------------------------------------"
        ]
        if report.warnings:
            report_lines.append("Warnings / Findings:")
            for w in report.warnings:
                report_lines.append(f"• {w}")
        else:
            report_lines.append("No boundary, ordering, or motif anomalies detected.")
        self.txt_splice_report.setPlainText("\n".join(report_lines))

    # ========================================================================
    # LOCAL LIBRARY COMMITS (WITH DUPLICATE DETECTION & PROVENANCE)
    # ========================================================================

    def _check_and_prompt_duplicate(self, accession_version: str) -> bool:
        """Returns True if safe to save, False if cancelled by user."""
        svc = LibraryService()
        try:
            recs = svc.search_records(query=accession_version, limit=5)
            for r in recs:
                if r.accession_version == accession_version:
                    btn = QMessageBox.question(
                        self,
                        "Record Already Exists",
                        f"A record with accession '{accession_version}' already exists in your Local Library (Length: {r.length:,} bp/aa).\n\n"
                        "Do you want to overwrite it with this newly extracted sequence?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.Yes
                    )
                    return (btn == QMessageBox.StandardButton.Yes)
        except Exception as e:
            # Non-fatal duplicate check; allow save if library index check fails
            logging.getLogger(__name__).warning("Duplicate accession check failed for %s: %s", accession_version, e)
        return True

    def _on_save_mrna_to_library(self) -> None:
        if not self._current_mrna or not self._selected_transcript:
            QMessageBox.information(self, "No Sequence", "Please extract mature mRNA first.")
            return

        tf = self._selected_transcript
        acc_ver = f"{tf.transcript_id}.mrna"
        if not self._check_and_prompt_duplicate(acc_ver):
            return

        rec = SequenceRecord(
            id=str(uuid.uuid4())[:12],
            accession=tf.transcript_id,
            version="1",
            accession_version=acc_ver,
            sequence=self._current_mrna,
            length=len(self._current_mrna),
            molecule_type=MoleculeType.RNA,
            organism=self._current_record.organism if self._current_record else "Homo sapiens",
            description=f"Spliced mature mRNA for {tf.gene_name} ({tf.transcript_id})",
            features=[],
            source_database="local",
            metadata={
                "parent_record": self._current_record.accession_version if self._current_record else "",
                "derivation_type": "mature_mrna",
                "exon_count": str(tf.exon_count),
                "gene": tf.gene_name
            }
        )
        LibraryService().add_record(rec)
        self.project.db.save_record(rec)
        if self._current_record:
            self.project.db.add_link(self._current_record.id, rec.id, "derived_mrna")
        QMessageBox.information(self, "Saved to Library", f"Mature mRNA successfully saved to Local Library:\nAccession: {rec.accession_version}")

    def _on_save_cds_to_library(self) -> None:
        if not self._current_cds or not self._selected_transcript:
            QMessageBox.information(self, "No Sequence", "Please extract CDS first.")
            return

        tf = self._selected_transcript
        acc_ver = f"{tf.transcript_id}.cds"
        if not self._check_and_prompt_duplicate(acc_ver):
            return

        rec = SequenceRecord(
            id=str(uuid.uuid4())[:12],
            accession=tf.transcript_id,
            version="1",
            accession_version=acc_ver,
            sequence=self._current_cds,
            length=len(self._current_cds),
            molecule_type=MoleculeType.DNA,
            organism=self._current_record.organism if self._current_record else "Homo sapiens",
            description=f"Coding sequence (CDS) for {tf.gene_name} ({tf.transcript_id})",
            features=[],
            source_database="local",
            metadata={
                "parent_record": self._current_record.accession_version if self._current_record else "",
                "derivation_type": "coding_sequence",
                "codon_start": str(tf.codon_start),
                "transl_table": str(tf.transl_table),
                "gene": tf.gene_name
            }
        )
        LibraryService().add_record(rec)
        self.project.db.save_record(rec)
        if self._current_record:
            self.project.db.add_link(self._current_record.id, rec.id, "derived_cds")
        QMessageBox.information(self, "Saved to Library", f"CDS successfully saved to Local Library:\nAccession: {rec.accession_version}")

    def _on_save_prot_to_library(self) -> None:
        if not self._current_protein:
            QMessageBox.information(self, "No Sequence", "Please translate a sequence to protein first.")
            return

        tf = self._selected_transcript
        tx_id = tf.transcript_id if tf else "prot"
        acc_ver = f"{tx_id}.protein"
        if not self._check_and_prompt_duplicate(acc_ver):
            return

        rec = SequenceRecord(
            id=str(uuid.uuid4())[:12],
            accession=tx_id,
            version="1",
            accession_version=acc_ver,
            sequence=self._current_protein,
            length=len(self._current_protein),
            molecule_type=MoleculeType.PROTEIN,
            organism=self._current_record.organism if self._current_record else "Homo sapiens",
            description=f"Translated protein for {tf.gene_name if tf else 'Sequence'} ({tx_id})",
            features=[],
            source_database="local",
            metadata={
                "parent_record": self._current_record.accession_version if self._current_record else "",
                "derivation_type": "translated_protein",
                "protein_id": tf.protein_id if tf else ""
            }
        )
        LibraryService().add_record(rec)
        self.project.db.save_record(rec)
        if self._current_record:
            self.project.db.add_link(self._current_record.id, rec.id, "derived_protein")
        QMessageBox.information(self, "Saved to Library", f"Protein sequence saved to Local Library:\nAccession: {rec.accession_version}")

    def _on_save_selected_orf_to_library(self) -> None:
        rows = self.orf_table.selectionModel().selectedRows()
        if not rows or not self._current_orfs:
            QMessageBox.information(self, "No Selection", "Please select a predicted ORF row from the table.")
            return
        idx = rows[0].row()
        orf = self._current_orfs[idx]

        acc_ver = f"{orf.orf_id}.pred"
        if not self._check_and_prompt_duplicate(acc_ver):
            return

        rec_source = self.project.db.get_record(self.orf_combo_rec.currentData())
        rec = SequenceRecord(
            id=str(uuid.uuid4())[:12],
            accession=orf.orf_id,
            version="1",
            accession_version=acc_ver,
            sequence=orf.protein_sequence,
            length=orf.length_aa,
            molecule_type=MoleculeType.PROTEIN,
            organism=rec_source.organism if rec_source else "Unknown",
            description=f"[PREDICTED] Open Reading Frame {orf.orf_id} ({orf.length_aa} aa, Frame {orf.frame})",
            features=[],
            source_database="local",
            is_predicted=True,
            metadata={
                "is_predicted": "true",
                "parent_record": rec_source.accession_version if rec_source else "",
                "orf_frame": str(orf.frame),
                "orf_start": str(orf.start),
                "orf_end": str(orf.end),
                "nucleotide_length": str(orf.length_nt)
            }
        )
        LibraryService().add_record(rec)
        self.project.db.save_record(rec)
        if rec_source:
            self.project.db.add_link(rec_source.id, rec.id, "predicted_orf")
        QMessageBox.information(self, "Saved to Library", f"Predicted ORF saved to Local Library with [PREDICTED] tag:\nAccession: {rec.accession_version}")

    # ========================================================================
    # EXPORT METHODS (FASTA / GENBANK / TEXT)
    # ========================================================================

    def _on_export_mrna_fasta(self) -> None:
        if not self._current_mrna:
            return
        tf = self._selected_transcript
        name = f"{tf.transcript_id}_mrna.fasta" if tf else "mature_mrna.fasta"
        file_path, _ = QFileDialog.getSaveFileName(self, "Export Mature mRNA FASTA", name, "FASTA (*.fasta)")
        if file_path:
            p = Path(file_path)
            lines = [f">{tf.transcript_id if tf else 'mRNA'} Spliced mature mRNA ({len(self._current_mrna)} bp)"]
            for i in range(0, len(self._current_mrna), 70):
                lines.append(self._current_mrna[i:i+70])
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            QMessageBox.information(self, "Exported", f"Mature mRNA exported to {p.name}")

    def _on_export_cds_fasta(self) -> None:
        if not self._current_cds:
            return
        tf = self._selected_transcript
        name = f"{tf.transcript_id}_cds.fasta" if tf else "coding_sequence.fasta"
        file_path, _ = QFileDialog.getSaveFileName(self, "Export CDS FASTA", name, "FASTA (*.fasta)")
        if file_path:
            p = Path(file_path)
            lines = [f">{tf.transcript_id if tf else 'CDS'}_cds Coding sequence ({len(self._current_cds)} bp)"]
            for i in range(0, len(self._current_cds), 70):
                lines.append(self._current_cds[i:i+70])
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            QMessageBox.information(self, "Exported", f"CDS exported to {p.name}")

    def _on_export_mrna_raw(self) -> None:
        if not self._current_mrna:
            QMessageBox.information(self, "No Sequence", "Extract mature mRNA before exporting.")
            return
        tf = self._selected_transcript
        name = f"{tf.transcript_id}_mrna.txt" if tf else "mature_mrna.txt"
        file_path, _ = QFileDialog.getSaveFileName(self, "Export Mature mRNA Plain Text", name, "Text Files (*.txt);;All Files (*)")
        if file_path:
            Path(file_path).write_text(self._current_mrna, encoding="utf-8")
            QMessageBox.information(self, "Exported", f"Mature mRNA exported to {Path(file_path).name}")

    def _on_export_cds_raw(self) -> None:
        if not self._current_cds:
            QMessageBox.information(self, "No Sequence", "Extract CDS before exporting.")
            return
        tf = self._selected_transcript
        name = f"{tf.transcript_id}_cds.txt" if tf else "coding_sequence.txt"
        file_path, _ = QFileDialog.getSaveFileName(self, "Export CDS Plain Text", name, "Text Files (*.txt);;All Files (*)")
        if file_path:
            Path(file_path).write_text(self._current_cds, encoding="utf-8")
            QMessageBox.information(self, "Exported", f"CDS exported to {Path(file_path).name}")

    def _on_export_splice_report(self) -> None:
        content = self.txt_splice_report.toPlainText()
        if not content:
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "Export Splice Validation Report", "splice_report.txt", "Text Files (*.txt)")
        if file_path:
            p = Path(file_path)
            p.write_text(content, encoding="utf-8")
            QMessageBox.information(self, "Exported", f"Splice validation report exported to {p.name}")

    def _on_save_prot_fasta(self) -> None:
        content = self._current_protein
        if not content:
            return
        tf = self._selected_transcript
        name = f"{tf.transcript_id if tf else 'protein'}.fasta"
        file_path, _ = QFileDialog.getSaveFileName(self, "Save Protein FASTA", name, "FASTA (*.fasta)")
        if file_path:
            p = Path(file_path)
            lines = [f">{tf.transcript_id if tf else 'protein'}_protein Translated protein ({len(content)} aa)"]
            for i in range(0, len(content), 70):
                lines.append(content[i:i+70])
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            QMessageBox.information(self, "Saved", f"Protein FASTA saved to {p.name}")

    def _on_export_selected_orf_fasta(self) -> None:
        rows = self.orf_table.selectionModel().selectedRows()
        if not rows or not self._current_orfs:
            return
        orf = self._current_orfs[rows[0].row()]
        file_path, _ = QFileDialog.getSaveFileName(self, "Export Selected ORF", f"{orf.orf_id}.fasta", "FASTA (*.fasta)")
        if file_path:
            p = Path(file_path)
            lines = [f">{orf.orf_id} [PREDICTED] ORF frame={orf.frame} span={orf.start}..{orf.end} ({orf.length_aa} aa)"]
            for i in range(0, len(orf.protein_sequence), 70):
                lines.append(orf.protein_sequence[i:i+70])
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            QMessageBox.information(self, "Saved", f"Exported ORF to {p.name}")

    def _on_export_all_orfs_fasta(self) -> None:
        if not self._current_orfs:
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "Export All Predicted ORFs", "all_predicted_orfs.fasta", "FASTA (*.fasta)")
        if file_path:
            p = Path(file_path)
            lines = []
            for orf in self._current_orfs:
                lines.append(f">{orf.orf_id} [PREDICTED] frame={orf.frame} span={orf.start}..{orf.end} ({orf.length_aa} aa)")
                for i in range(0, len(orf.protein_sequence), 70):
                    lines.append(orf.protein_sequence[i:i+70])
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            QMessageBox.information(self, "Saved", f"Exported {len(self._current_orfs)} predicted ORFs to {p.name}")

    def _copy_text(self, text: str) -> None:
        if not text:
            return
        QApplication.clipboard().setText(text)
        QMessageBox.information(self, "Copied", "Sequence copied to clipboard.")

    # ========================================================================
    # TRANSLATION ENGINE EXECUTION
    # ========================================================================

    def _on_execute_translation(self) -> None:
        rec_id = self.trn_combo_rec.currentData()
        if not rec_id:
            QMessageBox.information(self, "No Sequence", "Please select a sequence.")
            return

        rec = self.project.db.get_record(rec_id)
        if not rec:
            return

        frame = self.trn_combo_frame.currentData()
        table_id = self.trn_combo_table.currentData()
        codon_start = self.trn_spin_codon_start.value()
        strip_stop = self.chk_strip_stop.isChecked()
        alt_start = self.chk_alt_start.isChecked()

        deriv = self.deriv_pipe.translate_custom(
            record=rec,
            frame=frame,
            table_id=table_id,
            codon_start=codon_start,
            strip_trailing_stop=strip_stop,
            alternative_start_to_met=alt_start
        )

        prot_seq = deriv.output_sequence or ""
        self._current_protein = prot_seq

        self.lbl_prot_id.setText(f"Protein ID: {rec.accession_version}_prot")
        self.lbl_prot_len.setText(f"Length: {len(prot_seq):,} aa")
        mw = len(prot_seq) * 0.11
        self.lbl_prot_mw.setText(f"Molecular Weight: {mw:.1f} kDa")
        self.lbl_prot_start.setText(f"Reading Frame: {'+' if frame > 0 else ''}{frame}")
        self.lbl_prot_stop.setText(f"Codon Start: {codon_start}")
        internal_stops = prot_seq.count("*")
        self.lbl_prot_internal.setText(f"Internal Stops: {'None' if internal_stops == 0 else f'{internal_stops} STOPS'}")

        lines = []
        chunk_size = 60
        for i in range(0, len(prot_seq), chunk_size):
            chunk = prot_seq[i : i + chunk_size]
            spaced = " ".join([chunk[j : j + 10] for j in range(0, len(chunk), 10)])
            line_num = str(i + 1).rjust(5, " ")
            lines.append(f"{line_num}  {spaced}")
        self.txt_trn_out.setPlainText("\n".join(lines))

    # ========================================================================
    # ORF PREDICTION EXECUTION
    # ========================================================================

    def _on_execute_orf_search(self) -> None:
        rec_id = self.orf_combo_rec.currentData()
        if not rec_id:
            return
        rec = self.project.db.get_record(rec_id)
        if not rec:
            return

        min_len = self.orf_spin_len.value()
        starts = self.orf_combo_starts.currentData()
        longest = self.orf_chk_longest.isChecked()
        is_circ = self.orf_chk_circular.isChecked() or (rec.topology.lower() == "circular")

        orfs = OrfFinder.find_orfs(
            sequence=rec.sequence,
            min_length_nt=min_len,
            table_id=1,
            start_codons=starts,
            longest_only=longest,
            is_circular=is_circ
        )
        self._current_orfs = orfs

        self.orf_table.setRowCount(len(orfs))
        for row, o in enumerate(orfs):
            item_tag = QTableWidgetItem("PREDICTED")
            item_tag.setForeground(QColor(active_tokens()['SUCCESS_TEXT_DEEP']))
            self.orf_table.setItem(row, 0, item_tag)
            self.orf_table.setItem(row, 1, QTableWidgetItem(o.orf_id))
            self.orf_table.setItem(row, 2, QTableWidgetItem("+" if o.strand == 1 else "-"))
            self.orf_table.setItem(row, 3, QTableWidgetItem(f"{'+' if o.strand == 1 else '-'}{abs(o.frame)}"))
            self.orf_table.setItem(row, 4, QTableWidgetItem(f"{o.start:,}"))
            self.orf_table.setItem(row, 5, QTableWidgetItem(f"{o.end:,}"))
            self.orf_table.setItem(row, 6, QTableWidgetItem(f"{o.length_nt:,}"))
            self.orf_table.setItem(row, 7, QTableWidgetItem(f"{o.length_aa:,}"))

        if orfs:
            self.orf_table.selectRow(0)
            self._on_orf_selection_changed()

    def _on_orf_selection_changed(self) -> None:
        rows = self.orf_table.selectionModel().selectedRows()
        if not rows or not self._current_orfs:
            return
        idx = rows[0].row()
        if idx >= len(self._current_orfs):
            return
        orf = self._current_orfs[idx]

        self.lbl_orf_info.setText(
            f"Selected ORF: {orf.orf_id} | Strand: {'+' if orf.strand == 1 else '-'} | "
            f"Frame: {orf.frame} | Coordinates: [{orf.start:,}..{orf.end:,}] | "
            f"Length: {orf.length_nt:,} nt ({orf.length_aa:,} aa) [PREDICTED]"
        )
        self.txt_orf_prot.setPlainText(orf.protein_sequence)

    # ========================================================================
    # GFF3 / GTF ANNOTATION MODE
    # ========================================================================

    def _on_load_gff_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "Load GFF3/GTF File", "", "GFF3/GTF Files (*.gff *.gff3 *.gtf);;All Files (*)")
        if file_path:
            content = Path(file_path).read_text(encoding="utf-8", errors="replace")
            self.txt_gff.setPlainText(content)

    def _on_execute_gff_extract(self) -> None:
        rec_id = self.gff_combo_rec.currentData()
        content = self.txt_gff.toPlainText()
        if not rec_id or not content.strip():
            QMessageBox.information(self, "Missing Input", "Please select a genomic record and provide GFF3/GTF content.")
            return

        rec = self.project.db.get_record(rec_id)
        seq_len_map = {rec.accession_version: rec.length, rec.id: rec.length, rec.accession: rec.length} if rec else None
        features, errors = GffParser.parse_gff(content, genome_length_by_id=seq_len_map)
        transcripts, warnings = SplicingEngine.parse_gff3_transcripts(content, matching_record=rec)
        self._parsed_gff_transcripts = transcripts

        report = [
            f"GFF3 Parsing & Validation Report for {rec.accession_version if rec else 'Genomic Record'} (Length: {rec.length:,} bp)",
            f"Total Features Parsed: {len(features)}",
            f"Total Transcript Isoforms Discovered: {len(transcripts)}",
            f"Total Boundary / Validation Warnings: {len(errors) + len(warnings)}",
            "--------------------------------------------------"
        ]
        for tf in transcripts:
            report.append(f"• {tf.transcript_id} (Gene: {tf.gene_name}) | Exons: {tf.exon_count} ({tf.total_exon_length:,} bp) | Strand: {'+' if tf.strand == 1 else '-'}")

        if warnings:
            report.append("\nWarnings:")
            for w in warnings:
                report.append(f"  ⚠ {w}")

        self.txt_gff_report.setPlainText("\n".join(report))
        QMessageBox.information(self, "GFF Parsed", f"Parsed {len(transcripts)} transcript isoforms from GFF3 content.")

    def _on_send_gff_to_extractor(self) -> None:
        if not hasattr(self, "_parsed_gff_transcripts") or not self._parsed_gff_transcripts:
            self._on_execute_gff_extract()

        if hasattr(self, "_parsed_gff_transcripts") and self._parsed_gff_transcripts:
            self._transcripts = self._parsed_gff_transcripts
            self.list_genes.setRowCount(len(self._transcripts))
            for row, tf in enumerate(self._transcripts):
                self.list_genes.setItem(row, 0, QTableWidgetItem(tf.gene_name))
                self.list_genes.setItem(row, 1, QTableWidgetItem(tf.transcript_id))
                self.list_genes.setItem(row, 2, QTableWidgetItem("+" if tf.strand == 1 else "-"))
                self.list_genes.setItem(row, 3, QTableWidgetItem(f"{tf.exon_count} ({tf.total_exon_length:,} bp)"))
                cds_span_text = f"{tf.total_cds_length:,} bp" if tf.cds_spans else "None"
                self.list_genes.setItem(row, 4, QTableWidgetItem(cds_span_text))

            self.tabs.setCurrentIndex(0)
            if self._transcripts:
                self.list_genes.selectRow(0)
                self._on_gene_selected()
            QMessageBox.information(self, "Transcripts Loaded", "Loaded parsed GFF3 transcripts into Transcript Extractor.")
