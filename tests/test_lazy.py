"""Check CLI start-up and dispatch independently of timing and the module cache."""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import loom


class Dispatch(unittest.TestCase):
    def test_light_commands_skip_unrelated_imports(self):
        probe = """
import runpy, sys
sys.argv = sys.argv[1:]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except SystemExit as exc:
    if exc.code != 0:
        raise
print(" ".join(sorted(sys.modules)), file=sys.stderr)
"""
        with tempfile.TemporaryDirectory() as root:
            for args in (["--version"], ["--session", "relay", "--root=" + root, "inspect"]):
                with self.subTest(args=args):
                    run = subprocess.run(
                        [sys.executable, "-I", "-B", "-c", probe, str(SCRIPTS / "loom.py"), *args],
                        capture_output=True,
                        timeout=15,
                        check=True,
                    )
                    loaded = set(run.stderr.decode().split())
                    self.assertIn("workspace", loaded)
                    unrelated = (
                        "agents benchmark bulk watch flow gate relay orca intake presence prose routing"
                    )
                    self.assertFalse(loaded.intersection(unrelated.split()))

    def call(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", ["loom", *args]):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    rc = loom.main()
                except SystemExit as exc:
                    rc = exc.code
        return rc, out.getvalue(), err.getvalue()

    def test_help_and_parsing_fallback(self):
        code, out, _ = self.call("--help")
        self.assertEqual(code, 0)
        for name in ("inspect", "host", "agents", "presence", "prose", "route", "seal"):
            self.assertIn(name, out)
        for name in ("status", "plan"):
            code, out, _ = self.call(name, "--help")
            self.assertEqual(code, 0)
            self.assertIn("--brief", out)
        self.assertEqual(self.call("verify", "--brief")[0], 2)
        self.assertEqual(self.call("--root", "--session", "plan", "inspect")[0], 2)
        self.assertEqual(self.call("--sess", "inspect", "prose", "--help")[0], 0)
        code, _, err = self.call("bogus")
        self.assertEqual(code, 2)
        self.assertIn("inspect", err)
        self.assertIn("route", err)

    def test_route_privacy_globals_and_compact_output(self):
        command = Mock(return_value={"next": "перевірити", "count": 1})
        module = SimpleNamespace(register=lambda sub: sub.add_parser("route"), command=command)
        with patch.dict(sys.modules, {"routing": module}), patch.object(loom, "lease") as lease:
            args = ("--root", ".", "--session=inspect", "route")
            code, out, err = self.call(*args)
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(out, '{"next":"перевірити","count":1}\n')
            root, ns = command.call_args.args
            self.assertEqual((root, ns.session), (Path.cwd().resolve(), "inspect"))
            lease.assert_not_called()
            command.side_effect = ValueError("PRIVATE")
            for tail in [(), ("--PRIVATE",)]:
                code, out, err = self.call(*args, *tail)
                self.assertEqual((code, out), (2, ""))
                self.assertNotIn("PRIVATE", err)

    def test_plan_brief_projects_the_full_plan_only_when_requested(self):
        full = {"candidate": "test", "missing": ["check"]}
        brief = Mock(return_value={"missing": ["check"]})
        module = SimpleNamespace(brief_plan=brief)
        with patch.dict(sys.modules, {"routing": module}), patch.object(loom, "plan") as plan:
            plan.return_value = full, {}
            code, out, _ = self.call("--session", "route", "plan")
            self.assertEqual(code, 0)
            self.assertEqual(out, json.dumps(full, indent=2) + "\n")
            brief.assert_not_called()
            code, out, _ = self.call("plan", "--brief")
            self.assertEqual((code, out), (0, '{"missing":["check"]}\n'))
            brief.assert_called_once_with(full)
            self.assertEqual(plan.call_count, 2)

    def test_brief_status_still_requires_both_guards(self):
        import flow
        import relay

        events = []

        @contextlib.contextmanager
        def lease(root):
            events.append("lease")
            try:
                yield
            finally:
                events.append("unlock")

        @contextlib.contextmanager
        def guard(root, a):
            events.append(("guard", a.session, a.command))
            if a.session != "owner":
                raise ValueError("blocked")
            yield
            events.append("release")

        def status(root, a):
            events.append(("status", a.brief))
            return {"state": "INTAKE"}

        with patch.object(loom, "lease", lease), patch.object(relay, "guard", guard):
            with patch.object(flow, "command", status):
                code, out, _ = self.call("--session", "owner", "status", "--brief")
                self.assertEqual((code, out), (0, '{"state":"INTAKE"}\n'))
                self.assertEqual(
                    events,
                    ["lease", ("guard", "owner", "status"), ("status", True), "release", "unlock"],
                )
                events.clear()
                code, out, _ = self.call("--session", "other", "status", "--brief")
                self.assertEqual((code, out), (2, ""))
                self.assertEqual(events, ["lease", ("guard", "other", "status"), "unlock"])
