"""Measure real adapter launches and retained obligations in an isolated critical project."""

from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_preflight
import test_delivery
import test_flow
import flow
from freeze_fixture import freeze
import gate
import workspace as ws
import partitions

CHECK = """import json,sys
from pathlib import Path
name=json.load(sys.stdin)["id"]
inputs={"render":["theme.json"],"storage":["app.py"],"reader":["app.py","page.txt"],
        "help":["help.txt"],"schema":["migration.py"]}[name]
actual=sorted(p.as_posix() for p in Path(".").iterdir())
assert actual==sorted(inputs+["unit.py"]),actual
ok=all("broken" not in Path(n).read_text() for n in inputs)
print(json.dumps(dict(passed=int(ok),failed=int(not ok),skipped=0)))
"""


class Project(test_preflight.Fixture):
    git = test_delivery.Integration.git

    def setUp(self):
        super().setUp()
        self.source.write_bytes(b"state=1")
        self.theme = self.root / "theme.json"
        self.theme.write_bytes(b'{"font":"A"}')
        for n in ("help.txt", "page.txt", "migration.py"):
            (self.root / n).write_bytes(b"initial")
        (self.root / "unit.py").write_text(CHECK, encoding="utf8")
        self.cli("adapt", "--apply")
        self.cfg.pop("preflight")
        self.cfg["floor"] = "critical"
        self.cfg["resources"] = {"max_workers": 1}
        areas = dict(
            render=dict(tier="visual", files=["theme.json"], depends=[]),
            storage=dict(tier="module", files=["app.py"], depends=[]),
            reader=dict(tier="module", files=["page.txt"], depends=["storage"]),
            help=dict(tier="editorial", files=["help.txt"], depends=[]),
            schema=dict(tier="critical", files=["migration.py"], depends=[]))
        self.cfg["checks"] = [
            dict(id=name, covers=["regression"], argv=["{python}", "-I", "-B", "-S", "unit.py"])
            for name in areas]
        self.cfg["checks"].append(dict(id="native", covers=["python", "package", "boundaries",
            "recovery", "mutation", "faults", "isolation"], argv=["{python}", "-I", "check.py"]))
        self.cfg["artifacts"] = ["request.txt"]
        self.cfg["admission"] = dict(environment="reviewed-test-runtime", areas=areas,
            units={name: dict(areas=[name], inputs=["unit.py"]) for name in areas})
        self.store()

    def start(self, cause=None):
        if cause:
            self.cli("admit", "reopen", "--cause", cause, "--reason", "Review the new requested change")
        p = self.cli("plan")
        self.assertEqual(p["missing"], [])
        freeze(self.cli, p)
        return p["candidate"]

    def run_and_verify(self, cause=None, expected=None):
        key = self.start(cause)
        preview = self.cli("admit", "plan")
        if expected:
            self.assertEqual(preview["tier"], expected, preview)
        with patch.object(gate, "invoke", wraps=gate.invoke) as calls:
            receipt = self.cli("qualify", "--trust", key)
            self.assertEqual(sorted(c.args[0]["id"] for c in calls.call_args_list),
                             sorted(preview["fresh"] + preview["prerequisites"]))
        self.assertEqual(set(receipt["checks"]), {c["id"] for c in self.cfg["checks"]})
        self.cli("seal", fail=True)
        self.cli("review", "--candidate", key, "--reviewer", "final-peer",
                 "--finding", "Inspected a counterexample in the current run.")
        self.cli("seal")
        self.cli("verify")
        return receipt["execution"]

    def change(self):
        self.theme.write_bytes(b'{"font":"B"}')


class Coverage(Project):
    def test_visual_at_critical_floor_and_transitive_dependents(self):
        first = self.run_and_verify()
        self.assertEqual(len(first["fresh"]), 6)
        self.change()
        second = self.run_and_verify("requirement", "visual")
        self.assertEqual(self.cli("plan")["level"], "critical")
        self.assertEqual(second["fresh"], ["native", "render"])
        self.assertEqual(second["target_seconds"], 300)
        self.assertEqual(second["proofs"]["reader"], first["proofs"]["reader"])
        self.source.write_bytes(b"state=2")
        third = self.run_and_verify("requirement", "module")
        self.assertEqual(third["fresh"], ["native", "reader", "storage"])
        (self.root / "help.txt").write_bytes(b"Shorter sentence")
        docs = self.run_and_verify("requirement", "editorial")
        self.assertEqual(docs["fresh"], ["help", "native"])

    def test_cheap_preflight_does_not_revoke_final_only_checks(self):
        self.cfg["preflight"] = dict(required=[], always=["lint"], areas=[],
            adapters=[dict(id="lint", argv=["{python}", "-I", "check.py"])])
        self.cfg["admission"]["heavy"] = [c["id"] for c in self.cfg["checks"]]
        self.store()
        self.run_and_verify()
        self.change()
        self.cli("admit", "reopen", "--cause", "requirement", "--reason", "Use the new typeface")
        run = self.cli("preflight", "--trust", self.key())
        self.assertEqual(run["selected"], ["lint"])
        key = self.start()
        self.assertEqual(self.cli("qualify", "--trust", key)["execution"]["fresh"], ["native", "render"])

    def test_critical_protected_and_unknown_changes_require_full(self):
        self.run_and_verify()
        for path, data in (("migration.py", b"updated"), ("request.txt", b"new contract"),
                           ("theme.json", b'{"action":"write"}'), ("help.txt", b"```sample```")):
            (self.root / path).write_bytes(data)
            self.assertEqual(len(self.cli("admit", "plan")["fresh"]), 6)
            self.assertEqual(len(self.run_and_verify("requirement", "critical")["fresh"]), 6)

    def test_unknown_inputs_and_undeclared_tools_fail_closed(self):
        for field, value in (("inputs", ["../unit.py"]), ("areas", ["unknown"]), ("inputs", [])):
            unit = self.cfg["admission"]["units"]["render"]
            old, unit[field] = unit[field], value
            self.store()
            self.cli("plan", fail=True)
            unit[field] = old
        self.cfg["resources"]["gui"] = ["reader"]
        self.store()
        self.cli("plan", fail=True)
        self.cfg["resources"]["gui"] = []
        self.cfg["checks"][0]["covers"].append("recovery")
        self.store()
        self.cli("plan", fail=True)

    def test_diagnostics_use_staged_inputs_without_admission_credit(self):
        key = self.start()
        for cmd in ("preflight", "test"):
            result = self.cli(cmd, "--trust", key)
            self.assertEqual(len(result["checks"]), 6)
            self.assertNotIn("execution", result)
            self.assertFalse(ws.safe(self.root, partitions.LOCAL).exists())
        self.assertEqual(len(self.cli("qualify", "--trust", key)["execution"]["fresh"]), 6)

    def test_failed_environment_reset_cannot_restore_old_passes(self):
        key = self.start()
        invoke = gate.invoke

        def skip(c, *a, **kw):
            if c["id"] == "reader":
                return dict(passed=1, failed=0, skipped=1)
            return invoke(c, *a, **kw)

        with patch.object(gate, "invoke", side_effect=skip):
            self.assertIn("reader", self.cli("qualify", "--trust", key, fail=True))
        self.assertEqual(self.cli("admit", "plan")["resumed"], ["render", "storage"])
        with patch("admission.readiness", side_effect=ValueError("Missing runtime")):
            self.cli("qualify", "--trust", key, "--reason", "environment", fail=True)
        result = self.cli("qualify", "--trust", key, "--reason", "retry")["execution"]
        self.assertEqual(result["resumed"], [])
        self.assertEqual(len(result["fresh"]), 6)

    def test_new_failure_erases_earlier_success_before_retry(self):
        key = self.start()
        invoke = gate.invoke
        failed = "reader"

        def skip(c, *a, **kw):
            if c["id"] == failed:
                return dict(passed=2, failed=0, skipped=1)
            return invoke(c, *a, **kw)

        with patch.object(gate, "invoke", side_effect=skip):
            self.assertIn("reader", self.cli("qualify", "--trust", key, fail=True))
            failed = "render"
            self.assertIn("render", self.cli("test", "--trust", key, fail=True))
        result = self.cli("qualify", "--trust", key)["execution"]
        self.assertEqual(result["resumed"], ["storage"])
        self.assertIn("render", result["fresh"])

    def test_interruption_retries_only_unfinished_isolated_groups(self):
        key = self.start()
        invoke = gate.invoke

        def interrupt(c, *a, **kw):
            if c["id"] == "reader":
                return dict(passed=2, failed=0, skipped=1)
            return invoke(c, *a, **kw)

        with patch.object(gate, "invoke", side_effect=interrupt):
            self.assertIn("skipped", self.cli("qualify", "--trust", key, fail=True))
        self.cli("seal", fail=True)
        result = self.cli("qualify", "--trust", key)["execution"]
        self.assertEqual(result["resumed"], ["render", "storage"])
        self.assertIn("reader", result["fresh"])
        self.assertIn("native", result["fresh"])

    def test_after_code_fix_only_untouched_passes_survive(self):
        (self.root / "page.txt").write_bytes(b"broken")
        key = self.start()
        self.assertIn("reader", self.cli("qualify", "--trust", key, fail=True))
        (self.root / "page.txt").write_bytes(b"fixed")
        result = self.run_and_verify("defect")
        self.assertEqual(result["inherited"], ["render", "storage"])
        self.assertIn("reader", result["fresh"])

    def test_new_managed_task_keeps_independent_groups_and_runs_current_requirement(self):
        t = test_flow.Work.setup_task(self, begin=False)
        t["requirements"][0]["check"] = "storage"
        ws.save(self.root, flow.TASK, t)
        self.cli("e1")
        self.cli("w1")
        self.source.write_bytes(b"state=2")
        key = self.start()
        self.cli("qualify", "--trust", key)
        test_flow.Work.review(self, key)
        test_flow.Work.review(self, key, "qa", "technical")
        self.cli("seal")
        self.cli("verify")
        self.cli("archive", "--task", "D1", "--reason", "Finished the first request")
        self.cli("start", "--task", "D2", "--mode", "FULL")
        t["id"] = "D2"
        t["requirements"][0].update(text="Keep draft legible", expect="Legible heading", check="help")
        t["packages"][0].update(paths=["theme.json"], components=["render"])
        ws.save(self.root, flow.TASK, t)
        self.cli("e1")
        self.cli("w1")
        self.change()
        receipt = self.cli("qualify", "--trust", self.start())
        self.assertEqual(receipt["execution"]["fresh"], ["help", "native", "render"])

    def test_new_environment_damaged_proofs_and_release(self):
        self.run_and_verify()
        with patch("partitions.runtime", return_value=["different"]):
            self.cli("verify", fail=True)
            self.assertEqual(len(self.cli("admit", "plan")["fresh"]), 6)
        self.change()
        self.assertEqual(len(self.run_and_verify("environment")["fresh"]), 6)
        ws.save(self.root, partitions.LOCAL, {"body": {}, "digest": "wrong"})
        self.assertEqual(len(self.run_and_verify("defect")["fresh"]), 6)
        self.cfg["floor"] = "release"
        self.store()
        self.run_and_verify("requirement")
        self.theme.write_bytes(b'{"font":"C"}')
        self.assertEqual(len(self.run_and_verify("requirement")["fresh"]), 6)
        self.cli("release")

    def test_modified_proof_does_not_pass_review(self):
        key = self.start()
        self.cli("qualify", "--trust", key)
        path = ws.CACHE + key + ".json"
        item = ws.read(self.root, path)
        item["record"]["execution"]["proofs"]["reader"]["key"] = "a" * 64
        ws.save(self.root, path, item)
        self.cli("review", "--candidate", key, "--reviewer", "peer",
                 "--finding", "This positive finding should not count.", fail=True)

    def test_explicit_release_level_reaches_reservation_and_offer(self):
        self.cfg["delivery"] = "main"
        self.store()
        self.git("init", "-q", "-b", "main")
        self.git("config", "core.autocrlf", "false")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.git("switch", "-qc", "feature")
        self.change()
        self.git("commit", "-qam", "theme")
        level = ("--level", "release")
        freeze(lambda *a: self.cli(*a, *level), self.cli("plan", *level))
        self.cli("delivery", "reserve", fail=True)
        self.assertTrue(self.cli("delivery", "reserve", *level)["ready"])
        self.cli("delivery", "cancel")
        self.assertTrue(self.cli("delivery", "ready", *level)["ready"])

    def test_worktree_baseline_survives_destination_advance_without_moving_seal(self):
        self.cfg["delivery"] = "main"
        self.store()
        self.git("init", "-q", "-b", "main")
        self.git("config", "core.autocrlf", "false")
        self.git("add", ".")
        self.git("commit", "-qm", "baseline")
        self.git("switch", "-qc", "left")
        self.change()
        self.git("commit", "-qam", "theme")
        first = self.run_and_verify()
        self.git("update-ref", "refs/heads/main", self.git("rev-parse", "HEAD"))
        self.cli("verify")
        other = self.base / "sibling"
        self.git("worktree", "add", "-b", "right", str(other), "main")
        self.root = other
        (self.root / "help.txt").write_bytes(b"New instructions")
        self.git("commit", "-qam", "help")
        self.cli("verify", fail=True)
        second = self.run_and_verify(expected="editorial")
        self.assertEqual(second["fresh"], ["help", "native"])
        self.assertEqual(first["proofs"]["render"], second["proofs"]["render"])
