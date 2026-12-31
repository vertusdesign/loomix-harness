"""Run the published mixed-product map against private, synthetic checkouts."""

import contextlib
import io
import json
import os
from pathlib import Path
import re
import shlex
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_preflight
import gate
import lanes
import targets
import test_flow
import workspace as ws


class Targets(test_preflight.Fixture):
    def setUp(self):
        super().setUp()
        example = ws.read(ws.HOME, "examples/targets.json")
        self.cfg.update(example)
        self.store()
        for name in ("release.md", "site/agent.php", "site/plugin.zip", "archive/index.html",
                     "rates/convert.py", "shell/menu.py", "shell/application.zip",
                     "client/extension.zip", "build/version"):
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"v1")
        (self.root / "checks").mkdir()
        for name in ["policy"] + [c["id"] for c in self.cfg["checks"]]:
            (self.root / "checks" / (name + ".py")).write_text(
                "import json, sys\np = json.load(sys.stdin)\n"
                "assert p['id'] == " + repr(name) + "\n"
                "if p['id'] == 'menu': print(json.dumps({'blocked':'environment'}))\n"
                "else: print(json.dumps({'passed':1,'failed':0,'skipped':0}))\n")
        self.cli("adapt", "--apply")

    def edit(self, path="site/agent.php"):
        (self.root / path).write_bytes(b"v2")

    def baseline(self):
        key = self.cli("target", "baseline")["candidate"]
        self.cli("target", "baseline", "--trust", key)

    def snapshot(self):
        self.baseline()
        super().snapshot()

    def target(self, name="plugin"):
        return self.cli("target", "plan", name)

    def check(self, plan, fail=False):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), patch.object(sys, "argv", [
            "loomix", "--root", str(self.root), "target", "check", plan["target"],
            "--trust", plan["candidate"]
        ]):
            self.assertEqual(test_flow.loom.main(), int(fail))
        return json.loads(out.getvalue())

    def test_web_only_with_unavailable_desktop(self):
        self.snapshot()
        self.edit()
        expected = {"browser", "exchange", "permissions", "policy", "package"}
        early = self.cli("preflight")
        self.assertEqual(early["tier"], "critical")
        self.assertEqual(set(early["selected"]), expected)
        self.assertEqual(early["excluded"], ["archive", "binding", "menu"])
        target = self.target()
        self.assertEqual(set(target["selected"]), expected)
        self.assertEqual(target["relevance"]["inputs"]["rates"], ["site", "rates"])
        self.assertEqual(target["manifest"]["site/plugin.zip"], ws.checksum(self.root / "site/plugin.zip"))
        self.assertIn("build/version", target["manifest"])
        self.assertIn("policy/plugin", target["relevance"]["reasons"]["permissions"])
        self.assertNotEqual(target["candidate"], self.key())
        with patch.object(gate, "invoke", wraps=gate.invoke) as launch:
            result = self.check(target)
            self.assertEqual([call.args[0]["id"] for call in launch.call_args_list], target["selected"])
        self.assertEqual(set(result["passed"]), expected)
        self.assertFalse(self.cli("target", "verify", "plugin")["admission"])
        self.cli("target", "verify", "client", fail=True)
        self.assertIn("menu", self.cli("admit", "plan")["fresh"])
        self.cli("seal", fail=True)
        self.cli("verify", fail=True)
        self.cli("qualify", "--trust", target["candidate"], fail=True)
        self.edit("build/version")
        self.cli("target", "verify", "plugin", fail=True)

    def test_shared_input_and_unrelated_integration_work(self):
        self.snapshot()
        self.edit("rates/convert.py")
        self.edit("shell/menu.py")
        self.assertIn("menu", self.cli("preflight")["selected"])
        plan = self.target()
        self.assertEqual(plan["relevance"]["consumers"]["archive"], ["rates", "archive"])
        self.assertIn("archive", plan["selected"])
        self.assertIn("menu", plan["excluded"])
        self.edit("build/version")
        self.assertTrue({"binding", "menu"} <= set(self.target()["selected"]))

    def test_shared_handler_has_two_owners(self):
        self.cfg["preflight"]["areas"][4]["paths"].append("site/agent.php")
        self.store()
        self.snapshot()
        self.edit()
        self.assertIn("menu", self.target()["selected"])

    def test_only_measure_tools_used_by_this_target(self):
        variable = "LOOMIX_TEST_WINDOW_SYSTEM"
        self.cfg["check_inputs"] = {"menu": {"variables": [variable]}}
        self.store()
        with patch.dict(os.environ):
            os.environ.pop(variable, None)
            self.baseline()
            self.edit()
            with patch.object(gate, "invoke", return_value=test_preflight.OK):
                self.assertEqual(self.check(self.target())["status"], "passed")
            self.cli("target", "plan", "desktop", fail=True)
            self.cli("plan", fail=True)

    def test_overlapping_failures_revoke_only_dependent_receipts(self):
        self.snapshot()
        self.edit()
        with patch.object(gate, "invoke", return_value=test_preflight.OK) as launch:
            plugin = self.target()
            self.check(plugin)
            launch.side_effect = lambda c, *args: ({"blocked": "environment"}
                                                   if c["id"] == "menu" else test_preflight.OK)
            self.check(self.target("desktop"), fail=True)
            self.cli("target", "verify", "plugin")
            launch.side_effect = None
            launch.return_value = dict(test_preflight.OK, failed=1)
            self.check(self.target("client"), fail=True)
            self.cli("target", "verify", "plugin", fail=True)
            launch.return_value = test_preflight.OK
            self.check(plugin)
            launch.return_value = dict(test_preflight.OK, failed=1)
            self.cli("preflight", "--trust", self.key(), fail=True)
            self.cli("target", "verify", "plugin", fail=True)
            (self.root / targets.FAILURES).unlink()
            self.cli("target", "verify", "plugin", fail=True)
            launch.return_value = test_preflight.OK
            self.check(self.target("client"))
            self.cli("target", "verify", "plugin", fail=True)

    def test_target_failure_after_full_seal_revokes_project_evidence(self):
        self.snapshot()
        self.edit()
        p = self.cli("plan")
        test_preflight.freeze(self.cli, p)
        with patch.object(gate, "invoke", return_value=test_preflight.OK) as launch:
            self.cli("qualify", "--trust", p["candidate"])
            self.cli("review", "--candidate", p["candidate"], "--reviewer", "final",
                     "--finding", "Checked the unrelated desktop case")
            self.cli("seal")
            self.cli("verify")
            launch.return_value = dict(test_preflight.OK, failed=1)
            self.check(self.target(), fail=True)
            self.assertIn("Target check", self.cli("verify", fail=True))
            (self.root / targets.FAILURES).unlink()
            self.assertIn("Missing target history", self.cli("verify", fail=True))

    def test_unrelated_preflight_failure_and_shared_readiness_failure(self):
        self.snapshot()
        self.edit("shell/menu.py")
        p = self.cli("plan")
        with patch.object(gate, "invoke", return_value=test_preflight.OK) as launch:
            self.check(self.target())
            launch.side_effect = lambda c, *args: ({"blocked": "environment"}
                                                   if c["id"] == "menu" else test_preflight.OK)
            error = self.cli("preflight", "--trust", p["candidate"], fail=True)
            self.assertIn("environment unavailable: menu", error)
            self.cli("target", "verify", "plugin")
            test_preflight.freeze(self.cli, p)
            launch.side_effect = None
            launch.return_value = dict(test_preflight.OK, failed=1)
            self.cli("admit", "ready", "--trust", p["candidate"], fail=True)
            self.cli("target", "verify", "plugin", fail=True)

    def test_tampered_counts_drift_and_wrong_artifact(self):
        self.snapshot()
        self.edit()
        with patch.object(gate, "invoke", return_value=test_preflight.OK) as launch:
            self.check(self.target())
            path = targets.receipt("plugin")
            row = ws.read(self.root, path)["record"]
            row["passed"]["browser"]["skipped"] = 1
            ws.save(self.root, path, dict(record=row, digest=ws.digest(row)))
            self.cli("target", "verify", "plugin", fail=True)
            launch.side_effect = lambda *args: self.edit("site/plugin.zip") or test_preflight.OK
            self.assertEqual(self.check(self.target(), fail=True)["failed"], ["policy"])
            self.cli("target", "verify", "plugin", fail=True)
        self.cfg["targets"]["plugin"]["artifacts"] = ["shell/application.zip"]
        self.store()
        self.assertIn("map target artifact shell/application.zip", self.target()["missing"])

    def test_desktop_environment_blocks_only_the_affected_target(self):
        self.snapshot()
        self.edit("shell/menu.py")
        self.assertEqual(self.cli("preflight")["selected"], ["menu", "package", "policy"])
        desktop = self.target("desktop")
        self.assertEqual(self.check(desktop, fail=True)["blocked"], ["menu"])
        self.cli("target", "verify", "desktop", fail=True)
        client = self.target("client")
        self.assertEqual(set(client["selected"]), {"policy", "binding", "package"})
        self.assertEqual(self.check(client)["status"], "passed")
        self.cli("target", "check", "desktop", "--trust", client["candidate"], fail=True)

    def test_failure_or_skip_revokes_exact_receipt_and_stops(self):
        self.snapshot()
        self.edit()
        plan = self.target()
        with patch.object(gate, "invoke", return_value=test_preflight.OK) as launch:
            self.check(plan)
            for failed in ("permissions", "package", "browser"):
                def result(c, *args, **kwargs):
                    if c["id"] == failed:
                        return dict(test_preflight.OK, skipped=1)
                    return test_preflight.OK
                launch.side_effect = result
                row = self.check(plan, fail=True)
                self.assertEqual(row["failed"], [failed])
                self.assertNotIn(failed, row["passed"])
                self.assertEqual(row["not_run"], plan["selected"][plan["selected"].index(failed)+1:])
                self.cli("target", "verify", "plugin", fail=True)

    def test_unknown_required_and_release_widen_with_reasons(self):
        self.assertEqual(self.target()["relevance"]["fallback"], "no-baseline")
        self.snapshot()
        self.edit()
        self.assertIn("menu", self.cli("preflight", "--level", "release")["selected"])
        self.edit("app.py")
        plan = self.target()
        self.assertEqual(plan["relevance"]["unmapped"], ["app.py"])
        self.assertEqual(plan["relevance"]["fallback"], "unmapped-input")
        self.assertIn("menu", plan["selected"])
        self.edit("release.md")
        self.assertEqual(self.target()["relevance"]["fallback"], "required-input")
        self.assertIn("Keep all checks", self.target()["relevance"]["advice"])
        self.snapshot()
        self.edit("site/new.php")
        # The map covers this path. Adapting the inventory changes nothing about the result.
        self.assertEqual(self.target()["relevance"]["additions"], ["site/new.php"])
        self.cli("adapt", "--apply")
        self.assertEqual(self.target()["relevance"]["additions"], ["site/new.php"])
        self.assertIn("menu", self.target()["excluded"])
        self.assertIn("menu", self.cli("preflight")["selected"])
        self.edit("unknown.py")
        self.assertEqual(self.target()["relevance"]["fallback"], "inventory-change")
        self.cli("adapt", "--apply")
        self.assertEqual(self.target()["relevance"]["fallback"], "inventory-change")

    def test_map_judges_new_and_removed_files_like_edits(self):
        self.snapshot()
        self.edit()
        narrow = self.target()["selected"]
        # Rename inside the product and add a file to a product that shares nothing with it.
        (self.root / "site/agent.php").rename(self.root / "site/handler.php")
        self.edit("shell/window.py")
        plan = self.target()
        self.assertIsNone(plan["relevance"]["fallback"])
        self.assertEqual(plan["relevance"]["additions"], ["shell/window.py", "site/handler.php"])
        self.assertEqual(plan["relevance"]["removals"], ["site/agent.php"])
        self.assertEqual(plan["selected"], narrow)
        self.assertIn("menu", self.target("desktop")["selected"])
        # The whole project still sees every new file.
        self.assertIn("menu", self.cli("preflight")["selected"])
        self.cli("adapt", "--apply")
        self.assertEqual(self.target()["selected"], narrow)
        # A removed shared input reaches its other consumers.
        self.assertNotIn("archive", narrow)
        self.edit("rates/table.py")
        self.assertIn("archive", self.target()["selected"])
        (self.root / "rates/table.py").unlink()
        self.assertNotIn("archive", self.target()["selected"])
        (self.root / "rates/convert.py").unlink()
        plan = self.target()
        self.assertEqual(plan["relevance"]["consumers"]["archive"], ["rates", "archive"])
        self.assertIn("archive", plan["selected"])
        self.assertNotIn("menu", plan["selected"])

    def test_paths_without_a_reviewed_effect_still_widen(self):
        self.edit("notes.txt")
        self.cli("adapt", "--apply")
        self.snapshot()
        self.edit()
        self.assertNotIn("menu", self.target()["selected"])
        (self.root / "notes.txt").unlink()
        plan = self.target()
        self.assertEqual(plan["relevance"]["fallback"], "inventory-change")
        self.assertEqual(plan["relevance"]["unmapped"], ["notes.txt"])
        self.assertIn("preflight.areas", plan["relevance"]["advice"])
        self.assertIn("menu", plan["selected"])
        self.edit("notes.txt")
        self.assertNotIn("menu", self.target()["selected"])
        # A wide pattern must not cover the settings of hosts and tools.
        self.cfg["preflight"]["areas"][0]["paths"].append("*.yml")
        self.store()
        self.snapshot()
        self.edit(".ci.yml")
        self.assertEqual(self.target()["relevance"]["fallback"], "inventory-change")
        self.assertIn("hidden path", self.target()["relevance"]["advice"])
        (self.root / ".ci.yml").unlink()
        (self.root / "site/plugin.zip").unlink()
        plan = self.target()
        self.assertIn("build target artifact site/plugin.zip", plan["missing"])
        self.assertIn("build target artifact site/plugin.zip",
                      self.cli("target", "check", "plugin", "--trust", plan["candidate"], fail=True))

    def test_advice_leads_back_to_a_narrow_plan(self):
        self.edit()
        plan = self.target()
        self.assertIn("No target baseline in this folder", plan["relevance"]["advice"])
        with patch.object(gate, "invoke", side_effect=lambda c, *args: (
                {"blocked": "environment"} if c["id"] == "menu" else test_preflight.OK)):
            error = self.check(plan, fail=True)["error"]
            self.assertIn("own map does not select this check", error)
            self.assertIn("fallback/no-baseline", error)
            own = self.check(self.target("desktop"), fail=True)["error"]
            self.assertEqual(own, "Required environment unavailable: menu")
        # Follow the advice: edits aside, baseline, edits back.
        (self.root / "site/agent.php").write_bytes(b"v1")
        self.baseline()
        self.edit()
        plan = self.target()
        self.assertNotIn("advice", plan["relevance"])
        self.assertNotIn("menu", plan["selected"])
        path = self.root / targets.preflight.TARGET_BASE
        saved = path.read_bytes()
        for key, text in (("checkout", "another folder"), ("engine", "Loomix was updated"),
                          ("files", "damaged")):
            data = json.loads(saved)
            data[key] = {} if key == "files" else "0" * 64
            path.write_text(json.dumps(data))
            row = self.target()["relevance"]
            self.assertEqual(row["fallback"], "no-baseline")
            self.assertIn(text, row["advice"])
        path.write_bytes(saved)
        self.cfg["goal"] = "Another goal"
        self.store()
        row = self.target()["relevance"]
        self.assertEqual(row["fallback"], "no-baseline")
        self.assertIn(".loom/project.json changed", row["advice"])

    def test_a_refreshed_lock_is_no_edit(self):
        self.edit("site/new.php")
        self.baseline()
        self.edit()
        narrow = self.target()["selected"]
        self.assertNotIn("menu", narrow)
        self.cli("adapt", "--apply")
        plan = self.target()
        self.assertIsNone(plan["relevance"]["fallback"])
        self.assertEqual(plan["selected"], narrow)
        (self.root / "site/agent.php").write_bytes(b"v1")
        self.assertEqual(self.target()["relevance"]["unmapped"], [])

    def test_the_advised_stash_keeps_the_project_file(self):
        for args in (("init", "-q"), ("config", "user.email", "a@example.invalid"), ("config", "user.name", "A"),
                     ("add", "-A"), ("commit", "-qm", "start")):
            lanes.git(self.root, *args)
        self.baseline()
        self.edit()
        self.edit("site/new.php")
        self.cfg["goal"] = "Another goal"
        self.store()
        self.cli("adapt", "--apply")
        advice = self.target()["relevance"]["advice"]
        lanes.git(self.root, *shlex.split(re.search(r"git (stash .*?), or", advice)[1]))
        self.assertEqual((self.root / "site/agent.php").read_bytes(), b"v1")
        self.baseline()
        lanes.git(self.root, "stash", "pop", "-q")
        plan = self.target()
        self.assertNotIn("advice", plan["relevance"])
        self.assertEqual(plan["relevance"]["additions"], ["site/new.php"])
        self.assertNotIn("menu", plan["selected"])

    def test_a_model_without_its_environment_is_blocked_too(self):
        self.cfg["models"].append(dict(id="path", argv=["{python}", "checks/policy.py"], graph=dict(
            name="path", initial="a", states=["a", "b"], terminal=["b"], edges=[["a", "go", "b", False]])))
        self.cfg["preflight"]["areas"][0]["tests"].append("path")
        self.store()
        self.snapshot()
        self.edit()
        p = self.cli("plan")
        test_preflight.freeze(self.cli, p)
        with patch.object(gate, "invoke", return_value=test_preflight.OK) as launch:
            launch.side_effect = lambda c, *args: ({"blocked": "environment"}
                                                   if c["id"] == "path" else test_preflight.OK)
            self.assertIn("Required environment unavailable: path",
                          self.cli("qualify", "--trust", p["candidate"], fail=True))
        self.assertEqual(targets.failures(self.root).keys(), {"@generation"})

    def test_unavailable_environment_keeps_the_full_pass(self):
        self.snapshot()
        self.edit()
        p = self.cli("plan")
        test_preflight.freeze(self.cli, p)
        with patch.object(gate, "invoke", return_value=test_preflight.OK) as launch:
            self.cli("qualify", "--trust", p["candidate"])
            self.cli("review", "--candidate", p["candidate"], "--reviewer", "final",
                     "--finding", "Checked the desktop menu")
            self.cli("seal")
            self.check(self.target("client"))
            launch.side_effect = lambda c, *args: ({"blocked": "environment"}
                                                   if c["id"] == "menu" else test_preflight.OK)
            self.check(self.target("desktop"), fail=True)
            self.cli("verify")
            self.assertIn("did not pass", self.cli("target", "verify", "desktop", fail=True))
            self.cli("target", "verify", "client")
            # A real failure of the same check still counts against the older pass.
            launch.side_effect = lambda c, *args: dict(test_preflight.OK, failed=int(c["id"] == "menu"))
            row = self.check(self.target("desktop"), fail=True)
            self.assertIn("passed 1, failed 1, skipped 0", row["error"])
            launch.side_effect = lambda c, *args: dict(test_preflight.OK, failed=int(c["id"] == "policy"))
            self.check(self.target(), fail=True)
            self.assertIn("in a later run", self.cli("target", "verify", "client", fail=True))
            self.assertIn("Target check failed", self.cli("verify", fail=True))

    def test_refusals_name_the_target_field_and_file(self):
        self.assertIn("client, desktop, plugin", self.cli("target", "plan", "plugn", fail=True))
        self.assertIn("Run target check plugin", self.cli("target", "verify", "plugin", fail=True))
        self.assertIn("Leave out the name", self.cli("target", "baseline", "plugin", fail=True))
        self.snapshot()
        self.edit()
        self.age()
        with patch.object(gate, "invoke", side_effect=lambda *args: self.edit("site/log.txt") or test_preflight.OK):
            self.assertEqual(self.check(self.target(), fail=True)["error"],
                             "Target changed during check. Written meanwhile: site/log.txt")
        good = json.dumps(self.cfg["targets"]["plugin"])
        for change, text in ((dict(areas=["sit"]), "Not in preflight.areas: sit"),
                             (dict(profiles=["webb"]), "Not in the profile catalog: webb"),
                             (dict(required=["pkg"]), "Not in checks and models: pkg"),
                             (dict(artifacts=[]), "List artifacts"), (dict(owner=" "), "Fill in owner"),
                             (dict(note="x"), "Give exactly areas, artifacts, owner")):
            self.cfg["targets"]["plugin"] = dict(json.loads(good), **change)
            self.store()
            error = self.cli("target", "plan", "plugin", fail=True)
            self.assertIn(text, error)
            self.assertIn("target plugin of .loom/project.json", error)
        for path, text in (("site", "name the files in target artifact site or pack it. It is a folder"),
                           ("./site/plugin.zip", "path from the project root like dist/app.zip instead of target artifact ./site/plugin.zip"),
                           ("../plugin.zip", "path from the project root like dist/app.zip instead of target artifact ../plugin.zip")):
            self.cfg["targets"]["plugin"] = dict(json.loads(good), artifacts=[path])
            self.store()
            self.assertIn(text, self.target()["missing"])
        if os.name != "nt":  # A name that exists can be used.
            (self.root / "site/plugin:2.zip").write_bytes(b"2")
            self.cfg["targets"]["plugin"] = dict(json.loads(good), artifacts=["site/plugin:2.zip"])
            self.store()
            self.assertEqual(self.target()["missing"], [])
        del self.cfg["targets"]
        self.store()
        self.assertIn("references/targets.md", self.cli("target", "plan", "plugin", fail=True))

    def test_plan_answers_while_another_command_runs(self):
        self.snapshot()
        self.edit()
        expected = self.target()
        import loom
        with loom.lease(self.root):
            self.assertEqual(self.target(), dict(expected, busy=True))
            self.assertIn("busy. Retry after the active check. For now: Name a target",
                          self.cli("target", "plan", "plugn", fail=True))
            self.assertIn("busy", self.cli("target", "check", "plugin", "--trust", expected["candidate"], fail=True))

    def test_target_baseline_is_separate_from_early_iterations(self):
        key = self.cli("target", "baseline")["candidate"]
        self.edit()
        self.cli("target", "baseline", "--trust", key, fail=True)
        super().snapshot()
        self.assertEqual(self.target()["relevance"]["fallback"], "no-baseline")
        self.baseline()
        self.edit("rates/convert.py")
        super().snapshot()
        self.assertIn("archive", self.target()["selected"])

    def test_merged_builder_still_affects_the_first_target_baseline(self):
        def git(*args):
            lanes.git(self.root, "-c", "user.name=Fixture", "-c", "user.email=f@example.invalid", *args)

        git("init", "-q", "-b", "main")
        git("config", "core.autocrlf", "false")
        git("add", ".")
        git("commit", "-qm", "baseline")
        git("switch", "-qc", "feature")
        task = test_flow.Work.setup_task(self, begin=False)
        task["requirements"][0]["check"] = "package"
        task["packages"][0]["paths"] = ["site/agent.php"]
        ws.save(self.root, test_flow.flow.TASK, task)
        self.cli("e1")
        self.cli("w1")
        self.edit()
        initial = self.target()
        self.assertIn("menu", initial["excluded"])
        git("switch", "-q", "main")
        self.edit("build/version")
        git("commit", "-qm", "builder", "--", "build/version")
        git("switch", "-q", "feature")
        git("merge", "-q", "--no-edit", "main")
        self.cli("w1", "--base", "main")
        self.assertEqual(self.cli("plan")["task"]["changed"], ["site/agent.php"])
        plan = self.target()
        self.assertEqual(plan["relevance"]["baseline"], initial["relevance"]["baseline"])
        self.assertEqual(plan["relevance"]["direct"], ["build", "site"])
        self.assertTrue({"menu", "binding"} <= set(plan["selected"]))

    def test_managed_requirement_and_original_policy_survive_replanning(self):
        task = test_flow.Work.setup_task(self, begin=False)
        task["requirements"][0]["check"] = "binding"
        task["packages"][0]["paths"] = ["site/agent.php", "app.py"]
        ws.save(self.root, test_flow.flow.TASK, task)
        self.cli("e1")
        self.cli("w1")
        self.assertIn("first E1", self.cli("target", "baseline", fail=True))
        app = (self.root / "app.py").read_bytes()
        self.edit()
        plan = self.target()
        self.assertEqual(plan["relevance"]["reasons"]["binding"], ["requirement"])
        self.assertIn("menu", plan["excluded"])
        self.edit("app.py")
        advice = self.target()["relevance"]["advice"]
        self.assertIn("The next task can then use it", advice)
        self.assertNotIn("target baseline", advice)
        (self.root / "app.py").write_bytes(app)
        self.cfg["targets"]["plugin"]["owner"] = "Revised ownership"
        self.store()
        self.cli("e1")
        self.cli("w1")
        row = self.target()["relevance"]
        self.assertEqual(row["fallback"], "no-baseline")
        self.assertIn("first E1 of this task", row["advice"])

    def test_invalid_policy_and_missing_target_coverage(self):
        self.cfg["preflight"]["selection"] = "weak"
        self.store()
        self.cli("plan", fail=True)
        self.cfg["preflight"]["selection"] = "impact"
        self.cfg["targets"]["plugin"]["areas"] = ["typo"]
        self.store()
        self.cli("plan", fail=True)
        self.cfg["targets"]["plugin"]["areas"] = ["site"]
        self.cfg["checks"][0]["covers"].remove("recovery")
        self.cfg["checks"][-1]["covers"].append("recovery")
        self.store()
        self.assertIn("recovery", self.target()["missing"])
        self.snapshot()
        self.edit()
        plan = self.target()
        self.assertIn("recovery", plan["missing"])
        with patch.object(gate, "invoke") as launch:
            self.cli("target", "check", "plugin", "--trust", plan["candidate"], fail=True)
            launch.assert_not_called()
