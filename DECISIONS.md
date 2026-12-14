# Architecture and Implementation Decisions

### DECISION-001: Target Platform & Python Compatibility
- **Context:** User requested Windows 11 workstation support, running Python 3.13.14 64-bit with 8 GB RAM target.
- **Decision:** Target Python 3.11-3.13 64-bit on Windows 11. Core and CLI are platform-independent for portability and headless automated testing, while GUI and packaging feature native Windows integration (PySide6, Windows Credential Manager via `keyring`, Windows standard application directories).
- **Status:** Approved.

### DECISION-002: GUI Framework Choice
- **Context:** PySide6 vs PyQt. Prompt prohibits PyQt due to GPL licensing constraints.
- **Decision:** PySide6 (LGPLv3) is used exclusively for all GUI components. Native widgets are used without embedded web browsers to conserve memory and maintain responsiveness within 8 GB RAM.
- **Status:** Approved.

### DECISION-003: XML Parsing Security
- **Context:** NCBI returns XML payloads for `esearch`, `esummary`, and `elink`. Untrusted remote XML could present entity expansion vulnerabilities.
- **Decision:** `defusedxml.ElementTree` is used for all NCBI XML parsing to mitigate XML bombs and entity injections.
- **Status:** Approved.

### DECISION-004: Credential Storage
- **Context:** NCBI API key must not be stored in plaintext configuration files, SQLite databases, logs, or exports.
- **Decision:** Store the NCBI API key strictly in the Windows Credential Manager via the `keyring` library under service name `GeneTool_NCBI_API_Key`. If keyring is unavailable or headless mock is used in automated test environments, fall back to a secure in-memory session cache only.
- **Status:** Approved.

### DECISION-005: Project Bundle Format (.gtproj)
- **Context:** Needs atomic saving, offline portability, and defensive opening against path traversal (Zip Slip).
- **Decision:** Projects are stored as either an uncompressed directory or a zipped `.gtproj` archive containing:
  - `manifest.json`: Schema version, app version, creation timestamp, record index
  - `project.sqlite`: Structured metadata, relationships, features, jobs, derivations (WAL mode)
  - `raw/`: Immutable raw retrieved files with SHA-256 integrity validation
  - `derived/`: Locally derived sequences (transcripts, CDS, proteins, predicted ORFs)
  - `reports/`: Exported summary and diagnostic logs
  - `logs/`: Application operation logs
  Zip extraction strictly validates member filenames to prevent Zip Slip directory traversal.
- **Status:** Approved.

### DECISION-006: Internal Coordinate System
- **Context:** GenBank and GFF3 use 1-based inclusive coordinates (`[start, end]`). Python and Biopython slices use 0-based half-open coordinates (`[start, end)`).
- **Decision:** All internal models and operations use **0-based half-open coordinates** `[start, end)`. Conversion happens strictly at the I/O boundary (parsers and exporters) with rigorous unit tests for off-by-one errors.
- **Status:** Approved.

### DECISION-007: Resolution Policy & User Choice
- **Context:** Ambiguities frequently occur when an accession points to multiple CDS isoforms or when a genomic record contains thousands of genes.
- **Decision:** Resolution policy is deterministic. When unambiguous (e.g. `NM_` to mRNA), direct retrieval occurs. When ambiguous (e.g., genomic to protein, multiple CDS features, or multiple linked proteins), candidates are extracted with full metadata and presented to the user to choose. Automatic substitution of genomic DNA for mRNA or protein is strictly forbidden.
- **Status:** Approved.

### DECISION-008: Large Record Guard
- **Context:** Chromosome records (e.g., human chromosomes >100 MB GenBank) will exhaust memory if held as in-memory strings on 8 GB RAM machines.
- **Decision:** Threshold defaults to 50 MB (configurable). When the pre-download size exceeds this threshold, the user is prompted to choose between region download (`seq_start`/`seq_stop`), gene-level extraction, or explicit full download streamed directly to disk in chunks.
- **Status:** Approved.

### DECISION-009: License Placeholder
- **Context:** Owner has not yet published an open source or proprietary license.
- **Decision:** As instructed in section 12 of the prompt, a placeholder LICENSE marked "to be chosen by the owner" is used, ensuring full license compatibility across all inspected dependencies.
- **Status:** Approved.

### DECISION-010: Codon-Aware Multiple Sequence Alignment
- **Context:** Standard nucleotide alignment often inserts gap lengths that are not multiples of 3, disrupting codon triplet boundaries and creating artificial frameshifts in CDS regions.
- **Decision:** Implement both standard Progressive MSA and Codon-Aware MSA. In Codon-Aware mode, CDS sequences are translated to amino acids, aligned globally, and mapped back into nucleotide space using triplet gaps (`---`), guaranteeing preservation of biological reading frames.
- **Status:** Approved.

### DECISION-011: Mathematical Grounding for Phylogenetics & ML
- **Context:** Tree reconstruction and likelihood calculations must be mathematically rigorous and verifiable without third-party binary dependencies (such as RAxML or FastTree).
- **Decision:**
  - Saitou & Nei (1987) Neighbor-Joining and Sneath & Sokal (1973) UPGMA algorithms implemented from first principles.
  - Pairwise distance models implemented: p-distance, Jukes-Cantor (JC69), Kimura 2-Parameter (K2P with transition/transversion matrix), and Poisson correction for proteins.
  - Branch support via non-parametric bootstrap resampling (random sampling of alignment columns with replacement).
  - Maximum Likelihood tree log-likelihood calculated via Felsenstein's (1981) pruning dynamic programming algorithm under JC69, with AIC and BIC reporting.
- **Status:** Approved.

### DECISION-012: Dedicated Windows Setup Installer (.exe)
- **Context:** The host machine does not have Inno Setup compiler (`ISCC.exe`) installed, but the user requested an installable app.
- **Decision:** Build a dedicated, single-file Windows setup installer wizard (`GeneTool-Setup-1.0.0.exe`) using a native PySide6 setup application compiled via PyInstaller with the full portable payload embedded. The installer extracts files into `%LOCALAPPDATA%\Programs\GeneTool` (requiring no admin rights or UAC elevation), creates Desktop and Start Menu shortcuts, registers the `.gtproj` file association in the Windows registry, and provides an uninstaller script.
- **Status:** Approved.

### DECISION-013: Design System Overhaul & Qt Stylesheet Inheritance Fix
- **Context:** User provided screenshot showing cards with clipped, boxed text and dark gray borders around every label due to Qt stylesheet inheritance (`QFrame` styling applying to child `QLabel`s).
- **Decision:** Overhaul the entire visual theme (`LIGHT_STYLE` and `DARK_STYLE`) into an elevated, modern workstation design using `Segoe UI Variable`. Strict selector scoping (`QFrame.dashboardCard`, `QFrame#projectCard`) with explicit borderless child labels completely eliminates the border bug. Incorporate distinct action cards with colored icon badges, subtle borders, high contrast badges, and 32px table rows.
- **Status:** Approved.

### DECISION-014: Resolved Setup Installer Thread Method Shadowing Bug
- **Context:** User reported that clicking "Install" in `GeneTool-Setup-1.0.0.exe` froze at 0% with "Installing GeneTool...".
- **Decision:** In `packaging/installer_wizard.py`, `InstallWorker.__init__` assigned `self.start = start` (boolean for Start Menu shortcut), which shadowed `QThread.start()` with a boolean. When `self.worker.start()` was invoked, Python raised `TypeError: 'bool' object is not callable`, freezing the wizard on the progress screen without starting extraction. Renamed `self.start` to `self.create_start`, moved `InstallWorker` to module-level, added real-time per-file extraction progress updates, and recompiled `GeneTool-Setup-1.0.0.exe` and `GeneTool-v1.1-Windows-x64-Distribution.zip`.
- **Status:** Approved.

### DECISION-015: Accession Input Sniffing & SQLite Feature Scoping Fixes
- **Context:** User reported batch accession input (`NM_000546.6, NP_000537.3, P01308, NC_045512.2, M10098.1`) loaded only 1 accession, and starting retrieval failed or threw SQLite unique constraint collisions.
- **Decision:**
  1. In `genetool/core/importer.py`, changed delimiter parsing to tokenize comma/semicolon/tab/newline lists cleanly when no structured tabular CSV header is detected.
  2. In `genetool/storage/db.py`, qualified feature primary keys with record IDs (`f"{record.id}_{f.id}_{f_idx}"`) and used `INSERT OR REPLACE INTO features`, resolving collisions when different records contain identical generic feature IDs (`CDS_1`, `gene_1`).
- **Status:** Approved.

### DECISION-016: UI Button Layout De-cluttering & Comprehensive Cross-Module Wiring
- **Context:** User screenshot showed clipped button text ("Start Downlo", "Retry Faile", "ose Candida", "n Workspa") in Fetcher results, non-functional provider pills, unwired Workspace/Phylo/Task Manager actions, and GFF import errors.
- **Decision:**
  1. Redesigned Fetcher action layout into two clean rows: Row 1 handles lifecycle (`Start Download`, `Pause`, `Cancel`, `Retry Failed` with guaranteed min-widths); Row 2 handles contextual actions (`Open in Workspace`, `Resolve Candidate`, `Export Table`).
  2. Correctly wired all provider pills (`[NCBI]`, `[UniProt]`, `[Auto-detect]`), fixed `WorkspaceView.set_active_record` alias, added `ExportService.export_job_summary_csv`, imported `GffParser.parse_gff` correctly, connected MSA and tree building with full compatibility wrappers, and implemented Task Manager task cancellation.
  3. Created automated end-to-end GUI test suite (`tests/test_gui_all_modules.py`) verifying all 8 views and all interactive buttons, running clean across 68/68 automated tests.
- **Status:** Approved.
