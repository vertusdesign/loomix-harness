"""Real linked Git trees and operator-free checks. No host credentials or network."""

from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
CLI = [sys.executable, "-I", "-B", str(ROOT / "scripts/loomix.py")]
import parallel
import workspace as ws


CHECK = """from pathlib import Path
import json, time
local = Path(".loom/local")
if (local/"block").exists():
    (local/"entered").touch()
    for _ in range(1200):
        if (local/"release").exists(): break
        time.sleep(.05)
    else: raise SystemExit(1)
print(json.dumps(dict(passed=1, failed=0, skipped=0)))
"""


class Coordination(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()
        self.target = self.base / "private target"
        self.target.mkdir()
        self.root = self.base / "feature"
        self.peer = self.base / "independent check"
        self.git("init", "-q")
        (self.target / "check.py").write_text(CHECK)
        self.cli("init", "--goal", "verify", root=self.target)
        path = self.target / ".loom/project.json"
        cfg = json.loads(path.read_bytes())
        cfg["checks"] = [dict(id="local", argv=["{python}", "-I", "check.py"],
                              covers=self.cli("plan", root=self.target)["obligations"])]
        path.write_text(json.dumps(cfg))
        self.git("add", "-A")
        self.git("commit", "-qm", "initial")
        for tree in (self.root, self.peer):
            self.git("worktree", "add", "-q", "--detach", str(tree), "HEAD")

    def git(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        subprocess.run(["git", "-c", "user.name=Tester", "-c", "user.email=user@example.invalid",
                        "-c", "core.autocrlf=false", *args], cwd=self.target, env=env,
                       capture_output=True, check=True, timeout=20)

    def cli(self, *args, root=None, observations=None, fail=False):
        data = None if observations is None else json.dumps(observations).encode()
        result = subprocess.run([*CLI, "--root", str(root or self.root), *args],
                                input=data, capture_output=True, timeout=20)
        self.assertNotIn(b"Traceback", result.stderr)
        if fail:
            self.assertEqual(result.returncode, 2)
            self.assertNotIn(b"private target", result.stderr)
            return
        self.assertEqual(result.returncode, 0, (args, result.stderr))
        return json.loads(result.stdout)

    def observe(self, *facts, extra=()):
        report = self.cli("parallel", "--observe", *extra, observations=list(facts))
        self.assertNotIn("private target", json.dumps(report))
        self.assertNotIn("independent check", json.dumps(report))
        self.assertFalse(report["admission"])
        return report

    def test_stopped_chat_and_surviving_native_check(self):
        check = dict(session="ended", effect="check", tree=str(self.peer))
        active = dict(check, session="active")
        wait = ["--wait-sessions"]
        self.assertEqual(self.observe(check, extra=wait)["local"], "continue-isolated")
        self.assertEqual(self.observe(active, extra=wait)["local"], "wait-sessions")
        self.assertEqual(self.observe(active)["local"], "continue-isolated")
        self.assertEqual(self.observe(dict(check, session="unknown"), extra=wait)["local"], "verify-sessions")
        self.assertEqual(self.cli("parallel", *wait)["local"], "verify-sessions")
        self.assertEqual(self.observe(dict(check, tree=str(self.root)))["local"], "use-another-tree")
        writer = dict(session="ended", effect="shared", tree=str(self.peer))
        self.assertEqual(self.observe(writer, check)["integration"], "hold")
        self.assertEqual(self.observe(check, writer)["integration"], "hold")
        self.assertEqual(self.observe(dict(check, tree=str(self.target)),
                                      extra=["--target", str(self.target)])["integration"], "hold")

    def test_unicode_worktree_cannot_start_a_duplicate_shared_task(self):
        tree = self.base / "QA\u00a0tests"
        self.git("worktree", "add", "-q", "--detach", str(tree), "HEAD")
        self.cli("start", "--task", "C1")
        self.cli("relay", "open", "--actor", "maker", "--new-session", "S1", "--provider", "v1",
                 "--agent", "codex", "--model", "v1/local")
        self.cli("start", "--task", "C1", root=tree, fail=True)
        view = self.observe(dict(session="ended", effect="check", tree=str(tree)))
        self.assertEqual(view["other_checks"], 1)

    def test_incomplete_evidence_never_clears_integration(self):
        fact = dict(session="ended", effect="check", tree=str(self.peer))
        for row in [dict(fact, tree=str(self.base)), dict(fact, effect="unknown"),
                    dict(fact, tree="."), dict(fact, tree=None)]:
            self.assertEqual(self.observe(row)["integration"], "hold")
        for item in (dict(fact, note="private target"), dict(fact, session="idle-guess"),
                     dict(fact, effect="allow"), 7):
            self.cli("parallel", "--observe", observations=[item], fail=True)
        self.cli("parallel", "--observe", observations=[fact] * 65, fail=True)
        self.cli("parallel", "--tearget", str(self.target), fail=True)
        self.cli("parallel", "--observe", observations=[dict(fact, complete="yes")], fail=True)
        self.assertEqual(self.cli("parallel", root=self.base)["local"], "inspect-scope")
        fake = self.base / "copied pointer"
        fake.mkdir()
        fact["tree"] = str(fake)
        (fake / ".git").write_bytes((self.peer / ".git").read_bytes())
        self.assertEqual(self.observe(fact)["local"], "inspect-scope")
        self.cli("parallel", "--target", str(fake), fail=True)
        (fake / ".git").write_bytes(b"gitdir: " + b"x" * 16384)
        self.assertEqual(self.observe(fact)["local"], "inspect-scope")

    def test_orphan_is_not_live_and_an_unrelated_snapshot_cannot_resolve_it(self):
        folder = parallel.directory(self.root, True)
        stale = folder / (ws.checkout(self.peer) + ".check." + "a" * 32)
        stale.write_bytes(b"1")
        with parallel.reader(stale) as another_observer:
            self.assertFalse(parallel.writer_present(another_observer))
            report = self.cli("parallel")
            self.assertEqual(report["orphaned"], 1)
            self.assertEqual(report["integration"], "hold")
        with ws.file_lock(self.peer / "unrelated.lock"):
            view = self.cli("parallel")
            self.assertEqual(view["orphaned"], 1)
            self.assertNotIn("other_checks", view)
            self.assertEqual(view["local"], "inspect-scope")
            done = dict(session="ended", effect="none", tree=str(self.target))
            self.assertEqual(self.observe(done)["integration"], "hold")
            self.assertEqual(self.observe(dict(done, tree=str(self.peer)))["local"], "continue-isolated")
        self.assertTrue(stale.exists())

    def test_reader_cannot_leave_a_false_orphan_when_the_producer_finishes(self):
        with ExitStack() as observers:
            with parallel.activity(self.peer):
                folder = parallel.directory(self.root, False)
                marker, = folder.iterdir()
                handle = observers.enter_context(parallel.reader(marker))
                self.assertTrue(parallel.writer_present(handle))
            self.assertFalse(parallel.writer_present(handle))
        self.assertEqual(list(folder.iterdir()), [])
        self.assertEqual(list(parallel.signals(self.root)), [])

    def test_early_reader_cannot_prevent_publication(self):
        folder = parallel.directory(self.root, True)
        path = folder / (ws.checkout(self.peer) + ".check." + "b" * 32)
        path.touch()
        with parallel.reader(path) as early:
            self.assertFalse(parallel.writer_present(early))
            with ws.file_lock(path) as owner:
                owner.write(b"1")
                owner.flush()
                self.assertTrue(parallel.writer_present(early))
                self.assertEqual(self.cli("parallel")["other_checks"], 1)

    def test_stopped_wrapper_with_surviving_check_requires_complete_tree_evidence(self):
        code = ("import sys, os; from pathlib import Path; sys.path.insert(0, sys.argv[1]); "
                "import parallel; owner = parallel.activity(Path(sys.argv[2])); "
                "owner.__enter__(); os._exit(10)")
        child = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(ROOT / "scripts"),
                                str(self.peer)], timeout=15)
        self.assertEqual(child.returncode, 10)
        args = ["--wait-sessions", "--target", str(self.target)]
        check = dict(session="ended", effect="check", tree=str(self.peer))
        verified = dict(check, complete=True)
        self.assertEqual(self.observe(check, extra=args)["local"], "inspect-scope")
        self.assertEqual(self.observe(dict(verified, tree=str(self.target)), extra=args)["local"],
                         "inspect-scope")
        report = self.observe(verified, extra=args)
        self.assertEqual((report["local"], report["integration"]), ("continue-isolated", "recheck"))
        self.assertEqual(report["other_checks"], 1)
        self.assertEqual(self.observe(verified, dict(check, effect="shared"), extra=args)["integration"],
                         "hold")
        self.assertEqual(self.observe(dict(verified, session="active"), extra=args)["local"],
                         "wait-sessions")
        self.assertEqual(self.observe(check, extra=args)["local"], "inspect-scope")

    def leave(self, tree, effect="check", letter="c"):
        """A command that was killed leaves its marker without a lock."""
        path = parallel.directory(self.root, True) / (ws.checkout(tree) + "." + effect + "." + letter * 32)
        path.write_bytes(b"1")
        return path

    def test_a_complete_check_clears_the_leftovers_of_its_own_tree(self):
        mine, shared, other = self.leave(self.peer), self.leave(self.peer, "shared"), self.leave(self.target)
        empty = self.leave(self.peer, letter="d")
        empty.write_bytes(b"")
        live = self.leave(self.peer, letter="e")
        key = self.cli("plan", root=self.peer)["candidate"]
        with live.open("a+b") as owner:
            owner.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(owner.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(owner.fileno(), fcntl.LOCK_EX)
            self.cli("test", "--trust", key, root=self.peer)
            self.assertFalse(mine.exists())
            self.assertTrue(all(path.exists() for path in (shared, other, empty, live)))
        check = self.peer / "check.py"
        check.write_text(CHECK.replace("failed=0", "failed=1"))
        self.cli("adapt", "--apply", root=self.peer)
        key = self.cli("plan", root=self.peer)["candidate"]
        self.cli("test", "--trust", key, root=self.peer, fail=True)
        self.assertTrue(live.exists())

    def test_a_deleted_tree_keeps_no_hold_unless_it_may_return(self):
        gone, kept = self.leave(self.peer), self.leave(self.target)
        away = self.base / "away"
        self.git("worktree", "lock", str(self.peer))
        self.peer.rename(away)
        key = self.cli("plan")["candidate"]
        self.cli("test", "--trust", key)
        self.assertTrue(gone.exists())  # Perhaps a disk that is not connected.
        away.rename(self.peer)
        self.git("worktree", "unlock", str(self.peer))
        self.cli("test", "--trust", key)
        self.assertTrue(gone.exists())
        self.git("worktree", "remove", "--force", str(self.peer))
        self.assertEqual(self.cli("parallel")["orphaned"], 2)
        self.cli("test", "--trust", key)
        self.assertFalse(gone.exists())
        self.assertTrue(kept.exists())
        self.cli("test", "--trust", self.cli("plan", root=self.target)["candidate"], root=self.target)
        self.assertNotIn("orphaned", self.cli("parallel"))

    def test_mixed_operations_respect_task_pause_and_cleanup(self):
        self.cli("start", "--task", "C1")
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            with parallel.activity(self.peer), parallel.activity(self.target, "shared"):
                for args in [("status", "--brief"), ("route", "resume")]:
                    view = self.cli(*args)["parallel"]
                    self.assertEqual(view["other_checks"], 1)
                    self.assertEqual(view["shared"], 1)
                    self.assertEqual(view["integration"], "hold")
                self.cli("pause", "--reason", "operator")
                for args in [("status", "--brief"), ("route", "resume")]:
                    self.assertNotIn("parallel", self.cli(*args))
                raise RuntimeError("interrupted")
        self.assertEqual(list(parallel.signals(self.root)), [])
        self.assertTrue(self.cli("status", "--brief")["paused"])

    def test_advancing_and_switching_target_forces_fresh_integration(self):
        target = ["--target", str(self.target)]
        token = self.observe(extra=target)["base"]
        self.assertEqual(self.observe(extra=[*target, "--base", token])["integration"], "recheck")
        self.git("checkout", "-qb", "another")
        self.assertEqual(self.observe(extra=[*target, "--base", token])["integration"], "reintegrate")
        new = self.observe(extra=target)["base"]
        self.git("commit", "--allow-empty", "-qm", "advance")
        self.assertEqual(self.observe(extra=[*target, "--base", new])["integration"], "reintegrate")
        with parallel.activity(self.target):
            guarded = self.observe(extra=[*target, "--base", new])
            self.assertTrue(guarded["base_changed"])
            self.assertEqual(guarded["integration"], "hold")
        self.cli("parallel", "--base", new, fail=True)

    def test_real_background_check_is_not_a_global_barrier(self):
        initial = self.cli("plan")
        key = initial["candidate"]
        self.cli("qualify", "--trust", key)
        sealed = self.cli("seal")["seal"]
        # Our own qualification updates feedback. Only a peer will run after this point.
        before_peer = self.cli("plan")
        self.assertEqual(before_peer["feedback"]["qualifications"], 1)
        self.assertEqual(before_peer["feedback"]["reason"], "existing-evidence")
        self.assertEqual(before_peer, dict(initial, feedback=before_peer["feedback"]))
        local = self.peer / ".loom/local"
        local.mkdir(exist_ok=True)
        (local / "block").touch()
        peer_key = self.cli("plan", root=self.peer)["candidate"]
        child = subprocess.Popen([*CLI, "--root", str(self.peer), "qualify", "--trust", peer_key],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(400):
                if (local / "entered").exists() or child.poll() is not None:
                    break
                time.sleep(.025)
            self.assertTrue((local / "entered").exists())
            for args in [("plan",), ("plan", "--brief"), ("route", "change")]:
                view = self.cli(*args)["parallel"]
                self.assertEqual(view["other_checks"], 1)
                self.assertEqual(view["local"], "continue-isolated")
            self.assertEqual(self.cli("plan", root=self.peer)["parallel"]["local"], "use-another-tree")
            self.cli("test", "--trust", peer_key, root=self.peer, fail=True)
            self.assertEqual(self.cli("verify")["seal"], sealed)
            self.assertEqual(self.cli("plan")["candidate"], key)
            self.assertNotIn("parallel", self.cli("route", "proofread"))
            self.assertIsNone(child.poll())
        finally:
            (local / "release").touch()
            child.wait(timeout=16)
        self.assertEqual(child.returncode, 0)
        self.assertEqual(self.cli("plan"), before_peer)
        self.assertEqual(self.cli("verify")["seal"], sealed)
