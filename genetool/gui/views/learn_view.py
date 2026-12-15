"""Learn by Example: downloads GeneTool's examples from GitHub and opens them in their tools."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from genetool.gui.icons import icon, icon_button
from genetool.gui.layout_utils import scrollable
from genetool.gui.theme import themed
from genetool.services.examples_service import (
    DEFAULT_BASE_URL,
    Example,
    ExamplesCatalog,
    ExamplesError,
    download_examples,
    examples_root,
    install_from_folder,
    load_local_catalog,
)

log = logging.getLogger(__name__)

SETTINGS_BASE_URL = "examples/base_url"

#: Order and names of the tools in the list.
TOOL_ORDER = [
    ("fetcher", "Sequence Fetcher"),
    ("library", "Local Library"),
    ("workspace", "Alignment & Workspace"),
    ("tools", "Transcript & Protein"),
    ("phylo", "Phylogenetic Trees"),
    ("primer_design", "Primer Design & PCR"),
    ("specificity", "Primer Specificity"),
    ("cloning", "Cloning Designer"),
]
TOOL_NAMES = dict(TOOL_ORDER)


def examples_base_url() -> str:
    from genetool.storage.settings import get_setting

    url = get_setting(SETTINGS_BASE_URL, DEFAULT_BASE_URL, str)
    return (url or DEFAULT_BASE_URL).strip()


class _DownloadWorker(QThread):
    progress = Signal(float, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, base_url: str):
        super().__init__()
        self.base_url = base_url
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            cat = download_examples(
                self.base_url,
                progress=lambda p, m: self.progress.emit(p, m),
                is_cancelled=lambda: self._cancel,
            )
            self.done.emit(cat)
        except ExamplesError as e:
            self.failed.emit(str(e))
        except Exception as e:  # network stacks raise many types; show them plainly
            log.exception("Examples download failed")
            self.failed.emit(f"The download failed: {e}")


def _label(text: str, style: str, wrap: bool = True) -> QLabel:
    lbl = QLabel(text)
    lbl.setWordWrap(wrap)
    lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    themed(lbl, style)
    return lbl


class LearnView(QWidget):
    """The Learn page. ``open_example`` is set by the main window to apply an example."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.catalog: Optional[ExamplesCatalog] = None
        self.current: Optional[Example] = None
        self.open_example: Optional[Callable[[Example], None]] = None
        self._worker: Optional[_DownloadWorker] = None
        self._build()
        self.reload_local()

    # ------------------------------------------------------------------ layout

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 20, 28, 20)
        root.setSpacing(14)

        hdr = QHBoxLayout()
        hdr.setSpacing(14)
        badge = QLabel()
        badge.setPixmap(icon("bulb", role="brand").pixmap(16, 16))
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        themed(badge, "background-color: {MINT_SOFT}; border-radius: 10px; min-width: 26px; max-width: 26px; min-height: 26px; max-height: 26px;")
        hdr.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(_label("Learn by Example", "font-size: {TEXT_XL}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; letter-spacing: -0.5px;", wrap=False))
        titles.addWidget(_label(
            "Small real datasets for every tool. Pick one, press Open, and GeneTool fills in the inputs; you press Run.",
            "color: {TEXT_SECONDARY}; font-size: {TEXT_BASE};"))
        hdr.addLayout(titles, 1)
        root.addLayout(hdr)

        # Status card: what is installed and how to get or refresh it.
        self.status_card = QFrame()
        self.status_card.setObjectName("learnStatus")
        themed(self.status_card, """
            QFrame#learnStatus {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 10px;
            }}
        """)
        sc = QVBoxLayout(self.status_card)
        sc.setContentsMargins(18, 14, 18, 14)
        sc.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(10)
        self.lbl_status = _label("", "font-size: {TEXT_BASE}; color: {TEXT_PRIMARY};")
        top.addWidget(self.lbl_status, 1)
        self.btn_download = icon_button("Download examples", "download")
        self.btn_download.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_download.clicked.connect(self.start_download)
        top.addWidget(self.btn_download, 0, Qt.AlignmentFlag.AlignVCenter)
        self.btn_folder = icon_button("Install from folder…", "folder")
        self.btn_folder.setObjectName("secondaryBtn")
        self.btn_folder.setToolTip("Offline: install from a copy of the examples folder (from the GeneTool repository).")
        self.btn_folder.clicked.connect(self._on_install_from_folder)
        top.addWidget(self.btn_folder, 0, Qt.AlignmentFlag.AlignVCenter)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setObjectName("secondaryBtn")
        self.btn_cancel.clicked.connect(self._on_cancel)
        self.btn_cancel.hide()
        top.addWidget(self.btn_cancel, 0, Qt.AlignmentFlag.AlignVCenter)
        sc.addLayout(top)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        self.progress.hide()
        sc.addWidget(self.progress)
        self.lbl_source = _label("", "font-size: {TEXT_XS}; color: {TEXT_MUTED};")
        sc.addWidget(self.lbl_source)
        root.addWidget(self.status_card)

        # Body: example list | details.
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setHandleWidth(10)
        split.setChildrenCollapsible(False)

        left = QFrame()
        left.setObjectName("learnList")
        themed(left, "QFrame#learnList {{ background-color: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 10px; }}")
        ll = QVBoxLayout(left)
        ll.setContentsMargins(14, 14, 14, 14)
        ll.setSpacing(10)
        frow = QHBoxLayout()
        frow.addWidget(_label("Show:", "color: {TEXT_SECONDARY}; font-size: {TEXT_SM};", wrap=False))
        self.combo_tool = QComboBox()
        self.combo_tool.addItem("All tools", "")
        for key, name in TOOL_ORDER:
            self.combo_tool.addItem(name, key)
        self.combo_tool.currentIndexChanged.connect(self._fill_tree)
        frow.addWidget(self.combo_tool, 1)
        ll.addLayout(frow)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(14)
        self.tree.setUniformRowHeights(False)
        self.tree.itemSelectionChanged.connect(self._on_pick)
        self.tree.itemDoubleClicked.connect(lambda *_: self._on_open())
        ll.addWidget(self.tree, 1)
        left.setMinimumWidth(320)
        split.addWidget(left)

        self.detail = QWidget()
        dl = QVBoxLayout(self.detail)
        dl.setContentsMargins(24, 20, 24, 20)
        dl.setSpacing(12)
        self.lbl_title = _label("", "font-size: {TEXT_LG}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        dl.addWidget(self.lbl_title)
        self.lbl_meta = _label("", "font-size: {TEXT_SM}; color: {TEXT_BRAND}; font-weight: {WEIGHT_MEDIUM};")
        dl.addWidget(self.lbl_meta)
        self.lbl_summary = _label("", "font-size: {TEXT_BASE}; color: {TEXT_PRIMARY};")
        dl.addWidget(self.lbl_summary)
        self.lbl_learn_h = _label("What you will learn", "font-size: {TEXT_SM}; font-weight: {WEIGHT_STRONG}; color: {TEXT_SECONDARY}; margin-top: {SPACE_2};")
        dl.addWidget(self.lbl_learn_h)
        self.lbl_learn = _label("", "font-size: {TEXT_BASE}; color: {TEXT_PRIMARY};")
        self.lbl_learn.setTextFormat(Qt.TextFormat.RichText)
        dl.addWidget(self.lbl_learn)
        self.lbl_steps_h = _label("Steps", "font-size: {TEXT_SM}; font-weight: {WEIGHT_STRONG}; color: {TEXT_SECONDARY}; margin-top: {SPACE_2};")
        dl.addWidget(self.lbl_steps_h)
        self.lbl_steps = _label("", "font-size: {TEXT_BASE}; color: {TEXT_PRIMARY};")
        self.lbl_steps.setTextFormat(Qt.TextFormat.RichText)
        dl.addWidget(self.lbl_steps)
        self.lbl_data = _label("", "font-size: {TEXT_XS}; color: {TEXT_MUTED}; margin-top: {SPACE_2};")
        dl.addWidget(self.lbl_data)
        brow = QHBoxLayout()
        self.btn_open = icon_button("Open in tool", "play")
        self.btn_open.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_open.setMinimumHeight(40)
        self.btn_open.clicked.connect(self._on_open)
        brow.addWidget(self.btn_open)
        brow.addStretch()
        dl.addLayout(brow)
        dl.addStretch()

        right = QFrame()
        right.setObjectName("learnDetail")
        themed(right, "QFrame#learnDetail {{ background-color: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 10px; }}")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(scrollable(self.detail, object_name="learnDetailScroll"))
        split.addWidget(right)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        split.setSizes([420, 680])
        split.setMinimumHeight(460)
        root.addWidget(split, 1)

        self._show_detail(None)

    # ------------------------------------------------------------------ state

    def reload_local(self) -> None:
        self.catalog = load_local_catalog()
        self._update_status()
        self._fill_tree()

    def _update_status(self, busy: bool = False) -> None:
        url = examples_base_url()
        self.lbl_source.setText(f"Source: {url}  •  Saved in {examples_root()}")
        if busy:
            return
        if self.catalog:
            n = len(self.catalog.examples)
            self.lbl_status.setText(
                f"<b>{n} examples installed</b> (set {self.catalog.version}). "
                "Download again any time to get new or updated examples.")
            self.btn_download.setText("Check for updates")
        else:
            self.lbl_status.setText(
                "<b>Examples are not downloaded yet.</b> They are kept on GitHub so the installer stays small. "
                "Connect to the internet and press Download examples (about 200 KB).")
            self.btn_download.setText("Download examples")
        self.lbl_status.setTextFormat(Qt.TextFormat.RichText)

    def _fill_tree(self) -> None:
        keep = self.current.id if self.current else None
        self.tree.blockSignals(True)
        self.tree.clear()
        only = self.combo_tool.currentData() or ""
        first_item = None
        if self.catalog:
            for key, name in TOOL_ORDER:
                if only and key != only:
                    continue
                exs = self.catalog.for_tool(key)
                if not exs:
                    continue
                grp = QTreeWidgetItem([f"{name}  ({len(exs)})"])
                grp.setFlags(Qt.ItemFlag.ItemIsEnabled)
                f = grp.font(0)
                f.setBold(True)
                grp.setFont(0, f)
                self.tree.addTopLevelItem(grp)
                for ex in exs:
                    it = QTreeWidgetItem([ex.title])
                    it.setData(0, Qt.ItemDataRole.UserRole, ex.id)
                    it.setToolTip(0, ex.summary)
                    grp.addChild(it)
                    if first_item is None or ex.id == keep:
                        first_item = it
                grp.setExpanded(True)
        self.tree.blockSignals(False)
        if first_item is not None:
            self.tree.setCurrentItem(first_item)
        else:
            self._show_detail(None)

    def show_tool(self, tool: str) -> None:
        """Filters the list to one tool (used by the top-bar Examples button)."""
        idx = self.combo_tool.findData(tool if tool in TOOL_NAMES else "")
        self.combo_tool.setCurrentIndex(max(0, idx))

    def _on_pick(self) -> None:
        items = self.tree.selectedItems()
        ex_id = items[0].data(0, Qt.ItemDataRole.UserRole) if items else None
        self._show_detail(self.catalog.by_id(ex_id) if (self.catalog and ex_id) else None)

    def _show_detail(self, ex: Optional[Example]) -> None:
        self.current = ex
        widgets = (self.lbl_meta, self.lbl_summary, self.lbl_learn_h, self.lbl_learn,
                   self.lbl_steps_h, self.lbl_steps, self.lbl_data, self.btn_open)
        if ex is None:
            self.lbl_title.setText("No example selected" if self.catalog else "Get the examples first")
            for w in widgets:
                w.setVisible(False)
            self.lbl_summary.setVisible(True)
            self.lbl_summary.setText(
                "Choose an example on the left." if self.catalog else
                "Press Download examples above. Each example opens the right tool with real data filled in, "
                "and lists the steps to follow.")
            return
        for w in widgets:
            w.setVisible(True)
        self.lbl_title.setText(ex.title)
        bits = [ex.tool_label, ex.level, f"about {ex.minutes} min"]
        if ex.needs_internet:
            bits.append("needs internet")
        self.lbl_meta.setText("  •  ".join(bits))
        self.lbl_summary.setText(ex.summary)
        esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.lbl_learn.setText("".join(f"<p style='margin:0 0 6px 0'>•&nbsp; {esc(x)}</p>" for x in ex.learn))
        self.lbl_steps.setText("".join(
            f"<p style='margin:0 0 8px 0'><b>{i}.</b>&nbsp; {esc(s)}</p>" for i, s in enumerate(ex.steps, 1)))
        self.lbl_learn_h.setVisible(bool(ex.learn))
        self.lbl_learn.setVisible(bool(ex.learn))
        self.lbl_data.setText(f"Data: {ex.source}" if ex.source else "")
        self.lbl_data.setVisible(bool(ex.source))
        self.btn_open.setText(f"Open in {ex.tool_label}")

    # ------------------------------------------------------------------ actions

    def _on_open(self) -> None:
        if self.current is None or self.open_example is None:
            return
        self.open_example(self.current)

    def start_download(self) -> None:
        if self._worker is not None:
            return
        self._worker = _DownloadWorker(examples_base_url())
        self._worker.progress.connect(self._on_progress)
        self._worker.done.connect(self._on_done)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(self._on_worker_finished)
        self.btn_download.setEnabled(False)
        self.btn_folder.setEnabled(False)
        self.btn_cancel.show()
        self.progress.setValue(0)
        self.progress.show()
        self.lbl_status.setText("Connecting to GitHub…")
        self._update_status(busy=True)
        self._worker.start()

    def _on_progress(self, pct: float, msg: str) -> None:
        self.progress.setValue(int(pct))
        self.lbl_status.setText(msg)

    def _on_done(self, cat: ExamplesCatalog) -> None:
        self.catalog = cat
        self._update_status()
        self._fill_tree()

    def _on_failed(self, msg: str) -> None:
        self._update_status()
        QMessageBox.warning(self, "Examples not downloaded", msg)

    def _on_worker_finished(self) -> None:
        self._worker = None
        self.btn_download.setEnabled(True)
        self.btn_folder.setEnabled(True)
        self.btn_cancel.hide()
        self.progress.hide()

    def _on_cancel(self) -> None:
        if self._worker is not None:
            self._worker.cancel()

    def _on_install_from_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Select the examples folder (it contains manifest.json)")
        if not d:
            return
        try:
            self.catalog = install_from_folder(Path(d))
        except (ExamplesError, OSError, ValueError) as e:
            QMessageBox.warning(self, "Examples not installed", str(e))
            return
        self._update_status()
        self._fill_tree()
