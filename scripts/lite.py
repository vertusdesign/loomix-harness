"""Local iteration on explicitly reviewed paths. Never issues admission or promotion evidence."""

from fnmatch import fnmatchcase
from collections import Counter
from hashlib import new as hasher
import os
from pathlib import PurePosixPath
import re
import secrets
import subprocess
import sys
import time

import flow
import gate
from lanes import git, OID
from profiles import RULES
import workspace as ws
from workspace import need

BASE = ws.CACHE + "lite-base.json"
LAST = ws.CACHE + "lite-run.json"
TIERS = ("lite", "standard", "full")
GUARDED = {"package.swift", "package.resolved", "makefile", "gnumakefile", "dockerfile", "androidmanifest.xml",
           "project.pbxproj", "gradlew", "podfile", "package.json", "pyproject.toml",
           "cargo.toml", "info.plist", "cmakelists.txt", "requirements.txt", "gemfile"}
RESOURCES = {".strings", ".stringsdict", ".xcstrings", ".po", ".txt", ".md", ".rst"}
DANGER = re.compile(r"removeItem|unlink\s*\(|rmtree|rm\s+-rf|drop\s+table|deleteRecursively|"
                    r"SecItem|Keychain|codesign|entitlement|signingConfig|keystore|migrat|"
                    r"schemaVersion|requestAccess|CGRequest|AXIsProcessTrusted|uses-permission|"
                    r"NS\w+UsageDescription|ScreenCaptureKit|SCStream|Process\s*\(|Runtime\.getRuntime", re.I)
REVIEW = re.compile(r"URLSession|https?://|NWConnection|OkHttp|\bactor\b|DispatchQueue|"
                    r"@unchecked\s+Sendable|Task\.detached|NSLock|\bsynchronized\b", re.I)


def register(sub):
    p = sub.add_parser("lite", allow_abbrev=False, help="Preview reviewed local checks for the working tree")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--anchor", metavar="COMMIT", help="Pin the reviewed clean starting commit by full ID")
    group.add_argument("--run", action="store_true")
    group.add_argument("--approve", metavar="RUN", help="Record a separate session's local STANDARD review")
    group.add_argument("--gate", action="store_true")
    p.add_argument("--trust", help="Reviewed local fingerprint from the preview")
    p.add_argument("--finding", help="Review evidence and counterexample for --approve")
    p.add_argument("--risk", action="append", choices=sorted(flow.RISKS))
    p.add_argument("--level", choices=ws.LEVELS)


def validate(cfg):
    spec = cfg["lite"]
    error = "Check lite.areas and lite.checks in .loom/project.json against references/lite.md"
    need(type(spec) is dict and {"areas"} <= spec.keys() <= {"areas", "checks", "timeout_seconds"}
         and type(spec["areas"]) is list and 0 < len(spec["areas"]) <= 128, error)
    names = {c["id"] for c in cfg["checks"]}
    extra = spec.get("checks", {})
    need(type(extra) is dict and not names.intersection(extra), error)
    for key, args in extra.items():
        need(re.fullmatch("[a-z0-9_-]{1,64}", key) and type(args) is list and args
             and all(type(s) is str and s.strip() and "\0" not in s for s in args)
             and not args[0].lower().endswith((".cmd", ".bat")), error)
    limit = spec.get("timeout_seconds", 300)
    need(type(limit) is int and 1 <= limit <= 3600, error)
    for area in spec["areas"]:
        need(type(area) is dict and set(area) == {"paths", "tier", "checks"}
             and area["tier"] in TIERS and type(area["paths"]) is list and area["paths"]
             and all(type(v) is str and v.strip() and not v.startswith("/") and "\\" not in v
                     and ".." not in v.split("/") for v in area["paths"])
             and type(area["checks"]) is list and (area["checks"] or area["tier"] == "full")
             and all(isinstance(k, str) and k in names | extra.keys() for k in area["checks"]), error)


def _tree(root, index=False):
    raw = git(root, *("ls-files", "--stage", "-z") if index else
              ("ls-tree", "-rz", "HEAD"), raw=True)
    entries = {}
    for record in raw.decode("utf8").split("\0"):
        if not record:
            continue
        desc, path = record.split("\t", 1)
        mode, kind, oid = desc.split()
        if index:
            kind, oid = oid, kind
        need(mode in ("100644", "100755", "120000") and kind == ("0" if index else "blob")
             and path not in entries and OID.fullmatch(oid), "Resolve conflicts or submodules before lite")
        entries[path] = [mode, oid]
    return entries


def _blob(root, path, info):
    """Compare actual staged bytes, including partial staging and line ending conversion."""
    mode, oid = info
    if mode == "120000":
        return False
    file = ws.safe(root, path)
    if not file.is_file() or file.stat().st_size > 16 * 1024**2:
        return False
    raw = file.read_bytes()
    for data in (raw, raw.replace(b"\r\n", b"\n")):
        digest = hasher("sha1" if len(oid) == 40 else "sha256")
        digest.update(b"blob %d\0" % len(data))
        digest.update(data)
        if digest.hexdigest() == oid:
            return True
    return False


def _store(root, path, value):
    ws.save(root, path, dict(record=value, checksum=ws.digest(value)))


def _load(root, path):
    if not ws.safe(root, path).exists():
        return {}
    wrapper = ws.read(root, path)
    need(type(wrapper) is dict and type(wrapper.get("record")) is dict
         and wrapper.get("checksum") == ws.digest(wrapper["record"]),
         "Corrupt local lite record. Inspect the checkout and re-establish its reviewed anchor")
    return wrapper["record"]


def _identity(root):
    need((root / ".git").exists() and not git(root, "rev-parse", "--show-prefix"),
         "Run lite at a Git checkout root")
    return git(root, "rev-parse", "--verify", "HEAD^{commit}")


def anchor(root, commit):
    need(OID.fullmatch(commit) and _identity(root) == commit, "Use the full reviewed HEAD commit for --anchor")
    files = {}
    plan, cfg = ws.plan(root, snapshot=files)
    tree = _tree(root)
    need("lite" in cfg and not flow.active(root) and not ws.safe(root, ws.CACHE + "relay.json").exists()
         and not git(root, "status", "--porcelain=v1", "--untracked-files=no")
         and tree == _tree(root, True) and set(tree) == set(files)
         and all(line.startswith("H ") for line in git(root, "ls-files", "-v", "-z").split("\0") if line)
         and _identity(root) == commit, "Anchor a reviewed, clean and fully tracked checkout without a managed task")
    record = dict(checkout=ws.checkout(root), engine=ws.engine(), commit=commit, files=files, tree=tree,
                  epoch=secrets.token_hex(16), config=ws.digest(cfg))
    _store(root, LAST, {})
    _store(root, BASE, record)
    return dict(status="anchored", base=commit, level=plan["level"], release_evidence=False)


def _protected(path):
    p = PurePosixPath(path.lower())
    return (p.name in GUARDED | RULES or any(part.startswith(".") for part in p.parts)
            or p.name.endswith((".entitlements", ".plist", ".gradle", ".gradle.kts", ".lock",
                                ".sh", ".ps1", ".cmd", ".bat", ".xcconfig", ".sql", ".pem", ".key"))
            or set(p.parts) & {"tests", "test", "scripts", "tools", "gradle", "ci", "buildsrc"}
            or "capturecontroller" in p.name or "recorder" in p.parts or "capture" in p.parts)


def _matches(name, pattern):
    # * stays in one directory. A trailing /** explicitly opts into descendants.
    path, glob = name.split("/"), pattern.split("/")
    if glob[-1] == "**":
        glob = glob[:-1]
        if len(path) <= len(glob):
            return False
    elif len(path) != len(glob):
        return False
    return all(fnmatchcase(part, pat) for part, pat in zip(path, glob))


def _classify(root, cfg, base, files, changes):
    from escalation import assess
    spec = cfg["lite"]
    before = base["files"]
    lines = 0
    reasons, checks, code = [], [], []
    ranks = [0]

    def raise_to(tier, reason):
        ranks.append(TIERS.index(tier))
        if reason not in reasons and len(reasons) < 12:
            reasons.append(reason)

    for name in changes:
        if _protected(name) or name not in files or before.get(name, [None, 0])[1] != files[name][1]:
            return "full", ["protected, deleted or mode changed: " + name], []
        matches = [a for a in spec["areas"] if any(_matches(name, pat) for pat in a["paths"])]
        if not matches:
            return "full", ["unmapped: " + name], []
        for area in matches:
            if area["tier"] == "full":
                return "full", ["protected area: " + name], []
            if area["tier"] == "standard":
                raise_to("standard", "review area: " + name)
            checks.extend(area["checks"])
        path = ws.safe(root, name)
        suffix = path.suffix.lower()
        if path.stat().st_size > 2 * 1024**2 or len(changes) > 512:
            return "full", ["large or uncertain inputs"], []
        data = path.read_bytes()
        if b"\0" in data:
            return "full", ["binary input: " + name], []
        try:
            text = data.decode("utf-8-sig")
        except UnicodeError:
            return "full", ["unsupported encoding: " + name], []
        if DANGER.search(text):
            return "full", ["sensitive operation: " + name], []
        catalog = path.name.lower() == "strings.xml" and any(
            part.startswith("values") for part in name.split("/"))
        if suffix not in RESOURCES and not catalog:
            code.append(name)
            if len(code) > 20:
                return "full", ["large scope"], []
            prior = ""
            if name in before:
                oid = base["tree"][name][1]
                need(OID.fullmatch(oid), "Check the lite anchor")
                if int(git(root, "cat-file", "-s", oid)) > 2 * 1024**2:
                    return "full", ["large prior input"], []
                original = git(root, "cat-file", "blob", oid, raw=True)
                prior = original.decode("utf-8-sig", "replace")
                if b"\0" in original or DANGER.search(prior):
                    return "full", ["sensitive prior input: " + name], []
            delta = Counter(text.splitlines())
            delta.subtract(prior.splitlines())
            lines += sum(abs(n) for n in delta.values())
            if lines > 400 or (not any(delta.values()) and prior.splitlines() != text.splitlines()):
                raise_to("standard", "large or reordered edit")
            if REVIEW.search(prior):
                raise_to("standard", "prior review signal: " + name)
            if REVIEW.search(text) or suffix in {".xml", ".json"}:
                raise_to("standard", "review signal: " + name)
    signals = set(assess(changed=code)["reasons"])
    if signals - {"wide-change"} or len(code) > 20:
        return "full", sorted(signals) or ["large scope"], []
    if len(code) > 6 or "wide-change" in signals:
        raise_to("standard", "wide change")
    return TIERS[max(ranks)], reasons, list(dict.fromkeys(checks))


def _hidden(name, spec):
    if PurePosixPath(name).name.casefold() == ".ds_store" or name == ".claude/settings.local.json":
        return False
    # A sibling outside the path map can still be compiled into the same product.
    # Only tolerate conventional top-level build output outside the map.
    if name not in (".build", ".gradle", "build", "dist", "DerivedData"):
        return True
    for area in spec["areas"]:
        for pattern in area["paths"]:
            # A pruned directory could contain a mapped file.
            if _matches(name, pattern) or _matches(name, "/".join(pattern.split("/")[:len(name.split("/"))])):
                return True
    return False


def preview(root, cfg, risks=(), level=None, files=None, exclusions=None):
    from execution import HOST

    def full(reason):
        return dict(status="escalate", tier="full", reasons=[reason], checks=[],
                    release_evidence=False, next="Use the managed FULL workflow")

    if risks or level in ("strict", "critical", "release") or flow.active(root) or any(
            ws.safe(root, path).exists() for path in (ws.CACHE + "relay.json", flow.INCOMING)):
        return full("explicit risk, requested level or managed work")
    if cfg.get("execution", {}).get("host", HOST) != HOST:
        return full("native system required: " + cfg["execution"]["host"])
    base = _load(root, BASE)
    if not base:
        return full("Pin a reviewed clean commit with lite --anchor COMMIT before editing")
    if (base["checkout"] != ws.checkout(root) or base["engine"] != ws.engine()
            or base["config"] != ws.digest(cfg)):
        return full("checkout, engine or project policy changed")
    head = _identity(root)
    git(root, "merge-base", "--is-ancestor", base["commit"], head)
    if files is None:
        exclusions = set()
        files = ws.inventory(root, exclusions=exclusions)
    if exclusions is None or any(_hidden(n, cfg["lite"]) for n in exclusions):
        return full("ignored inputs overlap mapped areas or check infrastructure")
    current = ws.view(ws.project_names(files))
    lock = ws.read(root, ws.LOCK)
    if not compatible(lock, current) or not ws.has_notice(ws.safe(root, ws.binding(root)).read_bytes()):
        return full("binding or discovery changed")
    profiles, floor, _ = ws.policy(current["discovery"], cfg, level)
    if (floor in ("critical", "release") or cfg["floor"] == "strict" or cfg["models"]
            or set(profiles) & {"native", "backend", "persistence", "data", "stateful", "automation"}
            or cfg.get("engineering") or set(current["discovery"]["hints"]) & {"browser", "sqlite", "telegram"}):
        return full("project has stronger mandatory controls")
    prior = base["files"]
    changed = sorted(n for n in prior.keys() | files.keys() if prior.get(n) != files.get(n))
    tree, index = _tree(root), _tree(root, True)
    if (set(tree) - files.keys() or set(index) - files.keys() or prior.keys() - index.keys()
            or prior.keys() - tree.keys()):
        return full("deleted or hidden tracked input")
    for name in index:
        if ((name in prior and index[name][0] != base["tree"][name][0])
                or (name not in prior and index[name][0] != "100644")):
            return full("file type or executable bit changed")
        if index[name] != tree.get(name) and (name not in changed or not _blob(root, name, index[name])):
            return full("partial staging or index mismatch")
        if name in tree and index[name][0] != tree[name][0]:
            return full("staged mode change")
    committed = git(root, "diff", "--no-ext-diff", "--no-textconv", "--no-renames",
                    "--name-only", "-z", base["commit"], head, "--", raw=True)
    affected = set(committed.decode("utf8").split("\0")) - {""}
    if (affected - set(changed) or any(name not in tree or not _blob(root, name, tree[name])
                                      for name in affected)):
        return full("a committed change is hidden by working edits")
    if not changed:
        return dict(tier="clean", status="clean", checks=[], reasons=[], release_evidence=False,
                    next="Preview again after editing")
    tier, reasons, checks = _classify(root, cfg, base, files, changed)
    if tier == "full":
        return full(reasons[0])
    token = ws.digest([base, head, index, files, cfg, os.name, sys.version, sys.executable])
    return dict(status="preview", base=base["commit"], head=head, tier=tier, files=len(changed),
                reasons=reasons, checks=checks, diff=token, release_evidence=False,
                next="Review the diff and checks, then run lite --run --trust " + token)


def compatible(lock, current):
    """Only local previews may tolerate new paths within the same discovery contract."""
    def facts(view):
        d = view["discovery"]
        return [view["version"], view["engine"], dict(d, signals=sorted(d["signals"]))]
    return facts(lock) == facts(current)


def _check(root, cfg, key):
    extra = cfg["lite"].get("checks", {})
    if key not in extra:
        check = next(c for c in cfg["checks"] if c["id"] == key)
        result = gate.invoke(check, root, {"id": key})
        gate.counts(result, key)
        return result["passed"]
    args = [s.replace("{loom}", str(ws.HOME)) for s in extra[key]]
    if args[0] == "{python}":
        args[0] = sys.executable
    need(not args[0].rstrip(" .").lower().endswith((".cmd", ".bat")), "Use a reviewed executable")
    subprocess.run(args, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, check=True, shell=False,
                   timeout=cfg["lite"].get("timeout_seconds", 300))
    return "exit-zero"


def _run(root, cfg, item, author):
    from parallel import activity
    from resources import slots
    row = dict(diff=item["diff"], run=secrets.token_hex(16), author=author,
               status="running", seconds={}, completed={})
    _store(root, LAST, row)
    with activity(root):
        for key in item["checks"]:
            with slots(root, cfg, [key]):
                need(preview(root, ws.config(root)) == item, "Checkout changed while waiting. Preview lite again")
                start = time.monotonic()
                try:
                    row["completed"][key] = _check(root, cfg, key)
                except (subprocess.SubprocessError, OSError, ValueError) as error:
                    row["failed"] = key
                    row["status"] = "failed"
                    row["error"] = "timeout" if isinstance(error, subprocess.TimeoutExpired) else "check failed"
                row["seconds"][key] = round(time.monotonic() - start, 3)
            if row["status"] == "failed":
                _store(root, LAST, row)
                return dict(item, **row, next="Inspect the failed check locally, fix and preview again")
    need(preview(root, ws.config(root)) == item, "Checkout changed during checks. Preview lite again")
    row["status"] = "review" if item["tier"] == "standard" else "passed"
    _store(root, LAST, row)
    return dict(item, **row, next="Obtain a separate review of this run" if row["status"] == "review"
                else "Local checks complete. Keep native delivery and release checks")


def command(root, a):
    cfg = ws.config(root)
    need("lite" in cfg, "Review references/lite.md and configure lite in .loom/project.json first")
    need(not a.finding or a.approve, "Use --finding only with --approve RUN")
    if a.anchor is not None:
        return anchor(root, a.anchor)
    item = preview(root, cfg, a.risk, a.level)
    if item["status"] != "preview":
        need(not (a.run or a.approve) or item["status"] == "escalate", "No local change to check")
        return item
    if not (a.run or a.gate or a.approve):
        return item
    if not a.gate:
        need(a.trust == item["diff"], "Review lite preview and supply its exact --trust fingerprint")
        need(a.session and re.fullmatch(r"[\w.-]{1,96}", a.session), "Use --session ID before lite")
    if a.run:
        return _run(root, cfg, item, a.session)
    row = _load(root, LAST)
    valid = (row.get("diff") == item["diff"] and row.get("status") in ("passed", "review")
             and set(row["completed"]) == set(item["checks"]) == set(row["seconds"])
             and all((type(n) is int and n > 0) or n == "exit-zero" for n in row["completed"].values()))
    if a.approve:
        need(valid and item["tier"] == "standard" and row["status"] == "review"
             and a.approve == row["run"] and a.session.casefold() != row["author"].casefold()
             and a.finding and 16 <= len(a.finding.strip()) <= 2000,
             "A separate reviewer must supply the current --approve RUN and a concrete --finding")
        row.update(status="passed", reviewer=a.session, finding=a.finding.strip())
        _store(root, LAST, row)
    if not valid:
        return dict(item, status="missing")
    if item["tier"] == "standard" and not (row.get("reviewer") and row.get("finding")
                                         and row["reviewer"].casefold() != row["author"].casefold()):
        return dict(item, status="review", run=row["run"], next="Obtain a separate review of this run")
    return dict(item, status=row["status"], run=row["run"], next="Keep native delivery and release checks")
