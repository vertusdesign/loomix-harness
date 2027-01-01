"""Advisory worktree observations. Never part of the plan, approval or launch authority."""

from contextlib import contextmanager, ExitStack
import errno
import os
from pathlib import Path
import re
import secrets
import sys

import workspace as ws

MAX = 64
STAMP = re.compile(r"([0-9a-f]{64})\.(check|shared)\.[0-9a-f]{32}")
UNAVAILABLE = (ValueError, OSError, RuntimeError, UnicodeError)


def register(sub):
    parser = sub.add_parser("parallel", allow_abbrev=False, help="Check independent work and integration risks")
    parser.add_argument("--observe", action="store_true", help="Read verified host observations on stdin")
    parser.add_argument("--wait-sessions", action="store_true", help="Honor an explicit wait for other sessions")
    parser.add_argument("--target", type=Path, help="Absolute path of the intended Git destination")
    parser.add_argument("--base", help="Compare a prior target token from this worktree")


def directory(root, create):
    from relay import git_dirs
    from journal import check_private

    shared = ws.safe(git_dirs(root, observe=True)[0], "loom-lite-v1")
    if not check_private(shared, True, create):
        return None
    signals = ws.safe(shared, "activity-v1")
    return signals if check_private(signals, True, create) else None


@contextmanager
def activity(root, effect="check"):
    """Mark only this invocation. An unavailable observer cannot invalidate a native check."""
    ws.need(effect in ("check", "shared"), "Invalid operation")
    marker = folder = None
    try:
        with ExitStack() as stack:
            try:
                if (root / ".git").exists():
                    folder = directory(root, True)
                    name = f"{ws.checkout(root)}.{effect}.{secrets.token_hex(16)}"
                    path = ws.safe(folder, name)
                    path.touch(mode=0o600, exist_ok=False)
                    marker = path
                    # Publish only after locking. Early observers never take a competing lock.
                    stream = stack.enter_context(ws.file_lock(path))
                    stream.write(b"1")
                    stream.flush()
            except UNAVAILABLE:
                # No positive signal. Never use absence as clearance for a write.
                pass
            yield
            if folder:
                retire(root, folder)
    finally:
        if marker is not None:
            try:
                marker.unlink()
            except OSError:
                pass  # An unlocked leftover is inconclusive, never a live task.


def retire(root, folder):
    """Remove leftovers of ended checks after a complete one in this checkout, or after Git dropped their checkout.

    Each check first proves that no earlier job of its checkout still runs. See worker.ensure_clear.
    """
    import lanes
    left = []
    try:
        for path in folder.iterdir():
            match = STAMP.fullmatch(path.name)
            if not match or match[2] != "check":
                continue
            with reader(ws.safe(folder, path.name)) as handle:
                # A published marker is locked only once, by its own command. An empty one may still start.
                live = not os.fstat(handle.fileno()).st_size or writer_present(handle)
            if not live and ws.same(match[1], root):
                path.unlink(missing_ok=True)
            elif not live:
                left.append((match[1], path))
        # Ask Git after reading the markers. A worktree added in between is then on the list.
        listed = lanes.worktrees(root) if left else None
        for tree, path in left:
            if listed is not None and not any(ws.same(tree, other) for other in listed):
                path.unlink(missing_ok=True)
    except UNAVAILABLE:
        pass  # The leftovers stay visible. The check itself is complete.


def _windows_reader(path, flags):
    """Share deletion so the producer can retire its marker even during a probe."""
    import ctypes as ct
    from ctypes import wintypes as win
    import msvcrt

    api = ct.WinDLL("kernel32", use_last_error=True)
    api.CreateFileW.argtypes = (win.LPCWSTR, win.DWORD, win.DWORD, win.LPVOID,
                                win.DWORD, win.DWORD, win.HANDLE)
    api.CreateFileW.restype = win.HANDLE
    # GENERIC_READ, share read/write/delete, OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT.
    handle = api.CreateFileW(path, 0x80000000, 7, None, 3, 0x00200000, None)
    if handle == win.HANDLE(-1).value:
        raise ct.WinError(ct.get_last_error())
    try:
        return msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except OSError:
        api.CloseHandle(win.HANDLE(handle))
        raise


def reader(path):
    return open(path, "rb", opener=_windows_reader if os.name == "nt" else None)


def writer_present(handle):
    """Probe byte zero with a shared lock until close. Readers must never impersonate a writer."""
    size = os.fstat(handle.fileno()).st_size
    if not size:
        return False
    ws.need(size == 1, "Unexpected activity marker")
    if os.name == "nt":
        import ctypes as ct
        from ctypes import wintypes as win
        import msvcrt

        class Overlapped(ct.Structure):
            _fields_ = [("internal", ct.c_size_t), ("high", ct.c_size_t), ("offset", win.DWORD),
                        ("offset_high", win.DWORD), ("event", win.HANDLE)]

        # The CRT's nonblocking read lock is exclusive on Windows. Request a shared lock directly.
        lock = ct.WinDLL("kernel32", use_last_error=True).LockFileEx
        lock.argtypes = (win.HANDLE, win.DWORD, win.DWORD, win.DWORD, win.DWORD, ct.POINTER(Overlapped))
        lock.restype = win.BOOL
        if not lock(msvcrt.get_osfhandle(handle.fileno()), 1, 0, 1, 0, ct.byref(Overlapped())):
            code = ct.get_last_error()
            if code == 33:  # ERROR_LOCK_VIOLATION
                return True
            raise ct.WinError(code)
    else:
        import fcntl

        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EAGAIN):
                return True
            raise
    return False


def signals(root):
    """Only inspect the private activity directory. Never walk other worktrees or read logs."""
    try:
        if not (root / ".git").exists():
            return
        base = directory(root, False)
        if base is None:
            return
        with os.scandir(base) as entries:
            for index, path in enumerate(entries):
                if index >= MAX:
                    yield "unknown", None
                    break
                match = STAMP.fullmatch(path.name)
                try:
                    if match:
                        with reader(ws.safe(base, path.name)) as handle:
                            live = writer_present(handle)
                        yield (match[2], match[1]) if live else ("orphan", match[1])
                    else:
                        yield "unknown", None
                except FileNotFoundError:
                    continue
                except UNAVAILABLE:
                    yield "unknown", None
    except UNAVAILABLE:
        yield "unknown", None


def location(root, name):
    """Verify a linked checkout using only the reciprocal Git mapping."""
    from relay import git_dirs

    ws.need(isinstance(name, str) and name and not name.startswith(("//", "\\\\")),
            "Use a local absolute worktree")
    path = Path(name)
    ws.need(path.is_absolute() and ".." not in path.parts and not path.drive.startswith("\\\\")
            and not any(ws.link(p.lstat()) for p in [path, *path.parents]), "Verify the worktree path")
    path = path.resolve(strict=True)
    _, metadata = git_dirs(path, expected=git_dirs(root, observe=True)[0])
    return path, metadata


def destination(root, path):
    """Record identity, branch (including detached HEAD) and commit. No status or content scan."""
    from receipts import git

    path, gitdir = location(root, str(path))
    here, there = ws.checkout(root), ws.checkout(path)
    args = ("--no-replace-objects", "rev-parse", "--verify", "HEAD")
    # Resolve only metadata for the explicit destination. Never launch a command in that tree.
    head = ws.safe(gitdir, "HEAD")
    ws.need(head.is_file() and head.stat().st_size <= 16384, "Check Git HEAD")
    before = ws.checksum(head)
    oid = git(root, "--git-dir=" + str(gitdir), *args)
    ws.need(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", oid) and ws.checksum(head) == before,
            "Recheck the target revision")
    return there, ws.digest([here, there, before, oid])


def observed(rows, root):
    ws.need(type(rows) is list and len(rows) <= MAX, "Use a bounded session snapshot")
    for row in rows:
        ws.need(type(row) is dict and set(row) in ({"session", "effect"}, {"session", "effect", "tree"},
                                                  {"session", "effect", "tree", "complete"})
                and type(row.get("complete", False)) is bool
                and ("complete" not in row or row["effect"] in ("check", "edit"))
                and row["session"] in ("active", "ended", "unknown")
                and row["effect"] in ("check", "edit", "shared", "none", "unknown"),
                "Check the observation schema")
        effect, tree = row["effect"], None
        if effect in ("check", "edit") or "tree" in row:
            try:
                tree = ws.checkout(location(root, row.get("tree"))[0])
            except UNAVAILABLE:
                effect = "unknown"
        yield row["session"], effect, tree, effect == "none" or row.get("complete", False)


def assess(root, rows=None, wait=False, target=None, base=None, *, compact=False):
    marked = list(signals(root))
    if compact and not marked:
        return None
    ws.need(base is None or (target and re.fullmatch("[0-9a-f]{64}", base)), "Check target and base")
    mine = ws.checkout(root)
    target_id, token = destination(root, target) if target else (None, None)
    counts = dict(other_checks=0, other_edits=0, same_tree=0, shared=0, unknown=0, orphaned=0)
    if not (root / ".git").exists():
        counts["unknown"] += 1
    sessions = set()
    items = [(None, effect, tree, False) for effect, tree in marked]
    orphans = {tree for effect, tree in marked if effect == "orphan"}
    if rows is not None:
        items.extend(observed(rows, root))
    for state, effect, tree, complete in items:
        if state:
            sessions.add(state)
            if complete and tree is not None:
                orphans.discard(tree)
        if effect == "none":
            continue
        if effect == "orphan":
            counts["orphaned"] += 1
            continue
        if tree == mine:
            counts["same_tree"] += 1
        if effect == "unknown":
            counts["unknown"] += 1
        elif effect == "shared" or tree == target_id:
            counts["shared"] += 1
        elif tree != mine:
            counts["other_checks" if effect == "check" else "other_edits"] += 1

    local = "continue-isolated"
    if counts["unknown"] or orphans:
        local = "inspect-scope"
    if counts["same_tree"] or mine == target_id:
        local = "use-another-tree"
    if wait and (rows is None or "unknown" in sessions):
        local = "verify-sessions"
    if wait and "active" in sessions:
        local = "wait-sessions"
    integration = "recheck"
    if counts["unknown"] or counts["shared"] or local != "continue-isolated":
        integration = "hold"
    if base and token != base and integration != "hold":
        integration = "reintegrate"
    result = dict(local=local, integration=integration, admission=False,
                  **{k: n for k, n in counts.items() if n})
    if token:
        result["base"] = token
        if base:
            result["base_changed"] = token != base
    if not compact:
        result["coverage"] = "registered-and-reported" if rows is not None else "registered-only"
    return result


def command(root, a):
    rows = None
    if a.observe:
        data = sys.stdin.buffer.read(65537)
        ws.need(len(data) <= 65536, "Oversized session snapshot")
        rows = ws.parse(data.decode("utf8"))
        ws.need(type(rows) is list, "Use a list of verified observations")
    return assess(root, rows, a.wait_sessions, a.target, a.base)


def annotate(root, a, result):
    """Decorate a CLI view only. Peer churn must never change a plan or revive a paused task."""
    if not isinstance(result, dict):
        return result
    # A managed plan does not establish who owns the task or whether it is paused.
    # Only the session-aware views may advise the next worker in that case.
    if a.command == "plan" and (root / ".loom/task.json").exists():
        return result
    status = result.get("status") if a.command == "route" else result
    if isinstance(status, dict) and (status.get("state") in ("STALE", "BLOCKED")
                                    or status.get("paused") or status.get("relay", {}).get("unknown_count")
                                    or (status.get("relay") and "assignment" not in status["relay"])):
        return result
    view = assess(root, compact=True)
    if view:
        return dict(result, parallel=view)
    return result
