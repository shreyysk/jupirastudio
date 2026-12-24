/* A quiet night sky behind the page: small still stars that slowly get brighter and darker. Nothing flies. */
(function () {
  "use strict";
  const c = document.createElement('canvas'), g = c.getContext('2d'); c.className = 'night'; c.setAttribute('aria-hidden', 'true'); document.body.append(c);
  let W, H, D, stars = [], seed = 41; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  function size() {
    W = innerWidth; H = innerHeight; D = Math.min(2, devicePixelRatio || 1); c.width = W * D; c.height = H * D; seed = 41;
    stars = Array.from({ length: Math.round(Math.min(170, W * H / 8500)) }, () => { const z = rnd(); return { x: rnd() * W, y: rnd() * H, r: .45 + z * z * 1.05, a: .16 + .5 * z * rnd(), p: rnd() * 6.3, s: 2600 + rnd() * 4200 }; });
  }
  function draw(t) {
    g.setTransform(D, 0, 0, D, 0, 0); g.clearRect(0, 0, W, H); g.fillStyle = document.documentElement.dataset.theme === 'light' ? '#A8814D' : '#F1E6D2';
    for (const s of stars) { g.globalAlpha = s.a * (.72 + .28 * Math.sin(t / s.s + s.p)); g.beginPath(); g.arc(s.x, s.y, s.r, 0, 7); g.fill(); }
  }
  let last = 0; const loop = t => { if (t - last > 60) { last = t; draw(t); } requestAnimationFrame(loop); };
  size(); addEventListener('resize', size); requestAnimationFrame(loop);
})();
