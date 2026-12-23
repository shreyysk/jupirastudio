/* Client reviews: every client is a moon going round Jupiter. The moon in front is the one speaking.
   It moves on by itself every data-every seconds, and waits while somebody reads, holds or presses Pause.
   A moon, the arrows and a swipe work too. Without this script the reviews show as plain cards. */
(function () {
  "use strict";
  const box = document.getElementById('reviews'); if (!box) return;
  const cards = [...box.querySelectorAll('.rv')], n = cards.length, sky = box.querySelector('.rsky');
  const calm = matchMedia('(prefers-reduced-motion: reduce)'), TAU = Math.PI * 2;
  let turn = 0, from = 0, to = 0, t0 = 0, time = 0, raf = 0, now = 0, next = null, W = 0, RX, RY, size;

  const moons = cards.map((card, i) => {
    const b = document.createElement('button'), pic = card.querySelector('.by img'), name = card.querySelector('.by b').textContent;
    b.type = 'button'; b.className = 'rmoon'; b.setAttribute('aria-label', 'Review by ' + name);
    if (pic) { const im = pic.cloneNode(); im.removeAttribute('style'); im.draggable = false; b.append(im); }
    else b.textContent = name.split(/\s+/).filter(Boolean).slice(0, 2).map(w => [...w][0]).join('').toUpperCase();
    b.addEventListener('click', () => pick(i));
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
    const k = Math.min(1, Math.max(0, t - t0) / time), e = k < .5 ? 2 * k * k : 1 - Math.pow(2 - 2 * k, 2) / 2;
    turn = from + (to - from) * e; draw();
    if (next !== null && k >= .5) { show(next); next = null; }        // the words change as the new moon comes in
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
  function go(i, ms) {
    i = (i + n) % n; next = i;
    const goal = -(i / n) * TAU;
    spin(goal + Math.round((turn - goal) / TAU) * TAU, ms);            // the short way round
  }

  /* moving on by itself */
  const every = () => (parseFloat(box.dataset.every) || 0) * 1000;
  const wait = { away: true, still: calm.matches };                    // any true one holds it
  let timer = 0;
  const held = () => n < 2 || !every() || Object.values(wait).some(Boolean);
  function plan(ms) {
    clearTimeout(timer); if (held()) return;
    timer = setTimeout(() => { go((next ?? now) + 1, Math.min(1400, every() * .8)); plan(every()); }, ms);
  }
  function hold(why, on) {
    if (wait[why] === on) return;
    wait[why] = on; if (hint) hint.textContent = wait.read ? 'Paused while you read' : hintText;
    plan(every());
  }
  function pick(i) { go(i, 700); plan(Math.max(6000, every())); }       // chosen by hand: time to read it
  const hint = box.querySelector('.rhint span'), hintText = hint && hint.textContent;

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
    box.querySelectorAll('.rnav button').forEach(b => b.addEventListener('click', () => pick((next ?? now) + +b.dataset.go)));
    const stop = box.querySelector('.rstop'), words = box.querySelector('.rwords');
    const label = () => { stop.textContent = wait.still ? 'Play' : 'Pause'; };
    stop.addEventListener('click', () => { hold('still', !wait.still); label(); }); label();
    words.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse') hold('read', true); });
    words.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse') hold('read', false); });
    box.addEventListener('focusin', e => hold('focus', e.target !== stop && e.target.matches(':focus-visible')));
    box.addEventListener('focusout', () => hold('focus', false));
    document.addEventListener('visibilitychange', () => hold('hidden', document.hidden));
    new IntersectionObserver(es => hold('away', !es[es.length - 1].isIntersecting), { rootMargin: '-15% 0px' }).observe(box);
    let x = null, y;                                                   // swipe, on the sky or on the words
    box.addEventListener('pointerdown', e => { if (e.pointerType === 'mouse') return; x = e.clientX; y = e.clientY; hold('touch', true); });
    box.addEventListener('pointerup', e => {
      if (x === null) return; hold('touch', false); const dx = e.clientX - x, dy = e.clientY - y; x = null;
      if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy) * 1.5) pick((next ?? now) + (dx < 0 ? 1 : -1));
    });
    box.addEventListener('pointercancel', () => { x = null; hold('touch', false); });
  }
  show(0); measure(); new ResizeObserver(measure).observe(sky);
})();
