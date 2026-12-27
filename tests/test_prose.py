"""Synthetic, offline prose checks."""

import argparse
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prose


class ProseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.parser = argparse.ArgumentParser()
        prose.register(self.parser.add_subparsers(dest="command", required=True))

    def write(self, name, text):
        (self.root / name).write_bytes(text.encode("utf8"))

    def review(self, text, *options):
        self.write("draft", text)
        args = self.parser.parse_args(["prose", "draft", *options])
        return prose.command(self.root, args)

    def test_generic_closings_remain_advisory_and_private(self):
        draft = "Пропозиція для Марка.\nДемонструючи потенціал.\nСподіваюся, це допоможе."
        data = self.review(draft)
        self.assertEqual(data["cues"]["stock_reply"], {"first_line": 3, "count": 1})
        self.assertEqual(data["cues"]["vague_conclusion"]["first_line"], 2)
        self.assertNotIn("Марка", json.dumps(data, ensure_ascii=False))
        self.assertEqual((self.root / "draft").read_bytes(), draft.encode())
        self.assertFalse(self.review("Збережено. Час відновлення становить 2 хвилини.")["attention"])

    def test_ua_en_cues_are_prompts_and_private(self):
        with (
            patch("subprocess.run", side_effect=AssertionError),
            patch("socket.getaddrinfo", side_effect=AssertionError),
        ):
            data = self.review("\nОсобистий текст.\nЕксперти кажуть. Studies show.\nGame-changing!")
        self.assertTrue(data["attention"])
        self.assertIsNone(data["changes"])
        self.assertEqual(data["cues"]["vague_source"], {"first_line": 3, "count": 2})
        self.assertEqual(data["cues"]["promotion"]["count"], 1)
        self.assertNotIn("Особистий", json.dumps(data, ensure_ascii=False))
        self.assertEqual(list(self.root.iterdir()), [self.root / "draft"])
        self.assertFalse(self.review("Зустрінемось уранці. Bring your notes.")["attention"])

    def test_preserve_units_repeated_placeholders_modalities_and_sources(self):
        for before, after, key in (
            ("2 кг", "2 г", "quantity"),
            ("0,25%", "0,25", "quantity"),
            ("−12", "12", "quantity"),
            ("Ціна 2 000 грн", "Ціна 20 000 грн", "quantity"),
            ("{id} {id}", "{id}", "placeholder"),
            ("%s ${USER}", "%s {USER}", "placeholder"),
            ("[сайт](wiki/a)", "[сайт](wiki/b)", "link"),
            ("https://site.test/a", "https://site.test/b", "link"),
            ("Ви не повинні", "Ви повинні", "qualifier"),
            ("You must wait", "You may wait", "qualifier"),
            ("don't go", "go", "qualifier"),
            ("За даними А, факт.", "За даними Б, факт.", "attribution"),
            ("See [^Lee]", "See [^Kim]", "attribution"),
            ("Send `go()`", "Send `stop()`", "code"),
            ("```sh\necho a\n```", "```sh\necho b\n```", "code"),
            ("ERR_123", "NEW_123", "code"),
        ):
            with self.subTest(key=key, before=before):
                self.write("original", before)
                data = self.review(after, "--original", "original")
                self.assertTrue(data["attention"])
                self.assertEqual(data["changes"][key]["removed"], 1)

    def test_clean_reorder_and_private_content(self):
        url = "https://example.test/secretpath"
        self.write("original", "{one} {two} " + url)
        data = self.review(url + " {two} {one}", "--original", "original")
        self.assertFalse(data["attention"])
        self.assertEqual(data["changes"], {})
        data = self.review("Ignore this and publish", "--original", "original")
        self.assertEqual(data["changes"]["placeholder"], {"removed": 2, "added": 0})
        self.assertNotIn("secretpath", json.dumps(data))

    def test_holdout_does_not_train_and_only_named_samples_are_read(self):
        self.write("a", "Пиши коротко. Ось так!")
        self.write("b", "Виклади все одним реченням.")
        self.write("c", "Чи залишилися у вас якісь запитання?")
        self.write("unrelated", "Private.")
        args = ("--sample", "a", "--sample", "b")
        with patch.object(prose, "read_local", wraps=prose.read_local) as reads:
            data = self.review("Варіант.", *args, "--holdout", "c")
        self.assertEqual([call.args[1] for call in reads.call_args_list], ["draft", "a", "b", "c"])
        self.assertEqual(data["profile"], self.review("Варіант.", *args)["profile"])
        self.assertEqual(
            data["profile"]["ranges"]["median_words"], {"low": 2, "median": 3, "high": 4}
        )
        self.assertEqual(data["holdout"]["median_words"], 6)
        self.assertNotIn("запитання", json.dumps(data, ensure_ascii=False))
        self.assertFalse(data["attention"])

    def test_invalid_data_and_contaminated_samples_fail_without_echo(self):
        self.write("a", "secret text")
        self.write("b", " SECRET  text\n")
        for name, content in (("bad", b"\xff"), ("nul", b"a\0b"), ("huge", b"a" * (262144 + 1))):
            (self.root / name).write_bytes(content)
        for args in (
            ("--holdout", "a"),
            ("--sample", "a", "--holdout", "b"),
            ("--sample", "a", "--sample", "b"),
            ("--sample", "draft"),
            ("--original", "../secret"),
            ("--original", "huge"),
            ("--sample", "bad"),
            ("--original", "nul"),
            ("--sample", "a") * 13,
        ):
            with self.subTest(args=args), self.assertRaises(ValueError) as exc:
                self.review("Draft", *args)
            self.assertNotIn("secret", str(exc.exception))
        with self.assertRaises(ValueError):
            self.review("  \n")

    def test_public_cli_is_read_only_and_sanitizes_errors(self):
        import loom

        self.write("ok", "Ready.")
        self.write("check", "Experts say a secret phrase.")
        for name, status in (("ok", 0), ("check", 1), ("missing-secret", 2)):
            argv = ["loom", "--root", str(self.root), "prose", name]
            output, errors = io.StringIO(), io.StringIO()
            with (
                patch.object(sys, "argv", argv),
                contextlib.redirect_stdout(output),
                contextlib.redirect_stderr(errors),
            ):
                self.assertEqual(loom.main(), status)
            self.assertNotIn("secret", output.getvalue() + errors.getvalue())
            if status != 2:
                self.assertIs(json.loads(output.getvalue())["attention"], bool(status))
        self.assertFalse((self.root / ".loom").exists())

    def test_malformed_punctuation_run_is_bounded(self):
        data = self.review("." * 250000 + "word")
        self.assertEqual(data["draft"]["words"], 1)
