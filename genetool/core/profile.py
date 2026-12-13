"""Developer profile, academic background, research experience, and acknowledgements metadata."""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional
import genetool


@dataclass
class DeveloperProfile:
    name: str = "Tafsirul Sharif Shuvo"
    title: str = "Biotechnology Undergraduate | Bioinformatics & Computational Biology Enthusiast"
    degree: str = "Bachelor of Science in Biotechnology"
    institution: str = "BRAC University"
    school: str = "School of Life Sciences"
    location: str = "Dhaka, Bangladesh"
    expected_graduation: str = "2027"

    # Application details
    app_name: str = "GeneTool — Bioinformatics Workstation"
    app_version: str = getattr(genetool, "__version__", "1.2.0")
    app_purpose: str = (
        "A local-first bioinformatics desktop application for sequence retrieval, sequence management, "
        "transcript extraction, protein analysis, multiple sequence alignment, evolutionary analysis, "
        "phylogenetics, and scientific reporting."
    )

    # Verbatim credit & acknowledgements
    initiative_description: str = (
        "An undergraduate biotechnology initiative to make sequence analysis and bioinformatics "
        "workflows more accessible through a local desktop workstation."
    )
    verbatim_acknowledgement: str = "Built by Tafsirul Sharif Shuvo with assistance from Google Antigravity."
    verbatim_note: str = (
        "Google Antigravity was used as an AI-assisted development tool. GeneTool's scientific "
        "functionality, integration, testing, and validation should be credited according to the "
        "contributions actually made."
    )

    # Research and Experience
    research_items: List[Dict[str, str]] = field(default_factory=lambda: [
        {
            "organization": "Bangladesh Council of Scientific and Industrial Research (BCSIR)",
            "role": "Industrial Attachment / Research Intern",
            "year": "2025",
            "summary": (
                "Completed an industrial attachment and scientific research internship. "
                "Gained comprehensive exposure to laboratory research workflows, standard operating "
                "procedures, and experimental biotechnology."
            )
        },
        {
            "organization": "Undergraduate Research — BRAC University",
            "role": "Student Researcher — Xylose-Fermenting Yeast",
            "year": "2025 – Present",
            "summary": (
                "Research focus: Isolation and identification of xylose-fermenting yeast strains from "
                "environmental and agricultural biomass samples in Bangladesh. Applied yeast cultivation, "
                "microbial enrichment, molecular identification, and sequence-based analysis."
            )
        },
        {
            "organization": "Computational Colorectal Cancer Research",
            "role": "Principal Investigator & Assay Designer",
            "year": "2026",
            "summary": (
                "Project Title: 'In-Silico Design of a Dual-Module Recombinant Plasmid Reference Standard "
                "for Colorectal Cancer Mutation and Methylation Assays in Resource-Limited Settings.'\n"
                "Focus on mutation-panel design, methylation-marker analysis, sequence analysis, and "
                "computational assay design.\n"
                "Accepted for an oral presentation at the 5th Asian Student Council Symposium (ASCS2026), "
                "scheduled for November 2026 at Yonsei University, Seoul, South Korea."
            )
        }
    ])

    # Innovation and Leadership
    leadership_items: List[Dict[str, str]] = field(default_factory=lambda: [
        {
            "title": "Bio Troopers — Team Lead",
            "description": "Led the research proposal 'Transforming Agricultural Waste into Bioethanol'."
        },
        {
            "title": "UIHP Innovation Cohort 4, BRAC University — Team Lead",
            "description": "Led team working on a remote bioethanol plant concept using agricultural biomass and distributed production principles."
        },
        {
            "title": "BRAC University Society for Biotechnology",
            "description": "Former Assistant Director, Creative Department."
        },
        {
            "title": "Zero Waste University Challenge",
            "description": "Active participant in the kenaf farming and campus zero-waste sustainability initiative."
        },
        {
            "title": "Bioethanol Innovation",
            "description": "Research interest in converting agricultural residues into bioethanol, including xylose and glucose fermentation, decentralized processing, and waste-to-energy applications."
        }
    ])

    # Technical Skills
    programming_skills: List[str] = field(default_factory=lambda: [
        "Python", "Biopython", "NumPy", "SciPy", "Matplotlib"
    ])
    biological_resources: List[str] = field(default_factory=lambda: [
        "NCBI & GenBank", "UniProt REST API", "Clustal Omega", "Jalview"
    ])
    bioinformatics_workflows: List[str] = field(default_factory=lambda: [
        "DNA, RNA, and protein sequence processing",
        "Sequence retrieval and annotation",
        "Multiple sequence alignment (MSA)",
        "Phylogenetic tree reconstruction (NJ, UPGMA, ML)",
        "CDS extraction and translation",
        "Six-frame ORF prediction",
        "Splice-boundary validation",
        "Primer-design workflows",
        "In-silico mutation and methylation assay design"
    ])
    laboratory_techniques: List[str] = field(default_factory=lambda: [
        "PCR and agarose gel electrophoresis",
        "DNA extraction and purification",
        "Plasmid isolation",
        "SDS-PAGE and Western blotting",
        "ELISA",
        "Microbial and yeast cultivation"
    ])

    # Technology credits & licenses
    tech_credits: List[Dict[str, str]] = field(default_factory=lambda: [
        {"name": "Python 3.13", "license": "PSF License", "role": "Core runtime environment"},
        {"name": "PySide6 / Qt 6.12", "license": "LGPLv3 / Qt Commercial", "role": "Native desktop GUI framework"},
        {"name": "Biopython", "license": "Biopython License", "role": "Biological sequence parsing and translation tables"},
        {"name": "NumPy & SciPy", "license": "BSD 3-Clause", "role": "Matrix algebra and phylogenetic distance algorithms"},
        {"name": "SQLite (via Python stdlib)", "license": "Public Domain", "role": "Local-first ACID database storage with WAL mode"},
        {"name": "httpx & defusedxml", "license": "BSD / Python", "role": "Safe asynchronous REST client and XML parsing with entity attack protection"}
    ])


def get_developer_profile() -> DeveloperProfile:
    return DeveloperProfile()


# Module-level convenience constants
_default_profile = DeveloperProfile()
DEVELOPER_NAME = _default_profile.name
DEVELOPER_AFFILIATION = f"{_default_profile.institution}, {_default_profile.school}"
ORAL_PRESENTATION_CONFERENCE = "5th Asian Student Council Symposium (ASCS2026), Yonsei University, Seoul, South Korea"
VERBATIM_ACKNOWLEDGEMENT = _default_profile.verbatim_acknowledgement

