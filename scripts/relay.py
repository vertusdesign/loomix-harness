"""Serialized local task transfers for cooperating agents in linked Git worktrees."""

import os
from pathlib import Path
import re
import secrets
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone

import flow
from workspace import CACHE, checkout, digest, file_lock, inventory, link, need, read, safe, same, save, volume

REF = CACHE + "relay.json"
ROLES = ("worker", "planner", "advisor", "product", "technical")
READS = {"status", "report", "plan", "inspect", "audit", "doctor", "verify", "release", "timings"}


def register(sub):
    r = sub.add_parser("relay", help="Share one active task within trusted local Git worktrees")
    actions = r.add_subparsers(dest="action", required=True)
    pick = actions.add_parser("suggest", help="Rank available choices without changing assignments")
    pick.add_argument("--role", choices=ROLES, required=True)
    pick.add_argument("--max-cost", type=int)
    for name in ("open", "show", "assign", "switch", "offer", "take", "cancel", "repair", "detach", "close"):
        p = actions.add_parser(name)
        if name in ("open", "switch", "assign", "offer", "take", "cancel"):
            p.add_argument("--brief", action="store_true", help="Show only the journal receipt")
        if name in ("take", "show", "repair", "detach", "close"):
            p.add_argument("--task", required=name in ("take", "repair", "close"))
        if name in ("take", "open", "switch", "assign"):
            for key in ("actor", "new-session", "provider", "model", "agent"):
                p.add_argument("--" + key, required=True)
        if name == "open":
            p.add_argument("--diverse", action="store_true")
        if name == "assign":
            p.add_argument("--role", choices=ROLES[1:], required=True)
        if name in ("switch", "cancel", "offer", "take", "detach", "close"):
            p.add_argument("--reason", required=True)
        if name in ("take", "cancel", "detach", "close"):
            p.add_argument("--revision", type=int, required=True)


def _pointer(path, observe):
    if not observe:
        return path.read_text(encoding="utf8").strip()
    with path.open("rb") as stream:
        raw = stream.read(16385)
    need(len(raw) <= 16384, "Oversized Git pointer")
    value = raw.decode("utf8").strip()
    need(value and not any(c in value for c in "\0\r\n"), "Invalid Git pointer")
    return value


def _local_path(base, value, observe):
    if not observe:
        return (base / value).resolve(strict=True)
    need(not value.replace(chr(92), "/").startswith("//"), "Local Git pointers only")
    path = Path(value)
    need(not path.drive or path.is_absolute(), "Use an unambiguous Git pointer")
    return Path(os.path.normpath(base / path))


def git_dirs(root, *, observe=False, expected=None):
    """Keep native relay resolution. Bound passive probes and verify peers before following links."""
    observe = observe or expected is not None
    entry = safe(root, ".git")
    if entry.is_dir():
        base = target = entry
    else:
        need(entry.is_file(), "Shared mode needs a trusted local Git checkout")
        line = _pointer(entry, observe)
        need(line.startswith("gitdir: "), "Unknown Git directory")
        target = _local_path(root, line[8:], observe)
        base = target.parent.parent
        need(target.parent.name == "worktrees" and base.name == ".git", "Unsupported Git layout")
    need(expected is None or base == expected, "Different repository")
    if target != base:
        if observe:
            need(not any(link(p.lstat()) for p in (target, *target.parents)), "Linked Git metadata")
        back = _pointer(safe(target, "gitdir"), observe)
        pointer = _pointer(safe(target, "commondir"), observe)
        need(
            _local_path(target, back, observe) == entry and _local_path(target, pointer, observe) == base,
            "Unconfirmed Git worktree",
        )
    need(safe(base, "HEAD").is_file() and safe(base, "objects").is_dir(), "Not a Git checkout")
    return base, target


def layout(root):
    """Git folders of any ordinary checkout. Only shared tasks need the standard layout."""
    try:
        return git_dirs(root, observe=True)
    except ValueError as error:
        if str(error) != "Unsupported Git layout":
            raise
    # A submodule, a separate Git folder or a worktree of a bare repository. Ask Git itself.
    from lanes import git
    need(Path(git(root, "rev-parse", "--show-toplevel")).resolve() == root, "Unconfirmed Git worktree")
    base, target = (Path(git(root, "rev-parse", "--path-format=absolute", key))
                    for key in ("--git-common-dir", "--absolute-git-dir"))
    if target != base:
        # A copied folder keeps the pointer of the original. The original answers for itself.
        back = Path(_pointer(safe(target, "gitdir"), True))
        need(back.is_absolute() and back.resolve() == (root / ".git").resolve(), "Unconfirmed Git worktree")
    return base, target


def common(root):
    return safe(git_dirs(root)[0], "loom-lite-v1")


def store(root, task, create=False):
    from journal import check_private

    directory = common(root)
    need(check_private(directory, True, create), "No shared journal on this host")
    return directory, digest(flow.identifier(task).casefold()) + ".json"


def load(root, task):
    d, name = store(root, task)
    need(safe(d, name).is_file(), "Missing shared journal. Reconcile before continuing")
    return validate_packet(read(d, name), task)


def validate_packet(packet, task):
    """Validate exactly the snapshot read, including for the multi-task registry."""
    flow.identifier(task)
    s = packet["state"]
    need(
        s["schema"] == 1
        and digest(s) == packet["digest"]
        and s["task"]["id"] == s["book"]["id"] == task
        and s["task"]["relay"] == s["book"]["relay"]
        and s["tree"] == s["book"]["tree"]
        and s["revision"] == len(s["events"]),
        "Inconsistent shared journal",
    )
    return s


def write(root, state, event, reason=None, member=None):
    from coordination import invalidate_stale
    invalidate_stale(state["task"], state["book"])
    if same(state["tree"], root):
        # A journal from before the volume ID takes over the current identity of its folder.
        state["tree"] = state["book"]["tree"] = checkout(root)
    state["revision"] += 1
    state["events"].append(
        dict(
            event=event,
            reason=reason,
            member=member or state["owner"],
            time=datetime.now(timezone.utc).isoformat(),
        )
    )
    d, name = store(root, state["task"]["id"])
    save(d, name, dict(state=state, digest=digest(state)))


def local(root, t, active=True):
    present(root, t)
    s = load(root, t["id"])
    if s["task"]["relay"] != t["relay"] or not same(s["tree"], root):
        from workspace import Named
        raise Named(
            "This tree is not the writer of %s. Use relay show or take. If the work went on in another worktree, free this "
            "folder with relay detach --revision %d --reason TEXT. If the recorded folder was moved or deleted, "
            "use relay close and then relay detach" % (t["id"], s["revision"]))
    need(s["phase"] == "active" or not active, "Use relay show to inspect the transfer")
    return s


def ledger(root, t):
    s = local(root, t)
    settled(s)
    return s["book"]


def update(root, b, member=None):
    t = read(root, flow.TASK)
    s = local(root, t)
    need(b["relay"] == t["relay"], "Stale task")
    s.update(book=b, task=t)
    write(root, s, b["history"][-1][1], member=member)


def close(root, t, reason, book):
    s = local(root, t)
    s.update(phase="closed", task=t, book=book)
    write(root, s, "archive", reason)


def restore_archive(root, state):
    task = state["task"]
    path = CACHE + "archive/" + flow.identifier(task["id"]) + ".json"
    payload = dict(task=task, ledger=state["book"], reason=state["events"][-1]["reason"])
    if safe(root, path).exists():
        need(read(root, path) == payload, "Archive exists")
    else:
        save(root, path, payload)


def owner(s, a):
    need(
        a.session == s["owner"]["session"],
        "Supply --session of the current writer before the command. relay show names it as " + s["owner"]["session"],
    )


def member(a, s):
    identity = dict(
        actor=flow.identifier(a.actor),
        session=flow.identifier(a.new_session),
        provider=flow.identifier(a.provider),
        agent=flow.identifier(a.agent),
        model=a.model,
        role=getattr(a, "role", "worker"),
    )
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


def verify_dispatch(s, member, revision):
    item = s.get("dispatches", {}).get(member["session"])
    if item and item.get("operation_key"):
        need(item["status"] in ("running", "launched") and item["member"] == member
             and item.get("outcome") != "stopped" and item["packet"]["revision"] == revision,
             "Specialist session stopped or assigned to a different revision")


def check_plan(root, t):
    s = local(root, t)
    for m in s["members"]:
        need(
            m["role"] == "worker" or m["actor"].casefold() not in workers(t),
            "Planner or reviewer overlaps implementation",
        )
    if t["mode"] == "MICRO":
        return
    for i, r in enumerate(t["plans"] + [t["technical"]]):
        role = "planner" if i < 2 else "advisor"
        need(
            any(
                m["role"] == role and all(r[k] == m[k] for k in ("actor", "session", "provider"))
                for m in s["members"]
            ),
            "Register actual planning sessions with relay assign",
        )
        verify_dispatch(s, next(m for m in s["members"] if m["session"] == r["session"]),
                        s["book"].get("E1"))
    if s["diverse"]:
        need(
            len({p["provider"].casefold() for p in t["plans"]}) == 2, "Use distinct plan providers"
        )


def check_reviews(root, t, reviews, new_role, run):
    s = local(root, t)
    for role, r in reviews.items():
        m = assigned(s, role)
        need(m and r["reviewer"] == m["actor"], "Use assigned reviewer")
        verify_dispatch(s, m, run)
        if role == new_role:
            need(not s.get("dispatches", {}).get(m["session"], {}).get("finished"),
                 "This specialist already finished")
            r["identity"] = m
        need(r["identity"] == m, "Reviewer replaced. Qualify again")
    if s["diverse"] and len(reviews) == 2:
        need(
            len({r["identity"]["provider"].casefold() for r in reviews.values()}) == 2,
            "Use distinct review providers",
        )


def settled(s):
    need(
        not any(x["status"] == "unknown" for x in s.get("dispatches", {}).values()),
        "Orca launch UNKNOWN. Check the host, then use orca reconcile. If its worktree was deleted, add --task",
    )


def cost_project(root, state):
    """Name the ledger with this task's reservations. A moved or copied repository can read it."""
    import harness
    project = state.get("cost_project", harness.project_id(root))
    need(re.fullmatch("[0-9a-f]{64}", project), "Inconsistent shared journal")
    return project


def cost_store(root):
    """Recognize the shared Git directory after its project was renamed. Earlier versions kept the device number."""
    folder = git_dirs(root)[0]
    meta = folder.stat()
    return [digest([disk, meta.st_ino]) for disk in (volume(folder, meta), meta.st_dev)] if meta.st_ino else [""]


def settlement(root, state):
    """Name the ledger for recording a final cost. A copy may do so only once the original is gone."""
    import harness
    project = cost_project(root, state)
    if project not in harness.accounts(root):
        need(state.get("cost_store") in filter(None, cost_store(root)) or not _original(root, state),
             "Settle these costs in the repository that opened the task. It still exists or cannot be checked")
    return project


def _original(root, state):
    """Does another repository still hold this task at the place where it was opened?"""
    place, name = state.get("cost_place"), digest(flow.identifier(state["task"]["id"]).casefold()) + ".json"
    if not isinstance(place, str):
        return True
    try:
        # A disk without a permanent ID can return with another device number.
        if os.path.samefile(Path(place, ".git"), git_dirs(root)[0]):
            return False
        return read(Path(place), ".git/loom-lite-v1/" + name)["state"]["task"]["relay"] == state["task"]["relay"]
    except (FileNotFoundError, NotADirectoryError):
        return False
    except (ValueError, OSError, KeyError, TypeError):
        return True


def finished(root, t, s):
    import harness
    runs = harness.records(harness.base(root), cost_project(root, s))
    need(not any(r["task"] == t["relay"] and not r.get("outcome") for r in runs.values()),
         "Reconcile all cost reservations before archive. If the worktree was deleted, use models finish --task")
    # The ledger decides. A copy of the journal can miss what the original settled later.
    need(all(not entry.get("operation_key") or entry.get("finished")
             or runs.get(entry["operation_key"], {}).get("outcome")
             for entry in s.get("dispatches", {}).values()),
         "Finish outstanding specialist costs before archive. If the worktree was deleted, use models finish --task")


def _present(root, tree):
    """Find the recorded checkout among this repository's worktrees that still exist."""
    from lanes import listing
    for lines in listing(root):
        path = Path(lines[0][9:])
        if path.is_dir() and same(tree, path):
            return path


def abandoned(root, key):
    """Load a task whose recorded worktree is gone, so that its last owner can settle it in another one."""
    s = load(root, flow.identifier(key))
    need(s["phase"] != "closed", "Task was archived")
    need(not _present(root, s["tree"]), "The recorded worktree still exists. Continue there")
    return s


def authorize(root, t, a):
    s = local(root, t)
    if a.command in READS or (a.command == "design" and not a.record):
        return
    if a.command != "orca" or a.action != "reconcile":
        settled(s)
    if a.command == "archive":
        finished(root, t, s)
    if a.command == "resolve" and a.withdrawn_by:
        # The assigned reviewer acts here, not the writer. flow.withdraw checks both names.
        return
    if a.command == "review" or (a.command == "admit" and a.action == "review"):
        m = assigned(s, a.role)
        need(
            m and a.session == m["session"] and m["actor"] == a.reviewer,
            "Confirm assigned reviewer and session",
        )
    else:
        owner(s, a)


def linked(root):
    """A missing link must not allow a local fork of an enrolled task."""
    if not (root / ".git").exists():
        return False
    try:
        common(root)
    except ValueError:
        # Other Git layouts cannot open a relay.
        return False
    return True


def conflict(root, key):
    return (
        key
        and linked(root)
        and safe(common(root), digest(flow.identifier(key).casefold()) + ".json").exists()
    )


def copied(root, task):
    """Did this shared task arrive without its journal, as a commit does in another clone? Damage is no proof."""
    from journal import check_private
    if "relay" not in task or safe(root, REF).exists():
        return False
    directory = common(root)
    name = digest(flow.identifier(task["id"]).casefold()) + ".json"
    return not (check_private(directory, True) and safe(directory, name).exists())


def present(root, task):
    if copied(root, task):
        from workspace import Named
        raise Named("The shared journal of %s does not exist in this clone. Its task file probably came with a commit. "
                    "Continue where the task was opened, or free this folder with relay detach --revision 0 --reason TEXT. "
                    "That accepts nothing and keeps a local copy of the file" % task["id"])


def retire(root, current, place, reason):
    save(root, CACHE + "retired/" + digest([marker(current), *place]) + ".json", dict(task=current, reason=reason))
    safe(root, flow.TASK).unlink()


@contextmanager
def guard(root, a, watch=False):
    """Order of locks is always tree first, then task in the common directory. A watcher only reads."""
    hold = (lambda path: nullcontext()) if watch else file_lock
    special = a.command == "relay"
    if getattr(a, "abandoned", None):
        d, name = store(root, a.abandoned)
        with hold(safe(d, name + ".lock")):
            yield
        return
    task = read(root, flow.TASK) if safe(root, flow.TASK).is_file() else {}
    ref = read(root, REF) if safe(root, REF).exists() else None
    shared = "relay" in task
    if not special and not shared:
        need(not ref, "Restore the shared task using relay repair")
        key = a.task if a.command == "start" else task.get("id")
        if key and linked(root):
            d, name = store(root, key, create=True)
            with hold(safe(d, name + ".lock")):
                need(
                    not safe(d, name).exists(),
                    "Task ID in shared journal. Use relay show or repair",
                )
                yield
        else:
            yield
        return
    key = (getattr(a, "task", None) if special else None) or task.get("id") or (ref or {}).get("id")
    need(key, "No active task here. Run start first" + (", or name a shared task with --task ID" if hasattr(a, "task") else ""))
    if key == task.get("id"):
        if special and a.action == "detach" and a.revision == 0 and copied(root, task):
            # Only the lock of this tree. There is no journal to protect, and none may appear.
            yield
            return
        present(root, task)
    d, name = store(root, key, special and a.action == "open")
    with hold(safe(d, name + ".lock")):
        if not special:
            need(ref and ref == marker(task), "Use relay take, repair or show first")
            authorize(root, task, a)
        yield


def marker(t):
    return dict(id=t["id"], relay=t["relay"])


def fingerprint(root):
    # Exclude only the carried task definition. Include settings, rules and code.
    return digest({k: v for k, v in inventory(root).items() if k != flow.TASK})


def uncommitted(root):
    """Files that another worktree cannot get from Git yet. Information only, so an unclear answer stays out."""
    from lanes import unclean
    try:
        return [name for name in unclean(root) if name != flow.TASK][:20]
    except ValueError:
        return []


def pending(s):
    """Files to commit before this offer can be taken. An offer of an earlier version does not name them."""
    names = s.get("uncommitted") if s["phase"] == "offered" else None
    return dict(uncommitted=names) if names else {}


def describe(root, s):
    b = s["book"]
    here = same(s["tree"], root)
    issues, view = b["issues"], "snapshot"
    if here and s["phase"] == "active":
        try:
            issues, view = flow.current_issues(b, inventory(root)), "current"
        except (ValueError, OSError):
            view = "snapshot-only: check workspace before continuing"
    return dict(
        task=s["task"]["id"],
        phase=s["phase"],
        revision=s["revision"],
        here=here,
        owner=s["owner"],
        members=s["members"],
        diverse=s["diverse"],
        events=s["events"],
        pause=b.get("pause"),
        dispatches=s.get("dispatches", {}),
        issues=issues,
        issue_view=view,
        history=b["history"],
        requirements=s["task"]["requirements"],
        decisions=s["task"]["decisions"],
        mode=s["task"]["mode"],
        **pending(s),
    )


def attach(root, s):
    t = s["task"]
    if safe(root, flow.BOOK).exists():
        need(
            s.get("before") == digest(read(root, flow.BOOK)),
            "Local history changed. Reconcile it first",
        )
    save(root, REF, marker(t))
    save(root, flow.TASK, t)
    # This is now a pointer only. The authoritative journal lives outside Git's index.
    safe(root, flow.BOOK).unlink(missing_ok=True)


def compatible(root, t, current):
    if current:
        need(
            current == t or ("relay" not in current and dict(current, relay=t["relay"]) == t),
            "Destination has another task or local edits",
        )
    if safe(root, REF).exists():
        need(read(root, REF) == marker(t), "Destination already owns another task")


def transition(s, action):
    s["book"]["history"].append([datetime.now(timezone.utc).isoformat(), "relay-" + action])
    s["book"]["writer"] = s["owner"]


def suggest(root, a, s):
    """Rank explicit local offers. Availability, price and skill are operator estimates."""
    need(a.max_cost is None or a.max_cost >= 0, "Use nonnegative budget units")
    import model_policy as mp
    host, client = mp.context(root)
    profile = read(root, CACHE + "providers.json")
    need(type(profile) is list and 0 < len(profile) <= 100, "Supply a small local provider list")
    other = {"product": "technical", "technical": "product", "planner": "planner"}.get(a.role)
    peer = assigned(s, other) if other else None
    previous = (peer or s["owner"])["provider"].casefold()
    ranked, seen = [], set()
    for row in profile:
        need(
            type(row) is dict
            and set(row)
            == {"provider", "model", "agent", "cost", "available", "remaining", "scores"}
            and type(row["available"]) is bool
            and all(type(row[k]) is int and row[k] >= 0 for k in ("cost", "remaining"))
            and type(row["scores"]) is dict
            and set(row["scores"]) <= set(ROLES)
            and all(type(n) is int and 0 <= n <= 100 for n in row["scores"].values())
            and re.fullmatch("[A-Za-z0-9][A-Za-z0-9_.:/+@-]{0,127}", row["model"]),
            "Invalid provider entry",
        )
        key = (
            flow.identifier(row["provider"]).casefold(),
            flow.identifier(row["agent"]).casefold(),
            row["model"].casefold(),
        )
        need(key not in seen, "Duplicate provider entry")
        seen.add(key)
        if host == "ambiguous" or (host not in ("orca", "terminal") and not mp.native_match(client, row)):
            continue
        if (
            not row["available"]
            or row["remaining"] == 0
            or a.role not in row["scores"]
            or (a.max_cost is not None and row["cost"] > a.max_cost)
            or (peer and s["diverse"] and key[0] == previous)
        ):
            continue
        ranked.append(
            dict(
                agent=row["agent"],
                provider=row["provider"],
                model=row["model"],
                score=row["scores"][a.role],
                cost=row["cost"],
                remaining=row["remaining"],
                different=key[0] != previous,
            )
        )
    ranked.sort(
        key=lambda x: (
            -x["score"],
            not x["different"],
            x["cost"],
            -x["remaining"],
            x["provider"],
            x["model"],
            x["agent"],
        )
    )
    return dict(role=a.role, choices=ranked, status="available" if ranked else "blocked")


def receipt(root, s, a):
    """Acknowledgment only. The recipient must still check their live assignment."""
    if not getattr(a, "brief", False):
        return describe(root, s)
    result = dict(
        task=s["task"]["id"],
        revision=s["revision"],
        phase=s["phase"],
        owner=s["owner"]["session"],
        paused=bool(s["book"].get("pause")),
        **pending(s),
    )
    if a.action == "assign":
        result["assigned"] = a.new_session
    return result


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
        need(
            not ref and "relay" not in current and not safe(d, name).exists(),
            "Already shared or archived. Use relay show",
        )
        b = flow.book(root, current)
        before = digest(b)
        from coordination import invalidate_stale
        invalidate_stale(current, b)
        if b.get("W1"):
            from coordination import exclusive
            exclusive(root, current, "Existing plan overlaps an approved shared task. Coordinate before opening relay")
        token = secrets.token_hex(16)
        t = dict(current, relay=token)
        b.update(tree=tree, relay=token, visit=token)
        import harness
        s = dict(
            schema=1,
            cost_project=harness.project_id(root),
            cost_store=cost_store(root)[0],
            cost_place=str(git_dirs(root)[0].parent),
            phase="active",
            book=b,
            task=t,
            tree=tree,
            before=before,
            diverse=a.diverse,
            events=[],
            revision=0,
            members=[],
        )
        s["owner"] = member(a, s)
        # Registration of existing plan identities is checked again before qualification.
        transition(s, action)
        write(root, s, action)
        attach(root, s)
        return receipt(root, s, a)
    if action == "detach" and a.revision == 0 and key == current.get("id") and copied(root, current):
        # The same commit can arrive again with other content. Keep each version.
        retire(root, current, [tree, digest(current)], reason)
        return dict(detached=key, journal=None, admission=False)
    s = load(root, key)
    t, b = s["task"], s["book"]
    if same(s["tree"], root):
        tree = s["tree"]
    if action == "show":
        return describe(root, s)
    if action == "repair" and s["phase"] != "closed":
        # Recover a lost pointer even when a launch receipt is missing. This
        # changes no shared authority and cannot settle or replay that launch.
        owner(s, a)
        need(tree == s["tree"], "Only the recorded owner may repair")
        compatible(root, t, current)
        attach(root, s)
        return describe(root, s)
    settled(s)
    if action == "suggest":
        need(s["phase"] == "active" and tree == s["tree"], "Not the active worktree")
        return suggest(root, a, s)
    if action == "detach" or (action == "repair" and s["phase"] == "closed"):
        if action == "repair":
            owner(s, a)
            need(tree == s["tree"], "Use detach to clean up a retired worktree")
        need(
            (action == "repair" or s["revision"] == a.revision)
            and (s["phase"] == "closed" or s["tree"] != tree),
            "Only detach a retired local copy",
        )
        need(
            (not ref or ref == marker(t))
            and (not current or marker(current) == marker(t))
            and not safe(root, flow.BOOK).exists(),
            "Not a retired copy",
        )
        if s["phase"] == "closed" and s["tree"] == tree:
            restore_archive(root, s)
        if current:
            retire(root, current, [tree, s["revision"]], reason)
        safe(root, REF).unlink(missing_ok=True)
        return dict(detached=key)
    need(s["phase"] != "closed", "Task was archived")
    if action == "close":
        owner(s, a)
        need(a.revision == s["revision"], "Journal changed. Check relay show")
        place = _present(root, s["tree"])
        need(not place, "The recorded worktree still exists. Archive the task there")
        finished(root, t, s)
        s["phase"] = "closed"
        write(root, s, "close", reason)
        return dict(closed=key, revision=s["revision"], unresolved=sorted(
            k for k, v in b["issues"].items() if v["status"] == "open"))
    if action == "take":
        gone = s["phase"] == "active" and s["tree"] != tree and not _present(root, s["tree"])
        need(
            s["phase"] == "offered" and a.revision == s["revision"] and s["tree"] != tree,
            "Need a fresh offer from a different worktree" + (
                ". Git lists no folder for the recorded one. If it was deleted, end the task with --session %s relay close "
                "--task %s --revision %d --reason TEXT and start a new one" % (s["owner"]["session"], key, s["revision"])
                if gone else ""),
        )
        compatible(root, t, current)
        need(not safe(root, flow.BOOK).exists(), "Preserve the destination's local journal")
        if fingerprint(root) != s["snapshot"]:
            from lanes import unclean
            odd = [name for name in unclean(root) if name != flow.TASK]
            left = s.get("uncommitted")
            raise ValueError("Reconcile code and settings before takeover. This worktree needs the same files as at the offer"
                             + (". Uncommitted here: " + ", ".join(odd[:3]) if odd else "")
                             + (". Uncommitted in the offering worktree: %s. Commit there, then check out that commit here"
                                % ", ".join(left[:3]) if left else "" if odd else ". Check out the same commit"))
        s.update(tree=tree, phase="active", owner=member(a, s))
        s.pop("before", None)
        b["tree"] = tree
        b["visit"] = secrets.token_hex(16)
        for k in ("behavior", "E1", "W1", "I1"):
            b.pop(k, None)
        transition(s, action)
        # Even an untracked task needs a reservation before ownership is committed.
        # A pre-commit crash can be retried or detached by checking the journal first.
        save(root, REF, marker(t))
        write(root, s, action, reason)
        attach(root, s)
        return receipt(root, s, a)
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
        return receipt(root, s, a)
    if action in ("offer", "switch"):
        # Preserve any regression that is currently visible, even when the
        # underlying issue was previously resolved.
        b["issues"] = flow.current_issues(b, inventory(root))
    if action == "offer":
        s.update(phase="offered", snapshot=fingerprint(root), uncommitted=uncommitted(root))
    if action == "switch":
        s["owner"] = member(a, s)
    transition(s, action)
    write(root, s, action, reason)
    return receipt(root, s, a)
