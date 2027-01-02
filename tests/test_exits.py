"""Check that ordinary steps never leave a reviewed task without a way forward."""

import contextlib
import io
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "scripts"), str(Path(__file__).resolve().parent)]
import admission
import escalation
import flow
import gate
import performance
import timing
from freeze_fixture import freeze, reopen
import lanes
import loom
import test_flow
import workspace as ws


class Exits(test_flow.Work):
    # Reuse the fixture without repeating the inherited tests.
    for _name in [n for n in vars(test_flow.Work) if n.startswith("test_")]:
        locals()[_name] = None
    del _name

    def git(self, *args):
        return lanes.git(self.root, "-c", "user.name=fixture", "-c", "user.email=a@example.invalid",
                         "-c", "commit.gpgsign=false", *args)

    def repository(self):
        self.git("init", "-q")
        self.git("add", ".")
        self.git("commit", "-qm", "Base")

    def raise_issue(self, severity="major"):
        self.cli("raise-issue", "--issue", "F1", "--severity", severity, "--requirement", "R-1",
                 "--reason", "Draft looks lost")

    def commit(self, text="Reviewed"):
        self.git("add", "app.py")
        self.git("commit", "-qm", text)

    def test_commit_of_the_reviewed_files_keeps_the_acceptance(self):
        self.repository()
        self.setup_task("MICRO")
        key = self.finish(True)
        self.commit()
        self.assertEqual(self.cli("verify")["status"], "verified")
        self.assertEqual(self.cli("admit", "status")["state"], "verified")
        self.commit_nothing()
        self.assertEqual(self.cli("verify")["candidate"], key)
        # The same files on a rewritten history or another branch were not reviewed there.
        self.git("checkout", "-qb", "other")
        self.assertIn("Git changed", self.cli("verify", fail=True))
        self.git("checkout", "-q", "-")
        self.cli("verify")
        self.git("commit", "-q", "--amend", "--allow-empty", "-m", "Rewritten")
        self.cli("verify")
        self.git("reset", "-q", "--soft", "HEAD~2")
        self.git("commit", "-qm", "Reviewed again")
        self.cli("verify")
        self.source.write_bytes(b"state=2")
        self.cli("verify", fail=True)

    def commit_nothing(self):
        self.git("commit", "-q", "--allow-empty", "-m", "Note")

    def test_hidden_index_changes_do_not_carry_reviews(self):
        self.repository()
        self.setup_task("MICRO")
        self.finish(True)
        for flag in ("assume-unchanged", "skip-worktree"):
            with self.subTest(flag=flag):
                self.git("update-index", "--" + flag, "app.py")
                try:
                    self.commit_nothing()
                    self.assertEqual(self.git("show", "HEAD:app.py"), "state=0")
                    self.assertEqual(self.source.read_bytes(), b"state=1")
                    self.assertIn("Git changed", self.cli("verify", fail=True))
                    self.assertEqual(self.cli("admit", "status")["state"], "REOPEN")
                finally:
                    self.git("update-index", "--no-" + flag, "app.py")
        self.commit()
        self.cli("verify")

    @unittest.skipUnless(sys.platform == "win32", "Windows does not expose the executable bit")
    def test_unreviewed_executable_mode_cannot_carry_on_windows(self):
        self.repository()
        self.setup_task("MICRO")
        self.finish(True)
        self.git("add", "app.py")
        self.git("update-index", "--chmod=+x", "app.py")
        self.commit_nothing()
        self.assertIn("Git changed", self.cli("verify", fail=True))

    @unittest.skipUnless(sys.platform == "win32", "Windows does not expose the executable bit")
    def test_first_commit_cannot_introduce_an_unreviewed_executable(self):
        self.git("init", "-q")
        self.setup_task("MICRO")
        self.finish(True)
        self.git("add", "-A", ".", ":(exclude).loom/task.json")
        self.git("update-index", "--chmod=+x", "app.py")
        self.commit_nothing()
        self.assertIn("Git changed", self.cli("verify", fail=True))

    def test_archive_requires_the_reviewed_branch_and_mode(self):
        self.archive_fixture()
        self.cli("archive", "--task", "D1", "--reason", "Accepted")
        self.git("checkout", "-qb", "unreviewed")
        self.cli("lite", "--advance", fail=True)
        self.git("checkout", "-q", "-")
        self.commit_nothing()
        self.cli("lite", "--advance")
        if sys.platform == "win32":
            self.git("update-index", "--chmod=+x", "app.py")
            self.commit_nothing()
            self.cli("lite", "--advance", fail=True)

    def test_commit_between_the_two_pre_reviews(self):
        self.repository()
        self.setup_task()
        key = self.cli("plan")["candidate"]

        def decide(who, role):
            return self.cli("admit", "review", "--candidate", key, "--role", role, "--reviewer", who,
                            "--finding", "Checked a stale save and its recovery.")

        decide("early", "product")
        self.commit()
        self.assertEqual(self.cli("admit", "status")["pending"], ["technical"])
        self.assertEqual(decide("late", "technical")["status"], "frozen")
        self.commit_nothing()
        self.cli("admit", "ready", "--trust", key)
        self.cli("qualify", "--trust", key)
        # A partial commit is not the reviewed state.
        reopen(self.cli, "Repeat with a partly committed change.")
        self.source.write_bytes(b"state=2")
        freeze(self.cli, self.cli("plan"))
        self.commit_nothing()
        self.assertIn("Git changed", self.cli("qualify", "--trust", self.cli("plan")["candidate"], fail=True))

    def test_commit_without_a_new_reviewed_file_ends_the_acceptance(self):
        self.repository()
        task = self.setup_task(begin=False)
        task["packages"][0]["paths"] = ["app.py", "helper.py"]
        ws.save(self.root, flow.TASK, task)
        self.cli("e1")
        self.cli("w1")
        self.source.write_bytes(b"state=1")
        self.source.with_name("helper.py").write_bytes(b"value=1")
        self.cli("adapt", "--apply")
        self.cli("e1")
        self.cli("w1")
        self.finish()
        self.git("commit", "-qam", "Reviewed")
        self.assertIn("Git changed", self.cli("verify", fail=True))
        self.assertEqual(self.cli("admit", "status")["next"], "admit reopen")
        # The complete commit and files that Loomix does not measure are fine.
        self.git("add", "helper.py")
        self.git("commit", "-q", "--amend", "--no-edit")
        self.source.with_name(".DS_Store").write_bytes(b"x")
        self.cli("verify")

    def test_native_reports_stay_bound_to_their_commit(self):
        self.repository()
        self.setup_task("MICRO")
        self.qualify()
        plan, cfg = ws.plan(self.root)
        data = admission.read(self.root, plan)
        self.commit()
        self.assertEqual(admission.carried(self.root, plan, cfg, data), data["git"])
        for name in ("reports", "delivery"):
            with patch.object(admission, "revisions", return_value=["later", data["git"][1]]):
                linked = dict(cfg, **{name: {}})
                self.assertEqual(admission.carried(self.root, plan, linked, data)[0], "later")
                self.assertEqual(admission.covered_revision(self.root, linked, data["git"])[0], "later")

    def test_moved_folder_can_close_its_task(self):
        self.setup_task()
        moved = self.root.parent / (self.root.name + " moved")
        self.root.rename(moved)
        self.addCleanup(lambda: moved.exists() and moved.rename(self.root))
        old, self.root = self.root, moved
        self.assertIn("another folder", self.cli("status", fail=True))
        self.cli("plan", fail=True)
        self.assertEqual(self.cli("archive", "--task", "D1", "--reason", "Folder renamed"),
                         {"archived": "D1", "accepted": False})
        self.cli("start", "--task", "D2")
        self.root = old

    def test_mistaken_finding_needs_an_independent_withdrawal(self):
        self.setup_task()
        self.raise_issue()
        reason = "The draft is restored. Run 4 shows the same text after a restart"
        args = ["resolve", "--issue", "F1", "--reason"]
        self.assertIn("--withdrawn-by", self.cli(*args, reason, fail=True))
        for who in ("owner", "Maker", "one", "three", "not valid"):
            self.cli(*args, reason, "--withdrawn-by", who, fail=True)
        self.cli(*args, "Wrong", "--withdrawn-by", "peer", fail=True)
        self.assertIn("Unknown finding", self.cli("resolve", "--issue", "F9", "--reason", reason, fail=True))
        self.cli(*args, reason, "--withdrawn-by", "peer")
        self.assertEqual(self.cli("status")["issues"]["F1"]["withdrawn"], "peer")
        self.cli(*args, reason, "--withdrawn-by", "peer", fail=True)
        self.finish()

    def test_withdrawal_covers_only_the_examined_files(self):
        self.setup_task("MICRO")
        self.raise_issue("blocker")
        self.source.write_bytes(b"state=2")
        self.cli("resolve", "--issue", "F1", "--withdrawn-by", "peer", "--reason", "The draft is restored with state=2")
        self.assertEqual(self.cli("status")["issues"]["F1"]["status"], "resolved")
        self.source.write_bytes(b"state=1")
        self.assertEqual(self.cli("status")["issues"]["F1"]["status"], "open")
        self.assertIn("open findings", self.cli("plan")["missing"])
        args = ["resolve", "--issue", "F1", "--reason", "Retested state=1 with the original draft", "--withdrawn-by"]
        self.cli(*args, "maker", fail=True)
        self.cli(*args, "peer")
        self.assertEqual(self.cli("status")["issues"]["F1"]["status"], "resolved")
        self.cli(*args, "peer", fail=True)

    def test_interrupted_archive_can_be_repeated(self):
        self.setup_task("MICRO")
        self.finish(True)
        args, original = ["archive", "--task", "D1", "--reason", "Accepted"], Path.unlink

        def stop(path, *rest, **options):
            if path == self.root / flow.TASK:
                raise OSError("interrupted")
            return original(path, *rest, **options)

        with patch.object(Path, "unlink", stop):
            self.cli(*args, fail=True)
        self.assertFalse((self.root / flow.BOOK).exists())
        kept = (self.root / ws.CACHE / "archive/D1.json").read_bytes()
        self.assertEqual(self.cli(*args), {"archived": "D1", "accepted": True})
        self.assertEqual((self.root / ws.CACHE / "archive/D1.json").read_bytes(), kept)
        self.cli("start", "--task", "D2")

    def test_reopened_finding_survives_interrupted_archive(self):
        self.setup_task("MICRO")
        self.raise_issue("blocker")
        self.source.write_bytes(b"state=2")
        self.cli("resolve", "--issue", "F1", "--reason", "Restored on restart")
        self.source.write_bytes(b"state=1")
        args = ["archive", "--task", "D1", "--reason", "Stopped", "--unresolved"]
        original = Path.unlink

        def stop(path, *rest, **options):
            if path == self.root / flow.TASK:
                raise OSError("interrupted")
            return original(path, *rest, **options)

        with patch.object(Path, "unlink", stop):
            self.cli(*args, fail=True)
        self.assertEqual(self.cli(*args)["unresolved"], ["F1"])
        saved = ws.read(self.root, ws.CACHE + "archive/D1.json")
        self.assertEqual(saved["ledger"]["issues"]["F1"]["status"], "open")

    def test_archive_does_not_hide_open_findings(self):
        self.setup_task()
        self.raise_issue("minor")
        args = ["archive", "--task", "D1", "--reason", "Stopped"]
        self.assertIn("F1", self.cli(*args, fail=True))
        self.assertEqual(self.cli(*args, "--unresolved")["unresolved"], ["F1"])

    def test_final_review_can_reject(self):
        self.setup_task()
        key = self.qualify()
        base = ["review", "--candidate", key, "--reviewer", "peer", "--finding"]
        for text in ("REJECT: the draft is lost", "Changes requested: draft is lost", "I reject this, the draft is lost",
                     "Don't approve, the draft is lost", "I do not approve the candidate.",
                     "Do not approve until tests pass.", "Reject the change. Failed to save."):
            self.assertIn("--decision changes", self.cli(*base, text, fail=True))
        for text in ("Rejected uploads keep the draft after a retry", "Changes required by R-1 are present after a restart",
                     "Rejecting an expired token keeps the draft"):
            self.assertEqual(admission.verdict("approve", text), text)
        self.cli("review", "--candidate", key, "--reviewer", "maker", "--decision", "changes",
                 "--finding", "Draft is lost after a restart", fail=True)
        result = self.cli(*base, "Draft is lost after a restart", "--decision", "changes")
        self.assertEqual(result["next"], "admit reopen")
        self.assertIn("requested changes", self.cli("verify", fail=True))
        self.review(key, "qa", "technical", fail=True)
        self.cli("qualify", "--trust", key, fail=True)
        self.assertEqual(self.cli("status")["next"], "admit reopen")
        reopen(self.cli, "The final reviewer found a lost draft.")
        self.source.write_bytes(b"state=2")
        self.finish()

    def test_rejection_without_a_task_needs_a_reopen(self):
        self.source.write_bytes(b"state=1")
        key = self.cli("plan")["candidate"]
        self.cli("qualify", "--trust", key)
        result = self.cli("review", "--candidate", key, "--reviewer", "peer", "--decision", "changes",
                          "--finding", "Draft is lost after a restart")
        self.assertEqual(result["next"], "admit reopen")
        self.assertEqual(self.cli("admit", "status")["state"], "CHANGES_REQUESTED")
        for args in (["admit", "ready", "--trust", key], ["preflight", "--trust", key],
                     ["test", "--trust", key], ["qualify", "--trust", key], ["seal"]):
            self.cli(*args, fail=True)
        reopen(self.cli, "The reviewer used an old build.")
        self.cli("qualify", "--trust", key)
        self.cli("seal")

    def test_pause_keeps_the_reviewed_candidate(self):
        self.setup_task()
        key = self.qualify()
        self.cli("pause", "--reason", "Waiting for a device")
        self.cli("review", "--candidate", key, "--reviewer", "peer", "--finding", "Retried after loss", fail=True)
        self.cli("resume", "--reason", "Device is back")
        self.assertEqual(self.cli("plan")["candidate"], key)
        self.review(key)
        self.review(key, "qa", "technical")
        self.cli("seal")
        # A finding still changes the candidate.
        self.raise_issue()
        self.assertNotEqual(self.cli("plan")["candidate"], key)

    def test_status_names_the_reviewed_level(self):
        cfg = ws.read(self.root, ws.CONFIG)
        cfg["checks"][0]["covers"] += ["boundaries", "mutation", "recovery"]
        ws.save(self.root, ws.CONFIG, cfg)
        self.setup_task()
        plan = self.cli("plan", "--level", "strict")
        for role, who in (("product", "peer"), ("technical", "qa")):
            self.cli("admit", "review", "--level", "strict", "--candidate", plan["candidate"], "--role", role,
                     "--reviewer", who, "--finding", "Checked a stale save and its recovery.")
        self.assertIn("--level strict", self.cli("admit", "status")["recovery"])
        self.assertEqual(self.cli("admit", "status", "--level", "strict")["next"], "qualify")
        # Both commands explain it, and neither asks to throw the reviews away.
        for command in (("status",), ("status", "--brief"), ("admit", "status")):
            with self.subTest(command=command):
                status = self.cli(*command)
                self.assertEqual(status["next"], "repeat with --level strict")
                self.assertIn("--level strict", status["recovery"])
        self.assertIn("--level strict", self.cli("qualify", "--trust", self.cli("plan")["candidate"], fail=True))
        self.cli("qualify", "--level", "strict", "--trust", plan["candidate"])
        self.assertIn("--level strict", self.cli("review", "--candidate", plan["candidate"], "--reviewer", "peer",
                                                 "--finding", "Retried reopen after loss", fail=True))
        # Changed files are another work at every level.
        self.source.write_bytes(b"state=2")
        for command in (("status",), ("admit", "status")):
            self.assertEqual(self.cli(*command)["next"], "admit reopen")

    def test_another_terminal_does_not_discard_the_reviews(self):
        self.setup_task()
        with patch.dict(os.environ, TZ="UTC"):
            key = self.qualify()
        commands = (("status",), ("admit", "status"))
        with patch.dict(os.environ, TZ="Asia/Tokyo"):
            for command in commands:
                status = self.cli(*command)
                self.assertEqual(status["next"], "inspect-environment")
                self.assertIn("Different here: TZ. Continue in the original terminal", status["recovery"])
            self.assertIn("original terminal", self.cli("qualify", "--trust", self.cli("plan")["candidate"], fail=True))
            self.review(key, fail=True)
            # An edit here is a change, whatever the terminal is called.
            self.source.write_bytes(b"state=2")
            for command in commands:
                self.assertEqual(self.cli(*command)["next"], "admit reopen")
            self.source.write_bytes(b"state=1")
            # The named way out works, if the other terminal is gone.
            self.cli("admit", "reopen", "--cause", "environment", "--reason", "The old terminal no longer exists")
            for command in commands:
                self.assertEqual(self.cli(*command)["next"], "admit review")
            self.finish()

    def test_a_rejection_stays_a_rejection_in_another_terminal(self):
        self.setup_task("MICRO")
        with patch.dict(os.environ, TZ="UTC"):
            self.cli("admit", "review", "--candidate", self.cli("plan")["candidate"], "--role", "product", "--reviewer",
                     "peer", "--decision", "changes", "--finding", "The draft is lost after a restart")
        with patch.dict(os.environ, TZ="Asia/Tokyo"):
            for command in (("status",), ("admit", "status")):
                self.assertEqual(self.cli(*command)["next"], "admit reopen")

    def test_an_interrupted_run_is_no_failed_check(self):
        self.setup_task("MICRO")
        plan = self.cli("plan")
        freeze(self.cli, plan)
        with patch.object(gate, "invoke", side_effect=KeyboardInterrupt), contextlib.redirect_stderr(io.StringIO()):
            with patch.object(sys, "argv", ["loom", "--root", str(self.root), "qualify", "--trust", plan["candidate"]]):
                self.assertEqual(loom.main(), 130)
        for command in (("status",), ("admit", "status")):
            status = self.cli(*command)
            self.assertEqual(status["next"], "qualify --reason retry")
            self.assertIn("no check failed", status["recovery"])
        # Earlier versions know these words, so a rollback can still read the history.
        row = timing.history(self.root)[-1]
        self.assertEqual((row["status"], "end" in row), ("running", True))
        self.assertEqual(performance.attempts(self.root, None)[0][-1]["status"], "failed")
        # Without an end nobody knows whether the run still works.
        del row["end"], row["ms"]
        ws.save(self.root, timing.LOG, [row])
        self.assertEqual(self.cli("status")["next"], "inspect-attempt")
        self.assertIn("original process", self.cli("status")["recovery"])
        self.assertEqual(escalation._streak(self.root, {"id": "D1"}, plan["task"]["E1"], plan["candidate"]), (0, True))
        with patch.object(gate, "invoke", side_effect=ValueError("Broken")):
            self.cli("qualify", "--trust", plan["candidate"], "--reason", "retry", fail=True)
        self.assertEqual(self.cli("status")["next"], "inspect-attempt")
        self.cli("qualify", "--trust", plan["candidate"], "--reason", "retry")
        self.cli("performance", "report")

    def test_status_names_the_command_that_renews_the_lock(self):
        self.setup_task()
        t = ws.read(self.root, flow.TASK)
        t["packages"][0]["paths"].append("Package.swift")
        ws.save(self.root, flow.TASK, t)
        self.cli("w1")
        (self.root / "Package.swift").write_bytes(b"// swift-tools-version:5.9")
        self.assertEqual(self.cli("status")["next"], "adapt")
        self.cli("adapt", "--apply")
        self.assertNotEqual(self.cli("status")["next"], "adapt")
        lock = ws.read(self.root, ws.LOCK)
        ws.save(self.root, ws.LOCK, dict(lock, engine="0" * 64))
        self.assertEqual(self.cli("status")["next"], "upgrade")

    def test_rollback_needs_an_earlier_upgrade(self):
        self.assertIn("Nothing to roll back", self.cli("rollback", fail=True))
        ws.save(self.root, ws.LOCK, dict(ws.read(self.root, ws.LOCK), engine="0" * 64))
        self.cli("upgrade", "--apply")
        self.assertTrue(self.cli("rollback")["changed"])

    def test_archive_says_whether_the_work_was_accepted(self):
        self.setup_task("MICRO")
        self.finish(True)
        self.assertEqual(self.cli("status")["next"], "commit if needed, then archive")
        self.source.write_bytes(b"state=2")
        result = self.cli("archive", "--task", "D1", "--reason", "Changed after the seal")
        self.assertIs(result["accepted"], False)

    def test_local_baseline_advances_after_an_archived_task(self):
        flavor = patch.object(os, "environ", dict(os.environ, BUILD_FLAVOR="desktop"))
        flavor.start()
        self.addCleanup(flavor.stop)
        cfg = ws.read(self.root, ws.CONFIG)
        cfg["check_inputs"] = {"save": {"variables": ["BUILD_FLAVOR"]}}
        cfg["lite"] = dict(checks={"docs": ["{python}", "-I", "check.py"]}, timeout_seconds=60,
                           areas=[dict(paths=["guide.md"], tier="lite", checks=["docs"])])
        ws.save(self.root, ws.CONFIG, cfg)
        self.repository()
        base = self.git("rev-parse", "HEAD")
        self.cli("lite", "--anchor", base)
        self.setup_task("MICRO")
        self.finish(True)
        self.commit()
        self.cli("lite", "--advance", fail=True)
        self.cli("archive", "--task", "D1", "--reason", "Accepted")
        self.assertFalse((self.root / flow.TASK).exists())
        kept = ws.read(self.root, flow.ACCEPTED)
        with patch.dict(os.environ, BUILD_FLAVOR="phone"):
            self.cli("lite", "--advance", fail=True)
        # Any later change needs its own acceptance. So does a copy of the folder.
        for change in ("source", "engine", "config", "checkout", "seal", "inputs", "revision"):
            record = dict(kept["record"], **{change: "0" * 64})
            ws.save(self.root, flow.ACCEPTED, dict(record=record, checksum=ws.digest(record) if change != "seal" else "0"))
            self.assertIn("No complete evidence", self.cli("lite", "--advance", fail=True))
        ws.save(self.root, flow.ACCEPTED, kept)
        self.source.write_bytes(b"state=2")
        self.cli("lite", "--advance", fail=True)
        self.source.write_bytes(b"state=1")
        self.assertEqual(self.cli("lite", "--advance")["base"], self.git("rev-parse", "HEAD"))
        # A later task without acceptance withdraws the record, even for the same files.
        self.assertTrue((self.root / flow.ACCEPTED).exists())
        self.cli("start", "--task", "D2")
        self.cli("archive", "--task", "D2", "--reason", "Not started")
        self.assertFalse((self.root / flow.ACCEPTED).exists())
        self.assertIn("No complete evidence", self.cli("lite", "--advance", fail=True))

    def test_edited_files_cannot_borrow_an_archived_seal(self):
        self.archive_fixture()
        self.source.write_bytes(b"state=2")
        settle = flow.settle

        def restore(*args):
            self.source.write_bytes(b"state=1")
            return settle(*args)

        with patch.object(flow, "settle", restore):
            self.assertIn("changed", self.cli("archive", "--task", "D1", "--reason", "Accepted", fail=True))
        self.assertFalse((self.root / flow.ACCEPTED).exists())
        self.cli("archive", "--task", "D1", "--reason", "Accepted")
        self.source.write_bytes(b"state=2")
        self.commit()
        self.cli("lite", "--advance", fail=True)

    def archive_fixture(self, clean=False, reports=False):
        import receipts
        cfg = ws.read(self.root, ws.CONFIG)
        cfg["lite"] = dict(checks={"docs": ["{python}", "-I", "check.py"]}, timeout_seconds=60,
                           areas=[dict(paths=["guide.md"], tier="lite", checks=["docs"])])
        if clean:
            cfg["execution"] = dict(profile="local-only", clean=True)
            (self.root / ".gitignore").write_bytes(b"test.log\n")
        if reports:
            cfg["reports"] = dict(directory="tmp/proof", files=["stage.json"], check="save")
            (self.root / ".gitignore").write_bytes(b".loom/task.json\n")
        ws.save(self.root, ws.CONFIG, cfg)
        self.repository()
        if clean or reports:
            self.cli("adapt", "--apply")
            self.git("commit", "-qam", "Bind ignored outputs")
        self.cli("lite", "--anchor", self.git("rev-parse", "HEAD"))
        self.setup_task("MICRO")
        self.commit()
        if reports:
            ws.save(self.root, receipts.DEST + "/stage.json", dict(ok=True))
        self.finish(True)

    def test_edits_from_before_the_task_stay_visible_in_the_new_baseline(self):
        cfg = ws.read(self.root, ws.CONFIG)
        cfg["lite"] = dict(checks={"docs": ["{python}", "-I", "check.py"]},
                           areas=[dict(paths=["guide.md"], tier="lite", checks=["docs"])])
        ws.save(self.root, ws.CONFIG, cfg)
        other = self.root / "other.py"
        other.write_bytes(b"x = 1")
        self.repository()
        self.cli("adapt", "--apply")
        self.git("add", ".")
        self.git("commit", "-qm", "Bind")
        self.cli("lite", "--anchor", self.git("rev-parse", "HEAD"))
        other.write_bytes(b"x = 2")
        self.setup_task("MICRO")
        self.assertEqual(self.cli("plan", "--brief")["task"]["before_start"]["files"], ["other.py"])
        self.finish(True)
        self.git("add", ".")
        self.git("commit", "-qm", "Work")
        self.cli("archive", "--task", "D1", "--reason", "Accepted")
        self.git("add", "-A")
        self.git("commit", "-qm", "Close", "--allow-empty")
        self.assertEqual(self.cli("lite", "--advance")["unreviewed"], ["other.py"])

    def test_archive_rechecks_native_reports(self):
        import receipts
        self.archive_fixture(reports=True)
        self.cli("archive", "--task", "D1", "--reason", "Accepted")
        self.cli("lite", "--advance")
        ws.save(self.root, receipts.DEST + "/stage.json", dict(ok=False))
        self.assertIn("Native receipts changed", self.cli("lite", "--advance", fail=True))

    def test_archived_task_still_requires_a_clean_checkout(self):
        self.archive_fixture(clean=True)
        self.cli("archive", "--task", "D1", "--reason", "Accepted")
        log = self.root / "test.log"
        log.write_bytes(b"unexpected")
        self.assertIn("test.log", self.cli("lite", "--advance", fail=True))
        log.unlink()
        self.cli("lite", "--advance")

    def test_archive_cannot_override_a_later_rejection(self):
        self.archive_fixture()
        self.cli("archive", "--task", "D1", "--reason", "Accepted")
        key = self.cli("plan")["candidate"]
        self.cli("qualify", "--trust", key)
        self.cli("review", "--candidate", key, "--reviewer", "peer", "--decision", "changes",
                 "--finding", "The first draft disappears on restart")
        self.assertEqual(self.cli("admit", "status")["state"], "CHANGES_REQUESTED")
        self.cli("lite", "--advance", fail=True)
        reopen(self.cli, "Retest the same files on the correct system.")
        self.cli("lite", "--advance", fail=True)
        self.cli("qualify", "--trust", key)
        self.cli("seal")
        # Somebody rejected these files. The author's own seal cannot make them the baseline.
        self.assertIn("Another person has to review", self.cli("lite", "--advance", fail=True))
        self.cli("qualify", "--trust", key)
        self.cli("review", "--candidate", key, "--reviewer", "peer",
                 "--finding", "The draft is still there after a restart")
        self.cli("seal")
        self.cli("lite", "--advance")

    def test_messages_name_the_file(self):
        self.repository()
        self.setup_task()
        self.source.with_name("other.py").write_bytes(b"x")
        self.assertIn("other.py", self.cli("plan", fail=True))
        self.source.with_name("other.py").unlink()
        self.cli("archive", "--task", "D1", "--reason", "Done")
        for name in ("a.txt", "b.txt"):
            (self.root / name).write_bytes(b"x")
        self.cli("plan")  # Ordinary files need no adapt. A file that brings a rule or technology does.
        (self.root / "package.json").write_bytes(b"{}")
        self.assertIn("a.txt, b.txt, package.json", self.cli("plan", fail=True))
        with patch.object(ws, "engine", return_value="0" * 64):
            self.assertIn("Tool drift", self.cli("plan", fail=True))
        lock = ws.read(self.root, ws.LOCK)
        for broken in ({}, dict(lock, discovery={}), {k: v for k, v in lock.items() if k != "engine"}):
            ws.save(self.root, ws.LOCK, broken)
            self.assertIn("Inspect", self.cli("plan", fail=True))

    def test_a_message_cannot_control_the_terminal(self):
        name = "папка/a\x1b[2Jb\u202e.txt"
        with patch.object(loom, "execute", side_effect=ws.Named("Loomix does not follow links: " + name)):
            text = self.cli("plan", fail=True)
        self.assertIn("папка/a?[2Jb?.txt", text)

    def test_interrupt_ends_with_one_line(self):
        with patch.object(loom, "execute", side_effect=KeyboardInterrupt):
            self.assertEqual(self.cli("plan", fail=True).count("\n"), 1)

    def test_clean_policy_accepts_the_active_task_and_names_other_files(self):
        self.repository()
        cfg = ws.read(self.root, ws.CONFIG)
        cfg["execution"] = dict(profile="local-only", clean=True)
        ws.save(self.root, ws.CONFIG, cfg)
        self.git("commit", "-qam", "Clean policy")
        self.setup_task("MICRO")
        self.commit()
        plan = self.cli("plan")
        freeze(self.cli, plan)
        reopen(self.cli, "Repeat before the commit.")
        self.source.write_bytes(b"state=1\n")
        freeze(self.cli, self.cli("plan"))
        # Readiness reports what qualification would refuse later. A staged rename names both files in full.
        self.git("mv", "request.txt", "renamed.txt")
        self.assertIn("Check app.py, renamed.txt, request.txt", self.refused(cfg))
        self.git("mv", "renamed.txt", "request.txt")
        self.assertIn("app.py", self.cli("admit", "ready", "--trust", self.cli("plan")["candidate"], fail=True))
        self.commit()
        self.cli("admit", "ready", "--trust", self.cli("plan")["candidate"])
        self.finish_qualified()

    def refused(self, cfg):
        import execution
        with self.assertRaises(ValueError) as error:
            execution.qualify(self.root, cfg)
        return str(error.exception)

    def finish_qualified(self):
        key = self.cli("plan")["candidate"]
        self.cli("qualify", "--trust", key)
        self.review(key)
        self.cli("seal")
        self.cli("verify")


if __name__ == "__main__":
    unittest.main()
