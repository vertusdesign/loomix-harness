"""Drive applicability through real task, review, archive and evidence paths."""
import copy
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_preflight import Fixture, OK
import test_flow
import final_scope
import flow
import gate
import workspace as ws


class FinalScope(Fixture):
    qualify = test_flow.Work.qualify
    review = test_flow.Work.review
    finish = test_flow.Work.finish

    def setUp(self):
        super().setUp()
        self.cfg["admission"] = {}
        spec = self.cfg["preflight"]
        spec["selection"] = "impact"
        spec["tiers"] = {area["id"]: "module" for area in spec["areas"]}
        spec["areas"][3]["tests"].append("kill")
        self.cfg["checks"].append(dict(id="kill", argv=["{python}", "-I", "check.py"], covers=["mutation"]))
        self.cfg["final_scope"] = dict(selectable=["other", "peer", "kill", "dep"],
                                       mutations={"kill": ["peer"]}, controls=["ci/*"])
        self.store()

    def begin(self):
        t = test_flow.Work.setup_task(self, "FAST")
        self.assertEqual(self.cli("plan")["final_scope"]["reason"], "no-compatible-seal")
        self.finish()
        self.cli("archive", "--task", "D1", "--reason", "Delivered and verified")
        self.cli("start", "--task", "D2", "--mode", "FAST")
        ws.save(self.root, flow.TASK, dict(t, id="D2"))
        self.cli("e1")
        self.cli("w1")
        self.source.write_bytes(b"state=2")

    def test_sealed_comparison_and_exact_dispatch(self):
        with patch.object(gate, "invoke", return_value=OK) as calls:
            self.begin()
            calls.reset_mock()
            plan = self.cli("plan")
            scope = plan["final_scope"]
            self.assertEqual(scope["mode"], "impact", scope)
            self.assertTrue(plan["feedback"]["focused"])
            self.cli("preflight", "--focused", "--reason", "environment", "--trust", plan["candidate"])
            calls.reset_mock()
            self.assertEqual(scope["excluded"], ["kill", "other", "peer"])
            decision = self.cli("admit", "plan")
            self.assertEqual(decision["final_scope"], scope)
            reasons = decision["justifications"]
            self.assertEqual(set(reasons), {"lint", "save", "dep"})
            self.assertIn("lib", reasons["dep"]["areas"])
            self.assertEqual(reasons["lint"]["policy"], "preflight.always")
            self.assertEqual(self.cli("plan", "--brief")["final_scope"]["mode"], "impact")
            self.assertIn("full run", self.cli("qualify", "--trust", plan["candidate"],
                                               "--reason", "regression", fail=True))
            self.finish()
            self.assertCountEqual([call.args[0]["id"] for call in calls.call_args_list], ["lint", "save", "dep"])
            record = self.cli("verify")
            self.assertEqual(record["execution"]["final_scope"], scope)
            stored = ws.read(self.root, ws.CACHE + plan["candidate"] + ".json")["record"]
            forged = copy.deepcopy(stored)
            forged["checks"]["other"] = forged["checks"].pop("dep")
            with self.assertRaisesRegex(ValueError, "list changed"):
                gate.validate(forged, plan, self.cfg)
            stored["execution"]["final_scope"]["excluded"] = []
            with self.assertRaisesRegex(ValueError, "scope changed"):
                gate.validate(stored, plan, self.cfg)
            from freeze_fixture import reopen
            reopen(self.cli, "The prior environment cannot be reproduced.")
            self.assertEqual(self.cli("plan")["final_scope"]["mode"], "full")

    def test_missing_anchor_or_environment_drift_restores_full(self):
        with patch.object(gate, "invoke", return_value=OK):
            self.begin()
            scope = self.cli("plan")["final_scope"]
            with patch.object(final_scope.partitions, "runtime", return_value=["changed"]):
                self.assertEqual(self.cli("plan")["final_scope"]["mode"], "full")
            with patch.object(gate, "verify_reports", side_effect=ValueError("revoked target")):
                self.assertEqual(self.cli("plan")["final_scope"]["mode"], "full")
            cfg = dict(self.cfg, engineering={"assurance": {}})
            with patch.object(final_scope, "current", return_value=True):
                files = ws.inventory(self.root)
                plan = self.cli("plan")
                self.assertEqual(final_scope.decide(self.root, plan, files, cfg, scope["context"])[0],
                                 "critical-impact")
            book = ws.read(self.root, flow.BOOK)
            changed = copy.deepcopy(book)
            changed["scope_anchor"]["files"]["app.py"][0] = "f" * 64
            ws.save(self.root, flow.BOOK, changed)
            self.assertEqual(self.cli("plan")["final_scope"]["mode"], "full")
            ws.save(self.root, flow.BOOK, book)
            ws.save(self.root, ws.CACHE + scope["baseline"] + ".json", {})
            self.assertEqual(self.cli("plan")["final_scope"]["mode"], "full")

    def test_dependencies_and_mutation_detectors(self):
        p = dict(checks=[c["id"] for c in self.cfg["checks"]], task=dict(requirements={"r": "save"}),
                 obligations=["regression"])
        def select(path):
            return final_scope.select(p, self.cfg, {path})

        self.assertEqual(select("lib/value.py")[1]["excluded"], ["other"])
        self.assertEqual(select("export/view.py")[1]["excluded"], ["dep"])
        self.assertEqual(select("unknown")[0], "unknown-input-or-empty-diff")
        self.assertEqual(select("lib/auth.py")[0], "control-change")
        self.cfg["execution"] = dict(hosted=[dict(equivalent="other")])
        self.assertEqual(select("app.py")[1]["excluded"], ["kill", "peer"])
        self.cfg["checks"][0]["argv"].append("--runner=./lib/run.py")
        self.assertEqual(select("lib/run.py")[0], "control-change")
        self.cfg["preflight"]["tiers"]["reader"] = "critical"
        self.assertEqual(select("lib/value.py")[0], "unbounded-area")
        self.cfg["preflight"]["areas"][2]["tests"] = ["lint"]
        self.assertEqual(select("lib/value.py")[0], "no-final-owner")
        p["obligations"].append("mutation")
        self.assertEqual(select("app.py")[0], "obligation")

    def test_reject_ambiguous_policies_and_unmapped_detectors(self):
        for change in (dict(mutations={}), dict(mutations={"kill": ["kill"]}),
                       dict(selectable=["peer"], mutations={}),
                       dict(selectable=["other", "other"]), dict(selectable=["lint"]),
                       dict(mutations={"kill": ["missing"]}), dict(controls=[])):
            cfg = copy.deepcopy(self.cfg)
            cfg["final_scope"].update(change)
            with self.assertRaises(ValueError):
                final_scope.validate(cfg)
