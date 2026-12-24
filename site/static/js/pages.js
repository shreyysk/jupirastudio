/* Case-study, all-work and reels pages. */
(function () {
  "use strict";

  // menu background on scroll
  const nav = document.getElementById('nav');
  if (nav) {
    const onScroll = () => nav.classList.toggle('scrolled', scrollY > 30 || document.body.classList.contains('reels-page'));
    addEventListener('scroll', onScroll, { passive: true }); onScroll();
  }

  // reveal on scroll (same as the homepage)
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }), { threshold: .12 });
  document.querySelectorAll('.rv-up').forEach(el => io.observe(el));

  // right-click offers "save video": not on our films
  document.addEventListener('contextmenu', e => { if (e.target.tagName === 'VIDEO') e.preventDefault(); });

  // a first visit that begins here, from Google or a link: offer the homepage, once
  const card = document.getElementById('homeCard');
  if (card) {
    let seen = true;  // storage is blocked: don't ask on every page
    try { seen = !!localStorage.getItem('jupira-seen'); localStorage.setItem('jupira-seen', '1'); } catch (e) {}
    if (!seen && !document.referrer.startsWith(location.origin + '/')) {
      const show = () => setTimeout(() => { card.hidden = false; }, 1200);
      if (document.body.classList.contains('ready')) show();
      else new MutationObserver((_, mo) => { if (document.body.classList.contains('ready')) { mo.disconnect(); show(); } })
        .observe(document.body, { attributes: true, attributeFilter: ['class'] });  // after the opening
      card.querySelectorAll('button').forEach(b => b.addEventListener('click', () => { card.hidden = true; }));
      addEventListener('keydown', e => { if (e.key === 'Escape') card.hidden = true; });
    }
  }

  // all-work filter
  const filter = document.getElementById('workFilter');
  if (filter) filter.addEventListener('click', e => {
    const b = e.target.closest('.chip'); if (!b) return;
    filter.querySelectorAll('.chip').forEach(x => x.classList.toggle('on', x === b));
    document.querySelectorAll('.card-w').forEach(c => { c.hidden = !!b.dataset.cat && c.dataset.cat !== b.dataset.cat; });
  });

  // on phones the category row scrolls sideways: start with the chosen one in view
  const chips = document.querySelector('.reel-bar .chips'), on = chips && chips.querySelector('.on');
  if (on) chips.scrollLeft = on.offsetLeft - chips.offsetLeft - (chips.clientWidth - on.offsetWidth) / 2;

  // reels: load and play only the reel on screen
  const reels = [...document.querySelectorAll('.reel video')];
  if (reels.length) {
    let soundOn = false;
    const saveData = !!(navigator.connection && navigator.connection.saveData);
    const load = v => { if (!v.src) v.src = v.dataset.src; };
    // posters load one screen ahead
    const pio = new IntersectionObserver(es => es.forEach(e => {
      if (e.isIntersecting) { e.target.poster = e.target.dataset.poster; pio.unobserve(e.target); }
    }), { root: document.getElementById('reels'), rootMargin: '100% 0px' });
    reels.filter(v => v.dataset.poster).forEach(v => pio.observe(v));
    const vio = new IntersectionObserver(es => es.forEach(e => {
      const v = e.target;
      if (e.isIntersecting && e.intersectionRatio > .6) {
        load(v);
        if (window.jtrack) jtrack('reel', v.dataset.title);  // counted once per page view
        const next = reels[reels.indexOf(v) + 1];
        if (next && !saveData) { next.preload = 'metadata'; load(next); }  // so the next swipe starts right away
        v.muted = !soundOn;
        v.play().catch(() => {});
      } else { v.pause(); }
    }), { threshold: [0, .6, 1] });
    reels.forEach(v => {
      vio.observe(v);
      v.addEventListener('loadedmetadata', () => v.classList.toggle('tall', v.videoHeight > v.videoWidth));
    });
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
