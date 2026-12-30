"""Count distinct declared origins in a dated, local evidence inventory."""

from datetime import date
import re

from intake import read_local
from workspace import need, parse


def register(sub):
    p = sub.add_parser("signals", allow_abbrev=False, help="Check coverage and repeats in recent research")
    p.add_argument("--input", required=True)


def day(value):
    need(isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value), "Expected ISO date")
    return date.fromisoformat(value).toordinal()


def label(s):
    return isinstance(s, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,39}", s)


def check(data):
    need(isinstance(data, dict) and data.keys() == {"as_of", "days", "coverage", "items"}, "Check inventory")
    end = day(data["as_of"])
    days = data["days"]
    need(type(days) is int and 1 <= days <= min(366, end), "Check window")
    start = end - days + 1
    coverage = data["coverage"]
    need(isinstance(coverage, dict) and 1 <= len(coverage) <= 100 and
         all(label(k) and v in ("searched", "unavailable") for k, v in coverage.items()), "Check coverage")
    items = data["items"]
    need(isinstance(items, list) and len(items) <= 5000, "Check item count")
    channels = set()
    known = {}
    current = {}
    older = set()
    outside = repeats = undated = resurfaced = 0
    counts = dict(supports=0, contradicts=0, neutral=0)
    for pos, row in enumerate(items, 1):
        need(isinstance(row, dict) and row.keys() == {"channel", "published", "origin", "first_seen", "stance"},
             "Check observation")
        channel, origin, stance = row["channel"], row["origin"], row["stance"]
        need(label(channel) and coverage.get(channel) == "searched" and label(origin)
             and isinstance(stance, str) and stance in counts, "Check classification")
        published = day(row["published"])
        first = None if row["first_seen"] is None else day(row["first_seen"])
        need(first is None or first <= published, "Check chronology")
        need(known.setdefault(origin, (first, stance)) == (first, stance), "Reconcile origin metadata")
        if not start <= published <= end:
            outside += 1
            continue
        channels.add(channel)
        if first is None:
            undated += 1
        elif first < start:
            resurfaced += 1
            older.add(origin)
        elif origin in current:
            repeats += 1
        else:
            current[origin] = pos
            counts[stance] += 1

    missing = sum(v == "unavailable" for v in coverage.values())
    flags = [name for name, active in (
        ("coverage-gap", missing), ("outside-window", outside), ("unknown-age", undated),
        ("resurfaced", older), ("repeats", repeats), ("counterevidence", counts["contradicts"]),
        ("few-origins", len(current) < 2),
    ) if active]
    return dict(start=date.fromordinal(start).isoformat(), end=data["as_of"],
                channels=dict(searched=len(coverage) - missing, unavailable=missing, with_items=len(channels)),
                in_window=len(items) - outside, outside=outside, undated_items=undated,
                resurfaced_items=resurfaced, resurfaced_origins=len(older), repeat_items=repeats,
                new_origins=len(current), authorizes_action=False,
                representative_rows=list(current.values()), stances=counts, flags=flags, attention=bool(flags),
                scope="Declared origins only. Review independence, source quality and demand separately.")


def command(root, a):
    return check(parse(read_local(root, a.input, 1024 * 1024).decode("utf-8-sig")))
