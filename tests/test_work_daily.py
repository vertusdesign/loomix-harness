"""Everyday situations of managed work. Each allowed step has a neighbour that must stay refused."""

import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import threading
import time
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

    def follow(self, text):
        """Run the commands of a refusal literally, then bring the work back as it says."""
        steps = re.search(r"Run (git .*?), then e1 and w1\. Then find (\S+) in (.*) and pop that entry", text)
        self.assertTrue(steps, text)
        for command in steps[1].split(", then "):
            self.git(*shlex.split(command)[1:])
        self.cli("e1")
        done = self.cli("w1")
        for command in steps[3].split(" and "):
            command = shlex.split(command)[1:]
            entry = next(row for row in self.git(*command).splitlines() if row.endswith(": " + steps[2]))
            self.git(*command[:-1], "pop", entry.partition(":")[0])
        return done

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

    # What the reviewers see

    def test_changed_rules_are_named_and_a_task_without_the_record_claims_nothing(self):
        self.setup_task()
        for command in (("plan",), ("status",), ("admit", "status")):
            self.assertNotIn("rules_changed", str(self.cli(*command)))
        cfg = ws.read(self.root, ws.CONFIG)
        cfg["checks"][0]["argv"] = ["{python}", "-I", "-c", "print('{\"passed\":1,\"failed\":0,\"skipped\":0}')"]
        ws.save(self.root, ws.CONFIG, cfg)
        self.doc.write_bytes(b"Save somehow")
        names = ["checks/save", "request.txt"]
        self.assertEqual(self.cli("status")["rules_changed"], names)
        self.cli("plan", fail=True)  # The new rules still need E1 and W1.
        self.cli("e1")
        self.cli("w1")
        self.assertEqual(self.cli("plan")["task"]["rules_changed"], names)
        self.assertEqual(self.cli("plan")["task"]["changed"], ["app.py"])
        for command in (("status",), ("status", "--brief"), ("admit", "status")):
            self.assertEqual(self.cli(*command)["rules_changed"], names)
        self.cli("report")
        self.assertIn("Rules changed since the first E1", (self.root / ws.CACHE / "report.html").read_text("utf8"))
        book = ws.read(self.root, flow.BOOK)
        self.assertNotIn("somehow", str(book["rules"]))
        del book["rules"]
        ws.save(self.root, flow.BOOK, book)
        self.assertNotIn("rules_changed", self.cli("status"))
        self.cli("plan")

    def test_work_from_before_the_task_cannot_become_its_starting_point(self):
        self.repository()
        self.source.write_bytes(b"state=1")
        (self.root / "notes.txt").write_bytes(b"own notes")
        (self.root / "draft.txt").write_bytes(b"untracked")
        (self.root / ".git/info/exclude").write_bytes(b"cache.txt\n")
        (self.root / "cache.txt").write_bytes(b"ignored by Git")
        self.setup_task(begin=False)
        self.packages("app.py", "draft.txt", "cache.txt")
        self.cli("e1")
        text = self.cli("w1", fail=True)
        self.assertIn("git stash push -u -m loomix-D1 -- app.py draft.txt, then e1 and w1", text)
        self.assertNotIn("notes.txt", text)
        # Repeating the steps without setting the work aside changes nothing.
        self.cli("e1")
        self.assertEqual(self.cli("w1", fail=True), text)
        # Another worktree of this project uses the same list of stashes.
        self.git("stash", "push", "-m", "loomix-D2", "--", "notes.txt")
        self.git("stash", "apply", "-q")
        done = self.follow(text)
        self.assertEqual(done["before_start"]["files"], ["notes.txt"])
        self.assertIn("does not review", done["before_start"]["note"])
        task = self.cli("plan")["task"]
        self.assertEqual(task["changed"], ["app.py", "draft.txt"])
        self.assertEqual(task["before_start"], done["before_start"])
        self.cli("report")
        self.assertIn("notes.txt", (self.root / ws.CACHE / "report.html").read_text("utf8"))
        self.finish()
        self.assertIs(self.cli("archive", "--task", "D1", "--reason", "Done")["accepted"], True)

    def test_repeating_e1_does_not_hide_an_edit_before_w1(self):
        self.repository()
        (self.root / "notes.txt").write_bytes(b"own notes")
        self.setup_task(begin=False)
        self.packages("app.py", "notes.txt")
        self.cli("e1")
        self.source.write_bytes(b"state=1")
        (self.root / "notes.txt").write_bytes(b"more notes")
        for committed in (False, True):
            with self.subTest(committed=committed):
                if committed:
                    self.git("commit", "-qam", "Too early")
                self.cli("e1")
                self.assertIn("A commit changed files between E1 and the first W1: app.py, notes.txt" if committed else
                              "early changes before first W1: app.py, notes.txt", self.cli("w1", fail=True))

    def test_edits_after_e1_can_follow_the_advice(self):
        self.repository()
        self.setup_task(begin=False)
        self.cli("e1")
        self.source.write_bytes(b"state=1")
        self.git("update-index", "--assume-unchanged", "app.py")
        self.follow(self.cli("w1", fail=True))
        self.assertEqual(self.cli("plan")["task"]["changed"], ["app.py"])

    def test_no_state_of_git_hides_earlier_work(self):
        def edit():
            self.source.write_bytes(b"state=1")

        def personal():
            (self.root / ".git/personal").write_bytes(b"scratch.py\n")
            self.git("config", "core.excludesFile", str(self.root / ".git/personal"))
            (self.root / "scratch.py").write_bytes(b"x = 1")

        def marked(option):
            edit()
            self.git("update-index", option, "app.py")

        def removed():
            self.git("update-index", "--assume-unchanged", "old.py")
            (self.root / "old.py").unlink()

        def intent():
            (self.root / "new.py").write_bytes(b"x = 1")
            self.git("add", "-N", "new.py")

        self.repository()
        (self.root / "old.py").write_bytes(b"x = 0")
        self.git("add", "old.py")
        self.git("commit", "-qm", "Old")
        self.setup_task(begin=False)
        task = ws.read(self.root, flow.TASK)
        for label, change, names in (
                ("assumed unchanged", lambda: marked("--assume-unchanged"), ["app.py"]),
                ("out of the worktree", lambda: marked("--skip-worktree"), ["app.py"]),
                ("deleted and assumed unchanged", removed, ["old.py"]),
                ("personal exclusion", personal, ["scratch.py"]),
                ("staged", lambda: (edit(), self.git("add", "app.py")), ["app.py"]),
                ("staged deletion", lambda: self.git("rm", "-q", "old.py"), ["old.py"]),
                ("staged rename", lambda: self.git("mv", "old.py", "new.py"), ["new.py", "old.py"]),
                ("intent to add", intent, ["new.py"])):
            with self.subTest(label):
                change()
                self.packages("app.py", "old.py", "new.py", "scratch.py")
                self.cli("e1")
                text = self.cli("w1", fail=True)
                self.assertIn("Changed before the first E1: %s. " % ", ".join(names), text)
                self.assertNotIn("before_start", self.follow(text))
                self.assertEqual(self.cli("plan")["task"]["changed"], names)
                self.cli("archive", "--task", task["id"], "--reason", "Next case")
                task["id"] += "x"
                ws.save(self.root, flow.TASK, task)
                self.git("reset", "-q", "--hard")
                for name in ("new.py", "scratch.py"):
                    (self.root / name).unlink(missing_ok=True)
        # A mark without an edit is no work.
        self.git("update-index", "--assume-unchanged", "app.py")
        self.cli("e1")
        self.assertNotIn("before_start", self.cli("w1"))

    def test_repositories_inside_the_project(self):
        self.repository()
        inner = self.root / "lib"
        inner.mkdir()
        (inner / "code.py").write_bytes(b"x = 0")
        for args in (("init", "-q", "-b", "main"), ("add", "."), ("commit", "-qm", "Library")):
            self.git("-C", "lib", *args)
        task = self.setup_task(begin=False)
        self.packages("app.py", "lib/code.py")
        self.cli("e1")
        self.assertIn("does not track the Git repository in lib", self.cli("w1", fail=True))
        # The index alone records no starting point.
        (inner / "code.py").write_bytes(b"x = 2")
        self.git("add", "lib")
        self.cli("e1")
        self.assertIn("does not track the Git repository in lib", self.cli("w1", fail=True))
        self.git("-C", "lib", "checkout", "-q", "--", ".")
        self.git("commit", "-qm", "Track it")
        self.cli("archive", "--task", "D1", "--reason", "Track it first")
        self.git("config", "diff.ignoreSubmodules", "all")
        (self.root / ".git/personal").write_bytes(b"more.py\n")
        self.git("-C", "lib", "config", "core.excludesFile", str(self.root / ".git/personal"))
        (inner / "more.py").write_bytes(b"y = 1")
        files = ws.inventory(self.root)
        self.assertEqual(flow.differing(self.root, "HEAD", files), {"lib/more.py"})
        (inner / "code.py").write_bytes(b"x = 1")
        ws.save(self.root, flow.TASK, dict(task, id="D2"))
        self.packages("app.py", "lib/code.py")
        self.cli("e1")
        text = self.cli("w1", fail=True)
        self.assertIn("git -C lib stash push -u -m loomix-D2 -- code.py", text)
        self.assertEqual(self.follow(text)["before_start"]["files"], ["lib/more.py"])
        self.assertEqual(self.cli("plan")["task"]["changed"], ["lib/code.py"])
        # A new commit inside belongs into a commit of the project.
        self.cli("archive", "--task", "D2", "--reason", "Commit inside")
        self.git("-C", "lib", "commit", "-qam", "Inside")
        ws.save(self.root, flow.TASK, dict(task, id="D3", packages=[dict(worker="maker", paths=["lib/code.py"], components=["draft"])]))
        self.cli("e1")
        self.assertIn("The submodule lib is at another commit", self.cli("w1", fail=True))
        self.cli("archive", "--task", "D3", "--reason", "Commit it here")
        # Another worktree can lack the recorded commit. Work elsewhere goes on.
        self.git("update-index", "--cacheinfo", "160000," + "1" * 40 + ",lib")
        self.git("commit", "-qm", "From another worktree")
        ws.save(self.root, flow.TASK, dict(task, id="D4"))
        self.cli("e1")
        self.assertIn("lib/code.py", self.cli("w1")["before_start"]["files"])

    def test_files_back_at_the_start_only_need_e1(self):
        self.repository()
        scratch = self.root / "scratch.txt"
        scratch.write_bytes(b"x")
        self.source.write_bytes(b"state=1")
        self.setup_task(begin=False)
        self.cli("e1")
        scratch.unlink()
        self.git("checkout", "-q", "--", "app.py")
        self.assertIn("back at the starting commit: app.py, scratch.txt. Run e1 again", self.cli("w1", fail=True))
        self.cli("e1")
        self.assertNotIn("before_start", self.cli("w1"))

    def test_new_line_endings_only_need_e1(self):
        self.repository()
        self.git("config", "core.autocrlf", "true")
        self.source.write_bytes(b"state=0\n")
        self.git("commit", "-qam", "Line feed")
        self.setup_task(begin=False)
        self.cli("e1")
        self.source.write_bytes(b"state=0\r\n")
        self.assertIn("Run e1 again", self.cli("w1", fail=True))
        self.cli("e1")
        self.cli("w1")

    def test_a_sparse_checkout_reads_its_setting_once(self):
        self.repository()
        (self.root / "far").mkdir()
        for number in range(20):
            (self.root / "far" / ("%d.txt" % number)).write_bytes(b"x")
        self.git("add", "far")
        self.git("commit", "-qm", "Far")
        self.git("sparse-checkout", "set", "--no-cone", "/*", "!/far/")
        self.assertFalse((self.root / "far/1.txt").exists())
        with patch.object(flow, "git_names", wraps=flow.git_names) as calls:
            self.assertEqual(flow.differing(self.root, "HEAD", ws.inventory(self.root)), set())
        self.assertLess(calls.call_count, 8)

    def test_a_package_cannot_take_earlier_work_later(self):
        self.repository()
        (self.root / "notes.txt").write_bytes(b"own notes")
        self.setup_task(begin=False)
        self.cli("e1")
        self.assertEqual(self.cli("w1")["before_start"]["files"], ["notes.txt"])
        self.packages("app.py", "notes.txt")
        self.cli("e1")
        self.assertNotIn("before_start", self.follow(self.cli("w1", fail=True)))
        self.assertEqual(self.cli("plan")["task"]["changed"], ["notes.txt"])

    def test_changed_checks_count_as_earlier_work(self):
        self.repository()
        cfg = ws.read(self.root, ws.CONFIG)
        cfg["checks"][0]["argv"] = ["{python}", "-I", "-c", "print('{\"passed\": 1, \"failed\": 0, \"skipped\": 0}')"]
        ws.save(self.root, ws.CONFIG, cfg)
        self.setup_task("MICRO", begin=False)
        self.cli("e1")
        self.assertEqual(self.cli("w1")["before_start"]["files"], [ws.CONFIG])

    def test_a_merge_between_e1_and_w1_names_a_way_out(self):
        self.repository()
        self.git("switch", "-q", "main")
        self.source.write_bytes(b"state=0  # upstream")
        self.git("commit", "-qam", "Upstream")
        self.git("switch", "-q", "feature")
        self.setup_task("MICRO", begin=False)
        self.cli("e1")
        self.git("merge", "-q", "main")
        self.assertIn("archive this task and start one with another ID", self.cli("w1", fail=True))

    def test_a_commit_on_a_detached_head_keeps_the_result(self):
        self.repository()
        self.git("checkout", "-q", "--detach")
        self.setup_task("MICRO")
        self.finish(True)
        self.assertEqual(self.cli("status")["next"], "commit if needed, then archive")
        self.git("add", "-A")
        self.git("commit", "-qm", "Accepted")
        self.assertEqual(self.cli("status")["state"], "READY")
        self.assertIs(self.cli("archive", "--task", "D1", "--reason", "Done")["accepted"], True)

    def test_earlier_work_that_was_committed_needs_a_new_task(self):
        self.repository()
        self.source.write_bytes(b"state=1")
        self.setup_task("MICRO", begin=False)
        self.cli("e1")
        self.git("commit", "-qam", "Earlier work")
        self.cli("e1")
        self.assertIn("another ID", self.cli("w1", fail=True))
        task = ws.read(self.root, flow.TASK)
        self.cli("archive", "--task", "D1", "--reason", "Start from the commit")
        self.cli("start", "--task", "D2", "--mode", "MICRO")
        ws.save(self.root, flow.TASK, dict(task, id="D2"))
        self.cli("e1")
        self.assertNotIn("before_start", self.cli("w1"))

    def test_line_endings_of_this_computer_are_no_earlier_work(self):
        self.repository()
        self.git("config", "core.autocrlf", "true")
        self.source.write_bytes(b"state=0\n")
        self.git("commit", "-qam", "Line feed")
        self.source.write_bytes(b"state=0\r\n")
        self.setup_task("MICRO", begin=False)
        self.cli("e1")
        self.assertNotIn("before_start", self.cli("w1"))

    # Two passes

    def test_a_behavior_fix_renews_the_first_pass(self):
        self.setup_task(more=["--two-pass"], begin=False)
        t = ws.read(self.root, flow.TASK)
        t["packages"][0]["paths"] = ["app.py", "look.txt"]
        t["presentation"] = ["look.txt"]
        ws.save(self.root, flow.TASK, t)
        self.cli("e1")
        self.cli("w1")
        self.source.write_bytes(b"state=1")

        def first_pass():
            self.assertEqual(self.cli("status")["next"], "test then checkpoint")
            key = self.cli("plan")["candidate"]
            self.cli("test", "--trust", key)
            self.cli("checkpoint", "--candidate", key)
            self.assertEqual(self.cli("plan")["missing"], ["presentation change"])

        first_pass()
        # An unchanged plan keeps the checkpoint, also while only the presentation moves.
        look = self.root / "look.txt"
        look.write_bytes(b"blue")
        self.assertNotIn("checkpoint", self.cli("w1"))
        self.assertEqual(self.cli("plan")["missing"], [])
        self.source.write_bytes(b"state=2")
        status = self.cli("status")
        self.assertEqual((status["state"], status["next"]), ("BLOCKED", "w1"))
        for word in ("look.txt", "w1, test and checkpoint"):
            self.assertIn(word, status["reason"])
        self.assertIn("non-presentation", self.cli("plan", fail=True))
        look.unlink()
        self.assertIn("first pass starts again", self.cli("w1")["checkpoint"])
        first_pass()
        look.write_bytes(b"blue")
        self.finish()

    # A running check

    def test_a_short_wait_covers_another_short_command(self):
        with ws.lease(self.root):
            start = time.monotonic()
            with self.assertRaises(ws.Busy), ws.lease(self.root):
                self.fail()
            self.assertLess(time.monotonic() - start, 0.5)
            with self.assertRaises(ws.Busy), ws.lease(self.root, 0.3):
                self.fail()
        held = ws.lease(self.root)
        held.__enter__()
        timer = threading.Timer(0.3, held.__exit__, (None, None, None))
        timer.start()
        self.addCleanup(timer.join)
        with ws.lease(self.root, 5):
            self.assertLess(time.monotonic() - start, 5)

    def test_a_writing_command_waits_for_another_short_one(self):
        self.setup_task()
        for name, command in (("question", ("status", "--brief")), ("step", ("w1",))):
            with self.subTest(name=name):
                held = ws.lease(self.root)
                held.__enter__()
                timer = threading.Timer(0.5, held.__exit__, (None, None, None))
                timer.start()
                result = self.cli(*command)
                timer.join()
                self.assertEqual("busy" in result, name == "question")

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
