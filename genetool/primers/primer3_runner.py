"""Primer3 Execution Runner.

Interacts directly with the official Primer3 C-core engine via Python bindings (or CLI),
translates high-level GeneTool parameters into Primer3 tags, and parses output dictionaries
into typed PrimerCandidatePair objects.
"""

from __future__ import annotations
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from genetool.primers.models import Primer3Parameters, PrimerCandidatePair

logger = logging.getLogger(__name__)

# Valid IUPAC nucleotide characters for primer design
IUPAC_DNA_REGEX = re.compile(r"^[ACGTURYKMSWBDHVN]+$", re.IGNORECASE)


class Primer3Runner:
    """Executes the Primer3 engine with comprehensive parameter translation and validation."""

    @classmethod
    def validate_template_sequence(cls, seq: str) -> Tuple[bool, str, str]:
        """Validates nucleotide sequence for Primer3 design.

        Returns:
            (is_valid, cleaned_sequence, error_message)
        """
        if not seq or not seq.strip():
            return False, "", "Template DNA sequence is empty."

        cleaned = "".join(seq.split()).upper()
        if len(cleaned) < 30:
            return False, cleaned, f"Sequence length ({len(cleaned)} bp) is too short for PCR primer design (minimum 30 bp)."

        if not IUPAC_DNA_REGEX.match(cleaned):
            invalid_chars = set(c for c in cleaned if c not in "ACGTURYKMSWBDHVN")
            return False, cleaned, f"Sequence contains invalid nucleotide characters: {', '.join(sorted(invalid_chars))}"

        # Warn if high proportion of ambiguous Ns
        n_count = cleaned.count("N")
        if n_count / len(cleaned) > 0.3:
            return False, cleaned, f"Sequence has excessive ambiguous bases ({n_count}/{len(cleaned)} 'N's, >30%)."

        return True, cleaned, ""

    def design_primers(self, template: str, params: Optional[Primer3Parameters] = None) -> List[PrimerCandidatePair]:
        """Convenience instance method to design primers from a template string."""
        p = params or Primer3Parameters()
        p.sequence_template = template
        candidates, _, err = self.run_design(p)
        if err and not candidates:
            raise RuntimeError(err)
        return candidates

    @classmethod
    def run_design(cls, params: Primer3Parameters) -> Tuple[List[PrimerCandidatePair], Dict[str, Any], str]:
        """Runs Primer3 primer pair (and optional probe) design.

        Returns:
            (candidate_pairs, raw_primer3_dict, error_message)
        """
        is_valid, cleaned_seq, err = cls.validate_template_sequence(params.sequence_template)
        if not is_valid:
            return [], {}, err

        from genetool.primers import ensure_primer3_bindings
        primer3 = ensure_primer3_bindings()
        if not primer3 or not hasattr(primer3, "design_primers"):
            return [], {}, (
                "Primer3 engine is not available or its C-extension bindings failed to load. "
                "Please verify that 'primer3-py' is properly installed."
            )

        # Prepare seq_args
        seq_args: Dict[str, Any] = {
            "SEQUENCE_ID": params.sequence_id or "target_seq",
            "SEQUENCE_TEMPLATE": cleaned_seq,
        }

        if params.sequence_target:
            st, ln = params.sequence_target
            # Clamp bounds
            if 0 <= st < len(cleaned_seq):
                seq_args["SEQUENCE_TARGET"] = [int(st), int(min(ln, len(cleaned_seq) - st))]

        if params.sequence_included_region:
            st, ln = params.sequence_included_region
            if 0 <= st < len(cleaned_seq):
                seq_args["SEQUENCE_INCLUDED_REGION"] = [int(st), int(min(ln, len(cleaned_seq) - st))]

        if params.sequence_excluded_regions:
            valid_excl = []
            for st, ln in params.sequence_excluded_regions:
                if 0 <= st < len(cleaned_seq):
                    valid_excl.append([int(st), int(min(ln, len(cleaned_seq) - st))])
            if valid_excl:
                seq_args["SEQUENCE_EXCLUDED_REGION"] = valid_excl

        # Prepare global_args
        global_args: Dict[str, Any] = {
            "PRIMER_TASK": "generic",
            "PRIMER_PICK_LEFT_PRIMER": 1,
            "PRIMER_PICK_RIGHT_PRIMER": 1,
            "PRIMER_PICK_INTERNAL_OLIGO": 1 if params.design_probe else 0,
            # Primer length
            "PRIMER_OPT_SIZE": int(params.primer_opt_size),
            "PRIMER_MIN_SIZE": int(params.primer_min_size),
            "PRIMER_MAX_SIZE": int(params.primer_max_size),
            # Melting temperatures
            "PRIMER_OPT_TM": float(params.primer_opt_tm),
            "PRIMER_MIN_TM": float(params.primer_min_tm),
            "PRIMER_MAX_TM": float(params.primer_max_tm),
            "PRIMER_PAIR_MAX_DIFF_TM": float(params.primer_max_diff_tm),
            # GC content
            "PRIMER_MIN_GC": float(params.primer_min_gc),
            "PRIMER_OPT_GC": float(params.primer_opt_gc),
            "PRIMER_MAX_GC": float(params.primer_max_gc),
            # Product sizes
            "PRIMER_PRODUCT_SIZE_RANGE": [
                [int(params.primer_product_size_min), int(params.primer_product_size_max)]
            ],
            # Search counts and constraints
            "PRIMER_NUM_RETURN": int(params.primer_num_return),
            "PRIMER_MAX_POLY_X": int(params.primer_max_poly_x),
            "PRIMER_MAX_SELF_ANY": float(params.primer_max_self_any),
            "PRIMER_MAX_SELF_END": float(params.primer_max_self_end),
            "PRIMER_PAIR_MAX_COMPL_ANY": float(params.primer_pair_max_compl_any),
            "PRIMER_PAIR_MAX_COMPL_END": float(params.primer_pair_max_compl_end),
            # Reaction chemistry
            "PRIMER_SALT_MONOVALENT": float(params.primer_salt_monovalent),
            "PRIMER_DNA_CONC": float(params.primer_dna_conc),
            "PRIMER_SALT_DIVALENT": float(params.primer_salt_divalent),
            "PRIMER_DNTP_CONC": float(params.primer_dntp_conc),
        }

        # Internal hybridization probe settings if enabled
        if params.design_probe:
            global_args.update({
                "PRIMER_INTERNAL_OPT_SIZE": int(params.primer_internal_opt_size),
                "PRIMER_INTERNAL_MIN_SIZE": int(params.primer_internal_min_size),
                "PRIMER_INTERNAL_MAX_SIZE": int(params.primer_internal_max_size),
                "PRIMER_INTERNAL_OPT_TM": float(params.primer_internal_opt_tm),
                "PRIMER_INTERNAL_MIN_TM": float(params.primer_internal_min_tm),
                "PRIMER_INTERNAL_MAX_TM": float(params.primer_internal_max_tm),
                "PRIMER_INTERNAL_MIN_GC": float(params.primer_internal_min_gc),
                "PRIMER_INTERNAL_MAX_GC": float(params.primer_internal_max_gc),
            })

        # Execute Primer3 engine
        try:
            raw_res = primer3.design_primers(seq_args=seq_args, global_args=global_args)
        except Exception as e:
            logger.error(f"Primer3 design failed: {e}", exc_info=True)
            return [], {}, f"Primer3 execution error: {e}"

        candidates = cls._parse_candidates(raw_res, params)
        return candidates, raw_res, ""

    @classmethod
    def _parse_candidates(
        cls,
        raw: Dict[str, Any],
        params: Primer3Parameters,
    ) -> List[PrimerCandidatePair]:
        """Transforms raw Primer3 output dictionary into typed PrimerCandidatePair records."""
        num_returned = raw.get("PRIMER_PAIR_NUM_RETURNED", 0)
        candidates: List[PrimerCandidatePair] = []

        from genetool.primers import ensure_primer3_bindings
        primer3 = ensure_primer3_bindings()

        for i in range(num_returned):
            fwd_seq = raw.get(f"PRIMER_LEFT_{i}_SEQUENCE", "")
            rev_seq = raw.get(f"PRIMER_RIGHT_{i}_SEQUENCE", "")
            fwd_pos, fwd_len = raw.get(f"PRIMER_LEFT_{i}", (0, 0))
            rev_pos, rev_len = raw.get(f"PRIMER_RIGHT_{i}", (0, 0))
            fwd_tm = raw.get(f"PRIMER_LEFT_{i}_TM", 0.0)
            rev_tm = raw.get(f"PRIMER_RIGHT_{i}_TM", 0.0)
            fwd_gc = raw.get(f"PRIMER_LEFT_{i}_GC_PERCENT", 0.0)
            rev_gc = raw.get(f"PRIMER_RIGHT_{i}_GC_PERCENT", 0.0)
            prod_size = raw.get(f"PRIMER_PAIR_{i}_PRODUCT_SIZE", 0)
            penalty = raw.get(f"PRIMER_PAIR_{i}_PENALTY", 0.0)

            # Secondary structure calculations via Primer3 bindings
            hp_fwd = primer3.calc_hairpin(fwd_seq)
            hp_rev = primer3.calc_hairpin(rev_seq)
            hd_fwd = primer3.calc_homodimer(fwd_seq)
            hd_rev = primer3.calc_homodimer(rev_seq)
            heterodimer = primer3.calc_heterodimer(fwd_seq, rev_seq)

            # OLC naming convention: Gene1-F, Gene1-R
            base_id = params.sequence_id or "Target"
            pair_id = f"{base_id}_Pair{i+1}"
            fwd_id = f"{base_id}-F{i+1}"
            rev_id = f"{base_id}-R{i+1}"

            # Probe if requested
            probe_id = None
            probe_seq = None
            probe_start = None
            probe_len = None
            probe_tm = None
            probe_gc = None
            if params.design_probe and f"PRIMER_INTERNAL_{i}_SEQUENCE" in raw:
                probe_id = f"{base_id}-P{i+1}"
                probe_seq = raw.get(f"PRIMER_INTERNAL_{i}_SEQUENCE", "")
                p_pos, p_len = raw.get(f"PRIMER_INTERNAL_{i}", (0, 0))
                probe_start = p_pos
                probe_len = p_len
                probe_tm = raw.get(f"PRIMER_INTERNAL_{i}_TM")
                probe_gc = raw.get(f"PRIMER_INTERNAL_{i}_GC_PERCENT")

            candidates.append(
                PrimerCandidatePair(
                    rank=i + 1,
                    pair_id=pair_id,
                    forward_id=fwd_id,
                    reverse_id=rev_id,
                    forward_sequence=fwd_seq,
                    reverse_sequence=rev_seq,
                    forward_start=fwd_pos,
                    forward_length=fwd_len,
                    forward_tm=round(fwd_tm, 2),
                    forward_gc=round(fwd_gc, 1),
                    reverse_start=rev_pos,
                    reverse_length=rev_len,
                    reverse_tm=round(rev_tm, 2),
                    reverse_gc=round(rev_gc, 1),
                    product_size=prod_size,
                    pair_penalty=round(penalty, 2),
                    forward_hairpin_tm=round(hp_fwd.tm, 2) if hp_fwd.structure_found else 0.0,
                    reverse_hairpin_tm=round(hp_rev.tm, 2) if hp_rev.structure_found else 0.0,
                    forward_homodimer_tm=round(hd_fwd.tm, 2) if hd_fwd.structure_found else 0.0,
                    reverse_homodimer_tm=round(hd_rev.tm, 2) if hd_rev.structure_found else 0.0,
                    pair_heterodimer_tm=round(heterodimer.tm, 2) if heterodimer.structure_found else 0.0,
                    pair_heterodimer_dg=round(heterodimer.dg, 2) if heterodimer.structure_found else 0.0,
                    probe_id=probe_id,
                    probe_sequence=probe_seq,
                    probe_start=probe_start,
                    probe_length=probe_len,
                    probe_tm=round(probe_tm, 2) if probe_tm is not None else None,
                    probe_gc=round(probe_gc, 1) if probe_gc is not None else None,
                    raw_primer3_data={
                        k: v for k, v in raw.items()
                        if k.startswith(f"PRIMER_LEFT_{i}")
                        or k.startswith(f"PRIMER_RIGHT_{i}")
                        or k.startswith(f"PRIMER_PAIR_{i}")
                        or k.startswith(f"PRIMER_INTERNAL_{i}")
                    },
                )
            )

        return candidates
