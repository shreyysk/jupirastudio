/* The admin's upload box: checks files before sending, shrinks big photos, and sends videos
   straight to the bucket (so the free server does no heavy lifting). */
(function () {
  "use strict";
  const cfgEl = document.getElementById('uploadRules');
  if (!cfgEl) return;
  const R = JSON.parse(cfgEl.dataset.rules), MB = 1024 * 1024;
  let csrf = document.querySelector('meta[name=csrf-token]').content;

  const size = n => n >= 1e9 ? (n / 1e9).toFixed(1) + ' GB' : n >= 1e6 ? (n / 1e6).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1e3)) + ' KB';
  const clock = s => { s = Math.round(s); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
  const wait = s => s > 90 ? `about ${Math.round(s / 60)} min left` : `about ${Math.max(1, Math.round(s))} s left`;
  const ext = name => (name.match(/\.[^.]+$/) || [''])[0].toLowerCase();
  const kindOf = name => Object.keys(R.types).find(k => R.types[k].includes(ext(name)));
  const an = k => (k === 'image' ? 'an ' : 'a ') + k;
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text) n.textContent = text; return n; };

  // ---------- looking inside a file ----------

  // MP4 and MOV files are a row of boxes. Read just enough to learn the codecs and whether it can start playing at once.
  async function mp4Info(file) {
    const out = { known: false };
    try {
      let at = 0, sawData = false;
      for (let i = 0; i < 200 && at + 8 <= file.size; i++) {
        const v = new DataView(await file.slice(at, at + 16).arrayBuffer());
        let len = v.getUint32(0);
        const type = String.fromCharCode(v.getUint8(4), v.getUint8(5), v.getUint8(6), v.getUint8(7));
        if (len === 1 && v.byteLength === 16) len = Number(v.getBigUint64(8)); else if (len === 0) len = file.size - at;
        if (type === 'mdat') sawData = true;
        if (type === 'moov') {
          const text = new TextDecoder('latin1').decode(await file.slice(at, at + Math.min(len, 20 * MB)).arrayBuffer());
          const m = text.match(/avc1|avc3|hvc1|hev1|dvh1|dvhe|av01|vp09|apc[nhso]|ap4h|ap4x|mp4v/);
          return { known: true, codec: m && m[0], quickStart: !sawData, sound: /soun/.test(text) };
        }
        if (len < 8) break;
        at += len;
      }
    } catch (_) {}
    return out;
  }

  function videoInfo(file) {
    return new Promise(done => {
      const v = document.createElement('video'), url = URL.createObjectURL(file);
      const end = r => { clearTimeout(t); v.removeAttribute('src'); v.load(); URL.revokeObjectURL(url); done(r); };
      const t = setTimeout(() => end(null), 8000);
      v.preload = 'metadata'; v.muted = true;
      v.onloadedmetadata = () => end({ seconds: isFinite(v.duration) ? v.duration : 0, w: v.videoWidth, h: v.videoHeight });
      v.onerror = () => end({ broken: true });
      v.src = url;
    });
  }

  // Big photos are made smaller here, in the browser, before they are sent.
  async function shrink(file) {
    if (!/^\.(jpe?g|png|webp|avif)$/.test(ext(file.name)) || !window.createImageBitmap) return { file };
    let bmp;
    try { bmp = await createImageBitmap(file); } catch (_) { return { file, broken: true }; }
    const w = bmp.width, h = bmp.height, side = Math.max(w, h), k = Math.min(1, 2560 / side);
    if (k === 1 && file.size <= MB) { bmp.close(); return { file, w, h }; }
    const c = document.createElement('canvas');
    c.width = Math.round(w * k); c.height = Math.round(h * k);
    c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height); bmp.close();
    const type = /jpe?g$/.test(ext(file.name)) ? 'image/jpeg' : 'image/webp';
    const blob = await new Promise(r => c.toBlob(r, type, .85));
    if (!blob || blob.type !== type || blob.size >= file.size * .9) return { file, w, h };
    const name = type === 'image/webp' ? file.name.replace(/\.[^.]+$/, '.webp') : file.name;
    return { file: new File([blob], name, { type }), w: c.width, h: c.height, was: file.size };
  }

  // -> { file, info, errors, warnings, seconds }
  async function inspect(file, want, place) {
    const r = { file, info: '', errors: [], warnings: [], seconds: 0 }, kind = kindOf(file.name);
    if (!kind) { r.errors.push(`This type of file is not accepted. Use ${(want ? R.types[want] : Object.values(R.types).flat()).join(', ')}.`); return r; }
    if (want && kind !== want) { r.errors.push(`This is ${an(kind)}, but ${an(want)} is needed here.`); return r; }
    if (!file.size) { r.errors.push('This file is empty.'); return r; }
    const tip = R.advice[place] || R.advice['file_' + kind] || {}, bits = [];
    if (kind === 'image') {
      const s = await shrink(file);
      if (s.broken) r.warnings.push('Your browser could not open this picture. It may be damaged.');
      r.file = s.file;
      if (s.w) bits.push(`${s.w}×${s.h}`);
      if (s.was) bits.push(`made smaller for you: ${size(s.was)} → ${size(s.file.size)}`);
      if (s.w && tip.min_side && Math.max(s.w, s.h) < tip.min_side) r.warnings.push(`Small picture: it may look blurry. Use at least ${tip.min_side} pixels on the long side.`);
    }
    const auto = r.auto = kind === 'video' && !!R.convert;  // the site makes it light afterwards, whatever it is
    if (kind === 'video') {
      const boxes = ext(file.name) === '.webm' ? { known: false } : await mp4Info(file), v = await videoInfo(file);
      const codec = boxes.codec || '';
      if (auto) { /* any format and size will do */ }
      else if (/^(hvc1|hev1|dvh)/.test(codec)) r.warnings.push('This is HEVC (H.265) video, the iPhone default. Many computers and phones show only a black box. Convert it to H.264 first.');
      else if (/^ap/.test(codec)) r.warnings.push('This is ProRes, an editing format. It will not play on the site. Export it as H.264 MP4 first.');
      else if (v && v.broken) r.warnings.push('Your browser cannot play this video, so visitors may not be able to either. Convert it to H.264 MP4 first.');
      if (v && v.w) {
        r.seconds = v.seconds;
        const mbps = v.seconds ? file.size * 8 / v.seconds / 1e6 : 0, side = Math.max(v.w, v.h);
        bits.push(`${v.w}×${v.h}`); if (v.seconds) bits.push(clock(v.seconds)); if (mbps) bits.push(`${mbps.toFixed(1)} Mbps`);
        if (auto) { /* made smaller afterwards */ }
        else if (tip.side && side > tip.side) r.warnings.push(`Bigger than the site shows (${tip.side} pixels on the long side is plenty). Compressing makes it load faster and saves space.`);
        else if (tip.mbps && mbps > tip.mbps) r.warnings.push(`Heavy for its length: ${mbps.toFixed(0)} Mbps. 4 to 8 looks the same on the site and loads much faster.`);
        if (!auto && tip.seconds && v.seconds > tip.seconds + .5) r.warnings.push(`Long for a preview loop. Keep it to 6–10 seconds; it plays again and again.`);
      }
      if (!auto && tip.silent && boxes.sound) r.warnings.push('It has sound, but the preview loop is always silent. Removing the sound makes it smaller.');
      if (!auto && boxes.known && !boxes.quickStart) r.warnings.push('It must download fully before it can start. Turn on “Web Optimized” when you export.');
    }
    const most = auto ? R.convert : R.max[kind], top = most * MB;
    if (r.file.size > top) r.errors.push(`Too big: ${size(r.file.size)}. The most for ${an(kind)} is ${most} MB.`);
    else if (R.left !== null && r.file.size > R.left) r.errors.push(`Not enough free storage: only ${size(R.left)} left. Delete files you no longer use first.`);
    else if (!auto && tip.mb && r.file.size > tip.mb * MB && !r.warnings.length) r.warnings.push(`Larger than it needs to be. Aim for under ${tip.mb} MB here.`);
    bits.unshift(size(r.file.size));
    r.info = bits.join(' · ');
    return r;
  }

  // ---------- sending ----------

  const LOST = 'The connection dropped. Check your internet and try again.';
  const SIGNED_OUT = 'You were signed out. Sign in again in a new tab, then reload this page.';

  async function post(url, data) {
    let r;
    try {
      r = await fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf }, body: JSON.stringify(data || {}) });
    } catch (_) { throw new Error(LOST); }
    return answer(r.status, await r.text());
  }
  function answer(status, text) {
    let j = null;
    try { j = JSON.parse(text); } catch (_) {}
    if (j && j.ok) return j;
    if (j && j.error) throw new Error(j.error);
    throw new Error(status === 404 || status === 400 ? SIGNED_OUT : status === 413 ? 'The server says this file is too big.' : `The server had a problem (${status}). Try again in a minute.`);
  }
  function xhr(method, url, headers, body, job) {
    return new Promise((ok, no) => {
      const x = new XMLHttpRequest(), began = Date.now();
      let moved = 0;
      x.open(method, url);
      Object.entries(headers).forEach(([k, v]) => x.setRequestHeader(k, v));
      x.upload.onprogress = e => {
        moved = e.loaded;
        const secs = (Date.now() - began) / 1000;
        job.progress(e.loaded / e.total, secs > 2 && e.loaded ? (e.total - e.loaded) / (e.loaded / secs) : 0);
      };
      x.onload = () => ok({ status: x.status, text: x.responseText });
      x.onerror = () => no(Object.assign(new Error(LOST), { moved }));
      x.onabort = () => no(Object.assign(new Error('Cancelled.'), { cancelled: true }));
      job.cancel = () => x.abort();
      x.send(body);
    });
  }

  // Resolves with { id, label, kind }.
  async function send(file, { kind, title, place, job }) {
    const first = await post(R.start, { name: file.name, size: file.size, kind });
    if (job.stop) throw Object.assign(new Error('Cancelled.'), { cancelled: true });
    const d = first.direct;
    if (d) {
      let r = null;
      try { r = await xhr('PUT', d.url, d.headers, file, job); } catch (e) {
        if (e.cancelled || e.moved || !navigator.onLine) throw e;  // nothing moved at all: the bucket does not allow this page yet
      }
      if (r && r.status >= 200 && r.status < 300) {
        job.progress(1);
        for (let i = 0; ; i++) {
          try { return await post(R.finish, { ticket: d.ticket, title, place }); } catch (e) { if (e.message !== LOST || i === 3) throw e; }
          await new Promise(s => setTimeout(s, 2000 * (i + 1)));
        }
      }
      if (file.size > R.max[kindOf(file.name)] * MB) throw new Error('This big film can only go straight to Cloudflare, and that did not work. Check your internet, or the one-time setting under “Faster uploads” in the guide.');
      const note = document.getElementById('slowNote');
      if (note) note.hidden = false;
    }
    const body = new FormData();
    body.append('file', file, file.name); body.append('kind', kind || ''); body.append('title', title || ''); body.append('place', place || '');
    const r = await xhr('POST', R.send, { 'X-CSRFToken': csrf }, body, job);
    return answer(r.status, r.text);
  }

  // While anything is on its way: stay signed in, keep the server awake, and warn before leaving.
  let busy = 0, pinger = 0;
  const leave = e => { e.preventDefault(); e.returnValue = ''; };
  function working(on) {
    busy += on ? 1 : -1;
    if (on && busy === 1) {
      addEventListener('beforeunload', leave);
      pinger = setInterval(() => post(R.ping).then(j => {
        csrf = j.csrf;
        document.querySelectorAll('input[name=csrf_token]').forEach(i => { i.value = csrf; });
      }).catch(() => {}), 4 * 60 * 1000);
    }
    if (!busy) { removeEventListener('beforeunload', leave); clearInterval(pinger); }
  }

  // ---------- one file on screen ----------

  function row(file) {
    const li = el('div', 'up-row'), head = el('div', 'up-head'), name = el('b', '', file.name), btn = el('button', 'link dim', 'Remove');
    btn.type = 'button';
    head.append(name, btn);
    const info = el('small', '', 'Checking…'), notes = el('div', 'up-notes'), bar = el('div', 'progress'), fill = el('i'), label = el('span');
    bar.hidden = true; bar.append(fill, label);
    bar.setAttribute('role', 'progressbar');
    li.append(head, info, notes, bar);
    const item = { file, li, btn, info, state: 'checking', check: null };
    item.show = c => {
      item.check = c; item.file = c.file; item.state = c.errors.length ? 'bad' : 'ready';
      name.textContent = c.file.name; info.textContent = c.info;
      notes.replaceChildren(...c.errors.map(t => el('p', 'bad', '✕ ' + t)), ...c.warnings.map(t => el('p', 'warn', '⚠ ' + t)));
      if (c.warnings.length || c.errors.length) {
        const a = el('a', '', 'How to fix it'); a.href = R.guide; a.target = '_blank'; notes.append(a);
      } else if (kindOf(c.file.name)) notes.append(el('p', 'good', c.auto ? '✓ Ready to upload. The site makes the light version by itself afterwards.' : '✓ Ready to upload'));
      if (kindOf(c.file.name) === 'image' && !c.errors.length) {
        const pic = el('img', 'up-thumb'); pic.alt = '';
        pic.onload = pic.onerror = () => URL.revokeObjectURL(pic.src);
        pic.src = URL.createObjectURL(c.file); info.after(pic);
      }
    };
    item.job = {
      progress(p, left) {
        const n = Math.floor(p * 100);
        fill.style.width = n + '%'; bar.setAttribute('aria-valuenow', n);
        label.textContent = n >= 100 ? 'Saving…' : `${n}%` + (left ? ' · ' + wait(left) : '');
      }
    };
    item.upload = async (kind, title, place) => {
      item.state = 'sending'; item.job.stop = false; btn.textContent = 'Cancel'; bar.hidden = false; li.classList.remove('failed');
      notes.replaceChildren(); fill.style.width = '0'; label.textContent = 'Starting…';
      working(true);
      try {
        const done = await send(item.file, { kind, title, place, job: item.job });
        item.state = 'done'; li.classList.add('done'); fill.style.width = '100%'; label.textContent = 'Uploaded ✓'; btn.hidden = true;
        if (R.left !== null) R.left = Math.max(0, R.left - item.file.size);
        return done;
      } catch (e) {
        item.state = 'failed'; li.classList.add('failed'); bar.hidden = true; btn.textContent = 'Remove';
        notes.replaceChildren(el('p', 'bad', e.cancelled ? 'Cancelled.' : '✕ ' + e.message));
        return null;
      } finally { working(false); }
    };
    item.stop = () => { item.job.stop = true; if (item.job.cancel) item.job.cancel(); };
    return item;
  }

  // ---------- the Files page: many files in a queue ----------

  const lib = document.getElementById('libraryUpload');
  if (lib) {
    const input = lib.querySelector('input[type=file]'), zone = document.getElementById('dropzone'), list = document.getElementById('upList');
    const go = lib.querySelector('button.btn'), title = lib.querySelector('input[name=title]'), total = document.getElementById('upTotal');
    let items = [], running = false;
    const refresh = () => {
      const open = items.filter(i => i.state === 'ready' || i.state === 'failed');
      go.disabled = running || !open.length || items.some(i => i.state === 'checking');
      go.textContent = open.some(i => i.state === 'failed') && !open.some(i => i.state === 'ready') ? 'Try again' : open.length > 1 ? `Upload ${open.length} files` : 'Upload';
      total.textContent = items.length > 1 ? `${items.filter(i => i.state === 'done').length} of ${items.length} uploaded` : '';
      title.closest('.fld').hidden = items.length > 1;
    };
    async function add(files) {
      const fresh = [...files].map(f => {
        const it = row(f);
        it.btn.addEventListener('click', () => {
          if (it.state === 'sending') return it.stop();
          items = items.filter(x => x !== it); it.li.remove(); refresh();
        });
        items.push(it); list.append(it.li); return it;
      });
      refresh();
      for (const it of fresh) { it.show(await inspect(it.file)); refresh(); }
    }
    input.addEventListener('change', () => { add(input.files); input.value = ''; });
    ['dragenter', 'dragover'].forEach(ev => zone.addEventListener(ev, e => { e.preventDefault(); zone.classList.add('over'); }));
    ['dragleave', 'drop'].forEach(ev => zone.addEventListener(ev, () => zone.classList.remove('over')));
    zone.addEventListener('drop', e => { e.preventDefault(); add(e.dataTransfer.files); });
    lib.addEventListener('submit', async e => {
      e.preventDefault();
      if (running) return;
      running = true; refresh();
      const name = items.length === 1 ? title.value.trim() : '', todo = items.filter(i => i.state === 'ready' || i.state === 'failed');
      for (const it of todo) { if (items.includes(it)) { await it.upload('', name); refresh(); } }
      running = false; refresh();
      const done = items.filter(i => i.state === 'done').length;
      if (done && done === items.length) location.href = lib.dataset.done + '?uploaded=' + done;
    });
    refresh();
  }

  // ---------- work, client, review and replace forms: files go first, then the form ----------

  document.querySelectorAll('form[data-smart-upload]').forEach(form => {
    if (form === lib) return;
    const slots = new Map();
    form.querySelectorAll('input[type=file][data-kind]').forEach(input => input.addEventListener('change', async () => {
      const old = slots.get(input);
      if (old) { old.li.remove(); slots.delete(input); }
      const f = input.files[0];
      if (!f) return;
      const it = row(f);
      slots.set(input, it);
      input.closest('.fld').append(it.li);
      it.btn.addEventListener('click', () => {
        if (it.state === 'sending') return it.stop();
        it.li.remove(); slots.delete(input); input.value = '';
      });
      it.show(await inspect(f, input.dataset.kind, input.dataset.place));
      const len = form.querySelector('input[name=duration]');
      if (input.dataset.place === 'video' && len && !len.value && it.check.seconds) len.value = clock(it.check.seconds);
    }));
    let sending = false;
    form.addEventListener('submit', async e => {
      if (e.defaultPrevented) return;
      if (sending) { e.preventDefault(); return; }
      if (!slots.size) return;
      e.preventDefault();
      const all = [...slots];
      const stuck = all.find(([, it]) => it.state === 'bad' || it.state === 'checking');
      if (stuck) { stuck[1].li.scrollIntoView({ block: 'center', behavior: 'smooth' }); return; }
      sending = true;
      const buttons = [...form.querySelectorAll('button.btn')];
      buttons.forEach(b => { b.disabled = true; });
      let fine = true;
      for (const [input, it] of all) {
        if (it.state === 'done') continue;
        it.li.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
        const got = await it.upload(input.dataset.kind, '', input.dataset.place);
        if (!got) { fine = false; break; }
        const pick = form.querySelector(`select[name="${input.name.replace(/_file$/, '_pick')}"]`);
        if (pick) pick.add(new Option(got.label, got.id, true, true));
        else form.querySelector('input[name=uploaded_id]').value = got.id;
        input.value = ''; input.required = false;
      }
      sending = false;
      buttons.forEach(b => { b.disabled = false; });
      if (fine) HTMLFormElement.prototype.submit.call(form);
    });
  });

  // ---------- cover picture: copy a frame out of the video ----------

  const pick = document.getElementById('coverPick');
  if (pick) {
    const $ = id => document.getElementById(id), form = pick.closest('form');
    const video = $('coverVideo'), panel = $('coverPanel'), strip = $('coverStrip'), time = $('coverTime'), open = $('coverOpen'), use = $('coverUse');
    let from = '', blobUrl = '', round = 0;
    const say = t => { $('coverNote').textContent = t; $('coverNote').hidden = !t; };

    // The video chosen in this form (new file, then one from Files), else the saved one; the loop is second best.
    function source() {
      for (const slot of ['video', 'preview']) {
        const f = form.querySelector(`input[name=${slot}_file]`).files[0], sel = form.querySelector(`select[name=${slot}_pick]`).value;
        if (f) return { file: f, key: f.name + f.size + f.lastModified };
        const id = sel === '__none__' ? '' : sel || pick.dataset[slot];
        if (id) return { url: pick.dataset.play.replace('/0/', `/${id}/`), key: 'file' + id };
      }
      return null;
    }
    const until = (v, name) => new Promise((ok, no) => {
      const t = setTimeout(() => end(no), 30000);
      const good = () => end(ok), bad = () => end(no);
      function end(f) { clearTimeout(t); v.removeEventListener(name, good); v.removeEventListener('error', bad); f(); }
      v.addEventListener(name, good); v.addEventListener('error', bad);
    });
    async function seek(v, s) { const there = until(v, 'seeked'); v.currentTime = s; await there; }
    const shown = () => { $('coverClock').textContent = clock(video.currentTime) + ' / ' + clock(video.duration); };

    async function load() {
      const src = source();
      if (!src) { panel.hidden = true; from = ''; say('Choose or upload a video above first. Frames can’t be taken from a pasted link.'); return; }
      panel.hidden = false;
      if (src.key === from) return;
      const mine = ++round;
      from = src.key; strip.replaceChildren(); use.disabled = true; say('Loading the video…');
      if (blobUrl) URL.revokeObjectURL(blobUrl);
      blobUrl = src.file ? URL.createObjectURL(src.file) : '';
      try {
        // Straight from the bucket when it allows that; otherwise through the server, with fewer suggestions to spare its traffic.
        let frames = 6;
        const start = async (url, cors) => {
          video.crossOrigin = cors; const ready = until(video, 'loadedmetadata');
          video.src = url; video.load(); await ready;
        };
        if (blobUrl) await start(blobUrl, null);
        else {
          try { await start(src.url + '?direct=1', 'anonymous'); } catch (_) {
            if (mine !== round) return;
            frames = 3; await start(src.url, null);
          }
        }
        if (mine !== round) return;
        const end = Math.max(0, video.duration - .1);
        time.max = end; say(''); use.disabled = false;
        for (let i = 0; i < frames; i++) {
          const at = end * (i + .5) / frames;
          await seek(video, at);
          if (mine !== round) return;
          const b = el('button'), c = el('canvas');
          b.type = 'button'; b.setAttribute('aria-label', 'Frame at ' + clock(at));
          c.width = 320; c.height = Math.round(320 * video.videoHeight / video.videoWidth);
          c.getContext('2d').drawImage(video, 0, 0, c.width, c.height);
          b.append(c); strip.append(b);
          b.addEventListener('click', () => { round++; go(at); [...strip.children].forEach(x => x.classList.toggle('on', x === b)); });
        }
        go(end / frames / 2);
      } catch (_) {
        if (mine !== round) return;
        from = ''; panel.hidden = true;
        say('This video could not be opened here. Upload your own picture below, or convert the video to H.264 MP4 first.');
      }
    }
    function go(s) { s = Math.min(Math.max(s, 0), +time.max); time.value = s; video.currentTime = s; }
    video.addEventListener('seeked', shown);
    time.addEventListener('input', () => { round++; go(+time.value); });
    pick.querySelectorAll('[data-step]').forEach(b => b.addEventListener('click', () => { round++; go(video.currentTime + +b.dataset.step); }));
    open.addEventListener('click', load);
    form.querySelectorAll('[name=video_file],[name=video_pick],[name=preview_file],[name=preview_pick]').forEach(i => i.addEventListener('change', () => { if (!panel.hidden) load(); }));
    use.addEventListener('click', async () => {
      if (video.seeking) await until(video, 'seeked').catch(() => {});
      const c = el('canvas');
      c.width = video.videoWidth; c.height = video.videoHeight;
      c.getContext('2d').drawImage(video, 0, 0);
      const blob = await new Promise(r => c.toBlob(r, 'image/jpeg', .9));
      if (!blob) { say('That frame could not be saved. Try another one.'); return; }
      const title = (form.querySelector('[name=title]').value || 'video').trim().replace(/[\\/:*?"<>|.]+/g, '').slice(0, 80);
      const box = new DataTransfer(), input = form.querySelector('[name=poster_file]');
      box.items.add(new File([blob], `Cover ${title} ${clock(video.currentTime).replace(':', '-')}.jpg`, { type: 'image/jpeg' }));
      input.files = box.files;
      input.dispatchEvent(new Event('change'));
      say('Done. This frame becomes the cover when you save.');
    });
    if (location.hash === '#cover') pick.closest('fieldset').scrollIntoView();
  }
})();
