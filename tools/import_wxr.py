#!/usr/bin/env python3
"""One-shot import of the WordPress.com export (WXR 1.2) into Hugo content.

Usage: python3 -I tools/import_wxr.py <export>.xml <media-export>.tar
Writes content/posts/, content/<pages>.md, the taxonomy _index.md files, and the media the
published content uses under static/wp-content/uploads/. Idempotent: rewrites them.
Only published posts and pages enter: no drafts, comments, contact-form messages, trash,
unused terms or unused media. The exports themselves never live inside this repository.
"""
import html
import json
import re
import sys
import tarfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

NS = {
    "wp": "http://wordpress.org/export/1.2/",
    "content": "http://purl.org/rss/1.0/modules/content/",
}
ROOT = Path(__file__).resolve().parent.parent
HOSTS = r"https?://(?:juancidcom\.wordpress\.com|juancid\.com|juancidcom\.files\.wordpress\.com)"
# A post published with a numeric slug takes its title's slug; the old URL redirects.
SLUG_FIX = {"659": "explorando-las-tecnicas-de-productividad"}


def fix_url(u):
    u = html.unescape(u)
    m = re.match(HOSTS + r"(/wp-content/uploads/[^?#]+)", u)
    if m:
        return m.group(1)
    m = re.match(HOSTS + r"(/.*)?$", u)
    if m:
        return m.group(1) or "/"
    return u


class MD(HTMLParser):
    """Narrow HTML→Markdown for the block set this blog uses."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []          # stack of buffers
        self.lists = []        # stack of ["ul"|"ol", counter]
        self.links = []
        self.pre = False
        self.pre_lang = ""
        self.out.append([])

    # buffers
    def push(self):
        self.out.append([])

    def pop(self):
        return "".join(self.out.pop())

    def w(self, s):
        self.out[-1].append(s)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.pre:
            return
        if tag in ("p", "figcaption"):
            self.push()
        elif re.fullmatch(r"h[1-6]", tag):
            self.push()
        elif tag in ("strong", "b", "em", "i"):
            self.push()
        elif tag in ("code", "a"):
            if tag == "a":
                self.links.append(fix_url(a.get("href", "")))
            self.push()
        elif tag == "br":
            self.w("  \n")
        elif tag == "hr":
            self.block("---")
        elif tag in ("ul", "ol"):
            if self.lists:
                self.w("\n")
            self.lists.append([tag, 0])
        elif tag == "li":
            self.push()
        elif tag == "blockquote":
            self.push()
        elif tag == "pre":
            self.pre = True
            self.push()
        elif tag == "img":
            alt = a.get("alt", "")
            self.block(f"![{alt}]({fix_url(a.get('src', ''))})")

    def handle_endtag(self, tag):
        if self.pre and tag != "pre":
            return
        if tag in ("p",):
            txt = self.pop().strip()
            if txt:
                self.block(txt)
        elif tag == "figcaption":
            txt = self.pop().strip()
            if txt:
                self.block(f"*{txt}*")
        elif re.fullmatch(r"h[1-6]", tag):
            self.block("#" * int(tag[1]) + " " + self.pop().strip())
        elif tag in ("strong", "b", "em", "i"):
            # Markers hug the text: "<strong>x: </strong>" is not emphasis in Markdown.
            inner = self.pop()
            mark = "**" if tag in ("strong", "b") else "*"
            core = inner.strip()
            if core:
                lead = inner[: len(inner) - len(inner.lstrip())]
                trail = inner[len(inner.rstrip()):]
                if re.match(r"[^\w]", core[0]) or re.match(r"[^\w]", core[-1]):
                    t = "strong" if mark == "**" else "em"
                    self.w(f"{lead}<{t}>{core}</{t}>{trail}")
                else:
                    self.w(f"{lead}{mark}{core}{mark}{trail}")
            else:
                self.w(inner)
        elif tag == "code":
            inner = self.pop()
            fence = "``" if "`" in inner else "`"
            pad = " " if fence == "``" else ""
            self.w(f"{fence}{pad}{inner}{pad}{fence}")
        elif tag == "a":
            href = self.links.pop() if self.links else ""
            inner = self.pop()
            core = inner.strip()
            lead = inner[: len(inner) - len(inner.lstrip())]
            trail = inner[len(inner.rstrip()):]
            self.w(f"{lead}[{core}]({href}){trail}" if core and href else inner)
        elif tag in ("ul", "ol"):
            self.lists.pop()
            if not self.lists:
                self.w("\n")
        elif tag == "li":
            body = self.pop().strip()
            kind = self.lists[-1] if self.lists else ["ul", 0]
            kind[1] += 1
            marker = f"{kind[1]}." if kind[0] == "ol" else "-"
            indent = ""  # a nested list is re-indented by its parent item
            lines = body.split("\n")
            first = f"{indent}{marker} {lines[0]}"
            rest = [(indent + "    " + l if l.strip() else "") for l in lines[1:]]
            self.w("\n".join([first] + rest) + "\n")
        elif tag == "blockquote":
            body = self.pop().strip()
            self.block("\n".join("> " + l if l else ">" for l in body.split("\n")))
        elif tag == "pre":
            code = self.pop()
            self.pre = False
            self.block(f"```{self.pre_lang}\n{code.rstrip()}\n```")
            self.pre_lang = ""

    def handle_data(self, data):
        if self.pre:
            self.w(data)
            return
        if not data.strip() and (len(self.out) == 1 or self.lists and not self.out[-1]):
            return  # whitespace between blocks
        data = re.sub(r"\s+", " ", data)
        data = data.replace("*", r"\*").replace("`", r"\`").replace("<", "&lt;")
        self.w(data)

    def block(self, s):
        if len(self.out) > 1 and not self.lists:
            # a block inside an open paragraph-like buffer: flush inline
            self.w("\n\n" + s + "\n\n")
        else:
            self.w(s + "\n\n")


def convert(body):
    # Pre-pass on Gutenberg blocks the parser cannot see.
    def embed(m):
        attrs = json.loads(m.group(1) or "{}")
        url = attrs.get("url", "")
        y = re.search(r"(?:v=|youtu\.be/)([\w-]{11})", url)
        return f"\n<p>{{{{&lt; youtube {y.group(1)} &gt;}}}}</p>\n" if y else f'\n<p><a href="{url}">{url}</a></p>\n'

    body = re.sub(r"<!-- wp:embed (\{.*?\}) -->.*?<!-- /wp:embed -->", embed, body, flags=re.S)

    langs = []

    def code(m):
        attrs = json.loads(m.group(1) or "{}")
        langs.append(attrs.get("language", ""))
        return m.group(2)

    body = re.sub(r"<!-- wp:syntaxhighlighter/code ?(\{.*?\})? -->(.*?)<!-- /wp:syntaxhighlighter/code -->",
                  code, body, flags=re.S)
    body = re.sub(r"<!-- /?wp:.*?-->", "", body, flags=re.S)
    # Classic-editor posts: blank lines are paragraphs.
    if "<p" not in body and body.strip():
        body = "".join(f"<p>{p}</p>" for p in re.split(r"\n\s*\n", body) if p.strip())

    p = MD()
    lang_iter = iter(langs)
    orig_start = p.handle_starttag

    def start(tag, attrs):
        if tag == "pre":
            p.pre_lang = {"csharp": "go"}.get(nxt := next(lang_iter, ""), nxt)
        orig_start(tag, attrs)

    p.handle_starttag = start
    p.feed(body)
    p.close()
    md = "".join(p.out[0])
    md = md.replace("{{&lt; youtube", "{{< youtube").replace("&gt;}}", ">}}")
    md = re.sub(r"\n[ \t]+\n", "\n\n", md)
    md = re.sub(r"\n{3,}", "\n\n", md).strip() + "\n"
    return md


def yaml_str(s):
    return json.dumps(s, ensure_ascii=False)


def main(path, tar_path):
    root = ET.parse(path).getroot()
    items = root.findall("channel/item")
    t = lambda i, k: i.findtext(k, namespaces=NS) or ""
    attach = {t(i, "wp:post_id"): fix_url(t(i, "wp:attachment_url")) for i in items
              if t(i, "wp:post_type") == "attachment"}
    cats = {c.findtext("wp:category_nicename", namespaces=NS): c.findtext("wp:cat_name", namespaces=NS)
            for c in root.findall("channel/wp:category", NS)}
    tags = {c.findtext("wp:tag_slug", namespaces=NS): c.findtext("wp:tag_name", namespaces=NS)
            for c in root.findall("channel/wp:tag", NS)}

    posts_dir = ROOT / "content/posts"
    posts_dir.mkdir(parents=True, exist_ok=True)
    written = 0
    media, used_terms = set(), set()
    for i in items:
        kind, status = t(i, "wp:post_type"), t(i, "wp:status")
        if kind not in ("post", "page") or status != "publish":
            continue
        slug = t(i, "wp:post_name") or re.sub(r"\W+", "-", t(i, "title").lower()).strip("-")
        link_path = re.sub(r"^https?://[^/]+", "", t(i, "link"))
        aliases = []
        if slug in SLUG_FIX:
            aliases.append(link_path)
            link_path = link_path.replace(f"/{slug}/", f"/{SLUG_FIX[slug]}/")
            slug = SLUG_FIX[slug]
        meta = {m.findtext("wp:meta_key", namespaces=NS): m.findtext("wp:meta_value", namespaces=NS)
                for m in i.findall("wp:postmeta", NS)}
        fm = ["---", f"title: {yaml_str(html.unescape(t(i, 'title')))}"]
        gmt = t(i, "wp:post_date_gmt")
        if gmt and not gmt.startswith("0000"):
            fm.append(f"date: {gmt.replace(' ', 'T')}Z")
        else:
            fm.append(f"date: {t(i, 'wp:post_date').replace(' ', 'T')}+01:00")
        mod = t(i, "wp:post_modified_gmt")
        if mod and not mod.startswith("0000") and mod > (gmt or ""):
            fm.append(f"lastmod: {mod.replace(' ', 'T')}Z")
        fm.append(f"url: {yaml_str(link_path if kind == 'post' else '/' + slug + '/')}")
        if aliases:
            fm.append("aliases: " + json.dumps(aliases))
        cs = [c.get("nicename") for c in i.findall("category") if c.get("domain") == "category"]
        ts = [c.get("nicename") for c in i.findall("category") if c.get("domain") == "post_tag"]
        used_terms.update(("categories", c) for c in cs)
        used_terms.update(("tags", x) for x in ts)
        if kind == "post":
            fm.append("categories: " + json.dumps(cs))
            fm.append("tags: " + json.dumps(ts))
        thumb = attach.get(meta.get("_thumbnail_id", ""))
        if thumb:
            media.add(thumb)
            fm.append(f"image: {yaml_str(thumb)}")
        fm.append(f"wp_id: {t(i, 'wp:post_id')}")
        fm.append("---")
        body = convert(t(i, "content:encoded"))
        media.update(re.findall(r"/wp-content/uploads/[^)\s\"?]+", body))
        dest = posts_dir / f"{slug}.md" if kind == "post" else ROOT / "content" / f"{slug}.md"
        dest.write_text("\n".join(fm) + "\n\n" + body, encoding="utf-8")
        written += 1

    for tax, terms in (("categories", cats), ("tags", tags)):
        for s, name in terms.items():
            if (tax, s) not in used_terms:
                continue
            d = ROOT / "content" / tax / s
            d.mkdir(parents=True, exist_ok=True)
            (d / "_index.md").write_text(f"---\ntitle: {yaml_str(html.unescape(name))}\nslug: {yaml_str(s)}\n---\n", encoding="utf-8")
    up = ROOT / "static/wp-content/uploads"
    with tarfile.open(tar_path) as tar:
        names = {"/wp-content/uploads/" + m.name.lstrip("./"): m for m in tar.getmembers() if m.isfile()}
        for ref in sorted(media):
            m = names.get(ref)
            if m is None:
                print("  media not in the export:", ref)
                continue
            dest = up / ref.removeprefix("/wp-content/uploads/")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(tar.extractfile(m).read())
    print(f"{written} posts/pages, {len(used_terms)} terms, {len(media)} media files")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
