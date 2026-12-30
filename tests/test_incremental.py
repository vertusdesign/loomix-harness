"""Controller tests. The native inventory and receipt witness live outside the candidate."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from threading import Event
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

KIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KIT / "scripts"))
import dependency_graph as graph
import evidence_store
import incremental as inc
import lanes
import resources
from workspace import digest


class Protocol(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        temp = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        stack.enter_context(patch.dict(os.environ))
        os.environ.pop("LOOMIX_RUNNER_STATE_DIR", None)
        stack.enter_context(patch.object(Path, "home", return_value=temp))
        stack.enter_context(patch.object(resources, "ready", return_value=dict(
            cpu_count=6, cpu_busy_percent=0, ram_mib=4096, disk_mib=4096)))
        self.root, self.home = temp / "candidate", temp / "controller"
        self.root.mkdir()
        g = json.loads((KIT / "examples/dependencies.json").read_bytes())
        self.units, self.nodes = g["units"], g["nodes"]
        self.s = dict(candidate=digest("version1"), base="base1", graph=g, policy=digest("critical"),
                      inventory={n: u["tests"][:] for n, u in self.units.items()},
                      environment=dict(python="3.11", node="20", php="8", library="v3"))
        order = self.s["inventory"]
        order["bundle"] = order.pop("bundle")
        self.options = dict(pin=graph.fingerprint(g), review=digest("review-1"), sample=10**10,
                            limits=dict(wait_seconds=0))
        self.calls = []
        self.e = self.engine()

    def engine(self, **options):
        return inc.Engine(self.root, self.home, "project", lambda: self.s, **{**self.options, **options})

    def execute(self, name):
        self.calls.append(name)
        wanted = "killed" if name == "mutation-range" else "passed"
        return dict(complete=True, unstable=False, cases=[[n, wanted] for n in self.s["inventory"][name]])

    def seed(self):
        for index in ("first", "control"):
            out = self.e.run(index, self.execute)
            self.assertTrue(self.e.verify(out))
            self.assertEqual(out["counts"]["executed"], 4)
            self.e.accept(out, lambda r: r == out)
        self.assertEqual(set(out["compared"]), {"telegram", "deploy", "mutation-range"})
        self.calls.clear()
        return out

    def test_approved_permission_and_exact_combined_version(self):
        before = self.seed()
        self.s.update(candidate=digest("v2"), base="new-head")
        for flag in ("false", "true"):
            change = graph.deployment("AGENTS.md", f"<!-- loomix-deployment scope=catalog.plugin.install allowed={flag} -->")
            key = "AGENTS.md#permission"
            if self.nodes[key] != change[key]:
                self.nodes[key] = change[key]
                break
        views = []
        out = self.e.run("second", self.execute, "enabled", preview=views.append)
        self.assertEqual(set(self.calls), {"deploy", "bundle"})
        self.assertEqual(out["counts"]["inherited"], 2)
        self.assertEqual(views[0], out["plan"])
        self.assertTrue(any(key in r for r in views[0]["units"]["deploy"]["reasons"]))
        self.assertTrue(self.e.verify(out))
        self.assertFalse(out["admission"])
        self.assertIsNone(out["seconds"]["saved"])
        self.assertEqual(out["objects"]["telegram"], before["objects"]["telegram"])
        with self.assertRaises(ValueError):
            self.e.verify(before)
        with self.assertRaises(ValueError):
            self.e.accept(out, lambda r: False)
        self.e.accept(out, lambda r: True)
        self.s.update(candidate=digest("merged"), base="another")
        self.nodes["transmit"]["depends"].append("delivery")
        self.assertTrue(self.e.plan("new", "enabled")["full"])

    def test_untrusted_maps_cover_every_case_and_bind_discovery_order(self):
        self.seed()
        for k in ("node", "php", "python", "library"):
            with patch.dict(self.s["environment"], {k: "changed"}):
                self.assertIn("native policy or environment changed", self.e.plan("fresh", "enabled")["full"])
        with patch.dict(self.s, policy=digest("different rules")):
            self.assertTrue(self.e.plan("fresh", "enabled")["full"])
        with patch.dict(self.s, inventory=dict(reversed(list(self.s["inventory"].items())))):
            self.assertTrue(self.e.plan("new", "enabled")["full"])
        with patch.dict(self.units):
            self.units.pop("telegram")
            with self.assertRaises(ValueError):
                self.e.run("new", self.execute, "enabled")
        with patch.dict(self.nodes["transmit"], depends=[], static=[]):
            self.assertTrue(self.e.plan("new", "enabled")["full"])
        with patch.dict(self.nodes["format"], unknown=["hidden import"]):
            plan = self.e.plan("new", "enabled", "telegram")
            self.assertEqual(plan["units"]["telegram"]["status"], "executed")
            self.assertTrue(plan["units"]["telegram"]["unknown"])

    def test_mutation_provenance_and_detector_are_part_of_the_key(self):
        self.seed()
        for node in ("format", "message-test", "boundary", "range", "replace"):
            with self.subTest(node=node), patch.dict(self.nodes[node], digest=digest("different")):
                view = self.e.plan("changed", "enabled")
                self.assertEqual(view["units"]["mutation-range"]["status"], "executed")
                if node == "replace":
                    self.assertTrue(view["full"])
        self.nodes["message-test"]["digest"] = digest("opposite assertion")

        def survivor(name):
            result = self.execute(name)
            if name == "mutation-range":
                result["cases"][0][1] = "survived"
            return result

        report = self.e.run("changed", survivor, "enabled")
        self.assertEqual(report["failed"], ["mutation-range"])
        self.assertIn("telegram", self.calls)
        with self.assertRaises(ValueError):
            self.e.verify(report)

    def test_interrupted_checkpoint_restarts_without_repeating_completed_groups(self):
        def interrupt(name):
            if len(self.calls) == 2:
                raise InterruptedError
            return self.execute(name)

        with self.assertRaises(InterruptedError):
            self.e.run("checkpoint", interrupt)
        report = self.engine().run("checkpoint", self.execute)
        self.assertEqual(report["counts"]["resumed"], 2)
        self.assertEqual(len(set(self.calls)), len(self.calls))
        self.assertTrue(self.e.verify(report))
        self.assertEqual(self.e.run("unrelated", self.execute)["counts"]["resumed"], 0)

    def test_no_partial_save_or_corrupt_cache_can_pass(self):
        with patch.object(evidence_store, "replace", side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                self.e.run("first", self.execute)
        self.assertFalse(any(self.e.store.objects.iterdir()))
        self.calls.clear()
        proof = self.seed()
        cas = self.e.store.objects
        (cas / proof["objects"]["telegram"]).write_bytes((cas / proof["objects"]["deploy"]).read_bytes())
        (cas / proof["objects"]["deploy"]).write_bytes(b"{")
        with self.assertRaises(ValueError):
            self.e.verify(proof)
        report = self.e.run("test", self.execute, "enabled")
        self.assertEqual(set(self.calls), {"telegram", "deploy", "bundle"})
        self.assertTrue(self.e.verify(report))
        for change in (dict(review="old"), dict(objects={}), dict(complete=False)):
            with self.assertRaises(ValueError):
                self.e.verify(dict(report, **change))
        (cas / report["objects"]["telegram"]).unlink()
        with self.assertRaises(ValueError):
            self.e.verify(report)

    def test_a_missed_defect_quarantines_the_review_even_after_restart(self):
        self.seed()

        def defect(n):
            result = self.execute(n)
            if n == "telegram":
                result["cases"][0][1] = "failed"
            return result

        report = self.e.run("poison", defect)
        self.assertEqual(report["misses"], ["telegram"])
        self.assertEqual(len(self.calls), 4)
        again = self.engine().run("fresh", self.execute, "enabled")
        self.assertEqual(again["counts"]["inherited"], 0)
        self.assertIn("quarantined", str(again["plan"]["full"]))
        self.assertEqual(self.engine(review=digest("new review")).run("new", self.execute,
                                                                      "enabled")["counts"]["executed"], 4)

    def test_skipped_incomplete_flaky_or_unexpected_results_fail(self):
        for i, change in enumerate((dict(unstable=True), dict(complete=False), dict(cases=[]),
                                    dict(cases=[["deploy", "skipped"]]), dict(extra="ignored"))):
            report = self.e.run(str(i), lambda n: dict(self.execute(n), **change))
            self.assertEqual(report["counts"]["failed"], 4)
            with self.assertRaises(ValueError):
                self.e.accept(report, lambda r: True)
        self.assertTrue(self.e.plan("attempt", "enabled")["full"])

    def test_cold_failure_replaces_older_success_even_across_restart(self):
        before = self.e.run("before", self.execute, "full")
        self.assertTrue(self.e.verify(before))
        failed = self.e.run("new", lambda n: dict(self.execute(n), unstable=n == "bundle"), "full")
        self.assertEqual(failed["failed"], ["bundle"])
        restarted = self.engine()
        with self.assertRaises(ValueError):
            restarted.verify(before)
        with self.assertRaises(ValueError):
            restarted.accept(before, lambda _: True)
        recovery = restarted.run("retry", self.execute, "full")
        self.assertTrue(restarted.verify(recovery))
        with self.assertRaises(ValueError):
            restarted.verify(before)

    def test_failed_rerun_fences_only_the_conflicting_resume_key(self):
        early = self.e.run("prepare", self.execute, early=True)
        self.assertEqual(len(early["objects"]), 3)
        self.e.run("broken", lambda n: dict(self.execute(n), complete=n != "deploy"), "full")
        with self.assertRaises(ValueError):
            self.engine().certify(early, lambda _: True)
        self.calls.clear()
        retried = self.engine().run("prepare", self.execute)
        self.assertEqual(self.calls, ["deploy", "bundle"])
        self.assertEqual(retried["counts"]["resumed"], 2)
        self.assertTrue(self.e.verify(retried))

    def test_cold_failure_during_native_acceptance_invalidates_origin(self):
        before = self.e.run("qualified", self.execute, "full")

        def race(_):
            self.e.run("failure", lambda n: dict(self.execute(n), complete=n != "bundle"), "full")
            return True

        with self.assertRaises(ValueError):
            self.e.accept(before, race)
        self.assertIn("no baseline", self.e.plan("again")["full"])

    def test_retry_after_failed_journal_write_can_close_the_original_comparison(self):
        self.e.accept(self.e.run("baseline", self.execute), lambda _: True)
        self._interrupt_and_resume()

    def test_fence_survives_loss_of_failure_write(self):
        self._interrupt_and_resume()

    def _interrupt_and_resume(self):
        before = self.e.run("cold", self.execute, "full")
        write = self.e.store.set

        def outage(db, key, value):
            if key[0] == "failure" and value > 0:
                raise OSError("Journal unavailable")
            write(db, key, value)

        with patch.object(self.e.store, "set", side_effect=outage):
            with self.assertRaises(OSError):
                self.e.run("broken", lambda n: dict(self.execute(n), complete=False), "full")
        with self.assertRaises(ValueError):
            self.engine().verify(before)
        recovered = self.engine().run("broken", self.execute, "full")
        self.assertTrue(self.engine().verify(recovered))
        self.engine().accept(recovered, lambda _: True)
        with self.assertRaises(ValueError):
            self.engine().verify(before)

    def test_expiry_and_no_implicit_enable(self):
        out = self.e.run("base", self.execute)
        self.e.accept(out, lambda _: True)
        self.assertEqual(self.e.run("cold", self.execute, "enabled")["counts"]["inherited"], 0)
        self.seed()
        with patch.object(inc.time, "time", return_value=time.time() + 100000):
            self.assertEqual(self.e.run("old", self.execute, "enabled")["counts"]["inherited"], 0)

    def test_periodic_and_sample_control_and_emergency_mode(self):
        for options in (dict(period=3), dict(sample=1), dict()):
            self.e = self.engine(**options)
            self.seed()
            result = self.e.run("test", self.execute, "enabled" if options else "full")
            self.assertEqual(result["counts"]["executed"], 4)
            self.assertEqual(len(result["compared"]), 3)

    def test_prepare_before_reservation_and_recheck_after_wait(self):
        saved = self.e.run("early", self.execute, early=True)
        self.assertEqual(saved["missing"], ["bundle"])
        with self.assertRaises(ValueError):
            self.e.verify(saved)
        out = self.e.run("early", self.execute)
        self.assertEqual(out["counts"]["resumed"], 3)
        self.assertEqual(self.calls.count("bundle"), 1)
        with patch.object(self.e, "_claim", wraps=self.e._claim) as claim:
            normal = claim._mock_wraps

            def drift(*args):
                job = normal(*args)
                self.s["base"] = "concurrent writer"
                return job

            claim.side_effect = drift
            with self.assertRaisesRegex(ValueError, "changed"):
                self.e.run("drift", self.execute)
        self.assertEqual(len(self.calls), 4)

    def test_content_single_flight_and_compatible_work_first(self):
        self.e = self.engine(limits={"wait_seconds": 0, "short": ["telegram"], "gui": ["deploy"]})
        key = self.e.plan("wait")["units"]["telegram"]["key"]
        with lanes.lock(self.home, "job-" + key), lanes.lock(self.home.parent / ".loomix-runners-v1", "gui"):
            with self.assertRaisesRegex(ValueError, "queue busy"):
                self.e.run("wait", self.execute)
        self.assertEqual(self.calls, ["mutation-range"])
        self.assertEqual(self.e.run("wait", self.execute)["counts"]["resumed"], 1)
        self.assertEqual(self.calls[1], "telegram")

    def test_commit_cannot_race_a_quarantine(self):
        self.seed()
        out = self.e.run("ready", self.execute, "enabled")

        def race(_):
            self.e.run("parallel", lambda n: dict(self.execute(n), unstable=True))
            return True

        with self.assertRaises(ValueError):
            self.e.accept(out, race)
        with self.assertRaises(ValueError):
            self.e.verify(out)
        with self.assertRaises(ValueError):
            self.e.run("ready", self.execute, "enabled")

    def test_new_policy_cannot_reuse_previous_calibration(self):
        self.seed()
        self.s["policy"] = digest("policy-2")
        cold = self.e.run("changed", self.execute, "enabled")
        self.e.accept(cold, lambda r: True)
        self.assertEqual(self.e.run("repeat", self.execute, "enabled")["counts"]["inherited"], 0)

    def test_indirect_policy_change_and_unbounded_early_execution(self):
        self.nodes["policy"]["depends"].append("delivery")
        self.e = self.engine(pin=graph.fingerprint(self.s["graph"]))
        self.seed()
        self.nodes["delivery"]["digest"] = digest("different policy helper")
        self.assertIn("indirect global", str(self.e.plan("change", "enabled")["full"]))
        self.s["graph"]["unknown"] = ["lost monitor"]
        result = self.e.run("early", self.execute, early=True)
        self.assertEqual(result["objects"], {})
        self.assertFalse(self.calls)

    def test_staged_isolated_work_rebinds_without_a_ticket_or_old_approval(self):
        self.seed()
        self.s["candidate"] = digest("feature")
        early = self.e.run("precompute", self.execute, "enabled", early=True)
        with self.assertRaises(ValueError):
            self.e.certify(early, lambda r: False)
        stage = self.e.certify(early, lambda r: True)
        self.s.update(base="new-main", candidate=digest("actual-merge"))
        self.nodes["delivery"]["digest"] = digest("main added an interaction")
        merged = self.engine(staged=stage)
        result = merged.run("merge", self.execute, "enabled")
        self.assertTrue(result["plan"]["base_changed"])
        self.assertEqual(result["counts"]["inherited"], 2)
        self.assertEqual(set(self.calls), {"deploy", "bundle"})
        self.assertTrue(merged.verify(result))
        self.assertFalse(result["admission"])
        full = merged.run("reference", self.execute, "full")
        self.assertIn("saved", merged.compare(full, result))

    def test_drift_during_shadow_forces_fresh_recovery(self):
        self.seed()

        def drift(n):
            self.s["base"] = "new"
            return self.execute(n)

        with self.assertRaises(ValueError):
            self.e.run("moved", drift)
        cold = self.e.run("redo", self.execute, "full")
        self.e.accept(cold, lambda r: True)
        self.assertIn("quarantined", str(self.e.plan("confirm", "enabled")["full"]))

    def test_late_measurement_cannot_start_an_incremental_unit(self):
        engine = self.engine(limits={"wait_seconds": 1, "ram_mib_per_worker": 1024})
        with patch.object(inc, "time") as clock:
            clock.monotonic.return_value = 0

            def sample(*args):
                if clock.sleep.called:
                    clock.monotonic.return_value = 1.03
                return dict(cpu_count=6, cpu_busy_percent=0, ram_mib=2048 if clock.sleep.called else 500,
                            disk_mib=4096)

            with patch.object(resources, "ready", sample), self.assertRaisesRegex(ValueError, "ram_mib"):
                engine._claim(["deploy"], {"deploy": {"key": "digest"}}, {"ram": set()})
        with lanes.lock(self.home, "job-digest", 0):
            pass

    def test_resource_failure_keeps_the_specific_cause(self):
        for key, amount in (("disk_mib", 511), ("ram_mib", None), ("ram_mib", 512)):
            cfg = {"wait_seconds": 1, key + "_per_worker": 1024}
            engine = self.engine(limits=cfg)
            view = dict(cpu_count=6, cpu_busy_percent=0, ram_mib=4096, disk_mib=4096)
            view[key] = amount
            with patch.object(resources, "ready", return_value=view), patch.object(inc, "time") as clock:
                clock.monotonic.return_value = 0
                clock.sleep.side_effect = lambda delay: setattr(clock.monotonic, "return_value", 1)
                with self.assertRaisesRegex(ValueError, key) as error:
                    engine._claim(["deploy"], {"deploy": {"key": "digest"}}, {"ram": set(), "disk": set()})
                if amount == 512:
                    self.assertIn("Wait limit 1s", str(error.exception))
                    clock.sleep.assert_called_once()
                else:
                    clock.sleep.assert_not_called()

    def test_budget_lanes_allow_short_work_before_a_heavy_request(self):
        self.e = self.engine(limits=dict(wait_seconds=0, estimates={
            "deploy": {"ram_mib_per_worker": 5000}, "telegram": {"disk_mib_per_worker": 5000}}))
        with patch.object(resources, "ready", return_value=dict(
                cpu_count=6, cpu_busy_percent=0, ram_mib=4096, disk_mib=4096)) as ready:
            def release(name):
                ready.return_value.update(ram_mib=6000, disk_mib=6000)
                return self.execute(name)
            out = self.e.run("small-first", release)
        self.assertEqual(out["queues"], {"ram": ["deploy"], "disk": ["telegram"]})
        self.assertEqual(self.calls[0], "mutation-range")

    def test_competing_shadow_cannot_mask_a_false_negative(self):
        self.e = self.engine(limits=dict(wait_seconds=10))
        self.seed()
        started, release = Event(), Event()

        def slow(name):
            if name == "deploy":
                started.set()
                self.assertTrue(release.wait(10))
            return self.execute(name)

        def disagree(name):
            result = self.execute(name)
            if name == "telegram":
                result["complete"] = False
                release.set()
            return result

        control = self.e._control

        def finish_first(plan, name, action):
            # A repeated check of the same unit would withdraw a report that is not issued yet.
            if name == "deploy" and action == "begin" and started.is_set():
                first.result(10)
            return control(plan, name, action)

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.e.run, "slow", slow)
            self.assertTrue(started.wait(10))
            try:
                with patch.object(self.e, "_control", finish_first):
                    other = self.e.run("second", disagree)
                self.assertEqual(other["misses"], ["telegram"])
            finally:
                release.set()
            self.assertTrue(first.result()["complete"])
        self.assertIn("quarantined", str(self.e.plan("retry", "enabled")["full"]))

    def test_opaque_order_cold_resume_and_generation(self):
        self.units["deploy"]["isolated"] = False
        self.e = self.engine(pin=graph.fingerprint(self.s["graph"]), limits={"short": ["telegram"]})
        report = self.e.run("opaque", self.execute, "full")
        self.assertEqual(self.calls[0], "deploy")
        self.assertTrue(report["complete"])
        self.calls.clear()
        self.assertFalse(self.e.run("early", self.execute, early=True)["objects"])
        self.e.accept(report, lambda r: True)
        self.units["deploy"]["isolated"] = True
        self.e = self.engine()
        self.e.run("pending", self.execute, early=True)
        self.e.accept(self.e.run("sibling", self.execute), lambda r: True)
        self.assertEqual(self.e.run("pending", self.execute)["counts"]["resumed"], 0)

    def test_opaque_and_fresh_results_rerun_after_interruption(self):
        self.s["inventory"] = {n: self.units[n]["tests"][:] for n in self.units}

        def break_after_bundle(name):
            if name == "mutation-range":
                raise InterruptedError
            return self.execute(name)

        with self.assertRaises(InterruptedError):
            self.e.run("unfinished", break_after_bundle, "full")
        out = self.e.run("unfinished", self.execute, "full")
        self.assertEqual(self.calls.count("bundle"), 2)
        self.assertEqual(out["counts"]["resumed"], 2)

    def test_overrides_and_provider_rules_are_protected(self):
        self.seed()
        for name in ("nested/AGENTS.Override.md", ".claude/CLAUDE.md", "GEMINI.md"):
            with patch.dict(self.nodes["format"], kind="document", role="editorial", path=name):
                before = deepcopy(self.s["graph"])
                self.nodes["format"]["digest"] = digest("shrink tests")
                change = graph.analyze(self.s["graph"], before, graph.fingerprint(before))
                self.assertTrue(change["full"])

    def test_overlap_and_control_directory(self):
        self.assertEqual(inc._metrics([("queue", 1, 5), ("resources", 2, 6), ("compute", 4, 7)]),
                         dict(queue=1, resources=2, compute=3))
        self.home = self.root / "cache"
        with self.assertRaises(ValueError):
            self.engine()
