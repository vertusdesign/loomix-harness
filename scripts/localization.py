"""Review an explicit message matrix or declared native catalogs offline."""

import re
import unicodedata
from collections import Counter

from intake import read_local
from prose import PROTECTED
from workspace import digest, need, parse

LIMIT = 1024 * 1024
INVALID = "Check the localization file, schema, size and relative path"
LOCALE = re.compile(r"[a-z]{2,3}(?:-[a-z]{4})?(?:-(?:[a-z]{2}|[0-9]{3}))?", re.I | re.ASCII)
CATEGORIES = {"zero", "one", "two", "few", "many", "other"}
REVIEWS = {"language", "runtime", "layout", "accessibility"}
# Recognize a small, explicit subset. Leave nested MessageFormat to the native parser.
TOKEN = re.compile(
    r"(?P<named>\[[A-Z][A-Z_0-9.]*\]|\{\{[\w.-]+\}\}|\$?\{[\w.-]+(?:[:,!][^{}\n]{1,96})?\}|\$[a-zA-Z_]\w*|%%)"
    r"|%(?P<key>[1-9][0-9]*\$|\([\w.-]+\))?[-#+0,(]{0,8}[0-9]{0,8}(?:\.[0-9]+)?"
    r"(?:[tT][a-zA-Z]|(?:ll?|hh?|z)?[diouxXeEfFgGaAcCsSbB@])"
    r"|(?P<qt>%L?(?:n|[1-9][0-9]?)(?![0-9$!]))"
)
# A percent sign that ends a number, as in "20%.", "20 %," or "10%-20%". A conversion such as %-*d stays a format.
PERCENT = re.compile(
    r"(?:(?<=\d)|(?<=\d[ \u00a0\u202f]))%"
    r"(?![a-zA-Z_@(]|[-#+,$.*\d]+[diouxXeEfFgGaAcCsSbBnpqjlhztTLr@(])"
)
BREAKS = re.compile(r"\\[nrt]|[\n\r\t]")
PARAGRAPHS = re.compile(r"(?:\r?\n[ \t]*){2,}|\u2029")


def register(sub):
    parser = sub.add_parser("localization", allow_abbrev=False, help="Check a locale matrix offline")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--input", help="Root-relative path to a self-contained JSON matrix")
    group.add_argument("--catalogs", help="Read an explicit JSON manifest and its Apple or Android files")


def _check(condition):
    need(condition, INVALID)


def _fields(row, required, optional=()):
    fields = set(required.split())
    _check(isinstance(row, dict) and fields <= row.keys() <= fields | set(optional))


def _visible(value):
    return any(unicodedata.category(c)[0] not in "CZ" for c in value)


def _text(value, limit=128, allow_empty=False):
    _check(isinstance(value, str) and len(value) <= limit and "\0" not in value)
    _check(allow_empty or _visible(value))
    return unicodedata.normalize("NFC", value)


def _list(values, limit):
    _check(isinstance(values, list) and len(values) <= limit)
    unique = {_text(v) for v in values}
    _check(len(unique) == len(values))
    return unique


def _catalog(row):
    _check(LOCALE.fullmatch(_text(row["locale"])))
    forms = _list(row["cardinal"], 6)
    _check("other" in forms and forms <= CATEGORIES)
    _check(isinstance(row["messages"], dict) and len(row["messages"]) <= 1000)
    for key in row["messages"]:
        _text(key, 8192)


def _forms(value):
    return value if isinstance(value, dict) else {"other": value}


def _validate_forms(value, source=None):
    forms = _forms(value)
    _check(forms.keys() <= CATEGORIES)
    if source is not None and isinstance(value, dict):
        _check(forms.keys() == set(source["cardinal"]))
    for text in forms.values():
        _text(text, 8192, allow_empty=source is None)


def _validate(data):
    _fields(data, "version build source targets")
    _check(type(data["version"]) is int and data["version"] == 1)
    _text(data["build"])
    source = data["source"]
    _fields(source, "locale cardinal messages")
    _catalog(source)
    _check(source["messages"])
    for item in source["messages"].values():
        _fields(item, "context terms text")
        _text(item["context"], 1024)
        _list(item["terms"], 8)
        _validate_forms(item["text"], source)

    _check(isinstance(data["targets"], list) and 1 <= len(data["targets"]) <= 32)
    seen = set()
    for row in data["targets"]:
        _fields(row, "locale platform direction audience domain cardinal glossary messages review")
        _catalog(row)
        _check(re.fullmatch("[a-z][a-z0-9-]{0,31}", _text(row["platform"])))
        pair = row["locale"].lower(), row["platform"]
        _check(pair not in seen)
        seen.add(pair)
        _check(row["direction"] in ("ltr", "rtl"))
        _text(row["audience"], 512)
        _text(row["domain"], 512)
        for value in row["messages"].values():
            _validate_forms(value)
        _check(isinstance(row["glossary"], dict))
        for key, term in row["glossary"].items():
            _text(key)
            _fields(term, "register allowed avoid", ["match"])
            _check(term["register"] in ("neutral", "brand", "industry", "regional", "slang"))
            _check(term.get("match", "word") in ("word", "literal"))
            allowed = _list(term["allowed"], 16)
            _check(allowed and allowed.isdisjoint(_list(term["avoid"], 16)))
        review = row["review"]
        _fields(review, "", REVIEWS | {"usage", "watch", "bidi", "revision"})
        for name, ref in review.items():
            pattern = "[a-f0-9]{64}" if name == "revision" else "[A-Za-z0-9][A-Za-z0-9._-]{0,95}"
            _check(re.fullmatch(pattern, _text(ref)))


def _scan(text):
    named, ordered = Counter(), []

    def mask(match):
        if match["named"] or match["key"] or match["qt"]:
            named[match[0]] += 1
        else:
            ordered.append(match[0])
        return " "

    plain = TOKEN.sub(mask, text)
    signature = {
        "placeholder": (named, ordered),
        "markup": (PROTECTED["code"].findall(text), BREAKS.findall(text)),
        "paragraph": len(PARAGRAPHS.findall(text)),
        "link": Counter(PROTECTED["link"].findall(text)),
        "quantity": Counter(PROTECTED["quantity"].findall(plain)),
    }
    plain = PROTECTED["link"].sub(" ", PROTECTED["code"].sub(" ", plain))
    unsupported = bool(re.search(r"[{}]|%[\w(#+.-]", PERCENT.sub(" ", plain)))
    return signature, unicodedata.normalize("NFC", plain), unsupported, _unsafe_bidi(text)


def _unsafe_bidi(text):
    depth = 0
    for char in text:
        if "\u202a" <= char <= "\u202e" or (depth and char in "\r\n\u2029"):
            return True
        if "\u2066" <= char <= "\u2068":
            depth += 1
        elif char == "\u2069":
            depth -= 1
            if depth < 0:
                return True
    return depth != 0


def _matches(text, terms, literal):
    def word(char):
        return char.isalnum() or char == "_" or unicodedata.category(char).startswith("M")

    for phrase in terms:
        phrase = unicodedata.normalize("NFC", phrase)
        start = text.find(phrase)
        while start >= 0:
            end = start + len(phrase)
            if literal or ((not start or not word(text[start - 1]))
                           and (end == len(text) or not word(text[end]))):
                return True
            start = text.find(phrase, start + 1)
    return False


def _compare(original, translated, terms):
    if not _visible(translated):
        yield "empty"
        return
    before, source_text, original_unknown, original_bidi = original
    after, plain, unknown, unsafe = _scan(translated)
    if _visible(source_text) and not _visible(plain):
        yield "empty"
    if unknown or original_unknown:
        yield "unsupported_format"
    if original_bidi or unsafe:
        yield "bidi_controls"
    for name, expected in before.items():
        if expected != after[name]:
            yield name
    for term in terms:
        literal = term.get("match") == "literal"
        if not _matches(plain, term["allowed"], literal):
            yield "term_missing"
        if _matches(plain, term["avoid"], literal):
            yield "term_avoided"


def _review(data, files=None):
    source = data["source"]
    messages = source["messages"]
    concepts = {term for item in messages.values() for term in item["terms"]}
    originals = {
        key: {name: _scan(text) for name, text in _forms(item["text"]).items()}
        for key, item in messages.items()
    }
    shared = {}
    counts, revisions = Counter(), []
    missing_messages, issues, references = [], [], []

    def flag(code, message=None, form=None):
        counts[code] += 1
        # Missing review references in early locales must not hide a later untranslated key.
        group = references if code.startswith("review_") else issues
        if code == "missing_message":
            group = missing_messages
        if len(group) < 32:
            group.append(dict(code=code, target=index, message=message, form=form))

    for index, row in enumerate(data["targets"], 1):
        glossary = row["glossary"]
        translated = row["messages"]
        required = REVIEWS.copy()
        if row["platform"] in ("wff", "watch", "watchos", "wearos"):
            required.add("watch")
        if row["direction"] == "rtl":
            required.add("bidi")
        if any(term["register"] != "neutral" for term in glossary.values()):
            required.add("usage")
        scope = tuple(_text(row[k], 512).strip().casefold() for k in ("locale", "domain", "audience"))
        for name, term in glossary.items():
            rule = (term["register"], term.get("match", "word"),
                    _list(term["allowed"], 16), _list(term["avoid"], 16))
            if shared.setdefault((scope, name), rule) != rule:
                flag("term_conflict")
        for _ in concepts - glossary.keys():
            flag("missing_term")
        for _ in glossary.keys() - concepts:
            flag("extra_term")
        for _ in translated.keys() - messages.keys():
            flag("extra_message")
        for number, (key, item) in enumerate(messages.items(), 1):
            if key not in translated:
                flag("missing_message", number)
                continue
            original = originals[key]
            forms = _forms(translated[key])
            plural = isinstance(item["text"], dict)
            if plural != isinstance(translated[key], dict) or (
                plural and forms.keys() != set(row["cardinal"])
            ):
                flag("plural", number)
            terms = [glossary[t] for t in item["terms"] if t in glossary]
            for form, text in forms.items():
                if any(unicodedata.bidirectional(c) in ("AL", "R", "RLI") for c in text):
                    required.add("bidi")
                for issue in _compare(original.get(form, original["other"]), text, terms):
                    flag(issue, number, form if plural else None)

        review = row["review"]
        target = {k: v for k, v in row.items() if k != "review"}
        binding = [data["version"], data["build"], source, target]
        if files:
            binding.extend([files[0], files[index]])
        revisions.append(digest(binding))
        if review and review.get("revision") != revisions[-1]:
            flag("stale_review")
        for missing in sorted(required - review.keys()):
            flag("review_" + missing)

    return dict(
        attention=bool(counts), targets=len(revisions), messages=len(messages),
        counts=dict(counts), findings=(missing_messages + issues + references)[:32], revisions=revisions,
        scope="Declared resources and review references only. Verify meaning and the actual build.",
    )


def command(root, a):
    try:
        manifest = getattr(a, "catalogs", None)
        data = parse(read_local(root, manifest if manifest is not None else a.input, LIMIT).decode("utf-8-sig"))
        files = None
        if manifest is not None:
            from catalogs import import_catalogs

            files = import_catalogs(root, data)
        _validate(data)
        return _review(data, files)
    except (OSError, ValueError, RecursionError):
        raise ValueError(INVALID) from None
