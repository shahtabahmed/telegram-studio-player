#!/usr/bin/env python3
"""Deterministic frame-scrub renderer for the Studio Player demo.

Playwright loads a staged copy of Demo/index.html?video=1, scrubs the master
clock with window.TL.set(tMs) frame by frame (60 fps, 30 s = 1800 frames) and
encodes with ffmpeg (H.264 High, yuv420p, bt709, faststart). Every frame is a
pure function of t, so the render is reproducible run-to-run.

Staging (build/render_root):
  - index.html / demo.css / demo.js copied verbatim
  - fonts.css swapped for a local copy (Inter woff2 ships in Demo/fonts)
  - assets.css baked with the photographic plate (scripts/embed_assets.py)
  - Demo/sprite*.js copied in — the baked Sintel frames the player shows

After every scrub the renderer waits for window.TL.seekPending() === false;
sprite frames swap instantly, but the hook keeps the pipeline generic.

Usage:
    python3 scripts/render_video.py [first_frame] [last_frame]
Frames go to build/frames/f%05d.png; with no range the script encodes
build/studio-player-demo.mp4 and muxes build/soundtrack.wav into
build/studio-player-demo-final.mp4.
"""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # Demo/scripts
DEMO = HERE.parent                              # Demo/
ROOT = DEMO.parent                              # repo root
BUILD = ROOT / 'build'
FPS = 60
DURATION_MS = 30_000
TOTAL = DURATION_MS * FPS // 1000  # 1800


def stage() -> Path:
    STAGE = BUILD / 'render_root'
    if STAGE.exists():
        shutil.rmtree(STAGE)
    (STAGE / 'fonts').mkdir(parents=True)
    for name in ('index.html', 'demo.css', 'demo.js'):
        shutil.copy2(DEMO / name, STAGE / name)
    for sprite in sorted(DEMO.glob('sprite*.js')):
        shutil.copy2(sprite, STAGE / sprite.name)
    local_fonts = DEMO / 'fonts' / 'inter.css'
    if local_fonts.exists():
        # offline render: Inter woff2 files ship in Demo/fonts
        for f in sorted((DEMO / 'fonts').glob('*')):
            if f.is_file():
                shutil.copy2(f, STAGE / 'fonts' / f.name)
        (STAGE / 'fonts.css').write_text(
            "/* local render copy — Inter served from ./fonts, no network needed */\n"
            "@import url('fonts/inter.css');\n\n"
            "body {\n"
            "  font-family: 'Inter', -apple-system, 'SF Pro Text', 'Segoe UI', Roboto, sans-serif;\n"
            "}\n",
            encoding='utf-8')
    else:
        # fresh clone without the local font files: keep the CDN stylesheet
        shutil.copy2(DEMO / 'fonts.css', STAGE / 'fonts.css')
    repo_css = (DEMO / 'assets.css').read_text(encoding='utf-8')
    if 'data:image/' not in repo_css:
        # placeholder css -> bake the photographic plate in (needs the src images)
        src = BUILD / 'assets_src'
        subprocess.run([sys.executable, str(HERE / 'embed_assets.py'),
                        str(src / 'camp_tall.png'), str(src / 'album.jpg'),
                        str(src / 'avatar.png'), str(src / 'lake.jpg')], check=True)
    # else: the working copy is already baked — reuse it as-is
    shutil.copy2(DEMO / 'assets.css', STAGE / 'assets.css')
    return STAGE


def render_range(first: int, last: int) -> None:
    from playwright.sync_api import sync_playwright

    stage_dir = stage()
    frames = BUILD / 'frames'
    frames.mkdir(parents=True, exist_ok=True)
    page_url = (stage_dir / 'index.html').resolve().as_uri() + '?video=1'

    with sync_playwright() as p:
        browser = p.chromium.launch(args=['--force-device-scale-factor=1.5'])
        page = browser.new_page(viewport={'width': 1080, 'height': 1080}, device_scale_factor=1.5)
        page.goto(page_url)
        page.wait_for_function("document.fonts.status === 'loaded' || document.fonts.size === 0",
                               timeout=15_000)
        page.evaluate('document.fonts.ready')
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        # wait until every baked sprite sheet is decoded so frame 0 is exact
        try:
            page.wait_for_function('window.SPRITES_READY === true', timeout=20_000)
        except Exception:
            pass
        for i in range(first, last + 1):
            t = i * 1000.0 / FPS
            page.evaluate('t => window.TL.set(t)', t)
            page.wait_for_function('window.TL.seekPending() === false', timeout=4_000)
            page.screenshot(path=str(frames / f'f{i:05d}.png'),
                            clip={'x': 0, 'y': 0, 'width': 1080, 'height': 1080})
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


def mux() -> None:
    src = BUILD / 'studio-player-demo.mp4'
    wav = BUILD / 'soundtrack.wav'
    if not wav.exists():
        print('no soundtrack.wav — skipping mux')
        return
    out = BUILD / 'studio-player-demo-final.mp4'
    subprocess.run([
        'ffmpeg', '-y', '-i', str(src), '-i', str(wav),
        '-map', '0:v:0', '-map', '1:a:0',
        '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k',
        '-shortest', '-movflags', '+faststart', str(out)
    ], check=True, capture_output=True)
    print(f'muxed {out} ({out.stat().st_size // 1024} KB)')


def main() -> None:
    if len(sys.argv) == 3:
        render_range(int(sys.argv[1]), int(sys.argv[2]))
    else:
        encode()
        mux()


if __name__ == '__main__':
    main()
