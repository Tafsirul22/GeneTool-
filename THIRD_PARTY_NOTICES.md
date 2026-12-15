# Third-Party Notices and Acknowledgements

GeneTool is built on the open source projects below. Each is used under
its own licence, and each keeps its own copyright. This file is generated
by `packaging/generate_notices.py` from `genetool/credits.py`, so it names
the versions GeneTool actually ships.

## Libraries

| Project | Version | What it does in GeneTool | Licence | Home |
| --- | --- | --- | --- | --- |
| Primer3 | 2.4.0 | designs primers and scores them thermodynamically | GPL-2.0-or-later | <https://primer3.org/> |
| Biopython | 1.86 | parses sequence formats and handles sequence records | Biopython License (BSD-like) | <https://biopython.org/> |
| scikit-bio | 0.7.4 | aligns sequences and builds distance matrices and trees | BSD-3-Clause | <https://scikit.bio/> |
| NumPy | 2.4.0 | does the numerical work behind the analyses | BSD-3-Clause | <https://numpy.org/> |
| Matplotlib | 3.10.8 | draws the trees, plots and exported figures | Matplotlib License (PSF-based) | <https://matplotlib.org/> |
| Qt for Python (PySide6) | 6.12.0 | provides the interface toolkit | LGPL-3.0 | <https://www.qt.io/qt-for-python> |
| HTTPX | 0.28.1 | makes the HTTPS requests to NCBI, UniProt and UCSC | BSD-3-Clause | <https://www.python-httpx.org/> |
| defusedxml | 0.7.1 | parses XML from the network safely | PSF-2.0 | <https://github.com/tiran/defusedxml> |
| keyring | 25.7.0 | keeps your NCBI API key in Windows Credential Manager | MIT | <https://github.com/jaraco/keyring> |
| pydantic | 2.13.4 | validates the data models | MIT | <https://docs.pydantic.dev/> |
| python-docx | 1.2.0 | writes the Word reports | MIT | <https://python-docx.readthedocs.io/> |

## Data sources

GeneTool retrieves data from the public services below. It sends only the
query you make and the contact e-mail you configure, as those services ask
of automated clients. The data itself remains subject to each service's
own terms.

| Service | Used for | Terms |
| --- | --- | --- |
| NCBI E-utilities | sequence and annotation retrieval | <https://www.ncbi.nlm.nih.gov/books/NBK25501/> |
| UniProt | protein records and annotation | <https://www.uniprot.org/> |
| UCSC Genome Browser | genome sequence by coordinate | <https://genome.ucsc.edu/> |

## Licence obligations GeneTool must meet

- **Primer3 (`primer3-py`) is GPL-2.0-or-later.** A build that bundles it is
  a combined work, so the binary GeneTool distributes is offered under
  GPL-3.0 (taken under the "or later" option, which is compatible with the
  Apache-2.0 terms on GeneTool's own code). Anyone who receives that binary
  is entitled to the corresponding source.
- **Qt for Python (PySide6) is LGPL-3.0.** Recipients must be able to
  replace the Qt libraries. GeneTool ships Qt as separate library files
  rather than statically linked, and the source is available from the Qt
  Project.
- GeneTool's own source code is offered under the Apache License 2.0; see
  `LICENSE` and `NOTICE`.

## Name and mark

The Apache-2.0 licence covers the code. It does not grant rights in the
name "GeneTool" or in the GeneTool mark and wordmark. A modified or
redistributed copy must not present itself as GeneTool or use its mark
without permission from the copyright holder.
