"""Independent Python sources and intentional architecture regressions."""

import copy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME / "scripts"))

import architecture
import flow
import workspace as ws


class Architecture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.name = "rules.json"
        self.data = json.loads((HOME / "examples/architecture.json").read_bytes())
        self.data.update(source="src", layers={
            "ui": dict(modules=["ui"], allows=["domain"], external=[]),
            "domain": dict(modules=["shop", "shop.cart", "shop.price"], allows=[], external=["decimal"]),
            "adapter": dict(modules=["storage"], allows=["domain"], external=["sqlite3"]),
        }, requires=[["ui", "shop.cart"], ["shop.cart", "shop.price"], ["storage", "sqlite3"]])
        self.write("src/ui.py", "from shop import cart as screen\n")
        self.write("src/shop/__init__.py", "")
        self.write("src/shop/cart.py", "from .price import total\n")
        self.write("src/shop/price.py", "from decimal import Decimal\ntotal = Decimal('1.00')\n")
        self.write("src/storage.py", "import sqlite3\nimport shop.cart\n")

    def write(self, name, body):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body.encode() if isinstance(body, str) else body)

    def check(self):
        self.write(self.name, json.dumps(self.data))
        return architecture.check(self.root, self.name)

    def codes(self):
        result = self.check()
        self.assertTrue(result["attention"])
        return {row["code"] for row in result["issues"]}

    def cli(self, root, name, status):
        run = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", str(HOME / "scripts/loomix.py"),
             "--root", str(root), "architecture", "--input", name],
            capture_output=True, timeout=15)
        self.assertEqual(run.returncode, status, run.stderr)
        self.assertNotIn(b"PRIVATE", run.stderr + run.stdout)
        if status != 2:
            return json.loads(run.stdout)

    def test_typographic_spaces_in_a_decision(self):
        self.data["decision"]["rationale"] = "Une seule règle\u00a0: simple"
        self.assertFalse(self.check()["attention"])
        for bad in ("a\u2067b", "a\u2028b", "\u200c"):
            self.data["decision"]["rationale"] = bad
            with self.subTest(bad=ascii(bad)), self.assertRaises(ValueError):
                self.check()

    def test_example_cli_and_safe_output(self):
        example = self.cli(HOME, "examples/architecture.json", 0)
        self.assertFalse(example["attention"])
        self.assertEqual(example["counts"]["dependencies"], 6)
        self.write("src/shop/price.py", "raise RuntimeError('PRIVATE')\nimport sqlite3\n")
        self.data["decision"]["rationale"] = "PRIVATE"
        report = self.check()
        self.assertEqual(self.cli(self.root, self.name, 1), report)
        self.assertEqual(report["issues"], [dict(code="external", source="shop.price", target="sqlite3")])
        self.write(self.name, '{"schema":1,"schema":2,"PRIVATE":true}')
        self.cli(self.root, self.name, 2)

    def test_read_only_and_deterministic_digest(self):
        marker = str(self.root / "executed")
        self.write("src/ui.py", f"from shop import cart\nopen({marker!r}, 'w').close()\n")
        before = self.check()
        self.assertFalse(before["attention"])
        self.assertEqual(before["counts"], dict(modules=5, layers=3, dependencies=7, required=3, issues=0))
        self.assertEqual(before, self.check())
        self.assertFalse((self.root / "executed").exists())
        self.write("src/ui.py", "import shop.cart as cart\n")
        changed = self.check()
        self.assertFalse(changed["attention"])
        self.assertNotEqual(before["digest"], changed["digest"])
        self.data["decision"]["rollback"] = "Restore the last reviewed client."
        self.assertNotEqual(changed["digest"], self.check()["digest"])

    def test_real_cycle_and_unrelated_layer_cycle(self):
        self.write("src/shop/price.py", "from . import cart\n")
        issues = self.check()["issues"]
        self.assertEqual(issues, [dict(code="module-cycle", source="shop.cart",
                                      target="shop.cart -> shop.price -> shop.cart")])
        self.write("src/shop/price.py", "import storage\n")
        self.assertEqual(self.codes(), {"module-cycle", "boundary", "layer-cycle"})
        self.data["layers"]["domain"]["allows"].append("adapter")
        self.write("src/storage.py", "import sqlite3\nimport shop\n")
        self.assertEqual(self.codes(), {"layer-cycle"})

    def test_disconnected_cycle_and_long_graph(self):
        g = {str(i): {str(i + 1)} for i in range(1600)}
        g["1600"] = set()
        self.assertEqual(architecture._cycle(g), [])
        g.update(x={"y"}, y={"z"}, z={"x"})
        self.assertEqual(architecture._cycle(g), ["x", "y", "z", "x"])
        self.write("src/shop/price.py", "import shop.price\n")
        self.assertEqual(self.codes(), {"module-cycle"})

    def test_package_initializer_and_deep_relative_import(self):
        self.data["layers"]["domain"]["modules"].remove("shop")
        self.data["layers"]["adapter"]["modules"].append("shop")
        issues = self.check()["issues"]
        self.assertIn(dict(code="boundary", source="ui", target="shop"), issues)
        self.write("src/shop/sub/detail.py", "from .. import cart\n")
        self.data["layers"]["domain"]["modules"].append("shop.sub.detail")
        self.data["requires"].append(["shop.sub.detail", "shop.cart"])
        self.assertEqual(self.codes(), {"boundary"})
        self.write("src/shop/sub/detail.py", "from ... import cart\n")
        self.assertEqual(self.codes(), {"boundary", "relative-outside-root", "missing-edge"})

    def test_absence_drift_and_unresolved_imports(self):
        self.write("src/unknown.py", "import storage\n")
        self.assertEqual(self.codes(), {"unassigned-module"})
        (self.root / "src/shop/price.py").unlink()
        self.assertEqual(self.codes(), {"unassigned-module", "missing-module", "unresolved", "missing-edge"})
        self.data["source"] = "missing"
        self.assertEqual(self.codes(), {"missing-module", "missing-edge"})

    def test_static_coverage_limits_are_findings(self):
        for content, reason in [
            ("if False:\n    import shop.absent\n", "unresolved"),
            ("from shop import *\n", "wildcard"),
            ("from importlib import import_module as load\nload('storage')", "dynamic"),
            ("__import__('storage')", "dynamic"),
            ("import importlib as il\nil.import_module('storage')", "dynamic"),
            ("def PRIVATE(", "unparsed"),
            ("# coding: utf-7\npass", "unparsed"),
            (b"\xffPRIVATE", "unparsed"),
        ]:
            with self.subTest(reason=reason, content=content), redirect_stderr(io.StringIO()) as err:
                self.write("src/shop/price.py", content)
                self.assertIn(reason, self.codes())
                self.assertNotIn("PRIVATE", err.getvalue() + json.dumps(self.check()))

    def test_missing_edge_is_independent_of_boundary(self):
        self.write("src/ui.py", "import shop.price")
        self.assertEqual(self.codes(), {"missing-edge"})
        self.write("src/ui.py", "import shop.cart\nimport storage")
        self.assertEqual(self.codes(), {"boundary"})

    def test_decision_rule_shape_scope_and_collisions(self):
        for keys, replacement in [
            (["schema"], True), (["decision", "chosen"], "absent"), (["decision", "constraints"], []),
            (["decision", "options"], {"local-browser": "Only one"}),
            (["decision", "rollback"], ""), (["source"], "../other"), (["source"], ".loom/local"),
            (["layers", "ui", "modules"], ["shop"]), (["layers", "ui", "allows"], ["ghost"]),
            (["layers", "ui", "external"], ["shop"]), (["requires"], [["ui", "storage"]]),
            (["requires"], [["ui", "shop.cart"]] * 2),
        ]:
            bad = copy.deepcopy(self.data)
            owner = bad if len(keys) == 1 else bad[keys[0]]
            if len(keys) == 3:
                owner = owner[keys[1]]
            owner[keys[-1]] = replacement
            self.write(self.name, json.dumps(bad))
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                architecture.check(self.root, self.name)
        self.write("src/shop.py", "pass")
        with self.assertRaises(ValueError):
            self.check()

    def test_hidden_paths_and_links(self):
        for path in ("../rules.json", ".git/rules.json", ".loom/local/rules.json", "bad\\path.json"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                architecture.check(self.root, path)
        try:
            os.link(self.root / "src/ui.py", self.root / "src/alias.py")
        except OSError:
            self.skipTest("Local volume lacks hard links")
        with self.assertRaises(ValueError):
            self.check()

    def test_project_gate_and_e1_rule_drift(self):
        self.write("tests/test_rules.py", (
            "from pathlib import Path\nimport unittest\n"
            "class Rules(unittest.TestCase):\n"
            "    def test_ui_keeps_storage_separate(self):\n"
            "        ui = Path(__file__).parents[1] / 'src' / 'ui.py'\n"
            "        self.assertNotIn('import storage', ui.read_text(encoding='utf8'))\n"))
        ws.init(self.root, [], "Check boundaries", "standard")
        cfg = ws.config(self.root)
        cfg["engineering"] = {"architecture": ".loom/architecture.json"}
        ws.save(self.root, ws.CONFIG, cfg)
        self.assertIn("engineering/architecture/missing", ws.plan(self.root)[0]["missing"])
        self.name = ".loom/architecture.json"
        self.assertFalse(self.check()["attention"])
        plan = ws.plan(self.root)[0]
        self.assertEqual(plan["engineering"]["checks"], {"architecture": "passed"})
        task = dict(id="T1", owner="alex", mode="FULL", risks=["shared"], recipient=False,
                    design=False, two_pass=False, presentation=[], decisions={}, packages=[],
                    plans=[], technical={}, phases={},
                    requirements=[dict(id="C", source="AGENTS.md", text="Boundary",
                                       expect="No imports", check="unit")])
        original = flow.facts(self.root, task, ws.inventory(self.root), cfg)[0]
        self.write("src/ui.py", "import storage\nimport shop.cart")
        replanned = ws.plan(self.root)[0]
        self.assertIn("engineering/architecture/findings", replanned["missing"])
        self.assertNotEqual(plan["candidate"], replanned["candidate"])
        self.data["layers"]["ui"]["allows"].append("adapter")
        self.assertFalse(self.check()["attention"])
        self.assertNotEqual(original, flow.facts(self.root, task, ws.inventory(self.root), cfg)[0])
