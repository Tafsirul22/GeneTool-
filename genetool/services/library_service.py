"""Centralized data-access service. All modules access library records through this singleton.
Never hold large sequences in memory across modules - pass record IDs."""

from __future__ import annotations
import logging
import threading
from pathlib import Path
from typing import Callable, List, Optional
from genetool.core.models import SequenceRecord
from genetool.storage.library import LibraryManager

logger = logging.getLogger(__name__)


class LibraryService:
    """Thread-safe singleton wrapping LibraryManager with change notification."""
    _instance: Optional['LibraryService'] = None
    _lock = threading.Lock()

    def __new__(cls) -> 'LibraryService':
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._initialized = True
        self._manager: Optional[LibraryManager] = None
        self._listeners: List[Callable[[], None]] = []

    def initialize(self, manager: LibraryManager) -> None:
        self._manager = manager

    @property
    def manager(self) -> LibraryManager:
        if self._manager is None:
            self._manager = LibraryManager()
        return self._manager

    def add_listener(self, callback: Callable[[], None]) -> None:
        if callback not in self._listeners:
            self._listeners.append(callback)

    def remove_listener(self, callback: Callable[[], None]) -> None:
        self._listeners = [c for c in self._listeners if c != callback]

    def notify_changed(self) -> None:
        for cb in self._listeners:
            try:
                cb()
            except Exception as e:
                # Listener UI may have been closed/destroyed
                logger.warning("LibraryService listener callback failed: %s", e)

    def add_record(self, record: SequenceRecord, raw_bytes: Optional[bytes] = None) -> None:
        self.manager.add_record(record, raw_bytes)
        self.notify_changed()

    def get_record(self, record_id: str) -> Optional[SequenceRecord]:
        return self.manager.get_record(record_id)

    def search_records(self, query: Optional[str] = None, molecule_type: Optional[str] = None, limit: int = 1000) -> List[SequenceRecord]:
        return self.manager.search_records(query=query, molecule_type=molecule_type, limit=limit)

    def count_records(self) -> int:
        try:
            return len(self.search_records(limit=99999))
        except Exception:
            return 0
