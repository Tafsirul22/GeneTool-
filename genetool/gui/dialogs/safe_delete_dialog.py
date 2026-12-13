"""Dialog previewing safe deletion impact on library records and project references."""

from __future__ import annotations
from typing import Any, Dict
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QVBoxLayout,
)


class SafeDeleteDialog(QDialog):
    """Presents a preview of what will be removed prior to deletion."""

    def __init__(self, preview_data: Dict[str, Any], parent=None):
        super().__init__(parent)
        self.preview = preview_data
        self.setWindowTitle("Safe Deletion Preview")
        self.resize(450, 200)
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)

        acc = self.preview.get("accession_version", "Selected Record")
        feats = self.preview.get("features_to_remove", 0)
        derivs = self.preview.get("derivations_to_remove", 0)
        links = self.preview.get("links_to_remove", 0)

        lbl = QLabel(
            f"<b>Are you sure you want to delete record {acc}?</b><br><br>"
            "Deletion preview:<br>"
            f"• 1 Primary Sequence Record<br>"
            f"• {feats} Annotated Features<br>"
            f"• {derivs} Local Derivations<br>"
            f"• {links} Record Relationships/Cross-references<br><br>"
            "<i>Note: If this record is referenced by an active project, it will remain safely in the project bundle.</i>"
        )
        lbl.setWordWrap(True)
        layout.addWidget(lbl)

        btn_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Yes | QDialogButtonBox.StandardButton.No)
        btn_box.button(QDialogButtonBox.StandardButton.Yes).setText("Delete")
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)
