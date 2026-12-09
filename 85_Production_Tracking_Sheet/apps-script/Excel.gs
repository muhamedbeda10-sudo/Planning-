// ---------- Report file as Excel (Beda 07-12 04:52, D101) ----------
// The file holds the agreed management sheets with SIMPLE formulas a person can follow (no hidden store, no INDEX chains):
//   Production Report : every Day / Night / Total cell = SUMIFS over the 'Data' tab (the day's whole units, one row per
//                       code + item + stage + shift) ; manpower = SUMIFS over the same tab, Total Man Power = Absent + Present
//   SOI MO Report     : the plan view ('All days'); Remaining = Planned - Completed to date, Achievement = to date / planned,
//                       block totals = SUM
//   SOI Day           : the same report filtered to the MOs worked that day; day total = Day + Night, Remaining, totals = SUM
//   Machine Logs      : Total = Day + Night, machine total = SUM of its lines, stage total = SUMIF of the lines
//   Delayed MOs       : Left = Planned - Done, Days late = report date - due date, Achieved = Done / Planned
//   MTR               : cards = SUMIF of the supplied lines, Gap = Supplied - Planned, total = SUM
// The rest (names, notes, status, dates, per-MO facts) are plain values. A formula is written only when it gives the same
// value the engine shows; otherwise the cell keeps the value (so the file always says what the sheet says).
var XL_ZERO_ = '0;-0;;@'; // zero shows blank, like the sheet
var XL_PCT_ = '0%';
var XL_DATE_ = 'dd-mm-yyyy';
var XL_BUDGET_ = 170000; // ms: older days of the month stop being added to the file after this (Apps Script stops at 6 min)
// [tab in the file, source tab in the sheet, view part with simple formulas | null, store parts written as values]
// Mix (Beda 07-12 07:22, D107): the old report tabs (Dashboard, Daily Report, Machine Logs, TX / MB / LV Plan) + the new
// Delayed MOs and MTR, + 'MO Items' (the per-MO item tables, off the Daily Report since Beda 07-12 07:26). The order is the
// file's tab order: Delayed MOs = sheet 4, MTR next (Beda 06-12 13:36).
// A null view part = a copy of the sheet tab that keeps its views over a hidden store of the blocks of every recorded day of
// the report month up to the report day x every shift (xlStore_; Beda 07-12 07:49 'cumulative'), so the day + shift pickers
// work in the file as on the sheet (Daily Report N1 / I1 drive every tab until a tab's own picker is used; the Dashboard
// day picker also takes the month); its own formulas stay (plans: status, remaining, achievement). PR / SOA / SO and the
// simple-formula views of MC / DL / MT (xlPR_, xlSOA_, xlSO_, xlMC_, xlDL_, xlMT_: one day only) are out for now.
var XL_TABS_ = [['Dashboard', 'Dashboard', null, ['DASH']], ['Daily Report', 'Daily Report', null, ['DR', 'DRS']],
  ['Machine Logs', 'Machine Logs', null, ['MC', 'MCT']], ['Delayed MOs', 'Delayed MOs', null, ['DL', 'DLT']], ['MTR', 'MTR', null, ['MT', 'MTT']],
  ['MO Items', 'MO Items', null, ['DMI']], ['Pieces', 'Pieces', null, ['PC', 'PCT']], ['Sources', 'Sources', null, ['SR', 'SRT']], ['Details', 'Details', null, []],
  ['TX Plan', 'TX Plan', null, []], ['MB Plan', 'MB Plan', null, []], ['LV Plan', 'LV Plan', null, []]];
// rows hidden on the sheet that stay hidden in the file ([first row, count]): the Daily Report 'Summary by line' (Beda 07-12
// 08:12) and the Dashboard 'THE REPORT DAY' tiles (Beda 07-12 08:30)
var XL_HIDE_ = { 'Daily Report': [[3, 9]], 'Dashboard': [[17, 5], [23, 1]] };
var XL_TOP_ = { PR: null, SOA: 'SOT', SO: 'SOT', MC: 'MCT', DL: 'DLT', MT: 'MTT' }; // the line at E2

function xlCol_(c) { var s = ''; while (c > 0) { var m = (c - 1) % 26; s = String.fromCharCode(65 + m) + s; c = (c - 1 - m) / 26; } return s; }
function xlNum_(x) { return typeof x === 'number' ? x : 0; }
function xlDmy_(s) { // '08-09-2026' -> date serial (days since 30-12-1899, same as Sheets / Excel); null when not a date
  var m = /^(\d{2})-(\d{2})-(\d{4})$/.exec(String(s)); if (!m) return null;
  return Math.round((Date.UTC(+m[3], +m[2] - 1, +m[1]) - Date.UTC(1899, 11, 30)) / 86400000);
}
function xlPctTxt_(x) { return Math.round(x * 100) + '%'; }

// parts = rsParts_(engine result for 'Shift: Day + Night'); returns { views: {part: {r0, c0, w, vals, fmts}}, data: [[...]] }
function xlBuild_(parts, rd) {
  var data = [], views = {};
  XL_TABS_.forEach(function (t) {
    var p = t[2]; if (!p) return;
    var rows = parts[p] || [], meta = RS_VIEWS_.filter(function (v) { return v.part === (p === 'SOA' ? 'SO' : p); })[0];
    var w = meta.w, vals = rows.map(function (r) { var a = []; for (var j = 0; j < w; j++) a.push(r[j] === null || r[j] === undefined ? '' : r[j]); return a; });
    var fmts = vals.map(function (r) { return r.map(function () { return ''; }); });
    var V = { r0: meta.r0, c0: meta.c0, w: w, vals: vals, fmts: fmts, src: rows };
    ({ PR: xlPR_, SOA: xlSOA_, SO: xlSO_, MC: xlMC_, DL: xlDL_, MT: xlMT_ })[p](V, data, rd);
    vals.forEach(function (r, i) { r.forEach(function (x, j) { if (typeof x === 'string' && x !== '' && x.charAt(0) !== '=' && !fmts[i][j]) fmts[i][j] = '@'; }); }); // text stays text ('Nov-2026' is not a date)
    views[p] = V;
  });
  return { views: views, data: data };
}

// A copied sheet tab (c, from src) for the file: filter off, every row shown, no lists; a formula that reads only tabs of the
// file (names) stays, the rest (logo, other tabs) become their values. The views get their formulas after (xlViewRows_).
function xlCopyTab_(src, c, names) {
  var flt = c.getFilter(); if (flt) flt.remove();
  var mr = c.getMaxRows(), mc = c.getMaxColumns();
  c.showRows(1, mr); SpreadsheetApp.flush(); // a write to a hidden row is dropped
  c.getRange(1, 1, mr, mc).clearDataValidations(); // lists read tabs the file does not have; the shift picker is set again after
  var lr = c.getLastRow(), lc = c.getLastColumn();
  if (lr && lc) {
    var f = c.getRange(1, 1, lr, lc).getFormulas(), d = null;
    for (var i = 0; i < lr; i++) for (var j = 0; j < lc; j++) {
      var fx = f[i][j]; if (!fx) continue;
      var refs = (fx.match(/'([^']+)'!|\b([A-Za-z_][A-Za-z0-9_]*)!/g) || []).map(function (m) { return m.replace(/^'|'?!$/g, ''); });
      if (!/\b(IMAGE|TODAY|NOW|IMPORTRANGE|RAND|RANDBETWEEN)\(/i.test(fx) && refs.every(function (r) { return names[r]; })) continue;
      if (!d) d = src.getRange(1, 1, lr, lc).getDisplayValues();
      c.getRange(i + 1, j + 1).setValue(/^=IMAGE\(/i.test(fx) ? '' : d[i][j]);
    }
  }
}
// The hidden store of the file (same layout as the sheet's 'Report Rows' / 'Report Index'): entries [{base, shift, ps, month}]
// (base = day text or month label, ps = rsParts_ blocks) give the blocks of the given parts; a whole-day view's part (no
// shift picker) only under the first shift, as on the sheet. One lookup row per view (row = its place in RS_VIEWS_, as the
// view formulas expect); views of other parts get a blank row. Returns the lookups (written once the tabs are in the file:
// the keys read their pickers) and each part's blocks (for xlFit_).
function xlStore_(rr, ix, entries, parts) {
  var vals = [], keys = [], blocks = {}, whole = {};
  RS_VIEWS_.forEach(function (v) { if (v.sh === null) whole[v.part] = 1; });
  entries.forEach(function (o) {
    parts.forEach(function (p) {
      if (o.month && p !== 'DASH') return; // a month entry holds only the Dashboard
      if (whole[p] && o.shift !== SHIFTS_[0]) return;
      var rows = o.ps[p] && o.ps[p].length ? o.ps[p] : [['']];
      keys.push(["'" + o.base + '|' + o.shift + '|' + p, vals.length + 2, rows.length]);
      (blocks[p] = blocks[p] || []).push(rows);
      rsPad_(rows).forEach(function (r) { vals.push([''].concat(r)); });
    });
  });
  if (rr.getMaxRows() < vals.length + 1) rr.insertRowsAfter(rr.getMaxRows(), vals.length + 1 - rr.getMaxRows());
  if (rr.getMaxColumns() < RS_W_ + 1) rr.insertColumnsAfter(rr.getMaxColumns(), RS_W_ + 1 - rr.getMaxColumns());
  if (ix.getMaxRows() < keys.length + 1) ix.insertRowsAfter(ix.getMaxRows(), keys.length + 1 - ix.getMaxRows());
  if (ix.getMaxColumns() < 12) ix.insertColumnsAfter(ix.getMaxColumns(), 12 - ix.getMaxColumns());
  for (var i = 0; i < vals.length; i += 4000) rr.getRange(2 + i, 1, Math.min(4000, vals.length - i), RS_W_ + 1).setValues(vals.slice(i, i + 4000));
  ix.getRange(2, 1, keys.length, 3).setValues(keys);
  var look = [['View', 'Key (from the pickers)', 'First row', 'Rows']];
  RS_VIEWS_.forEach(function (v, i) {
    if (parts.indexOf(v.part) < 0) { look.push(['', '', '', '']); return; }
    var t = "'" + v.tab + "'!", r = i + 2, sh = v.sh ? '"|"&' + t + abs_(v.sh) + '&"|' : '"|' + SHIFTS_[0] + '|';
    look.push([v.part, v.dash ? rsDashKey_(t) : '=' + t + abs_(v.dy) + '&' + sh + v.part + '"',
      '=IFERROR(VLOOKUP(H' + r + ',$A:$C,2,FALSE),0)', '=IFERROR(VLOOKUP(H' + r + ',$A:$C,3,FALSE),0)']);
  });
  return { look: look, blocks: blocks };
}

// The copied tabs hold the sheet's values; in the file every view becomes INDEX formulas over the file's own store, so its
// pickers work with no script. List views: formulas as far as the longest block in the file (another day can be busier than
// the one on screen), the rest of the view emptied. The Dashboard: every cell some block of the file uses (not under a
// merge, not a picker); the sheet's other view cells are emptied.
function xlViewRows_(out, blocks, xw) {
  var props = PropertiesService.getDocumentProperties(), done = [];
  RS_VIEWS_.forEach(function (v, i) {
    var sh = out.getSheetByName(v.tab), bs = blocks[v.part]; if (!sh || !bs) return;
    var f = rsFormula_(v, i);
    if (v.dash) {
      var g = sh.getRange(1, 1, Math.max(1, sh.getLastRow()), v.w).getFormulas(), hid = rsMergeHidden_(sh), a1 = {}, old = [], mr = sh.getMaxRows();
      JSON.parse(props.getProperty('rsN_' + v.part) || '[]').forEach(function (rc) {
        if (rc[0] <= mr && !hid[rc[0] + ',' + rc[1]] && !(g[rc[0] - 1] && g[rc[0] - 1][rc[1] - 1])) old.push(xlCol_(rc[1]) + rc[0]);
      });
      if (old.length) sh.getRangeList(old).clearContent();
      bs.forEach(function (b) { b.forEach(function (r, k) { r.forEach(function (x, j) {
        if (x === '' || hid[(k + 1) + ',' + (j + 1)] || (g[k] && g[k][j])) return;
        a1[xlCol_(j + 1) + (k + 1)] = 1;
      }); }); });
      var l = Object.keys(a1); if (l.length) sh.getRangeList(l).setFormula(f);
      done.push(v.part + '+' + l.length);
      return;
    }
    var mx = v.fixed || Math.max.apply(null, bs.map(function (b) { return b.length; })), w = (xw && xw[v.part]) || v.w;
    var mr = sh.getMaxRows(), need = v.r0 + mx - 1;
    if (mr < need) { sh.insertRowsAfter(mr, need - mr); mr = need; }
    if (!v.fixed && mr > need) sh.getRange(need + 1, v.c0, mr - need, w).clearContent();
    sh.getRange(v.r0, v.c0, mx, w).setFormula(f);
    done.push(v.part + ':' + mx);
  });
  return done.join(' ') || 'ok';
}

// Everything readable in Excel without widening by hand (Beda 07-12 07:42 / 07:44). Excel does not grow a row for wrapped
// text, a merge never spills into the next cells, a number or date that does not fit shows '####', and a hidden column with
// wrapped text can blow a row up. So, per tab (widths only when cols is true; never column A = row tags, never hidden ones):
//   - a column is widened to its longest number / date, to its longest word in a wrapped cell, and to a whole text that
//     cannot spill (the next cell is not empty), at most 260 px;
//   - hidden columns do not wrap;
//   - each row gets the height of its tallest wrapped text (merges: their width), never less than 21 px; rows from 'from'
//     down are set to that height (a too-tall row shrinks), rows above only grow.
// Widths are estimated from the font size (on the wide side: the reader's Excel may not have the sheet's font).
// ext (optional): the other days' / shifts' blocks of the tab's views, [{r0, c0, rows}]: widths fit every day, heights see below.
function xlFit_(sh, cols, from, ext) {
  var lr = sh.getLastRow(), lc = sh.getLastColumn(); if (!lr || !lc) return '';
  var alt = {}; // 'i,j' (0-based) -> the longest text any block puts there
  (ext || []).forEach(function (b) {
    b.rows.forEach(function (r, k) { r.forEach(function (x, m) {
      if (x === '' || x === null || x === undefined || b.c0 + m > lc) return;
      var key = (b.r0 - 1 + k) + ',' + (b.c0 - 1 + m), t = rsLinkText_(String(x)); // a piece link: its shown text
      if (!alt[key] || t.length > alt[key].length) alt[key] = t;
      if (b.r0 + k > lr) lr = b.r0 + k;
    }); });
  });
  lr = Math.min(lr, sh.getMaxRows());
  var rg = sh.getRange(1, 1, lr, lc), fx = rg.getFormulas(), d = rg.getDisplayValues(), v = rg.getValues(), wr = rg.getWrapStrategies().map(function (r) { return r.map(function (x) { return x === SpreadsheetApp.WrapStrategy.WRAP; }); }), fs = rg.getFontSizes(), fw = rg.getFontWeights();
  var w = [], hid = [], span = {}, inM = {}, ch = 0;
  for (var j = 1; j <= lc; j++) { w.push(sh.getColumnWidth(j)); hid.push(sh.isColumnHiddenByUser(j)); }
  rg.getMergedRanges().forEach(function (m) {
    var px = 0; for (var j = m.getColumn(); j <= m.getLastColumn(); j++) px += hid[j - 1] ? 0 : w[j - 1];
    span[m.getRow() + ',' + m.getColumn()] = { px: px, rows: m.getNumRows() };
    for (var r = m.getRow(); r <= m.getLastRow(); r++) for (var c = m.getColumn(); c <= m.getLastColumn(); c++) inM[r + ',' + c] = 1;
  });
  function cw(i, j) { return (fs[i][j] || 10) * 0.7 * 96 / 72 * (fw[i][j] === 'bold' ? 1.08 : 1); } // px per character
  var hidW = [];
  hid.forEach(function (h, j) { if (h) hidW.push(sh.getRange(1, j + 1, lr, 1).getA1Notation()); });
  if (hidW.length) sh.getRangeList(hidW).setWrap(false);
  if (cols) for (var j = 1; j < lc; j++) {
    if (hid[j]) continue;
    var need = 0;
    for (var i = 0; i < lr; i++) {
      var t = d[i][j], a = alt[i + ',' + j]; if ((!t && !a) || inM[(i + 1) + ',' + (j + 1)]) continue;
      var c = cw(i, j), x = 0;
      if (wr[i][j]) x = Math.max.apply(null, (t + ' ' + (a || '')).split(/\s+/).map(function (s) { return s.length; })) * c;
      else if (!t) continue;
      else if (typeof v[i][j] === 'number' || v[i][j] instanceof Date) x = t.length * c;
      // boxed in, cannot spill: Excel spills text only into an EMPTY cell, and a formula showing '' (every view cell) is not empty
      else if ((j + 1 < lc && (d[i][j + 1] !== '' || fx[i][j + 1])) || d[i][j - 1] !== '') x = t.length * c;
      need = Math.max(need, x + 10);
    }
    need = Math.min(260, Math.ceil(need));
    if (need > w[j]) { sh.setColumnWidth(j + 1, need); w[j] = need; ch++; }
  }
  var hNeed = [];
  for (var i = 0; i < lr; i++) {
    var h = 0;
    for (var j = 0; j < lc; j++) {
      var t = d[i][j], a = alt[i + ',' + j], sp = span[(i + 1) + ',' + (j + 1)];
      // heights: a list view's rows (from 'from' down) fit the day the file opens on (Excel does not re-fit rows after a pick,
      // and the tallest text of any day on every row made the report day patchy); rows above it (headers, Dashboard) fit every day
      if (a && a.length > String(t).length && i + 1 < from) t = a;
      if (!t || hid[j] || (sp && sp.rows > 1) || (!sp && !wr[i][j])) continue;
      if (!sp && inM[(i + 1) + ',' + (j + 1)]) continue;
      var px = Math.max((sp ? sp.px : w[j]) - 8, 20), c = cw(i, j), lines = 0;
      String(t).split('\n').forEach(function (p) { lines += Math.max(1, Math.ceil(p.length * c / px)); });
      if (lines > 1 && !wr[i][j]) sh.getRange(i + 1, j + 1).setWrap(true);
      h = Math.max(h, Math.ceil(lines * (fs[i][j] || 10) * 96 / 72 * 1.4 + 8));
    }
    hNeed.push(h);
  }
  var tg = hNeed.map(function (h, i) { // the height to set, or 0 = leave the row as it is
    if (i + 1 >= from) return Math.max(21, h);
    return h && h > sh.getRowHeight(i + 1) ? h : 0;
  });
  var runs = 0;
  for (var i = 0; i < lr;) {
    if (!tg[i]) { i++; continue; }
    var k = i; while (k + 1 < lr && tg[k + 1] === tg[i]) k++;
    sh.setRowHeights(i + 1, k - i + 1, tg[i]); runs++; i = k + 1;
  }
  return ch + ' cols, ' + runs + ' row runs';
}

function xlSum_(L, a, b) { return '=SUM(' + L + a + ':' + L + b + ')'; }
// a total cell becomes SUM(rows a..b of its column) only when that sum is what the engine shows
function xlTot_(V, i, j, a, b, test) {
  var t = 0; for (var R = a; R <= b; R++) { var r = V.src[R - V.r0]; if (!test || test(r)) t += xlNum_(r[j]); }
  if (t === xlNum_(V.src[i][j]) && (typeof V.src[i][j] === 'number' || V.src[i][j] === '')) return true;
  return false;
}
// text that SUMIFS reads as a pattern (wildcards, comparisons) or Excel reads as 0 (blank) cannot be a criterion
function xlCrit_(x) { x = String(x); return x !== '' && !/[*?~]/.test(x) && !/^[<>=]/.test(x); }

// Production Report: blocks of G (stages) / H (Day Night Total) / D rows; X:Z = manpower (label, Day, Night)
function xlPR_(V, data) {
  var v = V.vals, f = V.fmts, r0 = V.r0, BLK = { T: 'Tank', U: 'USS', M: 'Meter Box' }, G = 0, H = 0, stages = [], blk = '', lab = {};
  // the code a data row counts under: its own CODE cell, or (meter box) the FG / BOM header row above it, tag 'B' (D102)
  var cR = [], bR = 0; v.forEach(function (r, i) { var k = String(r[0]).charAt(1).toUpperCase(); if (k === 'G') bR = 0; if (k === 'B') bR = i + 1; cR[i] = bR ? bR - 1 : i; });
  var seen = {}; v.forEach(function (r, i) { if (String(r[0]).charAt(1).toUpperCase() === 'D') { var q = String(v[cR[i]][2]) + '|' + String(r[3]); seen[q] = (seen[q] || 0) + 1; } });
  v.forEach(function (r, i) { var t = String(r[0]); if (t.charAt(1).toUpperCase() !== 'G' && r[23] !== '' && (typeof r[24] === 'number' || typeof r[25] === 'number')) lab[t.charAt(0) + '|' + r[23]] = i; });
  v.forEach(function (r, i) {
    var R = r0 + i, t = String(r[0]), k = t.charAt(1).toUpperCase(), b = t.charAt(0);
    if (k === 'G') { G = R; blk = BLK[b] || ''; stages = []; for (var s = 4; s <= 19; s += 3) if (r[s] !== '') stages.push(s); return; } // stage title = first cell of its Day | Night | Total group
    if (k === 'H') H = R; // (its X:Z holds the first manpower line)
    if (!G || !H) return;
    var gRow = v[G - r0], hRow = v[H - r0];
    var code = v[cR[i]][2], cRef = cR[i] === i ? '$C' + R : '$C$' + (r0 + cR[i]);
    if (k === 'D' && xlCrit_(code) && xlCrit_(r[3]) && seen[String(code) + '|' + String(r[3])] === 1) stages.forEach(function (s) {
      for (var j = s; j <= s + 2; j++) {
        if (r[j] !== '' && typeof r[j] !== 'number') continue; // text in a number cell: keep it
        if (typeof r[j] === 'number' && r[j] !== 0) data.push([blk, code, r[3], gRow[s], hRow[j], r[j]]);
        v[i][j] = '=SUMIFS(Data!$F:$F,Data!$B:$B,' + cRef + ',Data!$C:$C,$D' + R + ',Data!$D:$D,$' + xlCol_(s + 1) + '$' + G + ',Data!$E:$E,' + xlCol_(j + 1) + '$' + H + ')';
        f[i][j] = XL_ZERO_;
      }
    });
    if (xlCrit_(r[23]) && lab[b + '|' + r[23]] === i) [24, 25].forEach(function (j) {
      if (typeof r[j] !== 'number') return;
      var L = xlCol_(j + 1), ia = lab[b + '|Total Absent'], ip = lab[b + '|Total Present'];
      if (r[23] === 'Total Man Power' && ia !== undefined && ip !== undefined && xlNum_(V.src[ia][j]) + xlNum_(V.src[ip][j]) === r[j] && typeof V.src[ia][j] === 'number' && typeof V.src[ip][j] === 'number') {
        v[i][j] = '=' + L + (r0 + ia) + '+' + L + (r0 + ip); return;
      }
      if (r[j] !== 0) data.push([blk, '', r[23], 'Manpower', gRow[j], r[j]]);
      v[i][j] = '=SUMIFS(Data!$F:$F,Data!$A:$A,"' + blk + '",Data!$D:$D,"Manpower",Data!$C:$C,$X' + R + ',Data!$E:$E,' + L + '$' + G + ')';
    });
  });
}

function xlTag_(r) { return String(r[0]).toUpperCase(); } // a lower-case tag = the same row in a shaded band (Engine bandRows)
function xlIsPQ_(r) { var t = xlTag_(r); return t === 'P' || t === 'Q'; }
function xlIsRow_(t) { return t === 'K' || t === 'D' || t === 'R'; }
function xlPctF_(num, den, R) { return '=IF(' + den + R + '>0,MIN(1,' + num + R + '/' + den + R + '),"")'; }

// SOI plan view: E Plan, F Planned, G this month, H to date, I remaining, J achievement
function xlSOA_(V) {
  var v = V.vals, f = V.fmts, s = 0;
  v.forEach(function (r, i) {
    var R = V.r0 + i, t = r[0];
    if (t === 'H') s = R + 1;
    if (xlIsRow_(t)) {
      if (xlNum_(r[5]) - xlNum_(r[7]) === r[8]) v[i][8] = '=F' + R + '-H' + R;
      if (r[9] === (r[5] ? xlPctTxt_(Math.min(1, r[7] / r[5])) : '')) { v[i][9] = xlPctF_('H', 'F', R); f[i][9] = XL_PCT_; }
    }
    if (t === 'Z' && s) {
      [5, 6, 7, 8].forEach(function (j) { if (xlTot_(V, i, j, s, R - 1)) v[i][j] = xlSum_(xlCol_(j + 1), s, R - 1); });
      var tf = xlNum_(r[5]), th = xlNum_(r[7]);
      if (r[9] === (tf ? xlPctTxt_(Math.min(1, th / tf)) : '')) { v[i][9] = xlPctF_('H', 'F', R); f[i][9] = XL_PCT_; }
      s = 0;
    }
  });
}

// SOI day view: E Planned, F Day, G Night, H day total, I to date, J remaining
function xlSO_(V) {
  var v = V.vals, f = V.fmts, s = 0;
  v.forEach(function (r, i) {
    var R = V.r0 + i, t = r[0];
    if (t === 'H') s = R + 1;
    if (xlIsRow_(t)) {
      if (xlNum_(r[5]) + xlNum_(r[6]) === xlNum_(r[7])) { v[i][7] = '=F' + R + '+G' + R; f[i][7] = XL_ZERO_; }
      if (xlNum_(r[4]) - xlNum_(r[8]) === r[9]) v[i][9] = '=E' + R + '-I' + R;
    }
    if (t === 'Z' && s) { [4, 5, 6, 7, 8, 9].forEach(function (j) { if (xlTot_(V, i, j, s, R - 1)) v[i][j] = xlSum_(xlCol_(j + 1), s, R - 1); }); s = 0; }
  });
}

// Machine Logs: H Day, I Night, J Total; P = a machine's first line, Q = its next lines, M = machine total, Z = stage total
function xlMC_(V) {
  var v = V.vals, f = V.fmts, s = 0, m = 0;
  v.forEach(function (r, i) {
    var R = V.r0 + i, t = xlTag_(r);
    if (t === 'H') s = R + 1;
    if (t === 'P') m = R;
    if (t === 'P' || t === 'Q') {
      if (xlNum_(r[7]) + xlNum_(r[8]) === xlNum_(r[9])) v[i][9] = '=H' + R + '+I' + R;
      [7, 8, 9].forEach(function (j) { f[i][j] = XL_ZERO_; });
    }
    if (t === 'M' && m) [7, 8, 9].forEach(function (j) { if (xlTot_(V, i, j, m, R - 1)) v[i][j] = xlSum_(xlCol_(j + 1), m, R - 1); });
    if (t === 'Z' && s) [7, 8, 9].forEach(function (j) {
      if (!xlTot_(V, i, j, s, R - 1, xlIsPQ_)) return;
      var L = xlCol_(j + 1), a = '$A$' + s + ':$A$' + (R - 1), c = L + '$' + s + ':' + L + '$' + (R - 1);
      v[i][j] = '=SUMIF(' + a + ',"P",' + c + ')+SUMIF(' + a + ',"Q",' + c + ')';
    });
  });
}

// Delayed MOs: E Planned, F Done, G Left, H Due, I Days late, J Achieved, N Expected delivery; C2 = the report date
function xlDL_(V, data, rd) {
  var v = V.vals, f = V.fmts;
  v.forEach(function (r, i) {
    var R = V.r0 + i; if (r[0] !== 'D') return;
    if (xlNum_(r[4]) - xlNum_(r[5]) === r[6]) v[i][6] = '=E' + R + '-F' + R;
    var due = xlDmy_(r[7]); if (due !== null) { v[i][7] = due; f[i][7] = XL_DATE_; if (typeof r[8] === 'number' && rd - due === r[8]) v[i][8] = '=$C$2-H' + R; }
    var exp = xlDmy_(r[13]); if (exp !== null) { v[i][13] = exp; f[i][13] = XL_DATE_; }
    if (r[4] > 0 && r[9] === xlPctTxt_(Math.min(1, r[5] / r[4]))) { v[i][9] = xlPctF_('F', 'E', R); f[i][9] = XL_PCT_; }
  });
}

// MTR: K1 / K2 cards (label over number), G rows = weekly plan vs supplied (F planned, G supplied, H gap), Z = their total,
// P / Q rows = the supplied lines (D product, E qty)
function xlMT_(V) {
  var v = V.vals, f = V.fmts, r0 = V.r0, a = 0, b = 0, g = 0;
  v.forEach(function (r, i) { if (xlIsPQ_(r)) { if (!a) a = r0 + i; b = r0 + i; } });
  function sumOf(test) { var t = 0; v.forEach(function (r) { if (xlIsPQ_(r) && test(r)) t += xlNum_(r[4]); }); return t; }
  v.forEach(function (r, i) {
    var R = r0 + i, t = xlTag_(r);
    if (t === 'K2' && a && i && v[i - 1][0] === 'K1') r.forEach(function (x, j) {
      var L = v[i - 1][j], A = '$A$' + a + ':$A$' + b, E = '$E$' + a + ':$E$' + b;
      if (j === 0 || typeof x !== 'number') return;
      if (L === 'Pieces supplied' && sumOf(function () { return true; }) === x) v[i][j] = '=SUMIF(' + A + ',"P",' + E + ')+SUMIF(' + A + ',"Q",' + E + ')';
      else if (L !== 'MTRs' && sumOf(function (q) { return q[3] === L; }) === x) v[i][j] = '=SUMIF($D$' + a + ':$D$' + b + ',' + xlCol_(j + 1) + (R - 1) + ',' + E + ')';
    });
    if (t === 'G') { if (!g) g = R; if (xlNum_(r[6]) - xlNum_(r[5]) === r[7]) v[i][7] = '=G' + R + '-F' + R; }
    if (t === 'Z' && g) { [5, 6, 7].forEach(function (j) { if (xlTot_(V, i, j, g, R - 1)) v[i][j] = xlSum_(xlCol_(j + 1), g, R - 1); }); g = 0; }
  });
}
