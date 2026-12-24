/* The film player: a click on a video opens the full film on a quiet starry screen.
   jplayer.open({src, title, cat, poster, page, pageLabel, tall, next}, fromElement, onClose)
   next() returns the film for "Next film", in the same shape, or nothing. */
(function () {
  "use strict";
  const svg = d => `<svg viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`;
  const I = {
    play: svg('<path d="M7 4.5v15l12-7.5z" fill="currentColor"/>'), pause: svg('<path d="M8 5v14M16 5v14" stroke-width="3.4"/>'),
    again: svg('<path d="M4 12a8 8 0 1 0 2.6-5.9M4 4v4.5h4.5"/>'), close: svg('<path d="M6 6l12 12M18 6L6 18"/>'), arrow: svg('<path d="M4 12h15M13 6l6 6-6 6"/>')
  };
  const dlg = document.createElement('dialog');
  dlg.className = 'jp'; dlg.setAttribute('aria-label', 'Video player');
  dlg.innerHTML = `<canvas class="jp-sky" aria-hidden="true"></canvas><div class="jp-box">
    <div class="jp-head"><b></b><span></span><a hidden></a><button type="button" class="jp-x" aria-label="Close video">Close ${I.close}</button></div>
    <div class="jp-film"><video playsinline disablepictureinpicture disableremoteplayback controlslist="nodownload noremoteplayback"></video>
      <div class="jp-wait"></div><p class="jp-err" role="alert" hidden>This video could not be loaded. Please try again.</p>
      <input type="range" min="0" max="1000" value="0" step="1" aria-label="Position in the video"></div>
    <div class="jp-ctl"><button type="button" class="jp-pp"></button><span class="jp-time"></span>
      <button type="button" class="jp-mu"></button><button type="button" class="jp-full"></button>
      <button type="button" class="jp-next" hidden><img alt=""><span><small>Next film</small><b></b></span>${I.arrow}</button></div></div>`;
  document.body.appendChild(dlg);
  const $ = s => dlg.querySelector(s);
  const box = $('.jp-box'), frame = $('.jp-film'), film = $('video'), seek = $('input'), pp = $('.jp-pp'), mu = $('.jp-mu'), full = $('.jp-full'), link = $('a'), err = $('.jp-err'), sky = $('.jp-sky'), next = $('.jp-next');
  let item = null, from = null, onClose = null, idle = 0, seeking = false, closing = false, wake = false;

  /* The film gets all the room between the title and the buttons, in its own shape. */
  function size() {
    const W = innerWidth, H = innerHeight, side = W <= 800 ? 16 : 48, edge = H <= 520 ? 10 : W <= 800 ? 20 : 36;
    const ar = film.videoWidth ? film.videoWidth / film.videoHeight : item.tall ? 9 / 16 : 16 / 9, room = Math.min(W - side * 2, 1400);
    box.style.width = room + 'px';                    // first as wide as it can be, to measure the two lines around the film
    const w = Math.min(room, Math.max(120, H - edge * 2 - $('.jp-head').offsetHeight - $('.jp-ctl').offsetHeight) * ar);
    frame.style.width = w + 'px'; frame.style.height = w / ar + 'px';
    box.style.width = Math.max(w, Math.min(room, 760)) + 'px';
    stars(W, H);
  }
  function stars(W, H) {
    const D = Math.min(2, devicePixelRatio || 1), g = sky.getContext('2d'); let seed = 23; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
    sky.width = W * D; sky.height = H * D; g.scale(D, D);
    for (let i = Math.min(190, W * H / 6500); i > 0; i--) { const z = rnd(); g.globalAlpha = .15 + .55 * z * rnd(); g.fillStyle = rnd() > .75 ? '#D9B98A' : '#F1E6D2'; g.beginPath(); g.arc(rnd() * W, rnd() * H, .5 + z * z * 1.1, 0, 7); g.fill(); }
  }
  const fmt = s => { s = Math.floor(s || 0); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
  const ONE = { Songs: 'Song', Ads: 'Ad', 'Micro Dramas': 'Micro drama', 'AI Films': 'AI film', Others: 'Video' };
  function about() {      // "Ad / 24 seconds"
    const s = isFinite(film.duration) ? Math.round(film.duration) : 0, m = Math.floor(s / 60);
    const len = !s ? '' : m ? `${m} min${s % 60 ? ` ${s % 60} sec` : ''}` : s === 1 ? '1 second' : s + ' seconds';
    $('.jp-head span').innerHTML = ''; [ONE[item.cat] || item.cat, item.client, len].filter(Boolean).forEach((t, i) => {
      if (i) $('.jp-head span').insertAdjacentHTML('beforeend', '<i>/</i>'); $('.jp-head span').append(t); });
  }
  function time() {
    const d = isFinite(film.duration) ? film.duration : 0;
    if (!seeking) seek.value = d ? film.currentTime / d * 1000 : 0;
    seek.style.setProperty('--p', seek.value / 10 + '%');
    seek.setAttribute('aria-valuetext', fmt(film.currentTime) + ' of ' + fmt(d));
    $('.jp-time').textContent = fmt(film.currentTime) + '  /  ' + fmt(d);
  }
  function awake() {      // the buttons hide while the film plays, and come back on any move
    dlg.classList.remove('idle'); clearTimeout(idle);
    idle = setTimeout(() => { if (!film.paused && !seeking) dlg.classList.add('idle'); }, 2600);
  }
  function paint() {
    const [i, l] = film.ended ? ['again', 'Play again'] : film.paused ? ['play', 'Play'] : ['pause', 'Pause'];
    pp.innerHTML = I[i]; pp.setAttribute('aria-label', l);
    mu.textContent = film.muted ? 'Sound on' : 'Sound off';
    full.textContent = isFull() ? 'Exit full screen' : 'Full screen';
    awake();
  }
  const isFull = () => !!document.fullscreenElement || box.classList.contains('fs');
  const toggle = () => { film.paused ? film.play().catch(() => {}) : film.pause(); };
  async function toggleFull() {
    if (document.fullscreenElement) { document.exitFullscreen(); return; }
    if (box.classList.contains('fs')) { box.classList.remove('fs'); paint(); return; }
    if (box.requestFullscreen) { try {
      await box.requestFullscreen();
      if (film.videoWidth > film.videoHeight && screen.orientation && screen.orientation.lock) screen.orientation.lock('landscape').catch(() => {});   // Android turns a wide film sideways
      return;
    } catch (e) {} }
    else if (film.webkitEnterFullscreen) { try { film.webkitEnterFullscreen(); return; } catch (e) {} }   // iPhone
    box.classList.add('fs'); paint();      // full screen is not allowed here: fill the window instead
  }
  function load(it) {      // put one film in the player and start it
    item = it;
    $('.jp-head b').textContent = it.title || ''; about();
    link.hidden = !it.page; if (it.page) { link.href = it.page; link.textContent = it.pageLabel || 'See the full story →'; }
    const n = it.next && it.next(); next.hidden = !n; next.onclick = n ? () => { load(n); if (n.start) n.start(); pp.focus({ preventScroll: true, focusVisible: false }); } : null;
    if (n) { $('.jp-next b').textContent = n.title; const im = $('.jp-next img'); im.hidden = !n.poster; if (n.poster) im.src = n.poster; }
    err.hidden = true; film.poster = it.poster || ''; dlg.classList.add('load');
    film.src = it.src; size();
    film.play().catch(e => { if (e.name === 'NotAllowedError') { film.muted = true; film.play().catch(() => dlg.classList.remove('load')); } });
    time(); paint();
  }
  function open(it, el, done) {
    if (dlg.open) return;
    from = el; onClose = done; film.muted = false;
    document.documentElement.classList.add('jp-lock'); dlg.showModal(); load(it);
    if (el) {
      const a = el.getBoundingClientRect(), b = frame.getBoundingClientRect();
      frame.animate([{ transform: `translate(${a.left + a.width / 2 - b.left - b.width / 2}px,${a.top + a.height / 2 - b.top - b.height / 2}px) scale(${Math.max(.15, Math.min(1, a.width / b.width))})`, opacity: .3 },
        { transform: 'none', opacity: 1 }], { duration: 480, easing: 'cubic-bezier(.2,.8,.2,1)' });
    }
    requestAnimationFrame(() => dlg.classList.add('on'));
    pp.focus({ preventScroll: true, focusVisible: false });
  }
  function close() {
    if (!dlg.open || closing) return;
    closing = true; clearTimeout(idle); film.pause(); dlg.classList.remove('on');
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    const end = () => {
      closing = false; box.classList.remove('fs'); film.removeAttribute('src'); film.load(); dlg.classList.remove('idle', 'load'); dlg.close();
      document.documentElement.classList.remove('jp-lock');
      if (onClose) onClose();
    };
    setTimeout(end, 260);
  }

  $('.jp-x').onclick = close; dlg.onclick = e => { if (e.target === dlg || e.target === sky) close(); };      // a click on the empty sky closes too
  dlg.addEventListener('cancel', e => { e.preventDefault(); if (box.classList.contains('fs')) toggleFull(); else close(); });
  pp.onclick = toggle; full.onclick = toggleFull; mu.onclick = () => { film.muted = !film.muted; };
  film.addEventListener('pointerdown', e => { wake = e.pointerType === 'touch' && dlg.classList.contains('idle'); });
  film.onclick = () => { if (wake) awake(); else toggle(); };      // on touch, the first tap only brings the buttons back
  film.ondblclick = toggleFull;
  seek.oninput = () => { seeking = true; if (film.duration) film.currentTime = seek.value / 1000 * film.duration; time(); };
  seek.onchange = () => { seeking = false; awake(); };
  ['play', 'pause', 'ended', 'volumechange'].forEach(n => film.addEventListener(n, paint));
  ['timeupdate', 'loadedmetadata', 'seeked'].forEach(n => film.addEventListener(n, time));
  film.addEventListener('loadedmetadata', () => { about(); size(); });
  film.addEventListener('waiting', () => dlg.classList.add('load'));
  ['playing', 'canplay'].forEach(n => film.addEventListener(n, () => dlg.classList.remove('load')));
  film.addEventListener('error', () => { if (!film.getAttribute('src')) return; dlg.classList.remove('load'); err.hidden = false; });
  document.addEventListener('fullscreenchange', () => { if (dlg.open) { size(); paint(); } });
  dlg.addEventListener('pointermove', awake);
  dlg.addEventListener('keydown', e => {
    awake(); const k = e.key;
    if (k === ' ' && !/BUTTON|A/.test(e.target.tagName)) { e.preventDefault(); toggle(); }
    else if (k === 'f') toggleFull();
    else if (k === 'm') film.muted = !film.muted;
    else if (e.target !== seek && (k === 'ArrowRight' || k === 'ArrowLeft')) { e.preventDefault(); film.currentTime = Math.max(0, film.currentTime + (k === 'ArrowRight' ? 5 : -5)); }
  });
  dlg.addEventListener('contextmenu', e => e.preventDefault());      // no "save video as"
  addEventListener('resize', () => { if (dlg.open) size(); });
  window.jplayer = { open, close };
})();
