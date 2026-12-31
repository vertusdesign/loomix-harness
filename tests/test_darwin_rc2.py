"""Exercise Darwin observations and both SwiftPM test engines in isolation."""

from contextlib import redirect_stderr, redirect_stdout
import ctypes as ct
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import adapter
import resources
import workarea
import worker


class DarwinTests(unittest.TestCase):
    def test_provenance_is_the_only_accepted_darwin_attribute(self):
        marker = b"com.apple.provenance\0"
        host = SimpleNamespace(name="posix", fsencode=os.fsencode)
        for names in (b"", marker, b"com.apple.quarantine\0", b"user.note\0" + marker,
                      marker + b"user.note\0", marker[:-1], marker + b"\0", marker.upper(),
                      None, b"\0", b"com.apple.provenanceX"):
            def listing(path, buf, capacity, flags):
                self.assertEqual((path, flags), (b"example", 1))
                if names is None or (capacity and capacity < len(names)):
                    return -1
                if capacity:
                    ct.memmove(buf, names, len(names))
                return len(names)

            api = SimpleNamespace(listxattr=Mock(side_effect=listing))
            with self.subTest(names=names), patch.object(workarea, "os", host), \
                    patch.object(workarea, "sys", SimpleNamespace(platform="darwin")), \
                    patch.object(ct, "CDLL", return_value=api):
                self.assertEqual(workarea.plain_content("example"), names in (b"", marker))

    def test_posix_does_not_inherit_a_darwin_exception(self):
        host = SimpleNamespace(name="posix", listxattr=Mock(return_value=["com.apple.provenance"]))
        with patch.object(workarea, "os", host), patch.object(workarea, "sys", SimpleNamespace(platform="linux")):
            self.assertFalse(workarea.plain_content("example"))
        host.listxattr.assert_called_once_with("example", follow_symlinks=False)

    @unittest.skipUnless(sys.platform == "darwin", "Native Darwin probes")
    def test_native_user_data_prevents_cleanup(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "example"
            path.write_bytes(b"tracked")
            self.assertTrue(workarea.plain_content(path))
            subprocess.run(["/usr/bin/xattr", "-w", "org.example.private", "value", str(path)], check=True)
            self.assertFalse(workarea.plain_content(path))
            with self.assertRaisesRegex(ValueError, "extended file data"):
                workarea.snapshot(Path(folder))
            self.assertEqual(path.read_bytes(), b"tracked")
        self.assertGreaterEqual(resources._ram(), 0)

    def ram(self, level=37, free=88, total=18 * 1024, bad_size=False):
        counters = {b"hw.memsize": total * resources.MIB, b"kern.memorystatus_level": level,
                    b"vm.page_free_count": free * 64}

        def query(key, value, size, new, count):
            self.assertEqual((new, count), (None, 0))
            if counters[key] is None:
                return -1
            value._obj.value = counters[key]
            size._obj.value = 2 if bad_size else (8 if key == b"hw.memsize" else 4)
            return 0

        api = SimpleNamespace(sysctlbyname=Mock(side_effect=query))
        host = SimpleNamespace(name="posix", sysconf=lambda name: 16384)
        with patch.object(resources, "sys", SimpleNamespace(platform="darwin")), \
                patch.object(resources, "os", host), patch.object(ct, "CDLL", return_value=api):
            return resources._read(resources._ram)

    def test_kernel_estimate_supersedes_free_pages_without_adding_them_twice(self):
        self.assertEqual(self.ram(), 18 * 1024 * 37 // 100)
        self.assertEqual(self.ram(level=0), 0)
        self.assertEqual(self.ram(level=None), 88)

    def test_bad_memory_readings_do_not_unlock_workers(self):
        for mib in (self.ram(level=101), self.ram(total=0), self.ram(bad_size=True),
                    self.ram(level=None, free=30000)):
            view = dict(cpu_count=12, cpu_busy_percent=1, disk_mib=40000, ram_mib=mib)
            self.assertEqual(resources._capacity({}, view, []), 1)
            with self.assertRaisesRegex(ValueError, "ram_mib"):
                resources._capacity({"ram_mib_per_worker": 512}, view, [])


def report(testing=False, empty=False):
    skipped = ' skipped="0"' if testing else ""
    name = "verify()" if testing else "testVerify"
    case = "" if empty else f'<testcase classname="Example" name="{name}" time="0.01"/>'
    return (f'<testsuites><testsuite name="TestResults" errors="0" failures="0" tests="{int(not empty)}"'
            f' time="0.01"{skipped}>{case}</testsuite></testsuites>')


XCTEST = "Test Case '-[Example testVerify]' passed (0.01 seconds).\n"
SWIFT = "✔ Test run with 1 test in 0 suites passed after 0.001 seconds.\n"


class SwiftTests(unittest.TestCase):
    def invoke(self, xctest=report(), swift=report(True), log=XCTEST + SWIFT, count=None, fail=False):
        def run(command, **opts):
            self.assertEqual(command[:2], ["swift", "test"])
            for flag in ("--parallel", "--verbose", "--enable-swift-testing", "--enable-xctest"):
                self.assertIn(flag, command)
            for flag in ("--jobs", "--num-workers"):
                self.assertEqual(command[command.index(flag) + 1], "1")
            self.assertIs(opts["shell"], False)
            self.assertIs(opts["check"], True)
            self.assertEqual(opts["stdin"], subprocess.DEVNULL)
            self.assertEqual(opts["stderr"], subprocess.STDOUT)
            opts["stdout"].write(("private\n" + log).encode())
            path = Path(command[command.index("--xunit-output") + 1])
            if xctest is not None:
                path.write_text(xctest, encoding="utf8")
            if swift is not None:
                path.with_name(path.stem + "-swift-testing.xml").write_text(swift, encoding="utf8")
            if fail:
                raise subprocess.CalledProcessError(1, command)

        out, err = StringIO(), StringIO()
        with patch.object(subprocess, "run", side_effect=run) as runner, \
                redirect_stdout(out), redirect_stderr(err):
            status = adapter.main(["swift"])
        runner.assert_called_once()
        self.assertEqual(err.getvalue(), "")
        if count is None:
            self.assertEqual((status, out.getvalue()), (1 if fail else 24, ""))
        else:
            self.assertEqual(status, 0)
            self.assertEqual(json.loads(out.getvalue()), dict(passed=count, failed=0, skipped=0))

    def test_individual_engines_and_mixed_results(self):
        self.invoke(count=2)
        self.invoke(xctest=report(empty=True), log=SWIFT, count=1)
        self.invoke(swift=report(True, True), log=XCTEST + "Test run with 0 tests passed after 0.1 seconds.", count=1)

    def test_status_words_in_app_output_and_test_names(self):
        self.invoke(log=XCTEST + '◇ Test "Example: cancelled upload is retried" started.\nApp: skipped unused frame\nframe skipped\n'
                    + '✔ Test "Example: cancelled upload is retried" passed after 0.010 seconds.\n' + SWIFT, count=2)
        for name in ('cancelled()', '"Demo.swift:33: skipped"'):
            self.invoke(log=XCTEST + f"✔ Test {name} passed after 0.001 seconds.\n" + SWIFT, count=2)
        for row in ('↷ Test "upload" skipped: no devices', 'Test Suite "Example" cancelled.',
                    '↷ Suite Example skipped.', 'Test verify() passed with 1 known issue.',
                    'Example.swift:3: Test skipped: memory', '\x1b[31mTest verify() failed.\x1b[0m'):
            with self.subTest(row=row):
                self.invoke(log=XCTEST + row + "\n" + SWIFT)

    def test_swift_build_jobs_respect_both_limits(self):
        for capacity, expected in ((0, 1), (2, 2), (4, 3)):
            with patch.object(resources, "ready", return_value={"available_workers": capacity}):
                self.assertEqual(adapter._build_jobs(3), expected)
        for value in ("0", "5", "-1", "1.5"):
            self.assertEqual(adapter.main(["swift", "--build-jobs", value]), 25)

    def test_class_teardown_skip_blocks_full_and_selected_python(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "tests").mkdir()
            file = root / "tests/test_example.py"
            for skip in (False, True):
                file.write_text("import unittest\nclass Example(unittest.TestCase):\n"
                                "    def test_one(self): pass\n    @classmethod\n"
                                "    def tearDownClass(cls): " + ("raise unittest.SkipTest('late')" if skip else "pass"))
                for args in (["unittest", "--start", "tests"], ["cases"]):
                    packet = json.dumps({"cases": ["test_example.Example.test_one"]}).encode()
                    proc = subprocess.run([sys.executable, "-I", "-B", str(Path(adapter.__file__).resolve()), *args],
                                          cwd=root, input=packet, capture_output=True)
                    self.assertEqual(proc.returncode, 20 if skip else 0, proc)
                    if skip:
                        self.assertEqual(proc.stdout, b"")

    def test_neither_engine_can_hide_incomplete_evidence(self):
        for testing in (False, True):
            good = report(testing)
            for bad in (None, "", "<testsuites/>", "<!DOCTYPE testsuites>" + good, report(not testing),
                        good.replace('tests="1"', 'tests="2"'), good.replace('errors="0"', 'errors="1"'),
                        good.replace('/>', '><failure/></testcase>'), good.replace('/>', '><skipped/></testcase>'),
                        good.replace('/>', '>skipped</testcase>'), good.replace('time="0.01"', 'time="nan"'),
                        good.replace('name="TestResults"', 'disabled="1" name="TestResults"'),
                        good.replace('time="0.01"/>', 'status="skipped"/>'), good.replace('time="0.01"/>', '/>'),
                        report(testing, True).replace('failures="0"', 'failures="1"')):
                with self.subTest(testing=testing, bad=bad):
                    self.invoke(**{"swift" if testing else "xctest": bad})
        self.invoke(report(empty=True), report(True, True), log="Test run with 0 tests passed after 0.01 seconds.")
        self.invoke(fail=True)

    def test_oversized_linked_and_duplicate_swift_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.xml"
            with path.open("wb") as stream:
                stream.truncate(16 * 1024 * 1024 + 1)
            with self.assertRaisesRegex(ValueError, "oversized"):
                adapter._junit(path, swift="xctest")
            good = report()
            case = good[good.index("<testcase"):good.index("</testsuite>")]
            path.write_text(good.replace('tests="1"', 'tests="2"').replace(case, case * 2))
            with self.assertRaisesRegex(ValueError, "Incomplete Swift test"):
                adapter._junit(path, swift="xctest")
            path.write_text(good)
            try:
                os.link(path, path.with_name("copy.xml"))
            except OSError:
                self.skipTest("Local volume lacks hard links")
            with self.assertRaises(ValueError):
                adapter._junit(path, swift="xctest")

    def test_xctskip_hidden_from_xml_and_inconsistent_logs(self):
        for text in ("", SWIFT, XCTEST, XCTEST.replace("passed", "skipped") + SWIFT,
                     XCTEST + "Executed 1 test, with 1 test skipped and 0 failures\n" + SWIFT,
                     XCTEST + SWIFT.replace("1 test", "2 tests"), XCTEST * 2 + SWIFT,
                     XCTEST + SWIFT + "Test verify() skipped.\n", XCTEST + SWIFT.replace("passed", "failed"),
                     XCTEST + SWIFT + "Test verify() failed after 0.1 seconds.\n",
                     XCTEST + SWIFT + "Test verify() passed with 1 known issue.\n"):
            with self.subTest(text=text):
                self.invoke(log=text)

    def test_reject_filter_and_skip_overrides(self):
        with patch.object(subprocess, "run") as runner:
            for arg in ("--filter", "--skip", "--xunit-output", "--skip-build", "--disable-xctest"):
                self.assertEqual(adapter.main(["swift", arg, "other"]), 25)
            with patch.dict(os.environ, {"_SWIFTPM_SKIP_TESTS_LIST": "Example"}):
                self.assertEqual(adapter.main(["swift"]), 24)
        runner.assert_not_called()

    @unittest.skipUnless(sys.platform == "darwin", "Native macOS Swift toolchain")
    def test_native_mixed_package_and_xctskip(self):
        # Keep the marker and build tree while shutdown remains unconfirmed.
        with worker.scratch(prefix="loomix-swift-") as folder:
            root = Path(folder).resolve()
            (root / "Package.swift").write_text(
                '// swift-tools-version: 6.0\nimport PackageDescription\n'
                'let package = Package(name: "Demo", platforms: [.macOS(.v14)], '
                'targets: [.testTarget(name: "DemoTests")])\n', encoding="utf8")
            tests = root / "Tests" / "DemoTests"
            tests.mkdir(parents=True)
            (tests / "Example.swift").write_text("""
import Foundation
import Testing
import XCTest

final class Example: XCTestCase {
    func testVerify() throws {
        try XCTSkipIf(ProcessInfo.processInfo.environment["DEMO_SKIP"] == "1", "private")
        XCTAssertEqual(2 + 2, 4)
    }
}

@Test("Example: cancelled upload is retried") func verify() {
    print("App: skipped unused frame")
    #expect(2 + 2 == 4)
}
""", encoding="utf8")
            for skip in ("0", "1"):
                # A cold build can take minutes on a busy computer. On timeout the supervisor also stops
                # swift-test, which would otherwise keep writing into the folder during its removal.
                run = worker.run([sys.executable, "-I", "-B", "-S", str(SCRIPTS / "adapter.py"), "swift"],
                                 cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600,
                                 env=dict(os.environ, HOME=folder, DEMO_SKIP=skip))
                self.assertEqual(run.stderr, b"")
                if skip == "1":
                    self.assertEqual((run.returncode, run.stdout), (24, b""))
                else:
                    self.assertEqual(run.returncode, 0)
                    self.assertEqual(json.loads(run.stdout), dict(passed=2, failed=0, skipped=0))
