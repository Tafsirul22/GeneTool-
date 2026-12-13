"""Background job queue and executor optimized for 8 GB RAM systems."""

from __future__ import annotations
import logging
import queue
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class JobTask(BaseModel):
    task_id: str
    name: str
    func: Any  # Callable
    args: list = Field(default_factory=list)
    kwargs: dict = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class BackgroundJobRunner:
    """Manages sequential execution of heavy jobs to guarantee memory limits on 8 GB RAM systems."""

    def __init__(self, max_concurrent: int = 1):
        self.max_concurrent = max_concurrent
        self._task_queue: queue.Queue = queue.Queue()
        self._worker_thread: Optional[threading.Thread] = None
        self._running = False
        self._current_task: Optional[JobTask] = None
        self._lock = threading.Lock()

    def start(self) -> None:
        with self._lock:
            if not self._running:
                self._running = True
                self._worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
                self._worker_thread.start()

    def stop(self) -> None:
        with self._lock:
            self._running = False
        self._task_queue.put(None)  # Sentinel to wake up thread
        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=2.0)

    def submit_job(
        self,
        task_id: str,
        name: str,
        func: Callable[..., Any],
        *args: Any,
        **kwargs: Any
    ) -> JobTask:
        task = JobTask(
            task_id=task_id,
            name=name,
            func=func,
            args=list(args),
            kwargs=kwargs
        )
        self._task_queue.put(task)
        return task

    def get_current_task(self) -> Optional[JobTask]:
        with self._lock:
            return self._current_task

    def _worker_loop(self) -> None:
        while self._running:
            try:
                task = self._task_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            if task is None or not self._running:
                break

            with self._lock:
                self._current_task = task

            logger.info(f"Starting job: {task.name} ({task.task_id})")
            try:
                task.func(*task.args, **task.kwargs)
                logger.info(f"Job completed successfully: {task.name}")
            except Exception as e:
                logger.exception(f"Job failed with error: {task.name}: {e}")
            finally:
                with self._lock:
                    self._current_task = None
                self._task_queue.task_done()
