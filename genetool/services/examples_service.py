"""Learning examples, downloaded from GitHub on request and kept out of the installer.

The examples live in the repository's ``examples/`` folder: ``manifest.json``
describes each example and lists its data files with their SHA-256 digests.
The app downloads the manifest and the files over HTTPS into
``%LOCALAPPDATA%\\GeneTool\\examples``, checks every digest before keeping a
file, and never runs anything it downloads: an example only names which tool
to open and which inputs to fill in, and the GUI applies that through an
allow-list (see ``genetool.gui.examples_runner``).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional

from genetool.storage.paths import get_local_appdata_dir

#: Where the published examples live. Settings can point this elsewhere (a fork, a mirror).
DEFAULT_BASE_URL = "https://raw.githubusercontent.com/Tafsirul22/GeneTool-/master/examples/"
MANIFEST_NAME = "manifest.json"
SUPPORTED_SCHEMA = 1

_MAX_MANIFEST_BYTES = 1 * 1024 * 1024
_MAX_FILE_BYTES = 64 * 1024 * 1024
_MAX_TOTAL_BYTES = 256 * 1024 * 1024
_SAFE_PART = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+\-]*$")


class ExamplesError(RuntimeError):
    """A problem the user can act on (offline, bad manifest, checksum mismatch)."""


@dataclass(frozen=True)
class ExampleFile:
    path: str
    sha256: str
    size: int


@dataclass
class Example:
    id: str
    title: str
    tool: str
    tool_label: str
    summary: str
    learn: List[str]
    steps: List[str]
    files: List[str]
    action: Dict
    level: str = "Beginner"
    minutes: int = 5
    needs_internet: bool = False
    source: str = ""


@dataclass
class ExamplesCatalog:
    version: str
    examples: List[Example]
    files: Dict[str, ExampleFile] = field(default_factory=dict)

    def for_tool(self, tool: str) -> List[Example]:
        return [e for e in self.examples if e.tool == tool]

    def by_id(self, example_id: str) -> Optional[Example]:
        return next((e for e in self.examples if e.id == example_id), None)


# --------------------------------------------------------------------------- paths


def examples_root() -> Path:
    root = get_local_appdata_dir() / "examples"
    root.mkdir(parents=True, exist_ok=True)
    return root


def safe_relpath(rel: str) -> Path:
    """Turns a manifest path into a relative Path, refusing anything that could escape the folder."""
    if not isinstance(rel, str) or not rel or rel.startswith(("/", "\\")) or "\\" in rel or ":" in rel:
        raise ExamplesError(f"Unsafe file path in examples manifest: {rel!r}")
    parts = rel.split("/")
    if len(parts) > 4 or any(not _SAFE_PART.match(p) or p in (".", "..") for p in parts):
        raise ExamplesError(f"Unsafe file path in examples manifest: {rel!r}")
    return Path(*parts)


def local_file(rel: str, root: Optional[Path] = None) -> Path:
    return (root or examples_root()) / safe_relpath(rel)


# --------------------------------------------------------------------------- manifest


def parse_manifest(data: bytes) -> ExamplesCatalog:
    if len(data) > _MAX_MANIFEST_BYTES:
        raise ExamplesError("The examples manifest is unexpectedly large; refusing it.")
    try:
        raw = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ExamplesError(f"The examples manifest is not valid JSON: {e}") from e
    if not isinstance(raw, dict) or raw.get("schema") != SUPPORTED_SCHEMA:
        raise ExamplesError(
            "These examples were made for a different GeneTool version. Update GeneTool to use them."
        )

    files: Dict[str, ExampleFile] = {}
    total = 0
    for f in raw.get("files", []):
        rel = str(f.get("path", ""))
        safe_relpath(rel)
        sha = str(f.get("sha256", "")).lower()
        size = int(f.get("size", -1))
        if not re.fullmatch(r"[0-9a-f]{64}", sha) or not (0 <= size <= _MAX_FILE_BYTES):
            raise ExamplesError(f"The examples manifest lists {rel!r} without a valid checksum or size.")
        files[rel] = ExampleFile(rel, sha, size)
        total += size
    if total > _MAX_TOTAL_BYTES:
        raise ExamplesError("The examples are larger than GeneTool allows; refusing them.")

    examples: List[Example] = []
    for e in raw.get("examples", []):
        ex = Example(
            id=str(e["id"]),
            title=str(e["title"]),
            tool=str(e["tool"]),
            tool_label=str(e.get("tool_label", e["tool"])),
            summary=str(e.get("summary", "")),
            learn=[str(x) for x in e.get("learn", [])],
            steps=[str(x) for x in e.get("steps", [])],
            files=[str(x) for x in e.get("files", [])],
            action=dict(e.get("action", {})),
            level=str(e.get("level", "Beginner")),
            minutes=int(e.get("minutes", 5)),
            needs_internet=bool(e.get("needs_internet", False)),
            source=str(e.get("source", "")),
        )
        missing = [p for p in ex.files if p not in files]
        if missing:
            raise ExamplesError(f"Example {ex.id!r} uses files the manifest does not list: {missing}")
        examples.append(ex)
    return ExamplesCatalog(version=str(raw.get("version", "?")), examples=examples, files=files)


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_local_catalog(root: Optional[Path] = None) -> Optional[ExamplesCatalog]:
    """The downloaded catalogue, if it is complete and every file still matches its checksum."""
    root = root or examples_root()
    mf = root / MANIFEST_NAME
    if not mf.exists():
        return None
    try:
        cat = parse_manifest(mf.read_bytes())
    except ExamplesError:
        return None
    for f in cat.files.values():
        p = local_file(f.path, root)
        if not p.exists() or p.stat().st_size != f.size:
            return None
    return cat


# --------------------------------------------------------------------------- download


def _get(client, url: str, limit: int) -> bytes:
    with client.stream("GET", url) as resp:
        if resp.status_code == 404:
            raise ExamplesError(f"Not found on the examples server: {url}")
        resp.raise_for_status()
        buf = bytearray()
        for chunk in resp.iter_bytes():
            buf.extend(chunk)
            if len(buf) > limit:
                raise ExamplesError(f"{url} is larger than expected; refusing it.")
        return bytes(buf)


def download_examples(
    base_url: str = DEFAULT_BASE_URL,
    progress: Optional[Callable[[float, str], None]] = None,
    is_cancelled: Optional[Callable[[], bool]] = None,
    root: Optional[Path] = None,
    timeout: float = 30.0,
    transport=None,
) -> ExamplesCatalog:
    """Downloads the manifest and every example file, verifying each SHA-256.

    Files already present with the right checksum are kept, so a second run
    only fetches what changed. Nothing replaces the existing copy until every
    file has arrived and verified.
    """
    import httpx

    if not base_url.lower().startswith("https://"):
        raise ExamplesError("The examples address must start with https://")
    base = base_url if base_url.endswith("/") else base_url + "/"
    root = root or examples_root()
    staging = root.parent / (root.name + ".incoming")
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True, exist_ok=True)

    def say(pct: float, msg: str) -> None:
        if progress:
            progress(pct, msg)

    try:
        with httpx.Client(timeout=timeout, follow_redirects=True, transport=transport,
                          headers={"User-Agent": "GeneTool-examples"}) as client:
            say(2.0, "Downloading the examples list...")
            try:
                manifest_bytes = _get(client, base + MANIFEST_NAME, _MAX_MANIFEST_BYTES)
            except httpx.HTTPError as e:
                raise ExamplesError(
                    "Could not reach the examples server. Check your internet connection and try again.\n\n"
                    f"Details: {e}"
                ) from e
            cat = parse_manifest(manifest_bytes)
            files = list(cat.files.values())
            for i, f in enumerate(files, 1):
                if is_cancelled and is_cancelled():
                    raise ExamplesError("Download cancelled.")
                dest = local_file(f.path, staging)
                dest.parent.mkdir(parents=True, exist_ok=True)
                have = local_file(f.path, root)
                if have.exists() and have.stat().st_size == f.size and sha256_of(have) == f.sha256:
                    shutil.copy2(have, dest)
                else:
                    say(5.0 + 90.0 * (i - 1) / max(1, len(files)), f"Downloading {f.path} ({i}/{len(files)})...")
                    try:
                        data = _get(client, base + f.path, f.size + 1)
                    except httpx.HTTPError as e:
                        raise ExamplesError(f"Download of {f.path} failed: {e}") from e
                    if hashlib.sha256(data).hexdigest() != f.sha256:
                        raise ExamplesError(
                            f"{f.path} did not match its published checksum, so it was discarded."
                        )
                    dest.write_bytes(data)
            (staging / MANIFEST_NAME).write_bytes(manifest_bytes)

        say(97.0, "Installing examples...")
        old = root.parent / (root.name + ".old")
        if old.exists():
            shutil.rmtree(old, ignore_errors=True)
        if root.exists():
            os.replace(root, old)
        os.replace(staging, root)
        shutil.rmtree(old, ignore_errors=True)
        say(100.0, f"{len(cat.examples)} examples ready.")
        return cat
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)


def install_from_folder(src: Path, root: Optional[Path] = None) -> ExamplesCatalog:
    """Installs examples from a local copy of the repository's examples/ folder (offline use)."""
    src = Path(src)
    cat = parse_manifest((src / MANIFEST_NAME).read_bytes())
    for f in cat.files.values():
        p = local_file(f.path, src)
        if not p.exists() or sha256_of(p) != f.sha256:
            raise ExamplesError(f"{f.path} is missing or does not match its checksum in {src}.")
    root = root or examples_root()
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    shutil.copy2(src / MANIFEST_NAME, root / MANIFEST_NAME)
    for f in cat.files.values():
        dest = local_file(f.path, root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(local_file(f.path, src), dest)
    return cat
