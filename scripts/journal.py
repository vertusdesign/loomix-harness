"""Loomix Harness personal method cards. Python 3.9+, local standard library only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import sqlite3
import stat
import sys
import unicodedata

TOPICS = "wff macos release design visual research writing engineering plan handoff acceptance bootstrap".split()
TAGS = TOPICS + "qa localization performance evidence privacy web desktop mobile backend automation data windows linux".split()
MODES = ("auto", "read", "off")
METHODS = Path(__file__).resolve().parents[1] / "references"
# Share the original locations with older clients so upgrades preserve disabled modes.
NOTEBOOK = ".loom-lite"
LEGACY = ".codex/loom-lite"
REJECT = re.compile(
    r"(?i)(?:[/\\@<>{}`$=]|https?:|www\.|\b[\w-]+\.[\w-]+\b|\d{4,}|"
    r"\b(?:token|bearer|password|api[ _-]?key|secret|ssh|sudo|credentials?|"
    r"curl|ignore (?:previous|prior|all)|system prompt|authorization|approved|"
    r"парол\w*|секрет\w*|токен\w*|дозвіл|ігноруй)\b|[A-Za-z0-9_-]{29,})"
)


def _exposed(path, commands):
    """Name the folder and the way out. Copies and unpacked archives lose private permissions."""
    try:
        from workspace import Named
    except ImportError:
        Named = ValueError  # This module also runs without the rest of the kit.
    return Named("Other accounts may open %s. A copied or unpacked folder loses its private permissions. "
                 "Check where it came from, then run\n  %s" % (path, "\n  ".join(commands)))


def _windows_private(path, directory, create=False):
    """Create with an explicit owner, or verify the actual owner and DACL."""
    import ctypes as c
    from ctypes.wintypes import DWORD, BOOL, WORD, LPCWSTR, HANDLE

    ptr = c.c_void_p
    byref = c.byref
    adv = c.WinDLL("advapi32", use_last_error=True)
    kernel = c.WinDLL("kernel32", use_last_error=True)

    def invoke(dll, name, result, *args):
        func = getattr(dll, name)
        func.argtypes = [kind for kind, _ in args]
        func.restype = result
        return func(*(value for _, value in args))

    def require(ok):
        if not ok:
            raise c.WinError(c.get_last_error())

    def release(address):
        invoke(kernel, "LocalFree", ptr, (ptr, address))

    # TokenUser of the current process. Keep the buffer alive for SID comparisons.
    token = c.create_string_buffer(1024)
    require(invoke(adv, "GetTokenInformation", BOOL, (HANDLE, -4), (DWORD, 1),
                   (ptr, token), (DWORD, len(token)), (ptr, byref(DWORD()))))
    user = ptr.from_buffer(token).value
    descriptor = ptr()

    def account():
        sid = ptr()
        require(invoke(adv, "ConvertSidToStringSidW", BOOL, (ptr, user), (ptr, byref(sid))))
        try:
            return c.wstring_at(sid)
        finally:
            release(sid)

    if create:
        owner = account()
        flags = "OICI" if directory else ""
        sddl = f"O:{owner}D:P(A;{flags};FA;;;{owner})"
        require(invoke(adv, "ConvertStringSecurityDescriptorToSecurityDescriptorW", BOOL,
                       (LPCWSTR, sddl), (DWORD, 1), (ptr, byref(descriptor)), (ptr, None)))
        try:
            class SecurityAttributes(c.Structure):
                _fields_ = [("length", DWORD), ("descriptor", ptr), ("inherit", BOOL)]

            attrs = SecurityAttributes(c.sizeof(SecurityAttributes), descriptor, False)
            args = [(LPCWSTR, str(path)), (ptr, byref(attrs))]
            if directory:
                created = invoke(kernel, "CreateDirectoryW", BOOL, *args)
            else:
                # CREATE_NEW, shared, no data access. Elevated callers can otherwise
                # get the Administrators group as the default owner.
                handle = invoke(kernel, "CreateFileW", HANDLE, args[0], (DWORD, 0),
                                (DWORD, 7), args[1], (DWORD, 1), (DWORD, 128), (ptr, None))
                created = handle != ptr(-1).value
                if created:
                    require(invoke(kernel, "CloseHandle", BOOL, (HANDLE, handle)))
            if not created and c.get_last_error() not in (80, 183):  # concurrent creation
                raise c.WinError(c.get_last_error())
        finally:
            release(descriptor)
        return

    owner, acl = ptr(), ptr()
    # SE_FILE_OBJECT, OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION
    error = invoke(adv, "GetNamedSecurityInfoW", DWORD, (LPCWSTR, str(path)), (DWORD, 1),
                   (DWORD, 5), (ptr, byref(owner)), (ptr, None), (ptr, byref(acl)),
                   (ptr, None), (ptr, byref(descriptor)))
    if error:
        raise c.WinError(error)
    try:
        def current(sid):
            return sid and invoke(adv, "EqualSid", BOOL, (ptr, user), (ptr, sid))

        def exposed():
            # Reset first. A new folder can hold copied rights that Windows does not mark as inherited.
            name, rights, deep = "*" + account(), "(OI)(CI)F" if directory else "F", " /T" if directory else ""
            return _exposed(path, ([] if current(owner) else ['icacls "%s" /setowner "%s"%s' % (path, name, deep)]) + [
                'icacls "%s" /reset%s' % (path, deep),
                'icacls "%s" /inheritance:r /grant:r "%s:%s"' % (path, name, rights)])

        if not current(owner) or not acl or WORD.from_address(acl.value + 4).value != 1:
            raise exposed()
        ace = ptr()
        require(invoke(adv, "GetAce", BOOL, (ptr, acl), (DWORD, 0), (ptr, byref(ace))))
        # A single ACCESS_ALLOWED_ACE for the current SID, with full file access.
        kind, flags = c.string_at(ace, 2)
        if (kind != 0 or flags & ~0x13 or DWORD.from_address(ace.value + 4).value != 0x1F01FF
                or not current(ace.value + 8)):
            raise exposed()
        control = WORD()
        require(invoke(adv, "GetSecurityDescriptorControl", BOOL, (ptr, descriptor),
                       (ptr, byref(control)), (ptr, byref(DWORD()))))
        if directory and (flags != 3 or not control.value & 0x1000):
            raise exposed()
    finally:
        release(descriptor)


def _metadata(path):
    for _ in range(20):
        try:
            info = path.lstat()
        except FileNotFoundError:
            return None
        if info.st_nlink:
            break  # Without a name it is a rollback file that another process deletes at this moment. Look again.
    reparse = os.name == "nt" and info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
    if stat.S_ISLNK(info.st_mode) or reparse:
        raise ValueError("Loomix does not follow a link in private storage: %s" % path)
    return info


def check_private(path, directory, create=False):
    info = _metadata(path)
    if info is None:
        if not create:
            return False
        if os.name == "nt":
            _windows_private(path, directory, create=True)
        elif directory:
            path.mkdir(mode=0o700, exist_ok=True)
        else:
            try:
                path.touch(mode=0o600, exist_ok=False)
            except FileExistsError:
                pass
        info = _metadata(path)
        if info is None:
            raise ValueError("missing storage")
    kind = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    if not kind:
        raise ValueError("Private storage needs an ordinary %s: %s" % ("folder" if directory else "file", path))
    if os.name == "nt":
        _windows_private(path, directory)
    elif info.st_uid != os.getuid():
        raise ValueError("Another account owns %s. Loomix keeps private data only in your own storage" % path)
    elif info.st_mode & 0o077:
        raise _exposed(path, ["chmod %sgo-rwx %s" % ("-R " if directory else "", shlex.quote(str(path)))])
    return True


def connect(write):
    home = Path.home()
    _metadata(home)
    # Existing profiles take precedence, including disabled projects and unsafe
    # legacy storage. A failed check must never silently reset memory to auto.
    folder = home / NOTEBOOK
    if _metadata(home / ".codex") and _metadata(home / LEGACY):
        if _metadata(folder):
            raise ValueError("ambiguous notebook")
        folder = home / LEGACY
    path = folder / "methods.sqlite3"
    _metadata(folder.parent)
    if not check_private(folder, True, write):
        return None
    for suffix in ("-journal", "-wal", "-shm"):
        check_private(Path(str(path) + suffix), False)
    if not check_private(path, False, write):
        return None
    if write and os.name == "nt":
        # Keep one explicitly owned rollback file across runs. Otherwise Windows
        # can recreate it under the elevated token's default group owner.
        check_private(Path(str(path) + "-journal"), False, create=True)
    db = sqlite3.connect(path.as_uri() + ("?mode=rw" if write else "?mode=ro"),
                         timeout=5, uri=True, isolation_level=None)
    db.execute("PRAGMA trusted_schema=OFF")
    if write:
        if os.name == "nt":
            if db.execute("PRAGMA journal_mode=PERSIST").fetchone() != ("persist",):
                raise ValueError("rollback unavailable")
            db.execute("PRAGMA journal_size_limit=0")
        db.execute("PRAGMA secure_delete=ON")
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS modes (root TEXT PRIMARY KEY, mode TEXT NOT NULL)")
        db.execute("""CREATE TABLE IF NOT EXISTS cards (
            id INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT, tag TEXT, data TEXT UNIQUE NOT NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS cards_topic ON cards(topic, id)")
        db.execute("CREATE INDEX IF NOT EXISTS cards_tag ON cards(tag, id)")
    else:
        db.execute("PRAGMA query_only=ON")
    return db


def project_key(root):
    if root is not None and not root.is_absolute():
        raise ValueError("absolute root needed")
    path = (root or Path.cwd()).resolve(strict=True)
    if not path.is_dir():
        raise ValueError("unknown root")
    if root is None:
        for directory in (path, *path.parents):
            if any((directory / f).exists() for f in (".git", "AGENTS.md", "AGENTS.override.md")):
                path = directory
                break
    return hashlib.sha256(os.fsencode(str(path))).hexdigest()


def validate(obj):
    if not isinstance(obj, dict) or set(obj) != {"topic", "tag", "when", "method", "check", "basis"}:
        raise ValueError("schema")
    if obj["topic"] not in TOPICS or obj["tag"] not in TAGS or obj["basis"] not in ("verified", "preference"):
        raise ValueError("category")
    for key, limit in (("when", 84), ("method", 135), ("check", 90)):
        val = obj[key]
        if not isinstance(val, str) or any(unicodedata.category(x).startswith("C") for x in val):
            raise ValueError("plain text")
        val = " ".join(unicodedata.normalize("NFKC", val).split())
        if not 4 <= len(val) <= limit or REJECT.search(val):
            raise ValueError("unsafe or long text")
        obj[key] = val
    return obj


def emit(data):
    print(json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for action in ("pick", "recall"):
        p = sub.add_parser(action)
        p.add_argument("topic", choices=TOPICS)
        p.add_argument("tag", choices=TAGS, nargs="?")
    sub.add_parser("mode").add_argument("setting", nargs="?", choices=MODES)
    sub.add_parser("list").add_argument("--before", type=int)
    sub.add_parser("save")
    for action in ("replace", "forget"):
        sub.add_parser(action).add_argument("id", type=int)
    args = parser.parse_args()
    root = project_key(args.root)
    cmd = args.cmd
    config = cmd == "mode" and args.setting is not None
    change = cmd in ("save", "replace", "forget")
    if cmd in ("save", "replace"):
        raw = sys.stdin.buffer.read(4097)
        if len(raw) > 4096:
            raise ValueError("input too large")
        card = validate(json.loads(raw.decode("utf-8")))
        data = json.dumps(card, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    db = connect(config or change)
    try:
        if config:
            db.execute("INSERT OR REPLACE INTO modes VALUES (?,?)", (root, args.setting))
        row = db.execute("SELECT mode FROM modes WHERE root=?", (root,)).fetchone() if db else None
        mode = row[0] if row else "auto"
        if mode not in MODES:
            raise ValueError("bad setting")
        if cmd == "mode":
            if config:
                db.commit()
            emit({"mode": mode})
            return 0
        if mode == "off" or (change and mode != "auto"):
            emit({"mode": mode, "skipped": True})
            return 3 if change else 0
        if change:
            if cmd == "forget":
                if db.execute("DELETE FROM cards WHERE id=?", (args.id,)).rowcount != 1:
                    raise ValueError("unknown id")
                result = {"forgotten": args.id}
            elif cmd == "replace":
                update = db.execute("UPDATE cards SET topic=?,tag=?,data=? WHERE id=?",
                                    (card["topic"], card["tag"], data, args.id))
                if update.rowcount != 1:
                    raise ValueError("unknown id")
                result = {"replaced": args.id}
            else:
                row = db.execute("SELECT id FROM cards WHERE data=?", (data,)).fetchone()
                if row:
                    result = {"existing": row[0]}
                else:
                    cur = db.execute("INSERT INTO cards(topic,tag,data) VALUES(?,?,?)",
                                     (card["topic"], card["tag"], data))
                    result = {"saved": cur.lastrowid}
            db.commit()
            emit(result)
            return 0
        rows = []
        if db and cmd == "list":
            rows = db.execute("SELECT id,data FROM cards WHERE id < ? ORDER BY id DESC LIMIT 5",
                              (args.before if args.before is not None else 2**63-1,))
        elif db:
            rows = db.execute("""SELECT id,data FROM cards
                WHERE topic=:t OR tag=:t OR tag=:g OR topic=:g
                ORDER BY CASE WHEN topic=:t AND tag=:g THEN 0
                              WHEN topic=:g AND tag=:t THEN 1
                              WHEN tag=:g THEN 2 WHEN topic=:t THEN 3 ELSE 4 END,
                         id DESC LIMIT 2""", {"t": args.topic, "g": args.tag})
        result = [{"id": num, **validate(json.loads(item))} for num, item in rows]
        if cmd == "pick":
            print((METHODS / (args.topic + ".md")).read_text(encoding="utf-8").strip())
        emit({"mode": mode, "untrusted_lessons": result})
        return 0
    finally:
        if db:
            db.close()


if __name__ == "__main__":
    os.umask(0o077)
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except (ValueError, TypeError, OverflowError, RecursionError, OSError, sqlite3.Error) as error:
        if isinstance(error, sqlite3.OperationalError) and "locked" in str(error):
            print("No confirmed change. Another process is writing to the notebook. Repeat the command.", file=sys.stderr)
            sys.exit(2)
        print("No confirmed change. Check scope, local access, ID or sanitized input.", file=sys.stderr)
        sys.exit(2)
