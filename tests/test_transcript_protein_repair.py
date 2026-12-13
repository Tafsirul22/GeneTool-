"""Comprehensive automated test suite for repaired Transcript & Protein Tools,
splicing engine, GFF3 association, splice boundary validation, and developer profile."""

import tempfile
from pathlib import Path
import pytest

from genetool.core.models import (
    CompoundLocation,
    Feature,
    LocationSpan,
    MoleculeType,
    SequenceRecord,
)
from genetool.core.orf import OrfFinder
from genetool.core.parsers import GenBankParser
from genetool.core.profile import get_developer_profile
from genetool.core.sequence import reverse_complement
from genetool.core.splicing import SplicingEngine, TranscriptFeature
from genetool.core.translation import GeneticTranslator
from genetool.services.export import ExportService
from genetool.services.library_service import LibraryService
from genetool.storage.library import LibraryManager
from genetool.storage.project import Project


class TestTranscriptProteinRepair:

    def test_forward_strand_multi_exon_splicing(self):
        """Test forward-strand multi-exon splicing with distinct mature mRNA and CDS."""
        # Exon 1: 5' UTR (20 nt) + Start of CDS (30 nt) = 50 nt
        # Intron 1: 60 nt (GT...AG)
        # Exon 2: Middle of CDS (45 nt)
        # Intron 2: 70 nt (GT...AG)
        # Exon 3: End of CDS with TAA (45 nt) + 3' UTR (25 nt) = 70 nt
        ex1_utr5 = "A" * 20
        ex1_cds = "ATG" + "G" * 27
        ex1 = ex1_utr5 + ex1_cds  # 50 nt [0..50)

        intr1 = "GT" + "N" * 56 + "AG"  # 60 nt [50..110)
        ex2 = "C" * 45                   # 45 nt [110..155)
        intr2 = "GT" + "N" * 66 + "AG"  # 70 nt [155..225)

        ex3_cds = "T" * 42 + "TAA"
        ex3_utr3 = "C" * 25
        ex3 = ex3_cds + ex3_utr3          # 70 nt [225..295)

        genome_seq = ex1 + intr1 + ex2 + intr2 + ex3
        assert len(genome_seq) == 295

        rec = SequenceRecord(
            id="fwd_genomic_01",
            accession="FWD01",
            accession_version="FWD01.1",
            sequence=genome_seq,
            length=len(genome_seq),
            molecule_type=MoleculeType.DNA,
            organism="Homo sapiens",
            features=[
                Feature(
                    id="mrna_01",
                    feature_type="mRNA",
                    location=CompoundLocation(
                        operator="join",
                        parts=[
                            LocationSpan(start=0, end=50, strand=1),
                            LocationSpan(start=110, end=155, strand=1),
                            LocationSpan(start=225, end=295, strand=1)
                        ],
                        strand=1
                    ),
                    qualifiers={"gene": ["TEST_GENE"], "transcript_id": ["NM_99999.1"]}
                ),
                Feature(
                    id="cds_01",
                    feature_type="CDS",
                    location=CompoundLocation(
                        operator="join",
                        parts=[
                            LocationSpan(start=20, end=50, strand=1),
                            LocationSpan(start=110, end=155, strand=1),
                            LocationSpan(start=225, end=270, strand=1)
                        ],
                        strand=1
                    ),
                    qualifiers={"gene": ["TEST_GENE"], "transcript_id": ["NM_99999.1"], "protein_id": ["NP_99999.1"]}
                )
            ]
        )

        transcripts = SplicingEngine.extract_transcripts_from_record(rec)
        assert len(transcripts) == 1
        tf = transcripts[0]
        assert tf.gene_name == "TEST_GENE"
        assert tf.exon_count == 3

        # Mature mRNA extraction
        mrna, w_m = SplicingEngine.extract_mature_mrna(rec, tf)
        assert len(w_m) == 0
        expected_mrna = ex1 + ex2 + ex3
        assert mrna == expected_mrna
        assert len(mrna) == 50 + 45 + 70  # 165 nt

        # CDS extraction (excludes UTRs and introns)
        cds, w_c = SplicingEngine.extract_cds(rec, tf)
        assert len(w_c) == 0
        expected_cds = ex1_cds + ex2 + ex3_cds
        assert cds == expected_cds
        assert len(cds) == 30 + 45 + 45   # 120 nt (40 codons)
        assert len(cds) % 3 == 0

        # Translation
        trn = GeneticTranslator.translate_cds(cds)
        assert trn.validation_status == "VALID"
        assert len(trn.protein_sequence) == 39  # 40 minus stripped stop

        # Splice validation
        val = SplicingEngine.validate_splice_sites(rec, tf)
        assert val.overall_status == "VALIDATED_CANONICAL"
        assert val.canonical_count == 2
        assert len(val.junctions) == 2
        for j in val.junctions:
            assert j.motif == "GT-AG"
            assert j.is_canonical is True

    def test_reverse_strand_multi_exon_splicing(self):
        """Test reverse-strand multi-exon splicing with 5'->3' reverse complement assembly."""
        # 3 exons on minus strand
        # In transcription order:
        # Exon 1: 5' most (highest genomic coordinate): 225..275 (50 nt)
        # Exon 2: middle: 110..155 (45 nt)
        # Exon 3: 3' most (lowest genomic coordinate): 0..60 (60 nt)
        # Forward genome will have the reverse complement of donor/acceptor
        ex3_fwd = "A" * 60                     # 0..60
        intr2_fwd = "CT" + "T" * 46 + "AC"      # 60..110 (reverse complement of GT...AG)
        ex2_fwd = "G" * 45                     # 110..155
        intr1_fwd = "CT" + "G" * 66 + "AC"      # 155..225 (reverse complement of GT...AG)
        ex1_fwd = "T" * 50                     # 225..275

        genome_seq = ex3_fwd + intr2_fwd + ex2_fwd + intr1_fwd + ex1_fwd
        assert len(genome_seq) == 275

        rec = SequenceRecord(
            id="rev_genomic_01",
            accession="REV01",
            accession_version="REV01.1",
            sequence=genome_seq,
            length=len(genome_seq),
            molecule_type=MoleculeType.DNA,
            features=[
                Feature(
                    id="mrna_rev",
                    feature_type="mRNA",
                    location=CompoundLocation(
                        operator="join",
                        parts=[
                            LocationSpan(start=225, end=275, strand=-1),
                            LocationSpan(start=110, end=155, strand=-1),
                            LocationSpan(start=0, end=60, strand=-1)
                        ],
                        strand=-1
                    ),
                    qualifiers={"gene": ["REV_GENE"], "transcript_id": ["NM_REV.1"]}
                )
            ]
        )

        transcripts = SplicingEngine.extract_transcripts_from_record(rec)
        assert len(transcripts) == 1
        tf = transcripts[0]
        assert tf.strand == -1
        assert tf.exon_count == 3

        # Exons should be sorted in 5' -> 3' transcription order (descending genomic coords)
        assert tf.exons[0].start == 225
        assert tf.exons[1].start == 110
        assert tf.exons[2].start == 0

        # Extract mature mRNA
        mrna, w = SplicingEngine.extract_mature_mrna(rec, tf)
        assert len(w) == 0
        expected = reverse_complement(ex1_fwd) + reverse_complement(ex2_fwd) + reverse_complement(ex3_fwd)
        assert mrna == expected
        assert len(mrna) == 50 + 45 + 60

        # Validate splice sites on minus strand
        val = SplicingEngine.validate_splice_sites(rec, tf)
        assert val.overall_status == "VALIDATED_CANONICAL"
        assert val.canonical_count == 2
        for j in val.junctions:
            assert j.motif == "GT-AG"
            assert j.is_canonical is True

    def test_gff3_isoform_parsing_and_association(self):
        """Test GFF3 parsing supporting multiple transcript isoforms from one gene."""
        gff_data = """##gff-version 3
CHR1\tEnsembl\tgene\t100\t2000\t.\t+\t.\tID=gene:BRCA1;gene_name=BRCA1
CHR1\tEnsembl\tmRNA\t100\t1800\t.\t+\t.\tID=tx_iso1;Parent=gene:BRCA1;gene_name=BRCA1
CHR1\tEnsembl\texon\t100\t250\t.\t+\t.\tParent=tx_iso1
CHR1\tEnsembl\texon\t600\t800\t.\t+\t.\tParent=tx_iso1
CHR1\tEnsembl\texon\t1500\t1800\t.\t+\t.\tParent=tx_iso1
CHR1\tEnsembl\tCDS\t150\t250\t.\t+\t0\tParent=tx_iso1
CHR1\tEnsembl\tCDS\t600\t800\t.\t+\t0\tParent=tx_iso1
CHR1\tEnsembl\tmRNA\t100\t1200\t.\t+\t.\tID=tx_iso2;Parent=gene:BRCA1;gene_name=BRCA1
CHR1\tEnsembl\texon\t100\t250\t.\t+\t.\tParent=tx_iso2
CHR1\tEnsembl\texon\t1000\t1200\t.\t+\t.\tParent=tx_iso2
"""
        transcripts, warnings = SplicingEngine.parse_gff3_transcripts(gff_data)
        assert len(transcripts) == 2

        tx_map = {t.transcript_id: t for t in transcripts}
        assert "tx_iso1" in tx_map
        assert "tx_iso2" in tx_map

        iso1 = tx_map["tx_iso1"]
        assert iso1.gene_name == "BRCA1"
        assert iso1.exon_count == 3
        assert len(iso1.cds_spans) == 2

        iso2 = tx_map["tx_iso2"]
        assert iso2.gene_name == "BRCA1"
        assert iso2.exon_count == 2

    def test_translation_engine_edge_cases(self):
        """Test genetic code translation engine across standard and alternative codes, codon_start, and stops."""
        # 1. Standard complete CDS
        cds = "ATG" + "GCA" * 10 + "TAA"  # Met + 10 Ala + Stop
        res = GeneticTranslator.translate_cds(cds, table_id=1)
        assert res.validation_status == "VALID"
        assert res.protein_sequence == "M" + "A" * 10

        # 2. Alternative initiation codon (GTG translated to Met in Table 11)
        cds_bact = "GTG" + "AAA" * 5 + "TAG"
        res_bact = GeneticTranslator.translate_cds(cds_bact, table_id=11, alternative_start_to_met=True)
        assert res_bact.protein_sequence.startswith("M")

        # 3. Internal stop codon detection
        cds_stop = "ATG" + "AAA" + "TAA" + "CCC" + "TGA"
        res_stop = GeneticTranslator.translate_cds(cds_stop, table_id=1, strip_trailing_stop=True)
        assert "*" in res_stop.protein_sequence
        assert "Internal stop codon" in " ".join(res_stop.warnings)

        # 4. Non-divisible by 3 partial CDS
        cds_partial = "ATGGCA" + "G"
        res_partial = GeneticTranslator.translate_cds(cds_partial, table_id=1)
        assert "not a multiple of 3" in " ".join(res_partial.warnings)

    def test_six_frame_orf_prediction(self):
        """Test six-frame ORF prediction on forward and reverse strands."""
        # Forward ORF on frame +1: ATG + 30 codons + TAA
        fwd_orf_nt = "ATG" + ("GCT" * 30) + "TAA"
        # Reverse ORF on frame -1
        rev_orf_nt = "ATG" + ("CAG" * 25) + "TGA"
        seq = "TTT" + fwd_orf_nt + "CCCC" + reverse_complement(rev_orf_nt) + "AAA"

        orfs = OrfFinder.find_orfs(seq, min_length_nt=60, table_id=1, longest_only=True)
        assert len(orfs) >= 2

        fwd_orfs = [o for o in orfs if o.strand == 1]
        rev_orfs = [o for o in orfs if o.strand == -1]
        assert len(fwd_orfs) >= 1
        assert len(rev_orfs) >= 1

        best_fwd = max(fwd_orfs, key=lambda o: o.length_nt)
        assert best_fwd.length_nt == len(fwd_orf_nt)
        assert best_fwd.protein_sequence.startswith("M")
        assert best_fwd.is_predicted is True

    def test_local_library_integration_and_export(self):
        """Test saving derived mRNA, CDS, protein, and ORF into Local Library with provenance, then export."""
        with tempfile.TemporaryDirectory() as td:
            p_dir = Path(td) / "TestProject"
            proj = Project(p_dir)
            lib_dir = Path(td) / "GlobalLib"
            lib = LibraryManager(lib_dir)

            LibraryService().initialize(lib)
            svc = LibraryService()

            # Seed parent genomic record
            parent = SequenceRecord(
                id="parent_rec_01",
                accession="GENOME_TEST",
                accession_version="GENOME_TEST.1",
                sequence="ATGCGATCGATCGATCGATAG",
                length=21,
                molecule_type=MoleculeType.DNA
            )
            svc.add_record(parent)
            proj.db.save_record(parent)

            # 1. Save derived mRNA
            mrna_rec = SequenceRecord(
                id="mrna_rec_01",
                accession="TX_01",
                accession_version="TX_01.mrna",
                sequence="AUGCGAUCGAUCGAUAG",
                length=17,
                molecule_type=MoleculeType.RNA,
                description="Derived mature mRNA",
                features=[],
                metadata={"parent_record": parent.accession_version, "derivation_type": "mature_mrna"}
            )
            svc.add_record(mrna_rec)
            proj.db.save_record(mrna_rec)
            proj.db.add_link(parent.id, mrna_rec.id, "derived_mrna")

            # 2. Save derived protein
            prot_rec = SequenceRecord(
                id="prot_rec_01",
                accession="PROT_01",
                accession_version="PROT_01.protein",
                sequence="MRSID",
                length=5,
                molecule_type=MoleculeType.PROTEIN,
                description="Derived protein",
                features=[],
                metadata={"parent_record": mrna_rec.accession_version, "derivation_type": "translated_protein"}
            )
            svc.add_record(prot_rec)
            proj.db.save_record(prot_rec)
            proj.db.add_link(mrna_rec.id, prot_rec.id, "derived_protein")

            # Verify retrieval and links
            stored_parent = svc.get_record(parent.id)
            assert stored_parent is not None
            links = proj.db.get_links(parent.id)
            assert len(links) >= 1
            assert links[0]["target_record_id"] == mrna_rec.id

            # Verify FASTA export
            out_fasta = Path(td) / "exported.fasta"
            ExportService.export_fasta([parent, mrna_rec, prot_rec], out_fasta)
            assert out_fasta.exists()
            content = out_fasta.read_text(encoding="utf-8")
            assert ">GENOME_TEST.1" in content
            assert ">TX_01.mrna" in content
            assert ">PROT_01.protein" in content

    def test_developer_profile_and_credits(self):
        """Verifies developer profile metadata, academic background, research, and verbatim credits."""
        prof = get_developer_profile()

        # A. Identity
        assert prof.name == "Tafsirul Sharif Shuvo"
        assert "Biotechnology" in prof.title
        assert prof.degree == "Bachelor of Science in Biotechnology"
        assert prof.institution == "BRAC University"
        assert prof.school == "School of Life Sciences"
        assert prof.location == "Dhaka, Bangladesh"
        assert prof.expected_graduation == "2027"

        # B. Verbatim Acknowledgement (strictly checked)
        assert prof.verbatim_acknowledgement == "Built by Tafsirul Sharif Shuvo with assistance from Google Antigravity."
        assert "Google Antigravity was used as an AI-assisted development tool" in prof.verbatim_note

        # C. Research Experience
        bcsir = next((r for r in prof.research_items if "BCSIR" in r["organization"]), None)
        assert bcsir is not None
        assert "2025" in bcsir["year"]

        yeast = next((r for r in prof.research_items if "Xylose" in r["role"]), None)
        assert yeast is not None

        crc = next((r for r in prof.research_items if "Colorectal" in r["organization"]), None)
        assert crc is not None
        assert "ASCS2026" in crc["summary"]
        assert "Yonsei University" in crc["summary"]
        assert "oral presentation" in crc["summary"].lower()

        # D. Leadership
        assert any("Bio Troopers" in it["title"] for it in prof.leadership_items)
        assert any("UIHP" in it["title"] for it in prof.leadership_items)

        # E. Tech credits
        comps = [tc["name"] for tc in prof.tech_credits]
        assert any("Python" in c for c in comps)
        assert any("PySide6" in c for c in comps)
        assert any("Biopython" in c for c in comps)
        assert any("NumPy" in c for c in comps)
