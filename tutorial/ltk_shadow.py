"""Read-only LTK 4.8 policy-2 adapter for two archived, cold, successful attempts.

Each directory holds an independently obtained ACCEPTED_RUNTIME.json and
tmp/acceptance reports. No project imports, commands, cache writes or permissions.
"""

import argparse
import hashlib
import json
import math
from pathlib import Path
import stat
import sys

STAGES = ("documents", "zip", "node", "windows", "web", "python", "mutations")


def check(ok):
    if not ok:
        raise ValueError("Expected a consistent, complete cold archive")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def distinct(items):
    row = dict(items)
    check(len(row) == len(items))
    return row


def read(folder, name, hashes=None):
    path = folder / (name + ".json")
    info = path.lstat()
    check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and path.resolve() == path
          and not getattr(info, "st_file_attributes", 0) & 1024)
    with path.open("rb") as stream:
        raw = stream.read(2_000_001)
    check(len(raw) <= 2_000_000)
    if hashes is not None:
        hashes[name] = hashlib.sha256(raw).hexdigest()
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=distinct)


def receipt(data):
    check(data.pop("checksum") == digest(data) and data["passed"] is True
          and type(data["count"]) is int and data["count"] > 0)
    return data


def seconds(x):
    check(type(x) in (int, float) and 0 <= x <= 86_400 and math.isfinite(x))
    return x


def timings(events, stages, batches):
    # Events predate run IDs. Accept only the complete, uninterrupted final suffix.
    expected = ["prepare", "queue", *STAGES]
    group_names = {"python-%03d" % i for i in range(batches)}
    suffix = events[-len(expected) - batches:]
    top = [e for e in suffix if e["unit"] not in group_names]
    check(len(suffix) == len(expected) + batches and [e["unit"] for e in top] == expected
          and group_names <= {e["unit"] for e in suffix})
    for e in suffix:
        name = e["unit"]
        check(e["status"] == ("acquired" if name == "queue" else "pass")
              and type(e["at"]) is int)
        seconds(e["seconds"])
        if name in stages:
            check(abs(e["seconds"] - seconds(stages[name]["seconds"])) < 1)
    # Child times overlap and are already inside the Python stage.
    wall = top[-1]["at"] - top[0]["at"] + top[0]["seconds"]
    check(abs(wall - sum(e["seconds"] for e in top)) <= 5)
    return dict(window_s=round(wall, 3), prepare_s=top[0]["seconds"], heavy_wait_s=top[1]["seconds"],
                stages_s={k: stages[k]["seconds"] for k in STAGES})


def groups(folder, row):
    # A module and a count can identify a historical batch, never its complete case inventory.
    n = row["executed_batches"]
    check(type(n) is int and 0 < n <= 512 and len(row["units"]) == n
          and row["skipped"] == row["inherited_batches"] == row["resumed_batches"] == 0)
    work, total, modules = [], 0, []
    for i, unit in enumerate(row["units"]):
        batch = receipt(read(folder, "python-%03d" % i))
        names = batch["modules"]
        check(batch["index"] == i and batch["attempt"] == batch["origin"] == row["attempt"]
              and isinstance(names, list) and 0 < len(names) <= 10
              and all(isinstance(x, str) and x for x in names) and batch["count"] >= len(names))
        work.append([batch["group"], names])
        check(unit["origin"] == row["attempt"] and unit["count"] == batch["count"]
              and unit["name"] == digest([i, batch["group"], names]))
        modules.extend(names)
        total += batch["count"]
    check(row["modules"] == modules and len(modules) == len(set(modules))
          and digest(work) == row["grouping"] and total == row["count"])
    return [unit["name"] for unit in row["units"]]


def archive(root):
    check(root.absolute() == root.resolve(strict=True))
    root = root.resolve()
    folder = root / "tmp" / "acceptance"
    accepted = read(root, "ACCEPTED_RUNTIME")
    attempt = read(folder, "attempt")
    stamp = attempt["stamp"]
    check(attempt["finished"] is True and accepted["passed"] is True
          and stamp["policy"] == 2 and stamp["candidate"] == accepted["candidate"]
          and set(accepted["checks"]) == set(STAGES))
    keys = ("base", "builds", "candidate", "environment", "grouping", "head",
            "loomix_candidate", "loomix_freeze", "policy", "sources", "ticket")
    hashes, stages = {}, {}
    for stage in STAGES:
        row = stages[stage] = receipt(read(folder, stage, hashes))
        check(row["stage"] == stage and row["count"] == accepted["checks"][stage]
              and row["attempt"] == attempt["attempt"] and row["tier"] == "critical"
              and all(row[k] and row[k] == stamp[k] for k in keys))
    reviewer = read(folder, "review")
    check(digest(reviewer) == accepted["review"] and reviewer["reports"] == digest(hashes)
          and reviewer["candidate"] == stamp["candidate"] and reviewer["sources"] == stamp["sources"]
          and reviewer["decision"] == "accept" and accepted["unit_cache"] == stages["python"]["unit_cache"]
          and stamp["builds"] == {k: accepted[k] for k in ("desktop", "checkout")})
    py = groups(folder, stages["python"])
    for name in ("web", "node"):
        rows = stages[name]["checks"]
        check(len(set(rows)) == len(rows) == stages[name]["count"])
    mutants = stages["mutations"]
    cases = mutants["checks"]
    check(len({row["id"] for row in cases}) == len(cases) == mutants["count"] == mutants["detected"]
          and all(row["status"] == "detected" and row["baseline"]["status"] == "pass"
                  and row["mutant"]["status"] == "assertion" for row in cases))
    check(stages["windows"]["count"] == 1 and stages["zip"]["docs"] == stages["documents"]["count"]
          and stages["zip"]["links"] == stages["documents"]["links"] > 0)
    times = timings(read(folder, "events")["events"], stages, len(py))
    summary = dict(counts=accepted["checks"], links=stages["documents"]["links"],
                   python_groups=dict(executed=len(py), resumed=0, inherited=0), **times)
    comparable = dict(environment=stamp["environment"], builds=stamp["builds"], groups=py,
                      mutations=cases, node=stages["node"]["checks"], web=stages["web"]["checks"])
    return stamp, comparable, summary


def compare(before, after):
    a, first, left = archive(before)
    b, last, right = archive(after)
    check(a["candidate"] != b["candidate"] and a["sources"] != b["sources"])
    return dict(before=left, after=right, same={k: first[k] == last[k] for k in first},
                mode="history", admission=False, reusable=[],
                reason="No reviewed isolation or exact per-case evidence in the legacy reports.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(compare(args.before, args.after), indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, OverflowError, RuntimeError):
        print("Check both cold archives and their independent receipts.", file=sys.stderr)
        sys.exit(2)
