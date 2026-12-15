# GeneTool Workstation
**A Windows desktop bioinformatics workstation — sequence retrieval, transcript & protein derivation, alignment, phylogenetics, primer design with in-silico PCR, primer specificity, and cloning design.**

GeneTool is a native Python/PySide6 desktop workstation engineered for molecular biologists, bioinformaticians, and genetic researchers. It provides resilient background sequence retrieval from NCBI and UniProt, an offline local sequence repository, exact local feature extraction, CDS translation, ORF prediction, Primer3 + In-Silico PCR, scikit-bio phylogenetics, and computational cloning design.

## Download

**[➜ Download the latest release](https://github.com/Tafsirul22/GeneTool-/releases/latest)**

1. On the release page, download `GeneTool-<version>-Windows-x64.zip`.
2. Unzip it and read `README-FIRST.txt`.
3. Run `GeneTool-Setup-<version>.exe`. The installer is not code-signed, so
   Windows SmartScreen will warn — the release page lists the installer's
   SHA-256 so you can verify the download first.

Worked examples for every tool are downloaded from this repository the first
time you open **Learn by Example** (one-time internet connection).

## Screenshots

| Home — one query box for the whole workstation | Cloning Designer — guided, with "what you'll need" |
| --- | --- |
| ![Home screen](docs/screenshots/home.png) | ![Cloning Designer](docs/screenshots/cloning_wizard.png) |

| Phylogenetics & alignment | Primer design & in-silico PCR |
| --- | --- |
| ![Phylogenetics](docs/screenshots/phylogenetics.png) | ![Primer design](docs/screenshots/primer_design.png) |

---

## Key Highlights

- **Resilient Sequence Retrieval:**
  - Batch downloads from NCBI Entrez E-utilities (`esearch`, `esummary`, `efetch`, `elink`) and UniProt REST behind a unified interface.
  - Zero silent substitutions: strictly differentiates genomic DNA, mRNA/transcript, and protein sequences.
  - Rate limiting (3 req/s without key, 10 req/s with key) with exponential backoff and `Retry-After` handling.
  - Secure credential storage: NCBI API keys stored exclusively in **Windows Credential Manager** via `keyring`.
  - Large-record guard: Prevents out-of-memory crashes on 8 GB RAM machines for records >50 Mb.
- **Local Feature Extraction & Splicing:**
  - Splicing of multi-exon features (`join`), minus-strand transcription ordering, `order`, and circular origin spanning.
  - User-supplied GFF3/GTF parsing with coordinate boundary and sequence ID validation.
- **Primer Design, In-Silico PCR & Genome-Wide Specificity:**
  - Primer3 thermodynamic design & evaluation (`primer3-py`).
  - Pigeonhole block-seed In-Silico PCR with full IUPAC degenerate primer support, genomic `N` exclusion, and bounded product/binding-site caps with explicit warnings.
  - Genome-wide primer specificity screening via NCBI BLAST+ (default for large genomes) and non-executable NumPy `.npy` K-mer indexing (for references <= 50 Mb) with SHA-256 verification.
- **Phylogenetic Analysis & Alignment (`scikit-bio` Adapter):**
  - High-speed multiple sequence alignment via `scikit-bio` (`multi_align_prot`, `multi_align_nucl`) behind a reversible engine adapter.
  - Neighbor-Joining (NJ), UPGMA, and Balanced Minimum Evolution (BME) tree reconstruction with bootstrap resampling and Felsenstein ML evaluation.
  - **Species + Gene Mode** resolving RefSeq accessions across species lists via `NCBIProvider`.
  - Explicit visible warnings on distance metric fallback (`jc69` -> `pdist` -> `k-mer`).
  - Interactive 2D tree viewer plus 300 DPI single-tree JPG and combined 3-panel (UPGMA/NJ/BME) JPG export.
- **Computational Cloning Designer (CCD):**
  - Integrated 4-step PySide6 wizard over `CloningRequest`: gene/insert -> vector & hosts -> cloning intent -> results browser.
  - Hard-filtered restriction enzyme selection, overlap/Gibson primer design, in-silico construct assembly, 300 DPI figures, CSV tables, and DOCX reports.
  - Explicit UI surfacing of `BLOCK` (missing required input), `FLAG`, and Gap `G-07` states.
- **Offline Storage, Settings & Logging:**
  - SQLite database in WAL mode, immutable raw store with SHA-256 verification, and `.gtproj` bundles.
  - `QSettings` persistence for theme, window geometry, directories, and custom engine paths.
  - Rotating file logging (`%APPDATA%/GeneTool/logs/genetool.log`) with in-app **Show log** viewer.

---

## Installation & Running

```cmd
pip install -r requirements.txt
python -m genetool.gui.app
```

Headless CLI and built-in self-tests:
```cmd
python -m genetool.cli.main --selftest
```

---

## Test Verification Summary

- **Combined Pytest Suite:** `pytest tests -q` (131 GeneTool + Stage A tests + 204 CCD tests + 6 PhyloTree adapter tests + 3 Cloning Wizard tests = **344 tests**).
- **CLI Selftests:** 11 passed (`python -m genetool.cli.main --selftest`).
- **BTE401 Marker Harness:** `python tests/ccd/marker/check_bte401_marker.py --mrna tests/ccd/marker/fixtures/NM_024334.gb --vector tests/ccd/marker/fixtures/OL989372_pET28a_derivative.gb` (expected dual-fixture outcome: **20 PASS / 1 FAIL / 2 FLAG**).

---

## License & Documentation

- GeneTool's own source is licensed under the **Apache License 2.0** — see
  [LICENSE](LICENSE) and [NOTICE](NOTICE).
- The **distributed Windows build** bundles Primer3 (`primer3-py`), which is
  GPL-2.0-or-later. A build that includes it is a combined work and is offered
  under **GPL-3.0**, taken under the "or later" option so that it is compatible
  with the Apache-2.0 terms on GeneTool's own code. Whoever receives that build
  is entitled to the corresponding source, which is this repository.
- The licence covers the code. It grants **no rights in the name "GeneTool"**
  or in the GeneTool mark and wordmark. A modified or redistributed copy must
  not present itself as GeneTool.
- Every library and data source GeneTool uses is credited in
  [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), which is generated from
  `genetool/credits.py` and also drives the credit shown in the application's
  own interface.
- [User Manual](docs/USER_MANUAL.md)
- [Developer & Architecture Guide](docs/DEVELOPER_GUIDE.md)
- [Test Report](docs/TEST_REPORT.md)
- [Architecture & Implementation Decisions](DECISIONS.md)
- [Feature Implementation Status](STATUS.md)
- [Dependency License Audit](DEPENDENCIES.md)
- [Third-Party Notices](THIRD_PARTY_NOTICES.md)
- [Changelog](CHANGELOG.md)
