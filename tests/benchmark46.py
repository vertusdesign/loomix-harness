"""Exercise the example through real CLI gates. Review data is simulated only in a temporary fixture."""

from pathlib import Path
import json
import os
import shutil
import statistics
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_preflight
from freeze_fixture import freeze
import workspace as ws


class Example(test_preflight.Fixture):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        home = base / "home"
        home.mkdir()
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("LOOMIX_RUNNER_STATE_DIR", None)
        environment = patch.object(Path, "home", return_value=home)
        environment.start()
        self.addCleanup(environment.stop)
        self.root = base / "fixture"
        shutil.copytree(ws.HOME / "tutorial/precision", self.root)
        self.cli("init", "--goal", "Render a glyph")
        self.cfg = ws.read(self.root, "policy.json")
        self.store()

    def trial(self, number, mode):
        if number:
            self.cli(
                "admit",
                "reopen",
                "--cause",
                "requirement",
                "--reason",
                "Exercise a new approved foreground.",
            )
            path = self.root / "card.py"
            before, after = (b"142230", b"004080") if number % 2 else (b"004080", b"142230")
            source = path.read_bytes()
            self.assertEqual(source.count(before), 1)
            path.write_bytes(source.replace(before, after))
        plan = self.cli("plan")
        self.assertFalse(plan["missing"])
        freeze(self.cli, plan)
        start = time.perf_counter()
        result = self.cli("qualify", "--trust", plan["candidate"], "--reason", mode)
        elapsed = time.perf_counter() - start
        self.cli("seal")
        self.cli("verify")
        selection = result["execution"]["cases"]["glyph"]
        self.assertEqual(len(selection), 1 if mode == "fix" else 3)
        self.assertEqual(result["checks"]["glyph"], dict(passed=3, failed=0, skipped=0))
        self.assertIn("title", result["execution"]["renders"]["pixel"])
        return dict(mode=mode, seconds=round(elapsed, 4), fresh=len(selection), render=True)


def main():
    example = Example()
    example.setUp()
    try:
        example.trial(0, "first")
        modes = ("fix", "regression", "regression", "fix") * 2
        trials = [example.trial(i + 1, mode) for i, mode in enumerate(modes)]
        medians = {
            mode: statistics.median(t["seconds"] for t in trials if t["mode"] == mode)
            for mode in set(modes)
        }
        print(json.dumps(dict(trials=trials, median_seconds=medians), indent=2))
    finally:
        example.doCleanups()


if __name__ == "__main__":
    main()
