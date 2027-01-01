"""Exercise the operator lifecycle without starting real services or reviewers."""

from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_flow
import test_preflight
from freeze_fixture import freeze
import gate
import workspace as ws


class Lifecycle(test_preflight.Fixture):
    setup_task = test_flow.Work.setup_task
    review = test_flow.Work.review
    qualify = test_flow.Work.qualify
    finish = test_flow.Work.finish

    def decide(self, actor, role="product", choice="approve", fail=False):
        return self.cli("admit", "review", "--reviewer", actor, "--candidate", self.key(),
                        "--finding", "Checked a stale save against the requirements.",
                        "--decision", choice, "--role", role, fail=fail)

    def test_status_distinguishes_final_reviews_from_pre_review(self):
        self.setup_task()
        key = self.qualify()
        status = self.cli("admit", "status")
        self.assertEqual(status["pending"], [])
        self.assertEqual(status["final_pending"], ["product", "technical"])
        self.review(key)
        self.assertEqual(self.cli("admit", "status")["final_pending"], ["technical"])
        self.review(key, "qa", "technical")
        self.assertEqual(self.cli("admit", "status")["final_pending"], [])
        self.assertEqual(self.cli("admit", "status")["next"], "seal")

    def test_both_reviewers_before_first_work(self):
        self.setup_task()
        for actor in ("OWNER", "Maker", "one", "three"):
            self.decide(actor, fail=True)
        route = self.cli("route", "resume", "--read")
        self.assertIn("admission", route["use"])
        self.decide("peer")
        self.decide("PEER", "technical", fail=True)
        with patch.object(gate, "invoke") as invoke:
            self.cli("qualify", "--trust", self.key(), fail=True)
            self.cli("admit", "ready", "--trust", self.key(), fail=True)
            invoke.assert_not_called()
        self.assertEqual(self.cli("admit", "status")["pending"], ["technical"])
        self.decide("qa", "technical")
        self.assertEqual(self.cli("status")["next"], "qualify")
        self.source.write_bytes(b"state=2")
        self.assertEqual(self.cli("status")["next"], "admit reopen")
        self.cli("qualify", "--trust", self.key(), fail=True)

    def test_new_revision_discards_partial_reviews_immediately(self):
        self.setup_task()
        self.decide("peer")
        self.source.write_bytes(b"state=2")
        self.assertEqual(self.cli("admit", "status")["pending"], ["product", "technical"])
        self.decide("technical-peer", "technical")
        self.assertEqual(self.cli("admit", "status")["pending"], ["product"])

    def test_rejected_revision_is_not_a_freeze(self):
        self.setup_task()
        self.decide("peer", choice="changes")
        self.decide("qa", "technical", fail=True)
        self.assertEqual(self.cli("status")["next"], "admit reopen")
        self.cli("admit", "reopen", "--cause", "defect", "--reason", "Preserve the original draft")
        self.source.write_bytes(b"state=2")
        self.finish()

    def test_stop_deferral_and_reopen_even_when_hash_is_identical(self):
        self.setup_task()
        key = self.finish()
        previous = ws.read(self.root, ws.CACHE + key + ".json")
        self.assertEqual(self.cli("admit", "status")["next"], "stop")
        with patch.object(gate, "invoke") as launch:
            self.cli("admit", "ready", "--trust", key, fail=True)
            launch.assert_not_called()
        for cmd in ("qualify", "test", "preflight"):
            self.cli(cmd, "--trust", key, fail=True)
        self.cli("admit", "defer", "--reason", "Consider aligning the draft icon later")
        self.assertEqual(self.key(), key)
        self.assertEqual(self.cli("verify")["seal"], previous["seal"])
        self.cli("admit", "reopen", "--reason", "Just for fun", fail=True)
        self.cli("admit", "reopen", "--cause", "defect", "--reason", "Recheck the lost draft issue")
        freeze(self.cli, self.cli("plan"))
        ws.save(self.root, ws.CACHE + key + ".json", previous)
        self.cli("verify", fail=True)

    def test_managed_micro_only_needs_one_precut_review(self):
        self.setup_task("MICRO")
        self.decide("qa", "technical", fail=True)
        self.finish(micro=True)
        self.assertEqual(self.cli("admit", "status")["next"], "stop")


class Standalone(test_preflight.Fixture):
    """Work outside a managed task, one ordinary change after another."""

    def setUp(self):
        super().setUp()
        self.cfg["admission"] = {}
        self.store()
        self.source.write_bytes(b"state=1")

    def seal(self):
        plan = self.cli("plan")
        freeze(self.cli, plan)
        self.cli("qualify", "--trust", plan["candidate"])
        if plan["review"]:
            self.cli("review", "--candidate", plan["candidate"], "--reviewer", "peer", "--finding", "Retried after loss")
        self.cli("seal")
        return self.cli("verify")["seal"]

    def test_a_finished_change_does_not_hold_the_next_one(self):
        first = self.seal()
        self.source.write_bytes(b"state=2")
        self.assertEqual(self.cli("admit", "status")["next"], "admit review")
        self.assertEqual(self.cli("admit", "status")["pending"], ["product"])
        self.cli("qualify", "--trust", self.key(), fail=True)
        second = self.seal()
        self.assertNotEqual(first, second)
        # The evidence of each result stays valid for exactly its own files.
        self.source.write_bytes(b"state=1")
        self.assertEqual(self.cli("verify")["seal"], first)
        self.cli("admit", "reopen", "--cause", "defect", "--reason", "The first result lost a draft")
        self.cli("verify", fail=True)
        # Reopening one result takes back that result only.
        self.source.write_bytes(b"state=2")
        self.assertEqual(self.cli("verify")["seal"], second)
        self.cli("admit", "reopen", "--cause", "defect", "--reason", "The second result lost a draft too")
        self.cli("verify", fail=True)

    def test_a_finished_result_can_reopen_beside_an_approved_change(self):
        first = self.seal()
        self.source.write_bytes(b"state=2")
        freeze(self.cli, self.cli("plan"))
        self.assertEqual(self.cli("admit", "status")["pending"], [])
        self.source.write_bytes(b"state=1")
        self.cli("admit", "reopen", "--cause", "defect", "--reason", "The first result lost a draft")
        self.assertEqual(self.cli("admit", "status")["pending"], ["product"])
        self.source.write_bytes(b"state=2")
        self.assertEqual(self.cli("admit", "status")["pending"], [])
        # Both can finish on their own.
        self.source.write_bytes(b"state=1")
        self.assertNotEqual(self.seal(), first)
        self.source.write_bytes(b"state=2")
        self.cli("qualify", "--trust", self.key())

    def test_an_unfinished_change_still_needs_a_cause(self):
        plan = self.cli("plan")
        freeze(self.cli, plan)
        for finish in ((), ("qualify", "--trust", plan["candidate"])):
            if finish:
                self.cli(*finish)
            self.source.write_bytes(b"state=2")
            self.assertEqual(self.cli("admit", "status")["next"], "admit reopen")
            self.assertIn("Reopen with a cause", self.cli(
                "admit", "review", "--candidate", self.key(), "--role", "product", "--reviewer", "peer", "--author",
                "builder", "--finding", "Checked a stale save and its recovery.", fail=True))
            self.source.write_bytes(b"state=1")


class Readiness(test_preflight.Fixture):
    def setUp(self):
        super().setUp()
        self.source.write_bytes(b"state=1")
        self.cfg["admission"] = dict(required=["app.py"], probes=["lint"])
        self.store()

    def test_missing_runtime_prevents_start(self):
        self.cfg["admission"]["tools"] = ["loomix-unavailable-host-runtime"]
        self.store()
        freeze(self.cli, self.cli("plan"))
        with patch.object(gate, "invoke") as launch:
            err = self.cli("qualify", "--trust", self.key(), fail=True)
            self.assertIn("Missing required tool", err)
            launch.assert_not_called()

    def test_probe_requires_trust_and_positive_result(self):
        freeze(self.cli, self.cli("plan"))
        with patch.object(gate, "invoke", return_value=dict(passed=0, failed=0, skipped=1)) as launch:
            self.cli("admit", "ready", fail=True)
            launch.assert_not_called()
            self.cli("qualify", "--trust", self.key(), fail=True)
            self.assertEqual([call.args[0]["id"] for call in launch.call_args_list], ["lint"])
        self.assertFalse(self.cli("admit", "ready", "--trust", self.key())["admission"])
        self.cli("seal", fail=True)
        self.assertEqual(self.cli("qualify", "--trust", self.key())["status"], "qualified")

    def test_drift_during_readiness_stops_before_running_unreviewed_code(self):
        self.cfg["admission"]["heavy"] = ["save"]
        self.store()
        freeze(self.cli, self.cli("plan"))
        invoke = gate.invoke

        def drift(c, *args, **kwargs):
            result = invoke(c, *args, **kwargs)
            if c["id"] == "lint":
                self.source.write_bytes(b"state=2")
            return result

        with patch.object(gate, "invoke", side_effect=drift) as launch:
            err = self.cli("qualify", "--trust", self.key(), fail=True)
            self.assertIn("changed during readiness", err)
            self.assertEqual([c.args[0]["id"] for c in launch.call_args_list], ["lint"])
        self.source.write_bytes(b"state=1")
        self.cli("seal", fail=True)

    def test_unknown_requirements_or_gui_ids_do_not_guess(self):
        for change in [dict(required=["../app.py"]), dict(probes=["save"]), dict(tools=["node -v"])]:
            self.cfg["admission"] = change
            self.store()
            self.cli("plan", fail=True)
        self.cfg["admission"] = {}
        self.cfg["resources"] = {"gui": ["unknown"]}
        self.store()
        self.cli("plan", fail=True)

    def test_heavy_suite_stays_out_of_broad_fallback(self):
        self.cfg["admission"]["heavy"] = ["save", "other"]
        self.store()
        preview = self.cli("preflight")
        self.assertEqual(preview["deferred"], ["other", "save"])
        self.assertNotIn("save", preview["selected"])
        with patch.object(gate, "invoke") as launch:
            self.cli("test", "--trust", self.key(), fail=True)
            launch.assert_not_called()
        freeze(self.cli, self.cli("plan"))
        with patch.object(gate, "invoke", wraps=gate.invoke) as launch:
            self.cli("qualify", "--trust", self.key())
            names = [c.args[0]["id"] for c in launch.call_args_list]
            self.assertEqual(names.count("lint"), 1)
            self.assertIn("save", names)

    def test_isolated_adapter_cannot_be_a_host_probe(self):
        spec = self.cfg["preflight"]
        spec["adapters"].append(dict(id="sandbox", argv=["{python}", "-I", "-B", "-S", "check.py"]))
        spec["areas"][0]["tests"].append("sandbox")
        spec["isolated"] = {"sandbox": ["app.py", "check.py"]}
        self.cfg["admission"]["probes"] = ["sandbox"]
        self.store()
        self.assertIn("ordinary early adapter", self.cli("plan", fail=True))

    def test_minimum_disk_budget_blocks_first_adapter(self):
        self.cfg["resources"] = dict(disk_mib_per_worker=100)
        self.store()
        freeze(self.cli, self.cli("plan"))
        with patch("resources._disk", return_value=99), patch.object(gate, "invoke") as launch:
            self.assertIn("Insufficient", self.cli("qualify", "--trust", self.key(), fail=True))
            launch.assert_not_called()
