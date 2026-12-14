# Changelog

All notable changes to the GeneTool workstation are documented in this file.

## [1.1.0] - 2026-10-19

### Added
- **Multiple Sequence Alignment (MSA):**
  - Global pairwise sequence alignment using the Needleman-Wunsch dynamic programming algorithm.
  - Progressive Multiple Sequence Alignment with guide-tree profile consensus.
  - Codon-Aware CDS alignment: translates nucleotide coding sequences, aligns proteins, and projects codons back using triplet gaps (`---`), preserving reading frames and preventing artificial frameshifts.
  - Clustal W (1.81) and multi-FASTA alignment export.
- **Genetic Distance Modeling:**
  - Uncorrected p-distance calculation for nucleotides and amino acids.
  - Jukes-Cantor 1969 (JC69) multiple-hit nucleotide correction model.
  - Kimura 2-Parameter (K2P) transition vs transversion distance model.
  - Poisson correction distance model for protein sequences.
- **Phylogenetic Reconstruction & Tree Engine:**
  - Saitou & Nei (1987) Neighbor-Joining (NJ) clustering algorithm.
  - Sneath & Sokal (1973) UPGMA ultrametric tree reconstruction algorithm.
  - Full bidirectional Newick parser and serializer with branch lengths and node support labels.
  - Non-parametric bootstrap resampling (10 to 1,000 replicates) for branch support estimation.
- **Maximum Likelihood Evaluation:**
  - Felsenstein's (1981) post-order tree traversal pruning algorithm under the JC69 Markov substitution model.
  - Log-likelihood (\(\ln L\)), Akaike Information Criterion (AIC), and Bayesian Information Criterion (BIC) diagnostics.
- **Interactive 2D Graphical Tree Viewer (PySide6):**
  - Zoomable, pannable 2D tree canvas with Phylogram and Cladogram display modes.
  - Real-time display toggles for branch lengths and bootstrap percentages.
  - High-resolution PNG and Newick tree export.
- **Windows Setup Installer Wizard:**
  - Standalone single-executable setup wizard (`dist/GeneTool-Setup-1.0.0.exe`).
  - Installs to `%LOCALAPPDATA%\Programs\GeneTool` without requiring administrator privileges.
  - Creates Desktop and Start Menu shortcuts, associates `.gtproj` project files, and generates a clean uninstaller.
  - Headless/silent install mode via `/S` or `--silent`.
- **CLI Commands:**
  - `genetool-cli align`, `genetool-cli tree`, and `genetool-cli ml`.
  - Expanded built-in verification suite from 8 to 11 automated test suites (`genetool-cli --selftest`).

## [1.0.0] - 2026-10-19

### Added
- **Core Biological Engine:**
  - Table-driven accession classifier supporting RefSeq (`NC_`, `NG_`, `NT_`, `NW_`, `AC_`, `NM_`, `NR_`, `XM_`, `XR_`, `NP_`, `XP_`, `WP_`, `YP_`, `AP_`), GenBank nucleotide & protein formats, and UniProt (6/10 characters + isoforms).
  - Explicit rejection of obsolete numeric GI numbers with informative explanation.
  - Full IUPAC nucleotide degenerate complementation and reverse complementation.
  - Multi-record FASTA, GenBank flat file, and GFF3/GTF parsers with coordinate boundary checks.
  - Genetic translation engine supporting all NCBI genetic code tables (1-33), `codon_start`, frame selection (+1, +2, +3, -1, -2, -3), alternative initiation codons, `transl_except` (selenocysteine), and comparison against reference protein.
  - Six-frame ORF prediction engine with circular genome wrap-around support, nested ORF policies, and strict `PREDICTED` tagging.
- **Providers & Retrieval Pipeline:**
  - NCBI Entrez E-utilities provider (`esearch`, `esummary`, `efetch`, `elink`) with token bucket rate limiting (3 req/s unauthenticated, 10 req/s with key).
  - UniProt REST API provider for protein sequences and cross-references.
  - Exponential backoff with jitter on 429 and 5xx responses, honouring `Retry-After`.
  - Secure storage of NCBI API keys in Windows Credential Manager via `keyring`.
  - Resolution policy preventing silent genomic-for-protein substitution, discovering candidates when ambiguous.
  - Large-record guard (>50 Mb check, region download, streaming directly to disk).
  - Background fetch pipeline with pause, resume, cancel, and strict offline mode.
- **Storage & Workstation Architecture:**
  - SQLite metadata database with WAL mode, foreign keys, and schema migrations.
  - Byte-for-byte immutable raw store with SHA-256 verification.
  - Standalone project bundles (`.gtproj` archives and folder format) with Zip Slip directory traversal defense.
  - Offline global library with update checks, safe deletion preview, and file integrity audits.
- **Desktop Graphical Interface (PySide6):**
  - Native workstation interface with Home, Sequence Fetcher, Local Library, Sequence Workspace, Transcript & Protein Tools, Task Monitor, and Settings screens.
  - Candidate selection modal dialog for ambiguous resolutions.
  - Large-record guard dialog offering sub-region extraction.
  - Non-modal persistent alert banner for scientific warnings.
  - Light and Dark themes following Windows 11 system styling.
- **CLI & Automation:**
  - Headless CLI (`genetool-cli`) running all fetch, derivation, export, and library workflows.
  - Built-in `--selftest` diagnostic suite.
  - Windows terminal auto-installer (`install.bat`) and application launchers (`run.bat`, `run_cli.bat`).
  - PyInstaller `--onedir` distribution and portable zip bundle (`GeneTool-v1.0.0-Windows-x64-Portable.zip`).
  - Inno Setup 6 installer script (`setup.iss`).
