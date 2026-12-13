"""Qt Background workers for retrieval and heavy local derivations."""

from __future__ import annotations
import logging
from typing import List, Optional
from PySide6.QtCore import QObject, QThread, Signal
from genetool.core.models import JobItem
from genetool.services.fetch_pipeline import FetchPipeline

logger = logging.getLogger(__name__)


class FetchWorker(QThread):
    """Background QThread worker executing the FetchPipeline."""

    item_updated = Signal(int, object)  # (row_index, JobItem)
    progress = Signal(int, int)          # (completed, total)
    batch_finished = Signal(list)        # list of JobItems
    large_record_detected = Signal(int, object, int)  # (row_index, JobItem, size_bytes)
    error_occurred = Signal(str)

    def __init__(self, pipeline: FetchPipeline, items: List[JobItem], parent: Optional[QObject] = None):
        super().__init__(parent)
        self.pipeline = pipeline
        self.items = items
        self._prompt_response = None

    def set_prompt_response(self, item: JobItem) -> None:
        self._prompt_response = item

    def run(self) -> None:
        try:
            total = len(self.items)

            def on_item_updated(item: JobItem) -> None:
                # Find index
                try:
                    idx = self.items.index(item)
                    self.item_updated.emit(idx, item)
                except ValueError:
                    pass

            def on_progress(done: int, tot: int) -> None:
                self.progress.emit(done, tot)

            results = self.pipeline.run_batch(
                items=self.items,
                on_item_updated=on_item_updated,
                on_progress=on_progress
            )
            self.batch_finished.emit(results)
        except Exception as e:
            logger.exception(f"FetchWorker crashed: {e}")
            self.error_occurred.emit(str(e))

    def pause(self) -> None:
        self.pipeline.pause()

    def resume(self) -> None:
        self.pipeline.resume()

    def cancel(self) -> None:
        self.pipeline.cancel()


class AlignmentWorker(QThread):
    """Background QThread worker executing sequence alignment with genuine progress tracking."""

    stage_updated = Signal(str, int, int)  # (stage_name, current_step, total_steps)
    finished = Signal(object)              # AlignmentResult
    error_occurred = Signal(str)           # Error message

    def __init__(
        self,
        records: List[object],
        method: str = "progressive",
        gap_penalty: float = -2.0,
        parent: Optional[QObject] = None,
    ):
        super().__init__(parent)
        self.records = records
        self.method = method
        self.gap_penalty = gap_penalty

    def run(self) -> None:
        try:
            from genetool.core.alignment import SequenceAligner
            from genetool.core.phylo_adapter import align as skbio_align

            def on_progress(cur: int, tot: int, msg: str) -> None:
                self.stage_updated.emit(msg, cur, tot)

            if self.method == "codon":
                aligner = SequenceAligner(gap_open=self.gap_penalty, gap_penalty=self.gap_penalty)
                res = aligner.codon_aware_alignment(self.records, on_progress=on_progress)
            else:
                res = skbio_align(self.records, on_progress=on_progress)

            self.finished.emit(res)
        except Exception as e:
            logger.exception(f"AlignmentWorker failed: {e}")
            self.error_occurred.emit(str(e))

