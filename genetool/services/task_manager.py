"""Universal background task management system with progress tracking and cancellation."""

from __future__ import annotations
import inspect
import logging
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Dict, List, Optional
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

logger = logging.getLogger(__name__)


class TaskState(str, Enum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


@dataclass
class TaskProgress:
    task_id: str
    name: str
    state: TaskState = TaskState.QUEUED
    percent: Optional[float] = None   # None = indeterminate
    current: int = 0
    total: int = 0
    stage: str = ""
    elapsed_seconds: float = 0.0
    eta_seconds: Optional[float] = None
    error: str = ""
    result: Any = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    log_lines: List[str] = field(default_factory=list)

    def log(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_lines.append(f"[{ts}] {msg}")


class TaskSignals(QObject):
    progress_updated = Signal(object)   # TaskProgress
    task_finished = Signal(object)      # TaskProgress


class BackgroundTask(QRunnable):
    """Generic background task that runs a callable and reports progress."""

    def __init__(
        self,
        task_id: str,
        name: str,
        fn: Callable,
    ) -> None:
        super().__init__()
        self.task_id = task_id
        self.name = name
        self.fn = fn
        self.signals = TaskSignals()
        self._cancelled = threading.Event()
        self.progress = TaskProgress(task_id=task_id, name=name)

    def cancel(self) -> None:
        self._cancelled.set()
        self.progress.state = TaskState.CANCELLED

    def is_cancelled(self) -> bool:
        return self._cancelled.is_set()

    def _update(self, prog: TaskProgress) -> None:
        self.signals.progress_updated.emit(prog)

    @Slot()
    def run(self) -> None:
        self.progress.state = TaskState.RUNNING
        self.progress.started_at = datetime.now(timezone.utc)
        self.progress.log(f"Started: {self.name}")
        self._update(self.progress)
        t0 = time.monotonic()
        try:
            try:
                sig = inspect.signature(self.fn)
                num_params = len(sig.parameters)
            except Exception:
                num_params = 2

            if num_params >= 2:
                result = self.fn(self._update, self._cancelled)
            elif num_params == 1:
                result = self.fn(self._update)
            else:
                result = self.fn()

            if self._cancelled.is_set():
                self.progress.state = TaskState.CANCELLED
                self.progress.log("Task cancelled by user.")
            else:
                self.progress.state = TaskState.COMPLETED
                self.progress.result = result
                self.progress.percent = 100.0
                self.progress.log("Task completed successfully.")
        except Exception as e:
            self.progress.state = TaskState.FAILED
            self.progress.error = str(e)
            self.progress.log(f"ERROR: {e}")
            logger.exception(f"Task {self.name} failed: {e}")
        finally:
            self.progress.finished_at = datetime.now(timezone.utc)
            elapsed = time.monotonic() - t0
            self.progress.elapsed_seconds = elapsed
            self._update(self.progress)
            self.signals.task_finished.emit(self.progress)


class AppTaskManager(QObject):
    """Central task registry. Singleton accessible from any module."""

    _instance: Optional['AppTaskManager'] = None

    task_progress = Signal(object)   # TaskProgress
    task_finished = Signal(object)   # TaskProgress

    def __new__(cls) -> 'AppTaskManager':
        if cls._instance is None:
            # Must be created on main thread
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        if hasattr(self, '_init_done'):
            return
        super().__init__()
        self._init_done = True
        self._pool = QThreadPool.globalInstance()
        self._pool.setMaxThreadCount(4)
        self._tasks: Dict[str, BackgroundTask] = {}

    def submit(
        self,
        name: str,
        fn: Callable,
        on_progress: Optional[Callable] = None,
        on_finished: Optional[Callable] = None,
    ) -> str:
        task_id = str(uuid.uuid4())[:8]
        task = BackgroundTask(task_id=task_id, name=name, fn=fn)

        task.signals.progress_updated.connect(self.task_progress)
        task.signals.task_finished.connect(self.task_finished)
        if on_progress:
            task.signals.progress_updated.connect(on_progress)
        if on_finished:
            task.signals.task_finished.connect(on_finished)

        self._tasks[task_id] = task
        self._pool.start(task)
        return task_id

    def cancel(self, task_id: str) -> None:
        if task_id in self._tasks:
            self._tasks[task_id].cancel()

    def get_all(self) -> List[TaskProgress]:
        return [t.progress for t in self._tasks.values()]

    def get_running(self) -> List[TaskProgress]:
        return [t.progress for t in self._tasks.values() if t.progress.state == TaskState.RUNNING]
