"""Build a reviewable Git object from explicitly offered, frozen revisions."""

import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import unicodedata

import coordination
import lanes
import workspace as ws
from workspace import need


MAX = 32
SIZE = 1024 * 1024
RULES = {"agents.md", "agents.override.md", "claude.md", "claude.local.md", "gemini.md",
         "skill.md", "codeowners", ".gitattributes", ".gitmodules", ".gitignore"}


def register_options(parser):
    parser.add_argument("--component", action="append", default=[], help="Shared component ID for ready")
    parser.add_argument("--contract", action="append", default=[], help="Shared contract ID for ready")


def git(root, *args, index=None, data=b"", date=None):
    """Use plumbing only for composition. No filters, merge drivers or signing."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
               GIT_OPTIONAL_LOCKS="0", GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1",
               GIT_GRAFT_FILE=os.devnull, GIT_ALLOW_PROTOCOL="")
    if index:
        env["GIT_INDEX_FILE"] = str(index)
    if date:
        for role in ("AUTHOR", "COMMITTER"):
            env["GIT_" + role + "_NAME"] = "Loomix integration"
            env["GIT_" + role + "_EMAIL"] = "integration@example.invalid"
            env["GIT_" + role + "_DATE"] = date
    try:
        out = subprocess.check_output(
            ["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=" + os.devnull,
             "-c", "submodule.recurse=false", "-c", "core.splitIndex=false", *args],
            cwd=root, env=env, input=data, stderr=subprocess.DEVNULL, timeout=30)
        need(len(out) <= 16 * SIZE, "Git result too large for automatic composition")
        return out.decode("utf8").rstrip("\r\n")
    except (OSError, subprocess.SubprocessError, UnicodeError):
        raise ValueError("Check local Git objects, ancestry and isolated index") from None


def clean(root):
    import flow
    import relay
    _, metadata = relay.git_dirs(root, observe=True)
    pointer = ws.safe(metadata, "HEAD").read_text(encoding="utf8").strip()
    if not lanes.OID.fullmatch(pointer):
        ref = pointer[5:]
        need(pointer.startswith("ref: refs/heads/") and ref + ":" in git(
            root, "for-each-ref", "--format=%(refname):%(symref)", ref).splitlines(),
            "Offer an exact local branch or detached HEAD")
    keys = git(root, "config", "--null", "--name-only", "--list").split("\0")
    need(not any(k.lower().startswith("filter.") for k in keys),
         "Use a worktree without external Git filters")
    tracked = git(root, "ls-files", "-z", "-v", "--stage").split("\0")[:-1]
    need(tracked and all(line.startswith(("H 100644 ", "H 100755 ")) for line in tracked),
         "Check sparse, hidden, linked or unmerged index entries")
    names = {ws.portable(line.split("\t", 1)[1]) for line in tracked}
    extra = sorted(name for name in set(ws.inventory(root, False, include_ignored=True)) - names - {flow.TASK}
                   if not lanes.finder(root / name))
    need(not extra, "Check ignored candidate inputs before offering: " + ", ".join(extra[:3]))
    lanes.committed(root, "Offer only a clean, committed revision", "--ignore-submodules=all")


def canonical(name):
    return unicodedata.normalize("NFC", name.casefold())


def delta(root, old, new, protected):
    raw = git(root, "diff-tree", "-r", "-z", "--raw", "--no-commit-id", "--no-abbrev",
              "--no-renames", "--no-ext-diff", "--no-textconv", old, new, "--")
    pairs = raw.split("\0")
    need(pairs.pop() == "" and len(pairs) % 2 == 0 and len(pairs) <= 8192, "Check Git change set")
    changes, seen = {}, set()
    for meta, name in zip(pairs[::2], pairs[1::2]):
        before, mode, previous, oid, kind = meta[1:].split()
        need(meta.startswith(":") and kind in ("A", "D", "M")
             and {before, mode} <= {"000000", "100644", "100755"}
             and all(lanes.OID.fullmatch(k) and len(k) == len(old) for k in (previous, oid)),
             "Unsupported Git entry")
        key = canonical(name)
        parts = key.split("/")
        need(0 < len(name) <= 1024 and name.isprintable() and not set(name) & set("\\:*?")
             and all(p and not p.endswith((" ", ".")) for p in parts) and key not in seen,
             "Unsafe or aliased Git path")
        need(not set(parts) & ({".loom", ".github", ".codex", ".claude"} | ws.IGNORE)
             and parts[-1] not in RULES and key not in protected, "Protected integration input changed")
        seen.add(key)
        changes[name] = [before, mode, previous, oid]
    return changes


def ids(values):
    import flow
    need(type(values) is list and len(values) <= 256, "Check component or contract IDs")
    return sorted({flow.identifier(k).casefold() for k in values})


def protected_paths(cfg):
    early = cfg.get("preflight", {})
    paths = set(early.get("required", []))
    paths.update(cfg.get("admission", {}).get("required", []))
    for check in cfg["checks"] + cfg["models"] + early.get("adapters", []):
        paths.update(value.replace("\\", "/").removeprefix("./") for value in check["argv"]
                     if not value.startswith("-"))
    for key in ("architecture", "contract"):
        if cfg.get("engineering", {}).get(key):
            paths.add(cfg["engineering"][key])
    return {canonical(k) for k in paths}


def offer(queue, a, cfg, head, base):
    import admission
    import flow
    root = queue.root
    need(head != base, "Offer a separate feature revision")
    git(root, "merge-base", "--is-ancestor", base, head)
    clean(root)
    p, current = ws.plan(root, a.level)
    need(cfg == current and not p["missing"], "Resolve missing obligations before offering")
    ticket = admission.frozen(root, p, current, starting=True)
    need(type(ticket) is dict and ticket, "Missing frozen pre-review evidence")
    paths, components, contracts, protected = set(), set(), set(), set()
    if "task" in p:
        task = ws.read(root, flow.TASK)
        paths, components, contracts = coordination.scopes(task)
        protected = {canonical(r["source"]) for r in task["requirements"]}
    components.update(ids(a.component))
    contracts.update(ids(a.contract))
    diff = delta(root, base, head, protected | protected_paths(cfg))
    need(diff and ("task" not in p or set(diff) == set(p["task"]["changed"])),
         "Check committed changes against the approved work package")
    need(ws.plan(root, a.level)[0] == p, "Candidate changed during registration")
    clean(root)
    return dict(owner=ws.checkout(root), head=head, base=base, config=ws.digest([cfg, ws.engine()]),
                level=p["level"], candidate=p["candidate"], proof=ws.digest(ticket), delta=ws.digest(diff),
                planned=sorted(paths), protected=sorted(protected),
                components=ids(list(components)), contracts=ids(list(contracts)))


def load(path, key):
    if not lanes.plain(path):
        return []
    need(path.stat().st_size <= SIZE, "Oversized offer registry")
    packet = ws.parse(path.read_bytes().decode("utf8"))
    rows = packet["offers"]
    need(set(packet) == {"offers", "digest"} and type(rows) is list and len(rows) <= MAX
         and packet["digest"] == ws.digest([key, rows]), "Damaged offer registry")
    for row in rows:
        need(type(row) is dict and set(row) == {
            "owner", "head", "base", "config", "candidate", "proof", "delta", "planned",
            "protected", "components", "contracts", "issued", "expires", "level"}
            and row["level"] in ws.LEVELS
            and all(re.fullmatch("[0-9a-f]{64}", row[k]) for k in
                    ("owner", "config", "candidate", "proof", "delta"))
            and all(lanes.OID.fullmatch(row[k]) for k in ("head", "base"))
            and all(type(row[k]) is int for k in ("issued", "expires"))
            and row["expires"] == row["issued"] + lanes.TTL
            and all(row[k] == ids(row[k]) for k in ("components", "contracts"))
            and all(type(row[k]) is list and all(type(v) is str and v for v in row[k])
                    for k in ("planned", "protected")), "Invalid integration offer")
    need(all(len({r[k] for r in rows}) == len(rows) for k in ("head", "owner")),
         "Duplicate integration offer")
    return rows


def save(path, key, rows):
    packet = dict(offers=rows, digest=ws.digest([key, rows]))
    need(len(ws.raw(packet)) <= SIZE, "Oversized offer registry")
    ws.replace(path.parent, path.name, ws.raw(packet))


def registry(queue):
    return queue.folder / (queue.key + ".offers.json")


def withdraw(root, branch):
    queue = lanes.Queue(root, branch)
    path = registry(queue)
    with lanes.lock(queue.folder, queue.key):
        rows = load(path, queue.key)
        owner = ws.checkout(root)
        remaining = [r for r in rows if r["owner"] != owner]
        if remaining != rows:
            save(path, queue.key, remaining)
    return dict(withdrawn=remaining != rows, admission=False)


def assemble(root, rows, base, cfg, *, rebuild=False):
    """Check every source before writing objects. Never resolve a conflict implicitly."""
    if rebuild:
        need(len(rows) == 1 and rows[0]["base"] != base, "Rebuild one source after a destination advance")
    else:
        need(len(rows) >= 2, "At least two current offers are required")
    expected = ws.digest([cfg, ws.engine()])
    protected = protected_paths(cfg).union(*(r["protected"] for r in rows))
    combined, scope, advances = {}, (set(), set(), set()), {}
    for row in rows:
        old, head = row["base"], row["head"]
        need(row["config"] == expected and len(base) == len(old) == len(head)
             and git(root, "merge-base", "--all", base, head) == old,
             "Check the original base, policy, source inclusion and fast-forward ancestry")
        changes = delta(root, old, head, protected)
        need(changes and ws.digest(changes) == row["delta"], "Changed feature input")
        names = {canonical(n) for n in (*changes, *row["planned"])}
        current = names, set(row["components"]), set(row["contracts"])
        need(not any(coordination.overlap(scope, current).values()),
             "Resolve overlapping paths, components or contracts with the owners")
        if old != base:
            if old not in advances:
                advances[old] = {canonical(n) for n in delta(root, old, base, protected)}
            need(not coordination.overlap(current, (advances[old], set(), set()))["files"],
                 "Destination changed a feature path. Refresh the feature first")
        for prior, added in zip(scope, current):
            prior.update(added)
        combined.update(changes)
    sources = [r["head"] for r in rows]
    need(set(git(root, "merge-base", "--independent", *sources).splitlines()) == set(sources),
         "Resolve stacked features before independent composition")
    with tempfile.TemporaryDirectory(prefix="loomix-index-") as folder:
        index = Path(folder) / "index"
        git(root, "read-tree", "--no-sparse-checkout", base, index=index)
        entries = "".join(f"{mode} {oid}\t{name}\0"
                          for name, (_, mode, _, oid) in sorted(combined.items()))
        git(root, "update-index", "-z", "--index-info", index=index, data=entries.encode())
        tree = git(root, "write-tree", index=index)
    need(lanes.OID.fullmatch(tree) and delta(root, base, tree, protected) == combined,
         "Combined tree does not contain the exact feature changes")
    parents = [base, *sources]
    stamps = git(root, "rev-list", "--timestamp", "--no-walk", *parents, "--").splitlines()
    date = f"@{max(int(line.split()[0]) for line in stamps) + 1} +0000"
    args = [arg for parent in parents for arg in ("-p", parent)]
    head = git(root, "commit-tree", "--no-gpg-sign", tree, *args,
               data=b"Combine frozen features for independent qualification\n", date=date)
    need(lanes.OID.fullmatch(head)
         and git(root, "rev-list", "--parents", "-1", head).split() == [head, *parents],
         "Check combined commit ancestry")
    return dict(head=head, base=base, tree=tree, sources=sources, advanced=bool(advances),
                level=max((r["level"] for r in rows), key=ws.LEVELS.index), admission=False,
                next="For managed work record E1/W1 on base, then advance to head. Freeze and verify there.")


def rebuild_source(root, cfg, level, head, base):
    """Reconstruct only this checkout's reviewed delta. Never honor a stale approval."""
    import admission
    import flow
    clean(root)
    p, current = ws.plan(root, level)
    prior = admission.read(root, p)
    need(cfg == current and not p["missing"] and prior.get("status") == "frozen"
         and prior["candidate"] == p["candidate"] and prior["git"][0] == head
         and set(prior["reviews"]) == set(admission.roles(p, cfg))
         and all(v["decision"] == "approve" for v in prior["reviews"].values()),
         "Identify a clean, previously frozen source revision")
    old = prior["git"][1]
    need(lanes.OID.fullmatch(old) and old != base and old != head, "Check destination advance")
    task = ws.read(root, flow.TASK) if "task" in p else {}
    protected = {canonical(r["source"]) for r in task.get("requirements", [])}
    paths, components, contracts = coordination.scopes(task) if task else ([], [], [])
    change = delta(root, old, head, protected | protected_paths(cfg))
    need(not task or set(change) == set(p["task"]["changed"]), "Check reviewed change set")
    row = dict(base=old, head=head, protected=protected, planned=paths, components=components,
               contracts=contracts, config=ws.digest([cfg, ws.engine()]), delta=ws.digest(change), level=p["level"])
    result = assemble(root, [row], base, cfg, rebuild=True)
    clean(root)
    need(ws.plan(root, level)[0] == p and admission.read(root, p) == prior, "Source changed during rebuild")
    return dict(result, destination_changes=sorted(delta(root, old, base, protected | protected_paths(cfg))),
                original_base=old)


def offers(queue, *, assembling):
    """Read the registry under the queue lock. An offline tree keeps its offer but cannot join a batch."""
    path = registry(queue)
    prior = load(path, queue.key)
    mine = ws.checkout(queue.root)
    if all(r["owner"] == mine for r in prior):
        return prior
    listed = lanes.worktrees(queue.root)
    if listed is None:
        need(not assembling, "Cannot verify the offering worktrees. Restore access before combining")
        return prior
    present = {mine, *map(ws.checkout, listed)}
    kept = [r for r in prior if r["owner"] in present]
    if kept != prior:
        save(path, queue.key, kept)
    return kept


def command(root, a, cfg, branch):
    need(branch == cfg.get("delivery") and not a.include, "Use configured delivery without --include")
    need(a.action == "ready" or not (a.component or a.contract), "Declare scopes with delivery ready")
    if a.action == "withdraw":
        return withdraw(root, branch)
    queue = lanes.Queue(root, branch)
    path = registry(queue)
    with lanes.lock(queue.folder, queue.key):
        head, base = queue.revisions()
        now = int(time.time())
        live, _ = queue.current(base, now)
        prior = offers(queue, assembling=a.action == "combine")
        rows = [r for r in prior if r["issued"] <= now < r["expires"]]
        if rows != prior:
            save(path, queue.key, rows)
        if a.action == "candidates":
            return dict(base=base, retired=len(prior) - len(rows), admission=False,
                        candidates=[dict(head=r["head"], base=r["base"], expires=r["expires"],
                                         mine=r["owner"] == ws.checkout(root)) for r in rows])
        if a.action == "rebuild":
            need(not any(r["head"] == head for r in live), "Cancel the current reservation first")
            result = rebuild_source(root, cfg, a.level, head, base)
        elif a.action == "ready":
            need(not any(r["owner"] == queue.owner or r["head"] == head for r in live),
                 "Cancel the source reservation before offering it")
            need(len(rows) < MAX and not any(r["owner"] == ws.checkout(root) or r["head"] == head
                                            for r in rows), "Full registry or duplicate. Withdraw first")
            row = offer(queue, a, cfg, head, base)
            row.update(issued=now, expires=now + lanes.TTL)
            rows.append(row)
            result = dict(head=head, base=base, expires=row["expires"], admission=False, ready=True)
        else:
            need(a.action == "combine" and len(prior) == len(rows), "Offers expired. Recheck candidates")
            need(not {r["head"] for r in rows} & {r["head"] for r in live},
                 "An offered revision already has a reservation")
            result = assemble(root, sorted(rows, key=lambda r: r["head"]), base, cfg)
        need(queue.unchanged(head, base) and all(r["expires"] > time.time() for r in rows),
             "Git changed or an offer expired during composition")
        if a.action == "ready":
            save(path, queue.key, rows)
        return result
