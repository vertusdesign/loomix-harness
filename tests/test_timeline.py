"""Exercise the offline media validator with synthetic timelines."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


HOME = Path(__file__).resolve().parents[1]


class Timeline(unittest.TestCase):
    def cli(self, text, *options, code=0):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input"
            path.write_bytes(text.encode("utf8"))
            p = subprocess.run([sys.executable, "-I", "-B", str(HOME / "scripts/loomix.py"), "timeline",
                                "--duration", "60", "--input", "input", *options], cwd=folder,
                               capture_output=True, timeout=15)
            self.assertEqual(p.returncode, code, p.stderr)
            self.assertNotIn(b"Traceback", p.stderr)
            self.assertNotIn(b"secret", p.stdout + p.stderr)
            self.assertEqual(list(Path(folder).iterdir()), [path])
            if code != 2:
                return json.loads(p.stdout)

    def test_chapters(self):
        self.assertEqual(self.cli("00:00 A\n00:10 B\n00:50 C")["count"], 3)
        bad = self.cli("00:01\n00:59 B", code=1)
        self.assertEqual({x["issue"] for x in bad["issues"]},
                         {"too-few-chapters", "first-not-zero", "missing-title", "short-chapter"})
        self.cli("00:00 A\n00:10 B\n00:10 C", code=1)
        self.cli("00:00 A\n00:10 B\n01:00 C", code=1)
        for malformed in ("1:61 secret", "0:60:00 A", "00:00.4 Z", ""):
            self.cli(malformed, code=2)

    def test_cuts(self):
        view = self.cli((HOME / "examples/cuts.txt").read_text("utf8"), "--kind", "cuts")
        self.assertEqual(view["remaining_s"], 56.75)
        for bad in ("00:02 00:09\n00:08 00:19", "00:03 00:02", "00:00 01:00", "00:00 01:01"):
            self.cli(bad, "--kind", "cuts", code=1)
        self.cli("00:00 secret", "--kind", "cuts", code=2)

    def test_caption_hints_keep_content_local(self):
        text = ("1\n00:00:00,100 --> 00:00:01,100\nOne two three secret\n\n"
                "2\n00:00:03,100 --> 00:00:04,100\nONE, TWO three\n")
        result = self.cli(text, "--kind", "captions")
        self.assertEqual(result["similar_openings"], [[1, 2]])
        self.assertEqual(result["gap_count"], 1)
        self.cli(text, "--gap", "0", "--kind", "captions", code=2)
        self.cli(text, "--gap", "2", code=2)
