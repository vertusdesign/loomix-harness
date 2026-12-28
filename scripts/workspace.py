"""Private local receipts and portable, versioned project settings."""

import hashlib
import json
import os
import re
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path

from profiles import CATALOG, LEVELS, discover, obligations

VERSION = "5.0.0-rc.1"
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
NOTICE = """<!-- loomix-harness:start -->
## Loomix Harness
Apply the trusted loomix-harness skill automatically to this project. Start with
.loom/project.json and the installed scripts/loomix.py plan. Follow local and
nested rules first. Inspect new modules before adapting. Preserve stronger
native checks. Run only reviewed offline checks in an isolated copy.
Missing evidence blocks acceptance. Never infer permission for live effects.
<!-- loomix-harness:end -->"""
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
        block.encode() in normalized for block in (NOTICE, LEGACY_NOTICE)
    )


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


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
    return parse(safe(root, name).read_text(encoding="utf-8-sig"))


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
        os.replace(tmp, p)
    finally:
        if tmp.exists():
            tmp.unlink()


def save(root, name, value):
    replace(
        root,
        name,
        (
            json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
        ).encode(),
    )


def inventory(root, content=True):
    entries = {}

    def walk(folder):
        for p in sorted(folder.iterdir()):
            name = p.relative_to(root).as_posix()
            s = p.lstat()
            if name == ".loom/local" or p.name.lower() in IGNORE:
                continue
            need(not link(s), "Move links out of the isolated candidate")
            if stat.S_ISDIR(s.st_mode):
                walk(p)
            elif stat.S_ISREG(s.st_mode):
                need(
                    not p.name.lower().startswith(".env") or p.name.endswith(".example"),
                    "Use a clean checkout without private environment files",
                )
                entries[name] = [checksum(p), stat.S_IMODE(s.st_mode) & 0o111] if content else None
            else:
                raise ValueError("Special file in checkout")

    walk(root)
    need(len(set(n.casefold() for n in entries)) == len(entries), "Case collision")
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


def view(names):
    d = discover(names)
    return dict(
        version=VERSION, engine=engine(), discovery=d, paths=digest(sorted(names)), count=len(names)
    )


def binding(root):
    override = "AGENTS.override.md"
    f = safe(root, override)
    return override if f.exists() and f.read_bytes().strip() else "AGENTS.md"


def checkout(root):
    """A copy, including a copied receipt cache, must qualify independently."""
    location = root.resolve(strict=True)
    st = location.stat()
    return digest([os.path.normcase(str(location)), st.st_dev, st.st_ino])


@contextmanager
def lease(root):
    need(safe(root, CONFIG).is_file(), "Run init first")
    lock = safe(root, CACHE + "operation.lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    with file_lock(lock):
        yield


@contextmanager
def file_lock(lock):
    with lock.open("a+b") as stream:
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError("Project busy. Retry after the active check") from None
        yield stream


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
    if any(n.startswith("tests/test") and n.count("/") == 1 and n.endswith(".py") for n in names):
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


def config(root):
    cfg = read(root, CONFIG)
    need(
        type(cfg) is dict
        and set(DEFAULT) <= set(cfg) <= set(DEFAULT) | {"preflight", "reports", "engineering", "delivery", "admission", "resources", "completion", "execution"}
        and type(cfg["goal"]) is str
        and cfg["floor"] in LEVELS
        and all(type(cfg[k]) is list for k in ("profiles", "checks", "models", "artifacts"))
        and all(p in CATALOG for p in cfg["profiles"]),
        "Invalid project schema",
    )
    if "execution" in cfg:
        import execution
        execution.validate(cfg)
    if "engineering" in cfg:
        from assurance import validate_policy
        validate_policy(cfg["engineering"])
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


def plan(root, requested=None, *, snapshot=None):
    files = inventory(root)
    if snapshot is not None:
        snapshot.update(files)
    return _plan(root, requested, files, config(root))


def _plan(root, requested, files, cfg):
    """One in-memory view. Do not retain inputs between commands."""
    lock = read(root, LOCK)
    expected = view(project_names(files))
    need(lock == expected, "Inventory or tool drift. Inspect adapt or upgrade")
    need(
        has_notice(safe(root, binding(root)).read_bytes()),
        "Restore project binding",
    )
    profiles, level, required = policy(expected["discovery"], cfg, requested)
    checks = cfg["checks"]
    ids, covered = set(), set()
    for c in checks + cfg["models"]:
        model = "graph" in c
        keys = {"id", "argv", "graph" if model else "covers"}
        need(
            type(c) is dict
            and set(c) == keys
            and re.fullmatch("[a-z0-9_-]{1,64}", c["id"])
            and c["id"] not in ids
            and type(c["argv"]) is list
            and c["argv"]
            and all(type(a) is str and a for a in c["argv"]),
            "Invalid adapter",
        )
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
    if "resources" in cfg:
        import resources
        resources.validate(cfg, ids | {c["id"] for c in cfg.get("preflight", {}).get("adapters", [])})
        need(not (set(cfg["resources"].get("gui", [])) | set(cfg["resources"].get("browser", [])))
             & set(cfg.get("preflight", {}).get("isolated", {})),
             "GUI or browser checks cannot be isolated or reused")
    if cfg["models"]:
        from models import generate

        for c in cfg["models"]:
            generate(c["graph"])
    gaps = sorted(set(required) - covered)
    if "stateful" in profiles and not cfg["models"]:
        gaps.append("state model")
    if not cfg["goal"].strip():
        gaps.append("project goal")
    if not checks:
        gaps.append("test adapter")
    for name in cfg["artifacts"]:
        need(name in files and not name.startswith(".loom/"), "Missing release artifact")
    if level == "release" and not cfg["artifacts"]:
        gaps.append("release artifacts")
    result = dict(
        level=level,
        profiles=profiles,
        obligations=required,
        missing=gaps,
        candidate=digest([files, expected["engine"], level, required, checkout(root)]),
        files=len(files),
        checks=[c["id"] for c in checks],
        models=[c["id"] for c in cfg["models"]],
        artifacts={n: files[n][0] for n in cfg["artifacts"]},
        review=LEVELS.index(level) >= 2,
    )
    from flow import attach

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
    if cfg.get("completion", {}).get("documents") and "task" not in result:
        result["missing"].append("managed task for documentation review")
    return result, cfg
