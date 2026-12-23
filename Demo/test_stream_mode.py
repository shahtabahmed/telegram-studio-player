#!/usr/bin/env python3
"""Smoke-test the STREAM mode (what a fresh clone without sprite*.js gets).

Stages Demo/ WITHOUT the baked sheets into a temp dir, loads index.html?video=1
in headless Chromium, asserts the real movie streams from the public DASH test
asset and that the master clock still scrubs it frame-exactly.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent          # Demo/
DEMO = HERE


def main():
    stage = Path(tempfile.mkdtemp(prefix='streammode-'))
    for name in ('index.html', 'demo.css', 'demo.js', 'fonts.css', 'assets.css'):
        shutil.copy2(DEMO / name, stage / name)
    # deliberately NO sprite*.js — this is the fresh-clone configuration

    from playwright.sync_api import sync_playwright
    errors = []
    ok = True

    def check(name, cond, info=''):
        nonlocal ok
        print(('PASS  ' if cond else 'FAIL  ') + name + ((' — ' + str(info)) if info and not cond else ''))
        ok = ok and bool(cond)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width': 1080, 'height': 1080})
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto((stage / 'index.html').resolve().as_uri() + '?video=1')
        page.wait_for_function("document.fonts.status === 'loaded' || document.fonts.size === 0", timeout=15000)

        check('stream mode engaged', page.evaluate("document.documentElement.classList.contains('realvideo')"))
        check('video element points at the real movie',
              'shaka-demo-assets/sintel' in (page.evaluate("document.getElementById('liveVid')?.src") or ''),
              page.evaluate("document.getElementById('liveVid')?.src"))
        check('muted for export scrubbing', page.evaluate("document.getElementById('liveVid').muted"))
        page.wait_for_function("document.getElementById('liveVid').readyState >= 1", timeout=30000)
        page.evaluate('window.TL.set(3000)')
        page.wait_for_function('window.TL.seekPending() === false', timeout=30000)
        c1 = page.evaluate("document.getElementById('liveVid').currentTime")
        check('clock scrubs the real movie (t=3.0s -> ~118.0s)', abs(c1 - 118.0) < 0.2, c1)
        page.evaluate('window.TL.set(3500)')
        page.wait_for_function('window.TL.seekPending() === false', timeout=30000)
        c2 = page.evaluate("document.getElementById('liveVid').currentTime")
        check('half a second of movie per half a second of clock', abs((c2 - c1) - 0.5) < 0.15, (c1, c2))
        page.evaluate('window.TL.set(3000)')
        page.wait_for_function('window.TL.seekPending() === false', timeout=30000)
        c3 = page.evaluate("document.getElementById('liveVid').currentTime")
        check('stream scrub deterministic', abs(c3 - c1) < 0.01, (c1, c3))
        shot = page.screenshot(path=str(stage / 'stream.png'), clip={'x': 0, 'y': 0, 'width': 1080, 'height': 1080})
        browser.close()

    check('no page errors', not errors, errors[:3])
    print(f"\nscreenshot: {stage / 'stream.png'}")
    print('ALL GREEN' if ok and not errors else 'FAILURES')
    return 0 if ok and not errors else 1


if __name__ == '__main__':
    sys.exit(main())
