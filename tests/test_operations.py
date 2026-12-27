"""Exercise the real bulk, completion and scoped proof paths. No live records."""

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_evidence45
import bulk
import calibration
import timing
import watch
import workspace as ws


class Operations(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads((ws.HOME / "examples/bulk.json").read_bytes())

    def observe(self, order=(1, 3, 5)):
        return dict(plan=ws.digest(self.plan),
                    results=[dict(id=i, state="verified", reads=8 if i == 5 else 5,
                                  writes=2 if i == 5 else 1, ms=600, checks=sorted(bulk.CHECKS))
                             for i in order])

    def test_totals_one_time_setup_and_verified_pilot_only_once(self):
        pre = bulk.assess(self.plan)
        self.assertEqual(pre["pilot"], [1, 3, 5])
        self.assertEqual(pre["review_repeated_reads"], 9)
        self.assertEqual(pre["forecast"], dict(requests=36, upper_requests=42, writes=6,
                         ms=2900, upper_ms=5100, upper_cost_micros=132))
        post = bulk.assess(self.plan, self.observe())
        self.assertEqual(post["action"], "continue")
        self.assertFalse(post["authorizes_writes"] or post["admission"])
        self.assertEqual(post["remaining"], 2)
        self.assertEqual(post["forecast"]["ms"], 3100)
        self.assertEqual(post["forecast"]["writes"], 6)
        full = bulk.assess(self.plan, self.observe([1, 3, 5, 4, 2]))
        self.assertEqual((full["action"], full["remaining"]), ("final-reconciliation", 0))

    def test_parent_missing_outside_pilot_and_bad_graph(self):
        self.plan["items"][1]["members"] = [12]
        result = bulk.assess(self.plan, self.observe())
        self.assertEqual(result["first_gaps"], [2])
        self.assertEqual(result["action"], "hold")
        self.plan["parents"][0][1] = 13
        with self.assertRaises(ValueError):
            bulk.assess(self.plan)
        self.plan["parents"][0][1] = 999
        with self.assertRaises(ValueError):
            bulk.assess(self.plan)

    def test_slot_duplicates_and_wrong_membership(self):
        for change in (dict(id=1), dict(id=True), dict(members=[10, 10, 12]),
                       dict(members=[10]), dict(risks=["stale"]), dict(size=-1)):
            case = copy.deepcopy(self.plan)
            case["items"][1].update(change)
            with self.assertRaises(ValueError):
                bulk.assess(case)
        self.plan["unchanged"] = 8
        with self.assertRaises(ValueError):
            bulk.assess(self.plan)

    def test_zero_residual_changes(self):
        self.plan.update(unchanged=12, items=[], classes=[])
        report = bulk.assess(self.plan)
        self.assertEqual(report["action"], "no-changes")
        self.assertEqual(report["forecast"]["writes"], 0)
        self.assertFalse(report["admission"])

    def test_budget_and_pricing(self):
        for name, limit in [("pilot", 2), ("requests", 41), ("cost_micros", 131), ("ms", 5099)]:
            case = copy.deepcopy(self.plan)
            case["limits"][name] = limit
            self.assertTrue(bulk.assess(case)["attention"])
            obs = dict(self.observe(), plan=ws.digest(case))
            self.assertEqual(bulk.assess(case, obs)["action"], "hold")
        self.plan["pricing"] = None
        self.assertIn("unknown-cost", bulk.assess(self.plan)["flags"])
        self.plan["limits"]["cost_micros"] = None
        self.assertIsNone(bulk.assess(self.plan)["forecast"]["upper_cost_micros"])

    def test_drift_lost_response_and_replay(self):
        for change in (dict(state="unknown"), dict(state="failed"), dict(state="drift"),
                       dict(checks=["intent"]), dict(ms=901), dict(reads=4),
                       dict(reads=7), dict(writes=2)):
            obs = self.observe()
            obs["results"][0].update(change)
            self.assertEqual(bulk.assess(self.plan, obs)["action"], "hold")
        for order in ([1, 3], [1, 2, 3, 5], []):
            self.assertEqual(bulk.assess(self.plan, self.observe(order))["action"], "hold")
        for order in ([1, 1], [7]):
            with self.assertRaises(ValueError):
                bulk.assess(self.plan, self.observe(order))
        obs = self.observe()
        self.plan["snapshot"] += 1
        with self.assertRaises(ValueError):
            bulk.assess(self.plan, obs)

    def test_unknown_cost_never_disappears_and_invalid_counts_rejected(self):
        obs = self.observe()
        obs["results"][-1].update(writes=0, state="unknown", reads=1, checks=[])
        result = bulk.assess(self.plan, obs)
        self.assertEqual((result["action"], result["remaining"]), ("hold", 3))
        self.assertIsNone(result["forecast"])
        for reads in (-999, False, 3.0):
            obs["results"][-1]["reads"] = reads
            with self.assertRaises(ValueError):
                bulk.assess(self.plan, obs)

    def test_closed_local_input(self):
        import argparse
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            (base / "plan.json").write_text(json.dumps(self.plan), encoding="utf8")
            a = argparse.Namespace(input="plan.json", observations=None)
            self.assertEqual(bulk.command(base, a)["affected"], 5)
            (base / "bad.json").write_bytes(b"null")
            a.observations = "bad.json"
            with self.assertRaises(ValueError):
                bulk.command(base, a)
            a.input = "bad.json"
            a.run, a.timeout, a.idle = "b" * 32, 0, 1
            with self.assertRaises(ValueError):
                watch.command(base, a)
            a.input = "../plan.json"
            with self.assertRaises(ValueError):
                bulk.command(base, a)
            with self.assertRaises(ValueError):
                ws.parse('{"id": 1, "id": 2}')


class Completion(unittest.TestCase):
    run_key = "a" * 32

    def setUp(self):
        self.now = 0.0
        self.delays = []
        self.row = dict(run=self.run_key, sequence=0, done=0, total=3, state="running",
                        retry_ms=0, code=None)

    def pause(self, delay):
        self.delays.append(delay)
        self.now += delay

    def observe(self, read, **kw):
        return watch.observe(read, self.run_key, clock=lambda: self.now, wait=self.pause, **kw)

    def test_progress_and_completion(self):
        rows = iter([None, self.row, self.row, dict(self.row, sequence=1, done=1),
                     dict(self.row, sequence=2, done=3, state="finished", code=0)])
        answer = self.observe(rows.__next__)
        self.assertFalse(answer["attention"] or answer["admission"])
        self.assertEqual(answer["next"], "verify-result")
        self.assertEqual(self.delays, [.05, .05, .1, .05])

    def test_event_wakes_before_poll_and_timeout_does_not_cancel_job(self):
        def signal(delay):
            self.now += .001
            self.row.update(sequence=1, state="failed", code=3)
        result = watch.observe(lambda: self.row, self.run_key, wait=signal, clock=lambda: self.now)
        self.assertEqual(result["elapsed_ms"], 1)
        self.assertTrue(result["attention"])
        self.assertEqual(self.observe(lambda: None, timeout=0)["state"], "timeout")
        self.assertEqual(self.observe(lambda: None, timeout=10, idle=3)["state"], "stalled")
        self.assertAlmostEqual(sum(self.delays), 3)
        self.assertLessEqual(max(self.delays), 2)

    def test_delayed_completion_and_heartbeat_cannot_reset_deadlines(self):
        for idle, timeout, expected in ((2, 1, "timeout"), (1, 2, "stalled")):
            done = dict(self.row, state="finished", code=0, done=3, sequence=1)
            seq = iter([self.row, done])
            outcome = watch.observe(seq.__next__, self.run_key, timeout, idle,
                                    clock=lambda: self.now, wait=lambda delay: self.pause(10))
            self.assertEqual(outcome["state"], expected)
            self.assertEqual(outcome["done"], 0)
        def progress():
            self.row["sequence"] += 1
            return self.row
        self.assertEqual(self.observe(progress, timeout=4, idle=1)["state"], "stalled")
        self.assertEqual(self.observe(lambda: done, timeout=0)["state"], "finished")

    def test_late_backoff_must_be_respected(self):
        seq = iter([self.row, dict(self.row, sequence=1, state="backoff", retry_ms=32000)])
        result = watch.observe(seq.__next__, self.run_key, timeout=1, clock=lambda: self.now,
                               wait=lambda delay: self.pause(1.003))
        self.assertEqual((result["state"], result["retry_ms"]), ("backoff", 32000))

    def test_lock_does_not_resume_after_budget(self):
        import lanes
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            held = lanes.lock(root, "worker")
            held.__enter__()
            def release(delay):
                self.now += 4
                held.__exit__(None, None, None)
            with patch.object(lanes.time, "monotonic", side_effect=lambda: self.now), \
                 patch.object(lanes.time, "sleep", side_effect=release):
                with self.assertRaises(ValueError):
                    with lanes.lock(root, "worker", .1):
                        self.fail("Late grant")
                with lanes.lock(root, "worker", 0):
                    pass

    def test_cancelled_backoff_unknown(self):
        for state in ("unknown", "cancelled", "backoff"):
            delay = 9999999 if state == "backoff" else 0
            answer = self.observe(lambda: dict(self.row, state=state, retry_ms=delay), timeout=1)
            self.assertTrue(answer["attention"])
            self.assertEqual((answer["state"], answer["retry_ms"]), (state, delay))
            self.assertFalse(self.delays)

    def test_identity_partial_completion_and_regression(self):
        for row in (dict(run="b" * 32), dict(done=True), dict(state="finished", code=0),
                    dict(state="finished", done=3, code=False), dict(state="failed", code=0),
                    dict(sequence=1, total=4), dict(done=2), dict(sequence=2, done=0)):
            seq = iter([dict(self.row, sequence=1, done=1), dict(self.row, **row)])
            with self.assertRaises(ValueError):
                self.observe(seq.__next__)


class Scoped(test_evidence45.Project):
    def setUp(self):
        super().setUp()
        self.name = "tests/test_panel.py"
        path = self.root / self.name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"initial")
        self.cli("adapt", "--apply")
        code = test_evidence45.CHECK.replace('"page.txt"', '"tests/test_panel.py"')
        code = code.replace('Path(".").iterdir()', 'Path(".").rglob("*") if p.is_file()')
        (self.root / "unit.py").write_text(code, encoding="utf8")
        self.cfg["admission"]["areas"]["reader"]["files"] = [self.name]
        self.cfg["admission"]["isolated_tests"] = [self.name]
        self.store()

    def test_context_only_for_the_right_tasks(self):
        ordinary = self.cli("route", "change", "--read")
        self.assertFalse({"bulk", "watch"}.intersection(ordinary["guides"]))
        chosen = self.cli("route", "bulk", "--input", "--read", "--scope", "mechanical")
        self.assertEqual(chosen["mode"], "FULL")
        self.assertEqual(chosen["escalation"]["risk"], "critical")
        self.assertIn("bulk", chosen["tools"])
        self.assertIn("bulk", chosen["guides"])

    def test_mapped_code_and_its_test_retain_only_disjoint_checks(self):
        origin = self.run_and_verify()
        (self.root / self.name).write_bytes(b"broken")
        self.source.write_bytes(b"state=2")
        key = self.start("requirement")
        preview = self.cli("admit", "plan")
        self.assertEqual(preview["changed_test_consumers"], ["reader"])
        self.assertEqual(preview["fresh"], ["native", "reader", "storage"])
        self.cli("qualify", "--trust", key, fail=True)
        (self.root / self.name).write_bytes(b"repaired")
        result = self.run_and_verify("defect")
        self.assertIn("reader", result["fresh"])
        self.assertEqual(result["proofs"]["render"], origin["proofs"]["render"])

    def test_unknown_and_migration_run_cold(self):
        self.run_and_verify()
        (self.root / self.name).write_bytes(b"new")
        (self.root / "migration.py").write_bytes(b"updated")
        self.assertEqual(len(self.cli("admit", "plan")["fresh"]), 6)
        self.cfg["admission"].pop("isolated_tests")
        self.store()
        self.assertEqual(len(self.cli("admit", "plan")["fresh"]), 6)

    def test_invalid_leaf_and_traceable_retries(self):
        import partitions
        for leaf in ("helpers", "runner", "discovery", "shared", "mutation", "faults",
                     "isolation", "boundaries", "native", "schema", "delivery", "release"):
            name = "tests/test_" + leaf + ".py"
            cfg = copy.deepcopy(self.cfg)
            cfg["admission"]["isolated_tests"] = [name]
            cfg["admission"]["areas"]["reader"]["files"] = [name]
            with self.assertRaises(ValueError):
                partitions.validate(cfg, {name, "app.py", "unit.py", "theme.json", "help.txt",
                                           "check.py", "migration.py"})
        self.cfg["admission"]["isolated_tests"] = ["unit.py"]
        self.store()
        self.cli("plan", fail=True)
        def row(**replace):
            trial = dict(policy="x", scope="a", candidate="v", action="preflight",
                         status="preflight-passed", reason="retry",
                         stages=[dict(stage="adapter/render", status="passed", ms=152)])
            trial.update(replace)
            return trial
        data = [row(reason="first"), row(status="failed", stages=[]), row(), row(),
                row(candidate="w"), row(reason="regression"),
                row(status="failed"), row(), row(action="qualify"), row(policy="y")]
        with patch.object(timing, "history", return_value=data):
            report = calibration.report(self.root, {})
        self.assertEqual(report["inspect_repeats"], [dict(stage="adapter/render", repeats=1, measured_ms=152)])
