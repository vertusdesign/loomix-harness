"""Local interchange for optional design evidence. No remote connections or live writes."""

from urllib.parse import urlsplit

from flow import PHASES, identifier, string
from workspace import CACHE, checkout, digest, need, parse, read, safe

MANIFEST = ".loom/design.json"
MAX_INPUT = 8 * 1024 * 1024


def comments(spec, text, ids, preview):
    need(set(spec) == {"notes", "links"}, "Check comment mapping")
    records = parse(text(spec["notes"]))
    links = spec["links"]
    need(type(records) is list and records and type(links) is dict, "Expected a nonempty note export")
    seen = set()
    counts = {"pending": 0, "working": 0, "resolved": 0}
    anchors = []
    for row in records:
        key = identifier(row["id"])
        need(
            key not in seen and row["status"] in counts and string(row["updatedAt"]),
            "Duplicate or invalid comment",
        )
        seen.add(key)
        counts[row["status"]] += 1
        frame = row["viewport"]
        locator = row.get("selector") or row["fullPath"]
        url = urlsplit(row["url"])
        need(
            string(locator)
            and url.scheme in ("http", "https")
            and url.hostname
            and all(type(frame[k]) is int and frame[k] > 0 for k in ("w", "h"))
            and type(row["note"]) is str
            and 0 < len(row["note"].strip()) <= 4000,
            "Missing selector, route, viewport or comment",
        )
        # Retain an opaque fingerprint only. Neither DOM, query string nor user copy enters reports.
        anchors.append(digest([url.path, locator, frame, row["updatedAt"]]))
        need(
            key in links and (ids is None or links[key] in ids),
            "Link every comment to an active requirement",
        )
    need(set(links) == seen, "A comment disappeared from the export")
    need(preview or counts["resolved"] == len(seen), "Pending design comments")
    return dict(counts=counts, anchors=digest(anchors))


def figmosha(spec, text):
    need(
        set(spec) == {"targets", "export", "file", "nodes"} and string(spec["file"]),
        "Supply an exact Figma file key",
    )
    targets = parse(text(spec["targets"]))["files"]
    matches = [d for d in targets if d["fileKey"] == spec["file"]]
    need(len(matches) == 1, "Missing or ambiguous Figmosha file")
    data = parse(text(spec["export"]))
    need(data["ok"] is True, "Figmosha export failed")
    payload = data.get("value")
    if payload is None:
        payload = parse(data["result"])
    need(payload["fileKey"] == spec["file"], "Wrong Figma document")
    nodes = payload["nodes"]
    expected = spec["nodes"]
    need(
        type(nodes) is list and type(expected) is dict and nodes and len(nodes) == len(expected),
        "Incomplete Figma selection",
    )
    seen = set()
    for n in nodes:
        key = n["id"]
        need(string(key) and key not in seen and key in expected, "Wrong or repeated node")
        seen.add(key)
        rule = expected[key]
        need(
            set(rule) == {"type", "width", "height"}
            and string(rule["type"])
            and all(
                type(rule[f]) in (int, float) and rule[f] > 0 and type(n[f]) in (int, float)
                for f in ("width", "height")
            )
            and all(n[f] == v for f, v in rule.items()),
            "Figma node type or geometry drift",
        )
    return dict(nodes=len(seen), document=digest(spec["file"]))


def dsf(numbers, text, files):
    """Read a conservative subset of the Design Spec Framework verdict format."""
    import re

    need(
        type(numbers) is list
        and numbers
        and all(type(n) is int and 0 <= n <= 10 for n in numbers)
        and len(numbers) == len(set(numbers)),
        "Supply unique DSF phase numbers",
    )
    passed = 0
    for n in numbers:
        base = ".design/checklists/"
        results = text(base + "results/phase-" + str(n) + ".md")
        versions = results.split("Reopened ")
        section = versions[-1]
        need(
            len(versions) == 1 or section.count("Checked:") >= 2,
            "Reopened DSF phase needs a new verdict",
        )
        need("Checked:" in section, "Missing DSF check date")
        section = "Checked:" + section.split("Checked:")[-1]
        from datetime import date

        date.fromisoformat(section.split()[1])
        target = re.search(r"Checklist: [`]?([.]/?design/checklists/phase-\d+-[\w-]+\.md)", section)
        need(target and target[1].startswith(base + "phase-" + str(n) + "-"), "Wrong DSF checklist")
        criteria = re.findall(r"^\s*- \[ \] (.+)", text(target[1]), re.M)
        count = len(criteria)
        verdict = re.findall(r"^Result: \*\*(\w+)\*\*", section, re.M)
        need(count and verdict == ["pass"], "Unresolved DSF phase")
        rows = []
        for line in section.splitlines():
            if re.match(r"^\s*\|\s*\d+", line):
                fields = [field.strip() for field in line.strip().strip("|").split("|")]
                need(
                    len(fields) == 4 and fields[1] and fields[2].strip("*") == "pass",
                    "Unverified DSF checklist item",
                )
                location = re.search(r"`([^`]+)`", fields[3])
                need(location and location[1].split(":")[0] in files, "Missing DSF file evidence")
                name, _, line_number = location[1].partition(":")
                source = text(name)
                need(
                    len(rows) < count and fields[1].casefold() in criteria[len(rows)].casefold(),
                    "DSF ordinal does not match criterion",
                )
                if line_number:
                    need(
                        line_number.isdecimal() and 1 <= int(line_number) <= len(source.splitlines()),
                        "Invalid evidence line",
                    )
                rows.append(int(fields[0]))
        need(rows == list(range(1, count + 1)), "Incomplete DSF checklist coverage")
        passed += len(rows)
    return dict(phases=numbers, criteria=passed)


def audit(root, files, t, level, preview=False):
    settings = read(root, "design.json" if preview and MANIFEST not in files else MANIFEST)
    need(
        type(settings) is dict
        and settings
        and set(settings) <= {"ui", "tokens", "comments", "figmosha", "dsf", "yamleer"},
        "Check .loom/design.json",
    )
    used = {}

    def text(name):
        need(
            (name in files and not name.startswith(".loom/")) or name.startswith(CACHE + "evidence/"),
            "Use a source file or .loom/local/evidence",
        )
        f = safe(root, name)
        need(f.is_file() and f.stat().st_size <= MAX_INPUT, "Missing or oversized design input")
        value = f.read_text(encoding="utf-8-sig")
        need(value.strip() and len(value) <= MAX_INPUT, "Empty design evidence")
        value_hash = digest(value)
        need(used.setdefault(name, value_hash) == value_hash, "Design evidence changed during reading")
        return value

    result = {}
    required = t and t["design"]
    if required:
        need("ui" in settings, "Design tasks need screen coverage")
        need(
            type(t["phases"]) is dict and set(t["phases"]) == set(PHASES),
            "Account for each design phase",
        )
        done = []
        for phase, item in t["phases"].items():
            if set(item) == {"file"}:
                text(item["file"])
                done.append(phase)
            else:
                need(
                    set(item) == {"omit"}
                    and string(item["omit"])
                    and phase not in ("brief", "build", "handoff"),
                    "Record a reason or complete required design phase",
                )
        result["phases"] = sorted(done)
    if "yamleer" in settings:
        import yamleer

        result["yamleer"] = yamleer.audit(settings["yamleer"], text)
    if "dsf" in settings:
        result["dsf"] = dsf(settings["dsf"], text, files)
    if "ui" in settings:
        import design

        ui = design.audit(settings["ui"], text)
        need(level != "release" or ui["source"] != "fixture", "Release needs observed UI")
        result["ui"] = ui
    if "tokens" in settings:
        import tokens

        spec = settings["tokens"]
        if type(spec) is str:
            spec = parse(text(spec))
        result["tokens"] = tokens.audit(spec, text)
        if "migration" in spec:
            if preview:
                result["changes"] = tokens.migration_diff(spec, text)
            else:
                need(result["tokens"]["migration_verified"] == 1, "Supply verified migration result")
    if "comments" in settings:
        ids = {r["id"] for r in t["requirements"]} if t else None
        result["comments"] = comments(settings["comments"], text, ids, preview)
    if "figmosha" in settings:
        result["figmosha"] = figmosha(settings["figmosha"], text)
    result["inputs"] = digest(used)
    return result


def observation_scope(root, files, t):
    # A return to a previous tree is a new visit even if all bytes match.
    from flow import book
    visit = book(root, t).get("visit") if t and "relay" in t else None
    return digest([checkout(root), files, visit])


def observe(root, a):
    from flow import TASK, active
    from workspace import config, inventory, save

    t = read(root, TASK) if active(root) else None
    files = inventory(root)
    level = a.level or (config(root)["floor"] if ".loom/project.json" in files else "standard")
    result = audit(root, files, t, level, preview=not a.record)
    if a.record:
        need(string(a.environment) and string(a.observer), "Identify observer and environment")
        need(files == inventory(root), "Design inputs changed")
        save(
            root,
            CACHE + "observation.json",
            dict(
                files=observation_scope(root, files, t),
                evidence=digest(result),
                observer=a.observer,
                environment=a.environment,
            ),
        )
    return result


def confirmed(root, files, t, level):
    result = audit(root, files, t, level)
    name = CACHE + "observation.json"
    need(safe(root, name).is_file(), "Verify observations then use design --record")
    proof = read(root, name)
    need(
        proof["files"] == observation_scope(root, files, t)
        and proof["evidence"] == digest(result)
        and string(proof["observer"])
        and string(proof["environment"]),
        "Stale design observation. Recapture and recheck",
    )
    return dict(result, observation=proof)
