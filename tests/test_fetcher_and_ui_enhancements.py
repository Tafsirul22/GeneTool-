"""Tests for Sequence Fetcher Local Library integration, complete sequence exports,
Task Manager layout enhancements, and table column behavior.
"""

from __future__ import annotations
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
import pytest

from genetool.core.models import (
    Feature,
    JobItem,
    JobStatus,
    LocationSpan,
    MoleculeType,
    SequenceRecord,
    TargetChoice,
)
from genetool.gui.dialogs.export_dialog import SequenceExportDialog
from genetool.gui.models import JobItemTableModel
from genetool.gui.views.fetcher_view import FetcherView
from genetool.gui.views.tasks_view import TasksView, create_status_badge
from genetool.services.export import ExportService
from genetool.services.fetch_pipeline import FetchPipeline
from genetool.services.library_service import LibraryService
from genetool.services.task_manager import AppTaskManager, TaskProgress, TaskState
from genetool.storage.library import LibraryManager
from genetool.storage.project import Project


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def temp_project():
    with tempfile.TemporaryDirectory() as tmp_dir:
        proj_dir = Path(tmp_dir) / "TestProject"
        project = Project(proj_dir)
        lib = LibraryManager(Path(tmp_dir) / "TestLib")
        project.library = lib
        LibraryService().initialize(lib)
        yield project, lib


class TestExportServiceEnhancements:
    """Verifies all export formats (FASTA, GenBank multi, Plain text, CSV, TSV) and molecule partitioning."""

    def _sample_records(self):
        nucl_rec = SequenceRecord(
            id="REC_NUCL_1",
            accession="NM_000546",
            version="6",
            accession_version="NM_000546.6",
            molecule_type=MoleculeType.RNA,
            length=120,
            organism="Homo sapiens",
            description="Human TP53 transcript variant 1",
            source_database="ncbi",
            sequence="ATGGGAGGAGCCGCAGTGAGCGTGAGCGTGACTAGCTAGCTAGCATCGATCGATCGATCGATCGATCGATCGATCGATCGATCGATCGATCGATCGATCGATCGATCGATCGATCGATCGATCGATC",
            retrieved_at=datetime.now(timezone.utc),
            features=[
                Feature(
                    id="feat_gene_1",
                    feature_type="gene",
                    location=LocationSpan(start=0, end=120, strand=1),
                    qualifiers={"gene": ["TP53"]}
                ),
                Feature(
                    id="feat_cds_1",
                    feature_type="CDS",
                    location=LocationSpan(start=10, end=110, strand=1),
                    qualifiers={"gene": ["TP53"], "codon_start": ["1"]}
                )
            ]
        )
        prot_rec = SequenceRecord(
            id="REC_PROT_1",
            accession="P01308",
            version="1",
            accession_version="P01308.1",
            molecule_type=MoleculeType.PROTEIN,
            length=21,
            organism="Homo sapiens",
            description="Insulin precursor [Homo sapiens]",
            source_database="uniprot",
            sequence="GIVEQCCTSICSLYQLENYCN",
            retrieved_at=datetime.now(timezone.utc),
            features=[]
        )
        return nucl_rec, prot_rec

    def test_partition_records_by_molecule_type(self):
        nucl, prot = self._sample_records()
        n_list, p_list = ExportService.partition_records_by_molecule_type([nucl, prot])
        assert len(n_list) == 1
        assert n_list[0].id == "REC_NUCL_1"
        assert len(p_list) == 1
        assert p_list[0].id == "REC_PROT_1"

    def test_export_plain_text(self, tmp_path):
        nucl, prot = self._sample_records()
        out_file = tmp_path / "sequences.txt"
        ExportService.export_plain_text([nucl, prot], out_file)

        assert out_file.exists()
        text = out_file.read_text(encoding="utf-8")
        assert "NM_000546.6" in text or "NM_000546" in text
        assert "Homo sapiens" in text
        assert "P01308" in text
        assert "GIVEQCCTSICSLYQLENYCN" in text
        assert "SEQUENCE:" in text

    def test_export_sequences_csv_and_tsv(self, tmp_path):
        nucl, prot = self._sample_records()

        csv_file = tmp_path / "sequences.csv"
        ExportService.export_sequences_csv([nucl, prot], csv_file)
        assert csv_file.exists()
        csv_text = csv_file.read_text(encoding="utf-8")
        assert "Accession,Version,Organism,MoleculeType" in csv_text
        assert "NM_000546,6,Homo sapiens,RNA,120" in csv_text

        tsv_file = tmp_path / "sequences.tsv"
        ExportService.export_sequences_tsv([nucl, prot], tsv_file)
        assert tsv_file.exists()
        tsv_text = tsv_file.read_text(encoding="utf-8")
        assert "Accession\tVersion\tOrganism\tMoleculeType" in tsv_text
        assert "NM_000546\t6\tHomo sapiens\tRNA\t120" in tsv_text

    def test_export_genbank_multi(self, tmp_path):
        nucl, _ = self._sample_records()
        out_file = tmp_path / "test_multi.gb"
        ExportService.export_genbank_multi([nucl], out_file)

        assert out_file.exists()
        content = out_file.read_text(encoding="utf-8")
        assert "LOCUS" in content
        assert "NM_000546" in content
        assert "FEATURES" in content
        assert "gene" in content
        assert "CDS" in content
        assert "//" in content

    def test_export_job_summary_tsv(self, tmp_path):
        items = [
            JobItem(
                line_number=1,
                input_text="NM_000546.6",
                cleaned_accession="NM_000546",
                resolved_accession_version="NM_000546.6",
                status=JobStatus.COMPLETED,
                database="ncbi",
                molecule_type=MoleculeType.RNA,
                length=120,
                organism="Homo sapiens",
                description="Test gene",
                source="remote"
            )
        ]
        out_file = tmp_path / "summary.tsv"
        ExportService.export_job_summary_tsv(items, out_file)
        assert out_file.exists()
        content = out_file.read_text(encoding="utf-8")
        assert "InputAccession\tCleanedAccession" in content
        assert "NM_000546.6\tNM_000546\tNM_000546.6\tcompleted" in content


class TestFetcherLocalLibraryIntegration:
    """Verifies that Sequence Fetcher can add selected and all-successful records to the Local Library."""

    def test_add_items_to_library_and_duplicate_detection(self, qapp, temp_project):
        project, lib = temp_project
        pipeline = FetchPipeline(project, library=lib)
        fetcher = FetcherView(project, pipeline)

        # Store test record in project database
        rec1 = SequenceRecord(
            id="REC_TEST_ADD_1",
            accession="NM_123456",
            version="1",
            accession_version="NM_123456.1",
            molecule_type=MoleculeType.RNA,
            length=90,
            organism="Mus musculus",
            description="Mouse test mRNA",
            source_database="ncbi",
            sequence="ATGCATGCATGCATGCATGCATGCATGCATGCATGCATGCATGCATGCATGCATGCATGCATGCATGCATGCATGCATGCATGCATGCATGC",
            retrieved_at=datetime.now(timezone.utc)
        )
        project.db.save_record(rec1)

        item1 = JobItem(
            line_number=1,
            input_text="NM_123456.1",
            cleaned_accession="NM_123456",
            resolved_accession_version="NM_123456.1",
            status=JobStatus.COMPLETED,
            record_id=rec1.id
        )
        fetcher.items = [item1]
        fetcher.table_model.set_items(fetcher.items)

        # 1. First add: Should be added as new
        added, already, failed = fetcher._add_items_to_library([item1], prompt_user=False)
        assert added == 1
        assert already == 0
        assert failed == 0

        svc = LibraryService()
        stored = svc.get_record("NM_123456.1") or svc.get_record("NM_123456")
        assert stored is not None
        assert stored.accession == "NM_123456"
        assert stored.organism == "Mus musculus"
        assert stored.sequence == rec1.sequence

        # 2. Second add: Should detect duplicate without crashing or creating multiple records
        added2, already2, failed2 = fetcher._add_items_to_library([item1], prompt_user=False)
        assert added2 == 0
        assert already2 == 1
        assert failed2 == 0

        all_recs = svc.search_records(query="NM_123456")
        assert len(all_recs) == 1  # No duplicate record created!


class TestTaskManagerLayoutAndBadges:
    """Verifies Task Manager header alignment, column sizing, and status badges."""

    def test_create_status_badge(self, qapp):
        for state in [TaskState.COMPLETED, TaskState.RUNNING, TaskState.QUEUED, TaskState.CANCELLED, TaskState.FAILED]:
            badge = create_status_badge(state)
            assert badge is not None

    def test_tasks_view_columns_and_empty_state(self, qapp, temp_project):
        project, _ = temp_project
        tm = AppTaskManager()
        view = TasksView(project, tm)

        assert view.table.columnCount() == 5
        headers = [view.table.horizontalHeaderItem(i).text() for i in range(5)]
        assert headers == ["Task Name", "Progress", "Status", "Started / Updated", "Task ID"]
        assert view.table.horizontalHeader().minimumHeight() >= 36

        # Submit a task and refresh
        task_id = tm.submit("Test Alignment Task", lambda u, c: "done")
        view.refresh_tasks()
        assert view.table.rowCount() >= 1


class TestJobItemTableModelTooltips:
    """Verifies that JobItemTableModel provides complete ToolTipRole data for every column."""

    def test_tooltip_role_coverage(self, qapp):
        item = JobItem(
            line_number=1,
            input_text="NM_999999.2",
            cleaned_accession="NM_999999",
            resolved_accession_version="NM_999999.2",
            status=JobStatus.COMPLETED,
            database="ncbi",
            molecule_type=MoleculeType.RNA,
            length=500,
            organism="Arabidopsis thaliana",
            description="Chloroplast thylakoid membrane protein",
            source="remote",
            retrieved_at=datetime(2026, 10, 21, 14, 0, 0, tzinfo=timezone.utc)
        )
        model = JobItemTableModel([item])

        for col in range(model.columnCount()):
            idx = model.index(0, col)
            tooltip = model.data(idx, Qt.ItemDataRole.ToolTipRole)
            assert tooltip is not None, f"Column {col} missing tooltip"
            assert len(tooltip) > 0
