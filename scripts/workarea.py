"""Owner-scoped external workspaces. Preserve any content with uncertain recovery."""

import os
from functools import lru_cache
from pathlib import Path
import re
import stat
import sys

import lanes
from lanes import require
import workspace as ws


def register(sub):
    p = sub.add_parser("area", allow_abbrev=False, help="Keep generated work outside product trees")
    p.add_argument("action", choices=("open", "tree", "close", "status"))
    p.add_argument("--job", required=True)
    p.add_argument("--name", help="Role of a new detached tree")
    p.add_argument("--idle", action="store_true", help="Owner verified all dependent processes have exited")


def base(root):
    common = Path(lanes.git(root, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    require(common.name == ".git" and common.resolve(strict=True) == common, "Use standard linked Git trees")
    lanes.plain(common, True)
    parent = common.parent.parent
    container = parent / ".local"
    container.mkdir(mode=0o700, exist_ok=True)
    require(container.resolve(strict=True) == container, "Unsafe local area")
    folder = container / ("loomix-" + lanes.digest(common)[:24])
    require(not (root == folder or folder in root.parents or root in folder.parents), "Use the parent checkout")
    return folder


def label(name):
    require(name and re.fullmatch("[a-z][a-z0-9_-]{0,63}", name)
            and name not in {"con", "aux", "nul", "prn"}
            and not re.fullmatch("(?:com|lpt)[0-9]", name), "Use a short lowercase task or role ID")
    return name


def identity(tree, former=False):
    info = tree.lstat()
    require(stat.S_ISDIR(info.st_mode) and not ws.link(info) and info.st_ino, "Unverified workspace")
    return ws.digest([str(tree), info.st_dev if former else ws.volume(tree, info), info.st_ino])


@lru_cache(maxsize=1)
def streams():
    import ctypes as c
    from ctypes import wintypes as w

    class Stream(c.Structure):
        _fields_ = [("size", c.c_longlong), ("name", c.c_wchar * 296)]

    kernel = c.WinDLL("kernel32", use_last_error=True)
    first, more, close = kernel.FindFirstStreamW, kernel.FindNextStreamW, kernel.FindClose
    first.argtypes = (w.LPCWSTR, w.DWORD, c.POINTER(Stream), w.DWORD)
    first.restype = w.HANDLE
    more.argtypes = (w.HANDLE, c.POINTER(Stream))
    close.argtypes = (w.HANDLE,)

    def ordinary(path):
        item = Stream()
        handle = first(str(path), 0, c.byref(item), 0)
        if handle == w.HANDLE(-1).value:
            return c.get_last_error() == 38 and path.is_dir()  # ERROR_HANDLE_EOF
        try:
            return (item.name == "::$DATA" and not more(handle, c.byref(item))
                    and c.get_last_error() == 38)
        finally:
            close(handle)
    return ordinary


def plain_content(path):
    if os.name == "nt":
        return streams()(path)
    if hasattr(os, "listxattr"):
        names = os.listxattr(path, follow_symlinks=False)
        return not names or (sys.platform == "darwin" and names == ["com.apple.provenance"])
    if sys.platform == "darwin":
        import ctypes as ct
        # One bounded read with XATTR_NOFOLLOW. A longer list returns ERANGE.
        marker = b"com.apple.provenance\0"
        data = ct.create_string_buffer(len(marker))
        listing = ct.CDLL(None).listxattr
        listing.argtypes = (ct.c_char_p, ct.c_void_p, ct.c_size_t, ct.c_int)
        listing.restype = ct.c_ssize_t
        size = listing(os.fsencode(path), data, len(marker), 1)
        return size == 0 or (size == len(marker) and data.raw == marker)
    return False


def metadata(tree, common):
    admin = Path(lanes.git(tree, "rev-parse", "--absolute-git-dir"))
    require(admin.parent == common / "worktrees" and admin.resolve(strict=True) == admin,
            "Unknown worktree metadata")
    return admin


def local_only(root):
    keys = lanes.git(root, "config", "--null", "--name-only", "--list").split("\0")
    require(not any(k.lower().startswith("filter.") for k in keys), "Use a checkout without Git filters")


def removable(tree, record, common):
    """Only a pristine disposable snapshot created here, still reachable from a local branch."""
    if record["identity"] not in (identity(tree), identity(tree, former=True)) or tree.resolve(strict=True) != tree:
        return False
    local_only(tree)
    head = record["head"]
    if not lanes.OID.fullmatch(head) or lanes.git(tree, "rev-parse", "HEAD") != head:
        return False
    if (Path(lanes.git(tree, "rev-parse", "--path-format=absolute", "--git-common-dir")) != common
            or Path(lanes.git(tree, "rev-parse", "--show-toplevel")) != tree
            or lanes.git(tree, "branch", "--show-current")
            or not lanes.git(tree, "for-each-ref", "--contains", head, "--format=%(refname)", "refs/heads")
            or lanes.git(tree, "status", "--porcelain=v1", "--ignored=matching", "--untracked-files=all")):
        return False
    # Git status alone misses ignored, hidden, filtered and assume-unchanged content.
    return (snapshot(tree) == record["snapshot"]
            and snapshot(metadata(tree, common)) == record["admin"])


def ordinary(root, head):
    """Files only, and the one instruction link that a project may hold: CLAUDE.md to AGENTS.md beside it."""
    rows = [row.partition("\t") for row in lanes.git(root, "ls-tree", "-r", "-z", head).split("\0") if row]
    files = {name for mark, _, name in rows if mark.startswith(("100644 blob ", "100755 blob "))}
    links = [mark.split()[2] for mark, _, name in rows if name == "CLAUDE.md" and mark.startswith("120000 blob ")]
    return len(files) + len(links) == len(rows) and (not links or "AGENTS.md" in files and lanes.git(
        root, "cat-file", "blob", links[0], raw=True) in (b"AGENTS.md", b"./AGENTS.md"))


def snapshot(tree):
    require(plain_content(tree), "Keep extended workspace data")
    entries = {}
    paths = [tree]
    while paths:
        parent = paths.pop()
        for item in parent.iterdir():
            info = item.lstat()
            name = item.relative_to(tree).as_posix()
            alias = ws.agent_alias(tree) if name == "CLAUDE.md" else None
            require((alias or not ws.link(info)) and plain_content(item), "Keep links and extended file data")
            if alias:
                entries[name] = ["link", alias]
                continue
            if stat.S_ISDIR(info.st_mode):
                entries[name] = "directory"
                paths.append(item)
            else:
                require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "Keep special files")
                entries[name] = [info.st_mode, ws.checksum(item)]
    return ws.digest(entries)


def command(root, a):
    ws.config(root)
    key = label(a.job)
    require((a.action == "tree") == (a.name is not None) and (not a.idle or a.action == "close"),
            "Use --name with tree and --idle only on close")
    common = Path(lanes.git(root, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    folder = base(root)
    with lanes.lock(folder, key):
        task = ws.safe(folder, "tasks/" + key)
        record = key + ".owner.json"
        owner = ws.checkout(root)
        result = dict(task=str(task), admission=False, removed=[], retained=[])
        if not ws.safe(folder, record).exists():
            used = task.exists() or any(ws.safe(folder, n + "/" + key).exists() for n in ("evidence", "deliverables"))
            require(a.action == "open" or used, "No job %s is open here. Run area open --job %s first" % (key, key))
            require(a.action == "open" and not used,
                    "Use a new task ID. Evidence and deliverables keep previous IDs reserved")
            for name in ("tasks/" + key + "/trees", "tasks/" + key + "/logs",
                         "tasks/" + key + "/scratch", "evidence/" + key, "deliverables/" + key):
                target = ws.safe(folder, name)
                target.mkdir(mode=0o700, parents=True, exist_ok=False)
            ws.save(folder, record, dict(owner=owner, task=identity(task), trees={}))
        state = ws.read(folder, record)
        mine = ws.same(state["owner"], root)
        if not mine and a.action in ("status", "close"):
            # The worktree that opened this job was deleted. Close still removes nothing but untouched copies.
            listed = lanes.worktrees(root)
            mine = listed is not None and not any(ws.same(state["owner"], path) for path in listed)
        require(mine and state["task"] in (identity(task), identity(task, former=True)),
                "Check task ownership. Another worktree of this repository opened this job")
        if ws.same(state["owner"], root) and (state["owner"], state["task"]) != (owner, identity(task)):
            # Records with a device number would get lost when that number changes, for example after a restart.
            state.update(owner=owner, task=identity(task))
            for role, entry in state["trees"].items():
                tree = ws.safe(task, "trees/" + label(role))
                if os.path.lexists(tree) and entry["identity"] == identity(tree, former=True):
                    entry["identity"] = identity(tree)
            ws.save(folder, record, state)
        for name in ("trees", "scratch", "logs"):
            result[name] = str(ws.safe(task, name))
        for name in ("evidence", "deliverables"):
            result[name] = str(ws.safe(folder, name + "/" + key))
        if a.action == "tree":
            role = label(a.name)
            tree = ws.safe(task, "trees/" + role)
            require(role not in state["trees"] and not tree.exists(), "Role already allocated")
            require(all(Path(lines[0][len("worktree "):]) != tree for lines in lanes.listing(root)),
                    "Git still lists the deleted folder of this role. A commit made there may exist nowhere else. "
                    "Check git worktree list, then run git worktree prune or use another role name")
            head = lanes.git(root, "rev-parse", "--verify", "HEAD")
            require(lanes.OID.fullmatch(head), "Use a committed revision")
            local_only(root)
            require(ordinary(root, head), "Use ordinary file trees without submodules or links. Only CLAUDE.md may link to "
                                          "AGENTS.md beside it")
            lanes.git(root, "worktree", "add", "-q", "--detach", str(tree), head)
            entry = dict(head=head, identity=identity(tree), snapshot=None, admin=None)
            try:
                require(not lanes.git(tree, "status", "--porcelain=v1", "--ignored=matching", "-uall"),
                        "Keep unexpected files created during checkout")
                entry.update(snapshot=snapshot(tree), admin=snapshot(metadata(tree, common)))
            except (ValueError, AttributeError, OSError):
                result["retained"].append(role)
            state["trees"][role] = entry
            ws.save(folder, record, state)
            result["created"] = str(tree)
        elif a.action == "close":
            trees = ws.safe(task, "trees")
            for role, entry in list(state["trees"].items()):
                try:
                    tree = ws.safe(task, "trees/" + label(role))
                    if a.idle and not os.path.lexists(tree) and trees.is_dir():
                        # Somebody deleted or moved it. Git keeps its registration, because a moved tree still
                        # needs that and a commit made there may exist nowhere else.
                        del state["trees"][role]
                        ws.save(folder, record, state)
                        result.setdefault("missing", []).append(role)
                        continue
                    if a.idle and entry["snapshot"] and removable(tree, entry, common):
                        recovery = ws.safe(folder, "evidence/" + key + "/tree-" + role + ".json")
                        with recovery.open("xb") as stream:
                            stream.write(ws.raw(dict(role=role, head=entry["head"], snapshot=entry["snapshot"])))
                            stream.flush()
                            os.fsync(stream.fileno())
                        lanes.git(root, "worktree", "remove", "--", str(tree))
                        del state["trees"][role]
                        ws.save(folder, record, state)
                        result["removed"].append(role)
                        continue
                except (OSError, ValueError, KeyError, TypeError):
                    pass
                result["retained"].append(role)
            # Only empty generated directories. Never sweep logs, scratch or evidence.
            if a.idle and not state["trees"]:
                for name in ("trees", "scratch", "logs"):
                    try:
                        directory = ws.safe(task, name)
                        if plain_content(directory):
                            directory.rmdir()
                    except OSError:
                        pass
                try:
                    if not plain_content(task):
                        return result
                    task.rmdir()
                except OSError:
                    pass
                else:
                    ws.safe(folder, record).unlink()
        result["roles"] = sorted(state["trees"])
        return result
