"""Bind adapter results to local execution inputs without exporting their values."""

import os
from pathlib import Path
import re
import stat
import sys

import workspace as ws

DEFAULTS = ("SDKROOT DEVELOPER_DIR TOOLCHAINS MACOSX_DEPLOYMENT_TARGET IPHONEOS_DEPLOYMENT_TARGET "
            "WATCHOS_DEPLOYMENT_TARGET SWIFT_EXEC ANDROID_HOME ANDROID_SDK_ROOT ANDROID_NDK_HOME "
            "JAVA_HOME JDK_HOME GRADLE_USER_HOME VIRTUAL_ENV PYTHONHOME PYTHONPATH NODE_PATH "
            "WindowsSdkDir WindowsSDKVersion VCToolsInstallDir TARGET PLATFORM_NAME ARCHS "
            "LANG LC_ALL LC_CTYPE TZ").split()
PRIVATE = re.compile("SECRET|TOKEN|PASS|CREDENTIAL|COOKIE|AUTH|BEARER|PRIVATE|KEY|PROXY|DSN|URL", re.I)
ERROR = "Check project check_inputs names, non-secret variables, tool names and relative input paths"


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


def measure(root, cfg, checks=None, *, local=False):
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
    result = {}
    for name in selected:
        group = cfg.get("check_inputs", {}).get(name, {})
        env = {k: os.environ.get(k) for k in group.get("variables", [])}
        tools = {k: identity(_program(root, k)) for k in group.get("tools", [])}
        files = {k: identity(ws.safe(root, k)) for k in group.get("files", [])}
        ws.need(None not in env.values() and None not in tools.values(),
                "Missing declared variable or tool for " + name)
        value = extra[name][0] if local and name in extra else adapters[name]
        result[name] = ws.digest([common, identity(_program(root, value)), env, tools, files])
    return result


def fingerprint(root, cfg, checks):
    return ws.digest(measure(root, cfg, checks, local=True))
