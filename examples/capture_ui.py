"""Optional Playwright replay for this bundled offline example. Writes only stdout."""

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def walk(page, html, probe, prefix):
    """Reopen before each key. Record what happened independently of the storyboard."""
    sample = {}
    for tabs in range(1, 12):
        page.set_content(html)
        for control in prefix:
            page.keyboard.press("Tab")
            if page.locator(":focus").get_attribute("id") != control:
                raise ValueError("Unexpected entry path")
            page.keyboard.press("Enter")
        for _ in range(tabs):
            page.keyboard.press("Tab")
        focus = page.locator(":focus")
        if not focus.count() or page.evaluate("document.activeElement === document.body"):
            if sample:
                return sample
            raise ValueError("No keyboard focus")
        snapshot = page.evaluate(probe)
        key = snapshot.pop("key")
        if not sample:
            sample = dict(snapshot, keys=[])
        elif snapshot != {k: v for k, v in sample.items() if k != "keys"}:
            raise ValueError("Geometry or state changed on Tab")
        # Small, quoted button labels only. Fail closed on other AX snapshot formats.
        match = re.fullmatch(r'- (\w+) "([^"\n]+)"', focus.aria_snapshot())
        if not match:
            raise ValueError("Check accessible role and name")
        key["role"], key["name"] = match.groups()
        page.keyboard.press("Enter")
        key["to"] = page.locator("main").get_attribute("data-loom-state")
        sample["keys"].append(key)
    raise ValueError("Unbounded keyboard navigation")


def capture(channel):
    from playwright.sync_api import sync_playwright

    html = (HERE / "workshop/ui/index.html").read_text(encoding="utf-8")
    probe = (HERE.parent / "scripts/probe.js").read_text(encoding="utf-8")
    samples = []
    with sync_playwright() as playwright:
        with playwright.chromium.launch(
            channel=channel, headless=True,
            args=["--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND"],
        ) as browser:
            context = browser.new_context(offline=True, service_workers="block")
            context.route("**/*", lambda route: route.abort())
            page = context.new_page()
            page.set_default_timeout(3000)
            for width in (360, 1280):
                page.set_viewport_size({"width": width, "height": 720})
                for prefix in ((), ("save",), ("save", "retry")):
                    samples.append(walk(page, html, probe, prefix))
            context.close()
    return {"source": "browser", "samples": samples}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", choices=["msedge", "chrome", "chromium"])
    args = parser.parse_args()
    sys.stdout.buffer.write((json.dumps(capture(args.channel), ensure_ascii=False, indent=2)
                             + "\n").encode("utf-8"))
