"""Optional isolated browser exercise. Run with a trusted Chromium executable path."""

from pathlib import Path
import sys
import time
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import motion
import workspace


def wait_between(page, low, high):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if low < int(page.locator("#seek").input_value()) < high:
            return
        page.wait_for_timeout(40)
    raise AssertionError("Playback time outside expected range")


def exercise(browser, directory, name, size, voice=False):
    project = motion.validate(workspace.read(ROOT, "examples/" + name + ".json"))
    wave = motion._wav(8000, 1, bytes(project["duration_ms"] * 16)) if voice else None
    file = directory / (name + ".html")
    file.write_text(motion.html(project, wave), encoding="utf8")
    page = browser.new_page(viewport=dict(zip(("width", "height"), size)), offline=True,
                            service_workers="block")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda req: errors.append(req.resource_type) if req.url != file.as_uri() else None)
    page.goto(file.as_uri())
    assert page.locator("#play").get_attribute("aria-label") == "Play"
    for scene in reversed(project["scenes"]):
        page.evaluate("s => window.loomixSeek(s)", scene["start_ms"]/1000)
        assert page.locator("h1").inner_text() == scene["title"]
        assert page.evaluate("document.body.scrollWidth <= innerWidth && document.body.scrollHeight <= innerHeight")
    page.keyboard.press("Home")
    page.keyboard.press("Space")
    wait_between(page, 150, 3000)
    page.keyboard.press("Space")
    assert page.locator("#play").get_attribute("aria-label") == "Play"
    page.keyboard.press("ArrowRight")
    assert page.locator("h1").inner_text() == project["scenes"][1]["title"]
    page.click("#previous")
    page.click("#color")
    assert "teal" in page.locator("#color").get_attribute("aria-label")
    page.locator("#seek").press("ArrowRight")
    assert page.locator("#seek").input_value() == "1000"
    page.click("#text")
    assert page.locator("dialog").is_visible()
    page.keyboard.press("Escape")
    assert not page.locator("dialog").is_visible()
    page.evaluate("window.loomixSeek(0.4)")
    if voice:
        assert page.locator("#caption").inner_text() == project["captions"][0]["text"]
        page.click("#cc")
        assert not page.locator("#caption").inner_text()
        assert abs(page.evaluate("document.querySelector('audio').currentTime") - 0.4) < .01
    if name != "graphics":
        frame = "() => document.querySelector('canvas').toDataURL()"
        start = page.evaluate(frame)
        page.evaluate("window.loomixSeek(1.9)")
        assert page.evaluate(frame) != start
        page.evaluate("window.loomixSeek(0.4)")
        assert page.evaluate(frame) == start
        page.emulate_media(reduced_motion="reduce")
        page.evaluate("window.loomixSeek(0.4)")
        held = page.evaluate(frame)
        page.evaluate("window.loomixSeek(1.9)")
        assert page.evaluate(frame) == held
    else:
        page.evaluate("window.loomixSeek(2.6)")
        x = page.locator("#graphics circle").last.evaluate("s => new DOMMatrix(getComputedStyle(s).transform).e")
        assert abs(x-49) < .01
    page.evaluate("window.loomixSeek(300)")
    assert page.locator("#play").get_attribute("aria-label") == "Replay"
    page.click("#play")
    wait_between(page, 10, 1000)
    assert not errors, errors
    page.close()
    print(name, size, "passed")


if __name__ == "__main__":
    path = Path(sys.argv[1])
    if not (path.is_absolute() and path.is_file() and __debug__):
        raise ValueError("Pass an absolute Chromium path and enable assertions")
    with TemporaryDirectory() as tmp, sync_playwright() as runtime:
        with runtime.chromium.launch(executable_path=str(path), chromium_sandbox=True,
                                     args=["--mute-audio"]) as browser:
            for dims in ((320, 568), (390, 844), (1280, 720)):
                exercise(browser, Path(tmp), "motion", dims, True)
            for task in ("graphics", "spatial"):
                exercise(browser, Path(tmp), task, (960, 540))
