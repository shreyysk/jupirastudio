/* The menu button on phones and tablets. */
(function () {
  "use strict";
  const nav = document.getElementById('nav'), btn = document.getElementById('menuBtn'), menu = document.getElementById('navMenu');
  if (!nav || !btn || !menu) return;
  const set = open => { nav.classList.toggle('open', open); btn.setAttribute('aria-expanded', open); };
  btn.addEventListener('click', () => set(!nav.classList.contains('open')));
  menu.addEventListener('click', e => { if (e.target.closest('a')) set(false); });
  document.addEventListener('pointerdown', e => { if (!nav.contains(e.target)) set(false); });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && nav.classList.contains('open')) { set(false); btn.focus(); }
  });
  matchMedia('(min-width:901px)').addEventListener('change', () => set(false));
})();
