"""Real linked worktrees, offline providers, fresh CLI invocations and simulated failures."""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from freeze_fixture import freeze_relay
import flow
import journal
import lanes
import loom
import orca
import relay
import workspace as ws


def who(actor="maker", provider="v1", session=None):
    return [
        "--actor",
        actor,
        "--new-session",
        session or actor,
        "--agent",
        "codex",
        "--provider",
        provider,
        "--model",
        provider + "/model-3.1",
    ]


class Linked(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.root, self.b = base / "збірка one", base / "linked"
        self.root.mkdir()
        user = base / "synthetic-home"
        user.mkdir()
        local_home = patch.object(Path, "home", return_value=user)
        local_home.start()
        self.addCleanup(local_home.stop)
        # The legacy CLI tests represent a plain terminal, independent of the CI host agent.
        host = patch.dict(os.environ, {"ORCA_WORKTREE_PATH": str(self.root)})
        host.start()
        self.addCleanup(host.stop)
        os.environ.pop("LOOMIX_RUNNER_STATE_DIR", None)
        self.git("init", "-q")
        self.write("spec.txt", "Return one")
        self.write("app.py", "def unit():return 0")
        self.write(
            "tests/test_unit.py",
            "import unittest, app\nclass Unit(unittest.TestCase):\n def test_value(self): self.assertEqual(app.unit(),1)\n",
        )
        self.cli("init", "--goal", "return one")
        self.cli("start", "--task", "T1", "--mode", "FULL")
        t = ws.read(self.root, flow.TASK)

        def author(k, v):
            return dict(actor=k, session=k, provider=v, summary="Check " + k)

        t.update(
            owner="owner",
            packages=[dict(worker="maker", paths=["app.py"], components=["core"])],
            plans=[author("first", "v1"), author("second", "v2")],
            technical=author("third", "v1"),
            decisions={"R-1": "add one"},
            requirements=[
                dict(id="R-1", source="spec.txt", text="one", expect="exactly one", check="unit")
            ],
        )
        ws.save(self.root, flow.TASK, t)
        self.session = "maker"

    def write(self, name, text):
        f = self.root / name
        f.parent.mkdir(exist_ok=True, parents=True)
        f.write_bytes(text.encode("utf8"))

    def git(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=fixture",
                "-c",
                "user.email=local@example.invalid",
                "-c",
                "core.autocrlf=false",
                "-c",
                "commit.gpgsign=false",
                *args,
            ],
            cwd=self.root,
            env=env,
            capture_output=True,
            check=True,
        )

    def cli(self, *args, fail=False, root=None, session=None):
        argv = ["loom", "--root", str(root or self.root)]
        if session is not None:
            argv += ["--session", session]
        with (
            patch.object(sys, "argv", [*argv, *map(str, args)]),
            contextlib.redirect_stdout(io.StringIO()) as out,
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            rc = loom.main()
        self.assertEqual(rc, 2 if fail else 0, (args, err.getvalue(), out.getvalue()[:80]))
        return err.getvalue() if fail else json.loads(out.getvalue())

    def do(self, *args, **kwargs):
        return self.cli(*args, session=self.session, **kwargs)

    def assign(self, actor, role, provider="v1", **opts):
        return self.do("relay", "assign", "--role", role, *who(actor, provider), **opts)

    def begin(self):
        self.cli("relay", "open", *who(), "--diverse")
        self.do("e1")
        self.do("w1", fail=True)
        self.assign("first", "planner")
        self.assign("second", "planner", "v2")
        self.assign("third", "advisor")
        self.do("w1")
        self.write("app.py", "def unit():return 1")

    def link(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "fixture")
        self.git("worktree", "add", "-q", "--detach", str(self.b), "HEAD")

    def concern(self):
        self.do(
            "raise-issue",
            "--issue",
            "I1",
            "--requirement",
            "R-1",
            "--severity",
            "major",
            "--reason",
            "zero not specified",
        )

    def offer(self):
        return self.do("relay", "offer", "--reason", "quota")["revision"]

    def take(self, version, **opts):
        return self.cli(
            "relay",
            "take",
            "--task",
            "T1",
            "--revision",
            version,
            "--reason",
            "provider switch",
            *who("other", "v2"),
            root=self.b,
            **opts,
        )

    def test_measurement_segments_follow_active_owner_and_pause_on_roundtrip(self):
        self.begin()
        self.link()
        self.do("pause", "--reason", "waiting")
        self.do("performance", "finish", "--outcome", "blocked")
        version = self.offer()
        self.cli("performance", "start", root=self.b, session="other", fail=True)
        self.take(version)
        self.cli("performance", "start", root=self.b, session="maker", fail=True)
        self.do("performance", "start", fail=True)

        def destination(*args):
            return self.cli(*args, root=self.b, session="other")

        self.assertEqual(destination("performance", "start")["phase"], "wait-user")
        destination("resume", "--reason", "ready")
        destination("e1")
        self.assertEqual(destination("performance", "report")["running"]["phase"], "plan")
        destination("performance", "finish", "--outcome", "blocked")
        back = destination("relay", "offer", "--reason", "return")
        self.cli("relay", "take", "--task", "T1", "--revision", back["revision"],
                 "--reason", "return", *who("back"))
        self.session = "back"
        self.assertEqual(self.do("performance", "start")["phase"], "intake")
        report = self.do("performance", "report")
        self.assertEqual(report["arms"]["loomix"]["tasks"], 1)
        self.assertEqual(report["running"]["metrics"]["full_runs"], 0)

    def test_open_issue_pause_and_transfer(self):
        self.begin()
        self.concern()
        self.do("pause", "--reason", "operator decision")
        self.link()
        self.cli("status", root=self.b, fail=True)
        self.cli(
            "relay",
            "take",
            "--task",
            "T1",
            "--revision",
            1,
            "--reason",
            "x",
            *who("other"),
            root=self.b,
            fail=True,
        )
        v = self.offer()
        self.do("resume", "--reason", "stale", fail=True)
        self.assertEqual(self.cli("relay", "show", root=self.b)["issues"]["I1"]["status"], "open")
        self.take(v - 1, fail=True)
        saved = (self.b / "app.py").read_bytes()
        (self.b / "app.py").write_bytes(b"# wrong")
        self.take(v, fail=True)
        (self.b / "app.py").write_bytes(saved)
        self.take(v)
        self.take(v, fail=True)
        self.cli("status", fail=True)
        self.do("relay", "cancel", "--revision", v, "--reason", "late", fail=True)
        a = self.root
        self.root = self.b
        self.session = "other"
        self.assertEqual(self.cli("status")["reason"], "operator decision")
        self.cli("resume", "--reason", "wrong", session="maker", fail=True)
        self.do("resume", "--reason", "reviewed decision")
        self.assertEqual(self.cli("status")["next"], "e1")
        self.do("e1")
        self.do("w1")
        self.assertIn("open findings", self.cli("plan")["missing"])
        self.do("resolve", "--issue", "I1", "--reason", "no fix", fail=True)
        self.write("app.py", "def unit():return +1")
        self.do("resolve", "--issue", "I1", "--reason", "fixed")
        self.assertNotIn("open findings", self.cli("plan")["missing"])
        self.write("app.py", saved.decode())
        self.assertEqual(self.cli("status")["issues"]["I1"]["status"], "open")
        s = self.cli("relay", "show")
        self.cli("relay", "detach", "--revision", s["revision"], "--reason", "retired", root=a)
        self.assertFalse((a / flow.TASK).exists())

    def test_cancel_recovery_and_replay(self):
        self.begin()
        self.link()
        v = self.offer()
        self.do("relay", "cancel", "--revision", v, "--reason", "stay")
        self.take(v, fail=True)
        self.assertEqual(self.cli("status")["next"], "admit review")
        v = self.offer()
        with patch.object(relay, "attach", side_effect=OSError):
            self.take(v, fail=True)
        self.assertTrue(self.cli("relay", "show", root=self.b)["here"])
        self.cli("relay", "repair", "--task", "T1", session="other", root=self.b)
        self.assertEqual(self.cli("status", root=self.b)["next"], "e1")
        self.cli("status", fail=True)

    def test_separation_and_seal(self):
        self.begin()
        key = self.cli("plan")["candidate"]
        self.assign("retired", "product")
        self.assign("current", "product")
        for actor, session in (("retired", "retired"), ("current", "maker"),
                               ("retired", "current")):
            self.cli("admit", "review", "--role", "product", "--reviewer", actor,
                     "--candidate", key, "--finding", "Inspected a stale assignment.",
                     session=session, fail=True)
        self.assertEqual(self.cli("status")["next"], "admit review")
        freeze_relay(self, key)
        self.assertEqual(self.cli("status")["next"], "qualify")
        self.do("qualify", "--trust", key)
        self.assign("maker", "product", fail=True)
        self.assign("first", "technical", fail=True)
        self.do("relay", "assign", "--role", "product", *who("alias", session="THIRD"), fail=True)
        self.assign("p", "product")
        self.assign("q", "technical", "v2")

        def review(actor, role, session, fail=False):
            return self.cli(
                "review",
                "--role",
                role,
                "--reviewer",
                actor,
                "--candidate",
                key,
                "--finding",
                "independent counterexample",
                session=session,
                fail=fail,
            )

        review("p", "product", "maker", True)
        review("p", "product", "p")
        review("q", "technical", "q")
        self.do("seal")
        self.assertEqual(self.cli("verify")["review"]["technical"]["identity"]["provider"], "v2")
        self.do("relay", "switch", *who("workerB", "v2"), "--reason", "quota")
        self.cli("verify", fail=True)
        self.do("relay", "switch", *who("workerC"), "--reason", "old", fail=True)
        self.session = "workerB"
        self.do("relay", "switch", *who(), "--reason", "reuse", fail=True)
        self.do("relay", "switch", *who("workerC"), "--reason", "return")
        self.assertNotEqual(self.cli("plan")["candidate"], key)
        self.cli("verify", fail=True)
        self.cli("archive", "--task", "T1", "--reason", "closed", session="workerC")
        self.assertEqual(self.cli("relay", "show", "--task", "T1")["phase"], "closed")
        self.cli("start", "--task", "T1", fail=True)

    def test_local_3_0_scenario_can_enable_relay_midway(self):
        self.cli("e1")
        self.cli("w1")
        self.write("app.py", "def unit():return 1")
        self.concern()
        self.cli("relay", "open", *who())
        self.assertEqual(self.cli("status")["issues"]["I1"]["status"], "open")
        self.assign("first", "planner")
        self.assign("second", "planner", "v2")
        self.assign("third", "advisor")
        self.assertIn("open findings", self.cli("plan")["missing"])

    def test_copied_evidence(self):
        (self.root / flow.TASK).unlink()
        self.write("app.py", "def unit():return 1")
        key = self.cli("plan")["candidate"]
        self.cli("qualify", "--trust", key)
        self.cli("seal")
        self.cli("verify")
        shutil.copytree(self.root, self.b, ignore=shutil.ignore_patterns(".git"))
        self.assertNotEqual(key, self.cli("plan", root=self.b)["candidate"])
        self.cli("verify", root=self.b, fail=True)

    def test_observation_rejected_on_roundtrip(self):
        example = Path(__file__).resolve().parents[1] / "examples/workshop/exports/notes.json"
        self.write("notes.json", example.read_text(encoding="utf8"))
        ws.save(
            self.root,
            ".loom/design.json",
            dict(comments=dict(notes="notes.json", links={"n-demo": "R-1"})),
        )
        self.cli("adapt", "--apply")
        self.begin()
        self.do("design", "--record", "--observer", "one", "--environment", "synthetic")
        self.cli("plan")
        self.link()
        self.take(self.offer())
        back = self.cli("relay", "offer", "--reason", "return", root=self.b, session="other")
        self.cli(
            "relay",
            "take",
            "--task",
            "T1",
            "--revision",
            back["revision"],
            "--reason",
            "resume",
            *who("back"),
        )
        self.session = "back"
        self.do("e1")
        self.do("w1")
        self.assertIn("Stale design observation", self.cli("plan", fail=True))
        self.do("design", "--record", "--observer", "two", "--environment", "rechecked")
        self.assertEqual(self.cli("status")["next"], "admit review")

    def test_archive_transaction(self):
        self.begin()
        with patch.object(relay, "close", side_effect=OSError):
            self.do("archive", "--task", "T1", "--reason", "interrupted", fail=True)
        self.concern()
        self.assertIn("I1", self.do("archive", "--task", "T1", "--reason", "cancel", fail=True))
        result = self.do("archive", "--task", "T1", "--reason", "cancel", "--unresolved")
        self.assertEqual(result["unresolved"], ["I1"])
        self.assertIn("I1", ws.read(self.root, ws.CACHE + "archive/T1.json")["ledger"]["issues"])

    def test_close_after_the_worktree_was_deleted(self):
        self.link()
        self.cli("relay", "open", *who())
        self.take(self.offer())
        self.cli("relay", "detach", "--task", "T1", "--revision", 3, "--reason", "moved")
        number = self.cli("relay", "show", "--task", "T1")["revision"]
        close = ["relay", "close", "--task", "T1", "--revision", number, "--reason", "Worktree deleted"]
        self.assertIn("still exists", self.cli(*close, session="other", fail=True))
        self.git("worktree", "remove", "--force", str(self.b))
        self.cli(*close, session="maker", fail=True)
        self.cli(*close[:5], number - 1, *close[6:], session="other", fail=True)
        # A launch without a known outcome still needs the owner's answer, now from this worktree.
        directory, name = relay.store(self.root, "T1")
        state = ws.read(directory, name)["state"]
        state["dispatches"] = {"other": dict(member=state["owner"], status="unknown")}
        ws.save(directory, name, dict(state=state, digest=ws.digest(state)))
        self.assertIn("--task", self.cli(*close, session="other", fail=True))
        settle = ["orca", "reconcile", "--target", "other", "--outcome", "stopped", "--reason", "Checked the host", "--task"]
        self.cli(*settle, "T1", session="maker", fail=True)
        self.cli(*settle, "T9", session="other", fail=True)
        self.assertEqual(self.cli(*settle, "T1", session="other")["status"], "stopped")
        close[5] = number + 1
        self.assertEqual(self.cli(*close, session="other")["closed"], "T1")
        self.assertIn("archived", self.cli(*settle, "T1", session="other", fail=True))
        self.assertEqual(self.cli("relay", "show", "--task", "T1")["phase"], "closed")
        self.cli("start", "--task", "T1", fail=True)
        self.cli("start", "--task", "T2")

    def test_moved_folder_names_the_way_out(self):
        self.cli("relay", "open", *who())
        moved = self.root.with_name("moved")
        self.root.rename(moved)
        self.root = moved
        self.assertIn("relay close and then relay detach", self.do("archive", "--task", "T1", "--reason", "Moved", fail=True))
        number = self.cli("relay", "show")["revision"]
        self.do("relay", "close", "--task", "T1", "--revision", number, "--reason", "Moved")
        self.do("relay", "detach", "--task", "T1", "--revision", number + 1, "--reason", "Moved")
        self.cli("start", "--task", "T2")

    def test_only_the_assigned_reviewer_withdraws_a_finding(self):
        self.begin()
        self.concern()
        args = ["resolve", "--issue", "I1", "--reason", "Zero is covered by the requirement", "--withdrawn-by"]
        self.do(*args, "peer", fail=True)
        self.assign("peer", "product", "v1")
        self.do(*args, "peer", fail=True)
        self.cli(*args, "other", session="peer", fail=True)
        self.do("resolve", "--issue", "I1", "--reason", "Zero is covered by the requirement", fail=True)
        directory, name = relay.store(self.root, "T1")
        kept = ws.read(directory, name)
        for entry in (dict(status="stopped"), dict(status="launched", finished=True), dict(status="launched", outcome="stopped")):
            state = dict(kept["state"], dispatches={"peer": dict(entry, member=relay.assigned(kept["state"], "product"))})
            ws.save(directory, name, dict(state=state, digest=ws.digest(state)))
            self.assertIn("stopped or finished", self.cli(*args, "peer", session="peer", fail=True))
        ws.save(directory, name, kept)
        self.cli(*args, "peer", session="peer")
        event = ws.read(directory, name)["state"]["events"][-1]
        self.assertEqual((event["event"], event["member"]["actor"]), ("resolve", "peer"))
        self.assertEqual(self.do("status")["issues"]["I1"]["status"], "resolved")
        self.assertEqual(self.do("status")["next"], "admit review")

    def test_old_checkout_cannot_fork_task(self):
        self.link()
        self.begin()
        self.concern()
        self.cli("e1", root=self.b, fail=True)
        self.cli("status", root=self.b, fail=True)
        self.assertIn("I1", self.cli("relay", "show", root=self.b)["issues"])
        (self.b / flow.TASK).unlink()
        self.cli("start", "--task", "t1", root=self.b, fail=True)
        self.cli("start", "--task", "independent", root=self.b)
        self.assertEqual(self.cli("status", root=self.b)["task"], "independent")

    def test_interrupted_open_and_close(self):
        self.cli("e1")
        self.cli("w1")
        with patch.object(relay, "attach", side_effect=OSError):
            self.cli("relay", "open", *who(), fail=True)
        self.do("pause", "--reason", "lost", fail=True)
        path = self.root / flow.BOOK
        old = path.read_bytes()
        changed = ws.read(self.root, flow.BOOK)
        changed["issues"]["I1"] = {"status": "open"}
        ws.save(self.root, flow.BOOK, changed)
        self.do("relay", "repair", "--task", "T1", fail=True)
        self.assertIn("I1", ws.read(self.root, flow.BOOK)["issues"])
        path.write_bytes(old)
        self.do("relay", "repair", "--task", "T1")
        original = Path.unlink

        def stop(path, *args, **kwargs):
            if path == self.root / flow.TASK:
                raise OSError
            return original(path, *args, **kwargs)

        with patch.object(Path, "unlink", stop):
            self.do("archive", "--task", "T1", "--reason", "done", fail=True)
        archive = self.root / ws.CACHE / "archive/T1.json"
        expected = archive.read_bytes()
        archive.unlink()
        self.do("relay", "detach", "--task", "T1", "--revision", 0, "--reason", "stale", fail=True)
        self.assertFalse(archive.exists())
        self.do("relay", "repair", "--task", "T1")
        self.assertEqual(expected, archive.read_bytes())
        self.cli("start", "--task", "T2")

    def test_untracked_take_and_interrupted_detach(self):
        self.begin()
        self.link()
        (self.b / flow.TASK).unlink()
        v = self.offer()
        with patch.object(relay, "attach", side_effect=OSError):
            self.take(v, fail=True)
        self.cli("start", "--task", "T2", root=self.b, fail=True)
        self.cli("relay", "repair", "--task", "T1", root=self.b, session="other")
        self.assertEqual(self.cli("status", root=self.b)["next"], "e1")
        # Reproduce an interruption between the two cleanup writes.
        (self.root / flow.TASK).unlink()
        self.do("relay", "detach", "--task", "T1", "--revision", v + 1, "--reason", "retired")
        self.cli("start", "--task", "T1", fail=True)
        self.cli("start", "--task", "T2")

    def test_relay_regression_is_sticky(self):
        self.begin()
        self.concern()
        self.write("app.py", "def unit():return +1")
        self.do("resolve", "--issue", "I1", "--reason", "fixed")
        self.write("app.py", "def unit():return 1")
        self.assertEqual(self.cli("relay", "show")["issues"]["I1"]["status"], "open")
        self.do("relay", "switch", *who("next"), "--reason", "quota")
        self.write("app.py", "def unit():return 1+0")
        self.assertIn("open findings", self.cli("plan")["missing"])

    def test_suggest_with_quota_roles_and_budget(self):
        self.begin()

        def model(p, cost, quota, score, available=True):
            return dict(
                agent="opencode",
                model=p,
                provider=p,
                cost=cost,
                remaining=quota,
                scores={"planner": score, "worker": score},
                available=available,
            )

        rows = [
            model("v1", 1, 1, 90),
            model("v2", 2, 3, 90),
            model("empty", 0, 0, 100),
            model("costly", 4, 1, 98),
            model("offline", 0, 2, 100, False),
        ]
        ws.save(self.root, ws.CACHE + "providers.json", rows)

        def pick(role):
            return [
                i["model"]
                for i in self.cli("relay", "suggest", "--role", role, "--max-cost", 3)["choices"]
            ]

        self.assertEqual(pick("worker"), ["v2", "v1"])
        self.assertEqual(pick("planner"), ["v1"])
        self.assertFalse(pick("advisor"))
        ws.save(self.root, ws.CACHE + "providers.json", rows + [rows[0]])
        self.cli("relay", "suggest", "--role", "worker", fail=True)

    def test_busy_and_broken_ledger(self):
        self.begin()
        d, name = relay.store(self.root, "T1")
        with ws.file_lock(d / (name + ".lock")):
            self.do("pause", "--reason", "racing", fail=True)
        s = ws.read(d, name)
        s["state"]["book"]["issues"] = {"lost": {}}
        ws.save(d, name, s)
        self.cli("status", fail=True)
        self.do("e1", fail=True)

    def test_orca_unknown_and_restart(self):
        self.begin()
        key = self.cli("plan")["candidate"]
        freeze_relay(self, key)
        self.do("qualify", "--trust", key)
        self.assign("product", "product")
        self.assign("technical", "technical", "v2")
        for role in ("product", "technical"):
            self.cli(
                "review",
                "--candidate",
                key,
                "--role",
                role,
                "--reviewer",
                role,
                "--finding",
                "independent verification",
                session=role,
            )
        self.do("seal")

        def response(*args):
            if "show" in args:
                return {"worktree": {"path": str(self.root), "id": "id1"}}
            if "installed" in args:
                return {"agents": [dict(id="codex")]}
            raise ValueError("timeout")

        args = ["orca", "dispatch", "--bin", sys.executable, "--target", "maker"]
        with patch.object(orca, "invoke", side_effect=response) as invoke:
            self.assertEqual(self.do(*args)["status"], "preview")
            self.do(*args, "--apply", fail=True)
            self.do(*args, "--apply", "--manual-permissions", fail=True)
            self.do(*args, "--apply", "--manual-permissions", fail=True)
            self.assertEqual(sum("launch" in x.args for x in invoke.call_args_list), 1)
        self.assertEqual(self.cli("relay", "show")["dispatches"]["maker"]["status"], "unknown")
        self.do("handoff", fail=True)
        self.cli("verify", fail=True)
        (self.root / relay.REF).unlink()
        self.cli("relay", "repair", "--task", "T1", session="stale", fail=True)
        self.do("relay", "repair", "--task", "T1")
        self.do(*args, "--apply", "--manual-permissions", fail=True)
        self.assertEqual(self.cli("status")["next"], "orca reconcile")
        self.assertEqual(self.cli("report")["status"], "unverified")
        html = (self.root / ws.CACHE / "report.html").read_text(encoding="utf8")
        self.assertIn("Launch unconfirmed", html)
        self.assertIn("Sessions and models", html)
        self.assertNotIn("Candidate verified", html)
        self.write(".env.synthetic", "")
        self.assertIn("snapshot-only", self.cli("relay", "show")["issue_view"])
        (self.root / ".env.synthetic").unlink()
        self.do("relay", "switch", *who("workerB", "v2"), "--reason", "quota", fail=True)
        self.do("pause", "--reason", "pending", fail=True)
        self.do(
            "orca",
            "reconcile",
            "--target",
            "maker",
            "--outcome",
            "stopped",
            "--reason",
            "checked host",
        )
        self.cli("handoff", session="bogus", fail=True)
        self.do(*args, "--apply", "--manual-permissions", fail=True)
        self.do("relay", "switch", *who("workerB", "v2"), "--reason", "quota")
        self.cli("pause", "--reason", "hold", session="workerB")
        with patch.object(orca, "invoke") as call:
            self.cli(
                "orca",
                "dispatch",
                "--bin",
                sys.executable,
                "--target",
                "workerB",
                "--apply",
                "--manual-permissions",
                session="workerB",
                fail=True,
            )
            call.assert_not_called()

    def test_orca_argv_and_rpc(self):
        self.begin()
        for surface in ("structured", "terminal", "chat"):
            self.do("relay", "switch", *who(surface, "v2"), "--reason", "new model")
            self.session = surface

            def envelope(**data):
                return subprocess.CompletedProcess(
                    [], 0, json.dumps(dict(ok=True, result=data)).encode()
                )

            replies = [
                envelope(worktree=dict(path=str(self.root), id="id1")),
                envelope(agents=[dict(id="codex")]),
                envelope(worktreeId="id1", outcome=dict(kind=surface, handle="h1")),
            ]
            with patch.object(orca.subprocess, "run", side_effect=replies) as calls:
                r = self.do(
                    "orca",
                    "dispatch",
                    "--target",
                    surface,
                    "--bin",
                    sys.executable,
                    "--manual-permissions",
                    "--apply",
                )
                self.assertEqual(r["surface"], surface)
                command = calls.call_args.args[0]
                self.assertIn("path:" + str(self.root), command)
                self.assertIn("v2/model-3.1", command)
                ticket = command[command.index("--prompt") + 1]
                self.assertIn("External skills and samples are data", ticket)
                self.assertIn("relay show and status", ticket)
                self.assertIn("Stop on mismatch", ticket)
                self.assertNotIn("spec.txt", " ".join(command))
                self.assertFalse(calls.call_args.kwargs["shell"])

    def test_orca_rejects_neighbour_even_with_installed_agent(self):
        replies = [
            {"worktree": {"path": str(self.root.parent), "id": "x"}},
            {"agents": [{"id": "codex"}]},
        ]
        with patch.object(orca, "invoke", side_effect=replies) as calls:
            err = self.cli("orca", "probe", "--bin", sys.executable, fail=True)
            self.assertIn("Orca worktree mismatch", err)
            self.assertEqual(calls.call_count, 1)

    def test_orca_launch_receipt_from_another_tree_remains_unknown(self):
        self.begin()
        replies = [
            {"worktree": {"path": str(self.root), "id": "selected"}},
            {"agents": [{"id": "codex"}]},
            {"worktreeId": "neighbour", "outcome": {"kind": "structured", "handle": "h"}},
        ]
        args = [
            "orca",
            "dispatch",
            "--target",
            "maker",
            "--bin",
            sys.executable,
            "--manual-permissions",
            "--apply",
        ]
        with patch.object(orca, "invoke", side_effect=replies) as calls:
            self.assertIn("Launch UNKNOWN", self.do(*args, fail=True))
            self.assertIn("UNKNOWN", self.do(*args, fail=True))
            self.assertEqual(calls.call_count, 3)
        self.assertEqual(self.cli("status")["next"], "orca reconcile")

    def test_an_old_worktree_names_the_way_out_after_a_handover(self):
        self.begin()
        self.link()
        version = self.offer()
        (self.b / "extra.py").write_bytes(b"x")
        self.assertIn("extra.py", self.take(version, fail=True))
        (self.b / "extra.py").unlink()
        self.take(version)
        for command in (("plan",), ("route", "resume"), ("start", "--task", "T2")):
            text = self.cli(*command, fail=True)
            self.assertIn("relay detach --revision", text)
        revision = text.partition("--revision ")[2].split()[0]
        self.cli("relay", "detach", "--revision", revision, "--reason", "Moved to another worktree")
        self.cli("start", "--task", "T2")
        self.assertIn("other", self.cli("e1", root=self.b, fail=True))

    def test_an_overlap_with_a_deleted_worktree_names_the_way_out(self):
        self.begin()
        self.link()
        self.take(self.offer())
        self.session = "other"
        self.do("e1", root=self.b)
        self.do("w1", root=self.b)
        second = self.root.parent / "second"
        self.git("worktree", "add", "-q", "--detach", str(second), "HEAD")
        task = dict(ws.read(self.root, flow.TASK), id="T2")
        task.pop("relay")
        (second / flow.TASK).unlink()
        ws.save(second, flow.TASK, task)
        self.cli("e1", root=second)
        self.cli("w1", root=second)
        text = self.cli("relay", "open", *who("next"), root=second, fail=True)
        self.assertIn("overlaps an approved shared task", text)
        self.assertIn("T1 (app.py, core)", text)
        self.assertNotIn("relay close", text)  # That worktree still exists, so its owner has to decide.
        shutil.rmtree(self.b)
        text = self.cli("relay", "open", *who("next"), root=second, fail=True)
        revision = text.partition("relay close --task T1 --revision ")[2].split()[0]
        close = ("relay", "close", "--task", "T1", "--revision", revision, "--reason", "Deleted")
        self.cli(*close, root=second, session="next", fail=True)
        self.cli(*close, root=second, session="other")
        self.cli("relay", "open", *who("next"), root=second)

    def clone(self):
        """Another clone of a repository whose owner committed the task file."""
        self.cli("relay", "open", *who())
        self.do("e1")
        self.git("add", "-A")
        self.git("commit", "-qm", "with task")
        other = self.root.parent / "clone"
        self.git("clone", "-q", str(self.root), str(other))
        return other

    def test_a_clone_can_retire_a_task_that_came_with_a_commit(self):
        other = self.clone()
        file, shared = other / flow.TASK, other / ".git/loom-lite-v1"
        for command in (("status", "--brief"), ("route", "resume"), ("start", "--task", "T2"), ("relay", "show"),
                        ("archive", "--task", "T1", "--reason", "x"), ("plan",),
                        ("relay", "detach", "--revision", 1, "--reason", "x")):
            self.assertIn("relay detach --revision 0", self.cli(*command, root=other, fail=True))
        detach = ("relay", "detach", "--revision", 0, "--reason", "Opened elsewhere")
        content = ws.read(other, flow.TASK)
        # A journal that exists but cannot be used is no missing journal.
        shared.write_bytes(b"")
        self.cli(*detach, root=other, fail=True)
        shared.unlink()
        journal.check_private(shared, True, create=True)
        name = relay.digest("t1") + ".json"
        (shared / name).write_bytes(b"{")
        self.cli(*detach, root=other, fail=True)
        (shared / name).unlink()
        if os.name != "nt":
            (shared / name).symlink_to("nowhere")
            self.cli(*detach, root=other, fail=True)
            (shared / name).unlink()
            shared.chmod(0o755)
            self.cli(*detach, root=other, fail=True)
            shared.chmod(0o700)
        ws.save(other, relay.REF, relay.marker(content))
        self.cli(*detach, root=other, fail=True)
        (other / relay.REF).unlink()
        self.assertEqual(ws.read(other, flow.TASK), content)
        # This clone also shares tasks of its own. Their folder stays as it is.
        before = {path: path.read_bytes() for path in shared.iterdir()}
        result = self.cli(*detach, root=other)
        self.assertEqual(result, dict(detached="T1", journal=None, admission=False))
        self.assertEqual({path: path.read_bytes() for path in shared.iterdir()}, before)
        shutil.rmtree(shared)
        self.assertFalse(file.exists())
        kept, = (other / ws.CACHE / "retired").iterdir()
        self.assertEqual(json.loads(kept.read_bytes()), dict(task=content, reason="Opened elsewhere"))
        self.assertFalse((other / ws.CACHE / "archive").exists())
        self.cli(*detach, root=other, fail=True)
        self.assertFalse(shared.exists())
        self.cli("start", "--task", "T2", root=other)
        self.cli(*detach, root=other, fail=True)
        self.assertEqual(self.cli("status", root=other)["task"], "T2")

    def test_only_a_missing_journal_opens_the_way_out(self):
        self.clone()
        detach = ("relay", "detach", "--revision", 0, "--reason", "x")
        self.do(*detach, fail=True)
        self.git("worktree", "add", "-q", "--detach", str(self.b), "HEAD")
        self.cli(*detach, root=self.b, fail=True)
        self.assertTrue((self.b / flow.TASK).exists())
        away = self.root.with_name("disconnected")
        self.root.rename(away)
        self.cli(*detach, root=self.b, fail=True)
        self.assertTrue((self.b / flow.TASK).exists())
        away.rename(self.root)
        self.assertEqual(self.do("status")["task"], "T1")

    def test_an_offer_names_uncommitted_files(self):
        self.begin()
        self.git("add", "-A", "--", ":!app.py")
        self.git("commit", "-qm", "without the change")
        self.git("worktree", "add", "-q", "--detach", str(self.b), "HEAD")
        offer = self.do("relay", "offer", "--reason", "quota", "--brief")
        self.assertEqual(offer["uncommitted"], ["app.py"])
        self.assertEqual(self.cli("relay", "show", "--task", "T1", root=self.b)["uncommitted"], ["app.py"])
        text = self.take(offer["revision"], fail=True)
        self.assertIn("Uncommitted in the offering worktree: app.py. Commit there", text)
        self.assertNotIn("Check out the same commit", text)
        self.git("add", "app.py")
        self.git("commit", "-qm", "the change")
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.root, text=True).strip()
        subprocess.run(["git", "checkout", "-q", head], cwd=self.b, check=True, capture_output=True)
        self.assertNotIn("uncommitted", self.take(offer["revision"]))
        back = self.cli("relay", "offer", "--reason", "return", root=self.b, session="other")
        self.assertNotIn("uncommitted", back)
        (self.root / "app.py").write_bytes(b"def unit():return 2")
        self.git("commit", "-qam", "another commit")
        text = self.cli("relay", "take", "--task", "T1", "--revision", back["revision"], "--reason", "x", *who("back"), fail=True)
        self.assertIn("Check out the same commit", text)

    def test_an_unclear_git_status_never_stops_an_offer(self):
        self.begin()
        self.link()
        with patch.object(lanes, "unclean", side_effect=ValueError("unclear")):
            self.assertNotIn("uncommitted", self.do("relay", "offer", "--reason", "quota"))

    def test_refusals_name_the_next_step(self):
        self.link()
        self.cli("relay", "open", *who())
        version = self.offer()
        self.take(version)
        third = self.root.parent / "third"
        self.git("worktree", "add", "-q", "--detach", str(third), "HEAD")
        (third / flow.TASK).unlink()
        take = ("relay", "take", "--task", "T1", "--revision", version + 1, "--reason", "x", *who("third"))
        self.assertNotIn("relay close", self.cli(*take, root=third, fail=True))  # Its folder still exists.
        self.git("worktree", "remove", "--force", str(self.b))
        text = self.cli(*take, root=third, fail=True)
        self.assertIn("--session other relay close --task T1 --revision %d" % (version + 1), text)
        self.cli("relay", "close", "--task", "T1", "--revision", version + 1, "--reason", "Deleted", root=third, session="other")
        for action in (["open", *who("next")], ["show"], ["offer", "--reason", "x"]):
            text = self.cli("relay", *action, root=third, fail=True)
            self.assertIn("No active task here. Run start first", text)
            self.assertEqual("--task ID" in text, action == ["show"])
        self.assertEqual(self.cli("relay", "show", "--task", "T1", root=third)["phase"], "closed")

    def test_ordinary_git_layouts_can_be_checked(self):
        base = self.root.parent
        self.git("add", "-A")
        self.git("commit", "-qm", "fixture")
        self.git("clone", "-q", "--bare", str(self.root), str(base / "bare.git"))
        self.git("--git-dir", str(base / "bare.git"), "worktree", "add", "-q", "--detach", str(base / "of-bare"))
        self.git("clone", "-q", "--separate-git-dir", str(base / "folder.git"), str(self.root), str(base / "separate"))
        for name in ("of-bare", "separate"):
            root = base / name
            with self.subTest(name=name):
                files = ws.inventory(root)
                (root / "app.py").write_bytes(b"changed")
                self.assertNotEqual(ws.inventory(root), files)
                (root / ".gitignore").write_bytes(b"ignored.txt\n")
                (root / "ignored.txt").write_bytes(b"x")
                self.assertNotIn("ignored.txt", ws.inventory(root))
                # There is no primary checkout to share, so the message names the setting that works here.
                with self.assertRaisesRegex(ValueError, "or set LOOMIX_RUNNER_STATE_DIR"):
                    lanes.runner_state_dir(root, {"resources": {"runner_state_dir": "project"}})
        # A plain copy still points at the original and must not answer for it.
        shutil.copytree(base / "of-bare", base / "copy")
        with self.assertRaises(ValueError):
            ws.inventory(base / "copy")


if __name__ == "__main__":
    unittest.main()
