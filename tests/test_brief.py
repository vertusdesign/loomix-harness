"""Compact arrival checks use real disposable repositories and the public CLI."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_relay as fixture
from freeze_fixture import freeze_relay
from test_relay import flow, orca, relay, who, ws


class Brief(unittest.TestCase):
    def setUp(self):
        self.f = fixture.Linked()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()

    def brief(self, session="maker", **opts):
        return self.f.cli("status", "--brief", session=session, **opts)

    def test_local_current_ids_bounded_no_text_or_history(self):
        f = self.f
        t = ws.read(f.root, flow.TASK)
        t["risks"] = ["integration", "data"]
        t["requirements"] = [
            dict(t["requirements"][0], id=f"R{i}", text="PRIVATE" * 500) for i in range(50)
        ]
        t["decisions"] = {f"R{i}": "PRIVATE" for i in range(50)}
        ws.save(f.root, flow.TASK, t)
        self.assertEqual(self.brief(None)["state"], "INTAKE")
        f.cli("e1")
        f.cli("w1")
        f.write("app.py", "def unit():return 1")
        brief = self.brief(None)
        self.assertNotIn("relay", brief)
        self.assertEqual(brief["next"], "admit review")
        self.assertEqual(brief["candidate"], f.cli("status")["candidate"])
        self.assertEqual(brief["risks"], ["data", "integration"])
        self.assertEqual(brief["requirements"], [f"R{i}" for i in range(8)])
        self.assertEqual(brief["counts"]["requirements"], 50)
        self.assertLess(len(json.dumps(brief)), 1400)
        self.assertNotIn("PRIVATE", json.dumps(brief))
        f.cli("pause", "--reason", "PRIVATE")
        self.assertTrue(self.brief(None)["paused"])
        self.assertNotIn("PRIVATE", json.dumps(self.brief(None)))
        self.assertEqual(f.cli("status")["reason"], "PRIVATE")

    def test_assignments_and_same_tree_switch(self):
        f = self.f
        f.begin()
        f.assign("old", "product")
        f.assign("new", "product", "v2")
        f.do("relay", "switch", *who("replacement", "v3"), "--reason", "PRIVATE")
        for session, assignment in [
            (None, "unconfirmed"),
            ("NEW", "unknown"),
            ("maker", "retired"),
            ("old", "retired"),
        ]:
            r = self.brief(session)
            self.assertEqual(r["relay"]["assignment"], assignment)
            self.assertEqual(r["state"], "BLOCKED")
            self.assertNotIn("W2", r)
        for session in ("first", "second", "third", "new", "replacement"):
            r = self.brief(session)
            self.assertEqual(r["relay"]["assignment"], "current")
            self.assertEqual(r["relay"]["member"]["session"], session)
            self.assertEqual(r["relay"]["owner"]["model"], "v3/model-3.1")
            self.assertTrue(r["relay"]["diverse"])
            self.assertNotIn("PRIVATE", json.dumps(r))
        self.assertEqual(f.cli("status")["next"], "admit review")

    def test_verified_candidate_and_replaced_review(self):
        f = self.f
        f.begin()
        key = self.brief()["candidate"]
        freeze_relay(f, key)
        self.assertEqual(self.brief()["next"], "qualify")
        f.do("qualify", "--trust", key)
        f.assign("p", "product")
        f.assign("q", "technical", "v2")
        self.assertEqual(self.brief("p")["pending"], ["product", "technical"])
        for role, actor in (("product", "p"), ("technical", "q")):
            f.cli(
                "review",
                "--candidate",
                key,
                "--reviewer",
                actor,
                "--role",
                role,
                "--finding",
                "PRIVATE counterexample",
                session=actor,
            )
        self.assertEqual(self.brief()["next"], "seal")
        f.do("seal")
        r = self.brief()
        self.assertEqual((r["state"], r["W2"], r["candidate"]), ("READY", "PASS", key))
        self.assertNotIn("PRIVATE", json.dumps(r))
        self.assertNotIn("W2", self.brief("wrong"))
        f.write("app.py", "def unit():return +1")
        self.assertNotIn("W2", self.brief())
        f.write("app.py", "def unit():return 1")
        f.assign("p2", "product")
        self.assertNotIn("W2", self.brief())
        self.assertEqual(self.brief("p")["relay"]["assignment"], "retired")

    def test_current_regression_pause_and_drift(self):
        f = self.f
        f.begin()
        f.concern()
        f.write("app.py", "def unit():return +1")
        f.do("resolve", "--issue", "I1", "--reason", "PRIVATE")
        self.assertEqual(self.brief()["counts"]["open"], 0)
        f.write("app.py", "def unit():return 1")
        self.assertEqual(self.brief()["issues"], {"I1": "major"})
        f.do("pause", "--reason", "PRIVATE")
        self.assertEqual(self.brief()["next"], "resume")
        f.do("resume", "--reason", "PRIVATE")
        t = ws.read(f.root, flow.TASK)
        t["decisions"]["R-1"] = "PRIVATE"
        ws.save(f.root, flow.TASK, t)
        r = self.brief()
        self.assertTrue(r["relay"]["task_changed"])
        self.assertEqual((r["state"], r["next"]), ("STALE", "w1"))
        self.assertNotIn("PRIVATE", json.dumps(r))
        f.write("spec.txt", "Return two")
        self.assertEqual(self.brief()["next"], "e1")

    def test_ambiguous_launch_precedes_session_pause_and_inventory(self):
        f = self.f
        f.begin()
        f.do("pause", "--reason", "PRIVATE")
        s = relay.load(f.root, "T1")
        s["dispatches"] = {"maker": dict(status="unknown", member=s["owner"])}
        relay.write(f.root, s, "launch-intent")
        f.write(".env.synthetic", "")
        with patch.object(orca, "invoke", side_effect=AssertionError):
            for session in ("maker", "other", None):
                r = self.brief(session)
                self.assertEqual((r["state"], r["next"]), ("BLOCKED", "orca reconcile"))
                self.assertEqual(r["issue_view"], "snapshot")
                self.assertTrue(r["paused"])
                self.assertEqual(r["relay"]["unknown"], ["maker"])
                self.assertNotIn("PRIVATE", json.dumps(r))
                routed = f.cli("route", "resume", "presence", "--input", session=session)
                self.assertEqual(routed["status"], r)
                self.assertFalse(routed["tools"])
        self.assertEqual(relay.load(f.root, "T1"), s)

    def test_ticket_and_bounded_history(self):
        f = self.f
        f.begin()
        s = relay.load(f.root, "T1")
        prompt = orca.ticket("T1", s["owner"])
        self.assertIn("--session maker route resume", prompt)
        self.assertIn("Never retry UNKNOWN", prompt)
        for i in range(40):
            s["book"]["issues"][f"I{i}"] = dict(
                severity="minor", status="open", reason="PRIVATE" * 50
            )
            s["book"]["history"].append(["PRIVATE", "PRIVATE"])
        relay.write(f.root, s, "assign", "PRIVATE")
        r = self.brief()
        self.assertEqual(len(r["issues"]), 8)
        self.assertEqual(r["counts"]["open"], 40)
        self.assertNotIn("PRIVATE", json.dumps(r))
        self.assertLess(len(json.dumps(r)), len(json.dumps(f.cli("status"))) // 5)

    def test_launch_budget_and_scope_preserve_full_identifiers(self):
        for role in relay.ROLES:
            for size in (2, 64):
                task, session = "T" * size, "S" * size
                prompt = orca.ticket(task, dict(session=session, role=role))
                self.assertLessEqual(len(prompt.encode()), 320)
                self.assertIn(task, prompt)
                self.assertIn("--session " + session + " route resume", prompt)
                self.assertIn("rescope", prompt)
                self.assertIn("UNKNOWN", prompt)
                self.assertIn(role, prompt)

    def test_profile_escalation_follows_a_switch(self):
        f = self.f
        t = ws.read(f.root, flow.TASK)
        t.update(mode="MICRO", plans=[], technical={})
        ws.save(f.root, flow.TASK, t)
        f.cli("relay", "open", *who())
        self.assertEqual(f.do("route", "resume")["mode"], "MICRO")
        cfg = ws.config(f.root)
        cfg["profiles"].append("delivery")
        ws.save(f.root, ws.CONFIG, cfg)
        f.do("relay", "switch", *who("next", "v3"), "--reason", "fixture")
        r = f.cli("route", "resume", "--explain", session="next")
        self.assertEqual(r["mode"], "FULL")
        self.assertEqual(r["level"], "critical")
        self.assertIn("engineering", r["use"])
        self.assertTrue(r["rescope"])
        self.assertEqual(r["status"]["mode"], "MICRO")
        self.assertEqual(self.brief("next")["mode"], "MICRO")
        self.assertEqual(
            r["mode"],
            f.cli("route", "resume", "change", "--scope", "mechanical", session="next")["mode"],
        )

    def test_switch_guide_does_not_duplicate_arrival(self):
        self.assertEqual(
            self.f.cli("route", "switch", "--read")["guides"]["orca"]
            .splitlines()
            .count("loomix --session S2 route resume"),
            1,
        )

    def test_guards_offered_wrong_tree_and_missing_pointer(self):
        f = self.f
        f.begin()
        f.link()
        version = f.offer()
        self.brief(fail=True)
        f.take(version)
        self.brief(fail=True)
        self.assertEqual(self.brief("other", root=f.b)["next"], "e1")
        (f.b / relay.REF).unlink()
        self.brief("other", root=f.b, fail=True)
        f.cli("route", "resume", session="other", root=f.b, fail=True)

    def test_compact_cross_provider_receipts_and_return(self):
        f = self.f
        receipt = f.cli("relay", "open", *who(), "--brief")
        self.assertEqual(receipt["owner"], "maker")
        self.assertEqual(receipt["revision"], 1)
        receipt = f.do("relay", "assign", "--role", "planner", *who("think"), "--brief")
        self.assertEqual(receipt["assigned"], "think")
        for i, provider in enumerate(("v2", "v3", "v1"), 1):
            previous = f.session
            new = f"actor{i}"
            receipt = f.do("relay", "switch", *who(new, provider), "--reason", "PRIVATE", "--brief")
            self.assertEqual(receipt["revision"], 2 + i)
            self.assertEqual(receipt["owner"], new)
            self.assertNotIn("PRIVATE", json.dumps(receipt))
            self.assertNotIn("events", receipt)
            f.session = new
            result = f.do("route", "resume", "--read")
            self.assertEqual(result["status"], self.brief(new))
            self.assertEqual(result["status"]["relay"]["member"]["provider"], provider)
            self.assertEqual(result["status"]["next"], "e1")
            self.assertIn("Resume a task", result["guides"]["orca"])
            self.assertNotIn("## Another Git worktree", result["guides"]["orca"])
            self.assertNotIn("PRIVATE", json.dumps(result))
            retired = f.cli("route", "resume", "intake", "--input", session=previous)
            self.assertEqual(retired["status"]["state"], "BLOCKED")
            self.assertFalse(retired["tools"])
        self.assertIn("PRIVATE", json.dumps(f.cli("relay", "show")))

    def test_changed_checkout_and_short_plan(self):
        f = self.f
        f.begin()
        full = f.do("plan")
        brief = f.do("plan", "--brief")
        for k in ("level", "candidate", "profiles", "missing", "review"):
            self.assertEqual(full[k], brief[k])
        self.assertLess(len(json.dumps(brief)), len(json.dumps(full)))
        self.assertEqual(
            full["obligations"], f.do("route", "resume", "--explain")["explain"]["obligations"]
        )
        f.link()
        revision = f.do("relay", "offer", "--reason", "PRIVATE", "--brief")["revision"]
        f.do("route", "resume", fail=True)
        f.cli(
            "relay",
            "take",
            "--task",
            "T1",
            "--revision",
            revision,
            "--reason",
            "handoff",
            *who("thirdwriter", "v3"),
            "--brief",
            root=f.b,
        )
        self.assertEqual(
            f.cli("route", "resume", session="thirdwriter", root=f.b)["status"]["next"], "e1"
        )
        f.do("route", "resume", fail=True)
