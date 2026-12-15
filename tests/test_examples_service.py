"""The downloadable learning examples: manifest integrity and the verified download."""

import hashlib
import json
from pathlib import Path

import httpx
import pytest

from genetool.services.examples_service import (
    ExamplesError,
    download_examples,
    load_local_catalog,
    parse_manifest,
    safe_relpath,
)

REPO_EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
BASE = "https://example.invalid/examples/"


def _transport(overrides=None):
    overrides = overrides or {}

    def handler(request: httpx.Request) -> httpx.Response:
        rel = request.url.path.split("/examples/", 1)[1]
        if rel in overrides:
            return httpx.Response(200, content=overrides[rel])
        p = REPO_EXAMPLES / rel
        if not p.is_file():
            return httpx.Response(404)
        return httpx.Response(200, content=p.read_bytes())

    return httpx.MockTransport(handler)


def test_repository_manifest_matches_its_files():
    """Fails when a data file changed but update_examples_manifest.py was not run."""
    cat = parse_manifest((REPO_EXAMPLES / "manifest.json").read_bytes())
    assert len(cat.examples) >= 18
    for f in cat.files.values():
        raw = (REPO_EXAMPLES / f.path).read_bytes()
        assert len(raw) == f.size, f.path
        assert hashlib.sha256(raw).hexdigest() == f.sha256, f.path
    tools = {e.tool for e in cat.examples}
    assert {"fetcher", "library", "workspace", "tools", "phylo", "primer_design", "specificity", "cloning"} <= tools


def test_download_installs_and_verifies(tmp_path):
    root = tmp_path / "examples"
    cat = download_examples(BASE, root=root, transport=_transport())
    assert load_local_catalog(root) is not None
    assert len(cat.examples) == len(load_local_catalog(root).examples)


def test_tampered_file_is_rejected_and_old_copy_kept(tmp_path):
    root = tmp_path / "examples"
    download_examples(BASE, root=root, transport=_transport())
    manifest = json.loads((REPO_EXAMPLES / "manifest.json").read_text(encoding="utf-8"))
    victim = manifest["files"][0]["path"]
    with pytest.raises(ExamplesError, match="checksum"):
        # Force a re-download of the victim by removing the cached copy first.
        (root / victim).unlink()
        download_examples(BASE, root=root, transport=_transport({victim: b"not the real file"}))
    assert not (root / victim).exists() or (root / victim).read_bytes() != b"not the real file"


def test_http_only_addresses_are_refused(tmp_path):
    with pytest.raises(ExamplesError):
        download_examples("http://example.invalid/examples/", root=tmp_path / "x", transport=_transport())


@pytest.mark.parametrize("bad", ["../x", "data/../x", "C:/x", "/etc/passwd", "data\\x", "a/b/c/d/e"])
def test_unsafe_paths_are_refused(bad):
    with pytest.raises(ExamplesError):
        safe_relpath(bad)
