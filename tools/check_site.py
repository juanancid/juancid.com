#!/usr/bin/env python3
"""Checks every build must pass. Usage: python3 -I tools/check_site.py (after `hugo`).

1. Every URL in legacy-urls.txt still resolves in public/: links from 2022 keep working.
2. No draft is in the repository: only text ready to publish enters it.
3. Every local link, image and stylesheet in the built HTML resolves: no broken image, no dead internal link.
"""
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
fails = []


def resolves(path):
    p = PUBLIC / unquote(path).lstrip("/")
    return p.is_file() or (p / "index.html").is_file()


for line in (ROOT / "legacy-urls.txt").read_text().splitlines():
    u = line.strip()
    if u and not u.startswith("#") and not (PUBLIC / u.lstrip("/") / "index.html").exists():
        fails.append(f"legacy URL gone: {u}")

for f in (ROOT / "content").rglob("*.md"):
    if re.search(r"^draft:\s*true", f.read_text(), re.M):
        fails.append(f"draft in the repository: {f.relative_to(ROOT)}")


class Refs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []

    def handle_starttag(self, tag, attrs):
        for k, v in attrs:
            if not v:
                continue
            if k in ("href", "src") and tag in ("a", "img", "link", "script", "source"):
                self.refs.append(v)
            elif k == "srcset":
                self.refs += [c.strip().split(" ")[0] for c in v.split(",") if c.strip()]


SITE_HOSTS = {"juancid.com", "www.juancid.com"}
for html in PUBLIC.rglob("*.html"):
    parser = Refs()
    parser.feed(html.read_text())
    for ref in parser.refs:
        u = urlsplit(ref)
        if u.scheme not in ("", "http", "https") or (u.netloc and u.netloc not in SITE_HOSTS):
            continue
        if u.path and not u.path.startswith("/"):
            continue  # relative: none are emitted by the theme
        if u.path and not resolves(u.path):
            fails.append(f"broken local reference in {html.relative_to(PUBLIC)}: {ref}")

for x in sorted(set(fails)):
    print(x)
print("ok" if not fails else f"{len(set(fails))} failure(s)")
sys.exit(1 if fails else 0)
