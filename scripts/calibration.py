"""Reviewable calibration, cold-run fences and local feedback. No gate is granted here."""

from contextlib import contextmanager
import re
import secrets

import lanes
import workspace as ws
from workspace import digest, need


class FailedCases(ValueError):
    def __init__(self, names):
        self.failed = set(names)
        super().__init__("One or more selected cases failed")


def register(sub):
    parser = sub.add_parser("calibrate", allow_abbrev=False, help="Inspect test dependencies and cold checks")
    parser.add_argument("action", choices=("report", "observe", "miss", "seed"))
    parser.add_argument("--suite")
    parser.add_argument("--input", help="Reviewed bootstrap manifest inside the candidate")
    parser.add_argument("--trust")
    parser.add_argument("--level", choices=ws.LEVELS)


@contextmanager
def journal(root, cfg):
    """Shared by the delivery branch, otherwise scoped to a single checkout."""
    if "delivery" in cfg:
        queue = lanes.Queue(root, cfg["delivery"])
        directory, name = queue.folder, "control-" + queue.key
    else:
        directory, name = root, ws.CACHE + "control"
    # Local callers already hold the checkout lease. Branch readers share a short OS lock.
    from contextlib import nullcontext
    with (lanes.lock(directory, name) if "delivery" in cfg else nullcontext()):
        path = name + ".json"
        current = dict(epoch="0" * 32, pending=False, rejected=[], forecasts={}, controls=0, misses=0)
        if ws.safe(directory, path).exists():
            record = ws.read(directory, path)
            row = record["state"]
            need(set(row) == set(current) and record["digest"] == digest(row)
                 and re.fullmatch("[0-9a-f]{32}", row["epoch"]) and type(row["pending"]) is bool
                 and type(row["rejected"]) is list and type(row["forecasts"]) is dict
                 and all(re.fullmatch("[0-9a-f]{64}", v) for v in row["rejected"])
                 and all(type(row[k]) is int and row[k] >= 0 for k in ("controls", "misses")),
                 "Inspect the cold control record")
            current = row
        def store():
            ws.save(directory, path, dict(state=current, digest=digest(current)))
        yield current, store


def state(root, cfg):
    with journal(root, cfg) as (row, _):
        return row


def map_key(cfg):
    detail = cfg["admission"]["precision"]
    canonical = {s: {case: sorted(values) for case, values in cases.items()}
                 for s, cases in detail["suites"].items()}
    return digest([detail["targets"], canonical])


def fence(root, cfg, miss=False, *, candidate=None, prediction=None):
    with journal(root, cfg) as (row, store):
        row.update(epoch=secrets.token_hex(16), pending=True)
        if miss:
            row["rejected"] = sorted(set(row["rejected"]) | {map_key(cfg)})
            row["misses"] += 1
        if candidate is not None and prediction:
            key = digest([candidate, map_key(cfg)])
            # Save indices in the exact inventory, never test names or file paths.
            earlier = row["forecasts"].setdefault(key, {})
            for suite, cases in cfg["admission"]["precision"]["suites"].items():
                hidden = prediction.get(suite, set())
                indices = [i for i, case in enumerate(sorted(cases)) if case in hidden]
                earlier[suite] = sorted(set(earlier.get(suite, [])) | set(indices))
        store()


def forecast(row, cfg, candidate):
    key = digest([candidate, map_key(cfg)])
    previous = row["forecasts"].get(key, {})
    suites = cfg["admission"]["precision"]["suites"]
    return {n: {names[i] for i in previous[n]} for n in previous for names in [sorted(suites[n])]}


def before(root, cfg, reason, p, files, stamp):
    import partitions
    import precision
    policy = cfg.get("admission", {}).get("precision")
    if not policy:
        return
    need(map_key(cfg) not in state(root, cfg)["rejected"], "Review and correct the rejected dependency map")
    prior = partitions.baseline(root, cfg)
    expired = prior and precision.due(prior.get("cycle"), policy)
    shadow = {}
    if prior and (reason == "regression" or expired):
        # Forecast the differential result before resetting anything. Never execute this plan.
        plan = partitions.Plan(root, p, cfg, files, stamp, forecast=True)
        shadow = {n: set(rows) for n, rows in plan.retained.items()}
    if reason in ("environment", "regression") or p["level"] == "release" or expired:
        fence(root, cfg, candidate=p["candidate"], prediction=shadow)
    return forecast(state(root, cfg), cfg, p["candidate"])


def verify(root, cfg, data, publish=False):
    with journal(root, cfg) as (row, store):
        need(data["control_epoch"] == row["epoch"], "A later control invalidated this evidence")
        if row["pending"]:
            need(map_key(cfg) not in row["rejected"], "Review and correct the rejected dependency map")
            need(not data["inherited"] and not data["resumed"] and not any(data["kept"].values()),
                 "Cold control cannot reuse earlier results")
            if publish:
                row.update(pending=False, forecasts={}, controls=row["controls"] + 1)
                store()


def report(root, cfg):
    import timing
    from performance import stats
    from collections import defaultdict
    groups = defaultdict(list)
    attempts = timing.history(root)
    prior, repeated = set(), defaultdict(list)
    for row in attempts:
        if row["status"] != "preflight-passed" or row["reason"] in ("environment", "regression"):
            prior.clear()
        for stage in row["stages"]:
            if stage.get("ms") is not None:
                key = (row["policy"], row["action"], row["status"], stage["stage"],
                       stage.get("selection"), stage["status"])
                groups[key].append(stage["ms"])
                if not stage["stage"].startswith("adapter/"):
                    continue
                identity = (row["policy"], row["scope"], row["candidate"], row["action"],
                            stage["stage"], stage.get("selection"))
                # Never call a recovery, fresh acceptance, or comparison control redundant.
                if row["action"] != "preflight" or row["status"] != "preflight-passed" or (
                        stage["status"] != "passed" or row["reason"] in ("environment", "regression")):
                    prior.discard(identity)
                elif identity in prior and row["reason"] == "retry":
                    repeated[stage["stage"]].append(stage["ms"])
                else:
                    prior.add(identity)
    measurements = [dict(policy=k[0], action=k[1], outcome=k[2], stage=k[3], selection=k[4],
                         result=k[5], ms=stats(x)) for k, x in groups.items()]
    policy = cfg.get("admission", {}).get("precision")
    suites = {}
    if policy:
        for name, cases in policy["suites"].items():
            groups = {target: sum("*" in deps or target in deps for deps in cases.values())
                      for target in policy["targets"]}
            suites[name] = dict(total=len(cases), unknown=sum("*" in r for r in cases.values()),
                                selected=groups, inspect=[k for k, v in groups.items()
                                                         if v == len(cases) and v > 1])
    info = state(root, cfg) if policy else None
    if info:
        info["pending_forecasts"] = len(info.pop("forecasts"))
    return dict(admission=False, control=info, suites=suites,
                attempts=len(attempts), samples=measurements,
                inspect_repeats=[dict(stage=name, repeats=len(times), measured_ms=sum(times))
                                 for name, times in sorted(repeated.items(), key=lambda x: -sum(x[1]))],
                inspect_slow=[m["stage"] for m in measurements
                              if m["ms"]["n"] >= 2 and m["ms"]["p95"] >= 30000])


def command(root, a):
    import partitions
    import resources
    from preflight import isolated_check
    files = {}
    p, cfg = ws.plan(root, a.level, snapshot=files)
    if a.action == "report":
        return report(root, cfg)
    need(p["candidate"] == a.trust, "Trust the exact reviewed candidate")
    policy = cfg.get("admission", {}).get("precision")
    if a.action == "miss":
        need(policy, "No case selection to quarantine")
        fence(root, cfg, miss=True)
        return dict(admission=False, quarantined=True, next="correct-map-and-run-cold")
    if a.action == "seed":
        return seed(root, a, p, files, cfg)
    checks = {c["id"]: c for c in cfg["checks"]}
    unit = cfg.get("admission", {}).get("units", {}).get(a.suite)
    need(unit and a.suite in checks and policy, "Name a configured unittest suite")
    check = checks[a.suite]
    need(check["argv"] == ["{python}", "-I", "-B", "-S", "{loom}/scripts/adapter.py", "cases"],
         "Use the built-in isolated runner")
    plan = partitions.Plan(root, p, cfg, files, {}, diagnostic=True)
    projection = partitions.Plan(root, p, cfg, files, {}, forecast=True)
    observed = {}
    fence(root, cfg, candidate=p["candidate"], prediction=projection.retained)
    previous = forecast(state(root, cfg), cfg, p["candidate"])
    try:
        with resources.slots(root, cfg, [a.suite]):
            isolated_check(root, check, plan.inputs[a.suite], files, {}, observe=(policy["targets"], observed))
    except FailedCases as exc:
        if previous.get(a.suite, set()) & exc.failed:
            fence(root, cfg, miss=True)
        raise
    need(ws.plan(root, a.level)[0] == p, "Calibration inputs changed")
    expected = policy["suites"][a.suite]

    proposals = {}
    for case, item in observed.items():
        declared = expected.get(case, ["*"])
        values = set(declared) | set(item["targets"])
        proposals[case] = ["*"] if "*" in values or item["uncertain"] else sorted(values)
    drift = {n for n in proposals if n not in expected or set(proposals[n]) != set(expected[n])}
    if drift or set(expected) != set(observed):
        fence(root, cfg, miss=True)
    return dict(admission=False, candidate=p["candidate"], suite=a.suite, observed=observed,
                expand=sorted(drift), removed=sorted(set(expected) - set(observed)), proposal=proposals)


def diverges(cases, selected, trace):
    if set(trace) != set(selected):
        return True
    for case, row in trace.items():
        if cases[case] != ["*"] and (row["uncertain"] or not set(row["targets"]) <= set(cases[case])):
            return True
    return False


def seed(root, a, p, files, cfg):
    """Generate conservative draft mappings before installing any selection policy."""
    import precision
    import resources
    from preflight import isolated_check
    from pathlib import Path

    need(a.input in files and not a.input.startswith(".loom/") and a.input.endswith(".json")
         and ws.safe(root, a.input).stat().st_size <= 1024**2, "Use a reviewed project manifest")
    spec = ws.read(root, a.input)
    need(type(spec) is dict and set(spec) == {"inputs", "targets"}, "Check bootstrap manifest")
    inputs, targets = spec["inputs"], spec["targets"]
    need(type(inputs) is list and len(set(inputs)) == len(inputs)
         and all(k in files and not k.startswith(".loom/") for k in inputs)
         and type(targets) is dict and 1 <= len(targets) <= 128, "Check staged sources")
    tests = {k for k in files if k.startswith("tests/") and
             (Path(k).match("test*.py") or Path(k).name == "__init__.py")}
    need(tests and tests <= set(inputs), "Include the full unittest inventory")
    for name, row in targets.items():
        need(precision.ID.fullmatch(name) and type(row) is dict and set(row) == {"file", "function"}
             and row["file"] in inputs and row["file"].endswith(".py")
             and row["function"].isidentifier(), "Supply reviewed function names")
    check = dict(id="calibration", argv=["{python}", "-I", "-B", "-S",
                                        "{loom}/scripts/adapter.py", "cases"])
    observed = {}
    if cfg.get("admission", {}).get("precision"):
        fence(root, cfg)
    capacity = dict(cfg.get("resources", {}))
    for key in resources.GATES:
        if capacity.get(key):
            capacity[key] = ["calibration"]
    capacity["short"] = []
    with resources.slots(root, dict(resources=capacity), ["calibration"]):
        isolated_check(root, check, inputs, files, {}, observe=(targets, observed))
    need(ws.plan(root, a.level)[0] == p, "Calibration inputs changed")
    draft = {case: ["*"] if v["uncertain"] or not v["targets"] else v["targets"]
             for case, v in observed.items()}
    return dict(admission=False, candidate=p["candidate"], proposal=draft, observed=observed,
                next="review-static-consumers-and-negative-controls")
