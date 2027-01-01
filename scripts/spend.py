"""Serialize local cost and quota reservations across cooperating worktrees."""

import hashlib
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing, contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import NamedTuple, Optional

from journal import check_private
from workspace import need, safe


MONEY = ("run_cents", "task_cents", "project_daily_cents", "user_daily_cents")
PREMIUM = ("premium_per_task", "parallel_premium")
DATABASE = "ledger.sqlite3"
MARKER = "spend.marker"
SCHEMA = "CREATE TABLE events_v1 (sequence INTEGER PRIMARY KEY, entry TEXT NOT NULL)"
INVALID = "Invalid budget ledger. Reconcile before continuing"


class CapacityExceeded(ValueError):
    """The applicable budget or quota declined this request before any reservation."""

    def __init__(self, limit):
        super().__init__("Quota exhausted" if limit == "quota" else "Budget exceeded for " + limit)
        self.limit = limit


class UnknownOperation(ValueError):
    """The local ledger has no record of the requested operation."""


def _today():
    return datetime.now(timezone.utc).date().isoformat()


def _key(label):
    need(type(label) is str and re.fullmatch(r"[!-~]{1,128}", label), "Invalid budget ID")
    return hashlib.sha256(label.encode("ascii")).hexdigest()


def _stored_key(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value)


def _amount(value):
    return type(value) is int and value >= 0


def _connect(folder, write, create=False):
    path = folder / DATABASE
    need(check_private(path, False, create), INVALID)
    journal = folder / (DATABASE + "-journal")
    check_private(journal, False)
    for suffix in ("-wal", "-shm"):
        need(not check_private(folder / (DATABASE + suffix), False), INVALID)
    # SQLite needs write access to recover a hot rollback journal even when
    # the first command after a crash only checks capacity. Never create a DB here.
    uri = path.as_uri() + "?mode=rw"
    db = sqlite3.connect(uri, uri=True, timeout=5, isolation_level=None)
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        # Keep the explicitly owned rollback file even under an elevated Windows token.
        need(db.execute("PRAGMA journal_mode=PERSIST").fetchone() == ("persist",), INVALID)
        db.execute("PRAGMA journal_size_limit=0")
        db.execute("PRAGMA synchronous=FULL")
        if write:
            # Open the database first. Recovery can remove a hot journal.
            db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
            check_private(journal, False, create=True)
            db.execute("BEGIN IMMEDIATE")
        else:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
        return db
    except BaseException:
        db.close()
        raise


def _initialize(folder):
    # Publish only a complete, empty ledger. Two first writers can race here.
    stage = folder.with_name(".spend-" + secrets.token_hex(16))
    check_private(stage, True, create=True)
    try:
        with closing(_connect(stage, True, create=True)) as db:
            db.execute(SCHEMA)
            identity = secrets.token_hex(32)
            db.execute("INSERT INTO events_v1 VALUES (-1, ?)", (identity,))
            initial = hashlib.sha256(identity.encode("ascii")).hexdigest()
            db.execute("INSERT INTO events_v1 VALUES (0, ?)", (initial,))
            db.commit()
        if os.name == "posix":
            _sync_directory(stage)
        try:
            stage.rename(folder)
        except OSError:
            if not check_private(folder, True):
                raise
        if os.name == "posix":
            _sync_directory(folder.parent)
    finally:
        if stage.exists():
            for name in (DATABASE, DATABASE + "-journal"):
                (stage / name).unlink(missing_ok=True)
            stage.rmdir()


def _sync_directory(path):
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _verify_marker(marker, identity, empty, create):
    """Publish the identity under the SQLite writer lock before any charge can commit."""
    expected = identity.encode("ascii")
    if not check_private(marker, False):
        # A crash between publishing an empty database and its marker is recoverable.
        need(empty, INVALID)
        if not create:
            return
        stage = marker.with_name(".marker-" + secrets.token_hex(16))
        check_private(stage, False, create=True)
        try:
            with stage.open("wb") as stream:
                stream.write(expected)
                stream.flush()
                os.fsync(stream.fileno())
            stage.rename(marker)
            if os.name == "posix":
                _sync_directory(marker.parent)
        finally:
            stage.unlink(missing_ok=True)
    need(marker.stat().st_size == len(expected) and marker.read_bytes() == expected, INVALID)


class _Cost(NamedTuple):
    project: str
    task: str
    cents: int
    premium: bool
    pool: Optional[str]
    units: int
    settled: str = ""


def _replay(db):
    """Sequence zero holds a checksum of the complete stream, including its tail."""
    need(db.execute("SELECT sql FROM sqlite_master").fetchall() == [(SCHEMA,)], INVALID)
    need(db.execute("PRAGMA quick_check").fetchall() == [("ok",)], INVALID)
    rows = db.execute("SELECT sequence, entry FROM events_v1 ORDER BY sequence")
    origin = rows.fetchone()
    need(origin and origin[0] == -1 and _stored_key(origin[1]), INVALID)
    head = rows.fetchone()
    need(head and head[0] == 0, INVALID)
    digest = hashlib.sha256(origin[1].encode("ascii"))
    charges = {}
    previous = ""
    for expected, (number, entry) in enumerate(rows, 1):
        need(number == expected and type(entry) is str, INVALID)
        digest.update((entry + "\n").encode("ascii"))
        event = json.loads(entry)
        need(type(event) is list and len(event) in (3, 8), INVALID)
        day, operation = event[:2]
        need(date.fromisoformat(day).isoformat() == day and day >= previous, INVALID)
        previous = day
        if len(event) == 8:
            project, task, cents, premium, pool, units = event[2:]
            need(all(_stored_key(key) for key in (operation, project, task)), INVALID)
            need(pool is None or _stored_key(pool), INVALID)
            need(_amount(cents) and type(premium) is bool and _amount(units), INVALID)
            need(operation not in charges and (pool is not None or units == 0), INVALID)
            charges[operation] = _Cost(project, task, cents, premium, pool, units)
        else:
            cost = charges.get(operation)
            need(cost and not cost.settled and _amount(event[2]), INVALID)
            charges[operation] = cost._replace(cents=event[2], settled=day)
    need(head[1] == digest.hexdigest(), INVALID)
    return charges, previous, digest, origin[1]


@contextmanager
def _ledger(home, write=False, create=False):
    need(
        isinstance(home, Path) and home.is_absolute() and home.name
        and ".." not in home.parts and not home.drive.startswith("\\\\"),
        "Use a trusted absolute local budget directory",
    )
    try:
        safe(home.parent, home.name)
        need(not home.exists() or home.is_dir(), INVALID)
        folder = home / "spend"
        marker = home / MARKER
        marked = check_private(marker, False)
        if not check_private(folder, True):
            need(not marked, INVALID)
            if not create:
                yield {}, _today(), None
                return
            if not home.exists():
                check_private(home, True, create=True)
            _initialize(folder)
        with closing(_connect(folder, write)) as db:
            try:
                charges, previous, digest, identity = _replay(db)
            except (TypeError, ValueError, OverflowError, RecursionError):
                raise ValueError(INVALID) from None
            _verify_marker(marker, identity, not charges, create)
            today = _today()
            need(today >= previous, "Check the UTC clock before continuing")

            def append(*fields):
                entry = json.dumps((today, *fields), separators=(",", ":"))
                digest.update((entry + "\n").encode("ascii"))
                db.execute("INSERT INTO events_v1(entry) VALUES (?)", (entry,))
                db.execute("UPDATE events_v1 SET entry=? WHERE sequence=0", (digest.hexdigest(),))

            yield charges, today, append
            if write:
                db.commit()
    except (OSError, sqlite3.Error, UnicodeError):
        raise ValueError(INVALID) from None


def _usage(charges, today, project, task, pool, unused=()):
    totals = dict.fromkeys(MONEY[1:] + PREMIUM, 0)
    totals.update(utc_day=today, task_held_cents=0, task_held_count=0, pool_units=0)
    unused = {_key(operation) for operation in unused}
    for operation, cost in charges.items():
        held = not cost.settled
        # The caller names launches that never started. The ledger still has to show a final charge of zero.
        idle = operation in unused and not held and not cost.cents
        if cost.pool == pool and not idle:
            totals["pool_units"] += cost.units
        if held and cost.premium:
            totals["parallel_premium"] += 1
        if held or cost.settled == today:
            totals["user_daily_cents"] += cost.cents
            if cost.project in project:
                totals["project_daily_cents"] += cost.cents
        if cost.project in project and cost.task == task:
            totals["task_cents"] += cost.cents
            totals["premium_per_task"] += int(cost.premium and not idle)
            if held:
                totals["task_held_count"] += 1
                totals["task_held_cents"] += cost.cents
    return totals


def _projects(project):
    """One project, or its current identity followed by earlier ones whose spending still counts."""
    return tuple(_key(name) for name in ((project,) if type(project) is str else project))


def summary(home, project, task, *, pool=None, unused=()):
    """Report amounts already committed, including holds. Never expose operation IDs."""
    project, task = _projects(project), _key(task)
    pool = None if pool is None else _key(pool)
    with _ledger(home) as (charges, today, _):
        return _usage(charges, today, project, task, pool, unused)


def _admit(home, project, task, operation, cents, premium, limits, pool, units, capacity, unused):
    project, task = _projects(project), _key(task)
    need(
        type(limits) is dict and set(limits) == set(MONEY + PREMIUM)
        and all(_amount(value) for value in limits.values()),
        "Invalid budget limits",
    )
    need(_amount(cents) and type(premium) is bool, "Invalid cost estimate")
    need(_amount(units) and _amount(capacity), "Invalid quota")
    need(pool is not None or units == capacity == 0, "Missing quota pool")
    pool = None if pool is None else _key(pool)
    write = operation is not None
    with _ledger(home, write, write) as (charges, today, append):
        need(operation not in charges, "Operation already reserved. Reconcile before continuing")
        used = _usage(charges, today, project, task, pool, unused)
        for key in MONEY:
            if used.get(key, 0) + cents > limits[key]:
                raise CapacityExceeded(key)
        if premium:
            for key in PREMIUM:
                if used[key] >= limits[key]:
                    raise CapacityExceeded(key)
        if used["pool_units"] + units > capacity:
            raise CapacityExceeded("quota")
        if write:
            append(operation, project[0], task, cents, premium, pool, units)


def check(home, project, task, cents, premium, limits, *, pool=None, units=0, capacity=0, unused=()):
    """Preview current capacity without reserving it or creating storage."""
    _admit(home, project, task, None, cents, premium, limits, pool, units, capacity, unused)


def reserve(home, project, task, operation, cents, premium, limits, *, pool=None, units=0, capacity=0, unused=()):
    """Only a successful first reservation may precede the operation."""
    _admit(home, project, task, _key(operation), cents, premium, limits, pool, units, capacity, unused)


def settle(home, operation, actual_cents):
    """Resolve one hold once. A repeated identical final receipt is harmless."""
    operation = _key(operation)
    need(_amount(actual_cents), "Invalid final cost")
    with _ledger(home, write=True) as (charges, _, append):
        cost = charges.get(operation)
        if not cost:
            raise UnknownOperation("Unknown operation. Reconcile before continuing")
        if cost.settled:
            need(cost.cents == actual_cents, "Conflicting final cost. Reconcile before continuing")
        else:
            append(operation, actual_cents)
