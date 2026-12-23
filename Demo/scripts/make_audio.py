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
 14.6-15.7 s transition: snare roll + noise riser into the downbeat.
 15.7-30 s   "Northern Sky" — a full-band arrangement locked to the lyric
             grid. The lyric lines are exactly one 3.4 s bar apart, so the
             song runs at 70.59 BPM with one chord per line
             (Am - F - C ... F after the seek). Drums (kick, snare, hats),
             side-chained sub bass, warm detuned pads, a delayed arp pluck
             and a bell motif carry the instrumental; the REAL vocal take
             (build/vocals/v*.wav from scripts/make_vocals.py) rides the
             karaoke windows with a produced chain — double-tracked takes,
             dotted-eighth slap delay and a Schroeder room reverb — while
             the bed ducks under it like a real mix. The scripted seek at
             wall 25.1 s lands on a fresh downbeat with an 80 ms player
             gap, and the line it interrupts fades out mid-word at the
             scrub, exactly like a real player.

Deterministic numpy synthesis + sample-exact resampling of the source audio.
"""
import wave
from pathlib import Path

import numpy as np
from scipy.signal import lfilter

from make_vocals import LYRICS as KARAOKE_LINES
from make_vocals import audible_window as lyric_window

SR = 44100
DUR = 30.0
HERE = Path(__file__).resolve().parent
BUILD = HERE.parent.parent / 'build'
OUT = BUILD / 'soundtrack.wav'

# the scripted playback windows (must mirror demo.js VIDEO_PLAY)
VIDEO_PLAY = [(2.500, 12.800), (13.700, 14.500)]
AUDIO_SWITCH = 11.400          # wall s: Original -> Music & Effects
FADE = 0.450                   # crossfade length, s

# ---- "Northern Sky" grid: one chord per lyric line, bar = 3.4 s (70.59 BPM) ----
BAR, BEAT, E8 = 3.4, 0.85, 0.425
DOT8 = BEAT * 0.75             # dotted-eighth slap delay, 0.6375 s
MUSIC_WALL = 15.7              # wall time the song starts (= song 10.0)
SEEK_WALL, SEEK_END_WALL = 25.1, 29.9

VOC_GAIN = 0.62                # vocal clip peak after normalisation
VOC_DUCK = 0.52                # music-bed level under the voice

# (wall start, wall end, chord) — post-seek re-anchors on a fresh downbeat
CHORD_SEGMENTS = [
    (15.7, 19.1, 'Am'),
    (19.1, 22.5, 'F'),
    (22.5, 25.1, 'C'),
    (25.1, 29.9, 'F'),
]
CHORDS = {                      # (sub-bass root, pad voicing)
    'Am': (55.00, [220.00, 261.63, 329.63]),
    'F':  (43.65, [174.61, 220.00, 261.63]),
    'C':  (65.41, [261.63, 329.63, 392.00]),
    'G':  (49.00, [196.00, 246.94, 293.66]),
}
# pre-chorus bell motif (wall, freq, gain) — answers the first vocal entry
BELLS = [
    (15.75, 440.00, .11), (16.175, 523.25, .09), (16.60, 659.26, .10),
    (25.25, 440.00, .09), (25.675, 523.25, .07), (26.10, 659.26, .08),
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


# ---------------------------------------------------------------- drum voices
def kick(gain=1.0):
    n = int(0.30 * SR)
    t = np.arange(n) / SR
    f = 150 * np.exp(-t / 0.045) + 42
    ph = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph) * np.exp(-t / 0.11)
    nc = int(0.004 * SR)
    click = np.random.default_rng(4).standard_normal(nc) * np.linspace(1, 0, nc)
    out = np.zeros(n)
    out[:nc] = click
    return (body + 0.45 * out) * gain


def snare(gain=1.0):
    n = int(0.20 * SR)
    t = np.arange(n) / SR
    noise = np.random.default_rng(11).standard_normal(n)
    spec = np.fft.rfft(noise)
    freqs = np.fft.rfftfreq(n, 1 / SR)
    noise = np.fft.irfft(spec * ((freqs > 180) & (freqs < 9000)), n)
    noise *= np.exp(-t / 0.07)
    body = np.sin(2 * np.pi * 195 * t) * np.exp(-t / 0.05)
    return (noise * 0.8 + body * 0.7) * gain


def hat(open_=False, gain=1.0):
    dur = 0.30 if open_ else 0.05
    n = int(dur * SR)
    noise = np.random.default_rng(23 if open_ else 5).standard_normal(n)
    spec = np.fft.rfft(noise)
    freqs = np.fft.rfftfreq(n, 1 / SR)
    noise = np.fft.irfft(spec * (freqs > 7000), n)
    decay = np.exp(-np.arange(n) / SR / (0.14 if open_ else 0.012))
    return noise * decay * gain * 0.35


# ---------------------------------------------------------------- fx helpers
def place(buf, sig, off_s, g):
    off = int(off_s * SR)
    end = min(len(buf), off + len(sig))
    if end > off:
        buf[off:end] += sig[:end - off] * g


def one_pole_lp(x, fc):
    """One-pole low-pass (used on delay throws)."""
    a = np.exp(-2 * np.pi * fc / SR)
    return lfilter([1 - a], [1, -a], x)


def comb(x, d_s, fb):
    """Feedback comb filter, chunk-wise (exact, vectorised)."""
    D = max(1, int(d_s * SR))
    y = np.array(x, dtype=np.float64)
    for s in range(D, len(y), D):
        e = min(s + D, len(y))
        y[s:e] += fb * y[s - D:e - D]
    return y


def allpass(x, d_s, g):
    D = max(1, int(d_s * SR))
    y = np.zeros_like(x)
    y[:D] = g * x[:D]
    for s in range(D, len(x), D):
        e = min(s + D, len(x))
        y[s:e] = g * x[s:e] + x[s - D:e - D] - g * y[s - D:e - D]
    return y


def room_reverb(x, mix=0.16):
    """Small Schroeder room: 4 combs + 2 allpasses, wet mixed behind the dry."""
    y = np.zeros_like(x)
    for d, fb in ((.0297, .42), (.0371, .40), (.0411, .38), (.0437, .36)):
        y += comb(x, d, fb)
    for d, g in ((.0053, .5), (.0177, .5)):
        y = allpass(y, d, g)
    peak = np.abs(y).max()
    if peak > 1e-9:
        y /= peak
    return x + y * mix


def detune_copy(x, ratio):
    """Pitch/fine-detune copy via resample, kept at the original length."""
    n = max(2, int(len(x) / ratio))
    idx = np.arange(n) / ratio
    i0 = np.minimum(idx.astype(np.int64), len(x) - 2)
    frac = np.clip(idx - i0, 0.0, 1.0)
    i1 = np.minimum(i0 + 1, len(x) - 1)
    y = x[i0] * (1 - frac) + x[i1] * frac
    out = np.zeros(len(x))
    m = min(len(out), n)
    out[:m] = y[:m]
    return out


def load_wav(path):
    with wave.open(str(path), 'rb') as w:
        sr, nch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    assert sr == SR and nch == 2 and sw == 2, f'unexpected wav shape: {sr} {nch}ch {sw * 8}bit'
    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32767.0
    return pcm.reshape(-1, 2)


def load_wav_mono(path):
    """Mono s16 44.1 kHz clip (the fitted vocal takes) as float64."""
    with wave.open(str(path), 'rb') as w:
        sr, nch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    assert sr == SR and nch == 1 and sw == 2, f'unexpected clip shape: {sr} {nch}ch {sw * 8}bit'
    return np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32767.0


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


def build_drums():
    """Groove schedule on the 3.4 s bar grid (all times clipped to the song)."""
    kicks, snares, hats = [], [], []
    for bstart, full in ((15.7, False), (19.1, True), (22.5, True)):
        bend = min(bstart + BAR, SEEK_WALL)
        kicks += [bstart, bstart + 2 * BEAT]
        if full:
            kicks.append(bstart + 3.5 * BEAT)
            snares += [bstart + BEAT, bstart + 3 * BEAT]
            hats.append((bstart + 3.5 * BEAT, True))
        for k in range(8):
            ht = bstart + k * E8
            if ht < bend - 0.02:
                hats.append((ht, False))
    # post-seek phrase re-anchors on a fresh downbeat at 25.1
    kicks += [25.1, 25.1 + 2 * BEAT, 25.1 + 2 * BAR]
    snares += [25.1 + BEAT, 25.1 + 3 * BEAT, 25.1 + BAR + BEAT]
    hats.append((25.1 + 3.5 * BEAT, True))
    for k in range(8):
        hats.append((25.1 + k * E8, False))
    cap = lambda t: [t for t in t if t < SEEK_END_WALL - 0.05]
    kicks, snares = cap(kicks), cap(snares)
    hats = [(t, o) for t, o in hats if t < SEEK_END_WALL - 0.05]
    return kicks, snares, hats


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

    # ================= "Northern Sky" — full-band arrangement =================
    kicks, snares, hats = build_drums()

    # transition: snare roll + noise riser into the downbeat
    for i in range(10):                                    # 16th-note roll, rising
        place(left, snare(.12 + .03 * i), 14.6 + i * 0.10625, .55)
        place(right, snare(.12 + .03 * i) * .9, 14.6 + i * 0.10625 + 0.002, .55)
    nn = int(1.1 * SR)
    noise = np.random.default_rng(31).standard_normal(nn)
    spec = np.fft.rfft(noise)
    freqs = np.fft.rfftfreq(nn, 1 / SR)
    noise = np.fft.irfft(spec * ((freqs > 300) & (freqs < 6000)), nn)
    noise *= np.linspace(0, .12, nn)
    place(left, noise, 14.6, 1.0)
    place(right, noise, 14.6, .85)

    # sidechain envelope: the kick pumps pads + bass + arp
    duck_env = np.ones(total)
    for kt in kicks:
        off = int(kt * SR)
        ln = min(int(0.34 * SR), total - off)
        if ln > 0:
            dip = 1 - 0.55 * np.exp(-np.arange(ln) / SR / 0.16)
            duck_env[off:off + ln] = np.minimum(duck_env[off:off + ln], dip)
    # the scripted seek is applied to the whole mix below (80 ms player gap)

    song_l = np.zeros(total)
    song_r = np.zeros(total)

    # pads: warm detuned voicings, one chord per segment
    for start, end, name in CHORD_SEGMENTS:
        dur = end - start
        root, freqs3 = CHORDS[name]
        for i, f in enumerate(freqs3):
            n = int(dur * SR)
            t = np.arange(n) / SR
            sig = np.zeros(n)
            for det, g in ((0.9985, .5), (1.0, 1.0), (1.0015, .5)):
                ph = 2 * np.pi * f * det * t
                for h, hg in ((1, 1.0), (2, .18), (3, .07)):
                    sig += g * hg * np.sin(ph * h)
            sig *= env(n, .45, .65)
            pan = .5 + .3 * np.sin(i * 2.1)
            place(song_l, sig, start, .075 * (1 - pan))
            place(song_r, sig, start, .075 * pan)

    # sub bass: sustained root per segment, re-struck each bar, side-chained
    for start, end, name in CHORD_SEGMENTS:
        root = CHORDS[name][0]
        b = start
        while b < end - 0.05:
            dur = min(BAR, end - b)
            n = int(dur * SR)
            t = np.arange(n) / SR
            sig = (np.sin(2 * np.pi * root * t) + .35 * np.sin(2 * np.pi * root * 2 * t)
                   + .12 * np.sin(2 * np.pi * root * 3 * t))
            sig = np.tanh(sig * 1.6) * env(n, .02, .18)
            g = .145 if b > 15.75 else .095
            place(song_l, sig, b, g)
            place(song_r, sig, b, g)
            b += BAR

    # arp pluck: 8th-note cycle over chord tones, ping-pong dotted-eighth delay
    arp_pattern = [0, 1, 2, 1, 3, 1, 2, 1]
    for start, end, name in CHORD_SEGMENTS:
        freqs3 = CHORDS[name][1]
        b = start
        while b < end - 0.05:
            step = int((b - start) / E8)
            tone_i = arp_pattern[step % 8]
            f = freqs3[tone_i % 3] * (2 if tone_i == 3 else 1)
            n = int(min(.5, end - b) * SR)
            t = np.arange(n) / SR
            sig = (np.sin(2 * np.pi * f * t) + .4 * np.sin(2 * np.pi * 2 * f * t)
                   + .15 * np.sin(2 * np.pi * 3 * f * t))
            sig *= np.exp(-t / .22) * np.minimum(1, np.arange(n) / (.004 * SR))
            gg = .068 * (0.62 if step % 2 else 1.0)
            place(song_l, sig, b, gg)
            place(song_r, one_pole_lp(sig, 6000), b + DOT8, gg * .5)
            b += E8

    # pre-chorus bell motif
    for bt, bf, bg in BELLS:
        n = int(1.3 * SR)
        t = np.arange(n) / SR
        sig = (np.sin(2 * np.pi * bf * t) + .3 * np.sin(2 * np.pi * bf * 2 * t)) * np.exp(-t / .5)
        place(song_l, sig, bt, bg)
        place(song_r, sig, bt + .003, bg * .8)

    # drums
    for kt in kicks:
        g = 1.15 if abs(kt - 15.7) < .02 or abs(kt - 25.1) < .02 else .92
        place(song_l, kick(g), kt, .5)
        place(song_r, kick(g), kt, .5)
    for st_ in snares:
        place(song_l, snare(1.0), st_, .26)
        place(song_r, snare(1.0), st_, .3)
    for ht, is_open in hats:
        g = .85 if not is_open else .5
        sig = hat(is_open, g)
        place(song_l, sig, ht, .10 if not is_open else .16)
        place(song_r, sig, ht + .0015, .12 if not is_open else .18)

    # intro dynamic: bar 1 sits back before the full groove
    intro = np.ones(total)
    intro[(t_all >= 15.7) & (t_all < 19.1)] = .78
    song_l *= intro
    song_r *= intro
    song_l *= duck_env
    song_r *= duck_env
    left += song_l
    right += song_r

    # ---- the real vocal take, produced and placed on the karaoke windows ----
    voc_main = np.zeros(total)          # centre take + reverb tail
    voc_wide = np.zeros(total)          # double-tracks + slap throw (for width)
    for i, (_, a, b) in enumerate(KARAOKE_LINES):
        clip = BUILD / 'vocals' / f'v{i}.wav'
        win = lyric_window(a, b)
        if not clip.exists() or win is None:
            continue
        wa, we = win
        x = load_wav_mono(clip)
        full = len(x)
        peak = float(np.abs(x).max()) if full else 0.0
        if peak <= 1e-9:
            continue
        x = x / peak * VOC_GAIN
        x = np.tanh(x * 1.6) / np.tanh(1.6)   # soft-knee vocal compression
        cap = int((we - wa) * SR)       # the seek / video end cut the line
        x = x[:cap]
        n = len(x)
        if n < 200:
            continue
        na = min(int(.06 * SR), n // 3)
        nd = min(int(.12 * SR if cap < full else .06 * SR), n - na)
        x[:na] *= np.linspace(0, 1, na)
        x[-nd:] *= np.linspace(1, 0, nd)
        place(voc_main, x, wa, 1.0)
        place(voc_main, room_reverb(x), wa, .55)
        place(voc_wide, detune_copy(x, 1.0045), wa, .30)
        place(voc_wide, detune_copy(x, 0.9955), wa, .30)
        throw = one_pole_lp(x, 3500)
        place(voc_wide, np.concatenate([np.zeros(int(DOT8 * SR)), throw]), wa, .20)

    # the bed ducks under the voice (40 ms smoothed activity envelope)
    lead = voc_main + voc_wide * .5
    if lead.any():
        act = np.convolve(np.abs(lead), np.ones(int(.04 * SR)) / (0.04 * SR), 'same')
        mx = float(act.max())
        if mx > 1e-9:
            d = 1 - (1 - VOC_DUCK) * np.clip(act / mx, 0, 1)
            left *= d
            right *= d
        left += voc_main + voc_wide
        right += voc_main + voc_wide * .45

    # the scripted seek: a full-mix 80 ms gap, then a fresh downbeat — the way
    # a real player audibly jumps when you scrub
    gap = np.ones(total)
    g0, gl = int((SEEK_WALL - 0.085) * SR), int(0.085 * SR)
    ramp = int(0.004 * SR)
    gap[g0:g0 + ramp] = np.linspace(1, 0, ramp)
    gap[g0 + ramp:g0 + gl - ramp] = 0.0
    gap[g0 + gl - ramp:g0 + gl] = np.linspace(0, 1, ramp)
    left *= gap
    right *= gap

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

    # level report per scene so the mix can be sanity-checked without ears
    def rms_db(a, b):
        seg = stereo[int(a * SR):int(b * SR)]
        r = float(np.sqrt((seg ** 2).mean())) + 1e-12
        return 20 * np.log10(r)

    print('RMS dBFS — chat %.1f | movie %.1f | riser %.1f | song %.1f | peak %.2f'
          % (rms_db(0, 2.5), rms_db(2.5, 14.5), rms_db(14.6, 15.7), rms_db(15.7, 29.5),
             float(np.abs(stereo).max())))


if __name__ == '__main__':
    main()
