# Dependency License Audit

This document lists all runtime, development, and packaging dependencies of GeneTool v1, along with their licenses and audit results.

| Package | Version Range | License | Role | Copyleft Contagion Risk |
|---|---|---|---|---|
| `biopython` | >=1.83 (1.86 installed) | Biopython License Agreement (BSD-like) | Sequence processing, feature extraction, GenBank/FASTA parsing | None (permissive) |
| `PySide6` | >=6.6.0 (6.12.0 installed) | LGPLv3 | Native GUI framework (Qt 6 bindings) | Low (used as dynamic libraries; no PyQt GPL contagion) |
| `httpx` | >=0.27.0 (0.28.1 installed) | BSD-3-Clause | HTTP client for NCBI E-utilities and UniProt REST | None (permissive) |
| `defusedxml` | >=0.7.1 (0.7.1 installed) | Python-2.0 / PSF | Defending against XML entity expansion / XML bomb attacks in NCBI XML payloads | None (permissive) |
| `keyring` | >=24.3.0 (25.7.0 installed) | MIT | Secure storage of NCBI API key in Windows Credential Manager | None (permissive) |
| `pydantic` | >=2.6.0 (2.13.4 installed) | MIT | Data models, project serialization validation | None (permissive) |
| `pytest` | >=8.0.0 (9.1.1 installed) | MIT | Test framework (dev/test only) | None (permissive) |
| `pytest-qt` | >=4.4.0 (4.5.0 installed) | MIT | GUI testing fixtures (dev/test only) | None (permissive) |
| `hypothesis` | >=6.98.0 (6.170.2 installed) | MPL-2.0 | Property-based testing (dev/test only) | None in production (test only) |
| `pyinstaller` | >=6.5.0 (6.22.3 installed) | GPLv2+ with packaging exception | Packaging standalone binaries (build-tool only) | Packaging exception permits packaging proprietary code |

## Compliance Notes
1. **PyQt was explicitly excluded** to avoid GPL obligations. PySide6 (official Qt for Python under LGPLv3) is used.
2. **DefusedXML** is used for all NCBI XML parsing to protect against XML entity expansion vulnerabilities (Billion Laughs / quadratic blowup).
3. **No proprietary or restricted libraries** are included.
