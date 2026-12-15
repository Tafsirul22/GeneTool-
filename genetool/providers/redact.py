"""Keep credentials out of anything a person can see or copy.

NCBI requests carry the user's API key and contact e-mail as query
parameters. httpx puts the full URL into its exception messages, so an
unhandled error used to show both in an error dialog and in the log file.
"""

from __future__ import annotations

import re

# api_key=..., email=..., and their URL-encoded forms, up to the next separator.
_PARAM_RE = re.compile(r"(?i)\b(api_key|email|apikey|key)=([^&\s'\"<>]+)")


def redact_secrets(text: object) -> str:
    """Return ``text`` with credential query parameters and the stored
    NCBI key and e-mail replaced by ``[hidden]``."""
    s = str(text)
    s = _PARAM_RE.sub(lambda m: f"{m.group(1)}=[hidden]", s)
    for value in _stored_values():
        if value and len(value) >= 6:
            s = s.replace(value, "[hidden]")
            s = s.replace(value.replace("@", "%40"), "[hidden]")
    return s


def _stored_values() -> list[str]:
    try:
        from genetool.providers.credentials import get_ncbi_api_key, get_ncbi_email
        return [get_ncbi_api_key() or "", get_ncbi_email() or ""]
    except Exception:
        return []
