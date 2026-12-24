/* How we work: a little planet waits over every step. Point at a step (or tap it) and its planet grows, and you and the
   moon from the studio act out what happens there. A step's icon in the admin chooses its little scene (data-icon).
   Every drawing is a function of time, in a 320 x 250 space. */
(function () {
  "use strict";
  const tl = document.getElementById('timeline'); if (!tl) return;
  const steps = [...tl.querySelectorAll('.step')], scene = steps.map(el => Math.max(0, ['idea', 'board', 'draft', 'fix', 'final'].indexOf(el.dataset.icon))), W = 320, H = 250, TAU = Math.PI * 2, S = Math.sin, C = Math.cos;
  const clamp = v => v < 0 ? 0 : v > 1 ? 1 : v, mix = (a, b, k) => a + (b - a) * k, ease = k => k * k * (3 - 2 * k), seg = (t, a, b) => ease(clamp((t - a) / (b - a)));
  const pop = (t, a, d = 420) => { const k = clamp((t - a) / d) - 1; return k <= -1 ? 0 : 1 + 2.4 * k * k * k + 1.4 * k * k; };
  const day = () => document.documentElement.dataset.theme === 'light';
  let g, T = 0;                                                       // the canvas that is being drawn, and the time of the page

  /* ---------- lines ---------- */
  const noise = n => { const v = S(n * 127.1) * 43758.5453; return (v - Math.floor(v)) * 2 - 1; };
  const ring = (x, y, r, ry = r, n = 18, from = -1.4) => Array.from({ length: n }, (_, i) => [x + r * C(from + i / n * TAU), y + ry * S(from + i / n * TAU)]);
  const box = (x, y, w, h) => { const p = []; for (const [a, b, c, d] of [[x, y, x + w, y], [x + w, y, x + w, y + h], [x + w, y + h, x, y + h], [x, y + h, x, y]]) for (let i = 0; i < 4; i++) p.push([mix(a, c, i / 4), mix(b, d, i / 4)]); return p; };
  // draws the first part k of a line; returns where the pen is
  function line(p, k, o = {}) {
    if (k <= 0) return null; const b = o.boil || 0, f = Math.floor(T / 150) % 3, q = p.map(([x, y], i) => b ? [x + noise(i * 3 + f * 17 + x) * b, y + noise(i * 5 + f * 11 + y) * b] : [x, y]); if (o.close) q.push(q[0]);
    let len = 0; const d = q.map((v, i) => i ? (len += Math.hypot(v[0] - q[i - 1][0], v[1] - q[i - 1][1])) : 0), end = len * Math.min(1, k); let tip = q[0];
    g.beginPath(); g.moveTo(...q[0]);
    for (let i = 1; i < q.length; i++) { if (d[i] <= end + .01) { tip = q[i]; g.lineTo(...tip); } else { const u = (end - d[i - 1]) / (d[i] - d[i - 1]); tip = [mix(q[i - 1][0], q[i][0], u), mix(q[i - 1][1], q[i][1], u)]; g.lineTo(...tip); break; } }
    if (o.close && k >= 1) g.closePath(); if (o.fill && k >= 1) { g.fillStyle = o.fill; g.fill(); }
    if (o.col) { g.strokeStyle = o.col; g.lineWidth = o.w || 2; g.lineCap = g.lineJoin = 'round'; g.stroke(); } return tip;
  }
  const disc = (x, y, r, c) => { g.fillStyle = c; g.beginPath(); g.arc(x, y, Math.max(0, r), 0, TAU); g.fill(); };
  const slab = (x, y, w, h, r, c) => { g.fillStyle = c; g.beginPath(); g.roundRect(x, y, w, h, r); g.fill(); };
  const at = (x, y, s, r, f) => { if (s <= .001) return; g.save(); g.translate(x, y); g.rotate(r || 0); g.scale(s, s); f(); g.restore(); };
  const say = (s, x, y, c, z = 13, al = 'center', w = 700) => { g.fillStyle = c; g.font = `${w} ${z}px "DM Sans",sans-serif`; g.textAlign = al; g.textBaseline = 'middle'; g.fillText(s, x, y); };
  const tick = (x, y, z, k, c, w = 3) => line([[x - z, y], [x - z * .3, y + z * .7], [x + z, y - z * .8]], k, { col: c, w });
  const STAR5 = (x, y, r, turn = 0, inn = .45) => Array.from({ length: 10 }, (_, i) => { const a = turn - Math.PI / 2 + i * Math.PI / 5, q = i % 2 ? r * inn : r; return [x + q * C(a), y + q * S(a)]; });
  const heart = (x, y, z) => Array.from({ length: 20 }, (_, i) => { const a = i / 20 * TAU; return [x + z * .062 * 16 * S(a) ** 3, y - z * .062 * (13 * C(a) - 5 * C(2 * a) - 2 * C(3 * a) - C(4 * a))]; });

  /* ---------- the little film that grows in every step: a rocket visits a sleepy moon ---------- */
  const LOOK = {
    grey: { sky: '#5A5650', moon: '#A9A399', dark: '#8D877D', ship: '#CFC9BE', fin: '#8D877D', fire: '#B9B3A8', star: '#A9A399' },
    colour: { sky: '#2C3B63', moon: '#F4D58D', dark: '#DDB766', ship: '#FBF4E6', fin: '#D9694A', fire: '#F5A94E', star: '#FFF1CC' }
  };
  function rocket(x, y, s, r, L, t) { at(x, y, s, r, () => { const f = 9 + 3 * S(t / 45); line([[-4, 10], [0, 10 + f], [4, 10]], 1, { fill: L.fire, close: 1 }); line([[-5, 3], [-11, 12], [-4, 10]], 1, { fill: L.fin, close: 1 }); line([[5, 3], [11, 12], [4, 10]], 1, { fill: L.fin, close: 1 }); g.fillStyle = L.ship; g.beginPath(); g.moveTo(0, -15); g.bezierCurveTo(9, -6, 8, 5, 5, 11); g.lineTo(-5, 11); g.bezierCurveTo(-8, 5, -9, -6, 0, -15); g.fill(); disc(0, -2, 3, L.fin); }); }
  function film(x, y, w, h, L, t, big = 1, r = 6, many = 0) {
    g.save(); g.beginPath(); g.roundRect(x, y, w, h, r); g.clip(); g.translate(x, y); const u = h / 80; g.fillStyle = L.sky; g.fillRect(0, 0, w, h);
    if (many) { g.globalAlpha = .5; disc(w * .12, h * 1.32, h * .5, L.dark); g.globalAlpha = 1; for (let i = 0; i < 9; i++) line(STAR5((.06 + i * .737 % .56) * w, (.1 + i * .43 % .6) * h, 4.2 * u * many * (.85 + .25 * S(t / 260 + i * 2)), i), 1, { fill: L.star, close: 1 }); }
    for (let i = 0; i < 12; i++) disc((i * .381 % 1) * w, (i * .617 % 1) * h, (.7 + .5 * S(t / 500 + i)) * u, L.star);
    const mx = w * .74, my = h * .46, R = 14 * u * big; disc(mx, my, R, L.moon); disc(mx - R * .5, my - R * .45, R * .17, L.dark); disc(mx + R * .52, my + R * .42, R * .22, L.dark);
    for (const e of [-.3, .3]) { g.strokeStyle = '#3A3226'; g.lineWidth = 1.5 * u; g.lineCap = 'round'; g.beginPath(); g.arc(mx + e * R, my - R * .05, R * .15, .2, Math.PI - .2); g.stroke(); } g.beginPath(); g.arc(mx, my + R * .3, R * .12, 0, TAU); g.stroke();
    const k = (t / 2600) % 1, a = k * k * (3 - 2 * k), px = q => mix(w * .06, mx - R - 13 * u, q), py = q => mix(h * .95, my + 4 * u, q) - S(q * Math.PI) * h * .3; rocket(px(a), py(a), u * .95, Math.atan2(px(a + .02) - px(a), -(py(a + .02) - py(a))), L, t);
    g.restore();
  }

  /* ---------- the two friends: you, and the moon from the studio ---------- */
  const INK = '#2B251D';
  // hands: [left x, y, right x, y] from the middle of the body
  function you(x, y, s, r, h, o = {}) { at(x, y, s, r, () => {
    line([[-5, -12], [-6, 0]], 1, { col: '#4B5A70', w: 5 }); line([[5, -12], [6, 0]], 1, { col: '#4B5A70', w: 5 }); slab(-10, -30, 20, 21, 8, '#7E9270');
    line([[-8, -26], [h[0], h[1] - 22]], 1, { col: '#7E9270', w: 5 }); line([[8, -26], [h[2], h[3] - 22]], 1, { col: '#7E9270', w: 5 }); disc(h[0], h[1] - 22, 3, '#EBC29B'); disc(h[2], h[3] - 22, 3, '#EBC29B');
    disc(0, -40, 11, '#EBC29B'); g.fillStyle = '#5A3A28'; g.beginPath(); g.arc(0, -42, 11.6, Math.PI * .98, TAU * 1.01); g.quadraticCurveTo(2, -46, -11, -42); g.fill(); face(0, -38, 1, o); }); }
  function moon(x, y, s, r, h, o = {}) { at(x, y, s, r, () => {
    line([[-6, -8], [-7, 0]], 1, { col: '#C9A66E', w: 4.5 }); line([[6, -8], [7, 0]], 1, { col: '#C9A66E', w: 4.5 }); line([[-17, -22], [h[0], h[1] - 22]], 1, { col: '#D9BA85', w: 4.5 }); line([[17, -22], [h[2], h[3] - 22]], 1, { col: '#D9BA85', w: 4.5 });
    if (day()) disc(0, -25, 21.2, '#C9A66E'); disc(0, -25, 20, '#F0DDB4'); disc(-11, -36, 3.4, '#D9BE8B'); disc(12, -14, 4, '#D9BE8B'); disc(8, -39, 2, '#D9BE8B'); disc(h[0], h[1] - 22, 3.2, '#F0DDB4'); disc(h[2], h[3] - 22, 3.2, '#F0DDB4'); face(0, -26, 1.35, o); }); }
  function face(x, y, s, o) { at(x, y, s, 0, () => { const b = (T + (o.p || 0)) % 3100 < 120 ? .15 : 1, lx = o.look || 0; for (const e of [-4, 4]) { g.fillStyle = INK; g.beginPath(); g.ellipse(e + lx, -1 + (o.up || 0), 1.5, 2 * b, 0, 0, TAU); g.fill(); } g.fillStyle = 'rgba(214,112,80,.35)'; for (const e of [-7, 7]) { g.beginPath(); g.arc(e, 2.6, 1.9, 0, TAU); g.fill(); }
    if (o.wow) disc(lx, 4.2, 2, INK); else { g.strokeStyle = INK; g.lineWidth = 1.4; g.lineCap = 'round'; g.beginPath(); g.arc(lx, 1.6, 3, .3, Math.PI - .3); g.stroke(); } }); }

  /* ---------- small things they use ---------- */
  function bulb(x, y, s, on) { at(x, y, s, 0, () => { if (on > 0) { const q = g.createRadialGradient(0, 0, 2, 0, 0, 30); q.addColorStop(0, `rgba(255,205,110,${.55 * on})`); q.addColorStop(1, 'rgba(255,205,110,0)'); g.fillStyle = q; g.fillRect(-30, -30, 60, 60); } disc(0, 0, 11, on > .5 ? '#FFD983' : '#CDBE9F'); slab(-5, 8, 10, 8, 2.5, '#8D7C62'); line([[-4, 1], [-1.5, -3], [1.5, 1], [4, -3]], 1, { col: '#9A6B2E', w: 1.4 }); }); }
  const page = (x, y, s, r) => at(x, y, s, r, () => { slab(-10, -13, 20, 26, 2.5, '#FBF4E6'); for (let i = 0; i < 4; i++) line([[-6, -7 + i * 5], [i == 3 ? 1 : 6, -7 + i * 5]], 1, { col: '#B39A72', w: 1.6 }); });
  const photo = (x, y, s, r) => at(x, y, s, r, () => { slab(-13, -11, 26, 22, 2.5, '#FBF4E6'); slab(-10, -8, 20, 14, 1, '#7FA0B8'); line([[-10, 6], [-3, -2], [1, 2], [5, -3], [10, 6]], 1, { fill: '#6F8560', close: 1 }); disc(5, -5, 2, '#FFD983'); });
  const coin = (x, y, s) => at(x, y, s, 0, () => { disc(0, 0, 10, '#C98F3D'); disc(0, 0, 7.6, '#F0BE62'); say('₹', 0, .8, '#7F5317', 11); });
  function bubble(x, y, s, text, w) { at(x, y, s, 0, () => { slab(-w / 2, -12, w, 24, 12, '#FBF4E6'); line([[8, 10], [20, 20], [20, 8]], 1, { fill: '#FBF4E6', close: 1 }); say(text, 0, .5, '#2B251D', 12); }); }
  function panel(n, x, y, w, h, k, ink, boil = 0) {               // one storyboard picture, k: how much of it is drawn
    const o = { col: ink, w: 1.7, boil }, c = x + w / 2, m = y + h / 2; let tip = line(box(x, y, w, h), clamp(k * 2.4), { ...o, close: 1 }) || null; const q = clamp((k - .4) / .6), ship = (a, b, r) => { const pts = [[0, -11], [5, -3], [5, 6], [9, 10], [-9, 10], [-5, 6], [-5, -3]].map(([u, v]) => [a + u * C(r) - v * S(r), b + u * S(r) + v * C(r)]); return line(pts, q, { ...o, close: 1 }); };
    if (q <= 0) return tip;
    if (n === 0) { tip = ship(c, m, 0); line([[x + 5, y + h - 5], [x + w - 5, y + h - 5]], q, o); }
    if (n === 1) { tip = ship(c + 6, m - 3, .8); line([[x + 7, y + h - 6], [c - 5, m + 6]], q, o); }
    if (n === 2) { tip = line(ring(c, m, h * .3), q, { ...o, close: 1 }); line([[c - 6, m - 1], [c - 4, m + 1], [c - 2, m - 1]], q, o); line([[c + 2, m - 1], [c + 4, m + 1], [c + 6, m - 1]], q, o); }
    if (n === 3) { tip = line(ring(c + 9, m + 3, h * .24), q, { ...o, close: 1 }); ship(c - 10, m + 3, .5); line(heart(c - 1, m - 9, 5), q, { ...o, close: 1, fill: q >= 1 ? '#D9694A' : 0, col: '#D9694A' }); }
    return tip;
  }

  /* ---------- a little planet over every step ---------- */
  const WORLD = [['#D3A871', '#B98850', '#E6C593'], ['#8FA081', '#74866A', '#ACBA9C'], ['#C0785A', '#A05D42', '#D8967A'], ['#8E9DB3', '#71819A', '#AEBACB'], ['#E0B762', '#C2933C', '#F1D28C']];
  function world(x, y, r, i, turn) {
    const [a, b, c] = WORLD[i]; g.save(); g.beginPath(); g.arc(x, y, r, 0, TAU); g.clip(); g.fillStyle = a; g.fillRect(x - r, y - r, 2 * r, 2 * r); g.translate(x, y); g.save(); g.rotate(turn);
    for (const [u, v, z] of [[-.5, -.45, .2], [.45, -.62, .13], [.62, .1, .22], [-.15, .1, .13], [-.62, .35, .16], [.1, .6, .24]]) { disc(u * r, v * r, z * r, b); g.globalAlpha = .55; disc(u * r + z * r * .16, v * r + z * r * .2, z * r * .78, a); g.globalAlpha = 1; } g.restore();
    const q = g.createRadialGradient(-r * .45, -r * .5, r * .15, -r * .1, -r * .1, r * 1.25); q.addColorStop(0, c + 'aa'); q.addColorStop(.42, c + '00'); q.addColorStop(.43, 'rgba(20,14,8,0)'); q.addColorStop(1, 'rgba(20,14,8,.62)'); g.fillStyle = q; g.fillRect(-r, -r, 2 * r, 2 * r); g.restore();
  }
  function planet(i, t, a) {
    const now = mix(21, 60, a), cx = 160, r = 60, cy = H - 6 - r; world(cx, H - 6 - now, now, i, T / 9000 + i); if (i === 1 || i === 4) { /* two of them have a ring when they rest */ g.globalAlpha = 1 - clamp(a * 3); g.strokeStyle = WORLD[i][2]; g.lineWidth = 2.4; g.beginPath(); g.ellipse(cx, H - 6 - now, 34, 8, -.3, -.55, Math.PI + .55); g.stroke(); g.globalAlpha = 1; }
    if (a < .08) return; g.translate(cx, H - 6 - now); g.scale(now / 60, now / 60); g.translate(-cx, -cy);             // the whole scene grows and shrinks with its planet
    const P = [6400, 6400, 7200, 9400, 7400][i], u = t < 400 ? 0 : (t - 400) % P, up = pop(t, 200), out = seg(u, P - 350, P), z = up * (1 - out), hop = (k, p) => Math.abs(S(T / 210 + (p || 0))) * k, stand = (f, ang, h, s, o, j = 0) => { const sway = S(T / 620 + ang * 3) * .03;
      at(cx + (r - 1) * S(ang), cy - (r - 1) * C(ang), a * up, ang, () => { g.fillStyle = `rgba(20,14,8,${.34 - j * .025})`; g.beginPath(); g.ellipse(0, 1, 13 - j * .5, 3, 0, 0, TAU); g.fill(); });
      f(cx + (r - 1 + j) * S(ang), cy - (r - 1 + j) * C(ang), s * clamp(a) * up, ang * .55 + sway, h, o); };
    const wave = S(T / 160) * 3;
    if (i === 0) {                                                 // your story, pictures and budget fly to the studio
      const got = [1900, 2900, 3900], thrown = got.some(v => u > v - 620 && u < v - 250), take = got.some(v => u > v - 200 && u < v + 200);
      stand(you, -.72, [-13, 4, thrown ? 19 : 14, thrown ? -14 : 3], 1.12, { look: 1 }); stand(moon, .74, [take ? -27 : -24, take ? -12 : -2, 25, u > 4200 ? -14 + wave : 5], 1.12, { look: -1, wow: take, p: 900 }, u > 4200 && u < 6000 ? hop(5) : 0);
      const lit = seg(u, 350, 700); bulb(cx - 62, 62 + S(T / 500) * 2, pop(u, 250) * (1 - out), lit);
      [page, photo, coin].forEach((f, n) => { const k = clamp((u - got[n] + 700) / 700), e = ease(k), end = u > got[n] ? .8 : 1; if (k <= 0) return; const x = k < 1 ? mix(cx - 20, cx + 28, e) : cx + 34 + n * 22, y = k < 1 ? 92 - S(e * Math.PI) * 58 : 58 - [0, 10, 0][n] + S(T / 420 + n) * 2; const s = u > got[n] ? seg(u, got[n], got[n] + 300) : 0; f(mix(mix(cx - 20, cx + 28, e), cx + 36 + (n - 0) * 30, s), mix(92 - S(e * Math.PI) * 58, 50 - [0, 8, 0][n] + S(T / 420 + n) * 2, s), end * (1 - out) + .1 * (1 - out), S(T / 600 + n) * .1); });
    }
    if (i === 1) {                                                 // the moon draws four pictures, you say yes
      const n = Math.min(3, Math.floor((u - 300) / 850)), busy = u > 300 && u < 3700, ok = seg(u, 4300, 4700); for (let j = 0; j < 4; j++) { const x = 58 + j * 52, y = 34 + [9, 0, 0, 9][j], k = clamp((u - 300 - j * 850) / 800); if (k > 0) { g.globalAlpha = 1 - out; at(x + 24, y + 19, pop(u, 280 + j * 850, 300), [-.1, -.03, .03, .1][j], () => { slab(-25, -20, 50, 40, 3, '#FBF4E6'); g.translate(-24, -19); panel(j, 3, 3, 42, 32, k, '#4A3F31'); }); g.globalAlpha = 1; } }
      const hx = busy ? S(T / 70) * 3 : 0; stand(moon, -.62, [-25, 4, 26 + hx, busy ? -22 : 0], 1.12, { look: busy ? 1 : 2, up: busy ? -2 : 0 }); if (busy) at(cx + (r + 47) * S(-.3) + hx, cy - (r + 47) * C(-.3), 1, .7, () => { slab(-2, -13, 4, 18, 1, '#E8A64C'); line([[-2, 5], [2, 5], [0, 10]], 1, { fill: '#2B251D', close: 1 }); });
      stand(you, .72, [-13, 4, 15, ok ? -20 + wave * ok : 4], 1.12, { look: -1, up: ok ? 0 : -1, p: 700 }, ok && !out ? hop(4) : 0); at(cx + 88, 118, pop(u, 4300) * (1 - out), 0, () => { disc(0, 0, 14, '#7E9270'); tick(0, 0, 6, seg(u, 4450, 4800), '#FFFAF1'); });
    }
    if (i >= 2) {
      // the steps 3 to 5 share one screen: the drawings become a grey draft, the draft gets better, then it gets its colours
      const sy = 53 + S(T / 700) * 1.5, k = pop(t, 300) * .95, grey = LOOK.grey, small = .8, ready = i === 2 ? seg(u, 2100, 2500) : 1;
      const big = i === 2 ? small : i === 3 ? mix(small, 1.45, seg(u, 2300, 2900)) : 1.45, many = i === 3 ? pop(u, 5700, 500) : i === 4 ? 1 : 0, colour = i === 4 ? seg(u, 700, 2100) : 0, k0 = i === 3 ? 1 - out : 1;
      at(cx, sy, k, 0, () => {
        if (day()) slab(-62.5, -44.5, 125, 89, 10, '#C9A66E'); slab(-61, -43, 122, 86, 9, '#FBF4E6'); slab(-56, -38, 112, 70, 5, '#EADFCB');
        g.globalAlpha = ready * k0 + (i === 3 ? 1 - k0 : 0); if (ready > 0) film(-56, -38, 112, 70, grey, T, i === 3 && out ? mix(big, small, out) : big, 5, many * k0); g.globalAlpha = 1;
        if (colour) { g.save(); g.beginPath(); g.rect(-56, -38, 112 * colour, 70); g.clip(); film(-56, -38, 112, 70, LOOK.colour, T, big, 5, many); g.restore(); if (colour < 1) { g.fillStyle = '#FFF1CC'; g.globalAlpha = .8; g.fillRect(-57 + 112 * colour, -38, 2.5, 70); g.globalAlpha = 1; } }
        if (i === 2 && ready < 1) { slab(-24, 14, 48, 5, 2.5, '#D3C5AC'); slab(-24, 14, 48 * seg(u, 500, 2050), 5, 2.5, '#D9694A'); g.globalAlpha = 1 - ready; say('making it', 0, -22, '#6B5F4D', 11); g.globalAlpha = 1; }
        slab(-50, 35.5, 100, 3, 1.5, '#D9CDB8'); if (ready) slab(-50, 35.5, 100 * ((T / 2600) % 1), 3, 1.5, colour > .5 ? '#D9694A' : '#8D877D'); if (i === 2 && ready) at(-32, -27, pop(u, 2350), 0, () => { slab(-20, -7, 40, 14, 3, '#FBF4E6'); say('DRAFT', 0, .4, '#4A3F31', 9.5); }); });
      if (i === 2) {                                               // four drawings go in, the first film comes out
        const work = u > 300 && u < 2100, love = pop(u, 4300, 350) * (1 - seg(u, 6500, 6800));
        for (let j = 0; j < 4; j++) { const q = clamp((u - 250 - j * 420) / 620), e = ease(q); if (q > 0 && q < 1) at(mix(cx - 72, cx - 6, e), mix(96, sy, e) - S(e * Math.PI) * 26, mix(.6, .3, e), (1 - e) * -.5, () => { slab(-25, -20, 50, 40, 3, '#FBF4E6'); g.translate(-24, -19); panel(j, 3, 3, 42, 32, 1, '#4A3F31'); }); }
        stand(moon, -.86, work ? [-26, -4 + S(T / 70) * 4, 25, -14 + S(T / 70 + 2) * 5] : [-26, -2, 24, -8 + wave], 1, { look: 1, up: -1.5 }); stand(you, .88, [-13, 4, 14, love ? -8 : 4], 1, { look: -1, up: -1.5, wow: u > 2300 && u < 3300, p: 500 }, u > 2350 && u < 2900 ? hop(4) : 0);
        [0, 1, 2].forEach(j => disc(cx + 78 + j * 13, 112 - j * 13, (2.5 + j * 1.6) * pop(u, 3600 + j * 230, 300) * (1 - seg(u, 6500, 6800)), '#FBF4E6')); at(cx + 124, 66, love, 0, () => { disc(0, 0, 16, '#FBF4E6'); line(heart(0, 1, 9 + S(T / 160) * .8), 1, { fill: '#D9694A', close: 1 }); });
      }
      if (i === 3) {                                               // two rounds: you ask, the moon paints, both are happy
        const R1 = u < 4000, w = R1 ? u : u - 3500, ask = w > 400 && w < 1900, fix = w > 1700 && w < 2900, glad = w > 3000 && w < (R1 ? 3700 : 5000);
        stand(you, -.88, [-13, 4, 14, ask ? -20 + S(T / 110) * 3 : 4], 1, { look: 1, up: -1.5, wow: w > 500 && w < 1300 }, glad ? hop(5) : 0); stand(moon, .88, [fix ? -27 + S(T / 60) * 2 : -24, fix ? -26 + S(T / 60) * 3 : 4, 25, glad ? -16 + wave : 4], 1, { look: -1, up: fix ? -2 : 0, p: 800 }, glad ? hop(4, 1) : 0);
        if (fix) at(cx + 24 + S(T / 60) * 3, 98, 1, .5, () => { slab(-2, -2, 4, 18, 1.5, '#A05D42'); slab(-3.5, -6, 7, 5, 1, '#B9B3A8'); line([[-3.5, -6], [3.5, -6], [0, -14]], 1, { fill: '#D9694A', close: 1 }); });
        for (const [a0, text, wd] of [[400, 'Bigger moon!', 92], [3900, 'More stars!', 84]]) bubble(52, 74, pop(u, a0) * (1 - seg(u, a0 + 1500, a0 + 1700)), text, wd);
        [3000, 6500].forEach((a0, n) => at(cx + 76, 40 + n * 27, pop(u, a0) * (1 - out), 0, () => { disc(0, 0, 11, '#7E9270'); tick(0, 0, 5, seg(u, a0 + 120, a0 + 420), '#FFFAF1', 2.6); }));
      }
      if (i === 4) {                                               // the colours come, and the film is yours
        const party = seg(u, 2100, 2500) * (1 - out), h = party ? 1 : 0; stand(moon, -.88, party ? [-24, -16 + wave, 24, -14 - wave] : [-24, 4, 25, -14 + S(T / 80) * 3], 1, { look: 1, up: h ? 0 : -1.5 }, h * hop(5)); stand(you, .88, party ? [-15, -20 + wave, 15, -20 - wave] : [-13, 4, 14, 4], 1, { look: -1, up: h ? 0 : -1.5, wow: colour > .1 && !party, p: 600 }, h * hop(8, 1));
        for (let j = 0; j < 16; j++) { const q = (T / 2300 + j * .381) % 1, x = cx + (j % 2 ? 1 : -1) * (70 + (j * .53 % 1) * 54), y = mix(14, 132, q); g.globalAlpha = S(q * Math.PI) * party; line(STAR5(x + S(q * 6 + j) * 6, y, 5, q * 4 + j), 1, { fill: ['#F5A94E', '#D9694A', day() ? '#C9A66E' : '#FBF4E6', '#8FA081'][j % 4], close: 1 }); g.globalAlpha = 1; }
        at(cx, sy - 3, pop(u, 2700, 400) * (1 - seg(u, 3700, 4000)), 0, () => { disc(0, 0, 15, 'rgba(251,244,230,.95)'); line([[-4, -7], [-4, 7], [8, 0]], 1, { fill: '#D9694A', close: 1 }); });
      }
    }
  }

  /* ---------- the page part ---------- */
  let on = -1;
  tl.classList.add('drawn');
  const views = steps.map((el, i) => { const c = document.createElement('canvas'); c.className = 'sd'; c.setAttribute('aria-hidden', 'true'); el.append(c); el.tabIndex = 0; return { c, g: c.getContext('2d'), t0: 0, v: 0 }; });
  function go(i) {
    if (i === on) return; on = i; if (i >= 0) views[i].t0 = performance.now(); tl.style.setProperty('--p', i > 0 ? i / (steps.length - 1) : 0);
    steps.forEach((el, j) => { el.classList.toggle('lit', i >= 0 && j <= i); el.classList.toggle('on', j === i); }); }
  const narrow = matchMedia('(max-width:900px)');
  steps.forEach((el, i) => {
    el.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse') go(i); }); el.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse') go(-1); });
    el.addEventListener('pointerup', e => { if (e.pointerType !== 'mouse') go(on === i && narrow.matches ? -1 : i); }); el.addEventListener('focus', () => { if (el.matches(':focus-visible')) go(i); }); el.addEventListener('blur', () => { if (on === i) go(-1); }); });
  let before = 0;
  function frame(now) {
    const dt = Math.min(50, now - before); before = now; const box = tl.getBoundingClientRect(); if (box.bottom < -50 || box.top > innerHeight + 320) return; T = now;
    views.forEach((v, i) => {
      const to = i === on ? 1 : 0; v.v = clamp(v.v + (to - v.v > 0 ? 1 : to < v.v ? -1 : 0) * dt / 420); const k = v.v, a = 1 - (1 - k) ** 3, w = v.c.clientWidth, h = v.c.clientHeight; if (h < 4) return;
      const D = Math.min(2, devicePixelRatio || 1), X = Math.round(w * D), Y = Math.round(h * D); if (v.c.width !== X || v.c.height !== Y) { v.c.width = X; v.c.height = Y; } g = v.g; const z = Math.min(X / W, Y / H); g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, X, Y); g.setTransform(z, 0, 0, z, (X - W * z) / 2, Y - H * z);
      planet(scene[i], now - v.t0, a); });
  }
  const loop = now => { frame(now); requestAnimationFrame(loop); }; requestAnimationFrame(loop);
  if (narrow.matches) go(0);
})();
