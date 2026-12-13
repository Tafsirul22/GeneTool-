# GeneTool v1.0 — Developer & Architecture Guide

---

## 1. Architectural Architecture & Dependency Graph

GeneTool enforces a strict unidirectional dependency structure:
```
GUI (PySide6)
  └── Services (fetch, derivation, export, job runner)
        ├── Storage (SQLite WAL, raw store, project bundle, paths)
        ├── Providers (NCBI Entrez, UniProt REST, resolution)
        └── Core (pure Python models, parsers, sequence ops, translation, ORF)
```
- **Core:** Contains zero Qt code, zero network calls, and zero external side effects. Fully testable in headless isolation.
- **Providers:** Implements NCBI E-utilities (`esearch`, `esummary`, `efetch`, `elink`) and UniProt behind a uniform interface with token bucket rate limiting.
- **Storage:** SQLite metadata store in WAL mode, byte-for-byte immutable raw store with SHA-256 checksums, and `.gtproj` project bundles.
- **Services:** Coordinates background retrieval, local derivations, and exports.
- **GUI:** Thin PySide6 native widgets with UI updates restricted strictly to Qt signals emitted from background worker threads.

---

## 2. Coordinate System Specification

- **Internal Conventions:** All coordinates in memory, models, and algorithms use **0-based half-open intervals**: `[start, end)`.
  - `start`: 0-indexed, inclusive.
  - `end`: 0-indexed, exclusive.
  - Length is always `end - start`.
- **I/O Boundaries:**
  - **GenBank Flat Files:** GenBank uses 1-based inclusive coordinates (`start..end`). The parser converts: `internal_start = gb_start - 1`, `internal_end = gb_end`.
  - **GFF3 / GTF Files:** GFF uses 1-based inclusive coordinates. The parser converts: `internal_start = gff_start - 1`, `internal_end = gff_end`.
  - **Exporters:** Exporters explicitly convert internal `[start, end)` back into 1-based format (`start + 1..end`).

---

## 3. Development Setup & Testing

### 3.1 Environment Setup
```cmd
# Create virtual environment (optional)
python -m venv .venv
.venv\Scripts\activate

# Install all dependencies and development tools
pip install -r requirements.txt
```

### 3.2 Running Automated Tests
```cmd
# Run headless Tier A tests (Unit, Property, Providers, Acceptance 1-11)
python -m pytest tests/ -v -m "not gui"

# Run GUI smoke test (Tier B, requires desktop display)
python -m pytest tests/test_gui.py -v

# Run entire test suite
python -m pytest tests/ -v

# Run CLI built-in self-diagnostics
python -m genetool.cli.main --selftest
```

---

## 4. Packaging Standalone Windows Distribution

### 4.1 PyInstaller Standalone Executable & Portable Zip
To build the standalone `--onedir` distribution and zip package:
```cmd
python packaging/build_package.py
```
Outputs:
- `dist\GeneTool\GeneTool.exe`
- `dist\GeneTool-v1.0.0-Windows-x64-Portable.zip`

### 4.2 Inno Setup 6 Installer Compilation
If Inno Setup 6 is installed on the host machine:
```cmd
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" packaging\setup.iss
```
Outputs:
- `dist\GeneTool-Setup-1.0.0.exe`

Installer Features:
- Per-user installation to `{localappdata}\Programs\GeneTool` (no Administrator elevation required).
- Fixed `AppId={{8B41F0A6-9C9D-4F1E-9C64-41DE85848C17}}`.
- File association for `.gtproj` bundles.
- Preserves user projects in `Documents\GeneTool Projects` and library data on upgrade and uninstall.

---

## 5. Security & Resource Rules

1. **DefusedXML:** Untrusted XML payloads from NCBI are parsed exclusively via `defusedxml.ElementTree` to prevent entity expansion (Billion Laughs) attacks.
2. **Keyring Credentials:** NCBI API keys are stored in Windows Credential Manager (`keyring`), never written to SQLite, `.gtproj` bundles, logs, or exports.
3. **Zip Slip Defense:** Project bundle import strictly validates extracted relative paths to prevent path traversal directory overwrite attacks.
4. **Streaming for Large Records:** Sequences exceeding threshold (50 Mb) are streamed to disk rather than held as monolithic in-memory strings to respect 8 GB RAM PC constraints.
