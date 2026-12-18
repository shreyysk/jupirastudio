/* Case-study, all-work and reels pages. */
(function () {
  "use strict";
  const reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;

  // menu background on scroll
  const nav = document.getElementById('nav');
  if (nav) {
    const onScroll = () => nav.classList.toggle('scrolled', scrollY > 30 || document.body.classList.contains('reels-page'));
    addEventListener('scroll', onScroll, { passive: true }); onScroll();
  }

  // reveal on scroll (same as the homepage)
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }), { threshold: .12 });
  document.querySelectorAll('.rv-up').forEach(el => io.observe(el));

  // all-work filter
  const filter = document.getElementById('workFilter');
  if (filter) filter.addEventListener('click', e => {
    const b = e.target.closest('.chip'); if (!b) return;
    filter.querySelectorAll('.chip').forEach(x => x.classList.toggle('on', x === b));
    document.querySelectorAll('.card-w').forEach(c => { c.hidden = !!b.dataset.cat && c.dataset.cat !== b.dataset.cat; });
  });

  // reels: load and play only the reel on screen
  const reels = [...document.querySelectorAll('.reel video')];
  if (reels.length) {
    let soundOn = false;
    const vio = new IntersectionObserver(es => es.forEach(e => {
      const v = e.target;
      if (e.isIntersecting && e.intersectionRatio > .6) {
        if (!v.src) { v.src = v.dataset.src; if (window.jtrack) jtrack('reel', v.dataset.title); }
        v.muted = !soundOn;
        if (!reduce || soundOn) v.play().catch(() => {});
      } else { v.pause(); }
    }), { threshold: [0, .6, 1] });
    reels.forEach(v => vio.observe(v));
    document.querySelectorAll('.reel .sound').forEach(b => b.addEventListener('click', () => {
      soundOn = !soundOn;
      document.querySelectorAll('.reel .sound').forEach(x => x.textContent = soundOn ? 'Sound off' : 'Sound on');
      reels.forEach(v => { v.muted = !soundOn; });
      const v = b.closest('.reel').querySelector('video'); if (v) v.play().catch(() => {});
    }));
    // tap the video to pause / play
    reels.forEach(v => v.addEventListener('click', () => v.paused ? v.play().catch(() => {}) : v.pause()));
  }
})();
