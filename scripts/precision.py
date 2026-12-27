"""Reviewed literal boundaries and independently attributable test results."""

import ast
import json
from hashlib import sha256
import re
import time

import tokens
import workspace as ws
from workspace import digest, need

ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.:-]{0,219}")
HEX = re.compile(r"#[a-fA-F0-9]{6}")
KINDS = ("color", "geometry", "typography")


def validate(cfg, inputs):
    spec = cfg["admission"]
    policy = spec["precision"]
    need(
        type(policy) is dict
        and type(policy.get("monitor", False)) is bool
        and set(policy) - {"boundaries", "monitor"}
        == {"targets", "suites", "costs", "views", "full_after", "max_hours"}
        and all(type(policy[k]) is int and 1 <= policy[k] <= 10000 for k in ("full_after", "max_hours")),
        "Set both periodic regression limits",
    )
    boundaries = policy.get("boundaries", {})
    need(
        type(boundaries) is dict
        and set(boundaries) <= inputs
        and set(boundaries.values()) <= {"behavior", "algorithm", "contract"},
        "Declare exact behavior, algorithm or contract paths",
    )
    targets, suites, costs = (policy[k] for k in ("targets", "suites", "costs"))
    checks = {c["id"]: c for c in cfg["checks"]}
    units = spec.get("units", {})
    need(
        type(targets) is dict
        and targets
        and type(suites) is dict
        and suites
        and set(suites) <= units.keys()
        and type(costs) is dict
        and set(costs) <= checks.keys(),
        "Map precision suites to isolated units and name real checks",
    )
    expensive = set(spec.get("heavy", [])) | {n for n, c in checks.items() if "mutation" in c["covers"]}
    paths = {p for area in spec["areas"].values() if area["tier"] == "visual" for p in area["files"]}
    for key, target in targets.items():
        need(
            ID.fullmatch(key) and type(target) is dict and target.get("kind") in KINDS,
            "Name a supported presentation target",
        )
        path, guard = target.get("file"), target.get("guard")
        color = target["kind"] == "color"
        need(
            set(target)
            == {"file", "kind", "guard", "binding", "function", "source"}
            | ({"against", "role"} if color else set())
            and path in inputs
            and path in paths
            and path not in boundaries
            and guard in checks
            and guard not in units
            and guard != cfg.get("reports", {}).get("check")
            and ID.fullmatch(target["binding"])
            and type(target["function"]) is str,
            "Declare a visual input and a fresh render guard",
        )
        if path.endswith(".py"):
            need(
                target["source"] in ("binding", "parameter")
                and target["binding"].isidentifier()
                and (
                    target["function"].isidentifier()
                    or (not target["function"] and target["source"] == "binding")
                ),
                "Select one named Python literal",
            )
        else:
            need(
                path.endswith(".json") and target["source"] == "token" and not target["function"],
                "Use a flat JSON token or a Python literal",
            )
        if color:
            need(
                HEX.fullmatch(target["against"]) and target["role"] in tokens.THRESHOLDS,
                "Declare an opaque background and a contrast role",
            )
        expensive.add(guard)
    guards = {t["guard"] for t in targets.values()}
    views = policy["views"]
    need(
        type(views) is dict
        and set(views) == guards
        and all(
            type(ids) is list
            and 0 < len(ids) <= 256
            and len(ids) == len(set(ids))
            and all(ID.fullmatch(v) for v in ids)
            for ids in views.values()
        ),
        "List the views exercised by each mandatory render guard",
    )
    need(expensive <= costs.keys(), "Justify every expensive guard, mutation and heavy check")
    for row in costs.values():
        need(
            type(row) is dict
            and set(row) == {"seconds", "why"}
            and type(row["seconds"]) is int
            and 0 < row["seconds"] <= 86400
            and type(row["why"]) is str
            and 12 <= len(row["why"].strip()) <= 320,
            "Give each expensive check a time estimate and specific reason",
        )
    if policy.get("monitor"):
        for suite in suites:
            need(checks[suite]["argv"] == ["{python}", "-I", "-B", "-S", "{loom}/scripts/adapter.py", "cases"],
                 "Automatic observation requires a supported unittest suite")
    covered = set()
    anchors = {(t["file"], t["function"], t["binding"], t["source"]) for t in targets.values()}
    need(len(anchors) == len(targets), "A literal may have only one owner")
    for suite, cases in suites.items():
        need(type(cases) is dict and 0 < len(cases) <= 20000, "Declare a bounded test inventory")
        for case, reads in cases.items():
            need(
                ID.fullmatch(case)
                and type(reads) is list
                and all(type(k) is str for k in reads)
                and len(set(reads)) == len(reads)
                and (reads == ["*"] or set(reads) <= targets.keys()),
                "Unknown or duplicate case dependency",
            )
            covered.update(reads)
    need(set(targets) <= covered, "Map every target to its consumer tests")


def single_write(scope, key):
    """Reject ambiguous names, including conditional writes and nested rebinding."""
    writes = 0
    for node in ast.walk(scope):
        if isinstance(node, ast.Name):
            writes += node.id == key and not isinstance(node.ctx, ast.Load)
        elif isinstance(node, ast.arg):
            writes += node.arg == key
        elif isinstance(node, ast.alias):
            writes += (node.asname or node.name.split(".")[0]) in (key, "*")
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            if key in node.names:
                return False
        else:
            # Functions, classes, except aliases and pattern captures (also on Python 3.9).
            writes += getattr(node, "name", None) == key or getattr(node, "rest", None) == key
        if writes > 1:
            return False
    return writes == 1


def literal(tree, target):
    """Return one exact AST span. No evaluation, imports, regex editing or code execution."""
    function, key = target["function"], target["binding"]
    owner = tree
    if function:
        funcs = [
            node
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function
        ]
        if len(funcs) != 1 or funcs[0].decorator_list or not single_write(tree, function):
            return
        owner = funcs[0]
    if not single_write(owner, key):
        return
    found = []
    if target["source"] == "parameter":
        args = owner.args
        ordered = args.posonlyargs + args.args
        for arg, value in list(zip(ordered[len(ordered) - len(args.defaults) :], args.defaults)) + list(
            zip(args.kwonlyargs, args.kw_defaults)
        ):
            if arg.arg == key:
                found.append(value)
    else:
        for stmt in owner.body:
            if isinstance(stmt, ast.AnnAssign):
                pairs = [(stmt.target, stmt.value)]
            elif isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
                left, right = stmt.targets[0], stmt.value
                if (
                    isinstance(left, ast.Tuple)
                    and isinstance(right, ast.Tuple)
                    and len(left.elts) == len(right.elts)
                ):
                    pairs = list(zip(left.elts, right.elts))
                else:
                    pairs = [(left, right)]
            else:
                continue
            found.extend(v for n, v in pairs if isinstance(n, ast.Name) and n.id == key)
    if len(found) == 1 and isinstance(found[0], ast.Constant):
        return found[0]


def flat_object(text, targets):
    """Bind JSON punctuation, member order, spelling and every unreviewed byte."""
    obj = ws.parse(text)
    if (
        type(obj) is not dict
        or not all(type(v) in (str, int, float, bool) for v in obj.values())
        or not all(ID.fullmatch(k) for k in obj)
    ):
        return None
    json.dumps(obj, allow_nan=False)
    bindings = {v["binding"]: k for k, v in targets.items()}
    if len(bindings) != len(targets) or not bindings.keys() <= obj.keys():
        return None
    parser = json.JSONDecoder()
    raw, values, parts = {}, {}, []
    previous = 0
    offset = text.index("{") + 1
    for i, key in enumerate(obj):
        if i:
            offset = text.index(",", offset) + 1
        _, end = parser.raw_decode(text, text.index('"', offset))
        pos = text.index(":", end) + 1
        while text[pos].isspace():
            pos += 1
        value, offset = parser.raw_decode(text, pos)
        if key in bindings:
            name = bindings[key]
            values[name], raw[name] = value, text[pos:offset]
            parts.append([text[previous:pos], name, type(value).__name__])
            previous = offset
    return values, raw, digest(parts + [text[previous:]])


def examine(data, targets):
    """Fingerprint everything except the declared scalar spans, then fingerprint each span."""
    if len(data) > 1024**2:
        return None
    values, raw = {}, {}
    try:
        if next(iter(targets.values()))["source"] == "token":
            parsed = flat_object(data.decode("utf8"), targets)
            if not parsed:
                return None
            values, raw, shape = parsed
        else:
            text = data.decode("utf8")
            if re.search(r"coding[=:]", "\n".join(text.splitlines()[:2])) or b"\r" in data.replace(
                b"\r\n", b""
            ):
                return None
            tree = ast.parse(text)
            lines = data.split(b"\n")
            offsets = [0]
            for line in lines:
                offsets.append(offsets[-1] + len(line) + 1)
            spans = []
            for name, t in targets.items():
                node = literal(tree, t)
                if not node or node.lineno != node.end_lineno:
                    return None
                pos = offsets[node.lineno - 1]
                start, end = pos + node.col_offset, pos + node.end_col_offset
                source = data[start:end]
                if not re.fullmatch(rb"""(?:"[^"\\]*"|'[^'\\]*'|[0-9]+(?:\.[0-9]+)?)""", source):
                    return None
                values[name], raw[name] = node.value, source.decode("utf8")
                spans.append((start, end, name))
            pieces, offset = [], 0
            for start, end, name in sorted(spans):
                if start < offset:
                    return None
                pieces.append([sha256(data[offset:start]).hexdigest(), name, type(values[name]).__name__])
                offset = end
            shape = digest(pieces + [sha256(data[offset:]).hexdigest()])
    except (KeyError, TypeError, ValueError, SyntaxError, UnicodeError, RecursionError, OverflowError):
        return None
    for name, val in values.items():
        t = targets[name]
        if t["kind"] == "color":
            if type(val) is not str or not HEX.fullmatch(val):
                return None
            tokens._contrast(
                {"fg": tokens._color(val), "bg": tokens._color(t["against"])}, ("fg", "bg", t["role"], None)
            )
        elif type(val) in (int, float):
            if not 0 <= val <= 100000:
                return None
        elif t["kind"] != "typography" or type(val) is not str or not re.fullmatch(r"[\w .-]{1,100}", val):
            return None
    return dict(shape=shape, fields={n: digest([raw[n], type(values[n]).__name__]) for n in values})


def observe(root, files, targets):
    result = {}
    for path in sorted({t["file"] for t in targets.values()}):
        source = ws.safe(root, path)
        bound = {n: t for n, t in targets.items() if t["file"] == path}
        if source.stat().st_size > 1024**2:
            need(not any(t["kind"] == "color" for t in bound.values()), "Unverifiable color input")
            result[path] = None
            continue
        data = source.read_bytes()
        need(sha256(data).hexdigest() == files[path][0], "Presentation source drift")
        result[path] = examine(data, bound)
        if not result[path]:
            # Losing precision on a different field cannot suppress mandatory contrast checks.
            for key, target in bound.items():
                if target["kind"] == "color":
                    need(examine(data, {key: target}), "Cannot verify the declared color")
    return result


def changed(before, after):
    """An unknown or mixed edit cannot use the literal-only fast path."""
    if (
        not before
        or not after
        or before["shape"] != after["shape"]
        or before["fields"].keys() != after["fields"].keys()
    ):
        return None
    return {k for k, value in after["fields"].items() if value != before["fields"][k]} or None


def affected(cases, changes):
    if changes is None:
        return sorted(cases)
    return sorted(case for case, deps in cases.items() if "*" in deps or changes.intersection(deps))


def check_results(cases, selected, result):
    need(
        type(result) is dict
        and set(result) == {"inventory", "results"}
        and result["inventory"] == sorted(cases)
        and type(result["results"]) is list
        and result["results"] == [{"id": case, "status": "pass"} for case in selected],
        "Missing, duplicated, out-of-order, skipped or failed test",
    )
    return dict(passed=len(selected), failed=0, skipped=0)


def verify_views(ids, evidence):
    need(type(evidence) is dict and set(evidence) == set(ids), "Missing or unexpected render")
    for pair in evidence.values():
        need(
            type(pair) is dict
            and set(pair) == {"actual", "expected"}
            and re.fullmatch("[a-f0-9]{64}", pair["actual"])
            and pair["actual"] == pair["expected"],
            "The rendered image differs from the approved reference",
        )


def pixels(width, height, rgb):
    """Hash decoded RGB and its dimensions. Encoders can include volatile metadata."""
    need(
        type(width) is int
        and type(height) is int
        and width > 0
        and height > 0
        and isinstance(rgb, bytes)
        and len(rgb) == 3 * width * height,
        "Invalid RGB frame",
    )
    h = sha256(("%d,%d:" % (width, height)).encode("ascii"))
    h.update(rgb)
    return h.hexdigest()


def due(clock, policy):
    now = int(time.time())
    return (
        type(clock) is not dict
        or type(clock.get("at")) is not int
        or type(clock.get("count")) is not int
        or not 0 <= clock["count"] < policy["full_after"]
        or not 0 <= now - clock["at"] < policy["max_hours"] * 3600
    )
