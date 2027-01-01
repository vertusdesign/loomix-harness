"""Run simulated specialist decisions through the actual CLI, isolated worktrees and cost ledger."""

import copy
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

TOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOP / "tests"))
import test_relay
from freeze_fixture import freeze_relay, reopen
import escort
import harness
import journal
import model_policy as mp
import workspace as ws
import orca
import relay
import spend


def sample():
    data = json.loads((TOP / "examples/routing.json").read_bytes())
    data.update(allow_cross_vendor=True, expires=int(time.time()) + 3600)
    for row in data["models"]:
        row["available"] = True
    return data


class Decisions(unittest.TestCase):
    def setUp(self):
        self.policy = sample()

    def pick(self, skill="architecture", risk="specialist", host="orca", installed=None,
             excluded=(), client="codex"):
        selected = {escort.selector(r) for r in self.policy["models"]}
        return mp.choose(self.policy, host, client, selected if installed is None else installed,
                         dict(agent="codex", provider="openai"), "advisor", skill, risk, excluded,
                         lambda r: True, lambda r: r["scores"][skill])

    def test_client_is_not_a_path_search(self):
        for markers, expected in [
            ({"CODEX_THREAD_ID": "x", "PATH": "claude;gemini"}, ("codex", "codex")),
            ({"CLAUDECODE": "true"}, ("claude", "claude")),
            ({"GEMINI_CLI": "1"}, ("gemini", "gemini")),
            ({"CODEX_CI": "true", "CLAUDECODE": "1"}, ("ambiguous", None)),
            ({"ORCA_WORKTREE_PATH": str(TOP.parent), "CODEX_SESSION_ID": "x"}, ("ambiguous", None)),
            ({"ORCA_WORKTREE_PATH": str(TOP), "CODEX_THREAD_ID": "x"}, ("orca", "codex")),
            ({"ORCA_CLI_COMMAND": "x"}, ("ambiguous", None)),
            ({}, ("terminal", None)),
        ]:
            self.assertEqual(mp.context(TOP, markers), expected)
        self.assertNotIn("choice", self.pick(host="codex"))
        self.policy.update(host="codex", transport="native", executable="", sha256="", permissions="suggest")
        mp.validate(self.policy)
        self.assertEqual(self.pick(host="codex")["choice"]["provider"], "openai")
        self.assertNotIn("choice", self.pick(skill="visual", host="codex"))
        self.policy["models"][0]["model"] = "claude-xyz"
        with self.assertRaises(ValueError):
            mp.validate(self.policy)

    def test_claude_code_native_inventory_and_conflicting_model_or_owner(self):
        self.policy.update(host="claude", transport="native", executable="", sha256="", permissions="suggest")
        row = self.policy["models"][1]
        mp.validate(self.policy)

        def choose(agent="claude", provider="anthropic"):
            return mp.choose(self.policy, "claude", "claude", (), dict(agent=agent, provider=provider),
                             "advisor", "architecture", "critical", (), lambda r: True, lambda r: 95)

        self.assertEqual(choose()["choice"]["provider"], "anthropic")
        self.assertEqual(choose()["status"], "recommend")
        self.assertNotIn("choice", choose("codex", "openai"))
        row["model"] = "gpt-example"
        self.assertNotIn("choice", choose())
        with self.assertRaises(ValueError):
            mp.validate(self.policy)

    def test_effort_is_an_independent_floor_in_every_mode(self):
        model = self.policy["models"][0]
        self.policy["models"] = [model]
        self.policy["executable"] = str(TOP.parent / "orca")
        model["scores"]["architecture"] = 100
        for mode in mp.MODES:
            self.policy["mode"] = mode
            for effort, specialist, critical in [
                ("default", False, False), ("low", False, False),
                ("medium", True, False), ("high", True, True), ("xhigh", True, True)
            ]:
                with self.subTest(mode=mode, effort=effort):
                    model["effort"] = effort
                    mp.validate(self.policy)
                    self.assertEqual("choice" in self.pick(), specialist)
                    self.assertEqual("choice" in self.pick(risk="critical"), critical)
        model["scores"]["architecture"] = 84
        self.assertNotIn("choice", self.pick(risk="critical"))

    def test_modes_freshness_diversity_and_floors(self):
        self.assertEqual(self.pick()["choice"]["agent"], "claude")
        self.assertEqual(self.pick(risk="routine")["choice"]["agent"], "codex")
        self.assertEqual(self.pick(skill="visual")["choice"]["provider"], "google")
        self.assertNotIn("choice", self.pick(installed=set()))
        self.assertNotIn("choice", self.pick(risk="critical", excluded=["anthropic"]))
        self.assertNotIn("choice", self.pick(client="claude"))
        self.policy["mode"] = "manual"
        self.assertEqual(self.pick()["status"], "recommend")
        self.policy["mode"] = "economy"
        self.assertEqual(self.pick()["choice"]["agent"], "codex")
        self.policy["mode"] = "quality"
        self.assertEqual(self.pick(risk="routine")["choice"]["agent"], "claude")
        self.policy["allow_cross_vendor"] = False
        self.assertEqual(self.pick()["choice"]["agent"], "codex")
        self.policy["expires"] = 0
        self.assertEqual(self.pick()["reason"], "expired-inventory")

    def test_preview_respects_explicit_and_project_risk_without_a_task(self):
        import argparse
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            args = argparse.Namespace(level="critical", role="advisor", signal=[], skill="documentation")
            self.assertEqual(harness.assessment(root, {}, args, None), "critical")
            args.level = None
            self.assertEqual(harness.assessment(root, {}, args, None), "routine")
            ws.init(root, [], "Critical release", "release")
            self.assertEqual(harness.assessment(root, {}, args, None), "critical")

    def test_escalation_requires_evidence(self):
        for signals, failures, expected in [
            ([], 0, "routine"), ([], 1, "routine"), ([], 2, "specialist"),
            (["environment"], 3, "repair-environment"), (["invariant"], 0, "critical"),
            (["mutation"], 0, "critical"), (["disagreement"], 0, "specialist"),
        ]:
            self.assertEqual(mp.demand("advisor", "documentation", signals, failures), expected)

    def test_history_is_bounded_and_context_specific(self):
        model = self.policy["models"][1]
        row = dict(model_key=mp.identity(model), role="advisor", skill="architecture",
                   risk="specialist", host="orca", outcome="rejected", started=0)

        def score(n):
            return harness.adjusted(model, {k: row for k in range(n)}, "architecture",
                                    "advisor", "specialist", "orca")
        self.assertEqual(score(4), 90)
        self.assertLess(score(5), 90)
        model["effort"] = "high"
        self.assertEqual(score(5), 90)

    def test_only_break_exact_ties_with_sufficient_matched_observations(self):
        first = self.policy["models"][0]
        second = dict(first, model="gpt-example-b")
        self.policy["models"] = [first, second]
        options = {escort.selector(row) for row in self.policy["models"]}
        history = {}

        def pick():
            return mp.choose(self.policy, "orca", "codex", options, dict(agent="codex", provider="openai"),
                             "advisor", "architecture", "specialist", (), lambda r: True,
                             lambda r: r["scores"]["architecture"],
                             lambda r: harness.outcomes(r, history, "architecture", "advisor",
                                                        "specialist", "orca"))

        slow, fast = sorted([first, second], key=mp.identity)
        for row, seconds in [(slow, 90), (fast, 5)]:
            for run in range(5):
                key = (row["model"], run)
                history[key] = dict(model_key=mp.identity(row), skill="architecture", host="orca",
                                    risk="specialist", role="advisor", outcome="accepted", state="finished",
                                    started=run, defects=0, retries=0, seconds=seconds)
        self.assertEqual(pick()["choice"], fast)
        history[key]["host"] = "codex"
        self.assertNotIn("tie_break", pick())
        history[key].update(host="orca", defects=1)
        self.assertEqual(pick()["choice"], slow)
        fast["scores"] = dict(architecture=69)
        self.assertNotIn("tie_break", pick())
        self.assertEqual(pick()["choice"], slow)

    def test_unknown_policy_cost_and_flags(self):
        for field, value in (("provider", "malicious;"), ("effort", "unlimited"),
                             ("billing", "api"), ("model", "--other"), ("cents", True),
                             ("agent", "gemini"), ("units", 0), ("available", 1)):
            p = sample()
            p["models"][0][field] = value
            with self.assertRaises(ValueError):
                mp.validate(p)
        p = sample()
        p["models"].append(p["models"][0])
        with self.assertRaises(ValueError):
            mp.validate(p)


class RoutingCLI(unittest.TestCase):
    cli = test_relay.Linked.cli
    do = test_relay.Linked.do
    write = test_relay.Linked.write
    git = test_relay.Linked.git
    assign = test_relay.Linked.assign
    link = test_relay.Linked.link
    take = test_relay.Linked.take

    def setUp(self):
        test_relay.Linked.setUp(self)
        self.home = self.root.parent / "isolated"
        self.home.mkdir()
        self.env = {"ORCA_WORKTREE_PATH": str(self.root), "CODEX_THREAD_ID": "demo"}
        for change in (patch.object(Path, "home", return_value=self.home),
                       patch.dict(os.environ, self.env),
                       patch.object(mp, "HOSTS", {"codex": ("CODEX_THREAD_ID",)})):
            change.start()
            self.addCleanup(change.stop)
        self.policy = sample()
        binary = self.home / ("orca.exe" if os.name == "nt" else "orca")
        binary.write_bytes(b"dummy")
        self.policy.update(executable=str(binary), sha256=ws.checksum(binary))
        self.file = self.home / "policy.json"
        self.cli("relay", "open", *test_relay.who(provider="openai"))
        self.do("e1")
        self.args = ["models", "auto", "--skill", "architecture"]
        self.calls = []
        mock = patch.object(orca, "invoke", side_effect=self.rpc)
        self.invoke = mock.start()
        self.addCleanup(mock.stop)

    def rpc(self, root, binary, *args):
        self.calls.append(args)
        if args[:2] == ("worktree", "show"):
            return {"worktree": dict(id="W", path=str(self.root))}
        if args[:2] == ("agent", "installed"):
            return {"agents": [{"id": "codex"}, {"id": "claude"}]}
        if args[:2] == ("orchestration", "task-create"):
            return dict(task={"id": "task_test", "status": "ready"})
        if args[:2] == ("orchestration", "worker-start"):
            return dict(taskId="task_test", dispatchId="disp_test", state="ready",
                        launch={"effective": dict(agent="claude", model="claude-example", effort="high")})
        self.assertEqual(args[:2], ("agent", "launch"))
        return dict(worktreeId="W", outcome=dict(kind="chat", handle="session"))

    def install(self):
        self.file.write_bytes(ws.raw(self.policy))
        args = ["setup", "--policy", self.file]
        preview = self.cli(*args)
        self.assertFalse(preview["applied"])
        self.assertTrue(self.cli(*args, "--apply", "--approve", preview["approval"])["applied"])

    def finish(self, op, cents="0", **kw):
        return self.do("models", "finish", "--operation", op, "--actual-cents", cents,
                       "--confirmed", "--outcome", "accepted", **kw)

    def test_new_project_guidance_default_no_side_effects(self):
        self.assertEqual(self.cli("setup")["options"], ["defaults", "guided"])
        self.assertGreater(len(self.cli("setup", "--guided")["questions"]), 3)
        self.assertEqual(self.do(*self.args)["reason"], "current-session-only")
        self.assertFalse((self.home / ".loomix").exists())
        self.invoke.assert_not_called()
        self.cli("setup", "--policy", self.root / "app.py", fail=True)
        self.file.write_bytes(ws.raw(self.policy))
        d = self.cli("setup", "--policy", self.file)
        self.policy["mode"] = "quality"
        self.file.write_bytes(ws.raw(self.policy))
        self.cli("setup", "--policy", self.file, "--apply", "--approve", d["approval"], fail=True)

    def test_codex_at_no_time_calls_orca_when_outside_host(self):
        self.install()
        with patch.dict(os.environ, {"ORCA_WORKTREE_PATH": ""}):
            self.assertEqual(self.do(*self.args)["reason"], "different-host")
            self.do("orca", "dispatch", "--bin", self.policy["executable"], "--target", "maker",
                    "--apply", "--manual-permissions", fail=True)
            ws.save(self.root, ws.CACHE + "providers.json", [dict(
                agent="claude", provider="anthropic", model="claude", cost=0, remaining=8,
                available=True, scores={"advisor": 95})])
            self.assertEqual(self.do("relay", "suggest", "--role", "advisor")["choices"], [])
        self.invoke.assert_not_called()

    def test_cost_preview_collapses_shared_pool_without_reusing_stale_capacity(self):
        import spend
        model = self.policy["models"][1]
        self.policy["models"] = [dict(copy.deepcopy(model), model="claude-test-" + str(i))
                                 for i in range(64)]
        self.install()
        with patch.object(spend, "check", wraps=spend.check) as checks:
            for count in (1, 2):
                answer = self.do("models", "choose", "--skill", "architecture")
                self.assertEqual(answer["status"], "eligible")
                self.assertEqual(checks.call_count, count)
        self.assertEqual(self.cli("models", "report")["attempts"], 0)

    def test_legacy_alias_remains_readable_and_settleable_only(self):
        self.install()
        work = self.do(*self.args)
        home = harness.base(self.root)
        path = harness.project_id(self.root) + ".json"
        item = ws.read(home, path)
        policy = item["policy"]
        for model in policy["models"]:
            if model["agent"] == "claude":
                model["model"] = "opusplan"
        with self.assertRaises(ValueError):
            mp.validate(policy)
        item["digest"] = ws.digest(policy)
        ws.save(home, path, item)
        self.assertTrue(self.do("models", "status")["bound"])
        self.assertIn(work["operation"], self.do("models", "report")["unresolved"])
        self.finish(work["operation"])
        self.assertNotIn(work["operation"], self.do("models", "report")["unresolved"])
        self.assertFalse(any(m["available"] for m in harness.get_profile(home, item["project"])["models"]
                             if m["agent"] == "claude"))

    def test_auto_requires_the_requested_skill_across_different_domains(self):
        task = ws.read(self.root, test_relay.flow.TASK)
        task["packages"][0]["paths"] = ["schema.sql", "a.py", "b.py", "c.py", "d.py", "e.py"]
        ws.save(self.root, test_relay.flow.TASK, task)
        self.do("e1")
        self.policy["models"] = self.policy["models"][:1]
        self.install()
        result = self.do("models", "auto", "--skill", "data-architecture")
        self.assertEqual(result["status"], "pending")
        self.assertEqual(result["skill"], "data-architecture")
        self.assertFalse(any(args[1] == "launch" for args in self.calls))

    def test_automatic_skill_and_effort_on_mislabeled_scope(self):
        task = ws.read(self.root, test_relay.flow.TASK)
        task["packages"][0]["paths"] = ["access/permissions.py"]
        ws.save(self.root, test_relay.flow.TASK, task)
        self.do("e1")
        self.install()
        args = ["--skill", "documentation", "--signal", "routine"]
        assessed = self.do("models", "assess", *args)
        self.assertEqual(assessed, self.do("status", "--brief")["escalation"])
        self.assertEqual(assessed["risk"], "critical")
        self.assertEqual(assessed["skill"], "security")
        self.assertEqual(assessed["min_effort"], "high")
        self.invoke.assert_not_called()
        self.assertEqual(self.do("models", "auto", *args, "--min-effort", "ultra")["status"], "pending")
        self.assertFalse(any(args[1] == "launch" for args in self.calls))
        work = self.do("models", "auto", *args)
        self.assertEqual(work["status"], "launched")
        self.assertEqual(work["choice"]["provider"], "anthropic")
        self.assertIn("--effort", self.calls[-1])
        self.assertEqual(self.calls[-1][self.calls[-1].index("--effort") + 1], "xhigh")
        brief = self.cli("models", "brief", session=work["session"])
        self.assertEqual(brief["packet"]["skill"], "security")
        self.assertNotIn("permissions.py", json.dumps(brief))

    def test_research_assessment_matches_selection_and_bounded_request(self):
        self.install()
        name = ws.CACHE + "study.json"
        ws.save(self.root, name, json.loads((TOP / "examples/study.json").read_bytes()))
        args = ["--research", name, "--skill", "documentation", "--signal", "routine"]
        assessment = self.do("models", "assess", *args)
        self.invoke.assert_not_called()
        for command in ("choose", "auto"):
            response = self.do("models", command, *args)
            self.assertEqual(assessment, {k: response[k] for k in assessment})
            self.assertEqual(response["choice"]["agent"], "claude")
        packet = self.cli("models", "brief", session=response["session"])["packet"]
        self.assertEqual((packet["risk"], packet["skill"]), ("critical", "research"))
        self.assertNotIn("study.json", json.dumps(packet))
        self.assertNotIn("Synthetic exercise", json.dumps(self.calls))

    def test_routine_default_and_environment_repair_cause_no_probe_or_launch(self):
        self.install()
        self.assertEqual(self.do("models", "auto")["reason"], "routine")
        reply = self.do(*self.args, "--signal", "invariant", "--signal", "environment")
        self.assertEqual((reply["reason"], reply["risk"]), ("repair-environment", "critical"))
        self.assertEqual(self.cli("models", "report")["attempts"], 0)
        self.invoke.assert_not_called()

    def test_wrong_effective_provider_keeps_hold_and_no_repeat(self):
        self.install()

        def replies(*args):
            data = self.rpc(*args)
            if args[3] == "launch":
                data["launch"] = {"effective": dict(model="claude-example", agent="claude",
                                                     provider="openai", effort="xhigh")}
            return data

        self.invoke.side_effect = replies
        self.assertIn("UNKNOWN", self.do(*self.args, fail=True))
        self.assertEqual(self.cli("models", "report")["usage"]["task_held_count"], 1)
        self.do("models", "assess", fail=True)
        self.do(*self.args, fail=True)
        self.assertEqual(sum(args[1] == "launch" for args in self.calls), 1)

    def test_bounded_launch_brief_no_repeat_and_cost_accounting(self):
        self.install()
        pick = self.do("models", "choose", "--role", "advisor", "--skill", "architecture")
        self.assertEqual(pick["choice"]["provider"], "anthropic")
        self.assertEqual(len(self.calls), 2)
        work = self.do(*self.args)
        self.assertEqual(work["status"], "launched")
        self.assertFalse(work["admission"])
        self.assertIn("claude-example", self.calls[-1])
        self.assertNotIn("Return one", " ".join(self.calls[-1]))
        self.assertLessEqual(len(self.calls[-1][-1].encode()), 320)
        self.assertEqual(self.do(*self.args)["reason"], "prior-operation-open")
        brief = self.cli("models", "brief", session=work["session"])
        self.assertEqual(brief["packet"]["requirements"], ["R-1"])
        self.cli(*self.args, session=work["session"], fail=True)
        self.assertEqual(self.cli("models", "report")["usage"]["parallel_premium"], 1)
        self.do("archive", "--task", "T1", "--reason", "finished", fail=True)
        self.finish(work["operation"])
        self.finish(work["operation"])
        self.finish(work["operation"], "40", fail=True)
        self.do(*self.args, fail=True)
        self.assertEqual(sum(args[1] == "launch" for args in self.calls), 1)
        self.assertEqual(self.cli("models", "report")["usage"]["parallel_premium"], 0)

    def test_lost_reply_requires_observation_and_never_relaunches(self):
        self.install()
        with patch.object(escort, "dispatch", side_effect=ValueError("timeout")):
            self.assertIn("UNKNOWN", self.do(*self.args, fail=True))
        self.do(*self.args, fail=True)
        history = self.cli("models", "report")
        self.assertEqual(history["usage"]["task_held_count"], 1)
        op = history["unresolved"][0]
        self.finish(op, fail=True)
        self.do("orca", "reconcile", "--target", history["recent"][0]["session"],
                "--outcome", "running", "--reason", "Observed the actual session")
        self.finish(op)
        self.do(*self.args, fail=True)

    def test_experimental_orchestration_uses_per_worker_preferences(self):
        self.policy["transport"] = "orchestration"
        self.policy["models"][1]["effort"] = "high"
        self.install()
        record = self.do(*self.args)
        self.assertEqual(record["verification"], "reported")
        worker = next(c for c in self.calls if c[1] == "worker-start")
        self.assertIn("high", worker)
        self.assertIn("task_test", worker)
        self.assertIn("id:W", worker)

    def test_explicit_consent_and_stale_executable(self):
        self.policy["mode"] = "manual"
        self.install()
        self.assertEqual(self.do(*self.args)["status"], "recommend")
        self.assertFalse(any(args[1] == "launch" for args in self.calls))
        Path(self.policy["executable"]).write_bytes(b"changed")
        self.do(*self.args, fail=True)
        self.assertEqual(len(self.calls), 2)

    def test_budget_blocks_expert_and_falls_back_only_if_qualified(self):
        self.policy["limits"]["premium_per_task"] = 0
        self.install()
        self.assertEqual(self.do(*self.args, "--signal", "irreversible")["status"], "pending")
        self.assertEqual(self.do(*self.args)["choice"]["provider"], "openai")

    def test_capped_gateway_with_matching_capabilities_only(self):
        self.policy.update(transport="gateway", host="terminal", allow_paid=True)
        self.policy["models"] = [self.policy["models"][1]]
        r = self.policy["models"][0]
        r.update(billing="api", cents=90)
        self.policy["limits"].update(run_cents=95, task_cents=100, project_daily_cents=100,
                                     user_daily_cents=100)
        with patch.dict(os.environ, {"ORCA_WORKTREE_PATH": "", "CODEX_THREAD_ID": ""}):
            self.install()
            capabilities = dict(hard_limit=True, idempotent=True, restricted=True, models=[r])
            with patch.object(escort, "gateway", return_value=dict(capabilities, hard_limit=False)):
                self.do(*self.args, fail=True)
            def broker(binary, msg):
                if msg["action"] == "inventory":
                    return capabilities
                self.assertNotIn("text", msg["request"])
                self.assertEqual(msg["limit_cents"], 90)
                return dict(msg, accepted=True, hard_limit=True, id=msg["request"]["id"])
            with patch.object(escort, "gateway", side_effect=broker):
                op = self.do(*self.args)["operation"]
                self.assertEqual(self.cli("models", "report")["usage"]["task_held_cents"], 90)
                self.finish(op, "65")
                self.assertEqual(self.do(*self.args, "--part", "next")["status"], "pending")

    def test_interrupted_intent_and_failed_archive(self):
        self.install()
        with patch("relay.write", side_effect=OSError("interrupted")):
            self.do(*self.args, fail=True)
        report = self.cli("models", "report")
        self.assertEqual(report["pools"]["specialist"]["used"], 1)
        self.do("archive", "--task", "T1", "--reason", "done", fail=True)
        self.do("models", "finish", "--operation", report["unresolved"][0], "--actual-cents", "0",
                "--outcome", "stopped", "--confirmed")
        self.do("archive", "--task", "T1", "--reason", "done")

    def test_moved_repository_keeps_its_unsettled_reservation(self):
        self.install()
        home, project = harness.base(self.root), harness.project_id(self.root)
        operation = "a" * 64
        history = {operation: dict(task=ws.read(self.root, ".loom/task.json")["relay"],
                                   state="reserving", session="pending", started=100)}
        harness.persist(home, project, history)
        moved = self.root.with_name("renamed")
        self.root.rename(moved)
        self.root = moved
        self.assertNotEqual(project, harness.project_id(moved))
        number = self.cli("relay", "show")["revision"]
        close = ["relay", "close", "--task", "T1", "--revision", number, "--reason", "Moved"]
        self.assertIn("models finish --task", self.do(*close, fail=True))
        self.assertIn(operation, self.cli("models", "report")["unresolved"])
        self.assertFalse(self.cli("models", "status")["bound"])
        self.do("models", "finish", "--task", "T1", "--operation", operation, "--actual-cents", "0",
                "--outcome", "stopped", "--confirmed")
        self.assertEqual(harness.records(home, project)[operation]["state"], "finished")
        self.assertEqual(self.do(*close)["closed"], "T1")
        self.assertEqual(self.calls, [])

    def close_moved(self, **options):
        number = self.cli("relay", "show", "--task", "T1")["revision"]
        return self.do("relay", "close", "--task", "T1", "--revision", number, "--reason", "Moved", **options)

    def copy_checkout(self, name="copy"):
        """Another folder with the same content, as after a restored backup. It has its own identity."""
        original, copied = self.root, self.root.with_name(name)
        shutil.copytree(original, copied, symlinks=True)
        self.root = copied
        if os.name == "nt":  # A copy gets the permissions of its new parent folder.
            self.follow_permission_advice()
        return original

    def follow_permission_advice(self):
        """Run the commands exactly as the message gives them."""
        message = self.cli("relay", "show", fail=True)
        self.assertIn("loom-lite-v1", message)
        commands = [line.strip() for line in message.splitlines()[1:] if line.strip()]
        self.assertTrue(commands, message)
        for command in commands:
            subprocess.run(command if os.name == "nt" else shlex.split(command), check=True, stdout=subprocess.DEVNULL)
        folder = relay.common(self.root)
        show = ["icacls", str(folder), "/T"] if os.name == "nt" else ["ls", "-la", str(folder)]
        rights = subprocess.run(show, capture_output=True, text=True, errors="replace").stdout
        try:
            for path in (folder, *folder.iterdir()):
                journal.check_private(path, path == folder)
        except ValueError as error:
            self.fail("\n".join([str(error), *commands, rights]))

    @unittest.skipIf(os.name == "nt", "copy_checkout checks this on Windows")
    def test_open_permissions_name_the_folder_and_the_command(self):
        folder = relay.common(self.root)
        folder.chmod(0o755)
        for path in folder.iterdir():
            path.chmod(0o644)
        self.follow_permission_advice()
        self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.cli("relay", "show")["revision"], 2)

    def test_copied_project_without_costs_can_close_its_task(self):
        for name, keep in (("first", True), ("second", False)):
            with self.subTest(original=keep):
                source = self.copy_checkout(name)
                if not keep:
                    source.rename(source.with_name("away"))
                self.assertIn("relay close", self.cli("status", fail=True))
                self.assertEqual(self.cli("models", "report")["unresolved"], [])
                self.assertEqual(self.close_moved()["closed"], "T1")
                self.root = source

    def test_copy_settles_costs_only_after_the_original_is_gone(self):
        self.install()
        operation = self.do(*self.args)["operation"]
        home, project = harness.base(self.root), harness.project_id(self.root)
        settle = ["models", "finish", "--operation", operation, "--actual-cents", "0", "--outcome", "stopped", "--confirmed"]
        original = self.copy_checkout()
        self.assertNotIn(str(original), json.dumps(self.cli("relay", "show")))
        self.assertIn("models finish --task", self.close_moved(fail=True))
        self.assertIn(operation, self.cli("models", "report")["unresolved"])
        before = harness.records(home, project)
        self.assertIn("It still exists", self.do(*settle, "--task", "T1", fail=True))
        # A damaged journal at the old place proves nothing.
        journal = next((original / ".git/loom-lite-v1").glob("*.json"))
        saved = journal.read_bytes()
        journal.write_bytes(b"{")
        self.assertIn("cannot be checked", self.do(*settle, "--task", "T1", fail=True))
        journal.write_bytes(saved)
        self.assertEqual(harness.records(home, project), before)
        # The original settles its own cost. The copy reads that from the ledger and can close.
        copied, self.root = self.root, original
        self.do(*settle)
        self.root = copied
        self.assertEqual(self.close_moved()["closed"], "T1")

    def test_restored_copy_can_settle_what_the_lost_original_left(self):
        self.install()
        operation = self.do(*self.args)["operation"]
        home, project = harness.base(self.root), harness.project_id(self.root)
        original = self.copy_checkout()
        original.rename(original.with_name("away"))
        settle = ["models", "finish", "--operation", operation, "--actual-cents", "0", "--outcome", "stopped", "--confirmed"]
        self.cli(*settle, "--task", "T1", session="stranger", fail=True)
        self.do(*settle, "--task", "T1")
        self.assertEqual(harness.records(home, project)[operation]["outcome"], "stopped")
        self.assertEqual(harness.records(home, harness.project_id(self.root)), {})
        self.assertEqual(self.close_moved()["closed"], "T1")

    def test_reconnected_disk_keeps_a_way_to_close(self):
        self.install()
        operation = self.do(*self.args)["operation"]
        home, project = harness.base(self.root), harness.project_id(self.root)
        # The same folder as recorded while the disk had another device number.
        state = relay.load(self.root, "T1")
        place, store = Path(state["cost_place"]), (self.root / ".git").stat()
        self.assertTrue(os.path.samefile(place, self.root))
        elsewhere = ws.digest(["earlier device", str(place)])
        harness.persist(home, elsewhere, harness.records(home, project))
        harness.persist(home, project, {})
        state.update(tree="0" * 64, cost_project=elsewhere, cost_store=ws.digest([store.st_dev + 1, store.st_ino]))
        state["book"]["tree"] = state["tree"]
        folder, name = relay.store(self.root, "T1")
        ws.save(folder, name, dict(state=state, digest=ws.digest(state)))
        self.cli("status", fail=True)
        self.assertIn("models finish --task", self.close_moved(fail=True))
        settle = ["models", "finish", "--task", "T1", "--operation", operation, "--actual-cents", "0",
                  "--outcome", "stopped", "--confirmed"]
        # A journal without the recorded place cannot show that the original is gone.
        older = {k: v for k, v in state.items() if k != "cost_place"}
        ws.save(folder, name, dict(state=older, digest=ws.digest(older)))
        self.assertIn("cannot be checked", self.do(*settle, fail=True))
        ws.save(folder, name, dict(state=state, digest=ws.digest(state)))
        self.do(*settle)
        self.assertEqual(harness.records(home, elsewhere)[operation]["outcome"], "stopped")
        self.assertEqual(self.close_moved()["closed"], "T1")

    def record_device_journal(self):
        """The task was opened before the volume UUID became available, even on a Mac."""
        project = harness.project_id(self.root)
        state = relay.load(self.root, "T1")
        state.update(tree=ws.checkout(self.root), cost_project=project)
        state["book"]["tree"] = state["tree"]
        folder, name = relay.store(self.root, "T1")
        ws.save(folder, name, dict(state=state, digest=ws.digest(state)))
        return project

    def test_missing_volume_id_cannot_restore_a_replaced_permission(self):
        with patch.object(ws, "volume", side_effect=lambda path, info: info.st_dev):
            former = self.record_device_journal()
            self.install()
        with patch.object(ws, "volume", return_value="new-volume"):
            self.install()
            self.assertIsNone(harness.get_profile(harness.base(self.root), former))
        with patch.object(ws, "volume", side_effect=lambda path, info: info.st_dev):
            self.assertIn("volume identity", self.do(*self.args, fail=True))
            preview = self.cli("setup", "--defaults")
            self.cli("setup", "--defaults", "--apply", "--approve", preview["approval"], fail=True)
        with patch.object(ws, "volume", return_value="new-volume"):
            preview = self.cli("setup", "--defaults")
            self.cli("setup", "--defaults", "--apply", "--approve", preview["approval"])
        with patch.object(ws, "volume", side_effect=lambda path, info: info.st_dev):
            self.assertFalse(self.do("models", "status")["bound"])
            self.assertEqual(self.do(*self.args)["reason"], "current-session-only")
        self.invoke.assert_not_called()

    def test_a_shared_task_of_an_earlier_version_continues(self):
        with patch.object(ws, "volume", side_effect=lambda path, info: info.st_dev):
            before = self.record_device_journal()
            self.install()
            operation = self.do(*self.args)["operation"]
        with patch.object(ws, "volume", return_value="volume"):
            self.assertNotEqual(harness.project_id(self.root), before)
            self.assertEqual(harness.accounts(self.root), (harness.project_id(self.root), before))
            self.do("status")
            self.assertIn("still exists", self.close_moved(fail=True))
            self.do("models", "finish", "--operation", operation, "--actual-cents", "7", "--outcome", "stopped", "--confirmed")
            home = harness.base(self.root)
            self.assertEqual(harness.records(home, before)[operation]["outcome"], "stopped")
            # The limits of the user stay in force without a new approval, also for a launch through Orca.
            self.assertTrue(self.do("models", "status")["bound"])
            self.assertEqual(harness.governing(home, self.root), harness.get_profile(home, before))
            self.assertIn("earlier version", self.do(*self.args, fail=True))
            with patch.object(orca, "probe", side_effect=AssertionError("No launch")):
                self.assertIn("No unmetered dispatch", self.do(
                    "orca", "dispatch", "--bin", self.policy["executable"], "--target", "maker", "--apply", fail=True))
            self.install()
            self.assertEqual(harness.governing(home, self.root), harness.get_profile(home, harness.project_id(self.root)))
            self.assertIn("earlier version", self.do(*self.args, fail=True))
            task = relay.load(self.root, "T1")["task"]["relay"]
            self.assertEqual(spend.summary(home, harness.accounts(self.root), task)["project_daily_cents"], 7)
            # The journal takes over the new identity, and every step of the shared cycle keeps working.
            self.do("e1")
            self.assertEqual(relay.load(self.root, "T1")["tree"], ws.checkout(self.root))
            self.do("relay", "offer", "--reason", "quota")

    def test_costs_of_a_deleted_worktree_can_be_settled(self):
        self.install()
        self.link()
        operation = self.do(*self.args)["operation"]
        self.take(self.do("relay", "offer", "--reason", "quota")["revision"])
        settle = ["models", "finish", "--operation", operation, "--actual-cents", "0", "--outcome", "stopped", "--confirmed",
                  "--task", "T1"]
        self.assertIn("still exists", self.cli(*settle, session="other", fail=True))
        self.git("worktree", "remove", "--force", str(self.b))

        def close(**options):
            number = self.cli("relay", "show", "--task", "T1")["revision"]
            return self.cli("relay", "close", "--task", "T1", "--revision", number, "--reason", "Deleted", session="other", **options)

        self.assertIn("models finish --task", close(fail=True))
        self.cli(*settle, session="maker", fail=True)
        self.assertEqual(self.cli(*settle, session="other")["status"], "finished")
        self.assertEqual(close()["closed"], "T1")

    def review_candidate(self):
        self.install()
        self.assign("first", "planner")
        self.assign("second", "planner", "v2")
        self.assign("third", "advisor")
        self.do("w1")
        self.write("app.py", "def unit():return 1")
        return self.cli("plan")["candidate"]

    def test_automatic_pre_review_expires_on_reopen_without_code_changes(self):
        key = self.review_candidate()
        self.assign("ux", "product")
        self.cli("admit", "review", "--role", "product", "--candidate", key,
                 "--reviewer", "ux", "--finding", "Checked the previous zero result.", session="ux")
        session = self.do(*self.args, "--role", "technical", "--part", "pre-review")["session"]
        brief = self.cli("models", "brief", session=session)
        self.assertEqual(brief["packet"]["part"], "pre-review")
        self.assertEqual(brief["member"]["role"], "technical")
        review = ("admit", "review", "--role", "technical", "--candidate", key,
                  "--reviewer", session, "--finding", "Inspected the unit boundary before testing.")
        self.cli(*review, session=session)
        self.assertEqual(self.cli("status")["next"], "qualify")
        reopen(self.do, "The test inputs need independent confirmation.")
        self.assertEqual(self.cli("plan")["candidate"], key)
        self.assertEqual(self.cli("status")["next"], "admit review")
        self.cli("models", "brief", session=session, fail=True)
        self.cli(*review, session=session, fail=True)

    def test_previous_run_reviewer_cannot_attest_a_new_run(self):
        key = self.review_candidate()
        freeze_relay(self, key)
        self.do("qualify", "--trust", key)
        session = self.do(*self.args, "--role", "technical")["session"]
        original = self.cli("models", "brief", session=session)
        reopen(self.do, "The technical fixture needs a new run after an environment change.")
        freeze_relay(self, key, prefix="second-pass")
        run = self.do("qualify", "--trust", key)["run"]
        # Reassignment also retires the old session. Check the run binding independently.
        state = test_relay.relay.load(self.root, "T1")
        test_relay.relay.verify_dispatch(state, original["member"], original["packet"]["revision"])
        with self.assertRaises(ValueError):
            test_relay.relay.verify_dispatch(state, original["member"], run)
        self.cli("models", "brief", session=session, fail=True)
        self.cli("review", "--role", "technical", "--candidate", key, "--reviewer", session,
                 "--finding", "Independent full counterexample", session=session, fail=True)

    def test_a_specialist_who_never_started_can_be_launched_again(self):
        self.install()
        with patch.object(escort, "dispatch", side_effect=ValueError("closed host")):
            self.do(*self.args, fail=True)
        item = self.cli("models", "report")["recent"][0]
        op = self.cli("models", "report")["unresolved"][0]
        self.do(*self.args, fail=True)  # Unknown.
        self.do("orca", "reconcile", "--target", item["session"], "--outcome", "stopped", "--reason", "Host was closed")
        self.assertNotEqual(self.do(*self.args)["status"], "launched")  # Stopped, but its cost is still open.
        self.do("models", "finish", "--operation", op, "--actual-cents", "0", "--confirmed", "--outcome", "stopped")
        work = self.do(*self.args)
        self.assertNotEqual(work["operation"], op)
        self.assertNotEqual(work["session"], item["session"])
        self.finish(work["operation"])
        self.do(*self.args, fail=True)  # This one ran, so its result stands.

    def test_confirmed_running_is_not_a_failed_start_even_without_a_receipt(self):
        self.install()
        with patch.object(escort, "dispatch", side_effect=ValueError("lost response")):
            self.do(*self.args, fail=True)
        report = self.cli("models", "report")
        self.do("orca", "reconcile", "--target", report["recent"][0]["session"],
                "--outcome", "running", "--reason", "Observed the fixture worker running")
        self.do("models", "finish", "--operation", report["unresolved"][0], "--actual-cents", "0",
                "--confirmed", "--outcome", "stopped")
        with patch.object(escort, "dispatch") as launch:
            self.assertIn("already attempted", self.do(*self.args, fail=True))
            launch.assert_not_called()

    def test_a_launched_specialist_is_not_repeated_after_a_stop(self):
        self.install()
        work = self.do(*self.args)
        self.do("models", "finish", "--operation", work["operation"], "--actual-cents", "0", "--confirmed",
                "--outcome", "stopped")
        self.do(*self.args, fail=True)

    def test_confirmation_of_stopped_worker_retires_assignment(self):
        self.install()
        with patch.object(escort, "dispatch", side_effect=ValueError("timeout")):
            self.do(*self.args, fail=True)
        item = self.cli("models", "report")["recent"][0]
        self.do("orca", "reconcile", "--target", item["session"],
                "--outcome", "stopped", "--reason", "Observed no live worker")
        self.cli("models", "brief", session=item["session"], fail=True)
        self.assertEqual(self.cli("status", "--brief", session=item["session"])["relay"]["assignment"],
                         "retired")

    def test_a_launch_that_never_started_uses_no_allowance(self):
        self.policy["models"] = [self.policy["models"][1]]
        self.policy["models"][0].update(units=1, capacity=3)
        self.policy["reserve_percent"] = 0
        self.install()
        self.assertEqual(self.policy["limits"]["premium_per_task"], 2)
        for _ in range(2):
            with patch.object(escort, "dispatch", side_effect=ValueError("closed host")):
                self.do(*self.args, fail=True)
            report = self.cli("models", "report")
            self.assertEqual(report["usage"]["premium_per_task"], 1)
            op, = report["unresolved"]
            session, = [row["session"] for row in report["recent"] if row["operation"] == op]
            self.do("orca", "reconcile", "--target", session, "--outcome", "stopped", "--reason", "Host was closed")
            self.do("models", "finish", "--operation", op, "--actual-cents", "0", "--confirmed", "--outcome", "stopped")
            report = self.cli("models", "report")
            self.assertEqual((report["usage"]["premium_per_task"], *(row["used"] for row in report["pools"].values())), (0, 0))
        # These two started. One was stopped free of charge, and both still count.
        for part, outcome in (("read", "stopped"), ("write", "accepted")):
            work = self.do(*self.args, "--part", part)
            self.assertEqual(work["status"], "launched", work)
            self.do("models", "finish", "--operation", work["operation"], "--actual-cents", "0", "--confirmed",
                    "--outcome", outcome)
        reply = self.do(*self.args, "--part", "third")
        self.assertEqual((reply["status"], reply["reason"]), ("pending", "limit-reached: premium_per_task"))
        self.assertEqual([row["used"] for row in self.cli("models", "report")["pools"].values()], [2])

    def test_only_a_suitable_model_blames_a_limit(self):
        self.policy["limits"]["premium_per_task"] = 0
        self.install()
        choose = ("models", "choose", "--role", "advisor", "--skill")
        reply = self.do(*choose, "architecture", "--signal", "irreversible")
        self.assertEqual(reply["reason"], "limit-reached: premium_per_task")
        self.assertEqual(self.do(*choose, "visual", "--min-effort", "ultra")["reason"], "no-eligible-model")
        self.assertEqual(self.do(*choose, "architecture")["reason"], "capability-and-budget")

    def test_a_policy_above_the_shared_limits_names_the_command(self):
        self.install()
        self.policy["limits"]["user_daily_cents"] = 2000
        self.file.write_bytes(ws.raw(self.policy))
        preview = self.cli("setup", "--policy", self.file)
        self.assertIn("user_daily_cents 2000 is above the shared 0", preview["blocked"])
        self.assertNotIn("parallel_premium", preview["blocked"])
        text = self.cli("setup", "--policy", self.file, "--approve", preview["approval"], "--apply", fail=True)
        self.assertIn(preview["blocked"], text)
        self.assertIn("setup --ceilings PATH", text)
        self.file.write_bytes(ws.raw(dict(user_daily_cents=2000, parallel_premium=1)))
        shared = self.cli("setup", "--ceilings", self.file)["approval"]
        self.cli("setup", "--ceilings", self.file, "--approve", shared, "--apply")
        self.file.write_bytes(ws.raw(self.policy))
        self.assertNotIn("blocked", self.cli("setup", "--policy", self.file))
        self.assertTrue(self.cli("setup", "--policy", self.file, "--approve", preview["approval"], "--apply")["applied"])

    def test_calibration_binds_scope_and_ignores_fixtures(self):
        from test_benchmark import fixture
        data = fixture()
        self.write("answers.json", json.dumps(data))
        args = ["models", "calibrate", "--input", "answers.json"]
        self.cli(*args, fail=True)
        data["source"] = "imported"
        for answer in data["answers"]:
            answer["scope"] = "read" if answer["scope"] != "read" else "edit"
        self.write("answers.json", json.dumps(data))
        result = self.cli(*args)
        self.assertEqual(result["suggested_score"], 0)
        self.assertEqual(result["rules"]["passed"], 0)
        self.assertFalse(result["applied"])

    def test_ceiling_review_and_executable_race(self):
        self.install()
        self.file.write_bytes(ws.raw(dict(user_daily_cents=0, parallel_premium=0)))
        preview = self.cli("setup", "--ceilings", self.file)
        self.cli("setup", "--ceilings", self.file, "--approve", preview["approval"], "--apply")
        self.assertEqual(self.do(*self.args)["choice"]["agent"], "codex")

    def test_reject_provider_mismatch_and_wrong_worker_receipt(self):
        policy = self.policy
        policy["allow_cross_vendor"] = False
        self.assertNotIn("choice", mp.choose(
            policy, "orca", "codex", {escort.selector(r) for r in policy["models"]},
            dict(provider="anthropic", agent="codex"), "advisor", "architecture", "critical",
            [], lambda row: True, lambda row: 90))
        policy.update(transport="orchestration", allow_cross_vendor=True)
        self.install()

        def replies(*args):
            data = self.rpc(*args)
            if args[3] == "worker-start":
                data["worktreeId"] = "neighbor"
            return data
        self.invoke.side_effect = replies
        self.assertIn("UNKNOWN", self.do(*self.args, fail=True))
