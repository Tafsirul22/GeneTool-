"""Abstract base class and protocol for sequence search backends."""

from __future__ import annotations
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from genetool.specificity.models import (
    PrimerHit,
    PrimerRecord,
    ReferenceGenomeMetadata,
    SearchConfiguration,
)


class BaseSearchBackend(ABC):
    """Abstract interface for local genome search and indexing backends."""

    backend_id: str = "base"
    name: str = "Base Backend"
    version: str = "1.0.0"

    @abstractmethod
    def is_available(self) -> Tuple[bool, str]:
        """Checks if required binaries, libraries, or dependencies are present."""
        pass

    @abstractmethod
    def build_index(
        self,
        reference_meta: ReferenceGenomeMetadata,
        output_dir: Path,
        force_rebuild: bool = False,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
    ) -> Path:
        """Builds a persistent search index for the specified reference genome."""
        pass

    @abstractmethod
    def validate_index(
        self,
        reference_meta: ReferenceGenomeMetadata,
        index_dir: Path,
    ) -> Tuple[bool, str]:
        """Validates that existing index matches reference checksum and configuration."""
        pass

    @abstractmethod
    def search_primers(
        self,
        primers: List[PrimerRecord],
        reference_meta: ReferenceGenomeMetadata,
        index_dir: Path,
        config: SearchConfiguration,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
    ) -> List[PrimerHit]:
        """Executes genome-wide binding-site discovery for a list of primers."""
        pass
