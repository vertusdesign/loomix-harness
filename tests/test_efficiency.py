"""Control requests, resource fences and negative regression cases for 4.7."""

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_precision as cases
import test_resources
import gate
import resources
import timing
import workspace as ws


class Feedback(unittest.TestCase):
    def setUp(self):
        self.f = cases.Precision()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.cli = self.f.cli

    def test_failed_regression_cannot_resume_a_partial_pass(self):
        self.f.run_and_verify()
        self.f.card.write_bytes(cases.NAVY)
        key = self.f.start("requirement")
        invoke = gate.invoke

        def interrupt(c, *args, **kwargs):
            if c["id"] == "native":
                raise ValueError("Control failed after checking the cases")
            return invoke(c, *args, **kwargs)

        with patch.object(gate, "invoke", side_effect=interrupt):
            self.cli("qualify", "--trust", key, "--reason", "regression", fail=True)
        plan = self.cli("admit", "plan")
        self.assertEqual(plan["cases"]["render"], sorted(cases.CASES))
        self.assertEqual(len(plan["fresh"]), 6)
        self.assertFalse(plan["admission"])

    def test_reuse_across_overlapping_requests(self):
        first = self.cli("route", "ui", "--read", "--reuse", "new", "--with-plan")
        self.assertEqual(first["plan"], self.cli("plan", "--brief"))
        second = self.cli("route", "ui", "visual", "--read", "--reuse", first["reuse_key"])
        entire = self.cli("route", "ui", "visual", "--read")
        self.assertTrue(first["reuse_key"].startswith("m"))
        self.assertTrue(second["reused_guides"])
        self.assertIn("visual", second["guides"])
        loaded = {n: first["guides"][n] for n in second["reused_guides"]}
        self.assertEqual(dict(loaded, **second["guides"]), entire["guides"])
        self.assertEqual(entire["escalation"], second["escalation"])
        self.cli("route", "ui", "--reuse", "bad", fail=True)
        self.cli("route", "ui", "--read", "--reuse", "bad", fail=True)

    def test_compact_preserves_proofs_and_errors(self):
        key = self.f.start()
        preview = self.cli("admit", "plan", "--brief")
        self.assertEqual(preview["case_counts"], {"render": len(cases.CASES)})
        self.cli("qualify", "--brief", "--trust", "f" * 64, fail=True)
        result = self.cli("qualify", "--brief", "--trust", key)
        self.assertEqual(result["status"], "qualified")
        self.assertNotIn("proofs", result["execution"])
        body = ws.read(self.f.root, ws.CACHE + key + ".json")["record"]
        self.assertEqual(len(body["execution"]["proofs"]["render"]["cases"]), len(cases.CASES))
        self.assertEqual(body["run"], result["run"])
        self.assertIn("queue/worker", [s["stage"] for s in timing.history(self.f.root)[-1]["stages"]])


class Scheduling(unittest.TestCase):
    def setUp(self):
        self.f = test_resources.Pool()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def test_browser_and_disk_independent(self):
        spec = dict(browser=["browser"], io=["disk"], short=["fast"])
        resources.validate({"resources": spec}, {"browser", "fast", "disk", "regular"})
        for group in ("browser", "short", "io"):
            with self.assertRaises(ValueError):
                resources.validate({"resources": {group: ["no"]}}, {"yes"})
        with self.f.lease(["browser"], **spec):
            with self.assertRaisesRegex(ValueError, "busy"), self.f.lease(["browser"], **spec):
                self.fail()
            with self.f.lease(["disk"], **spec):
                with self.f.lease(["fast"], **spec) as fast:
                    self.assertEqual(fast["workers"], 1)
                with self.assertRaisesRegex(ValueError, "busy"), self.f.lease(["disk"], **spec):
                    self.fail()

    def test_ready_work_priority_age_and_exclusive_resources(self):
        from contextlib import ExitStack
        spec = {"resources": dict(short=["quick", "tab"], browser=["tab"])}
        with self.f.lease(["tab"], browser=["tab"]):
            self.assertEqual(resources.order(spec, ["tab", "long", "quick"]), ["quick", "long", "tab"])
        self.assertLess(resources._priority(2, True, 1), resources._priority(0, False, 0))
        self.assertGreater(resources._priority(4, True, 1), resources._priority(0, False, 0))
        import time
        with ExitStack() as stack:
            resources._ticket(self.f.pool, stack, time.monotonic(), True, 0)
            with self.assertRaisesRegex(ValueError, "busy"), self.f.lease(["long"]):
                self.fail()
        with self.f.lease(["long"]) as grant:
            self.assertEqual(grant["workers"], 1)


class Calibration(unittest.TestCase):
    def setUp(self):
        import benchmark46
        self.f = benchmark46.Example()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.cli = self.f.cli

    def test_bootstrap_and_observation_compare_real_methods(self):
        path = "bootstrap.json"
        ws.save(self.f.root, path, dict(inputs=["tests/test_card.py", "card.py"],
                                       targets=dict(ink=dict(file="card.py", function="glyph"))))
        self.cli("adapt", "--apply")
        candidate = self.f.key()
        self.cli("calibrate", "seed", "--input", path, "--trust", "f" * 64, fail=True)
        result = self.cli("calibrate", "seed", "--input", path, "--trust", candidate)
        self.assertFalse(result["admission"])
        self.assertEqual(result["proposal"]["test_card.Card.test_title"], ["*"])
        self.assertEqual(result["proposal"]["test_card.Card.test_foreground"], ["ink"])
        observed = self.cli("calibrate", "observe", "--suite", "glyph", "--trust", candidate)
        self.assertEqual(observed["expand"], [])
        self.assertEqual(observed["removed"], [])
        self.assertFalse(observed["admission"])
        self.cli("seal", fail=True)

    def test_seed_cannot_use_a_busy_io_lane(self):
        self.f.cfg["resources"] = dict(io=["glyph"], wait_seconds=0)
        self.f.store()
        path = "bootstrap.json"
        ws.save(self.f.root, path, dict(inputs=["tests/test_card.py", "card.py"],
                                       targets=dict(ink=dict(file="card.py", function="glyph"))))
        self.cli("adapt", "--apply")
        with resources.slots(self.f.root, self.f.cfg, ["glyph"]):
            message = self.cli("calibrate", "seed", "--input", path, "--trust", self.f.key(), fail=True)
            self.assertIn("busy", message)

    def test_miss_requires_correction_and_full_verified_recovery(self):
        self.f.trial(0, "first")
        key = self.f.key()
        self.cli("calibrate", "miss", "--trust", key)
        self.cli("verify", fail=True)
        self.assertTrue(self.cli("calibrate", "report")["control"]["pending"])
        self.cli("admit", "reopen", "--cause", "evidence", "--reason", "An escaped bug needs a new check.")
        from freeze_fixture import freeze
        freeze(self.cli, self.cli("plan"))
        self.cli("qualify", "--trust", key, fail=True)
        dep = self.f.cfg["admission"]["precision"]["suites"]["glyph"]
        dep["test_card.Card.test_title"] = ["ink"]
        self.f.store()
        self.cli("admit", "reopen", "--cause", "evidence", "--reason", "Corrected reviewed consumer map.")
        self.assertEqual(self.f.trial(0, "first")["fresh"], 3)
        summary = self.cli("calibrate", "report")
        self.assertEqual(summary["control"]["misses"], 1)
        self.assertFalse(summary["control"]["pending"])
        self.assertTrue(any(s["selection"] for s in summary["samples"]))

    def test_monitor_catches_a_new_read_and_holds_the_map(self):
        path = self.f.root / "tests/test_card.py"
        path.write_bytes(path.read_bytes().replace(b'card.title("  ")', b'(card.glyph(), card.title("  "))[1]'))
        from freeze_fixture import freeze
        plan = self.cli("plan")
        freeze(self.cli, plan)
        self.cli("qualify", "--trust", plan["candidate"], fail=True)
        self.assertTrue(self.cli("calibrate", "report")["control"]["pending"])
        self.cli("seal", fail=True)

    def test_observation_failure_also_blocks_retained_cases(self):
        self.check_missed_case(True)

    def test_cold_failure_in_retained_case_automatically_quarantines(self):
        self.check_missed_case(False)

    def test_interrupted_cold_control_preserves_forecast(self):
        self.check_missed_case(False, interrupt=True)

    def test_multiple_failed_maps_stay_rejected(self):
        import calibration
        import copy
        first = self.f.cfg
        other = copy.deepcopy(first)
        other["admission"]["precision"]["suites"]["glyph"]["test_card.Card.test_title"] = ["ink"]
        for cfg in (first, other):
            calibration.fence(self.f.root, cfg, miss=True)
        report = self.cli("calibrate", "report")
        self.assertEqual(set(report["control"]["rejected"]), {calibration.map_key(c) for c in (first, other)})
        for cfg in (first, other):
            with self.assertRaisesRegex(ValueError, "rejected"):
                calibration.before(self.f.root, cfg, "auto", {}, {}, {})

    def check_missed_case(self, observe, interrupt=False):
        # Deliberately simulate an incomplete map that escaped the initial review.
        self.f.cfg["admission"]["precision"]["monitor"] = False
        self.f.store()
        source = self.f.root / "tests/test_card.py"
        source.write_bytes(source.read_bytes() + b"""
    def test_wrong_omission(self):
        with self.subTest(private_fixture="hidden"):
            self.assertEqual(card.glyph()[2][:3],bytes.fromhex("142230"))
""")
        self.f.cfg["admission"]["precision"]["suites"]["glyph"]["test_card.Card.test_wrong_omission"] = []
        self.f.store()
        from freeze_fixture import freeze
        plan = self.cli("plan")
        freeze(self.cli, plan)
        self.cli("qualify", "--trust", plan["candidate"])
        self.cli("seal")
        self.cli("admit", "reopen", "--cause", "requirement", "--reason", "Use the next approved foreground.")
        path = self.f.root / "card.py"
        path.write_bytes(path.read_bytes().replace(b"142230", b"004080"))
        plan = self.cli("plan")
        freeze(self.cli, plan)
        self.assertEqual(len(self.cli("admit", "plan")["cases"]["glyph"]), 1)
        if interrupt:
            with patch.object(gate.precheck, "readiness", side_effect=ValueError("Unavailable")):
                self.cli("qualify", "--trust", plan["candidate"], "--reason", "regression", fail=True)
        if observe:
            import partitions
            body = partitions.load(self.f.root, partitions.LOCAL)
            body["cycle"]["count"] = self.f.cfg["admission"]["precision"]["full_after"]
            partitions.save(self.f.root, partitions.LOCAL, body)
            self.cli("calibrate", "observe", "--suite", "glyph", "--trust", plan["candidate"], fail=True)
        else:
            message = self.cli("qualify", "--trust", plan["candidate"], "--reason", "regression", fail=True)
            self.assertIn("Cold check caught", message)
        self.assertEqual(self.cli("calibrate", "report")["control"]["misses"], 1)
        self.cli("qualify", "--trust", plan["candidate"], fail=True)

    def test_tracing_preserves_import_order_and_marks_threaded_consumers(self):
        import subprocess
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "models.py").write_bytes(b"def build(): return 5")
            (root / "tests").mkdir()
            (root / "tests/test_local.py").write_bytes(b"""import unittest,threading
class Local(unittest.TestCase):
 def test_worker(self):
  import models
  self.assertEqual(models.build(),5)
  t=threading.Thread(target=models.build)
  t.start()
  t.join()
""")
            name = "test_local.Local.test_worker"
            packet = dict(cases=[name], observe=dict(ink=dict(file="models.py", function="build")))
            data = subprocess.check_output([sys.executable, "-I", "-B", "-S",
                   str(ws.HOME / "scripts/adapter.py"), "cases"], cwd=tmp,
                   input=json.dumps(packet).encode())
            self.assertTrue(json.loads(data)["observed"][name]["uncertain"])

    def test_map_identity_ignores_dependency_list_order(self):
        import calibration
        detail = self.f.cfg["admission"]["precision"]
        deps = detail["suites"]["glyph"]["test_card.Card.test_foreground"]
        deps.append("paper")
        key = calibration.map_key(self.f.cfg)
        deps.reverse()
        self.assertEqual(key, calibration.map_key(self.f.cfg))

    def test_worker_read_and_stat_are_distinct(self):
        import subprocess
        import json
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "target.py"
            path.write_text("def color(): return 7\n", encoding="utf8")
            scripts = str(ws.HOME / "scripts")
            child = ("import sys;sys.path.insert(0," + repr(scripts) +
                     ");import observation,runpy\nwith observation.child(): runpy.run_path('target.py')['color']()")
            main = """import sys,os,json,unittest,subprocess
sys.path.insert(0,sys.argv[1])
import observation
class T(unittest.TestCase):
 def test_stat(self): os.stat("target.py")
 def test_file(self):
  with open("target.py") as f: f.read()
 def test_child(self): subprocess.run([sys.executable,"-I","-B","-c",sys.argv[2]],check=True)
r=unittest.TestResult()
with observation.observe(dict(ink=dict(file="target.py",function="color")),r) as obs:
 unittest.defaultTestLoader.loadTestsFromTestCase(T).run(r)
assert r.wasSuccessful()
print(json.dumps({i:obs.merged(T("test_"+i).id()) for i in ("stat","file","child")}))
"""
            rows = json.loads(subprocess.check_output([sys.executable, "-I", "-B", "-c", main,
                                                       scripts, child], cwd=tmp))
            self.assertFalse(rows["stat"]["uncertain"])
            self.assertTrue(rows["file"]["uncertain"])
            self.assertEqual(rows["child"]["child_targets"], ["ink"])
            self.assertTrue(rows["child"]["uncertain"])
