"""Writes THIRD_PARTY_NOTICES.md from genetool.credits.

The credits list is the source of truth, so running this after a dependency
changes keeps the shipped notices honest. Run from the repository root.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from genetool.credits import DATA_SOURCES, ENGINES  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    out = [
        "# Third-Party Notices and Acknowledgements",
        "",
        "GeneTool is built on the open source projects below. Each is used under",
        "its own licence, and each keeps its own copyright. This file is generated",
        "by `packaging/generate_notices.py` from `genetool/credits.py`, so it names",
        "the versions GeneTool actually ships.",
        "",
        "## Libraries",
        "",
        "| Project | Version | What it does in GeneTool | Licence | Home |",
        "| --- | --- | --- | --- | --- |",
    ]
    for e in ENGINES:
        out.append(f"| {e.name} | {e.version() or 'n/a'} | {e.what} | {e.licence} | <{e.url}> |")

    out += [
        "",
        "## Data sources",
        "",
        "GeneTool retrieves data from the public services below. It sends only the",
        "query you make and the contact e-mail you configure, as those services ask",
        "of automated clients. The data itself remains subject to each service's",
        "own terms.",
        "",
        "| Service | Used for | Terms |",
        "| --- | --- | --- |",
    ]
    for name, what, url in DATA_SOURCES:
        out.append(f"| {name} | {what} | <{url}> |")

    out += [
        "",
        "## Licence obligations GeneTool must meet",
        "",
        "- **Primer3 (`primer3-py`) is GPL-2.0-or-later.** A build that bundles it is",
        "  a combined work, so the binary GeneTool distributes is offered under",
        "  GPL-3.0 (taken under the \"or later\" option, which is compatible with the",
        "  Apache-2.0 terms on GeneTool's own code). Anyone who receives that binary",
        "  is entitled to the corresponding source.",
        "- **Qt for Python (PySide6) is LGPL-3.0.** Recipients must be able to",
        "  replace the Qt libraries. GeneTool ships Qt as separate library files",
        "  rather than statically linked, and the source is available from the Qt",
        "  Project.",
        "- GeneTool's own source code is offered under the Apache License 2.0; see",
        "  `LICENSE` and `NOTICE`.",
        "",
        "## Name and mark",
        "",
        "The Apache-2.0 licence covers the code. It does not grant rights in the",
        "name \"GeneTool\" or in the GeneTool mark and wordmark. A modified or",
        "redistributed copy must not present itself as GeneTool or use its mark",
        "without permission from the copyright holder.",
        "",
    ]
    (ROOT / "THIRD_PARTY_NOTICES.md").write_text("\n".join(out), encoding="utf-8")
    print(f"wrote THIRD_PARTY_NOTICES.md: {len(ENGINES)} libraries, {len(DATA_SOURCES)} data sources")


if __name__ == "__main__":
    main()
