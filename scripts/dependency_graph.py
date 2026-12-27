"""Reviewed native dependencies. Analysis grants neither execution nor admission."""

import ast
from collections import defaultdict, deque
from hashlib import sha256
from pathlib import Path
import re
import stat

from workspace import checksum, digest, link, need, raw, safe


KINDS = frozenset("""
    file function class module interface test config library schema migration state requirement
    contract document resource template translation build package mutation operator invariant
    tool environment directory absence discovery policy shared
""".split())
ROLES = frozenset("""
    editorial user operations deployment requirement architecture security admission executable
    unclassified
""".split())
GOVERNED = {"agents.md", "agents.override.md", "claude.md", "claude.local.md", "gemini.md",
            "skill.md", "codeowners", ".gitattributes", ".gitmodules", ".gitignore"}
COLD = {"policy", "shared", "operator", "tool", "discovery"}
MUTATION = {"condition", "target", "operator", "detector", "invariant"}
SCOPE = r"[a-z][a-z0-9.-]{0,95}"
PERMISSION = re.compile(r"^<!-- loomix-deployment scope=(" + SCOPE + r") allowed=(true|false) -->(?=\r?$)", re.M)


def _text(value, limit=256):
    need(type(value) is str and 0 < len(value) <= limit and value.isprintable()
         and value.strip() == value, "Use bounded, printable dependency IDs and values")
    return value


def _items(values, limit=256):
    need(type(values) is list and len(values) <= 100_000
         and len({_text(v, limit) for v in values}) == len(values), "Use distinct graph entries")
    return values


def _fields(item, required, optional=""):
    names = set(required.split())
    need(type(item) is dict and names <= item.keys() <= names.union(optional.split()),
         "Check dependency graph fields")


def _hash(text):
    return sha256(text.encode("utf8")).hexdigest()


def _path(name):
    parts = _text(name).split("/")
    need(all(p and p not in {".", ".."} and not p.endswith((".", " "))
             and not set(p) & set(':\\*?"<>|')
             and not re.fullmatch(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?", p, re.I)
             for p in parts), "Use a direct project-relative input name")
    return parts


def path_input(root, name, kind="file"):
    """Capture a file, optional file or listing in an already isolated immutable snapshot."""
    leaf = _path(name)[-1]
    root = Path(root)
    need(kind in ("file", "absence", "directory") and root.is_absolute()
         and root.resolve(strict=True) == root and not link(root.lstat()) and root.is_dir(),
         "Check input kind and snapshot root")
    path = safe(root, name)
    need(path.parent.is_dir(), "Missing search directory")
    try:
        before = path.lstat()
    except FileNotFoundError:
        need(kind == "absence", "Missing required input")
        value = ["absent"]
    else:
        if kind == "directory":
            need(stat.S_ISDIR(before.st_mode), "Expected a directory listing")
            entries = []
            for child in path.iterdir():
                need(len(entries) < 10_000, "Listing too large")
                _path(child.name)
                info = child.lstat()
                need(not link(info) and (stat.S_ISDIR(info.st_mode) or
                     stat.S_ISREG(info.st_mode) and info.st_nlink == 1), "Unsafe directory entry")
                entries.append([child.name, info.st_mode])
            value = [before.st_mode, entries]
        else:
            need(stat.S_ISREG(before.st_mode), "Expected a regular file")
            value = [before.st_mode, checksum(path)]
        after = path.lstat()
        need(all(getattr(before, key) == getattr(after, key) for key in
                 ("st_dev", "st_ino", "st_size", "st_mode", "st_mtime_ns", "st_ctime_ns")),
             "Input changed during capture")
    row = dict(kind=kind, digest=digest([name, value]), depends=[])
    if leaf.casefold() in GOVERNED:
        row.update(kind="document", path=name, role="admission")
    return row


def deployment(path, text):
    """Split one explicitly approved boolean from a governed UTF-8 document."""
    _path(_text(path, 240))
    need(type(text) is str and "\0" not in text and text.casefold().count("loomix-deployment") == 1,
         "Check permission count")
    marker = PERMISSION.search(text)
    need(marker, "Use one canonical deployment declaration")
    base = dict(kind="document", path=path)
    return {
        path + "#permission": dict(base, role="deployment", scope=marker[1], depends=[], digest=_hash(marker[0])),
        path + "#rules": dict(base, role="admission", depends=[],
                             digest=_hash(text[:marker.start()] + "\0" + text[marker.end():])),
    }


def python_edges(source, modules):
    """Find extra dependencies without importing the code. Never certify isolation."""
    need(type(source) is str and len(source) <= 1_000_000 and type(modules) is dict,
         "Check Python source and module map")
    edges, warnings = set(), set()

    def include(name):
        if len(name) > 256 or name.count(".") > 32:
            warnings.add("oversized import")
            return
        if name not in modules:
            warnings.add("unresolved import")
        for i in range(1, name.count(".") + 2):
            prefix = ".".join(name.split(".")[:i])
            if prefix in modules:
                edges.add(_text(modules[prefix]))

    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return dict(static=[], unknown=["unparsed source"])
    dynamic = {"__import__", "import_module", "exec", "eval", "compile", "run_module", "run_path",
               "exec_module", "load_module", "getattr", "globals", "locals"}
    io = {"open", "read_text", "read_bytes", "listdir", "scandir", "iterdir", "glob", "rglob",
          "walk", "exists", "is_file", "is_dir", "stat", "getenv", "environ"}
    processes = {"subprocess", "multiprocessing", "system", "popen", "Popen", "fork", "spawn"}
    for item in ast.walk(tree):
        names = []
        if isinstance(item, ast.Import):
            for alias in item.names:
                include(alias.name)
                names.extend(alias.name.split("."))
        elif isinstance(item, ast.ImportFrom):
            if item.level or not item.module:
                warnings.add("relative import")
                continue
            include(item.module)
            names.extend(item.module.split("."))
            for alias in item.names:
                names.append(alias.name)
                if alias.name == "*":
                    warnings.add("wildcard import")
                child = item.module + "." + alias.name
                if child in modules:
                    include(child)
        elif isinstance(item, ast.Name):
            names.append(item.id)
        elif isinstance(item, ast.Attribute):
            names.append(item.attr)
        if dynamic.intersection(names):
            warnings.add("dynamic access")
        if io.intersection(names):
            warnings.add("implicit input")
        if processes.intersection(names):
            warnings.add("child process")
    return dict(static=sorted(edges), unknown=sorted(warnings))


def _validate(graph):
    _fields(graph, "schema nodes units", "full_on unknown")
    nodes, units = graph["nodes"], graph["units"]
    need(type(graph["schema"]) is int and graph["schema"] == 1
         and type(nodes) is dict and 0 < len(nodes) <= 10_000
         and type(units) is dict and 0 < len(units) <= 4096, "Check graph version and size")
    need(set(_items(graph.get("full_on", []))) <= KINDS.union("document:" + r for r in ROLES),
         "Unknown full-run policy")
    total = len(_items(graph.get("unknown", [])))
    for name, node in nodes.items():
        _text(name)
        _fields(node, "kind digest depends", "static observed history unknown role path scope")
        kind = _text(node["kind"])
        need(kind in KINDS and re.fullmatch("[0-9a-f]{64}", _text(node["digest"])),
             "Use a known input type and SHA-256 digest")
        if kind == "document":
            need(_text(node.get("role")) in ROLES and _path(node.get("path")), "Check document role")
            if "scope" in node:
                need(node["role"] == "deployment" and re.fullmatch(SCOPE, _text(node["scope"])),
                     "Invalid deployment scope")
        else:
            need(not node.keys() & {"path", "role", "scope"}, "Document fields require a document")
        total += len(_items(node.get("unknown", [])))
        for source in ("depends", "static", "observed", "history"):
            refs = _items(node.get(source, []))
            need(all(n in nodes for n in refs), "Missing dependency node")
            total += len(refs)
    for name, unit in units.items():
        _text(name)
        _fields(unit, "kind tests fresh isolated depends", "unknown mutation")
        need(unit["kind"] in ("check", "mutation") and type(unit["isolated"]) is bool
             and type(unit["fresh"]) is bool and _items(unit["tests"], 512)
             and _items(unit["depends"]) and all(k in nodes for k in unit["depends"]),
             "Check group kind, flags, ordered test IDs and dependencies")
        total += len(unit["tests"]) + len(unit["depends"]) + len(_items(unit.get("unknown", [])))
        if unit["kind"] == "mutation":
            fields = unit.get("mutation")
            need(type(fields) is dict and fields.keys() == MUTATION
                 and all(_text(k) in nodes for k in fields.values()) and
                 all(nodes[fields[k]]["kind"] == kind for k, kind in
                     (("operator", "operator"), ("detector", "test"), ("invariant", "invariant"))),
                 "Bind mutation condition, target, operator, detecting test and invariant")
        else:
            need("mutation" not in unit, "Only mutation groups bind a mutation")
    need(total <= 200_000, "Split an oversized native map into independently reviewed domains")


def fingerprint(graph):
    """Pin the reviewed topology and inventory outside the candidate and the cache."""
    _validate(graph)
    shape = {name: {k: v for k, v in node.items() if k not in ("digest", "observed", "history", "unknown")}
             for name, node in graph["nodes"].items()}
    return digest([graph["schema"], shape, graph["units"], graph.get("full_on", [])])


def _edges(node):
    return set(node["depends"]).union(node.get("static", []))


def _roots(unit):
    return set(unit["depends"]).union(unit.get("mutation", {}).values())


def _closure(edges, roots):
    seen = set(roots)
    todo = list(seen)
    while todo:
        for other in edges[todo.pop()]:
            if other not in seen:
                seen.add(other)
                todo.append(other)
    return seen


def _cold(name, node, policy):
    kind = node["kind"]
    if kind in COLD or kind in policy:
        return f"{kind} changed: {name}"
    if name.replace("\\", "/").split("/")[-1].casefold() in GOVERNED:
        return f"governed document changed: {name}"
    if kind == "document":
        role = node["role"]
        governed = node["path"].replace("\\", "/").split("/")[-1].casefold() in GOVERNED
        if (governed and role != "deployment" or role in {"admission", "security", "unclassified"}
                or "document:" + role in policy):
            return f"{role} document changed: {name}"


def _permission(name, node, nodes):
    path, scope = node["path"], node.get("scope")
    rules = nodes.get(path + "#rules", {})
    return (name == path + "#permission" and scope and rules.get("kind") == "document"
            and rules["path"] == path and rules["role"] == "admission"
            and node["digest"] in {_hash(f"<!-- loomix-deployment scope={scope} allowed={v} -->")
                                   for v in ("true", "false")})


def _changes(nodes, old):
    """Shortest paths to a changed input through the union, including lost edges."""
    downstream = defaultdict(set)
    changed = {n for n in nodes.keys() | old.keys() if nodes.get(n) != old.get(n)}
    for manifest in (nodes, old):
        for name, node in manifest.items():
            for dep in _edges(node).union(node.get("observed", []), node.get("history", [])):
                downstream[dep].add(name)
    nearest = {n: None for n in changed}
    queue = deque(sorted(changed))
    while queue:
        target = queue.popleft()
        for user in sorted(downstream[target]):
            if user not in nearest:
                nearest[user] = target
                queue.append(user)
    return sorted(changed), nearest


def _chain(name, nearest, roots):
    for root in sorted(roots):
        if root in nearest:
            chain = [name, root]
            while nearest[chain[-1]] is not None:
                need(len(chain) < 1024, "Split an oversized dependency chain")
                chain.append(nearest[chain[-1]])
            return "changed dependency: " + " -> ".join(chain)


def _summary(items):
    return items if len(items) <= 8 else items[:8] + [f"{len(items) - 8} more causes"]


def analyze(graph, previous, pin):
    """Compare two complete, independently collected manifests. No Git revision in unit keys."""
    policy = fingerprint(graph)
    full = []
    if pin != policy:
        full.append("unverified map or inventory")
    if previous is None:
        full.append("no baseline")
    elif fingerprint(previous) != policy:
        full.append("dependency map or inventory changed")
    full.extend("unbounded: " + item for item in graph.get("unknown", []))
    if previous and previous.get("unknown"):
        full.append("unconfirmed baseline dependencies")
    nodes = graph["nodes"]
    old = previous["nodes"] if previous is not None else {}
    changed, nearest = _changes(nodes, old)
    limits = set(graph.get("full_on", []))
    declared = {name: _edges(node) for name, node in nodes.items()}
    edges, issues = {}, defaultdict(list)
    for name, node in nodes.items():
        if node.get("role") == "deployment" and not _permission(name, node, nodes):
            full.append("unstructured deployment rule: " + name)
        if name in old and old[name] != node:
            reason = _cold(name, node, limits)
            if reason:
                full.append(reason)
        if old.get(name, {}).get("unknown"):
            issues[name].append(name + ": unresolved baseline input")
        for warning in _summary(node.get("unknown", [])):
            issues[name].append(name + ": " + warning)
        observed = set(node.get("observed", [])).union(node.get("history", []))
        edges[name] = declared[name] | observed
        if observed - declared[name]:
            issues[name].append(name + ": observation outside declared edges, review dependency")
        if name in issues and _cold(name, node, limits):
            full.append("unresolved global dependency: " + name)
    # Bound repeated work and disclosure for dense graphs, including previous-only paths.
    weight = {name: len(raw([name, node])) for name, node in nodes.items()}
    global_roots = {name for name, node in nodes.items() if _cold(name, node, limits)}
    protected = _closure(edges, global_roots)
    if previous:
        affected = sorted((global_roots & nearest.keys()) - set(changed))
        if affected:
            full.append("indirect global change: " + _chain("all", nearest, affected))
    unsafe = sorted(protected & issues.keys())
    if unsafe:
        full.append("unconfirmed global input: " + unsafe[0])
    context = digest([policy, graph.get("unknown", []), {n: nodes[n] for n in protected}])
    units, covered, total = {}, set(), 0
    for name, unit in graph["units"].items():
        roots = _roots(unit)
        closure = sorted(_closure(edges, roots))
        total += sum(weight[k] for k in closure)
        need(total <= 32 * 1024**2, "Oversized transitive input set")
        covered.update(closure)
        unknown = list(unit.get("unknown", []))
        if not unit["isolated"]:
            unknown.append("no reviewed isolation boundary")
        if not any(nodes[k]["kind"] == "test" for k in _closure(declared, roots)):
            unknown.append("no declared test content")
        for key in closure:
            unknown.extend(issues.get(key, []))
        reasons = ["mandatory fresh"] if unit["fresh"] else []
        if unknown:
            reasons.append("unconfirmed dependencies")
        if previous and name in previous["units"]:
            roots |= _roots(previous["units"][name])
        cause = _chain(name, nearest, roots)
        if cause:
            reasons.append(cause)
            total += len(cause.encode("utf8"))
            need(total <= 32 * 1024**2, "Oversized change explanation")
        units[name] = dict(key=digest([context, name, {k: nodes[k] for k in closure}]),
                           closure=closure, reasons=reasons, unknown=_summary(unknown))
    if (set(changed) | set(issues)) - covered:
        full.append("unmapped change or uncertainty")
    return dict(full=_summary(full), changed=changed, indirect=sorted(nearest.keys() - set(changed)), units=units)
