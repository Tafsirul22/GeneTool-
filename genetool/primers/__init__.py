"""
GeneTool Primer Design & In-Silico PCR Package.

Integrates:
- Primer3 (high-performance oligonucleotide design & thermodynamics)
- OLC-Bioinformatics in_silico_PCR (IPCRESS workflow & probe evaluation)
- DeepMind Science Skills methodology guidance
"""

from genetool.primers.engine_manager import EngineManager
from genetool.primers.inclusion_exclusion import InclusionExclusionEvaluator
from genetool.primers.insilico_pcr_runner import InSilicoPcrRunner
from genetool.primers.models import (
    CandidatePair,
    InSilicoPcrParams,
    PairEvaluation,
    PcrProduct,
    Primer3DesignParams,
    PrimerEvaluation,
    ProbeResult,
)
from genetool.primers.primer3_runner import Primer3Runner
from genetool.primers.primer3_service import Primer3Service
from genetool.primers.primer_evaluation import PrimerEvaluator
from genetool.primers.probe_evaluator import ProbeEvaluator
from genetool.primers.reference_dataset_manager import ReferenceDatasetManager
from genetool.primers.report_exporter import PrimerReportExporter
from genetool.primers.science_assistant import ScienceMethodologyAssistant


def ensure_primer3_bindings():
    """Ensures primer3 module has its design and thermodynamic methods attached.

    In packaged (PyInstaller) environments or custom python builds where bindings.py
    may not have been auto-imported into top-level primer3 namespace, this helper
    dynamically bridges the Cython bindings and exports.
    """
    try:
        import primer3
        if not hasattr(primer3, "design_primers") or not hasattr(primer3, "calc_tm"):
            try:
                import primer3.bindings as p3_bindings
                for attr in dir(p3_bindings):
                    if not attr.startswith("_"):
                        setattr(primer3, attr, getattr(p3_bindings, attr))
            except Exception as e:
                # Harmless if primer3.bindings is absent in CLI-only environment
                import logging
                logging.getLogger(__name__).debug("Failed to bridge primer3.bindings: %s", e)
        return primer3
    except Exception:
        return None

__all__ = [
    "CandidatePair",
    "EngineManager",
    "InSilicoPcrParams",
    "InclusionExclusionEvaluator",
    "InSilicoPcrRunner",
    "PairEvaluation",
    "PcrProduct",
    "Primer3DesignParams",
    "Primer3Runner",
    "Primer3Service",
    "PrimerEvaluation",
    "PrimerEvaluator",
    "ProbeEvaluator",
    "ProbeResult",
    "ReferenceDatasetManager",
    "PrimerReportExporter",
    "ScienceMethodologyAssistant",
]
