"""Interactive Sequence and Results Export Dialog for GeneTool Workstation.
Supports FASTA, GenBank, Plain Text, CSV, and TSV formats with mixed molecule handling.
"""

from __future__ import annotations
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple
from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)
from genetool.core.models import SequenceRecord
from genetool.gui.icons import icon, icon_button
from genetool.gui.theme import themed
from genetool.gui.theme import (
    BRAND_EMERALD,
    BRAND_FOREST,
    BRAND_TEAL,
    BORDER_DEFAULT,
    SURFACE_APP,
    SURFACE_CARD,
    SURFACE_SAGE,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    TEXT_MUTED,
)
from genetool.services.export import ExportService


class SequenceExportDialog(QDialog):
    """Dialog for exporting biological sequence records in various standard bioinformatics formats."""

    def __init__(
        self,
        selected_records: List[SequenceRecord],
        all_successful_records: List[SequenceRecord],
        parent: Optional[QWidget] = None,
        default_scope_all: bool = False,
    ):
        super().__init__(parent)
        self.setWindowTitle("Export Sequences — GeneTool")
        self.resize(600, 520)
        self.selected_records = selected_records
        self.all_successful_records = all_successful_records

        self._init_ui(default_scope_all)
        self._update_file_extension_and_policy()

    def _init_ui(self, default_scope_all: bool) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        # Header Title
        title_row = QHBoxLayout()
        icon_lbl = QLabel("")
        themed(icon_lbl, """
            background-color: {SELECTION_BG};
            color: {BRAND_TEAL};
            font-size: {TEXT_LG};
            font-weight: {WEIGHT_STRONG};
            padding: {SPACE_2};
            border-radius: 8px;
            min-width: 24px;
            max-width: 24px;
            min-height: 24px;
            max-height: 24px;
        """)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_row.addWidget(icon_lbl)

        hdr_v = QVBoxLayout()
        hdr_v.setSpacing(2)
        lbl_head = QLabel("Export Sequence Records")
        themed(lbl_head, "font-size: {TEXT_MD}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        lbl_sub = QLabel("Select export scope, destination format, and molecule separation policy.")
        themed(lbl_sub, "font-size: {TEXT_SM}; color: {TEXT_SECONDARY};")
        hdr_v.addWidget(lbl_head)
        hdr_v.addWidget(lbl_sub)
        title_row.addLayout(hdr_v)
        title_row.addStretch()
        layout.addLayout(title_row)

        # 1. Scope Card
        card_scope = QFrame()
        card_scope.setObjectName("cardScope")
        themed(card_scope, """
            QFrame#cardScope {{ background-color: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 8px; padding: {SPACE_3}; }}
        """)
        v_scope = QVBoxLayout(card_scope)
        v_scope.setContentsMargins(8, 8, 8, 8)
        v_scope.setSpacing(6)

        lbl_sc = QLabel("1. Export Scope:")
        themed(lbl_sc, "font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; font-size: {TEXT_BASE}; border: none; background: transparent;")
        v_scope.addWidget(lbl_sc)

        self.btn_grp_scope = QButtonGroup(self)
        n_sel = len(self.selected_records)
        n_all = len(self.all_successful_records)

        self.rb_scope_sel = QRadioButton(f"Selected Sequences ({n_sel} record{'s' if n_sel != 1 else ''})")
        self.rb_scope_all = QRadioButton(f"All Successful Batch Sequences ({n_all} record{'s' if n_all != 1 else ''})")

        self.btn_grp_scope.addButton(self.rb_scope_sel, 1)
        self.btn_grp_scope.addButton(self.rb_scope_all, 2)

        if default_scope_all or n_sel == 0:
            self.rb_scope_all.setChecked(True)
        else:
            self.rb_scope_sel.setChecked(True)

        if n_sel == 0:
            self.rb_scope_sel.setEnabled(False)

        self.rb_scope_sel.toggled.connect(self._update_file_extension_and_policy)
        self.rb_scope_all.toggled.connect(self._update_file_extension_and_policy)

        v_scope.addWidget(self.rb_scope_sel)
        v_scope.addWidget(self.rb_scope_all)
        layout.addWidget(card_scope)

        # 2. Format Card
        card_fmt = QFrame()
        card_fmt.setObjectName("cardFmt")
        themed(card_fmt, """
            QFrame#cardFmt {{ background-color: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 8px; padding: {SPACE_3}; }}
        """)
        v_fmt = QVBoxLayout(card_fmt)
        v_fmt.setContentsMargins(8, 8, 8, 8)
        v_fmt.setSpacing(6)

        lbl_fmt = QLabel("2. Destination Format:")
        themed(lbl_fmt, "font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; font-size: {TEXT_BASE}; border: none; background: transparent;")
        v_fmt.addWidget(lbl_fmt)

        self.btn_grp_fmt = QButtonGroup(self)
        self.rb_fasta = QRadioButton("FASTA (.fasta) — Multi-FASTA with informative accession & organism headers")
        self.rb_genbank = QRadioButton("GenBank (.gb) — Full annotated flat file with gene & feature qualifiers")
        self.rb_txt = QRadioButton("Plain Text (.txt) — Formatted human-readable report with coordinates")
        self.rb_csv = QRadioButton("CSV Table (.csv) — Comma-separated values with complete sequence strings")
        self.rb_tsv = QRadioButton("TSV Table (.tsv) — Tab-separated values with complete sequence strings")

        self.btn_grp_fmt.addButton(self.rb_fasta, 1)
        self.btn_grp_fmt.addButton(self.rb_genbank, 2)
        self.btn_grp_fmt.addButton(self.rb_txt, 3)
        self.btn_grp_fmt.addButton(self.rb_csv, 4)
        self.btn_grp_fmt.addButton(self.rb_tsv, 5)

        self.rb_fasta.setChecked(True)

        for rb in (self.rb_fasta, self.rb_genbank, self.rb_txt, self.rb_csv, self.rb_tsv):
            rb.toggled.connect(self._update_file_extension_and_policy)
            v_fmt.addWidget(rb)

        layout.addWidget(card_fmt)

        # 3. Mixed Molecule Handling Card (Visible when needed)
        self.card_mixed = QFrame()
        self.card_mixed.setStyleSheet(f"background-color: #FFFDF5; border: 1px solid #F4E5C3; border-radius: 8px; padding: 12px;")
        v_mixed = QVBoxLayout(self.card_mixed)
        v_mixed.setContentsMargins(8, 8, 8, 8)
        v_mixed.setSpacing(6)

        self.lbl_mixed_warn = QLabel("Mixed Dataset Detected:")
        themed(self.lbl_mixed_warn, "font-weight: {WEIGHT_STRONG}; color: {WARN_TEXT_AMBER}; font-size: {TEXT_SM}; border: none; background: transparent;")
        v_mixed.addWidget(self.lbl_mixed_warn)

        self.btn_grp_mixed = QButtonGroup(self)
        self.rb_mix_all = QRadioButton("Export both nucleotide and protein sequences together")
        self.rb_mix_nucl = QRadioButton("Export nucleotides only")
        self.rb_mix_prot = QRadioButton("Export proteins only")
        self.rb_mix_split = QRadioButton("Split into two separate files (_nucleotides and _proteins)")

        self.btn_grp_mixed.addButton(self.rb_mix_all, 1)
        self.btn_grp_mixed.addButton(self.rb_mix_nucl, 2)
        self.btn_grp_mixed.addButton(self.rb_mix_prot, 3)
        self.btn_grp_mixed.addButton(self.rb_mix_split, 4)
        self.rb_mix_all.setChecked(True)

        v_mixed.addWidget(self.rb_mix_all)
        v_mixed.addWidget(self.rb_mix_nucl)
        v_mixed.addWidget(self.rb_mix_prot)
        v_mixed.addWidget(self.rb_mix_split)
        layout.addWidget(self.card_mixed)

        # 4. Destination File Path
        card_dest = QFrame()
        card_dest.setObjectName("cardDest")
        themed(card_dest, """
            QFrame#cardDest {{ background-color: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 8px; padding: {SPACE_3}; }}
        """)
        v_dest = QVBoxLayout(card_dest)
        v_dest.setContentsMargins(8, 8, 8, 8)
        v_dest.setSpacing(6)

        lbl_dst = QLabel("3. Destination Output File:")
        themed(lbl_dst, "font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; font-size: {TEXT_BASE}; border: none; background: transparent;")
        v_dest.addWidget(lbl_dst)

        row_dest = QHBoxLayout()
        row_dest.setSpacing(8)
        self.txt_path = QLineEdit()
        self.txt_path.setMinimumHeight(32)
        btn_browse = QPushButton("Browse...")
        btn_browse.setObjectName("secondaryBtn")
        btn_browse.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_browse.clicked.connect(self._on_browse)

        row_dest.addWidget(self.txt_path, stretch=1)
        row_dest.addWidget(btn_browse)
        v_dest.addLayout(row_dest)
        layout.addWidget(card_dest)

        # Bottom Buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        btn_cancel = QPushButton("Cancel")
        btn_cancel.setObjectName("secondaryBtn")
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        btn_export = icon_button("Export Sequences", "check", role="on-dark")
        themed(btn_export, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                font-weight: {WEIGHT_STRONG};
                padding: {SPACE_2} {SPACE_5};
                border-radius: 6px;
                min-height: 32px;
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        btn_export.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_export.clicked.connect(self._on_perform_export)
        btn_row.addWidget(btn_export)

        layout.addLayout(btn_row)

    def _get_active_records(self) -> List[SequenceRecord]:
        if self.rb_scope_sel.isChecked():
            return list(self.selected_records)
        return list(self.all_successful_records)

    def _update_file_extension_and_policy(self) -> None:
        records = self._get_active_records()
        nucl, prot = ExportService.partition_records_by_molecule_type(records)

        # Check for mixed dataset
        has_mixed = len(nucl) > 0 and len(prot) > 0
        self.card_mixed.setVisible(has_mixed)
        if has_mixed:
            self.lbl_mixed_warn.setText(
                f"⚠️ Mixed Dataset Detected: {len(nucl)} nucleotide and {len(prot)} protein record(s)."
            )
            self.rb_mix_nucl.setText(f"Export nucleotides only ({len(nucl)} records)")
            self.rb_mix_prot.setText(f"Export proteins only ({len(prot)} records)")

        # Determine default extension
        ext = ".fasta"
        if self.rb_genbank.isChecked():
            ext = ".gb"
            if has_mixed and self.rb_mix_all.isChecked():
                # GenBank format flat file cannot combine nucleotide and protein in one file reliably
                self.rb_mix_split.setChecked(True)
        elif self.rb_txt.isChecked():
            ext = ".txt"
        elif self.rb_csv.isChecked():
            ext = ".csv"
        elif self.rb_tsv.isChecked():
            ext = ".tsv"

        cur_text = self.txt_path.text().strip()
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        if not cur_text:
            default_p = Path.home() / "Documents" / f"genetool_export_{ts}{ext}"
            self.txt_path.setText(str(default_p))
        else:
            p = Path(cur_text)
            new_p = p.with_suffix(ext)
            self.txt_path.setText(str(new_p))

    def _on_browse(self) -> None:
        if self.rb_fasta.isChecked():
            flt = "FASTA Files (*.fasta *.fa *.fna *.faa);;All Files (*)"
        elif self.rb_genbank.isChecked():
            flt = "GenBank Files (*.gb *.gbk);;All Files (*)"
        elif self.rb_txt.isChecked():
            flt = "Text Reports (*.txt);;All Files (*)"
        elif self.rb_csv.isChecked():
            flt = "CSV Tables (*.csv);;All Files (*)"
        elif self.rb_tsv.isChecked():
            flt = "TSV Tables (*.tsv);;All Files (*)"
        else:
            flt = "All Files (*)"

        chosen, _ = QFileDialog.getSaveFileName(self, "Select Export File", self.txt_path.text(), flt)
        if chosen:
            self.txt_path.setText(chosen)

    def _on_perform_export(self) -> None:
        records = self._get_active_records()
        if not records:
            QMessageBox.warning(self, "No Records", "No records found in the chosen scope.")
            return

        dest_str = self.txt_path.text().strip()
        if not dest_str:
            QMessageBox.warning(self, "Missing Destination", "Please specify a destination file path.")
            return

        dest_path = Path(dest_str)

        # Handle mixed dataset policy
        nucl, prot = ExportService.partition_records_by_molecule_type(records)
        has_mixed = len(nucl) > 0 and len(prot) > 0

        target_records = records
        split_mode = False

        if has_mixed:
            if self.rb_mix_nucl.isChecked():
                target_records = nucl
            elif self.rb_mix_prot.isChecked():
                target_records = prot
            elif self.rb_mix_split.isChecked():
                split_mode = True

        try:
            if split_mode:
                nucl_path = dest_path.with_name(f"{dest_path.stem}_nucleotides{dest_path.suffix}")
                prot_path = dest_path.with_name(f"{dest_path.stem}_proteins{dest_path.suffix}")
                self._export_records_to_file(nucl, nucl_path)
                self._export_records_to_file(prot, prot_path)
                QMessageBox.information(
                    self,
                    "Export Successful",
                    f"Successfully split and exported {len(records)} records:\n\n"
                    f"• {len(nucl)} Nucleotides -> {nucl_path.name}\n"
                    f"• {len(prot)} Proteins -> {prot_path.name}"
                )
            else:
                self._export_records_to_file(target_records, dest_path)
                fsize = dest_path.stat().st_size if dest_path.exists() else 0
                QMessageBox.information(
                    self,
                    "Export Successful",
                    f"Successfully exported {len(target_records)} sequence record(s) to:\n\n"
                    f"{dest_path}\n({fsize:,} bytes written)"
                )
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Export Failed", f"Could not write export file:\n{e}")

    def _export_records_to_file(self, recs: List[SequenceRecord], path: Path) -> None:
        if not recs:
            return
        if self.rb_fasta.isChecked():
            ExportService.export_fasta(recs, path)
        elif self.rb_genbank.isChecked():
            ExportService.export_genbank_multi(recs, path)
        elif self.rb_txt.isChecked():
            ExportService.export_plain_text(recs, path)
        elif self.rb_csv.isChecked():
            ExportService.export_sequences_csv(recs, path)
        elif self.rb_tsv.isChecked():
            ExportService.export_sequences_tsv(recs, path)
        else:
            ExportService.export_fasta(recs, path)
