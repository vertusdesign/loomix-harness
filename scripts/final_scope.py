"""Opt-in applicability for final adapters. No diagnostic results are promoted."""
from fnmatch import fnmatchcase

import posixpath

import components
import flow
import partitions
import preflight
import workspace as ws
from delivery import BUDGETS
from workspace import digest, need


def distinct(names):
    return preflight.strings(names) and names and len(names) == len(set(names))


def validate(cfg):
    spec = cfg["final_scope"]
    early = cfg.get("preflight", {})
    need("admission" in cfg and early.get("selection") == "impact"
         and not cfg["admission"].get("units") and "reports" not in cfg
         and type(spec) is dict and set(spec) == {"selectable", "mutations", "controls"}
         and distinct(spec["selectable"]) and distinct(spec["controls"])
         and type(spec["mutations"]) is dict,
         "Use reviewed impact areas, admission, controls and independent final adapters")
    checks = {c["id"]: set(c["covers"]) for c in cfg["checks"]}
    mapped = {n for a in early["areas"] for n in a["tests"]}
    optional = set(spec["selectable"])
    need(optional <= checks.keys() & mapped and not optional.intersection(early["always"])
         and not any(checks[n] & (partitions.FRESH - {"mutation"}) for n in optional),
         "Map selectable checks explicitly. Keep mandatory guards outside selectable")
    pairs = spec["mutations"]
    mutants = {n for n in checks if "mutation" in checks[n]}
    need(pairs.keys() == mutants
         and all(distinct(names) and set(names) <= checks.keys() - mutants for names in pairs.values()),
         "Pair all mutation checks with their detector checks")


def anchor(root, files, cfg):
    """Pin the last verified archive at first E1. Never move it during integration."""
    import check_inputs
    try:
        if flow.accepted(root, files, cfg, dict(inputs=check_inputs.measure(root, cfg)), local_scope=True):
            prior = ws.read(root, flow.ACCEPTED)["record"]
            return dict(context=prior["context"], candidate=prior["candidate"], seal=prior["seal"],
                        files=flow.scope(files))
    except (ValueError, OSError, TypeError, KeyError, AttributeError, RecursionError):
        pass
    return {}


def current(root, base, cfg):
    try:
        name = ws.CACHE + base["candidate"] + ".json"
        saved = ws.read(root, name)
        import gate
        gate.original(saved, "qualified")
        gate.verify_reports(root, cfg, saved["record"])
        return (saved["status"] == "sealed" and saved["seal"] == base["seal"]
                and saved["record"]["candidate"] == base["candidate"]
                and saved["record"]["execution"]["final_scope"]["context"] == base["context"]
                and saved["record"]["execution"]["final_scope"]["source"] == digest(base["files"]))
    except (ValueError, OSError, TypeError, KeyError, AttributeError, RecursionError):
        return False


def select(p, cfg, changed):
    spec, early = cfg["final_scope"], cfg["preflight"]
    graph = preflight.impact(early, changed)
    info = dict(changed=sorted(changed), impact=graph)
    areas = graph["inputs"]
    tiers = early.get("tiers", {})
    if not changed or graph["unmapped"] or not areas:
        return "unknown-input-or-empty-diff", info
    final = set(p["checks"]) | set(p.get("models", []))
    if any(a["id"] in areas and not final.intersection(a["tests"]) for a in early["areas"]):
        return "no-final-owner", info
    if any(tiers.get(k) not in ("editorial", "visual", "module") for k in areas):
        return "unbounded-area", info
    protected = set(early["required"]) | set(cfg["admission"].get("required", [])) | set(cfg["artifacts"])
    leaves = set(cfg.get("components", {}).get("leaves", ()))
    commands = {posixpath.normpath(arg.split("=", 1)[-1].replace("\\", "/")).casefold()
                for c in cfg["checks"] + cfg["models"] + early["adapters"] for arg in c["argv"]}
    protected.update(n for n in changed if any(a == n.casefold() or a.endswith("/" + n.casefold())
                                              for a in commands))
    if protected & changed - leaves or any(partitions.SENSITIVE.search(n) or any(
            fnmatchcase(n, pattern) for pattern in spec["controls"]) for n in changed - leaves):
        return "control-change", info
    keep = set(p["checks"]) - set(spec["selectable"])
    keep.update(name for check in p["task"]["requirements"].values() for name in components.proofs(cfg, check))
    keep.update(row["equivalent"] for row in cfg.get("execution", {}).get("hosted", []) if "equivalent" in row)
    for area in early["areas"]:
        if area["id"] in areas:
            keep.update(area["tests"])
    pairs = cfg["final_scope"]["mutations"]
    while True:
        size = len(keep)
        for mutant, detectors in pairs.items():
            if mutant in keep or keep.intersection(detectors):
                keep.update([mutant, *detectors])
        if size == len(keep):
            break
    checks = [c for c in cfg["checks"] if c["id"] in keep]
    covered = {n for c in checks for n in c["covers"]}
    missing = set(p["obligations"]) - covered
    if missing and "topology" in cfg.get("components", {}):
        # The sealed context pins the stack and the complete derived input graph.
        # Only an entirely untouched runtime can stay on that baseline.
        excluded = {n for c in cfg["checks"] if c["id"] not in keep for n in c["covers"]}
        unchanged = missing & excluded & {"node", "python"}
        info["unchanged_profiles"] = sorted(unchanged)
        missing -= unchanged
    if not checks or missing:
        return "obligation", info
    if set(p["checks"]) <= keep:
        return "all-affected", info
    info.update(tier=max((tiers[k] for k in areas), key=list(BUDGETS).index),
                excluded=sorted(set(p["checks"]) - keep))
    return "mapped", info


def decide(root, p, files, cfg, context):
    if p["level"] in ("critical", "release"):
        return "critical-or-release", {}
    if "task" not in p:
        return "managed-baseline-required", {}
    task = ws.read(root, flow.TASK)
    if task["risks"] or task["two_pass"] or "relay" in task:
        return "task-risk-or-checkpoint", {}
    base = flow.book(root, task).get("scope_anchor")
    if not base or base.get("context") != context or not current(root, base, cfg):
        return "no-compatible-seal", {}
    before, now = base["files"], flow.scope(files)
    if before.keys() != now.keys():
        return "inventory-change", {}
    changed = {k for k in now if before[k] != now[k]}
    if any(now[k][1:] != before[k][1:] for k in changed):
        return "mode-change", {}
    if changed.intersection(r["source"] for r in task["requirements"]):
        return "contract-change", {}
    from escalation import assess
    risk = assess(task=task, changed=changed, profiles=p["profiles"], level=p["level"],
                  engineering=cfg.get("engineering", {}))
    if risk["risk"] == "critical":
        return "critical-impact", dict(signals=risk["reasons"], changed=sorted(changed))
    reason, info = select(p, cfg, changed)
    info["baseline"] = base["candidate"]
    return reason, info


def attach(root, p, files, cfg):
    controls = {k: v for k, v in files.items() if k.startswith(".loom/") and k != flow.TASK}
    context = digest([cfg, controls, p["level"], p["profiles"], p["obligations"], p["engine"],
                      ws.checkout(root), p["inputs"], partitions.runtime()])
    reason, info = decide(root, p, files, cfg, context)
    info.setdefault("tier", "critical")
    info.setdefault("excluded", [])
    p["checks"] = [n for n in p["checks"] if n not in info["excluded"]]
    pairs = cfg["final_scope"]["mutations"]
    info.update(context=context, source=digest(flow.scope(files)), mode="impact" if reason == "mapped" else "full", reason=reason,
                checks=p["checks"], models=p["models"], mutations={k: pairs[k] for k in pairs if k in p["checks"]})
    p["final_scope"] = info
    p["candidate"] = digest([p["candidate"], info])
