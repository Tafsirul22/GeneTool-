"""
Scientific Methodology & Guidance Assistant for Primer Design.

Grounded in DeepMind Science Skills principles:
- biopython: IUPAC ambiguity handling, sequence validation, melting thermodynamics
- ncbi_sequence_fetch: Accession acquisition & refseq grounding
- dbsnp_database: 3' SNP masking to prevent allele drop-out in diagnostic PCR
- ucsc_conservation_and_tfbs: Vertebrate/mammalian conservation to pick robust primers
- literature_search_europepmc & pubmed_database: Authoritative literature citations
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional


@dataclass
class ScientificCitation:
    title: str
    authors: str
    journal: str
    year: int
    doi: str
    pmid: Optional[str] = None
    summary: str = ""


class ScienceMethodologyAssistant:
    """Provides grounded biophysical and bioinformatics guidance for PCR assays."""

    CITATIONS = [
        ScientificCitation(
            title="Primer3—new capabilities and interfaces",
            authors="Untergasser A, Cutcutache I, Koressaar T, et al.",
            journal="Nucleic Acids Research",
            year=2012,
            doi="10.1093/nar/gks596",
            pmid="22730293",
            summary="Definitive reference for Primer3 core algorithms and thermodynamic scoring models."
        ),
        ScientificCitation(
            title="A unified view of polymer, dumbbell, and oligonucleotide DNA nearest-neighbor thermodynamics",
            authors="SantaLucia J Jr.",
            journal="Proc Natl Acad Sci USA",
            year=1998,
            doi="10.1073/pnas.95.4.1460",
            pmid="9465037",
            summary="Standard SantaLucia (1998) unified thermodynamic parameters for enthalpy, entropy, and Gibbs free energy."
        ),
        ScientificCitation(
            title="Biopython: freely available Python tools for computational molecular biology and bioinformatics",
            authors="Cock PJA, Antao T, Chang JT, et al.",
            journal="Bioinformatics",
            year=2009,
            doi="10.1093/bioinformatics/btp163",
            pmid="19304878",
            summary="Biopython foundation for sequence operations, IUPAC codes, and file parsers."
        ),
        ScientificCitation(
            title="Exonerate: a generic tool for pairwise sequence comparison",
            authors="Slater GSC, Birney E.",
            journal="BMC Bioinformatics",
            year=2005,
            doi="10.1186/1471-2105-6-31",
            pmid="15713233",
            summary="Introduced IPCRESS (In-silico PCR Experiment Simulation System) for rapid genome-wide screening."
        ),
    ]

    @staticmethod
    def get_citations() -> List[ScientificCitation]:
        return ScienceMethodologyAssistant.CITATIONS

    @staticmethod
    def check_snp_masking_advisory(primer_sequence: str) -> str:
        """
        Advisory on dbSNP masking:
        In clinical diagnostics and PCR assays, genetic variants (SNPs or indels)
        occurring within the last 5 nucleotides of the 3' terminus can reduce
        DNA polymerase elongation efficiency by 100- to 1000-fold, causing allele drop-out.
        """
        seq = primer_sequence.upper()
        if len(seq) < 5:
            return "Primer too short to analyze."

        last_5 = seq[-5:]
        return (
            f"3' Terminus: 5'-...{last_5}-3'. Ensure no high-frequency polymorphisms (MAF > 0.01) "
            "from dbSNP overlap these 5 terminal nucleotides. Even single-base mismatches at the 3' end "
            "severely destabilize Taq polymerase 3'-OH extension and cause false-negative allele drop-out."
        )

    @staticmethod
    def check_conservation_advisory() -> str:
        """Advisory on using UCSC conservation scores for primer placement."""
        return (
            "When designing universal or diagnostic primers across polymorphic strains or related species, "
            "evaluate evolutionary conservation (e.g. vertebrate phyloP / phastCons scores via UCSC). "
            "Positioning primers in ultra-conserved exon boundaries minimizes mutation sensitivity."
        )

    @staticmethod
    def check_thermodynamic_advisory(fwd_tm: float, rev_tm: float, max_tm_diff: float = 2.0) -> List[str]:
        """Biophysical thermodynamic checks."""
        advisories: List[str] = []
        diff = abs(fwd_tm - rev_tm)
        if diff > max_tm_diff:
            advisories.append(
                f"Melting temperature disparity (ΔTm = {diff:.1f} °C > {max_tm_diff} °C): "
                "May lead to unequal primer annealing efficiency and lower yield during thermal cycling."
            )
        if fwd_tm < 55.0 or rev_tm < 55.0:
            advisories.append("Low melting temperature (Tm < 55 °C): Increases risk of non-specific annealing at lower annealing temperatures.")
        elif fwd_tm > 68.0 or rev_tm > 68.0:
            advisories.append("High melting temperature (Tm > 68 °C): May require two-step PCR (annealing and extension at the same temperature, e.g. 68 °C).")
        return advisories
