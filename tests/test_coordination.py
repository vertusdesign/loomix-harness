"""Shared plans in real linked Git worktrees."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_relay as fixture
from test_relay import flow, ws, who
import coordination as co


class SharedPlans(unittest.TestCase):
    def setUp(self):
        self.f = fixture.Linked()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()

    def setup_tasks(self, enroll_second=True):
        f = self.f
        t = ws.read(f.root, flow.TASK)
        t.update(mode="MICRO", plans=[], technical={})
        ws.save(f.root, flow.TASK, t)
        f.link()
        if ws.safe(f.b, flow.TASK).exists():
            ws.safe(f.b, flow.TASK).unlink()
        f.cli("start", "--task", "T2", "--mode", "MICRO", root=f.b)
        t2 = dict(t, id="T2")
        ws.save(f.b, flow.TASK, t2)
        f.cli("relay", "open", *who())
        if enroll_second:
            f.cli("relay", "open", *who("second"), root=f.b)
        f.do("e1")
        f.cli("e1", root=f.b, session="second" if enroll_second else None)

    def test_conflict_blocks_second_approval_and_reports_contracts(self):
        self.setup_tasks()
        f = self.f
        f.do("w1")
        report = f.cli("coordinate", root=f.b)
        self.assertEqual(report["overlaps"][0]["components"], ["core"])
        self.assertEqual(report["current_conflicts"][0]["task"], "T1")
        f.cli("w1", root=f.b, session="second", fail=True)
        self.assertFalse(report["admission"])

    def test_disjoint_paths_and_components_can_proceed(self):
        self.setup_tasks()
        f = self.f
        t = ws.read(f.b, flow.TASK)
        t["packages"] = [dict(worker="second", paths=["other.py"], components=["other"])]
        ws.save(f.b, flow.TASK, t)
        f.cli("e1", root=f.b, session="second")
        f.do("w1")
        f.cli("w1", root=f.b, session="second")
        self.assertEqual(f.cli("coordinate")["overlaps"], [])

    def test_path_boundaries_and_case(self):
        left = {"a", "d/e", "a-b", "a/b", "z/q", "file", "test.txt", "v/ab"}
        right = {"a/c", "d", "z/q/n", "a-baz", "file", "v/a"}
        self.assertEqual(co.overlap((left, set(), set()), (right, set(), set()))["files"],
                         ["a", "d/e", "file", "z/q"])
        self.assertTrue(co.overlap(({"src/a"}, {"api"}, set()), ({"src/a/b"}, set(), set()))["files"])
        self.assertFalse(co.overlap(({"src/a"}, set(), set()), ({"src/ab"}, set(), set()))["files"])
        self.assertEqual(co.overlap(co.scopes({"packages": [
            {"paths": ["Src/A"], "components": ["API"]}]}),
            ({"src/a"}, {"api"}, set())), {"files": ["src/a"], "components": ["api"], "contracts": []})

    def test_shared_contract_blocks_disjoint_files(self):
        self.setup_tasks()
        f = self.f
        t = ws.read(f.b, flow.TASK)
        t["packages"] = [dict(worker="second", paths=["other.py"], components=["other"],
                              contracts=["PublicAPI"])]
        ws.save(f.b, flow.TASK, t)
        first = ws.read(f.root, flow.TASK)
        first["packages"][0]["contracts"] = ["publicapi"]
        ws.save(f.root, flow.TASK, first)
        f.do("e1")
        f.cli("e1", root=f.b, session="second")
        f.do("w1")
        self.assertEqual(f.cli("coordinate")["overlaps"][0]["contracts"], ["publicapi"])
        f.cli("w1", root=f.b, session="second", fail=True)

    def test_archived_features_need_combined_evidence(self):
        self.setup_tasks()
        f = self.f
        f.do("w1")
        f.do("archive", "--task", "T1", "--reason", "Feature finished")
        report = f.cli("coordinate", "--target", str(f.b), "--include", "T1", root=f.b)
        self.assertEqual(report["integration_plan"]["proposed_order"], ["T1"])
        self.assertFalse(report["integration_plan"]["ready"])
        f.cli("coordinate", "--target", str(f.b), "--include", "T2", root=f.b, fail=True)
        f.cli("coordinate", "--target", str(f.b), "--include", "T1", "--verify-combined",
              root=f.b, fail=True)
        f.cli("coordinate", "--target", str(f.root), "--include", "T1", "--verify-combined",
              root=f.b, fail=True)

    def test_one_snapshot_per_task_even_for_the_local_conflict_summary(self):
        from unittest.mock import patch
        import relay

        self.setup_tasks()
        with patch.object(relay, "validate_packet", wraps=relay.validate_packet) as validate:
            report = self.f.cli("coordinate")
        self.assertEqual(validate.call_count, 2)
        self.assertEqual(len(report["tasks"]), 2)
        self.assertEqual(len(report["current_conflicts"]), 1)

    def test_preapproved_local_plan_cannot_bypass_shared_ownership(self):
        self.setup_tasks(enroll_second=False)
        f = self.f
        f.cli("w1", root=f.b)
        f.do("w1")
        f.cli("relay", "open", *who("second"), root=f.b, fail=True)

    def test_planning_lock_excludes_another_approval(self):
        self.setup_tasks()
        f = self.f
        with co.planning_guard(f.root):
            f.do("w1", fail=True)
            f.cli("w1", root=f.b, session="second", fail=True)
        f.do("w1")

    def test_scope_edit_then_pause_cannot_poison_registry(self):
        self.setup_tasks()
        f = self.f
        f.do("w1")
        t = ws.read(f.root, flow.TASK)
        t["packages"][0]["components"] = ["changed"]
        ws.save(f.root, flow.TASK, t)
        f.do("pause", "--reason", "Review scope")
        report = f.cli("coordinate", root=f.b)
        first = next(r for r in report["tasks"] if r["id"] == "T1")
        self.assertFalse(first["approved"])

    def test_stale_local_approval_is_not_enrolled(self):
        self.setup_tasks(enroll_second=False)
        f = self.f
        f.cli("w1", root=f.b)
        t = ws.read(f.b, flow.TASK)
        t["packages"][0]["components"] = ["changed"]
        ws.save(f.b, flow.TASK, t)
        f.cli("relay", "open", *who("second"), root=f.b)
        self.assertFalse(f.cli("coordinate")["tasks"][1]["approved"])
