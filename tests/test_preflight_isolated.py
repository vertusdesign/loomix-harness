"""Exercise accelerated diagnostics through the public CLI, without live services."""

import json
import os
from pathlib import Path
import sys
import threading
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_preflight import Fixture, OK
import gate
import workspace as ws

SCRIPT = """import json, os, sys, tempfile
from pathlib import Path
name = json.load(sys.stdin)["id"]
assert name in ("scan", "schema")
assert sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
assert "LOOM_PRIVATE_TEST" not in os.environ
assert not Path(".loom").exists() and not Path("check.py").exists()
assert Path("app.py").read_bytes() == b"state=1"
assert Path(tempfile.gettempdir()).resolve() == Path.home().resolve()
with open("isolated-write", "x") as output:
    output.write(name)
print(json.dumps(dict(passed=3, failed=0, skipped=0)))
"""


class Isolated(Fixture):
    def setUp(self):
        super().setUp()
        self.script = self.root / "diagnose.py"
        self.script.write_text(SCRIPT, encoding="utf8")
        self.lib = self.root / "lib" / "package.lock"
        self.lib.parent.mkdir()
        self.lib.write_bytes(b"v1")
        self.other = self.root / "export" / "export.py"
        self.other.parent.mkdir()
        self.other.write_bytes(b"output = 1")
        self.cli("adapt", "--apply")
        self.spec = self.cfg["preflight"]
        inputs = {"scan": ["diagnose.py", "app.py"], "schema": ["diagnose.py", "app.py"]}
        self.spec.update(workers=2, reuse=True, isolated=inputs)
        for name in inputs:
            argv = ["{python}", "-I", "-B", "-S", "diagnose.py"]
            self.spec["adapters"].append(dict(id=name, argv=argv))
            self.spec["areas"][0]["tests"].append(name)
        self.store()

    def setup_change(self):
        self.snapshot()
        self.source.write_bytes(b"state=1")

    def execute(self, *args, fail=False):
        return self.cli("preflight", "--trust", self.key(), *args, fail=fail)

    def test_real_parallel_adapters_reuse_and_full_gate_separation(self):
        self.setup_change()
        with patch.dict(os.environ, LOOM_PRIVATE_TEST="private"):
            first = self.execute()
            self.assertFalse(first["admission"])
            self.assertEqual(first["checks"]["scan"]["passed"], 3)
            self.assertEqual(first["reused"], [])
            self.assertFalse((self.root / "isolated-write").exists())
            with patch.object(gate, "invoke", wraps=gate.invoke) as call:
                warm = self.execute()
                self.assertEqual(warm["reused"], ["scan", "schema"])
                self.assertEqual(warm["checks"], first["checks"])
                self.assertEqual([c.args[0]["id"] for c in call.call_args_list],
                                 ["lint", "save", "dep", "peer"])
                self.cli("seal", fail=True)
                for command in ("test", "qualify"):
                    call.reset_mock()
                    full = self.cli(command, "--trust", self.key())
                    self.assertNotIn("reused", full)
                    self.assertEqual([c.args[0]["id"] for c in call.call_args_list],
                                     ["lint", "save", "dep", "other", "peer"])
            self.cli("seal")
            self.cli("verify")
            self.assertEqual(self.execute()["reused"], [])
            self.cli("verify", fail=True)

    def test_unrelated_edit_reuses_but_dependency_input_and_fallback_run_fresh(self):
        self.setup_change()
        with patch.object(gate, "invoke", return_value=OK):
            self.assertEqual(self.execute()["reused"], [])
            self.other.write_bytes(b"output = 2")
            self.assertEqual(self.execute()["reused"], ["scan", "schema"])
            self.lib.write_bytes(b"v2")
            self.assertEqual(self.execute()["reused"], [])
            self.source.write_bytes(b"state=2")
            self.assertEqual(self.execute()["reused"], [])
            self.assertEqual(self.execute("--reason", "environment")["reused"], [])
            self.doc.write_bytes(b"New contract")
            for _ in range(2):
                result = self.execute()
                self.assertEqual(result["selection"], "unmapped-input")
                self.assertEqual(result["reused"], [])

    def test_failed_adapter_fences_diagnostics_and_preserves_timings(self):
        self.setup_change()
        rendezvous = threading.Barrier(2)
        roots = {}

        def invoke(check, root, packet, **kwargs):
            name = check["id"]
            if name in self.spec["isolated"]:
                roots[name] = root
                rendezvous.wait(timeout=5)
                if name == "scan":
                    return dict(OK, skipped=1)
            return OK

        with patch.object(gate, "invoke", return_value=OK):
            self.execute()
        with patch.object(gate, "invoke", side_effect=invoke):
            self.assertIn("Incomplete or skipped", self.execute("--reason", "environment", fail=True))
        self.assertNotEqual(roots["scan"], roots["schema"])
        self.assertFalse(any(r.exists() for r in roots.values()))
        last = self.cli("timings")["attempts"][-1]
        self.assertEqual(last["status"], "failed")
        by_stage = {s["stage"]: s["status"] for s in last["stages"]}
        self.assertEqual(by_stage["adapter/scan"], "failed")
        self.assertEqual(by_stage["adapter/schema"], "passed")
        self.assertNotIn("adapter/save", by_stage)
        with patch.object(gate, "invoke", return_value=OK):
            self.assertEqual(self.execute()["reused"], [])

    def test_explicit_input_selects_across_areas_and_invalidates_only_its_consumer(self):
        self.spec["isolated"]["schema"].append("export/export.py")
        self.store()
        self.snapshot()
        self.other.write_bytes(b"output = 2")
        self.assertEqual(self.cli("preflight")["selected"], ["lint", "other", "schema"])
        self.source.write_bytes(b"state=1")
        with patch.object(gate, "invoke", return_value=OK):
            self.assertEqual(self.execute()["reused"], [])
            self.other.write_bytes(b"output = 3")
            self.assertEqual(self.execute()["reused"], ["scan"])
            self.assertIn("Review the checkout", self.execute("--level", "strict", fail=True))
            strict = self.cli("plan", "--level", "strict")["candidate"]
            result = self.cli("preflight", "--level", "strict", "--trust", strict)
            self.assertEqual(result["reused"], [])

    def test_cross_area_input_inherits_its_own_dependencies(self):
        self.spec["required"] = []
        self.spec["isolated"]["schema"].append("export/export.py")
        self.spec["areas"][-1]["depends"] = ["contract"]
        self.spec["areas"].append(dict(id="contract", paths=["request.txt"],
                                       tests=["other"], depends=[]))
        self.store()
        self.snapshot()
        self.doc.write_bytes(b"Contract v2")
        self.assertEqual(self.cli("preflight")["selected"], ["lint", "other", "schema"])
        self.source.write_bytes(b"state=1")
        with patch.object(gate, "invoke", return_value=OK):
            self.assertEqual(self.execute()["reused"], [])
            self.doc.write_bytes(b"Contract v3")
            self.assertEqual(self.execute()["reused"], ["scan"])

    def test_corrupt_cache_and_interrupted_history_cannot_supply_results(self):
        import preflight
        import timing
        self.setup_change()
        with patch.object(gate, "invoke", return_value=OK):
            self.execute()
            cache = ws.read(self.root, preflight.RESULTS)
            raw = json.dumps(cache)
            for private in ("app.py", "diagnose.py", str(self.root), "request.txt"):
                self.assertNotIn(private, raw)
            cache["checks"]["scan"][1] = 100
            ws.save(self.root, preflight.RESULTS, cache)
            self.assertEqual(self.execute()["reused"], [])
            p = self.cli("plan")
            timing.Attempt(self.root, p, self.cfg, "preflight", "retry", "0" * 32)
            self.assertEqual(self.execute()["reused"], [])
            ws.replace(self.root, preflight.RESULTS, b"malformed")
            self.assertEqual(self.execute()["reused"], [])
            self.assertEqual(self.execute()["reused"], ["scan", "schema"])

    def test_serial_without_reuse_and_candidate_drift_before_copy(self):
        self.spec.pop("workers")
        self.spec.pop("reuse")
        self.store()
        self.setup_change()
        with patch.object(gate, "invoke", return_value=OK) as call:
            for _ in range(2):
                call.reset_mock()
                self.assertEqual(self.execute()["reused"], [])
                self.assertEqual([c.args[0]["id"] for c in call.call_args_list],
                                 ["lint", "scan", "schema", "save", "dep", "peer"])

        def mutate(*args):
            self.script.write_bytes(b"raise RuntimeError")
            return OK

        with patch.object(gate, "invoke", side_effect=mutate) as call:
            self.assertIn("Changed preflight input", self.execute(fail=True))
            self.assertEqual(call.call_count, 1)

    def test_schema_rejects_unsafe_or_ambiguous_isolation(self):
        import preflight
        files = ws.inventory(self.root)
        ids = {c["id"] for c in self.cfg["checks"]}
        cases = [
            dict(workers=0), dict(workers=True), dict(workers=5), dict(reuse="yes"),
            dict(isolated={}), dict(isolated={"save": ["app.py"]}),
            dict(isolated={"lint": ["check.py"]}), dict(isolated={"scan": ["app.py"]}),
            dict(isolated={"scan": ["diagnose.py", ".loom/project.json"]}),
            dict(isolated={"scan": ["diagnose.py", "../app.py"]}),
            dict(isolated={"scan": ["diagnose.py", "diagnose.py"]}),
            dict(isolated={"scan": ["diagnose.py", "missing"]}),
        ]
        for fields in cases:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                preflight.validate(dict(preflight=dict(self.spec, **fields)), ids, files)
        for argv in (["python", "diagnose.py"], ["{python}", "-c", "pass"],
                     ["{python}", "-I", "-B", "-S", "diagnose.py", "extra"]):
            self.spec["adapters"][-1]["argv"] = argv
            with self.assertRaises(ValueError):
                preflight.validate(self.cfg, ids, files)
