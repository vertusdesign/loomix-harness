"""The Harbor example and counterexamples for the offline design impact report."""

import argparse
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME / "scripts"))
import impact


class ImpactTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in ("impact.json", "impact-code.json", "system.json"):
            (self.root / name).write_bytes((HOME / "examples" / name).read_bytes())
        self.data = json.loads((self.root / "impact.json").read_bytes())
        self.parser = argparse.ArgumentParser()
        impact.register(self.parser.add_subparsers(dest="command"))

    def run_cli(self, *args, path="impact.json"):
        flags = self.parser.parse_args(["impact", "--input", path, *args])
        return impact.command(self.root, flags)

    def report(self, *args):
        (self.root / "impact.json").write_text(json.dumps(self.data), encoding="utf8")
        return self.run_cli(*args)

    def test_example_paths_and_distinct_work(self):
        before = {f.name: f.read_bytes() for f in self.root.iterdir()}
        out = self.run_cli("--system", "system.json", "--change", "blue-600", "--check")
        self.assertFalse(out["attention"])
        self.assertFalse(out["incomplete"])
        self.assertFalse(out["drift"])
        self.assertEqual(out["system"]["tokens_checked"], 1)
        self.assertEqual(out["impact"]["via"], {
            "blue-600": None, "light.accent": "blue-600", "save-draft": "light.accent",
            "save-primary": "save-draft", "save-legacy": "save-draft",
            "revision-list": "save-primary"
        })
        self.assertEqual(out["impact"]["screens"], {
            "editor": "save-primary", "history": "revision-list", "review": "save-legacy"
        })
        self.assertEqual(out["impact"]["by_consumer"], {"studio": 3, "writer": 1})
        self.assertEqual(out["impact"]["by_platform"], {"Android": 1, "Web": 3})
        self.assertEqual(len(out["impact"]["placements"]), 4)
        self.assertEqual(out["adoption"]["save-draft"], {"screens": 3, "placements": 4})
        self.assertEqual(out["retiring"], {"save-legacy": "save-primary"})
        self.assertEqual(out["migration"]["placements"], [
            {"screen": "review", "consumer": "studio", "platform": "Web"}
        ])
        self.assertEqual(out["impact"]["nodes"]["component"], ["revision-list", "save-draft"])
        self.assertEqual(out["impact"]["placement_count"], 4)
        self.assertEqual(out["migration"]["placement_count"], 1)
        self.assertNotIn("#3848C7", json.dumps(out))
        self.assertEqual(before, {f.name: f.read_bytes() for f in self.root.iterdir()})

    def test_typographic_spaces_in_values(self):
        for row in (self.data, *self.data["snapshots"].values()):
            row["catalog"]["save-draft"]["api"] = "Save\u00a0draft"
        self.assertFalse(self.report()["drift"])
        self.data["catalog"]["save-draft"]["api"] = "Save draft"
        self.assertTrue(self.report()["drift"])
        self.data["catalog"]["blue-600"]["value"] = "a\u202eb"
        with self.assertRaises(ValueError):
            self.report()

    def test_api_change_file_overrides_inline_and_gates_only_in_check_mode(self):
        args = ("--snapshot", "code=impact-code.json")
        report = self.run_cli(*args)
        self.assertFalse(report["attention"])
        self.assertTrue(report["drift"])
        self.assertFalse(report["incomplete"])
        self.assertEqual(report["sources"]["code"]["changed"], {"save-draft": ["api"]})
        self.assertEqual(report["impact"]["roots"], ["save-draft"])
        self.assertEqual(len(report["impact"]["placements"]), 4)
        self.assertNotIn("onCommit", json.dumps(report))
        self.assertTrue(self.run_cli(*args, "--check")["attention"])
        # Explicit selection focuses the trace, never suppressing unrelated findings.
        preview = self.run_cli(*args, "--change", "draft-title", "--check")
        self.assertTrue(preview["attention"])
        self.assertEqual(preview["impact"]["roots"], ["draft-title"])
        self.assertEqual(len(preview["impact"]["placements"]), 3)

    def test_missing_stale_and_drift_are_independent(self):
        snapshots = self.data["snapshots"]
        snapshots.pop("design")
        snapshots["documentation"]["revision"] = "older"
        snapshots["documentation"]["catalog"]["light.accent"]["target"] = "light.accent"
        lib = snapshots["library"]
        lib["version"] = "1.0.0"
        lib["catalog"]["other"] = lib["catalog"].pop("draft-title")
        out = self.report("--check")
        self.assertTrue(out["attention"] and out["drift"] and out["incomplete"])
        self.assertEqual(out["sources"]["design"]["evidence"], "missing")
        self.assertEqual(out["sources"]["documentation"]["evidence"], "stale")
        self.assertEqual(out["sources"]["library"]["evidence"], "stale")
        self.assertEqual(out["sources"]["library"]["extra"], ["other"])
        self.assertEqual(out["sources"]["library"]["missing"], ["draft-title"])
        self.assertEqual(out["impact"]["roots"], ["draft-title", "light.accent"])

    def test_missing_file_never_falls_back_and_source_identity_matters(self):
        report = self.run_cli("--snapshot", "code=absent.json", "--check")
        self.assertTrue(report["attention"] and report["incomplete"])
        self.assertFalse(report["drift"])
        self.assertEqual(report["sources"]["code"]["evidence"], "missing")
        for args in (("library=impact-code.json",), ("other=impact-code.json",),
                     ("code=impact-code.json", "code=missing.json"), ("broken",)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.run_cli(*[x for arg in args for x in ("--snapshot", arg)])

    def test_multipath_overlap_and_duplicate_candidates(self):
        catalog = self.data["catalog"]
        catalog["duplicate"] = copy.deepcopy(catalog["save-draft"])
        catalog["revision-list"]["uses"] += ["save-result", "save-legacy"]
        self.data["usage"]["screens"]["history"].append("save-primary")
        out = self.report("--change", "save-draft", "--change", "save-primary")
        self.assertEqual(out["duplicates"], [["duplicate", "save-draft"]])
        self.assertEqual(out["adoption"]["duplicate"]["placements"], 0)
        self.assertEqual(out["adoption"]["save-draft"]["placements"], 4)
        self.assertEqual(len(out["impact"]["placements"]), 4)
        self.assertEqual(len(out["migration"]["placements"]), 2)
        self.assertEqual(out["impact"]["via"]["revision-list"], "save-primary")
        self.assertEqual(out["impact"]["via"]["save-primary"], None)

    def test_missing_partial_and_stale_usage_are_not_zero_adoption(self):
        usage = self.data.pop("usage")
        out = self.report("--check")
        self.assertEqual(out["usage"]["evidence"], "missing")
        self.assertTrue(out["attention"])
        self.assertIsNone(out["adoption"])
        self.data["usage"] = usage
        usage["placements"].pop()
        out = self.report("--check")
        self.assertEqual(out["usage"]["unassigned"], ["search"])
        self.assertTrue(out["attention"])
        usage["revision"] = "previous"
        self.assertEqual(self.report("--check")["usage"]["evidence"], "stale")

    def test_extra_guide_component_cannot_hide_behind_matching_token(self):
        path = self.root / "system.json"
        guide = json.loads(path.read_bytes())
        guide["components"].append(dict(guide["components"][0], id="body", name="Body"))
        path.write_text(json.dumps(guide), encoding="utf8")
        for item in [self.data, *self.data["snapshots"].values()]:
            item["catalog"]["body"] = dict(kind="primitive", value=str(guide["tokens"]["body"]))
        out = self.report("--system", "system.json", "--check")
        self.assertEqual(out["system"]["tokens_checked"], 2)
        self.assertEqual(out["system"]["extra"], ["body"])
        self.assertTrue(out["attention"] and out["drift"])

    def test_guide_palette_and_component_status_and_platform(self):
        path = self.root / "system.json"
        guide = json.loads(path.read_bytes())
        guide["tokens"]["light"]["accent"] = "#3948C7"
        guide["components"][0]["status"] = "trial"
        guide["platforms"][0]["name"] = "Browser"
        path.write_text(json.dumps(guide), encoding="utf8")
        out = self.run_cli("--system", "system.json", "--check")
        self.assertTrue(out["attention"] and out["drift"])
        self.assertEqual(out["system"]["changed"], {
            "light.accent": ["value"], "save-draft": ["status"]
        })
        self.assertEqual(out["system"]["unknown_platforms"], ["Web"])

    def test_deep_graph_and_cycle_outside_selection(self):
        catalog = self.data["catalog"]
        target = "blue-600"
        for i in range(1200):
            key = "alias-" + str(i)
            catalog[key] = {"kind": "alias", "target": target}
            target = key
        self.assertEqual(len(self.report("--change", "blue-600")["impact"]["via"]), 1206)
        catalog["alias-0"]["target"] = target
        with self.assertRaisesRegex(ValueError, "cycle"):
            self.report("--change", "save-draft")

    def test_reject_impossible_graph_and_ambiguous_inventory(self):
        catalog = self.data["catalog"]
        usage = self.data["usage"]
        for record, field, value in (
            (catalog["save-draft"], "uses", ["revision-list"]),
            (catalog["save-draft"], "uses", ["blue-600", "blue-600"]),
            (catalog["save-draft"], "uses", ["absent"]),
            (catalog["save-draft"], "uses", [{}]),
            (catalog["save-draft"], "api", "\ud800"),
            (catalog["save-legacy"], "of", "light.accent"),
            (catalog["save-legacy"], "replacement", "save-legacy"),
            (catalog["light.accent"], "target", "save-draft"),
            (usage["screens"], "editor", ["absent"]),
            (usage["screens"], "editor", ["blue-600"]),
            (usage, "placements", usage["placements"] * 2),
            (self.data, "schema", True),
        ):
            with self.subTest(field=field, value=value):
                old = record[field]
                record[field] = value
                with self.assertRaises(ValueError):
                    self.report()
                record[field] = old
        with self.assertRaises(ValueError):
            self.report("--change", "not-there")

    def test_independent_files_and_order_insensitive_references(self):
        flags = []
        self.data["catalog"]["revision-list"]["uses"].append("save-result")
        for name, snapshot in self.data.pop("snapshots").items():
            snapshot["catalog"]["revision-list"]["uses"].insert(0, "save-result")
            (self.root / (name + ".json")).write_text(json.dumps(snapshot), encoding="utf8")
            flags.extend(["--snapshot", name + "=" + name + ".json"])
        self.data["snapshots"] = {}
        self.assertFalse(self.report("--check", *flags)["attention"])
        self.assertTrue(self.run_cli("--check")["incomplete"])
        self.assertTrue(self.run_cli("--check", "--system", "gone.json", *flags)["incomplete"])

    def test_all_forward_graphs_of_four_controls(self):
        # Each control has a screen. A separate fixed-point oracle expands all six
        # possible forward links without using the product's traversal order.
        keys = list("abcd")
        edges = [(a, b) for a in keys for b in keys if a < b]
        screens = {k: [k] for k in keys}
        placed = [(k, "viewer", "Web") for k in keys]
        for mask in range(1 << len(edges)):
            links = [edge for i, edge in enumerate(edges) if mask & (1 << i)]
            catalog = {key: {"kind": "component", "uses": [a for a, b in links if b == key]}
                       for key in keys}
            order, downstream = impact._graph(catalog)
            adopted = impact._adoption(catalog, order, downstream, screens, placed)
            for start in keys:
                with self.subTest(links=links, start=start):
                    expected = {start}
                    for _ in range(len(keys) - 1):
                        expected |= {b for a, b in links if a in expected}
                    trace = impact._trace([start], catalog, downstream, screens, placed)
                    self.assertEqual(set(trace["screens"]), expected)
                    self.assertEqual(trace["placement_count"], len(expected))
                    self.assertEqual(adopted[start]["placements"], len(expected))

    def test_stale_metadata_and_extra_entries_can_fail_without_trace_roots(self):
        self.data["snapshots"]["design"]["revision"] = "before"
        out = self.report("--check")
        self.assertTrue(out["attention"] and out["incomplete"])
        self.assertFalse(out["drift"])
        self.data["snapshots"]["design"]["revision"] = self.data["revision"]
        self.data["snapshots"]["design"]["catalog"]["unknown"] = dict(kind="primitive", value="8")
        out = self.report("--check")
        self.assertTrue(out["attention"] and out["drift"])
        self.assertFalse(out["incomplete"])
        self.assertEqual(out["impact"]["roots"], [])

    def test_stale_export_must_still_be_well_formed(self):
        self.data["snapshots"]["code"].update(version="1.0.0", revision=None)
        with self.assertRaises(ValueError):
            self.report()

    def test_bad_data_and_unsafe_paths(self):
        for path in ("../outside.json", "a\\b.json", ".env.json", "nul.json", "file.txt"):
            for args in ({"path": path}, {}):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    if args:
                        self.run_cli(**args)
                    else:
                        self.run_cli("--snapshot", "code=" + path)
        for raw in (b'{"x":1,"x":2}', b'{"x":NaN}', b"[" * 2000, b"\xff",
                    b" " * (1024 * 1024 + 1)):
            (self.root / "bad.json").write_bytes(raw)
            for args in (["--snapshot", "code=bad.json"], ["--system", "bad.json"]):
                with self.assertRaises(ValueError):
                    self.run_cli(*args)


if __name__ == "__main__":
    unittest.main()
