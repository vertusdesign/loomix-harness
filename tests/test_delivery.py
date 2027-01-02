"""Integration requires current revisions even when source files do not overlap."""

from pathlib import Path
import subprocess
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_preflight
import lanes
import delivery
import workspace as ws


class Feedback(test_preflight.Fixture):
    def test_tiers_and_missing_native_reports(self):
        self.cfg["reports"] = dict(directory="tmp/proof", files=["stage.json"], check="save")
        self.cfg["preflight"]["tiers"] = {"draft": "visual"}
        self.store()
        self.snapshot()
        self.source.write_bytes(b"state=1")
        preview = self.cli("preflight")
        self.assertEqual(preview["tier"], "integration")
        self.assertEqual(preview["target_seconds"], 900)
        self.assertEqual(preview["deferred"], ["save"])
        self.assertEqual(preview["selected"], ["dep", "lint", "peer"])
        run = self.cli("preflight", "--trust", self.key())
        self.assertFalse(run["admission"])
        from freeze_fixture import freeze
        freeze(self.cli, self.cli("plan"))
        self.cli("qualify", "--trust", self.key(), fail=True)
        self.assertIn("inspect", delivery.elapsed(preview, 901)["next_step"])

    def test_unknowns_widen_and_bad_tier_fails(self):
        self.snapshot()
        self.doc.write_text("New obligation")
        self.assertEqual(self.cli("preflight")["tier"], "critical")
        self.cfg["preflight"]["tiers"] = {"typo": "module"}
        self.store()
        self.cli("plan", fail=True)

    def test_receipt_deferral_retains_models(self):
        graph = dict(name="draft", states=["new", "saved"], initial="new", terminal=["saved"],
                     edges=[["new", "save", "saved", False]])
        self.cfg["models"] = [dict(id="path", graph=graph, argv=["unused"])]
        self.cfg["reports"] = dict(directory="tmp/proof", files=["stage.json"], check="save")
        self.store()
        self.snapshot()
        self.source.write_bytes(b"state=1")
        self.assertIn("path", self.cli("preflight")["selected"])

    def test_missing_baseline_and_critical_tier(self):
        self.cfg["preflight"]["tiers"] = {"draft": "critical"}
        self.store()
        self.assertIsNone(self.cli("preflight")["changed_files"])
        self.snapshot()
        self.source.write_bytes(b"state=1")
        self.assertIn("other", self.cli("preflight")["selected"])

    def test_local_budgets(self):
        spec = self.cfg["preflight"]
        spec["tiers"] = {"outside": "editorial"}
        for level, reason, expected in [("strict", "mapped", 180), ("release", "mapped", None),
                                        ("strict", "inventory-change", None)]:
            r = delivery.effort(spec, {"export/file"}, reason, level)
            self.assertEqual(r["target_seconds"], expected)


class Integration(test_preflight.Fixture):
    def git(self, *args, root=None):
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        return subprocess.check_output(
            ["git", "-c", "user.name=QA", "-c", "user.email=test@example.invalid",
             "-c", "commit.gpgsign=false", *args], cwd=root or self.root,
            stderr=subprocess.DEVNULL, env=env).decode().strip()

    def setUp(self):
        super().setUp()
        self.cfg["delivery"] = "main"
        self.store()
        self.git("init", "-q", "-b", "main")
        self.git("config", "core.autocrlf", "false")
        self.git("add", ".")
        self.git("commit", "-qm", "start")
        self.git("switch", "-c", "left")
        self.other = self.base / "sibling"
        self.git("worktree", "add", "-b", "right", str(self.other))
        self.source.write_bytes(b"state=1")
        self.git("commit", "-qam", "left")
        (self.other / "request.txt").write_bytes(b"Other area")
        self.git("commit", "-qam", "right", root=self.other)
        self.a = lanes.Queue(self.root)
        self.b = lanes.Queue(self.other)

    def freeze(self):
        from freeze_fixture import freeze
        freeze(self.cli, self.cli("plan"))

    def test_review_needs_a_revision_that_can_qualify(self):
        def review(fail=True):
            return self.cli("admit", "review", "--candidate", self.key(), "--role", "product", "--reviewer", "peer",
                            "--author", "builder", "--finding", "Checked a stale save and its recovery.", fail=fail)

        def refused(*words):
            text = review()
            status = self.cli("admit", "status")
            self.assertIn(status["recovery"], text)
            self.assertNotEqual(status["next"], "admit review")
            for word in words:
                self.assertIn(word, text)
            self.assertEqual(status["pending"], ["product"])

        self.source.write_bytes(b"state=2")
        refused("Commit the change", "app.py")
        self.git("commit", "-qam", "more")
        self.git("update-ref", "refs/heads/main", self.b.revisions()[0])
        refused("Merge or rebase onto main", "w1 --base main")
        self.git("merge", "-q", "--no-edit", "main")
        self.assertEqual(self.cli("admit", "status")["next"], "admit review")
        self.assertEqual(review(False)["status"], "frozen")
        self.assertEqual(self.cli("qualify", "--trust", self.key())["status"], "qualified")

    def test_review_on_the_destination_itself_is_refused(self):
        self.git("update-ref", "refs/heads/main", "HEAD")
        self.assertIn("branch of its own", self.cli(
            "admit", "review", "--candidate", self.key(), "--role", "product", "--reviewer", "peer", "--author",
            "builder", "--finding", "Checked a stale save and its recovery.", fail=True))

    def test_a_result_ends_with_its_delivery(self):
        self.freeze()
        self.cli("qualify", "--trust", self.key())
        self.cli("seal")
        self.source.write_bytes(b"state=2")
        self.git("commit", "-qam", "next")
        # The sealed result still waits for its delivery, so its reservation must not stay behind unnoticed.
        self.assertEqual(self.cli("admit", "status")["next"], "admit reopen")
        self.git("update-ref", "refs/heads/main", "HEAD~1")
        self.assertEqual(self.cli("admit", "status")["next"], "admit review")
        self.freeze()
        self.assertEqual(self.cli("qualify", "--trust", self.key())["status"], "qualified")

    def test_project_pool_spans_worktrees_and_sanitized_children(self):
        import gate
        import resources
        self.cfg["resources"] = {"runner_state_dir": "project", "gui": ["dep"], "wait_seconds": 0}
        self.store()
        target = self.root / ".loom/local/.loomix-runners-v1"
        before = self.key()
        self.assertFalse(target.exists())
        child = """import json, os, sys, subprocess
key = 'LOOMIX_RUNNER_STATE_DIR'
assert 'UNRELATED_RUNNER_SECRET' not in os.environ
assert os.environ['HOME'] != os.environ[key]
code = 'import os; print(os.environ["LOOMIX_RUNNER_STATE_DIR"])'
print(json.dumps(subprocess.check_output([sys.executable, '-I', '-X', 'utf8', '-c', code]).decode().strip()))
"""
        with patch.dict(os.environ, UNRELATED_RUNNER_SECRET="private"), \
                patch.object(Path, "home", side_effect=AssertionError("home unavailable")), \
                delivery.admission(self.other, self.cfg, False, testing=True), \
                resources.slots(self.root, self.cfg, ["dep"]):
            self.assertTrue((target / "heavy.lock").is_file())
            self.assertTrue((target / "gui.lock").is_file())
            with self.assertRaisesRegex(ValueError, "busy"), resources.slots(self.other, self.cfg, ["dep"]):
                self.fail()
            self.assertEqual(resources.order(self.cfg, ["dep", "peer"], self.other), ["peer", "dep"])
            result = gate.invoke(dict(id="dep", argv=["{python}", "-I", "-B", "-c", child]),
                                 self.other, {}, isolated=True, owner=self.root)
            self.assertEqual(Path(result), target)
            self.assertNotIn("LOOMIX_RUNNER_STATE_DIR", os.environ)
        self.assertEqual(before, self.key())
        self.assertFalse((self.other / ".loom/local/.loomix-runners-v1").exists())

    def test_project_mode_qualifies_with_a_closed_home(self):
        self.cfg["resources"] = {"runner_state_dir": "project"}
        self.store()
        self.git("commit", "-qam", "Use project pool")
        self.freeze()
        key = self.key()
        with patch.object(Path, "home", side_effect=AssertionError("home unavailable")):
            result = self.cli("admit", "ready", "--trust", key)
            self.assertEqual(result["status"], "ready")
            self.assertEqual(self.cli("qualify", "--trust", key)["candidate"], key)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(key, self.key())

    def test_denied_pool_cannot_reserve_integration(self):
        folder = self.base / "unusable"
        folder.write_bytes(b"keep")
        with patch.dict(os.environ, LOOMIX_RUNNER_STATE_DIR=str(folder)), \
                self.assertRaisesRegex(lanes.Denied, "LOOMIX_RUNNER_STATE_DIR"), \
                delivery.admission(self.root, self.cfg, True):
            self.fail()
        self.assertEqual(folder.read_bytes(), b"keep")
        self.assertEqual(self.a.update()["pending"], 0)

    def test_fifo_and_duplicate(self):
        self.freeze()
        one = self.cli("delivery", "reserve")
        self.assertTrue(one["ready"])
        self.assertEqual(self.a.reserve(), (one["head"], one["base"], one["ticket"]))
        with self.assertRaises(ValueError):
            self.b.reserve()
        self.assertEqual(self.cli("coordinate")["delivery"]["pending"], 2)
        self.assertEqual(self.b.update()["position"], 2)
        self.cli("delivery", "cancel")
        self.assertTrue(self.b.update()["ready"])

    def test_same_branch_aliases_cannot_get_two_tickets(self):
        self.a.reserve()
        self.git("symbolic-ref", "refs/heads/symbolic", "refs/heads/main")
        for alias in ("MAIN", "symbolic"):
            with self.assertRaises(ValueError):
                lanes.Queue(self.other, alias).reserve()

    def test_after_transfer_only_exact_destination_can_verify(self):
        pair = self.a.reserve()
        self.git("update-ref", "refs/heads/main", pair[0])
        self.a.check(pair, allow_promoted=True)
        with self.assertRaises(ValueError):
            self.a.check(pair)
        self.git("update-ref", "refs/heads/main", pair[1])
        with self.assertRaises(ValueError):
            self.a.check(pair, allow_promoted=True)

    def test_stale_candidate_cannot_restart(self):
        pair = self.a.reserve()
        self.git("update-ref", "refs/heads/main", self.b.revisions()[0])
        for call in (lambda: self.a.check(pair), self.a.reserve):
            with self.assertRaises(ValueError):
                call()
        self.git("update-ref", "refs/heads/main", pair[1])
        self.assertFalse(self.a.update()["ready"])
        with self.assertRaises(ValueError):
            self.a.check(pair)

    def test_cancelled_run_cannot_be_sealed_after_new_reservation(self):
        with patch.object(Path, "home", return_value=self.base):
            self.freeze()
            self.cli("qualify", "--trust", self.key())
            self.a.update("cancel")
            self.a.reserve()
            self.cli("seal", fail=True)

    def test_drift_inside_a_check_fences_cohort_only_for_base_change(self):
        for base_change in (False, True):
            pair = self.a.reserve()
            self.b.update("reserve")
            head, base = pair[:2]
            after = (head, "1" * 40) if base_change else ("2" * 40, base)
            with patch.object(self.a, "revisions", side_effect=[(head, base), after]):
                with self.assertRaises(ValueError):
                    self.a.check(pair)
            self.assertEqual(self.b.update()["pending"], 0 if base_change else 1)
            with self.assertRaises(ValueError):
                self.a.check(pair)
            self.b.update("cancel")

    def test_source_heads_must_be_present(self):
        right = self.b.revisions()[0]
        with self.assertRaises(ValueError):
            self.a.reserve([right])
        self.git("merge", "--no-edit", right)
        self.freeze()
        self.assertTrue(self.cli("delivery", "reserve", "--include", right)["ready"])
        self.cli("delivery", "reserve", "--include=--help", fail=True)
        self.cli("delivery", "reserve", "--branch", "other", fail=True)

    def test_expiry_and_dirty_drift(self):
        pair = self.a.reserve()
        with patch("lanes.time.time", return_value=lanes.time.time() + lanes.TTL + 1):
            with self.assertRaises(ValueError):
                self.a.check(pair)
        with self.assertRaises(ValueError):
            self.a.check(pair)
        self.source.write_bytes(b"state=3")
        with self.assertRaises(ValueError):
            self.a.reserve()

    def test_gate_and_drift_between_checks_and_seal(self):
        with patch.object(Path, "home", return_value=self.base):
            self.freeze()
            key = self.key()
            result = self.cli("qualify", "--trust", key)
            self.assertEqual(result["delivery"]["base"], self.b.revisions()[1])
            self.git("update-ref", "refs/heads/main", self.b.revisions()[0])
            self.cli("seal", fail=True)

    def test_lock_contention_and_invalid_queue(self):
        with lanes.lock(self.a.folder, "example"):
            with self.assertRaises(ValueError), lanes.lock(self.a.folder, "example", 0):
                self.fail()
        with lanes.lock(self.a.folder, "example", 0):
            pass
        (self.a.folder / (self.a.key + ".json")).write_bytes(b"[{}]")
        self.cli("delivery", "reserve", fail=True)
        for name in ("--help", "a//b", "..", "main/", "topic@{2}"):
            with self.assertRaises(ValueError):
                lanes.Queue(self.root, name)
