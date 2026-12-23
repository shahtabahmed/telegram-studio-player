#!/usr/bin/env python3
"""Generate the REAL vocal take for the karaoke demo ("Northern Sky").

For every lyric line (must mirror demo.js LYRICS_RAW) this script
  1. synthesizes the line with the z-ai TTS engine (`z-ai tts`, English voice),
  2. trims leading/trailing silence,
  3. tempo-fits the take (ffmpeg atempo — pitch-preserving) to the line's
     exact song window so the vocal lands on the karaoke sweep,
  4. applies the vocal chain (high-pass, soft low-pass, light room echo)
     and writes build/vocals/v<i>.wav (44.1 kHz mono s16).

Only the lines actually audible in the 30 s cut are mixed by make_audio.py
(lines whose song window maps inside the scripted playback clock); all eight
are generated anyway so any future cut can pull them from cache.

Usage:
    python3 scripts/make_vocals.py [--force]
    python3 scripts/make_vocals.py --only 0        # regenerate one line

Requires the `z-ai` CLI (text-to-speech) and ffmpeg on PATH.
"""
import argparse
import json
import subprocess
import sys
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEMO = HERE.parent
BUILD = DEMO.parent / 'build'
OUT = BUILD / 'vocals'

SR = 44100

# lyric lines + song windows (s) — MUST mirror demo.js LYRICS_RAW exactly
LYRICS = [
    ('Northern lights above the bay',       11.0, 14.2),
    ('Paint the water silver-grey',         14.6, 17.6),
    ('We were dancing on the pier',         18.0, 21.0),
    ('To a rhythm only we could hear',      21.4, 24.4),
    ('Cold air burning in my chest',        24.8, 27.8),
    ('You said we would never settle less', 28.2, 31.4),
    ('And the sky gave us the cue',         31.6, 34.6),
    ('Every colour pointing to you',        35.0, 38.2),
]

# scripted music clock — must mirror demo.js MUSIC_START_*/SEEK_*
MUSIC_START_WALL, MUSIC_START_SONG = 15.7, 10.0
SEEK_WALL, SEEK_SONG = 25.1, 28.2
VIDEO_END = 29.9               # last moment audio is mixed

VOICE, SPEED = 'jam', 0.72     # warm English voice, ballad pace (raw takes
                               # then land within ~±5% of the line windows,
                               # so atempo stays near 1.0 — no artefacts)
FIT_MARGIN = 0.05              # s of breathing room before the next line


def run(cmd, **kw):
    subprocess.run(cmd, check=True, capture_output=True, **kw)


def song_to_wall(s):
    """Inverse of demo.js songT() — song seconds -> wall seconds."""
    if s < SEEK_SONG:
        return MUSIC_START_WALL + (s - MUSIC_START_SONG)
    return SEEK_WALL + (s - SEEK_SONG)


# song seconds the scripted clock actually plays before the seek jumps
PRE_SEEK_END_SONG = MUSIC_START_SONG + (SEEK_WALL - MUSIC_START_WALL)   # 19.4


def audible_window(a, b):
    """Wall-clock [start, end] this line is actually heard, or None.

    The scripted clock plays song ranges [10.0, 19.4) (pre-seek) and
    [28.2, 30.0] (post-seek); the seek jumps over 19.4-28.2, so lines whose
    windows fall inside the gap are never heard and must not be mixed."""
    # pre-seek played range
    lo = max(a, MUSIC_START_SONG)
    if lo < SEEK_SONG and lo < PRE_SEEK_END_SONG:
        hi = min(b, PRE_SEEK_END_SONG)
        if lo < hi:
            return (song_to_wall(lo), min(song_to_wall(hi), VIDEO_END))
    # post-seek played range
    lo2 = max(a, SEEK_SONG)
    if lo2 < b:
        wa = song_to_wall(lo2)
        if wa < VIDEO_END:
            return (wa, min(song_to_wall(b), VIDEO_END))
    return None


def trimmed_duration(path):
    run(['ffmpeg', '-y', '-v', 'error', '-i', str(path), '-af',
         'silenceremove=start_periods=1:start_threshold=-45dB,'
         'areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse',
         '-ar', str(SR), '-ac', '1', '-sample_fmt', 's16', str(path.with_suffix('.trim.wav'))])
    with wave.open(str(path.with_suffix('.trim.wav')), 'rb') as w:
        return w.getnframes() / w.getframerate()


def synth(text, raw):
    run(['z-ai', 'tts', '-i', text, '-o', str(raw), '--voice', VOICE,
         '--speed', str(SPEED), '--format', 'wav'])


def fit(raw, target, out):
    d = trimmed_duration(raw)
    tempo = d / target if target > 0 else 1.0
    tempo = max(0.6, min(1.9, tempo))
    chain = [
        'silenceremove=start_periods=1:start_threshold=-45dB',
        'areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse',
        f'atempo={tempo:.5f}',
        'highpass=f=100', 'lowpass=f=11000',
        'aecho=0.8:0.45:120:0.18',
    ]
    run(['ffmpeg', '-y', '-v', 'error', '-i', str(raw), '-af', ','.join(chain),
         '-ar', str(SR), '-ac', '1', '-sample_fmt', 's16', str(out)])
    with wave.open(str(out), 'rb') as w:
        dur = w.getnframes() / w.getframerate()
    return d, tempo, dur


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--force', action='store_true', help='regenerate cached takes')
    ap.add_argument('--only', type=int, default=None, help='regenerate a single line index')
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    if not BUILD.exists():
        BUILD.mkdir(parents=True, exist_ok=True)

    report = []
    for i, (text, a, b) in enumerate(LYRICS):
        if args.only is not None and i != args.only:
            continue
        win = audible_window(a, b)
        raw = OUT / f'raw{i}.wav'
        out = OUT / f'v{i}.wav'
        if args.force or args.only is not None or not out.exists():
            print(f'[{i}] tts: "{text}"  voice={VOICE} speed={SPEED}', flush=True)
            synth(text, raw)
            target = (b - a) - FIT_MARGIN
            raw_d, tempo, out_d = fit(raw, target, out)
        else:
            with wave.open(str(out), 'rb') as w:
                out_d = w.getnframes() / w.getframerate()
            raw_d = tempo = None
        if win:
            report.append({'i': i, 'wall': [round(win[0], 3), round(win[1], 3)],
                           'dur': round(out_d, 3), 'text': text})
            print(f'[{i}] fit -> v{i}.wav {out_d:.2f}s  audible wall '
                  f'{win[0]:.2f}-{win[1]:.2f}s  (raw {raw_d if raw_d else "?"}s, tempo {tempo})')
        else:
            print(f'[{i}] cached v{i}.wav {out_d:.2f}s  (not audible in the 30 s cut)')

    (BUILD / 'vocals_report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f'\nvocals ready in {OUT} — make_audio.py mixes lines '
          f'{", ".join(str(r["i"]) for r in report)}')


if __name__ == '__main__':
    sys.exit(main())
