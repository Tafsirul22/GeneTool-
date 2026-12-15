"""NCBI Entrez E-utilities provider (esearch, esummary, efetch, elink) with defused XML, backoff, and size guards."""

from __future__ import annotations
import logging
import random
import time
from typing import Any, Dict, List, Optional, Tuple
import defusedxml.ElementTree as ET
import httpx
from genetool.core.models import (
    CandidateOption,
    ErrorCode,
    MoleculeType,
    SequenceRecord,
    TargetChoice,
)
from genetool.core.parsers import GenBankParser
from genetool.providers.base import BaseProvider, FetchResult, TokenBucketRateLimiter
from genetool.providers.credentials import get_ncbi_api_key, get_ncbi_email
from genetool.providers.redact import redact_secrets

logger = logging.getLogger(__name__)


class MissingNcbiContactError(RuntimeError):
    """Raised when a request would go to NCBI without the user's own address.

    NCBI's usage policy requires a working contact address, and the rate limit
    is applied per-identity, so a shared placeholder would make one user's
    traffic everyone's problem.
    """

NCBI_BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
DEFAULT_TOOL = "GeneTool"
DEFAULT_LARGE_THRESHOLD_BYTES = 50 * 1024 * 1024  # 50 MB


class NCBIProvider(BaseProvider):
    """Robust NCBI Entrez provider with rate limiting, secure credentials, and defused XML."""

    def __init__(
        self,
        email: Optional[str] = None,
        tool: str = DEFAULT_TOOL,
        large_record_threshold_bytes: int = DEFAULT_LARGE_THRESHOLD_BYTES,
        client: Optional[httpx.Client] = None,
    ):
        self._email_override = email
        self.tool = tool
        self.large_threshold = large_record_threshold_bytes
        self.rate_limiter = TokenBucketRateLimiter(requests_per_second=3.0)
        self._update_rate_limit()

        self.client = client or httpx.Client(
            timeout=httpx.Timeout(30.0, connect=10.0),
            follow_redirects=True,
            verify=True
        )

    def _update_rate_limit(self) -> None:
        key = get_ncbi_api_key()
        if key:
            self.rate_limiter.set_rate(10.0)
        else:
            self.rate_limiter.set_rate(3.0)

    @property
    def email(self) -> Optional[str]:
        """The contact address sent to NCBI: the caller's, else the user's own."""
        return self._email_override or get_ncbi_email()

    def _get_base_params(self) -> Dict[str, str]:
        email = self.email
        if not email or "@" not in email:
            raise MissingNcbiContactError(
                "NCBI requires a contact e-mail address on every request. "
                "Add yours under Settings > NCBI Access before fetching."
            )
        params = {
            "tool": self.tool,
            "email": email,
        }
        key = get_ncbi_api_key()
        if key:
            params["api_key"] = key
        return params

    def _request_with_backoff(
        self,
        endpoint: str,
        params: Dict[str, Any],
        method: str = "GET",
        data: Optional[Dict[str, Any]] = None,
        max_retries: int = 4
    ) -> httpx.Response:
        """Executes HTTP request respecting rate limits and exponential backoff with jitter.

        ``endpoint`` is the E-utility name ("efetch", "esearch", ...). A full
        URL or a name ending in ".fcgi" is accepted too: several callers once
        passed the full address, which produced ".../eutils/https://.../efetch.fcgi.fcgi"
        and a 400 from NCBI.
        """
        endpoint = endpoint.strip().rstrip("/").rsplit("/", 1)[-1]
        if endpoint.endswith(".fcgi"):
            endpoint = endpoint[: -len(".fcgi")]
        url = f"{NCBI_BASE_URL}/{endpoint}.fcgi"
        all_params = {**self._get_base_params(), **params}

        for attempt in range(max_retries + 1):
            self.rate_limiter.acquire()
            try:
                if method.upper() == "POST":
                    resp = self.client.post(url, data={**all_params, **(data or {})})
                else:
                    resp = self.client.get(url, params=all_params)

                # Check HTTP status
                if resp.status_code == 200:
                    return resp

                if resp.status_code == 429:
                    # Rate limited: honour Retry-After if present
                    retry_after = resp.headers.get("Retry-After")
                    sleep_time = float(retry_after) if retry_after and retry_after.isdigit() else (2.0 ** attempt) + random.uniform(0.1, 0.5)
                    logger.warning(f"NCBI rate limited (429). Retrying in {sleep_time:.2f}s...")
                    time.sleep(sleep_time)
                    continue

                if resp.status_code in (500, 502, 503, 504):
                    sleep_time = (2.0 ** attempt) + random.uniform(0.1, 0.8)
                    logger.warning(f"NCBI server error ({resp.status_code}). Retrying in {sleep_time:.2f}s...")
                    time.sleep(sleep_time)
                    continue

                # Non-retryable HTTP error. httpx's own message contains the full
                # URL, including the API key and e-mail, so build our own.
                detail = " ".join(resp.text.split())[:300] if resp.text else ""
                msg = (f"NCBI rejected the {endpoint} request (HTTP {resp.status_code}). "
                       + (f"NCBI said: {detail}" if detail else "Check the accession and try again."))
                raise httpx.HTTPStatusError(redact_secrets(msg), request=resp.request, response=resp)

            except (httpx.ConnectError, httpx.ConnectTimeout) as e:
                if attempt == max_retries:
                    raise e
                time.sleep((2.0 ** attempt) + random.uniform(0.1, 0.5))
            except (httpx.ReadTimeout, httpx.WriteTimeout) as e:
                if attempt == max_retries:
                    raise e
                time.sleep((2.0 ** attempt) + random.uniform(0.1, 0.5))

        raise httpx.RequestError(f"Exceeded {max_retries} retries connecting to NCBI {endpoint}")

    def esearch(self, db: str, term: str) -> List[str]:
        """Performs esearch query and returns list of primary UIDs using defusedxml."""
        params = {"db": db, "term": term, "retmode": "xml"}
        resp = self._request_with_backoff("esearch", params)
        root = ET.fromstring(resp.content)
        id_list = [elem.text for elem in root.findall(".//IdList/Id") if elem.text]
        return id_list

    def esummary(self, db: str, uid_or_acc: str) -> Dict[str, Any]:
        """Fetches document summary for an accession or UID."""
        params = {"db": db, "id": uid_or_acc, "retmode": "xml"}
        resp = self._request_with_backoff("esummary", params)
        root = ET.fromstring(resp.content)

        summary_data: Dict[str, Any] = {}
        doc_sum = root.find(".//DocSum")
        if doc_sum is not None:
            for item in doc_sum.findall("./Item"):
                name = item.attrib.get("Name")
                if name:
                    summary_data[name] = item.text

        return summary_data

    def check_record_size(self, accession: str) -> Optional[int]:
        """Checks sequence length via esummary before downloading large records."""
        try:
            # Determine database
            db = "protein" if any(accession.upper().startswith(p) for p in ["NP_", "XP_", "WP_", "YP_", "AP_"]) else "nuccore"
            summary = self.esummary(db, accession)
            length_str = summary.get("Length")
            if length_str and length_str.isdigit():
                return int(length_str)
        except Exception as e:
            logger.debug(f"Could not pre-check record size: {e}")
        return None

    def fetch_record(
        self,
        accession: str,
        target_choice: TargetChoice = TargetChoice.AUTO,
        seq_start: Optional[int] = None,
        seq_stop: Optional[int] = None,
        strand: Optional[int] = None,
        force_large_download: bool = False,
    ) -> FetchResult:
        """Fetches sequence record from NCBI, enforcing size guard and parsing features."""
        clean_acc = accession.strip()

        # Database selection
        is_protein = any(clean_acc.upper().startswith(p) for p in ["NP_", "XP_", "WP_", "YP_", "AP_"])
        db = "protein" if is_protein else "nuccore"

        # Check size guard if whole download requested
        if seq_start is None and seq_stop is None and not force_large_download:
            record_len = self.check_record_size(clean_acc)
            # Estimate bytes: GenBank file is typically ~2-3x sequence length in bases
            if record_len and (record_len > 20_000_000 or (record_len * 2) > self.large_threshold):
                return FetchResult(
                    success=False,
                    error_code=ErrorCode.TOO_LARGE,
                    error_message=f"Record '{clean_acc}' length is {record_len:,} bp (> {self.large_threshold // (1024*1024)} Mb threshold).",
                    suggested_action=(
                        "Download a specific sub-region (specify seq_start and seq_stop), "
                        "extract an annotated gene, or confirm full download."
                    ),
                    size_bytes=record_len,
                    is_too_large=True,
                    database="ncbi"
                )

        # Prepare efetch parameters
        params: Dict[str, Any] = {
            "db": db,
            "id": clean_acc,
            "rettype": "gbwithparts" if db == "nuccore" else "gp",
            "retmode": "text"
        }

        if seq_start is not None and seq_stop is not None:
            # NCBI efetch uses 1-based coordinates: seq_start and seq_stop
            # Convert internal 0-based to 1-based
            params["seq_start"] = seq_start + 1
            params["seq_stop"] = seq_stop
            if strand == -1:
                params["strand"] = 2  # 2 for reverse strand in NCBI eutils
            elif strand == 1:
                params["strand"] = 1

        try:
            resp = self._request_with_backoff("efetch", params)
            raw_text = resp.text
            raw_bytes = resp.content

            if not raw_text.strip() or "Error occurred" in raw_text or "cannot be found" in raw_text.lower():
                return FetchResult(
                    success=False,
                    error_code=ErrorCode.NOT_FOUND,
                    error_message=f"Accession '{clean_acc}' was not found in NCBI {db}.",
                    suggested_action="Verify the accession number and version.",
                    database="ncbi"
                )

            # Parse GenBank flat file
            records = GenBankParser.parse_string(raw_text)
            if not records:
                return FetchResult(
                    success=False,
                    error_code=ErrorCode.PARSE_ERROR,
                    error_message=f"Failed to parse GenBank record from NCBI response for '{clean_acc}'.",
                    suggested_action="Check NCBI server response or contact administrator.",
                    database="ncbi"
                )

            rec = records[0]
            rec.source_database = "ncbi"
            filename = f"{rec.accession_version}.gb"
            rec.raw_filename = filename

            return FetchResult(
                success=True,
                record=rec,
                raw_bytes=raw_bytes,
                raw_filename=filename,
                size_bytes=len(raw_bytes),
                database="ncbi"
            )

        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return FetchResult(
                    success=False,
                    error_code=ErrorCode.NOT_FOUND,
                    error_message=f"NCBI returned 404 Not Found for accession '{clean_acc}'.",
                    suggested_action="Check accession spelling.",
                    database="ncbi"
                )
            elif e.response.status_code == 429:
                return FetchResult(
                    success=False,
                    error_code=ErrorCode.RATE_LIMITED,
                    error_message="NCBI request rate limit exceeded.",
                    suggested_action="Add an NCBI API key in Settings to increase limit to 10 req/s.",
                    database="ncbi"
                )
            else:
                return FetchResult(
                    success=False,
                    error_code=ErrorCode.ENDPOINT_UNAVAILABLE,
                    error_message=f"NCBI HTTP error {e.response.status_code}: {e}",
                    suggested_action="Try again later or check NCBI server status.",
                    database="ncbi"
                )
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as e:
            return FetchResult(
                success=False,
                error_code=ErrorCode.NETWORK_FAILURE,
                error_message=f"Network connection failed: {e}",
                suggested_action="Verify internet connection and Windows proxy settings.",
                database="ncbi"
            )
        except Exception as e:
            return FetchResult(
                success=False,
                error_code=ErrorCode.PARSE_ERROR,
                error_message=f"Unexpected error processing NCBI response: {e}",
                suggested_action="Review logs or submit bug report.",
                database="ncbi"
            )
