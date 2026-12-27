"""Project-owned early checks. No partial result is admission evidence."""

from fnmatch import fnmatchcase
import re

import workspace as ws
from workspace import CACHE, need, safe, digest

BASE = CACHE + "preflight-base.json"
RESULTS = CACHE + "preflight-reuse.json"
RESULT_LIMIT = 1024**2


def strings(values):
    return type(values) is list and all(type(s) is str and s.strip() for s in values)


def validate(cfg, ids, files):
    spec = cfg.get("preflight")
    if "preflight" not in cfg:
        return
    fields = {"always", "required", "adapters", "areas"}
    need(isinstance(spec, dict) and fields <= set(spec) <= fields | {"isolated", "workers", "reuse", "tiers"}
         and strings(spec["required"]) and strings(spec["always"]) and spec["always"]
         and isinstance(spec["adapters"], list) and isinstance(spec["areas"], list),
         "Invalid preflight schema")
    for name in spec["required"]:
        need(not name.casefold().startswith(".loom/local/")
             and not any(part.lower() in ws.IGNORE for part in name.split("/"))
             and name in files, "Required inputs must be part of this candidate")
    names = set(ids)
    for check in spec["adapters"]:
        need(isinstance(check, dict) and set(check) == {"id", "argv"}
             and type(check["id"]) is str and re.fullmatch(r"[a-z0-9_-]{1,64}", check["id"])
             and check["id"] not in names and strings(check["argv"]) and check["argv"],
             "Invalid early adapter")
        names.add(check["id"])
    areas = {}
    used = set(spec["always"])
    for area in spec["areas"]:
        need(isinstance(area, dict) and set(area) == {"id", "paths", "tests", "depends"}
             and type(area["id"]) is str and re.fullmatch(r"[a-z0-9_-]{1,64}", area["id"])
             and area["id"] not in areas and strings(area["paths"]) and area["paths"]
             and strings(area["tests"]) and area["tests"] and strings(area["depends"]),
             "Invalid or empty preflight area")
        areas[area["id"]] = area
        used.update(area["tests"])
    need(used <= names and names - ids <= used
         and all(set(a["depends"]) <= areas.keys() for a in areas.values()),
         "Unknown dependency, missing check or unreachable early adapter")
    from delivery import BUDGETS
    tiers = spec.get("tiers", {})
    need(type(tiers) is dict and tiers.keys() <= areas.keys()
         and all(type(v) is str and v in BUDGETS for v in tiers.values()), "Invalid feedback tier")
    if set(spec) - {"tiers"} == fields:
        return
    isolated, workers = spec.get("isolated"), spec.get("workers", 1)
    need(type(isolated) is dict and isolated
         and set(isolated) <= names - ids - set(spec["always"])
         and type(workers) is int and 1 <= workers <= 4
         and type(spec.get("reuse", False)) is bool, "Invalid isolated preflight policy")
    for check in spec["adapters"]:
        if check["id"] not in isolated:
            continue
        inputs = isolated[check["id"]]
        script = check["argv"][-1]
        need(strings(inputs) and len(set(inputs)) == len(inputs) and script in inputs
             and all(n in files and not n.casefold().startswith(".loom/")
                     and not any(part.lower() in ws.IGNORE for part in n.split("/"))
                     for n in inputs)
             and check["argv"] == ["{python}", "-I", "-B", "-S", script]
             and script.endswith(".py") and not script.startswith("-") and "{loom}" not in script,
             "Use an isolated Python script and declare its exact project inputs")


def required(root, cfg):
    for name in cfg.get("preflight", {}).get("required", []):
        need(not name.casefold().startswith(".loom/local/") and safe(root, name).is_file(),
             "Missing required project input")


def owners(spec, names):
    return {area["id"] for area in spec["areas"]
            if any(fnmatchcase(name, path) for path in area["paths"] for name in names)}


def expand(spec, affected):
    # An edit can invalidate both a dependency and all its other consumers.
    while True:
        previous = len(affected)
        for area in spec["areas"]:
            group = {area["id"], *area["depends"]}
            if affected & group:
                affected.update(group)
        if len(affected) == previous:
            break


def select(spec, changed, fallback):
    if not spec or not changed:
        return fallback, "no-map" if not spec else "no-baseline-or-change"
    affected = set()
    for name in changed:
        found = owners(spec, (name,))
        if not found or name.startswith(".loom/"):
            return fallback, "unmapped-input"
        affected.update(found)
    expand(spec, affected)
    tests = set(spec["always"])
    for area in spec["areas"]:
        if area["id"] in affected:
            tests.update(area["tests"])
    for name, inputs in spec.get("isolated", {}).items():
        if affected & owners(spec, inputs) or changed.intersection(spec["required"]):
            tests.add(name)
    return tests, "mapped"


def command(root, p, cfg, a, files):
    from gate import run

    spec = cfg.get("preflight")
    task = p.get("task")
    if task:
        need(not a.snapshot, "Use the managed baseline")
        import flow
        prior = flow.book(root, ws.read(root, flow.TASK))["baseline"]
        current = flow.scope(files)
    else:
        stamp = dict(checkout=ws.checkout(root), engine=ws.engine(), config=digest(cfg))
        if a.snapshot:
            need(a.trust == p["candidate"] and ws.plan(root, p["level"])[0] == p,
                 "Review the baseline first")
            ws.save(root, BASE, dict(stamp, files=files))
            return dict(status="baseline", candidate=p["candidate"], admission=False)
        data = ws.read(root, BASE) if safe(root, BASE).exists() else {}
        prior = (data.get("files") if type(data) is dict and
                 all(data.get(k) == v for k, v in stamp.items()) else None)
        current = files

    changed = set()
    if isinstance(prior, dict):
        changed = {k for k in current.keys() | prior.keys() if current.get(k) != prior.get(k)}
    early = cfg.get("preflight", {}).get("adapters", [])
    all_ids = {c["id"] for c in early + cfg["checks"] + cfg["models"]}
    selected, reason = select(spec, changed, all_ids)
    if task:
        selected.update(task["requirements"].values())
    if isinstance(prior, dict) and prior.keys() != current.keys():
        selected, reason = all_ids, "inventory-change"
    from delivery import effort, elapsed
    budget = effort(spec, changed, reason, p["level"])
    if not isinstance(prior, dict):
        budget["changed_files"] = None
    if spec and "tiers" in spec and budget["tier"] == "critical":
        selected = all_ids
    # Receipt validation cannot run before the native cut. Never drop a model or a final gate.
    deferred = set()
    if "reports" in cfg and early and spec.get("always"):
        final = cfg["reports"]["check"]
        if final in selected and final not in spec["always"]:
            deferred.add(final)
            selected = (selected - deferred) | {m["id"] for m in cfg["models"]}
    # Never let a broad diagnostic fallback start an explicitly final-only native suite.
    admission = cfg.get("admission", {})
    deferred.update(selected.intersection(admission.get("heavy", [])))
    # A wide diagnostic pass cannot spend or revoke final per-case evidence.
    deferred.update(selected.intersection(admission.get("precision", {}).get("suites", {})))
    selected -= deferred
    need(selected and selected <= all_ids, "No eligible diagnostics. Configure a cheap readiness adapter")
    import time
    summary = dict(candidate=p["candidate"], selection=reason, selected=sorted(selected),
                   deferred=sorted(deferred), **budget,
                   missing=p["missing"], admission=False)
    if not a.trust:
        return dict(summary, status="preview")
    start = time.monotonic()
    result = run(root, p, cfg, a.trust, False, selected=selected, reason=a.reason,
                 files=files, mapped=reason == "mapped")
    return dict(summary, **result, **elapsed(summary, time.monotonic() - start))


def previous(root, run):
    path = safe(root, RESULTS)
    if path.is_file() and path.stat().st_size <= RESULT_LIMIT:
        try:
            data = ws.read(root, RESULTS)
            if (type(data) is dict and set(data) == {"run", "checks", "digest"}
                    and type(data["checks"]) is dict and data["run"] == run
                    and data["digest"] == digest([run, data["checks"]])):
                return data["checks"]
        except (ValueError, RecursionError):
            pass
    return {}


def isolated_check(root, check, inputs, files, stage, selection=None, observe=None):
    import shutil
    import tempfile
    import time
    from pathlib import Path
    from gate import invoke, counts
    from timing import utc

    name = check["id"]
    start = time.monotonic()
    stage.update(stage="adapter/" + name, start=utc(), status="failed")
    try:
        with tempfile.TemporaryDirectory(prefix="loom-preflight-") as tmp:
            folder = Path(tmp)
            for path in inputs:
                source = safe(root, path)
                target = safe(folder, path)
                target.parent.mkdir(parents=True, exist_ok=True)
                with source.open("rb") as original, target.open("xb") as copy:
                    shutil.copyfileobj(original, copy)
                need(ws.checksum(target) == files[path][0], "Changed preflight input")
                target.chmod(0o600 | files[path][1])
            packet = {"id": name}
            if selection:
                packet["cases"] = selection[1]
            if observe:
                packet["observe"] = {k: t for k, t in observe[0].items() if t["file"] in inputs}
            result = invoke(check, folder, packet, isolated=True)
            if (observe or selection) and type(result) is dict and "failed_cases" in result:
                from calibration import FailedCases
                raise FailedCases(result["failed_cases"])
            if observe:
                import precision
                seen = result.pop("observed")
                need(type(seen) is dict and seen and len(seen) <= 20000
                     and all(precision.ID.fullmatch(k) for k in seen), "Invalid observed inventory")
                observe[1].update(seen)
                if not selection:
                    selection = (seen, sorted(seen))
            if selection:
                import precision
                result = precision.check_results(*selection, result)
            counts(result, name)
        stage["status"] = "passed"
        return result
    finally:
        stage.update(end=utc(), ms=round((time.monotonic() - start) * 1000))


class Diagnostics:
    """Only selected early scripts can enter here. The owner alone writes local state."""

    def __init__(self, root, spec, files, mapped, attempt, p, cfg):
        self.plan, self.config = p, cfg
        self.root, self.spec, self.files, self.attempt = root, spec, files, attempt
        self.inputs = spec["isolated"]
        self.workers = spec.get("workers", 1)
        self.reuse = mapped and spec.get("reuse", False)
        self.keys, self.prior, self.reused = {}, {}, []
        if not self.reuse:
            return
        import sys
        from pathlib import Path

        # The inventory lock includes the engine digest and the file list.
        runtime = Path(sys.executable).resolve()
        policy = {n: files[n] for n in files if n.startswith(".loom/") or n in spec["required"]}
        self.stamp = digest([ws.checkout(root), attempt.row["policy"], attempt.row["scope"],
                             policy, sys.platform, sys.version, str(runtime), ws.checksum(runtime)])
        if len(attempt.rows) > 1 and attempt.row["reason"] != "environment":
            last = attempt.rows[-2]
            if last["action"] == "preflight" and last["status"] == "preflight-passed":
                self.prior = previous(root, last["run"])

    def key(self, name):
        areas = self.spec["areas"]
        affected = {a["id"] for a in areas if name in a["tests"]}
        affected.update(owners(self.spec, self.inputs[name]))
        expand(self.spec, affected)
        paths = {p for a in areas if a["id"] in affected for p in a["paths"]}
        inputs = set(self.inputs[name])
        inputs.update(n for n in self.files if any(fnmatchcase(n, p) for p in paths))
        return digest([self.stamp, name, {n: self.files[n] for n in inputs}])

    def batch(self, names, early, checks):
        jobs = []
        for name in names:
            if self.reuse:
                self.keys[name] = self.key(name)
                entry = self.prior.get(name)
                if (type(entry) is list and len(entry) == 2 and entry[0] == self.keys[name]
                        and type(entry[1]) is int and entry[1] > 0):
                    checks[name] = dict(passed=entry[1], failed=0, skipped=0)
                    self.reused.append(name)
                    continue
            jobs.append((name, {}))
        from admission import slots
        import resources
        while jobs:
            names = resources.order(self.config, [name for name, _ in jobs])
            jobs = [(name, {}) for name in names]
            with slots(self.root, self.plan, self.config, names, self.attempt) as grant:
                self.execute(jobs[:grant["workers"]], early, checks)
                del jobs[:grant["workers"]]

    def execute(self, jobs, early, checks):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            pending = {name: pool.submit(isolated_check, self.root, early[name],
                                         self.inputs[name], self.files, stage)
                       for name, stage in jobs}
        # Join the bounded batch before reporting failure or starting the next group.
        self.attempt.row["stages"].extend(stage for _, stage in jobs)
        self.attempt.flush()
        for name, future in pending.items():
            checks[name] = future.result()

    def finish(self, record):
        record["reused"] = sorted(self.reused)
        if self.reuse:
            run = record["run"]
            checks = {k: [key, record["checks"][k]["passed"]] for k, key in self.keys.items()}
            data = ws.raw(dict(run=run, checks=checks, digest=digest([run, checks])))
            if len(data) <= RESULT_LIMIT:
                ws.replace(self.root, RESULTS, data)
