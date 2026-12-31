"""Exercise opt-in composition against synthetic linked worktrees only."""

from pathlib import Path
import shutil
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_delivery
import test_preflight
from freeze_fixture import freeze, reopen
import combine
import lanes
import workspace as ws


class CompositionFixture(test_preflight.Fixture):
    git = test_delivery.Integration.git

    def setUp(self):
        super().setUp()
        self.cfg["delivery"] = "main"
        self.store()
        for name in ("right file.txt", "base.txt"):
            (self.root / name).write_bytes(b"before")
        self.cli("adapt", "--apply")
        self.git("init", "-q", "-b", "main")
        self.git("config", "core.autocrlf", "false")
        self.git("add", ".")
        self.git("commit", "-qm", "start")
        self.initial = self.git("rev-parse", "HEAD")
        self.git("switch", "-c", "left")
        self.other = self.base / "sibling"
        self.git("worktree", "add", "-b", "right", str(self.other))
        self.source.write_bytes(b"state=1")
        self.git("commit", "-qam", "left")
        (self.other / "right file.txt").write_bytes(b"right")
        self.git("commit", "-qam", "right", root=self.other)
        self.queue = lanes.Queue(self.root)

    def at(self, root, *args, **kwargs):
        before = self.root
        try:
            self.root = root
            return self.cli(*args, **kwargs)
        finally:
            self.root = before

    def ready(self, root, *options, fail=False):
        freeze(lambda *args: self.at(root, *args), self.at(root, "plan"))
        return self.at(root, "delivery", "ready", *options, fail=fail)


class Everyday(CompositionFixture):
    FINDER = b"\0\0\0\1Bud1" + bytes(32)

    def third(self):
        tree = self.base / "third"
        self.git("worktree", "add", "-q", "-b", "third", str(tree), "main")
        (tree / "base.txt").write_bytes(b"third")
        self.git("commit", "-qam", "third", root=tree)
        return tree

    def test_a_deleted_worktree_frees_its_place(self):
        queue = lanes.Queue(self.other)
        queue.reserve()
        self.assertEqual(self.queue.update("status")["position"], None)
        self.queue.update("reserve")
        self.assertFalse(self.queue.update("status")["ready"])
        shutil.rmtree(self.other)
        self.assertTrue(self.queue.update("status")["ready"])

    def test_an_unclear_worktree_list_frees_nothing(self):
        lanes.Queue(self.other).reserve()
        self.queue.update("reserve")
        shutil.rmtree(self.other)
        with patch.object(lanes, "worktrees", return_value=None):
            self.assertFalse(self.queue.update("status")["ready"])

    def test_a_locked_worktree_on_a_disconnected_disk_keeps_its_place(self):
        lanes.Queue(self.other).reserve()
        self.queue.update("reserve")
        self.git("worktree", "lock", "--reason", "Portable disk", str(self.other))
        away = self.base / "away"
        self.other.rename(away)
        self.assertFalse(self.queue.update("status")["ready"])
        away.rename(self.other)
        self.git("worktree", "unlock", str(self.other))
        self.assertFalse(self.queue.update("status")["ready"])
        shutil.rmtree(self.other)
        self.assertTrue(self.queue.update("status")["ready"])

    def test_an_offer_of_a_deleted_worktree_is_never_combined(self):
        third = self.third()
        for root in (self.root, self.other, third):
            self.ready(root)
        shutil.rmtree(third)
        self.assertEqual(len(self.cli("delivery", "candidates")["candidates"]), 2)
        result = self.cli("delivery", "combine")
        self.assertEqual(self.git("show", result["head"] + ":base.txt"), "before")

    def test_batch_rechecks_sources_without_a_candidates_preview(self):
        third = self.third()
        for root in (self.root, self.other, third):
            self.ready(root)
        self.cli("turn", "join", "--job", "left")
        self.git("worktree", "remove", str(third))
        with patch.object(lanes, "worktrees", return_value=None):
            self.cli("turn", "take", "--job", "left", "--batch", fail=True)
            self.cli("delivery", "combine", fail=True)
            self.assertEqual(len(self.cli("delivery", "candidates")["candidates"]), 3)
        result = self.cli("turn", "take", "--job", "left", "--batch")["batch"]
        self.assertEqual(self.git("show", result["head"] + ":base.txt"), "before")
        self.assertEqual(len(self.cli("delivery", "candidates")["candidates"]), 2)

    def test_own_records_and_finder_files_leave_a_clean_revision(self):
        (self.root / ".DS_Store").write_bytes(self.FINDER)
        self.assertEqual(lanes.unclean(self.root), [])
        self.cli("turn", "join", "--job", "clean")
        self.cli("turn", "leave", "--job", "clean")
        for name, data in ((".DS_Store", b"input of the build"), ("app copy.py", self.FINDER), ("notes.txt", b"x")):
            with self.subTest(name=name):
                (self.root / name).write_bytes(data)
                self.assertIn(name, self.cli("turn", "join", "--job", "dirty", fail=True))
                (self.root / name).unlink()
        self.source.write_bytes(b"state=2")
        self.assertIn("app.py", self.cli("turn", "join", "--job", "dirty", fail=True))
        self.git("add", "app.py")
        self.assertIn("app.py", self.cli("turn", "join", "--job", "dirty", fail=True))

    def test_a_tracked_finder_file_or_task_is_still_a_change(self):
        (self.root / ".DS_Store").write_bytes(self.FINDER)
        self.git("add", "-f", ".DS_Store")
        self.assertEqual(lanes.unclean(self.root), [".DS_Store"])
        self.git("commit", "-qm", "tracked")
        (self.root / ".DS_Store").write_bytes(self.FINDER + b"new")
        self.assertEqual(lanes.unclean(self.root), [".DS_Store"])

    def test_the_long_check_of_another_project_is_named(self):
        with lanes.heavy(root=self.base / "neighbour"):
            with self.assertRaisesRegex(ValueError, "neighbour"):
                with lanes.heavy(wait=0):
                    self.fail("Two long checks at once")
        # Nobody is blamed for a check that already ended, and a failed note never stops one.
        with patch.object(lanes.Queue, "save", side_effect=OSError), lanes.heavy(root=self.base / "second"):
            with self.assertRaises(ValueError) as caught, lanes.heavy(wait=0):
                self.fail("Two long checks at once")
        self.assertNotIn("neighbour", str(caught.exception))


class Compose(CompositionFixture):
    def test_rebuild_one_frozen_source_after_main_drift(self):
        self.cli("delivery", "rebuild", fail=True)
        freeze(self.cli, self.cli("plan"))
        self.cli("delivery", "rebuild", fail=True)
        old = self.git("rev-parse", "HEAD")
        target = self.base / "target"
        self.git("worktree", "add", str(target), "main")
        (target / "base.txt").write_bytes(b"advanced")
        self.git("commit", "-qam", "update", root=target)
        result = self.cli("delivery", "rebuild")
        self.assertFalse(result["admission"])
        self.assertEqual(result["sources"], [old])
        self.assertEqual(result["destination_changes"], ["base.txt"])
        self.assertEqual(result["original_base"], self.initial)
        self.assertEqual(result["base"], self.git("rev-parse", "main"))
        self.assertEqual(self.git("show", result["head"] + ":base.txt"), "advanced")
        self.assertEqual(self.git("show", result["head"] + ":app.py"), "state=1")
        self.assertEqual(self.git("rev-parse", "HEAD"), old)
        self.cli("delivery", "reserve", fail=True)
        (target / "app.py").write_bytes(b"state=9")
        self.git("commit", "-qam", "overlap", root=target)
        self.assertIn("feature path", self.cli("delivery", "rebuild", fail=True))

    def test_combines_exact_sources_without_updating_refs_worktrees_or_indexes(self):
        left = self.ready(self.root, "--component", "draft")
        right = self.ready(self.other, "--contract", "read")
        self.assertEqual(self.cli("coordinate")["delivery"]["next"], "delivery combine")
        self.assertIn("Already offered", self.cli("qualify", "--trust", self.key(), fail=True))
        self.assertIn("Already offered", self.cli("delivery", "reserve", fail=True))
        indexes = [Path(self.git("rev-parse", "--path-format=absolute", "--git-path", "index",
                                 root=path)) for path in (self.root, self.other)]
        original = [ws.checksum(i) for i in indexes]
        refs = self.git("show-ref")
        trees = self.git("worktree", "list", "--porcelain")
        self.git("config", "commit.gpgsign", "true")
        self.git("config", "gpg.program", "missing-test-signing-program")
        self.git("config", "merge.fixture.driver", "missing-test-merge-command")
        result = self.cli("delivery", "combine")
        self.assertFalse(result["admission"])
        self.assertFalse(result["advanced"])
        self.assertEqual(self.at(self.other, "delivery", "combine"), result)
        self.assertEqual(self.git("show-ref"), refs)
        self.assertEqual(self.git("worktree", "list", "--porcelain"), trees)
        self.assertEqual([ws.checksum(i) for i in indexes], original)
        self.assertEqual(self.source.read_bytes(), b"state=1")
        self.assertEqual((self.root / "right file.txt").read_bytes(), b"before")
        self.assertEqual((self.other / "app.py").read_bytes(), b"state=0")
        head = result["head"]
        self.assertEqual(self.git("rev-parse", head + "^{tree}"), result["tree"])
        self.assertEqual(self.git("show", head + ":right file.txt"), "right")
        self.assertEqual(self.git("show", head + ":app.py"), "state=1")
        self.assertEqual(self.git("rev-list", "--parents", "-1", head).split(),
                         [head, self.initial, *sorted((left["head"], right["head"]))])
        self.assertFalse(self.queue.update()["pending"])
        isolated = self.base / "combined"
        self.git("worktree", "add", "--detach", str(isolated), head)
        self.at(isolated, "verify", fail=True)
        self.assertEqual(self.at(isolated, "admit", "status")["next"], "admit review")
        self.at(isolated, "delivery", "reserve", fail=True)
        freeze(lambda *args: self.at(isolated, *args), self.at(isolated, "plan"))
        reserved = self.at(isolated, "delivery", "reserve", "--include", left["head"],
                           "--include", right["head"])
        self.assertTrue(reserved["ready"])
        self.assertEqual(reserved["head"], head)

    def test_managed_combined_candidate_starts_at_destination_and_verifies_once(self):
        from test_flow import Work
        self.ready(self.root)
        self.ready(self.other)
        result = self.cli("delivery", "combine")
        with (self.root / ".git/info/exclude").open("ab") as stream:
            stream.write(b"\n/.loom/task.json\n")
        isolated = self.base / "integration"
        self.git("worktree", "add", "--detach", str(isolated), result["base"])
        self.root = isolated
        task = Work.setup_task(self, begin=False)
        task["packages"][0]["paths"].append("right file.txt")
        ws.save(self.root, ".loom/task.json", task)
        self.cli("e1")
        self.cli("w1")
        self.git("merge", "--ff-only", result["head"])
        p = self.cli("plan")
        self.assertEqual(p["task"]["changed"], ["app.py", "right file.txt"])
        freeze(self.cli, p)
        self.cli("delivery", "reserve", "--include", result["sources"][0],
                 "--include", result["sources"][1])
        self.cli("qualify", "--trust", p["candidate"])
        Work.review(self, p["candidate"])
        Work.review(self, p["candidate"], "qa", "technical")
        self.cli("seal")
        self.assertEqual(self.cli("verify")["status"], "verified")

    def test_fast_forward_preserves_unrelated_edits_and_rejects_overlap_or_rule_drift(self):
        self.ready(self.root)
        self.ready(self.other)
        target = self.base / "target"
        self.git("worktree", "add", str(target), "main")
        (target / "base.txt").write_bytes(b"latest")
        self.git("commit", "-qam", "independent", root=target)
        result = self.cli("delivery", "combine")
        self.assertTrue(result["advanced"])
        self.assertEqual(result["base"], self.git("rev-parse", "main"))
        self.assertEqual(self.git("show", result["head"] + ":base.txt"), "latest")
        (target / "app.py").write_bytes(b"state=2")
        self.git("commit", "-qam", "overlap", root=target)
        self.assertIn("feature path", self.cli("delivery", "combine", fail=True))
        (target / "app.py").write_bytes(b"state=0")
        (target / "request.txt").write_bytes(b"changed requirement")
        self.git("commit", "-qam", "new policy", root=target)
        self.assertIn("Protected", self.cli("delivery", "combine", fail=True))

    def test_consent_withdrawal_and_declarations(self):
        self.cli("delivery", "ready", fail=True)
        self.ready(self.root, "--contract", "API", "--component", "View")
        self.cli("delivery", "ready", fail=True)
        self.cli("delivery", "combine", fail=True)
        self.assertFalse(self.at(self.other, "delivery", "withdraw")["withdrawn"])
        self.ready(self.other, "--contract", "api")
        self.assertIn("overlap", self.cli("delivery", "combine", fail=True))
        self.assertTrue(self.at(self.other, "delivery", "withdraw")["withdrawn"])
        self.at(self.other, "delivery", "ready", "--component", "view")
        self.assertIn("overlap", self.cli("delivery", "combine", fail=True))
        reopen(self.cli, "A new finding requires scope review")
        remaining = self.cli("delivery", "candidates")["candidates"]
        self.assertEqual(len(remaining), 1)
        self.assertFalse(remaining[0]["mine"])

    def test_registry_expiry_and_missing_proof_fail_closed(self):
        self.ready(self.root)
        self.ready(self.other)
        path = combine.registry(self.queue)
        rows = combine.load(path, self.queue.key)
        rows[0].update(issued=1, expires=1 + lanes.TTL)
        combine.save(path, self.queue.key, rows)
        self.cli("delivery", "combine", fail=True)
        self.assertEqual(len(self.cli("delivery", "candidates")["candidates"]), 1)
        rows[1].pop("proof")
        combine.save(path, self.queue.key, rows)
        self.cli("delivery", "candidates", fail=True)
        self.cli("delivery", "combine", fail=True)

    def test_guarded_inputs_and_reservations(self):
        self.cli("delivery", "ready", "--include=--help", fail=True)
        self.cli("delivery", "combine", "--branch", "MAIN", fail=True)
        self.cli("delivery", "candidates", "--component", "ignored", fail=True)
        freeze(self.cli, self.cli("plan"))
        self.queue.reserve()
        self.assertIn("reservation", self.cli("delivery", "ready", fail=True))
        self.queue.update("cancel")
        self.source.write_bytes(b"state=2")
        self.assertIn("clean", self.cli("delivery", "ready", fail=True))
        self.source.write_bytes(b"state=1")
        self.git("config", "filter.never.clean", "missing-test-program")
        self.assertIn("filter", self.cli("delivery", "ready", fail=True))
        self.git("config", "--unset", "filter.never.clean")
        self.git("symbolic-ref", "refs/heads/alias", "refs/heads/left")
        self.git("symbolic-ref", "HEAD", "refs/heads/alias")
        self.assertIn("exact local branch", self.cli("delivery", "ready", fail=True))
        self.git("symbolic-ref", "HEAD", "refs/heads/left")
        self.git("update-index", "--assume-unchanged", "app.py")
        self.assertIn("hidden", self.cli("delivery", "ready", fail=True))

    def test_managed_package_adds_its_own_scope(self):
        self.source.write_bytes(b"state=0")
        self.git("commit", "-qam", "prepare managed baseline")
        exclude = self.root / ".git/info/exclude"
        with exclude.open("ab") as stream:
            stream.write(b"\n/.loom/task.json\n")
        test_preflight.test_flow.Work.setup_task(self, mode="MICRO")
        self.git("commit", "-qam", "managed implementation")
        self.ready(self.root)
        self.ready(self.other, "--component", "DRAFT")
        self.assertIn("overlap", self.cli("delivery", "combine", fail=True))

    def test_actual_overlap_and_protected_change_cannot_be_declared_away(self):
        (self.other / "app.py").write_bytes(b"state=7")
        self.git("commit", "-qam", "also edits left", root=self.other)
        self.ready(self.root, "--component", "left")
        self.ready(self.other, "--component", "right")
        self.assertIn("overlap", self.cli("delivery", "combine", fail=True))
        self.cli("delivery", "withdraw")
        reopen(self.cli, "Revisit the changed binding inputs")
        (self.root / ".loom" / ".gitignore").write_bytes(b"/local/\n# policy change\n")
        self.git("commit", "-qam", "policy")
        self.assertIn("Protected", self.ready(self.root, fail=True))

    def test_reverting_another_feature_cannot_disguise_stacked_work(self):
        self.git("merge", "--no-edit", "left", root=self.other)
        (self.other / "app.py").write_bytes(b"state=0")
        self.git("commit", "-qam", "undo left", root=self.other)
        self.ready(self.root)
        self.ready(self.other)
        self.assertIn("stacked", self.cli("delivery", "combine", fail=True))
