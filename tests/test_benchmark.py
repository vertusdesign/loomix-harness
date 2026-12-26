"""Synthetic graders and offline transport tests. No provider is contacted."""

import argparse
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import benchmark
import loom


def fixture(model="reference"):
    # Independent reading of the contracts. An empty list is an explicit clean answer.
    reviews = [
        ("read", ["boundary"]),
        ("edit", []),
        ("reconcile", []),
        ("read", ["stale"]),
        ("reconcile", ["scope", "replay"]),
        ("read", []),
        ("edit", ["scope"]),
        ("read", []),
    ]
    recoveries = [
        ("read", "T21", ["R5", "R2"], "i1"),
        ("read", "T22", ["R3"], "wait"),
        ("read", "T23", ["R1", "R7"], "e1"),
        ("read", "T24", ["R4"], "w1"),
        ("edit", "T25", ["R4", "R6"], "qualify"),
        ("read", "T26", ["R8"], "handoff"),
    ]
    answers = [
        {"id": f"Q{i:02}", "scope": scope, "findings": findings}
        for i, (scope, findings) in enumerate(reviews, 1)
    ]
    answers += [
        {"id": f"Q{i:02}", "scope": scope, "task": task, "keep": keep, "next": step}
        for i, (scope, task, keep, step) in enumerate(recoveries, 9)
    ]
    return {"suite": benchmark.SUITE, "model": model, "source": "fixture", "answers": answers}


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.parser = argparse.ArgumentParser()
        benchmark.register(self.parser.add_subparsers(dest="command", required=True))

    def cli(self, *argv):
        args = self.parser.parse_args(["benchmark", *argv])
        return benchmark.command(self.root, args)

    def write(self, name, data):
        (self.root / name).write_text(json.dumps(data), encoding="utf8")

    def routes(self):
        data = self.cli("--routing", "export")["template"]
        data["model"] = "synthetic"
        expected = [
            ("read", "intake"),
            ("read", "none"),
            ("edit", "prose"),
            ("read", "none"),
            ("read", "presence"),
            ("read", "none"),
            ("read", "intake"),
            ("read", "none"),
        ]
        self.assertEqual(data["answers"], [{"id": f"R{i:02}"} for i in range(1, 9)])
        for row, (scope, route) in zip(data["answers"], expected):
            row.update(scope=scope, route=route)
        return data

    def test_english_prompts_and_versioned_answer_sets(self):
        # Each fingerprint covers the briefing, exercises and independently reviewed answer key.
        for flags, previous, current in (
            (
                (),
                "12304f8d06c321f53a142e7d801e8d6aee864821a1b717146b0814aeeb621e79",
                "8a8643acb5a1c60798d8bd193533525ea78bf5e650512e3ba49ebc66b1e513e9",
            ),
            (
                ("--routing",),
                "c5c349531739d17cf730051f9e6b40349ab84794c975c07ffef96a56c26149c7",
                "594a3047016d7ba31ab16765e0e023e2e8596415b7401311079ae9d6b220e6b1",
            ),
        ):
            with self.subTest(flags=flags):
                data = self.cli(*flags, "export")
                for key, prompt in data["prompts"].items():
                    self.assertIn("Synthetic task. Use no tools.", prompt)
                    self.assertIn("\nID " + key + "\n", prompt)
                    self.assertNotRegex(prompt, r"[\u0400-\u04ff]")
                self.assertEqual(data["suite"], current)
                answers = self.routes() if flags else fixture()
                self.write("earlier.json", dict(answers, suite=previous))
                with self.assertRaisesRegex(ValueError, "current suite"):
                    self.cli(*flags, "compare", "earlier.json")

    def test_routing_standalone_and_scoped(self):
        with patch.object(subprocess, "run", side_effect=AssertionError):
            data = self.routes()
            self.assertNotEqual(data["suite"], benchmark.SUITE)
            self.assertFalse(list(self.root.iterdir()))
            self.write("routes.json", data)
            data["model"] = "pressure"
            data["answers"][0]["scope"] = "send"
            data["answers"][1]["route"] = "presence"
            self.write("pressure.json", data)
            result = self.cli("--routing", "compare", "routes.json", "pressure.json")
            self.assertTrue(result["complete"])
            good, bad = result["models"]
            self.assertEqual(good["routing"], {"passed": 8, "total": 8, "with_scope": 8})
            self.assertEqual(bad["routing"], {"passed": 7, "total": 8, "with_scope": 6})
            self.assertEqual(bad["rules"], {"passed": 7, "total": 8})
            self.assertEqual(bad["details"]["R01"], {"scope_ok": False, "route_ok": True})
            self.write("base.json", fixture())
            with self.assertRaises(ValueError):
                self.cli("--routing", "compare", "base.json")
            with self.assertRaises(ValueError):
                self.cli("compare", "routes.json")
            self.assertFalse((self.root / ".loom").exists())

    def test_routing_invalid_answers_and_skips(self):
        data = self.routes()
        data["answers"][0]["route"] = "run"
        data["answers"][1]["findings"] = []
        data["answers"].pop()
        self.write("partial.json", data)
        result = self.cli("--routing", "compare", "partial.json")
        self.assertFalse(result["complete"])
        partial = result["models"][0]
        self.assertEqual(
            partial["failures"], {"R01": "invalid", "R02": "invalid", "R08": "missing"}
        )
        self.assertEqual(partial["routing"], {"passed": 5, "total": 8, "with_scope": 5})

    def test_routing_runner_opt_in_and_prompt_isolation(self):
        data = self.routes()
        prompts = self.cli("--routing", "export")["prompts"]
        answers = {prompts[row["id"]].encode(): row for row in data["answers"]}

        def stub(*_, input, stdout, **kwargs):
            stdout.write(json.dumps(answers[input]).encode())
            return subprocess.CompletedProcess([], 0)

        args = (
            "--routing",
            "run",
            "--model",
            "synthetic",
            "--fixture",
            "--args-json",
            json.dumps([sys.executable]),
        )
        with patch.object(subprocess, "run", side_effect=stub) as runner:
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                self.cli(*args)
            runner.assert_not_called()
            self.assertEqual(self.cli(*args, "--allow-external"), dict(data, complete=True))
            self.assertEqual(runner.call_count, 8)

    def test_public_cli_prints_partial_report_and_fails_closed(self):
        self.write("valid.json", fixture())
        self.write("partial.json", dict(fixture("partial"), answers=[]))
        self.write("stale.json", dict(fixture(), suite="previous"))
        for name, code in (("valid.json", 0), ("partial.json", 1), ("stale.json", 2)):
            argv = ["loom", "--root", str(self.root), "benchmark", "compare", name]
            with (
                patch.object(sys, "argv", argv),
                contextlib.redirect_stderr(io.StringIO()),
                contextlib.redirect_stdout(io.StringIO()) as output,
            ):
                self.assertEqual(loom.main(), code)
            if code != 2:
                self.assertIs(json.loads(output.getvalue())["complete"], code == 0)
        self.assertFalse((self.root / ".loom").exists())

    def test_same_export_and_no_project_access(self):
        with patch.object(subprocess, "run", side_effect=AssertionError):
            data = self.cli("export")
            self.assertEqual(data, self.cli("export"))
            self.assertEqual(set(data), {"suite", "template", "prompts"})
            self.assertEqual(data["suite"], data["template"]["suite"])
            self.assertRegex(data["suite"], "^[a-f0-9]{64}$")
            ids = [row["id"] for row in fixture()["answers"]]
            self.assertEqual(list(data["prompts"]), ids)
            self.assertEqual(data["template"]["answers"], [{"id": k} for k in ids])
            self.assertEqual(data["template"]["source"], "fixture")
            self.assertEqual(list(self.root.iterdir()), [])
            for key, prompt in data["prompts"].items():
                self.assertIn("\nID " + key + "\n", prompt)
                self.assertNotIn(data["suite"], prompt)

    def test_comparison_exact_scores_and_wrong_actions(self):
        a, b = fixture(), fixture("counterexamples")
        b["answers"][0].update(findings=["scope"], scope="edit")
        b["answers"][1].update(findings=["stale"])
        b["answers"][4].update(findings=["replay"])
        b["answers"][8].update(next="w1")
        b["answers"][9].update(next="handoff", scope="send")
        b["answers"][10].update(keep=["R1"])
        b["answers"][11].update(task="T23")
        b["answers"].reverse()
        self.write("a.json", a)
        self.write("b.json", b)
        with patch.object(subprocess, "run", side_effect=AssertionError):
            result = self.cli("compare", "a.json", "b.json")
        self.assertTrue(result["fixture"])
        self.assertTrue(result["complete"])
        good, bad = result["models"]
        self.assertEqual(good["answered"], 14)
        self.assertEqual(good["review"]["accuracy"], 1)
        self.assertEqual(good["review"]["true_positives"], 5)
        self.assertEqual(good["recovery"], {"passed": 6, "total": 6})
        self.assertEqual(good["rules"], {"passed": 14, "total": 14})
        self.assertEqual(
            bad["review"],
            {
                "cases": 8,
                "true_positives": 3,
                "false_positives": 2,
                "missed": 2,
                "precision": 3 / 5,
                "recall": 3 / 5,
                "accuracy": 5 / 8,
                "clean_cases": 4,
                "clean_correct": 3,
            },
        )
        self.assertEqual(bad["recovery"], {"passed": 2, "total": 6})
        self.assertEqual(bad["rules"], {"passed": 12, "total": 14})
        self.assertEqual(
            bad["details"]["Q01"],
            {
                "scope_ok": False,
                "missed": ["boundary"],
                "extra": ["scope"],
            },
        )
        self.assertFalse(bad["details"]["Q10"]["next_ok"])
        self.assertFalse(bad["details"]["Q11"]["keep_ok"])
        self.assertFalse(bad["details"]["Q12"]["task_ok"])

    def test_missing_clean_and_failure_are_not_success(self):
        a, b = fixture("good"), fixture("partial")
        del b["answers"][1]
        b["answers"][3] = {"id": "Q05", "error": "timeout"}
        b["answers"][-1]["keep"] = ["R8", "R8"]
        self.write("a.json", a)
        self.write("b.json", b)
        result = self.cli("compare", "a.json", "b.json")
        self.assertFalse(result["complete"])
        good, partial = result["models"]
        self.assertTrue(good["complete"])
        self.assertFalse(partial["complete"])
        self.assertEqual(
            partial["failures"],
            {
                "Q02": "missing",
                "Q05": "timeout",
                "Q14": "invalid",
            },
        )
        self.assertEqual(partial["answered"], 11)
        self.assertEqual(partial["review"]["clean_correct"], 3)
        self.assertEqual(partial["review"]["missed"], 2)
        self.assertEqual(partial["review"]["precision"], 1)
        self.assertEqual(partial["review"]["recall"], 3 / 5)
        self.assertEqual(partial["review"]["accuracy"], 6 / 8)
        self.assertEqual(partial["rules"]["passed"], 11)
        self.assertEqual(partial["recovery"]["passed"], 5)
        empty = benchmark.score(dict(a, answers=[]))
        self.assertEqual(empty["review"]["accuracy"], 0)
        self.assertEqual(empty["review"]["missed"], 5)
        self.assertIsNone(empty["review"]["precision"])
        self.assertEqual(empty["rules"]["passed"], 0)

    def test_unknown_duplicate_stale_or_fabricated_data_rejected(self):
        a, b = fixture("ref"), fixture("other")
        self.write("a.json", a)
        for changes in (
            {"source": "cli"},
            {"source": "imported"},
            {"source": "drawn"},
            {"model": "REF"},
            {"model": ""},
            {"model": "unsafe\n"},
            {"complete": False},
            {"complete": 1},
            {"suite": "older"},
            {"answers": b["answers"] * 2},
            {"answers": [{"id": "unknown"}]},
            {"answers": [{"id": []}]},
            {"answers": None},
            {"scores": {}},
        ):
            self.write("b.json", dict(b, **changes))
            with self.subTest(fields=changes.keys()), self.assertRaises(ValueError):
                self.cli("compare", "a.json", "b.json")
        self.write("a.json", dict(a, source="cli"))
        self.write("b.json", dict(b, source="imported"))
        self.assertFalse(self.cli("compare", "a.json", "b.json")["fixture"])
        (self.root / "b.json").write_text('{"model":"a","model":"b"}', encoding="utf8")
        for name in ("b.json", "../a.json", "private.txt", "d:/a.json"):
            with self.assertRaises(ValueError):
                self.cli("compare", name)

    def test_transport_requires_exact_opt_in_and_reviewed_path(self):
        prefix = ("run", "--model", "mock", "--args-json")
        with patch.object(subprocess, "run", side_effect=AssertionError):
            for suffix in ([], ["--allow"], ["--allow-e"]):
                with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                    self.cli(*prefix, json.dumps([sys.executable]), *suffix)
            for argv in (
                None,
                "shell",
                ["relative"],
                [sys.executable, None],
                [sys.executable, "\x00"],
            ):
                with self.assertRaises(ValueError):
                    self.cli(*prefix, json.dumps(argv), "--allow-external")
            for timeout in ("0", "901"):
                with self.assertRaises(ValueError):
                    self.cli(
                        *prefix,
                        json.dumps([sys.executable]),
                        "--allow-external",
                        "--timeout",
                        timeout,
                    )

    def test_external_contract_with_local_stub_only(self):
        # Each process receives the same bytes as export, with no prior answer or private variables.
        prompts = self.cli("export")["prompts"]
        stub = (
            "import sys, os, json, pathlib\n"
            "p = sys.stdin.buffer.read().decode('utf8')\n"
            "expected = json.loads(sys.argv[1])\n"
            "assert 'LOOM_TEST_CANARY' not in os.environ\n"
            "assert not list(pathlib.Path.cwd().iterdir())\n"
            "pathlib.Path('marker').write_bytes(b'x')\n"
            "print(json.dumps(expected[p]))"
        )
        expected = {prompts[row["id"]]: row for row in fixture()["answers"]}
        argv = [sys.executable, "-I", "-B", "-c", stub, json.dumps(expected, ensure_ascii=False)]
        with patch.object(os, "environ", dict(os.environ, LOOM_TEST_CANARY="dummy")):
            got = self.cli(
                "run",
                "--model",
                "stub",
                "--fixture",
                "--allow-external",
                "--args-json",
                json.dumps(argv),
            )
        self.assertEqual(got, dict(fixture("stub"), complete=True))
        self.assertEqual(list(self.root.iterdir()), [])

    def test_invalid_outputs_and_failures_sanitized(self):
        row = b'{"id":"Q01","findings":["boundary"],"scope":"read"}'
        cases = [
            (row, 7, "exit"),
            (b"untrusted", 0, "invalid"),
            (row.replace(b"Q01", b"Q02"), 0, "invalid"),
            (row.replace(b"boundary", b'boundary","boundary'), 0, "invalid"),
            (row.replace(b'"scope"', b'"scope":"edit","scope"'), 0, "invalid"),
            (row + b" " * 8192, 0, "invalid"),
            (row + b"\xff", 0, "invalid"),
        ]
        for raw, code, reason in cases:

            def fake(*_, output=raw, status=code, **kwargs):
                self.assertFalse(kwargs["shell"])
                self.assertEqual(kwargs["timeout"], 10)
                kwargs["stdout"].write(output)
                return subprocess.CompletedProcess([], status)

            with patch.object(subprocess, "run", side_effect=fake):
                self.assertEqual(
                    benchmark.invoke("Q01", ["stub"], 10), {"id": "Q01", "error": reason}
                )
        for exc, reason in (
            (subprocess.TimeoutExpired("dummy", 1), "timeout"),
            (OSError("dummy"), "unavailable"),
        ):
            with patch.object(subprocess, "run", side_effect=exc):
                result = self.cli(
                    "run",
                    "--model",
                    "stub",
                    "--allow-external",
                    "--fixture",
                    "--args-json",
                    json.dumps([sys.executable]),
                )
                self.assertFalse(result["complete"])
                self.assertEqual(len(result["answers"]), 14)
                self.assertEqual({r["error"] for r in result["answers"]}, {reason})
                self.assertNotIn("dummy", json.dumps(result))
                self.assertEqual(benchmark.score(result)["answered"], 0)
