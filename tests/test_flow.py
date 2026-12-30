"""Acceptance tests exercise the same public dispatcher against isolated workspaces."""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "tests"))
sys.path.insert(0, str(BASE / "scripts"))
import flow
import loom
from freeze_fixture import freeze, reopen
from workspace import CACHE, CONFIG, read, save


class Work(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.prepare()

    def prepare(self):
        # Worker leases belong outside both the candidate and the operator's home.
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("LOOMIX_RUNNER_STATE_DIR", None)
        private_home = patch.object(Path, "home", return_value=Path(home.name).resolve())
        private_home.start()
        self.addCleanup(private_home.stop)
        self.doc = self.root / "request.txt"
        self.doc.write_bytes(b"Save safely")
        self.source = self.root / "app.py"
        self.source.write_bytes(b"state=0")
        (self.root / "check.py").write_bytes(
            b"import runpy,json\ns=runpy.run_path('app.py')['state']\n"
            b"print(json.dumps(dict(passed=max(s,0),failed=int(s<0),skipped=0)))"
        )
        self.cli("init", "--goal", "Save draft")
        cfg = read(self.root, CONFIG)
        cfg["checks"] = [
            dict(id="save", argv=["{python}", "-I", "check.py"], covers=["python", "regression"])
        ]
        save(self.root, CONFIG, cfg)

    def cli(self, *args, fail=False):
        with (
            patch.object(sys, "argv", ["loom", "--root", str(self.root), *args]),
            contextlib.redirect_stdout(io.StringIO()) as out,
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            result = loom.main()
        if fail:
            self.assertTrue(result, args)
            return err.getvalue()
        self.assertEqual(result, 0, (args, err.getvalue()))
        return json.loads(out.getvalue())

    def setup_task(self, mode="FULL", more=(), begin=True):
        self.cli("start", "--task", "D1", "--mode", mode, *more)
        t = read(self.root, flow.TASK)
        t["requirements"] = [
            dict(
                id="R-1", source="request.txt", text="Keep draft", expect="Draft restored", check="save"
            )
        ]
        t["owner"] = "owner"
        if t["two_pass"]:
            t["presentation"] = ["app.py"]
        t["packages"] = [dict(worker="maker", paths=["app.py"], components=["draft"])]
        t["decisions"] = {"R-1": "Local store"}
        if mode != "MICRO":
            a, b, c = [
                dict(actor=k, session="chat-" + k, provider="single", summary=k + " challenge")
                for k in ["one", "two", "three"]
            ]
            t.update(plans=[a, b], technical=c)
        save(self.root, flow.TASK, t)
        if begin:
            self.cli("e1")
            self.cli("w1")
            self.source.write_bytes(b"state=1")
        return t

    def qualify(self):
        plan = self.cli("plan")
        key = plan["candidate"]
        if "task" in plan:
            freeze(self.cli, plan)
            self.assertEqual(self.cli("status")["next"], "qualify")
        self.cli("qualify", "--trust", key)
        return key

    def review(self, key, who="peer", role="product", fail=False):
        self.cli(
            "review",
            "--candidate",
            key,
            "--reviewer",
            who,
            "--role",
            role,
            "--finding",
            "Retried reopen after loss",
            fail=fail,
        )

    def finish(self, micro=False):
        key = self.qualify()
        self.review(key)
        if not micro:
            self.review(key, "qa", "technical")
        self.cli("seal")
        self.cli("verify")
        return key

    def test_managed_start(self):
        self.setup_task("FAST")
        self.assertEqual(self.cli("status")["next"], "admit review")
        key = self.qualify()
        self.review(key, "Maker", fail=True)
        self.review(key)
        self.review(key, "peer", "technical", fail=True)
        self.cli("seal", fail=True)
        self.review(key, "different", "technical")
        self.cli("seal")
        self.assertEqual(self.cli("status")["state"], "READY")
        self.assertEqual(self.cli("report")["status"], "verified")
        self.doc.write_bytes(b"Changed source")
        self.assertEqual(self.cli("status")["state"], "STALE")
        self.cli("verify", fail=True)
        self.assertEqual(self.cli("report")["status"], "unverified")
        self.cli("e1")
        self.cli("plan", fail=True)
        self.cli("w1")
        self.cli("verify", fail=True)
        self.assertNotEqual(key, self.cli("plan")["candidate"])

    def test_locality(self):
        t = self.setup_task("MICRO", begin=False)
        t["risks"] = ["permission"]
        save(self.root, flow.TASK, t)
        self.cli("e1", fail=True)
        t["risks"] = []
        save(self.root, flow.TASK, t)
        self.cli("e1")
        self.cli("w1")
        self.source.write_bytes(b"state=1")
        key = self.finish(True)
        self.assertEqual(key, self.cli("plan")["candidate"])
        (self.root / "check.py").write_bytes(b"pass")
        self.cli("verify", fail=True)

    def test_overlap_and_plans(self):
        t = self.setup_task(begin=False)
        t["plans"][0]["session"] = t["plans"][1]["session"]
        save(self.root, flow.TASK, t)
        self.cli("e1")
        self.cli("w1", fail=True)
        t["plans"][0]["session"] = "new"
        t["packages"].append(dict(worker="other", paths=["app.py"], components=[]))
        save(self.root, flow.TASK, t)
        self.cli("w1", fail=True)
        t["packages"][-1]["paths"] = ["elsewhere"]
        t["packages"][-1]["components"] = ["draft"]
        save(self.root, flow.TASK, t)
        self.cli("w1", fail=True)

    def test_pause_and_cancel(self):
        self.setup_task()
        self.cli("pause", "--reason", "waiting")
        self.assertEqual(self.cli("status")["state"], "BLOCKED")
        self.cli("plan", fail=True)
        self.cli("resume", "--reason", "done")
        self.cli("plan")
        self.cli("archive", "--task", "D1", "--reason", "Withdrawn")
        self.assertTrue((self.root / CACHE / "archive/D1.json").exists())
        self.cli("start", "--task", "D1", fail=True)

    def test_issues(self):
        self.setup_task()
        key = self.qualify()
        self.cli(
            "raise-issue",
            "--issue",
            "F1",
            "--severity",
            "major",
            "--requirement",
            "R-1",
            "--reason",
            "Lost state",
        )
        self.review(key, fail=True)
        self.cli("resolve", "--issue", "F1", "--reason", "Done", fail=True)
        self.source.write_bytes(b"state=2")
        self.cli("resolve", "--issue", "F1", "--reason", "Transaction fixed")
        reopen(self.cli, "The fix changes the stored draft after the original qualification.")
        self.finish()

    def test_two_pass(self):
        self.setup_task(more=["--two-pass"])
        k = self.cli("plan")["candidate"]
        self.cli("admit", "review", "--candidate", k, "--role", "product",
                 "--reviewer", "early-product", "--finding", "Presentation is still pending.",
                 fail=True)
        self.cli("qualify", "--trust", k, fail=True)
        self.cli("checkpoint", "--candidate", k, fail=True)
        self.cli("test", "--trust", k)
        self.cli("checkpoint", "--candidate", k)
        self.source.write_bytes(b"state=2")
        k = self.cli("plan")["candidate"]
        self.cli("qualify", "--trust", k, fail=True)
        self.cli("test", "--trust", k)
        self.cli("checkpoint", "--candidate", k, fail=True)
        self.source.write_bytes(b"state=1 # presentation")
        self.finish()

    def test_handoff(self):
        self.setup_task()
        self.cli("handoff", fail=True)
        self.finish()
        card = read(self.root, self.cli("handoff")["path"])
        with tempfile.TemporaryDirectory() as target:
            self.root = Path(target).resolve()
            self.prepare()
            save(self.root, flow.INCOMING, card)
            self.setup_task(more=["--recipient"], begin=False)
            self.cli("e1")
            self.cli("w1", fail=True)
            self.cli("i1")
            self.cli("w1")
            self.cli("seal", fail=True)
            card["body"]["requirements"] = []
            save(self.root, flow.INCOMING, card)
            self.cli("e1", fail=True)

    def test_skip_and_downgrade(self):
        t = self.setup_task()
        t["mode"] = "MICRO"
        save(self.root, flow.TASK, t)
        self.cli("e1", fail=True)
        self.cli("plan", fail=True)
        (self.root / flow.TASK).unlink()
        self.cli("plan", fail=True)

    def test_unregistered_changes(self):
        self.setup_task()
        (self.root / "app.py").write_bytes(b"state=1")
        k = self.qualify()
        b = read(self.root, flow.BOOK)
        b["history"].append(["test", "reopened"])
        save(self.root, flow.BOOK, b)
        self.review(k, fail=True)

    def test_substitute_checker(self):
        t = self.setup_task(more=["--two-pass"], begin=False)
        t["packages"][0]["paths"].append("check.py")
        save(self.root, flow.TASK, t)
        self.cli("e1")
        self.cli("w1")
        self.source.write_bytes(b"state=1")
        key = self.cli("plan")["candidate"]
        self.cli("test", "--trust", key)
        self.cli("checkpoint", "--candidate", key)
        self.source.write_bytes(b"state=-1")
        (self.root / "check.py").write_bytes(b"print('changed')")
        self.cli("plan", fail=True)

    def test_protected(self):
        t = self.setup_task()
        (self.root / "check.py").write_bytes(b"print('changed')")
        t["requirements"][0]["source"] = "check.py"
        save(self.root, flow.TASK, t)
        self.cli("e1")
        self.cli("w1")
        self.cli("plan", fail=True)

    def test_same_planner(self):
        self.setup_task()
        self.review(self.qualify(), "one", fail=True)

    def test_policy_downgrade(self):
        t = self.setup_task(more=["--two-pass", "--design"])
        t.update(two_pass=False, design=False)
        save(self.root, flow.TASK, t)
        self.cli("e1", fail=True)

    def test_invalid_transfer(self):
        from workspace import digest

        fake = dict(W2="PASS", candidate="x", seal="x", checks="x", requirements="x")
        save(self.root, flow.INCOMING, dict(body=fake, digest=digest(fake)))
        self.setup_task(more=["--recipient"], begin=False)
        self.cli("e1", fail=True)

    def test_resolved_regression(self):
        self.setup_task()
        self.cli(
            "raise-issue",
            "--issue",
            "F1",
            "--severity",
            "blocker",
            "--requirement",
            "R-1",
            "--reason",
            "Repeat",
        )
        self.source.write_bytes(b"state=2")
        self.cli("resolve", "--issue", "F1", "--reason", "Fixed")
        self.source.write_bytes(b"state=1")
        key = self.cli("plan")["candidate"]
        self.cli("qualify", "--trust", key, fail=True)

        status = self.cli("status")
        self.assertEqual(status["issues"]["F1"]["status"], "open")
        self.assertEqual(status["next"], "implement")
        self.cli("report")
        self.assertIn("Open", (self.root / CACHE / "report.html").read_text(encoding="utf8"))
        self.source.write_bytes(b"state=2")
        self.assertEqual(self.cli("status")["issues"]["F1"]["status"], "resolved")

    def test_design_directory(self):
        t = self.setup_task(begin=False)
        t["packages"][0]["paths"].append(".design/result.md")
        save(self.root, flow.TASK, t)
        self.cli("e1")
        self.cli("w1")

    def test_unbound_recipient(self):
        save(self.root, flow.INCOMING, {"W2": "FAIL"})
        self.cli("plan", fail=True)

    def test_late_w1(self):
        self.setup_task(begin=False)
        self.cli("e1")
        self.source.write_bytes(b"state=1")
        self.cli("w1", fail=True)

    def test_removed_contract(self):
        name = ".loom/design.json"
        save(self.root, name, {"comments": {"notes": "private.json"}})
        self.setup_task()
        (self.root / name).unlink()
        self.cli("plan", fail=True)
        self.cli("e1", fail=True)

    def test_adapter_alias(self):
        cfg = {"checks": [{"argv": ["{python}", "-I", "./probe.py"]}], "models": []}
        t = {"presentation": ["probe.py"], "packages": [{"paths": ["probe.py"]}]}
        with self.assertRaises(ValueError):
            flow.guard({}, t, cfg)
        t = {"presentation": ["ui/checkout.css"], "packages": [{"paths": ["ui/checkout.css"]}]}
        self.assertTrue(flow.guard({}, t, cfg))

    def test_adapter_id(self):
        for i in range(2):
            if i:
                (self.root / flow.INCOMING).unlink()
            key = ("_save", "-save")[i]
            from workspace import digest

            body = dict(
                W2="PASS",
                id="from",
                checks={key: dict(passed=1, failed=0, skipped=0)},
                models={},
                artifacts={},
                facts="e" * 64,
                candidate="a" * 64,
                seal="b" * 64,
                requirements=[dict(id="R-1", source="x", text="x", expect="x", check=key)],
                decisions={"R-1": "OK"},
            )
            save(self.root, flow.INCOMING, dict(body=body, digest=digest(body)))
            self.assertEqual(flow.packet(self.root)["body"], body)

    def test_design_lifecycle(self):
        demo = BASE / "examples/workshop"
        shutil.copytree(demo, self.root, dirs_exist_ok=True)
        html = self.root / "ui/index.html"
        final = html.read_bytes()
        html.write_bytes(b"<title>Pending</title>")
        save(self.root, ".loom/design.json", read(self.root, "design.json"))
        cfg = read(self.root, CONFIG)
        cfg["checks"][0]["covers"].append("web")
        save(self.root, CONFIG, cfg)
        self.cli("adapt", "--apply")
        t = self.setup_task(more=["--two-pass", "--design"], begin=False)
        t["phases"] = {k: {"omit": "No scope in fixture"} for k in flow.PHASES}
        for phase, n in (
            ("brief", "request.txt"),
            ("build", "ui/index.html"),
            ("handoff", "ui/storyboard.json"),
        ):
            t["phases"][phase] = {"file": n}
        t["presentation"] = ["ui/index.html"]
        t["packages"][0]["paths"].append("ui/index.html")
        save(self.root, flow.TASK, t)
        self.cli("e1")
        self.cli("w1")
        self.source.write_bytes(b"state=1")
        k = self.cli("plan")["candidate"]
        self.cli("test", "--trust", k)
        self.cli("checkpoint", "--candidate", k)
        html.write_bytes(final)
        self.cli("plan", fail=True)
        self.cli("design", "--record", "--observer", "fixture", "--environment", "CI")
        self.finish()
        self.assertEqual(self.cli("report")["status"], "verified")
        report = read(self.root, CACHE + "report.json")
        self.assertEqual(report["workflow"]["W2"], "PASS")
        self.assertEqual(report["plan"]["task"]["design"]["ui"]["observations"], 6)
        record = read(self.root, CACHE + "observation.json")
        record["environment"] = "changed"
        save(self.root, CACHE + "observation.json", record)
        self.cli("verify", fail=True)
