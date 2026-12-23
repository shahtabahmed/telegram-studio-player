#!/usr/bin/env python3
"""Capture the three README stills straight from the demo renderer.

Each still is a real screenshot of Demo/index.html?video=1 scrubbed to the
exact wall-clock beat used in the 30 s video — the same UI, the same skin,
pixel for pixel (the camera punch-in is reset to scale 1 so the whole phone
fits the frame). The 2x capture is downscaled to 309 x 682 (1.34x the README
display width) and embedded into media/<name>.svg as a compact WebP plate
behind a rounded clip, so the repository stays a pure-text repo while the
README shows the actual interface instead of a vector approximation.

  player-subtitles  wall  9.0 s — Sintel cue under the controls, CC + audio
                    tags and the "Subtitles · English" toast visible
  lyrics-karaoke    wall 18.5 s — music scene mid-line, one word highlighted
  studio-eq         wall 22.2 s — Studio EQ sheet open, Bass Boost applied,
                    "Studio EQ · Bass Boost" toast visible

Usage:
    python3 scripts/capture_stills.py          # build/stills/*.png + media/*.svg
"""
import base64
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent          # Demo/scripts
sys.path.insert(0, str(HERE))
from render_video import BUILD, stage            # noqa: E402  (staging + paths)

ROOT = HERE.parent.parent                        # repo root
MEDIA = ROOT / 'media'
STILLS = BUILD / 'stills'

SHOTS = [
    ('player-subtitles', 9000),
    ('lyrics-karaoke', 18500),
    ('studio-eq', 22200),
]

SVG_TMPL = (
    '<svg xmlns="http://www.w3.org/2000/svg" '
    'viewBox="0 0 {w} {h}" width="{w}" height="{h}">\n'
    '  <defs><clipPath id="r"><rect width="{w}" height="{h}" rx="40.5"/></clipPath></defs>\n'
    '  <g clip-path="url(#r)">\n'
    '    <image width="{w}" height="{h}" href="data:{mime};base64,{b64}"/>\n'
    '  </g>\n'
    '  <rect x="0.5" y="0.5" width="{w2}" height="{h2}" rx="40" fill="none" '
    'stroke="#000" stroke-opacity=".08"/>\n'
    '</svg>\n'
)


def main():
    stage_dir = stage()
    STILLS.mkdir(parents=True, exist_ok=True)
    MEDIA.mkdir(parents=True, exist_ok=True)
    page_url = (stage_dir / 'index.html').resolve().as_uri() + '?video=1'

    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(args=['--force-device-scale-factor=2'])
        page = browser.new_page(viewport={'width': 1080, 'height': 1080},
                                device_scale_factor=2)
        page.goto(page_url)
        page.wait_for_function("document.fonts.status === 'loaded' || document.fonts.size === 0",
                               timeout=15_000)
        page.evaluate('document.fonts.ready')
        try:
            page.wait_for_function('window.SPRITES_READY === true', timeout=20_000)
        except Exception:
            pass
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))

        for name, t in SHOTS:
            page.evaluate('t => window.TL.set(t)', t)
            page.wait_for_function('window.TL.seekPending() === false', timeout=4_000)
            # neutralise the camera punch-in + tap ring for a clean full-device still
            page.evaluate("""() => {
                const cam = document.getElementById('cam');
                if (cam) cam.style.transform = 'scale(1)';
                const tf = document.getElementById('tapFlash');
                if (tf) { tf.style.opacity = '0'; }
            }""")
            out = STILLS / f'{name}.png'
            page.locator('.screen').screenshot(path=str(out))
            print(f'{name}: screen shot at wall {t} ms')

        browser.close()
        if errors:
            print('PAGE ERRORS:', errors[:3])
            sys.exit(2)

    for name, _ in SHOTS:
        png = STILLS / f'{name}.png'
        plate = STILLS / f'{name}.webp'
        im = Image.open(png)
        if im.mode in ('RGBA', 'LA', 'P'):
            im = im.convert('RGBA')
            bg = Image.new('RGB', im.size, (10, 14, 18))
            bg.paste(im, mask=im.split()[-1])
            im = bg
        else:
            im = im.convert('RGB')
        im = im.resize((309, 682), Image.LANCZOS)   # 1.34x the README display width
        im.save(plate, 'WEBP', quality=75, method=6)
        svg = MEDIA / f'{name}.svg'
        b64 = base64.b64encode(plate.read_bytes()).decode('ascii')
        svg.write_text(SVG_TMPL.format(b64=b64, mime='image/webp', w=309, h=682,
                                       w2=308, h2=681), encoding='utf-8')
        print(f'{name}: {im.size[0]}x{im.size[1]}  plate {plate.stat().st_size // 1024} KB  '
              f'svg {svg.stat().st_size // 1024} KB')

    print('stills captured ->', STILLS, '+ wrappers in', MEDIA)


if __name__ == '__main__':
    main()
