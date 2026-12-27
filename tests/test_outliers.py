"""Relative view counts use supplied, matched history only."""

import argparse
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from statistics import median
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))
import outliers


def observations(values, views=200, **properties):
    row = dict(id="private-post", channel="private-channel", published="2026-03-01",
               age_hours=168, format="clip", duration_seconds=60, traffic="organic",
               season="private-season", audience=1000, views=views)
    row.update(properties)
    posts = [row] + [dict(row, id=f"p{i}", published=f"2026-01-{i + 1:02d}", views=value)
                     for i, value in enumerate(values)]
    return dict(schema=1, source="fixture", metric="views", age_hours=168,
                targets=[row["id"]], posts=posts)


class Outliers(unittest.TestCase):
    def test_example_ranks_relative_views_and_withholds_unknowns(self):
        data = json.loads((BASE / "examples/outliers.json").read_bytes())
        output = outliers.compare(data)
        self.assertEqual(output["history"], 18)
        high, low = output["ranked"]["organic"]
        self.assertEqual((high["target"], high["views"], high["sample"], high["median"],
                          high["mad"], high["multiple"]), (2, 300, 5, 100, 5, 3.0))
        self.assertTrue(high["stable"] and high["at_least_2x"])
        self.assertEqual(high["reliability"], "limited")
        self.assertEqual((low["target"], low["median"], low["mad"], low["multiple"]),
                         (1, 1000, 30, 1.8))
        self.assertFalse(low["at_least_2x"])
        self.assertEqual(low["reliability"], "descriptive")
        self.assertEqual(output["unranked"][0]["flags"], ["unknown-traffic", "unknown-views"])
        data["posts"].reverse()
        self.assertEqual(outliers.compare(data), output)
        for row in (high, low):
            self.assertEqual(row["sample"] + sum(row["excluded"].values()), output["history"])

    def test_only_comparable_history_and_no_target_leakage(self):
        data = observations([100] * 5)
        posts = data["posts"]
        posts[1].update(audience=800, duration_seconds=1)
        posts[2].update(audience=1200)
        for change in [dict(channel="other"), dict(published="2026-03-01"),
                       dict(published="2026-04-01"), dict(format="live"), dict(age_hours=167),
                       dict(age_hours=169), dict(audience=799), dict(audience=1201),
                       dict(traffic="paid"), dict(traffic="mixed"), dict(season="winter")]:
            mismatch = dict(posts[0], id=f"p{len(posts)}", views=9999, published="2026-01-01")
            posts.append({**mismatch, **change})
        posts.append(dict(posts[0], id="other-target", published="2026-02-01"))
        data["targets"].append("other-target")
        first, second = outliers.compare(data)["ranked"]["organic"]
        self.assertEqual([first["target"], second["target"]], [1, 2])
        self.assertEqual(first["sample"], 5)
        self.assertEqual(first["excluded"], {"channel": 1, "not-earlier": 2, "format": 1,
                         "different-age": 2, "audience": 2, "traffic": 1,
                         "mixed-traffic": 1, "season": 1})

    def test_duration_boundaries(self):
        for start, end in [(1, 60), (61, 180), (181, 600), (601, 604800)]:
            data = observations([100] * 6, duration_seconds=end)
            data["posts"][1]["duration_seconds"] = start
            data["posts"][2]["duration_seconds"] = start - 1 if start > 1 else end + 1
            row = outliers.compare(data)["ranked"]["organic"][0]
            self.assertEqual((row["sample"], row["excluded"]), (5, {"duration": 1}))

    def test_paid_results_stay_separate_even_on_the_same_channel(self):
        data = observations([100] * 5)
        paid = observations([400] * 10, views=2000, traffic="paid")
        data["posts"].extend(dict(row, id="ad-" + row["id"]) for row in paid["posts"])
        data["targets"].append("ad-private-post")
        groups = outliers.compare(data)["ranked"]
        self.assertEqual(groups["organic"][0]["multiple"], 2)
        self.assertEqual(groups["paid"][0]["multiple"], 5)
        self.assertEqual(groups["paid"][0]["flags"], ["spend-uncontrolled"])

    def test_ranking_uses_exact_ratios_for_almost_equal_channels(self):
        limit = 10**12
        data = observations([limit - 1] * 5, views=limit - 2)
        other = observations([limit] * 5, views=limit - 1, channel="other")
        data["posts"].extend(dict(row, id="b-" + row["id"]) for row in other["posts"])
        data["targets"].append("b-private-post")
        rows = outliers.compare(data)["ranked"]["organic"]
        self.assertEqual(rows[0]["multiple"], rows[1]["multiple"])
        self.assertEqual([row["target"] for row in rows], [2, 1])

    def test_unknowns_never_form_an_apparently_matching_cohort(self):
        cases = [(name, None) for name in outliers.OBSERVATIONS]
        cases.extend([("channel", "unknown"), ("season", "unknown"), ("traffic", "mixed"),
                      ("traffic", "unknown"), ("age_hours", 24), ("audience", 0)])
        for field, value in cases:
            for index in (0, 1):
                data = observations([100] * 5)
                data["posts"][index][field] = value
                with self.subTest(field=field, value=value, index=index):
                    withheld = outliers.compare(data)["unranked"][0]
                    self.assertIsNone(withheld["multiple"])
                    self.assertIsNone(withheld["at_least_2x"])
                    self.assertEqual(withheld["reliability"], "insufficient")
                    self.assertEqual(withheld["sample"], 4 if index else None)

    def test_zero_baseline_and_short_samples_have_no_ratio(self):
        for values in ([], [8] * 4, [0, 0, 0, 8, 9]):
            blocked = outliers.compare(observations(values))["unranked"][0]
            self.assertIsNone(blocked["multiple"])
            self.assertEqual(blocked["flags"], ["small-sample" if len(values) < 5 else "zero-median"])
        valid = outliers.compare(observations([1] * 5, views=0))["ranked"]["organic"][0]
        self.assertEqual(valid["multiple"], 0)
        self.assertFalse(valid["at_least_2x"])

    def test_robustness_matches_recomputing_every_omission(self):
        for values in ([1, 1, 2, 3, 3], [1, 2, 3, 4, 5, 6], [0, 0, 0, 1, 1, 1], [1] * 10):
            for views in range(10):
                row = outliers.compare(observations(values, views))["ranked"]["organic"][0]
                expected = views >= 2 * median(values)
                reduced = [median(values[:i] + values[i + 1:]) for i in range(len(values))]
                stable = all(m > 0 and (views >= 2 * m) == expected for m in reduced)
                self.assertEqual((row["at_least_2x"], row["stable"]), (expected, stable))
                self.assertEqual("sensitive-to-one-post" in row["flags"], not stable)
                self.assertEqual("wide-spread" in row["flags"], 2 * row["mad"] >= row["median"])

    def test_strict_schema_and_bounds(self):
        base = observations([100] * 5)
        for name, value in [("schema", True), ("metric", "likes"), ("source", "forecast"),
                            ("age_hours", False), ("targets", []), ("targets", ["unknown"]),
                            ("targets", ["private-post"] * 2), ("targets", [f"p{i}" for i in range(101)]),
                            ("posts", []), ("posts", [base["posts"][0]] * 5001), ("extra", 1)]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                outliers.compare(dict(base, **{name: value}))
        for name, value in [("id", "private-post"), ("id", "../secret"), ("channel", []),
                            ("duration_seconds", 0), ("age_hours", 87601), ("traffic", "ad"),
                            ("audience", -1), ("views", True), ("views", 2.5), ("views", 10**12 + 1),
                            ("published", "2026-02-29"), ("published", "20260301"), ("title", "text")]:
            data = copy.deepcopy(base)
            data["posts"][1][name] = value
            with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                outliers.compare(data)
        del base["posts"][1]["views"]
        with self.assertRaises(ValueError):
            outliers.compare(base)

    def test_read_only_local_input_and_anonymous_output(self):
        parser = argparse.ArgumentParser()
        outliers.register(parser.add_subparsers())
        args = parser.parse_args(["outliers", "--input", "records.json"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / args.input
            payload = json.dumps(observations([100] * 5)).encode()
            source.write_bytes(payload)
            with patch("socket.socket", side_effect=AssertionError), patch(
                    "socket.getaddrinfo", side_effect=AssertionError), patch(
                    "subprocess.Popen", side_effect=AssertionError):
                result = outliers.command(root, args)
                self.assertNotIn("private", json.dumps(result))
                self.assertEqual(list(root.iterdir()), [source])
                self.assertEqual(source.read_bytes(), payload)
                for path in ("../records.json", "https://example.org/data.json", ".git/records.json"):
                    with self.assertRaises(ValueError):
                        outliers.command(root, argparse.Namespace(input=path))

    def test_cli_before_init_including_insufficient_and_invalid_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            path = root / "records.json"
            payload_ok = json.dumps(observations([100] * 5))
            for payload, status in [(json.dumps(observations([])), 0),
                                    (payload_ok, 0),
                                    ('{"schema":"private",' + payload_ok[1:], 2),
                                    (payload_ok.replace('"views": 200', '"views": NaN'), 2),
                                    (" " * (4 * 2**20) + payload_ok, 2)]:
                path.write_bytes(payload.encode())
                proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8",
                                       str(BASE / "scripts/loomix.py"), "--root", tmp,
                                       "outliers", "--input", path.name],
                                      capture_output=True, cwd=tmp, timeout=15)
                self.assertEqual(proc.returncode, status, proc.stderr)
                self.assertEqual(list(root.iterdir()), [path])
                self.assertNotIn(b"private", proc.stdout + proc.stderr)
                self.assertNotIn(b"Traceback", proc.stderr)
                if status:
                    self.assertFalse(proc.stdout)
                else:
                    self.assertEqual(json.loads(proc.stdout), outliers.compare(json.loads(payload)))
