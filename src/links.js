// Shareable links: a "Copy link" button by every page title, and a # link on
// every section heading and resolution paragraph. Clicking one puts the full
// URL on the clipboard and in the address bar.
const toast = document.createElement('div');
toast.className = 'toast'; toast.setAttribute('role', 'status'); toast.setAttribute('aria-live', 'polite');
document.body.append(toast);
let timer;
function say(msg) { toast.textContent = msg; toast.classList.add('on'); clearTimeout(timer); timer = setTimeout(() => toast.classList.remove('on'), 1800); }
async function copy(url) {
  try { await navigator.clipboard.writeText(url); say('Link copied'); }
  catch { window.prompt('Copy this link:', url); }
}
const base = () => location.origin + location.pathname + location.search;

const h1 = document.querySelector('main h1');
if (h1 && !h1.closest('a') && location.pathname !== '/') {
  const b = document.createElement('button');
  b.type = 'button'; b.className = 'copylink'; b.textContent = 'Copy link';
  b.setAttribute('aria-label', 'Copy the link to this page');
  b.addEventListener('click', () => copy(base()));
  const crumbs = document.querySelector('main .crumbs');
  if (crumbs) { crumbs.classList.add('hascopy'); crumbs.append(b); } else h1.insertAdjacentElement('afterend', b);
}

if (location.pathname !== '/') document.querySelectorAll('main h2[id], main h3[id], main .text p[id]').forEach((el) => {
  if (el.closest('a, summary, button')) return;
  const a = document.createElement('a');
  a.className = 'anchor'; a.href = '#' + el.id; a.textContent = el.tagName === 'P' ? '¶' : '#';
  a.setAttribute('aria-label', el.tagName === 'P' ? 'Copy the link to this paragraph' : 'Copy the link to this section');
  a.addEventListener('click', (ev) => {
    ev.preventDefault();
    history.replaceState(null, '', '#' + el.id);
    el.scrollIntoView({ block: 'start' });
    copy(base() + '#' + el.id);
  });
  el.append(a);
});

// Cite and export. Every page gets a "Cite this page" button, every chart a link and a citation, every table a CSV download.
const today = () => new Date().toISOString().slice(0, 10);
const citation = (title, url) => `Security Council Record, "${title}". securitycouncilrecord.org, Daniel D'Esposito, 2026. ${url} (accessed ${today()}).`;
async function copyText(text, msg) {
  try { await navigator.clipboard.writeText(text); say(msg); }
  catch { window.prompt('Copy this:', text); }
}
const pageCopy = document.querySelector('main .copylink');
if (pageCopy && h1) {
  const c = document.createElement('button');
  c.type = 'button'; c.className = 'copylink'; c.textContent = 'Cite this page';
  c.setAttribute('aria-label', 'Copy a citation for this page');
  c.addEventListener('click', () => copyText(citation(h1.childNodes[0].textContent.trim(), base()), 'Citation copied'));
  pageCopy.insertAdjacentElement('afterend', c);
}
document.querySelectorAll('main figure[id]').forEach((f) => {
  const cap = f.querySelector('figcaption');
  const title = f.querySelector('.ctitle')?.textContent;
  if (!cap || !title) return;
  const url = () => location.origin + location.pathname + '#' + f.id;
  for (const [label, fn] of [['Copy link', () => copyText(url(), 'Link copied')], ['Cite this chart', () => copyText(citation(title, url()), 'Citation copied')]]) {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'linkbtn'; b.textContent = label; b.addEventListener('click', fn);
    cap.append(' ', b);
  }
});
document.querySelectorAll('main .tw > table').forEach((t) => {
  if (t.rows.length < 3) return;
  const b = document.createElement('button');
  b.type = 'button'; b.className = 'linkbtn'; b.textContent = 'Download this table (CSV)';
  b.addEventListener('click', () => {
    const text = [...t.rows].map((r) => [...r.cells].map((c) => `"${c.innerText.replace(/\s+/g, ' ').trim().replace(/"/g, '""')}"`).join(',')).join('\r\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob(['﻿' + text], { type: 'text/csv;charset=utf-8' }));
    a.download = (location.pathname.replace(/^\/|\/$/g, '').replace(/\//g, '-') || 'home') + '-table.csv'; a.click(); URL.revokeObjectURL(a.href);
  });
  const p = document.createElement('p');
  p.className = 'tbar'; p.append(b);
  t.parentElement.insertAdjacentElement('afterend', p);
});
