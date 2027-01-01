"""Local task measurements and paired comparisons. Never used for admission."""

import re
import time
from collections import Counter
from datetime import datetime, timedelta
from statistics import median

import timing
from workspace import CACHE, LEVELS, checkout, digest, lease, need, plan, read, safe, save

LOG = CACHE + "performance.json"
SCHEMA = "loomix-performance-v1"
ARMS = ("baseline", "loomix")
MATCH = ("case", "trial", "model", "environment", "checks", "budget")
QUALITY = ("defects", "regressions", "rework")
METERS = QUALITY + ("tokens", "cost_micros")
OUTCOMES = ("passed", "failed", "blocked", "cancelled")
WAITS = ("wait-user", "wait-agent", "wait-infra")
PHASES = (
    "intake", "plan", "implementation", "preflight", "qualification", "review",
    "fix", "integration", "package", "handoff", *WAITS,
)
PASS = {"preflight": "preflight-passed", "test": "tested", "qualify": "qualified"}
EVENTS = {
    "e1": "plan", "i1": "plan", "w1": "implementation", "qualify": "review",
    "raise-issue": "fix", "resolve": "review", "review": "review", "seal": "package",
    "verify": "handoff",
}
INVALID = "Check the measurement format and limits"


def register(sub):
    parser = sub.add_parser("performance", help="Measure local tasks and compare matched trials",
                            allow_abbrev=False)
    ops = parser.add_subparsers(dest="operation", required=True)
    start = ops.add_parser("start", help="Start before intake", allow_abbrev=False)
    start.add_argument("--arm", choices=ARMS, default="loomix")
    for name in MATCH:
        start.add_argument("--" + name, type=int, help="Anonymous positive ID (supply all six or none)")
    phase = ops.add_parser("phase", help="Start a work or wait interval", allow_abbrev=False)
    phase.add_argument("phase", choices=PHASES)
    finish = ops.add_parser("finish", help="Record the observed result", allow_abbrev=False)
    finish.add_argument("--outcome", choices=OUTCOMES, required=True)
    for name in METERS:
        finish.add_argument("--" + name.replace("_", "-"), type=int, help="Observed nonnegative total")
    ops.add_parser("report", help="Read task and retry summaries", allow_abbrev=False)
    export = ops.add_parser("export", help="Print all matched-study trials for one arm",
                            allow_abbrev=False)
    export.add_argument("--arm", choices=ARMS, default="loomix")
    compare = ops.add_parser("compare", help="Compare two local JSON exports", allow_abbrev=False)
    for arm in ARMS:
        compare.add_argument(arm)


def number(n):
    return type(n) is int and 0 <= n <= 10**13


def shape(data, fields):
    need(type(data) is dict and set(data) == set(fields), INVALID)


def validate(row, running=False):
    fields = "arm match phases_ms managed verified issues".split()
    if running:
        fields += "phase since resume cursor binding verified_run verified_level".split()
    else:
        fields += ["outcome", "attempts", "history_complete", *METERS]
    shape(row, fields)
    need(row["arm"] in ARMS and number(row["issues"])
         and type(row["managed"]) is bool and type(row["verified"]) is bool, INVALID)
    match = row["match"]
    if match is not None:
        shape(match, MATCH)
        need(all(type(n) is int and 1 <= n <= 999999 for n in match.values()), INVALID)
    phases = row["phases_ms"]
    need(type(phases) is dict and set(phases) <= set(PHASES)
         and all(map(number, phases.values())), INVALID)
    if running:
        for name in ("cursor", "verified_run"):
            cursor = row[name]
            need(cursor is None or (type(cursor) is str and re.fullmatch("[a-f0-9]{32}", cursor)),
                 INVALID)
        need(row["verified_level"] in (None, *LEVELS), INVALID)
        binding = row["binding"]
        need((type(binding) is str and re.fullmatch("[a-f0-9]{64}", binding))
             if row["managed"] else binding is None, INVALID)
        need(row["phase"] in PHASES and number(row["since"])
             and row["resume"] in (None, *PHASES), INVALID)
        return
    need(phases and row["outcome"] in (*OUTCOMES, "archived")
         and type(row["history_complete"]) is bool
         and all(row[k] is None or number(row[k]) for k in METERS)
         and type(row["attempts"]) is list and len(row["attempts"]) <= 50, INVALID)
    for item in row["attempts"]:
        if "queue_ms" in item:
            shape(item, ("action", "reason", "status", "ms", "adapter_ms", "queue_ms"))
            need(number(item["queue_ms"]) and item["queue_ms"] <= item["ms"], INVALID)
        else:
            shape(item, ("action", "reason", "status", "ms", "adapter_ms"))
        action = item["action"]
        need(type(action) is str and action in PASS
             and item["reason"] in (*timing.REASONS, "changed", "next-stage")
             and item["status"] in ("failed", "running", PASS[action])
             and number(item["ms"]) and number(item["adapter_ms"])
             and item["adapter_ms"] <= item["ms"], INVALID)


def key(row):
    return row["match"]["case"], row["match"]["trial"]


def load_json(root, name):
    need(name.lower().endswith(".json") and safe(root, name).stat().st_size <= 4 * 1024**2,
         "Use a local JSON file up to 4 MiB")
    return read(root, name)


def load(root):
    if not safe(root, LOG).exists():
        return dict(schema=SCHEMA, current=None, closed=[])
    data = load_json(root, LOG)
    shape(data, ("schema", "current", "closed"))
    need(data["schema"] == SCHEMA and type(data["closed"]) is list
         and len(data["closed"]) <= 150, INVALID)
    if data["current"] is not None:
        validate(data["current"], True)
    for row in data["closed"]:
        validate(row)
    trials = [r for r in data["closed"] if r["match"]]
    need(len(trials) <= 100 and len(data["closed"]) - len(trials) <= 50
         and len({(r["arm"], key(r)) for r in trials}) == len(trials), INVALID)
    return data


def now():
    return time.time_ns() // 1_000_000


def begin(root, data, arm="loomix", match=None):
    need(data["current"] is None, "Finish the current measurement first")
    if match:
        trials = [r for r in data["closed"] if r["match"]]
        need(len(trials) < 100, "Use a fresh study tree after 100 trials")
        need(not any(r["arm"] == arm and key(r) == (match["case"], match["trial"])
                     for r in trials), "Duplicate trial")
    rows = timing.history(root)
    data["current"] = dict(arm=arm, match=match, since=now(), phase="intake", phases_ms={},
                           managed=False, binding=None, verified=False, verified_run=None,
                           verified_level=None,
                           issues=0, resume=None, cursor=rows[-1]["run"] if rows else None)
    validate(data["current"], True)


def transition(current, phase):
    t = now()
    need(t >= current["since"], "Check the local clock before resuming")
    totals, old = current["phases_ms"], current["phase"]
    totals[old] = totals.get(old, 0) + t - current["since"]
    current.update(phase=phase, since=t)


def adapter_time(stages):
    """Count concurrent adapters once. Their IDs stay in the private timing history."""
    intervals = sorted((s["start"], s["end"]) for s in stages
                       if s["stage"].startswith("adapter/") and "end" in s)
    total, latest = timedelta(), None
    for begin, end in intervals:
        start, stop = datetime.fromisoformat(begin), datetime.fromisoformat(end)
        need(start <= stop, "Check the local adapter clock")
        if latest is None or latest < stop:
            total += stop - max(start, latest or start)
            latest = stop
    return total // timedelta(milliseconds=1)


def attempts(root, cursor):
    # Only count the suffix following the last pre-task run. Do not infer missing attempts.
    rows = timing.history(root)
    ids = [r["run"] for r in rows]
    intact = len(ids) == len(set(ids))
    if cursor is not None:
        if cursor in ids:
            rows = rows[ids.index(cursor) + 1:]
        else:
            intact = False
    elif len(rows) == 50:
        intact = False
    result = []
    for row in rows:
        stages = row["stages"]
        # The measurement format knows no interruption. It counts the lost time like a failed attempt.
        status = "failed" if timing.interrupted(row) else row["status"]
        if (status == "running" or "ms" not in row
                or any("ms" not in stage for stage in stages)):
            intact = False
        ms = row.get("ms", 0)
        adapters = adapter_time(stages)
        # Rounded stage intervals can add up to slightly more than their rounded parent.
        if adapters > ms + len(stages):
            intact = False
        item = dict(action=row["action"], reason=row["reason"], status=status,
                    ms=ms, adapter_ms=min(ms, adapters))
        waits = [s for s in stages if s["stage"].startswith("queue/")]
        if waits:
            item["queue_ms"] = min(ms, sum(s.get("ms", 0) for s in waits))
        result.append(item)
    return result, intact, ids[-1] if ids else None


def still_verified(root, current):
    """Recheck the sealed candidate at the original level without running adapters."""
    from gate import evidence
    try:
        p, cfg = plan(root, current["verified_level"])
        return evidence(root, p, cfg, "verify")["run"] == current["verified_run"]
    except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError,
            RecursionError, OverflowError):
        return False


def snapshot(root, current, outcome, **meters):
    transition(current, current["phase"])
    runs, intact, last = attempts(root, current["cursor"])
    row = {k: current[k] for k in ("arm", "match", "phases_ms", "managed", "verified", "issues")}
    verified = bool(current["verified"] and intact and runs and runs[-1]["status"] == "qualified"
                    and last == current["verified_run"] and still_verified(root, current))
    row.update(verified=verified,
               outcome=outcome, attempts=runs, history_complete=intact,
               **{k: meters.get(k) for k in METERS})
    validate(row)
    return row


def finish(root, data, outcome, **meters):
    need(data["current"] is not None, "No current measurement")
    row = snapshot(root, data["current"], outcome, **meters)
    closed = data["closed"]
    if not row["match"]:
        ordinary = [i for i, r in enumerate(closed) if not r["match"]]
        if len(ordinary) >= 50:
            closed.pop(ordinary[0])
    closed.append(row)
    data["current"] = None
    return row


def observe(root, name, a=None, result=None):
    """Observe successful commands inside the existing lease. Never affect their results."""
    if name not in EVENTS and name not in ("start", "pause", "resume", "archive"):
        return
    try:
        data = load(root)
        current = data["current"]
        from flow import TASK

        if name == "start":
            if current and current["managed"]:
                return
            if current is None:
                begin(root, data)
            binding = digest([checkout(root), a.task])
            data["current"].update(managed=True, binding=binding)
            save(root, LOG, data)
            return
        if current is None:
            return
        if current["managed"]:
            task = a.task if name == "archive" else read(root, TASK)["id"]
            if current["binding"] != digest([checkout(root), task]):
                return
        elif name != "verify" or safe(root, TASK).exists():
            return
        if name == "archive":
            finish(root, data, "archived")
        elif name == "pause":
            current["resume"] = current["phase"]
            transition(current, "wait-user")
        elif name == "resume":
            transition(current, current["resume"] or "implementation")
            current["resume"] = None
        else:
            if name == "verify":
                runs, intact, latest = attempts(root, current["cursor"])
                if not (intact and runs and runs[-1]["status"] == "qualified"
                        and latest == result["run"]):
                    return
                current["verified_run"] = latest
                current["verified_level"] = getattr(a, "level", None)
            transition(current, EVENTS[name])
            current["verified"] = name == "verify"
            current["issues"] += int(name == "raise-issue")
        save(root, LOG, data)
    except (OSError, ValueError, TypeError, AttributeError, KeyError, RecursionError, OverflowError):
        # Preserve damaged local data. A direct report can surface the problem.
        return


def stats(values):
    xs = sorted(x for x in values if x is not None)
    if not xs:
        return None
    return dict(n=len(xs), total=sum(xs), p50=median(xs), p95=xs[(95 * len(xs) - 1) // 100])


def measures(row):
    phases, runs = row["phases_ms"], row["attempts"]
    wall = sum(phases.values())
    wait = sum(phases.get(k, 0) for k in WAITS)
    counts = Counter(r["action"] for r in runs)
    return dict(
        wall_ms=wall, active_ms=wall - wait, wait_ms=wait,
        verified_result_ms=wall if row["verified"] and row["outcome"] == "passed" else None,
        worker_and_delivery_ms=(sum(r["queue_ms"] for r in runs)
                                if runs and all("queue_ms" in r for r in runs) else None),
        check_ms=sum(r["ms"] for r in runs), adapter_ms=sum(r["adapter_ms"] for r in runs),
        preflight_runs=counts["preflight"], full_runs=counts["test"] + counts["qualify"],
        full_repeats=sum(max(0, counts[k] - 1) for k in ("test", "qualify")),
        qualifications=counts["qualify"], repeated_qualifications=max(0, counts["qualify"] - 1),
        failed_attempts=sum(r["status"] == "failed" for r in runs),
        **{k: row[k] for k in ("issues", *METERS)},
    )


def summarize(rows):
    values = [measures(row) for row in rows]
    phases, reasons, actions = Counter(), {}, {}
    for row in rows:
        phases.update(row["phases_ms"])
        seen = set()
        for item in row["attempts"]:
            action = item["action"]
            for group, name in ((reasons, item["reason"]), (actions, action)):
                totals = group.setdefault(name, Counter())
                totals.update(runs=1, ms=item["ms"], failures=int(item["status"] == "failed"),
                              repeats=int(action in seen))
            seen.add(action)
    return dict(
        tasks=len(rows), outcomes=Counter(r["outcome"] for r in rows),
        verified=sum(r["verified"] for r in rows),
        incomplete_histories=sum(not r["history_complete"] for r in rows),
        metrics={k: stats(v[k] for v in values) for k in values[0]} if rows else {},
        phases_ms=phases, by_reason=reasons, by_action=actions,
    )


def index(data, arm):
    shape(data, ("schema", "source", "arm", "trials", "admission"))
    need(data["schema"] == SCHEMA and data["source"] in ("fixture", "measured")
         and data["arm"] == arm and data["admission"] is False
         and type(data["trials"]) is list and 1 <= len(data["trials"]) <= 100, INVALID)
    result = {}
    for row in data["trials"]:
        validate(row)
        need(row["arm"] == arm and row["match"] and key(row) not in result, INVALID)
        result[key(row)] = row
    return result


def problems(row):
    issues = set()
    m = measures(row)
    if row["outcome"] != "passed":
        issues.add("unsuccessful")
    if not m["active_ms"] or m["check_ms"] > m["wall_ms"] + len(row["attempts"]):
        issues.add("invalid-time")
    if any(row[k] is None for k in QUALITY):
        issues.add("missing-quality")
    if not row["history_complete"] or any(a["status"] == "running" for a in row["attempts"]):
        issues.add("incomplete-history")
    runs = row["attempts"]
    if runs:
        latest = {r["action"]: r["status"] for r in runs}
        strongest = next(k for k in ("qualify", "test", "preflight") if k in latest)
        if "failed" in (latest[strongest], runs[-1]["status"]):
            issues.add("last-attempt-failed")
    must_verify = row["managed"] or any(r["action"] == "qualify" for r in runs)
    if must_verify and (not row["verified"] or not runs or runs[-1]["status"] != "qualified"):
        issues.add("missing-verification")
    return issues


def compare(baseline, loomix):
    left, right = index(baseline, "baseline"), index(loomix, "loomix")
    need(baseline["source"] == loomix["source"], "Keep fixtures separate from measurements")
    need(left.keys() == right.keys(), "Supply every trial in both arms")
    blocked, pairs = Counter(), []
    for k, before in left.items():
        after = right[k]
        need(before["match"] == after["match"], "Match the declared trial conditions")
        issues = problems(before) | problems(after)
        if "missing-quality" not in issues and any(after[f] > before[f]
                                                   for f in ("defects", "regressions")):
            issues.add("quality-worse")
        blocked.update(sorted(issues))
        pairs.append((measures(before), measures(after)))
    delta = None
    if not blocked:
        delta = {}
        for metric in pairs[0][0]:
            diffs = [b[metric] - a[metric] for a, b in pairs if None not in (a[metric], b[metric])]
            delta[metric] = stats(diffs) if len(diffs) == len(pairs) else None
    return dict(
        admission=False, source=baseline["source"], pairs=len(pairs), complete=not blocked,
        blocked_pairs_by_reason=blocked, baseline=summarize(left.values()),
        loomix=summarize(right.values()), paired_delta=delta,
    )


def command(root, a):
    op = a.operation
    if op == "compare":
        return compare(load_json(root, a.baseline), load_json(root, a.loomix))
    import relay
    with lease(root), relay.guard(root, a):
        data = load(root)
        current, closed = data["current"], data["closed"]
        if op == "export":
            need(not current or current["arm"] != a.arm or not current["match"],
                 "Finish the trial before exporting")
            rows = [r for r in closed if r["arm"] == a.arm and r["match"]]
            need(rows, "No study trials for this arm")
            return dict(schema=SCHEMA, source="measured", admission=False, arm=a.arm, trials=rows)
        if op == "report":
            running = None
            if current:
                row = snapshot(root, current, "blocked")
                running = dict(arm=row["arm"], phase=current["phase"], phases_ms=row["phases_ms"],
                               history_complete=row["history_complete"], metrics=measures(row))
            arms = {arm: summarize([r for r in closed if r["arm"] == arm]) for arm in ARMS}
            return dict(admission=False, running=running, arms=arms)
        if op == "start":
            from flow import TASK, active, book

            match = {k: getattr(a, k) for k in MATCH}
            begin(root, data, a.arm, match if any(v is not None for v in match.values()) else None)
            if active(root):
                # relay.guard has confirmed ownership. Only time this local leg.
                task = read(root, TASK)
                entry = data["current"]
                entry.update(managed=True, binding=digest([checkout(root), task["id"]]))
                if book(root, task).get("pause"):
                    entry.update(phase="wait-user", resume="intake")
        elif op == "phase":
            need(current is not None, "No current measurement")
            transition(current, a.phase)
        else:
            need(op == "finish", "Unknown operation")
            row = finish(root, data, a.outcome, **{k: getattr(a, k) for k in METERS})
        save(root, LOG, data)
        if op == "finish":
            return dict(admission=False, outcome=a.outcome, metrics=measures(row),
                        history_complete=row["history_complete"])
        return dict(admission=False, phase=data["current"]["phase"])
