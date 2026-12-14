"""Tests for NCBI and UniProt providers with recorded and mock HTTP fixtures."""

from pathlib import Path
import httpx
import pytest
from genetool.core.models import ErrorCode, TargetChoice
from genetool.providers.ncbi import NCBIProvider
from genetool.providers.resolution import ResolutionPolicy
from genetool.providers.uniprot import UniProtProvider


class TestProvidersWithRecordedFixtures:

    def test_ncbi_mock_success(self):
        sample_path = Path("samples") / "NM_000546.6.gb"
        if not sample_path.exists():
            pytest.skip("Sample file missing")
        sample_gb = sample_path.read_text(encoding="utf-8")

        def mock_handler(request: httpx.Request) -> httpx.Response:
            url_str = str(request.url)
            if "efetch.fcgi" in url_str:
                return httpx.Response(200, text=sample_gb)
            elif "esummary.fcgi" in url_str:
                xml = "<eSummaryResult><DocSum><Item Name='Length'>2512</Item></DocSum></eSummaryResult>"
                return httpx.Response(200, text=xml)
            return httpx.Response(404)

        transport = httpx.MockTransport(mock_handler)
        client = httpx.Client(transport=transport)
        prov = NCBIProvider(email="tests@genetool.invalid", client=client)

        res = prov.fetch_record("NM_000546.6")
        assert res.success is True
        assert res.record is not None
        assert res.record.accession == "NM_000546"
        assert res.record.length == 2512

    def test_ncbi_mock_404(self):
        def mock_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(404)

        transport = httpx.MockTransport(mock_handler)
        client = httpx.Client(transport=transport)
        prov = NCBIProvider(email="tests@genetool.invalid", client=client)

        res = prov.fetch_record("NM_999999999.1")
        assert res.success is False
        assert res.error_code == ErrorCode.NOT_FOUND

    def test_large_record_guard(self):
        # Return Length = 60,000,000 (> 50 Mb threshold)
        def mock_handler(request: httpx.Request) -> httpx.Response:
            if "esummary.fcgi" in str(request.url):
                xml = "<eSummaryResult><DocSum><Item Name='Length'>60000000</Item></DocSum></eSummaryResult>"
                return httpx.Response(200, text=xml)
            return httpx.Response(200, text="Mock full chromosome")

        transport = httpx.MockTransport(mock_handler)
        client = httpx.Client(transport=transport)
        prov = NCBIProvider(email="tests@genetool.invalid", client=client, large_record_threshold_bytes=50 * 1024 * 1024)

        # Without force_large_download, fetch should be intercepted by guard
        res = prov.fetch_record("NC_000001.11")
        assert res.success is False
        assert res.error_code == ErrorCode.TOO_LARGE
        assert res.is_too_large is True
        assert "threshold" in res.error_message.lower()

    def test_uniprot_mock_success(self):
        sample_path = Path("samples") / "P01308.txt"
        if not sample_path.exists():
            pytest.skip("UniProt sample missing")
        sample_txt = sample_path.read_text(encoding="utf-8")

        def mock_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, text=sample_txt)

        transport = httpx.MockTransport(mock_handler)
        client = httpx.Client(transport=transport)
        prov = UniProtProvider(client=client)

        res = prov.fetch_record("P01308")
        assert res.success is True
        assert res.record is not None
        assert res.record.accession == "P01308"
        assert len(res.record.sequence) > 0
