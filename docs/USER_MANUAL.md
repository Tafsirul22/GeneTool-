# GeneTool Workstation v1.0 — User Manual
**Sequence Fetcher + Local Derivation Workstation (Windows 11)**

---

## 1. Quick Start

### 1.1 Automatic Setup in Terminal
To install all required libraries and dependencies automatically:
1. Double-click `install.bat` (or execute `.\install.bat` in Windows Terminal / PowerShell).
2. The installer will upgrade pip, install all dependencies (`Biopython`, `PySide6`, `HTTPX`, `DefusedXML`, `Keyring`, `Pydantic`), and run the automated self-test suite.
3. Once completed, launch the graphical application with:
   ```cmd
   run.bat
   ```
   Or launch directly via Python:
   ```cmd
   python -m genetool.gui.app
   ```

### 1.2 Running Headless (CLI)
You can execute all v1 operations headless through the command line:
```cmd
python -m genetool.cli.main --help
```

---

## 2. Sequence Fetcher

### 2.1 Loading Accessions
- **Paste:** Type or paste accession numbers directly into the text area. Tokens can be separated by newlines, commas, semicolons, or tabs.
- **File Input:** Click **Load File** to import a `.txt` or `.csv` file. Delimiters (`,`, `;`, `\t`, `|`) and UTF-8 BOM headers are detected automatically.
- **Drag & Drop:** Drag any `.txt` or `.csv` file directly onto the Sequence Fetcher window.
- **Comments & Blanks:** Blank lines and `#` comment lines are automatically ignored.
- **Duplicates:** Check **Remove Duplicates** to filter duplicates or uncheck to preserve all entries.

### 2.2 Target Molecule Selection
Select your desired molecule type from the dropdown:
- **Automatic Resolution (Auto):** Determines the natural biological record from the accession (e.g. `NM_` -> mRNA, `NC_` -> Genomic, `P01308` -> Protein).
- **Genomic DNA:** Forces resolution to genomic DNA.
- **mRNA / Transcript:** Resolves to mature mRNA.
- **Protein:** Resolves to protein sequence.

> [!IMPORTANT]
> **Strict Resolution Policy:** GeneTool strictly avoids silent substitutions. Genomic DNA is never silently substituted for an mRNA or protein. If an accession is ambiguous (e.g., a viral genome with dozens of CDS proteins), GeneTool presents a Candidate Selection dialog so you can choose the exact record.

### 2.3 Download Controls
- **Start Download:** Initiates batch retrieval in the background.
- **Pause / Resume:** Temporarily halts processing between batches.
- **Cancel:** Aborts remaining pending downloads.
- **Retry Failed:** Re-queues failed items (network drops, rate limits).
- **Offline Switch:** In **Settings**, toggling **Strict Offline Mode** disables all remote calls. Cached items will still load, while non-cached items will be clearly marked as failed due to offline mode.

### 2.4 Large Record Guard
If an accession length exceeds the configured threshold (default **50 MB**, e.g., human chromosomes):
- GeneTool pauses and presents the **Large Record Guard Dialog**.
- You can choose to download a specific **Sub-region** (specifying 1-based start and stop coordinates and strand), extract an annotated gene, or confirm downloading the full chromosome (streamed directly to disk).

---

## 3. Local Library (Offline Repository)

- **Search & Filter:** Search stored records by accession, organism name, molecule type, or description.
- **Offline Reliability:** All records in your library are saved with immutable raw files and SHA-256 checksums, enabling 100% offline access.
- **Refresh Checks:** Click **Check for Updates (Refresh)** to check NCBI for newer versions. If a newer version exists (e.g. `.7` vs `.6`), GeneTool creates a **new distinct record** without overwriting your existing data.
- **Safe Deletion:** Click **Safe Delete** to preview how many features and derivations are linked to a record before deleting it.
- **Integrity Audit:** Click **Integrity Audit** to verify that all stored records match their original SHA-256 disk checksums.

---

## 4. Sequence Workspace

- **Record Inspection:** View sequence length, organism, taxon ID, GC%, and IUPAC validation status.
- **Display Toggles:**
  - **Show as RNA (U) / DNA (T):** Switch between Uracil and Thymine representations.
  - **Reverse Complement:** Toggle display of the reverse complement strand.
- **Annotated Features Table:** View all annotated features (`CDS`, `gene`, `mRNA`, etc.) with their locations, codon start offsets, and products.
- **One-Click Derivations:**
  - **Extract Selected CDS:** Extracts the spliced nucleotide sequence.
  - **Translate Selected CDS:** Translates the CDS into protein and validates it against the annotated reference translation.
  - **Predict ORFs:** Predicts open reading frames across 6 frames.

---

## 5. Transcript & Protein Tools

### 5.1 Translation Workstation
- **Frame Selection:** Choose reading frames `+1`, `+2`, `+3`, `-1`, `-2`, `-3`.
- **Codon Start:** Set `codon_start` (1, 2, or 3) to adjust reading frame offsets.
- **Genetic Code Tables:** Select from all NCBI genetic codes (Table 1: Standard, Table 2: Vertebrate Mitochondrial, Table 11: Bacterial/Plastid, etc.).
- **Reference Protein Comparison:** When translating an annotated record, GeneTool computes the percentage identity against the reference `/translation` sequence and highlights any mismatch residue positions.

> [!NOTE]
> **Scientific Guard:** GeneTool strictly enforces that a whole mature mRNA is never translated from position 1 unless Frame `+1` is explicitly selected.

### 5.2 ORF Prediction Engine (PREDICTED)
- Predicts open reading frames across all six frames.
- Configure minimum nucleotide length (default 75 nt = 25 aa), start codons (ATG only or alternative starts), and nested ORF handling.
- **Circular Genome Support:** Detects and extracts ORFs that wrap around the origin of circular sequences.
- **Strict Separation:** All predicted ORFs are prominently tagged **`[PREDICTED]`** and stored separately from experimentally annotated CDS records.

### 5.3 GFF3 / GTF Mode
- Load a user-supplied GFF3 or GTF file alongside a genome sequence.
- GeneTool converts 1-based GFF coordinates into internal 0-based half-open coordinates, validates sequence IDs, strand, and phase, and reports any feature that exceeds the chromosome boundary.

---

## 6. Settings & Security

- **NCBI API Key:** Stored securely in **Windows Credential Manager** via `keyring`. Never saved in plaintext files, logs, or exports.
- **Rate Limits:** Automatically increases from 3 requests/second to 10 requests/second when an API key is stored.
- **Strict Offline Mode:** Disables all network communication for sensitive or offline workstations.
- **Themes:** Supports Windows Light and Dark themes.

---

## 7. Command Line Reference (`genetool-cli`)

```cmd
# Run built-in self-diagnostic tests
python -m genetool.cli.main --selftest

# Batch fetch from text or CSV file
python -m genetool.cli.main fetch accessions.txt --target auto

# Extract CDS from record and translate
python -m genetool.cli.main derive extract-cds NM_000546.6 CDS_0 --translate

# Predict ORFs with minimum length 150 nt
python -m genetool.cli.main derive orf NC_045512.2 --min-len 150

# Export records to multi-FASTA
python -m genetool.cli.main export fasta all_records.fasta

# Check library integrity
python -m genetool.cli.main library integrity

# Multiple sequence alignment (progressive or codon-aware)
python -m genetool.cli.main align sequences.fasta --out aligned.fasta --codon

# Phylogenetic tree reconstruction (NJ or UPGMA) with bootstrap
python -m genetool.cli.main tree aligned.fasta --method nj --model jc69 --bootstrap 100 --out-newick tree.nwk

# Maximum Likelihood tree evaluation (Felsenstein's pruning)
python -m genetool.cli.main ml aligned.fasta tree.nwk --model jc69
```

---

## 8. Alignment, Phylogenetics & Tree Viewers

### 8.1 Multiple Sequence Alignment (MSA)
- **Pairwise Needleman-Wunsch:** Global dynamic programming algorithm with configurable match, mismatch, and linear gap penalties.
- **Progressive Multiple Sequence Alignment:** Constructs a guide tree from pairwise distances and progressively aligns sequences and profile consensus sequences.
- **Codon-Aware CDS Alignment:**
  - Automatically translates nucleotide coding sequences to amino acids.
  - Aligns the protein sequences globally.
  - Projects nucleotide codons onto the protein alignment using triplet gaps (`---`).
  - **Preserves reading frames** and guarantees zero frameshift-inducing gap placements in CDS regions.
- **Export:** Export aligned sequences directly to FASTA or Clustal W (1.81) format.

### 8.2 Genetic Distance Models
GeneTool supports four biologically validated substitution models:
1. **p-distance:** Uncorrected proportion of mismatched sites \(p = d / n\).
2. **Jukes-Cantor 1969 (JC69):** Corrects for multiple hits in nucleotide sequences:
   \[
   d = -\frac{3}{4} \ln\left(1 - \frac{4}{3} p\right)
   \]
3. **Kimura 2-Parameter (K2P):** Distinguishes transition rates (\(P\)) and transversion rates (\(Q\)):
   \[
   d = -\frac{1}{2} \ln(1 - 2P - Q) - \frac{1}{4} \ln(1 - 2Q)
   \]
4. **Poisson Distance:** Protein substitution model correcting for multiple amino acid replacements:
   \[
   d = -\ln(1 - p)
   \]

### 8.3 Tree Reconstruction & Bootstrap Support
- **Neighbor-Joining (NJ):** Saitou & Nei (1987) minimum-evolution clustering with branch lengths calculated from net divergence \(r_i\).
- **UPGMA:** Sneath & Sokal (1973) ultrametric clustering assuming a constant molecular clock.
- **Non-Parametric Bootstrap Resampling:** Resamples alignment columns with replacement (10 to 1,000 replicates) to evaluate branch confidence percentages (0% to 100%).
- **Newick Import & Export:** Fully compliant Newick string parser and serializer with branch lengths and bootstrap values.

### 8.4 Maximum Likelihood Evaluation (Felsenstein's Pruning)
- Evaluates tree log-likelihood \(\ln L\) using Felsenstein’s (1981) post-order tree traversal dynamic programming algorithm.
- Computes site conditional likelihood vectors across internal nodes under the JC69 Markov substitution model with transition probabilities:
  \[
  P_{ii}(t) = \frac{1}{4} + \frac{3}{4} e^{-4\mu t / 3}, \quad P_{ij}(t) = \frac{1}{4} - \frac{1}{4} e^{-4\mu t / 3}
  \]
- Reports **Log-Likelihood**, **AIC** (Akaike Information Criterion \(2k - 2\ln L\)), and **BIC** (Bayesian Information Criterion \(k \ln n - 2\ln L\)).

### 8.5 Interactive 2D Tree Viewer
- **Graphical Canvas:** PySide6 `QGraphicsView` 2D canvas with pan, zoom, and fit-to-view controls.
- **Display Modes:**
  - **Phylogram:** Horizontal branch lengths are proportional to genetic evolutionary distance.
  - **Cladogram:** Uniform branch lengths highlighting topological branching order.
- **Visual Annotations:**
  - Toggle display of branch length values.
  - Display bootstrap support percentages at internal nodes.
  - Distinct colored taxon nodes with leaf label typography.
- **Export Options:** Save the tree visualization as high-resolution PNG image or export the Newick tree string.

---

## 9. Installation Packages & Setup

GeneTool provides three flexible distribution formats for Windows 11:

1. **Single-File Setup Installer Wizard:**
   - File: `dist/GeneTool-Setup-1.0.0.exe`
   - Double-click to launch the graphical setup wizard. Installs into `%LOCALAPPDATA%\Programs\GeneTool` (no admin rights needed), creates Desktop and Start Menu shortcuts, registers the `.gtproj` file association, and includes an uninstaller.
   - Supports silent installation: `GeneTool-Setup-1.0.0.exe /S`.

2. **Standalone Portable Zip:**
   - File: `dist/GeneTool-v1.0.0-Windows-x64-Portable.zip`
   - Extract anywhere (e.g. USB drive or `Documents\GeneTool`) and run `GeneTool.exe`. Contains all dependencies and Qt libraries without requiring Python on the target machine.

3. **Terminal Auto-Installer (Development / Source):**
   - Run `install.bat` from the source repository to install Python packages and run the self-test suite.
   - Run `run.bat` to launch the GUI or `run_cli.bat` for command-line tasks.

