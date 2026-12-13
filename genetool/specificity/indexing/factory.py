"""Backend factory and dependency manager for primer search engines."""

from __future__ import annotations
import logging
from typing import Dict, List, Optional, Tuple

from genetool.specificity.indexing.base import BaseSearchBackend
from genetool.specificity.indexing.blast_backend import BlastSearchBackend
from genetool.specificity.indexing.kmer_backend import (
    KmerSearchBackend,
    MAX_KMER_REFERENCE_BP,
)
from genetool.specificity.models import ReferenceGenomeMetadata

logger = logging.getLogger(__name__)


class SearchBackendFactory:
    """Manages available sequence search engines and selects optimal backend."""

    LARGE_REFERENCE_BP_THRESHOLD = MAX_KMER_REFERENCE_BP

    @staticmethod
    def get_available_backends() -> List[Dict[str, str]]:
        """Returns metadata and availability status of all supported search engines."""
        backends_info = []

        # 1. BLAST+ Backend
        blast = BlastSearchBackend()
        b_avail, b_msg = blast.is_available()
        backends_info.append({
            "id": blast.backend_id,
            "name": blast.name,
            "version": blast.version,
            "available": b_avail,
            "status_message": b_msg,
            "recommended": b_avail,
            "description": "NCBI BLAST+ 64-bit engine optimized for short-sequence alignments on complete genomes."
        })

        # 2. Native K-mer Backend
        kmer = KmerSearchBackend()
        k_avail, k_msg = kmer.is_available()
        backends_info.append({
            "id": kmer.backend_id,
            "name": kmer.name,
            "version": kmer.version,
            "available": k_avail,
            "status_message": k_msg,
            "recommended": not b_avail,
            "description": "Pure-Python / NumPy seed-and-extend indexer. Zero external dependencies, 100% native on Windows 11."
        })

        return backends_info

    @classmethod
    def create_backend(
        cls,
        backend_type: str = "auto",
        reference_meta: Optional[ReferenceGenomeMetadata] = None,
    ) -> BaseSearchBackend:
        """Instantiates selected backend.

        'auto' selects BLAST+ whenever available (and always requires it for
        references exceeding LARGE_REFERENCE_BP_THRESHOLD). Never silently
        degrades when an explicit backend is unavailable or the reference is
        too large for the native K-mer backend.
        """
        is_large = bool(
            reference_meta is not None
            and (getattr(reference_meta, "total_bp", 0) or 0) > cls.LARGE_REFERENCE_BP_THRESHOLD
        )

        if backend_type == "blastn":
            blast = BlastSearchBackend()
            avail, msg = blast.is_available()
            if not avail:
                raise RuntimeError(f"NCBI BLAST+ backend requested but unavailable: {msg}")
            return blast

        if backend_type == "kmer":
            kmer = KmerSearchBackend()
            if reference_meta is not None:
                KmerSearchBackend.estimate_and_check_capacity(reference_meta)
            return kmer

        # "auto" mode: prefer BLAST+ if available
        blast = BlastSearchBackend()
        avail, msg = blast.is_available()
        if avail:
            return blast

        if is_large:
            raise RuntimeError(
                f"Reference '{reference_meta.name}' ({reference_meta.total_bp:,} bp) is too large "
                f"for the Native K-mer backend, and NCBI BLAST+ is not available ({msg}). "
                "Please install NCBI BLAST+ to screen large genomes."
            )

        return KmerSearchBackend()
