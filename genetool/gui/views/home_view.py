"""Home screen: one query box over the whole workstation.

The layout follows a computational-knowledge engine rather than a dashboard:
a single prominent query field, a row of jump-to-tool chips, and the full tool
inventory grouped into six families so nothing is more than two clicks away.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Optional, Tuple

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCursor, QMouseEvent, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from genetool.gui.icons import icon as make_icon, icon_button, icon_label
from genetool.gui.theme import add_theme_hook, themed

logger = logging.getLogger(__name__)

ASSETS = Path(__file__).resolve().parent.parent / "assets"

# Each family names a colour token pair, so the six accents follow the theme
# instead of being written out here.
Family = Tuple[str, str, str, List[Tuple[str, str, str]]]

FAMILIES: List[Family] = [
    ("Sequence Analysis", "dna", "CAT_GREEN", [
        ("search", "Sequence Retrieval", "fetcher"),
        ("file", "Sequence Annotation", "workspace"),
        ("shuffle", "CDS and Translation", "tools"),
        ("arrows-h", "ORF Prediction", "tools"),
    ]),
    ("Genomics and Transcriptomics", "microscope", "CAT_TEAL", [
        ("align", "Transcript Extraction", "tools"),
        ("shuffle", "Splice Site Validation", "tools"),
        ("arrows-h", "Isoform Analysis", "tools"),
        ("library", "Genome Features", "tools"),
    ]),
    ("Proteomics", "sparkle", "CAT_PURPLE", [
        ("shuffle", "Protein Translation", "tools"),
        ("file", "Protein Annotation", "workspace"),
        ("chart", "Protein Properties", "workspace"),
        ("globe", "UniProt Integration", "fetcher"),
    ]),
    ("Comparative and Evolutionary", "tree", "CAT_AMBER", [
        ("align", "Multiple Alignment", "phylo"),
        ("tree", "Phylogenetic Tree", "phylo"),
        ("chart", "Evolutionary Analysis", "phylo"),
        ("target", "Similarity and Conservation", "phylo"),
    ]),
    ("Molecular Tools", "flask", "CAT_RED", [
        ("target", "Primer Design (Primer3)", "primer_design"),
        ("bolt", "In-Silico PCR", "primer_design"),
        ("check", "Primer Specificity", "specificity"),
        ("flask", "Cloning Designer", "cloning"),
    ]),
    ("Data and Resources", "library", "CAT_BLUE", [
        ("library", "Local Library", "library"),
        ("download", "Import and Export", "fetcher"),
        ("bulb", "Learn by Example", "learn"),
        ("settings", "NCBI Access and Settings", "settings"),
    ]),
]

# The chips under the search box: the tools people reach for first.
CHIPS: List[Tuple[str, str, str]] = [
    ("dna", "Sequence Analysis", "tools"),
    ("target", "Primer Design", "primer_design"),
    ("bolt", "In-Silico PCR", "primer_design"),
    ("align", "Alignment", "phylo"),
    ("tree", "Phylogenetics", "phylo"),
    ("bulb", "Learn by Example", "learn"),
]

# Query routing. First match wins, so the specific phrases come first.
ROUTES: List[Tuple[Tuple[str, ...], str]] = [
    (("learn", "example", "tutorial", "teach me"), "learn"),
    (("clone", "cloning", "vector", "plasmid", "ligat", "restriction"), "cloning"),
    (("specificity", "off-target", "off target", "screening", "panel"), "specificity"),
    (("primer", "pcr", "amplicon", "probe", "primer3"), "primer_design"),
    (("tree", "phylo", "upgma", "bootstrap", "likelihood", "distance matrix"), "phylo"),
    (("align", "msa", "clustal", "homolog"), "phylo"),
    (("translat", "orf", "exon", "intron", "splice", "codon", "cds", "isoform", "gff"), "tools"),
    (("fetch", "download", "ncbi", "uniprot", "accession", "refseq", "retrieve"), "fetcher"),
    (("librar", "saved", "stored", "my records"), "library"),
    (("setting", "api key", "config", "appearance", "theme", "e-mail", "email"), "settings"),
    (("task", "progress", "running", "cancel"), "tasks"),
]

# A bare accession goes straight to the fetcher.
ACCESSION_HINTS = ("nm_", "np_", "nc_", "ng_", "xm_", "xp_", "nr_", "gca_", "gcf_")


class _ToolRow(QFrame):
    """One clickable tool inside a family card."""

    clicked = Signal()

    def __init__(self, icon_name: str, label: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("homeToolRow")
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        themed(self, """
            QFrame#homeToolRow {{
                background: transparent;
                border: none;
                border-radius: 6px;
            }}
            QFrame#homeToolRow:hover {{ background: {HOVER_SAGE}; }}
        """)
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 4, 8, 4)
        row.setSpacing(10)

        glyph = QLabel()
        glyph.setPixmap(make_icon(icon_name).pixmap(17, 17))
        glyph.setFixedWidth(20)
        glyph.setStyleSheet("background: transparent;")
        row.addWidget(glyph)

        text = QLabel(label)
        themed(text, "color: {TEXT_PRIMARY}; background: transparent;")
        row.addWidget(text, 1)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class HomeScreen(QWidget):
    """The landing page."""

    navigate_to = Signal(str)
    project_opened = Signal(Path)

    def __init__(self, current_project_dir: Path, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.project_dir = current_project_dir
        self.setObjectName("homeScreen")
        self._build()

    # ---------------------------------------------------------------- build

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(26, 20, 26, 24)
        outer.setSpacing(16)
        outer.addWidget(self._hero())
        outer.addWidget(self._family_grid(), 1)
        outer.addWidget(self._footer())
        outer.addWidget(self._build_credit_line())

    def _hero(self) -> QWidget:
        hero = QFrame()
        hero.setObjectName("homeHero")
        themed(hero, """
            QFrame#homeHero {{
                background: {HERO_BG};
                border: 1px solid {HERO_BORDER};
                border-radius: 16px;
            }}
        """)
        col = QVBoxLayout(hero)
        col.setContentsMargins(24, 18, 24, 18)
        col.setSpacing(10)

        tag = QLabel("A BIOINFORMATICS WORKSTATION FOR SEQUENCE ANALYSIS,\n"
                     "GENOMICS, PROTEOMICS AND EVOLUTIONARY STUDIES")
        tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        f = tag.font()
        f.setPointSize(max(7, f.pointSize() - 1))
        f.setBold(True)
        tag.setFont(f)
        themed(tag, "color: {TEXT_SECONDARY}; background: transparent;")
        col.addWidget(tag)

        col.addWidget(self._lockup(), 0, Qt.AlignmentFlag.AlignHCenter)

        sub = QLabel("—  Bioinformatics Workstation  —")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sf = sub.font()
        sf.setBold(True)
        sub.setFont(sf)
        themed(sub, "color: {ACCENT_LIME}; background: transparent;")
        col.addWidget(sub)

        col.addSpacing(2)
        col.addWidget(self._search_bar())
        col.addWidget(self._chip_row())

        hint = QLabel("Retrieve sequences, derive transcripts and proteins, align, build trees, "
                      "design primers and plan clones — with a worked example behind every tool.")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        hf = hint.font()
        hf.setItalic(True)
        hint.setFont(hf)
        themed(hint, "color: {TEXT_SECONDARY}; background: transparent;")
        col.addWidget(hint)
        return hero

    def _lockup(self) -> QWidget:
        """The mark and the pixel wordmark, side by side."""
        box = QWidget()
        box.setStyleSheet("background: transparent;")
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(14)

        self._mark_label = QLabel()
        self._mark_label.setStyleSheet("background: transparent;")
        row.addWidget(self._mark_label, 0, Qt.AlignmentFlag.AlignVCenter)

        self._word_label = QLabel()
        self._word_label.setStyleSheet("background: transparent;")
        row.addWidget(self._word_label, 0, Qt.AlignmentFlag.AlignVCenter)

        self._refresh_lockup()
        # A stylesheet cannot swap a pixmap, so the lockup is redrawn by hand.
        add_theme_hook(self._refresh_lockup)
        return box

    def _refresh_lockup(self) -> None:
        dark = self._is_dark()
        mark_file = ASSETS / ("brand_mark_dark.png" if dark else "brand_mark.png")
        if mark_file.exists():
            # Nearest-neighbour keeps the pixel edges hard when scaling.
            self._mark_label.setPixmap(QPixmap(str(mark_file)).scaledToHeight(
                60, Qt.TransformationMode.FastTransformation))

        word_file = ASSETS / ("wordmark_dark.png" if dark else "wordmark_light.png")
        if word_file.exists():
            self._word_label.setPixmap(QPixmap(str(word_file)).scaledToHeight(
                40, Qt.TransformationMode.FastTransformation))
        else:
            self._word_label.setText("GeneTool")
            wf = self._word_label.font()
            wf.setPointSize(28)
            wf.setBold(True)
            self._word_label.setFont(wf)

    def _search_bar(self) -> QWidget:
        shell = QFrame()
        shell.setObjectName("homeSearchShell")
        shell.setMaximumWidth(880)
        themed(shell, """
            QFrame#homeSearchShell {{
                background: {SEARCH_BG};
                border: 2px solid {SEARCH_BORDER};
                border-radius: 22px;
            }}
        """)
        row = QHBoxLayout(shell)
        row.setContentsMargins(16, 5, 5, 5)
        row.setSpacing(10)

        glyph = QLabel()
        glyph.setPixmap(make_icon("search").pixmap(18, 18))
        glyph.setStyleSheet("background: transparent;")
        row.addWidget(glyph)

        self.txt_search = QLineEdit()
        self.txt_search.setObjectName("homeSearchField")
        self.txt_search.setPlaceholderText(
            "Enter a sequence, accession (e.g. NM_000546), gene or analysis query…")
        self.txt_search.setMinimumHeight(32)
        self.txt_search.returnPressed.connect(self._run_query)
        themed(self.txt_search, """
            QLineEdit#homeSearchField {{
                background: transparent;
                border: none;
                color: {TEXT_PRIMARY};
                font-size: {TEXT_MD};
            }}
        """)
        row.addWidget(self.txt_search, 1)

        # icon_button, not setIcon: it keeps the arrow in the button's own text
        # colour, which the stylesheet guarantees contrasts with the fill.
        self.btn_go = icon_button("", "arrow-right")
        self.btn_go.setObjectName("homeSearchGo")
        self.btn_go.setFixedSize(40, 32)
        self.btn_go.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_go.setToolTip("Run this query")
        self.btn_go.clicked.connect(self._run_query)
        themed(self.btn_go, """
            QPushButton#homeSearchGo {{
                background: {ACCENT_LIME};
                color: {ACCENT_LIME_TEXT};
                border: none;
                border-radius: 16px;
            }}
            QPushButton#homeSearchGo:hover {{ background: {ACCENT_LIME_HOVER}; }}
        """)
        row.addWidget(self.btn_go)

        wrap = QWidget()
        wrap.setStyleSheet("background: transparent;")
        wrow = QHBoxLayout(wrap)
        wrow.setContentsMargins(0, 0, 0, 0)
        wrow.addStretch()
        wrow.addWidget(shell, 1)
        wrow.addStretch()
        return wrap

    def _chip_row(self) -> QWidget:
        wrap = QWidget()
        wrap.setStyleSheet("background: transparent;")
        row = QHBoxLayout(wrap)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addStretch()
        for idx, (icon_name, label, target) in enumerate(CHIPS):
            btn = icon_button(label, icon_name)
            btn.setObjectName("homeChipActive" if idx == 0 else "homeChip")
            btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            btn.setMinimumHeight(32)
            themed(btn, """
                QPushButton#homeChip {{
                    background: {SURFACE_CARD};
                    color: {TEXT_PRIMARY};
                    border: 1px solid {BORDER_DEFAULT};
                    border-radius: 10px;
                    padding: 4px 11px;
                }}
                QPushButton#homeChip:hover {{
                    background: {CARD_HOVER_BG};
                    border-color: {BORDER_STRONG};
                }}
                QPushButton#homeChipActive {{
                    background: {ACCENT_LIME};
                    color: {ACCENT_LIME_TEXT};
                    border: 1px solid {ACCENT_LIME};
                    border-radius: 10px;
                    padding: 4px 11px;
                    font-weight: {WEIGHT_MEDIUM};
                }}
                QPushButton#homeChipActive:hover {{ background: {ACCENT_LIME_HOVER}; }}
            """)
            btn.clicked.connect(lambda _=False, t=target: self.navigate_to.emit(t))
            row.addWidget(btn)
        row.addStretch()
        return wrap

    def _family_grid(self) -> QWidget:
        wrap = QWidget()
        wrap.setStyleSheet("background: transparent;")
        grid = QGridLayout(wrap)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)
        for i, family in enumerate(FAMILIES):
            grid.addWidget(self._family_card(family), i // 3, i % 3)
        for c in range(3):
            grid.setColumnStretch(c, 1)
        return wrap

    def _family_card(self, family: Family) -> QWidget:
        title, icon_name, accent_token, rows = family

        card = QFrame()
        card.setObjectName("homeFamilyCard")
        card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        # Scoped to this object name: an unscoped QFrame rule would also paint
        # every QLabel inside, since QLabel is a QFrame. The token names are
        # left in the template so themed() can restyle on a theme change.
        themed(card,
               "QFrame#homeFamilyCard {{"
               " background: {" + accent_token + "_BG};"
               " border: 1px solid {" + accent_token + "};"
               " border-radius: 12px; }}")
        col = QVBoxLayout(card)
        col.setContentsMargins(12, 10, 12, 12)
        col.setSpacing(1)

        head = QHBoxLayout()
        head.setSpacing(9)
        head.addWidget(icon_label(icon_name, accent_token, 20))

        heading = QLabel(title)
        hf = heading.font()
        hf.setBold(True)
        heading.setFont(hf)
        themed(heading, "color: {" + accent_token + "}; background: transparent;")
        heading.setWordWrap(True)
        head.addWidget(heading, 1)
        col.addLayout(head)
        col.addSpacing(4)

        for row_icon, label, target in rows:
            row = _ToolRow(row_icon, label)
            row.clicked.connect(lambda t=target: self.navigate_to.emit(t))
            col.addWidget(row)
        return card

    def _footer(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("homeFooter")
        themed(bar, """
            QFrame#homeFooter {{
                background: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 12px;
            }}
        """)
        row = QHBoxLayout(bar)
        row.setContentsMargins(14, 9, 14, 9)
        row.setSpacing(12)

        self.lbl_active_proj = QLabel()
        self.lbl_active_proj.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        themed(self.lbl_active_proj, "color: {TEXT_SECONDARY}; background: transparent;")
        row.addWidget(self.lbl_active_proj, 1)

        for label, icon_name, slot in (
            ("Open Project…", "folder", self._open_bundle),
            ("New Project…", "file", self._create_new_project),
            ("About && Credits", "info", self._open_about_dialog),
        ):
            btn = icon_button(label, icon_name)
            btn.setObjectName("secondaryBtn")
            btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            btn.clicked.connect(slot)
            row.addWidget(btn)

        self.update_project_display(self.project_dir)
        return bar

    def _build_credit_line(self) -> QLabel:
        """Names the open source projects GeneTool stands on, in the open."""
        from genetool.credits import summary_line

        lbl = QLabel(summary_line() + ".  Full licences under About & Credits.")
        lbl.setObjectName("homeCreditLine")
        lbl.setWordWrap(True)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        themed(lbl, "color: {TEXT_MUTED}; background: transparent;")
        return lbl

    # ------------------------------------------------------------- behaviour

    @staticmethod
    def _is_dark() -> bool:
        from genetool.gui.theme import active_theme
        return active_theme() == "dark"

    def _run_query(self) -> None:
        """Send the query to whichever tool answers it."""
        raw = self.txt_search.text().strip()
        if not raw:
            return
        query = raw.lower()

        if any(h in query for h in ACCESSION_HINTS) or self._looks_like_sequence(raw):
            self._hand_off_to_fetcher(raw)
            self.navigate_to.emit("fetcher")
            return

        for words, target in ROUTES:
            if any(w in query for w in words):
                self.navigate_to.emit(target)
                return
        # Nothing matched: the workspace is the general-purpose view.
        self.navigate_to.emit("workspace")

    @staticmethod
    def _looks_like_sequence(text: str) -> bool:
        letters = [c for c in text.upper() if not c.isspace()]
        if len(letters) < 12:
            return False
        return all(c in "ACGTUNRYKMSWBDHV" for c in letters)

    def _hand_off_to_fetcher(self, raw: str) -> None:
        """Put the query into the fetcher's accession box, when reachable."""
        fetcher = getattr(self.window(), "view_fetcher", None)
        box = getattr(fetcher, "txt_accessions", None)
        if box is not None:
            box.setPlainText(raw)
            self.txt_search.clear()

    def _open_about_dialog(self) -> None:
        from genetool.gui.dialogs.about_dialog import AboutCreditsDialog
        AboutCreditsDialog(self).exec()

    def _create_new_project(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Directory for New Project")
        if folder:
            self.project_opened.emit(Path(folder))

    def _open_bundle(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Open GeneTool Project Bundle", "", "GeneTool Project (*.gtproj)")
        if file_path:
            self.project_opened.emit(Path(file_path))

    def update_project_display(self, project_path: Path) -> None:
        self.project_dir = project_path
        self.lbl_active_proj.setText(f"Project: {project_path.name}  ·  {project_path}")
