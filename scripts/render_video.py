#!/usr/bin/env python3
"""Render the Studio Player demo video from this repo (deterministic frame scrub → ffmpeg).

Output: 1080 × 1920 vertical (9:16) · 30 fps · H.264 — the format used by accepted
demo videos on the @designers channel. The stage is a full-bleed phone screen:
648 × 1152 logical px captured at device_scale_factor=2 → 1296×2304 → lanczos 1080×1920.
"""
import asyncio, subprocess, sys
from pathlib import Path
from playwright.async_api import async_playwright

REPO = Path(__file__).resolve().parent.parent
FRAMES = REPO / 'build' / 'frames'
OUT = REPO / 'build' / 'studio-player-demo.mp4'
FPS = 30
SCALE = 2  # render at 1296×2304 then downscale → crisp text

async def render(start, end):
    FRAMES.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        page = await browser.new_page(viewport={'width': 648, 'height': 1152},
                                      device_scale_factor=SCALE)
        page.on('pageerror', lambda e: sys.stderr.write(f'PAGEERROR: {e}\n'))
        await page.goto((REPO / 'index.html').as_uri() + '?video=1')
        await page.evaluate('() => document.fonts.ready')
        dur = await page.evaluate('() => window.TL.DUR')
        total = round(dur / 1000 * FPS)
        print(f'rendering frames {start}..{min(end, total)} of {total} (fps={FPS}, dur={dur} ms)', flush=True)
        for i in range(start, min(end, total)):
            await page.evaluate(f'() => window.TL.set({round(i / FPS * 1000)})')
            await page.screenshot(path=str(FRAMES / f'f_{i:05d}.jpg'), quality=92,
                                  type='jpeg')
            if i % 200 == 0:
                print(f'  frame {i}/{total}', flush=True)
        await browser.close()

def encode():
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(FPS),
                    '-i', str(FRAMES / 'f_%05d.jpg'),
                    '-vf', 'scale=1080:1920:out_range=tv:flags=lanczos',
                    '-c:v', 'libx264', '-preset', 'slow', '-crf', '18',
                    '-profile:v', 'high', '-pix_fmt', 'yuv420p', '-color_range', 'tv',
                    '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
                    '-movflags', '+faststart',
                    '-an', str(OUT)], check=True)
    print(f'encoded {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)', flush=True)

if __name__ == '__main__':
    args = sys.argv[1:]
    if args and args[0] == 'encode':
        encode()
    else:
        asyncio.run(render(int(args[0]) if args else 0,
                           int(args[1]) if len(args) > 1 else 10 ** 9))
