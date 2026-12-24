import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))
import bridges
from workspace import init, inventory, plan, read, save


class Bridges(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        shutil.copytree(BASE / "examples/workshop", self.root, dirs_exist_ok=True)
        init(self.root, [], "Draft", None)
        self.settings = read(self.root, "design.json")
        save(self.root, bridges.MANIFEST, self.settings)

    def run_audit(self, preview=False):
        return bridges.audit(self.root, inventory(self.root), None, "standard", preview)

    def test_workshop(self):
        before = self.run_audit()
        self.assertEqual(before["ui"]["observations"], 6)
        self.assertEqual(before["tokens"]["contrast_checks"], 8)
        self.assertEqual(before["comments"]["counts"]["resolved"], 1)
        self.assertEqual(before["figmosha"]["nodes"], 1)
        with self.assertRaises(ValueError):
            plan(self.root)

        class Case:
            record = True
            observer = "test"
            environment = "Local"
            level = None

        bridges.observe(self.root, Case())
        p = plan(self.root)[0]
        self.assertEqual(p["design"]["inputs"], before["inputs"])
        (self.root / "ui/index.html").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Stale"):
            plan(self.root)

    def test_comments(self):
        n = read(self.root, "exports/notes.json")[0]
        n.update(
            url="https://example.invalid/?access=private",
            note="private",
            outerHTML="private",
            status="working",
        )
        save(self.root, "exports/notes.json", [n])
        self.assertNotIn("private", json.dumps(self.run_audit(True)))
        with self.assertRaises(ValueError):
            self.run_audit()
        for records in ([], [n, n], [dict(n, id="another")], [dict(n, status="ignored")]):
            save(self.root, "exports/notes.json", records)
            with self.assertRaises(ValueError):
                self.run_audit(True)

    def test_wrong_target(self):
        name = "exports/selection.json"
        value = read(self.root, name)["value"]
        for wrong in (
            dict(value, fileKey="Other"),
            dict(value, nodes=[]),
            dict(value, nodes=[dict(value["nodes"][0], width=False)]),
        ):
            save(self.root, name, dict(ok=True, value=wrong))
            with self.assertRaises(ValueError):
                self.run_audit()
        save(self.root, name, dict(ok=True, value=value))
        save(self.root, "exports/targets.json", dict(files=[{"fileKey": "DemoFile"}] * 2))
        with self.assertRaises(ValueError):
            self.run_audit()

    def test_untrusted_paths(self):
        for name in ("../file", ".env", ".git/config", ".loom/project.json", "ui/../../README.md"):
            self.settings["comments"]["notes"] = name
            save(self.root, bridges.MANIFEST, self.settings)
            with self.assertRaises(ValueError):
                self.run_audit()

    def test_dsf(self):
        checklist = ".design/checklists/phase-1-brief.md"
        verdict = ".design/checklists/results/phase-1.md"
        save(self.root, bridges.MANIFEST, dict(dsf=[1]))
        doc = self.root / checklist
        doc.parent.mkdir(parents=True)
        doc.write_bytes(b"- [ ] Screen\n- [ ] Palette\n")
        result = self.root / verdict
        result.parent.mkdir()
        good = """Checked: 2026-01-01 · Checklist: `.design/checklists/phase-1-brief.md`
Result: **pass**
| 1 | Screen | pass | `ui/index.html:1` |
| 2 | Palette | pass | `palette/spec.json` |
"""
        result.write_bytes(good.encode())
        self.assertEqual(self.run_audit()["dsf"]["criteria"], 2)
        for bad in (
            good.replace("Checked:", "Date:"),
            good.replace("html:1", "html:999"),
            good.replace("Screen |", "Other |"),
            "Reopened control\n" + good,
            good.replace("| 2 |", "| 3 |"),
            good.replace("pass |", "human |"),
            good.replace("index.html", "missing"),
        ):
            result.write_bytes(bad.encode())
            with self.assertRaises(ValueError):
                self.run_audit()
