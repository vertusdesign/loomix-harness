"""Coordinate declared scopes in the existing shared Git relay journals."""

from contextlib import contextmanager
from bisect import bisect_left
from pathlib import Path, PurePosixPath
import re

import workspace as ws

LIMIT = 256


def invalidate_stale(task, book):
    """A journal must never publish a W1 stamp for a different plan."""
    import flow
    if book.get("W1") and not (book.get("E1") and "baseline" in book and
                              book["W1"] == flow.plan_stamp(book["E1"], task, book["baseline"])):
        for key in ("W1", "behavior"):
            book.pop(key, None)


def register(sub):
    p = sub.add_parser("coordinate", allow_abbrev=False, help="Inspect shared task scopes and integration order")
    p.add_argument("--target", type=Path, help="Intended linked Git destination")
    p.add_argument("--base", help="Previously observed destination token")
    p.add_argument("--include", action="append", default=[], help="Archived feature task to integrate")
    p.add_argument("--verify-combined", action="store_true", help="Verify the current combined candidate")
    p.add_argument("--integration-owner", help="Proposed actor responsible for integration")


def scopes(task):
    import flow

    paths, components, contracts = set(), set(), set()
    packages = task.get("packages")
    ws.need(type(packages) is list and len(packages) <= LIMIT, "Check task packages")
    for package in packages:
        ws.need(type(package) is dict and type(package.get("paths")) is list
                and type(package.get("components")) is list, "Check task packages")
        for name in package["paths"]:
            ws.need(type(name) is str and len(name) <= 1024 and name
                    and PurePosixPath(name).as_posix() == name
                    and all(part not in ("", ".", "..") for part in name.split("/"))
                    and not any(c in name for c in "\\:*?"), "Check planned paths")
            paths.add(name.casefold())
        components.update(flow.identifier(k).casefold() for k in package["components"])
        ws.need(type(package.get("contracts", [])) is list, "Check contract IDs")
        contracts.update(flow.identifier(k).casefold() for k in package.get("contracts", []))
        ws.need(len(paths) + len(components) + len(contracts) <= 4096, "Scope too large")
    return paths, components, contracts


def overlap(left, right):
    lp, lc, lt = left
    rp, rc, rt = right
    # Preserve side and directory boundaries without comparing every pair of paths.
    ordered = sorted(rp)
    files = set()
    for name in lp:
        prefix = name + "/"
        i = bisect_left(ordered, prefix)
        if (name in rp or (i < len(ordered) and ordered[i].startswith(prefix))
                or any(name[:j] in rp for j, c in enumerate(name) if c == "/")):
            files.add(name)
    return dict(files=sorted(files), components=sorted(lc & rc), contracts=sorted(lt & rt))


def registry(root, include_closed=False):
    """Read bounded, validated relay records. Never inspect sibling source trees."""
    import relay

    folder = relay.common(root)
    if not folder.exists():
        return []
    from journal import check_private
    ws.need(check_private(folder, True), "Check shared registry")
    records = []
    for path in folder.iterdir():
        if not re.fullmatch(r"[0-9a-f]{64}\.json", path.name):
            continue
        packet = ws.read(folder, path.name)
        task = packet["state"]["task"]["id"]
        ws.need(path.name == ws.digest(task.casefold()) + ".json", "Check shared task identity")
        state = relay.validate_packet(packet, task)
        if state["phase"] == "closed" and not include_closed:
            continue
        book, t = state["book"], state["task"]
        approved = bool(book.get("W1"))
        if approved:
            import flow
            ws.need(book.get("E1") and book.get("baseline") is not None
                    and book["W1"] == flow.plan_stamp(book["E1"], t, book["baseline"]),
                    "Shared plan changed. Reconcile before coordinating")
        import flow
        owners = [dict(worker=flow.identifier(p["worker"]) if p.get("worker") else None, paths=p["paths"],
                       components=p["components"], contracts=p.get("contracts", []))
                  for p in t["packages"]]
        records.append(dict(id=task, tree=state["tree"], phase=state["phase"],
                            owner=state["owner"]["actor"], packages=owners,
                            approved=approved, scope=scopes(t)))
    return records


@contextmanager
def planning_guard(root):
    """Serialize competing W1 decisions across tasks in the same repository."""
    import relay
    from journal import check_private

    folder = relay.common(root)
    ws.need(check_private(folder, True, True), "Shared registry unavailable")
    with ws.file_lock(ws.safe(folder, "coordination.lock")):
        yield


def conflicts(root, task, records=None):
    proposed = scopes(task)
    found = []
    for record in registry(root) if records is None else records:
        if record["id"].casefold() == task["id"].casefold():
            continue
        hit = overlap(proposed, record["scope"])
        if any(hit.values()):
            found.append(dict(task=record["id"], approved=record["approved"], **hit))
    return sorted(found, key=lambda x: x["task"].casefold())


def exclusive(root, task, message):
    """Refuse a second approved plan for the same scope, and name what holds it."""
    hits = [hit for hit in conflicts(root, task) if hit["approved"]]
    if not hits:
        return
    import relay
    names = ["%s (%s)" % (hit["task"], ", ".join((hit["files"] + hit["components"] + hit["contracts"])[:3]))
             for hit in hits[:3]]
    text = message + ": " + ", ".join(names)
    for hit in hits:
        s = relay.load(root, hit["task"])
        if not relay._present(root, s["tree"]):
            text += (". The worktree of %s no longer exists. Its last owner closes it with relay close --task %s "
                     "--revision %d" % (hit["task"], hit["task"], s["revision"]))
            break
    raise ValueError(text)


def command(root, a):
    import flow
    from parallel import destination

    ws.need(a.base is None or (a.target and re.fullmatch("[0-9a-f]{64}", a.base)),
            "Check target and base")
    snapshot = registry(root, include_closed=bool(a.include))
    records = [r for r in snapshot if r["phase"] != "closed"]
    own = ws.read(root, flow.TASK) if flow.active(root) else None
    pairs = []
    for i, left in enumerate(records):
        for right in records[i + 1:]:
            hit = overlap(left["scope"], right["scope"])
            if any(hit.values()):
                pairs.append(dict(tasks=sorted([left["id"], right["id"]]), **hit))
    result = dict(tasks=[dict(id=r["id"], phase=r["phase"], approved=r["approved"],
                              owner=r["owner"], packages=r["packages"],
                              paths=sorted(r["scope"][0]), components=sorted(r["scope"][1]),
                              contracts=sorted(r["scope"][2]))
                         for r in sorted(records, key=lambda r: r["id"].casefold())],
                  overlaps=sorted(pairs, key=lambda p: p["tasks"]),
                  current=own["id"] if own else None,
                  current_conflicts=conflicts(root, own, records) if own else [],
                  integration="review-overlaps-then-qualify-combined", admission=False)
    if (root / ws.CONFIG).is_file():
        cfg = ws.config(root)
        if "delivery" in cfg:
            import delivery
            result["delivery"] = delivery.status(root, cfg["delivery"])
    if a.target:
        _, token = destination(root, a.target)
        result["base"] = token
        if a.base:
            result["base_changed"] = token != a.base
    if a.include:
        if a.integration_owner:
            flow.identifier(a.integration_owner)
        current_owner = next((r["owner"] for r in records
                              if r["tree"] == ws.checkout(root)), None)
        owner = a.integration_owner or current_owner
        ws.need(a.target and len(a.include) <= LIMIT and
                len(set(k.casefold() for k in a.include)) == len(a.include),
                "Select distinct archived tasks and a destination")
        closed = {r["id"].casefold(): r for r in snapshot if r["phase"] == "closed"}
        ws.need(all(k.casefold() in closed for k in a.include), "Confirm archived task identities")
        selected = [closed[k.casefold()] for k in a.include]
        ws.need(all(r["approved"] for r in selected), "Confirm archived task plans")
        collisions = []
        for i, left in enumerate(selected):
            for right in selected[i + 1:]:
                hit = overlap(left["scope"], right["scope"])
                if any(hit.values()):
                    collisions.append(dict(tasks=[left["id"], right["id"]], **hit))
        result["integration_plan"] = dict(
            owner=owner, proposed_order=[r["id"] for r in selected], overlaps=collisions,
            steps=["verify-source-revisions", "resolve-overlaps", "recheck-destination",
                   "qualify-and-review-combined-candidate"],
            ready=False)
        if a.verify_combined:
            import gate
            from parallel import location
            ws.need(location(root, str(a.target))[0] == root.resolve(),
                    "Verify the combined candidate in the destination worktree")
            p, cfg = ws.plan(root)
            proof = gate.evidence(root, p, cfg, "verify")
            result["integration_plan"].update(candidate=p["candidate"], seal=proof["seal"],
                                              native_candidate_seal_verified=True)
    else:
        ws.need(not a.verify_combined, "Select archived tasks for combined verification")
    return result
