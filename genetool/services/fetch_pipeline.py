"""Batch sequence retrieval pipeline with caching, resume, pause/cancel, and offline support."""

from __future__ import annotations
import logging
import threading
import time
from datetime import datetime, timezone
from typing import Callable, List, Optional
from genetool.core.models import (
    CandidateOption,
    ErrorCode,
    JobItem,
    JobStatus,
    MoleculeType,
    SequenceRecord,
    TargetChoice,
)
from genetool.providers.ncbi import NCBIProvider
from genetool.providers.resolution import ResolutionPolicy
from genetool.providers.uniprot import UniProtProvider
from genetool.services.library_service import LibraryService
from genetool.storage.library import LibraryManager
from genetool.storage.project import Project

logger = logging.getLogger(__name__)


class FetchPipeline:
    """Manages batch retrieval with progress events, caching, pause, cancel, and offline support."""

    def __init__(
        self,
        project: Project,
        library: Optional[LibraryManager] = None,
        ncbi_provider: Optional[NCBIProvider] = None,
        uniprot_provider: Optional[UniProtProvider] = None,
        offline_mode: bool = False,
        rna_as_u: bool = True,
    ):
        self.project = project
        self.library = library or LibraryManager()
        self.ncbi = ncbi_provider or NCBIProvider()
        self.uniprot = uniprot_provider or UniProtProvider()
        self.resolver = ResolutionPolicy(self.ncbi, self.uniprot)
        self.offline_mode = offline_mode
        self.rna_as_u = rna_as_u

        self._is_paused = False
        self._is_cancelled = False
        self._lock = threading.Lock()

    def set_offline_mode(self, enabled: bool) -> None:
        self.offline_mode = enabled

    def pause(self) -> None:
        with self._lock:
            self._is_paused = True

    def resume(self) -> None:
        with self._lock:
            self._is_paused = False

    def cancel(self) -> None:
        with self._lock:
            self._is_cancelled = True

    def is_paused(self) -> bool:
        with self._lock:
            return self._is_paused

    def is_cancelled(self) -> bool:
        with self._lock:
            return self._is_cancelled

    def run_batch(
        self,
        items: List[JobItem],
        on_item_updated: Optional[Callable[[JobItem], None]] = None,
        on_progress: Optional[Callable[[int, int], None]] = None,
    ) -> List[JobItem]:
        """Executes batch retrieval sequentially or resumed.
        Skips already completed/cached items.
        """
        self._is_cancelled = False
        self._is_paused = False
        total = len(items)

        for idx, item in enumerate(items, start=1):
            if self.is_cancelled():
                if item.status == JobStatus.PENDING:
                    item.status = JobStatus.CANCELLED
                    item.error_code = ErrorCode.CANCELLED
                    item.error_details = "Batch was cancelled by user."
                    if on_item_updated:
                        on_item_updated(item)
                continue

            while self.is_paused() and not self.is_cancelled():
                time.sleep(0.2)

            if self.is_cancelled():
                continue

            # Resume logic: do not re-download if already completed or cached
            if item.status in (JobStatus.COMPLETED, JobStatus.CACHED):
                if on_progress:
                    on_progress(idx, total)
                continue

            # Skip failed items that were malformed at import time unless retried
            if item.status == JobStatus.FAILED and item.error_code == ErrorCode.MALFORMED:
                if on_progress:
                    on_progress(idx, total)
                continue

            # Execute fetch
            self.fetch_item(item)
            if on_item_updated:
                on_item_updated(item)
            if on_progress:
                on_progress(idx, total)

        return items

    def fetch_item(self, item: JobItem) -> JobItem:
        """Processes a single JobItem: checks cache, then resolves online if allowed."""
        item.status = JobStatus.FETCHING

        # 1. Check local Project and Library cache
        acc_token = item.cleaned_accession
        cached_rec = self.project.db.get_record(acc_token)
        if not cached_rec:
            cached_rec = self.library.get_record(acc_token)

        if cached_rec:
            # Found in cache
            item.status = JobStatus.CACHED
            item.source = "cached"
            item.resolved_accession_version = cached_rec.accession_version
            item.database = cached_rec.source_database
            item.organism = cached_rec.organism
            item.description = cached_rec.description
            item.molecule_type = cached_rec.molecule_type
            item.length = cached_rec.length
            item.retrieved_at = cached_rec.retrieved_at or datetime.now(timezone.utc)
            item.record_id = cached_rec.id
            item.error_code = None
            item.error_details = None
            # Ensure it is saved in current project if loaded from library
            self.project.db.save_record(cached_rec)
            return item

        # 2. Check if offline mode is enabled
        if self.offline_mode:
            item.status = JobStatus.FAILED
            item.error_code = ErrorCode.NETWORK_FAILURE
            item.error_details = "Offline mode enabled: remote retrieval is disabled and record is not in local cache."
            item.suggested_action = "Disable Offline switch in Settings to download from NCBI/UniProt."
            item.source = "local"
            return item

        # 3. Resolve via online resolution policy
        try:
            fetch_res = self.resolver.resolve(
                accession=acc_token,
                target_choice=item.target_choice,
                rna_as_u=self.rna_as_u
            )

            if fetch_res.success and fetch_res.record:
                rec = fetch_res.record
                rec.retrieved_at = datetime.now(timezone.utc)

                # Save raw bytes byte-for-byte in project and library
                if fetch_res.raw_bytes:
                    raw_name = fetch_res.raw_filename or f"{rec.accession_version}.txt"
                    _, chk = self.project.raw_store.store_raw(raw_name, fetch_res.raw_bytes)
                    self.library.raw_store.store_raw(raw_name, fetch_res.raw_bytes)
                    rec.checksum_sha256 = chk
                    rec.raw_filename = raw_name

                # Store record in SQLite
                self.project.db.save_record(rec)
                self.library.db.save_record(rec)
                try:
                    svc = LibraryService()
                    if svc._manager is None:
                        svc.initialize(self.library)
                    svc.add_record(rec)
                except Exception as e:
                    logger.warning("Failed to sync fetched record %s to LibraryService: %s", rec.accession_version, e)

                item.status = JobStatus.COMPLETED
                item.source = "remote"
                item.resolved_accession_version = rec.accession_version
                item.database = rec.source_database
                item.organism = rec.organism
                item.description = rec.description
                item.molecule_type = rec.molecule_type
                item.length = rec.length
                item.retrieved_at = rec.retrieved_at
                item.record_id = rec.id
                item.error_code = None
                item.error_details = None
                item.suggested_action = None

            elif fetch_res.error_code == ErrorCode.AMBIGUOUS:
                # Multiple candidates found
                item.status = JobStatus.NEEDS_CHOICE
                item.error_code = ErrorCode.AMBIGUOUS
                item.error_details = fetch_res.error_message
                item.suggested_action = fetch_res.suggested_action
                item.candidates = fetch_res.candidates
                item.database = fetch_res.database
                item.source = "remote"

            elif fetch_res.is_too_large:
                item.status = JobStatus.FAILED
                item.error_code = ErrorCode.TOO_LARGE
                item.error_details = fetch_res.error_message
                item.suggested_action = fetch_res.suggested_action
                item.length = fetch_res.size_bytes
                item.source = "remote"

            else:
                item.status = JobStatus.FAILED
                item.error_code = fetch_res.error_code or ErrorCode.NETWORK_FAILURE
                item.error_details = fetch_res.error_message or "Unknown retrieval error"
                item.suggested_action = fetch_res.suggested_action or "Check accession spelling and try again."
                item.source = "remote"

        except Exception as e:
            logger.exception(f"Unexpected error fetching {acc_token}: {e}")
            item.status = JobStatus.FAILED
            item.error_code = ErrorCode.PARSE_ERROR
            item.error_details = f"Processing error: {str(e)}"
            item.suggested_action = "Review system logs for stack trace."
            item.source = "remote"

        return item

    def resolve_candidate(self, item: JobItem, selected_candidate: CandidateOption) -> JobItem:
        """Applies user choice to an item in NEEDS_CHOICE status and fetches the selected candidate."""
        item.cleaned_accession = selected_candidate.accession
        item.status = JobStatus.PENDING
        item.candidates = []
        return self.fetch_item(item)
