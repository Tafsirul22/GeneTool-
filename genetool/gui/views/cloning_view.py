"""PySide6 Wizard & Results Browser for Computational Cloning Designer (CCD).

Constructs `CloningRequest` directly from form inputs (bypassing interactive
CLI prompts) and runs `ccd.pipeline.run()` in a background QThread.
Explicitly surfaces BLOCK, FLAG, and Gap G-07 states in the UI.
"""

from __future__ import annotations
import csv
import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QCursor, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QDialog,
    QDialogButtonBox,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from genetool.gui.icons import icon, icon_button
from genetool.gui.theme import themed
from genetool.gui.theme import (
    BORDER_DEFAULT,
    BRAND_EMERALD,
    BRAND_FOREST,
    BRAND_MINT,
    BRAND_TEAL,
    SURFACE_APP,
    SURFACE_CARD,
    SURFACE_SAGE,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)
from genetool.storage.paths import get_default_projects_dir
from genetool.storage.project import Project
from genetool.storage.settings import get_last_dir, set_last_dir

logger = logging.getLogger(__name__)


def _ensure_cloning_on_path() -> Path:
    cloning_root = Path(__file__).resolve().parent.parent.parent / "cloning"
    if str(cloning_root) not in sys.path:
        sys.path.insert(0, str(cloning_root))
    return cloning_root


class CloningWorker(QThread):
    """Background worker executing `ccd.pipeline.run(req)` without blocking the UI."""

    progress_msg = Signal(str)
    finished_signal = Signal(object, str)  # (result_dict_or_None, error_msg)

    def __init__(self, req: Any, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.req = req

    def run(self) -> None:
        try:
            _ensure_cloning_on_path()
            from ccd.pipeline import run as run_ccd_pipeline

            def _prog(msg: str) -> None:
                self.progress_msg.emit(str(msg))

            result = run_ccd_pipeline(self.req, progress=_prog)
            self.finished_signal.emit(result, "")
        except Exception as e:
            logger.exception("Cloning Designer pipeline failed: %s", e)
            self.finished_signal.emit(None, str(e))


# Every input the wizard asks for, in the order the steps present it. Each entry
# says in plain words what the data is and exactly where to obtain it, so that
# someone who has only a gene name can still gather everything a run needs.
# (label, what it is, where to get it). A short form of "what" also appears as an
# inline caption under the matching field.
CLONING_INPUTS = [
    ("Step 1 — Gene / Insert", [
        ("Project Name",
         "A name for this run. It labels the output folder and the report.",
         "Your choice. Anything that identifies the experiment, e.g. TMEM43_pET28a."),
        ("Gene Symbol",
         "The official short name of the gene you are cloning.",
         "NCBI Gene (ncbi.nlm.nih.gov/gene) or genenames.org. Example: TMEM43."),
        ("Organism",
         "The species the gene comes from. It disambiguates the accession.",
         "The source of your gene, e.g. Homo sapiens, Escherichia coli."),
        ("Accession or GenBank File",
         "The actual insert sequence — the DNA you want in the vector.",
         "NCBI Nucleotide (ncbi.nlm.nih.gov/nuccore). Search the gene, pick a "
         "RefSeq mRNA (starts with NM_) or CDS, and copy its accession. Or load a "
         "local .gb / .gbk map exported from SnapGene, Benchling or Addgene."),
        ("CDS Span",
         "Which bases of that record are the coding region (start..end).",
         "Usually left blank — the GenBank record already annotates its CDS. Fill "
         "it only if your record has no CDS feature; read the coordinates from the "
         "record's CDS line, 1-based, e.g. 143..1345."),
        ("Author / Course",
         "Metadata printed on the DOCX report. Optional.",
         "Your own name and project or course tag."),
    ]),
    ("Step 2 — Vector & Hosts", [
        ("Vector Name",
         "The backbone plasmid the insert goes into.",
         "The plasmid you plan to use, e.g. pET-28a(+). Named on the Addgene or "
         "manufacturer page you got it from."),
        ("Vector GenBank File",
         "The vector's full sequence map, so the tool can find its cloning site "
         "and reading frame. Without it, vector checks are skipped (BLOCK).",
         "Addgene (addgene.org) — each plasmid page has a 'Download GenBank' / "
         "SnapGene map. For catalogue vectors like pET-28a, the manufacturer "
         "(e.g. Merck/Novagen) provides the sequence. Save it as .gb and browse to it."),
        ("Expression Host",
         "The strain that will express the protein. Sets codon expectations.",
         "Your lab's expression strain, e.g. E. coli BL21(DE3) for T7 vectors."),
        ("Cloning Host",
         "The strain used to propagate the plasmid during cloning.",
         "A standard cloning strain, e.g. E. coli DH5-alpha."),
        ("Output Directory",
         "Where the figures, tables and report are written.",
         "Any folder you can write to. A default under your projects folder is "
         "filled in already."),
    ]),
    ("Step 3 — Cloning Intent", [
        ("Cloning Strategy",
         "How the insert joins the vector: restriction-enzyme cloning, or a "
         "seamless/overlap method like Gibson.",
         "Decide from your protocol. Restriction cloning needs compatible sites; "
         "Gibson/overlap needs no shared sites."),
        ("N- / C-terminal Tag",
         "Whether to keep the reading frame of a fusion tag (His, GST…) at each end.",
         "From your vector's map: if the tag you want is 5' of the insert, keep the "
         "N-terminal frame; if 3', keep the C-terminal frame."),
        ("Keep native stop codon",
         "Leaving the insert's own stop in place blocks read-through into a "
         "C-terminal tag.",
         "Tick it for an untagged C-terminus; untick it to translate into a "
         "C-terminal tag."),
        ("Require directional cloning",
         "Forces two different ends so the insert can only go in one orientation.",
         "Leave on for expression constructs; it prevents backwards inserts."),
        ("Forward / Reverse Enzyme",
         "Pin the restriction enzymes to cut with, instead of letting the engine "
         "choose.",
         "From your vector's multiple cloning site (its map lists the enzymes). "
         "Check sites and buffers at REBASE (rebase.neb.com) or the NEB catalogue. "
         "Leave blank to let the engine pick a compatible pair."),
        ("Primer Candidates / 5' Leader Bases",
         "How many primers to propose per direction, and extra bases added 5' of "
         "the site so the enzyme can cut near the fragment end.",
         "Defaults are fine to start. Leader length is a user choice, not a "
         "validated recommendation (see the G-07 notice on that step)."),
    ]),
]


class CloningDataGuideDialog(QDialog):
    """A window that lists every input the wizard needs and where to get it."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("What you'll need — and where to get it")
        self.setMinimumSize(640, 560)
        layout = QVBoxLayout(self)

        intro = QLabel(
            "The Cloning Designer walks through four steps. Here is every piece of "
            "data it asks for, what it means, and where to obtain it. You can start "
            "from nothing more than a gene name."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        html = []
        for step, rows in CLONING_INPUTS:
            html.append(f"<h3>{step}</h3>")
            for label, what, where in rows:
                html.append(
                    f"<p style='margin:6px 0'><b>{label}</b><br>"
                    f"{what}<br>"
                    f"<span style='color:#6a8a76'><i>Where:</i> {where}</span></p>"
                )
        browser.setHtml("\n".join(html))
        layout.addWidget(browser, stretch=1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


class CloningDesignerView(QWidget):
    """4-step PySide6 Wizard and Results Browser for Computational Cloning Designer."""

    def __init__(self, project: Project, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.project = project
        self.last_result: Optional[Dict[str, Any]] = None
        self._worker: Optional[CloningWorker] = None
        self._init_ui()

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 18, 24, 18)
        main_layout.setSpacing(12)

        # Header
        hdr = QHBoxLayout()
        hdr.setSpacing(12)
        icon_box = QLabel()
        icon_box.setPixmap(icon("flask", role="brand").pixmap(16, 16))
        icon_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        themed(icon_box, """
            background-color: {BRAND_MINT};
            color: {TEXT_BRAND};
            font-size: {TEXT_LG};
            font-weight: {WEIGHT_STRONG};
            border-radius: 10px;
            min-width: 40px;
            max-width: 40px;
            min-height: 40px;
            max-height: 40px;
        """)
        hdr.addWidget(icon_box)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        lbl_title = QLabel("Computational Cloning Designer")
        themed(lbl_title, "font-size: {TEXT_XL}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        lbl_sub = QLabel(
            "CDS retrieval, restriction & overlap enzyme screening, primer design, "
            "construct simulation, and DOCX/figure/CSV reporting"
        )
        themed(lbl_sub, "font-size: {TEXT_SM}; color: {TEXT_SECONDARY};")
        title_col.addWidget(lbl_title)
        title_col.addWidget(lbl_sub)
        hdr.addLayout(title_col, stretch=1)

        self.btn_data_guide = icon_button("What you'll need", "info")
        self.btn_data_guide.setObjectName("secondaryBtn")
        self.btn_data_guide.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_data_guide.setToolTip("What each input is, and where to get it")
        self.btn_data_guide.clicked.connect(self._open_data_guide)
        hdr.addWidget(self.btn_data_guide)

        self.btn_preset_corrected = QPushButton("Load BTE401-Corrected Preset")
        self.btn_preset_corrected.setObjectName("secondaryBtn")
        self.btn_preset_corrected.clicked.connect(lambda: self._load_preset("bte401-corrected"))
        hdr.addWidget(self.btn_preset_corrected)

        self.btn_preset_marker = QPushButton("Load BTE401-Original (Dual Fixture)")
        self.btn_preset_marker.setObjectName("secondaryBtn")
        self.btn_preset_marker.clicked.connect(lambda: self._load_preset("bte401"))
        hdr.addWidget(self.btn_preset_marker)

        main_layout.addLayout(hdr)

        # Step navigation bar
        step_bar = QHBoxLayout()
        step_bar.setSpacing(8)
        self.step_buttons: List[QPushButton] = []
        step_names = [
            "1. Gene / Insert",
            "2. Vector && Hosts",
            "3. Cloning Intent",
            "4. Run && Results",
        ]
        for idx, sname in enumerate(step_names):
            btn = QPushButton(sname)
            btn.setCheckable(True)
            btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            btn.clicked.connect(lambda _chk, i=idx: self._set_step(i))
            step_bar.addWidget(btn)
            self.step_buttons.append(btn)
        step_bar.addStretch()
        main_layout.addLayout(step_bar)

        # Stacked wizard pages
        self.wizard_stack = QStackedWidget()
        self.wizard_stack.addWidget(self._build_step1_gene())
        self.wizard_stack.addWidget(self._build_step2_vector())
        self.wizard_stack.addWidget(self._build_step3_intent())
        self.wizard_stack.addWidget(self._build_step4_results())
        main_layout.addWidget(self.wizard_stack, stretch=1)

        # Bottom wizard navigation
        nav_row = QHBoxLayout()
        self.btn_prev = icon_button("Previous", "arrow-left", role="on-dark")
        self.btn_prev.setObjectName("secondaryBtn")
        self.btn_prev.clicked.connect(self._on_prev)
        nav_row.addWidget(self.btn_prev)

        nav_row.addStretch()

        self.btn_next = QPushButton("Next →")
        themed(self.btn_next, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_4};
                font-weight: {WEIGHT_STRONG};
            }}
            QPushButton:hover {{ background-color: {BRAND_FOREST}; }}
        """)
        self.btn_next.clicked.connect(self._on_next)
        nav_row.addWidget(self.btn_next)

        self.btn_run = icon_button("Run Cloning Design", "play", role="on-dark")
        themed(self.btn_run, """
            QPushButton {{
                background-color: {BRAND_FOREST};
                color: {TEXT_ON_DARK};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_5};
                font-weight: {WEIGHT_STRONG};
            }}
            QPushButton:hover {{ background-color: {PRIMARY_FILL}; }}
        """)
        self.btn_run.clicked.connect(self._on_run_cloning)
        nav_row.addWidget(self.btn_run)

        main_layout.addLayout(nav_row)
        self._set_step(0)

    def _open_data_guide(self) -> None:
        CloningDataGuideDialog(self).exec()

    def _caption(self, text: str) -> QLabel:
        """A small helper line placed under a field: what it is, where to get it."""
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        themed(lbl, "color: {TEXT_MUTED}; font-size: {TEXT_SM}; background: transparent;")
        return lbl

    def _build_step1_gene(self) -> QWidget:
        page = QWidget()
        vbox = QVBoxLayout(page)
        banner = QLabel(
            "Fill in the insert you want to clone. Not sure what a field means or "
            "where to find it? Use <b>What you'll need</b> at the top right."
        )
        banner.setWordWrap(True)
        themed(banner, "color: {TEXT_SECONDARY}; background: transparent;")
        vbox.addWidget(banner)
        grp = QGroupBox("Step 1 — Target Gene / Insert Sequence")
        form = QFormLayout(grp)

        self.txt_project_name = QLineEdit("BTE401_TMEM43_corrected")
        form.addRow("Project Name:", self.txt_project_name)

        self.txt_gene_symbol = QLineEdit("TMEM43")
        form.addRow("Gene Symbol:", self.txt_gene_symbol)

        self.txt_organism = QLineEdit("Homo sapiens")
        form.addRow("Organism:", self.txt_organism)

        acc_row = QHBoxLayout()
        self.txt_accession = QLineEdit("NM_024334")
        self.txt_accession.setPlaceholderText("NCBI accession (e.g. NM_024334) or local .gb file path")
        acc_row.addWidget(self.txt_accession, stretch=1)
        btn_browse_acc = QPushButton("Browse .gb...")
        btn_browse_acc.setObjectName("secondaryBtn")
        btn_browse_acc.clicked.connect(self._on_browse_insert)
        acc_row.addWidget(btn_browse_acc)
        form.addRow("Accession or GenBank File:", acc_row)
        form.addRow("", self._caption(
            "The insert sequence. From NCBI Nucleotide: search the gene and copy a "
            "RefSeq accession (NM_… for mRNA), or browse to a local .gb map."))

        self.txt_cds_span = QLineEdit("")
        self.txt_cds_span.setPlaceholderText("Optional 1-based span (e.g. 143..1345); blank = use GenBank CDS annotation")
        form.addRow("CDS Span (optional):", self.txt_cds_span)
        form.addRow("", self._caption(
            "Usually blank — the GenBank record annotates its own CDS. Fill only if "
            "it does not; read start..end from the record's CDS line."))

        self.txt_author = QLineEdit("")
        self.txt_author.setPlaceholderText("Author name for DOCX report")
        form.addRow("Author:", self.txt_author)

        self.txt_course = QLineEdit("BTE401")
        form.addRow("Course / Project Tag:", self.txt_course)

        vbox.addWidget(grp)
        vbox.addStretch()
        return page

    def _build_step2_vector(self) -> QWidget:
        page = QWidget()
        vbox = QVBoxLayout(page)
        grp = QGroupBox("Step 2 — Destination Vector && Expression Hosts")
        form = QFormLayout(grp)

        self.txt_vector_name = QLineEdit("pET-28a(+) derivative")
        form.addRow("Vector Name:", self.txt_vector_name)

        vec_row = QHBoxLayout()
        self.txt_vector_file = QLineEdit("")
        self.txt_vector_file.setPlaceholderText("Path to vector GenBank (.gb) file; leaving blank triggers BLOCK for vector checks")
        vec_row.addWidget(self.txt_vector_file, stretch=1)
        btn_browse_vec = QPushButton("Browse Vector .gb...")
        btn_browse_vec.setObjectName("secondaryBtn")
        btn_browse_vec.clicked.connect(self._on_browse_vector)
        vec_row.addWidget(btn_browse_vec)
        form.addRow("Vector GenBank File:", vec_row)
        form.addRow("", self._caption(
            "The vector's sequence map, so the tool can find its cloning site. From "
            "Addgene — each plasmid page has 'Download GenBank' — or the vector's "
            "manufacturer. Without it, vector checks are skipped."))

        self.txt_expr_host = QLineEdit("Escherichia coli BL21(DE3)")
        form.addRow("Expression Host:", self.txt_expr_host)

        self.txt_cloning_host = QLineEdit("Escherichia coli DH5-alpha")
        form.addRow("Cloning Host:", self.txt_cloning_host)

        out_row = QHBoxLayout()
        default_out = str(get_default_projects_dir() / "cloning_output")
        self.txt_outdir = QLineEdit(default_out)
        out_row.addWidget(self.txt_outdir, stretch=1)
        btn_browse_out = QPushButton("Browse Folder...")
        btn_browse_out.setObjectName("secondaryBtn")
        btn_browse_out.clicked.connect(self._on_browse_outdir)
        out_row.addWidget(btn_browse_out)
        form.addRow("Output Directory:", out_row)

        vbox.addWidget(grp)
        vbox.addStretch()
        return page

    def _build_step3_intent(self) -> QWidget:
        page = QWidget()
        vbox = QVBoxLayout(page)
        grp = QGroupBox("Step 3 — Cloning Intent, Tagging && Enzyme Constraints")
        form = QFormLayout(grp)

        self.combo_strategy = QComboBox()
        self.combo_strategy.addItem("Restriction Enzyme Cloning (Hard-Filtered)", "restriction")
        self.combo_strategy.addItem("Overlap / Gibson / Seamless Assembly", "overlap")
        form.addRow("Cloning Strategy:", self.combo_strategy)

        self.chk_n_tag = QCheckBox("Preserve N-terminal fusion tag / reading frame")
        self.chk_n_tag.setChecked(True)
        form.addRow("N-Terminal Tag:", self.chk_n_tag)

        self.chk_c_tag = QCheckBox("Preserve C-terminal fusion tag / reading frame")
        self.chk_c_tag.setChecked(True)
        form.addRow("C-Terminal Tag:", self.chk_c_tag)

        self.chk_keep_stop = QCheckBox("Keep native stop codon (blocks C-terminal tag read-through)")
        self.chk_keep_stop.setChecked(False)
        form.addRow("Stop Codon:", self.chk_keep_stop)

        self.chk_directional = QCheckBox("Require directional cloning (incompatible ends)")
        self.chk_directional.setChecked(True)
        form.addRow("Orientation:", self.chk_directional)

        self.txt_fwd_enzyme = QLineEdit("")
        self.txt_fwd_enzyme.setPlaceholderText("Leave blank to let engine select optimal pair")
        form.addRow("Forward Enzyme (optional):", self.txt_fwd_enzyme)

        self.txt_rev_enzyme = QLineEdit("")
        self.txt_rev_enzyme.setPlaceholderText("Leave blank to let engine select optimal pair")
        form.addRow("Reverse Enzyme (optional):", self.txt_rev_enzyme)
        form.addRow("", self._caption(
            "Restriction enzymes from your vector's cloning site (listed on its map). "
            "Check recognition sites at REBASE (rebase.neb.com). Leave blank to let "
            "the engine choose a compatible pair."))

        self.spin_candidates = QSpinBox()
        self.spin_candidates.setRange(1, 20)
        self.spin_candidates.setValue(5)
        form.addRow("Primer Candidates / Direction:", self.spin_candidates)

        self.txt_leader_bases = QLineEdit("TTTT")
        form.addRow("5' Leader Bases (G-07):", self.txt_leader_bases)

        lbl_g07 = QLabel(
            "<b>Gap G-07 Notice:</b> Cleavage efficiency close to a fragment end is not modelled "
            "(no machine-readable NEB/REBASE source). Leader-base length is a user input, not a validated recommendation."
        )
        lbl_g07.setWordWrap(True)
        themed(lbl_g07, "background-color: {WARN_BG}; color: {WARN_TEXT_DEEP}; border: 1px solid {STATUS_WARNING}; "
            "border-radius: 6px; padding: {SPACE_2}; font-size: {TEXT_SM};")
        form.addRow("", lbl_g07)

        vbox.addWidget(grp)
        vbox.addStretch()
        return page

    def _build_step4_results(self) -> QWidget:
        page = QWidget()
        vbox = QVBoxLayout(page)
        vbox.setSpacing(10)

        # Explicit BLOCK & FLAG banners (never hidden)
        self.lbl_block_banner = QLabel("")
        self.lbl_block_banner.setWordWrap(True)
        themed(self.lbl_block_banner, "background-color: {ERROR_BG}; color: {ERROR_TEXT_DEEP}; border: 1px solid {STATUS_ERROR}; "
            "border-radius: 6px; padding: {SPACE_2} {SPACE_3}; font-size: {TEXT_SM}; font-weight: {WEIGHT_MEDIUM};")
        self.lbl_block_banner.hide()
        vbox.addWidget(self.lbl_block_banner)

        self.lbl_flag_banner = QLabel("")
        self.lbl_flag_banner.setWordWrap(True)
        themed(self.lbl_flag_banner, "background-color: {WARN_BG}; color: {WARN_TEXT_DEEP}; border: 1px solid {STATUS_WARNING}; "
            "border-radius: 6px; padding: {SPACE_2} {SPACE_3}; font-size: {TEXT_SM}; font-weight: {WEIGHT_MEDIUM};")
        self.lbl_flag_banner.hide()
        vbox.addWidget(self.lbl_flag_banner)

        self.results_tabs = QTabWidget()

        # Tab A: Summary & Run Log
        tab_sum = QWidget()
        sum_layout = QVBoxLayout(tab_sum)
        self.txt_summary = QPlainTextEdit()
        self.txt_summary.setReadOnly(True)
        themed(self.txt_summary, "background-color: {SURFACE_APP}; border: 1px solid {BORDER_DEFAULT}; "
            "font-family: 'Cascadia Mono', 'Consolas', monospace; font-size: {TEXT_SM}; padding: {SPACE_2};")
        self.txt_summary.setPlainText("Configure Steps 1-3 and click 'Run Cloning Design' to execute.")
        sum_layout.addWidget(self.txt_summary)
        self.results_tabs.addTab(tab_sum, "Summary && Diagnostics")

        # Tab B: Figures Browser
        tab_fig = QWidget()
        fig_layout = QVBoxLayout(tab_fig)
        fig_bar = QHBoxLayout()
        fig_bar.addWidget(QLabel("Figure:"))
        self.combo_figures = QComboBox()
        self.combo_figures.currentIndexChanged.connect(self._on_figure_selected)
        fig_bar.addWidget(self.combo_figures, stretch=1)
        fig_layout.addLayout(fig_bar)

        fig_scroll = QScrollArea()
        fig_scroll.setWidgetResizable(True)
        self.lbl_figure_preview = QLabel("No figures generated yet.")
        self.lbl_figure_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        fig_scroll.setWidget(self.lbl_figure_preview)
        fig_layout.addWidget(fig_scroll)
        self.results_tabs.addTab(tab_fig, "Figures (300 DPI)")

        # Tab C: Tables Browser
        tab_tbl = QWidget()
        tbl_layout = QVBoxLayout(tab_tbl)
        tbl_bar = QHBoxLayout()
        tbl_bar.addWidget(QLabel("CSV Table:"))
        self.combo_tables = QComboBox()
        self.combo_tables.currentIndexChanged.connect(self._on_table_selected)
        tbl_bar.addWidget(self.combo_tables, stretch=1)
        tbl_layout.addLayout(tbl_bar)

        self.table_preview = QTableWidget()
        self.table_preview.setAlternatingRowColors(True)
        tbl_layout.addWidget(self.table_preview)
        self.results_tabs.addTab(tab_tbl, "Tables (CSV)")

        # Tab D: Deliverables
        tab_deliv = QWidget()
        deliv_layout = QVBoxLayout(tab_deliv)
        self.txt_deliverables = QPlainTextEdit()
        self.txt_deliverables.setReadOnly(True)
        deliv_layout.addWidget(self.txt_deliverables)
        btn_open_out = QPushButton("Open Output Folder")
        btn_open_out.setObjectName("secondaryBtn")
        btn_open_out.clicked.connect(self._on_open_output_folder)
        deliv_layout.addWidget(btn_open_out, alignment=Qt.AlignmentFlag.AlignLeft)
        self.results_tabs.addTab(tab_deliv, "Report && Deliverables")

        vbox.addWidget(self.results_tabs)
        return page

    def _set_step(self, idx: int) -> None:
        self.wizard_stack.setCurrentIndex(idx)
        for i, btn in enumerate(self.step_buttons):
            btn.setChecked(i == idx)
            if i == idx:
                themed(btn, "background-color: {PRIMARY_FILL}; color: {TEXT_ON_DARK}; font-weight: {WEIGHT_STRONG}; "
                    "border-radius: 6px; padding: {SPACE_2} {SPACE_3};")
            else:
                themed(btn, "background-color: {SURFACE_SAGE}; color: {TEXT_PRIMARY}; "
                    "border: 1px solid {BORDER_DEFAULT}; border-radius: 6px; padding: {SPACE_2} {SPACE_3};")
        self.btn_prev.setEnabled(idx > 0)
        self.btn_next.setEnabled(idx < len(self.step_buttons) - 1)

    def _on_prev(self) -> None:
        idx = self.wizard_stack.currentIndex()
        if idx > 0:
            self._set_step(idx - 1)

    def _on_next(self) -> None:
        idx = self.wizard_stack.currentIndex()
        if idx < len(self.step_buttons) - 1:
            self._set_step(idx + 1)

    def _on_browse_insert(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Insert GenBank File", get_last_dir("cloning_insert"), "GenBank (*.gb *.gbk *.genbank)"
        )
        if path:
            set_last_dir("cloning_insert", path)
            self.txt_accession.setText(path)

    def _on_browse_vector(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Vector GenBank File", get_last_dir("cloning_vector"), "GenBank (*.gb *.gbk *.genbank)"
        )
        if path:
            set_last_dir("cloning_vector", path)
            self.txt_vector_file.setText(path)

    def _on_browse_outdir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Output Directory", self.txt_outdir.text())
        if folder:
            self.txt_outdir.setText(folder)

    def _load_preset(self, preset_name: str) -> None:
        _ensure_cloning_on_path()
        import run_designer
        req = run_designer.PRESETS[preset_name]
        # Resolve bundled fixture paths inside tests/ccd/marker/fixtures if needed
        repo_root = Path(__file__).resolve().parent.parent.parent.parent
        fixtures = repo_root / "tests" / "ccd" / "marker" / "fixtures"
        acc = req.accession
        vec = req.vector_file
        if fixtures.exists():
            acc_cand = fixtures / Path(acc).name
            if acc_cand.exists():
                acc = str(acc_cand)
            vec_cand = fixtures / Path(vec).name
            if vec_cand.exists():
                vec = str(vec_cand)
        # The installed app has no tests/ folder. The same two GenBank files
        # ship with the downloadable examples, so use those when present.
        if not Path(acc).exists() or not Path(vec).exists():
            from genetool.services.examples_service import examples_root
            ex_data = examples_root() / "data"
            alt = {"NM_024334.gb": "TMEM43_mRNA_NM_024334.gb",
                   "OL989372_pET28a_derivative.gb": "pET28a_derivative_OL989372.gb"}
            acc_alt = ex_data / alt.get(Path(acc).name, Path(acc).name)
            vec_alt = ex_data / alt.get(Path(vec).name, Path(vec).name)
            if acc_alt.exists() and vec_alt.exists():
                acc, vec = str(acc_alt), str(vec_alt)
            else:
                QMessageBox.information(
                    self, "Example files needed",
                    "This preset uses the TMEM43 and pET-28a GenBank files from GeneTool's examples.\n\n"
                    "Open Learn \u2192 Download examples (needs internet once), then load the preset again.",
                )
                return

        self.txt_project_name.setText(req.project_name)
        self.txt_gene_symbol.setText(req.gene_symbol)
        self.txt_organism.setText(req.organism)
        self.txt_accession.setText(acc)
        self.txt_vector_name.setText(req.vector_name)
        self.txt_vector_file.setText(vec)
        self.txt_fwd_enzyme.setText(req.forward_enzyme)
        self.txt_rev_enzyme.setText(req.reverse_enzyme)
        self.chk_keep_stop.setChecked(req.keep_native_stop)
        self.chk_n_tag.setChecked(req.want_n_terminal_tag)
        self.chk_c_tag.setChecked(req.want_c_terminal_tag)
        self.txt_course.setText(req.course)

    def build_request(self):
        """Constructs a `CloningRequest` directly from the wizard form (no `input()` calls)."""
        _ensure_cloning_on_path()
        from ccd.inputs import CloningRequest

        cds_span = None
        span_raw = self.txt_cds_span.text().strip()
        if span_raw:
            parts = span_raw.replace("-", "..").replace(":", "..").split("..")
            if len(parts) != 2:
                raise ValueError(f"Invalid CDS span '{span_raw}'. Use start..end (e.g. 143..1345).")
            lo, hi = int(parts[0].strip()), int(parts[1].strip())
            if lo < 1 or hi <= lo:
                raise ValueError("CDS span start must be >= 1 and end must exceed start.")
            cds_span = (lo, hi)

        return CloningRequest(
            project_name=self.txt_project_name.text().strip() or "Cloning_Project",
            gene_symbol=self.txt_gene_symbol.text().strip() or "GENE",
            organism=self.txt_organism.text().strip() or "Homo sapiens",
            accession=self.txt_accession.text().strip(),
            cds_span=cds_span,
            vector_name=self.txt_vector_name.text().strip() or "Vector",
            vector_file=self.txt_vector_file.text().strip(),
            expression_host=self.txt_expr_host.text().strip(),
            cloning_host=self.txt_cloning_host.text().strip(),
            strategy=self.combo_strategy.currentData() or "restriction",
            want_n_terminal_tag=self.chk_n_tag.isChecked(),
            want_c_terminal_tag=self.chk_c_tag.isChecked(),
            keep_native_stop=self.chk_keep_stop.isChecked(),
            directional=self.chk_directional.isChecked(),
            forward_enzyme=self.txt_fwd_enzyme.text().strip(),
            reverse_enzyme=self.txt_rev_enzyme.text().strip(),
            primer_candidates=self.spin_candidates.value(),
            leader_bases=self.txt_leader_bases.text().strip() or "TTTT",
            outdir=self.txt_outdir.text().strip() or str(get_default_projects_dir() / "cloning_output"),
            author=self.txt_author.text().strip(),
            course=self.txt_course.text().strip(),
        )

    def _on_run_cloning(self) -> None:
        try:
            req = self.build_request()
        except Exception as e:
            QMessageBox.warning(self, "Invalid Input", str(e))
            return

        if not req.accession:
            QMessageBox.warning(self, "Missing Insert", "Please enter an accession number or select a GenBank file.")
            return

        self._set_step(3)
        self.lbl_block_banner.hide()
        self.lbl_flag_banner.hide()
        self.txt_summary.setPlainText(f"Starting Computational Cloning Designer for {req.project_name}...\n")
        self.btn_run.setEnabled(False)

        self._worker = CloningWorker(req, parent=self)
        self._worker.progress_msg.connect(lambda m: self.txt_summary.appendPlainText(m))
        self._worker.finished_signal.connect(self._on_cloning_finished)
        self._worker.start()

    def _on_cloning_finished(self, result: Optional[Dict[str, Any]], error_msg: str) -> None:
        self.btn_run.setEnabled(True)
        self._set_step(3)
        if error_msg or not result:
            QMessageBox.critical(self, "Cloning Design Failed", error_msg or "Unknown pipeline failure.")
            return

        self.last_result = result
        blocking = result.get("blocking") or []
        failed_checks = result.get("failed_checks") or []
        chosen_passed = result.get("chosen_passed", True)
        chosen_pair = result.get("chosen_pair", "")

        # Surface BLOCK state explicitly
        if blocking:
            self.lbl_block_banner.setText(
                "BLOCK — Undecidable without missing input (never reported as simulated):\n• "
                + "\n• ".join(str(b) for b in blocking)
            )
            self.lbl_block_banner.show()
        else:
            self.lbl_block_banner.hide()

        # Surface FLAG & Gap G-07 states explicitly
        flag_notes: List[str] = []
        if chosen_pair and not chosen_passed:
            flag_notes.append(f"Selected/requested enzyme pair '{chosen_pair}' FAILED mandatory vector/insert checks.")
        if failed_checks:
            flag_notes.append("Failed construct checks: " + ", ".join(str(c) for c in failed_checks))
        if (self.combo_strategy.currentData() or "restriction") == "restriction":
            flag_notes.append(
                "Gap G-07: Cleavage efficiency close to fragment ends is not modelled; "
                f"leader bases ('{self.txt_leader_bases.text().strip() or 'TTTT'}') are user-supplied."
            )
        if flag_notes:
            self.lbl_flag_banner.setText("FLAG / Scientific Warnings:\n• " + "\n• ".join(flag_notes))
            self.lbl_flag_banner.show()
        else:
            self.lbl_flag_banner.hide()

        # Summary text
        lines = [
            "",
            "=" * 64,
            "COMPUTATIONAL CLONING DESIGNER — RUN SUMMARY",
            "=" * 64,
            f"Chosen Enzyme Pair: {chosen_pair or 'None'} ({'ACCEPTED' if chosen_passed else 'REJECTED'})",
            f"Construct Length:   {result.get('construct_len') or 'Unavailable (BLOCK)'}",
            f"Output Folder:      {result.get('outdir')}",
            f"Report DOCX:        {result.get('report')}",
            f"Archive ZIP:        {result.get('zip')}",
        ]
        if blocking:
            lines.append("BLOCKED items:      " + "; ".join(str(b) for b in blocking))
        if failed_checks:
            lines.append("Failed checks:      " + ", ".join(str(c) for c in failed_checks))
        self.txt_summary.appendPlainText("\n".join(lines))

        # Populate Figures & Tables browsers
        outdir = Path(result["outdir"])
        self._populate_browsers(outdir)

    def _populate_browsers(self, outdir: Path) -> None:
        self.combo_figures.clear()
        fig_dir = outdir / "figures"
        if fig_dir.exists():
            for p in sorted(fig_dir.glob("*.png")):
                self.combo_figures.addItem(p.name, str(p))

        self.combo_tables.clear()
        tbl_dir = outdir / "tables"
        if tbl_dir.exists():
            for p in sorted(tbl_dir.glob("*.csv")):
                self.combo_tables.addItem(p.name, str(p))

        deliv_lines = [f"Output Root: {outdir}"]
        for p in sorted(outdir.rglob("*")):
            if p.is_file():
                deliv_lines.append(f"  • {p.relative_to(outdir)}")
        self.txt_deliverables.setPlainText("\n".join(deliv_lines))

    def _on_figure_selected(self, idx: int) -> None:
        if idx < 0:
            return
        path = self.combo_figures.itemData(idx)
        if path and Path(path).exists():
            pix = QPixmap(path)
            if not pix.isNull():
                self.lbl_figure_preview.setPixmap(
                    pix.scaled(900, 620, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                )

    def _on_table_selected(self, idx: int) -> None:
        if idx < 0:
            return
        path = self.combo_tables.itemData(idx)
        if path and Path(path).exists():
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                rows = list(csv.reader(f))
            self.table_preview.setRowCount(0)
            self.table_preview.setColumnCount(0)
            if not rows:
                return
            self.table_preview.setColumnCount(len(rows[0]))
            self.table_preview.setHorizontalHeaderLabels(rows[0])
            for r_idx, row in enumerate(rows[1:]):
                self.table_preview.insertRow(r_idx)
                for c_idx, val in enumerate(row):
                    self.table_preview.setItem(r_idx, c_idx, QTableWidgetItem(val))
            self.table_preview.resizeColumnsToContents()

    def _on_open_output_folder(self) -> None:
        if self.last_result and self.last_result.get("outdir"):
            os.startfile(str(self.last_result["outdir"]))
