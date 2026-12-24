"""Inspect Yamleer screen trees offline. Only the optional CLI needs PyYAML."""

import argparse
import json
import math
from pathlib import Path
import re
import sys


LIMIT = 1024 * 1024
ID = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]{0,63}")
LINK = re.compile(r"/screens/([a-zA-Z][a-zA-Z0-9_-]{0,63})\.html")


def _need(valid, reason):
    if not valid:
        raise ValueError(reason)


def _key(value):
    _need(isinstance(value, str) and ID.fullmatch(value), "Invalid Yamleer identifier")
    return value


def _map(obj, minimum=0):
    _need(type(obj) is dict and minimum <= len(obj) <= 256, "Expected a Yamleer mapping")
    for k in obj:
        _key(k)
    return obj.items()


def _names(seq):
    _need(type(seq) is list and len(seq) <= 256, "Expected a vocabulary list")
    result = {_key(key) for key in seq}
    _need(len(result) == len(seq), "Repeated vocabulary entry")
    return result


def _unique(pairs):
    data = dict(pairs)
    _need(len(data) == len(pairs), "Duplicate JSON key")
    return data


def _read(name, read_text):
    _need(type(name) is str and name and name.strip() == name, "Expected a relative file name")
    try:
        text = read_text(name)
        _need(type(text) is str and len(text.encode()) <= LIMIT, "Invalid Yamleer file")
        return json.loads(text, object_pairs_hook=_unique)
    except (OSError, KeyError, ValueError, RecursionError):
        raise ValueError("Missing, oversized or invalid Yamleer JSON") from None


def _catalog(data):
    _need(type(data) is dict and data.keys() == {"templates", "blocks", "primitives"},
          "Check Yamleer vocabulary")
    primitives = _names(data["primitives"])
    blocks = data["blocks"]

    def slots(mapping, minimum=0):
        for _, allowed in _map(mapping, minimum):
            _need(allowed and _names(allowed) <= blocks.keys(), "Unknown slot block")

    for _, block in _map(blocks, 1):
        _need(type(block) is dict and block.keys() <= {"slots", "fields"}, "Unknown block rule")
        slots(block.get("slots", {}))
        for field, allowed in _map(block.get("fields", {})):
            _need(field not in ("block", "template", "slots", "href", "primitive") and
                  allowed and _names(allowed) <= primitives, "Invalid primitive field")
    for _, template in _map(data["templates"], 1):
        slots(template, 1)


def _frame(screen, doc, catalog, screens, totals):
    _need(type(doc) is dict and doc.keys() == {"template", "slots"}, "Expected a Yamleer screen")
    template = _key(doc["template"])
    _need(template in catalog["templates"], "Unknown screen template")
    nodes, links = [], []

    def attributes(key, value):
        _need(key not in ("block", "slots", "primitive", "template", "style") and
              type(value) in (str, int, float, bool, type(None)) and
              (type(value) is not float or math.isfinite(value)), "Unsupported Yamleer attribute")
        if key == "href":
            target = LINK.fullmatch(value) if isinstance(value, str) else None
            _need(target and target[1] in screens, "Unresolved Yamleer screen link")
            links.append(target[1])

    def walk(slots, rules, prefix="", depth=0):
        _need(depth <= 20, "Yamleer slot nesting exceeds 20")
        for slot, content in sorted(_map(slots)):
            _need(slot in rules, "Unexpected Yamleer slot")
            for i, obj in enumerate(content if type(content) is list else [content]):
                totals["blocks"] += 1
                _need(totals["blocks"] <= 4096, "More than 4096 Yamleer blocks")
                _need(type(obj) is dict and _key(obj.get("block")) in rules[slot],
                      "Block not allowed in this slot")
                block = obj["block"]
                fields = catalog["blocks"][block].get("fields", {})
                path = prefix + slot + "[" + str(i) + "]"
                found = {}
                nodes.append({"path": path, "block": block, "fields": found})
                for key, item in sorted(_map(obj)):
                    if key in ("block", "slots"):
                        continue
                    if key in fields:
                        _need(type(item) is dict and _key(item.get("primitive")) in fields[key],
                              "Primitive not allowed in this field")
                        found[key] = item["primitive"]
                        totals["primitives"] += 1
                        _need(totals["primitives"] <= 8192, "Too many Yamleer primitives")
                        for attr, value in _map(item):
                            if attr != "primitive":
                                attributes(attr, value)
                    else:
                        attributes(key, item)
                if "slots" in obj:
                    walk(obj["slots"], catalog["blocks"][block].get("slots", {}),
                         path + ".", depth + 1)

    walk(doc["slots"], catalog["templates"][template])
    _need(nodes, "Empty Yamleer screen")
    totals["links"] += len(links)
    return {"id": screen, "template": template, "blocks": nodes, "links": links}


def audit(spec, read_text) -> dict:
    """Check structural vocabulary, placement and local links, without rendering."""
    _need(type(spec) is dict and spec.keys() == {"catalog", "screens"}, "Check Yamleer settings")
    screens = spec["screens"]
    _map(screens, 1)
    _need(len(screens) <= 64, "More than 64 Yamleer screens")
    catalog = _read(spec["catalog"], read_text)
    _catalog(catalog)
    totals = dict(screens=len(screens), blocks=0, primitives=0, links=0)
    totals["storyboard"] = [
        _frame(name, _read(screens[name], read_text), catalog, screens, totals)
        for name in sorted(screens)
    ]
    return totals


def convert_yaml(raw):
    """Consume parser events only. No YAML object construction or implicit YAML 1.1 booleans."""
    _need(len(raw) <= LIMIT, "YAML exceeds 1 MiB")
    import yaml
    from yaml import events as e

    def decode():
        stream = iter(yaml.parse(raw.decode("utf-8-sig"), Loader=yaml.BaseLoader))
        _need(isinstance(next(stream), e.StreamStartEvent), "Missing stream")
        start = next(stream)
        _need(isinstance(start, e.DocumentStartEvent) and not start.tags and not start.version,
              "Expected one document without directives")
        count = 0

        def check(event, depth):
            nonlocal count
            count += 1
            _need(count <= 50000 and depth <= 40, "YAML structure too large")
            _need(not isinstance(event, e.AliasEvent) and event.tag is None and event.anchor is None,
                  "Tags, anchors and aliases are forbidden")

        def node(event, depth=0):
            check(event, depth)
            if isinstance(event, e.ScalarEvent):
                value = event.value
                if event.style is None:
                    if value in ("", "~", "null"):
                        return None
                    if value in ("true", "false"):
                        return value == "true"
                    if re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?", value):
                        _need(len(value) <= 128, "YAML number too long")
                        number = json.loads(value)
                        _need(math.isfinite(number), "Nonfinite YAML number")
                        return number
                return value
            if isinstance(event, e.SequenceStartEvent):
                values = []
                for item in stream:
                    if isinstance(item, e.SequenceEndEvent):
                        return values
                    values.append(node(item, depth + 1))
            if isinstance(event, e.MappingStartEvent):
                obj = {}
                for key in stream:
                    if isinstance(key, e.MappingEndEvent):
                        return obj
                    _need(isinstance(key, e.ScalarEvent), "Expected string keys")
                    check(key, depth + 1)
                    _need(key.value and key.value != "<<" and key.value not in obj,
                          "Empty, duplicate or merge key")
                    obj[key.value] = node(next(stream), depth + 1)
            raise ValueError("Malformed YAML structure")

        data = node(next(stream))
        _need(isinstance(next(stream), e.DocumentEndEvent)
              and isinstance(next(stream), e.StreamEndEvent), "Expected one YAML document")
        return data

    try:
        return decode()
    except (yaml.YAMLError, StopIteration, UnicodeError, RecursionError):
        raise ValueError("Invalid YAML data") from None


def main():
    parser = argparse.ArgumentParser(description="Convert one local YAML file to JSON on stdout")
    parser.add_argument("file", type=Path)
    path = parser.parse_args().file
    try:
        _need(not path.is_symlink() and path.is_file(), "Expected a regular file")
        with path.open("rb") as stream:
            data = convert_yaml(stream.read(LIMIT + 1))
        result = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
        _need(len(result) <= LIMIT, "JSON exceeds 1 MiB")
        sys.stdout.buffer.write(result + b"\n")
    except ImportError:
        print("YAML conversion needs PyYAML in this interpreter", file=sys.stderr)
        return 2
    except (ValueError, OSError):
        print("Invalid, unsafe or oversized YAML input", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
