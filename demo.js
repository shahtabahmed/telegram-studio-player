'use strict';
/* ============================================================
   Studio Player — deterministic single-clock timeline.
   Every visual state is a pure function of t (milliseconds).
   No setTimeout / setInterval / Date.now / Math.random.
   window.TL.set(t) renders any instant — used by the renderer.
   ============================================================ */

// ---------- tiny math helpers ----------
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const seg = (t, a, b) => clamp((t - a) / (b - a), 0, 1);
const lerp = (a, b, p) => a + (b - a) * p;
const easeOut = p => 1 - Math.pow(1 - p, 3);
const easeInOut = p => (p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2);
const fmt = s => { s = Math.max(0, Math.round(s)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
const $id = id => document.getElementById(id);

// ---------- keyframes (ms) — 28.9 s @ 30 fps ----------
const K = {
  tapThumb: 1300,
  vOpen: [1400, 2000],
  ctrlIn: [2000, 2500],
  ccTap: 3200, ccMenu: [3300, 3700], ccPick: 5000, ccClose: [5000, 5500],
  sub1: [5700, 7300],
  ctrlHide: [7350, 7650], centerTap: 7700, ctrlShow: [7800, 8050],
  sub2: [8200, 9600],
  vPause: 10100, vResume: 11400,
  waveTap: 11800, auMenu: [11900, 12300], auPick: 13400, auClose: [13400, 13900],
  toast1: [13900, 15600],
  sub3: [14300, 15700],
  skipTap: 16000, skipEnd: 16300,
  vFadeCtrl: [16700, 17000], vClose: [16700, 17300],
  chat2At: 17600, songTap: 17800,
  mOpen: [17900, 18600], mChatOut: [17900, 18200],
  lyrTap: 18900, lyrOpen: [19000, 19700],
  seekHint: [19750, 20050], seekTap: 20100, seekDo: 20200, seekHintOut: [20200, 20500],
  mPause: 20800, mResume: 21700,
  eqTap: 22800, eqOpen: [22900, 23500], bassPick: 24000, bassAnim: [24100, 25300],
  mToast: [25600, 27600], eqClose: [25600, 26200],
  mClose: [27700, 28300],
  miniIn: [28300, 28800],
  DUR: 28900
};

// play / pause icons (Telegram transport buttons swap between these)
const PLAY_SVG = '<svg viewBox="0 0 24 24"><path d="M10 5.5v13l10.6-6.5z" fill="currentColor"/></svg>';
const PAUSE_SVG = '<svg viewBox="0 0 24 24"><rect x="7.2" y="5.5" width="3.6" height="13" rx="1.3" fill="currentColor"/><rect x="13.2" y="5.5" width="3.6" height="13" rx="1.3" fill="currentColor"/></svg>';

// video content
const VID_LEN = 134; // 2:14
const SUBS = [
  [K.sub1, 'We should turn back before dark.'],
  [K.sub2, 'The fire is dying. Keep walking.'],
  [K.sub3, "Don't look behind you."]
];

// song content — lyric line boundaries in SONG seconds
const LINES = [76.0, 77.9, 79.8, 81.7, 83.6, 85.5, 87.4];
const SONG_LEN = 204; // 3:24
function songT(t) {
  if (t < K.mOpen[0]) return 75;
  if (t < K.seekDo) return 75 + (t - K.mOpen[0]) / 1000;
  const po = clamp(Math.min(t, K.mResume) - K.mPause, 0, K.mResume - K.mPause);
  return LINES[4] + (t - K.seekDo - po) / 1000; // tapped line 5 → seek; freezes during pause
}

// ---------- element refs ----------
const E = {};
['statusbar','chat','chat-body','vthumb','songbubble','msg-video','msg-song',
 'vp','vp-media','vp-top','vp-ctrl','vp-center','vp-sub','vp-seek-fill','vp-knob','vp-time','vp-cur',
 'b-play','b-cc','b-wave','cc-on','au-badge','cc-sheet','cc-back','au-sheet','au-back','pp-icon','mpp-icon','b-mp-play',
 'cc-off','cc-en','au-org','au-de','vp-toast','fs-stars','fs-sparks','fs-glow','fs-flame',
 'mp','mp-art-wrap','mp-art','art-viz','mp-seek-fill','mp-knob','mp-t-cur',
 'chip-lyrics','chip-eq','mp-lyr','lyr-inner','lyr-hint','eq-sheet','eq-back','eq-curve',
 'sl-bass','sl-mid','sl-spat','kn-bass','kn-mid','kn-spat','vl-bass','vl-mid','vl-spat',
 'pr-flat','pr-bass','mp-toast','minibar','sb-wave','mp-name'
].forEach(id => { E[id] = $id(id); });
const lyrEls = [0,1,2,3,4,5,6].map(i => E['lyr-inner'].children[i]);
const thumbOverlays = ['vt-dur', 'vt-4k'].map(c => document.querySelector('.' + c));
const miniViz = Array.from(E.minibar.querySelectorAll('.mb-viz i'));

// ---------- deterministic art ----------
function buildStars() {
  let html = '';
  for (let i = 0; i < 42; i++) {
    const x = (i * 73.7) % 530 + 5;
    const y = (i * 127.3) % 380 + 8;
    const s = 1 + (i % 3);
    html += `<div class="fs-star" style="left:${x}px;top:${y}px;width:${s}px;height:${s}px"></div>`;
  }
  E['fs-stars'].innerHTML = html;
}
function buildSparks() {
  let html = '';
  for (let i = 0; i < 9; i++) html += '<div class="fs-spark"></div>';
  E['fs-sparks'].innerHTML = html;
}
function buildViz() {
  let html = '';
  for (let i = 0; i < 16; i++) html += '<div class="viz-bar"></div>';
  E['art-viz'].innerHTML = html;
}
function buildSongWave() {
  let html = '';
  for (let i = 0; i < 20; i++) {
    const h = 5 + Math.round(13 * Math.abs(Math.sin(i * 1.7 + 0.6)) + 3 * Math.abs(Math.sin(i * 0.9)));
    html += `<i style="height:${h}px"></i>`;
  }
  E['sb-wave'].innerHTML = html;
}
const vizBars = () => E['art-viz'].children;
const sparkEls = () => E['fs-sparks'].children;
const starEls = () => E['fs-stars'].children;
const waveBars = () => E['sb-wave'].children;

// ---------- geometry (measured once) ----------
let thumbRect = null, lineH = 52;
function measure() {
  const ph = document.getElementById('phone').getBoundingClientRect();
  const r = E.vthumb.getBoundingClientRect();
  thumbRect = { x: r.left - ph.left, y: r.top - ph.top, w: r.width, h: r.height };
  lineH = (lyrEls[1].offsetTop - lyrEls[0].offsetTop) || 52;
}

// ---------- ripples ----------
const RIPPLES = [
  ['rp-thumb', K.tapThumb], ['rp-cc', K.ccTap], ['rp-cc-en', K.ccPick],
  ['rp-wave', K.waveTap], ['rp-au-de', K.auPick], ['rp-song', K.songTap],
  ['rp-lyr', K.lyrTap], ['rp-eq', K.eqTap], ['rp-bass', K.bassPick],
  ['rp-play1', K.vPause], ['rp-mp1', K.mPause], ['rp-f10', K.skipTap]
];
function addRippleTo(el, id, t0) {
  const r = document.createElement('div');
  r.className = 'ripple'; r.id = id;
  el.appendChild(r);
  RIPPLES.push([id, t0]);
}
function drawRipples(t) {
  for (const [id, t0] of RIPPLES) {
    const el = document.getElementById(id);
    if (!el) continue;
    const p = seg(t, t0, t0 + 520);
    if (p <= 0 || p >= 1) { el.style.opacity = '0'; el.style.transform = 'translate(-50%,-50%) scale(0)'; continue; }
    el.style.opacity = String((1 - p) * 0.65);
    el.style.transform = `translate(-50%,-50%) scale(${1 + p * 13})`;
  }
}

// ---------- lyric scroll state ----------
let lyrLastIdx = -99, lyrPrevIdx = 0, lyrSwitchT = -9999;
const yFor = idx => 235 - (idx * lineH + lineH / 2);
function activeLyricIdx(st) {
  if (st < LINES[0]) return -1;
  for (let i = LINES.length - 1; i >= 0; i--) if (st >= LINES[i]) return i;
  return 0;
}

// ---------- subtitles ----------
function subAt(t) {
  for (const [win, text] of SUBS) {
    if (t >= win[0] && t <= win[1]) {
      const op = seg(t, win[0], win[0] + 240) * (1 - seg(t, win[1] - 240, win[1]));
      return { text, op, dy: (1 - easeOut(seg(t, win[0], win[0] + 240))) * 10 };
    }
  }
  return null;
}

// ---------- EQ curve ----------
function eqCurve(B, C, S) {
  const y = v => clamp(60 - v, 6, 74);
  const pts = [
    [0,   y(B * 2.8)],
    [75,  y(B * 1.1)],
    [150, y(C * 2.2)],
    [225, y(C * 0.9 + S * 0.5)],
    [300, y(S * 1.2 + C * 0.2)]
  ];
  return pts;
}

// ============================================================
//  MASTER TIMELINE
// ============================================================
function set(t) {
  if (thumbRect === null) measure();

  // ----- scene class (statusbar tint / song bubble) -----
  const sc = t < K.vOpen[0] ? 'scene-chat'
    : t < K.vClose[0] ? 'scene-video'
    : t < K.mClose[0] ? 'scene-music'
    : 'scene-chat';
  const vm = document.body.classList.contains('video-mode') ? ' video-mode' : '';
  document.body.className = sc + (t >= K.chat2At ? ' chat2' : '') + vm;

  // ----- chat layer -----
  const chatOp = clamp(
    (t < K.vOpen[0] ? 1
      : t < K.vClose[0] ? 1 - seg(t, K.vOpen[0], K.vOpen[0] + 350)
      : seg(t, K.vClose[0], K.vClose[0] + 300))
    * (1 - seg(t, K.mChatOut[0], K.mChatOut[1]))
    + seg(t, K.mClose[0], K.mClose[0] + 400), 0, 1);
  E.chat.style.opacity = String(chatOp);
  E.chat.style.zIndex = '1';

  // chat → video zoom geometry
  const vo = easeInOut(seg(t, K.vOpen[0], K.vOpen[1]));
  const vc = easeInOut(seg(t, K.vClose[0], K.vClose[1]));
  const zt = t < K.vClose[0] ? vo : 1 - vc; // 0 = thumb rect, 1 = fullscreen
  const gx = lerp(thumbRect.x, 0, zt), gy = lerp(thumbRect.y, 0, zt);
  const gw = lerp(thumbRect.w, 648, zt), gh = lerp(thumbRect.h, 1152, zt);
  E.vp.style.left = gx + 'px'; E.vp.style.top = gy + 'px';
  E.vp.style.width = gw + 'px'; E.vp.style.height = gh + 'px';
  E.vp.style.opacity = String(t < K.vOpen[0] ? 0 : t < K.vClose[0] ? 1 : 1 - vc);
  E.vp.style.zIndex = '10';
  // thumb overlays fade as the player expands
  const thFade = 1 - vo;
  for (const el of thumbOverlays) el.style.opacity = String(thFade);

  // ----- video player internals -----
  const paused = t >= K.vPause && t < K.vResume;
  const hideWin = clamp(1 - seg(t, K.ctrlHide[0], K.ctrlHide[1]) + seg(t, K.ctrlShow[0], K.ctrlShow[1]), 0, 1);
  const ctrlOp = seg(t, K.ctrlIn[0], K.ctrlIn[1]) * (1 - seg(t, K.vFadeCtrl[0], K.vFadeCtrl[1])) * hideWin;
  E['vp-top'].style.opacity = String(ctrlOp);
  E['vp-ctrl'].style.opacity = String(ctrlOp);
  E['vp-center'].style.opacity = String(ctrlOp);
  // play/pause button mirrors the real playback state (Telegram behaviour)
  E['pp-icon'].innerHTML = paused ? PLAY_SVG : PAUSE_SVG;

  // fire art (deterministic flicker — frozen while the video is paused)
  const vt = paused ? K.vPause : t;
  E['fs-glow'].style.opacity = String(0.72 + 0.28 * Math.sin(vt / 300));
  E['fs-flame'].style.transform = `translateX(-50%) scaleY(${1 + 0.055 * Math.sin(vt / 90) + 0.04 * Math.sin(vt / 37)})`;
  const stars = starEls();
  for (let i = 0; i < stars.length; i++) {
    stars[i].style.opacity = String(0.25 + 0.75 * Math.abs(Math.sin(vt / 700 + i * 1.7)));
  }
  const sparks = sparkEls();
  for (let i = 0; i < sparks.length; i++) {
    const age = ((vt / 620 + i * 0.37) % 1);
    sparks[i].style.opacity = String((1 - age) * 0.9);
    sparks[i].style.transform =
      `translate(${(i - 4) * 16 + Math.sin(i * 2.1) * 10 + age * (i % 2 ? 26 : -22)}px, ${-150 * easeOut(age)}px)`;
  }

  // video progress + time (pause window subtracted; +10 s skip animated in)
  const V_RATE = 22 / 11.8; // video-seconds per real second
  const vElapsed = clamp(t, K.ctrlIn[0], K.vFadeCtrl[0]) - K.ctrlIn[0]
    - clamp(Math.min(t, K.vResume) - K.vPause, 0, K.vResume - K.vPause);
  const vsec = 41 + vElapsed / 1000 * V_RATE + 10 * easeInOut(seg(t, K.skipTap, K.skipEnd));
  const vfill = clamp(vsec / VID_LEN * 100, 0, 100);
  E['vp-seek-fill'].style.width = vfill + '%';
  E['vp-knob'].style.left = vfill + '%';
  E['vp-cur'].textContent = fmt(vsec);
  E['vp-time'].textContent = '-' + fmt(VID_LEN - vsec);

  // subtitles
  const sub = subAt(t);
  if (sub) {
    E['vp-sub'].textContent = sub.text;
    E['vp-sub'].style.opacity = String(sub.op);
    E['vp-sub'].style.transform = `translateX(-50%) translateY(${sub.dy}px)`;
  } else {
    E['vp-sub'].style.opacity = '0';
  }

  // CC / audio button states
  const ccActive = t >= K.sub1[0];
  E['b-cc'].classList.toggle('active', ccActive);
  E['cc-on'].classList.toggle('show', ccActive);
  const auActive = t >= K.toast1[0];
  E['b-wave'].classList.toggle('active', auActive);
  E['au-badge'].classList.toggle('show', auActive);

  // CC sheet
  const ccP = t < K.ccPick ? easeOut(seg(t, K.ccMenu[0], K.ccMenu[1]))
    : 1 - easeInOut(seg(t, K.ccClose[0], K.ccClose[1]));
  E['cc-sheet'].style.transform = `translateY(${(1 - ccP) * 110}%)`;
  E['cc-back'].style.opacity = String(ccP * 0.5);
  E['cc-off'].classList.toggle('sel', ccP > 0.5 && t < K.ccPick);
  E['cc-en'].classList.toggle('sel', t >= K.ccPick);

  // Audio sheet
  const auP = t < K.auPick ? easeOut(seg(t, K.auMenu[0], K.auMenu[1]))
    : 1 - easeInOut(seg(t, K.auClose[0], K.auClose[1]));
  E['au-sheet'].style.transform = `translateY(${(1 - auP) * 110}%)`;
  E['au-back'].style.opacity = String(auP * 0.5);
  E['au-org'].classList.toggle('sel', auP > 0.5 && t < K.auPick);
  E['au-de'].classList.toggle('sel', t >= K.auPick);

  // video toast
  const t1op = seg(t, K.toast1[0], K.toast1[0] + 220) * (1 - seg(t, K.toast1[1] - 300, K.toast1[1]));
  E['vp-toast'].style.opacity = String(t1op);
  E['vp-toast'].style.transform = `translateX(-50%) translateY(${(1 - t1op) * 14}px)`;

  // ----- music layer -----
  const mPaused = t >= K.mPause && t < K.mResume;
  E['mpp-icon'].innerHTML = mPaused ? PLAY_SVG : PAUSE_SVG;
  const mo = easeOut(seg(t, K.mOpen[0], K.mOpen[1]));
  const mc = seg(t, K.mClose[0], K.mClose[1]);
  E.mp.style.opacity = String(mo * (1 - mc));
  E.mp.style.transform = `scale(${lerp(0.94, 1, mo)})`;
  E.mp.style.zIndex = '20';

  // song time + seekbar
  const st = songT(t);
  const mfill = st / SONG_LEN * 100;
  E['mp-seek-fill'].style.width = mfill + '%';
  E['mp-knob'].style.left = mfill + '%';
  E['mp-t-cur'].textContent = fmt(st);

  // lyrics open state
  const lo = easeInOut(seg(t, K.lyrOpen[0], K.lyrOpen[1]));
  E['mp-art-wrap'].style.opacity = String(1 - lo * 0.96);
  E['mp-art-wrap'].style.transform = `translateY(${-16 * lo}px) scale(${1 - 0.1 * lo})`;
  E['mp-lyr'].style.opacity = String(lo);
  E['mp-lyr'].style.transform = `translateY(${(1 - lo) * 40}px)`;
  E['chip-lyrics'].classList.toggle('hot', lo > 0.5);

  // karaoke highlight + scroll
  const idx = activeLyricIdx(st);
  const shown = lo > 0.5 ? idx : -1;
  if (idx !== lyrLastIdx) {
    if (t <= lyrSwitchT + 5) { lyrPrevIdx = idx; } else { lyrPrevIdx = lyrLastIdx; }
    lyrSwitchT = t; lyrLastIdx = idx;
  }
  for (let i = 0; i < 7; i++) {
    const el = lyrEls[i];
    el.classList.toggle('active', lo > 0.5 && i === shown);
    el.classList.toggle('past', lo > 0.5 && shown >= 0 && i < shown);
  }
  const yTarget = shown >= 0 ? yFor(shown) : yFor(0);
  const yPrev = shown >= 0 ? yFor(lyrPrevIdx < 0 ? 0 : lyrPrevIdx) : yFor(0);
  const yp = easeInOut(seg(t, lyrSwitchT, lyrSwitchT + 380));
  E['lyr-inner'].style.transform = `translateY(${lerp(yPrev, yTarget, yp)}px)`;

  // seek hint
  const hop = seg(t, K.seekHint[0], K.seekHint[1]) * (1 - seg(t, K.seekHintOut[0], K.seekHintOut[1]));
  E['lyr-hint'].style.opacity = String(hop * lo);

  // ----- EQ sheet -----
  const openP = easeOut(seg(t, K.eqOpen[0], K.eqOpen[1]));
  const closeP = easeInOut(seg(t, K.eqClose[0], K.eqClose[1]));
  E['eq-sheet'].style.transform = `translateY(${(1 - openP + closeP) * 110}%)`;
  E['eq-back'].style.opacity = String((openP - closeP) * 0.45);

  // bass boost animation
  const ba = easeOut(seg(t, K.bassAnim[0], K.bassAnim[1]));
  const B = 8 * ba, C = 1.5 * ba, S = 0;
  const pct = d => (d + 12) / 24 * 100;
  E['sl-bass'].style.height = pct(B) + '%';
  E['kn-bass'].style.bottom = pct(B) + '%';
  E['sl-mid'].style.height = pct(C) + '%';
  E['kn-mid'].style.bottom = pct(C) + '%';
  E['sl-spat'].style.height = '50%';
  E['kn-spat'].style.bottom = '50%';
  E['vl-bass'].textContent = '+' + B.toFixed(1) + ' dB';
  E['vl-mid'].textContent = C > 0 ? '+' + C.toFixed(1) + ' dB' : '+0 dB';
  E['vl-spat'].textContent = 'Off';
  E['pr-bass'].classList.toggle('sel', t >= K.bassPick);
  E['chip-eq'].classList.toggle('hot', seg(t, K.eqOpen[0], K.eqOpen[1]) > 0.5 && t < K.eqClose[0]);

  // EQ curve
  const pts = eqCurve(B, C, S);
  const line = pts.map(p => p[0] + ',' + p[1].toFixed(1)).join(' ');
  E['eq-curve'].innerHTML =
    `<polyline points="${line}" fill="none" stroke="#007AFF" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>` +
    pts.map(p => `<circle cx="${p[0]}" cy="${p[1].toFixed(1)}" r="4" fill="#fff" stroke="#007AFF" stroke-width="2"/>`).join('');

  // music toast
  const m1op = seg(t, K.mToast[0], K.mToast[0] + 220) * (1 - seg(t, K.mToast[1] - 300, K.mToast[1]));
  E['mp-toast'].style.opacity = String(m1op);
  E['mp-toast'].style.transform = `translateX(-50%) translateY(${(1 - m1op) * 14}px)`;

  // art visualizer (reacts to bass boost — frozen while the song is paused)
  const vt2 = mPaused ? K.mPause : t;
  const bars = vizBars();
  const bb = B / 8;
  const beat = (st * 1.9) % 1;
  const bp = Math.pow(1 - beat, 3) * 0.5 * bb;
  for (let i = 0; i < bars.length; i++) {
    let h = 8 + 50 * Math.abs(Math.sin(vt2 * 0.0011 * (0.7 + i * 0.09) + i * 1.3)) * (0.55 + 0.45 * Math.abs(Math.sin(vt2 * 0.0007 + i * 0.7)));
    if (i < 6) h = h * (1 + 0.55 * bb + bp);
    bars[i].style.height = clamp(h, 6, 100) + 'px';
  }

  // song bubble waveform (played part turns blue)
  const wbs = waveBars();
  const played = st / SONG_LEN;
  for (let i = 0; i < wbs.length; i++) {
    wbs[i].classList.toggle('hot', i / wbs.length < played && t >= K.chat2At);
  }

  // ----- mini player bar (end, back in chat) -----
  const mo2 = easeOut(seg(t, K.miniIn[0], K.miniIn[1]));
  E.minibar.style.opacity = String(mo2);
  E.minibar.style.transform = `translateY(${lerp(-76, 0, mo2)}px)`;
  for (let i = 0; i < miniViz.length; i++) {
    const h = 4 + 11 * Math.abs(Math.sin(t * 0.004 * (0.7 + i * 0.15) + i * 1.1));
    miniViz[i].style.height = h.toFixed(1) + 'px';
  }

  drawRipples(t);
}

// ============================================================
//  BOOT + INTERACTIVE CONTROLS (hidden in video mode)
// ============================================================
function init() {
  buildStars(); buildSparks(); buildViz(); buildSongWave();
  addRippleTo(lyrEls[4], 'rp-ly4', K.seekTap);
  addRippleTo(E['pr-bass'], 'rp-bassx', K.bassPick);
  addRippleTo(E['b-play'], 'rp-play2', K.vResume);
  addRippleTo(E['b-mp-play'], 'rp-mp2', K.mResume);
  addRippleTo(E['vp-media'], 'rp-ctr', K.centerTap);

  requestAnimationFrame(() => { measure(); set(0); });

  const videoMode = new URLSearchParams(location.search).get('video') === '1';
  document.body.classList.toggle('video-mode', videoMode);
  if (videoMode) return;

  const scrub = $id('c-scrub');
  scrub.max = String(K.DUR);
  let cur = 0, playing = false, last = 0;
  const time = $id('c-time');
  const loop = ts => {
    if (!playing) return;
    cur = Math.min(K.DUR, cur + (ts - last));
    last = ts;
    set(cur); scrub.value = cur;
    time.textContent = (cur / 1000).toFixed(1) + 's';
    if (cur >= K.DUR) { playing = false; $id('c-play').textContent = '▶'; return; }
    requestAnimationFrame(loop);
  };
  $id('c-play').onclick = () => {
    playing = !playing;
    $id('c-play').textContent = playing ? '⏸' : '▶';
    if (playing) { if (cur >= K.DUR) cur = 0; last = performance.now(); requestAnimationFrame(loop); }
  };
  $id('c-restart').onclick = () => { cur = 0; scrub.value = 0; set(0); time.textContent = '0.0s'; };
  scrub.oninput = () => { cur = +scrub.value; playing = false; $id('c-play').textContent = '▶'; set(cur); time.textContent = (cur / 1000).toFixed(1) + 's'; };
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
else init();

window.TL = { DUR: K.DUR, set };
