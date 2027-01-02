"""Guided setup and bounded specialist decisions. Nothing in the checkout grants launch rights."""

import argparse
import os
from pathlib import Path
import time

import model_policy as mp
import workspace as ws
from workspace import need


def welcome():
    return dict(lite_maps=["examples/lite-macos.json", "examples/lite-wff.json"],
                local_checks="Review the map, commands and ignored inputs before enabling local iteration.",
                default="current-session-only", options=["defaults", "guided"],
                message="Loomix can use project-aware defaults or guide you through setup. "
                        "Continue with defaults or run loomix setup --guided. "
                        "No new provider or automatic spend is enabled by default.")


def register(sub):
    s = sub.add_parser("setup", allow_abbrev=False, help="Preview settings or opt in to a project policy")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--guided", action="store_true")
    g.add_argument("--defaults", action="store_true")
    g.add_argument("--policy", type=Path, help="Reviewed external JSON, never a checkout file")
    g.add_argument("--ceilings", type=Path, help="Review two shared user limits in external JSON")
    g.add_argument("--pin", type=Path, help="Fingerprint an approved executable without launching it")
    s.add_argument("--apply", action="store_true")
    s.add_argument("--approve", help="Exact setup preview digest")
    m = sub.add_parser("models", allow_abbrev=False, help="Route a specialist or inspect local costs")
    actions = m.add_subparsers(dest="action", required=True)
    for key in ("status", "report", "assess", "choose", "auto", "finish", "brief", "calibrate"):
        p = actions.add_parser(key, allow_abbrev=False)
        if key in ("assess", "choose", "auto"):
            p.add_argument("--role", choices=mp.ROLES, default="advisor")
            p.add_argument("--skill", choices=mp.SKILLS, help="A specialization, subject to task evidence")
            p.add_argument("--min-effort", choices=mp.EFFORTS, default="default",
                           help="Raise the minimum effort within the approved inventory")
            p.add_argument("--research", metavar="FILE", help="Local de-identified study summary")
            p.add_argument("--signal", choices=mp.SIGNALS, action="append", default=[])
            p.add_argument("--level", choices=ws.LEVELS)
            if key != "assess":
                p.add_argument("--part", default="main", help="Stable subtask identifier")
        if key == "finish":
            p.add_argument("--operation", required=True)
            p.add_argument("--actual-cents", type=int, required=True)
            p.add_argument("--outcome", choices=("accepted", "reworked", "rejected", "stopped"),
                           required=True)
            p.add_argument("--defects", type=int, default=0)
            p.add_argument("--retries", type=int, default=0)
            p.add_argument("--confirmed", action="store_true")
            p.add_argument("--task", dest="abandoned", help="A task whose worktree was deleted")
        if key == "calibrate":
            p.add_argument("--input", required=True)
            p.add_argument("--routing", action="store_true")


def base(root):
    home = Path.home() / ".loomix"
    need(home.is_absolute() and not home.resolve().is_relative_to(root)
         and not root.is_relative_to(home.resolve()) and not home.drive.startswith("\\\\"),
         "Keep private Loomix storage separate from the checkout")
    return home


def project_id(root):
    import relay
    # One namespace for linked worktrees. A copied path cannot enroll a different repository.
    if (root / ".git").exists():
        return ws.checkout(relay.common(root).parent)
    return ws.checkout(root)


def accounts(root):
    """Name the budget of this project first, then the one from before the volume ID. Both count toward its limits."""
    import relay
    place = relay.common(root).parent if (root / ".git").exists() else root
    return tuple(dict.fromkeys((project_id(root), ws.former(place))))


def trusted(home, create=False):
    from journal import check_private
    return check_private(home, True, create)


SHARED = ("user_daily_cents", "parallel_premium")


def get_profile(home, project):
    if not trusted(home):
        return None
    name = project + ".json"
    if not ws.safe(home, name).exists():
        return None
    item = ws.read(home, name)
    need(item["project"] == project and item["digest"] == ws.digest(item["policy"]),
         "Review changed settings")
    if item["policy"] is None:
        return None
    profile = mp.validate(item["policy"], stored=True)
    shared = ws.read(home, "ceilings.json")
    for key in SHARED:
        need(mp.number(shared[key]), "Check the shared ceilings")
        profile["limits"][key] = min(profile["limits"][key], shared[key])
    return profile


def governing(home, root):
    """The policy of this project. One applied before the volume ID keeps its limits until another replaces it."""
    if trusted(home):
        for project in accounts(root):
            if ws.safe(home, project + ".json").exists():
                replacement = ws.read(home, project + ".json").get("replaced_by")
                if replacement:
                    # A device number alone can no longer grant a launch, even after a transient UUID failure.
                    need(ws.safe(home, replacement + ".json").is_file() and get_profile(home, replacement) is None,
                         "Restore the volume identity before using specialist settings")
                    return None
                return get_profile(home, project)
    return None


def over(home, profile):
    """Name each limit of this policy above the shared one, or None."""
    if not ws.safe(home, "ceilings.json").exists():
        return None
    ceiling = ws.read(home, "ceilings.json")
    above = ["%s %d is above the shared %d" % (k, profile["limits"][k], ceiling[k])
             for k in SHARED if profile["limits"][k] > ceiling[k]]
    return "Review shared ceilings first. %s. Lower it in this policy, or change both shared values with setup --ceilings PATH" % (
        ", ".join(above)) if above else None


def setup(root, a):
    from escort import executable, pinned
    if a.pin:
        need(not a.apply and not a.approve, "Pinning only reads a file")
        return dict(sha256=ws.checksum(executable(root, a.pin)))
    host, _ = mp.context(root)
    if not (a.defaults or a.policy or a.ceilings):
        need(not a.apply and not a.approve, "Choose defaults or an explicit policy first")
        answer = dict(welcome(), host=host, modes=list(mp.MODES))
        import execution
        cfg = ws.config(root) if ws.safe(root, ws.CONFIG).exists() else {}
        answer["lite_configured"] = "lite" in cfg
        answer["execution"] = execution.summary(root, cfg)
        answer["execution_options"] = execution.PROFILES
        if a.guided:
            answer["questions"] = [
                "What are you building, for whom, on which platforms and in which languages?",
                "Which checks, privacy rules and release approvals must stay in place?",
                "Which platforms need distinct evidence? Choose local-only, local-first, hybrid or ci-required.",
                "Choose economy, balanced, quality or manual. Which tasks need independent experts?",
                "Which verified agents, exact models, effort levels and providers may access this project?",
                "Which accounts share quota, when does it reset and what reserve should remain?",
                "Set task, project and user limits. Keep paid API access disabled unless capped.",
            ]
            answer["next"] = "Use init for a new binding. Preview an external policy with setup --policy PATH."
        return answer
    home, project = base(root), project_id(root)
    profile = None
    if a.policy or a.ceilings:
        path = a.policy or a.ceilings
        need(path.is_absolute() and not str(path).startswith(("\\\\", "//"))
             and not path.resolve().is_relative_to(root)
             and not path.resolve().is_relative_to(home)
             and path.is_file() and path.stat().st_size <= 131072
             and not any(ws.link(x.lstat()) for x in [path, *path.parents])
             and path.stat().st_nlink == 1, "Choose a separate reviewed local policy file")
        data = ws.parse(path.read_text(encoding="utf-8-sig"))
        if a.ceilings:
            need(type(data) is dict and set(data) == {"user_daily_cents", "parallel_premium"}
                 and all(mp.number(v) for v in data.values()), "Review the two shared limits")
            key = ws.digest(["ceilings", data, ws.VERSION, project])
            if a.apply:
                need(a.approve == key, "Confirm the exact shared limits preview")
                trusted(home, True)
                with ws.file_lock(ws.safe(home, "settings.lock")):
                    ws.save(home, "ceilings.json", data)
            return dict(approval=key, shared_limits=data, applied=a.apply)
        profile = mp.validate(data)
        need(profile["host"] == host, "Configure from the intended session")
        need(time.time() < profile["expires"] <= time.time() + 7 * 86400,
             "Verify entitlements and set an expiry within seven days")
        if profile["transport"] != "native":
            pinned(root, profile)
            need(ws.safe(root, ws.CONFIG).is_file() and (root / ".git").exists(),
                 "Bind a trusted Git project first")
    key = ws.digest([project, profile, host, ws.VERSION])
    result = dict(approval=key, host=host, enabled=bool(profile), applied=False)
    if profile:
        result.update(mode=profile["mode"], transport=profile["transport"],
                      limits=profile["limits"], paid=profile["allow_paid"],
                      cross_vendor=profile["allow_cross_vendor"], expires=profile["expires"],
                      reserve_percent=profile["reserve_percent"],
                      registry=[public(r) for r in profile["models"]])
    if not a.apply:
        above = over(home, profile) if profile and trusted(home) else None
        return dict(result, **({"blocked": above} if above else {}))
    need(a.approve == key, "Confirm the exact reviewed setup preview")
    trusted(home, True)
    with ws.file_lock(ws.safe(home, project + ".lock")), ws.file_lock(ws.safe(home, "settings.lock")):
        identities = accounts(root)
        need(identities[0] == project, "Volume identity changed. Review setup again")
        if ws.safe(home, project + ".json").exists():
            need(not ws.read(home, project + ".json").get("replaced_by"),
                 "Restore the volume identity before replacing specialist settings")
        if profile:
            above = over(home, profile)
            need(not above, above)
            if not ws.safe(home, "ceilings.json").exists():
                ws.save(home, "ceilings.json", {k: profile["limits"][k] for k in SHARED})
        for earlier in identities[1:]:
            # Retire the previous permission before changing this one. Never rewrite costs or run history.
            ws.save(home, earlier + ".json", dict(project=earlier, policy=None, digest=ws.digest(None),
                                                 replaced_by=project))
        ws.save(home, project + ".json", dict(project=project, policy=profile, digest=ws.digest(profile)))
    return dict(result, applied=True)


def public(row):
    return {k: row[k] for k in ("agent", "provider", "model", "effort", "billing", "premium",
                                 "available", "cents", "units")}


def records(home, project):
    if not trusted(home) or not ws.safe(home, project + "-runs.json").is_file():
        return {}
    data = ws.read(home, project + "-runs.json")
    need(data["project"] == project and data["checksum"] == ws.digest(data["runs"]),
         "Invalid routing history")
    return data["runs"]


def persist(home, project, history):
    ws.save(home, project + "-runs.json", dict(project=project, checksum=ws.digest(history), runs=history))


def _sample(row, history, skill, role, risk, host):
    key = mp.identity(row)
    recent = [r for r in history.values()
              if r["model_key"] == key and r["skill"] == skill and r["risk"] == risk
              and r["role"] == role and r["host"] == host
              and r.get("outcome") in ("accepted", "reworked", "rejected")]
    return sorted(recent, key=lambda r: r["started"])[-20:]


def outcomes(row, history, skill, role, risk, host):
    """Use measured turnaround only between equally eligible, equally priced choices."""
    from statistics import median

    recent = _sample(row, history, skill, role, risk, host)
    if len(recent) < 5 or any(r.get("state") != "finished" or
                             not all(mp.number(r.get(k)) for k in ("defects", "retries", "seconds"))
                             for r in recent):
        return None
    return (sum(r["defects"] > 0 or r["outcome"] != "accepted" for r in recent) / len(recent),
            sum(r["retries"] > 0 for r in recent) / len(recent),
            median(r["seconds"] for r in recent))


def adjusted(row, history, skill, role, risk, host):
    """Shrink a bounded, same-context sample toward the reviewed prior."""
    prior = row["scores"][skill]
    recent = _sample(row, history, skill, role, risk, host)
    if len(recent) < 5:
        return prior
    performance = sum(100 if r["outcome"] == "accepted" else 50 if r["outcome"] == "reworked"
                      else 0 for r in recent) / len(recent)
    # Outcome estimates never qualify a model for a higher risk class on their own.
    return round(min(prior, prior * .75 + performance * .25))


def calibrate(root, a):
    import benchmark
    from intake import read_local
    data = ws.parse(read_local(root, a.input, 256 * 1024).decode("utf-8-sig"))
    report = benchmark.score(data, a.routing)
    need(report["complete"] and report["source"] != "fixture", "Use a complete real benchmark")
    accuracy = (report["routing"]["with_scope"] / report["routing"]["total"] if a.routing
                else report["review"]["accuracy"])
    scope = report["rules"]
    if not a.routing:
        accuracy = sum(d["scope_ok"] and not d["missed"] and not d["extra"]
                       for d in report["details"].values() if "missed" in d) / report["review"]["cases"]
    return dict(suggested_score=round(100 * accuracy), scope="routing" if a.routing else "review",
                model=report["model"], rules=scope, recovery=report.get("recovery"),
                applied=False, note="Verify the model, version, effort and independent runs before adoption.")


def current_binding(root, level=None):
    need(ws.has_notice(ws.safe(root, ws.binding(root)).read_bytes()), "Restore project instructions")
    config = ws.config(root)
    lock = ws.read(root, ws.LOCK)
    names = ws.project_names(ws.inventory(root, False))
    need(ws.compatible(lock, ws.view(names)), "Review project or engine drift before delegation")
    profiles, level, _ = ws.policy(lock["discovery"], config, level)
    return profiles, level, config.get("engineering", {})


def assess(root, task, a, state):
    import escalation
    import flow

    level = a.level or "standard"
    prior, profiles, engineering = None, (), {}
    if task or ws.safe(root, ws.CONFIG).exists():
        profiles, level, engineering = current_binding(root, a.level)
    if task:
        # Use the same reopened issues, actual changed paths and exact candidate as status.
        book = state["book"] if state else flow.book(root, task)
        need(not book.get("pause"), "Resume after resolving the pause")
        exclusions = set()
        result = flow.status(root, task, book, ws.inventory(root, exclusions=exclusions),
                             ws.config(root), a, exclusions)
        need(result["state"] not in ("BLOCKED", "STALE"), "Recheck current task and scope")
        prior = result["escalation"]
    name = getattr(a, "research", None)
    summary = escalation.research_summary(root, name) if name is not None else None
    return escalation.assess(level=level, profiles=profiles, engineering=engineering, prior=prior, role=a.role,
                             skill=a.skill, signals=a.signal, research=summary,
                             min_effort=getattr(a, "min_effort", "default"))


def assessment(root, task, a, state):
    """Compatibility view for callers of the previous risk-only helper."""
    result = assess(root, task, a, state)
    return result["next"] if result["next"] == "repair-environment" else result["risk"]


def decide(root, home, project, task, state, a, policy):
    import escort
    import relay
    import spend

    host, client = mp.context(root)
    owner = state["owner"] if state else None
    part = relay.flow.identifier(a.part)
    if state:
        relay.settled(state)
        need(task == state["task"], "Reconcile local task changes with the shared journal")
    details = assess(root, task, a, state)
    role, skill, risk = a.role, details["skill"], details["risk"]
    if details["next"] == "repair-environment":
        return dict(details, status="pending", reason="repair-environment")
    if role == "advisor" and risk == "routine" and a.action == "auto":
        return dict(details, status="current", reason="routine")
    wid, installed = None, set()
    previous = records(home, project)
    excluded = set()
    if state:
        peer = {"technical": "product", "product": "technical", "planner": "planner"}.get(role)
        last = relay.assigned(state, peer) if peer else None
        if state["diverse"] and last:
            excluded.add(last["provider"].casefold())
        if any(r["task"] == task["relay"] and r["part"] == part and r["role"] == role
               and not r.get("outcome") for r in previous.values()):
            return dict(details, status="pending", reason="prior-operation-open")
    # No RPC, discovery or model use for the default or a mismatched/ambiguous host.
    if (policy and policy["host"] == host and policy["transport"] != "native" and owner
            and (not client or client == owner["agent"]) and role != "worker"
            and mp.NATIVE.get(owner["agent"], owner["provider"]) == owner["provider"]
            and policy["expires"] > time.time()):
        wid, installed = escort.probe(root, policy)

    # A preview can share equal cost checks. The launch still reserves atomically.
    checks, limits = {}, set()
    idle = unused(previous, task, state)

    def eligible(row):
        quota = mp.quota(policy, row)
        key = (row["cents"], row["premium"], quota["pool"], quota["capacity"], quota["units"])
        if key in checks:
            return checks[key]
        try:
            spend.check(home, accounts(root), task.get("relay", "preview"), row["cents"], row["premium"],
                        policy["limits"], unused=idle, **quota)
            checks[key] = True
        except spend.CapacityExceeded as error:
            limits.add(error.limit)
            checks[key] = False
        return checks[key]

    decision = mp.choose(policy, host, client, installed, owner, role, skill, risk, excluded, eligible,
                         lambda row: adjusted(row, previous, skill, role, risk, host),
                         lambda row: outcomes(row, previous, skill, role, risk, host),
                         min_effort=details["min_effort"])
    if "choice" not in decision and limits:
        # Only an otherwise suitable model reaches the cost check. So the limit is what stops it.
        decision["reason"] = "limit-reached: " + ", ".join(sorted(limits))
    decision.update(details)
    if "choice" not in decision:
        return decision
    row = decision["choice"]
    decision["choice"] = public(row)
    if a.action == "choose" or decision["status"] != "eligible":
        return decision
    return launch(root, home, project, task, state, a, policy, row, decision, previous, wid, client)


def launch(root, home, project, task, state, a, policy, row, decision, previous, wid, client):
    import escort
    import flow
    import relay
    import spend

    need(state is not None and a.session and state["owner"]["session"] == a.session,
         "Only the current coordinator can launch an independent specialist")
    need(a.role != "worker" and a.session not in state.get("dispatches", {}),
         "No nested delegation")
    need(task["mode"] != "MICRO" or a.role == "product", "Check the task mode")
    if a.role in ("technical", "product") and a.part == "pre-review":
        import admission
        plan, cfg = ws.plan(root, a.level)
        revision = admission.revision(root, plan, cfg, a.role)
    elif a.role in ("technical", "product"):
        # Ordinary reviewer launches must still bind to a real qualification run.
        plan = ws.plan(root, a.level)[0]
        item = ws.read(root, ws.CACHE + plan["candidate"] + ".json")
        need(item["status"] in ("qualified", "reviewing") and a.role not in item.get("reviews", {}),
             "Qualify this candidate before independent final review")
        import gate
        gate.validate(item["record"], plan, ws.config(root))
        gate.verify_reports(root, ws.config(root), item["record"])
        revision = item["record"]["run"]
    else:
        need(state["book"].get("E1"), "Record E1 before seeking a specialist")
        expected = flow.facts(root, task, ws.inventory(root), ws.config(root))[0]
        need(expected == state["book"]["E1"], "Recheck the current E1 first")
        revision = state["book"]["E1"]
    key = ws.digest([project, task["relay"], a.role, a.part, revision])
    attempt = 1
    while never_ran(previous.get(key), state):
        # A confirmed launch failure cost nothing and reviewed nothing. Each new attempt has its own number.
        attempt += 1
        need(attempt <= 5, "Five launches of this subtask never started. Check the host first")
        key = ws.digest([project, task["relay"], a.role, a.part, revision, attempt])
    need(key not in previous, "This subtask was already attempted. Inspect the previous outcome")
    session = "mx-" + key[:18]
    identity = relay.member(argparse.Namespace(actor=session, new_session=session, role=a.role,
                            model=row["model"], agent=row["agent"], provider=row["provider"]), state)
    requirements = [flow.identifier(r["id"]) for r in task["requirements"]]
    need(0 < len(requirements) <= 128, "Review the task scope")
    packet = dict(id=key, task=flow.identifier(task["id"]), part=a.part, role=a.role, session=session,
                  skill=decision["skill"], risk=decision["risk"], revision=revision, requirements=requirements,
                  level=a.level)
    # Bounded instructions with no raw task/checkout text, executable fragments or user-provided links.
    prompt = (f"Loomix Harness. Read only. Use installed loomix-harness. "
              f"loomix --session {session} route resume. loomix --session {session} models brief. "
              f"Verify model, scope and pauses. Stop on mismatch or UNKNOWN. No delegation.")
    run = dict(task=task["relay"], part=a.part, role=a.role, skill=decision["skill"], host=policy["host"],
               risk=decision["risk"], model_key=mp.identity(row), choice=public(row),
               session=session, started=int(time.time()), state="reserving")
    need(governing(home, root) == policy and time.time() < policy["expires"]
         and mp.context(root) == (policy["host"], client), "Settings or environment changed")
    previous[key] = run
    persist(home, project, previous)
    try:
        with ws.file_lock(ws.safe(home, "settings.lock")):
            need(governing(home, root) == policy, "Recheck the effective policy")
            identities = accounts(root)
            need(identities[0] == project, "Volume identity changed. Review the specialist assignment again")
            spend.reserve(home, identities, task["relay"], key, row["cents"], row["premium"],
                          policy["limits"], unused=unused(previous, task, state), **mp.quota(policy, row))
    except spend.CapacityExceeded:
        previous.pop(key)
        persist(home, project, previous)
        raise
    run["state"] = "unknown"
    persist(home, project, previous)
    state["task"] = task
    record = dict(member=identity, status="unknown", configured=False, operation_key=key,
                  packet=packet, effort=row["effort"])
    state.setdefault("dispatches", {})[session] = record
    relay.write(root, state, "launch-intent", member=identity)
    try:
        result = escort.dispatch(root, policy, row, wid, packet, prompt)
        record.update(result, status="launched")
        relay.write(root, state, "launch-receipt", member=identity)
    except (ValueError, TypeError, KeyError, OSError, AttributeError, IndexError):
        raise ValueError("Launch UNKNOWN. Preserve the hold and reconcile the host. Never retry") from None
    run["state"] = "launched"
    persist(home, project, previous)
    return dict(decision, status="launched", operation=key, session=session,
                verification=result.get("model_receipt", "host-reported"), admission=False)


def never_ran(row, state):
    """Only a settled entry counts: stopped, free of charge, and closed in the shared journal too."""
    if not row or row.get("state") != "finished" or row.get("outcome") != "stopped" or row.get("actual_cents") != 0:
        return False
    item = state.get("dispatches", {}).get(row["session"])
    return item is None or bool(item.get("status") == "stopped" and item.get("finished")
                                and item.get("outcome") == "stopped" and not item.get("model_receipt"))


def unused(history, task, state):
    """Reservations of this task for launches that never started. They use up neither premium runs nor quota."""
    return [key for key, row in history.items() if state and row["task"] == task["relay"] and never_ran(row, state)]


def finish(home, project, state, a):
    import spend
    history = records(home, project)
    need(a.confirmed and a.operation in history and mp.number(a.actual_cents)
         and mp.number(a.defects) and mp.number(a.retries), "Confirm final usage and outcome")
    row = history[a.operation]
    need(row["task"] == state["task"]["relay"], "Settlement belongs to another task")
    receipt = state.get("dispatches", {}).get(row["session"])
    if receipt is None:
        need(a.outcome == "stopped" and row["state"] in ("reserving", "unknown"),
             "Confirm no launch occurred")
    else:
        need(receipt["operation_key"] == a.operation and receipt["status"] != "unknown",
             "Check the host and reconcile UNKNOWN first")
    charges = dict(outcome=a.outcome, actual_cents=a.actual_cents, defects=a.defects, retries=a.retries)
    if row.get("outcome"):
        need(all(row[k] == v for k, v in charges.items()), "Conflicting settlement")
    else:
        try:
            spend.settle(home, a.operation, a.actual_cents)
        except spend.UnknownOperation:
            # A crash before the atomic reservation can only close as an observed no-launch.
            if not (receipt is None and row["state"] == "reserving" and a.actual_cents == 0):
                raise
        row.update(charges, state="finished", seconds=max(0, int(time.time()) - row["started"]))
        persist(home, project, history)
    return dict(status="finished", operation=a.operation, **charges)


def _settle(root, home, project, state, a):
    """Record the final cost of one specialist and close its entry in the shared journal."""
    import relay
    with ws.file_lock(ws.safe(home, project + ".lock")):
        result = finish(home, project, state, a)
        for item in state.get("dispatches", {}).values():
            if item.get("operation_key") == a.operation and not item.get("finished"):
                item["finished"] = True
                item["outcome"] = a.outcome
                relay.write(root, state, "cost-settled", member=item["member"])
        return result


def command(root, a):
    if a.command == "setup":
        return setup(root, a)
    import flow
    import relay
    import spend
    if a.action == "calibrate":
        return calibrate(root, a)
    if a.action == "assess":
        # No private policy, spending ledger, executable probe or launch on this path.
        if not flow.active(root):
            need(not ws.safe(root, relay.REF).exists(), "Restore the shared task")
            return assess(root, {}, a, None)
        with ws.lease(root), relay.guard(root, a):
            task = ws.read(root, flow.TASK)
            state = relay.local(root, task) if "relay" in task else None
            return assess(root, task, a, state)
    home, project = base(root), project_id(root)
    host, client = mp.context(root)
    policy = governing(home, root)
    if a.action == "status":
        return dict(host=host, client=client, mode=policy["mode"] if policy else "balanced",
                    transport=policy["transport"] if policy else "current-session",
                    bound=bool(policy), matches=bool(policy and policy["host"] == host),
                    expired=bool(policy and policy["expires"] <= time.time()),
                    paid=bool(policy and policy["allow_paid"]), auto_requires_verified_host=True)
    if a.action == "finish" and a.abandoned:
        need(trusted(home), "No private ledger")
        with ws.lease(root), relay.guard(root, a):
            state = relay.abandoned(root, a.abandoned)
            relay.settled(state)
            relay.owner(state, a)
            return _settle(root, home, relay.settlement(root, state), state, a)
    task = ws.read(root, flow.TASK) if flow.active(root) else {}
    if a.action == "report":
        history = records(home, project)
        key, state = task.get("relay", "preview"), None
        if "relay" in task:
            state = relay.load(root, task["id"])
            prior = relay.cost_project(root, state)
            if prior != project and state["task"]["relay"] == key:
                # Show only this task's pending operations. A move does not transfer a launch policy.
                history.update({k: v for k, v in records(home, prior).items()
                                if v["task"] == key and not v.get("outcome")})
        idle = unused(history, task, state)
        usage = spend.summary(home, accounts(root), key, unused=idle)
        usage.pop("pool_units", None)
        pools = {}
        for r in policy["models"] if policy else ():
            spec = mp.quota(policy, r)
            if r["pool"] not in pools:
                used = spend.summary(home, accounts(root), key, pool=spec["pool"], unused=idle)["pool_units"]
                pools[r["pool"]] = dict(used=used, capacity=spec["capacity"])
        return dict(usage=usage, pools=pools, limits=policy["limits"] if policy else {},
                    attempts=len(history), recent=[dict(operation=k, **v) for k, v in
                        sorted(history.items(), key=lambda pair: pair[1]["started"])[-30:]],
                    unresolved=[k for k, v in history.items() if not v.get("outcome")])
    if "relay" not in task:
        need(a.action in ("choose", "auto"), "Use an active relay task")
        return decide(root, home, project, task, None, a, policy)
    # Lock in the same order as native relay commands. No launch while paused or after a transfer.
    if a.action == "brief":
        import orca
        with ws.lease(root), relay.guard(root, argparse.Namespace(command="status", session=a.session)):
            state = relay.local(root, task)
            relay.settled(state)
            member, status = orca.assignment(state, a.session)
            need(status == "current" and not state["book"].get("pause"), "Check current session")
            receipt = state["dispatches"][a.session]
            need(not receipt.get("finished"), "This specialist already finished")
            if member["role"] in ("product", "technical") and receipt["packet"]["part"] == "pre-review":
                import admission
                plan, cfg = ws.plan(root, receipt["packet"]["level"])
                revision = admission.revision(root, plan, cfg, member["role"])
            elif member["role"] in ("product", "technical"):
                plan = ws.plan(root, receipt["packet"]["level"])[0]
                current = ws.read(root, ws.CACHE + plan["candidate"] + ".json")
                need(current["status"] in ("qualified", "reviewing"), "Review is no longer open")
                revision = current["record"]["run"]
            else:
                revision = flow.facts(root, task, ws.inventory(root), ws.config(root))[0]
                need(state["book"].get("E1") == revision, "Stale evidence")
            relay.verify_dispatch(state, member, revision)
            return dict(member=member, effort=receipt["effort"], packet=receipt["packet"],
                        rules="Read only. Verify this exact assignment. No further delegation or live effects.")
    with ws.lease(root), relay.guard(root, a):
        need(task == ws.read(root, flow.TASK), "Task changed")
        state = relay.local(root, task)
        relay.owner(state, a)
        prior = relay.cost_project(root, state)
        need(prior in accounts(root), "Close the moved task and review the new project first")
        if not trusted(home):
            need(a.action != "finish", "No private ledger")
            return decide(root, home, project, task, state, a, None)
        if a.action == "finish":
            return _settle(root, home, prior, state, a)
        with ws.file_lock(ws.safe(home, project + ".lock")):
            profile = governing(home, root)
            # One task keeps all its costs in one ledger.
            need(prior == project or not profile, "This task keeps its costs under the project ID of an earlier version. "
                                                  "Settle them, close the task and start a new one")
            return decide(root, home, project, task, state, a, profile)
