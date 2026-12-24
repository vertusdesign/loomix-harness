"""Exercise the adapter as an external client with synthetic projects."""

import json
import os
import py_compile
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ADAPTER = Path(__file__).resolve().parents[1] / "scripts" / "adapter.py"
PYTHON = [sys.executable, "-I", "-B"]
GOOD = '<testsuite tests="1" errors="0"><testcase name="case"/></testsuite>'
WRITER = """
import pathlib, sys
print("private")
print("private", file=sys.stderr)
path = pathlib.Path(sys.argv[1].split("=", 1)[-1])
assert not path.exists()
path.write_text(sys.argv[2], encoding="utf8")
sys.exit(int(sys.argv[3]))
"""


class AdapterTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="adapter case ")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "tests").mkdir()

    def invoke(self, *args, passed=None):
        run = subprocess.run([*PYTHON, str(ADAPTER), *args], cwd=self.root,
                             capture_output=True, timeout=15)
        self.assertFalse(run.stderr)
        if passed is None:
            self.assertNotEqual(run.returncode, 0)
            self.assertFalse(run.stdout)
        else:
            self.assertEqual(run.returncode, 0)
            self.assertEqual(json.loads(run.stdout), dict(passed=passed, failed=0, skipped=0))

    def write(self, text, name="test_sample.py"):
        (self.root / "tests" / name).write_text(
            "import unittest, sys, os\nprint('private')\nprint('private', file=sys.stderr)\n"
            "class Example(unittest.TestCase):\n" + text, encoding="utf8")

    def test_discovery(self):
        self.write("    def test_one(self):\n        self.assertTrue(sys.flags.isolated)\n"
                   "        os.write(1,b'private')\n    def test_two(self): pass\n")
        self.write("    def test_alt(self): pass\n", "alt.py")
        self.invoke("unittest", "--start", "tests", passed=2)
        self.invoke("unittest", "--start", "tests", "--pattern", "alt*.py", passed=1)

    def test_unfinished_or_failed(self):
        command = ("unittest", "--start", "tests")
        self.invoke(*command)
        for text in ["    @unittest.expectedFailure\n    def test_x(self): self.fail()",
                     "    @unittest.expectedFailure\n    def test_x(self): pass",
                     "    def test_x(self): self.skipTest('private')",
                     "    def test_x(self): raise RuntimeError('private')",
                     "    def test_x(self): self.fail('private')",
                     "    def test_x(self): os._exit(0)"]:
            with self.subTest(text=text):
                self.write("    def test_ok(self): pass\n" + text)
                self.invoke(*command)

    def test_incomplete_suite(self):
        self.write("    def test_ok(self): pass\n"
                   "class Partial(unittest.TestSuite):\n"
                   "    def countTestCases(self): return 2\n"
                   "def load_tests(loader, tests, pattern): return Partial(tests)\n")
        self.invoke("unittest", "--start", "tests")

    def test_unsupported_file(self):
        self.write("    def test_ok(self): pass\n", "test_good.py")
        (self.root / "tests/test_bad.py").write_text("def test_bug(): assert False\n")
        self.invoke("unittest", "--start", "tests")
        self.invoke("unittest", "--start", "tests", "--pattern", "test_good.py", passed=1)

    def test_mixed_cases(self):
        for extra in ("def test_bug(): assert False",
                      "class TestOops:\n    def test_bug(self): assert False",
                      "    async def test_bug(self): self.fail()",
                      "    def test_bug(self): yield False",
                      "    def test_ok(self): pass",
                      "    def test_bug(self): self.fail()\n"
                      "def load_tests(loader, tests, pattern):\n"
                      "    return unittest.TestSuite([Example('test_ok')])"):
            with self.subTest(extra=extra):
                self.write("    def test_ok(self): pass\n" + extra)
                self.invoke("unittest", "--start", "tests")

    def test_nested_discovery(self):
        self.write("    def test_ok(self): pass\n")
        folder = self.root / "tests/other"
        folder.mkdir()
        self.write("    def test_bug(self): self.fail()\n", "other/test_bad.py")
        self.invoke("unittest", "--start", "tests")
        (folder / "__init__.py").touch()
        self.write("    def test_good(self): pass\n", "other/test_bad.py")
        self.invoke("unittest", "--start", "tests", passed=2)

    def test_stale_bytecode(self):
        self.write("    def test_one(self): self.assertTrue(True)\n")
        path = self.root / "tests/test_sample.py"
        before = path.stat()
        py_compile.compile(str(path), doraise=True,
                           invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
        self.write("    def test_one(self): self.assertTrue(None)\n")
        self.assertEqual(path.stat().st_size, before.st_size)
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
        self.invoke("unittest", "--start", "tests")

    def xml(self, xml, passed=None, code=0, arg="{xml}"):
        self.invoke("junit", "--", *PYTHON, "-c", WRITER, arg, xml, str(code), passed=passed)

    def test_xml(self):
        self.xml(GOOD, passed=1)
        self.xml('<testsuites tests="2">' + GOOD * 2 + '</testsuites>',
                 passed=2, arg="--junitxml={xml}")

    def test_bad_xml(self):
        for xml in ("", GOOD[:-1], "<testsuite tests='0'/>", GOOD.replace('"1"', '"2"'),
                    GOOD.replace('errors="0"', 'skipped="1"'),
                    GOOD.replace('name=', 'status="notrun" name='),
                    '<testsuites tests="2">' + GOOD + '</testsuites>',
                    GOOD.replace("/>", "><failure/></testcase>"),
                    GOOD.replace("/>", "><skipped/></testcase>"),
                    GOOD.replace("/>", "><error/></testcase>")):
            with self.subTest(xml=xml):
                self.xml(xml)

    def test_missing_output_and_failed_process(self):
        self.xml(GOOD, code=1)
        self.invoke("junit", "--", *PYTHON, "-c", "print('private')", "{xml}")
        self.invoke("junit", "--", *PYTHON, "-c", "print('private')")
