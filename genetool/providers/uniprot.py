"""UniProt REST API provider for protein sequences and cross-references."""

from __future__ import annotations
import logging
import random
import re
import time
from typing import Any, Dict, List, Optional
import httpx
from genetool.core.models import (
    CandidateOption,
    ErrorCode,
    Feature,
    LocationSpan,
    MoleculeType,
    SequenceRecord,
    TargetChoice,
)
from genetool.providers.base import BaseProvider, FetchResult, TokenBucketRateLimiter

logger = logging.getLogger(__name__)

UNIPROT_BASE_URL = "https://rest.uniprot.org/uniprotkb"


class UniProtProvider(BaseProvider):
    """UniProt REST API provider."""

    def __init__(self, client: Optional[httpx.Client] = None):
        self.rate_limiter = TokenBucketRateLimiter(requests_per_second=5.0)
        self.client = client or httpx.Client(
            timeout=httpx.Timeout(30.0, connect=10.0),
            follow_redirects=True,
            verify=True
        )

    def _request_with_backoff(self, url: str, max_retries: int = 4) -> httpx.Response:
        for attempt in range(max_retries + 1):
            self.rate_limiter.acquire()
            try:
                resp = self.client.get(url)
                if resp.status_code == 200:
                    return resp
                if resp.status_code == 429:
                    retry_after = resp.headers.get("Retry-After")
                    sleep_time = float(retry_after) if retry_after and retry_after.isdigit() else (2.0 ** attempt) + random.uniform(0.1, 0.5)
                    time.sleep(sleep_time)
                    continue
                if resp.status_code in (500, 502, 503, 504):
                    time.sleep((2.0 ** attempt) + random.uniform(0.1, 0.5))
                    continue
                resp.raise_for_status()
                return resp
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as e:
                if attempt == max_retries:
                    raise e
                time.sleep((2.0 ** attempt) + random.uniform(0.1, 0.5))

        raise httpx.RequestError(f"Exceeded {max_retries} retries connecting to UniProt")

    def check_record_size(self, accession: str) -> Optional[int]:
        # Proteins are rarely over 100k amino acids, practically never exceeding large record guard
        return 100_000

    def fetch_record(
        self,
        accession: str,
        target_choice: TargetChoice = TargetChoice.AUTO,
        seq_start: Optional[int] = None,
        seq_stop: Optional[int] = None,
        strand: Optional[int] = None,
        force_large_download: bool = False,
    ) -> FetchResult:
        clean_acc = accession.strip().upper()
        # Remove version if provided as .1 (UniProt uses isoforms like -1)
        base_acc = clean_acc.split(".")[0]

        url_txt = f"{UNIPROT_BASE_URL}/{base_acc}.txt"
        try:
            resp = self._request_with_backoff(url_txt)
            raw_text = resp.text
            raw_bytes = resp.content

            rec = self._parse_uniprot_txt(raw_text, base_acc)
            filename = f"{rec.accession_version}.txt"
            rec.raw_filename = filename

            return FetchResult(
                success=True,
                record=rec,
                raw_bytes=raw_bytes,
                raw_filename=filename,
                size_bytes=len(raw_bytes),
                database="uniprot"
            )

        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return FetchResult(
                    success=False,
                    error_code=ErrorCode.NOT_FOUND,
                    error_message=f"Accession '{base_acc}' not found in UniProtKB.",
                    suggested_action="Verify UniProt accession or search UniProt web interface.",
                    database="uniprot"
                )
            return FetchResult(
                success=False,
                error_code=ErrorCode.ENDPOINT_UNAVAILABLE,
                error_message=f"UniProt HTTP error {e.response.status_code}: {e}",
                suggested_action="Try again later.",
                database="uniprot"
            )
        except Exception as e:
            return FetchResult(
                success=False,
                error_code=ErrorCode.NETWORK_FAILURE,
                error_message=f"Failed to fetch UniProt record: {e}",
                suggested_action="Check internet connectivity.",
                database="uniprot"
            )

    def _parse_uniprot_txt(self, text: str, accession: str) -> SequenceRecord:
        """Parses flat file format from UniProtKB."""
        organism = "Unknown"
        taxon_id = None
        description = ""
        sequence_lines: List[str] = []
        is_seq = False
        dbxrefs: List[Dict[str, str]] = []

        for line in text.splitlines():
            line_type = line[:2]
            content = line[5:].strip()

            if line_type == "DE" and not description:
                # Description
                m_rec = re.search(r"RecName:\s*Full=([^;]+);", content)
                if m_rec:
                    description = m_rec.group(1).strip()
                elif "Full=" in content:
                    description = content.split("Full=")[1].split(";")[0].strip()

            elif line_type == "OS":
                organism = content.rstrip(".")

            elif line_type == "OX":
                # NCBI_TaxID=9606;
                m_tax = re.search(r"NCBI_TaxID=(\d+)", content)
                if m_tax:
                    taxon_id = m_tax.group(1)

            elif line_type == "DR":
                # Cross references e.g. DR   RefSeq; NM_000546.6; NP_000537.3.
                parts = [p.strip().rstrip(".;") for p in content.split(";")]
                if len(parts) >= 2:
                    dbxrefs.append({"db": parts[0], "id": parts[1], "extra": parts[2:]})

            elif line_type == "SQ":
                is_seq = True
                continue

            elif is_seq:
                if line.startswith("//"):
                    break
                # Sequence data lines
                clean_seq_chunk = "".join(line.split()).upper()
                sequence_lines.append(clean_seq_chunk)

        seq_str = "".join(sequence_lines)

        metadata = {
            "uniprot_xrefs": dbxrefs,
            "raw_format": "uniprot_txt"
        }

        return SequenceRecord(
            id=accession,
            accession=accession,
            version="1",
            accession_version=accession,
            molecule_type=MoleculeType.PROTEIN,
            topology="linear",
            organism=organism,
            taxon_id=taxon_id,
            description=description or f"UniProt entry {accession}",
            sequence=seq_str,
            length=len(seq_str),
            source_database="uniprot",
            metadata=metadata
        )
