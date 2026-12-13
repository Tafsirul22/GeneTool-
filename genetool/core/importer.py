"""Input accession list importer with delimiter auto-detection, BOM handling, and deduplication."""

from __future__ import annotations
import csv
import io
import re
from typing import List, Optional, Set, Tuple
from pydantic import BaseModel, Field
from genetool.core.accession import AccessionClassifier, ClassificationResult
from genetool.core.models import ErrorCode, JobItem, JobStatus, TargetChoice


class ImportIssue(BaseModel):
    line_number: int
    raw_token: str
    error_code: ErrorCode
    message: str
    suggested_action: str


class ImportResult(BaseModel):
    items: List[JobItem] = Field(default_factory=list)
    issues: List[ImportIssue] = Field(default_factory=list)
    duplicates_found: int = 0
    total_lines: int = 0
    valid_count: int = 0
    invalid_count: int = 0


class AccessionImporter:
    """Robust importer for accession lists from paste, text, or CSV."""

    @classmethod
    def parse_text_or_file(
        cls,
        content: str,
        filename: Optional[str] = None,
        target_choice: TargetChoice = TargetChoice.AUTO,
        remove_duplicates: bool = False,
        accession_column: Optional[str] = None,
    ) -> ImportResult:
        """Parses raw text or file content into a list of JobItems."""
        # 1. Handle UTF-8 BOM
        if content.startswith("\ufeff"):
            content = content[1:]
        elif content.startswith("\xef\xbb\xbf"):
            content = content[3:]

        # 2. Check if this is a tabular CSV with multiple columns
        is_csv_format = False
        delimiter = None
        if accession_column:
            is_csv_format = True
        elif filename and filename.lower().endswith(".csv"):
            is_csv_format = True
        else:
            # For pasted text or .txt file, only treat as tabular CSV if there's a clear header row
            first_lines = [line for line in content.splitlines() if line.strip() and not line.strip().startswith("#")][:5]
            if len(first_lines) > 1:
                first_line = first_lines[0]
                header_candidates = ["accession", "acc", "id", "accession_number", "accession_id", "seq_id", "symbol", "gene", "protein"]
                for sep in [",", ";", "\t", "|"]:
                    if sep in first_line:
                        tokens = [t.strip().lower() for t in first_line.split(sep)]
                        if any(h in tokens for h in header_candidates):
                            is_csv_format = True
                            delimiter = sep
                            break

        if is_csv_format:
            return cls._parse_csv(
                content=content,
                delimiter=delimiter,
                target_choice=target_choice,
                remove_duplicates=remove_duplicates,
                column_override=accession_column
            )
        else:
            return cls._parse_plain_text(
                content=content,
                target_choice=target_choice,
                remove_duplicates=remove_duplicates
            )

    @classmethod
    def _parse_plain_text(
        cls,
        content: str,
        target_choice: TargetChoice,
        remove_duplicates: bool
    ) -> ImportResult:
        items: List[JobItem] = []
        issues: List[ImportIssue] = []
        seen_accessions: Set[str] = set()
        duplicates_count = 0

        lines = content.splitlines()
        for line_idx, line_raw in enumerate(lines, start=1):
            line_str = line_raw.strip()
            # Ignore empty lines
            if not line_str:
                continue
            # Ignore comment lines
            if line_str.startswith("#"):
                continue

            # Split on whitespace/commas/semicolons if multiple entries per line
            tokens = re.split(r"[\s,;\t]+", line_str)
            for token in tokens:
                token_clean = token.strip()
                if not token_clean or token_clean.startswith("#"):
                    continue

                classification = AccessionClassifier.classify(token_clean)
                acc_key = classification.accession.upper() if classification.accession else token_clean.upper()

                if acc_key in seen_accessions:
                    duplicates_count += 1
                    if remove_duplicates:
                        continue
                else:
                    seen_accessions.add(acc_key)

                if not classification.is_valid:
                    # Flag malformed token individually without aborting
                    err_code = ErrorCode.MALFORMED
                    action = "Verify the accession syntax or remove if obsolete."
                    if classification.accession_class.value == "gi_obsolete":
                        err_code = ErrorCode.RETIRED_REPLACED
                        action = "Replace numeric GI with current accession.version (e.g. NC_ or NM_)."

                    issue = ImportIssue(
                        line_number=line_idx,
                        raw_token=token_clean,
                        error_code=err_code,
                        message=classification.rejection_reason or "Malformed accession",
                        suggested_action=action
                    )
                    issues.append(issue)

                    item = JobItem(
                        input_text=token_clean,
                        line_number=line_idx,
                        cleaned_accession=token_clean,
                        target_choice=target_choice,
                        status=JobStatus.FAILED,
                        error_code=err_code,
                        error_details=classification.rejection_reason,
                        suggested_action=action,
                        source="local"
                    )
                    items.append(item)
                else:
                    item = JobItem(
                        input_text=token_clean,
                        line_number=line_idx,
                        cleaned_accession=classification.accession + (f".{classification.version}" if classification.version else ""),
                        target_choice=target_choice,
                        molecule_type=classification.molecule_type,
                        status=JobStatus.PENDING,
                        source="pending"
                    )
                    items.append(item)

        valid_cnt = sum(1 for it in items if it.status == JobStatus.PENDING)
        invalid_cnt = sum(1 for it in items if it.status == JobStatus.FAILED)

        return ImportResult(
            items=items,
            issues=issues,
            duplicates_found=duplicates_count,
            total_lines=len(lines),
            valid_count=valid_cnt,
            invalid_count=invalid_cnt
        )

    @classmethod
    def _parse_csv(
        cls,
        content: str,
        delimiter: Optional[str],
        target_choice: TargetChoice,
        remove_duplicates: bool,
        column_override: Optional[str]
    ) -> ImportResult:
        items: List[JobItem] = []
        issues: List[ImportIssue] = []
        seen_accessions: Set[str] = set()
        duplicates_count = 0

        # Auto-sniff delimiter if not provided
        sample = content[:2048]
        if not delimiter:
            try:
                sniffer = csv.Sniffer()
                dialect = sniffer.sniff(sample, delimiters=";,|\t")
                delimiter = dialect.delimiter
            except Exception:
                delimiter = ","

        f = io.StringIO(content)
        reader = csv.reader(f, delimiter=delimiter)
        raw_rows = list(reader)

        if not raw_rows:
            return ImportResult()

        header_row = raw_rows[0]
        acc_col_idx = 0
        has_named_acc_col = False

        # Try to identify accession column
        header_names = [h.strip().lower() for h in header_row]
        if column_override and column_override.strip().lower() in header_names:
            acc_col_idx = header_names.index(column_override.strip().lower())
            start_row = 1
            has_named_acc_col = True
        else:
            # Check standard names
            candidates = ["accession", "acc", "id", "accession_number", "accession_id", "seq_id"]
            found_idx = None
            for cand in candidates:
                if cand in header_names:
                    found_idx = header_names.index(cand)
                    break

            if found_idx is not None:
                acc_col_idx = found_idx
                start_row = 1
                has_named_acc_col = True
            else:
                # Check if first row is data or header
                test_class = AccessionClassifier.classify(header_row[0].strip())
                if test_class.is_valid:
                    start_row = 0
                else:
                    start_row = 1

        for line_idx, row in enumerate(raw_rows[start_row:], start=start_row + 1):
            if not row:
                continue
            if has_named_acc_col:
                if len(row) <= acc_col_idx:
                    continue
                row_tokens = [row[acc_col_idx].strip()]
            else:
                # No specific column header: every non-empty cell in row is a potential accession
                row_tokens = [cell.strip() for cell in row if cell.strip()]

            for token_clean in row_tokens:
                if not token_clean or token_clean.startswith("#"):
                    continue

                classification = AccessionClassifier.classify(token_clean)
                acc_key = classification.accession.upper() if classification.accession else token_clean.upper()

                if acc_key in seen_accessions:
                    duplicates_count += 1
                    if remove_duplicates:
                        continue
                else:
                    seen_accessions.add(acc_key)

                if not classification.is_valid:
                    err_code = ErrorCode.MALFORMED
                    action = "Verify the accession syntax or remove if obsolete."
                    if classification.accession_class.value == "gi_obsolete":
                        err_code = ErrorCode.RETIRED_REPLACED
                        action = "Replace numeric GI with current accession.version."

                    issue = ImportIssue(
                        line_number=line_idx,
                        raw_token=token_clean,
                        error_code=err_code,
                        message=classification.rejection_reason or "Malformed accession in CSV",
                        suggested_action=action
                    )
                    issues.append(issue)

                    item = JobItem(
                        input_text=token_clean,
                        line_number=line_idx,
                        cleaned_accession=token_clean,
                        target_choice=target_choice,
                        status=JobStatus.FAILED,
                        error_code=err_code,
                        error_details=classification.rejection_reason,
                        suggested_action=action,
                        source="local"
                    )
                    items.append(item)
                else:
                    item = JobItem(
                        input_text=token_clean,
                        line_number=line_idx,
                        cleaned_accession=classification.accession + (f".{classification.version}" if classification.version else ""),
                        target_choice=target_choice,
                        molecule_type=classification.molecule_type,
                        status=JobStatus.PENDING,
                        source="pending"
                    )
                    items.append(item)

        valid_cnt = sum(1 for it in items if it.status == JobStatus.PENDING)
        invalid_cnt = sum(1 for it in items if it.status == JobStatus.FAILED)

        return ImportResult(
            items=items,
            issues=issues,
            duplicates_found=duplicates_count,
            total_lines=len(raw_rows),
            valid_count=valid_cnt,
            invalid_count=invalid_cnt
        )
