"""Check a decision and the local Python import graph without importing the product."""

import ast
import hashlib
import keyword
import re
import warnings

from intake import Inventory, _parts, read_local
from workspace import IGNORE, digest, need, parse, printable, safe

_BAD = "Check the architecture contract"
_MAX_MODULES = 2048


def register(sub):
    p = sub.add_parser("architecture", allow_abbrev=False,
                       help="Check Python boundaries, cycles and required dependencies")
    p.add_argument("--input", required=True, help="Project-relative decision and rules JSON")


def _id(value):
    return isinstance(value, str) and re.fullmatch("[a-z][a-z0-9-]{0,63}", value)


def _module(value):
    return (isinstance(value, str) and 0 < len(value) <= 192 and
            all(re.fullmatch("[a-zA-Z_][a-zA-Z_0-9]*", part) and not keyword.iskeyword(part)
                for part in value.split(".")))


def _unique(items, valid):
    return isinstance(items, list) and all(map(valid, items)) and len(items) == len(set(items))


def _decision(row):
    def text(value):
        return (isinstance(value, str) and value.strip() == value and 0 < len(value) <= 1024
                and printable(value))

    fields = {"domain", "rationale", "consequences", "rollback", "verify"}
    need(isinstance(row, dict) and row.keys() == fields | {"id", "constraints", "options", "chosen"}
         and _id(row["id"]) and all(text(row[field]) for field in fields)
         and _unique(row["constraints"], text) and 1 <= len(row["constraints"]) <= 32
         and isinstance(row["options"], dict) and 2 <= len(row["options"]) <= 16
         and all(_id(k) and text(v) for k, v in row["options"].items())
         and _id(row["chosen"]) and row["chosen"] in row["options"], _BAD)


def _rules(data):
    need(isinstance(data, dict) and set(data) == {"schema", "decision", "source", "layers", "requires"}
         and type(data["schema"]) is int and data["schema"] == 1
         and isinstance(data["layers"], dict) and 1 <= len(data["layers"]) <= 128, _BAD)
    _decision(data["decision"])
    layers, owners = data["layers"], {}
    for key, row in layers.items():
        need(_id(key) and isinstance(row, dict) and set(row) == {"modules", "allows", "external"}
             and _unique(row["modules"], _module) and row["modules"]
             and _unique(row["allows"], _id) and set(row["allows"]) <= layers.keys() - {key}
             and _unique(row["external"], lambda k: _module(k) and "." not in k), _BAD)
        for module in row["modules"]:
            need(module not in owners, "Give each module one layer")
            owners[module] = key
    local = {name.split(".")[0] for name in owners}
    need(len(owners) <= _MAX_MODULES and len(set(map(str.casefold, owners))) == len(owners)
         and not any(local.intersection(row["external"]) for row in layers.values()), _BAD)
    need(isinstance(data["requires"], list), _BAD)
    required = set()
    for edge in data["requires"]:
        need(isinstance(edge, list) and len(edge) == 2 and all(map(_module, edge)), _BAD)
        src, dest = edge
        need(src in owners and src != dest and (src, dest) not in required, _BAD)
        layer = layers[owners[src]]
        if dest in owners:
            need(owners[dest] == owners[src] or owners[dest] in layer["allows"], _BAD)
        else:
            need(dest in layer["external"], _BAD)
        required.add((src, dest))
    return owners, required


def _visible(name):
    return isinstance(name, str) and all(not part.startswith(".") and part.lower() not in IGNORE
                                         for part in _parts(name))


def _sources(root, source):
    """Inventory the declared import root independently of the approved module list."""
    need(source == "." or _visible(source), "Select a visible Python import root")
    folder = root if source == "." else safe(root, source)
    if not folder.exists():
        return {}, set()
    need(folder.is_dir(), "Expected an import directory")
    files, initializers = {}, set()
    limits = Inventory()

    def walk(parent):
        for entry in parent.iterdir():
            if entry.name.startswith(".") or entry.name.lower() in IGNORE:
                continue
            rel = entry.relative_to(folder).as_posix()
            item = safe(folder, rel)
            directory = item.is_dir()
            python = entry.suffix.lower() == ".py"
            limits.add(rel, directory, item.stat().st_size if python else 0)
            if directory:
                walk(item)
            elif python:
                parts = rel[:-3].split("/")
                package = parts[-1] == "__init__"
                if package:
                    parts.pop()
                module = ".".join(parts)
                need(_module(module) and len(module.split(".")) == len(parts)
                     and module not in files and len(files) < _MAX_MODULES,
                     "Check duplicate or unsupported Python modules")
                if package:
                    initializers.add(module)
                files[module] = entry.relative_to(root).as_posix()

    walk(folder)
    for module in files:
        for parent in _parents(module):
            need(parent not in files or parent in initializers, "Module shadows a package")
    return files, initializers


def _parents(name):
    while "." in name:
        name = name.rsplit(".", 1)[0]
        yield name


def _imports(tree, src, packages, local):
    """Yield (target, problem). A symbol in 'from x import y' normally depends on x."""
    package = src if src in packages else src.rpartition(".")[0]
    ancestors = package.split(".") if package else []
    dynamic = {"__import__", "import_module", "exec", "eval"}
    calls = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name, None
        elif isinstance(node, ast.ImportFrom):
            if node.module == "__future__" and not node.level:
                continue
            base = node.module or ""
            if node.level:
                if node.level > len(ancestors):
                    yield None, "relative-outside-root"
                    continue
                prefix = ".".join(ancestors[:len(ancestors) + 1 - node.level])
                base = prefix + "." + base if base else prefix
            for alias in node.names:
                if alias.name == "*":
                    yield None, "wildcard"
                if base in ("importlib", "builtins") and alias.name in dynamic and alias.asname:
                    dynamic.add(alias.asname)
                child = base + "." + alias.name
                yield child if child in local else base, None
        elif isinstance(node, ast.Call):
            calls.add(getattr(node.func, "id", getattr(node.func, "attr", None)))
    if calls & dynamic:
        yield None, "dynamic"


def _cycle(graph):
    """Return one closed, ordered witness even when the cycle is disconnected."""
    done = set()
    for start in sorted(graph):
        if start in done:
            continue
        path = {start: 0}
        stack = [iter(sorted(graph[start]))]
        while stack:
            child = next(stack[-1], None)
            if child is None:
                done.add(path.popitem()[0])
                stack.pop()
            elif child in path:
                return list(path)[path[child]:] + [child]
            elif child not in done:
                path[child] = len(path)
                stack.append(iter(sorted(graph[child])))
    return []


def _parse_source(content):
    # Decode UTF-8 ourselves. A project cannot instruct the interpreter to load a codec.
    text = content.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    for line in text.split("\n", 2)[:2]:
        coding = re.match(r"^[ \t\f]*#.*?coding[:=][ \t]*([-\w.]+)", line)
        if coding:
            need(coding[1].lower() in ("utf8", "utf-8", "utf_8"), "Expected UTF-8")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return ast.parse(text)


def check(root, name):
    """Only emit stable identifiers and counts. Do not echo prose or parser diagnostics."""
    need((name == ".loom/architecture.json" or _visible(name)) and name.endswith(".json"), _BAD)
    content = read_local(root, name, 512 * 1024)
    try:
        data = parse(content.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        raise ValueError(_BAD) from None
    owners, required = _rules(data)
    files, packages = _sources(root, data["source"])
    layers = data["layers"]
    local = set(files) | owners.keys()
    prefixes = {key.split(".")[0] for key in local}
    problems, hashes = set(), {}
    graph = {key: set() for key in owners}
    boundaries = {key: set() for key in layers}
    observed = set()
    imports = 0
    for key in owners.keys() - files.keys():
        problems.add(("missing-module", key, ""))
    for src, path in sorted(files.items()):
        raw = read_local(root, path, 512 * 1024)
        hashes[path] = hashlib.sha256(raw).hexdigest()
        if src not in owners:
            problems.add(("unassigned-module", src, ""))
            continue
        try:
            tree = _parse_source(raw)
        except (SyntaxError, ValueError, RecursionError, OverflowError):
            problems.add(("unparsed", src, ""))
            continue
        layer = owners[src]
        rules = layers[layer]
        for dest, issue in _imports(tree, src, packages, local):
            imports += 1
            need(imports <= 65536, "Too many imports in the declared Python root")
            if issue or not _module(dest):
                problems.add((issue or "unsupported-import", src, ""))
                continue
            top = dest.split(".")[0]
            if top not in prefixes:
                observed.add((src, top))
                if top not in rules["external"]:
                    problems.add(("external", src, top))
                continue
            # Loading a different package also runs its initializers, even for a leaf import.
            implicit = (p for p in _parents(dest)
                        if p in packages and p != src and not src.startswith(p + "."))
            for target in [dest, *implicit]:
                if target not in owners or target not in files:
                    problems.add(("unresolved", src, target))
                    continue
                observed.add((src, target))
                graph[src].add(target)
                other = owners[target]
                if layer != other:
                    boundaries[layer].add(other)
                    if other not in rules["allows"]:
                        problems.add(("boundary", src, target))
    for src, dest in required - observed:
        problems.add(("missing-edge", src, dest))
    for label, links in (("module-cycle", graph), ("layer-cycle", boundaries)):
        cycle = _cycle(links)
        if cycle:
            sample = cycle if len(cycle) <= 32 else [*cycle[:31], "...", cycle[-1]]
            problems.add((label, cycle[0], " -> ".join(sample)))
    issues = [dict(code=kind, source=src, target=dest) for kind, src, dest in sorted(problems)[:100]]
    return dict(attention=bool(problems), decision=data["decision"]["id"],
                digest=digest([hashlib.sha256(content).hexdigest(), hashes, sorted(observed)]),
                counts=dict(modules=len(files), layers=len(layers), dependencies=len(observed),
                            required=len(required), issues=len(problems)), issues=issues,
                scope="Static Python imports in the declared source root. Verify runtime behavior separately.")


def command(root, a):
    return check(root, a.input)
