"""Bounded local diagnostics. Never used to authorize a gate."""

import json
import re
import time
import sys
from contextlib import contextmanager, ExitStack
from datetime import datetime, timezone

from workspace import CACHE, VERSION, digest, read, safe, settings, replace

LOG = CACHE + "timings.json"
REASONS = ("auto", "first", "fix", "review", "integration", "environment", "retry", "scope", "regression")


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def task_key(task):
    """A new requirement set starts a fresh failure streak. Retain no task ID or text."""
    if task.get("id") and task.get("E1"):
        return digest([task["id"], task["E1"]])
    return None


def policy_key(cfg, level):
    return digest([VERSION, sys.version, sys.platform, sys.executable, settings(cfg), level])


def valid(row):
    keys = {"candidate", "policy", "scope"}
    if type(row) is dict and "task_key" in row:
        keys.add("task_key")
    when = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}\+00:00"

    def interval(item, fields):
        if type(item) is dict and "stage" in fields and "selection" in item:
            if not re.fullmatch("[a-f0-9]{64}", item["selection"]):
                return False
            fields = fields | {"selection"}
        return (type(item) is dict and set(item) in (fields, fields | {"ms", "end"})
                and re.fullmatch(when, item["start"], re.ASCII)
                and ("ms" not in item or (type(item["ms"]) is int and item["ms"] >= 0
                                          and re.fullmatch(when, item["end"], re.ASCII))))

    return (interval(row, keys | set("run action reason changes start stages status".split()))
            and all(re.fullmatch("[a-f0-9]{64}", row[k]) for k in keys)
            and re.fullmatch("[a-f0-9]{32}", row["run"])
            and row["action"] in {"preflight", "test", "qualify"}
            and row["reason"] in (*REASONS, "changed", "next-stage")
            and row["status"] in {"running", "failed", "qualified", "tested", "preflight-passed"}
            and type(row["changes"]) is list and set(row["changes"]) <= keys - {"task_key"}
            and type(row["stages"]) is list
            and all(interval(s, {"stage", "start", "status"})
                    and s["status"] in {"failed", "passed"}
                    and re.fullmatch("composition|recheck|queue/(?:worker|delivery)|adapter/[a-z0-9_-]{1,64}", s["stage"])
                    for s in row["stages"]))


def history(root):
    path = safe(root, LOG)
    if not path.is_file():
        return []
    try:
        if path.stat().st_size <= 8 * 1024**2:
            rows = read(root, LOG)
            if type(rows) is list and len(rows) <= 50 and all(map(valid, rows)):
                return rows
    except (ValueError, KeyError, TypeError, RecursionError):
        pass
    raise ValueError("Preserve malformed timing history separately")


def interrupted(row):
    """Ctrl-C ends a run without a result. Earlier versions read the same record as an unfinished run."""
    return row["status"] == "running" and "end" in row


class Attempt:
    def __init__(self, root, p, cfg, action, reason, run):
        self.root, self.rows = root, history(root)
        old = self.rows[-1] if self.rows else {}
        facts = {"candidate": p["candidate"], "policy": policy_key(cfg, p["level"]),
                 "scope": digest(p.get("task", {}))}
        changes = [key for key in facts if old and old.get(key) != facts[key]]
        if reason == "auto":
            reason = ("first" if not old else "changed" if changes
                      else "next-stage" if old.get("action") != action else "retry")
        self.row = dict(facts, run=run, action=action, reason=reason, changes=changes,
                        start=utc(), stages=[], status="running")
        key = task_key(p.get("task", {}))
        if key:
            self.row["task_key"] = key
        self.timer = time.monotonic()
        self.rows = self.rows[-49:] + [self.row]
        self.flush()

    def flush(self):
        # Prune whole older attempts before the bounded reader would reject its own log.
        data = json.dumps(self.rows, separators=(",", ":")).encode("ascii")
        while len(self.rows) > 1 and len(data) > 8 * 1024**2:
            self.rows.pop(0)
            data = json.dumps(self.rows, separators=(",", ":")).encode("ascii")
        replace(self.root, LOG, data)

    @contextmanager
    def stage(self, name):
        start = time.monotonic()
        row = dict(stage=name, start=utc(), status="failed")
        self.row["stages"].append(row)
        try:
            yield
            row["status"] = "passed"
        finally:
            row.update(end=utc(), ms=round((time.monotonic() - start) * 1000))
            self.flush()

    @contextmanager
    def waiting(self, kind, manager):
        """Record acquisition once per batch, including timeouts. Do not time the body."""
        with ExitStack() as stack:
            with self.stage("queue/" + kind):
                grant = stack.enter_context(manager)
            yield grant

    def finish(self, status):
        self.row.update(end=utc(), ms=round((time.monotonic() - self.timer) * 1000), status=status)
        self.flush()
