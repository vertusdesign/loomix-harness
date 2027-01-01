"""Read-only checks on an explicitly supplied draft packet. No mail transport."""

from collections import Counter
from hashlib import sha256
import re
import unicodedata

from intake import FILE, TOTAL, read_local
from workspace import digest, need, parse, printable

INVALID = "Check the outreach packet, evidence and local attachments"
DRAFT = "recipient subject body evidence attachments reviewed_sha256"
STOPS = ("suppressed", "replied", "opted_out")
PLACEHOLDER = re.compile(
    r"[{}]|<[^>\n]{1,128}>|\$(?!\d)\w*[a-z_]\w*|"
    r"%(?:\(\w+\))?[sdfi]\b|%\w+%|\*\|\w+\|\*|\b(?:TODO|TBD|FIXME|XXX|INSERT NAME)\b", re.I
)
BRACKET = re.compile(r"\[[^\]\n]{1,128}\]")


def register(sub):
    parser = sub.add_parser("outreach", allow_abbrev=False, help="Check local outreach drafts offline")
    parser.add_argument("--input", required=True, help="Local JSON, see references/outreach.md")


def _fields(item, names):
    need(type(item) is dict and item.keys() == set(names.split()), INVALID)


def _rows(items, bound):
    need(type(items) is list and len(items) <= bound, INVALID)
    return items


def _text(value, bound, multiline=False):
    need(type(value) is str and 0 < len(value) <= bound
         and printable(value.replace("\n", "") if multiline else value), INVALID)
    return value


def _address(value):
    # A narrow mailbox format. No display names, address lists or provider-specific aliases.
    need(_text(value, 254).isascii(), INVALID)
    local, _, domain = value.strip(" ").lower().partition("@")
    need(re.fullmatch(r"[a-z0-9_+.-]{1,64}", local) and ".." not in local
         and not local.startswith(".") and not local.endswith(".") and "." in domain
         and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
                 for part in domain.split(".")), INVALID)
    return local + "@" + domain


def _key(value):
    need(type(value) is str and re.fullmatch("[a-z][a-z0-9_-]{0,39}", value), INVALID)
    return value


def _fields_left(text, code, number, flag):
    # Joiners are invisible and must not hide a template field.
    text = re.sub("[\u200c\u200d]", "", unicodedata.normalize("NFKC", text))
    if PLACEHOLDER.search(text):
        flag(code, number)
    elif BRACKET.search(text):
        flag(code, number, confirmable=True)


def _evidence(draft, sources, recipient, flag):
    subject = _text(draft["subject"], 200)
    body = _text(draft["body"], 16000, multiline=True)
    lines = [subject] + [s for s in body.split("\n") if s.strip()]
    evidence = _rows(draft["evidence"], 128)
    need(len(lines) <= 128, INVALID)
    if len(lines) != len(evidence):
        flag("unmapped-lines")
    for number, line in enumerate(lines, 1):
        _fields_left(line, "placeholder", number, flag)

    used = {}
    personal = False
    for number, row in enumerate(evidence, 1):
        if row == {"kind": "copy"}:
            continue
        _fields(row, "kind source")
        need(row["kind"] in ("personal", "fact"), INVALID)
        key = _key(row["source"])
        if key not in sources:
            flag("missing-source", number)
            continue
        source = used[key] = sources[key]
        _fields_left(source["reference"], "source-placeholder", number, flag)
        if row["kind"] == "personal":
            personal = True
            if source["recipient"] is None or _address(source["recipient"]) != recipient:
                flag("wrong-recipient", number)
        elif source["recipient"] is not None:
            flag("personal-source-as-fact", number)
        if number <= len(lines) and lines[number - 1] not in source["excerpt"].split("\n"):
            flag("unsupported-line", number)
    if not personal:
        flag("no-personal-evidence")
    return used


def _check(root, folder, packet):
    _fields(packet, "drafts sources " + " ".join(STOPS))
    stops = {key: {_address(a) for a in _rows(packet[key], 4096)} for key in STOPS}
    sources = packet["sources"]
    need(type(sources) is dict and len(sources) <= 256, INVALID)
    for key, source in sources.items():
        _key(key)
        _fields(source, "reference recipient excerpt")
        _text(source["reference"], 200)
        _text(source["excerpt"], 4000, multiline=True)
        if source["recipient"] is not None:
            _address(source["recipient"])

    drafts = _rows(packet["drafts"], 64)
    need(drafts, INVALID)
    for draft in drafts:
        _fields(draft, DRAFT)
    recipients = [_address(draft["recipient"]) for draft in drafts]
    counts = Counter(recipients)
    remaining = TOTAL
    reports, attention = [], []
    for index, (draft, recipient) in enumerate(zip(drafts, recipients), 1):
        brackets = []

        def flag(code, line=None, confirmable=False):
            finding = dict(draft=index, code=code)
            if line is not None:
                finding["line"] = line
            attention.append(finding)
            if confirmable:
                brackets.append(finding)

        start = len(attention)
        for reason, addresses in stops.items():
            if recipient in addresses:
                flag(reason)
        if counts[recipient] > 1:
            flag("duplicate-recipient")
        stop = len(attention) > start
        used = _evidence(draft, sources, recipient, flag)

        files, seen = [], set()
        for name in _rows(draft["attachments"], 8):
            need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,119}", _text(name, 120))
                 and name.lower() not in seen, INVALID)
            seen.add(name.lower())
            data = read_local(root, folder + "attachments/" + name, min(FILE, remaining))
            need(data, INVALID)
            remaining -= len(data)
            files.append(sha256(data).hexdigest())

        # Bind the exact strings, evidence, ordered filenames and bytes. Recheck stops separately.
        message = {k: v for k, v in draft.items() if k != "reviewed_sha256"}
        revision = digest(["outreach-1", message, used, files])
        prior = draft["reviewed_sha256"]
        need(prior is None or type(prior) is str and re.fullmatch("[0-9a-f]{64}", prior), INVALID)
        if prior != revision:
            flag("review-needed" if prior is None else "review-changed")
        else:  # A person approved exactly these words. Square brackets can be ordinary text.
            attention[start:] = [row for row in attention[start:] if row not in brackets]
        reports.append(dict(draft=index, sha256=revision, stop=stop,
                            review_matches=prior == revision and len(attention) == start))
    return dict(drafts=reports, attention=attention, authorizes_action=False)


def command(root, a):
    try:
        packet = parse(read_local(root, a.input, 256 * 1024).decode("utf-8-sig"))
        folder, separator, _ = a.input.rpartition("/")
        return _check(root, folder + separator, packet)
    except (ValueError, OSError, RecursionError):
        raise ValueError(INVALID) from None
