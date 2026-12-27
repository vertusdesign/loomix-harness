"""Offline budget and coverage checks over a redacted work inventory. Never run a write."""

from collections import defaultdict

from intake import read_local
from workspace import digest, need, parse

MAX = 100000
BAD = "Check the batch inventory, controls and budgets"
EDGES = {"new-parent", "alias", "shared", "recovery", "page-edge", "conflict", "boundary"}
CHECKS = {"authority", "revision", "intent", "readback", "preserved"}


def register(sub):
    p = sub.add_parser("bulk", allow_abbrev=False, help="Forecast work and check an existing pilot")
    p.add_argument("--input", required=True)
    p.add_argument("--observations", help="Local status snapshot for the same plan")


def exact(row, keys):
    need(type(row) is dict and set(row) == set(keys.split()), BAD)


def number(n, low=0, high=10**12):
    need(type(n) is int and low <= n <= high, BAD)
    return n


def ids(values):
    need(type(values) is list and len(values) <= MAX, BAD)
    result = {number(x, 1) for x in values}
    need(len(result) == len(values), BAD)
    return result


def hierarchy(pairs):
    need(type(pairs) is list and len(pairs) <= MAX, BAD)
    parents = {}
    for pair in pairs:
        need(type(pair) is list and len(pair) == 2, BAD)
        child, parent = pair
        need(number(child, 1) not in parents, BAD)
        parents[child] = number(parent)
    done = {0}
    for key in parents:
        trail = set()
        while key not in done:
            need(key in parents and key not in trail, BAD)
            trail.add(key)
            key = parents[key]
        done.update(trail)
    return parents


def inventory(plan):
    exact(plan, "schema run snapshot total unchanged parents classes items setup limits pricing")
    need(plan["schema"] == "loomix-bulk-v1", BAD)
    number(plan["run"], 1)
    number(plan["snapshot"], 1)
    parents = hierarchy(plan["parents"])
    classes = {}
    need(type(plan["classes"]) is list and len(plan["classes"]) <= 128, BAD)
    for row in plan["classes"]:
        exact(row, "id reads writes retries typical_ms upper_ms repeated_reads")
        need(number(row["id"], 1) not in classes, BAD)
        classes[row["id"]] = row
        reads = number(row["reads"], 1)
        number(row["repeated_reads"], 0, reads)
        number(row["writes"], 1)
        number(row["retries"])  # Extra reads only. Never budget an automatic second write.
        number(row["upper_ms"], number(row["typical_ms"], 1))
    items = plan["items"]
    need(type(items) is list and len(items) <= MAX, BAD)
    need(len(items) + number(plan["unchanged"]) == number(plan["total"]), BAD)
    work, groups, gaps = {}, defaultdict(list), []
    for row in items:
        exact(row, "id class size risks required members")
        key = number(row["id"], 1)
        kind = number(row["class"], 1)
        need(key not in work and kind in classes, BAD)
        work[key] = classes[kind]
        risks = row["risks"]
        need(type(risks) is list and set(risks) <= EDGES and len(set(risks)) == len(risks), BAD)
        members = ids(row["members"])
        required = ids(row["required"])
        need(members <= parents.keys() and required <= members, BAD)
        if any(parents[m] and parents[m] not in members for m in members):
            gaps.append(key)
        groups[kind, tuple(sorted(risks))].append((number(row["size"], 1), key))
    need(set(classes) == {k for k, _ in groups}, BAD)
    # Include both extremes for each distinct action and risk combination.
    pilot = {extreme(group)[1] for group in groups.values() for extreme in (min, max)}
    return work, pilot, gaps


def progress(obs, key, work, pilot, flags):
    if obs is None:
        return {}
    exact(obs, "plan results")
    need(obs["plan"] == key and type(obs["results"]) is list and len(obs["results"]) <= len(work), BAD)
    seen = {}
    missing = set(pilot)
    for row in obs["results"]:
        exact(row, "id state checks reads writes ms")
        i = number(row["id"], 1)
        need(i in work and i not in seen and row["state"] in ("verified", "failed", "unknown", "drift"), BAD)
        checks = row["checks"]
        need(type(checks) is list and len(set(checks)) == len(checks) and set(checks) <= CHECKS, BAD)
        spec = work[i]
        if row["state"] != "verified" or set(checks) != CHECKS:
            flags.add("reconcile-before-continuing")
        reads, writes = number(row["reads"]), number(row["writes"])
        if writes != spec["writes"] or not spec["reads"] <= reads <= spec["reads"] + spec["retries"]:
            flags.add("request-drift")
        if number(row["ms"], 1) > spec["upper_ms"]:
            flags.add("time-drift")
        missing.discard(i)
        if i not in pilot and missing:
            flags.add("premature-expansion")
        seen[i] = row
    if missing:
        flags.add("incomplete-pilot")
    return seen


def confirmed(row, spec):
    return (row["state"] == "verified" and set(row["checks"]) == CHECKS
            and row["writes"] == spec["writes"] and row["reads"] >= spec["reads"])


def assess(plan, observations=None):
    work, pilot, gaps = inventory(plan)
    key = digest(plan)
    limits, setup, pricing = plan["limits"], plan["setup"], plan["pricing"]
    exact(setup, "reads ms")
    exact(limits, "requests ms pilot cost_micros")
    flags = set()
    if gaps:
        flags.add("missing-parent")
    if len(pilot) > number(limits["pilot"], 1):
        flags.add("pilot-budget")
    seen = progress(observations, key, work, pilot, flags)
    reads = upper_reads = number(setup["reads"])
    elapsed = upper_ms = number(setup["ms"])
    samples = defaultdict(list)
    for i, row in seen.items():
        if confirmed(row, work[i]):
            samples[work[i]["id"]].append(row["ms"])
    pace = {k: (sum(v) + len(v) - 1) // len(v) for k, v in samples.items()}
    planned_reads, planned_writes, planned_ms = reads, 0, elapsed
    writes = repeats = 0
    for i, item in work.items():
        planned_reads += item["reads"] + item["retries"]
        planned_writes += item["writes"]
        planned_ms += item["upper_ms"]
        if i in seen:
            row = seen[i]
            reads += row["reads"]
            upper_reads += row["reads"]
            writes += row["writes"]
            elapsed += row["ms"]
            upper_ms += row["ms"]
        else:
            reads += item["reads"]
            upper_reads += item["reads"] + item["retries"]
            writes += item["writes"]
            observed = samples.get(item["id"])
            elapsed += pace[item["id"]] if observed else item["typical_ms"]
            upper_ms += max(item["upper_ms"], pace.get(item["id"], 0))
        repeats += item["repeated_reads"]
    if max(upper_reads + writes, planned_reads + planned_writes) > number(limits["requests"]):
        flags.add("request-budget")
    if max(upper_ms, planned_ms) > number(limits["ms"]):
        flags.add("time-budget")
    cost = None
    if pricing is not None:
        exact(pricing, "read_micros write_micros")
        cost = upper_reads * number(pricing["read_micros"]) + writes * number(pricing["write_micros"])
        planned_cost = planned_reads * pricing["read_micros"] + planned_writes * pricing["write_micros"]
        if max(cost, planned_cost) > number(limits["cost_micros"]):
            flags.add("cost-budget")
    elif limits["cost_micros"] is not None:
        number(limits["cost_micros"])
        flags.add("unknown-cost")
    verified = sum(confirmed(row, work[i]) for i, row in seen.items())
    # A missing response says nothing about effects or the cost of reconciliation.
    # Report recorded spend separately, never price an automatic replacement write.
    complete = verified == len(seen)
    forecast = (dict(requests=reads + writes, upper_requests=upper_reads + writes,
                     writes=writes, ms=elapsed, upper_ms=upper_ms, upper_cost_micros=cost)
                if complete else None)
    if not complete:
        flags.add("incomplete-forecast")
    action = ("hold" if flags else "no-changes" if not work else "pilot" if observations is None else
              "final-reconciliation" if len(seen) == len(work) else "continue")
    return dict(plan=key, admission=False, authorizes_writes=False, attention=bool(flags),
                action=action, flags=sorted(flags), affected=len(work), verified=verified,
                remaining=len(work) - verified, pilot=sorted(pilot) if action == "pilot" else [],
                pilot_size=len(pilot), parent_gap_count=len(gaps),
                first_gaps=gaps[:10], review_repeated_reads=repeats,
                reported_requests=sum(row["reads"] + row["writes"] for row in seen.values()),
                forecast=forecast)


def command(root, a):
    def load(path):
        data = parse(read_local(root, path, 16 * 1024**2).decode("utf-8-sig"))
        need(type(data) is dict, BAD)
        return data
    return assess(load(a.input), load(a.observations) if a.observations is not None else None)
