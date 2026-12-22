# Studio Player — for Telegram

**One player upgrade for everything you watch and hear in Telegram.**

| Video player | Music player |
| --- | --- |
| **Subtitles** — on / off / language / auto-translate | **Synced lyrics** — karaoke highlight, tap a line to seek |
| **Multi-audio** — switch any track inside the file | **Studio EQ** — Bass Boost, Vocal, Night, Spatial |

Built for the [Designers](https://t.me/designers) channel rules (*"✨ Designers × AI"*,
post **#266**): **working, ready-to-implement code + a demo video** — the demo video is
rendered **directly from this prototype**, frame by frame, with no motion-design mockups.

---

## 1. Why this feature (research summary)

- **Nobody proposed it.** A full history scan of @designers (301+ posts) found no post about
  subtitles, multi-audio, lyrics or an equalizer — the closest are a music-player-bar UI
  (2020) and voice-recording effects.
- **Telegram doesn't have it.** `documentAttributeVideo` exposes
  `round_message / supports_streaming / nosound / preload_prefix_size / video_start_ts /
  video_codec` — no subtitle or audio-track surface; `documentAttributeAudio` has only
  `voice / duration / title / performer / waveform` — no lyrics tag. There is no equalizer
  anywhere in the API or clients.
- **Demand is proven.** telegram-desktop issue **#29528** (open): *"Support for displaying
  subtitles (.srt) on video"* — YouTube-style language selection; teldrive issue **#633**
  (open): *"select embedded subtitles and audio tracks (dual audio)"*; whole third-party apps
  (Pixel Music) exist just to add synced lyrics + 10-band EQ to music stored in Telegram;
  bass-boost Telegram bots re-encode files by hand.

## 2. Feature specification (implementable as described)

### 2.1 Subtitles
- **Sources, in priority order:** ① subtitle streams embedded in the container
  (MKV/WebM: SRT/ASS/WebVTT); ② a `.srt`/`.vtt` sent in the **same album** as the video —
  clients already group media by `grouped_id`, so pairing is pure client-side logic;
  ③ **auto-translate** — reuse the voice-transcription pipeline (`messages.transcribeAudio`,
  Premium-gated, returns partial `text`) to generate captions for streamed video.
- The CC button cycles Off → last language; long list via bottom sheet (as in the demo).
- Choice is remembered per chat; styling follows the current player theme.

### 2.2 Multi-audio
- The picker lists **every audio stream in the container** with its language tag; falls back
  to `Track 1 / 2 / 3`. Switching is instant, position-preserving, no re-download (all tracks
  arrive with the file).
- Android ships ExoPlayer (track selector built in), Desktop ships MPV, iOS has
  `AVMediaSelectionGroup` — the decoders already support this; Telegram simply never exposed it.

### 2.3 Synced lyrics
- Lyrics come from ① `LRC`/`SYLT`/`USLT` tags inside the file (documents are never re-encoded),
  ② a sidecar `.lrc` sent in the same album, or ③ an opt-in provider lookup.
- Karaoke view: active line highlighted and centered, past lines dimmed, tap any line to seek
  (demonstrated in the demo at 0:20).

### 2.4 Studio EQ
- Client-side DSP (no server work, never modifies the file): 5-band parametric EQ + pre-amp.
- Presets: **Flat · Bass Boost (+8 dB low-shelf @ 80 Hz) · Vocal · Night (compressor) ·
  Spatial (stereo widener)**, plus custom sliders. Curve remembered per output device.
- Applies to music **and** videos, local or streamed — one toggle in the player, as shown.

## 3. Try it

Open `index.html` in any Chromium browser — the demo plays through the exact scenario of
the video (chat → video → CC → audio switch → music → lyrics → tap-to-seek → EQ → back to chat).
Interactive play/scrub controls appear when opened without `?video=1`.

## 4. Re-render the demo video yourself

```bash
pip install playwright && playwright install chromium
python3 scripts/render_video.py          # 867 frames @30 fps → build/studio-player-demo.mp4
```

Deterministic pipeline: a single master clock `window.TL.set(t)` drives every element, the
renderer scrubs `t` frame by frame (full-bleed 648 × 1152 phone screen @ 2× DPR → lanczos
downscale → H.264 High, yuv420p, +faststart, 28.9 s, no audio). Playback logic mirrors the
real clients: play/pause buttons always show the true state (pause bars while playing, play
triangle while paused — video AND music), pausing freezes progress, lyrics and animation,
controls auto-hide, and the transport offers ±10 s skip. Format matches the demo videos
accepted on @designers: **vertical 9:16, 1080 × 1920, 30 fps, under 46 seconds**.
No `setTimeout`, no `Math.random`, no `Date.now` — the render is stable across runs
(modulo encoder noise).

## 5. Repo map

```
index.html              interactive prototype (?video=1 = export mode)
demo.css                Telegram iOS-style UI, full-bleed 9:16 vertical format
demo.js                 deterministic timeline engine + all scene logic
fonts.css               Roboto variable font (Google Fonts CDN + system fallback)
scripts/render_video.py frame-scrub renderer + ffmpeg encoder
test_proto.py           headless-Chromium assertions (21: scenes, playback states, menus, lyrics, EQ)
POST_TEXT.md            paste-ready caption for the @designers submission
LICENSE                 MIT
```

## 6. License

MIT — see [LICENSE](LICENSE).
