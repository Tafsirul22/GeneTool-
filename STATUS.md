# GeneTool v1 Implementation Status

| Feature ID | Feature Description | Scope | Status | Notes |
|---|---|---|---|---|
| **ENV-01** | Windows 11 Environment Check & Diagnostics | v1 Foundation | DONE-TESTED | Python 3.13.14 64-bit on Windows 11 NT 10.0.26300, network verified |
| **INP-01** | Accession List Importer (Paste, .txt, .csv, drag-and-drop, BOM, comments, deduplication) | v1 Core | DONE-TESTED | Preserves order, auto-sniffs delimiter, flags malformed tokens without aborting |
| **CLS-01** | Table-driven Accession Classifier (RefSeq, GenBank/ENA/DDBJ, UniProt, GI rejection) | v1 Core | DONE-TESTED | Property tested with Hypothesis; rejects numeric GIs with explanation |
| **MOD-01** | Core Data Models & 0-based coordinate system | v1 Core | DONE-TESTED | [start, end) 0-based half-open internal coordinates throughout |
| **PAR-01** | Sequence Parsers (FASTA, GenBank, GFF3/GTF with coordinate validation) | v1 Core | DONE-TESTED | Converts GenBank/GFF 1-based coordinates to 0-based; validates boundary bounds |
| **DB-01** | SQLite Storage with WAL mode & Migrations | v1 Storage | DONE-TESTED | PRAGMA journal_mode=WAL; foreign keys; schema migrations |
| **RAW-01** | Byte-for-byte immutable raw store with SHA-256 | v1 Storage | DONE-TESTED | Atomic writes, hash verification |
| **PRJ-01** | Project Bundle (.gtproj & directory format, Zip Slip defense) | v1 Storage | DONE-TESTED | manifest.json version checking, path traversal validation |
| **PROV-01** | NCBI Entrez Provider (esearch, esummary, efetch, elink, rate limits, backoff) | v1 Providers | DONE-TESTED | Rate limiter (3 or 10 req/s), defusedxml, Retry-After, exponential backoff |
| **PROV-02** | UniProt REST Provider (protein entries, xrefs) | v1 Providers | DONE-TESTED | REST retrieval, cross-reference extraction |
| **RES-01** | Deterministic Resolution Policy & Candidate Choice | v1 Providers | DONE-TESTED | Zero silent genomic-for-protein substitution; candidate modal dialogs |
| **GUARD-01**| Large-record Guard (>50 MB check, region download, streaming) | v1 Providers | DONE-TESTED | Pre-checks size; region download with seq_start/seq_stop/strand |
| **PIPE-01** | Fetch Pipeline with Resume, Pause, Cancel, Offline Switch | v1 Services | DONE-TESTED | Per-accession error codes; resume without re-downloading completed items |
| **DER-01** | Feature Extraction (join, complement, order, partial ends, circular origin, slippage, selenocysteine) | v1 Derivation | DONE-TESTED | Multi-exon minus strand transcription order; circular wrap-around |
| **TRN-01** | Translation Pipeline (genetic tables, codon_start, partial CDS, internal stops, reference comparison) | v1 Derivation | DONE-TESTED | Never translates mRNA from pos 1 unless frame 1; identity % and mismatch list |
| **ORF-01** | ORF Finder (6 frames, circular, nested policies, PREDICTED flag) | v1 Derivation | DONE-TESTED | Kept strictly apart from annotated CDS; labelled PREDICTED |
| **TOOL-01** | Basic Sequence Tools (rev-comp, GC%, DNA<->RNA display, codon usage, IUPAC validation) | v1 Derivation | DONE-TESTED | Degenerate IUPAC complementation, codon RSCU, composition |
| **EXP-01** | Exporters (FASTA, GenBank, CSV) | v1 Services | DONE-TESTED | Full metadata and derivation provenance preserved |
| **CLI-01** | Full Headless CLI (`genetool-cli`) | v1 CLI | DONE-TESTED | Runs full v1 workflow and built-in `--selftest` suite |
| **GUI-01** | PySide6 Native Desktop Workstation | v1 GUI | DONE-TESTED | Home, Fetcher, Library, Workspace, Tools, Tasks, Settings, dialogs; smoke test passed |
| **PKG-01** | Standalone Executable & Portable Zip Distribution | v1 Packaging | DONE-TESTED | `GeneTool.exe` and `GeneTool-v1.0.0-Windows-x64-Portable.zip` built |
| **PKG-02** | Automated Terminal Installer (`install.bat`, `run.bat`) | v1 Packaging | DONE-TESTED | Auto-installs dependencies in terminal and prepares workstation |
| **PKG-03** | Inno Setup 6 Installer Compiler Script | v1 Packaging | DONE-UNTESTED | `setup.iss` delivered; Inno Setup compiler (`ISCC.exe`) not installed on host |
| **ALN-01** | Multiple Sequence Alignment (Pairwise Needleman-Wunsch, Progressive MSA, Codon-Aware MSA) | v1.1 Addition | DONE-TESTED | Preserves reading frames with triplet gaps; Clustal & FASTA formats |
| **PHY-01** | Genetic Distance Matrices (p-distance, Jukes-Cantor JC69, Kimura 2P, Poisson) | v1.1 Addition | DONE-TESTED | Transition/transversion separation; protein Poisson correction |
| **PHY-02** | Phylogenetic Tree Reconstruction (Neighbor-Joining, UPGMA) & Newick Engine | v1.1 Addition | DONE-TESTED | Saitou & Nei NJ; Sneath & Sokal UPGMA; bidirectional Newick parser |
| **PHY-03** | Non-parametric Bootstrap Resampling | v1.1 Addition | DONE-TESTED | Column resampling with replacement; branch support percentages |
| **PHY-04** | Maximum Likelihood Tree Evaluation (Felsenstein's Pruning, ln L, AIC, BIC) | v1.1 Addition | DONE-TESTED | Dynamic post-order pruning under JC69; information criteria |
| **GUI-TREE**| Interactive 2D Phylogenetic Tree Viewer (Phylogram, Cladogram, Zoom, Pan, Export) | v1.1 Addition | DONE-TESTED | PySide6 QGraphicsView canvas; branch lengths; bootstrap labels; PNG/Newick export |
| **PKG-SETUP**| Standalone Single-File Windows Setup Installer (`GeneTool-Setup-1.0.0.exe`) | v1.1 Packaging | DONE-TESTED | Self-contained Windows installer wizard; real-time per-file extraction; Start Menu/Desktop shortcuts; .gtproj association |
| **PKG-DIST** | Master Distribution Archive (`GeneTool-v1.1-Windows-x64-Distribution.zip`) | v1.1 Packaging | DONE-TESTED | Single master distribution ZIP bundle containing setup wizard, portable archive, README, and launchers |
| **LIB-CENTRAL** | Centralized LibraryService singleton with change notification | v1.2 | DONE-TESTED | Thread-safe singleton with listener callbacks |
| **LIB-PICKER** | Universal Library Picker Dialog accessible from all modules | v1.2 | DONE-TESTED | Search, preview, and multi-record selection modal |
| **TASK-MGR** | AppTaskManager with QThreadPool, real progress tracking, cancellation | v1.2 | DONE-TESTED | Real background runnable pool with progress signals |
| **UI-LIBBTNS** | "Use Local Library" button on all analysis modules | v1.2 | DONE-TESTED | Added to Fetcher, Workspace, Tools, and Phylo views |
| **AUTO-SAVE** | Auto-save fetched records to Local Library | v1.2 | DONE-TESTED | FetchPipeline auto-commits fetched records to LibraryService |
| **UI-HOME** | Compact Grouped Home Dashboard (Workflow, Analysis, System) | v1.2 | DONE-TESTED | Replaced 8 oversized cards with compact interactive module rows & diagnostics |
| **UI-CLIPPING** | Scoped CSS & Metric Pill Styling in Sequence Workspace | v1.2 | DONE-TESTED | Fixed parent frame border cascading and metric pill vertical text clipping |
| **MSA-ENGINE** | MSA Threaded Execution, Validation & Step-by-Step Progress | v1.2 | DONE-TESTED | Background AlignmentWorker, DP cell limits guard, type homogeneity check, Clustal & consensus |
| **SPLICE-01** | Biological Splicing Engine (Multi-exon, minus-strand 5'->3' order, intron exclusion) | v1.2 | DONE-TESTED | Separate Mature mRNA and CDS extraction, codon_start offset handling, biological coordinates |
| **SPLICE-VAL**| Splice Junction & Boundary Validator (Canonical GT-AG / Non-canonical dinucleotides) | v1.2 | DONE-TESTED | Validates donor/acceptor intron boundaries on forward and reverse strands, phase continuity |
| **GFF3-ISO** | Multi-isoform GFF3/GTF Annotation Parser & Genomic Bridge | v1.2 | DONE-TESTED | 1-based to 0-based conversion, multi-transcript hierarchy, direct load into transcript extractor |
| **AUTO-TRANS**| Automatic CDS Translation & Six-Frame ORF Prediction | v1.2 | DONE-TESTED | NCBI genetic tables 1-25, line-numbered Cascadia Mono sequence view, PREDICTED flag |
| **CREDITS-01**| Scientific About & Developer Credits Window | v1.2 | DONE-TESTED | Profiles developer Tafsirul Sharif Shuvo (BRACU, BCSIR) & verbatim Google Antigravity credits |
| **UI-TASKMGR**| Task Manager Layout & Progress Alignment Repair | v1.2 | DONE-TESTED | Scoped container CSS, non-overlapping cell widgets, 5-state badge pills, clean header alignment |
| **UI-SIDEBAR**| Scroll-protected Navigation Sidebar | v1.2 | DONE-TESTED | QScrollArea wrapper prevents vertical cut-off on small screens and 125%/150% scaling |
| **FET-LIB**    | Sequence Fetcher -> Local Library Integration | v1.2 | DONE-TESTED | Add Selected and Add All Successful actions, duplicate detection, metadata/provenance persistence |
| **FET-EXP**    | Complete Multi-Format Sequence Export Dialog | v1.2 | DONE-TESTED | FASTA, multi-record GenBank, Plain Text, CSV, TSV with mixed nucleotide/protein detection |
| **FET-TABLE**  | Fetcher Table Header & Tooltip Coverage | v1.2 | DONE-TESTED | Optimized column widths, non-clipping headers, multi-row selection, full ToolTipRole text display |
| **PCR-FIX**    | Stage A In-Silico PCR Block-Seed, IUPAC & Product Caps | v1.3 | DONE-TESTED | Pigeonhole block seeding, IUPAC compatibility, genomic N exclusion, 10k cap with visible warning |
| **KMER-SAFE**  | Stage A K-mer NumPy Format & Memory Refusal | v1.3 | DONE-TESTED | Replaced pickle with NumPy .npy + SHA-256 manifest; refuses >50 Mb and routes to BLAST+ |
| **CFG-LOG**    | Stage A QSettings Persistence & Rotating File Logging | v1.3 | DONE-TESTED | Persists theme, geometry, paths, engine paths; rotating log + Show log UI; logged error handlers |
| **PHY-SKBIO**  | Stage B1 PhyloTree Engine Adapter (`scikit-bio`) | v1.3 | DONE-TESTED | Lazy `scikit-bio` MSA/distances/NJ/UPGMA/BME, bootstrap, ML, Species+Gene mode, 300 DPI JPG/3-panel, visible NaN fallback warning |
| **CCD-WIZ**    | Stage B2 Computational Cloning Designer & Wizard | v1.3 | DONE-TESTED | Vendored `ccd/` & `engines/assembly/` (Apache-2.0), 4-step PySide6 wizard, BLOCK/FLAG/G-07 UI surfacing, 204 CCD tests + 20/1/2 marker |
