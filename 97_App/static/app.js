'use strict';
const $ = s => document.querySelector(s);
const esc = v => (v === null || v === undefined) ? '' : String(v).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fmt = (v, d = 2) => (typeof v === 'number') ? (Number.isInteger(v) ? String(v) : v.toFixed(d).replace(/\.?0+$/, '')) : esc(v);
const ASSY = ['TN', 'CB', 'TC', 'CF'];
const ASSY_AR = {TN: 'تانك', CB: 'كابل بوكس', TC: 'توب كوفر', CF: 'كور فريم'};

async function api(url, opt) {
  const r = await fetch(url, opt);
  const j = await r.json().catch(() => ({error: 'رد غير مفهوم من البرنامج'}));
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
function toast(t, ms = 3500) { const e = $('#toast'); e.textContent = t; e.style.display = 'block'; clearTimeout(e._t); e._t = setTimeout(() => e.style.display = 'none', ms); }
function table(cols, rows, opts = {}) {
  // cols: [{k, t, cls, f}]
  let h = '<table><thead><tr>' + cols.map(c => `<th class="${c.cls || ''}">${esc(c.t)}</th>`).join('') + '</tr></thead><tbody>';
  for (const r of rows) {
    if (r.__blk) { h += `<tr class="blk"><td colspan="${cols.length}">${r.__blk}</td></tr>`; continue; }
    h += `<tr class="${r.__cls || ''}">` + cols.map(c => `<td class="${c.cls || ''}">${c.f ? c.f(r) : fmt(r[c.k])}</td>`).join('') + '</tr>';
  }
  return h + '</tbody></table>';
}

/* ---------------- theme + tabs ---------------- */
function setTheme(t) { document.documentElement.dataset.theme = t; localStorage.theme = t; }
setTheme(localStorage.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'));
$('#theme').onclick = () => setTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark');
function showTab(t) {
  document.querySelectorAll('#tabs button').forEach(b => b.classList.toggle('on', b.dataset.tab === t));
  document.querySelectorAll('.tab').forEach(s => s.classList.toggle('on', s.id === 'tab-' + t));
  localStorage.tab = t;
  if (t === 'lib' && !LIB.loaded) libInit();
  if (t === 'new') { loadDemand(); pollRun(); }
}
document.querySelectorAll('#tabs button').forEach(b => b.onclick = () => showTab(b.dataset.tab));

/* ====================== PLANS ====================== */
const P = {list: [], plan: null, day: null};
async function loadPlans(select) {
  P.list = await api('/api/plans');
  const s = $('#planSel');
  s.innerHTML = P.list.map(p => `<option value="${esc(p.path)}">${p.app_run ? '★ ' : ''}${esc(p.folder)} / ${esc(p.name)}${p.check.total ? `  (${p.check.passed}/${p.check.total})` : ''}</option>`).join('');
  const want = select || localStorage.plan;
  if (want && P.list.some(p => p.path === want)) s.value = want;
  if (s.value) openPlan(s.value);
}
$('#planSel').onchange = e => openPlan(e.target.value);
$('#modelSel').onchange = () => renderPlan();
$('#btnXl').onclick = () => { if (P.plan) location.href = '/api/download?path=' + encodeURIComponent(P.plan.path); };
$('#btnFolder').onclick = () => P.plan && api('/api/open_folder', {method: 'POST', body: JSON.stringify({path: P.plan.path})}).catch(e => toast(e.message));

async function openPlan(path) {
  localStorage.plan = path;
  $('#planHead').innerHTML = '<span class="muted">بيقرا الخطة...</span>'; $('#overview').innerHTML = ''; $('#dayTabs').innerHTML = ''; $('#dayView').innerHTML = '';
  try { P.plan = await api('/api/plan?path=' + encodeURIComponent(path)); }
  catch (e) { $('#planHead').innerHTML = `<div class="msg bad">${esc(e.message)}</div>`; P.plan = null; return; }
  const ms = $('#modelSel'), keep = ms.value;
  ms.innerHTML = '<option value="">All</option>' + P.plan.models.map(m => `<option>${esc(m)}</option>`).join('');
  if (P.plan.models.includes(keep)) ms.value = keep;
  if (!P.plan.days.includes(P.day)) P.day = P.plan.days[0];
  renderPlan();
}

function renderPlan() {
  const pl = P.plan; if (!pl) return;
  const M = $('#modelSel').value;
  const c = pl.check;
  let h = `<div><b>${esc(pl.title || pl.name)}</b></div>`;
  if (c.total) {
    const fails = c.items.filter(i => i.status === 'FAIL');
    h += `<details><summary>فحص الإصدار: <span class="badge ${fails.length ? 'bad' : 'ok'}">${c.passed}/${c.total} PASS</span> ${esc(c.verdict || '')}</summary><ul class="checks">` +
      c.items.map(i => `<li><span class="badge ${i.status === 'PASS' ? 'ok' : 'bad'}">${i.status}</span> ${i.n}. ${esc(i.text)}${i.detail.length ? '<div class="muted code" style="white-space:pre-wrap">' + esc(i.detail.join('\n')) + '</div>' : ''}</li>`).join('') + '</ul></details>';
  } else h += '<div class="muted">مفيش ملف فحص للخطة دي.</div>';
  if (pl.flags_path) h += `<div><a class="link" href="/api/download?path=${encodeURIComponent(pl.flags_path)}">⬇ ملاحظات الخطة (plan flags)</a></div>`;
  $('#planHead').innerHTML = h;

  // overview: complete sets per model per day
  const fin = pl.finished.filter(r => !M || r.model === M);
  const models = [...new Set(fin.map(r => r.model))];
  const get = (m, d) => fin.find(r => r.model === m && r.day === d);
  const rows = models.map(m => { const o = {model: m}; let t = 0; pl.days.forEach(d => { const x = get(m, d); o[d] = x ? x.sets : 0; t += o[d]; }); o.total = t; return o; });
  const tot = {model: 'الإجمالي', __cls: 'tot', total: 0}; pl.days.forEach(d => { tot[d] = rows.reduce((s, r) => s + r[d], 0); tot.total += tot[d]; });
  const sheets = {model: 'شيتات بودور (All)', __cls: 'tot'}; let st = 0;
  pl.days.forEach(d => { const t = (pl.issue[d] || []).find(x => x.machine === 'Total'); sheets[d] = t ? t.issue : ''; st += t ? t.issue : 0; }); sheets.total = st;
  $('#overview').innerHTML = `<h3>الأطقم الكاملة لكل موديل في كل يوم</h3><div class="tblwrap" dir="ltr">` + table(
    [{k: 'model', t: 'Model (BOM)', cls: 'code'}].concat(pl.days.map(d => ({k: d, t: d, cls: 'n', f: r => r[d] ? fmt(r[d]) : '<span class="muted">-</span>'}))).concat([{k: 'total', t: 'الإجمالي', cls: 'n'}]),
    rows.concat([tot, sheets])) + '</div>';

  $('#dayTabs').innerHTML = pl.days.map(d => `<button class="${d === P.day ? 'on' : ''}" data-d="${esc(d)}">${esc(d)}</button>`).join('');
  $('#dayTabs').querySelectorAll('button').forEach(b => b.onclick = () => { P.day = b.dataset.d; renderPlan(); });
  renderDay();
}

function renderDay() {
  const pl = P.plan, d = P.day, M = $('#modelSel').value;
  if (!d) { $('#dayView').innerHTML = ''; return; }
  const fin = pl.finished.filter(r => r.day === d && (!M || r.model === M));
  const ft = {model: 'Total', sets: 0, __cls: 'tot'}; ASSY.forEach(a => ft[a] = 0);
  fin.forEach(r => { ft.sets += r.sets; ASSY.forEach(a => ft[a] += r[a]); });
  const iss = pl.issue[d] || [];
  let h = `<div class="bar"><h3 style="margin:0">${esc(d)}</h3><span class="grow"></span>`;
  if (pl.day_excel) h += `<button id="btnDayXl">⬇ Excel اليوم ده بس</button>`;
  h += '</div><div class="two"><div><h3>اللي هيخلص النهارده (Finished today)</h3><div class="tblwrap" dir="ltr">' + table(
    [{k: 'model', t: 'Model (BOM)', cls: 'code'}, {k: 'sets', t: 'أطقم كاملة', cls: 'n'}].concat(ASSY.map(a => ({k: a, t: `${a} ${ASSY_AR[a]}`, cls: 'n', f: r => r[a] ? fmt(r[a]) : '<span class="muted">-</span>'}))),
    fin.concat(fin.length ? [ft] : [])) + '</div></div>';
  h += '<div><h3>الشيتات المطلوب صرفها (بودور، من عرض All)</h3><div class="tblwrap" dir="ltr">' + table(
    [{k: 'machine', t: 'Machine'}, {k: 'material', t: 'Material'}, {k: 'thk', t: 'Thk', cls: 'n'}, {k: 'size', t: 'Sheet size', cls: 'code'},
     {k: 'issue', t: 'شيتات للصرف', cls: 'n'}, {k: 'net', t: 'Net', cls: 'n'}],
    iss.map(r => r.machine === 'Total' ? Object.assign({__cls: 'tot'}, r) : r)) + '</div></div></div>';

  // parts of the day
  const B = pl.bodor.filter(r => r.Day === d && (!M || r['Model (BOM)'] === M));
  const rows = []; let key = null, sub = 0;
  const flush = () => { if (key !== null) rows.push({__cls: 'tot', Part: 'Subtotal sheets', Sheets: Math.round(sub * 100) / 100}); };
  for (const r of B) {
    const k = `${r.Machine} · ${r.Material} ${r['Thk (mm)']} mm · ${r['Sheet size']}`;
    if (k !== key) { flush(); key = k; sub = 0; rows.push({__blk: esc(k)}); }
    sub += (r.Sheets || 0); rows.push(r);
  }
  flush();
  h += `<h3>قطع البودور (${B.length} سطر)</h3><input type="search" id="partSearch" placeholder="بحث في القطع..."><div class="tblwrap" id="partTbl"></div>`;
  const PR = pl.profiles.filter(r => r.Day === d && (!M || r['Model (BOM)'] === M));
  const FN = pl.fins.filter(r => r.Day === d && (!M || r['Model (BOM)'] === M));
  if (PR.length) h += `<h3>هجستار / منشار (${PR.length})</h3><div class="tblwrap" dir="ltr">` + table(
    ['Machine', 'Model (BOM)', 'Assy', 'Part', 'Size', 'Units', 'Qty (pcs)', 'Note'].map(k => ({k, t: k, cls: ['Units', 'Qty (pcs)'].includes(k) ? 'n' : (k === 'Model (BOM)' || k === 'Size') ? 'code' : ''})), PR) + '</div>';
  if (FN.length) h += `<h3>ماكينة الفينز (${FN.length})</h3><div class="tblwrap" dir="ltr">` + table(
    ['Model (BOM)', 'Assy', 'Part', 'Size', 'Units', 'Panels'].map(k => ({k, t: k, cls: ['Units', 'Panels'].includes(k) ? 'n' : (k === 'Model (BOM)' || k === 'Size') ? 'code' : ''})), FN) + '</div>';
  $('#dayView').innerHTML = h;
  const pcols = [{k: 'Model (BOM)', t: 'Model (BOM)', cls: 'code'}, {k: 'MO', t: 'MO', cls: 'code', f: r => esc(String(r.MO ?? '').replace(/PF01\/MO\//g, '').split(/[\s,]+/).filter(Boolean).join(', '))}, {k: 'Assy', t: 'Assy'}, {k: 'Part', t: 'Part'},
    {k: 'Part size (mm)', t: 'Size', cls: 'code'}, {k: 'Units', t: 'Units', cls: 'n'}, {k: 'Qty (pcs)', t: 'Qty', cls: 'n'}, {k: 'Sheets', t: 'Sheets', cls: 'n'}, {k: 'Note', t: 'Note'}];
  const drawParts = () => {
    const q = ($('#partSearch').value || '').toLowerCase();
    const rr = q ? rows.filter(r => r.__blk || r.__cls || Object.values(r).some(v => String(v ?? '').toLowerCase().includes(q))) : rows;
    $('#partTbl').innerHTML = table(pcols, rr);
  };
  $('#partSearch').oninput = drawParts; drawParts();
  const bx = $('#btnDayXl');
  if (bx) bx.onclick = async () => {
    bx.disabled = true; bx.textContent = '... بيجهز شيت اليوم (Excel)';
    try {
      const r = await fetch(`/api/day_excel?path=${encodeURIComponent(pl.path)}&day=${encodeURIComponent(d)}`);
      if (!r.ok) throw new Error((await r.json()).error);
      const b = await r.blob(), a = document.createElement('a');
      a.href = URL.createObjectURL(b); a.download = pl.name.replace(/\.xlsx$/, '') + '_' + d.replace(' ', '_') + '.xlsx'; a.click();
    } catch (e) { toast(e.message, 6000); }
    bx.disabled = false; bx.textContent = '⬇ Excel اليوم ده بس';
  };
}

/* ====================== NEW PLAN ====================== */
const N = {pv: null, first: [], polling: false};
function nextWorkDay() { const d = new Date(); d.setDate(d.getDate() + 1); if (d.getDay() === 5) d.setDate(d.getDate() + 1); return d.toISOString().slice(0, 10); }
$('#optStart').value = nextWorkDay();
async function loadDemand(sel) {
  const L = await api('/api/demand');
  const s = $('#demSel'), cur = sel || s.value;
  s.innerHTML = '<option value="">-</option>' + L.map(x => `<option value="${esc(x.id)}">${esc(x.name)}  ·  ${esc(x.received.replace('_', ' '))}</option>`).join('');
  if (cur) { s.value = cur; }
}
$('#upl').onchange = async e => {
  const f = e.target.files[0]; if (!f) return;
  try {
    const r = await api('/api/demand/upload', {method: 'POST', headers: {'X-Filename': encodeURIComponent(f.name)}, body: await f.arrayBuffer()});
    await loadDemand(r.id); previewDemand(r.id);
  } catch (err) { toast(err.message, 6000); }
  e.target.value = '';
};
$('#demSel').onchange = e => e.target.value ? previewDemand(e.target.value) : ($('#demPreview').innerHTML = '', $('#optCard').hidden = true);

async function previewDemand(id) {
  $('#demPreview').innerHTML = '<span class="muted">بيقرا الملف...</span>';
  let pv; try { pv = await api('/api/demand/preview?id=' + encodeURIComponent(id)); } catch (e) { $('#demPreview').innerHTML = `<div class="msg bad">${esc(e.message)}</div>`; return; }
  N.pv = pv; N.id = id;
  let h = (pv.errors || []).map(x => `<div class="msg bad">${esc(x)}</div>`).join('') + (pv.warnings || []).map(x => `<div class="msg warn">${esc(x)}</div>`).join('');
  if (pv.rows) {
    const tot = {model: 'الإجمالي', so: '', sets: pv.total_sets, __cls: 'tot', ...pv.totals};
    h += `<div class="kpis"><div class="kpi"><span class="muted">موديلات</span><b>${pv.rows.filter(r => r.sets).length}</b></div><div class="kpi"><span class="muted">أطقم مفتوحة</span><b>${pv.total_sets}</b></div>` +
      ['CF', 'TC', 'TN', 'CB'].map(a => `<div class="kpi"><span class="muted">${a} ${ASSY_AR[a]}</span><b>${pv.totals[a]}</b></div>`).join('') + '</div>';
    h += '<div class="tblwrap" dir="ltr">' + table([{k: 'model', t: 'Bom', cls: 'code'}, {k: 'so', t: 'SO', cls: 'code'}].concat(['CF', 'TC', 'TN', 'CB'].map(a => ({k: a, t: a, cls: 'n', f: r => r[a] ? fmt(r[a]) : '<span class="muted">-</span>'})))
      .concat([{k: 'sets', t: 'أطقم', cls: 'n'}, {k: 'status', t: 'حالة المكتبة', f: r => r.in_library === false ? '<span class="badge bad">مش في المكتبة</span>' : esc((r.status || '').split(' - ')[0])}]), pv.rows.concat([tot])) + '</div>';
  }
  $('#demPreview').innerHTML = h;
  $('#optCard').hidden = !pv.ok;
  if (pv.ok) { N.first = pv.default_first.slice(); drawFirst(); }
}
function drawFirst() {
  const all = N.pv.rows.filter(r => r.sets > 0).map(r => r.model);
  $('#firstList').innerHTML = N.first.map((m, i) => `<span class="chip" data-m="${esc(m)}">${i + 1}. ${esc(m)} ✕</span>`).join('') || '<span class="muted">مفيش: بترتيب الملف</span>';
  $('#otherList').innerHTML = all.filter(m => !N.first.includes(m)).map(m => `<span class="chip" data-m="${esc(m)}">+ ${esc(m)}</span>`).join('');
  $('#firstList').querySelectorAll('.chip').forEach(c => c.onclick = () => { N.first = N.first.filter(x => x !== c.dataset.m); drawFirst(); });
  $('#otherList').querySelectorAll('.chip').forEach(c => c.onclick = () => { N.first.push(c.dataset.m); drawFirst(); });
  estimate();
}
function mode() { return document.querySelector('input[name=mode]:checked').value; }
function estimate() {
  if (!N.pv) return;
  const s = new Date($('#optStart').value + 'T00:00');
  let t = '';
  if (s.getDay() === 5) t = '<span class="badge bad">أول يوم جمعة (إجازة)</span> ';
  if (mode() === 'sets') {
    const per = +$('#optSets').value || 30, n = Math.ceil(N.pv.total_sets / per);
    const days = []; const d = new Date(s); while (days.length < n) { if (d.getDay() !== 5) days.push(new Date(d)); d.setDate(d.getDate() + 1); }
    const f = x => x.toLocaleDateString('en-GB', {weekday: 'short', day: '2-digit', month: 'short'});
    t += `${N.pv.total_sets} طقم ÷ ${per} في اليوم = ${n} يوم شغل (${days.length ? f(days[0]) + ' لحد ' + f(days[days.length - 1]) : ''})، الجمعة إجازة.`;
  } else t += `الأيام بتتقفل لما شيتات البودور توصل حوالي ${+$('#optSheets').value || 90} شيت، فعدد الأطقم في اليوم بيختلف.`;
  t += $('#optNest').checked ? ' مع نستنج: البناء ممكن ياخد وقت طويل.' : ' من غير نستنج: البناء حوالي دقيقة أو اتنين.';
  $('#estimate').innerHTML = t;
}
['#optStart', '#optSets', '#optSheets', '#optNest'].forEach(s => $(s).addEventListener('input', estimate));
document.querySelectorAll('input[name=mode]').forEach(r => r.onchange = estimate);

$('#btnRun').onclick = async () => {
  if (!N.pv || !N.pv.ok) return;
  const body = {demand_id: N.id, mode: mode(), per_day: mode() === 'sets' ? +$('#optSets').value : +$('#optSheets').value,
    start_date: $('#optStart').value, first: N.first, nesting: $('#optNest').checked};
  $('#btnRun').disabled = true;
  try { await api('/api/run/start', {method: 'POST', body: JSON.stringify(body)}); toast('البناء بدأ'); pollRun(true); }
  catch (e) { toast(e.message, 7000); $('#btnRun').disabled = false; }
};

async function pollRun(force) {
  if (N.polling && !force) return;
  N.polling = true;
  let st; try { st = await api('/api/run/status'); } catch (e) { N.polling = false; return; }
  const last = st.runs[0];
  $('#runsTbl').innerHTML = st.runs.length ? '<div class="tblwrap">' + table([
    {k: 'created_at', t: 'الوقت', cls: 'code', f: r => esc(r.created_at.replace('T', ' '))}, {k: 'demand_file', t: 'ملف الطلب'},
    {k: 'mode', t: 'الطريقة', f: r => r.mode === 'sets' ? `${r.per_day} طقم/يوم` : `~${r.per_day} شيت/يوم`}, {k: 'start_date', t: 'من', cls: 'code'},
    {k: 'nesting', t: 'نستنج', f: r => r.nesting === 'yes' ? 'أيوه' : 'لأ'},
    {k: 'status', t: 'الحالة', f: r => `<span class="badge ${r.status === 'done' ? 'ok' : r.status === 'failed' ? 'bad' : 'warn'}">${r.status === 'done' ? 'خلصت' : r.status === 'failed' ? 'فشلت' : 'شغالة'}</span>${r.seconds ? ` <span class="muted">${r.seconds} ث</span>` : ''}`},
    {k: 'release', t: 'فحص الإصدار', f: r => r.release ? `<span class="badge ${r.release.includes('OK') ? 'ok' : 'bad'}">${esc(r.release)}</span>` : ''},
    {k: 'excel', t: '', f: r => r.excel ? `<a class="link" data-open="${esc(r.excel)}">افتح الخطة</a>` : ''}], st.runs) + '</div>' : '<span class="muted">لسه مفيش.</span>';
  $('#runsTbl').querySelectorAll('[data-open]').forEach(a => a.onclick = () => { showTab('plans'); loadPlans(a.dataset.open); });
  if (st.run_id) {
    $('#runCard').hidden = false;
    const me = st.runs.find(r => r.run_id === st.run_id) || {};
    $('#runState').innerHTML = st.running ? '<div class="msg warn">⏳ بيبني الخطة... (سيب الصفحة، هتتحدث لوحدها)</div>' :
      me.status === 'done' ? `<div class="msg ok">✓ الخطة خلصت. <a class="link" data-open="${esc(me.excel)}">افتح الخطة</a></div>` :
      `<div class="msg bad">✕ البناء وقف (exit ${esc(me.exit_code)}). شوف السجل تحت.</div>`;
    $('#runState').querySelectorAll('[data-open]').forEach(a => a.onclick = () => { showTab('plans'); loadPlans(a.dataset.open); });
    const lg = $('#runLog'); const atEnd = lg.scrollTop + lg.clientHeight >= lg.scrollHeight - 20;
    lg.textContent = st.log; if (atEnd) lg.scrollTop = lg.scrollHeight;
  }
  $('#btnRun').disabled = st.running;
  if (st.running) setTimeout(() => pollRun(true), 2000);
  else { N.polling = false; if (force && last && last.status === 'done') loadPlans(); }
}

/* ====================== LIBRARY ====================== */
const LIB = {loaded: false, t: null, models: []};
async function libInit() {
  LIB.loaded = true;
  const T = await api('/api/tables');
  let h = '', g = null;
  for (const t of T) { if (t.group !== g) { g = t.group; h += `<div class="g">${esc(g)}</div>`; } h += `<button data-id="${t.id}">${esc(t.title)}</button>`; }
  $('#libList').innerHTML = h;
  $('#libList').querySelectorAll('button').forEach(b => b.onclick = () => libOpen(b.dataset.id));
  const m = await api('/api/table?id=models'); LIB.models = m.rows.map(r => r.model_id);
  $('#libModel').innerHTML = '<option value="">الكل</option>' + LIB.models.map(x => `<option>${esc(x)}</option>`).join('');
  libOpen('models');
}
$('#libSearch').oninput = () => libDraw();
$('#libModel').onchange = () => libDraw();
async function libOpen(id) {
  $('#libList').querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.id === id));
  $('#libTbl').innerHTML = '<span class="muted">...</span>';
  LIB.t = await api('/api/table?id=' + id); libDraw();
}
function libDraw() {
  const t = LIB.t; if (!t) return;
  const q = $('#libSearch').value.toLowerCase(), m = $('#libModel').value;
  const mcol = t.columns.find(c => c === 'model_id' || c === 'BOM (model)');
  let rows = t.rows;
  if (m && mcol) rows = rows.filter(r => r[mcol] === m);
  if (q) rows = rows.filter(r => Object.values(r).some(v => String(v ?? '').toLowerCase().includes(q)));
  $('#libTitle').textContent = t.title;
  $('#libInfo').innerHTML = `<span class="code">${esc(t.path)}</span> · ${rows.length} من ${t.rows.length} سطر · قراية بس` + (rows.length > 1000 ? ' · ظاهر أول 1000' : '') + (t.id === 'models' ? ' · اضغط على الموديل يطلعلك قطعه' : '');
  const cols = t.columns.map(c => ({k: c, t: c, f: r => {
    const v = r[c] ?? '';
    if (t.id === 'models' && c === 'model_id') return `<a class="link code" data-m="${esc(v)}">${esc(v)}</a>`;
    return /^[\w.\-/ ]+$/.test(v) && v.length < 40 ? `<span class="code">${esc(v)}</span>` : esc(v);
  }}));
  $('#libTbl').innerHTML = table(cols, rows.slice(0, 1000));
  $('#libTbl').querySelectorAll('[data-m]').forEach(a => a.onclick = () => { $('#libModel').value = a.dataset.m; $('#libSearch').value = ''; libOpen('parts'); });
}

/* ---------------- start ---------------- */
showTab(localStorage.tab || 'plans');
loadPlans().catch(e => toast(e.message));
