"""Synthetic Apple and Android inputs, local file boundaries and review binding."""

import argparse
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))
import catalogs
import localization


def apple_plural(kind="d", **forms):
    return plistlib.dumps({"items": {
        "NSStringLocalizedFormatKey": "%#@count@",
        "count": dict(NSStringFormatSpecTypeKey="NSStringPluralRuleType", NSStringFormatValueTypeKey=kind, **forms),
    }})


def unit(value, state="translated"):
    return {"stringUnit": {"value": value, "state": state}}


class CatalogTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        parser = argparse.ArgumentParser()
        localization.register(parser.add_subparsers(required=True))
        self.args = parser.parse_args(["localization", "--catalogs", "native.json"])
        self.source = dict(locale="en", cardinal=["one", "other"], files=["en.strings"])
        self.target = dict(locale="fr", platform="ios", cardinal=["one", "other"], direction="ltr",
                           audience="Readers", domain="Library", files=["fr.strings"], glossary={}, review={})
        self.manifest = dict(version=1, build="demo-1", source=self.source, targets=[self.target])

    def put(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value if isinstance(value, bytes) else value.encode("utf-8"))
        return path

    def check(self):
        self.put("native.json", json.dumps(self.manifest))
        return localization.command(self.root, self.args)

    def invalid(self):
        with self.assertRaisesRegex(ValueError, "^" + localization.INVALID + "$"):
            self.check()

    def test_strings_comments_utf16_repeated_escapes_and_missing_paragraph(self):
        self.put("en.strings", r'''
            // An actual note
            "private.key" = "First\n\nSecond %@"; /* inline */
            "action" = "Open with %@";
            "quote" = "\"%1$@\" \U0026 %2$@";
            "missing" = "Close";'''.encode("utf-16"))
        self.put("fr.strings", r'''
            "private.key" = "Privé %@";
            "action" = "%@";
            "quote" = "\"%2$@\" & %1$@";
            "new" = "Nouvelle";''')
        with patch("socket.getaddrinfo", side_effect=AssertionError), patch("subprocess.run", side_effect=AssertionError):
            result = self.check()
        counts = result["counts"]
        for name in ("markup", "paragraph", "empty", "missing_message", "extra_message", "review_runtime"):
            self.assertEqual(counts[name], 1)
        self.assertNotIn("placeholder", counts)
        self.assertNotIn("private", json.dumps(result))
        self.assertNotIn("Privé", json.dumps(result, ensure_ascii=False))
        self.assertFalse((self.root / ".loom").exists())

    def test_stringsdict_merges_tables_and_checks_category_and_argument(self):
        self.source["files"].append("en.stringsdict")
        self.target["files"].append("fr.stringsdict")
        self.put("en.strings", '"open" = "Open";')
        self.put("fr.strings", '"open" = "Ouvrir";')
        self.put("en.stringsdict", apple_plural(one="%d book", other="%d books"))
        self.put("fr.stringsdict", apple_plural(other="Livres"))
        report = self.check()
        self.assertEqual(report["messages"], 2)
        self.assertEqual(report["counts"]["plural"], 1)
        self.assertEqual(report["counts"]["placeholder"], 1)
        self.put("fr.stringsdict", apple_plural("lld", one="%lld livre", other="%lld livres"))
        self.invalid()
        self.put("fr.stringsdict", apple_plural(one="%d livre", other="%d livres"))
        self.assertEqual(set(self.check()["counts"]), {"review_" + key for key in localization.REVIEWS})
        self.put("fr.strings", '"items" = "Secret";')
        self.invalid()

    def test_late_missing_key_remains_visible_with_many_review_and_layout_findings(self):
        self.put("en.strings", r'"body" = "Open\n\nBook"; "close" = "Close";')
        langs = "bg cs da de el es fi fr hu it ja ko nl no pl pt ro sk sv tr uk vi zh".split()
        self.manifest["targets"] = []
        for lang in langs:
            path = lang + ".strings"
            self.manifest["targets"].append(dict(self.target, locale=lang, files=[path]))
            self.put(path, '"body" = "Read";' + ('' if lang == langs[-1] else '"close" = "Done";'))
        result = self.check()
        self.assertEqual(result["counts"]["paragraph"], len(langs))
        self.assertEqual(len(result["findings"]), 32)
        self.assertIn(dict(code="missing_message", target=len(langs), message=2, form=None), result["findings"])

    def test_xcstrings_source_key_fallback_absent_language_unfinished_units_and_plural(self):
        self.source["files"] = ["Book.xcstrings"]
        del self.target["files"]
        self.manifest["targets"].append(dict(self.target, locale="it"))
        strings = {
            "Welcome %@": {"localizations": {"fr": unit("Bienvenue %d")}},
            "action": {"localizations": {"en": unit("Open"), "fr": unit("Ouvrir", "new")}},
            "ignore": {"shouldTranslate": False},
            "pages": {"localizations": {
                "en": {"variations": {"plural": {"one": unit("%d page"), "other": unit("%d pages")}}},
                "fr": {"variations": {"plural": {"one": unit("%d page", "needs_review"), "other": unit("%d pages")}}},
            }},
        }
        self.put("Book.xcstrings", json.dumps(dict(version="1.0", sourceLanguage="en", strings=strings)))
        with patch.object(catalogs, "read_local", wraps=catalogs.read_local) as read:
            result = self.check()
        self.assertEqual(read.call_count, 1)
        self.assertEqual((result["targets"], result["messages"]), (2, 3))
        counts = result["counts"]
        self.assertEqual((counts["placeholder"], counts["plural"], counts["missing_message"]), (1, 1, 4))
        self.source["locale"] = "de"
        self.invalid()

    def test_android_plural_entities_exclusions_quantities_and_watch(self):
        self.source["files"] = ["res/values/strings.xml"]
        self.target.update(files=["res/values-fr/strings.xml"], platform="wff")
        self.put("res/values/strings.xml", r"""<?xml version="1.0" encoding="utf-8"?>
            <resources>
              <string name="brand" translatable="false">Read</string>
              <string name="go">Open &amp; read\n\n%1$s</string>
              <plurals name="pages"><item quantity="one">%1$d page</item>
                <item quantity="other">%1$d pages</item></plurals>
            </resources>""")
        self.put("res/values-fr/strings.xml", r"""<resources>
              <string name="go">Ouvrir \u0026 lire %1$s</string>
              <plurals name="pages"><item quantity="one">%1$s page</item></plurals>
            </resources>""")
        report = self.check()
        self.assertEqual(report["messages"], 2)
        counts = report["counts"]
        self.assertEqual([counts[k] for k in ("paragraph", "placeholder", "plural", "review_watch")], [1] * 4)
        self.assertNotIn("missing_message", counts)

    def test_catalog_notes_terms_and_reviews_bind_to_exact_inputs_and_build(self):
        self.put("en.strings", '"book" = "Book";')
        self.put("fr.strings", '"book" = "Livre";')
        self.source["notes"] = {"book": dict(context="Button", terms=["book"])}
        self.target["glossary"]["book"] = dict(register="neutral", allowed=["Roman"], avoid=[])
        self.assertIn("term_missing", self.check()["counts"])
        self.target["glossary"]["book"]["allowed"] = ["Livre"]
        self.target["review"] = dict(language="L", runtime="T", layout="V", accessibility="A",
                                     revision=self.check()["revisions"][0])
        self.assertFalse(self.check()["attention"])
        for path, text in [("en.strings", '"book" = "Book";'), ("fr.strings", '"book" = "Livre";')]:
            self.put(path, "// new note\n" + text)
            self.assertIn("stale_review", self.check()["counts"])
            self.put(path, text)
        self.manifest["build"] = "demo-2"
        self.assertIn("stale_review", self.check()["counts"])

    def test_invalid_strings_duplicate_plist_keys_and_incompatible_patterns(self):
        self.put("en.strings", '"key" = "Book";')
        for value in ('"secret" = "X"; garbage', '"key" = "X"; "key" = "Y";', '"key" = "X"',
                      r'"key" = "\Z";', r'"key" = "\UD800";', "/* unterminated", b"\xff"):
            self.put("fr.strings", value)
            self.invalid()
        self.target["files"] = ["fr.stringsdict"]
        valid = apple_plural(one="Un", other="Plus")
        for value in (valid.replace(b"other", b"one"), valid.replace(b"%#@count@", b"%#@n@ %#@count@"),
                      valid.replace(b"NSStringPluralRuleType", b"private"), b"bplist00"):
            self.put("fr.stringsdict", value)
            self.invalid()

    def test_xcstrings_sentence_keys_and_blank_entries(self):
        self.source["files"] = ["Book.xcstrings"]
        del self.target["files"]
        def report(**strings):
            self.put("Book.xcstrings", json.dumps(dict(version="1.0", sourceLanguage="en", strings=strings)))
            return self.check()
        sentence = "Your changes are saved on this device. " * 30
        self.assertGreater(len(sentence), 1024)
        french = {"localizations": {"fr": unit("Modifications enregistrées.")}}
        blank = {"localizations": {"en": unit(""), "fr": unit(" ")}}
        result = report(**{sentence: french, "Short": french, "": {}, " ": blank, "\n": {"extractionState": "stale"}})
        self.assertEqual(result["messages"], 2)
        self.assertEqual({code for code in result["counts"] if not code.startswith("review_")}, set())
        self.assertEqual(report(**{sentence: {}, "": {}})["counts"]["missing_message"], 1)
        # Visible text below a blank key must not disappear, and a blank entry is still checked.
        for bad in ({"": french}, {" ": {"localizations": {"en": unit("Book"), "fr": unit("Livre")}}},
                    {"": {"localizations": {"fr": unit("", "private")}}}, {"": {"private": 1}}, {"": {}},
                    {"k" * 8193: french}):
            self.put("Book.xcstrings", json.dumps(dict(
                version="1.0", sourceLanguage="en", strings=bad if bad == {"": {}} else dict(bad, Short=french))))
            with self.subTest(key=ascii(next(iter(bad)))[:9]):
                self.invalid()

    def test_unsupported_xcstrings_shapes_are_not_accepted_as_missing(self):
        self.source["files"] = ["Book.xcstrings"]
        del self.target["files"]
        for item in ({"variations": {"device": {}}}, {"substitutions": {}, **unit("Bonjour")},
                     unit("Hello", "unknown"), {"stringUnit": {"value": 3}}, None):
            strings = {"Book": {"localizations": {"fr": item}}}
            self.put("Book.xcstrings", json.dumps(dict(version="1.0", sourceLanguage="en", strings=strings)))
            self.invalid()
        self.put("Book.xcstrings", '{"strings":{},"strings":{},"version":"1.0","sourceLanguage":"en"}')
        self.invalid()

    def test_reject_xml_entities_includes_rich_text_and_unknown_resources(self):
        self.source["files"] = ["strings.xml"]
        self.target["files"] = ["fr/strings.xml"]
        self.put("strings.xml", '<resources><string name="x">Book</string></resources>')
        for bad in (
            '<!DOCTYPE resources [<!ENTITY e SYSTEM "file:///private">]><resources>&e;</resources>',
            '<!DOCTYPE resources SYSTEM "https://example.test/secret"><resources/>',
            '<resources xmlns:x="' + 'z' * 300 + '"/>',
            """<?xml version="1.0'?><resources/>""",
            '<resources><string name="x"><b>Book</b></string></resources>',
            '<resources><string name="x">@string/other</string></resources>',
            '<resources><plurals name="x"><item quantity="one"/><item quantity="one"/></plurals></resources>',
            '<resources><string name="x"/><string name="x"/></resources>',
            '<resources><string-array name="x"/></resources>', '<resources>',
        ):
            self.put("fr/strings.xml", bad)
            self.invalid()

    def test_manifest_does_not_mix_inputs_or_override_messages(self):
        self.put("en.strings", '"open" = "Open";')
        self.put("fr/strings.xml", '<resources><string name="open">Ouvrir</string></resources>')
        for paths in (["fr/strings.xml"], ["Book.xcstrings"], ["Book.strings"] * 9, [], None):
            self.target["files"] = paths
            self.invalid()
        self.target["messages"] = {"open": "Ouvrir"}
        with patch.object(catalogs, "read_local", side_effect=AssertionError):
            self.invalid()
        del self.target["messages"]
        self.put("fr.strings", '"open" = "Ouvrir";')
        self.target["files"] = ["fr.strings"]
        self.source["notes"] = {"unknown": dict(context="Not in the source", terms=[])}
        self.invalid()

    def test_catalog_paths_budget_and_ordinary_input_isolation(self):
        self.put("en.strings", '"key" = "Book";')
        self.put("fr.strings", '"key" = "Livre";')
        self.check()
        with patch.object(catalogs, "read_local", side_effect=AssertionError), self.assertRaises(ValueError):
            localization.command(self.root, argparse.Namespace(input="native.json"))
        with patch.object(catalogs, "TOTAL", 20):
            self.invalid()
        os.link(self.root / "fr.strings", self.root / "hard.strings")
        for path in ("../secret.strings", ".git/private.strings", "en.strings", "hard.strings",
                     "fr.strings", str(self.root / "en.strings"), "secrets.txt", None):
            self.target["files"] = [path]
            self.invalid()
        self.target["files"] = ["huge.strings"]
        self.put("huge.strings", b" " * (catalogs.FILE + 1))
        self.invalid()

    def test_cli_accepts_reviewed_files_then_fails_closed_without_echoing_input(self):
        self.put("en.strings", '"open" = "Open";')
        self.put("fr.strings", '"open" = "Ouvrir";')
        self.target["review"] = dict(language="L", runtime="T", layout="V", accessibility="A",
                                     revision=self.check()["revisions"][0])
        self.check()
        for expected, message in ((0, '"open" = "Ouvrir";'), (1, '"other" = "private";'), (2, "private")):
            self.put("fr.strings", message)
            out = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(BASE / "scripts/loomix.py"),
                                  "--root", str(self.root), "localization", "--catalogs", "native.json"],
                                 stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
            self.assertEqual(out.returncode, expected, out.stderr)
            self.assertNotIn(b"private", out.stdout + out.stderr)
        self.assertFalse((self.root / ".loom").exists())
