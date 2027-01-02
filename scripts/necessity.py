"""Optional intake advice. No plan, task, execution, acceptance or delivery authority."""
import difflib
import re
from pathlib import Path

from lanes import OID, git
from workspace import named, safe, need

MARK = re.compile(r"(?i)\d|\b(?:no|not|none|neither|nor|never|without|cannot|\w+n['’]t|zero|two|three|four|five|six|seven|eight"
                  r"|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|sixty|hundred|thousand|half|once|twice)\b")


def register(sub):
    parser = sub.add_parser("need", allow_abbrev=False, help="Consider acceptance before choosing checks")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--advice", action="store_true", help="Consultation without edits or delivery")
    group.add_argument("--base", help="Exact reviewed Git commit for this work")
    parser.add_argument("--guide", action="append", default=[],
                        help="Existing inert prose file confirmed by its owner. Repeat for each path")
    parser.add_argument("--trigger", help="Concrete effect or binding obligation requiring acceptance")


def marks(text):
    """Every sentence with a number or a negation, in order. Line breaks do not matter."""
    return [row for part in re.split(r"\n\s*\n", text) for row in re.split(r"(?<=[.!?])\s+", " ".join(part.split()))
            if MARK.search(row)]


def prose_only(before, after):
    if not before.strip() or not after.strip() or before == after:
        return False
    # If examples, HTML, links, headings or fence context could change, keep full CI.
    def chunks(text):
        fence = None
        for line in text.splitlines():
            stripped = line.lstrip()
            if fence:
                if stripped.startswith(fence) and not stripped.strip().strip(fence[0]):
                    fence = None
            else:
                marker = re.match(r"^(~{3,}|`{3,})", stripped)
                if marker:
                    fence = marker.group()
            yield bool(fence), line

    old, new = list(chunks(before)), list(chunks(after))
    # Another word in a sentence with a number or a negation can turn its meaning around.
    if len(old) + len(new) > 20000 or marks(before) != marks(after):
        return False
    for op, i, j, a, b in difflib.SequenceMatcher(None, old, new).get_opcodes():
        if op == "equal":
            continue
        # Even a plain line can become a setext heading or absorb indented code.
        for rows, start, end in ((old, i, j), (new, a, b)):
            for fenced, line in rows[max(0, start-1):end+1]:
                if fenced or line and not re.match("[A-Za-z]", line):
                    return False
        for fenced, line in old[i:j] + new[a:b]:
            if not line and not fenced:
                continue
            if fenced or not re.fullmatch(r"""[A-Za-z][\w .,!?'"’()-]{0,499}""", line):
                return False
            if re.search(r"(?i)\b(git|python[0-9.]*|loomix|gh|node|bash|pip|pwsh|npm|pnpm|npx|yarn|"
                         r"skip|omit|ignore|bypass|exclude|drop|disable|remove|allow|require[sd]?|mandatory|reviews?|approvals?|seals?|"
                         r"test[s]?|mutation[s]?|detectors?|gate[s]?|checks?|qualify|evidence|admission|"
                         r"deploy|publish|install|push|approve|run|permissions?|authorization|must|never)\b", line):
                return False
    return True


def compare(root, base, guides):
    """Limit the observation to an ordinary Git tree and its nonignored changes."""
    if not OID.fullmatch(base) or Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root:
        return None, "unknown-base", []
    if git(root, "rev-parse", "--verify", base + "^{commit}") != base:
        return None, "unknown-base", []
    if git(root, "ls-files", "--others", "--exclude-standard", "-z", raw=True):
        return None, "untracked-input", []
    if any(not row.startswith(b"H ") for row in git(root, "ls-files", "-v", "-z", raw=True).split(b"\0") if row):
        return None, "uncertain-index", []
    options = ("--no-ext-diff", "--no-textconv", "--no-renames", "--ignore-submodules=none", "--raw", "-z")
    if git(root, "diff", "--cached", *options, "--", raw=True):
        return None, "inspect-staged-changes", []
    raw = git(root, "diff", *options, base, "--", raw=True)
    if not raw:
        return False, "no-change", []
    parts = raw.split(b"\0")
    if len(parts) % 2 != 1 or parts[-1]:
        return None, "unknown-diff", []
    changed = [n.decode("utf8") for n in parts[1::2]]
    for header, name in zip(parts[::2], changed):
        if (name not in guides or not name.endswith(".md") or name.startswith(".")
                or Path(name).name in ("AGENTS.md", "SKILL.md")
                or not header.startswith(b":100644 100644 ") or not header.endswith(b" M")):
            return None, "inspect-effects", changed
        path = safe(root, name)
        if path.stat().st_size > 256000 or int(git(root, "cat-file", "-s", base + ":" + name)) > 256000:
            return None, "inspect-large-input", changed
        old = git(root, "show", base + ":" + name, raw=True).decode()
        if not prose_only(old, path.read_text(encoding="utf8")):
            return None, "inspect-content", changed
    return False, "reviewed-prose", changed


def command(root, a):
    need(not a.guide or a.base, "Supply the reviewed base for guide changes")
    required, reason, changed = None, "identify-effect", []
    if a.trigger is not None:
        need(a.trigger.strip(), "Name the effect or obligation")
        required, reason = True, a.trigger.strip()
    elif a.advice:
        required, reason = False, "consultation"
    elif a.base:
        try:
            required, reason, changed = compare(root, a.base, {named(root, name) for name in a.guide})
        except (OSError, ValueError):
            reason = "unavailable-comparison"
    step = {None: "Inspect the unresolved effect before choosing any checks",
            False: "No acceptance for this scope. Reassess if the effect or delivery changes",
            True: "Justify each proposed check by its input, risk and effect on the decision"}
    if reason in ("unknown-base", "unavailable-comparison"):
        step[None] = ("Nothing was compared. Run this in the top folder of a Git repository and give --base the full "
                      "commit ID that git rev-parse prints")
    return dict(required=required, reason=reason, changed=changed, checks={}, admission=False, next=step[required])
