/* The end of the page: Jupiter turns slowly, and the two moons can be picked up and placed on it.
   A click on a moon opens that founder's profile.
   A placed moon sticks to its spot and rides along. What leaves on one side comes back on the other. */
(function () {
  "use strict";
  const scene = document.querySelector('.jup'); if (!scene) return;
  const canvas = scene.querySelector('canvas'), g = canvas.getContext('2d');
  const moons = [...scene.querySelectorAll('.jmoon')].map((el, i) => ({ el, side: i ? 1 : -1, state: 'float' }));
  const SPEED = 16, TOP = 134, TAU = Math.PI * 2;         // px a second at the edge; where the planet starts
  const TOUCH = matchMedia('(pointer: coarse)').matches;   // phones and tablets: 30 times a second, a little less sharp
  let W, H, R, LOOP, dpr, tex, texTop, turn = 0, last = 0, clock = 0, visible = false, raf = 0;

  // colours and widths of the logo's stripes, from the edge down
  const BANDS = [[0, '#F3E2C2'], [22, '#D9A46A'], [42, '#B9744C'], [51, '#E7C08C'], [84, '#C77F52'], [112, '#A65A3B'], [127, '#E4B987'], [165, '#C9875A'], [190, '#9F5538'], [203, '#B86E48']];
  const SPOT = { d: 104, rx: 58, ry: 17 };
  let seed; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;

  // u = distance along the edge, d = depth below it
  const at = (u, d) => { const a = u / R; return [(R - d) * Math.sin(a), R - (R - d) * Math.cos(a)]; };

  function edge(i, u) {
    const d = BANDS[i][0]; if (!d) return -2;
    const k = TAU / LOOP, n = Math.max(2, Math.round(LOOP / 230)), m = Math.max(5, Math.round(LOOP / 74));
    let v = d + 2.6 * Math.sin(k * n * u + i * 1.9) + 1.3 * Math.sin(k * m * u + i * 4.1);
    const du = ((u - SPOT.u + LOOP * 1.5) % LOOP) - LOOP / 2, dd = d - SPOT.d;      // the stripes bend round the red spot
    v += Math.sign(dd || 1) * 15 * Math.exp(-(du * du) / 5200) * Math.exp(-(dd * dd) / 900);
    return v;
  }

  function paint() {      // one loop of the surface, already curved, drawn once
    const half = LOOP / 2 + 3, deep = H - TOP + 12;
    texTop = 4;
    const dip = R - (R) * Math.cos(half / R);
    tex = document.createElement('canvas');
    tex.width = Math.ceil(half * 2 * dpr); tex.height = Math.ceil((dip + deep + 8) * dpr);
    const c = tex.getContext('2d'); c.scale(dpr, dpr); c.translate(half, texTop);
    c.beginPath();
    for (let u = -half; u <= half; u += 6) c.lineTo(...at(u, 0));
    c.lineTo(...at(half, 0)); c.lineTo(...at(half, deep + 60)); c.lineTo(...at(-half, deep + 60)); c.closePath(); c.clip();
    BANDS.forEach(([, col], i) => {
      c.beginPath();
      for (let u = -half; u <= half + 4; u += 4) c.lineTo(...at(u, edge(i, u)));
      c.lineTo(...at(half + 4, deep + 60)); c.lineTo(...at(-half, deep + 60)); c.closePath();
      c.fillStyle = col; c.fill();
    });
    const oval = (u, d, rx, ry, col, o) => { for (const s of [-LOOP, 0, LOOP]) {
      if (Math.abs(u + s) > half + rx) continue;
      const [x, y] = at(u + s, d);
      c.save(); c.translate(x, y); c.rotate((u + s) / R); c.globalAlpha = o; c.fillStyle = col;
      c.beginPath(); c.ellipse(0, 0, rx, ry, 0, 0, TAU); c.fill(); c.restore();
    } };
    seed = 41;
    const away = (u, d) => { const du = ((u - SPOT.u + LOOP * 1.5) % LOOP) - LOOP / 2; return Math.abs(du) > 100 || Math.abs(d - SPOT.d) > 40; };
    for (let i = 0; i < LOOP / 9; i++) {         // long wisps, so the turning can be seen
      const u = (rnd() - .5) * LOOP, d = 6 + rnd() * (deep - 6), len = 16 + rnd() * 62;
      if (away(u, d)) oval(u, d, len, .7 + rnd() * 1.5, rnd() > .5 ? '#FFF1D8' : '#8A4A30', .13 + rnd() * .2);
    }
    for (let i = 0; i < LOOP / 95; i++) {        // small pale storms
      const u = (rnd() - .5) * LOOP, d = [66, 146, 178, 118][i % 4] + rnd() * 8, r = 5 + rnd() * 7;
      if (away(u, d)) { oval(u, d, r * 1.5, r * .55, '#8A4A30', .4); oval(u, d, r * 1.25, r * .4, '#F6E6CB', .85); }
    }
    oval(SPOT.u, SPOT.d, SPOT.rx, SPOT.ry, '#F2D3A8', .95);
    oval(SPOT.u, SPOT.d, SPOT.rx * .8, SPOT.ry * .73, '#A2442C', 1);
    oval(SPOT.u - 5, SPOT.d - 2, SPOT.rx * .52, SPOT.ry * .42, '#B9523A', 1);
    oval(SPOT.u - 9, SPOT.d - 3, SPOT.rx * .27, SPOT.ry * .19, '#CE6B4B', 1);
  }

  function size() {
    const w = scene.clientWidth, h = scene.clientHeight, p = Math.min(TOUCH ? 1.25 : 2, window.devicePixelRatio || 1);
    if (!w || (w === W && h === H && p === dpr)) return;
    const old = LOOP;
    W = w; H = h; dpr = p;
    R = Math.max(900, W * 1.7); LOOP = W + 220;
    SPOT.u = Math.min(150, W * .2);
    if (old) { turn *= LOOP / old; moons.forEach(m => { if (m.u != null) m.u *= LOOP / old; }); }
    canvas.width = W * dpr; canvas.height = H * dpr;
    paint(); draw();
  }

  const wrap = u => ((u + LOOP / 2) % LOOP + LOOP) % LOOP - LOOP / 2;
  const top = x => TOP + R - Math.sqrt(Math.max(0, R * R - (x - W / 2) ** 2));
  function toSurface(x, y) {      // screen point -> place on the planet
    const dx = x - W / 2, dy = TOP + R - y;
    return { u: wrap(Math.atan2(dx, dy) * R - turn), d: R - Math.hypot(dx, dy) };
  }
  function toScreen(m) { const a = wrap(m.u + turn), [x, y] = at(a, m.d); return { x: x + W / 2, y: y + TOP, a: a / R }; }
  function home(m) { const x = W / 2 + m.side * 95; return { x, y: top(x) - 26 + 2.5 * Math.sin(clock * 1.1 + m.side), a: 0 }; }

  function draw() {
    const bg = getComputedStyle(document.documentElement).backgroundColor.match(/[\d.]+/g).slice(0, 3).join();
    const tone = o => `rgba(${bg},${o})`;
    g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
    const t = wrap(turn);
    for (const s of [-LOOP, 0, LOOP]) {
      if (Math.abs(t + s) > LOOP) continue;
      g.save(); g.translate(W / 2, TOP + R); g.rotate((t + s) / R);
      g.drawImage(tex, -tex.width / dpr / 2, -R - texTop, tex.width / dpr, tex.height / dpr); g.restore();
    }
    // light stays still while the surface moves under it
    g.globalCompositeOperation = 'source-atop';
    const most = W < 700 ? .4 : .62;      // the edges get darker, but the whole curve stays in sight
    let f = g.createLinearGradient(0, 0, W, 0);
    for (let i = 0; i <= 16; i++) f.addColorStop(i / 16, tone((.08 + (most - .08) * Math.abs(i / 16 - .47) ** 2.2 / .53 ** 2.2).toFixed(3)));
    g.fillStyle = f; g.fillRect(0, 0, W, H);
    f = g.createLinearGradient(0, TOP, 0, H);
    f.addColorStop(.35, tone(0)); f.addColorStop(1, tone(.5));
    g.fillStyle = f; g.fillRect(0, 0, W, H);
    g.globalCompositeOperation = 'source-over';

    for (const m of moons) {
      const p = m.state === 'drag' ? { x: m.x, y: m.y, a: 0 } : m.state === 'float' ? home(m) : toScreen(m);
      if (m.state === 'fall') { const e = Math.min(1, (clock - m.t0) / .55); m.d = m.from + (m.to - m.from) * e * e; if (e === 1) m.state = 'stuck'; }
      if (m.state !== 'drag') { m.x = p.x; m.y = p.y; }
      const under = p.y - top(p.x), on = under > -8;
      if (on) {                                          // a soft shadow where the moon touches the planet
        const lift = m.state === 'drag' ? 9 : 4;
        g.fillStyle = 'rgba(40,18,8,.38)'; g.beginPath(); g.ellipse(p.x + lift, p.y + 6 + lift, 15, 9, p.a, 0, TAU); g.fill();
      }
      m.el.classList.toggle('on', on);
      m.el.style.transform = `translate(${p.x}px,${p.y}px)`;
      m.el.style.setProperty('--turn', p.a + 'rad');
    }
  }

  function tick(now) {
    raf = visible ? requestAnimationFrame(tick) : 0;
    if (TOUCH && now - last < 30 && !moons.some(m => m.state === 'drag')) return;
    const dt = Math.min(.05, (now - last) / 1000 || 0); last = now; clock += dt;
    turn = wrap(turn + SPEED * dt);
    draw();
  }
  function place(m, x, y) {
    const p = toSurface(x, y);
    m.u = p.u;
    if (p.d < 0) { m.from = p.d; m.to = 2; m.d = p.d; m.t0 = clock; m.state = 'fall'; }     // let go in the sky: it comes down
    else { m.d = p.d; m.state = 'stuck'; }
  }
  const limit = (x, y) => [Math.min(W - 18, Math.max(18, x)), Math.min(H - 20, Math.max(40, y))];

  moons.forEach(m => {
    const grab = m.el; let ox, oy, downX, downY, moved = false;
    grab.addEventListener('pointerdown', e => {
      if (e.button) return;
      grab.setPointerCapture(e.pointerId);
      const r = scene.getBoundingClientRect();
      ox = m.x - (e.clientX - r.left); oy = m.y - (e.clientY - r.top); m.was = m.state; m.state = 'drag'; moved = false; downX = e.clientX; downY = e.clientY; grab.classList.add('held');
    });
    grab.addEventListener('pointermove', e => {
      if (m.state !== 'drag') return;
      if (Math.hypot(e.clientX - downX, e.clientY - downY) > 6) moved = true;
      if (!moved) return;
      const r = scene.getBoundingClientRect();
      [m.x, m.y] = limit(e.clientX - r.left + ox, e.clientY - r.top + oy);
    });
    const drop = () => { if (m.state !== 'drag') return; grab.classList.remove('held'); if (moved) place(m, m.x, m.y); else m.state = m.was; };
    grab.addEventListener('pointerup', drop); grab.addEventListener('pointercancel', drop);
    grab.addEventListener('dragstart', e => e.preventDefault());
    grab.addEventListener('click', e => { if (moved) e.preventDefault(); moved = false; });   // a drag places the moon, a click opens the profile
    grab.addEventListener('keydown', e => {
      const k = { ArrowLeft: [-14, 0], ArrowRight: [14, 0], ArrowUp: [0, -14], ArrowDown: [0, 14] }[e.key];
      if (!k) return;
      e.preventDefault(); const [x, y] = limit(m.x + k[0], m.y + k[1]); place(m, x, Math.max(y, top(x) + 2));
    });
  });

  scene.classList.add('live');
  new ResizeObserver(size).observe(scene); size();
  new IntersectionObserver(([e]) => {
    visible = e.isIntersecting;
    if (visible && !raf) { last = performance.now(); raf = requestAnimationFrame(tick); }
  }).observe(scene);
})();
