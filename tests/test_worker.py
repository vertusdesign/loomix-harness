"""Real subprocess controls. All markers, scratch directories and leases are disposable."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import gate
import lite
import preflight
import resources
import worker
import workspace as ws

PYTHON = [sys.executable, "-I", "-B", "-X", "utf8"]
WRITER = """
from pathlib import Path
import signal, sys, time
signal.signal(getattr(signal, "SIGBREAK", signal.SIGTERM), signal.SIG_IGN)
Path("ready").touch()
time.sleep(float(sys.argv[1]))
Path("late").touch()
"""
PARENT = """
from pathlib import Path
import subprocess, sys, time
child = subprocess.Popen([sys.executable, "-I", "-B", "writer.py", sys.argv[1]],
                         stdin=subprocess.DEVNULL)
if "orphan" in sys.argv:
    while not Path("ready").is_file():
        time.sleep(.01)
    print('{"passed": 1, "failed": 0, "skipped": 0}')
else:
    child.wait()
"""


class Workers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.project("check")

    def project(self, name):
        path = self.base / name
        path.mkdir()
        (path / "writer.py").write_text(WRITER, encoding="utf8")
        (path / "parent.py").write_text(PARENT, encoding="utf8")
        return path

    def test_gate_and_lite_timeouts_stop_real_writers(self):
        other = subprocess.Popen([*PYTHON, "-c", "import time; time.sleep(120)"], cwd=self.base,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            late = 0
            for route in ("gate", "lite"):
                root = self.project(route)
                # A busy computer can need more than a second to start the writer.
                for limit in (1, 4, 16):
                    argv = ["{python}", "-I", "-B", "parent.py", str(limit + 0.6)]
                    late = max(late, limit + 0.7)
                    start = time.monotonic()
                    if route == "gate":
                        with self.assertRaisesRegex(ValueError, "timed out"):
                            gate.invoke(dict(id="test", argv=argv, timeout_seconds=limit), root, {"id": "test"})
                    else:
                        with self.assertRaises(subprocess.TimeoutExpired):
                            lite._check(root, dict(lite=dict(checks=dict(test=argv), timeout_seconds=limit)), "test")
                    self.assertLess(time.monotonic() - start, limit + 3)
                    worker.ensure_clear(root)
                    self.assertFalse(any(p.name.startswith(".worker-") for p in root.iterdir()))
                    if (root / "ready").is_file():
                        break
                self.assertTrue((root / "ready").is_file())
            # A detached writer was still able to write after the old direct-child timeout.
            self.assertFalse(worker._until(lambda: any(self.base.glob("*/late")), time.monotonic() + late))
            self.assertIsNone(other.poll())
        finally:
            other.kill()
            other.wait(timeout=5)

    def test_exit_zero_with_descendant_retaining_pipe_is_a_failure(self):
        start = time.monotonic()
        with self.assertRaisesRegex(subprocess.SubprocessError, "descendants"):
            worker.run([*PYTHON, "parent.py", "2", "orphan"], cwd=self.root, timeout=6,
                       input=b"{}", stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertLess(time.monotonic() - start, 3)
        self.assertTrue((self.root / "ready").exists())
        self.assertFalse((self.root / "late").exists())
        worker.ensure_clear(self.root)

    def test_manual_interruption_propagates_to_parallel_checks_before_return(self):
        projects = [self.root, self.project("peer")]
        start = time.monotonic()
        with self.assertRaises(KeyboardInterrupt):
            with worker.pool(max_workers=2) as executor:
                jobs = [executor.submit(worker.run, [*PYTHON, "parent.py", "3"], cwd=root,
                                        owner=self.root, timeout=10, stdout=subprocess.PIPE)
                        for root in projects]
                self.assertTrue(worker._until(lambda: all((r / "ready").exists() for r in projects), start + 3))
                raise KeyboardInterrupt
        self.assertLess(time.monotonic() - start, 4)
        for future in jobs:
            self.assertIsInstance(future.exception(), KeyboardInterrupt)
        worker.ensure_clear(self.root)

    def test_direct_interrupt_during_launch_has_a_registered_owner(self):
        # Send an actual Python interrupt only inside the disposable coordinator.
        code = """
import _thread, signal, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
signal.signal(signal.SIGINT, signal.default_int_handler)  # A shell ignores it for background jobs.
import worker
real = subprocess.Popen
def interrupt(*args, **kwargs):
    subprocess.Popen = real
    process = real(*args, **kwargs)
    _thread.interrupt_main()
    time.sleep(.12)
    return process
subprocess.Popen = interrupt
try:
    worker.run([sys.executable, "-I", "-B", "writer.py", "2"], cwd=Path.cwd(), timeout=5)
except KeyboardInterrupt:
    worker.ensure_clear(Path.cwd())
    sys.exit(17)
"""
        result = subprocess.run([*PYTHON, "-c", code, str(SCRIPTS)], cwd=self.root, timeout=7)
        self.assertEqual(result.returncode, 17)
        worker.ensure_clear(self.root)
        self.assertFalse((self.root / "late").exists())

    def abandon(self, seconds="30"):
        """Kill only the coordinator. Its job goes on alone, except on Windows, where it ends too."""
        code = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import worker
with worker.reserve(Path(sys.argv[2]), Path.cwd()):
    worker.run([sys.executable, "-I", "-B", "writer.py", sys.argv[3]], cwd=Path.cwd(), timeout=60)
"""
        shared = self.base / "pool"
        shared.mkdir(exist_ok=True)
        process = subprocess.Popen([*PYTHON, "-c", code, str(SCRIPTS), str(shared), seconds], cwd=self.root)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        deadline = time.monotonic() + 20
        while not (self.root / "ready").exists():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.02)
        marker = next(self.root.glob(".worker-*.pending"))
        leader = worker._facts(marker)["leader"]
        self.assertEqual(worker._facts(shared / worker._note(marker.name))["leader"], leader)
        process.kill()
        process.wait()
        return shared, marker, leader

    def clears(self, action):
        """The operating system can need a moment until an ended process is gone."""
        deadline = time.monotonic() + 15
        while True:
            try:
                return action()
            except worker.Pending:
                if time.monotonic() > deadline:
                    raise
                time.sleep(.05)

    @unittest.skipIf(os.name == "nt", "A Windows job ends with its coordinator")
    def test_a_lost_job_holds_its_place_only_while_it_runs(self):
        shared, marker, leader = self.abandon()
        self.addCleanup(lambda: worker._gone(leader, group=True) or os.killpg(leader, signal.SIGKILL))
        for action in (lambda: worker.ensure_clear(self.root), lambda: worker.ensure_pool(shared)):
            with self.assertRaises(worker.Pending) as caught:
                action()
            self.assertIn(marker.name, str(caught.exception))
        self.assertTrue(marker.exists())
        os.killpg(leader, signal.SIGKILL)
        self.clears(lambda: worker.ensure_clear(self.root))
        self.clears(lambda: worker.ensure_pool(shared))
        self.assertFalse(marker.exists())
        self.assertEqual([p.name for p in shared.iterdir() if p.name.startswith(".worker-")], [])

    @unittest.skipUnless(os.name == "nt", "Windows job objects")
    def test_a_lost_windows_job_frees_its_place(self):
        shared, marker, _ = self.abandon()
        self.clears(lambda: worker.ensure_clear(self.root))
        self.clears(lambda: worker.ensure_pool(shared))
        self.assertFalse(marker.exists())
        time.sleep(.3)
        self.assertFalse((self.root / "late").exists())

    def test_uncertain_job_retains_its_hold_when_the_note_cannot_grow(self):
        marker = self.root / ".worker-fixture.pending"
        facts = dict(host="same", space=None, boot="one")
        marker.write_bytes(ws.raw(dict(facts, leader=123, coordinator=456)) + b"\n")
        original = Path.open

        def full(path, mode="r", *args, **kwargs):
            if path == marker and mode == "ab":
                raise OSError("disk full")
            return original(path, mode, *args, **kwargs)

        with patch.object(Path, "open", full):
            worker._uncertain(marker, None)
        with patch.object(worker, "_place", return_value=facts), patch.object(worker, "_gone", return_value=True):
            with self.assertRaises(worker.Pending):
                worker.ensure_clear(self.root)
        self.assertTrue(marker.exists())

    def test_unwritable_process_facts_cannot_retire_an_uncertain_job(self):
        marker = self.root / ".worker-original.pending"
        facts = dict(host="same", space=None, boot="one")
        marker.write_bytes(ws.raw(dict(facts, leader=123, coordinator=456)) + b"\n")
        with patch.object(Path, "open", side_effect=PermissionError):
            hold = worker._uncertain(marker, None)
        self.assertTrue(hold.is_file())
        with patch.object(worker, "_place", return_value=facts), patch.object(worker, "_gone", return_value=True):
            with self.assertRaises(worker.Pending):
                worker.ensure_clear(self.root)

    @unittest.skipIf(os.name == "nt", "A Windows job keeps its descendants")
    def test_a_job_seen_running_is_not_cleared_by_process_facts(self):
        # The helper leaves the process group and keeps the output open. Its group is gone, but it still writes.
        (self.root / "leave.py").write_text("""
import subprocess, sys, time
from pathlib import Path
child = subprocess.Popen([sys.executable, "-I", "-B", "writer.py", "60"], stdin=subprocess.DEVNULL, start_new_session=True)
Path("child").write_text(str(child.pid))
while not Path("ready").is_file():
    time.sleep(.01)
""", encoding="utf8")
        code = """
import subprocess, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import worker
with worker.reserve(Path(sys.argv[2]), Path.cwd()):
    try:
        worker.run([sys.executable, "-I", "-B", sys.argv[3]], cwd=Path.cwd(), timeout=20, stdout=subprocess.PIPE)
    except worker.Pending:
        sys.exit(23)
"""
        shared = self.base / "pool"
        shared.mkdir()
        run = [*PYTHON, "-c", code, str(SCRIPTS), str(shared)]
        self.assertEqual(subprocess.run([*run, "leave.py"], cwd=self.root, timeout=30).returncode, 23)
        child = int((self.root / "child").read_text())
        self.addCleanup(lambda: worker._gone(child) or os.kill(child, signal.SIGKILL))
        marker = next(self.root.glob(".worker-*.pending"))
        facts = worker._facts(marker)
        self.assertTrue(worker._gone(facts["coordinator"]) and worker._gone(facts["leader"], group=True))
        self.assertFalse(worker._gone(child))
        for action in (lambda: worker.ensure_clear(self.root), lambda: worker.ensure_pool(shared)):
            with self.assertRaises(worker.Pending):
                action()
        self.assertEqual(subprocess.run([*run, "writer.py"], cwd=self.root, timeout=30).returncode, 23)
        # A restart ends every process.
        with patch.object(worker, "_place", return_value=dict(worker._place(), boot="later")):
            worker.ensure_clear(self.root)
            worker.ensure_pool(shared)
        self.assertFalse(marker.exists())

    def test_only_proof_ends_a_lost_job(self):
        ended = subprocess.Popen([*PYTHON, "-c", ""])
        ended.wait()
        here = dict(host="h", boot="b", space=None)
        lost = dict(here, coordinator=ended.pid, leader=ended.pid)
        with patch.object(worker, "_place", return_value=here):
            self.clears(lambda: self.assertTrue(worker._over(lost)) if worker._gone(ended.pid) else self.wait_more())
            self.assertTrue(worker._over(dict(lost, boot="earlier", leader=None, coordinator=os.getpid())))
            for change in (dict(host="other"), dict(host=None), dict(space="container"), dict(boot=None),
                           dict(coordinator=os.getpid()), dict(leader=None), dict(leader="1"), dict(leader=0),
                           dict(leader=1), dict(leader=True), dict(coordinator=-1), dict(open=True)):
                with self.subTest(change=change):
                    self.assertFalse(worker._over(dict(lost, **change)))
            for facts in ({}, None, [], "text"):
                self.assertFalse(worker._over(facts))
        with patch.object(worker, "_place", return_value=dict(here, host=None, boot=None)):
            self.assertFalse(worker._over(lost))
        if os.name != "nt":
            with patch.object(os, "kill", side_effect=PermissionError), patch.object(os, "killpg", side_effect=PermissionError):
                self.assertFalse(worker._gone(ended.pid) or worker._gone(ended.pid, group=True))

    @staticmethod
    def wait_more():
        raise worker.Pending("The process is still listed")

    def test_this_computer_has_a_stable_identity(self):
        place = worker._place()
        self.assertEqual(place, worker._place())
        if sys.platform in ("darwin", "win32"):
            self.assertRegex(place["host"], "[0-9a-f]{64}")
        if sys.platform == "darwin":
            self.assertTrue(place["boot"])

    @unittest.skipIf(os.name == "nt", "POSIX signals")
    def test_termination_requests_stop_the_check_like_ctrl_c(self):
        code = """
import signal, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import worker
signal.signal(signal.SIGHUP, signal.SIG_IGN if sys.argv[2] == "ignored" else signal.SIG_DFL)
try:
    with worker.reserve(Path(sys.argv[3]), Path.cwd()):
        worker.run([sys.executable, "-I", "-B", "writer.py", "3"], cwd=Path.cwd(), timeout=9)
except KeyboardInterrupt:
    sys.exit(17)
finally:
    assert signal.getsignal(signal.SIGTERM) == signal.SIG_DFL
"""
        shared = self.base / "pool"
        shared.mkdir(mode=0o700)
        jobs = []
        for name, sent in (("term", ["SIGTERM"]), ("hup", ["SIGHUP"]), ("twice", ["SIGTERM"] * 3), ("ignored", ["SIGHUP"])):
            root = self.project(name)
            jobs.append((name, sent, root, subprocess.Popen(
                [*PYTHON, "-c", code, str(SCRIPTS), name, str(shared)], cwd=root, stderr=subprocess.PIPE)))
        for name, sent, root, process in jobs:
            self.assertTrue(worker._until((root / "ready").exists, time.monotonic() + 20))
            for number in sent:
                process.send_signal(getattr(signal, number))
                time.sleep(.05)
        for name, sent, root, process in jobs:
            with self.subTest(name=name), process.stderr:
                error = process.stderr.read()
                # A repeated signal can arrive after the cleanup, when the program already ends. The rest still has to hold.
                late = (-signal.SIGTERM,) if name == "twice" else ()
                self.assertIn(process.wait(20), (0 if name == "ignored" else 17, *late), error)
                self.assertEqual((root / "late").exists(), name == "ignored")
                worker.ensure_clear(root)
        worker.ensure_pool(shared)
        self.assertEqual([p.name for p in shared.iterdir() if p.name.startswith(".worker-")], [])

    @unittest.skipIf(os.name == "nt", "POSIX signals")
    def test_a_second_request_cannot_replace_the_first(self):
        stop = threading.Event()
        with self.assertRaises(KeyboardInterrupt):
            with worker._cancellable(stop):
                try:
                    os.kill(os.getpid(), signal.SIGTERM)
                    time.sleep(5)
                finally:
                    # The first request is on its way to the pool, which has not set stop yet.
                    os.kill(os.getpid(), signal.SIGHUP)
                    time.sleep(.01)
                    self.assertFalse(stop.is_set())
        self.assertEqual(signal.getsignal(signal.SIGTERM), signal.SIG_DFL)

    def test_a_note_that_cannot_be_written_does_not_block_the_slots(self):
        shared = self.base / "pool"
        shared.mkdir(mode=0o700)
        real = ws.save
        for error in (OSError(28, "No space left"), UnicodeEncodeError("utf-8", "\udcff", 0, 1, "surrogates")):
            def save(root, path, value):
                if str(path).endswith(".owner"):
                    raise error
                return real(root, path, value)

            with self.subTest(error=type(error).__name__), patch.object(ws, "save", save), \
                    worker.reserve(shared, self.root):
                self.assertEqual(worker.run([*PYTHON, "-c", "pass"], cwd=self.root, timeout=30).returncode, 0)
            worker.ensure_pool(shared)
            self.assertEqual([p.name for p in shared.iterdir() if p.name.startswith(".worker-")], [])

    def test_shared_hold_names_the_project_that_started_the_job(self):
        shared = self.base / "pool"
        shared.mkdir(mode=0o700)
        code = """
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import worker
with worker.reserve(Path(sys.argv[2]), Path.cwd()), worker._record(Path.cwd()):
    os._exit(17)
"""
        owner = self.project("\u041f\u0440\u043e\u0454\u043a\u0442 one")
        subprocess.run([*PYTHON, "-c", code, str(SCRIPTS), str(shared)], cwd=owner, timeout=20)
        note, = shared.glob("*.owner")
        with self.assertRaises(worker.Pending) as held:
            worker.ensure_pool(shared)
        self.assertIn(owner.name, str(held.exception))
        for damaged in (b"", b"[]", b'{"project": 1}', b" " * 9000):
            note.write_bytes(damaged)
            with self.assertRaisesRegex(worker.Pending, r"\.pending\)$"):
                worker.ensure_pool(shared)
        # The documented recovery removes the marker. Its note then disappears on its own.
        next(shared.glob("*.pending")).unlink()
        worker.ensure_pool(shared)
        self.assertFalse(note.exists())

    def test_child_that_exits_between_two_probes_is_not_uncertain(self):
        for system, gone in (("darwin", True), ("darwin", False), ("freebsd", True)):
            group = worker._Group()
            group.enter(SimpleNamespace(pid=73))
            killpg = Mock()
            probes = [73, ProcessLookupError, ProcessLookupError if gone else 73]
            fake = SimpleNamespace(getpgid=Mock(side_effect=probes[system != "darwin":]), getsid=Mock(return_value=73),
                                   killpg=killpg)
            with self.subTest(system=system, gone=gone), patch.object(worker, "os", fake), \
                    patch.object(worker, "sys", SimpleNamespace(platform=system)):
                if system == "darwin" and gone:
                    group._signal(15)
                    killpg.assert_called_once_with(73, 15)
                else:
                    self.assertRaises(worker.Pending, group._signal, 15)
                    killpg.assert_not_called()

    def test_exiting_leader_is_not_its_own_descendant(self):
        for rows, clear in ((b"73 73 ?NE\n", True), (b"73 73 Z\n9 9 S\n", True), (b"73 73 ?NE\n74 73 S\n", False)):
            group = worker._Group()
            group.enter(SimpleNamespace(pid=73))
            fake = SimpleNamespace(killpg=Mock(side_effect=PermissionError), getpgid=Mock(side_effect=ProcessLookupError))
            with self.subTest(rows=rows), patch.object(worker, "os", fake), \
                    patch.object(worker, "sys", SimpleNamespace(platform="darwin")), \
                    patch.object(worker.subprocess, "run", return_value=SimpleNamespace(stdout=rows)):
                self.assertEqual(group.settled(), clear)

    def test_coordinator_and_observer_serialize_marker_retirement(self):
        folder = self.base / "pool"
        folder.mkdir(mode=0o700)
        retiring, probing, finished = threading.Event(), threading.Event(), threading.Event()
        unlink = Path.unlink

        def pause_before_unlink(path, *args, **kwargs):
            if path.parent == folder:
                retiring.set()
                self.assertTrue(probing.wait(3))
                self.assertFalse(finished.wait(.05))
            return unlink(path, *args, **kwargs)

        def observe():
            self.assertTrue(retiring.wait(3))
            probing.set()
            try:
                worker.ensure_pool(folder)
            finally:
                finished.set()

        with worker.reserve(folder, self.root), worker.pool(1) as pool:
            observer = pool.submit(observe)
            with patch.object(Path, "unlink", pause_before_unlink):
                with worker._record(self.root):
                    worker.ensure_pool(folder)
        observer.result()
        worker.ensure_pool(folder)
        self.assertFalse(list(folder.glob("*.pending")))

    def test_fast_exit_may_close_input_but_never_hides_output_errors(self):
        import errno
        from unittest.mock import MagicMock

        for channel, error in (("stdin", errno.EINVAL), ("stdin", errno.EIO),
                               ("stdout", errno.EINVAL), ("stderr", errno.EINVAL)):
            pipe = MagicMock()
            pipe.write.side_effect = pipe.read.side_effect = OSError(error, "test")
            results = {}
            worker._pipe(pipe, channel, b"input", results)
            tolerated = os.name == "nt" and channel == "stdin" and error == errno.EINVAL
            self.assertEqual(bool(results.get("error")), not tolerated)
        # Force a real early close before handing over the input packet.
        send = worker._pipe
        def after_exit(*args):
            if args[1] == "stdin":
                time.sleep(.25)
            send(*args)
        with patch.object(worker, "_pipe", after_exit):
            check = dict(id="demo", argv=["{python}", "-I", "-B", "-c",
                "print('{\"passed\":1,\"failed\":0,\"skipped\":0}')"])
            gate.counts(gate.invoke(check, self.root, {"id": "demo"}), "demo")
            check["argv"][-1] = "print('incomplete')"
            with self.assertRaises(ValueError):
                gate.invoke(check, self.root, {"id": "demo"})

    def test_oversize_output_cannot_pass_or_consume_unbounded_memory(self):
        with patch.object(worker, "PIPE_LIMIT", 512), self.assertRaises(subprocess.SubprocessError):
            worker.run([*PYTHON, "-c", "print('a'*513)"], cwd=self.root, stdout=subprocess.PIPE,
                       timeout=3)
        worker.ensure_clear(self.root)

    def test_input_backpressure_is_bounded_and_successful_io_is_exact(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            worker.run([*PYTHON, "-c", "import time; time.sleep(10)"], cwd=self.root, timeout=.25,
                       input=b"x" * 2**20, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        data = bytes(range(256)) * 4096
        result = worker.run([*PYTHON, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"],
                            cwd=self.root, input=data, stdout=subprocess.PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, data)
        with self.assertRaises(subprocess.CalledProcessError) as failure:
            worker.run([*PYTHON, "-c", "raise SystemExit(9)"], cwd=self.root, check=True, timeout=5)
        self.assertEqual(failure.exception.returncode, 9)
        worker.ensure_clear(self.root)
        self.assertFalse((self.root / ".loom").exists())

    def test_uncertain_shutdown_retains_both_scratch_areas_and_blocks_reuse(self):
        ws.save(self.root, ws.CONFIG, {})
        script = self.root / "sample.py"
        script.write_bytes(b'print(\'{"passed":1,"failed":0,"skipped":0}\')')
        files = {"sample.py": [ws.checksum(script), 0]}
        check = dict(id="demo", argv=["{python}", "-I", "-B", "-S", "sample.py"])
        original = subprocess.Popen.wait

        def cannot_confirm(process, *args, **kwargs):
            result = original(process, *args, **kwargs)
            if "sample.py" in process.args:
                raise OSError("simulated loss of shutdown evidence")
            return result

        with patch.dict(os.environ, LOOMIX_RUNNER_STATE_DIR=str(self.base / "sandbox")), \
                patch.object(tempfile, "tempdir", str(self.base)):
            with self.assertRaises(worker.Pending), resources.slots(self.root, {}, ["demo"]):
                with patch.object(subprocess.Popen, "wait", cannot_confirm):
                    preflight.isolated_check(self.root, check, ["sample.py"], files, {})
            path, = (self.root / ".loom/local/workers").glob("*.pending")
            details, leader, end = map(json.loads, path.read_bytes().splitlines())
            self.assertGreater(leader["leader"], 0)
            self.assertEqual(end, {"open": True})
            self.assertEqual(len(details["scratch"]), 2)
            self.assertTrue(all((self.base / n).is_dir() for n in details["scratch"]))
            self.assertTrue(details["pooled"])
            with self.assertRaisesRegex(worker.Pending, "pending"), patch.object(subprocess, "Popen") as launch:
                worker.run(PYTHON, cwd=self.root, timeout=2)
            launch.assert_not_called()
            peer = self.project("other")
            with self.assertRaisesRegex(worker.Pending, "pending"), resources.slots(peer, {}, ["demo"]):
                self.fail("Lease reused before recovery")
            # Only this test knows that the simulated failure happened after a successful wait.
            path.unlink()
            (self.base / "sandbox" / path.name).unlink()
            with resources.slots(peer, {}, ["demo"]):
                worker.run([*PYTHON, "-c", "pass"], cwd=peer, timeout=3, check=True)
            worker.ensure_clear(self.root)

    def test_pending_beats_coordinator_interrupt_and_preserves_nested_scratch(self):
        ws.save(self.root, ws.CONFIG, {})
        launched = threading.Event()
        original_pipe, join, reap = worker._pipe, worker.wait, subprocess.Popen.wait

        def running(*args):
            launched.set()
            original_pipe(*args)

        def interrupt(futures, timeout=None):
            if timeout is not None:
                self.assertTrue(launched.wait(3))
                raise KeyboardInterrupt
            return join(futures)

        def uncertain(process, *args, **kwargs):
            result = reap(process, *args, **kwargs)
            if "-c" in process.args:
                raise OSError("simulated loss of shutdown evidence")
            return result

        check = dict(id="demo", argv=["{python}", "-I", "-B", "-c", "import time; time.sleep(5)"])
        with patch.object(tempfile, "tempdir", str(self.base)), patch.object(worker, "_pipe", running), \
                patch.object(worker, "wait", interrupt), patch.object(subprocess.Popen, "wait", uncertain), \
                self.assertRaises(worker.Pending), worker.scratch(prefix="outer-") as outer:
            gate.invoke(check, Path(outer), {}, isolated=True, owner=self.root)
        path, = (self.root / ".loom/local/workers").glob("*.pending")
        names = json.loads(path.read_bytes().splitlines()[0])["scratch"]
        self.assertEqual(len(names), 2)
        self.assertEqual(names[0], Path(outer).name)
        self.assertTrue(all((self.base / name).is_dir() for name in names))

    def test_interrupted_coordinator_leaves_a_durable_local_hold(self):
        code = """
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import worker
with worker._record(Path.cwd()):
    os._exit(17)
"""
        result = subprocess.run([*PYTHON, "-c", code, str(SCRIPTS)], cwd=self.root, timeout=5)
        self.assertEqual(result.returncode, 17)
        with self.assertRaisesRegex(worker.Pending, "pending"):
            worker.ensure_clear(self.root)
        with self.assertRaisesRegex(worker.Pending, "pending"):
            gate.invoke(dict(id="test", argv=["{python}", "-I", "-B", "-c", "pass"]), self.root, {})

    def test_two_refused_probes_are_no_evidence_of_an_empty_group(self):
        for gone in (False, True):
            group = worker._Group()
            process = SimpleNamespace(pid=73, wait=Mock())
            group.enter(process)
            kill = Mock(side_effect=lambda *_: (_ for _ in ()).throw(
                ProcessLookupError if gone and process.wait.called else PermissionError))
            with self.subTest(gone=gone), patch.object(worker, "sys", SimpleNamespace(platform="darwin")), \
                    patch.object(worker, "signal", SimpleNamespace(SIGTERM=15, SIGKILL=9)), \
                    patch.object(worker, "os", SimpleNamespace(killpg=kill, getpgid=Mock(side_effect=ProcessLookupError))), \
                    patch.object(group, "_members", side_effect=PermissionError):
                self.assertFalse(group.empty())
                process.wait.assert_not_called()
                self.assertEqual(group.settled(), gone)
                process.wait.assert_called_once_with()
                group.stop(time.monotonic() + 1)
                self.assertEqual({call.args for call in kill.call_args_list}, {(73, 0)})  # Never a real signal.

    @unittest.skipUnless(sys.platform == "darwin", "macOS process groups")
    def test_macos_sandbox_without_signals_holds_a_survivor(self):
        code = """
import subprocess, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import worker
def check(*args, timeout=9):
    try:
        worker.run([sys.executable, "-I", "-B", *args], cwd=Path.cwd(), timeout=timeout, check=True)
    except (worker.Pending, subprocess.SubprocessError) as exc:
        return type(exc).__name__
print(check("-c", "pass"), check("-c", "import time; time.sleep(9)", timeout=.5) if sys.argv[2] == "yes" else "-",
      check("parent.py", "4", "orphan"), Path("late").exists())
"""
        profile = "(version 1)(allow default)"
        if subprocess.run(["/usr/bin/sandbox-exec", "-p", profile, "/usr/bin/true"], stderr=subprocess.DEVNULL).returncode:
            self.skipTest("Already inside a sandbox")
        for signals, expected in (("yes", "None TimeoutExpired SubprocessError False"), ("no", "None - Pending False")):
            root = self.project(signals)
            rule = profile + ("" if signals == "yes" else "(deny signal)")
            with self.subTest(signals=signals):
                result = subprocess.run(["/usr/bin/sandbox-exec", "-p", rule, *PYTHON, "-c", code, str(SCRIPTS), signals],
                                        cwd=root, timeout=30, stdout=subprocess.PIPE, universal_newlines=True)
                self.assertEqual(result.stdout.splitlines()[-1], expected)
                self.assertEqual(len(list(root.glob(".worker-*.pending"))), int(signals == "no"))
                if signals == "no":
                    self.assertTrue(worker._until((root / "late").exists, time.monotonic() + 9))

    def test_never_escalate_a_signal_after_losing_child_ownership(self):
        group = worker._Group()
        group.enter(SimpleNamespace(pid=73))
        system = SimpleNamespace(waitid=Mock(side_effect=[None, ChildProcessError]), killpg=Mock(),
                                 P_PID=1, WEXITED=2, WNOHANG=4, WNOWAIT=8)
        with patch.object(worker, "os", system), patch.object(worker, "_until", return_value=False), \
                patch.object(worker, "signal", SimpleNamespace(SIGTERM=15, SIGKILL=9)):
            with self.assertRaises(ChildProcessError):
                group.stop(time.monotonic() + 1)
        system.killpg.assert_called_once_with(73, 15)

    @unittest.skipUnless(sys.platform == "darwin", "macOS process groups")
    def test_macos_sandbox_and_quiet_wait(self):
        code = """
import subprocess, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import worker
probes, real = [], subprocess.run
def count(args, *rest, **kwargs):
    probes.append(args[0])
    return real(args, *rest, **kwargs)
subprocess.run = count
worker.run([sys.executable, "-I", "-c", "import time; time.sleep(1)"], cwd=Path.cwd(), timeout=5, check=True)
worker.ensure_clear(Path.cwd())
sys.exit(0 if probes.count("/bin/ps") <= 2 else 3)
"""
        sandbox = ["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)"]
        nested = subprocess.run([*sandbox, "/usr/bin/true"], stderr=subprocess.DEVNULL).returncode != 0
        for prefix in ([],) if nested else ([], sandbox):
            with self.subTest(sandbox=bool(prefix)):
                result = subprocess.run([*prefix, *PYTHON, "-c", code, str(SCRIPTS)], cwd=self.root, timeout=15)
                self.assertEqual(result.returncode, 0)

    @unittest.skipUnless(sys.platform == "darwin", "macOS process groups")
    def test_slow_process_listing_does_not_fail_a_finished_check(self):
        real = subprocess.run

        def slow(args, *rest, **kwargs):
            if args[0] == "/bin/ps":
                args = ["/bin/sh", "-c", 'sleep 1.5; exec "$@"', "sh", *args]
            return real(args, *rest, **kwargs)

        with patch.object(subprocess, "run", slow):
            self.assertEqual(worker.run([*PYTHON, "-c", "pass"], cwd=self.root, timeout=30).returncode, 0)
        worker.ensure_clear(self.root)

    @unittest.skipUnless(os.name == "nt", "Windows job launch")
    def test_failed_assignment_never_starts_the_adapter(self):
        with patch.object(worker, "_assign", return_value=False), self.assertRaises(OSError):
            worker.run([*PYTHON, "writer.py", "1"], cwd=self.root, timeout=2)
        self.assertFalse((self.root / "ready").exists())
        worker.ensure_clear(self.root)
