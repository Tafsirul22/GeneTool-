"""Home screen dashboard with compact grouped module list and botanical scientific styling."""

from __future__ import annotations
import logging
from pathlib import Path
from typing import Callable, Optional
from PySide6.QtCore import Qt, Signal, QEvent
from PySide6.QtGui import QCursor, QFont, QMouseEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from genetool import __version__
from genetool.gui.icons import icon as make_icon, icon_button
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
    ACCENT_LIBRARY,
    BG_LIBRARY,
    BORDER_LIBRARY,
    ACCENT_PROTEIN,
    BG_PROTEIN,
    BORDER_PROTEIN,
    ACCENT_PHYLOGENY,
    BG_PHYLOGENY,
    BORDER_PHYLOGENY,
    STATUS_SUCCESS,
)
from genetool.services.library_service import LibraryService
from genetool.services.task_manager import AppTaskManager


class ClickableModuleRow(QFrame):
    """Compact clickable row representing an application module."""

    clicked = Signal()

    def __init__(
        self,
        icon: str,
        icon_bg: str,
        title: str,
        description: str,
        btn_label: str = "Launch →",
        icon_role: str = "brand",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setObjectName("moduleRow")
        themed(self, """
            QFrame#moduleRow {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
            }}
            QFrame#moduleRow:hover {{
                background-color: {SURFACE_SUBTLE};
                border: 1px solid {BRAND_TEAL};
            }}
            QFrame#moduleRow QLabel {{
                background: transparent;
                border: none;
            }}
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(12)

        # Icon badge
        lbl_icon = QLabel()
        lbl_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_icon.setPixmap(make_icon(icon, role=icon_role).pixmap(16, 16))
        lbl_icon.setStyleSheet(f"""
            background-color: {icon_bg};
            border-radius: 6px;
            min-width: 28px;
            max-width: 28px;
            min-height: 28px;
            max-height: 28px;
        """)
        layout.addWidget(lbl_icon)

        # Text stack
        text_layout = QVBoxLayout()
        text_layout.setSpacing(1)
        lbl_title = QLabel(title)
        themed(lbl_title, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        lbl_desc = QLabel(description)
        themed(lbl_desc, "font-size: {TEXT_XS}; color: {TEXT_SECONDARY};")
        text_layout.addWidget(lbl_title)
        text_layout.addWidget(lbl_desc)
        layout.addLayout(text_layout, stretch=1)

        # Subtle launch button
        self.btn_launch = QPushButton(btn_label)
        self.btn_launch.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        themed(self.btn_launch, """
            QPushButton {{
                background-color: {SURFACE_SAGE};
                color: {BRAND_TEAL};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                padding: {SPACE_1} {SPACE_3};
                font-size: {TEXT_XS};
                font-weight: {WEIGHT_MEDIUM};
                min-height: 24px;
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                border: 1px solid {BRAND_TEAL};
            }}
        """)
        self.btn_launch.clicked.connect(self.clicked.emit)
        layout.addWidget(self.btn_launch)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
        else:
            super().mousePressEvent(event)


class HomeScreen(QWidget):
    """Clean, compact botanical dashboard navigation hub for GeneTool Workstation."""

    navigate_to = Signal(str)  # "fetcher", "library", "workspace", "tools", "phylo", "settings", "tasks"
    project_opened = Signal(Path)

    def __init__(self, current_project_dir: Path, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.project_dir = current_project_dir
        self._init_ui()
        try:
            LibraryService().add_listener(self._refresh_stats)
        except Exception as e:
            logging.getLogger(__name__).warning("Failed to attach LibraryService listener: %s", e)

    def _init_ui(self) -> None:
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        themed(scroll, "background-color: {SURFACE_APP};")

        content = QWidget()
        main_layout = QVBoxLayout(content)
        main_layout.setContentsMargins(28, 20, 28, 20)
        main_layout.setSpacing(16)

        # ====================================================================
        # 1. Compact Header Banner & Status Bar
        # ====================================================================
        header_card = QFrame()
        header_card.setObjectName("homeHeaderCard")
        themed(header_card, """
            QFrame#homeHeaderCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 12px;
                padding: {SPACE_4} {SPACE_5};
            }}
            QFrame#homeHeaderCard QLabel {{
                background: transparent;
                border: none;
            }}
        """)
        header_layout = QVBoxLayout(header_card)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(10)

        # Top line: Title + Status Badges
        top_row = QHBoxLayout()
        top_row.setSpacing(10)

        lbl_title = QLabel("GeneTool Workstation")
        themed(lbl_title, "font-size: {TEXT_LG}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; letter-spacing: -0.4px;")
        lbl_ver = QLabel(f"v{__version__}")
        themed(lbl_ver, """
            background-color: {PRIMARY_FILL};
            color: {TEXT_ON_DARK};
            font-size: {TEXT_XS};
            font-weight: {WEIGHT_STRONG};
            padding: {SPACE_1} {SPACE_2};
            border-radius: 8px;
        """)
        lbl_subtitle = QLabel("Offline-First Bioinformatics Workstation")
        themed(lbl_subtitle, "color: {TEXT_SECONDARY}; font-size: {TEXT_SM}; font-weight: {WEIGHT_NORMAL}; margin-left: {SPACE_2};")

        top_row.addWidget(lbl_title)
        top_row.addWidget(lbl_ver)
        top_row.addWidget(lbl_subtitle)
        top_row.addStretch()

        # Summary Badges
        self.lbl_stat_seqs = QLabel("0 Sequences")
        themed(self.lbl_stat_seqs, """
            background-color: {BG_LIBRARY};
            color: {ACCENT_LIBRARY};
            border: 1px solid {BORDER_LIBRARY};
            font-size: {TEXT_XS};
            font-weight: {WEIGHT_MEDIUM};
            padding: {SPACE_1} {SPACE_2};
            border-radius: 6px;
        """)
        top_row.addWidget(self.lbl_stat_seqs)

        self.lbl_stat_tasks = QLabel("0 Running")
        themed(self.lbl_stat_tasks, """
            background-color: {SURFACE_SAGE};
            color: {BRAND_TEAL};
            border: 1px solid {BORDER_DEFAULT};
            font-size: {TEXT_XS};
            font-weight: {WEIGHT_MEDIUM};
            padding: {SPACE_1} {SPACE_2};
            border-radius: 6px;
        """)
        top_row.addWidget(self.lbl_stat_tasks)

        lbl_online = QLabel("● Ready")
        themed(lbl_online, """
            background-color: {SELECTION_BG};
            color: {SUCCESS_TEXT_DEEP};
            border: 1px solid {MINT_BG};
            font-size: {TEXT_XS};
            font-weight: {WEIGHT_STRONG};
            padding: {SPACE_1} {SPACE_2};
            border-radius: 6px;
        """)
        top_row.addWidget(lbl_online)
        header_layout.addLayout(top_row)

        # Quick Search Bar
        search_box = QHBoxLayout()
        search_box.setSpacing(8)
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText(
            "Search module or jump to action (e.g. fetch NM_000546, align sequences, inspect protein, settings)..."
        )
        self.txt_search.addAction(
            make_icon("search", role="muted"), QLineEdit.ActionPosition.LeadingPosition
        )
        themed(self.txt_search, """
            QLineEdit {{
                background-color: {SURFACE_APP};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_3};
                font-size: {TEXT_SM};
                color: {TEXT_PRIMARY};
            }}
            QLineEdit:focus {{
                border: 1px solid {BRAND_TEAL};
                background-color: {SURFACE_CARD};
            }}
        """)
        self.txt_search.returnPressed.connect(self._handle_quick_search)
        search_box.addWidget(self.txt_search)

        btn_go = QPushButton("Go →")
        themed(btn_go, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_4};
                font-weight: {WEIGHT_MEDIUM};
                font-size: {TEXT_SM};
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        btn_go.clicked.connect(self._handle_quick_search)
        search_box.addWidget(btn_go)

        header_layout.addLayout(search_box)
        main_layout.addWidget(header_card)

        # ====================================================================
        # 2. Body: Left Column (Module Groups) + Right Column (Projects & Env)
        # ====================================================================
        body_layout = QHBoxLayout()
        body_layout.setSpacing(16)

        # --- LEFT: Grouped Module List ---
        modules_card = QFrame()
        modules_card.setObjectName("homeModulesCard")
        themed(modules_card, """
            QFrame#homeModulesCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 12px;
                padding: {SPACE_4} {SPACE_5};
            }}
            QFrame#homeModulesCard QLabel {{
                background: transparent;
                border: none;
            }}
        """)
        mod_layout = QVBoxLayout(modules_card)
        mod_layout.setContentsMargins(0, 0, 0, 0)
        mod_layout.setSpacing(8)

        # Group 1: Workflow
        mod_layout.addWidget(self._create_section_label("WORKFLOW MODULES"))
        row_fetch = ClickableModuleRow(
            icon="download",
            icon_bg="#E1F3EA",
            title="Sequence Fetcher",
            description="NCBI Entrez & UniProt batch query with rate-limiting, error recovery, and resume.",
            btn_label="Open Fetcher →",
        )
        row_fetch.clicked.connect(lambda: self.navigate_to.emit("fetcher"))
        mod_layout.addWidget(row_fetch)

        row_lib = ClickableModuleRow(
            icon="library",
            icon_bg=BG_LIBRARY,
            title="Local Library",
            description="Centralized offline sequence repository with SHA-256 integrity and accession management.",
            btn_label="Open Library →",
        )
        row_lib.clicked.connect(lambda: self.navigate_to.emit("library"))
        mod_layout.addWidget(row_lib)

        mod_layout.addSpacing(6)

        # Group 2: Analysis
        mod_layout.addWidget(self._create_section_label("ANALYSIS & COMPUTATION"))
        row_ws = ClickableModuleRow(
            icon="dna",
            icon_bg=BG_SEQUENCE,
            title="Sequence Workspace",
            description="0-based sequence viewer, feature inspection, IUPAC validation, and GC% statistics.",
            btn_label="Open Workspace →",
        )
        row_ws.clicked.connect(lambda: self.navigate_to.emit("workspace"))
        mod_layout.addWidget(row_ws)

        row_tools = ClickableModuleRow(
            icon="microscope",
            icon_bg=BG_PROTEIN,
            title="Transcript & Protein Tools",
            description="Exon splicing, 6-frame ORF finder, standard/custom codon tables, and translation.",
            btn_label="Open Tools →",
        )
        row_tools.clicked.connect(lambda: self.navigate_to.emit("tools"))
        mod_layout.addWidget(row_tools)

        row_msa = ClickableModuleRow(
            icon="shuffle",
            icon_bg="#E6FFFA",
            title="Multiple Sequence Alignment",
            description="Progressive guide-tree and codon-aware MSA with gap penalty configuration.",
            btn_label="Open MSA →",
        )
        row_msa.clicked.connect(lambda: self.navigate_to.emit("phylo"))
        mod_layout.addWidget(row_msa)

        row_phylo = ClickableModuleRow(
            icon="tree",
            icon_bg=BG_PHYLOGENY,
            title="Phylogenetic Analysis",
            description="Neighbor-Joining (NJ), UPGMA, bootstrap resampling, Felsenstein ML, and tree viewer.",
            btn_label="Build Tree →",
        )
        row_phylo.clicked.connect(lambda: self.navigate_to.emit("phylo"))
        mod_layout.addWidget(row_phylo)

        row_stats = ClickableModuleRow(
            icon="chart",
            icon_bg="#FEF3C7",
            title="Statistics & Distance Matrices",
            description="Pairwise distance calculation under JC69, K2P, p-distance, and Poisson models.",
            btn_label="Compute Stats →",
        )
        row_stats.clicked.connect(lambda: self.navigate_to.emit("phylo"))
        mod_layout.addWidget(row_stats)

        row_primer_design = ClickableModuleRow(
            icon="microscope",
            icon_bg="#E0F2FE",
            title="Primer Design & In-Silico PCR",
            description="Primer3 thermodynamic design, OLC IPCRESS simulation, multi-genome cohorts, and probe evaluation.",
            btn_label="Design Primers →",
        )
        row_primer_design.clicked.connect(lambda: self.navigate_to.emit("primer_design"))
        mod_layout.addWidget(row_primer_design)

        row_specificity = ClickableModuleRow(
            icon="target",
            icon_bg="#DCF4EA",
            title="Genome-Wide Primer Specificity",
            description="In-silico PCR screening against complete reference genomes (GRCh38) with amplicon calling and audit reporting.",
            btn_label="Screen Primers →",
        )
        row_specificity.clicked.connect(lambda: self.navigate_to.emit("specificity"))
        mod_layout.addWidget(row_specificity)

        row_cloning = ClickableModuleRow(
            icon="flask",
            icon_bg="#E0F2FE",
            title="Computational Cloning Designer",
            description="CDS retrieval, hard-filtered restriction/overlap cloning design, construct simulation, and DOCX reports.",
            btn_label="Design Cloning →",
        )
        row_cloning.clicked.connect(lambda: self.navigate_to.emit("cloning"))
        mod_layout.addWidget(row_cloning)

        mod_layout.addSpacing(6)

        # Group 3: System
        mod_layout.addWidget(self._create_section_label("SYSTEM & CONFIGURATION"))
        row_tasks = ClickableModuleRow(
            icon="timer",
            icon_bg="#F3F4F6",
            title="Task Manager",
            description="Monitor real-time background execution threads, step progress, and cancellations.",
            btn_label="View Tasks →",
        )
        row_tasks.clicked.connect(lambda: self.navigate_to.emit("tasks"))
        mod_layout.addWidget(row_tasks)

        row_settings = ClickableModuleRow(
            icon="settings",
            icon_bg="#F3F4F6",
            title="Workstation Settings",
            description="Entrez API keys, cache quotas, external tool paths (MAFFT/MUSCLE), and display options.",
            btn_label="Configure →",
        )
        row_settings.clicked.connect(lambda: self.navigate_to.emit("settings"))
        mod_layout.addWidget(row_settings)

        body_layout.addWidget(modules_card, stretch=3)

        # --- RIGHT: Projects & Workstation Status ---
        right_panel = QVBoxLayout()
        right_panel.setSpacing(14)

        # Projects Card
        proj_card = QFrame()
        proj_card.setObjectName("homeProjCard")
        themed(proj_card, """
            QFrame#homeProjCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 12px;
                padding: {SPACE_4} {SPACE_4};
            }}
            QFrame#homeProjCard QLabel {{
                background: transparent;
                border: none;
            }}
        """)
        proj_layout = QVBoxLayout(proj_card)
        proj_layout.setContentsMargins(0, 0, 0, 0)
        proj_layout.setSpacing(10)

        lbl_p_title = QLabel("Active Project")
        themed(lbl_p_title, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        proj_layout.addWidget(lbl_p_title)

        self.lbl_active_proj = QLabel(f"{self.project_dir.name}\n{self.project_dir}")
        self.lbl_active_proj.setWordWrap(True)
        themed(self.lbl_active_proj, """
            font-family: 'Consolas', 'Segoe UI', monospace;
            font-size: {TEXT_XS};
            color: {TEXT_PRIMARY};
            background-color: {SURFACE_SAGE};
            padding: {SPACE_2} {SPACE_3};
            border-radius: 6px;
            border: 1px solid {BORDER_DEFAULT};
        """)
        proj_layout.addWidget(self.lbl_active_proj)

        btn_proj_row = QHBoxLayout()
        btn_proj_row.setSpacing(8)
        btn_new = QPushButton("+ New Project")
        btn_new.setObjectName("secondaryBtn")
        btn_new.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        themed(btn_new, """
            QPushButton {{
                background-color: {SURFACE_CARD};
                color: {TEXT_PRIMARY};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                padding: {SPACE_1} {SPACE_3};
                font-size: {TEXT_XS};
                font-weight: {WEIGHT_MEDIUM};
                min-height: 26px;
            }}
            QPushButton:hover {{
                border-color: {BRAND_TEAL};
                color: {BRAND_TEAL};
            }}
        """)
        btn_new.clicked.connect(self._create_new_project)
        btn_proj_row.addWidget(btn_new)

        btn_open = QPushButton("Open .gtproj")
        btn_open.setObjectName("secondaryBtn")
        btn_open.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        themed(btn_open, """
            QPushButton {{
                background-color: {SURFACE_CARD};
                color: {TEXT_PRIMARY};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                padding: {SPACE_1} {SPACE_3};
                font-size: {TEXT_XS};
                font-weight: {WEIGHT_MEDIUM};
                min-height: 26px;
            }}
            QPushButton:hover {{
                border-color: {BRAND_TEAL};
                color: {BRAND_TEAL};
            }}
        """)
        btn_open.clicked.connect(self._open_bundle)
        btn_proj_row.addWidget(btn_open)
        proj_layout.addLayout(btn_proj_row)

        right_panel.addWidget(proj_card)

        # Environment & Health Card
        sys_card = QFrame()
        sys_card.setObjectName("homeSysCard")
        themed(sys_card, """
            QFrame#homeSysCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 12px;
                padding: {SPACE_4} {SPACE_4};
            }}
            QFrame#homeSysCard QLabel {{
                background: transparent;
                border: none;
            }}
        """)
        sys_layout = QVBoxLayout(sys_card)
        sys_layout.setContentsMargins(0, 0, 0, 0)
        sys_layout.setSpacing(8)

        lbl_s_title = QLabel("Workstation Diagnostics")
        themed(lbl_s_title, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        sys_layout.addWidget(lbl_s_title)

        ram_row = QHBoxLayout()
        lbl_ram_title = QLabel("System Memory:")
        themed(lbl_ram_title, "font-size: {TEXT_XS}; color: {TEXT_SECONDARY};")
        lbl_ram_val = QLabel("Normal")
        themed(lbl_ram_val, "font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; color: {BRAND_TEAL};")
        ram_row.addWidget(lbl_ram_title)
        ram_row.addStretch()
        ram_row.addWidget(lbl_ram_val)
        sys_layout.addLayout(ram_row)

        db_row = QHBoxLayout()
        lbl_db_title = QLabel("Storage Engine:")
        themed(lbl_db_title, "font-size: {TEXT_XS}; color: {TEXT_SECONDARY};")
        lbl_db_val = QLabel("SQLite + WAL")
        themed(lbl_db_val, "font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        db_row.addWidget(lbl_db_title)
        db_row.addStretch()
        db_row.addWidget(lbl_db_val)
        sys_layout.addLayout(db_row)

        cache_row = QHBoxLayout()
        lbl_cache_title = QLabel("Entrez / UniProt:")
        themed(lbl_cache_title, "font-size: {TEXT_XS}; color: {TEXT_SECONDARY};")
        lbl_cache_val = QLabel("REST API Online")
        themed(lbl_cache_val, "font-size: {TEXT_XS}; font-weight: {WEIGHT_STRONG}; color: {SUCCESS_TEXT_DEEP};")
        cache_row.addWidget(lbl_cache_title)
        cache_row.addStretch()
        cache_row.addWidget(lbl_cache_val)
        sys_layout.addLayout(cache_row)

        sys_layout.addSpacing(6)

        # Quick action: Open Local Library
        btn_quick_lib = icon_button("Open Central Library", "library", role="on-dark")
        themed(btn_quick_lib, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_3};
                font-weight: {WEIGHT_STRONG};
                font-size: {TEXT_SM};
                min-height: 28px;
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        btn_quick_lib.clicked.connect(lambda: self.navigate_to.emit("library"))
        sys_layout.addWidget(btn_quick_lib)

        btn_about = icon_button("About && Developer Credits", "info")
        themed(btn_about, """
            QPushButton {{
                background-color: {SURFACE_SAGE};
                color: {TEXT_BRAND};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_3};
                font-weight: {WEIGHT_MEDIUM};
                font-size: {TEXT_XS};
                min-height: 26px;
            }}
            QPushButton:hover {{
                background-color: {BORDER_SOFT};
            }}
        """)
        btn_about.clicked.connect(self._open_about_dialog)
        sys_layout.addWidget(btn_about)

        right_panel.addWidget(sys_card)
        right_panel.addStretch()

        body_layout.addLayout(right_panel, stretch=2)
        main_layout.addLayout(body_layout)

        scroll.setWidget(content)
        outer_layout.addWidget(scroll)

        self._refresh_stats()

    def _create_section_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        themed(lbl, """
            font-size: {TEXT_XS};
            font-weight: {WEIGHT_STRONG};
            color: {TEXT_MUTED};
            letter-spacing: 0.8px;
            padding-top: {SPACE_1};
            padding-bottom: {SPACE_1};
        """)
        return lbl

    def _refresh_stats(self) -> None:
        try:
            cnt = LibraryService().count_records()
            self.lbl_stat_seqs.setText(f"{cnt} Stored Sequence{'s' if cnt != 1 else ''}")
        except Exception as e:
            # Harmless during early startup before library initialization
            logging.getLogger(__name__).debug("Failed to refresh library count: %s", e)

        try:
            running = len(AppTaskManager().get_running())
            self.lbl_stat_tasks.setText(f"{running} Active Task{'s' if running != 1 else ''}")
        except Exception as e:
            # Harmless during early startup before task manager initialization
            logging.getLogger(__name__).debug("Failed to refresh task count: %s", e)

    def _handle_quick_search(self) -> None:
        query = self.txt_search.text().strip().lower()
        if not query:
            return
        if any(w in query for w in ("fetch", "download", "ncbi", "uniprot")):
            self.navigate_to.emit("fetcher")
        elif any(w in query for w in ("library", "record", "store", "save")):
            self.navigate_to.emit("library")
        elif any(w in query for w in ("align", "msa", "clustal", "mafft")):
            self.navigate_to.emit("phylo")
        elif any(w in query for w in ("tree", "phylo", "nj", "upgma", "ml")):
            self.navigate_to.emit("phylo")
        elif any(w in query for w in ("primer3", "design primer", "probe", "amplicon", "pcr")):
            self.navigate_to.emit("primer_design")
        elif any(w in query for w in ("primer", "specificity", "in-silico", "off-target", "screening")):
            self.navigate_to.emit("specificity")
        elif any(w in query for w in ("translat", "orf", "exon", "codon", "protein")):
            self.navigate_to.emit("tools")
        elif any(w in query for w in ("setting", "key", "config", "appearance")):
            self.navigate_to.emit("settings")
        elif any(w in query for w in ("task", "progress", "cancel")):
            self.navigate_to.emit("tasks")
        elif any(w in query for w in ("about", "credit", "developer", "author", "shuvo", "tafsirul")):
            self._open_about_dialog()
        else:
            self.navigate_to.emit("workspace")

    def _open_about_dialog(self) -> None:
        from genetool.gui.dialogs.about_dialog import AboutCreditsDialog
        dlg = AboutCreditsDialog(self)
        dlg.exec()

    def _create_new_project(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Directory for New Project")
        if folder:
            self.project_opened.emit(Path(folder))

    def _open_bundle(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "Open GeneTool Project Bundle", "", "GeneTool Project (*.gtproj)")
        if file_path:
            self.project_opened.emit(Path(file_path))

    def update_project_display(self, project_path: Path) -> None:
        self.project_dir = project_path
        self.lbl_active_proj.setText(f"{self.project_dir.name}\n{self.project_dir}")
        self._refresh_stats()
