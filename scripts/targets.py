"""Fresh checks for one deliverable. A target receipt never enters project admission."""

from fnmatch import fnmatchcase
import re
import secrets
import time

import check_inputs
import execution
import flow
import gate
import models
import parallel
import preflight
import profiles
import resources
import worker
import workspace as ws
from workspace import digest, need

FAILURES = ws.CACHE + "targets/failed-checks.json"


def receipt(name):
    return ws.CACHE + "targets/receipt-" + name + ".json"


def failures(root, *, create=False):
    """A pending or unsuccessful check revokes older evidence that used it."""
    if not ws.safe(root, FAILURES).exists():
        need(create, "Missing target history. Repeat the affected checks")
        # No adapter ID can start with @. Losing the ledger must never revive
        # receipts from a previous generation, even if no failures remain.
        mark(root, {"@generation": secrets.token_hex(16)})
    saved = ws.read(root, FAILURES)
    need(saved["digest"] == digest(saved["checks"]) and "@generation" in saved["checks"],
         "Damaged target history")
    return saved["checks"]


def mark(root, checks):
    ws.save(root, FAILURES, dict(checks=checks, digest=digest(checks)))


def epoch(root, names, *, create=False):
    prior = failures(root, create=create)
    return digest([prior["@generation"], {k: prior.get(k) for k in names}])


def register(sub):
    parser = sub.add_parser("target", allow_abbrev=False, help="Check a named deliverable separately")
    parser.add_argument("action", choices=("baseline", "plan", "check", "verify"))
    parser.add_argument("name", nargs="?")
    parser.add_argument("--trust")


def validate(cfg):
    spec = cfg.get("preflight", {})
    targets = cfg["targets"]
    need(spec.get("selection") == "impact" and type(targets) is dict and targets,
         "Review the impact map before declaring targets")
    checks = {c["id"] for c in cfg["checks"] + cfg["models"]}
    areas = {a["id"] for a in spec["areas"]}
    fields = {"owner", "policy", "areas", "profiles", "required", "artifacts"}
    known = dict(areas=(areas, "preflight.areas"), profiles=(profiles.CATALOG.keys(), "the profile catalog"),
                 required=(checks, "checks and models"))
    for name, row in targets.items():
        need(re.fullmatch("[a-z0-9_-]{1,64}", name), "Name targets with 1 to 64 of a-z, 0-9, _ and -")
        where = " in target " + name + " of .loom/project.json"
        need(type(row) is dict and set(row) == fields, "Give exactly " + ", ".join(sorted(fields)) + where)
        for k in ("owner", "policy"):
            need(type(row[k]) is str and row[k].strip() and row[k].isprintable(), "Fill in " + k + where)
        for k in ("areas", "profiles", "required", "artifacts"):
            need(preflight.strings(row[k]) and row[k] and len(set(row[k])) == len(row[k]),
                 "List " + k + " without gaps or repeats" + where)
            if k in known:
                unknown = sorted(set(row[k]) - known[k][0])
                need(not unknown, "Not in " + known[k][1] + ": " + ", ".join(unknown[:3]) + ". Check " + k + where)


def plan(root, name):
    exclusions = set()
    files = ws.inventory(root, exclusions=exclusions)
    cfg = ws.config(root)
    lock, _ = ws.composition(root, files, cfg)
    choices = sorted(cfg.get("targets", {}))
    need(choices, "Declare a reviewed target in .loom/project.json first. See references/targets.md")
    need(name in choices, "Name a target from .loom/project.json: " + ", ".join(choices))
    _, level, _ = ws.policy(lock["discovery"], cfg)
    p = dict(candidate=digest(["target", name, files, ws.checkout(root)]), level=level, missing=[])
    flow.attach(root, p, files, cfg)
    target = cfg["targets"][name]
    spec = cfg["preflight"]
    _, budget, detail, inventory = preflight.selection(root, p, cfg, files, target["areas"])
    areas = {a["id"]: a for a in spec["areas"]}
    scope = set(areas) if detail["fallback"] else set(budget["areas"])
    reasons = detail["reasons"]
    probes = cfg.get("admission", {}).get("probes", [])
    for key in probes:
        reasons.setdefault(key, []).append("probe")
    for key in target["required"]:
        reasons.setdefault(key, []).append("policy/" + name)
    guards = [*probes, *spec["always"]]
    final = {c["id"]: c for c in cfg["checks"] + cfg["models"]}
    selected = list(dict.fromkeys([*guards, *(k for k in final if k in reasons)]))
    # Never call an isolated unit, a frozen suite or a report reader outside its protocol.
    policy = cfg.get("admission", {})
    incompatible = set(policy.get("units", {})) | set(policy.get("heavy", []))
    incompatible.update(policy.get("precision", {}).get("views", {}))
    incompatible.add(cfg.get("reports", {}).get("check"))
    missing = ["dedicated target adapter for " + k for k in selected if k in incompatible]
    for area in sorted(scope):
        if not final.keys() & set(areas[area]["tests"]):
            missing.append("target check for area " + area)
    # An unrelated suite selected by a fallback cannot fill a hole in the product's contract.
    primary = set(target["required"])
    for area in detail["primary"]:
        primary.update(areas[area]["tests"])
    _, obligations = profiles.obligations(target["profiles"], "release")
    coverage = {key: [c["id"] for c in cfg["checks"] if c["id"] in primary and key in c["covers"]]
                for key in obligations}
    missing.extend(key for key in obligations if not coverage[key])
    if "stateful" in target["profiles"] and not any(c["id"] in primary for c in cfg["models"]):
        missing.append("target state model")
    host = cfg.get("execution", {}).get("host")
    if host and host != execution.HOST:
        missing.append("native system required: " + host)
    names = ws.project_names(files)
    paths = {key: sorted(path for path in names
                         if any(fnmatchcase(path, pattern) for pattern in areas[key]["paths"]))
             for key in sorted(scope)}
    missing.extend("inputs for area " + key for key, names in paths.items() if not names)
    manifest = {path: files[path][0] for names in paths.values() for path in names}
    for path in target["artifacts"]:
        if path not in files and (set(path) & set(":\\") or any(part in ("", ".", "..") for part in path.split("/"))):
            missing.append("path from the project root like dist/app.zip instead of target artifact " + path)
        elif path not in files:
            place = ws.safe(root, path)
            missing.append(("name the files in target artifact %s or pack it. It is a folder" if place.is_dir() else
                            "include target artifact %s. Git ignores it or its folder is left out of the inventory"
                            if place.exists() else "build target artifact %s") % path)
        elif not any(path in paths[key] for key in detail["primary"]):
            missing.append("map target artifact " + path)
    if target["policy"] not in names:
        missing.append("target policy " + target["policy"])
    else:
        manifest[target["policy"]] = files[target["policy"]][0]
    commands = {"checks": [c for c in cfg["checks"] + spec["adapters"] if c["id"] in selected]}
    check_inputs.discovery(root, commands, files, exclusions)
    inputs = check_inputs.measure(root, cfg, selected)
    # Target checks are evidence for a separate review. Project documentation
    # decisions are recorded against the project candidate only.
    missing.extend(gap for gap in p["missing"] if gap != "documentation review")
    result = dict(target=name, level="release", project_level=p["level"], contract=target,
                  coverage=coverage, paths=paths, manifest=manifest, relevance=detail,
                  selected=selected, diagnostics=sorted(reasons.keys() - set(selected)),
                  excluded=sorted(inventory - reasons.keys()), missing=missing, admission=False)
    result["candidate"] = digest([p["candidate"], inputs, result])
    return result, cfg


def invoke(root, check, scope):
    name = check["id"]
    packet = dict(id=name, target=scope["target"], candidate=scope["candidate"],
                  artifacts={k: scope["manifest"][k] for k in scope["contract"]["artifacts"]})
    if "graph" in check:
        model = models.generate(check["graph"])
        packet["routes"] = model["routes"]
    result = gate.available(gate.invoke(check, root, packet), name)
    if "graph" in check:
        need(result == model["expected"], "State trace mismatch: " + name)
        return gate.metrics(model)
    gate.counts(result, name)
    return result


def baseline(root, a):
    need(not a.name, "One baseline serves all targets. Leave out the name")
    need(not flow.active(root), "The open task compares with its own first E1. Use target plan")
    files = ws.inventory(root)
    cfg = ws.config(root)
    ws.composition(root, files, cfg)
    need("targets" in cfg, "Review the delivery targets first")
    data = preflight.snapshot(root, cfg, files)
    key = digest(["target-baseline", data["digest"]])
    result = dict(status="preview", candidate=key, targets=sorted(cfg["targets"]),
                  files=len(files), admission=False)
    if a.trust:
        need(a.trust == key and ws.inventory(root) == files, "Review the exact baseline first")
        ws.save(root, preflight.TARGET_BASE, data)
        result["status"] = "baseline"
    return result


def command(root, a):
    if a.action == "baseline":
        return baseline(root, a)
    scope, cfg = plan(root, a.name)
    need(a.action == "check" or not a.trust, "Use --trust only for target check")
    if a.action == "plan":
        return dict(scope, status="preview")
    need(not scope["missing"], "Resolve gaps in target plan: " + "; ".join(scope["missing"][:5])
         + (" and more" if len(scope["missing"]) > 5 else ""))
    path = receipt(a.name)
    key = scope["candidate"]
    artifacts = {k: scope["manifest"][k] for k in scope["contract"]["artifacts"]}
    adapters = {c["id"]: c for c in cfg["checks"] + cfg["models"] + cfg["preflight"]["adapters"]}
    worker.ensure_clear(root)
    execution.qualify(root, cfg)
    if a.action == "verify":
        need(ws.safe(root, path).exists(), "No result for this target. Run target check " + a.name)
        saved = ws.read(root, path)
        row = saved["record"]
        need(saved["digest"] != digest(row) or row["status"] == "passed",
             "The last target check did not pass. Repeat target check " + a.name)
        need(saved["digest"] != digest(row) or row["candidate"] != key or row["epoch"] == epoch(root, scope["selected"]),
             "A check of this target failed or was interrupted in a later run. Repeat target check " + a.name)
        need(saved["digest"] == digest(row) and row["candidate"] == key and row["artifacts"] == artifacts
             and row["status"] == "passed" and row["target"] == a.name
             and set(row["passed"]) == set(scope["selected"])
             and not (row["failed"] or row["blocked"] or row["not_run"])
             and row["excluded"] == scope["excluded"],
             "Incomplete or stale target evidence. Something changed after the check. Review target plan and repeat it")
        for name, result in row["passed"].items():
            if "graph" in adapters[name]:
                need(result == gate.metrics(models.generate(adapters[name]["graph"])), "Stale model evidence")
            else:
                gate.counts(result, name)
        return dict(row, status="target-verified", admission=False)
    need(a.trust == key, "Review target plan and supply its full candidate")
    row = dict(target=a.name, candidate=key, artifacts=artifacts, run=secrets.token_hex(16), admission=False,
               epoch=epoch(root, scope["selected"], create=True),
               status="incomplete", passed={}, blocked=[], failed=[],
               not_run=list(scope["selected"]), excluded=scope["excluded"])

    def save():
        ws.save(root, path, dict(record=row, digest=digest(row)))

    def same(moment):
        if plan(root, a.name)[0] != scope:
            raise ValueError("Target changed " + moment + ws.written(root, since))

    save()
    since = time.time()
    with parallel.activity(root):
        for name in scope["selected"]:
            try:
                with resources.slots(root, cfg, [name]):
                    same("before check")
                    with gate.observing(root, cfg, name):
                        result = invoke(root, adapters[name], scope)
                        same("during check")
            except worker.Pending:
                raise
            except gate.EnvironmentBlocked as exc:
                row["blocked"].append(name)
                why = scope["relevance"]["reasons"][name]
                foreign = all(reason.startswith("fallback/") for reason in why)
                row.update(status="blocked", error=str(exc) + (
                    ". The target's own map does not select this check. It was added by %s, see relevance in target plan"
                    % why[0] if foreign else ""))
            except ValueError as exc:
                row["failed"].append(name)
                row.update(status="failed", error=str(exc))
            else:
                row["passed"][name] = result
            row["not_run"].remove(name)
            save()
            if row["failed"] or row["blocked"]:
                return row
        execution.qualify(root, cfg)
        same("during checks")
        row["status"] = "passed"
        save()
        return row
