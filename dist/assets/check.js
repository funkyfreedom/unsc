// Claim checker: count resolutions that match a set of filters, as a share of a chosen total.
const D = await (await fetch('/assets/res.json')).json();
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const form = $('cform'), out = $('cout');
const FIELDS = ['region', 'country', 'theme', 'charter', 'vote', 'from', 'to', 'base'];
const GEO = new Set(['Africa', 'Middle East', 'Europe', 'Asia', 'Americas']);
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const month = (m) => `${MONTHS[+m.slice(5, 7) - 1]} ${m.slice(0, 4)}`;
const pct = (a, b) => (b ? Math.round((100 * a) / b) : 0);
const num = (n) => n.toLocaleString('en-US');
const BASES = {
  all: ['all resolutions', () => true],
  nonthematic: ['resolutions other than thematic and institutional ones', (r) => !['Thematic', 'Institutional'].includes(D.regions[r[2]])],
  situations: ['resolutions filed under a region', (r) => GEO.has(D.regions[r[2]])],
};

function read() {
  const v = Object.fromEntries(FIELDS.map((k) => [k, (new FormData(form).get(k) || '').toString().trim()]));
  if (!BASES[v.base]) v.base = 'all';
  return v;
}
function fill(p) {
  for (const k of FIELDS) {
    const val = p.get(k) || '';
    if (k === 'base') form.querySelectorAll('[name=base]').forEach((el) => { el.checked = el.value === (val || 'all'); });
    else form.elements[k].value = val;
  }
}
function csv(name, rows) {
  const text = rows.map((r) => r.map((c) => `"${String(c ?? '').replace(/"/g, '""')}"`).join(',')).join('\r\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob(['﻿' + text], { type: 'text/csv;charset=utf-8' }));
  a.download = name; a.click(); URL.revokeObjectURL(a.href);
}
async function copy(text, done) {
  try { await navigator.clipboard.writeText(text); out.querySelector('#cmsg').textContent = done; }
  catch { window.prompt('Copy this:', text); }
}

function run(push = true) {
  const v = read();
  const p = new URLSearchParams();
  for (const k of FIELDS) if (v[k] && !(k === 'base' && v[k] === 'all')) p.set(k, v[k]);
  if (push) history.replaceState(null, '', p.toString() ? `?${p}` : location.pathname);
  const from = v.from ? `${v.from}-01` : '0000', to = v.to ? `${v.to}-31` : '9999';
  const ri = v.region ? D.regions.indexOf(v.region) : -1;
  const ci = v.country ? D.countries.findIndex((c) => c.toLowerCase() === v.country.toLowerCase()) : -1;
  const ti = v.theme ? D.themes.indexOf(v.theme) : -1;
  const fi = v.charter ? D.flags.indexOf(v.charter) : -1;
  if (v.country && ci < 0) { out.innerHTML = `<p class="note">No resolution names "${esc(v.country)}" as its subject. Pick a country from the list.</p>`; return; }
  const inPeriod = D.rows.filter((r) => r[1] >= from && r[1] <= to);
  const base = inPeriod.filter(BASES[v.base][1]);
  const hit = base.filter((r) => (ri < 0 || r[2] === ri) && (ci < 0 || r[3].includes(ci)) && (ti < 0 || (r[4] >> ti) & 1) && (fi < 0 || (r[5] >> fi) & 1)
    && (!v.vote || (v.vote === 'Unanimous' ? r[6] === 1 : r[6] === 0)));
  const what = [v.vote === 'Unanimous' ? 'adopted unanimously' : v.vote ? 'not adopted unanimously' : '', v.region ? `about ${v.region === 'Middle East' || v.region === 'Americas' ? 'the ' : ''}${v.region}` : '',
    v.country ? `about ${D.countries[ci]}` : '', v.theme ? `on ${v.theme.toLowerCase()}` : '', v.charter ? `with the wording ${v.charter.replace(/^The word /, '')}` : ''].filter(Boolean);
  const first = inPeriod[0]?.[1] ?? D.rows[0][1], last = inPeriod[inPeriod.length - 1]?.[1] ?? D.last;
  const period = `From ${v.from ? month(v.from) : month(D.rows[0][1])} to ${v.to ? month(v.to) : month(D.last)}`;
  const share = pct(hit.length, base.length);
  const sentence = what.length
    ? `${period}, the Security Council adopted ${num(base.length)} ${BASES[v.base][0].replace(/^all /, '')}. ${num(hit.length)} of them (${share}%) were ${what.join(', ')}.`
    : `${period}, the Security Council adopted ${num(base.length)} ${BASES[v.base][0].replace(/^all /, '')}.`;
  const years = {};
  for (const r of base) (years[r[1].slice(0, 4)] ??= [0, 0])[1]++;
  for (const r of hit) years[r[1].slice(0, 4)][0]++;
  const yrows = Object.keys(years).sort().reverse().map((y) => `<tr><td><a href="/years/${y}/">${y}</a></td><td class="num">${years[y][0]}</td><td class="num">${years[y][1]}</td><td class="num">${pct(years[y][0], years[y][1])}%</td></tr>`).join('');
  const url = location.origin + location.pathname + (p.toString() ? `?${p}` : '');
  const cite = `${sentence} Source: Security Council Record (securitycouncilrecord.org), Daniel D'Esposito, counted from the UN's resolutions. ${url} (accessed ${new Date().toISOString().slice(0, 10)}).`;
  const list = (rows) => rows.map((r) => `<li><a href="/resolutions/${r[0]}/">${r[0]} (${r[1].slice(0, 4)})</a> ${esc(r[7])}</li>`).join('');
  const shown = hit.slice().reverse();
  out.innerHTML = `<div class="cres"><p class="cbig"><b>${num(hit.length)}</b> of ${num(base.length)}${what.length ? ` <span>${share}%</span>` : ''}</p><p class="csent">${esc(sentence)}</p>
<p class="cbar"><button type="button" class="copylink" id="clink">Copy link</button> <button type="button" class="copylink" id="ccite">Copy citation</button> <button type="button" class="copylink" id="ccsv">Download these resolutions (CSV)</button> <button type="button" class="copylink" id="cycsv">Download year by year (CSV)</button> <span id="cmsg" class="meta" role="status"></span></p></div>
${hit.length ? `<h2>Year by year</h2><div class="tw" tabindex="0" role="region" aria-label="Matches by year"><table><thead><tr><th>Year</th><th class="num">Matching</th><th class="num">Total</th><th class="num">Share</th></tr></thead><tbody>${yrows}</tbody></table></div>
<h2>The ${num(hit.length)} resolution${hit.length === 1 ? '' : 's'}</h2><ul class="plain" id="clistout">${list(shown.slice(0, 40))}</ul>${shown.length > 40 ? `<p><button type="button" class="btn light" id="call">Show all ${num(shown.length)}</button></p>` : ''}` : '<p>No resolution matches. Try a wider period or fewer filters.</p>'}`;
  $('clink').onclick = () => copy(url, 'Link copied');
  $('ccite').onclick = () => copy(cite, 'Citation copied');
  $('ccsv').onclick = () => csv('security-council-record-count.csv', [['resolution', 'date', 'subject', 'region', 'countries', 'unanimous', 'page'],
    ...hit.map((r) => [r[0], r[1], r[7], D.regions[r[2]], r[3].map((i) => D.countries[i]).join('; '), r[6] === 1 ? 'yes' : r[6] === 0 ? 'no' : '', `${location.origin}/resolutions/${r[0]}/`])]);
  $('cycsv').onclick = () => csv('security-council-record-count-by-year.csv', [['year', 'matching', 'total', 'share_percent'], ...Object.keys(years).sort().map((y) => [y, years[y][0], years[y][1], pct(years[y][0], years[y][1])])]);
  if ($('call')) $('call').onclick = () => { $('clistout').innerHTML = list(shown); $('call').remove(); };
}

fill(new URLSearchParams(location.search));
form.addEventListener('submit', (ev) => { ev.preventDefault(); run(); });
form.addEventListener('change', () => run());
form.addEventListener('reset', () => setTimeout(() => run(), 0));
run(false);
