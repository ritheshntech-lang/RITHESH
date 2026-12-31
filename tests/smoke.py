"""Static portfolio smoke checks. Run: python3 tests/smoke.py."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
from collections import Counter
import json
import re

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
assert home.image_count == 2
assert {"engineering-labs-title", "ai-toolkit", "webhook-gateway"} <= set(home.ids)
assert "replay.js" in {urlsplit(x).path for x in home.sources}
assert not any("rithesh-n" in url for url in home.links)
assert "resume.html" in home.links
assert home.meta["og:url"] == "https://ritheshntech-lang.github.io/RITHESH/"
assert (ROOT / urlsplit(home.meta["og:image"]).path.split("/")[-1]).is_file()
assert (ROOT / "rithesh-portrait.webp").stat().st_size < 60_000
assert "Print / save as PDF" in (ROOT / "resume.html").read_text(encoding="utf-8")
markup = (ROOT / "index.html").read_text(encoding="utf-8")
structured = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', markup, re.S).group(1))
assert {n["@type"] for n in structured["@graph"]} == {"Person", "WebSite"}
registry = json.loads((ROOT / "data/projects.json").read_text())
assert len(registry["projects"]) == 8
assert len({x["id"] for x in registry["projects"]}) == 8
for project in registry["projects"]:
    assert project["id"] in home.ids
    assert (ROOT / "portfolio-builds" / project["path"] / "README.md").is_file()
assert {"about","experience","roles","skills","journey","research","contact","education-training"} <= set(home.ids)
assert "cinematic.js" in {urlsplit(x).path for x in home.sources}
assert (ROOT / "rithesh-hero.webp").stat().st_size < 120_000
for name, max_bytes in (("rithesh-hero-cutout.webp", 100_000), ("rithesh-hero-cutout-small.webp", 40_000)):
    content = (ROOT / name).read_bytes()
    assert len(content) < max_bytes and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    pos, has_alpha = 12, False
    while pos + 8 <= len(content):
        chunk, size = content[pos:pos+4], int.from_bytes(content[pos+4:pos+8], "little")
        has_alpha |= chunk == b"ALPH" or (chunk == b"VP8X" and bool(content[pos+8] & 0x10))
        pos += 8 + size + size % 2
    assert has_alpha, name
assert "rithesh-hero-cutout-small.webp?v=20261231c 320w" in markup
assert "rithesh-hero-cutout.webp?v=20261231c 640w" in markup
assert 'fetchpriority="high"' in markup
assert (ROOT / "sitemap.xml").is_file()
assert (ROOT / "robots.txt").is_file()
print("PASS: portfolio and résumé HTML, local links, section anchors, social image, and portrait budget")
