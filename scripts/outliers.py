"""Compare supplied view counts with earlier posts on each post's own channel."""

from bisect import bisect_left
from collections import Counter
from datetime import date
from fractions import Fraction
from statistics import median

from assurance import code, document, fields
from workspace import need

ERROR = "Check the local post observations and target identifiers"
MINIMUM = 5
THRESHOLD = 2
DURATION_CUTS = (60, 180, 600)
OBSERVATIONS = ("channel", "published", "age_hours", "format", "duration_seconds",
                "traffic", "season", "audience", "views")


def register(sub):
    parser = sub.add_parser("outliers", allow_abbrev=False,
                            help="Compare local post views with each channel's own history")
    parser.add_argument("--input", required=True)


def validate(row):
    fields(row, "id " + " ".join(OBSERVATIONS))
    code(row["id"])
    for name in ("channel", "format", "season"):
        if row[name] is not None:
            code(row[name])
    need(row["traffic"] in (None, "organic", "paid", "mixed", "unknown"), ERROR)
    published = row["published"]
    if published is not None:
        need(type(published) is str and date.fromisoformat(published).isoformat() == published, ERROR)
    for name, low, high in (("age_hours", 1, 87600), ("duration_seconds", 1, 604800),
                            ("audience", 0, 10**12), ("views", 0, 10**12)):
        n = row[name]
        need(n is None or (type(n) is int and low <= n <= high), ERROR)


def gaps(row, age):
    flags = ["unknown-" + name for name in OBSERVATIONS if row[name] in (None, "unknown")]
    if row["traffic"] == "mixed":
        flags.append("mixed-traffic")
    if row["age_hours"] is not None and row["age_hours"] != age:
        flags.append("different-age")
    if row["audience"] == 0:
        flags.append("zero-audience")
    return flags


def exclusion(row, target, issues):
    # Count the first mismatch only, so that sample plus exclusions equals history.
    if issues:
        return issues[0]
    if row["channel"] != target["channel"]:
        return "channel"
    if row["published"] >= target["published"]:
        return "not-earlier"
    for name in ("format", "traffic", "season"):
        if row[name] != target[name]:
            return name
    if bisect_left(DURATION_CUTS, row["duration_seconds"]) != bisect_left(
            DURATION_CUTS, target["duration_seconds"]):
        return "duration"
    if 5 * abs(row["audience"] - target["audience"]) > target["audience"]:
        return "audience"
    return None


def measure(index, target, history, age):
    flags = gaps(target, age)
    report = dict(target=index, views=target["views"], sample=None, excluded=None,
                  median=None, mad=None, multiple=None, at_least_2x=None, stable=None,
                  reliability="insufficient", flags=flags)
    if flags:
        return report
    counts = Counter()
    sample = []
    for row, issues in history:
        reason = exclusion(row, target, issues)
        if reason:
            counts[reason] += 1
        else:
            sample.append(row["views"])
    report.update(sample=len(sample), excluded=dict(sorted(counts.items())))
    if len(sample) < MINIMUM:
        flags.append("small-sample")
        return report

    sample.sort()
    center = median(sample)
    spread = median(abs(value - center) for value in sample)
    report.update(median=center, mad=spread)
    if not center:
        flags.append("zero-median")
        return report

    views = target["views"]
    high = views >= THRESHOLD * center
    # Removing either extreme bounds the median after any single omission.
    low, upper = median(sample[:-1]), median(sample[1:])
    stable = low > 0 and (views >= THRESHOLD * upper if high else views < THRESHOLD * low)
    if len(sample) < 10:
        flags.append("limited-sample")
    if spread * 2 >= center:
        flags.append("wide-spread")
    if not stable:
        flags.append("sensitive-to-one-post")
    if target["traffic"] == "paid":
        flags.append("spend-uncontrolled")
    report.update(multiple=views / center, at_least_2x=high, stable=stable,
                  reliability="limited" if flags else "descriptive")
    return report


def compare(data):
    fields(data, "schema source metric age_hours targets posts")
    age, targets, posts = data["age_hours"], data["targets"], data["posts"]
    need(type(data["schema"]) is int and data["schema"] == 1
         and data["source"] in ("measured", "fixture") and data["metric"] == "views"
         and type(age) is int and 1 <= age <= 87600
         and type(posts) is list and 1 <= len(posts) <= 5000
         and type(targets) is list and 1 <= len(targets) <= 100, ERROR)
    selected = {code(key) for key in targets}
    need(len(selected) == len(targets), ERROR)
    by_id = {}
    for row in posts:
        validate(row)
        need(row["id"] not in by_id, ERROR)
        by_id[row["id"]] = row
    need(selected <= by_id.keys(), ERROR)
    history = [(row, gaps(row, age)) for key, row in by_id.items() if key not in selected]
    ranked = {"organic": [], "paid": []}
    unranked = []
    for index, key in enumerate(targets, 1):
        target = by_id[key]
        report = measure(index, target, history, age)
        if report["multiple"] is None:
            unranked.append(report)
        else:
            ranked[target["traffic"]].append(report)
    for group in ranked.values():
        # Keep target order for ties and avoid sorting on rounded display values.
        group.sort(key=lambda r: Fraction(r["views"]) / Fraction(r["median"]), reverse=True)
    return dict(source=data["source"], metric="views", age_hours=age, history=len(history),
                minimum_sample=MINIMUM, threshold=THRESHOLD, ranked=ranked, unranked=unranked,
                limits=["Supplied observations only. Selection and reporting bias may remain.",
                        "Relative views describe past results. They establish no cause or forecast."])


def command(root, a):
    return compare(document(root, a.input))
