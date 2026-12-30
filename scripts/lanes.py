"""Cooperative integration queue. Standalone so native runners can use the same protocol."""

from contextlib import contextmanager
import errno
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import tempfile
import time

TTL = 7200
OID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")


class Denied(PermissionError):
    """The lock folder is closed to this process. Never retry it as ordinary contention."""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(branch):
    require(isinstance(branch, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_/-]{0,99}", branch)
            and not branch.endswith("/") and "//" not in branch, "Invalid integration branch")


def git(root, *args, raw=False, payload=None):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
               GIT_OPTIONAL_LOCKS="0", GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1",
               GIT_GRAFT_FILE=os.devnull, GIT_ALLOW_PROTOCOL="")
    try:
        output = subprocess.check_output(
            ["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=" + os.devnull,
             "-c", "submodule.recurse=false", *args],
            cwd=root, env=env, stderr=subprocess.DEVNULL, timeout=30,
            **({'stdin': subprocess.DEVNULL} if payload is None else {'input': payload})
        )
        return output if raw else output.decode("utf8").strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        raise ValueError("Check Git root, branch and integration ancestry") from None


def digest(name):
    return sha256(os.path.normcase(str(name)).encode()).hexdigest()


def plain(path, folder=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        require(not folder, "Missing queue directory")
        return False
    require(not getattr(info, "st_file_attributes", 0) & 1024
            and (stat.S_ISDIR(info.st_mode) if folder else
                 stat.S_ISREG(info.st_mode) and info.st_nlink == 1), "Unsafe queue path")
    if os.name != "nt":
        require(info.st_uid == os.getuid() and not info.st_mode & 0o022, "Unsafe queue owner")
    return True


@contextmanager
def lock(folder, key, wait=5):
    path = folder / (key + ".lock")
    try:
        folder.mkdir(mode=0o700, exist_ok=True)
        plain(folder, True)
        plain(path)
        stream = path.open("a+b")
    except OSError as exc:
        if not isinstance(exc, PermissionError) and exc.errno != errno.EROFS:
            raise
        raise Denied("Cannot write to " + folder.name + ". Allow this folder in the agent sandbox. "
                     "See references/resources.md") from None
    start = time.monotonic()
    delay = 0.01
    with stream:
        while True:
            stream.seek(0)
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                remaining = wait - (time.monotonic() - start)
                require(remaining > 0, "Check busy. Resume after the active run")
                time.sleep(min(delay, remaining))
                require(time.monotonic() - start < wait, "Check busy. Resume after the active run")
                delay = min(0.1, delay * 2)
        yield round(time.monotonic() - start, 3)


@contextmanager
def heavy(wait=30):
    # One heavy coordinator per user across repositories. Workers belong to its native pool.
    folder = Path.home().resolve() / ".loomix-runners-v1"
    with lock(folder, "heavy", wait) as elapsed:
        yield elapsed


class Queue:
    def __init__(self, root, branch="main"):
        validate(branch)
        self.root = root.resolve(strict=True)
        require(Path(git(root, "rev-parse", "--show-toplevel")).resolve() == self.root,
                "Use a Git worktree root")
        shared = Path(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        require(shared.is_dir() and shared.resolve() == shared, "Unsafe Git directory")
        self.folder = shared / "loomix-integration-v1"
        self.key = sha256(branch.encode()).hexdigest()
        self.owner = digest(self.root)
        self.ref = "refs/heads/" + branch

    def revisions(self):
        exact = git(self.root, "for-each-ref", "--format=%(refname):%(symref)", self.ref)
        require(self.ref + ":" in exact.splitlines(), "Use an exact local branch, never an alias")
        head = git(self.root, "rev-parse", "--verify", "HEAD")
        base = git(self.root, "rev-parse", "--verify", self.ref)
        require(OID.fullmatch(head) and OID.fullmatch(base), "Missing Git revision")
        return head, base

    def read(self, path):
        if not plain(path):
            return []
        require(path.stat().st_size <= 65536, "Oversized integration queue")
        rows = json.loads(path.read_bytes())
        require(type(rows) is list and len(rows) <= 64, "Invalid integration queue")
        for row in rows:
            require(type(row) is dict and set(row) == {"owner", "head", "base", "expires", "ticket"}
                    and all(type(row[k]) is str and OID.fullmatch(row[k])
                            for k in ("owner", "head", "base"))
                    and type(row["ticket"]) is str and re.fullmatch("[0-9a-f]{32}", row["ticket"])
                    and len(row["owner"]) == 64 and type(row["expires"]) is int,
                    "Invalid integration entry")
        require(len({r["owner"] for r in rows}) == len(rows), "Duplicate integration entry")
        return rows

    @staticmethod
    def save(path, rows):
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            stream.write(json.dumps(rows).encode())
            stream.flush()
            os.fsync(stream.fileno())
        Path(stream.name).replace(path)

    def current(self, base, now):
        """Fence any observed drift under the shared branch lock, including scheduler reads."""
        path = self.folder / (self.key + ".json")
        prior = self.read(path)
        rows = [r for r in prior if r["expires"] > now and r["base"] == base]
        if rows != prior:
            self.save(path, rows)
        return rows, prior

    def unchanged(self, head, base):
        """Fence even a transient destination move observed before returning a result."""
        current = self.revisions()
        if current[1] != base:
            self.current(current[1], int(time.time()))
        return current == (head, base)

    def update(self, action="status", include=(), expected=None, allow_promoted=False, before_reserve=None):
        require(action in ("status", "reserve", "cancel", "check"), "Invalid queue operation")
        require(not include or action == "reserve", "List source commits when reserving")
        path = self.folder / (self.key + ".json")
        with lock(self.folder, self.key):
            head, base = self.revisions()
            now = int(time.time())
            rows, prior = self.current(base, now)
            if (allow_promoted and action == "check" and expected is not None
                    and head == base == expected[0]):
                return dict(promoted=True, admission=False)
            mine = next((r for r in rows if r["owner"] == self.owner), None)
            if action == "cancel":
                rows = [r for r in rows if r["owner"] != self.owner]
                if mine:
                    # Revocation cannot depend on optional scheduling metadata.
                    self.save(path, rows)
                    if plain(self.folder / (self.key + ".turns.json")):
                        try:
                            import turns
                        except ImportError:
                            pass
                        else:
                            turns.cancelled(self)
                mine = None
            if action == "reserve" and before_reserve:
                before_reserve(self, head, now)
            if action in ("reserve", "check"):
                require(head != base and not git(self.root, "status", "--porcelain", "-uall"),
                        "Freeze a clean candidate in a separate worktree")
                require(expected is None or (mine and (head, base, mine["ticket"]) == expected),
                        "Candidate or destination changed. Integrate and recheck")
                require(len(include) <= 32 and len(set(include)) == len(include),
                        "Use distinct source commits")
                for oid in (base, *include):
                    require(OID.fullmatch(oid), "Supply full source commit IDs")
                    git(self.root, "merge-base", "--is-ancestor", oid, head)
                if action == "check":
                    require(mine and rows[0] == mine, "Missing or expired integration reservation")
                if mine:
                    require(mine["head"] == head, "Cancel the old reservation before changing head")
                else:
                    require(len(rows) < 64, "Integration queue full")
                    mine = dict(owner=self.owner, head=head, base=base, ticket=secrets.token_hex(16))
                last_head, last_base = self.revisions()
                if (head, base) != (last_head, last_base):
                    self.save(path, [] if base != last_base else
                              [r for r in rows if r["owner"] != self.owner])
                    raise ValueError("Git changed during reservation")
                # A pre-review turn survives base changes. It never replaces a ticket.
                if plain(self.folder / (self.key + ".turns.json")):
                    try:
                        import turns
                    except ImportError:
                        require(mine in rows, "Use the shared Loomix scheduler for new reservations")
                    else:
                        turns.before_reserve(self, head, base, now, rows)
                if mine not in rows:
                    rows.append(mine)
                mine["expires"] = now + TTL
            if action != "status":
                self.save(path, rows)
            return dict(head=head, base=base, pending=len(rows), ticket=mine["ticket"] if mine else None, retired=len(prior) -
                        sum(r in rows for r in prior), position=rows.index(mine) + 1 if mine else None,
                        ready=bool(mine and mine == rows[0] and mine["head"] == head),
                        candidates=[r["head"] for r in rows], admission=False)

    def reserve(self, include=(), before_reserve=None):
        result = self.update("reserve", include, before_reserve=before_reserve)
        require(result["ready"], "Same destination queued. Combine approved commits or wait and rebase")
        return result["head"], result["base"], result["ticket"]

    def check(self, pair, *, allow_promoted=False):
        self.update("check", expected=pair, allow_promoted=allow_promoted)
