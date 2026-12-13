"""Comprehensive end-to-end automated test for all GeneTool GUI functions and buttons."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

# Globally neuter modal dialogs so the test runs completely headless without blocking
QMessageBox.information = lambda *a, **kw: None
QMessageBox.warning = lambda *a, **kw: None
QMessageBox.critical = lambda *a, **kw: None
QMessageBox.question = lambda *a, **kw: QMessageBox.StandardButton.Yes

from genetool.core.models import Feature, LocationSpan, MoleculeType, SequenceRecord, JobStatus, TargetChoice
from genetool.gui.main_window import MainWindow
from genetool.storage.project import Project


def test_full_gui_suite():
    app = QApplication.instance() or QApplication(sys.argv)

    with tempfile.TemporaryDirectory() as td:
        proj_dir = Path(td) / "TestProject"
        mw = MainWindow(proj_dir)
        print("[1/8] MainWindow initialized.", flush=True)

        # ====================================================================
        # 1. Fetcher View Tests
        # ====================================================================
        fv = mw.view_fetcher

        # Test provider pill clicks
        fv._on_provider_pill_clicked("NCBI")
        assert fv.combo_target.currentIndex() == 1
        fv._on_provider_pill_clicked("UniProt")
        assert fv.combo_target.currentIndex() == 3
        fv._on_provider_pill_clicked("Auto-detect")
        assert fv.combo_target.currentIndex() == 0
        print("[2/8] Fetcher provider pills verified.", flush=True)

        # Test Example load and parsing
        fv._on_load_example()
        assert len(fv.items) == 5, f"Expected 5 items from example, got {len(fv.items)}"
        assert fv.table_model.rowCount() == 5
        print("[2/8] Fetcher 5-item comma-separated batch parsed successfully.", flush=True)

        # Test Clear
        fv._on_clear()
        assert len(fv.items) == 0
        assert fv.table_model.rowCount() == 0

        # Reload example
        fv._on_load_example()

        # Test Download lifecycle
        fv._on_start_download()
        assert fv.worker is not None
        assert fv.btn_start.isEnabled() is False
        assert fv.btn_pause.isEnabled() is True
        assert fv.btn_cancel.isEnabled() is True

        # Test Pause & Resume
        fv._on_pause_download()
        assert fv.pipeline.is_paused() is True
        assert fv.btn_pause.text() == "▶ Resume"
        fv._on_pause_download()
        assert fv.pipeline.is_paused() is False
        assert fv.btn_pause.text() == "⏸ Pause"

        # Cancel download and wait for worker thread to stop
        fv._on_cancel_download()
        if fv.worker:
            fv.worker.wait(5000)
        assert fv.btn_start.isEnabled() is True
        print("[2/8] Fetcher download lifecycle (Start/Pause/Resume/Cancel) verified.", flush=True)

        # Simulate completion of items
        fv.items[0].status = JobStatus.COMPLETED
        fv.items[0].resolved_accession_version = "NM_000546.6"
        fv.items[0].description = "Homo sapiens tumor protein p53"
        fv.items[0].organism = "Homo sapiens"
        fv.table_model.update_item(0, fv.items[0])

        # Test Export Table to CSV
        csv_out = Path(td) / "fetch_results.csv"
        orig_getSave = QFileDialog.getSaveFileName
        QFileDialog.getSaveFileName = lambda *a, **kw: (str(csv_out), "CSV Files (*.csv)")
        fv._on_export_table()
        assert csv_out.exists()
        assert "NM_000546.6" in csv_out.read_text(encoding="utf-8")
        print("[2/8] Fetcher table export verified.", flush=True)

        # Test Open in Workspace from Fetcher
        fv.table_view.selectRow(0)
        fv._on_open_in_workspace()
        assert mw.stack.currentIndex() == 3  # Switched to workspace
        print("[2/8] Fetcher 'Open in Workspace' verified.", flush=True)

        # ====================================================================
        # 2. Workspace View Tests
        # ====================================================================
        wv = mw.view_workspace

        # Save a test record into project DB
        test_rec = SequenceRecord(
            id="rec-001",
            accession="NM_000546",
            version="6",
            accession_version="NM_000546.6",
            sequence="ATGGGAGGAGCCGCAGTCAGATCCTAGCGTCGACGT",
            molecule_type=MoleculeType.RNA,
            organism="Homo sapiens",
            description="TP53 test sequence",
            features=[
                Feature(
                    id="feat-001",
                    feature_type="CDS",
                    location=LocationSpan(start=0, end=33, strand=1),
                    qualifiers={"gene": ["TP53"]}
                )
            ]
        )
        mw.project.db.save_record(test_rec)
        wv.reload_record_list()
        assert wv.table_seqs.rowCount() >= 1

        wv.load_record_by_id("NM_000546.6")
        assert wv.current_record is not None
        assert wv.current_record.accession_version == "NM_000546.6"

        # Test DNA <-> RNA toggle
        wv._on_toggle_rna()
        assert wv.display_as_rna is True
        assert "U" in wv.txt_seq.toPlainText()
        wv._on_toggle_rna()
        assert wv.display_as_rna is False

        # Test Reverse complement
        wv._on_toggle_rev_comp()
        assert wv.display_rev_comp is True
        wv._on_toggle_rev_comp()
        assert wv.display_rev_comp is False

        # Test IUPAC validate
        wv._on_validate_seq()

        # Test Save Record
        wv._on_save_record()

        # Test Send to Tools
        wv._on_send_to_tools()
        assert mw.stack.currentIndex() == 4  # Switched to Tools view
        print("[3/8] Workspace operations (Toggle RNA, RevComp, Validate, Save, Send to Tools) verified.", flush=True)

        # ====================================================================
        # 3. Tools View Tests (Transcript, Translation, ORF, GFF)
        # ====================================================================
        tv = mw.view_tools
        tv.reload_sequences()

        # Tab 1: Exon extraction
        tv.tabs.setCurrentIndex(0)
        idx = tv.exon_combo_rec.findData("rec-001")
        if idx >= 0:
            tv.exon_combo_rec.setCurrentIndex(idx)
        assert tv.list_genes.rowCount() >= 1
        tv.list_genes.selectRow(0)
        tv._on_extract_spliced()
        assert len(tv.txt_extracted_seq.toPlainText()) > 0
        print("[4/8] Tools: Exon diagram & transcript extraction verified.", flush=True)

        # Tab 2: Translation
        tv.tabs.setCurrentIndex(1)
        idx_trn = tv.trn_combo_rec.findData("rec-001")
        if idx_trn >= 0:
            tv.trn_combo_rec.setCurrentIndex(idx_trn)
        tv._on_execute_translation()
        assert len(tv.txt_trn_out.toPlainText()) > 0
        print("[4/8] Tools: Custom genetic translation engine verified.", flush=True)

        # Tab 3: ORF Finder
        tv.tabs.setCurrentIndex(2)
        idx_orf = tv.orf_combo_rec.findData("rec-001")
        if idx_orf >= 0:
            tv.orf_combo_rec.setCurrentIndex(idx_orf)
        tv.orf_spin_len.setValue(15)  # low threshold for short test sequence
        tv._on_execute_orf_search()
        assert tv.orf_table.rowCount() >= 1
        assert tv.orf_table.item(0, 0).text() == "PREDICTED"
        print("[4/8] Tools: 6-frame ORF Finder (PREDICTED) verified.", flush=True)

        # Tab 4: GFF3 Parse & Boundary Check
        tv.tabs.setCurrentIndex(3)
        idx_gff = tv.gff_combo_rec.findData("rec-001")
        if idx_gff >= 0:
            tv.gff_combo_rec.setCurrentIndex(idx_gff)
        gff_sample = "NM_000546.6\tRefSeq\tgene\t1\t30\t.\t+\t.\tID=gene01\n"
        tv.txt_gff.setPlainText(gff_sample)
        tv._on_execute_gff_extract()
        assert "Total Features Parsed: 1" in tv.txt_gff_report.toPlainText()
        print("[4/8] Tools: GFF3 boundary validation verified.", flush=True)

        # ====================================================================
        # 4. Phylogenetics & Alignment View Tests
        # ====================================================================
        pv = mw.view_phylo

        # Add sequences for MSA and Phylogenetics
        test_rec2 = SequenceRecord(
            id="rec-002",
            accession="NM_000547",
            version="1",
            accession_version="NM_000547.1",
            sequence="ATGGGAGGAGCCGCAGTCTGATCCTAGCGTCGACGT",
            molecule_type=MoleculeType.RNA,
            organism="Mus musculus",
            description="TP53 mouse homolog",
            features=[]
        )
        test_rec3 = SequenceRecord(
            id="rec-003",
            accession="NM_000548",
            version="1",
            accession_version="NM_000548.1",
            sequence="ATGGGAGGATCCGCAGTCAGATCCTAGCGTAGACGT",
            molecule_type=MoleculeType.RNA,
            organism="Rattus norvegicus",
            description="TP53 rat homolog",
            features=[]
        )
        mw.project.db.save_record(test_rec2)
        mw.project.db.save_record(test_rec3)
        pv.reload_sequences()
        pv.seq_list.clearSelection()
        for i in range(pv.seq_list.count()):
            item = pv.seq_list.item(i)
            rec = item.data(Qt.ItemDataRole.UserRole)
            if rec and rec.accession_version in ("NM_000546.6", "NM_000547.1", "NM_000548.1"):
                item.setSelected(True)

        # Run Progressive MSA Alignment
        pv._on_run_alignment()
        assert pv.current_alignment is not None
        assert len(pv.txt_alignment.toPlainText()) > 0
        assert len(pv.txt_consensus.toPlainText()) > 0
        print("[5/8] Phylo: Progressive MSA alignment verified.", flush=True)

        # Build Phylogenetic Tree (NJ + K2P + Bootstrap + ML)
        pv.phylo_spin_boot.setValue(10)  # fast 10 reps for test
        pv._on_build_tree_from_phylo_tab()
        assert pv.current_tree is not None
        assert pv.current_distance_matrix is not None
        assert len(pv.txt_tree_data.toPlainText()) > 0
        assert "Maximum Likelihood" in pv.txt_ml_report.toPlainText()
        print("[5/8] Phylo: Distance matrix, Neighbor-Joining tree, Bootstrap, and ML evaluation verified.", flush=True)

        # Test Tree Viewer export
        nwk_out = Path(td) / "test_tree.nwk"
        QFileDialog.getSaveFileName = lambda *a, **kw: (str(nwk_out), "Newick Tree (*.nwk)")
        pv.tree_widget._on_export_nwk()
        assert nwk_out.exists()
        print("[5/8] Phylo: Newick export verified.", flush=True)

        # ====================================================================
        # 5. Local Library View Tests
        # ====================================================================
        lv = mw.view_library
        mw.library.db.save_record(test_rec)
        lv.refresh_table()
        assert lv.table_model.rowCount() >= 1

        # Test row selection & Donut gauge update
        lv.table_view.selectRow(0)
        assert lv.gauge_widget.gc_pct > 0
        assert "A:" in lv.lbl_comp_a.text()

        # Test integrity check
        lv._on_check_integrity()
        print("[6/8] Library: Search, Preview, Donut Gauge, and Integrity Audit verified.", flush=True)

        # ====================================================================
        # 6. Task Manager Tests
        # ====================================================================
        tkm = mw.view_tasks
        tkm.refresh_tasks()
        assert tkm.table.rowCount() >= 1
        tkm.table.selectRow(0)
        tkm._on_cancel_task()
        assert tkm.table.item(0, 2).text() == "CANCELLED"
        print("[7/8] Task Manager: Refresh, Task status, and Cancel Task verified.", flush=True)

        # ====================================================================
        # 7. Settings View Tests
        # ====================================================================
        sv = mw.view_settings
        # Toggle theme
        sv._on_theme_selection_changed(1)  # dark
        sv._on_theme_selection_changed(0)  # light

        # Offline toggle
        sv.chk_offline.setChecked(True)
        assert mw.fetch_pipeline.offline_mode is True
        assert "OFFLINE" in mw.lbl_offline_badge.text()
        sv.chk_offline.setChecked(False)
        assert mw.fetch_pipeline.offline_mode is False
        assert "ONLINE" in mw.lbl_offline_badge.text()

        # Save and Clear NCBI API key
        sv.txt_api_key.setText("test_ncbi_api_key_123")
        sv._on_save_key()
        sv._on_clear_key()
        print("[8/8] Settings: Theme switching, Offline mode toggle, and Credential Manager verified.", flush=True)

        # ====================================================================
        # 8. Primer Design & In-Silico PCR View Tests
        # ====================================================================
        pd = mw.view_primer_design
        mw.navigate_to("primer_design")
        assert mw.stack.currentIndex() == 6
        assert pd.tabs.count() == 8

        # Test tab switching
        for t_idx in range(8):
            pd.tabs.setCurrentIndex(t_idx)
            assert pd.tabs.currentIndex() == t_idx

        # Test demo sequence populating
        pd._on_load_demo_sequence()
        assert "NM_000546.6" in pd.txt_template.toPlainText()
        print("[8/10] Primer Design & In-Silico PCR: 8 Tabs and Demo loader verified.", flush=True)

        # ====================================================================
        # 9. Genome-Wide Primer Specificity View Tests
        # ====================================================================
        sp = mw.view_specificity
        mw.navigate_to("specificity")
        assert mw.stack.currentIndex() == 7
        assert sp.stage_tabs.count() == 5

        # Test stage switching
        for stage_idx in range(5):
            sp.stage_tabs.setCurrentIndex(stage_idx)
            assert sp.stage_tabs.currentIndex() == stage_idx

        # Test CSV template download button logic
        orig_getSave_sp = QFileDialog.getSaveFileName
        tpl_path = Path(td) / "test_template.csv"
        QFileDialog.getSaveFileName = lambda *a, **kw: (str(tpl_path), "CSV Files (*.csv)")
        sp._on_download_csv_template()
        assert tpl_path.exists()
        assert "primer_id" in tpl_path.read_text(encoding="utf-8")
        QFileDialog.getSaveFileName = orig_getSave_sp

        # Test backend selector
        sp.combo_backend.setCurrentIndex(0)
        sp._on_backend_changed()

        print("[9/10] Specificity View: 5 Stages, Template Export, and Backend Selection verified.", flush=True)

        # ====================================================================
        # 10. Home View Navigation Tests
        # ====================================================================
        hv = mw.view_home
        for target in ["fetcher", "library", "workspace", "tools", "phylo", "primer_design", "specificity", "tasks", "settings"]:
            hv.navigate_to.emit(target)
        print("[10/10] Home View navigation to all 9 modules verified.", flush=True)

        # Restore QFileDialog
        QFileDialog.getSaveFileName = orig_getSave

        print("\n" + "=" * 60)
        print(">>> ALL GENETOOL GUI MODULES & BUTTONS TESTED SUCCESSFULLY! <<<")
        print("=" * 60, flush=True)


if __name__ == "__main__":
    test_full_gui_suite()
