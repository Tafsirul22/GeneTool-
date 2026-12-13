# GeneTool Workstation — Release v1.0
**Sequence Fetcher + Local Derivation Workstation for Windows 11**

GeneTool is a native desktop workstation engineered for molecular biologists, bioinformaticians, and genetic researchers. It provides resilient background sequence retrieval from NCBI and UniProt, an offline local sequence repository, and exact local feature extraction, CDS translation, and ORF prediction.

---

## Key Highlights

- **Automated Terminal Installer (`install.bat`):** Single-click installation that configures all Python libraries and runs built-in diagnostics automatically in the terminal before launching the workstation UI.
- **Resilient Sequence Retrieval:**
  - Batch downloads from NCBI Entrez E-utilities (`esearch`, `esummary`, `efetch`, `elink`) and UniProt REST behind a unified interface.
  - Zero silent substitutions: strictly differentiates genomic DNA, mRNA/transcript, and protein sequences.
  - Rate limiting (3 req/s without key, 10 req/s with key) with exponential backoff and `Retry-After` handling.
  - Secure credential storage: NCBI API keys stored exclusively in **Windows Credential Manager** via `keyring`.
  - Large-record guard: Prevents out-of-memory crashes on 8 GB RAM machines for records >50 Mb, offering sub-region extraction.
- **Local Feature Extraction & Splicing:**
  - Splicing of multi-exon features (`join`), minus-strand transcription ordering, `order`, and circular origin spanning.
  - User-supplied GFF3/GTF parsing with coordinate boundary and sequence ID validation.
- **Translation & Reference Comparison:**
  - Translates CDS sequences across reading frames (`+1`, `+2`, `+3`, `-1`, `-2`, `-3`), honoring `codon_start`, genetic code tables (1–33), and `transl_except` (selenocysteine).
  - Validates derived proteins against reference `/translation` qualifiers, reporting exact % identity and mismatch positions.
- **ORF Prediction Engine:**
  - Six-frame open reading frame finder with origin-spanning circular genome support.
  - Strictly labelled **`[PREDICTED]`** and stored separately from experimentally annotated CDS records.
- **Offline Storage & Portable Projects:**
  - SQLite database in WAL mode with full schema migrations.
  - Byte-for-byte immutable raw store with SHA-256 checksum integrity verification.
  - Standalone project bundles (`.gtproj` archives) with Zip Slip directory traversal defense.

---

## Installation & Running

### Windows Terminal Auto-Installer
Double-click `install.bat` or run:
```cmd
.\install.bat
```
This script upgrades pip, installs all required packages (`biopython`, `PySide6`, `httpx`, `defusedxml`, `keyring`, `pydantic`), and runs the verification suite.

### Launching the Graphical User Interface
```cmd
run.bat
```
Or directly:
```cmd
python -m genetool.gui.app
```

### Running the Headless CLI
```cmd
run_cli.bat --help
```
Or run built-in self-tests:
```cmd
python -m genetool.cli.main --selftest
```

---

## Standalone Distribution & Packaging

- **Single-File Setup Installer Wizard:** Located at `dist/GeneTool-Setup-1.0.0.exe` (Standalone Windows installer executable with GUI setup wizard, Desktop/Start Menu shortcut creation, `.gtproj` project file association, and clean uninstaller).
- **Standalone Portable Zip:** Located at `dist/GeneTool-v1.0.0-Windows-x64-Portable.zip` (73.60 MB archive, contains standalone `GeneTool.exe` without requiring Python pre-installed).
- **Direct Executable:** Located at `dist/GeneTool/GeneTool.exe` (11.4 MB compiled binary, ready to run directly).
- **Inno Setup Script:** `packaging/setup.iss` provides per-user installation, `.gtproj` file association, and upgrade safety.

---

## Test Verification Summary

- **Total Automated Tests:** 78 passed (100% pass rate).
- **Pytest Suite:** 67 passed (`pytest tests/ -v`).
- **CLI Selftests:** 11 passed (`genetool-cli --selftest`).
- Full report available in [`docs/TEST_REPORT.md`](file:///e:/Antigravity/docs/TEST_REPORT.md).

---

## Documentation

- [User Manual](file:///e:/Antigravity/docs/USER_MANUAL.md)
- [Developer & Architecture Guide](file:///e:/Antigravity/docs/DEVELOPER_GUIDE.md)
- [Test Report](file:///e:/Antigravity/docs/TEST_REPORT.md)
- [Architecture & Implementation Decisions](file:///e:/Antigravity/DECISIONS.md)
- [Feature Implementation Status](file:///e:/Antigravity/STATUS.md)
- [Dependency License Audit](file:///e:/Antigravity/DEPENDENCIES.md)
- [Third-Party Notices](file:///e:/Antigravity/THIRD_PARTY_NOTICES.md)
- [Changelog](file:///e:/Antigravity/CHANGELOG.md)
