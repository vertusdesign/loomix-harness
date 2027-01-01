"""Cooperative integration queue. Standalone so native runners can use the same protocol."""

from contextlib import contextmanager, ExitStack, suppress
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
        require(info.st_uid == os.getuid() and not info.st_mode & (0o002 if alone(info.st_gid) else 0o022),
                "Unsafe queue owner. Other accounts can change this. Check it, then run chmod go-w " + str(path))
    return True


def alone(gid):
    """Many Linux systems give every person a group of their own. It opens nothing to anybody else."""
    import grp
    import pwd
    try:
        me, group = pwd.getpwuid(os.getuid()), grp.getgrgid(gid)
    except KeyError:
        return False
    return (gid == me.pw_gid and group.gr_name == me.pw_name and set(group.gr_mem) <= {me.pw_name}
            and not any(other.pw_gid == gid and other.pw_uid != me.pw_uid for other in pwd.getpwall()))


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
        raise Denied("Cannot write a coordination lock. Check access to its shared directory. "
                     "For runner locks see references/resources.md") from None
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


RUNNER_ENV = "LOOMIX_RUNNER_STATE_DIR"
RUNNER_DIR = ".loomix-runners-v1"
RUNNER_HELP = ("Choose one writable private runner folder for all participants with "
               "LOOMIX_RUNNER_STATE_DIR or resources.runner_state_dir. See references/resources.md")


def _runner_dir(root, cfg):
    mode = cfg.get("resources", {}).get("runner_state_dir")
    if RUNNER_ENV in os.environ:
        raw = os.environ[RUNNER_ENV]
        path = Path(raw)
        require(raw.isprintable() and raw == raw.strip() and path.is_absolute() and path.name
                and ".." not in path.parts and not raw.replace("\\", "/").startswith("//")
                and (os.name != "nt" or all(":" not in s and not s.endswith((" ", "."))
                                            for s in path.parts[1:])),
                "Use an absolute local directory for " + RUNNER_ENV)
        require(path.parent.resolve(strict=True) == path.parent,
                "Use an existing unlinked parent for " + RUNNER_ENV)
        if root is not None:
            checkout = Path(root).resolve(strict=True)
            cache = checkout / ".loom/local"
            require(not path.is_relative_to(checkout) or cache in path.parents,
                    "Keep the runner folder outside project inputs. " + RUNNER_HELP)
        return path
    require(mode != "environment", "Missing " + RUNNER_ENV + ". " + RUNNER_HELP)
    if mode == "project":
        # Only the full kit needs project binding. Native standalone callers inherit RUNNER_ENV.
        import relay
        import workspace as ws
        require(root is not None, "Supply the checkout root for the project runner pool")
        common, _ = relay.layout(Path(root).resolve(strict=True))
        primary = common.parent
        require(ws.safe(primary, ws.CONFIG).is_file(),
                "Use a bound primary Git checkout or set " + RUNNER_ENV)
        local = ws.safe(primary, ".loom/local")
        local.mkdir(mode=0o700, exist_ok=True)
        return local / RUNNER_DIR
    require(mode is None, "Invalid runner_state_dir")
    return Path.home().resolve() / RUNNER_DIR


def runner_state_dir(root=None, cfg=None):
    """Prepare the shared pool for execution. Never redirect a failed selection."""
    try:
        folder = _runner_dir(root, cfg or {})
        folder.mkdir(mode=0o700, exist_ok=True)
        plain(folder, True)
        if folder.name != RUNNER_DIR:
            # A custom directory must be empty on first use. Concurrent initializers may race.
            tag = folder / ".loomix-runner-pool-v1"
            if not plain(tag):
                require(not any(folder.iterdir()) or plain(tag),
                        "Use a dedicated empty runner folder. " + RUNNER_HELP)
                try:
                    with tag.open("xb"):
                        pass
                except FileExistsError:
                    require(plain(tag), "Check the runner folder marker")
        probe = folder / (".probe-" + secrets.token_hex(16))
        stream = probe.open("xb")
        try:
            with stream:
                stream.write(b"1")
        finally:
            probe.unlink()
        return folder
    except (OSError, RuntimeError):
        mode = (cfg or {}).get("resources", {}).get("runner_state_dir", "home")
        source = RUNNER_ENV if RUNNER_ENV in os.environ else mode
        raise Denied(f"Cannot prepare runner state ({source}). " + RUNNER_HELP) from None


@contextmanager
def heavy(wait=30, *, folder=None, root=None):
    # One heavy coordinator per shared pool. Workers belong to its native pool.
    if folder is None:
        folder = runner_state_dir()
    note = folder / "heavy.owner"
    with ExitStack() as held:
        try:
            elapsed = held.enter_context(lock(folder, "heavy", wait))
        except Denied:
            raise
        except ValueError as error:
            raise ValueError(str(error) + _holder(note)) from None
        # The note only helps others. It must never stop a check or outlive it.
        try:
            note.unlink(missing_ok=True) if root is None else Queue.save(note, dict(project=str(root)))
        except (OSError, ValueError):
            pass
        try:
            yield elapsed
        finally:
            with suppress(OSError):
                note.unlink(missing_ok=True)


def _holder(note):
    """Name the project that runs the long check. This is a hint and proves nothing."""
    try:
        if plain(note) and note.stat().st_size <= 8192:
            project = json.loads(note.read_bytes())["project"]
            return " in " + (project if project.isprintable() else ascii(project))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return ""


# Finder writes the view settings of a folder into a file with this header.
FINDER = b"\0\0\0\1Bud1"
RECORDS = {".loom/task.json", ".loom/incoming.json", ".loom/design.json"}


def finder(path):
    """Is this Finder's own ordinary file, and not an input that only borrows its name?"""
    try:
        info = path.lstat()
        if path.name != ".DS_Store" or not stat.S_ISREG(info.st_mode):
            return False
        with path.open("rb") as stream:
            return stream.read(len(FINDER)) == FINDER
    except OSError:
        return False


def unclean(root, *more):
    """Uncommitted files. The untracked task records belong to Loomix and stay in the candidate anyway."""
    odd = []
    for row in git(root, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all", *more,
                   raw=True).decode("utf8", "replace").split("\0"):
        mark, name = row[:3], row[3:]
        if row and not (mark in ("?? ", "!! ") and (name in RECORDS or finder(root / name))):
            odd.append(name)
    return odd


def committed(root, message, *more):
    """Name what is still open. A plain refusal leaves the author guessing."""
    odd = unclean(root, *more)
    require(not odd, message + ". Check " + ", ".join(odd[:3])
            + (" and %d more" % (len(odd) - 3) if len(odd) > 3 else ""))


def listing(root):
    """Git's records of the worktrees of this repository. The first line of each holds the path."""
    words = {"worktree", "HEAD", "branch", "detached", "bare", "locked", "prunable"}
    try:
        rows, end = git(root, "worktree", "list", "--porcelain", "-z"), "\0"
    except ValueError:
        # Git before 2.36 has no -z here. A name with a line break would add an unknown line.
        rows, end = git(root, "worktree", "list", "--porcelain"), "\n"
    blocks = [block.split(end) for block in rows.split(end * 2) if block.strip(end)]
    require(all(lines[0].startswith("worktree ") and (end == "\0" or {x.partition(" ")[0] for x in lines} <= words)
                for lines in blocks), "Unclear list of Git worktrees")
    return blocks


def checkouts(root):
    """Existing checkouts of this repository as Git lists them. Is that list also complete?"""
    found, complete = [], True
    for lines in listing(root):
        path = Path(lines[0][len("worktree "):])
        if "bare" in lines[1:]:
            continue
        try:
            if (path / ".git").exists():
                found.append(path.resolve())
            else:
                # A submodule or a separate Git folder is listed by another name. The lock is Git's own mark
                # for a worktree on a disk that is not always connected.
                complete &= not path.is_dir() and not any(line.partition(" ")[0] == "locked" for line in lines[1:])
        except OSError:
            complete = False  # Another account or a protected folder. It exists, but nothing more is known.
    return found, complete


def worktrees(root):
    """All checkouts, or None where the list cannot prove that a missing one was deleted."""
    found, complete = checkouts(root)
    return found if complete else None


def _working(root, remote):
    """Is this remote another working checkout? Its HEAD is then whatever branch somebody opened there."""
    try:
        path = root / git(root, "config", "--local", "--get", "remote.%s.url" % remote).removeprefix("file://")
        return (path / ".git").exists() or (path / "config").is_file() and git(
            root, "config", "--file", str(path / "config"), "--type=bool", "--get", "core.bare") != "true"
    except (ValueError, OSError):
        return True


def tracked(root):
    """The fetched branches of every remote as {remote: {branch: ref}}. A remote name can contain a slash."""
    found = {name: {} for name in git(root, "remote").splitlines()}
    for row in git(root, "for-each-ref", "--format=%(refname) %(symref)", "refs/remotes").splitlines():
        name, _, target = row.partition(" ")
        short = name[len("refs/remotes/"):]
        remote = max((r for r in found if short.startswith(r + "/")), key=len, default=short.partition("/")[0])
        found.setdefault(remote, {})[short[len(remote) + 1:]] = target or name
    return found


def integrates(cfg):
    branch = cfg.get("delivery") or cfg.get("execution", {}).get("branch")
    return branch if type(branch) is str else None


def _mains(root, cfg):
    """The fetched main branch of every remote that counts, or None where nothing shows it."""
    branch, refs, found = integrates(cfg), {}, tracked(root)
    for remote, leaves in found.items():
        names = [branch] if branch else ["main", "master"]
        if not branch and "HEAD" in leaves and not _working(root, remote):
            names.insert(0, leaves["HEAD"][len("refs/remotes/" + remote + "/"):])
        refs[remote] = next((leaves[leaf] for leaf in names if leaf in leaves), None)
    # In a fork the project itself is "upstream" by convention. Anybody can push own work to the fork.
    return {"upstream": refs["upstream"]} if "upstream" in refs else refs


def mainline(root, cfg):
    """Remote copies of the branch that this project integrates into, as last fetched. A commit must be in all."""
    refs = _mains(root, cfg).values()
    # A fork cannot establish integration while another required remote has no known main.
    return sorted(refs) if all(refs) else []


def unknown_main(root, cfg):
    """Say how to name the main branch if no fetched one was found."""
    found = _mains(root, cfg)
    missing = [name for name, ref in found.items() if not ref]
    names = sorted(missing or found, key=lambda name: (name != "origin", name))
    branch = integrates(cfg)
    if 0 < len(missing) < len(found):  # The project itself can be any of them, so none may stay unknown.
        return ("The remote %s has no fetched branch %s. Run git fetch %s. If it only receives releases, give the "
                "project's own remote the name upstream, so that only this one counts" % (
                    " and ".join(names), branch or "main or master", names[0]))
    if branch:
        return "No fetched branch %s of %s is known here. Run git fetch %s, or push the branch first" % (
            branch, " or ".join(names), names[0])
    return ("No main branch of %s is known here. Run git fetch %s and git remote set-head %s --auto, or set delivery "
            "in .loom/project.json" % (" or ".join(names), names[0], names[0]))


def contains(root, ref, commit):
    return git(root, "rev-list", "--count", ref + ".." + commit) == "0"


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
        # Another letter case can open the same folder. Use the name that Git lists.
        listed, _ = checkouts(self.root)
        self.owner = digest(next((p for p in listed if os.path.samefile(p, self.root)), self.root))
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
        if any(r["owner"] != self.owner for r in rows):
            # A deleted worktree cannot integrate. Its place must not block the others for two hours.
            listed = worktrees(self.root)
            if listed is not None:
                present = {self.owner, *map(digest, listed)}
                rows = [r for r in rows if r["owner"] in present]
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
                message = "Freeze a clean candidate in a separate worktree"
                require(head != base, message + ". This one has no commit beyond " + self.ref[len("refs/heads/"):])
                committed(self.root, message)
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
