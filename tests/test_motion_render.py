"""Exercise the optional renderer boundaries using isolated, offline doubles."""

from hashlib import sha256
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import motion_render as render


PROJECT = dict(width=320, height=240, fps=5, duration_ms=1000)
HEADER = b"Duration: 00:00:01.00, start: 0.000000, bitrate: 40 kb/s\nVideo: h264 (High), yuv420p"
VIDEO = (b"#tb 0: 1/5\n#dimensions 0: 320x240\n"
         + b"".join(f"0, {i}, {i}, 1, 115200, 0x1\n".encode() for i in range(5)))
AUDIO = (b"#tb 1: 1/48000\n"
         + b"".join(f"1, {i}, {i}, 1024, 2048, 0x2\n".encode() for i in range(0, 48000, 1024)))


def encode(directory, *args):
    (directory / "movie.mp4").write_bytes(b"encoded")


class MotionRender(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.output = self.root / "preview.mp4"
        self.binary = Path(sys.executable).resolve()

    def test_only_new_local_destinations_and_explicit_binaries(self):
        self.output.write_bytes(b"original")
        with patch.object(render, "_encode") as encoder:
            for output in (self.output, Path("relative.mp4"), self.root / "missing" / "new.mp4",
                           self.root / ".." / "outside.mp4", self.root / "new.html",
                           self.root / "private:stream.mp4", self.root / "nul.mp4",
                           self.root / ".git" / "new.mp4", self.root / ".loom" / "new.mp4"):
                with self.subTest(output=output), self.assertRaises(ValueError):
                    render.render_mp4(PROJECT, output, ffmpeg=self.binary)
            for ffmpeg, browser in [(None, None), (Path("ffmpeg"), None), (self.root, None),
                                    (self.binary, Path("chromium"))]:
                with self.assertRaises(ValueError):
                    render.render_mp4(PROJECT, self.root / "new.mp4", ffmpeg=ffmpeg, browser=browser)
            encoder.assert_not_called()
        self.assertEqual(self.output.read_bytes(), b"original")

    def test_linked_directory_is_rejected_before_launch(self):
        linked = self.root / "linked"
        try:
            linked.symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("Directory symlinks unavailable")
        with patch.object(render, "_encode") as encoder, self.assertRaises(ValueError):
            render.render_mp4(PROJECT, linked / "new.mp4", ffmpeg=self.binary)
        encoder.assert_not_called()

    def test_no_launch_for_fractional_frames_or_odd_dimensions(self):
        with patch.object(render, "_encode") as encoder:
            for change in (dict(width=321), dict(height=241), dict(duration_ms=1001)):
                with self.assertRaises(ValueError):
                    render.render_mp4(dict(PROJECT, **change), self.output, ffmpeg=self.binary)
            encoder.assert_not_called()

    def test_missing_optional_runtime_does_not_leave_artifacts(self):
        with patch.dict(sys.modules, {"playwright.sync_api": None}), self.assertRaisesRegex(ValueError, "Playwright"):
            render.render_mp4(PROJECT, self.output, ffmpeg=self.binary)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_exact_clock_trusted_template_and_offline_origin(self):
        scene, browser, pipe = Mock(), Mock(), io.BytesIO()
        scene.html.return_value = "<html></html>"
        context = browser.new_context.return_value
        page = context.new_page.return_value
        page.screenshot.return_value = b"png"
        page.url = render.ORIGIN
        with patch.dict(sys.modules, {"motion": scene}):
            render._capture(browser, PROJECT, b"wav", 5, pipe)
        scene.html.assert_called_once_with(PROJECT, b"wav")
        self.assertTrue(browser.new_context.call_args.kwargs["offline"])
        self.assertEqual(browser.new_context.call_args.kwargs["service_workers"], "block")
        context.add_init_script.assert_called_once_with("window.loomixExport = true;")
        page.goto.assert_called_once_with(render.ORIGIN)
        seeks = [c.args[1] for c in page.evaluate.call_args_list if "loomixSeek" in c.args[0]]
        self.assertEqual(seeks, [0, 0.2, 0.4, 0.6, 0.8])
        self.assertEqual(pipe.getvalue(), b"png" * 5)
        serve = context.route.call_args.args[1]
        route = Mock()
        route.request.url = render.ORIGIN
        serve(route)
        self.assertEqual(route.fulfill.call_args.kwargs["body"], scene.html.return_value)
        self.assertIn("default-src 'none'", route.fulfill.call_args.kwargs["headers"]["Content-Security-Policy"])
        for url in (render.ORIGIN, "file:///unsafe", "https://loomix.invalid/static", "https://other.invalid/"):
            request = Mock()
            request.request.url = url
            serve(request)
            request.abort.assert_called_once()
            request.fulfill.assert_not_called()

    def test_verify_decoded_video_and_audio(self):
        with patch.object(subprocess, "run") as probe, patch.dict(os.environ, FFREPORT="unsafe"):
            probe.return_value = Mock(stderr=HEADER, stdout=VIDEO)
            render._verify(self.root, ["ffmpeg"], PROJECT, 5, False)
            self.assertNotIn("FFREPORT", probe.call_args.kwargs["env"])
            self.assertIn("framecrc", probe.call_args.args[0])
            full = HEADER + b"\nAudio: aac (LC)"
            probe.return_value = Mock(stderr=full, stdout=VIDEO + AUDIO)
            render._verify(self.root, ["ffmpeg"], PROJECT, 5, True)
            for header, data in [
                (HEADER, VIDEO), (full.replace(b"aac", b"mp3"), VIDEO + AUDIO),
                (full.replace(b"h264", b"vp9"), VIDEO + AUDIO),
                (full.replace(b"yuv420p", b"yuv444p"), VIDEO + AUDIO),
                (full.replace(b"01.00", b"01.50"), VIDEO + AUDIO),
                (full.replace(b"0.000000", b"0.500000"), VIDEO + AUDIO),
                (full, VIDEO.replace(b"320x240", b"240x320") + AUDIO),
                (full, VIDEO.replace(b"1/5", b"1/6") + AUDIO),
                (full, VIDEO.replace(b"3, 3,", b"3, 4,") + AUDIO),
                (full, VIDEO.split(b"0, 4,")[0] + AUDIO), (full, VIDEO),
                (full, VIDEO + AUDIO.split(b"1, 47104")[0]),
                (full, VIDEO + AUDIO + b"1, 48128, 48128, 1024, 2048, 0x2\n"),
                (full, VIDEO + AUDIO.replace(b"1/48000", b"1/44100")),
            ]:
                probe.return_value = Mock(stderr=header, stdout=data)
                with self.assertRaises(ValueError):
                    render._verify(self.root, ["ffmpeg"], PROJECT, 5, True)
            with self.assertRaises(ValueError):
                render._verify(self.root, ["ffmpeg"], PROJECT, 5, False)

    def test_failed_decode_and_competing_writer(self):
        with patch.object(render, "_encode", encode):
            with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("ffmpeg", 1)):
                with self.assertRaisesRegex(ValueError, "decode"):
                    render.render_mp4(PROJECT, self.output, ffmpeg=self.binary)
            self.assertEqual(list(self.root.iterdir()), [])
            with patch.object(render, "_verify", side_effect=lambda *_: self.output.write_bytes(b"other")):
                with self.assertRaises(ValueError):
                    render.render_mp4(PROJECT, self.output, ffmpeg=self.binary)
            self.assertEqual(self.output.read_bytes(), b"other")

    def test_late_writer_wins_even_after_last_path_check(self):
        check = render._destination

        def race(path):
            state = check(path)
            if any(self.root.iterdir()):
                path.write_bytes(b"other")
            return state

        with patch.object(render, "_encode", encode), patch.object(render, "_verify"):
            with patch.object(render, "_destination", race), self.assertRaises(FileExistsError):
                render.render_mp4(PROJECT, self.output, ffmpeg=self.binary)
        self.assertEqual(self.output.read_bytes(), b"other")
        self.assertEqual(list(self.root.iterdir()), [self.output])

    def test_only_verified_output_is_published(self):
        with patch.object(render, "_encode", encode), patch.object(subprocess, "run") as probe:
            probe.return_value = Mock(stderr=HEADER, stdout=VIDEO)
            receipt = render.render_mp4(PROJECT, self.output, ffmpeg=self.binary)
        self.assertEqual(list(self.root.iterdir()), [self.output])
        self.assertEqual(receipt["sha256"], sha256(self.output.read_bytes()).hexdigest())
        self.assertEqual(receipt["frames"], 5)
        self.assertIsNone(receipt["audio"])
