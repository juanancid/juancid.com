#!/usr/bin/env python3
"""Parity checks between the WordPress export and the Hugo build in public/.

Migration check, run once against the WordPress exports (kept outside this repository).
Usage: python3 -I tools/check_parity.py <export>.xml <wordpress-sitemap>.xml
1. Every URL in WordPress's sitemap, every term with published posts, and every alias resolves in public/.
2. Each published post's visible text equals the original's (whitespace and markup ignored).
3. Every /wp-content/uploads/ path referenced in public/ exists.
"""
import html
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUB = ROOT / "public"
NS = {"wp": "http://wordpress.org/export/1.2/", "content": "http://purl.org/rss/1.0/modules/content/"}


class Text(HTMLParser):
    def __init__(self, scope=None):
        super().__init__(convert_charrefs=True)
        self.parts, self.scope, self.depth, self.skip = [], scope, 0 if scope else 1, 0

    def handle_starttag(self, tag, attrs):
        if self.scope and tag == self.scope:
            self.depth += 1
        if tag in ("script", "style", "h1", "time"):
            self.skip += 1

    def handle_endtag(self, tag):
        if self.scope and tag == self.scope:
            self.depth -= 1
        if tag in ("script", "style", "h1", "time"):
            self.skip -= 1

    def handle_data(self, d):
        if self.depth > 0 and not self.skip:
            self.parts.append(d)


def norm(s):
    s = unicodedata.normalize("NFC", html.unescape(s))
    s = re.sub(r"https?://www\.youtube\.com/watch\?v=\S+", "", s)  # embeds: URL text vs player
    return re.sub(r"\s+", "", s)


def exists(path):
    p = PUB / path.lstrip("/")
    return (p / "index.html").exists() or (p.is_file())


def main(wxr, sitemap):
    fails = 0
    urls = re.findall(r"<url><loc>https?://[^/]+([^<]*)</loc>", Path(sitemap).read_text())
    root = ET.parse(wxr).getroot()
    t = lambda i, k: i.findtext(k, namespaces=NS) or ""
    for i in root.findall("channel/item"):
        if t(i, "wp:post_type") == "post" and t(i, "wp:status") == "publish":
            for c in i.findall("category"):
                base = "category" if c.get("domain") == "category" else "tag"
                urls.append(f"/{base}/{c.get('nicename')}/")
    urls = list(dict.fromkeys(urls))
    urls += ["/2024/10/08/659/", "/index.xml", "/sitemap.xml"]
    missing = [u for u in urls if not exists(u or "/")]
    print(f"URLs: {len(urls) - len(missing)}/{len(urls)} resolve")
    for u in missing:
        print("  MISSING", u)
    fails += len(missing)

    checked = 0
    for i in root.findall("channel/item"):
        if t(i, "wp:post_type") != "post" or t(i, "wp:status") != "publish":
            continue
        path = re.sub(r"^https?://[^/]+", "", t(i, "link"))
        if path.endswith("/659/"):
            path = "/2024/10/08/explorando-las-tecnicas-de-productividad/"
        src = re.sub(r"<!--.*?-->", "", t(i, "content:encoded"), flags=re.S)
        a = Text(); a.feed(src)
        out = PUB / path.lstrip("/") / "index.html"
        b = Text("article"); b.feed(out.read_text())
        x, y = norm("".join(a.parts)), norm("".join(b.parts))
        checked += 1
        if x != y:
            fails += 1
            k = next((n for n in range(min(len(x), len(y))) if x[n] != y[n]), min(len(x), len(y)))
            print(f"  TEXT DIFF {path}\n    wp:   …{x[max(0, k - 40):k + 40]}\n    hugo: …{y[max(0, k - 40):k + 40]}")
    print(f"Text: {checked} posts compared")

    refs = set()
    for f in PUB.rglob("*.html"):
        refs |= set(re.findall(r'/wp-content/uploads/[^"\'\s)?]+', f.read_text()))
    absent = [r for r in sorted(refs) if not (PUB / r.lstrip("/")).exists()]
    print(f"Media: {len(refs) - len(absent)}/{len(refs)} referenced files present")
    for r in absent:
        print("  MISSING", r)
    fails += len(absent)
    print("FAILURES:", fails)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main(*sys.argv[1:3])
