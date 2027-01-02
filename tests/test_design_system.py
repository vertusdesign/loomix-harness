"""Contract, rendering and guarded file operations for the offline design guide."""

import argparse
import base64
import hashlib
import json
import os
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME / "scripts"))
import design_system as system


class Page(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.elements = []
        self.feed(page)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


class GuideTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.data = json.loads((HOME / "examples/system.json").read_text(encoding="utf8"))
        self.source = self.root / "catalog.json"
        self.out = self.root / "index.html"
        self.save()
        self.parser = argparse.ArgumentParser()
        system.register(self.parser.add_subparsers(dest="command"))

    def save(self):
        self.source.write_text(json.dumps(self.data), encoding="utf8")

    def run_system(self, *args, name="catalog.json"):
        flags = self.parser.parse_args(["system", "--input", name, *args])
        return system.command(self.root, flags)

    def build(self):
        return self.run_system("--output", "index.html")

    def test_modes_and_version_drift(self):
        before = self.source.read_bytes()
        result = self.run_system()
        self.assertEqual(list(self.root.iterdir()), [self.source])
        self.assertEqual(result["status"], "validated")
        self.assertNotIn(self.data["owner"], json.dumps(result))
        self.assertEqual(result["contrast_checks"], 32)
        check = ("--output", "index.html", "--check")
        for options in [check, ("--check",)]:
            with self.assertRaises(ValueError):
                self.run_system(*options)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.build()["status"], "created")
        original = self.out.read_bytes()
        self.assertEqual(result["sha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual(self.run_system(*check)["status"], "current")
        with self.assertRaises(ValueError):
            self.build()
        self.assertEqual(self.source.read_bytes(), before)
        self.data["qa"][0] += " Verify line wrapping."
        self.save()
        with self.assertRaises(ValueError):
            self.run_system(*check)
        self.assertEqual(self.out.read_bytes(), original)
        self.source.write_bytes(before)
        self.out.write_bytes(original + b"\n")
        with self.assertRaises(ValueError):
            self.run_system(*check)
        self.assertEqual(self.out.read_bytes(), original + b"\n")

    def test_typographic_spaces_stay_literal_and_controls_are_refused(self):
        self.data["purpose"] = "Un outil\u00a0: simple & <b>clair</b>"
        self.save()
        self.build()
        self.assertIn("Un outil\u00a0: simple &amp; &lt;b&gt;clair", self.out.read_text(encoding="utf8"))
        for bad in ("\u00a0text", "text\u202f", "a\u202eb", "a\u2029b"):
            self.data["purpose"] = bad
            self.save()
            with self.subTest(bad=ascii(bad)), self.assertRaisesRegex(ValueError, "purpose"):
                self.run_system()

    def test_site_is_one_version_with_role_specific_content(self):
        command = ("--site", "docs")
        built = self.run_system(*command)
        folder = self.root / "docs"
        self.assertEqual(self.run_system(*command, "--check")["pages"], built["pages"])
        files = {p.name: p.read_text(encoding="utf8") for p in folder.iterdir()}
        self.assertEqual(set(files), {"index.html", "design.html", "code.html", "content.html",
                                      "owners.html"})
        for name, text in files.items():
            self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), built["pages"][name])
            self.assertIn(self.data["version"], text)
            self.assertIn(f'href="{name}" aria-current="page"', text)
            self.assertNotIn("<script", text)
            for tag, attrs in Page(text).elements:
                if tag == "a":
                    dest, _, anchor = attrs["href"].partition("#")
                    self.assertIn(dest or name, files)
                    if anchor:
                        self.assertIn(f'id="{anchor}"', files[dest or name])
        self.assertIn("Choose a pattern", files["design.html"])
        self.assertIn("Implement the contract", files["code.html"])
        self.assertIn("Write for each state", files["content.html"])
        self.assertIn("Plan the rollout", files["owners.html"])
        with self.assertRaises(ValueError):
            self.run_system(*command)
        (folder / "unknown").touch()
        with self.assertRaises(ValueError):
            self.run_system(*command, "--check")
        (folder / "unknown").unlink()
        (folder / "code.html").write_bytes(b"stale")
        with self.assertRaises(ValueError):
            self.run_system(*command, "--check")
        for unsafe in ("", "..", "../live", ".loom", "docs//sub", "/absolute", "nul"):
            with self.assertRaises(ValueError):
                self.run_system("--site", unsafe)

    def test_page_is_portable_and_all_references_resolve(self):
        self.build()
        self.run_system("--output", "portable.html")
        self.assertEqual(self.out.read_bytes(), (self.root / "portable.html").read_bytes())
        doc = self.out.read_text(encoding="utf8")
        self.assertIn("default-src 'none'", doc)
        css = doc.split("<style>")[1].split("</style>")[0].encode("utf8")
        signature = base64.b64encode(hashlib.sha256(css).digest()).decode("ascii")
        self.assertIn(f"style-src 'sha256-{signature}'", doc)
        self.assertNotIn("unsafe-inline", doc)
        self.assertNotIn("url(", doc)
        self.assertNotIn("@import", doc)
        self.assertIn(":focus-visible", doc)
        self.assertIn("@media", doc)
        self.assertIn("@media (forced-colors", doc)
        self.assertIn('lang="en"', doc)
        elements = Page(doc).elements
        tags = [tag for tag, _ in elements]
        ids = [attrs["id"] for _, attrs in elements if "id" in attrs]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(tags.count("h1"), 1)
        self.assertTrue({"nav", "main", "details", "button", "input", "label", "code"} <= set(tags))
        self.assertFalse({"script", "iframe", "object", "img", "form", "link", "base"} & set(tags))
        targets = {attrs["id"] for _, attrs in elements if "popover" in attrs}
        self.assertEqual(targets, {"result-save-draft"})
        labels = {attrs["for"] for tag, attrs in elements if tag == "label"}
        for tag, attrs in elements:
            if "popovertarget" in attrs:
                self.assertIn(attrs["popovertarget"], targets)
            if tag == "input":
                self.assertIn(attrs["id"], labels)
            self.assertFalse(any(k.startswith("on") for k in attrs))
            if tag == "a":
                self.assertTrue(attrs["href"].startswith("#"))
                self.assertIn(attrs["href"][1:], ids)
            for key in ("aria-describedby", "for", "popovertarget"):
                if key in attrs:
                    self.assertIn(attrs[key], ids)
        for role in ("accent", "ink", "error"):
            for mode in ("light", "dark"):
                self.assertIn(self.data["tokens"][mode][role], doc)
        for item in self.data["components"]:
            for state in item["states"].values():
                self.assertIn(state, doc)

    def test_custom_native_states_are_data(self):
        ref = self.data["components"][-1]
        self.assertEqual(ref["kind"], "reference")
        ref["states"] = {"<script>": "<iframe>", "Empty": "Select an item"}
        self.save()
        self.build()
        text = self.out.read_text(encoding="utf8")
        self.assertIn("&lt;script&gt;", text)
        self.assertNotIn("<script>", text)
        self.assertNotIn("<iframe>", text)
        self.assertIn("Validation CSS", text)
        ref["states"]["EMPTY"] = "Duplicate"
        self.save()
        with self.assertRaises(ValueError):
            self.run_system()

    def test_content_cannot_create_attributes_html_or_css(self):
        text = '</style><script>alert(1)</script><a href="https://example.org"> & " onclick="x'
        self.data["name"] = self.data["owner"] = self.data["qa"][0] = text
        self.data["components"][1]["states"]["filled"] = text
        self.data["components"][0]["states"]["ready"] = text
        self.save()
        self.build()
        doc = self.out.read_text(encoding="utf8")
        self.assertIn("&lt;script&gt;", doc)
        self.assertNotIn("<script", doc)
        attrs = [a for _, a in Page(doc).elements]
        self.assertTrue(any(a.get("value") == text for a in attrs))
        self.assertFalse(any("onclick" in a for a in attrs))
        self.assertTrue(all(a.get("href", "#").startswith("#") for a in attrs))

    def test_invalid_contracts_fail_before_writing(self):
        book = self.data
        parts = book["components"]
        for mapping, key, replacement in (
            (book, "schema", True),
            (book, "qa", []),
            (book, "owner", " "),
            (book, "name", "\ud800"),
            (book, "platforms", [book["platforms"][0]] * 2),
            (book, "patterns", [{}]),
            (book["patterns"][0], "components", ["unknown"]),
            (book, "version", "01.0.0"),
            (book, "version", "1.0.0"),
            (book["releases"][1], "date", "2026-02-29"),
            (book["releases"][1], "date", "2026-08-01"),
            (book["releases"][1], "version", "1.1.0"),
            (parts[0], "id", 'x" autofocus="yes'),
            (parts[0], "id", parts[1]["id"]),
            (parts[0], "status", "unknown"),
            (parts[0], "kind", "script"),
            (parts[0], "states", {"ready": "Only ready"}),
            (parts[1]["states"], "error", ""),
            (book["tokens"], "space", True),
            (book["tokens"], "body", 1),
            (book["tokens"]["dark"], "ink", book["tokens"]["dark"]["canvas"]),
            (book["tokens"]["light"], "on-accent", book["tokens"]["light"]["hover"]),
            (book["tokens"]["light"], "accent", "#000000}</style>"),
            (book["tokens"]["light"], "error", "url(https://example.org)"),
        ):
            with self.subTest(key=key, replacement=replacement):
                original = mapping[key]
                mapping[key] = replacement
                self.save()
                with self.assertRaises(ValueError):
                    self.build()
                self.assertFalse(self.out.exists())
                mapping[key] = original

    def test_malformed_oversized_and_extra_data(self):
        data = self.source.read_bytes()
        for bad in [b"\xff", b"[", b"[" * 2000, b" " * (1024 * 1024 + 1) + data,
                    b'{"schema":1,' + data[1:], b'{"unknown":"private",' + data[1:],
                    b'{"demo":NaN,' + data[1:]]:
            self.source.write_bytes(bad)
            with self.assertRaises(ValueError) as ctx:
                self.build()
            self.assertNotIn("private", str(ctx.exception))
            self.assertFalse(self.out.exists())

    def test_path_guards(self):
        for stem in ("../escape", "a/../escape", "a//b", "./x", "/index", "C:/other",
                     "file:stream", "bad\\name", "a./b", "aux", "NUL.foo", ".Git/a",
                     ".loom/local/a", ".env", "x\x00"):
            with self.subTest(stem=stem):
                with self.assertRaises(ValueError):
                    self.run_system("--output", stem + ".html")
                with self.assertRaises(ValueError):
                    self.run_system(name=stem + ".json")
        for output in ("index.txt", "catalog.json", "index.html.bak"):
            with self.assertRaises(ValueError):
                self.run_system("--output", output)

    def test_nested_output_directory_and_interrupted_build(self):
        (self.root / "docs").mkdir()
        args = ("--output", "docs/index.html")
        self.run_system(*args)
        nested = self.root / "docs/index.html"
        nested.write_bytes(nested.read_bytes()[:15])
        for options in (args, (*args, "--check")):
            with self.assertRaises(ValueError):
                self.run_system(*options)
            self.assertEqual(nested.stat().st_size, 15)
        with self.assertRaises(ValueError):
            self.run_system("--output", "absent/index.html")
        self.assertFalse((self.root / "absent").exists())

    def test_valid_boundaries_and_determinism(self):
        data = self.data
        data["tokens"].update(body=20, space=4, radius=0)
        data["components"][0]["states"]["ready"] = "A" * 640
        self.save()
        self.build()
        self.source.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8-sig")
        self.assertEqual(self.run_system("--output", "index.html", "--check")["status"], "current")
        data["components"][0]["states"]["ready"] += "A"
        self.save()
        with self.assertRaises(ValueError):
            self.run_system()

    def test_linked_files(self):
        try:
            os.link(self.source, self.root / "alias.json")
        except OSError:
            self.skipTest("Hard links unavailable")
        with self.assertRaises(ValueError):
            self.build()
        (self.root / "alias.json").unlink()
        self.build()
        os.link(self.out, self.root / "alias.html")
        with self.assertRaises(ValueError):
            self.run_system("--output", "index.html", "--check")

    def test_linked_output_parent(self):
        try:
            (self.root / "linked").symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("Directory links unavailable")
        with self.assertRaises(ValueError):
            self.run_system("--output", "linked/index.html")
        self.assertFalse(self.out.exists())
