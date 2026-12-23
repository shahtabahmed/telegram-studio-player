#!/usr/bin/env python3
"""Compose the demo soundtrack (30 s, stereo, 44.1 kHz WAV).

Layers:
  0- 2.5 s   quiet ambient pad (chat scene)
  2.5-14.5 s THE REAL MOVIE AUDIO: Sintel 117.5-128.9 s, sampled strictly
             through the playback clock (videoT), so pauses are silent and
             the picture never drifts from the sound. At the scripted audio
             switch (wall 11.4 s) the track crossfades from the real
             Original mix to the real Music & Effects stem (blender.org) —
             the dialogue audibly drops out, exactly like a real player.
 15.7-30 s   "Northern Sky": warm pad + pentatonic pluck melody that follows
             the karaoke lyric lines, with a soft swell after the lyric seek.

Deterministic numpy synthesis + sample-exact resampling of the source audio.
"""
import wave
from pathlib import Path

import numpy as np

SR = 44100
DUR = 30.0
HERE = Path(__file__).resolve().parent
BUILD = HERE.parent.parent / 'build'
OUT = BUILD / 'soundtrack.wav'

# the scripted playback windows (must mirror demo.js VIDEO_PLAY)
VIDEO_PLAY = [(2.500, 12.800), (13.700, 14.500)]
AUDIO_SWITCH = 11.400          # wall s: Original -> Music & Effects
FADE = 0.450                   # crossfade length, s

# A minor pentatonic on A3 (220 Hz)
SCALE = [220.0, 261.63, 293.66, 329.63, 392.0, 440.0]

# melody notes (start, dur, scale idx, gain) — aligned to the lyric lines
MELODY = [
    (17.10, 1.5, 3, .50), (18.65, 1.2, 2, .42), (20.05, 1.6, 4, .50),
    (21.70, 1.3, 3, .42), (23.10, 1.7, 5, .52), (24.85, 1.3, 4, .44),
    (26.30, 1.6, 3, .50), (28.35, 1.4, 5, .52), (29.85, 1.6, 4, .50),
    (26.30, 1.6, 5, .30), (28.35, 1.4, 4, .28),
]
PAD_CHORDS = [  # (start, dur, [freqs])
    (15.7, 4.6, [110.0, 220.0, 261.63]),
    (20.3, 4.6, [98.0, 196.0, 233.08]),
    (24.9, 4.6, [110.0, 220.0, 329.63]),
    (28.2, 1.8, [130.81, 261.63, 392.0]),
]


def env(n, a, d, sr=SR):
    e = np.ones(n)
    na, nd = int(a * sr), int(d * sr)
    if na > 0:
        e[:na] = np.linspace(0, 1, na)
    if nd > 0:
        e[-nd:] *= np.linspace(1, 0, nd)
    return e


def tone(freq, dur, gain, harmonics=((1, 1.0), (2, .35), (3, .12)), a=.02, d=.15):
    n = int(dur * SR)
    t = np.arange(n) / SR
    sig = np.zeros(n)
    ph = 2 * np.pi * freq * t
    for h, g in harmonics:
        sig += g * np.sin(ph * h)
    return sig * gain * env(n, a, d)


def load_wav(path):
    with wave.open(str(path), 'rb') as w:
        sr, nch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    assert sr == SR and nch == 2 and sw == 2, f'unexpected wav shape: {sr} {nch}ch {sw * 8}bit'
    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32767.0
    return pcm.reshape(-1, 2)


def video_clock(t_wall):
    """Playback clock v(wall) — piecewise linear, mirrors demo.js videoT."""
    bp_w = [0.0]
    bp_v = [0.0]
    v = 0.0
    for a, b in VIDEO_PLAY:
        bp_w += [a, b]
        bp_v += [v, v + (b - a)]
        v += b - a
    bp_w.append(DUR + 1)
    bp_v.append(v)
    return np.interp(t_wall, bp_w, bp_v)


def main():
    total = int(DUR * SR)
    left = np.zeros(total)
    right = np.zeros(total)
    t_all = np.arange(total) / SR

    # ---- real movie audio, sampled through the playback clock ----
    eng = load_wav(BUILD / 'seg-eng.wav')
    me = load_wav(BUILD / 'seg-me.wav')
    src_idx = video_clock(t_all) * SR                      # seg starts at movie 117.5
    src_idx = np.clip(src_idx, 0, min(len(eng), len(me)) - 2)
    i0 = src_idx.astype(np.int64)
    frac = (src_idx - i0)[:, None]
    eng_s = eng[i0] * (1 - frac) + eng[np.minimum(i0 + 1, len(eng) - 1)] * frac
    me_s = me[i0] * (1 - frac) + me[np.minimum(i0 + 1, len(me) - 1)] * frac

    # crossfade Original -> M&E at the scripted switch
    k = np.clip((t_all - AUDIO_SWITCH) / FADE, 0, 1)
    k = k * k * (3 - 2 * k)                                # smoothstep
    movie = eng_s * (1 - k[:, None]) + me_s * k[:, None]

    # play/pause + scene envelopes (150 ms edges, real player behaviour)
    play = np.zeros(total)
    for a, b in VIDEO_PLAY:
        play += np.clip((t_all - a) / .15, 0, 1) * np.clip((b - t_all) / .15, 0, 1)
    play = np.clip(play, 0, 1)
    scene = np.clip((t_all - 2.5) / .25, 0, 1) * np.clip((14.7 - t_all) / .3, 0, 1)
    movie *= (play * scene * 1.55)[:, None]
    left += movie[:, 0]
    right += movie[:, 1]

    # ambient bed from 0 s, ducked under the movie and the music
    bed = tone(110, DUR, .10, harmonics=((1, 1.0), (2, .22)), a=2.5, d=3.0)
    bed += tone(164.81, DUR, .06, harmonics=((1, 1.0),), a=3.0, d=3.0)
    bed += tone(220, DUR, .045, harmonics=((1, 1.0),), a=3.5, d=3.0)
    duck = np.where(t_all < 15.7, np.where(t_all > 2.5, .20, 1.0),
                    np.clip(1 - (t_all - 15.7) / 1.2 * .45, .55, 1))
    lfo = 1 + .12 * np.sin(2 * np.pi * .18 * t_all)
    bed *= duck * lfo
    left += bed * .9
    right += bed * .9

    # pads (slightly detuned L/R for width)
    for start, dur, freqs in PAD_CHORDS:
        for i, f in enumerate(freqs):
            sig = tone(f, dur, .14, a=.6, d=.9)
            off = int(start * SR)
            pan = .5 + .25 * np.sin(i * 2.1)
            end = min(total, off + len(sig))
            if end > off:
                left[off:end] += sig[:end - off] * (1 - pan)
                right[off:end] += sig[:end - off] * pan

    # pluck melody
    def add(buf, sig, off, g):
        end = min(total, off + len(sig))
        if end > off:
            buf[off:end] += sig[:end - off] * g

    for start, dur, idx, gain in MELODY:
        f = SCALE[idx]
        sig = tone(f, dur, gain, harmonics=((1, 1.0), (2, .28), (4, .10)), a=.006, d=dur * .55)
        off = int(start * SR)
        add(left, sig, off, .62)
        add(right, sig, off, .38)
        sig2 = tone(f * 2, dur * .8, gain * .3, a=.006, d=dur * .5)
        add(left, sig2, off, .3)
        add(right, sig2, off, .45)

    # gentle master fade-out
    fade = np.ones(total)
    nf = int(1.2 * SR)
    fade[-nf:] = np.linspace(1, 0, nf)
    left *= fade
    right *= fade

    # soft clip to -14 LUFS-ish peak
    peak = max(np.abs(left).max(), np.abs(right).max(), 1e-9)
    k = 0.85 / peak
    stereo = np.stack([left * k, right * k], axis=1)
    pcm = (stereo * 32767).astype(np.int16)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT), 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print(f'wrote {OUT} ({OUT.stat().st_size // 1024} KB)')


if __name__ == '__main__':
    main()
