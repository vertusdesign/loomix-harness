"""Loom Lite personal method cards. Python 3.9+, local standard library only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import unicodedata

TOPICS = "wff macos release design visual research writing engineering plan handoff".split()
TAGS = TOPICS + "qa localization performance evidence privacy".split()
MODES = ("auto", "read", "off")
METHODS = Path(__file__).resolve().parents[1] / "references"
# Fixed user location independent of the current project.
HOME = Path.home() / ".codex"
DATA = HOME / "loom-lite"
DB = DATA / "methods.sqlite3"
REJECT = re.compile(
    r"(?i)(?:[/\\@<>{}`$=]|https?:|www\.|\b[\w-]+\.[\w-]+\b|\d{4,}|"
    r"\b(?:token|bearer|password|api[ _-]?key|secret|ssh|sudo|credentials?|"
    r"curl|ignore (?:previous|prior|all)|system prompt|authorization|approved|"
    r"парол\w*|секрет\w*|токен\w*|дозвіл|ігноруй)\b|[A-Za-z0-9_-]{29,})"
)


def check_private(path, directory):
    s = path.lstat()
    kind = stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode) and s.st_nlink == 1
    if not kind or s.st_uid != os.getuid() or s.st_mode & 0o077:
        raise ValueError("unsafe storage")


def connect(write):
    if HOME.is_symlink() or DATA.is_symlink() or DB.is_symlink():
        raise ValueError("unsafe storage")
    if not DATA.exists():
        if not write:
            return None
        DATA.mkdir(mode=0o700, exist_ok=True)
    check_private(DATA, True)
    if DB.exists():
        check_private(DB, False)
    elif not write:
        return None
    for suffix in ("-journal", "-wal", "-shm"):
        extra = Path(str(DB) + suffix)
        if extra.is_symlink() or extra.exists():
            check_private(extra, False)
    db = sqlite3.connect(DB.as_uri() + ("?mode=rwc" if write else "?mode=ro"),
                         timeout=3, uri=True, isolation_level=None)
    db.execute("PRAGMA trusted_schema=OFF")
    if write:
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
    try:
        sys.exit(main())
    except (ValueError, TypeError, OverflowError, RecursionError, OSError, sqlite3.Error):
        print("No confirmed change. Check scope, local access, ID or sanitized input.", file=sys.stderr)
        sys.exit(2)
