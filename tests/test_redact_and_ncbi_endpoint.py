"""Credentials never reach error text, and E-utility addresses are built once."""

import httpx
import pytest

from genetool.providers.ncbi import NCBIProvider
from genetool.providers.redact import redact_secrets


def test_redacts_key_and_email_query_parameters():
    url = ("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?tool=GeneTool"
           "&email=someone%40example.org&api_key=0123456789abcdef0123&db=nuccore")
    out = redact_secrets(f"Client error '400 Bad Request' for url '{url}'")
    assert "someone" not in out and "0123456789abcdef" not in out
    assert "api_key=[hidden]" in out and "email=[hidden]" in out
    assert "db=nuccore" in out


@pytest.mark.parametrize("endpoint", [
    "efetch",
    "efetch.fcgi",
    "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
])
def test_endpoint_forms_resolve_to_one_url(endpoint, monkeypatch):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url).split("?")[0])
        return httpx.Response(200, text="LOCUS ok")

    p = NCBIProvider(email="tester@example.org")
    p.client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(p.rate_limiter, "acquire", lambda *a, **k: None)
    p._request_with_backoff(endpoint, {"db": "nuccore", "id": "X"})
    assert seen == ["https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"]


def test_http_error_message_hides_credentials(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, text="Error: bad id")

    p = NCBIProvider(email="tester@example.org")
    p.client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(p.rate_limiter, "acquire", lambda *a, **k: None)
    with pytest.raises(httpx.HTTPStatusError) as exc:
        p._request_with_backoff("efetch", {"db": "nuccore", "id": "X", "api_key": "0123456789abcdef0123"})
    text = str(exc.value)
    assert "HTTP 400" in text and "bad id" in text
    assert "0123456789abcdef" not in text and "tester@example.org" not in text and "tester%40" not in text
