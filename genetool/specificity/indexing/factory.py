"""Backend factory and dependency manager for primer search engines."""

from __future__ import annotations
import logging
from typing import Dict, List, Optional, Tuple

from genetool.specificity.indexing.base import BaseSearchBackend
from genetool.specificity.indexing.blast_backend import BlastSearchBackend
from genetool.specificity.indexing.kmer_backend import KmerSearchBackend

logger = logging.getLogger(__name__)


class SearchBackendFactory:
    """Manages available sequence search engines and selects optimal backend."""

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

    @staticmethod
    def create_backend(backend_type: str = "auto") -> BaseSearchBackend:
        """Instantiates selected backend. 'auto' selects BLAST+ if available, else Kmer."""
        if backend_type == "blastn":
            blast = BlastSearchBackend()
            avail, msg = blast.is_available()
            if not avail:
                logger.warning(f"BLAST+ requested but not available ({msg}). Falling back to Native K-mer.")
                return KmerSearchBackend()
            return blast

        if backend_type == "kmer":
            return KmerSearchBackend()

        # "auto" mode: prefer BLAST+ if available, else Native K-mer
        blast = BlastSearchBackend()
        avail, _ = blast.is_available()
        if avail:
            return blast
        return KmerSearchBackend()
