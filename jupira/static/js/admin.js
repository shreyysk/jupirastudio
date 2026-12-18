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
    body.addEventListener('click', e => {
      const b = e.target.closest('button.mv'); if (!b) return;
      const row = b.closest('tr');
      if (b.dataset.dir === '-1' && row.previousElementSibling) body.insertBefore(row, row.previousElementSibling);
      if (b.dataset.dir === '1' && row.nextElementSibling) body.insertBefore(row.nextElementSibling, row);
      b.focus(); save();
    });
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
    document.querySelectorAll('.devices button[data-w]').forEach(b => b.addEventListener('click', () => {
      document.querySelectorAll('.devices button[data-w]').forEach(x => x.classList.toggle('on', x === b));
      frame.style.width = b.dataset.w;
    }));
    const reload = () => { try { frame.contentWindow.location.reload(); } catch (_) { frame.src = frame.src; } };
    document.getElementById('reloadPreview').addEventListener('click', reload);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) reload(); });
  }
})();
