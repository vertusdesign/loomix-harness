"""Source register checks for a clone or an offline source archive."""
import csv
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

import source_register as register


class SourceRegister(unittest.TestCase):
    def setUp(self):
        self.text = (register.ROOT / "SOURCES.md").read_text(encoding="utf8")

    def test_links_in_guides_and_source_notes_have_a_record(self):
        # Multiple files from one project may have a single project-level entry.
        rows = register.read(self.text)
        links = set()
        for row in rows:
            links.add(row["source_url"])
            links.update(row["related_urls"].split())
        projects = {link.split("/tree/")[0].split("/blob/")[0] for link in links
                    if link.startswith("https://github.com/")}
        notes = self.text.split("## Review notes\n")[1]
        documents = [notes] + [p.read_text(encoding="utf8")
                               for p in (register.ROOT / "references").glob("*.md")]
        for text in documents:
            for _, url in register.LINK.findall(text):
                if not url.startswith("https://") or url.startswith(("https://example.org/", register.HOME)):
                    continue
                if re.fullmatch(r"https://github\.com/[^/]+", url):  # Personal profiles in the credits.
                    continue
                repo = url.split("/tree/")[0].split("/blob/")[0]
                if repo not in projects or register.PIN.match(url):
                    self.assertTrue(url in links, f"Record {url} in SOURCES.md")

    def test_broken_evidence_and_ambiguous_rows(self):
        line = next(line for line in self.text.splitlines() if line.startswith("| [Loom-foo]"))
        for change in (line[:-2], line.replace("Viktor", "=Viktor"), line.replace(" | ", " ", 1),
                       line + "\n" + line, line.replace(" · Viktor", " Viktor"),
                       line.replace("2026-12-15", "2026-02-30"), line.replace("c4f4781", "0000000"),
                       line.replace("...HEAD", "...other"), line.replace("01932efb", "01932efc", 1),
                       line.replace("ATTRIBUTION.md", "../outside.md"), line.replace("Origin ·", " ·")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                register.read(self.text.replace(line, change))

    def test_bad_address_and_inconsistent_history(self):
        with self.assertRaises(ValueError):
            register.read(self.text.replace("https://aiforui.dev/skills", "https://"))
        row = dict(source="Example", recorded_date="2026-12-25", loomix_commit="a" * 40)
        register.check_history([row], "a" * 40 + "\t2026-12-25\n")
        for history in ("", "a" * 40 + "\t2026-12-26", "b" * 40 + "\t2026-12-25"):
            with self.subTest(history=history), self.assertRaises(ValueError):
                register.check_history([row], history)

    def test_pending_use_has_no_invented_date(self):
        pending = self.text.replace("[1.0.0 · 2026-12-15][c4f4781]", "Unreleased")
        row = next(r for r in register.read(pending) if r["source"] == "Loom-foo")
        self.assertEqual(row["loomix_version"], "Unreleased")
        self.assertEqual((row["recorded_date"], row["loomix_commit"], row["evidence_url"]), ("", "", ""))

    def test_export_from_other_directory_preserves_reviews(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "sources.csv"
            command = [sys.executable, "-I", "-B", "-X", "utf8", str(register.ROOT / "tests/source_register.py"),
                       "--csv", str(output)]
            subprocess.run(command, cwd=tmp, check=True, capture_output=True)
            with output.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), len(register.read(self.text)))
            by_name = {r["source"]: r for r in rows}
            self.assertEqual(by_name["Loom-foo"]["upstream_revision"],
                             "01932efb38c2921258c14ddc5476ea845195ad01")
            self.assertEqual(by_name["Humanizer"]["loomix_version"], "3.2.0")
            self.assertEqual(by_name["Humanizer revisit"]["loomix_version"], "4.8.2")
            self.assertEqual(by_name["XIAS"]["upstream_version"], "Unpinned")
            self.assertEqual(by_name["XIAS"]["upstream_revision"], "")
            self.assertEqual(by_name["Styles → Token Migration"]["form"], "Format")
            before = output.read_bytes()
            self.assertNotEqual(subprocess.run(command, cwd=tmp, capture_output=True).returncode, 0)
            self.assertEqual(before, output.read_bytes())
