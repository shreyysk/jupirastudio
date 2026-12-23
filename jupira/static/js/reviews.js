/* Client reviews: every client is a moon going round Jupiter. The moon in front is the one speaking.
   Tap a moon, use the arrows, or swipe. Without this script the reviews show as plain cards. */
(function () {
  "use strict";
  const box = document.getElementById('reviews'); if (!box) return;
  const cards = [...box.querySelectorAll('.rv')], n = cards.length, sky = box.querySelector('.rsky');
  const calm = matchMedia('(prefers-reduced-motion: reduce)'), TAU = Math.PI * 2;
  let turn = 0, from = 0, to = 0, t0 = 0, time = 0, raf = 0, now = 0, W = 0, RX, RY, size;

  const moons = cards.map((card, i) => {
    const b = document.createElement('button'), pic = card.querySelector('.by img'), name = card.querySelector('.by b').textContent;
    b.type = 'button'; b.className = 'rmoon'; b.setAttribute('aria-label', 'Review by ' + name);
    if (pic) { const im = pic.cloneNode(); im.removeAttribute('style'); im.draggable = false; b.append(im); }
    else b.textContent = name.split(/\s+/).filter(Boolean).slice(0, 2).map(w => [...w][0]).join('').toUpperCase();
    b.addEventListener('click', () => go(i));
    sky.append(b); return b;
  });

  function draw() {
    moons.forEach((b, i) => {
      const a = (i / n) * TAU + turn, near = Math.cos(a);              // 1 = in front, -1 = behind the planet
      b.style.transform = `translate(-50%,-50%) translate(${Math.sin(a) * RX}px,${near * RY}px) scale(${.78 + .22 * near})`;
      b.style.zIndex = near > 0 ? 3 : 1;
      b.style.setProperty('--far', (.5 - near / 2).toFixed(3));
    });
  }
  function step(t) {
    const k = Math.min(1, (t - t0) / time), e = 1 - Math.pow(1 - k, 3);
    turn = from + (to - from) * e; draw();
    raf = k < 1 ? requestAnimationFrame(step) : 0;
  }
  function spin(target, ms) {
    cancelAnimationFrame(raf); from = turn; to = target; time = calm.matches ? 1 : ms; t0 = performance.now();
    raf = requestAnimationFrame(step);
  }
  function show(i) {
    now = i;
    cards.forEach((c, k) => { c.classList.toggle('on', k === i); c.inert = k !== i; });
    moons.forEach((b, k) => b.setAttribute('aria-pressed', k === i));
  }
  function go(i) {
    i = (i + n) % n; show(i);
    const goal = -(i / n) * TAU;
    spin(goal + Math.round((turn - goal) / TAU) * TAU, 900);           // the short way round
  }
  function measure() {
    const w = sky.clientWidth; if (!w || w === W) return; W = w;
    size = Math.min(w < 600 ? 50 : 64, (w * 1.9) / n);
    RX = Math.min(360, w / 2 - size / 2 - 4); RY = w < 600 ? 80 : 84;
    box.style.setProperty('--m', size + 'px'); box.style.setProperty('--rx', RX + 'px'); box.style.setProperty('--ry', RY + 'px');
    draw();
  }

  box.classList.add('live');
  if (n > 1) {
    box.querySelector('.rnav').hidden = false;
    box.querySelectorAll('.rnav button').forEach(b => b.addEventListener('click', () => go(now + +b.dataset.go)));
    let x = null, y;                                                   // swipe, on the sky or on the words
    box.addEventListener('pointerdown', e => { x = e.pointerType === 'mouse' ? null : e.clientX; y = e.clientY; });
    box.addEventListener('pointerup', e => {
      if (x === null) return; const dx = e.clientX - x, dy = e.clientY - y; x = null;
      if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy) * 1.5) go(now + (dx < 0 ? 1 : -1));
    });
    box.addEventListener('pointercancel', () => { x = null; });
  }
  show(0); measure(); new ResizeObserver(measure).observe(sky);
  // one slow lap when the visitor arrives, so it is clear that the moons move
  if (n > 1 && !calm.matches) new IntersectionObserver((es, io) => {
    if (!es.some(e => e.isIntersecting)) return;
    io.disconnect(); if (now === 0 && !raf) { turn = -TAU; spin(0, 2600); }
  }, { threshold: .5 }).observe(sky);
})();
