"""Run local test tools quietly and report only a complete, passing run."""

import argparse
import ast
import contextlib
import fnmatch
import functools
import gc
import importlib
import inspect
import os
import json
import math
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import unittest
import warnings
import xml.etree.ElementTree as ET


# The adapter stays silent on purpose. Its exit code names only a fixed category, never a test or its output.
REASONS = {
    1: "Some tests failed, a test file could not be loaded or the test program stopped",
    20: "Every test must pass. Some were skipped, expected to fail or did not finish",
    21: "This adapter runs methods of unittest classes, without replaced or shadowed tests. For pytest use the junit form",
    22: "No tests were found",
    23: "The test program was not found or could not start",
    24: "The test report is missing, incomplete or lists skipped tests",
    25: "The adapter arguments are wrong",
}


class _Refused(ValueError):
    """Carries one of the fixed codes above to the end of this process."""

    def __init__(self, code):
        super().__init__(REASONS[code])
        self.code = code


def _start(command, **streams):
    """Codes 20 to 25 of another program have their own meaning, so report only that it failed."""
    try:
        subprocess.run(command, check=True, stdin=subprocess.DEVNULL, shell=False, **streams)
    except subprocess.CalledProcessError as error:
        raise _Refused(1) from error
    except OSError as error:
        raise _Refused(23) from error


def direct(argv):
    """The command a person runs to see the output that this adapter hides."""
    index = next((i for i, a in enumerate(argv) if a.replace("\\", "/").endswith("scripts/adapter.py")), None)
    if index is None:
        return None
    args = argv[index + 1:]
    python = "python" if os.name == "nt" else "python3"
    if args[:1] == ["unittest"]:
        flags = {"--start": "-s", "--pattern": "-p", "--top": "-t"}
        return [python, "-B", "-m", "unittest", "discover", *(flags.get(a, a) for a in args[1:])]
    if args[:1] == ["node-test"]:
        return ["node", "--test", "--test-reporter=tap", *args[1:]]
    if args[:1] == ["cases"]:
        return [python, "-B", "-m", "unittest", "discover", "-s", "tests"]
    if args[:1] == ["swift"]:
        return ["swift", "test"]
    if "--" in args:
        return [a.replace("{xml}", "report.xml") for a in args[args.index("--") + 1:]]
    return None


class _Result(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.passed = 0
        self.covered = set()
        self.failed_parents = set()
        self.completed = set()

    def startTest(self, test):
        self.completed.clear()
        super().startTest(test)

    def addSubTest(self, test, subtest, err):
        if err is not None:
            self.failed_parents.add(test.id())
        super().addSubTest(test, subtest, err)

    def addSuccess(self, test):
        cls = type(test)
        # A custom dispatch path can claim success without running a body or hook.
        methods = ["setUp", test._testMethodName, "tearDown"]
        if isinstance(test, unittest.IsolatedAsyncioTestCase):
            methods.extend(("asyncSetUp", "asyncTearDown"))
        if test._cleanups or vars(test).get("_loomix_pending_cleanups") or any(
                (id(test if name in vars(test) else cls), name) not in self.completed
                for name in methods):
            self.stop()
            return
        super().addSuccess(test)
        self.covered.add((Path(inspect.getfile(cls)).resolve(), cls.__qualname__,
                          test._testMethodName))
        self.passed += 1


def _checked(function, *, allow_async=False, require_none=False, mark=None):
    """Check the declaration and the value actually returned, including by decorators."""
    asynchronous = inspect.iscoroutinefunction(function)
    original = inspect.unwrap(function)
    if (not callable(function) or any(inspect.isgeneratorfunction(fn) or inspect.isasyncgenfunction(fn)
                                      for fn in (original, function))
            or (asynchronous and not allow_async)
            or (inspect.iscoroutinefunction(original) and not asynchronous)):
        raise ValueError("Unsupported test or fixture")

    def completed(value):
        if inspect.iscoroutine(value) or inspect.isgenerator(value):
            value.close()
            raise ValueError("Unfinished test or fixture")
        if (inspect.isawaitable(value) or inspect.isasyncgen(value)
                or (require_none and value is not None)):
            raise ValueError("Unexpected test or fixture result")
        if mark is not None:
            mark()
        return value

    if asynchronous:
        @functools.wraps(function)
        async def run(*args, **kwargs):
            return completed(await function(*args, **kwargs))
    else:
        @functools.wraps(function)
        def run(*args, **kwargs):
            return completed(function(*args, **kwargs))
    return run


@contextlib.contextmanager
def _check_awaits():
    """A wrapper may discard an unfinished coroutine and return None."""
    pending = False
    original = warnings.showwarning

    def observe(message, category, *args, **kwargs):
        nonlocal pending
        if (issubclass(category, RuntimeWarning)
                and re.match("coroutine .* was never awaited", str(message))):
            pending = True
            return
        original(message, category, *args, **kwargs)

    with warnings.catch_warnings():
        warnings.filterwarnings("always", message="coroutine .* was never awaited", category=RuntimeWarning)
        warnings.showwarning = observe
        try:
            yield
            gc.collect()
            if pending:
                raise ValueError("Unawaited coroutine during testing")
        finally:
            warnings.showwarning = original


@contextlib.contextmanager
def _check_cleanups():
    # Register before discovery so even imports of addModuleCleanup use the guard.
    case = unittest.TestCase
    isolated_case = unittest.IsolatedAsyncioTestCase
    cleanup = case.addCleanup
    class_cleanup = vars(case)["addClassCleanup"]
    module_cleanup = unittest.addModuleCleanup
    shared = set()

    def tracked(function):
        token = object()
        shared.add(token)
        return _checked(function, mark=lambda: shared.remove(token))

    def add(test, function, /, *args, **kwargs):
        isolated = isinstance(test, isolated_case)
        # The runner pops callbacks before invoking them. An empty stack alone
        # does not prove a custom dispatcher actually completed the callback.
        pending = vars(test).setdefault("_loomix_pending_cleanups", set())
        token = object()
        checked = _checked(function, allow_async=isolated, mark=lambda: pending.remove(token))
        pending.add(token)
        return cleanup(test, checked, *args, **kwargs)

    def add_class(cls, function, /, *args, **kwargs):
        return class_cleanup.__func__(cls, tracked(function), *args, **kwargs)

    def add_module(function, /, *args, **kwargs):
        return module_cleanup(tracked(function), *args, **kwargs)

    try:
        case.addCleanup = add
        case.addClassCleanup = classmethod(add_class)
        unittest.addModuleCleanup = unittest.case.addModuleCleanup = add_module
        yield
        if shared:
            raise ValueError("Shared cleanup did not complete")
    finally:
        case.addCleanup = cleanup
        case.addClassCleanup = class_cleanup
        unittest.addModuleCleanup = unittest.case.addModuleCleanup = module_cleanup


class _Declarations(ast.NodeVisitor):
    """Find test definitions in module and class scope, excluding local helpers."""

    def __init__(self, path):
        self.path = path
        self.classes = []
        self.methods = set()

    def _direct_hooks(self, node, hooks):
        seen = set()
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if item.name in seen and item.name in hooks:
                    raise ValueError("Shadowed fixture")
                seen.add(item.name)
            elif isinstance(item, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and item.value is not None:
                for target in item.targets if isinstance(item, ast.Assign) else [item.target]:
                    for name in ast.walk(target):
                        if (isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store)
                                and name.id in seen and (name.id in hooks or name.id.startswith("test"))):
                            raise ValueError("Replaced test or fixture")

    def visit_Module(self, node):
        self._direct_hooks(node, ("setUpModule", "tearDownModule"))
        self.generic_visit(node)

    def visit_ClassDef(self, node):
        self._direct_hooks(node, ("setUp", "tearDown", "asyncSetUp", "asyncTearDown",
                                  "setUpClass", "tearDownClass"))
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


def _required(start, pattern, single=False):
    # Discovery skips non-packages, invalid module names and standalone functions.
    def fail(error):
        raise error

    required = set()
    for directory, folders, files in os.walk(start, onerror=fail):
        if single:
            folders.clear()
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
        raise _Refused(22)
    return required


def _case_list(suite):
    if type(suite) is not unittest.TestSuite:
        raise ValueError("Custom suites need their own case adapter")
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from _case_list(test)
        else:
            yield test


def _load(start, pattern, result, top=None, single=False):
    """Check the entire discovered inventory, including cases outside a selection."""
    if not single:
        suite = unittest.defaultTestLoader.discover(start, pattern=pattern, top_level_dir=top)
    else:  # Discovery would also take files of this name from folders below.
        name = (Path(start) / pattern).relative_to(top).with_suffix("")
        try:
            module = importlib.import_module(".".join(name.parts))
        except unittest.SkipTest:
            raise
        except Exception:
            raise _Refused(1) from None
        suite = unittest.defaultTestLoader.loadTestsFromModule(module, pattern=pattern)
    seen = set()
    identities = set()
    case_ids = set()

    def guard(owner, name, *, isolated=False, body=False):
        key = (id(owner), name)
        if key in seen:
            return
        seen.add(key)
        raw = inspect.getattr_static(owner, name, None)
        if raw is None and not body:
            return
        descriptor = isinstance(raw, (classmethod, staticmethod))
        function = raw.__func__ if descriptor else raw
        async_hook = name in ("asyncSetUp", "asyncTearDown")
        if async_hook and not (isolated and inspect.iscoroutinefunction(function)):
            raise ValueError("Unsupported async fixture")
        checked = _checked(function, allow_async=isolated and (body or async_hook), require_none=True,
                           mark=lambda: result.completed.add(key))
        setattr(owner, name, type(raw)(checked) if descriptor else checked)

    for test in _case_list(suite):
        cls = type(test)
        if cls is unittest.loader._FailedTest:
            raise _Refused(1)  # A test file could not be imported. The runner prints the reason.
        identity = (cls, test._testMethodName)
        case_id = test.id()
        if identity in identities or case_id in case_ids:
            raise ValueError("Repeated test case")
        identities.add(identity)
        case_ids.add(case_id)
        module = sys.modules[cls.__module__]
        isolated = isinstance(test, unittest.IsolatedAsyncioTestCase)
        for name in ("setUpModule", "tearDownModule"):
            guard(module, name)
        for name in ("setUpClass", "tearDownClass"):
            guard(cls, name)
        for name in ("setUp", "tearDown", "asyncSetUp", "asyncTearDown", test._testMethodName):
            # A case constructor may have replaced a method on just this instance.
            owner = test if name in vars(test) else cls
            guard(owner, name, isolated=isolated, body=name == test._testMethodName)
    return suite


@_check_cleanups()
def selected_tests(packet):
    """Discover the full isolated inventory. Execute exactly the requested unittest methods."""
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
    with open(os.devnull, "w", encoding="utf8") as sink, contextlib.redirect_stdout(sink), \
            contextlib.redirect_stderr(sink), _check_awaits():
        required = _required("tests", "test*.py")
        result = _Result()
        suite = _load("tests", "test*.py", result)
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
        if tracing:
            with observation.observe(packet["observe"], result) as tracker:
                chosen.run(result)
        else:
            chosen.run(result)
        if result.errors or result.failures:
            failed = {test.id() for test, _ in result.errors + result.failures}
            return dict(failed_cases=sorted((failed | result.failed_parents) & wanted))
        if result.expectedFailures or result.skipped:
            raise _Refused(20)
        if (not result.wasSuccessful() or result.shouldStop
                or result.passed != len(selected) or result.testsRun != result.passed
                or {declarations[entry] for entry in result.covered} != wanted):
            raise ValueError("Incomplete selected tests")
    response = dict(inventory=sorted(found), results=[dict(id=k, status="pass") for k in selected])
    if tracing:
        response["observed"] = tracker.summary(selected)
    return response


@_check_awaits()
@_check_cleanups()
def _discover(start, pattern, destination, top=None):
    # This process has no console and cannot accidentally print the protocol.
    root = Path.cwd()
    sys.path.insert(0, str(root))
    if top is not None:
        sys.path.insert(0, str(root / top))
    # Python runs isolated here and ignores PYTHONPATH. Look last where projects usually keep their code.
    folder = Path(os.path.abspath(start))  # Windows resolves a short temporary name to another path.
    sys.path.extend(str(path) for base in (folder, *folder.parents) if base == root or root in base.parents
                    for path in (base, base / "src") if path.is_dir() and str(path) not in sys.path)
    try:
        single = top is not None and pattern.endswith(".py") and not set(pattern) & set("*?[")
        required = _required(start, pattern, single)
        result = _Result()
        suite = _load(start, pattern, result, top, single)
    except unittest.SkipTest:
        return 20
    except _Refused as error:
        return error.code
    except FileNotFoundError:
        return 22
    except SyntaxError:
        return 1
    except ValueError:
        return 21
    planned = suite.countTestCases()
    suite.run(result)
    if (not result.wasSuccessful() or result.skipped or result.expectedFailures
            or result.shouldStop or not result.passed or result.passed != planned
            or result.passed != result.testsRun or not required <= result.covered):
        return 1 if result.errors or result.failures else 20 if result.skipped or result.expectedFailures else 21
    with open(destination, "x", encoding="ascii") as stream:
        stream.write(str(result.passed))
    return 0


def _number(text):
    if not text.isascii() or not text.isdecimal():
        raise ValueError("Invalid count")
    return int(text)


def _suite(node, *, allow_zero=False):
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
            count += _suite(child, allow_zero=allow_zero)
        elif child.tag not in ("properties", "system-out", "system-err"):
            raise ValueError("Unexpected test suite element")
    if (not count and not allow_zero) or (node.tag == "testsuite" and "tests" not in node.attrib):
        raise ValueError("Empty or uncounted suite")
    if "tests" in node.attrib and _number(node.attrib["tests"]) != count:
        raise ValueError("Mismatched test count")
    for key in ("failures", "errors", "skipped", "disabled", "skips", "failed"):
        if _number(node.get(key, "0")):
            raise ValueError("Incomplete suite")
    if "passed" in node.attrib and _number(node.attrib["passed"]) != count:
        raise ValueError("Mismatched success count")
    return count


def _swift_suite(root, engine):
    """SwiftPM 6 writes a counted suite even for an engine with no tests."""
    if root.tag != "testsuites" or root.attrib or len(root) != 1 or root[0].tag != "testsuite":
        raise ValueError("Unexpected SwiftPM report")
    suite = root[0]
    fields = {"name", "errors", "failures", "tests", "time"}
    if engine == "swift-testing":
        fields.add("skipped")
    if suite.get("name") != "TestResults" or suite.attrib.keys() != fields:
        raise ValueError("Wrong Swift test engine")
    for node in root.iter():
        if (node.text or "").strip() or (node.tail or "").strip():
            raise ValueError("Unexpected Swift test data")
        if node is not root:
            # Swift Testing can omit timing when a test did not finish.
            duration = float(node.get("time", "nan"))
            if not math.isfinite(duration) or duration < 0:
                raise ValueError("Missing Swift test duration")
    seen = set()
    for case in suite:
        identity = (case.get("classname", "").strip(), case.get("name", "").strip())
        if (case.tag != "testcase" or len(case) or not all(identity) or identity in seen
                or case.attrib.keys() != {"classname", "name", "time"}):
            raise ValueError("Incomplete Swift test")
        seen.add(identity)


def _identity(fields):
    if (not isinstance(fields, list) or len(fields) != 2 or not fields[1]
            or any(not isinstance(s, str) or s != s.strip() for s in fields)):
        raise ValueError("Invalid test identity")
    return tuple(fields)


def _expected_cases(name):
    """Read the independent inventory before the producer gets a chance to run."""
    path = Path(name)
    # Resolve both sides. Windows may report the current folder by its 8.3 name.
    if path.anchor or path.resolve(strict=True) != Path.cwd().resolve(strict=True) / path:
        raise ValueError("Expected a project-relative inventory")
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > 16 * 1024 * 1024:
        raise ValueError("Missing or oversized inventory")
    rows = json.loads(path.read_text(encoding="utf8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty inventory")
    cases = {_identity(row) for row in rows}
    if len(cases) != len(rows):
        raise ValueError("Repeated expected test")
    return cases


def _junit_cases(root):
    """Accept a bounded JUnit dialect. Unknown outcome attributes can hide skips."""
    suite_fields = {"name", "id", "package", "hostname", "timestamp", "time", "file",
                    "assertions", "tests", "errors", "failures", "skipped", "disabled",
                    "skips", "failed", "passed"}
    case_fields = {"name", "classname", "file", "line", "time", "assertions", "status", "result"}
    seen = set()
    for node in root.iter():
        if ((node.tail or "").strip() or ((node.text or "").strip()
                and node.tag not in {"property", "system-out", "system-err"})):
            raise ValueError("Unexpected JUnit data")
        if node.tag in {"testsuites", "testsuite"}:
            if node.attrib.keys() - suite_fields:
                raise ValueError("Unknown suite attributes")
        elif node.tag == "testcase":
            identity = _identity([node.get("classname", ""), node.get("name")])
            if node.attrib.keys() - case_fields or identity in seen:
                raise ValueError("Unknown attributes or duplicate test")
            seen.add(identity)
        elif node.tag == "properties":
            if node.attrib or any(child.tag != "property" for child in node):
                raise ValueError("Unexpected properties")
        elif node.tag == "property":
            if len(node) or node.attrib.keys() - {"name", "value"}:
                raise ValueError("Unexpected property")
        elif node.tag not in {"system-out", "system-err"} or len(node) or node.attrib:
            raise ValueError("Unexpected JUnit element")
    return seen


def _junit(path, *, swift=None, expected=None):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_size > 16 * 1024 * 1024):
        raise ValueError("Missing or oversized report")
    data = path.read_bytes()
    if b"<!DOCTYPE" in data or b"\0" in data:
        raise ValueError("Unsupported report")
    root = ET.fromstring(data)
    if swift:
        _swift_suite(root, swift)
    else:
        cases = _junit_cases(root)
        if expected is not None and cases != expected:
            raise ValueError("Run differs from the expected inventory")
    count = _suite(root, allow_zero=swift is not None)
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


def _build_jobs(ceiling):
    if ceiling == 1:
        return 1
    # Isolated adapter runs have no sibling imports on sys.path.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        import resources
        capacity = resources.ready(Path.cwd(), {})["available_workers"]
    finally:
        sys.path.pop(0)
    return max(1, min(ceiling, capacity))


def _swift_incomplete(log):
    # Strip terminal colors before checking XCTest summaries and Swift Testing events.
    clean = re.sub(rb"\x1b\[[0-9;]*m", b"", log)
    for line in clean.splitlines():
        if re.match(rb"^\s*Executed \d+ tests?\b", line):
            if re.search(rb"\b(?:skipped|cancelled|expected failures?)\b", line, re.I):
                return True
        # Names are free text. Result words after the name are significant.
        event = re.sub(rb"'[^']*'|\"[^\"]*\"", b"NAME", line)
        if re.search(rb"\.swift:\d+(?::\d+)?:\s*(?:Test )?(?:skipped|cancelled|known issue|expected failure)\b",
                     event, re.I):
            return True
        if not re.match(rb"^\s*(?:[^\w\s]+\s*)?(?:Test|Suite)\b", line):
            continue
        if re.search(rb"\b(?:skipped|cancelled|failed|known issues?|expected failures?)\b(?!\()", event, re.I):
            return True
    return False


def _swift(report, ceiling=1):
    if "_SWIFTPM_SKIP_TESTS_LIST" in os.environ:
        raise ValueError("Remove the SwiftPM skip override")
    # Parallel mode emits XCTest XML. Verbose mode exposes XCTSkip, which
    # SwiftPM can otherwise record as a passing case in that XML.
    command = ["swift", "test", "--enable-xctest", "--enable-swift-testing",
               "--parallel", "--num-workers", "1", "--jobs", str(_build_jobs(ceiling)), "--verbose",
               "--xunit-output", str(report)]
    with tempfile.TemporaryFile() as stream:
        _start(command, stdout=stream, stderr=subprocess.STDOUT)
        stream.seek(0)
        limit = 16 * 1024 * 1024
        log = stream.read(limit + 1)
    if len(log) > limit or _swift_incomplete(log):
        raise ValueError("Incomplete Swift run")
    xctest = _junit(report, swift="xctest")
    testing = _junit(report.with_name("report-swift-testing.xml"), swift="swift-testing")
    passed = re.findall(rb"^Test Case '[^\r\n]+' passed \(", log, re.M)
    totals = re.findall(rb"Test run with ([0-9]+) tests?(?: in [0-9]+ suites?)? passed after ", log)
    if (xctest + testing == 0 or len(passed) != xctest or len(totals) != 1
            or int(totals[0]) != testing):
        raise ValueError("Swift test output disagrees with the reports")
    return xctest + testing


def _node(name):
    if (not re.fullmatch(r"[\w./-]+\.(?:test|spec)\.[mc]?js", name)
            or name.startswith(("-", "/")) or ".." in Path(name).parts):
        raise ValueError("Expected one relative Node test")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        import check_inputs
        node = check_inputs.launcher(Path.cwd(), "node")
    except ValueError:
        raise _Refused(23) from None
    finally:
        sys.path.pop(0)
    output = subprocess.run([node, "--test", "--test-reporter=tap", name], check=True,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    totals = re.findall(rb"^# (tests|pass|fail|skipped|todo|cancelled) (\d+)\r?$", output.stdout, re.M)
    # Node can count an empty test file itself as a passing test.
    cases = re.findall(rb"^ok [0-9]+ - (.+?)\r?$", output.stdout, re.M)
    if all(Path(os.fsdecode(case)).name == Path(name).name for case in cases):
        raise _Refused(20 if re.search(rb"^# (?:skipped|todo) [1-9]", output.stdout, re.M) else 22)
    numbers = {k: int(v) for k, v in totals}
    if (len(totals) != 6 or not numbers.get(b"tests") or numbers.get(b"tests") != numbers.get(b"pass")
            or any(numbers.get(k) != 0 for k in (b"fail", b"skipped", b"todo", b"cancelled"))):
        raise _Refused(20)
    return numbers[b"pass"]


def _run(argv):
    if len(argv) == 2 and argv[0] == "node-test":
        return _node(argv[1])
    with tempfile.TemporaryDirectory(prefix="loom-test-") as temp:
        expected = None
        if argv[0] == "unittest":
            parser = argparse.ArgumentParser(allow_abbrev=False, add_help=False)
            parser.add_argument("--start", required=True)
            parser.add_argument("--pattern", default="test*.py")
            parser.add_argument("--top")
            args = parser.parse_args(argv[1:])
            if args.top is not None and Path(args.top) not in (Path(args.start), *Path(args.start).parents):
                raise _Refused(25)
            report = Path(temp) / "count"
            worker = ("import runpy,sys; run=runpy.run_path(sys.argv[1])['_discover']; "
                      "sys.exit(run(*sys.argv[2:]))")
            command = [sys.executable, "-I", "-B", "-X", "pycache_prefix=" + temp,
                       "-c", worker,
                       str(Path(__file__).resolve()), args.start, args.pattern, str(report),
                       *([args.top] if args.top is not None else [])]
        elif argv == ["swift"] or (len(argv) == 3 and argv[:2] == ["swift", "--build-jobs"]
                                   and argv[2] in ("1", "2", "3", "4")):
            return _swift(Path(temp) / "report.xml", int(argv[-1]) if len(argv) == 3 else 1)
        elif argv[:1] == ["junit"]:
            args = argv[1:]
            if len(args) >= 2 and args[0] == "--expected-cases":
                expected = _expected_cases(args[1])
                args = args[2:]
            if args[:1] != ["--"] or not any("{xml}" in a for a in args[2:]):
                raise _Refused(25)
            report = Path(temp) / "report.xml"
            command = [a.replace("{xml}", str(report)) for a in args[1:]]
        else:
            raise _Refused(25)
        try:
            _start(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except _Refused as error:
            code = getattr(error.__cause__, "returncode", 1)
            # This adapter's own runner is the exception. It ends with one of the fixed codes.
            raise _Refused(code if argv[0] == "unittest" and code in REASONS else error.code) from None
        if argv[0] == "unittest":
            if not report.is_file():
                raise _Refused(21)
            return _number(report.read_text(encoding="ascii"))
        return _junit(report, expected=expected)


def main(argv):
    try:
        if argv == ["cases"]:
            # -B prevents writes but can still load stale timestamp-based bytecode.
            prefix = sys.pycache_prefix
            try:
                with tempfile.TemporaryDirectory(prefix="loom-cases-") as temp:
                    sys.pycache_prefix = temp
                    response = selected_tests(json.load(sys.stdin))
            finally:
                sys.pycache_prefix = prefix
            print(json.dumps(response))
            return 0
        passed = _run(argv)
        if passed > 0:
            print(json.dumps({"passed": passed, "failed": 0, "skipped": 0}))
            return 0
        return 22
    except _Refused as error:
        return error.code
    except (ValueError, OSError, ET.ParseError):
        return 21 if argv == ["cases"] else 24
    except Exception:
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
