"""Exercise real project entry points with local Git and a read-only GitHub double."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_delivery
import execution
import github_read as live
import workspace as ws


HOSTED = dict(name="server", app_id=22, platform="linux", risk="Check Linux file permissions")
TARGET = dict(github="example/project", branch="main")


class Profiles(unittest.TestCase):
    def test_manual_is_narrow_and_unknown_is_not_free(self):
        for data in ("on: workflow_dispatch", "'on':\n  workflow_dispatch: {}", '"on":\n  workflow_dispatch:'):
            self.assertEqual(execution.describe(data.encode())["trigger"], "manual")
        for data in ("on: [push, pull_request]", "'on':\n  schedule:\n    - cron: '* * * * *'",
                     'on: {workflow_dispatch: {}, workflow_run: {}}', "on: workflow_call",
                     "on: workflow_dispatch\non: push", "on: *dispatch", "on: workflow_dispatch\n<<: *other",
                     "on: workflow_dispatch\n---\non: push", "on: workflow_dispatch\nunknown: tag"):
            self.assertNotEqual(execution.describe(data.encode())["trigger"], "manual")
        for data in ("self-hosted", "windows-8core", "custom", "${{ inputs.platform }}"):
            self.assertIn("review", execution.describe(("on: push\n  runs-on: " + data).encode())["runners"])
        good = b"on: push\njobs:\n  first:\n    runs-on: ubuntu-latest\n"
        for extra in (b"  next: {runs-on: windows-8core}", b"  next:\n    uses: x/y/.github/workflows/ci.yml@main"):
            self.assertIn("review", execution.describe(good + extra)["runners"])

    def test_route_and_reviewed_equivalence_never_remove_native_or_required(self):
        cfg = {"checks": [dict(id="unit")]}
        row = dict(HOSTED, equivalent="unit")
        for mode, placement in (("local-first", "optional-diagnostic"), ("hybrid", "distinct-platform-check"),
                                ("ci-required", "required")):
            cfg["execution"] = dict(profile=mode, platforms=["linux"], host="linux", hosted=[HOSTED])
            execution.validate(cfg)
            self.assertEqual(execution.placement(cfg)["hosted"][0]["placement"], placement)
            cfg["execution"]["hosted"] = [row]
            execution.validate(cfg)
            plan = execution.placement(cfg)
            self.assertEqual(plan["local"], ["unit"])
            self.assertEqual(plan["hosted"][0]["placement"],
                             "required" if mode == "ci-required" else "covered-by-native")
        for data in [dict(profile="other"), dict(profile="local-only", hosted=[HOSTED], platforms=["linux"]),
                     dict(profile="ci-required", paid=True), dict(profile="hybrid", github="../repo", branch="main"),
                     dict(profile="hybrid", platforms=["linux"], hosted=[dict(HOSTED, risk="")]),
                     dict(profile="local-first", platforms=["linux"], hosted=[dict(HOSTED, required=True)]),
                     dict(profile="hybrid", platforms=["linux"], host="windows", hosted=[row])]:
            with self.assertRaises(ValueError):
                execution.validate(dict(cfg, execution=data))

    def test_existing_policy_cannot_be_removed(self):
        import completion
        book = {}
        completion.retain(book, {"execution": {"profile": "ci-required"}}, {})
        for cfg in ({}, {"execution": {"profile": "local-only"}}):
            with self.assertRaises(ValueError):
                completion.retain(book, cfg, {})

    def test_initial_and_upgrade_are_offline_and_keep_adaptation(self):
        from test_flow import Work
        cli = Work.cli
        with tempfile.TemporaryDirectory() as tmp, patch.object(live, "reader") as api:
            self.root = Path(tmp).resolve()
            self.cli = lambda *args: cli(self, *args)
            f = self.root / execution.DIRECTORY / "check.yml"
            f.parent.mkdir(parents=True)
            f.write_bytes(b"on: push\n")
            self.assertEqual(self.cli("init", "--execution", "local-only")["execution"]["profile"], "local-only")
            before = (self.root / ws.CONFIG).read_bytes()
            self.assertTrue(self.cli("setup", "--guided")["execution"]["review_triggers"])
            self.assertEqual(self.cli("plan", "--brief")["execution"]["profile"], "local-only")
            ws.save(self.root, ws.LOCK, dict(ws.read(self.root, ws.LOCK), version="4.8.0"))
            self.assertTrue(self.cli("upgrade", "--apply")["execution"]["review_triggers"])
            self.assertEqual(before, (self.root / ws.CONFIG).read_bytes())
            opts = ("--visibility", "public", "--trigger", "auto", "--state", "ready", "--standard")
            self.assertEqual(self.cli("actions", *opts)["route"], "local")
            api.assert_not_called()


class Sync(unittest.TestCase):
    def setUp(self):
        f = self.f = test_delivery.Integration()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.cli = f.cli
        self.old = f.git("rev-parse", "main")
        self.head = f.git("rev-parse", "HEAD")
        self.enabled = False
        self.public = False
        self.required = []
        self.branches = {}
        self.runs = []
        self.calls = []
        self.protected = False
        self.policy = dict(TARGET, profile="local-only")
        self.mock = patch.object(live, "reader", return_value=self.get)
        self.mock.start()
        self.addCleanup(self.mock.stop)

    def get(self, path=""):
        self.calls.append(path)
        if path == "":
            return dict(full_name=TARGET["github"], private=not self.public, default_branch="main",
                        visibility="public" if self.public else "private")
        if path == "/branches/main":
            return dict(name="main", commit=dict(sha=self.old), protected=self.protected,
                        protection=dict(required_status_checks=dict(checks=self.required)))
        if path.startswith("/branches?"):
            return [dict(name=k, commit=dict(sha=v)) for k, v in dict(self.branches, main=self.old).items()]
        if path.startswith("/rules/branches/"):
            return [dict(type="pull_request")]
        if path == "/actions/permissions":
            return dict(enabled=self.enabled)
        if path.startswith("/actions/workflows?"):
            return dict(total_count=0, workflows=[])
        if path.startswith("/commits/" + self.head + "/check-runs?"):
            return dict(total_count=len(self.runs), check_runs=self.runs)
        self.fail(path)

    def inspect(self, scope=None):
        cfg = {"execution": self.policy}
        execution.validate(cfg)
        return live.observe(self.f.root, cfg, "example/project", "main", scope,
                            execution.summary(self.f.root, cfg))

    def workflow(self, data):
        file = self.f.root / execution.DIRECTORY / "test.yml"
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_bytes(data)
        self.f.git("add", ".github")
        self.f.git("commit", "-qm", "workflow")
        self.head = self.f.git("rev-parse", "HEAD")

    def test_private_settings_and_old_ref(self):
        self.workflow(b"on: push\njobs:\n  test:\n    runs-on: ubuntu-24.04")
        self.branches["old"] = self.head
        self.workflow(b"on: workflow_dispatch\n")
        status = self.inspect()
        self.assertTrue(status["ready"])
        path = ".github/workflows/test.yml"
        self.assertEqual(status["outgoing"][path]["sha256"], status["workflows"][path]["sha256"])
        self.assertFalse(any(p.startswith("/actions/workflows") for p in self.calls))
        self.enabled = True
        self.assertIn("disable-repository-actions", self.inspect()["blockers"])
        self.policy["profile"] = "local-first"
        self.assertIn("automatic-private-workflow", self.inspect()["blockers"])
        self.branches = {}
        self.assertTrue(self.inspect()["ready"])
        self.assertFalse(self.inspect()["confirmed"])
        self.old = self.head
        self.assertTrue(self.inspect()["confirmed"])

    def test_public_free_scope_drift_and_unknown_cost(self):
        self.enabled = self.public = True
        self.policy["profile"] = "hybrid"
        self.workflow(b"on: push\njobs:\n  check:\n    runs-on: ubuntu-24.04")
        info = self.inspect()
        self.assertFalse(info["ready"])
        self.assertTrue(self.inspect(info["cost_scope"])["ready"])
        self.workflow(b"on: push\njobs:\n  check:\n    runs-on: self-hosted")
        self.assertFalse(self.inspect(info["cost_scope"])["ready"])
        self.assertFalse(self.inspect(self.inspect()["cost_scope"])["ready"])

    def test_hidden_policy_changes_are_not_a_clean_checkout(self):
        self.f.git("update-index", "--assume-unchanged", ws.CONFIG)
        self.f.cfg["execution"] = self.policy
        self.f.store()
        self.assertFalse(self.f.git("status", "--porcelain"))
        self.assertIn("local-drift", self.inspect()["blockers"])
        with self.assertRaises(ValueError):
            execution.qualify(self.f.root, {"execution": {"clean": True}})

    def test_unrecognized_required_rules_remain_open(self):
        self.protected = True
        self.old = self.head
        with patch.object(live, "protection", return_value=(set(), ["future_policy"])):
            self.assertFalse(self.inspect()["confirmed"])

    def test_clean_checkout_and_platform(self):
        self.f.cfg["execution"] = dict(profile="local-only", clean=True, host="windows")
        self.f.store()
        with patch.object(execution, "HOST", "linux"):
            self.assertIn("native system required: windows", self.cli("plan")["missing"])
        with self.assertRaises(ValueError):
            execution.qualify(self.f.root, self.f.cfg)
        self.f.git("commit", "-qam", "clean")
        execution.qualify(self.f.root, self.f.cfg)
        ignore = self.f.root / ".loom/.gitignore"
        ignore.write_bytes(b"/local/\n/task.json\n/design.json\n/incoming.json\n/extra.json\n")
        self.f.git("commit", "-qam", "private task metadata")
        for name in ("task", "design", "incoming"):
            ws.save(self.f.root, ".loom/" + name + ".json", {})
        execution.qualify(self.f.root, self.f.cfg)
        ws.save(self.f.root, ".loom/extra.json", {})
        with self.assertRaises(ValueError):
            execution.qualify(self.f.root, self.f.cfg)
        (self.f.root / ".loom/extra.json").unlink()
        (self.f.root / "extra").touch()
        with self.assertRaises(ValueError):
            execution.qualify(self.f.root, self.f.cfg)

    def test_ci_required_is_bound_to_application_and_head(self):
        self.policy.update(profile="ci-required")
        self.assertFalse(self.inspect()["ready"])
        self.policy.update(platforms=["linux"], hosted=[HOSTED])
        self.assertFalse(self.inspect()["ready"])
        ok = dict(name="server", app=dict(id=22), head_sha=self.head, status="completed", conclusion="success")
        for change in (dict(app=dict(id=1)), dict(head_sha=self.old), dict(status="pending"),
                       dict(conclusion="cancelled"), dict(conclusion="skipped"), dict(conclusion="failure")):
            self.runs = [dict(ok, **change)]
            self.assertFalse(self.inspect()["ready"])
        self.runs = [ok, ok]
        self.assertFalse(self.inspect()["ready"])
        self.runs = [ok]
        self.assertTrue(self.inspect()["ready"])
        self.protected = True
        self.assertIn("use-protected-branch-process", self.inspect()["blockers"])
        self.required = [dict(context="extra", app_id=22)]
        self.old = self.head
        self.assertEqual(self.inspect()["pending"], ["extra"])

    def test_policy_survives_optional_outage_but_not_missing_controls(self):
        self.policy["profile"] = "local-first"
        self.policy.update(platforms=["linux"], hosted=[HOSTED])
        self.assertTrue(self.inspect()["ready"])
        self.assertFalse(any("/check-runs" in p for p in self.calls))
        self.enabled = True
        self.assertTrue(self.inspect()["ready"])
        self.assertFalse(any("/actions/workflows" in p for p in self.calls))
        self.mock.stop()
        with patch.object(live, "reader", return_value=lambda p="": self.get(p)
                          if p != "/actions/permissions" else None):
            self.assertFalse(self.inspect()["ready"])

    def test_finish_reobserves_and_does_not_accept_caller_claims(self):
        f = self.f
        f.cfg["execution"] = self.policy
        f.store()
        f.git("commit", "-qam", "bind")
        f.freeze()
        self.cli("qualify", "--trust", f.key())
        self.cli("seal")
        self.head = f.git("rev-parse", "HEAD")
        f.git("update-ref", "refs/heads/main", self.head)
        args = ("finish", "--verified", self.head, "--github", TARGET["github"], "--branch", "main")
        self.assertFalse(self.cli(*args, "--observed", self.head)["complete"])
        self.assertEqual(self.cli(*args)["next"], "sync-if-authorized")
        self.old = self.head
        self.assertTrue(self.cli(*args)["complete"])
        self.enabled = True
        self.assertFalse(self.cli(*args)["complete"])
        self.cli("actions", "--sync", "--github", "example/fork", "--branch", "main", fail=True)
