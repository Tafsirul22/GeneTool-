"""Dialog alerting user about oversized sequence records (>50 Mb) and offering options."""

from __future__ import annotations
from typing import Optional
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QRadioButton,
    QSpinBox,
    QVBoxLayout,
)


class LargeRecordDialog(QDialog):
    """Presents options when downloading records exceeding the large-record threshold."""

    def __init__(self, accession: str, length_bp: int, threshold_mb: int = 50, parent=None):
        super().__init__(parent)
        self.accession = accession
        self.length_bp = length_bp
        self.threshold_mb = threshold_mb

        self.choice = "cancel"  # "region", "full", "cancel"
        self.seq_start = 0
        self.seq_stop = 10000
        self.strand = 1

        self.setWindowTitle(f"Large Record Guard: {accession}")
        self.resize(500, 320)
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)

        lbl_warn = QLabel(
            f"<b>Large Record Alert:</b> Record <b>{self.accession}</b> is approx. "
            f"<b>{self.length_bp:,} bp</b>, exceeding the configured threshold ({self.threshold_mb} Mb).<br><br>"
            "Downloading entire chromosomes on 8 GB RAM machines may cause severe memory pressure. "
            "Please choose how you wish to proceed:"
        )
        lbl_warn.setWordWrap(True)
        layout.addWidget(lbl_warn)

        self.radio_region = QRadioButton("Download Sub-region (Recommended)")
        self.radio_region.setChecked(True)
        self.radio_region.toggled.connect(self._toggle_mode)

        self.radio_full = QRadioButton("Download Full Chromosome Anyway (Streamed directly to disk)")

        layout.addWidget(self.radio_region)
        layout.addWidget(self.radio_full)

        # Region options
        self.grp_region = QGroupBox("Sub-region Coordinates (1-based inclusive)")
        form = QFormLayout(self.grp_region)

        self.spin_start = QSpinBox()
        self.spin_start.setRange(1, self.length_bp)
        self.spin_start.setValue(1)

        self.spin_stop = QSpinBox()
        self.spin_stop.setRange(1, self.length_bp)
        self.spin_stop.setValue(min(100000, self.length_bp))

        self.combo_strand = QComboBox()
        self.combo_strand.addItem("Forward Strand (+)", 1)
        self.combo_strand.addItem("Reverse Strand (-)", -1)

        form.addRow("Start Position:", self.spin_start)
        form.addRow("Stop Position:", self.spin_stop)
        form.addRow("Strand:", self.combo_strand)

        layout.addWidget(self.grp_region)

        btn_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btn_box.accepted.connect(self._on_accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _toggle_mode(self, enabled: bool) -> None:
        self.grp_region.setEnabled(enabled)

    def _on_accept(self) -> None:
        if self.radio_region.isChecked():
            self.choice = "region"
            # Convert 1-based start to 0-based start, stop is inclusive
            self.seq_start = self.spin_start.value() - 1
            self.seq_stop = self.spin_stop.value()
            self.strand = self.combo_strand.currentData()
        else:
            self.choice = "full"
        self.accept()
