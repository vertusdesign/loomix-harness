"""Synthetic voice manifests and in-memory PCM fixtures. No speaker or service required."""

from argparse import Namespace
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import motion
import voice
import workspace


class Voice(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.data = workspace.parse((ROOT / "examples/voice.json").read_text("utf8"))
        self.scenes = self.data["scenes"]
        self.first = self.scenes[0]["lines"]["fr"]
        self.file = self.root / "local.json"

    def check(self, baseline=None):
        self.file.write_bytes(workspace.raw(self.data))
        if baseline is not None:
            (self.root / "prior.json").write_bytes(workspace.raw(baseline))
        return voice.command(self.root, Namespace(input="local.json", baseline="prior.json" if baseline else None))

    def audio(self):
        self.data["mode"] = "recorded"
        for i, scene in enumerate(self.scenes):
            for loc, line in scene["lines"].items():
                line["wav"] = f"private-{i}-{loc}.wav"
                (self.root / line["wav"]).write_bytes(motion._wav(8000, 1, bytes(32000)))
        return self.root / self.first["wav"]

    def cli(self, status):
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", str(ROOT / "scripts/loomix.py"),
             "--root", str(self.root), "voice", "--input", "local.json"],
            cwd=self.root, timeout=20, capture_output=True,
        )
        self.assertEqual(result.returncode, status, result.stderr)
        for private in (b"Prochain", b"demo-fr", b"station", b"private", b"Traceback"):
            self.assertNotIn(private, result.stdout + result.stderr)
        return json.loads(result.stdout) if result.stdout else None

    def test_cli_plan_attention_and_redacted_errors(self):
        self.file.write_bytes(workspace.raw(self.data))
        result = self.cli(0)
        self.assertFalse(result["attention"] or result["authorizes_action"])
        self.assertTrue(all(row["duration_ms"] is None for row in result["lines"]))
        self.assertEqual(len(result["lines"]), 4)
        del self.first["review"]["consent"]
        self.file.write_bytes(workspace.raw(self.data))
        self.assertEqual(self.cli(1)["counts"], {"review_consent": 1})
        self.first["api_key"] = "private"
        self.file.write_bytes(workspace.raw(self.data))
        self.assertIsNone(self.cli(2))
        self.assertEqual(list(self.root.iterdir()), [self.file])

    def test_locale_approval_pronunciation_and_caption_checks(self):
        del self.scenes[1]["lines"]["en"]
        self.first.update(review={}, pronunciation={"Lyon": None, "Paris": "pa.ʁi"})
        self.first["caption"].update(text="Old line", end_ms=2150)
        result = self.check()
        self.assertEqual(result["counts"], dict(
            missing_locale=1, review_consent=1, review_material_rights=1, review_voice_rights=1,
            review_script=1, term_absent=1, pronunciation_pending=1, caption_text=1,
            caption_outside_scene=1, caption_collision=1,
        ))
        self.assertFalse(result["authorizes_action"])
        self.assertNotIn("Paris", json.dumps(result))
        self.assertEqual(result["findings"][-1]["overlap_ms"], 150)

    def test_recorded_duration_overrun_and_collision_are_local_to_one_language(self):
        wav = self.audio()
        blob = motion._wav(8000, 2, bytes(3200 * 8 * 4))
        wav.write_bytes(blob)
        with patch("socket.socket", side_effect=AssertionError), patch("subprocess.Popen", side_effect=AssertionError):
            result = self.check()
        self.assertTrue(result["attention"])
        self.assertFalse(result["authorizes_action"])
        self.assertNotIn("private", json.dumps(result))
        self.assertEqual(wav.read_bytes(), blob)
        self.assertEqual(result["lines"][1]["duration_ms"], 3200)
        self.assertEqual(result["findings"], [
            dict(scene=1, locale=2, issue="caption_short", overrun_ms=1200),
            dict(scene=1, locale=2, issue="scene_overrun", overrun_ms=1200,
                 options=["Shorten and reapprove the line", "Extend the shot and retime later cues"]),
            dict(scene=1, locale=2, issue="speech_collision", other_scene=2, overlap_ms=1200),
        ])

    def test_exact_boundary_fractional_frame_and_missing_take(self):
        wav = self.audio()
        self.assertFalse(self.check()["attention"])
        wav.write_bytes(motion._wav(44100, 1, bytes(88201 * 2)))
        self.assertEqual(self.check()["findings"][0]["overrun_ms"], 1)
        del self.first["wav"]
        self.assertEqual(self.check()["counts"], {"missing_recording": 1})

    def test_same_path_same_length_substitution_then_multiple_crossed_boundaries(self):
        for i in (2, 3, 4):
            scene = deepcopy(self.scenes[-1])
            scene.update(id=f"extra{i}", start_ms=2000*i, end_ms=2000*(i+1))
            for line in scene["lines"].values():
                line["caption"].update(start_ms=scene["start_ms"], end_ms=scene["end_ms"])
            self.scenes.append(scene)
        self.audio()
        baseline = self.check()

        def review():
            report = self.check(baseline)
            self.assertTrue(all(row["review"] == "unchanged" for row in report["lines"][::2]))
            return [row["review"] for row in report["lines"][1::2]]

        self.assertEqual(review(), ["unchanged"] * 5)
        path = self.root / self.scenes[1]["lines"]["fr"]["wav"]
        path.write_bytes(motion._wav(8000, 1, b"\x01\x00" * 16000))
        self.assertEqual(review(), ["neighbor", "changed", "neighbor", "unchanged", "unchanged"])
        path.write_bytes(motion._wav(8000, 1, bytes(5000 * 16)))
        self.assertEqual(review(), ["neighbor", "changed", "neighbor", "neighbor", "unchanged"])
        self.assertEqual(self.check(baseline)["counts"]["speech_collision"], 2)

    def test_speaker_and_use_require_fresh_rights_review(self):
        report = self.check()
        self.first["use"] = "preview"
        self.assertEqual(self.check(report)["counts"], {"reconfirm_voice_rights": 1})
        report = self.check()
        self.first["use"] = "advertising"
        self.assertEqual(self.check(report)["counts"], {"reconfirm_voice_rights": 1})
        self.first["use"] = "preview"
        self.first["voice"] = "new-speaker"
        changed = self.check(report)
        self.assertTrue(changed["attention"])
        self.assertFalse(changed["authorizes_action"])
        self.assertEqual(changed["counts"], {"reconfirm_voice_rights": 1})
        self.assertNotIn("new-speaker", json.dumps(changed))
        for row in report["lines"]:
            row.pop("rights_scope")
        self.assertEqual(self.check(report)["counts"], {"reconfirm_voice_rights": 1})

    def test_baseline_cannot_suppress_checks_or_cross_a_layout_change(self):
        report = self.check()
        self.first["pronunciation"]["Lyon"] = None
        self.assertEqual(self.check(report)["counts"], {"pronunciation_pending": 1})
        self.first["pronunciation"]["Lyon"] = "updated"
        self.assertEqual(self.check(report)["lines"][1]["review"], "changed")
        self.data["locales"].reverse()
        self.assertTrue(all(row["review"] == "full" for row in self.check(report)["lines"]))
        for item in (dict(report, authorizes_action=True), dict(report, attention=True),
                     dict(report, lines=report["lines"][:-1]),
                     dict(report, lines=report["lines"] * 2), dict(report, unexpected="private")):
            with self.assertRaisesRegex(ValueError, voice.INVALID):
                self.check(item)

    def test_unsafe_files_corruption_and_cumulative_limit(self):
        path = self.audio()
        with patch.object(voice, "MAX_AUDIO", path.stat().st_size * 3):
            with self.assertRaises(ValueError):
                self.check()
        path.write_bytes(path.read_bytes()[:-1])
        with self.assertRaises(ValueError):
            self.check()
        for bad in ("../private.wav", ".git/a.wav", "https://example.invalid/a.wav", "nul.wav",
                    "C:/a.wav", "//host/a.wav", "a.mp3", [], False):
            self.first["wav"] = bad
            with self.assertRaisesRegex(ValueError, voice.INVALID):
                self.check()

    def test_typographic_spaces_in_script_and_caption(self):
        for row in (self.first, self.first["caption"]):
            key = "script" if row is self.first else "text"
            row[key] = row[key].replace(" ", "\u00a0", 1)
            self.assertIn("\u00a0", row[key])
        self.assertFalse(self.check()["attention"])
        self.first["script"] = self.first["caption"]["text"] = "Lyon\u2028Paris"
        with self.assertRaisesRegex(ValueError, voice.INVALID):
            self.check()

    def test_schema_and_bounded_json(self):
        for row, key, value in (
            (self.data, "schema", True), (self.data, "locales", ["en", "EN"]),
            (self.data, "mode", "synthesize"), (self.first, "voice", None),
            (self.first, "wav", "a.wav"), (self.first, "script", "\u200d"),
            (self.first["review"], "consent", True), (self.first["caption"], "end_ms", 2.0),
            (self.scenes[1], "id", "station"), (self.scenes[1], "start_ms", 1950),
            (self.first, "pronunciation", {"é": "a", "e\u0301": "b"}),
        ):
            old = row.copy()
            row[key] = value
            with self.assertRaisesRegex(ValueError, voice.INVALID):
                self.check()
            row.clear()
            row.update(old)
        for blob in (b'{"a":1,"a":2}', b"NaN", b"[" * 2048, b" " * (voice.LIMIT + 1)):
            self.file.write_bytes(blob)
            with self.assertRaisesRegex(ValueError, voice.INVALID):
                voice.command(self.root, Namespace(input="local.json"))
