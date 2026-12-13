"""High-level Primer3 Design Service.

Handles sequence input translation, execution orchestration, candidate evaluation,
formatting for in-silico PCR, and integration with GeneTool's Local Library.
"""

from __future__ import annotations
import csv
import io
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from genetool.core.models import MoleculeType, SequenceRecord
from genetool.primers.models import Primer3Parameters, PrimerCandidatePair
from genetool.primers.primer3_runner import Primer3Runner
from genetool.primers.primer_evaluation import PrimerEvaluator
from genetool.storage.library import LibraryManager

logger = logging.getLogger(__name__)


class Primer3Service:
    """Orchestrates Primer3 design, library persistence, and in-silico PCR handoff."""

    def __init__(self, library_manager: Optional[LibraryManager] = None, engine_manager: Optional[Any] = None):
        self.library_manager = library_manager or LibraryManager()
        self.engine_manager = engine_manager
        self.runner = Primer3Runner()

    def design(self, template: str, params: Optional[Primer3Parameters] = None) -> List[PrimerCandidatePair]:
        """Convenience method returning candidate pairs directly."""
        return self.runner.design_primers(template, params)

    def design_primers(
        self,
        params: Primer3Parameters,
    ) -> Tuple[List[PrimerCandidatePair], Dict[str, Any], str]:
        """Runs Primer3 primer pair generation with parameter validation."""
        return Primer3Runner.run_design(params)

    def load_sequence_from_library(self, record_id: str) -> Optional[SequenceRecord]:
        """Retrieves a nucleotide sequence from GeneTool's shared Local Library."""
        return self.library_manager.get_record(record_id)

    def save_candidate_to_library(
        self,
        candidate: PrimerCandidatePair,
        target_name: str = "Target",
        target_record_id: Optional[str] = None,
    ) -> Tuple[str, str, Optional[str]]:
        """Saves forward, reverse, and optional probe oligos into the shared Local Library.

        Returns:
            Tuple of (fwd_accession, rev_accession, probe_accession_or_None)
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        metadata_common = {
            "created_by": "Primer3 (GeneTool Workstation)",
            "pair_id": candidate.pair_id,
            "target_name": target_name,
            "target_record_id": target_record_id or "",
            "pair_penalty": candidate.pair_penalty,
            "product_size": candidate.product_size,
            "timestamp": now_iso,
        }

        # 1. Forward Primer
        fwd_rec = SequenceRecord(
            id=candidate.forward_id,
            accession=candidate.forward_id,
            version="1",
            accession_version=f"{candidate.forward_id}.1",
            database_source="primer3_designed",
            molecule_type=MoleculeType.DNA,
            topology="linear",
            organism="Artificial Sequence / PCR Primer",
            description=f"Primer3 Forward Primer for {target_name} (Tm={candidate.forward_tm}°C, GC={candidate.forward_gc}%)",
            sequence=candidate.forward_sequence,
            metadata={
                **metadata_common,
                "role": "FORWARD",
                "tm": candidate.forward_tm,
                "gc_percent": candidate.forward_gc,
                "hairpin_tm": candidate.forward_hairpin_tm,
                "homodimer_tm": candidate.forward_homodimer_tm,
            },
        )
        self.library_manager.add_record(fwd_rec)

        # 2. Reverse Primer
        rev_rec = SequenceRecord(
            id=candidate.reverse_id,
            accession=candidate.reverse_id,
            version="1",
            accession_version=f"{candidate.reverse_id}.1",
            database_source="primer3_designed",
            molecule_type=MoleculeType.DNA,
            topology="linear",
            organism="Artificial Sequence / PCR Primer",
            description=f"Primer3 Reverse Primer for {target_name} (Tm={candidate.reverse_tm}°C, GC={candidate.reverse_gc}%)",
            sequence=candidate.reverse_sequence,
            metadata={
                **metadata_common,
                "role": "REVERSE",
                "tm": candidate.reverse_tm,
                "gc_percent": candidate.reverse_gc,
                "hairpin_tm": candidate.reverse_hairpin_tm,
                "homodimer_tm": candidate.reverse_homodimer_tm,
            },
        )
        self.library_manager.add_record(rev_rec)

        # 3. Probe (if present)
        probe_acc = None
        if candidate.probe_sequence and candidate.probe_id:
            probe_acc = candidate.probe_id
            probe_rec = SequenceRecord(
                id=candidate.probe_id,
                accession=candidate.probe_id,
                version="1",
                accession_version=f"{candidate.probe_id}.1",
                database_source="primer3_designed",
                molecule_type=MoleculeType.DNA,
                topology="linear",
                organism="Artificial Sequence / Hybridization Probe",
                description=f"Primer3 Internal Probe for {target_name} (Tm={candidate.probe_tm}°C, GC={candidate.probe_gc}%)",
                sequence=candidate.probe_sequence,
                metadata={
                    **metadata_common,
                    "role": "PROBE",
                    "tm": candidate.probe_tm,
                    "gc_percent": candidate.probe_gc,
                },
            )
            self.library_manager.add_record(probe_rec)

        return candidate.forward_id, candidate.reverse_id, probe_acc

    @classmethod
    def export_candidates_to_csv(cls, candidates: List[PrimerCandidatePair], path: Path) -> None:
        """Exports primer pairs table to standard CSV."""
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "Rank", "Pair_ID", "Forward_ID", "Forward_Sequence", "Forward_Start", "Forward_Length", "Forward_Tm", "Forward_GC",
                "Reverse_ID", "Reverse_Sequence", "Reverse_Start", "Reverse_Length", "Reverse_Tm", "Reverse_GC",
                "Product_Size_bp", "Pair_Penalty", "Forward_Hairpin_Tm", "Reverse_Hairpin_Tm", "Heterodimer_Tm", "Heterodimer_dG",
                "Probe_ID", "Probe_Sequence", "Probe_Tm", "Probe_GC"
            ])
            for c in candidates:
                writer.writerow([
                    c.rank, c.pair_id, c.forward_id, c.forward_sequence, c.forward_start, c.forward_length, c.forward_tm, c.forward_gc,
                    c.reverse_id, c.reverse_sequence, c.reverse_start, c.reverse_length, c.reverse_tm, c.reverse_gc,
                    c.product_size, c.pair_penalty, c.forward_hairpin_tm, c.reverse_hairpin_tm, c.pair_heterodimer_tm, c.pair_heterodimer_dg,
                    c.probe_id or "", c.probe_sequence or "", c.probe_tm or "", c.probe_gc or ""
                ])

    @classmethod
    def export_primers_to_fasta(cls, candidates: List[PrimerCandidatePair], path: Path) -> None:
        """Exports primer sequences into standard OLC In-Silico PCR FASTA format (-F, -R)."""
        with open(path, "w", encoding="utf-8") as f:
            for c in candidates:
                f.write(f">{c.forward_id} Pair={c.pair_id} Role=Forward Tm={c.forward_tm}C GC={c.forward_gc}%\n{c.forward_sequence}\n")
                f.write(f">{c.reverse_id} Pair={c.pair_id} Role=Reverse Tm={c.reverse_tm}C GC={c.reverse_gc}%\n{c.reverse_sequence}\n")
                if c.probe_sequence and c.probe_id:
                    f.write(f">{c.probe_id} Pair={c.pair_id} Role=Probe Tm={c.probe_tm}C GC={c.probe_gc}%\n{c.probe_sequence}\n")
