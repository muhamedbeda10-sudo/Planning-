// ATC Production Scripts (bound to the "planning" sheet).
// Source of truth: /mnt/project-files/sheets/production-tracking/apps-script/ ; pushed with gscript.py.
//
// All code (Beda 07-12 13:25, supersedes the 06-12 hybrid): every number is computed by this script (Engine.gs: allocation
// of production to MOs, complete sets, every report day x shift) and written as VALUES: the plans' cells (done, status,
// remaining, totals), Calc, the hidden report store 'Report Rows' / 'Report Index' and the report tabs' views (Report.gs
// rsShow_). No tab holds a calculation formula; picking a day, shift or month runs the script (onEdit) to show that block.
// It runs by itself on every edit of an input tab and every time the sheet is opened (simple triggers,
// no authorization needed). Menu ATC > Recalculate now does the same by hand and writes every view again.
// Daily Report N1 (report date) is a drop-down of the recorded days (Calc!BU, written here); it jumps to a newly
// recorded latest day by itself. Only the Excel report file holds formulas: INDEX views over its own copy of the store,
// so its pickers work where no script runs (makeReportFile_).

var SHEET_ID = '19lcGOLgDNhf7TnLhKJZJ-W0G_84zOhzo7qelKZ1jmTs';
// The open sheet, or (when run from outside through the Apps Script API) the planning sheet by id.
function ss_() { return SpreadsheetApp.getActive() || SpreadsheetApp.openById(SHEET_ID); }

// Entry point for runs from outside (Apps Script API, scripts.run): recalculates and returns the timing line.
function remoteRecalc(why) { // why 'edit' = same path as a typed edit (uses the cache)
  var t = Date.now(); runRecalc_(why === 'edit' ? 'edit' : 'remote', 300000);
  var v = ss_().getSheetByName('Calc').getRange('BT1:BT2').getDisplayValues();
  return { ms: Date.now() - t, last: v[0][0], phases: v[1][0] };
}

var INPUT_TABS = { 'Log': 1, 'Parts Map': 1, 'Attendance': 1, 'Zero Papers': 1, 'MO Follow-up': 1, 'TX Plan': 1, 'MB Plan': 1, 'LV Plan': 1, 'Lists': 1, 'Calc': 1 };

// Two ways the recalculation runs by itself:
// - simple triggers onOpen / onEdit (no authorization, but Google stops them after 30 s);
// - installable triggers onOpenAuto / onEditAuto (Beda authorized once via ATC > Turn on full auto-recalc; 6 min limit).
// Once the installable ones exist (document property autoTrig = 1) the simple ones only add the menu.
function autoOn_() { try { return PropertiesService.getDocumentProperties().getProperty('autoTrig') === '1'; } catch (e) { return false; } }

function addMenu_() {
  try {
    SpreadsheetApp.getUi().createMenu('ATC').addItem('Recalculate now', 'recalcNow')
      .addItem('Report file for today (Excel)', 'reportFile')
      .addSeparator().addItem('Turn on full auto-recalc (one time)', 'setupAutoRecalc').addToUi();
  } catch (err) { }
}
function onOpen(e) { if (autoOn_()) return; addMenu_(); runRecalc_('open'); }
function onOpenAuto(e) { addMenu_(); runRecalc_('open', 300000); }

// Day + shift pickers on every report tab (Beda 05-12 16:23: one choice filters all of them). Daily Report I1/N1 is the
// master the engine reads; a pick on another tab is copied there first (runReport_).
var PICKERS_ = { 'Daily Report': ['I1', 'N1'], 'MO Items': ['I1', 'N1'], 'Dashboard': ['B2', 'C2', 'E2'], 'Machine Logs': ['B2', 'C2'], 'MTR': ['B2', 'C2'],
  'Delayed MOs': ['-', 'C2'], 'Paper gaps': ['-', 'C2'], 'Pieces': ['-', 'C2'] }; // no shift picker (whole day)
var PICK_SRC_ = null;
function editedTab_(e) { // the input tab an edit touched, or '' when the edit needs no recalculation ('Daily Report' = a picker)
  var sh = e && e.range ? e.range.getSheet() : null; if (!sh) return '';
  var name = sh.getName(), pk = PICKERS_[name];
  if (name === 'Delayed MOs' && dlSave_(e)) return 'MO Follow-up';
  if (pk) {
    var a1 = e.range.getA1Notation().split(':')[0];
    if (pk.indexOf(a1) < 0) return '';
    PICK_SRC_ = { tab: name, a1: a1, shift: a1 === pk[0] };
    return 'Daily Report';
  }
  else if (!INPUT_TABS[name]) return '';
  return name;
}
// Delayed MOs (Beda 06-12 13:36): a delay reason (col O, fixed list) or an action to recover (col P) typed on the report tab is
// saved as a new MO Follow-up row (report day, MO key from col Q); the recalculation that follows writes the whole view again,
// so any typed / pasted / deleted cell shows the latest value. A cleared cell saves '-' (no reason / no action any more).
function dlSave_(e) {
  var rg = e.range, sh = rg.getSheet(), v = RS_VIEWS_.filter(function (x) { return x.part === 'DL'; })[0];
  var r1 = Math.max(rg.getRow(), v.r0), r2 = rg.getLastRow(), c1 = Math.max(rg.getColumn(), v.c0), c2 = Math.min(rg.getLastColumn(), v.c0 + v.w - 1);
  if (r2 < r1 || c2 < c1) return false; // outside the view (title / pickers)
  var vals = sh.getRange(r1, c1, r2 - r1 + 1, c2 - c1 + 1).getValues(), keys = sh.getRange(r1, 17, r2 - r1 + 1, 1).getDisplayValues();
  rsForget_('DL'); // any typing on the tab: the recalculation that follows writes the view again
  var ss = sh.getParent(), rd = daySerial_(ss.getSheetByName('Daily Report').getRange('N1').getValue(), ss.getSpreadsheetTimeZone());
  if (typeof rd !== 'number') return true;
  var mf = ss.getSheetByName('MO Follow-up'), add = [];
  for (var i = 0; i < vals.length; i++) {
    var key = keys[i][0], reason = null, action = null; if (!key || r1 + i <= v.r0) continue; // header row / empty row
    for (var c = c1; c <= c2; c++) {
      var t = String(vals[i][c - c1] === null || vals[i][c - c1] === undefined ? '' : vals[i][c - c1]).trim() || '-';
      if (c === 15) reason = t; else if (c === 16) action = t;
    }
    if (reason !== null || action !== null) add.push([rd, key, reason === null ? '' : reason, action === null ? '' : action, '', 'typed on Delayed MOs']);
  }
  add.forEach(function (row) { mf.appendRow(row); mf.getRange(mf.getLastRow(), 1).setNumberFormat('dd-mm-yyyy'); });
  return true;
}
function onEdit(e) {
  if (autoOn_()) return;
  var name; try { name = editedTab_(e); if (!name) return; if (CACHED_[name]) dropCache_(name); } catch (err) { return; }
  if (name === 'Daily Report') runReport_(); else runRecalc_('edit');
}
function onEditAuto(e) {
  var name; try { name = editedTab_(e); if (!name) return; if (CACHED_[name]) dropCache_(name); } catch (err) { return; }
  if (name === 'Daily Report') runReport_(); else runRecalc_('edit', 300000);
}

// Creates the installable triggers (runs as the person who clicks it, needs their one-time authorization).
function setupAutoRecalc() {
  var ss = ss_();
  ScriptApp.getProjectTriggers().forEach(function (t) {
    var f = t.getHandlerFunction(); if (f === 'onEditAuto' || f === 'onOpenAuto') ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger('onEditAuto').forSpreadsheet(ss).onEdit().create();
  ScriptApp.newTrigger('onOpenAuto').forSpreadsheet(ss).onOpen().create();
  PropertiesService.getDocumentProperties().setProperty('autoTrig', '1');
  try { ss.toast('Full auto-recalc is on: every edit recalculates, no 30-second limit.', 'ATC', 6); } catch (e) { }
  return 'triggers: ' + ScriptApp.getProjectTriggers().length;
}

function recalcNow() { rsForget_(); runRecalc_('menu'); ss_().toast('All numbers recalculated.', 'ATC', 3); } // by hand: every view is written again

// Quick edits share one recalculation. Each edit stamps the sheet dirty; whoever holds the lock recalculates and
// clears the stamp only if no newer edit came in meanwhile (a run cut off by the 30 s limit leaves it set).
function runRecalc_(why, budgetMs) { // budgetMs: time we may use (simple triggers 30 s, installable 6 min)
  budgetMs = budgetMs || 30000;
  var cache = null, lock = null, t0 = Date.now();
  try { cache = CacheService.getDocumentCache(); cache.put('dirty', String(t0) + Math.random(), 600); } catch (err) { cache = null; }
  try { lock = LockService.getDocumentLock(); if (!lock.tryLock(28000)) return; } catch (err) { lock = null; }
  try {
    for (var pass = 0; pass < 3; pass++) {
      var stamp = cache ? cache.get('dirty') : 'x';
      if (!stamp) break;
      if (pass > 0 && Date.now() - t0 > budgetMs / 2) break; // not enough time left; the stamp stays for the next run
      var t1 = Date.now();
      USE_CACHE_ = why === 'edit'; // edits reuse the slow, rarely changing tabs from cache; open / menu / remote read everything
      recalc_();
      try { ss_().getSheetByName('Calc').getRange('BT1').setValue('Last recalculation: ' + new Date().toISOString() + ' · ' + (Date.now() - t1) + ' ms · ' + why); } catch (e3) { }
      if (!cache) break;
      if (cache.get('dirty') === stamp) cache.remove('dirty');
    }
  } catch (err) {
    try { ss_().toast(String(err && err.stack || err).slice(0, 300), 'ATC recalculation error', 15); } catch (e2) { }
    throw err;
  } finally { if (lock) lock.releaseLock(); }
}

// ---------------- reading ----------------
function colIdx_(s) { var n = 0; s = String(s).toUpperCase(); for (var i = 0; i < s.length; i++) n = n * 26 + s.charCodeAt(i) - 64; return n - 1; }
function colLetter_(i) { var s = ''; i++; while (i) { var r = (i - 1) % 26; s = String.fromCharCode(65 + r) + s; i = Math.floor((i - 1) / 26); } return s; }
var EPOCH_ = Date.UTC(1899, 11, 30);
var SERIAL_MEMO_ = {};
function toSerial_(v, tz) {
  if (Object.prototype.toString.call(v) !== '[object Date]') return v;
  var k = v.getTime(); if (k in SERIAL_MEMO_) return SERIAL_MEMO_[k];
  var p = Utilities.formatDate(v, tz, 'yyyy-MM-dd').split('-');
  return (SERIAL_MEMO_[k] = Math.round((Date.UTC(+p[0], +p[1] - 1, +p[2]) - EPOCH_) / 86400000));
}
// A day cell as a serial number: a date, a number, or text like 'Fri 04-Dec-2026' / '04-12-2026'; '' when unreadable.
var MON_ = { jan: 0, feb: 1, mar: 2, apr: 3, may: 4, jun: 5, jul: 6, aug: 7, sep: 8, oct: 9, nov: 10, dec: 11 };
function daySerial_(v, tz) {
  if (typeof v === 'number') return Math.floor(v);
  if (Object.prototype.toString.call(v) === '[object Date]') return toSerial_(v, tz);
  var m = String(v || '').match(/(\d{1,2})[-\/ ]([A-Za-z]{3}|\d{1,2})[-\/ ](\d{4})/); if (!m) return '';
  var mo = /\d/.test(m[2]) ? +m[2] - 1 : MON_[m[2].toLowerCase()]; if (mo == null) return '';
  return Math.round((Date.UTC(+m[3], mo, +m[1]) - EPOCH_) / 86400000);
}
var READT_ = [];
function grid_(sh, r0, c0, nCols, tz) { // rows r0..lastRow, dates -> serial numbers
  var t0 = Date.now(), last = sh.getLastRow(); if (last < r0) return [];
  var v = sh.getRange(r0, c0, last - r0 + 1, nCols).getValues();
  var t1 = Date.now();
  for (var i = 0; i < v.length; i++) for (var j = 0; j < v[i].length; j++) if (v[i][j] && typeof v[i][j] === 'object') v[i][j] = toSerial_(v[i][j], tz);
  READT_.push(sh.getName() + ':' + (t1 - t0) + '+' + (Date.now() - t1));
  return v;
}

// Tabs that are slow to read and rarely change are kept in the document cache (chunks of 90 KB): 6 h, MTR 5 min.
// An edit of one of them drops its copy first (onEdit); open, menu and remote runs read everything fresh and refill it.
var CACHED_ = { 'Parts Map': 1, 'Lists': 1, 'TX Plan': 1, 'MB Plan': 1, 'LV Plan': 1, 'Calc': 1, 'MTR Delivery': 1, 'Weekly Plan': 1 };
var USE_CACHE_ = false, CACHE_HITS_ = [];
var CKEY_ = 'g3:'; // bump when a cached tab is read wider (g2: Weekly Plan with its Remark column; g3: Lists with the expected papers AO:AR), so no old narrow copy is reused
function dropCache_(name) { try { CacheService.getDocumentCache().remove(CKEY_ + name); } catch (e) { } }
function cgrid_(sh, r0, c0, nCols, tz) {
  var name = sh.getName(), key = CKEY_ + name, cache = null;
  try { cache = CacheService.getDocumentCache(); } catch (e) { }
  if (cache && USE_CACHE_) {
    try {
      var n = +cache.get(key);
      if (n > 0) {
        var keys = []; for (var i = 0; i < n; i++) keys.push(key + ':' + i);
        var got = cache.getAll(keys), parts = [];
        for (i = 0; i < n; i++) { if (got[keys[i]] == null) { parts = null; break; } parts.push(got[keys[i]]); }
        if (parts) { CACHE_HITS_.push(name); return JSON.parse(parts.join('')); }
      }
    } catch (e) { }
  }
  var v = grid_(sh, r0, c0, nCols, tz);
  if (cache) {
    try {
      var js = JSON.stringify(v), obj = {}, m = 0;
      for (var k = 0; k < js.length; k += 90000) obj[key + ':' + (m++)] = js.slice(k, k + 90000);
      var ttl = name === 'MTR Delivery' ? 300 : 21600; // edits drop their tab's copy; MTR changes by itself (IMPORTRANGE)
      cache.putAll(obj, ttl); cache.put(key, String(m), ttl);
    } catch (e) { }
  }
  return v;
}

var LOG_ORDER_ = [0, 1, 2, 3, 6, 7, 9, 10, 8, 4, 5];
function readInputs_(ss) {
  var tz = ss.getSpreadsheetTimeZone(), P = ENG.PLAN;
  var dr = ss.getSheetByName('Daily Report'), mtr = ss.getSheetByName('MTR Delivery'), calcSh = ss.getSheetByName('Calc');
  var a1 = mtr.getRange('A1').getValue(), listsSh = ss.getSheetByName('Lists');
  var calcRows = cgrid_(calcSh, 2, 1, 8, tz).filter(function (r) { return r[0] !== ''; }).map(function (r) {
    r[3] = typeof r[3] === 'string' && r[3] !== '' ? colIdx_(r[3]) : r[3]; return r;
  });
  return {
    rd: daySerial_(dr.getRange('N1').getValue(), tz),
    shift: dr.getRange('I1').getDisplayValue(), // Daily Report shift filter: 'Shift: Day + Night' / 'Shift: Day' / 'Shift: Night'
    lists: cgrid_(listsSh, 1, 1, Math.min(44, listsSh.getMaxColumns()), tz), // to AR: the expected papers (Paper gaps); a narrower tab reads as it is
    plans: {
      TX: cgrid_(ss.getSheetByName('TX Plan'), 1, 1, P.TX.key + 1, tz),
      MB: cgrid_(ss.getSheetByName('MB Plan'), 1, 1, P.MB.key + 1, tz),
      LV: cgrid_(ss.getSheetByName('LV Plan'), 1, 1, P.LV.key + 1, tz)
    },
    calc: calcRows,
    // Log sheet A:K = Date, Shift, Stage, Machine, MO, BOM, FG Code, Part, Parts #, Qty, Note (L:M Check, Line are written back).
    // The engine takes them as Date, Shift, Stage, Machine, FG, Part, Qty, Note, Parts #, MO, BOM.
    log: grid_(ss.getSheetByName('Log'), 2, 1, 11, tz).map(function (r) { return LOG_ORDER_.map(function (j) { return r[j]; }); }),
    pmap: ss.getSheetByName('Parts Map') ? cgrid_(ss.getSheetByName('Parts Map'), 2, 1, 12, tz) : [], // A:L (L = Key part, D098)
    att: grid_(ss.getSheetByName('Attendance'), 2, 1, 10, tz),
    zero: ss.getSheetByName('Zero Papers') ? grid_(ss.getSheetByName('Zero Papers'), 2, 1, 5, tz) : [], // Date, Shift, Department, Line, Note: a paper handed with nothing made (Paper gaps)
    rem: ss.getSheetByName('Remarks') ? grid_(ss.getSheetByName('Remarks'), 2, 1, 4, tz) : [], // Date, Shift, Product, Challenge / remark
    fgt: ss.getSheetByName('FG Transfer') ? grid_(ss.getSheetByName('FG Transfer'), 2, 1, 5, tz) : [], // tab removed 07-12 (D117)
    mof: grid_(ss.getSheetByName('MO Follow-up'), 2, 1, 6, tz),
    weekly: ss.getSheetByName('Weekly Plan') ? cgrid_(ss.getSheetByName('Weekly Plan'), 2, 1, 8, tz) : [],
    mtr: cgrid_(mtr, 2, 1, 10, tz),
    mtrError: typeof a1 === 'string' && a1.charAt(0) === '#'
  };
}

// ---------------- writing ----------------
// Writes only the rows whose values changed (reading is much faster than writing in Sheets).
// setValues parses text like a typed entry ("1,360" -> 1360, "30-Nov" -> a date); a leading ' keeps it text.
var TZ_ = null;
function same_(a, b) {
  if (a && typeof a === 'object') a = toSerial_(a, TZ_);
  if (typeof a === 'number' && typeof b === 'number') return Math.abs(a - b) < 1e-9;
  return a === b;
}
// buf = {r: firstRow, c: firstCol, v: values} read once for a whole area, so each put_ skips its own read.
function buf_(sh, r, c, nr, nc) { return { r: r, c: c, v: sh.getRange(r, c, nr, nc).getValues() }; }
function put_(sh, r, c, rows, buf) {
  if (!rows.length || !rows[0].length) return;
  var w = rows[0].length, cur, runs = [], start = -1;
  if (buf && r >= buf.r && c >= buf.c && r + rows.length <= buf.r + buf.v.length && c + w <= buf.c + buf.v[0].length)
    cur = buf.v.slice(r - buf.r, r - buf.r + rows.length).map(function (row) { return row.slice(c - buf.c, c - buf.c + w); });
  else cur = sh.getRange(r, c, rows.length, w).getValues();
  for (var i = 0; i <= rows.length; i++) {
    var diff = i < rows.length && rows[i].some(function (v, j) { return !same_(cur[i][j], v); });
    if (diff && start < 0) start = i;
    if (!diff && start >= 0) { runs.push([start, i]); start = -1; }
  }
  if (runs.length > 8) runs = [[runs[0][0], runs[runs.length - 1][1]]];
  runs.forEach(function (ru) {
    var part = rows.slice(ru[0], ru[1]).map(function (row) { return row.map(function (v) { return typeof v === 'string' && v !== '' ? "'" + v : v; }); });
    sh.getRange(r + ru[0], c, part.length, w).setValues(part);
  });
}
// Tap to filter (D199) is gone (Beda 09-12 08:33, D203): it never ran in the phone app and a link now lands on its own rows at
// the top of the screen (Engine linkAt). filterOff_ clears a filter a tap left on Details / Pieces before those tabs are written.
function filterOff_(sh) { var f = sh.getFilter(); if (f && f.getColumnFilterCriteria(13)) f.removeColumnFilterCriteria(13); }
// put_ for rows that hold links: a '=HYPERLINK(' string is written as the formula it is (Details tab, plan MO + done cells, D160);
// undefined = leave that cell as it is (a typed MO cell without a link)
function putL_(sh, r, c, rows) {
  if (!rows.length || !rows[0].length) return;
  var w = rows[0].length, rg = sh.getRange(r, c, rows.length, w), cur = rg.getValues(), cf = rg.getFormulas(), runs = [], start = -1;
  function isL(v) { return typeof v === 'string' && v.indexOf('=HYPERLINK(') === 0; }
  for (var i = 0; i <= rows.length; i++) {
    var diff = i < rows.length && rows[i].some(function (v, j) { return v === undefined ? false : isL(v) ? cf[i][j] !== v : (cf[i][j] !== '' || !same_(cur[i][j], v)); });
    if (diff && start < 0) start = i;
    if (!diff && start >= 0) { runs.push([start, i]); start = -1; }
  }
  if (runs.length > 8) runs = [[runs[0][0], runs[runs.length - 1][1]]];
  runs.forEach(function (ru) {
    var part = rows.slice(ru[0], ru[1]).map(function (row, k) { return row.map(function (v, j) {
      if (v === undefined) { if (cf[ru[0] + k][j]) return cf[ru[0] + k][j]; v = cur[ru[0] + k][j]; }
      return isL(v) ? v : (typeof v === 'string' && v !== '' ? "'" + v : v);
    }); });
    sh.getRange(r + ru[0], c, part.length, w).setValues(part);
  });
}
// TX Plan: the FG cell shows the FG + its E..M (from the BoM column) by a number format @"E13M15"; the stored value (a plan key) stays as typed (D160)
function fgFormats_(s, P, rows) {
  var n = P.lastData - 3; if (n <= 0) return;
  var rg = s.getRange(4, P.fg + 1, n, 1), cur = rg.getNumberFormats(), want = [], ch = false;
  for (var r = 3; r < P.lastData; r++) {
    var row = rows[r] || [], fg = String(row[P.fg] || ''), m = /(E\d+M\d+)\s*$/i.exec(String(row[P.bom] || ''));
    var f = fg && m && !/E\d+M\d+$/i.test(fg) ? '@"' + m[1].toUpperCase() + '"' : (/^@"/.test(cur[r - 3][0]) ? '@' : cur[r - 3][0]);
    want.push([f]); if (f !== cur[r - 3][0]) ch = true;
  }
  if (ch) rg.setNumberFormats(want);
}
function clearBelow_(sh, r, c, nCols) { var last = sh.getLastRow(); if (last >= r) sh.getRange(r, c, last - r + 1, nCols).clearContent(); }
function padTo_(rows, w) { return rows.map(function (r) { r = r.slice(0, w); while (r.length < w) r.push(''); return r; }); }

function recalc_() {
  var ss = ss_(), P = ENG.PLAN;
  var T = [Date.now()]; TZ_ = ss.getSpreadsheetTimeZone(); READT_ = []; CACHE_HITS_ = [];
  var inp = readInputs_(ss); T.push(Date.now());
  ['TX', 'MB', 'LV'].forEach(function (t) { // layout guard: never write into a plan whose columns moved
    var h = (inp.plans[t][2] || [])[P[t].key];
    if (h !== 'Key') throw new Error(t + ' Plan layout changed (Key column expected at ' + colLetter_(P[t].key) + '): recalculation stopped');
  });
  reportDays_(ss, inp);
  var out = ENG.computeAll(inp); T.push(Date.now());
  monthList_(ss, inp, out);
  var sh;

  sh = ss.getSheetByName('Log'); if (out.logIJ.length) put_(sh, 2, 12, out.logIJ);
  sh = ss.getSheetByName('FG Transfer'); if (sh && out.fgt.length) put_(sh, 2, 6, out.fgt);
  sh = ss.getSheetByName('MO Follow-up'); if (out.mof.length) put_(sh, 2, 7, out.mof);
  sh = ss.getSheetByName('Lists');
  var listE = out.listsE.map(function (v) { return [v]; });
  while (listE.length < inp.lists.length - 1) listE.push(['']);
  put_(sh, 2, 5, listE);
  var pk = out.pick, pn = Math.max(pk.mo.length, pk.bom.length, pk.part.length, inp.lists.length - 1), pickRows = [];
  for (var q = 0; q < pn; q++) pickRows.push([pk.mo[q] || '', pk.bom[q] || '', pk.part[q] || '']); // Lists AF:AH = the Log's MO / BOM / Part drop-downs
  if (sh.getMaxRows() < pn + 1) sh.insertRowsAfter(sh.getMaxRows(), pn + 1 - sh.getMaxRows());
  put_(sh, 2, 32, pickRows);

  var detMemo = {};
  ['TX', 'MB', 'LV'].forEach(function (tab) {
    var s = ss.getSheetByName(tab + ' Plan'), po = out.plans[tab];
    var pl = out.planLinks && out.planLinks[tab]; // D160: MO + done cells link to the MO's rows on the Details tab
    if (po.grid.length) { if (pl) putL_(s, 4, P[tab].doneFrom + 1, po.grid.map(function (r, i) { return r.map(function (v, j) { return (pl.grid[i] && pl.grid[i][j]) || v; }); })); else put_(s, 4, P[tab].doneFrom + 1, po.grid); }
    if (pl && pl.mo.length) putL_(s, 4, P[tab].mo + 1, pl.mo.map(function (m) { return [m[0] || undefined]; })); // only the cells that get a link
    if (pl && pl.mo.length && out.det) s.getRange(4, P[tab].mo + 1, pl.mo.length, 1).setNotes(pl.mo.map(function (m) { // the MO's card as its note (D202)
      var x = /range=[A-Z]+(\d+)[:"]/.exec(m[0] || ''); return [x ? rsLinkNote_(ENG.DET_GID, +x[1] - 4, null, out.det.rows, detMemo) : ''];
    }));
    if (tab === 'TX') fgFormats_(s, P[tab], inp.plans[tab]);
    // every plan cell is an engine value: the done cells, Done per MO, status, remaining, achievement, TOT (planValues_)
    if (tab !== 'TX' && po.dk && po.dk.length) put_(s, 4, P[tab].qty + 2, po.dk.map(function (r) { return [r[0]]; }));
    if (tab !== 'TX' && po.sum && po.sum.length && P[tab].totRow >= 0) { // the Progress group as on the TX Plan (Beda 07-12 12:46), engine values
      if (s.getMaxColumns() < P[tab].sumCol + 4) s.insertColumnsAfter(s.getMaxColumns(), P[tab].sumCol + 4 - s.getMaxColumns());
      put_(s, 4, P[tab].sumCol + 1, po.sum);
      put_(s, P[tab].totRow + 1, P[tab].sumCol + 1, [po.sumTot]);
    }
    planValues_(s, tab, P[tab], po);
    if (tab !== 'TX' && po.sub) subItems_(s, tab, po.sub);
    out.newKeys[tab].forEach(function (nk) { s.getRange(nk[0] + 1, P[tab].key + 1).setValue(nk[1]); });
    if (out.newKeys[tab].length) dropCache_(tab + ' Plan');
  });
  sh = ss.getSheetByName('Details'); // D160: one to-date page per MO of the three plans (the links above point at its rows)
  if (sh && out.det) {
    filterOff_(sh); // new rows: a filter from a tap would hide them by old values
    var dr0 = out.det.rows, need = 3 + dr0.length + 10;
    if (sh.getMaxRows() < need) sh.insertRowsAfter(sh.getMaxRows(), need - sh.getMaxRows());
    putL_(sh, 4, 1, dr0);
    var dl0 = sh.getLastRow(); if (dl0 > 3 + dr0.length) sh.getRange(4 + dr0.length, 1, dl0 - 3 - dr0.length, 14).clearContent();
    put_(sh, 2, 5, [[out.det.top]]);
  }

  T.push(Date.now());
  sh = ss.getSheetByName('Calc');
  if (out.newCalc.length) {
    var lastA = sh.getRange('A:A').getValues().filter(String).length;
    put_(sh, lastA + 1, 1, out.newCalc.map(function (r) { r = r.slice(); r[3] = colLetter_(r[3]); return r; }));
    dropCache_('Calc');
  }
  var oldOrders = sh.getRange('AK3:AK').getValues().filter(String).length;
  put_(sh, 3, colIdx_('AK') + 1, out.orders);
  if (oldOrders > out.orders.length) sh.getRange(3 + out.orders.length, colIdx_('AK') + 1, oldOrders - out.orders.length, out.orders[0].length).clearContent();

  T.push(Date.now());
  var w = rsWrite_(ss, inp, out, 12000), st = w.st; // the report tabs show this store as values (Report.gs rsShow_)
  st += ' · ' + rsShow_(ss, false, rsSyncPickers_(ss));
  st += ' | ' + rulesTab_(ss, w.check, 'recalculation'); // the registry + the consistency check of every stored report (Report.gs)
  SpreadsheetApp.flush(); T.push(Date.now());
  ss.getSheetByName('Calc').getRange('BT2').setValue('read,compute,inputs+plans,calc,report (store + views + check) ms: ' + T.slice(1).map(function (t, i) { return t - T[i]; }).join(',') + ' | ' + st + ' | reads ' + READT_.join(' ') + (CACHE_HITS_.length ? ' | cached ' + CACHE_HITS_.join(',') : ''));
}

// Report tabs (all code, Beda 07-12 13:25): the recalculation fills the report store and writes each tab's block as values (Report.gs).
var SHIFTS_ = ['Shift: Day + Night', 'Shift: Day', 'Shift: Night'];
function runReport_() { return rsPick_(PICK_SRC_); }
function remoteReport(day, shift) { // test hook: set the Daily Report filters like a person
  var sh = ss_().getSheetByName('Daily Report');
  if (shift) sh.getRange('I1').setValue(shift);
  if (day) sh.getRange('N1').setNumberFormat('@').setValue(dayText_(day));
  PICK_SRC_ = { tab: 'Daily Report', a1: 'N1', shift: false };
  var t = Date.now(); var how = runReport_();
  return { ms: Date.now() - t, how: how };
}

// Report date drop-down (Beda 05-12 16:03): Calc!BU2:BU = recorded days, newest first (the N1 validation list);
// Calc!BT4 = the list last written. A new newest day (or an unreadable N1) moves N1 to the newest day.
// The list and the picked day are TEXT ('Thu 03-Dec-2026'): a date drop-down from a range flags real dates as Invalid.
function dayText_(d) { return Utilities.formatDate(new Date(EPOCH_ + d * 86400000), 'UTC', 'EEE dd-MMM-yyyy'); }
function reportDays_(ss, inp) {
  var days = ENG.logDays(inp, toSerial_(new Date(), TZ_), 400); if (!days.length) return;
  var calc = ss.getSheetByName('Calc'), sigC = calc.getRange('BT4'), old = String(sigC.getValue() || ''), sig = 't:' + days.join(',');
  if (old !== sig) {
    var col = days.map(function (d) { return ["'" + dayText_(d)]; }); while (col.length < 400) col.push(['']);
    calc.getRange('BU2:BU401').setNumberFormat('@').setValues(col); sigC.setValue(sig);
  }
  var n1 = ss.getSheetByName('Daily Report').getRange('N1'), cur = n1.getValue();
  if (typeof inp.rd !== 'number' || (old !== sig && +old.replace(/^t:/, '').split(',')[0] !== days[0])) inp.rd = days[0];
  if (cur !== dayText_(inp.rd)) n1.setNumberFormat('@').setValue(dayText_(inp.rd));
}

// Dashboard E2 month picker (Calc!BW2:BW): 'Month: —' + every month, newest first = the months of the recorded days and the
// plan months of the MOs (Beda 07-12 11:23: the TX plan has November and December). Written only when the list changes.
function monthList_(ss, inp, out) {
  var mons = ENG.logDays(inp, toSerial_(new Date(), TZ_), 400).map(function (d) { return ENG.monthLabel(d); });
  mons = ENG.monthsSort(mons.concat(ENG.planMonths(out.dash && out.dash.raw)));
  var bw = [[RS_NOMONTH_]].concat(mons.slice(0, 422).map(function (m) { return ['Month: ' + m]; })), rg = ss.getSheetByName('Calc').getRange('BW2:BW424');
  var cur = rg.getValues().map(function (r) { return String(r[0]); }).filter(String).join('|');
  if (cur === bw.map(function (r) { return r[0]; }).join('|')) return;
  while (bw.length < 423) bw.push(['']);
  rg.setNumberFormat('@').setValues(bw);
}

// ---------- Report file (mgmt report 05-12): one report day per file, ready to send as Excel ----------
// The tabs are XL_TABS_ (Excel.gs). Since the mix (Beda 07-12 07:22, D107): the old report tabs (Dashboard, Daily Report,
// MO Items, TX / MB / LV Plan) as the sheet shows them, over a hidden store of the day for every shift (shift picker = Daily
// Report I1), + Machine Logs, Delayed MOs and MTR with the SIMPLE formulas of D101 (whole day, Day | Night | Total columns).
// A 'Data' tab is added only when the Production Report is in the list. Every hidden row shown.
// One-time (Beda 07-12 07:47): Dashboard C2 lists the months too (Calc!BW, written with the day list).
function remoteMonthSetup() {
  var ss = ss_(); ss.getSheetByName('Calc').getRange('BT4').setValue(''); // the lists are written again on the next recalculation
  ss.getSheetByName('Calc').getRange('BW1').setValue('Dashboard C2 list: months, then report days');
  ss.getSheetByName('Dashboard').getRange('C2').setDataValidation(SpreadsheetApp.newDataValidation()
    .requireValueInRange(ss.getSheetByName('Calc').getRange('BW2:BW424'), true).setAllowInvalid(false).build());
  return 'ok';
}
// One-time (Beda 07-12 09:32): the Dashboard gets its own Month picker in E2:F2 (list Calc!BW), the line moves to G2:P2,
// C2 lists only the days again.
function remoteMonthPicker() {
  var ss = ss_(), d = ss.getSheetByName('Dashboard'), calc = ss.getSheetByName('Calc');
  calc.getRange('BT4').setValue(''); calc.getRange('BW1').setValue('Dashboard E2 list: Month: — + the months');
  var mon = RS_MONTH_RE_.test(d.getRange('C2').getDisplayValue()) ? d.getRange('C2').getDisplayValue() : '';
  d.getRange('E2:P2').breakApart(); d.getRange('E2:F2').merge(); d.getRange('G2:P2').merge();
  d.getRange('G2').setFontWeight('bold').setFontSize(10).setHorizontalAlignment('left');
  d.getRange('E2').setDataValidation(null).setNumberFormat('@').setValue(mon ? 'Month: ' + mon : RS_NOMONTH_)
    .setFontWeight('bold').setFontSize(10).setHorizontalAlignment('left').setBackground('#FFFFFF').setBorder(true, true, true, true, false, false, '#2E9E5B', SpreadsheetApp.BorderStyle.SOLID_MEDIUM)
    .setDataValidation(SpreadsheetApp.newDataValidation().requireValueInRange(calc.getRange('BW2:BW424'), true).setAllowInvalid(false).build());
  d.getRange('C2').setDataValidation(SpreadsheetApp.newDataValidation().requireValueInRange(calc.getRange('BU2:BU401'), true).setAllowInvalid(false).build());
  if (mon) d.getRange('C2').setNumberFormat('@').setValue(ss.getSheetByName('Daily Report').getRange('N1').getDisplayValue());
  var props = PropertiesService.getDocumentProperties(), have = JSON.parse(props.getProperty('rsN_DASH') || '[]');
  have = have.filter(function (rc) { return !(rc[0] === 2 && rc[1] === 5); }); if (!have.some(function (rc) { return rc[0] === 2 && rc[1] === 7; })) have.push([2, 7]);
  props.setProperty('rsN_DASH', JSON.stringify(have));
  rsLookups_(rsSheets_(ss).ix);
  return 'ok ' + (mon || 'day');
}
function makeReportFile_(dayTxt) { // dayTxt: the report day picked in the dialog ('Fri 04-Dec-2026'); blank = the day on screen
  var ss = ss_(), t0 = Date.now(), T0 = t0, tm = []; TZ_ = ss.getSpreadsheetTimeZone();
  var rd = daySerial_(dayTxt || ss.getSheetByName('Daily Report').getRange('N1').getValue(), TZ_);
  if (typeof rd !== 'number') throw new Error('Unreadable report day: ' + dayTxt);
  var day = dayText_(rd);
  USE_CACHE_ = true; READT_ = []; CACHE_HITS_ = [];
  var x = {}, inp = readInputs_(ss); for (var k in inp) x[k] = inp[k];
  x.rd = rd; x.shift = SHIFTS_[0];
  var rep = ENG.computeAll(x), parts = rsParts_(rep), xl = xlBuild_(parts, rd), ck = [];
  tm.push('compute ' + (Date.now() - t0)); t0 = Date.now();
  var out = SpreadsheetApp.create('ATC Daily Production Report  ' + day), first = out.getSheets()[0], dt = null;
  if (xl.views.PR) { // Data first: the Production Report formulas read it by name
    dt = out.insertSheet('Data'); var dv = [['Data behind the Production Report  ·  ' + day + '  ·  whole units made (Day, Night, Total) and manpower', '', '', '', '', ''],
      ['Each Day / Night / Total cell of the Production Report = SUMIFS of Units here by Code, Item, Stage and Shift.', '', '', '', '', ''],
      ['Product', 'Code', 'Item', 'Stage', 'Shift', 'Units']].concat(xl.data);
    if (dt.getMaxRows() < dv.length + 5) dt.insertRowsAfter(dt.getMaxRows(), dv.length + 5 - dt.getMaxRows());
    dt.getRange(4, 1, Math.max(1, xl.data.length), 5).setNumberFormat('@'); // codes / items stay text, like the report cells they match
    dt.getRange(1, 1, dv.length, 6).setValues(dv);
    dt.getRange('A1').setFontWeight('bold').setFontSize(12); dt.getRange('A2').setFontColor('#717171');
    dt.getRange(3, 1, 1, 6).setFontWeight('bold').setFontColor('#FFFFFF').setBackground('#093F2E');
    dt.setColumnWidths(1, 1, 90); dt.setColumnWidths(2, 1, 190); dt.setColumnWidths(3, 2, 130); dt.setColumnWidths(5, 2, 70);
    dt.setFrozenRows(3);
  }
  // the old report tabs (no view part) read a hidden store of the blocks of every recorded day of the report month up to the
  // report day x every shift (Beda 07-12 07:49: the file is cumulative), + the month's Dashboard per shift (Beda 07-12 07:47)
  var stParts = [], names = { Data: 1, Lists: 1 }; names[RS_ROWS_] = 1; names[RS_IDX_] = 1;
  XL_TABS_.forEach(function (t) { names[t[0]] = 1; if (!t[2]) t[3].forEach(function (p) { if (stParts.indexOf(p) < 0) stParts.push(p); }); });
  var rr = null, ix = null, st = null, lb = ENG.monthLabel(rd), kept = [], xlMons = [lb];
  if (stParts.length) {
    var days = ENG.logDays(x, rd, 400).filter(function (d) { return ENG.monthLabel(d) === lb; }), entries = [], raws = {};
    if (days.indexOf(rd) < 0) days.unshift(rd);
    for (var di = 0; di < days.length; di++) { // newest first; older days stop at the time guard (the file says which days it has)
      var d = days[di]; if (d !== rd && Date.now() - T0 > XL_BUDGET_) break;
      kept.push(d);
      SHIFTS_.forEach(function (sh) {
        var r = d === rd && sh === SHIFTS_[0] ? rep : (x.rd = d, x.shift = sh, ENG.computeAll(x));
        entries.push({ base: dayText_(d), shift: sh, ps: rsParts_(r) }); ck.push({ day: d, shift: sh, rep: { check: r.check, dash: { raw: r.dash.raw } } }); // only what the check reads
        (raws[sh] = raws[sh] || []).push({ rd: d, raw: r.dash.raw });
      });
    }
    var ownDays = {}; ENG.logDays(x, rd, 400).forEach(function (d) { ownDays[ENG.monthLabel(d)] = 1; });
    // the report month + every plan month with no recorded days of its own (their MOs against this file's days, as on the sheet)
    xlMons = ENG.monthsSort([lb].concat(ENG.planMonths(rep.dash && rep.dash.raw).filter(function (pm) { return !ownDays[pm]; })));
    SHIFTS_.forEach(function (sh) { xlMons.forEach(function (pm) { var md = ENG.monthDash(raws[sh], pm); if (md) entries.push({ base: pm, shift: sh, month: true, ps: { DASH: rsDashGrid_(md) } }); }); });
    tm.push('days ' + kept.length + '/' + days.length + ' ' + (Date.now() - t0)); t0 = Date.now();
    rr = out.insertSheet(RS_ROWS_); ix = out.insertSheet(RS_IDX_);
    st = xlStore_(rr, ix, entries, stParts);
    tm.push('store ' + (Date.now() - t0)); t0 = Date.now();
  }
  var made = [];
  XL_TABS_.forEach(function (t) {
    var src = ss.getSheetByName(t[1]), V = t[2] && xl.views[t[2]]; if (!src || (t[2] && !V)) return;
    var c = src.copyTo(out).setName(t[0]);
    c.setFrozenRows(src.getFrozenRows()); c.setFrozenColumns(src.getFrozenColumns());
    if (src.getTabColor()) c.setTabColor(src.getTabColor());
    made.push(t[0]);
    if (!t[2]) { // an old report tab: the sheet's look and views; the day is fixed, the shift is picked on the Daily Report (I1)
      xlCopyTab_(src, c, names);
      if (/ Plan$/.test(t[0])) { // a plan tab does not follow the file's pickers: its title says the day it stands at (audit 07-12 15:25)
        var h1 = c.getRange(1, 1, 1, Math.min(c.getMaxColumns(), 12)).getValues()[0], hj = h1.length - 1, upTo = ENG.logDays(x, toSerial_(new Date(), TZ_), 1)[0];
        while (hj > 0 && h1[hj] === '') hj--;
        if (upTo && typeof h1[hj] === 'string' && h1[hj] !== '') c.getRange(1, hj + 1).setValue(h1[hj] + '   ·   done up to ' + dayText_(upTo)); // the plan cells stand at the newest recorded day, whatever day the file opens on
      }
      if (t[0] === 'Dashboard') { // chart data R:Z: Excel plots only visible cells, so 2 px wide, white on white (Beda 05-12 17:37)
        c.showColumns(18, 9); c.setColumnWidths(18, 9, 2);
        c.getRange(1, 18, c.getMaxRows(), 9).setFontColor('#FFFFFF').setBackground('#FFFFFF').setBorder(false, false, false, false, false, false);
      }
      tm.push(t[0] + ' ' + (Date.now() - t0)); xlLog_(tm);
      return;
    }
    var mr = c.getMaxRows();
    var flt = c.getFilter(); if (flt) flt.remove(); // a filter's buttons cover the stage titles, and filtered rows would hide data
    c.showRows(1, mr); SpreadsheetApp.flush(); // rows hidden on the sheet are shown in the file (a write to a hidden row is dropped)
    var area = c.getRange(V.r0, V.c0, mr - V.r0 + 1, V.w), tp = XL_TOP_[t[2]], top = c.getRange('E2');
    area.getMergedRanges().forEach(function (m) { m.breakApart(); });
    area.clearContent().clearDataValidations(); if (tp) top.clearContent();
    // what else holds a formula (pickers, labels, logo) becomes its value: the file reads no other file and no store
    var lr = c.getLastRow(), lc = c.getLastColumn();
    if (lr && lc) {
      var f = c.getRange(1, 1, lr, lc).getFormulas(), d = null;
      for (var i = 0; i < lr; i++) for (var j = 0; j < lc; j++) {
        if (!f[i][j]) continue;
        if (!d) d = src.getRange(1, 1, lr, lc).getDisplayValues();
        c.getRange(i + 1, j + 1).setValue(/^=IMAGE\(/i.test(f[i][j]) ? '' : d[i][j]);
      }
    }
    if (V.vals.length) {
      if (mr < V.r0 + V.vals.length - 1) c.insertRowsAfter(mr, V.r0 + V.vals.length - 1 - mr); // a busier day than the sheet has shown
      var rg = c.getRange(V.r0, V.c0, V.vals.length, V.w), nf = rg.getNumberFormats();
      V.fmts.forEach(function (r, i) { r.forEach(function (x, j) { if (x) nf[i][j] = x; }); });
      rg.setNumberFormats(nf).setValues(V.vals);
      if (t[2] === 'PR') V.vals.forEach(function (r, i) { // stage titles merged over Day | Night | Total, as on the sheet
        if (/^.G$/.test(String(r[0]))) for (var k = 5; k <= 20; k += 3) c.getRange(V.r0 + i, k, 1, 3).merge().setHorizontalAlignment('center');
      });
    }
    if (tp && parts[tp]) top.setValue(parts[tp][0][0]);
    // pickers: fixed text (one day, whole day); Delayed MOs C2 is a real date (Days late = C2 - due date)
    c.getRange('B2:C2').setDataValidation(null);
    if (t[2] === 'DL') c.getRange('C2').setNumberFormat('ddd dd-mmm-yyyy').setValue(rd);
    else c.getRange('C2').setNumberFormat('@').setValue(day);
    if (t[2] === 'MC' || t[2] === 'MT') c.getRange('B2').setValue(SHIFTS_[0]);
  });
  tm.push('tabs ' + (Date.now() - t0)); t0 = Date.now(); xlLog_(tm);
  // pickers, once every tab is in the file: Daily Report I1 (shift) + N1 (day) drive every tab; each tab's own picker holds a
  // reference to them until a value is picked there (the Dashboard also has its own Month picker in E2). Lists on a hidden tab.
  var dr = out.getSheetByName('Daily Report');
  if (dr && st) {
    var dl = kept.map(dayText_), ml = [RS_NOMONTH_].concat(xlMons.map(function (m) { return 'Month: ' + m; })), n = Math.max(SHIFTS_.length, dl.length, ml.length), lg = [];
    for (var i = 0; i < n; i++) lg.push([SHIFTS_[i] || '', dl[i] || '', ml[i] || '']);
    var ls = out.insertSheet('Lists'); if (ls.getMaxRows() < n) ls.insertRowsAfter(ls.getMaxRows(), n - ls.getMaxRows());
    ls.getRange(1, 1, n, 3).setNumberFormat('@').setValues(lg);
    var rule = function (col, len) { return SpreadsheetApp.newDataValidation().requireValueInRange(ls.getRange(1, col, len, 1), true).build(); };
    dr.getRange('I1').setDataValidation(rule(1, SHIFTS_.length)).setValue(SHIFTS_[0]);
    dr.getRange('N1').setNumberFormat('@').setDataValidation(rule(2, dl.length)).setValue(day);
    var seen = {};
    RS_VIEWS_.forEach(function (v) {
      var sh = out.getSheetByName(v.tab); if (!sh || v.tab === 'Daily Report' || stParts.indexOf(v.part) < 0) return;
      if (v.sh && !seen[v.tab + v.sh]) { seen[v.tab + v.sh] = 1; sh.getRange(v.sh).setDataValidation(rule(1, SHIFTS_.length)).setFormula("='Daily Report'!I1"); }
      if (!seen[v.tab + v.dy]) {
        seen[v.tab + v.dy] = 1;
        sh.getRange(v.dy).setDataValidation(rule(2, dl.length)).setFormula("='Daily Report'!N1").setNumberFormat('@');
      }
      if (v.dash) sh.getRange(RS_MPICK_).setDataValidation(rule(3, ml.length)).setNumberFormat('@').setValue(RS_NOMONTH_); // its own month picker
    });
  }
  if (ix) { ix.getRange(1, 7, st.look.length, 4).setValues(st.look); ix.getRange(1, 1, 1, 3).setValues([['Key (day|shift|part)', 'First row', 'Rows']]); }
  var ml = out.getSheetByName('Machine Logs'); // its Note column (source notes) stays out of the file (Beda 07-12 08:12)
  var xw = {}; // a view narrower in the file than on the sheet
  if (ml && st && (st.blocks.MC || []).length) { ml.deleteColumn(11); xw.MC = 10; } // the empty column K (no paper notes, Beda 09-12)
  if (st) tm.push('views ' + xlViewRows_(out, st.blocks, xw) + ' ' + (Date.now() - t0)); xlLog_(tm);
  SpreadsheetApp.flush(); // the views show the day before their text is measured
  XL_TABS_.forEach(function (t) { // everything readable without widening by hand (Beda 07-12 07:42 / 07:44)
    var sh = out.getSheetByName(t[0]); if (!sh || / Plan$/.test(t[0]) || t[0] === 'Details' || t[0] === 'Sources') return; // Details, Sources: fixed widths, one-line rows (thousands of rows to measure)
    var m = RS_VIEWS_.filter(function (v) { return v.part === (t[2] || t[3][0]) && !v.fixed; })[0];
    var ext = []; // the blocks of every day x shift of its views
    if (st) RS_VIEWS_.forEach(function (v) { if (v.tab === t[0]) (st.blocks[v.part] || []).forEach(function (b) { ext.push({ r0: v.r0, c0: v.c0, rows: b }); }); });
    tm.push(t[0] + ' fit ' + xlFit_(sh, t[0] !== 'Dashboard', t[0] === 'Dashboard' ? 1e9 : m ? m.r0 : 1e9, ext) + ' ' + (Date.now() - t0)); xlLog_(tm);
  });
  Object.keys(XL_HIDE_).forEach(function (n) { var sh = out.getSheetByName(n); if (sh) XL_HIDE_[n].forEach(function (h) { sh.hideRows(h[0], h[1]); }); });
  out.deleteSheet(first);
  // the copied tabs' links point at sheet ids of the live file: in the Excel file they go to the tab by name (D160)
  ['Details', 'TX Plan', 'MB Plan', 'LV Plan'].forEach(function (n) { var s = out.getSheetByName(n); if (s) [[ENG.DET_GID, 'Details'], [ENG.PCS_GID, 'Pieces']].forEach(function (g) { s.createTextFinder('#gid=' + g[0] + '&range=').matchFormulaText(true).replaceAllWith('#' + g[1] + '!'); }); });
  tm.push('links ' + (Date.now() - t0)); xlLog_(tm);
  xlSearch_(out); tm.push('search ' + (Date.now() - t0)); xlLog_(tm);
  // helper tabs go last and hidden: Excel opens the FIRST tab of the file, even a hidden one (Beda saw 'Report Rows' 07-12 08:12)
  [dt && 'Data', RS_ROWS_, RS_IDX_, 'Lists', XL_SEARCH_HELP_].forEach(function (n) {
    var s = n && out.getSheetByName(n); if (!s) return;
    out.setActiveSheet(s); out.moveActiveSheet(out.getSheets().length); if (n !== 'Data') s.hideSheet();
  });
  out.setActiveSheet(out.getSheets()[0]);
  // the consistency check of every day x shift in the file (Report.gs): a failed check is written in the file's name
  // (the sheet's Rules tab keeps the result of its own last recalculation)
  var ckTxt = checkText_(checkRows_(ck.length ? ck : [{ day: rd, shift: SHIFTS_[0], rep: rep }]));
  if (/FAILED/.test(ckTxt)) out.rename(out.getName() + '  ·  CHECK FAILED');
  tm.push('finish ' + (Date.now() - t0));
  return { id: out.getId(), url: out.getUrl(), xlsx: 'https://docs.google.com/spreadsheets/d/' + out.getId() + '/export?format=xlsx', tabs: dt ? made.concat(['Data']) : made, name: out.getName(), ms: tm, rows: xl.data.length, check: ckTxt };
}

// The file's Search tab (Beda 09-12 07:43, D202; 09:20-09:21 D204: a cleaner page, many more matches, tabs across and
// matches down, each link lands on its row and highlights it): type anything (MO, SOI, FG, part, machine...) in C3. One
// column per tab: the tab (link), how many rows hold the text, then up to XL_SEARCH_K_ matches going down (row + what it says).
// A hidden helper tab 'Search Rows' keeps, per tab, a running count of the matching rows (one plain formula per row), so
// match k = MATCH(k, ...): fast plain Excel formulas, working with nothing running (Excel on a computer and on the phone).
var XL_SEARCH_TABS_ = ['Daily Report', 'MO Items', 'Pieces', 'Sources', 'Details', 'Machine Logs', 'Delayed MOs', 'MTR', 'TX Plan', 'MB Plan', 'LV Plan'];
var XL_SEARCH_K_ = 50, XL_SEARCH_HELP_ = 'Search Rows';
function xlSearch_(out) {
  var tabs = XL_SEARCH_TABS_.filter(function (n) { return out.getSheetByName(n); }), K = XL_SEARCH_K_, T = tabs.length;
  if (!T) return;
  var names = out.getSheets().map(function (x) { return x.getName(); }), di = names.indexOf('Dashboard');
  var s = out.insertSheet('Search', di + 1); // 0-based: right after the Dashboard (or first when there is none)
  var hp = out.insertSheet(XL_SEARCH_HELP_, out.getSheets().length); // moved last + hidden with the other helper tabs
  var G = '#093F2E', PALE = '#E8F1EC', LINE = '#D0D7DE', HINT = '#8A94A3', R0 = 8; // R0: the first match row
  var need = Math.max(R0 + K + 2, 12), cols = T + 2;
  if (s.getMaxRows() < need) s.insertRowsAfter(s.getMaxRows(), need - s.getMaxRows());
  if (s.getMaxColumns() < cols) s.insertColumnsAfter(s.getMaxColumns(), cols - s.getMaxColumns());
  s.setHiddenGridlines(true);
  s.setColumnWidth(1, 16); for (var c = 2; c <= T + 1; c++) s.setColumnWidth(c, 230); s.setColumnWidth(T + 2, 16);
  s.getRange(1, 2, 1, T).merge().setValue('ATC  ·  Search the whole file').setBackground(G).setFontColor('#FFFFFF').setFontSize(16).setFontWeight('bold').setVerticalAlignment('middle');
  s.getRange(2, 2, 1, T).merge().setValue('Type an MO, SOI, FG, BoM, part, machine or MTR number in the yellow box. Each tab below lists the rows that hold it: tap one to open that row, highlighted.')
    .setBackground(PALE).setFontColor(G).setFontStyle('italic').setWrap(true).setVerticalAlignment('middle');
  s.setRowHeight(1, 40); s.setRowHeight(2, 30); s.setRowHeight(3, 10); s.setRowHeight(4, 40); s.setRowHeight(5, 10);
  s.getRange('B4').setValue('Search  ▸').setFontSize(14).setFontWeight('bold').setFontColor(G).setHorizontalAlignment('right').setVerticalAlignment('middle');
  s.getRange('C4:F4').merge().setBackground('#FFF4C2').setBorder(true, true, true, true, false, false, G, SpreadsheetApp.BorderStyle.SOLID_THICK)
    .setFontSize(16).setFontWeight('bold').setNumberFormat('@').setVerticalAlignment('middle');
  var Q = '$C$4', hq = "'" + XL_SEARCH_HELP_ + "'!";
  s.getRange('G4').setFormula('=IF(' + Q + '="","",SUM(' + xlCol_(2) + '7:' + xlCol_(T + 1) + '7)&" rows found")').setFontColor(G).setFontWeight('bold').setVerticalAlignment('middle');
  tabs.forEach(function (n, i) {
    var sh = out.getSheetByName(n), N = Math.max(sh.getMaxRows(), 2), C = Math.min(sh.getMaxColumns(), 14), q = "'" + n.replace(/'/g, "''") + "'!";
    var cc = 2 + i, hc = xlCol_(i + 1), last = xlCol_(Math.max(C, 2));
    // helper column: row 1 = 0, row t + 1 = matching rows of the tab up to its row t
    if (hp.getMaxRows() < N + 1) hp.insertRowsAfter(hp.getMaxRows(), N + 1 - hp.getMaxRows());
    if (hp.getMaxColumns() < i + 1) hp.insertColumnsAfter(hp.getMaxColumns(), i + 1 - hp.getMaxColumns());
    var cat = []; for (var c2 = 1; c2 <= C; c2++) cat.push(q + 'R[-1]C' + c2);
    hp.getRange(1, i + 1).setValue(0);
    hp.getRange(2, i + 1, N, 1).setFormulaR1C1('=IF(Search!R4C3="",0,R[-1]C+ISNUMBER(SEARCH(Search!R4C3,' + cat.join('&"|"&') + ')))');
    var tot = hq + '$' + hc + '$' + (N + 1), col = hq + '$' + hc + '$1:$' + hc + '$' + (N + 1);
    s.getRange(6, cc).setFormula('=HYPERLINK("#' + q + 'B1","' + n + '  ▸")');
    s.getRange(7, cc).setFormula('=IF(' + Q + '="","",' + tot + ')');
    var fs = [];
    for (var k = 1; k <= K; k++) {
      var rr = '(MATCH(' + k + ',' + col + ',0)-1)', txt = [2, 3, 4].filter(function (x) { return x <= C; }).map(function (x) { return 'INDEX(' + q + '$' + xlCol_(x) + '$1:$' + xlCol_(x) + '$' + N + ',' + rr + ')'; }).join('&"  "&');
      fs.push(['=IF(OR(' + Q + '="",' + k + '>' + tot + '),"",HYPERLINK("#' + q + 'B"&' + rr + '&":' + last + '"&' + rr + ',"row "&' + rr + '&"   "&LEFT(TRIM(' + txt + '),48)))']);
    }
    s.getRange(R0, cc, K, 1).setFormulas(fs);
  });
  s.getRange(6, 2, 1, T).setBackground(G).setFontColor('#FFFFFF').setFontWeight('bold').setHorizontalAlignment('center');
  s.getRange(7, 2, 1, T).setBackground(PALE).setFontColor(G).setFontWeight('bold').setHorizontalAlignment('center').setNumberFormat('0" found"');
  s.getRange(R0, 2, K, T).setFontColor('#1155CC').setVerticalAlignment('middle');
  s.getRange(6, 2, K + 2, T).setBorder(true, true, true, true, true, true, LINE, SpreadsheetApp.BorderStyle.SOLID);
  for (var b = 0; b < K; b += 2) s.getRange(R0 + 1 + b, 2, 1, T).setBackground('#F7F9FA'); // light banding
  s.setRowHeights(6, 2, 26); s.setRowHeights(R0, K, 22);
  s.getRange(R0 + K + 1, 2, 1, T).merge().setValue('Up to ' + K + ' matches per tab. The Daily Report, MO Items, Pieces and Sources search the day picked on the Daily Report.').setFontColor(HINT).setFontStyle('italic');
  s.setFrozenRows(7); s.setActiveSelection('C4');
}

// ATC menu > report file (Beda 05-12 17:14): first ask which recorded day to export (default = the day on screen).
function reportFile() {
  var ss = ss_(), cur = ss.getSheetByName('Daily Report').getRange('N1').getDisplayValue();
  var days = ss.getSheetByName('Calc').getRange('BU2:BU401').getDisplayValues().map(function (r) { return r[0]; }).filter(String);
  if (days.indexOf(cur) < 0 && cur) days.unshift(cur);
  var esc = function (t) { return String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;'); };
  var h = '<div style="font-family:Arial;font-size:14px;line-height:1.8">Which day do you want to export?<br>' +
    '<select id="d" style="font-size:14px;padding:4px;min-width:220px">' + days.map(function (d) { return '<option' + (d === cur ? ' selected' : '') + '>' + esc(d) + '</option>'; }).join('') + '</select>' +
    '<br>' +
    '<button id="b" style="background:#093F2E;color:#fff;border:0;padding:8px 14px;border-radius:4px;font-size:14px" onclick="go()">Make the report file</button>' +
    '<div id="o" style="margin-top:10px"></div></div>' +
    '<script>function go(){var d=document.getElementById("d").value;document.getElementById("b").disabled=true;document.getElementById("o").innerHTML="Building the file for "+d+" (and the days before it in its month) … (about a minute)";' +
    'google.script.run.withSuccessHandler(function(r){document.getElementById("o").innerHTML=r;}).withFailureHandler(function(e){document.getElementById("o").innerHTML="Failed: "+e.message;document.getElementById("b").disabled=false;}).reportFileFor(d);}</script>';
  SpreadsheetApp.getUi().showModalDialog(HtmlService.createHtmlOutput(h).setWidth(460).setHeight(260), 'Report file');
}
function reportFileFor(day) {
  var r = makeReportFile_(String(day || ''));
  return r.name + '<br><a href="' + r.xlsx + '" target="_blank" style="background:#093F2E;color:#fff;padding:8px 14px;text-decoration:none;border-radius:4px">Download Excel</a>' +
    '&nbsp;&nbsp;<a href="' + r.url + '" target="_blank">Open in Google Sheets</a>';
}
function remoteReportFile(day) { return makeReportFile_(day || ''); }
function xlLog_(tm) { CacheService.getScriptCache().put('xlTm', tm.join(' | '), 3600); } // the report file's progress (ms per step), read by remoteXlLog
function remoteXlLog() { return CacheService.getScriptCache().get('xlTm'); }
function remoteInputs() { return JSON.stringify(readInputs_(ss_())); } // offline engine tests
function remotePick(tab, a1, value) { // test hook: a pick on any report tab's picker, like a person
  var ss = ss_(), sh = ss.getSheetByName(tab); sh.getRange(a1).setNumberFormat('@').setValue(value); // as text, like a pick from the list
  PICK_SRC_ = { tab: tab, a1: a1, shift: PICKERS_[tab][0] === a1 };
  var t = Date.now(); runReport_();
  return { ms: Date.now() - t, last: ss.getSheetByName('Calc').getRange('BT1').getDisplayValue() };
}
function remoteDashFile(id) { // test hook: a file with only the Dashboard (charts included), for a PDF preview; id = reuse that file
  var ss = ss_(), out = id ? SpreadsheetApp.openById(id) : SpreadsheetApp.create('ATC Dashboard preview'), old = out.getSheets();
  var src = ss.getSheetByName('Dashboard'), c = src.copyTo(out), rg = src.getDataRange();
  var vals = rg.getValues(); vals[0][1] = ''; // B1 = the logo image
  c.getRange(1, 1, rg.getNumRows(), rg.getNumColumns()).clearDataValidations(); // the pickers' lists are not in this file
  c.getRange(1, 1, rg.getNumRows(), rg.getNumColumns()).setValues(vals); // values: the store tabs are not in this file
  old.forEach(function (o) { out.deleteSheet(o); }); c.setName('Dashboard');
  return { id: out.getId(), charts: c.getCharts().length };
}


// All code (Beda 07-12 13:25): the plan tabs hold VALUES only. TX: B = status, BE = plan qty, BG = remaining; MB / LV:
// K = remaining and the TOT row; all from the engine, like the done cells. They were sheet formulas that repeated the
// engine's rules (the TX status formula still said 'Not Started' after the engine counted any stage as started).
// The formulas were replaced once (07-12); a formula typed back into one of these cells goes at the next change of its value.
function planValues_(s, tab, P, po) {
  if (P.lastData - 3 <= 0) return;
  function v(x) { return x === undefined ? '' : x; }
  if (tab === 'TX') {
    put_(s, 4, P.status + 1, po.status.map(function (r) { return [v(r[0])]; }));
    // BE planned, BF Done, BG remaining, BH Achievement = the average of the MO's components' achievement (Beda 07-12 09:28)
    put_(s, 4, P.sumCol + 1, po.sum.map(function (r) { return [v(r[0]), v(r[1]), v(r[2]), v(r[3])]; }));
  } else {
    put_(s, 4, P.qty + 3, po.dk.map(function (r) { return [v(r[1])]; }));
    if (P.totRow >= 0 && po.tot) put_(s, P.totRow + 1, P.totFrom + 1, [po.tot]);
  }
}

// MB / LV Plan sub-items under the plan (Beda 05-12 21:37): values every recalc, formats only when the block layout changes.
var SUB_ROWS_ = 400;
function subItems_(s, tab, sub) {
  if (!s || !sub.start) return;
  var r0 = sub.start, C0 = 5, W = 11, rows = sub.rows.map(function (r) { var v = r.slice(1); while (v.length < W) v.push(''); return v.slice(0, W); });
  if (s.getMaxRows() < r0 + SUB_ROWS_) s.insertRowsAfter(s.getMaxRows(), r0 + SUB_ROWS_ - s.getMaxRows());
  var all = rows.slice(); while (all.length < SUB_ROWS_) all.push(new Array(W).join('.').split('.').map(function () { return ''; }));
  put_(s, r0, C0, all);
  var props = PropertiesService.getDocumentProperties(), sig = sub.rows.map(function (r) { return r[0]; }).join('') + '|' + r0 + '|v3';
  if (props.getProperty('subSig_' + tab) === sig) return;
  var area = s.getRange(r0, C0, SUB_ROWS_, W);
  area.breakApart(); area.setBackground(null).setFontColor('#0C121D').setFontWeight('normal').setFontSize(8).setFontFamily('Poppins').setBorder(false, false, false, false, false, false)
    .setHorizontalAlignment('center').setVerticalAlignment('middle').setNumberFormat('#,##0');
  s.setRowHeights(r0, SUB_ROWS_, 21);
  sub.rows.forEach(function (r, i) {
    var row = r0 + i, t = r[0], rg = s.getRange(row, C0, 1, W);
    if (t === 'T') { s.getRange(row, C0).setFontSize(11).setFontWeight('bold').setFontColor('#093F2E').setHorizontalAlignment('left'); s.setRowHeight(row, 30); }
    else if (t === 'M') { rg.setBackground('#093F2E').setFontColor('#FFFFFF').setFontWeight('bold').setFontSize(9); s.getRange(row, C0).setHorizontalAlignment('left'); s.getRange(row, C0 + 2, 1, W - 2).merge().setHorizontalAlignment('left'); s.setRowHeight(row, 24); }
    else if (t === 'H') { rg.setBackground('#DDEFE4').setFontColor('#093F2E').setFontWeight('bold'); s.getRange(row, C0).setHorizontalAlignment('left'); s.getRange(row, C0 + 7, 1, 4).setBackground('#FCE8E6').setFontColor('#9C1C1C'); }
    else if (t === 'R') {
      rg.setBorder(null, null, true, null, null, null, '#E2E8E4', SpreadsheetApp.BorderStyle.SOLID);
      s.getRange(row, C0).setHorizontalAlignment('left').setFontWeight('bold').setFontColor('#093F2E');
      s.getRange(row, C0 + 2).setHorizontalAlignment('left');
      s.getRange(row, C0 + 3, 1, 4).setBackground('#F5FAF7');
    }
  });
  // colours that follow the values: left > 0 red, 0 grey; 'Now at' green when Finished, amber otherwise
  var rules = s.getConditionalFormatRules().filter(function (cf) { return !cf.getRanges().some(function (x) { return x.getRow() === r0 && x.getColumn() === C0 + 7; }); });
  rules = rules.filter(function (cf) { return !cf.getRanges().some(function (x) { return x.getRow() === r0 && x.getColumn() === C0 + 2; }); });
  var L = s.getRange(r0, C0 + 7, SUB_ROWS_, 4), N = s.getRange(r0, C0 + 2, SUB_ROWS_, 1), l1 = 'L' + r0, h1 = '$H' + r0, g1 = '$G' + r0;
  rules.push(SpreadsheetApp.newConditionalFormatRule().whenFormulaSatisfied('=AND(ISNUMBER(' + l1 + '),' + l1 + '>0)').setFontColor('#C00000').setBold(true).setRanges([L]).build());
  rules.push(SpreadsheetApp.newConditionalFormatRule().whenFormulaSatisfied('=AND(ISNUMBER(' + l1 + '),' + l1 + '=0)').setFontColor('#9AA5A0').setRanges([L]).build());
  rules.push(SpreadsheetApp.newConditionalFormatRule().whenFormulaSatisfied('=AND(ISNUMBER(' + h1 + '),' + g1 + '="Finished")').setFontColor('#1A8150').setBold(true).setRanges([N]).build());
  rules.push(SpreadsheetApp.newConditionalFormatRule().whenFormulaSatisfied('=AND(ISNUMBER(' + h1 + '),' + g1 + '<>"Finished")').setFontColor('#B26A00').setBold(true).setRanges([N]).build());
  s.setConditionalFormatRules(rules);
  props.setProperty('subSig_' + tab, sig);
}
// test hook: type values on Delayed MOs like a person (a1 range, 2-D values), then recalculate
function remoteDlType(a1, vals) {
  var sh = ss_().getSheetByName('Delayed MOs'), rg = sh.getRange(a1); rg.setValues(vals);
  var ok = dlSave_({ range: rg }); runRecalc_('remote', 300000);
  return JSON.stringify({ ok: ok, formula: rg.getFormulas()[0][0].slice(0, 30), rows: rg.getDisplayValues() });
}
