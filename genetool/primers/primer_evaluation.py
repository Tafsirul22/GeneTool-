"""Primer & Probe Thermodynamic and Structural Evaluation Service.

Evaluates user-supplied or existing primer pairs using Primer3's nearest-neighbor
thermodynamic models and IUPAC sequence rules.
"""

from __future__ import annotations
import logging
import re
from typing import List, Optional, Tuple

from genetool.primers.models import (
    PairEvaluationResult,
    PrimerThermodynamics,
)

logger = logging.getLogger(__name__)


class PrimerEvaluator:
    """Evaluates primer sequences, Tm differences, secondary structures, and dimers."""

    @classmethod
    def evaluate_oligo(
        cls,
        sequence: str,
        name: str = "oligo",
        monovalent_conc: float = 50.0,
        divalent_conc: float = 1.5,
        dna_conc: float = 50.0,
        dntp_conc: float = 0.6,
    ) -> PrimerThermodynamics:
        """Evaluates thermodynamic and structural properties of a single oligonucleotide."""
        cleaned = "".join(sequence.split()).upper()
        warnings: List[str] = []

        if not cleaned:
            return PrimerThermodynamics(
                sequence="",
                length=0,
                tm=0.0,
                gc_pct=0.0,
                warnings=["Empty sequence"],
            )

        # Basic properties
        length = len(cleaned)
        gc_count = cleaned.count("G") + cleaned.count("C")
        gc_pct = round((gc_count / length) * 100.0, 1) if length > 0 else 0.0

        if length < 15:
            warnings.append(f"Short primer length ({length} bp; recommended >= 18 bp).")
        elif length > 30:
            warnings.append(f"Long primer length ({length} bp; may slow annealing).")

        if gc_pct < 35.0:
            warnings.append(f"Low GC content ({gc_pct}%; recommended 40-60%).")
        elif gc_pct > 65.0:
            warnings.append(f"High GC content ({gc_pct}%; risk of non-specific binding).")

        # 3' GC Clamp evaluation (last 5 nucleotides)
        if length >= 5:
            three_prime_tail = cleaned[-5:]
            tail_gc = three_prime_tail.count("G") + three_prime_tail.count("C")
            if tail_gc == 0:
                warnings.append("No G/C in terminal 3' 5-nt window (poor 3' priming stability).")
            elif tail_gc > 3:
                warnings.append(f"Excessive 3' GC clamp ({tail_gc}/5 G/C; risk of non-specific mispriming).")

        # Homopolymer runs
        homopolymer_max = 0
        homopolymer_base = ""
        for match in re.finditer(r"([A-Z])\1{3,}", cleaned):
            m_len = len(match.group(0))
            if m_len > homopolymer_max:
                homopolymer_max = m_len
                homopolymer_base = match.group(1)
        if homopolymer_max >= 4:
            warnings.append(f"Homopolymer run detected: {homopolymer_base * homopolymer_max} ({homopolymer_max} nt).")

        # Thermodynamic calculations via Primer3
        tm = 0.0
        hp_found = False
        hp_tm = 0.0
        hp_dg = 0.0
        hd_found = False
        hd_tm = 0.0
        hd_dg = 0.0
        end_stab = 0.0

        try:
            from genetool.primers import ensure_primer3_bindings
            primer3 = ensure_primer3_bindings()
            if not primer3 or not hasattr(primer3, "calc_tm"):
                raise ImportError("primer3 calc_tm not available")
            tm = round(
                primer3.calc_tm(
                    cleaned,
                    mv_conc=monovalent_conc,
                    dv_conc=divalent_conc,
                    dna_conc=dna_conc,
                    dntp_conc=dntp_conc,
                ),
                2,
            )

            # Hairpin
            hp = primer3.calc_hairpin(
                cleaned,
                mv_conc=monovalent_conc,
                dv_conc=divalent_conc,
                dna_conc=dna_conc,
                dntp_conc=dntp_conc,
            )
            hp_found = hp.structure_found
            hp_tm = round(hp.tm, 2)
            hp_dg = round(hp.dg, 2)
            if hp_found and hp_tm >= (tm - 10.0):
                warnings.append(f"Stable hairpin predicted (Tm = {hp_tm:.1f}°C; within 10°C of primer Tm).")

            # Homodimer
            hd = primer3.calc_homodimer(
                cleaned,
                mv_conc=monovalent_conc,
                dv_conc=divalent_conc,
                dna_conc=dna_conc,
                dntp_conc=dntp_conc,
            )
            hd_found = hd.structure_found
            hd_tm = round(hd.tm, 2)
            hd_dg = round(hd.dg, 2)
            if hd_found and hd_tm >= (tm - 12.0):
                warnings.append(f"Stable self-dimer predicted (Tm = {hd_tm:.1f}°C, dG = {hd_dg:.1f} cal/mol).")

            # 3' end stability
            end_res = primer3.calc_end_stability(cleaned, cleaned)
            end_stab = round(end_res.dg, 2) if hasattr(end_res, "dg") else 0.0

        except Exception as e:
            warnings.append(f"Thermodynamic computation fallback: {e}")
            # Wallace rule fallback: 2*(A+T) + 4*(G+C)
            tm = round(2.0 * (cleaned.count("A") + cleaned.count("T")) + 4.0 * gc_count, 1)

        return PrimerThermodynamics(
            sequence=cleaned,
            length=length,
            tm=tm,
            gc_pct=gc_pct,
            hairpin_found=hp_found,
            hairpin_tm=hp_tm,
            hairpin_dg=hp_dg,
            homodimer_found=hd_found,
            homodimer_tm=hd_tm,
            homodimer_dg=hd_dg,
            self_end_stability=end_stab,
            homopolymer_max=homopolymer_max,
            homopolymer_base=homopolymer_base,
            warnings=warnings,
        )

    @classmethod
    def evaluate_pair(
        cls,
        forward_seq: str = "",
        reverse_seq: str = "",
        probe_seq: Optional[str] = None,
        pair_id: str = "Pair1",
        monovalent_conc: float = 50.0,
        divalent_conc: float = 1.5,
        dna_conc: float = 50.0,
        dntp_conc: float = 0.6,
        predicted_product_size: Optional[int] = None,
        fwd_seq: Optional[str] = None,
        rev_seq: Optional[str] = None,
        pair_name: Optional[str] = None,
    ) -> PairEvaluationResult:
        """Evaluates an assay pair (forward, reverse, optional probe) and cross-dimerization."""
        f_seq = fwd_seq if fwd_seq is not None else forward_seq
        r_seq = rev_seq if rev_seq is not None else reverse_seq
        p_id = pair_name if pair_name is not None else pair_id

        f_eval = cls.evaluate_oligo(f_seq, "forward", monovalent_conc, divalent_conc, dna_conc, dntp_conc)
        r_eval = cls.evaluate_oligo(r_seq, "reverse", monovalent_conc, divalent_conc, dna_conc, dntp_conc)

        p_eval = None
        if probe_seq and probe_seq.strip():
            p_eval = cls.evaluate_oligo(probe_seq, "probe", monovalent_conc, divalent_conc, dna_conc, dntp_conc)

        tm_diff = round(abs(f_eval.tm - r_eval.tm), 2)
        pair_warnings: List[str] = []

        if tm_diff > 4.0:
            pair_warnings.append(f"High Tm difference between FWD and REV ({tm_diff:.1f}°C; recommended <= 2-3°C).")

        # Heterodimer cross-annealing calculation
        heterodimer_found = False
        heterodimer_tm = 0.0
        heterodimer_dg = 0.0

        try:
            from genetool.primers import ensure_primer3_bindings
            primer3 = ensure_primer3_bindings()
            if not primer3 or not hasattr(primer3, "calc_tm"):
                raise ImportError("primer3 calc_tm not available")
            cross = primer3.calc_heterodimer(
                f_eval.sequence,
                r_eval.sequence,
                mv_conc=monovalent_conc,
                dv_conc=divalent_conc,
                dna_conc=dna_conc,
                dntp_conc=dntp_conc,
            )
            heterodimer_found = cross.structure_found
            heterodimer_tm = round(cross.tm, 2)
            heterodimer_dg = round(cross.dg, 2)

            min_primer_tm = min(f_eval.tm, r_eval.tm)
            if heterodimer_found and heterodimer_tm >= (min_primer_tm - 12.0):
                pair_warnings.append(
                    f"Strong primer-primer cross dimer predicted (Tm = {heterodimer_tm:.1f}°C; risk of primer-dimer artifacts)."
                )
        except Exception as e:
            logger.warning("Heterodimer calculation failed: %s", e)

        # Probe compatibility evaluation
        if p_eval:
            # For hydrolysis probes (e.g. TaqMan), probe Tm should be 5-10°C higher than primer Tm
            mean_primer_tm = (f_eval.tm + r_eval.tm) / 2.0
            if p_eval.tm < mean_primer_tm + 3.0:
                pair_warnings.append(
                    f"Probe Tm ({p_eval.tm:.1f}°C) is too low relative to primers (mean {mean_primer_tm:.1f}°C). "
                    "Hydrolysis probes should have Tm 5-10°C higher than primers."
                )
            if p_eval.sequence.startswith("G"):
                pair_warnings.append("Probe has 5' terminal G (guanosine quenches 5' fluorophores).")

        # Product size
        if predicted_product_size is not None:
            if predicted_product_size < 60:
                pair_warnings.append(f"Very short product size ({predicted_product_size} bp).")
            elif predicted_product_size > 1500:
                pair_warnings.append(f"Very large product size ({predicted_product_size} bp; requires extended extension time).")

        # Rating scoring
        total_warn = len(f_eval.warnings) + len(r_eval.warnings) + len(pair_warnings)
        if total_warn == 0:
            rating = "EXCELLENT"
        elif total_warn <= 2 and tm_diff <= 3.0 and heterodimer_tm < 40.0:
            rating = "GOOD"
        elif total_warn <= 4:
            rating = "ACCEPTABLE"
        else:
            rating = "POOR"

        return PairEvaluationResult(
            pair_id=pair_id,
            forward=f_eval,
            reverse=r_eval,
            probe=p_eval,
            tm_difference=tm_diff,
            heterodimer_found=heterodimer_found,
            heterodimer_tm=heterodimer_tm,
            heterodimer_dg=heterodimer_dg,
            predicted_product_size=predicted_product_size,
            overall_rating=rating,
            evaluation_warnings=pair_warnings,
        )
