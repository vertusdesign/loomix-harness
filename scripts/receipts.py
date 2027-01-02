"""Import only declared JSON evidence from a trusted sibling at the same Git HEAD."""

import os
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import tempfile

import lanes
import workspace as ws
from workspace import CACHE, need, safe

DEST = CACHE + "native"
ORIGIN = CACHE + "native-origin.json"


def validate(cfg):
    spec = cfg["reports"]
    need(isinstance(spec, dict) and {"directory", "files", "check"} <= set(spec) <= {"directory", "files", "check", "freeze"}
         and ("freeze" not in spec or spec["freeze"] in spec["files"])
         and spec["check"] in [c["id"] for c in cfg["checks"]]
         and type(spec["directory"]) is str
         and re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", spec["directory"])
         and type(spec["files"]) is list and 1 <= len(spec["files"]) <= 64
         and all(type(s) is str and re.fullmatch(r"[a-zA-Z0-9_-]{1,80}\.json", s) for s in spec["files"])
         and len(set(s.lower() for s in spec["files"])) == len(spec["files"]),
         "Invalid native report manifest")


def git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
               GIT_OPTIONAL_LOCKS="0")
    try:
        return subprocess.check_output(
            ["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=" + os.devnull,
             "--no-optional-locks", *args], cwd=root, env=env,
            stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30,
        ).decode("utf8").strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        raise ValueError("Cannot verify the native Git checkout") from None


def identity(root):
    from relay import common
    shared = common(root).parent
    message = "Native transfer needs two clean Git roots"
    need(Path(git(root, "rev-parse", "--show-toplevel")).resolve() == root, message)
    lanes.committed(root, message)
    need(Path(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")).resolve() == shared,
         "Unconfirmed Git directory")
    return shared, git(root, "rev-parse", "--verify", "HEAD")


def load(root, directory, spec):
    payload = {}
    total = 0
    for name in spec["files"]:
        path = safe(root, directory + "/" + name)
        need(path.is_file() and path.stat().st_size <= 8 * 1024**2, "Missing or large native report")
        with path.open("rb") as stream:
            body = stream.read(8 * 1024**2 + 1)
        total += len(body)
        need(len(body) <= 8 * 1024**2 and total <= 32 * 1024**2
             and isinstance(ws.parse(body.decode("utf-8-sig")), dict), "Invalid native report")
        payload[name] = body
    return payload


def challenge(root, cfg, token):
    name = cfg["reports"]["freeze"]
    data = ws.read(root, DEST + "/" + name)
    need(data.get("loomix_freeze") == token, "Regenerate native evidence after the current freeze")


def stamp(root, cfg):
    if "reports" not in cfg:
        return None
    spec = cfg["reports"]
    folder = safe(root, DEST)
    need(folder.is_dir() and set(p.name for p in folder.iterdir()) == set(spec["files"]),
         "Expected the exact local native report set")
    files = load(root, DEST, spec)
    return ws.digest([identity(root)[1], {n: sha256(b).hexdigest() for n, b in files.items()}])


def marks(folder, names):
    """A file that somebody places by hand later gets other bytes or another date."""
    return {n: [ws.checksum(folder / n), (folder / n).stat().st_mtime_ns] for n in names}


def imported(root, spec):
    """Reports that an import left here belong to its commit. Files placed by hand make no such statement."""
    if not safe(root, ORIGIN).is_file():
        return
    origin, head = ws.read(root, ORIGIN), identity(root)[1]
    if origin["revision"] == head:
        return
    now = marks(safe(root, DEST), [n for n in spec["files"] if safe(root, DEST + "/" + n).is_file()])
    need(not any(origin["files"].get(n) == mark for n, mark in now.items()),
         "The native reports in %s were imported at commit %s, but HEAD is %s. Move that folder aside, for example to "
         "%s-old, and repeat with --reports-from NATIVE_TREE" % (DEST, origin["revision"][:12], head[:12], DEST))


def prepare(root, cfg, source):
    if source is None:
        imported(root, cfg["reports"])
        return stamp(root, cfg)
    need("reports" in cfg, "Configure reviewed native reports first")
    spec = cfg["reports"]
    raw = Path(source).absolute()
    need(not any(ws.link(p.lstat()) for p in [raw, *raw.parents]), "Use a direct native tree path")
    src = raw.resolve(strict=True)
    dest = safe(root, DEST)
    need(src != root and root not in src.parents and src not in root.parents,
         "Use a separate worktree for the native run, not this folder, one above it or one inside it")
    need(not dest.exists(), "The import needs an empty destination, but %s already exists. Move that folder "
         "aside, for example to %s-old, and repeat" % (DEST, DEST))
    revision = identity(root)
    need(identity(src) == revision, "Use linked worktrees at the same commit")
    payload = load(src, spec["directory"], spec)
    # Stage beside the destination. No adapter sees a partial transfer.
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix="incoming-") as tmp:
        folder = Path(tmp) / "native"
        folder.mkdir()
        for name, body in payload.items():
            with (folder / name).open("xb") as stream:
                stream.write(body)
        need(load(src, spec["directory"], spec) == payload and identity(src) == revision
             and identity(root) == revision and not dest.exists(), "Native inputs changed")
        # Saved first, so an interruption never leaves an import without its origin.
        ws.save(root, ORIGIN, dict(revision=revision[1], files=marks(folder, payload)))
        folder.rename(dest)
    need(load(root, DEST, spec) == payload, "Staged reports changed")
    return stamp(root, cfg)
