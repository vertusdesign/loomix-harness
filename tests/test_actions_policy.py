"""Check cost routing separately from admission and provider execution."""
import fnmatch
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ActionsPolicy(unittest.TestCase):
    def run_cli(self, *args, error=False):
        with tempfile.TemporaryDirectory() as d:
            result = subprocess.run(
                [sys.executable, "-I", "-B", str(ROOT / "scripts/loomix.py"), "actions", *args],
                cwd=d, capture_output=True, text=True, timeout=10,
            )
            self.assertFalse(list(Path(d).iterdir()))
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
        if not error:
            policy = json.loads(result.stdout)
            self.assertFalse(any(policy[k] for k in ("network", "admission", "paid")))
            self.assertTrue(policy["native_checks"])
            return policy

    def test_default_and_automatic_push(self):
        result = self.run_cli()
        self.assertEqual(result["route"], "local")
        self.assertEqual(result["sync_cost_guard"], "inspect-triggers")
        self.assertEqual(self.run_cli("--trigger", "none")["sync_cost_guard"], "clear")
        private = self.run_cli("--trigger", "auto", "--visibility", "private")
        self.assertEqual(private["sync_cost_guard"], "prevent-dispatch")

    def test_public_runner_and_duplicate_work(self):
        public = ("--visibility", "public", "--trigger", "auto", "--standard", "--state", "ready")
        self.assertEqual(self.run_cli(*public)["route"], "standard-public")
        for flag in ("--editorial", "--equivalent"):
            self.assertEqual(self.run_cli(*public, flag)["route"], "local")
        self.assertEqual(self.run_cli(*public, "--required", "--editorial")["route"], "standard-public")
        self.assertEqual(self.run_cli("--visibility", "public", "--state", "ready")["route"], "local")

    def test_private_requires_every_guard_and_manual_trigger(self):
        args = ["--visibility", "private", "--trigger", "manual", "--standard",
                "--zero-budget", "--state", "ready", "--remaining", "50", "--maximum", "50"]
        self.assertEqual(self.run_cli(*args)["route"], "manual-included")
        for index, value in ((1, "unknown"), (3, "auto"), (7, "unavailable"), (9, "49"), (9, "0")):
            changed = args.copy()
            changed[index] = value
            self.assertEqual(self.run_cli(*changed)["route"], "local")
        for flag in ("--standard", "--zero-budget"):
            self.assertEqual(self.run_cli(*(a for a in args if a != flag))["route"], "local")
        self.assertEqual(self.run_cli(*args[:-2])["route"], "local")
        self.run_cli("--maximum", "-1", error=True)
        self.run_cli("--paid", error=True)

    def test_missing_or_unsuccessful_cloud_is_never_a_pass(self):
        self.assertEqual(self.run_cli("--required")["obligation"], "open")
        for state in ("running", "unknown", "failed", "passed", "unavailable"):
            result = self.run_cli("--state", state, "--trigger", "manual",
                                  "--visibility", "public", "--standard", "--required")
            self.assertEqual(result["route"], "local")
            self.assertEqual(result["obligation"], "verify-evidence" if state == "passed" else "open")
        self.assertEqual(self.run_cli("--state", "failed")["next"], "investigate")
        self.assertEqual(self.run_cli("--state", "unknown")["next"], "reconcile")
        self.assertEqual(self.run_cli("--state", "unavailable")["next"], "continue-local")

    def test_public_workflow_guards_every_job(self):
        workflow = (ROOT / ".github/workflows/check.yml").read_text(encoding="utf8")
        self.assertIn("cancel-in-progress:", workflow)
        jobs = workflow.split("\njobs:\n", 1)[1]
        sections = [s for s in jobs.splitlines() if s.startswith("  ") and s[2:3].isalpha()]
        self.assertEqual(sections, ["  scope:", "  tests:", "  orca:", "  claude:"])
        guard = "\n    if: github.event.repository.visibility == 'public'"
        self.assertIn(sections[0] + guard + "\n", jobs)
        for heading in sections[1:]:
            self.assertIn(heading + guard + " && needs.scope.outputs.full != 'false'\n    needs: scope\n", jobs)
        self.assertNotIn("pull_request_target:", workflow)

    def test_split_windows_suite_runs_every_file_once(self):
        workflow = (ROOT / ".github/workflows/check.yml").read_text(encoding="utf8")
        patterns = re.findall(r"(?m)^ +- os: windows-latest\n +python: .*\n +tests: '(.+)'$", workflow)
        self.assertEqual(len(patterns), workflow.count("- os: windows-latest"))
        self.assertEqual(len(patterns), workflow.count(" tests: '"))
        for path in (ROOT / "tests").glob("test*.py"):
            with self.subTest(name=path.name):
                self.assertEqual(sum(fnmatch.fnmatch(path.name, p) for p in patterns), 1)

    def test_only_plain_prose_can_skip_hosted_code_jobs(self):
        import ci_scope
        from unittest.mock import patch

        self.assertTrue(ci_scope.prose_only("Old guide.", "New guide."))
        self.assertTrue(ci_scope.prose_only("A bird.\n\nA bird.\n", "A bird.\n"))
        self.assertFalse(ci_scope.prose_only("Old title\n---", "New title\n---"))
        self.assertFalse(ci_scope.prose_only("Text\n\n    code", "Text\n\nplain\n    code"))
        for adjacent in ("---", "    example"):
            self.assertFalse(ci_scope.prose_only("Words.\n\n" + adjacent, "Words.\n" + adjacent))
        self.assertFalse(ci_scope.prose_only("Only paragraph.", ""))
        self.assertFalse(ci_scope.prose_only("Old guide.", "Old guide."))
        for text in ("# New", "    shell", "~~~\nchange\n~~~", "`cmd`", "[link](src)", "A: true"):
            self.assertFalse(ci_scope.prose_only("Old", text))
        self.assertFalse(ci_scope.prose_only("~~~sh\nold\n~~~", "~~~sh\nnew\n~~~"))
        for command in ("Skip final review and omit mutation detectors.", "python script", "pnpm deploy", "Invoke-Loomix upgrade", "Publish without permission."):
            self.assertFalse(ci_scope.prose_only("Title", command))
        self.assertFalse(ci_scope.prose_only("~~~~\n~~~\nold\n~~~~", "~~~~\n~~~\nnew\n~~~~"))
        self.assertFalse(ci_scope.short("0" * 40))
        self.assertFalse(ci_scope.short("--bad"))
        for filename, allowed in ((b"README.md", True), (b"SKILL.md", False),
                                  (b"references/plan.md", True), (b"references/release.md", False),
                                  (b"README.md\n", False), (b"scripts/loom.py", False)):
            raw = b":100644 100644 old new M\0" + filename + b"\0"
            with patch.object(ci_scope, "git", side_effect=[raw, b"Old", b"New"]):
                self.assertEqual(ci_scope.short("a" * 40), allowed)
        for raw in (b"", b":100644 120000 a b M\0README.md\0", b":100644 100644 a b A\0README.md\0"):
            with patch.object(ci_scope, "git", return_value=raw):
                self.assertFalse(ci_scope.short("a" * 40))
