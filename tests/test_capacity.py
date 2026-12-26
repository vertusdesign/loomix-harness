"""Independent thresholds, failure cases and command behavior for capacity analysis."""

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = "examples/capacity.json"
sys.path.insert(0, str(ROOT / "scripts"))
import capacity
import loom
from workspace import digest


class Capacity(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / EXAMPLE).read_bytes())
        self.old = self.data["baseline"]["runs"][0]
        self.new = self.data["candidate"]["runs"][0]
        self.case = self.data["cases"][0]
        self.limits = self.data["limits"]

    def report(self):
        return capacity.assess(self.data)

    def blocked(self, *codes):
        report = self.report()
        self.assertTrue(report["attention"])
        self.assertIsNone(report["paired_delta"])
        self.assertEqual(set(codes), {flag["code"] for flag in report["flags"]})

    def test_example_nearest_ranks_and_cost(self):
        report = capacity.check(ROOT, EXAMPLE)
        self.assertFalse(report["attention"])
        self.assertFalse(report["admission"])
        self.assertEqual(report["source"], "fixture")
        self.assertIsNone(report["revision"])
        row = report["cases"][0]["candidate"]
        self.assertEqual((row["samples"], row["above_p99_rank"]), (12000, 120))
        self.assertEqual(row["sample_support"], "thresholds-met")
        self.assertEqual((row["p50_ms"], row["p95_ms"], row["p99_ms"]), (50, 110, 210))
        self.assertEqual(row["throughput_milli_rps"], 150000)
        self.assertEqual(report["paired_delta"]["cases"][0], dict(
            id=1, p50_ms=-10, p95_ms=-30, p99_ms=-60, throughput_milli_rps=25000))
        self.assertEqual(report["paired_delta"]["monthly_micros"], -2552343)
        self.assertEqual(report["projection"]["candidate"], dict(
            retained_mib=9496, peak_mib=11032, monthly_micros=42241407,
            charges_micros=dict(fixed=30000000, storage=5386719, backup=1854688,
                                egress=2000000, operations=3000000)))

    def test_contract_is_independent_of_results(self):
        expected = {k: self.data[k] for k in ("schema", "limits", "cases", "prices")}
        self.assertEqual(capacity.contract(self.data), expected)
        self.assertEqual(capacity.contract(expected), expected)
        original = digest(expected)
        self.new["elapsed_ms"] -= 1
        self.data.update(source="measured", revision="ac75" * 16)
        report = self.report()
        self.assertEqual(report["contract"], original)
        self.assertEqual(report["revision"], "ac75" * 16)
        self.assertEqual(report["source"], "measured")
        for obj, key in ((self.data["prices"], "fixed_micros"), (self.case, "expected"),
                         (self.limits, "min_samples")):
            with patch.dict(obj, {key: obj[key] + 1}):
                self.assertNotEqual(self.report()["contract"], original)
        for bad in ("a" * 63, "B" * 64, None, 1, "x" * 64):
            self.data["revision"] = bad
            with self.assertRaises(ValueError):
                self.report()
        self.data.update(source="fixture", revision="a" * 64)
        with self.assertRaises(ValueError):
            self.report()

    def test_matching_wrong_outcomes_and_missing_verification(self):
        self.old["observed"] = self.new["observed"] = 77
        self.blocked("behavior")
        self.assertEqual(len(self.report()["flags"]), 2)
        self.old["observed"] = self.new["observed"] = 41
        for row in (self.new, self.old):
            for change in (dict(checks_passed=False), dict(checks_passed=None), dict(observed=None)):
                with patch.dict(row, change):
                    self.blocked("behavior")

    def test_skipped_requests_queue_and_unfinished_work(self):
        self.new["latency_ms"][-1][1] -= 1
        self.blocked("request-count")
        for key in ("dropped", "unfinished"):
            with patch.dict(self.new, {key: 1}):
                self.blocked("lost-work")
        self.new["latency_ms"][-1][1] += 1
        self.new["queue_end"] = 1
        self.blocked("backlog")
        self.new["queue_start"] = 1
        with self.assertRaises(ValueError):
            self.report()

    def test_error_rate_and_regression_are_separate_checks(self):
        for row in (self.old, self.new):
            row["errors"] = 12
            row["latency_ms"][-1][1] -= 12
        self.assertFalse(self.report()["attention"])
        self.new["errors"] += 1
        self.new["latency_ms"][-1][1] -= 1
        self.blocked("more-errors", "error-rate")
        self.case["max_error_ppm"] = 2000
        self.blocked("more-errors")

    def test_median_improves_but_tails_fail_or_regress(self):
        self.new["latency_ms"] = [[1, 6000], [147, 5400], [283, 480], [900, 120]]
        self.assertFalse(self.report()["attention"])
        self.new["latency_ms"][1][0] = 148
        self.new["latency_ms"][2][0] = 284
        self.blocked("regression-p95_ms", "regression-p99_ms")
        self.new["latency_ms"][1][0] = 151
        self.new["latency_ms"][2][0] = 301
        self.blocked("regression-p95_ms", "regression-p99_ms", "limit-p95_ms", "limit-p99_ms")
        self.new["latency_ms"] = [[64, 12000]]
        self.blocked("regression-p50_ms")

    def test_minimum_and_relative_throughput_use_unrounded_rates(self):
        self.new["elapsed_ms"] = 100000
        self.assertFalse(self.report()["attention"])
        self.new["elapsed_ms"] += 1
        self.blocked("throughput")
        self.case["min_rps"] = 100
        self.old["elapsed_ms"] = 95000
        self.new["elapsed_ms"] = 100000
        self.assertFalse(self.report()["attention"])
        self.new["elapsed_ms"] += 1
        self.blocked("throughput-regression")

    def test_sample_support_and_duration(self):
        self.limits.update(min_samples=1, min_window_ms=60000)
        for row in (self.old, self.new):
            row.update(latency_ms=[[1, 999]], elapsed_ms=60000)
        self.case.update(offered=999, min_rps=1)
        self.blocked("sample-support")
        self.assertEqual(self.report()["cases"][0]["candidate"]["sample_support"], "insufficient")
        for row in (self.old, self.new):
            row["latency_ms"] = [[1, 1000]]
        self.case["offered"] = 1000
        self.assertFalse(self.report()["attention"])
        self.new["elapsed_ms"] -= 1
        self.blocked("sample-support")
        self.new["elapsed_ms"] += 1
        self.limits["min_samples"] = 1001
        self.blocked("sample-support")
        self.new.update(latency_ms=[], dropped=1000)
        self.blocked("sample-support", "lost-work", "throughput", "throughput-regression")
        self.assertIsNone(self.report()["cases"][0]["candidate"]["p99_ms"])

    def test_histogram_rank_and_duration_bounds(self):
        self.new["latency_ms"] = [[15, 5999], [45, 5400], [60, 480], [200, 121]]
        row = self.report()["cases"][0]["candidate"]
        self.assertEqual((row["p50_ms"], row["p95_ms"], row["p99_ms"]), (45, 60, 200))
        self.new["latency_ms"][-1:] = [[200, 120], [80001, 1]]
        self.blocked("invalid-duration")
        self.new["latency_ms"] = [[1, 10**13]]
        self.blocked("request-count")

    def test_each_resource_is_bounded_even_in_one_case(self):
        for key, usable in dict(cpu_mcores=1600, memory_mib=3276, connections=32,
                                iops=960, network_kib_s=8000).items():
            with self.subTest(resource=key), patch.dict(self.new["peak"], {key: usable}):
                self.assertFalse(self.report()["attention"])
                self.new["peak"][key] += 1
                self.blocked("capacity-" + key)
                self.assertEqual(self.report()["flags"][0]["id"], 1)

    def test_storage_growth_retention_and_budget_boundaries(self):
        usage = self.data["candidate"]["usage"]
        self.limits["monthly_micros"] = 42241407
        self.assertFalse(self.report()["attention"])
        usage["monthly_operations"] += 1
        self.blocked("monthly-budget")
        usage["monthly_operations"] -= 1
        usage["monthly_egress_mib"] += 1
        self.blocked("monthly-budget")
        self.limits["monthly_micros"] = 100000000
        usage["scratch_mib"] = 6888
        self.assertFalse(self.report()["attention"])
        usage["scratch_mib"] += 1
        self.blocked("capacity-disk_mib")
        self.limits["horizon_days"] = 10
        self.assertEqual(self.report()["projection"]["candidate"]["retained_mib"], 4896)
        self.limits["horizon_days"] = 730
        self.blocked("capacity-disk_mib")

    def test_pairs_by_id_and_rejects_missing_duplicate_or_changed_conditions(self):
        self.data["candidate"]["runs"].reverse()
        self.assertFalse(self.report()["attention"])
        for key in ("workload", "environment", "checks", "id"):
            with patch.dict(self.new, {key: 999}), self.assertRaises(ValueError):
                self.report()
        rows = self.data["cases"]
        for cases in ([], rows[:1], rows + rows, rows * 65):
            with patch.dict(self.data, cases=cases), self.assertRaises(ValueError):
                self.report()
        self.data["candidate"]["runs"].pop()
        self.data["baseline"]["runs"].pop(0)
        with self.assertRaises(ValueError):
            self.report()

    def test_invalid_numbers_histograms_and_unknown_keys(self):
        for obj, name, values in (
            (self.new, "id", [True, None, -1, 0, 10**6]),
            (self.new, "latency_ms", [[[0, 1]], [[5, 0]], [[1, True]], [[1, 1], [1, 2]],
                                      [[2, 1], [1, 2]], [[1, 10**13 + 1]], [[1, 1, 1]], {}]),
            (self.new, "elapsed_ms", [0, -1, 1.0, "1", None]),
            (self.new, "checks_passed", [1, "yes", {}]),
            (self.new["peak"], "cpu_mcores", [0, -1, None]),
            (self.limits, "reserve_percent", [0, 100, True]),
            (self.case, "max_error_ppm", [1000001]),
            (self.case, "p95_ms", [301]),
            (self.data["prices"], "fixed_micros", [-1, 10**13 + 1]),
            (self.data, "path", ["PRIVATE"]),
        ):
            for bad in values:
                with self.subTest(field=name), patch.dict(obj, {name: bad}), self.assertRaises(ValueError):
                    self.report()

    def test_cli_exit_codes_no_leaks_or_external_reads(self):
        def call(name):
            out, err = io.StringIO(), io.StringIO()
            args = ["loomix", "--root", str(ROOT), "capacity", "--input", name]
            with patch.object(sys, "argv", args), redirect_stdout(out), redirect_stderr(err):
                rc = loom.main()
            self.assertNotIn("PRIVATE", out.getvalue() + err.getvalue())
            return rc, out.getvalue()

        self.assertEqual(call(EXAMPLE)[0], 0)
        self.assertEqual(call("../PRIVATE.json"), (2, ""))
        self.new["checks_passed"] = False
        with patch.object(capacity, "read_local", return_value=json.dumps(self.data).encode()):
            code, out = call("PRIVATE.json")
            self.assertEqual(code, 1)
            self.assertTrue(json.loads(out)["attention"])
        for body in (b'{"a":1,"a":2}', b'{"a":NaN}', b'{"PRIVATE":0}', b'\xff'):
            with patch.object(capacity, "read_local", return_value=body):
                self.assertEqual(call("PRIVATE.json"), (2, ""))


if __name__ == "__main__":
    unittest.main()
