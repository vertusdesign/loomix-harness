"""Offline escalation from task facts, independent of the coordinator's self-rating."""

import json
import sys
from pathlib import Path
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_relay
from test_relay import flow, ws
import timing


class AssessmentCLI(unittest.TestCase):
    def setUp(self):
        self.f = test_relay.Linked()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.root = self.f.root
        self.task = ws.read(self.root, flow.TASK)

    def assess(self, *args):
        return self.f.cli("models", "assess", *args)

    def test_routine_label_cannot_hide_permissions_or_expose_project_text(self):
        self.task["requirements"][0]["text"] = "PRIVATE"
        self.task["packages"][0]["paths"] = ["PRIVATE/OAuthMiddleware.ts"]
        ws.save(self.root, flow.TASK, self.task)
        with patch.object(Path, "home", side_effect=AssertionError("No private policy reads")), \
                patch("escort.probe", side_effect=AssertionError("No RPC")), \
                patch("spend.reserve", side_effect=AssertionError("No spend")):
            result = self.assess("--signal", "routine", "--skill", "documentation")
        self.assertEqual((result["risk"], result["skill"]), ("critical", "security"))
        self.assertEqual((result["min_score"], result["min_effort"]), (85, "high"))
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertEqual(result["next"], "specialist")
        blocked = self.assess("--signal", "environment")
        self.assertEqual(blocked["risk"], "critical")
        self.assertEqual(blocked["next"], "repair-environment")
        self.assertEqual(self.assess("--min-effort", "low")["min_effort"], "high")
        self.assertEqual(self.assess("--min-effort", "xhigh")["min_effort"], "xhigh")

    def test_mixed_scope_keeps_the_higher_floor_for_each_discipline(self):
        self.task["packages"][0]["components"] = ["billing", "infrastructure"]
        ws.save(self.root, flow.TASK, self.task)
        for area in ("infrastructure", "architecture"):
            assessment = self.assess("--skill", area)
            self.assertEqual(assessment["skill"], area)
            self.assertEqual(assessment["risk"], "critical")
            self.assertEqual(assessment["required_skills"], ["architecture", "infrastructure"])

    def test_boundaries_instead_of_repository_wide_keywords(self):
        self.task["packages"][0]["paths"] = ["docs/permissions.md"]
        self.task["requirements"][0]["text"] = "auth recovery or concurrency"
        ws.save(self.root, flow.TASK, self.task)
        self.assertEqual(self.assess()["risk"], "routine")
        self.task["packages"][0]["contracts"] = ["schema-v1"]
        ws.save(self.root, flow.TASK, self.task)
        self.assertEqual(self.assess()["risk"], "specialist")
        self.task["packages"][0]["contracts"] = ["permissions-v1"]
        ws.save(self.root, flow.TASK, self.task)
        self.assertEqual(self.assess()["risk"], "critical")

    def test_research_counts_cited_origins_gaps_and_declared_conflicts(self):
        path = Path(__file__).resolve().parents[1] / "examples/study.json"
        data = json.loads(path.read_bytes())
        local = ws.CACHE + "summary.json"
        args = ("--research", local, "--signal", "routine", "--skill", "documentation")
        data["decision"] = "PRIVATE"
        ws.save(self.root, local, data)
        result = self.assess(*args)
        self.assertEqual((result["skill"], result["risk"]), ("research", "critical"))
        self.assertEqual(result["research"], dict(cited_origins=2, contrary_findings=1, coverage_gaps=0))
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertNotIn("obs1", json.dumps(result))
        finding = data["findings"][0]
        finding["contrary"] = []
        ws.save(self.root, local, data)
        result = self.assess(*args)
        self.assertEqual((result["risk"], result["research"]["cited_origins"]), ("routine", 1))
        finding.update(support=["missing"])
        ws.save(self.root, local, data)
        result = self.assess(*args)
        self.assertEqual(result["risk"], "specialist")
        self.assertEqual(result["research"]["coverage_gaps"], 1)
        self.assertIn("research-gaps", result["reasons"])
        data["sources"].append(dict(data["sources"][-1], id="obs4", unit="p03"))
        finding.update(support=["obs1", "obs2", "obs3", "obs4"])
        ws.save(self.root, local, data)
        result = self.assess(*args)
        self.assertEqual(result["research"]["cited_origins"], 3)
        self.assertIn("research-synthesis", result["reasons"])
        self.assertEqual(result["risk"], "specialist")
        self.f.cli("models", "assess", "--research", "../summary.json", fail=True)
        self.f.cli("models", "assess", "--research", "app.py", fail=True)

    def test_bound_engineering_gates_raise_scope_before_planning(self):
        config = ws.config(self.root)
        for key, expected, skill in (("architecture", "specialist", "architecture"),
                                     ("capacity", "specialist", "capacity"),
                                     ("assurance", "critical", "security")):
            config["engineering"] = {key: ".loom/" + key + ".json"}
            if key != "architecture":
                config["engineering"]["contract"] = ".loom/contract.json"
            ws.save(self.root, ws.CONFIG, config)
            result = self.assess("--signal", "routine")
            self.assertEqual((result["risk"], result["skill"]), (expected, skill))
            self.assertIn("bound-" + key, result["reasons"])

    def test_reopened_local_issue_and_pause(self):
        f = self.f
        f.cli("e1")
        f.cli("w1")
        f.write("app.py", "def unit():return 1")
        f.cli("raise-issue", "--issue", "I", "--requirement", "R-1",
              "--severity", "blocker", "--reason", "PRIVATE")
        self.assertEqual(self.assess()["risk"], "critical")
        f.write("app.py", "def unit():return +1")
        f.cli("resolve", "--issue", "I", "--reason", "PRIVATE")
        self.assertEqual(self.assess()["risk"], "routine")
        f.write("app.py", "def unit():return 1")
        self.assertEqual(self.assess()["risk"], "critical")
        self.assertEqual(f.cli("models", "choose", "--skill", "documentation")["risk"], "critical")
        f.cli("pause", "--reason", "PRIVATE")
        self.assertNotIn("PRIVATE", f.cli("models", "assess", fail=True))

    def test_retries_bind_task_and_evidence_even_across_candidate_changes(self):
        f = self.f
        f.cli("e1")
        e1 = flow.book(self.root, self.task)["E1"]
        f.cli("w1")
        cfg = ws.config(self.root)

        def attempt(n, task="T1", evidence=e1, status="failed", reason="retry"):
            p = dict(candidate=f"{n:064x}", level="standard", task=dict(id=task, E1=evidence))
            timing.Attempt(self.root, p, cfg, "test", reason, f"{n:032x}").finish(status)

        attempt(0, task="T2")
        attempt(1, task="T2")
        attempt(2, evidence="d" * 64)
        attempt(3, evidence="d" * 64)
        self.assertEqual(self.assess()["risk"], "routine")
        attempt(4)
        self.assertEqual(self.assess()["risk"], "routine")
        attempt(5)
        self.assertEqual(self.assess()["risk"], "specialist")
        attempt(6)
        self.assertEqual(self.assess()["risk"], "critical")
        p = dict(candidate="b" * 64, level="standard", task=dict(id="T1", E1=e1))
        timing.Attempt(self.root, p, cfg, "test", "retry", "e" * 32)
        self.assertEqual(self.assess()["risk"], "critical")
        self.assertEqual(self.assess()["next"], "repair-environment")
        attempt(7, status="tested")
        self.assertEqual(self.assess()["risk"], "routine")
        attempt(8, reason="environment")
        self.assertEqual(self.assess()["next"], "repair-environment")
        attempt(9)
        self.assertEqual(self.assess()["risk"], "routine")
        rows = timing.history(self.root)
        self.assertNotIn(json.dumps("T1"), json.dumps(rows))
        self.assertNotIn(json.dumps("T2"), json.dumps(rows))

    def test_legacy_history_needs_exact_current_candidate(self):
        self.f.cli("e1")
        self.f.cli("w1")
        self.f.write("app.py", "def unit():return 1")
        p = self.f.cli("plan")
        cfg = ws.config(self.root)
        for n in range(2):
            timing.Attempt(self.root, p, cfg, "test", "retry", f"{n:032x}").finish("failed")
        rows = timing.history(self.root)
        for row in rows:
            row.pop("task_key", None)
        ws.save(self.root, timing.LOG, rows)
        self.assertEqual(self.assess()["risk"], "specialist")
        self.f.write("app.py", "def unit():return +1")
        self.assertEqual(self.assess()["risk"], "routine")

    def test_a_file_of_words_or_pictures_is_judged_by_its_kind(self):
        def risk(*paths, **more):
            self.task["packages"][0].update(paths=list(paths), **more)
            ws.save(self.root, flow.TASK, self.task)
            return self.assess()["risk"]
        self.assertEqual(risk("ui/payment.css", "ui/password.svg", "ui/login.strings"), "routine")
        for name in ("ui/payment.js", "ui/payment.html", "ui/payment.json", "uk/login.strings.py"):
            self.assertEqual(risk("ui/payment.css", name), "critical", name)
        self.assertEqual(risk("ui/payment.css", components=["billing"]), "critical")
