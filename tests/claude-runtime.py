"""Probe real Claude Code skill loading against an isolated loopback fixture.

Use an absolute path to an authentic Claude Code executable. No account, inference,
project data or personal profile is required. Run separately from unittest discovery.
"""
import http.server
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]


class Capture(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        # Never log prompts, headers or paths. Retain three presence bits only.
        n = int(self.headers.get("Content-Length", "0"))
        if not 0 < n <= 2**20:
            self.send_error(413)
            return
        payload = self.rfile.read(n)
        if self.path.split("?")[0] == "/v1/messages":
            self.server.events.append(tuple(marker in payload for marker in (
                b"Apply automatically in Loomix-bound projects", b"Read AGENTS.md", b"**First use.**")))
        # A rejection deliberately prevents a completion or a tool call.
        self.send_response(400)
        self.end_headers()
        self.wfile.write(b'{"type":"error","error":{"type":"invalid_request_error","message":"local probe"}}')


def probe(executable, base, server):
    home = base / "home"
    project = base / "project"
    project.mkdir()
    for name in (".claude", "Tmp", "Roaming", "Local"):
        (home / name).mkdir(parents=True)
    env = {k: os.environ[k] for k in ("SystemRoot", "ProgramFiles", "ComSpec", "PATHEXT",
                                        "PROCESSOR_ARCHITECTURE", "WINDIR") if k in os.environ}
    path = os.defpath
    if os.name == "nt":
        git = Path(env["ProgramFiles"]) / "Git"
        env["CLAUDE_CODE_GIT_BASH_PATH"] = str(git / "bin/bash.exe")
        path = os.pathsep.join([env["SystemRoot"], str(Path(env["SystemRoot"]) / "System32"),
                                str(git / "cmd"), str(git / "bin")])
    env.update(PATH=path, HOME=str(home), USERPROFILE=str(home), CLAUDE_CONFIG_DIR=str(home / ".claude"),
               APPDATA=str(home / "Roaming"), LOCALAPPDATA=str(home / "Local"), TMP=str(home / "Tmp"),
               TEMP=str(home / "Tmp"), TMPDIR=str(home / "Tmp"), CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
               DISABLE_TELEMETRY="1", DISABLE_ERROR_REPORTING="1", DISABLE_UPDATES="1",
               DISABLE_AUTOUPDATER="1", CLAUDE_CODE_DISABLE_AUTO_MEMORY="1",
               HTTP_PROXY="http://127.0.0.1:1", HTTPS_PROXY="http://127.0.0.1:1",
               NO_PROXY="localhost,127.0.0.1", ANTHROPIC_API_KEY="local-probe-only",
               ANTHROPIC_BASE_URL="http://127.0.0.1:%s" % server.server_port)

    def run(*args):
        return subprocess.run(args, cwd=project, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=35)

    def loom(*args):
        result = run(sys.executable, "-I", "-B", "-X", "utf8", str(ROOT / "scripts/loomix.py"),
                     "--root", str(project), *args)
        if result.returncode:
            raise ValueError("Fixture failed at " + args[0])

    def check(prompt, expected):
        server.events = []
        result = run(str(executable), "-p", prompt, "--tools", "Skill", "--max-turns", "1",
                     "--permission-mode", "dontAsk", "--no-session-persistence", "--strict-mcp-config",
                     "--settings", '{"disableAllHooks":true}')
        if (result.returncode == 0 or not server.events or set(server.events) != {expected}
                or b"local probe" not in result.stdout + result.stderr):
            raise ValueError("Expected local rejection and discovery flags %r. Found %r"
                             % (expected, server.events))

    (project / "source.py").write_bytes(b"pass\n")
    loom("init", "--goal", "Offline client fixture")
    loom("agents", "--agent", "claude", "--apply")
    loom("agents", "--agent", "claude", "--bind", "--apply")
    skill = home / ".claude/skills/loomix-harness"
    if not (skill / "SKILL.md").is_file() or not (project / "CLAUDE.md").is_file():
        raise ValueError("Missing binding")
    check("Offline probe.", (True, True, False))
    check("/loomix-harness offline-probe", (True, True, True))
    # An empty profile must not appear to work because of a cached session.
    skill.rename(base / "removed")
    check("Offline probe.", (False, True, False))
    print("Claude Code read the binding, discovered the skill and expanded it on demand.")


if __name__ == "__main__":
    exe = Path(sys.argv[1])
    if not exe.is_absolute() or not exe.is_file():
        raise SystemExit("Supply an absolute path to the trusted executable")
    with tempfile.TemporaryDirectory() as tmp, http.server.HTTPServer(("127.0.0.1", 0), Capture) as srv:
        worker = threading.Thread(target=srv.serve_forever, daemon=True)
        worker.start()
        try:
            probe(exe, Path(tmp), srv)
        finally:
            srv.shutdown()
            worker.join()
