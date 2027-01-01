"""Restrict the public repository's short CI path to plain prose in known guides."""
import difflib
import os
import sys
from pathlib import Path
import posixpath
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PROSE = {"README.md", "CHANGELOG.md", "ATTRIBUTION.md", "SOURCES.md"}
GUIDES = {"references/" + n + ".md" for n in ("admission", "plan", "workflow", "preflight", "delivery")}
OID = re.compile(r"[0-9a-f]{40}")


def prose_only(before, after):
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
    if len(old) + len(new) > 20000:
        return False
    for op, i, j, a, b in difflib.SequenceMatcher(None, old, new).get_opcodes():
        if op == "equal":
            continue
        for fenced, line in old[i:j] + new[a:b]:
            if fenced or not re.fullmatch(r"""[A-Za-z][\w .,!?'"’()-]{0,499}""", line):
                return False
            if re.search(r"(?i)\b(git|python[0-9.]*|loomix|gh|node|bash|pip|pwsh|npm|pnpm|npx|yarn|"
                         r"skip|omit|ignore|bypass|exclude|drop|disable|remove|allow|require|mandatory|review|"
                         r"test[s]?|mutation[s]?|detectors?|gate[s]?|checks?|qualify|evidence|admission|"
                         r"deploy|publish|install|push|approve|run|permissions?|authorization|must|never)\b", line):
                return False
    return True


def git(*args):
    return subprocess.check_output(
        ["git", "--no-replace-objects", *args], cwd=ROOT, timeout=10, stderr=subprocess.DEVNULL
    )


def short(base):
    if not OID.fullmatch(base) or not base.strip("0"):
        return False
    # Unavailable history, path changes, renames, links and mode changes use full CI.
    raw = git("diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--raw", "-z", base, "HEAD", "--")
    parts = raw.split(b"\0")
    if len(parts) < 3 or len(parts) % 2 != 1 or parts[-1]:
        return False
    for header, name in zip(parts[::2], parts[1::2]):
        if not header.startswith(b":100644 100644 ") or not header.endswith(b" M"):
            return False
        path = name.decode("ascii")
        if path not in PROSE | GUIDES:
            return False
        before = git("show", base + ":" + path)
        after = git("show", "HEAD:" + path)
        if max(len(before), len(after)) > 256000 or not prose_only(before.decode(), after.decode()):
            return False
    return True


def check_guides():
    tracked = set(git("ls-files", "-z").decode().split("\0"))
    for path in sorted(PROSE | GUIDES):
        text = (ROOT / path).read_text(encoding="utf8")
        if not text.strip() or path not in tracked:
            raise ValueError("Missing distributed guide " + path)
        for target in re.findall(r"\]\(([^)\s]+)\)", text):
            name = target.split("#")[0]
            relative = posixpath.normpath(posixpath.join(posixpath.dirname(path), name))
            if name and ":" not in name and relative not in tracked:
                raise ValueError("Check a relative link in " + path)


if __name__ == "__main__":
    check_guides()
    try:
        editorial = short(os.environ.get("BASE_SHA", ""))
    except (OSError, UnicodeError, subprocess.SubprocessError):
        editorial = False
    if editorial:
        for suite in ("test_sources.py", "test_guide.py"):
            subprocess.run([sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "tests", "-p", suite],
                           cwd=ROOT, check=True, stdout=sys.stderr)
    print("full=" + ("false" if editorial else "true"))
