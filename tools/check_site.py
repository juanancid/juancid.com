#!/usr/bin/env python3
"""Checks every build must pass. Usage: python3 -I tools/check_site.py (after `hugo`).

1. Every URL in legacy-urls.txt still resolves in public/: links from 2022 keep working.
2. No draft is in the repository: only text ready to publish enters it.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
fails = []
for line in (ROOT / "legacy-urls.txt").read_text().splitlines():
    u = line.strip()
    if u and not u.startswith("#") and not (ROOT / "public" / u.lstrip("/") / "index.html").exists():
        fails.append(f"legacy URL gone: {u}")
for f in (ROOT / "content").rglob("*.md"):
    if re.search(r"^draft:\s*true", f.read_text(), re.M):
        fails.append(f"draft in the repository: {f.relative_to(ROOT)}")
for x in fails:
    print(x)
print("ok" if not fails else f"{len(fails)} failure(s)")
sys.exit(1 if fails else 0)
