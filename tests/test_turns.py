"""Exercise a real shared Git directory and isolated worktrees, without publishing."""

from pathlib import Path
import shutil
import sys
import time
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_combine
import lanes
import turns
import workarea
import workspace as ws


class Turns(test_combine.CompositionFixture):

    def other_turn(self, *args, **kwargs):
        return self.at(self.other, "turn", *args, **kwargs)

    def test_four_base_changes_keep_position_but_retire_tickets(self):
        self.cli("turn", "join", "--job", "tooltip")
        self.cli("turn", "take", "--job", "tooltip")
        self.other_turn("join", "--job", "later", "--urgent")
        for i in range(4):
            self.assertEqual(self.cli("turn", "status")["position"], 1)
            pair = self.queue.reserve()
            old = self.git("rev-parse", "main")
            new = self.git("commit-tree", "main^{tree}", "-p", old, "-m", "docs")
            self.git("update-ref", "refs/heads/main", new, old)
            with self.assertRaises(ValueError):
                self.queue.check(pair)
            self.git("merge", "-q", "--no-edit", "main")
            self.assertEqual(self.cli("turn", "status")["retries"], i + 1)
        self.assertEqual(self.other_turn("status")["position"], 2)
        final = self.queue.reserve()
        self.git("update-ref", "refs/heads/main", final[0], final[1])
        result = self.cli("turn", "finish", "--job", "tooltip")
        self.assertFalse(result["admission"])
        self.assertEqual(result["retries"], 4)
        self.assertTrue(self.other_turn("status")["can_take"])

    def test_fairness_window_expiry_and_legacy_gate(self):
        now = int(time.time())
        with patch("turns.time.time", return_value=now):
            self.cli("turn", "join", "--job", "large", "--seconds", "3600")
            self.other_turn("join", "--job", "small", "--seconds", "20")
            self.assertEqual(self.cli("turn", "status")["position"], 2)
            with self.assertRaises(ValueError):
                self.queue.reserve()
            self.other_turn("take", "--job", "small")
            self.assertFalse(self.cli("turn", "status")["can_take"])
        with patch("turns.time.time", return_value=now + turns.WINDOW + 1):
            self.assertTrue(self.cli("turn", "status")["can_take"])
            self.other_turn("join", "--job", "again", "--urgent")
            self.other_turn("leave", "--job", "again")
        with patch("turns.time.time", return_value=now + turns.MAX_AGE + 5):
            # Simulate the large task waiting behind a long existing admission.
            old = dict(joined=now, order=1)
            new = dict(joined=now + turns.MAX_AGE, urgent=True, dependents=64,
                       retries=4, estimate=1, risk="critical", order=2)
            self.assertLess(turns.priority(old, time.time()), turns.priority(new, time.time()))

    def test_pass_preserves_turn_and_never_passes_ticket(self):
        other = lanes.Queue(self.other)
        self.cli("turn", "join", "--job", "tool")
        self.other_turn("join", "--job", "tool", fail=True)
        self.other_turn("leave", "--job", "tool", fail=True)
        self.cli("turn", "take", "--job", "tool")
        ticket = self.queue.reserve()
        self.cli("turn", "pass", "--job", "tool", "--to", other.owner, fail=True)
        self.queue.update("cancel")
        self.cli("turn", "pass", "--job", "tool", "--to", "0" * 64, fail=True)
        self.cli("turn", "pass", "--job", "tool", "--to", other.owner)
        self.assertIsNone(self.cli("turn", "status")["position"])
        self.assertEqual(self.other_turn("status")["position"], 1)
        with self.assertRaises(ValueError):
            other.check(ticket)
        with self.assertRaises(ValueError):
            other.reserve()
        self.git("merge", "--no-edit", ticket[0], root=self.other)
        self.assertNotEqual(other.reserve()[2], ticket[2])

    def test_drain_existing_reservation_and_yield(self):
        pair = self.queue.reserve()
        self.other_turn("join", "--job", "other")
        self.other_turn("take", "--job", "other", fail=True)
        self.queue.check(pair)
        self.queue.update("cancel")
        self.other_turn("take", "--job", "other")
        self.cli("turn", "join", "--job", "urgent", "--urgent")
        self.other_turn("yield", "--job", "other")
        self.assertTrue(self.cli("turn", "status")["can_take"])
        self.cli("turn", "leave", "--job", "urgent")
        turns.path(self.queue).write_bytes(b"{}")
        self.cli("turn", "status", fail=True)
        self.cli("delivery", "status", fail=True)

    def test_opt_in_batch_uses_only_compatible_frozen_offers(self):
        self.ready(self.root, "--component", "left")
        self.ready(self.other, "--component", "right")
        self.cli("turn", "join", "--job", "paired")
        result = self.cli("turn", "take", "--job", "paired", "--batch")
        combined = result["batch"]
        self.assertTrue(combined["prepared"])
        self.assertFalse(combined["admission"])
        self.assertEqual(self.git("rev-parse", "main"), self.initial)
        self.assertEqual(self.git("show", combined["head"] + ":right file.txt"), "right")
        self.assertEqual(len(combined["sources"]), 2)

    def test_reject_conflicting_batch(self):
        self.ready(self.root, "--contract", "shared")
        self.ready(self.other, "--contract", "shared")
        self.cli("turn", "join", "--job", "paired")
        self.cli("turn", "take", "--job", "paired", "--batch", fail=True)
        self.assertIsNone(self.cli("turn", "status")["window_until"])

    def test_owned_trees_keep_ignored_or_unconfirmed_files(self):
        opened = self.cli("area", "open", "--job", "demo")
        self.assertNotIn(self.root, Path(opened["scratch"]).parents)
        self.at(self.other, "area", "close", "--job", "demo", "--idle", fail=True)
        self.cli("area", "tree", "--job", "demo", "--name", "../bad", fail=True)
        safe = Path(self.cli("area", "tree", "--job", "demo", "--name", "one")["created"])
        keep = Path(self.cli("area", "tree", "--job", "demo", "--name", "two")["created"])
        self.assertEqual(self.cli("area", "close", "--job", "demo")["removed"], [])
        with (self.root / ".git/info/exclude").open("a") as f:
            f.write("\n*.private\n")
        data = keep / "only.private"
        data.write_bytes(b"unique")
        self.assertFalse(self.git("status", "--porcelain", root=keep))
        result = self.cli("area", "close", "--job", "demo", "--idle")
        self.assertEqual(result["removed"], ["one"])
        self.assertFalse(safe.exists())
        self.assertIn(self.git("rev-parse", "HEAD"), (Path(opened["evidence"]) / "tree-one.json").read_text())
        self.assertEqual(data.read_bytes(), b"unique")
        self.assertEqual(result["retained"], ["two"])

    def test_clean_status_cannot_hide_private_content(self):
        self.cli("area", "open", "--job", "demo")
        tree = Path(self.cli("area", "tree", "--job", "demo", "--name", "qa")["created"])
        self.git("update-index", "--assume-unchanged", "base.txt", root=tree)
        (tree / "base.txt").write_text("local")
        self.assertFalse(self.git("status", "--porcelain", root=tree))
        self.assertEqual(self.cli("area", "close", "--job", "demo", "--idle")["retained"], ["qa"])
        self.assertEqual((tree / "base.txt").read_text(), "local")
        self.assertRaises(ValueError, workarea.label, "nul")

    def test_long_run_and_reverted_destination_cannot_revive_a_ticket(self):
        self.cli("turn", "join", "--job", "long")
        self.cli("turn", "take", "--job", "long")
        pair = self.queue.reserve()
        self.other_turn("join", "--job", "second")
        with patch("turns.time.time", return_value=int(time.time()) + turns.WINDOW + 5):
            self.git("update-ref", "refs/heads/main", self.git("rev-parse", "right"))
            self.assertEqual(self.other_turn("status")["position"], 2)
            self.git("update-ref", "refs/heads/main", pair[1])
            with self.assertRaises(ValueError):
                self.queue.check(pair)
            self.assertEqual(self.cli("turn", "status")["position"], 1)

    def test_cancel_expiry_and_empty_registry(self):
        self.cli("turn", "join", "--job", "long")
        self.cli("turn", "take", "--job", "long")
        self.queue.reserve()
        self.queue.update("cancel")
        self.git("update-ref", "refs/heads/main", self.git("rev-parse", "right"))
        with patch("turns.time.time", return_value=int(time.time()) + turns.WAIT + 5):
            self.assertNotIn("tasks", self.cli("delivery", "status"))
        self.assertFalse(turns.path(self.queue).exists())

    def test_a_lone_job_keeps_its_turn_until_somebody_waits(self):
        now = int(time.time())
        self.cli("turn", "join", "--job", "lone")
        # The owner reviews for a while before taking the turn, and nobody else is there.
        with patch("turns.time.time", return_value=now + turns.GRACE + 60):
            self.cli("turn", "take", "--job", "lone")
        # The preparation takes longer than the window. The reservation still works.
        late = now + turns.GRACE + turns.WINDOW + 120
        with patch("turns.time.time", return_value=late), patch("lanes.time.time", return_value=late):
            self.assertEqual(self.cli("turn", "status")["position"], 1)
            self.queue.reserve()
            self.queue.update("cancel")

    def test_an_idle_job_never_holds_somebody_who_waits(self):
        now = int(time.time())
        other = lanes.Queue(self.other)
        self.cli("turn", "join", "--job", "idle")
        with self.assertRaises(ValueError):
            other.reserve()  # Within the first two minutes the place is still taken.
        late = now + turns.GRACE + 5
        with patch("turns.time.time", return_value=late), patch("lanes.time.time", return_value=late):
            other.reserve()
            other.update("cancel")
        self.cli("turn", "join", "--job", "idle")
        self.cli("turn", "take", "--job", "idle")
        late = int(time.time()) + turns.WINDOW + 5
        with patch("turns.time.time", return_value=late), patch("lanes.time.time", return_value=late):
            self.other_turn("join", "--job", "next")
            self.assertTrue(self.other_turn("take", "--job", "next")["can_take"])

    def test_second_read_and_candidate_list_fence_a_transient_change(self):
        pair = self.queue.reserve()
        other = self.git("rev-parse", "right")
        with patch.object(lanes.Queue, "revisions", side_effect=[(other, pair[1]), (other, other)]):
            self.other_turn("join", "--job", "concurrent", fail=True)
        with self.assertRaises(ValueError):
            self.queue.check(pair)
        pair = self.queue.reserve()
        self.git("update-ref", "refs/heads/main", other)
        self.cli("delivery", "candidates")
        self.git("update-ref", "refs/heads/main", pair[1])
        with self.assertRaises(ValueError):
            self.queue.check(pair)

    def test_busy_owner_never_sleeps_and_waiter_releases_checkout(self):
        import workspace
        self.queue.reserve()
        self.other_turn("join", "--job", "second")

        def wake(seconds):
            with workspace.lease(self.other):
                self.queue.update("cancel")

        # POSIX subprocess waits also call time.sleep while Git owns the checkout
        # lease. Only the queue's wait loop should invoke our simulated peer.
        system_sleep = time.sleep
        with patch.object(turns, "time", wraps=time) as clock:
            clock.sleep.side_effect = wake
            self.assertIs(time.sleep, system_sleep)
            self.assertTrue(self.other_turn("wait", "--job", "second")["can_take"])
            clock.sleep.assert_called_once_with(1)
        self.other_turn("take", "--job", "second")
        lanes.Queue(self.other).reserve()
        with patch.object(turns, "time", wraps=time) as clock:
            clock.sleep.side_effect = AssertionError
            self.assertTrue(self.other_turn("wait", "--job", "second")["holding"])
            clock.sleep.assert_not_called()

    def test_reject_external_filters_for_managed_trees(self):
        self.cli("area", "open", "--job", "demo")
        self.git("config", "filter.sample.smudge", "unused")
        self.cli("area", "tree", "--job", "demo", "--name", "qa", fail=True)
        self.assertEqual(self.cli("area", "status", "--job", "demo")["roles"], [])

    def test_a_role_with_a_deleted_folder_says_how_to_free_its_name(self):
        self.cli("area", "open", "--job", "demo")
        tree = Path(self.cli("area", "tree", "--job", "demo", "--name", "qa")["created"])
        kept = Path(self.cli("area", "tree", "--job", "demo", "--name", "keep")["created"])
        (kept / "draft.txt").write_bytes(b"own work")
        shutil.rmtree(tree)
        self.assertEqual(self.cli("area", "close", "--job", "demo", "--idle")["missing"], ["qa"])
        self.assertIn("git worktree prune", self.cli("area", "tree", "--job", "demo", "--name", "qa", fail=True))
        self.git("worktree", "prune")
        self.assertEqual(self.cli("area", "tree", "--job", "demo", "--name", "qa")["created"], str(tree))

    def test_a_job_of_an_earlier_version_survives_a_new_device_number(self):
        with patch.object(ws, "volume", side_effect=lambda path, info: info.st_dev):
            self.cli("area", "open", "--job", "demo")
            tree = Path(self.cli("area", "tree", "--job", "demo", "--name", "qa")["created"])
        with patch.object(ws, "volume", return_value="volume"):
            self.assertEqual(self.cli("area", "status", "--job", "demo")["roles"], ["qa"])
            # Now the device number changes. The volume ID stays.
            with patch.object(ws, "former", return_value="0" * 64), \
                    patch.object(workarea, "identity", wraps=lambda path, former=False: "0" * 64 if former else
                                 ws.digest([str(path), "volume", path.lstat().st_ino])):
                self.assertEqual(self.cli("area", "close", "--job", "demo", "--idle")["removed"], ["qa"])
        self.assertFalse(tree.exists())

    def test_yield_gives_up_even_critical_priority(self):
        self.cli("turn", "join", "--job", "urgent", "--urgent", "--risk", "critical")
        self.cli("turn", "take", "--job", "urgent")
        self.other_turn("join", "--job", "slow", "--risk", "local", "--seconds", "86400")
        self.assertEqual(self.cli("turn", "yield", "--job", "urgent")["position"], 2)

    def test_keep_metadata_and_reject_reused_task_name(self):
        area = self.cli("area", "open", "--job", "finish")
        self.cli("area", "close", "--job", "finish", "--idle")
        self.cli("area", "open", "--job", "finish", fail=True)
        self.assertFalse(Path(area["task"]).exists())
        self.cli("area", "open", "--job", "demo")
        tree = Path(self.cli("area", "tree", "--job", "demo", "--name", "qa")["created"])
        admin = Path(self.git("rev-parse", "--absolute-git-dir", root=tree))
        private = admin / "logs" / "only.private"
        private.parent.mkdir(exist_ok=True)
        private.write_bytes(b"only copy")
        self.assertEqual(self.cli("area", "close", "--job", "demo", "--idle")["retained"], ["qa"])
        self.assertEqual(private.read_bytes(), b"only copy")

    @unittest.skipUnless(os.name == "nt", "NTFS stream")
    def test_keep_alternate_stream(self):
        self.cli("area", "open", "--job", "demo")
        tree = Path(self.cli("area", "tree", "--job", "demo", "--name", "qa")["created"])
        stream = tree / "base.txt:private"
        stream.write_bytes(b"unique")
        self.assertEqual(self.cli("area", "close", "--job", "demo", "--idle")["retained"], ["qa"])
        self.assertEqual(stream.read_bytes(), b"unique")

    def test_a_job_of_a_deleted_worktree_can_be_closed(self):
        self.other_area = lambda *args, **kw: self.at(self.other, "area", *args, "--job", "demo", **kw)
        self.other_area("open")
        self.other_area("tree", "--name", "qa")
        kept = Path(self.other_area("tree", "--name", "kept")["created"])
        (kept / "base.txt").write_bytes(b"unique")
        self.cli("area", "close", "--job", "demo", "--idle", fail=True)
        shutil.rmtree(self.other)
        self.assertEqual(self.cli("area", "status", "--job", "demo")["roles"], ["kept", "qa"])
        self.cli("area", "tree", "--job", "demo", "--name", "new", fail=True)
        result = self.cli("area", "close", "--job", "demo", "--idle")
        self.assertEqual((result["removed"], result["retained"]), (["qa"], ["kept"]))
        self.assertEqual((kept / "base.txt").read_bytes(), b"unique")

    def test_a_tree_deleted_by_hand_does_not_keep_the_job_open(self):
        self.cli("area", "open", "--job", "demo")
        tree = Path(self.cli("area", "tree", "--job", "demo", "--name", "qa")["created"])
        shutil.rmtree(tree)
        self.assertEqual(self.cli("area", "close", "--job", "demo")["retained"], ["qa"])
        result = self.cli("area", "close", "--job", "demo", "--idle")
        self.assertEqual((result["removed"], result["missing"], result["retained"]), ([], ["qa"], []))

    def test_a_moved_tree_keeps_its_own_commit(self):
        self.cli("area", "open", "--job", "demo")
        tree = Path(self.cli("area", "tree", "--job", "demo", "--name", "qa")["created"])
        (tree / "base.txt").write_bytes(b"unique")
        self.git("commit", "-qam", "Only here", root=tree)
        head = self.git("rev-parse", "HEAD", root=tree)
        tree.rename(self.base / "moved")
        self.assertEqual(self.cli("area", "close", "--job", "demo", "--idle")["missing"], ["qa"])
        self.assertEqual(self.git("rev-parse", "HEAD", root=self.base / "moved"), head)
        self.git("worktree", "repair", str(self.base / "moved"))
        self.assertIn(head, self.git("worktree", "list", "--porcelain"))

    def test_an_area_of_an_earlier_version_stays_with_its_owner(self):
        with patch.object(ws, "volume", side_effect=lambda path, info: info.st_dev):
            self.cli("area", "open", "--job", "demo")
            self.cli("area", "tree", "--job", "demo", "--name", "qa")
        with patch.object(ws, "volume", return_value="volume"):
            self.at(self.other, "area", "close", "--job", "demo", "--idle", fail=True)
            self.assertEqual(self.cli("area", "close", "--job", "demo", "--idle")["removed"], ["qa"])

    def test_an_older_git_without_the_newer_listing_still_works(self):
        real = lanes.git

        def older(root, *args, **more):
            if args[:2] == ("worktree", "list") and "-z" in args:
                raise ValueError("usage")
            return real(root, *args, **more)

        expected = lanes.checkouts(self.root)
        self.assertEqual(len(expected[0]), 2)
        with patch.object(lanes, "git", older):
            self.assertEqual(lanes.checkouts(self.root), expected)
            self.cli("turn", "status")
        with patch.object(lanes, "git", side_effect=[ValueError(), "worktree /a\n/b\nHEAD 1"]), \
                self.assertRaisesRegex(ValueError, "Unclear"):
            lanes.listing(self.root)

    @unittest.skipIf(os.name == "nt" or not hasattr(os, "geteuid") or os.geteuid() == 0, "POSIX permissions")
    def test_a_closed_folder_of_another_worktree_stops_nothing(self):
        closed = self.base / "closed"
        closed.mkdir()
        self.git("worktree", "add", "-q", "--detach", str(closed / "tree"))
        closed.chmod(0)
        try:
            self.assertFalse(lanes.checkouts(self.root)[1])
            self.cli("turn", "status")
        finally:
            closed.chmod(0o700)

    @unittest.skipIf(os.name == "nt", "POSIX groups")
    def test_a_private_group_opens_nothing(self):
        (self.base / "place").mkdir(mode=0o700)
        os.chmod(self.base / "place", 0o770)
        for alone in (True, False):
            with patch.object(lanes, "alone", return_value=alone):
                if alone:
                    self.assertTrue(lanes.plain(self.base / "place", True))
                else:
                    with self.assertRaisesRegex(ValueError, "chmod go-w"):
                        lanes.plain(self.base / "place", True)
        os.chmod(self.base / "place", 0o707)
        with patch.object(lanes, "alone", return_value=True), self.assertRaises(ValueError):
            lanes.plain(self.base / "place", True)

    @unittest.skipIf(os.name == "nt", "POSIX groups")
    def test_only_a_group_of_one_person_is_private(self):
        import grp
        import pwd
        me = pwd.getpwuid(os.getuid())
        for name, members, primary, answer in ((me.pw_name, [], 7, True), (me.pw_name, [me.pw_name], 7, True),
                                               (me.pw_name, ["guest"], 7, False), ("staff", [], 7, False),
                                               (me.pw_name, [], 8, False)):
            with self.subTest(name=name, members=members), \
                    patch.object(pwd, "getpwuid", return_value=SimpleNamespace(
                        pw_name=me.pw_name, pw_uid=me.pw_uid, pw_gid=primary)), \
                    patch.object(pwd, "getpwall", return_value=[SimpleNamespace(pw_uid=os.getuid(), pw_gid=7)]), \
                    patch.object(grp, "getgrgid", return_value=SimpleNamespace(gr_name=name, gr_mem=members)):
                self.assertEqual(lanes.alone(7), answer)
                # Another account can have this group as its own without being listed as a member.
                with patch.object(pwd, "getpwall", return_value=[SimpleNamespace(pw_uid=-5, pw_gid=7)]):
                    self.assertFalse(lanes.alone(7))

    @unittest.skipIf(os.name == "nt", "Creating links needs a privilege")
    def test_a_tree_may_hold_the_one_instruction_link(self):
        (self.root / "AGENTS.md").exists() or (self.root / "AGENTS.md").write_bytes(b"Rules")
        (self.root / "CLAUDE.md").symlink_to("AGENTS.md")
        self.git("add", "-A")
        self.git("commit", "-qm", "alias")
        self.cli("area", "open", "--job", "demo")
        result = self.cli("area", "tree", "--job", "demo", "--name", "one")
        self.assertEqual(result["retained"], [])
        changed = Path(self.cli("area", "tree", "--job", "demo", "--name", "two")["created"])
        self.git("update-index", "--assume-unchanged", "CLAUDE.md", root=changed)
        (changed / "CLAUDE.md").unlink()
        (changed / "CLAUDE.md").symlink_to("base.txt")
        closed = self.cli("area", "close", "--job", "demo", "--idle")
        self.assertEqual((closed["removed"], closed["retained"]), (["one"], ["two"]))
        self.cli("area", "open", "--job", "next")
        for name, target in (("CLAUDE.md", "base.txt"), ("CLAUDE.md", "AGENTS.md\n"), ("CLAUDE.md", "../AGENTS.md"),
                             ("GEMINI.md", "AGENTS.md"), ("docs/CLAUDE.md", "AGENTS.md")):
            with self.subTest(name=name, target=target):
                link = self.root / name
                link.parent.mkdir(exist_ok=True)
                if link.is_symlink():
                    link.unlink()
                link.symlink_to(target)
                self.git("add", "-A")
                self.git("commit", "-qm", "other link")
                self.assertIn("Only CLAUDE.md may link",
                              self.cli("area", "tree", "--job", "next", "--name", "one", fail=True))
                self.git("reset", "-q", "--hard", "HEAD~1")
        self.git("rm", "-q", "--cached", "AGENTS.md")
        self.git("commit", "-qm", "dangling")
        self.cli("area", "tree", "--job", "next", "--name", "one", fail=True)

    def test_an_unknown_job_names_the_first_step(self):
        for action in (["status"], ["tree", "--name", "one"], ["close", "--idle"]):
            self.assertIn("Run area open --job demo first", self.cli("area", *action, "--job", "demo", fail=True))
        self.cli("area", "open", "--job", "demo")
        self.cli("area", "close", "--job", "demo", "--idle")
        for action in ("status", "open"):
            self.assertIn("Use a new task ID", self.cli("area", action, "--job", "demo", fail=True))
