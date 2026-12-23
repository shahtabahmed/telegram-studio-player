/* ============================================================
   Studio Player — deterministic timeline engine
   One master clock: window.TL.set(tMs). Every visual state is a
   pure function of t (no timers, no randomness, no wall-clock
   reads), so the video renderer scrubs t frame-by-frame and always
   gets the same picture. Opening index.html without ?video=1 runs
   the same script as an interactive replay: taps jump the clock to
   the next scripted beat.
   ============================================================ */
(() => {
'use strict';

const $ = id => document.getElementById(id);
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const lerp = (a, b, k) => a + (b - a) * k;
const easeInOut = k => k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
const easeOut = k => 1 - Math.pow(1 - k, 3);
/* fade in over [a,b], hold, fade out over [c,d] */
const fade = (t, a, b, c, d) => Math.min(clamp((t - a) / (b - a), 0, 1), 1 - clamp((t - c) / (d - c), 0, 1));
const mmss = s => { s = Math.max(0, Math.round(s)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };

const html = document.documentElement;
const exportMode = /[?&]video=1/.test(location.search);
if (exportMode) html.classList.add('export');

/* ---------- baked-asset detection: fallback art if no data URIs ---------- */
(() => {
  const probe = getComputedStyle(html).getPropertyValue('--img-camp');
  if (!probe || probe.trim() === '' || probe.trim() === 'none') html.classList.add('noimg');
})();

/* ================================================= DATA — the scripted 30 s timeline */

const VIDEO_DUR = 107;            /* 1:47 */
const SONG_DUR = 192;             /* 3:12 */

/* windows (ms) in which the video is actually playing */
const VIDEO_PLAY = [[2500, 12800], [13700, 14500]];
const MUSIC_START_WALL = 15700, MUSIC_START_SONG = 10.0;
const SEEK_WALL = 25100, SEEK_SONG = 28.2;

/* subtitle cues over the video */
const SUBS = [
  { a: 8400, b: 9500, text: 'The fire crackles in the dark' },
  { a: 9500, b: 10600, text: 'Sparks climb into the night sky' }
];

/* lyrics — enhanced LRC (A2) word timings, song seconds */
const LYRICS_RAW = [
  ['Northern lights above the bay',        11.0, 14.2],
  ['Paint the water silver-grey',          14.6, 17.6],
  ['We were dancing on the pier',          18.0, 21.0],
  ['To a rhythm only we could hear',       21.4, 24.4],
  ['Cold air burning in my chest',         24.8, 27.8],
  ['You said we would never settle less',  28.2, 31.4],
  ['And the sky gave us the cue',          31.6, 34.6],
  ['Every colour pointing to you',         35.0, 38.2]
];
const LYRICS = LYRICS_RAW.map(([text, a, b]) => {
  const words = text.split(' ');
  const total = words.reduce((s, w) => s + w.length + 1, 0);
  let x = a;
  const timed = words.map(w => {
    const d = (w.length + 1) / total * (b - a);
    const seg = { w, a: x, b: x + d };
    x += d;
    return seg;
  });
  return { text, a, b, words: timed };
});

/* EQ presets — 10 bands, dB */
const EQ_BANDS = ['31', '62', '125', '250', '500', '1k', '2k', '4k', '8k', '16k'];
const EQ_PRESETS = {
  flat:    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
  bass:    [8.5, 7.5, 5.5, 3, 1, 0, 0, 0, 0, 0],
  vocal:   [0, 0, 1, 2.5, 4, 4.5, 4, 2.5, 1.5, 0],
  night:   [0, 0, 0, 1.5, 3, 3.5, 3, 2, 1, 0],
  spatial: [1.5, 1, 0, 0, 0, 0, 1, 2, 3.5, 5]
};
const EQ_TAP = 20700, EQ_SETTLE = 21600;   /* Bass Boost applied */

/* scripted taps — [wallMs, element] */
const TAPS = [
  [1650, 'videoThumb'],
  [6050, 'screenCenter'],
  [7050, 'btnCC'],
  [7700, 'rowCCEn'],
  [10900, 'btnAudio'],
  [11400, 'rowAudDe'],
  [12950, 'btnPlay'],
  [13950, 'btnPlay'],
  [15500, 'musicBubble'],
  [20100, 'btnEQ'],
  [20700, 'chipBass'],
  [25200, 'lineSeek']
];

/* punch-in camera scale keyframes [wallMs, scale] with easing between.
   1.34 = device shot with the whole player UI in frame; 2.55 = full-bleed
   screen expansion while playing (controls auto-hide covers it). */
const CAM_KEYS = [
  [0, 1.045], [1300, 1.0],
  [1900, 1.0], [2600, 1.34], [2750, 2.55],
  [5300, 2.55], [5700, 1.34],
  [14500, 1.34], [15100, 1.0],
  [15300, 1.0], [15900, 1.28],
  [28200, 1.28], [28800, 1.0],
  [30000, 1.0]
];

const TOASTS = [
  [8600, 10100, 'Subtitles · English'],
  [11900, 13300, 'Audio · Deutsch'],
  [21000, 22600, 'Studio EQ · Bass Boost'],
  [25200, 26600, 'Seek · 0:28']
];

/* ================================================= DERIVED — pure functions of t */

function videoT(t) {
  let v = 0;
  for (const [a, b] of VIDEO_PLAY) if (t > a) v += (Math.min(t, b) - a) / 1000;
  return clamp(v, 0, VIDEO_DUR);
}
const videoPlaying = t => VIDEO_PLAY.some(([a, b]) => t >= a && t < b);

function songT(t) {
  if (t < MUSIC_START_WALL) return MUSIC_START_SONG;
  if (t < SEEK_WALL) return MUSIC_START_SONG + (t - MUSIC_START_WALL) / 1000;
  return SEEK_SONG + (t - SEEK_WALL) / 1000;
}

function activeLyric(s) {
  let idx = -1;
  for (let i = 0; i < LYRICS.length; i++) if (s >= LYRICS[i].a - 0.25) idx = i;
  return idx;
}
function activeWord(line, s) {
  for (let i = 0; i < line.words.length; i++) if (s < line.words[i].b) return i;
  return line.words.length - 1;
}

function eqValues(t) {
  const k = easeInOut(clamp((t - EQ_TAP) / (EQ_SETTLE - EQ_TAP), 0, 1));
  const target = EQ_PRESETS.bass;
  return EQ_BANDS.map((_, i) => lerp(0, target[i], k));
}
const eqPresetName = t => t >= EQ_TAP ? 'bass' : 'flat';

function camScale(t) {
  for (let i = 0; i < CAM_KEYS.length - 1; i++) {
    const [a, va] = CAM_KEYS[i], [b, vb] = CAM_KEYS[i + 1];
    if (t <= a) return va;
    if (t < b) {
      const k = (b - a <= 60) ? 1 : easeInOut((t - a) / (b - a));
      return lerp(va, vb, k);
    }
  }
  return CAM_KEYS[CAM_KEYS.length - 1][1];
}

/* scene opacities (binary for the chat layer, eased for the players) */
const sceneOpacity = {
  chat: t => (t < 2350 || (t >= 14700 && t < 15700) || t >= 28500) ? 1 : 0,
  player: t => fade(t, 2350, 2500, 14500, 14700),
  music: t => fade(t, 15700, 15900, 28200, 28400)
};
/* controls visibility in the player */
const controlsOpacity = t => Math.max(
  fade(t, 2500, 2700, 5200, 5500),
  fade(t, 5900, 6100, 9600, 9900),
  fade(t, 10600, 10900, 14400, 14700)
);
/* sheets: 0 = hidden, 1 = open */
const sheetProgress = {
  cc:    t => easeInOut(fade(t, 6900, 7300, 8100, 8500)),
  audio: t => easeInOut(fade(t, 10600, 11000, 12400, 12800)),
  eq:    t => easeInOut(fade(t, 19900, 20300, 23200, 23600))
};

function toastAt(t) {
  for (const [a, b, text] of TOASTS) if (t >= a && t < b) return text;
  return null;
}

/* ================================================= BUILD — static DOM built once at init */

/* lyric lines */
const lyricsEl = $('lyrics');
const lineEls = LYRICS.map(l => {
  const div = document.createElement('div');
  div.className = 'lrc-line';
  div.dataset.a = l.a;
  l.words.forEach(w => {
    const s = document.createElement('span');
    s.className = 'w';
    s.textContent = w.w + (w === l.words[l.words.length - 1] ? '' : ' ');
    div.appendChild(s);
  });
  lyricsEl.appendChild(div);
  return div;
});

/* EQ columns */
const eqBoard = $('eqBoard');
const eqFills = [], eqThumbs = [];
EQ_BANDS.forEach((label, i) => {
  const col = document.createElement('div');
  col.className = 'eq-col';
  col.innerHTML = '<div class="eq-scale"><div class="eq-fill"></div></div><div class="eq-thumb"></div><div class="eq-label">' + label + '</div>';
  eqBoard.appendChild(col);
  eqFills.push(col.querySelector('.eq-fill'));
  eqThumbs.push(col.querySelector('.eq-thumb'));
});
const zeroLine = document.createElement('div');
zeroLine.className = 'eq-zero';
eqBoard.appendChild(zeroLine);

/* tap-ring anchor points (screen-local px), measured once */
function anchorPoints() {
  const sr = document.querySelector('.screen').getBoundingClientRect();
  /* neutralise sheet transforms so hidden rows measure at final position */
  const sheets = document.querySelectorAll('.sheet');
  const saved = [];
  sheets.forEach(s => { saved.push(s.style.transform); s.style.transform = 'none'; });
  const pts = {
    screenCenter: { x: sr.width / 2, y: sr.height * 0.46 },
    videoThumb: 'videoThumb', musicBubble: 'musicBubble',
    btnCC: 'btnCC', btnAudio: 'btnAudio', btnPlay: 'btnPlay',
    btnEQ: 'btnEQ'
  };
  const bySel = {
    chipBass: '.chip[data-eq="bass"]',
    rowCCEn: '.row[data-cc="en"]',
    rowAudDe: '.row[data-aud="de"]'
  };
  for (const key in bySel) {
    const el = document.querySelector(bySel[key]);
    if (el) pts[key] = el;
  }
  const out = { screenCenter: pts.screenCenter };
  const center = el => {
    const r = el.getBoundingClientRect();
    return { x: r.left + r.width / 2 - sr.left, y: r.top + r.height / 2 - sr.top };
  };
  for (const key in pts) {
    const v = pts[key];
    if (!v || typeof v !== 'string' && !(v instanceof Element) ) continue;
    if (typeof v === 'string') out[key] = center($(v));
    else out[key] = center(v);
  }
  /* seek ring aims at the 6th lyric line */
  const l6 = lineEls[5].getBoundingClientRect();
  out.lineSeek = { x: l6.left + l6.width / 2 - sr.left, y: l6.top + l6.height / 2 - sr.top };
  sheets.forEach((s, i) => { s.style.transform = saved[i]; });
  return out;
}
const ANCHORS = anchorPoints();

/* ================================================= RENDER — set the world to time t */

const els = {
  cam: $('cam'), scChat: $('scChat'), scPlayer: $('scPlayer'), scMusic: $('scMusic'),
  statusbar: document.querySelector('.statusbar'),
  vpTop: $('vpTop'), vpCenter: $('vpCenter'), vpBottom: $('vpBottom'),
  btnPlay: $('btnPlay'), vpFill: $('vpFill'), vpDot: $('vpDot'),
  vpElapsed: $('vpElapsed'), vpRemain: $('vpRemain'),
  vpAudioTag: $('vpAudioTag'), vpCcTag: $('vpCcTag'),
  vpSub: $('vpSub'), vpSubText: $('vpSubText'),
  btnCC: $('btnCC'),
  sheetCC: $('sheetCC'), sheetAudio: $('sheetAudio'), sheetEQ: $('sheetEQ'),
  videoArt: $('videoArt'),
  muFill: $('muFill'), muDot: $('muDot'),
  muElapsed: $('muElapsed'), muRemain: $('muRemain'),
  bigArt: $('bigArt'), artViz: $('artViz'),
  btnMuPlay: $('btnMuPlay'),
  toast: $('toast'), toastText: $('toastText'),
  tapFlash: $('tapFlash'),
  chatMini: null
};

/* build the compact now-playing header for the chat (MediaPlaybackHeaderPanelComponent analog) */
(() => {
  const nav = document.querySelector('.chat-nav');
  const mini = document.createElement('div');
  mini.className = 'chat-mini';
  mini.id = 'chatMini';
  mini.innerHTML =
    '<div class="art art-mini"><div class="ph-fallback" data-fb="album"></div></div>' +
    '<div class="mini-meta"><b>Northern Sky</b><span>Aurora Fields</span></div>' +
    '<svg viewBox="0 0 18 18"><rect x="3" y="2.5" width="4.4" height="13" rx="1.6" fill="#007aff"/><rect x="10.6" y="2.5" width="4.4" height="13" rx="1.6" fill="#007aff"/></svg>';
  nav.insertAdjacentElement('afterend', mini);
  els.chatMini = mini;
})();

function render(t) {
  /* camera */
  els.cam.style.transform = 'scale(' + camScale(t).toFixed(4) + ')';

  /* scenes */
  els.scChat.style.opacity = sceneOpacity.chat(t) >= .5 ? 1 : 0;
  els.scPlayer.style.opacity = sceneOpacity.player(t).toFixed(3);
  els.scMusic.style.opacity = sceneOpacity.music(t).toFixed(3);
  els.scPlayer.style.visibility = sceneOpacity.player(t) <= 0 ? 'hidden' : 'visible';
  els.scMusic.style.visibility = sceneOpacity.music(t) <= 0 ? 'hidden' : 'visible';
  els.statusbar.classList.toggle('light', sceneOpacity.player(t) > .5);

  /* video playback */
  const v = videoT(t);
  const playing = videoPlaying(t);
  const zoom = 1.06 + 0.14 * clamp(v / 14, 0, 1);          /* slow Ken-Burns push while playing */
  els.videoArt.style.transform = 'scale(' + zoom.toFixed(4) + ')';
  els.btnPlay.classList.toggle('paused', !playing);
  const frac = v / VIDEO_DUR;
  els.vpFill.style.width = (frac * 100).toFixed(3) + '%';
  els.vpDot.style.left = (frac * 100).toFixed(3) + '%';
  els.vpElapsed.textContent = mmss(v);
  els.vpRemain.textContent = '\u2212' + mmss(VIDEO_DUR - v);

  /* subtitles */
  const sub = SUBS.find(s => t >= s.a && t < s.b);
  els.vpSub.style.opacity = sub ? '1' : '0';
  if (sub) els.vpSubText.textContent = sub.text;
  els.btnCC.classList.toggle('on', t >= 8400 && t < 14500);

  /* player controls */
  const co = controlsOpacity(t);
  els.vpTop.style.opacity = co.toFixed(3);
  els.vpCenter.style.opacity = co.toFixed(3);
  els.vpBottom.style.opacity = co.toFixed(3);
  els.vpAudioTag.textContent = t >= 11800 ? 'Deutsch' : 'English · Original';
  els.vpAudioTag.classList.toggle('show', t >= 8400 && t < 14500);
  els.vpCcTag.textContent = 'CC · English';
  els.vpCcTag.classList.toggle('show', t >= 8400 && t < 14500);

  /* sheets */
  els.sheetCC.style.transform = 'translateY(' + ((1 - sheetProgress.cc(t)) * 105).toFixed(3) + '%)';
  els.sheetAudio.style.transform = 'translateY(' + ((1 - sheetProgress.audio(t)) * 105).toFixed(3) + '%)';
  els.sheetEQ.style.transform = 'translateY(' + ((1 - sheetProgress.eq(t)) * 105).toFixed(3) + '%)';
  document.querySelectorAll('#sheetCC .row').forEach(r =>
    r.classList.toggle('sel', r.dataset.cc === 'en' && t >= 7700));
  document.querySelectorAll('#sheetAudio .row').forEach(r =>
    r.classList.toggle('sel', r.dataset.aud === (t >= 11400 ? 'de' : 'en')));

  /* music */
  const s = songT(t);
  const mfrac = s / SONG_DUR;
  els.muFill.style.width = (mfrac * 100).toFixed(3) + '%';
  els.muDot.style.left = (mfrac * 100).toFixed(3) + '%';
  els.muElapsed.textContent = mmss(s);
  els.muRemain.textContent = '\u2212' + mmss(SONG_DUR - s);
  const pulse = 1 + 0.012 * Math.sin((t - MUSIC_START_WALL) / 3500 * Math.PI * 2);
  els.bigArt.style.transform = 'scale(' + pulse.toFixed(4) + ')';
  els.artViz.style.opacity = (0.35 + 0.3 * Math.sin((t - MUSIC_START_WALL) / 1750 * Math.PI * 2)).toFixed(3);
  els.btnMuPlay.classList.toggle('paused', t < MUSIC_START_WALL);

  /* karaoke */
  const li = activeLyric(s);
  lineEls.forEach((el, i) => {
    el.classList.toggle('active', i === li);
    el.classList.toggle('past', li >= 0 && i < li);
    const line = LYRICS[i];
    /* only the active line carries the word-level highlight */
    const wi = (i === li) ? activeWord(line, s) : -1;
    el.querySelectorAll('.w').forEach((wEl, k) => wEl.classList.toggle('hot', wi >= 0 && k === wi));
  });

  /* EQ */
  const vals = eqValues(t);
  vals.forEach((g, i) => {
    const p = clamp(g / 12, -1, 1);
    const fill = eqFills[i], thumb = eqThumbs[i];
    if (p >= 0) {
      fill.style.top = 'auto'; fill.style.bottom = '50%';
      fill.style.height = (p * 50).toFixed(2) + '%';
      fill.classList.remove('neg');
    } else {
      fill.style.bottom = 'auto'; fill.style.top = '50%';
      fill.style.height = (-p * 50).toFixed(2) + '%';
      fill.classList.add('neg');
    }
    thumb.style.bottom = (50 + p * 50).toFixed(2) + '%';
  });
  document.querySelectorAll('#eqPresets .chip').forEach(c =>
    c.classList.toggle('sel', c.dataset.eq === eqPresetName(t)));

  /* mini now-playing header in chat */
  els.chatMini.classList.toggle('show', t >= 28500);

  /* toast (soft 150 ms edges) */
  const tt = toastAt(t);
  let toastOpacity = 0;
  if (tt) {
    for (const [a, b] of TOASTS) {
      if (t >= a && t < b) { toastOpacity = fade(t, a, a + 150, b - 150, b); break; }
    }
  }
  els.toast.style.opacity = toastOpacity.toFixed(3);
  els.toastText.textContent = tt || '';

  /* tap flash */
  let ring = null;
  for (const [wall] of TAPS) {
    const k = (t - wall) / 550;
    if (k >= 0 && k < 1) { ring = k; break; }
  }
  if (ring !== null) {
    const tap = TAPS.find(([wall]) => (t - wall) / 550 >= 0 && (t - wall) / 550 < 1);
    const p = ANCHORS[tap[1]];
    const k = easeOut(ring);
    els.tapFlash.style.left = p.x + 'px';
    els.tapFlash.style.top = p.y + 'px';
    els.tapFlash.style.opacity = (0.85 * (1 - k)).toFixed(3);
    els.tapFlash.style.transform = 'translate(-50%,-50%) scale(' + (0.4 + 0.75 * k).toFixed(3) + ')';
  } else {
    els.tapFlash.style.opacity = '0';
    els.tapFlash.style.left = '0px';
    els.tapFlash.style.top = '0px';
    els.tapFlash.style.transform = 'translate(-50%,-50%) scale(0.4)';
  }
}

/* ================================================= API + interactive replay */

window.TL = {
  set(t) { render(clamp(+t, 0, 30000)); },
  debug(t) {
    return {
      videoT: videoT(t), videoPlaying: videoPlaying(t),
      songT: songT(t),
      lyric: activeLyric(songT(t)),
      eq: eqValues(t), preset: eqPresetName(t),
      cam: camScale(t)
    };
  }
};

if (!exportMode) {
  /* interactive replay: space/click on the stage advances to the next scripted beat */
  let t = 0, playing = false, raf = 0, last = 0;
  const step = now => {
    if (playing) {
      t = Math.min(30000, t + (now - last));
      render(t);
      if (t >= 30000) { playing = false; return; }
    }
    last = now;
    raf = requestAnimationFrame(step);
  };
  const advance = () => {
    const next = TAPS.find(([wall]) => wall > t + 40);
    if (next) { t = next[0]; render(t); }
  };
  document.querySelector('.stage').addEventListener('click', e => {
    if (e.target.closest('.stage')) { advance(); if (!playing) { playing = true; last = performance.now(); raf = requestAnimationFrame(step); } }
  });
  render(0);
}
})();
