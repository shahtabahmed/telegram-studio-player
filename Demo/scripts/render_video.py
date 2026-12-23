#!/usr/bin/env python3
"""Deterministic frame-scrub renderer for the Studio Player demo.

Playwright loads Demo/index.html?video=1, scrubs the master clock with
window.TL.set(tMs) frame by frame (60 fps, 30 s = 1800 frames), and encodes
with ffmpeg (H.264 High, yuv420p, bt709, faststart). Every frame is a pure
function of t, so the render is reproducible run-to-run.

Usage:
    python3 scripts/render_video.py [first_frame] [last_frame]
Frames are written to ../../build/frames/f%05d.png; encoding to
../../build/studio-player-demo.mp4 happens when no frame range is given.
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent          # repo root
BUILD = ROOT / 'build'
FPS = 60
DURATION_MS = 30_000
TOTAL = DURATION_MS * FPS // 1000  # 1800

SYNC_JS = """() => {
  const fonts = document.fonts;
  return fonts.status === 'loaded';
}"""


def render_range(first: int, last: int) -> None:
    from playwright.sync_api import sync_playwright

    frames = BUILD / 'frames'
    frames.mkdir(parents=True, exist_ok=True)
    page_url = (HERE.parent / 'index.html').resolve().as_uri() + '?video=1'

    with sync_playwright() as p:
        browser = p.chromium.launch(args=['--force-device-scale-factor=1.5'])
        page = browser.new_page(viewport={'width': 1080, 'height': 1080}, device_scale_factor=1.5)
        page.goto(page_url)
        page.wait_for_function(SYNC_JS, timeout=15_000)
        page.evaluate('document.fonts.ready')
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        for i in range(first, last + 1):
            t = i * 1000.0 / FPS
            page.evaluate('t => window.TL.set(t)', t)
            page.screenshot(path=str(frames / f'f{i:05d}.png'), clip={'x': 0, 'y': 0, 'width': 1080, 'height': 1080})
            if i % 120 == 0:
                print(f'frame {i}/{TOTAL}', flush=True)
        browser.close()
        if errors:
            print('PAGE ERRORS:', errors[:3])
            sys.exit(2)


def encode() -> None:
    frames = BUILD / 'frames'
    out = BUILD / 'studio-player-demo.mp4'
    cmd = [
        'ffmpeg', '-y', '-framerate', str(FPS), '-i', str(frames / 'f%05d.png'),
        '-vf', 'scale=1080:1080:flags=lanczos',
        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18',
        '-profile:v', 'high', '-pix_fmt', 'yuv420p',
        '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709',
        '-movflags', '+faststart', str(out)
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    print(f'encoded {out} ({out.stat().st_size // 1024} KB)')


def main() -> None:
    if len(sys.argv) == 3:
        render_range(int(sys.argv[1]), int(sys.argv[2]))
    else:
        encode()


if __name__ == '__main__':
    main()
