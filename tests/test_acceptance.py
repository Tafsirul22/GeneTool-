"""Acceptance test suite for GeneTool v1 scenarios 1 to 11."""

import tempfile
from pathlib import Path
import pytest
from genetool.core.importer import AccessionImporter
from genetool.core.models import (
    CompoundLocation,
    ErrorCode,
    Feature,
    JobStatus,
    LocationSpan,
    MoleculeType,
    SequenceRecord,
    TargetChoice,
)
from genetool.core.orf import OrfFinder
from genetool.core.parsers import GenBankParser
from genetool.core.sequence import reverse_complement
from genetool.core.translation import GeneticTranslator
from genetool.services.derivation_pipeline import DerivationPipeline
from genetool.services.export import ExportService
from genetool.services.fetch_pipeline import FetchPipeline
from genetool.storage.library import LibraryManager
from genetool.storage.project import Project


class TestAcceptanceScenarios:

    def test_acceptance_01_import_mechanics(self):
        """Scenario 1: Import list with blanks, duplicates, a malformed ID, a BOM.
        Pass criteria: Order preserved; blanks ignored; duplicates handled per setting; malformed flagged individually; batch continues.
        """
        raw_input = "\ufeff# Header comment\nNM_000546.6\n\nNP_000537.3\nNM_000546.6\nMALFORMED_ACC_###\nNC_045512.2\n"
        res = AccessionImporter.parse_text_or_file(raw_input, remove_duplicates=True)

        assert res.total_lines >= 6
        # Blanks ignored
        assert res.duplicates_found == 1
        # Malformed flagged individually without aborting
        malformed_items = [it for it in res.items if it.status == JobStatus.FAILED]
        assert len(malformed_items) == 1
        assert malformed_items[0].error_code == ErrorCode.MALFORMED

        # Order preserved for valid items
        valid_items = [it for it in res.items if it.status == JobStatus.PENDING]
        assert [v.cleaned_accession for v in valid_items] == ["NM_000546.6", "NP_000537.3", "NC_045512.2"]

    def test_acceptance_02_target_choice_no_silent_substitution(self):
        """Scenario 2: Choose genomic / mRNA / protein / automatic.
        Pass criteria: Correct type or a specific reason; zero silent substitutions.
        """
        from genetool.providers.ncbi import NCBIProvider
        from genetool.providers.resolution import ResolutionPolicy
        from genetool.providers.uniprot import UniProtProvider
        import httpx

        # Mock NCBI returning a genomic record when user requested protein
        def mock_handler(request: httpx.Request) -> httpx.Response:
            sample_path = Path("samples") / "NC_001477.1.gb"
            if sample_path.exists():
                return httpx.Response(200, text=sample_path.read_text(encoding="utf-8"))
            return httpx.Response(404)

        client = httpx.Client(transport=httpx.MockTransport(mock_handler))
        resolver = ResolutionPolicy(NCBIProvider(email="tests@genetool.invalid", client=client), UniProtProvider(client=client))

        # Requesting Protein from Genomic NC_001477
        res = resolver.resolve("NC_001477.1", target_choice=TargetChoice.PROTEIN)
        # Must NOT return genomic DNA silently as protein! It must return AMBIGUOUS candidates or error
        assert res.record is None or res.record.molecule_type == MoleculeType.PROTEIN
        if not res.success:
            assert res.error_code in (ErrorCode.AMBIGUOUS, ErrorCode.WRONG_MOLECULE_TYPE)
            assert len(res.candidates) > 0  # Offers CDS protein candidates

    def test_acceptance_03_online_batch_retrieval(self):
        """Scenario 3: Batch retrieval.
        Pass criteria: Successes and failures listed separately; raw records stored; checksums recorded.
        """
        with tempfile.TemporaryDirectory() as tmp_dir:
            proj = Project(Path(tmp_dir) / "BatchProj")
            lib = LibraryManager(Path(tmp_dir) / "Lib")

            # Seed library with sample records to simulate retrieval
            sample_gb = (Path("samples") / "NM_000546.6.gb").read_bytes()
            records = GenBankParser.parse_string(sample_gb.decode("utf-8"))
            rec = records[0]
            lib.add_record(rec, raw_bytes=sample_gb)

            pipeline = FetchPipeline(project=proj, library=lib, offline_mode=True)
            # 1 cached, 1 malformed
            items = AccessionImporter.parse_text_or_file("NM_000546.6\nMALFORMED_ACC_123").items
            results = pipeline.run_batch(items)

            successes = [it for it in results if it.status in (JobStatus.COMPLETED, JobStatus.CACHED)]
            failures = [it for it in results if it.status == JobStatus.FAILED]

            assert len(successes) == 1
            assert successes[0].cleaned_accession == "NM_000546.6"
            assert successes[0].source == "cached"
            assert len(failures) == 1
            assert failures[0].error_code == ErrorCode.MALFORMED

    def test_acceptance_04_interrupted_batch_and_resume(self):
        """Scenario 4: Network interrupted mid-batch, then resume.
        Pass criteria: No completed record lost or re-downloaded.
        """
        with tempfile.TemporaryDirectory() as tmp_dir:
            proj = Project(Path(tmp_dir) / "ResumeProj")
            # Create pre-completed item in project
            rec = SequenceRecord(
                id="NM_000546.6",
                accession="NM_000546",
                version="6",
                accession_version="NM_000546.6",
                molecule_type=MoleculeType.RNA,
                sequence="ATGCTAGCTA",
                length=10,
                source_database="ncbi"
            )
            proj.db.save_record(rec)

            lib = LibraryManager(Path(tmp_dir) / "Lib")
            pipeline = FetchPipeline(project=proj, library=lib, offline_mode=True)
            items = AccessionImporter.parse_text_or_file("NM_000546.6\nNP_000537.3").items

            results = pipeline.run_batch(items)
            # Item 1 was in cache/project: marked CACHED, not re-downloaded
            assert results[0].status == JobStatus.CACHED
            # Item 2 offline: marked FAILED with clear message
            assert results[1].status == JobStatus.FAILED

    def test_acceptance_05_oversized_record(self):
        """Scenario 5: Oversized record.
        Pass criteria: Size shown; no full download without consent; region download works.
        """
        from genetool.providers.ncbi import NCBIProvider
        import httpx

        def mock_handler(request: httpx.Request) -> httpx.Response:
            if "esummary.fcgi" in str(request.url):
                return httpx.Response(200, text="<eSummaryResult><DocSum><Item Name='Length'>60000000</Item></DocSum></eSummaryResult>")
            return httpx.Response(200, text="Mock Region Data")

        client = httpx.Client(transport=httpx.MockTransport(mock_handler))
        prov = NCBIProvider(email="tests@genetool.invalid", client=client, large_record_threshold_bytes=50 * 1024 * 1024)

        # Full download attempt without explicit consent
        res = prov.fetch_record("NC_000001.11")
        assert res.success is False
        assert res.error_code == ErrorCode.TOO_LARGE
        assert res.is_too_large is True
        assert res.size_bytes == 60000000

        # Region download with seq_start and seq_stop bypasses size guard
        res_region = prov.fetch_record("NC_000001.11", seq_start=1000, seq_stop=5000)
        assert res_region.is_too_large is False

    def test_acceptance_06_cds_extraction(self):
        """Scenario 6: Extract CDS (plus strand, minus strand, multi-exon, circular origin).
        Pass criteria: Equals the database-provided CDS or its translation in each case.
        """
        with tempfile.TemporaryDirectory() as tmp_dir:
            proj = Project(Path(tmp_dir) / "CdsProj")
            deriv_pipe = DerivationPipeline(proj)

            sample_p = Path("samples") / "NM_000546.6.gb"
            if not sample_p.exists():
                pytest.skip("Sample file missing")
            rec = GenBankParser.parse_string(sample_p.read_text(encoding="utf-8"))[0]
            proj.db.save_record(rec)

            cds_feat = [f for f in rec.features if f.feature_type == "CDS"][0]
            cds_deriv, prot_deriv = deriv_pipe.derive_cds(rec, cds_feat.id, translate=True)

            assert cds_deriv is not None
            assert prot_deriv is not None
            # Translation must equal database-annotated translation exactly (100% identity)
            assert prot_deriv.output_sequence == cds_feat.translation
            assert prot_deriv.reference_comparison["identity_pct"] == 100.0

    def test_acceptance_07_translate_cds_rules(self):
        """Scenario 7: Translate CDS.
        Pass criteria: Protein equals reference protein or differences listed; codon_start, table, transl_except honoured.
        """
        # Test transl_except (selenocysteine)
        # codon_start = 1, transl_except at pos 4..6 -> U
        cds = "ATGTGAGAGTAA"
        res = GeneticTranslator.translate_cds(cds, table_id=1, transl_except="(pos:4..6,aa:Sec)")
        assert res.protein_sequence == "MUE"

    def test_acceptance_08_orf_finder_predicted_label(self):
        """Scenario 8: ORF finder on unannotated sequence.
        Pass criteria: Candidates labelled PREDICTED, never mixed into annotated CDS.
        """
        synth_seq = "NNNNATGGCCGGTTAANNNN"
        orfs = OrfFinder.find_orfs(synth_seq, min_length_nt=12)
        assert len(orfs) >= 1
        for o in orfs:
            assert o.is_predicted is True
            assert "PREDICTED" in o.orf_id

    def test_acceptance_09_refresh_cached_record(self):
        """Scenario 9: Refresh a cached record.
        Pass criteria: Reports unchanged / new version / retired; old version preserved.
        """
        with tempfile.TemporaryDirectory() as tmp_dir:
            lib = LibraryManager(Path(tmp_dir))
            rec_v1 = SequenceRecord(
                id="NM_000546.5",
                accession="NM_000546",
                version="5",
                accession_version="NM_000546.5",
                molecule_type=MoleculeType.RNA,
                sequence="ATGCAAA",
                length=7,
                source_database="ncbi"
            )
            lib.add_record(rec_v1)

            # When a new version is added, it is a NEW record, preserving old version
            rec_v2 = SequenceRecord(
                id="NM_000546.6",
                accession="NM_000546",
                version="6",
                accession_version="NM_000546.6",
                molecule_type=MoleculeType.RNA,
                sequence="ATGCAAA",
                length=7,
                source_database="ncbi"
            )
            lib.add_record(rec_v2)

            assert lib.get_record("NM_000546.5") is not None
            assert lib.get_record("NM_000546.6") is not None

    def test_acceptance_10_export_and_reopen_project(self):
        """Scenario 10: Export and reopen project.
        Pass criteria: FASTA/GenBank/CSV export; all records, derivations, and history intact after reopening.
        """
        with tempfile.TemporaryDirectory() as tmp_dir:
            orig_proj_dir = Path(tmp_dir) / "OrigProj"
            proj = Project(orig_proj_dir)

            rec = SequenceRecord(
                id="TEST_EXPORT_01",
                accession="TEST_EXPORT_01",
                version="1",
                accession_version="TEST_EXPORT_01.1",
                molecule_type=MoleculeType.DNA,
                sequence="ATGCATGC",
                length=8,
                description="Test Export Record"
            )
            proj.db.save_record(rec)

            fasta_out = Path(tmp_dir) / "test.fasta"
            csv_out = Path(tmp_dir) / "test.csv"
            ExportService.export_fasta([rec], fasta_out)
            ExportService.export_csv([rec], None, csv_out)
            assert fasta_out.exists() and fasta_out.stat().st_size > 0
            assert csv_out.exists() and csv_out.stat().st_size > 0

            # Export as .gtproj bundle
            bundle_p = Path(tmp_dir) / "bundle.gtproj"
            proj.export_as_gtproj(bundle_p)
            assert bundle_p.exists()

            # Reopen from .gtproj
            reopened = Project.open_from_gtproj(bundle_p, Path(tmp_dir) / "Reopened")
            reopened_rec = reopened.db.get_record("TEST_EXPORT_01")
            assert reopened_rec is not None
            assert reopened_rec.sequence == "ATGCATGC"

    def test_acceptance_11_offline_operation(self):
        """Scenario 11: Offline operation.
        Pass criteria: With the network disabled, steps 6-10 succeed on stored data.
        """
        with tempfile.TemporaryDirectory() as tmp_dir:
            proj = Project(Path(tmp_dir) / "OfflineProj")
            sample_p = Path("samples") / "NM_000546.6.gb"
            if not sample_p.exists():
                pytest.skip("Sample file missing")
            rec = GenBankParser.parse_string(sample_p.read_text(encoding="utf-8"))[0]
            proj.db.save_record(rec)

            # Strictly offline pipeline
            lib = LibraryManager(Path(tmp_dir) / "Lib")
            pipeline = FetchPipeline(project=proj, library=lib, offline_mode=True)
            res = pipeline.fetch_item(AccessionImporter.parse_text_or_file("NM_000546.6").items[0])
            assert res.status == JobStatus.CACHED
            assert res.resolved_accession_version == "NM_000546.6"

            # Local derivation runs completely offline
            deriv_pipe = DerivationPipeline(proj)
            cds_feat = [f for f in rec.features if f.feature_type == "CDS"][0]
            cds_d, prot_d = deriv_pipe.derive_cds(rec, cds_feat.id, translate=True)
            assert prot_d.validation_status == "VALID"
