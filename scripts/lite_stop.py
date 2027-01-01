"""Optional Claude Code Stop reminder for one explicitly configured project root."""

import json
from pathlib import Path
import subprocess
import sys


def main():
    try:
        event = json.loads(sys.stdin.buffer.read(1024 * 1024))
        if event.get("hook_event_name") != "Stop" or event.get("stop_hook_active"):
            return 0
        root = Path(sys.argv[1]).resolve(strict=True)
        cwd = Path(event["cwd"]).resolve(strict=True)
        if root != cwd and root not in cwd.parents:
            return 0
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import workspace as ws
        if not ws.safe(root, ws.CONFIG).is_file() or "lite" not in ws.read(root, ws.CONFIG):
            return 0
        run = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(ws.HOME / "scripts/loomix.py"),
                              "--root", str(root), "lite", "--gate"], stdin=subprocess.DEVNULL,
                             capture_output=True, timeout=30)
        if run.returncode == 0:
            return 0
        if run.returncode == 1 and json.loads(run.stdout)["status"] in ("missing", "review"):
            print(json.dumps(dict(decision="block", reason=(
                "Inspect loomix lite in this project. Verify the pending change or explain a concrete blocker. "
                "Do not run unreviewed commands. Keep any stronger project checks."))))
            return 0
    except (ValueError, AttributeError, IndexError, KeyError, TypeError, OSError,
            RecursionError, subprocess.SubprocessError):
        pass
    print("Loomix could not confirm local checks. Inspect plan and managed status.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.dont_write_bytecode = True  # As in loomix.py. This hook can start on its own.
    sys.exit(main())
