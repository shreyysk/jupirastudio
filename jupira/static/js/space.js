/* Video planets: a video type with more than one film opens in space, every film a small round planet.
   They float, bump softly and can be thrown; a click opens the film.
   jspace.open({cat, items:[{title, loop, poster}], pick(i, el, done)}, fromElement, onClose)
   pick() plays film i and calls done() when it is closed. */
(function () {
  "use strict";
  const still = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  const save = !!(navigator.connection && navigator.connection.saveData);
  const TAU = Math.PI * 2, clamp = (v, a, b) => Math.max(a, Math.min(b, v)), mix = (a, b, t) => a + (b - a) * t;
  const wrap = (v, n) => ((v % n) + n) % n, rnd = i => { const s = Math.sin(i * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };
  const ease = t => 1 - Math.pow(1 - clamp(t, 0, 1), 3);

  const dlg = document.createElement('dialog');
  dlg.className = 'sp'; dlg.tabIndex = -1;
  dlg.innerHTML = `<canvas class="sp-sky"></canvas><div class="sp-world"></div>
    <div class="sp-top"><h2></h2><p></p><button type="button" class="sp-x" aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div><p class="sp-hint"></p>`;
  document.body.appendChild(dlg);
  const $ = s => dlg.querySelector(s), world = $('.sp-world'), sky = $('.sp-sky'), g = sky.getContext('2d'), hint = $('.sp-hint');

  /* ---------- state ---------- */
  let W, H, phone, top, h, V = [], opt = null, onEnd = null, raf = 0, last = 0, clock = 0, born = 0, origin = [0, 0], paused = false, closing = false, calm = 1, hot = null, held = null, grab = null, phase = 0, lastPick = 0;
  let mx = 0, my = 0;                          // where the mouse is, -1 to 1
  const NAME = 26, STARS = [];                 // NAME: room for the title under a planet
  for (let i = 0; i < 260; i++) STARS.push([rnd(i) * 2 - 1, rnd(i + 500) * 2 - 1, .15 + rnd(i + 900) * .85, rnd(i + 1300)]);

  function stars(t) {
    g.clearRect(0, 0, sky.width, sky.height);
    const k = sky.width / W;
    for (const [x, y, z, h] of STARS) {
      const px = wrap((x + 1) / 2 * W - mx * 14 * (1 - z), W), py = wrap((y + 1) / 2 * H - my * 14 * (1 - z), H), r = .5 + (1 - z) * 1.3;
      let a = .35 + .5 * h;
      if (!still) a *= .7 + .3 * Math.sin(t * (.6 + h) + h * 40);
      g.globalAlpha = clamp(a, 0, 1); g.fillStyle = h > .8 ? '#C8A97E' : '#ECE6DA';
      g.beginPath(); g.arc(px * k, py * k, r * k, 0, TAU); g.fill();
    }
  }
  function put(v) {                            // the planets fly out of the button that was clicked
    const e = still ? 1 : ease((clock - born - v.i * Math.min(.05, .8 / V.length)) / 1.1), x = mix(origin[0], v.px, e), y = mix(origin[1], v.py, e);
    v.el.style.transform = `translate3d(${(x - v.r).toFixed(2)}px,${(y - v.r).toFixed(2)}px,0) scale(${(mix(.08, 1, e) * (v === hot ? 1.04 : 1)).toFixed(4)})`;
    v.el.style.zIndex = v === hot ? 900 : 10 + v.i; v.el.style.opacity = Math.min(1, e * 3);
  }
  /* only the biggest videos on screen move; the others show their picture */
  function choose() {
    if (still || save) return;
    const seen = [...V].sort((a, b) => (b === hot) - (a === hot) || b.r - a.r);
    const on = new Set(paused ? [] : seen.slice(0, phone ? 4 : 8));
    V.forEach(v => { if (on.has(v)) { if (!v.it.loop) return; if (!v.film.src) v.film.src = v.it.loop; if (v.film.paused) v.film.play().catch(() => {}); } else if (!v.film.paused) v.film.pause(); });
  }
  const TOP = () => phone ? 74 : 96, FOOT = () => (parseFloat(getComputedStyle(dlg).getPropertyValue('--sp-foot')) || 26) + 40;

  /* ---------- how the planets move and where they fit ---------- */
  function step(dt, t) {
    for (const v of V) {
      if (v === grab) continue;
      v.vx += ((W / 2 - v.px) * .012 + Math.sin(t * .37 + v.i * 2.1) * 15) * dt; v.vy += ((top + h / 2 - v.py) * .02 + Math.cos(t * .31 + v.i * 1.3) * 15) * dt;
      const q = Math.exp(-dt * .5); v.vx *= q; v.vy *= q; v.px += v.vx * dt; v.py += v.vy * dt;
    }
    for (let n = 0; n < 3; n++) {
      for (let i = 0; i < V.length; i++) for (let j = i + 1; j < V.length; j++) {
        const a = V[i], b = V[j], dx = b.px - a.px, dy = b.py - a.py, d = Math.hypot(dx, dy) || 1, o = a.r * (a.ring ? 1.22 : 1) + b.r * (b.ring ? 1.22 : 1) + NAME - d; if (o <= 0) continue;
        const x = dx / d, y = dy / d, ma = a === grab ? 0 : b === grab ? 1 : b.r * b.r / (a.r * a.r + b.r * b.r), mb = b === grab ? 0 : 1 - ma, p = o * .5;
        a.px -= x * p * ma; a.py -= y * p * ma; b.px += x * p * mb; b.py += y * p * mb;
        const rel = (b.vx - a.vx) * x + (b.vy - a.vy) * y; if (rel < 0 && !n) { a.vx += x * rel * 1.5 * ma; a.vy += y * rel * 1.5 * ma; b.vx -= x * rel * 1.5 * mb; b.vy -= y * rel * 1.5 * mb; }
      }
      for (const v of V) { const r = v.r + 4; if (v.px < r) { v.px = r; v.vx = Math.abs(v.vx) * .7; } if (v.px > W - r) { v.px = W - r; v.vx = -Math.abs(v.vx) * .7; }
        if (v.py < top + r) { v.py = top + r; v.vy = Math.abs(v.vy) * .7; } if (v.py > top + h - r - 18) { v.py = top + h - r - 18; v.vy = -Math.abs(v.vy) * .7; } }
    }
  }
  function place() {
    top = TOP() - 10; h = H - top - FOOT();
    const n = V.length, base = Math.min(Math.sqrt(W * h * (phone ? .38 : .4) / n / Math.PI), h * .24, W * .24);
    V.forEach((v, i) => { v.r = base * [1.22, .84, 1, .76, 1.1, .9][i % 6]; v.el.style.width = v.el.style.height = v.r * 2 + 'px'; v.el.style.setProperty('--d', v.r * 2 + 'px');
      if (v.px == null) { const a = i * 2.39996, q = Math.sqrt((i + .5) / n); v.px = W / 2 + Math.cos(a) * q * W * .42; v.py = top + h / 2 + Math.sin(a) * q * h * .4; v.vx = v.vy = 0; }
      if (i % 5 === 2 && !v.ring) { v.ring = 1; v.el.insertAdjacentHTML('beforeend', '<svg class="sp-ring" viewBox="-79 -79 158 158" aria-hidden="true"><path d="M-48 -9C-66 -3 -76 4 -74 9C-70 20 70 20 74 9C76 4 66 -3 48 -9"/></svg>'); } });
    dlg.classList.toggle('sp-many', base < 34);      // no room for the titles: they show in the player
    for (let i = 0; i < 260; i++) step(1 / 60, i / 60);
    V.forEach(v => { v.vx *= .3; v.vy *= .3; });
  }

  /* ---------- the loop ---------- */
  function frame(now) {
    raf = requestAnimationFrame(frame);
    const dt = Math.min(.05, (now - last) / 1000 || 0); last = now;
    if (paused) return;
    calm += ((hot || held ? .12 : 1) - calm) * Math.min(1, dt * 7);          // slow down while the mouse is on a video, so it is easy to click
    const q = still ? 0 : dt * calm; clock += dt; phase += q;
    stars(clock); if (q) step(q, phase); V.forEach(put);
    if (now - lastPick > 350) { lastPick = now; choose(); }
  }
  function layout() {
    W = dlg.clientWidth; H = dlg.clientHeight; phone = W <= 700 || H <= 480;
    const r = Math.min(2, devicePixelRatio || 1); sky.width = W * r; sky.height = H * r; place();
  }
  function build() {
    cancelAnimationFrame(raf); V.forEach(v => { v.film.pause(); v.film.removeAttribute('src'); v.film.load(); });
    world.textContent = ''; hot = held = null; mx = my = phase = 0; calm = 1; grab = null; world.classList.remove('held');
    dlg.classList.add('on');
    V = opt.items.map((it, i) => {
      const el = document.createElement('button'); el.type = 'button'; el.className = 'sp-v'; el.setAttribute('aria-label', 'Watch ' + it.title);
      const f = document.createElement('span'), film = document.createElement('video'), n = document.createElement('span');
      f.className = 'sp-f'; n.className = 'sp-n'; n.textContent = it.title; film.muted = film.loop = film.playsInline = true; film.preload = 'none'; film.tabIndex = -1; film.disablePictureInPicture = true; if (it.poster) film.poster = it.poster;
      f.append(film, document.createElement('i')); el.append(f, n); world.appendChild(el);
      const v = { i, it, el, film };
      el.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse' && !held) heat(v); });
      el.addEventListener('pointerleave', () => { if (hot === v) heat(null); });
      el.addEventListener('click', () => { if (moved) { moved = false; return; } watch(v); });
      return v;
    });
    layout(); born = clock;
    const touch = matchMedia('(hover: none)').matches; hint.textContent = `Throw them around. ${touch ? 'Tap' : 'Click'} any planet to watch it.`; hint.classList.remove('gone');
    last = performance.now(); lastPick = 0; paused = false; raf = requestAnimationFrame(frame);
  }
  function heat(v) { if (hot) hot.el.classList.remove('hot'); hot = v; if (v) v.el.classList.add('hot'); }
  function watch(v) {
    paused = true; heat(null); choose(); V.forEach(o => o.film.pause());
    opt.pick(v.i, v.film, () => { document.documentElement.classList.add('jp-lock'); paused = false; last = performance.now(); lastPick = 0; v.el.focus({ preventScroll: true, focusVisible: false }); });
  }

  /* ---------- drag and throw ---------- */
  let moved = false;
  function push(dx, dy) {                      // pull one planet, or, from empty space, nudge them all
    if (grab) { grab.px += dx; grab.py += dy; if (still) step(0, 0); }
    else V.forEach((v, i) => { v.vx += dx * (1 + i % 3 * .4); v.vy += dy * (1 + i % 3 * .4); });
  }
  world.addEventListener('pointerdown', e => {
    if (e.button > 0 || held) return; moved = false;
    held = { id: e.pointerId, x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY, t: performance.now(), vx: 0, vy: 0, v: V.find(v => v.el.contains(e.target)) };
  });
  world.addEventListener('pointermove', e => {
    if (e.pointerType === 'mouse') { mx = e.clientX / W * 2 - 1; my = e.clientY / H * 2 - 1; }
    if (!held || held.id !== e.pointerId) return;
    if (!moved) { if (Math.hypot(e.clientX - held.sx, e.clientY - held.sy) < 7) return; moved = true; heat(null); world.setPointerCapture(e.pointerId); world.classList.add('held'); hint.classList.add('gone'); grab = held.v || null; held.x = e.clientX; held.y = e.clientY; }
    const now = performance.now(), dt = Math.max(4, now - held.t) / 1000, dx = e.clientX - held.x, dy = e.clientY - held.y;
    push(dx, dy); held.vx = mix(held.vx, dx / dt, .4); held.vy = mix(held.vy, dy / dt, .4); held.x = e.clientX; held.y = e.clientY; held.t = now;
  });
  function drop(e) {
    if (!held || held.id !== e.pointerId) return;
    if (moved) { if (performance.now() - held.t > 90 || still) held.vx = held.vy = 0; if (grab) { grab.vx = clamp(held.vx, -1400, 1400); grab.vy = clamp(held.vy, -1400, 1400); } setTimeout(() => { moved = false; }, 0); }
    held = grab = null; world.classList.remove('held');
  }
  world.addEventListener('pointerup', drop); world.addEventListener('pointercancel', drop);
  dlg.addEventListener('wheel', e => { if (!e.ctrlKey) e.preventDefault(); }, { passive: false });      // the page behind stays where it is
  dlg.addEventListener('contextmenu', e => e.preventDefault());        // no "save video as"
  dlg.addEventListener('dragstart', e => e.preventDefault());
  addEventListener('resize', () => { if (dlg.open) layout(); });
  document.addEventListener('visibilitychange', () => { last = performance.now(); });

  /* ---------- open and close ---------- */
  function open(o, from, done) {
    if (dlg.open) return;
    opt = o; onEnd = done; closing = false;
    const h = $('h2'); h.textContent = o.cat; h.insertAdjacentHTML('beforeend', '<b>.</b>'); $('.sp-top p').textContent = o.items.length + ' videos';
    dlg.setAttribute('aria-label', o.cat + ' videos');
    const b = from && from.getBoundingClientRect(); origin = b ? [b.left + b.width / 2, b.top + b.height / 2] : [innerWidth / 2, innerHeight / 2];
    document.documentElement.classList.add('jp-lock'); dlg.showModal(); dlg.focus({ preventScroll: true }); build();
  }
  function close() {
    if (!dlg.open || closing) return; closing = true; dlg.classList.remove('on');
    setTimeout(() => { cancelAnimationFrame(raf); V.forEach(v => { v.film.pause(); v.film.removeAttribute('src'); v.film.load(); }); V = []; world.textContent = ''; dlg.close(); document.documentElement.classList.remove('jp-lock'); if (onEnd) onEnd(); }, still ? 0 : 320);
  }
  $('.sp-x').onclick = close;
  dlg.addEventListener('cancel', e => { e.preventDefault(); close(); });
  window.jspace = { open, close };
})();
