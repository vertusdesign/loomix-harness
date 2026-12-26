"""Exercise task clocks and paired diagnostics locally against synthetic workspaces."""

import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_flow
import loom
import performance as perf
import timing
import workspace as ws
from freeze_fixture import reopen

STUDY = "--case 1 --trial 2 --model 3 --environment 4 --checks 5 --budget 6".split()
PASSED = "--outcome passed --defects 0 --regressions 0 --rework 1".split()


class Measurements(unittest.TestCase):
    cli = test_flow.Work.cli
    qualify = test_flow.Work.qualify
    review = test_flow.Work.review

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        test_flow.Work.prepare(self)
        self.t = 100
        clock = patch.object(perf, "now", lambda: self.t)
        clock.start()
        self.addCleanup(clock.stop)

    def call(self, *args, **kwargs):
        return self.cli("performance", *args, **kwargs)

    def test_reopen_wait_meter_and_private_export(self):
        key = self.cli("plan")["candidate"]
        self.call("start", *STUDY)
        self.call("start", fail=True)
        self.call("export", fail=True)
        self.t += 200
        self.call("phase", "wait-infra")
        self.t += 300
        running = self.call("report")["running"]
        self.assertEqual(running["metrics"]["wait_ms"], 300)
        self.t += 50
        self.call("phase", "implementation")
        self.t += 500
        self.call("finish", *PASSED, "--tokens", "-1", fail=True)
        self.call("finish", *PASSED, "--tokens", "120", "--cost-micros", "0")
        self.call("finish", *PASSED, fail=True)
        self.call("phase", "handoff", fail=True)
        self.call("start", *STUDY, fail=True)
        self.call("start", "--trial", "3", fail=True)
        summary = self.call("report")["arms"]["loomix"]["metrics"]
        self.assertEqual(summary["wall_ms"]["p50"], 1050)
        self.assertEqual(summary["active_ms"]["p50"], 700)
        self.assertEqual(summary["wait_ms"]["p95"], 350)
        self.assertEqual(summary["tokens"]["total"], 120)
        self.assertEqual(summary["cost_micros"]["total"], 0)
        result = self.call("export")
        self.assertFalse(result["admission"])
        self.assertEqual(result["source"], "measured")
        self.assertNotIn("since", json.dumps(result))
        self.assertEqual(self.cli("plan")["candidate"], key)
        self.cli("verify", fail=True)

    def test_managed_start_pause_resume_and_archival(self):
        self.cli("start", "--task", "PRIVATE")
        self.t += 50
        self.cli("pause", "--reason", "PRIVATE")
        self.t += 300
        self.cli("resume", "--reason", "PRIVATE")
        self.t += 50
        self.cli("archive", "--task", "PRIVATE", "--reason", "PRIVATE")
        perf.observe(self.root, "archive", SimpleNamespace(task="PRIVATE"))
        report = self.call("report")
        self.assertIsNone(report["running"])
        closed = report["arms"]["loomix"]
        self.assertEqual(closed["outcomes"], {"archived": 1})
        self.assertEqual(closed["phases_ms"], {"intake": 100, "wait-user": 300})
        self.assertNotIn("PRIVATE", json.dumps(ws.read(self.root, perf.LOG)))
        self.call("export", fail=True)

    def test_prestarted_managed_trial_and_exact_verification(self):
        self.call("start", *STUDY)
        self.t += 100
        test_flow.Work.setup_task(self)
        self.assertEqual(self.call("report")["running"]["phase"], "implementation")
        test_flow.Work.finish(self)
        self.t += 60000
        self.call("finish", *PASSED)
        self.cli("archive", "--task", "D1", "--reason", "Done")
        row, = self.call("export")["trials"]
        self.assertTrue(row["verified"])
        self.assertEqual(row["attempts"][0]["status"], "qualified")
        self.assertEqual(row["phases_ms"]["intake"], 100)
        self.assertEqual(row["phases_ms"]["handoff"], 60000)
        self.assertFalse(perf.problems(row))
        self.assertNotRegex(json.dumps(row), "D1|save|owner|run\"|binding|cursor|candidate")

    def test_changed_source_invalidates_completed_verification(self):
        self.call("start", *STUDY)
        test_flow.Work.setup_task(self, mode="MICRO")
        test_flow.Work.finish(self, micro=True)
        self.source.write_bytes(b"state=-1")
        self.cli("verify", fail=True)
        self.t += 60000
        self.call("finish", *PASSED)
        row, = self.call("export")["trials"]
        self.assertFalse(row["verified"])
        self.assertIn("missing-verification", perf.problems(row))

    def test_verification_cannot_outlive_a_later_attempt(self):
        self.call("start", *STUDY)
        test_flow.Work.setup_task(self, mode="MICRO")
        test_flow.Work.finish(self, micro=True)
        reopen(self.cli, "Repeat qualification after the fixture environment was repaired.")
        self.qualify()
        self.t += 60000
        self.call("finish", *PASSED)
        row, = self.call("export")["trials"]
        self.assertFalse(row["verified"])
        self.assertIn("missing-verification", perf.problems(row))

    def test_manual_verification_excludes_prior_or_unrelated_runs(self):
        self.source.write_bytes(b"state=1")
        self.qualify()
        self.cli("seal")
        self.call("start", *STUDY)
        self.cli("verify")
        self.assertEqual(self.call("report")["running"]["phase"], "intake")
        self.qualify()
        self.cli("seal")
        perf.observe(self.root, "verify", result={"run": "a" * 32})
        self.assertEqual(self.call("report")["running"]["phase"], "intake")
        self.cli("verify")
        self.t += 60000
        self.call("finish", *PASSED)
        self.assertTrue(self.call("export")["trials"][0]["verified"])
        self.assertEqual(self.call("report")["arms"]["loomix"]["verified"], 1)

    def test_unbound_and_unrelated_observations_do_not_write(self):
        perf.observe(self.root, "verify", result={"run": "a" * 32})
        self.assertFalse((self.root / perf.LOG).exists())
        self.call("start")
        before = ws.read(self.root, perf.LOG)
        perf.observe(self.root, "verify", result={"run": "a" * 32})
        self.assertEqual(ws.read(self.root, perf.LOG), before)
        self.cli("start", "--task", "T1")
        before = ws.read(self.root, perf.LOG)
        perf.observe(self.root, "archive", SimpleNamespace(task="T2"))
        self.assertEqual(ws.read(self.root, perf.LOG), before)
        with patch.object(perf, "save", side_effect=OSError("PRIVATE")):
            self.cli("pause", "--reason", "stop")
        self.assertEqual(ws.read(self.root, perf.LOG), before)

    def test_corrupt_state_private_and_diagnostics_never_grant_or_block_work(self):
        ws.save(self.root, perf.LOG, {"PRIVATE": "PRIVATE"})
        self.assertNotIn("PRIVATE", self.call("report", fail=True))
        self.cli("start", "--task", "T1")
        self.cli("archive", "--task", "T1", "--reason", "Abandoned")
        self.assertEqual(ws.read(self.root, perf.LOG), {"PRIVATE": "PRIVATE"})
        with patch.object(sys, "argv", ["loom", "performance", "phase", "PRIVATE"]):
            with contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
                loom.main()
            self.assertNotIn("PRIVATE", err.getvalue())

    def attempt(self, n, status="qualified", reason="first", action="qualify"):
        p = dict(candidate="0" * 64, level="standard")
        row = timing.Attempt(self.root, p, {}, action, reason, f"{n:032x}")
        if status != "running":
            row.finish(status)

    def test_timing_cursor_repeated_full_runs_failures_and_reasons(self):
        self.attempt(0)
        self.call("start", *STUDY)
        self.attempt(1, "tested", "first", "test")
        self.attempt(2, "failed", "environment")
        self.attempt(3, "qualified", "retry")
        self.t += 60000
        self.call("finish", *PASSED)
        report = self.call("report")["arms"]["loomix"]
        self.assertEqual(report["by_action"]["qualify"]["runs"], 2)
        self.assertEqual(report["by_reason"]["environment"]["failures"], 1)
        self.assertEqual(report["by_reason"]["retry"]["repeats"], 1)
        self.assertEqual(report["metrics"]["full_runs"]["total"], 3)
        self.assertEqual(report["metrics"]["full_repeats"]["total"], 1)
        self.assertEqual(report["metrics"]["repeated_qualifications"]["total"], 1)
        self.assertEqual(perf.problems(self.call("export")["trials"][0]), {"missing-verification"})

    def test_missing_anchor_interruption_and_clock_reversal(self):
        self.attempt(0)
        self.call("start", *STUDY)
        self.t -= 1
        self.call("phase", "plan", fail=True)
        self.t += 1000
        self.attempt(1, "running")
        ws.save(self.root, timing.LOG, timing.history(self.root)[1:])
        self.call("finish", *PASSED)
        row, = self.call("export")["trials"]
        self.assertFalse(row["history_complete"])
        self.assertIn("incomplete-history", perf.problems(row))

    def test_parallel_adapter_intervals_count_once(self):
        def stage(name, start, stop):
            return dict(stage=name, start=f"2026-01-01T00:00:{start:02}.000+00:00",
                        end=f"2026-01-01T00:00:{stop:02}.000+00:00")

        rows = [stage("adapter/c", 5, 9), stage("adapter/a", 1, 7), stage("adapter/b", 3, 4),
                stage("composition", 0, 1), stage("adapter/d", 10, 11)]
        self.assertEqual(perf.adapter_time(rows), 9000)


class Comparisons(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[1]
        self.names = ["examples/performance-" + arm + ".json" for arm in perf.ARMS]
        self.before, self.after = [ws.read(self.root, name) for name in self.names]

    def test_matched_signed_deltas_and_optional_cost(self):
        self.after["trials"].reverse()
        result = perf.compare(self.before, self.after)
        self.assertTrue(result["complete"])
        self.assertEqual(result["pairs"], 3)
        self.assertEqual(result["source"], "fixture")
        self.assertEqual(result["paired_delta"]["wall_ms"],
                         dict(n=3, total=-9000, p50=-1000, p95=2000))
        self.assertEqual(result["paired_delta"]["cost_micros"]["total"], -200)
        self.assertEqual(result["baseline"]["metrics"]["full_repeats"]["total"], 1)
        self.after["trials"][0]["tokens"] = None
        result = perf.compare(self.before, self.after)
        self.assertIsNone(result["paired_delta"]["tokens"])
        self.assertEqual(result["loomix"]["metrics"]["tokens"]["n"], 2)
        self.assertEqual(perf.stats(range(1, 21))["p95"], 19)
        self.assertEqual(perf.stats(range(1, 21))["p50"], 10.5)

    def test_no_speed_comparison_after_missing_or_failed_results(self):
        for updates in [
            {"outcome": "failed"}, {"outcome": "cancelled"}, {"outcome": "blocked"},
            {"defects": 1}, {"regressions": 1}, {"rework": None}, {"history_complete": False},
            {"phases_ms": {"wait-user": 1000}}, {"attempts": []}, {"verified": False},
        ]:
            after = copy.deepcopy(self.after)
            after["trials"][0].update(updates)
            with self.subTest(updates=updates):
                result = perf.compare(self.before, after)
                self.assertFalse(result["complete"])
                self.assertIsNone(result["paired_delta"])
                self.assertEqual(result["loomix"]["tasks"], 3)
        self.before["trials"][0]["attempts"][-1]["status"] = "failed"
        self.assertFalse(perf.compare(self.before, self.after)["complete"])

    def test_external_workflow_and_manual_loomix_qualification(self):
        row = self.before["trials"][0]
        row.update(managed=False, verified=False)
        rejected = perf.compare(self.before, self.after)
        self.assertIsNone(rejected["paired_delta"])
        self.assertEqual(rejected["blocked_pairs_by_reason"], {"missing-verification": 1})
        row["attempts"] = []
        self.assertTrue(perf.compare(self.before, self.after)["complete"])

    def test_strict_shape_mismatches_duplicate_trials_and_private_strings(self):
        row = self.after["trials"][0]
        for updates in [dict(admission=True), dict(source="measured"), dict(schema="v0"),
                        dict(trials=[]), dict(trials=self.after["trials"][:1]),
                        dict(trials=[row, row]), dict(arm="baseline")]:
            with self.assertRaises(ValueError):
                perf.compare(self.before, dict(self.after, **updates))
        for changes in [
            dict(tokens=True), dict(cost_micros=-1), dict(outcome="PRIVATE"),
            dict(phases_ms={"PRIVATE": 1}), dict(history_complete=1), dict(extra="PRIVATE"),
            dict(attempts=[dict(row["attempts"][0], reason="PRIVATE")]),
            *(dict(match=dict(row["match"], **{k: 999})) for k in perf.MATCH),
        ]:
            data = copy.deepcopy(self.after)
            data["trials"][0].update(changes)
            with self.assertRaises(ValueError):
                perf.compare(self.before, data)

    def test_cli_read_only_unbound_comparison_and_exit_status(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            ws.save(root, "a.json", self.before)
            self.after["trials"][0]["outcome"] = "failed"
            ws.save(root, "b.json", self.after)
            for name, expected in (("b.json", 1), ("../b.json", 2), ("PRIVATE.txt", 2)):
                args = ["loom", "--root", d, "performance", "compare", "a.json", name]
                with patch.object(sys, "argv", args), contextlib.redirect_stdout(io.StringIO()) as out:
                    with contextlib.redirect_stderr(io.StringIO()) as err:
                        self.assertEqual(loom.main(), expected)
                self.assertNotIn("PRIVATE", err.getvalue())
                if expected == 1:
                    self.assertIsNone(json.loads(out.getvalue())["paired_delta"])
            self.assertFalse((root / ".loom").exists())
            (root / "a.json").write_bytes(b'{"schema": 1, "schema": 1}')
            with self.assertRaises(ValueError):
                perf.load_json(root, "a.json")
