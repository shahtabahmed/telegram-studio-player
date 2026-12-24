#!/usr/bin/env python3
"""Compose the demo soundtrack (30 s, stereo, 44.1 kHz WAV).

Layers:
  0- 2.5 s   quiet ambient pad (chat scene)
  2.5-14.5 s THE REAL MOVIE AUDIO: Sintel 117.5-128.9 s, sampled strictly
             through the playback clock (videoT), so pauses are silent and
             the picture never drifts from the sound. At the scripted audio
             switch (wall 11.4 s) the track crossfades from the real
             Original mix to the real Music & Effects stem (xiph.org
             Durian production assets) — the dialogue audibly drops out,
             exactly like a real player.
  14.6-15.7 s transition: snare roll + noise riser into the music scene.
  15.7-30 s   THE REAL SONG: Janji — Heroes Tonight (feat. Johnning),
             the classic NCS no-copyright release (free with credit,
             ncs.io/ht), 320 kbps master. It is sampled strictly through
             the playback clock (songT) so the demo playback — including
             the scripted seek at wall 25.1 s (80 ms player gap) — is
             sample-accurate: what the karaoke highlights in the UI is
             exactly what the mix plays. No synthesised music, no TTS
             vocals: the lyrics highlight rides the real vocal.

Deterministic sample-exact resampling of every source audio.
"""
import subprocess
import urllib.request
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

# the scripted song playback (must mirror demo.js)
MUSIC_WALL = 15.7              # wall time the music scene takes over
SONG_START = 6.9               # song position at wall 15.7 (just before line 1)
SEEK_WALL = 25.1               # scripted scrub
SEEK_SONG = 37.6               # lands just before the chorus ("We are heroes tonight")

SONG_URL = 'https://audio.ncs.io/ht/original-b3d52bae.mp3'   # NCS contentUrl, ncs.io/ht
SONG_MP3 = BUILD / 'song' / 'heroes_tonight.mp3'
SONG_WAV = BUILD / 'song' / 'heroes_tonight_44k.wav'
SONG_RMS_DB = -17.5            # level of the song section in the mix


def ensure_song() -> Path:
    """Fetch the NCS master once (8.3 MB, hotlink-stable CDN)."""
    SONG_MP3.parent.mkdir(parents=True, exist_ok=True)
    if not SONG_MP3.exists():
        print(f'downloading the NCS master: {SONG_URL}')
        req = urllib.request.Request(SONG_URL, headers={'User-Agent': 'studio-player-demo/1.0'})
        data = urllib.request.urlopen(req, timeout=120).read()
        SONG_MP3.write_bytes(data)
        print(f'saved {SONG_MP3} ({len(data) // 1024} KB)')
    if not SONG_WAV.exists():
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', str(SONG_MP3),
                        '-ar', str(SR), '-ac', '2', str(SONG_WAV)], check=True)
    return SONG_WAV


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


def place(buf, sig, off_s, g):
    off = int(off_s * SR)
    end = min(len(buf), off + len(sig))
    if end > off:
        buf[off:end] += sig[:end - off] * g


def load_wav(path):
    with wave.open(str(path), 'rb') as w:
        sr, nch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    assert sr == SR and nch == 2 and sw == 2, f'unexpected wav shape: {sr} {nch}ch {sw * 8}bit'
    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32767.0
    return pcm.reshape(-1, 2)


def resample_clock(src, clock_idx):
    """Sample-accurate linear-interp resample of src through a clock (frames)."""
    src_idx = np.clip(clock_idx, 0, len(src) - 2)
    i0 = src_idx.astype(np.int64)
    frac = (src_idx - i0)[:, None]
    return src[i0] * (1 - frac) + src[np.minimum(i0 + 1, len(src) - 1)] * frac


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


def song_clock(t_wall):
    """Song position s(wall) — mirrors demo.js songT exactly."""
    w = np.asarray(t_wall)
    s = np.where(w < MUSIC_WALL, SONG_START,
                 np.where(w < SEEK_WALL,
                          SONG_START + (w - MUSIC_WALL),
                          SEEK_SONG + (w - SEEK_WALL)))
    return s


def snare(gain=1.0):
    """Short band-limited noise burst for the scene transition roll."""
    n = int(0.20 * SR)
    t = np.arange(n) / SR
    noise = np.random.default_rng(11).standard_normal(n)
    spec = np.fft.rfft(noise)
    freqs = np.fft.rfftfreq(n, 1 / SR)
    noise = np.fft.irfft(spec * ((freqs > 180) & (freqs < 9000)), n)
    noise *= np.exp(-t / 0.07)
    body = np.sin(2 * np.pi * 195 * t) * np.exp(-t / 0.05)
    return (noise * 0.8 + body * 0.7) * gain


def main():
    total = int(DUR * SR)
    left = np.zeros(total)
    right = np.zeros(total)
    t_all = np.arange(total) / SR

    # ---- real movie audio, sampled through the playback clock ----
    eng = load_wav(BUILD / 'seg-eng.wav')
    me = load_wav(BUILD / 'seg-me.wav')
    eng_s = resample_clock(eng, video_clock(t_all) * SR)
    me_s = resample_clock(me, video_clock(t_all) * SR)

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

    # ---- scene transition into the music player (wall 14.6-15.7) ----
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

    # ================= the REAL song, sampled through the playback clock =================
    song = load_wav(ensure_song())

    # level-match the mastered track to the mix (measured on the played span)
    played = song_clock(np.arange(total) / SR) * SR
    probe = np.clip(played, 0, len(song) - 2)
    i0 = probe.astype(np.int64)
    seg = song[i0]
    seg_rms = float(np.sqrt((seg ** 2).mean())) + 1e-12
    target = 10 ** (SONG_RMS_DB / 20)
    song_gain = target / seg_rms
    print(f'song level-matched: source RMS {20 * np.log10(seg_rms):.1f} dBFS -> '
          f'{SONG_RMS_DB} dBFS (gain {song_gain:.3f})')

    song_s = resample_clock(song, played)

    # music-scene envelope: 150 ms fade-in at the scene cut, runs to the end
    mus = np.clip((t_all - MUSIC_WALL) / .20, 0, 1)
    song_s *= mus[:, None] * song_gain

    left += song_s[:, 0]
    right += song_s[:, 1]

    # the scripted seek: a full-mix 80 ms gap, then the scrub lands on the
    # chorus — the way a real player audibly jumps when you seek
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

    # soft clip to headroom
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
    print('credit: Janji — Heroes Tonight (feat. Johnning) [NCS Release], ncs.io/ht')


if __name__ == '__main__':
    main()
