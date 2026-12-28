"""Freeze an exact candidate after independent review, before expensive work."""

import secrets
import shutil
from contextlib import contextmanager, nullcontext

import flow
import workspace as ws
from workspace import need

CAUSES = ("defect", "requirement", "evidence", "integration", "environment")
DONE = ("qualified", "reviewing", "reviewed", "sealed")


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
    return ["product"] if {"delivery", "reports", "admission"} & set(cfg) else []


def location(p):
    task = p.get("task", {}).get("id")
    return ws.CACHE + "freeze/" + ws.digest(task) + ".json"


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


def read(root, p):
    path = location(p)
    if not ws.safe(root, path).exists():
        return {}
    data = ws.read(root, path)
    need(ws.digest(data["body"]) == data["digest"], "Damaged freeze evidence. Reopen")
    return data["body"]


def write(root, p, body):
    ws.save(root, location(p), dict(body=body, digest=ws.digest(body)))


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
    rev = revisions(root, cfg)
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
    return "IMPLEMENTING", "qualify"


def recovery(root, p, cfg, state, step):
    """Suggest the next action. A suggestion never changes eligibility or evidence."""
    if state == "REOPEN":
        data = read(root, p)
        if "delivery" in cfg and data.get("git") and revisions(root, cfg)[1] != data["git"][1]:
            return "integrate the new base in isolation with delivery rebuild, reopen for integration and repeat affected checks"
        return "inspect candidate drift, reopen for the actual cause and repeat reviews"
    if step != "qualify" or current(root, p).get("status") in DONE:
        return
    from timing import history
    rows = history(root)
    if not rows or rows[-1]["candidate"] != p["candidate"]:
        return
    run = rows[-1]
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
    need(flow.string(text) and 12 <= len(text) <= 1000, "Record a specific finding or reason")
    return text


def revision(root, p, cfg, role):
    data = read(root, p)
    need(not p["missing"] and role in roles(p, cfg) and data.get("status") not in ("frozen", "changes")
         and (p["candidate"] != data.get("candidate") or role not in data.get("reviews", {})
              or data.get("git") != revisions(root, cfg)),
         "Pre-review is not open for this role")
    return ws.digest([p["candidate"], revisions(root, cfg), data.get("epoch")])


def review(root, p, cfg, a):
    required = roles(p, cfg)
    need(not p["missing"] and a.candidate == p["candidate"] and a.role in required,
         "Check candidate, obligations and required roles")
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
    need(old.get("status") not in ("frozen", "changes"), "Already decided. Reopen with a cause")
    rev = revisions(root, cfg)
    if old.get("candidate") != a.candidate or old.get("git") != rev:
        old = dict(candidate=a.candidate, git=rev, authors=sorted(authors),
                   reviews={}, nonce=secrets.token_hex(16), epoch=old.get("epoch"), cause=old.get("cause"))
    entries = old["reviews"]
    need(old["authors"] == sorted(authors) and a.role not in entries and who not in authors
         and who not in {r["reviewer"].casefold() for r in entries.values()},
         "Use separate independent reviewers and a consistent author")
    entries[a.role] = dict(reviewer=a.reviewer, decision=a.decision, finding=note(a.finding))
    if task and "relay" in task:
        relay.check_reviews(root, task, entries, a.role, revision(root, p, cfg, a.role))
    pending = sorted(set(required) - set(entries))
    old["status"] = "changes" if a.decision == "changes" else "pending" if pending else "frozen"
    write(root, p, old)
    return dict(status=old["status"], candidate=a.candidate, pending=pending, admission=False)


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
        yield grant
        need(current(), "Project changed during readiness" if probe else "Project changed while testing")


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
    capacity = resources.ready(root, cfg)
    need(capacity["available_workers"] > 0, "No available worker capacity")
    adapters = {c["id"]: c for c in cfg.get("preflight", {}).get("adapters", [])}
    probes = list(dict.fromkeys([*spec.get("probes", []),
                                *(n for n in cfg.get("preflight", {}).get("always", []) if n in adapters)]))
    for name in probes:
        with slots(root, p, cfg, [name], attempt, probe=True), (attempt.stage("adapter/" + name) if attempt else nullcontext()):
            gate.counts(gate.invoke(adapters[name], root, {"id": name}), name)
    return dict(status="ready", capacity=capacity, probes=probes, admission=False)


def command(root, a):
    files = {}
    p, cfg = ws.plan(root, a.level, snapshot=files)
    if a.action == "review":
        return review(root, p, cfg, a)
    if a.action == "ready":
        need(current(root, p).get("status") not in DONE, "Evidence already complete. Finish or admit reopen")
        need(a.trust == p["candidate"] and not p["missing"], "Review and trust the complete candidate")
        stamp = frozen(root, p, cfg, starting=True)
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
        if a.cause in ("environment", "evidence") and cfg.get("admission", {}).get("units"):
            import partitions
            ws.save(root, partitions.LOCAL, {"reset": True})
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
        stamp = read(root, p)
        return partitions.Plan(root, p, cfg, files, stamp).describe()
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
                                                  and data.get("git") != revisions(root, cfg)):
        reviewed = {}
    advice = recovery(root, p, cfg, state, step)
    if advice and step == "qualify":
        step = "inspect-attempt"
    return dict(state=state, next=step, recovery=advice, candidate=p["candidate"], missing=p["missing"],
                pending=sorted(set(roles(p, cfg)) - set(reviewed)), final_pending=final_pending, admission=False)
