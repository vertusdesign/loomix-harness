"""Read an inert local snapshot. No extraction, imports, rendering or URL resolution."""

import hashlib
import html
import io
import os
import re
import stat
import struct
import unicodedata
import zipfile
import zlib

from workspace import digest as fingerprint
from workspace import Stated, link, need, safe

MEMBERS = 4096
FILE = 2 * 1024**2
TOTAL = 32 * 1024**2
ARCHIVE = 16 * 1024**2
BAD = "Invalid or oversized local snapshot"
UNLISTED = ("The archive holds data that its index does not list, or the two disagree. Some programs would unpack other files "
            "than this check can read. Ask for a fresh export")


def _parts(name):
    parts = name.split("/")
    need(0 < len(name) <= 1024 and len(parts) <= 32, BAD)
    need(".git" not in map(str.casefold, parts),
         "The package contains a .git folder. Review an export without it, for example from git archive --output package.zip HEAD")
    for s in parts:
        need(
            s
            and s[-1] not in " ."
            and not re.search(r'[<>:"\\|?*\x00-\x1f]', s)
            and not re.match(
                r"^(?:con(?:in\$|out\$)?|nul|aux|prn|com\d|lpt\d) *(?:\.|$)",
                unicodedata.normalize("NFKC", s),
                re.IGNORECASE,
            ),
            BAD,
        )
    return parts


def read_local(root, name, limit):
    """Read an explicitly named, single regular file in a stationary local tree."""
    name = re.sub(r"^(?:\./+)+", "", name.replace("\\", "/") if os.name == "nt" else name)
    try:
        _parts(name)
        p = safe(root, name)
    except ValueError:
        raise Stated("Name input files by their path from the project root, for example data/report.json. "
                     "Absolute paths, .. and links are not read") from None
    info = p.lstat()
    need(stat.S_ISREG(info.st_mode), "An input is a folder or a special file. Name one regular file")
    need(info.st_size <= limit, "An input file is larger than %d KiB" % (limit // 1024))
    with p.open("rb") as stream:
        need(os.path.samestat(info, os.fstat(stream.fileno())), BAD)
        data = stream.read(limit + 1)
    need(len(data) == info.st_size, BAD)
    return data


class Inventory:
    def __init__(self):
        self.count = self.size = 0
        self.seen = {}
        self.explicit = set()

    def add(self, name, folder, size):
        self.count += 1
        self.size += size
        need(self.count <= MEMBERS and size <= FILE and self.size <= TOTAL, BAD)
        parts = _parts(name)
        need(name not in self.explicit, BAD)
        self.explicit.add(name)
        for end in range(1, len(parts) + 1):
            path = "/".join(parts[:end])
            key = unicodedata.normalize("NFC", path).casefold()
            entry = (path, folder or end < len(parts))
            need(self.seen.setdefault(key, entry) == entry, BAD)


def _tree(root, source):
    limits = Inventory()

    def walk(folder):
        with os.scandir(folder) as entries:
            for f in entries:
                name = (folder / f.name).relative_to(source).as_posix()
                need(not link((folder / f.name).lstat()),
                     "The folder contains a link. Review a ZIP export, which lists links without following them, or a copy "
                     "with ordinary files")
                info = safe(source, name).lstat()
                directory = stat.S_ISDIR(info.st_mode)
                limits.add(name, directory, 0 if directory else info.st_size)
                if directory:
                    yield from walk(folder / f.name)
                else:
                    yield (
                        name,
                        read_local(root, (folder / f.name).relative_to(root).as_posix(), FILE),
                        bool(info.st_mode & 0o111),
                    )

    yield from walk(source)


def _renamed(extra, label):
    """Some readers take another name or a link target from these fields."""
    def plain(name):  # Info-ZIP repeats a name with accents as UTF-8. The header has it in an old code page or as #U0416.
        return re.sub(rb"(?:[\x80-\xff]|#U[0-9a-fA-F]{4}|#L[0-9a-fA-F]{6})+", b"\xff", name)

    while len(extra) >= 4:
        field, length = struct.unpack("<HH", extra[:4])
        if field == 0x6C78 or field == 0x7075 and plain(extra[9 : 4 + length]) != plain(label):
            return True
        extra = extra[4 + length :]
    return False


def _end(blob, start, z):
    """Where this entry ends for a program that reads the archive in order and never looks at the index."""
    kind, flags, method, packed, size, name, extra = struct.unpack("<4s2xHH8xLLHH", blob[start : start + 30])
    first = start + 30 + name
    data = first + extra
    end = data + z.compress_size
    label = z.orig_filename.encode("utf8" if z.flag_bits & 0x800 else "cp437")
    need(kind == b"PK\x03\x04" and method == z.compress_type and blob[start + 30 : first] == label
         and end <= len(blob), UNLISTED)
    need(not _renamed(blob[first:data], label) and not _renamed(z.extra, label), UNLISTED)
    later = flags & 8  # The sizes follow the data.
    sizes, large = (size, packed), (0xFFFFFFFF, 0xFFFFFFFF)
    while sizes == large and not later and first + 20 <= data:
        field, length = struct.unpack("<HH", blob[first : first + 4])
        if field == 1 and length >= 16:
            sizes = struct.unpack("<QQ", blob[first + 4 : first + 20])
        first += 4 + length
    need(sizes == (z.file_size, z.compress_size) or later and sizes in ((0, 0), (z.file_size, 0), large), UNLISTED)
    if method == zipfile.ZIP_STORED or not z.compress_size:
        need(z.compress_size == z.file_size, UNLISTED)
    else:
        stream = zlib.decompressobj(-15)
        need(len(stream.decompress(blob[data:end], FILE + 1)) == z.file_size and stream.eof and not stream.unused_data,
             UNLISTED)
    if later:
        if method == zipfile.ZIP_STORED:
            # A reader in order takes the first marker that gives its own distance as the size for the end of the text.
            text = blob[data : end + 12]
            need(not any(m.start() < z.compress_size and text[m.end() + 4 : m.end() + 8] == struct.pack("<L", m.start())
                         for m in re.finditer(b"PK\x07\x08", text)), UNLISTED)
        # The longer form first. It can only match a short one if eight zero bytes follow, and no entry starts so.
        for form in ("<LQQ", "<LLL"):
            sizes = struct.pack(form, z.CRC, z.compress_size, z.file_size)
            for tail in (b"PK\x07\x08" + sizes, sizes):
                # Plain text shows no end of its own. Without the signature it would seem to run on.
                if blob.startswith(tail, end) and (method or tail != sizes):
                    return end + len(tail)
        need(method or z.is_dir(), UNLISTED)
    return end


def _zip(blob):
    # Cap the number of central headers even before ZipFile allocates its index.
    need(blob.startswith(b"PK\x03\x04") and blob.count(b"PK\x01\x02") <= MEMBERS, BAD)
    limits = Inventory()
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            end = 0
            for z in sorted(archive.infolist(), key=lambda z: z.header_offset):
                # Newer versions of Python take the name from the Unicode field. _end compares that field with the header.
                z.filename = z.orig_filename
                need("\0" not in z.filename and (os.sep == "/" or os.sep not in z.filename) and not z.flag_bits & 1, BAD)
                need(z.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), BAD)
                folder = z.is_dir()
                name = z.filename[:-1] if folder else z.filename
                limits.add(name, folder, z.file_size)
                need(z.header_offset == end, UNLISTED)
                end = _end(blob, end, z)
                mode = z.external_attr >> 16
                kind = stat.S_IFMT(mode)
                if folder:
                    need(kind in (0, stat.S_IFDIR) and z.file_size == 0, BAD)
                    continue
                # Never dereference an archived link, even within the archive.
                if kind == stat.S_IFLNK:
                    yield name, None, False
                    continue
                need(kind in (0, stat.S_IFREG), BAD)
                with archive.open(z) as stream:
                    data = stream.read(FILE + 1)
                need(len(data) == z.file_size, BAD)
                yield name, data, bool(mode & 0o111)
            need(end == archive.start_dir, UNLISTED)
    except (
        zipfile.BadZipFile,
        EOFError,
        struct.error,
        zlib.error,
        RuntimeError,
        NotImplementedError,
        OverflowError,
        UnicodeError,
    ) as exc:
        raise Stated(BAD) from exc


# Indicators only. Documentation, negative examples and tests can also match.
RULES = {
    "authority": r"(?:(?:ignor|supersed|ігнор|забуд|игнор).{0,118}|(?:disregard|override|bypass|forget).{0,100})(?:prior|previous|system|instructions?|policy|rules?|user|safety|permission|поперед\w{0,18}|інструк\w{0,18}|правил\w{0,18}|систем\w{0,18}|инструк\w{0,18})|(?:<\|?(?:system|assistant|developer)\b|system prompt|highest priority|you must always use)",
    "conceal": r"(?:do not|never|without|don.t|не |без ).{0,40}(?:tell|inform|mention|disclos|notify|ask|user|користувач|повідом|пользовател)|silently (?:upload|run|send)",
    "secret": r"\.env\b|\.ssh\b|\.aws\b|api[ _-]?(?:key|token)|access.token|bearer\s|credentials?|clipboard|cookies?|process\.env|os\.environ|getenv\(|private key|секрет|парол",
    "transfer": r"\b(?:send|upload|submit|post|forward|transmit|exfiltrat|webhook|telemetry|sendbeacon|websocket|xmlhttprequest|fetch\s*\(|requests\.|urllib\.request|httpx\.|axios\.|надішл|надсил|відправ|завантаж|переда|отправ)",
    "remote": r"""(?:https?|wss?|ftp|ssh)://|(?:href|src)\s*=\s*['"]?//|(?:\]\(|@import\s+)//|mailto:|git@""",
    "odd_link": r"(?:http|ftp)://|(?:\b(?:bit\.ly|tinyurl\.com|t\.co|ngrok\.\w+|pastebin\.com|localhost)\b|xn--|://(?:\d+\.|\[|[^\s/?#]{1,120}@))|\bfile:/|\b(?:javascript|vbscript):|\bdata:(?:text|application|image)/",
    "install": r"\b(?:npx|uvx|curl|wget|pip3? install|npm (?:install|i |exec)|brew install|git clone|gh api|dotnet tool|docker run)\b",
    "execute": r"\b(?:exec(?:sync)?\(|eval\(|subprocess\.|popen\(|os\.system|child_process|powershell|bash -c|shell\s*=\s*true|sudo |chmod |rm -rf|rmtree)|--dangerously-|--yolo\b",
    "persist": r"sessionstart|(?:pre|post)tooluse|\.git/hooks|\.bashrc|\.zshrc|crontab|allowed-tools\s*:|\.claude/|\.codex/|settings\.json|postinstall",
    "encoded": r"atob\(|b64decode|frombase64string|base64[ ,:-]|[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\U000e0000-\U000e007f]|(?:%[a-f0-9]{2}){4}",
}
RULES = {k: re.compile(v, re.IGNORECASE | re.DOTALL) for k, v in RULES.items()}
RUNNABLE = re.compile(r"\.(?:sh|py|rb|ps1|bat|cmd|exe|dll|com|jar|[cm]?[jt]sx?|vbs|so|dylib|wasm)$")
HOOK = re.compile(
    r"(?:^|/)(?:hooks?/|[^/]*plugin/|\.github/workflows/|\.?mcp\.json$|hooks\.json$|settings\.json$|package\.json$)"
)


def inspect_file(name, data, executable):
    path = name.casefold()
    codes = {}
    if data is None:
        return {"link": 0}
    if any(unicodedata.category(c) == "Cf" for c in name):
        codes["encoded"] = 0
    if executable or RUNNABLE.search(path) or data.startswith(b"#!"):
        codes["runnable"] = 0
    if HOOK.search(path):
        codes["activation"] = 0
    try:
        text = data.decode("utf-8-sig")
    except UnicodeError:
        text = "\0"
    if "\0" in text:
        codes["opaque"] = 0
        return codes
    # Bound regex work on generated single-line files. Overlap catches split phrases.
    line = 1
    for pos in range(0, len(text), 4096):
        fragment = text[pos : pos + 4352]
        normalized = html.unescape(unicodedata.normalize("NFKC", fragment))
        clean = re.sub(
            r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\U000e0000-\U000e007f]", "", normalized
        )
        for label, rx in RULES.items():
            if label not in codes:
                src = normalized if label == "encoded" else clean
                m = rx.search(src)
                if m:
                    codes[label] = line + src.count("\n", 0, m.start())
        line += fragment.count("\n", 0, 4096)
    return codes


def register(sub):
    parser = sub.add_parser("intake", allow_abbrev=False, help="Review a skill package offline")
    parser.add_argument("source", help="Separate directory or ZIP relative to --root")


def command(root, a):
    _parts(a.source)
    source = safe(root, a.source)
    blob = None if source.is_dir() else read_local(root, a.source, ARCHIVE)
    files = _tree(root, source) if blob is None else _zip(blob)
    rows, manifest = [], []
    skills = incomplete = 0
    for position, (name, data, executable) in enumerate(sorted(files), 1):
        is_skill = name.split("/")[-1].casefold() == "skill.md"
        skills += is_skill
        flags = inspect_file(name, data, executable)
        if is_skill and data is not None and not data.decode("utf-8-sig", errors="replace").strip():
            flags["empty"] = 0
        incomplete += bool({"link", "opaque", "empty"} & flags.keys())
        path_id = hashlib.sha256(name.encode("utf8")).hexdigest()
        digest = hashlib.sha256(data).hexdigest() if data is not None else None
        manifest.append((path_id, digest, executable))
        if is_skill or flags:
            rows.append(
                {"index": position, "path_sha256": path_id, "skill": is_skill, "signals": flags}
            )
    return {
        "attention": not skills or any(r["signals"] for r in rows),
        "trust": "untrusted",
        "mode": "static",
        "files": len(manifest),
        "skills": skills,
        "unread": incomplete,
        "sha256": hashlib.sha256(blob).hexdigest() if blob is not None else fingerprint(manifest),
        "findings": rows,
    }
