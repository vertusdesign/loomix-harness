"""Private local receipts and portable, versioned project settings."""

import hashlib
import json
import os
import posixpath
import re
import stat
import sys
import tempfile
import time
import unicodedata
from contextlib import contextmanager
from pathlib import Path

from profiles import CATALOG, LEVELS, discover, obligations

VERSION = "5.0.0-rc.8"
HOME = Path(__file__).resolve().parents[1]
IGNORE = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".gradle",
    ".local",
    ".build",
    "deriveddata",
}
CONFIG = ".loom/project.json"
LOCK = ".loom/lock.json"
CACHE = ".loom/local/"
PRIOR_NOTICE = """<!-- loomix-harness:start -->
## Loomix Harness
Apply the trusted loomix-harness skill automatically to this project. Start with
.loom/project.json and the installed scripts/loomix.py plan. Follow local and
nested rules first. Inspect new modules before adapting. Preserve stronger
native checks. Run only reviewed offline checks in an isolated copy.
Missing evidence blocks acceptance. Never infer permission for live effects.
<!-- loomix-harness:end -->"""
ITERATION_NOTICE = PRIOR_NOTICE.replace("Missing evidence", """Check each costly rule's scope, trigger and purpose. Challenge assumptions
with the smallest useful test. Batch related fixes and counterexamples before
review. FULL sets acceptance depth. Reserve full runs for the stable candidate
and explicit checkpoints. Before repeating, identify what changed or failed.
Missing evidence""")
NOTICE = """<!-- loomix-harness:start -->
## Loomix Harness
Apply the trusted loomix-harness skill and applicable local and nested rules.
First decide whether acceptance is needed. Advice and inert prose can require
no checks or reviews. Before each check identify its trigger, risk and decision.
Only for applicable work inspect .loom/project.json and the installed
scripts/loomix.py plan. Batch related fixes. Justify broad runs and repeats.
Preserve binding native gates. Run reviewed offline checks in isolation.
Missing evidence blocks acceptance. Never infer permission for live effects.
<!-- loomix-harness:end -->"""
NEED_NOTICE = NOTICE
NOTICE = NOTICE.replace("Preserve binding native gates.", """Inspect components before choosing checks. Refresh after dependency changes.
Explain unresolved boundaries to the owner with options and a recommendation.
Preserve binding native gates.""")
LEGACY_NOTICE = """<!-- loom-lite:start -->
## Loom Lite
Apply the trusted loom-lite skill automatically to this project. Start with
.loom/project.json and the installed scripts/loom.py plan. Follow local and
nested rules first. Inspect new modules before adapting. Preserve stronger
native checks. Run only reviewed offline checks in an isolated copy.
Missing evidence blocks acceptance. Never infer permission for live effects.
<!-- loom-lite:end -->"""
DEFAULT = dict(goal="", profiles=[], floor="standard", checks=[], models=[], artifacts=[])


def binding_markers(data):
    return len(re.findall(rb"<!--\s*(?:loom-lite|loomix-harness)\s*:", data, re.I))


def has_notice(data):
    """Accept exactly one generated block, preserving the project's original bytes."""
    normalized = data.replace(b"\r\n", b"\n")
    return binding_markers(normalized) == 2 and any(
        block.encode() in normalized for block in (NOTICE, NEED_NOTICE, ITERATION_NOTICE, PRIOR_NOTICE, LEGACY_NOTICE)
    )


class Stated(ValueError):
    """A prepared sentence. It repeats no free text or file content of an input, so a local command can show it."""


class Busy(ValueError):
    """Another command holds this project."""


class Named(ValueError):
    """A problem of the project itself. Its owner needs the file name and the way out."""


class Stuck(Named):
    """A refusal that knows the next command, so that status can name it."""

    def __init__(self, text, step):
        super().__init__(text)
        self.step = step


def told(error):
    """Is this a prepared sentence, and not a system error that could quote paths or input?"""
    return type(error) is ValueError or isinstance(error, (Stated, Busy, Named))


def need(condition, reason):
    if not condition:
        raise Stated(reason)


def printable(text):
    """Is this visible text on one line? Typography may use no-break spaces and joiners, but no other control."""
    return (all(ch.isprintable() or ch in "\u00a0\u202f\u200c\u200d" for ch in text)
            and any(ch.isprintable() and not ch.isspace() for ch in text))


def raw(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode("utf8")


def digest(value):
    return hashlib.sha256(raw(value)).hexdigest()


def checksum(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def parse(data):
    def unique(pairs):
        need(len(dict(pairs)) == len(pairs), "Duplicate JSON key")
        return dict(pairs)

    def invalid(_):
        raise ValueError("Non-finite JSON")

    return json.loads(data, object_pairs_hook=unique, parse_constant=invalid)


def link(s):
    return stat.S_ISLNK(s.st_mode) or getattr(s, "st_file_attributes", 0) & 1024


def safe(root, name):
    parts = name.split("/")
    need(all(s and s not in (".", "..") and not set(s) & set(":\\") for s in parts), "Invalid path")
    p = root
    for part in parts:
        p = p / part
        try:
            info = p.lstat()
        except FileNotFoundError:
            continue
        need(
            not link(info)
            and (stat.S_ISDIR(info.st_mode) or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1)),
            "Unsafe path or link",
        )
    return p


def read(root, name):
    try:
        text = safe(root, name).read_text(encoding="utf-8-sig")
        return parse(text)
    except FileNotFoundError:
        if name in (CONFIG, LOCK):
            raise Named("No Loomix project here (%s is missing). Run init, or pass --root PROJECT before the command"
                        % name) from None
        raise
    except json.JSONDecodeError as error:
        if name == LOCK and re.search(r"^<{7} ", text, re.M):
            raise Named(LOCK + " has a merge conflict. Run git checkout --ours -- " + LOCK
                        + ", then adapt --apply") from None
        raise Named("%s is not valid JSON at line %d, column %d" % (name, error.lineno, error.colno)) from None
    except UnicodeDecodeError:
        raise Named(name + " is not UTF-8 text") from None


def replace(root, name, data):
    p = safe(root, name)
    p.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=p.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            tmp.unlink()
            raise
    try:
        if p.exists():
            tmp.chmod(stat.S_IMODE(p.stat().st_mode))
        for left in range(20, -1, -1):
            try:
                os.replace(tmp, p)
                break
            except PermissionError:
                # Windows refuses while another process has the old file open for reading.
                if os.name != "nt" or not left:
                    raise
                time.sleep(0.05)
    finally:
        if tmp.exists():
            tmp.unlink()


def save(root, name, value):
    if name == CONFIG and isinstance(value, dict) and type(value) is not dict:
        import components
        if isinstance(value, components.Effective):
            value = value.project()
    replace(
        root,
        name,
        (
            json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
        ).encode(),
    )


def agent_alias(root):
    """Only recognize a direct, relative alias for the project's regular primary file."""
    path = root / "CLAUDE.md"
    if not path.is_symlink():
        return None
    target = os.readlink(path)
    need(target in ("AGENTS.md", "." + os.sep + "AGENTS.md")
         and safe(root, "AGENTS.md").is_file() and path.is_file(),
         "Check the CLAUDE.md link to AGENTS.md")
    return target


def _peer(folder, common):
    """A nested Git pointer alone cannot remove source files from a candidate."""
    from relay import git_dirs
    try:
        _, admin = git_dirs(folder, expected=common)
        return admin != common and safe(admin, "HEAD").is_file()
    except (OSError, ValueError):
        return False


def portable(name):
    """Mac apps can store one accented letter as two characters where Git records one. Both open the same file."""
    return unicodedata.normalize("NFC", name) if sys.platform == "darwin" else name


def _key(name):
    return unicodedata.normalize("NFC", name.casefold())


def _listing(base, admin, *args):
    from lanes import git
    # Pin both directories, disregard personal excludes and keep NUL-delimited paths.
    rows = git(base, "--git-dir=" + str(admin), "--work-tree=" + str(base),
               "-c", "core.excludesFile=" + os.devnull,
               "-c", "core.precomposeUnicode=" + ("true" if sys.platform == "darwin" else "false"),
               "ls-files", "-z", *args, raw=True)
    return (item.decode("utf8").rstrip("/") for item in rows.split(b"\0") if item)


def inventory(root, content=True, *, include_ignored=False, stats=None, exclusions=None):
    """Scan this checkout only. Composition also checks otherwise ignored inputs."""
    entries = {}
    ignored = set()
    common = tracked = None
    omitted = 0
    if safe(root, ".git").exists():
        from relay import layout
        base = root.resolve(strict=True)
        common, admin = layout(base)
        # Explicitly match the private cache, even if a project removed its ignore rule.
        # Tagged rows distinguish indexed paths from ignored, untracked paths in one read.
        for row in _listing(base, admin, "-t", "--cached", "--others", "--ignored",
                            "--exclude-standard", "--directory", "--exclude=/.loom/local"):
            name = portable(row[2:])
            if row.startswith("? "):
                if not include_ignored:
                    ignored.add(name)
            else:
                need(not (name.casefold() + "/").startswith(CACHE),
                     "Remove tracked files from the private .loom/local cache")

    def indexed(name):
        # Built-in exclusions and nested worktrees must never hide an indexed input.
        nonlocal tracked
        if common is None:
            return False
        if tracked is None:
            tracked = set()
            for item in _listing(base, admin, "--cached"):
                key = _key(item)
                while key and key not in tracked:
                    tracked.add(key)
                    key = key.rpartition("/")[0]
        return _key(name) in tracked

    def walk(folder, generated=False):
        nonlocal omitted
        seen = set()
        for p in sorted(folder.iterdir()):
            name = portable(p.relative_to(root).as_posix())
            need(name not in seen, "Case collision or duplicate spelling of one file name")
            seen.add(name)
            s = p.lstat()
            lower = name.casefold()
            if p.name.lower() == ".git" or lower == ".loom/local":
                continue
            protected = (lower.split("/", 1)[0] == ".loom"
                         or lower in {"agents.md", "agents.override.md", "claude.md"})
            noise = (not include_ignored and stat.S_ISREG(s.st_mode)
                     and (p.name.lower() == ".ds_store" or lower == ".claude/settings.local.json"))
            excluded = not protected and (generated or p.name.lower() in IGNORE or noise or name in ignored)
            if excluded and not indexed(name):
                if exclusions is not None:
                    exclusions.add(name)
                omitted += 1
                continue
            if name == "CLAUDE.md" and stat.S_ISLNK(s.st_mode):
                target = agent_alias(root)
                need(target and "AGENTS.md" in entries, "Check the CLAUDE.md link to AGENTS.md")
                entries[name] = [digest(["link", target, entries["AGENTS.md"]]), 0] if content else None
                continue
            if link(s):
                raise Named("Loomix does not follow links. Replace this one with a file, or let Git ignore it: " + name)
            if stat.S_ISDIR(s.st_mode):
                if common and os.path.lexists(p / ".git") and _peer(base / name, common):
                    need(not protected and not indexed(name), "Nested worktree overlaps a project input")
                    need(not include_ignored, "Use a clean integration tree without nested worktrees")
                    if exclusions is not None:
                        exclusions.add(name)
                    omitted += 1
                    continue
                walk(p, excluded)
            elif stat.S_ISREG(s.st_mode):
                if p.name.lower().startswith(".env") and p.suffix.lower() not in (".example", ".sample", ".template", ".dist"):
                    raise Named("Use a checkout without private environment files. "
                                "Let Git ignore this one or move it out: " + name)
                entries[name] = [checksum(p), stat.S_IMODE(s.st_mode) & 0o111] if content else None
            else:
                raise Named("Special file in checkout: " + name)

    walk(root)
    need(len(set(_key(n) for n in entries)) == len(entries), "Case collision")
    if stats is not None:
        stats["omitted"] = omitted
    return entries


def engine():
    files = [HOME / n for n in ("SKILL.md", "agents/openai.yaml", "LICENSE", "ATTRIBUTION.md")]
    files += list((HOME / "scripts").glob("*.py")) + list((HOME / "references").glob("*.md"))
    files += list((HOME / "scripts").glob("*.js"))
    files += list((HOME / "scripts").glob("*.css"))
    files += list((HOME / "skills").glob("*/SKILL.md"))
    return digest({p.relative_to(HOME).as_posix(): checksum(p) for p in files})


def project_names(entries):
    return [n for n in entries if not n.startswith(".loom/")]


def written(root, since):
    """Name files written after a moment, for a refusal. A deletion or a restored date stays unnamed."""
    names = []
    try:
        for name in inventory(root, False):
            # Some systems stamp files with a clock that lags a few milliseconds behind. A date in the future says nothing.
            if since - 0.02 <= (root / name).lstat().st_mtime <= time.time() + 2:
                names.append(name)
    except (ValueError, OSError):  # The refusal itself matters more than this hint.
        return ""
    return ". Written meanwhile: " + ", ".join(names[:3]) + (" and more" if len(names) > 3 else "") if names else ""


def view(names):
    d = discover(names)
    return dict(
        version=VERSION, engine=engine(), discovery=d, count=len(names),
        paths=digest(sorted(unicodedata.normalize("NFC", n) for n in names)),
    )


def binding(root):
    override = "AGENTS.override.md"
    f = safe(root, override)
    return override if f.exists() and f.read_bytes().strip() else "AGENTS.md"


def _spelling(location):
    """Use the stored name of a folder on macOS, where another case or accent form opens the same one."""
    if sys.platform != "darwin":
        return location
    import fcntl
    try:
        handle = os.open(location, os.O_RDONLY)
        try:
            stored = fcntl.fcntl(handle, getattr(fcntl, "F_GETPATH", 50), bytes(1024)).partition(b"\0")[0]
        finally:
            os.close(handle)
        stored = Path(os.fsdecode(stored))
        return stored if _key(str(stored)) == _key(str(location)) else location
    except (OSError, ValueError):
        return location


def volume(path, st):
    """Name the disk of a folder. After a restart macOS can give the same disk another device number."""
    if sys.platform != "darwin":
        return st.st_dev
    try:
        import ctypes as c

        class Request(c.Structure):
            _fields_ = [("count", c.c_uint16), ("reserved", c.c_uint16),
                        *((key, c.c_uint32) for key in ("common", "volume", "directory", "file", "fork"))]

        query = c.CDLL(None).getattrlist
        query.argtypes = (c.c_char_p, c.c_void_p, c.c_void_p, c.c_size_t, c.c_uint32)
        answer = c.create_string_buffer(20)
        # ATTR_VOL_INFO | ATTR_VOL_UUID in <sys/attr.h>. The answer starts with its own length.
        wanted = Request(5, 0, 0, 0x80040000, 0, 0, 0)
        if (query(os.fsencode(path), c.byref(wanted), answer, len(answer), 0) == 0
                and answer.raw[:4] == len(answer).to_bytes(4, sys.byteorder) and any(answer.raw[4:])):
            return answer.raw[4:].hex()
    except (ImportError, OSError, AttributeError):
        pass
    return st.st_dev  # A network or virtual disk has no such ID.


def checkout(root):
    """A copy, including a copied receipt cache, must qualify independently."""
    location = _spelling(root.resolve(strict=True))
    st = location.stat()
    return digest([os.path.normcase(str(location)), volume(location, st), st.st_ino])


def former(root):
    """The identity that earlier versions gave this folder on macOS. It uses the current device number."""
    location = _spelling(root.resolve(strict=True))
    st = location.stat()
    return digest([os.path.normcase(str(location)), st.st_dev, st.st_ino])


def same(stored, root):
    """Does a record belong to this folder? It can come from a version before the volume ID."""
    return stored == checkout(root) or stored == former(root)


@contextmanager
def lease(root, wait=0):
    """Hold the project for one command. A command that writes can wait a moment for another short one."""
    need(safe(root, CONFIG).is_file(), "Run init first")
    lock = safe(root, CACHE + "operation.lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    with file_lock(lock, wait):
        yield


@contextmanager
def file_lock(lock, wait=0):
    """Wait only for the outermost lock. Somebody who sleeps with a lock in hand blocks the others."""
    limit = time.monotonic() + wait if wait else 0
    with lock.open("a+b") as stream:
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
                if not wait or time.monotonic() >= limit:
                    raise Busy("Project busy. Retry after the active check") from None
            time.sleep(0.05)
        yield stream


def _unittest(root, name):
    """Recognize candidate test methods without loading a project module or assuming its base class name."""
    import ast
    import adapter
    from component_map import parse
    path = safe(root, name)
    if path.stat().st_size > 4 * 1024 * 1024:
        return False
    try:
        tree = parse(path.read_bytes())
        declarations = adapter._Declarations(path)
        declarations.visit(tree)
    except (ValueError, SyntaxError, RecursionError):
        return False
    classes = {node.name for node in tree.body if isinstance(node, ast.ClassDef) and node.bases}
    return bool(declarations.methods) and all(owner in classes for _, owner, _ in declarations.methods)


def init(root, profiles, goal, floor, execution=None):
    need(all(p in CATALOG for p in profiles), "Unknown profile")
    need(not safe(root, ".loom").exists(), "Already configured or reserved .loom directory")
    target = binding(root)
    agent = safe(root, target)
    old = agent.read_bytes() if agent.exists() else None
    prior = old or b""
    prior.decode("utf-8-sig")
    need(not binding_markers(prior), "Existing binding")
    current = project_names(inventory(root, False))
    need(
        not any(
            n.casefold() in {"agents.md", "agents.override.md"}
            and n not in {"AGENTS.md", "AGENTS.override.md"}
            for n in current
        ),
        "AGENTS case collision",
    )
    names = sorted(set(current) | {target})
    cfg = dict(DEFAULT, goal=goal, profiles=sorted(set(profiles)), floor=floor or "standard")
    if execution is not None:
        from execution import validate
        cfg["execution"] = execution
        validate(cfg)
    tests = [n for n in current if n.startswith("tests/test") and n.count("/") == 1 and n.endswith(".py")]
    if tests and all(_unittest(root, n) for n in tests):
        cfg["checks"] = [
            dict(
                id="unit",
                covers=["python", "regression"],
                argv=[
                    "{python}",
                    "-I",
                    "-B",
                    "{loom}/scripts/adapter.py",
                    "unittest",
                    "--start",
                    "tests",
                ],
            )
        ]
    cfg["components"] = dict(mode="auto", defaults=digest(cfg["checks"]))
    lock = view(names)
    nl = b"\r\n" if b"\r\n" in prior else b"\n"
    data = prior + (nl * 2 if prior else b"") + NOTICE.encode().replace(b"\n", nl) + nl
    directory = root / ".loom"
    directory.mkdir()
    try:
        save(root, CONFIG, cfg)
        save(root, LOCK, lock)
        replace(root, ".loom/.gitignore", b"/local/\n")
        need((agent.read_bytes() if agent.exists() else None) == old, "Concurrent AGENTS change")
        replace(root, target, data)
    except BaseException:
        for n in (CONFIG, LOCK, ".loom/.gitignore"):
            p = safe(root, n)
            if p.is_file():
                p.unlink()
        directory.rmdir()
        raise
    return lock


def named(root, name):
    """A path as the inventory spells it, also when it was given as ./name or as a full path."""
    name = name.replace("\\", "/")
    base = root.as_posix().rstrip("/") + "/"
    return posixpath.normpath(name[len(base):] if name.startswith(base) else name)


def settings(cfg):
    """What the project itself decided. Checks and areas that Loomix derives follow from the files."""
    return getattr(cfg, "original", cfg)


def config(root, files=None):
    cfg = read(root, CONFIG)
    need(
        type(cfg) is dict
        and set(DEFAULT) <= set(cfg) <= set(DEFAULT) | {"preflight", "targets", "reports", "engineering", "delivery", "admission", "resources", "completion", "execution", "lite", "check_inputs", "final_scope", "components"}
        and type(cfg["goal"]) is str
        and cfg["floor"] in LEVELS
        and all(type(cfg[k]) is list for k in ("profiles", "checks", "models", "artifacts"))
        and all(p in CATALOG for p in cfg["profiles"]),
        "Invalid .loom/project.json schema. Check goal, floor, profiles and adapter lists",
    )
    if "check_inputs" in cfg:
        import check_inputs
        check_inputs.validate(cfg)
    if "lite" in cfg:
        import lite
        lite.validate(cfg)
    if "execution" in cfg:
        import execution
        execution.validate(cfg)
    if "engineering" in cfg:
        from assurance import validate_policy
        validate_policy(cfg["engineering"])
    if "components" in cfg:
        import components
        return components.configure(root, cfg, files)
    return cfg


def policy(discovery, cfg, requested=None):
    """One risk calculation shared by routing and the mandatory full plan."""
    profiles = sorted(set(discovery["signals"]) | set(cfg["profiles"]))
    floor = max(
        [cfg["floor"], "strict" if cfg["models"] else "light", requested or "light"],
        key=LEVELS.index,
    )
    level, required = obligations(profiles, floor)
    return profiles, level, required


def plan(root, requested=None, *, snapshot=None, report_omitted=False, report_feedback=False):
    stats = {}
    exclusions = set()
    files = inventory(root, stats=stats, exclusions=exclusions)
    if snapshot is not None:
        snapshot.update(files)
    result, cfg = _plan(root, requested, files, config(root, files), exclusions=exclusions)
    # Generated paths can appear during checks. Keep this count out of equality checks and seals.
    if report_omitted:
        result.update(stats)
    if report_feedback:
        from preflight import feedback
        result["feedback"] = feedback(root, result, cfg, files)
    return result, cfg


def compatible(lock, current):
    """New paths are fine while they bring no new technology, module or rule file. Tasks and reviews see the files."""
    def facts(view):
        d = view["discovery"]
        return [view["version"], view["engine"], dict(d, signals=sorted(d["signals"]))]
    return (type(lock.get("discovery")) is dict and "signals" in lock["discovery"]
            and facts(dict(dict.fromkeys(("version", "engine")), **lock)) == facts(current))


def _drift(root, lock, expected):
    """Explain a stale lock. It stores a digest of the paths, so new names come from Git."""
    if any(lock.get(k) != expected[k] for k in ("version", "engine")):
        return "Tool drift. The installed Loomix differs from .loom/lock.json. Inspect upgrade"
    old, new = lock.get("discovery") or {}, expected["discovery"]
    detail = ""
    for word, left, right in (("New", new, old), ("Missing", old, new)):
        found = sorted({str(item) for key, items in left.items() for item in set(items) - set(right.get(key) or ())})
        if found:
            detail += ". %s project features: %s" % (word, ", ".join(found[:6]))
    names = _moved(root, expected["count"] - (lock.get("count") or 0))
    if names:
        detail += ". Files: " + ", ".join(names[:3]) + (" and more" if len(names) > 3 else "")
    return "Inventory drift, %s files recorded and %s found%s. Inspect adapt, then adapt --apply" % (
        lock.get("count"), expected["count"], detail)


def _moved(root, difference):
    """List added and deleted files since the lock was written, but only if they explain its file count."""
    if not (root / ".git").exists():
        return []
    from lanes import git
    try:
        others = git(root, "ls-files", "-z", "--others", "--exclude-standard", raw=True).split(b"\0")
        for base in (git(root, "log", "-1", "--format=%H", "--", LOCK), "HEAD"):
            if not base or (base != "HEAD" and git(root, "status", "--porcelain=v1", "--", LOCK)):
                continue
            rows = git(root, "diff", "--name-status", "--no-renames", "--diff-filter=AD", "-z", base, "--",
                       raw=True).split(b"\0")
            marked = list(zip(rows[::2], rows[1::2])) + [(b"A", name) for name in others if name]
            marked = [(mark, name.decode("utf8")) for mark, name in marked if not name.startswith(b".loom/")]
            if marked and sum(1 if mark == b"A" else -1 for mark, _ in marked) == difference:
                return [name for mark, name in sorted(marked)]
    except (ValueError, UnicodeError):
        pass
    return []


def composition(root, files, cfg, current=None):
    """Validate the common inventory and declarations before choosing an execution scope."""
    lock = read(root, LOCK)
    expected = current if current is not None else view(project_names(files))
    if not compatible(lock, expected):
        text = _drift(root, lock, expected)
        raise Stuck(text, "upgrade" if text.startswith("Tool drift") else "adapt")
    need(
        has_notice(safe(root, binding(root)).read_bytes()),
        "Restore project binding",
    )
    checks = cfg["checks"]
    ids, covered = set(), set()
    for c in checks + cfg["models"]:
        model = "graph" in c
        keys = {"id", "argv", "graph" if model else "covers"}
        need(
            type(c) is dict
            and set(c) - {"timeout_seconds"} == keys
            and re.fullmatch("[a-z0-9_-]{1,64}", c["id"])
            and c["id"] not in ids
            and type(c["argv"]) is list
            and c["argv"]
            and all(type(a) is str and a for a in c["argv"]),
            "Invalid adapter in .loom/project.json. Check id, argv and covers or graph",
        )
        timeout = c.get("timeout_seconds", 300)
        need(type(timeout) is int and 1 <= timeout <= 3600,
             "Set adapter timeout_seconds in .loom/project.json to an integer from 1 to 3600")
        ids.add(c["id"])
    if "completion" in cfg:
        import completion
        completion.validate(cfg, files)
    if "delivery" in cfg:
        import lanes
        lanes.validate(cfg["delivery"])
    if "preflight" in cfg:
        from preflight import validate
        validate(cfg, ids, files)
    if "reports" in cfg:
        import receipts
        receipts.validate(cfg)
    for c in checks:
        need(
            type(c["covers"]) is list and all(isinstance(n, str) for n in c["covers"]),
            "Invalid coverage",
        )
        covered.update(c["covers"])
    if "admission" in cfg:
        import partitions
        partitions.validate(cfg, files)
    if "final_scope" in cfg:
        import final_scope
        final_scope.validate(cfg)
    if "targets" in cfg:
        import targets
        targets.validate(cfg)
    if "resources" in cfg:
        import resources
        resources.validate(cfg, ids | {c["id"] for c in cfg.get("preflight", {}).get("adapters", [])}
                           | set(cfg.get("lite", {}).get("checks", {})))
        need(not (set(cfg["resources"].get("gui", [])) | set(cfg["resources"].get("browser", [])))
             & set(cfg.get("preflight", {}).get("isolated", {})),
             "GUI or browser checks cannot be isolated or reused")
    if cfg["models"]:
        from models import generate

        for c in cfg["models"]:
            generate(c["graph"])
    return expected, covered


def _plan(root, requested, files, cfg, *, current=None, exclusions=()):
    """One in-memory view. Do not retain inputs between commands."""
    expected, covered = composition(root, files, cfg, current)
    profiles, level, required = policy(expected["discovery"], cfg, requested)
    checks = cfg["checks"]
    gaps = sorted(set(required) - covered)
    if cfg.get("components", {}).get("unsupported"):
        names = cfg["components"]["unsupported"]
        gaps.append("review unsupported test runners with components: " + ", ".join(names[:3])
                    + (" and %d more" % (len(names) - 3) if len(names) > 3 else ""))
    if "stateful" in profiles and not cfg["models"]:
        gaps.append("state model")
    if not cfg["goal"].strip():
        gaps.append("project goal")
    if not checks:
        gaps.append("test adapter")
    for name in cfg["artifacts"]:
        need(name in files and not name.casefold().startswith(".loom/") and safe(root, name).is_file(),
             "Missing release artifact. Check exclusions and use a regular candidate file")
    if level == "release" and not cfg["artifacts"]:
        gaps.append("release artifacts")
    import check_inputs
    check_inputs.discovery(root, cfg, files, exclusions)
    inputs = check_inputs.measure(root, cfg)
    result = dict(
        inputs=inputs,
        engine=expected["engine"],
        level=level,
        profiles=profiles,
        obligations=required,
        missing=gaps,
        candidate=digest([files, expected["engine"], level, required, checkout(root), inputs]),
        files=len(files),
        checks=[c["id"] for c in checks],
        models=[c["id"] for c in cfg["models"]],
        artifacts={n: files[n][0] for n in cfg["artifacts"]},
        review=LEVELS.index(level) >= 2,
    )
    from flow import attach

    if "targets" in cfg:
        result["targets"] = sorted(cfg["targets"])

    if "execution" in cfg or any(n.startswith(".github/workflows/") for n in files):
        import execution
        result["execution"] = execution.summary(root, cfg)
        host = cfg.get("execution", {}).get("host")
        if host and host != execution.HOST:
            gaps.append("native system required: " + host)
    if "engineering" in cfg:
        from assurance import gates
        gates(root, files, cfg["engineering"], result)
    attach(root, result, files, cfg)
    if "components" in cfg:
        import components
        result["components"] = components.describe(root, cfg, files, result.get("task", {}).get("changed", ()))
    if "final_scope" in cfg:
        import final_scope
        final_scope.attach(root, result, files, cfg)
    if cfg.get("completion", {}).get("documents") and "task" not in result:
        result["missing"].append("managed task for documentation review")
    return result, cfg
