"""Guided setup for the user's own NCBI credentials.

NCBI identifies callers by a contact address and, optionally, a personal API
key. GeneTool ships with neither: the address has to reach a real person, and
the rate limit is applied per identity, so a shared one would make one user's
heavy run everybody else's throttling. This dialog explains that, walks the
user to the right NCBI pages, and stores what they enter in the OS credential
store rather than on disk.
"""

from __future__ import annotations

import re
from typing import Optional

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from genetool.gui.icons import icon, icon_button
from genetool.gui.theme import themed
from genetool.providers.credentials import (
    get_ncbi_api_key,
    get_ncbi_email,
    set_ncbi_api_key,
    set_ncbi_email,
)

__all__ = ["NcbiAccessDialog", "ensure_ncbi_contact"]

ACCOUNT_URL = "https://account.ncbi.nlm.nih.gov/settings/"
REGISTER_URL = "https://account.ncbi.nlm.nih.gov/signup/"
POLICY_URL = "https://www.ncbi.nlm.nih.gov/books/NBK25497/"

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class NcbiAccessDialog(QDialog):
    """Collects the user's NCBI contact address and optional API key."""

    def __init__(self, parent: Optional[QWidget] = None, *, reason: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle("NCBI Access")
        self.setMinimumWidth(560)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        if reason:
            banner = QLabel(reason)
            banner.setWordWrap(True)
            banner.setObjectName("ncbiReason")
            themed(
                banner,
                """
                QLabel#ncbiReason {{
                    background-color: {WARN_BG};
                    color: {WARN_TEXT_DEEP};
                    border: 1px solid {WARN_BORDER};
                    border-radius: 8px;
                    padding: {SPACE_3};
                    font-size: {TEXT_SM};
                }}
                """,
            )
            layout.addWidget(banner)

        title = QLabel("Connect your own NCBI account")
        themed(
            title,
            "font-size: {TEXT_LG}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};",
        )
        layout.addWidget(title)

        blurb = QLabel(
            "NCBI asks every program that queries E-utilities to identify itself with a "
            "working contact address, so they can get in touch before restricting traffic "
            "that looks excessive. GeneTool does not supply one for you: it has to be an "
            "address that reaches you.\n\n"
            "An API key is optional. Without one NCBI allows 3 requests per second; with "
            "one you get 10, which makes large batch fetches noticeably faster."
        )
        blurb.setWordWrap(True)
        themed(blurb, "color: {TEXT_SECONDARY}; font-size: {TEXT_BASE};")
        layout.addWidget(blurb)

        email_row = QHBoxLayout()
        lbl_email = QLabel("Contact e-mail:")
        lbl_email.setMinimumWidth(120)
        themed(lbl_email, "font-weight: {WEIGHT_MEDIUM}; color: {TEXT_PRIMARY};")
        self.txt_email = QLineEdit()
        self.txt_email.setPlaceholderText("you@university.edu")
        self.txt_email.setText(get_ncbi_email() or "")
        email_row.addWidget(lbl_email)
        email_row.addWidget(self.txt_email, 1)
        layout.addLayout(email_row)

        key_row = QHBoxLayout()
        lbl_key = QLabel("API key (optional):")
        lbl_key.setMinimumWidth(120)
        themed(lbl_key, "font-weight: {WEIGHT_MEDIUM}; color: {TEXT_PRIMARY};")
        self.txt_key = QLineEdit()
        self.txt_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_key.setPlaceholderText("Leave blank to use the 3 requests/second limit")
        self.txt_key.setText(get_ncbi_api_key() or "")
        key_row.addWidget(lbl_key)
        key_row.addWidget(self.txt_key, 1)
        layout.addLayout(key_row)

        steps = QLabel(
            "Where to find the key:\n"
            "1.  Sign in to NCBI (or create a free account).\n"
            "2.  Open Account settings.\n"
            "3.  Scroll to “API Key Management” and select Create an API Key.\n"
            "4.  Copy the key and paste it above."
        )
        steps.setWordWrap(True)
        steps.setObjectName("ncbiSteps")
        themed(
            steps,
            """
            QLabel#ncbiSteps {{
                background-color: {SURFACE_SUBTLE};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 8px;
                padding: {SPACE_3};
                color: {TEXT_SECONDARY};
                font-size: {TEXT_SM};
            }}
            """,
        )
        layout.addWidget(steps)

        links = QHBoxLayout()
        links.setSpacing(8)
        btn_account = icon_button("Open NCBI account settings", "globe")
        btn_account.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(ACCOUNT_URL)))
        btn_register = icon_button("Create an NCBI account", "users")
        btn_register.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(REGISTER_URL)))
        btn_policy = icon_button("Read the usage policy", "file")
        btn_policy.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(POLICY_URL)))
        links.addWidget(btn_account)
        links.addWidget(btn_register)
        links.addWidget(btn_policy)
        links.addStretch()
        layout.addLayout(links)

        actions = QHBoxLayout()
        actions.addStretch()
        btn_cancel = icon_button("Cancel", "close")
        btn_cancel.clicked.connect(self.reject)
        self.btn_save = icon_button("Save", "check", role="on-dark")
        self.btn_save.setObjectName("primaryBtn")
        self.btn_save.setDefault(True)
        self.btn_save.clicked.connect(self._on_save)
        actions.addWidget(btn_cancel)
        actions.addWidget(self.btn_save)
        layout.addLayout(actions)

    def _on_save(self) -> None:
        email = self.txt_email.text().strip()
        if not _EMAIL_RE.match(email):
            QMessageBox.warning(
                self,
                "Contact address needed",
                "Enter an address that reaches you, for example you@university.edu.\n\n"
                "NCBI uses it to contact you about your traffic; requests without one "
                "are refused.",
            )
            self.txt_email.setFocus()
            return

        set_ncbi_email(email)
        set_ncbi_api_key(self.txt_key.text().strip() or None)
        self.accept()


def ensure_ncbi_contact(parent: Optional[QWidget] = None, *, reason: str = "") -> bool:
    """Asks for NCBI credentials if none are stored. True when we may proceed."""
    from genetool.providers.credentials import has_ncbi_contact

    if has_ncbi_contact():
        return True
    dialog = NcbiAccessDialog(parent, reason=reason)
    return dialog.exec() == QDialog.DialogCode.Accepted and has_ncbi_contact()
