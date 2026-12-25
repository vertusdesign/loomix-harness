"""Serialized local task transfers for cooperating agents in linked Git worktrees."""
import os
import re
import secrets
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import flow
from workspace import (CACHE, checkout, digest, file_lock, inventory, need, read, safe, save)

REF = CACHE + "relay.json"
ROLES = ("worker", "planner", "advisor", "product", "technical")
READS = {"status", "report", "plan", "inspect", "audit", "doctor", "verify", "release", "handoff"}


def register(sub):
    r = sub.add_parser("relay", help="Share one active task within trusted local Git worktrees")
    actions = r.add_subparsers(dest="action", required=True)
    for name in ("open", "show", "assign", "switch", "offer", "take", "cancel", "repair", "detach"):
        p = actions.add_parser(name)
        if name in ("take", "show", "repair", "detach"):
            p.add_argument("--task", required=name in ("take", "repair"))
        if name in ("take", "open", "switch", "assign"):
            for key in ("actor", "new-session", "provider", "model", "agent"):
                p.add_argument("--" + key, required=True)
        if name == "open":
            p.add_argument("--diverse", action="store_true")
        if name == "assign":
            p.add_argument("--role", choices=ROLES, required=True)
        if name in ("switch", "cancel", "offer", "take", "detach"):
            p.add_argument("--reason", required=True)
        if name in ("take", "cancel", "detach"):
            p.add_argument("--revision", type=int, required=True)


def common(root):
    """Only normal checkouts and reciprocal Git worktree mappings, no Git subprocess."""
    entry = safe(root, ".git")
    if entry.is_dir():
        base = entry
    else:
        need(entry.is_file(), "Shared mode needs a trusted local Git checkout")
        line = entry.read_text(encoding="utf8").strip()
        need(line.startswith("gitdir: "), "Unknown Git directory")
        target = (root / line[8:]).resolve(strict=True)
        base = target.parent.parent
        need(target.parent.name == "worktrees" and base.name == ".git", "Unsupported Git layout")
        back = safe(target, "gitdir").read_text(encoding="utf8").strip()
        pointer = safe(target, "commondir").read_text(encoding="utf8").strip()
        need((target / back).resolve(strict=True) == entry and
             (target / pointer).resolve(strict=True) == base, "Unconfirmed Git worktree")
    need(safe(base, "HEAD").is_file() and safe(base, "objects").is_dir(), "Not a Git checkout")
    return safe(base, "loom-lite-v1")


def store(root, task, create=False):
    from journal import check_private
    directory = common(root)
    need(check_private(directory, True, create), "No shared journal on this host")
    return directory, digest(flow.identifier(task).casefold()) + ".json"


def load(root, task):
    d, name = store(root, task)
    need(safe(d, name).is_file(), "Missing shared journal. Reconcile before continuing")
    packet = read(d, name)
    s = packet["state"]
    need(s["schema"] == 1 and digest(s) == packet["digest"] and
         s["task"]["id"] == s["book"]["id"] == task and
         s["task"]["relay"] == s["book"]["relay"] and
         s["tree"] == s["book"]["tree"] and s["revision"] == len(s["events"]),
         "Inconsistent shared journal")
    return s


def write(root, state, event, reason=None, member=None):
    state["revision"] += 1
    state["events"].append(dict(event=event, reason=reason, member=member or state["owner"],
                                time=datetime.now(timezone.utc).isoformat()))
    d, name = store(root, state["task"]["id"])
    save(d, name, dict(state=state, digest=digest(state)))


def local(root, t, active=True):
    s = load(root, t["id"])
    need(s["task"]["relay"] == t["relay"] and s["tree"] == checkout(root),
         "This tree is not the writer. Use relay show or take")
    need(s["phase"] == "active" or not active, "Use relay show to inspect the transfer")
    return s


def ledger(root, t):
    return local(root, t)["book"]


def update(root, b):
    t = read(root, flow.TASK)
    s = local(root, t)
    need(b["relay"] == t["relay"], "Stale task")
    s.update(book=b, task=t)
    write(root, s, b["history"][-1][1])


def close(root, t, reason):
    s = local(root, t)
    s.update(phase="closed", task=t)
    write(root, s, "archive", reason)
    safe(root, REF).unlink(missing_ok=True)


def owner(s, a):
    need(a.session == s["owner"]["session"], "Supply --session of the current writer before the command")


def member(a, s):
    identity = dict(actor=flow.identifier(a.actor), session=flow.identifier(a.new_session),
                    provider=flow.identifier(a.provider), agent=flow.identifier(a.agent),
                    model=a.model, role=getattr(a, "role", "worker"))
    need(re.fullmatch("[A-Za-z0-9][A-Za-z0-9_.:/+@-]{0,127}", a.model), "Invalid model name")
    for prev in s["members"]:
        need(prev["session"].casefold() != identity["session"].casefold(), "Use a fresh session")
        need(prev["actor"].casefold() != identity["actor"].casefold(), "Use a fresh actor")
    if identity["role"] != "worker":
        need(identity["actor"].casefold() not in workers(s["task"]), "Worker cannot review")
    if identity["role"] in ("product", "technical"):
        need(identity["role"] in flow.reviewers(s["task"]), "Unexpected reviewer")
    s["members"].append(identity)
    return identity


def workers(t):
    return {w["worker"].casefold() for w in t["packages"]}


def assigned(state, role):
    return next((i for i in reversed(state["members"]) if i["role"] == role), None)


def check_plan(root, t):
    s = local(root, t)
    for m in s["members"]:
        need(m["role"] == "worker" or m["actor"].casefold() not in workers(t),
             "Planner or reviewer overlaps implementation")
    if t["mode"] == "MICRO":
        return
    for i, r in enumerate(t["plans"] + [t["technical"]]):
        role = "planner" if i < 2 else "advisor"
        need(any(m["role"] == role and all(r[k] == m[k] for k in ("actor","session","provider"))
                 for m in s["members"]), "Register actual planning sessions with relay assign")
    if s["diverse"]:
        need(len({p["provider"].casefold() for p in t["plans"]}) == 2, "Use distinct plan providers")


def check_reviews(root, t, reviews, new_role):
    s = local(root, t)
    for role, r in reviews.items():
        m = assigned(s, role)
        need(m and r["reviewer"] == m["actor"], "Use assigned reviewer")
        if role == new_role:
            r["identity"] = m
        need(r["identity"] == m, "Reviewer replaced. Qualify again")
    if s["diverse"] and len(reviews) == 2:
        need(len({r["identity"]["provider"].casefold() for r in reviews.values()}) == 2,
             "Use distinct review providers")


def settled(s):
    need(not any(x["status"] == "unknown" for x in s.get("dispatches", {}).values()),
         "Orca launch UNKNOWN. Check the host, then use orca reconcile")


def authorize(root, t, a):
    s = local(root, t)
    if a.command in READS or (a.command == "design" and not a.record):
        return
    if a.command != "orca" or a.action != "reconcile":
        settled(s)
    if a.command == "review":
        m = assigned(s, a.role)
        need(m and a.session == m["session"] and m["actor"] == a.reviewer,
             "Confirm assigned reviewer and session")
    else:
        owner(s, a)


@contextmanager
def guard(root, a):
    """Order of locks is always tree first, then task in the common directory."""
    special = a.command == "relay"
    task = read(root, flow.TASK) if safe(root, flow.TASK).is_file() else {}
    ref = read(root, REF) if safe(root, REF).exists() else None
    shared = "relay" in task
    if not special and not shared:
        need(not ref, "Restore the shared task using relay repair")
        yield
        return
    key = (getattr(a, "task", None) if special else None) or task.get("id") or (ref or {}).get("id")
    d, name = store(root, key, special and a.action == "open")
    with file_lock(safe(d, name + ".lock")):
        if not special:
            need(ref and ref == marker(task), "Use relay take, repair or show first")
            authorize(root, task, a)
        yield


def marker(t):
    return dict(id=t["id"], relay=t["relay"])


def fingerprint(root):
    # Exclude only the carried task definition. Include settings, rules and code.
    return digest({k: v for k,v in inventory(root).items() if k != flow.TASK})


def describe(root, s):
    b = s["book"]
    return dict(task=s["task"]["id"], phase=s["phase"], revision=s["revision"],
                here=s["tree"] == checkout(root), owner=s["owner"], members=s["members"],
                diverse=s["diverse"], events=s["events"], pause=b.get("pause"),
                dispatches=s.get("dispatches", {}),
                issues=b["issues"], history=b["history"], requirements=s["task"]["requirements"],
                decisions=s["task"]["decisions"], mode=s["task"]["mode"])


def attach(root, s):
    t = s["task"]
    save(root, REF, marker(t))
    save(root, flow.TASK, t)
    # This is now a pointer only. The authoritative journal lives outside Git's index.
    safe(root, flow.BOOK).unlink(missing_ok=True)


def compatible(root, t, current):
    if current:
        need(current == t or ("relay" not in current and dict(current, relay=t["relay"]) == t),
             "Destination has another task or local edits")
    if safe(root, REF).exists():
        need(read(root, REF) == marker(t), "Destination already owns another task")


def transition(s, action):
    s["book"]["history"].append([datetime.now(timezone.utc).isoformat(), "relay-" + action])
    s["book"]["writer"] = s["owner"]

def command(root, a):
    action = a.action
    current = read(root, flow.TASK) if safe(root, flow.TASK).is_file() else {}
    ref = read(root, REF) if safe(root, REF).exists() else None
    key = getattr(a, "task", None) or current.get("id") or (ref or {}).get("id")
    reason = getattr(a, "reason", None)
    if reason is not None:
        need(flow.string(reason) and len(reason) <= 500, "Give a short reason")
    tree = checkout(root)
    if action == "open":
        d, name = store(root, key)
        need(not ref and "relay" not in current and not safe(d, name).exists(),
             "Already shared or archived. Use relay show")
        b = flow.book(root, current)
        token = secrets.token_hex(16)
        t = dict(current, relay=token)
        b.update(tree=tree, relay=token)
        s = dict(schema=1, phase="active", book=b, task=t, tree=tree,
                 diverse=a.diverse, events=[], revision=0, members=[])
        s["owner"] = member(a, s)
        # Registration of existing plan identities is checked again before qualification.
        transition(s, action)
        write(root, s, action)
        attach(root, s)
        return describe(root, s)
    s = load(root, key)
    t, b = s["task"], s["book"]
    if action == "show":
        return describe(root, s)
    settled(s)
    if action == "detach":
        need(s["revision"] == a.revision and (s["phase"] == "closed" or s["tree"] != tree),
             "Only detach a retired local copy")
        need(ref == marker(t) and current and marker(current) == ref and
             not safe(root, flow.BOOK).exists(), "Not a retired copy")
        save(root, CACHE + "retired/" + digest([ref, tree, a.revision]) + ".json",
             dict(task=current, reason=reason))
        safe(root, flow.TASK).unlink()
        safe(root, REF).unlink()
        return dict(detached=key)
    need(s["phase"] != "closed", "Task was archived")
    if action == "repair":
        owner(s, a)
        need(tree == s["tree"], "Only the recorded owner may repair")
        compatible(root, t, current)
        attach(root, s)
        return describe(root, s)
    if action == "take":
        need(s["phase"] == "offered" and a.revision == s["revision"] and s["tree"] != tree,
             "Need a fresh offer from a different worktree")
        compatible(root, t, current)
        need(not safe(root, flow.BOOK).exists(), "Preserve the destination's local journal")
        need(fingerprint(root) == s["snapshot"], "Reconcile code and settings before takeover")
        s.update(tree=tree, phase="active", owner=member(a, s))
        b["tree"] = tree
        for k in ("behavior", "E1", "W1", "I1"):
            b.pop(k, None)
        transition(s, action)
        write(root, s, action, reason)
        attach(root, s)
        return describe(root, s)
    owner(s, a)
    need(s["tree"] == tree and ref == marker(t) == marker(current), "Wrong worktree")
    if action == "cancel":
        need(s["phase"] == "offered" and s["revision"] == a.revision, "Offer is stale")
        s["phase"] = "active"
    else:
        need(s["phase"] == "active", "Writer is suspended during a transfer")
    s["task"] = current
    if action == "assign":
        identity = member(a, s)
        write(root, s, action, member=identity)
        return describe(root, s)
    if action == "offer":
        # Preserve any regression that is currently visible, even when the
        # underlying issue was previously resolved.
        b["issues"] = flow.current_issues(b, inventory(root))
        s.update(phase="offered", snapshot=fingerprint(root))
    if action == "switch":
        s["owner"] = member(a, s)
    transition(s, action)
    write(root, s, action, reason)
    return describe(root, s)
