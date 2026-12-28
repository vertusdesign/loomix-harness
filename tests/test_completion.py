"""Regression tests for continuing through handoff and preserving mandatory checks."""
from pathlib import Path
from unittest.mock import patch
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import flow
import resources
import test_delivery
import test_flow
import workspace as ws


class Managed(unittest.TestCase):
    def setUp(self):
        self.case = test_flow.Work()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.cli = self.case.cli

    def test_one_scan_and_new_input_on_the_next_request(self):
        self.case.setup_task()
        for i in (2, 3):
            self.case.source.write_text("state=" + str(i))
            with patch.object(ws, "inventory", wraps=ws.inventory) as scan, \
                    patch.object(flow, "inventory", side_effect=lambda *a, **kw: ws.inventory(*a, **kw)):
                info = self.cli("route", "resume", "--with-plan")
                self.assertEqual(scan.call_count, 1)
            self.assertEqual(info["status"]["candidate"], info["plan"]["candidate"])
            if i == 3:
                self.assertNotEqual(last, info["plan"]["candidate"])
            last = info["plan"]["candidate"]

    def test_docs_need_specific_evidence_and_invalidate_on_drift(self):
        config = ws.read(self.case.root, ws.CONFIG)
        config["completion"] = {"documents": {"app.py": ["request.txt"]}}
        ws.save(self.case.root, ws.CONFIG, config)
        self.case.setup_task()
        p = self.cli("plan")
        self.assertEqual(p["documentation"]["pending"], ["request.txt"])
        self.assertIn("documentation review", p["missing"])
        status = self.cli("admit", "status")
        self.assertEqual(status["next"], "plan and finish --docs")
        self.assertEqual(status["state"], "INCOMPLETE")
        reason = "Compared Save safely to the current adapter and failure cases"
        self.cli("finish", "--candidate", p["candidate"], "--docs", "other.txt", "--reason", reason, fail=True)
        self.cli("finish", "--candidate", p["candidate"], "--docs", "request.txt", "--reason", reason)
        q = self.cli("plan")
        self.assertNotIn("documentation review", q["missing"])
        self.assertEqual(self.cli("admit", "status")["next"], "admit review")
        self.assertNotEqual(q["candidate"], p["candidate"])
        self.case.source.write_text("state=4")
        self.assertIn("documentation review", self.cli("plan")["missing"])
        self.cli("finish", "--candidate", p["candidate"], "--docs", "request.txt", "--reason", reason, fail=True)
        self.case.doc.write_text("Save safely including interrupted writes")
        self.cli("e1")
        self.cli("w1")
        self.assertEqual(self.cli("plan")["documentation"]["pending"], ["request.txt"])

    def test_no_implicit_lowering_of_explicit_budgets(self):
        cfg = {"resources": {"ram_mib_per_worker": 1024, "disk_mib_per_worker": 512}}
        view = dict(cpu_count=8, cpu_busy_percent=10, ram_mib=990, disk_mib=5000)
        with self.assertRaises(ValueError):
            resources._capacity(cfg["resources"], view, [])
        self.assertEqual(resources._capacity({}, view, []), 1)
        self.assertEqual(resources._capacity(cfg["resources"], dict(view, ram_mib=1600), [(1024, 512)]), 0)


    def test_failure_does_not_recommend_an_unexamined_retry(self):
        from freeze_fixture import freeze
        self.case.setup_task()
        self.case.source.write_text("state=-1")
        p = self.cli("plan")
        freeze(self.cli, p)
        self.cli("qualify", "--trust", p["candidate"], fail=True)
        for command in [("admit", "status"), ("status", "--brief")]:
            status = self.cli(*command)
            self.assertIn("adapter/save", status["recovery"])
            self.assertEqual(status["next"], "inspect-attempt")
        self.case.source.write_text("state=3")
        self.assertEqual(self.cli("status")["next"], "admit reopen")


    def test_documentation_precedes_a_two_pass_run_and_cannot_be_removed(self):
        import gate
        cfg = ws.read(self.case.root, ws.CONFIG)
        cfg["completion"] = {"documents": {"app.py": ["request.txt"]}}
        ws.save(self.case.root, ws.CONFIG, cfg)
        self.case.setup_task(more=["--two-pass"])
        p = self.cli("plan")
        self.assertEqual(self.cli("status", "--brief")["next"], "plan and finish --docs")
        with patch.object(gate, "invoke") as launch:
            self.cli("test", "--trust", p["candidate"], fail=True)
            launch.assert_not_called()
        original = cfg.pop("completion")
        ws.save(self.case.root, ws.CONFIG, cfg)
        self.cli("e1", fail=True)
        cfg["completion"] = original
        ws.save(self.case.root, ws.CONFIG, cfg)
        self.cli("finish", "--candidate", p["candidate"], "--docs", "request.txt",
                 "--reason", "The saved draft contract still holds after the change")
        self.assertEqual(self.cli("status")["next"], "test then checkpoint")
        key = self.cli("plan")["candidate"]
        self.cli("test", "--trust", key)
        self.cli("checkpoint", "--candidate", key)
        self.case.source.write_text("state=2")
        self.assertEqual(self.cli("plan")["documentation"]["pending"], ["request.txt"])

    def test_renewed_facts_cannot_redirect_a_github_target(self):
        import completion
        book = {}
        policy = dict(delivery="main", completion=dict(github="owner/project"))
        completion.retain(book, policy, {})
        for drift in ({}, dict(policy, delivery="other"),
                      dict(policy, completion=dict(github="owner/fork"))):
            with self.assertRaises(ValueError):
                completion.retain(book, drift, {})
        completion.retain(book, policy, {})

    def test_recovery_never_assumes_contention_and_prefers_the_exact_probe(self):
        import admission
        key = "f" * 64
        for stages, cue in ((["queue/delivery"], "clean"), (["queue/worker"], "limits"),
                            (["composition", "adapter/lint"], "adapter/lint")):
            last = dict(status="failed", candidate=key, stages=[
                dict(stage=name, status="failed") for name in stages])
            with patch("timing.history", return_value=[last]):
                hint = admission.recovery(self.case.root, {"candidate": key}, {}, "IMPLEMENTING", "qualify")
                self.assertIn(cue, hint)
                self.assertNotIn("observe the active owner", hint)
                self.assertIsNone(admission.recovery(self.case.root, {"candidate": "0"*64},
                                                     {}, "IMPLEMENTING", "qualify"))

    def test_estimates_are_bound_to_the_actual_adapter(self):
        limits = dict(ram_mib_per_worker=128, disk_mib_per_worker=52)
        cfg = {"resources": {"estimates": {"a": limits, "b": limits}, "wait_seconds": 0}}
        resources.validate(cfg, {"a", "b", "c"})
        view = dict(cpu_count=8, cpu_busy_percent=1, ram_mib=400, disk_mib=600)
        with patch.object(resources, "ready", return_value=view):
            with resources.slots(self.case.root, cfg, ["a", "b", "c"]) as grant:
                self.assertEqual(grant["workers"], 2)
                with self.assertRaises(ValueError):
                    with resources.slots(self.case.root, cfg, ["c"]):
                        self.fail("borrowed the small worker estimate")
            with resources.slots(self.case.root, cfg, ["c", "a"]) as grant:
                self.assertEqual(grant["workers"], 1)
            with patch.dict(view, ram_mib=None), self.assertRaises(ValueError):
                with resources.slots(self.case.root, cfg, ["a"]):
                    self.fail("ignored a missing mandatory reading")
        for bad in (None, [], {"c": {}}, {"a": {"wait_seconds": 1}}, {"b": limits},
                    *({"a": {"ram_mib_per_worker": x}} for x in (None, True, 0, -1, 1.0, 2**31))):
            with self.assertRaises(ValueError):
                resources.validate(dict(resources=dict(estimates=bad)), {"a"})
        with self.assertRaises(ValueError):
            resources.validate(dict(resources=dict(estimates={"a": limits}, ram_mib_per_worker=512)), {"a"})


class Transfer(unittest.TestCase):
    def setUp(self):
        f = self.f = test_delivery.Integration()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.cli = f.cli

    def test_not_done_in_a_feature_tree(self):
        f = self.f
        f.cfg.pop("execution", None)  # Pre-4.9.5 caller-observation contract.
        f.cfg["completion"] = {"github": "example/project"}
        f.store()
        f.git("commit", "-qam", "configure delivery")
        f.freeze()
        self.cli("qualify", "--trust", f.key())
        self.cli("seal")
        head = f.git("rev-parse", "HEAD")
        self.assertEqual(self.cli("admit", "status")["next"], "promote")
        self.assertEqual(self.cli("finish")["next"], "promote")
        f.git("update-ref", "refs/heads/main", head)
        self.assertEqual(self.cli("finish")["next"], "verify-destination")
        target = ("--verified", head)
        self.assertEqual(self.cli("finish", *target)["next"], "check-github")
        remote = (*target, "--github", "example/project", "--branch", "main")
        self.assertEqual(self.cli("finish", *remote, "--observed", "f"*40)["next"], "reconcile-remote")
        self.cli("finish", *target, "--github", "example/other", "--branch", "main", "--observed", head, fail=True)
        self.cli("finish", *target, "--github", "example/project", "--branch", "dev", "--observed", head, fail=True)
        result = self.cli("finish", *remote, "--observed", head)
        self.assertTrue(result["complete"])
        self.assertFalse(result["admission"])
        f.git("update-ref", "refs/heads/main", f.git("rev-parse", "right"))
        self.cli("finish", *remote, "--observed", head, fail=True)

    def test_remote_name_is_neither_a_url_nor_permission(self):
        for bad in ("ssh://a/b", "", "a/..", "../malicious", "owner/name?run", True, "a/b/c"):
            self.f.cfg["completion"] = {"github": bad}
            self.f.store()
            self.cli("plan", fail=True)
