"""Durable scheduling preferences. Only the existing reservation can admit a candidate."""

import re
import time
from pathlib import Path

import lanes
import workspace as ws
from lanes import require

WAIT = 86400
WINDOW = 600
GRACE = 120
MAX_AGE = 1800
RISK = ("local", "shared", "critical")


def register(sub):
    p = sub.add_parser("turn", allow_abbrev=False, help="Coordinate ready tasks before final review")
    p.add_argument("action", choices=("join", "status", "wait", "take", "pass", "yield", "leave", "finish"))
    p.add_argument("--job")
    p.add_argument("--to", help="Destination checkout ID from turn status")
    p.add_argument("--seconds", type=int)
    p.add_argument("--risk", choices=RISK)
    p.add_argument("--dependents", type=int)
    p.add_argument("--urgent", action="store_true")
    p.add_argument("--batch", action="store_true", help="Prepare the current compatible offers at your turn")


def path(q):
    return q.folder / (q.key + ".turns.json")


def integer(n, lo=0, hi=2**53):
    return type(n) is int and lo <= n <= hi


def valid(row):
    return (type(row) is dict and set(row) == {
        "job", "owner", "joined", "expires", "order", "estimate", "risk", "dependents",
        "urgent", "retries", "window", "offered", "base", "source", "bound", "lease", "ready"}
        and all(type(row[k]) is str and re.fullmatch(r"[0-9a-f]{64}", row[k]) for k in ("job", "owner"))
        and all(integer(row[k]) for k in ("joined", "expires", "order", "retries", "window", "offered", "lease"))
        and row["risk"] in RISK and type(row["urgent"]) is bool
        and integer(row["estimate"], 1, 86400) and integer(row["dependents"], 0, 64)
        and integer(row["ready"], 0, row["joined"])
        and all(type(row[k]) is str and lanes.OID.fullmatch(row[k]) for k in ("base", "source"))
        and ((row["bound"] is None and not row["lease"])
             or (row["window"] and row["lease"] and type(row["bound"]) is str and lanes.OID.fullmatch(row["bound"]))))


def load(q):
    f = path(q)
    if not lanes.plain(f):
        return []
    require(f.stat().st_size <= 131072, "Oversized task queue")
    packet = ws.parse(f.read_text(encoding="utf8"))
    rows = packet["tasks"]
    require(type(rows) is list and len(rows) <= 64 and packet["digest"] == ws.digest([q.key, rows])
            and all(valid(r) for r in rows)
            and all(len({r[k] for r in rows}) == len(rows) for k in ("job", "owner", "order"))
            and sum(bool(r["window"]) for r in rows) <= 1, "Damaged task queue")
    return rows


def save(q, rows):
    if not rows:
        if lanes.plain(path(q)):
            path(q).unlink()
        return
    packet = dict(tasks=rows, digest=ws.digest([q.key, rows]))
    data = ws.raw(packet)
    if not lanes.plain(path(q)) or path(q).read_bytes() != data:
        ws.replace(q.folder, path(q).name, data)


def reconcile(q, live, now, base, waiting=False):
    prior = load(q)
    complete = next((r for r in prior if r["bound"] == base), None)
    if complete:
        # An observation for wall-time measurement only. Never supply it to a gate.
        record = dict(owner=complete["owner"], job=complete["job"], head=base,
                      elapsed=max(0, now - complete["ready"]), retries=complete["retries"])
        ws.replace(q.folder, q.key + ".last-turn.json", ws.raw(record))
        prior.remove(complete)
    rows = schedule(prior, live, now, base, waiting)
    if complete or prior or rows:
        save(q, rows)
    return rows


def priority(r, now):
    age = now - r["joined"]
    # Absolute age limit on overtaking, even for repeated urgent arrivals.
    if age >= MAX_AGE:
        return (0, r["order"])
    bonus = (600 * r["urgent"] + 60 * min(4, r["dependents"]) + 90 * min(4, r["retries"])
             + max(0, 240 - r["estimate"] // 4) + 30 * RISK.index(r["risk"]))
    return (1, -age - bonus, r["order"])


def schedule(rows, live, now, base, waiting=False):
    """Caller holds the same branch lock as lanes.Queue. Never alter a reservation."""
    require(all(now >= r["joined"] for r in rows), "Check the local scheduler clock")
    busy = {r["owner"] for r in live}
    alone = len(rows) == 1 and not live and not waiting
    remaining = []
    for r in rows:
        if r["base"] != base and r["lease"] > now:
            # A long in-flight admission can outlast its short preparation window.
            r["window"] = now + WINDOW
        if r["owner"] not in busy:
            if r["expires"] <= now:
                continue
            # The short limits protect others who wait. The next arrival applies them at once.
            if not alone and r["window"] and r["window"] <= now:
                continue
            if not alone and r["offered"] and r["offered"] + GRACE <= now and not r["window"]:
                continue
        if r["base"] != base:
            if r["window"]:
                r["retries"] += 1
            r.update(base=base, bound=None, lease=0)
        remaining.append(r)
    remaining.sort(key=lambda r: (not bool(r["window"]), priority(r, now)))
    for i, r in enumerate(remaining):
        r["offered"] = (r["offered"] or now) if not live and not i else 0
    return remaining


def before_reserve(q, head, base, now, live):
    """Called inside the destination lock. Pre-existing FIFO entries drain first."""
    # An owner without a registration also waits here, so an idle entry must not hold them.
    rows = reconcile(q, live, now, base, waiting=all(r["owner"] != q.owner for r in load(q)))
    if not rows:
        return
    if not any(r["owner"] == q.owner for r in live):
        if len(rows) == 1 and not live and rows[0]["owner"] == q.owner and 0 < rows[0]["window"] <= now:
            rows[0]["window"] = now + WINDOW  # Nobody else waits for this place.
        require(not live and rows[0]["owner"] == q.owner and rows[0]["window"] > now,
                "Another task is waiting or the window expired. Check turn status and take your turn")
        lanes.git(q.root, "merge-base", "--is-ancestor", rows[0]["source"], head)
        rows[0].update(bound=head, lease=now + lanes.TTL)
    elif rows[0]["owner"] == q.owner and rows[0]["bound"] == head:
        rows[0]["lease"] = now + lanes.TTL
    save(q, rows)


def cancelled(q):
    rows = load(q)
    for r in rows:
        if r["owner"] == q.owner:
            r.update(bound=None, lease=0)
            save(q, rows)


def recipient(q, owner):
    listings = lanes.git(q.root, "worktree", "list", "--porcelain", "-z")
    for line in listings.split("\0"):
        if line.startswith("worktree "):
            target = Path(line[9:])
            if lanes.digest(target) == owner and target.is_dir():
                other = lanes.Queue(target, q.ref[len("refs/heads/"):])
                return other.folder == q.folder and other.owner == owner
    return False


def preview(q, cfg, base, now, live, source):
    import combine
    offers = combine.load(combine.registry(q), q.key)
    active = [r for r in offers if r["issued"] <= now < r["expires"]]
    if len(active) < 2:
        return dict(prepared=False, reason="Need two current pre-reviewed offers")
    require(not live and len(active) == len(offers) and any(r["head"] == source for r in active),
            "Recheck offers, source inclusion and current reservations")
    result = combine.assemble(q.root, sorted(active, key=lambda r: r["head"]), base, cfg)
    require(all(r["expires"] > time.time() for r in active), "Offer expired while combining")
    return dict(result, prepared=True)


def step(q, cfg, a):
    action = a.action
    require(action == "join" or not (a.urgent or a.risk or a.seconds is not None or a.dependents is not None),
            "Declare scheduling hints only at join")
    require(action == "take" or not a.batch, "Batch only during take")
    require(action == "pass" or a.to is None, "Supply a recipient only for pass")
    require((action == "status" and a.job is None)
            or (action != "status" and a.job and re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", a.job)),
            "Use a stable job ID")
    with lanes.lock(q.folder, q.key):
        head, base = q.revisions()
        now = int(time.time())
        live, _ = q.current(base, now)
        rows = reconcile(q, live, now, base)
        mine = next((r for r in rows if r["owner"] == q.owner), None)
        job = ws.digest(a.job) if a.job else None
        batch = None
        if action == "finish":
            last = ws.read(q.folder, q.key + ".last-turn.json")
            require(last["owner"] == q.owner and last["job"] == job and last["head"] == base,
                    "Check the last observed promotion and current branch")
            return dict(ready_to_observed_seconds=last["elapsed"], retries=last["retries"],
                        head=base, admission=False)
        if action == "join" and not mine:
            message = "Join from the clean ready feature"
            require(head != base, message + ". This one has no commit beyond the destination")
            lanes.committed(q.root, message)
            require(len(rows) < 64 and all(r["job"] != job for r in rows)
                    and all(r["owner"] != q.owner for r in live), "Duplicate job, live reservation or full queue")
            mine = dict(job=job, source=head, owner=q.owner, ready=now, joined=now, expires=now + WAIT,
                        order=max((r["order"] for r in rows), default=0) + 1,
                        estimate=900 if a.seconds is None else a.seconds, risk=a.risk or "shared",
                        dependents=0 if a.dependents is None else a.dependents, urgent=a.urgent,
                        retries=0, window=0, offered=0, base=base, bound=None, lease=0)
            require(valid(mine), "Invalid estimate or number of dependents")
            rows.append(mine)
        elif action != "status":
            require(mine and mine["job"] == job, "Use the current owner's job or rejoin after expiry")
            if action not in ("join", "wait"):
                require(all(r["owner"] != q.owner for r in live), "Finish or cancel your reservation first")
            if action == "take":
                require(not live and rows[0] == mine, "Wait for the integration turn")
                if mine["window"] <= now:
                    mine.update(window=now + WINDOW, expires=now + WAIT)
                if a.batch:
                    batch = preview(q, cfg, base, now, live, mine["source"])
            elif action == "pass":
                require(a.to and re.fullmatch("[a-f0-9]{64}", a.to) and recipient(q, a.to)
                        and not any(r["owner"] == a.to for r in rows + live), "Check destination checkout ID")
                mine.update(owner=a.to, bound=None, lease=0)
                mine = None
            elif action == "yield":
                # Relinquish the window and give other ready work a turn.
                require(mine["window"], "No integration window")
                mine.update(window=0, offered=0, joined=now, retries=0, urgent=False,
                            dependents=0, estimate=86400, risk="local", bound=None, lease=0,
                            order=max(r["order"] for r in rows) + 1)
            elif action == "leave":
                rows.remove(mine)
                mine = None
        rows = schedule(rows, live, now, base)
        if action != "status":
            require(q.unchanged(head, base), "Git changed during scheduling. Recheck the turn")
        if action not in ("status", "wait"):
            save(q, rows)
        position = rows.index(mine) + 1 if mine else None
        first = bool(position == 1 and not live)
        return dict(owner=q.owner, base=base, head=head, position=position, pending=len(rows),
                    wait_seconds=now - mine["joined"] if mine else None,
                    batch=batch, reserved=len(live),
                    window_until=mine["window"] if mine and mine["window"] else None,
                    retries=mine["retries"] if mine else 0, can_take=first, admission=False,
                    holding=any(r["owner"] == q.owner for r in live),
                    next=("verify reservation" if any(r["owner"] == q.owner for r in live) else
                          "refresh once, inspect combined changes and obtain fresh reviews" if first and mine["window"]
                          else "turn take" if first else "finish missing local checks once, then wait" if mine
                          else "turn join if ready"))


def command(root, a):
    cfg = ws.config(root)
    require("delivery" in cfg, "Use a configured Loomix destination or the native coordinator")
    return step(lanes.Queue(root, cfg["delivery"]), cfg, a)


def wait_on(root, a, lease):
    import relay
    with lease(root), relay.guard(root, a):
        result = command(root, a)
        q = lanes.Queue(root, ws.config(root)["delivery"])
    if result["position"] and not result["can_take"] and not result["holding"]:
        # No exclusive lane or repeated Git inventory while waiting.
        files = (path(q), q.folder / (q.key + ".json"))

        def changes():
            return tuple(f.stat().st_mtime_ns if lanes.plain(f) else None for f in files)

        initial = changes()
        end = time.monotonic() + 45
        while time.monotonic() < end and changes() == initial:
            time.sleep(1)
        with lease(root), relay.guard(root, a):
            result = command(root, a)
    return result
