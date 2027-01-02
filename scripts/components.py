"""Infer test ownership from the live inventory. Reviewed project commands retain control."""
from pathlib import PurePosixPath as Path
import re
from copy import deepcopy

import component_map as graph
import workspace as ws

ADAPTER = ["{python}", "-I", "-B", "{loom}/scripts/adapter.py"]
STANDARD = dict(id="unit", covers=["python", "regression"],
                argv=ADAPTER + ["unittest", "--start", "tests"])


def register(sub):
    cmd = sub.add_parser("components", allow_abbrev=False,
                         help="Inspect static dependencies and test boundaries without running project code")
    cmd.add_argument("--changed", action="append", default=[], metavar="FILE")


class Effective(dict):
    """Share a graph within one inventory read and distinguish derived values from edits."""

    def __init__(self, original, root, files):
        super().__init__(original)
        self.original = deepcopy(original)
        self.inventory = files
        self.graph = model(root, files)
        self.derived = {}

    def derive(self, **fields):
        self.derived.update(deepcopy(fields))
        self.update(fields)
        return self

    def project(self):
        # Round-trip explicit edits without freezing today's inferred graph into policy.
        result = dict(self)
        for key, value in self.derived.items():
            if key in result and result[key] == value:
                if key in self.original:
                    result[key] = self.original[key]
                else:
                    del result[key]
        return result


def model(root, files, cfg=None):
    if isinstance(cfg, Effective) and cfg.inventory is files:
        return cfg.graph
    names = ws.project_names(files)

    def load(name):
        path = ws.safe(root, name)
        with path.open("rb") as handle:
            body = handle.read(graph.LIMIT + 1)
        if files[name] and len(body) <= graph.LIMIT:
            import hashlib
            ws.need(hashlib.sha256(body).hexdigest() == files[name][0], "Component changed during discovery")
        return body

    return graph.analyze(names, load)


def question(reasons):
    if not reasons:
        return None
    return dict(uncertainty=sorted(set(reasons)),
                ask="Which boundary or observable result should govern this change?",
                options=["Confirm the affected consumer and a control for it",
                         "Keep the existing broader evidence for this decision",
                         "Separate independent deliverables and review their contracts"],
                recommendation="Trace the unresolved input and compare a dependent and an independent "
                               "example first. Keep required checks until the boundary is demonstrated.")


def automatic(root, names, data):
    """Give each independently discoverable suite its own trusted runner."""
    units, gaps = {}, []
    for path in data["tests"]:
        name = Path(path)
        if (name.suffix == ".py" and name.name.startswith("test")
                and ("tests" in name.parts[:-1] or name.parent == Path("."))):
            start = name.parent
            while start != Path(".") and start.name != "tests" and str(start / "__init__.py") in names:
                start = start.parent
            if (not re.fullmatch(r"test\w*\.py", name.name) or not ws._unittest(root, path)
                    or str(name.parent).startswith("-") or any(
                        other != path and Path(other).name == name.name and start in Path(other).parents
                        for other in names)):
                gaps.append(path)
                continue
            units[path] = ("python", ["unittest", "--start", str(start), "--pattern", name.name])
        elif re.fullmatch(r"[\w./-]+\.(?:test|spec)\.[mc]?js", path) and not path.startswith("-"):
            with ws.safe(root, path).open("rb") as handle:
                raw = handle.read(graph.LIMIT)
            if re.search(rb"""(?:from\s*|require\(\s*|import\s*)['"]node:test['"]""", raw):
                units[path] = ("node", ["node-test", path])
            else:
                gaps.append(path)
        else:
            gaps.append(path)
    return units, gaps


def configure(root, cfg, files=None):
    """Derive the executable view in memory. Never rewrite a user's policy on inspection."""
    settings = cfg["components"]
    ws.need(type(settings) is dict and ((
            set(settings) == {"mode", "sources"} and settings["mode"] == "native"
            and type(settings["sources"]) is list and settings["sources"]
            and all(type(p) is str and p for p in settings["sources"]) and "preflight" in cfg
            and "final_scope" not in cfg) or
            (set(settings) == {"mode", "defaults"} and settings["mode"] == "auto"
             and isinstance(settings["defaults"], str))), "Invalid component policy")
    if settings["mode"] == "native":
        return cfg if files is None else Effective(cfg, root, files)
    if (cfg["checks"] not in ([], [STANDARD]) or ws.digest(cfg["checks"]) != settings["defaults"]
            or cfg["models"] or cfg["artifacts"] or cfg.get("execution", {}).get("hosted") or
            set(cfg) & {"preflight", "admission", "final_scope", "reports", "targets", "lite", "completion", "check_inputs", "resources", "delivery", "engineering"}):
        return cfg
    if files is None:
        files = ws.inventory(root, False)
    cfg = Effective(cfg, root, files)
    data = cfg.graph
    names = set(ws.project_names(files))
    units, gaps = automatic(root, names, data)
    gaps += data["mutation_tools"] + [p for p in data["issues"] if Path(p).name == "package.json"]
    if not units:
        return cfg.derive(components=dict(settings, unsupported=sorted(gaps))) if gaps else cfg
    always, areas, checks = [], [], []
    for path, (language, args) in units.items():
        key = "unit-" + ws.digest(path)[:16]
        if len(units) == 1 and language == "python":
            key = "unit"
        sources = graph.inputs(data["edges"], [path])
        if any(set(n) & set("*?[]") for n in sources) or path.startswith("."):
            gaps.append(path)
            continue
        checks.append(dict(id=key, argv=ADAPTER + args, covers=[language, "regression"]))
        areas.append(dict(id=key, paths=sources, depends=[], tests=[key]))
        if set(sources) & set(data["issues"]) or len(sources) == 1:
            always.append(key)
    if not areas:
        return cfg.derive(components=dict(settings, unsupported=sorted(gaps)))
    required = sorted(n for n in names if Path(n).name in graph.MANIFESTS or
                      Path(n).name in {"conftest.py", "__init__.py", "package-lock.json"})
    early = dict(selection="impact", required=required, always=always, areas=areas,
                 tiers={a["id"]: "module" for a in areas}, adapters=[])
    policy = dict(settings, topology=data["fingerprint"], unsupported=sorted(gaps))
    cfg.derive(components=policy, preflight=early, checks=checks)
    candidates = [c["id"] for c in checks if c["id"] not in always]
    if candidates and len(checks) > 1 and not gaps:
        cfg.derive(admission={}, final_scope=dict(selectable=candidates, mutations={}, controls=[".loom/*"]))
    return cfg


def describe(root, cfg, files, changed=(), *, detail=False):
    data = model(root, files, cfg)
    changed = sorted(set(changed))
    routes = graph.walk(data["edges"], changed)
    active = sorted(set(data["tests"]) & routes.keys())
    reasons = []
    if changed:
        reasons.extend("removed or unknown input " + p for p in changed if p not in files)
        unresolved = sorted(set(changed) - set(graph.inputs(data["edges"], active)))
        if unresolved:
            reasons.append("no proven test consumer for " + ", ".join(unresolved[:4]))
    test_inputs = set(graph.inputs(data["edges"], data["tests"]))
    for name, why in data["issues"].items():
        if not changed or name in routes or name in test_inputs:
            reasons.append(name + " (" + ", ".join(why) + ")")
    settings = cfg.get("components", {})
    unsupported = settings.get("unsupported", [])
    reasons.extend("review the runner for " + p for p in unsupported)
    if data["mutation_tools"] and not (cfg.get("reports") or cfg.get("final_scope", {}).get("mutations")):
        reasons.append("confirm mutation targets and detector commands")
    if data["tests"] and not cfg.get("checks"):
        reasons.append("no verified test adapter")
    if settings.get("mode") == "native":
        reasons.extend("missing production reader " + p for p in settings["sources"] if p not in files)
        observed = graph.observed(data["edges"], changed, settings["sources"])
        unknown = {n for path in observed.values() for n in path[1:-1]} - set(settings["sources"])
        reasons.extend("confirm intermediate reader " + p for p in sorted(unknown))
    if cfg.get("reports") or settings.get("mode") == "native":
        # A native reader validates reports. It has no authority to split the producer.
        mode = "native"
    else:
        mode = "automatic" if "topology" in settings else "project"
    plans = {}
    for check in cfg.get("checks", []):
        args = check.get("argv", [])
        if not isinstance(args, list) or not all(isinstance(v, str) for v in args):
            continue
        referenced = {s for s in args if s in files}
        if args[:5] == ADAPTER + ["unittest"] and "--pattern" in args:
            if "--start" in args and args.index("--start") + 1 < len(args):
                start = Path(args[args.index("--start") + 1])
                referenced.update(n for n in data["tests"] if start in Path(n).parents and Path(n).name == args[-1])
        entry = {n for program in referenced for n in data["entry_inputs"].get(program, [])}
        evidence = graph.inputs(data["edges"], referenced | entry)
        wrappers = {p: data["wrappers"][p] for p in evidence if p in data["wrappers"]}
        if wrappers and mode != "native":
            reasons.append("inspect operations inside " + check["id"])
        plans[check["id"]] = dict(inputs=evidence, wrappers=wrappers)
    summary = dict(mode=mode, fingerprint=data["fingerprint"], checks=sorted(plans),
                   components={k: dict(technologies=v["technologies"], files=len(v["files"]),
                                       depends=v["depends"]) for k, v in data["components"].items()},
                   affected_tests=active, question=question(reasons), admission=False)
    if detail:
        summary.update(graph=data, routes=routes, commands=plans,
                       mutations=cfg.get("final_scope", {}).get("mutations", {}))
    return summary


def command(root, args):
    files = ws.inventory(root, False)
    cfg = ws.config(root, files) if ws.CONFIG in files else {}
    return describe(root, cfg, files, args.changed, detail=True)
