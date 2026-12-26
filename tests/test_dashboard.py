"""Only synthetic local data. Verify the report without a browser dependency."""
from hashlib import sha256
from base64 import b64encode
from html import escape
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


HOME = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("dashboard", HOME / "scripts" / "dashboard.py")
dashboard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dashboard)


def sample():
    key = "ab" * 32
    ui = dict(source="fixture", screens=1, states=2, widths=[360, 1280], observations=4,
              storyboard=[dict(screen="settings", state=state, keys=[dict(id=action, to=end)])
                          for state, action, end in [("ready", "save", "exit"),
                                                     ("error", "retry", "ready")]])
    design = dict(ui=ui, phases=["brief", "build", "handoff"],
                  tokens=dict(themes=2, tokens=30, aliases=6, minimum_contrast_milli=5223,
                              contrast_checks=14, migration_slots=3, migration_changes=2,
                              migration_verified=1),
                  comments=dict(counts=dict(pending=0, working=0, resolved=5)))
    task = dict(id="settings-ui", mode="FULL", two_pass=True, E1="1" * 64, W1="2" * 64,
                changed=["ui/index.html"], design=design, behavior=dict(candidate="c" * 64))
    p = dict(task=task, candidate=key, level="strict", checks=["layout"], models=["recovery"])
    rows = [dict(id="R-1", text="Налаштування на телефоні", source="docs/mobile.md",
                 expect="Форма вміщується по ширині екрана.", check="layout"),
            dict(id="R-2", text="Відновлення після помилки", source="docs/retry.md",
                 expect="Після повторної спроби введені дані зберігаються.", check="recovery")]
    wf = dict(task=task["id"], state="READY", W2="PASS", next="handoff", requirements=rows,
              issues={}, recipient=False)
    proof = dict(status="verified", candidate=key, seal="s" * 64, run="r" * 32,
                 checks=dict(layout=dict(passed=9, failed=0, skipped=0)),
                 models=dict(recovery=dict(states=4, edges=5, pairs=7, routes=9, steps=55)),
                 review={"technical": dict(reviewer="reviewer-1", finding="Повторна спроба успішна."),
                         "product": dict(reviewer="reviewer-2", finding="Клавіатура не перекриває дії.")})
    return dict(plan=p, workflow=wf, audit={}, evidence=proof)


class DashboardTests(unittest.TestCase):
    def test_workshop_project_without_managed_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workshop"
            shutil.copytree(HOME / "examples" / "workshop", root)
            def loom(*args):
                subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(HOME / "scripts/loom.py"),
                                "--root", str(root), *args], check=True, stdout=subprocess.DEVNULL)
            loom("init", "--goal", "Локальна демонстрація")
            shutil.move(root / "design.json", root / ".loom/design.json")
            loom("adapt", "--apply")
            loom("design", "--record", "--observer", "tester", "--environment", "offline")
            loom("report")
            report = root / ".loom/local"
            page = (report / "report.html").read_text(encoding="utf8")
            exported = json.loads((report / "report.json").read_text(encoding="utf8"))
        self.assertNotIn("task", exported["plan"])
        self.assertIn("figmosha", exported["plan"]["design"])
        self.assertTrue("Figma" in page)
        self.assertTrue("offline" in page)
        self.assertTrue("Tokens" in page and "Comments" in page)
        task_page = dashboard.render(dict(plan={"task": {"design": exported["plan"]["design"]}}))
        for html in (page, task_page):
            self.assertEqual(html.count("— →"), 0)
            for pair, count in [("save → error", 1), ("cancel → exit", 2),
                                ("retry → success", 1), ("close → exit", 1)]:
                self.assertEqual(html.count(pair), count)
        workflow = dict(state="BLOCKED", next="design --record")
        self.assertIn("loomix design --record", dashboard.render(dict(workflow=workflow)))

    def test_verified_without_script_and_exact_csp(self):
        rendered = dashboard.render(sample())
        self.assertIn("Loomix Harness", rendered)
        self.assertNotIn("Loom Lite", rendered)
        self.assertIn("<code>loomix handoff</code>", rendered)
        self.assertIn("<code>loomix test → loomix checkpoint</code>",
                      dashboard.render(dict(workflow={"next": "test then checkpoint"})))
        for element in ("script", "style"):
            blocks = re.findall(f"<{element}>(.*?)</{element}>", rendered, re.S)
            self.assertEqual(len(blocks), 1)
            digest = b64encode(sha256(blocks[0].encode()).digest()).decode()
            self.assertIn(f"{element}-src 'sha256-{digest}'", rendered)
        self.assertIn("default-src 'none'", rendered)
        self.assertNotIn("unsafe-inline", rendered)
        body = rendered.split("<body>")[1].split("<script>")[0]
        for label in ("Candidate verified", "E1", "W1", "W2", "I1", "Test fixture",
                      "5.223 ∶ 1", "retry → ready", "Pairs 7", "Passed 9", "Comments", "Tokens",
                      "reviewer-1", "reviewer-2", "Відновлення після помилки", "First pass"):
            self.assertIn(label, body)
        self.assertNotIn("<tr hidden", body)

    def test_english_interface_preserves_multilingual_evidence(self):
        data = sample()
        data["workflow"]["requirements"][0]["text"] = "München · 再試行 · مسودة"
        page = dashboard.render(data)
        for text in ('<html lang="en">', 'aria-label="Search · Requirements"',
                     "Search this table", "All states", "Reset", "No matches.",
                     "toLocaleLowerCase('en')", "München · 再試行 · مسودة",
                     "Повторна спроба успішна.", "Клавіатура не перекриває дії."):
            self.assertIn(text, page)
        self.assertNotIn("5,223", page)
        self.assertNotRegex(dashboard.render({}), r"[\u0400-\u04ff]")

    def test_injection_is_text_in_every_section(self):
        d = sample()
        value = '\"><script>alert(1)</script><img src=x onerror="x">'
        d["workflow"]["requirements"][0].update(text=value, source=value, expect=value)
        d["workflow"]["issues"] = {value: dict(reason=value, decision=value)}
        d["plan"]["task"]["id"] = value
        d["plan"]["task"]["design"]["ui"]["storyboard"][0].update(state=value)
        d["evidence"]["review"]["product"]["finding"] = value
        page = dashboard.render(d)
        self.assertNotIn(value, page)
        self.assertNotIn("<img", page)
        self.assertEqual(page.count("<script>"), 1)
        self.assertGreaterEqual(page.count(escape(value)), 10)

    def test_stale_no_plan_and_nonmatching_proof(self):
        d = sample()
        d["evidence"]["candidate"] = "other"
        self.assertNotIn("Candidate verified", dashboard.render(d))
        self.assertNotIn("loomix handoff", dashboard.render(d))
        d["plan"] = {}
        d["workflow"].update(state="STALE", reason="<changed>", next="e1")
        d["evidence"] = {"status": "unverified"}
        page = dashboard.render(d)
        for label in ("Evidence is out of date", "&lt;changed&gt;", "Check requirements", 'data-state="stale"'):
            self.assertIn(label, page)
        self.assertNotIn('class="pill pass"', page)

    def test_recheck_design_source_and_packet(self):
        d = sample()
        d["workflow"].update(recipient=True)
        d["plan"]["task"].update(I1="a" * 64)
        d["plan"]["task"]["design"].update(dsf=dict(phases=[1, 2], criteria=16),
            observation=dict(observer="qa", environment="Edge <offline>", evidence="e" * 64))
        page = dashboard.render(d)
        for text in ("DSF", "Edge &lt;offline&gt;", "a" * 64, "e" * 64):
            self.assertIn(text, page)
        self.assertNotIn("Not applicable", page)
        d["workflow"]["candidate"] = "different"
        self.assertNotIn("loomix handoff", dashboard.render(d))
        self.assertIn("blocked &amp; waiting", dashboard.render(dict(audit={"reason": "blocked & waiting"})))

    def test_blocked_comment_and_issue(self):
        d = sample()
        wf = d["workflow"]
        wf.update(state="BLOCKED", next="resolve", design=d["plan"]["task"]["design"])
        wf["design"]["comments"]["counts"]["pending"] = 42
        wf["issues"] = {"bug": dict(status="open", requirement="R-2", reason="Немає виходу")}
        page = dashboard.render(dict(plan={}, workflow=wf, evidence={"status": "unverified"}))
        for text in ('data-state="warn"', 'data-state="wait"', "Немає виходу", ">42<"):
            self.assertIn(text, page)

    def test_legacy_and_incomplete_task(self):
        d = sample()
        d.pop("workflow")
        d["plan"].pop("task")
        d["plan"]["obligations"] = ["regression"]
        d["evidence"]["review"] = d["evidence"]["review"]["product"]
        page = dashboard.render(d)
        self.assertIn("regression", page)
        self.assertIn("reviewer-2", page)
        self.assertNotIn('aria-label="Stages"', page)
        self.assertIn("Gathering evidence", dashboard.render(dict(workflow=dict(
            state="INTAKE", next="e1", requirements=[None, {}]))))
