"""Offline diagnostics over declared facts. No execution, approvals or persistent state."""

from collections import Counter
import re

from intake import read_local
from workspace import need, parse


def fields(row, names):
    need(isinstance(row, dict) and row.keys() == set(names.split()), "Check pattern fields")


def integer(value, low=0, high=10**12):
    need(type(value) is int and low <= value <= high, "Check measurement")


def label(value):
    need(isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", value),
         "Use a short opaque identifier")


def rows(items, low, high):
    need(isinstance(items, list) and low <= len(items) <= high, "Check list length")
    return items


def identifiers(items, minimum=0):
    for value in rows(items, minimum, 100):
        label(value)
    need(len(set(items)) == len(items), "Use each identifier once")
    return set(items)


def report(flags, **values):
    return dict(values, flags=flags, attention=bool(flags), authorizes_action=False,
                scope="Supplied observations only. No execution, approval or change to project gates.")


def choose(data):
    fields(data, "shape context verification effects isolated bounded")
    shape, context = data["shape"], data["context"]
    effects, proof = data["effects"], data["verification"]
    options = dict(single="direct", sequence="staged", independent="partition",
                   alternatives="compare", adaptive="bounded-refinement")
    need(isinstance(shape, str) and shape in options and context in ("current", "missing", "stale", "conflicting")
         and effects in ("read-only", "reversible", "external", "unknown")
         and proof in ("objective", "review", "none")
         and all(type(data[k]) is bool for k in ("isolated", "bounded")), "Check task facts")
    flags = []
    if context != "current":
        flags.append("refresh-context")
    if effects in ("external", "unknown"):
        flags.append("check-effects-and-authority")
    if proof == "none":
        flags.append("define-verification")
    if shape in ("independent", "alternatives", "adaptive") and not data["bounded"]:
        flags.append("set-limits")
    if shape in ("independent", "alternatives", "adaptive") and not data["isolated"]:
        flags.append("isolate-work")
    if shape == "adaptive" and proof == "review":
        flags.append("human-checkpoints")
    if "refresh-context" in flags:
        method = "reconcile-inputs"
    elif flags:
        method = "manual-checkpoints"
    else:
        method = options[shape]
    return report(flags, method=method, verification=proof)


def loop(data):
    fields(data, "requirements limits steps")
    requirements = identifiers(data["requirements"], 1)
    limits = data["limits"]
    fields(limits, "steps elapsed_ms tokens patience")
    integer(limits["steps"], 1, 1000)
    integer(limits["patience"], 1, limits["steps"])
    for k in ("elapsed_ms", "tokens"):
        integer(limits[k], 1)
    steps = rows(data["steps"], 1, 1000)
    best = len(requirements)
    elapsed = tokens = last_gain = 0
    seen, failures = set(), Counter()
    closed = set()
    flags = []
    terminal = uncertain = repeated = False
    for pos, step in enumerate(steps, 1):
        fields(step, "tool state open event elapsed_ms tokens")
        label(step["tool"])
        label(step["state"])
        remaining = identifiers(step["open"])
        need(remaining <= requirements, "Unknown requirement")
        event = step["event"]
        need(event in ("observed", "transient", "blocked", "uncertain-write", "verified"), "Check event")
        integer(step["elapsed_ms"], elapsed)
        integer(step["tokens"], tokens)
        elapsed, tokens = step["elapsed_ms"], step["tokens"]
        if terminal and "continued-after-stop" not in flags:
            flags.append("continued-after-stop")
        terminal = (event in ("blocked", "uncertain-write", "verified")
                    or pos >= limits["steps"] or elapsed >= limits["elapsed_ms"] or tokens >= limits["tokens"])
        uncertain |= event == "uncertain-write"
        if event == "transient":
            failures[step["tool"]] += 1
        elif event in ("observed", "verified"):
            failures.pop(step["tool"], None)
        reopened = closed & remaining
        closed |= requirements - remaining
        if len(remaining) < best:
            best, last_gain = len(remaining), pos
            seen.clear()
        snapshot = (step["state"], frozenset(remaining))
        repeated = snapshot in seen
        seen.add(snapshot)

    usage = dict(steps=len(steps), elapsed_ms=elapsed, tokens=tokens)
    over = [k for k, value in usage.items() if value > limits[k]]
    at_limit = [k for k, value in usage.items() if value == limits[k]]
    stalled = len(steps) - last_gain
    if over:
        flags.append("over-budget")
    if uncertain:
        flags.append("unknown-effect")
        advice = "reconcile-before-retry"
    elif "continued-after-stop" in flags:
        advice = "inspect-stop-boundary"
    elif event == "blocked":
        flags.append("blocked")
        advice = "handoff-blocker"
    elif event == "verified":
        if remaining:
            flags.append("incomplete-verification")
        advice = "inspect-evidence"
    elif over or at_limit:
        flags.append("stop-at-limit")
        advice = "handoff-budget"
    elif max(failures.values(), default=0) >= 2:
        flags.append("repeated-tool-failure")
        advice = "pause-failing-tool"
    elif not remaining:
        flags.append("verification-missing")
        advice = "verify-outcome"
    elif stalled >= limits["patience"]:
        flags.append("repeated-state" if repeated else "no-reduction")
        advice = "replan"
    elif event == "transient":
        flags.append("transient-failure")
        advice = "check-retry-safety"
    elif reopened:
        flags.append("reopened-requirement")
        advice = "inspect-regression"
    else:
        advice = "check-next-requirement"
    return report(flags, next=advice, usage=usage, exceeded=over, reached=at_limit,
                  remaining=len(remaining), reopened=len(reopened), last_reduction=last_gain, since_reduction=stalled)


def reviews(data):
    fields(data, "revision required reports")
    label(data["revision"])
    required = data["required"]
    roles = identifiers(required, 2)
    received, actors, sources = set(), set(), set()
    positions = {role: index for index, role in enumerate(required, 1)}
    issues = {}
    votes = Counter()

    def flag(name, role):
        issues.setdefault(name, []).append(positions[role])

    for row in rows(data["reports"], 0, len(roles)):
        fields(row, "role actor revision verdict origins")
        for key in ("role", "actor", "revision"):
            label(row[key])
        role, verdict = row["role"], row["verdict"]
        need(role in roles and role not in received and verdict in ("support", "object", "unavailable"),
             "Check reviewer slot")
        received.add(role)
        origins = identifiers(row["origins"])
        if row["revision"] != data["revision"]:
            flag("stale-review", role)
            continue
        if verdict == "unavailable":
            flag("unavailable-review", role)
            continue
        if not origins:
            flag("missing-evidence", role)
            continue
        if row["actor"] in actors:
            flag("reused-reviewer", role)
        if sources & origins:
            flag("shared-origin", role)
        sources.update(origins)
        actors.add(row["actor"])
        votes[verdict] += 1
        if verdict == "object":
            flag("objection", role)
    for role in required:
        if role not in received:
            flag("missing-review", role)
    return report(list(issues), affected_slots=issues, required=len(roles), actors=len(actors),
                  origins=len(sources), supporting_reports=votes["support"], objections=votes["object"],
                  disagreement=bool(votes["support"] and votes["object"]))


def evaluate(data):
    fields(data, "trials cases")
    k = data["trials"]
    integer(k, 2, 50)
    cases = rows(data["cases"], 1, 500)
    seen = set()
    totals = {arm: dict(missed=0, extra=0, bad_output=0, unknown=0, correct=0,
                        complete_cases=0, any_success=0, all_success=0) for arm in ("baseline", "candidate")}
    issues = {}
    gains, losses = [], []
    positives = 0
    for pos, case in enumerate(cases, 1):
        fields(case, "id expected baseline candidate")
        label(case["id"])
        expected = case["expected"]
        need(case["id"] not in seen and type(expected) is bool, "Check case identity")
        seen.add(case["id"])
        positives += int(expected)
        results = {}
        for arm, counts in totals.items():
            scores = []
            for result in rows(case[arm], k, k):
                need(result in ("pass", "fail", "inactive", "unknown"), "Check result")
                if result == "unknown":
                    key = "unknown"
                elif result == "inactive":
                    key = "missed" if expected else "correct"
                elif not expected:
                    key = "extra"
                else:
                    key = "correct" if result == "pass" else "bad_output"
                counts[key] += 1
                scores.append(key)
            results[arm] = scores
            if "unknown" in scores:
                issues.setdefault("incomplete-" + arm, []).append(pos)
            else:
                counts["complete_cases"] += 1
                counts["any_success"] += int("correct" in scores)
                counts["all_success"] += int(scores.count("correct") == k)
            if arm == "candidate":
                for key in ("missed", "extra", "bad_output"):
                    if key in scores:
                        issues.setdefault(key, []).append(pos)
        for trial, (before, after) in enumerate(zip(results["baseline"], results["candidate"]), 1):
            if "unknown" in (before, after):
                continue
            if before == "correct" and after != "correct":
                losses.append([pos, trial])
            if before != "correct" and after == "correct":
                gains.append([pos, trial])
    flags = list(issues)
    if positives in (0, len(cases)):
        flags.append("missing-control-class")
    if losses:
        flags.append("paired-regression")
    return report(flags, trials=k, cases=len(cases), positives=positives, negatives=len(cases) - positives,
                  totals=totals, affected_cases=issues, gains=gains, regressions=losses)


CHECKS = {"choose": choose, "loop": loop, "reviews": reviews, "eval": evaluate}


def register(sub):
    parser = sub.add_parser("patterns", allow_abbrev=False, help="Compare local workflow and evaluation evidence")
    parser.add_argument("check", choices=sorted(CHECKS))
    parser.add_argument("--input", required=True)


def command(root, a):
    data = parse(read_local(root, a.input, 1024 * 1024).decode("utf-8-sig"))
    return CHECKS[a.check](data)
