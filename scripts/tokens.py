"""Offline checks for color exports and semantic component mappings.

All I/O is delegated to the caller's guarded project reader. Only migration_diff
returns private component details. It must never be included in public receipts.
"""
import json
import math
import re


THRESHOLDS = {"text": 4.5, "large-text": 3, "ui": 3, "text-aaa": 7,
              "large-text-aaa": 4.5}
NAME = r"[A-Za-z_][A-Za-z_0-9-]{0,159}"
PLACEHOLDER = re.compile(r"(?<![^\W_])(?:todo|tbd|fixme|unmapped)(?![^\W_])", re.I)


def _need(ok, reason):
    if not ok:
        raise ValueError(reason)


def _fields(obj, required, optional=()):
    _need(isinstance(obj, dict) and set(required) <= obj.keys() <= set(required) | set(optional),
          "Invalid fields in token contract")


def _label(value):
    _need(isinstance(value, str) and 0 < len(value) <= 256 and value == value.strip()
          and value.isprintable() and not PLACEHOLDER.search(value),
          "Empty or unresolved label")
    return value


def _token(value):
    _need(re.fullmatch(NAME, _label(value)), "Invalid token name")
    return value


def _read(path, read_text):
    _need(isinstance(path, str) and all(x not in ("", ".", "..") for x in path.split("/"))
          and not set(path) & {"\\", ":", "\0"}, "Invalid project path")
    try:
        text = read_text(path)
    except Exception:
        raise ValueError("Cannot read token input") from None
    _need(isinstance(text, str), "Invalid token input")
    return text.removeprefix("\ufeff")


def _json(text):
    def unique(pairs):
        result = dict(pairs)
        _need(len(result) == len(pairs), "Duplicate JSON key")
        return result

    def invalid(_):
        raise ValueError("Invalid number")

    try:
        return json.loads(text, object_pairs_hook=unique, parse_constant=invalid)
    except (ValueError, RecursionError):
        raise ValueError("Invalid JSON or duplicate key") from None


def _color(value):
    if re.fullmatch(r"#[0-9A-Fa-f]{3,4}|#[0-9A-Fa-f]{6}(?:[0-9A-Fa-f]{2})?", value):
        digits = value[1:]
        if len(digits) <= 4:
            digits = "".join(c * 2 for c in digits)
        return tuple(c / 255 for c in bytes.fromhex(digits.ljust(8, "f")))
    match = re.fullmatch(r"rgba?\(([^()]*)\)", value, re.ASCII)
    _need(match, "Unsupported color")
    channels = [x.strip() for x in match[1].split(",")]
    _need(len(channels) == (4 if value.startswith("rgba") else 3)
          and all(re.fullmatch(r"[0-9]{1,3}", c) and int(c) <= 255 for c in channels[:3]),
          "Invalid sRGB channels")
    alpha = channels[3] if len(channels) == 4 else "1"
    _need(re.fullmatch(r"(?:0|1|[01]?\.[0-9]{1,9})", alpha) and float(alpha) <= 1,
          "Invalid alpha channel")
    return (*[int(c) / 255 for c in channels[:3]], float(alpha))


def _css(text, path, included):
    # No implicit imports. Only an explicitly listed, earlier sibling can be referenced.
    # Scan comments once, including unterminated input with repeated openers.
    parts, start = [], 0
    while True:
        pos = text.find("/*", start)
        if pos < 0:
            parts.append(text[start:])
            break
        parts.append(text[start:pos])
        end = text.find("*/", pos + 2)
        _need(end >= 0, "Unclosed CSS comment")
        start = end + 2
    text = " ".join(parts).strip()
    _need(all(c in " \t\n\r\f" or 33 <= ord(c) <= 126 for c in text), "Invalid CSS text")
    imported = re.match(r"""@import\s+url\((['"])\./([A-Za-z0-9_-]+\.css)\1\)\s*;""", text)
    if imported:
        directory, slash, _ = path.rpartition("/")
        _need(directory + slash + imported[2] in included, "Undeclared CSS import")
        text = text[imported.end():].strip()
    block = re.fullmatch(r":root\s*\{([^{}]*)\}", text)
    body = block[1].strip() if block else text
    for line in body.removesuffix(";").split(";"):
        key, colon, value = line.partition(":")
        match = re.fullmatch(rf"--({NAME})", key.strip())
        _need(match and colon, "Invalid color declaration")
        yield match[1], value.strip()


def _palette(paths, read_text):
    raw, included = {}, set()
    for path in paths:
        text = _read(path, read_text)
        if path.endswith(".css"):
            entries = _css(text, path, included)
        else:
            _need(path.endswith(".json"), "Expected CSS or JSON palette")
            data = _json(text)
            _need(isinstance(data, dict) and data, "Empty or invalid JSON palette")
            for item in data.values():
                _fields(item, ["type", "value"])
                _need(item["type"] == "color", "Only color exports are supported")
            entries = ((name, item["value"]) for name, item in data.items())
        for name, value in entries:
            _need(len(raw) < 16384, "Too many palette entries")
            _need(_token(name) not in raw, "Duplicate token")
            alias = re.fullmatch(rf"var\(\s*--({NAME})\s*\)", _label(value), re.ASCII)
            raw[name] = alias[1] if alias else _color(value)
        included.add(path)

    # Resolve every alias, even those outside the contrast matrix. Memoize long tails.
    resolved = {}
    for name in raw:
        seen = set()
        while name not in resolved:
            _need(name in raw and name not in seen, "Missing or cyclic color reference")
            seen.add(name)
            if not isinstance(raw[name], str):
                resolved[name] = raw[name]
                break
            name = raw[name]
        resolved.update(dict.fromkeys(seen, resolved[name]))
    return resolved, sum(isinstance(value, str) for value in raw.values())


def _over(top, base):
    alpha = top[3]
    return tuple(a * alpha + b * (1 - alpha) for a, b in zip(top[:3], base[:3]))


def _luminance(rgb):
    def linear(c):
        return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4
    return sum(k * linear(c) for k, c in zip((.2126, .7152, .0722), rgb))


def _contrast(colors, pair):
    fg, bg, role, canvas = pair
    _need(fg in colors and bg in colors, "Unknown color in contrast pair")
    background = colors[bg]
    if canvas is not None:
        _need(canvas in colors and colors[canvas][3] == 1, "Expected an opaque canvas")
        background = _over(background, colors[canvas])
    else:
        _need(background[3] == 1, "Translucent background needs a canvas")
    foreground = _over(colors[fg], background)
    low, high = sorted((_luminance(foreground), _luminance(background)))
    ratio = (high + .05) / (low + .05)
    _need(ratio >= THRESHOLDS[role], "Insufficient contrast")
    return ratio


def _pairs(items):
    _need(isinstance(items, list) and 0 < len(items) <= 4096, "Invalid contrast matrix")
    result = []
    for row in items:
        _fields(row, ["fg", "bg", "role"], ["canvas"])
        role = _label(row["role"])
        _need(role in THRESHOLDS, "Unknown contrast role")
        canvas = _token(row["canvas"]) if "canvas" in row else None
        result.append((_token(row["fg"]), _token(row["bg"]), role, canvas))
    _need(len(set(result)) == len(items), "Duplicate contrast pair")
    return result


def _axis(values, size=False):
    _need(isinstance(values, list) and 0 < len(values) <= 128, "Invalid variant axis")
    labels = [str(v) if size and type(v) is int and v > 0 else _label(v) for v in values]
    _need(len(set(labels)) == len(labels), "Duplicate variant")
    return labels


def _structure(component):
    _fields(component, ["meta", "variants", "structure", "token_map"], ["missing_tokens", "quirks"])
    _need(component.get("missing_tokens", []) == [] and component.get("quirks", []) == [],
          "Resolve missing tokens and component exceptions first")
    meta = component["meta"]
    _fields(meta, ["name", "figma_id"], ["type"])
    _label(meta["name"])
    _label(meta["figma_id"])
    _need(meta.get("type", "COMPONENT_SET") == "COMPONENT_SET", "Expected a component set")
    variants = component["variants"]
    _fields(variants, ["Color", "State"], ["Size"])
    colors = _axis(variants["Color"])
    states = _axis(variants["State"])
    if "Size" in variants:
        _axis(variants["Size"], size=True)
    nodes = component["structure"]
    _need(isinstance(nodes, list) and 0 < len(nodes) <= 128, "Invalid component structure")
    layers = {color: {} for color in colors}
    unique = set()
    for node in nodes:
        _fields(node, ["node", "type", "roles"])
        name = _label(node["node"])
        _label(node["type"])
        _need(name not in unique, "Ambiguous node")
        unique.add(name)
        _need(isinstance(node["roles"], list) and 0 < len(node["roles"]) <= 8, "Invalid roles")
        for paint in node["roles"]:
            _fields(paint, ["role", "paint"], ["condition"])
            role, kind = paint["role"], paint["paint"]
            _need(role in ("bg", "border", "text", "icon") and kind in ("fill", "stroke"),
                  "Unsupported paint role")
            targets = colors
            if "condition" in paint:
                match = re.fullmatch(r"Color in \[([^\[\]]+)\]", _label(paint["condition"]))
                _need(match, "Unsupported paint condition")
                targets = _axis([c.strip() for c in match[1].split(",")])
                _need(set(targets) <= set(colors), "Unknown conditional variant")
            for color in targets:
                slot = (name, kind)
                _need(slot not in layers[color], "Conflicting paint assignments")
                layers[color][slot] = role
    _need(sum(map(len, layers.values())) * len(states) <= 32768, "Component map too large")
    return layers, states


def _exact_keys(obj, keys):
    _need(isinstance(obj, dict) and obj.keys() == set(keys), "Incomplete or extra mappings")


def _migration(request, read_text, names, pairs):
    _fields(request, ["component", "before", "bindings"], ["after"])
    paths = [_label(request[k]) for k in ("component", "before", "after") if k in request]
    _need(len(set(p.casefold() for p in paths)) == len(paths), "Separate mapping snapshots required")
    target, before, *after = [_json(_read(p, read_text)) for p in paths]
    layers, states = _structure(target)
    # Validate each snapshot separately. Python equates True, 1 and 1.0.
    _structure(before)
    _need(dict(before, token_map=target["token_map"]) == target, "Component structure changed")
    if after:
        _structure(after[0])
        _need(after[0] == target, "Re-export differs from approved mapping")
    bindings = request["bindings"]
    _need(isinstance(bindings, dict) and bindings, "Missing semantic bindings")
    for key, name in bindings.items():
        parts = _label(key).split("/")
        _need(len(parts) > 1 and all(_label(part) for part in parts)
              and parts[0].casefold() != "primitives" and _token(name) in names,
              "Missing semantic token")
    old, new = before["token_map"], target["token_map"]
    _exact_keys(old, layers)
    _exact_keys(new, layers)
    text_pairs = {(fg, bg) for fg, bg, role, _ in pairs if role in ("text", "text-aaa")}
    ui_pairs = {(fg, bg) for fg, bg, role, _ in pairs if role == "ui"}
    used, changes, slots = set(), [], 0
    for color, paints in layers.items():
        _exact_keys(old[color], states)
        _exact_keys(new[color], states)
        roles = set(paints.values())
        _need("bg" in roles, "Missing background context")
        for state in states:
            source, plan = old[color][state], new[color][state]
            _exact_keys(source, roles)
            _exact_keys(plan, roles)
            for token in plan.values():
                _need(_label(token) in bindings, "Unmapped semantic role")
                used.add(token)
            bg = bindings[plan["bg"]]
            for role in roles - {"bg"}:
                checks = text_pairs if role == "text" else ui_pairs
                _need((bindings[plan[role]], bg) in checks, "Missing role-specific contrast pair")
            for (node, paint), role in paints.items():
                slots += 1
                if _label(source[role]) != plan[role]:
                    changes.append(dict(color=color, state=state, node=node, paint=paint,
                                        role=role, before=source[role], after=plan[role]))
    _exact_keys(bindings, used)
    return slots, changes


def _run(spec, read_text):
    _fields(spec, ["themes", "pairs"], ["migration"])
    themes = spec["themes"]
    _need(isinstance(themes, dict) and 0 < len(themes) <= 32, "Invalid theme list")
    pairs = _pairs(spec["pairs"])
    names, files, aliases, minimum = None, set(), 0, math.inf
    for number, (theme, paths) in enumerate(themes.items(), start=1):
        _label(theme)
        paths = paths if isinstance(paths, list) else [paths]
        _need(0 < len(paths) <= 16, "Invalid theme sources")
        identity = frozenset(_label(path).casefold() for path in paths)
        _need(identity not in files and len(identity) == len(paths), "Repeated theme sources")
        files.add(identity)
        colors, count = _palette(paths, read_text)
        aliases += count
        _need(names is None or names == colors.keys(), "Theme token sets differ")
        names = set(colors)
        for index, pair in enumerate(pairs, start=1):
            try:
                minimum = min(minimum, _contrast(colors, pair))
            except ValueError as exc:
                raise ValueError(f"Theme {number}, pair {index}. {exc}") from None
    slots, changes = 0, []
    if "migration" in spec:
        slots, changes = _migration(spec["migration"], read_text, names, pairs)
    metrics = dict(themes=len(themes), tokens=len(names), aliases=aliases,
                   contrast_checks=len(themes) * len(pairs),
                   minimum_contrast_milli=math.floor(minimum * 1000),
                   migration_slots=slots, migration_changes=len(changes),
                   migration_verified=int("after" in spec.get("migration", {})))
    return metrics, changes


def audit(spec, read_text):
    """Check every declared theme and pair. Return anonymous aggregate metrics."""
    return _run(spec, read_text)[0]


def migration_diff(spec, read_text):
    """Return private, reversible edits only after validating the whole contract."""
    _need(isinstance(spec, dict) and "migration" in spec, "Missing migration")
    return _run(spec, read_text)[1]
