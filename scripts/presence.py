"""Read a supplied page snapshot. Never fetch links, execute scripts or persist content."""

import ipaddress
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from intake import read_local
from workspace import need, parse

LIMIT = 1024 * 1024
VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
# HTML lets these elements end where the next one starts. The list inside a fence belongs to another parent.
ENDS = {"li": "li", "p": "p", "option": "option", "optgroup": "option optgroup", "dt": "dt dd", "dd": "dt dd",
        "td": "td th", "th": "td th", "tr": "td th tr", "rt": "rt rp", "rp": "rt rp"}
ENDS.update(dict.fromkeys(("thead", "tbody", "tfoot"), "td th tr thead tbody tfoot"))
ENDS = {tag: frozenset(names.split()) for tag, names in ENDS.items()}
FENCES = frozenset("article aside blockquote body button caption details dialog div dl fieldset figure footer form header "
                   "iframe main menu nav noscript object ol ruby section select svg table td template th ul".split())
HIDDEN = {"script", "style", "template", "noscript", "iframe", "svg", "canvas"}


def register(sub):
    p = sub.add_parser(
        "presence", allow_abbrev=False, help="Review a local capture of a public page"
    )
    p.add_argument("--html", required=True)
    p.add_argument("--url", required=True)
    p.add_argument("--robots")
    p.add_argument("--sitemap")


def address(value, base=""):
    """Conservative comparison key. Never request, resolve DNS or print a URL."""
    if (
        not value
        or value.startswith("///")
        or len(value) > 4096
        or re.search(r"[\s\x00-\x1f\x7f\\]", value)
    ):
        return None
    try:
        if base and re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", value) and not urlsplit(value).netloc:
            return None
        url = urlsplit(urljoin(base, value) if base else value)
        host = url.hostname
        if (
            url.scheme not in ("https", "http")
            or not host
            or url.username is not None
            or url.query
            or url.fragment
            or url.netloc.endswith(":")
        ):
            return None
        try:
            if not ipaddress.ip_address(host).is_global:
                return None
        except ValueError:
            labels = host.rstrip(".").split(".")
            if (
                len(labels) < 2
                or labels[-1] in ("localhost", "local", "internal")
                or not labels[-1][0:1].isalpha()
                or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", s) for s in labels)
            ):
                return None
        port = url.port
        if port == 0:
            return None
        return url.scheme, host, port or (443 if url.scheme == "https" else 80), url.path or "/"
    except ValueError:
        return None


class Snapshot(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.lang = self.restricted = False
        self.titles = self.descriptions = self.headings = self.paragraphs = 0
        self.blocks = self.invalid = 0
        self.canonicals, self.bases, self.links = [], [], []

    def _ended(self, tag):
        """Close what this start tag ends. Anything else stays open, so a hidden parent still hides its content."""
        cut = None
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] in ENDS[tag]:
                cut = i
            elif self.stack[i][0] in FENCES:
                break
        if cut is not None:
            del self.stack[cut:]

    def handle_starttag(self, tag, attrs):
        if tag in ENDS:
            self._ended(tag)
        need(len(self.stack) < 128, "HTML nesting too deep")
        a = {k: (v or "").strip() for k, v in attrs}
        hidden = bool(self.stack and self.stack[-1][1]) or tag == "template"
        if not hidden:
            if tag == "html":
                self.lang = bool(a.get("lang"))
            elif tag == "base" and "href" in a:
                self.bases.append(a["href"])
            elif tag == "link" and "canonical" in a.get("rel", "").lower().split():
                self.canonicals.append(a.get("href", ""))
            elif tag == "meta":
                name = a.get("name", "").lower()
                value = a.get("content", "")
                if name == "description" and value:
                    self.descriptions += 1
                if (
                    name == "robots"
                    or name.endswith("bot")
                    or name in ("googlebot-news", "googlebot-image")
                ):
                    directives = set(re.split(r"[,\s]+", value.lower()))
                    self.restricted |= bool(directives - {"", "all", "index", "follow"})
            elif (
                tag == "script"
                and a.get("type", "").lower().split(";")[0].strip() == "application/ld+json"
            ):
                self.blocks += 1
                self.invalid += 1
                if "src" not in a:
                    self.stack.append((tag, True, "json"))
                    return
        style = "".join(a.get("style", "").lower().split())
        hidden = (
            hidden
            or tag in HIDDEN
            or "hidden" in a
            or a.get("aria-hidden", "").lower() == "true"
            or "display:none" in style
            or "visibility:hidden" in style
        )
        if tag == "a" and not hidden and a.get("href") and not a["href"].startswith("#"):
            need(len(self.links) < 4096, "Too many links in the capture")
            self.links.append(a["href"])
        if tag not in VOID:
            self.stack.append((tag, hidden, ""))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if not self.stack or not data.strip():
            return
        if self.stack[-1][2] == "json":
            try:
                obj = parse(data)
                if (
                    isinstance(obj, dict)
                    and obj
                    or (
                        isinstance(obj, list)
                        and obj
                        and all(isinstance(row, dict) and row for row in obj)
                    )
                ):
                    self.invalid -= 1
            except (ValueError, RecursionError):
                pass
            self.stack[-1] = ("script", True, "done")
            return
        if self.stack[-1][1]:
            return
        for i in range(len(self.stack) - 1, -1, -1):
            tag, hidden, seen = self.stack[i]
            if tag in ("title", "h1", "p"):
                if not seen:
                    self.stack[i] = (tag, hidden, "text")
                    if tag == "title":
                        self.titles += 1
                    elif tag == "h1":
                        self.headings += 1
                    elif self.headings:
                        self.paragraphs += 1
                return


def sitemap_state(text, target):
    # Only UTF-8 data, no DTD, external entities or XInclude processing.
    need(
        not re.search(r"<!DOCTYPE|<!ENTITY", text, re.IGNORECASE),
        "No DTD or entities in the sitemap",
    )
    root = ET.fromstring(text)
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}" if root.tag.startswith("{") else ""
    if root.tag == ns + "sitemapindex":
        return "index_only"
    need(root.tag == ns + "urlset", "Use an XML sitemap")
    for loc in root.iterfind(f"{ns}url/{ns}loc"):
        if address((loc.text or "").strip()) == target:
            return "listed"
    return "not_listed"


def robots_state(text):
    keys = set()
    for line in text.splitlines():
        key, sep, value = line.split("#", 1)[0].partition(":")
        if sep and value.strip():
            keys.add(key.strip().lower())
    return {
        "agent": "user-agent" in keys,
        "restrictions": "disallow" in keys,
        "sitemap": "sitemap" in keys,
    }


def command(root, a):
    target = address(a.url)
    need(target is not None, "Use a public HTTP(S) address without credentials, parameters or fragment")

    def load(name):
        data = read_local(root, name, LIMIT).decode("utf-8-sig")
        need(data.strip() and "\x00" not in data, "Use nonempty UTF-8 text")
        return data

    try:
        page = Snapshot()
        page.feed(load(a.html))
        page.close()
        robots = robots_state(load(a.robots)) if a.robots is not None else None
        sitemap = sitemap_state(load(a.sitemap), target) if a.sitemap is not None else None
    except (ValueError, OSError, ET.ParseError, AssertionError, RecursionError, OverflowError):
        raise ValueError("Check local files, capture size and format") from None

    base = a.url
    base_ok = not page.bases
    if len(page.bases) == 1:
        key = address(page.bases[0], a.url)
        if key and key[:3] == target[:3]:
            base = urljoin(a.url, page.bases[0])
            base_ok = len(base) <= 4096
    # A fragment can identify a section on a different page. It is not part
    # of that page's retrieval address. Keep canonical comparison strict.
    links = (address(href.partition("#")[0], base) for href in page.links)
    checks = {
        "title": page.titles == 1,
        "language": page.lang,
        "description": page.descriptions == 1,
        "base": base_ok,
        "canonical": base_ok
        and len(page.canonicals) == 1
        and address(page.canonicals[0], base) == target,
        "heading": page.headings == 1,
        "paragraph_after_heading": page.paragraphs > 0,
        "internal_link": base_ok
        and any(link and link[:3] == target[:3] and link != target for link in links),
    }
    privacy = page.restricted or bool(robots and robots["restrictions"])
    attention = (
        privacy
        or not all(checks.values())
        or page.invalid > 0
        or (robots is not None and not robots["agent"])
        or sitemap not in (None, "listed")
    )
    return {
        "scope": "offline_snapshot",
        "attention": attention,
        "checks": checks,
        "review_privacy": privacy,
        "robots": robots,
        "sitemap": sitemap,
        "json_ld": {"blocks": page.blocks, "invalid": page.invalid},
    }
