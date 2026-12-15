"""Main Workstation Window for GeneTool."""

from __future__ import annotations
from pathlib import Path
from typing import Optional
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)
from genetool import __version__
from genetool.gui.icons import icon, icon_button
from genetool.gui.layout_utils import compact_combos, scrollable
from genetool.gui.theme import DARK_STYLE, LIGHT_STYLE
from genetool.gui.views.fetcher_view import FetcherView
from genetool.gui.views.home_view import HomeScreen
from genetool.gui.views.learn_view import LearnView
from genetool.gui.views.library_view import LibraryView
from genetool.gui.views.primer_design_view import PrimerDesignView
from genetool.gui.views.settings_view import SettingsView
from genetool.gui.views.specificity_view import SpecificityView
from genetool.gui.views.tasks_view import TasksView
from genetool.gui.views.tools_view import ToolsView
from genetool.gui.views.workspace_view import WorkspaceView
from genetool.services.fetch_pipeline import FetchPipeline
from genetool.services.library_service import LibraryService
from genetool.services.task_manager import AppTaskManager, TaskProgress
from genetool.storage.library import LibraryManager
from genetool.storage.paths import get_default_projects_dir
from genetool.storage.project import Project
from genetool.storage.settings import (
    get_setting,
    load_window_geometry,
    save_window_geometry,
    set_setting,
)


class MainWindow(QMainWindow):
    """Primary application workstation window."""

    def __init__(self, project_path: Optional[Path] = None):
        super().__init__()
        self.setWindowTitle("GeneTool Workstation — Sequence Fetcher & Local Derivation")
        self.setMinimumSize(1366, 768)

        # Set official window icon
        icon_path = Path(__file__).parent / "assets" / "icon.png"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        # Initialize Project & Library
        proj_dir = project_path or (get_default_projects_dir() / "DefaultProject")
        self.project = Project(proj_dir)
        self.library = LibraryManager()
        LibraryService().initialize(self.library)
        self._task_manager = AppTaskManager()
        self._task_manager.task_progress.connect(self._on_task_progress)
        self._task_manager.task_finished.connect(self._on_task_finished)
        self.fetch_pipeline = FetchPipeline(self.project, self.library)

        self._init_ui()
        saved_theme = str(get_setting("ui/theme", "light"))
        self._apply_theme(saved_theme, persist=False)
        saved_geom = load_window_geometry()
        if saved_geom is not None:
            self.restoreGeometry(saved_geom)
        self._on_settings_changed()

    def _init_ui(self) -> None:
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Top Non-Modal Alert Banner (for scientific warnings)
        self.alert_frame = QWidget()
        self.alert_frame.setObjectName("alertBanner")
        alert_layout = QHBoxLayout(self.alert_frame)
        alert_layout.setContentsMargins(15, 4, 15, 4)

        self.lbl_alert_text = QLabel("<b>Notice:</b> Offline mode enabled. All remote downloads are disabled.")
        alert_layout.addWidget(self.lbl_alert_text)
        alert_layout.addStretch()

        btn_dismiss_alert = icon_button("", "close")
        btn_dismiss_alert.clicked.connect(lambda: self.alert_frame.hide())
        alert_layout.addWidget(btn_dismiss_alert)

        self.alert_frame.hide()  # Hidden by default
        main_layout.addWidget(self.alert_frame)

        # Body: Navigation Header + Stacked Screens
        body_layout = QHBoxLayout()
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        # Left Navigation Sidebar inside ScrollArea to prevent clipping on any display size
        sidebar_scroll = QScrollArea()
        sidebar_scroll.setObjectName("sidebarScroll")
        sidebar_scroll.setWidgetResizable(True)
        sidebar_scroll.setFixedWidth(240)
        sidebar_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sidebar_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        sidebar_scroll.setFrameShape(QFrame.Shape.NoFrame)

        sidebar = QWidget()
        sidebar.setObjectName("sidebarContainer")
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(12, 14, 12, 12)
        side_layout.setSpacing(2)

        # Brand header with official DNA-leaf icon
        brand_box = QVBoxLayout()
        brand_box.setSpacing(6)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)

        lbl_logo_icon = QLabel()
        icon_img = Path(__file__).parent / "assets" / "icon_64.png"
        if not icon_img.exists():
            icon_img = Path(__file__).parent / "assets" / "icon.png"
        if icon_img.exists():
            pix = QPixmap(str(icon_img)).scaled(32, 32, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            lbl_logo_icon.setPixmap(pix)
            lbl_logo_icon.setFixedSize(32, 32)
            brand_row.addWidget(lbl_logo_icon)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        lbl_logo = QLabel("GeneTool")
        lbl_logo.setObjectName("brandTitle")

        lbl_sub = QLabel("BIOINFORMATICS WORKSTATION")
        lbl_sub.setObjectName("brandSubtitle")
        title_col.addWidget(lbl_logo)
        title_col.addWidget(lbl_sub)
        brand_row.addLayout(title_col)
        brand_row.addStretch()
        brand_box.addLayout(brand_row)

        side_layout.addLayout(brand_box)
        side_layout.addSpacing(10)

        # Nav items categorized matching reference design
        self.nav_btns = {}

        nav_groups = [
            ("WORKFLOW", [
                ("home", "home", "Home"),
                ("learn", "bulb", "Learn by Example"),
                ("fetcher", "download", "Sequence Fetcher"),
                ("library", "library", "Local Library"),
            ]),
            ("ANALYSIS", [
                ("tools", "dna", "Transcript && Protein"),
                ("workspace", "align", "Alignment && Workspace"),
                ("phylo", "tree", "Phylogenetic Trees"),
                ("primer_design", "microscope", "Primer Design && PCR"),
                ("specificity", "target", "Primer Specificity"),
                ("cloning", "flask", "Cloning Designer"),
            ]),
            ("SYSTEM", [
                ("tasks", "bolt", "Task Manager"),
                ("settings", "settings", "Settings"),
            ])
        ]

        for group_title, items in nav_groups:
            lbl_grp = QLabel(group_title)
            lbl_grp.setObjectName("navSectionHeader")
            side_layout.addWidget(lbl_grp)

            for key, icon_name, label in items:
                # The rail is dark in both themes, so its icons are tinted for it.
                b = icon_button(label, icon_name, role="on-dark", icon_size=17)
                b.setProperty("class", "navBtn")
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.clicked.connect(lambda checked=False, k=key: self.navigate_to(k))
                self.nav_btns[key] = b
                side_layout.addWidget(b)

            side_layout.addSpacing(4)

        side_layout.addStretch()

        # Bottom System Info Box
        bottom_box = QFrame()
        bottom_box.setObjectName("sidebarBottomBox")
        bot_layout = QVBoxLayout(bottom_box)
        bot_layout.setContentsMargins(6, 6, 6, 6)
        bot_layout.setSpacing(4)

        # Status indicator pill in sidebar
        self.lbl_offline_badge = QLabel("● Local DB Connected")
        self.lbl_offline_badge.setObjectName("sidebarBadge")
        self.lbl_offline_badge.setProperty("state", "online")
        self.lbl_offline_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bot_layout.addWidget(self.lbl_offline_badge)

        self.lbl_side_proj = QLabel(f"{self.project.project_dir.name}")
        self.lbl_side_proj.setObjectName("sidebarProject")
        self.lbl_side_proj.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bot_layout.addWidget(self.lbl_side_proj)

        lbl_mem = QLabel(f"GeneTool v{__version__} • 64-bit")
        lbl_mem.setObjectName("sidebarVersion")
        lbl_mem.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bot_layout.addWidget(lbl_mem)

        btn_about = icon_button("About && Credits", "info")
        btn_about.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_about.setObjectName("aboutBtn")
        btn_about.clicked.connect(self._on_open_about_dialog)
        bot_layout.addWidget(btn_about)

        side_layout.addWidget(bottom_box)

        sidebar_scroll.setWidget(sidebar)
        body_layout.addWidget(sidebar_scroll)

        # Content Area with Top Global Search Bar
        content_container = QWidget()
        content_layout = QVBoxLayout(content_container)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        # Top Bar (Global Search + Settings + Help)
        top_bar = QFrame()
        top_bar.setObjectName("topGlobalBar")
        top_bar_layout = QHBoxLayout(top_bar)
        top_bar_layout.setContentsMargins(20, 6, 20, 6)
        top_bar_layout.setSpacing(12)

        self.txt_global_search = QLineEdit()
        self.txt_global_search.setPlaceholderText("Search sequences, tools, or help...")
        self.txt_global_search.addAction(
            icon("search", role="muted"), QLineEdit.ActionPosition.LeadingPosition
        )
        self.txt_global_search.setMinimumWidth(320)
        self.txt_global_search.setMaximumWidth(460)
        self.txt_global_search.setMinimumHeight(32)
        self.txt_global_search.setObjectName("globalSearch")
        self.txt_global_search.returnPressed.connect(self._on_global_search)
        top_bar_layout.addWidget(self.txt_global_search)
        top_bar_layout.addStretch()

        # Examples for whichever tool is open; on other pages, all of them.
        self.btn_top_examples = icon_button("Examples", "bulb")
        self.btn_top_examples.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_top_examples.setProperty("class", "topBarBtn")
        self.btn_top_examples.setToolTip("Worked examples with real data")
        self.btn_top_examples.clicked.connect(self._on_top_examples)
        top_bar_layout.addWidget(self.btn_top_examples)

        btn_top_settings = icon_button("Settings", "settings")
        btn_top_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_top_settings.setProperty("class", "topBarBtn")
        btn_top_settings.clicked.connect(lambda: self.navigate_to("settings"))
        top_bar_layout.addWidget(btn_top_settings)

        btn_top_help = QPushButton("?  Help")
        btn_top_help.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_top_help.setProperty("class", "topBarBtn")
        btn_top_help.clicked.connect(self._on_open_about_dialog)
        top_bar_layout.addWidget(btn_top_help)

        content_layout.addWidget(top_bar)

        # Stacked Views (Right)
        self.stack = QStackedWidget()

        self.view_home = HomeScreen(self.project.project_dir)
        self.view_home.navigate_to.connect(self.navigate_to)
        self.view_home.project_opened.connect(self._on_project_opened)

        self.view_fetcher = FetcherView(self.project, self.fetch_pipeline)
        self.view_fetcher.send_to_workspace.connect(self._on_open_in_workspace)
        self.view_fetcher.send_to_library.connect(lambda: self.navigate_to("library"))

        self.view_library = LibraryView(self.library)
        self.view_library.open_in_workspace.connect(self._on_open_in_workspace)
        self.view_library.send_to_tools.connect(lambda rid: (self.navigate_to("tools"), self._on_send_to_tools(rid, "")))
        self.view_library.send_to_phylo.connect(lambda rid: (self.navigate_to("phylo"), self._on_send_to_phylo(rid)))

        self.view_workspace = WorkspaceView(self.project)
        self.view_workspace.send_to_tools.connect(self._on_send_to_tools)
        self.view_tools = ToolsView(self.project)
        from genetool.gui.views.phylo_view import PhyloView
        self.view_phylo = PhyloView(self.project)
        self.view_primer_design = PrimerDesignView(self.project.project_dir)
        self.view_specificity = SpecificityView(self.project.project_dir)
        self.view_tasks = TasksView(self.project, self._task_manager)
        self.view_settings = SettingsView(on_theme_changed=self._apply_theme)
        self.view_settings.settings_changed.connect(self._on_settings_changed)

        from genetool.gui.views.cloning_view import CloningDesignerView
        self.view_cloning = CloningDesignerView(self.project)

        self.view_learn = LearnView()
        self.view_learn.open_example = self._open_example

        # Long combo items no longer dictate column widths (see compact_combos).
        for _view in (self.view_learn, self.view_home, self.view_fetcher, self.view_library, self.view_tools,
                      self.view_workspace, self.view_phylo, self.view_primer_design,
                      self.view_specificity, self.view_cloning, self.view_tasks, self.view_settings):
            compact_combos(_view)
        self.stack.addWidget(scrollable(self.view_home, object_name="pageScroll"))          # 0
        self.stack.addWidget(scrollable(self.view_fetcher, object_name="pageScroll"))       # 1
        self.stack.addWidget(scrollable(self.view_library, object_name="pageScroll"))       # 2
        self.stack.addWidget(scrollable(self.view_workspace, object_name="pageScroll"))     # 3
        self.stack.addWidget(scrollable(self.view_tools, object_name="pageScroll"))         # 4
        self.stack.addWidget(scrollable(self.view_phylo, object_name="pageScroll"))         # 5
        self.stack.addWidget(scrollable(self.view_primer_design, object_name="pageScroll")) # 6
        self.stack.addWidget(scrollable(self.view_specificity, object_name="pageScroll"))   # 7
        self.stack.addWidget(scrollable(self.view_tasks, object_name="pageScroll"))         # 8
        self.stack.addWidget(scrollable(self.view_settings, object_name="pageScroll"))      # 9
        self.stack.addWidget(scrollable(self.view_cloning, object_name="pageScroll"))       # 10
        self.stack.addWidget(scrollable(self.view_learn, object_name="pageScroll"))         # 11

        # A page taller than the window used to be crushed: Qt shrank its
        # rows below their minimum height until they drew on top of each
        # other. Each page now keeps its natural height and scrolls instead.
        content_layout.addWidget(self.stack)
        body_layout.addWidget(content_container)
        main_layout.addLayout(body_layout)

        # Status Bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.lbl_status_proj = QLabel(f"Project: {self.project.project_dir.name}")
        self.lbl_status_tasks = QLabel("Tasks: 0 running")
        self.lbl_status_tasks.setObjectName("statusTasks")
        self.lbl_status_offline = QLabel("Mode: Online")
        self.status_bar.addWidget(self.lbl_status_proj)
        self.status_bar.addPermanentWidget(self.lbl_status_tasks)
        self.status_bar.addPermanentWidget(self.lbl_status_offline)

        self.navigate_to("home")

    def navigate_to(self, target: str) -> None:
        index_map = {
            "home": 0,
            "fetcher": 1,
            "library": 2,
            "workspace": 3,
            "tools": 4,
            "phylo": 5,
            "primer_design": 6,
            "specificity": 7,
            "tasks": 8,
            "settings": 9,
            "cloning": 10,
            "learn": 11,
        }
        idx = index_map.get(target, 0)
        self.stack.setCurrentIndex(idx)
        self._current_page = target if target in index_map else "home"
        if hasattr(self, "btn_top_examples"):
            from genetool.gui.views.learn_view import TOOL_NAMES
            name = TOOL_NAMES.get(self._current_page)
            self.btn_top_examples.setToolTip(
                f"Worked examples for {name}" if name else "Worked examples with real data")

        # Update button styles
        for k, btn in self.nav_btns.items():
            if k == target:
                btn.setObjectName("activeNav")
            else:
                btn.setObjectName("")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        # Refresh target views if needed
        if target == "workspace":
            self.view_workspace.reload_record_list()
        elif target == "tools":
            self.view_tools.reload_sequences()
        elif target == "phylo":
            self.view_phylo.reload_sequences()
        elif target == "library":
            self.view_library.refresh_table()
        elif target == "tasks":
            self.view_tasks.refresh_tasks()

    def _on_global_search(self) -> None:
        query = self.txt_global_search.text().strip().lower()
        if not query:
            return
        # Route keywords to views
        if any(w in query for w in ("fetch", "download", "ncbi", "ensembl", "uniprot")):
            self.navigate_to("fetcher")
        elif any(w in query for w in ("tool", "transcript", "splice", "cds", "orf", "translate")):
            self.navigate_to("tools")
        elif any(w in query for w in ("phylo", "tree", "align", "msa", "distance")):
            self.navigate_to("phylo")
        elif any(w in query for w in ("workspace", "editor", "dna", "rna", "complement")):
            self.navigate_to("workspace")
        elif any(w in query for w in ("cloning", "plasmid", "vector", "restriction", "gibson")):
            self.navigate_to("cloning")
        elif any(w in query for w in ("primer3", "design primer", "probe", "amplicon", "pcr")):
            self.navigate_to("primer_design")
        elif any(w in query for w in ("primer", "specificity", "in-silico", "off-target", "screening")):
            self.navigate_to("specificity")
        elif any(w in query for w in ("task", "progress", "job")):
            self.navigate_to("tasks")
        elif any(w in query for w in ("setting", "theme", "config")):
            self.navigate_to("settings")
        else:
            # Default to Local Library and populate search query
            self.navigate_to("library")
            self.view_library.txt_search.setText(query)

    def show_alert(self, message: str) -> None:
        self.lbl_alert_text.setText(f"<b>Warning:</b> {message}")
        self.alert_frame.show()

    def closeEvent(self, event) -> None:
        save_window_geometry(self.saveGeometry())
        super().closeEvent(event)

    def _apply_theme(self, theme_name: str, persist: bool = True) -> None:
        app = QApplication.instance()
        if not app:
            return
        normalized = "dark" if theme_name.lower() == "dark" else "light"
        if persist:
            set_setting("ui/theme", normalized)

        from genetool.gui.theme import (
            create_dark_palette,
            create_light_palette,
            set_active_theme,
        )

        # Switch the active token set first so every themed() widget restyles,
        # then apply the matching global sheet and palette.
        set_active_theme(normalized)
        if normalized == "dark":
            app.setPalette(create_dark_palette())
            app.setStyleSheet(DARK_STYLE)
        else:
            app.setPalette(create_light_palette())
            app.setStyleSheet(LIGHT_STYLE)

    def _set_badge_state(self, state: str) -> None:
        """Switches the sidebar badge between online/offline styling via QSS property."""
        self.lbl_offline_badge.setProperty("state", state)
        self.lbl_offline_badge.style().unpolish(self.lbl_offline_badge)
        self.lbl_offline_badge.style().polish(self.lbl_offline_badge)

    def _on_settings_changed(self) -> None:
        offline = self.view_settings.chk_offline.isChecked()
        self.fetch_pipeline.set_offline_mode(offline)
        if offline:
            self.lbl_offline_badge.setText("● OFFLINE MODE")
            self._set_badge_state("offline")
            self.lbl_status_offline.setText("Mode: Offline (Local Only)")
            self.show_alert("Strict offline mode active. Remote network downloads are disabled.")
        else:
            self.lbl_offline_badge.setText("● ONLINE")
            self._set_badge_state("online")
            self.lbl_status_offline.setText("Mode: Online")
            self.alert_frame.hide()

    def _on_task_progress(self, progress: TaskProgress) -> None:
        running = len(self._task_manager.get_running())
        self.lbl_status_tasks.setText(f"Tasks: {running} running")

    def _on_task_finished(self, progress: TaskProgress) -> None:
        running = len(self._task_manager.get_running())
        self.lbl_status_tasks.setText(f"Tasks: {running} running")

    def _on_open_in_workspace(self, record_id: str) -> None:
        rec = self.project.db.get_record(record_id)
        if not rec:
            rec = self.library.get_record(record_id)
            if rec:
                self.project.db.save_record(rec)
        self.navigate_to("workspace")
        self.view_workspace.set_active_record(record_id)

    def _on_send_to_tools(self, record_id: str, feature_id: str = "") -> None:
        rec = self.project.db.get_record(record_id)
        if not rec:
            rec = self.library.get_record(record_id)
            if rec:
                self.project.db.save_record(rec)
        self.navigate_to("tools")
        self.view_tools.reload_sequences()
        for combo in (self.view_tools.exon_combo_rec, self.view_tools.trn_combo_rec, self.view_tools.orf_combo_rec):
            idx = combo.findData(record_id)
            if idx >= 0:
                combo.setCurrentIndex(idx)

    def _on_send_to_phylo(self, record_id: str) -> None:
        rec = self.project.db.get_record(record_id)
        if not rec:
            rec = self.library.get_record(record_id)
            if rec:
                self.project.db.save_record(rec)
        self.navigate_to("phylo")
        self.view_phylo.reload_sequences()
        for i in range(self.view_phylo.seq_list.count()):
            item = self.view_phylo.seq_list.item(i)
            r = item.data(Qt.ItemDataRole.UserRole)
            if r and (r.id == record_id or r.accession_version == record_id):
                item.setSelected(True)

    def _on_project_opened(self, path: Path) -> None:
        try:
            if path.suffix.lower() == ".gtproj":
                self.project = Project.open_from_gtproj(path)
            else:
                self.project = Project(path)

            self.fetch_pipeline.project = self.project
            self.view_workspace.project = self.project
            self.view_tools.project = self.project
            self.view_home.update_project_display(self.project.project_dir)
            self.lbl_status_proj.setText(f"Project: {self.project.project_dir.name}")
            self.lbl_side_proj.setText(f"{self.project.project_dir.name}")
            QMessageBox.information(self, "Project Opened", f"Opened project: {self.project.project_dir}")
        except Exception as e:
            QMessageBox.critical(self, "Project Open Error", f"Failed to open project: {e}")

    # ------------------------------------------------------------------ examples

    def _on_top_examples(self) -> None:
        tool = getattr(self, "_current_page", "home")
        self.navigate_to("learn")
        self.view_learn.show_tool(tool)

    def _open_example(self, example) -> None:
        from genetool.gui.examples_runner import ExampleRunner
        from genetool.services.examples_service import ExamplesError

        try:
            notes = ExampleRunner(self).apply(example)
        except (ExamplesError, OSError, ValueError) as e:
            QMessageBox.warning(self, "Could not open the example", str(e))
            return
        msg = f"Example loaded: {example.title}. Follow its steps in Learn by Example."
        if notes:
            msg += "  " + " ".join(notes)
        self.status_bar.showMessage(msg, 15000)

    def offer_examples_on_first_run(self) -> None:
        """Once per install: offer to download the examples."""
        from genetool.services.examples_service import load_local_catalog

        if get_setting("examples/offered", False, bool) or load_local_catalog() is not None:
            return
        set_setting("examples/offered", True)
        box = QMessageBox(self)
        box.setWindowTitle("Learn GeneTool with examples")
        box.setIcon(QMessageBox.Icon.Question)
        box.setText("Download the learning examples?")
        box.setInformativeText(
            "Every tool has a worked example with small, real datasets (about 200 KB). "
            "They are downloaded from GeneTool's GitHub page, so you need an internet connection now.\n\n"
            "You can do this later from Learn by Example in the sidebar.")
        yes = box.addButton("Download now", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Later", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is yes:
            self.navigate_to("learn")
            self.view_learn.start_download()

    def _on_open_about_dialog(self) -> None:
        from genetool.gui.dialogs.about_dialog import AboutCreditsDialog
        dlg = AboutCreditsDialog(self)
        dlg.exec()
