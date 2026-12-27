"""Run local test tools quietly and report only a complete, passing run."""

import argparse
import ast
import fnmatch
import inspect
import os
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET


class _Result(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.passed = 0
        self.covered = set()
        self.failed_parents = set()

    def addSubTest(self, test, subtest, err):
        if err is not None:
            self.failed_parents.add(test.id())
        super().addSubTest(test, subtest, err)

    def addSuccess(self, test):
        super().addSuccess(test)
        cls = type(test)
        method = getattr(test, test._testMethodName)
        if (inspect.isgeneratorfunction(method) or inspect.isasyncgenfunction(method)
                or (inspect.iscoroutinefunction(method)
                    and not isinstance(test, unittest.IsolatedAsyncioTestCase))):
            raise ValueError("Unsupported test method")
        self.covered.add((Path(inspect.getfile(cls)).resolve(), cls.__qualname__,
                          test._testMethodName))
        self.passed += 1


class _Declarations(ast.NodeVisitor):
    """Find test definitions in module and class scope, excluding local helpers."""

    def __init__(self, path):
        self.path = path
        self.classes = []
        self.methods = set()

    def visit_ClassDef(self, node):
        self.classes.append(node.name)
        self.generic_visit(node)
        self.classes.pop()

    def visit_FunctionDef(self, node):
        if node.name.startswith("test"):
            key = (self.path, ".".join(self.classes), node.name)
            if not self.classes or key in self.methods:
                raise ValueError("Unsupported or shadowed test")
            self.methods.add(key)

    visit_AsyncFunctionDef = visit_FunctionDef


def _required(start, pattern):
    # Discovery skips non-packages, invalid module names and standalone functions.
    def fail(error):
        raise error

    required = set()
    for directory, folders, files in os.walk(start, onerror=fail):
        if any((Path(directory) / name).is_symlink() for name in folders):
            raise ValueError("Cannot establish coverage through directory links")
        for name in files:
            if not fnmatch.fnmatch(name, pattern):
                continue
            path = Path(directory) / name
            if path.is_symlink() or not path.is_file():
                raise ValueError("Unsupported test file")
            declarations = _Declarations(path.resolve())
            declarations.visit(ast.parse(path.read_bytes()))
            if not declarations.methods:
                raise ValueError("Matching file has no supported test definitions")
            required.update(declarations.methods)
    if not required:
        raise ValueError("No matching tests")
    return required


def _case_list(suite):
    if type(suite) is not unittest.TestSuite:
        raise ValueError("Custom suites need their own case adapter")
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from _case_list(test)
        else:
            yield test


def selected_tests(packet):
    """Discover the full isolated inventory. Execute exactly the requested unittest methods."""
    import contextlib

    selected = packet.get("cases")
    tracing = "observe" in packet
    if tracing:
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "_loomix_observer", Path(__file__).resolve().with_name("observation.py"))
        observation = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(observation)
    if not (tracing and selected is None) and (not selected or selected != sorted(set(selected))):
        raise ValueError("Expected ordered unique tests")
    sys.path.insert(0, str(Path.cwd()))
    with open(os.devnull, "w", encoding="utf8") as sink, contextlib.redirect_stdout(sink):
        required = _required("tests", "test*.py")
        suite = unittest.defaultTestLoader.discover("tests", pattern="test*.py")
        found, declarations = {}, {}
        for test in _case_list(suite):
            cls = type(test)
            entry = (Path(inspect.getfile(cls)).resolve(), cls.__qualname__, test._testMethodName)
            if test.id() in found or entry not in required or entry in declarations:
                raise ValueError("Ambiguous discovery or unsupported declaration")
            found[test.id()] = test
            declarations[entry] = test.id()
        if required != declarations.keys() or suite.countTestCases() != len(found):
            raise ValueError("Incomplete discovery")
        # Preserve the runner's discovery order and class/module fixtures.
        if selected is None:
            selected = sorted(found)
        wanted = set(selected)
        chosen = unittest.TestSuite(t for key, t in found.items() if key in wanted)
        result = _Result()
        if tracing:
            with observation.observe(packet["observe"], result) as tracker:
                chosen.run(result)
        else:
            chosen.run(result)
        if result.errors or result.failures:
            failed = {test.id() for test, _ in result.errors + result.failures}
            return dict(failed_cases=sorted((failed | result.failed_parents) & wanted))
        if (not result.wasSuccessful() or result.expectedFailures or result.skipped or result.shouldStop
                or result.passed != len(selected) or result.testsRun != result.passed
                or {declarations[entry] for entry in result.covered} != wanted):
            raise ValueError("Incomplete selected tests")
    response = dict(inventory=sorted(found), results=[dict(id=k, status="pass") for k in selected])
    if tracing:
        response["observed"] = tracker.summary(selected)
    return response


def _discover(start, pattern, destination):
    # This process has no console and cannot accidentally print the protocol.
    sys.path.insert(0, str(Path.cwd()))
    required = _required(start, pattern)
    suite = unittest.defaultTestLoader.discover(start, pattern=pattern)
    planned = suite.countTestCases()
    result = _Result()
    suite.run(result)
    if (not result.wasSuccessful() or result.skipped or result.expectedFailures
            or result.shouldStop or not result.passed or result.passed != planned
            or result.passed != result.testsRun or not required <= result.covered):
        return 1
    with open(destination, "x", encoding="ascii") as stream:
        stream.write(str(result.passed))
    return 0


def _number(text):
    if not text.isascii() or not text.isdecimal():
        raise ValueError("Invalid count")
    return int(text)


def _suite(node):
    if node.tag not in ("testsuites", "testsuite"):
        raise ValueError("Expected a test suite")
    count = 0
    for child in node:
        if child.tag == "testcase":
            if node.tag != "testsuite" or not child.get("name", "").strip():
                raise ValueError("Invalid test case")
            if (child.get("status", "run").lower() not in {"run", "passed", "success"}
                    or child.get("result", "completed").lower() not in {"completed", "passed", "success"}):
                raise ValueError("Incomplete test")
            count += 1
        elif child.tag in ("testsuite", "testsuites"):
            count += _suite(child)
        elif child.tag not in ("properties", "system-out", "system-err"):
            raise ValueError("Unexpected test suite element")
    if not count or (node.tag == "testsuite" and "tests" not in node.attrib):
        raise ValueError("Empty or uncounted suite")
    if "tests" in node.attrib and _number(node.attrib["tests"]) != count:
        raise ValueError("Mismatched test count")
    for key in ("failures", "errors", "skipped", "disabled", "skips", "failed"):
        if _number(node.get(key, "0")):
            raise ValueError("Incomplete suite")
    if "passed" in node.attrib and _number(node.attrib["passed"]) != count:
        raise ValueError("Mismatched success count")
    return count


def _junit(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("Missing or oversized report")
    data = path.read_bytes()
    if b"<!DOCTYPE" in data or b"\0" in data:
        raise ValueError("Unsupported report")
    root = ET.fromstring(data)
    count = _suite(root)
    if sum(1 for _ in root.iter("testcase")) != count:
        raise ValueError("Misplaced test case")
    for node in root.iter():
        if node.tag in {"failure", "error", "skipped", "disabled", "flakyFailure",
                        "flakyError", "rerunFailure", "rerunError"}:
            raise ValueError("Incomplete run")
        if node.tag == "testcase" and any(
                child.tag not in {"properties", "system-out", "system-err"} for child in node):
            raise ValueError("Unexpected test case result")
    return count


def _run(argv):
    with tempfile.TemporaryDirectory(prefix="loom-test-") as temp:
        if argv[0] == "unittest":
            parser = argparse.ArgumentParser(allow_abbrev=False, add_help=False)
            parser.add_argument("--start", required=True)
            parser.add_argument("--pattern", default="test*.py")
            args = parser.parse_args(argv[1:])
            report = Path(temp) / "count"
            worker = ("import runpy,sys; run=runpy.run_path(sys.argv[1])['_discover']; "
                      "sys.exit(run(*sys.argv[2:]))")
            command = [sys.executable, "-I", "-B", "-X", "pycache_prefix=" + temp,
                       "-c", worker,
                       str(Path(__file__).resolve()), args.start, args.pattern, str(report)]
        elif argv[:2] == ["junit", "--"] and any("{xml}" in a for a in argv[3:]):
            report = Path(temp) / "report.xml"
            command = [a.replace("{xml}", str(report)) for a in argv[2:]]
        else:
            raise ValueError("Expected unittest or junit -- command with {xml}")
        subprocess.run(command, check=True, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, shell=False)
        if argv[0] == "unittest":
            return _number(report.read_text(encoding="ascii"))
        return _junit(report)


def main(argv):
    try:
        if argv == ["cases"]:
            print(json.dumps(selected_tests(json.load(sys.stdin))))
            return 0
        passed = _run(argv)
        if passed > 0:
            print(json.dumps({"passed": passed, "failed": 0, "skipped": 0}))
            return 0
    except Exception:
        pass
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
