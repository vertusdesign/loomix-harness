"""Load a bounded subset of explicitly listed native resources into the locale matrix."""

import hashlib
import re
import unicodedata
from xml.etree import ElementTree as ET

from intake import read_local
from workspace import need, parse

FILE = 1024 * 1024
TOTAL = 16 * FILE
PLIST = '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">'
STRINGS = re.compile(r'\s+|//[^\r\n]*|/\*.*?\*/|"(?:[^"\\\r\n]|\\[^\r\n])*"|[=;]', re.S)


def _check(ok):
    need(ok, "Invalid or unsupported native catalog")


def _put(items, key, value):
    _check(key and key not in items and len(items) < 1000)
    items[key] = value


def _unescape(text, android=False):
    simple = {"n": "\n", "r": "\r", "t": "\t", "\\": "\\", '"': '"', "'": "'"}
    if android:
        simple.update({"?": "?", "@": "@"})

    def replace(match):
        code = match[0][1:]
        if code in simple:
            return simple[code]
        _check(len(code) == 5 and code.startswith("u" if android else "U"))
        return chr(int(code[1:], 16))

    value = re.sub(r"\\(?:[Uu][0-9A-Fa-f]{4}|.|\Z)", replace, text, flags=re.S)
    # Merge adjacent UTF-16 surrogate escapes and reject unpaired halves.
    return value.encode("utf-16-le", "surrogatepass").decode("utf-16-le")


def _strings(text):
    items, tokens = {}, []
    pos = 0
    while pos < len(text):
        match = STRINGS.match(text, pos)
        _check(match)
        pos = match.end()
        token = match[0]
        if token.startswith("/") or token.isspace():
            continue
        tokens.append(token)
        if len(tokens) == 4:
            key, equal, value, end = tokens
            _check(key.startswith('"') and equal == "=" and value.startswith('"') and end == ";")
            _put(items, _unescape(key[1:-1]), _unescape(value[1:-1]))
            tokens.clear()
    _check(not tokens)
    return items


class _Tree(ET.TreeBuilder):
    def start_ns(self, prefix, uri):
        # Prevent oversized namespace names from expanding on every child tag.
        _check(len(uri) <= 256)


def _xml(text, plist=False):
    # Decode once before inspecting the prolog. Only the inert Apple header is allowed.
    text = re.sub(r"""\A<\?xml\s+version=(["'])1\.0\1(?:\s+encoding=(["'])(?i:utf-8)\2)?\s*\?>""", "", text)
    text = text.lstrip()
    if plist and text.startswith(PLIST):
        text = text[len(PLIST):]
    _check(text.count("<") <= 50000 and not re.search(r"<\?|<!(?!--|\[CDATA\[)", text))
    try:
        return ET.fromstring(text, parser=ET.XMLParser(target=_Tree()))
    except ET.ParseError:
        raise ValueError("Invalid XML") from None


def _children(node):
    _check(not (node.text or "").strip() and all(not (child.tail or "").strip() for child in node))
    return list(node)


def _leaf(node):
    _check(len(node) == 0)
    return node.text or ""


def _plist_dict(node):
    _check(node.tag == "dict" and not node.attrib)
    children = _children(node)
    _check(len(children) % 2 == 0)
    result = {}
    for key, value in zip(children[::2], children[1::2]):
        _check(key.tag == "key" and not key.attrib and not value.attrib and value.tag in ("dict", "string"))
        _put(result, _leaf(key), value if value.tag == "dict" else _leaf(value))
    return result


def _stringsdict(text, types):
    tree = _xml(text, plist=True)
    _check(tree.tag == "plist" and tree.attrib == {"version": "1.0"} and len(_children(tree)) == 1)
    items = {}
    for key, entry in _plist_dict(tree[0]).items():
        _check(isinstance(entry, ET.Element))
        parts = _plist_dict(entry)
        pattern = parts.pop("NSStringLocalizedFormatKey", None)
        _check(isinstance(pattern, str) and len(pattern) <= 8192)
        match = re.fullmatch(r"([^%]*)%#@(\w+)@([^%]*)", pattern)
        _check(match and set(parts) == {match[2]} and isinstance(parts[match[2]], ET.Element))
        forms = _plist_dict(parts[match[2]])
        _check(forms.pop("NSStringFormatSpecTypeKey", None) == "NSStringPluralRuleType")
        kind = forms.pop("NSStringFormatValueTypeKey", None)
        _check(isinstance(kind, str) and re.fullmatch(r"(?:ll?|hh?|z)?[diu]", kind))
        _check(types.setdefault(key, kind) == kind and len(forms) <= 6)
        _check(all(isinstance(s, str) for s in forms.values()))
        items[key] = {name: match[1] + value + match[3] for name, value in forms.items()}
    return items


def _android_value(node):
    value = _leaf(node).strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        value = value[1:-1]
    else:
        _check(not value.startswith(("@", "?")))
        value = re.sub(r"[ \t\r\n]+", " ", value)
    return _unescape(value, android=True)


def _android(text):
    tree = _xml(text)
    _check(tree.tag == "resources" and not tree.attrib)
    items = {}
    for node in _children(tree):
        _check(node.tag in ("string", "plurals") and node.attrib.keys() <= {"name", "translatable"})
        flag = node.get("translatable", "true")
        _check(flag in ("true", "false"))
        if node.tag == "string":
            value = _android_value(node)
        else:
            value = {}
            for item in _children(node):
                _check(item.tag == "item" and item.attrib.keys() == {"quantity"})
                _put(value, item.get("quantity"), _android_value(item))
        _put(items, node.get("name"), value if flag == "true" else None)
    return {key: value for key, value in items.items() if value is not None}


def _unit(entry, source):
    _check(isinstance(entry, dict) and entry.keys() == {"stringUnit"})
    unit = entry["stringUnit"]
    _check(isinstance(unit, dict) and unit.keys() == {"value", "state"} and isinstance(unit["value"], str))
    _check(unit["state"] in ("translated", "needs_review", "new", "stale"))
    return unit["value"] if source or unit["state"] == "translated" else None


def _xcstrings(text, rows):
    catalog = parse(text)
    _check(isinstance(catalog, dict) and catalog.keys() == {"strings", "version", "sourceLanguage"})
    _check(catalog["version"] == "1.0" and isinstance(catalog["sourceLanguage"], str))
    source = catalog["sourceLanguage"].lower()
    locales = [row["locale"].lower() for row in rows]
    _check(source == locales[0] and source not in locales[1:])
    strings = catalog["strings"]
    _check(isinstance(strings, dict) and len(strings) <= 1000)
    for key, entry in strings.items():
        _check(isinstance(entry, dict) and entry.keys() <= {
            "comment", "isCommentAutoGenerated", "extractionState", "shouldTranslate", "localizations"
        })
        _check(type(entry.get("shouldTranslate", True)) is bool)
        if not entry.get("shouldTranslate", True):
            continue
        local = entry.get("localizations", {})
        _check(isinstance(local, dict))
        by_locale = {name.lower(): item for name, item in local.items()}
        _check(len(by_locale) == len(local))
        for index, (row, lang) in enumerate(zip(rows, locales)):
            if lang not in by_locale:
                if index == 0:
                    row["messages"][key] = key
                continue
            item = by_locale[lang]
            _check(isinstance(item, dict))
            if item.keys() == {"variations"}:
                variants = item["variations"]
                _check(isinstance(variants, dict) and variants.keys() == {"plural"})
                _check(isinstance(variants["plural"], dict))
                forms = {name: _unit(form, index == 0) for name, form in variants["plural"].items()}
                row["messages"][key] = {k: v for k, v in forms.items() if v is not None}
            else:
                value = _unit(item, index == 0)
                if value is not None:
                    row["messages"][key] = value
        # Xcode keeps an entry for a blank label. Without any visible text there is nothing to translate.
        if not key.strip() and not any(str(row["messages"].get(key, "")).strip() for row in rows):
            for row in rows:
                row["messages"].pop(key, None)


def _load(root, rows):
    seen, types, files = set(), {}, []
    remaining = TOTAL
    family = None
    for row in rows:
        paths = row.pop("files", None)
        _check(isinstance(paths, list) and 1 <= len(paths) <= 8)
        inputs = []
        for path in paths:
            _check(isinstance(path, str) and 0 < len(path) <= 1024)
            name = unicodedata.normalize("NFC", path).casefold()
            _check(name not in seen)
            seen.add(name)
            kind = "android" if path.split("/")[-1] == "strings.xml" else "apple"
            _check(kind == "android" or path.endswith((".strings", ".stringsdict", ".xcstrings")))
            _check(family is None or kind == family)
            family = kind
            shared = path.endswith(".xcstrings")
            if shared:
                _check(row is rows[0] and len(paths) == 1 and all("files" not in r for r in rows[1:]))
            raw = read_local(root, path, min(remaining, 4 * FILE if shared else FILE))
            remaining -= len(raw)
            inputs.append((path, hashlib.sha256(raw).hexdigest()))
            utf16 = path.endswith(".strings") and raw.startswith((b"\xff\xfe", b"\xfe\xff"))
            text = raw.decode("utf-16" if utf16 else "utf-8-sig")
            _check("\0" not in text)
            if shared:
                _xcstrings(text, rows)
                return [inputs] * len(rows)
            if kind == "android":
                items = _android(text)
            elif path.endswith(".stringsdict"):
                items = _stringsdict(text, types)
            else:
                items = _strings(text)
            for key, value in items.items():
                _put(row["messages"], key, value)
        files.append(inputs)
    return files


def import_catalogs(root, data):
    """Expand only a caller-selected manifest. Bind each review to the exact inputs it used."""
    _check(isinstance(data, dict) and data.keys() == {"version", "build", "source", "targets"})
    _check(isinstance(data["targets"], list) and 1 <= len(data["targets"]) <= 32)
    rows = [data["source"], *data["targets"]]
    for row in rows:
        _check(isinstance(row, dict) and "messages" not in row)
        _check(isinstance(row.get("locale"), str) and len(row["locale"]) <= 128)
        row["messages"] = {}
    notes = rows[0].pop("notes", {})
    _check(isinstance(notes, dict))
    files = _load(root, rows)
    source = rows[0]["messages"]
    _check(notes.keys() <= source.keys())
    for key, text in source.items():
        note = notes.get(key, {"context": key[:1024], "terms": []})
        _check(isinstance(note, dict) and note.keys() == {"context", "terms"})
        source[key] = dict(note, text=text)
    return files
