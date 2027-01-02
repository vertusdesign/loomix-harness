"""Freeze an exact candidate after independent review, before expensive work."""

import re
import secrets
import sys
import shutil
import time
from contextlib import contextmanager, nullcontext

import check_inputs
import flow
import workspace as ws
from workspace import need

CAUSES = ("defect", "requirement", "evidence", "integration", "environment")
DONE = ("qualified", "reviewing", "reviewed", "sealed")
INTERRUPTED = "the last run was interrupted and no check failed. Repeat it with --reason retry"
BEFORE_REVIEW = "Batch related fixes, check counterexamples and challenge the combined diff before freezing"
REFUSAL = re.compile(r"\W*(?:I\s+)?(?:(?:do not|don't|cannot|can't)\s+approve\b|not approved\b|"
                     r"reject\s+the\s+(?:change|candidate|work|patch|PR)\b|(?:reject(?:ed)?|changes (?:requested|required))"
                     r"(?=\s*(?:[.,:;!?()-]|\Z|(?:this|it|because)\b)))", re.I)


def register(sub):
    parser = sub.add_parser("admit", allow_abbrev=False, help="Review scope and freeze before qualification")
    parser.add_argument("action", choices=("status", "plan", "ready", "review", "defer", "reopen"))
    parser.add_argument("--brief", action="store_true", help="Summarize case counts in a preview")
    parser.add_argument("--level", choices=ws.LEVELS)
    parser.add_argument("--decision", choices=("approve", "changes"), default="approve")
    parser.add_argument("--role", choices=("product", "technical"))
    parser.add_argument("--cause", choices=CAUSES)
    for name in ("candidate", "reviewer", "finding", "author", "reason", "trust"):
        parser.add_argument("--" + name)


def roles(p, cfg):
    if "task" in p:
        return p["task"]["reviewers"]
    if p["review"]:
        return ["product", "technical"]
    if "topology" in cfg.get("components", {}) and "delivery" not in cfg:
        return []
    return ["product"] if {"delivery", "reports", "admission"} & set(cfg) else []


def location(p, candidate=None):
    task = p.get("task", {}).get("id")
    return ws.CACHE + "freeze/" + (candidate or ws.digest(task)) + ".json"


def revisions(root, cfg):
    import lanes
    if "delivery" in cfg:
        return list(lanes.Queue(root, cfg["delivery"]).revisions())
    if (root / ".git").exists():
        status = lanes.git(root, "status", "--porcelain=v2", "--branch", "--untracked-files=no")
        oid, branch = status.splitlines()[:2]
        need(oid.startswith("# branch.oid ") and branch.startswith("# branch.head "),
             "Check Git identity")
        return [oid, branch]
    return []


def carried(root, p, cfg, data):
    """Return the revision that covers this work.

    Committing exactly the reviewed files adds a descendant with the same candidate. The
    freeze keeps its recorded revision then. Delivery and native reports stay bound to exact revisions.
    """
    before = data.get("git") if data.get("candidate") == p["candidate"] else None
    return covered_revision(root, cfg, before)


def covered_revision(root, cfg, before):
    """Use the same commit rules for a live review and an archived local baseline."""
    import lanes
    now = revisions(root, cfg)
    if ({"delivery", "reports"} & set(cfg) or now == before or not now or not before
            or now[1] != before[1]):
        return now
    old, new = (row[0].rpartition(" ")[2] for row in (before, now))
    rows = lanes.git(root, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all",
                     raw=True).decode("utf8", "replace").split("\0")
    if any(row and not row.startswith("?? ") for row in rows):
        return now
    # Git status can hide tracked edits or omit untracked files. Check every reviewed input.
    tracked = lanes.git(root, "ls-files", "-v", "-z").split("\0")
    if any(row and not row.startswith("H ") for row in tracked):
        return now
    names = {ws.portable(row[2:]) for row in tracked if row}
    if ws.inventory(root, False).keys() - names - {flow.TASK, flow.INCOMING, ".loom/design.json"}:
        return now
    try:
        if old != "(initial)":
            lanes.git(root, "merge-base", "--is-ancestor", old, new)
        if sys.platform == "win32":
            # A Windows working tree cannot attest to Git's executable bit.
            def executables(commit):
                if commit == "(initial)":
                    return set()
                files = lanes.git(root, "ls-tree", "-rz", commit).split("\0")
                return {row.split("\t", 1)[1] for row in files if row.startswith("100755 ")}

            if executables(old) != executables(new):
                return now
    except ValueError:
        return now
    return before


def stored(root, path):
    if not ws.safe(root, path).exists():
        return {}
    data = ws.read(root, path)
    need(ws.digest(data["body"]) == data["digest"], "Damaged freeze evidence. Reopen")
    return data["body"]


def finished(root, p, data):
    """Outside a task every change uses the same record. A sealed and delivered result ends its piece of work."""
    if "task" in p or data.get("status") != "frozen" or current(root, data).get("status") != "sealed":
        return False
    branch = ws.config(root).get("delivery")
    if not branch:
        return True
    import lanes
    try:
        return lanes.contains(root, "refs/heads/" + branch, data["git"][0])
    except ValueError:
        return False


def read(root, p):
    data = stored(root, location(p))
    if "task" in p or data.get("candidate") == p["candidate"]:
        return data
    # The reviews of a finished result hold no other change, and its evidence stays valid for its own files.
    return stored(root, location(p, p["candidate"])) or ({} if finished(root, p, data) else data)


def write(root, p, body):
    try:
        prior = stored(root, location(p))
    except (ValueError, KeyError, TypeError):
        prior = {}  # Reopening is the way out of a damaged record.
    place, own = location(p), location(p, p["candidate"])
    if "task" not in p and prior.get("candidate") not in (None, p["candidate"]):
        if finished(root, p, prior):
            ws.save(root, location(p, prior["candidate"]), dict(body=prior, digest=ws.digest(prior)))
        elif ws.safe(root, own).exists():
            place = own  # A return to a finished result must not take the reviews of the next change.
    ws.save(root, place, dict(body=body, digest=ws.digest(body)))
    if "task" not in p and place != own:
        ws.safe(root, own).unlink(missing_ok=True)


def current(root, p):
    name = ws.CACHE + p["candidate"] + ".json"
    return ws.read(root, name) if ws.safe(root, name).is_file() else {}


def frozen(root, p, cfg, promoted=False, *, starting=False):
    if not roles(p, cfg):
        return {}
    data = read(root, p)
    need(not p["missing"] and data.get("status") == "frozen"
         and data["candidate"] == p["candidate"] and set(data["reviews"]) == set(roles(p, cfg))
         and all(r["decision"] == "approve" for r in data["reviews"].values()),
         "Finish independent admit review on this candidate first. Reopen stale work")
    rev = carried(root, p, cfg, data)
    need(rev == data["git"] or (promoted and "delivery" in cfg and rev[0] == rev[1] == data["git"][0]),
         "Git changed after pre-review. Reopen for integration")
    if starting and "task" in p:
        task = ws.read(root, flow.TASK)
        if "relay" in task:
            import relay
            state = relay.local(root, task)
            for role, entry in data["reviews"].items():
                member = relay.assigned(state, role)
                need(entry["identity"] == member, "Pre-review assignment changed. Reopen")
                dispatch = state.get("dispatches", {}).get(member["session"], {})
                need(dispatch.get("outcome") != "stopped", "Pre-review stopped. Reopen")
    return data


def progress(root, p, cfg):
    data = read(root, p)
    if roles(p, cfg):
        if data.get("status") == "changes":
            return "CHANGES_REQUESTED", "admit reopen"
        if data.get("status") != "frozen":
            return "PRE_REVIEW", "admit review"
        try:
            frozen(root, p, cfg, promoted=current(root, p).get("status") == "sealed")
        except ValueError:
            return "REOPEN", "admit reopen"
    elif current(root, p).get("status") == "rejected":
        return "CHANGES_REQUESTED", "admit reopen"
    return "IMPLEMENTING", "qualify"


def work(p, files):
    """What the reviewers looked at, without the terminal and the level."""
    return ws.digest([files, p["engine"], {k: v for k, v in p.get("task", {}).items() if k != "design"}])


def elsewhere(root, p, cfg, files):
    """Reviews of exactly this work can belong to another level or terminal. Reopening would discard them."""
    if not roles(p, cfg):
        names = [] if current(root, p) else check_inputs.drift(root, cfg)
        return (check_inputs.explain(names), "inspect-environment") if names else None
    data = stored(root, location(p))
    if (data.get("candidate") in (None, p["candidate"]) or data["status"] == "changes"
            or data.get("work") != work(p, files)):
        return None
    if data["level"] != p["level"]:
        return ("The recorded reviews belong to --level %s. Repeat this command with that level first. Use admit reopen "
                "only for new reviews at --level %s" % (data["level"], p["level"]),
                "repeat with --level " + data["level"])
    if data["inputs"] == ws.digest(p["inputs"]):
        return None
    names = check_inputs.drift(root, cfg)
    return ("The recorded reviews belong to another terminal or system version"
            + (". Different here: " + ", ".join(names[:5]) if names else "")
            + ". Continue in the original terminal. If it no longer exists, use admit reopen --cause environment",
            "inspect-environment")


def integrable(root, cfg):
    """With delivery a review covers one exact commit. Refuse a state that qualification could never accept."""
    import lanes
    branch = cfg["delivery"]
    lanes.committed(root, "Commit the change before the first review. This project qualifies exact commits")
    head, base = lanes.Queue(root, branch).revisions()
    need(head != base, "Commit the change on a branch of its own before the first review. This revision has no commit "
         "beyond " + branch)
    need(lanes.contains(root, head, base), "Merge or rebase onto %s before the first review. This revision does not "
         "contain it. In a task run w1 --base %s afterwards" % (branch, branch))


def advise(root, p, cfg, files, state, step):
    """One explanation for status and admit status. It changes neither eligibility nor evidence."""
    other = elsewhere(root, p, cfg, files)
    if other:
        return other
    if step == "admit review" and "delivery" in cfg:
        try:
            integrable(root, cfg)
        except ValueError as error:
            return str(error), "commit and integrate, then admit review"
    advice = recovery(root, p, cfg, state, step)
    if advice and step == "qualify":
        step = "qualify --reason retry" if advice == INTERRUPTED else "inspect-attempt"
    return advice, step


def recovery(root, p, cfg, state, step):
    """Suggest the next action. A suggestion never changes eligibility or evidence."""
    if state == "REOPEN":
        data = read(root, p)
        if "delivery" in cfg and data.get("git") and revisions(root, cfg)[1] != data["git"][1]:
            return "integrate the new base in isolation with delivery rebuild, reopen for integration and repeat affected checks"
        return "inspect candidate drift, reopen for the actual cause and repeat reviews"
    if step != "qualify" or current(root, p).get("status") in DONE:
        return
    from timing import history, interrupted
    rows = history(root)
    if not rows or rows[-1]["candidate"] != p["candidate"]:
        return
    run = rows[-1]
    if interrupted(run):
        return INTERRUPTED
    if run["status"] == "running":
        return "check the original process and receipts before resuming"
    if run["status"] == "failed":
        failures = [s["stage"] for s in run["stages"] if s["status"] == "failed"]
        failed = next((s for s in failures if s != "composition"), "")
        if failed == "queue/delivery":
            return "check clean checkout, ancestry, destination and reservation. Wait only for a confirmed writer"
        if failed == "queue/worker":
            return "check limits, free capacity and slot owners. Wait only for confirmed contention"
        if failed.startswith("adapter/"):
            return "diagnose " + failed + ", fix the cause and recheck before qualification"
        return "inspect the failed attempt and resume from the last valid stage"


def note(text):
    text = " ".join(text.split()) if type(text) is str else text
    need(flow.string(text) and 12 <= len(text) <= 1000, "Record a specific finding or reason in 12 to 1000 characters")
    return text


def verdict(decision, finding):
    """A rejection written into the finding must not count as an approval."""
    need(decision == "changes" or not REFUSAL.match(finding), "Does this finding reject the work? Then add --decision changes. "
         "To approve, start with what you checked")
    return finding


def reject(root, p, cfg, obj, role, entry):
    """Close this candidate after a negative final review. Only a recorded cause reopens it."""
    if roles(p, cfg):
        data = read(root, p)
        data.update(status="changes", rejected=dict(entry, role=role))
        write(root, p, data)
    ws.safe(root, flow.ACCEPTED).unlink(missing_ok=True)
    obj.update(status="rejected", rejected=dict(entry, role=role))
    ws.save(root, ws.CACHE + p["candidate"] + ".json", obj)
    return dict(status="changes", candidate=p["candidate"], admission=False, next="admit reopen")


def revision(root, p, cfg, role):
    data = read(root, p)
    need(not p["missing"] and role in roles(p, cfg) and data.get("status") not in ("frozen", "changes")
         and (p["candidate"] != data.get("candidate") or role not in data.get("reviews", {})
              or data.get("git") != carried(root, p, cfg, data)),
         "Pre-review is not open for this role")
    return ws.digest([p["candidate"], carried(root, p, cfg, data), data.get("epoch")])


def review(root, p, cfg, a, files):
    required = roles(p, cfg)
    other = elsewhere(root, p, cfg, files)
    need(not p["missing"] and a.candidate == p["candidate"] and a.role in required,
         "Check candidate, obligations and required roles" + (". " + other[0] if other else ""))
    who = flow.identifier(a.reviewer).casefold()
    task = ws.read(root, flow.TASK) if "task" in p else None
    if task:
        authors = {task["owner"].casefold()}
        authors.update(row["worker"].casefold() for row in task["packages"])
        if task["mode"] != "MICRO":
            authors.update(flow.author(x) for x in task["plans"] + [task["technical"]])
        if "relay" in task:
            import relay
            authors.add(relay.local(root, task)["owner"]["actor"].casefold())
    else:
        authors = {flow.identifier(a.author).casefold()}
    old = read(root, p)
    need(old.get("status") not in ("frozen", "changes"),
         "Already decided. " + (other[0] if other else "Reopen with a cause"))
    if "delivery" in cfg:
        integrable(root, cfg)
    rev = carried(root, p, cfg, old)
    if old.get("candidate") != a.candidate or old.get("git") != rev:
        old = dict(candidate=a.candidate, git=rev, level=p["level"], work=work(p, files),
                   inputs=ws.digest(p["inputs"]), authors=sorted(authors),
                   reviews={}, nonce=secrets.token_hex(16), epoch=old.get("epoch"), cause=old.get("cause"))
    entries = old["reviews"]
    need(old["authors"] == sorted(authors), "The authors of this work changed. Use the same author as in the first review")
    need(a.role not in entries, "The %s review of this candidate is already recorded" % a.role)
    need(who not in authors, "%s wrote or planned this work. Use an independent reviewer" % a.reviewer)
    need(who not in {r["reviewer"].casefold() for r in entries.values()},
         "%s already reviewed this candidate in another role. Use a separate reviewer" % a.reviewer)
    entries[a.role] = dict(reviewer=a.reviewer, decision=a.decision,
                           finding=verdict(a.decision, note(a.finding)))
    if task and "relay" in task:
        relay.check_reviews(root, task, entries, a.role, revision(root, p, cfg, a.role))
    pending = sorted(set(required) - set(entries))
    old["status"] = "changes" if a.decision == "changes" else "pending" if pending else "frozen"
    ws.safe(root, flow.ACCEPTED).unlink(missing_ok=True)
    write(root, p, old)
    check_inputs.remember(root, cfg)
    return dict(status=old["status"], candidate=a.candidate, pending=pending, admission=False)


def unchanged(root, p, since, text):
    """A check that writes into the project can also break the plan itself. Name what it wrote in both cases."""
    reason = ""
    try:
        if ws.plan(root, p["level"])[0] == p:
            return
    except ValueError as error:
        reason = ". " + str(error) if ws.told(error) else ""
    names = ws.written(root, since)
    raise ValueError(text + names + (". If a check wrote them, let it write to a temporary folder or let Git ignore them"
                                     if names else reason))


@contextmanager
def slots(root, p, cfg, names, attempt=None, *, isolated=False, probe=False):
    import check_inputs
    import resources
    pooled = roles(p, cfg) or "resources" in cfg
    if pooled:
        manager = resources.slots(root, cfg, names)
        if attempt:
            manager = attempt.waiting("worker", manager)
    else:
        manager = nullcontext(dict(workers=len(names), wait_seconds=0))
    with manager as grant:
        batch = names[:grant["workers"]]
        # Live checkout adapters must see the reviewed tree even if a competing writer
        # restores the old files immediately after the lease. Isolated jobs verify each
        # copied input against the reviewed snapshot before launch.
        def current():
            if pooled and not isolated:
                return ws.plan(root, p["level"])[0] == p
            return check_inputs.measure(root, cfg, batch) == {n: p["inputs"][n] for n in batch}

        need(current(), "Project or adapter inputs changed while waiting. Review the new plan")
        since = time.time()
        yield grant
        text = "Project changed during readiness" if probe else "Project changed while testing"
        if pooled and not isolated:
            unchanged(root, p, since, text)
        elif not current():
            raise ValueError(text + ws.written(root, since))


def readiness(root, p, cfg, attempt=None):
    import gate
    import preflight
    import resources
    spec = cfg.get("admission", {})
    preflight.required(root, cfg)
    for path in spec.get("required", []):
        need(ws.safe(root, path).is_file(), "Missing required input " + path)
    for name in spec.get("tools", []):
        need(shutil.which(name), "Missing required tool " + name)
    for c in [*cfg["checks"], *cfg["models"], *cfg.get("preflight", {}).get("adapters", [])]:
        program = c["argv"][0].replace("{loom}", str(ws.HOME))
        if program == "{python}":
            for arg in c["argv"][1:]:
                if not arg.startswith("-"):
                    if arg.endswith(".py") and not arg.startswith("{loom}/"):
                        need(ws.safe(root, arg).is_file(), "Missing adapter " + c["id"])
                    break
        else:
            need(shutil.which(program), "Missing executable for " + c["id"])
    pooled = roles(p, cfg) or "resources" in cfg
    capacity = resources.preflight(root, cfg) if pooled else resources.ready(root, cfg)
    need(capacity["available_workers"] > 0, "No available worker capacity")
    adapters = {c["id"]: c for c in cfg.get("preflight", {}).get("adapters", [])}
    probes = list(dict.fromkeys([*spec.get("probes", []),
                                *(n for n in cfg.get("preflight", {}).get("always", []) if n in adapters)]))
    for name in probes:
        with slots(root, p, cfg, [name], attempt, probe=True), (attempt.stage("adapter/" + name) if attempt else nullcontext()):
            with gate.observing(root, cfg, name):
                gate.counts(gate.invoke(adapters[name], root, {"id": name}), name)
    return dict(status="ready", capacity=capacity, probes=probes, admission=False)


def command(root, a):
    files = {}
    p, cfg = ws.plan(root, a.level, snapshot=files)
    if a.action == "review":
        return review(root, p, cfg, a, files)
    if a.action == "ready":
        status = current(root, p).get("status")
        need(status != "rejected", "The final review requested changes. Use admit reopen with the cause")
        need(status not in DONE, "Evidence already complete. Finish or admit reopen")
        need(a.trust == p["candidate"] and not p["missing"], "Review and trust the complete candidate")
        stamp = frozen(root, p, cfg, starting=True)
        import execution
        execution.qualify(root, cfg)
        result = readiness(root, p, cfg)
        result.update(candidate=p["candidate"], freeze=ws.digest(stamp))
        need(ws.plan(root, p["level"])[0] == p and frozen(root, p, cfg) == stamp, "Readiness drift")
        return result
    if a.action == "reopen":
        need(a.cause, "Select a substantive cause")
        reason = note(a.reason)
        if "delivery" in cfg:
            import combine
            import lanes
            combine.withdraw(root, cfg["delivery"])
            lanes.Queue(root, cfg["delivery"]).update("cancel")
        if a.cause in ("environment", "evidence") and "final_scope" in cfg and "task" in p:
            task = ws.read(root, flow.TASK)
            book = flow.book(root, task)
            if book.pop("scope_anchor", None):
                flow.note(root, book, "invalidate final scope")
        if a.cause in ("environment", "evidence") and cfg.get("admission", {}).get("units"):
            import partitions
            ws.save(root, partitions.LOCAL, {"reset": True})
        ws.safe(root, flow.ACCEPTED).unlink(missing_ok=True)
        write(root, p, dict(status="open", cause=a.cause, reason=reason, epoch=secrets.token_hex(16)))
        ws.save(root, ws.CACHE + p["candidate"] + ".json", {"status": "incomplete"})
        return dict(status="reopened", cause=a.cause, admission=False)
    if a.action == "defer":
        name = ws.CACHE + "deferred.json"
        items = ws.read(root, name) if ws.safe(root, name).exists() else []
        items.append(dict(candidate=p["candidate"], reason=note(a.reason)))
        ws.save(root, name, items)
        return dict(status="deferred", count=len(items), admission=False)
    if a.action == "plan":
        import partitions
        from preflight import feedback
        stamp = read(root, p)
        result = partitions.Plan(root, p, cfg, files, stamp).describe()
        result["feedback"] = feedback(root, p, cfg, files)
        return result
    state, step = progress(root, p, cfg)
    data = read(root, p)
    obj = current(root, p)
    final_pending = None
    if p["missing"] and state not in ("CHANGES_REQUESTED", "REOPEN"):
        state = "INCOMPLETE"
        step = "status" if "task" in p else "plan"
        if p["missing"] == ["documentation review"]:
            step = "plan and finish --docs"
    if step == "qualify" and obj.get("status") in DONE:
        import gate
        gate.original(obj, "qualified")
        state, step = obj["status"], "review" if p["review"] and obj["status"] != "reviewed" else "seal"
        if "task" in p:
            final_pending = sorted(set(p["task"]["reviewers"]) - set(obj.get("reviews", {})))
            if final_pending:
                step = "review"
        else:
            final_pending = ["independent"] if p["review"] and "review" not in obj else []
        if state == "sealed":
            gate.evidence(root, p, cfg, "verify")
            from completion import after_verify
            state = "verified"
            step = after_verify(root, cfg) if "delivery" in cfg or "reports" in cfg else "stop"
    reviewed = data.get("reviews", {})
    if data.get("candidate") != p["candidate"] or (reviewed and state != "verified"
                                                  and data.get("git") != carried(root, p, cfg, data)):
        reviewed = {}
    advice = None
    if state != "INCOMPLETE":
        advice, step = advise(root, p, cfg, files, state, step)
    rules = p.get("task", {}).get("rules_changed")
    return dict(state=state, next=step, recovery=advice, candidate=p["candidate"], missing=p["missing"],
                **({"rules_changed": rules} if rules else {}),
                **({"before_review": BEFORE_REVIEW} if step == "admit review" else {}),
                pending=sorted(set(roles(p, cfg)) - set(reviewed)), final_pending=final_pending, admission=False)
