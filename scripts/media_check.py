"""Compare delivery requirements with a private report and optional local file bytes."""

from hashlib import sha256
import re
import stat

from intake import read_local
from workspace import Stated, need, parse, safe

LIMIT = 64 * 1024 * 1024


def register(sub):
    p = sub.add_parser("media-check", allow_abbrev=False, help="Compare video export measurements")
    p.add_argument("--input", required=True)
    p.add_argument("--file", help="Also compare the digest and size of a local export up to 64 MiB")


def number(value, low=1, high=10**12):
    return type(value) is int and low <= value <= high


def pair(value, low=1, high=10**12):
    return isinstance(value, list) and len(value) == 2 and all(number(n, low, high) for n in value)


def interval(value, low, high):
    return pair(value, low, high) and value[0] <= value[1]


def check(data, content=None):
    need(isinstance(data, dict) and data.keys() == {"targets", "measured"}, "Check report")
    t, m = data["targets"], data["measured"]
    common = {"width", "height", "fps", "duration_ms", "audio", "loudness_tenths"}
    need(isinstance(t, dict) and t.keys() == common | {"max_bytes", "max_peak_tenths"}
         and isinstance(m, dict) and m.keys() == common | {"bytes", "peak_tenths", "sha256"}, "Check fields")
    need(number(t["width"]) and number(t["height"]) and pair(t["fps"]) and number(t["max_bytes"])
         and interval(t["duration_ms"], 1, 10**12) and type(t["audio"]) is bool, "Check video targets")
    loud, peak = t["loudness_tenths"], t["max_peak_tenths"]
    need(loud is None or (t["audio"] and interval(loud, -2000, 1000)), "Check loudness limits")
    need(peak is None or (t["audio"] and number(peak, -2000, 1000)), "Check peak limit")
    for k in ("width", "height", "duration_ms", "bytes"):
        need(m[k] is None or number(m[k]), "Check measurement")
    need(m["fps"] is None or pair(m["fps"]), "Check rate")
    need(m["audio"] is None or type(m["audio"]) is bool, "Check audio")
    for k in ("loudness_tenths", "peak_tenths"):
        need(m[k] is None or (m["audio"] is True and number(m[k], -2000, 1000)), "Check sound report")
    need(isinstance(m["sha256"], str) and re.fullmatch("[0-9a-f]{64}", m["sha256"]), "Check digest")

    unknown, failed = [], []

    def compare(key, matches):
        if m[key] is None:
            unknown.append(key)
        elif not matches(m[key]):
            failed.append(key)

    for key in ("width", "height", "audio"):
        compare(key, lambda value, target=t[key]: value == target)
    compare("fps", lambda f: f[0] * t["fps"][1] == t["fps"][0] * f[1])
    compare("duration_ms", lambda d: t["duration_ms"][0] <= d <= t["duration_ms"][1])
    if loud is not None:
        compare("loudness_tenths", lambda x: loud[0] <= x <= loud[1])
    if peak is not None:
        compare("peak_tenths", lambda x: x <= peak)

    if content is None:
        compare("bytes", lambda size: size <= t["max_bytes"])
        unknown.append("file")
    else:
        need(content, "Empty export")
        if sha256(content).hexdigest() != m["sha256"]:
            failed.append("file-digest")
        if m["bytes"] is not None and len(content) != m["bytes"]:
            failed.append("file-size")
        if len(content) > t["max_bytes"]:
            failed.append("bytes")
    return dict(attention=bool(unknown or failed), failed=failed, unmeasured=unknown,
                scope="Compares supplied measurements and optional bytes. No decoding or publication.",
                authorizes_action=False)


def export(root, name):
    """Read the delivered copy or say why not. Never repeat its name."""
    try:
        info = safe(root, name).lstat()
        oversized = stat.S_ISREG(info.st_mode) and info.st_size > LIMIT
        content = None if oversized else read_local(root, name, LIMIT)
    except FileNotFoundError:
        raise Stated("The export passed to --file was not found. Give its path relative to the root.") from None
    except (ValueError, OSError):
        raise Stated("The export passed to --file cannot be read. Use a relative path to one regular file inside "
                     "the root, not a folder, link or address.") from None
    if oversized:
        raise Stated("The export passed to --file is larger than 64 MiB. Omit --file and compare its digest and "
                     "size with a separate tool.")
    if not content:
        raise Stated("The export passed to --file is empty. Export it again.")
    return content


def command(root, a):
    report = parse(read_local(root, a.input, 32768).decode("utf-8-sig"))
    content = export(root, a.file) if a.file is not None else None
    return check(report, content)
