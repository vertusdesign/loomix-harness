"""Execution placement is independent of risk, admission, Git rights and billing authority."""
import os
import re
import sys

import workspace as ws
from workspace import need

PROFILES = ("local-only", "local-first", "hybrid", "ci-required")
TARGET = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}")
PLATFORM = re.compile(r"[a-z0-9][a-z0-9_.-]{0,62}")
HOST = {"win32": "windows", "darwin": "macos"}.get(sys.platform, sys.platform)
DIRECTORY = ".github/workflows"


def identity(name, branch):
    from lanes import validate as check_branch
    need(type(name) is str and TARGET.fullmatch(name) and ".." not in name
         and not name.lower().endswith(".git"), "Use a reviewed GitHub owner/repository")
    check_branch(branch)


def validate(cfg):
    policy = cfg["execution"]
    need(type(policy) is dict and policy.keys() <= {
        "profile", "github", "branch", "platforms", "host", "hosted", "clean"
    } and policy.get("profile") in PROFILES, "Select a verification profile")
    if "github" in policy or "branch" in policy:
        identity(policy.get("github"), policy.get("branch"))
        need(cfg.get("delivery", policy["branch"]) == policy["branch"]
             and cfg.get("completion", {}).get("github", policy["github"]) == policy["github"],
             "Execution target differs from delivery")
    platforms = policy.get("platforms", [])
    need(type(platforms) is list and len(platforms) <= 64
         and all(type(p) is str and PLATFORM.fullmatch(p) for p in platforms)
         and len(platforms) == len(set(platforms)), "Check target platforms")
    if "host" in policy:
        need(policy["host"] in ("windows", "linux", "macos"), "Check required local system")
    need(type(policy.get("clean", False)) is bool, "Use a boolean clean checkout requirement")
    checks = policy.get("hosted", [])
    need(type(checks) is list and len(checks) <= 128, "Check hosted coverage")
    names = set()
    for row in checks:
        need(type(row) is dict and {"name", "risk", "platform", "app_id"} <= row.keys()
             <= {"name", "risk", "platform", "app_id", "required", "equivalent"}
             and all(type(row[k]) is str and row[k].isprintable() and row[k] == row[k].strip()
                     and 0 < len(row[k]) <= 255 for k in ("name", "risk", "platform"))
             and len(row["risk"]) >= 12 and row["platform"] in platforms
             and row["name"] not in names and type(row["app_id"]) is int and row["app_id"] > 0
             and type(row.get("required", False)) is bool, "Bind each check to an app, target and risk")
        names.add(row["name"])
        if "equivalent" in row:
            need(row["equivalent"] in {c["id"] for c in cfg["checks"]}
                 and row["platform"] == policy.get("host"), "Check local equivalent and platform")
        need(policy["profile"] != "local-only"
             and not (row.get("required") and policy["profile"] == "local-first"),
             "Resolve conflicting external obligations")
    return policy


def placement(cfg):
    policy = cfg.get("execution", {"profile": "local-first"})
    mode = policy["profile"]
    rows = []
    for item in policy.get("hosted", []):
        required = mode == "ci-required" or item.get("required", False)
        if required:
            where = "required"
        elif "equivalent" in item:
            where = "covered-by-native"
        elif mode == "local-first":
            where = "optional-diagnostic"
        else:
            where = "distinct-platform-check"
        rows.append(dict(item, placement=where))
    return dict(profile=mode, explicit="execution" in cfg, system=HOST,
                platforms=policy.get("platforms", []), hosted=rows,
                local=[x["id"] for x in cfg.get("checks", []) + cfg.get("models", [])],
                clean=policy.get("clean", False), paid=False, dispatch=False)


def describe(data):
    """Recognize a deliberately small manual-only grammar. Unknown syntax is never clearance."""
    import hashlib
    result = dict(sha256=hashlib.sha256(data).hexdigest(), trigger="unknown", events=[], runners=[])
    if len(data) > 262144 or b"\0" in data:
        return result
    try:
        text = data.decode("utf-8-sig")
    except UnicodeError:
        return result
    lines = [line.rstrip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    labels = re.findall(r"(?m)^ +-? *os: +([\w.-]+) *$", text)
    parsed = 0
    standard = re.compile(r"(?:ubuntu-(?:latest|22\.04|24\.04)|windows-(?:latest|2022|2025)|macos-(?:latest|14|15|26))")
    for line in lines:
        match = re.match(r"""^\s*["']?runs-on["']?\s*:\s*(.*)""", line)
        if match:
            parsed += 1
            name = match[1].split("#")[0].strip().strip("'\"")
            choices = labels if name == "${{ matrix.os }}" and labels else [name]
            for value in choices:
                label = value if standard.fullmatch(value) else "review"
                if label not in result["runners"]:
                    result["runners"].append(label)
    if (parsed != text.count("runs-on") or re.search(r"(?i)\.ya?ml(?:@|['\"\s,}]|$)", text)
            or re.search(r"(?m)^ +uses: +[^\n]*\.github/workflows/", text)
            or ("matrix.os" in text and len(labels) != len(re.findall(r"\bos['\"]?\s*:", text)))):
        if "review" not in result["runners"]:
            result["runners"].append("review")
    keys = [i for i, line in enumerate(lines) if re.match(r"""^["']?on["']?\s*:""", line)]
    if len(keys) != 1:
        return result
    i = keys[0]
    tail = lines[i].split(":", 1)[1].split("#")[0].strip()
    block = []
    for line in lines[i + 1:]:
        if not line.startswith(" "):
            break
        block.append(line.split("#")[0].rstrip())
    if tail:
        tokens = re.findall(r"[A-Za-z_][A-Za-z_0-9]*", tail)
    else:
        tokens = [m[1] for line in block
                  if (m := re.match(r"""^ +["']?([a-z_]+)["']?\s*:""", line))]
    events = sorted(set(tokens) & set(
        "push pull_request pull_request_target workflow_dispatch workflow_call schedule workflow_run "
        "repository_dispatch merge_group create delete release issues issue_comment page_build "
        "watch fork status deployment check_run check_suite pull_request_review discussion".split()))
    result["events"] = events
    manual = re.fullmatch(r"""(?:workflow_dispatch|'workflow_dispatch'|"workflow_dispatch")""", tail)
    single = len(block) == 1 and re.fullmatch(r""" +["']?workflow_dispatch["']?:\s*(?:\{\})?""", block[0])
    plain = all(re.match(r"""^(?: |["']?(?:name|run-name|on|permissions|env|defaults|concurrency|jobs)["']? *:)""",
                         line) for line in lines)
    plain = plain and not any(x in text for x in ("<<:", "\t", "\r\r"))
    if plain and ((manual and not block) or (not tail and single)):
        result["trigger"] = "manual"
    elif set(events) - {"workflow_dispatch"}:
        result["trigger"] = "auto"
    return result


def workflows(root):
    folder = ws.safe(root, DIRECTORY)
    if not folder.is_dir():
        return {}
    result = {}
    for path in sorted(folder.iterdir()):
        if path.suffix.lower() in (".yaml", ".yml"):
            name = path.relative_to(root).as_posix()
            file = ws.safe(root, name)
            result[name] = describe(file.read_bytes() if file.stat().st_size <= 262144 else b"")
    return result


def summary(root, cfg):
    out = placement(cfg)
    out["workflows"] = workflows(root)
    out["review_triggers"] = [name for name, item in out["workflows"].items() if item["trigger"] != "manual"]
    out["remote"] = "not-observed"
    out["before_sync"] = "actions --sync --github OWNER/REPO --branch BRANCH"
    return out


def setup(root, cfg, github=None, branch=None):
    """Never take a network destination or permission to access it from a project file."""
    from github_read import history, observe
    out = summary(root, cfg)
    if github or branch:
        identity(github, branch)
    try:
        if github and (root / ".git").exists():
            return observe(root, cfg, github, branch, None, out)
        out["history"] = history(root)
    except ValueError:
        out.update(inventory_incomplete=True, ready=False)
    return out


def committed(root, head):
    """Refuse index shortcuts that can hide drift even from a clean Git status."""
    from lanes import git
    if any(not row.startswith("H ") for row in git(root, "ls-files", "-v", "-z").split("\0") if row):
        return False
    current = ws.safe(root, ws.CONFIG)
    tracked = git(root, "ls-tree", head, "--", ws.CONFIG)
    if not tracked:
        return not current.exists()
    return (tracked.startswith(("100644 blob ", "100755 blob ")) and current.is_file()
            and ws.digest(ws.read(root, ws.CONFIG)) == ws.digest(ws.parse(
                git(root, "cat-file", "blob", head + ":" + ws.CONFIG, raw=True))))


def qualify(root, cfg):
    if not cfg.get("execution", {}).get("clean"):
        return
    from lanes import finder, git
    status = git(root, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all", "--ignored",
                 "--", ".", ":(exclude).loom/local", raw=True).split(b"\0")
    # Only untracked Loomix metadata may accompany the source, ignored or not. Its bytes
    # remain part of the candidate fingerprint. A modified tracked file still fails.
    metadata = {mark + b" .loom/" + name + b".json" for mark in (b"!!", b"??")
                for name in (b"task", b"incoming", b"design")}
    message = "Use a clean isolated checkout of the committed candidate"
    odd = [item[3:].decode("utf8", "replace") for item in status if item and item not in metadata
           and not (item[:2] in (b"??", b"!!") and finder(root / os.fsdecode(item[3:])))]
    need(not odd, message + ". Check " + ", ".join(ascii(name)[1:-1] for name in odd[:3]))
    need(not git(root, "rev-parse", "--show-prefix")
         and committed(root, git(root, "rev-parse", "HEAD"))
         and not git(root, "ls-files", "--", ".loom/local"), message)


def inspect(root, cfg, a):
    from github_read import history, observe
    out = summary(root, cfg)
    out.update(admission=False, network=False)
    if a.audit:
        need(not (a.github or a.branch or a.free_digest), "Use --sync for remote inspection")
        out["history"] = history(root)
        return out
    return observe(root, cfg, a.github, a.branch, a.free_digest, out)
