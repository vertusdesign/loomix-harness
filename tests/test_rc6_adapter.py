"""Check actual execution in the full and selected Python adapters."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ADAPTER = Path(__file__).resolve().parents[1] / "scripts" / "adapter.py"
PYTHON = [sys.executable, "-I", "-B"]
SAMPLE = """import unittest
class Example(unittest.TestCase):
    def test_one(self): pass
"""


class AdapterProof(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "tests").mkdir()

    def check(self, source, *, passed=False):
        (self.root / "tests/test_sample.py").write_text(source, encoding="utf8")
        case = "test_sample.Example.test_one"
        for args in (["unittest", "--start", "tests"], ["cases"]):
            with self.subTest(command=args[0]):
                response = subprocess.run(
                    [*PYTHON, str(ADAPTER), *args], input=json.dumps({"cases": [case]}),
                    cwd=self.root, capture_output=True, text=True, timeout=20)
                self.assertEqual(response.stderr, "")
                if passed:
                    self.assertEqual(response.returncode, 0)
                    outcome = json.loads(response.stdout)
                    if args[0] == "cases":
                        self.assertEqual(outcome["results"], [{"id": case, "status": "pass"}])
                    else:
                        self.assertEqual(outcome, dict(passed=1, failed=0, skipped=0))
                else:
                    self.assertNotEqual(response.returncode, 0, response.stdout)
                    self.assertEqual(response.stdout, "")

    def test_success_without_running_body_hook_or_cleanup(self):
        for code in (
            SAMPLE.replace("pass", "self.fail()") + "    def _callTestMethod(self, method): pass",
            SAMPLE + "    def setUp(self): self.fail()\n    def _callSetUp(self): pass",
            SAMPLE + "    def tearDown(self): self.fail()\n    def _callTearDown(self): pass",
            SAMPLE + "    def setUp(self): self.addCleanup(self.fail)\n    def doCleanups(self): pass",
            SAMPLE + "    def setUp(self): self.addCleanup(self.fail)\n    def _callCleanup(self, fn): pass",
        ):
            with self.subTest(code=code):
                self.check(code)

    def test_duplicate_and_shadowed_declarations(self):
        for code in (
            SAMPLE + "def load_tests(loader, suite, pattern):\n"
                     "    return unittest.TestSuite([Example('test_one'), Example('test_one')])",
            SAMPLE + "    def test_two(self): pass\n    def id(self): return 'test_sample.Example.test_one'",
            SAMPLE.replace("pass", "self.fail()") + "    test_one = lambda self: None",
            SAMPLE + "    def setUp(self): self.fail()\n    def setUp(self): pass",
            SAMPLE + "def tearDownModule(): raise AssertionError()\ndef tearDownModule(): pass",
        ):
            with self.subTest(code=code):
                self.check(code)

    def test_reassigned_hooks_and_lost_shared_cleanup(self):
        for code in (
            SAMPLE.replace("pass", "self.fail()") + "    test_one = staticmethod(lambda: None)",
            SAMPLE + "    def setUp(self): self.fail()\n    setUp: object = staticmethod(lambda: None)",
            SAMPLE + "    @classmethod\n    def setUpClass(cls): cls.addClassCleanup(lambda: 1/0)\n"
                     "    @classmethod\n    def doClassCleanups(cls):\n"
                     "        cls._class_cleanups.clear()\n        super().doClassCleanups()",
            SAMPLE + "def setUpModule():\n    unittest.addModuleCleanup(lambda: 1/0)\n"
                     "    unittest.case._module_cleanups.clear()",
        ):
            with self.subTest(code=code):
                self.check(code)
        self.check(SAMPLE + "    @classmethod\n    def setUpClass(cls): cls.addClassCleanup(lambda: None)\n"
                   "def setUpModule(): unittest.addModuleCleanup(lambda: None)\n"
                   # Python 3.9.6 runs module cleanups only after this hook.
                   "def tearDownModule(): pass", passed=True)

    def test_discarded_coroutine_in_test_and_unmarked_wrapper(self):
        self.check(SAMPLE.replace("pass", "self.required()") + "    async def required(self): self.fail()")
        self.check("""import unittest
def wrapper(fn):
    def run(self): fn(self)
    return run
class Example(unittest.TestCase):
    @wrapper
    async def test_one(self): self.fail()
""")

    def test_real_dispatch_decorators_subtests_and_unrelated_warnings(self):
        self.check("""import unittest, warnings
from unittest.mock import patch
class Hooks:
    def setUp(self): self.ready = True
    def _callTestMethod(self, method): super()._callTestMethod(method)
class Example(Hooks, unittest.TestCase):
    @patch("os.getcwd", return_value="cwd")
    def test_one(self, cwd):
        warnings.warn("private", RuntimeWarning)
        self.addCleanup(self.assertTrue, self.ready)
        for i in range(3):
            with self.subTest(value=i): self.assertEqual(cwd(), "cwd")
""", passed=True)

    def test_junit_cannot_link_an_old_report(self):
        (self.root / "old.xml").write_text('<testsuite tests="1"><testcase name="old"/></testsuite>')
        response = subprocess.run(
            [*PYTHON, str(ADAPTER), "junit", "--", *PYTHON,
             "-c", "import os, sys; os.link('old.xml', sys.argv[1])", "{xml}"],
            cwd=self.root, capture_output=True, timeout=20)
        self.assertNotEqual(response.returncode, 0)
        self.assertFalse(response.stdout or response.stderr)
