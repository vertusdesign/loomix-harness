"""Mutate the measured draft example independently of the design adapter."""

import copy
import importlib.util
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("loom_design", ROOT / "scripts/design.py")
design = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(design)
DEMO = ROOT / "examples/workshop"


class DesignTests(unittest.TestCase):
    def setUp(self):
        self.spec = {"platform": "web", "widths": [360, 1280]}
        self.files = {}
        for name in ("catalog", "storyboard", "observations"):
            path = "ui/" + name + ".json"
            self.spec[name] = path
            self.files[path] = json.loads((DEMO / path).read_text(encoding="utf-8"))
        self.catalog, self.board, self.observed = self.files.values()
        self.rows = self.observed["samples"]
        self.screen = self.board[0]
        self.ready = self.rows[0]
        self.save = self.ready["keys"][0]

    def run_audit(self):
        return design.audit(self.spec, lambda p: json.dumps(self.files[p]))

    def reject(self, obj, key, *values):
        original = obj[key]
        for bad in values:
            with self.subTest(field=key, bad=bad), self.assertRaises(ValueError):
                obj[key] = bad
                self.run_audit()
        obj[key] = original

    def test_real_demo_and_stable_index(self):
        spec = copy.deepcopy(self.spec)
        result = self.run_audit()
        self.assertEqual(self.spec, spec)
        self.assertEqual(result["source"], "browser")
        self.assertEqual((result["screens"], result["states"], result["observations"]), (1, 3, 6))
        self.assertEqual(result["widths"], [360, 1280])
        self.assertEqual([f["state"] for f in result["storyboard"]], ["error", "ready", "success"])
        self.assertEqual(result["storyboard"][0]["keys"][0], {
            "id": "retry", "role": "button", "to": "success",
            "slot": "footer", "block": "actions", "primitive": "primary", "token": "action",
        })
        self.assertEqual(sum(len(r["keys"]) for r in self.rows), 10)
        # Demo really stacks its buttons on the small screen and aligns them on the large one.
        for row in self.rows:
            if len(row["keys"]) == 2:
                a, b = [key["rect"] for key in row["keys"]]
                if row["width"] == 360:
                    self.assertGreaterEqual(b[1], a[1] + a[3])
                else:
                    self.assertGreaterEqual(b[0], a[0] + a[2])
        self.rows.reverse()
        self.spec["widths"].reverse()
        self.assertEqual(result, self.run_audit())

    def test_separate_screens_and_per_screen_coverage(self):
        self.board.append(dict(self.screen, id="second"))
        with self.assertRaisesRegex(ValueError, "Missing second"):
            self.run_audit()
        self.rows.extend([dict(row, screen="second") for row in self.rows])
        self.assertEqual(self.run_audit()["states"], 6)
        self.board[1]["id"] = "draft"
        with self.assertRaisesRegex(ValueError, "Duplicate screen"):
            self.run_audit()

    def test_explicit_sources(self):
        self.reject(self.observed, "source", "approved", "declared", "", "native", [])
        self.observed["source"] = "fixture"
        self.assertEqual(self.run_audit()["source"], "fixture")
        self.spec["platform"] = self.observed["source"] = "native"
        self.assertEqual(self.run_audit()["source"], "native")
        self.reject(self.observed, "source", "browser")
        self.reject(self.spec, "platform", "other")

    def test_strict_files(self):
        for file in self.files:
            for text in ("", None, "!!python/object", '{"x":2,"x":4}', "[" * 4000):
                with self.subTest(file=file), self.assertRaises(ValueError):
                    design.audit(self.spec, lambda p: text if p == file else json.dumps(self.files[p]))
        del self.files[self.spec["observations"]]
        with self.assertRaises(ValueError):
            self.run_audit()

    def test_scope_and_vocabulary(self):
        self.reject(self.catalog, "tokens", [], ["action"], ["action", "action", "surface"])
        self.reject(self.catalog, "templates", {"sheet": {"footer": ["hero"]}})
        self.reject(self.catalog, "blocks", {"actions": ["unknown"]}, {"actions": ["primary"]})
        self.reject(self.screen, "template", "page")
        self.reject(self.screen, "job", "", " ", "job\n")
        self.reject(self.screen, "slots", {}, {"aside": []})
        slot = self.screen["slots"]["footer"]
        self.reject(slot[0], "block", "hero")
        self.reject(slot[0]["controls"]["retry"], "primitive", "custom")
        slot.append(slot[0])
        with self.assertRaisesRegex(ValueError, "Duplicate control"):
            self.run_audit()

    def test_exit_and_recovery_are_graph_properties(self):
        self.reject(self.screen, "omitted", {}, {"loading": "", "empty": "static"})
        states = self.screen["states"]
        self.reject(states, "ready", [], [["missing", "error"]], [["save", "missing"]],
                    [["save", "error"], ["save", "exit"]])
        states["success"][0][1] = "success"
        with self.assertRaisesRegex(ValueError, "trapped"):
            self.run_audit()
        states["success"][0][1] = "exit"
        states["error"][0][1] = "error"
        with self.assertRaisesRegex(ValueError, "no recovery"):
            self.run_audit()

    def test_widths_and_missing_cells(self):
        self.reject(self.spec, "widths", [], [360], [360, 360], [800, 1280], [360, 400],
                    [True, 1280], [360.0, 1280], [360, 768, 1280])
        self.reject(self.ready, "width", True, 480, 360.0)
        self.reject(self.ready, "state", "missing")
        self.reject(self.ready, "screen", "unknown")
        self.reject(self.observed, "samples", self.rows[:-1], self.rows + self.rows[:1])

    def test_relabelled_narrow_capture_is_not_a_wide_measurement(self):
        self.rows[3] = dict(self.ready, width=1280)
        with self.assertRaisesRegex(ValueError, "usable width"):
            self.run_audit()

    def test_keyboard_geometry_and_accessibility(self):
        self.reject(self.ready, "keys", self.ready["keys"][::-1], [self.save])
        self.reject(self.ready, "content", 361, 359, -1, True)
        self.reject(self.ready, "viewport", 361, None)
        self.reject(self.ready, "height", 100, False)
        self.reject(self.save, "focusVisible", False, 1, "true")
        self.reject(self.save, "hit", False, 1)
        self.reject(self.save, "to", "success", "exit")
        self.reject(self.save, "name", "", "Повторити")
        self.reject(self.save, "role", "link")
        self.reject(self.save, "primitive", "secondary")
        self.reject(self.save, "rect", [0, 0, 0, 1], [-1, 0, 5, 5], [359, 0, 2, 1],
                    [0, 719, 1, 2], [], [True, 0, 1, 1], [0, 0, float("nan"), 1])
        self.save["rect"] = [359, 719, 1, 1]
        self.run_audit()


if __name__ == "__main__":
    unittest.main()
