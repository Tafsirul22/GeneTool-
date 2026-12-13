"""Native Python/NumPy K-mer Indexing and Search Backend for GeneTool.

Provides high-speed, zero-dependency sequence search on Windows 11 for small-to-medium
references (<= 50 Mb). For large references such as complete human GRCh38, GeneTool
routes to NCBI BLAST+ and refuses to allocate an unbounded in-memory k-mer index.

Index format uses non-executable NumPy `.npy` arrays (`allow_pickle=False`) and JSON
manifests with SHA-256 integrity verification.
"""

from __future__ import annotations
import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set, Tuple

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

# Guardrails for 8 GB RAM Windows systems:
# ~32 bytes/bp peak (codes + contigs + starts + sort + contig string).
MAX_KMER_REFERENCE_BP = 50_000_000
MAX_KMER_FILE_BYTES = 60 * 1024 * 1024
MAX_KMER_GZ_FILE_BYTES = 18 * 1024 * 1024
ESTIMATED_BYTES_PER_BP = 32

# Lookup table for ASCII -> 2-bit DNA encoding (A=0, C=1, G=2, T/U=3, other=255)
_BASE_LUT = np.full(256, 255, dtype=np.uint8)
_BASE_LUT[ord("A")] = 0
_BASE_LUT[ord("a")] = 0
_BASE_LUT[ord("C")] = 1
_BASE_LUT[ord("c")] = 1
_BASE_LUT[ord("G")] = 2
_BASE_LUT[ord("g")] = 2
_BASE_LUT[ord("T")] = 3
_BASE_LUT[ord("t")] = 3
_BASE_LUT[ord("U")] = 3
_BASE_LUT[ord("u")] = 3

_ENCODE_MAP = {"A": 0, "C": 1, "G": 2, "T": 3, "U": 3}


def revcomp(seq: str) -> str:
    """Returns reverse complement of DNA sequence."""
    return seq.translate(COMPLEMENT)[::-1]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _encode_kmer_str(kmer: str) -> Optional[int]:
    code = 0
    for ch in kmer:
        val = _ENCODE_MAP.get(ch)
        if val is None:
            return None
        code = (code << 2) | val
    return code


class KmerSearchBackend(BaseSearchBackend):
    """Pure-Python / NumPy K-mer Seed-and-Extend search backend."""

    backend_id: str = "kmer"
    name: str = "Native K-mer Index Engine (Pure Python / NumPy)"
    version: str = "1.3.0-native"

    def __init__(self, kmer_size: int = 11):
        if not (4 <= kmer_size <= 31):
            raise ValueError(f"kmer_size must be between 4 and 31 (got {kmer_size}).")
        self.kmer_size = kmer_size

    def is_available(self) -> Tuple[bool, str]:
        return True, "Native K-mer engine is fully available (for references <= 50 Mb)."

    @classmethod
    def estimate_and_check_capacity(
        cls,
        reference_meta: ReferenceGenomeMetadata,
        ref_path: Optional[Path] = None,
    ) -> None:
        """Refuses references that would exhaust RAM on an 8 GB workstation."""
        bp = int(getattr(reference_meta, "total_bp", 0) or 0)
        if bp > MAX_KMER_REFERENCE_BP:
            est_gb = (bp * ESTIMATED_BYTES_PER_BP) / (1024 ** 3)
            raise ValueError(
                f"Reference '{reference_meta.name}' ({bp:,} bp, estimated ~{est_gb:.1f} GB index RAM) "
                f"exceeds the {MAX_KMER_REFERENCE_BP:,} bp limit for the Native K-mer backend. "
                "Please select the NCBI BLAST+ backend instead."
            )

        if ref_path is not None and ref_path.exists():
            fsize = ref_path.stat().st_size
            is_gz = ref_path.name.lower().endswith(".gz")
            limit = MAX_KMER_GZ_FILE_BYTES if is_gz else MAX_KMER_FILE_BYTES
            if fsize > limit:
                est_bp = fsize * (4 if is_gz else 1)
                est_gb = (est_bp * ESTIMATED_BYTES_PER_BP) / (1024 ** 3)
                raise ValueError(
                    f"Reference file '{ref_path.name}' ({fsize / (1024**2):.1f} MB, "
                    f"estimated ~{est_gb:.1f} GB index RAM) is too large for the Native K-mer backend. "
                    "Please select the NCBI BLAST+ backend instead."
                )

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

        codes_file = output_dir / "kmer_codes.npy"
        contigs_idx_file = output_dir / "kmer_contigs.npy"
        starts_file = output_dir / "kmer_starts.npy"
        contigs_json = output_dir / "contigs.json"
        manifest_path = output_dir / "index_manifest.json"

        if not force_rebuild and manifest_path.exists() and codes_file.exists():
            is_valid, _ = self.validate_index(reference_meta, output_dir)
            if is_valid:
                if progress_callback:
                    progress_callback(100.0, "Reusing validated Native K-mer index.")
                return output_dir

        ref_path = normalize_long_path(Path(reference_meta.file_path))
        self.estimate_and_check_capacity(reference_meta, ref_path if ref_path.exists() else None)

        if not ref_path.exists():
            raise FileNotFoundError(f"Reference file not found: {ref_path}")

        if progress_callback:
            progress_callback(5.0, "Parsing reference contigs for K-mer indexing...")

        contigs: Dict[str, str] = {}
        curr_id = ""
        curr_seq: List[str] = []
        running_bp = 0

        with open_fasta_stream(ref_path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                if line.startswith(">"):
                    if curr_id and curr_seq:
                        seq_joined = "".join(curr_seq).upper()
                        running_bp += len(seq_joined)
                        if running_bp > MAX_KMER_REFERENCE_BP:
                            raise ValueError(
                                f"Reference '{reference_meta.name}' exceeds {MAX_KMER_REFERENCE_BP:,} bp limit "
                                "for the Native K-mer backend. Please use the NCBI BLAST+ backend."
                            )
                        contigs[curr_id] = seq_joined
                    curr_id = line[1:].split()[0].split("|")[0]
                    curr_seq = []
                else:
                    curr_seq.append(line)

            if curr_id and curr_seq:
                seq_joined = "".join(curr_seq).upper()
                running_bp += len(seq_joined)
                if running_bp > MAX_KMER_REFERENCE_BP:
                    raise ValueError(
                        f"Reference '{reference_meta.name}' exceeds {MAX_KMER_REFERENCE_BP:,} bp limit "
                        "for the Native K-mer backend. Please use the NCBI BLAST+ backend."
                    )
                contigs[curr_id] = seq_joined

        if progress_callback:
            progress_callback(25.0, f"Encoding {len(contigs)} contigs with {self.kmer_size}-mers...")

        k = self.kmer_size
        contig_names = list(contigs.keys())
        all_codes: List[np.ndarray] = []
        all_cidx: List[np.ndarray] = []
        all_starts: List[np.ndarray] = []
        total_contigs = len(contig_names)

        for c_idx, c_name in enumerate(contig_names):
            if is_cancelled and is_cancelled():
                raise InterruptedError("Indexing cancelled by user.")

            c_seq = contigs[c_name]
            seq_len = len(c_seq)
            if seq_len >= k:
                n_kmers = seq_len - k + 1
                raw_bytes = np.frombuffer(c_seq.encode("ascii", errors="replace"), dtype=np.uint8)
                mapped = _BASE_LUT[raw_bytes]
                is_acgt = mapped < 4

                # Valid k-mers have no non-ACGT bases in window [i : i+k]
                valid_mask = np.ones(n_kmers, dtype=bool)
                codes = np.zeros(n_kmers, dtype=np.uint64)
                for j in range(k):
                    sl_valid = is_acgt[j : j + n_kmers]
                    valid_mask &= sl_valid
                    codes = (codes << np.uint64(2)) | mapped[j : j + n_kmers].astype(np.uint64)

                valid_starts = np.nonzero(valid_mask)[0].astype(np.int32)
                if valid_starts.size > 0:
                    all_codes.append(codes[valid_mask])
                    all_cidx.append(np.full(valid_starts.size, c_idx, dtype=np.int32))
                    all_starts.append(valid_starts)

            if progress_callback and total_contigs > 0:
                pct = 25.0 + ((c_idx + 1) / total_contigs) * 55.0
                progress_callback(pct, f"Indexed contig {c_idx+1}/{total_contigs}: {c_name}...")

        if all_codes:
            merged_codes = np.concatenate(all_codes)
            merged_cidx = np.concatenate(all_cidx)
            merged_starts = np.concatenate(all_starts)
            order = np.argsort(merged_codes, kind="mergesort")
            merged_codes = merged_codes[order]
            merged_cidx = merged_cidx[order]
            merged_starts = merged_starts[order]
        else:
            merged_codes = np.empty(0, dtype=np.uint64)
            merged_cidx = np.empty(0, dtype=np.int32)
            merged_starts = np.empty(0, dtype=np.int32)

        if progress_callback:
            progress_callback(88.0, "Writing non-executable NumPy index & checksums...")

        np.save(codes_file, merged_codes, allow_pickle=False)
        np.save(contigs_idx_file, merged_cidx, allow_pickle=False)
        np.save(starts_file, merged_starts, allow_pickle=False)

        with open(contigs_json, "w", encoding="utf-8") as f_c:
            json.dump({"contig_names": contig_names, "contigs": contigs}, f_c)

        file_hashes = {
            "kmer_codes.npy": _sha256_file(codes_file),
            "kmer_contigs.npy": _sha256_file(contigs_idx_file),
            "kmer_starts.npy": _sha256_file(starts_file),
            "contigs.json": _sha256_file(contigs_json),
        }

        manifest = {
            "backend": self.backend_id,
            "backend_version": self.version,
            "format": "numpy-2bit-v1",
            "reference_name": reference_meta.name,
            "reference_sha256": reference_meta.sha256,
            "kmer_size": self.kmer_size,
            "total_contigs": len(contigs),
            "total_bp": running_bp,
            "file_sha256": file_hashes,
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
        required_files = [
            "kmer_codes.npy",
            "kmer_contigs.npy",
            "kmer_starts.npy",
            "contigs.json",
        ]

        if not manifest_path.exists():
            return False, "Index manifest missing."
        for fname in required_files:
            if not (index_dir / fname).exists():
                return False, f"Index file missing: {fname}"

        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if data.get("backend") != self.backend_id:
                return False, f"Backend mismatch: {data.get('backend')}"
            if data.get("format") != "numpy-2bit-v1":
                return False, "Outdated index format; rebuild required."
            if reference_meta.sha256 and data.get("reference_sha256"):
                if data.get("reference_sha256").lower() != reference_meta.sha256.lower():
                    return False, "Reference genome SHA-256 does not match index manifest."
            expected_hashes = data.get("file_sha256", {})
            for fname in required_files:
                exp = expected_hashes.get(fname)
                if not exp or _sha256_file(index_dir / fname) != exp:
                    return False, f"Index integrity check failed for {fname}."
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
        is_valid, msg = self.validate_index(reference_meta, index_dir)
        if not is_valid:
            raise ValueError(f"Invalid or corrupted K-mer index: {msg}")

        if progress_callback:
            progress_callback(5.0, "Loading verified NumPy K-mer index...")

        with open(index_dir / "index_manifest.json", "r", encoding="utf-8") as f_man:
            manifest = json.load(f_man)

        k = int(manifest.get("kmer_size", self.kmer_size))
        kmer_codes = np.load(index_dir / "kmer_codes.npy", allow_pickle=False)
        kmer_contigs = np.load(index_dir / "kmer_contigs.npy", allow_pickle=False)
        kmer_starts = np.load(index_dir / "kmer_starts.npy", allow_pickle=False)

        with open(index_dir / "contigs.json", "r", encoding="utf-8") as f_c:
            c_data = json.load(f_c)
        contig_names: List[str] = c_data["contig_names"]
        contigs: Dict[str, str] = c_data["contigs"]

        hits: List[PrimerHit] = []
        total_primers = len(primers)

        def _lookup_seed(seed_seq: str) -> List[Tuple[str, int]]:
            code = _encode_kmer_str(seed_seq)
            if code is None or kmer_codes.size == 0:
                return []
            s_len = len(seed_seq)
            if s_len == k:
                lo = int(np.searchsorted(kmer_codes, code, side="left"))
                hi = int(np.searchsorted(kmer_codes, code, side="right"))
            else:
                shift = 2 * (k - s_len)
                lo_code = code << shift
                hi_code = ((code + 1) << shift) - 1
                lo = int(np.searchsorted(kmer_codes, lo_code, side="left"))
                hi = int(np.searchsorted(kmer_codes, hi_code, side="right"))
            if hi <= lo:
                return []
            return [
                (contig_names[int(kmer_contigs[idx])], int(kmer_starts[idx]))
                for idx in range(lo, hi)
            ]

        for p_idx, primer in enumerate(primers):
            if is_cancelled and is_cancelled():
                raise InterruptedError("Search cancelled by user.")

            p_seq = primer.sequence.upper()
            p_len = len(p_seq)
            p_rc = revcomp(p_seq)

            num_seeds = config.max_mismatches + 1
            seed_len = min(k, p_len // num_seeds)
            if seed_len < 6:
                seed_len = min(6, k, p_len)

            seed_positions = [i * (p_len - seed_len) // max(1, num_seeds - 1) for i in range(num_seeds)]
            candidate_locations: Set[Tuple[str, int, str]] = set()

            for s_pos in seed_positions:
                seed_fwd = p_seq[s_pos : s_pos + seed_len]
                for c_name, c_pos in _lookup_seed(seed_fwd):
                    genomic_p_start = c_pos - s_pos
                    if genomic_p_start >= 0:
                        candidate_locations.add((c_name, genomic_p_start, "+"))

                seed_rev = p_rc[s_pos : s_pos + seed_len]
                for c_name, c_pos in _lookup_seed(seed_rev):
                    genomic_p_start = c_pos - s_pos
                    if genomic_p_start >= 0:
                        candidate_locations.add((c_name, genomic_p_start, "-"))

            for c_name, g_start, strand in candidate_locations:
                c_seq = contigs.get(c_name)
                if not c_seq or g_start + p_len > len(c_seq):
                    continue

                target_slice = c_seq[g_start : g_start + p_len]
                query_str = p_seq if strand == "+" else p_rc

                mismatch_positions: List[int] = []
                for i in range(p_len):
                    if query_str[i] != target_slice[i]:
                        mismatch_positions.append(i + 1)

                mismatches = len(mismatch_positions)
                if mismatches > config.max_mismatches:
                    continue

                three_p_threshold = p_len - config.three_prime_window + 1
                three_p_mismatches = sum(1 for pos in mismatch_positions if pos >= three_p_threshold)
                if three_p_mismatches > config.max_three_prime_mismatches:
                    continue

                terminal_mm = (p_len in mismatch_positions)
                identity_pct = ((p_len - mismatches) / p_len) * 100.0
                if identity_pct < config.min_identity_pct:
                    continue

                sstart = g_start + 1 if strand == "+" else g_start + p_len
                send = g_start + p_len if strand == "+" else g_start + 1
                score = (p_len - (mismatches * 2)) * 1.5

                hits.append(
                    PrimerHit(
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
                )

            if progress_callback and total_primers > 0:
                pct = 10.0 + ((p_idx + 1) / total_primers) * 85.0
                progress_callback(pct, f"Screened {p_idx+1}/{total_primers} primers ({len(hits)} hits found)...")

        if progress_callback:
            progress_callback(100.0, f"Screening complete: discovered {len(hits)} total candidate binding sites.")

        return hits
