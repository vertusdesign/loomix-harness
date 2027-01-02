"""Evidence, negative cases and context-specific routing."""
import json
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))
import study
from profiles import discover
import routing
import workspace as ws
from argparse import Namespace


class Research(unittest.TestCase):
    def setUp(self):
        self.study = json.loads((BASE / "examples/study.json").read_bytes())
        self.f = self.study["findings"][0]

    def flags(self):
        return {row["code"] for row in study.check(self.study)["flags"]}

    def test_counterevidence_is_visible_without_content(self):
        self.assertEqual(self.flags(), {"reconcile-counterevidence"})
        self.f["claim"] = "PRIVATE"
        self.assertNotIn("PRIVATE", json.dumps(study.check(self.study)))
        self.f.update(contrary=[], confidence="high")
        self.assertEqual(self.flags(), {"single-origin"})
        self.f["support"].append("obs3")
        self.assertFalse(self.flags())
        for source in self.study["sources"]:
            source["method"] = "review"
        self.assertEqual(self.flags(), {"expert-only"})

    def test_missing_and_unvalidated(self):
        self.study["limits"] = []
        self.f.update(contrary=[], support=[], owner="")
        self.assertEqual(self.flags(), {"unsupported-claim", "state-limits", "incomplete-follow-up"})
        self.f.update(type="hypothesis", confidence="medium", support=["unknown"])
        self.assertIn("unvalidated-hypothesis", self.flags())
        self.assertIn("unresolved-source", self.flags())
        self.f.update(contrary=["unknown"])
        with self.assertRaises(ValueError):
            study.check(self.study)

    def test_typographic_spaces_are_text_and_invisible_text_is_not(self):
        self.study["decision"] = "Garder le panier\u00a0: oui"
        self.f["claim"] = "5\u202f000 visites"
        self.assertEqual(self.flags(), {"reconcile-counterevidence"})
        for bad in ("\u00a0", "\u200d", "a\u202eb", "a\u2028b"):
            self.f["claim"] = bad
            with self.subTest(bad=ascii(bad)), self.assertRaises(ValueError):
                study.check(self.study)

    def test_repeated_reference_or_unexpected_field(self):
        self.f["support"] *= 2
        with self.assertRaises(ValueError):
            study.check(self.study)
        self.f["support"] = []
        self.f["email"] = "PRIVATE"
        with self.assertRaises(ValueError):
            study.check(self.study)

    def test_routes(self):
        def route(*args):
            a = Namespace(intent=args, input=True, read=True, explain=False,
                          scope="unknown", level=None, risk=[])
            return routing._select(a, discover(["locales/de.json"]), ws.DEFAULT, {}, False)
        self.assertIn("loom-ux", route("ux-audit")["guides"])
        self.assertIn("study", route("ux-research", "service-design")["tools"])
        self.assertIn("localization", route("ui")["guides"])
        self.assertIn("system", route("design-system")["tools"])
        self.assertEqual(route("proofread")["use"], ["writing"])
        self.assertIn("localization", route("translate")["tools"])
        self.assertIn("Choose the local wording", route("translate")["guides"]["localization"])
        for intent in ("translate", "ux-audit", "design-audit", "localization"):
            a = Namespace(intent=[intent], input=False, read=True, explain=False,
                          scope="unknown", level=None, risk=[])
            cfg = dict(ws.DEFAULT, profiles=["wff"])
            self.assertIn("wff", routing._select(a, discover([]), cfg, {}, True)["guides"])
        for name in ("app.xcstrings", "res/values-fr/strings.xml", "app.xlf", "locales/de.json"):
            self.assertIn("localization", discover([name])["signals"])
