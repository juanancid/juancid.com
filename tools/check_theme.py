#!/usr/bin/env python3
"""Opens the built site in a headless Chromium and checks what a reader would trip over.

python3 tools/check_theme.py                 after tools/build.sh; needs chromium-headless-shell, nothing else
python3 tools/check_theme.py --shots DIR     also saves screenshots, phone and desktop, light and dark

On every page, at four widths, light and dark: no sideways scroll (nor with text at 150%), text contrast (WCAG AA), links big enough
to tap, text of 14 px or more, one h1, images that load, the theme's fonts loaded, nothing fetched from outside.
"""
import base64
import concurrent.futures
import functools
import http.server
import json
import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import threading

ROOT = pathlib.Path(__file__).resolve().parent.parent
CHROME = os.environ.get("CHROME", "chromium-headless-shell")
PAGES = {
    "home": "/",
    "post": "/2026/03/29/la-parte-lenta-del-sistema/",
    "post-english": "/2025/05/26/from-clean-code-to-clear-models-my-takeaways-from-domain-driven-design/",
    "post-code": "/2022/06/27/sistema-de-tipos-de-datos/",
    "about": "/acerca-de-about/",
    "about-english": "/about/",
    "category": "/category/desarrollo-profesional/",
    "tag": "/tag/sostenibilidadcorporativa/",
    "all-categories": "/category/categories/",
    "post-long-words": "/2022/07/27/luchar-contra-las-interrupciones/",
    "post-video": "/2025/07/24/maze-adventure-v0-7-8-music-patrollers-and-a-collectors-edition/",
    "404": "/404.html",
}
WIDTHS = {320: 640, 390: 844, 768: 1024, 1280: 900}

CHECK = r"""(async (width) => {
  await document.fonts.ready;
  const out = [], root = document.documentElement;
  for (const i of document.images) { i.loading = "eager"; }
  await Promise.all([...document.images].map((i) => i.decode().catch(() => out.push("image does not load: " + i.currentSrc))));
  if (root.scrollWidth > width) {  // never innerWidth: an emulated phone widens it to fit what overflows
    const wide = [...document.body.querySelectorAll("*")].filter((e) => e.getBoundingClientRect().right > width + 1 && !e.closest("pre, table, .skip"));
    out.push("sideways scroll: " + root.scrollWidth + " px, " + (wide[0] ? wide[0].tagName + "." + wide[0].className : "?"));
  }
  if (document.querySelectorAll("h1").length !== 1) out.push("h1 count: " + document.querySelectorAll("h1").length);
  for (const f of document.fonts) if (f.status === "error") out.push("font fails: " + f.family);
  const cv = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgba = (c) => { cv.clearRect(0, 0, 1, 1); cv.fillStyle = c; cv.fillRect(0, 0, 1, 1); return [...cv.getImageData(0, 0, 1, 1).data]; };
  const lum = (c) => { const [r, g, b] = c.map((v) => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); return .2126 * r + .7152 * g + .0722 * b; };
  const ground = (e) => { for (; e; e = e.parentElement) { const c = rgba(getComputedStyle(e).backgroundColor); if (c[3] > 250) return c; } return [255, 255, 255, 255]; };
  const seen = new Set(), walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const t = walk.currentNode, e = t.parentElement;
    if (!t.data.trim() || e.closest("script, style, .skip") || !e.getClientRects().length) continue;
    const s = getComputedStyle(e), size = parseFloat(s.fontSize), a = lum(rgba(s.color)), b = lum(ground(e));
    const ratio = (Math.max(a, b) + .05) / (Math.min(a, b) + .05), large = size >= 24 || (size >= 18.66 && s.fontWeight >= 700);
    const key = e.tagName + "." + e.className + " in " + (e.closest("[class]") || e).className;
    if (ratio < (large ? 3 : 4.5) && !seen.has(key)) { seen.add(key); out.push("contrast " + ratio.toFixed(2) + ": " + key + " «" + t.data.trim().slice(0, 30) + "»"); }
    if (size < 14 && !seen.has("s" + key)) { seen.add("s" + key); out.push("text of " + size + " px: " + key); }
  }
  const small = new Set();
  for (const a of document.querySelectorAll("a, summary, input, button")) {
    if (a.closest(".skip, p:not(.eyebrow), .prose li") || !a.getClientRects().length) continue;
    const h = a.getBoundingClientRect().height; if (h < 24) small.add((a.closest("[class]") || a).className + " " + Math.round(h) + " px");
  }
  if (small.size) out.push("small to tap: " + [...small].slice(0, 4).join("; "));
  root.style.fontSize = "150%";
  if (root.scrollWidth > width) out.push("sideways scroll with text at 150%");
  root.style.fontSize = "";
  return out;
})"""


class Browser:
    """Headless Chromium spoken to over pipes: no port, no library."""

    def __init__(self):
        read, self.out = os.pipe()
        self.inp, write = os.pipe()

        def fds():
            a, b = os.dup(read), os.dup(write)
            os.dup2(a, 3)
            os.dup2(b, 4)

        self.profile = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.process = subprocess.Popen(
            [CHROME, "--no-sandbox", "--disable-gpu", "--no-proxy-server", "--hide-scrollbars", "--remote-debugging-pipe",
             f"--user-data-dir={self.profile.name}", "about:blank"],
            preexec_fn=fds, close_fds=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(read)
        os.close(write)
        self.buffer, self.n, self.session, self.events = b"", 0, None, []
        page = next(t for t in self.call("Target.getTargets")["targetInfos"] if t["type"] == "page")
        self.session = self.call("Target.attachToTarget", targetId=page["targetId"], flatten=True)["sessionId"]
        for domain in ("Page", "Runtime", "Network"):
            self.call(domain + ".enable")

    def message(self):
        while b"\0" not in self.buffer:
            chunk = os.read(self.inp, 1 << 16)
            if not chunk:
                raise EOFError("the browser closed")
            self.buffer += chunk
        raw, self.buffer = self.buffer.split(b"\0", 1)
        return json.loads(raw)

    def call(self, method, **params):
        self.n += 1
        sent = {"id": self.n, "method": method, "params": params}
        if self.session and not method.startswith(("Browser.", "Target.")):
            sent["sessionId"] = self.session
        os.write(self.out, json.dumps(sent).encode() + b"\0")
        while True:
            reply = self.message()
            if reply.get("id") == sent["id"]:
                if "error" in reply:
                    raise RuntimeError(f"{method}: {reply['error']}")
                return reply["result"]
            self.events.append(reply)

    def open(self, url, width, height, dark):
        self.events = []
        self.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=width < 768)
        self.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "dark" if dark else "light"}])
        self.call("Page.navigate", url=url)
        while not any(e.get("method") == "Page.loadEventFired" for e in self.events):
            self.events.append(self.message())

    def js(self, code):
        r = self.call("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"])
        return r["result"].get("value")

    def shot(self, path, full=False):
        clip = {}
        self.js("new Promise((r) => requestAnimationFrame(() => setTimeout(r, 120)))")
        if full:
            w, h = self.js("[innerWidth, document.documentElement.scrollHeight]")
            clip = {"captureBeyondViewport": True, "clip": {"x": 0, "y": 0, "width": w, "height": min(h, 6000), "scale": 1}}
        pathlib.Path(path).write_bytes(base64.b64decode(self.call("Page.captureScreenshot", **clip)["data"]))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def look(base, dark, shots):
    browser, faults = Browser(), {}
    for name, path in PAGES.items():
        for width, height in WIDTHS.items():
            browser.open(base + path, width, height, dark)
            found = browser.js(f"{CHECK}({width})")
            for e in browser.events:
                if e.get("method") == "Runtime.exceptionThrown":
                    found.append("script error: " + e["params"]["exceptionDetails"]["text"])
                if e.get("method") == "Network.requestWillBeSent":
                    url = e["params"]["request"]["url"]
                    if not url.startswith((base, "data:")) and name != "post-video":
                        found.append("fetched from outside: " + url)
            for f in found:
                faults.setdefault((name, f), []).append(f"{width}{'d' if dark else ''}")
            if shots and width in (390, 1280):
                kind = f"{name}-{'phone' if width == 390 else 'desktop'}{'-dark' if dark else ''}.png"
                browser.shot(shots / kind, full=width == 390 or name != "home")
                if name == "home" and width == 1280:
                    browser.shot(shots / kind.replace("home", "home-whole"), full=True)
    browser.call("Browser.close")
    return faults


def main():
    signal.alarm(90)  # a page that never answers ends the check, it does not hang it
    shots = pathlib.Path(sys.argv[2]) if sys.argv[1:2] == ["--shots"] else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT / "public"))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base, faults = f"http://127.0.0.1:{server.server_port}", {}
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        for part in pool.map(lambda dark: look(base, dark, shots), (False, True)):
            for key, where in part.items():
                faults.setdefault(key, []).extend(where)
    for (name, f), where in faults.items():
        print(f"{name}: {f}  [{', '.join(where)}]")
    print("ok" if not faults else f"{len(faults)} fault(s)")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
