"""Black-box palette, contrast and component tests with local synthetic exports."""
import importlib.util
import json
from pathlib import Path
import unittest


HOME = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("loom_tokens", HOME / "scripts" / "tokens.py")
tokens = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tokens)


def sample():
    files = {"palette/" + p.name: p.read_text(encoding="utf8")
             for p in (HOME / "examples/workshop/palette").iterdir() if p.is_file()}
    return json.loads(files.pop("palette/spec.json")), files


def contract(**pair):
    return {"themes": {"day": "day.css"},
            "pairs": [dict({"fg": "ink", "bg": "paper", "role": "text"}, **pair)]}


def check(css, **pair):
    return tokens.audit(contract(**pair), {"day.css": css}.__getitem__)


class PaletteTests(unittest.TestCase):
    def test_generator_and_bare_themes(self):
        data = contract()
        data["themes"]["night"] = "night.json"
        files = {"day.css": "/* bare */ --ink: #000; --paper: #ffff;",
                 "night.json": '{"ink":{"value":"rgba(255, 255, 255, 1.000)","type":"color"},'
                               '"paper":{"value":"#000000ff","type":"color"}}'}
        self.assertEqual(tokens.audit(data, files.__getitem__), {
            "themes": 2, "tokens": 2, "aliases": 0, "contrast_checks": 2,
            "minimum_contrast_milli": 21000, "migration_slots": 0,
            "migration_changes": 0, "migration_verified": 0})
        for mutated in (files["night.json"].replace("ink", "INK"),
                        files["night.json"][:-1] + ',"extra":{"value":"#000","type":"color"}}',
                        files["night.json"].replace("1.000", "0.05"),
                        files["night.json"].replace("color", "size"),
                        files["night.json"].replace('"value":', '"value":"#fff","value":'),
                        files["night.json"].replace('"color"', 'NaN'),
                        files["night.json"].replace('"type":', '"x":0,"type":'),
                        files["night.json"][:-1], "{}", "[]", '[{}]', '{"ink":null}'):
            with self.subTest(mutated=mutated), self.assertRaises(ValueError):
                tokens.audit(data, dict(files, **{"night.json": mutated}).__getitem__)

    def test_alias_resolution(self):
        data = contract()
        data["themes"]["day"] = ["p/base.css", "p/theme.css"]
        chain = "".join(f"--a{i}:var(--a{i+1});" for i in range(2000))
        files = {"p/base.css": ":root {--paper:#FFF;--a2000:#000}",
                 "p/theme.css": "@import url('./base.css'); :root {--ink:var(--a0);" + chain + "}"}
        result = tokens.audit(data, files.__getitem__)
        self.assertEqual(result["aliases"], 2001)
        self.assertEqual(result["minimum_contrast_milli"], 21000)
        for broken in ("--a2000:#000;", "--x:var(--x);", "--x:var(--y);--y:var(--x);",
                       "--unused:var(--missing);"):
            with self.subTest(broken=broken), self.assertRaises(ValueError):
                files["p/base.css"] = "--paper:#fff;--a2000:#000;" + broken
                tokens.audit(data, files.__getitem__)

    def test_no_implicit_io_or_error_leaks(self):
        calls = []

        def read_text(path):
            calls.append(path)
            return "@import url('./missing.css'); :root {--ink:#000;--paper:#fff}"

        with self.assertRaises(ValueError):
            tokens.audit(contract(), read_text)
        self.assertEqual(calls, ["day.css"])
        for path in ("../private.css", "https://example.com", "C:/example.css", "/abc.css"):
            with self.assertRaises(ValueError):
                tokens.audit(dict(contract(), themes={"test": path}), read_text)
        self.assertEqual(calls, ["day.css"])

        def failed(_):
            raise FileNotFoundError("secret-path")

        with self.assertRaises(ValueError) as error:
            tokens.audit(contract(), failed)
        self.assertNotIn("secret-path", str(error.exception))

    def test_thresholds(self):
        # On white, #777 has contrast 4.478, #666 has 5.742, #999 has 2.849.
        for role, fail, passed in (("text", "777", "767676"), ("large-text", "999", "777"),
                                   ("ui", "999", "777"), ("large-text-aaa", "777", "666"),
                                   ("text-aaa", "666", "555")):
            with self.subTest(role=role):
                check("--paper:#fff;--ink:#" + passed, role=role)
                with self.assertRaises(ValueError):
                    check("--paper:#fff;--ink:#" + fail, role=role)
        # Both would display as 4.50. Only the latter is at least 4.5.
        with self.assertRaises(ValueError):
            check("--paper:#fff;--ink:rgba(0,0,0,.53467)")
        self.assertEqual(check("--paper:#fff;--ink:rgba(0,0,0,.53469)")["minimum_contrast_milli"],
                         4500)

    def test_translucency_and_order(self):
        css = "--ink:#000d;--paper:#fff2;--page:rgb(255,255,255);"
        self.assertEqual(check(css, canvas="page")["minimum_contrast_milli"], 15909)
        for kwargs in ({}, {"canvas": "unknown"}, {"canvas": "paper"}, {"canvas": "ink"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                check(css, **kwargs)
        with self.assertRaises(ValueError):
            check(css.replace("255", "0"), canvas="page")
        with self.assertRaises(ValueError):
            check(css.replace("#000d", "#0004"), canvas="page")

    def test_invalid_export_even_for_unused_tokens(self):
        for tail in ("--ink:#fff;", "--item:#fffff", "--x:10px;", "--x:rgba(256,0,1,.1)",
                     "--x:rgba(0,0,0,1.01);", "--x:rgb(0,0,0,0);", "--x:rgba(0,0,0,-.1);",
                     "--x:var(--ink,#fff)", "--x:var(--ink) junk", "--x:#abcde1234", "color:red;",
                     "/*", "@media print{}", "--x:#fff!important;", "--x:var(--paper", "--x:;",
                     "--x:#0/**/00", "--x:rgb(0,０,0)", "--TODO_name:#fff"):
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                check("--paper:#fff;--ink:#000;" + tail)

    def test_bad_spec(self):
        data = contract()
        for spec in (None, {}, dict(data, pair=[]), dict(data, themes={}),
                     dict(data, themes={"d": []}), dict(data, themes={"x": 1}),
                     dict(data, themes={"light": "day.css", "dark": "day.css"}),
                     dict(data, pairs=[]), dict(data, pairs=data["pairs"] * 2),
                     contract(role=None), contract(role="caption"), contract(threshold=1),
                     contract(fg="absent"), contract(canvas=None), contract(bg="--paper")):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                tokens.audit(spec, lambda _: "--ink:#000;--paper:#fff")


class MigrationTests(unittest.TestCase):
    def test_workshop_and_reversible_dry_run(self):
        data, files = sample()
        full = tokens.audit(data, files.__getitem__)
        self.assertEqual(full, dict(themes=2, tokens=6, aliases=2, contrast_checks=8,
                                    minimum_contrast_milli=5456, migration_slots=14,
                                    migration_changes=14, migration_verified=1))
        del data["migration"]["after"]
        original = dict(files)
        diff = tokens.migration_diff(data, files.__getitem__)
        self.assertEqual(files, original)
        self.assertEqual(tokens.audit(data, files.__getitem__)["migration_verified"], 0)
        self.assertEqual(len(diff), 14)
        self.assertEqual({x["after"] for x in diff if x["before"] == "Styles/Ink"},
                         {"Action/label", "Action/icon", "Action/outline"})
        previous, planned = (json.loads(files[f"palette/{k}.json"]) for k in ("before", "plan"))
        for src, dst, document in (("before", "after", previous), ("after", "before", planned)):
            for change in diff:
                row = document["token_map"][change["color"]][change["state"]]
                self.assertEqual(row[change["role"]], change[src])
                row[change["role"]] = change[dst]
        self.assertEqual(previous, json.loads(files["palette/plan.json"]))
        self.assertEqual(planned, json.loads(files["palette/before.json"]))
        files["palette/before.json"] = files["palette/plan.json"]
        self.assertEqual(tokens.migration_diff(data, files.__getitem__), [])

    def test_mapping_drift_and_role_coverage(self):
        for edit in ("after", "identity", "duplicate", "condition", "conflict", "unknown",
                     "extra", "todo", "lost", "deleted", "opacity", "binding", "unused",
                     "implicit", "text-as-ui", "wrong-background", "same", "numeric-type",
                     "primitive", "duplicate-paint"):
            with self.subTest(edit=edit):
                data, files = sample()
                migration = data["migration"]
                before, plan, after = (json.loads(files[f"palette/{k}.json"])
                                       for k in ("before", "plan", "after"))
                row = plan["token_map"]["Outline"]["Hover"]
                if edit == "after":
                    after["token_map"]["Soft"]["Hover"]["text"] = "Action/icon"
                elif edit == "identity":
                    before["meta"]["figma_id"] += "2"
                elif edit == "duplicate":
                    for x in (before, plan):
                        x["variants"]["State"].append("Default")
                elif edit == "duplicate-paint":
                    for x in (before, plan):
                        x["structure"][0]["roles"].append({"paint": "fill", "role": "bg"})
                elif edit in ("condition", "conflict"):
                    for x in (before, plan):
                        border = x["structure"][0]["roles"][1]
                        if edit == "condition":
                            border["condition"] = "Color in [No such color]"
                        else:
                            border["paint"] = "fill"
                elif edit == "unknown":
                    row["text"] = "Action/missing"
                elif edit == "extra":
                    plan["token_map"]["Soft"]["Hover"]["border"] = "Action/outline"
                elif edit == "todo":
                    row["text"] = "TODO"
                elif edit == "lost":
                    del row["border"]
                elif edit == "deleted":
                    del before["token_map"]["Soft"]["Hover"]
                elif edit == "opacity":
                    for x in (before, plan):
                        x["quirks"] = ["opacity: .5"]
                elif edit == "binding":
                    migration["bindings"]["Action/icon"] = "missing"
                elif edit == "primitive":
                    row["border"] = "Primitives/Ink"
                    migration["bindings"][row["border"]] = "button-edge"
                elif edit == "unused":
                    migration["bindings"]["Action/unused"] = "ink"
                elif edit == "implicit":
                    del data["pairs"][1]
                elif edit == "text-as-ui":
                    data["pairs"][0]["role"] = "ui"
                elif edit == "wrong-background":
                    data["pairs"][0]["bg"] = "page"
                elif edit == "same":
                    migration["after"] = migration["component"]
                elif edit == "numeric-type":
                    plan["variants"]["Size"][0] = before["variants"]["Size"][0] = 1
                    after["variants"]["Size"][0] = True
                if edit not in ("after", "same", "numeric-type"):
                    del migration["after"]
                for name, doc in (("before", before), ("plan", plan), ("after", after)):
                    files[f"palette/{name}.json"] = json.dumps(doc)
                with self.assertRaises(ValueError):
                    tokens.audit(data, files.__getitem__)
