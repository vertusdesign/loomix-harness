"""Infer test ownership from the live inventory. Reviewed project commands retain control."""
import ast
from pathlib import PurePosixPath as Path
import re
from copy import deepcopy

import component_map as graph
import workspace as ws

ADAPTER = ["{python}", "-I", "-B", "{loom}/scripts/adapter.py"]
SHOWN = 12
# Names that announce tests.
CASES = re.compile(r"(?:^|_)tests?(?:_|$)|Tests?(?=[A-Z_]|$)|Cases?(?=[A-Z_]|$)|(?:Checks|Suite)$")
SUITES = re.compile(r"(?:Tests?|Checks|Suite)$")
MAKERS = {"namedtuple", "TypeVar", "NewType"}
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
    reasons = sorted(set(reasons))
    if len(reasons) > SHOWN:  # A large project would repeat hundreds of lines in every plan.
        reasons[SHOWN:] = ["%d more. See graph.issues in loomix components" % (len(reasons) - SHOWN)]
    return dict(uncertainty=reasons,
                ask="Which boundary or observable result should govern this change?",
                options=["Confirm the affected consumer and a control for it",
                         "Keep the existing broader evidence for this decision",
                         "Separate independent deliverables and review their contracts"],
                recommendation="Trace the unresolved input and compare a dependent and an independent "
                               "example first. Keep required checks until the boundary is demonstrated.")


def idle(tree, own):
    """A helper such as tests/test_data.py that certainly holds no test needs no runner.

    Only definitions, imports and plain values qualify. Anything that runs, decorates a test class or can bring a
    test class along counts as a possible test. own tells whether a module or name belongs to the project and
    something behind this file uses unittest."""
    def root(node):
        while isinstance(node, ast.Attribute):
            node = node.value
        return getattr(node, "id", "")

    brought = {item.asname or item.name.split(".")[0]: getattr(node, "module", None) or item.name
               for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom)) for item in node.names}

    def value(target, content, cased):
        if not isinstance(target, ast.Name):
            return isinstance(target, ast.Tuple) and all(value(item, None, cased) for item in target.elts)
        if target.id.startswith(("test", "runTest", "load_tests")) or CASES.search(target.id):
            return False
        # Parser = build(...) can create a class, and so can a call inside a test class.
        made = isinstance(content, (ast.Call, ast.Name, ast.Attribute)) and root(getattr(content, "func", content)) not in MAKERS
        return not made or not (cased or re.match(r"[A-Z]+[a-z]", target.id))

    def helper(body, cased=False):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name.startswith(("test", "load_tests", "runTest")):
                    return False
            elif isinstance(node, ast.ClassDef):
                bases = [getattr(base, "attr", getattr(base, "id", "")) for base in node.bases]
                case = any(name.endswith("TestCase") for name in bases)
                if (any(not name or SUITES.search(name) or root(base) in brought and own(brought[root(base)])
                        for name, base in zip(bases, node.bases))
                        or case and (node.decorator_list or node.keywords
                                     or not any(isinstance(item, ast.FunctionDef) for item in node.body))
                        or not helper(node.body, case)):
                    return False
            elif isinstance(node, ast.ImportFrom):
                mine = own("." * node.level + (node.module or ""))
                if any(item.name == "*" or item.name == "load_tests" or (item.name[:1].isupper() and not item.name.isupper()
                       if mine else SUITES.search(item.name)) for item in node.names):
                    return False
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                if not all(value(target, node.value, cased) for target in getattr(node, "targets", [getattr(node, "target", None)])):
                    return False
            elif isinstance(node, ast.Try):
                if not all(helper(part, cased) for part in (node.body, node.orelse, node.finalbody,
                                                            *(item.body for item in node.handlers))):
                    return False
            elif isinstance(node, ast.If):
                if not (helper(node.body, cased) and helper(node.orelse, cased)):
                    return False
            elif not (isinstance(node, (ast.Import, ast.Pass)) or isinstance(node, ast.Expr)
                      and isinstance(node.value, ast.Constant)):
                return False
        return True

    return helper(tree.body)


def place(tree, names, start):
    """Where Python has to start: the tests folder as usual, or outside the package if the file needs that."""
    top = start
    while str(top / "__init__.py") in names and top.name.isidentifier() and top.name not in ("test", "tests"):
        top = top.parent
    outer = top
    while str(outer / "__init__.py") in names and outer.name.isidentifier():
        outer = outer.parent
    if outer == top or tree is None:
        return top
    depth = len(start.relative_to(top).parts)

    def there(base, parts):
        path = str(base.joinpath(*parts))
        return path + ".py" in names or path + "/__init__.py" in names

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level > depth:
            return outer
        for name in ([node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level else
                     [item.name for item in node.names] if isinstance(node, ast.Import) else []):
            parts = name.split(".")
            # tests/shop must not hide the product package shop.
            if there(top, parts[:1]) and not there(top, parts) and any(there(base, parts) for base in (outer, Path("."), Path("src"))):
                return outer
    return top


def proofs(cfg, check):
    """A task keeps its words when test files come or go. In it unit means the whole default suite."""
    return cfg.get("components", {}).get("names", {}).get(check, [check])


def identifier(path):
    """Show which file a check runs. The digest keeps files with the same name apart."""
    slug = re.sub(r"[^a-z0-9_]+", "-", Path(path).name.split(".")[0].lower()).strip("-")[:40]
    return "unit-" + (slug + "-" if slug else "") + ws.digest(path)[:8]


def automatic(root, names, data):
    """Give each independently discoverable suite its own trusted runner."""
    units, gaps = {}, []
    local = {part for path in names if path.endswith(".py") for part in Path(path).with_suffix("").parts}
    testing = {}

    def tested(path):
        """Does this source or anything that it reads use unittest?"""
        for item in graph.inputs(data["edges"], [path]):
            if item != path and item.endswith(".py"):
                if item not in testing:
                    testing[item] = b"TestCase" in ws.safe(root, item).read_bytes()
                if testing[item]:
                    return True
        return False

    # Python also runs a test that stands in the __init__.py of a package of tests.
    gaps += [path for path in sorted(names) if Path(path).name == "__init__.py" and {"test", "tests"} & set(Path(path).parts)
             and re.search(rb"(?m)^\s*(?:async\s+)?def\s+(?:test|load_tests\b)", ws.safe(root, path).read_bytes())]
    for path in data["tests"]:
        name = Path(path)
        if name.suffix == ".py":
            try:
                tree = graph.parse(ws.safe(root, path).read_bytes())
            except SyntaxError:
                tree = None  # Its own check shows the mistake while somebody edits the file.
            except (ValueError, RecursionError):
                gaps.append(path)
                continue
            if name.stem.isidentifier() and not path.startswith("-") and (tree is None or ws._unittest(root, path)):
                units[path] = ("python", ["unittest", "--start", str(name.parent), "--top",
                                          str(place(tree, names, name.parent)), "--pattern", name.name])
            elif tree is None or not idle(tree, lambda module: (
                    module.startswith(".") or module.split(".")[0] in local) and tested(path)):
                gaps.append(path)
        elif name.suffix in (".js", ".mjs", ".cjs") and not path.startswith("-"):
            with ws.safe(root, path).open("rb") as handle:
                raw = handle.read(graph.LIMIT)
            if re.fullmatch(r"[\w./-]+", path) and re.search(
                    rb"""(?:from\s*|require\(\s*|import\s*)['"]node:test['"]""", raw):
                units[path] = ("node", ["node-test", path])
            # A file such as test/helpers.js only shares a folder with tests.
            elif re.search(r"\.(?:test|spec)\.", name.name) or re.search(rb"\b(?:describe|it|test|suite)\b", raw):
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
        key = "unit" if len(units) == 1 and language == "python" else identifier(path)
        sources = graph.inputs(data["edges"], [path])
        if any(set(n) & set("*?[]") for n in sources):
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
    # Somebody can track a file below node_modules. A setting must not name it.
    required = [n for n in required if not any(part.lower() in ws.IGNORE for part in Path(n).parts)]
    early = dict(selection="impact", required=required, always=always, areas=areas,
                 tiers={a["id"]: "module" for a in areas}, adapters=[])
    # Nobody else reads these test files, so an edit of one concerns its own check only.
    read = {item for inputs in data["edges"].values() for item in inputs}
    ids = [c["id"] for c in checks]
    names = {identifier(path): ids for path in units} if ids == ["unit"] else {"unit": ids}
    helpers = sorted(set(data["tests"]) - units.keys() - set(gaps))
    policy = dict(settings, topology=data["fingerprint"], helpers=helpers, unsupported=sorted(gaps), leaves=sorted(units.keys() - read),
                  names=names)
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
    reasons.extend("review the runner for " + p + " (only unittest and node:test files get a check of their own)"
                   for p in unsupported)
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
    suites = {}
    for path in data["tests"]:
        suites.setdefault(Path(path).name, []).append(path)
    for check in cfg.get("checks", []):
        args = check.get("argv", [])
        if not isinstance(args, list) or not all(isinstance(v, str) for v in args):
            continue
        referenced = {s for s in args if s in files}
        if args[:5] == ADAPTER + ["unittest"] and "--pattern" in args:
            if "--start" in args and args.index("--start") + 1 < len(args):
                start = Path(args[args.index("--start") + 1])
                referenced.update(n for n in suites.get(args[-1], ()) if start == Path(n).parent
                                  or "--top" not in args and start in Path(n).parents)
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
    if settings.get("helpers"):  # A reviewer sees here when a test file lost its tests.
        rows = settings["helpers"]
        summary["without_tests"] = rows[:SHOWN] + (["%d more" % (len(rows) - SHOWN)] if len(rows) > SHOWN else [])
    if detail:
        if changed:  # All edges of a large project would bury the answer. Without --changed they are listed.
            near = routes.keys() | set(graph.inputs(data["edges"], active))
            data = dict(data, edges={k: v for k, v in data["edges"].items() if k in routes},
                        issues={k: v for k, v in data["issues"].items() if k in near},
                        components={k: v for k, v in data["components"].items() if near.intersection(v["files"])})
            plans = {k: v for k, v in plans.items() if routes.keys() & set(v["inputs"])}
        summary.update(graph=data, routes=routes, commands=plans,
                       mutations=cfg.get("final_scope", {}).get("mutations", {}))
    return summary


def command(root, args):
    files = ws.inventory(root, False)
    cfg = ws.config(root, files) if ws.CONFIG in files else {}
    return describe(root, cfg, files, [ws.named(root, name) for name in args.changed], detail=True)
