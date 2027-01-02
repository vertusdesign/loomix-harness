"""Synthetic accounts, independent policy examples and real local process contention."""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import spend


LIMITS = dict(
    run_cents=100,
    task_cents=150,
    project_daily_cents=250,
    user_daily_cents=300,
    premium_per_task=2,
    parallel_premium=1,
)
ZERO = dict.fromkeys(LIMITS, 0)
CHILD = r"""
import json, os, sqlite3, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import spend
home = Path(sys.argv[2])
action, number, participants = sys.argv[3:6]
limits = json.loads(sys.argv[6])
if action in ("before-marker", "after-marker"):
    original = spend._verify_marker
    def stop(*args):
        if action == "after-marker":
            original(*args)
        os._exit(21)
    spend._verify_marker = stop
    spend.reserve(home, "P", "T", "shared", 100, False, limits)
    raise AssertionError()
if action == "interrupt":
    connect = sqlite3.connect
    class Interrupt(sqlite3.Connection):
        def commit(self):
            # Evict dirty pages so the next reader has to recover the hot journal.
            self.execute("PRAGMA cache_size=1")
            self.execute("CREATE TABLE interrupted(value BLOB)")
            self.execute("INSERT INTO interrupted VALUES (zeroblob(65536))")
            os._exit(19)
    sqlite3.connect = lambda *a, **kw: connect(*a, factory=Interrupt, **kw)
    spend.settle(home, "shared", 0)
    raise AssertionError()
prefix = "ready-" + action + "-"
(home.parent / (prefix + number)).touch()
deadline = time.monotonic() + 12
while len(list(home.parent.glob(prefix + "*"))) < int(participants):
    if time.monotonic() > deadline:
        raise AssertionError("Missing participants")
    time.sleep(0.01)
try:
    if action == "settle":
        spend.settle(home, "shared", int(number))
    else:
        op = "shared" if action == "same" else number
        spend.reserve(home, number, "task", op, 100, False, limits)
except ValueError as exc:
    print(str(exc))
    sys.exit(2)
# Deliberately lose the acknowledgement after commit.
os._exit(17)
"""


class Spend(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.home = self.base / "Budget # 1 Проба"
        self.db = self.home / "spend" / "ledger.sqlite3"

    def reserve(self, operation, cents, premium=False, project="P", task="T", limits=LIMITS, **kw):
        spend.reserve(self.home, project, task, operation, cents, premium, limits, **kw)

    def summary(self, **kw):
        return spend.summary(self.home, "P", "T", **kw)

    def child(self, action, number=0, participants=1):
        worktree = self.base / ("worktree-" + str(number))
        worktree.mkdir(exist_ok=True)
        env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
        env.update(HOME=str(self.base), USERPROFILE=str(self.base))
        process = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", "-c", CHILD, str(SCRIPTS),
             str(self.home), action, str(number), str(participants), json.dumps(LIMITS)],
            env=env, cwd=worktree, capture_output=True, timeout=25,
        )
        self.assertEqual(list(worktree.iterdir()), [])
        return process.returncode, process.stdout.decode().strip()

    def race(self, action, participants):
        with ThreadPoolExecutor(max_workers=participants) as pool:
            return list(pool.map(lambda n: self.child(action, n, participants), range(participants)))

    def test_preview_never_reserves_or_creates_and_rechecks(self):
        self.assertIsNone(spend.check(self.home, "P", "T", 100, True, LIMITS))
        self.assertEqual(self.summary()["task_held_count"], 0)
        with self.assertRaisesRegex(spend.UnknownOperation, "Unknown operation"):
            spend.settle(self.home, "absent", 0)
        self.assertFalse(self.home.exists())
        self.home.mkdir()
        self.reserve("one", 100, True)
        snapshot = self.db.read_bytes()
        spend.check(self.home, "P", "T", 50, False, LIMITS)
        with self.assertRaisesRegex(spend.CapacityExceeded, "task_cents"):
            self.reserve("two", 100, True)
        with self.assertRaisesRegex(spend.CapacityExceeded, "parallel_premium"):
            spend.check(self.home, "P", "T", 50, True, LIMITS)
        with self.assertRaisesRegex(spend.UnknownOperation, "Unknown operation"):
            spend.settle(self.home, "two", 0)
        self.assertEqual(self.db.read_bytes(), snapshot)

    def test_exact_money_boundaries_and_neighbors(self):
        with self.assertRaisesRegex(ValueError, "run_cents"):
            self.reserve("one", 101)
        self.reserve("one", 100)
        self.reserve("two", 50)
        with self.assertRaisesRegex(ValueError, "task_cents"):
            self.reserve("three", 1)
        self.assertEqual(spend.summary(self.home, "P", "T2")["task_cents"], 0)
        self.reserve("three", 100, task="T2")
        with self.assertRaisesRegex(ValueError, "project_daily_cents"):
            self.reserve("four", 1, task="T3")
        self.reserve("four", 50, project="Q")
        with self.assertRaisesRegex(ValueError, "user_daily_cents"):
            self.reserve("five", 1, project="Q")
        # The same project under a newer identity continues its limits.
        with self.assertRaisesRegex(ValueError, "project_daily_cents"):
            self.reserve("six", 1, task="T3", project=("New", "P"))
        with self.assertRaisesRegex(ValueError, "task_cents"):
            spend.check(self.home, ("New", "P"), "T", 1, False, dict(LIMITS, project_daily_cents=999, user_daily_cents=999))
        spend.check(self.home, "New", "T", 1, False, dict(LIMITS, user_daily_cents=999))
        self.assertEqual(self.summary()["task_cents"], 150)
        self.assertEqual(self.summary()["project_daily_cents"], 250)
        self.assertEqual(spend.summary(self.home, "Q", "T")["task_cents"], 50)
        self.assertEqual(spend.summary(self.home, "Q", "T")["user_daily_cents"], 300)
        spend.settle(self.home, "two", 0)
        self.reserve("five", 50)
        self.assertEqual(self.summary()["task_held_count"], 2)

    def test_zero_cost_and_quota_pools_are_independent_of_price(self):
        pool = dict(pool="account-window", units=2, capacity=3)
        with self.assertRaises(ValueError):
            self.reserve("one", 1, limits=ZERO)
        with self.assertRaises(ValueError):
            self.reserve("one", 0, True, limits=ZERO)
        self.reserve("one", 0, limits=ZERO, **pool)
        with self.assertRaisesRegex(spend.CapacityExceeded, "Quota"):
            spend.check(self.home, "Q", "T", 0, False, ZERO, **pool)
        spend.settle(self.home, "one", 0)
        with self.assertRaisesRegex(ValueError, "Quota"):
            self.reserve("two", 0, project="Q", limits=ZERO, **pool)
        self.reserve("two", 0, project="Q", limits=ZERO, **dict(pool, units=1))
        self.reserve("three", 0, limits=ZERO, **dict(pool, pool="next-window"))
        self.assertEqual(self.summary(pool="account-window")["pool_units"], 3)
        self.assertEqual(self.summary(pool="next-window")["pool_units"], 2)
        self.reserve("four", 1)
        with self.assertRaises(ValueError):
            self.reserve("five", 0, limits=ZERO)

    def test_rollover_overrun_premium_and_reconciliation(self):
        with patch.object(spend, "_today", return_value="2028-02-28"):
            self.reserve("one", 20, True)
            self.reserve("ordinary", 80)
            spend.settle(self.home, "ordinary", 70)
        with patch.object(spend, "_today", return_value="2028-02-29"):
            stats = self.summary()
            self.assertEqual(stats["user_daily_cents"], 20)
            self.assertEqual(stats["project_daily_cents"], 20)
            self.assertEqual(stats["task_cents"], 90)
            with self.assertRaisesRegex(ValueError, "parallel_premium"):
                self.reserve("neighbor", 1, True, project="Q")
            spend.settle(self.home, "one", 70)
            self.assertEqual(self.summary()["user_daily_cents"], 70)
            self.assertEqual(self.summary()["parallel_premium"], 0)
            self.reserve("two", 10, True)
            spend.settle(self.home, "two", 400)
            self.assertEqual(self.summary()["task_cents"], 540)
            with self.assertRaisesRegex(ValueError, "user_daily_cents"):
                self.reserve("neighbor", 0, project="Q")
        with patch.object(spend, "_today", return_value="2028-03-01"):
            spend.settle(self.home, "two", 400)
            stats = self.summary()
            self.assertEqual(stats["utc_day"], "2028-03-01")
            self.assertEqual(stats["user_daily_cents"], 0)
            self.assertEqual(stats["premium_per_task"], 2)
            self.assertEqual(stats["parallel_premium"], 0)
            with self.assertRaisesRegex(ValueError, "premium_per_task"):
                self.reserve("three", 0, True, limits=dict(LIMITS, task_cents=600))
            self.reserve("three", 0, True, project="Q")
        with patch.object(spend, "_today", return_value="2028-02-29"):
            with self.assertRaisesRegex(ValueError, "UTC clock"):
                self.reserve("clock", 0, project="Unused")

    def test_long_history_replaces_each_hold_once(self):
        caps = dict.fromkeys(LIMITS, 10000)
        pool = dict(pool="monthly", units=2, capacity=100)
        billed = 0
        for day in range(1, 11):
            with patch.object(spend, "_today", return_value=f"2030-04-{day:02d}"):
                ops = [f"{day}-{index}" for index in range(5)]
                for operation in ops:
                    self.reserve(operation, 7, True, limits=caps, **pool)
                # Reconcile yesterday's one outstanding run and four of today's.
                if day > 1:
                    spend.settle(self.home, f"{day - 1}-4", 3)
                    billed += 3
                for operation in reversed(ops[:4]):
                    spend.settle(self.home, operation, 5)
                    spend.settle(self.home, operation, 5)
                    billed += 5
                values = self.summary(pool="monthly")
                self.assertEqual(values["project_daily_cents"], 27 if day == 1 else 30)
                self.assertEqual(values["task_cents"], billed + 7)
                self.assertEqual(values["task_held_count"], 1)
                self.assertEqual(values["task_held_cents"], 7)
                self.assertEqual(values["premium_per_task"], day * 5)
                self.assertEqual(values["parallel_premium"], 1)
                self.assertEqual(values["pool_units"], 10 * day)
        with patch.object(spend, "_today", return_value="2030-05-01"):
            with self.assertRaisesRegex(ValueError, "Quota"):
                self.reserve("last", 0, limits=caps, **pool)

    def test_immutable_operation_and_safe_receipts(self):
        label = "opaque-operation-123"
        self.reserve(label, 50)
        with self.assertRaises(ValueError):
            self.reserve(label, 50)
        spend.settle(self.home, label, 0)
        snapshot = self.db.read_bytes()
        spend.settle(self.home, label, 0)
        with self.assertRaises(ValueError):
            spend.settle(self.home, label, 1)
        with self.assertRaises(ValueError):
            self.reserve(label, 30, project="Q")
        self.assertEqual(self.db.read_bytes(), snapshot)
        self.assertNotIn(label.encode(), snapshot)
        self.assertNotIn(label, json.dumps(self.summary()))
        self.assertEqual(self.summary()["task_held_count"], 0)

    def test_malformed_input_fails_before_storage(self):
        for invalid in (True, -1, 0.0, None, "5"):
            with self.subTest(value=invalid):
                with self.assertRaises(ValueError):
                    self.reserve("one", invalid)
                with self.assertRaises(ValueError):
                    spend.settle(self.home, "one", invalid)
                with self.assertRaises(ValueError):
                    self.reserve("one", 1, pool="q", units=invalid)
                with self.assertRaises(ValueError):
                    self.reserve("one", 1, pool="q", capacity=invalid)
                with self.assertRaises(ValueError):
                    self.reserve("one", 1, limits=dict(LIMITS, run_cents=invalid))
        for bad in (None, "", "x\n", "a b", "тест", "A" * 129):
            with self.assertRaises(ValueError):
                self.reserve(bad, 1)
            with self.assertRaises(ValueError):
                self.reserve("one", 1, task=bad)
        for bad in ({}, dict(LIMITS, other=0), [], None):
            with self.assertRaises(ValueError):
                self.reserve("one", 1, limits=bad)
        with self.assertRaises(ValueError):
            self.reserve("one", 1, units=1, capacity=3)
        with self.assertRaises(ValueError):
            self.reserve("one", 1, premium=1)
        with self.assertRaises(ValueError):
            spend.summary(Path("relative"), "P", "T")
        self.assertFalse(self.home.exists())

    def test_corrupt_date_is_not_disclosed(self):
        self.reserve("old", 10)
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("PRAGMA journal_mode=PERSIST")
            db.execute("UPDATE events_v1 SET entry=? WHERE sequence=1", ('["PRIVATE",1,0]',))
            db.commit()
        with self.assertRaises(ValueError) as caught:
            self.summary()
        self.assertNotIn("PRIVATE", str(caught.exception))

    def test_lost_spend_directory_never_resets_the_user_budget(self):
        self.reserve("old", 100, True)
        folder = self.db.parent
        backup = self.home / "offline"
        folder.rename(backup)
        with self.assertRaises(ValueError):
            self.reserve("new", 100)
        with self.assertRaises(ValueError):
            self.summary()
        with self.assertRaises(ValueError):
            spend.check(self.home, "Q", "T", 1, False, LIMITS)
        with self.assertRaisesRegex(ValueError, "Invalid budget ledger"):
            spend.settle(self.home, "old", 0)
        self.assertEqual(self.race("missing", 3), [(2, spend.INVALID)] * 3)
        self.assertFalse(folder.exists())
        backup.rename(folder)
        self.assertEqual(self.summary()["user_daily_cents"], 100)
        self.assertEqual(self.summary()["parallel_premium"], 1)

    def test_crash_during_first_use_restarts_before_any_charge(self):
        for action in ("before-marker", "after-marker"):
            with self.subTest(action=action):
                self.home = self.base / action
                self.assertEqual(self.child(action), (21, ""))
                marker = self.home / "spend.marker"
                self.assertEqual(marker.exists(), action == "after-marker")
                self.assertEqual(self.summary()["user_daily_cents"], 0)
                self.assertEqual(marker.exists(), action == "after-marker")
                self.reserve("shared", 100)
                self.assertTrue(marker.is_file())
                with self.assertRaisesRegex(ValueError, "already reserved"):
                    self.reserve("shared", 100)
                self.assertEqual(self.summary()["user_daily_cents"], 100)

    def test_lost_or_foreign_marker_blocks_existing_ledger(self):
        self.reserve("old", 100)
        marker = self.home / "spend.marker"
        original = marker.read_bytes()
        other = self.base / "other"
        spend.reserve(other, "P", "T", "second", 10, False, LIMITS)
        marker.unlink()
        for content in (None, b"", (other / "spend.marker").read_bytes()):
            with self.subTest(missing=content is None):
                if content is not None:
                    spend.check_private(marker, False, create=True)
                    marker.write_bytes(content)
                with self.assertRaises(ValueError):
                    self.reserve("new", 1)
                with self.assertRaises(ValueError):
                    self.summary()
                self.assertEqual(marker.read_bytes() if marker.exists() else None, content)
        marker.write_bytes(original)
        self.assertEqual(self.summary()["user_daily_cents"], 100)

    def test_damage_is_not_a_new_ledger(self):
        for damage in ("zero", "missing", "tail", "schema", "alias"):
            with self.subTest(damage=damage):
                self.home = self.base / damage
                self.reserve("old", 20)
                db = self.home / "spend" / "ledger.sqlite3"
                if damage == "zero":
                    db.write_bytes(b"")
                elif damage == "missing":
                    db.unlink()
                elif damage == "alias":
                    os.link(db, self.base / "other")
                else:
                    with closing(sqlite3.connect(db)) as writer:
                        writer.execute("PRAGMA journal_mode=PERSIST")
                        if damage == "tail":
                            writer.execute("DELETE FROM events_v1 WHERE sequence=1")
                        else:
                            writer.execute("CREATE TABLE unrelated(value INTEGER)")
                        writer.commit()
                before = db.read_bytes() if db.exists() else None
                with self.assertRaises(ValueError):
                    self.reserve("new", 5)
                with self.assertRaises(ValueError):
                    self.summary()
                self.assertEqual(db.read_bytes() if db.exists() else None, before)

    def test_first_process_race_uses_one_user_cap_after_lost_ack(self):
        results = self.race("different", 6)
        self.assertCountEqual(
            results, [(17, "")] * 3 + [(2, "Budget exceeded for user_daily_cents")] * 3,
        )
        self.assertEqual(self.summary()["user_daily_cents"], 300)

    def test_duplicate_reservations_interruption_and_conflicting_settlement(self):
        results = self.race("same", 3)
        duplicate = "Operation already reserved. Reconcile before continuing"
        self.assertCountEqual(results, [(17, "")] + [(2, duplicate)] * 2)
        self.assertEqual(self.child("interrupt"), (19, ""))
        self.assertEqual(self.summary()["user_daily_cents"], 100)
        results = self.race("settle", 2)
        self.assertCountEqual(
            results, [(17, ""), (2, "Conflicting final cost. Reconcile before continuing")],
        )
        self.assertEqual(self.summary()["user_daily_cents"], results.index((17, "")))

    def test_only_a_named_free_and_settled_run_uses_nothing_up(self):
        for name, cents in (("idle", 0), ("free", 0), ("billed", 5)):
            self.reserve(name, 0, True, limits=dict(LIMITS, premium_per_task=9))
            spend.settle(self.home, name, cents)
        self.assertEqual(self.summary()["premium_per_task"], 3)
        self.assertEqual(self.summary(unused=["idle"])["premium_per_task"], 2)
        # A charge or an open hold counts, whatever the caller says. An unknown name changes nothing.
        self.assertEqual(self.summary(unused=["idle", "billed", "absent"])["premium_per_task"], 2)
        wide = dict(LIMITS, premium_per_task=3)
        for unused in ((), ["billed"], ["absent"]):
            with self.assertRaises(spend.CapacityExceeded) as refused:
                spend.check(self.home, "P", "T", 0, True, wide, unused=unused)
            self.assertEqual(refused.exception.limit, "premium_per_task")
        spend.check(self.home, "P", "T", 0, True, wide, unused=["idle"])
        self.reserve("held", 0, True, limits=wide, unused=["idle"], pool="monthly", units=2, capacity=3)
        self.assertEqual(self.summary(unused=["idle", "held"])["premium_per_task"], 3)
        again = dict(limits=wide, pool="monthly", units=2, capacity=3)
        for unused, settle in ((["held"], True), ((), False), (["idle"], False)):
            with self.assertRaises(spend.CapacityExceeded) as refused:
                self.reserve("next", 0, unused=unused, **again)
            self.assertEqual(refused.exception.limit, "quota")
            if settle:
                spend.settle(self.home, "held", 0)
        self.reserve("next", 0, unused=["held"], **again)
        self.assertEqual(self.summary(pool="monthly")["pool_units"], 4)
