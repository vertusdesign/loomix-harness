"""Synthetic, offline draft checks. No mailbox or service required."""

import argparse
import contextlib
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME / "scripts"))
import outreach


class Outreach(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.file = self.root / "local" / "packet.json"
        self.files = self.file.parent / "attachments"
        self.files.mkdir(parents=True)
        self.packet = json.loads((HOME / "examples/outreach.json").read_bytes())
        self.draft = self.packet["drafts"][0]
        parser = argparse.ArgumentParser()
        outreach.register(parser.add_subparsers())
        self.args = parser.parse_args(["outreach", "--input", "local/packet.json"])

    def check(self):
        self.file.write_bytes(json.dumps(self.packet).encode())
        return outreach.command(self.root, self.args)

    def codes(self):
        report = self.check()
        self.assertFalse(report["drafts"][0]["review_matches"])
        self.assertIs(report["authorizes_action"], False)
        return {issue["code"] for issue in report["attention"]}

    def test_example_matches_but_grants_no_permission(self):
        with patch("subprocess.run", side_effect=AssertionError), \
                patch("socket.getaddrinfo", side_effect=AssertionError), \
                patch("socket.socket", side_effect=AssertionError):
            report = self.check()
        self.assertEqual(report["attention"], [])
        self.assertEqual(report["drafts"], [dict(draft=1, sha256=self.draft["reviewed_sha256"],
                                                  stop=False, review_matches=True)])
        self.assertIs(report["authorizes_action"], False)
        self.assertEqual(json.loads(self.file.read_bytes()), self.packet)
        self.assertEqual(set(self.root.rglob("*")), {self.file.parent, self.file, self.files})
        self.draft["reviewed_sha256"] = None
        self.assertEqual(self.codes(), {"review-needed"})

    def test_stop_overrides_a_matching_review_for_every_contact_state(self):
        for key in ("replied", "opted_out", "suppressed"):
            self.packet[key] = ["  READER@EXAMPLE.INVALID "]
            self.assertEqual(self.codes(), {key})
            self.assertTrue(self.check()["drafts"][0]["stop"])
            self.packet[key] = []

    def test_a_duplicate_blocks_both_drafts_and_leaves_other_contacts_alone(self):
        duplicate = dict(self.draft, recipient="Reader@example.invalid", subject="Follow-up")
        other = deepcopy(self.draft)
        other.update(recipient="another@example.invalid", reviewed_sha256=None)
        self.packet["sources"]["another"] = dict(self.packet["sources"]["workshop"],
                                                 recipient=other["recipient"])
        other["evidence"][1]["source"] = "another"
        self.packet["drafts"].extend([duplicate, other])
        other["reviewed_sha256"] = self.check()["drafts"][2]["sha256"]
        report = self.check()
        self.assertEqual([x["stop"] for x in report["drafts"]], [True, True, False])
        self.assertTrue(report["drafts"][2]["review_matches"])
        self.assertEqual([x["draft"] for x in report["attention"]
                          if x["code"] == "duplicate-recipient"], [1, 2])

    def test_each_line_needs_an_appropriate_source_even_after_a_fingerprint_match(self):
        original = self.draft["evidence"]
        for entry, code in (
            ({"kind": "personal", "source": "unknown"}, "missing-source"),
            ({"kind": "personal", "source": "guide"}, "wrong-recipient"),
            ({"kind": "fact", "source": "workshop"}, "personal-source-as-fact"),
            ({"kind": "copy"}, "no-personal-evidence"),
        ):
            original[1] = entry
            self.draft["reviewed_sha256"] = self.check()["drafts"][0]["sha256"]
            self.assertIn(code, self.codes())
        original.pop()
        self.assertIn("unmapped-lines", self.codes())

    def test_excerpt_must_match_a_whole_line_and_the_right_recipient(self):
        note = self.packet["sources"]["workshop"]
        note["recipient"] = "someone@example.invalid"
        self.assertEqual(self.codes(), {"wrong-recipient", "review-changed"})
        note["recipient"] = self.draft["recipient"]
        note["excerpt"] = "Unverified claim. " + note["excerpt"]
        self.assertEqual(self.codes(), {"unsupported-line", "review-changed"})
        issue = self.check()["attention"][0]
        self.assertEqual(issue, {"draft": 1, "line": 2, "code": "unsupported-line"})

    def test_changed_recipient_subject_body_or_reference_requires_new_review(self):
        for field in ("recipient", "subject", "body"):
            value = self.draft[field]
            self.draft[field] = value.upper() if field == "recipient" else value + " "
            self.assertEqual(self.codes(), {"review-changed"})
            self.draft[field] = value
        self.packet["sources"]["guide"]["reference"] = "Revised guide"
        self.assertEqual(self.codes(), {"review-changed"})

    def test_placeholders_reach_subject_and_body_even_on_unmapped_lines(self):
        for token in ("[first name]", "{{name}}", "<company>", "$user", "%NAME%", "TODO",
                      "｛ім’я｝", "*|FNAME|*"):
            self.draft["subject"] = "Hello " + token
            self.draft["body"] = "Hi\nHello\nAgain\nNo name\nHi " + token
            findings = self.check()["attention"]
            self.assertEqual([item["line"] for item in findings if item["code"] == "placeholder"],
                             [1, 6])

    def confirm(self, line):
        self.draft["body"] += "\n" + line
        self.draft["evidence"].append({"kind": "copy"})
        before = self.check()
        self.draft["reviewed_sha256"] = before["drafts"][0]["sha256"]
        after = self.check()
        self.draft["body"] = self.draft["body"][:-len(line) - 1]
        self.draft["evidence"].pop()
        return [{row["code"] for row in result["attention"]} for result in (before, after)]

    def test_amounts_and_reviewed_square_brackets_can_be_cleared(self):
        for line in ("Plans start at $5k per month.", "Prochain arrêt\u00a0: Lyon."):
            self.assertEqual(self.confirm(line), [{"review-changed"}, set()])
        for line in ("We use [ISO 9001] labels.", "［名前］"):
            self.assertEqual(self.confirm(line), [{"placeholder", "review-changed"}, set()])
        self.packet["sources"]["workshop"]["reference"] = "[2026] notes"
        self.assertEqual(self.codes(), {"source-placeholder", "review-changed"})
        self.draft["reviewed_sha256"] = self.check()["drafts"][0]["sha256"]
        self.assertTrue(self.check()["drafts"][0]["review_matches"])
        # The confirmation holds for that exact draft and never outranks a stop list.
        self.packet["replied"] = [self.draft["recipient"]]
        self.assertEqual(self.codes(), {"replied"})
        self.packet["replied"] = []
        self.draft["subject"] += " [draft]"
        self.assertEqual(self.codes(), {"placeholder", "source-placeholder", "review-changed"})

    def test_no_review_clears_a_template_field(self):
        for line in ("Hi {{name}}", "Hi $user", "Hi $user5", "TODO", "TO\u200dDO", "$\u200cuser", "[{{name}}]",
                     "[TODO] and [ISO 9001]", "<company>", "%NAME%", "%(name)s", "*|FNAME|*"):
            with self.subTest(line=ascii(line)):
                self.assertEqual(self.confirm(line), [{"placeholder", "review-changed"}, {"placeholder"}])

    def test_source_reference_cannot_be_a_template(self):
        self.packet["sources"]["workshop"]["reference"] = "TODO"
        self.draft["reviewed_sha256"] = self.check()["drafts"][0]["sha256"]
        self.assertEqual(self.codes(), {"source-placeholder"})

    def test_attachment_name_order_and_actual_binary_content_are_bound(self):
        for name in ("one.bin", "two.bin", "three.bin"):
            (self.files / name).write_bytes(b"\xff\x00")
        self.draft["attachments"] = ["one.bin", "two.bin"]
        self.assertEqual(self.codes(), {"review-changed"})
        self.draft["reviewed_sha256"] = self.check()["drafts"][0]["sha256"]
        self.assertEqual(self.check()["attention"], [])
        for names in ([], ["two.bin", "one.bin"], ["three.bin", "two.bin"]):
            self.draft["attachments"] = names
            self.assertEqual(self.codes(), {"review-changed"})
        self.draft["attachments"] = ["one.bin", "two.bin"]
        (self.files / "two.bin").write_bytes(b"\xff\x01")
        self.assertEqual(self.codes(), {"review-changed"})

    def test_unsafe_attachment_names_links_and_byte_limits(self):
        (self.files / "one").write_bytes(b"abc")
        for names in (["../packet.json"], ["c:\\private"], ["https://example.invalid"], ["NUL"],
                      ["one", "ONE"], ["private"], [False]):
            self.draft["attachments"] = names
            with self.assertRaisesRegex(ValueError, "^" + outreach.INVALID + "$"):
                self.check()
        self.draft["attachments"] = ["one"]
        with patch.object(outreach, "FILE", 2), self.assertRaises(ValueError):
            self.check()
        (self.files / "two").write_bytes(b"def")
        self.draft["attachments"].append("two")
        with patch.object(outreach, "TOTAL", 5), self.assertRaises(ValueError):
            self.check()
        try:
            (self.files / "link").symlink_to(self.files / "two")
        except OSError:
            return
        self.draft["attachments"] = ["link"]
        with self.assertRaises(ValueError):
            self.check()

    def test_strict_packet_and_address_check(self):
        for field, value in (
            ("send", True), ("reviewed_sha256", True), ("recipient", "a@b.test, user@a.test"),
            ("recipient", "a@b.test\nBcc: c@d.test"), ("recipient", "a@a..test"),
            ("subject", "\ud800"), ("subject", "Header\rhidden"), ("body", "\0"),
            ("evidence", [{"kind": "copy", "send": True}]), ("attachments", "one"),
        ):
            self.packet["drafts"][0] = dict(self.draft, **{field: value})
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.check()
        self.packet["drafts"][0] = self.draft
        del self.packet["suppressed"]
        with self.assertRaises(ValueError):
            self.check()
        for raw in (b'{"private":1,"private":2}', b"\xff", b"[" * 1200, b" " * 262145):
            self.file.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "^" + outreach.INVALID + "$"):
                outreach.command(self.root, self.args)

    def test_cli_exit_and_reports_never_echo_private_content(self):
        import loom

        for status in (0, 1, 2):
            if status == 1:
                self.draft.update(subject="Private draft", attachments=["private.bin"])
                (self.files / "private.bin").write_bytes(b"Private data")
            elif status == 2:
                self.draft["attachments"] = ["missing-private.bin"]
            self.file.write_bytes(json.dumps(self.packet).encode())
            argv = ["loom", "--root", str(self.root), "outreach", "--input", self.args.input]
            output, errors = io.StringIO(), io.StringIO()
            with patch.object(sys, "argv", argv), contextlib.redirect_stdout(output), \
                    contextlib.redirect_stderr(errors):
                self.assertEqual(loom.main(), status)
            log = (output.getvalue() + errors.getvalue()).lower()
            for value in ("reader", "example.invalid", "workshop", "private", "checklist", "guide"):
                self.assertNotIn(value, log)
            if status != 2:
                self.assertIs(json.loads(output.getvalue())["authorizes_action"], False)
