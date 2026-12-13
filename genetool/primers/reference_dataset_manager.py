"""
Reference Dataset Manager for Primer Screening and In-Silico PCR.

Manages Inclusion and Exclusion datasets:
- Folder scans for FASTA (.fa, .fasta, .fna) and FASTQ (.fq, .fastq)
- File validation (integrity, size, header count)
- Cohort definition persistence and Local Library sequence export
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger(__name__)


@dataclass
class ReferenceFileRecord:
    path: str
    file_name: str
    file_size_bytes: int
    is_valid: bool
    record_count: int = 0
    total_bp: int = 0
    error_message: str = ""


class ReferenceDatasetManager:
    """Manages file cohorts for in-silico PCR and specificity testing."""

    SUPPORTED_EXTENSIONS = {".fasta", ".fa", ".fna", ".ffn", ".fastq", ".fq"}

    def scan_directory(self, dir_path: str) -> List[ReferenceFileRecord]:
        """Scan a folder for supported sequence files."""
        records: List[ReferenceFileRecord] = []
        p = Path(dir_path)
        if not p.is_dir():
            return records

        for item in p.iterdir():
            if item.is_file() and item.suffix.lower() in self.SUPPORTED_EXTENSIONS:
                rec = self.inspect_file(str(item))
                records.append(rec)

        return sorted(records, key=lambda x: x.file_name.lower())

    def inspect_file(self, file_path: str) -> ReferenceFileRecord:
        """Inspect a FASTA/FASTQ file to count headers and check basic integrity."""
        p = Path(file_path)
        if not p.exists():
            return ReferenceFileRecord(
                path=file_path,
                file_name=p.name,
                file_size_bytes=0,
                is_valid=False,
                error_message="File does not exist."
            )

        size = p.stat().st_size
        rec_count = 0
        total_bp = 0
        is_fastq = p.suffix.lower() in {".fastq", ".fq"}

        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                if is_fastq:
                    line_idx = 0
                    for line in f:
                        if line_idx % 4 == 0 and line.startswith("@"):
                            rec_count += 1
                        elif line_idx % 4 == 1:
                            total_bp += len(line.strip())
                        line_idx += 1
                else:
                    for line in f:
                        if line.startswith(">"):
                            rec_count += 1
                        else:
                            total_bp += len(line.strip())

            is_valid = rec_count > 0
            err = "" if is_valid else "No valid sequence headers found."
            return ReferenceFileRecord(
                path=str(p.resolve()),
                file_name=p.name,
                file_size_bytes=size,
                is_valid=is_valid,
                record_count=rec_count,
                total_bp=total_bp,
                error_message=err
            )
        except Exception as e:
            return ReferenceFileRecord(
                path=str(p.resolve()),
                file_name=p.name,
                file_size_bytes=size,
                is_valid=False,
                error_message=str(e)
            )

    def export_library_sequences_to_cohort(
        self,
        sequence_records: List[dict],
        output_dir: str,
        cohort_prefix: str = "cohort"
    ) -> List[str]:
        """
        Export selected sequences from GeneTool's Local Library into individual FASTA files
        so they can be evaluated as an in-silico PCR cohort.
        """
        out_paths: List[str] = []
        p_dir = Path(output_dir)
        p_dir.mkdir(parents=True, exist_ok=True)

        for rec in sequence_records:
            acc = rec.get("accession", "seq")
            clean_name = "".join(c if c.isalnum() or c in "._-" else "_" for c in acc)
            file_name = f"{cohort_prefix}_{clean_name}.fasta"
            file_path = p_dir / file_name

            seq = rec.get("sequence", "")
            desc = rec.get("description", "") or acc

            with open(file_path, "w", encoding="utf-8") as f:
                f.write(f">{acc} {desc}\n")
                for i in range(0, len(seq), 80):
                    f.write(seq[i:i+80] + "\n")

            out_paths.append(str(file_path.resolve()))

        return out_paths
