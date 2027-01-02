"""Applicability is a question before planning, never evidence for admission."""
from pathlib import Path
import os
import subprocess
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_preflight import Fixture
import test_flow
import gate
import workspace as ws


class Necessity(Fixture):
    def test_no_plan_or_ledger(self):
        with patch.object(ws, "plan", side_effect=AssertionError), patch.object(gate, "invoke") as calls:
            self.assertIsNone(self.cli("need")["required"])
            result = self.cli("need", "--advice")
            self.assertIs(result["required"], False)
            self.assertFalse(result["admission"])
            self.assertEqual(result["checks"], {})
            self.assertIs(self.cli("need", "--advice", "--trigger", "Release verification requested")["required"], True)
            self.assertFalse((self.root / ".loom/task.json").exists())
            calls.assert_not_called()

    def test_reviewed_prose_and_mixed_change(self):
        def git(*args):
            return subprocess.check_output(["git", "-c", "user.name=Example", "-c", "user.email=test@example.org",
                                            "-c", "core.autocrlf=false", *args], cwd=self.root,
                                           env={k: v for k, v in os.environ.items()
                                                if not k.upper().startswith("GIT_")}).decode().strip()

        git("init", "-q")
        name = "Manual.md"
        path = self.root / name
        path.write_text("Birds fly.\n\nBirds fly.\n")
        git("add", ".")
        git("commit", "-qm", "before")
        base = git("rev-parse", "HEAD")
        args = ["need", "--base", base]
        with patch.object(ws, "plan", side_effect=AssertionError):
            self.assertFalse(self.cli(*args)["required"])
            path.write_text("Birds fly.\n")
            self.assertIsNone(self.cli(*args)["required"])
            args += ["--guide", name]
            answer = self.cli(*args)
            self.assertEqual(answer["changed"], [name])
            for other in ("./" + name, str(path)):
                self.assertEqual(self.cli(*args[:-1], other), answer)
            for other in ("HEAD", base[:10], "0" * 40):
                self.assertIn("git rev-parse", self.cli("need", "--base", other, "--guide", name)["next"])
            self.assertIs(answer["required"], False)
            self.assertFalse(answer["admission"])
            self.assertIs(self.cli(*args, "--trigger", "Changed recovery contract")["required"], True)
            for text in ("Run every check.", "~~~\nexample\n~~~", "[target](new)", "    code", ""):
                path.write_text(text)
                self.assertIsNone(self.cli(*args)["required"])
            path.write_text("Birds fly.\n")
            # The same words with another number or a negation say something else.
            from necessity import prose_only
            self.assertTrue(prose_only("Birds fly. We saw 50\nof them.", "All birds fly. We saw 50 of them."))
            for text in ("The 5 birds fly.", "The 50 birds do not fly.", "The 50 birds can't fly.", "No 50 birds fly.", "Birds fly."):
                self.assertFalse(prose_only("The 50 birds fly.", text), text)
            for old, new in (("Two birds. Ten ants.", "Ten birds. Two ants."), ("It is not fast. It is safe.", "It is fast. It is not safe."),
                             ("Wait for 5 days.\nThen call.", "Then call.\nWait for 50 days."), ("Sing.\nDo not fly.", "Sing.")):
                self.assertFalse(prose_only(old, new), new)
            extra = self.root / "new.py"
            extra.write_text("executable = True\n")
            self.assertIsNone(self.cli(*args)["required"])
            git("add", "new.py")
            self.assertIsNone(self.cli(*args)["required"])

    def test_no_default_keeps_explicit_requirements(self):
        self.cfg["preflight"].update(always=[], adapters=[])
        self.store()
        task = test_flow.Work.setup_task(self, begin=False)
        task["packages"][0]["paths"].append("unknown.txt")
        ws.save(self.root, ".loom/task.json", task)
        self.cli("e1")
        self.cli("w1")
        self.assertEqual(self.cli("preflight")["selected"], ["save"])
        (self.root / "unknown.txt").write_bytes(b"?")
        result = self.cli("preflight")
        self.assertEqual(result["selected"], ["save"])
        self.assertEqual(result["relevance"]["fallback"], "inventory-change")

    def test_receipt_reader_stays_final_without_early_adapters(self):
        self.cfg["preflight"].update(always=[], adapters=[])
        self.cfg["reports"] = dict(directory="output", files=["check.json"], check="save")
        self.store()
        self.snapshot()
        self.source.write_bytes(b"state=2")
        self.assertEqual(self.cli("preflight")["deferred"], ["save"])

    def test_empty_map_does_not_turn_into_an_adapter_run(self):
        spec = self.cfg["preflight"]
        spec.update(always=[], adapters=[], areas=[dict(id="copy", paths=["app.py"], tests=[], depends=[])])
        self.store()
        with patch.object(gate, "invoke") as calls:
            self.assertEqual(self.cli("preflight", "--trust", self.key())["status"], "unresolved")
            calls.assert_not_called()
        self.snapshot()
        with patch.object(gate, "invoke") as calls:
            for content in (None, b"state=2"):
                if content:
                    self.source.write_bytes(content)
                result = self.cli("preflight", "--trust", self.key())
                self.assertEqual(result["status"], "not-applicable")
                self.assertEqual(result["selected"], [])
                self.assertFalse(result["admission"])
                self.assertFalse(self.cli("timings")["attempts"])
            calls.assert_not_called()
