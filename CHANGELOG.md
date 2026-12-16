# Changelog

All notable changes to the GeneTool workstation are documented in this file.

## [1.0.1] - 2026-12-16

### Fixed
- **Cloning and figure export in the installed app.** matplotlib loads an
  output backend lazily the first time a figure is saved in a given format, so
  the packaged build could not write SVG, PDF or EPS and the Cloning Designer
  failed at "drawing figures" with "No module named
  'matplotlib.backends.backend_svg'". All matplotlib backends are now bundled;
  verified by saving every format inside the frozen executable.
- **A misleading construct-validation message.** When a construct's reading
  frame begins downstream of the insert, the "open reading frame" check printed
  a self-contradictory detail ("0 bp short of insert end" even though the stop
  lay past the insert). That case is now reported truthfully — it states that no
  in-frame start was found upstream of the insert, which is the real finding.
  The verdicts themselves are unchanged: a genuinely broken construct still
  fails, as it must.

### Added
- **Guidance throughout the Cloning Designer.** A "What you'll need" window
  lists every input the wizard asks for, what each one means, and exactly where
  to obtain it (NCBI Nucleotide, Addgene, REBASE and so on), and each key field
  now carries a short where-to-get-it caption. You can start from nothing more
  than a gene name.

### Packaging
- The installer now bundles `THIRD_PARTY_NOTICES.md` alongside `LICENSE` and
  `NOTICE`, so the installed application carries the full credits for every
  bundled library (including Primer3, which is GPL-2.0-or-later) and the
  resulting combined-work licensing. The installer's `README-FIRST.txt` now
  states the build's GPL-3.0 licensing instead of only Apache-2.0.

## [1.0.0] - 2026-12-15

First public release. The version was reset from the 1.3.x development line,
which was never released outside this repository, so that the first version
people install is 1.0.0.

### Added
- **A redesigned interface.** One prominent query box answers for the whole
  workstation: paste an accession or a sequence and it opens the fetcher with
  the query already in place; type what you want to do and it opens that tool.
  Below it sit jump-to chips and the full tool inventory in six colour-coded
  families, so nothing is more than two clicks from the front page.
- **A pixel-art identity**, drawn on a real grid rather than resampled, so the
  mark stays crisp at every icon size. `packaging/generate_brand_assets.py`
  regenerates the mark, the wordmark and every icon.
- **A dark theme rebuilt around a deep green palette**, with the six tool
  families given their own accents. Every colour pair was checked: text and
  icons meet WCAG AA in both themes.

### Added (carried over from the 1.3.x line)
- **Learn by Example.** 18 worked examples covering every tool, using small real public datasets (RefSeq, GenBank). Each one opens its tool with the inputs filled in; the learner presses Run.
  - Examples are not bundled with the installer. They are downloaded on request from the `examples/` folder of the GitHub repository, verified against SHA-256 checksums in `examples/manifest.json`, and stored in `%LOCALAPPDATA%\GeneTool\examples`.
  - New sidebar page, an Examples button in the top bar of every window, a first-run offer to download, offline "Install from folder", and an Examples address under Settings > Network.
  - `packaging/update_examples_manifest.py` regenerates the manifest's file list and checksums.

### Fixed
- Maximum-likelihood scoring returned ln L = 0 for any tree whose leaf names contained `_` or other punctuation (every RefSeq accession), because quoted Newick labels kept their quote marks. Newick export now quotes such names.
- Auto-Translate CDS could translate the previously selected transcript after switching to another one.
- Probe evaluation crashed on every use.
- Primer-panel CSV import crashed when a notes column contained commas or semicolons.
- The cloning presets loaded files from the test suite, so they did not work in the installed application. They now use the downloaded example data.
- Settings rows overlapped; the page is now split into tabs (NCBI Access, Network, Appearance, Storage & Logs, About).
- Pages squeezed below their minimum size now scroll instead of overlapping. Drop-downs no longer widen whole panels to fit their longest item. Text contrast meets WCAG AA in both themes. Several dark-theme colours were frozen to their light-theme values.

The entries below are the pre-release development history. They were
numbered 1.1.0 and 1.0.0 while the project was private; they are shown
here as 0.2.0 and 0.1.0 so that 1.0.0 above is unambiguous.

## [0.2.0] - 2026-10-19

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

## [0.1.0] - 2026-10-19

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
