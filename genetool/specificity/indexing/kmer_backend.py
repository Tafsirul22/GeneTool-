"""Native Python/NumPy K-mer Indexing and Search Backend for GeneTool.

Provides high-speed, zero-dependency sequence search on Windows 11.
Indexes reference chromosomes using k-mer seed tables with seed-and-extend verification.
"""

from __future__ import annotations
import collections
import gzip
import json
import logging
import pickle
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Generator, List, Optional, Set, Tuple

import numpy as np

from genetool.specificity.indexing.base import BaseSearchBackend
from genetool.specificity.models import (
    PrimerHit,
    PrimerRecord,
    ReferenceGenomeMetadata,
    SearchConfiguration,
)
from genetool.specificity.reference_manager import open_fasta_stream
from genetool.storage.paths import normalize_long_path

logger = logging.getLogger(__name__)

COMPLEMENT = str.maketrans("ACGTURYKMSWBDHVNacgturykmswbdhvn", "TGCAAYRMKWSVHDBNtgcaayrmkwsvhdbn")


def revcomp(seq: str) -> str:
    """Returns reverse complement of DNA sequence."""
    return seq.translate(COMPLEMENT)[::-1]


class KmerSearchBackend(BaseSearchBackend):
    """Pure-Python / NumPy K-mer Seed-and-Extend search backend."""

    backend_id: str = "kmer"
    name: str = "Native K-mer Index Engine (Pure Python / NumPy)"
    version: str = "1.2.0-native"

    def __init__(self, kmer_size: int = 11):
        self.kmer_size = kmer_size

    def is_available(self) -> Tuple[bool, str]:
        # Always available as long as Python and NumPy are present
        return True, "Native K-mer engine is fully available."

    def build_index(
        self,
        reference_meta: ReferenceGenomeMetadata,
        output_dir: Path,
        force_rebuild: bool = False,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
    ) -> Path:
        output_dir = normalize_long_path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        index_file = output_dir / "kmer_index.pkl"
        manifest_path = output_dir / "index_manifest.json"

        if not force_rebuild and manifest_path.exists() and index_file.exists():
            is_valid, _ = self.validate_index(reference_meta, output_dir)
            if is_valid:
                if progress_callback:
                    progress_callback(100.0, "Reusing validated Native K-mer index.")
                return output_dir

        ref_path = normalize_long_path(Path(reference_meta.file_path))
        if not ref_path.exists():
            raise FileNotFoundError(f"Reference file not found: {ref_path}")

        if progress_callback:
            progress_callback(5.0, "Parsing reference contigs for K-mer indexing...")

        contigs: Dict[str, str] = {}
        curr_id = ""
        curr_seq: List[str] = []

        with open_fasta_stream(ref_path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                if line.startswith(">"):
                    if curr_id and curr_seq:
                        contigs[curr_id] = "".join(curr_seq).upper()
                    # Strip header to accession or first token
                    curr_id = line[1:].split()[0].split("|")[0]
                    curr_seq = []
                else:
                    curr_seq.append(line)

            if curr_id and curr_seq:
                contigs[curr_id] = "".join(curr_seq).upper()

        if progress_callback:
            progress_callback(25.0, f"Indexing {len(contigs)} contigs with {self.kmer_size}-mers...")

        # Build k-mer hash table: kmer -> list of (contig_name, 0_based_pos)
        kmer_table: Dict[str, List[Tuple[str, int]]] = collections.defaultdict(list)
        total_contigs = len(contigs)
        k = self.kmer_size

        for c_idx, (c_name, c_seq) in enumerate(contigs.items()):
            if is_cancelled and is_cancelled():
                raise InterruptedError("Indexing cancelled by user.")

            seq_len = len(c_seq)
            for i in range(seq_len - k + 1):
                sub = c_seq[i : i + k]
                if "N" not in sub:
                    kmer_table[sub].append((c_name, i))

            if progress_callback and total_contigs > 0:
                pct = 25.0 + ((c_idx + 1) / total_contigs) * 60.0
                progress_callback(pct, f"Indexed contig {c_idx+1}/{total_contigs}: {c_name}...")

        if progress_callback:
            progress_callback(88.0, "Serializing index structure to disk...")

        # Store index and contig sequences
        index_data = {
            "kmer_size": self.kmer_size,
            "contigs": contigs,
            "kmer_table": dict(kmer_table),
        }
        with open(index_file, "wb") as f_out:
            pickle.dump(index_data, f_out, protocol=pickle.HIGHEST_PROTOCOL)

        manifest = {
            "backend": self.backend_id,
            "backend_version": self.version,
            "reference_name": reference_meta.name,
            "reference_sha256": reference_meta.sha256,
            "kmer_size": self.kmer_size,
            "total_contigs": len(contigs),
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        with open(manifest_path, "w", encoding="utf-8") as f_man:
            json.dump(manifest, f_man, indent=2)

        if progress_callback:
            progress_callback(100.0, "Native K-mer index successfully generated.")

        return output_dir

    def validate_index(
        self,
        reference_meta: ReferenceGenomeMetadata,
        index_dir: Path,
    ) -> Tuple[bool, str]:
        index_dir = normalize_long_path(index_dir)
        manifest_path = index_dir / "index_manifest.json"
        index_file = index_dir / "kmer_index.pkl"

        if not manifest_path.exists() or not index_file.exists():
            return False, "Index files or manifest missing."

        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if data.get("backend") != self.backend_id:
                return False, f"Backend mismatch: {data.get('backend')}"
            if reference_meta.sha256 and data.get("reference_sha256"):
                if data.get("reference_sha256").lower() != reference_meta.sha256.lower():
                    return False, "Reference genome SHA-256 does not match index manifest."
            return True, "Native K-mer index is valid and up to date."
        except Exception as e:
            return False, f"Error validating index: {e}"

    def search_primers(
        self,
        primers: List[PrimerRecord],
        reference_meta: ReferenceGenomeMetadata,
        index_dir: Path,
        config: SearchConfiguration,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
    ) -> List[PrimerHit]:
        index_dir = normalize_long_path(index_dir)
        index_file = index_dir / "kmer_index.pkl"

        if not index_file.exists():
            raise FileNotFoundError(f"Index file missing: {index_file}")

        if progress_callback:
            progress_callback(5.0, "Loading K-mer index into memory...")

        with open(index_file, "rb") as f_in:
            data = pickle.load(f_in)

        contigs: Dict[str, str] = data["contigs"]
        kmer_table: Dict[str, List[Tuple[str, int]]] = data["kmer_table"]
        k = data.get("kmer_size", self.kmer_size)

        hits: List[PrimerHit] = []
        total_primers = len(primers)

        for p_idx, primer in enumerate(primers):
            if is_cancelled and is_cancelled():
                raise InterruptedError("Search cancelled by user.")

            p_seq = primer.sequence.upper()
            p_len = len(p_seq)
            p_rc = revcomp(p_seq)

            # Generate seeds for both forward and reverse complement
            # To catch up to max_mismatches mismatches, we sample seeds spaced evenly
            # By pigeonhole principle, if max_mismatches = M, splitting primer into (M + 1) non-overlapping
            # segments guarantees at least one segment has 0 mismatches.
            num_seeds = config.max_mismatches + 1
            seed_len = min(k, p_len // num_seeds)
            if seed_len < 6:
                seed_len = 6

            # Seed intervals: 5' end, middle seeds, and 3' end
            seed_positions = [i * (p_len - seed_len) // max(1, num_seeds - 1) for i in range(num_seeds)]

            candidate_locations: Set[Tuple[str, int, str]] = set()  # (contig, 0_based_start, strand)

            for s_pos in seed_positions:
                # Forward seed
                seed_fwd = p_seq[s_pos : s_pos + seed_len]
                # Look up in kmer table (if seed_len < k, match prefixes)
                if seed_len == k and seed_fwd in kmer_table:
                    for c_name, c_pos in kmer_table[seed_fwd]:
                        genomic_p_start = c_pos - s_pos
                        if genomic_p_start >= 0:
                            candidate_locations.add((c_name, genomic_p_start, "+"))
                elif seed_len < k:
                    # Scan table keys that start with seed_fwd
                    for km, locs in kmer_table.items():
                        if km.startswith(seed_fwd):
                            for c_name, c_pos in locs:
                                genomic_p_start = c_pos - s_pos
                                if genomic_p_start >= 0:
                                    candidate_locations.add((c_name, genomic_p_start, "+"))

                # Reverse complement seed
                seed_rev = p_rc[s_pos : s_pos + seed_len]
                if seed_len == k and seed_rev in kmer_table:
                    for c_name, c_pos in kmer_table[seed_rev]:
                        genomic_p_start = c_pos - s_pos
                        if genomic_p_start >= 0:
                            candidate_locations.add((c_name, genomic_p_start, "-"))
                elif seed_len < k:
                    for km, locs in kmer_table.items():
                        if km.startswith(seed_rev):
                            for c_name, c_pos in locs:
                                genomic_p_start = c_pos - s_pos
                                if genomic_p_start >= 0:
                                    candidate_locations.add((c_name, genomic_p_start, "-"))

            # Evaluate each candidate location
            for c_name, g_start, strand in candidate_locations:
                c_seq = contigs.get(c_name)
                if not c_seq or g_start + p_len > len(c_seq):
                    continue

                target_slice = c_seq[g_start : g_start + p_len]
                query_str = p_seq if strand == "+" else p_rc

                # Compute exact mismatches and mismatch positions
                mismatch_positions: List[int] = []
                for i in range(p_len):
                    if query_str[i] != target_slice[i]:
                        # 1-based relative to primer 5' end
                        mismatch_positions.append(i + 1)

                mismatches = len(mismatch_positions)
                if mismatches > config.max_mismatches:
                    continue

                # 3' terminal window mismatches (primer 3' end is at index p_len)
                three_p_threshold = p_len - config.three_prime_window + 1
                three_p_mismatches = sum(1 for pos in mismatch_positions if pos >= three_p_threshold)
                if three_p_mismatches > config.max_three_prime_mismatches:
                    continue

                terminal_mm = (p_len in mismatch_positions)

                identity_pct = ((p_len - mismatches) / p_len) * 100.0
                if identity_pct < config.min_identity_pct:
                    continue

                # Genomic 1-based coordinates:
                # If + strand: start is g_start + 1, end is g_start + p_len
                # If - strand: in biological 5' to 3' sense, 5' end is at (g_start + p_len), 3' end is at (g_start + 1)
                sstart = g_start + 1 if strand == "+" else g_start + p_len
                send = g_start + p_len if strand == "+" else g_start + 1

                score = (p_len - (mismatches * 2)) * 1.5

                hit = PrimerHit(
                    hit_id=f"hit_{primer.primer_id}_{c_name}_{g_start+1}_{strand}",
                    primer_id=primer.primer_id,
                    chromosome=c_name,
                    start=sstart,
                    end=send,
                    strand=strand,
                    identity_pct=round(identity_pct, 2),
                    coverage_pct=100.0,
                    mismatches=mismatches,
                    gaps=0,
                    mismatch_positions=mismatch_positions,
                    three_prime_mismatches=three_p_mismatches,
                    terminal_base_mismatch=terminal_mm,
                    alignment_score=score,
                    binding_sequence=target_slice,
                    primer_sequence=primer.sequence,
                    search_engine="kmer-seed-extend",
                )
                hits.append(hit)

            if progress_callback and total_primers > 0:
                pct = 10.0 + ((p_idx + 1) / total_primers) * 85.0
                progress_callback(pct, f"Screened {p_idx+1}/{total_primers} primers ({len(hits)} hits found)...")

        if progress_callback:
            progress_callback(100.0, f"Screening complete: discovered {len(hits)} total candidate binding sites.")

        return hits
