"""Check the intro on many devices with Playwright (real Chromium and WebKit).

    .venv\\Scripts\\python.exe tools\\device_check.py                       (local: http://localhost:5173)
    .venv\\Scripts\\python.exe tools\\device_check.py https://memorymesh-five.vercel.app

For every device, with "reduce motion" off and on, it opens the site like a
first-time visitor, takes screenshots at 1 s, 4 s and after the intro, and
checks the things that matter:
  - the intro starts by itself and "Skip intro" is visible and big enough (44 px)
  - the intro ends by itself and the text box appears
  - nothing is wider than the screen, and the page shows no errors
Screenshots go to screenshots/devices/. One-time setup:
    .venv\\Scripts\\python.exe -m pip install playwright
    .venv\\Scripts\\python.exe -m playwright install chromium webkit
"""

import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5173"
OUT = Path(__file__).resolve().parent.parent / "screenshots" / "devices"

# name, Playwright device (None = plain laptop), browser engine, landscape?
DEVICES = [
    ("iphone", "iPhone 13", "webkit", False),
    ("iphone-landscape", "iPhone 13 landscape", "webkit", True),
    ("ipad", "iPad (gen 7)", "webkit", False),
    ("android", "Pixel 7", "chromium", False),
    ("laptop", None, "chromium", False),
]
MOTION = [("motion", "no-preference"), ("reduced", "reduce")]


def check_one(browsers, playwright, name, device, engine, motion_name, motion):
    """Open the site once on one device; return a list of problems (empty = fine)."""
    options = dict(playwright.devices[device]) if device else {"viewport": {"width": 1366, "height": 768}}
    options.pop("default_browser_type", None)
    context = browsers[engine].new_context(**options, reduced_motion=motion)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)[:150]))
    problems = []
    start = time.time()
    page.goto(URL, wait_until="domcontentloaded")
    tag = f"{name}-{motion_name}"

    def shot(label):
        page.screenshot(path=str(OUT / f"{tag}-{label}.png"))

    page.wait_for_timeout(max(0, 1000 - (time.time() - start) * 1000))
    shot("1s")
    intro = page.locator("[aria-label=Intro]")
    if not intro.count():
        problems.append("the intro did not start")
    else:
        box = page.get_by_role("button", name="Skip intro").bounding_box()
        if not box:
            problems.append("no visible 'Skip intro' button at 1 s")
        elif box["height"] < 44:
            problems.append(f"'Skip intro' is only {box['height']:.0f} px tall")
        view = page.viewport_size
        if box and (box["x"] + box["width"] > view["width"] or box["y"] < 0):
            problems.append("'Skip intro' is partly off screen")
    page.wait_for_timeout(max(0, 4000 - (time.time() - start) * 1000))
    shot("4s")
    try:  # the intro must end by itself: 8 s full, 5 s gentle, plus the fade
        intro.wait_for(state="detached", timeout=14000)
    except Exception:
        problems.append("the intro did not end by itself within 18 s")
    ended = time.time() - start
    page.wait_for_timeout(1500)
    shot("end")
    if not page.locator("#composer input").is_visible():
        problems.append("the text box is not visible after the intro")
    overflow = page.evaluate("document.documentElement.scrollWidth - innerWidth")
    if overflow > 1:
        problems.append(f"the page is {overflow}px wider than the screen")
    problems += [f"page error: {e}" for e in errors]
    context.close()
    return problems, ended


def check_cannot_draw(browser):
    """A browser that can't draw on a canvas: the text box must show at once."""
    context = browser.new_context(viewport={"width": 1366, "height": 768})
    context.add_init_script("HTMLCanvasElement.prototype.getContext = () => null")
    page = context.new_page()
    page.goto(URL, wait_until="domcontentloaded")
    try:  # the intro fades out at once (instead of playing) and the box appears
        page.locator("[aria-label=Intro]").wait_for(state="detached", timeout=4000)
        page.locator("#composer input").wait_for(state="visible", timeout=1000)
        ok = True
    except Exception:
        ok = False
    context.close()
    return [] if ok else ["no canvas: the text box did not appear within 4 s"]


def check_rotation(browser, playwright):
    """Turn a phone sideways mid-intro: the drawing must take the new size."""
    options = dict(playwright.devices["Pixel 7"])
    options.pop("default_browser_type", None)
    context = browser.new_context(**options)
    page = context.new_page()
    page.goto(URL, wait_until="domcontentloaded")
    page.wait_for_timeout(2000)
    width, height = options["viewport"]["width"], options["viewport"]["height"]
    page.set_viewport_size({"width": height, "height": width})  # sideways
    page.wait_for_timeout(800)
    size = page.evaluate("(() => { const c = document.querySelector('canvas');"
                         " return [c.clientWidth, c.clientHeight, innerWidth, innerHeight] })()")
    page.screenshot(path=str(OUT / "android-rotated-mid-intro.png"))
    context.close()
    ok = size[0] == size[2] and size[1] == size[3] and size[0] > size[1]
    return [] if ok else [f"after rotating, the canvas is {size[0]}x{size[1]} on a {size[2]}x{size[3]} screen"]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    failures = 0
    with sync_playwright() as playwright:
        browsers = {"chromium": playwright.chromium.launch(), "webkit": playwright.webkit.launch()}
        for name, device, engine, _ in DEVICES:
            for motion_name, motion in MOTION:
                problems, ended = check_one(browsers, playwright, name, device, engine, motion_name, motion)
                status = "OK  " if not problems else "FAIL"
                failures += bool(problems)
                print(f"[{status}] {name:17} {motion_name:8} intro ended after {ended:4.1f}s"
                      + ("" if not problems else "  -> " + "; ".join(problems)))
        for label, problems in (("no canvas (old device)", check_cannot_draw(browsers["chromium"])),
                                ("phone rotated mid-intro", check_rotation(browsers["chromium"], playwright))):
            failures += bool(problems)
            print(f"[{'OK  ' if not problems else 'FAIL'}] {label}"
                  + ("" if not problems else "  -> " + "; ".join(problems)))
        for browser in browsers.values():
            browser.close()
    print(f"\nScreenshots: {OUT}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
