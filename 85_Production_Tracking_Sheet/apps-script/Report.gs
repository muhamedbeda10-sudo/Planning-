// ---------- Report store + value views (Beda 07-12 13:25: ALL CODE, supersedes the 06-12 hybrid) ----------
// The script computes every report tab for each recorded day x shift (the newest RS_DAYS_ days + the picked day) and
// keeps the rows in the hidden tab 'Report Rows' (one block per tab part, each distinct block stored once).
// 'Report Index' A:E = one slot per 'day|shift|part': first row, rows, content hash, rows reserved. A block is rewritten
// only when its content changed. The report tabs hold VALUES only: rsShow_ copies the block each tab's pickers ask for
// after every recalculation and every pick. Only the Excel file keeps INDEX formulas over its own copy of the store
// (xlViewRows_), because nothing runs a script there (plain INDEX / VLOOKUP, no dynamic arrays).
var RS_ROWS_ = 'Report Rows', RS_IDX_ = 'Report Index', RS_W_ = 26, RS_DAYS_ = 7, RS_MAX_ = 50000; // 50000: room for the Sources blocks (D202)
// part, tab, shift + day picker cells, first row / col of the view, columns, minimum rows. fixed = always that many rows.
var RS_VIEWS_ = [
  { part: 'DR', tab: 'Daily Report', sh: 'I1', dy: 'N1', r0: 12, c0: 1, w: 26, min: 300 },
  { part: 'DRS', tab: 'Daily Report', sh: 'I1', dy: 'N1', r0: 6, c0: 3, w: 7, fixed: 5 },
  // gone: the tab was deleted (Beda 07-12 10:17, D117); the entry keeps its place so the other views' Index rows stay put
  { part: 'MS', tab: 'MO Status', gone: 1 },
  { part: 'MST', tab: 'MO Status', gone: 1 },
  { part: 'MC', tab: 'Machine Logs', sh: 'B2', dy: 'C2', r0: 4, c0: 1, w: 11, min: 200 },
  { part: 'MCT', tab: 'Machine Logs', sh: 'B2', dy: 'C2', r0: 2, c0: 5, w: 1, fixed: 1 },
  { part: 'MT', tab: 'MTR', sh: 'B2', dy: 'C2', r0: 4, c0: 1, w: 11, min: 100 },
  { part: 'MTT', tab: 'MTR', sh: 'B2', dy: 'C2', r0: 2, c0: 5, w: 1, fixed: 1 },
  { part: 'DASH', tab: 'Dashboard', sh: 'B2', dy: 'C2', r0: 1, c0: 1, w: 22, dash: true },
  // management format (Beda 06-12 11:42): whole day only (Day | Night | Total side by side), so no shift picker (sh null).
  // New views go at the END: the Report Index G:J row of each view is its position here.
  { part: 'PR', tab: 'Production Report', gone: 1 },
  { part: 'SO', tab: 'SOI MO Report', gone: 1 },
  { part: 'SOT', tab: 'SOI MO Report', gone: 1 },
  // Delayed MOs (Beda 06-12 13:36): whole day; cols O / P (reason / action) take typing (dlSave_ in Code.gs), Q = MO key
  { part: 'DL', tab: 'Delayed MOs', sh: null, dy: 'C2', r0: 4, c0: 1, w: 17, min: 80 },
  { part: 'DLT', tab: 'Delayed MOs', sh: null, dy: 'C2', r0: 2, c0: 5, w: 1, fixed: 1 },
  // the per-MO item tables (TR, meter box, LV / USS), moved off the Daily Report (Beda 07-12 07:26); col Z = layout flag (tints)
  { part: 'DMI', tab: 'MO Items', sh: 'I1', dy: 'N1', r0: 3, c0: 1, w: 26, min: 300 },
  // Paper gaps (Rescue plan v1, S3; Beda 07-12 17:21): whole day; col A = the row tag (hidden)
  { part: 'PG', tab: 'Paper gaps', sh: null, dy: 'C2', r0: 4, c0: 1, w: 12, min: 200 },
  { part: 'PGT', tab: 'Paper gaps', sh: null, dy: 'C2', r0: 2, c0: 5, w: 1, fixed: 1 },
  // Pieces (Beda 08-12 09:39, D153): whole day; col A = the row tag (hidden); the piece cells of the Daily Report and MO Items
  // link to its rows (ENG pcsLink: '=HYPERLINK("#gid=…&range=B…", text)', written as a formula, see rsPad_)
  { part: 'PC', tab: 'Pieces', sh: null, dy: 'C2', r0: 4, c0: 1, w: 14, min: 200 },
  { part: 'PCT', tab: 'Pieces', sh: null, dy: 'C2', r0: 2, c0: 5, w: 1, fixed: 1 },
  // Sources (Beda 09-12 07:42 + card 'both', D202): the records behind each number of the Daily Report department tables;
  // its cells link here (ENG srcLink) and their notes summarise the block (rsNotes_). Day + shift pickers as Machine Logs.
  { part: 'SR', tab: 'Sources', sh: 'B2', dy: 'C2', r0: 4, c0: 1, w: 12, min: 200 },
  { part: 'SRT', tab: 'Sources', sh: 'B2', dy: 'C2', r0: 2, c0: 5, w: 1, fixed: 1 }
];
var RS_MOI_ = 'MO Items';
var RS_TINT_ = ['#EEF6F1', '#E2EEE7']; // TODAY / DONE TO DATE column groups of the Daily Report MO sections (were borders)

// The blocks of one computed report (engine output for one day + shift).
function rsParts_(rep) {
  var p = {};
  function flagged(b) {
    var body = b.body.map(function (r) { r = r.slice(0, RS_W_ - 1); while (r.length < RS_W_ - 1) r.push(''); r.push(''); return r; });
    b.seps.forEach(function (s) { // flag column Z = the section's column layout (conditional tints); headers centred
      var c = s.cols, n = c.length, flag = c.join('-');
      for (var i = s.r0; i < s.r0 + s.n && i < body.length; i++) body[i][RS_W_ - 1] = flag;
      if (n >= 3 && body[s.r0]) [[c[n - 3], c[n - 2]], [c[n - 2], c[n - 1]]].forEach(function (g) {
        var row = body[s.r0], mid = Math.floor((g[0] + g[1] - 1) / 2);
        if (mid !== g[0] && row[g[0]] !== '' && row[mid] === '') { row[mid] = row[g[0]]; row[g[0]] = ''; }
        // a title longer than its cell is cut (the cells beside it hold formulas, text cannot spill): one word per cell
        // around the middle ('DONE' | 'TO' | 'DATE', Beda 07-12 11:31)
        var ws = String(row[mid]).split(' '), st = mid - Math.floor((ws.length - 1) / 2);
        if (ws.length > 1 && st >= g[0] && st + ws.length <= g[1] && ws.every(function (x, k) { return st + k === mid || row[st + k] === ''; })) ws.forEach(function (x, k) { row[st + k] = x; });
      });
    });
    return body;
  }
  p.DR = flagged(rep.dr);
  if (rep.dr.mo) p.DMI = flagged(rep.dr.mo);
  p.DRS = rep.dr.summary;
  p.MC = rep.mc.rows; p.MCT = [[rep.mc.top]];
  p.MT = rep.mtr.rows; p.MTT = [[rep.mtr.top]];
  p.DASH = rsDashGrid_(rep.dash);
  if (rep.dash && rep.dash.raw) p.DRAW = [[JSON.stringify(rep.dash.raw)]]; // the day's dashboard numbers, for its month (no view)
  if (rep.dl) { p.DL = rep.dl.rows; p.DLT = [[rep.dl.top]]; }
  if (rep.gaps) { p.PG = rep.gaps.rows; p.PGT = [[rep.gaps.top]]; }
  if (rep.pcs) { p.PC = rep.pcs.rows; p.PCT = [[rep.pcs.top]]; }
  if (rep.src) { p.SR = rep.src.rows; p.SRT = [[rep.src.top]]; }
  return p;
}
// The Dashboard as a grid: rows 1..last block row, columns 1..22
function rsDashGrid_(d) {
  var g = [];
  function at(r, c, v) { while (g.length < r) g.push([]); var row = g[r - 1]; while (row.length < c) row.push(''); row[c - 1] = v; }
  if (d && d.blocks) {
    at(2, 7, d.top); // G2 (E2:F2 = the month picker, Beda 07-12 09:32)
    d.blocks.forEach(function (b) { b[2].forEach(function (row, i) { row.forEach(function (v, j) { at(b[0] + i, b[1] + j, v); }); }); });
  }
  return g.map(function (r) { r = r.slice(0, 22); while (r.length < 22) r.push(''); return r; });
}
// Month view of the Dashboard (Beda 07-12 07:47): Dashboard C2 can hold a month ('Dec-2026'); its blocks are stored under
// 'Dec-2026|shift|DASH', made from the days' DRAW parts (ENG.monthDash). A month's days that are older than the store
// window keep their DRAW (read back, or computed once), so a recalculation does not drop them.
var RS_MONTH_RE_ = /^[A-Z][a-z]{2}-\d{4}$/;
// Its own Month picker (Beda 07-12 09:32): Dashboard E2 = 'Month: —' (the day in C2) or 'Month: Dec-2026' (that month).
var RS_NOMONTH_ = 'Month: —', RS_MPICK_ = 'E2';
function rsMonthOf_(v) { var m = /^Month: (.+)$/.exec(String(v || '')); return m && RS_MONTH_RE_.test(m[1]) ? m[1] : ''; }
// the Dashboard lookup key: the month when E2 holds one, else the day in C2 (t = "'Dashboard'!")
function rsDashKey_(t) {
  return '=IF(LEFT(' + t + '$E$2,7)="Month: ",IF(MID(' + t + '$E$2,8,20)="—",' + t + '$C$2,MID(' + t + '$E$2,8,20)),' + t + '$C$2)&"|"&' + t + '$B$2&"|DASH"';
}
// The store's index: key -> its slot of rows in 'Report Rows' (first row, rows used, content hash, rows reserved).
function rsSlots_(ix, last) {
  var slots = {}; last = last || ix.getLastRow();
  if (last >= 2) ix.getRange(2, 1, last - 1, 5).getValues().forEach(function (r) {
    if (r[0] !== '' && r[1] > 0) slots[r[0]] = { start: r[1], len: r[2], hash: String(r[3]), cap: r[4] || r[2] };
  });
  return slots;
}
function rsReadRaw_(rr, slots, key) {
  var sl = slots[key]; if (!sl) return null;
  try { return JSON.parse(String(rr.getRange(sl.start, 2).getValue())); } catch (e) { return null; }
}
// Adds to reps (the computed days) the entries that keep a month whole: DRAW of its other recorded days, and the month DASH
// for each shift. x = the inputs (rd / shift are set here), all = every recorded day, budget in ms for computing missing days.
function rsMonths_(ss, x, reps, all, t0, budget) {
  var labels = {}, st = null; reps.forEach(function (o) { if (o.day) labels[ENG.monthLabel(o.day)] = 1; });
  function stored(key) { // the index is read once, on the first day this run did not compute
    if (!st) { st = rsSheets_(ss); st.slots = rsSlots_(st.ix); }
    return rsReadRaw_(st.rr, st.slots, key);
  }
  Object.keys(labels).forEach(function (lb) {
    var mdays = all.filter(function (d) { return ENG.monthLabel(d) === lb; }), have = {};
    reps.forEach(function (o) { if (o.rep) have[o.day + '|' + o.shift] = o.rep.dash.raw; });
    SHIFTS_.forEach(function (sh) {
      var raws = [];
      mdays.forEach(function (d) {
        var raw = have[d + '|' + sh];
        if (!raw) {
          raw = stored(dayText_(d) + '|' + sh + '|DRAW');
          if (raw && raw.v !== ENG.VER && Date.now() - t0 < budget) raw = null; // stored under older rules: computed again (as far as the time allows)
          if (!raw && Date.now() - t0 < budget) { x.rd = d; x.shift = sh; raw = ENG.computeAll(x).dash.raw; }
          if (raw) reps.push({ day: d, shift: sh, parts: { DRAW: [[JSON.stringify(raw)]] } });
        }
        if (raw) raws.push({ rd: d, raw: raw });
      });
      var md = ENG.monthDash(raws, lb);
      if (md) reps.push({ label: lb, shift: sh, parts: { DASH: rsDashGrid_(md) }, dash: md });
      // the plan months with no recorded days of their own (Nov-2026 while recording started in December): their MOs against
      // the output of the newest month (Beda 07-12 11:23)
      if (raws.length && lb === ENG.monthLabel(all[0])) {
        var newest = raws.reduce(function (a, b) { return b.rd > a.rd ? b : a; });
        ENG.planMonths(newest.raw).forEach(function (pm) {
          if (pm === lb || all.some(function (d) { return ENG.monthLabel(d) === pm; })) return;
          var pd = ENG.monthDash(raws, pm);
          if (pd) reps.push({ label: pm, shift: sh, parts: { DASH: rsDashGrid_(pd) }, dash: pd });
        });
      }
    });
  });
}
// The parts kept for one shift: the whole-day parts (views with no shift picker) only under the first shift (SHIFTS_[0]).
function rsPartsFor_(rep, shift) {
  var p = rsParts_(rep);
  if (shift !== SHIFTS_[0]) RS_VIEWS_.forEach(function (v) { if (v.sh === null) delete p[v.part]; });
  return p;
}
function rsHash_(rows) {
  var b = Utilities.computeDigest(Utilities.DigestAlgorithm.MD5, JSON.stringify(rows), Utilities.Charset.UTF_8);
  return Utilities.base64EncodeWebSafe(b).slice(0, 16);
}
function rsVal_(v) { return typeof v === 'string' && v !== '' ? "'" + v : (v === null || v === undefined ? '' : v); }
// live (a view on the sheet): a piece link (RS_LINK_) is written as the formula it is; in a store it stays text
var RS_LINK_ = '=HYPERLINK("#gid=';
var RS_LINKED_ = { DR: 1, DMI: 1, PC: 1, DL: 1, SR: 1 }; // views whose store holds links (Pieces rows, D153; Details rows, D160; Sources rows, D202)
function rsLinkText_(t) { var m = t.indexOf(RS_LINK_) === 0 && /","(.*)"\)$/.exec(t); return m ? m[1].replace(/""/g, '"') : t; } // the text a piece link shows
function rsPad_(rows, w, live) { w = w || RS_W_; return rows.map(function (r) { r = r.slice(0, w).map(function (x) { return live && typeof x === 'string' && x.indexOf(RS_LINK_) === 0 ? x : rsVal_(x); }); while (r.length < w) r.push(''); return r; }); }

function rsSheets_(ss) {
  var rr = ss.getSheetByName(RS_ROWS_), ix = ss.getSheetByName(RS_IDX_);
  if (!rr) { rr = ss.insertSheet(RS_ROWS_, ss.getSheets().length); rr.hideSheet(); }
  if (!ix) { ix = ss.insertSheet(RS_IDX_, ss.getSheets().length); ix.hideSheet(); }
  if (rr.getMaxColumns() < RS_W_ + 1) rr.insertColumnsAfter(rr.getMaxColumns(), RS_W_ + 1 - rr.getMaxColumns());
  if (rr.getMaxRows() < RS_MAX_) rr.insertRowsAfter(rr.getMaxRows(), RS_MAX_ - rr.getMaxRows());
  if (ix.getMaxColumns() < 12) ix.insertColumnsAfter(ix.getMaxColumns(), 12 - ix.getMaxColumns());
  return { rr: rr, ix: ix };
}
// The sheet's Report Index has no lookups any more (the script reads the slots itself): G:J are cleared, the header stays.
function abs_(a1) { return '$' + a1.replace(/(\d+)/, '$$$1'); }
function rsLookups_(ix) {
  ix.getRange(1, 7, Math.max(1, ix.getMaxRows()), 4).clearContent();
  ix.getRange(1, 1, 1, 5).setValues([['Key (day|shift|part)', 'First row', 'Rows', 'Content', 'Rows reserved']]);
}
function rsFormula_(v, i) { // the Excel file's view formula (xlViewRows_): one R1C1-free A1 formula, the same text in every cell of the view
  var G = "'" + RS_IDX_ + "'!$I$" + (i + 2), H = "'" + RS_IDX_ + "'!$J$" + (i + 2), off = 'ROW()-' + v.r0, col = 'COLUMN()' + (v.c0 > 1 ? '-' + (v.c0 - 1) : '');
  var ix = "INDEX('" + RS_ROWS_ + "'!$B:$AA," + G + '+' + off + ',' + col + ')', cell = ix;
  if (RS_LINKED_[v.part]) { // a link (RS_LINK_ text in the store): a link to the same row of the file's Pieces or Details tab (both ids have 6 digits)
    var p = (RS_LINK_ + ENG.PCS_GID + '&range=B').length + 1, q = 'FIND(""",""",' + ix + ')'; // p: where the row number starts in the link text
    var gd = 'MID(' + ix + ',' + (RS_LINK_.length + 1) + ',' + String(ENG.DET_GID).length + ')'; // all three ids have 6 digits
    var tb = 'IF(' + gd + '="' + ENG.DET_GID + '","#Details!",IF(' + gd + '="' + ENG.SRC_GID + '","#Sources!","#Pieces!"))&MID(' + ix + ',' + (p - 1) + ',1)'; // the column letter of the link (A since D203: 'A48:A127', the rest follows)
    cell = 'IF(LEFT(' + ix + ',11)="=HYPERLINK(",HYPERLINK(' + tb + '&MID(' + ix + ',' + p + ',FIND("""",' + ix + ',' + p + ')-' + p + '),MID(' + ix + ',' + q + '+3,LEN(' + ix + ')-' + q + '-4)),' + ix + ')';
  }
  return '=IF(' + off + '>=' + H + ',"",IF(' + ix + '="","",' + cell + '))';
}

// The picks every report tab shares (rsPick_ / rsSyncPickers_ keep the tabs' pickers equal): shift, day (text) and the
// Dashboard's month ('' = day view). A field the caller does not know is read from the sheet.
function rsPicks_(ss, pk) {
  pk = pk || {};
  var dr = ss.getSheetByName('Daily Report'), d = ss.getSheetByName('Dashboard');
  if (pk.shift === undefined) pk.shift = String(dr.getRange('I1').getValue() || SHIFTS_[0]);
  if (pk.day === undefined) pk.day = dr.getRange('N1').getDisplayValue();
  if (pk.mon === undefined) pk.mon = d ? rsMonthOf_(d.getRange(RS_MPICK_).getDisplayValue()) : '';
  return pk;
}
// The key of the block a view shows: the Dashboard takes the month when one is picked; a whole-day view has no shift.
function rsKey_(v, pk) { return (v.dash && pk.mon ? pk.mon : pk.day) + '|' + (v.sh ? pk.shift : SHIFTS_[0]) + '|' + v.part; }
// Shows on every report tab the block the picks ask for, as values (after a recalculation and after a pick). A view whose
// key and content did not change since it was last shown is left alone unless force (rsForget_ does the same for the next run).
// List views: the block from row r0 down, the rows the last block used beyond it blanked. The Dashboard: only its view cells
// (every cell a shown block ever used, kept in the property rsN_DASH), row by row, so titles, notes and pickers stay as typed.
var RS_GAP_ = 600; // blocks this close in the store are read in one go (a read costs ~0.2 s whatever its size)
function rsShow_(ss, force, pk) {
  var T = [Date.now()], s = rsSheets_(ss), ix = s.ix, rr = s.rr, P = PropertiesService.getDocumentProperties(), props = P.getProperties(), set = {};
  var slots = rsSlots_(ix), jobs = [];
  pk = rsPicks_(ss, pk);
  var pcsSh = ss.getSheetByName('Pieces'); if (pcsSh) filterOff_(pcsSh); // a filter from a tap would hide new rows by old values
  if (props.rsForce === '1') { force = true; set.rsForce = '0'; } // rsForget_(): every view in full, once
  // every read first, then every write: a read between two writes makes Sheets apply the writes one by one (slow)
  RS_VIEWS_.forEach(function (v) {
    var sh = !v.gone && ss.getSheetByName(v.tab); if (!sh) return;
    var key = rsKey_(v, pk), sl = slots[key], sig = key + '|' + (sl ? sl.hash : '-');
    if (!force && props['rsK_' + v.part] === sig) return;
    jobs.push({ v: v, sh: sh, sig: sig, sl: sl, rows: [] });
  });
  var need = jobs.filter(function (j) { return j.sl; }).sort(function (a, b) { return a.sl.start - b.sl.start; });
  for (var a = 0; a < need.length;) { // neighbours in the store share one read
    var b = a, end = need[a].sl.start + need[a].sl.len;
    while (b + 1 < need.length && need[b + 1].sl.start - end <= RS_GAP_) { b++; end = Math.max(end, need[b].sl.start + need[b].sl.len); }
    var r0 = need[a].sl.start, vals = rr.getRange(r0, 2, end - r0, RS_W_).getValues();
    for (var k = a; k <= b; k++) need[k].rows = vals.slice(need[k].sl.start - r0, need[k].sl.start - r0 + need[k].sl.len);
    a = b + 1;
  }
  jobs.forEach(function (job) { if (job.v.dash) rsDashRead_(job, props, set); else if (!job.v.fixed) job.max = job.sh.getMaxRows(); });
  T.push(Date.now());
  jobs.forEach(function (job) {
    var v = job.v, sh = job.sh, rows = job.rows;
    set['rsK_' + v.part] = job.sig;
    if (v.dash) { rsDashWrite_(job); return; }
    var cur = +(props['rsN_' + v.part] || 0), was = props['rsL_' + v.part];
    var n = v.fixed || Math.max(rows.length, force || was === undefined ? cur : +was); // forgotten (typing on the tab, the menu): the whole view is written again
    if (!v.fixed) { // rsN_ = the rows the view may use (tints, row fitting): it only grows
      var ext = Math.max(cur, v.min || 0, rows.length + 40);
      if (job.max < v.r0 + ext - 1) sh.insertRowsAfter(job.max, v.r0 + ext - 1 - job.max);
      if (ext !== cur) set['rsN_' + v.part] = String(ext);
      set['rsL_' + v.part] = String(rows.length);
    }
    var vals = rsPad_(rows.slice(0, n), v.w, true); while (vals.length < n) vals.push(rsPad_([[]], v.w)[0]);
    if (n) sh.getRange(v.r0, v.c0, n, v.w).setValues(vals);
  });
  if (Object.keys(set).length) P.setProperties(set);
  if (jobs.some(function (j) { return j.v.part === 'SR' || RS_NOTE_VIEWS_.indexOf(j.v.part) >= 0; })) rsNotes_(ss, rr, slots, pk, jobs);
  if (jobs.some(function (j) { return j.v.part === 'MC'; })) rsFitRows_(ss, +(set.rsN_MC || props.rsN_MC || 0)); // its notes wrap: row heights follow the rows now on screen
  T.push(Date.now());
  return (jobs.length ? 'shown ' + jobs.map(function (j) { return j.v.part; }).join(' ') : 'views as they were') + ' (read, write ms: ' + (T[1] - T[0]) + ', ' + (T[2] - T[1]) + ')';
}
// Linked numbers get a note (Beda 09-12 07:42 card 'both', 07:57 'with BoM and MO', D202): a Sources link = the summary of
// its block, a Details link = its MO's card (rsDetNote_). The sheet only: the Excel file's views are formulas that follow its
// pickers, and a note cannot follow them.
var RS_NOTE_VIEWS_ = ['DR', 'DMI', 'DL', 'PC'];
function rsNotes_(ss, rr, slots, pk, jobs) {
  var P = PropertiesService.getDocumentProperties(), det = null, memo = {};
  function rows(part) {
    var j = jobs.filter(function (x) { return x.v.part === part; })[0]; if (j) return j.rows;
    var v = RS_VIEWS_.filter(function (x) { return x.part === part; })[0], sl = v && slots[rsKey_(v, pk)];
    return sl ? rr.getRange(sl.start, 2, sl.len, RS_W_).getValues() : [];
  }
  var sr = null;
  RS_NOTE_VIEWS_.forEach(function (part) {
    if (!jobs.some(function (j) { return j.v.part === part || (part === 'DR' && j.v.part === 'SR'); })) return;
    var v = RS_VIEWS_.filter(function (x) { return x.part === part; })[0], sh = ss.getSheetByName(v.tab); if (!sh) return;
    var d = rows(part), n = Math.max(d.length, +(P.getProperty('rsN_' + part) || 0)); if (!n) return;
    if (part === 'DR' && !sr) sr = rows('SR');
    var notes = [];
    for (var i = 0; i < n; i++) {
      var out = [];
      for (var c = 0; c < v.w; c++) {
        var x = d[i] && d[i][c], m = typeof x === 'string' && x.indexOf(RS_LINK_) === 0 ? /^=HYPERLINK\("#gid=(\d+)&range=[A-Z]+(\d+)[:"]/.exec(x) : null;
        if (m && +m[1] === ENG.DET_GID && !det) { var ds = ss.getSheetByName('Details'); det = ds && ds.getLastRow() > 3 ? ds.getRange(4, 1, ds.getLastRow() - 3, 13).getValues() : []; }
        out.push(m ? rsLinkNote_(+m[1], +m[2] - 4, sr, det, memo) : '');
      }
      notes.push(out);
    }
    sh.getRange(v.r0, v.c0, n, v.w).setNotes(notes);
  });
}
// The note of a link to row k (from the first row) of the Sources or Details tab; '' for any other link.
function rsLinkNote_(gid, k, sr, det, memo) {
  if (gid === ENG.SRC_GID) return sr && sr[k] ? rsNoteOf_(sr, k) : '';
  if (gid !== ENG.DET_GID || !det) return '';
  while (k >= 0 && det[k] && det[k][0] !== 'M' && det[k][0] !== 'E') k--; // a component's done cell: its MO's card
  if (k < 0 || !det[k] || det[k][0] !== 'M') return '';
  return memo[k] !== undefined ? memo[k] : (memo[k] = rsDetNote_(det, k));
}
function rsNoteOf_(sr, k) { // the block as a short card: what, when, the number, then its records per shift and MO (parts summed)
  var LINE = '━━━━━━━━━━━━━━━━━━━━', t = String(sr[k][1]).split('  ·  '), shown = String(sr[k][6]).replace(/^Shown:\s*/, '');
  var lines = ['📍 ' + t.slice(0, t.length - 2).join('  ·  '), '📅 ' + t.slice(-2).join('  ·  '), LINE, '✅ ' + shown, LINE];
  var head = null, groups = [], by = {}, log = false, rows = 0, flag = 0, miss = [], cur = null, made = [], cu = null;
  function mo(x) { return String(x).replace(/^[A-Z0-9]+\/MO\//, 'MO '); }
  for (var i = k + 1; i < sr.length && sr[i][0] !== 'E' && sr[i][0] !== 'T'; i++) {
    var r = sr[i];
    if (r[0] === 'H') { head = r; log = head[2] === 'Shift'; continue; }
    if (r[0] === 'G') { // the KEY parts still missing per MO (D203)
      if (r[4]) miss.push(cur = { mo: mo(r[4]), bom: String(r[6]).split('  ·  ').pop(), k: r[3], n1: [], nk: [], ex: /^extra/.test(String(r[11])) }); // G: missing 1 unit, missing all, units, MO, kVA, FG · BoM, part #
      if (cur && +r[1] > 0) cur.n1.push('P' + r[7] + ' ×' + r[1]);
      if (cur && +r[2] > 0) cur.nk.push('P' + r[7] + ' ×' + r[2]);
      continue;
    }
    if (r[0] === 'Q') { var lf = +((String(r[10]).match(/left ([\d,]+)/) || [])[1] || '0').replace(/,/g, ''); if (cur && lf > 0) (cur.nn = cur.nn || []).push('P' + r[7] + ' ×' + lf); continue; } // NOT KEY part of the MO above (D204)
    if (r[0] === 'U') { // how the units were made (D205): units, MO, kVA, FG · BoM, part #, part, loose before, cut, used, of them older, loose after
      if (r[1] !== '' && r[1] !== null) made.push(cu = { u: r[1], mo: r[2] ? String(r[2]).split(' / ').map(mo).join(' / ') : String(r[6]), p: [] });
      if (cu && r[5] !== '' && r[5] !== null) cu.p.push('P' + r[5] + ' ×' + r[9] + (+r[10] > 0 ? ' (' + r[10] + ' older)' : ''));
      continue;
    }
    if (r[0] === 'N') { if (!/^(TO MAKE|HOW THE UNITS)/.test(r[1])) lines.push('—  ' + r[1]); continue; }
    if (r[0] !== 'R') continue;
    rows++;
    var key = log ? r[2] + '|' + (r[4] || r[6]) : r[2] + '|' + r[3] + '|' + r[5], g = by[key];
    if (!g) { g = by[key] = { sh: log ? String(r[2]) : '', mo: log ? mo(r[4] || r[6]) : mo(r[5]), bom: log ? String(r[6]).split('  ·  ').pop() : String(r[4] || ''), kva: String(r[5 + (log ? 0 : 1)] || ''), mc: [], parts: [], q: {}, txt: log ? '' : r[2] + '  ·  SOI ' + r[3] }; groups.push(g); }
    if (log) {
      if (r[3] && g.mc.indexOf(String(r[3])) < 0) g.mc.push(String(r[3]));
      var pn = r[7] ? 'P' + String(r[7]).replace(/\s/g, '') + (/\(not key\)/.test(r[8]) ? ' ✖' : (/KEY/.test(r[8]) ? ' ✔' : '')) : 'whole';
      if (!(pn in g.q)) { g.q[pn] = 0; g.parts.push(pn); } g.q[pn] += +r[9] || 0;
      if (/^no/.test(String(r[10]))) flag++;
    } else { g.q.x = (g.q.x || 0) + (+r[9] || 0); }
  }
  var sh = null, shownG = 0;
  groups.forEach(function (g) {
    if (shownG >= 10) return; shownG++;
    if (log && g.sh !== sh) { sh = g.sh; lines.push((/night/i.test(sh) ? '🌙 ' : '☀️ ') + sh.toUpperCase()); }
    if (log) {
      var mc = g.mc.length ? '   (' + g.mc.map(function (m) { return m.replace(/\s*\(.*\)$/, ''); }).join(', ') + ')' : '', id = [g.mo, g.bom && g.bom !== g.mo ? 'BoM ' + g.bom : '', g.kva].filter(String).join('  ·  ');
      if (g.parts.length === 1 && g.parts[0] === 'whole') { lines.push('•  ' + id + '   × ' + g.q.whole + mc); return; } // whole components: one line
      g.parts.sort(function (a, b) { return (parseInt(a.slice(1), 10) || 0) - (parseInt(b.slice(1), 10) || 0); });
      lines.push('•  ' + id + mc);
      lines.push('     ' + g.parts.map(function (p) { return p + ' ×' + g.q[p]; }).join('   '));
    } else lines.push('•  ' + g.txt + '  ·  ' + [g.mo, g.bom ? 'BoM ' + g.bom : '', g.kva].filter(String).join('  ·  ') + '   × ' + g.q.x);
  });
  if (made.length) {
    lines.push(LINE, '🔧 HOW THE UNITS WERE MADE');
    made.slice(0, 4).forEach(function (m) { lines.push('•  ' + m.u + ' units  ·  ' + m.mo); if (m.p.length) lines.push('     ' + m.p.join('   ')); });
    if (made.length > 4) lines.push('+ ' + (made.length - 4) + ' more  ·  tap the number');
  }
  if (miss.length) {
    lines.push(LINE, '🧩 MISSING TO MAKE WHOLE UNITS');
    miss.slice(0, 4).forEach(function (m) {
      lines.push('•  ' + m.mo + (m.bom ? '  ·  BoM ' + m.bom : '') + (m.ex ? '   ⚠ extra: MOs done' : ''));
      lines.push('     next unit:  ' + (m.n1.length ? m.n1.join('   ') : 'nothing missing'));
      if (+m.k > 1) lines.push('     all loose → ' + m.k + ' units:  ' + (m.nk.length ? m.nk.join('   ') : 'nothing missing'));
      if (m.nn) lines.push('     not key still to cut:  ' + m.nn.join('   '));
    });
    if (miss.length > 4) lines.push('+ ' + (miss.length - 4) + ' more MOs  ·  tap the number');
  }
  lines.push(LINE);
  if (groups.length > shownG) lines.push('+ ' + (groups.length - shownG) + ' more  ·  tap the number for every row');
  else lines.push(rows + ' record' + (rows === 1 ? '' : 's') + '  ·  tap the number for the full list');
  if (flag) lines.push('⚠ ' + flag + ' row' + (flag === 1 ? '' : 's') + ' not counted (see the list)');
  if (log && groups.some(function (g) { return g.parts.some(function (p) { return / [✔✖]$/.test(p); }); })) lines.push('✔ KEY part (makes the unit)    ✖ not key');
  return lines.join('\n');
}
// An MO's popup (Beda 09-12 07:57 'with BoM and MO', D202): the MO, SOI, FG + BoM, kVA, month, qty, status, then plan / done
// per component and stage, from its block on the Details tab (rows from its 'M' row to the next MO).
var RS_STG_ = { Cutting: 'Cut', Bending: 'Bend', Pressing: 'Press', Welding: 'Weld', 'Shot Blasting': 'Shot', Painting: 'Paint', Delivery: 'Deliv' };
function rsDetNote_(det, k) {
  var m = det[k]; if (!m || m[0] !== 'M') return '';
  var LINE = '━━━━━━━━━━━━━━━━━━━━', fg = String(m[3]).split('  ·  ');
  var lines = ['📦 MO   ' + m[1], '🧾 BoM   ' + fg.join('  ·  ')];
  if (m[7]) lines.push('⚡ ' + m[7]);
  lines.push('🔖 ' + [m[2], m[4], m[5]].filter(String).join('  ·  '));
  if (m[6]) lines.push('🏁 ' + m[6]);
  lines.push(LINE);
  var by = {}, ord = [];
  for (var i = k + 1; i < det.length && det[i][0] !== 'M' && det[i][0] !== 'E' && det[i][0] !== 'S'; i++) {
    var r = det[i]; if (r[0] !== 'C' || (r[2] === 'Delivery' && !/^tx/i.test(m[12]))) continue; // no delivery stage for LV / MB
    var c = String(r[1]); if (!by[c]) { by[c] = []; ord.push(c); }
    by[c].push(r[2] === 'All stages done' ? 'all stages done ✔' : (RS_STG_[r[2]] || r[2]) + ' ' + r[4] + '/' + r[3] + (+r[4] >= +r[3] && +r[3] > 0 ? ' ✔' : ''));
  }
  ord.forEach(function (c) { lines.push('•  ' + c + ':  ' + by[c].join('   ')); });
  if (!ord.length) lines.push('—  no component recorded yet');
  lines.push(LINE, 'tap the MO for its parts and every Log row');
  return lines.join('\n');
}
// The next rsShow_ writes views again in full: one view (typing on its tab) or, with no part, all of them (the menu's recalculation).
function rsForget_(part) {
  var props = PropertiesService.getDocumentProperties();
  if (part) { props.deleteProperty('rsK_' + part); props.deleteProperty('rsL_' + part); } else props.setProperty('rsForce', '1');
}
// The Dashboard's reads: its view cells (the property + every cell this block uses for the first time + any view formula
// left from the hybrid days) and what the tab holds now.
function rsDashRead_(job, props, set) {
  var v = job.v, sh = job.sh, have = JSON.parse(props['rsN_' + v.part] || '[]'), seen = {}, grew = false, maxR = 0;
  function add(i, j) { var k = (i + 1) + ',' + (j + 1); if (seen[k]) return; seen[k] = 1; have.push([i + 1, j + 1]); grew = true; }
  have.forEach(function (rc) { seen[rc[0] + ',' + rc[1]] = 1; });
  job.rows.forEach(function (r, i) { r.forEach(function (x, j) { if (x !== '' && j < v.w) add(i, j); }); });
  have.forEach(function (rc) { maxR = Math.max(maxR, rc[0]); });
  if (sh.getMaxRows() < maxR) sh.insertRowsAfter(sh.getMaxRows(), maxR - sh.getMaxRows());
  maxR = Math.max(maxR, sh.getLastRow());
  if (!maxR) return;
  var rg = sh.getRange(1, 1, maxR, v.w);
  job.cv = rg.getValues(); job.cf = rg.getFormulas();
  job.cf.forEach(function (r, i) { r.forEach(function (f, j) { if (f && f.indexOf(RS_ROWS_) >= 0) add(i, j); }); });
  if (grew) set['rsN_' + v.part] = JSON.stringify(have);
  job.have = have;
}
function rsDashWrite_(job) {
  var rows = job.rows, cv = job.cv, cf = job.cf, span = {}; if (!job.have) return;
  job.have.forEach(function (rc) {
    var i = rc[0] - 1, j = rc[1] - 1; // a cell hidden under a merge takes no value: the write there is dropped by Sheets
    var x = rows[i] && rows[i][j] !== undefined ? rows[i][j] : '';
    if (!cf[i][j] && same_(cv[i][j], x)) return;
    cv[i][j] = x; cf[i][j] = '';
    span[i] = span[i] ? [Math.min(span[i][0], j), Math.max(span[i][1], j)] : [j, j];
  });
  Object.keys(span).forEach(function (i) { // one write per changed row; a cell in between keeps what it holds (its formula, or its value as typed)
    var a = span[i][0], b = span[i][1], out = [];
    for (var j = a; j <= b; j++) out.push(cf[i][j] || rsVal_(cv[i][j]));
    job.sh.getRange(+i + 1, a + 1, 1, out.length).setValues([out]);
  });
}
// Cells hidden under a merge (not its top-left cell): no formula there.
function rsMergeHidden_(sh) {
  var hid = {};
  sh.getRange(1, 1, Math.min(sh.getMaxRows(), 120), Math.min(sh.getMaxColumns(), 26)).getMergedRanges().forEach(function (m) {
    for (var r = m.getRow(); r <= m.getLastRow(); r++) for (var c = m.getColumn(); c <= m.getLastColumn(); c++)
      if (r !== m.getRow() || c !== m.getColumn()) hid[r + ',' + c] = 1;
  });
  return hid;
}

// The repair tool (ATC > Rebuild report views): the view areas are emptied, the next recalculation shows them again.
function rsSetup_() {
  var ss = ss_(), s = rsSheets_(ss);
  rsLookups_(s.ix);
  // Daily Report body: the old borders / merges of the script layout go; MO column groups get tints instead.
  var dr = ss.getSheetByName('Daily Report');
  dr.getRange(12, 1, dr.getMaxRows() - 11, dr.getMaxColumns()).breakApart().clearContent().setBorder(false, false, false, false, false, false);
  ['Machine Logs', 'MTR', 'Delayed MOs', RS_MOI_, 'Paper gaps', 'Pieces'].forEach(function (t) {
    var sh = ss.getSheetByName(t), v = RS_VIEWS_.filter(function (x) { return x.tab === t && !x.fixed; })[0];
    if (sh && v) sh.getRange(v.r0, v.c0, sh.getMaxRows() - v.r0 + 1, v.w).breakApart().clearContent();
  });
  var props = PropertiesService.getDocumentProperties();
  RS_VIEWS_.forEach(function (v) { ['rsN_', 'rsL_', 'rsK_'].forEach(function (k) { props.deleteProperty(k + v.part); }); });
  props.deleteProperty('rsTint');
  dr.hideColumns(26); if (ss.getSheetByName(RS_MOI_)) ss.getSheetByName(RS_MOI_).hideColumns(26);
  return 'setup ok';
}
// Tints for the column groups of the MO sections on 'MO Items' (one rule pair per layout seen; flag in hidden column Z).
function rsTints_(ss, layouts, nRows) {
  var props = PropertiesService.getDocumentProperties(), have = JSON.parse(props.getProperty('rsTint') || '{}'), add = [];
  layouts.forEach(function (l) { if (!have[l]) add.push(l); });
  if (!add.length && +(props.getProperty('rsTintRows') || 0) >= nRows) return;
  var sh = ss.getSheetByName(RS_MOI_), r0 = RS_VIEWS_.filter(function (v) { return v.part === 'DMI'; })[0].r0; if (!sh) return;
  var rules = sh.getConditionalFormatRules();
  rules = rules.filter(function (r) { var f = r.getBooleanCondition() && r.getBooleanCondition().getCriteriaValues()[0]; return !(typeof f === 'string' && f.indexOf('=$Z') === 0); });
  Object.keys(have).concat(add).forEach(function (l) {
    have[l] = 1;
    var c = l.split('-').map(Number), n = c.length; if (n < 3) return;
    [[c[n - 3], c[n - 2]], [c[n - 2], c[n - 1]]].forEach(function (g, k) {
      if (g[1] <= g[0]) return;
      rules.push(SpreadsheetApp.newConditionalFormatRule().whenFormulaSatisfied('=$Z' + r0 + '="' + l + '"').setBackground(RS_TINT_[k])
        .setRanges([sh.getRange(r0, g[0] + 1, nRows, g[1] - g[0])]).build());
    });
  });
  sh.setConditionalFormatRules(rules);
  props.setProperty('rsTint', JSON.stringify(have)); props.setProperty('rsTintRows', String(nRows));
}

// The store write after a full recalculation (out = the engine result for inp.rd + inp.shift).
// days: the newest RS_DAYS_ recorded days + the picked day; the picked day first so it is never left out by the time guard.
function rsWrite_(ss, inp, out, budgetMs) {
  var t0 = Date.now(), days = ENG.logDays(inp, toSerial_(new Date(), TZ_), RS_DAYS_);
  if (typeof inp.rd === 'number') days = [inp.rd].concat(days.filter(function (d) { return d !== inp.rd; }));
  var reps = [], x = {}; for (var k in inp) x[k] = inp[k];
  for (var i = 0; i < days.length; i++) {
    if (i && Date.now() - t0 > (budgetMs || 12000)) break; // older days come on their first pick
    SHIFTS_.forEach(function (sh) {
      var rep = days[i] === inp.rd && sh === inp.shift ? out : (x.rd = days[i], x.shift = sh, ENG.computeAll(x));
      reps.push({ day: days[i], shift: sh, rep: rep });
    });
  }
  var nd = reps.length / 3;
  var check = checkRows_(reps); // before rsMonths_ adds entries that hold no report
  rsMonths_(ss, x, reps, ENG.logDays(inp, toSerial_(new Date(), TZ_), 400), t0, 60000);
  return { st: rsStore_(ss, reps, false) + ' · ' + nd + ' days ' + (Date.now() - t0) + 'ms', check: check };
}
// Puts the reports' blocks in the store. keep = true: add to the keys already there (a pick of an older day);
// false: the keys become exactly these (a recalculation, every number may have changed). Each key owns a slot of rows
// (its block + room to grow); only changed blocks are written. Slots of dropped keys are reused; when the tab is full
// every live block is written again from the top.
function rsStore_(ss, reps, keep) {
  var s = rsSheets_(ss), ix = s.ix, rr = s.rr, last = ix.getLastRow(), slots = rsSlots_(ix, last), end = 2, free = [];
  Object.keys(slots).forEach(function (k) { end = Math.max(end, slots[k].start + slots[k].cap); });
  var blocks = [], layouts = {};
  reps.forEach(function (o) {
    var parts = o.parts || rsPartsFor_(o.rep, o.shift), base = (o.label || dayText_(o.day)) + '|' + o.shift + '|';
    (o.rep && o.rep.dr.mo ? o.rep.dr.mo.seps : []).forEach(function (sp) { layouts[sp.cols.join('-')] = 1; });
    Object.keys(parts).forEach(function (p) {
      var rows = parts[p]; if (!rows.length) rows = [['']];
      blocks.push({ key: base + p, hash: rsHash_(rows), rows: rows });
    });
  });
  var live = {}; blocks.forEach(function (b) { live[b.key] = 1; });
  if (!keep) Object.keys(slots).forEach(function (k) { if (!live[k]) { free.push(slots[k]); delete slots[k]; } });
  var writes = [], wrote = 0, full = false;
  blocks.forEach(function (b) {
    var sl = slots[b.key];
    if (sl && sl.hash === b.hash) return;
    if (sl && b.rows.length <= sl.cap) { sl.len = b.rows.length; sl.hash = b.hash; writes.push([sl.start, b.rows]); return; }
    if (sl) free.push(sl);
    var cap = b.rows.length + 20 + Math.ceil(b.rows.length / 4), fi = -1;
    free.forEach(function (f, i) { if (f.cap >= b.rows.length && (fi < 0 || f.cap < free[fi].cap)) fi = i; });
    if (fi >= 0) { sl = free.splice(fi, 1)[0]; slots[b.key] = { start: sl.start, len: b.rows.length, hash: b.hash, cap: sl.cap }; }
    else if (end + cap <= RS_MAX_) { slots[b.key] = { start: end, len: b.rows.length, hash: b.hash, cap: cap }; end += cap; }
    else { full = true; return; }
    writes.push([slots[b.key].start, b.rows]);
  });
  if (full) { // compaction: read the live blocks that stay as they are, then lay everything out again from row 2
    var byKey = {}, room = RS_MAX_ - 2; blocks.forEach(function (b) { byKey[b.key] = b.rows; room -= b.rows.length + 20 + Math.ceil(b.rows.length / 4); });
    Object.keys(slots).filter(function (k) { return !byKey[k]; }) // older picked days: newest first, as many as fit
      .sort(function (a, b) { return (daySerial_(b.split('|')[0], TZ_) || 0) - (daySerial_(a.split('|')[0], TZ_) || 0); })
      .forEach(function (k) {
        var sl = slots[k], need = sl.len + 20 + Math.ceil(sl.len / 4); if (need > room) return;
        room -= need; byKey[k] = rr.getRange(sl.start, 2, sl.len, RS_W_).getValues();
      });
    rr.getRange(2, 1, rr.getMaxRows() - 1, RS_W_ + 1).clearContent();
    slots = {}; writes = []; end = 2;
    Object.keys(byKey).sort().forEach(function (k) {
      var rows = byKey[k], cap = rows.length + 20 + Math.ceil(rows.length / 4);
      slots[k] = { start: end, len: rows.length, hash: rsHash_(rows), cap: cap }; writes.push([end, rows]); end += cap;
    });
  }
  writes.forEach(function (w) { rr.getRange(w[0], 2, w[1].length, RS_W_).setValues(rsPad_(w[1])); wrote += w[1].length; });
  var kRows = Object.keys(slots).sort().map(function (k) { var sl = slots[k]; return ["'" + k, sl.start, sl.len, "'" + sl.hash, sl.cap]; });
  var n = Math.max(kRows.length, last - 1);
  while (kRows.length < n) kRows.push(['', '', '', '', '']);
  if (n) ix.getRange(2, 1, n, 5).setValues(kRows);
  rsTints_(ss, Object.keys(layouts), Math.max(300, +(PropertiesService.getDocumentProperties().getProperty('rsN_DMI') || 0)));
  return 'store ' + writes.length + ' blocks (' + wrote + ' rows)' + (full ? ' compacted' : '') + ', ' + kRows.filter(function (r) { return r[0]; }).length + ' keys';
}

// A pick on any report tab (Beda 05-12 16:23: one choice filters all of them): copy it to every tab's pickers;
// rsShow_ does the rest. A day the store does not hold yet (older than RS_DAYS_) is computed once (3 shifts).
var RS_PICK_TABS_ = [['Daily Report', 'I1', 'N1'], [RS_MOI_, 'I1', 'N1'], ['Dashboard', 'B2', 'C2'], ['Machine Logs', 'B2', 'C2'], ['MTR', 'B2', 'C2'],
  ['Delayed MOs', null, 'C2'], ['Paper gaps', null, 'C2'], ['Pieces', null, 'C2'], ['Sources', 'B2', 'C2']]; // Delayed MOs, Paper gaps, Pieces: whole day, day picker only
function rsPick_(src) { // the pickers agree, the store has the day / month, then every tab shows its block (values)
  var ss = ss_(), t0 = Date.now(), pk = {}, how = rsPickStore_(ss, src, pk);
  if (how === 'unreadable day') return how;
  // the store is shared with the recalculation: the views are read under the lock. When it is busy, the recalculation that
  // holds it ends with rsShow_ (the pickers already say what to show), so nothing wrong stays on screen.
  var lock = null; try { lock = LockService.getDocumentLock(); if (/busy/.test(how) || !lock.tryLock(20000)) lock = null; } catch (e) { lock = null; }
  if (!lock) { try { ss.toast('The sheet is recalculating. The report follows in a moment; pick again if it does not.', 'ATC', 8); } catch (e) { } return how + ' · busy'; }
  try { how += ' ' + (Date.now() - t0) + ' ms · ' + rsShow_(ss, false, pk); } finally { lock.releaseLock(); }
  ss.getSheetByName('Calc').getRange('BT1').setValue('Last report pick: ' + new Date().toISOString() + ' · ' + (Date.now() - t0) + ' ms · ' + how);
  return how;
}
// pk (out): the picks as they stand after this pick (rsPicks_), so rsShow_ does not read them again.
function rsPickStore_(ss, src, pk) {
  TZ_ = ss.getSpreadsheetTimeZone();
  var from = src ? RS_PICK_TABS_.filter(function (p) { return p[0] === src.tab; })[0] : RS_PICK_TABS_[0];
  var shift = String(ss.getSheetByName(from[1] ? from[0] : 'Daily Report').getRange(from[1] || 'I1').getValue() || SHIFTS_[0]);
  var pv = ss.getSheetByName(from[0]).getRange(from[2]).getValue();
  var dsh = ss.getSheetByName('Dashboard'), mon = dsh ? rsMonthOf_(dsh.getRange(RS_MPICK_).getValue()) : '';
  pk.shift = shift; pk.mon = mon;
  if (src && src.tab === 'Dashboard' && src.a1 === RS_MPICK_) return mon ? rsPickMonth_(ss, mon, shift) : 'day view'; // the month picker: the other tabs keep their day
  if (src && src.tab === 'Dashboard' && src.a1 === from[2] && mon) { dsh.getRange(RS_MPICK_).setValue(RS_NOMONTH_); mon = pk.mon = ''; } // a day picked: day view
  var rd = daySerial_(pv, TZ_);
  if (typeof rd !== 'number') return 'unreadable day';
  var day = pk.day = dayText_(rd);
  rsSetPickers_(ss, RS_PICK_TABS_, shift, day);
  var ix = ss.getSheetByName(RS_IDX_), keys = ix ? ix.getRange('A2:A').getValues().map(function (r) { return r[0]; }) : [];
  var have = keys.indexOf(day + '|' + shift + '|DR') >= 0 && keys.indexOf(day + '|' + SHIFTS_[0] + '|DL') >= 0 && keys.indexOf(day + '|' + shift + '|DMI') >= 0 && keys.indexOf(day + '|' + SHIFTS_[0] + '|PG') >= 0 && keys.indexOf(day + '|' + SHIFTS_[0] + '|PC') >= 0 && keys.indexOf(day + '|' + shift + '|SR') >= 0; // days stored before the newer tabs
  var how = 'pick';
  if (!have) { // the store is shared with the recalculation: one writer at a time
    var lock = null; try { lock = LockService.getDocumentLock(); if (!lock.tryLock(28000)) return 'busy'; } catch (e) { lock = null; }
    try {
      ss.toast('Loading the report for this day…', 'ATC', 4);
      USE_CACHE_ = true; READT_ = []; CACHE_HITS_ = [];
      var inp = readInputs_(ss), x = {}, reps = []; for (var k in inp) x[k] = inp[k];
      SHIFTS_.forEach(function (sh) { x.rd = rd; x.shift = sh; reps.push({ day: rd, shift: sh, rep: ENG.computeAll(x) }); });
      how = rsStore_(ss, reps, true);
    } finally { if (lock) lock.releaseLock(); }
  }
  if (mon) how += ' + ' + rsPickMonth_(ss, mon, shift); // a new shift while the Dashboard shows a month
  return how;
}
// A month picked on the Dashboard: the store has it, or it is made once (its days' DRAW); rsShow_ then shows it.
function rsPickMonth_(ss, lb, shift) {
  var ix = ss.getSheetByName(RS_IDX_), keys = ix ? ix.getRange('A2:A').getValues().map(function (r) { return r[0]; }) : [];
  if (keys.indexOf(lb + '|' + shift + '|DASH') >= 0) return 'month';
  var lock = null; try { lock = LockService.getDocumentLock(); if (!lock.tryLock(28000)) return 'busy'; } catch (e) { lock = null; }
  try {
    ss.toast('Loading the month…', 'ATC', 4);
    USE_CACHE_ = true; READT_ = []; CACHE_HITS_ = [];
    var inp = readInputs_(ss), x = {}, reps; for (var k in inp) x[k] = inp[k];
    var all = ENG.logDays(inp, toSerial_(new Date(), TZ_), 400), d0 = all.filter(function (d) { return ENG.monthLabel(d) === lb; })[0];
    if (!d0) d0 = all[0]; // a plan month with no recorded days: made with the newest month (rsMonths_)
    if (!d0) return 'no days in ' + lb;
    reps = [{ day: d0 }]; rsMonths_(ss, x, reps, all, Date.now(), 200000);
    if (!reps.some(function (o) { return o.label === lb && o.parts; })) return 'no days in ' + lb; // not a month of the plan either
    return 'month ' + lb + ': ' + rsStore_(ss, reps.filter(function (o) { return o.parts; }), true);
  } finally { if (lock) lock.releaseLock(); }
}
// After a recalculation moved Daily Report N1 to a newly recorded day: the other tabs follow (one choice for all).
function rsSyncPickers_(ss) {
  var pk = rsPicks_(ss, { mon: null }); // mon is not needed here; rsShow_ reads it
  rsSetPickers_(ss, RS_PICK_TABS_.slice(1), pk.shift, pk.day);
  return { shift: pk.shift, day: pk.day };
}
// The pickers of these tabs take the shift and the day; written without reading first (a read between writes is what costs time).
function rsSetPickers_(ss, tabs, shift, day) {
  tabs.forEach(function (p) {
    var sh = ss.getSheetByName(p[0]); if (!sh) return;
    if (p[1]) sh.getRange(p[1]).setValue(shift);
    sh.getRange(p[2]).setNumberFormat('@').setValue(day);
  });
}
// Machine Logs notes wrap (column G): row heights follow the rows on screen.
function rsFitRows_(ss, n) {
  var sh = ss.getSheetByName('Machine Logs');
  if (!sh || !n) return;
  try { sh.getRange(4, 7, n, 1).setWrap(true); sh.autoResizeRows(4, n); } catch (e) { }
}
function remoteRsSetup() { var a = rsSetup_(); runRecalc_('remote', 300000); return a + ' | ' + ss_().getSheetByName('Calc').getRange('BT2').getDisplayValue(); }
// One-time (Beda 07-12 07:26): the 'MO Items' tab = a copy of the Daily Report's look (title row, pickers I1 / N1, tag colours),
// placed after it, rows 3.. = the DMI view. Then the lookups, the views and a recalculation fill it.
function remoteMoItemsSetup() {
  var ss = ss_(), dr = ss.getSheetByName('Daily Report'), sh = ss.getSheetByName(RS_MOI_);
  if (!sh) {
    sh = dr.copyTo(ss).setName(RS_MOI_);
    ss.setActiveSheet(sh); ss.moveActiveSheet(dr.getIndex() + 1);
    sh.deleteRows(3, 9); // the line summary (rows 2..11 of the Daily Report) is not repeated here
    sh.getRange(3, 1, sh.getMaxRows() - 2, sh.getMaxColumns()).breakApart().clearContent();
    sh.setConditionalFormatRules(sh.getConditionalFormatRules().filter(function (r) { // keep the tag colours (col A); drop fixed-row leftovers
      var f = r.getBooleanCondition() && r.getBooleanCondition().getCriteriaValues()[0]; return typeof f === 'string' && f.indexOf('$A') >= 0;
    }));
    sh.getRange('C1').setValue(' Steel Fabrication  ·  MO Items  (per MO, per item: today and done to date)');
    sh.hideColumns(26);
  }
  var props = PropertiesService.getDocumentProperties(); props.deleteProperty('rsN_DMI'); props.deleteProperty('rsTint'); props.deleteProperty('rsTintRows');
  rsLookups_(rsSheets_(ss).ix);
  return 'ok';
}
function remoteRsViews() { return rsShow_(ss_(), true); } // test / repair hook: every view written again from the store
// test hook: the report file's views as the reader sees them for one shift (values + errors count)
function remoteCheckFile(id) { // test hook: what a report file shows (display text), its formulas and errors, tab by tab
  var f = SpreadsheetApp.openById(id), res = { tabs: f.getSheets().map(function (s) { return s.getName() + (s.isSheetHidden() ? ' (hidden)' : ''); }), err: 0, formulas: 0, store: 0 };
  f.getSheets().forEach(function (s) {
    var lr = Math.max(1, s.getLastRow()), lc = Math.max(1, s.getLastColumn()), rg = s.getRange(1, 1, lr, lc), d = rg.getDisplayValues(), fx = rg.getFormulas();
    res[s.getName()] = d;
    fx.forEach(function (r) { r.forEach(function (x) { if (x) { res.formulas++; if (/Report (Rows|Index)|INDEX\(/.test(x)) res.store++; } }); });
    d.forEach(function (r) { r.forEach(function (x) { if (/^#(REF|N\/A|VALUE|NAME|ERROR|DIV)/.test(x)) res.err++; }); });
    if (s.getName() === 'Production Report') res.sample = [fx[5] && fx[5].slice(4, 7), fx[4] && fx[4].slice(23, 26)];
  });
  return JSON.stringify(res);
}
function remoteShareCheck(id) { var f = SpreadsheetApp.openById(id); if (!/^ATC Daily Production Report /.test(f.getName()) || id === ss_().getId()) throw new Error('only a report file'); f.addViewer('claude-sheets@atc-sheets.iam.gserviceaccount.com'); return 'ok'; } // test hook: let the checking service account read a test report file
// One-time (Beda 07-12 10:17, D117): after the unused tabs were deleted, their view sizes go and the Index lookups stop naming them.
function remoteTabsCleanup() {
  var ss = ss_(), props = PropertiesService.getDocumentProperties();
  RS_VIEWS_.forEach(function (v) { if (v.gone) props.deleteProperty('rsN_' + v.part); });
  rsLookups_(rsSheets_(ss).ix);
  return 'lookups ok';
}

// ---------- Metrics & rules registry + consistency check (Beda 07-12 12:17: one connected system) ----------
// The hidden 'Rules' tab holds the engine's registry (ENG.REGISTRY: what each number means, where it is computed and shown,
// its decision) and the result of the consistency check, run on every report the script computes: after each
// recalculation (every stored day x shift) and for each Excel file (every day x shift of the file). A failed check is
// loud: a toast, the tab is shown with a red tab colour, and the recalculation / file result says so.
var RULES_ = 'Rules', RULES_FAIL_MAX_ = 30;
// reps: [{ day, shift, rep }] (rep = ENG.computeAll output) -> rows [scope, check, 'OK' | 'FAIL', what]
function checkRows_(reps) {
  var rows = [], byShift = {};
  reps.forEach(function (o) {
    if (!o.rep || !o.rep.check) return;
    var sc = dayText_(o.day) + ' · ' + o.shift.replace('Shift: ', '');
    o.rep.check.forEach(function (r) { rows.push([sc].concat(r)); });
    (byShift[o.shift] = byShift[o.shift] || []).push({ rd: o.day, raw: o.rep.dash.raw });
  });
  Object.keys(byShift).forEach(function (sh) {
    ENG.chainCheck(byShift[sh]).forEach(function (r) { rows.push([byShift[sh].length + ' days · ' + sh.replace('Shift: ', '')].concat(r)); });
  });
  return rows;
}
function checkText_(rows) {
  var bad = rows.filter(function (r) { return r[2] !== 'OK'; });
  return bad.length ? 'CHECK FAILED · ' + bad.length + ' of ' + rows.length + ' · ' + bad.slice(0, 3).map(function (r) { return r[1] + ' (' + r[0] + ')'; }).join(', ') : 'check OK · ' + rows.length + ' checks';
}
// Writes the check result and the registry on the Rules tab (only what changed) and warns when a check failed.
function rulesTab_(ss, rows, why) {
  var sh = ss.getSheetByName(RULES_), made = !sh, P = PropertiesService.getDocumentProperties(), props = P.getProperties();
  if (made) { sh = ss.insertSheet(RULES_, ss.getSheets().length); sh.hideSheet(); }
  var names = [], by = {}, bad = rows.filter(function (r) { return r[2] !== 'OK'; });
  rows.forEach(function (r) { if (!by[r[1]]) { by[r[1]] = { n: 0, bad: 0, what: r[3].split('   ·   ')[0] }; names.push(r[1]); } by[r[1]].n++; if (r[2] !== 'OK') by[r[1]].bad++; });
  var sum = names.map(function (k) { return [k, by[k].bad ? 'FAIL · ' + by[k].bad + ' of ' + by[k].n : 'OK', by[k].n, by[k].what]; });
  while (sum.length < 12) sum.push(['', '', '', '']);
  var fails = bad.slice(0, RULES_FAIL_MAX_).map(function (r) { return [r[0], r[1], r[2], r[3]]; });
  if (bad.length > RULES_FAIL_MAX_) fails[RULES_FAIL_MAX_ - 1] = ['', '… ' + (bad.length - RULES_FAIL_MAX_ + 1) + ' more', '', ''];
  while (fails.length < RULES_FAIL_MAX_) fails.push(['', '', '', '']);
  var reg = ENG.REGISTRY, r0 = 22 + RULES_FAIL_MAX_, buf = buf_(sh, 1, 1, r0 + reg.length - 1, 5); // one read for the four blocks
  put_(sh, 1, 1, [['RULES & CHECKS  ·  one place for every number of this sheet'],
    [(bad.length ? 'CONSISTENCY CHECK FAILED  ·  ' + bad.length + ' of ' + rows.length : 'Consistency check OK  ·  ' + rows.length + ' checks') + '  ·  last run ' + Utilities.formatDate(new Date(), ss.getSpreadsheetTimeZone(), 'dd-MM-yyyy HH:mm') + '  ·  ' + why]], buf);
  put_(sh, 4, 1, [['Check', 'Result', 'Runs (days x shifts)', 'What is compared']].concat(sum), buf);
  put_(sh, 18, 1, [['FAILED CHECKS', '', '', ''], ['Report (day · shift)', 'Check', 'Result', 'What is off']].concat(fails), buf);
  put_(sh, r0 - 1, 1, [['METRICS & RULES REGISTRY  ·  ' + (reg.length - 1) + ' rows  ·  the engine function named here is the only place that computes the number', '', '', '', '']].concat(reg), buf);
  if (made || props.rulesFmt !== String(reg.length)) { // the look, once (and when the registry grows)
    sh.setHiddenGridlines(true); sh.setColumnWidths(1, 1, 230); sh.setColumnWidths(2, 1, 420); sh.setColumnWidths(3, 1, 250); sh.setColumnWidths(4, 1, 430); sh.setColumnWidths(5, 1, 110);
    sh.getRange(1, 1, r0 + reg.length, 5).setFontFamily('Poppins').setFontSize(9).setVerticalAlignment('top').setWrap(true).setFontColor('#1E1E1E').setBackground(null).setFontWeight('normal');
    sh.getRange('A1').setFontSize(13).setFontWeight('bold').setFontColor('#093F2E').setWrap(false); sh.getRange('A2').setFontWeight('bold').setWrap(false);
    [4, 19, r0].forEach(function (r) { sh.getRange(r, 1, 1, 5).setFontWeight('bold').setFontColor('#FFFFFF').setBackground('#093F2E'); });
    [18, r0 - 1].forEach(function (r) { sh.getRange(r, 1).setFontWeight('bold').setFontColor('#093F2E').setWrap(false); });
    sh.setFrozenRows(2);
    P.setProperty('rulesFmt', String(reg.length));
  }
  var was = props.rulesFail === '1';
  if (bad.length) {
    if (!was) { sh.showSheet(); sh.setTabColor('#C0392B'); P.setProperty('rulesFail', '1'); }
    sh.getRange('A2').setFontColor('#C0392B');
    try { ss.toast(checkText_(rows) + '. See the Rules tab.', 'ATC consistency check', 30); } catch (e) { }
  } else if (was || made) { sh.hideSheet(); sh.setTabColor(null); sh.getRange('A2').setFontColor('#19845C'); P.setProperty('rulesFail', '0'); }
  return checkText_(rows);
}
