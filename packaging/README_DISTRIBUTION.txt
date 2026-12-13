================================================================================
GeneTool Workstation v1.2 — Windows 11 64-bit Distribution
Developer: Tafsirul Sharif Shuvo (BRAC University)
================================================================================

GeneTool is an offline-first bioinformatics workstation featuring:
- Batch Sequence Retrieval from NCBI Entrez and UniProt REST
- Centralized Local Library accessible from every analysis module
- Separate Mature mRNA and CDS Splicing with multi-isoform support
- Splice-Boundary Validation (canonical GT-AG and non-canonical reporting)
- Automatic CDS Translation & Custom Genetic Tables (1 to 25)
- 6-Frame ORF Prediction (PREDICTED) with protein visualization
- GFF3 / GTF Hierarchical Annotation Parsing and Sequence Association
- Progressive & Codon-Aware Multiple Sequence Alignment (MSA)
- Genetic Distance Matrices (p-distance, Jukes-Cantor JC69, Kimura 2P, Poisson)
- Neighbor-Joining (NJ) and UPGMA Phylogenetic Tree Reconstruction
- Non-parametric Bootstrap Resampling & Felsenstein (1981) Maximum Likelihood
- Publication-Grade 2D Interactive Tree Viewer with PNG/Newick Export
- Botanical Scientific Design System (Forest Green, Deep Teal, Emerald, Mint)
- Dedicated About & Developer Profile Window (Tafsirul Sharif Shuvo)

================================================================================
DISTRIBUTION CONTENTS
================================================================================

1. GeneTool-Setup-1.0.0.exe
   - Single-file native Windows 11 installer wizard.
   - Installs to %LOCALAPPDATA%\Programs\GeneTool (requires NO administrative privileges).
   - Generates Start Menu & Desktop shortcuts.
   - Registers .gtproj project bundle file association in Windows.
   - Supports silent deployment via command line:
     GeneTool-Setup-1.0.0.exe /S /DIR="C:\Tools\GeneTool"

2. GeneTool-v1.0.0-Windows-x64-Portable.zip
   - Zero-installation standalone archive for air-gapped workstations or USB flash drives.
   - Extract anywhere and double-click "GeneTool.exe" to run immediately.

3. run.bat & install.bat
   - Source execution launchers for developer environments.

================================================================================
MINIMUM SYSTEM REQUIREMENTS
================================================================================
- OS: Windows 11 (or Windows 10 64-bit version 2004+)
- Architecture: x86_64 (64-bit)
- RAM: 8 GB recommended (minimum 4 GB)
- Storage: 300 MB free space
- Screen Resolution: 1366 x 768 or higher

================================================================================
OFFLINE USAGE
================================================================================
All local derivations, feature splicing, alignments, distance matrices,
tree reconstruction, ML evaluations, and project saving run 100% locally
and offline. When working in restricted or air-gapped environments, toggle
"Enable Strict Offline Mode" in Settings to enforce zero outbound network traffic.
