"""UI and routing contracts, including intentionally broken observations."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME / "scripts"))
import agents
import ui_review as ui


def sample(name):
    return json.loads((HOME / "examples" / (name + ".json")).read_bytes())


class Render(unittest.TestCase):
    def setUp(self):
        self.data = sample("render-audit")
        self.key = "dark-busy"
        self.row = self.data["observations"][self.key]

    def findings(self):
        return ui.audit(self.data)["attention"][self.key]

    def test_system_and_measured_states(self):
        guide = sample("system")
        report = ui.audit(self.data, system=guide)
        self.assertFalse(report["authorizes_action"] or report["attention"])
        self.assertEqual(report["required"], 4)
        self.row.update(foreground="#aaaaaa", backgrounds=["#abb9ff", "#aaaaaa"], method="pixels")
        report = ui.audit(self.data, system=guide)
        self.assertEqual(report["results"][self.key]["minimum_ratio"], 1)
        self.assertEqual(set(report["attention"][self.key]),
                         {"foreground-token-drift", "background-token-drift", "contrast"})
        self.data["colors"]["light"]["hover"] = "#141414"
        with self.assertRaises(ValueError):
            ui.audit(self.data, system=guide)

    def test_missing_unknown_and_translucent_cannot_clear_a_case(self):
        self.row["method"] = "unknown"
        self.assertIn("manual-background", self.findings())
        self.row.update(method="computed", backgrounds=["#ffffff44"])
        self.assertIn("manual-background", self.findings())
        self.row.update(backgrounds=["#ffffff"], foreground="#00000044", visible=False)
        self.assertTrue({"contrast", "not-visible"} <= set(self.findings()))
        self.row.update(width=900)
        self.assertIn("wrong-state-or-viewport", self.findings())
        del self.data["observations"][self.key]
        self.assertEqual(self.findings(), ["missing-observation"])

    def test_real_font_size_and_unrounded_threshold(self):
        self.row.update(foreground="#777777", backgrounds=["#ffffff"], weight=400, font_px=16)
        self.assertIn("contrast", self.findings())
        self.data["cases"][-1]["role"] = "large-text"
        self.assertIn("large-text-size-unconfirmed", self.findings())
        self.row["font_px"] = 24
        self.assertNotIn("contrast", self.findings())
        self.row["foreground"] = "rgba(0,0,0,.534675)"
        self.row["font_px"] = 16
        self.assertIn("contrast", self.findings())
        self.assertTrue(4.499 < ui.audit(self.data)["results"][self.key]["minimum_ratio"] < 4.5)

    def test_measurement_plan_does_not_supply_result(self):
        old = copy.deepcopy(self.data)
        self.data["revision"] = "next"
        self.data["colors"]["dark"]["hover"] = "#222222"
        self.data["observations"] = {}
        def plan(confirmed=True):
            return ui.audit(self.data, baseline=old, confirmed=confirmed, plan=True)["capture"]
        self.assertEqual(plan(), [self.key])
        self.assertEqual(len(plan(False)), 4)
        self.assertEqual(len(ui.audit(self.data)["attention"]), 4)
        with self.assertRaises(ValueError):
            ui.audit(self.data, baseline=old, confirmed=True)
        self.data["renderer"] = "updated"
        self.assertEqual(len(plan()), 4)
        self.data["renderer"] = old["renderer"]
        self.data["colors"]["dark"]["extra"] = "#fff"
        self.assertEqual(len(plan()), 4)
        del self.data["colors"]["dark"]["extra"]
        del old["observations"]["light-busy"]
        self.assertEqual(len(plan()), 4)

    def test_ambiguous_or_unbounded_cases_fail(self):
        for value in (True, -1, 1.5):
            self.data["cases"][0]["width"] = value
            with self.assertRaises(ValueError):
                ui.audit(self.data)
        self.data["cases"][0]["width"] = 360
        self.row["font_px"] = None
        with self.assertRaises(ValueError):
            ui.audit(self.data)
        self.row["font_px"] = 16
        self.data["cases"].append(self.data["cases"][0])
        with self.assertRaises(ValueError):
            ui.audit(self.data)


class Stress(unittest.TestCase):
    def test_late_data_can_exchange_an_identical_looking_target(self):
        data = sample("ui-stress")
        self.assertFalse(ui.stress(data)["attention"])
        row = data["observations"]["late-data"]
        row["same_target"] = False
        self.assertEqual(ui.stress(data)["attention"]["late-data"], ["target-shift"])
        row.update(same_target=True, after_rect=[170, 20, 100, 50])
        self.assertEqual(ui.stress(data)["attention"]["late-data"], ["target-shift"])
        row.update(pointer=[325, 25], before_rect=[300, 20, 100, 50], after_rect=[300, 20, 100, 50])
        self.assertEqual(ui.stress(data)["attention"]["late-data"], ["target-shift"])
        data["observations"]["longest-label"]["overflow_px"] = 50
        self.assertIn("overflow", ui.stress(data)["attention"]["longest-label"])
        data["observations"]["empty"]["hit"] = False
        self.assertIn("unreachable", ui.stress(data)["attention"]["empty"])

    def test_release_threshold_is_scoped_to_exact_gesture(self):
        data = sample("ui-stress")
        data["profiles"].append("gesture")
        for action in ui.GESTURES:
            data["outcomes"][action] = dict(focus="apply", state="closed")
        override = "normal/late/release"
        data["outcomes"][override] = dict(focus="confirm", state="open")
        for key in ui.stress(data, plan=True)["required"]:
            if "/" in key:
                data["observations"][key] = dict(width=320, visible=True, hit=True, overflow_px=0,
                    focus="apply", state="closed", before_px=40, after_px=40, frames_ms=[15],
                    reduced_respected=True)
        self.assertEqual(ui.stress(data)["attention"], {override: ["focus", "state"]})
        data["observations"][override].update(data["outcomes"][override])
        self.assertFalse(ui.stress(data)["attention"])
        data["outcomes"]["normal/later/release"] = data["outcomes"].pop(override)
        with self.assertRaises(ValueError):
            ui.stress(data, plan=True)
        data["outcomes"][override] = data["outcomes"].pop("normal/later/release")
        del data["outcomes"]["release"]
        with self.assertRaises(ValueError):
            ui.stress(data)

    def test_interruption_matrix_requires_evidence_in_each_mode(self):
        data = sample("ui-stress")
        data["profiles"].append("gesture")
        for action in ui.GESTURES:
            data["outcomes"][action] = dict(focus="apply", state="closed")
        plan = ui.stress(data, plan=True)
        self.assertEqual(len(plan["required"]), 29)
        self.assertEqual(len(ui.stress(data)["attention"]), 24)
        for key in plan["required"]:
            if "/" in key:
                data["observations"][key] = dict(width=320, visible=True, hit=True, overflow_px=0,
                    focus="apply", state="closed", before_px=40, after_px=40, frames_ms=[15, 16],
                    reduced_respected=True)
        self.assertFalse(ui.stress(data)["attention"])
        key = "reduced/late/recapture"
        data["observations"][key].update(focus="body", state="open", after_px=60, frames_ms=[15, 85],
                                         reduced_respected=False)
        self.assertEqual(set(ui.stress(data)["attention"][key]),
                         {"jump-at-interruption", "reduced-motion", "focus", "state", "frame-over-budget"})
        data["observations"][key]["frames_ms"] = []
        with self.assertRaises(ValueError):
            ui.stress(data)


class RoutedChecks(unittest.TestCase):
    def cli(self, *args, code=0, root=HOME):
        proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(HOME / "scripts/loomix.py"),
                               "--root", str(root), *args], cwd=root, capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, code, (proc.stdout[:200], proc.stderr[:200]))
        self.assertNotIn(b"do-not-print", proc.stderr + proc.stdout)
        return json.loads(proc.stdout) if code != 2 else None

    def test_routing_is_explicit_and_composable(self):
        for intent, tool in (("paid-ads", "ads"), ("voice", "voice"), ("outreach", "outreach"),
                             ("ui-stress", "ui-stress"), ("render-audit", "render-audit")):
            result = self.cli("route", intent, "--read")
            self.assertEqual(result["tools"], [])
            self.assertEqual(list(result["guides"]), [tool])
            self.assertEqual(self.cli("route", intent, "--input")["tools"], [tool])
        for intent in ("debug", "change", "proofread", "consult", "ui"):
            r = self.cli("route", intent, "--input")
            self.assertFalse({"ads", "voice", "outreach", "ui-stress", "render-audit"} & set(r["use"] + r["tools"]))
        r = self.cli("route", "ui-stress", "render-audit", "change", "--risk", "permission", "--input")
        self.assertEqual(r["mode"], "FULL")
        self.assertTrue({"engineering", "security", "ui-stress", "render-audit"} <= set(r["use"]))
        self.assertIn("research", self.cli("route", "paid-ads")["escalation"]["skill"])

    def test_examples_and_private_inputs(self):
        for path in ("examples/ui-lab.html", "scripts/ui_probe.js", "examples/render-audit.json",
                     "examples/ui-stress.json", "scripts/ui_review.py"):
            self.assertIn(path, agents.FILES)
        self.cli("render-audit", "--input", "examples/render-audit.json", "--system", "examples/system.json")
        self.cli("ui-stress", "--input", "examples/ui-stress.json")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            data = sample("ui-stress")
            del data["observations"]["unbroken"]
            path = root / "data.json"
            path.write_bytes(json.dumps(data).encode())
            self.assertTrue(self.cli("ui-stress", "--input", path.name, root=root, code=1)["attention"])
            for text in ('{"do-not-print":1,"do-not-print":2}', '{"do-not-print":NaN}', 'X' * (1024**2 + 1)):
                path.write_bytes(text.encode())
                for tool in ("ui-stress", "render-audit"):
                    self.cli(tool, "--input", path.name, root=root, code=2)
                    self.cli(tool, "--input", "../do-not-print.json", root=root, code=2)
            path.write_bytes(json.dumps(sample("render-audit")).encode())
            invalid = root / "empty.json"
            invalid.write_bytes(b"null")
            self.cli("render-audit", "--input", path.name, "--system", invalid.name, root=root, code=2)
            self.assertEqual(set(root.iterdir()), {path, invalid})
