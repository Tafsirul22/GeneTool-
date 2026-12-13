"""In-Silico PCR Runner supporting both Exonerate IPCRESS and Native Windows Engine.

Complies strictly with OLC In-Silico PCR conventions:
- Supports forward/reverse primer naming (-F, -R)
- IPCRESS 5-column experiment input file format
- IPCRESS 11-column output parsing
- Native high-performance pure-Python / Biopython / NumPy fallback on Windows 11
"""

from __future__ import annotations
import bisect
import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Dict, FrozenSet, List, Optional, Set, Tuple

from Bio import SeqIO
from Bio.Seq import Seq

from genetool.primers.engine_manager import EngineManager
from genetool.primers.models import (
    InSilicoPcrParameters,
    PcrProduct,
    PrimerCandidatePair,
)

logger = logging.getLogger(__name__)

# IUPAC nucleotide compatibility sets (U treated as T for DNA primer matching).
# Genomic 'N' is intentionally excluded from matching any base so unknown
# template stretches (N-runs) cannot produce spurious binding evidence.
IUPAC_DNA: Dict[str, FrozenSet[str]] = {
    "A": frozenset({"A"}),
    "C": frozenset({"C"}),
    "G": frozenset({"G"}),
    "T": frozenset({"T"}),
    "U": frozenset({"T"}),
    "R": frozenset({"A", "G"}),
    "Y": frozenset({"C", "T"}),
    "S": frozenset({"G", "C"}),
    "W": frozenset({"A", "T"}),
    "K": frozenset({"G", "T"}),
    "M": frozenset({"A", "C"}),
    "B": frozenset({"C", "G", "T"}),
    "D": frozenset({"A", "G", "T"}),
    "H": frozenset({"A", "C", "T"}),
    "V": frozenset({"A", "C", "G"}),
    "N": frozenset({"A", "C", "G", "T"}),
}

_IUPAC_REGEX_MAP: Dict[str, str] = {
    "A": "A",
    "C": "C",
    "G": "G",
    "T": "[TU]",
    "U": "[TU]",
    "R": "[AG]",
    "Y": "[CTU]",
    "S": "[GC]",
    "W": "[ATU]",
    "K": "[GTU]",
    "M": "[AC]",
    "B": "[CGTU]",
    "D": "[AGTU]",
    "H": "[ACTU]",
    "V": "[ACG]",
    "N": "[ACGTU]",
}

# Precomputed set of (primer_base, template_base) pairs that count as a match.
# Template 'N' is NOT in this set, so genomic N-runs never match.
_IUPAC_MATCH_PAIRS: FrozenSet[Tuple[str, str]] = frozenset(
    (pb, tb)
    for pb, pset in IUPAC_DNA.items()
    for tb, tset in IUPAC_DNA.items()
    if tb != "N" and not pset.isdisjoint(tset)
)


class PcrProductList(list):
    """List of PcrProduct objects carrying truncation and warning metadata."""

    def __init__(
        self,
        iterable=(),
        warnings: Optional[List[str]] = None,
        truncated: bool = False,
    ):
        super().__init__(iterable)
        self.warnings: List[str] = list(warnings or [])
        self.truncated: bool = truncated


class InSilicoPcrRunner:
    """Executes PCR simulation against reference genomes using IPCRESS or Native Engine."""

    def __init__(self, engine_manager: Optional[EngineManager] = None):
        self.engine_manager = engine_manager or EngineManager()
        self.last_warnings: List[str] = []
        self.last_truncated: bool = False

    def run_insilico_pcr(
        self,
        fwd_primer: str,
        rev_primer: str,
        pair_name: str,
        template_fasta_path: str,
        params: Optional[InSilicoPcrParameters] = None,
    ) -> PcrProductList:
        """Convenience instance method for running single pair simulation against a FASTA file."""
        p = params or InSilicoPcrParameters()
        res = self.run_pcr(
            primer_pairs=[(pair_name, fwd_primer, rev_primer)],
            target_fasta_paths=[Path(template_fasta_path)],
            params=p,
        )
        self.last_warnings = list(getattr(res, "warnings", []))
        self.last_truncated = bool(getattr(res, "truncated", False))
        return res

    @classmethod
    def run_pcr(
        cls,
        primer_pairs: List[Tuple[str, str, str]],  # (experiment_id, fwd_seq, rev_seq)
        target_fasta_paths: List[Path],
        params: InSilicoPcrParameters,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
    ) -> List[PcrProduct]:
        """Runs in-silico PCR across one or more target FASTA files."""
        # Determine engine
        engine_info = EngineManager.check_ipcress_status()
        use_ipcress = (params.engine_choice == "ipcress" or (params.engine_choice == "auto" and engine_info.is_available))

        if use_ipcress and engine_info.executable_path and Path(engine_info.executable_path).exists():
            return cls._run_with_ipcress(
                ipcress_path=engine_info.executable_path,
                primer_pairs=primer_pairs,
                target_fasta_paths=target_fasta_paths,
                params=params,
                progress_callback=progress_callback,
                is_cancelled=is_cancelled,
            )
        else:
            # Native high-performance Windows engine
            return cls._run_native_pcr(
                primer_pairs=primer_pairs,
                target_fasta_paths=target_fasta_paths,
                params=params,
                progress_callback=progress_callback,
                is_cancelled=is_cancelled,
            )

    # =========================================================================
    # IPCRESS Subprocess Execution
    # =========================================================================
    @classmethod
    def _run_with_ipcress(
        cls,
        ipcress_path: str,
        primer_pairs: List[Tuple[str, str, str]],
        target_fasta_paths: List[Path],
        params: InSilicoPcrParameters,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
    ) -> List[PcrProduct]:
        """Runs external ipcress binary with a temporary experiment file."""
        all_products: List[PcrProduct] = []

        with tempfile.TemporaryDirectory() as td:
            exp_file = Path(td) / "experiments.ipcress"
            with open(exp_file, "w", encoding="utf-8") as f:
                for exp_id, fwd, rev in primer_pairs:
                    f.write(f"{exp_id} {fwd} {rev} {params.min_product_size} {params.max_product_size}\n")

            total_files = len(target_fasta_paths)
            for idx, fasta_path in enumerate(target_fasta_paths):
                if is_cancelled and is_cancelled():
                    break

                if not fasta_path.exists():
                    continue

                cmd = [
                    ipcress_path,
                    "--input", str(exp_file),
                    "--mismatch", str(params.max_mismatches),
                    "--sequence", str(fasta_path),
                ]

                try:
                    res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
                    parsed = cls._parse_ipcress_output(res.stdout, fasta_path.name)
                    all_products.extend(parsed)
                except Exception as e:
                    logger.warning(f"ipcress failed for {fasta_path}: {e}")

                if progress_callback and total_files > 0:
                    pct = ((idx + 1) / total_files) * 100.0
                    progress_callback(pct, f"IPCRESS screened {idx+1}/{total_files} files...")

        return all_products

    @classmethod
    def _parse_ipcress_output(cls, stdout: str, ref_filename: str = "") -> List[PcrProduct]:
        """Parses standard ipcress tab-delimited stdout lines.

        Format:
        ipcress: <seq_id> <experiment_id> <len> <p5> <pos5> <mm5> <p3> <pos3> <mm3> <description>
        """
        products: List[PcrProduct] = []
        for line in stdout.splitlines():
            line = line.strip()
            if not line.startswith("ipcress:"):
                continue

            parts = line.split()
            if len(parts) >= 11:
                # parts[0] is 'ipcress:'
                seq_id = parts[1]
                exp_id = parts[2]
                try:
                    p_len = int(parts[3])
                    p5_id = parts[4]
                    p5_pos = int(parts[5])
                    p5_mm = int(parts[6])
                    p3_id = parts[7]
                    p3_pos = int(parts[8])
                    p3_mm = int(parts[9])
                    orientation = parts[10]

                    products.append(
                        PcrProduct(
                            target_id=seq_id,
                            experiment_id=exp_id,
                            product_length=p_len,
                            primer_5=p5_id,
                            pos_5=p5_pos,
                            mismatch_5=p5_mm,
                            primer_3=p3_id,
                            pos_3=p3_pos,
                            mismatch_3=p3_mm,
                            orientation=orientation,
                            reference_file=ref_filename,
                        )
                    )
                except (ValueError, IndexError):
                    continue

        return products

    # =========================================================================
    # Native High-Performance Windows PCR Engine
    # =========================================================================
    @classmethod
    def _run_native_pcr(
        cls,
        primer_pairs: List[Tuple[str, str, str]],
        target_fasta_paths: List[Path],
        params: InSilicoPcrParameters,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
    ) -> PcrProductList:
        """Pure-Python / Biopython native in-silico PCR engine with full IPCRESS compliance."""
        all_products: List[PcrProduct] = []
        warnings: List[str] = []
        truncated = False
        total_files = len(target_fasta_paths)
        max_total_products = max(1, int(getattr(params, "max_products", 10000)))

        for f_idx, fasta_path in enumerate(target_fasta_paths):
            if is_cancelled and is_cancelled():
                warnings.append("In-silico PCR simulation cancelled by user.")
                truncated = True
                break

            if len(all_products) >= max_total_products:
                break

            if not fasta_path.exists():
                continue

            try:
                # Load contigs from FASTA
                for record in SeqIO.parse(str(fasta_path), "fasta"):
                    if is_cancelled and is_cancelled():
                        warnings.append("In-silico PCR simulation cancelled by user.")
                        truncated = True
                        break

                    if len(all_products) >= max_total_products:
                        break

                    contig_id = record.id
                    seq_str = str(record.seq).upper()
                    seq_len = len(seq_str)
                    if seq_len < params.min_product_size:
                        continue

                    # Evaluate each primer pair
                    for exp_id, fwd, rev in primer_pairs:
                        if is_cancelled and is_cancelled():
                            warnings.append("In-silico PCR simulation cancelled by user.")
                            truncated = True
                            break

                        remaining = max_total_products - len(all_products)
                        if remaining <= 0:
                            break

                        pair_warnings: List[str] = []
                        products = cls._simulate_pair_pcr(
                            exp_id=exp_id,
                            fwd_primer=fwd.upper(),
                            rev_primer=rev.upper(),
                            contig_id=contig_id,
                            contig_seq=seq_str,
                            params=params,
                            ref_filename=fasta_path.name,
                            max_products_override=remaining,
                            warnings_out=pair_warnings,
                            progress_callback=progress_callback,
                            is_cancelled=is_cancelled,
                        )
                        all_products.extend(products)
                        if pair_warnings:
                            truncated = True
                            for w in pair_warnings:
                                if w not in warnings:
                                    warnings.append(w)

            except InterruptedError:
                warnings.append("In-silico PCR simulation cancelled by user.")
                truncated = True
                break
            except Exception as e:
                logger.warning(f"Native in-silico PCR read error for {fasta_path}: {e}")

            if progress_callback and total_files > 0:
                pct = ((f_idx + 1) / total_files) * 100.0
                progress_callback(pct, f"Native PCR screened {f_idx+1}/{total_files} files...")

        for w in warnings:
            logger.warning(w)

        return PcrProductList(all_products, warnings=warnings, truncated=truncated)

    @classmethod
    def _simulate_pair_pcr(
        cls,
        exp_id: str,
        fwd_primer: str,
        rev_primer: str,
        contig_id: str,
        contig_seq: str,
        params: InSilicoPcrParameters,
        ref_filename: str = "",
        max_products_override: Optional[int] = None,
        warnings_out: Optional[List[str]] = None,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
    ) -> PcrProductList:
        """Simulates PCR on a single contig finding forward, revcomp, and single-primer amplicons."""
        f_len = len(fwd_primer)
        r_len = len(rev_primer)
        f_rc = str(Seq(fwd_primer).reverse_complement())
        r_rc = str(Seq(rev_primer).reverse_complement())

        max_sites = max(1, int(getattr(params, "max_binding_sites_per_primer", 10000)))
        max_prods = max(
            1,
            int(
                max_products_override
                if max_products_override is not None
                else getattr(params, "max_products", 10000)
            ),
        )
        local_warnings: List[str] = []
        truncated = False

        def _collect_sites(seq_to_find: str, label: str) -> List[Tuple[int, int]]:
            nonlocal truncated
            site_truncated = [False]
            hits = cls._find_binding_sites(
                seq_to_find,
                contig_seq,
                params.max_mismatches,
                max_hits=max_sites,
                progress_callback=progress_callback,
                is_cancelled=is_cancelled,
                _truncated_flag=site_truncated,
            )
            if site_truncated[0]:
                truncated = True
                local_warnings.append(
                    f"Stopped at {max_sites:,} binding sites for {label} on {contig_id}; "
                    "the primer is highly repetitive."
                )
            return hits

        # Find binding sites (start, mismatch_count) sorted by start position
        # Strand '+' means primer 5'->3' binds to contig 5'->3' directly (anneals to (-) strand)
        fwd_plus = _collect_sites(fwd_primer, f"{exp_id}-F(+)")
        fwd_minus = _collect_sites(f_rc, f"{exp_id}-F(-)")
        rev_plus = _collect_sites(rev_primer, f"{exp_id}-R(+)")
        rev_minus = _collect_sites(r_rc, f"{exp_id}-R(-)")

        products: List[PcrProduct] = []

        def _pair_orientations(
            left_hits: List[Tuple[int, int]],
            right_hits: List[Tuple[int, int]],
            right_len: int,
            p5_label: str,
            p3_label: str,
            orientation: str,
        ) -> bool:
            """Pairs sorted left_hits with right_hits within [min_product_size, max_product_size].
            Returns True if max_prods cap was reached.
            """
            nonlocal truncated
            if not left_hits or not right_hits:
                return False
            right_starts = [pos for pos, _ in right_hits]
            min_len = params.min_product_size
            max_len = params.max_product_size

            for l_pos, l_mm in left_hits:
                # length = (r_pos + right_len - 1) - l_pos + 1 = r_pos + right_len - l_pos
                # Require r_pos > l_pos and min_len <= r_pos + right_len - l_pos <= max_len
                r_min = max(l_pos + 1, l_pos + min_len - right_len)
                r_max = l_pos + max_len - right_len
                if r_max < r_min:
                    continue
                idx = bisect.bisect_left(right_starts, r_min)
                while idx < len(right_hits) and right_hits[idx][0] <= r_max:
                    r_pos, r_mm = right_hits[idx]
                    prod_start = l_pos
                    prod_end = r_pos + right_len - 1
                    length = prod_end - prod_start + 1
                    amp_seq = contig_seq[prod_start:prod_end + 1]
                    products.append(
                        PcrProduct(
                            target_id=contig_id,
                            experiment_id=exp_id,
                            product_length=length,
                            primer_5=p5_label,
                            pos_5=prod_start + 1,  # 1-based
                            mismatch_5=l_mm,
                            primer_3=p3_label,
                            pos_3=prod_end + 1,
                            mismatch_3=r_mm,
                            orientation=orientation,
                            amplicon_sequence=amp_seq,
                            reference_file=ref_filename,
                        )
                    )
                    if len(products) >= max_prods:
                        truncated = True
                        local_warnings.append(
                            f"Stopped at {params.max_products:,} products; the primer is highly repetitive."
                        )
                        return True
                    idx += 1
            return False

        # 1. Standard Forward Amplicon: FWD(+) followed by REV(-)
        hit_cap = _pair_orientations(
            fwd_plus, rev_minus, r_len, f"{exp_id}-F", f"{exp_id}-R", "forward"
        )

        # 2. Revcomp Orientation: REV(+) followed by FWD(-)
        if not hit_cap:
            hit_cap = _pair_orientations(
                rev_plus, fwd_minus, f_len, f"{exp_id}-R", f"{exp_id}-F", "revcomp"
            )

        # 3. Single-primer amplicons (if enabled, matching IPCRESS single_A and single_B)
        if not hit_cap and params.detect_single_primer_amplicons:
            hit_cap = _pair_orientations(
                fwd_plus, fwd_minus, f_len, f"{exp_id}-F", f"{exp_id}-F", "single_A"
            )
            if not hit_cap:
                _pair_orientations(
                    rev_plus, rev_minus, r_len, f"{exp_id}-R", f"{exp_id}-R", "single_B"
                )

        if warnings_out is not None:
            warnings_out.extend(local_warnings)

        return PcrProductList(products, warnings=local_warnings, truncated=truncated)

    @classmethod
    def _find_binding_sites(
        cls,
        primer: str,
        target_seq: str,
        max_mismatches: int,
        max_hits: Optional[int] = None,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
        _truncated_flag: Optional[List[bool]] = None,
    ) -> List[Tuple[int, int]]:
        """Finds all occurrences of primer in target_seq within max_mismatches.

        Uses the pigeonhole principle: splitting a primer of length L into
        (max_mismatches + 1) non-overlapping blocks guarantees that at least one
        block matches with 0 mismatches. Supports IUPAC degenerate bases in
        primers; genomic 'N' in target_seq never counts as a match.

        Returns:
            Sorted list of (0-based start_position, mismatch_count)
        """
        primer = primer.upper()
        target_seq = target_seq.upper()
        p_len = len(primer)
        t_len = len(target_seq)
        if p_len == 0 or p_len > t_len or max_mismatches < 0:
            return []

        max_start = t_len - p_len
        has_ambig_primer = any(ch not in "ACGT" for ch in primer)

        def _count_mismatches(window: str) -> int:
            if not has_ambig_primer and "N" not in window and set(window) <= {"A", "C", "G", "T"}:
                mm = 0
                for a, b in zip(primer, window):
                    if a != b:
                        mm += 1
                        if mm > max_mismatches:
                            return mm
                return mm
            mm = 0
            for a, b in zip(primer, window):
                if (a, b) not in _IUPAC_MATCH_PAIRS:
                    mm += 1
                    if mm > max_mismatches:
                        return mm
            return mm

        # Edge case: max_mismatches >= p_len (block length would be 0)
        if max_mismatches >= p_len:
            hits: List[Tuple[int, int]] = []
            for st in range(0, max_start + 1):
                if is_cancelled and st % 50000 == 0 and is_cancelled():
                    raise InterruptedError("Search cancelled by user.")
                mm = _count_mismatches(target_seq[st:st + p_len])
                if mm <= max_mismatches:
                    hits.append((st, mm))
                    if max_hits is not None and len(hits) >= max_hits:
                        if _truncated_flag is not None:
                            _truncated_flag[0] = True
                        break
            return hits

        # Pigeonhole block seeding: split into (max_mismatches + 1) non-overlapping blocks
        num_blocks = max_mismatches + 1
        blocks: List[Tuple[int, str]] = []
        b_start = 0
        for i in range(num_blocks):
            b_end = (p_len * (i + 1)) // num_blocks
            if b_end > b_start:
                blocks.append((b_start, primer[b_start:b_end]))
            b_start = b_end

        candidate_starts: Set[int] = set()
        total_blocks = len(blocks)

        for b_idx, (b_off, b_seq) in enumerate(blocks):
            if is_cancelled and is_cancelled():
                raise InterruptedError("Search cancelled by user.")

            b_is_exact = all(ch in "ACGT" for ch in b_seq)
            if b_is_exact:
                seed_pos = 0
                check_counter = 0
                while True:
                    idx = target_seq.find(b_seq, seed_pos)
                    if idx == -1:
                        break
                    start = idx - b_off
                    if 0 <= start <= max_start:
                        candidate_starts.add(start)
                    seed_pos = idx + 1
                    check_counter += 1
                    if is_cancelled and (check_counter & 0x3FFF) == 0 and is_cancelled():
                        raise InterruptedError("Search cancelled by user.")
            else:
                regex_parts = [_IUPAC_REGEX_MAP.get(ch, re.escape(ch)) for ch in b_seq]
                pattern = re.compile(f"(?=({''.join(regex_parts)}))")
                for check_counter, m in enumerate(pattern.finditer(target_seq)):
                    start = m.start() - b_off
                    if 0 <= start <= max_start:
                        candidate_starts.add(start)
                    if is_cancelled and (check_counter & 0x3FFF) == 0 and is_cancelled():
                        raise InterruptedError("Search cancelled by user.")

            if progress_callback and total_blocks > 0:
                progress_callback(
                    ((b_idx + 1) / total_blocks) * 50.0,
                    f"Seed block {b_idx + 1}/{total_blocks} scanned...",
                )

        # Verify all deduplicated candidate positions in sorted order
        sorted_cands = sorted(candidate_starts)
        hits = []
        total_cands = len(sorted_cands)

        for idx_c, st in enumerate(sorted_cands):
            if is_cancelled and (idx_c & 0x3FFF) == 0 and is_cancelled():
                raise InterruptedError("Search cancelled by user.")

            window = target_seq[st:st + p_len]
            mm = _count_mismatches(window)
            if mm <= max_mismatches:
                hits.append((st, mm))
                if max_hits is not None and len(hits) >= max_hits:
                    if _truncated_flag is not None:
                        _truncated_flag[0] = True
                    break

        if progress_callback and total_cands > 0:
            progress_callback(100.0, f"Verified {len(hits)} binding sites.")

        return hits
