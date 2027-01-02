"""Project-owned early checks. No partial result is admission evidence."""

from fnmatch import fnmatchcase
import re

import worker
import workspace as ws
from workspace import CACHE, need, safe, digest

BASE = CACHE + "preflight-base.json"
TARGET_BASE = CACHE + "targets/baseline.json"
RESULTS = CACHE + "preflight-reuse.json"
RESULT_LIMIT = 1024**2


def strings(values):
    return type(values) is list and all(type(s) is str and s.strip() for s in values)


def validate(cfg, ids, files):
    spec = cfg.get("preflight")
    if "preflight" not in cfg:
        return
    fields = {"always", "required", "adapters", "areas"}
    need(isinstance(spec, dict) and fields <= set(spec) <= fields | {"isolated", "workers", "reuse", "tiers", "selection"}
         and ("selection" not in spec or spec["selection"] == "impact")
         and strings(spec["required"]) and strings(spec["always"])
         and isinstance(spec["adapters"], list) and isinstance(spec["areas"], list),
         "Check preflight in .loom/project.json. It needs the lists always, required, adapters and areas. "
         "Optional are isolated, workers, reuse, tiers and selection, which can only be impact")
    for name in spec["required"]:
        need(not name.casefold().startswith(".loom/local/")
             and not any(part.lower() in ws.IGNORE for part in name.split("/"))
             and name in files, "preflight.required names a file outside this candidate: " + name)
    names = set(ids)
    for check in spec["adapters"]:
        need(isinstance(check, dict) and set(check) == {"id", "argv"}
             and type(check["id"]) is str and re.fullmatch(r"[a-z0-9_-]{1,64}", check["id"])
             and check["id"] not in names and strings(check["argv"]) and check["argv"],
             "Each of preflight.adapters needs only an id of its own, in lower case, and argv")
        names.add(check["id"])
    areas = {}
    used = set(spec["always"])
    for area in spec["areas"]:
        need(isinstance(area, dict) and set(area) == {"id", "paths", "tests", "depends"}
             and type(area["id"]) is str and re.fullmatch(r"[a-z0-9_-]{1,64}", area["id"])
             and area["id"] not in areas and strings(area["paths"]) and area["paths"]
             and strings(area["tests"]) and strings(area["depends"]),
             "Each of preflight.areas needs only an id of its own, in lower case, and the lists paths, tests and "
             "depends. Only tests and depends can be empty")
        areas[area["id"]] = area
        used.update(area["tests"])
    unknown = sorted(used - names) + sorted({d for a in areas.values() for d in a["depends"]} - areas.keys())
    need(not unknown, "preflight names a check or area that does not exist: " + ", ".join(unknown[:3]))
    need(names - ids <= used, "No area or always uses these early adapters: " + ", ".join(sorted(names - ids - used)[:3]))
    from delivery import BUDGETS
    tiers = spec.get("tiers", {})
    need(type(tiers) is dict and tiers.keys() <= areas.keys()
         and all(type(v) is str and v in BUDGETS for v in tiers.values()), "Invalid feedback tier")
    if set(spec) - {"tiers", "selection"} == fields:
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


def paths_from(seeds, edges):
    """One shortest explanation for each reachable area, including cycles."""
    from collections import deque
    paths = {key: [key] for key in sorted(seeds)}
    queue = deque(paths)
    while queue:
        key = queue.popleft()
        for other in edges[key]:
            if other not in paths:
                paths[other] = paths[key] + [other]
                queue.append(other)
    return paths


def impact(spec, changed, roots=()):
    depends = {a["id"]: a["depends"] for a in spec["areas"]}
    consumers = {name: [] for name in depends}
    for area, inputs in depends.items():
        for name in inputs:
            consumers[name].append(area)
    direct, unknown = set(), []
    inputs = paths_from(roots, depends)
    seeds = set()
    for name in sorted(changed):
        found = owners(spec, (name,))
        if not found or name.startswith(".loom/"):
            unknown.append(name)
        direct.update(found)
        if not roots or found & inputs.keys():
            seeds.update(found)
    # An unchanged library is an input, not a reason to visit its other consumers.
    primary = sorted(inputs)
    affected = paths_from(seeds, consumers)
    for name, path in paths_from(affected, depends).items():
        inputs.setdefault(name, path)
    return dict(direct=sorted(direct), primary=primary, unmapped=unknown,
                consumers=affected, inputs=inputs)


def snapshot(root, cfg, files, *, engine=None):
    stamp = dict(checkout=ws.checkout(root), engine=engine or ws.engine(), config=digest(ws.settings(cfg)))
    return dict(stamp, files=files, digest=digest([stamp, files]))


# The stash must leave the project file and its lock alone, or the baseline would describe an older pair.
REBASE = (" Set the edits aside, for example with git stash push -u -- . ':(exclude).loom', or check out the commit "
          "before them. Then run target baseline there and bring the edits back")
TASK_POLICY = ("The project policy differs from the one at the first E1 of this task. "
               "Finish the task with all checks or open a new one for this deliverable")
UNMAPPED = ("Nobody stated what the unmapped paths affect, so every check counts. Give them an area in "
            "preflight.areas of .loom/project.json.")


def stale(data, now):
    """Say why the comparison point is unusable. Without one every check counts, related or not."""
    if type(data) is not dict or not data:
        return "No target baseline in this folder." + REBASE
    for key, text in (("checkout", "The target baseline belongs to another folder."),
                      ("engine", "Loomix was updated after the target baseline."),
                      ("config", ".loom/project.json changed after the target baseline.")):
        if data.get(key) != now[key]:
            return text + REBASE
    return "The target baseline is damaged." + REBASE


def changes(root, p, cfg, files, roots):
    if "task" in p:
        import flow
        book = flow.book(root, ws.read(root, flow.TASK))
        prior = book.get("target_baseline", book["baseline"]) if roots else book["baseline"]
        if roots and book.get("target_policy") != digest(cfg):
            return set(), "no-baseline", dict(advice=TASK_POLICY)
        files = flow.scope(files)
    else:
        path = TARGET_BASE if roots else BASE
        data = ws.read(root, path) if safe(root, path).exists() else {}
        prior = data.get("files") if type(data) is dict else None
        if prior is None and not roots:
            return set(), "no-baseline", {}
        now = snapshot(root, cfg, prior, engine=p.get("engine"))
        if prior is not None and data != now:
            prior = None
        if roots and prior is None:
            return set(), "no-baseline", dict(advice=stale(data, now))
    if not isinstance(prior, dict):
        return set(), "no-baseline", {}
    changed = {k for k in files.keys() | prior.keys() if files.get(k) != prior.get(k)}
    if roots:  # Composition verified the lock. It follows from the files, so it is no edit of its own.
        changed.discard(ws.LOCK)
    comparison = {"baseline": digest(prior)} if roots else {}
    if prior.keys() != files.keys():
        # Composition already checked that no new technology, module or rule file came in unnoticed.
        # The reviewed map judges a new or removed file like an edit of it: its areas and their consumers.
        if "preflight" in cfg and all(not path.startswith(".") and owners(cfg["preflight"], (path,))
                                      for path in files.keys() ^ prior.keys()):
            comparison.update((key, sorted(names)) for key, names in (
                ("additions", files.keys() - prior.keys()), ("removals", prior.keys() - files.keys())) if names)
            return changed, None, comparison
        return changed, "inventory-change", comparison
    return changed, None if changed else "no-change", comparison


def selection(root, p, cfg, files, roots=()):
    from delivery import effort

    spec = cfg.get("preflight", {})
    changed, fallback, comparison = changes(root, p, cfg, files, roots)
    observed = {}
    settings = cfg.get("components", {})
    if spec and changed and settings.get("mode") == "native":
        import component_map
        import components
        data = components.model(root, files, cfg)
        observed = component_map.observed(data["edges"], changed, settings["sources"])
        if set(settings["sources"]) - files.keys():
            fallback = "missing-reader"
    detail = impact(spec, changed.union(observed), roots) if spec else {}
    if observed:
        detail["observed"] = observed
    directed = spec.get("selection") == "impact"
    if fallback in ("inventory-change", "missing-reader"):
        reason = fallback
    elif not spec:
        reason = "no-map"
    elif fallback:
        reason = "no-baseline-or-change"
    else:
        reason = "unmapped-input" if detail["unmapped"] else "mapped"
    budget = effort(spec, changed, reason, p["level"], detail=detail)
    if fallback == "no-baseline":
        budget["changed_files"] = None
    if reason not in ("mapped", "no-baseline-or-change"):
        fallback = reason
    if directed:
        if roots and fallback == "no-change":
            fallback = None
        if not roots and p["level"] == "release":
            fallback = "project-release"
        if changed.intersection(spec["required"] + cfg.get("admission", {}).get("required", [])):
            fallback = "required-input"
    elif "tiers" in spec and budget["tier"] == "critical":
        fallback = fallback or "critical-tier"

    reasons = {}

    def include(names, why):
        for name in names:
            reasons.setdefault(name, []).append(why)

    areas = set(budget["areas"])
    include(spec.get("always", []), "always")
    import components
    for check in p.get("task", {}).get("requirements", {}).values():
        include(components.proofs(cfg, check), "requirement")
    for area in spec.get("areas", []):
        if area["id"] in areas:
            include(area["tests"], "area/" + area["id"])
    for name, inputs in spec.get("isolated", {}).items():
        active = detail["consumers"].keys() if directed else areas
        if active & owners(spec, inputs) or changed.intersection(spec["required"]):
            include([name], "isolated-input")
    early = spec.get("adapters", [])
    all_ids = {c["id"] for c in early + cfg["checks"] + cfg["models"]}
    # Keep real task requirements and mapped checks even if part of the change is unknown.
    uncertain = (spec and not spec["always"] and not roots and p["level"] != "release"
                 and fallback in ("no-change", "no-baseline", "unmapped-input", "inventory-change"))
    if fallback and not uncertain:
        include(sorted(all_ids - reasons.keys()), "fallback/" + fallback)
    if roots and fallback == "required-input":
        comparison["advice"] = "A required input changed. Keep all checks, even when that path has a mapped area"
    elif roots and fallback == "inventory-change" and any(path.startswith(".") for path in changed):
        comparison["advice"] = "A hidden path at the project root changed. Review the settings and keep all checks"
    elif roots and detail["unmapped"]:
        # An open task keeps the map from its first E1. It cannot move its own comparison point.
        comparison["advice"] = "No test is known to read the unmapped paths, so every check counts. No setting is needed." if (
            "topology" in cfg.get("components", {})) else UNMAPPED + (" The next task can then use it" if "task" in p else REBASE)
    detail.update(fallback=fallback, reasons=reasons, **comparison)
    return reason, budget, detail, all_ids


def deferred_reader(cfg):
    spec = cfg.get("preflight", {})
    if "reports" in cfg and (spec.get("adapters") or spec.get("always") == []):
        if cfg["reports"]["check"] not in spec["always"]:
            return cfg["reports"]["check"]


def final_only(cfg):
    # Broad preflight must not consume heavy suites or revoke final per-case evidence.
    admission = cfg.get("admission", {})
    names = set(admission.get("heavy", []))
    names.update(admission.get("precision", {}).get("suites", {}))
    reader = deferred_reader(cfg)
    if reader:
        names.add(reader)
    return names


def preview(root, p, cfg, files):
    """Share the exact diagnostic selection between planning and execution."""
    reason, budget, detail, all_ids = selection(root, p, cfg, files)
    selected = set(detail["reasons"])
    # Receipt validation cannot run before the native cut. Never drop a model or a final gate.
    deferred = selected & final_only(cfg)
    if deferred_reader(cfg) in deferred and cfg["preflight"]["always"]:
        for model in cfg["models"]:
            selected.add(model["id"])
            detail["reasons"].setdefault(model["id"], []).append("native-model")
    selected -= deferred
    need(selected <= all_ids, "Unknown diagnostic")
    return dict(candidate=p["candidate"], selection=reason, selected=sorted(selected),
                relevance=detail, excluded=sorted(all_ids - selected - deferred),
                deferred=sorted(deferred), **budget, missing=p["missing"], admission=False)


def feedback(root, p, cfg, files, summary=None):
    """Display only. Keep local history out of candidate identity and gate decisions."""
    import admission
    import timing

    try:
        if summary is None:
            summary = preview(root, p, cfg, files)
        rows = timing.history(root)
        current = admission.current(root, p).get("status")
        review = admission.read(root, p).get("status")
    except (ValueError, OSError, TypeError, KeyError, AttributeError, RecursionError):
        return dict(focused=False, reason="unavailable", advice="Inspect preflight, timings and admit status")

    selected = set(summary["selected"])
    checks = set(p["checks"]) | set(p.get("final_scope", {}).get("excluded", []))
    eligible = checks - final_only(cfg)
    result = dict(selected=len(selected), project_checks=len(selected & checks), eligible_checks=len(eligible))
    policy = timing.policy_key(cfg, p["level"])
    for row in reversed(rows):
        if (row["action"] == "preflight" and row["status"] == "preflight-passed" and "ms" in row
                and row["policy"] == policy and
                {s["stage"][8:] for s in row["stages"] if s["stage"].startswith("adapter/")} == selected):
            result["last_preflight_ms"] = row["ms"]
            break
    key = timing.task_key(p.get("task", {}))
    attempts = [r for r in rows if r["action"] == "qualify" and
                (r.get("task_key") == key if key else r["candidate"] == p["candidate"])]
    if attempts:
        last = attempts[-1]
        result.update(qualifications=len(attempts), last_qualification_ms=last.get("ms"),
                      last_qualification_status=last["status"])
        if last["candidate"] != p["candidate"] or last["status"] == "failed":
            result["before_repeat"] = ("Collect related counterexamples, check the fix together and "
                                       "identify which evidence needs renewal")

    def answer(reason, advice):
        return dict(result, focused=reason == "mapped", reason=reason, advice=advice)

    # Nothing failed after Ctrl-C, so the same checks may simply run again.
    if rows and rows[-1]["status"] == "running" and not timing.interrupted(rows[-1]):
        return answer("unfinished", "Check the original job and receipts before any retry")
    if current in (*admission.DONE, "rejected", "tested") or review in ("frozen", "changes"):
        return answer("existing-evidence", "Inspect admit status and any checkpoint before another run")
    if rows and rows[-1]["candidate"] == p["candidate"]:
        if rows[-1]["status"] == "preflight-passed":
            return answer("unchanged-pass", "Check what new evidence a repeat would provide")
        if rows[-1]["status"] == "failed":
            return answer("failed-attempt", "Inspect timings and reproduce the failing case first. If only the "
                          "environment was repaired, use preflight --trust HASH --reason environment")
    if not selected:
        return answer(summary["relevance"]["fallback"] or "no-diagnostics",
                      "No diagnostic selected. Inspect any comparison gap before choosing checks")
    fallback = summary["relevance"]["fallback"]
    if fallback or (eligible and eligible <= selected):
        paths = summary["relevance"].get("unmapped") or []
        unknown = ("No test is known to read %s%s, so the final run takes every check. No setting is needed. "
                   if "topology" in cfg.get("components", {}) else "No area in preflight.areas covers %s%s. ") % (
            ", ".join(paths[:3]), " and %d more" % (len(paths) - 3) if len(paths) > 3 else "") if paths else ""
        return answer(fallback or "all-checks",
                      unknown + "Start with a small native probe. Justify broad checks separately")
    target = summary["target_seconds"]
    if target and result.get("last_preflight_ms", 0) > target * 1000:
        return answer("over-budget", "Inspect timings for slow checks and queue waits. Choose a smaller probe")
    return answer("mapped", "Inspect preflight and wrapper costs before using preflight --focused")


def command(root, p, cfg, a, files):
    import time
    from delivery import elapsed
    from gate import run

    if a.snapshot:
        need("task" not in p, "Use the managed baseline")
        need(a.trust == p["candidate"] and ws.plan(root, p["level"])[0] == p,
             "Review the baseline first")
        ws.save(root, BASE, snapshot(root, cfg, files))
        return dict(status="baseline", candidate=p["candidate"], admission=False)
    summary = preview(root, p, cfg, files)
    selected = set(summary["selected"])
    advice = feedback(root, p, cfg, files, summary)
    summary["feedback"] = advice
    if not selected:
        if summary["relevance"]["fallback"] not in (None, "no-change"):
            return dict(summary, status="unresolved")
        return dict(summary, status="not-applicable")
    if not a.trust:
        return dict(summary, status="preview")
    if a.focused:
        need(advice["focused"], "Focused preflight stopped (%s). %s" % (advice["reason"], advice["advice"]))
    start = time.monotonic()
    result = run(root, p, cfg, a.trust, False, selected=selected, reason=a.reason,
                 files=files, mapped=summary["selection"] == "mapped" and not summary["relevance"]["fallback"])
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
    import time
    from pathlib import Path
    from gate import available, counts, invoke
    from timing import utc

    name = check["id"]
    start = time.monotonic()
    stage.update(stage="adapter/" + name, start=utc(), status="failed")
    try:
        with worker.scratch(prefix="loom-preflight-") as tmp:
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
            result = available(invoke(check, folder, packet, isolated=True, owner=root), name)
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
        return digest([self.stamp, name, self.plan["inputs"][name], {n: self.files[n] for n in inputs}])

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
            names = resources.order(self.config, [name for name, _ in jobs], self.root)
            jobs = [(name, {}) for name in names]
            with slots(self.root, self.plan, self.config, names, self.attempt, isolated=True) as grant:
                self.execute(jobs[:grant["workers"]], early, checks)
                del jobs[:grant["workers"]]

    def execute(self, jobs, early, checks):
        with worker.pool(max_workers=len(jobs)) as pool:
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
