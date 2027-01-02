"""Local iteration on explicitly reviewed paths. Never issues admission or promotion evidence."""

from collections import Counter
import contextlib
from difflib import SequenceMatcher
from fnmatch import fnmatchcase
from functools import lru_cache
from hashlib import new as hasher
from pathlib import Path, PurePosixPath
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time

import check_inputs
import flow
import gate
import lanes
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
# Disposable or personal folders that a project can accept by exact path after review.
LOCAL_FOLDERS = OUTPUTS | {"node_modules", ".venv", "venv", "Pods", "target", "coverage", "out", "xcuserdata",
                           ".vscode", ".cursor", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
EDITOR_STATE = (".idea/workspace.xml", ".kotlin/sessions/*.salive",
                ".swiftpm/xcode/package.xcworkspace/xcuserdata/*.xcuserdatad/UserInterfaceState.xcuserstate")
# Window layout, scheme order and breakpoints of one person. Personal schemes stay visible.
XCODE_STATE = {"UserInterfaceState.xcuserstate", "xcschememanagement.plist", "Breakpoints_v2.xcbkptlist",
               "Expressions.xcexplist"}
# A project can accept a whole editor folder after review. Command line builds do not read these.
EDITOR_FOLDERS = {".idea/**", ".kotlin/**", ".swiftpm/xcode/**"}
RESOURCES = {".strings", ".stringsdict", ".xcstrings", ".po", ".txt", ".md", ".rst"}
CATALOGS = RESOURCES | {".json", ".xml", ".yaml", ".yml", ".arb", ".ftl", ".xlf", ".xliff", ".properties"}
# Keep operation names visible even when a source file separates them from their arguments.
OPERATIONS = (r"removeItem|trashItem|moveItem|copyItem|replaceItemAt|createFile|createDirectory|"
              r"setAttributes|rmtree|deleteRecursively|deleteIfExists|writeBytes|writeText|writeToFile|writeToURL|"
              r"requestAccess|CGRequestScreenCaptureAccess|CGWindowListCreateImage(?:FromArray)?|"
              r"CGDisplayCreateImage(?:ForRect)?|captureScreenshot|captureImage|startCapture|createScreenCapture(?:Intent)?|"
              r"(?<!on)openURL|startActivity|sendBroadcast|uploadTask|launchApplication|clearContents|writeObjects|openFileOutput")
# The same functions passed by name, as in addCleanup(os.remove, path).
FUNCTIONS = (r"\bos\s*\.\s*(?:remove|unlink|rmdir|removedirs|rename|replace|system)\b|"
             r"\b(?:File|Files|Path)\s*::\s*delete\w*|\b(?:fs|fsp|promises)\s*\.\s*(?:unlink|rm|rmdir)(?:Sync)?\b")
# One character, comment, text or group inside a call.
ARGUMENT = r"""(?:[^()"'/#]|/(?!/)|#(?!\s)|(?://|#\s)[^\n]*|"[^"\n]*"|'[^'\n]*'|\((?:[^()]|\([^()]*\)){0,200}\))"""
# Generic names count only together with their owner, so that .system(size: 12) stays a font.
CALLS = (r"(?:(?:unlink(?:at)?|(?-i:(?<![a-z])Process)|ProcessBuilder|FileOutputStream|"
         r"(?:\.|->)\s*(?:delete|write|truncate|upload|uploadFile|uploadData)|"
         r"(?:NSWorkspace|UIApplication)\s*\.\s*shared\s*\.\s*(?:open|recycle)|"
         r"NSPasteboard\s*\.\s*general\s*\.\s*(?:clearContents|writeObjects|setString|setData|setPropertyList)|"
         r"\bos\s*\.\s*(?:remove|removedirs|rename|renames|replace|rmdir|chmod|symlink|system|popen|exec\w+|spawn\w+)|"
         r"shutil\s*\.\s*(?:move|copy\w*)|Path\s*\([^()\n]*\)\s*\.\s*(?:rename|replace|rmdir)|"
         r"Files\s*\.\s*(?:move|copy|writeString|newOutputStream|newBufferedWriter)|"
         r"(?:unlink|rmdir|rm|cp|writeFile|appendFile|copyFile|rename|truncate|symlink|exec|execFile|spawn)Sync|"
         r"\b(?:fs|fsp|promises)\s*\.\s*(?:rm|rmdir|rename|cp)|child_process\s*\.\s*\w+|"
         r"writeFile|appendFile|copyFile|createWriteStream|write_(?:text|bytes)|appendText|appendBytes|"
         r"(?:Write|Append)All(?:Text|Bytes|Lines)(?:Async)?|renameTo|outputStream|"
         r"FileUtils\s*\.\s*(?:rm\w*|mv|cp\w*)|rimraf|send2trash|openApplication|posix_spawnp?|NSAppleScript|"
         r"createSymbolicLink|removePersistentDomain|addGlobalMonitorForEvents|"
         r"CGEvent(?:\s*\.\s*tapCreate|TapCreate)|setPrimaryClip|(?-i:\bProcess)\s*\.\s*(?:run|start|launchedProcess)|"
         r"(?-i:\bFile)\s*\.\s*(?:Move|Copy|Replace|Create|CreateText|OpenWrite|AppendText|rename|write|symlink|chmod)|"
         r"pyperclip\s*\.\s*copy|Clipboard\s*\.\s*Set\w+|ImageGrab\s*\.\s*grab|"
         r"StreamWriter|FileWriter|PrintWriter|RandomAccessFile|copyTo|copyRecursively)\s*\(|"
         r"(?<![\w.$-])(?:rm|system|chmod)\(|"
         r"\bf?open\s*\((?=(?:" + ARGUMENT + r"{0,400}?,)?(?:\s|(?://|#\s)[^\n]*){0,99}(?:mode\s{0,9}=\s{0,9})?"
         r"[\"'][rbt]*[wax+][rwaxbt+]*[\"']\s{0,99}[,)])|"
         r"(?:setString|setData|setPropertyList)\s*\((?=[^;{}]{0,400}\bforType\b))")
COMMANDS = r"\b(?:rm\s+-[a-z]*[rf]|drop\s+table|codesign|uses-permission)\b"
EXECUTABLE = re.compile(COMMANDS + r"|(?:" + OPERATIONS + r")\s*\(|" + CALLS, re.I)
DANGER = re.compile(OPERATIONS + "|" + CALLS + "|" + FUNCTIONS + r"|UIPasteboard|NSPasteboard|NSTask\b|"
                    r"FileUtils\s*\.\s*(?:rm|mv|cp|remove|move|copy)\w*|executableURL|launchPath|"
                    r"\b(?:process|task)\w*\s*\.\s*arguments\s*=(?!=)|\.arguments\s*=\s*@?\[|rm\s+-(?:rf|[a-z]*[rf]\b)|drop\s+table|"
                    r"NSWorkspace\s*\.\s*shared\b(?!\s*\.)|NSWorkspace\s+sharedWorkspace\s*\]\s*(?:open|recycle)|"
                    r"for(?:Writing(?:AtPath|To)|Updating(?:AtPath)?)\b|"
                    r"SecItem|Keychain|codesign|entitlement|signingConfig|keystore|migrat|"
                    r"schemaVersion|CGRequest|AXIsProcessTrusted|uses-permission|Runtime\.getRuntime|"
                    r"NS\w+UsageDescription|ScreenCaptureKit|SCStream|SCShareableContent|SCScreenshotManager|"
                    r"CGDisplayStream|CGPreflightScreenCaptureAccess|RPScreenRecorder|MediaProjection|"
                    r"AVCaptureScreenInput|SMAppService|SMLoginItemSetEnabled|NSUserUnixTask|dlopen|deleteDatabase|"
                    # Permission requests, payments and keys in the source text. Players and labels use similar words.
                    r"requestAuthorization|request(?:Always|WhenInUse)Authorization|get(?:User|Display)Media\s*\(|"
                    r"navigator\s*\.\s*geolocation|geolocation\s*[?!]*\.\s*(?:getCurrentPosition|watchPosition)|"
                    r"(?-i:\b(?:SK|PK)Payment(?!Button)|\bPaymentRequest\s*\(|confirm\w*Payment\s*\()|(?:\.|->)\s*purchase\s*\(|"
                    r"PRIVATE KEY-----|(?-i:\b(?:sk|rk)_live_\w{8}|\bsk-(?:proj|ant)-[\w-]{16}|\bgh[opsur]_\w{20}|\bgithub_pat_\w{20}|"
                    r"\bglpat-[\w-]{16}|\bxox[abeprs]-[\w-]{10}|\bAIza[\w-]{30}|\bA(?:KIA|SIA)[0-9A-Z]{16}\b)", re.I)
NAMED = re.compile(r"(?:%s|%s)\Z" % (OPERATIONS, FUNCTIONS), re.I)
# splitlines() can expose a closing parenthesis that is still inside a source comment.
UNCERTAIN_BREAK = re.compile(r"[\v\f\x1c-\x1e\x85\u2028\u2029]|\r(?!\n)")
# Match from the current position only. A gap makes the end of the call uncertain.
CALL_TOKEN = re.compile(
    r'''[\w\s.,:;\[\]{}=&>+!@|]+|[()]|\*(?!/)|-(?!-)|\?(?![()"'>])|//[^(\\]*\Z|(?<=["'] )%(?= ?[\w(])|'''
    r'''(?<=[\w)\]"'] )(?<!return )(?<!typeof )(?<!case )/(?= )|'''
    r'''(?:(?<!\w)|(?<=\Wb))"(?:[^"\\{$]|(?<!\#)\{|\\[nrt0\\]|\\\([\w.]+(?:\(\))?\))*"(?!")|'''
    r'''\$(?=\w)|(?:(?<!\w)|(?<=\Wb))'(?:[^'"\\{()]|\\[nrt0\\])*'(?!')|'''
    r'''(?P<single>(?<=[a-zA-Z_]\.)#(?=\w)|`(?:[^`$\\()]|\$\{\w+(?:\.\w+)*\})*`)'''
)
# A whole line of prose. Interpolation in a longer literal must not hide a call.
COMMENT = re.compile(r"\s*(?://|#(?=\s|\Z)(?!\s*(?:define|if|el|include|import|pragma|undef)\b))(?!.*(?:\$\{|\\\(|\{\w))")
DIRECTIVE = re.compile(r"\s*#\s*(?:import|include|pragma|if|el|endif)")
IMPORT = re.compile(r"\s*(?:from\s+[\w.]+\s+)?import\s")
CHAIN = re.compile(r"\s*(?:[?!]*\.|&\.|->|::)\s*\w+(?:\s*\.\s*\w+)*")
DANGLING = re.compile(r"\s*[?!]*(?:\.|->|::)\s*(?://.*)?\Z")
# A line that starts by handling each value, or the value, of the expression above.
EACH = re.compile(r"(\s*[)\]}]*)[?!&]*(?:\.|->|::)\s*(?:for_?each\w*|each\w*|on_?each\w*|\w*map\w*|filter\w*|reduce|"
                  r"let|also|apply|run|use|then|tap|takeIf)\b", re.I)
PARAMETERS = re.compile(r"\s*\{\s*(?:\[[^\]]*\]\s*)?\(?[\w$, :]*\)?\s*(?:\bin\b|->)")
ASSIGN = re.compile(r"\s*(?:[-+*/%|&^?:]{1,2}|<<|>>)?=(?![=>])")
# keychain["token"] = value, var version: Int = value and a += value.
VALUE = re.compile(r"[\w.!?]*(?:\[[^\[\]]*\][\w.!?]*)*\s*(?::(?!:)(?:[^={}]|=>)*?)?(?:[-+*/%|&^?:]{1,2}|<<|>>)?"
                   r"(?<![=!<>])=(?![=>])|\w*\s+by\b")
LABEL = re.compile(r"\w*[\"'`]?\s*:(?![:=])")
DECLARED = re.compile(r"\b(?:class|struct|enum|extension|protocol|interface|object|actor|trait|namespace|module)\s+[\w.]*\Z")
# The block after these words holds separate statements.
STATEMENT = re.compile(r"\s*(?:\}\s*)?(?:if|elif|else|guard|while|for|foreach|switch|match|when|with|async\s+with|"
                       r"async\s+for|case|default|catch|except)\b|"
                       r"\s*(?:[\w@]+(?:\([^()]*\))?\s+)*(?:func|fun|def|function|init|class|struct|enum|extension|protocol|"
                       r"interface)\b")
# An operator at the end of a line or at the start of the next one continues a value.
MORE = re.compile(r"(?:[-=+?:|*/%&^<\\]|=>|->|\b(?:and|or|not|in|if|else|as|is|await|try|return))\s*\Z")
JOIN = re.compile(r"\s*(?:[?:+=]|&&|\|\||\.(?!\.)|[-*/|%&^](?=\s)|(?:as|and|or|else)\b)")
TEXT = re.compile(r'"""|\'\'\'|`')
NOTE = re.compile(r"[!?]*(?:[\s!?]|/\*(?:[^*]|\*(?!/))*\*/)*(?://.*|#(?:\s.*)?)?\Z")
DELIMITER = re.compile(r'"""|\'\'\'|"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|//[^\n]*|/\*|\*/|'
                       r"^[ \t]*#[ \t]*(?:if|el|endif)[^\n]*", re.M)
SPAN = 40
# Every commit since the baseline is inspected. More of them need a new baseline.
HISTORY = 256
# Switching between open branches keeps this many finished results.
RESULTS = 8
# en.json, messages.pt-BR.json and en/common.json hold text. Other JSON in such a folder can configure a tool.
LOCALE = re.compile(r"(?:.*\.)?[a-z]{2}(?:[-_](?:[a-z]{4}|[a-z]{2}|\d{3}))*\Z", re.I)
# Raster images hold no code. A build only copies or scales them.
PICTURES = {".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".gif": b"GIF8",
            ".webp": b"RIFF", ".ico": b"\0\0\1\0", ".icns": b"icns"}
TEST_FOLDERS = {"tests", "test"}
TEST_FILE = re.compile(r"(?:(?:.*[_.-])?(?:test|spec)s?(?:[_.-].*)?|\w*(?:Tests?|Spec))\."
                       r"(?:py[ix]?|swift|kts?|java|[cm]?[jt]sx?|vue|svelte|snap|go|rs|rb|cs|fs|dart|mm?|cc?|cpp|cxx|php|scala|exs?|lua)\Z")
TEST_SETUP = re.compile(r"config|setup|conftest|global", re.I)
REVIEW = re.compile(r"URLSession|https?://|NWConnection|OkHttp|\bactor\b|DispatchQueue|"
                    r"@unchecked\s+Sendable|Task\.detached|NSLock|\bsynchronized\b|"
                    r"\bsubprocess\b|(?<![\w.])(?:spawn|fetch)\(|\baxios\b|\brequests\s*\.\s*(?:post|put|patch|delete)|"
                    r"AVCaptureSession|onOpenURL|XMLHttpRequest|WebSocket|(?-i:\bEventSource\b)|sendBeacon|NWListener|CFSocket|"
                    r"\burllib\b(?!\s*\.\s*parse\b)|\bhttpx\b|\baiohttp\b|\bhttp\.client\b|\bsmtplib\b|\bsocket\s*\.\s*(?:socket|create_\w+|connect|bind|listen|send\w*|recv\w*|emit|write)\s*\(|\bgetpass\b|"
                    r"Storage\s*\.\s*clear\s*\(|removeObject\s*\(\s*forKey|(?<![\w.])eval\s*\(|(?-i:\bnew\s+Function\s*\()", re.I)


def register(sub):
    p = sub.add_parser("lite", allow_abbrev=False, help="Preview reviewed local checks for the working tree")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--anchor", metavar="COMMIT", help="Pin the reviewed clean starting commit by full ID")
    group.add_argument("--anchor-from", metavar="CHECKOUT", type=Path,
                       help="Start a fresh worktree at the identical reviewed sibling baseline")
    group.add_argument("--advance", action="store_true", help="Move the baseline after verifying the current seal")
    group.add_argument("--run", action="store_true")
    p.add_argument("--show-output", action="store_true",
                   help="With --run print the end of a failed lite.checks command. It can contain private data. "
                        "Other failed checks name the command that shows their output")
    group.add_argument("--approve", metavar="RUN", help="Record a separate session's local STANDARD review")
    group.add_argument("--gate", action="store_true")
    p.add_argument("--trust", help="Reviewed local fingerprint from the preview")
    p.add_argument("--finding", help="Review evidence and counterexample for --approve")
    p.add_argument("--risk", action="append", choices=sorted(flow.RISKS))
    p.add_argument("--level", choices=ws.LEVELS)


def validate(cfg):
    spec = cfg["lite"]

    def check(ok, text):
        need(ok, "Check .loom/project.json. lite" + text + ". See references/lite.md")

    check(type(spec) is dict and {"areas"} <= spec.keys() <= {"areas", "checks", "timeout_seconds", "ignored"},
          " needs areas. Optional are checks, timeout_seconds and ignored")
    check(type(spec["areas"]) is list and 0 < len(spec["areas"]) <= 128, ".areas is a list of 1 to 128 entries")
    names = {c["id"] for c in cfg["checks"]}
    extra = spec.get("checks", {})
    check(type(extra) is dict, '.checks is an object such as {"unit": ["swift", "test"]}')
    both = sorted(names.intersection(extra))
    check(not both, ".checks repeats names of the project's own checks: " + ", ".join(both[:3]))
    for key, args in extra.items():
        check(re.fullmatch("[a-z0-9_-]{1,64}", key), ".checks allows names with lower-case letters, digits, _ and -, unlike " + key[:64])
        check(type(args) is list and args and all(type(s) is str and s.strip() and "\0" not in s for s in args),
              ".checks.%s is a list of nonempty texts, one for each argument" % key)
        check(not args[0].lower().endswith((".cmd", ".bat")), ".checks.%s cannot start a .cmd or .bat file directly" % key)
    ignored = spec.get("ignored", [])
    check(type(ignored) is list and len(ignored) <= 64 and all(type(pattern) is str for pattern in ignored),
          ".ignored is a list of at most 64 patterns")
    for pattern in ignored:
        if pattern in EDITOR_FOLDERS:
            continue
        path = pattern.removesuffix("/**")
        leaf = path.split("/")[-1]
        # Bytecode lies next to its sources. _ignored accepts nothing else in such a folder.
        compiled = pattern != path and leaf == "__pycache__"
        private = {".git", ".loom", ".claude", "secrets"}
        # A subtree exemption is for a named disposable or personal directory only.
        check(all(re.fullmatch(r"[\w.-]+(?: [\w.-]+)*", part) and not part.endswith(".")
                  for part in path.split("/")) and not set(path.lower().split("/")) & (private if compiled else private | {
                      "tools", "scripts", "test", "tests", "ci", "gradle",
                      "src", "sources", "resources", "buildsrc"})
              and (compiled or leaf in LOCAL_FOLDERS if pattern != path else
                   leaf == "local.properties" or re.fullmatch(r"[\w.-]*build[-_.]?number", leaf, re.I)),
              ".ignored cannot leave out " + pattern[:100])
    check(len(set(ignored)) == len(ignored), ".ignored lists a pattern twice")
    limit = spec.get("timeout_seconds", 300)
    check(type(limit) is int and 1 <= limit <= 3600, ".timeout_seconds is a whole number from 1 to 3600")
    for number, area in enumerate(spec["areas"], 1):
        place = ".areas entry %d " % number
        check(type(area) is dict and set(area) == {"paths", "tier", "checks"},
              place + "needs exactly paths, tier and checks")
        check(area["tier"] in TIERS, place + "has an unknown tier. Use " + ", ".join(TIERS))
        check(type(area["paths"]) is list and area["paths"]
              and all(type(v) is str and v.strip() and not v.startswith("/") and "\\" not in v
                      and ".." not in v.split("/") for v in area["paths"]),
              place + "needs paths from the project root with / as separator")
        check(type(area["checks"]) is list and all(type(k) is str for k in area["checks"])
              and (area["checks"] or area["tier"] == "full"), place + "needs the names of its checks. Only full works without")
        unknown = [k for k in area["checks"] if k not in names | extra.keys()]
        check(not unknown, place + "names a check that does not exist: " + ", ".join(unknown[:3]))


class Conflict(ws.Named):
    """A merge that nobody has finished. A route still names its guides."""


def _tree(root, index=False, commit="HEAD"):
    raw = git(root, *("ls-files", "-v", "--stage", "-z") if index else
              ("ls-tree", "-rz", commit), raw=True)
    entries = {}
    for record in raw.decode("utf8").split("\0"):
        if not record:
            continue
        if index:
            if record.startswith("M "):
                raise Conflict("Finish the merge first. Git still lists a conflict in " + record.partition("\t")[2])
            if not record.startswith("H "):  # Including skip-worktree and assume-unchanged.
                return None
            record = record[2:]
        desc, path = record.split("\t", 1)
        path = ws.portable(path)
        mode, kind, oid = desc.split()
        if index:
            kind, oid = oid, kind
        need(mode in ("100644", "100755", "120000") and kind == ("0" if index else "blob")
             and OID.fullmatch(oid), "Resolve conflicts or submodules before lite")
        if path in entries:  # Two spellings of one accented name open the same file on a Mac.
            return None
        entries[path] = [mode, oid]
    return entries


def _blob_ids(root, path, oid, convert=True):
    """Compare actual bytes, including partial staging and line ending conversion."""
    file = ws.safe(root, path)
    if not file.is_file() or file.stat().st_size > 16 * 1024**2:
        return set()
    raw = file.read_bytes()
    result = set()
    variants = (raw, raw.replace(b"\r\n", b"\n")) if convert and b"\r\n" in raw else (raw,)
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


def _integrated(root, cfg, commit):
    """Name the fetched main branches if all of them already contain this commit."""
    refs = lanes.mainline(root, cfg)
    return refs if all(lanes.contains(root, ref, commit) for ref in refs) else []


def anchor(root, commit, *, sibling=None, advance=False):
    need(OID.fullmatch(commit) and _identity(root) == commit, "Use the full reviewed HEAD commit for --anchor")
    files = {}
    plan, cfg = ws.plan(root, snapshot=files)
    tree = _tree(root, commit=commit)
    message = "Anchor a reviewed, clean and fully tracked checkout without a managed task"
    need(not flow.active(root), message + ". Finish or archive the active task first")
    need(tree is not None, "Git tracks two spellings of one accented file name. Keep one of them")
    need("lite" in cfg and not ws.safe(root, ws.CACHE + "relay.json").exists(), message)
    odd = sorted(set(tree) ^ set(files))
    need(not odd, message + ". Check " + ", ".join(odd[:3]))
    edited = git(root, "status", "--porcelain=v1", "--untracked-files=no", "-z", raw=True).decode("utf8").split("\0")
    need(edited == [""], message + ". Commit or restore " + ", ".join(row[3:] for row in edited if row[2:3] == " ")[:300])
    need(tree == _tree(root, True) and _identity(root) == commit, message)
    existing, shown = _load(root, BASE), []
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
    binding = ws.digest(ws.read(root, ws.LOCK))
    same = (existing.get("config"), existing.get("engine"), existing.get("binding")) == (ws.digest(cfg), ws.engine(), binding)
    reviewed, names = False, []
    if advance:
        item = preview(root, cfg) if same else {}
        reviewed = item.get("tier") == "standard" and _approved(_result(root, item), item)
        if not reviewed:
            accepted = flow.accepted(root, files, cfg, plan)
            proof = {} if accepted else gate.evidence(root, plan, cfg, "verify")
            need(accepted or proof["status"] == "verified", "Verify the exact managed candidate first")
            reviewed = accepted or bool(proof.get("review"))
            names = _unjudged(root, existing.get("tree", {})) if accepted else []
            need(reviewed or item.get("tier") not in ("standard", "full"),
                 "Another person has to review this change before it becomes the baseline. " + "".join(item.get("reasons", [])[:1])
                 + ". Run qualify, then review in their session, and seal")
        need(_identity(root) == commit and ws.inventory(root) == files and _tree(root, True) == tree,
             "Checkout changed during verification")
    elif existing and existing.get("commit") != commit:
        shown = _integrated(root, cfg, commit)
        main = [ref[len("refs/remotes/"):] for ref in lanes.mainline(root, cfg)]
        need(not same or shown,
             "Keep the existing baseline during edits. Use lite --advance after a separate STANDARD review or managed "
             "verification, or anchor a commit that is already part of the fetched main branch. "
             + ("Integrate it into %s and run git fetch first" % " and ".join(main) if main
                else lanes.unknown_main(root, cfg) if git(root, "remote") else "This repository has no remote"))
    record = dict(checkout=ws.checkout(root), engine=ws.engine(), commit=commit, files=files, tree=tree,
                  epoch=secrets.token_hex(16), config=ws.digest(cfg), binding=binding)
    _store(root, LAST, {})
    _store(root, BASE, record)
    result = dict(status="anchored", base=commit, level=plan["level"], release_evidence=False)
    if shown:
        result["integrated"] = [ref[len("refs/remotes/"):] for ref in shown]
    elif existing and not same and not reviewed:
        # Changed settings or an update need a new baseline. It must not hide what came along with them.
        names = _differ(existing.get("tree", {}), tree)
    if names:
        result.update(unreviewed=names[:20], unreviewed_count=len(names),
                      next="These files changed since the previous baseline, and no review of them is recorded here. "
                           "Later previews no longer show them. Have them reviewed if nobody did")
    limit = preview(root, cfg)
    if limit["tier"] == "full":
        result["limit"] = limit["reasons"][0]  # Otherwise the next edit would be the first to tell.
    return result


def _differ(was, now):
    """Names that changed between two commits, without the files that Loomix writes itself."""
    return sorted(n for n in was.keys() | now.keys()
                  if was.get(n) != now.get(n) and n not in (ws.CONFIG, ws.LOCK, flow.TASK, flow.INCOMING))


def _unjudged(root, was):
    """Files that the accepted task found changed already. Its reviewers saw only what came after its first E1."""
    start, names = flow.left_out(root)
    names = {n for n in names if n != ws.CONFIG}
    if start:
        try:
            names.update(_differ(was, _tree(root, commit=start) or {}))
        except ValueError:  # A rebase can leave the starting commit behind until Git deletes it.
            names.update(_differ(was, _tree(root) or {}))
    return sorted(names)


def _locale(folders, stem):
    """Does this path name a language below a folder of translations?"""
    place = max((i for i, part in enumerate(folders) if part in ("i18n", "locales")), default=None)
    return place is not None and any(LOCALE.match(part) for part in (*folders[place + 1:], stem))


def _protected(path, tests=False):
    p = PurePosixPath(path.lower())
    # A recursive prose or translation area must not turn a program into a label.
    program = p.suffix not in CATALOGS
    return (p.name in GUARDED | RULES | MARKERS or any(part.startswith(".") for part in p.parts)
            or program and set(p.parts[:-1]) & {"docs", "locales", "l10n", "i18n"}
            or p.name.endswith((".entitlements", ".plist", ".gradle", ".gradle.kts", ".lock",
                                ".sh", ".ps1", ".cmd", ".bat", ".xcconfig", ".sql", ".pem", ".key"))
            or not tests and set(p.parts) & TEST_FOLDERS
            or set(p.parts) & {"scripts", "tools", "gradle", "ci", "buildsrc"}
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


def _mapped_test(name, areas):
    """Is this a test file in a folder that the project mapped by its own name, not only through a wider path?"""
    return _test_file(name) and not TEST_SETUP.search(PurePosixPath(name).name) and any(
        _matches(name, pattern) and set(pattern.lower().split("/")[:-1]) & TEST_FOLDERS
        for area in areas for pattern in area["paths"])


def _test_file(name):
    return bool(TEST_FILE.match(PurePosixPath(name).name))


def _picture(suffix, data):
    return (type(data) is bytes and suffix in PICTURES and data.startswith(PICTURES[suffix])
            and (suffix != ".webp" or data[8:12] == b"WEBP"))


def _versions(root, base, changes, pending):
    """Read each distinct prior version once per preview. Bound the complete response first.

    A deleted version is an empty text. Keep pictures as bytes, including empty files.
    """
    ids = {name: ([base["tree"][name][1]] if name in base["tree"] else []) + pending.get(name, [])
           for name in changes}
    unique = sorted({oid for row in ids.values() for oid in row if oid})
    if not unique:
        return ids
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
    pictures = {oid for name, row in ids.items() if PurePosixPath(name).suffix.lower() in PICTURES for oid in row}
    stream = git(root, "cat-file", "--batch", payload=request, raw=True)
    position, texts, images = 0, {"": ""}, {"": ""}
    for key, header, size in zip(unique, headers, sizes):
        start = position + len(header) + 1
        end = start + size
        if stream[position:start] != header + b"\n" or stream[end:end + 1] != b"\n":
            return None
        raw = stream[start:end]
        try:
            if key in pictures:
                images[key] = raw
            texts[key] = raw if b"\0" in raw else raw.decode("utf-8-sig")
        except UnicodeError:
            texts[key] = raw
        position = end + 1
    if position != len(stream):
        return None
    return {name: [(images if PurePosixPath(name).suffix.lower() in PICTURES else texts)[oid] for oid in row]
            for name, row in ids.items()}


class Unclear(Exception):
    """The bounds of an expression cannot be proven."""


def _scan(lines, start, offset):
    """Return the position after a proven closing bracket, or None when the expression could continue."""
    single, every, depth = False, lines[start][offset] != "(", 0
    for end in range(start, min(start + SPAN + 1, len(lines))):
        line = lines[end]
        if len(line) > 4096:
            return None
        pos = offset if end == start else 0
        while pos < len(line):
            token = CALL_TOKEN.match(line, pos)
            if not token:
                return None
            text = token.group()
            if token.lastgroup == "single":
                single = True
            elif text in "()" or every and text[0] not in "\"'/":
                # Messages and values also need their other brackets. A call needs parentheses only.
                for index, char in enumerate(text):
                    if char in ("([{" if every else "("):
                        depth += 1
                    elif char in (")]}" if every else ")"):
                        depth -= 1
                    else:
                        continue
                    if depth == 0:
                        return (end, pos + index + 1) if not single or start == end else None
            pos = token.end()
        if single:
            return None
    return None


@lru_cache(maxsize=8192)
def _brackets(line):
    """List brackets outside literals and where the code ends. None means that a literal is unclear."""
    found, pos = [], 0
    while pos < len(line):
        token = CALL_TOKEN.match(line, pos)
        if not token:
            break
        text = token.group()
        if text.startswith("//"):
            # Python divides with the same sign. A bracket that only closes shows that code follows.
            return None if re.search(r"[)\]}]", text) else (found, pos)
        if text[0] not in "\"'`":
            found.extend((pos + i, c) for i, c in enumerate(text) if c in "()[]{}")
        pos = token.end()
    else:
        return found, len(line)
    note = re.search(r"\s#\s", line)
    if note and not line[:note.start()].strip():
        return found[:0], 0
    if note:
        info = _brackets(line[:note.start()])  # A quote before the sign can only hide it if it is still open.
        return info and (info[0], min(info[1], note.start()))
    # Operators such as < do not hide brackets. Refuse anything that could start a comment or another literal.
    parts = re.split("[\"'`]", line)
    if len(line) > 4096 or len(parts) % 2 == 0 or re.search(
            r"\\[\"'`]|--|#|<<|\?[()]|%(?:[^\s\w]|[qQwWiIrx]\W)|\S/|/\S|/.*/", line):
        return None
    for literal in parts[1::2]:
        if any(literal.count(a) != literal.count(b) for a, b in ("()", "[]", "{}")):
            return None
    return [(i, c) for i, c in enumerate(line) if c in "()[]{}"], len(line)


def _inside(line, start, end):
    """List brackets in one part of a line, even if a literal in the rest is unclear."""
    if COMMENT.match(line) or DIRECTIVE.match(line):
        return []
    info = _brackets(line)
    if info:
        return [(i, c) for i, c in info[0] if start <= i < end]
    info = _brackets(line[start:end])
    if info is None:
        raise Unclear
    return [(start + i, c) for i, c in info[0]]


def _match(lines, line, col, limit=SPAN, call=False):
    """Return the position after the bracket that closes the one at line and col. A call needs every token proven."""
    end = _scan(lines, line, col)
    if end:
        return end
    if call:
        raise Unclear
    depth = 0
    for index in range(line, min(line + limit + 1, len(lines))):
        for place, char in _inside(lines[index], col if index == line else 0, len(lines[index])):
            depth += 1 if char in "([{" else -1
            if not depth:
                return index, place + 1
    raise Unclear


def _step(lines, line, way):
    """Find the nearest code line above or below. Whole comments do not separate an expression."""
    index = line + way
    limit = min(max(-1, line + way * 4 * SPAN), len(lines))
    near, far = ("/*", "*/") if way > 0 else ("*/", "/*")
    while index != limit:
        text = lines[index].strip()
        if not text or COMMENT.match(lines[index]):
            index += way
            continue
        if not (text.startswith(near) if way > 0 else text.endswith(near)):
            if re.match(r"\*(?:\s|\Z)", text) or near not in text and (
                    text.endswith(far) if way > 0 else text.startswith(far)):
                raise Unclear  # Swift nests comments, so this line is still inside one.
            return index
        # Find the other end of this comment. Code beside it belongs to the expression.
        while index != limit and far not in lines[index]:
            index += way
        if index == limit:
            raise Unclear
        before, _, after = lines[index].partition(far) if way > 0 else lines[index].rpartition(far)
        if (after if way > 0 else before).strip():
            if way < 0 and near in after and not re.search("[\"'`]", after):
                return index
            raise Unclear
        index += way
    return None


def _above(lines, line, dangling=False):
    """Find the end of the previous code line. dangling accepts None if no dot can end its code."""
    index = _step(lines, line, -1)
    if index is None:
        return None
    text = lines[index]
    info = _brackets(text)
    if info is None and ("//" in text or "#" in text):
        if dangling and not re.search(r"(?:\.|->|::)\s*(?://|#)", text):
            return None
        raise Unclear
    text = text[:info[1] if info else None].rstrip()
    if text.endswith("*/"):
        text = text[:text.rindex("/*")]
    return index, len(text.rstrip(" \t\\"))


def _next(lines, line):
    return _step(lines, line, 1)


def _commented(lines, line, col):
    """Check for a position inside a block comment that starts its own line."""
    text = lines[line][:col]
    if "*/" in text or re.search(r"\$\{|\\\(|\{\w", lines[line]):
        return False
    for index in range(line, max(-1, line - 4 * SPAN), -1):
        text = lines[index].lstrip()
        if text.startswith("/*"):
            return index == line or "*/" not in text
        if not re.match(r"\*(?:\s|\Z)", text) or index < line and "*/" in text:
            return False
    return False


def _opening(lines, line, col):
    """Find the bracket around a position, or None. The caller checks its kind."""
    depth = 0
    for index in range(line, max(-1, line - SPAN - 1), -1):
        if index < line and not depth and lines[index].rstrip().endswith(";") and not COMMENT.match(lines[index]):
            return None  # The previous statement ended.
        for place, char in reversed(_inside(lines[index], 0, col if index == line else len(lines[index]))):
            if char in ")]}":
                depth += 1
            elif depth:
                depth -= 1
            else:
                return index, place
    return None


def _receiver(lines, line, col):
    """Return the first line of the expression before a call, such as File(...) in File(...).delete()."""
    start = line
    dotted = lines[line].startswith((".", "->"), col)
    while start - line <= SPAN:
        text = lines[line][:col].rstrip()
        if not dotted:
            for mark in (".", "->", "::"):
                if text.endswith(mark):
                    text, dotted = text[:-len(mark)], True
                    break
            else:
                # .forEach { delete($0) } handles the values of the expression above it.
                lead = EACH.match(lines[line])
                if text and lead and lead.end(1) < col:
                    col, dotted = lead.end(1), True
                    continue
                if text:
                    return line
                above = _above(lines, line, True)
                if above is None or not lines[above[0]][:above[1]].endswith((".", "->", "::")):
                    return line
                line, col = above
                continue
        text = text.rstrip("?!& ")
        if not text:
            above = _above(lines, line)
            if above is None:
                raise Unclear
            line, col = above
            continue
        col = len(text)
        if text.endswith(('"""', "\'\'\'")) and text.count(text[-3:]) == 1:
            for line in range(line - 1, max(-1, line - SPAN), -1):
                if text[-3:] in lines[line]:
                    return line
            raise Unclear
        while text and text[-1] in ")]}":
            found = _opening(lines, line, len(text) - 1)
            if found is None:
                raise Unclear
            line, col = found
            text = lines[line][:col].rstrip()
        name = re.search(r"[\w$]+[?!]*(?:<[^<>()]*>)?\Z", text[-200:])
        col = len(text) - len(name.group()) if name else len(text)
        dotted = False
    raise Unclear


def _value_end(lines, line, col, block=True):
    """Return the last line of an assigned or labelled value. A statement such as if ends before its block."""
    first, begun = line, False
    while line - first <= 4 * SPAN:
        text = lines[line]
        info = _brackets(text)
        stop = info[1] if info else len(text)
        rest = text[col:stop]
        mark = None if info else TEXT.search(rest)
        if mark and rest.count(mark.group()) % 2:
            # Find the other end of a text over several lines.
            below = next((i for i in range(line + 1, min(line + SPAN + 1, len(lines))) if mark.group() in lines[i]), None)
            if below is None:
                raise Unclear
            line, col, begun = below, lines[below].index(mark.group()) + len(mark.group()), True
            continue
        found = _inside(text, col, stop) if re.search(r"[()\[\]{}]", rest) else ()
        if found:
            place, char = found[0]
            if char in ")]}" or char == "{" and not block:
                return line  # The surrounding expression ended, or a block with its own statements began.
            line, col = _match(lines, line, place)
            begun = True
            continue
        after = _next(lines, line)
        if after is None or (begun or rest.strip()) and not (MORE.search(rest) or JOIN.match(lines[after])):
            return line
        line, col, begun = after, 0, False
    raise Unclear


def _chain_end(lines, line, col, closure=False):
    """Include calls on the result, such as .exec(command) on the next line, and a block passed to the call."""
    first = line
    while line - first <= 4 * SPAN:
        rest = lines[line][col:]
        if NOTE.match(rest):
            after = _next(lines, line)
            if after is None or not (CHAIN.match(lines[after]) or ASSIGN.match(lines[after])):
                return line
            line, col, rest = after, 0, lines[after]
        if rest.lstrip().startswith("/*"):
            raise Unclear
        if rest.startswith("["):
            line, col = _match(lines, line, col)
            continue
        if closure is not False and rest.lstrip().startswith("{") and (closure or PARAMETERS.match(rest)):
            line, col = _match(lines, line, lines[line].index("{", col), 10 * SPAN)
            first = line
            continue
        link = CHAIN.match(rest)
        if link:
            col += link.end()
        elif DANGLING.match(rest):
            # The name of the next call can follow its dot on another line.
            after = _next(lines, line)
            link = re.match(r"\s*\w+", lines[after]) if after is not None else None
            if not link:
                return line
            line, col = after, link.end()
        else:
            value = ASSIGN.match(rest)
            return _value_end(lines, line, col + value.end()) if value else line
        if lines[line][col:].lstrip().startswith("("):
            line, col = _match(lines, line, lines[line].index("(", col), call=True)
            closure = closure is not False
    raise Unclear


def _enclosing(lines, line, col, kinds="(["):
    """Return the lines of the outermost call, message or list around a name, or None outside of them."""
    found, spot = None, _opening(lines, line, col)
    while spot and lines[spot[0]][spot[1]] in kinds:
        found, spot = spot, _opening(lines, *spot)
    if found is None:
        return None
    end = _chain_end(lines, *_match(lines, *found))
    after = _next(lines, end)
    if after is not None and lines[after].lstrip().startswith("("):
        raise Unclear  # A call of the result can follow.
    return _receiver(lines, *found), end


def _handler(lines, start, offset, first, end):
    """Include the receiver of a multiline handler and the body of a grouped context manager."""
    for i in range(start - 1, max(-1, start - SPAN - 1), -1):
        line = lines[i]
        group = re.match(r"\s*(?:async\s+)?with\s*\(", line)
        if group:
            last, _ = _match(lines, i, group.end() - 1)
            if last >= start:
                return i, max(end, _body(lines, i, last))
        if "{" in line:
            for lead in EACH.finditer(line):
                brace = line.find("{", lead.end())
                if brace >= 0:
                    last, col = _match(lines, i, brace)
                    if (last, col) > (start, offset):
                        first = min(first, _receiver(lines, i, lead.end(1)))
    return first, end


def _span(lines, start, hit):
    """Bound the expression with one signal as (first, last) lines, or raise Unclear.

    start is the line of the signal and hit = (offset, line, column after it, text).
    """
    offset, last, col, name = hit
    line, rest = lines[last], lines[last][col:]
    if start == last and (COMMENT.match(line) or _commented(lines, start, offset)):
        return start, start
    before = lines[start][:offset]
    call = re.match(r"[\w.!?]*(?:<[^()]*>)?\s*\(", rest)
    if name.rstrip().endswith("("):
        # A look at the mode in open(path, "w") can continue on the next line.
        last = start + name[:name.rindex("(")].count("\n")
        call, col = True, (offset if last == start else 0) + len(name[:name.rindex("(")].rpartition("\n")[2])
    elif call:
        col += call.end() - 1
    if call:
        first = _receiver(lines, start, offset)
        # A block after a method call belongs to the call. After a declaration or a condition it does not.
        member = first < start or re.search(r"(?:\.|->|::)\s*\w+\s*(?:<[^()]*>)?\Z", lines[last][:col])
        end = _chain_end(lines, *_match(lines, last, col, call=True), False if STATEMENT.match(lines[first]) else bool(member) or None)
        if re.match(r"\s*(?:async\s+)?with\b", lines[first]):
            end = _body(lines, first, end)
        return _handler(lines, start, offset, first, end)
    if re.match(r"\s*[-+]\s*\([\w\s*<>,]*\)\s*\w", lines[start]):
        return start, start  # An Objective-C declaration.
    # An Objective-C selector follows its receiver. A key in a collection follows a comma or bracket.
    if (re.match(r"\w*\s*[:\]]", rest) and not re.search(r"[,(\[.]\s*\w*\Z", before)
            or re.match(r"\w*\s+\w", rest) and re.search(r"\[\s*\w*\Z", before)):
        around = _enclosing(lines, start, offset, "[")
        if around:
            return around
    value = VALUE.match(rest)
    if NAMED.search(name):
        # A name without its call. Imports and key paths are complete. A bare name could be called later.
        if IMPORT.match(line) or before.endswith("\\."):
            return start, start
        around = _enclosing(lines, start, offset)
        if around:
            return around
        if not value:
            if re.search(r"\b(?:var|let|val|const)\s+\Z", before):
                return start, start
            after = rest.lstrip(" \t)]}\"'`")
            below = _next(lines, last)
            if after.startswith(","):
                raise Unclear  # A callback with no proven enclosing argument list.
            if after.startswith(";") or not after and rest.strip() and (
                    below is None or lines[below].lstrip()[0] not in "(.[?!<{:"):
                return start, start
            raise Unclear
    elif name.lower() == "codesign" and re.search(r"[\"'][\w/]*\Z", before):
        around = _enclosing(lines, start, offset)
        if around:
            return around
    # FileHandle(forWritingAtPath: path) names its target in a label.
    if not value and not DECLARED.search(before) and not STATEMENT.match(lines[start]):
        value = LABEL.match(rest)
    if value:
        return start, _value_end(lines, last, col + value.end(), not STATEMENT.match(lines[start]))
    end = _chain_end(lines, last, col + re.match(r"[\w.!?]*", rest).end())
    while re.search(r"\S,\s*\Z", rest) and name.lower().startswith("fileutils") and end + 1 < len(lines):
        end, rest = end + 1, lines[end + 1]  # Ruby arguments do not need parentheses.
    return start, end


def _body(lines, first, end):
    """Return the last line of the indented block after a Python statement."""
    def indent(text):
        return len(text) - len(text.lstrip())

    for index in range(end + 1, len(lines)):
        if lines[index].strip() and not COMMENT.match(lines[index]):
            if indent(lines[index]) <= indent(lines[first]):
                break
            end = index
    return end


def _shell(lines, line):
    """Return the lines of one shell command, including pipes and continuations."""
    def more(index):
        text = lines[index].strip()
        return re.search(r"(?:\\|\||&&)\Z", text) and not text.startswith("|")  # A table row is complete.

    first = last = line
    while first and more(first - 1):
        first -= 1
    while last + 1 < len(lines) and more(last):
        last += 1
    return first, last


def _open_marks(lines, conditions):
    """List delimiters in changed lines that open or close a comment, a text or a condition around other code."""
    text, pos, left = "\n".join(lines), 0, []
    for _ in range(len(text)):
        mark = DELIMITER.search(text, pos)
        if not mark:
            break
        pos, word = mark.end(), mark.group().strip()
        if word in ('"""', "\'\'\'", "/*"):
            end = text.find("*/" if word == "/*" else word, pos)
            if end >= 0:
                pos = end + len(word)
                continue
        elif word[0] == "#":
            inner = left and left[-1][0] == "#"
            if not conditions or inner and not re.match(r"#\s*if", word):
                if conditions and re.match(r"#\s*endif", word):
                    left.pop()
                continue
        elif word != "*/":
            continue
        left.append(word)
    return left


def _signals(side, signal):
    """Yield every signal with its line, including one split over several lines."""
    text = "\n".join(side)
    line = begin = 0
    for hit in signal.finditer(text):
        while begin + len(side[line]) < hit.start():
            begin += len(side[line]) + 1
            line += 1
        last = line + hit.group().count("\n")
        tail = hit.end() - (text.rfind("\n", 0, hit.end()) + 1)
        yield line, (hit.start() - begin, last, tail, hit.group())


def _switched(prior, current, blocks):
    """Can an edited comment sign, text mark or condition switch the unchanged code around it on or off?"""
    conditions = any(re.match(r"\s*#\s*endif\b", line) for line in (*prior, *current))
    old = new = 0
    for i, j, size in blocks:
        if _open_marks(prior[old:i], conditions) != _open_marks(current[new:j], conditions):
            return True
        old, new = i + size, j + size
    return False


def _sensitive_change(prior, current, resource):
    """Require full review unless each sensitive operation is in an unchanged block."""
    if prior == current:
        return False
    signal = EXECUTABLE if resource else DANGER
    if len(prior) + len(current) > 6000:
        return True
    blocks = SequenceMatcher(None, prior, current).get_matching_blocks()
    if not resource and _switched(prior, current, blocks):
        return True
    for index, side in enumerate((prior, current)):
        for start, hit in _signals(side, signal):
            line = side[start]
            command = re.fullmatch(COMMANDS, hit[3].strip(), re.I)
            if len(line) > 4096 or re.match(r"drop\s+table\b", hit[3], re.I):
                return True
            if not (command and resource):
                if line.rstrip().endswith("\\"):
                    return True
                if command and hit[3].lower().startswith("rm") and not COMMENT.match(line):
                    return True
            # An unchanged function name cannot establish that its target and later arguments are unchanged.
            spans = [_shell(side, start)] if command else []
            if not (command and resource):
                try:
                    spans.append(_span(side, start, hit))
                except Unclear:
                    return True
            if any(span != (start, start) and not any(
                    block[index] <= span[0] and span[1] < block[index] + block.size for block in blocks)
                    for span in spans):
                return True
    unchanged = sum(sum(1 for _ in signal.finditer("\n".join(prior[i:i + size])))
                    for i, _, size in blocks)
    # Also catch operations spanning the edges of the changed hunk.
    return any(sum(1 for _ in signal.finditer("\n".join(side))) != unchanged for side in (prior, current))


def _classify(root, cfg, base, files, changes, pending):
    from edits import findable, follow, same_neighbors, weaker
    from escalation import assess
    spec = cfg["lite"]
    before = base["files"]
    lines = 0
    reasons, checks, code = [], [], []
    ranks = [0]
    history = _versions(root, base, changes, pending)
    if history is None:
        return "full", ["large or unconfirmed Git inputs. LITE reads up to 2 MB per file"], []

    # Files that only got another name. A test may follow them with its imports.
    removed = [n for n in changes if n in before and n not in files]
    moved = [(old, new) for old in removed for new in changes if new in files and new not in before
             and PurePosixPath(new).suffix == PurePosixPath(old).suffix and files[new][0] == before[old][0]
             and same_neighbors(old, new, ws.safe(root, new))]
    found = (findable(before), findable(files)) if moved else ()

    def raise_to(tier, reason):
        ranks.append(TIERS.index(tier))
        if reason not in reasons and len(reasons) < 12:
            reasons.append(reason)

    for name in changes:
        gone, test = name not in files, _mapped_test(name, spec["areas"])
        if (_protected(name, test) or before.get(name, [None, 0])[1] != (0 if gone else files[name][1])
                or gone and _test_file(name)):
            return "full", [("protected path: " if _protected(name, test) else "deleted test: " if gone and _test_file(name)
                             else "executable bit changed: ") + name], []
        matches = [a for a in spec["areas"] if any(_matches(name, pat) for pat in a["paths"])]
        if not matches:
            return "full", ["unmapped: " + name + ". Add its path to lite.areas after review. "
                            "Keep private notes and screenshots outside the project"], []
        for area in matches:
            if area["tier"] == "full":
                return "full", ["protected area: " + name], []
            if area["tier"] == "standard":
                raise_to("standard", "review area: " + name)
            checks.extend(area["checks"])
        path = ws.safe(root, name)
        suffix = path.suffix.lower()
        if gone:
            raise_to("standard", "deleted: " + name)
            data = b""
        elif path.stat().st_size > 2 * 1024**2:
            return "full", ["larger than 2 MB: " + name], []
        else:
            data = path.read_bytes()
        versions = ([] if name in before else [""]) + history[name]
        if suffix in PICTURES or any(type(v) is bytes for v in versions):
            # Another image under the same name needs a person who looks at it, not the managed cycle.
            if (not gone and not _picture(suffix, data)) or not all(
                    _picture(suffix, v) for v in versions if v != ""):
                return "full", ["binary input: " + name], []
            raise_to("standard", "picture: " + name)
            continue
        if b"\0" in data:
            return "full", ["binary input: " + name], []
        try:
            text = data.decode("utf-8-sig")
        except UnicodeError:
            return "full", ["unsupported encoding: " + name], []
        folders = name.split("/")[:-1]
        catalog = (path.name.lower() == "strings.xml" and any(part.startswith("values") for part in folders)
                   or suffix == ".json" and _locale(folders, path.stem))
        resource = suffix in RESOURCES or catalog
        if not resource:
            code.append(name)
            if len(code) > 20:
                return "full", ["large scope"], []
        signal = EXECUTABLE if resource else DANGER
        if any(UNCERTAIN_BREAK.search(v) and signal.search(v) for v in (*versions, text)):
            return "full", ["ambiguous line break in sensitive file: " + name], []
        prior = versions[0].splitlines()
        if test:
            raise_to("standard", "test: " + name)
            # The checks run the current files, so only the baseline and the current text matter here.
            reason = name in before and weaker(versions[0], text, suffix)
            if reason and moved and not weaker(follow(versions[0], name, moved, found), text, suffix):
                raise_to("standard", "import of a renamed file: " + name)
                reason = ""
            if reason and removed and not moved:
                reason += (". A test can follow a renamed file only while its content stays the same, no other file could be meant and "
                           "a move to another folder changes nothing it loads")
            if reason:
                return "full", ["changed existing test code: " + name + ". " + reason + ". A whole new test needs only "
                                "a reviewer"], []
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
    if len(code) > 20:
        return "full", ["large scope"], []
    for name in code if signals - {"wide-change"} else ():
        words = sorted(set(assess(changed=[name])["reasons"]) - {"wide-change"})
        if not words:
            continue
        # LoginView can be an ordinary screen. Only a map that names this file shows that somebody checked.
        if not any(name in area["paths"] for area in spec["areas"]):
            return "full", [", ".join(words) + ": " + name + ". List this exact path in lite.areas after review "
                            "if the file holds no such logic"], []
        raise_to("standard", ", ".join(words) + ": " + name)
    # A button usually touches its page, its style and its script. Three folders alone are no broad change.
    if len(code) > 5 or "wide-change" in signals and lines > 40:
        raise_to("standard", "wide change")
    return TIERS[max(ranks)], reasons, list(dict.fromkeys(checks))


def _measured(cfg):
    """Ignored files whose bytes every local check already includes in its fingerprint."""
    names = {key for area in cfg["lite"]["areas"] for key in area["checks"]}
    groups = [set(cfg.get("check_inputs", {}).get(key, {}).get("files", ())) for key in names]
    return set.intersection(*groups) if groups else set()


def _hinted(names, hints):
    """Name the file behind a stronger control. A bare refusal does not show what to look at."""
    return next(name for name in sorted(names) if set(discover([name])["hints"]) & hints)


def _profiled(names, cfg, profiles):
    """Name the profile and the file that it comes from."""
    return "; ".join("%s (%s)" % (key, "profiles in .loom/project.json" if key in cfg["profiles"] else next(
        (name for name in sorted(names) if key in discover([name])["signals"]), "project files")) for key in sorted(profiles))


def _hidden(root, name, spec, measured=()):
    """Name an ignored input that could change the checks. An empty string means local state only."""
    try:
        return _ignored(root, name, spec, measured)
    except OSError:
        return name  # A folder that cannot be read could hold anything.


def _bytecode(path):
    return path.is_dir() and all(child.suffix == ".pyc" and child.is_file() and not ws.link(child.lstat())
                                 for child in path.iterdir())


def _ignored(root, name, spec, measured):
    path = root / name
    leaf, parts = PurePosixPath(name).name, name.split("/")

    def inside():
        return next(filter(None, (_hidden(root, name + "/" + child.name, spec, measured)
                                  for child in sorted(path.iterdir()))), "")

    if ws.link(path.lstat()):
        return name
    # Finder writes its file into any folder that somebody opens, including a mapped one.
    if leaf.casefold() == ".ds_store" and lanes.finder(path):
        return ""
    if leaf == "__pycache__" and name + "/**" in spec.get("ignored", []):
        return "" if _bytecode(path) else name
    # A pruned directory could itself contain a mapped path.
    for area in spec["areas"]:
        for pattern in area["paths"]:
            prefix = "/".join(pattern.split("/")[:len(parts)])
            if any(_matches(name.casefold(), pat.casefold()) for pat in (pattern, prefix)):
                return name
    if leaf.casefold() == ".ds_store":
        return "" if path.is_file() else name
    if leaf == "__pycache__" and path.is_dir():
        # Even python -B can read stale bytecode for an importable module.
        stale = any((path.parent / (child.name.partition(".")[0] + ".py")).exists() for child in path.iterdir())
        return name if stale or not _bytecode(path) else ""
    if name == ".claude":
        return inside() if path.is_dir() else name
    # Personal permissions, and the preview servers that Claude starts. A build reads neither.
    if name in (".claude/settings.local.json", ".claude/launch.json"):
        return "" if path.is_file() else name
    if name == ".claude/worktrees":
        return inside() if path.is_dir() else name
    if path.parent == root / ".claude/worktrees":
        from relay import git_dirs
        common, _ = git_dirs(root, observe=True)
        return "" if path.is_dir() and ws._peer(path, common) else name
    for pattern in spec.get("ignored", []):
        folder = pattern.removesuffix("/**")
        if (name == pattern and path.is_file() or pattern != folder
                and (name == folder and path.is_dir() or name.startswith(folder + "/"))):
            return ""
    if path.is_file() and (name in measured or leaf.casefold().endswith(".log")):
        return ""
    if "xcuserdata" in parts and any(part.endswith((".xcodeproj", ".xcworkspace")) or part == "xcode"
                                     for part in parts[:parts.index("xcuserdata")]):
        return inside() if path.is_dir() else "" if leaf in XCODE_STATE else name
    # IDE folders also hold build settings, executable schemes and dependency pins.
    if parts[0] in (".idea", ".kotlin", ".swiftpm"):
        if path.is_file():
            return "" if any(_matches(name, pattern) for pattern in EDITOR_STATE) else name
        # Xcode tools also leave empty folders, which hold no settings.
        return inside() if path.is_dir() else name
    # Git reports a whole folder even if it holds nothing but the local state above.
    return "" if path.is_dir() and (name in OUTPUTS or not inside()) else name


def _chain(root, anchor, head):
    """List the commits to replay. A merge is transparent only when it adds nothing to its checked branch."""
    rows = git(root, "rev-list", "--topo-order", "--max-count=%d" % (HISTORY + 1), "--format=%T%x20%P", anchor + ".." + head).splitlines()
    if len(rows) % 2 or not 0 < len(rows) <= 2 * HISTORY:
        return None
    known = {}
    for title, row in zip(rows[::2], rows[1::2]):
        oid, (tree, *parents) = title.partition("commit ")[2], row.split()
        if not all(OID.fullmatch(value) for value in (oid, tree, *parents)):
            return None
        known[oid] = tree, parents
    commits, others, seen, current = [], [], {anchor}, head
    while current != anchor:
        if current not in known:
            return None
        seen.add(current)
        tree, parents = known.pop(current)
        if len(parents) == 1:
            commits.append((current, parents[0]))
            current = parents[0]
            continue
        same = [oid for oid in parents if known.get(oid, ("",))[0] == tree]
        if len(parents) != 2 or not same:
            return None
        # Prefer the merged branch. The other side must already be part of its history.
        current = same[-1]
        others.extend(oid for oid in parents if oid != current)
    return commits[::-1] if not known and seen.issuperset(others) else None


def _history(root, base, head, tree):
    """Validate the parent chain, then replay all raw changes in a single batch."""
    anchor = base["commit"]
    if head == anchor:
        return {} if tree == base["tree"] else None
    chain = _chain(root, anchor, head)
    if not chain:
        return None
    commits = [oid for oid, _ in chain]
    # One NUL-terminated header for every edge, including empty commits. A filename
    # is always consumed with its descriptor, even if it looks like a commit ID.
    raw = git(root, "diff-tree", "--stdin", "--always", "-r", "--raw", "-z", "--no-abbrev",
              "--no-ext-diff", "--no-textconv", "--no-renames", "--no-color", "--ignore-submodules=none",
              payload=("\n".join(map(" ".join, chain)) + "\n").encode("ascii"), raw=True)
    fields = raw.decode("utf8").split("\0")
    if fields.pop() or len(fields) > len(commits) + 2 * 512:
        return None
    expected, headers, pending = base["tree"].copy(), [], {}
    stream = iter(fields)
    for record in stream:
        if OID.fullmatch(record):
            headers.append(record)
            continue
        desc, name = record.split(), ws.portable(next(stream, ""))
        if not headers or len(desc) != 5 or not name:
            return None
        old, mode, before, oid, status = desc
        if status == "D":
            if old != ":100644" or mode.strip("0") or oid.strip("0") or expected.get(name) != ["100644", before]:
                return None
            del expected[name]
            pending.setdefault(name, []).append("")
            continue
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
    if exclusions is None:
        return full("ignored inputs were not listed")
    measured = _measured(cfg)
    hidden = next(filter(None, (_hidden(root, n, cfg["lite"], measured) for n in sorted(exclusions))), "")
    if hidden:
        return full("ignored input could change the checks: " + hidden + ". Move it out, or review "
                    "lite.ignored and check_inputs in references/lite.md")
    if current is None:
        current = ws.view(ws.project_names(files))
    if base["engine"] != current["engine"]:
        return full("checkout, engine or project policy changed")
    lock = ws.read(root, ws.LOCK)
    if not ws.compatible(lock, current):
        old, new = (set(view["discovery"]["signals"]) for view in (lock, current))
        return full("binding or discovery changed" + "".join(
            ". %s project features: %s" % (word, ", ".join(sorted(names)))
            for word, names in (("New", new - old), ("Missing", old - new)) if names)
            + ". Inspect adapt, or upgrade after an update of Loomix")
    if not ws.has_notice(ws.safe(root, ws.binding(root)).read_bytes()):
        return full("binding or discovery changed. The Loomix notice in the project rules is missing")
    profiles, floor, _ = ws.policy(current["discovery"], cfg, level)
    for active, name in ((floor in ("critical", "release"), "level " + floor), (cfg["floor"] == "strict", "floor strict"),
                         (cfg["models"], "models"), (cfg.get("engineering"), "engineering")):
        if active:
            return full("project has stronger mandatory controls: %s in .loom/project.json" % name)
    strong = set(profiles) & {"native", "backend", "persistence", "data", "stateful", "automation"}
    # A table or a file called worker.py says nothing about an edit elsewhere. A declared profile does.
    named = strong & {"data", "automation"} - set(cfg["profiles"])
    if strong - named:
        return full("project has stronger mandatory controls: " + _profiled(files, cfg, strong - named))
    prior = base["files"]
    changed = sorted(n for n in prior.keys() | files.keys() if prior.get(n) != files.get(n))
    if set(current["discovery"]["hints"]) & {"sqlite", "telegram"}:
        return full("project has stronger mandatory controls: " + _hinted(files, {"sqlite", "telegram"}))
    tree, index = _tree(root, commit=head), _tree(root, True)
    if len(changed) > 512 or tree is None or index is None:
        return full("large change, hidden index flags or two spellings of one file name")
    known = prior.keys() | tree.keys() | index.keys()
    for name in sorted(known):
        # A file on disk that Git or the inventory no longer lists would leave the comparison unnoticed.
        if os.path.lexists(root / name) if name not in files else name not in index:
            return full("tracked input is hidden or no longer tracked: " + name)
        if name not in files and any(entry.get(name, ["100644"])[0] != "100644" for entry in (base["tree"], tree, index)):
            return full("deleted link or program: " + name)
    if index.keys() - tree.keys() and git(root, "diff", "--ita-invisible-in-index", "--name-only",
                                          "--no-renames", "--no-ext-diff", "--no-textconv",
                                          "--diff-filter=A", "-z", "--", raw=True):
        return full("intent-to-add index entry")
    pending = _history(root, base, head, tree)
    if pending is None:
        if len(git(root, "rev-list", "--max-count=%d" % (HISTORY + 1), base["commit"] + ".." + head).split()) > HISTORY:
            return full("more than %d commits since the baseline. Set a new one as references/lite.md describes" % HISTORY)
        if not lanes.contains(root, head, base["commit"]):
            return full("complex history. This branch does not contain the baseline. Rebase it onto the branch that does, "
                        "for example the updated main")
        if (git(root, "rev-list", "--merges", "--max-count=1", base["commit"] + ".." + head)
                and _chain(root, base["commit"], head) is None):
            return full("complex history. A merge combined two different sides. Rebase the branch instead of merging into it, "
                        "or set a new baseline after the merge reached main")
        return full("more than 512 committed file changes, hidden committed input, mode change or complex history. A new "
                    "baseline helps against a long history, see references/lite.md")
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
    # The same holds for a deletion, whether it is committed or only on disk.
    for name in [n for n, row in pending.items() if n not in files and not row[-1]]:
        pending[name].pop()
        if not pending[name]:
            del pending[name]
    # A reverted edit leaves the files as they were, but its committed version is still inspected.
    changed = sorted(set(changed) | pending.keys())
    if len(changed) > 512:
        return full("large or uncertain inputs")
    if set(discover(changed)["hints"]) & {"browser", "sqlite", "telegram"}:
        return full("change has stronger mandatory controls: " + _hinted(changed, {"browser", "sqlite", "telegram"}))
    if named & discover(changed)["signals"].keys():
        return full("change has stronger mandatory controls: " + _profiled(changed, cfg, named))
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


def _tail(stream):
    """Print the last lines of a failed command in the terminal only. Nothing is stored."""
    stream.seek(max(0, stream.seek(0, os.SEEK_END) - 32768))
    text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]|[^\S\n]*\r", "", stream.read().decode("utf8", "replace"))
    print("\n".join("".join(c for c in line if c.isprintable() or c == "\t") for line in text.splitlines()[-60:]),
          file=sys.stderr)


def _check(root, cfg, key, show=False):
    extra = cfg["lite"].get("checks", {})
    if key not in extra:
        check = next(c for c in cfg["checks"] if c["id"] == key)
        with gate.observing(root, cfg, key):
            result = gate.invoke(check, root, {"id": key})
            gate.counts(result, key)
        return result["passed"]
    args = [s.replace("{loom}", str(ws.HOME)) for s in extra[key]]
    if args[0] == "{python}":
        args[0] = sys.executable
    need(not args[0].rstrip(" .").lower().endswith((".cmd", ".bat")), "Use a reviewed executable")
    args[0] = check_inputs.launcher(root, args[0])
    # A file, because a background helper of the build could keep a pipe open.
    with tempfile.TemporaryFile() if show else contextlib.nullcontext(subprocess.DEVNULL) as stream:
        try:
            worker.run(args, cwd=root, stdin=subprocess.DEVNULL, stdout=stream, stderr=stream, check=True, shell=False,
                       timeout=cfg["lite"].get("timeout_seconds", 300))
        except (subprocess.SubprocessError, OSError):
            if show:
                _tail(stream)
            raise
    return "exit-zero"


def _advice(cfg, key, error):
    """Say how to see the reason, without repeating output that could be private."""
    if isinstance(error, subprocess.TimeoutExpired):
        return "Check %s reached its time limit. Review lite.timeout_seconds, then preview again" % key
    argv = cfg["lite"].get("checks", {}).get(key)
    if argv and isinstance(error, subprocess.CalledProcessError):
        return "Check failed: %s. %s, or repeat lite --run with --show-output. Fix it and preview again" % (
            key, gate.failure(argv, error.returncode))
    if ws.told(error):
        return "%s. Fix it and preview again" % error
    return "Check failed: %s. Review its command in .loom/project.json" % key


def _earlier(root, item):
    """Finished results of other edits, newest first. A new run replaces only the one with the same fingerprint."""
    last = _load(root, LAST)
    rows = [last, *last.get("earlier", [])]
    return [{k: v for k, v in row.items() if k != "earlier"} for row in rows
            if row.get("status") in ("passed", "review") and row["diff"] != item["diff"]][:RESULTS]


def _run(root, cfg, item, author, show=False):
    from parallel import activity
    from resources import slots
    row = dict(diff=item["diff"], run=secrets.token_hex(16), author=author,
               status="running", seconds={}, completed={}, earlier=_earlier(root, item))
    _store(root, LAST, row)
    since = time.time()
    with activity(root):
        for key in item["checks"]:
            with slots(root, cfg, [key]):
                need(preview(root, ws.config(root)) == item, "Checkout changed while waiting. Preview lite again")
                start = time.monotonic()
                try:
                    row["completed"][key] = _check(root, cfg, key, show)
                except worker.Pending:
                    row.update(status="pending", failed=key)
                    _store(root, LAST, row)
                    raise
                except (subprocess.SubprocessError, OSError, ValueError) as error:
                    row["failed"] = key
                    row["status"] = "failed"
                    row["error"] = "timeout" if isinstance(error, subprocess.TimeoutExpired) else "check failed"
                    advice = _advice(cfg, key, error)
                row["seconds"][key] = round(time.monotonic() - start, 3)
            if row["status"] == "failed":
                _store(root, LAST, row)
                del row["earlier"]
                return dict(item, **row, next=advice)
    check_inputs.remember(root, cfg, item["checks"], local=True)
    if preview(root, ws.config(root)) != item:
        raise ValueError("Checkout changed during checks%s. Preview lite again" % ws.written(root, since))
    row["status"] = "review" if item["tier"] == "standard" else "passed"
    _store(root, LAST, row)
    del row["earlier"]
    return dict(item, **row, next="Obtain a separate review of this run" if row["status"] == "review"
                else "Local checks complete. Keep native delivery and release checks")


def _result(root, item):
    """The last result for exactly this fingerprint. Another branch keeps its own."""
    last = _load(root, LAST)
    return next((row for row in [last, *last.get("earlier", [])] if row.get("diff") == item["diff"]), {})


def _valid(row, item):
    return (row.get("diff") == item["diff"] and row.get("status") in ("passed", "review")
            and set(row["completed"]) == set(item["checks"]) == set(row["seconds"])
            and all((type(n) is int and n > 0) or n == "exit-zero" for n in row["completed"].values()))


def _approved(row, item):
    return bool(_valid(row, item) and row["status"] == "passed" and row.get("reviewer") and row.get("finding")
                and row["reviewer"].casefold() != row["author"].casefold())


def command(root, a):
    worker.ensure_clear(root)
    cfg = ws.config(root)
    need("lite" in cfg, "Review references/lite.md and configure lite in .loom/project.json first")
    need(not a.finding or a.approve, "Use --finding only with --approve RUN")
    need(a.run or not a.show_output, "Use --show-output only with --run")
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
        return _run(root, cfg, item, a.session, a.show_output)
    row = _result(root, item)
    valid = _valid(row, item)
    if a.approve:
        need(valid and item["tier"] == "standard" and row["status"] == "review"
             and a.approve == row["run"] and a.session.casefold() != row["author"].casefold()
             and a.finding and 16 <= len(a.finding.strip()) <= 2000,
             "A separate reviewer must supply the current --approve RUN and a concrete --finding")
        row.update(status="passed", reviewer=a.session, finding=a.finding.strip())
        _store(root, LAST, dict(row, earlier=_earlier(root, item)))
    if not valid:
        # Another terminal gives another fingerprint, so a saved result never matches then.
        other = check_inputs.explain(check_inputs.drift(root, cfg, item["checks"], local=True)) if _load(root, LAST) else ""
        return dict(item, status="missing", **(dict(next=other) if other else {}))
    if item["tier"] == "standard" and not _approved(row, item):
        return dict(item, status="review", run=row["run"], next="Obtain a separate review of this run")
    return dict(item, status=row["status"], run=row["run"], next="Keep native delivery and release checks")
