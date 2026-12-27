"""Local CAS with an independent, controller-only journal of trusted object IDs."""

from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
import re
import sqlite3

import lanes
from workspace import digest, need, parse, raw, replace

HEX = re.compile("[0-9a-f]{64}")
LIMIT = 16 * 1024 * 1024


class Store:
    """The controller owns this directory. Only objects/ may be evicted or shared as data."""

    def __init__(self, home, project):
        self.home = Path(home)
        need(self.home.is_absolute() and self.home == self.home.resolve(), "Use an absolute protected path")
        self.home.mkdir(mode=0o700, exist_ok=True)
        lanes.plain(self.home, True)
        self.objects = self.home / "objects"
        self.objects.mkdir(mode=0o700, exist_ok=True)
        lanes.plain(self.objects, True)
        self.path = self.home / "controller.sqlite"
        self.project = project
        with self.write() as db:
            db.execute("CREATE TABLE IF NOT EXISTS journal(k TEXT PRIMARY KEY, body BLOB NOT NULL, hash TEXT NOT NULL)")

    @contextmanager
    def write(self):
        lanes.plain(self.path)
        try:
            with closing(sqlite3.connect(str(self.path), timeout=5)) as db:
                db.execute("PRAGMA synchronous=FULL")
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    yield db
        except sqlite3.Error:
            raise ValueError("Controller journal unavailable. Use the independent native full run") from None

    def get(self, db, key):
        name = digest([self.project, key])
        row = db.execute("SELECT body, hash FROM journal WHERE k=?", (name,)).fetchone()
        if row is None:
            return None
        data = parse(row[0])
        need(digest([name, data]) == row[1], "Damaged controller record")
        return data

    def set(self, db, key, data):
        name = digest([self.project, key])
        db.execute("INSERT OR REPLACE INTO journal VALUES (?, ?, ?)", (name, raw(data), digest([name, data])))

    def blob(self, receipt):
        data = raw(receipt)
        need(len(data) <= LIMIT, "Split the native group")
        address = sha256(data).hexdigest()
        lanes.plain(self.objects, True)
        replace(self.objects, address, data)
        need(self.load(address) == receipt, "Could not confirm the saved object")
        return address

    def load(self, address):
        try:
            need(HEX.fullmatch(address), "Invalid receipt ID")
            lanes.plain(self.objects, True)
            path = self.objects / address
            if not lanes.plain(path):
                return None
            with path.open("rb") as stream:
                data = stream.read(LIMIT + 1)
            if len(data) <= LIMIT and sha256(data).hexdigest() == address:
                return parse(data)
        except (OSError, ValueError, TypeError, RecursionError):
            pass
        return None
