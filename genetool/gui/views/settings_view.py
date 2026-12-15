"""Settings screen view for API credentials, offline switch, paths, and preferences.
Styled with the botanical scientific design system.
"""

from __future__ import annotations
from pathlib import Path
from typing import Callable, Optional
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QTabWidget,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
from genetool.gui.icons import icon, icon_button
from genetool.gui.layout_utils import scrollable
from genetool.gui.theme import active_tokens
from genetool.gui.theme import themed
from genetool.gui.theme import (
    BRAND_FOREST,
    BRAND_TEAL,
    BRAND_EMERALD,
    SURFACE_APP,
    SURFACE_CARD,
    SURFACE_SAGE,
    BORDER_DEFAULT,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)
from genetool.providers.credentials import (
    get_ncbi_api_key,
    get_ncbi_email,
    looks_like_email,
    set_ncbi_api_key,
    set_ncbi_email,
)
from genetool.storage.logging_config import get_log_file_path
from genetool.storage.paths import get_appdata_dir, get_default_projects_dir, get_global_library_dir
from genetool.storage.settings import get_setting, set_setting


class SettingsView(QWidget):
    """Configuration screen for GeneTool Workstation."""

    settings_changed = Signal()

    def __init__(self, on_theme_changed: Optional[Callable[[str], None]] = None, parent=None):
        super().__init__(parent)
        self.on_theme_changed = on_theme_changed
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 20, 28, 20)
        layout.setSpacing(14)

        # Header banner
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(14)

        icon_box = QLabel()
        icon_box.setPixmap(icon("settings", role="brand").pixmap(16, 16))
        themed(icon_box, """
            background-color: {SURFACE_SAGE};
            color: {BRAND_TEAL};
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

        lbl_head = QLabel("Workstation Settings")
        themed(lbl_head, "font-size: {TEXT_XL}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; letter-spacing: -0.5px;")

        lbl_sub = QLabel("Configure NCBI credentials, rate limits, offline mode, and scientific preferences")
        themed(lbl_sub, "color: {TEXT_SECONDARY}; font-size: {TEXT_BASE};")

        title_box.addWidget(lbl_head)
        title_box.addWidget(lbl_sub)
        hdr_row.addLayout(title_box)
        hdr_row.addStretch()
        layout.addLayout(hdr_row)

        # One topic per tab. Five dense groups stacked on a single page were
        # taller than a laptop screen and got crushed into each other.
        self.settings_tabs = QTabWidget()
        self.settings_tabs.setDocumentMode(True)

        # 1. NCBI Credentials & Policy Group
        grp_ncbi = QGroupBox("NCBI Entrez Credentials && Rate Limits")
        form_ncbi = QFormLayout(grp_ncbi)

        # The contact address is NCBI's requirement, not an optional extra:
        # requests without one are refused, and GeneTool no longer supplies a
        # shared placeholder on the user's behalf.
        self.txt_email = QLineEdit()
        self.txt_email.setPlaceholderText("you@university.edu  (required by NCBI)")
        self.txt_email.setText(get_ncbi_email() or "")

        self.txt_api_key = QLineEdit()
        self.txt_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_api_key.setPlaceholderText("Enter NCBI API key (optional)")

        existing_key = get_ncbi_api_key()
        if existing_key:
            self.txt_api_key.setText(existing_key)

        form_ncbi.setVerticalSpacing(12)
        form_ncbi.setHorizontalSpacing(16)

        intro = QLabel(
            "NCBI requires a contact e-mail address on every request, so they can reach "
            "you before restricting heavy traffic. An API key is optional: it raises your "
            "limit from 3 to 10 requests per second. Both are stored in Windows "
            "Credential Manager and sent only to NCBI."
        )
        intro.setWordWrap(True)
        themed(intro, "color: {TEXT_SECONDARY}; font-size: {TEXT_SM};")
        form_ncbi.addRow(intro)

        form_ncbi.addRow("Contact e-mail:", self.txt_email)

        key_row = QHBoxLayout()
        key_row.addWidget(self.txt_api_key)

        btn_save_key = icon_button("Save", "save", role="on-dark")
        btn_save_key.setToolTip("Saves your e-mail and key to Windows Credential Manager")
        themed(btn_save_key, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_3};
                font-weight: {WEIGHT_MEDIUM};
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        btn_save_key.clicked.connect(self._on_save_key)
        key_row.addWidget(btn_save_key)

        btn_clear_key = QPushButton("Clear")
        btn_clear_key.setObjectName("secondaryBtn")
        btn_clear_key.clicked.connect(self._on_clear_key)
        key_row.addWidget(btn_clear_key)

        form_ncbi.addRow("API key (optional):", key_row)

        self.lbl_rate_limit = QLabel()
        self._update_rate_limit_label()
        form_ncbi.addRow("Active rate limit:", self.lbl_rate_limit)

        guide_row = QHBoxLayout()
        btn_guide = icon_button("Get an API key from NCBI\u2026", "globe")
        btn_guide.setObjectName("secondaryBtn")
        btn_guide.setToolTip("Walks you through signing in to NCBI and creating your own key")
        btn_guide.clicked.connect(self._on_open_ncbi_guide)
        guide_row.addWidget(btn_guide)
        guide_row.addStretch()
        form_ncbi.addRow("", guide_row)

        self.settings_tabs.addTab(self._settings_page(grp_ncbi), "NCBI Access")

        # 2. Network & Storage Controls
        grp_net = QGroupBox("Network && Offline Policy")
        form_net = QFormLayout(grp_net)

        self.chk_offline = QCheckBox("Enable Strict Offline Mode (Disables all remote network calls)")
        self.chk_offline.blockSignals(True)
        self.chk_offline.setChecked(bool(get_setting("network/offline_mode", False, bool)))
        self.chk_offline.blockSignals(False)
        self.chk_offline.toggled.connect(self._on_offline_toggled)
        form_net.addRow("", self.chk_offline)

        self.spin_threshold = QSpinBox()
        self.spin_threshold.setRange(1, 1000)
        self.spin_threshold.blockSignals(True)
        self.spin_threshold.setValue(int(get_setting("network/large_record_threshold_mb", 50, int)))
        self.spin_threshold.blockSignals(False)
        self.spin_threshold.setSuffix(" MB")
        self.spin_threshold.valueChanged.connect(
            lambda val: set_setting("network/large_record_threshold_mb", int(val))
        )
        form_net.addRow("Large Record Guard Threshold:", self.spin_threshold)

        # Where Learn by Example downloads from: a fork or mirror can replace it.
        from genetool.gui.views.learn_view import SETTINGS_BASE_URL
        from genetool.services.examples_service import DEFAULT_BASE_URL
        self.txt_examples_url = QLineEdit(get_setting(SETTINGS_BASE_URL, DEFAULT_BASE_URL, str) or DEFAULT_BASE_URL)
        self.txt_examples_url.setPlaceholderText(DEFAULT_BASE_URL)
        self.txt_examples_url.setToolTip(
            "The folder that holds manifest.json. Must start with https://. Leave empty for the default.")

        def _save_examples_url() -> None:
            url = self.txt_examples_url.text().strip() or DEFAULT_BASE_URL
            if not url.lower().startswith("https://"):
                QMessageBox.warning(self, "Examples address", "The examples address must start with https://")
                self.txt_examples_url.setText(get_setting(SETTINGS_BASE_URL, DEFAULT_BASE_URL, str) or DEFAULT_BASE_URL)
                return
            set_setting(SETTINGS_BASE_URL, url)
            self.txt_examples_url.setText(url)

        self.txt_examples_url.editingFinished.connect(_save_examples_url)
        form_net.addRow("Examples address:", self.txt_examples_url)
        self.settings_tabs.addTab(self._settings_page(grp_net), "Network")

        # 3. Preferences & Visual Theme
        grp_pref = QGroupBox("Visual Styling && Theme")
        form_pref = QFormLayout(grp_pref)

        self.combo_theme = QComboBox()
        self.combo_theme.addItems(["Botanical Light (Scientific Workstation)", "Botanical Dark (Deep Slate)"])
        saved_theme = str(get_setting("ui/theme", "light")).lower()
        self.combo_theme.blockSignals(True)
        self.combo_theme.setCurrentIndex(1 if saved_theme == "dark" else 0)
        self.combo_theme.blockSignals(False)
        self.combo_theme.currentIndexChanged.connect(self._on_theme_selection_changed)
        form_pref.addRow("Theme:", self.combo_theme)

        self.combo_rna_pref = QComboBox()
        self.combo_rna_pref.addItems(["T (DNA Thymine format)", "U (RNA Uracil format)"])
        saved_rna_idx = int(get_setting("ui/rna_display_index", 0, int))
        self.combo_rna_pref.blockSignals(True)
        self.combo_rna_pref.setCurrentIndex(1 if saved_rna_idx == 1 else 0)
        self.combo_rna_pref.blockSignals(False)
        self.combo_rna_pref.currentIndexChanged.connect(
            lambda idx: set_setting("ui/rna_display_index", int(idx))
        )
        form_pref.addRow("Transcript Display Preference:", self.combo_rna_pref)
        self.settings_tabs.addTab(self._settings_page(grp_pref), "Appearance")

        # 4. Storage Locations & Application Logs
        grp_paths = QGroupBox("Workstation Directories && Diagnostics (Windows 11)")
        form_paths = QFormLayout(grp_paths)

        lbl_appdata = QLabel(str(get_appdata_dir()))
        lbl_appdata.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form_paths.addRow("Settings Directory (%APPDATA%):", lbl_appdata)

        lbl_lib = QLabel(str(get_global_library_dir()))
        lbl_lib.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form_paths.addRow("Global Library (%LOCALAPPDATA%):", lbl_lib)

        lbl_proj = QLabel(str(get_default_projects_dir()))
        lbl_proj.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form_paths.addRow("Default Projects Directory:", lbl_proj)

        log_row = QHBoxLayout()
        lbl_log = QLabel(str(get_log_file_path()))
        lbl_log.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        log_row.addWidget(lbl_log, stretch=1)

        self.btn_show_log = QPushButton("Show log")
        self.btn_show_log.setObjectName("secondaryBtn")
        self.btn_show_log.clicked.connect(self._on_show_log)
        log_row.addWidget(self.btn_show_log)
        form_paths.addRow("Application Log:", log_row)
        self.settings_tabs.addTab(self._settings_page(grp_paths), "Storage && Logs")

        # 5. About & Developer Credits
        grp_about = QGroupBox("Application && Developer Credits")
        about_layout = QVBoxLayout(grp_about)
        about_layout.setSpacing(8)

        lbl_about_info = QLabel(
            "GeneTool is created by <b>Tafsirul Sharif Shuvo</b> (Biotechnology, BRAC University).\n"
            "View academic background, research experience, project history, and software acknowledgements."
        )
        themed(lbl_about_info, "font-size: {TEXT_SM}; color: {TEXT_PRIMARY}; line-height: 1.4;")
        about_layout.addWidget(lbl_about_info)

        btn_about = icon_button("About GeneTool, Developer Profile && Credits...", "info", role="on-dark")
        themed(btn_about, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_4};
                font-weight: {WEIGHT_STRONG};
                font-size: {TEXT_SM};
                min-height: 32px;
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        btn_about.clicked.connect(self._on_open_about)
        about_layout.addWidget(btn_about)
        self.settings_tabs.addTab(self._settings_page(grp_about), "About")

        layout.addWidget(self.settings_tabs, 1)

    def _settings_page(self, group) -> QWidget:
        """Puts one settings group on its own roomy, scrollable tab page."""
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(4, 16, 4, 8)
        col.setSpacing(12)
        col.addWidget(group)
        col.addStretch()
        return scrollable(page, object_name="settingsPageScroll")

    def _on_open_about(self) -> None:
        from genetool.gui.dialogs.about_dialog import AboutCreditsDialog
        dlg = AboutCreditsDialog(self)
        dlg.exec()

    def _update_rate_limit_label(self) -> None:
        tok = active_tokens()
        if get_ncbi_api_key():
            self.lbl_rate_limit.setText(
                f"<b style='color:{tok['SUCCESS_TEXT_DEEP']};'>10 requests / second</b> (with your API key)"
            )
        else:
            self.lbl_rate_limit.setText(
                f"<b style='color:{tok['WARN_TEXT_DEEP']};'>3 requests / second</b> (no API key)"
            )

    def _on_save_key(self) -> None:
        email = self.txt_email.text().strip()
        if not looks_like_email(email):
            QMessageBox.warning(
                self,
                "Contact address needed",
                "Enter an e-mail address that reaches you, for example you@university.edu.\n\n"
                "NCBI uses it to contact you about your traffic and refuses requests without one.",
            )
            self.txt_email.setFocus()
            return
        key = self.txt_api_key.text().strip()
        set_ncbi_email(email)
        set_ncbi_api_key(key or None)
        self._update_rate_limit_label()
        limit = "10 requests per second (with your API key)" if key else "3 requests per second (no API key)"
        QMessageBox.information(
            self,
            "Saved",
            f"Your NCBI details are saved in Windows Credential Manager.\n\nRate limit: {limit}.",
        )
        self.settings_changed.emit()

    def _on_clear_key(self) -> None:
        self.txt_api_key.clear()
        set_ncbi_api_key("")
        self._update_rate_limit_label()
        QMessageBox.information(self, "Key Cleared", "NCBI API Key removed from Windows Credential Manager.")
        self.settings_changed.emit()

    def _on_offline_toggled(self, checked: bool) -> None:
        set_setting("network/offline_mode", bool(checked))
        self.settings_changed.emit()

    def _on_theme_selection_changed(self, idx: int) -> None:
        theme_name = "dark" if idx == 1 else "light"
        set_setting("ui/theme", theme_name)
        if self.on_theme_changed:
            self.on_theme_changed(theme_name)
        # The rate label is rich text coloured at build time; recolour it.
        self._update_rate_limit_label()

    def _on_show_log(self) -> None:
        log_path = get_log_file_path()
        dlg = QDialog(self)
        dlg.setWindowTitle("GeneTool Application Log")
        dlg.resize(780, 480)
        vbox = QVBoxLayout(dlg)
        lbl = QLabel(f"Log file: {log_path}")
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        vbox.addWidget(lbl)

        txt = QPlainTextEdit()
        txt.setReadOnly(True)
        if log_path.exists():
            content = log_path.read_text(encoding="utf-8", errors="replace")
            # Show last 400 lines
            lines = content.splitlines()[-400:]
            txt.setPlainText("\n".join(lines))
        else:
            txt.setPlainText("No log entries recorded yet.")
        vbox.addWidget(txt)

        btn_close = QPushButton("Close")
        btn_close.clicked.connect(dlg.accept)
        vbox.addWidget(btn_close, alignment=Qt.AlignmentFlag.AlignRight)
        dlg.exec()

    def _on_open_ncbi_guide(self) -> None:
        """Walks the user through getting their own NCBI credentials."""
        from genetool.gui.dialogs.ncbi_access_dialog import NcbiAccessDialog

        dialog = NcbiAccessDialog(self)
        if dialog.exec():
            self.txt_email.setText(get_ncbi_email() or "")
            self.txt_api_key.setText(get_ncbi_api_key() or "")
