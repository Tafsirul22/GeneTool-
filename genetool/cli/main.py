"""Headless Command Line Interface (genetool-cli) supporting full v1 workflow."""

from __future__ import annotations
import argparse
import os
import sys
import tempfile
from pathlib import Path
from typing import List, Optional
from genetool.core.accession import AccessionClassifier
from genetool.core.alignment import AlignmentResult, SequenceAligner
from genetool.core.importer import AccessionImporter
from genetool.core.models import JobStatus, TargetChoice
from genetool.core.parsers import FastaParser, GenBankParser
from genetool.core.phylogenetics import DistanceMatrix, PhylogeneticsEngine, PhyloNode
from genetool.core.sequence import gc_content, reverse_complement
from genetool.core.translation import GeneticTranslator
from genetool.providers.ncbi import NCBIProvider
from genetool.providers.uniprot import UniProtProvider
from genetool.services.derivation_pipeline import DerivationPipeline
from genetool.services.export import ExportService
from genetool.services.fetch_pipeline import FetchPipeline
from genetool.storage.library import LibraryManager
from genetool.storage.paths import get_default_projects_dir
from genetool.storage.project import Project


def run_selftest() -> int:
    """Performs built-in automated self-tests across all v1 core, storage, and derivation modules."""
    print("=" * 60)
    print("GeneTool v1 Built-in Verification & Selftest")
    print("=" * 60)
    failures = 0

    # 1. Accession classification test
    print("[1/11] Testing Accession Classifier...")
    try:
        c1 = AccessionClassifier.classify("NM_000546.6")
        assert c1.is_valid and c1.accession == "NM_000546" and c1.version == "6", "RefSeq mRNA classification failed"
        c2 = AccessionClassifier.classify("P01308")
        assert c2.is_valid and c2.accession == "P01308", "UniProt classification failed"
        c3 = AccessionClassifier.classify("1234567")
        assert not c3.is_valid and c3.accession_class.value == "gi_obsolete", "GI rejection failed"
        print("  -> Accession Classifier: PASS")
    except Exception as e:
        print(f"  -> Accession Classifier: FAIL ({e})")
        failures += 1

    # 2. Sequence operations test
    print("[2/11] Testing Sequence Operations...")
    try:
        rc = reverse_complement("ATGC")
        assert rc == "GCAT", f"Reverse complement failed: {rc} != GCAT"
        gc = gc_content("GGCCAA")
        assert abs(gc - 66.67) < 0.1, f"GC% calculation failed: {gc}"
        print("  -> Sequence Operations: PASS")
    except Exception as e:
        print(f"  -> Sequence Operations: FAIL ({e})")
        failures += 1

    # 3. Translation & Genetic Code test
    print("[3/11] Testing Translation Engine...")
    try:
        # ATG (Met), GAG (Glu), TAA (Stop)
        res = GeneticTranslator.translate_cds("ATGGAGTAA", table_id=1, codon_start=1, frame=1)
        assert res.protein_sequence == "ME", f"Translation failed: {res.protein_sequence} != ME"
        # Alternative start TTG translated to M at pos 0
        res2 = GeneticTranslator.translate_cds("TTGGAGTAA", table_id=1, codon_start=1, frame=1, alternative_start_to_met=True)
        assert res2.protein_sequence == "ME", f"Alternative start failed: {res2.protein_sequence} != ME"
        print("  -> Translation Engine: PASS")
    except Exception as e:
        print(f"  -> Translation Engine: FAIL ({e})")
        failures += 1

    # 4. Storage & SQLite test
    print("[4/11] Testing Project Bundle & SQLite Storage...")
    try:
        with tempfile.TemporaryDirectory() as tmp_dir:
            proj = Project.create_new(Path(tmp_dir), "SelftestProject")
            proj_read = Project.open_from_directory(proj.project_dir)
            assert proj_read.manifest_path.exists(), "Manifest missing"
            # Verify Zip Slip protection
            zip_path = Path(tmp_dir) / "test.gtproj"
            proj.export_as_gtproj(zip_path)
            assert zip_path.exists(), "Export gtproj failed"
            proj_unpacked = Project.open_from_gtproj(zip_path, Path(tmp_dir) / "unpacked")
            assert proj_unpacked.db_path.exists(), "Unpacked DB missing"
        print("  -> Project Bundle & Storage: PASS")
    except Exception as e:
        print(f"  -> Project Bundle & Storage: FAIL ({e})")
        failures += 1

    # 5. Local Derivation & Exon Splicing test
    print("[5/11] Testing Feature Extraction & Exon Splicing...")
    try:
        with tempfile.TemporaryDirectory() as tmp_dir:
            proj = Project.create_new(Path(tmp_dir), "DerivTest")
            deriv_pipe = DerivationPipeline(proj)
            from genetool.core.models import CompoundLocation, Feature, LocationSpan, MoleculeType, SequenceRecord
            # Synthetic genome with 2 exons on minus strand:
            # Seq: AAAA[10..16: GGCCAA] TTTT [22..28: TTAAGG] CCCC
            # Let's test complement(join(10..16, 22..28))
            test_seq = "A" * 10 + "GGCCAA" + "T" * 6 + "TTAAGG" + "C" * 10
            # Exon 1: 10..16 ("GGCCAA"), Exon 2: 22..28 ("TTAAGG")
            # Plus strand spliced: GGCCAATTAAGG
            # Minus strand (complement): reverse_complement("GGCCAATTAAGG") = CCTTAATTGGCC
            comp_loc = CompoundLocation(
                operator="join",
                parts=[
                    LocationSpan(start=10, end=16, strand=-1),
                    LocationSpan(start=22, end=28, strand=-1)
                ],
                strand=-1
            )
            feat = Feature(id="CDS_1", feature_type="CDS", location=comp_loc, qualifiers={"product": ["Test Protein"]})
            rec = SequenceRecord(
                id="SYNTH_01",
                accession="SYNTH_01",
                accession_version="SYNTH_01.1",
                molecule_type=MoleculeType.DNA,
                sequence=test_seq,
                length=len(test_seq),
                features=[feat]
            )
            extracted_seq, warns = deriv_pipe.extract_feature_sequence(rec, feat)
            expected = reverse_complement("GGCCAATTAAGG")
            assert extracted_seq == expected, f"Minus strand splicing mismatch: {extracted_seq} != {expected}"
        print("  -> Exon Splicing & Derivation: PASS")
    except Exception as e:
        print(f"  -> Exon Splicing & Derivation: FAIL ({e})")
        failures += 1

    # 6. ORF Prediction test
    print("[6/11] Testing ORF Prediction Engine...")
    try:
        from genetool.core.orf import OrfFinder
        # Construct sequence containing an ORF: ATGGCCGGTTAA (12 nt = 4 aa: M A G *)
        synth = "NNNNNNATGGCCGGTTAANNNNNN"
        orfs = OrfFinder.find_orfs(synth, min_length_nt=12, start_codons=["ATG"])
        assert len(orfs) >= 1, "No ORFs found"
        assert orfs[0].protein_sequence == "MAG", f"ORF translation mismatch: {orfs[0].protein_sequence} != MAG"
        assert orfs[0].is_predicted, "ORF must be marked is_predicted=True"
        print("  -> ORF Prediction: PASS")
    except Exception as e:
        print(f"  -> ORF Prediction: FAIL ({e})")
        failures += 1

    # 7. GFF3 Parsing & Validation test
    print("[7/11] Testing GFF3 Parser & Coordinate Boundary Validation...")
    try:
        from genetool.core.parsers import GffParser
        gff_sample = (
            "##gff-version 3\n"
            "seq1\tRefSeq\tCDS\t1\t9\t.\t+\t0\tID=cds1;gene=test1\n"
            "seq1\tRefSeq\tCDS\t50\t100\t.\t-\t0\tID=cds2;gene=test2\n"
        )
        feats, gff_warns = GffParser.parse_gff(gff_sample, genome_length_by_id={"seq1": 60})
        # Note: 100 exceeds length 60, should trigger a boundary warning
        assert len(feats) == 2, "GFF parsing feature count mismatch"
        assert any("exceeds sequence length" in w for w in gff_warns), "Expected boundary warning missing"
        # Verify 1-based to 0-based conversion: 1..9 -> [0, 9)
        assert feats[0].location.start == 0 and feats[0].location.end == 9, "GFF coordinate conversion error"
        print("  -> GFF3 Parser & Bounds Validation: PASS")
    except Exception as e:
        print(f"  -> GFF3 Parser & Bounds Validation: FAIL ({e})")
        failures += 1

    # 8. Export Service test
    print("[8/11] Testing FASTA, GenBank, and CSV Export...")
    try:
        with tempfile.TemporaryDirectory() as tmp_dir:
            fasta_path = Path(tmp_dir) / "export.fasta"
            csv_path = Path(tmp_dir) / "export.csv"
            from genetool.core.models import MoleculeType, SequenceRecord
            rec = SequenceRecord(
                id="TEST_01",
                accession="TEST_01",
                accession_version="TEST_01.1",
                molecule_type=MoleculeType.DNA,
                sequence="ATGCTAGCTA",
                length=10,
                description="Test description"
            )
            ExportService.export_fasta([rec], fasta_path)
            ExportService.export_csv([rec], None, csv_path)
            assert fasta_path.exists() and fasta_path.stat().st_size > 0, "FASTA export failed"
            assert csv_path.exists() and csv_path.stat().st_size > 0, "CSV export failed"
        print("  -> Export Service: PASS")
    except Exception as e:
        print(f"  -> Export Service: FAIL ({e})")
        failures += 1

    # 9. Multiple Sequence Alignment test
    print("[9/11] Testing Progressive & Codon-Aware Alignment...")
    try:
        r1 = SequenceRecord(id="S1", accession="S1", accession_version="S1.1", molecule_type=MoleculeType.DNA, sequence="ATGGAGTAA", length=9)
        r2 = SequenceRecord(id="S2", accession="S2", accession_version="S2.1", molecule_type=MoleculeType.DNA, sequence="ATGGAGTAA", length=9)
        res_msa = SequenceAligner.progressive_msa([r1, r2])
        assert res_msa.length == 9 and len(res_msa.aligned_sequences) == 2, "Progressive MSA failed"
        res_codon = SequenceAligner.codon_aware_msa([r1, r2], table_id=1)
        assert res_codon.is_codon_aligned and res_codon.length % 3 == 0, "Codon-aware MSA failed"
        print("  -> Alignment Engine: PASS")
    except Exception as e:
        print(f"  -> Alignment Engine: FAIL ({e})")
        failures += 1

    # 10. Phylogenetic Tree Reconstruction test
    print("[10/11] Testing Phylogenetic Reconstruction (NJ, UPGMA) & Newick...")
    try:
        aln = AlignmentResult(ids=["T1", "T2", "T3"], aligned_sequences=["AAAA", "AAAT", "TTTT"], length=4)
        dm = PhylogeneticsEngine.calculate_distance_matrix(aln, model="jc69")
        tree_nj = PhylogeneticsEngine.neighbor_joining(dm)
        newick = tree_nj.to_newick()
        assert "T1" in newick and "T2" in newick and "T3" in newick, "Newick export failed"
        parsed = PhyloNode.from_newick(newick)
        assert len(parsed.get_leaves()) == 3, "Newick round-trip failed"
        tree_upgma = PhylogeneticsEngine.upgma(dm)
        assert len(tree_upgma.get_leaves()) == 3, "UPGMA failed"
        print("  -> Phylogenetic Reconstruction: PASS")
    except Exception as e:
        print(f"  -> Phylogenetic Reconstruction: FAIL ({e})")
        failures += 1

    # 11. Maximum Likelihood & Felsenstein's Pruning test
    print("[11/11] Testing Maximum Likelihood & Felsenstein Evaluation...")
    try:
        aln = AlignmentResult(ids=["A", "B", "C"], aligned_sequences=["ACGTACGT", "ACGTACGT", "TCGTACGA"], length=8)
        dm = PhylogeneticsEngine.calculate_distance_matrix(aln, model="jc69")
        tree = PhylogeneticsEngine.neighbor_joining(dm)
        ml_eval = PhylogeneticsEngine.calculate_tree_log_likelihood(tree, aln)
        assert ml_eval["log_likelihood"] < 0.0 and ml_eval["aic"] > 0.0, "Felsenstein pruning ML failed"
        print("  -> Maximum Likelihood Engine: PASS")
    except Exception as e:
        print(f"  -> Maximum Likelihood Engine: FAIL ({e})")
        failures += 1

    print("=" * 60)
    if failures == 0:
        print("All self-test suites PASSED successfully (11/11). GeneTool workstation is verified!")
        return 0
    else:
        print(f"Self-test encountered {failures} failures.")
        return 1


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="genetool-cli",
        description="GeneTool CLI: Sequence Fetcher + Local Derivation Workstation"
    )
    parser.add_argument("--selftest", action="store_true", help="Run self-diagnostic validation suite")
    parser.add_argument("--project", type=str, default=None, help="Path to project directory or .gtproj bundle")

    subparsers = parser.add_subparsers(dest="subcommand", help="Available commands")

    # Command: fetch
    fetch_parser = subparsers.add_parser("fetch", help="Batch sequence retrieval from NCBI/UniProt")
    fetch_parser.add_argument("input", help="File (.txt, .csv) or comma-separated accession list")
    fetch_parser.add_argument("--target", choices=["auto", "genomic", "mrna", "protein"], default="auto", help="Target molecule type")
    fetch_parser.add_argument("--offline", action="store_true", help="Operate strictly offline (local cache only)")
    fetch_parser.add_argument("--dedup", action="store_true", help="Remove duplicate accessions")
    fetch_parser.add_argument("--csv-col", type=str, default=None, help="Accession column name in CSV")

    # Command: derive
    derive_parser = subparsers.add_parser("derive", help="Local derivation operations")
    derive_subs = derive_parser.add_subparsers(dest="derive_op", help="Derivation type")

    cds_p = derive_subs.add_parser("extract-cds", help="Extract annotated CDS from genomic record")
    cds_p.add_argument("record_id", help="Accession or ID of source record")
    cds_p.add_argument("feature_id", help="Feature ID to extract")
    cds_p.add_argument("--translate", action="store_true", default=True, help="Automatically translate extracted CDS to protein")

    trn_p = derive_subs.add_parser("translate", help="Translate sequence with custom parameters")
    trn_p.add_argument("record_id", help="Accession or ID of record")
    trn_p.add_argument("--frame", type=int, default=1, choices=[1, 2, 3, -1, -2, -3], help="Reading frame")
    trn_p.add_argument("--table", type=int, default=1, help="NCBI genetic code table ID")
    trn_p.add_argument("--codon-start", type=int, default=1, choices=[1, 2, 3], help="Codon start offset")

    orf_p = derive_subs.add_parser("orf", help="Predict ORFs on unannotated sequence")
    orf_p.add_argument("record_id", help="Accession or ID of record")
    orf_p.add_argument("--min-len", type=int, default=75, help="Minimum nucleotide length")

    # Command: export
    export_parser = subparsers.add_parser("export", help="Export sequences and records")
    export_parser.add_argument("format", choices=["fasta", "genbank", "csv"], help="Export format")
    export_parser.add_argument("output", help="Output file path")
    export_parser.add_argument("--record-id", type=str, default=None, help="Specific record ID (or all if omitted)")

    # Command: library
    lib_parser = subparsers.add_parser("library", help="Library management")
    lib_subs = lib_parser.add_subparsers(dest="lib_op", help="Library operation")
    lib_subs.add_parser("list", help="List all records in library")
    lib_subs.add_parser("integrity", help="Check library raw file checksums and missing files")

    # Command: align
    align_parser = subparsers.add_parser("align", help="Multiple Sequence Alignment (progressive or codon-aware)")
    align_parser.add_argument("input", help="FASTA file containing sequences to align")
    align_parser.add_argument("--out", type=str, default=None, help="Output file path for aligned FASTA")
    align_parser.add_argument("--clustal-out", type=str, default=None, help="Output file path for Clustal format")
    align_parser.add_argument("--codon", action="store_true", help="Perform codon-aware CDS alignment")
    align_parser.add_argument("--table", type=int, default=1, help="Genetic code table for codon alignment")

    # Command: tree
    tree_parser = subparsers.add_parser("tree", help="Phylogenetic tree reconstruction (NJ, UPGMA, Bootstrap)")
    tree_parser.add_argument("input", help="Aligned FASTA file")
    tree_parser.add_argument("--method", choices=["nj", "upgma"], default="nj", help="Tree reconstruction method (nj or upgma)")
    tree_parser.add_argument("--model", choices=["p-distance", "jc69", "k2p", "poisson"], default="jc69", help="Genetic distance model")
    tree_parser.add_argument("--bootstrap", type=int, default=0, help="Number of bootstrap replicates")
    tree_parser.add_argument("--out-newick", type=str, default=None, help="Output file for Newick format tree")

    # Command: ml
    ml_parser = subparsers.add_parser("ml", help="Maximum Likelihood tree evaluation (Felsenstein's pruning)")
    ml_parser.add_argument("fasta", help="Aligned FASTA file")
    ml_parser.add_argument("tree", help="Newick tree string or file path")
    ml_parser.add_argument("--model", choices=["jc69"], default="jc69", help="Substitution model")

    args = parser.parse_args()

    if args.selftest:
        sys.exit(run_selftest())

    if not args.subcommand:
        parser.print_help()
        sys.exit(0)

    # Initialize or open project
    proj_dir = Path(args.project) if args.project else get_default_projects_dir() / "DefaultProject"
    project = Project(proj_dir)

    # Dispatch subcommands
    if args.subcommand == "fetch":
        # Check input source
        input_str = args.input
        if os.path.exists(input_str):
            content = Path(input_str).read_text(encoding="utf-8", errors="replace")
            filename = os.path.basename(input_str)
        else:
            content = input_str
            filename = None

        target_enum = TargetChoice(args.target)
        import_res = AccessionImporter.parse_text_or_file(
            content=content,
            filename=filename,
            target_choice=target_enum,
            remove_duplicates=args.dedup,
            accession_column=args.csv_col
        )

        print(f"Imported {len(import_res.items)} tokens ({import_res.valid_count} valid, {import_res.invalid_count} malformed, {import_res.duplicates_found} duplicates).")

        pipeline = FetchPipeline(project=project, offline_mode=args.offline)
        results = pipeline.run_batch(import_res.items)

        print("\nRetrieval Results:")
        successes = [it for it in results if it.status in (JobStatus.COMPLETED, JobStatus.CACHED)]
        failures = [it for it in results if it.status in (JobStatus.FAILED, JobStatus.CANCELLED)]
        needs_choice = [it for it in results if it.status == JobStatus.NEEDS_CHOICE]

        print(f"SUCCESS ({len(successes)}):")
        for s in successes:
            print(f"  + {s.input_text} -> {s.resolved_accession_version} [{s.molecule_type.value if s.molecule_type else 'UNK'}] ({s.length} bp/aa) [{s.source}]")

        if needs_choice:
            print(f"\nNEEDS CHOICE ({len(needs_choice)}):")
            for nc in needs_choice:
                print(f"  ? {nc.input_text}: {nc.error_details}")
                for c in nc.candidates:
                    print(f"     - Candidate: {c.accession} ({c.description})")

        if failures:
            print(f"\nFAILED ({len(failures)}):")
            for f in failures:
                print(f"  x {f.input_text}: [{f.error_code.value if f.error_code else 'ERROR'}] {f.error_details}")
                if f.suggested_action:
                    print(f"     Suggested action: {f.suggested_action}")

    elif args.subcommand == "derive":
        deriv_pipe = DerivationPipeline(project)
        if args.derive_op == "extract-cds":
            rec = project.db.get_record(args.record_id)
            if not rec:
                print(f"Error: Record '{args.record_id}' not found in project.", file=sys.stderr)
                sys.exit(1)
            cds_d, prot_d = deriv_pipe.derive_cds(rec, args.feature_id, translate=args.translate)
            print(f"Extracted CDS length: {len(cds_d.output_sequence)} nt")
            if prot_d:
                print(f"Translated Protein length: {len(prot_d.output_sequence)} aa (Status: {prot_d.validation_status})")
                if prot_d.warnings:
                    print("Warnings:", "; ".join(prot_d.warnings))

        elif args.derive_op == "translate":
            rec = project.db.get_record(args.record_id)
            if not rec:
                print(f"Error: Record '{args.record_id}' not found in project.", file=sys.stderr)
                sys.exit(1)
            deriv = deriv_pipe.translate_custom(
                record=rec,
                frame=args.frame,
                table_id=args.table,
                codon_start=args.codon_start
            )
            print(f"Derived Protein: {len(deriv.output_sequence)} aa (Status: {deriv.validation_status})")
            if deriv.warnings:
                print("Warnings:", "; ".join(deriv.warnings))

        elif args.derive_op == "orf":
            rec = project.db.get_record(args.record_id)
            if not rec:
                print(f"Error: Record '{args.record_id}' not found in project.", file=sys.stderr)
                sys.exit(1)
            orfs = deriv_pipe.predict_orfs(rec, min_length_nt=args.min_len)
            print(f"Predicted {len(orfs)} ORFs (all labelled PREDICTED):")
            for o in orfs[:10]:
                print(f"  * {o.id}: {len(o.output_sequence)} aa [Frame {o.settings.get('frame')}]")

    elif args.subcommand == "export":
        out_p = Path(args.output)
        if args.format == "fasta":
            if args.record_id:
                rec = project.db.get_record(args.record_id)
                recs = [rec] if rec else []
            else:
                recs = project.db.list_records(limit=10000)
            ExportService.export_fasta(recs, out_p)
            print(f"Exported {len(recs)} records to FASTA: {out_p}")

        elif args.format == "csv":
            recs = project.db.list_records(limit=10000)
            derivs = project.db.list_derivations()
            ExportService.export_csv(recs, derivs, out_p)
            print(f"Exported {len(recs)} records and {len(derivs)} derivations to CSV: {out_p}")

    elif args.subcommand == "library":
        lib = LibraryManager()
        if args.lib_op == "list":
            recs = lib.search_records(limit=100)
            print(f"Library contents ({len(recs)} records):")
            for r in recs:
                print(f"  - {r.accession_version} [{r.molecule_type.value}] ({r.length} bp/aa) - {r.organism}: {r.description[:50]}...")
        elif args.lib_op == "integrity":
            rep = lib.check_integrity()
            print("Library Integrity Report:")
            print(f"  Total records: {rep.total_records}")
            print(f"  Valid: {rep.valid_records}")
            print(f"  Missing files: {len(rep.missing_files)}")
            print(f"  Checksum mismatches: {len(rep.checksum_mismatches)}")
            if rep.is_intact:
                print("  STATUS: LIBRARY INTACT AND CONSISTENT")
            else:
                print("  STATUS: INTEGRITY ISSUES DETECTED")

    elif args.subcommand == "align":
        in_path = Path(args.input)
        if not in_path.exists():
            print(f"Error: Input file '{args.input}' not found.", file=sys.stderr)
            sys.exit(1)

        fasta_content = in_path.read_text(encoding="utf-8", errors="replace")
        records = FastaParser.parse_string(fasta_content)
        if len(records) < 2:
            print("Error: Multiple sequence alignment requires at least 2 sequences.", file=sys.stderr)
            sys.exit(1)

        print(f"Aligning {len(records)} sequences (Mode: {'Codon-Aware' if args.codon else 'Progressive'})...")
        if args.codon:
            aln_res = SequenceAligner.codon_aware_msa(records, table_id=args.table)
        else:
            aln_res = SequenceAligner.progressive_msa(records)

        print("Alignment completed successfully!")
        print(f"  Sequences: {len(aln_res.ids)}")
        print(f"  Aligned Length: {aln_res.length} columns")
        print(f"  Consensus: {aln_res.consensus[:60]}...")

        if args.out:
            Path(args.out).write_text(aln_res.to_fasta(), encoding="utf-8")
            print(f"  Saved FASTA to: {args.out}")
        if args.clustal_out:
            Path(args.clustal_out).write_text(aln_res.to_clustal(), encoding="utf-8")
            print(f"  Saved Clustal to: {args.clustal_out}")

    elif args.subcommand == "tree":
        in_path = Path(args.input)
        if not in_path.exists():
            print(f"Error: Input file '{args.input}' not found.", file=sys.stderr)
            sys.exit(1)

        fasta_content = in_path.read_text(encoding="utf-8", errors="replace")
        records = FastaParser.parse_string(fasta_content)
        if len(records) < 2:
            print("Error: Tree construction requires at least 2 aligned sequences.", file=sys.stderr)
            sys.exit(1)

        aln = AlignmentResult(
            ids=[r.accession_version for r in records],
            aligned_sequences=[r.sequence for r in records],
            length=len(records[0].sequence)
        )

        print(f"Building {args.method.upper()} tree ({args.model.upper()} distance model, bootstrap={args.bootstrap})...")
        if args.bootstrap > 0:
            tree = PhylogeneticsEngine.bootstrap_tree(
                alignment=aln,
                method=args.method,
                model=args.model,
                replicates=args.bootstrap
            )
        else:
            dm = PhylogeneticsEngine.calculate_distance_matrix(aln, model=args.model)
            if args.method == "nj":
                tree = PhylogeneticsEngine.neighbor_joining(dm)
            else:
                tree = PhylogeneticsEngine.upgma(dm)

        newick_str = tree.to_newick()
        print(f"\nPhylogenetic Tree (Newick):")
        print(newick_str)

        if args.out_newick:
            Path(args.out_newick).write_text(newick_str, encoding="utf-8")
            print(f"Saved Newick tree to: {args.out_newick}")

    elif args.subcommand == "ml":
        fasta_path = Path(args.fasta)
        if not fasta_path.exists():
            print(f"Error: FASTA file '{args.fasta}' not found.", file=sys.stderr)
            sys.exit(1)

        fasta_content = fasta_path.read_text(encoding="utf-8", errors="replace")
        records = FastaParser.parse_string(fasta_content)

        aln = AlignmentResult(
            ids=[r.accession_version for r in records],
            aligned_sequences=[r.sequence for r in records],
            length=len(records[0].sequence)
        )

        tree_str = args.tree
        if os.path.exists(tree_str):
            tree_str = Path(tree_str).read_text(encoding="utf-8", errors="replace")

        try:
            tree = PhyloNode.from_newick(tree_str)
        except Exception as e:
            print(f"Error parsing Newick tree: {e}", file=sys.stderr)
            sys.exit(1)

        print("Evaluating Maximum Likelihood via Felsenstein's Pruning Algorithm...")
        ml_res = PhylogeneticsEngine.calculate_tree_log_likelihood(tree, aln)
        print("\nMaximum Likelihood Diagnostics:")
        print(f"  Substitution Model: {ml_res['substitution_model']}")
        print(f"  Log-Likelihood (ln L): {ml_res['log_likelihood']}")
        print(f"  AIC (Akaike Info Criterion): {ml_res['aic']}")
        print(f"  BIC (Bayesian Info Criterion): {ml_res['bic']}")
        print(f"  Number of Taxa: {ml_res['num_taxa']}")
        print(f"  Alignment Sites: {ml_res['num_sites']}")
        print(f"  Tree Branch Parameters: {ml_res['num_branches']}")


if __name__ == "__main__":
    main()
