"""In-Silico PCR Runner supporting both Exonerate IPCRESS and Native Windows Engine.

Complies strictly with OLC In-Silico PCR conventions:
- Supports forward/reverse primer naming (-F, -R)
- IPCRESS 5-column experiment input file format
- IPCRESS 11-column output parsing
- Native high-performance pure-Python / Biopython / NumPy fallback on Windows 11
"""

from __future__ import annotations
import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from Bio import SeqIO
from Bio.Seq import Seq

from genetool.primers.engine_manager import EngineManager
from genetool.primers.models import (
    InSilicoPcrParameters,
    PcrProduct,
    PrimerCandidatePair,
)

logger = logging.getLogger(__name__)


class InSilicoPcrRunner:
    """Executes PCR simulation against reference genomes using IPCRESS or Native Engine."""

    def __init__(self, engine_manager: Optional[EngineManager] = None):
        self.engine_manager = engine_manager or EngineManager()

    def run_insilico_pcr(
        self,
        fwd_primer: str,
        rev_primer: str,
        pair_name: str,
        template_fasta_path: str,
        params: Optional[InSilicoPcrParameters] = None,
    ) -> List[PcrProduct]:
        """Convenience instance method for running single pair simulation against a FASTA file."""
        p = params or InSilicoPcrParameters()
        return self.run_pcr(
            primer_pairs=[(pair_name, fwd_primer, rev_primer)],
            target_fasta_paths=[Path(template_fasta_path)],
            params=p,
        )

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
    ) -> List[PcrProduct]:
        """Pure-Python / Biopython native in-silico PCR engine with full IPCRESS compliance."""
        all_products: List[PcrProduct] = []
        total_files = len(target_fasta_paths)

        for f_idx, fasta_path in enumerate(target_fasta_paths):
            if is_cancelled and is_cancelled():
                break

            if not fasta_path.exists():
                continue

            try:
                # Load contigs from FASTA
                for record in SeqIO.parse(str(fasta_path), "fasta"):
                    contig_id = record.id
                    seq_str = str(record.seq).upper()
                    seq_len = len(seq_str)
                    if seq_len < params.min_product_size:
                        continue

                    # Evaluate each primer pair
                    for exp_id, fwd, rev in primer_pairs:
                        products = cls._simulate_pair_pcr(
                            exp_id=exp_id,
                            fwd_primer=fwd.upper(),
                            rev_primer=rev.upper(),
                            contig_id=contig_id,
                            contig_seq=seq_str,
                            params=params,
                            ref_filename=fasta_path.name,
                        )
                        all_products.extend(products)

            except Exception as e:
                logger.warning(f"Native in-silico PCR read error for {fasta_path}: {e}")

            if progress_callback and total_files > 0:
                pct = ((f_idx + 1) / total_files) * 100.0
                progress_callback(pct, f"Native PCR screened {f_idx+1}/{total_files} files...")

        return all_products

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
    ) -> List[PcrProduct]:
        """Simulates PCR on a single contig finding forward, revcomp, and single-primer amplicons."""
        f_len = len(fwd_primer)
        r_len = len(rev_primer)
        f_rc = str(Seq(fwd_primer).reverse_complement())
        r_rc = str(Seq(rev_primer).reverse_complement())

        # Find binding sites (start, strand, mismatches, primer_name)
        # Strand '+' means primer 5'->3' binds to contig 5'->3' directly (or anneals to (-) strand)
        fwd_plus = cls._find_binding_sites(fwd_primer, contig_seq, params.max_mismatches)
        fwd_minus = cls._find_binding_sites(f_rc, contig_seq, params.max_mismatches)

        rev_plus = cls._find_binding_sites(rev_primer, contig_seq, params.max_mismatches)
        rev_minus = cls._find_binding_sites(r_rc, contig_seq, params.max_mismatches)

        products: List[PcrProduct] = []

        # 1. Standard Forward Amplicon: FWD(+) followed by REV(-)
        for f_pos, f_mm in fwd_plus:
            for r_pos, r_mm in rev_minus:
                if r_pos > f_pos:
                    # In standard PCR, FWD starts at f_pos, REV ends at r_pos + r_len - 1
                    prod_start = f_pos
                    prod_end = r_pos + r_len - 1
                    length = prod_end - prod_start + 1
                    if params.min_product_size <= length <= params.max_product_size:
                        amp_seq = contig_seq[prod_start:prod_end + 1]
                        products.append(
                            PcrProduct(
                                target_id=contig_id,
                                experiment_id=exp_id,
                                product_length=length,
                                primer_5=f"{exp_id}-F",
                                pos_5=prod_start + 1,  # 1-based
                                mismatch_5=f_mm,
                                primer_3=f"{exp_id}-R",
                                pos_3=prod_end + 1,
                                mismatch_3=r_mm,
                                orientation="forward",
                                amplicon_sequence=amp_seq,
                                reference_file=ref_filename,
                            )
                        )

        # 2. Revcomp Orientation: REV(+) followed by FWD(-)
        for r_pos, r_mm in rev_plus:
            for f_pos, f_mm in fwd_minus:
                if f_pos > r_pos:
                    prod_start = r_pos
                    prod_end = f_pos + f_len - 1
                    length = prod_end - prod_start + 1
                    if params.min_product_size <= length <= params.max_product_size:
                        amp_seq = contig_seq[prod_start:prod_end + 1]
                        products.append(
                            PcrProduct(
                                target_id=contig_id,
                                experiment_id=exp_id,
                                product_length=length,
                                primer_5=f"{exp_id}-R",
                                pos_5=prod_start + 1,
                                mismatch_5=r_mm,
                                primer_3=f"{exp_id}-F",
                                pos_3=prod_end + 1,
                                mismatch_3=f_mm,
                                orientation="revcomp",
                                amplicon_sequence=amp_seq,
                                reference_file=ref_filename,
                            )
                        )

        # 3. Single-primer amplicons (if enabled, exactly matching IPCRESS single_A and single_B)
        if params.detect_single_primer_amplicons:
            # single_A: FWD(+) followed by FWD(-)
            for f1_pos, f1_mm in fwd_plus:
                for f2_pos, f2_mm in fwd_minus:
                    if f2_pos > f1_pos:
                        length = (f2_pos + f_len - 1) - f1_pos + 1
                        if params.min_product_size <= length <= params.max_product_size:
                            products.append(
                                PcrProduct(
                                    target_id=contig_id,
                                    experiment_id=exp_id,
                                    product_length=length,
                                    primer_5=f"{exp_id}-F",
                                    pos_5=f1_pos + 1,
                                    mismatch_5=f1_mm,
                                    primer_3=f"{exp_id}-F",
                                    pos_3=f2_pos + f_len,
                                    mismatch_3=f2_mm,
                                    orientation="single_A",
                                    amplicon_sequence=contig_seq[f1_pos:f2_pos + f_len],
                                    reference_file=ref_filename,
                                )
                            )

            # single_B: REV(+) followed by REV(-)
            for r1_pos, r1_mm in rev_plus:
                for r2_pos, r2_mm in rev_minus:
                    if r2_pos > r1_pos:
                        length = (r2_pos + r_len - 1) - r1_pos + 1
                        if params.min_product_size <= length <= params.max_product_size:
                            products.append(
                                PcrProduct(
                                    target_id=contig_id,
                                    experiment_id=exp_id,
                                    product_length=length,
                                    primer_5=f"{exp_id}-R",
                                    pos_5=r1_pos + 1,
                                    mismatch_5=r1_mm,
                                    primer_3=f"{exp_id}-R",
                                    pos_3=r2_pos + r_len,
                                    mismatch_3=r2_mm,
                                    orientation="single_B",
                                    amplicon_sequence=contig_seq[r1_pos:r2_pos + r_len],
                                    reference_file=ref_filename,
                                )
                            )

        return products

    @classmethod
    def _find_binding_sites(
        cls,
        primer: str,
        target_seq: str,
        max_mismatches: int,
    ) -> List[Tuple[int, int]]:
        """Finds all occurrences of primer in target_seq within max_mismatches.

        Returns:
            List of (0-based start_position, mismatch_count)
        """
        p_len = len(primer)
        t_len = len(target_seq)
        if p_len > t_len:
            return []

        hits: List[Tuple[int, int]] = []

        # Fast k-mer filter: 3' terminal 7-nt exact seed
        seed_len = 7
        seed = primer[-seed_len:]
        seed_pos = 0

        # Linear scan for candidate seeds
        while True:
            idx = target_seq.find(seed, seed_pos)
            if idx == -1:
                break
            start = idx - (p_len - seed_len)
            if 0 <= start <= t_len - p_len:
                window = target_seq[start:start + p_len]
                mismatches = sum(1 for a, b in zip(primer, window) if a != b)
                if mismatches <= max_mismatches:
                    hits.append((start, mismatches))
            seed_pos = idx + 1

        # Fallback full window scan if max_mismatches allows seed mismatch
        if max_mismatches > 0 and not hits:
            for st in range(0, t_len - p_len + 1):
                window = target_seq[st:st + p_len]
                # Fast check terminal 3' base first
                if primer[-1] != window[-1] and max_mismatches < 1:
                    continue
                mm = sum(1 for a, b in zip(primer, window) if a != b)
                if mm <= max_mismatches:
                    if (st, mm) not in hits:
                        hits.append((st, mm))

        return hits
