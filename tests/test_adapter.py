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

    def test_one_file_of_a_package(self):
        folder = self.root / "tests/inner"
        folder.mkdir()
        for name in ("tests/__init__.py", "tests/inner/__init__.py", "src/store.py", "tests/inner/near.py"):
            (self.root / name).parent.mkdir(exist_ok=True)
            (self.root / name).write_text("value = 1\n", encoding="utf8")
        self.write("    def test_one(self):\n        from . import value\n        from .near import value\n"
                   "        import near, store, tests.inner\n", "inner/test_sample.py")
        self.write("    def test_bug(self): self.fail()\n")
        place = ("unittest", "--start", "tests/inner", "--pattern", "test_sample.py")
        self.invoke(*place, "--top", ".", passed=1)
        self.invoke(*place, "--top", "tests/inner")  # A relative import needs its package.
        self.invoke(*place, "--top", "src")
        # Helpers stay within reach in every folder up to the project. load_tests gets its pattern.
        (self.root / "tests/above.py").write_text("value = 1\n", encoding="utf8")
        (folder / "test_near.py").write_text(
            "import unittest, above\ndef load_tests(loader, tests, pattern):\n    assert pattern == 'test_near.py'\n"
            "    return tests\nclass Near(unittest.TestCase):\n    def test_near(self): pass\n", encoding="utf8")
        self.invoke("unittest", "--start", "tests/inner", "--top", ".", "--pattern", "test_near.py", passed=1)
        # The file of the same name below does not count for the one above.
        self.write("    def test_ok(self): pass\n")
        self.write("    def test_bug(self): self.fail()\n", "inner/test_sample.py")
        self.invoke("unittest", "--start", "tests", "--top", ".", "--pattern", "test_sample.py", passed=1)
        self.invoke("unittest", "--start", "tests", "--top", ".")
        for body in ("raise unittest.SkipTest('later')\n", "import missing\n", "def (\n"):
            (self.root / "tests/test_sample.py").write_text("import unittest\n" + body + "class A(unittest.TestCase):\n"
                                                            "    def test_a(self): pass\n", encoding="utf8")
            self.invoke("unittest", "--start", "tests", "--top", ".", "--pattern", "test_sample.py")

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
        self.selected()

    def selected(self, *, passed=False, observe=False):
        case = "test_sample.Example.test_one"
        packet = {"observe": {}} if observe else {"cases": [case]}
        run = subprocess.run([*PYTHON, "-S", str(ADAPTER), "cases"], cwd=self.root,
                             input=json.dumps(packet).encode(), capture_output=True, timeout=15)
        self.assertFalse(run.stderr)
        if passed:
            self.assertEqual(run.returncode, 0)
            data = json.loads(run.stdout)
            self.assertEqual(data["inventory"], [case])
            self.assertEqual(data["results"], [dict(id=case, status="pass")])
            if observe:
                self.assertIn(case, data["observed"])
        elif run.returncode:
            self.assertFalse(run.stdout)
        else:
            # Runtime failures can return case IDs for the incremental retry protocol.
            self.assertEqual(set(json.loads(run.stdout)), {"failed_cases"})

    def test_unfinished_fixtures_and_bodies_in_both_modes(self):
        for hook in (
                "    async def setUp(self): self.fail()",
                "    def tearDown(self): yield False",
                "    @classmethod\n    async def setUpClass(cls): pass",
                "    @classmethod\n    def tearDownClass(cls): yield False",
                "def setUpModule(): yield False",
                "async def tearDownModule(): pass",
                "    async def asyncSetUp(self): self.fail()",
                "    def __init__(self, *args):\n        super().__init__(*args)\n"
                "        self.setUp = self.pending\n    async def pending(self): self.fail()",
                "    def setUp(self): return False",
                "    import contextlib\n    @contextlib.contextmanager\n    def setUp(self): self.fail(); yield",
                "    import contextlib\n    @contextlib.asynccontextmanager\n    async def tearDown(self): yield",
                "    def setUp(self): raise RuntimeError('private')",
                "    def tearDown(self): raise unittest.SkipTest('private')",
                "    def setUp(self): return pending()\nasync def pending(): pass",
                "    def setUp(self): self.addCleanup(pending)\nasync def pending(): pass",
                "    def setUp(self): self.addClassCleanup(pending)\ndef pending(): yield False",
                "def setUpModule(): unittest.addModuleCleanup(pending)\nasync def pending(): pass"):
            with self.subTest(hook=hook):
                self.write("    def test_one(self): pass\n" + hook)
                self.invoke("unittest", "--start", "tests")
                self.selected()
        for body in ("return False", "return pending()", "yield True"):
            with self.subTest(body=body):
                self.write("    def test_one(self): " + body + "\nasync def pending(): pass")
                self.invoke("unittest", "--start", "tests")
                self.selected()

    def test_synchronous_wrapper_cannot_hide_async_test(self):
        self.write("""    @dropped
    async def test_one(self): self.fail()
""")
        path = self.root / "tests/test_sample.py"
        path.write_text("""from functools import wraps
def dropped(function):
    @wraps(function)
    def run(self): function(self)
    return run
""" + path.read_text())
        self.invoke("unittest", "--start", "tests")
        self.selected()

    def test_reused_cases_are_checked_before_selection(self):
        self.write("    def test_one(self): pass\n")
        for bad in ("    async def test_stale(self): pass",
                    "    def test_stale(self): yield True",
                    "    def test_stale(self): pass\n    async def setUp(self): pass"):
            with self.subTest(bad=bad):
                self.write(bad, "test_other.py")
                self.selected()
        self.selected(observe=True)

    def test_isolated_async_lifecycle(self):
        source = """import unittest
from pathlib import Path
events = []
def setUpModule():
    events.append('module')
    unittest.addModuleCleanup(lambda: Path('events').write_text(' '.join(events)))
def tearDownModule():
    events.append('end')
class Example(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        events.append(cls.__name__)
        cls.addClassCleanup(events.append, 'clean')
    def setUp(self):
        events.append('start')
    async def asyncSetUp(self):
        self.addAsyncCleanup(self.finish)
        events.append('before')
    async def test_one(self):
        events.append('test')
    async def asyncTearDown(self):
        events.append('after')
    def tearDown(self):
        events.append('stop')
    async def finish(self):
        events.append('done')
"""
        path = self.root / "tests/test_sample.py"
        path.write_text(source, encoding="utf8")
        for mode in ("unittest", "cases", "observe"):
            with self.subTest(mode=mode):
                if mode == "unittest":
                    self.invoke("unittest", "--start", "tests", passed=1)
                else:
                    self.selected(passed=True, observe=mode == "observe")
                events = self.root / "events"
                self.assertEqual(events.read_text(), "module Example start before test after stop done clean end")
                events.unlink()
        for bad in (source.replace("def setUp(", "async def setUp("),
                    source.replace("events.append('after')", "yield True"),
                    source.replace("events.append('test')", "return self.finish()"),
                    source.replace("events.append('before')", "self.fail('private')")):
            with self.subTest(bad=bad):
                path.write_text(bad, encoding="utf8")
                self.invoke("unittest", "--start", "tests")
                self.selected()

    def xml(self, xml, passed=None, code=0, arg="{xml}", expected=None):
        options = [] if expected is None else ["--expected-cases", expected]
        self.invoke("junit", *options, "--", *PYTHON, "-c", WRITER, arg, xml, str(code), passed=passed)

    def test_xml(self):
        self.xml(GOOD, passed=1)
        other = GOOD.replace('name="case"', 'classname="Other" name="case" status="run" result="completed"')
        self.xml('<testsuites tests="2">' + GOOD + other + '</testsuites>',
                 passed=2, arg="--junitxml={xml}")
        self.xml(GOOD.replace('/>', '><properties><property name="key" value="value"/></properties>'
                              '<system-out>private</system-out></testcase>'), passed=1)

    def test_ambiguous_xml(self):
        for attr in ('skipped="true"', 'disabled="1"', 'flaky="false"', 'status="skipped"', 'result="error"'):
            with self.subTest(attr=attr):
                self.xml(GOOD.replace("name=", attr + " name="))
        case = '<testcase classname="Other" name="case"/>'
        self.xml('<testsuite tests="2">' + case * 2 + '</testsuite>')
        self.xml('<testsuites tests="2">' + GOOD * 2 + '</testsuites>')
        self.xml(GOOD.replace("errors=", 'status="skipped" errors='))
        self.xml(GOOD.replace('/>', '><system-out><skipped/></system-out></testcase>'))
        self.xml(GOOD.replace('name="case"', 'name=" case"'))

    def test_independent_inventory(self):
        name = "tests/expected.json"
        inventory = self.root / name
        other = GOOD.replace('name="case"', 'classname="Other" name="case"')
        report = "<testsuites>" + GOOD + other + "</testsuites>"
        self.xml(report, expected=name)
        inventory.write_text('[["Other", "case"], ["", "case"]]')
        self.xml(report, expected=name, passed=2)
        self.xml(GOOD, expected=name)
        self.xml(report.replace('Other', 'Substitute'), expected=name)
        for rows in ([], [["", "case"]], [["", "case"], ["", "case"], ["Other", "case"]],
                     [["", "case"], ["Other", ""]], [["Other", "case"], "case"], [[1, "case"]]):
            with self.subTest(rows=rows):
                inventory.write_text(json.dumps(rows))
                self.xml(report, expected=name)
        inventory.write_text('[["", "missing"]]')
        rewrite = "import pathlib; pathlib.Path('tests/expected.json').write_text('[[\"\", \"case\"]]')\n"
        self.invoke("junit", "--expected-cases", name, "--", *PYTHON,
                    "-c", rewrite + WRITER, "{xml}", GOOD, "0")
        self.assertEqual(json.loads(inventory.read_text()), [["", "case"]])

    def test_inventory_when_the_folder_has_two_names(self):
        # Windows can report the current folder by its 8.3 name. A link reproduces that anywhere.
        with tempfile.TemporaryDirectory() as other:
            alias = Path(other) / "alias"
            inventory = self.root / "tests/expected.json"
            inventory.write_text('[["", "case"]]')
            try:
                alias.symlink_to(self.root, target_is_directory=True)
                (self.root / "tests/link.json").symlink_to(inventory)
            except OSError:
                self.skipTest("Links are unavailable")
            probe = ("import sys\nfrom pathlib import Path\nfrom unittest import mock\n"
                     "sys.path.insert(0, sys.argv[1])\nimport adapter\n"
                     "with mock.patch.object(Path, 'cwd', return_value=Path(sys.argv[2])):\n"
                     "    print(len(adapter._expected_cases(sys.argv[3])))\n")
            for name, accepted in (("tests/expected.json", True), ("tests/link.json", False),
                                   ("tests/../tests/expected.json", False), (str(inventory), False)):
                with self.subTest(name=name):
                    run = subprocess.run([*PYTHON, "-c", probe, str(ADAPTER.parent), str(alias), name],
                                         cwd=self.root, capture_output=True, text=True, timeout=15)
                    self.assertEqual((run.returncode == 0, run.stdout.strip()), (accepted, "1" if accepted else ""))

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

    def test_the_exit_code_names_the_kind_of_problem(self):
        def code(*args):
            run = subprocess.run([*PYTHON, str(ADAPTER), *args], cwd=self.root, capture_output=True, timeout=15)
            self.assertEqual((run.stdout, run.stderr), (b"", b""))
            return run.returncode
        unit = ("unittest", "--start", "tests")
        self.assertEqual(code(*unit), 22)
        for text, expected in (("    def test_x(self): self.fail()", 1),
                               ("    @unittest.skip('later')\n    def test_x(self): pass", 20),
                               ("    def test_x(self): sys.exit(21)", 1),
                               ("    def test_x(self): pass\nimport missing_module", 1), ("    def test_x(self) pass", 1)):
            with self.subTest(text=text):
                self.write(text)
                self.assertEqual(code(*unit), expected)
        self.assertEqual(code("junit", "--", "no-such-program-here", "{xml}"), 23)
        self.assertEqual(code("junit", "--", *PYTHON, "-c", "pass", "{xml}"), 24)
        self.assertEqual(code("junit", "--", *PYTHON, "-c", "raise SystemExit(24)", "{xml}"), 1)
        self.assertEqual(code("unknown"), 25)
