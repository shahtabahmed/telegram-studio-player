#!/usr/bin/env python3
"""21 headless-Chromium assertions covering every scene of the prototype.
Run:  python3 test_proto.py   (needs playwright + chromium)"""
import asyncio, json, os
from pathlib import Path
from playwright.async_api import async_playwright

REPO = Path(__file__).resolve().parent
OUT = REPO / 'build' / 'qa'

CHECKS = [
    (0,     'chat scene, vp hidden',        "document.body.classList.contains('scene-chat') && document.getElementById('vp').style.opacity === '0'"),
    (1700,  'video expanding from thumb',   "parseFloat(document.getElementById('vp').style.opacity) === 1"),
    (4000,  'CC sheet open',                "document.getElementById('cc-sheet').style.transform === 'translateY(0%)'"),
    (6500,  'subtitle 1 shown + CC active', "document.getElementById('vp-sub').textContent === 'We should turn back before dark.' && document.getElementById('b-cc').classList.contains('active')"),
    (7680,  'controls auto-hidden',         "parseFloat(document.getElementById('vp-ctrl').style.opacity) < 0.05"),
    (8800,  'controls back + subtitle 2',   "parseFloat(document.getElementById('vp-ctrl').style.opacity) > 0.7 && document.getElementById('vp-sub').textContent === 'The fire is dying. Keep walking.'"),
    (9800,  'playing → pause icon shown',   "document.getElementById('pp-icon').innerHTML.includes('<rect')"),
    (10800, 'paused → play icon + frozen time', "document.getElementById('pp-icon').innerHTML.includes('M10 5.5v13') && document.getElementById('vp-cur').textContent === '0:56'"),
    (11500, 'resumed → pause icon back',    "document.getElementById('pp-icon').innerHTML.includes('<rect')"),
    (12700, 'audio sheet open, Original',   "document.getElementById('au-sheet').style.transform === 'translateY(0%)' && document.getElementById('au-org').classList.contains('sel')"),
    (14700, 'audio switched to DE + toast', "document.getElementById('au-de').classList.contains('sel') && document.getElementById('au-badge').classList.contains('show') && parseFloat(document.getElementById('vp-toast').style.opacity) > 0.9"),
    (16500, '+10 s skip applied',           "document.getElementById('vp-cur').textContent === '1:16'"),
    (18800, 'music player open + song bubble', "parseFloat(document.getElementById('mp').style.opacity) === 1 && document.body.classList.contains('chat2') && getComputedStyle(document.getElementById('msg-song')).display !== 'none'"),
    (19900, 'lyrics chip active',           "document.getElementById('chip-lyrics').classList.contains('hot')"),
    (20000, 'lyrics line 1 active',         "document.getElementById('ly0').classList.contains('active')"),
    (20600, 'tap-to-seek jumped to line 5', "document.getElementById('ly4').classList.contains('active')"),
    (21200, 'music paused → play icon + frozen time', "document.getElementById('mpp-icon').innerHTML.includes('M10 5.5v13') && document.getElementById('mp-t-cur').textContent === '1:24'"),
    (23400, 'EQ sheet open',                "document.getElementById('eq-sheet').getBoundingClientRect().top < 900"),
    (25350, 'bass boost +8 applied',        "document.getElementById('vl-bass').textContent === '+8.0 dB' && document.getElementById('pr-bass').classList.contains('sel')"),
    (26500, 'bass toast visible',           "parseFloat(document.getElementById('mp-toast').style.opacity) > 0.9"),
    (28850, 'back in chat, mini player',    "document.body.classList.contains('scene-chat') && parseFloat(document.getElementById('minibar').style.opacity) > 0.99"),
]

async def main():
    errors, report = [], []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        page = await browser.new_page(viewport={'width': 648, 'height': 1152})
        page.on('pageerror', lambda e: errors.append(f'PAGEERROR: {e}'))
        page.on('console', lambda m: errors.append(f'CONSOLE: {m.text}') if m.type == 'error' else None)
        await page.goto((REPO / 'index.html').as_uri() + '?video=1')
        await page.evaluate('() => document.fonts.ready')
        await page.wait_for_timeout(300)
        for t, desc, pred in CHECKS:
            ok = await page.evaluate(f'() => window.TL.set({t}) ?? ({pred})')
            report.append((t, desc, bool(ok)))
        await browser.close()

    failed = [r for r in report if not r[2]]
    for t, desc, ok in report:
        print(f'  {"PASS" if ok else "FAIL"}  t={t:>5}  {desc}')
    if errors:
        print('PAGE ERRORS:'); [print(' ', e) for e in errors]
    total = len(report); good = total - len(failed)
    print(f'{good}/{total} checks passed')
    if failed or errors:
        os.makedirs(OUT, exist_ok=True)
        (OUT / 'failures.json').write_text(json.dumps(failed, indent=2))
        raise SystemExit(1)

if __name__ == '__main__':
    asyncio.run(main())
