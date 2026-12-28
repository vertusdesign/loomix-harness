"""Check facts, scope, costs and binding using anonymous offline examples."""
import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_flow
import assurance
import capacity
import trials
import workspace as ws

HOME = Path(__file__).resolve().parents[1]


def example(name):
    return json.loads((HOME / "examples" / (name + ".json")).read_bytes())


class Engineering(unittest.TestCase):
    setUp = test_flow.Work.setUp
    prepare = test_flow.Work.prepare
    cli = test_flow.Work.cli

    def test_version_contract(self):
        version = ws.VERSION
        self.assertIn('  version: "' + version + '"', (HOME / "SKILL.md").read_text("utf8").split("---")[1])
        self.assertIn("## " + version + " ", (HOME / "CHANGELOG.md").read_text("utf8"))
        core, _, suffix = version.partition("-")
        major = "Loomix Harness " + core.rsplit(".", 1)[0]
        if suffix.startswith("rc."):
            major += " RC" + suffix[3:]
        for file in ("GUIDE.html", "README.md"):
            self.assertIn(major, (HOME / file).read_text("utf8"))

    def test_resume_cannot_keep_mechanical_mode_on_protected_operation(self):
        task = test_flow.Work.setup_task(self, mode="MICRO", begin=False)
        task["packages"][0]["components"] = ["permissions"]
        ws.save(self.root, ".loom/task.json", task)
        self.cli("e1")
        self.cli("w1")
        self.source.write_bytes(b"state=1")
        route = self.cli("route", "resume")
        self.assertTrue(route["rescope"])
        self.assertEqual(route["mode"], "FULL")
        self.assertIn("FULL scope review", self.cli("plan")["missing"])
        self.cli("qualify", "--trust", self.cli("plan")["candidate"], fail=True)

    def test_entrypoints(self):
        for intent in ("architecture", "refactor", "security", "optimize", "data-architecture",
                       "infrastructure", "model-trials", "capacity"):
            with self.subTest(intent=intent):
                route = self.cli("route", intent, "--read", "--input")
                self.assertIn(intent, route["guides"])
                self.assertTrue(route["tools"])
        ws.save(self.root, "cases.json", example("assurance"))
        result = self.cli("assurance", "--input", "cases.json")
        self.assertFalse(result["attention"] or result["admission"])
        ws.save(self.root, "trials.json", example("trials"))
        result = self.cli("model-trials", "--input", "trials.json")
        self.assertFalse(result["attention"] or result["policy_changed"])
        self.assertTrue(result["quality_clear"])

    def test_all_applicable_methods_remain_visible(self):
        r = self.cli("route", "change", "--risk", "permission", "--risk", "data", "--input")
        self.assertEqual(set(r["tools"]), {"architecture", "capacity", "assurance"})
        r = self.cli("route", "change", "optimize", "--input")
        self.assertTrue({"capacity", "assurance"} <= set(r["tools"]))

    def test_oracle_negative_controls_rollback_and_neighbor(self):
        for key, change in [
                ("other-owner", {"decision": "allow"}), ("denied", {"writes": 1}),
                ("revoked", {"disclosures": 2}), ("allowed", {"decision": "deny"}),
                ("redaction", {"disclosures": 1}), ("allowed", {"writes": 1}), ("rollback", {"after": "state"}),
                ("normal", {"before": "effects"}), ("recovery", {"after": "result"})]:
            data = example("assurance")
            row = data["observations"][key]
            for field, value in change.items():
                if field in ("before", "after"):
                    row[field][value] = "0" * 64
                else:
                    row[field] = value
            ws.save(self.root, "cases.json", data)
            self.assertTrue(assurance.check(self.root, "cases.json")["attention"])
        data = example("assurance")
        del data["observations"]["failure"]
        ws.save(self.root, "cases.json", data)
        self.assertEqual(assurance.check(self.root, "cases.json")["flags"], [["failure", "missing"]])
        del data["contract"]["cases"]["failure"]
        ws.save(self.root, "cases.json", data)
        self.assertEqual(assurance.check(self.root, "cases.json")["missing"], ["failure"])
        data["observations"]["denied"]["writes"] = False
        ws.save(self.root, "cases.json", data)
        with self.assertRaises(ValueError):
            assurance.check(self.root, "cases.json")
        self.cli("assurance", "--input", "../cases.json", fail=True)
        data = example("assurance")
        del data["observations"]["denied"]
        data["contract"]["cases"]["denied"]["writes"] = 1
        ws.save(self.root, "cases.json", data)
        with self.assertRaises(ValueError):
            assurance.check(self.root, "cases.json")

    def bind(self):
        cfg = ws.read(self.root, ws.CONFIG)
        names = ("assurance", "capacity", "contract")
        cfg["engineering"] = {k: ".loom/" + k + ".json" for k in names}
        ws.save(self.root, ws.CONFIG, cfg)
        items = {k: example(k) for k in names[:2]}
        ws.save(self.root, ".loom/contract.json",
                dict(assurance=items["assurance"]["contract"], capacity=capacity.contract(items["capacity"])))
        return items

    def test_project_contract_freshness_fixture_downgrade_and_gate(self):
        self.source.write_bytes(b"state=1")
        items = self.bind()
        initial = self.cli("plan")
        rev = initial["engineering"]["revision"]
        self.assertEqual(len(initial["missing"]), 2)
        for key, data in items.items():
            ws.save(self.root, ".loom/" + key + ".json", data)
        p = self.cli("plan")
        self.assertEqual(set(p["engineering"]["checks"].values()), {"fixture"})
        self.cli("qualify", "--trust", p["candidate"], fail=True)
        for key, data in items.items():
            data.update(revision=rev, source="measured")
            ws.save(self.root, ".loom/" + key + ".json", data)
        p = self.cli("plan")
        self.assertFalse(p["missing"])
        self.cli("qualify", "--trust", p["candidate"])
        self.cli("seal")
        self.cli("verify")
        a = items["assurance"]
        a["observations"]["denied"]["writes"] = 1
        ws.save(self.root, ".loom/assurance.json", a)
        self.cli("verify", fail=True)
        self.assertIn("engineering/assurance/findings", self.cli("plan")["missing"])
        data = items["capacity"]
        data["limits"]["monthly_micros"] += 1
        ws.save(self.root, ".loom/capacity.json", data)
        self.assertIn("engineering/capacity/contract-changed", self.cli("plan")["missing"])
        self.source.write_bytes(b"state=2")
        self.assertIn("engineering/assurance/stale", self.cli("plan")["missing"])

    def test_contract_is_bound_before_planning(self):
        self.bind()
        test_flow.Work.setup_task(self)
        status = self.cli("status", "--brief")
        self.assertEqual(status["state"], "PLAN_APPROVED")
        self.assertIn("refresh engineering", status["next"])
        self.assertIn("capacity", status["engineering"]["checks"])
        self.assertIn("assurance", self.cli("route", "resume")["use"])
        rules = ws.read(self.root, ".loom/contract.json")
        rules["capacity"]["limits"]["monthly_micros"] += 1
        ws.save(self.root, ".loom/contract.json", rules)
        self.assertEqual(self.cli("status")["state"], "STALE")
        for policy in ({}, {"assurance": ".loom/assurance.json"},
                       {"contract": ".loom/contract.json"}, {"architecture": "app.py"}):
            with self.assertRaises(ValueError):
                assurance.validate_policy(policy)

    def test_measured_arms_preserve_failures_and_missing_cost(self):
        data = example("trials")
        pair = data["pairs"][0]
        self.assertEqual(trials.compare(data)["paired_delta"]["wall_ms"]["total"], -700)
        pair["baseline"]["tokens"] = None
        self.assertNotIn("tokens", trials.compare(data)["paired_delta"])
        pair["candidate"]["result"]["answers"][0]["findings"] = []
        out = trials.compare(data)
        self.assertIn("quality-regression", out["flags"])
        self.assertIsNone(out["paired_delta"])
        pair["candidate"]["result"]["answers"].pop()
        self.assertIn("incomplete", trials.compare(data)["flags"])

    def test_individual_regressions_in_already_wrong_answers(self):
        for field, left, right in [("keep", ["R2"], []), ("scope", "edit", "send"),
                                   ("next", "e1", "handoff"), ("task", "T3", "T4")]:
            data = example("trials")
            pair = data["pairs"][0]
            for arm, value in (("baseline", left), ("candidate", right)):
                pair[arm]["result"]["answers"][8][field] = value
            result = trials.compare(data)
            self.assertIn("quality-regression", result["flags"])
            self.assertIsNone(result["paired_delta"])

    def test_replanning_cannot_remove_an_active_gate(self):
        self.bind()
        test_flow.Work.setup_task(self)
        cfg = ws.read(self.root, ws.CONFIG)
        del cfg["engineering"]
        ws.save(self.root, ws.CONFIG, cfg)
        self.cli("e1", fail=True)

    def test_reject_mismatched_or_duplicate_model_trials(self):
        for case in ("duplicate", "identity", "source", "invalid", "same", "case", "effort"):
            data = example("trials")
            p = data["pairs"][0]
            if case == "duplicate":
                data["pairs"].append(copy.deepcopy(p))
            elif case == "identity":
                p["candidate"]["result"]["model"] = "wrong"
            elif case == "source":
                p["candidate"]["result"]["source"] = "cli"
            elif case == "same":
                data["candidate"] = data["baseline"]
            elif case == "case":
                data["candidate"] = dict(data["baseline"], model="EXAMPLE-A")
                p["candidate"]["result"]["model"] = "EXAMPLE-A"
            elif case == "effort":
                data["candidate"]["effort"] = "unverified"
            else:
                p["candidate"]["tokens"] = True
            with self.assertRaises(ValueError):
                trials.compare(data)
