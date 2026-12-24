# Studio Player — subtitles, multi-audio, synced lyrics and Studio EQ for Telegram

**One player upgrade for everything you watch and hear in Telegram.** Any video gets subtitles
and every audio track the file carries. Any song gets lyrics that scroll word by word, and a
10-band equalizer that remembers itself per headphones. Built as a patch for
[Telegram-iOS](https://github.com/TelegramMessenger/Telegram-iOS), written in the client's own
components and audio pipeline.

| Video player | Music player |
| --- | --- |
| **Subtitles** — on / off / language / auto-translate | **Synced lyrics** — karaoke highlight, tap a line to seek |
| **Multi-audio** — switch any track inside the file | **Studio EQ** — Bass Boost, Vocal, Night, Spatial |

| Subtitles over the video | Word-level karaoke | Studio EQ |
| --- | --- | --- |
| <img src="media/player-subtitles.svg" width="230"> | <img src="media/lyrics-karaoke.svg" width="230"> | <img src="media/studio-eq.svg" width="230"> |

▶︎ **Demo**: a 30-second square demo video (1080 × 1080, 60 fps) and the interactive prototype
it is rendered from — both in this repo, see [Demo/](Demo). The player in the demo runs
**real content**: Sintel (© Blender Foundation, CC-BY) with its official English subtitles and
its real Original / Music & Effects audio tracks, and the music demo plays the real NCS release
**Janji — Heroes Tonight (feat. Johnning)** with its real LRCLIB-synced lyrics.

## Why this belongs in Telegram

Telegram moves entire media libraries, but its player still pretends every video has one voice
and every song has no words:

- **Subtitles: nothing.** telegram-desktop has an open feature request with no movement
  ([#29528](https://github.com/telegramdesktop/tdesktop/issues/29528), *"Support for displaying
  subtitles (.srt) on video"*), teldrive, a Telegram storage front-end, got the same ask
  ([#633](https://github.com/tgdrive/teldrive/issues/633), *"select embedded subtitles and audio
  tracks (dual audio)"*). The official Android client greps to zero hits for `Subtitle`,
  `WebVTT` or `subrip` — its HLS master playlist is assembled client-side from video-only
  renditions, and MKV streaming sits behind a beta toggle (`SharedConfig.streamMkv`) with no
  extractor support for embedded tracks.
- **Multi-audio: shipped by one TV app only.** Tevegram ("Telegram for TV", 1M+ installs) and
  its sibling Oklu sell exactly this on Android TV — *"every audio track and subtitle of your
  MKV and MP4 files, and the .srt files next to your videos"*. It exists, people pay for it,
  and the official clients still can't do it.
- **Lyrics + EQ: nobody has both.** exteraGram ships word-by-word karaoke lyrics off LRCLIB
  ([v13.2.2](https://github.com/exteraSquad/exteraGram/releases/tag/v13.2.2), 7 lyrics sources);
  OwlGram, Swiftgram and Nekogram ship neither lyrics nor an equalizer. The two features have
  never shipped together in a Telegram client — here they do, and they share one player surface.

On iOS the ground work is already done: the audio graph already contains an `NBandEQ` unit
that today only adds a fixed +12 dB loudness boost, and the FFmpeg source layer already
enumerates streams — it just throws every audio stream except the first away.

## How it works

### Subtitles

`StudioSubtitles.swift` holds the format work: a SubRip/WebVTT cue parser that sorts, clips
overlapping tails and answers `cue(at:)` with a binary search, so a 2-hour film costs O(log n)
per frame. Tracks come from three places, in priority order:

1. **Embedded streams.** `FFMpegMediaFrameSourceContext` currently keeps only the first audio
   stream and never looks at subtitle streams (`break` at the end of the audio loop). The patch
   keeps *all* audio streams and adds a subtitle pass: cue text comes out of the stream's
   extrinsic data, language tags from the container metadata, and `FFMpegAVFormatStreamType`
   gains a `.subtitle` case in FFMpegBinding.
2. **A `.srt`/`.vtt` sent in the same album.** Clients already group media by `grouped_id`, so
   pairing a subtitle document with the video next to it is pure client-side logic — no server
   change, and it works for streamed videos too.
3. **Auto-generated captions** through the transcription pipeline that already exists
   (`_internal_transcribeAudioFile`, Premium-gated, partial results via the `isPending` flag) —
   the same service voice messages use, pointed at a video's audio.

The CC badge cycles off → last language; long lists open the picker sheet
(`StudioPlayerTrackSheet`, built from `ResizableSheetComponent` + `ListSectionComponent` in the
`.glass` style). The choice is remembered per chat.

### Multi-audio

The decoding context now returns `audioStreams: [StreamContext]` — every stream the container
carries — while `audioStream` stays the active one, so every existing decode path keeps
working. `setPreferredAudioStream(_:)` swaps the active `StreamContext` at the current packet
cursor: no re-open, no re-download, the position slider never moves. All tracks arrive with
the file, so switching a dub is as instant as switching a quality. Android ships ExoPlayer
(Media3 track selector built in), Desktop ships MPV — each client gets this nearly for free;
this patch is the iOS side.

### Synced lyrics

`StudioLyrics.swift` parses LRC — line tags `[mm:ss.xx]` plus the **A2 extension's** word tags
`<mm:ss.xx>` for word-level karaoke, with `offset:` handling. Sources: `USLT`/`SYLT` tags
inside the file (documents are never re-encoded by Telegram, so embedded tags survive), a
sidecar `.lrc` in the same album, or an opt-in LRCLIB lookup (`lrclib.net`, open API, no key —
the same provider exteraGram uses). The karaoke sheet highlights the word being sung and seeks
when you tap a line. When only plain lyrics exist, lines are timed proportionally to their
length — the sheet says so instead of pretending the timing is exact.

### Studio EQ

`MediaPlayerAudioRenderer.swift` builds the playback graph as
`AUConverter → AUiPodTimeOther → MultiChannelMixer → NBandEQ → RemoteIO` — and uses the
equalizer unit only as a fixed loudness boost (`kAUNBandEQParam_GlobalGain`, +12 dB). Studio EQ
parametrizes that existing node instead of adding one:

- band count raised to 10 **before initialization** (`kAUNBandEQProperty_NumberOfBands` is only
  writable while the unit is uninitialized — AudioUnitProperties.h);
- per-band filter type, frequency and gain through the band-indexed parameters
  (`kAUNBandEQParam_FilterType + n`, `…Frequency + n`, `…Gain + n`; shelf filters on the ends,
  parametric peaking in between);
- presets: Flat, Bass Boost (+8.5 dB low shelf at 31 Hz), Vocal, Night, Spatial — plus drag any
  band by hand;
- the curve is remembered **per output device** (`StudioEqualizerSettings`), the way playback
  rate already is.

No new audio units, no re-routing, no added latency — the equalizer was already in the signal
path, it just had no UI and no bands.

## Repository layout

```
changes.patch        the whole change as one diff against Telegram-iOS (apply it, see below)
sources/             every new file in full, at its path in Telegram-iOS
Demo/                the interactive prototype + the deterministic renderer that produced the video
media/               stills captured straight from the demo renderer
```

The demo video is **rendered, not screen-recorded**: `Demo/index.html` is a Telegram-iOS
mockup driven by a single master clock (`window.TL.set(t)`), the renderer scrubs t frame by
frame (60 fps) and encodes with ffmpeg. No timers, no randomness — the same commands
reproduce the same video.

The footage in the player is **real**: a 16-second cut of Sintel (117.5–133.5 s, the campfire
scene) fetched from the shaka-demo-assets DASH rendition, decoded once into 240 JPEG frames
@ 15 fps and tiled into 8 sprite sheets (`Demo/sprite*.js`, generated by
`scripts/bake_sintel.py` — pure text files, no binary assets in the repo). The frame index is
a pure function of the playback clock, so the picture pauses, resumes and freezes exactly
like a real player. The subtitles are the film's **official English WEBVTT cues** looked up
by movie position (they pause with the picture); the audio switch at 11.4 s crossfades from
the real Original mix to the real **Music & Effects stem** from blender.org — the dialogue
audibly drops out, exactly what switching tracks does. The music demo plays a **real,
no-copyright song**: Janji — *Heroes Tonight (feat. Johnning)* — the classic NCS release
(free with credit, [ncs.io/ht](https://ncs.io/ht)). The soundtrack is sampled from the real
320 kbps master strictly through the same playback clock (`scripts/make_audio.py`): pauses
are silent, and the scripted seek at 25.1 s is an audible 80 ms player gap into the chorus.
The karaoke highlight rides the **real vocal**: the lyric lines and timings are the track's
LRCLIB synced lyrics (lrclib.net record 2117893) — words are timed across each line window
exactly the way the Swift engine times LRCLIB lines without A2 word tags — so a line lights
up only while it is actually being sung, and the seek lands on "We are heroes tonight" as
Johnning sings it. The README stills in `media/` are **real captures**
of this demo: `scripts/capture_stills.py` scrubs the renderer to the exact video beats and
screenshots the phone screen (the WebP plates are embedded in the SVG wrappers, so the repo
stays text-only). The movie renders letterboxed
(2.35:1 strip on black), the way a real portrait-mode player contains a cinemascope film.
69 headless-Chromium assertions (`Demo/test_proto.py`) cover the playback logic and the
Telegram skin: pause bars while playing, play triangle while paused, frozen subtitles on
pause, auto-hiding controls, sheet selection, karaoke word highlight, EQ preset math,
wallpaper, pill header, read ticks, emoji pop, sprite scrub determinism, letterbox geometry.
A second suite (`Demo/test_stream_mode.py`) proves a fresh clone without the baked sheets
streams the same real movie from the public DASH test asset and still scrubs frame-exactly.

## Source files

New files are marked **new**; the changes to upstream files are in `changes.patch` (the exact
hunks, with the upstream context they touch).

| File | What |
| --- | --- |
| [`submodules/MediaPlayer/Sources/StudioSubtitles.swift`](sources/submodules/MediaPlayer/Sources/StudioSubtitles.swift) | **new** · SubRip/WebVTT cue parser, `SubtitleTrack` model, per-frame cue lookup |
| [`submodules/MediaPlayer/Sources/StudioLyrics.swift`](sources/submodules/MediaPlayer/Sources/StudioLyrics.swift) | **new** · LRC + A2 word-tag parser, `SyncedLyrics` model, LRCLIB provider |
| [`submodules/MediaPlayer/Sources/StudioEqualizer.swift`](sources/submodules/MediaPlayer/Sources/StudioEqualizer.swift) | **new** · presets, band tables, `AUNBandEQ` parameter plumbing, per-device storage |
| [`submodules/TelegramUI/Components/StudioPlayerSheets/Sources/StudioPlayerTrackSheets.swift`](sources/submodules/TelegramUI/Components/StudioPlayerSheets/Sources/StudioPlayerTrackSheets.swift) | **new** · Subtitles and Audio Track picker sheets |
| [`submodules/TelegramUI/Components/StudioPlayerSheets/Sources/StudioPlayerEqualizerSheet.swift`](sources/submodules/TelegramUI/Components/StudioPlayerSheets/Sources/StudioPlayerEqualizerSheet.swift) | **new** · Studio EQ panel (10 draggable bands) and karaoke lyrics sheet |
| [`submodules/TelegramUI/Components/StudioPlayerSheets/BUILD`](sources/submodules/TelegramUI/Components/StudioPlayerSheets/BUILD) | **new** · Bazel target |
| `submodules/FFMpegBinding/Sources/FFMpegAVFormatContext.{h,m}` | `.subtitle` stream type + language tag accessor |
| `submodules/MediaPlayer/Sources/FFMpegMediaFrameSourceContext.swift` | keeps every audio stream, enumerates subtitle streams, switch API |
| `submodules/MediaPlayer/Sources/MediaFrameSource.swift` | protocol: `availableAudioStreams`, `setPreferredAudioStream`, `subtitleTracks` |
| `submodules/MediaPlayer/Sources/MediaPlayerAudioRenderer.swift` | NBandEQ band count + per-band application, preset hook |
| `submodules/GalleryUI/Sources/Items/UniversalVideoGalleryItem.swift` | CC badge + audio-wave buttons, sheet presentation |
| `Telegram/Telegram-iOS/en.lproj/Localizable.strings` | `StudioPlayer.*` strings |

The sheets are built only from components the app already uses — `ResizableSheetComponent`,
`ListSectionComponent`, `ListActionItemComponent`, `GlassBarButtonComponent`,
`BundleIconComponent` — so they follow the current Liquid Glass design.

## Apply the patch

The patch is made against Telegram-iOS `master` at commit `4334a025`.

```
git clone --recursive https://github.com/TelegramMessenger/Telegram-iOS.git
cd Telegram-iOS
git checkout 4334a025
git apply --check /path/to/changes.patch
git apply /path/to/changes.patch
```

Then build as described in the Telegram-iOS README.

## Try the prototype

```
cd Demo && python3 -m http.server 8080   # open http://localhost:8080
python3 test_proto.py                    # 69 headless-Chromium assertions
python3 test_stream_mode.py              # fresh-clone streaming check
python3 scripts/make_audio.py            # 30 s soundtrack (real Sintel audio + real NCS song)
python3 scripts/capture_stills.py        # README stills: real screenshots of the demo beats
python3 scripts/render_video.py 0 1799   # 1800 frames @ 60 fps
python3 scripts/render_video.py          # encode → build/studio-player-demo-final.mp4
```

Rebuilding the baked content (needs the sources once, see `scripts/bake_sintel.py`):

```
python3 scripts/bake_sintel.py           # Sintel cut → sprite*.js + audio segments + cue table
python3 scripts/embed_assets.py ...      # photographic plate → assets.css
```

Open `Demo/index.html` without `?video=1` for an interactive replay: every tap jumps the clock
to the next scripted beat and the movie actually plays. `assets.css` ships as a placeholder —
`scripts/embed_assets.py` bakes the photographic plate (album art, avatar, chat photo) into it
for a local render, while a clean clone falls back to procedural art (`html.noimg-*`); without
`sprite*.js` the player streams the real movie from the public DASH test asset, and
`scripts/bake_sintel.py` bakes the offline sprite sheets for a fresh render.

## Notes

- Written and verified against Telegram-iOS master `4334a025` (2026-11-30): the component
  signatures, audio-unit parameters and call sites quoted in the patch were read off the real
  tree. The Swift changes are a concept and are not compiled in CI here — the demo video, the
  prototype and its 69-check QA suite run from this repo as-is.
- Auto-generated captions are Premium-gated on the server (`messages.transcribeAudioFile`),
  same as voice-message transcription.
- MP4 files rarely carry a second audio track; MKV files usually do. Official Android streams
  MKV behind a beta toggle — streaming both audio tracks needs server-side renditions, so
  Studio Player treats MKV as the primary multi-audio source and documents it in the picker
  ("embedded").
- LRCLIB is opt-in and off by default; the player prefers lyrics that travel with the file.
- The 30-second demo uses real, credited audio and footage. The song is a genuinely free
  NCS release used with credit, as its usage policy requires:

  **Song** — *Janji — Heroes Tonight (feat. Johnning)* [NCS Release], free to use with credit
  per the [NCS usage policy](https://ncs.io/usage-policy) · [ncs.io/ht](https://ncs.io/ht).
  Master downloaded from the release's official contentUrl; lyrics + line timings from
  [LRCLIB](https://lrclib.net) (open API).

  **Demo footage** — *Sintel* © Blender Foundation | [sintel.org](https://durian.blender.org),
  licensed CC-BY 3.0. Movie cut and English mix from the shaka-demo-assets DASH rendition
  ([shaka-project/shaka-player](https://github.com/shaka-project/shaka-player)); Music &
  Effects stem from the official Durian production assets hosted at
  [media.xiph.org](https://media.xiph.org/sintel/); official English and German subtitles from
  the same DASH package. Used in this demo as permitted by CC-BY, with attribution in this
  repository and in the submission caption.

*Unofficial concept, not affiliated with Telegram.*
