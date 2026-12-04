(() => {
  const q = document.getElementById('q'), ul = document.getElementById('results');
  const root = document.body.dataset.root || './';
  let idx = null, sel = -1;
  const load = () => idx ? Promise.resolve(idx) : fetch(root + 'search.json').then(r => r.json()).then(j => (idx = j));
  const norm = s => s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
  const esc = s => s.replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  function run() {
    const terms = norm(q.value).split(/\s+/).filter(Boolean);
    if (!terms.length) { ul.hidden = true; return; }
    load().then(ix => {
      const hits = [];
      for (const d of ix) {
        const t = norm(d.t), x = norm(d.x); let s = 0, ok = true;
        for (const w of terms) { const a = t.includes(w), b = x.includes(w); if (!a && !b) { ok = false; break; } s += a ? 10 : 0; s += b ? 1 : 0; }
        if (ok) {
          let snip = '';
          const i = x.indexOf(terms[0]);
          if (i >= 0) snip = (i > 40 ? '…' : '') + d.x.slice(Math.max(0, i - 40), i + 90) + '…';
          hits.push([s, d, snip]);
        }
      }
      hits.sort((a, b) => b[0] - a[0]); sel = -1;
      ul.innerHTML = hits.length ? hits.slice(0, 12).map(([, d, sn]) => `<li><a href="${root}${d.u}">${esc(d.t)}<small>${esc(d.c)}${sn ? ' · ' + esc(sn) : ''}</small></a></li>`).join('') : '<li><a>No matches</a></li>';
      ul.hidden = false;
    });
  }
  q.addEventListener('input', run);
  q.addEventListener('focus', () => { load(); if (q.value) run(); });
  q.addEventListener('keydown', e => {
    const as = [...ul.querySelectorAll('a[href]')];
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); sel = Math.max(0, Math.min(as.length - 1, sel + (e.key === 'ArrowDown' ? 1 : -1))); as.forEach((a, i) => a.classList.toggle('sel', i === sel)); }
    else if (e.key === 'Enter' && as.length) { location.href = as[Math.max(sel, 0)].href; }
    else if (e.key === 'Escape') { ul.hidden = true; q.blur(); }
  });
  document.addEventListener('click', e => { if (!e.target.closest('.searchbox')) ul.hidden = true; });
  document.addEventListener('keydown', e => { if (e.key === '/' && document.activeElement !== q) { e.preventDefault(); q.focus(); } });
})();
