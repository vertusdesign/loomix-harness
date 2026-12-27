"""Bounded, local hints for reviewed tests. Absent events never prove independence."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
import tempfile
import threading

CHANNEL = "LOOMIX_OBSERVE_LOCAL"


class Trace:
    def __init__(self, targets):
        self.targets = targets
        self.rows = {}
        self.case = None
        self.enabled = False
        self.paths = {}
        for key, t in targets.items():
            path = os.path.normcase(os.path.abspath(t["file"]))
            self.paths.setdefault(path, {})[key] = t["function"]
        self.names = {os.path.basename(p) for p in self.paths}
        self.owner = threading.get_ident()

    def row(self):
        case = self.case if threading.get_ident() == self.owner else None
        return self.rows.setdefault(case, dict(targets=set(), files=set(), children=0,
                                               child_targets=set(), uncertain=False))

    def match(self, path):
        if isinstance(path, (str, bytes)):
            name = os.path.normcase(os.fsdecode(path))
            if os.path.basename(name) in self.names:
                return self.paths.get(os.path.normcase(os.path.abspath(name)), {})
        return {}

    def audit(self, event, args):
        if not self.enabled:
            return
        if event == "open" and args:
            keys = self.match(args[0])
            if keys:
                row = self.row()
                row["files"].update(keys)
                row["uncertain"] = True
        elif event in ("subprocess.Popen", "os.fork", "os.posix_spawn", "os.spawn",
                       "os.exec", "os.system", "_thread.start_new_thread"):
            row = self.row()
            row["uncertain"] = True
            row["children"] += 1

    def call(self, frame, event, arg):
        if self.enabled and event == "call":
            if threading.get_ident() != self.owner:
                self.row()["uncertain"] = True
            code = frame.f_code
            keys = self.match(code.co_filename)
            if keys:
                self.row()["targets"].update(k for k, fn in keys.items()
                                             if not fn or fn == code.co_name)

    def merged(self, case):
        own, shared = self.rows.get(case, {}), self.rows.get(None, {})
        return dict(targets=sorted(set(own.get("targets", ())) | set(shared.get("targets", ()))
                                   | set(own.get("child_targets", ())) | set(shared.get("child_targets", ()))),
                    source_reads=sorted(set(own.get("files", ())) | set(shared.get("files", ()))),
                    child_targets=sorted(set(own.get("child_targets", ())) | set(shared.get("child_targets", ()))),
                    children=own.get("children", 0) + shared.get("children", 0),
                    uncertain=bool(own.get("uncertain") or shared.get("uncertain")))

    def summary(self, selected):
        return {case: self.merged(case) for case in selected}

    @contextmanager
    def recording(self):
        previous = sys.getprofile()
        thread_profile = getattr(threading, "getprofile", lambda: getattr(threading, "_profile_hook", None))
        previous_threads = thread_profile()
        if previous is not None or previous_threads is not None:
            raise ValueError("Calibration needs a separate process without an active profiler")
        sys.addaudithook(self.audit)
        threading.setprofile(self.call)
        sys.setprofile(self.call)
        self.enabled = True
        try:
            yield
            if sys.getprofile() != self.call or thread_profile() != self.call:
                raise ValueError("Profiler changed during calibration")
        finally:
            self.enabled = False
            sys.setprofile(previous)
            threading.setprofile(previous_threads)


@contextmanager
def observe(targets, result):
    """One adapter process. No command lines, source bytes or test output enter reports."""
    trace = Trace(targets)
    start, stop = result.startTest, result.stopTest
    previous = os.environ.get(CHANNEL)
    with tempfile.TemporaryDirectory(prefix="loom-observe-") as tmp:
        folder = Path(tmp)
        manifest = {key: {k: row[k] for k in ("file", "function")} for key, row in targets.items()}
        (folder / "targets.json").write_text(json.dumps(manifest), encoding="ascii")

        def begin(test):
            trace.case = test.id()
            trace.row()
            os.environ[CHANNEL] = json.dumps([tmp, trace.case])
            start(test)

        def finish(test):
            stop(test)
            os.environ.pop(CHANNEL, None)
            trace.case = None

        result.startTest, result.stopTest = begin, finish
        try:
            with trace.recording():
                yield trace
        finally:
            result.startTest, result.stopTest = start, stop
            os.environ.pop(CHANNEL, None)
            thread_profile = getattr(threading, "getprofile", lambda: getattr(threading, "_profile_hook", None))
        previous_threads = thread_profile()
        if previous is not None or previous_threads is not None:
                os.environ[CHANNEL] = previous
        for i, path in enumerate(p for p in folder.iterdir() if p.name != "targets.json"):
            if (i >= 256 or path.is_symlink() or not path.is_file()
                    or path.stat().st_size > 65536):
                raise ValueError("Unexpected child observation")
            case, keys = json.loads(path.read_bytes())
            if case not in trace.rows or not set(keys) <= targets.keys():
                raise ValueError("Unbound child observation")
            trace.rows[case]["child_targets"].update(keys)
            trace.rows[case]["uncertain"] = True


@contextmanager
def child():
    """Explicit opt-in inside a trusted Python worker that inherits the observer channel."""
    if CHANNEL not in os.environ:
        yield
        return
    tmp, case = json.loads(os.environ[CHANNEL])
    if (Path(tmp).resolve().parent != Path(tempfile.gettempdir()).resolve()
            or not Path(tmp).name.startswith("loom-observe-") or Path(tmp).is_symlink()):
        raise ValueError("Invalid observation directory")
    manifest = Path(tmp) / "targets.json"
    if manifest.is_symlink() or not manifest.is_file() or manifest.stat().st_size > 4 * 1024**2:
        raise ValueError("Invalid observation manifest")
    trace = Trace(json.loads(manifest.read_bytes()))
    with trace.recording():
        yield
    data = trace.rows.get(None, {})
    keys = sorted(set(data.get("targets", ())) | set(data.get("files", ())))
    with tempfile.NamedTemporaryFile(dir=tmp, delete=False) as f:
        f.write(json.dumps([case, keys]).encode("ascii"))
