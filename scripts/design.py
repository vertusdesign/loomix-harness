"""Offline comparison of declared UI flows with local keyboard observations."""

import json
import re


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _label(text, where):
    _require(isinstance(text, str) and 1 <= len(text) <= 240 and text.isprintable()
             and text.strip() == text, where + ": expected short text")
    return text


def _id(value):
    _require(isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,63}", value),
             "Expected a UI identifier")
    return value


def _fields(value, fields, where):
    _require(type(value) is dict and value.keys() == set(fields.split()),
             where + ": missing or unexpected fields")


def _mapping(value, where):
    _require(type(value) is dict and 0 < len(value) <= 128, where + ": expected 1–128 entries")
    for name in value:
        _id(name)
    return value.items()


def _items(value, where, limit=128):
    _require(type(value) is list and 0 < len(value) <= limit, where + ": invalid list")
    return value


def _ids(value, where):
    result = {_id(s) for s in _items(value, where)}
    _require(len(result) == len(value), where + ": duplicate ID")
    return result


def _unique(pairs):
    obj = dict(pairs)
    _require(len(obj) == len(pairs), "Duplicate JSON key in UI file")
    return obj


def _read(read_text, spec, key):
    path = _label(spec[key], key)
    try:
        text = read_text(path)
        _require(isinstance(text, str), "Expected text")
        return json.loads(text, object_pairs_hook=_unique)
    except (OSError, KeyError, ValueError, RecursionError):
        raise ValueError("Missing or malformed UI " + key) from None


def _catalog(data):
    _fields(data, "tokens primitives blocks templates", "catalog")
    tokens = _ids(data["tokens"], "tokens")
    for _, primitive in _mapping(data["primitives"], "primitives"):
        _fields(primitive, "token role", "primitive")
        _require(_id(primitive["token"]) in tokens, "Unknown design token")
        _id(primitive["role"])
    for _, allowed in _mapping(data["blocks"], "blocks"):
        _require(_ids(allowed, "block") <= data["primitives"].keys(), "Unknown primitive")
    for _, template in _mapping(data["templates"], "templates"):
        for _, allowed in _mapping(template, "template"):
            _require(_ids(allowed, "slot") <= data["blocks"].keys(), "Unknown block")


def _controls(screen, catalog):
    template = _id(screen["template"])
    _require(template in catalog["templates"], "Unknown template")
    slots = catalog["templates"][template]
    _require(type(screen["slots"]) is dict and screen["slots"].keys() == slots.keys(),
             "Missing or unexpected template slot")
    controls = {}
    for slot, instances in screen["slots"].items():
        for instance in _items(instances, "slot"):
            _fields(instance, "block controls", slot)
            block = _id(instance["block"])
            _require(block in slots[slot], "Block forbidden in slot " + slot)
            for key, item in _mapping(instance["controls"], block):
                _fields(item, "primitive name", key)
                primitive = _id(item["primitive"])
                _require(primitive in catalog["blocks"][block], "Primitive forbidden in " + block)
                _require(key not in controls, "Duplicate control " + key)
                controls[key] = {
                    "slot": slot, "block": block, "primitive": primitive,
                    "name": _label(item["name"], key), **catalog["primitives"][primitive],
                }
    return controls


def _can_reach(graph, targets):
    seen = set(targets)
    while True:
        more = {s for s, successors in graph.items() if successors & seen} - seen
        if not more:
            return seen
        seen.update(more)


def _screen(screen, catalog, frames):
    _fields(screen, "id job template slots states omitted", "screen")
    name = _id(screen["id"])
    _label(screen["job"], "job")
    controls = _controls(screen, catalog)
    states, omitted = screen["states"], screen["omitted"]
    _mapping(states, "states")
    _require("ready" in states and "exit" not in states, "Need ready. Reserve exit for leaving")
    missing = {"loading", "empty", "error", "success"} - states.keys()
    _require(type(omitted) is dict and omitted.keys() == missing, "Explain omitted UI states")
    for why in omitted.values():
        _label(why, "omitted")
    graph = {}
    used = set()
    for state, route in states.items():
        steps = {}
        for pair in _items(route, state):
            _require(type(pair) is list and len(pair) == 2, "Expected control and outcome")
            key, target = map(_id, pair)
            _require(key in controls and key not in steps, state + ": unknown or repeated control")
            _require(target == "exit" or target in states, state + ": unknown outcome")
            steps[key] = target
        used.update(steps)
        graph[state] = set(steps.values())
        frames[name, state] = {
            "screen": name, "state": state, "template": screen["template"],
            "keys": [{"id": k, "to": v, **controls[k]} for k, v in steps.items()],
        }
    _require(used == controls.keys(), name + ": untested control")
    _require(states.keys() <= _can_reach(graph, {"exit"}), name + ": trapped state")
    if "error" in graph:
        _require("error" in _can_reach(graph, {"ready", "success"}), name + ": no recovery")
    return name


def _dimension(value):
    return type(value) is int and 0 < value <= 32768


def _sample(row, frames, widths, seen):
    _fields(row, "screen state width viewport height content keys", "UI sample")
    frame = _id(row["screen"]), _id(row["state"])
    width = row["width"]
    _require(frame in frames and _dimension(width) and width in widths, "Unexpected UI sample")
    where = "/".join(frame) + " @" + str(width)
    _require((frame, width) not in seen, where + ": duplicate sample")
    viewport, height, content = row["viewport"], row["height"], row["content"]
    _require(all(map(_dimension, (viewport, height, content))) and viewport <= width
             and content == viewport, where + ": invalid geometry or horizontal overflow")
    seen[frame, width] = viewport
    keys = _items(row["keys"], where)
    expected = frames[frame]["keys"]
    _require(len(keys) == len(expected), where + ": incomplete keyboard route")
    for observed, step in zip(keys, expected):
        at = where + "/" + step["id"]
        _fields(observed, "id primitive role name rect focusVisible hit to", at)
        for field in ("id", "primitive", "role", "name", "to"):
            _require(observed[field] == step[field], at + ": different " + field)
        _require(observed["focusVisible"] is True and observed["hit"] is True,
                 at + ": invisible focus or obstructed control")
        rect = observed["rect"]
        _require(type(rect) is list and len(rect) == 4 and
                 all(type(v) in (int, float) and 0 <= v <= 32768 for v in rect),
                 at + ": invalid control rectangle")
        x, y, w, h = rect
        _require(w > 0 and h > 0 and x + w <= viewport and y + h <= height,
                 at + ": clipped or empty control")


def audit(spec, read_text) -> dict:
    """Validate coverage and consistency. Local observations are not authenticated."""
    _fields(spec, "platform widths catalog storyboard observations", "design")
    platform = spec["platform"]
    _require(platform in ("web", "native"), "Unsupported platform")
    widths = _items(spec["widths"], "widths", 16)
    _require(all(map(_dimension, widths)) and len(set(widths)) == len(widths) >= 2,
             "Expected at least two distinct UI widths")
    if platform == "web":
        _require(min(widths) <= 480 and max(widths) >= 768, "Need narrow and wide web captures")
    catalog = _read(read_text, spec, "catalog")
    _catalog(catalog)
    frames, names = {}, set()
    for screen in _items(_read(read_text, spec, "storyboard"), "storyboard", 64):
        name = _screen(screen, catalog, frames)
        _require(name not in names, "Duplicate screen")
        names.add(name)
        _require(len(frames) * len(widths) <= 4096, "More than 4096 UI samples")
    evidence = _read(read_text, spec, "observations")
    _fields(evidence, "source samples", "observations")
    source = evidence["source"]
    _require(source in ("fixture", "browser" if platform == "web" else "native"),
             "Missing observation source or mismatched platform")
    seen = {}
    for row in _items(evidence["samples"], "samples", 4096):
        _sample(row, frames, widths, seen)
    for frame in frames:
        for width in widths:
            _require((frame, width) in seen, "Missing " + "/".join(frame) + " @" + str(width))
        _require(seen[frame, min(widths)] < seen[frame, max(widths)],
                 "/".join(frame) + ": no increase in usable width")
        # Keep accessible labels in the local inputs, outside the shared index.
        for step in frames[frame]["keys"]:
            del step["name"]
    return {
        "platform": platform, "source": source, "screens": len(names), "states": len(frames),
        "widths": sorted(widths), "observations": len(seen),
        "storyboard": [frames[k] for k in sorted(frames)],
    }
