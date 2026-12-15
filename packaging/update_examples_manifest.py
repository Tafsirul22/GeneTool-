"""Refreshes the checksum list in examples/manifest.json.

Run this after adding, changing or removing any example file:

    python packaging/update_examples_manifest.py

It lists every file the examples use, with its size and SHA-256, so the app
can verify each download. It fails if an example names a file that is missing.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "examples"


def main() -> int:
    mf = ROOT / "manifest.json"
    data = json.loads(mf.read_text(encoding="utf-8"))
    used = sorted({p for ex in data["examples"] for p in ex.get("files", [])})
    entries, missing = [], []
    for rel in used:
        p = ROOT / rel
        if not p.is_file():
            missing.append(rel)
            continue
        raw = p.read_bytes()
        entries.append({"path": rel, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})
    if missing:
        print("Missing example files:", *missing, sep="\n  ")
        return 1
    ids = [ex["id"] for ex in data["examples"]]
    if len(ids) != len(set(ids)):
        print("Duplicate example ids.")
        return 1
    data["files"] = entries
    mf.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    unused = sorted(str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / "data").rglob("*")
                    if p.is_file() and str(p.relative_to(ROOT)).replace("\\", "/") not in used)
    print(f"{len(data['examples'])} examples, {len(entries)} files, "
          f"{sum(e['size'] for e in entries) / 1024:.0f} KiB")
    if unused:
        print("Not used by any example (consider removing):", *unused, sep="\n  ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
