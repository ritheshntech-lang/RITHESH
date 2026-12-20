"""Static portfolio smoke checks. Run: python3 tests/smoke.py."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids, self.links, self.sources, self.meta = [], [], [], {}
        self.h1s, self.image_count = 0, 0
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "h1":
            self.h1s += 1
        if tag == "a":
            self.links.append(attrs.get("href", ""))
        if tag == "img":
            self.image_count += 1
            assert attrs.get("alt")
            assert int(attrs["width"]) > 0 and int(attrs["height"]) > 0
            self.sources.append(attrs["src"])
        if tag == "script" and attrs.get("src"):
            self.sources.append(attrs["src"])
        if tag == "link" and attrs.get("rel") == "stylesheet":
            self.sources.append(attrs["href"])
        if tag == "meta" and attrs.get("property"):
            self.meta[attrs["property"]] = attrs.get("content")


pages = {name: Page(ROOT / name) for name in ("index.html", "resume.html")}
for name, page in pages.items():
    assert page.h1s == 1, name
    assert not {key for key, count in Counter(page.ids).items() if count > 1}, name
    for ref in page.links + page.sources:
        parts = urlsplit(ref)
        if parts.scheme:
            assert parts.scheme in {"https", "mailto"}, ref
            continue
        if not parts.path and parts.fragment:
            assert parts.fragment in page.ids, ref
        elif parts.path:
            target = ROOT / unquote(parts.path)
            assert target.exists(), ref
            if target.is_dir():
                target = target / "index.html"
                assert target.exists(), ref
            if parts.fragment and target.name in pages:
                assert parts.fragment in pages[target.name].ids, ref

home = pages["index.html"]
assert home.image_count == 1
assert {"engineering-labs-title", "ai-toolkit", "webhook-gateway"} <= set(home.ids)
assert "replay.js" in home.sources
assert not any("rithesh-n" in url for url in home.links)
assert "resume.html" in home.links
assert home.meta["og:url"] == "https://ritheshntech-lang.github.io/RITHESH/"
assert (ROOT / urlsplit(home.meta["og:image"]).path.split("/")[-1]).is_file()
assert (ROOT / "rithesh-portrait.webp").stat().st_size < 60_000
assert "Print / save as PDF" in (ROOT / "resume.html").read_text(encoding="utf-8")
assert "application/json" not in (ROOT / "index.html").read_text(encoding="utf-8")
print("PASS: portfolio and résumé HTML, local links, section anchors, social image, and portrait budget")
