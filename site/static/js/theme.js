/* Light / dark mode. Loaded in <head> so the page never flashes the wrong colours. */
(function () {
  var root = document.documentElement, mode = root.getAttribute('data-theme-mode');
  if (mode !== 'visitor') return;   // the studio picked a fixed mode in the admin
  var saved = null;
  try { saved = localStorage.getItem('jupira-theme'); } catch (e) {}
  var prefersLight = window.matchMedia && matchMedia('(prefers-color-scheme: light)').matches;
  root.setAttribute('data-theme', saved || (prefersLight ? 'light' : 'dark'));
  document.addEventListener('DOMContentLoaded', function () {
    var btn = document.getElementById('themeBtn');
    if (!btn) return;
    btn.addEventListener('click', function () {
      var next = root.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
      root.setAttribute('data-theme', next);
      try { localStorage.setItem('jupira-theme', next); } catch (e) {}
    });
  });
})();
