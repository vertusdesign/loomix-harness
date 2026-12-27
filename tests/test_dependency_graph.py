"""Contract and negative controls for the native dependency model."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import dependency_graph as dg


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.baseline = json.loads((ROOT / "examples/dependencies.json").read_bytes())
        self.pin = dg.fingerprint(self.baseline)
        self.graph = deepcopy(self.baseline)
        self.nodes = self.graph["nodes"]
        self.units = self.graph["units"]

    def plan(self):
        return dg.analyze(self.graph, self.baseline, self.pin)

    def test_no_permission_without_stable_pin_and_previous(self):
        before = self.plan()
        self.assertFalse(before["full"])
        self.assertFalse(before["units"]["telegram"]["reasons"])
        self.assertIn("mandatory fresh", before["units"]["bundle"]["reasons"])
        self.assertTrue(dg.analyze(self.graph, None, self.pin)["full"])
        self.assertTrue(dg.analyze(self.graph, self.baseline, "")["full"])
        self.graph["full_on"].clear()
        self.assertTrue(self.plan()["full"])

    def test_observed_and_static_edges_cannot_be_substituted_for_review(self):
        self.nodes["transmit"]["observed"].append("delivery")
        row = self.plan()["units"]["telegram"]
        self.assertIn("AGENTS.md#permission", row["closure"])
        self.assertTrue(row["unknown"])
        self.assertEqual(self.pin, dg.fingerprint(self.graph))
        self.nodes["transmit"]["static"].append("delivery")
        self.assertIn("unverified map or inventory", self.plan()["full"])

    def test_hiding_a_removed_dependency_or_creating_a_combined_one(self):
        self.nodes["transmit"]["depends"] = []
        self.nodes["transmit"]["static"] = []
        self.nodes["transmit"]["observed"] = []
        self.nodes["transmit"]["history"] = []
        self.nodes["format"]["digest"] = "d" * 64
        plan = self.plan()
        self.assertTrue(plan["full"])
        self.assertIn("message-test", plan["indirect"])
        self.assertIn("transmit", plan["units"]["telegram"]["reasons"][0])
        # Even a caller that switched the pin must compare the old topology.
        self.assertTrue(dg.analyze(self.graph, self.baseline, dg.fingerprint(self.graph))["full"])
        self.nodes["transmit"]["depends"].append("delivery")
        self.assertIn("AGENTS.md#permission", self.plan()["units"]["telegram"]["closure"])

    def test_transitive_hidden_edge_cycles_and_separate_branch(self):
        old = self.plan()
        self.nodes["format"]["digest"] = "a" * 64
        report = self.plan()
        self.assertFalse(report["full"])
        self.assertIn("message-test", report["indirect"])
        self.assertIn("telegram -> message-test -> transmit -> format",
                      report["units"]["telegram"]["reasons"][0])
        self.assertEqual(old["units"]["deploy"], report["units"]["deploy"])
        self.assertNotEqual(old["units"]["mutation-range"]["key"], report["units"]["mutation-range"]["key"])
        self.nodes["format"]["depends"] = ["transmit"]
        self.assertEqual(len(self.plan()["units"]["telegram"]["closure"]), 3)

    def test_malformed_maps_are_refused(self):
        modifications = [
            ("nodes", "format", "depends", ["missing"]),
            ("nodes", "transmit", "digest", "invalid"),
            ("nodes", "format", "unknown", [False]),
            ("nodes", "format", "kind", []),
            ("nodes", "format", "unreviewed", True),
            ("units", "telegram", "fresh", 1),
            ("units", "telegram", "isolated", "yes"),
            ("units", "telegram", "tests", ["same", "same"]),
            ("units", "telegram", "tests", []),
            ("units", "mutation-range", "mutation", {}),
            ("units", "mutation-range", "mutation", dict(self.units["mutation-range"]["mutation"], detector="format")),
        ]
        for section, name, key, value in modifications:
            invalid = deepcopy(self.graph)
            invalid[section][name][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                dg.analyze(invalid, self.baseline, self.pin)

    def test_earlier_unresolved_inputs_cannot_supply_proofs(self):
        before = self.plan()
        self.baseline["unknown"] = ["global side effects"]
        self.assertIn("unconfirmed baseline dependencies", self.plan()["full"])
        self.assertNotEqual(before["units"]["telegram"]["key"],
                            dg.analyze(self.baseline, self.graph, self.pin)["units"]["telegram"]["key"])
        del self.baseline["unknown"]
        self.baseline["nodes"]["transmit"]["unknown"] = ["untraced files"]
        found = self.plan()
        self.assertTrue(found["units"]["telegram"]["unknown"])
        self.assertTrue(found["units"]["mutation-range"]["unknown"])
        self.assertFalse(found["units"]["deploy"]["unknown"])
        self.graph["unknown"] = ["new subprocess"]
        self.assertTrue(self.plan()["full"])

    def test_targeted_permissions_but_no_free_form_agents_edit(self):
        marker = "<!-- loomix-deployment scope=catalog.plugin.install allowed=true -->"
        self.nodes.update(dg.deployment("AGENTS.md", "# Operations\n" + marker + "\n"))
        decision = self.plan()
        self.assertFalse(decision["full"])
        self.assertTrue(decision["units"]["deploy"]["reasons"])
        self.assertFalse(decision["units"]["telegram"]["reasons"])
        self.assertEqual(decision["changed"], ["AGENTS.md#permission"])
        self.nodes.update(dg.deployment("AGENTS.md", "# Other rules\n" + marker + "\n"))
        self.assertTrue(self.plan()["full"])
        for text in ("allow true", marker + "\n" + marker, marker.replace("true", "yes"), "x\0\n" + marker):
            with self.subTest(text=text), self.assertRaises(ValueError):
                dg.deployment("AGENTS.md", text)
        self.nodes.update(dg.deployment("AGENTS.md", "# Operations\n" + marker + "\n"))
        self.nodes["AGENTS.md#permission"]["digest"] = "d" * 64
        self.assertTrue(self.plan()["full"])

    def test_document_roles_and_critical_project_overrides(self):
        for role in dg.ROLES:
            for path in ("docs/operator.md", "tools/AGENTS.md"):
                with self.subTest(path=path, role=role):
                    graph = deepcopy(self.graph)
                    graph["nodes"]["format"] = dict(kind="document", role=role, path=path,
                                                     depends=[], digest="a" * 64)
                    previous = deepcopy(graph)
                    graph["nodes"]["format"]["digest"] = "b" * 64
                    decision = dg.analyze(graph, previous, dg.fingerprint(previous))
                    self.assertTrue(decision["units"]["telegram"]["reasons"])
                    force = role in {"admission", "security", "architecture", "deployment", "unclassified"}
                    self.assertEqual(bool(decision["full"]), force or path.endswith("AGENTS.md"))

    def test_required_cold_probes_and_scoped_changes(self):
        for kind in ("discovery", "shared", "tool", "operator", "policy", "migration", "schema", "test",
                     "directory", "absence", "library", "environment"):
            with self.subTest(kind=kind):
                before = deepcopy(self.graph)
                before["nodes"]["format"]["kind"] = kind
                now = deepcopy(before)
                now["nodes"]["format"]["digest"] = "c" * 64
                row = dg.analyze(now, before, dg.fingerprint(before))
                self.assertEqual(bool(row["full"]), kind in dg.COLD | {"migration"})
                self.assertTrue(row["units"]["telegram"]["reasons"])
                self.assertTrue(row["units"]["mutation-range"]["reasons"])
                self.assertFalse(row["units"]["deploy"]["reasons"])

    def test_unreviewed_or_unreachable_check_cannot_inherit(self):
        self.units["telegram"]["depends"] = ["format"]
        rows = dg.analyze(self.graph, self.graph, dg.fingerprint(self.graph))["units"]
        self.assertIn("no declared test content", rows["telegram"]["unknown"])
        self.nodes["orphan"] = deepcopy(self.nodes["format"])
        previous = deepcopy(self.graph)
        self.nodes["orphan"]["digest"] = "4" * 64
        self.assertIn("unmapped change or uncertainty",
                      dg.analyze(self.graph, previous, dg.fingerprint(self.graph))["full"])

    def test_create_and_delete_are_real_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            (root / "plugins").mkdir()
            optional = root / "plugins" / "patch.py"
            self.nodes["transmit"]["depends"].extend(["flag", "files"])

            def current():
                self.nodes["flag"] = dg.path_input(root, "plugins/patch.py", "absence")
                self.nodes["files"] = dg.path_input(root, "plugins", "directory")
                return deepcopy(self.graph)

            absent = current()
            pin = dg.fingerprint(absent)
            optional.write_bytes(b"a")
            present = current()
            for before, after in ((absent, present), (present, absent)):
                plan = dg.analyze(after, before, pin)
                self.assertFalse(plan["full"])
                self.assertEqual(plan["changed"], ["files", "flag"])
                self.assertTrue(plan["units"]["telegram"]["reasons"])
                self.assertFalse(plan["units"]["deploy"]["reasons"])
            optional.write_bytes(b"b")
            self.assertEqual(dg.analyze(current(), present, pin)["changed"], ["flag"])
            optional.unlink()
            self.assertEqual(current(), absent)
            (root / "AGENTS.md").write_bytes(b"permission change")
            self.assertEqual(dg.path_input(root, "AGENTS.md")["role"], "admission")
            for name in ("plugins/patch.py", "../other", "C:/tmp", "nul", "folder/../../secret"):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    dg.path_input(root, name)

    def test_every_part_of_a_mutation_and_its_detector_is_bound(self):
        initial = self.plan()["units"]["mutation-range"]
        for name in ("boundary", "format", "replace", "message-test", "range", "transmit"):
            with self.subTest(name=name):
                graph = deepcopy(self.graph)
                graph["nodes"][name]["digest"] = "a" * 64
                report = dg.analyze(graph, self.graph, self.pin)
                affected = report["units"]["mutation-range"]
                self.assertTrue(affected["reasons"])
                self.assertNotEqual(affected["key"], initial["key"])
                self.assertEqual(bool(report["full"]), name == "replace")
        self.units["telegram"]["tests"].append("new.case")
        self.assertTrue(self.plan()["full"])
        next_pin = dg.fingerprint(self.graph)
        self.units["telegram"]["tests"].reverse()
        self.assertNotEqual(dg.fingerprint(self.graph), next_pin)

    def test_static_analysis_records_conditional_imports_and_limitations(self):
        source = """
if enabled:
    from known import branch
    import plugin
from importlib import import_module as load
load(variable)
import subprocess
subprocess.run(["not-executed"])
list(root.iterdir())
"""
        result = dg.python_edges(source, {"known": "root", "known.branch": "branch", "plugin": "conditional"})
        self.assertEqual(result["static"], ["branch", "conditional", "root"])
        self.assertEqual(set(result["unknown"]),
                         {"dynamic access", "implicit input", "child process", "unresolved import"})
        self.assertTrue(dg.python_edges("def broken(", {})["unknown"])
        self.assertTrue(dg.python_edges("from .plugin import x", {})["unknown"])

    def test_dense_expansion_is_bounded(self):
        labels = [str(i) + "." * 230 for i in range(256)]
        self.nodes["transmit"]["unknown"] = labels
        self.graph["units"] = {str(i): self.units["telegram"] for i in range(600)}
        with self.assertRaisesRegex(ValueError, "Oversized"):
            dg.analyze(self.graph, None, dg.fingerprint(self.graph))
