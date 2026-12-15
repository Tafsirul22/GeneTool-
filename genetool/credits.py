"""The one place that records what GeneTool is built on.

Every surface that credits a dependency reads this list: the Home footer, the
"powered by" line on each tool page, the Acknowledgements tab in the About
dialog, and the generated THIRD_PARTY_NOTICES.md. Keeping one list means a
dependency cannot be credited in one place and forgotten in another.

Versions are read from the installed distribution at runtime rather than
written down, so a credit can never name a version that is not the one
actually running.
"""

from __future__ import annotations

import importlib.metadata as _md
from dataclasses import dataclass
from typing import List, Optional


@dataclass(frozen=True)
class Engine:
    name: str          # how the project calls itself
    dist: str          # the installed distribution name, for the version
    what: str          # what it does in GeneTool, in plain words
    licence: str       # SPDX identifier, or the project's own licence name
    url: str
    page: Optional[str] = None   # the GeneTool page it powers, if one

    def version(self) -> str:
        try:
            return _md.version(self.dist)
        except Exception:
            return ""

    def credit(self) -> str:
        v = self.version()
        return f"{self.name} {v}" if v else self.name


ENGINES: List[Engine] = [
    Engine("Primer3", "primer3-py",
           "designs primers and scores them thermodynamically",
           "GPL-2.0-or-later", "https://primer3.org/", "primer_design"),
    Engine("Biopython", "biopython",
           "parses sequence formats and handles sequence records",
           "Biopython License (BSD-like)", "https://biopython.org/", "tools"),
    Engine("scikit-bio", "scikit-bio",
           "aligns sequences and builds distance matrices and trees",
           "BSD-3-Clause", "https://scikit.bio/", "phylo"),
    Engine("NumPy", "numpy",
           "does the numerical work behind the analyses",
           "BSD-3-Clause", "https://numpy.org/"),
    Engine("Matplotlib", "matplotlib",
           "draws the trees, plots and exported figures",
           "Matplotlib License (PSF-based)", "https://matplotlib.org/"),
    Engine("Qt for Python (PySide6)", "PySide6",
           "provides the interface toolkit",
           "LGPL-3.0", "https://www.qt.io/qt-for-python"),
    Engine("HTTPX", "httpx",
           "makes the HTTPS requests to NCBI, UniProt and UCSC",
           "BSD-3-Clause", "https://www.python-httpx.org/", "fetcher"),
    Engine("defusedxml", "defusedxml",
           "parses XML from the network safely",
           "PSF-2.0", "https://github.com/tiran/defusedxml"),
    Engine("keyring", "keyring",
           "keeps your NCBI API key in Windows Credential Manager",
           "MIT", "https://github.com/jaraco/keyring", "settings"),
    Engine("pydantic", "pydantic",
           "validates the data models",
           "MIT", "https://docs.pydantic.dev/"),
    Engine("python-docx", "python-docx",
           "writes the Word reports",
           "MIT", "https://python-docx.readthedocs.io/", "cloning"),
]

# Data sources are not libraries, but they deserve naming just as much.
DATA_SOURCES = [
    ("NCBI E-utilities", "sequence and annotation retrieval",
     "https://www.ncbi.nlm.nih.gov/books/NBK25501/"),
    ("UniProt", "protein records and annotation",
     "https://www.uniprot.org/"),
    ("UCSC Genome Browser", "genome sequence by coordinate",
     "https://genome.ucsc.edu/"),
]


def engines_for(page: str) -> List[Engine]:
    """The engines worth naming on a given page."""
    return [e for e in ENGINES if e.page == page]


def powered_by(page: str) -> str:
    """A one-line credit for a tool page, or "" when nothing stands out."""
    named = engines_for(page)
    if not named:
        return ""
    return "Powered by " + " and ".join(e.credit() for e in named)


def summary_line() -> str:
    """The short credit line for the home screen."""
    first = [e.name for e in ENGINES[:6]]
    return "Built on " + ", ".join(first) + " and other open source projects"
