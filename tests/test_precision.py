"""Real CLI qualification and strict case-level counterexamples for the 4.6 protocol."""

import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_evidence45
import gate
import precision
import partitions
import workspace as ws

INK = dict(
    file="card.py",
    kind="color",
    function="label",
    source="binding",
    binding="ink",
    against="#ffffff",
    role="text",
    guard="native",
)
WIDTH = dict(
    file="card.py", kind="geometry", function="label", source="parameter", binding="width", guard="native"
)
FACE = dict(
    file="theme.json", kind="typography", function="", source="token", binding="font", guard="native"
)
TARGETS = dict(ink=INK, width=WIDTH, face=FACE)
CARD = (
    b'def label(name, *, width=40):\n    ink, muted = "#142230", "#303030"\n    return ink, name[:width]\n'
)
NAVY = CARD.replace(b"#142230", b"#004080")
CASES = {
    "card.ink": ["ink"],
    "card.title": ["ink", "face"],
    "card.width": ["width"],
    "worker.unknown": ["*"],
    "storage.restore": [],
}
DRIVER = """import json,sys,runpy
packet=json.load(sys.stdin)
cases=packet["cases"]
label=runpy.run_path("card.py")["label"]
assert len(cases)==len(set(cases))
def passed(name):
    ink,text=label("a"*80)
    if name=="card.ink": return ink in ("#142230","#004080")
    if name=="card.title": return ink.startswith("#") and bool(json.load(open("theme.json"))["font"])
    if name=="card.width": return len(text) in (40,60)
    if name=="worker.unknown": return bool(label("x"))
    if name=="storage.restore": return 2+2==4
    raise ValueError()
print(json.dumps({"inventory":%r,"results":[{"id":n,"status":"pass" if passed(n) else "fail"} for n in cases]}))
""" % sorted(CASES)


GUARD = """import hashlib,json,runpy,sys
packet=json.load(sys.stdin)
assert packet["views"]==["header"]
ink=runpy.run_path("card.py")["label"]("a")[0]
def image(color):
    rgb=bytes.fromhex(color[1:])
    return hashlib.sha256(b"2,1:"+rgb+bytes([255]*3)).hexdigest()
reference={"#142230":"#142230","#004080":"#004080","#101010":"#101010"}
print(json.dumps(dict(passed=1,failed=0,skipped=0,renders={
    "header":{"actual":image(ink),"expected":image(reference[ink])}})))
"""


class Precision(test_evidence45.Project):
    def setUp(self):
        super().setUp()
        self.card = self.root / "card.py"
        self.card.write_bytes(CARD)
        (self.root / "check.py").write_text(GUARD, encoding="utf8")
        (self.root / "driver.py").write_text(DRIVER, encoding="utf8")
        self.cli("adapt", "--apply")
        spec = self.cfg["admission"]
        spec["areas"]["render"]["files"].append("card.py")
        spec["units"]["render"]["inputs"] = ["driver.py"]
        self.cfg["checks"][0]["argv"][-1] = "driver.py"
        spec["heavy"] = ["native"]
        self.policy = spec["precision"] = dict(
            targets=copy.deepcopy(TARGETS),
            suites={"render": CASES.copy()},
            costs={
                "native": {"seconds": 6, "why": "Verify the full render, protected failures and delivery."}
            },
            full_after=4,
            max_hours=24,
        )
        self.policy["views"] = {"native": ["header"]}
        self.store()

    def test_named_field_inverse_and_period(self):
        first = self.run_and_verify()
        self.assertEqual(first["cases"]["render"], sorted(CASES))
        self.card.write_bytes(NAVY)
        with patch.object(gate, "invoke", wraps=gate.invoke) as log:
            ink = self.run_and_verify("requirement", "visual")
        self.assertEqual(ink["targets"], {"ink": "color"})
        self.assertEqual(ink["cases"]["render"], ["card.ink", "card.title", "worker.unknown"])
        self.assertEqual(ink["target_seconds"], 120)
        self.assertEqual(
            [c.args[2] for c in log.call_args_list if c.args[0]["id"] == "render"],
            [dict(id="render", cases=ink["cases"]["render"])],
        )
        self.assertEqual(ink["fresh"], ["native", "render"])
        self.assertEqual(ink["kept"]["render"], 2)
        self.assertEqual(ink["estimated_heavy_seconds"], 6)
        self.card.write_bytes(CARD)
        inverse = self.run_and_verify("requirement", "visual")
        self.assertEqual(inverse["cases"], ink["cases"])
        self.theme.write_bytes(b'{"font":"B"}')
        font = self.run_and_verify("requirement", "visual")
        self.assertEqual(font["cases"]["render"], ["card.title", "worker.unknown"])
        for run in (ink, inverse, font):
            self.assertEqual(
                run["proofs"]["render"]["cases"]["storage.restore"],
                first["proofs"]["render"]["cases"]["storage.restore"],
            )
        self.card.write_bytes(CARD.replace(b"40", b"60"))
        for _ in range(2):
            self.assertEqual(self.cli("admit", "plan")["reason"], "periodic-regression")
        cold = self.run_and_verify("requirement")
        self.assertEqual(cold["cases"]["render"], sorted(CASES))
        self.assertEqual(len(cold["fresh"]), 6)
        self.card.write_bytes(CARD)
        width = self.run_and_verify("requirement")
        self.assertEqual(width["cases"]["render"], ["card.width", "worker.unknown"])

    def test_a_render_check_can_name_a_missing_environment(self):
        (self.root / "check.py").write_text("print('{\"blocked\": \"environment\"}')\n", encoding="utf8")
        self.assertIn("Required environment unavailable: native",
                      self.cli("qualify", "--trust", self.start(), fail=True))
        import preflight
        for extra in (dict(selection=({"card.title": []}, ["card.title"])), dict(observe=({}, {}))):
            with self.subTest(extra=extra), patch("gate.invoke", return_value={"blocked": "environment"}), \
                    self.assertRaisesRegex(ValueError, "Required environment unavailable: render"):
                preflight.isolated_check(self.root, {"id": "render"}, [], {}, {}, **extra)

    def test_builtin_unittest_runner_discovers_every_method(self):
        folder = self.root / "tests"
        folder.mkdir()
        source = folder / "test_card.py"
        source.write_text(
            """import unittest
import card

class Card(unittest.TestCase):
    def test_label(self):
        self.assertTrue(card.label("Title")[0].startswith("#"))
    def test_width(self):
        self.assertEqual(len(card.label("x"*70)[1]),40)
""",
            encoding="utf8",
        )
        self.cfg["checks"][0]["argv"] = ["{python}", "-I", "-B", "-S", "{loom}/scripts/adapter.py", "cases"]
        self.cfg["admission"]["units"]["render"]["inputs"] = ["tests/test_card.py"]
        self.policy["suites"]["render"] = {
            "test_card.Card.test_label": ["ink", "face"],
            "test_card.Card.test_width": ["width"],
        }
        self.store()
        self.cli("adapt", "--apply")
        self.run_and_verify()
        self.card.write_bytes(NAVY)
        proof = self.run_and_verify("requirement")
        self.assertEqual(proof["cases"]["render"], ["test_card.Card.test_label"])
        extra = folder / "test_new.py"
        extra.write_bytes(b"raise RuntimeError()")
        self.cli("adapt", "--apply")
        self.cli("plan", fail=True)
        extra.unlink()
        self.cli("adapt", "--apply")
        source.write_bytes(source.read_bytes() + b"    def test_unmapped(self): pass\n")
        key = self.start("defect")
        self.cli("qualify", "--trust", key, fail=True)

    def test_mixed_edit_and_manual_sweep(self):
        self.run_and_verify()
        self.card.write_bytes(NAVY.replace(b"[:width]", b"[:width+1]"))
        self.assertEqual(self.cli("admit", "plan")["reason"], "unproven-presentation")
        self.card.write_bytes(NAVY)
        self.source.write_bytes(b"state=2")
        self.assertEqual(self.cli("admit", "plan")["reason"], "mixed-change")
        self.source.write_bytes(b"state=1")
        key = self.start("requirement")
        record = self.cli("qualify", "--trust", key, "--reason", "regression")
        self.assertEqual(len(record["execution"]["fresh"]), 6)
        self.assertEqual(record["execution"]["cases"]["render"], sorted(CASES))

    def test_case_failure_holds_release_and_cannot_restore_previous_proof(self):
        self.run_and_verify()
        self.card.write_bytes(CARD.replace(b"#142230", b"#101010"))
        key = self.start("requirement")
        self.cli("qualify", "--trust", key, fail=True)
        self.cli("seal", fail=True)
        self.assertEqual(self.cli("admit", "plan")["cases"]["render"], sorted(CASES))
        self.cli("qualify", "--trust", key, fail=True)

    def test_unresolved_case_runs_again_after_an_unrelated_failure(self):
        key = self.start()
        invoke = gate.invoke

        def fail_after_unit(check, *args, **kwargs):
            data = invoke(check, *args, **kwargs)
            if check["id"] == "native":
                raise ValueError("Simulated native failure")
            return data

        with patch.object(gate, "invoke", side_effect=fail_after_unit):
            self.cli("qualify", "--trust", key, fail=True)
        plan = self.cli("admit", "plan")
        self.assertEqual(plan["cases"]["render"], ["worker.unknown"])
        receipt = self.cli("qualify", "--trust", key, "--reason", "retry")
        self.assertEqual(receipt["execution"]["cases"], plan["cases"])

    def test_stale_or_substituted_child(self):
        self.run_and_verify()
        body = partitions.load(self.root, partitions.LOCAL)
        del body["proofs"]["render"]["cases"]["storage.restore"]
        partitions.save(self.root, partitions.LOCAL, body)
        self.card.write_bytes(NAVY)
        key = self.start("defect")
        self.assertEqual(self.cli("admit", "plan")["cases"]["render"], sorted(CASES))
        self.cli("qualify", "--trust", key)
        path = ws.CACHE + key + ".json"
        saved = ws.read(self.root, path)
        record = saved["record"]
        record["execution"]["proofs"]["render"]["cases"]["card.ink"]["key"] = "a" * 64
        record["execution"]["digest"] = partitions.execution_digest(record)
        ws.save(self.root, path, saved)
        self.cli(
            "review",
            "--candidate",
            key,
            "--reviewer",
            "peer",
            "--finding",
            "A replaced proof must fail.",
            fail=True,
        )

    def test_unknown_dependency_cannot_be_recorded_as_kept(self):
        key = self.start()
        self.cli("qualify", "--trust", key)
        path = ws.CACHE + key + ".json"
        saved = ws.read(self.root, path)
        record = saved["record"]
        result = record["execution"]
        result["proofs"]["render"]["cases"]["worker.unknown"]["run"] = "1" * 32
        result["cases"]["render"].remove("worker.unknown")
        result["kept"]["render"] += 1
        result["digest"] = partitions.execution_digest(record)
        ws.save(self.root, path, saved)
        self.cli("review", "--candidate", key, "--reviewer", "peer",
                 "--finding", "The worker has no current result.", fail=True)

    def test_declared_algorithm_and_broad_preflight(self):
        self.policy["boundaries"] = {"app.py": "algorithm"}
        self.cfg["preflight"] = dict(
            required=[],
            always=["lint"],
            areas=[],
            adapters=[dict(id="lint", argv=["{python}", "-I", "lint.py"])],
        )
        (self.root / "lint.py").write_bytes(b'print(\'{"passed":1,"failed":0,"skipped":0}\')')
        self.store()
        self.cli("adapt", "--apply")
        self.run_and_verify()
        self.source.write_bytes(b"state=2")
        plan = self.cli("admit", "plan")
        self.assertEqual(plan["change_types"], ["algorithm"])
        self.assertEqual(len(plan["fresh"]), 6)
        self.assertIn("render", self.cli("preflight")["deferred"])

    def test_low_contrast_and_invalid_policy(self):
        self.card.write_bytes(CARD.replace(b"#142230", b"#888888"))
        self.cli("admit", "plan", fail=True)
        self.card.write_bytes(self.card.read_bytes().replace(b"width=40", b"width=20+20"))
        self.cli("admit", "plan", fail=True)
        self.card.write_bytes(CARD.replace(b'"#142230"', b"None"))
        self.cli("admit", "plan", fail=True)
        self.card.write_bytes(CARD)
        for change in (
            dict(costs={}),
            dict(max_hours=True),
            dict(full_after=0),
            dict(suites={"native": CASES}),
            dict(suites={"render": {"case": ["missing"]}}),
        ):
            with self.subTest(change=change):
                self.cfg["admission"]["precision"] = dict(self.policy, **change)
                self.store()
                self.cli("plan", fail=True)


class Walkthrough(unittest.TestCase):
    def test_preserve_custom_suite_obligations(self):
        import benchmark46

        fixture = benchmark46.Example()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        path = fixture.root / "tests/test_card.py"
        path.write_bytes(path.read_bytes() + b"""
class Partial(unittest.TestSuite):
    def countTestCases(self): return 4
    def run(self, result): raise AssertionError("setup was bypassed")

def load_tests(loader, tests, pattern): return Partial(tests)
""")
        from freeze_fixture import freeze
        plan = fixture.cli("plan")
        freeze(fixture.cli, plan)
        fixture.cli("qualify", "--trust", plan["candidate"], fail=True)
        fixture.cli("seal", fail=True)

    def test_an_old_approved_color_cannot_stand_in_for_the_requested_one(self):
        import benchmark46

        fixture = benchmark46.Example()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.assertEqual(fixture.trial(0, "first")["fresh"], 3)
        self.assertEqual(fixture.trial(1, "fix")["fresh"], 1)
        path = fixture.root / "card.py"
        path.write_bytes(path.read_bytes().replace(b"ink[1:]", b"'142230'"))
        fixture.cli("admit", "reopen", "--cause", "defect", "--reason", "Verify a stale foreground")
        from freeze_fixture import freeze

        plan = fixture.cli("plan")
        freeze(fixture.cli, plan)
        message = fixture.cli("qualify", "--trust", plan["candidate"], fail=True)
        self.assertIn("approved reference", message)


class Projection(unittest.TestCase):
    def test_exact_span_and_signature(self):
        def delta(src, dst, targets):
            return precision.changed(precision.examine(src, targets), precision.examine(dst, targets))

        both = dict(ink=INK, width=WIDTH)
        self.assertEqual(delta(CARD, NAVY, both), {"ink"})
        self.assertEqual(delta(CARD, NAVY.replace(b"width=40", b"width=60"), both), {"ink", "width"})
        self.assertEqual(
            delta(CARD.replace(b"*, ", b""), CARD.replace(b"*, width=40", b"width=60"), both), {"width"}
        )
        for other in (
            NAVY + CARD,
            NAVY + b"\nimport os\n",
            b"@cache\n" + NAVY,
            NAVY.replace(b"40)", b"True)"),
            NAVY.replace(b"40)", b"40.0)"),
            NAVY.replace(b"40)", b"[40])"),
            NAVY.replace(b"40)", b"calculate())"),
            NAVY.replace(b"return", b"ink='red'\n    return"),
            NAVY.replace(b"#303030", b"#314352"),
            NAVY.replace(b"label(", b"other("),
            NAVY.replace(b"#004080", b'#004" "080'),
            b"invalid ",
        ):
            self.assertIsNone(delta(CARD, other, both), other)

    def test_ambiguous_writes_are_not_color_sources(self):
        for extra in (
            b"ink = alias = '#eeeeee'",
            b"if name: ink = '#eeeeee'",
            b"del ink",
            b"import copy as ink",
            b"for ink in []: pass",
            b"if (ink := name): pass",
            b"def ink(): pass",
        ):
            with self.subTest(extra=extra):
                source = CARD.replace(b"return", extra + b"\n    return")
                self.assertIsNone(precision.examine(source, dict(ink=INK)))
        self.assertIsNone(precision.examine(CARD + b"label = other\n", dict(ink=INK)))
        self.assertIsNone(precision.examine(CARD.replace(b"return", b"width = 1\n    return"), dict(width=WIDTH)))

    def test_json_and_an_expired_clock(self):
        for src in (b'{"font":"A","font":"B"}', b'{"font":["A"]}', b"{}", b'{"font":1e999}'):
            self.assertIsNone(precision.examine(src, {"face": FACE}))
        before = precision.examine(b'{"font":"A","action":"save"}', dict(face=FACE))
        after = precision.examine(b'{"action":"save","font":"B"}', dict(face=FACE))
        self.assertIsNone(precision.changed(before, after))
        self.assertIsNone(precision.examine(b'{"font":"A","more":{"x":1}}', dict(face=FACE)))
        with patch.object(precision.time, "time", return_value=3601):
            policy = dict(max_hours=1, full_after=4)
            self.assertFalse(precision.due(dict(at=2, count=3), policy))
            for clock in (None, {}, dict(at=1, count=0), dict(at=2, count=4), dict(at=3602, count=1)):
                self.assertTrue(precision.due(clock, policy))

    def test_render_proof_requires_all_pixels_and_views(self):
        actual = precision.pixels(2, 1, bytes(6))
        for expected in (precision.pixels(1, 2, bytes(6)), precision.pixels(2, 1, bytes(5) + b"a")):
            with self.assertRaises(ValueError):
                precision.verify_views(["top"], {"top": dict(actual=actual, expected=expected)})
        with self.assertRaises(ValueError):
            precision.verify_views(["header", "footer"], {"header": dict(actual=actual, expected=actual)})
        with self.assertRaises(ValueError):
            precision.pixels(1, 2, b"")

    def test_protocol_requires_exact_ids(self):
        ids = ["a", "b"]
        actual = [dict(id=k, status="pass") for k in ids]
        result = dict(inventory=ids, results=actual)
        self.assertEqual(precision.check_results(ids, ids, result)["passed"], 2)
        for bad in (
            dict(inventory=["a"]),
            dict(results=actual[:1]),
            dict(results=actual[::-1]),
            dict(results=actual + [actual[0]]),
            dict(results=[actual[0]] * 2),
            dict(passed=2),
            dict(results=[actual[0], dict(id="b", status="skip")]),
        ):
            with self.assertRaises(ValueError):
                precision.check_results(ids, ids, dict(result, **bad))
