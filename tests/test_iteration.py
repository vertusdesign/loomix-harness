"""Exercise short feedback loops independently of final admission."""

import json
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_preflight import Fixture, OK
import test_flow
from freeze_fixture import freeze, reopen
import gate
import timing
import workspace as ws


class Iteration(Fixture):
    def focused(self, key, **kwargs):
        return self.cli("preflight", "--focused", "--trust", key, **kwargs)

    def test_fallback_and_a_map_that_selects_every_check(self):
        def refused(why):
            preview = self.cli("preflight")
            feedback = preview["feedback"]
            self.assertEqual(feedback["reason"], why)
            self.assertFalse(feedback["focused"])
            self.assertEqual(feedback, self.cli("plan", "--brief")["feedback"])
            self.assertIn(why, self.focused(preview["candidate"], fail=True))
            self.assertFalse(self.cli("timings")["attempts"])

        with patch.object(gate, "invoke") as calls:
            refused("no-baseline")
            self.snapshot()
            refused("no-change")
            self.doc.write_text("New expectations")
            refused("unmapped-input")
            self.cfg["preflight"]["areas"][0]["tests"].append("other")
            self.store()
            self.snapshot()
            self.source.write_bytes(b"state=1")
            refused("all-checks")
            self.cfg.pop("preflight")
            self.store()
            refused("no-map")
            with self.assertRaises(SystemExit) as error:
                self.cli("preflight", "--snapshot", "--focused", "--trust", self.key())
            self.assertEqual(error.exception.code, 2)
            calls.assert_not_called()

    def test_fix_in_batches_then_qualify_once(self):
        test_flow.Work.setup_task(self)
        with patch.object(gate, "invoke", return_value=OK) as calls:
            for value in (1, 2, 3):
                self.source.write_text("state=%d" % value)
                route = self.cli("route", "resume", "debug", "--with-plan", "--read")
                plan = route["plan"]
                self.assertEqual(route["mode"], "FULL")
                self.assertIn("counterexamples", route["status"]["before_review"])
                self.assertTrue(plan["feedback"]["focused"])
                self.assertIn("--focused", route["guides"]["plan"])
                self.assertEqual(plan["feedback"], self.cli("preflight")["feedback"])
                key = plan["candidate"]
                run = self.focused(key)
                self.assertEqual(set(run["checks"]), {"lint", "save", "peer", "dep"})
                self.assertFalse(run["admission"])
                self.assertIn("unchanged-pass", self.focused(key, fail=True))
                self.cli("qualify", "--trust", key, fail=True)
            self.assertEqual(calls.call_count, 12)
            freeze(self.cli, self.cli("plan"))
            self.assertIn("admit status", self.focused(key, fail=True))
            self.cli("qualify", "--trust", key)
            self.assertEqual([c.args[0]["id"] for c in calls.call_args_list].count("other"), 1)
            self.assertEqual(self.cli("admit", "status")["final_pending"], ["product", "technical"])
            self.cli("seal", fail=True)
            reopen(self.cli, "A related consumer still shows the stale value.")
            self.source.write_text("state=4")
            feedback = self.cli("admit", "plan", "--brief")["feedback"]
            self.assertEqual(feedback["qualifications"], 1)
            self.assertIn("last_qualification_ms", feedback)
            self.assertIn("counterexamples", feedback["before_repeat"])
            self.assertTrue(feedback["focused"])

    def test_the_map_also_judges_new_and_removed_files(self):
        folder = self.root / "reader"
        folder.mkdir()
        (folder / "old.py").write_bytes(b"1")
        self.source.write_bytes(b"state=1")
        self.snapshot()
        (folder / "new.py").write_bytes(b"1")
        result = self.cli("preflight")
        self.assertEqual(result["relevance"]["additions"], ["reader/new.py"])
        self.assertEqual(result["selected"], ["dep", "lint", "peer", "save"])
        self.assertTrue(result["feedback"]["focused"])
        (folder / "old.py").unlink()
        result = self.cli("preflight")
        self.assertEqual(result["relevance"]["removals"], ["reader/old.py"])
        self.assertEqual(self.focused(result["candidate"])["status"], "preflight-passed")
        # A file that no area names still selects everything, and the advice names it.
        for name in ("loose.py", ".hidden"):
            path = self.root / name
            path.write_bytes(b"1")
            result = self.cli("preflight")
            self.assertEqual(len(result["selected"]), 5, name)
            self.assertEqual(result["feedback"]["reason"], "inventory-change", name)
            self.assertIn("No area in preflight.areas covers " + name, result["feedback"]["advice"])
            path.unlink()

    def test_a_wrong_setting_is_named(self):
        good = self.cfg["preflight"]
        area = good["areas"][0]
        for change, said in (
                (dict(always="save"), "It needs the lists always"),
                (dict(required=["gone.txt"]), "outside this candidate: gone.txt"),
                (dict(adapters=[dict(id="Lint", argv=["x"])]), "Each of preflight.adapters"),
                (dict(areas=[dict(area, paths=[])]), "Only tests and depends can be empty"),
                (dict(areas=[dict(area, tests=["nope"])]), "does not exist: nope"),
                (dict(areas=[dict(area, depends=["nowhere"])]), "does not exist: nowhere"),
                (dict(always=["save"]), "these early adapters: lint")):
            self.cfg["preflight"] = dict(good, **change)
            self.store()
            self.assertIn(said, self.cli("plan", fail=True))

    def test_an_interrupted_run_can_simply_run_again(self):
        self.snapshot()
        self.source.write_bytes(b"state=1")
        key = self.key()
        with patch.object(gate, "invoke", side_effect=KeyboardInterrupt):
            self.assertIn("Interrupted", self.focused(key, fail=True))
        rows = timing.history(self.root)
        self.assertTrue(timing.interrupted(rows[-1]))
        self.assertTrue(self.cli("preflight")["feedback"]["focused"])
        # Without an end nobody knows whether the job still works.
        del rows[-1]["end"], rows[-1]["ms"]
        ws.save(self.root, timing.LOG, rows)
        self.assertEqual(self.cli("preflight")["feedback"]["reason"], "unfinished")

    def test_failure_needs_diagnosis_and_drift_still_needs_trust(self):
        self.snapshot()
        self.source.write_bytes(b"state=-1")
        old = self.key()
        self.assertIn("Incomplete", self.focused(old, fail=True))
        with patch.object(gate, "invoke") as calls:
            self.assertIn("--reason environment", self.focused(old, fail=True))
            self.source.write_bytes(b"state=1")
            self.assertIn("--trust", self.focused(old, fail=True))
            calls.assert_not_called()
        self.assertEqual(self.focused(self.key())["status"], "preflight-passed")

    def test_earlier_checks_do_not_start_a_deferred_native_gate(self):
        self.cfg["admission"] = {"heavy": ["save"]}
        self.store()
        self.snapshot()
        self.source.write_bytes(b"state=1")
        result = self.focused(self.key())
        self.assertEqual(result["deferred"], ["save"])
        self.assertNotIn("save", result["checks"])
        self.assertEqual(result["feedback"]["project_checks"], 2)
        self.assertFalse(result["admission"])

    def test_deferred_check_does_not_make_a_broad_selection_look_small(self):
        self.cfg["admission"] = {"heavy": ["other"]}
        self.store()
        self.snapshot()
        self.source.write_bytes(b"state=1")
        with patch.object(ws, "engine", wraps=ws.engine) as engine:
            plan = self.cli("plan")
            self.assertEqual(engine.call_count, 1)
        self.assertEqual(plan["feedback"]["eligible_checks"], 3)
        self.assertIn("all-checks", self.focused(plan["candidate"], fail=True))
        self.cfg["admission"]["heavy"] = ["other", "dep", "save", "peer"]
        self.store()
        self.snapshot()
        self.source.write_bytes(b"state=2")
        self.assertEqual(self.focused(self.key())["selected"], ["lint"])

    def test_inspect_slow_group_and_unfinished_work_before_repeating(self):
        self.snapshot()
        self.source.write_bytes(b"state=1")
        with patch.object(gate, "invoke", return_value=OK):
            self.focused(self.key())
        rows = timing.history(self.root)
        rows[-1]["ms"] = 1800000
        ws.save(self.root, timing.LOG, rows)
        self.source.write_bytes(b"state=2")
        key = self.key()
        with patch.object(gate, "invoke") as calls:
            self.assertIn("over-budget", self.focused(key, fail=True))
            rows[-1]["policy"] = "a" * 64
            ws.save(self.root, timing.LOG, rows)
            self.assertTrue(self.cli("plan")["feedback"]["focused"])
            rows[-1]["status"] = "running"
            del rows[-1]["end"], rows[-1]["ms"]  # As in the history of a job that still works.
            ws.save(self.root, timing.LOG, rows)
            self.assertIn("unfinished", self.focused(key, fail=True))
            calls.assert_not_called()

    def test_preview_is_not_a_promise_about_a_later_selection(self):
        self.snapshot()
        self.source.write_bytes(b"state=1")
        key = self.key()
        self.assertTrue(self.cli("preflight", "--focused")["feedback"]["focused"])
        (self.root / ".loom/local/preflight-base.json").unlink()
        with patch.object(gate, "invoke", return_value=OK) as calls:
            self.assertIn("no-baseline", self.focused(key, fail=True))
            calls.assert_not_called()
            regular = self.cli("preflight", "--trust", key)
            self.assertEqual(len(regular["checks"]), 5)
            self.assertFalse(regular["admission"])

    def test_no_extra_run_after_qualification_even_without_a_freeze(self):
        self.snapshot()
        self.source.write_bytes(b"state=1")
        key = self.key()
        self.cli("qualify", "--trust", key)
        self.cli("seal")
        self.assertIn("admit status", self.focused(key, fail=True))
        self.cli("verify")
        self.assertEqual(len(self.cli("timings")["attempts"]), 1)

    def test_private_or_damaged_history_cannot_grant_a_focused_run(self):
        self.snapshot()
        self.source.write_bytes(b"state=1")
        ws.save(self.root, ws.CACHE + "timings.json", ["PRIVATE"])
        plan = self.cli("plan")
        self.assertFalse(plan["feedback"]["focused"])
        self.assertNotIn("PRIVATE", json.dumps(plan))
        with patch.object(gate, "invoke") as calls:
            self.focused(plan["candidate"], fail=True)
            calls.assert_not_called()

    def test_guidance_is_scoped_and_old_bindings_survive(self):
        rules = self.root / "AGENTS.md"
        self.assertIn("trigger", rules.read_text(encoding="utf8"))
        prior = b"Local policy\r\n" + ws.PRIOR_NOTICE.replace("\n", "\r\n").encode()
        rules.write_bytes(prior)
        for intent in ("change", "debug", "ui"):
            route = self.cli("route", intent, "--read", "--with-plan")
            self.assertIn("--focused", route["guides"]["plan"])
            self.assertEqual(route["plan"]["feedback"], self.cli("plan")["feedback"])
        self.assertEqual(rules.read_bytes(), prior)
        self.assertEqual(self.cli("route", "consult")["use"], [])
        self.assertFalse(ws.has_notice(prior + ws.NOTICE.encode()))
        self.assertFalse(ws.has_notice(prior.replace(b"Never", b"Always")))
