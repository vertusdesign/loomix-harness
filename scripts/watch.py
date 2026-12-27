"""Observe a trusted local reporter without launching or controlling any process."""

import re
import time

from intake import read_local
from workspace import need, parse

BAD = "Check run, reporter and deadline"
STATES = ("running", "failed", "cancelled", "finished", "unknown", "backoff")


def register(sub):
    p = sub.add_parser("watch", allow_abbrev=False, help="Wait for a matching local status event")
    p.add_argument("--input", required=True)
    p.add_argument("--run", required=True, help="Unique opaque run ID, 32 lowercase hex digits")
    p.add_argument("--timeout", type=int, default=60)
    p.add_argument("--idle", type=int, default=60)


def validate(row, run):
    need(type(row) is dict and set(row) == {"run", "sequence", "total", "done", "state", "code", "retry_ms"}, BAD)
    need(row["run"] == run and row["state"] in STATES, BAD)
    for key in ("sequence", "total", "done", "retry_ms"):
        need(type(row[key]) is int and 0 <= row[key] < 2**63, BAD)
    need(0 < row["total"] and row["done"] <= row["total"], BAD)
    code = row["code"]
    if row["state"] == "finished":
        need(type(code) is int and code == 0 and row["done"] == row["total"], BAD)
    elif row["state"] == "failed":
        need(type(code) is int and code != 0, BAD)
    else:
        need(code is None, BAD)
    need((row["state"] == "backoff") == (row["retry_ms"] > 0), BAD)


def observe(read, run, timeout=60, idle=60, *, clock=time.monotonic, wait=time.sleep):
    """For native use supply a signal wait with a timeout. Always re-read the state."""
    need(type(run) is str and re.fullmatch("[0-9a-f]{32}", run), BAD)
    need(type(timeout) is int and 0 <= timeout <= 3600 and type(idle) is int and 1 <= idle <= 3600, BAD)
    start = last = clock()
    deadline = start + timeout
    prior = None
    delay = 0.05
    while True:
        row = read()
        now = clock()
        if row is not None:
            validate(row, run)
            if prior is not None:
                need(row["total"] == prior["total"] and row["done"] >= prior["done"]
                     and (row == prior or row["sequence"] > prior["sequence"]), BAD)
        else:
            need(prior is None, BAD)
        if timeout and now > min(deadline, last + idle):
            if row is not None and row["state"] == "backoff":
                state = "backoff"
            else:
                row = prior
                state = "stalled" if last + idle < deadline else "timeout"
            break
        if row is not None:
            if prior is None or row["done"] > prior["done"]:
                last, delay = now, 0.05
            prior = dict(row)
        if row is not None and row["state"] != "running":
            state = row["state"]
            break
        remaining = min(deadline, last + idle) - now
        if remaining <= 0:
            state = "stalled" if last + idle < deadline else "timeout"
            break
        wait(min(delay, remaining))
        delay = min(2.0, delay * 2)
    return dict(admission=False, attention=state != "finished", state=state,
                elapsed_ms=round(1000 * (now - start)), done=row["done"] if row else None,
                total=row["total"] if row else None, retry_ms=row["retry_ms"] if row else None,
                next="verify-result" if state == "finished" else "inspect-original-run")


def command(root, a):
    def read():
        try:
            data = parse(read_local(root, a.input, 2048).decode("utf-8-sig"))
            need(type(data) is dict, BAD)
            return data
        except FileNotFoundError:
            return None
    return observe(read, a.run, a.timeout, a.idle)
