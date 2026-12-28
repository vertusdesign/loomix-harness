"""Check localized scripts, caption windows and supplied recordings offline."""

from collections import Counter
from hashlib import sha256
import re
from unicodedata import normalize

from intake import read_local
from localization import LOCALE, _visible
from motion import _pcm, fields, identifier, label, number, series
from workspace import digest, need, parse

INVALID = "Check the voice manifest, baseline, local paths and PCM recordings"
LIMIT = 1024 * 1024
MAX_CLIP = 64 * LIMIT
MAX_AUDIO = 128 * LIMIT
END = 300000
REVIEWS = ("script", "material_rights", "voice_rights", "consent")


def register(sub):
    parser = sub.add_parser("voice", allow_abbrev=False, help="Check localized lines against captions and WAV files")
    parser.add_argument("--input", required=True, help="Root-relative voice manifest")
    parser.add_argument("--baseline", help="Previous clean voice report for comparison")


def _text(value, limit):
    text = normalize("NFC", label(value, limit))
    need(_visible(text) and "<" not in text and ">" not in text, INVALID)
    return text


def _baseline(report):
    """Compare digests only. Never reuse old measurements or trust old approvals."""
    fields(report, "format mode layout lines attention authorizes_action counts findings")
    need(report["format"] == "voice-1" and report["mode"] in ("plan", "recorded")
         and report["attention"] is False and report["authorizes_action"] is False
         and report["counts"] == {} and report["findings"] == [], INVALID)
    need(re.fullmatch("[a-f0-9]{64}", label(report["layout"], 64)), INVALID)
    previous = {}
    for row in series(report["lines"], 1, 64 * 16):
        fields(row, "scene locale revision duration_ms review", "rights_scope")
        if "rights_scope" in row:
            need(re.fullmatch("[a-f0-9]{64}", label(row["rights_scope"], 64)), INVALID)
        pos = number(row["scene"], 1, 64), number(row["locale"], 1, 16)
        need(pos not in previous and re.fullmatch("[a-f0-9]{64}", label(row["revision"], 64)), INVALID)
        need(row["review"] in ("full", "changed", "neighbor", "unchanged"), INVALID)
        if report["mode"] == "recorded":
            number(row["duration_ms"], 1, END)
        else:
            need(row["duration_ms"] is None, INVALID)
        previous[pos] = row
    need(len(previous) == max(i for i, _ in previous) * max(j for _, j in previous), INVALID)
    return previous


def _inspect(line, scene, mode, flag):
    fields(line, "script voice review pronunciation caption", "use wav" if mode == "recorded" else "use")
    if "use" in line:
        identifier(label(line["use"], 32))
    script = _text(line["script"], 140)
    identifier(label(line["voice"], 32))
    fields(line["review"], "", " ".join(REVIEWS))
    for key in REVIEWS:
        if key not in line["review"]:
            flag("review_" + key)
        else:
            need(re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.-]*", label(line["review"][key], 96)), INVALID)
    terms = line["pronunciation"]
    need(type(terms) is dict and len(terms) <= 16, INVALID)
    seen = set()
    for term, reading in terms.items():
        term = _text(term, 64)
        need(term not in seen, INVALID)
        seen.add(term)
        if term not in script:
            flag("term_absent")
        if reading is None:
            flag("pronunciation_pending")
        else:
            _text(reading, 128)

    cue = line["caption"]
    fields(cue, "text start_ms end_ms")
    start = number(cue["start_ms"], 0, END - 1)
    end = number(cue["end_ms"], start + 1, END)
    if start < scene["start_ms"] or end > scene["end_ms"]:
        flag("caption_outside_scene")
    if _text(cue["text"], 140) != script:
        flag("caption_text")
    if mode == "recorded" and "wav" not in line:
        flag("missing_recording")
    return start, end


def _measure(root, name, remaining):
    need(label(name, 1024).lower().endswith(".wav") and "~" not in name
         and all(not part.startswith(".") for part in name.split("/")), INVALID)
    data = read_local(root, name, min(remaining, MAX_CLIP))
    rate, channels, pcm = _pcm(data, END)
    frames = len(pcm) // (channels * 2)
    # Round up so even a single frame beyond an integer cue is visible.
    return len(data), sha256(data).hexdigest(), (frames * 1000 + rate - 1) // rate


def _layout(data):
    fields(data, "schema mode locales scenes")
    number(data["schema"], 1, 1)
    mode = data["mode"]
    need(mode in ("plan", "recorded"), INVALID)
    locales = series(data["locales"], 1, 16)
    need(all(LOCALE.fullmatch(label(loc, 24)) for loc in locales)
         and len(set(loc.lower() for loc in locales)) == len(locales), INVALID)
    scenes = series(data["scenes"], 1, 64)
    ids, last = [], 0
    for scene in scenes:
        fields(scene, "id start_ms end_ms lines")
        name = identifier(label(scene["id"], 32))
        need(name not in ids, INVALID)
        ids.append(name)
        start = number(scene["start_ms"], last, END - 1)
        last = number(scene["end_ms"], start + 1, END)
        need(type(scene["lines"]) is dict and scene["lines"].keys() <= set(locales), INVALID)

    return digest([mode, locales, ids])


def _collisions(tracks, flag):
    affected = set()
    for track in tracks:
        for k, (pos, start, end, duration) in enumerate(track):
            for other, next_start, next_end, next_duration in track[k + 1:]:
                common_start = max(start, next_start)
                overlap = min(end, next_end) - common_start
                if overlap > 0:
                    flag(pos, "caption_collision", other_scene=other[0], overlap_ms=overlap)
                    affected.update((pos, other))
                if duration and next_duration:
                    overlap = min(start + duration, next_start + next_duration) - common_start
                    if overlap > 0:
                        flag(pos, "speech_collision", other_scene=other[0], overlap_ms=overlap)
                        affected.update((pos, other))
    return affected


def _review(root, data, baseline):
    layout = _layout(data)
    mode, locales, scenes = data["mode"], data["locales"], data["scenes"]
    previous = _baseline(baseline) if baseline is not None else {}
    if previous:
        if baseline["layout"] != layout or baseline["mode"] != mode:
            previous = {}
        else:
            need(len(previous) == len(scenes) * len(locales)
                 and all(i <= len(scenes) and j <= len(locales) for i, j in previous), INVALID)
    counts, findings, rows = Counter(), [], {}
    tracks = [[] for _ in locales]
    remaining = MAX_AUDIO

    def flag(pos, issue, **details):
        counts[issue] += 1
        if len(findings) < 64:
            findings.append(dict(scene=pos[0], locale=pos[1], issue=issue, **details))

    for i, scene in enumerate(scenes, 1):
        for j, loc in enumerate(locales, 1):
            pos = i, j
            if loc not in scene["lines"]:
                flag(pos, "missing_locale")
                continue
            line = scene["lines"][loc]
            start, end = _inspect(line, scene, mode, lambda issue: flag(pos, issue))
            audio = duration = None
            if "wav" in line:
                size, audio, duration = _measure(root, line["wav"], remaining)
                remaining -= size
                finish = start + duration
                if finish > end:
                    flag(pos, "caption_short", overrun_ms=finish - end)
                if finish > scene["end_ms"]:
                    flag(pos, "scene_overrun", overrun_ms=finish - scene["end_ms"],
                         options=["Shorten and reapprove the line", "Extend the shot and retime later cues"])
            tracks[j - 1].append((pos, start, end, duration))
            revision = digest([layout, i, j, scene["start_ms"], scene["end_ms"], line, audio])
            scope = digest([layout, i, j, line["voice"], line.get("use")])
            old = previous.get(pos, {})
            if baseline is not None and (not old or old.get("rights_scope") != scope
                                         and ("rights_scope" in old or old["revision"] != revision)):
                flag(pos, "reconfirm_voice_rights")
            rows[pos] = dict(scene=i, locale=j, revision=revision, duration_ms=duration, rights_scope=scope)

    changed = {pos for pos, row in rows.items() if previous.get(pos, {}).get("revision") != row["revision"]}
    changed.update(previous.keys() - rows.keys())
    neighbors = {(i + step, j) for i, j in changed for step in (-1, 1)}
    neighbors.update(_collisions(tracks, flag))
    for pos, row in rows.items():
        row["review"] = ("full" if not previous else "changed" if pos in changed
                         else "neighbor" if pos in neighbors else "unchanged")
    return dict(format="voice-1", mode=mode, layout=layout, lines=list(rows.values()),
                attention=bool(counts), authorizes_action=False, counts=dict(counts), findings=findings)


def command(root, a):
    def read(path):
        return parse(read_local(root, path, LIMIT).decode("utf-8-sig"))

    try:
        path = getattr(a, "baseline", None)
        baseline = read(path) if path is not None else None
        need(path is None or baseline is not None, INVALID)
        return _review(root, read(a.input), baseline)
    except (OSError, ValueError, RecursionError):
        raise ValueError(INVALID) from None
