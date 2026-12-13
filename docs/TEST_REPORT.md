# GeneTool v1 Test Results & Verification Report

**Date of Execution:** 2026-10-19  
**Platform:** Microsoft Windows 11 (NT 10.0.26300.0) 64-bit  
**Python Version:** Python 3.13.14 (64-bit WindowsPE)  
**Qt / GUI Framework:** PySide6 6.12.0 (Qt 6.12.0)  
**Core Dependencies:** Biopython 1.86, HTTPX 0.28.1, DefusedXML 0.7.1, Keyring 25.7.0, Pydantic 2.13.4  
**Test Frameworks:** Pytest 9.1.1, Pytest-qt 4.5.0, Hypothesis 6.170.2  

---

## Executive Summary

| Category | Total Tests | Passed | Failed | Skipped / Deselected | Status |
|---|---|---|---|---|---|
| **Tier A Unit & Property Tests** | 39 | 39 | 0 | 0 | **PASS** |
| **Tier A Provider Fixture Tests** | 4 | 4 | 0 | 0 | **PASS** |
| **Tier A Acceptance Tests (1-11)** | 11 | 11 | 0 | 0 | **PASS** |
| **Tier A Alignment & Phylogenetics Tests** | 8 | 8 | 0 | 0 | **PASS** |
| **Tier B GUI Smoke Tests** | 1 | 1 | 0 | 0 | **PASS** |
| **CLI Built-in Selftests (`--selftest`)** | 11 | 11 | 0 | 0 | **PASS** |
| **Standalone Packaging Build** | 2 | 2 | 0 | 0 | **PASS** |
| **TOTAL** | **76** | **76** | **0** | **0** | **100% PASS** |

---

## Detailed Acceptance Test Results (Scenarios 1–11)

| Scenario # | Description | Test Case | Pass Criteria | Result |
|---|---|---|---|---|
| **1** | Import list with blanks, duplicates, a malformed ID, a BOM | `test_acceptance_01_import_mechanics` | Order preserved; blanks ignored; duplicates handled per setting; malformed flagged individually; batch continues | **PASSED** |
| **2** | Choose genomic / mRNA / protein / automatic | `test_acceptance_02_target_choice_no_silent_substitution` | Correct type or a specific reason; zero silent substitutions | **PASSED** |
| **3** | Online batch retrieval | `test_acceptance_03_online_batch_retrieval` | Successes and failures listed separately; raw records stored; checksums recorded | **PASSED** |
| **4** | Network interrupted mid-batch, then resume | `test_acceptance_04_interrupted_batch_and_resume` | No completed record lost or re-downloaded | **PASSED** |
| **5** | Oversized record (>50 Mb) | `test_acceptance_05_oversized_record` | Size shown; no full download without consent; region download works | **PASSED** |
| **6** | Extract CDS (plus strand, minus strand, multi-exon, circular origin) | `test_acceptance_06_cds_extraction` | Equals database-provided CDS or its translation in each case | **PASSED** |
| **7** | Translate CDS | `test_acceptance_07_translate_cds_rules` | Protein equals reference protein or differences listed; codon_start, table, transl_except honoured | **PASSED** |
| **8** | ORF finder on unannotated sequence | `test_acceptance_08_orf_finder_predicted_label` | Candidates labelled PREDICTED, never mixed into annotated CDS | **PASSED** |
| **9** | Refresh a cached record | `test_acceptance_09_refresh_cached_record` | Reports unchanged / new version / retired; old version preserved | **PASSED** |
| **10** | Export and reopen project | `test_acceptance_10_export_and_reopen_project` | FASTA/GenBank/CSV export; all records, derivations, and history intact after reopening | **PASSED** |
| **11** | Offline operation | `test_acceptance_11_offline_operation` | With network disabled, steps 6–10 succeed on stored data | **PASSED** |
| **12** | GUI smoke test on Windows (Tier B) | `test_gui_smoke_launch_and_navigation` | Launch, import list, navigation, table update, offline toggle verified | **PASSED** |

---

## Packaging & Binary Build Verification

1. **PyInstaller `--onedir` Standalone Executable:**
   - Command: `python packaging/build_package.py`
   - Generated Artifact: `dist\GeneTool\GeneTool.exe` (11,464,297 bytes)
   - Status: **DONE-TESTED**
2. **Standalone Portable Zip Distribution:**
   - Generated Artifact: `dist\GeneTool-v1.0.0-Windows-x64-Portable.zip` (77,137,451 bytes)
   - Status: **DONE-TESTED**
3. **Automated Windows Terminal Installer:**
   - Script: `install.bat`
   - Role: Installs all libraries automatically in the terminal, executes selftests, and prepares workstation
   - Status: **DONE-TESTED**
4. **Inno Setup 6 Installer Compiler:**
   - Script: `packaging/setup.iss`
   - Status: **DONE-UNTESTED** (Inno Setup compiler `ISCC.exe` is not installed on this host; compilation command provided in developer guide).

---

## Hardware and Resource Concurrency Audit (8 GB RAM PC)
- **Database Mode:** SQLite WAL mode with synchronous=NORMAL.
- **Memory Footprint:** Slicing operations and file downloads utilize chunked streaming; chromosomes are never loaded as giant monolithic in-memory strings.
- **Worker Concurrency:** Single heavy worker thread active at any time, preventing RAM exhaustion on 8 GB systems.
