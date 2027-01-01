"""Synthetic locale, resource and review counterexamples."""

import argparse
import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))
import localization


class LocalizationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=BASE)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.file = self.root / "sample.json"
        self.data = json.loads((BASE / "examples/localization.json").read_bytes())
        self.target = self.data["targets"][0]
        self.messages = self.target["messages"]
        parser = argparse.ArgumentParser()
        localization.register(parser.add_subparsers(dest="command", required=True))
        self.args = parser.parse_args(["localization", "--input", "sample.json"])

    def run_check(self):
        self.file.write_bytes(json.dumps(self.data, ensure_ascii=False).encode("utf8"))
        return localization.command(self.root, self.args)

    def counts(self):
        return self.run_check()["counts"]

    def test_example_only_needs_real_reviews_and_reads_one_file(self):
        with patch("socket.getaddrinfo", side_effect=AssertionError), patch(
            "subprocess.run", side_effect=AssertionError
        ):
            result = self.run_check()
        self.assertEqual(
            result["counts"],
            dict(review_language=3, review_usage=3, review_accessibility=3,
                 review_runtime=3, review_layout=3, review_watch=1),
        )
        self.assertTrue(result["attention"])
        self.assertEqual((result["targets"], result["messages"]), (3, 3))
        self.assertEqual(list(self.root.iterdir()), [self.file])
        self.assertNotIn("телефоні", json.dumps(result, ensure_ascii=False))

    def test_review_references_are_bound_to_build_and_context(self):
        self.data["targets"] = [self.target]
        self.target["glossary"]["lap"]["register"] = "slang"
        self.target["review"] = dict(
            language="L1", runtime="T1", layout="V1", watch="W1", accessibility="A1"
        )
        self.assertIn("stale_review", self.counts())
        self.target["review"]["revision"] = self.run_check()["revisions"][0]
        self.assertEqual(self.counts(), {"review_usage": 1})
        self.target["review"]["usage"] = "U1"
        self.assertFalse(self.run_check()["attention"])
        for field, key, change in (
            (self.data, "build", "version-2"),
            (self.data["source"]["messages"]["best"], "context", "New spoken prompt"),
            (self.target, "audience", "Professional runners"),
            (self.target, "domain", "Motorsport"),
            (self.target, "locale", "uk-CA"),
            (self.target["glossary"]["lap"], "allowed", ["коло", "кіл"]),
            (self.messages, "phone", "На телефоні"),
        ):
            old = field[key]
            field[key] = change
            self.assertIn("stale_review", self.counts(), key)
            field[key] = old

    def test_region_terminology_and_false_substrings(self):
        self.data["targets"][1]["messages"]["phone"] = "Abrir en el móvil"
        self.messages["best"] = "Найшвидше колосся за {time}"
        self.messages["laps"]["many"] = "{count} кіл за раунд"
        counts = self.counts()
        self.assertEqual(counts.get("term_missing", 0), 2)
        self.assertEqual(counts.get("term_avoided", 0), 2)
        self.messages["best"] = "Найкраще {time}"
        self.target["glossary"]["lap"]["allowed"] = ["time"]
        self.assertEqual(self.counts().get("term_missing", 0), 6)

    def test_translated_content_and_shared_matching_policy(self):
        for original, target in [("<b>Save</b>", "<b></b>"), ("Open {title}", "{title}")]:
            self.assertIn("empty", list(localization._compare(localization._scan(original), target, [])))
        self.assertFalse(list(localization._compare(localization._scan("{time}"), "{time}", [])))
        for source, target in (("[HEART_RATE]", "[STEP_COUNT]"), ("[MIN_Z]", "[SEC_Z]")):
            self.assertIn("placeholder", list(localization._compare(localization._scan(source), target, [])))
        other = json.loads(json.dumps(self.data["targets"][1]))
        other.update(platform="desktop")
        other["glossary"]["phone"]["match"] = "literal"
        self.data["targets"].append(other)
        self.assertIn("term_conflict", self.counts())

    def test_script_and_combining_marks(self):
        self.target.update(locale="zh-Hant-TW", cardinal=["other"])
        self.messages.update(laps={"other": "{count} 圈"}, best="最快一圈用時 {time}")
        self.target["glossary"]["lap"].update(allowed=["圈"], match="literal")
        self.data["targets"][2]["messages"]["phone"] = "Abrir en el mo\u0301vil"
        self.assertNotIn("term_missing", self.counts())

    def test_missing_and_extra_entries_and_plural_categories(self):
        del self.messages["phone"]
        self.messages["unexpected"] = "Extra"
        del self.messages["laps"]["few"]
        self.messages["laps"]["two"] = "{count} кола"
        self.messages["laps"]["many"] = "\u200b"
        del self.target["glossary"]["phone"]
        counts = self.counts()
        for issue in ("missing_message", "extra_message", "plural", "empty", "missing_term"):
            self.assertIn(issue, counts)
        self.messages["laps"] = "{count} кіл"
        self.assertIn("plural", self.counts())
        self.messages["laps"] = dict(one="{count} коло", few="два кола",
                                     many="{count} кіл", other="{count} кола")
        self.assertEqual(self.counts().get("placeholder", 0), 1)

    def test_tokens_protect_argument_identity_order_types_and_structure(self):
        for original, translated, finding in (
            ("{name} {count}", "{count} {name}", None),
            ("%1$@ %2$.2f %3$lld %%", "%3$lld %% %2$.2f %1$@", None),
            ("%(total)d ${id} {{name}}", "{{name}} ${id} %(total)d", None),
            ("%L1 %2 %n", "%2 %n %L1", None),
            ("%L1 %2", "%L1 %L1", "placeholder"),
            ("%1$s %2$d", "%2$s %1$d", "placeholder"),
            ("%s %d", "%d %s", "placeholder"),
            ("{time} {time}", "{time}", "placeholder"),
            ("{x:.2f}", "{x:.3f}", "placeholder"),
            ("%02d", "%d", "placeholder"),
            ("<b>{time}</b>\n", "<b>{time}</i>", "markup"),
            ("https://example.test/x", "https://example.test/y", "link"),
            ("2 kg", "2 g", "quantity"),
            ("{bad", "{bad", "unsupported_format"),
            ("{n, plural, other {#}}", "{n, plural, other {#}}", "unsupported_format"),
        ):
            with self.subTest(original=original):
                self.data["targets"] = [self.target]
                self.data["source"]["messages"]["best"]["text"] = original
                self.messages["best"] = "коло " + translated
                issues = [code for code in self.counts() if not code.startswith("review_")]
                if finding:
                    self.assertIn(finding, issues)
                else:
                    self.assertEqual(issues, [])

    def test_percentage_ends_a_number_but_formats_stay_protected(self):
        self.data["targets"] = [self.target]
        def issues(original, translated):
            self.data["source"]["messages"]["best"]["text"] = original
            self.messages["best"] = "коло " + translated
            return {code for code in self.counts() if not code.startswith("review_")}
        for text in ("20%.", "20%-ва", "20 %.", "20\u00a0%, 5\u202f%.", "(20%)", "10%-20%", "20%+", "20%以下",
                     "20%-Rabatt", "٢٠%.", "20%...", "20%"):
            with self.subTest(text=text):
                self.assertEqual(issues(text, text), set())
        for text in ("%.", "%-", "20%.f", "20%.*f", "20%-*d", "20%y", "20%_", "20%(my name)s", "20%1$-*d",
                     "{name}%y", "%d%.", "n%."):
            with self.subTest(text=text):
                self.assertIn("unsupported_format", issues(text, text))
        for text in ("%.1f", "%-5d", "%+d", "%#x", "%(name)s", "20%.1f", "20%-5d", "5%d", "100%s."):
            with self.subTest(text=text):
                self.assertEqual(issues(text, text), set())
                self.assertIn("placeholder", issues(text, "x"))
                self.assertIn("placeholder", issues(text, text + " %c"))

    def test_a_key_may_be_as_long_as_a_message(self):
        source = self.data["source"]["messages"]
        for size in (129, 8192):
            source["k" * size] = dict(source["best"], context="Result")
            for row in self.data["targets"]:
                row["messages"]["k" * size] = row["messages"]["best"]
        self.assertEqual({code for code in self.counts() if not code.startswith("review_")}, set())
        source["k" * 8193] = source["best"]
        with self.assertRaisesRegex(ValueError, localization.INVALID):
            self.run_check()

    def test_mixed_direction_needs_review_and_detects_unpaired_isolates(self):
        self.target.update(direction="rtl", locale="ar-EG")
        self.messages["phone"] = "افتح على الهاتف"
        self.target["glossary"]["phone"]["allowed"] = ["الهاتف"]
        self.messages["best"] = "أسرع لفة في \u2068{time}\u2069"
        self.assertIn("review_bidi", self.counts())
        self.assertNotIn("bidi_controls", self.counts())
        for broken in ("\u2068", "\u2069", "\u202e", "\u2067\n\u2069"):
            self.messages["best"] = broken + "{time}"
            self.assertIn("bidi_controls", self.counts())

    def test_invalid_schema(self):
        for field, key, bad in (
            (self.data, "version", True),
            (self.data, "targets", []),
            (self.data, "targets", [self.target, dict(self.target, locale="UK-ua")]),
            (self.target, "locale", "uk_UA"),
            (self.target, "direction", "auto"),
            (self.target, "cardinal", ["one"]),
            (self.target, "cardinal", ["other", "other"]),
            (self.target, "cardinal", ["other", []]),
            (self.target, "review", {"language": True}),
            (self.target, "review", {"pending": False}),
            (self.target, "audience", ""),
            (self.target["glossary"]["lap"], "allowed", []),
            (self.target["glossary"]["lap"], "avoid", ["коло"]),
            (self.target["glossary"]["lap"], "register", "unknown"),
            (self.messages, "phone", False),
            (self.messages["laps"], "many", None),
            (self.data["source"]["messages"]["best"], "text", {"other": "No one"}),
        ):
            with self.subTest(key=key, bad=bad):
                old = field[key]
                field[key] = bad
                with self.assertRaises(ValueError):
                    self.run_check()
                field[key] = old

    def test_bad_files_and_paths_fail_without_disclosing_input(self):
        for data in (b"\xff", b"[]", b'{"secret":1,"secret":2}', b'{"secret":NaN}',
                     b"[" * 1100, b"a" * (localization.LIMIT + 1)):
            self.file.write_bytes(data)
            with self.assertRaises(ValueError) as exc:
                localization.command(self.root, self.args)
            self.assertNotIn("secret", str(exc.exception))
        self.run_check()
        os.link(self.file, self.root / "copy")
        for name in ("sample.json", "../secret", ".git/secret", str(self.file), "secret"):
            self.args.input = name
            with self.assertRaises(ValueError) as exc:
                localization.command(self.root, self.args)
            self.assertNotIn("secret", str(exc.exception))

    def test_diagnostics_are_bounded_and_omit_untrusted_identifiers(self):
        for number in range(80):
            self.messages["secret" + str(number)] = "Secret"
        report = self.run_check()
        self.assertEqual(report["counts"]["extra_message"], 80)
        self.assertLessEqual(len(report["findings"]), 32)
        self.assertNotIn("secret", json.dumps(report).lower())

    def test_same_context_on_another_platform_cannot_reverse_a_term(self):
        other = copy.deepcopy(self.data["targets"][1])
        other["platform"] = "web"
        self.data["targets"].append(other)
        self.assertNotIn("term_conflict", self.counts())
        other["glossary"]["phone"].update(allowed=["teléfono"], avoid=["celular"])
        other["messages"]["phone"] = "Abrir en el teléfono"
        self.assertEqual(self.counts().get("term_conflict", 0), 1)
        other["audience"] = "A different readership"
        self.assertNotIn("term_conflict", self.counts())

    def test_cli_exit_codes_in_an_unbound_root(self):
        import loom

        self.data["targets"] = [self.target]
        self.target["review"] = dict(
            revision=self.run_check()["revisions"][0],
            language="L", layout="R", watch="W", usage="U", accessibility="A", runtime="T",
        )
        for status in (0, 1, 2):
            self.run_check()
            name = "sample.json" if status != 2 else "secret-file"
            argv = ["loom", "--root", str(self.root), "localization", "--input", name]
            out, err = io.StringIO(), io.StringIO()
            with patch.object(sys, "argv", argv), contextlib.redirect_stdout(out):
                with contextlib.redirect_stderr(err):
                    self.assertEqual(loom.main(), status)
            self.assertNotIn("secret", out.getvalue() + err.getvalue())
            self.messages["phone"] = "secret"
        self.assertFalse((self.root / ".loom").exists())
