"""Trace a local design catalog and compare normalized, explicitly supplied exports."""

import re
from collections import Counter, defaultdict, deque

import design_system
from intake import read_local
from workspace import need, parse, printable

SOURCES = ("design", "code", "documentation", "library")
TOKENS = ("primitive", "alias")
CONTROLS = ("component", "variant")


def register(sub):
    p = sub.add_parser("impact", allow_abbrev=False, help="Trace design dependencies and drift")
    p.add_argument("--input", required=True, help="Project-relative impact manifest JSON")
    p.add_argument("--change", action="append", metavar="ID",
                   help="Trace a token, component or variant instead of detected differences. Repeatable.")
    p.add_argument("--snapshot", action="append", metavar="SOURCE=PATH",
                   help="Override design, code, documentation or library with local JSON. Repeatable.")
    p.add_argument("--system", help="Also cross-check the local system guide JSON")
    p.add_argument("--check", action="store_true", help="Exit 1 for drift or incomplete evidence")


def _fields(obj, fields, optional=()):
    keys = set(fields.split())
    need(isinstance(obj, dict) and keys <= obj.keys() <= keys.union(optional), "Check impact fields")


def _id(value):
    need(isinstance(value, str) and re.fullmatch(r"[a-z][a-z0-9.-]{0,63}", value),
         "Check impact ID")
    return value


def _text(value, limit=256):
    need(isinstance(value, str) and 0 < len(value) <= limit and value.strip() == value
         and printable(value), "Check impact text")
    return value


def _refs(items):
    need(isinstance(items, list) and len(items) <= 64
         and len({_id(key) for key in items}) == len(items), "Check distinct dependency IDs")
    return sorted(items)


def _catalog(items):
    """Normalize sets, keeping differences in API signatures and token values exact."""
    need(isinstance(items, dict) and len(items) <= 2048, "Check catalog size")
    result = {}
    for key, row in items.items():
        _id(key)
        need(isinstance(row, dict) and row.get("kind") in TOKENS + CONTROLS, "Check node kind")
        kind = row["kind"]
        if kind == "primitive":
            _fields(row, "kind value")
            _text(row["value"])
        elif kind == "alias":
            _fields(row, "kind target")
            _id(row["target"])
        else:
            _fields(row, "kind api status uses" + (" of" if kind == "variant" else ""),
                    ("replacement",))
            _text(row["api"])
            need(row["status"] in ("stable", "trial", "retiring"), "Check adoption status")
            row = dict(row, uses=_refs(row["uses"]))
            if kind == "variant":
                _id(row["of"])
                need(row["of"] not in row["uses"], "Variant already uses its component")
            if "replacement" in row:
                _id(row["replacement"])
                need(row["status"] == "retiring", "Only retiring controls have replacements")
        result[key] = row
    return result


def _graph(catalog):
    """Validate the entire authority, including disconnected and unselected regions."""
    need(catalog, "Empty design catalog")
    downstream = defaultdict(list)
    pending = {}
    for key, row in catalog.items():
        refs = list(row.get("uses", ()))
        if "of" in row:
            parent = row["of"]
            need(parent in catalog and catalog[parent]["kind"] == "component", "Check variant owner")
            refs.append(parent)
        if "target" in row:
            target = row["target"]
            need(target in catalog and catalog[target]["kind"] in TOKENS, "Check alias target")
            refs.append(target)
        if "replacement" in row:
            other = catalog.get(row["replacement"], {})
            need(other.get("kind") == row["kind"] and other["status"] != "retiring",
                 "Check replacement")
        pending[key] = len(refs)
        for ref in refs:
            need(ref in catalog, "Unknown catalog dependency")
            downstream[ref].append(key)

    # Kahn's algorithm handles deep chains without changing Python's recursion limit.
    order = [key for key in catalog if not pending[key]]
    for key in order:
        for child in downstream[key]:
            pending[child] -= 1
            if not pending[child]:
                order.append(child)
    need(len(order) == len(catalog), "Dependency cycle in design catalog")
    return order, downstream


def _usage(data, catalog):
    usage = data.get("usage", {})
    if "usage" in data:
        _fields(usage, "revision screens placements")
        _text(usage["revision"], 96)
    screens, rows = usage.get("screens", {}), usage.get("placements", [])
    need(isinstance(screens, dict) and len(screens) <= 512
         and isinstance(rows, list) and len(rows) <= 4096, "Check usage size")
    for key, refs in screens.items():
        _id(key)
        need(_refs(refs) and all(ref in catalog and catalog[ref]["kind"] in CONTROLS
                                for ref in refs), "Check screen dependencies")
    placed = set()
    for row in rows:
        _fields(row, "screen consumer platform")
        need(_id(row["screen"]) in screens, "Unknown screen")
        placed.add((row["screen"], _id(row["consumer"]), _text(row["platform"], 64)))
    need(len(placed) == len(rows), "Repeated placement")
    state = "current" if usage.get("revision") == data["revision"] else "stale"
    unassigned = sorted(screens.keys() - {s for s, _, _ in placed})
    info = dict(evidence=state if screens else "missing", unassigned=unassigned)
    return info, screens, sorted(placed)


def _adoption(catalog, order, downstream, screens, placed):
    if not screens:
        return None
    seen = defaultdict(set)
    for screen, refs in screens.items():
        for key in refs:
            seen[key].add(screen)
    result = {}
    counts = Counter(s for s, _, _ in placed)
    for key in reversed(order):
        if catalog[key]["kind"] in CONTROLS:
            for child in downstream[key]:
                seen[key].update(seen[child])
            result[key] = dict(screens=len(seen[key]), placements=sum(counts[s] for s in seen[key]))
    return result


def _trace(roots, catalog, downstream, screens, placed):
    # One nearest predecessor per node gives a compact witness even for a deep diamond.
    via = dict.fromkeys(sorted(roots))
    todo = deque(via)
    while todo:
        node = todo.popleft()
        for child in sorted(downstream[node]):
            if child not in via:
                via[child] = node
                todo.append(child)
    nodes = defaultdict(list)
    for key in sorted(via):
        nodes[catalog[key]["kind"]].append(key)
    hits = {}
    for screen, refs in sorted(screens.items()):
        controls = via.keys() & set(refs)
        if controls:
            hits[screen] = min(controls)
    work = [dict(screen=s, consumer=c, platform=p) for s, c, p in placed if s in hits]
    return dict(roots=sorted(roots), nodes=dict(nodes), via=via, screens=hits,
                placement_count=len(work), placements=work,
                by_consumer=dict(Counter(row["consumer"] for row in work)),
                by_platform=dict(Counter(row["platform"] for row in work)))


def _duplicates(catalog):
    groups = defaultdict(list)
    for key, row in catalog.items():
        if row["kind"] in CONTROLS:
            groups[row["kind"], row.get("of"), row["api"]].append(key)
        elif row["kind"] == "primitive":
            groups["primitive", row["value"]].append(key)
    return sorted(sorted(keys) for keys in groups.values() if len(keys) > 1)


def _compare(expected, actual, evidence):
    changed = {}
    for key in sorted(expected.keys() & actual.keys()):
        left, right = expected[key], actual[key]
        fields = sorted(k for k in left.keys() | right.keys() if left.get(k) != right.get(k))
        if fields:
            changed[key] = fields
    return dict(evidence=evidence, missing=sorted(expected.keys() - actual.keys()),
                extra=sorted(actual.keys() - expected.keys()), changed=changed)


def _observation(source, snapshot, data, catalog):
    _fields(snapshot, "source version revision catalog")
    need(snapshot["source"] == source, "Check snapshot identity")
    version, revision = _text(snapshot["version"], 96), _text(snapshot["revision"], 96)
    fresh = (version, revision) == (data["version"], data["revision"])
    return _compare(catalog, _catalog(snapshot["catalog"]), "current" if fresh else "stale")


def _guide(guide, data, catalog, order, placed):
    design_system.validate(guide)
    components = {k: dict(status=r["status"]) for k, r in catalog.items()
                  if r["kind"] == "component"}
    documented = {r["id"]: dict(status=r["status"]) for r in guide["components"]}
    expected, actual = {}, {}
    values = {}
    for key in order:
        row = catalog[key]
        if row["kind"] in TOKENS:
            values[key] = row["value"] if row["kind"] == "primitive" else values[row["target"]]
            if key.startswith(("light.", "dark.")):
                mode, token = key.split(".", 1)
                value = guide["tokens"][mode].get(token)
            elif key in ("body", "space", "radius"):
                value = guide["tokens"][key]
            else:
                continue
            expected[key] = dict(value=values[key].upper())
            if value is not None:
                actual[key] = dict(value=str(value).upper())
    state = "current" if data["version"] == guide["version"] else "stale"
    # Guide token names and component IDs live in separate namespaces.
    report = _compare(components, documented, state)
    tokens = _compare(expected, actual, state)
    for group in ("missing", "extra"):
        report[group] = sorted(report[group] + tokens[group])
    report["changed"].update(tokens["changed"])
    report["tokens_checked"] = len(expected.keys() & actual.keys())
    known = {r["name"] for r in guide["platforms"]}
    report["unknown_platforms"] = sorted({p for _, _, p in placed} - known)
    return report


def _read(root, name):
    design_system._path(root, name, ".json")
    try:
        return parse(read_local(root, name, 1024 * 1024).decode("utf-8-sig"))
    except (ValueError, RecursionError):
        raise ValueError("Check impact JSON and 1 MiB size limit") from None


def command(root, a):
    data = _read(root, a.input)
    _fields(data, "schema version revision catalog snapshots", ("usage",))
    need(type(data["schema"]) is int and data["schema"] == 1, "Expected impact schema 1")
    _text(data["version"], 96)
    _text(data["revision"], 96)
    catalog = _catalog(data["catalog"])
    order, downstream = _graph(catalog)
    usage, screens, placed = _usage(data, catalog)
    snapshots = data["snapshots"]
    need(isinstance(snapshots, dict) and snapshots.keys() <= set(SOURCES), "Check snapshot sources")
    overrides = {}
    for item in a.snapshot or ():
        key, sep, name = item.partition("=")
        need(sep and key in SOURCES and key not in overrides, "Check snapshot argument")
        overrides[key] = name

    sources = {}
    for key in SOURCES:
        if key in overrides:
            try:
                snapshot = _read(root, overrides[key])
            except FileNotFoundError:
                sources[key] = dict(evidence="missing")
                continue
        elif key in snapshots:
            snapshot = snapshots[key]
        else:
            sources[key] = dict(evidence="missing")
            continue
        sources[key] = _observation(key, snapshot, data, catalog)
    checks = list(sources.values())
    system = None
    if a.system is not None:
        try:
            system = _guide(_read(root, a.system), data, catalog, order, placed)
        except FileNotFoundError:
            system = dict(evidence="missing")
        checks.append(system)
    incomplete = bool(usage["unassigned"]) or any(
        part["evidence"] != "current" for part in [*checks, usage]
    )
    affected = set()
    for part in checks:
        affected.update(part.get("missing", ()))
        affected.update(part.get("changed", ()))
    drift = bool(affected or any(p.get("extra") or p.get("unknown_platforms") for p in checks))
    changes = set(a.change or affected)
    need(changes <= catalog.keys(), "Unknown change target")
    retiring = {k: v.get("replacement") for k, v in catalog.items() if v.get("status") == "retiring"}
    return dict(attention=a.check and (incomplete or drift), incomplete=incomplete, drift=drift,
                sources=sources, system=system, usage=usage,
                impact=_trace(changes, catalog, downstream, screens, placed),
                adoption=_adoption(catalog, order, downstream, screens, placed),
                duplicates=_duplicates(catalog), retiring=retiring,
                migration=_trace(retiring, catalog, downstream, screens, placed),
                scope="Declared catalog and placements only. Verify export provenance and real use.")
