"""Read-only GitHub preflight. The checkout cannot select a network destination or launch CI."""
import base64
import os
from pathlib import Path
import shutil
import subprocess
from urllib.parse import quote

import execution
from lanes import git, OID
import workspace as ws
from workspace import need


def reader(root, name):
    paths = [p for p in os.get_exec_path() if os.path.isabs(p)
             and not Path(p).resolve().is_relative_to(root)]
    # Do not search the current directory, including on Windows.
    exe = next((Path(p) / ("gh.exe" if os.name == "nt" else "gh") for p in paths
                if shutil.which(str(Path(p) / ("gh.exe" if os.name == "nt" else "gh")))), None)
    need(exe and exe.is_file() and not exe.resolve().is_relative_to(root), "Install trusted GitHub CLI")
    env = dict(os.environ, GH_HOST="github.com", GH_PROMPT_DISABLED="1",
               GH_NO_UPDATE_NOTIFIER="1", GH_NO_EXTENSION_UPDATE_NOTIFIER="1", GH_PAGER="")
    env.pop("GH_REPO", None)

    def get(path=""):
        try:
            output = subprocess.check_output(
                [str(exe), "api", "--hostname", "github.com", "--method", "GET", "repos/" + name + path],
                cwd=exe.parent, env=env, timeout=15, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            need(len(output) <= 8388608, "Large response")
            return ws.parse(output)
        except (OSError, subprocess.SubprocessError, ValueError):
            raise ValueError("GitHub observation unavailable") from None
    return get


def pages(get, path, key=None):
    items = []
    for page in range(1, 11):
        data = get(path + ("&" if "?" in path else "?") + "per_page=100&page=" + str(page))
        batch = data[key] if key else data
        need(type(batch) is list and len(batch) <= 100, "Incomplete response")
        items.extend(batch)
        if len(batch) < 100:
            if key:
                need(len(items) == data["total_count"], "Incomplete listing")
            return items
    raise ValueError("Review large inventories separately")


def snapshot(root, oid, get=None):
    need(OID.fullmatch(oid), "Invalid object")
    try:
        names = git(root, "ls-tree", "-z", oid, "--", execution.DIRECTORY + "/")
    except ValueError:
        if not get:
            raise
        return remote_files(get, oid)
    files = {}
    for row in names.rstrip("\0").split("\0") if names else []:
        meta, path = row.split("\t", 1)
        if path.lower().endswith((".yml", ".yaml")):
            mode, kind, blob = meta.split()
            need(mode in ("100644", "100755") and kind == "blob" and OID.fullmatch(blob)
                 and int(git(root, "cat-file", "-s", blob)) <= 262144, "Inspect unusual workflow")
            files[path] = dict(execution.describe(git(root, "cat-file", "blob", blob, raw=True)), blob=blob)
    return files


def remote_files(get, oid):
    files = {}
    for part in (".github", "workflows", None):
        tree = get("/git/trees/" + oid)
        need(tree["truncated"] is False, "Incomplete tree")
        if part:
            child = next((x for x in tree["tree"] if x["path"] == part), None)
            if not child:
                return {}
            oid = child["sha"]
            need(child["type"] == "tree" and OID.fullmatch(oid), "Invalid tree")
        else:
            for item in tree["tree"]:
                if not item["path"].lower().endswith((".yml", ".yaml")):
                    continue
                blob = item["sha"]
                need(item["mode"] in ("100644", "100755") and OID.fullmatch(blob)
                     and item["size"] <= 262144, "Inspect unusual file")
                raw = get("/git/blobs/" + blob)
                need(raw["sha"] == blob and raw["encoding"] == "base64", "Check workflow blob")
                files[execution.DIRECTORY + "/" + item["path"]] = dict(
                    execution.describe(base64.b64decode(raw["content"])), blob=blob)
    return files


def history(root):
    if not (root / ".git").exists():
        return {}
    rows = git(root, "for-each-ref", "--format=%(objectname) %(refname)", "refs/heads", "refs/remotes")
    tips = dict(line.split(" ", 1)[::-1] for line in rows.splitlines())
    need(len(tips) <= 256, "Inspect larger branch inventories separately")
    sets = {oid: snapshot(root, oid) for oid in sorted(set(tips.values()))}
    return {ref: sets[oid] for ref, oid in tips.items()}


def protection(get, branch, info):
    protected = info["protected"]
    need(type(protected) is bool, "Unknown protection")
    checks = info.get("protection", {}).get("required_status_checks", {})
    required = {(row["context"], row.get("app_id")) for row in checks.get("checks", [])}
    for context in checks.get("contexts", []):
        if not any(name == context for name, _ in required):
            required.add((context, None))
    rules = []
    if protected:
        rules = pages(get, "/rules/branches/" + branch)
        for row in rules:
            if row["type"] == "required_status_checks":
                required.update((x["context"], x.get("integration_id"))
                                for x in row["parameters"]["required_status_checks"])
    return required, sorted({x["type"] for x in rules})


def outstanding(get, oid, required):
    if not required:
        return []
    runs = pages(get, "/commits/" + oid + "/check-runs?filter=latest", "check_runs")
    pending = []
    for name, app in required:
        matches = [row for row in runs if row["name"] == name and row["head_sha"] == oid
                   and app and app > 0 and row["app"]["id"] == app]
        if len(matches) != 1 or matches[0]["status"] != "completed" or matches[0]["conclusion"] != "success":
            pending.append(name)
    return sorted(set(pending))


def observe(root, cfg, name, branch, free_digest, out):
    execution.identity(name, branch)
    bound = cfg.get("execution", {})
    need(name == bound.get("github", cfg.get("completion", {}).get("github", name))
         and branch == bound.get("branch", cfg.get("delivery", branch)), "Check the bound Git destination")
    need(not git(root, "rev-parse", "--show-prefix"), "Use a repository root")
    head = git(root, "rev-parse", "HEAD")
    need(OID.fullmatch(head), "Check the proposed revision")
    local = snapshot(root, head)
    blocks = []
    out.update(network=True, ready=False, confirmed=False, admission=False, github=name, branch=branch,
               revision=head, blockers=blocks, remote="unknown", native_checks=True, outgoing=local)
    encoded = quote(branch, safe="")
    path = "/branches/" + encoded
    try:
        get = reader(root, name)
        repo = get()
        need(repo["full_name"].lower() == name.lower(), "Repository moved")
        public = repo["visibility"] == "public" and repo["private"] is False
        info = get(path)
        old = info["commit"]["sha"]
        need(info["name"] == branch and OID.fullmatch(old), "Invalid branch")
        out.update(remote=old, protected=info["protected"], visibility=repo["visibility"])
        required, rules = protection(get, encoded, info)
        out["rules"] = rules
        permissions = get("/actions/permissions")
        enabled = permissions["enabled"]
        need(type(enabled) is bool, "Check permissions")
        out["actions_enabled"] = enabled
        out["recommendation"] = ("ci-required" if required else
                                 "hybrid" if public and len(set(out["platforms"]) |
                                 {v for x in local.values() for v in x["runners"]}) > 1 else
                                 "local-first" if public else "local-only")
        if enabled and out["profile"] == "local-only":
            blocks.append("disable-repository-actions")
        if info["protected"] and old != head:
            blocks.append("use-protected-branch-process")
        if set(rules) - {"pull_request", "merge_queue", "required_status_checks", "non_fast_forward",
                         "required_linear_history", "creation", "deletion", "update", "required_signatures"}:
            blocks.append("verify-additional-rules-externally")
        if old != head:
            try:
                if git(root, "merge-base", head, old) != old:
                    blocks.append("reconcile-remote")
            except ValueError:
                blocks.append("fetch-and-reconcile")
        required.update((x["name"], x["app_id"]) for x in out["hosted"] if x["placement"] == "required")
        if out["profile"] == "ci-required" and not required:
            blocks.append("identify-mandatory-checks")
        out["required"] = sorted({key for key, _ in required})
        if out["profile"] == "local-only" and required:
            blocks.append("resolve-required-external-policy")
        out["pending"] = outstanding(get, head, required)
        if out["pending"]:
            blocks.append("required-checks-unverified")

        # Enumerate branch tips even with repository Actions off. Historical gaps then
        # remain visible but cannot dispatch a job on any ref.
        try:
            branches = pages(get, "/branches")
            tips = {x["name"]: x["commit"]["sha"] for x in branches}
            need(len(tips) == len(branches) and tips.get(branch) == old
                 and repo["default_branch"] in tips and len(tips) <= 128, "Incomplete branches")
            sets = {sha: snapshot(root, sha, get) for sha in sorted(set(tips.values()))}
            out["branches"] = {ref: dict(revision=sha, workflows=sets[sha]) for ref, sha in tips.items()}
            if enabled:
                auto = [row for group in [local, *sets.values()] for row in group.values()
                        if row["trigger"] != "manual"]
                if auto and old != head:
                    workflows = pages(get, "/actions/workflows", "workflows")
                    out["workflow_states"] = {row["path"]: row["state"] for row in workflows}
                    scope = ws.digest([name, branch, head, tips, local, sets, out["workflow_states"]])
                    out["cost_scope"] = scope
                    if any(not x["runners"] or "review" in x["runners"] for x in auto):
                        blocks.append("unverified-runner")
                    if not public or free_digest != scope or any(x["trigger"] == "unknown" for x in auto):
                        blocks.append("review-free-public-workflow-scope" if public else "automatic-private-workflow")
                if old != head and tips != {x["name"]: x["commit"]["sha"] for x in pages(get, "/branches")}:
                    blocks.append("branch-inventory-drift")
        except (ValueError, KeyError, TypeError, IndexError):
            out["inventory_incomplete"] = True
            if enabled and old != head:
                blocks.append("incomplete-live-inventory")
        if get(path) != info or get("/actions/permissions") != permissions or get()["visibility"] != repo["visibility"]:
            blocks.append("remote-drift")
    except (ValueError, KeyError, TypeError, IndexError):
        blocks.append("verify-repository-controls")
    if (git(root, "rev-parse", "HEAD") != head or not execution.committed(root, head)
            or git(root, "status", "--porcelain=v1", "--untracked-files=normal")):
        blocks.append("local-drift")
    out["ready"] = not blocks
    out["confirmed"] = out["ready"] and out["remote"] == head
    return out
