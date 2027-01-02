"""Evidence-driven project tasks. No provider calls or implicit permissions."""

import os
import re
import shlex
import subprocess
from datetime import datetime, timezone
from pathlib import PurePosixPath

from workspace import (
    CACHE,
    LOCK,
    Stuck,
    checkout,
    config,
    digest,
    engine,
    inventory,
    need,
    portable,
    read,
    safe,
    settings,
    same,
    save,
    told,
)

TASK = ".loom/task.json"
BOOK = CACHE + "work.json"
ACCEPTED = CACHE + "accepted.json"
INCOMING = ".loom/incoming.json"
MODES = ("MICRO", "FAST", "FULL")
RISKS = {
    "shared",
    "new-state",
    "permission",
    "data",
    "cross-screen",
    "new-flow",
    "integration",
    "uncertain",
}
PHASES = (
    "brief",
    "discovery",
    "structure",
    "wireframes",
    "language",
    "build",
    "system",
    "responsive",
    "motion",
    "handoff",
)
FIRST_PASS, SECOND_PASS = "TWO_PASS checkpoint and presentation change", "presentation change"
EARLIER = "Changed before the first E1. This task does not review these changes"
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")


def string(x):
    return type(x) is str and x == x.strip() and bool(x) and x.isprintable()


def identifier(x):
    need(string(x) and ID.fullmatch(x), "Expected a stable ID of up to 64 letters, digits, - or _ without spaces")
    return x


def active(root):
    exists = safe(root, TASK).is_file()
    if not exists and safe(root, BOOK).exists():
        raise ValueError("Missing task. Restore .loom/task.json, or close it without acceptance: archive --task %s "
                         "--unresolved --reason TEXT" % read(root, BOOK).get("id"))
    return exists


def lost(root, a):
    """Close a task whose file is gone. Its history stays in the archive, and nothing counts as accepted."""
    b = read(root, BOOK)
    path = CACHE + "archive/" + identifier(b["id"]) + ".json"
    need(a.task == b["id"] and string(a.reason), "Confirm task id and archive reason")
    if safe(root, path).exists():
        # An interrupted command already saved this journal. Another task keeps its archive.
        need(read(root, path)["ledger"] == b, "Archive exists")
    else:
        save(root, path, dict(task=None, ledger=b, reason=a.reason))
    safe(root, ACCEPTED).unlink(missing_ok=True)
    safe(root, BOOK).unlink()
    return dict(archived=b["id"], accepted=False, unresolved=sorted(k for k, v in b["issues"].items() if v["status"] == "open"))


def book(root, t, moved=False):
    import relay

    if "relay" in t:
        return relay.ledger(root, t)
    need(not relay.conflict(root, t["id"]), "Shared task. Use relay show or repair")
    if safe(root, BOOK).exists():
        data = read(root, BOOK)
        need(data["id"] == t["id"], "Task ID changed. Restore original or use start")
        need("tree" not in data or same(data["tree"], root) or moved,
             "This task started in another folder. Restore the original folder name. If it moved for good, "
             "archive the task here and start a new one. To transfer work between worktrees open a relay first")
        return data
    return dict(id=t["id"], history=[], issues={})


def note(root, b, action, member=None):
    b["history"].append([datetime.now(timezone.utc).isoformat(), action])
    b["tree"] = checkout(root)
    if "relay" in b:
        import relay

        relay.update(root, b, member)
    else:
        save(root, BOOK, b)


def ledger(b):
    """A pause changes neither the work nor its findings, so the reviewed candidate stays the same."""
    return digest(dict({k: v for k, v in b.items() if k not in ("pause", "resumed")},
                       history=[row for row in b["history"] if row[1] not in ("pause", "resume")]))


def settle(root, t, b, files, cfg, a):
    """Check open findings before the journal leaves the active checkout. Were these files accepted?"""
    b["issues"] = current_issues(b, files)
    left = sorted(k for k, v in b["issues"].items() if v["status"] == "open")
    need(not left or a.unresolved, "Open findings " + ", ".join(left[:8]) + ". Resolve or withdraw them. "
         "To close the task without acceptance add --unresolved")
    safe(root, ACCEPTED).unlink(missing_ok=True)
    if left or "relay" not in t and not same(b.get("tree", checkout(root)), root):
        return left, False
    from admission import location, revisions, stored
    from gate import evidence
    from workspace import plan
    try:
        # A task is sealed only at the level of its recorded reviews.
        level = stored(root, location(dict(task=t)))["level"]
        snapshot = {}
        p, current = plan(root, level, snapshot=snapshot)
        revision = revisions(root, current)
        proof = evidence(root, p, current, "verify")
    except (ValueError, OSError, KeyError, TypeError):
        return left, False
    need(snapshot == files and current == cfg, "Files changed during archive. Inspect the task and retry")
    if {"lite", "final_scope"} & cfg.keys():
        # A later lite --advance has no task to check. Keep which files this seal accepted.
        record = dict(task=t["id"], candidate=p["candidate"], seal=proof["seal"], level=p["level"],
                      checkout=checkout(root), source=source(snapshot), engine=engine(), config=digest(current),
                      inputs=digest(p["inputs"]), revision=revision)
        # Sources of the requirements were read with the plan. Nobody read other files from before the task.
        record.update(start=b.get("start_commit"), before_start=sorted(
            set(b.get("before_start", ())) - {r["source"] for r in t["requirements"]}))
        if "final_scope" in cfg:
            record["context"] = p["final_scope"]["context"]
        save(root, ACCEPTED, dict(record=record, checksum=digest(record)))
    return left, True


def source(files):
    return digest({k: v for k, v in files.items() if k != TASK})


def accepted(root, files, cfg, plan, *, local_scope=False):
    """Does the last archived task hold a verified seal for exactly these files and rules?"""
    if not safe(root, ACCEPTED).is_file():
        return False
    data = read(root, ACCEPTED)
    record = data["record"]
    from admission import covered_revision
    from delivery import recheck
    import gate
    import worker
    before = record.get("revision")
    if (data["checksum"] != digest(record) or record["checkout"] != checkout(root)
            or record.get("inputs") != digest(plan["inputs"])
            or (record["source"], record["engine"], record["config"]) != (source(files), engine(), digest(cfg))
            or not isinstance(before, list) or not (len(before) == 2 or local_scope and not before)
            or covered_revision(root, cfg, before) != before):
        return False
    # The task is gone, but the original run, native receipts and delivery ticket still have to hold.
    worker.ensure_clear(root)
    saved = read(root, CACHE + record["candidate"] + ".json")
    if saved.get("status") != "sealed" or saved.get("seal") != record["seal"]:
        return False
    gate.original(saved, "qualified")
    gate.verify_checkout(root, cfg)
    gate.verify_reports(root, cfg, saved["record"])
    recheck(root, cfg, saved["record"], "verify")
    return True


def left_out(root):
    """The commit at which the accepted task began, and the files that differed from it then. Its reviewers judged neither."""
    record = read(root, ACCEPTED)["record"]
    return record.get("start"), record.get("before_start", [])


def start(root, a):
    identifier(a.task)
    if active(root):
        raise ValueError("Finish or archive current task first")
    need(not safe(root, CACHE + "archive/" + a.task + ".json").exists(), "Task already archived")
    t = dict(
        id=a.task,
        owner="",
        mode=a.mode,
        risks=[],
        recipient=a.recipient,
        design=a.design,
        two_pass=a.two_pass,
        presentation=[],
        requirements=[dict(id="R-1", source="", text="", expect="", check="")],
        decisions={"R-1": ""},
        packages=[dict(worker="", paths=[], components=[])],
        plans=[],
        technical={},
        phases={},
    )
    if a.design:
        t["phases"] = {k: {"file": ""} for k in PHASES}
        t["risks"] = ["new-flow"] if a.mode == "FULL" else []
    save(root, TASK, t)
    return dict(state="INTAKE", file=TASK, next="Complete facts then e1")


def packet(root):
    src = read(root, INCOMING)
    body = src["body"]
    from gate import counts

    need(
        set(src) == {"body", "digest"}
        and src["digest"] == digest(body)
        and set(body)
        == {
            "id",
            "requirements",
            "decisions",
            "W2",
            "candidate",
            "seal",
            "checks",
            "models",
            "artifacts",
            "facts",
        }
        and body["W2"] == "PASS",
        "Invalid handoff",
    )
    identifier(body["id"])
    for k in ("candidate", "seal", "facts"):
        need(re.fullmatch("[0-9a-f]{64}", body[k]), "Invalid transfer fingerprint")
    need(
        all(type(body[k]) is dict for k in ("checks", "models", "artifacts", "decisions"))
        and body["checks"]
        and type(body["requirements"]) is list
        and body["requirements"],
        "Incomplete handoff",
    )
    for k, c in body["checks"].items():
        need(re.fullmatch("[a-z0-9_-]{1,64}", k), "Invalid check ID")
        counts(c, k)
    for k, v in body["models"].items():
        need(re.fullmatch("[a-z0-9_-]{1,64}", k), "Invalid model ID")
        need(
            set(v) == {"states", "edges", "pairs", "routes", "steps"}
            and all(type(i) is int and i >= 0 for i in v.values())
            and v["steps"] > 0,
            "Invalid model receipt",
        )
    for k, h in body["artifacts"].items():
        need(string(k) and re.fullmatch("[0-9a-f]{64}", h), "Invalid artifact")
    seen = set()
    for r in body["requirements"]:
        key = identifier(r["id"])
        need(
            key not in seen
            and set(r) == {"id", "source", "text", "expect", "check"}
            and all(string(v) for v in r.values())
            and r["check"] in set(body["checks"]) | set(body["models"]),
            "Incomplete incoming requirement",
        )
        seen.add(key)
    need(
        set(body["decisions"]) == seen and all(string(v) for v in body["decisions"].values()),
        "Missing source decisions",
    )
    return src


def facts(root, t, files, cfg):
    identifier(t["id"])
    known = {"id", "owner", "mode", "risks", "recipient", "design", "two_pass", "requirements", "decisions",
             "packages", "plans", "technical", "phases", "presentation"}
    unknown, absent = sorted(set(t) - known - {"relay"}), sorted(known - set(t))
    need(not unknown and not absent, "Wrong task schema in .loom/task.json"
         + (". Unknown: " + ", ".join(unknown[:3])[:200] if unknown else "")
         + (". Missing: " + ", ".join(absent[:3]) if absent else ""))
    strange = sorted(set(map(str, t["risks"])) - RISKS) if type(t["risks"]) is list else []
    need(not strange, "Unknown risk: " + ", ".join(strange[:3])[:200] + ". Use " + ", ".join(sorted(RISKS)))
    mode = t["mode"]
    need(
        mode in MODES
        and string(t["owner"])
        and type(t["risks"]) is list
        and set(t["risks"]) <= RISKS
        and all(type(t[k]) is bool for k in ("two_pass", "design", "recipient")),
        "Check owner, mode and risks",
    )
    need(not t["risks"] or mode == "FULL", "Elevate to FULL for system changes")
    need(type(t["presentation"]) is list, "Invalid presentation paths")
    need(not t["two_pass"] or mode == "FULL", "TWO_PASS requires FULL")
    need(not t["recipient"] or mode == "FULL", "Cross-project work requires FULL")
    checks = {c["id"] for c in cfg["checks"] + cfg["models"]} | cfg.get("components", {}).get("names", {}).keys()
    need(type(t["requirements"]) is list and t["requirements"], "No requirements")
    ids, sources = set(), {}
    for r in t["requirements"]:
        key = identifier(r["id"])
        for path in cfg.get("components", {}).get("unsupported", []):
            import components
            need(r.get("check") in checks or components.identifier(path) != r.get("check"),
                 "%s names the check of %s. This file cannot run on its own now. Look for a test outside a class, a test "
                 "name that appears twice or a class without a base" % (key, ascii(path)[1:-1]))
        need(type(r.get("check")) is not str or r["check"] in checks,
             ("%s names the check %s, which no longer exists. Each test file is a check of its own here and unit means "
              "all of them. Defined: %s" if "topology" in cfg.get("components", {}) else
              "%s names the check %s, which .loom/project.json does not define. Defined: %s")
             % (key, ascii(r["check"])[:80], ", ".join(sorted(checks)[:20])
                + (" and %d more" % (len(checks) - 20) if len(checks) > 20 else "") or "none yet"))
        need(
            set(r) == {"id", "text", "source", "expect", "check"}
            and key not in ids
            and string(r["text"])
            and string(r["expect"])
            and r["check"] in checks,
            "Missing or duplicate requirement, expectation or check",
        )
        ids.add(key)
        source = r["source"]
        need(
            source in files and source not in (TASK, LOCK) and safe(root, source).is_file(),
            "Pin requirement sources in the project",
        )
        sources[source] = files[source]
    if t["recipient"]:
        received = packet(root)["body"]["requirements"]
        local = {r["id"]: (r["text"], r["expect"]) for r in t["requirements"]}
        need(
            all(local.get(r["id"]) == (r["text"], r["expect"]) for r in received),
            "Carry forward all incoming requirements and expected outcomes",
        )
        sources[INCOMING] = files[INCOMING]
    need(t["recipient"] == (INCOMING in files), "Declare handoff or remove unused incoming file")
    for name in files:
        if PurePosixPath(name).name.lower() in {
            "agents.md",
            "agents.override.md",
            "claude.md",
            "claude.local.md",
            "gemini.md",
            "skill.md",
        }:
            sources[name] = files[name]
    if "engineering" in cfg:
        for key in ("architecture", "contract"):
            path = cfg["engineering"].get(key)
            if path:
                need(path in files, "Pin engineering rules before E1")
                sources[path] = files[path]
    selected = {
        k: t[k]
        for k in ("id", "owner", "mode", "risks", "recipient", "design", "two_pass", "requirements")
    }
    return digest([selected, sources, settings(cfg), engine(), files.get(".loom/design.json")]), ids, sources


def author(a):
    need(
        set(a) == {"actor", "session", "provider", "summary"}
        and all(string(v) for v in a.values()),
        "Record author, provider, clean session and conclusion",
    )
    identifier(a["actor"])
    return a["actor"].casefold()


def workplan(t, ids, protected):
    need(
        type(t["decisions"]) is dict
        and set(t["decisions"]) == ids
        and all(string(v) for v in t["decisions"].values()),
        "Record a decision per requirement",
    )
    need(type(t["packages"]) is list and t["packages"], "No work package")
    paths, components, workers = set(), set(), set()
    for job in t["packages"]:
        need(
            set(job) in ({"worker", "paths", "components"}, {"worker", "paths", "components", "contracts"})
            and type(job["paths"]) is list
            and job["paths"]
            and type(job["components"]) is list and type(job.get("contracts", [])) is list,
            "Incomplete package",
        )
        workers.add(identifier(job["worker"]).casefold())
        for name in job["paths"]:
            need(string(name), "Name every file of a work package as text")
            parts = name.split("/")
            need(
                PurePosixPath(name).as_posix() == name
                and not any(s in ("", ".", "..") or s.casefold().rstrip(". ") == ".git" for s in parts)
                and parts[0].casefold() != ".loom"
                and name not in protected
                and not set(name) & set(":*?\\")
                and name.casefold() not in paths,
                "Protected, invalid or overlapping path in a work package: " + name[:200],
            )
            paths.add(name.casefold())
        for key in job["components"]:
            need(identifier(key).casefold() not in components, "Overlapping component ownership")
            components.add(key.casefold())
        contracts = [identifier(key).casefold() for key in job.get("contracts", [])]
        need(len(contracts) == len(set(contracts)), "Duplicate contract IDs")
    if t["mode"] == "MICRO":
        need(
            len(t["packages"]) == len(paths) == 1
            and len(components) <= 1
            and not t["plans"]
            and not t["technical"],
            "MICRO needs one local reversible change",
        )
    else:
        plans = t["plans"]
        need(type(plans) is list and len(plans) == 2, "Supply two independent plans")
        authors = [author(item) for item in plans + [t["technical"]]]
        need(
            len(set(authors)) == 3
            and len({i["session"].casefold() for i in plans + [t["technical"]]}) == 3
            and not set(authors) & workers
            and plans[0]["summary"] != plans[1]["summary"],
            "Separate planners, read-only technical review and implementers",
        )
    return paths


def scope(files):
    return {k: v for k, v in files.items() if not k.startswith(".loom/")}


def plan_stamp(e, t, baseline):
    return digest([e, {k: v for k, v in t.items() if k != "relay"}, baseline])


def rules(cfg, sources):
    """Digests of what E1 binds besides the task. A later reader sees which of it changed, but not how."""
    cfg = settings(cfg)
    config = {key: digest(value) for key, value in cfg.items() if key not in ("checks", "models")}
    config.update({"%s/%s" % (key, c["id"]): digest(c) for key in ("checks", "models") for c in cfg[key]})
    return dict(config=config, sources={name: digest(value) for name, value in sources.items()})


def rules_changed(b, cfg, sources):
    """Names that differ from the first E1. A task of an earlier version has no such record."""
    if "rules" not in b:
        return {}
    old, now = b["rules"], rules(cfg, sources)
    names = sorted({k for part in now for k in old[part].keys() | now[part].keys()
                    if old[part].get(k) != now[part].get(k)})
    return {"rules_changed": names} if names else {}


def revision(root, t, b, files, cfg):
    e, ids, protected = facts(root, t, files, cfg)
    need(e == b.get("E1"), "STALE E1. Recheck facts")
    if t["recipient"]:
        need(b.get("I1") == digest([e, packet(root)]), "Local I1 required")
    workplan(t, ids, protected)
    need(b.get("W1") == plan_stamp(e, t, b["baseline"]), "STALE W1. Recheck scope")
    latest = scope(files)
    revised = {k for k in b["documents"] if k in protected}
    changed = {
        k
        for k in latest.keys() | b["baseline"].keys()
        if latest.get(k) != b["baseline"].get(k) and k not in revised
    }
    outside = sorted(changed - {s for job in t["packages"] for s in job["paths"]})
    need(not outside, "Changes outside approved package: " + ", ".join(outside[:3])
         + (" and %d more" % (len(outside) - 3) if len(outside) > 3 else "")
         + ". Restore them or add them to a package. If they came with another branch, run w1 --base BRANCH")
    return changed, protected


def start_commit(root):
    """A task without committed history can still use ordinary package review."""
    if (root / ".git").exists():
        from lanes import git
        try:
            return git(root, "rev-parse", "--verify", "HEAD")
        except ValueError:
            pass
    return None


def git_names(root, *args, place="", personal=False):
    """NUL-delimited rows of one Git command in this project or in a repository inside it."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1")
    pins = ["core.fsmonitor=false", "core.hooksPath=" + os.devnull]
    if not personal:  # The inventory also reads files that only this person lets Git ignore.
        pins.append("core.excludesFile=")  # Inside a submodule Git for Windows refuses the name nul.
    try:
        rows = subprocess.check_output(
            ["git", *(part for pin in pins for part in ("-c", pin)), *args], cwd=root / place, env=env,
            stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        return [portable(row) for row in rows.decode("utf8").split("\0") if row]
    except (OSError, subprocess.SubprocessError, UnicodeError):
        raise ValueError("Git could not compare the files with the starting commit. Check git status") from None


def differing(root, commit, files, place=""):
    """Files that differ from a commit. Git compares with the settings of this computer, such as its line endings."""
    from lite import _blob_ids

    def git(*args):
        return git_names(root, *args, place=place)

    found = set(git("diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--ignore-submodules=none",
                    "--name-only", "-z", commit, "--"))
    others = set(git("ls-files", "--others", "--exclude-standard", "-z"))
    # Git shows a repository that it does not track as one folder.
    foreign = tuple(name for name in others if name.endswith("/"))
    found |= {n for n in files if n in others or foreign and n.startswith(foreign)}
    flagged = {row[2:]: row[0] for row in git("ls-files", "-v", "-z") if row[:2] not in ("H ", "M ")}
    modules = {}
    if flagged or found - files.keys():
        sparse = git("config", "--type=bool", "--default", "false", "--get", "-z", "core.sparseCheckout") == ["true"]
        for row in git("ls-tree", "-rz", commit):
            facts, _, name = row.partition("\t")
            mode, _, oid = facts.split()
            if mode == "160000":
                modules[name] = oid
            # These marks tell Git not to look, so only the content counts.
            elif name in flagged and not (sparse and name not in files and flagged[name] in "Ss") and (
                    oid not in _blob_ids(root, place + name, oid)):
                found.add(name)
    # Git reports a repository inside this one by its folder only. Reviewers and packages name files.
    for name in found - files.keys():
        inside = {n[len(name) + 1:]: v for n, v in files.items() if n.startswith(name + "/")}
        own = os.path.lexists(root / place / name / ".git")
        if not inside or name not in modules and not own:
            continue
        found.remove(name)
        changed = inside.keys()
        if name in modules and own:
            try:
                changed = differing(root, modules[name], inside, place + name + "/")
            except ValueError:
                pass  # This copy does not have the recorded commit, so nobody can tell what changed.
        found |= {name + "/" + n for n in changed}
    # Loomix writes these files itself. Finder files and other exclusions of the inventory belong to no task.
    return {n for n in found if n not in (TASK, INCOMING, LOCK) and not n.startswith(CACHE)}


def renew(root, b, files):
    """Take over files that are back at the starting commit. Every later edit then stays visible to W1."""
    known = b.get("before_start", [])
    now, base = scope(files), b.get("baseline", {})
    # Before the first W1 a file can also differ in its bytes only, for example in its line endings.
    other = set() if b.get("started") else {n for n in now.keys() | base.keys() if now.get(n) != base.get(n)}
    if not b.get("start_commit") or not known and not other:
        return False
    edited = differing(root, b["start_commit"], files)
    back = (set(known) | other) - edited
    for name in scope(dict.fromkeys(back)):
        base.pop(name, None)
        if name in files:
            base[name] = files[name]
    b["before_start"] = sorted(set(known) & edited)
    return bool(back)


def enclosing(root, name):
    """The innermost repository inside the project that holds this file, as a path that ends in a slash."""
    return next((str(p) + "/" for p in PurePosixPath(name).parents
                 if str(p) != "." and os.path.lexists(root / p / ".git")), "")


def aside(root, names, files, task):
    """Commands that set exactly these files aside and bring them back."""
    places = {}
    for name in names:
        place = enclosing(root, name)
        places.setdefault(place, []).append(name[len(place):])
    steps, back = [], []
    for place, own in sorted(places.items()):
        git = "git " + ("-C %s " % shlex.quote(place.rstrip("/")) if place else "")
        if place:
            outer = enclosing(root, place.rstrip("/"))
            linked = git_names(root, "ls-tree", "-z", "HEAD", "--", place[len(outer):-1], place=outer)
            need(linked and linked[0].startswith("160000 "), "The last commit of this project does not track the Git "
                 "repository in " + place[:-1] + ", so nobody would see what changed there. Start the task in that repository, "
                 "or add it as a submodule, commit that and start a task with another ID")
            inside = {n[len(place):]: v for n, v in files.items() if n.startswith(place)}
            need(set(own) & differing(root, "HEAD", inside, place), "The submodule " + place[:-1] + " is at another commit "
                 "than this project records. Commit that in this project, archive this task and start one with another ID")
        listed = shlex.join(own) if len(own) <= 10 else "FILES"
        marks = {row[2:]: row[0] for row in git_names(root, "ls-files", "-v", "-z", place=place) if row[2:] in own}
        for option, hidden in (("--no-assume-unchanged", [n for n in marks if marks[n].islower()]),
                               ("--no-skip-worktree", [n for n in marks if marks[n] in "Ss"])):
            if hidden:
                steps.append("%supdate-index %s -- %s" % (git, option, shlex.join(hidden) if len(hidden) <= 10 else "FILES"))
        # A stash fails on a path that only the index or only the commit contains.
        if marks.keys() != set(own) & set(git_names(root, "ls-tree", "-rz", "--name-only", "HEAD", place=place)):
            steps.append("%sreset -q -- %s" % (git, listed))
        ignored = git_names(root, "--literal-pathspecs", "ls-files", "--others", "--ignored", "--exclude-standard", "-z",
                            "--", *own[:100], place=place, personal=True)
        # Worktrees share one list of stashes. The name keeps them apart.
        steps.append("%sstash push -%s -m loomix-%s -- %s" % (git, "a" if ignored else "u", task, listed))
        back.append(git + "stash list")
    return "Run %s, then e1 and w1. Then find loomix-%s in %s and pop that entry" % (", then ".join(steps), task, " and ".join(back))


def unreviewed(root, b, t, files):
    """Work in a package from before the first E1 would look like the starting point. Nobody would review it."""
    own = sorted({name for job in t["packages"] for name in job["paths"]} & set(b.get("before_start", ())))
    if not own:
        return
    named = ", ".join(own[:3]) + (" and %d more" % (len(own) - 3) if len(own) > 3 else "")
    still = sorted(set(own) & differing(root, "HEAD", files))
    need(still, "Changed before the first E1 and committed since: " + named + ". Archive this task and start one "
         "with another ID from this commit")
    raise ValueError("Changed before the first E1: %s. This task would not review these changes. %s"
                     % (named, aside(root, still, files, t["id"])))


def merged(root, cfg, book, t, files, name):
    """Accept the files that an integrated branch brought. Each must hold exactly the bytes of that branch."""
    from lanes import OID, contains, git, mainline, tracked, unknown_main
    from lite import _blob_ids
    remote = mainline(root, cfg)
    leaves = {ref: leaf for branches in tracked(root).values() for leaf, ref in branches.items() if leaf != "HEAD"}
    known = {leaves[ref] for ref in remote if ref in leaves} | {
        x for x in (cfg.get("delivery"), cfg.get("execution", {}).get("branch")) if type(x) is str}
    # Without this limit any helper branch could carry files past the reviewers.
    if not known and git(root, "remote"):
        raise ValueError(unknown_main(root, cfg))
    known = known or {"main", "master"}
    here = git(root, "rev-parse", "--symbolic-full-name", "HEAD")
    names = {"refs/heads/" + name: name, "refs/remotes/" + name: leaves.get("refs/remotes/" + name)}
    refs = [row.split(" ") for row in git(root, "for-each-ref", "--format=%(refname) %(objectname)", *names).splitlines()]
    refs = [row for row in refs if row[0] in names]
    need(len(refs) == 1 and refs[0][0] != here, "Name the other branch that you merged, for example main or origin/main")
    ref, commit = refs[0]
    need(names[ref] in known, "This project integrates into " + ", ".join(sorted(known)))
    head = git(root, "rev-parse", "--verify", "HEAD")
    need(contains(root, head, commit), "Merge or rebase onto %s first" % name)
    if not (ref.startswith("refs/heads/") and cfg.get("delivery") == names[ref]):
        # Anybody can move a local branch or push to a fork. The fetched main branches show what was integrated.
        # A remote that was never fetched shows nothing.
        if not remote and git(root, "remote"):
            raise ValueError(unknown_main(root, cfg))
        behind = [other[len("refs/remotes/"):] for other in remote if not contains(root, other, commit)]
        need(not behind, "%s has commits that %s does not contain. Name the remote main branch, or integrate and "
                         "fetch first" % (name, " and ".join(behind)))
    # Equality with an old main is not evidence of a merge. In particular it would hide a
    # deletion of any file which existed only on the feature branch at the start of work.
    start = book.get("start_commit") or ""
    need(OID.fullmatch(start), "No Git revision at the first E1. Review the changed files in their packages")
    tip = book.get("merged_tip")
    need(not tip or OID.fullmatch(tip) and contains(root, commit, tip),
         "The integration branch no longer contains the previous merge. Review the changed files in their packages")
    bases = git(root, "merge-base", "--all", start, commit).splitlines()
    need(len(bases) == 1, "Ambiguous Git base. Review the changed files in their packages")

    def changed_between(a, b):
        names = git(root, "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--name-only", "-z",
                    a, b, "--", raw=True).decode("utf8").split("\0")
        return {portable(path) for path in names if path}

    previous = book.get("merged_paths", {})
    incoming = changed_between(bases[0], commit)
    divergent = changed_between(commit, head)
    listed = {}
    for row in git(root, "ls-tree", "-rz", commit, raw=True).decode("utf8").split("\0"):
        if row:
            facts, _, path = row.partition("\t")
            listed[portable(path)] = facts.split()
    latest, base = scope(files), book["baseline"]
    own = {s for job in t["packages"] for s in job["paths"]}
    carriage = git(root, "config", "--type=bool-or-str", "--default", "false", "--get", "core.autocrlf") == "true"

    def same(key):
        if key in divergent:
            return False
        # Compare a previously accepted path with its last integration, including a later revert.
        if key in previous:
            if previous[key] == listed.get(key):
                return False
        elif key not in incoming:
            return False
        if key not in listed or key not in latest:
            return key not in listed and key not in latest
        mode, kind, oid = listed[key]
        # Read the file itself. Index flags or a filter cannot hide an own edit on top of the merged version.
        if kind != "blob" or os.name != "nt" and (mode == "100755") != bool(latest[key][1]):
            return False
        if oid in _blob_ids(root, key, oid, False):
            return True
        # Other line endings are an edit too, unless Git itself writes them here.
        if oid not in _blob_ids(root, key, oid):
            return False
        ending = git(root, "ls-files", "--eol", "-z", "--", ":(literal)" + key, raw=True)
        if ending.split()[:2] != [b"i/lf", b"w/crlf"]:
            return False
        attrs = git(root, "check-attr", "-z", "text", "eol", "--", key).split("\0")
        return attrs[2] != "unset" and (attrs[5] == "crlf" or attrs[5] == "unspecified" and carriage)

    accepted = sorted(k for k in latest.keys() | base.keys() if latest.get(k) != base.get(k) and k not in own and same(k))
    need(accepted, "No changed file outside the packages matches an incoming change from " + name)
    need(git(root, "rev-parse", "--verify", "HEAD") == head, "HEAD changed. Review the merge again")
    if "targets" in cfg and "target_baseline" not in book:
        # A merge can change a shared input even when it changes no file assigned to this task.
        book["target_baseline"] = base.copy()
    book["merged_tip"] = commit
    for key in accepted:
        book.setdefault("merged_paths", {})[key] = listed.get(key)
        base.pop(key, None)
        if key in latest:
            base[key] = latest[key]
    return "w1 after merging %s %s with %d files" % (name, commit[:12], len(accepted))


def reviewers(t):
    return ["product"] if t["mode"] == "MICRO" else ["product", "technical"]


def current_issues(b, files):
    """Reopen the displayed result if a rejected revision returns, unless a reviewer cleared exactly that revision."""
    source = digest(scope(files))
    return {
        key: dict(item, status="open")
        if item["severity"] != "minor" and item["source"] == source != item.get("examined")
        else item
        for key, item in b["issues"].items()
    }


def earlier(b):
    """Say which files the reviewers cannot judge from this task alone."""
    files = b.get("before_start")
    if not files or not b.get("started"):
        return {}
    return {"before_start": dict(files=files[:20], note=EARLIER, **({"count": len(files)} if len(files) > 20 else {}))}


def outdated(root, t, b, files, cfg):
    """Does a checkpoint still cover the protected files as they are now?"""
    base = b.get("behavior")
    return bool(base) and (base.get("tree") != checkout(root) or guard(files, t, cfg) != base["guard"])


def renewal(t):
    return ("Set the changes in %s aside, for example with git stash, run w1, test and checkpoint, then bring them back"
            % ", ".join(t["presentation"][:3]))


def attach(root, p, files, cfg):
    if not active(root):
        need(INCOMING not in files, "Incoming handoff requires start --recipient")
        if ".loom/design.json" in files:
            from bridges import confirmed

            p["design"] = confirmed(root, files, None, p["level"])
            p["candidate"] = digest([p["candidate"], p["design"]])
        return
    t = read(root, TASK)
    b = book(root, t)
    changed, sources = revision(root, t, b, files, cfg)
    if "relay" in t:
        import relay

        relay.check_plan(root, t)
    need(not b.get("pause"), "Paused. Resolve the cause and resume")
    info = dict(
        id=t["id"],
        mode=t["mode"],
        E1=b["E1"],
        W1=b["W1"],
        I1=b.get("I1"),
        changed=sorted(changed),
        reviewers=reviewers(t),
        two_pass=t["two_pass"],
        providers=sorted({r["provider"] for r in t["plans"]}),
        requirements={r["id"]: r["check"] for r in t["requirements"]},
        ledger=ledger(b),
        issues={k: v["status"] for k, v in current_issues(b, files).items()},
        **rules_changed(b, cfg, sources),
        **earlier(b),
    )
    if t["mode"] != "FULL":
        from escalation import assess
        scope_need = assess(task=t, changed=changed, engineering=cfg.get("engineering", {}))
        if scope_need["risk"] == "critical":
            p["missing"].append("FULL scope review")
    if not changed:
        p["missing"].append("implementation")
    if any(v != "resolved" for v in info["issues"].values()):
        p["missing"].append("open findings")
    if t["two_pass"]:
        base = b.get("behavior")
        if not base or base["w1"] != b["W1"]:
            p["missing"].append(FIRST_PASS)
        elif base["source"] == digest(scope(files)):
            p["missing"].append(SECOND_PASS)
        elif outdated(root, t, b, files, cfg):
            raise Stuck("TWO_PASS changed tests or non-presentation inputs after the checkpoint. Restore them, or renew "
                        "the first pass. " + renewal(t), "w1")
        else:
            info["behavior"] = base
    if (t["design"] or ".loom/design.json" in files) and (not t["two_pass"] or "behavior" in info):
        from bridges import confirmed

        info["design"] = confirmed(root, files, t, p["level"])
    p["task"] = info
    p["review"] = True
    p["candidate"] = digest([p["candidate"], info])
    if "completion" in cfg:
        import completion
        completion.documentation(root, p, files, cfg, b["baseline"])


def brief(t, b, result, a, shared=None, unknown=()):
    """Project only bounded identifiers and current checks. Never replay free text."""
    limit = 8
    flags = ("recipient", "two_pass", "design")
    need(
        t["mode"] in MODES
        and type(t["risks"]) is list
        and set(t["risks"]) <= RISKS
        and all(type(t[k]) is bool for k in flags),
        "Check task mode, risks and flags",
    )
    findings = {}
    opened = 0
    for key, issue in result["issues"].items():
        need(
            issue["status"] in ("open", "resolved")
            and issue["severity"] in ("blocker", "major", "minor"),
            "Check issue status and severity",
        )
        if issue["status"] == "open":
            opened += 1
            if opened <= limit:
                findings[identifier(key)] = issue["severity"]
    out = dict(
        task=identifier(t["id"]),
        mode=t["mode"],
        risks=sorted(set(t["risks"])),
        state=result["state"],
        next=result["next"],
        paused=bool(b.get("pause")),
        # The reason of a pause is private free text. Other reasons are fixed sentences of this program.
        **({"reason": result["reason"][:300]} if "reason" in result and not b.get("pause") else {}),
        **({"missing": result["missing"][:limit]} if result.get("missing") else {}),
        requirements=[identifier(r["id"]) for r in t["requirements"][:limit]],
        issues=findings,
        issue_view="snapshot" if unknown else "current",
        counts=dict(
            requirements=len(t["requirements"]),
            decisions=len(t["decisions"]),
            packages=len(t["packages"]),
            open=opened,
            missing=len(result["missing"]) if "missing" in result else None,
        ),
        **{k: t[k] for k in flags},
    )
    if shared:
        from orca import assignment

        def identity(m):
            if m is None:
                return None
            need(
                m["role"] in ("worker", "planner", "advisor", "product", "technical")
                and re.fullmatch("[A-Za-z0-9][A-Za-z0-9_.:/+@-]{0,127}", m["model"]),
                "Check relay identity",
            )
            fields = {k: identifier(m[k]) for k in ("actor", "session", "provider", "agent")}
            return dict(fields, model=m["model"], role=m["role"])

        member, state = assignment(shared, getattr(a, "session", None))
        out["relay"] = dict(
            phase=shared["phase"],
            revision=shared["revision"],
            owner=identity(shared["owner"]),
            diverse=bool(shared["diverse"]),
            member=identity(member),
            assignment=state,
            task_changed=t != shared["task"],
            unknown=[identifier(k) for k in unknown[:limit]],
            unknown_count=len(unknown),
        )
        if state != "current" and not unknown:
            return dict(out, state="BLOCKED", next="relay show, confirm --session")
    return dict(out, **{k: result[k] for k in ("candidate", "pending", "W2", "escalation", "engineering",
                                              "recovery", "before_review") if k in result},
                **{k: result[k][:limit] for k in ("rules_changed",) if k in result})


def command(root, a):
    cmd = a.command
    if cmd == "start":
        return start(root, a)
    if cmd == "archive" and a.unresolved and not safe(root, TASK).is_file() and safe(root, BOOK).is_file():
        return lost(root, a)
    need(active(root), "Use start to create a managed task")
    t = read(root, TASK)
    exclusions = set() if cmd == "status" else None
    if cmd == "status" and "relay" in t:
        import relay

        s = relay.local(root, t)
        summary = {
            k: s.get(k, {}) for k in ("owner", "revision", "members", "dispatches", "diverse")
        }
        pending = [
            key for key, entry in summary["dispatches"].items() if entry["status"] == "unknown"
        ]
        if pending:
            result = dict(
                task=t["id"],
                mode=t["mode"],
                state="BLOCKED",
                next="orca reconcile",
                requirements=t["requirements"],
                issues=s["book"]["issues"],
                relay=summary,
                reason="Check the Orca launch before continuing. Session " + ", ".join(pending),
            )
        else:
            files = inventory(root, exclusions=exclusions)
            result = dict(status(root, t, s["book"], files, config(root, files), a, exclusions), relay=summary)
        if getattr(a, "brief", False):
            return brief(t, s["book"], result, a, s, pending)
        return result
    b = book(root, t, moved=cmd == "archive")
    files = inventory(root, exclusions=exclusions)
    cfg = config(root, files)
    if cmd == "archive":
        path = CACHE + "archive/" + identifier(t["id"]) + ".json"
        need(a.task == t["id"] and string(a.reason), "Confirm task id and archive reason")
        if "relay" not in t and not safe(root, BOOK).exists() and safe(root, path).is_file():
            # An interrupted archive already saved everything. Only the task file is left.
            data = read(root, path)
            if data["task"] == t and data["ledger"]["history"]:
                safe(root, TASK).unlink()
                left = sorted(k for k, v in data["ledger"]["issues"].items() if v["status"] == "open")
                return dict(archived=t["id"], **{k: data[k] for k in ("accepted",) if k in data},
                            **({"unresolved": left} if left else {}))
        data = dict(task=t, ledger=b, reason=a.reason)
        left, passed = settle(root, t, b, files, cfg, a)
        if safe(root, path).exists():
            saved = read(root, path)
            need({k: saved.get(k) for k in data} == data, "Archive exists")
            passed = saved.get("accepted", passed)
        if "relay" in t:
            import relay

            relay.close(root, t, a.reason, b)
        if not safe(root, path).exists():
            # The shared ledger restores and compares its own archive without this field.
            save(root, path, data if "relay" in t else dict(data, accepted=passed))
        safe(root, BOOK).unlink(missing_ok=True)
        safe(root, TASK).unlink()
        if "relay" in t:
            safe(root, relay.REF).unlink(missing_ok=True)
        return dict(archived=t["id"], accepted=passed, **({"unresolved": left} if left else {}))
    if cmd == "pause":
        need(string(a.reason) and not b.get("pause"), "Record one reason")
        b["pause"] = a.reason
    elif cmd == "resume":
        need(b.get("pause") and string(a.reason), "Record resolution")
        b.pop("pause")
        b["resumed"] = a.reason
    elif cmd == "status":
        result = status(root, t, b, files, cfg, a, exclusions)
        return brief(t, b, result, a) if getattr(a, "brief", False) else result
    else:
        need(not b.get("pause"), "Paused")
        e, ids, protected = facts(root, t, files, cfg)
        if cmd == "e1":
            if "mode" in b:
                need(MODES.index(t["mode"]) >= MODES.index(b["mode"]), "Do not lower mode")
            if "completion" in cfg or "completion" in b or "execution" in cfg:
                import completion
                completion.retain(b, cfg, files)
            fresh = renew(root, b, files)
            if b.get("E1") == e:
                if fresh:
                    note(root, b, cmd)
                elif "relay" in t:
                    import relay
                    if relay.local(root, t)["task"] != t:
                        for key in ("W1", "behavior"):
                            b.pop(key, None)
                        note(root, b, cmd)
                return {"E1": e}
            need(
                set(b.get("policies", []))
                <= set(k for k in ("two_pass", "recipient", "design") if t[k]),
                "Required gates cannot be removed",
            )
            adapters = (
                sorted(read(root, ".loom/design.json")) if ".loom/design.json" in files else []
            )
            need(set(b.get("adapters", [])) <= set(adapters), "Do not drop active design checks")
            engineering = sorted(cfg.get("engineering", {}))
            need(set(b.get("engineering", [])) <= set(engineering),
                 "Do not remove active engineering checks")
            if engineering:
                b["engineering"] = engineering
            b["adapters"] = adapters
            b["policies"] = [k for k in ("two_pass", "recipient", "design") if t[k]]
            b.setdefault("documents", [k for k in protected if k.endswith((".txt", ".md"))])
            b.update(E1=e, mode=t["mode"])
            if "baseline" not in b:
                b["rules"] = rules(cfg, protected)
                b["start_commit"] = start_commit(root)
                if b["start_commit"]:
                    b["before_start"] = sorted(differing(root, b["start_commit"], files))
                if "final_scope" in cfg:
                    import final_scope
                    b["scope_anchor"] = final_scope.anchor(root, files, cfg)
                if "targets" in cfg:
                    b["target_policy"] = digest(cfg)
            b.setdefault("baseline", scope(files))
            for k in ("I1", "W1", "behavior"):
                b.pop(k, None)
        elif cmd == "i1":
            need(t["recipient"] and b.get("E1") == e, "Check local E1 and recipient")
            b["I1"] = digest([e, packet(root)])
        elif cmd == "w1":
            need(
                b.get("E1") == e
                and (not t["recipient"] or b.get("I1") == digest([e, packet(root)])),
                "Check E1/I1 first",
            )
            workplan(t, ids, protected)
            if "relay" in t:
                import relay
                from coordination import exclusive

                relay.check_plan(root, t)
                exclusive(root, t, "Shared scope overlaps an approved task. Coordinate ownership before W1")
            if getattr(a, "base", None):
                cmd = merged(root, cfg, b, t, files, a.base)
            if not b.get("started"):
                early = sorted(k for k in scope(files).keys() | b["baseline"].keys()
                               if scope(files).get(k) != b["baseline"].get(k))
                named = ", ".join(early[:3])
                edited = sorted(set(early) & differing(root, "HEAD", files)) if early and b.get("start_commit") else early
                need(edited or not early or set(early) & differing(root, b["start_commit"], files),
                     "These files are back at the starting commit: " + named + ". Run e1 again, then w1")
                need(edited or not early, "A commit changed files between E1 and the first W1: " + named + ". If a merge brought them and they "
                     "belong to no package, run w1 --base BRANCH. Otherwise archive this task and start one with another "
                     "ID from this commit")
                need(not early, "Reconcile early changes before first W1: " + named + ". " + (
                    aside(root, edited, files, t["id"]) if b.get("start_commit") else "Set them aside, run w1 and bring them back"))
            unreviewed(root, b, t, files)  # A package can also gain such a file later.
            b["started"] = True
            value = plan_stamp(e, t, b["baseline"])
            if value == b.get("W1"):
                revision(root, t, b, files, cfg)  # An unchanged plan still has to cover every changed file.
                if not outdated(root, t, b, files, cfg):
                    return {"W1": value, **earlier(b)}
                b.pop("behavior")
                note(root, b, cmd)
                return {"recorded": cmd, "task": t["id"], **earlier(b),
                        "checkpoint": "The protected files changed, so the first pass starts again. " + renewal(t)}
            b["W1"] = value
            b.pop("behavior", None)
        else:
            revision(root, t, b, files, cfg)
            key = identifier(a.issue)
            if cmd == "raise-issue":
                need(
                    key not in b["issues"] and a.requirement in ids and string(a.reason),
                    "Check finding and requirement",
                )
                b["issues"][key] = dict(
                    status="open",
                    reason=a.reason,
                    requirement=a.requirement,
                    severity=a.severity,
                    source=digest(scope(files)),
                )
            else:
                need(key in b["issues"], "Unknown finding " + key)
                item = b["issues"][key]
                if a.withdrawn_by:
                    # Use the effective status when a previously rejected revision returns.
                    b["issues"][key] = current_issues(b, files)[key]
                    note(root, b, cmd, withdraw(root, t, b["issues"][key], files, a))
                    return {"withdrawn": key, "task": t["id"], "next": "status"}
                need(
                    item["status"] == "open"
                    and string(a.reason)
                    and (item["severity"] == "minor" or item["source"] != digest(scope(files))),
                    "Fix before resolving. If the finding was a mistake, an independent reviewer can "
                    "withdraw it with --withdrawn-by and evidence",
                )
                item.update(status="resolved", decision=a.reason)
    note(root, b, cmd)
    return {"recorded": cmd, "task": t["id"], **(earlier(b) if cmd.startswith("w1") else {})}


def withdraw(root, t, item, files, a):
    """Close a mistaken finding without a code change. Authors cannot do this alone.

    Return the reviewer's entry in a shared journal.
    """
    member = None
    who = identifier(a.withdrawn_by)
    need(item["status"] == "open" and string(a.reason) and 20 <= len(a.reason) <= 1000,
         "Describe the evidence that this finding is wrong")
    need(who.casefold() not in authors(t), "Only a reviewer who did not plan or write this work may withdraw a finding")
    if "relay" in t:
        import relay
        s = relay.local(root, t)
        member = next((m for m in (relay.assigned(s, role) for role in reviewers(t))
                       if m and m["actor"] == who and m["session"] == a.session), None)
        need(member, "Use the assigned reviewer and session to withdraw a finding")
        launch = s.get("dispatches", {}).get(member["session"], {})
        need(launch.get("status") != "stopped" and launch.get("outcome") != "stopped" and not launch.get("finished"),
             "This specialist already stopped or finished. Assign a new reviewer")
    item.update(status="resolved", decision=a.reason, withdrawn=who, examined=digest(scope(files)))
    return member


def status(root, t, b, files, cfg, a, exclusions):
    from gate import evidence, original
    from workspace import _plan

    state, step = "INTAKE", "e1"
    changed = []
    result = dict(
        task=t["id"],
        mode=t["mode"],
        history=b["history"],
        requirements=t["requirements"],
        issues=current_issues(b, files),
        recipient=t["recipient"],
        two_pass=t["two_pass"],
    )
    if ".loom/design.json" in files:
        from bridges import audit

        try:
            result["design"] = audit(root, files, t, a.level, preview=True)
            result["design"].pop("changes", None)
        except (ValueError, OSError, KeyError, TypeError, AttributeError, IndexError):
            result["design"] = {"error": "Incomplete design evidence"}
    try:
        if b.get("pause"):
            state, step = "BLOCKED", "resume"
            result["reason"] = b["pause"]
        elif b.get("E1"):
            state = "STALE"
            e, _, sources = facts(root, t, files, cfg)
            result.update(rules_changed(b, cfg, sources))
            need(e == b["E1"], "Recheck facts")
            if t["recipient"] and "I1" not in b:
                state, step = "EVIDENCE_COMPLETE", "i1"
            elif not b.get("W1"):
                state, step = "EVIDENCE_COMPLETE", "w1"
            else:
                step = "w1"
                if b["W1"] == plan_stamp(e, t, b["baseline"]):
                    # Only a file outside the packages can be wrong now. Repeating W1 would change nothing.
                    step = "restore files outside the packages or add them, then w1"
                revision(root, t, b, files, cfg)
                state, step = "PLAN_APPROVED", "design --record" if t["design"] else "plan"
                routing = hasattr(a, "route_view")
                if routing:
                    route_lock = read(root, LOCK)
                p, _ = _plan(root, a.level, files, cfg, exclusions=exclusions)
                if routing:
                    a.route_view.append((p, cfg, route_lock, files))
                key = p["candidate"]
                changed = p["task"]["changed"]
                result.update(candidate=key, missing=p["missing"])
                if "engineering" in p:
                    result["engineering"] = p["engineering"]
                if p["missing"]:
                    step = "implement"
                    if "implementation" not in p["missing"] and set(p["missing"]) & set(p["obligations"]):
                        step = "add checks that cover the missing obligations"
                    if p["missing"] == ["documentation review"]:
                        step = "plan and finish --docs"
                    if "FULL scope review" in p["missing"]:
                        step = "rescope to FULL and repeat e1 and w1"
                    if all(gap.startswith("engineering/") for gap in p["missing"]):
                        step = "plan and refresh engineering evidence"
                    if "open findings" in p["missing"] and any(
                        item["status"] == "open" for item in b["issues"].values()
                    ):
                        step = "resolve"
                    if t["two_pass"] and not b.get("behavior"):
                        if set(p["missing"]) == {FIRST_PASS}:
                            step = "test then checkpoint"
                        elif set(p["missing"]) == {FIRST_PASS, "documentation review"}:
                            step = "plan and finish --docs"
                else:
                    from admission import BEFORE_REVIEW, advise, progress
                    state, step = progress(root, p, cfg)
                    advice, step = advise(root, p, cfg, files, state, step)
                    if step == "admit review":
                        result["before_review"] = BEFORE_REVIEW
                    if advice:
                        result["recovery"] = advice
                    path = CACHE + key + ".json"
                    if step == "qualify" and safe(root, path).exists():
                        obj = read(root, path)
                        if obj["status"] in ("qualified", "reviewing", "reviewed", "sealed"):
                            original(obj, "qualified")
                            state, step = "DUAL_REVIEW", "review"
                            result["pending"] = sorted(
                                set(reviewers(t)) - set(obj.get("reviews", {}))
                            )
                            if obj["status"] == "reviewed":
                                state, step = "REVIEWED", "seal"
                            if obj["status"] == "sealed":
                                evidence(root, p, cfg, "verify")
                                from completion import after_verify
                                state, step = "READY", after_verify(root, cfg)
                                result["W2"] = "PASS"
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        state = "STALE" if state == "STALE" else "BLOCKED"
        result["reason"] = str(exc) if told(exc) else "Check project files"
        step = getattr(exc, "step", step)
    if state not in ("BLOCKED", "STALE"):
        from escalation import assess
        from workspace import policy
        profiles, level, _ = policy(read(root, LOCK)["discovery"], cfg, a.level)
        result["escalation"] = assess(root=root, task=t, issues=result["issues"], level=level,
                                      profiles=profiles, candidate=result.get("candidate"),
                                      e1=b.get("E1"), changed=changed,
                                      engineering=cfg.get("engineering", {}))
    return dict(state=state, next=step, **result)


def guard(files, t, cfg):
    # Presentation edits are explicit. Never permit test sources to change between passes.
    allow = set(t["presentation"])
    paths = {name for j in t["packages"] for name in j["paths"]}
    import posixpath

    commands = {
        posixpath.normpath(a.split("=", 1)[-1].replace("\\", "/")).casefold()
        for c in cfg["checks"] + cfg["models"] + cfg.get("preflight", {}).get("adapters", [])
        for a in c["argv"]
    }
    need(
        allow
        and allow <= paths
        and not any(
            a == name.casefold() or a.endswith("/" + name.casefold())
            for name in allow
            for a in commands
        )
        and not any(
            re.search(r"(^|[./_-])(tests?|checks?|adapters?|fixtures?|qa)([./_-]|$)", name, re.I)
            for name in allow
        ),
        "Declare presentation sources excluding test adapters",
    )
    return digest({k: v for k, v in scope(files).items() if k not in allow})


def checkpoint(root, p, cfg, candidate):
    from gate import original, validate, verify_reports

    need(
        "task" in p and p["task"]["two_pass"] and p["candidate"] == candidate,
        "Confirm exact TWO_PASS candidate",
    )
    t = read(root, TASK)
    b = book(root, t)
    need("behavior" not in b, "Checkpoint already recorded. Revisit the plan and W1 to change it")
    obj = read(root, CACHE + candidate + ".json")
    need(
        obj["status"] == "tested"
        and p["task"]["changed"]
        and set(p["missing"]) <= {FIRST_PASS},
        "Complete first pass tests",
    )
    original(obj, "tested")
    validate(obj["record"], p, cfg)
    verify_reports(root, cfg, obj["record"])
    r = obj["record"]
    files = inventory(root)
    b["behavior"] = dict(
        tree=checkout(root),
        w1=b["W1"],
        source=digest(scope(files)),
        guard=guard(files, t, cfg),
        level=p["level"],
        candidate=candidate,
        run=r["run"],
        checks=r["checks"],
        models=r["models"],
    )
    note(root, b, "checkpoint")
    return {"checkpoint": candidate}


def compare(p, record):
    behavior = p.get("task", {}).get("behavior")
    if behavior:
        need(
            behavior["level"] == p["level"]
            and behavior["run"] != record["run"]
            and digest(behavior["checks"]) == digest(record["checks"])
            and digest(behavior["models"]) == digest(record["models"]),
            "Repeat the behavior suite with the same scope",
        )


def authors(t):
    used = {t["owner"].casefold(), *(w["worker"].casefold() for w in t["packages"])}
    if t["mode"] != "MICRO":
        used.update(author(u) for u in t["plans"] + [t["technical"]])
    return used


def approvals(root, p, obj, command, candidate, reviewer, finding, role, decision="approve", cfg=None):
    t = read(root, TASK)
    reviews = obj.get("reviews", {})
    required = reviewers(t)
    need(type(reviews) is dict and set(reviews) <= set(required), "Unknown review")
    if command == "review":
        need(
            obj["status"] in ("qualified", "reviewing")
            and candidate == p["candidate"]
            and role in required
            and role not in reviews,
            "Check review role, status and candidate",
        )
        reviews[role] = dict(reviewer=reviewer, finding=finding, record=digest(obj["record"]))
    if "relay" in t:
        import relay

        relay.check_reviews(root, t, reviews, role if command == "review" else None, obj["record"]["run"])
    used = authors(t)
    for item in reviews.values():
        person = identifier(item["reviewer"]).casefold()
        need(person not in used and item["record"] == digest(obj["record"]),
             "Use separate independent reviewers for this result. The owner, a planner or a worker cannot review it")
        need(string(item["finding"]) and len(item["finding"]) >= 12,
             "Describe in at least 12 characters what you checked and which counterexample you tried")
        used.add(person)
    pending = sorted(set(required) - set(reviews))
    if command == "review" and decision == "changes":
        from admission import reject
        return reject(root, p, cfg, obj, role, reviews.pop(role))
    if command == "review":
        obj.update(status="reviewing" if pending else "reviewed", reviews=reviews)
        save(root, CACHE + p["candidate"] + ".json", obj)
        return dict(status=obj["status"], candidate=p["candidate"], pending=pending)
    need(not pending and obj["status"] in ("reviewed", "sealed"), "Independent review pending")


def handoff(root, p, cfg):
    from gate import evidence

    proof = evidence(root, p, cfg, "verify")
    t = read(root, TASK)
    checks = dict(proof["checks"])
    from components import proofs
    for name in {r["check"] for r in t["requirements"]} - checks.keys() - proof["models"].keys():
        # The recipient knows no default suite, so its parts travel as one result.
        parts = [checks[k] for k in proofs(cfg, name)]
        checks[name] = {k: sum(part[k] for part in parts) for k in parts[0]}
    body = dict(
        id=t["id"],
        requirements=t["requirements"],
        decisions=t["decisions"],
        W2="PASS",
        candidate=p["candidate"],
        seal=proof["seal"],
        checks=checks,
        models=proof["models"],
        artifacts=p["artifacts"],
        facts=p["task"]["E1"],
    )
    path = CACHE + "handoff-" + proof["seal"] + ".json"
    data = dict(body=body, digest=digest(body))
    if safe(root, path).exists():
        need(read(root, path) == data, "Existing handoff changed")
    else:
        save(root, path, data)
    return dict(path=path, digest=data["digest"], state="READY_FOR_HANDOFF")
