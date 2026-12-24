"""Synthetic screen examples. No YAML dependency in core tests."""

from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location(
    "loom_yamleer", Path(__file__).resolve().parents[1] / "scripts/yamleer.py"
)
yamleer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(yamleer)


class YamleerTests(unittest.TestCase):
    def setUp(self):
        self.spec = {"catalog": "v", "screens": {"two": "b", "one": "a"}}
        self.catalog = {
            "templates": {"base": {"main": ["panel"]}},
            "blocks": {"panel": {"slots": {"body": ["entry"]}},
                       "entry": {"fields": {"control": ["press"]}}, "unrelated": {}},
            "primitives": ["press", "tick"],
        }
        self.control = {"primitive": "press", "label": "PRIVATE"}
        self.item = {"block": "entry", "control": self.control, "href": "/screens/two.html"}
        self.panel = {"block": "panel", "title": "PRIVATE", "slots": {"body": [self.item]}}
        self.first = {"template": "base", "slots": {"main": self.panel}}
        self.second = {"template": "base", "slots": {"main": [
            {"block": "panel", "slots": {"body": []}}
        ]}}
        self.files = {"a": self.first, "b": self.second, "v": self.catalog}

    def audit(self):
        return yamleer.audit(self.spec, lambda key: json.dumps(self.files[key]))

    def reject(self, obj, key, *invalid):
        original = obj[key]
        for value in invalid:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                obj[key] = value
                self.audit()
        obj[key] = original

    def test_nested_fields_slots_links_and_privacy(self):
        before = deepcopy(self.files)
        result = self.audit()
        self.assertEqual(self.files, before)
        self.assertEqual([result[k] for k in ("screens", "blocks", "primitives", "links")],
                         [2, 3, 1, 1])
        self.assertNotIn("PRIVATE", json.dumps(result))
        first, second = result["storyboard"]
        self.assertEqual(first["id"], "one")
        self.assertEqual(second["id"], "two")
        self.assertEqual(first["links"], ["two"])
        self.assertEqual(first["blocks"][1], {"path": "main[0].body[0]", "block": "entry",
                                              "fields": {"control": "press"}})
        self.spec["screens"] = {"one": "a", "two": "b"}
        self.assertEqual(self.audit(), result)

    def test_unknown_or_misplaced_content(self):
        self.reject(self.first, "template", "unknown", [])
        self.reject(self.first, "slots", {}, {"aside": self.panel}, {"main": []})
        self.reject(self.panel, "slots", {"other": []}, {"body": {}}, [])
        self.reject(self.item, "block", "unrelated", "unknown")
        self.reject(self.control, "primitive", "tick", "unknown")
        self.reject(self.item, "control", "press", {"block": "entry"})
        self.reject(self.catalog, "primitives", ["tick"], ["press", "press"])
        self.reject(self.catalog, "templates", {"base": {"main": ["missing"]}})
        self.item["other"] = {"primitive": "press"}
        with self.assertRaises(ValueError):
            self.audit()

    def test_links_also_inside_primitives(self):
        self.reject(self.item, "href", "/screens/gone.html", "/screens/../two.html",
                    "https://example.invalid/", "/screens/two.html?a=b", None)
        self.control["href"] = "/screens/one.html"
        self.assertEqual(self.audit()["links"], 2)
        self.control["href"] = "javascript:void(0)"
        with self.assertRaises(ValueError):
            self.audit()

    def test_parser_and_bounds(self):
        for raw in ("", '{"a":1,"a":2}', " " * (yamleer.LIMIT + 1), "[" * 5000):
            with self.assertRaises(ValueError):
                yamleer.audit(self.spec, lambda name: raw)
        self.catalog["blocks"]["panel"]["slots"]["body"].append("panel")
        node = self.first["slots"]["main"]
        for _ in range(22):
            node = {"block": "panel", "slots": {"body": [node]}}
        self.first["slots"]["main"] = node
        with self.assertRaisesRegex(ValueError, "nesting"):
            self.audit()

    def test_yaml_limit_precedes_optional_dependency(self):
        with self.assertRaises(ValueError):
            yamleer.convert_yaml(b"x" * (yamleer.LIMIT + 1))


if __name__ == "__main__":
    unittest.main()
