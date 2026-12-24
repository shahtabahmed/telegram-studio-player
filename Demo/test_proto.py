#!/usr/bin/env python3
"""Headless-Chromium QA suite for the Studio Player demo (21+ assertions).

Runs Demo/index.html?video=1, scrubs the master clock through the scripted
timeline and asserts states, playback logic, determinism and hygiene.
Exit code 0 = all green.

Usage: python3 test_proto.py
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

RESULTS = []


def check(name, ok, info=''):
    RESULTS.append((name, bool(ok), info))
    print(('PASS  ' if ok else 'FAIL  ') + name + ((' — ' + str(info)) if info and not ok else ''))


def main():
    from playwright.sync_api import sync_playwright

    url = (HERE / 'index.html').resolve().as_uri() + '?video=1'
    errors = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width': 1080, 'height': 1080})
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
        page.goto(url)
        page.wait_for_function("document.fonts.status === 'loaded' || document.fonts.size === 0", timeout=15000)
        page.evaluate('document.fonts.ready')

        # 1 — zero runtime errors
        check('no js errors on load', not errors, errors[:3])

        # 2 — hygiene: no non-deterministic constructs
        src = (HERE / 'demo.js').read_text()
        bad = re.findall(r'setTimeout|setInterval|Math\\.random|Date\\.now', src)
        check('demo.js has no setTimeout/interval/random/Date.now', not bad, bad)

        # 3 — export mode kills CSS transitions/animations
        tr = page.evaluate("getComputedStyle(document.querySelector('.vp-center')).transitionDuration")
        check('export mode disables transitions', tr == '0s', tr)

        # 4 — determinism: scrubbing back reproduces the exact DOM
        page.evaluate('window.TL.set(5000)')
        a = page.evaluate("document.querySelector('.stage').outerHTML")
        page.evaluate('window.TL.set(13000)')
        page.evaluate('window.TL.set(5000)')
        b = page.evaluate("document.querySelector('.stage').outerHTML")
        check('deterministic scrub (identical DOM)', a == b, 'DOM differs')

        # 5 — device mockup present
        check('dynamic island rendered', page.evaluate("!!document.querySelector('.island')"))
        check('status bar shows 9:41', page.inner_text('.st-time') == '9:41')

        # 6 — chat scene is the opening shot
        page.evaluate('window.TL.set(1000)')
        check('chat visible at t=1.0s', page.evaluate("document.getElementById('scChat').style.opacity") == '1')
        check('video thumbnail present', page.is_visible('#videoThumb'))
        check('music bubble titled Heroes Tonight', page.inner_text('#musicBubble b') == 'Heroes Tonight', page.inner_text('#musicBubble b'))
        check('music file is its own message (real Telegram behaviour)',
              page.evaluate("document.getElementById('musicBubble').closest('.msg') !== "
                            "document.getElementById('videoThumb').closest('.msg')"))
        check('music bubble not clipped at the screen edge',
              page.evaluate("""(() => {
                const b = document.getElementById('musicBubble').getBoundingClientRect();
                const s = document.querySelector('.screen').getBoundingClientRect();
                return b.right <= s.right - 6 && b.left >= s.left + 6;
              })()"""))

        # 7 — punch-in opens the video player playing, then expands full-bleed
        page.evaluate('window.TL.set(3000)')
        cam = page.evaluate('window.TL.debug(3000).cam')
        check('camera expands full-bleed (2.55x)', abs(cam - 2.55) < 0.03, cam)
        check('player scene visible', float(page.evaluate("document.getElementById('scPlayer').style.opacity")) > 0.9)
        check('transport shows PAUSE bars while playing',
              page.evaluate("!document.getElementById('btnPlay').classList.contains('paused')"))
        page.evaluate('window.TL.set(6200)')
        cam = page.evaluate('window.TL.debug(6200).cam')
        check('device shot at 1.34x after expansion', abs(cam - 1.34) < 0.03, cam)

        # 8 — timestamps tick and slider follows (real movie position 117.5 + v)
        page.evaluate('window.TL.set(3500)')
        check('elapsed reads 1:59 (real Sintel timecode)', page.inner_text('#vpElapsed') == '1:59', page.inner_text('#vpElapsed'))
        w = float(page.evaluate("parseFloat(document.getElementById('vpFill').style.width)"))
        check('slider follows movie position', 10 < w < 20, w)

        # 9 — controls auto-hide after 3 s, return on tap
        page.evaluate('window.TL.set(5800)')
        check('controls auto-hidden', float(page.evaluate("document.getElementById('vpTop').style.opacity")) == 0)
        page.evaluate('window.TL.set(6500)')
        check('controls visible again after tap', float(page.evaluate("document.getElementById('vpTop').style.opacity")) > 0.9)

        # 10 — subtitles sheet: 4 options, English selectable
        page.evaluate('window.TL.set(7400)')
        check('CC sheet open', page.evaluate("document.getElementById('sheetCC').style.transform") == 'translateY(0%)',
              page.evaluate("document.getElementById('sheetCC').style.transform"))
        page.evaluate('window.TL.set(7900)')
        check('English row selected', page.evaluate("document.querySelector('.row[data-cc=en]').classList.contains('sel')"))

        # 11 — official English subtitle renders over the letterboxed strip
        page.evaluate('window.TL.set(8600)')
        check('subtitle visible', page.evaluate("document.getElementById('vpSub').style.opacity") == '1')
        check('subtitle text is the real VTT cue',
              page.inner_text('#vpSubText') == 'You\u2019re lucky your blood\u2019s still flowing.',
              page.inner_text('#vpSubText'))
        check('CC badge lit', page.evaluate("document.getElementById('btnCC').classList.contains('on')"))
        check('toast announces subtitles', page.inner_text('#toastText') == 'Subtitles · English')

        # 12 — next official cue swaps text (movie position driven)
        page.evaluate('window.TL.set(10300)')
        check('next cue text (Thank you.)', page.inner_text('#vpSubText') == 'Thank you.', page.inner_text('#vpSubText'))

        # 13 — audio-track sheet: the two REAL Sintel tracks
        page.evaluate('window.TL.set(11200)')
        rows = page.evaluate("document.querySelectorAll('#sheetAudio .row').length")
        check('audio sheet lists 2 real tracks', rows == 2, rows)
        check('Original selected before the switch', page.evaluate("document.querySelector('.row[data-aud=orig]').classList.contains('sel')"))

        # 14 — switching to Music & Effects
        page.evaluate('window.TL.set(12000)')
        check('Music & Effects selected', page.evaluate("document.querySelector('.row[data-aud=me]').classList.contains('sel')"))
        check('audio tag flips to M&E', page.inner_text('#vpAudioTag') == 'Music & Effects')
        check('toast announces the switch', page.inner_text('#toastText') == 'Audio · Music & Effects')

        # 15 — pause freezes everything, icons flip
        v1 = page.evaluate('window.TL.debug(13000).videoT')
        v2 = page.evaluate('window.TL.debug(13600).videoT')
        check('pause freezes video clock', abs(v1 - v2) < 1e-9, (v1, v2))
        page.evaluate('window.TL.set(13000)')
        check('transport shows PLAY triangle while paused',
              page.evaluate("document.getElementById('btnPlay').classList.contains('paused')"))

        # 16 — resume
        page.evaluate('window.TL.set(14000)')
        check('playing again after resume', page.evaluate('window.TL.debug(14000).videoPlaying'))

        # 17 — back to chat
        page.evaluate('window.TL.set(15200)')
        cam = page.evaluate('window.TL.debug(15200).cam')
        check('camera back at 1.0x', abs(cam - 1.0) < 0.03, cam)

        # 18 — music scene with karaoke lyrics
        page.evaluate('window.TL.set(16100)')
        cam = page.evaluate('window.TL.debug(16100).cam')
        check('music device shot at 1.28x', abs(cam - 1.28) < 0.03, cam)
        check('music scene visible', float(page.evaluate("document.getElementById('scMusic').style.opacity")) > 0.9)
        check('10 lyric lines built (real LRCLIB verse + chorus)', page.evaluate("document.querySelectorAll('.lrc-line').length") == 10)
        check('elapsed reads 0:07', page.inner_text('#muElapsed') == '0:07', page.inner_text('#muElapsed'))
        check('track title is Heroes Tonight', page.inner_text('.mu-meta b') == 'Heroes Tonight')

        # 19 — karaoke word highlight
        page.evaluate('window.TL.set(19000)')
        info = page.evaluate('window.TL.debug(19000)')
        check('line 1 active', info['lyric'] == 0, info['lyric'])
        hot = page.evaluate("document.querySelectorAll('.lrc-line')[0].querySelectorAll('.w.hot').length")
        check('word-level highlight running', hot == 1, hot)

        # 20 — Studio EQ
        page.evaluate('window.TL.set(20500)')
        cols = page.evaluate("document.querySelectorAll('.eq-col').length")
        chips = page.evaluate("document.querySelectorAll('.chip').length")
        check('EQ has 10 bands and 5 presets', cols == 10 and chips == 5, (cols, chips))
        page.evaluate('window.TL.set(22000)')
        check('Bass Boost preset selected',
              page.evaluate("document.querySelector('.chip[data-eq=bass]').classList.contains('sel')"))
        eq0 = page.evaluate('window.TL.debug(22000).eq[0]')
        check('band 1 settled at +8.5 dB', abs(eq0 - 8.5) < 0.01, eq0)
        h = page.evaluate("parseFloat(document.querySelectorAll('.eq-fill')[0].style.height)")
        check('slider fill follows gain', h > 30, h)
        check('EQ toast', page.inner_text('#toastText') == 'Studio EQ · Bass Boost')

        # 21 — tap-to-seek lands on the chorus of the real song
        page.evaluate('window.TL.set(25600)')
        info = page.evaluate('window.TL.debug(25600)')
        check('seek lands on the chorus line', info['lyric'] == 8, info['lyric'])
        check('song clock jumped to the chorus', info['songT'] > 37.0, info['songT'])
        check('seek toast', page.inner_text('#toastText') == 'Seek · 0:38')
        check('chorus line text is the real lyric',
              page.inner_text(".lrc-line:nth-child(9)") == 'We are heroes tonight',
              page.inner_text(".lrc-line:nth-child(9)"))

        # 22 — outro returns to chat with the now-playing header
        page.evaluate('window.TL.set(29000)')
        check('chat visible at the end', page.evaluate("document.getElementById('scChat').style.opacity") == '1')
        check('now-playing header shown', page.evaluate("document.getElementById('chatMini').classList.contains('show')"))

        # 23 — no leaked NaN/undefined in inline styles
        html_out = page.evaluate("document.querySelector('.stage').outerHTML")
        leaked = [tok for tok in ('NaN', 'undefined') if tok in html_out]
        check('no NaN/undefined leaks', not leaked, leaked)

        # 24 — Telegram skin: wallpaper, doodle pattern, pill header, ticks
        check('chat wallpaper gradient',
              page.evaluate("getComputedStyle(document.getElementById('scChat')).backgroundImage.includes('linear-gradient')"))
        check('doodle pattern layer',
              page.evaluate("getComputedStyle(document.querySelector('.sc-chat'), '::before').backgroundImage.includes('svg+xml')"))
        check('centered pill header', page.evaluate("!!document.querySelector('.nav-pill')"))
        check('call + video icons in nav',
              page.evaluate("!!document.querySelector('.nav-call') && !!document.querySelector('.nav-video')"))
        check('double read ticks on outgoing bubble', page.evaluate("!!document.querySelector('.ticks')"))
        check('inline timestamps on bubbles',
              page.evaluate("!!document.querySelector('.meta-in') && !!document.querySelector('.meta-out')"))
        check('emoji message present', page.evaluate("!!document.getElementById('emojiPop')"))
        page.evaluate('window.TL.set(2000)')
        check('emoji popped in by t=2.0s',
              page.evaluate("document.getElementById('emojiPop').style.opacity") == '1')
        page.evaluate('window.TL.set(800)')
        check('emoji hidden before its beat',
              page.evaluate("document.getElementById('emojiPop').style.opacity") == '0')

        # 25 — real movie frames: baked Sintel sprite sheets scrub with the clock
        nsp = page.evaluate('window.SPRITES.length')
        check('8 baked sprite sheets loaded', nsp == 8, nsp)
        check('all sheets decoded (SPRITES_READY)', page.evaluate('window.SPRITES_READY') == True,
              page.evaluate('window.SPRITES_READY'))
        page.evaluate('window.TL.set(3000)')
        bp1 = page.evaluate("document.getElementById('vidFrame').style.backgroundPosition")
        page.evaluate('window.TL.set(3500)')
        bp2 = page.evaluate("document.getElementById('vidFrame').style.backgroundPosition")
        check('movie frame advances with the master clock', bp1 != bp2, (bp1, bp2))
        page.evaluate('window.TL.set(3000)')
        bp3 = page.evaluate("document.getElementById('vidFrame').style.backgroundPosition")
        check('movie frame scrub deterministic', bp1 == bp3, (bp1, bp3))
        check('letterbox strip geometry (2.35:1 contained)',
              page.evaluate("Math.abs(document.getElementById('vidFrame').getBoundingClientRect().height / "
                            "document.getElementById('vidFrame').getBoundingClientRect().width - 272/640) < 0.01"))
        page.evaluate('window.TL.set(1000)')
        check('chat thumbnail uses the plate or the fallback',
              page.evaluate(
                  "getComputedStyle(document.getElementById('thumbCamp')).backgroundImage"
                  ".includes('data:image') || document.documentElement.classList.contains('noimg-camp')"))

        browser.close()

    # summary
    fails = [name for name, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
    if fails or errors:
        for f in fails:
            print('  FAILED:', f)
        sys.exit(1)
    print('all green')


if __name__ == '__main__':
    main()
