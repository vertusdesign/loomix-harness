"""Check chapter boundaries, removal ranges and caption evidence without editing media."""

from decimal import Decimal
import re
import unicodedata

from retention import duration_seconds, parse_srt, read_text
from workspace import need

STAMP = re.compile(r"(?:(\d{1,4}):)?(\d{1,5}):([0-5]\d)(?:[.,](\d{1,3}))?", re.ASCII)


def register(sub):
    p = sub.add_parser("timeline", allow_abbrev=False, help="Check a local video timeline")
    p.add_argument("--input", required=True, help="Chapter list, removal ranges or SRT file")
    p.add_argument("--kind", choices=("chapters", "cuts", "captions"), default="chapters")
    p.add_argument("--duration", required=True, metavar="SECONDS")
    p.add_argument("--gap", metavar="SECONDS", help="Minimum gap between captions (default 2)")


def timestamp(text, integer):
    match = STAMP.fullmatch(text)
    need(match, "Use MM:SS or H:MM:SS timestamps")
    hours, minutes, seconds, fraction = match.groups()
    if hours is not None:
        need(len(minutes) == 2 and int(minutes) < 60, "Check minutes")
    need(not integer or fraction is None, "Chapters use whole seconds")
    return int(hours or 0) * 3600 + int(minutes) * 60 + Decimal(seconds + "." + (fraction or "0"))


def check_marks(text, duration, chapters):
    rows, findings = [], []

    def report(line, reason):
        findings.append(dict(line=line, issue=reason))

    for index, entry in enumerate(text.splitlines(), 1):
        if not entry.strip():
            continue
        fields = entry.split(None, 1 if chapters else 2)
        need(len(rows) < 10_000, "Too many rows")
        start = timestamp(fields[0], chapters)
        if chapters:
            if len(fields) < 2 or not any(c.isprintable() and not c.isspace() for c in fields[1]):
                report(index, "missing-title")
            if not rows and start != 0:
                report(index, "first-not-zero")
            end = None
        else:
            need(len(fields) >= 2, "Use bounded removal ranges")
            end = timestamp(fields[1], False)
            if end <= start:
                report(index, "empty-or-reversed")
            if end > duration:
                report(index, "end-out-of-bounds")
        if start >= duration:
            report(index, "start-out-of-bounds")
        if rows:
            if start <= rows[-1][1]:
                report(index, "non-increasing")
            elif not chapters and start < rows[-1][2]:
                report(index, "overlap")
        rows.append((index, start, end))

    need(rows, "Supply a timeline")
    result = dict(count=len(rows), removed_s=None, remaining_s=None)
    if chapters:
        if len(rows) < 3:
            report(rows[0][0], "too-few-chapters")
        for i, (line, start, _) in enumerate(rows):
            end = rows[i + 1][1] if i + 1 < len(rows) else duration
            if end - start < 10:
                report(line, "short-chapter")
    elif not findings:
        removed = sum(end - start for _, start, end in rows)
        if removed == duration:
            report(rows[0][0], "no-video-left")
        else:
            result.update(removed_s=float(removed), remaining_s=float(duration - removed))
    result.update(attention=bool(findings), issues=findings[:30], issue_count=len(findings))
    return result


def opening(body):
    # Compare complete Unicode words. For unspaced scripts, use a longer prefix.
    words = re.findall(r"[^\W_]+", unicodedata.normalize("NFC", body.casefold()))
    if len(words) >= 3:
        return tuple(words[:3])
    if len(words) == 1 and len(words[0]) >= 8:
        return words[0][:8]
    return None


def inspect_captions(text, duration, threshold):
    issues, gaps, repeats = [], [], []
    cues = parse_srt(text, duration, issues)
    covered = Decimal(0)
    prior = []
    for start, end, cue, body in cues:
        if prior and min(start, duration) - covered >= threshold:
            gaps.append(dict(start_s=float(covered), end_s=float(min(start, duration))))
        covered = max(covered, end)
        prefix = opening(body)
        if prefix:
            for previous, last, other in reversed(prior[-2:]):
                if prefix == other and 0 <= start - last <= 10:
                    repeats.append([previous, cue])
                    break
        prior.append((cue, end, prefix))
    return dict(count=len(cues), gaps=gaps[:30], gap_count=len(gaps),
                similar_openings=repeats[:30], pair_count=len(repeats), attention=bool(issues),
                issues=issues[:30], issue_count=len(issues),
                scope="Inspect the source. Caption gaps do not prove silence. Repetition may be intentional.")


def command(root, a):
    duration = duration_seconds(a.duration)
    text = read_text(root, a.input)
    if a.kind == "captions":
        result = inspect_captions(text, duration, duration_seconds(a.gap if a.gap is not None else "2"))
    else:
        need(a.gap is None, "Gap thresholds apply only to captions")
        result = check_marks(text, duration, a.kind == "chapters")
    return dict(result, kind=a.kind, duration_s=float(duration))
