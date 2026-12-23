/* The popup player: a click on a video opens the full film over the blurred page.
   jplayer.open({src, title, cat, poster, page, pageLabel, tall}, fromElement, onClose) */
(function () {
  "use strict";
  const svg = d => `<svg viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`;
  const I = {
    play: svg('<path d="M7 4.5v15l12-7.5z" fill="currentColor"/>'), pause: svg('<path d="M8 5v14M16 5v14" stroke-width="3.4"/>'),
    again: svg('<path d="M4 12a8 8 0 1 0 2.6-5.9M4 4v4.5h4.5"/>'), close: svg('<path d="M6 6l12 12M18 6L6 18"/>'),
    sound: svg('<path d="M4 9.5v5h3.5L12 19V5L7.5 9.5zM15.5 9a4.2 4.2 0 0 1 0 6M18 6.5a8 8 0 0 1 0 11"/>'), muted: svg('<path d="M4 9.5v5h3.5L12 19V5L7.5 9.5zM16 9.5l5 5M21 9.5l-5 5"/>'),
    full: svg('<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>'), small: svg('<path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5"/>')
  };
  const dlg = document.createElement('dialog');
  dlg.className = 'jp'; dlg.setAttribute('aria-label', 'Video player');
  dlg.innerHTML = `<div class="jp-veil"></div><div class="jp-box">
    <video playsinline disablepictureinpicture disableremoteplayback controlslist="nodownload noremoteplayback"></video>
    <div class="jp-wait"></div><p class="jp-err" role="alert" hidden>This video could not be loaded. Please try again.</p>
    <div class="jp-name"><b></b><span></span><a hidden></a></div>
    <button type="button" class="jp-x" aria-label="Close video">${I.close}</button>
    <div class="jp-ctl"><input type="range" min="0" max="1000" value="0" step="1" aria-label="Position in the video">
      <button type="button" class="jp-pp"></button><span class="jp-time"></span><button type="button" class="jp-mu"></button><button type="button" class="jp-full"></button></div></div>`;
  document.body.appendChild(dlg);
  const $ = s => dlg.querySelector(s);
  const box = $('.jp-box'), film = $('video'), seek = $('input'), pp = $('.jp-pp'), mu = $('.jp-mu'), full = $('.jp-full'), link = $('a'), err = $('.jp-err');
  let item = null, from = null, onClose = null, idle = 0, seeking = false, closing = false, wake = false;

  /* About 70% of the screen, following the shape of the screen and of the film. Phones held upright get more, or a wide film would be tiny. */
  function size() {
    const W = innerWidth, H = innerHeight, phone = W <= 800 && H > W;
    const ar = film.videoWidth ? film.videoWidth / film.videoHeight : item.tall ? 9 / 16 : 16 / 9;
    const w = Math.min(W * (phone ? .92 : .7), H * (ar < 1 && !phone ? .78 : .74) * ar);
    box.style.width = w + 'px'; box.style.height = w / ar + 'px';
  }
  const fmt = s => { s = Math.floor(s || 0); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
  function time() {
    const d = isFinite(film.duration) ? film.duration : 0;
    if (!seeking) seek.value = d ? film.currentTime / d * 1000 : 0;
    seek.style.setProperty('--p', seek.value / 10 + '%');
    seek.setAttribute('aria-valuetext', fmt(film.currentTime) + ' of ' + fmt(d));
    $('.jp-time').textContent = fmt(film.currentTime) + ' / ' + fmt(d);
  }
  function awake() {      // the buttons hide while the film plays, and come back on any move
    dlg.classList.remove('idle'); clearTimeout(idle);
    idle = setTimeout(() => { if (!film.paused && !seeking) dlg.classList.add('idle'); }, 2600);
  }
  function paint() {
    const [i, l] = film.ended ? ['again', 'Play again'] : film.paused ? ['play', 'Play'] : ['pause', 'Pause'];
    pp.innerHTML = I[i]; pp.setAttribute('aria-label', l);
    mu.innerHTML = film.muted ? I.muted : I.sound; mu.setAttribute('aria-label', film.muted ? 'Sound on' : 'Mute');
    const f = isFull(); full.innerHTML = (f ? I.small : I.full) + `<span>${f ? 'Exit' : 'Full screen'}</span>`; full.setAttribute('aria-label', f ? 'Leave full screen' : 'Full screen');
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
  function open(it, el, done) {
    if (dlg.open) return;
    item = it; from = el; onClose = done;
    $('.jp-name b').textContent = it.title || ''; $('.jp-name span').textContent = it.cat || '';
    link.hidden = !it.page; if (it.page) { link.href = it.page; link.textContent = it.pageLabel || 'See the full story →'; }
    err.hidden = true; film.muted = false; film.poster = it.poster || '';
    document.documentElement.classList.add('jp-lock'); dlg.classList.add('load'); dlg.showModal();
    film.src = it.src; size();
    film.play().catch(e => { if (e.name === 'NotAllowedError') { film.muted = true; film.play().catch(() => dlg.classList.remove('load')); } });
    time(); paint();
    if (el) {
      const a = el.getBoundingClientRect(), b = box.getBoundingClientRect();
      box.animate([{ transform: `translate(-50%,-50%) translate(${a.left + a.width / 2 - b.left - b.width / 2}px,${a.top + a.height / 2 - b.top - b.height / 2}px) scale(${Math.max(.15, Math.min(1, a.width / b.width))})`, opacity: .3 },
        { transform: 'translate(-50%,-50%)', opacity: 1 }], { duration: 480, easing: 'cubic-bezier(.2,.8,.2,1)' });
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

  $('.jp-x').onclick = close; $('.jp-veil').onclick = close;
  dlg.addEventListener('cancel', e => { e.preventDefault(); if (box.classList.contains('fs')) toggleFull(); else close(); });
  pp.onclick = toggle; full.onclick = toggleFull; mu.onclick = () => { film.muted = !film.muted; };
  film.addEventListener('pointerdown', e => { wake = e.pointerType === 'touch' && dlg.classList.contains('idle'); });
  film.onclick = () => { if (wake) awake(); else toggle(); };      // on touch, the first tap only brings the buttons back
  film.ondblclick = toggleFull;
  seek.oninput = () => { seeking = true; if (film.duration) film.currentTime = seek.value / 1000 * film.duration; time(); };
  seek.onchange = () => { seeking = false; awake(); };
  ['play', 'pause', 'ended', 'volumechange'].forEach(n => film.addEventListener(n, paint));
  ['timeupdate', 'loadedmetadata', 'seeked'].forEach(n => film.addEventListener(n, time));
  film.addEventListener('loadedmetadata', size);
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
