"""End-to-end evidence freshness and composition with read-only guides."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_flow
import test_lite
import admission
import check_inputs
import gate
import workspace as ws


class Inputs(unittest.TestCase):
    def fixture(self, cls=test_flow.Work):
        task = cls()
        self.addCleanup(task.doCleanups)
        task.setUp()
        return task

    def test_sdk_change_breaks_qualification_and_verify(self):
        t = self.fixture()
        with patch.dict(os.environ, SDKROOT="private-fixture-A"):
            t.source.write_bytes(b"import os\nstate=int(os.environ['SDKROOT']=='private-fixture-A')")
            p = t.cli("plan")
            self.assertNotIn("private-fixture", json.dumps(p))
            t.cli("qualify", "--trust", p["candidate"])
            t.cli("seal")
            os.environ["IRRELEVANT_NOISE"] = "changed"
            t.cli("verify")
            os.environ["SDKROOT"] = "private-fixture-B"
            t.cli("verify", fail=True)
            new = t.cli("plan")
            self.assertNotEqual(new["candidate"], p["candidate"])
            self.assertIn("Incomplete", t.cli("qualify", "--trust", new["candidate"], fail=True))

    def test_changes_during_allocation_stop_execution(self):
        t = self.fixture()
        t.source.write_bytes(b"state=1")
        cfg = ws.config(t.root)
        cfg["resources"] = {}
        ws.save(t.root, ws.CONFIG, cfg)

        @contextmanager
        def changed(*a, **kw):
            os.environ["SDKROOT"] = "B"
            yield dict(workers=1, wait_seconds=0)
        with patch.dict(os.environ, SDKROOT="A"), patch("resources.slots", changed), patch.object(gate, "invoke") as run:
            p = t.cli("plan")
            with self.assertRaisesRegex(ValueError, "changed while waiting"):
                with admission.slots(t.root, p, cfg, ["save"]):
                    run()
            run.assert_not_called()

    def test_restored_checkout_after_resource_lease_cannot_qualify(self):
        t = self.fixture()
        cfg = ws.config(t.root)
        cfg["resources"] = {}
        ws.save(t.root, ws.CONFIG, cfg)

        @contextmanager
        def swap(*a, **kw):
            t.source.write_bytes(b"state=1")
            try:
                yield dict(workers=1, wait_seconds=0)
            finally:
                t.source.write_bytes(b"state=0")
        with patch("resources.slots", swap), patch.object(gate, "invoke", wraps=gate.invoke) as run:
            message = t.cli("qualify", "--trust", t.cli("plan")["candidate"], fail=True)
            self.assertIn("changed while waiting", message)
            run.assert_not_called()
        t.cli("seal", fail=True)
        t.cli("verify", fail=True)

    def test_same_id_lite_and_preflight_use_their_actual_runners(self):
        t = self.fixture(test_lite.Local)
        cfg = ws.config(t.root)
        cfg["preflight"] = dict(always=["build"], required=[], areas=[],
            adapters=[dict(id="build", argv=["{python}", "-I", "scripts/check.py"])])
        cfg["lite"]["checks"]["build"][0] = Path(sys.executable).name
        ws.save(t.root, ws.CONFIG, cfg)
        t.rebase()
        t.ui.write_bytes(b'Text("New title")')
        with patch.dict(os.environ, PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"]):
            p = t.cli("lite")
            t.run_local(p)
            before = t.cli("plan")["inputs"]
            replacement = t.root.parent / Path(sys.executable).name
            replacement.write_bytes(b"changed runner")
            replacement.chmod(0o700)
            os.environ["PATH"] = str(t.root.parent) + os.pathsep + os.environ["PATH"]
            self.assertEqual(t.cli("plan")["inputs"], before)
            self.assertEqual(t.cli("lite", "--gate", code=1)["status"], "missing")

    def test_declared_inputs_only_affect_dependent_keys(self):
        t = self.fixture()
        cfg = ws.config(t.root)
        cfg["checks"].append(dict(id="control", argv=["{python}", "check.py"], covers=[]))
        cfg["check_inputs"] = {"save": dict(variables=["BUILD_FLAVOR"], files=["request.txt"])}
        ws.save(t.root, ws.CONFIG, cfg)
        with patch.dict(os.environ, BUILD_FLAVOR="internal-only"):
            p = t.cli("plan")
            self.assertNotIn("internal-only", json.dumps(p))
            t.doc.write_bytes(b"revised lock")
            new = t.cli("plan")["inputs"]
            os.environ["BUILD_FLAVOR"] = "two"
            third = t.cli("plan")["inputs"]
            for a, b in ((p["inputs"], new), (new, third)):
                self.assertEqual(a["control"], b["control"])
                self.assertNotEqual(a["save"], b["save"])
            del os.environ["BUILD_FLAVOR"]
            t.cli("plan", fail=True)
        for spec in ({"tools": ["missing_rc5_tool"]}, {"variables": ["API_TOKEN"]},
                     {"files": ["../outside"]}, {"files": ["missing.lock"]}, {"other": []}):
            cfg["check_inputs"]["save"] = spec
            ws.save(t.root, ws.CONFIG, cfg)
            t.cli("plan", fail=True)

    def test_isolated_inputs_cannot_be_inherited_across_changed_targets(self):
        import test_evidence45
        t = self.fixture(test_evidence45.Project)
        t.cfg["check_inputs"] = {"reader": {"variables": ["READER_TARGET"]}}
        t.store()
        with patch.dict(os.environ, SDKROOT="A", READER_TARGET="nightly"):
            t.run_and_verify()
            t.change()
            os.environ["READER_TARGET"] = "stable"
            run = t.run_and_verify("requirement")
            self.assertEqual(run["fresh"], ["native", "reader", "render"])
            t.theme.write_bytes(b'{"font":"C"}')
            os.environ["SDKROOT"] = "B"
            self.assertEqual(len(t.run_and_verify("requirement")["fresh"]), 6)

    def test_runner_substitution_and_required_tool_absence(self):
        t = self.fixture()
        cfg = ws.config(t.root)
        folder = t.root / "host"
        folder.mkdir()
        exe = folder / ("probe.exe" if os.name == "nt" else "probe")
        exe.write_bytes(b"first")
        exe.chmod(0o700)
        cfg["checks"][0]["argv"][0] = "probe"
        with patch.dict(os.environ, PATH=str(folder)):
            self.assertEqual(check_inputs.launcher(t.root, "probe"), str(exe))
            first = check_inputs.measure(t.root, cfg)
            exe.write_bytes(b"other")
            self.assertNotEqual(first, check_inputs.measure(t.root, cfg))
            cfg["check_inputs"] = {"save": dict(tools=["probe"])}
            check_inputs.measure(t.root, cfg)
            exe.unlink()
            with self.assertRaises(ValueError):
                check_inputs.measure(t.root, cfg)
            with self.assertRaises(ValueError):
                check_inputs.launcher(t.root, "probe")

    def test_lite_sdk_noise_and_fresh_trust(self):
        t = self.fixture(test_lite.Local)
        t.ui.write_bytes(b'Text("New title")')
        # A false SDKROOT breaks the git shim on macOS and opens a system installer dialog.
        with patch.dict(os.environ, ANDROID_HOME="A"):
            plan = t.cli("lite")
            t.run_local(plan)
            os.environ["IRRELEVANT_NOISE"] = "B"
            self.assertEqual(t.cli("lite", "--gate")["status"], "passed")
            os.environ["ANDROID_HOME"] = "B"
            self.assertEqual(t.cli("lite", "--gate", code=1)["status"], "missing")
            t.run_local(plan, code=2)

    def test_ui_observations_keep_guides_and_protected_routes(self):
        t = self.fixture(test_lite.Local)
        t.ui.write_bytes(b'Text("New title")')
        for extra in ("render-audit", "ui-stress"):
            route = t.cli("route", "ui", extra, "--with-plan", "--read")
            self.assertIn(extra, route["guides"])
            self.assertEqual(route["mode"], "LITE")
            self.assertEqual(route["plan"]["level"], "strict")
            for risk in (("release",), ("--risk", "permission"), ("--level", "critical")):
                self.assertEqual(t.cli("route", "ui", extra, *risk)["mode"], "FULL")
        t.file("Sources/App/UI/Welcome.swift", 'Text("Welcome")')
        result = t.cli("route", "ui", "ui-stress", "render-audit", "--with-plan")
        self.assertEqual(result["plan"]["level"], "strict")
        self.assertEqual(result["mode"], "LITE")
        t.ui.write_bytes(b"FileManager.default.trashItem(at: url, resultingItemURL: nil)")
        self.assertEqual(t.cli("route", "ui", "ui-stress")["mode"], "FULL")
