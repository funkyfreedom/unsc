// Compare two resolutions: pair their paragraphs and mark the words that differ.
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const out = $('xout');
let PREV = {};
try { PREV = await (await fetch('/assets/prev.json')).json(); } catch { /* the hint is optional */ }

async function load(n) {
  const res = await fetch(`/resolutions/${n}/`);
  if (!res.ok) throw new Error(`There is no resolution ${n}.`);
  const doc = new DOMParser().parseFromString(await res.text(), 'text/html');
  const text = [...doc.querySelectorAll('.text p')].map((p) => p.textContent).join(' ');
  return { n, title: doc.querySelector('main h1')?.textContent || `Resolution ${n}`, topic: doc.querySelector('main .lede')?.textContent || '', date: (doc.querySelector('main .kicker')?.textContent || '').split('·').pop().trim(), parts: segment(text) };
}

// Split a text into its preambular clauses and its numbered operative paragraphs.
function segment(t) {
  t = t.replace(/\s+/g, ' ');
  t = t.replace(/([;:.,]) (?=\d{1,3}\. [A-Z])/g, '$1\n');
  t = t.replace(/([;:,]) (?=\((?:[a-z]|[ivx]+)\) )/g, '$1\n');
  t = t.replace(/, (?=(?:[A-Z][a-z]+ly )?(?:[A-Z][a-z]+(?:ing|ed)|Mindful|Aware|Conscious|Cognizant)\b)/g, ',\n');
  return t.split('\n').map((s) => s.trim()).filter(Boolean);
}
const norm = (s) => s.replace(/^\d{1,3}\.\s*|^\([a-z]+\)\s*/, '').toLowerCase().replace(/[^a-z0-9 ]+/g, ' ').replace(/\s+/g, ' ').trim();

// Longest common subsequence of two arrays, as index pairs.
function lcs(a, b) {
  const n = a.length, m = b.length, w = m + 1;
  const t = new Uint16Array((n + 1) * w);
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) t[i * w + j] = a[i] === b[j] ? t[(i + 1) * w + j + 1] + 1 : Math.max(t[(i + 1) * w + j], t[i * w + j + 1]);
  const pairs = [];
  for (let i = 0, j = 0; i < n && j < m;) {
    if (a[i] === b[j]) { pairs.push([i, j]); i++; j++; } else if (t[(i + 1) * w + j] >= t[i * w + j + 1]) i++; else j++;
  }
  return pairs;
}
function similar(x, y) {
  const a = new Set(x.split(' ')), b = new Set(y.split(' '));
  let k = 0;
  for (const w of a) if (b.has(w)) k++;
  return k / (a.size + b.size - k || 1);
}
function words(a, b) {
  const x = a.split(' '), y = b.split(' ');
  if (x.length * y.length > 4e6) return [esc(a), esc(b)];
  const keep = lcs(x, y);
  let i = 0, j = 0, l = '', r = '';
  const flush = (ti, tj) => {
    if (ti > i) l += `<del>${esc(x.slice(i, ti).join(' '))}</del> `;
    if (tj > j) r += `<ins>${esc(y.slice(j, tj).join(' '))}</ins> `;
  };
  for (const [pi, pj] of keep) { flush(pi, pj); l += esc(x[pi]) + ' '; r += esc(y[pj]) + ' '; i = pi + 1; j = pj + 1; }
  flush(x.length, y.length);
  return [l.trim(), r.trim()];
}

function diff(A, B) {
  const na = A.map(norm), nb = B.map(norm);
  const rows = [];
  const gap = (i0, i1, j0, j1) => {
    let j = j0;
    for (let i = i0; i < i1; i++) {
      let best = -1, score = 0.45;
      for (let k = j; k < j1; k++) { const s = similar(na[i], nb[k]); if (s > score) { score = s; best = k; } }
      if (best < 0) { rows.push(['removed', A[i], '']); continue; }
      for (; j < best; j++) rows.push(['added', '', B[j]]);
      rows.push(['changed', ...words(A[i], B[best])]); j = best + 1;
    }
    for (; j < j1; j++) rows.push(['added', '', B[j]]);
  };
  let i = 0, j = 0;
  for (const [pi, pj] of lcs(na, nb)) { gap(i, pi, j, pj); rows.push(['same', A[pi], B[pj]]); i = pi + 1; j = pj + 1; }
  gap(i, A.length, j, B.length);
  return rows;
}

function hint() {
  const b = $('xb').value.trim(), a = $('xa').value.trim();
  $('xhint').innerHTML = b && PREV[b] && String(PREV[b]) !== a ? `The previous resolution on the same subject as ${esc(b)} is <a href="/compare/?a=${PREV[b]}&amp;b=${esc(b)}">${PREV[b]}</a>.` : '';
}

async function run() {
  let a = $('xa').value.trim(), b = $('xb').value.trim();
  if (!a && b && PREV[b]) { a = String(PREV[b]); $('xa').value = a; }
  if (!/^\d+$/.test(a) || !/^\d+$/.test(b)) { out.innerHTML = a || b ? '<p class="note">Enter two resolution numbers, for example 2760 and 2802.</p>' : ''; hint(); return; }
  history.replaceState(null, '', `?a=${a}&b=${b}`);
  hint();
  out.innerHTML = '<p class="muted">Reading both texts…</p>';
  let A, B;
  try { [A, B] = await Promise.all([load(a), load(b)]); } catch (err) { out.innerHTML = `<p class="note">${esc(err.message)}</p>`; return; }
  const rows = diff(A.parts, B.parts);
  const c = { same: 0, changed: 0, removed: 0, added: 0 };
  for (const r of rows) c[r[0]]++;
  const LABEL = { same: 'Unchanged', changed: 'Changed', removed: `Only in ${A.n}`, added: `Only in ${B.n}` };
  const head = (x) => `<div><a href="/resolutions/${x.n}/"><b>${esc(x.title)}</b></a><br><span class="meta">${esc(x.date)} · ${esc(x.topic)}</span></div>`;
  out.innerHTML = `<div class="cres"><p class="csent"><b>${c.same}</b> paragraphs unchanged, <b>${c.changed}</b> changed, <b>${c.removed}</b> only in ${A.n}, <b>${c.added}</b> only in ${B.n}.</p>
<p class="cbar"><label class="rad"><input type="checkbox" id="xhide" checked> Hide unchanged paragraphs</label> <button type="button" class="copylink" id="xlink">Copy link</button> <span id="xmsg" class="meta" role="status"></span></p></div>
<div class="xgrid hide-same" id="xgrid"><div class="xrow xhead">${head(A)}${head(B)}</div>
${rows.map(([k, l, r]) => `<div class="xrow x-${k}"><span class="xtag">${LABEL[k]}</span><div>${k === 'changed' ? l : esc(l)}</div><div>${k === 'changed' ? r : esc(r)}</div></div>`).join('')}</div>`;
  $('xhide').onchange = (ev) => $('xgrid').classList.toggle('hide-same', ev.target.checked);
  $('xlink').onclick = async () => { try { await navigator.clipboard.writeText(location.href); $('xmsg').textContent = 'Link copied'; } catch { window.prompt('Copy this link:', location.href); } };
}

const p = new URLSearchParams(location.search);
$('xa').value = p.get('a') || ''; $('xb').value = p.get('b') || '';
$('xform').addEventListener('submit', (ev) => { ev.preventDefault(); run(); });
$('xb').addEventListener('input', hint);
run();
