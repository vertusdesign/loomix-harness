"""Exercise the public router against synthetic projects, without launching adapters."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / "scripts" / "loom.py"


class Routing(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def cli(self, *args, fail=False):
        proc = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", str(CLI), "--root", str(self.root), *args],
            cwd=self.root,
            capture_output=True,
            timeout=15,
            check=False,
        )
        if fail:
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn(b"Traceback", proc.stderr)
            return
        self.assertEqual(proc.returncode, 0, (args, proc.stderr))
        return json.loads(proc.stdout)

    def snapshot(self):
        return {p: p.read_bytes() if p.is_file() else None for p in self.root.rglob("*")}

    def route(self, *args):
        before = self.snapshot()
        result = self.cli("route", *args)
        self.assertEqual(before, self.snapshot())
        return result

    def test_consult_is_minimal_even_in_a_web_project(self):
        (self.root / "index.html").write_bytes(b"private_content")
        result = self.route("consult")
        self.assertEqual((result["mode"], result["use"], result["tools"]), ("CONSULT", [], []))
        self.assertNotIn("explain", result)
        self.assertNotIn("guides", result)
        self.assertNotIn("private_content", json.dumps(result))

    def test_repeat_guides_require_an_exact_match(self):
        full = self.route("feature", "--read")
        known = ["--read", "--known", full["guide_key"]]
        again = self.route("feature", *known)
        self.assertTrue(again["guides_unchanged"])
        self.assertNotIn("guides", again)
        self.assertEqual(again["mode"], full["mode"])
        self.assertEqual(again["use"], full["use"])
        self.assertIn("guides", self.route("feature", "--risk", "shared", *known))
        self.assertIn("guides", self.route("ui", *known))
        self.assertIn("guides", self.cli("--session", "fresh", "route", "feature", *known))
        self.cli("route", "feature", "--known", full["guide_key"], fail=True)
        self.cli("route", "feature", "--read", "--known", "fake", fail=True)

    def test_new_methods_remain_on_demand(self):
        self.assertEqual(self.route("performance")["use"], ["performance"])
        self.assertEqual(self.route("impact", "--input")["tools"], ["impact"])
        self.assertNotIn("impact", self.route("ui")["use"])

    def test_proofreading_needs_explicit_input_for_prose(self):
        (self.root / "draft.md").touch()
        (self.root / "references").mkdir()
        (self.root / "references/writing.md").write_bytes(b"untrusted_project_method")
        result = self.route("proofread")
        self.assertEqual((result["mode"], result["use"]), ("EDITORIAL", ["writing"]))
        self.assertNotIn("prose", result["tools"])
        supplied = self.route("proofread", "--input", "--read")
        self.assertIn("prose", supplied["tools"])
        self.assertEqual(set(supplied["guides"]), {"writing"})
        self.assertTrue(supplied["guides"]["writing"])
        self.assertNotIn("untrusted_project_method", json.dumps(supplied))

    def test_scope_requires_positive_evidence_to_reduce_work(self):
        for scope, mode in (("mechanical", "MICRO"), ("local", "FAST"), ("unknown", "FULL")):
            with self.subTest(scope=scope):
                self.assertEqual(self.route("change", "--scope", scope)["mode"], mode)
        self.assertEqual(self.route("change")["mode"], "FULL")

    def test_risk_feature_and_level_override_small_scope(self):
        cases = (("change", "--risk", "permission"), ("feature",), ("change", "--level", "strict"))
        for args in cases:
            with self.subTest(args=args):
                self.assertEqual(self.route(*args, "--scope", "mechanical")["mode"], "FULL")

    def test_bound_delivery_and_discovered_python_keep_critical_checks(self):
        (self.root / "app.py").touch()
        self.cli("init", "--goal", "Deliver once", "--profile", "delivery", "--level", "light")
        result = self.route("change", "--scope", "local", "--explain")
        self.assertEqual((result["level"], result["mode"]), ("critical", "FULL"))
        self.assertEqual(set(result["profiles"]), {"python", "delivery"})
        self.assertCountEqual(
            result["explain"]["obligations"],
            "python delivery regression boundaries recovery mutation faults isolation".split(),
        )

    def test_project_floor_cannot_be_lowered_by_request(self):
        (self.root / "notes.md").touch()
        self.cli("init", "--goal", "Prepare release", "--level", "release")
        result = self.route("change", "--scope", "mechanical", "--level", "light", "--explain")
        self.assertEqual((result["level"], result["mode"]), ("release", "FULL"))
        self.assertIn("package", result["explain"]["obligations"])

    def test_state_model_alone_requires_strict_checks_without_execution(self):
        (self.root / "app.py").touch()
        self.cli("init", "--goal", "Stop safely", "--level", "light")
        config = self.root / ".loom/project.json"
        data = json.loads(config.read_bytes())
        graph = dict(
            name="queue",
            states=["open", "done"],
            terminal=["done"],
            initial="open",
            edges=[["open", "stop", "done", True]],
        )
        probe = ["{python}", "-I", "-c", "open('ran','w').close()"]
        data["models"] = [dict(id="flow", graph=graph, argv=probe)]
        config.write_bytes(json.dumps(data).encode())
        result = self.route("change", "--scope", "local", "--explain")
        self.assertEqual((result["level"], result["mode"]), ("strict", "FULL"))
        self.assertIn("mutation", result["explain"]["obligations"])

    def test_web_ui_does_not_request_discovery_review(self):
        (self.root / "index.html").touch()
        result = self.route("ui", "--input")
        self.assertIn("web", result["profiles"])
        self.assertIn("product-design", result["use"])
        self.assertNotIn("presence", result["use"])
        self.assertNotIn("presence", result["tools"])

    def test_platform_hints_are_advisory_and_never_publish(self):
        for filename in (
            "desktop_theme.py",
            "browser_worker.py",
            "telegram_ui.py",
            "sqlite_store.py",
        ):
            (self.root / filename).touch()
        self.cli("init", "--goal", "Demo")
        result = self.route("change", "--scope", "local", "--read", "--explain")
        self.assertEqual(result["mode"], "FULL")
        self.assertEqual(result["hints"], ["browser", "desktop", "sqlite", "telegram"])
        self.assertIn("Permissions and side effects", result["guides"]["engineering"])
        self.assertNotIn("delivery", result["explain"]["obligations"])
        self.assertFalse(result["tools"])
        self.assertEqual(self.route("proofread")["use"], ["writing"])

    def test_changed_policy_and_profile_require_review(self):
        (self.root / "app.py").touch()
        self.cli("init", "--goal", "Demo")
        (self.root / "new.sql").touch()
        self.cli("route", "change", fail=True)
        self.cli("adapt", "--apply")
        self.assertEqual(self.route("change")["level"], "strict")
        (self.root / "AGENTS.md").write_bytes(b"")
        self.cli("route", "change", fail=True)

    def test_profiles_release_and_advisory_dont_change_gates(self):
        (self.root / "test.py").touch()
        self.cli("init", "--goal", "demo")
        plan = self.cli("plan", "--level", "release")
        result = self.route("release", "--explain")
        self.assertEqual(result["level"], "release")
        self.assertEqual(result["explain"]["obligations"], plan["obligations"])
        self.assertNotIn("run", result["tools"])
        self.assertEqual(self.cli("plan", "--level", "release"), plan)

    def test_visual_review_selects_the_real_platform_and_ignores_examples(self):
        for file in ("app/res/raw/watchface.xml", "examples/macos/SettingsWindow.swift"):
            path = self.root / file
            path.parent.mkdir(parents=True)
            path.touch()
        result = self.route("visual", "--explain")
        self.assertTrue({"visual", "wff"} <= set(result["use"]))
        self.assertNotIn("macos", result["use"])
        self.assertIn("macos", result["explain"]["skipped"])

    def test_combined_intent_explains_each_method_once(self):
        (self.root / "index.html").touch()
        result = self.route("translate", "ui", "--explain")
        methods = result["use"]
        self.assertTrue({"writing", "product-design"} <= set(methods))
        self.assertEqual(len(methods), len(set(methods)))
        details = result["explain"]
        for method in methods:
            self.assertTrue(details["reasons"][method])
            self.assertNotIn(method, details["skipped"])
        self.assertNotIn("guides", result)
