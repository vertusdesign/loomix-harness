"""Project-owned early checks. No partial result is admission evidence."""

from fnmatch import fnmatchcase
import re

import workspace as ws
from workspace import CACHE, need, safe, digest

BASE = CACHE + "preflight-base.json"


def strings(values):
    return type(values) is list and all(type(s) is str and s.strip() for s in values)


def validate(cfg, ids, files):
    spec = cfg.get("preflight")
    if "preflight" not in cfg:
        return
    need(isinstance(spec, dict) and set(spec) == {"always", "required", "adapters", "areas"}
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


def required(root, cfg):
    for name in cfg.get("preflight", {}).get("required", []):
        need(not name.casefold().startswith(".loom/local/") and safe(root, name).is_file(),
             "Missing required project input")


def select(spec, changed, fallback):
    if not spec or not changed:
        return fallback, "no-map" if not spec else "no-baseline-or-change"
    affected = set()
    for name in changed:
        found = {a["id"] for a in spec["areas"]
                 if any(fnmatchcase(name, pattern) for pattern in a["paths"])}
        if not found or name.startswith(".loom/"):
            return fallback, "unmapped-input"
        affected.update(found)
    # An edit can invalidate both a dependency and all its other consumers.
    while True:
        previous = len(affected)
        for area in spec["areas"]:
            group = {area["id"], *area["depends"]}
            if affected & group:
                affected.update(group)
        if len(affected) == previous:
            break
    tests = set(spec["always"])
    for area in spec["areas"]:
        if area["id"] in affected:
            tests.update(area["tests"])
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
    need(selected and selected <= all_ids, "Incomplete preflight selection")
    summary = dict(candidate=p["candidate"], selection=reason, selected=sorted(selected),
                   missing=p["missing"], admission=False)
    if not a.trust:
        return dict(summary, status="preview")
    result = run(root, p, cfg, a.trust, False, selected=selected, reason=a.reason)
    return dict(summary, **result)
