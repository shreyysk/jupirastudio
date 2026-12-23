(function () {
  "use strict";
  const csrf = (document.querySelector('meta[name=csrf-token]') || {}).content || '';

  // Ask before deleting anything.
  document.querySelectorAll('form[data-confirm]').forEach(f => f.addEventListener('submit', e => {
    if (!confirm(f.dataset.confirm)) e.preventDefault();
  }));

  // Change a request's status straight from the list.
  document.querySelectorAll('select[data-autosubmit]').forEach(sel => sel.addEventListener('change', () => sel.form.submit()));

  // ---------- drag and drop ordering ----------
  const note = document.getElementById('savedNote');
  function flashNote(text, bad) {
    if (!note) return;
    note.textContent = text; note.classList.toggle('bad', !!bad); note.classList.add('show');
    clearTimeout(flashNote.t); flashNote.t = setTimeout(() => note.classList.remove('show'), 1800);
  }
  document.querySelectorAll('table.sortable').forEach(table => {
    const body = table.tBodies[0];
    let dragging = null, before = '';
    const order = () => [...body.rows].map(r => +r.dataset.id).join(',');
    async function save() {
      if (!table.dataset.reorder || order() === before) return;  // plain forms save on submit
      try {
        const r = await fetch(table.dataset.reorder, {
          method: 'POST', credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
          body: JSON.stringify({ ids: [...body.rows].map(r => +r.dataset.id) })
        });
        if (!r.ok) throw new Error();
        before = order();
        flashNote('Order saved');
      } catch (_) { flashNote('Could not save the order. Reload and try again.', true); }
    }
    before = order();
    body.addEventListener('dragstart', e => {
      const row = e.target.closest('tr');
      if (!row) return;
      dragging = row; row.classList.add('dragging');
      e.dataTransfer.effectAllowed = 'move';
      try { e.dataTransfer.setData('text/plain', row.dataset.id); } catch (_) {}
    });
    body.addEventListener('dragover', e => {
      if (!dragging) return;
      e.preventDefault();
      const row = e.target.closest('tr');
      if (!row || row === dragging) return;
      const box = row.getBoundingClientRect();
      body.insertBefore(dragging, e.clientY < box.top + box.height / 2 ? row : row.nextSibling);
    });
    body.addEventListener('dragend', () => {
      if (!dragging) return;
      dragging.classList.remove('dragging'); dragging = null; save();
    });
    // Touch screens have no native row dragging: drag by the ⠿ handle.
    const moveTo = y => {
      const row = [...body.rows].find(r => { const b = r.getBoundingClientRect(); return r !== dragging && y >= b.top && y <= b.bottom; });
      if (!row) return;
      const box = row.getBoundingClientRect();
      const ref = y < box.top + box.height / 2 ? row : row.nextSibling;
      if (ref !== dragging && ref !== dragging.nextSibling) body.insertBefore(dragging, ref);
    };
    let finger = null, lastY = 0;
    const edge = () => {  // near the top or bottom edge the page scrolls along
      if (finger === null) return;
      const step = lastY < 90 ? -8 : lastY > innerHeight - 90 ? 8 : 0;
      if (step) { scrollBy(0, step); moveTo(lastY); }
      requestAnimationFrame(edge);
    };
    body.addEventListener('pointerdown', e => {
      const grip = e.target.closest('.grip');
      if (!grip || e.pointerType === 'mouse' || finger !== null) return;
      e.preventDefault();
      finger = e.pointerId; lastY = e.clientY; dragging = grip.closest('tr');
      dragging.draggable = false; dragging.classList.add('dragging');
      requestAnimationFrame(edge);
    });
    // Listen on the window: moving the row in the page would end a captured pointer.
    addEventListener('pointermove', e => { if (e.pointerId === finger) { lastY = e.clientY; moveTo(lastY); } });
    const drop = e => {
      if (e.pointerId !== finger) return;
      finger = null; dragging.draggable = true; dragging.classList.remove('dragging'); dragging = null; save();
    };
    addEventListener('pointerup', drop); addEventListener('pointercancel', drop);
    body.addEventListener('click', e => {
      const b = e.target.closest('button.mv'); if (!b) return;
      const row = b.closest('tr');
      if (b.dataset.dir === '-1' && row.previousElementSibling) body.insertBefore(row, row.previousElementSibling);
      if (b.dataset.dir === '1' && row.nextElementSibling) body.insertBefore(row.nextElementSibling, row);
      b.focus(); save();
    });
  });

  // ---------- menu and filter rows that scroll sideways: start with the current one in view ----------
  document.querySelectorAll('.top nav, .filters').forEach(bar => {
    const on = bar.querySelector('.on');
    if (on) bar.scrollLeft += on.getBoundingClientRect().left - bar.getBoundingClientRect().left - (bar.clientWidth - on.offsetWidth) / 2;
  });

  // ---------- copy link ----------
  document.querySelectorAll('[data-copy]').forEach(b => b.addEventListener('click', () => {
    const input = b.parentElement.querySelector('input.copy');
    input.select();
    (navigator.clipboard ? navigator.clipboard.writeText(input.value) : Promise.reject()).then(
      () => { b.textContent = 'Copied'; }, () => { document.execCommand('copy'); b.textContent = 'Copied'; });
  }));

  // ---------- upload box with progress ----------
  const zone = document.getElementById('dropzone'), input = document.getElementById('filesInput');
  if (zone && input) {
    const text = document.getElementById('dropText');
    const show = () => { text.textContent = input.files.length ? `📎 ${input.files.length} file(s) ready: ${[...input.files].map(f => f.name).join(', ')}` : text.dataset.empty; };
    text.dataset.empty = text.textContent;
    input.addEventListener('change', show);
    ['dragenter', 'dragover'].forEach(ev => zone.addEventListener(ev, e => { e.preventDefault(); zone.classList.add('over'); }));
    ['dragleave', 'drop'].forEach(ev => zone.addEventListener(ev, () => zone.classList.remove('over')));
    zone.addEventListener('drop', e => { e.preventDefault(); input.files = e.dataTransfer.files; show(); });
  }
  // Show upload progress for any form with a file in it (videos can be big).
  document.querySelectorAll('form[enctype="multipart/form-data"]').forEach(form => form.addEventListener('submit', e => {
    if (e.defaultPrevented || !window.FormData) return;
    const files = [...form.querySelectorAll('input[type=file]')].some(i => i.files && i.files.length);
    if (!files) return;
    e.preventDefault();
    let bar = form.querySelector('.progress');
    if (!bar) { bar = document.createElement('div'); bar.className = 'progress'; bar.innerHTML = '<i></i><span></span>'; form.appendChild(bar); }
    bar.hidden = false;
    const fill = bar.querySelector('i'), label = bar.querySelector('span');
    form.querySelectorAll('button').forEach(b => b.disabled = true);
    const xhr = new XMLHttpRequest();
    xhr.open('POST', form.getAttribute('action') || location.href);
    xhr.upload.onprogress = ev => {
      if (!ev.lengthComputable) return;
      const p = Math.round(ev.loaded / ev.total * 100);
      fill.style.width = p + '%'; label.textContent = p < 100 ? `Uploading… ${p}%` : 'Saving…';
    };
    xhr.onload = () => {
      if (xhr.status === 413) { label.textContent = 'File is too big.'; form.querySelectorAll('button').forEach(b => b.disabled = false); return; }
      // Show the page the server answered with (it carries the "saved" message), at its real address.
      if (xhr.responseURL) history.replaceState(null, '', xhr.responseURL);
      document.open(); document.write(xhr.responseText); document.close();
    };
    xhr.onerror = () => { label.textContent = 'Upload failed. Check your connection.'; form.querySelectorAll('button').forEach(b => b.disabled = false); };
    xhr.send(new FormData(form));
  }));

  // ---------- layout: show / hide switches ----------
  document.querySelectorAll('.show-toggle').forEach(cb => cb.addEventListener('change', () => {
    const hidden = cb.closest('td').querySelector('input[name=hidden]');
    hidden.disabled = cb.checked;
  }));

  // ---------- preview: screen sizes and refresh ----------
  const frame = document.getElementById('previewFrame');
  if (frame) {
    // Show the real screen width, scaled down when it does not fit here.
    const wrap = frame.parentElement, box = document.createElement('div');
    box.className = 'frame-box'; wrap.appendChild(box); box.appendChild(frame);
    const fit = () => {
      const cs = getComputedStyle(wrap), room = wrap.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
      const w = document.querySelector('.devices button.on[data-w]').dataset.w;
      const want = w === '100%' ? Math.max(room, 1200) : parseFloat(w), k = Math.min(1, room / want), h = innerHeight * .78;
      box.style.width = want * k + 'px'; box.style.height = h + 'px';
      frame.style.width = want + 'px'; frame.style.height = h / k + 'px'; frame.style.transform = k < 1 ? `scale(${k})` : '';
    };
    let fitW = 0;
    addEventListener('resize', () => { if (innerWidth !== fitW) { fitW = innerWidth; fit(); } });
    fit();
    document.querySelectorAll('.devices button[data-w]').forEach(b => b.addEventListener('click', () => {
      document.querySelectorAll('.devices button[data-w]').forEach(x => x.classList.toggle('on', x === b));
      fit();
    }));
    const reload = () => { try { frame.contentWindow.location.reload(); } catch (_) { frame.src = frame.src; } };
    document.getElementById('reloadPreview').addEventListener('click', reload);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) reload(); });
  }
})();
