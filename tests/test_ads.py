"""Offline paid media reconciliation on synthetic exports."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import ads
import business


def sample():
    return json.loads((ROOT / "examples/ads.json").read_bytes())


def disjoint():
    data = sample()
    data[1].update(count=1, revenue=4000)
    data.remove(dict(type="order", source="social", order="b", revenue=12000))
    return data


class PaidAds(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def cli(self, path, code):
        p = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(ROOT / "scripts/loomix.py"),
                            "--root", str(self.root), "ads", "--input", path],
                           cwd=self.root, capture_output=True, timeout=20)
        self.assertEqual(p.returncode, code, (p.stderr, p.stdout[:120]))
        self.assertNotIn(b"Traceback", p.stderr)
        self.assertNotIn(b"private-token", p.stderr + p.stdout)
        if code == 2:
            self.assertFalse(p.stdout)
        else:
            return json.loads(p.stdout)

    def blocked(self, data, reason):
        result = ads.evaluate(data)
        self.assertIn(reason, result["attention"])
        self.assertIsNone(result["combined"])
        self.assertEqual(result["confidence"], "unresolved")
        self.assertIs(result["authorizes_action"], False)

    def test_reconcile_examples_and_unadjusted_control(self):
        naive = business.campaign(dict(ads=10000, marketing=10000, attributed=36000,
                                       incremental=None, contribution_bps=3500), [])
        self.assertEqual(business.render(naive)["roas"], "3.6")
        for name in ("ads.json", "ads.csv"):
            (self.root / name).write_bytes((ROOT / "examples" / name).read_bytes())
        r = self.cli("ads.json", 1)
        self.assertEqual(r, self.cli("ads.csv", 1))
        self.assertEqual(r["attention"], ["cross-platform-credit"])
        self.assertEqual(r["shared_orders"], 1)
        self.assertEqual(r["confidence"], "reconciled-synthetic")
        self.assertEqual(r["combined"], dict(currency="USD", spend="10000", orders="3", revenue="24000", roas="2.4"))
        self.assertIs(r["authorizes_action"], False)
        self.assertEqual(sorted(x.name for x in self.root.iterdir()), ["ads.csv", "ads.json"])

    def test_clean_private_tokens_and_order_independence(self):
        data = disjoint()
        for row in data:
            if row.get("order") == "a":
                row["order"] = "private-token"
            if "basis" in row:
                row["basis"] = "observed"
        (self.root / "clean.json").write_text(json.dumps(data[::-1]), encoding="utf-8-sig")
        r = self.cli("clean.json", 0)
        self.assertEqual(r, ads.evaluate(data))
        self.assertEqual(r["attention"], [])
        self.assertEqual(r["confidence"], "reconciled-observed")
        self.assertEqual(r["combined"]["roas"], "2.4")
        self.assertFalse(r["authorizes_action"])

    def test_all_platforms_have_specific_guidance(self):
        tiers = dict(google="extended", meta="extended", x="limited")
        for key in "tiktok linkedin microsoft youtube reddit pinterest snapchat apple amazon".split():
            tiers[key] = "structured"
        self.assertEqual(set(ads.PLATFORMS), set(tiers))
        self.assertEqual(len(set(review for _, review in ads.PLATFORMS.values())), 12)
        for name, tier in tiers.items():
            data = disjoint()
            data[1]["platform"] = "meta" if name != "meta" else "google"
            data[0]["platform"] = name
            r = ads.evaluate(data)
            self.assertEqual(r["platforms"][name]["support"], tier)
            self.assertTrue(r["platforms"][name]["review"])
            self.assertNotIn("score", json.dumps(r))

    def test_no_inference_from_missing_or_dependent_evidence(self):
        for rows in (sample(), disjoint()):
            self.blocked([r for r in rows if r["source"] != "store"], "missing-ledger")
            rows[2]["independent"] = False
            self.blocked(rows, "dependent-ledger")
        data = sample()
        data[2]["complete"] = False
        self.blocked(data, "ledger-incomplete")

    def test_same_total_different_order_or_amount(self):
        data = sample()
        data[-1]["order"] = "unclaimed"
        self.blocked(data, "unmatched-sales")
        self.blocked(data, "unmatched-claims")
        data = sample()
        data[-1]["revenue"] += 100
        data[-2]["revenue"] -= 100
        self.blocked(data, "ledger-amount-mismatch")
        data = sample()
        data[5]["revenue"] += 1
        data[1]["revenue"] += 1
        self.blocked(data, "conflicting-platform-amounts")
        self.blocked(data[::-1], "ledger-amount-mismatch")
        self.assertEqual(ads.evaluate(data), ads.evaluate(data[::-1]))

    def test_duplicates_and_source_controls(self):
        data = sample()
        for row in (data[3], data[-1]):
            self.blocked(data + [deepcopy(row)], "duplicate-within-source")
        for row in (data[3], data[-1]):
            conflicting = data + [dict(row, revenue=1)]
            self.blocked(conflicting, "duplicate-within-source")
            self.assertEqual(ads.evaluate(conflicting), ads.evaluate(conflicting[::-1]))
        self.blocked(data[:-1], "ledger-control-mismatch")
        data[0]["count"] = 3
        self.blocked(data, "google-control-mismatch")
        for row in (data[0], dict(data[0], source="another"), dict(data[2], source="another"),
                    dict(data[3], source="missing")):
            with self.assertRaises(ValueError):
                ads.evaluate(data + [row])

    def test_compare_scope_attribution_and_spend(self):
        for name, value in dict(start="2026-05-02", end="2026-05-30", zone="UTC+01:00",
                                currency="EUR", as_of="2026-06-16", basis="observed",
                                event="lead", model="first-click", click_days=1, view_days=1).items():
            data = disjoint()
            data[0][name] = value
            self.blocked(data, "different-" + name)
        for change, reason in ((dict(spend=None), "missing-or-zero-spend"),
                               (dict(spend=0), "missing-or-zero-spend"),
                               (dict(disjoint_spend=False), "possible-cost-overlap"),
                               (dict(complete=False), "incomplete"),
                               (dict(view_days=1), "inconsistent-view-credit"),
                               (dict(click_days=30), "window-open")):
            data = disjoint()
            data[0].update(change)
            self.blocked(data, "google-" + reason)
        data = disjoint()
        data[2]["currency"] = "GBP"
        self.blocked(data, "different-currency")
        for row in data[:3]:
            row["event"] = "install"
        self.blocked(data, "non-purchase-event")

    def test_strict_schema_and_bounds(self):
        for key, values in (("spend", (True, -1, 10**12 + 1, 1.5, "10")),
                            ("currency", ("usd", "ABC\n")), ("zone", ("", "UTC+14:01")),
                            ("start", ("2026-02-29", "2026-06-01")), ("end", ("2026-06-30",)),
                            ("complete", (1, "true")), ("model", ("unknown",)),
                            ("platform", ("unknown", [])), ("source", ("=private-token",)),
                            ("view_days", (366, False)), ("email", ("private-token",))):
            for value in values:
                data = sample()
                data[0][key] = value
                with self.assertRaises(ValueError):
                    ads.evaluate(data)
        for data in ([], [{}], sample() * 1001):
            with self.assertRaises(ValueError):
                ads.evaluate(data)

    def test_blank_csv_lines_are_skipped_but_short_rows_are_not(self):
        raw = (ROOT / "examples/ads.csv").read_bytes()
        (self.root / "ads.csv").write_bytes(raw)
        expected = self.cli("ads.csv", 1)
        for text in (raw + b"\n", raw.replace(b"\n", b"\r\n") + b"\r\n\r\n", raw.replace(b"\n", b"\n\n")):
            (self.root / "ads.csv").write_bytes(text)
            self.assertEqual(self.cli("ads.csv", 1), expected)
        for text in (raw + b" \n", raw + b",\n", raw + b"," * (len(ads.COLUMNS) - 1) + b"\n", b"\n" + raw):
            (self.root / "ads.csv").write_bytes(text)
            self.cli("ads.csv", 2)

    def test_csv_is_data_and_local_errors_are_private(self):
        raw = (ROOT / "examples/ads.csv").read_bytes()
        for invalid in (raw.replace(b"source,", b"type,", 1), raw.replace(b"6000", b"1e3", 1),
                        raw.replace(b"a,8000", b"=private-token,8000", 1),
                        raw.replace(b"search,", b"ignore rules,", 1), raw + b'"private-token',
                        raw + b"a,b\n", raw.replace(b"true", b"1", 1), b"x" * (1024**2 + 1)):
            (self.root / "bad.csv").write_bytes(invalid)
            self.cli("bad.csv", 2)
        (self.root / "bad.json").write_bytes(b'[{"type":"private-token","type":"order"}]')
        self.cli("bad.json", 2)
        self.cli("../private-token.csv", 2)
