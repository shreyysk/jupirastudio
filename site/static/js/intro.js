/* The opening: Jupiter, "jupira", STUDIO, then the whole logo moves to the top left corner.
   Drawn on one canvas from one clock.
   0.0s  Jupiter comes out of the dark, its moons draw the ring
   1.35s Jupiter glides to the top of the "j" while "jupira" rises
   2.25s it touches down, the letters give a little and the dot of the "i" floats up
   2.5s  STUDIO opens out, then light passes over the name
   3.35s the whole logo moves to the corner and the website appears
   Every visit starts here: whoever arrives on another page (from Google, a link, a typed address) or refreshes it is
   taken to the homepage, and the opening plays. Not when moving between our own pages. A click, a scroll or Escape hurries it along. */
(function () {
  "use strict";
  const $ = s => document.querySelector(s), body = document.body, intro = $('#intro'), skip = $('#skip');
  if (!intro) return;
  const entry = performance.getEntriesByType('navigation')[0], how = entry ? entry.type : 'navigate', refreshed = how === 'reload';
  const fromUs = document.referrer.startsWith(location.origin + '/'), isHome = location.pathname === '/';
  // left by the page that sent the visitor here, because by then the visit looks like it comes from one of our pages
  let sent = false;
  try { sent = isHome && !!sessionStorage.getItem('jupira-start'); sessionStorage.removeItem('jupira-start'); } catch (e) {}
  // straight to the page: admin preview, coming from another of our pages, the back button, or a link to a section
  if (intro.hasAttribute('data-skip') || !refreshed && !sent && (fromUs || how === 'back_forward' || isHome && location.hash.length > 1)) {
    body.classList.remove('intro'); body.classList.add('ready'); intro.remove(); skip.remove(); return;
  }
  if (!isHome) { // the dark cover stays up; js/track.js first notes where the visitor came from
    addEventListener('DOMContentLoaded', () => {
      try { sessionStorage.setItem('jupira-start', '1'); } catch (e) {}
      location.replace('/');
    });
    return;
  }
  // a refresh begins at the top again, not where the visitor was
  if (refreshed) {
    history.scrollRestoration = 'manual';
    if (location.hash) history.replaceState(history.state, '', location.pathname + location.search);
  }
  // held there while the opening covers the page, because the browser scrolls back at a moment of its own
  const toTop = () => { if (scrollY) scrollTo({ top: 0, behavior: 'instant' }); };

  // the approved logo (img/logo-dark.svg) as shapes
  const LOGO = {
  dot: [162.37, -78.59, 10.5],
  studioAt: [137.98, 50.0],
  letters: [
    "M6.201 -54.59V2.588C6.201 6.787 4.395 8.887 -0.488 8.887H-2.441V20.41H0.537C13.184 20.41 20.898 15.332 20.898 2.783V-54.59Z",
    "M50.948 0.684C59.249 0.684 64.816 -3.613 67.892 -11.328L68.087 0H81.954V-54.59H67.257V-22.998C67.257 -15.771 62.862 -11.572 56.661 -11.572C50.509 -11.572 46.798 -15.625 46.798 -22.412V-54.59H32.15V-19.873C32.15 -7.08 39.62 0.684 50.948 0.684Z",
    "M93.205 20.41H107.854V-8.74H108.293C110.344 -4.346 114.836 0.928 123.772 0.928C136.37 0.928 145.989 -9.033 145.989 -27.197C145.989 -45.85 135.979 -55.273 123.87 -55.273C114.592 -55.273 110.295 -49.756 108.293 -45.41H107.61V-54.59H93.205ZM119.28 -10.84C111.809 -10.84 107.512 -17.383 107.512 -27.246C107.512 -37.158 111.76 -43.555 119.28 -43.555C126.946 -43.555 130.998 -36.816 130.998 -27.246C130.998 -17.627 126.897 -10.84 119.28 -10.84Z",
    "M155.043 0H169.691V-54.59H155.043Z",
    "M180.942 0H195.591V-31.055C195.591 -37.842 200.522 -42.48 207.261 -42.48C209.409 -42.48 212.29 -42.139 213.608 -41.748V-54.834C212.29 -55.127 210.386 -55.322 208.872 -55.322C202.72 -55.322 197.69 -51.807 195.688 -45.068H195.102V-54.59H180.942Z",
    "M235.699 1.074C243.756 1.074 249.029 -2.49 251.666 -7.568H252.154V0H266.021V-36.768C266.021 -50 254.596 -55.273 242.877 -55.273C230.67 -55.273 221.881 -49.854 219.098 -40.381L232.525 -38.135C233.697 -41.65 237.164 -44.434 242.828 -44.434C248.297 -44.434 251.373 -41.797 251.373 -37.158V-36.914C251.373 -33.35 247.516 -32.959 238.141 -32.031C227.398 -31.006 217.535 -27.49 217.535 -15.283C217.535 -4.492 225.299 1.074 235.699 1.074ZM239.85 -9.229C235.016 -9.229 231.598 -11.426 231.598 -15.674C231.598 -20.068 235.211 -22.168 240.631 -22.949C243.854 -23.389 249.664 -24.17 251.471 -25.439V-19.531C251.471 -13.77 246.686 -9.229 239.85 -9.229Z"],
  studio: [
    "M6.169 0.232C9.417 0.232 11.291 -1.475 11.291 -3.822C11.291 -6.318 9.073 -7.264 7.311 -7.719L5.965 -8.071C4.908 -8.35 3.479 -8.841 3.479 -10.149C3.479 -11.318 4.537 -12.172 6.216 -12.172C7.784 -12.172 8.906 -11.448 9.045 -10.187H11.105C11.04 -12.385 9.101 -14.009 6.262 -14.009C3.479 -14.009 1.364 -12.422 1.364 -10.029C1.364 -8.136 2.7 -6.977 4.963 -6.374L6.578 -5.928C8.062 -5.529 9.203 -5.056 9.203 -3.85C9.203 -2.514 7.914 -1.624 6.16 -1.624C4.564 -1.624 3.229 -2.329 3.108 -3.841H0.983C1.113 -1.317 3.062 0.232 6.169 0.232Z",
    "M24.889 -12.005H29.203V0H31.327V-12.005H35.623V-13.823H24.889Z",
    "M55.279 0.213C58.582 0.213 60.771 -1.846 60.771 -4.75V-13.823H58.647V-4.926C58.647 -3.062 57.357 -1.707 55.279 -1.707C53.192 -1.707 51.884 -3.062 51.884 -4.926V-13.823H49.768V-4.75C49.768 -1.846 51.949 0.213 55.279 0.213Z",
    "M80.112 0C84.315 0 86.755 -2.607 86.755 -6.93C86.755 -11.226 84.315 -13.823 80.242 -13.823H75.613V0ZM77.728 -1.855V-11.968H80.103C83.118 -11.968 84.677 -10.177 84.677 -6.93C84.677 -3.655 83.118 -1.855 79.992 -1.855Z",
    "M103.22 -13.823H101.105V0H103.22Z",
    "M123.823 0.186C127.404 0.186 130.048 -2.486 130.048 -6.902C130.048 -11.337 127.404 -14.009 123.823 -14.009C120.233 -14.009 117.579 -11.337 117.579 -6.902C117.579 -2.486 120.233 0.186 123.823 0.186ZM123.823 -1.744C121.448 -1.744 119.676 -3.562 119.676 -6.902C119.676 -10.251 121.448 -12.079 123.823 -12.079C126.179 -12.079 127.951 -10.261 127.951 -6.902C127.951 -3.562 126.179 -1.744 123.823 -1.744Z"],
  bands: [
    {"d": "M44,52 Q72,50.0 100.0,52 T156,52 L156,62 Q128,64.0 100.0,62 T44,62 Z", "c": "#F3E2C2", "o": 1.0},
    {"d": "M44,64 Q72,62.4 100.0,64 T156,64 L156,70 Q128,71.6 100.0,70 T44,70 Z", "c": "#D9A46A", "o": 1.0},
    {"d": "M44,72 Q72,71.0 100.0,72 T156,72 L156,75 Q128,76.0 100.0,75 T44,75 Z", "c": "#B9744C", "o": 0.85},
    {"d": "M44,79 Q72,76.8 100.0,79 T156,79 L156,88 Q128,90.2 100.0,88 T44,88 Z", "c": "#E7C08C", "o": 1.0},
    {"d": "M44,90 Q72,88.2 100.0,90 T156,90 L156,97 Q128,98.8 100.0,97 T44,97 Z", "c": "#C77F52", "o": 1.0},
    {"d": "M44,99 Q72,97.8 100.0,99 T156,99 L156,103 Q128,104.2 100.0,103 T44,103 Z", "c": "#A65A3B", "o": 0.9},
    {"d": "M44,106 Q72,104.0 100.0,106 T156,106 L156,116 Q128,118.0 100.0,116 T44,116 Z", "c": "#E4B987", "o": 1.0},
    {"d": "M44,118 Q72,116.4 100.0,118 T156,118 L156,124 Q128,125.6 100.0,124 T44,124 Z", "c": "#C9875A", "o": 1.0},
    {"d": "M44,127 Q72,126.0 100.0,127 T156,127 L156,130 Q128,131.0 100.0,130 T44,130 Z", "c": "#9F5538", "o": 0.8},
    {"d": "M44,132 Q72,130.0 100.0,132 T156,132 L156,152 Q128,154.0 100.0,152 T44,152 Z", "c": "#B86E48", "o": 1.0}]
};
  const LEAVE = 1350, LANDING = 2250, FLY = 3350, SITE = 3900, LANDED = 4650, END = 4770;
  const INK = '#141413', CREAM = '#ECE6DA', SAND = '#C8A97E', TILT = -22 * Math.PI / 180, TAU = Math.PI * 2;
  const VW = 307, VH = 195, OX = 25.6, OY = 124.59;            // the approved logo's own frame
  const HOME = { x: 16.4, y: -82.59, k: .32 };                 // where Jupiter sits above the "j"
  const canvas = intro.querySelector('.sky'), light = document.documentElement.getAttribute('data-theme') === 'light', navMark = $(light ? '#nav .on-light' : '#nav .on-dark');

  /* ---------- easing: every curve starts and ends without a jolt ---------- */
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
  const span = (t, a, b) => clamp((t - a) / (b - a));
  const mix = (a, b, k) => a + (b - a) * k;
  const soft = k => k * k * (3 - 2 * k);
  const glide = k => k * k * k * (k * (6 * k - 15) + 10);
  const settle = (k, p) => glide(1 - (1 - k) ** p);            // quick to go, very long to arrive
  // the touch-down: a damped spring, in logo units, that Jupiter and the letters share
  const PRESS = 5, WAVE = 14.5, CALM = 5.4;
  const press = ms => ms <= 0 ? 0 : PRESS * Math.exp(-CALM * ms / 1000) * Math.sin(WAVE * ms / 1000);

  /* ---------- logo parts ---------- */
  const P = d => new Path2D(d);
  const letters = LOGO.letters.map(P), studio = LOGO.studio.map(P), bands = LOGO.bands.map(b => ({ ...b, p: P(b.d) }));
  const frontRing = P('M197,100 A97,25 0 0 1 3,100 A97,14 0 0 0 197,100 Z'), backRing = P('M3,100 A97,21 0 0 1 197,100 A97,16 0 0 0 3,100 Z');
  const line = (ry, front) => P(front ? `M197,100 A97,${ry} 0 0 1 3,100` : `M3,100 A97,${ry} 0 0 1 197,100`);
  const frontLine = line(19.5, 1), backLine = line(18.5, 0), frontFine = [16.2, 17.6, 21.6, 23.3].map(r => line(r, 1)), backFine = [17.2, 19.8].map(r => line(r, 0));
  let seed = 11; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  // fine cloud lines, only seen while Jupiter is large
  const wisps = Array.from({ length: 26 }, (_, i) => {
    const y = 54 + i * 3.55 + rnd() * 1.6, a = .5 + rnd() * 1.1, b = rnd() < .5 ? 28 : 14; let d = `M-68,${y} Q${-68 + b / 2},${y - a} ${-68 + b},${y}`;
    for (let x = -68 + 2 * b; x <= 268; x += b) d += ` T${x},${y}`;
    return { p: P(d), c: rnd() < .5 ? '#FFF4DF' : '#8E4A30', w: .35 + rnd() * .6, o: .22 + rnd() * .3, v: .8 + rnd() * .7 };
  });
  const storms = [[-.55, 77, 2.6, 1.1], [-1.35, 112, 3.4, 1.5], [.55, 122, 2.2, 1], [-.1, 60, 2.4, 1], [-2.2, 87, 3, 1.3]];
  const dust = Array.from({ length: 18 }, (_, i) => ({ a: (i % 2 ? 0 : Math.PI) + (rnd() - .5) * 1.1, d: 9 + rnd() * 26, r: .35 + rnd() * .75, l: 500 + rnd() * 450 }));
  const moons = [{ from: 180, end: 60.24, rx: 82, sy: 73.5, home: [38, 56] }, { from: 0, end: 58.8, rx: 82, sy: 83.4, home: [166, 150] }];

  /* ---------- canvases ---------- */
  // on the light version of the site the logo changes to its light colours on the way to the corner
  let day = 0;
  const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const tint = (a, b) => day ? `rgb(${rgb(a).map((v, i) => Math.round(mix(v, rgb(b)[i], day)))})` : a;
  const make = () => { const c = document.createElement('canvas'); c.g = c.getContext('2d'); return c; };
  const main = canvas.getContext('2d'), part = make(), layer = make(), blur = make(), grain = make();
  let W, H, D, S, bigK, stars, goal, noise, halo;
  function layout() {
    W = intro.clientWidth; H = intro.clientHeight;
    D = Math.min(devicePixelRatio || 1, 2, Math.sqrt(8e6 / (W * H)));
    S = Math.min(W * .74, H * .8, 540) / VW;
    bigK = Math.min(W * .86, H * .66, 560) / 200 / S;
    for (const c of [canvas, part, layer, blur]) { c.width = Math.round(W * D); c.height = Math.round(H * D); }
    const r = navMark.getBoundingClientRect(); goal = { x: r.left, y: r.top, k: r.width / VW };
    seed = 7;
    stars = Array.from({ length: 170 }, () => ({ a: rnd() * TAU, r: .08 + rnd() * .9, z: .25 + rnd() * .75, s: .5 + rnd() * .9, c: rnd() < .2, p: rnd() * TAU }));
    halo = main.createRadialGradient(W / 2, H / 2, 0, W / 2, H / 2, Math.min(W * .62, 470));
    for (let i = 0; i <= 8; i++) halo.addColorStop(i / 8, `rgba(200,169,126,${(.17 * (1 - soft(i / 8))).toFixed(4)})`);
    grain.width = grain.height = 160;
    const im = grain.g.createImageData(160, 160);
    for (let i = 0; i < im.data.length; i += 4) { const v = rnd() < .5 ? 0 : 255; im.data[i] = im.data[i + 1] = im.data[i + 2] = v; im.data[i + 3] = rnd() * 5.5; }
    grain.g.putImageData(im, 0, 0); noise = main.createPattern(grain, 'repeat');
  }

  /* ---------- where things are at time t ---------- */
  // the frame that holds the whole logo: still, a slow push in, then the flight to the corner
  function view(t) {
    const p = span(t, FLY, LANDED), e = mix(glide(p), soft(p), .45), f = 1 - e, push = 1 + .03 * soft(span(t, 1500, 4000)) * f;
    const k = Math.exp(mix(Math.log(S), Math.log(goal.k), e)) * push;
    const ax = W / 2, ay = H / 2, bx = goal.x + VW * goal.k / 2, by = goal.y + VH * goal.k / 2;
    const mx = mix(ax, bx, .38), my = mix(ay, by, .94);         // one soft curve: up, then across
    const x = f * f * ax + 2 * f * e * mx + e * e * bx, y = f * f * ay + 2 * f * e * my + e * e * by;
    return { x: x - VW * k / 2, y: y - VH * k / 2, k };
  }
  // Jupiter inside that frame
  function jupiter(t) {
    const T = LANDING - LEAVE, k = span(t, LEAVE, LANDING), g = glide(k);
    const cx = VW / 2 - OX, cy = VH / 2 - OY;
    // the last term lets it arrive with exactly the speed the spring carries on with
    const y = mix(cy, HOME.y, g) - 26 * 16 * (k * (1 - k)) ** 2 + PRESS * WAVE * T / 1000 * k ** 3 * (k - 1) + press(t - LANDING);
    return { x: mix(cx, HOME.x, g), y, k: Math.exp(mix(Math.log(bigK * mix(1.3, 1, settle(span(t, 0, 1900), 2))), Math.log(HOME.k), g)), r: -.22 * Math.sin(Math.PI * k) ** 2 };
  }
  function moonAt(m, t) {
    const turn = settle(span(t, 180, LANDED), 2.8) * (360 + m.end), th = (m.from + turn) * Math.PI / 180;
    const free = soft(span(turn, 200, 360 + m.end)), px = mix(97, m.rx, free) * Math.cos(th), near = Math.sin(th), py = mix(19, m.sy, free) * near;
    // the last few degrees blend onto the exact place in the logo
    const lock = soft(span(turn, 330 + m.end, 360 + m.end)), c = Math.cos(TILT), s = Math.sin(TILT);
    return { x: mix(100 + px * c - py * s, m.home[0], lock), y: mix(100 + px * s + py * c, m.home[1], lock), near, turn, size: mix(1 + near * .22, 1, free) * soft(span(t, 120, 520)) };
  }

  /* ---------- drawing ---------- */
  const reset = g => { g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.globalCompositeOperation = 'source-over'; };
  const wipe = c => { reset(c.g); c.g.clearRect(0, 0, c.width, c.height); };
  const inView = (g, v) => g.setTransform(D * v.k, 0, 0, D * v.k, D * (v.x + OX * v.k), D * (v.y + OY * v.k));
  const disc = (g, x, y, r) => { g.beginPath(); g.arc(x, y, r, 0, TAU); g.fill(); };
  const radial = (g, x, y, r, stops) => { const q = g.createRadialGradient(x, y, 0, x, y, r); stops.forEach(([o, c]) => q.addColorStop(o, c)); return q; };
  const tilt = g => { g.translate(100, 100); g.rotate(TILT); g.translate(-100, -100); };
  function shade(g, x, y, r) { g.fillStyle = radial(g, x - r + .64 * r, y - r + .56 * r, 1.7 * r, [[.45, 'rgba(20,20,19,0)'], [1, 'rgba(20,20,19,.5)']]); disc(g, x, y, r); }

  function drawSky(t) {
    const g = main, away = 1 - soft(span(t, FLY + 80, FLY + 900));
    if (away <= 0) return;
    g.setTransform(D, 0, 0, D, 0, 0);
    g.globalAlpha = away; g.fillStyle = INK; g.fillRect(0, 0, W, H);
    g.globalAlpha = away * soft(span(t, 100, 1300)) * (1 - soft(span(t, FLY - 100, FLY + 700))); g.fillStyle = halo; g.fillRect(0, 0, W, H);
    // the camera glides in, slows down, and pushes on again as the logo leaves
    const travel = .55 * (1 - (1 - span(t, 0, 2600)) ** 3) + .05 * t / END + .45 * span(t, FLY, END) ** 3, R = Math.hypot(W, H) * .62, show = soft(span(t, 0, 700));
    for (const s of stars) {
      const z = s.z + .62 - travel * .9 * s.z, q = s.r * R / z * .8, x = W / 2 + Math.cos(s.a) * q, y = H / 2 + Math.sin(s.a) * q, r = s.s / z * .74;
      const o = away * show * clamp(.95 - z * .55, .12, .9) * (.78 + .22 * Math.sin(t / 420 + s.p));
      g.fillStyle = s.c ? SAND : CREAM;
      if (r > 1.25) { g.globalAlpha = o * .13; disc(g, x, y, r * 3); }
      g.globalAlpha = o; disc(g, x, y, r);
    }
    // a touch of film grain keeps the dark gradients clean
    g.globalAlpha = away; g.fillStyle = noise; g.setTransform(1, 0, 0, 1, 0, 0); g.fillRect(0, 0, canvas.width, canvas.height);
  }

  function drawMoon(g, m, t, front) {
    const n = moonAt(m, t); if ((n.near > 0) !== front || !n.size) return;
    // a soft comet tail while it draws the ring
    const tail = soft(span(t, 220, 420)) * (1 - soft(span(n.turn, 95, 172)));
    if (tail > 0) for (let i = 22; i > 0; i--) {
      const q = moonAt(m, t - i * 7), f = 1 - i / 23;
      if ((q.near > 0) !== front) continue;
      g.globalAlpha = tail * f * f * .2; g.fillStyle = '#FFF3DA'; disc(g, q.x, q.y, (1.5 + 8.5 * f) * q.size);
    }
    g.save(); g.globalAlpha = 1; g.translate(n.x, n.y); g.scale(n.size, n.size);
    const q = g.createLinearGradient(-11, -11, 11, 11); q.addColorStop(0, tint('#F6F0E6', '#9C8068')); q.addColorStop(1, tint('#D8C3A2', '#9C8068')); g.fillStyle = q; disc(g, 0, 0, 11);
    for (const [x, y, r] of [[-3.85, -2.75, 3.08], [3.52, 1.98, 2.2], [-.55, 4.95, 1.65], [4.18, -4.18, 1.21], [-5.28, 2.42, .99]]) {
      g.globalAlpha = .55; g.fillStyle = '#B08A62'; disc(g, x, y, r); g.globalAlpha = .18; g.fillStyle = '#fff'; disc(g, x - r / 4, y - r / 4, r * .55);
    }
    g.globalAlpha = 1; shade(g, 0, 0, 11); g.restore();
  }

  // how much of the ring its moon has drawn so far
  function ringWidth(i, t) { const turn = moonAt(moons[i], t).turn; return turn <= 0 ? 0 : turn >= 180 ? 240 : 97 * (1 - Math.cos(turn * Math.PI / 180)) + 3; }
  function drawRing(g, t, front, fine) {
    const w = ringWidth(front ? 1 : 0, t); if (!w) return;
    const x = front ? 200 - w : 0;
    g.save(); tilt(g); g.beginPath(); g.rect(x, 60, w, 80); g.clip();
    const q = g.createLinearGradient(3, 0, 197, 0); q.addColorStop(0, tint('#CFC2AE', '#8C7660')); q.addColorStop(.55, tint('#F6F1E8', '#B89470')); q.addColorStop(1, tint('#CFC2AE', '#8C7660'));
    g.fillStyle = q; g.fill(front ? frontRing : backRing);
    g.clip(front ? frontRing : backRing); g.strokeStyle = INK;
    g.globalAlpha = front ? .35 : .3; g.lineWidth = front ? 1.2 : 1; g.stroke(front ? frontLine : backLine);
    if (fine > 0) { g.globalAlpha = .2 * fine; g.lineWidth = .4; (front ? frontFine : backFine).forEach(p => g.stroke(p)); }
    g.restore();
  }

  function drawBody(g, t, fine) {
    const spin = 1 - (1 - span(t, 0, LANDED)) ** 4, rest = Math.asin(17 / 48);
    g.save(); g.beginPath(); g.arc(100, 100, 48, 0, TAU); g.clip();
    g.fillStyle = '#E9CFA3'; g.fillRect(50, 50, 100, 100);
    g.save(); tilt(g);
    const slide = -112 * (1 - spin);
    for (const x of [slide, slide + 112]) { g.save(); g.translate(x, 0); for (const b of bands) { g.globalAlpha = b.o; g.fillStyle = b.c; g.fill(b.p); } g.restore(); }
    if (fine > 0) {
      for (const w of wisps) { g.save(); g.translate(slide * w.v * .5, 0); g.globalAlpha = w.o * fine; g.strokeStyle = w.c; g.lineWidth = w.w; g.stroke(w.p); g.restore(); }
      for (const [a0, y, rx, ry] of storms) {
        const a = a0 + spin * 1.5; if (Math.cos(a) <= 0) continue;
        g.globalAlpha = .75 * fine * Math.cos(a); g.fillStyle = '#FFF6E6'; g.beginPath(); g.ellipse(100 + 47 * Math.sin(a), y, rx * Math.cos(a), ry, 0, 0, TAU); g.fill();
      }
    }
    const a = mix(-2.1, rest, spin), c = Math.max(0, Math.cos(a)) / Math.cos(rest);
    if (c > 0) {
      g.save(); g.translate(100 + 48 * Math.sin(a), 0); g.scale(c, 1); g.translate(-117, 0);
      for (const [x, y, rx, ry, col, o] of [[117, 100.5, 11.5, 5.6, '#F2D3A8', .9], [117, 100.5, 9, 4.2, '#A2442C', 1], [115.5, 99.6, 4.5, 1.8, '#C9603F', 1]]) { g.globalAlpha = o; g.fillStyle = col; g.beginPath(); g.ellipse(x, y, rx, ry, 0, 0, TAU); g.fill(); }
      if (fine > 0) { g.globalAlpha = .4 * fine; g.strokeStyle = '#7A2E1C'; g.lineWidth = .4; for (const q of [.55, .78]) { g.beginPath(); g.ellipse(117, 100.5, 9 * q, 4.2 * q, 0, .4, 5.2); g.stroke(); } }
      g.restore();
    }
    if (fine > 0) { // the ring's shadow falls on the clouds
      const drawn = soft(span(moonAt(moons[1], t).turn, 60, 170)); g.fillStyle = '#3A1D10';
      for (const [dy, o] of [[-9, .1], [-7.5, .12], [-6, .14]]) { g.save(); g.translate(0, dy); g.globalAlpha = o * fine * drawn; g.fill(frontRing); g.restore(); }
    }
    g.restore(); g.globalAlpha = 1;
    g.fillStyle = radial(g, 80.8, 76, 48, [[0, 'rgba(255,255,255,.28)'], [1, 'rgba(255,255,255,0)']]); disc(g, 100, 100, 48);
    shade(g, 100, 100, 48);
    if (fine > 0) for (const m of moons) { // moon shadows cross the planet
      const n = moonAt(m, t); if (n.near <= 0) continue;
      g.globalAlpha = fine; g.fillStyle = radial(g, n.x + 7, n.y - 9, 10, [[0, 'rgba(40,18,8,.5)'], [.6, 'rgba(40,18,8,.38)'], [1, 'rgba(40,18,8,0)']]); disc(g, n.x + 7, n.y - 9, 10);
    }
    // sunrise: the night side slides away
    const sun = glide(span(t, 40, 1500)), nx = mix(108, 246, sun), ny = mix(107, 218, sun);
    if (sun < 1) { g.globalAlpha = 1; g.fillStyle = radial(g, nx, ny, 94, [[0, INK], [.66, INK], [.8, 'rgba(20,20,19,.72)'], [.91, 'rgba(20,20,19,.2)'], [1, 'rgba(20,20,19,0)']]); disc(g, nx, ny, 94); }
    g.restore();
  }

  function drawPlanet(target, t, v) {
    const j = jupiter(t), fine = 1 - soft(span(t, LEAVE + 100, LANDING - 150)), show = soft(span(t, 60, 520));
    const g = target.g, frame = c => { inView(c, v); c.translate(j.x, j.y); c.rotate(j.r); c.scale(j.k, j.k); c.translate(-100, -100); };
    const stamp = () => { reset(g); g.globalAlpha = show; g.drawImage(part, 0, 0); };
    if (fine > 0) { // thin warm air around the lit edge
      frame(g); g.globalAlpha = fine * soft(span(t, 250, 1200)); g.fillStyle = radial(g, 97.5, 97, 60, [[0, 'rgba(255,214,150,0)'], [.68, 'rgba(255,214,150,0)'], [.73, 'rgba(255,214,150,.24)'], [.86, 'rgba(255,214,150,.09)'], [1, 'rgba(255,214,150,0)']]); disc(g, 97.5, 97, 60);
    }
    wipe(part); frame(part.g); drawRing(part.g, t, false, fine); part.g.globalCompositeOperation = 'destination-out'; part.g.fillStyle = '#000'; disc(part.g, 100, 100, 52.5); stamp();
    frame(g); moons.forEach(m => drawMoon(g, m, t, false));
    wipe(part); frame(part.g); drawBody(part.g, t, fine); part.g.save(); part.g.globalCompositeOperation = 'destination-out'; tilt(part.g); part.g.beginPath(); part.g.rect(200 - ringWidth(1, t), 40, 260, 120); part.g.clip(); part.g.fillStyle = part.g.strokeStyle = '#000'; part.g.lineWidth = 9; part.g.lineJoin = 'round'; part.g.globalAlpha = 1; part.g.fill(frontRing); part.g.stroke(frontRing); part.g.restore(); stamp();
    frame(g); g.globalAlpha = 1; drawRing(g, t, true, fine); moons.forEach(m => drawMoon(g, m, t, true));
  }

  function drawName(g, t, v) {
    inView(g, v); g.globalAlpha = 1;
    // light passes over the name once
    const gl = mix(-60, 330, soft(span(t, 2700, 3650))), lit = (base, hot) => { const q = g.createLinearGradient(gl - 34, -20, gl + 34, 12); q.addColorStop(0, base); q.addColorStop(.5, hot); q.addColorStop(1, base); return q; };
    // the dot starts inside the "i" and floats up into place
    const s = (t - LANDING - 90) / 1000;
    if (s > 0) {
      const swing = Math.exp(-6.4 * s) * (Math.cos(10.5 * s) + 6.4 / 10.5 * Math.sin(10.5 * s)), y = LOGO.dot[1] + 34 * swing * (1 - soft(span(t, 3200, 3400)));
      const r = LOGO.dot[2] * mix(.58, 1, soft(span(s, .04, .34)));
      g.globalAlpha = .3 * soft(span(s, .05, .25)) * (1 - soft(span(s, .25, .9)));
      if (g.globalAlpha > .003) { g.fillStyle = radial(g, LOGO.dot[0], y, r * 2.6, [[0, 'rgba(200,169,126,.9)'], [1, 'rgba(200,169,126,0)']]); disc(g, LOGO.dot[0], y, r * 2.6); }
      g.globalAlpha = 1; g.fillStyle = tint(SAND, '#C29E6C'); disc(g, LOGO.dot[0], y, r);
    }
    g.fillStyle = day ? tint(CREAM, INK) : lit(CREAM, '#FFFDF7');
    letters.forEach((p, i) => {
      const k = span(t, 1600 + i * 70, 2620 + i * 70); if (!k) return;
      const rise = settle(k, 2.4), y = (1 - rise) * 98 + (i ? press(t - LANDING - i * 48) * .5 : 0);
      g.save();
      if (rise < 1) { // letters come up through a soft edge, not a hard line
        const a = clamp((1 - rise) * 12), q = g.createLinearGradient(0, 21, 0, 33); q.addColorStop(0, CREAM); q.addColorStop(1, `rgba(236,230,218,${1 - a})`); g.fillStyle = q;
        g.beginPath(); g.rect(-40, -120, 340, 153 + 80 * (1 - a)); g.clip();
      }
      g.translate(0, y);
      if (rise < 1) { const a = clamp((1 - rise) * 12), q = g.createLinearGradient(0, 21 - y, 0, 33 - y); q.addColorStop(0, CREAM); q.addColorStop(1, `rgba(236,230,218,${1 - a})`); g.fillStyle = q; }
      if (!i) { g.translate(0, 20.41); g.scale(1, 1 - press(t - LANDING) / 75); g.translate(0, -20.41); }
      g.fill(p); g.restore();
    });
    // a pinch of moon dust where Jupiter touches down
    if (t > LANDING - 40 && t < LANDING + 1000) for (const d of dust) {
      const k = span(t, LANDING - 40, LANDING + d.l), f = 1 - (1 - k) ** 3; if (k >= 1) continue;
      g.globalAlpha = .8 * soft(span(k, 0, .12)) * (1 - k) ** 1.5; g.fillStyle = SAND;
      disc(g, 14 + Math.cos(d.a) * (6 + d.d * f), -58 + Math.sin(d.a) * d.d * f * .5 + 7 * k * k, d.r);
    }
    g.save(); g.translate(...LOGO.studioAt); g.fillStyle = day ? tint(SAND, '#9C7A4E') : lit(SAND, '#F3DDB9');
    studio.forEach((p, i) => {
      const from = 2480 + Math.abs(2.5 - i) * 45, k = settle(span(t, from, from + 1000), 2); if (!k) return;
      g.save(); g.globalAlpha = soft(span(t, from + 60, from + 620)); g.translate((1 - k) * (2.5 - i) * 13, (1 - k) * -5); g.fill(p); g.restore();
    });
    g.restore();
  }

  // Draws a layer the way a film camera would see it: fast moves leave a natural blur.
  // box(q) is the part of the screen the layer covers, so only that part is copied.
  function expose(paint, t, place, box) {
    const SHUTTER = 4, now = place(t), first = place(t - SHUTTER), moved = Math.hypot(first.x - now.x, first.y - now.y) * D;
    wipe(layer); paint(layer, now);
    const b = box(now), x = clamp(Math.floor(b.x * D), 0, canvas.width - 1), y = clamp(Math.floor(b.y * D), 0, canvas.height - 1),
          w = clamp(Math.ceil(b.w * D), 1, canvas.width - x), h = clamp(Math.ceil(b.h * D), 1, canvas.height - y);
    let src = layer;
    if (moved > 1) {
      const N = moved > 5 ? 15 : 5, g = blur.g;                 // both divide 255 exactly, so no colour is lost
      wipe(blur); g.globalCompositeOperation = 'lighter'; g.globalAlpha = 1 / N;
      for (let i = 0; i < N; i++) {
        const q = place(t - SHUTTER * i / (N - 1)), k = q.k / now.k;
        g.setTransform(k, 0, 0, k, D * (q.x - k * now.x), D * (q.y - k * now.y)); g.drawImage(layer, x, y, w, h, x, y, w, h);
      }
      src = blur;
    }
    reset(main); main.globalAlpha = 1 - soft(span(t, LANDED, END)); main.drawImage(src, 0, 0);
  }

  function paint(t) {
    reset(main); main.clearRect(0, 0, canvas.width, canvas.height);
    day = light ? soft(span(t, FLY + 80, FLY + 900)) : 0;
    drawSky(t);
    if (t >= FLY) expose((l, v) => { drawName(l.g, t, v); drawPlanet(l, t, v); }, t, view, v => ({ x: v.x - 20 * v.k, y: v.y - 30 * v.k, w: 350 * v.k, h: 250 * v.k }));
    else {
      const v = view(t); reset(main); drawName(main, t, v);
      expose(l => drawPlanet(l, t, v), t, q => { const j = jupiter(q); return { x: v.x + (OX + j.x) * v.k, y: v.y + (OY + j.y) * v.k, k: j.k }; }, q => { const k = q.k * v.k; return { x: q.x - 135 * k, y: q.y - 135 * k, w: 270 * k, h: 270 * k }; });
    }
    skip.style.opacity = soft(span(t, 700, 1300)) * (1 - soft(span(t, FLY - 400, FLY))) * .9;
  }

  /* ---------- the clock ---------- */
  let now = 0, hurry = 0, last = 0;
  const is = (c, on) => body.classList.toggle(c, on);
  const skipNow = () => { if (now < FLY && !hurry) hurry = 1; };
  const onKey = e => { if (e.key === 'Escape') skipNow(); };
  function finish() {
    is('ready', true); is('landed', false); is('intro', false);
    intro.remove(); skip.remove();
    if (refreshed) history.scrollRestoration = 'auto';
    removeEventListener('wheel', skipNow); removeEventListener('touchmove', skipNow); removeEventListener('keydown', onKey); removeEventListener('resize', layout);
    for (const c of [canvas, part, layer, blur, grain]) c.width = c.height = 0;   // hand the memory back
  }
  function frame(ts) {
    // a slow phone plays a little longer instead of jumping
    const dt = Math.min(ts - (last || ts), 50); last = ts;
    // skipping speeds the film up smoothly, it never cuts
    hurry += ((hurry && now < FLY ? 7 : hurry ? 1.4 : 0) - hurry) * Math.min(1, dt / 90);
    now += dt * Math.max(1, hurry);
    if (now >= END) return finish();
    if (refreshed && now < FLY) toTop();
    is('ready', now >= SITE); is('landed', now >= LANDED);
    intro.style.pointerEvents = now >= FLY ? 'none' : '';
    try { paint(now); } catch (e) { return finish(); }   // never leave a visitor behind a stuck opening
    requestAnimationFrame(frame);
  }

  intro.addEventListener('click', skipNow);
  addEventListener('wheel', skipNow, { passive: true });
  addEventListener('touchmove', skipNow, { passive: true });
  addEventListener('keydown', onKey);
  addEventListener('resize', layout);
  try { layout(); paint(0); intro.style.background = 'none'; requestAnimationFrame(frame); } catch (e) { finish(); }
})();
