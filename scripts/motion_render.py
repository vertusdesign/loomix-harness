"""Optional, local MP4 export of Loomix's own validated motion scene."""

import os
from pathlib import Path
import re
import subprocess
import tempfile
from threading import Timer

import intake
from workspace import checksum, need, safe


ORIGIN = "https://loomix.invalid/"
CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
       "img-src data:; media-src data:; font-src data:; base-uri 'none'; form-action 'none'")


def _executable(path):
    need(isinstance(path, Path) and path.is_absolute() and not path.drive.startswith("\\\\"),
         "Specify an absolute path to a trusted local executable")
    path = path.resolve(strict=True)
    need(path.is_file() and os.access(path, os.X_OK) and not path.drive.startswith("\\\\")
         and (os.name != "nt" or path.suffix.lower() == ".exe"), "Invalid local executable")
    return str(path)


def _destination(output):
    need(isinstance(output, Path) and output.is_absolute() and not output.drive.startswith("\\\\")
         and output.suffix.lower() == ".mp4",
         "Expected a local MP4 destination")
    name = output.relative_to(output.anchor).as_posix()
    need(all(p.casefold() != ".loom" for p in intake._parts(name)), "Protected path")
    safe(Path(output.anchor), name)
    need(output.parent.is_dir() and not os.path.lexists(output), "Choose a new MP4 in an existing directory")
    return output.parent.stat()


def _environment():
    # FFREPORT can create an additional file outside the requested directory.
    return {k: v for k, v in os.environ.items() if k.upper() not in ("FFREPORT", "AV_LOG_FORCE_COLOR")}


def _capture(browser, project, audio, frames, pipe):
    # Only the framework template can supply executable code. Never browse a project file.
    import motion

    html = motion.html(project, audio)
    context = browser.new_context(
        viewport=dict(width=project["width"], height=project["height"]), device_scale_factor=1,
        timezone_id="UTC", locale="en-US", offline=True, service_workers="block", accept_downloads=False)
    context.add_init_script("window.loomixExport = true;")
    errors = []
    served = False

    def serve(route):
        nonlocal served
        if not served and route.request.url == ORIGIN and route.request.is_navigation_request():
            served = True
            route.fulfill(body=html, content_type="text/html; charset=utf-8",
                          headers={"Content-Security-Policy": CSP})
        else:
            errors.append("request")
            route.abort()

    context.route("**/*", serve)
    page = context.new_page()
    page.on("pageerror", lambda _: errors.append("script"))
    page.goto(ORIGIN)
    page.evaluate("async () => { await document.fonts.ready; }")
    for index in range(frames):
        page.evaluate("async t => { await window.loomixSeek(t); }", index / project["fps"])
        png = page.screenshot(type="png")
        need(not errors and page.url == ORIGIN, "Unexpected request, navigation or script error in scene")
        pipe.write(png)


def _encode(directory, ffmpeg, browser, project, audio, frames):
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise ValueError("Local MP4 export requires Playwright and Chromium") from None

    args = ["-protocol_whitelist", "pipe", "-f", "image2pipe", "-framerate", str(project["fps"]),
            "-c:v", "png", "-i", "pipe:0"]
    if audio is not None:
        (directory / "sound.wav").write_bytes(audio)
        args += ["-protocol_whitelist", "file", "-f", "wav", "-i", "sound.wav"]
    args += ["-map", "0:v", "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", "-threads:v", "1"]
    if audio is not None:
        samples = project["duration_ms"] * 48
        args += ["-map", "1:a", "-af", f"aresample=48000,apad,atrim=end_sample={samples}",
                 "-c:a", "aac", "-b:a", "192k"]
    args += ["-map_metadata", "-1", "-map_metadata:s", "-1", "-map_chapters", "-1",
             "-movflags", "+faststart", "-f", "mp4", "movie.mp4"]
    try:
        with sync_playwright() as runtime:
            with runtime.chromium.launch(executable_path=browser, chromium_sandbox=True,
                                         args=["--host-resolver-rules=MAP * ~NOTFOUND"]) as engine:
                # Stream PNG frames to keep scratch space independent of raw frame count.
                with subprocess.Popen([*ffmpeg, *args], cwd=directory, env=_environment(), stdin=subprocess.PIPE,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as encoder:
                    watchdog = Timer(120 + frames, encoder.kill)
                    watchdog.start()
                    try:
                        _capture(engine, project, audio, frames, encoder.stdin)
                        encoder.stdin.close()
                        need(encoder.wait() == 0, "MP4 encoding failed")
                    finally:
                        watchdog.cancel()
                        if encoder.poll() is None:
                            encoder.kill()
    except Error:
        raise ValueError("Check the local Chromium sandbox and scene playback") from None
    except BrokenPipeError:
        raise ValueError("Check FFmpeg PNG, libx264 and AAC support") from None


def _verify(directory, ffmpeg, project, frames, audio):
    # Decode every stream with frame timestamps. A successful encode alone is insufficient.
    try:
        decoded = subprocess.run(
            [*ffmpeg, "-protocol_whitelist", "file", "-f", "mov", "-i", "movie.mp4", "-map", "0",
             "-threads", "1", "-fps_mode", "passthrough", "-f", "framecrc", "pipe:1"],
            cwd=directory, env=_environment(), stdin=subprocess.DEVNULL, capture_output=True,
            check=True, timeout=120 + frames)
    except subprocess.SubprocessError:
        raise ValueError("Could not decode the exported MP4") from None
    header = decoded.stderr.decode("utf8", "replace").split("Stream mapping:")[0]
    width, height, fps = project["width"], project["height"], project["fps"]
    need(re.search(r"Video: h264\b.*\byuv420p\b", header)
         and (re.search(r"Audio: aac\b", header) if audio else "Audio:" not in header),
         "Unexpected MP4 codecs")
    # The container summary rounds to centiseconds. Check individual timestamps below.
    stamp = re.search(r"Duration: (\d+):(\d+):(\d+)\.(\d{2}), start: 0\.0+,", header)
    need(stamp, "Unexpected MP4 start time")
    hours, minutes, seconds, fraction = map(int, stamp.groups())
    ms = ((hours * 60 + minutes) * 60 + seconds) * 1000 + fraction * 10
    need(abs(ms - project["duration_ms"]) <= 5, "Unexpected MP4 duration")
    lines = decoded.stdout.decode("ascii").splitlines()
    need(f"#tb 0: 1/{fps}" in lines and f"#dimensions 0: {width}x{height}" in lines
         and (not audio or "#tb 1: 1/48000" in lines), "Unexpected MP4 dimensions or rate")
    end = [0, 0]
    for line in lines:
        if line.startswith("#"):
            continue
        stream, _, pts, duration = map(int, line.split(",", 4)[:4])
        need(stream in (0, 1) and pts == end[stream] and duration > 0 and (stream or duration == 1),
             "Unexpected MP4 timestamps")
        end[stream] += duration
    need(end[0] == frames, "Unexpected MP4 frame count")
    # Older AAC decoders can retain a final partial packet of padding.
    need(0 <= end[1] - project["duration_ms"] * 48 < 1024 if audio else end[1] == 0,
         "Unexpected MP4 audio duration")


def render_mp4(project, output, *, ffmpeg, browser=None, audio=None):
    """Export a validated project with explicitly selected local tools in a stationary tree."""
    parent = _destination(output)
    width, height, fps, ms = (project[k] for k in ("width", "height", "fps", "duration_ms"))
    frames, remainder = divmod(fps * ms, 1000)
    need(not (width % 2 or height % 2 or remainder) and frames > 0,
         "MP4 requires even dimensions and a whole number of frames")
    ffmpeg = [_executable(ffmpeg), "-nostdin", "-hide_banner", "-nostats", "-xerror", "-n"]
    browser = None if browser is None else _executable(browser)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        directory = Path(tmp)
        _encode(directory, ffmpeg, browser, project, audio, frames)
        _verify(directory, ffmpeg, project, frames, audio is not None)
        movie = directory / "movie.mp4"
        digest = checksum(movie)
        need(os.path.samestat(parent, _destination(output)), "MP4 directory changed")
        # Both operations fail if a competing writer created the requested file.
        if os.name == "nt":
            os.rename(movie, output)
        else:
            os.link(movie, output)
    return dict(width=width, height=height, fps=fps, frames=frames, duration_ms=ms,
                video="h264", audio="aac" if audio is not None else None, sha256=digest)
