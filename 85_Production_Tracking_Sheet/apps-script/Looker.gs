// ---------- Looker Studio data (Beda 09-12, thread 'Build production report in Looker Studio') ----------
// Flat tables for the Looker Studio report. Every number comes from the same engine run as the report tabs
// (ENG.computeAll, one run per recorded day x shift), so the report shows the sheet's numbers; nothing is recounted here
// except plain sums of engine values. The tables go to a separate spreadsheet ('ATC Looker Data', id in the script
// property lsDataId) so the working sheet carries no extra load. Every global here starts with ls (one global scope
// with Code / Report / Excel.gs). Shift 'Day + Night' rows are the whole day, so a Looker shift filter with one value
// picked always gives the sheet's figure (no row is counted twice inside one shift value).
var LS_SHIFTS = [['Day + Night', 'Shift: Day + Night'], ['Day', 'Shift: Day'], ['Night', 'Shift: Night']];
var LS_GROUP = { TX: 'Transformers', USS: 'LV panels', PSS: 'LV panels', LV: 'LV panels', MB: 'Meter boxes' };
var LS_LINES = ['Transformers', 'LV panels', 'Meter boxes'];
var LS_STAGES = ['Cutting', 'Bending', 'Welding', 'Painting', 'Delivery'];
var LS_PCS = ['Cutting', 'Bending', 'Welding', 'Painting'];
var LS_FROM = 46327; // 01-11-2026: MTR lines before the first plan month are left out
var LS_HEAD = {
  'LS Lines': ['Date', 'Shift', 'Line', 'Planned', 'Done', 'Remaining', 'Achievement units', 'MOs', 'Open MOs', 'Delayed MOs', 'Completed MOs', 'In progress MOs',
    'Finished by record', 'Target per day', 'Done at start', 'Supplied no painting record'],
  'LS MO': ['Date', 'Report day', 'Shift', 'Line', 'Product line', 'MO', 'SOI', 'SO', 'kVA', 'FG', 'BoM', 'Plan month', 'Planned', 'Done', 'Remaining', 'Achievement units',
    'Done at start', 'Opening', 'Finished by record', 'Supplied no painting record', 'Status', 'MO count', 'Open', 'Delayed', 'Completed', 'In progress',
    'Cut units', 'Bent units', 'Welded units', 'Painted units', 'Delivered units', 'Due', 'Days late', 'Why late', 'Still open', 'Expected delivery',
    'Delay reason', 'Action to recover', 'MO key'],
  'LS Comp': ['Date', 'Report day', 'Line', 'Product line', 'MO', 'SOI', 'FG', 'BoM', 'Plan month', 'Component', 'Stage', 'Stage no', 'Required', 'Done', 'Left', 'MO key'],
  'LS Dept': ['Date', 'Report day', 'Shift', 'Line', 'Stage', 'Stage no', 'Component', 'Units', 'Pcs', 'Target per day', 'Units vs target', 'Target counted'],
  'LS Records': ['Date', 'Report day', 'Shift', 'Paper shift', 'Stage', 'Machine', 'Line', 'Product line', 'FG', 'BoM', 'MO', 'kVA', 'Component', 'Parts #', 'Parts',
    'Qty', 'Pieces', 'Counted', 'Check', 'Pcs cut', 'Pcs bent', 'Pcs welded', 'Pcs painted', 'Pcs weld steps', 'Log row'],
  'LS Attendance': ['Date', 'Report day', 'Shift', 'Paper shift', 'Department', 'Area', 'Total', 'Present', 'Absent', 'Vacation', 'Rental', 'Overtime', 'Leadman', 'Source'],
  'LS MTR': ['Date', 'Report day', 'Shift', 'MTR', 'SOI', 'BoM', 'Item', 'Component', 'Part code', 'Qty', 'Plan month', 'Status'],
  'LS Week': ['Date', 'Report day', 'Shift', 'Week', 'SOI', 'MO', 'BoM', 'Core Frame supplied', 'Core Frame due', 'Top Cover supplied', 'Top Cover due', 'Tank supplied', 'Tank due',
    'Cable Box supplied', 'Cable Box due', 'Gap', 'Status', 'Due in week'],
  'LS Info': ['Field', 'Value']
};

function lsNum_(v) { return typeof v === 'number' && isFinite(v) ? v : 0; }
function lsStr_(v) { return v === null || v === undefined ? '' : String(v); }
function lsLink_(v) { // the text a report cell shows: '=HYPERLINK("#gid=..","21 units + 54 pcs")' -> '21 units + 54 pcs'
  if (typeof v !== 'string' || v.indexOf('=HYPERLINK(') !== 0) return v;
  var m = /,\s*"((?:[^"]|"")*)"\)$/.exec(v); return m ? m[1].replace(/""/g, '"') : v;
}
function lsCell_(v) { // a department table cell -> { u: units, p: pcs } | null (n/a or blank)
  v = lsLink_(v);
  if (typeof v === 'number') return { u: v, p: 0 };
  var s = lsStr_(v).trim(); if (s === '' || s === '-' || s === '—') return null;
  var u = /([\d,]+)\s*units?\b/.exec(s), p = /([\d,]+)\s*pcs\b/.exec(s);
  if (!u && !p) { var n = Number(s.replace(/,/g, '')); return isFinite(n) ? { u: n, p: 0 } : null; }
  return { u: u ? Number(u[1].replace(/,/g, '')) : 0, p: p ? Number(p[1].replace(/,/g, '')) : 0 };
}
// The 'Report day' picker value of a day: the newest recorded day is always 'Latest day' (so the report opens on it),
// older days show their date ('Mon 07-12-2026'). MTR lines on days with no Log record get their date too.
var LS_WD = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
function lsDayLabel_(d, newest) {
  if (d === newest) return 'Latest day';
  var t = new Date(Date.UTC(1899, 11, 30) + Math.round(d) * 86400000), p = function (n) { return (n < 10 ? '0' : '') + n; };
  return LS_WD[t.getUTCDay()] + ' ' + p(t.getUTCDate()) + '-' + p(t.getUTCMonth() + 1) + '-' + t.getUTCFullYear();
}
function lsDmy_(s) { var m = /^(\d{2})-(\d{2})-(\d{4})$/.exec(lsStr_(s)); return m ? [+m[3], +m[2], +m[1]] : null; }

// The tables of the given days. E = ENG, inp = readInputs_ result, days = day serials, toDate(serial | [y, m, d]) -> the
// value written for a date (Apps Script: a Date; Node tests: the serial / text); opt.mtr: add the MTR lines (not per
// day). Returns { tab: rows (header first) }.
function lsTables_(E, inp, days, toDate, opt) {
  var T = {}; Object.keys(LS_HEAD).forEach(function (k) { T[k] = [LS_HEAD[k].slice()]; });
  var x = {}; for (var k in inp) x[k] = inp[k];
  var lists = inp.lists || [], area = {}, mtrPart = {};
  for (var i = 1; i < lists.length; i++) {
    if (lsStr_(lists[i][28]) !== '') area[lsStr_(lists[i][28]).toLowerCase()] = lsStr_(lists[i][29]);
    if (lsStr_(lists[i][25]) !== '') mtrPart[lsStr_(lists[i][25]).trim().toLowerCase()] = lsStr_(lists[i][26]);
  }
  var dayOf = {}; days.forEach(function (d) { dayOf[d] = 1; });
  function dt(d) { return toDate(d); }
  days.slice().sort(function (a, b) { return a - b; }).forEach(function (d) {
    LS_SHIFTS.forEach(function (sh) {
      x.rd = d; x.shift = sh[1];
      var o = E.computeAll(x), S = sh[0], raw = o.dash.raw, whole = S === 'Day + Night';
      // 1. lines: the Dashboard's plan numbers (all MOs) + finished by record vs the line's target
      raw.lines.forEach(function (L, li) {
        if (L.none) return;
        T['LS Lines'].push([dt(d), S, LS_LINES[li], L.req, L.dn, L.left, L.ach, L.nMO, L.open, L.del, L.done, L.prog, L.mk, lsNum_(L.tg), L.st, L.sup]);
      });
      // 2. MOs: one row per plan MO (Planned > 0) as it stands at the end of the day; delay detail from the Delayed MOs tab
      var del = {};
      (o.dl.rows || []).forEach(function (r) { if (/^d$/i.test(lsStr_(r[0])) && lsStr_(r[16]) !== '') del[lsStr_(r[16]).toLowerCase()] = r; });
      o.lsx.orders.forEach(function (m) {
        if (!(lsNum_(m.AS) > 0)) return;
        var r = del[m.AP.toLowerCase()], due = r ? lsDmy_(r[7]) : null, exp = r ? lsDmy_(r[13]) : null;
        T['LS MO'].push([dt(d), '', S, LS_GROUP[m.line] || m.line, m.line, m.mo, m.soi, m.so, m.kva, m.fg, m.bom, m.mon, m.AS, lsNum_(m.AW), lsNum_(m.BI), lsNum_(m.BGq),
          lsNum_(m.AWs), lsNum_(m.AW0), lsNum_(S === 'Day' ? m.AX : (S === 'Night' ? m.AY : m.AZ)), S === 'Night' ? 0 : lsNum_(m.AZm), m.BF, 1,
          m.BF !== 'Completed' ? 1 : 0, m.BF === 'Delayed' ? 1 : 0, m.BF === 'Completed' ? 1 : 0, m.BF === 'In Progress' ? 1 : 0,
          lsNum_(m.st.Cutting), lsNum_(m.st.Bending), lsNum_(m.st.Welding), lsNum_(m.st.Painting), m.line === 'TX' ? lsNum_(m.st.Delivery) : '',
          due ? dt(due) : '', r ? lsNum_(r[8]) : '', r ? lsStr_(r[11]) : '', r ? lsStr_(r[12]) : '', exp ? dt(exp) : '', r ? lsStr_(r[14]) : '', r ? lsStr_(r[15]) : '', m.key]);
      });
      // 3. department tables of the Daily Report: units + pieces shown per line x stage x component, vs the target per day
      // (engine values, lsx.dept; Achieved of a stage row = sum of 'Units vs target' / sum of 'Target counted')
      (o.lsx.dept || []).forEach(function (c) {
        var sNo = c[1] === 'Shot Blasting' ? 3.5 : (c[1] === 'Pressing' ? 1.5 : LS_STAGES.indexOf(c[1]) + 1);
        T['LS Dept'].push([dt(d), '', S, c[0], c[1], sNo, c[2] === 'Core' ? 'Core Frame' : c[2], c[3], c[4], c[5], Math.min(c[3], c[5] || c[3]), c[5]]);
      });
      // 4. week plan vs supplied (MTR tab): the weekly sheet in force on the day, one row per SOI + BoM
      var wk = '';
      (o.mtr.rows || []).forEach(function (r) {
        var tg = lsStr_(r[0]);
        if (tg === 'S') { var w = /WEEK (\d+)/.exec(lsStr_(r[1])); if (w) wk = 'W' + w[1]; return; }
        if (!/^g$/i.test(tg) || !wk) return;
        var sd = [3, 4, 5, 6].map(function (j) { var m = /^(\d+)\s*\/\s*(\d+)$/.exec(lsStr_(r[j]).trim()); return m ? [+m[1], +m[2]] : ['', '']; });
        T['LS Week'].push([dt(d), '', S, wk, lsStr_(r[1]), lsStr_(r[2]), lsStr_(r[3]), sd[0][0], sd[0][1], sd[1][0], sd[1][1], sd[2][0], sd[2][1], sd[3][0], sd[3][1], lsNum_(r[8]), lsStr_(r[9]), lsStr_(r[10])]);
      });
      // 5. components x stages (whole day only: to-date figures, no shift)
      if (whole) {
        var ord = {}; o.lsx.orders.forEach(function (m) { ord[m.key.toLowerCase()] = m; });
        (o._calc || []).forEach(function (c) {
          if (typeof c.I !== 'number' || !(c.I > 0)) return;
          var m = ord[lsStr_(c.A).toLowerCase()] || {}, R = lsNum_(c.R);
          T['LS Comp'].push([dt(d), '', LS_GROUP[c.B] || c.B, c.B, m.mo || '', m.soi || '', m.fg || lsStr_(c.E), m.bom || '', m.mon || '', lsStr_(c.G), lsStr_(c.F),
            LS_STAGES.indexOf(lsStr_(c.F)) + 1, c.I, R, Math.max(0, c.I - R), lsStr_(c.A)]);
        });
      }
      // 6. the Log rows of the day (paper notes left out, D199); pieces per stage counted as the Dashboard tiles count them
      (inp.log || []).forEach(function (r, i) {
        if (r[0] !== d || (!whole && lsStr_(r[1]) !== S)) return;
        var rc = o.lsx.recs[i], ok = rc[3] === 1, q = typeof r[6] === 'number' ? r[6] : 0, pcs = q * rc[7], line = lsStr_(o.logIJ[i][1]);
        var st = lsStr_(r[2]), p = { Cutting: 0, Bending: 0, Welding: 0, Painting: 0, steps: 0 };
        if (ok && typeof r[6] === 'number' && !rc[6]) {
          if (rc[5]) p.steps = pcs; // an earlier meter-box weld step: not a finished weld
          else {
            var s = LS_PCS.indexOf(st) >= 0 ? st : (rc[4] === 'Welding' && /grind/i.test(st) ? 'Welding' : '');
            if (line === 'TX' && s === 'Cutting') { p.Cutting = pcs; p.Bending = pcs; } // TX bending = cutting (D148)
            else if (s && !(line === 'TX' && s === 'Bending')) p[s] = pcs;
          }
        }
        T['LS Records'].push([dt(d), '', S, lsStr_(r[1]), st, lsStr_(r[3]), LS_GROUP[line] || '', line, lsStr_(r[4]), lsStr_(r[10]), rc[0], rc[1], lsStr_(r[5]), lsStr_(r[8]), rc[2],
          q, pcs, ok ? 1 : 0, lsStr_(o.logIJ[i][0]), p.Cutting, p.Bending, p.Welding, p.Painting, p.steps, i + 2]);
      });
      // 7. attendance rows of the day (carried and fixed-crew rows marked by their source)
      (inp.att || []).forEach(function (r) {
        if (r[0] !== d || (!whole && lsStr_(r[1]) !== S)) return;
        var v = [3, 4, 5, 6, 7, 8].map(function (j) { return lsNum_(r[j]); }), nt = lsStr_(r[9]).toLowerCase();
        var a = area[lsStr_(r[2]).toLowerCase()] || '';
        T['LS Attendance'].push([dt(d), '', S, lsStr_(r[1]), lsStr_(r[2]), a === 'TR' ? 'Transformers' : (a === 'LV' ? 'LV panels / Meter boxes' : ''), v[0] + v[1] + v[2]].concat(v,
          [/forklift_fixed|fixed crew/.test(nt) ? 'Fixed crew' : (/carried/.test(nt) ? 'Carried' : 'Paper')]));
      });
    });
  });
  // 8. MTR supply lines (no shift on the MTR: the same lines under every shift value, as the Dashboard tile shows them)
  if (opt && opt.mtr) (inp.mtr || []).forEach(function (m) {
    if (typeof m[0] !== 'number' || m[0] < LS_FROM || typeof m[7] !== 'number') return;
    var comp = mtrPart[lsStr_(m[4]).trim().toLowerCase()] || '';
    LS_SHIFTS.forEach(function (sh) { T['LS MTR'].push([dt(m[0]), '', sh[0], lsStr_(m[6]), lsStr_(m[2]).trim(), lsStr_(m[3]), lsStr_(m[4]), comp, lsStr_(m[5]), m[7], lsStr_(m[1]), lsStr_(m[8])]); });
  });
  return T;
}

// Fill the 'Report day' column of every table from its Date (serialOf: the cell -> day serial); newest = newest recorded day
function lsLabelAll_(T, newest, serialOf) {
  Object.keys(T).forEach(function (k) { if (T[k][0][1] !== 'Report day') return; for (var i = 1; i < T[k].length; i++) T[k][i][1] = lsDayLabel_(serialOf(T[k][i][0]), newest); });
}
// The consistency check: the tables against the engine's own report figures, per day x shift. Returns a list of
// differences (empty = OK). raws[d + '|' + shift] = the dash.raw of that run (kept by lsTables_ callers when testing).
function lsCheck_(T) {
  var bad = [], H = function (t) { var h = {}; T[t][0].forEach(function (c, j) { h[c] = j; }); return h; };
  function key(r, h) { return String(r[h.Date] && r[h.Date].getTime ? r[h.Date].getTime() : r[h.Date]) + '|' + r[h.Shift]; }
  // 1. MOs add up to the lines (Planned, Done, Remaining, Achievement, Finished, MO counts, supplied)
  var hl = H('LS Lines'), hm = H('LS MO'), sum = {};
  var pairs = [['Planned', 'Planned'], ['Done', 'Done'], ['Remaining', 'Remaining'], ['Achievement units', 'Achievement units'], ['MOs', 'MO count'], ['Open MOs', 'Open'],
    ['Delayed MOs', 'Delayed'], ['Completed MOs', 'Completed'], ['In progress MOs', 'In progress'], ['Finished by record', 'Finished by record'], ['Done at start', 'Done at start'],
    ['Supplied no painting record', 'Supplied no painting record']];
  T['LS MO'].slice(1).forEach(function (r) { var k = key(r, hm) + '|' + r[hm.Line]; var s = sum[k] = sum[k] || {}; pairs.forEach(function (p) { s[p[1]] = (s[p[1]] || 0) + lsNum_(r[hm[p[1]]]); }); });
  T['LS Lines'].slice(1).forEach(function (r) {
    var k = key(r, hl) + '|' + r[hl.Line], s = sum[k] || {};
    pairs.forEach(function (p) { if (Math.abs(lsNum_(r[hl[p[0]]]) - (s[p[1]] || 0)) > 1e-6) bad.push('LS MO vs LS Lines ' + k + ' ' + p[0] + ': ' + r[hl[p[0]]] + ' vs ' + s[p[1]]); });
  });
  // 2. department tables: Achieved recomputed from the rows = the engine's text (checked by the caller with the source)
  return bad;
}

// ---------- Apps Script side: write the tables to the data spreadsheet ----------
function lsToDate_(v) { // a day serial or [y, m, d] -> a Date at local midnight (script time zone)
  if (Object.prototype.toString.call(v) === '[object Array]') return new Date(v[0], v[1] - 1, v[2]);
  var t = new Date(Date.UTC(1899, 11, 30) + Math.round(v) * 86400000); return new Date(t.getUTCFullYear(), t.getUTCMonth(), t.getUTCDate());
}
function lsBook_() {
  var p = PropertiesService.getDocumentProperties(), id = p.getProperty('lsDataId'), b = null;
  if (id) try { b = SpreadsheetApp.openById(id); } catch (e) { b = null; }
  if (!b) { b = SpreadsheetApp.create('ATC Looker Data'); p.setProperty('lsDataId', b.getId()); }
  return b;
}
// Refresh the data spreadsheet. The newest LS_ALWAYS recorded days are recomputed every run; older days are recomputed
// oldest-refresh first while the time budget lasts (a past day rarely changes), the rest keep their rows from the last
// run. Returns a short summary (days recomputed, rows per tab, check, seconds).
var LS_ALWAYS = 3, LS_BUDGET = 240000;
function lsRefresh_(budgetMs) {
  var t0 = Date.now(), budget = budgetMs || LS_BUDGET, ss = ss_(), inp = readInputs_(ss), days = ENG.logDays(inp, null), b = lsBook_();
  var props = PropertiesService.getDocumentProperties(), seen = JSON.parse(props.getProperty('lsSeen') || '{}');
  var order = days.slice(0, LS_ALWAYS).concat(days.slice(LS_ALWAYS).sort(function (x, y) { return (seen[x] || 0) - (seen[y] || 0); }));
  var T = lsTables_(ENG, inp, [], lsToDate_, { mtr: true }), done = {}, per = 0;
  for (var i = 0; i < order.length; i++) {
    var t1 = Date.now(); if (i >= LS_ALWAYS && t1 - t0 + per > budget) break;
    var D = lsTables_(ENG, inp, [order[i]], lsToDate_);
    Object.keys(D).forEach(function (k) { if (k !== 'LS MTR' && k !== 'LS Info') T[k] = T[k].concat(D[k].slice(1)); });
    done[order[i]] = 1; seen[order[i]] = Date.now(); per = Math.max(per, Date.now() - t1);
  }
  // keep the rows of the days not recomputed this run (and drop days no longer recorded)
  var live = {}; days.forEach(function (d) { live[lsToDate_(d).getTime()] = 1; });
  Object.keys(T).forEach(function (name) {
    if (name === 'LS MTR' || name === 'LS Info') return;
    var sh = b.getSheetByName(name); if (!sh || sh.getLastRow() < 2) return;
    var w = T[name][0].length, head = sh.getRange(1, 1, 1, w).getValues()[0];
    if (head.join('|') !== T[name][0].join('|')) return; // the columns changed: old rows do not fit (every day is recomputed when the budget allows)
    var old = sh.getRange(2, 1, sh.getLastRow() - 1, w).getValues();
    old.forEach(function (r) { var t = r[0] && r[0].getTime ? r[0].getTime() : null; if (t !== null && live[t] && !done[lsSerial_(r[0])]) T[name].push(r); });
  });
  Object.keys(T).forEach(function (name) { if (name !== 'LS Info') T[name] = [T[name][0]].concat(T[name].slice(1).sort(function (x, y) { return (x[0].getTime ? x[0].getTime() : 0) - (y[0].getTime ? y[0].getTime() : 0); })); });
  if (days.length) lsLabelAll_(T, days[0], function (v) { return v && v.getTime ? lsSerial_(v) : v; });
  var bad = lsCheck_(T), out = [];
  T['LS Info'].push(['Engine version', ENG.VER], ['Days', days.length], ['Days recomputed this run', Object.keys(done).length], ['Check', bad.length ? 'FAIL: ' + bad.slice(0, 5).join(' | ') : 'OK'],
    ['Updated', Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'yyyy-MM-dd HH:mm')]);
  T['LS Info'] = T['LS Info'].map(function (r) { return [r[0], "'" + r[1]]; }); // text, so a number is never shown as a date
  Object.keys(T).forEach(function (name) {
    var rows = T[name], w = rows[0].length, sh = b.getSheetByName(name) || b.insertSheet(name);
    if (sh.getMaxColumns() < w) sh.insertColumnsAfter(sh.getMaxColumns(), w - sh.getMaxColumns());
    if (sh.getMaxRows() < rows.length + 1) sh.insertRowsAfter(sh.getMaxRows(), rows.length + 1 - sh.getMaxRows());
    sh.getRange(1, 1, sh.getMaxRows(), sh.getMaxColumns()).clearContent();
    sh.getRange(1, 1, rows.length, w).setValues(rows);
    if (sh.getMaxRows() > rows.length + 1) sh.deleteRows(rows.length + 2, sh.getMaxRows() - rows.length - 1);
    sh.setFrozenRows(1);
    out.push(name + ' ' + (rows.length - 1));
  });
  var s1 = b.getSheetByName('Sheet1'); if (s1 && b.getSheets().length > 1) b.deleteSheet(s1);
  props.setProperty('lsSeen', JSON.stringify(seen));
  return b.getId() + ' | ' + Object.keys(done).length + ' of ' + days.length + ' days | ' + out.join(', ') + ' | check ' + (bad.length ? 'FAIL ' + bad.length : 'OK') + ' | ' + Math.round((Date.now() - t0) / 1000) + ' s';
}
function lsSerial_(dt) { return Math.round((Date.UTC(dt.getFullYear(), dt.getMonth(), dt.getDate()) - Date.UTC(1899, 11, 30)) / 86400000); }
function remoteLsRefresh() { return lsRefresh_(); } // remote run (gscript.py run) and the hourly trigger
function lsHourly() { lsRefresh_(); }
// The hourly refresh trigger (Looker Studio reads the data spreadsheet; its own cache is set to 15 minutes)
function remoteLsTrigger() {
  ScriptApp.getProjectTriggers().forEach(function (t) { if (t.getHandlerFunction() === 'lsHourly') ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('lsHourly').timeBased().everyHours(1).create();
  return 'lsHourly every hour';
}

function remoteLsInfo() { // test hook: the data spreadsheet's id, tabs (gid, rows) and info rows
  var b = lsBook_(); return JSON.stringify({ id: b.getId(), url: b.getUrl(), tabs: b.getSheets().map(function (s) { return [s.getName(), s.getSheetId(), s.getLastRow()]; }),
    info: (b.getSheetByName('LS Info') || { getDataRange: function () { return { getValues: function () { return []; } }; } }).getDataRange().getValues() });
}
if (typeof module !== 'undefined') module.exports = { lsLabelAll_: lsLabelAll_, lsTables_: lsTables_, lsCheck_: lsCheck_, lsCell_: lsCell_, lsLink_: lsLink_, LS_HEAD: LS_HEAD };
