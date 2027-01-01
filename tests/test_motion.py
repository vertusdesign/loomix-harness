"""Portable, offline motion contract. Live rendering has a separate optional browser test."""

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
sys.path.insert(0, str(ROOT / "tests"))
import agents
import motion
import motion_figma
import routing
import test_motion_figma as fixture
import workspace


def example(name="motion"):
    return json.loads((ROOT / "examples" / (name + ".json")).read_text("utf8"))


class Motion(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.project = example()
        self.file = self.root / "project.json"
        self.file.write_bytes(workspace.raw(self.project))

    def cli(self, *args, status=0):
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", str(ROOT / "scripts/loomix.py"),
               "--root", str(self.root), *args]
        p = subprocess.run(cmd, cwd=self.root, timeout=20, capture_output=True)
        self.assertEqual(p.returncode, status, (args, p.stderr))
        self.assertNotIn(b"Traceback", p.stderr)
        return json.loads(p.stdout) if p.stdout else p.stderr

    def run_motion(self, op, *args, **kwargs):
        return self.cli("motion", op, "--input", "project.json", *args, **kwargs)

    def test_routes_are_focused_composable_and_optional(self):
        intents = ["motion-design", "figma-motion", "interactive-presentation",
                   "motion-graphics", "narration-sync", "video-render"]
        for intent in intents:
            result = self.cli("route", intent, "--input", "--read")
            self.assertEqual(result["tools"], ["motion"])
            self.assertEqual(result["use"], ["motion"])
            doc = result["guides"]["motion"]
            self.assertIn("\n## " + routing.FOCUSED[intent][1] + "\n", doc)
            self.assertEqual(doc.count("\n## "), 1)
        pair = self.cli("route", "ui", *intents, "--input", "--read")
        self.assertEqual(pair["tools"].count("motion"), 1)
        self.assertIn("design-system", pair["use"])
        self.assertEqual(pair["guides"]["motion"].count("\n## "), 6)
        self.assertNotIn("motion", self.cli("route", "feature", "--input")["use"])
        self.assertFalse(self.cli("route", "video-render")["tools"])
        self.assertEqual(list(self.root.iterdir()), [self.file])

    def test_examples_and_assets_install_and_render_without_dependencies(self):
        files = agents._source()[0]
        for leaf in ("motion.py", "motion_figma.py", "motion_render.py", "motion_player.js", "motion_player.css"):
            self.assertIn("scripts/" + leaf, files)
        for name in ("motion", "graphics", "spatial"):
            self.assertIn("examples/" + name + ".json", files)
            scene = motion.validate(example(name))
            with patch("socket.getaddrinfo", side_effect=AssertionError), patch("subprocess.run", side_effect=AssertionError):
                page = motion.html(scene)
            self.assertIn("window.loomixSeek", page)
            self.assertIn("prefers-reduced-motion", page)
            self.assertIn("default-src 'none'", page)
            self.assertNotIn("<audio ", page)
            self.assertNotIn("<script src=", page)
            self.assertNotIn("innerHTML", page)

    def test_plan_reports_requirements_without_spend_or_install(self):
        p = self.run_motion("plan", "--target", "batch", "--available", "remotion")
        self.assertFalse(p["authorizes_spend"] or p["launches_services"])
        self.assertEqual(p["frames"], 360)
        self.assertNotIn("Remotion", p["approach"])
        p = self.run_motion("plan", "--target", "batch", "--available", "remotion",
                            "--budget", "approved-service")
        self.assertIn("Remotion", p["approach"])
        self.assertIn("browser", p["requires_confirmation"])
        self.assertFalse(p["authorizes_spend"])
        p = self.run_motion("plan", "--target", "mp4", "--platform", "Android", "--available", "browser")
        self.assertIn("supported-desktop", p["requires_confirmation"])
        p = self.run_motion("plan", "--target", "narration", "--available", "host-voice")
        self.assertIn("local-voice", p["requires_confirmation"])
        p = self.run_motion("plan", "--target", "prototype")
        self.assertIn("Smart Animate", p["approach"])
        self.assertEqual(list(self.root.iterdir()), [self.file])

    def test_text_stays_inert_and_destinations_are_new(self):
        self.project["title"] = '</script><img src=x onerror=alert(1)>'
        self.project["scenes"][0]["title"] = "Годинник 日本語"
        self.file.write_bytes(workspace.raw(self.project))
        path = self.root / "demo.html"
        result = self.run_motion("html", "--output", "demo.html")
        self.assertEqual(result["sha256"], workspace.checksum(path))
        html = path.read_text("utf8")
        self.assertNotIn("<img", html)
        self.assertIn("Годинник 日本語", html)
        for bad in ("demo.html", "../escape.html", ".git/unsafe.html", ".loom/a.html", "a.html:stream",
                    "nul.html", "wrong.js", "other\\new.html"):
            self.run_motion("html", "--output", bad, status=2)
        self.assertEqual(result["sha256"], workspace.checksum(path))
        self.assertEqual(len(list(self.root.iterdir())), 2)

    def test_no_break_spaces_are_text_but_hidden_controls_are_not(self):
        for text in ("Prochain arrêt\u00a0: Lyon.", "5\u202f000 pas", "می\u200cروم", "क्\u200dष"):
            self.assertTrue(workspace.printable(text))
            self.project["captions"][0]["text"] = self.project["title"] = text
            self.assertIn(text, motion.srt(motion.validate(self.project)))
            self.assertIn(text, motion.html(motion.validate(self.project)))
        for text in ("", " ", "\u00a0", "\u200c\u200d", "a\u202eb", "a\u2066b", "a\u200fb", "a\u2028b", "a\u2029b",
                     "a\nb", "a\x85b", "a\tb", "a\u200bb", "a\ufeffb", "a\ud800b"):
            self.assertFalse(workspace.printable(text))
            self.project["title"] = text
            with self.subTest(text=ascii(text)), self.assertRaises(ValueError):
                motion.validate(self.project)

    def test_an_earlier_output_does_not_block_the_next_in_a_bound_project(self):
        (self.root / "system.json").write_bytes((ROOT / "examples/system.json").read_bytes())
        self.cli("init", "--goal", "Demo")
        self.run_motion("html", "--output", "tour.html")
        self.run_motion("captions", "--output", "tour.srt")
        self.assertTrue((self.root / "tour.srt").is_file())
        # Files outside this tool still need a current binding.
        self.assertIn(b"drift", self.cli("system", "--input", "system.json", "--output", "guide.html", status=2))
        self.run_motion("html", "--output", "tour.html", status=2)
        with workspace.lease(self.root):
            self.run_motion("captions", "--output", "late.srt", status=2)
        # A reference to a shared task without its definition means that the owner is unknown.
        (self.root / ".loom/local/relay.json").write_text('{"id":"T1","relay":1}', "utf8")
        self.assertIn(b"relay repair", self.run_motion("captions", "--output", "late.srt", status=2))
        self.assertFalse((self.root / "late.srt").exists() or (self.root / "guide.html").exists())

    def test_native_render_needs_authority_a_verified_frame_and_transferable_tracks(self):
        tools = ["--available", "figma-read", "--available", "figma-export", "--available", "figma-frame"]
        approved = ["--budget", "approved-service"]
        self.file.write_bytes(workspace.raw(example("graphics")))
        def routes(*args):
            return self.run_motion("plan", "--target", "mp4", *args)["routes"]
        self.assertEqual(routes(*tools), ["video-render"])
        self.assertEqual(routes(*tools[:-2], *approved), ["video-render"])
        self.assertEqual(routes(*tools, *approved), ["figma-motion", "video-render"])
        self.file.write_bytes(workspace.raw(example("spatial")))
        self.assertEqual(routes(*tools, *approved), ["video-render"])
        result = self.run_motion("plan", "--target", "figma", *tools)
        self.assertIn("manual-3d-mapping", result["requires_confirmation"])
        self.assertIn("host-authorization", result["requires_confirmation"])
        self.file.write_bytes(workspace.raw(example()))
        self.assertEqual(routes(*tools, *approved), ["video-render"])

    def test_bad_timelines_and_unsafe_sources(self):
        for field, value in (("duration_ms", 1001), ("width", 641), ("fps", True),
                             ("unknown", 1), ("lang", '"><script>'), ("scenes", []),
                             ("shapes", example("graphics")["shapes"])):
            with self.assertRaises(ValueError):
                motion.validate(dict(self.project, **{field:value}))
        for field, index, key, value in (
            ("scenes", 0, "start_ms", 1), ("scenes", 1, "start_ms", 20),
            ("scenes", 1, "id", "face"), ("scenes", 1, "accent", -1),
            ("captions", 0, "end_ms", 5000), ("captions", 2, "end_ms", 12001),
            ("captions", 0, "text", "<b>"), ("tracks", 0, "layer", "unknown"),
            ("tracks", 1, "property", "rotateY"), ("tracks", 0, "keys", [])):
            invalid = deepcopy(self.project)
            invalid[field][index][key] = value
            with self.assertRaises(ValueError):
                motion.validate(invalid)
        for key, value in (("value", float("inf")), ("value", True), ("ease", "exec"), ("ms", 0)):
            invalid = deepcopy(self.project)
            invalid["tracks"][0]["keys"][1][key] = value
            with self.assertRaises(ValueError):
                motion.validate(invalid)
        for invalid in (b'{"secret":1,"secret":2}', b"NaN", b" " * (motion.LIMIT + 1)):
            self.file.write_bytes(invalid)
            self.assertNotIn(b"secret", self.run_motion("plan", status=2))

    def test_mixed_speech_roundtrip_and_caption_interop(self):
        clip = motion._wav(8000, 1, b"\1\0" * 800)
        (self.root / "line.wav").write_bytes(clip)
        self.run_motion("mix", *(["--clip", "line.wav"] * 3), "--output", "spoken.wav")
        wav = (self.root / "spoken.wav").read_bytes()
        rate, channels, pcm = motion._pcm(wav, 12000)
        self.assertEqual((rate, channels, len(pcm)), (8000, 1, 192000))
        self.assertEqual(pcm, (bytes(3200) + b"\1\0"*800 + bytes(59200))*3)
        self.run_motion("html", "--audio", "spoken.wav", "--output", "demo.html")
        self.assertIn("data:audio/wav;base64,", (self.root / "demo.html").read_text("utf8"))
        self.run_motion("captions", "--output", "cues.srt")
        result = self.cli("timeline", "--kind", "captions", "--duration", "12", "--input", "cues.srt")
        self.assertEqual(result["count"], 3)
        self.assertFalse(result["attention"])

    def test_no_silent_trimming_drift_or_missing_speech(self):
        short = motion._wav(8000, 1, bytes(800))
        long = motion._wav(8000, 1, bytes(80000))
        stereo = motion._wav(8000, 2, bytes(800))
        for clips in ([short]*2, [short]*4, [long]*3, [short, stereo, short], [short[:-1]]*3):
            with self.assertRaises(ValueError):
                motion.mix(self.project, iter(clips))
        for wav in (short, long, b"broken", motion._wav(8000, 1, bytes(192000))[:-1]):
            with self.assertRaises(ValueError):
                motion.narration(wav, self.project)
        with self.assertRaises(ValueError):
            motion.narration(motion._wav(8000, 1, bytes(192000)), example("graphics"))

    def test_reject_ambiguous_pcm_headers_and_partial_samples(self):
        valid = motion._wav(8000, 1, bytes(192000))
        for offset, changed in ((20, 3), (28, 7), (32, 24), (34, 12)):
            damaged = bytearray(valid)
            damaged[offset] = changed
            with self.assertRaises(ValueError):
                motion.narration(damaged, self.project)
        for tail in (b"\0\0", valid[36:], valid[12:36]):
            damaged = bytearray(valid + tail)
            damaged[4:8] = (len(damaged)-8).to_bytes(4, "little")
            if len(tail) == 2:
                damaged[40:44] = (192001).to_bytes(4, "little")
            with self.assertRaises(ValueError):
                motion.narration(damaged, self.project)

    def test_figma_import_requires_explicit_scope_and_roundtrip(self):
        observed = fixture.snapshot()
        frames = observed["layers"][0]["manualKeyframeTracks"]["ROTATION"]["keyframes"]
        frames[1]["value"]["value"] = -108
        self.file.write_bytes(workspace.raw(fixture.project()))
        snap = self.root / "snapshot.json"
        snap.write_bytes(workspace.raw(observed))
        ids = ["--node-id", "1-2", "--file-key", "DemoFile1", "--observed", "snapshot.json"]
        self.run_motion("compare", *ids, status=2)
        self.run_motion("import", *ids, "--output", "revised.json")
        updated = workspace.read(self.root, "revised.json")
        self.assertEqual(updated["tracks"][0]["keys"][1]["value"], 108)
        self.assertTrue(self.cli("motion", "compare", "--input", "revised.json", *ids)["matched"])
        for key, value in (("timelinePosition", 1.9997), ("easing", {"type":"SPRING"})):
            bad = deepcopy(observed)
            bad["layers"][0]["manualKeyframeTracks"]["ROTATION"]["keyframes"][1][key] = value
            with self.assertRaises(ValueError):
                motion_figma.transfer(fixture.project(), "DemoFile1", "1-2", bad)
        self.file.write_bytes(workspace.raw(example("spatial")))
        result = self.run_motion("figma", *ids[:4], status=1)
        self.assertIsNone(result["export"])
        self.assertFalse(result["live_verified"])
