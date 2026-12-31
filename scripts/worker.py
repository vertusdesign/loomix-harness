"""Keep adapter descendants inside one checked lifetime, including exceptional exits."""

from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager, ExitStack
import errno
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

import lanes
import workspace as ws

PIPE_LIMIT = 16 * 1024**2
GRACE = 0.2
STOP = 2.0
LISTING = 10  # A busy computer can need over a second for ps. That is no evidence of a survivor.
_LOCAL = threading.local()
_LOCK = threading.RLock()
_ACTIVE = set()
_LEASES = {}
_HOLD = "Worker shutdown pending. Verify the job before retry or cleanup. See references/workers.md"


class Pending(ValueError):
    """There is no positive shutdown evidence. Keep the marker and scratch data."""


def _place():
    """Name this computer, its current start and process namespace. A PID means something only there."""
    host = boot = space = None
    try:
        if sys.platform == "darwin":
            import ctypes as c
            system, value, size = c.CDLL(None), c.create_string_buffer(64), c.c_size_t(64)
            if system.sysctlbyname(b"kern.bootsessionuuid", value, c.byref(size), None, c.c_size_t(0)) == 0:
                boot = value.value.decode("ascii")
            raw = c.create_string_buffer(16)
            if system.gethostuuid(raw, (c.c_long * 2)(5, 0)) == 0:
                host = raw.raw.hex()
        elif sys.platform.startswith("linux"):
            boot = Path("/proc/sys/kernel/random/boot_id").read_text("ascii").strip()
            # Cloned virtual machines can share the ID. Another name keeps the marker.
            host = Path("/etc/machine-id").read_text("ascii").strip() + " " + os.uname().nodename
            space = os.readlink("/proc/self/ns/pid")
        elif os.name == "nt":
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                                winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
                host = str(winreg.QueryValueEx(key, "MachineGuid")[0])
    except (OSError, AttributeError, UnicodeError):
        pass
    return dict(host=ws.digest(host) if host else None, boot=boot or None, space=space)


def _gone(pid, group=False):
    """Positive evidence only. A reused number or a refused question keeps the hold."""
    if type(pid) is not int or pid <= 1:
        return False
    if os.name == "nt":
        return _exited(pid)
    try:
        (os.killpg if group else os.kill)(pid, 0)
    except ProcessLookupError:
        return True
    except OSError:
        pass
    return False


def _over(facts):
    """Did a lost job end? Its computer restarted, or its coordinator and whole process group are gone."""
    if type(facts) is not dict or not facts.get("host"):
        return False
    here = _place()
    if facts["host"] != here["host"] or facts.get("space") != here["space"]:
        return False  # Another computer, a container or a virtual machine shares this folder.
    if facts.get("boot") != here["boot"]:
        return bool(facts.get("boot") and here["boot"])
    if facts.get("open"):
        return False  # Loomix itself saw that something was still running. The process group cannot show it.
    return _gone(facts.get("coordinator")) and _gone(facts.get("leader"), group=True)


def _facts(path):
    """Read a marker or an owner note. Later lines add what became known after the launch."""
    try:
        ws.need(path.stat().st_size <= 65536, "Oversized worker record")
        text = path.read_bytes()
        try:
            return json.loads(text)
        except ValueError:
            facts = {}
            for line in text.splitlines():
                facts.update(json.loads(line))
            return facts
    except (OSError, ValueError, TypeError):
        return {}


def _folder(root):
    return ws.safe(root, ".loom/local/workers") if ws.safe(root, ws.CONFIG).is_file() else root


def ensure_clear(root):
    """Allow only sibling checks from this process. Never signal a saved PID."""
    with _LOCK:
        folder = _folder(Path(root))
        if folder.exists():
            for path in list(folder.iterdir()):
                if path.name.startswith(".worker-") and path.name.endswith(".pending") and path not in _ACTIVE:
                    if not path.name.endswith("-uncertain.pending") and _over(_facts(path)):
                        ws.safe(folder, path.name).unlink(missing_ok=True)
                        continue
                    raise Pending(_HOLD + " (" + str(path) + ")")


@contextmanager
def _record(root):
    with _LOCK:
        ws.need(root.is_dir(), "Missing adapter owner directory")
        ensure_clear(root)
        shared = next((folder for folder, owner in _LEASES.values() if owner == root), None)
        folder = _folder(root)
        folder.mkdir(mode=0o700, exist_ok=True, parents=True)
        path = folder / (".worker-" + secrets.token_hex(16) + ".pending")
        details = dict(_place(), coordinator=os.getpid(), started=time.time_ns(), pooled=bool(shared),
                       scratch=getattr(_LOCAL, "scratch", []))
        with path.open("xb") as marker:
            marker.write(ws.raw(details) + b"\n")
            marker.flush()
            os.fsync(marker.fileno())
        _ACTIVE.add(path)
    clear, reserved = True, False
    try:
        with _reservation(shared, path.name, root):
            reserved = True
            yield path, shared
    except Pending:
        clear = not reserved
        if reserved:
            hold = _uncertain(path, shared)
            raise Pending(_HOLD + " (" + hold.name + ")") from None
        raise
    finally:
        with _LOCK:
            _ACTIVE.discard(path)
            if clear:
                ws.safe(folder, path.name).unlink()


def ensure_pool(folder, wait=5):
    """An unlocked reservation may have lost its coordinator while still running."""
    with lanes.lock(folder, "worker-ledger", wait):
        _pool_clear(folder)


def _pool_clear(folder):
    from parallel import reader, writer_present
    names = {path.name for path in folder.iterdir() if path.name.startswith(".worker-")}
    for name in names:
        if name.endswith(".pending"):
            with reader(ws.safe(folder, name)) as marker:
                held = writer_present(marker)
            if not held:
                if not _over(_facts(ws.safe(folder, _note(name)))):
                    raise Pending(_HOLD + " (" + str(folder / name) + _owner_of(folder, name) + ")")
                ws.safe(folder, name).unlink(missing_ok=True)
                ws.safe(folder, _note(name)).unlink(missing_ok=True)
        elif (re.fullmatch(r"\.worker-[0-9a-f]{32}\.owner", name)
              and name[:-len("owner")] + "pending" not in names):
            ws.safe(folder, name).unlink()  # Its marker was already recovered.


def _note(name):
    return name[:-len("pending")] + "owner"


def _owner_of(folder, name):
    """Name the project that holds a shared slot. The note is a hint and never evidence."""
    try:
        path = ws.safe(folder, _note(name))
        ws.need(path.stat().st_size <= 8192, "Oversized owner note")
        project = json.loads(path.read_bytes())["project"]
        return ", started in " + (project if project.isprintable() else ascii(project))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return ""


def _add(folder, name, **facts):
    """Add to the shared note what became known, so another project can judge a lost job later."""
    try:
        ws.save(folder, _note(name), dict(ws.read(folder, _note(name)), **facts))
        return True
    except (OSError, ValueError, TypeError):
        return False  # Without the leader a lost job only waits for a person.


def _uncertain(path, shared):
    """Record that the end is uncertain. Only a restart of this computer settles it without a person."""
    hold = path
    try:
        with ws.safe(path.parent, path.name).open("ab") as marker:
            marker.write(ws.raw({"open": True}) + b"\n")
            marker.flush()
            os.fsync(marker.fileno())
    except (OSError, ValueError):
        # A full disk can leave the earlier, incomplete process facts readable.
        # Keep the hold but remove any basis for automatic retirement.
        try:
            with ws.safe(path.parent, path.name).open("r+b") as marker:
                marker.truncate(0)
                os.fsync(marker.fileno())
        except (OSError, ValueError):
            # A read-only marker may still have a writable parent. Preserve it for manual recovery.
            try:
                hold = ws.safe(path.parent, path.name).rename(path.with_name(path.stem + "-uncertain.pending"))
            except (OSError, ValueError):
                pass
    if shared and not _add(shared, path.name, open=True):
        try:
            ws.safe(shared, _note(path.name)).unlink(missing_ok=True)  # No facts prove nothing.
        except (OSError, ValueError):
            pass
    return hold


@contextmanager
def reserve(folder, root):
    """Only an actual launch needs a durable record. An unused lease can expire normally."""
    key = object()
    with _LOCK:
        ws.need(all(pool == folder or owner != Path(root) for pool, owner in _LEASES.values()),
                "Conflicting runner pools for one checkout")
        _LEASES[key] = (folder, Path(root))
    try:
        yield
    finally:
        with _LOCK:
            del _LEASES[key]


@contextmanager
def _reservation(folder, name, root):
    if not folder:
        yield
        return
    path = ws.safe(folder, name)
    with ExitStack() as held:
        with lanes.lock(folder, "worker-ledger"):
            _pool_clear(folder)
            marker = held.enter_context(ws.file_lock(path))
            marker.write(b"1")
            marker.flush()
            os.fsync(marker.fileno())
            try:
                ws.save(folder, _note(name), dict(_place(), project=str(root), coordinator=os.getpid()))
            except (OSError, ValueError):
                pass  # Without the note a stuck slot is only harder to find.
        clear = True
        try:
            yield
        except Pending:
            clear = False
            raise
        finally:
            if clear:
                with lanes.lock(folder, "worker-ledger"):
                    held.close()
                    path.unlink()
                    ws.safe(folder, _note(name)).unlink(missing_ok=True)


@contextmanager
def scratch(*, prefix):
    name = tempfile.mkdtemp(prefix=prefix)
    prior = getattr(_LOCAL, "scratch", [])
    _LOCAL.scratch = [*prior, Path(name).name]
    keep = False
    try:
        yield name
    except Pending:
        keep = True
        raise
    finally:
        _LOCAL.scratch = prior
        if not keep:
            shutil.rmtree(name)


@contextmanager
def _cancellable(stop):
    """End a check on a termination request or a closed terminal exactly as on Ctrl-C.

    The default action would end only the coordinator and leave its marker behind.
    """
    raised = False

    def interrupt(number, frame):
        nonlocal raised
        if not (raised or stop.is_set()):  # A repeated request must not cut the shutdown short.
            raised = True
            raise KeyboardInterrupt

    replaced = []
    if threading.current_thread() is threading.main_thread():
        for name in ("SIGTERM", "SIGHUP", "SIGBREAK"):
            number = getattr(signal, name, None)
            # Respect nohup and handlers of an embedding program.
            if number is not None and signal.getsignal(number) == signal.SIG_DFL:
                signal.signal(number, interrupt)
                replaced.append(number)
    try:
        yield
    finally:
        for number in replaced:
            signal.signal(number, signal.SIG_DFL)


@contextmanager
def pool(max_workers):
    """Propagate interruption of the coordinator to every active isolated check."""
    stop = threading.Event()
    futures = []
    scratch_names = getattr(_LOCAL, "scratch", [])

    def initialize():
        _LOCAL.stop = stop
        _LOCAL.scratch = scratch_names

    class Batch(ThreadPoolExecutor):
        def submit(self, *args, **kwargs):
            job = super().submit(*args, **kwargs)
            futures.append(job)
            return job

    with _cancellable(stop), Batch(max_workers, initializer=initialize) as executor:
        try:
            yield executor
            # An infinite wait can mask console interrupts on older Windows interpreters.
            while wait(futures, timeout=0.05).not_done:
                pass
        except BaseException:
            stop.set()
            wait(futures)
            for future in futures:
                if not future.cancelled() and isinstance(future.exception(), Pending):
                    raise future.exception()
            raise


def _until(test, deadline):
    while not test():
        left = deadline - time.monotonic()
        if left <= 0:
            return False
        time.sleep(min(left, 0.01))
    return True


class _Group:
    """Retain the direct child (even as a zombie) until all group signals are finished."""

    options = {"start_new_session": True}
    refused = reaped = False

    def enter(self, process):
        self.process, self.pid = process, process.pid

    def _members(self):
        # A dead but unreaped descendant cannot write. PID 1 can be slow to reap in containers.
        if sys.platform.startswith("linux"):
            for name in os.listdir("/proc"):
                if name.isdecimal():
                    try:
                        if os.getpgid(int(name)) == self.pid:
                            data = Path("/proc", name, "stat").read_bytes()
                            if data.rsplit(b") ", 1)[1][:1] not in (b"Z", b"X"):
                                yield int(name)
                    except (ProcessLookupError, FileNotFoundError):
                        continue
        else:
            result = subprocess.run(["/bin/ps", "-A", "-o", "pid=,pgid=,stat="],
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, env={"LC_ALL": "C"}, check=True, timeout=LISTING)
            for line in result.stdout.splitlines():
                pid, group, state = line.split()
                if int(group) == self.pid and not state.startswith(b"Z"):
                    yield int(pid)

    def ended(self):
        if self.reaped:
            return True
        if hasattr(os, "waitid") and hasattr(os, "WNOWAIT"):
            flags = os.WEXITED | os.WNOHANG | os.WNOWAIT
            return os.waitid(os.P_PID, self.pid, flags) is not None
        if sys.platform == "darwin":
            # Older Python has no waitid here. macOS hides a zombie from getpgid, and the
            # unreaped child keeps its PID, so a missing process can only be our exited one.
            try:
                os.getpgid(self.pid)
                return False
            except ProcessLookupError:
                return True
        return self.pid not in self._members()

    def _running(self):
        """Is any group member still able to write?"""
        if sys.platform == "darwin":
            # Signal 0 skips zombies. A macOS sandbox refuses to start the setuid ps command.
            self.refused = False
            try:
                os.killpg(self.pid, 0)
                return True
            except ProcessLookupError:
                return False
            except PermissionError:
                pass  # Only zombies, or a live program that does not accept our signals.
            if not self.reaped:
                try:
                    # On a busy Mac ps can still list the ended leader as exiting. It is not its own descendant.
                    return any(member != self.pid for member in self._members())
                except PermissionError:
                    pass
            self.refused = True
            return True  # Two refusals are no evidence. Only settled can still find some.
        return any(self._members())

    def empty(self):
        return self.ended() and not self._running()

    def settled(self):
        """Confirm that the group is finished, also where a sandbox refuses both probes."""
        if self.empty():
            return True
        if not self.refused:
            return False
        # No member accepts a signal, so nothing is lost by reaping the leader. The group then
        # disappears as soon as launchd reaps any other zombie. A live program keeps it.
        if not self.reaped:
            self.process.wait()
            self.reaped = True
        return _until(self.empty, time.monotonic() + GRACE)

    def _signal(self, sig):
        if self.reaped:
            return  # The PID could already belong to another program. The caller still needs an empty group.
        if hasattr(os, "waitid") and hasattr(os, "WNOWAIT"):
            # ECHILD must abort signalling, even if the numeric PID appears to exist.
            self.ended()
        elif not (sys.platform == "darwin" and self.ended()):
            try:
                own = os.getpgid(self.pid) == self.pid == os.getsid(self.pid)
            except ProcessLookupError:
                # It exited since the previous probe. macOS hides an unreaped child here.
                own = sys.platform == "darwin" and self.ended()
            if not own:
                raise Pending(_HOLD)
        try:
            os.killpg(self.pid, sig)
        except (ProcessLookupError, PermissionError):
            # macOS reports a group that has only zombies as a permission error.
            if not self.settled():
                raise

    def stop(self, deadline):
        self._signal(signal.SIGTERM)
        if not _until(self.settled, min(deadline, time.monotonic() + GRACE)):
            self._signal(signal.SIGKILL)

    def close(self):
        pass


if os.name == "nt":
    import ctypes as ct
    from ctypes import wintypes as win

    _api = ct.WinDLL("kernel32", use_last_error=True)

    def _bind(name, args, result=win.BOOL):
        call = getattr(_api, name)
        call.argtypes, call.restype = args, result
        return call

    _create = _bind("CreateJobObjectW", [win.LPVOID, win.LPCWSTR], win.HANDLE)
    _set = _bind("SetInformationJobObject", [win.HANDLE, ct.c_int, win.LPVOID, win.DWORD])
    _assign = _bind("AssignProcessToJobObject", [win.HANDLE, win.HANDLE])
    _query = _bind("QueryInformationJobObject", [win.HANDLE, ct.c_int, win.LPVOID, win.DWORD, win.LPVOID])
    _terminate = _bind("TerminateJobObject", [win.HANDLE, win.UINT])
    _break = _bind("GenerateConsoleCtrlEvent", [win.DWORD, win.DWORD])
    _close = _bind("CloseHandle", [win.HANDLE])
    _snapshot = _bind("CreateToolhelp32Snapshot", [win.DWORD, win.DWORD], win.HANDLE)
    _first = _bind("Thread32First", [win.HANDLE, win.LPVOID])
    _next = _bind("Thread32Next", [win.HANDLE, win.LPVOID])
    _open = _bind("OpenThread", [win.DWORD, win.BOOL, win.DWORD], win.HANDLE)
    _owner = _bind("GetProcessIdOfThread", [win.HANDLE], win.DWORD)
    _resume = _bind("ResumeThread", [win.HANDLE], win.DWORD)
    _process = _bind("OpenProcess", [win.DWORD, win.BOOL, win.DWORD], win.HANDLE)
    _wait = _bind("WaitForSingleObject", [win.HANDLE, win.DWORD], win.DWORD)

    def _exited(pid):
        """The job ends with its coordinator, because closing the last handle stops every member."""
        handle = _process(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return ct.get_last_error() == 87  # ERROR_INVALID_PARAMETER means that no such process exists.
        try:
            return _wait(handle, 0) == 0
        finally:
            _close(handle)

    class _Limits(ct.Structure):
        _fields_ = [("times", ct.c_int64 * 2), ("flags", win.DWORD), ("working", ct.c_size_t * 2),
                    ("processes", win.DWORD), ("affinity", ct.c_size_t), ("priority", win.DWORD * 2)]

    class _Extended(ct.Structure):
        _fields_ = [("basic", _Limits), ("io", ct.c_uint64 * 6), ("memory", ct.c_size_t * 4)]

    class _Accounting(ct.Structure):
        _fields_ = [("times", ct.c_int64 * 4), ("faults", win.DWORD), ("total", win.DWORD),
                    ("active", win.DWORD), ("terminated", win.DWORD)]

    class _Thread(ct.Structure):
        _fields_ = [("size", win.DWORD), ("usage", win.DWORD), ("tid", win.DWORD),
                    ("pid", win.DWORD), ("rest", win.DWORD * 3)]

    def _ok(result):
        if not result:
            raise ct.WinError(ct.get_last_error())
        return result

    def _start(pid):
        # Popen closes the primary thread handle. Reopen only the suspended child's thread.
        snapshot = _snapshot(4, 0)  # TH32CS_SNAPTHREAD
        if snapshot == win.HANDLE(-1).value:
            raise ct.WinError(ct.get_last_error())
        try:
            row = _Thread(ct.sizeof(_Thread))
            more = _first(snapshot, ct.byref(row))
            while more:
                if row.pid == pid:
                    handle = _ok(_open(0x0802, False, row.tid))  # QUERY_LIMITED_INFORMATION | SUSPEND_RESUME
                    try:
                        if _owner(handle) != pid or _resume(handle) != 1:
                            raise OSError("Unexpected suspended adapter thread")
                        return
                    finally:
                        _close(handle)
                row.size = ct.sizeof(row)
                more = _next(snapshot, ct.byref(row))
            raise OSError("Cannot find suspended adapter thread")
        finally:
            _close(snapshot)

    class _Job:
        options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | 4}  # CREATE_SUSPENDED

        def __init__(self):
            self.handle = _ok(_create(None, None))
            self.process = None
            self.assigned = False
            self.started = False
            try:
                limits = _Extended()
                limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                _ok(_set(self.handle, 9, ct.byref(limits), ct.sizeof(limits)))
            except BaseException:
                self.close()
                raise

        def enter(self, process):
            self.process = process
            _ok(_assign(self.handle, int(process._handle)))
            self.assigned = True
            _start(process.pid)
            self.started = True

        def ended(self):
            return self.process.poll() is not None

        def empty(self):
            if not self.assigned:
                return self.ended()
            accounting = _Accounting()
            _ok(_query(self.handle, 1, ct.byref(accounting), ct.sizeof(accounting), None))
            return accounting.active == 0

        settled = empty

        def stop(self, deadline):
            if not self.assigned:
                self.process.kill()  # Assignment failed before the first adapter instruction.
            elif not self.empty():
                # A GUI host may have no shared console. Never send a console-wide event.
                if self.started and _break(signal.CTRL_BREAK_EVENT, self.process.pid):
                    if _until(self.empty, min(deadline, time.monotonic() + GRACE)):
                        return
                _ok(_terminate(self.handle, 1))

        def close(self):
            _close(self.handle)


def _pipe(stream, key, data, results):
    try:
        with stream:
            if key == "stdin":
                if data:
                    stream.write(data)
            else:
                blocks, total = [], 0
                for block in iter(lambda: stream.read(65536), b""):
                    total += len(block)
                    if total > PIPE_LIMIT:
                        results["error"] = True
                        return
                    blocks.append(block)
                results[key] = b"".join(blocks)
    except BrokenPipeError:
        if key != "stdin":
            results["error"] = True
    except OSError as exc:
        # As in Popen.communicate, Windows may report EINVAL on write or close
        # when a fast child has already closed stdin. Output errors still fail.
        if key != "stdin" or os.name != "nt" or exc.errno != errno.EINVAL:
            results["error"] = True


def _execute(job, process, data, timeout, record, shared=None):
    deadline = time.monotonic() + timeout
    results, threads = {}, []
    clean = False
    try:
        job.enter(process)
        with ws.safe(record.parent, record.name).open("ab") as marker:
            marker.write(ws.raw({"leader": process.pid}) + b"\n")
            marker.flush()
            os.fsync(marker.fileno())
        if shared:
            _add(shared, record.name, leader=process.pid)
        for name in ("stdout", "stderr", "stdin"):
            stream = getattr(process, name)
            if stream is not None:
                thread = threading.Thread(target=_pipe, args=(stream, name, data, results), daemon=True)
                thread.start()
                threads.append(thread)

        def done():
            if getattr(_LOCAL, "stop", None) and _LOCAL.stop.is_set():
                raise KeyboardInterrupt
            if results.get("error"):
                raise subprocess.SubprocessError("Invalid or excessive adapter output")
            return job.ended()

        if not _until(done, deadline):
            raise subprocess.TimeoutExpired(process.args, timeout)
        if not job.settled():
            raise subprocess.SubprocessError("Adapter left running descendants")
        clean = True
    finally:
        try:
            end = time.monotonic() + STOP
            if not clean:
                job.stop(end)
                if not _until(job.settled, end):
                    raise Pending(_HOLD)
            process.wait(timeout=max(0, end - time.monotonic()))
            for thread in threads:
                thread.join(max(0, end - time.monotonic()))
                if thread.is_alive():
                    raise Pending(_HOLD)
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream is not None:
                    stream.close()
        except BaseException:
            raise Pending(_HOLD) from None
    if results.get("error"):
        raise subprocess.SubprocessError("Adapter pipe failed")
    return subprocess.CompletedProcess(process.args, process.returncode, results.get("stdout"), results.get("stderr"))


def run(args, *, cwd, timeout, owner=None, input=None, check=False, **kwargs):
    """Binary subprocess.run subset for reviewed adapters. The owner survives isolated copies."""
    if threading.current_thread() is threading.main_thread():
        # An interrupt between process creation and ownership registration must not strand a child.
        with pool(1) as executor:
            future = executor.submit(_run, args, cwd, timeout, owner, input, check, kwargs)
        return future.result()
    return _run(args, cwd, timeout, owner, input, check, kwargs)


def _run(args, cwd, timeout, owner, input, check, kwargs):
    if kwargs.get("shell") or (input is not None and kwargs.get("stdin") is not None):
        raise ValueError("Use direct executable arguments and a single input")
    if getattr(_LOCAL, "stop", None) and _LOCAL.stop.is_set():
        raise KeyboardInterrupt
    if input is not None:
        kwargs["stdin"] = subprocess.PIPE
    with _record(Path(owner or cwd)) as (record, shared):
        if shared:
            env = kwargs.get("env")
            kwargs["env"] = dict(os.environ if env is None else env)
            kwargs["env"][lanes.RUNNER_ENV] = str(shared)
        job = _Job() if os.name == "nt" else _Group()
        try:
            try:
                process = subprocess.Popen(args, cwd=cwd, **job.options, **kwargs)
            except (KeyboardInterrupt, SystemExit):
                raise Pending(_HOLD) from None
            result = _execute(job, process, input, timeout, record, shared)
        finally:
            job.close()
    if check:
        result.check_returncode()
    return result
