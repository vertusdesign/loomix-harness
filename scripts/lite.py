"""Local iteration on explicitly reviewed paths. Never issues admission or promotion evidence."""

from fnmatch import fnmatchcase
from collections import Counter
from difflib import SequenceMatcher
from hashlib import new as hasher
from pathlib import Path, PurePosixPath
import re
import secrets
import subprocess
import sys
import time

import check_inputs
import flow
import gate
from lanes import git, OID
from profiles import MARKERS, RULES, discover
import worker
import workspace as ws
from workspace import need

BASE = ws.CACHE + "lite-base.json"
LAST = ws.CACHE + "lite-run.json"
TIERS = ("lite", "standard", "full")
GUARDED = {"package.swift", "package.resolved", "makefile", "gnumakefile", "dockerfile", "androidmanifest.xml",
           "project.pbxproj", "gradlew", "podfile", "package.json", "pyproject.toml",
           "cargo.toml", "info.plist", "cmakelists.txt", "requirements.txt", "gemfile",
           "go.sum", "go.work", "go.work.sum", "package-lock.json", "npm-shrinkwrap.json",
           "pnpm-lock.yaml", "gradle.properties", "gradle-wrapper.properties", "libs.versions.toml"}
OUTPUTS = {".build", ".gradle", "build", "dist", "DerivedData"}
EDITOR_STATE = (".idea/workspace.xml", ".kotlin/sessions/*.salive",
                ".swiftpm/xcode/package.xcworkspace/xcuserdata/*.xcuserdatad/UserInterfaceState.xcuserstate")
# A project can accept a whole editor folder after review. Command line builds do not read these.
EDITOR_FOLDERS = {".idea/**", ".kotlin/**", ".swiftpm/xcode/**"}
RESOURCES = {".strings", ".stringsdict", ".xcstrings", ".po", ".txt", ".md", ".rst"}
CATALOGS = RESOURCES | {".json", ".xml", ".yaml", ".yml", ".arb", ".ftl", ".xlf", ".xliff", ".properties"}
# Keep operation names visible even when a source file separates them from their arguments.
OPERATIONS = (r"removeItem|trashItem|moveItem|copyItem|replaceItemAt|createFile|createDirectory|"
              r"setAttributes|rmtree|deleteRecursively|deleteIfExists|writeBytes|writeText|"
              r"requestAccess|CGRequestScreenCaptureAccess|CGWindowListCreateImage(?:FromArray)?|"
              r"CGDisplayCreateImage(?:ForRect)?|captureScreenshot|captureImage|startCapture|createScreenCaptureIntent|"
              r"openURL|startActivity|sendBroadcast|uploadTask|launchApplication")
CALLS = (r"(?:unlink(?:at)?|Process|ProcessBuilder|FileOutputStream|"
         r"\.\s*(?:delete|write|truncate|upload|uploadFile|uploadData|writeToFile|writeToURL)|"
         r"(?:NSWorkspace|UIApplication)\s*\.\s*shared\s*\.\s*open|"
         r"NSPasteboard\s*\.\s*general\s*\.\s*(?:clearContents|writeObjects|setString|setData|setPropertyList)|"
         r"os\s*\.\s*(?:remove|rename|replace))\s*\(")
EXECUTABLE = re.compile(r"\b(?:rm\s+-[a-z]*[rf]|drop\s+table|codesign|uses-permission)\b|"
                        r"(?:" + OPERATIONS + r")\s*\(|" + CALLS, re.I)
DANGER = re.compile(OPERATIONS + "|" + CALLS + r"|UIPasteboard|rm\s+-(?:rf|[a-z]*[rf]\b)|drop\s+table|"
                    r"SecItem|Keychain|codesign|entitlement|signingConfig|keystore|migrat|"
                    r"schemaVersion|CGRequest|AXIsProcessTrusted|uses-permission|Runtime\.getRuntime|"
                    r"NS\w+UsageDescription|ScreenCaptureKit|SCStream|SCShareableContent|SCScreenshotManager|"
                    r"CGDisplayStream|CGPreflightScreenCaptureAccess|RPScreenRecorder|MediaProjection", re.I)
SPLIT_CALL = re.compile(r"(?:%s)\b(?![ \t]*\()" % OPERATIONS, re.I)
# splitlines() can expose a closing parenthesis that is still inside a source comment.
UNCERTAIN_BREAK = re.compile(r"[\v\f\x1c-\x1e\x85\u2028\u2029]|\r(?!\n)")
# Match from the current position only. A gap makes the end of the call uncertain.
CALL_TOKEN = re.compile(
    r'''[\w\s.,:\[\]{}=&>+!@]+|[()]|-(?!-)|\?(?![()"'>])|//[^(\\]*\Z|'''
    r'''(?:(?<!\w)|(?<=\Wb))"(?:[^"\\{$]|(?<!\#)\{|\\[nrt0\\]|\\\([\w.]+(?:\(\))?\))*"(?!")|'''
    r'''\$(?=\w)|(?<!\w)'[^'"\\{()]*'(?!')|'''
    r'''(?P<single>(?<=[a-zA-Z_]\.)#(?=\w)|`(?:[^`$\\()]|\$\{\w+(?:\.\w+)*\})*`)'''
)
REVIEW = re.compile(r"URLSession|https?://|NWConnection|OkHttp|\bactor\b|DispatchQueue|"
                    r"@unchecked\s+Sendable|Task\.detached|NSLock|\bsynchronized\b", re.I)


def register(sub):
    p = sub.add_parser("lite", allow_abbrev=False, help="Preview reviewed local checks for the working tree")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--anchor", metavar="COMMIT", help="Pin the reviewed clean starting commit by full ID")
    group.add_argument("--anchor-from", metavar="CHECKOUT", type=Path,
                       help="Start a fresh worktree at the identical reviewed sibling baseline")
    group.add_argument("--advance", action="store_true", help="Move the baseline after verifying the current seal")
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
    need(type(spec) is dict and {"areas"} <= spec.keys() <= {"areas", "checks", "timeout_seconds", "ignored"}
         and type(spec["areas"]) is list and 0 < len(spec["areas"]) <= 128, error)
    names = {c["id"] for c in cfg["checks"]}
    extra = spec.get("checks", {})
    need(type(extra) is dict and not names.intersection(extra), error)
    for key, args in extra.items():
        need(re.fullmatch("[a-z0-9_-]{1,64}", key) and type(args) is list and args
             and all(type(s) is str and s.strip() and "\0" not in s for s in args)
             and not args[0].lower().endswith((".cmd", ".bat")), error)
    ignored = spec.get("ignored", [])
    need(type(ignored) is list and len(ignored) <= 64, error)
    for pattern in ignored:
        need(type(pattern) is str, error)
        if pattern in EDITOR_FOLDERS:
            continue
        path = pattern.removesuffix("/**")
        need(all(re.fullmatch(r"[\w.-]+", part) and not part.endswith(".")
                 for part in path.split("/")) and not set(path.lower().split("/")) & {
                     ".git", ".loom", ".claude", "tools", "scripts", "test", "tests", "ci", "gradle",
                     "src", "sources", "resources", "secrets", "buildsrc"}, error)
        # A subtree exemption is for a named disposable output directory only.
        leaf = path.split("/")[-1]
        if pattern != path:
            need(leaf in OUTPUTS, error)
        else:
            need(leaf == "local.properties" or re.fullmatch(r"[\w.-]*build[-_.]?number", leaf, re.I), error)
    need(len(set(ignored)) == len(ignored), error)
    limit = spec.get("timeout_seconds", 300)
    need(type(limit) is int and 1 <= limit <= 3600, error)
    for area in spec["areas"]:
        need(type(area) is dict and set(area) == {"paths", "tier", "checks"}
             and area["tier"] in TIERS and type(area["paths"]) is list and area["paths"]
             and all(type(v) is str and v.strip() and not v.startswith("/") and "\\" not in v
                     and ".." not in v.split("/") for v in area["paths"])
             and type(area["checks"]) is list and (area["checks"] or area["tier"] == "full")
             and all(isinstance(k, str) and k in names | extra.keys() for k in area["checks"]), error)


def _tree(root, index=False, commit="HEAD"):
    raw = git(root, *("ls-files", "-v", "--stage", "-z") if index else
              ("ls-tree", "-rz", commit), raw=True)
    entries = {}
    for record in raw.decode("utf8").split("\0"):
        if not record:
            continue
        if index:
            if not record.startswith("H "):  # Including skip-worktree and assume-unchanged.
                return None
            record = record[2:]
        desc, path = record.split("\t", 1)
        mode, kind, oid = desc.split()
        if index:
            kind, oid = oid, kind
        need(mode in ("100644", "100755", "120000") and kind == ("0" if index else "blob")
             and path not in entries and OID.fullmatch(oid), "Resolve conflicts or submodules before lite")
        entries[path] = [mode, oid]
    return entries


def _blob_ids(root, path, oid):
    """Compare actual bytes, including partial staging and line ending conversion."""
    file = ws.safe(root, path)
    if not file.is_file() or file.stat().st_size > 16 * 1024**2:
        return set()
    raw = file.read_bytes()
    result = set()
    variants = (raw, raw.replace(b"\r\n", b"\n")) if b"\r\n" in raw else (raw,)
    for data in variants:
        digest = hasher("sha1" if len(oid) == 40 else "sha256")
        digest.update(b"blob %d\0" % len(data))
        digest.update(data)
        result.add(digest.hexdigest())
    return result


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
    need((root / ".git").exists(), "Run lite at a Git checkout root")
    rows = git(root, "rev-parse", "--show-prefix", "--verify", "HEAD^{commit}", raw=True).decode("utf8").splitlines()
    need(len(rows) == 2 and not rows[0] and OID.fullmatch(rows[1]), "Run lite at a Git checkout root")
    return rows[1]


def anchor(root, commit, *, sibling=None, advance=False):
    need(OID.fullmatch(commit) and _identity(root) == commit, "Use the full reviewed HEAD commit for --anchor")
    files = {}
    plan, cfg = ws.plan(root, snapshot=files)
    tree = _tree(root, commit=commit)
    need("lite" in cfg and not flow.active(root) and not ws.safe(root, ws.CACHE + "relay.json").exists()
         and not git(root, "status", "--porcelain=v1", "--untracked-files=no")
         and tree == _tree(root, True) and set(tree) == set(files)
         and _identity(root) == commit, "Anchor a reviewed, clean and fully tracked checkout without a managed task")
    existing = _load(root, BASE)
    if sibling is not None:
        from relay import git_dirs
        need(not existing and sibling.is_absolute() and not str(sibling).startswith(("//", "\\\\")),
             "Use a fresh checkout and a local absolute sibling path")
        peer = sibling.resolve(strict=True)
        common, _ = git_dirs(root, observe=True)
        git_dirs(peer, expected=common)
        source = _load(peer, BASE)
        need(peer != root and _identity(peer) == commit and source.get("commit") == commit
             and source.get("checkout") == ws.checkout(peer) and source.get("engine") == ws.engine()
             and source.get("config") == ws.digest(cfg) and source.get("tree") == tree
             and source.get("files") == files and _tree(peer, True) == tree
             and ws.inventory(peer) == files and not flow.active(peer)
             and not ws.safe(peer, ws.CACHE + "relay.json").exists(),
             "Use a clean sibling pinned to this exact baseline")
    if advance:
        need(gate.evidence(root, plan, cfg, "verify")["status"] == "verified",
             "Verify the exact managed candidate first")
        need(_identity(root) == commit and ws.inventory(root) == files and _tree(root, True) == tree,
             "Checkout changed during verification")
    elif existing and existing.get("commit") != commit:
        need(existing.get("config") != ws.digest(cfg) or existing.get("engine") != ws.engine()
             or existing.get("binding") != ws.digest(ws.read(root, ws.LOCK)),
             "Keep the existing baseline during edits. Use lite --advance after managed verification")
    record = dict(checkout=ws.checkout(root), engine=ws.engine(), commit=commit, files=files, tree=tree,
                  epoch=secrets.token_hex(16), config=ws.digest(cfg), binding=ws.digest(ws.read(root, ws.LOCK)))
    _store(root, LAST, {})
    _store(root, BASE, record)
    return dict(status="anchored", base=commit, level=plan["level"], release_evidence=False)


def _protected(path):
    p = PurePosixPath(path.lower())
    # A recursive prose or translation area must not turn a program into a label.
    program = p.suffix not in CATALOGS
    return (p.name in GUARDED | RULES | MARKERS or any(part.startswith(".") for part in p.parts)
            or program and set(p.parts[:-1]) & {"docs", "locales", "l10n", "i18n"}
            or p.name.endswith((".entitlements", ".plist", ".gradle", ".gradle.kts", ".lock",
                                ".sh", ".ps1", ".cmd", ".bat", ".xcconfig", ".sql", ".pem", ".key"))
            or set(p.parts) & {"tests", "test", "scripts", "tools", "gradle", "ci", "buildsrc"}
            or "capturecontroller" in p.name
            or set(p.parts) & {"capture", "recorder"})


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


def _versions(root, base, changes, pending):
    """Read each distinct prior version once per preview. Bound the complete response first."""
    ids = {name: ([base["tree"][name][1]] if name in base["tree"] else []) + pending.get(name, [])
           for name in changes}
    unique = sorted({oid for row in ids.values() for oid in row})
    if not unique:
        return {name: [] for name in changes}
    need(all(OID.fullmatch(oid) for oid in unique), "Check the lite anchor")
    request = ("\n".join(unique) + "\n").encode("ascii")
    headers = git(root, "cat-file", "--batch-check", payload=request, raw=True).splitlines()
    sizes = []
    if len(headers) != len(unique):
        return None
    for key, header in zip(unique, headers):
        fields = header.split()
        if (len(fields) != 3 or fields[:2] != [key.encode(), b"blob"]
                or not fields[2].isdigit() or int(fields[2]) > 2 * 1024**2):
            return None
        sizes.append(int(fields[2]))
    if sum(sizes) > 32 * 1024**2:
        return None
    stream = git(root, "cat-file", "--batch", payload=request, raw=True)
    position, texts = 0, {}
    for key, header, size in zip(unique, headers, sizes):
        start = position + len(header) + 1
        end = start + size
        if stream[position:start] != header + b"\n" or stream[end:end + 1] != b"\n":
            return None
        raw = stream[start:end]
        if b"\0" in raw:
            return None
        try:
            texts[key] = raw.decode("utf-8-sig")
        except UnicodeError:
            return None
        position = end + 1
    if position != len(stream):
        return None
    return {name: [texts[oid] for oid in row] for name, row in ids.items()}


def _call_end(lines, start, offset):
    """Return the last proven line, or None when a call could continue."""
    first = lines[start][offset:]
    if "(" not in first:
        return start  # A standalone signal such as ScreenCaptureKit.
    depth = 0
    single = False
    for end in range(start, min(start + 41, len(lines))):
        line = first if end == start else lines[end]
        if len(line) > 4096:
            return None
        pos = 0
        while pos < len(line):
            token = CALL_TOKEN.match(line, pos)
            if not token:
                return None
            pos = token.end()
            if token.lastgroup == "single":
                single = True
            elif token.group() == "(":
                depth += 1
            elif token.group() == ")":
                if depth == 0:
                    return None
                depth -= 1
                if depth == 0:
                    return end if not single or start == end else None
        if single or depth == 0:
            return None
    return None


def _sensitive_change(prior, current, resource):
    """Require full review unless each sensitive operation is in an unchanged block."""
    if prior == current:
        return False
    signal = EXECUTABLE if resource else DANGER
    if len(prior) + len(current) > 6000:
        return True
    blocks = SequenceMatcher(None, prior, current).get_matching_blocks()
    for index, side in enumerate((prior, current)):
        if any("\n" in hit.group() for hit in signal.finditer("\n".join(side))):
            return True
        for start, line in enumerate(side):
            if not signal.search(line):
                continue
            # An unchanged function name cannot establish that later arguments are unchanged.
            # Parentheses before the operation, such as those in a comment, do not leave it open.
            if (len(line) > 4096 or line.rstrip().endswith("\\")
                    or re.search(r"\bdrop\s+table\b", line, re.I)
                    or (not resource and re.search(r"\brm\s+-[a-z]*[rf]\b", line, re.I))
                    or SPLIT_CALL.search(line)):
                return True
            for hit in signal.finditer(line):
                end = _call_end(side, start, hit.start())
                if end is None:
                    return True
                if end > start and (resource or not any(
                        block[index] <= start and end < block[index] + block.size for block in blocks)):
                    return True
    unchanged = sum(sum(1 for _ in signal.finditer("\n".join(prior[i:i + size])))
                    for i, _, size in blocks)
    # Also catch operations spanning the edges of the changed hunk.
    return any(sum(1 for _ in signal.finditer("\n".join(side))) != unchanged for side in (prior, current))


def _classify(root, cfg, base, files, changes, pending):
    from escalation import assess
    spec = cfg["lite"]
    before = base["files"]
    lines = 0
    reasons, checks, code = [], [], []
    ranks = [0]
    history = _versions(root, base, changes, pending)
    if history is None:
        return "full", ["large, binary or unconfirmed Git inputs"], []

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
        if path.stat().st_size > 2 * 1024**2:
            return "full", ["large or uncertain inputs"], []
        data = path.read_bytes()
        if b"\0" in data:
            return "full", ["binary input: " + name], []
        try:
            text = data.decode("utf-8-sig")
        except UnicodeError:
            return "full", ["unsupported encoding: " + name], []
        catalog = path.name.lower() == "strings.xml" and any(
            part.startswith("values") for part in name.split("/"))
        resource = suffix in RESOURCES or catalog
        if not resource:
            code.append(name)
            if len(code) > 20:
                return "full", ["large scope"], []
        versions = history[name]
        if name not in before:
            versions.insert(0, "")
        signal = EXECUTABLE if resource else DANGER
        if any(UNCERTAIN_BREAK.search(v) and signal.search(v) for v in (*versions, text)):
            return "full", ["ambiguous line break in sensitive file: " + name], []
        prior = versions[0].splitlines()
        sensitive = signal.search(versions[0])
        review = not resource and (suffix in {".xml", ".json"} or REVIEW.search(versions[0]))
        for version in versions[1:] + [text]:
            current = version.splitlines()
            if sensitive or signal.search(version):
                if _sensitive_change(prior, current, resource):
                    return "full", ["sensitive operation: " + name], []
                if not resource:
                    raise_to("standard", "sensitive file: " + name)
            if resource:
                continue
            # Measure adjacent transitions. Recounting an unchanged block against
            # the anchor at every commit inflates an otherwise small change.
            delta = Counter(current)
            delta.subtract(prior)
            edits = sum(abs(n) for n in delta.values())
            lines += edits
            if lines > 400 or (not edits and prior != current):
                raise_to("standard", "large or reordered edit")
            if review or REVIEW.search(version):
                raise_to("standard", "review signal: " + name)
            prior = current
    signals = set(assess(changed=code)["reasons"])
    if signals - {"wide-change"} or len(code) > 20:
        return "full", sorted(signals) or ["large scope"], []
    if len(code) > 6 or "wide-change" in signals:
        raise_to("standard", "wide change")
    return TIERS[max(ranks)], reasons, list(dict.fromkeys(checks))


def _hidden(root, name, spec):
    path = root / name
    if ws.link(path.lstat()):
        return True
    if PurePosixPath(name).name.casefold() == ".ds_store":
        return not path.is_file()
    # A pruned directory could itself contain a mapped path.
    for area in spec["areas"]:
        for pattern in area["paths"]:
            prefix = "/".join(pattern.split("/")[:len(name.split("/"))])
            if any(_matches(name.casefold(), pat.casefold()) for pat in (pattern, prefix)):
                return True
    if name == ".claude":
        return not path.is_dir() or any(_hidden(root, ".claude/" + p.name, spec) for p in path.iterdir())
    if name == ".claude/settings.local.json":
        return not path.is_file()
    if name == ".claude/worktrees":
        return not path.is_dir() or any(_hidden(root, name + "/" + p.name, spec) for p in path.iterdir())
    if path.parent == root / ".claude/worktrees":
        from relay import git_dirs
        common, _ = git_dirs(root, observe=True)
        return not path.is_dir() or not ws._peer(path, common)
    # IDE folders also hold build settings, executable schemes and dependency pins.
    if name.split("/")[0] in (".idea", ".kotlin", ".swiftpm"):
        if name + "/**" in spec.get("ignored", []):
            return not path.is_dir()
        if path.is_file():
            return not any(_matches(name, pattern) for pattern in EDITOR_STATE)
        # Xcode tools also leave empty folders, which hold no settings.
        return not path.is_dir() or any(_hidden(root, name + "/" + child.name, spec) for child in path.iterdir())
    if name in OUTPUTS:
        return not path.is_dir()
    for pattern in spec.get("ignored", []):
        if pattern == name + "/**":
            return not path.is_dir()
        if pattern == name:
            return not path.is_file()
    return True


def _history(root, base, head, tree):
    """Validate the parent chain, then replay all raw changes in a single batch."""
    anchor = base["commit"]
    if head == anchor:
        return {} if tree == base["tree"] else None
    rows = git(root, "rev-list", "--parents", "--max-count=33", anchor + ".." + head).splitlines()
    if not rows or len(rows) > 32:
        return None
    rows.reverse()
    commits, previous = [], anchor
    for row in rows:
        parts = row.split()
        if len(parts) != 2 or parts[1] != previous or not OID.fullmatch(parts[0]):
            return None
        previous = parts[0]
        commits.append(previous)
    if previous != head:
        return None
    # One NUL-terminated header for every edge, including empty commits. A filename
    # is always consumed with its descriptor, even if it looks like a commit ID.
    raw = git(root, "diff-tree", "--stdin", "--always", "-r", "--raw", "-z", "--no-abbrev",
              "--no-ext-diff", "--no-textconv", "--no-renames", "--no-color", "--ignore-submodules=none",
              payload=("\n".join(rows) + "\n").encode("ascii"), raw=True)
    fields = raw.decode("utf8").split("\0")
    if fields.pop() or len(fields) > len(commits) + 2 * 512:
        return None
    expected, headers, pending = base["tree"].copy(), [], {}
    stream = iter(fields)
    for record in stream:
        if OID.fullmatch(record):
            headers.append(record)
            continue
        desc, name = record.split(), next(stream, None)
        if not headers or len(desc) != 5 or name not in tree:
            return None
        old, mode, before, oid, status = desc
        if (mode not in ("100644", "100755") or not OID.fullmatch(oid) or status not in ("A", "M")
                or (status == "A" and (name in expected or mode != "100644" or old != ":000000"
                                       or before != "0" * len(oid)))
                or (status == "M" and (old != ":" + mode or expected.get(name) != [mode, before]))):
            return None
        expected[name] = [mode, oid]
        pending.setdefault(name, []).append(oid)
    return pending if headers == commits and expected == tree else None


def preview(root, cfg, risks=(), level=None, files=None, exclusions=None, *, current=None):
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
    if base["checkout"] != ws.checkout(root) or base["config"] != ws.digest(cfg):
        return full("checkout, engine or project policy changed")
    head = _identity(root)
    if files is None:
        exclusions = set()
        files = ws.inventory(root, exclusions=exclusions)
    if exclusions is None or any(_hidden(root, n, cfg["lite"]) for n in exclusions):
        return full("ignored inputs overlap mapped areas or check infrastructure")
    if current is None:
        current = ws.view(ws.project_names(files))
    if base["engine"] != current["engine"]:
        return full("checkout, engine or project policy changed")
    lock = ws.read(root, ws.LOCK)
    if not compatible(lock, current) or not ws.has_notice(ws.safe(root, ws.binding(root)).read_bytes()):
        return full("binding or discovery changed")
    profiles, floor, _ = ws.policy(current["discovery"], cfg, level)
    if (floor in ("critical", "release") or cfg["floor"] == "strict" or cfg["models"]
            or set(profiles) & {"native", "backend", "persistence", "data", "stateful", "automation"}
            or cfg.get("engineering")):
        return full("project has stronger mandatory controls")
    prior = base["files"]
    changed = sorted(n for n in prior.keys() | files.keys() if prior.get(n) != files.get(n))
    if set(current["discovery"]["hints"]) & {"sqlite", "telegram"}:
        return full("change has stronger mandatory controls")
    tree, index = _tree(root, commit=head), _tree(root, True)
    if len(changed) > 512 or index is None:
        return full("large change or hidden index flags")
    if (set(tree) - files.keys() or set(index) - files.keys() or prior.keys() - index.keys()
            or prior.keys() - tree.keys() or tree.keys() - index.keys()):
        return full("deleted or hidden tracked input")
    if index.keys() - tree.keys() and git(root, "diff", "--ita-invisible-in-index", "--name-only",
                                          "--no-renames", "--no-ext-diff", "--no-textconv",
                                          "--diff-filter=A", "-z", "--", raw=True):
        return full("intent-to-add index entry")
    pending = _history(root, base, head, tree)
    if pending is None:
        return full("hidden or deleted committed input, mode change or complex history")
    for name in index:
        if ((name in prior and index[name][0] != base["tree"][name][0])
                or (name not in prior and index[name][0] != "100644")):
            return full("file type or executable bit changed")
        mode, oid = index[name]
        staged = index[name] != tree.get(name)
        if staged:
            pending.setdefault(name, []).append(oid)
        # Drop only the final duplicate of the working file. A previous matching
        # blob followed by a different one is a real transition, including a revert.
        if name in pending:
            if mode != "120000" and oid in _blob_ids(root, name, oid):
                pending[name].pop()
                if not pending[name]:
                    del pending[name]
            elif staged and name not in changed:
                return full("partial staging or index mismatch")
        if name in tree and index[name][0] != tree[name][0]:
            return full("staged mode change")
    # A reverted edit leaves the files as they were, but its committed version is still inspected.
    changed = sorted(set(changed) | pending.keys())
    if len(changed) > 512:
        return full("large or uncertain inputs")
    if set(discover(changed)["hints"]) & {"browser", "sqlite", "telegram"}:
        return full("change has stronger mandatory controls")
    if not changed:
        return dict(tier="clean", status="clean", checks=[], reasons=[], release_evidence=False,
                    next="Preview again after editing")
    tier, reasons, checks = _classify(root, cfg, base, files, changed, pending)
    if tier == "full":
        return full(reasons[0])
    try:
        check_inputs.discovery(root, cfg, files, exclusions, selected=checks)
    except ValueError as error:
        return full(str(error))
    # Bind the inspected bytes, not the commit. Committing the same files keeps their result.
    token = ws.digest([base, pending, files, cfg, check_inputs.fingerprint(root, cfg, checks)])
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
    args[0] = check_inputs.launcher(root, args[0])
    worker.run(args, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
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
                except worker.Pending:
                    row.update(status="pending", failed=key)
                    _store(root, LAST, row)
                    raise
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
    worker.ensure_clear(root)
    cfg = ws.config(root)
    need("lite" in cfg, "Review references/lite.md and configure lite in .loom/project.json first")
    need(not a.finding or a.approve, "Use --finding only with --approve RUN")
    if a.anchor_from is not None or a.advance:
        return anchor(root, _identity(root), sibling=a.anchor_from, advance=a.advance)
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
