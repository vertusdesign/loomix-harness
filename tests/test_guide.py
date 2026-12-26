"""Offline, non-executing checks for the portable user guide."""

import base64
import hashlib
import json
import re
import shlex
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class Guide(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.elements = []
        self.errors = []

    def handle_starttag(self, tag, attrs):
        node = {"tag": tag, "attrs": dict(attrs), "text": "", "children": []}
        if len(attrs) != len(node["attrs"]):
            self.errors.append(f"Duplicate attribute on {tag}")
        if self.stack:
            self.stack[-1]["children"].append(tag)
        self.elements.append(node)
        if tag not in {"meta", "input", "br", "hr"}:
            self.stack.append(node)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop()["tag"] != tag:
            self.errors.append(f"Unbalanced closing tag {tag}")

    def handle_data(self, data):
        for node in self.stack:
            node["text"] += data

    def select(self, tag):
        return [node for node in self.elements if node["tag"] == tag]


class GuideTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = patch.object(sys, 'path', [str(ROOT / 'scripts'), *sys.path])
        path.start()
        cls.addClassCleanup(path.stop)
        cls.page = Guide()
        cls.page.feed((ROOT / "GUIDE.html").read_text(encoding="utf-8"))
        cls.page.close()

    def test_navigation_and_reading_order(self):
        page = self.page
        self.assertFalse(page.errors)
        self.assertFalse(page.stack)
        self.assertEqual(page.select("html")[0]["attrs"]["lang"], "en")
        self.assertIn("Loomix Harness", page.select("title")[0]["text"])
        self.assertEqual(len(page.select("h1")), 1)
        for node in page.elements:
            self.assertIn(node["attrs"].get("tabindex"), {None, "-1", "0"})
        self.assertEqual(len(page.select("main")), 1)
        self.assertTrue(page.select("nav"))
        ids = [n["attrs"]["id"] for n in page.elements if "id" in n["attrs"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(ids))
        destinations = set()
        for link in page.select("a"):
            href = link["attrs"]["href"]
            self.assertTrue(link["text"].strip())
            self.assertTrue(href.startswith("#"))
            self.assertIn(href[1:], ids)
            destinations.add(href[1:])
        self.assertEqual(page.select("a")[0]["attrs"]["href"], "#main")
        self.assertEqual(page.select("main")[0]["attrs"]["id"], "main")
        self.assertTrue({"start", "setup", "examples", "models", "review", "recovery", "commands"}
                        <= destinations)
        level = 0
        for node in page.elements:
            if re.fullmatch("h[1-6]", node["tag"]):
                self.assertLessEqual(int(node["tag"][1]), level + 1)
                level = int(node["tag"][1])
                self.assertTrue(node["text"].strip())

    def test_native_controls_and_reflow(self):
        page = self.page
        self.assertTrue(page.select("details"))
        self.assertEqual(len(page.select("details")), len(page.select("summary")))
        for panel in page.select("details"):
            self.assertEqual(panel["children"][0], "summary")
            self.assertEqual(panel["children"].count("summary"), 1)
        for summary in page.select("summary"):
            self.assertTrue(summary["text"].strip())
        labels = {n["attrs"]["for"] for n in page.select("label") if n["text"].strip()}
        for box in page.select("input"):
            self.assertEqual(box["attrs"]["type"], "checkbox")
            self.assertIn(box["attrs"]["id"], labels)
        for graphic in page.select("svg"):
            self.assertEqual(graphic["attrs"]["aria-hidden"], "true")
        css = page.select("style")[0]["text"]
        for rule in (":focus-visible", "forced-colors", "@media print", "overflow-wrap"):
            self.assertIn(rule, css)
        viewport, = [n["attrs"]["content"] for n in page.select("meta")
                     if n["attrs"].get("name") == "viewport"]
        self.assertIn("width=device-width", viewport)
        self.assertNotRegex(viewport, "user-scalable|maximum-scale")

    def test_theme_contrast_against_paper_and_notes(self):
        import tokens

        css = self.page.select("style")[0]["text"]
        files = {}
        themes = {"light": "light.json", "dark": "dark.json"}
        blocks = re.findall(r":root\s*\{([^}]*)\}", css)
        self.assertEqual(len(blocks), 2)
        for name, block in zip(themes.values(), blocks):
            palette = re.findall(r"--([a-z]+):\s*(#[0-9a-fA-F]{6});", block)
            files[name] = json.dumps({k: dict(type="color", value=v) for k, v in palette})
        pairs = [
            dict(fg=fg, bg=bg, role="ui" if fg == "focus" else "text")
            for fg in ("ink", "text", "blue", "focus")
            for bg in ("paper", "note", "tint")
        ]
        pairs.append(dict(fg="muted", bg="paper", role="text"))
        result = tokens.audit(dict(themes=themes, pairs=pairs), files.__getitem__)
        self.assertEqual(result["contrast_checks"], len(themes) * len(pairs))

    def test_self_contained_and_no_active_content(self):
        page = self.page
        style, = page.select("style")
        css = style["text"]
        self.assertNotRegex(css.lower(), r"@import|url\s*\(")
        digest = base64.b64encode(hashlib.sha256(css.encode("utf-8")).digest()).decode("ascii")
        meta, = [n for n in page.select("meta") if "http-equiv" in n["attrs"]]
        self.assertEqual(meta["attrs"]["http-equiv"], "Content-Security-Policy")
        self.assertLess(page.elements.index(meta), page.elements.index(style))
        policy = meta["attrs"]["content"]
        self.assertEqual(policy, f"default-src 'none'; style-src 'sha256-{digest}'; "
                                 "base-uri 'none'; form-action 'none'")
        for node in page.elements:
            self.assertNotIn(node["tag"], {"base", "link", "script", "iframe", "img", "image",
                                           "object", "embed", "form", "audio", "video", "use"})
            for key in node["attrs"]:
                self.assertFalse(key.startswith("on"))
                self.assertNotIn(key, {"ping", "src", "srcset", "xlink:href", "style", "action"})
                if key == "href":
                    self.assertEqual(node["tag"], "a")

    def test_examples_match_the_cli_without_running_them(self):
        import loom

        examples = {line.strip() for pre in self.page.select("pre")
                    for line in pre["text"].splitlines() if line.strip()}
        examples.update(n["text"] for n in self.page.select("code")
                        if n["text"].startswith("loomix ") and "\n" not in n["text"])
        self.assertTrue({
            "loomix setup", "loomix setup --defaults", "loomix setup --guided",
            "loomix models status", "loomix models report",
            "loomix models choose --role technical --skill architecture",
        } <= examples)
        for line in sorted(examples):
            with self.subTest(command=line):
                prefix, *args = shlex.split(line)
                if prefix == "python":
                    self.assertEqual(args[:4], ["-I", "-B", "-X", "utf8"])
                    self.assertEqual(args[4], "scripts/loomix.py")
                    args = args[5:]
                else:
                    self.assertEqual(prefix, "loomix")
                self.assertFalse({"--trust", "--apply", "dispatch"} & set(args))
                parser = loom._parser(loom._selection(args))
                parser.parse_args(args)
