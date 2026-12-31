"""Everyday situations of managed work. Each allowed step has a neighbour that must stay refused."""

import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_flow
import check_inputs
import flow
import lanes
import workspace as ws


class Daily(test_flow.Work):
    # Reuse the fixture, not its tests.
    locals().update({name: None for name in dir(test_flow.Work) if name.startswith("test")})

    def git(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        return subprocess.run(["git", "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid",
                               "-c", "core.autocrlf=false", *args], cwd=self.root, env=env, check=True,
                              capture_output=True, text=True, timeout=30).stdout.strip()

    def repository(self):
        self.git("init", "-q", "-b", "main")
        (self.root / "notes.txt").write_bytes(b"one")
        self.git("add", "-A")
        self.git("commit", "-qm", "start")
        self.git("switch", "-qc", "feature")

    def files(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*")
                if p.is_file() and ".git/" not in p.as_posix() and p.name != "operation.lock"}

    def packages(self, *paths):
        t = ws.read(self.root, flow.TASK)
        t["packages"] = [dict(worker="maker", paths=list(paths), components=["draft"])]
        ws.save(self.root, flow.TASK, t)

    # A failing check

    def test_a_failed_check_says_why_and_how_to_see_more(self):
        self.source.write_bytes(b"state=-1")
        text = self.cli("test", "--trust", self.cli("plan")["candidate"], fail=True)
        self.assertIn("save", text)
        (self.root / "check.py").write_bytes(b"print('PRIVATE OUTPUT'); raise SystemExit(7)")
        text = self.cli("test", "--trust", self.cli("plan")["candidate"], fail=True)
        self.assertIn("Check failed: save. It ended with exit code 7", text)
        self.assertIn("check.py", text)
        self.assertNotIn("PRIVATE", text)
        cfg = ws.read(self.root, ws.CONFIG)
        ws.save(self.root, ws.CONFIG, dict(cfg, checks=[dict(cfg["checks"][0], argv=[
            "{python}", "-I", "-c", "print('PRIVATE'); raise SystemExit(7)"])]))
        text = self.cli("test", "--trust", self.cli("plan")["candidate"], fail=True)
        self.assertIn(".loom/project.json", text)
        self.assertNotIn("PRIVATE", text)
        ws.save(self.root, ws.CONFIG, dict(cfg, checks=[dict(cfg["checks"][0], argv=[
            "{python}", "-I", "{loom}/scripts/adapter.py", "junit", "report.xml"])]))
        text = self.cli("test", "--trust", self.cli("plan")["candidate"], fail=True)
        self.assertIn("The adapter arguments are wrong", text)
        ws.save(self.root, ws.CONFIG, cfg)
        (self.root / "check.py").write_bytes(b"print('not json')")
        text = self.cli("test", "--trust", self.cli("plan")["candidate"], fail=True)
        self.assertIn("references/test-adapters.md", text)

    def test_another_terminal_is_named_and_still_needs_its_own_check(self):
        cfg = ws.read(self.root, ws.CONFIG)
        cfg["check_inputs"] = dict(save=dict(variables=["BUILD_MODE"]))
        ws.save(self.root, ws.CONFIG, cfg)
        with patch.dict(os.environ, BUILD_MODE="hidden-one"):
            self.setup_task()
            key = self.qualify()
        with patch.dict(os.environ, BUILD_MODE="hidden-two"):
            text = self.cli("review", "--candidate", key, "--reviewer", "peer", "--role", "product",
                            "--finding", "Retried reopen after loss", fail=True)
            self.assertIn("BUILD_MODE", text)
            self.assertNotIn("hidden", text)
            self.cli("seal", fail=True)
        self.assertNotIn(b"hidden", ws.safe(self.root, ws.CACHE + "inputs.json").read_bytes())
        # A local check in between says nothing about the terminal of the managed one, and an edit is no other terminal.
        cfg["check_inputs"]["save"]["files"] = ["app.py"]
        with patch.dict(os.environ, BUILD_MODE="hidden-one"):
            self.assertEqual(check_inputs.drift(self.root, cfg), [])
            with patch.dict(os.environ, BUILD_MODE="hidden-three"):
                check_inputs.remember(self.root, cfg, local=True)
                self.assertEqual(check_inputs.drift(self.root, cfg, local=True), [])
                self.assertEqual(check_inputs.drift(self.root, cfg), ["BUILD_MODE"])
            self.source.write_bytes(b"state=2")
            self.assertEqual(check_inputs.drift(self.root, cfg), [])
            self.assertEqual(check_inputs.drift(self.root, cfg, local=True), ["BUILD_MODE"])

    # Packages

    def test_dotfiles_belong_to_packages_and_private_folders_do_not(self):
        self.setup_task(begin=False)
        self.cli("e1")
        for name in (".git/hooks/pre-commit", "lib/.git/config", ".loom/project.json", "../app.py", "a/../b.py", ".",
                     "request.txt"):
            with self.subTest(name=name):
                self.packages("app.py", name)
                self.cli("w1", fail=True)
        self.packages("app.py", ".gitignore", ".github/workflows/ci.yml", ".editorconfig")
        self.cli("w1")

    def test_mistakes_in_the_task_file_are_named(self):
        self.setup_task(begin=False)
        good = ws.read(self.root, flow.TASK)
        for change, words in ((dict(riscs=[]), ["riscs"]), (dict(risks=["paymnt"]), ["paymnt"])):
            ws.save(self.root, flow.TASK, dict(good, **change))
            text = self.cli("e1", fail=True)
            for word in words:
                self.assertIn(word, text)
        ws.save(self.root, flow.TASK, dict(good, requirements=[dict(good["requirements"][0], check="unit")]))
        self.assertIn("R-1 names the check 'unit', which .loom/project.json does not define. Defined: save",
                      self.cli("e1", fail=True))
        path = self.root / flow.TASK
        path.write_bytes(b'{\n "id": "D1",\n "mode" "FULL"\n}')
        self.assertIn("line 3", self.cli("e1", fail=True))

    # A merged main branch

    def test_base_cannot_hide_a_local_revert_or_a_feature_only_deletion(self):
        self.repository()
        private = self.root / "only-here.txt"
        private.write_bytes(b"feature")
        (self.root / "notes.txt").write_bytes(b"feature")
        self.git("add", ".")
        self.git("commit", "-qm", "feature baseline")
        self.setup_task()
        private.unlink()
        (self.root / "notes.txt").write_bytes(b"one")
        self.cli("w1", "--base", "main", fail=True)
        self.git("commit", "-qm", "own changes", "--", "notes.txt", "only-here.txt")
        self.cli("w1", "--base", "main", fail=True)
        self.assertIn("only-here.txt", self.cli("plan", fail=True))

    def test_base_requires_the_merged_commit_and_exact_binary_and_lf_content(self):
        self.repository()
        (self.root / ".gitattributes").write_bytes(b"*.bin -text\n*.txt text eol=lf\n")
        self.git("add", ".gitattributes")
        self.git("commit", "-qm", "line policy")
        self.git("branch", "-f", "main", "feature")
        self.setup_task()
        self.git("switch", "-q", "main")
        changed = {"data.bin": b"\0\xff\nNEW", "lf.txt": b"line\n"}
        for name, data in changed.items():
            (self.root / name).write_bytes(data)
        self.git("rm", "-q", "notes.txt")
        self.git("add", "data.bin", "lf.txt")
        self.git("commit", "-qm", "new files and real deletion")
        self.git("switch", "-q", "feature")
        self.git("merge", "-q", "--no-edit", "main")
        self.git("config", "core.autocrlf", "true")
        for name, data in changed.items():
            (self.root / name).write_bytes(data.replace(b"\n", b"\r\n"))
        self.cli("w1", "--base", "main")
        text = self.cli("plan", fail=True)
        self.assertIn("data.bin", text)
        self.assertIn("lf.txt", text)
        self.assertNotIn("notes.txt", text)
        for name, data in changed.items():
            (self.root / name).write_bytes(data)
        self.cli("w1", "--base", "main")
        self.assertEqual(self.cli("plan")["task"]["changed"], ["app.py"])

    def test_files_of_the_merged_main_branch_join_the_plan(self):
        self.repository()
        self.setup_task()
        self.git("switch", "-q", "main")
        (self.root / "notes.txt").write_bytes(b"two")
        (self.root / "new.txt").write_bytes(b"from main")
        self.git("add", "notes.txt", "new.txt")
        self.git("commit", "-qm", "main moves")
        self.git("switch", "-q", "feature")
        self.cli("w1", "--base", "main", fail=True)  # Not merged yet.
        self.git("merge", "-q", "--no-edit", "main")
        text = self.cli("w1", fail=True)
        self.assertIn("notes.txt", text)
        self.assertIn("--base", text)
        self.cli("w1", "--base", "feature", fail=True)
        self.cli("w1", "--base", "main")
        self.assertIn("merging main", str(ws.read(self.root, flow.BOOK)["history"]))
        self.assertEqual(self.cli("plan")["task"]["changed"], ["app.py"])
        # The next integration can undo its earlier change without becoming our own edit.
        self.git("switch", "-q", "main")
        self.git("revert", "--no-edit", "HEAD")
        self.git("switch", "-q", "feature")
        self.git("merge", "-q", "--no-edit", "main")
        self.cli("w1", "--base", "main")
        self.assertEqual(self.cli("plan")["task"]["changed"], ["app.py"])

    def test_an_own_edit_never_passes_as_a_merged_file(self):
        self.repository()
        self.setup_task()
        self.git("switch", "-qc", "helper", "main")
        (self.root / "smuggled.txt").write_bytes(b"not reviewed")
        self.git("add", "smuggled.txt")
        self.git("commit", "-qm", "helper")
        self.git("switch", "-q", "main")
        (self.root / "notes.txt").write_bytes(b"two")
        self.git("commit", "-qam", "main moves")
        self.git("switch", "-q", "feature")
        self.git("merge", "-q", "--no-edit", "main")
        (self.root / "notes.txt").write_bytes(b"own edit on top")
        self.cli("w1", "--base", "main", fail=True)
        # An index flag hides the edit from Git. The file itself still differs.
        self.git("update-index", "--assume-unchanged", "notes.txt")
        self.cli("w1", "--base", "main", fail=True)
        self.git("update-index", "--no-assume-unchanged", "notes.txt")
        (self.root / "notes.txt").write_bytes(b"two")
        self.git("merge", "-q", "--no-edit", "helper")
        self.assertIn("main", self.cli("w1", "--base", "helper", fail=True))
        self.cli("w1", "--base", "main")
        # The file of the helper branch stays outside the plan.
        self.assertIn("smuggled.txt", self.cli("w1", fail=True))

    def test_a_local_main_ahead_of_the_remote_one_shows_nothing(self):
        self.repository()
        self.git("remote", "add", "origin", str(self.root))
        self.git("update-ref", "refs/remotes/origin/main", "main")
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        self.setup_task()
        (self.root / "notes.txt").write_bytes(b"own edit outside the package")
        self.git("commit", "-qam", "work")
        self.git("branch", "-f", "main", "feature")
        self.assertIn("origin/main does not contain", self.cli("w1", "--base", "main", fail=True))
        self.cli("w1", "--base", "origin/main", fail=True)
        # A queue integrates into the local branch, so there its own state counts.
        cfg = ws.config(self.root)
        with patch.object(lanes, "mainline", return_value=["refs/remotes/origin/main"]):
            state = ws.read(self.root, flow.BOOK)
            files = ws.inventory(self.root)
            task = ws.read(self.root, flow.TASK)
            with self.assertRaises(ValueError):
                flow.merged(self.root, cfg, state, task, files, "main")
            flow.merged(self.root, dict(cfg, delivery="main"), state, task, files, "main")
        # After the push the same commit is integrated.
        self.git("update-ref", "refs/remotes/origin/main", "main")
        self.cli("w1", "--base", "main")

    def test_an_unknown_main_branch_proves_nothing(self):
        self.repository()
        self.setup_task()
        (self.root / "notes.txt").write_bytes(b"own edit outside the package")
        self.git("commit", "-qam", "work")
        self.git("branch", "-f", "main", "feature")
        self.git("remote", "add", "team/origin", "https://example.invalid/app.git")
        self.git("update-ref", "refs/remotes/team/origin/trunk", "main~1")
        text = self.cli("w1", "--base", "main", fail=True)
        self.assertIn("git remote set-head team/origin --auto", text)
        self.git("update-ref", "refs/remotes/team/origin/main", "main~1")
        self.assertIn("team/origin/main does not contain", self.cli("w1", "--base", "main", fail=True))
        self.git("update-ref", "refs/remotes/team/origin/main", "main")
        self.cli("w1", "--base", "team/origin/main")

    def test_a_project_that_was_never_fetched_proves_nothing(self):
        cfg = ws.config(self.root)
        cfg["execution"] = dict(cfg.get("execution") or {"profile": "local-first"}, github="team/app", branch="main")
        ws.save(self.root, ws.CONFIG, cfg)
        self.repository()
        self.setup_task()
        (self.root / "notes.txt").write_bytes(b"own edit outside the package")
        self.git("commit", "-qam", "work")
        self.git("branch", "-f", "main", "feature")
        self.git("remote", "add", "origin", "https://example.invalid/fork.git")
        self.git("update-ref", "refs/remotes/origin/main", "main~1")
        self.assertIn("origin/main does not contain", self.cli("w1", "--base", "main", fail=True))
        # The fork no longer counts, and nothing is known about the project itself.
        self.git("remote", "add", "upstream", "https://example.invalid/app.git")
        self.assertIn("fetched branch main", self.cli("w1", "--base", "main", fail=True))
        self.git("update-ref", "refs/remotes/upstream/main", "main")
        self.cli("w1", "--base", "main")

    @unittest.skipIf(os.name == "nt", "Git writes these line endings on Windows itself")
    def test_line_endings_that_git_writes_are_no_edit(self):
        self.repository()
        self.setup_task()
        self.git("switch", "-q", "main")
        (self.root / "notes.txt").write_bytes(b"two\nlines\n")
        self.git("commit", "-qam", "main moves")
        self.git("switch", "-q", "feature")
        self.git("merge", "-q", "--no-edit", "main")
        (self.root / "notes.txt").write_bytes(b"two\r\nlines\r\n")
        self.cli("w1", "--base", "main", fail=True)
        self.git("config", "core.autocrlf", "true")
        self.cli("w1", "--base", "main")

    @unittest.skipIf(os.name == "nt", "Git writes these line endings on Windows itself")
    def test_changed_line_endings_are_an_edit(self):
        self.repository()
        (self.root / "run.sh").write_bytes(b"#!/bin/sh\nexit 0\n")
        (self.root / "run.bat").write_bytes(b"@echo off\r\n")
        (self.root / ".gitattributes").write_bytes(b"*.bat text eol=crlf\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "scripts")
        self.git("branch", "-f", "main", "feature")
        self.setup_task()
        self.git("switch", "-q", "main")
        (self.root / "run.bat").write_bytes(b"@echo on\r\n")
        self.git("commit", "-qam", "main moves")
        self.git("switch", "-q", "feature")
        self.git("merge", "-q", "--no-edit", "main")
        self.assertIn(b"\r\n", (self.root / "run.bat").read_bytes())
        (self.root / "run.sh").write_bytes(b"#!/bin/sh\r\nexit 0\r\n")
        self.cli("w1", "--base", "main")
        text = self.cli("w1", fail=True)
        self.assertIn("run.sh", text)
        self.assertNotIn("run.bat", text)
        (self.root / "run.sh").write_bytes(b"#!/bin/sh\nexit 0\n")
        self.cli("w1")

    # Lost, moved and updated

    def test_a_task_of_an_earlier_version_continues_in_the_same_folder(self):
        with patch.object(ws, "volume", side_effect=lambda path, info: info.st_dev):
            self.setup_task()
        old = ws.read(self.root, flow.BOOK)["tree"]
        with patch.object(ws, "volume", return_value="volume"):
            self.assertNotEqual(ws.checkout(self.root), old)
            self.cli("status")
            self.cli("pause", "--reason", "Update")
            self.assertEqual(ws.read(self.root, flow.BOOK)["tree"], ws.checkout(self.root))
            ws.save(self.root, flow.BOOK, dict(ws.read(self.root, flow.BOOK), tree="0" * 64))
            self.assertIn("another folder", self.cli("resume", "--reason", "Updated", fail=True))

    def test_a_task_without_its_file_can_be_closed(self):
        self.setup_task()
        (self.root / flow.TASK).unlink()
        text = self.cli("start", "--task", "D2", fail=True)
        self.assertIn("--task D1 --unresolved", text)
        self.cli("archive", "--task", "D1", "--reason", "Lost the file", fail=True)
        self.cli("archive", "--task", "D9", "--unresolved", "--reason", "Lost the file", fail=True)
        self.assertEqual(self.cli("archive", "--task", "D1", "--unresolved", "--reason", "Lost the file")["archived"], "D1")
        self.assertIsNone(ws.read(self.root, ws.CACHE + "archive/D1.json")["task"])
        # An interruption after the archive was saved.
        ledger = ws.read(self.root, ws.CACHE + "archive/D1.json")["ledger"]
        ws.save(self.root, flow.BOOK, dict(ledger, history=[]))
        self.cli("archive", "--task", "D1", "--unresolved", "--reason", "Lost the file", fail=True)
        ws.save(self.root, flow.BOOK, ledger)
        self.cli("archive", "--task", "D1", "--unresolved", "--reason", "Lost the file")
        self.cli("start", "--task", "D2")

    def test_an_update_keeps_a_local_task_and_its_reviews_expire(self):
        self.setup_task()
        old = self.qualify()
        lock = ws.read(self.root, ws.LOCK)
        ws.save(self.root, ws.LOCK, dict(lock, engine="0" * 64))
        self.assertIn("upgrade", self.cli("plan", fail=True))
        # The facts and the evidence of the old version carry its engine.
        ws.save(self.root, flow.BOOK, dict(ws.read(self.root, flow.BOOK), E1="0" * 64))
        self.cli("upgrade", "--apply")
        self.review(old, fail=True)
        self.assertEqual(self.cli("status")["next"], "e1")
        self.cli("e1")
        self.cli("w1")
        self.assertNotEqual(self.cli("plan")["candidate"], old)
        self.cli("seal", fail=True)

    # A running check

    def test_questions_are_answered_while_a_check_runs(self):
        self.setup_task()
        before = self.files()
        with ws.lease(self.root):
            status = self.cli("status", "--brief")
            self.assertTrue(status["busy"])
            self.assertEqual(status["next"], "wait for the running command")
            self.cli("timings")
            self.cli("admit", "status")
            self.assertTrue(self.cli("route", "resume")["busy"])
            self.assertEqual(self.files(), before)
            for command in (("e1",), ("w1",), ("pause", "--reason", "Wait"), ("seal",)):
                self.assertIn("Project busy", self.cli(*command, fail=True))
            self.assertEqual(self.files(), before)
        self.assertNotIn("busy", self.cli("status", "--brief"))

    def test_a_finding_of_two_lines_is_one_finding(self):
        self.setup_task()
        key = self.qualify()
        self.cli("review", "--candidate", key, "--reviewer", "peer", "--role", "product",
                 "--finding", "Retried reopen after loss.\nThe draft came back.")
        self.assertIn("loss. The draft", (self.root / (ws.CACHE + key + ".json")).read_text("utf8"))


if __name__ == "__main__":
    unittest.main()
