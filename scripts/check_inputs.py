"""Bind adapter results to local execution inputs without exporting their values."""

import os
from fnmatch import fnmatch
from pathlib import Path
import re
import secrets
import stat
import sys

import workspace as ws

DEFAULTS = ("SDKROOT DEVELOPER_DIR TOOLCHAINS MACOSX_DEPLOYMENT_TARGET IPHONEOS_DEPLOYMENT_TARGET "
            "WATCHOS_DEPLOYMENT_TARGET SWIFT_EXEC ANDROID_HOME ANDROID_SDK_ROOT ANDROID_NDK_HOME "
            "JAVA_HOME JDK_HOME GRADLE_USER_HOME VIRTUAL_ENV PYTHONHOME PYTHONPATH NODE_PATH "
            "WindowsSdkDir WindowsSDKVersion VCToolsInstallDir TARGET PLATFORM_NAME ARCHS "
            "LANG LC_ALL LC_CTYPE TZ").split()
# LITE and the managed cycle run different checks, so each remembers its own environment.
RECORD, LITE_RECORD = ws.CACHE + "inputs.json", ws.CACHE + "lite-inputs.json"
PRIVATE = re.compile("SECRET|TOKEN|PASS|CREDENTIAL|COOKIE|AUTH|BEARER|PRIVATE|KEY|PROXY|DSN|URL", re.I)
ERROR = "Check project check_inputs names, non-secret variables, tool names and relative input paths"


def discovery(root, cfg, files, exclusions, *, selected=None):
    """Discovery reads the filesystem, including files absent from the reviewed inventory."""
    if selected is None:
        commands = [c["argv"] for c in cfg["checks"] + cfg.get("preflight", {}).get("adapters", [])]
    else:
        local = {c["id"]: c["argv"] for c in cfg["checks"]}
        local.update(cfg.get("lite", {}).get("checks", {}))
        commands = [local[name] for name in selected]
    for argv in commands:
        adapter = ws.HOME / "scripts/adapter.py"
        index = next((i for i, arg in enumerate(argv) if arg.lower().endswith("adapter.py")
                      and Path(arg.replace("{loom}", str(ws.HOME))) == adapter), None)
        if index is None:
            continue
        args = argv[index + 1:]
        if args[:2] == ["junit", "--expected-cases"]:
            ws.need(len(args) > 2 and Path(args[2]).as_posix() in files,
                    "Keep the expected case inventory in the reviewed candidate")
        if args[:1] != ["unittest"]:
            continue
        import argparse
        parser = argparse.ArgumentParser(allow_abbrev=False, add_help=False, exit_on_error=False)
        parser.add_argument("--start", action="append")
        parser.add_argument("--pattern", action="append")
        parser.add_argument("--top", action="append")
        try:
            options, extra = parser.parse_known_args(args[1:])
        except argparse.ArgumentError:
            raise ValueError("Check unittest discovery arguments") from None
        ws.need(not extra and len(options.start or []) == 1 and len(options.pattern or []) <= 1
                and len(options.top or []) <= 1,
                "Check unittest discovery arguments")
        folder = Path(options.start[0])
        pattern = (options.pattern or ["test*.py"])[0]
        ws.need(not folder.anchor and ".." not in folder.parts, "Keep unittest discovery in the checkout")
        start = root / folder
        ws.need(not folder.parts or any(f.startswith(folder.as_posix() + "/") for f in files),
                "Include the unittest discovery directory in the candidate")
        for name in exclusions:
            path = root / name
            if path == start or path in start.parents:
                raise ValueError("Include the unittest discovery directory in the candidate")
            if start not in path.parents:
                continue
            _check_omission(path, pattern)


def _check_omission(path, pattern):
    """Inspect names only and never traverse links, peer checkouts or private state."""
    error = "Ignored input under unittest discovery. Move it out or include it in the candidate"
    info = path.lstat()
    ws.need(not ws.link(info), error)
    if stat.S_ISDIR(info.st_mode):
        ws.need(path.name.casefold() not in (".git", ".loom") and not os.path.lexists(path / ".git"), error)
        for child in path.iterdir():
            _check_omission(child, pattern)
    else:
        # -B suppresses writes, but a standalone .pyc can still supply the module.
        suffix = path.suffix.casefold()
        executable = suffix in {".py", ".pyd", ".so"} or (
            suffix == ".pyc" and path.parent.name.casefold() != "__pycache__")
        ws.need(not fnmatch(path.name, pattern) and not executable, error)


def commands(cfg):
    return {c["id"]: c["argv"][0] for c in cfg["checks"] + cfg["models"]
            + cfg.get("preflight", {}).get("adapters", [])}


def validate(cfg):
    spec = cfg["check_inputs"]
    names = commands(cfg).keys() | cfg.get("lite", {}).get("checks", {}).keys()
    ws.need(type(spec) is dict and spec.keys() <= names, ERROR)
    for group in spec.values():
        ws.need(type(group) is dict and group.keys() <= {"variables", "tools", "files"}, ERROR)
        for key, values in group.items():
            ws.need(type(values) is list and len(values) <= 32
                    and all(type(v) is str and 0 < len(v) <= 240 for v in values)
                    and len(set(values)) == len(values), ERROR)
            for v in values:
                if key == "variables":
                    ws.need(re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*", v) and not PRIVATE.search(v), ERROR)
                elif key == "tools":
                    ws.need(re.fullmatch(r"[\w][\w.+-]*", v), ERROR)
                else:
                    ws.need(all(re.fullmatch(r"[\w.+ -]+", part) and not part.endswith((" ", "."))
                                for part in v.split("/")) and not v.casefold().startswith((".git/", ".loom/")), ERROR)


def _program(root, value):
    value = sys.executable if value == "{python}" else value.replace("{loom}", str(ws.HOME))
    ws.need(not value.startswith(("//", "\\\\")) and "\0" not in value, "Use a local executable")
    path = Path(value)
    ws.need(not path.drive or path.is_absolute(), "Use a local executable with an unambiguous path")
    if not path.is_absolute():
        if "/" in value or "\\" in value:
            path = ws.safe(root, value.replace("\\", "/").removeprefix("./"))
        else:
            # Resolve against the trusted host path, never an implicit current directory.
            for directory in os.get_exec_path():
                if Path(directory).is_absolute() and not directory.startswith(("//", "\\\\")):
                    choices = [value]
                    if os.name == "nt" and not value.lower().endswith(".exe"):
                        choices = [value + ".exe", value]
                    for item in choices:
                        candidate = Path(directory) / item
                        if candidate.is_file() and os.access(candidate, os.X_OK):
                            return candidate
            return None
    return path if path.is_file() and os.access(path, os.X_OK) else None


def launcher(root, value):
    path = _program(root, value)
    ws.need(path and not str(path).rstrip(" .").lower().endswith((".bat", ".cmd")),
            "Missing or unsupported adapter executable")
    return str(path)


def measure(root, cfg, checks=None, *, local=False, parts=None):
    """One transient snapshot. Never memoize inputs between planning and execution."""
    adapters = commands(cfg)
    selected = sorted(adapters if checks is None else checks)
    extra = cfg.get("lite", {}).get("checks", {})
    cache = {}

    def identity(path):
        if path is None:
            return None
        if path not in cache:
            target = path.resolve(strict=True)
            info = target.stat()
            ws.need(stat.S_ISREG(info.st_mode) and info.st_size <= 512 * 1024**2,
                    "Use a regular local tool or input up to 512 MiB")
            cache[path] = ws.digest([str(path), str(target), info.st_mode, ws.checksum(target)])
        return cache[path]

    host = (list(sys.getwindowsversion()[:3]) if os.name == "nt" else
            [os.uname().release, os.uname().machine] if hasattr(os, "uname") else None)
    common = ws.digest([sys.platform, sys.version, os.name, host, identity(Path(sys.executable)),
                        [os.environ.get(k) for k in DEFAULTS]])
    if parts is not None:
        parts.update({"Python": [sys.version, identity(Path(sys.executable))], "operating system": host})
        parts.update({k: os.environ.get(k) for k in DEFAULTS})
    result = {}
    node = {c["id"] for c in cfg.get("checks", []) if c["argv"][:5] ==
            ["{python}", "-I", "-B", "{loom}/scripts/adapter.py", "node-test"]}
    for name in selected:
        group = cfg.get("check_inputs", {}).get(name, {})
        env = {k: os.environ.get(k) for k in group.get("variables", [])}
        tools = {k: identity(_program(root, k)) for k in group.get("tools", [])}
        files = {k: identity(ws.safe(root, k)) for k in group.get("files", [])}
        ws.need(None not in env.values() and None not in tools.values(),
                "Missing declared variable or tool for " + name)
        value = extra[name][0] if local and name in extra else adapters[name]
        if name in node:
            tools["node"] = identity(_program(root, "node"))
            env["NODE_OPTIONS"] = os.environ.get("NODE_OPTIONS")
        runner = identity(_program(root, value))
        if parts is not None:
            # An edited file is no difference between two terminals.
            parts.update({**env, **tools, "the program of " + name: runner})
        result[name] = ws.digest([common, runner, env, tools, files])
    return result


def remember(root, cfg, checks=None, *, local=False):
    """Keep salted digests of the inputs, only to name what differs later. No gate reads them."""
    parts, salt, record = {}, secrets.token_hex(16), LITE_RECORD if local else RECORD
    try:
        measure(root, cfg, checks, local=local, parts=parts)
        ws.save(root, record, dict(salt=salt, parts={k: ws.digest([salt, k, v]) for k, v in parts.items()}))
    except (ValueError, OSError):
        ws.safe(root, record).unlink(missing_ok=True)


def drift(root, cfg, checks=None, *, local=False):
    """Names of the variables and tools that differ from the last recorded check of the same kind."""
    parts, record = {}, LITE_RECORD if local else RECORD
    try:
        if not ws.safe(root, record).is_file():
            return []
        old = ws.read(root, record)
        measure(root, cfg, checks, local=local, parts=parts)
        return sorted(k for k in parts.keys() & old["parts"].keys()
                      if ws.digest([old["salt"], k, parts[k]]) != old["parts"][k])
    except (ValueError, OSError, KeyError, TypeError, AttributeError):
        return []


def explain(names):
    """Tests can depend on the environment, so another terminal needs its own check."""
    return ("This terminal differs from the one of the last check: " + ", ".join(names[:5])
            + ". Continue in the original terminal or repeat the check here") if names else ""


def fingerprint(root, cfg, checks):
    return ws.digest(measure(root, cfg, checks, local=True))
