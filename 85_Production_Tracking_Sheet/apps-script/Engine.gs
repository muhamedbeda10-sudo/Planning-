// ATC production tracking engine: every calculation of the "planning" sheet, in one pure function.
// computeAll(inp) takes plain values (dates as serial numbers, blanks as '') and returns plain values.
// It reproduces the sheet formulas it replaced (backup: backups/planning_2026-12-05_before-scripts*).
// Runs in Apps Script (Code.gs does the reading and writing) and in Node (test harness).

var ENG = (function () {
  var DET_GID = 900118; // the Details tab's sheet id (format-scripts/details_setup.py): every MO, its numbers and its Log rows (D160)
  // A link lands on its whole block, highlighted, at the TOP of the screen (Beda 09-12 08:33 + 08:38, D203): it selects the
  // block's rows, columns B:L (tested in Sheets on a computer: the selected range scrolls to the top and is tinted). The Excel
  // file gets the same range (rsFormula_ / the plan tabs' link text).
  function linkAt(gid, r0, r1) { return '#gid=' + gid + '&range=B' + r0 + ':L' + Math.max(r0, r1 || r0); }
  function blockEnd(rows, r, stops) { // the last sheet row of the block starting on row r (rows start on sheet row 4): up to the next row tagged with one of stops
    var i = r - 4 + 1; while (i < rows.length && stops.indexOf(String(rows[i][0])) < 0) i++;
    while (i - 1 > r - 4 && (rows[i - 1][0] === 'E' || rows[i - 1][0] === '')) i--; // not the blank row between blocks
    return i - 1 + 4;
  }
  var SRC_GID = 900119; // the Sources tab's sheet id (format-scripts/sources_setup.py): the records behind each report number (D202)
  var PCS_GID = 900117; // the Pieces tab's sheet id (format-scripts/pieces_setup.py); Report.gs reads it for the Excel link formula
  // The rules' version: stamped on every stored day (raw.v). A stored day of another version is computed again before a
  // month adds it up (Report.gs rsMonths_). Raise it whenever a rule changes what a day's numbers mean.
  var VER = '2026-12-09 B16';
  // ---------- METRICS & RULES REGISTRY (Beda 07-12 12:17: one connected system) ----------
  // Every number the sheet shows: what it means, the ONE place that computes it, where it shows, and the decision behind it.
  // A tab, a plan cell and the Excel file all read that one place. The script writes this list on the hidden 'Rules' tab;
  // the repo copy (metrics_registry.csv) is made from it. A new rule = a row here + its decision row.
  var REGISTRY = [
    ['Metric / rule', 'Definition', 'Computed in (Engine.gs)', 'Where it shows', 'Decision'],
    ['Planned', 'Plan qty of the MOs in scope (all MOs, or the MOs planned in the picked month), in units', 'o.AS, so("AS")', 'Dashboard tile, plan tabs Plan qty, Delayed MOs, MO Items, Excel', 'D125'],
    ['Done', 'Units with EVERY component finished at its last stage. TX: all components the BOM has; MB: all 8 parts; LV: all parts', 'o.AW = mk("Y")', 'Dashboard tile + charts, plan tabs Done, Daily Report summary, MO Items, Excel', 'D128, D130'],
    ['Remaining', 'Planned - Done, never below 0', 'o.BI', 'Dashboard tile, plan tabs Remaining', 'D125'],
    ['Achievement', 'Average progress of all components of the MO (each component at its last stage); a line = weighted by plan qty', 'compAch, o.BG', 'Dashboard tile, plan tabs, Delayed MOs', 'D115'],
    ['Pieces done (plan cell)', 'Recorded pieces of the MO + component + stage. A later stage and the MTR supply are a FLOOR under an earlier stage (never added on top)', 'DONE_F roll-back, setsOf', 'Plan tabs done cells, Done per stage, MO Items', 'D136'],
    ['Not applicable cell', 'A component the BOM of the model does not have (shown "-" / "OSP"): never counts for or against Done', 'naCells, NO_STAGE, noStage', 'Plan tabs, Done, Achievement', 'D130, D132'],
    ['Fins welded', 'max(recorded fins welding, Tank painted): a painted tank has its fins welded', 'fins rule in the roll-back', 'TX Plan Fins cells, Done', 'D131'],
    ['Finished by record', 'Units whose last missing component got its own Log record in the period', 'o.AX (day shift) + o.AY (night) = o.AZ', 'Dashboard chart + caption, Daily Report, MO Items TODAY', 'D141'],
    ['Supplied, no painting record', 'TX units known complete only from the MTR supply of the day: in Done, not in production', 'o.AZm', 'Paper gaps; inside Done on the Dashboard (no bar of its own)', 'D141, D149'],
    ['Done at start', 'Done before the report day (the opening + every earlier day)', 'o.AWs = mk("W")', 'Tie-out, month view', 'D136'],
    ['Tie-out', 'Done at start + Finished by record + Supplied, no painting record = Done, per MO, per line, per day, all MOs and month scope; a day starts where the day before ended', 'selfCheck, chainCheck', 'Rules tab (checked after every recalculation and every Excel file)', 'D136, D143'],
    ['Month scope', 'A picked month shows only the MOs planned in that month, in every plan block and in Finished', 'MSCOPE, raw.byMon, monthDash', 'Dashboard month view, Excel month picker', 'D120, D137'],
    ['Delayed MO', 'TX: late against the weekly sheet in force on the report day; LV / MB: after the end of the plan month. One MO counts once', 'o.BF, delayedTab', 'Dashboard tile, Delayed MOs, plan tabs status', 'D118, D122'],
    ['TX status', 'Finished = every applicable cell full; In Progress = anything done at any stage; else Not Started', 'planOut.TX.status', 'TX Plan column B', 'D139'],
    ['Placed on MO', 'A Log row goes to the MO it names, else to the oldest open MO of its BoM (FG-only rows: of its FG). Never to an MO of another BoM; the rest stays "not placed" for review', 'allocZ, logIJ', 'Log columns L:N (the FOR REVIEW table is not shown)', 'D133, D149'],
    ['Paper BoM correction', 'Qty a paper wrote under the wrong BoM, counted on the MO Beda named (Lists AJ:AM). The paper qty is never changed', 'ROUTE, routeOf', 'Log Check note, plan cells of the named MO', 'D138'],
    ['MTR supply on an MO', 'A supply line counts on the MOs of its project whose BoM = the model (MSN) on the line, oldest first; then one-BoM project, one-character typo, project order', 'msnBom, mtrFill', 'TX Plan Delivery cells, MTR tab, weekly plan vs supplied (the FOR REVIEW table is not shown)', 'D140, D149'],
    ['Week plan vs supplied', 'Due by the report day in the weekly sheet in force (balance + oven days so far) against the supply of that week, one row per project + BoM (MO) with supplied / due per product (Core Frame, Top Cover, Tank, Cable Box); gap = what the MO still misses (a product over its due does not cover another), else what is over; MOs behind first', 'mtrPlanVsSupplied', 'MTR tab, Excel', 'D123, D140, D199'],
    ['Component progress', 'Pieces done up to the report day / pieces required, per component and stage, of the MOs in scope: the sum of the MO cells shown on MO Items (DONE TO DATE)', 'heat, cp("R")', 'Dashboard COMPONENT PROGRESS, second line of each delayed MO', 'D146'],
    ['Target / day', 'TX 23 units, LV (USS) 4 units, MB 300 boxes, per stage (Lists R:S)', 'target, tgtOrBlank', 'Daily Report, Dashboard charts', 'D108, D201'],
    ['Department output (report day)', 'Whole units finished at the stage that day (cumulative sets: a unit counts when its last key part is done) + the pieces counted the same way: only the parts that make a unit (key parts; a part # the model\'s map lacks still counts unless it is secondary on every model of the line; TX Core stiffeners and Tank frame angles are secondary), the oldest pieces go into the units first, the pieces shown = per part the shift\'s own pieces still loose at its end; never fractions', 'deptSection, lineDeptSection, doneIn, dayLoose', 'Daily Report, MO Items today cells, Excel', 'D106, D198, D200'],
    ['Pieces per stage', 'Log qty of the period per stage (MB welding = after grinding; earlier weld steps apart)', 'raw.pcs, raw.pcsSh, raw.wSteps', 'Dashboard month tiles + Day vs Night chart, Machine Logs', 'D125'],
    ['Workers present', 'Attendance rows of the day + shift; a missing row = that department + shift carried from its last recorded day', 'attSection, raw.att', 'Daily Report, Dashboard tile', 'D127'],
    ['TX bending = cutting', 'Transformers: every Bending figure of a day (units finished, pieces left, achieved) IS the Cutting figure of the same component. The Bending channel is a copy of the Cutting channel; a TX bending paper stays in the Log and on Machine Logs and is never production of a day (on the plan it is a floor, next row). To date per MO + component Bending = Cutting', 'eff (syn rows), pBuckets (mirror), txTwins', 'Daily Report, Dashboard, MO Items, TX Plan, Excel', 'D105, D148'],
    ['Bent with no cutting paper', 'Transformers: a component the bending papers show was certainly cut. Per MO + component, pieces done at Bending, and so at Cutting, are never less than the bending opening as typed + the whole components the bending papers show, placed on the MOs as any stage is (the later-stage floor of D136, never added on top). It moves the plan and every to-date figure; the production of a day stays what the cutting paper of that day shows. The short cutting paper is listed on Paper gaps under Recorded below a later stage', 'effBP, c.bp (allocZ), the roll-back', 'TX Plan, MO Items, Component progress, Delayed MOs, Dashboard, Paper gaps, Excel', 'D136, D152'],
    ['Pieces per MO', 'Per MO + component + stage recorded by Parts #, at the end of the report day: each part of the component, pieces per unit, needed = MO qty x pieces per unit, done = units complete at that stage (as on the plan tabs) x pieces per unit + the loose pieces (pieces beyond whole units, per part, given to the MOs of the paper\'s scope oldest first, each up to what it still needs), left = needed - done; Plan (this BoM) = the monthly plan qty of that BoM (its MOs of the same plan month as the MO; MB / LV: the whole plan) x pieces per unit. Lists the MOs with loose pieces; TX Bending = Cutting shown once; pieces no open MO needs are not listed (D159). NOT KEY parts (D204): done = units made with all their parts (opening + whole-component Log rows) x pieces per unit + the pieces of that part really cut (oldest MO first), never units x pieces', 'piecesTab, pcsDone, nkCut, nkFull (pBuckets, bucketState, c.R)', 'Pieces, Details, Sources, Excel', 'D153, D159, D204'],
    ['MO details', 'One to-date page per MO of the TX / MB / LV plans: MO, SOI, FG with E..M, plan month, qty, status; per component and stage plan / done / left as on the plan tabs (a component done at every stage = one line); TX Cutting part lines while open: pieces per unit, needed / done / left pieces (loose pieces as on the Pieces tab, to date); every Log row placed on the MO (date, shift, stage, machine, parts #, qty on paper, qty on this MO, Log row, source). The plan tabs\' MO and done cells, MO Items, Delayed MOs and Pieces link to its rows (D160)', 'detailsTab (pcsGot, placedRow.ko)', 'Details, plan tabs, MO Items, Delayed MOs, Pieces, Excel', 'D160'],
    ['Number sources', 'Every linked number of the Daily Report (department table, MO today cells, Delivery) has a block on the Sources tab for the day + shift picked: what is shown, how it is counted, and every Log row behind it (date, shift, machine, MO, kVA, FG + BoM, parts # with KEY / not key, qty, counted or not, Log row) or every MTR line (date, MTR, SOI, BoM, MO, kVA, item, qty); TX Cutting and Bending share one block. Tap = that block; the sheet also shows it as a note on the cell. MO cells (plans, MO Items, Delayed MOs, Pieces) carry the MO card as a note (MO, BoM, kVA, SOI, month, qty, status, plan / done per component + stage). Part names carry KEY / not key (Parts Map col L). The Excel file adds a Search tab. D203: every link opens its own block (range from its title to its last row, below the frozen rows, highlighted), never a filter; block titles start with the item (TANK · TX · stage · day · shift); a Sources block with loose pieces ends with TO MAKE WHOLE UNITS: per MO (the MO the Pieces tab puts them on) the KEY parts missing for the next unit and for all loose pieces, the next unit list, and a link to that MO + component on the Pieces tab (extra: MOs done = no open MO needs them); the note shows it too. D204: grey rows under each MO = its NOT KEY parts (MO needs / cut / left); a part # the model\'s map lacks is listed as pieces only, so Loose adds up to at least the pcs shown. D205: a block whose units were made from Parts # starts with HOW THE UNITS WERE MADE: per MO the units finished in the shift and per KEY part loose before, cut this shift, used (units x pcs), of them older loose, loose after; units made of whole-component rows get one line; the note adds it', 'srcView (srcDept, srcDelivery, srcBlock, srcMissing, linkAt, blockEnd); pcsAt, pcsGot, pcsDone, srcMade; Report.gs rsNotes_, rsNoteOf_, rsDetNote_; Code.gs xlSearch_', 'Sources, Daily Report, Details, Pieces, plan tabs, MO Items, Delayed MOs, Excel', 'D202, D203, D204, D205'],
    // Paper gaps (Rescue plan v1, S3): what the numbers above rest on beyond the papers. They change none of the rows above.
    ['Paper received', 'A Log row of the day for the department + line + shift the expected-papers list (Lists AO:AR) names, or a Zero Papers row; on a day off only a department with real attendance and nothing recorded owes a paper. Paper gaps to close = papers not received + present with nothing recorded + production with no attendance sheet; each line of a department owes its own paper, and a department + shift that is both a paper not received and present with nothing recorded counts once', 'gapsTab, deptOf', 'Paper gaps', 'D147'],
    ['Present, nothing recorded / production, no attendance sheet', 'Per department + shift of the report day: real attendance (not carried) with no Log row, and Log rows with no attendance row or a carried one', 'gapsTab', 'Paper gaps', 'D147'],
    ['Recorded below a later stage', 'Per MO + component + stage: how far the later-stage floor lifts what the Log records, with the MTR as it stood before tracking; open = since tracking started, new = on the report day', 'gapsTab (c.g0, c.g1r)', 'Paper gaps', 'D147'],
    ['Filled by a rule', 'What D148 (TX bending = cutting), D131, D136 (with D152: a TX bending paper above the cutting papers), D127 and D141 added beyond the papers, on the report day and still open since tracking started. TX units supplied with no painting record: on the day = o.AZm (as on the Dashboard), still open = units in Done at the end of the day that the papers since tracking do not show', 'gapsTab (cutAsBent, c.gT, c.gF, c.g1, o.AZm, o.AZc)', 'Paper gaps', 'D147'],
    ['Opening not confirmed by supply', 'TX MO: Done at opening minus the units the MTR supply alone completes up to the report day (typed opening and Log taken as nothing), never below 0', 'o.AZo (ZO, ZR)', 'Paper gaps', 'D147']
  ];
  // TX Plan status: Finished / In Progress / Not Started (Beda 05-12 17:42: was 'Hold'; a late MO not started yet is Delayed)
  var STAGES = ['Cutting', 'Bending', 'Welding', 'Painting', 'Delivery'];
  var STAGES4 = STAGES.slice(0, 4); // LV / MB: no delivery stage
  // Meter-box welding is several stages of its own (Beda 05-12 16:48: like cut and bend). Every MB part ends with Grinding,
  // so only Grinding (or a plain 'Welding' entry) moves the plan's Weld column; the earlier steps show in Machine Logs only (Beda 07-12 14:41).
  var MB_WSTEPS = ['Stud Welding', 'Spot Welding', 'Assembly Welding', 'Full Welding', 'Grinding'];
  // Meter-box press (Beda 07-12 09:24): BODY (both parts) and BOTT go Cut -> Press -> Weld; the press is their 2nd plan stage (the
  // Bending slot; the MB Plan headers already say 'Press'). A Log 'Pressing' entry counts as that stage; reports call it Pressing.
  var MB_PRESS = { 'body': 1, 'bott': 1 };
  var SHOT = 'Shot Blasting'; // its own Log stage (Beda 06-12): recorded and reported, never moves a plan column
  var STAGE_ORDER = ['Cutting', 'Bending', 'Welding'].concat(MB_WSTEPS, [SHOT, 'Painting', 'Delivery']);
  function isWStep(s) { for (var i = 0; i < MB_WSTEPS.length; i++) if (String(s).toLowerCase() === MB_WSTEPS[i].toLowerCase()) return MB_WSTEPS[i]; return ''; }
  var LINE_ORDER = ['TX', 'MB', 'USS', 'PSS'];
  // Tracking starts Thu 03-12-2026 (Beda 05-12 16:59): the plans carry the opening balance, the Log holds everything from then on.
  var TRACK_START = 46359;
  var TXP = ['Core', 'Top Cover', 'Tank', 'Cable Box', 'Mono Box', 'Arrester Bracket', 'Fins', 'Mono Frame', 'Drain Valve'];
  var MBP = ['BODY', 'M. D.', 'IN. D. T', 'IN. D. B', 'BOTT', 'HNG COV', 'Glass', 'Aluminum'];
  var LVP = ['ENCLOSURE', 'SKID BASE'];
  // Stages a part never passes (Beda 07-12 13:01, 'as recorded in the papers'): meter-box Glass is cut and painted only,
  // Aluminum is cut, bent and painted. Such a part x stage has no Calc row: it is in no stage set, shows '—' in the
  // component tables and '-' in its plan cell.
  var NO_STAGE = { 'mb|glass': ['Bending', 'Welding'], 'mb|aluminum': ['Welding'] };
  function noStage(tab, part, stage) { var a = NO_STAGE[String(tab).toLowerCase() + '|' + String(part).toLowerCase()]; return !!a && a.indexOf(String(stage)) >= 0; }
  // Plan tab layout (0-based columns).
  var PLAN = {
    TX: { fg: 6, qty: 14, soi: 3, mo: 7, bom: 8, key: 55, status: 1, month: 0, kva: 9, rating: 10, doneFrom: 21, doneTo: 53, area: 'Area 2', orderAdd: 4,
          statusCells: [25, 30, 35, 40, 45, 50], sumCol: 56 }, // Cut | Bend | Weld | Paint | Delivery per component (Bend added 05-12 15:21); Mono Frame / Drain Valve out (Beda 05-12 17:18); sumCol = Plan qty | Done | Remaining | Achievement
    MB: { fg: 4, qty: 8, soi: 2, mo: 5, key: 51, week: 1, product: 3, doneFrom: 11, doneTo: 50, totFrom: 8, totTo: 50, area: 'Area 3', orderAdd: 0, sumCol: 52 },
    LV: { fg: 4, qty: 8, soi: 2, mo: 5, key: 21, week: 1, product: 3, line: 3, doneFrom: 11, doneTo: 20, totFrom: 8, totTo: 20, area: 'Area 3', orderAdd: 12, sumCol: 22 } // sumCol (MB, LV): the same Progress group as TX, after the Key column (Beda 07-12 12:46)
  };

  // ---------- small helpers (Sheets semantics) ----------
  function isNum(x) { return typeof x === 'number' && isFinite(x); }
  function N(x) { return isNum(x) ? x : (x === true ? 1 : 0); }
  function blank(x) { return x === '' || x === null || x === undefined; }
  function lc(x) { return String(x).toLowerCase(); }
  function str(x) {
    if (blank(x)) return '';
    if (isNum(x)) return Number.isInteger(x) ? String(x) : String(+x.toPrecision(15));
    if (x === true) return 'TRUE'; if (x === false) return 'FALSE';
    return String(x);
  }
  function trimS(s) { return str(s).replace(/^ +| +$/g, '').replace(/ {2,}/g, ' '); }
  function eq(a, b) { // Sheets "=" : case-insensitive text, numbers by value, blank = "" = 0? (blank = "" here)
    if (isNum(a) && isNum(b)) return Math.abs(a - b) < 1e-9;
    if (isNum(a) || isNum(b)) return false;
    return lc(str(a)) === lc(str(b));
  }
  function floor(x) { return Math.floor(x + 1e-9); }
  function ceil(x) { return Math.ceil(x - 1e-9); }
  function roundHalf(x) { return x < 0 ? -Math.round(-x + 1e-9) : Math.round(x + 1e-9); }
  function fmtInt(x) { // TEXT(x,"#,##0")
    var n = roundHalf(N(x)), s = String(Math.abs(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return (n < 0 ? '-' : '') + s;
  }
  function fmtPct(x) { return roundHalf(N(x) * 100) + '%'; } // TEXT(x,"0%")
  var MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var EPOCH = Date.UTC(1899, 11, 30);
  function ymd(serial) { var d = new Date(EPOCH + Math.floor(serial) * 86400000); return [d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate(), d.getUTCDay()]; }
  function serialOf(y, m, d) { return Math.round((Date.UTC(y, m, d) - EPOCH) / 86400000); }
  function pad2(n) { return (n < 10 ? '0' : '') + n; }
  function fmtDM(s) { var a = ymd(s); return pad2(a[2]) + '-' + MON[a[1]]; }               // dd-mmm
  function fmtDMY(s) { var a = ymd(s); return pad2(a[2]) + '-' + pad2(a[1] + 1) + '-' + a[0]; } // dd-mm-yyyy
  function eomonth(s) { var a = ymd(s); return serialOf(a[0], a[1] + 1, 0); }
  function monthValue(t) { // DATEVALUE("1-"&"Nov-2026")
    var m = /^\s*([A-Za-z]+)[\s\-\/]+(\d{4})\s*$/.exec(str(t)); if (!m) return null;
    var mi = -1, k = m[1].slice(0, 3).toLowerCase();
    for (var i = 0; i < 12; i++) if (MON[i].toLowerCase() === k) mi = i;
    return mi < 0 ? null : serialOf(+m[2], mi, 1);
  }
  function offMask(weekend) { var w = str(weekend); return /^[01]{7}$/.test(w) ? w : '0000011'; } // Lists W: Mon..Sun, 1 = off
  function isOff(serial, weekend) { return offMask(weekend).charAt((ymd(serial)[3] + 6) % 7) === '1'; }
  function workdayIntl(start, days, weekend) { // WORKDAY.INTL, weekend = "0000100" (Mon..Sun, 1 = off)
    var d = Math.floor(start), left = days;
    while (left > 0) { d++; if (!isOff(d, weekend)) left--; }
    return d;
  }
  function sumIf(map, key) { var v = map[lc(key)]; return v || 0; }
  function addTo(map, key, q) { if (!isNum(q)) return; var k = lc(key); map[k] = (map[k] || 0) + q; }
  function cmpSheets(a, b) { // SORT ascending order: numbers < text (case-insensitive) < booleans; blanks last
    var ta = blank(a) ? 3 : isNum(a) ? 0 : (typeof a === 'boolean' ? 2 : 1), tb = blank(b) ? 3 : isNum(b) ? 0 : (typeof b === 'boolean' ? 2 : 1);
    if (ta !== tb) return ta - tb;
    if (ta === 0) return a - b;
    if (ta === 1) { var x = lc(a), y = lc(b); return x < y ? -1 : x > y ? 1 : 0; }
    return 0;
  }
  function stableSort(rows, keys) { // keys: [[index, asc], ...]; blanks always last
    return rows.map(function (r, i) { return [r, i]; }).sort(function (p, q) {
      for (var k = 0; k < keys.length; k++) {
        var a = p[0][keys[k][0]], b = q[0][keys[k][0]], c;
        if (blank(a) || blank(b)) c = (blank(a) ? 1 : 0) - (blank(b) ? 1 : 0);
        else c = keys[k][1] ? cmpSheets(a, b) : -cmpSheets(a, b);
        if (c) return c;
      }
      return p[1] - q[1];
    }).map(function (p) { return p[0]; });
  }
  function padRow(r, n) { r = r.slice(0, n); while (r.length < n) r.push(''); return r; }
  function col(r, i) { return r && i < r.length && !blank(r[i]) ? r[i] : ''; }
  function weekNo(b) { if (blank(b)) return 99; var v = Number(str(b).replace(/WEEK /g, '')); return str(b).replace(/WEEK /g, '').trim() !== '' && isFinite(v) ? v : 99; }

  // ---------- main ----------
  function computeAll(inp) {
    var RD = inp.rd, rdNum = isNum(RD);
    var MS = rdNum ? serialOf(ymd(RD)[0], ymd(RD)[1], 1) : null; // first day of the report month (Sheet 2 month-wise)
    var lists = inp.lists;
    function listCol(c) { var out = []; for (var i = 1; i < lists.length; i++) { var v = col(lists[i], c); if (!blank(v)) out.push(v); } return out; }
    // Lists: J set line, K set part, L per unit; R line, S target; N week, P end; W2 weekend; Z:AA MTR map; G TX parts; H LV/MB parts
    var perUnit = {};
    for (var i = 1; i < lists.length; i++) {
      var J = col(lists[i], 9), K = col(lists[i], 10), L = col(lists[i], 11);
      if (blank(J) && blank(K)) continue;
      var key = lc(str(J) + '|' + str(K));
      if (!(key in perUnit)) perUnit[key] = L;
    }
    function vlookup(c1, c2, v) { for (var i = 1; i < lists.length; i++) if (eq(col(lists[i], c1), v)) return { v: col(lists[i], c2) }; return null; }
    function target(line) { var r = vlookup(17, 18, line); return r ? r.v : null; } // null = not found, '' = blank
    var weekend = col(lists[1], 22);
    var mtrMap = {}; for (i = 1; i < lists.length; i++) { var z = col(lists[i], 25); if (!blank(z) && !(lc(z) in mtrMap)) mtrMap[lc(z)] = col(lists[i], 26); }
    var txParts = {}, lvParts = {}; listCol(6).forEach(function (p) { txParts[lc(p)] = 1; }); listCol(7).forEach(function (p) { lvParts[lc(p)] = 1; });

    // ---------- plan rows -> orders ----------
    var orders = [], orderByKey = {}, newKeys = { TX: [], MB: [], LV: [] }, fgTab = { TX: {}, MB: {}, LV: {} };
    var usedKeys = {}; inp.calc.forEach(function (c) { usedKeys[lc(c[0])] = 1; });
    ['TX', 'MB', 'LV'].forEach(function (tab) {
      var P = PLAN[tab], rows = inp.plans[tab], last = rows.length;
      for (var r = 3; r < rows.length; r++) if (tab !== 'TX' && str(col(rows[r], 0)) === 'TOT') { last = r; break; }
      P.totRow = last < rows.length ? last : -1; P.lastData = last;
      for (r = 3; r < last; r++) {
        var row = rows[r], k = col(row, P.key), fg = col(row, P.fg);
        if (blank(k) && blank(fg)) continue;
        if (blank(k)) { // new order typed into the plan: give it a key; Calc rows are generated below
          var n = 1; while (usedKeys[lc(tab + '-N' + n)]) n++;
          k = tab + '-N' + n; usedKeys[lc(k)] = 1; newKeys[tab].push([r, k]);
        }
        var o = { key: k, tab: tab, r: r, row: row, fg: fg, qtyRaw: col(row, P.qty) };
        o.line = tab === 'LV' ? col(row, P.line) : tab;
        o.order = tab === 'TX' ? (r + 1) + P.orderAdd : weekNo(col(row, P.week)) * 1000 + (r + 1) + P.orderAdd;
        orders.push(o); orderByKey[lc(k)] = o;
        if (!blank(fg)) fgTab[tab][lc(fg)] = o.line;
      }
    });

    // ---------- Calc rows (static map + generated rows for new orders) ----------
    var calc = [], newCalc = [];
    inp.calc.forEach(function (c) { calc.push({ A: c[0], tabHint: c[2], pcol: c[3], F: c[5], G: c[6], H: c[7] }); });
    // template: plan column -> [stage, part] per tab, from existing map
    var tmpl = { TX: {}, MB: {}, LV: {} };
    calc.forEach(function (c) { var o = orderByKey[lc(c.A)]; if (o && isNum(c.pcol)) tmpl[o.tab][c.pcol] = [c.F, c.G]; });
    ['TX', 'MB', 'LV'].forEach(function (tab) {
      newKeys[tab].forEach(function (nk) {
        var o = orderByKey[lc(nk[1])], cols = Object.keys(tmpl[tab]).map(Number).sort(function (a, b) { return a - b; });
        cols.forEach(function (pc) {
          var v = col(o.row, pc); if (v === '-' || v === 'OSP') return;
          var nc = [nk[1], tab === 'LV' ? '' : tab, tab, pc, '', tmpl[tab][pc][0], tmpl[tab][pc][1], ''];
          newCalc.push(nc); calc.push({ A: nc[0], tabHint: tab, pcol: pc, F: nc[5], G: nc[6], H: '' });
        });
      });
    });
    // rows of deleted plan rows drop out; so does a component the plan marks as not needed ('-' / 'OSP' typed in its cell,
    // also when typed after the MO got its Calc rows): it never counts in Done, Achievement or the stage sets
    var naCells = []; // [order, plan column] of the cells a part never passes (NO_STAGE): written as '-'
    calc = calc.filter(function (c) {
      var o = orderByKey[lc(c.A)]; if (!o) return false;
      if (noStage(o.tab, c.G, c.F)) { if (isNum(c.pcol)) naCells.push([o, c.pcol]); return false; }
      var v = isNum(c.pcol) ? col(o.row, c.pcol) : ''; return v !== '-' && v !== 'OSP';
    });
    calc.forEach(function (c) {
      var o = orderByKey[lc(c.A)];
      c.o = o; c.B = o.line; c.E = o.fg; c.I = N(o.qtyRaw); c.K = o.order;
      c.Hn = c.Ht = N(c.H); c.J = Math.max(c.I - c.Hn, 0); // Ht: the opening as typed (Hn of a TX Bending / Cutting pair becomes the larger of the two)
      c.Z = str(c.E) + '|' + str(c.F) + '|' + str(c.G);
      c.V = perUnit.hasOwnProperty(lc(str(c.B) + '|' + str(c.G))) ? perUnit[lc(str(c.B) + '|' + str(c.G))] : '';
    });
    function txTwins(f) { // TX Cutting / Bending rows of the same MO + component (bending = cutting, D105 + D148)
      var cut = {}; calc.forEach(function (c) { if (c.o.tab === 'TX' && eq(c.F, 'Cutting')) cut[lc(c.A) + '|' + lc(str(c.G))] = c; });
      calc.forEach(function (c) { var k = cut[lc(c.A) + '|' + lc(str(c.G))]; if (k && c.o.tab === 'TX' && eq(c.F, 'Bending')) f(c, k); });
    }
    txTwins(function (b, c) { var h = Math.max(b.Hn, c.Hn); [b, c].forEach(function (x) { if (x.Hn < h) { x.Hn = h; x.J = Math.max(x.I - h, 0); } }); }); // opening balance: Bending = Cutting, the larger of the two typed (D105, D148)

    // ---------- Lists E: FG list ----------
    var fgSeen = {}, fgList = [];
    [['MB', 0], ['LV', 0], ['TX', 0]].forEach(function (t) {
      var tab = t[0], P = PLAN[tab], rows = inp.plans[tab];
      for (var r = 3; r < P.lastData; r++) { var v = col(rows[r], P.fg); if (blank(v)) continue; var k = isNum(v) ? 'n' + v : 's' + str(v); if (!fgSeen[k]) { fgSeen[k] = 1; fgList.push(v); } }
    });
    fgList = stableSort(fgList.map(function (v) { return [v]; }), [[0, true]]).map(function (r) { return r[0]; });
    var fgInList = {}; fgList.forEach(function (v) { fgInList[lc(str(v))] = 1; });

    // ---------- Log: MO / BOM / Parts # (Beda 05-12 15:01-15:02) ----------
    // Log row as the engine sees it: 0 Date, 1 Shift, 2 Stage, 3 Machine, 4 FG, 5 Part, 6 Qty, 7 Note, 8 Parts #, 9 MO, 10 BOM.
    // - MO given: the qty goes to that MO first (FG may be left blank). BOM given on a TX FG with several BoMs in the
    //   plan: to the MOs of that BoM first. Otherwise spread over the open MOs of the FG, oldest first.
    // - Parts # given: the row is only some parts of the component (Form TX legend numbers). The component counts as
    //   made only when every part the Parts Map lists for that model + component is done: whole units =
    //   min over those parts of (qty / pcs per unit), per MO / BoM / FG target, cumulative by date and shift.
    //   Plans, MO Status and the dashboard use those whole units; Machine Logs and the Daily Report show the parts.
    function normMO(x) { return lc(str(x).replace(/[\s\u00a0]/g, '')); }
    var moIdx = {}, fgBoms = {}, bomFgs = {};
    orders.forEach(function (o) {
      var P = PLAN[o.tab], m = normMO(col(o.row, P.mo));
      o.bom = o.tab === 'TX' ? trimS(col(o.row, P.bom)) : '';
      if (o.bom) { (fgBoms[lc(str(o.fg))] = fgBoms[lc(str(o.fg))] || {})[lc(o.bom)] = o.bom; (bomFgs[lc(o.bom)] = bomFgs[lc(o.bom)] || {})[lc(str(o.fg))] = o.fg; }
      if (!m) return;
      [m, '#' + m.replace(/^.*mo\//, '')].forEach(function (k) { moIdx[k] = moIdx.hasOwnProperty(k) && moIdx[k] !== o ? null : o; });
    });
    function findMO(v) { // undefined = not in plan, null = matches several plan rows
      var m = normMO(v), s = '#' + m.replace(/^.*mo\//, '');
      return moIdx.hasOwnProperty(m) ? moIdx[m] : moIdx[s];
    }
    function keysOf(o) { return o ? Object.keys(o) : []; }
    var pmap = {}, legName = {}, legKey = {}; // legKey: line|component|part # -> key part on any model of the line (D200)
    (inp.pmap || []).forEach(function (r) {
      var m = trimS(col(r, 1)), c = trimS(col(r, 2)), n = col(r, 3), pcs = col(r, 5); if (!m || !c || !isNum(n)) return;
      (pmap[lc(m + '|' + c)] = pmap[lc(m + '|' + c)] || {})[n] = { name: str(col(r, 4)), pcs: isNum(pcs) && pcs > 0 ? pcs : 1, bent: eq(col(r, 9), 'Yes'), key: eq(col(r, 11), 'Yes') };
      legName[lc(c + '|' + n)] = str(col(r, 4));
      var lk = lc(trimS(col(r, 0)) + '|' + c + '|' + n); legKey[lk] = !!legKey[lk] || eq(col(r, 11), 'Yes');
    });
    function keyMark(map, n) { // Pieces + Details part lines: does this part make the unit? (Beda 09-12 07:42, D202; a map with no key part: every part counts, D098)
      var any = Object.keys(map).some(function (k) { return map[k].key; });
      return (any ? map[n].key : true) ? '  ·  KEY' : '  ·  not key';
    }
    function partNos(v) { // "1, 3-5" -> [1, 3, 4, 5]; null when not readable
      var s = str(v).replace(/\s/g, ''), out = [], ok = true; if (!s) return [];
      s.split(/[,;\/+&]/).forEach(function (t) {
        if (!t) return; var m = /^(\d+)(?:-(\d+))?$/.exec(t); if (!m) { ok = false; return; }
        var a = +m[1], b = m[2] ? +m[2] : a; if (b < a || b - a > 40) { ok = false; return; }
        for (var k = a; k <= b; k++) if (out.indexOf(k) < 0) out.push(k);
      });
      return ok && out.length ? out.sort(function (a, b) { return a - b; }) : null;
    }
    function partsLabel(part, nos) { return nos.map(function (n) { var nm = legName[lc(str(part) + '|' + n)]; return nm ? n + ' ' + nm : String(n); }).join(' · '); }
    function isOk(i) { return logIJ[i][0].charAt(0) === '✓'; }
    var SH = { day: 0, night: 1 };
    // Meter-box parts cut as several pieces per box (Beda's 16637 / 16639 cutting sheets 05-12: Hinge Cover qty 3 x, Glass holder 2 x):
    // Log cutting qty is pieces, plans count boxes.
    var MB_CUT_PCS = { 'hng cov': 3, 'glass': 2 };
    var PCS_R0 = 4, pcsMemo = null, pcsGotR = null, nkMemo = {}, wholeU = {}; // the Pieces tab (format-scripts/pieces_setup.py) and the first row of its view (RS_VIEWS_ 'PC')

    var log = inp.log.map(function (r) { r = padRow(r, 11); if (eq(r[2], 'Pressing')) { r[2] = 'Bending'; r.press = true; } return r; }), logIJ = [], logX = [], eff = [], pBuckets = {}, pBucketList = [];
    var PCS_ONLY = '✓ · pieces only: '; // counted as pieces in the reports, never placed on a plan (Beda 06-12: 'record them too')
    log.forEach(function (lr, i) {
      var x = { mo: col(lr, 9), bom: trimS(col(lr, 10)), pn: col(lr, 8), o: undefined, nos: [], map: null, model: '', pinMO: '', pinBOM: '' };
      if (!blank(x.mo)) { x.o = findMO(x.mo); if (x.o && blank(lr[4])) lr[4] = x.o.fg; }
      if (blank(lr[4]) && x.bom) { var fs = keysOf(bomFgs[lc(x.bom)]); if (fs.length === 1) lr[4] = bomFgs[lc(x.bom)][fs[0]]; }
      var A = col(lr, 0), B = col(lr, 1), C = col(lr, 2), E = col(lr, 4), F = col(lr, 5), G = col(lr, 6), I = '', Jl = '';
      var isTX = !blank(E) && fgTab.TX[lc(str(E))] !== undefined, boms = isTX ? fgBoms[lc(str(E))] : null;
      var ws = isWStep(C), isMB = !blank(E) && fgTab.MB[lc(str(E))] !== undefined;
      if (!blank(G)) {
        if (!blank(x.mo) && !x.o) I = x.o === null ? '⚠ MO matches several plan rows' : '⚠ MO not in plan';
        else if (blank(A) || blank(B) || blank(C) || blank(F)) I = '⚠ Missing data';
        else if (blank(E)) I = PCS_ONLY + 'no FG (standard part)'; // recorded as pieces (Beda 06-12 04:51)
        else if (x.o && !eq(x.o.fg, E)) I = '⚠ MO is for ' + str(x.o.fg);
        else if (!fgInList[lc(str(E))]) I = '⚠ FG not in plan';
        else if (isTX) I = !txParts[lc(str(F))] ? PCS_ONLY + 'not a plan part' : '✓';
        else I = !lvParts[lc(str(F))] ? PCS_ONLY + 'not a plan part' : (eq(C, 'Delivery') ? '⚠ No delivery for LV/MB' : '✓'); // Beda 05-12 13:44: delivery is TX only
        if (I === '✓' && x.bom && isTX && boms && !boms[lc(x.bom)]) I = '⚠ BOM not in plan for this FG';
        if (I === '✓' && x.bom && x.o && x.o.bom && !eq(x.o.bom, x.bom)) I = '⚠ BOM differs from the MO (' + x.o.bom + ')';
        if (I === '✓' && ws && !isMB) I = '⚠ ' + ws + ' is a meter-box stage: use Welding';
        if (I === '✓' && lr.press && !(isMB && MB_PRESS[lc(str(F))])) I = '⚠ Pressing is only for meter-box BODY / BOTT: use Bending';
        if (I === '✓' && !isNum(G)) I = '⚠ Qty is not a number';
        if (I === '✓' && !blank(x.pn)) { x.nos = partNos(x.pn); if (x.nos === null) { x.nos = []; I = '⚠ Parts # not readable (e.g. 1, 3-5)'; } }
      }
      if (!blank(E)) Jl = isTX ? 'TX' : (fgTab.MB[lc(str(E))] !== undefined ? 'MB' : (fgTab.LV[lc(str(E))] !== undefined ? fgTab.LV[lc(str(E))] : ''));
      x.C = ws === 'Grinding' ? 'Welding' : C; x.shot = eq(C, SHOT); x.step = (ws && ws !== 'Grinding') || x.shot; // plan stage this row moves (none for an earlier weld step or shot blasting)
      if (I === '✓' && !x.step) {
        var bl = keysOf(boms);
        x.model = x.bom || (x.o && x.o.bom) || (bl.length === 1 ? boms[bl[0]] : '') || str(E);
        if (x.o) x.pinMO = lc(x.o.key);
        else if (x.bom && bl.length > 1) x.pinBOM = lc(str(E) + '|' + x.bom);
        if (x.nos.length) {
          x.map = pmap[lc(x.model + '|' + str(F))] || pmap[lc(str(E) + '|' + str(F))] || pmap[lc(Jl + '|' + str(F))] || null; // last: the line's generic rows (USS / MB papers number parts by the form legend, D100)
          if (!x.map) I = '✓ · no parts map for ' + x.model + ' ' + str(F) + ': not counted in units';
          else {
            var unk = x.nos.filter(function (n) { return !x.map[n]; });
            if (unk.length) I = '✓ · Part # ' + unk.join(', ') + ' not in the parts map of ' + x.model;
          }
          // a bucket with no parts map never makes a unit, but its pieces still show on the report day
          var bk = [x.map ? '' : 'NM', x.pinMO ? 'MO:' + x.pinMO : (x.pinBOM ? 'BOM:' + x.pinBOM : 'FG:' + lc(str(E))), lc(str(x.C)), lc(str(F))].join('|');
          if (!pBuckets[bk]) { pBuckets[bk] = { rows: [], map: x.map || {}, fg: E, C: x.C, F: F, line: Jl, pinMO: x.pinMO, pinBOM: x.pinBOM, model: x.model, ref: x.o ? str(col(x.o.row, PLAN[x.o.tab].mo)) : x.model }; pBucketList.push(bk); }
          pBuckets[bk].rows.push(i);
        } else if (Jl === 'MB' && MB_CUT_PCS[lc(str(F))]) { // papers count pieces at every stage, the plan counts boxes (Beda 06-12: hinge covers bent / welded in pcs)
          x.conv = MB_CUT_PCS[lc(str(F))];
          var ck = ['CV', x.pinMO ? 'MO:' + x.pinMO : (x.pinBOM ? 'BOM:' + x.pinBOM : 'FG:' + lc(str(E))), lc(str(x.C)), lc(str(F))].join('|');
          if (!pBuckets[ck]) { pBuckets[ck] = { rows: [], map: { 1: { pcs: x.conv } }, conv: x.conv, fg: E, C: x.C, F: F, line: Jl, pinMO: x.pinMO, pinBOM: x.pinBOM, model: x.model, ref: '' }; pBucketList.push(ck); }
          pBuckets[ck].rows.push(i);
        } else eff.push({ A: A, B: B, C: x.C, fg: E, part: F, q: G, line: Jl, pinMO: x.pinMO, pinBOM: x.pinBOM, i: i });
      }
      logIJ.push([I, Jl]); logX.push(x);
    });
    // TX: bending production IS the cutting production (Beda 08-12 05:58, D148; it replaces 'the larger of bent and cut' of
    // D105): the Bending channel is a copy of the Cutting channel, whole components and part-level buckets alike, so every
    // Bending figure of a day = the Cutting figure. TX bending papers stay in the Log and on Machine Logs ('TX bending =
    // cutting: counted by the cutting paper' in Placed on MO) and count nowhere else.
    var effBP = []; // what the TX bending papers show, whole components: a floor under Cutting on the plan, never production of a day (D152)
    var cutAsBent = {}; // per FG + component: what was cut (c, cb) and what the bending papers show (b, bb), for Paper gaps
    (function () {
      function gapOf(fg, part) { var z = lc(str(fg) + '|' + str(part)); return (cutAsBent[z] = cutAsBent[z] || { c: [], b: [], cb: [], bb: [] }); }
      var keep = [], twin = [];
      eff.forEach(function (e) {
        var bent = eq(e.C, 'Bending');
        if (e.line !== 'TX' || e.i === undefined || !isNum(e.q) || !(bent || eq(e.C, 'Cutting'))) { keep.push(e); return; }
        if (isNum(e.A)) gapOf(e.fg, e.part)[bent ? 'b' : 'c'].push([e.A * 2 + (eq(e.B, 'Night') ? 1 : 0), e.q]);
        if (bent) { logX[e.i].byCut = (logX[e.i].byCut || 0) + e.q; effBP.push(e); return; }
        keep.push(e); twin.push(Object.assign({}, e, { C: 'Bending', syn: true }));
      });
      eff = keep.concat(twin);
      pBucketList = pBucketList.filter(function (bk) { // the bending papers by part #: kept aside for Paper gaps only
        var b = pBuckets[bk]; if (b.line !== 'TX' || !eq(b.C, 'Bending')) return true;
        b.rows.forEach(function (i) { if (isNum(col(log[i], 6))) logX[i].byCut = (logX[i].byCut || 0) + col(log[i], 6); });
        unitSteps(b, function (sl, q) { effBP.push({ A: Math.floor(sl / 2), B: sl % 2 ? 'Night' : 'Day', C: 'Bending', fg: b.fg, part: b.F, q: q, pinMO: b.pinMO, pinBOM: b.pinBOM }); });
        gapOf(b.fg, b.F).bb.push(b); delete pBuckets[bk]; return false;
      });
      pBucketList.slice().forEach(function (bk) {
        var b = pBuckets[bk]; if (b.line !== 'TX' || !eq(b.C, 'Cutting')) return;
        var p = bk.split('|'); p[p.length - 2] = 'bending'; var kb = p.join('|');
        pBuckets[kb] = Object.assign({}, b, { C: 'Bending', mirror: true }); pBucketList.push(kb); // the same rows, map and unit rule as its Cutting bucket
        gapOf(b.fg, b.F).cb.push(b);
      });
    })();
    // part rows -> whole-unit increments, slot by slot (date, Day before Night)
    function slotOf(r) { return isNum(col(r, 0)) ? col(r, 0) * 2 + (eq(col(r, 1), 'Night') ? 1 : 0) : null; }
    function cumThrough(b, maxSlot) { // pieces per part # through maxSlot
      var o = {};
      b.rows.forEach(function (i) { var s = slotOf(log[i]); if (s === null || s > maxSlot || !isNum(col(log[i], 6))) return; (b.conv ? [1] : logX[i].nos).forEach(function (n) { o[n] = (o[n] || 0) + col(log[i], 6); }); });
      return o;
    }
    function cumWin(b, lo, hi) { var a = cumThrough(b, hi), z = cumThrough(b, lo), o = {}; Object.keys(a).forEach(function (n) { var d = a[n] - (z[n] || 0); if (d > 0) o[n] = d; }); return o; } // pieces in slots (lo, hi]
    function slotsOf(b) { var sl = []; b.rows.forEach(function (i) { var s = slotOf(log[i]); if (s !== null && sl.indexOf(s) < 0) sl.push(s); }); return sl.sort(function (a, c) { return a - c; }); }
    function bucketState(b, maxSlot) { // pieces per part # through maxSlot, whole units, parts still missing for the next unit
      var cum = {}, nums = numsOf(b).sort(function (a, c) { return a - c; }), all = cumThrough(b, maxSlot);
      Object.keys(all).forEach(function (n) { if (b.map[n]) cum[n] = all[n]; });
      var sets = nums.reduce(function (m, n) { return Math.min(m, floor((cum[n] || 0) / b.map[n].pcs)); }, Infinity);
      sets = nums.length ? sets : 0;
      return { sets: sets, nums: nums, missing: nums.filter(function (n) { return floor((cum[n] || 0) / b.map[n].pcs) <= sets; }) };
    }
    // Report-day output (Beda 06-12 04:04): a day counts the whole units made from ITS OWN parts (min over the component's
    // parts of that day's pieces / pcs per unit); the pieces left over are shown as pieces with their part names.
    // Plans keep counting complete sets cumulatively (eff above): the unit is done once all its parts exist.
    // The parts that make a whole unit (Beda 06-12 13:59, D098): the KEY parts of the Parts Map (col L = Yes) when the
    // (Beda 09-12 06:03 + 06:09, D200: TX Core part 3 'Pressing beam stiffeners' and Tank parts 6 + 7 'Frame angles' are NOT key
    // parts, col L = No on every model.)
    // model + component has any; secondary parts never hold a unit back (they still show as pieces). At Bending only the
    // bent ones count (Beda 05-12): key parts that are bent, else every bent part. A TX Bending bucket is the copy of its
    // Cutting bucket (D148) and counts as that one does.
    function numsOf(b) {
      var ns = Object.keys(b.map).map(Number), m = b.map;
      function only(f, l) { var x = l.filter(function (n) { return m[n][f]; }); return x.length ? x : null; }
      var key = only('key', ns) || ns;
      if (eq(b.C, 'Bending') && !b.mirror) return only('bent', key) || only('bent', ns) || key;
      return key;
    }
    // Units FINISHED on the report day (Beda 07-12 06:33, D106): a unit counts in the shift its last needed part was done,
    // even when its other parts were done on earlier days (supersedes the day's-own-parts count of D091 for units).
    function doneIn(b, shift) {
      if (!rdNum) return 0;
      var lo = shift === 'Night' ? RD * 2 : RD * 2 - 1, hi = shift === 'Day' ? RD * 2 : RD * 2 + 1;
      return Math.max(0, bucketState(b, hi).sets - bucketState(b, lo).sets);
    }
    // Pieces beside the units (Beda 08-12 16:54, D198): counted the way the units are. Only the parts that make a unit
    // (numsOf: key parts; a part # the model's map lacks still counts unless it is a secondary part on every other model of the line, D200) count, and the units finished up to the end of the shift use the oldest pieces first (cumulative
    // sets, D106); the pieces shown = per part, the shift's own pieces still loose at its end:
    // min(pieces recorded in the shift, pieces through the shift - whole units x pcs per unit). Supersedes D091 dayOwn.
    function dayLoose(b, shift) {
      if (!rdNum) return [];
      var lo = shift === 'Night' ? RD * 2 : RD * 2 - 1, hi = shift === 'Day' ? RD * 2 : RD * 2 + 1;
      var nums = numsOf(b), win = cumWin(b, lo, hi), all = cumThrough(b, hi), sets = bucketState(b, hi).sets;
      return Object.keys(win).map(Number).sort(function (a, c) { return a - c; }).map(function (n) {
        if (nums.indexOf(n) >= 0) return [n, Math.max(0, Math.min(win[n], (all[n] || 0) - sets * b.map[n].pcs))];
        return [n, b.map[n] || legKey[lc(b.line + '|' + b.F + '|' + n)] === false ? 0 : win[n]]; // a secondary part of the map: not a unit's part, not counted; a part # the model's map lacks: all its pieces, unless that part # is secondary on every model of the line (D200)
      }).filter(function (x) { return x[1] > 0; });
    }
    function unitSteps(b, f) { var prev = 0; slotsOf(b).forEach(function (s) { var st = bucketState(b, s); b.last = st; if (st.sets !== prev) f(s, st.sets - prev); prev = st.sets; }); } // the whole units a bucket completes, slot by slot
    pBucketList.forEach(function (bk) {
      var b = pBuckets[bk];
      unitSteps(b, function (s, q) {
        eff.push({ A: Math.floor(s / 2), B: s % 2 ? 'Night' : 'Day', C: b.C, fg: b.fg, part: b.F, q: q, line: b.line, pinMO: b.pinMO, pinBOM: b.pinBOM,
          syn: !!b.mirror, rows: b.rows.filter(function (i) { return slotOf(log[i]) === s; }) }); // syn: the Log rows are placed once, by the Cutting bucket
      });
    });
    var ppMemo = null;
    function partsProgress() { // one row per part-level bucket worked on the report date (same for the whole run)
      if (ppMemo) return ppMemo;
      var out = ppMemo = [];
      if (!rdNum) return out;
      pBucketList.forEach(function (bk) {
        var b = pBuckets[bk], isD = function (i) { return col(log[i], 0) === RD; }, today = b.rows.filter(isD);
        if (!today.length) return;
        var q = [0, 0], nos = [];
        today.forEach(function (i) { q[eq(col(log[i], 1), 'Night') ? 1 : 0] += col(log[i], 6); logX[i].nos.forEach(function (n) { if (nos.indexOf(n) < 0) nos.push(n); }); });
        nos.sort(function (a, c) { return a - c; });
        var st = bucketState(b, RD * 2 + 1);
        var own = { units: doneIn(b, SHF || ''), left: dayLoose(b, SHF || '') }; var lp = own.left.reduce(function (t, x) { return t + x[1]; }, 0);
        var raw = own.left.map(function (x) { return { q: x[1], nm: b.conv ? str(b.F) : 'Part ' + x[0] + (legName[lc(str(b.F) + '|' + x[0])] ? ' ' + legName[lc(str(b.F) + '|' + x[0])].replace(/\s*\([^)]*\)/g, '') : '') }; }); // short name: no '(HV / LV)' notes
        out.push({ bk: bk, line: b.line, fg: b.fg, key: b.pinMO, model: b.model, ref: b.pinMO ? 'MO ' + b.ref.replace(/^.*MO\//i, '') : b.model, part: b.F, stage: b.C, nos: nos, q: q, sets: st.sets, missing: st.missing, of: st.nums.length, units: own.units, leftPcs: lp, left: raw });
      });
      return out;
    }
    // Report-day cell (Beda 06-12 04:04 + 04:15): '10 units + 16 pcs (8 × Part 1 Top plate, 8 × Part 3 Side plate)', or 'N pcs (...)'
    // when no whole unit was made from the day's own parts; no fractions. lefts = [{q, nm}] of one or more buckets.
    function pcsCell(units, lefts) {
      var by = {}, ord = [];
      lefts.forEach(function (x) { if (!(x.nm in by)) { by[x.nm] = 0; ord.push(x.nm); } by[x.nm] += x.q; });
      function pn(nm) { var m = /^Part (\d+)/.exec(nm); return m ? +m[1] : 1e9; }
      ord.sort(function (a, b) { return pn(a) - pn(b); });
      var tot = ord.reduce(function (t, nm) { return t + by[nm]; }, 0);
      if (!tot) return units;
      return (isNum(units) && units > 0 ? fmtInt(units) + ' units + ' : '') + fmtInt(tot) + ' pcs'; // counts only, no part names (Beda 06-12 04:35)
    }
    // A piece cell links to its rows on the Pieces tab (Beda 08-12 09:42, D153): the MO's rows (MO Items), else the line's
    // first MO with that component + stage, else the line's section. TX Bending = Cutting (D148): the Cutting rows.
    // The sheet takes the formula as it is (rsShow_); the Excel file turns it into a link to its own Pieces tab (rsFormula_).
    function pcsAt(r) { var pr = piecesTab().rows, t = pr[r - 4] && pr[r - 4][0]; return linkAt(PCS_GID, r, blockEnd(pr, r, t === 'S' ? ['S'] : ['M', 'S'])); } // an MO + component: its part lines; a line: its section
    function lineGrp(l) { return l === 'TX' || l === 'MB' ? l : 'LV'; } // a line's section on the Pieces tab
    function pcsLink(v, line, stage, part, moKey) {
      if (typeof v !== 'string' || v.indexOf('pcs') < 0) return v;
      var at = piecesTab().at, ln = lineGrp(line), st = ln === 'TX' && eq(stage, 'Bending') ? 'Cutting' : str(stage);
      var r = (moKey && at[lc(moKey + '|' + st + '|' + str(part))]) || at[lc(ln + '|' + st + '|' + str(part))] || at[lc(ln)];
      return r ? '=HYPERLINK("' + pcsAt(r) + '","' + v.replace(/"/g, '""') + '")' : v;
    }
    // ---------- Sources (Beda 09-12 07:42 + card 'both', D202): every number of the department tables links to its own
    // block on the Sources tab: a title row (what the number is, how it is counted), then the records behind it (Log rows of
    // the report day + shift, or the MTR lines for Delivery). The sheet also shows a summary of the block as the cell's note
    // (Report.gs rsNotes_). Blocks are made while the tables are built (srcLink), the view is read last (srcView).
    var SRC_R0 = 4, srcRows = [], srcAt = {}, srcEnd = {};
    // Looker Studio export: each department-table cell as numbers (line, stage, component, units, pcs shown, target / day)
    var lsDeptMap = {};
    function lsD(g, s, p, u, pc, tg) { lsDeptMap[g + '|' + s + '|' + p] = [g, s, p, N(u), N(pc), N(tg)]; }
    function srcMOs(i) { // the MOs a Log row went to, with their kVA
      var g = placedRow[i], os = [];
      if (g && g.ko && g.ko.length) g.ko.forEach(function (x) { os.push(x[0]); });
      else if (pendO[i]) os.push(pendO[i]); else if (logX[i].o) os.push(logX[i].o);
      var mo = [], kv = [];
      os.forEach(function (o) { var m = str(o.AO) || ('SOI ' + str(o.AN)); if (mo.indexOf(m) < 0) mo.push(m); var k = str(o.AQ).split(' · ')[0]; if (k && kv.indexOf(k) < 0) kv.push(k); });
      if (!mo.length && !blank(col(log[i], 9))) mo.push(str(col(log[i], 9))); // not placed (a shot blasting step): the MO as typed
      return [mo.join(' / '), kv.join(' / ')];
    }
    function srcPart(i) { // 'Parts #' of a Log row with KEY / not key per number (blank: whole component)
      var x = logX[i], m = x.map; if (!x.nos || !x.nos.length) return ['', 'whole component'];
      var F = str(col(log[i], 5)), L = logIJ[i][1];
      return [str(col(log[i], 8)), x.nos.map(function (n) {
        if (m && m[n]) return n + ' ' + (m[n].name || '') + (keyMark(m, n) === '  ·  KEY' ? ' (KEY)' : ' (not key)');
        var nm = legName[lc(F + '|' + n)] || '', k = legKey[lc(L + '|' + F + '|' + n)]; // not in this model's map: as on the other models of the line (D200)
        return n + ' ' + nm + (k === false ? ' (not key)' : k ? ' (KEY, not in this model\'s parts map)' : ' (not in the parts map)');
      }).join('; ')];
    }
    // Log rows of the report day (+ shift) behind one table cell: line group, plan stage (TX Bending = the Cutting rows, D148), component
    function srcLogRows(lines, stage, part, shot) {
      var out = []; if (!rdNum) return out;
      var st = lines.indexOf('TX') >= 0 && eq(stage, 'Bending') ? 'Cutting' : str(stage);
      log.forEach(function (r, i) {
        if (col(r, 0) !== RD || !isNum(col(r, 6)) || (SHF && !eq(col(r, 1), SHF)) || !eq(col(r, 5), part)) return;
        if (!lines.some(function (l) { return eq(logIJ[i][1], l); })) return;
        if (shot ? !logX[i].shot : (logX[i].shot || !eq(logX[i].C, st) || (logX[i].step && !eq(logX[i].C, 'Welding')))) return;
        out.push(i);
      });
      return out.sort(function (a, b) { return ((eq(log[a][1], 'Night') ? 1 : 0) - (eq(log[b][1], 'Night') ? 1 : 0)) || a - b; });
    }
    function srcPush(r) { srcRows.push(padRow(r, 12)); }
    // one block; returns the Sources row it starts on (the same cell asked again: the same block)
    function srcBlock(key, title, shown, how, head, recs, more, made) {
      key = lc(key); if (key in srcAt) return srcAt[key];
      if (srcRows.length) srcPush(['E']);
      var r0 = srcAt[key] = SRC_R0 + srcRows.length;
      srcPush(['T', title, '', '', '', '', 'Shown: ' + str(shown)]);
      srcPush(['W', how]);
      if (!recs.length) { srcPush(['N', 'No record behind this number on this day']); srcEnd[r0] = SRC_R0 + srcRows.length - 1; return r0; }
      srcPush(['H'].concat(head));
      recs.forEach(function (x) { srcPush(['R'].concat(x)); });
      if (made && made.length) { // how the units of the cell were made (Beda 09-12 09:40, D205)
        srcPush(['N', 'HOW THE UNITS WERE MADE  ·  per MO, the units whose last KEY part was done in this shift, and per KEY part the pieces that made them: loose from earlier days first (oldest pieces first), then this shift\'s. Used = units x pcs per unit.']);
        srcPush(['K'].concat(SRC_UHEAD));
        made.forEach(function (x) { srcPush(['U'].concat(x)); });
      }
      if (more && more.length) { // the KEY parts still missing to make whole units of the loose pieces (Beda 09-12 08:36, D203)
        srcPush(['N', 'TO MAKE WHOLE UNITS  ·  per MO, the KEY parts and pieces still missing at the end of the shift. Loose = every loose piece so far (any day), after the whole units, so the column adds up to the pcs shown or more (older loose pieces). Tap Pieces for the MO\'s full parts list. extra: MOs done = every MO of this BoM already has this component, no MO needs these pieces (check the papers). Grey rows = NOT KEY parts of that MO (the unit is complete without them): what the MO needs, what was cut, what is left.']);
        srcPush(['K'].concat(SRC_KHEAD));
        more.forEach(function (x) { srcPush(x[0] === 'Q' ? x : ['G'].concat(x)); }); // Q: a NOT KEY part of the MO above (D204)
      }
      srcEnd[r0] = SRC_R0 + srcRows.length - 1;
      return r0;
    }
    var SRC_KHEAD = ['Missing: 1 unit', 'Missing: all', 'Units', 'MO', 'kVA', 'FG  ·  BoM', 'Part #', 'Part (KEY)  ·  pcs per unit', 'Loose', 'The next unit still needs', 'Pieces tab']; // columns as the records above (MO in E ... Part in I)
    function srcMissing(lines, stage, part) { // per bucket of the cell with loose pieces: per KEY part, loose pieces and what is missing
      var out = []; if (!rdNum) return out;
      var hi = SHF === 'Day' ? RD * 2 : RD * 2 + 1, at = piecesTab().at, pg = pcsGotR || {};
      partsProgress().forEach(function (x) {
        if (!x.leftPcs || !qSh(x.q) || !eq(x.stage, stage) || !eq(x.part, part) || !lines.some(function (l) { return eq(x.line, l); })) return;
        var b = pBuckets[x.bk]; if (!b || b.conv) return;
        var nums = numsOf(b).sort(function (a, c) { return a - c; }), all = cumThrough(b, hi), sets = bucketState(b, hi).sets, have = {}, k = 0;
        nums.forEach(function (n) { have[n] = Math.max(0, (all[n] || 0) - sets * b.map[n].pcs); k = Math.max(k, Math.ceil(have[n] / b.map[n].pcs)); });
        // a part # this model's map lacks counts as pieces of the day (dayLoose, D200) but never makes a unit: listed too, so the Loose column covers the cell's pcs
        var un = Object.keys(all).map(Number).filter(function (n) { return !b.map[n] && all[n] > 0 && legKey[lc(b.line + '|' + b.F + '|' + n)] !== false; }).sort(function (a, c) { return a - c; });
        if (!k && !un.length) return;
        // the MO(s) the Pieces tab puts this bucket's loose pieces on (same split, pcsGot), so the link opens that MO's block
        var gl = Object.keys(pg).map(function (gk) { return pg[gk]; }).filter(function (g) { return g.bks.indexOf(x.bk) >= 0; }).sort(function (a, c) { return a.c.K - c.c.K; });
        var c0 = gl[0] && gl[0].c, o = c0 ? c0.o : ppMO(x), r = c0 && at[lc(c0.A + '|' + str(c0.F) + '|' + str(c0.G))];
        var mo = (o ? str(o.AO) || ('SOI ' + str(o.AN)) : x.ref) + (gl.length > 1 ? '  (+' + (gl.length - 1) + ')' : ''), kv = o ? str(o.AQ).split(' · ')[0] : '', fb = o ? fgBom(o) : str(x.model || x.fg);
        var next = nums.filter(function (n) { return have[n] < b.map[n].pcs; }).map(function (n) { return 'P' + n + ' ×' + (b.map[n].pcs - have[n]); }).join('   ');
        nums.forEach(function (n, j) {
          var p = b.map[n].pcs, h = have[n];
          out.push([Math.max(0, p - h), Math.max(0, k * p - h), j ? '' : k, j ? '' : mo, j ? '' : kv, j ? '' : fb, n, (b.map[n].name || '') + '  ·  ' + p + ' / unit', h,
            j ? '' : next || 'nothing', j ? '' : r ? '=HYPERLINK("' + pcsAt(r) + '","Pieces ▸")' : 'extra: MOs done']);
        });
        un.forEach(function (n, j) {
          var f = !nums.length && !j;
          out.push(['', '', f ? k : '', f ? mo : '', f ? kv : '', f ? fb : '', n, 'Part # ' + n + '  ·  not in this model\'s parts map: pieces only', all[n], f ? next || 'nothing' : '', f && r ? '=HYPERLINK("' + pcsAt(r) + '","Pieces ▸")' : '']);
        });
        if (gl.length) Object.keys(b.map).map(Number).sort(function (a, c) { return a - c; }).forEach(function (n) { // its NOT KEY parts (Beda 09-12 09:14, D204)
          if (!isNK(b.map, n)) return;
          var p = b.map[n].pcs, need = 0, done = 0;
          gl.forEach(function (g) { var c = g.c; need += c.I * p; done += pcsDone(c, b.map, n, 0, 0, RD * 2 + 1); });
          out.push(['Q', '', '', '', '', '', '', n, (b.map[n].name || '') + '  ·  ' + p + ' / unit  ·  not key', '', 'MO needs ' + fmtInt(need) + '  ·  cut ' + fmtInt(done) + '  ·  left ' + fmtInt(need - done), '']);
        });
      });
      return out;
    }
    var SRC_UHEAD = ['Units made', 'MO', 'kVA', 'FG  ·  BoM', 'Part #', 'Part (KEY)  ·  pcs per unit', 'Loose before', 'Cut this shift', 'Used in the units', 'of them older loose', 'Loose after'];
    function srcMade(lines, stage, part, v) { // per bucket of the cell that finished units in the shift: the KEY parts' pieces that made them (D205)
      var out = []; if (!rdNum) return out;
      var lo = SHF === 'Night' ? RD * 2 : RD * 2 - 1, hi = SHF === 'Day' ? RD * 2 : RD * 2 + 1, tot = 0;
      partsProgress().forEach(function (x) {
        if (!x.units || !eq(x.stage, stage) || !eq(x.part, part) || !lines.some(function (l) { return eq(x.line, l); })) return;
        var b = pBuckets[x.bk]; if (!b || b.conv) return;
        var nums = numsOf(b).slice().sort(function (a, c) { return a - c; }), z = cumThrough(b, lo), all = cumThrough(b, hi), s0 = bucketState(b, lo).sets, u = x.units, mos = [];
        tot += u;
        b.rows.forEach(function (i) { var g = placedRow[i]; if (col(log[i], 0) === RD && g) g.o.forEach(function (m) { if (mos.indexOf(m) < 0) mos.push(m); }); });
        var o = ppMO(x), kv = o ? str(o.AQ).split(' · ')[0] : '', fb = o ? fgBom(o) : str(x.model || x.fg), mo = mos.length ? mos.join(' / ') : (o ? str(o.AO) : x.ref);
        nums.forEach(function (n, j) {
          var p = b.map[n].pcs, lb = Math.max(0, (z[n] || 0) - s0 * p), cut = (all[n] || 0) - (z[n] || 0), used = u * p;
          out.push([j ? '' : u, j ? '' : mo, j ? '' : kv, j ? '' : fb, n, (b.map[n].name || '') + '  ·  ' + p + ' / unit', lb, cut, used, Math.min(lb, used), Math.max(0, (all[n] || 0) - (s0 + u) * p)]);
        });
      });
      var m = /^([\d,]+) units?/.exec(str(v)), cu = m ? +m[1].replace(/,/g, '') : isNum(v) ? v : 0;
      if (tot && cu > tot) out.push([cu - tot, '', '', '', '', 'Whole component on the paper (no Parts #): see the rows above', '', '', '', '', '']);
      return out;
    }
    var SRC_HEAD = ['Date', 'Shift', 'Machine', 'MO', 'kVA', 'FG  ·  BoM', 'Parts #', 'Part  (KEY = makes the unit)', 'Qty', 'Counted', 'Log row'];
    function srcLogRecs(rows) {
      return rows.map(function (i) {
        var r = log[i], mo = srcMOs(i), pt = srcPart(i), ok = logIJ[i][0];
        return [isNum(r[0]) ? fmtDMY(r[0]) : str(r[0]), str(r[1]), str(r[3]), mo[0], mo[1], str(r[4]) + (blank(col(r, 10)) ? '' : '  ·  ' + str(col(r, 10))), pt[0], pt[1], col(r, 6), ok.charAt(0) === '✓' ? (ok === '✓' ? 'yes' : 'yes ' + ok.slice(1).trim()) : 'no: ' + ok.replace(/^⚠\s*/, ''), i + 2];
      });
    }
    function srcShTxt() { return SHF ? SHF : 'Day + Night'; }
    function srcLink(v, r) { // the cell as a link to its Sources block (text, as every report link: rsLinkText_)
      if (!r || v === '-' || v === '' || v === null || v === undefined) return v;
      return '=HYPERLINK("' + linkAt(SRC_GID, r, srcEnd[r]) + '","' + str(v).replace(/"/g, '""') + '")';
    }
    var SRC_HOW = 'Units = whole units whose last KEY part was done in this shift (cumulative sets, D106); pcs = KEY-part pieces of this shift not in a whole unit (D198, D200). Rows marked not key do not count.';
    function srcDept(lines, stage, part, label, v, shot) {
      var day = rdNum ? DWD[ymd(RD)[3]] + ' ' + fmtDMY(RD) : '';
      var cb = lines.indexOf('TX') >= 0 && (eq(stage, 'Bending') || eq(stage, 'Cutting')) && !shot; // TX Bending = Cutting (D148): one block for both cells
      var title = label.toUpperCase() + '  ·  ' + lines.join(' / ') + '  ·  ' + (cb ? 'Cutting = Bending' : stage) + '  ·  ' + day + '  ·  ' + srcShTxt(); // the item first, plain to see (Beda 09-12 08:36)
      var how = shot ? 'Shot blasting: whole components (pieces when Parts # are given) recorded on this day.' : (cb ? 'TX Bending = the Cutting figure (D148): the rows are the cutting records. ' : '') + SRC_HOW;
      if (cb) stage = 'Cutting';
      var recs = srcLogRecs(srcLogRows(lines, stage, part, shot)); if (!recs.length && (v === 0 || v === '0')) return v; // a 0 with no record: no block
      return srcLink(v, srcBlock(lines.join('|') + '|' + stage + '|' + part + '|' + (shot ? 'shot' : ''), title, v, how, SRC_HEAD, recs, shot ? null : srcMissing(lines, stage, part), shot ? null : srcMade(lines, stage, part, v)));
    }
    var SRC_DHEAD = ['Date', 'MTR', 'SOI', 'BoM / MSN', 'MO', 'kVA', 'Item', 'Part code', 'Qty', 'Plan month', ''];
    function srcDelivery(part, label, v) { // the MTR lines supplied to Area 2 on the report day for one component
      var recs = [], day = rdNum ? DWD[ymd(RD)[3]] + ' ' + fmtDMY(RD) : '';
      if (rdNum) inp.mtr.forEach(function (m) {
        var pt = mtrMap[lc(trimS(col(m, 4)))]; if (!eq(col(m, 0), RD) || blank(pt) || pt === undefined || !eq(pt, part) || !isNum(col(m, 7))) return;
        var soi = trimS(col(m, 2)), sois = soi.split(/\s*[&,\/]\s*/).map(lc), mb = msnBom(col(m, 3), soiBoms[lc(soi)]), mo = [], kv = [];
        orders.forEach(function (o) {
          if (o.tab !== 'TX' || (sois.indexOf(lc(trimS(str(o.AN)))) < 0 && !eq(o.AN, soi)) || (mb.bom && o.bom && !eq(o.bom, mb.bom))) return;
          if (mo.indexOf(str(o.AO)) < 0) mo.push(str(o.AO)); var k = str(o.AQ).split(' · ')[0]; if (k && kv.indexOf(k) < 0) kv.push(k);
        });
        recs.push([fmtDMY(col(m, 0)), str(col(m, 6)), soi, str(col(m, 3)), mo.join(' / '), kv.join(' / '), str(col(m, 4)), str(col(m, 5)), col(m, 7), str(col(m, 1)), '']);
      });
      if (!recs.length && (v === 0 || v === '0')) return v;
      return srcLink(v, srcBlock('TX|Delivery|' + part, label.toUpperCase() + '  ·  TX  ·  Delivery  ·  ' + day + '  ·  whole day', v,
        'Delivery = what the MTR sheet shows supplied to Industrial Area 2 on this day (whole day; the MTR has no shift).', SRC_DHEAD, recs));
    }
    function srcView() { return { rows: srcRows.length ? srcRows : [padRow(['N', 'Pick a report day'], 12)], top: (rdNum ? DWD[ymd(RD)[3]] + ' ' + fmtDMY(RD) + '   ·   ' : '') + srcShTxt() + '   ·   the records behind each number of the Daily Report department tables' }; }
    var sBefore = {}, sBeforeM = {}, sOn = {}, sOnDay = {}, sAll = {}, sLineOn = {}, pinM = { b: {}, d: {}, o: {}, a: {}, m: {} }, pinB = { b: {}, d: {}, o: {}, a: {}, m: {} };
    var pinZ = { b: {}, d: {}, o: {}, a: {}, m: {} }; // all pinned qty (MO or BoM) per FG|stage|part: it never joins the free spread
    function tally(e, S, pM, pB, pZ) { // one row into the sums of every cut: a = all, b = before the report day, m = before its month, o = on it, d = on its day shift
      var key = str(e.fg) + '|' + str(e.C) + '|' + str(e.part), pin = e.pinMO ? pM : (e.pinBOM ? pB : null), pk = (e.pinMO || e.pinBOM) + '|' + str(e.C) + '|' + str(e.part);
      function add(f) { addTo(S[f], key, e.q); if (pin) { addTo(pin[f], pk, e.q); addTo(pZ[f], key, e.q); } }
      add('a');
      if (isNum(e.A) && rdNum) { if (e.A < RD) add('b'); if (e.A < MS) add('m'); if (e.A === RD) { add('o'); if (eq(e.B, 'Day')) add('d'); } }
    }
    eff.forEach(function (e) {
      tally(e, { a: sAll, b: sBefore, m: sBeforeM, o: sOn, d: sOnDay }, pinM, pinB, pinZ);
      if (isNum(e.A) && rdNum && e.A === RD) addTo(sLineOn, str(e.line) + '|' + str(e.C) + '|' + str(e.part) + '|' + str(e.B), e.q);
    });
    // A component the TX bending papers show was certainly cut (Beda's card 08-12 06:29, D152): the bending papers, summed
    // and placed on the MOs like any stage (cuts b / d / o / a / m), are a floor under Bending and so under Cutting on the
    // plan (the D136 rule). They are not production of a day: that stays the cutting paper's (D148, RULE 4).
    var bpS = { b: {}, d: {}, o: {}, a: {}, m: {} }, bpM = { b: {}, d: {}, o: {}, a: {}, m: {} }, bpB = { b: {}, d: {}, o: {}, a: {}, m: {} }, bpZ = { b: {}, d: {}, o: {}, a: {}, m: {} };
    effBP.forEach(function (e) { tally(e, bpS, bpM, bpB, bpZ); });
    // the same report-day sums with part-level work counted as the day's own units (whole-component rows as they are)
    var sOnE = {}, sOnDayE = {}, sLineE = {}, sLineAllE = {}, pinME = { b: pinM.b, d: {}, o: {} }, pinBE = { b: pinB.b, d: {}, o: {} }, pinZE = { b: pinZ.b, d: {}, o: {} };
    function addE(e, uAll, uDay, uNight) {
      var key = str(e.fg) + '|' + str(e.C) + '|' + str(e.part), pin = e.pinMO ? pinME : (e.pinBOM ? pinBE : null), pk = (e.pinMO || e.pinBOM) + '|' + str(e.C) + '|' + str(e.part);
      var lk = str(e.line) + '|' + str(e.C) + '|' + str(e.part);
      addTo(sOnE, key, uAll); addTo(sOnDayE, key, uDay); if (pin) { addTo(pin.o, pk, uAll); addTo(pin.d, pk, uDay); addTo(pinZE.o, key, uAll); addTo(pinZE.d, key, uDay); }
      addTo(sLineAllE, lk, uAll); addTo(sLineE, lk + '|Day', uDay); addTo(sLineE, lk + '|Night', uNight);
    }
    if (rdNum) {
      eff.forEach(function (e) { if (e.i === undefined || e.A !== RD) return; var d = eq(e.B, 'Day'); addE(e, e.q, d ? e.q : 0, d ? 0 : e.q); });
      pBucketList.forEach(function (bk) {
        var b = pBuckets[bk], a = doneIn(b, ''); if (!a) return;
        addE({ fg: b.fg, C: b.C, part: b.F, line: b.line, pinMO: b.pinMO, pinBOM: b.pinBOM }, a, doneIn(b, 'Day'), doneIn(b, 'Night'));
      });
    }
    function lineShift(l, s, p, shift) { // report-day units per line/stage/part/shift ; shift '*' = whole day
      return shift === '*' ? sumIf(sLineAllE, l + '|' + s + '|' + p) : sumIf(sLineE, l + '|' + s + '|' + p + '|' + shift);
    }

    // ---------- MTR keys ----------
    // RULE 3 (Beda's card 07-12 13:52): an MTR supply line counts first on the MOs of its SOI whose BoM = the model written
    // on the line (MSN#, col D), oldest first, and never on an MO of another BoM of that SOI. An MSN one character away
    // from exactly one BoM of the SOI is read as that BoM. A line whose MSN matches no BoM of its SOI goes to the SOI's
    // only BoM, or, when the SOI holds several, to its MOs in order as before. Those lines, and supply over what the MOs of
    // a BoM need, are listed for review on the MTR tab (mtrRev). Sums are keyed SOI | component | BoM ('' = SOI order).
    var soiBoms = {}, bomName = {}; // SOI -> the BoMs of its TX MOs (lower case); bomName: as written in the plan
    orders.forEach(function (o) {
      if (o.tab !== 'TX' || blank(o.bom)) return;
      var k = lc(trimS(col(o.row, PLAN.TX.soi))), a = (soiBoms[k] = soiBoms[k] || []); if (a.indexOf(lc(o.bom)) < 0) a.push(lc(o.bom));
      bomName[lc(o.bom)] = o.bom;
    });
    function near1(a, b) { // the same text with one character changed, added or missing
      if (Math.abs(a.length - b.length) > 1) return false;
      var i = 0; while (i < a.length && i < b.length && a.charAt(i) === b.charAt(i)) i++;
      return a.length === b.length ? a.slice(i + 1) === b.slice(i + 1) : (a.length > b.length ? a.slice(i + 1) === b.slice(i) : a.slice(i) === b.slice(i + 1));
    }
    function msnBom(msn, boms) { // the BoM (lower case) an MSN stands for among boms; '' = none (SOI order); flag '' | 'typo' | 'other'
      var m = lc(trimS(msn)); boms = boms || [];
      if (boms.indexOf(m) >= 0) return { bom: m, flag: '' };
      if (boms.length === 1) return { bom: boms[0], flag: m ? 'other' : '' }; // no MSN on the line of a one-BoM project: nothing to review
      var nr = boms.filter(function (b) { return near1(m, b); });
      return nr.length === 1 ? { bom: nr[0], flag: 'typo' } : { bom: '', flag: 'other' };
    }
    var mtrTo = {}, mtrBefore = {}, mtrPre = {}, mtrPreM = {}, mtrMax = null, mtrRev = []; // mtrPre: supplied before tracking started (part of the opening); mtrPreM: before the report month
    var REV_FROM = null; // the review block looks back to the first day of the month before the report month
    if (rdNum) { var pm = ymd(MS - 1); REV_FROM = serialOf(pm[0], pm[1], 1); }
    inp.mtr.forEach(function (m) {
      var A = col(m, 0); if (isNum(A)) mtrMax = mtrMax === null ? A : Math.max(mtrMax, A);
      if (!isNum(A) || !rdNum) return; // any line in the MTR sheet = delivered, Ready or Done (Beda 05-12 18:43)
      var part = mtrMap[lc(trimS(col(m, 4)))]; if (part === undefined || blank(part)) return;
      var soi = trimS(col(m, 2)), boms = soiBoms[lc(soi)], mb = msnBom(col(m, 3), boms), key = soi + '|' + str(part) + '|' + mb.bom;
      if (A <= RD) addTo(mtrTo, key, col(m, 7));
      if (A < RD) addTo(mtrBefore, key, col(m, 7));
      if (A < TRACK_START) addTo(mtrPre, key, col(m, 7));
      if (A < MS) addTo(mtrPreM, key, col(m, 7));
      if (A <= RD && A >= REV_FROM && boms && mb.flag && isNum(col(m, 7))) mtrRev.push({ d: A, soi: soi, msn: trimS(col(m, 3)), part: str(part), q: col(m, 7), mtr: trimS(col(m, 6)), flag: mb.flag, bom: mb.bom, boms: boms });
    });
    // the supply of one cut (to the report day / before it / before tracking) on the TX Delivery rows: by BoM first, then
    // the lines with no BoM over the SOI's MOs in order; over (optional) collects what did not fit
    function mtrFill(map, f, over) {
      Object.keys(byAA).forEach(function (k) {
        var rows = byAA[k].slice().sort(function (a, b) { return a.K - b.K; }), left = {}, pool = sumIf(map, rows[0].AA + '|');
        rows.forEach(function (c) { // an MO with no BoM in the plan has no bucket of its own: it takes from the project pool only
          var kb = lc(c.o.bom); if (!kb) { c[f] = 0; return; }
          if (!(kb in left)) left[kb] = sumIf(map, c.AA + '|' + kb);
          var t = Math.min(left[kb], c.I); left[kb] -= t; c[f] = t;
        });
        rows.forEach(function (c) { var t = Math.min(pool, c.I - c[f]); c[f] += t; pool -= t; });
        if (over) { // what no MO of the plan needs, per SOI | component | BoM
          Object.keys(left).forEach(function (kb) { if (left[kb] > 0) over[rows[0].AA + '|' + kb] = left[kb]; });
          if (pool > 0) over[rows[0].AA + '|'] = pool;
        }
      });
    }

    // ---------- Calc per row ----------
    var byZ = {}, byAA = {};
    calc.forEach(function (c) { (byZ[lc(c.Z)] = byZ[lc(c.Z)] || []).push(c); });
    // TX Delivery rows: AA = the MTR key (SOI | component); the supply fills the MOs of its BoM oldest first (mtrFill):
    // AE0 = supplied before tracking started (part of the opening), AF before the report day, AE through it
    calc.forEach(function (c) {
      c.AA = (c.o.tab === 'TX' && eq(c.F, 'Delivery')) ? str(c.o.row[PLAN.TX.soi] === undefined ? '' : col(c.o.row, PLAN.TX.soi)) + '|' + str(c.G) : '';
      if (c.AA !== '') (byAA[lc(c.AA)] = byAA[lc(c.AA)] || []).push(c);
    });
    var rollGrp = {}; // the rows of one MO + component, last stage first
    calc.forEach(function (c) { var k = lc(c.A) + '|' + lc(str(c.G)); (rollGrp[k] = rollGrp[k] || []).push(c); });
    Object.keys(rollGrp).forEach(function (k) { rollGrp[k].sort(function (a, b) { return STAGES.indexOf(str(b.F)) - STAGES.indexOf(str(a.F)); }); });
    calc.forEach(function (c) { if (c.AA === '') c.AE0 = c.AE = c.AF = c.AEm = ''; });
    var overPre = {}, overTo = {};
    mtrFill(mtrPre, 'AE0', overPre); mtrFill(mtrPreM, 'AEm'); mtrFill(mtrBefore, 'AF'); mtrFill(mtrTo, 'AE', overTo);
    // supplied since tracking started and needed by no MO of the plan (older over-supply is history, it stays out)
    var mtrOver = Object.keys(overTo).map(function (k) { var p = k.split('|'); return { aa: p[0] + '|' + p[1], bom: p[2], q: overTo[k] - (overPre[k] || 0) }; }).filter(function (x) { return x.q > 0; });
    // Allocation per FG|stage|part, orders oldest first. A Log row that names an MO goes to that MO; what the MO does not need
    // goes to the other MOs of its BoM. A row that names a BoM goes to the MOs of that BoM. Neither ever lands on another
    // BoM (Beda 07-12 13:01): what is left stays 'not placed' for review. Only rows with the FG alone are spread over all
    // open orders of the FG, oldest first. Each MO is capped at what it still needs (J).
    function pinSum(pm, cuts, k) { return cuts.reduce(function (t, c) { return t + sumIf(pm[c], k); }, 0); }
    function bomKey(c) { return c.o.bom ? lc(str(c.E) + '|' + c.o.bom) : ''; }
    // Paper BoM corrections (Lists AJ:AM: Paper BoM, Component, Counted on MO, Decided; Beda's cards 07-12 13:26): what the
    // papers recorded under a BoM beyond what the MOs of that BoM need belongs to the MO(s) listed there (the paper wrote
    // the wrong BoM). Only the listed pairs: 'no crossing to another BoM' stays the rule for everything else.
    var ROUTE = {};
    for (var ri = 1; ri < lists.length; ri++) {
      var rb = col(lists[ri], 35), rm = col(lists[ri], 37); if (blank(rb) || blank(rm)) continue;
      var rk = lc(trimS(str(rb))) + '|' + lc(trimS(str(col(lists[ri], 36))));
      (ROUTE[rk] = ROUTE[rk] || { mo: {}, why: str(col(lists[ri], 38)) }).mo[lc(trimS(str(rm)))] = 1;
    }
    function routeOf(bk, part) { return bk ? ROUTE[bk.slice(bk.indexOf('|') + 1) + '|' + lc(str(part))] : null; } // bk: a bomKey
    function moNo(c) { return lc(trimS(str(col(c.o.row, PLAN[c.o.tab].mo)))); }
    function allocZ(list, total, cuts, spill, pmM, pmB, pmZ, capOf) { // spill (optional): records the pinned qty that did not fit its own MO / BoM; capOf (optional): what an MO can still take
      var pinM_ = pmM || pinM, pinB_ = pmB || pinB, rem = list.map(capOf || function (c) { return c.J; }), got = list.map(function () { return 0; });
      if (!list.length) return got;
      function give(j, amt) { var u = Math.min(amt, rem[j]); if (u <= 0) return 0; got[j] += u; rem[j] -= u; return u; }
      var sp = lc(str(list[0].F) + '|' + str(list[0].G)), overB = {}, free = total - pinSum(pmZ || pinZ, cuts, list[0].Z);
      list.forEach(function (c, j) {
        var p = pinSum(pinM_, cuts, lc(c.A) + '|' + str(c.F) + '|' + str(c.G)); if (p <= 0) return;
        var over = p - give(j, p); if (over <= 0) return;
        if (spill) spill['MO:' + lc(c.A) + '|' + sp] = over;
        if (c.o.bom) overB[bomKey(c)] = (overB[bomKey(c)] || 0) + over; else free += over; // a line without BoMs (LV, MB): any MO of the FG
      });
      var leftB = {};
      list.forEach(function (c) {
        var bk = bomKey(c); if (!bk || bk in leftB) return;
        var amt = pinSum(pinB_, cuts, bk + '|' + str(c.F) + '|' + str(c.G)) + (overB[bk] || 0);
        list.forEach(function (d, j) { if (amt > 0 && bomKey(d) === bk) amt -= give(j, amt); });
        leftB[bk] = amt;
      });
      Object.keys(leftB).forEach(function (bk) { // after every BoM took its own: a corrected paper BoM gives its rest to the listed MO(s)
        var amt = leftB[bk], rt = routeOf(bk, list[0].G);
        if (rt) list.forEach(function (d, j) { if (amt > 0 && rt.mo[moNo(d)]) amt -= give(j, amt); });
        if (spill && amt > 0) spill['BOM:' + bk + '|' + sp] = amt;
      });
      free = Math.max(free, 0);
      list.forEach(function (c, j) { free -= give(j, free); });
      return got;
    }
    var spillA = {};
    Object.keys(byZ).forEach(function (z) {
      var list = byZ[z].slice().sort(function (a, b) { return a.K - b.K; });
      var M = sumIf(sBefore, z), Nd = sumIf(sOnDay, z), O = sumIf(sOn, z);
      var gp = allocZ(list, M, ['b']), gq = allocZ(list, M + Nd, ['b', 'd']), gr = allocZ(list, M + O, ['b', 'o']), ga = allocZ(list, sumIf(sAll, z), ['a'], spillA);
      var gqE = allocZ(list, M + sumIf(sOnDayE, z), ['b', 'd'], null, pinME, pinBE, pinZE), grE = allocZ(list, M + sumIf(sOnE, z), ['b', 'o'], null, pinME, pinBE, pinZE);
      var gm = allocZ(list, sumIf(sBeforeM, z), ['m']); // done before the report month (Sheet 2)
      list.forEach(function (c, j) { c.gqE = gqE[j]; c.grE = grE[j]; c.gm = gm[j]; });
      list.forEach(function (c, j) { c.M = M; c.N = Nd; c.O = O; c.gp = gp[j]; c.gq = gq[j]; c.gr = gr[j]; c.ga = ga[j]; });
      if (sumIf(bpS.a, z)) { // the TX bending papers on these MOs (D152), over the bending opening as typed
        var bpAt = function (cuts) { return allocZ(list, pinSum(bpS, cuts, z), cuts, null, bpM, bpB, bpZ, function (c) { return Math.max(c.I - c.Ht, 0); }); };
        var bP = bpAt(['b']), bQ = bpAt(['b', 'd']), bR = bpAt(['b', 'o']), bA = bpAt(['a']), bPM = bpAt(['m']);
        list.forEach(function (c, j) { c.bp = { P: c.Ht + bP[j], Q: c.Ht + bQ[j], R: c.Ht + bR[j], AI: c.Ht + bA[j], PM: c.Ht + bPM[j] }; });
      }
    });
    // Placed on MO (Beda 05-12 19:05): the MO(s) each Log row's qty landed on, in allocZ's order (MO pin, BoM pin,
    // then oldest MO first), rows by date, Day before Night. Column E stays the user's pin; this is output only.
    var placedRow = log.map(function () { return null; }); // per Log row: { o: MO labels, m: qty per MO, un: qty not placed, ko: [[order, qty]] }
    var pendO = log.map(function () { return null; }); // per part Log row whose unit is not complete yet: the order the next unit goes to (Details)
    (function () {
      var got = placedRow, byZe = {};
      function moLbl(c) { var t = c.o.tab, m = str(col(c.o.row, PLAN[t].mo)); return m || ('SOI ' + str(col(c.o.row, PLAN[t].soi))); }
      function slotE(e) { return isNum(e.A) ? e.A * 2 + (eq(e.B, 'Night') ? 1 : 0) : 1e12; }
      function credit(e, lbl, u, rt, ord) { // rt: placed by a paper BoM correction; ord: the plan row (Details)
        if (e.syn) return;
        (e.i !== undefined ? [e.i] : e.rows || []).forEach(function (i) {
          var g = (got[i] = got[i] || { o: [], m: {}, un: 0 }); if (!g.m[lbl]) { g.m[lbl] = 0; g.o.push(lbl); } g.m[lbl] += u;
          g.ko = g.ko || []; var kk = g.ko.filter(function (x) { return x[0] === ord; })[0]; if (kk) kk[1] += u; else g.ko.push([ord, u]);
          if (rt) { g.rt = (g.rt || 0) + u; g.rtWhy = rt.why; g.rtMO = g.rtMO || []; if (g.rtMO.indexOf(lbl) < 0) g.rtMO.push(lbl); if (e.i === undefined) g.rows = e.rows; }
        });
      }
      eff.forEach(function (e) { if (!isNum(e.q) || e.q <= 0) return; var z = lc(str(e.fg) + '|' + str(e.C) + '|' + str(e.part)); (byZe[z] = byZe[z] || []).push(e); });
      Object.keys(byZe).forEach(function (z) {
        var list = (byZ[z] || []).slice().sort(function (a, b) { return a.K - b.K; }), cap = list.map(function (c) { return c.ga || 0; });
        var es = byZe[z].slice().sort(function (a, b) { return slotE(a) - slotE(b); }), left = es.map(function (e) { return e.q; });
        function take(k, ok, rt) { var e = es[k]; list.forEach(function (c, j) { if (left[k] <= 0 || cap[j] <= 0 || !ok(c)) return; var u = Math.min(left[k], cap[j]); cap[j] -= u; left[k] -= u; credit(e, moLbl(c), u, rt, c.o);
          if (e.i !== undefined && !e.syn) { var wk = lc(c.A) + '|' + str(c.F) + '|' + str(c.G); (wholeU[wk] = wholeU[wk] || []).push([slotE(e), u]); } }); } // whole-component rows: units made with all their parts (nkCut)
        es.forEach(function (e, k) { if (e.pinMO) take(k, function (c) { return lc(c.A) === e.pinMO; }); });
        es.forEach(function (e, k) { // what its MO did not need: the other MOs of the same BoM (any MO on a line without BoMs)
          if (!e.pinMO) return; var own = list.filter(function (c) { return lc(c.A) === e.pinMO; })[0]; if (!own) return;
          var bk = bomKey(own); take(k, bk ? function (c) { return bomKey(c) === bk; } : function () { return true; });
        });
        es.forEach(function (e, k) { if (e.pinBOM) take(k, function (c) { return bomKey(c) === e.pinBOM; }); });
        es.forEach(function (e, k) { // paper BoM corrected (ROUTE): the rest goes to the listed MO(s)
          var own = e.pinMO ? list.filter(function (c) { return lc(c.A) === e.pinMO; })[0] : null, rt = routeOf(e.pinBOM || (own ? bomKey(own) : ''), e.part);
          if (rt) take(k, function (c) { return rt.mo[moNo(c)] === 1; }, rt);
        });
        es.forEach(function (e, k) {
          if (!e.pinMO && !e.pinBOM) take(k, function () { return true; }); // FG only: any open MO of the FG
          if (left[k] > 0 && !e.syn) (e.i !== undefined ? [e.i] : e.rows || []).forEach(function (i) { // units made of part rows: shared by those rows
            var g = (got[i] = got[i] || { o: [], m: {}, un: 0 }); g.un += left[k]; if (e.i === undefined) g.rows = e.rows;
          });
        });
      });
      function nextMO(i) { // part rows whose unit is not complete yet: the MO the next unit goes to
        var x = logX[i], z = lc(str(col(log[i], 4)) + '|' + str(x.C) + '|' + str(col(log[i], 5))), list = (byZ[z] || []).slice().sort(function (a, b) { return a.K - b.K; });
        var c = list.filter(function (c) { return x.pinMO ? lc(c.A) === x.pinMO : (!x.pinBOM || bomKey(c) === x.pinBOM); }).filter(function (c) { return c.J > (c.ga || 0); })[0];
        if (c) pendO[i] = c.o;
        return c ? moLbl(c) + ' · unit not complete yet' : 'unit not complete yet';
      }
      log.forEach(function (r, i) {
        var x = logX[i], g = got[i], t = '';
        if (isOk(i) && isNum(col(r, 6))) {
          if (x.step) t = x.shot ? 'shot blasting · not on the plan' : 'weld step · not on the plan';
          else if (logIJ[i][0].indexOf(PCS_ONLY) === 0) t = 'pieces only · not on the plan';
          else if (!g && x.byCut) t = 'TX bending = cutting: production counts by the cutting paper; on the plan it counts only where it shows more than the cutting papers';
          else if (g) t = g.o.map(function (l) { return l + ' ×' + fmtInt(g.m[l]) + (x.nos.length ? ' units' : (x.conv ? ' units (' + x.conv + ' pcs each)' : '')); }).join(' · ') + (g.un > 0 ? (g.o.length ? ' · ' : '') + fmtInt(g.un) + (g.rows ? ' units' : '') + ' not placed' : '') + (x.byCut ? ' · ' + fmtInt(x.byCut) + ' counted by the cutting paper (TX bending = cutting)' : '');
          else if (x.nos.length && !x.map) t = 'not counted: no parts map';
          else if (x.nos.length || x.conv) t = nextMO(i);
          else t = 'not placed';
        }
        logIJ[i].push(t);
      });
    })();
    // Why a Log row's qty is on no MO: [qty not placed, text], or null when all of it is placed. One wording for the Check
    // column and the review list (Delayed MOs tab). Rows on finished orders stay flagged the same way (Beda 07-12 13:06).
    function notPlacedWhy(i) {
      var r = log[i], x = logX[i], g = placedRow[i], un = g ? g.un : 0; if (!(un > 0)) return null;
      var list = byZ[lc(str(col(r, 4)) + '|' + str(x.C) + '|' + str(col(r, 5)))] || [];
      if (!list.length) return [un, 'not placed: no MO of this FG has ' + str(col(r, 5)) + ' ' + lc(str(x.C))];
      var own = x.pinMO ? list.filter(function (c) { return lc(c.A) === x.pinMO; }) : (x.pinBOM ? list.filter(function (c) { return bomKey(c) === x.pinBOM; }) : list);
      var bk = x.pinBOM || (own.length ? bomKey(own[0]) : ''), mine = x.pinMO && bk ? list.filter(function (c) { return bomKey(c) === bk; }) : own;
      var closed = mine.length && mine.every(function (c) { return c.J <= 0; });
      var who = x.pinMO ? 'its MO' + (bk ? ' and the MOs of its BoM' : '') : (x.bom ? 'the MOs of ' + x.bom : 'the open MOs of this FG');
      return [un, fmtInt(un) + (g.rows ? ' units' : ' of ' + fmtInt(col(r, 6))) + ' not placed: ' + (!mine.length ? 'no MO of ' + (x.bom || 'this BoM') + ' has this part'
        : who + (closed ? ' were already finished' : ' need less'))];
    }
    // Check column (audit 05-12): a ✓ row stays counted, but says when its qty could not all go where it was meant to.
    (function () {
      function note(i, t) { if (logIJ[i][0].charAt(0) === '✓' && logIJ[i][0].indexOf(t) < 0) logIJ[i][0] = (logIJ[i][0] === '✓' ? '✓' : logIJ[i][0]) + ' · ' + t; }
      log.forEach(function (r, i) {
        var x = logX[i]; if (!isOk(i) || x.step || !isNum(col(r, 6))) return;
        var why = notPlacedWhy(i), g = placedRow[i];
        if (why) note(i, why[1]);
        if (g && g.rt) note(i, fmtInt(g.rt) + (g.rows ? (g.rt === 1 ? ' unit' : ' units') : '') + ' counted on ' + g.rtMO.join(' + ') + ': the paper wrote the wrong BoM (' + g.rtWhy + ')');
        var sp = x.pinMO ? spillA['MO:' + x.pinMO + '|' + lc(str(x.C) + '|' + str(col(r, 5)))] : 0;
        sp = Math.max((sp || 0) - (placedRow[i] ? placedRow[i].un : 0), 0); // only what really landed on another MO of its BoM
        if (sp > 0) note(i, fmtInt(sp) + ' went to another MO: this MO needed less');
      });
    })();
    calc.forEach(function (c) {
      var L = 0; (byZ[lc(c.Z)] || []).forEach(function (d) { if (d.K < c.K) L += d.J; }); c.L = L;
      // pieces done: OP at the opening, P before the report day, Q through its day shift, R through the whole day, AI to
      // date; QE / RE = Q / R with part-level work as the day's own units; PM before the report month
      c.OP = Math.max(c.Hn, N(c.AE0));
      c.P = c.Hn + c.gp; c.Q = c.Hn + c.gq; c.R = c.Hn + c.gr; c.AI = c.Hn + c.ga;
      c.QE = c.QF = c.Hn + c.gqE; c.RE = c.RF = c.Hn + c.grE; c.PM = c.Hn + (c.gm || 0); // QF / RF: by record (RULE 4), see the roll-back
      c.S = c.gqE - c.gp; c.T = c.grE - c.gqE; c.U = c.grE - c.gp; // report day = the day's own units (Beda 06-12)
      if (c.bp) { // a TX Bending row: never less than its bending papers show (D152); Cutting follows in the roll-back
        ['P', 'Q', 'R', 'AI', 'PM'].forEach(function (f) { c[f] = Math.max(c[f], c.bp[f]); });
        c.QE = Math.max(c.QE, c.bp.Q); c.RE = Math.max(c.RE, c.bp.R);
        c.QF = Math.max(c.QF, c.bp.P); c.RF = Math.max(c.RF, c.bp.P); // by record (RULE 4): the bending papers of the day are no production of the day, as the MTR of the day is not
      }
      // Paper gaps only (no plan, tile or report reads these): P0 / R0 = P / R with the MTR as it stood before tracking
      // (what the papers alone give since 03-12); ZO / ZR = no typed opening and no Log, the MTR supply alone (before
      // tracking / through the report day). g0 = by record at the opening, the day's start and its end, before any floor of
      // the roll-back (a TX Bending row: the larger of its cutting copy and its bending papers, D152, so a short cutting
      // paper is listed as recorded below a later stage).
      c.P0 = c.P; c.R0 = c.R; c.ZO = c.ZR = 0; c.g0 = [c.Hn, c.P, c.R];
    });
    calc.forEach(function (c) {
      if (c.AA === '') { c.AG = c.AH = ''; return; }
      c.AG = blank(c.V) ? '' : floor(c.AE / N(c.V)); c.AH = blank(c.V) ? '' : floor(c.AF / N(c.V));
      // TODAY Delivery per MO = MTR supplied on the report day (Beda 05-12 18:34); MTR has no shift: whole day in every shift view
      var dl = Math.max(0, c.AE - c.AF); if (dl > 0) { c.S = Math.max(c.S, dl); c.T = Math.max(c.T, dl); c.U = Math.max(c.U, dl); }
    });
    // Beda 05-12 14:17: recording lagged, so (1) supplied per MTR = delivered (TX), and (2) a later stage done means every earlier
    // stage of that part is done: the MTR and a later stage are a FLOOR under what the Log says, never added to it.
    // ONE function for every 'pieces done' field (audit 07-12 13:26; Beda 12:17: one function per metric): the opening, the
    // start of the report day, the end of its day shift, its end and to date are all rolled back the same way, so
    //   Done at the day's start + Finished on the day = Done at the day's end, and a day starts where the day before ended.
    // RULE 4 (Beda's card 07-12 13:56): the production of a day counts by RECORD only. QF / RF = the day's Log on top of
    // what was known at its start (the MTR to the day BEFORE as floor): X1 / Y1 = the sets after the day shift / at the end
    // of the day by record. A unit known complete only because the MTR of that day shows it supplied is not production of
    // the day: it is 'supplied, no painting record' (Y0 - Y1) and stays in Done. So, per MO, line and scope:
    //   Done at the day's start + Finished by record + Supplied without record = Done at the day's end.
    // Today's pieces (S, T, U) stay as recorded.
    var DONE_F = ['OP', 'P', 'Q', 'R', 'AI', 'QE', 'RE', 'QF', 'RF', 'PM', 'P0', 'R0', 'ZO', 'ZR'];
    function at3(c) { return [c.OP, c.P, c.R]; } // pieces done at the opening, the day's start, its end
    function lift3(c, was) { var now = at3(c); return [now[0] - was[0], now[1] - was[1], now[2] - was[2]]; } // what a rule added to them
    function setsOf(c) { // whole units of each 'pieces done' field
      var vu = blank(c.V) ? null : N(c.V); function st(v) { return vu === null ? '' : floor(v / vu); }
      c.H0 = st(Math.min(c.OP, c.P)); c.W = st(c.P); c.X = st(c.Q); c.Y = st(c.R); c.W0 = c.W; c.X0 = st(c.QE); c.Y0 = st(c.RE); c.X1 = st(c.QF); c.Y1 = st(c.RF); c.Wm0 = st(c.PM);
      c.Yr = st(c.R0); c.Yzo = st(c.ZO); c.Yzr = st(c.ZR);
    }
    Object.keys(rollGrp).forEach(function (k) {
      var m = {}; DONE_F.forEach(function (f) { m[f] = 0; });
      rollGrp[k].forEach(function (c) { // last stage first
        if (c.AA !== '' && isNum(c.AE)) { ['P', 'QF', 'RF'].forEach(function (f) { c[f] = Math.max(c[f], c.AF); }); ['Q', 'R', 'AI', 'QE', 'RE'].forEach(function (f) { c[f] = Math.max(c[f], c.AE); }); c.PM = Math.max(c.PM, c.AEm);
          ['P0', 'R0', 'ZO'].forEach(function (f) { c[f] = Math.max(c[f], N(c.AE0)); }); c.ZR = Math.max(c.ZR, c.AE); }
        DONE_F.forEach(function (f) { c[f] = Math.max(c[f], Math.min(m[f], c.I)); m[f] = Math.max(m[f], c[f]); });
        setsOf(c);
        c.g1 = at3(c); c.g1r = [c.OP, c.P0, c.R0]; // after the floors: with the MTR to date / with the MTR before tracking only
      });
    });
    // TX fins (Beda 07-12 13:01, card 'tank painted = its fins are welded'): Fins welding of an MO = max(recorded, Tank
    // painted), also when the Fins cell of the plan was never filled. The same roll-back idea (a later stage done means the
    // earlier one is done, 05-12 14:17) across Tank -> Fins. Nobody records fins, so the day's own sets (W0, X0, Y0) and the
    // month's start follow the tank as well, else a unit with a blank Fins cell would never count as finished on a day.
    (function () {
      var tankP = {}; calc.forEach(function (c) { if (c.o.tab === 'TX' && eq(c.F, 'Painting') && eq(c.G, 'Tank')) tankP[lc(c.A)] = c; });
      calc.forEach(function (c) {
        var t = c.o.tab === 'TX' && eq(c.F, 'Welding') && eq(c.G, 'Fins') ? tankP[lc(c.A)] : null; if (!t) return;
        var was = at3(c);
        DONE_F.forEach(function (f) { c[f] = Math.max(c[f], Math.min(t[f], c.I)); });
        setsOf(c);
        c.gF = lift3(c, was); // what the tank added to the fins (Paper gaps)
      });
    })();
    txTwins(function (b, c) { // done to date: never less bent than cut (D105, D148)
      var was = at3(b);
      DONE_F.forEach(function (f) { b[f] = Math.max(b[f], c[f]); });
      setsOf(b);
      b.gT = lift3(b, was); // what cutting added to bending after the floors (Paper gaps)
    });
    var calcByKey = {}; calc.forEach(function (c) { (calcByKey[lc(c.A)] = calcByKey[lc(c.A)] || []).push(c); });
    function txFinish(p) { return eq(p, 'Core') || eq(p, 'Fins') ? 'Welding' : (eq(p, 'Mono Frame') || eq(p, 'Drain Valve') ? '' : 'Painting'); }
    // A component counts at a stage only when its plan has that stage and the stage is not past its finishing stage
    // (Core Frame ends at Welding: nothing of it is recorded in Painting). Delivery always counts: the MTR supplies it.
    var combos = {}; calc.forEach(function (c) { if (!blank(c.B)) combos[lc(c.B + '|' + c.F + '|' + c.G)] = 1; });
    function stageOn(l, s, p) { return !!combos[lc(l + '|' + s + '|' + p)] && !(eq(l, 'TX') && eq(s, 'Painting') && txFinish(p) === 'Welding'); }
    function txDone(key, f) { // MIN over the MO's components at their finishing stage; blanks ignored; none -> 0
      var m = null; (calcByKey[lc(key)] || []).forEach(function (c) { if (eq(c.F, txFinish(c.G)) && isNum(c[f])) m = m === null ? c[f] : Math.min(m, c[f]); });
      return m === null ? 0 : m;
    }
    // MO achievement (Beda 07-12 09:28): the AVERAGE of its components' achievement, each = units finished at its last stage
    // (TX: Painting, Core Frame / Fins at Welding; LV / MB: Painting) / MO qty, capped at 100%. Was complete sets / qty.
    function compAch(o) {
      var t = 0, n = 0;
      (calcByKey[lc(o.key)] || []).forEach(function (c) {
        if (!eq(c.F, o.tab === 'TX' ? txFinish(c.G) : 'Painting') || !isNum(c.Y)) return;
        t += Math.min(1, c.Y / o.AS); n++;
      });
      return n ? t / n : Math.min(1, o.AW / o.AS);
    }
    function minifs(key, stage, f) { // MINIFS(Calc!f, A=key, F=stage); blanks ignored; none -> 0
      var m = null; (calcByKey[lc(key)] || []).forEach(function (c) { if (eq(c.F, stage) && isNum(c[f]) && stageOn(c.B, stage, c.G)) m = m === null ? c[f] : Math.min(m, c[f]); });
      return m === null ? 0 : m;
    }

    // ---------- plan done cells + TX status + totals ----------
    var planOut = {};
    ['TX', 'MB', 'LV'].forEach(function (tab) {
      var P = PLAN[tab], rows = inp.plans[tab], grid = [];
      for (var r = 3; r < P.lastData; r++) grid.push(padRow((rows[r] || []).slice(P.doneFrom, P.doneTo + 1), P.doneTo - P.doneFrom + 1));
      planOut[tab] = { grid: grid, status: [], tot: null };
    });
    naCells.forEach(function (x) { var P = PLAN[x[0].tab], g = planOut[x[0].tab].grid[x[0].r - 3], ci = x[1] - P.doneFrom; if (g && ci >= 0 && ci < g.length) g[ci] = '-'; });
    calc.forEach(function (c) {
      if (!isNum(c.pcol)) return;
      var P = PLAN[c.o.tab], g = planOut[c.o.tab].grid[c.o.r - 3], ci = c.pcol - P.doneFrom;
      if (!g || ci < 0 || ci >= g.length) return;
      if (g[ci] === '-' || g[ci] === 'OSP') return; // typed "not needed" marker wins
      var hideAlways = c.o.tab !== 'TX' && eq(c.F, 'Delivery');
      g[ci] = (c.AI === 0 && (hideAlways || blank(c.H))) ? '' : c.AI;
    });
    var txStatus = {};
    (function () {
      var P = PLAN.TX, rows = inp.plans.TX, g = planOut.TX.grid;
      for (var r = 3; r < P.lastData; r++) {
        var row = rows[r] || [], O = col(row, P.qty), st = '';
        if (!blank(O)) {
          var cells = P.statusCells.map(function (ci) { return g[r - 3][ci - P.doneFrom]; });
          var ge = 0, na = 0, pos = 0;
          cells.forEach(function (v) {
            if (isNum(v) && isNum(O) && v >= O) ge++;
            if (v === '-' || v === 'OSP') na++;
          });
          pos = g[r - 3].filter(function (v) { return isNum(v) && v > 0; }).length; // started = anything done at any stage (audit 07-12: an MO with its Core cut showed 'Not Started')
          st = ge >= cells.length - na ? 'Finished' : (pos === 0 ? 'Not Started' : 'In Progress');
        }
        planOut.TX.status.push([st]);
        txStatus[r] = st;
      }
    })();
    ['MB', 'LV'].forEach(function (tab) {
      var P = PLAN[tab], rows = inp.plans[tab]; if (P.totRow < 0) return;
      var tot = [];
      for (var ci = P.totFrom; ci <= P.totTo; ci++) {
        var s = 0;
        for (var r = 3; r < P.lastData; r++) {
          var v = ci >= P.doneFrom ? planOut[tab].grid[r - 3][ci - P.doneFrom] : col(rows[r], ci);
          if (isNum(v)) s += v;
        }
        tot.push(s);
      }
      planOut[tab].tot = tot;
    });

    // ---------- orders block (Calc AK:BR) ----------
    var fgt = inp.fgt, mof = inp.mof;
    var fgtH = fgt.map(function () { return ''; }), mofH = mof.map(function () { return ''; });
    var prior = [['MO', 'SOI', 'FG Code']]; // header row 2 is inside COUNTIFS($AO$2:AO2,...)
    orders.forEach(function (o) {
      var P = PLAN[o.tab], row = o.row;
      o.AN = col(row, P.soi);
      var an = str(o.AN), dash = an.indexOf('-'); o.AM = dash >= 0 ? an.slice(0, dash) : o.AN;
      o.AO = trimS(str(col(row, P.mo)).split('\n').join(' / '));
      o.AR = o.fg; o.AS = N(o.qtyRaw);
      if (blank(o.AR)) o.AP = '';
      else {
        var dup = prior.some(function (p) { return eq(p[0], o.AO) && eq(p[1], o.AN) && !blank(p[2]); });
        o.AP = (o.AO === '' || o.AO === '-' ? 'No MO' : o.AO) + ' | ' + (blank(o.AN) ? '-' : str(o.AN)) + (dup ? ' · ' + o.key : '');
      }
      prior.push([o.AO, o.AN, o.AR]);
      if (o.tab === 'TX') {
        o.AQ = blank(col(row, P.kva)) ? '' : str(col(row, P.kva)) + ' kVA · ' + str(col(row, P.rating));
        o.AT = col(row, P.month);
        if (blank(o.AT)) o.AU = ''; else if (isNum(o.AT)) o.AU = eomonth(o.AT); else { var mv = monthValue(o.AT); o.AU = mv === null ? '' : eomonth(mv); }
        o.AV = txStatus[o.r];
      } else {
        o.AQ = col(row, P.product);
        o.AT = blank(col(row, P.week)) ? 'Not scheduled' : col(row, P.week);
        // the plan month (Beda 07-12 11:04: 'Dec-2026' instead of a WEEK, D118): due = its month end; an old 'WEEK n' = the Lists week end
        var mvW = isNum(o.AT) ? o.AT : monthValue(o.AT), wk = null;
        if (mvW === null) { for (var i = 1; i < lists.length; i++) if (eq(col(lists[i], 13), o.AT)) { wk = col(lists[i], 15); break; } }
        o.AU = mvW !== null ? eomonth(mvW) : (wk === null ? '' : wk);
        o.AV = '';
      }
      // AMo = whole units completed in the report month through the report day, as recorded like today's AX / AY (Sheet 2).
      // A unit is done when every component is finished (Beda 05-12 17:18): painted; Core Frame at Welding (its shot blast
      // is not recorded) and Fins at Welding (their last plan stage); Mono Frame / Drain Valve left out. Later stages roll back.
      function mk(f) { return o.tab === 'TX' ? txDone(o.key, f) : minifs(o.key, 'Painting', f); }
      o.AW0 = mk('H0'); o.AWs = mk('W'); o.AW = mk('Y'); o.AMo = mk('Y0') - mk('Wm0'); o.AX = mk('X1') - mk('W0'); o.AY = mk('Y1') - mk('X1'); o.AZ = o.AX + o.AY; o.AZm = mk('Y0') - mk('Y1'); o.AZc = Math.max(0, o.AW - mk('Yr')); o.AZo = [Math.max(0, o.AW0 - mk('Yzo')), Math.max(0, o.AW0 - mk('Yzr'))]; // AW0 opening, AWs start of the report day, AW its end; AX / AY = finished by record in its day / night shift; AZm = supplied that day with no record (RULE 4). Paper gaps only: AZc = units in Done at the day's end that the papers since tracking do not show (the MTR to date made them complete); AZo = opening units the MTR supply alone does not confirm [before tracking, through the report day]
      o.BA = P.area;
      if (o.tab === 'TX') { o.BB = minifs(o.key, 'Delivery', 'AG') - minifs(o.key, 'Delivery', 'AH'); o.BC = minifs(o.key, 'Delivery', 'AG'); }
      else { o.BB = '—'; o.BC = '—'; } // no delivery stage for LV/MB (Beda 05-12 13:44)
      o.BJ = o.order;
      o.BR = (calcByKey[lc(o.key)] || []).reduce(function (s, c) { return s + c.U; }, 0);
      var parts = []; (calcByKey[lc(o.key)] || []).forEach(function (c) { if (c.U > 0) parts.push(str(c.G) + ' ' + lc(str(c.F)) + ' ' + str(c.U)); });
      o.BQ = parts.join('  ·  ');
    });
    var orderByAP = {}; orders.forEach(function (o) { if (o.AP !== '' && !(lc(o.AP) in orderByAP)) orderByAP[lc(o.AP)] = o; });
    orders.forEach(function (o) { o.AL = o.line; });
    var fgtOut = fgt.map(function (r) {
      var A = col(r, 0), B = col(r, 1), C = col(r, 2), o = blank(B) ? null : orderByAP[lc(str(B))];
      var F = blank(B) ? '' : (o ? o.AL : ''), G = blank(B) ? '' : (o ? o.AR : ''), H;
      if (blank(A) && blank(B) && blank(C)) H = '';
      else if (blank(A) || blank(B) || blank(C)) H = '⚠ Missing data';
      else if (blank(F)) H = '⚠ MO not in plan';
      else if (N(C) <= 0) H = '⚠ Qty must be > 0';
      else H = '✓';
      return [F, G, H];
    });
    var mofOut = mof.map(function (r) {
      var A = col(r, 0), B = col(r, 1), o = blank(B) ? null : orderByAP[lc(str(B))];
      var G = blank(B) ? '' : (o ? o.AL : ''), H;
      if (blank(A) && blank(B)) H = '';
      else if (blank(A) || blank(B)) H = '⚠ Missing data';
      else if (blank(G)) H = '⚠ MO not in plan';
      else if (blank(col(r, 2)) && blank(col(r, 3)) && blank(col(r, 4))) H = '⚠ Nothing to record';
      else H = '✓';
      return [G, H];
    });
    // ---------- Weekly plan (Beda 07-12 11:22, D122): delay is read from the weekly sheet IN FORCE on the report day only (the
    // newest sheet whose week starts on or before it; WEEK 49 now). An MO is delayed only by that sheet: a balance it carries
    // from an earlier week (late already; due = its last oven day in the earlier sheets), or an oven day of that sheet that
    // passed with the component not delivered (paint done = delivery day). An MO that is not in that sheet is never delayed.
    // Expected = its last oven day in that sheet. Monthly plan wins.
    var WCOMP = { CF: 'Core', TC: 'Top Cover', TN: 'Tank', CB: 'Cable Box' };
    function moKey(x) { return lc(str(x)).replace(/[\s ]/g, ''); }
    // a balance remark: '13 CF & 32 TN BLNCE FRM WEEK-47' -> { CF: 13, TN: 32 }; a number holds for the components after it;
    // no component named = all four; q = the row's quantity when the remark gives no number. Not a balance remark -> null.
    function balParse(t, q) {
      var s = str(t).toUpperCase(); if (!/BAL|BLNC|FRO?M\s*(WEEK|WK)/.test(s)) return null;
      var wk = /(?:WEEK|WK)\s*-?\s*([\d\-]+)/.exec(s);
      s = s.replace(/(WEEK|WK)\s*-?\s*[\d\-]+/g, ' ');
      var out = {}, n = null, any = false, re = /(\d+)|CF|TN|TC|CB|\bF\b/g, m;
      while ((m = re.exec(s))) { if (m[1]) n = +m[1]; else { out[m[0] === 'F' ? 'CF' : m[0]] = n !== null ? n : q; any = true; } }
      if (!any) out = { CF: q, TC: q, TN: q, CB: q };
      return { comp: out, from: wk ? 'W' + wk[1].replace(/-+$/, '') : '' };
    }
    var wkFirst = {}, wkMax = null, wkCur = null, wkCurStart = null;
    (inp.weekly || []).forEach(function (r) {
      var w = col(r, 0), d = col(r, 4); if (!isNum(w)) return;
      if (wkMax === null || w > wkMax) wkMax = w;
      if (isNum(d) && (wkFirst[w] === undefined || d < wkFirst[w])) wkFirst[w] = d;
    });
    Object.keys(wkFirst).forEach(function (k) { // a week starts on Saturday
      var w = +k, st = wkFirst[k] - (ymd(wkFirst[k])[3] + 1) % 7;
      if ((!rdNum || st <= RD) && (wkCur === null || st > wkCurStart || (st === wkCurStart && w > wkCur))) { wkCur = w; wkCurStart = st; }
    });
    var wkBy = {}, wkIn = {}, wkPrev = {};
    (inp.weekly || []).forEach(function (r) {
      var w = col(r, 0), mo = moKey(col(r, 1)), d = col(r, 4), c = str(col(r, 5)).toUpperCase(); if (!isNum(w) || mo === '' || wkCur === null) return;
      if (w !== wkCur && wkFirst[w] !== undefined && wkFirst[w] < wkCurStart) { // the earlier sheets only date a balance
        if (isNum(d) && WCOMP[c]) { [mo + '|' + c, mo].forEach(function (k) { if (wkPrev[k] === undefined || d > wkPrev[k]) wkPrev[k] = d; }); }
        return;
      }
      if (w !== wkCur) return;
      wkIn[mo] = [col(r, 1), col(r, 2), col(r, 3), col(r, 6)];
      var m = (wkBy[mo] = wkBy[mo] || { comp: {}, lastDay: null, mo: col(r, 1), soi: col(r, 2), bom: col(r, 3), lastQty: 0 });
      function wc(cc) { return (m.comp[cc] = m.comp[cc] || { due: null, bal: false, balDue: null, days: [] }); }
      if (isNum(d) && WCOMP[c]) {
        var x = wc(c);
        if (x.due === null || d > x.due) x.due = d;
        x.days.push([d, isNum(col(r, 6)) ? col(r, 6) : 0]);
        if (m.lastDay === null || d > m.lastDay) m.lastDay = d;
        if (isNum(col(r, 6))) m.lastQty += col(r, 6);
      } else if (!isNum(d)) {
        var bp = balParse(col(r, 7), isNum(col(r, 6)) ? col(r, 6) : 0);
        // a balance row that names its component in the Comp column: that component only, also with no remark
        if (WCOMP[c] && (!bp || !/CF|TN|TC|CB|\bF\b/.test(str(col(r, 7)).toUpperCase().replace(/(WEEK|WK)\s*-?\s*[\d\-]+/g, ' ')))) { wc(c).bal = true; return; }
        if (bp) Object.keys(bp.comp).forEach(function (cc) { wc(cc).bal = true; });
      }
    });
    Object.keys(wkBy).forEach(function (mo) { // a balance was due in the earlier week it comes from
      var m = wkBy[mo];
      Object.keys(m.comp).forEach(function (c) {
        var x = m.comp[c]; if (!x.bal) return;
        var pd = wkPrev[mo + '|' + c]; if (pd === undefined) pd = wkPrev[mo]; if (pd === undefined) pd = wkCurStart - 1;
        x.balDue = pd; if (x.due === null) x.due = pd; // a component with oven days in this sheet keeps its last one as Expected
      });
    });
    var wkUsed = {};
    orders.forEach(function (o) {
      o.wk = null; if (o.tab !== 'TX') return;
      var m = wkBy[moKey(o.AO)]; if (!m) return;
      wkUsed[moKey(o.AO)] = 1;
      var due = null, lateDue = null, short = false;
      Object.keys(m.comp).forEach(function (c) {
        var x = m.comp[c]; if (x.due === null) return;
        if (due === null || x.due > due) due = x.due;
        var rd = 0, dl = 0, rp = 0, pt = 0; // required / done at Delivery, at Painting (fallback when Delivery is not in the MO)
        (calcByKey[lc(o.key)] || []).forEach(function (k) {
          if (!eq(k.G, WCOMP[c])) return;
          if (eq(k.F, 'Delivery')) { rd += k.I; dl += k.R; } else if (eq(k.F, 'Painting')) { rp += k.I; pt += k.R; }
        });
        // late = something of it was due before the report day (the balance, or an oven day that passed) and what is still
        // to supply is more than the quantity of the oven days still to come in this sheet
        var req = rd || rp, ahead = 0, since = x.bal ? x.balDue : null;
        x.days.forEach(function (dq) { if (rdNum && dq[0] >= RD) ahead += dq[1]; else if (since === null || dq[0] < since) since = dq[0]; });
        if (!rdNum && since === null) since = x.due;
        if (req > 0 && since !== null && (!rdNum || since < RD) && req - Math.max(dl, pt) > ahead) { short = true; if (lateDue === null || since < lateDue) lateDue = since; }
      });
      if (lateDue !== null) due = lateDue; // late since the first component that missed its day
      o.wk = { due: due, w0: wkCur, last: wkCur, lastDay: m.lastDay, short: short };
      if (due !== null) o.AU = due;
    });
    var wkMissing = []; // MOs in the newest weekly sheet that are not in the monthly plan: listed, not counted
    var txMO = {}; orders.forEach(function (o) { if (o.tab === 'TX') txMO[moKey(o.AO)] = 1; });
    Object.keys(wkIn).forEach(function (k) { if (!txMO[k]) { var x = wkIn[k]; wkMissing.push({ mo: x[0], soi: x[1], bom: x[2], last: wkCur, lastQty: x[3] }); } });
    var moSeen = {}; // the same MO written on two plan rows (carried to the next month) is delayed once, on its first row (Beda 07-12 11:28)
    orders.forEach(function (o) {
      var bd = 0, fgtToday = false, mofToday = false;
      var mk0 = blank(o.AO) ? '' : o.tab + '|' + moKey(o.AO), dupMO = mk0 !== '' && moSeen[mk0] === 1; // set below, only when this row is Delayed
      fgt.forEach(function (r, i) {
        if (!eq(col(r, 1), o.AP) || o.AP === '') return;
        var A = col(r, 0);
        if (rdNum && isNum(A) && A <= RD && fgtOut[i][2] === '✓' && isNum(col(r, 2))) bd += col(r, 2);
        if (rdNum && isNum(A) && A === RD) fgtToday = true;
      });
      o.BD = bd; o.BE = Math.max(0, o.AS - bd);
      function latest(ci) {
        var best = null;
        mof.forEach(function (r, i) {
          var A = col(r, 0);
          if (o.AP === '' || !eq(col(r, 1), o.AP) || !(rdNum && isNum(A) && A <= RD) || blank(col(r, ci)) || mofOut[i][1] !== '✓') return;
          if (best === null || A >= best[0]) best = [A, col(r, ci)]; // same date: the later row wins
        });
        return best === null ? '' : best[1];
      }
      o.BK = o.AP === '' ? '' : latest(2); o.BL = o.AP === '' ? '' : latest(3); o.BM = o.AP === '' ? '' : latest(4);
      mof.forEach(function (r) { var A = col(r, 0); if (o.AP !== '' && eq(col(r, 1), o.AP) && rdNum && isNum(A) && A === RD) mofToday = true; });
      // Delayed only when the weekly plan says so (Beda 07-12 09:24 / 11:22): TX = the weekly sheet in force (above); an MO that is
      // not in it is never delayed; LV / MB = their plan's month (end of month).
      var late = o.tab === 'TX' ? !!(o.wk && rdNum && isNum(o.wk.due) && RD > o.wk.due && o.wk.short) : (isNum(o.AU) && rdNum && RD > o.AU && o.AW < o.AS);
      var doneAll = o.tab === 'TX' ? minifs(o.key, 'Delivery', 'Y') >= o.AS : o.AW >= o.AS; // Beda 05-12 14:17: supplied (TX) / fully made (LV, MB) = finished
      o.BF = o.AS === 0 ? '' : ((o.BE === 0 || doneAll) ? 'Completed' : ((late && !dupMO && o.AV !== 'Finished') ? 'Delayed' : 'In Progress'));
      if (o.BF === 'Delayed' && mk0 !== '') moSeen[mk0] = 1;
      o.BG = o.AS === 0 ? '' : compAch(o);
      o.BGq = o.AS === 0 ? 0 : o.BG * o.AS; // for a line's achievement (qty-weighted average of its MOs)
      o.BH = o.AS === 0 ? '' : 1 - o.BG;
      o.BI = Math.max(0, o.AS - o.AW);
      o.BO = o.AZ > 0 || o.BB > 0 || fgtToday || mofToday;
      o.BP = o.AS > 0 && (o.BO || (o.BF !== 'Completed' && o.AV !== 'Finished'));
    });
    orders.forEach(function (o) {
      if (o.BF !== 'Delayed') { o.BN = ''; return; }
      if (isNum(o.BM)) { o.BN = o.BM; return; }
      if (o.wk && isNum(o.wk.lastDay) && rdNum && o.wk.lastDay >= RD) { o.BN = o.wk.lastDay; return; } // newest weekly sheet
      var q = 0; orders.forEach(function (p) { if (eq(p.AL, o.AL) && p.BJ <= o.BJ && !eq(p.BF, 'Completed')) q += p.BI; });
      var t = target(o.AL);
      o.BN = (t === null || !isNum(t) || t === 0 || !rdNum) ? '' : workdayIntl(RD, ceil(q / t), weekend);
    });
    // ---------- Details (Beda 08-12 13:08 + card 13:39, D160) ----------
    // One block per plan row (TX, MB, LV), to date (field AI, as the plan tabs): the MO, its FG as one code, each component +
    // stage of the plan (plan, done, left), the parts of a stage recorded by Parts # (pieces per unit, needed, done, left; the
    // loose pieces given as on the Pieces tab, pcsGot) and every Log row on it: placed on it, a part row whose unit is not
    // complete yet and goes to it, or a row that names the MO and counts nowhere. The plan tabs' MO and done cells and the
    // MO cells of the report tabs link to these rows (detLink); TX Bending = Cutting: its parts are listed under Cutting.
    var DET_R0 = 4;
    function detailsTab() {
      var W = 12, out = [], at = {}, ix = {}, last = null, fK = '', fC = ''; // fK / fC: hidden columns M / N = MO key / component (the Excel Search and the MO card read them)
      function push(r, c) { out.push(padRow(r, W).concat([fK, c === undefined ? '' : c])); }
      function canC(v) { v = lc(trimS(str(v))); return v === 'core frame' ? 'core' : v; }
      function addL(o, i, q) { var k = o.key, a = (ix[k] = ix[k] || []); if (!a.some(function (x) { return x.i === i; })) a.push({ i: i, q: q }); }
      log.forEach(function (r, i) {
        if (!isNum(col(r, 6))) return;
        if (isNum(r[0]) && (last === null || r[0] > last)) last = r[0];
        var g = placedRow[i], on = g && g.ko && g.ko.length;
        if (on) g.ko.forEach(function (x) { addL(x[0], i, x[1]); });
        if (pendO[i]) addL(pendO[i], i, 'unit not complete yet');
        if (!on && !pendO[i] && logX[i].o) addL(logX[i].o, i, '');
      });
      var cs = {}; calc.forEach(function (c) { (cs[c.o.key] = cs[c.o.key] || []).push(c); });
      var got = pcsGot(1e12, 'AI'), nMO = 0;
      function cellOf(c) { var P = PLAN[c.o.tab], g = planOut[c.o.tab].grid[c.o.r - 3]; return g ? g[c.pcol - P.doneFrom] : ''; }
      [['TX', 'TRANSFORMERS'], ['MB', 'METER BOXES'], ['LV', 'LV PANELS / USS']].forEach(function (ln) {
        var os = orders.filter(function (o) { return o.tab === ln[0] && cs[o.key]; }); if (!os.length) return;
        fK = '';
        if (out.length) push(['E']);
        push(['S', ln[1] + '  ·  ' + fmtInt(os.length) + ' MOs']);
        os.forEach(function (o) {
          nMO++; at[lc(o.key)] = DET_R0 + out.length; fK = lc(o.key);
          var mon = isNum(o.AT) ? monthLabel(o.AT) : str(o.AT);
          push(['M', o.AO || ('SOI ' + str(o.AN)), blank(o.AN) ? '' : 'SOI ' + str(o.AN), fgBom(o), mon, 'Plan qty ' + fmtInt(o.AS), str(o.BF), str(o.AQ)]); // H: kVA · rating (TX) / product (D202: the MO popup)
          push(['H', 'Component', 'Stage', 'Plan', 'Done', 'Left', 'Part #', 'Part  ·  KEY = makes the unit', 'Pcs / unit', 'Needed pcs', 'Done pcs', 'Left pcs']);
          var list = cs[o.key].filter(function (c) { var v = cellOf(c); return isNum(c.pcol) && isNum(c.I) && v !== '-' && v !== 'OSP'; }), cOrd = [];
          list.forEach(function (c) { if (cOrd.indexOf(str(c.G)) < 0) cOrd.push(str(c.G)); });
          list.sort(function (a, b) { return cOrd.indexOf(str(a.G)) - cOrd.indexOf(str(b.G)) || STAGE_ORDER.indexOf(str(a.F)) - STAGE_ORDER.indexOf(str(b.F)); });
          var full = {}; cOrd.forEach(function (g) { var cg = list.filter(function (c) { return eq(c.G, g); }); full[lc(g)] = cg.length > 1 && cg.every(function (c) { return N(c.AI) >= c.I && c.I === cg[0].I; }); });
          list.forEach(function (c) {
            var k = lc(o.key + '|' + str(c.G)), one = full[lc(str(c.G))];
            if (one && k in at) { at[lc(o.key + '|' + str(c.G) + '|' + str(c.F))] = at[k]; return; } // a component done at every stage: one row
            if (!(k in at)) at[k] = DET_R0 + out.length;
            at[lc(o.key + '|' + str(c.G) + '|' + str(c.F))] = DET_R0 + out.length;
            if (one) { push(['C', str(c.G), 'All stages done', c.I, c.I, 0], canC(c.G)); return; }
            var done = N(c.AI), units = Math.min(done, c.I);
            push(['C', str(c.G), str(c.F), c.I, done, Math.max(c.I - done, 0)], canC(c.G));
            if (o.tab === 'TX' && eq(c.F, 'Bending')) return; // TX Bending = Cutting (D148): the parts are under Cutting
            var g = got[lc(c.A) + '|' + str(c.F) + '|' + str(c.G)];
            var map = g ? g.map : (o.tab === 'TX' && eq(c.F, 'Cutting') && units < c.I ? pmap[lc(str(col(o.row, PLAN.TX.bom)) + '|' + str(c.G))] : null);
            if (!map) return;
            Object.keys(map).map(Number).sort(function (a, b) { return a - b; }).forEach(function (n) {
              var p = map[n].pcs, need = c.I * p, d = pcsDone(c, map, n, units, g ? g.loose[n] : 0, 1e12);
              push(['D', '', '', '', '', '', g && g.conv ? '' : n, g && g.conv ? str(c.G) : (map[n].name || legName[lc(str(c.G) + '|' + n)] || '') + keyMark(map, n), p, need, d, need - d], canC(c.G));
            });
          });
          var ls = (ix[o.key] || []).slice().sort(function (a, b) {
            var x = log[a.i], y = log[b.i]; return (N(x[0]) - N(y[0])) || ((eq(x[1], 'Night') ? 1 : 0) - (eq(y[1], 'Night') ? 1 : 0)) || a.i - b.i;
          });
          if (ls.length) {
            push(['L', 'Date', 'Shift', 'Stage', 'Machine', 'Component', 'Parts #', 'Qty on paper', 'On this MO', 'Log row']); // no paper notes on the report (Beda 09-12 05:04)
            ls.forEach(function (x) {
              var r = log[x.i];
              push(['R', isNum(r[0]) ? fmtDMY(r[0]) : str(r[0]), str(r[1]), r.press ? 'Pressing' : str(r[2]), str(r[3]), str(r[5]), str(r[8]), col(r, 6),
                x.q === '' ? str(logIJ[x.i][2] || '') : x.q, x.i + 2], canC(r[5]));
            });
          } else push(['N', 'No Log row on this MO yet']);
        });
      });
      var top = 'To date' + (last !== null ? ' (last record ' + fmtDMY(last) + ')' : '') + '   ·   ' + fmtInt(nMO) + ' MOs on the plans   ·   tap an MO or a number on a plan or report tab to come here';
      return { rows: out, at: at, top: top };
    }
    var detOut = detailsTab();
    function detRow(o, g, f) { return detOut.at[lc(o.key + (g === undefined ? '' : '|' + str(g) + (f === undefined ? '' : '|' + str(f))))]; }
    function detF(row, v) { // a link to a Details row; a number stays a number
      var t = isNum(v) ? String(v) : '"' + str(v).replace(/"/g, '""').replace(/\n/g, '"&CHAR(10)&"') + '"';
      var tag = detOut.rows[row - 4] && detOut.rows[row - 4][0];
      return '=HYPERLINK("' + linkAt(DET_GID, row, blockEnd(detOut.rows, row, tag === 'M' ? ['M', 'S'] : ['C', 'M', 'S', 'N', 'L', 'H'])) + '",' + t + ')'; // an MO: its whole page; a component: its lines
    }
    function detLink(o, v, g, f) { var r = o && !blank(v) ? detRow(o, g, f) : null; return r && typeof v === 'string' && v.indexOf('=') !== 0 ? detF(r, v) : v; } // report tabs: text links only (rsLinkText_)
    // The plan tabs: each MO cell and each done cell links to its Details rows (Code.gs writes them as formulas)
    var planLinks = {};
    ['TX', 'MB', 'LV'].forEach(function (tab) {
      var P = PLAN[tab], g = planOut[tab].grid, L = g.map(function (r) { return r.map(function () { return ''; }); }), M = g.map(function () { return ['']; });
      calc.forEach(function (c) {
        if (c.o.tab !== tab || !isNum(c.pcol)) return;
        var ri = c.o.r - 3, ci = c.pcol - P.doneFrom, v = g[ri] ? g[ri][ci] : '', row = detRow(c.o, c.G, c.F);
        if (isNum(v) && row) L[ri][ci] = detF(row, v); // the component's row on the Details tab
      });
      orders.forEach(function (o) { if (o.tab !== tab) return; var m = col(o.row, P.mo), row = detRow(o); if (row && !blank(m) && M[o.r - 3]) M[o.r - 3][0] = detF(row, m); });
      planLinks[tab] = { grid: L, mo: M };
    });
    var ordersGrid = orders.map(function (o) {
      return [o.key, o.AL, o.AM, o.AN, o.AO, o.AP, o.AQ, o.AR, o.AS, o.AT, o.AU, o.AV, o.AW, o.AX, o.AY, o.AZ, o.BA, o.BB, o.BC, o.BD, o.BE, o.BF, o.BG, o.BH, o.BI, o.BJ, o.BK, o.BL, o.BM, o.BN, o.BO, o.BP, o.BQ, o.BR];
    });

    // ---------- aggregates used by reports ----------
    function onLine(o, ls) { return ls.some(function (l) { return eq(o.AL, l); }); }
    // MSCOPE: the Dashboard month view counts only the MOs planned in that month (Beda 07-12 11:12, D120); null = every MO
    var MSCOPE = null;
    function inScope(o) { return !MSCOPE || MSCOPE.keys[lc(o.key)] === 1; }
    function so(f, ls, pred) { var s = 0; orders.forEach(function (o) { if (onLine(o, ls) && inScope(o) && (!pred || pred(o)) && isNum(o[f])) s += o[f]; }); return s; }
    function co(ls, pred) { var n = 0; orders.forEach(function (o) { if (onLine(o, ls) && inScope(o) && pred(o)) n++; }); return n; }
    // cp / hasLS run thousands of times per report: sums are indexed once per field (calc is final by here; same "=" rules as eq)
    function ek(x) { return isNum(x) ? 'n' + x : 't' + lc(str(x)); }
    var cpIdx = {}, lsIdx = null;
    function cp(f, l, s, p) {
      var ck = f + (MSCOPE ? '|' + MSCOPE.label : ''), m = cpIdx[ck];
      if (!m) {
        m = cpIdx[ck] = {};
        calc.forEach(function (c) { if (!isNum(c[f]) || (MSCOPE && MSCOPE.keys[lc(c.A)] !== 1)) return; var k = ek(c.B) + '|' + ek(c.F); m[k] = (m[k] || 0) + c[f]; k += '|' + ek(c.G); m[k] = (m[k] || 0) + c[f]; });
      }
      return m[ek(l) + '|' + ek(s) + (p === undefined ? '' : '|' + ek(p))] || 0;
    }
    function hasLS(l, s) {
      if (!lsIdx) { lsIdx = {}; calc.forEach(function (c) { lsIdx[ek(c.B) + '|' + ek(c.F)] = 1; }); }
      return !!lsIdx[ek(l) + '|' + ek(s)];
    }
    function tgtOrBlank(l) { var t = target(l); return t === null ? '' : t; }
    // One shade per group, alternating (Beda 07-12 12:30: the rows of one project / MO read as one block): every second group
    // carries its row tags in lower case. Tag tests are case-blind in the sheet and in the file ('P' = 'p'); only the band
    // colour rule reads the case. starts(row): true = a new group, false = same group, undefined = not a list row.
    function bandRows(rows, starts) {
      var band = 0;
      rows.forEach(function (r) { var g = starts(r); if (g === undefined) return; if (g) band++; if (band % 2 === 0) r[0] = r[0].toLowerCase(); });
      return rows;
    }
    function bandPQ(r) { return r[0] === 'P' ? true : (r[0] === 'Q' ? false : undefined); } // P = a group's first row, Q = its next rows

    // ---------- Daily Report ----------
    var drTop = { F2: 0, J2: '' };
    if (rdNum) {
      log.forEach(function (r, i) { if (eq(col(r, 0), RD) && logIJ[i][0].charAt(0) === '⚠') drTop.F2++; });
      fgt.forEach(function (r, i) { if (eq(col(r, 0), RD) && fgtOut[i][2].charAt(0) === '⚠') drTop.F2++; });
      mof.forEach(function (r, i) { if (eq(col(r, 0), RD) && mofOut[i][1].charAt(0) === '⚠') drTop.F2++; });
    }
    drTop.J2 = inp.mtrError ? 'Not linked yet' : 'Linked · last MTR ' + fmtDMY(mtrMax === null ? 0 : mtrMax);
    var summary = [];
    ['TX', 'USS', 'PSS', 'MB'].forEach(function (l) {
      var ls = [l];
      var G = so('AS', ls), H = so('AW', ls), I = G === 0 ? '' : Math.min(1, so('BGq', ls) / G);
      var K = so('AX', ls), L = so('AY', ls), Nt = tgtOrBlank(l);
      summary.push([co(ls, function (o) { return o.AS > 0 && o.BF !== 'Completed'; }), co(ls, function (o) { return o.BF === 'Completed'; }),
        co(ls, function (o) { return o.BF === 'In Progress'; }), co(ls, function (o) { return o.BF === 'Delayed'; }), G, H, I, I === '' ? '' : 1 - I,
        K, L, K + L, Nt, N(Nt) === 0 ? '' : (K + L) / Nt, so('BB', ls), so('BC', ls)]);
    });
    var tot = [0, 1, 2, 3, 4, 5].map(function (i) { return summary.reduce(function (s, r) { return s + r[i]; }, 0); });
    var Ti = tot[4] === 0 ? '' : Math.min(1, tot[5] / tot[4]);
    summary.push(tot.concat([Ti, Ti === '' ? '' : 1 - Ti,
      summary.reduce(function (s, r) { return s + r[8]; }, 0), summary.reduce(function (s, r) { return s + r[9]; }, 0), summary.reduce(function (s, r) { return s + r[10]; }, 0),
      '', '', summary.reduce(function (s, r) { return s + r[13]; }, 0), summary.reduce(function (s, r) { return s + r[14]; }, 0)]));
    // the template has no formula in N10:O10

    // ---------- Daily Fabrication Report (layout of the old daily report, Beda 05-12) ----------
    // Row tag in column A drives the colours: S section, G group header, H header, T today line, C done-to-date line,
    // P first part row of an MO (MB/LV), Q other part rows, Z total, N nothing, A attendance row, E spacer.
    var SHORT = { Cutting: 'CUT', Bending: 'BEND', Welding: 'WELD', Painting: 'PAINT', Delivery: 'DLV' };
    // Shift filter in the Daily Report title bar (Beda 05-12): Day, Night or both. S = day, T = night, U = whole day (Calc).
    var shTxt = str(inp.shift), SHF = (/day/i.test(shTxt) && /night/i.test(shTxt)) ? '' : (/night/i.test(shTxt) ? 'Night' : (/day/i.test(shTxt) ? 'Day' : ''));
    var TF = SHF === 'Day' ? 'S' : (SHF === 'Night' ? 'T' : 'U'), SHI = SHF === 'Day' ? [0] : (SHF === 'Night' ? [1] : [0, 1]);
    var SHT = SHF ? '  ·  ' + SHF.toUpperCase() + ' SHIFT' : '';
    function qSh(q) { return SHI.reduce(function (a, i) { return a + (q[i] || 0); }, 0); } // pieces of the chosen shift(s)
    // Part-level pieces of the day that made no whole unit go, as '+ N pcs', on the first MO of their bucket (Beda 06-12)
    function ppMO(x) { // the MO a part-level bucket's loose pieces go on: its pinned MO, else the first MO that still needs this stage of the part (oldest first, like the allocation)
      var cand = x.key ? orders.filter(function (m) { return lc(m.key) === x.key; })
        : orders.filter(function (m) { return eq(m.AR, x.fg) && (blank(x.model) || m.tab !== 'TX' || eq(trimS(col(m.row, PLAN.TX.bom)), x.model)); });
      return cand.filter(function (m) {
        return (calcByKey[lc(m.key)] || []).some(function (c) { return eq(c.F, x.stage) && eq(c.G, x.part) && isNum(c.I) && c.R < c.I; });
      })[0] || cand[0];
    }
    var pieceTo = null;
    function piecesOn(o, s, p) {
      if (!pieceTo) {
        pieceTo = {};
        partsProgress().forEach(function (x) {
          if (!qSh(x.q) || !x.leftPcs) return;
          var m = ppMO(x);
          if (m) { var pk = lc(m.key + '|' + x.stage + '|' + x.part); pieceTo[pk] = (pieceTo[pk] || []).concat(x.left); pieceTo[lc(m.key)] = true; }
        });
      }
      return s === undefined ? pieceTo[lc(o.key)] === true : pieceTo[lc(o.key + '|' + s + '|' + p)];
    }
    function workedToday(o) { return o.BO === true || o.BR > 0 || piecesOn(o); }
    function cell(o, s, p, f) { // pieces of one MO / stage / part; '-' when the MO does not need it
      var rows = (calcByKey[lc(o.key)] || []).filter(function (c) { return eq(c.F, s) && eq(c.G, p); });
      if (!rows.length) return '-';
      var v = rows.reduce(function (a, c) { return a + c[f]; }, 0);
      return v === 0 ? '' : v;
    }
    function moHead(o) { // Required, sets done to date, achievement (Beda 05-12 11:27: only these three)
      return [o.AS, o.AW, pctTxt(o.BG)];
    }
    function fgBom(o) { return fgBomS(o.AR, o.tab === 'TX' ? col(o.row, PLAN.TX.bom) : ''); }
    function fgBomS(fg, bom) { // one code: FG-12007 + BOM 12007E17M15 -> FG-12007E17M15 (Beda 05-12; every report tab, Beda 16:23)
      fg = str(fg); bom = trimS(bom);
      if (blank(bom) || eq(bom, fg)) return fg;
      var m = fg.match(/^(.*?)(\d+)$/);
      return m && bom.indexOf(m[2]) === 0 ? m[1] + bom : fg + '  ·  ' + bom;
    }
    function pctTxt(x) { return isNum(x) ? Math.round(x * 100) + '%' : x; } // text, so the column needs no % format (attendance shares it)
    var HEAD6 = ['Required', 'Done', 'Achieved'];
    // One row per part the MO has; TODAY stages, then DONE TO DATE stages side by side (same look for TX, MB, LV; Beda 05-12 11:07).
    function partSection(title, ls, parts, stages, label) {
      var n = stages.length, out = [], sh = stages.map(function (s) { return s === 'Bending' && ls[0] === 'MB' ? 'BEND / PRESS' : SHORT[s]; });
      var g = ['G', '', '', '', '', '', '', '', 'TODAY']; for (var i = 1; i < n; i++) g.push(''); g.push('DONE TO DATE');
      out.push(['S', title]); out.push(g);
      out.push(['H', ls[0] === 'TX' ? 'SOI' : 'SO', 'MO', ls[0] === 'TX' ? 'FG / BOM' : 'BOM'].concat(HEAD6, ['Part'], sh, sh));
      var mos = orders.filter(function (o) {
        if (!onLine(o, ls) || !workedToday(o)) return false;
        return TF === 'U' || (calcByKey[lc(o.key)] || []).some(function (c) { return isNum(c[TF]) && c[TF] > 0; }) || piecesOn(o);
      });
      var th = [0, 0], tot = stages.map(function () { return 0; });
      mos.forEach(function (o) {
        var mh = moHead(o); for (var i = 0; i < 2; i++) th[i] += mh[i];
        var mine = parts.filter(function (p) { return (calcByKey[lc(o.key)] || []).some(function (c) { return eq(c.G, p); }); });
        mine.forEach(function (p, k) {
          var t = stages.map(function (s, i) {
            var v = cell(o, s, p, TF); if (isNum(v)) tot[i] += v;
            var lp = piecesOn(o, s, p);
            return lp ? pcsLink(pcsCell(v, lp), ls[0], s, p, o.key) : v;
          });
          var d = stages.map(function (s) { return cell(o, s, p, 'R'); });
          var fgb = fgBom(o);
          var lead = k === 0 ? [o.AN, detLink(o, o.AO), fgb + (ls.length > 1 ? '  ·  ' + str(o.AL) : '')].concat(mh) : ['', '', '', '', '', ''];
          out.push([k === 0 ? 'P' : 'Q'].concat(lead, [(label && label[p]) || p], t, d));
        });
      });
      bandRows(out, bandPQ);
      out.seps = [4, 7, 8, 8 + n, 8 + 2 * n];
      if (!mos.length) out.push(['N', 'No production recorded on this date']);
      else out.push(['Z', 'Total', '', mos.length + ' MOs'].concat(th, [th[0] === 0 ? '' : pctTxt(Math.min(1, th[1] / th[0])), 'Today'], tot));
      return out;
    }
    function attSection(title, area) {
      var depts = []; for (var i = 1; i < lists.length; i++) { var d = col(lists[i], 28); if (!blank(d) && eq(col(lists[i], 29), area)) depts.push(d); }
      var out = [['S', title + SHT], ['H', 'Department', 'Total', 'Present', 'Absent', 'Vacation', 'Rental', 'Overtime', 'Leadman']];
      var tot = [0, 0, 0, 0, 0, 0, 0];
      depts.forEach(function (d) {
        var v = [0, 0, 0, 0, 0, 0]; // present, absent, vacation, rental, overtime, leadman
        inp.att.forEach(function (r) {
          if (!rdNum || !eq(col(r, 0), RD) || !eq(col(r, 2), d) || (SHF && !eq(col(r, 1), SHF))) return;
          for (var j = 0; j < 6; j++) if (isNum(col(r, 3 + j))) v[j] += col(r, 3 + j);
        });
        var row = [v[0] + v[1] + v[2]].concat(v);
        row.forEach(function (x, j) { tot[j] += x; });
        out.push(['A', d].concat(row));
      });
      out.push(['Z', 'Total'].concat(tot));
      return out;
    }
    function mtrTab() { // own report tab (Beda 05-12 16:56): first row of a project P, other rows Q, total Z
      var sec = mtrSection(), rows = sec.slice(1).map(function (r, i) { return r[0] === 'A' ? [r[1] ? 'P' : 'Q'].concat(r.slice(1)) : r; });
      // summary cards on top (Beda 05-12 18:46): total pieces, MTRs, then pieces per product; 2 rows x 9 cards over B:J (K1 label, K2 value; Beda 07-12 13:34: one card per column, all the same width)
      var byP = {}, nameP = {}, tq = 0, ms = {};
      if (rdNum) inp.mtr.forEach(function (m) {
        if (!eq(col(m, 0), RD) || !isNum(col(m, 7))) return;
        var nm = trimS(col(m, 4)), k = lc(nm); if (!k) return;
        if (!nameP[k]) nameP[k] = nm.toLowerCase().replace(/(^|[\s&\/-])([a-z])/g, function (x, a, b) { return a + b.toUpperCase(); });
        byP[k] = (byP[k] || 0) + col(m, 7); tq += col(m, 7); ms[str(col(m, 6))] = 1;
      });
      var cards = [['Pieces supplied', tq], ['MTRs', Object.keys(ms).length]].concat(stableSort(Object.keys(byP).map(function (k) { var j = ['core frame', 'top cover', 'tank', 'cable box', 'mono box', 'arrester bracket', 'fins'].indexOf(k); return [nameP[k], byP[k], j < 0 ? 99 : j]; }), [[2, true], [1, false], [0, true]]).map(function (x) { return x.slice(0, 2); }));
      if (cards.length > 18) { var oth = cards.slice(17).reduce(function (a, c) { return a + c[1]; }, 0); cards = cards.slice(0, 17).concat([['Other', oth]]); }
      var K = [];
      [0, 9].forEach(function (o) { var c = cards.slice(o, o + 9); K.push(['K1'].concat(c.map(function (x) { return x[0]; })), ['K2'].concat(c.map(function (x) { return x[1]; })), ['E']); });
      var soiPrev; // weekly plan vs supplied: one shade per project
      var zs = rows.filter(function (r) { return r[0] === 'Z' && /projects/.test(str(r[1])); }), z = zs[zs.length - 1]; // the total of the supplied list
      rows = K.concat(bandRows(mtrPlanVsSupplied(), function (r) { if (r[0] !== 'G') return undefined; var k = r[1] + '|' + r[2] + '|' + r[3], nw = k !== soiPrev; soiPrev = k; return nw; }), bandRows(rows, bandPQ), SHOW_REVIEW ? mtrReview() : []);
      return { top: z ? z.slice(1, 5).join('   ·   ') + ' pieces supplied' : 'MTR sheet not linked yet', rows: rows };
    }
    // Weekly plan vs supplied (Beda 06-12 13:36, rebuilt 07-12 11:23, D123): the weekly sheet in force on the report day (W49),
    // from its Saturday to the report day, per project + component: due by the day = the balance it carries from earlier
    // weeks + its oven days up to the report day (oven day = the day the component is supplied), against the MTR lines of
    // the same days. Only plan components count (MTR products mapped in Lists Z:AA); accessories stay in the supplied list
    // below. A line on several projects ('S1 & S2') fills them in order. Supplied but not in the sheet = 'Not in W49'.
    function mtrPlanVsSupplied() {
      var WC = WCOMP, CN = SOI_NAME, WG = { core: 1, 'top cover': 1, tank: 1, 'cable box': 1 };
      if (!rdNum) return [];
      if (wkCur === null) return [['S', 'WEEKLY PLAN vs SUPPLIED   ·   no weekly sheet for this day'], ['E']];
      // RULE 3: one row per project + BoM + component, and a supply line counts on the row of its model (MSN)
      var plan = {}, keys = [], bySG = {}, wkBoms = {};
      function slot(r, g) {
        var soi = trimS(col(r, 2)), po = findMO(col(r, 1)), bom = po && po.bom ? po.bom : trimS(col(r, 3)); // the monthly plan's BoM wins over the weekly sheet's (source priority, Beda 05-12), as in mtrFill
        var k = lc(soi + '|' + g + '|' + bom), x = plan[k];
        if (!x) {
          x = plan[k] = { soi: soi, g: g, mo: [], bom: [bom], q: 0, later: 0, got: 0, days: [], bal: [] }; keys.push(k);
          (bySG[lc(soi + '|' + g)] = bySG[lc(soi + '|' + g)] || []).push(x);
          var wb = (wkBoms[lc(soi)] = wkBoms[lc(soi)] || []); if (wb.indexOf(lc(bom)) < 0) wb.push(lc(bom));
        }
        if (x.mo.indexOf(str(col(r, 1))) < 0) x.mo.push(str(col(r, 1)));
        return x;
      }
      function slotsOf(soi, g, msn) { // the rows a supply line of this project may fill: its model's row, else the project's rows in order
        var all = bySG[lc(soi + '|' + g)] || [], mb = msnBom(msn, soiBoms[lc(soi)] || wkBoms[lc(soi)]); // the same BoM the plan cells count the line on
        return mb.bom ? all.filter(function (x) { return lc(x.bom[0]) === mb.bom; }) : all;
      }
      (inp.weekly || []).forEach(function (r) {
        if (col(r, 0) !== wkCur || !trimS(col(r, 2))) return;
        var c = str(col(r, 5)).toUpperCase(), d = col(r, 4), q = isNum(col(r, 6)) ? col(r, 6) : 0;
        if (isNum(d) && WC[c]) {
          var x = slot(r, WC[c]);
          if (d <= RD) x.q += q; else x.later += q;
          if (x.days.indexOf(d) < 0) x.days.push(d);
        } else if (!isNum(d)) {
          var bp = balParse(col(r, 7), q); if (!bp) return;
          Object.keys(bp.comp).forEach(function (cc) { var y = slot(r, WC[cc]); y.q += bp.comp[cc]; if (bp.from && y.bal.indexOf(bp.from) < 0) y.bal.push(bp.from); });
        }
      });
      var extra = {}, ekeys = [];
      inp.mtr.forEach(function (m) {
        var md = col(m, 0); if (!isNum(md) || md < wkCurStart || md > RD || !isNum(col(m, 7))) return;
        var g = mtrMap[lc(trimS(col(m, 4)))]; if (g === undefined || blank(g) || !WG[lc(str(g))]) return; // the weekly plan has CF / TC / TN / CB only
        var left = col(m, 7), soi0 = trimS(col(m, 2));
        var xs = []; (bySG[lc(soi0 + '|' + g)] ? [soi0] : soi0.split(/\s*[&,\/]\s*/)).forEach(function (z) { xs = xs.concat(slotsOf(trimS(z), g, col(m, 3))); });
        xs.forEach(function (x) { if (left <= 0) return; var t = Math.min(left, Math.max(0, x.q - x.got)); x.got += t; left -= t; });
        if (left > 0) { // over what is due by the day, or not in the sheet: on the first project that has it, else as written
          var x0 = xs[0];
          if (x0) { x0.got += left; return; }
          var k = lc(soi0 + '|' + g); if (!extra[k]) { extra[k] = { soi: soi0, g: g, bom: trimS(col(m, 3)), q: 0 }; ekeys.push(k); } extra[k].q += left;
        }
      });
      // One row per MO (Beda 09-12 05:06, card: 'a row per MO, the products as columns'): SOI | MO | BOM | supplied / due per
      // product (Core Frame, Top Cover, Tank, Cable Box) | gap | status | days due in the week; MOs behind first (largest gap)
      var WGC = ['Core', 'Top Cover', 'Tank', 'Cable Box'], mos = {}, mkeys = [];
      keys.forEach(function (k) {
        var x = plan[k]; if (!(x.q > 0 || x.got > 0)) return;
        var mk = lc(x.soi + '|' + x.bom[0]), m = mos[mk];
        if (!m) { m = mos[mk] = { soi: x.soi, mo: [], bom: x.bom[0], c: {}, q: 0, got: 0, days: [], bal: [] }; mkeys.push(mk); }
        x.mo.forEach(function (v) { if (m.mo.indexOf(v) < 0) m.mo.push(v); });
        var c = m.c[x.g] = m.c[x.g] || { q: 0, got: 0 }; c.q += x.q; c.got += x.got; m.q += x.q; m.got += x.got;
        x.days.forEach(function (d) { if (m.days.indexOf(d) < 0) m.days.push(d); }); x.bal.forEach(function (b) { if (m.bal.indexOf(b) < 0) m.bal.push(b); });
      });
      ekeys.forEach(function (k) {
        var x = extra[k], mk = lc(x.soi + '|' + x.bom + '|x'), m = mos[mk];
        if (!m) { m = mos[mk] = { soi: x.soi, mo: [], bom: x.bom, c: {}, q: 0, got: 0, days: [], bal: [], extra: true }; mkeys.push(mk); }
        var c = m.c[x.g] = m.c[x.g] || { q: 0, got: 0 }; c.got += x.q; m.got += x.q;
      });
      var tc = {}, tp = 0, ts = 0, tg = 0, nBehind = 0, rowsG = [];
      mkeys.forEach(function (mk) {
        var m = mos[mk], short = m.extra ? false : WGC.some(function (g) { var c = m.c[g]; return c && c.got < c.q; });
        var st = m.extra ? 'Not in W' + wkCur : m.q === 0 ? 'Early' : !m.got ? 'Not supplied' : short ? 'Short' : m.got > m.q ? 'More than planned' : 'On plan';
        if (st === 'Not supplied' || st === 'Short') nBehind++;
        // gap: what the MO still misses (a product supplied over its due does not cover another one), else what is over
        var miss = WGC.reduce(function (t, g) { var c = m.c[g]; return t + (c ? Math.max(0, c.q - c.got) : 0); }, 0), gap = miss ? -miss : m.got - m.q;
        tp += m.q; ts += m.got; tg += gap;
        var cells = WGC.map(function (g) { var c = m.c[g]; if (!c) return ''; var t = tc[g] = tc[g] || { q: 0, got: 0 }; t.q += c.q; t.got += c.got; return fmtInt(c.got) + ' / ' + fmtInt(c.q); });
        var inw = (m.bal.length ? ['Balance from ' + m.bal.join(', ')] : []).concat(m.days.length ? [m.days.sort(function (p, q) { return p - q; }).map(function (d) { return DWD[ymd(d)[3]] + ' ' + pad2(ymd(d)[2]); }).join(', ')] : []).join('  ·  ');
        rowsG.push([['G', m.soi, m.mo[0] ? m.mo[0] + (m.mo.length > 1 ? '  +' + (m.mo.length - 1) : '') : '', m.bom].concat(cells, [gap, st, inw]), gap, m.soi, m.bom]);
      });
      var out = [['S', 'WEEK ' + wkCur + ' PLAN vs SUPPLIED   ·   ' + fmtDM(wkCurStart) + ' to ' + fmtDM(RD) + '   ·   ' + fmtInt(mkeys.length) + ' MOs   ·   ' + fmtInt(nBehind) + ' behind   ·   due ' + fmtInt(tp) + '   ·   supplied ' + fmtInt(ts) + '   ·   gap ' + fmtInt(tg)],
        ['H', 'SOI (project)', 'MO', 'BOM'].concat(WGC.map(function (g) { return (CN[g] || g) + '  (supplied / due)'; }), ['Gap', 'Status', 'Due in W' + wkCur])];
      stableSort(rowsG, [[1, true], [2, true], [3, true]]).forEach(function (a) { out.push(a[0]); });
      out.push(['Z', 'Total', '', ''].concat(WGC.map(function (g) { var t = tc[g]; return t ? fmtInt(t.got) + ' / ' + fmtInt(t.q) : ''; }), [tg, '', '']));
      out.push(['E']);
      return out;
    }
    // RULE 3 review block (same idea as FOR REVIEW on the Delayed MOs tab): the supply lines to the report day whose model
    // (MSN) is not a BoM of their project, newest first, and the supply over what the MOs of a model need
    var SHOW_REVIEW = false; // Beda 08-12 06:02 (D149): the FOR REVIEW tables (MTR tab, Delayed MOs tab) are not shown on the report; the Log columns keep each row's 'not placed'
    var MTR_REV_MAX = 60, MTR_NAME = { Core: 'Core Frame' }; // product names as on the MTR tab's tiles
    function mtrReview() {
      var lines = stableSort(mtrRev.map(function (x) { return [x, x.d, x.soi]; }), [[1, false], [2, true]]).map(function (a) { return a[0]; });
      var over = mtrOver.map(function (x) { var p = x.aa.split('|'); return ['R', p[0], '', MTR_NAME[p[1]] || p[1], x.q, '', x.bom ? bomName[x.bom] || x.bom : '', 'not counted', '', 'no MO in the plan needs it']; });
      if (!lines.length && !over.length) return [];
      // short texts: in the Excel file a title cannot spill over its neighbours (xlFit_), so the counts come first
      var out = [['E'], ['S', 'FOR REVIEW  ·  MODEL ON MTR'],
        ['N', lines.length + ' line' + (lines.length === 1 ? '' : 's') + '  ·  ' + over.length + ' over need   ·   MTR lines ' + fmtDM(REV_FROM) + ' to ' + fmtDM(RD) + ' whose model (MSN) is not a BoM of their project, and supply since ' + fmtDM(TRACK_START) + ' that no MO in the plan needs'],
        ['H', 'SOI (project)', 'MTR #', 'Product', 'Qty', 'Date', 'MSN on the line', 'Counted on', '', 'Why']];
      lines.slice(0, MTR_REV_MAX).forEach(function (x) {
        out.push(['R', x.soi, x.mtr, MTR_NAME[x.part] || x.part, x.q, fmtDMY(x.d), x.msn, x.bom ? bomName[x.bom] || x.bom : 'project MOs in order', '',
          x.flag === 'typo' ? 'MSN one character off' : (x.bom ? 'MSN not in plan · only BoM' : (x.msn ? 'MSN not in plan · MO order' : 'no MSN on the line · MO order'))]);
      });
      if (lines.length > MTR_REV_MAX) out.push(['N', '… ' + (lines.length - MTR_REV_MAX) + ' older lines']);
      return out.concat(over);
    }
    function mtrSection() { // MTRs supplied to Industrial Area 2 on the report date, by project (SOI), every detail of the MTR sheet (Beda 05-12)
      var out = [['S', 'SUPPLIED TO INDUSTRIAL AREA 2'],
        // MTR status: the MTR sheet's 'Ready' is shown as 'Closed' (Beda 07-12 05:45)
        ['H', 'SOI (project)', 'MTR #', 'Product', 'Qty', 'MTR status', 'MSN / design', 'MO', 'Product code', 'Supplied before']];
      var rows = [], q = 0, mtrs = {}, soiMO = {}, soiQty = {}; // MO from the TX plan when the MTR sheet leaves it blank
      orders.forEach(function (o) { if (o.tab === 'TX' && !blank(o.AN)) { soiMO[lc(trimS(o.AN))] = o.AO; soiQty[lc(trimS(o.AN))] = (soiQty[lc(trimS(o.AN))] || 0) + N(o.AS); } });
      // Beda 05-12 20:52: say when the same project + product was already supplied on an earlier day (date x qty, newest first);
      // 'in full' when those earlier lines already reach the project's planned qty
      var before = {};
      if (rdNum) inp.mtr.forEach(function (m) {
        if (!isNum(col(m, 0)) || col(m, 0) >= RD || !isNum(col(m, 7))) return;
        var k = lc(trimS(col(m, 2)) + '|' + trimS(col(m, 4))), b = (before[k] = before[k] || { t: 0, d: {} });
        b.t += col(m, 7); b.d[col(m, 0)] = (b.d[col(m, 0)] || 0) + col(m, 7);
      });
      function beforeTxt(soi, prod) {
        var b = before[lc(soi + '|' + prod)]; if (!b) return '';
        var ds = Object.keys(b.d).map(Number).sort(function (a, c) { return c - a; }), qn = soiQty[lc(soi)];
        var t = ds.slice(0, 3).map(function (d) { return fmtDM(d) + ' ×' + fmtInt(b.d[d]); }).join(', ') + (ds.length > 3 ? ' …' : '');
        return (qn && mtrMap[lc(prod)] && b.t >= qn ? 'In full before: ' : '') + t; // only products that are one per unit (plan components)
      }
      if (rdNum) inp.mtr.forEach(function (m) {
        if (!eq(col(m, 0), RD)) return;
        rows.push([trimS(col(m, 2)), trimS(col(m, 6)), trimS(col(m, 4)), col(m, 7), /^ready$/i.test(trimS(col(m, 8))) ? 'Closed' : trimS(col(m, 8)), trimS(col(m, 3)), blank(col(m, 9)) ? (soiMO[lc(trimS(col(m, 2)))] || '') : trimS(col(m, 9)), trimS(col(m, 5)), beforeTxt(trimS(col(m, 2)), trimS(col(m, 4)))]);
        if (isNum(col(m, 7))) q += col(m, 7); mtrs[str(col(m, 6))] = 1;
      });
      rows = stableSort(rows, [[0, true], [1, true]]);
      var prev = null;
      rows.forEach(function (r) { out.push(['A', r[0] === prev ? '' : r[0]].concat(r.slice(1))); prev = r[0]; });
      if (inp.mtrError) out.push(['N', 'MTR sheet not linked yet']);
      else { // no note lines (Beda 05-12 16:08): an empty day just shows a zero total
        var soi = {}; rows.forEach(function (r) { soi[lc(r[0])] = 1; });
        out.push(['Z', 'Total  ·  ' + Object.keys(soi).length + ' projects', Object.keys(mtrs).length + ' MTRs', rows.length + ' lines', q]);
      }
      return out;
    }
    function deptSection() { // TX: what each department finished on the report day, whole components, vs the daily target per item
      var items = ['Core', 'Top Cover', 'Tank', 'Cable Box', 'Mono Box', 'Arrester Bracket', 'Fins'], tg = tgtOrBlank('TX');
      var out = [['S', 'TRANSFORMERS  ·  DEPARTMENTS' + SHT],
        ['H', 'Department'].concat(items.map(function (p) { return p === 'Core' ? 'Core Frame' : p; }), ['Target / day', 'Achieved'])];
      var mtrDay = {}; // Delivery = what the MTR sheet shows supplied to Area 2 on the report date (Beda 05-12)
      if (rdNum) inp.mtr.forEach(function (m) { var pt = mtrMap[lc(trimS(col(m, 4)))]; if (eq(col(m, 0), RD) && !blank(pt) && pt !== undefined && isNum(col(m, 7))) mtrDay[lc(pt)] = (mtrDay[lc(pt)] || 0) + col(m, 7); });
      var shotQ = {}; // shot blasting: whole components (pieces when Parts # given) on the report day; no plan column
      log.forEach(function (r, i) {
        if (!logX[i].shot || !isOk(i) || !rdNum || col(r, 0) !== RD || !isNum(col(r, 6)) || !eq(logIJ[i][1], 'TX') || (SHF && !eq(col(r, 1), SHF))) return;
        var k = lc(str(col(r, 5))) + (logX[i].nos.length ? '|p' : '|u'); shotQ[k] = (shotQ[k] || 0) + col(r, 6) * Math.max(logX[i].nos.length, 1);
      });
      STAGES.slice(0, 3).concat([SHOT], STAGES.slice(3)).forEach(function (s) {
        var done = 0, need = 0;
        var v = items.map(function (p) {
          if (s === SHOT) {
            if (!combos[lc('TX|Welding|' + p)] || p === 'Fins') return '-';
            var u = shotQ[lc(p) + '|u'] || 0, pc = shotQ[lc(p) + '|p'] || 0; done += Math.min(u, N(tg) || u); need += N(tg); lsD('Transformers', s, p, u, pc, tg);
            return srcDept(['TX'], s, p, p === 'Core' ? 'Core Frame' : p, pc ? pcsCell(u, [{ q: pc, nm: '' }]) : u, true);
          }
          if (!combos[lc('TX|' + s + '|' + p)]) return '-';
          var q = s === 'Delivery' ? (mtrDay[lc(p)] || 0) : lineShift('TX', s, p, SHF || '*'); done += Math.min(q, N(tg) || q); need += N(tg);
          if (s === 'Delivery') { lsD('Transformers', s, p, q, 0, tg); return srcDelivery(p, p === 'Core' ? 'Core Frame' : p, q); }
          var lefts = []; partsProgress().forEach(function (x) { if (x.line === 'TX' && qSh(x.q) > 0 && eq(x.stage, s) && eq(x.part, p)) lefts = lefts.concat(x.left); });
          lsD('Transformers', s, p, q, lefts.reduce(function (t, x) { return t + x.q; }, 0), tg);
          return srcDept(['TX'], s, p, p === 'Core' ? 'Core Frame' : p, pcsCell(q, lefts)); // units + pieces that made no whole unit; the cell links to its records (D202)
        });
        out.push(['K', s].concat(v, [tg, need ? pctTxt(done / need) : '']));
      });
      return out;
    }
    // Meter box / LV (USS, PSS): the same department table (Beda 07-12 07:41), stages Cutting..Painting, vs the line's daily target
    function lineDeptSection(title, ls, items, stages, tl) {
      // tag 'L': items in C..J (blank slots padded), Target in K, Achieved in L (the colours read $K)
      var tg = tgtOrBlank(tl), pad = []; for (var k = items.length; k < 8; k++) pad.push('');
      var out = [['S', title + SHT], ['H', 'Department'].concat(items, pad, ['Target / day', 'Achieved'])];
      stages.forEach(function (s) {
        var done = 0, need = 0, rs = s === 'Pressing' ? 'Bending' : s; // MB press = the Bending slot of BODY / BOTT
        var v = items.map(function (p) {
          if (tl === 'MB' && (s === 'Pressing' ? !MB_PRESS[lc(p)] : (s === 'Bending' && MB_PRESS[lc(p)]))) return '-';
          var on = ls.filter(function (l) { return combos[lc(l + '|' + rs + '|' + p)]; }); if (!on.length) return '-';
          var q = 0, lefts = [];
          on.forEach(function (l) { q += lineShift(l, rs, p, SHF || '*'); });
          partsProgress().forEach(function (x) { if (ls.some(function (l) { return eq(x.line, l); }) && qSh(x.q) > 0 && eq(x.stage, rs) && eq(x.part, p)) lefts = lefts.concat(x.left); });
          done += Math.min(q, N(tg) || q); need += N(tg);
          var cv = tl === 'MB' && MB_CUT_PCS[lc(p)]; // hinge covers / glass holders: the pieces as on the shift papers (Beda 07-12 11:04, D119); target counts boxes
          if (cv) { var pc = 0; log.forEach(function (r, i) {
            if (isOk(i) && rdNum && col(r, 0) === RD && isNum(col(r, 6)) && !logX[i].step && eq(logX[i].C, rs) && eq(col(r, 5), p) && eq(logIJ[i][1], 'MB') && (!SHF || eq(col(r, 1), SHF))) pc += col(r, 6);
          }); lsD(tl === 'MB' ? 'Meter boxes' : 'LV panels', s, p, q, pc, tg); return srcDept(ls, rs, p, p, pc ? fmtInt(pc) + ' pcs' : 0); }
          lsD(tl === 'MB' ? 'Meter boxes' : 'LV panels', s, p, q, lefts.reduce(function (t, x) { return t + x.q; }, 0), tg);
          return srcDept(ls, rs, p, p, pcsCell(q, lefts));
        });
        out.push(['L', s].concat(v, pad, [tg, need ? pctTxt(done / need) : '']));
      });
      return out;
    }
    // Two tables side by side (Beda 07-12 07:43: attendance next to its production table, not under it): the left one in
    // A..L, column M a gap (Beda 07-12 08:12: not stuck together), the right one from N. Tag = left tag + right tag ('KA');
    // one letter when both are the same or one side is empty. The Daily Report colours read LEFT($A) on A..L, RIGHT($A) on N..U.
    var SIDE_C = 13;
    function side(L, R) {
      var out = [];
      for (var k = 0; k < Math.max(L.length, R.length); k++) {
        var l = L[k] || ['E'], r = R[k] || ['E'], row = padRow(l.slice(0, SIDE_C), SIDE_C).concat(r.slice(1));
        row[0] = l[0] === r[0] ? l[0] : l[0] + r[0];
        out.push(row);
      }
      return out;
    }
    var E = [['E']];
    var TXORD = ['Fins', 'Core', 'Top Cover', 'Tank', 'Cable Box', 'Arrester Bracket', 'Mono Box']; // no Mono Frame / Drain Valve (Beda 05-12)
    function stack(secs) { // seps: column separators per section {r0 (0-based body row of its group header), n rows, cols}
      var b = [], sp = [];
      secs.forEach(function (sec) { if (sec.seps) sp.push({ r0: b.length + 1, n: sec.length - 1, cols: sec.seps }); b = b.concat(sec); });
      var w = b.reduce(function (m, r) { return Math.max(m, r.length); }, 0);
      return { body: b.map(function (r) { return padRow(r, w); }), seps: sp };
    }
    // Daily Report = the production tables; the per-MO item tables (TR, meter box, LV / USS) have their own tab 'MO Items' (Beda 07-12 07:26)
    // order (Beda 07-12 07:41): TX production + its attendance, then USS and meter box production + their attendance
    // each attendance table beside its production table (Beda 07-12 07:43). The meter-box welding steps are not here
    // (Beda 07-12 14:41): they stay recorded in the Log and show as their own groups on Machine Logs only.
    var drB = stack([side(deptSection(), attSection('ATTENDANCE  ·  TR', 'TR')), E,
      side(lineDeptSection('LV PANELS  ·  DEPARTMENTS', ['USS', 'PSS'], LVP, STAGES4, 'USS').concat(E,
        lineDeptSection('METER BOXES  ·  DEPARTMENTS', ['MB'], MBP, ['Cutting', 'Pressing'].concat(STAGES4.slice(1)), 'MB')), attSection('ATTENDANCE  ·  LV / MB', 'LV'))]);
    var moB = stack([partSection('TRANSFORMERS  (TR)' + SHT, ['TX'], TXORD, STAGES, { 'Core': 'Core Frame' }), E,
      partSection('METER BOXES  (SMB / DMB)' + SHT, ['MB'], MBP, STAGES4), E,
      partSection('LV PANELS  (USS / PSS)' + SHT, ['USS', 'PSS'], LVP, STAGES4)]);
    var body = drB.body;

    // ---------- Machine Logs (mgmt report 05-12; parts 05-12 15:01): what each machine made, by shift, down to the part # ----------
    function moOf(i) { var x = logX[i]; return x.o ? str(col(x.o.row, PLAN[x.o.tab].mo)) : ''; }
    function fgbOf(i) { var x = logX[i], E = col(log[i], 4), b = x.bom || (x.o && x.o.bom) || (x.model && !eq(x.model, E) ? x.model : ''); return fgBomS(E, b); }
    // Machine Logs keeps cutting, bending, punching / press, fin machine and the meter-box welding stations; it leaves out
    // painting, delivery and TX / LV welding, which are recorded as whole components (Beda 05-12 16:53).
    function pieceWork(r, i) {
      var st = str(col(r, 2));
      if (eq(st, 'Painting') || eq(st, 'Delivery')) return false;
      if (eq(st, 'Welding')) return eq(logIJ[i][1], 'MB') || !blank(col(r, 3));
      return true;
    }
    var mcG = {}, mcStages = ['Cutting', 'Pressing'].concat(STAGE_ORDER.slice(1)), mcMach = {}, mcTot = [0, 0];
    log.forEach(function (r, i) {
      if (!isOk(i) || !rdNum || col(r, 0) !== RD || !isNum(col(r, 6))) return;
      var st = str(col(r, 2)), m = blank(col(r, 3)) ? '(no machine)' : str(col(r, 3)), night = eq(col(r, 1), 'Night') ? 1 : 0;
      if (SHF && (night ? 'Night' : 'Day') !== SHF) return; // report shift filter (Beda 16:23: every report tab)
      if (eq(st, 'Bending') && eq(logIJ[i][1], 'MB') && MB_PRESS[lc(str(col(r, 5)))]) st = 'Pressing';
      if (!pieceWork(r, i)) return; // Machine Logs = only work done by the piece on a machine / station (Beda 05-12 16:53)
      var pl = logX[i].nos.length ? partsLabel(col(r, 5), logX[i].nos) : (logIJ[i][0].indexOf(PCS_ONLY) === 0 ? 'pieces' : 'whole');
      if (mcStages.indexOf(st) < 0) mcStages.push(st);
      var g = (mcG[st] = mcG[st] || {}), mm = (g[m] = g[m] || {}), k = [logIJ[i][1], fgbOf(i), moOf(i), str(col(r, 5)), pl].join('|');
      var x = (mm[k] = mm[k] || { line: logIJ[i][1], fg: fgbOf(i), ref: moOf(i), part: col(r, 5), pl: pl, q: [0, 0], note: [] });
      var pc = col(r, 6) * Math.max(logX[i].nos.length, 1); x.q[night] += pc; mcTot[night] += pc; mcMach[m] = 1; // pieces: 10 x parts 1-5 = 50
      var nt = str(col(r, 7)); if (logIJ[i][0] !== '✓') nt = (nt ? nt + ' · ' : '') + logIJ[i][0].slice(4);
      if (nt && x.note.indexOf(nt) < 0) x.note.push(nt);
    });
    var mc = [];
    function byName(a, b) { return a < b ? -1 : a > b ? 1 : 0; }
    mcStages.forEach(function (st) {
      var g = mcG[st]; if (!g) return;
      var ms = Object.keys(g).sort(byName), sd = [0, 0], blk = [];
      ms.forEach(function (m) {
        var ks = Object.keys(g[m]).sort(function (a, b) {
          var la = LINE_ORDER.indexOf(a.split('|')[0]), lb = LINE_ORDER.indexOf(b.split('|')[0]); return (la - lb) || byName(a, b);
        }), md = [0, 0];
        ks.forEach(function (k, j) {
          var x = g[m][k]; md[0] += x.q[0]; md[1] += x.q[1];
          blk.push([j === 0 ? 'P' : 'Q', j === 0 ? m : '', x.line, x.fg, x.ref, x.part, x.pl, x.q[0] || '', x.q[1] || '', x.q[0] + x.q[1], '']); // no paper notes on the report (Beda 09-12 05:04)
        });
        if (ks.length > 1) blk.push(['M', '', '', '', '', '', m + '  total', md[0], md[1], md[0] + md[1], '']);
        sd[0] += md[0]; sd[1] += md[1];
      });
      mc.push(['S', str(st).toUpperCase() + '   ·   ' + ms.length + ' machine' + (ms.length === 1 ? '' : 's') + '   ·   ' + (sd[0] + sd[1]) + ' pcs' + SHT]);
      mc.push(['H', 'Machine', 'Line', 'FG / BOM', 'MO', 'Component', 'Parts #  (whole = all parts)', 'Day', 'Night', 'Total', '']);
      var fgPrev; // one shade per machine + FG / BOM + MO
      mc = mc.concat(bandRows(blk, function (r) { if (r[0] !== 'P' && r[0] !== 'Q') return undefined; var k = r[3] + '|' + r[4], nw = r[0] === 'P' || k !== fgPrev; fgPrev = k; return nw; }));
      mc.push(['Z', 'Total ' + lc(str(st)), '', '', '', '', '', sd[0], sd[1], sd[0] + sd[1], '']);
      mc.push(['E']);
    });
    if (!mc.length) mc.push(['N', 'No machine output recorded on this date' + (SHF ? ' (' + lc(SHF) + ' shift)' : '')], ['E']);
    // (COMPONENTS CUT BY PARTS removed here too, as from the Daily Report: Beda 05-12 15:58 + 16:23)
    // NOT PLACED / ENTRIES WITH ISSUES left the tab (Beda 05-12 16:53: machine output only); the Log Check column shows both.
    var mcTop = Object.keys(mcMach).length + ' machines / stations worked' + (SHF !== 'Night' ? '   ·   Day ' + mcTot[0] + ' pcs' : '') + (SHF !== 'Day' ? '   ·   Night ' + mcTot[1] + ' pcs' : '');

    // ---------- Management report (Beda 06-12 11:42, management email): Sheet 1 Daily Production Report, Sheet 2 SOI / MO ----------
    // Sheet 1: one block per product (Tank, USS, Meter Box); a row per FG code + component; per stage the
    // report day's Day | Night | Total in whole units only (the day's own complete units; leftover pieces are not shown, Beda 06-12 13:42);
    // a manpower box on the right (Attendance by area) and the day's Challenges & Remarks (Remarks tab) under each block.
    // Always the whole day (both shifts side by side), so it ignores the shift picker. Width 26: A tag, B product, C code,
    // D description, E:V 6 stages x 3, W gap, X manpower label, Y Day, Z Night.
    var PR_ST6 = ['Cutting', 'Punching', 'Bending', 'Welding', SHOT, 'Painting'];
    var PR_BLOCKS = [{ id: 'T', name: 'Tank', lines: ['TX'], st: ['Cutting', 'Bending', 'Welding', SHOT, 'Painting', 'Delivery'], area: 'TR', ord: TXP },
      { id: 'U', name: 'USS', lines: ['USS', 'PSS'], st: PR_ST6, area: 'LV', ord: LVP },
      { id: 'M', name: 'Meter Box', lines: ['MB'], st: PR_ST6, area: 'LV', shared: 'U', ord: MBP }]; // Feeder Pillar dropped (Beda 06-12 13:33: not made now)
    var PR_HEAD = { 'Shot Blasting': 'Shot Blast' };
    // Meter-box part codes, from the MB shift paper's part list (Beda 07-12 05:15, D102); the Form MB legend names the part of each component
    var MB_PCODE = { 'body': '401-01-MB-00009', 'm. d.': '402-07-MB-00011', 'in. d. t': '402-07-MB-00073', 'in. d. b': '402-07-MB-00074',
      'bott': '402-07-MB-00076', 'hng cov': '402-07-MB-00013', 'glass': '402-07-MB-00143', 'aluminum': '402-07-MB-00075' };
    function prPunch(m) { return /^(punch|blank|b4-0[5-8])/i.test(trimS(m)); } // punch / blanking machines (Lists C)
    function prBlockOf(line, mach) {
      for (var k = 0; k < PR_BLOCKS.length; k++) if (PR_BLOCKS[k].lines.some(function (l) { return eq(l, trimS(line)); })) return PR_BLOCKS[k];
      return /bodor|b4-09|b4-10|fin machine|b5-24|b5-26/i.test(str(mach)) ? PR_BLOCKS[0] : PR_BLOCKS[2]; // no FG: by machine area
    }
    function prodReport() {
      var rows = {}, order = [];
      function cellOf(blk, code, desc, st) {
        if (st === 'Punching' && blk.st.indexOf(st) < 0) st = 'Cutting'; // a TX part on a punch: the Tank block has no Punching column
        var k = blk.id + '|' + lc(code) + '|' + lc(desc);
        if (!rows[k]) { rows[k] = { blk: blk, code: code, desc: desc, v: {} }; order.push(k); }
        return (rows[k].v[st] = rows[k].v[st] || { u: [0, 0, 0], p: [0, 0, 0] });
      }
      function isDlv(i) { return eq(logX[i].C, 'Delivery'); } // TX delivery comes from the MTR sheet only (as everywhere else)
      function stOf(i) { var x = logX[i]; if (x.shot) return SHOT; return eq(x.C, 'Cutting') && prPunch(col(log[i], 3)) ? 'Punching' : str(x.C); }
      if (rdNum) {
        // whole-component rows: units as recorded
        eff.forEach(function (e) {
          if (e.i === undefined || e.A !== RD || isDlv(e.i)) return;
          var i = e.i, c = cellOf(prBlockOf(e.line, col(log[i], 3)), fgbOf(i), str(e.part), e.syn ? 'Bending' : stOf(i)), sh = eq(e.B, 'Night') ? 1 : 0;
          c.u[sh] += e.q; c.u[2] += e.q;
        });
        // part-level rows: the day's own whole units per shift and for the whole day + the pieces left over
        pBucketList.forEach(function (bk) {
          var b = pBuckets[bk], byS = {};
          b.rows.forEach(function (i) { if (col(log[i], 0) === RD && isNum(col(log[i], 6)) && !isDlv(i)) (byS[stOf(i)] = byS[stOf(i)] || []).push(i); });
          if (b.mirror) { // TX Bending = the copy of its Cutting bucket (D148): one Bending column for the whole bucket
            var tw = b.rows.filter(function (i) { return col(log[i], 0) === RD && isNum(col(log[i], 6)); });
            byS = tw.length ? { Bending: tw } : {};
          }
          // units finished today (D106) go on the stage column that did most of the bucket's pieces today (punch or laser)
          var sts = Object.keys(byS); if (!sts.length) return;
          var qOf = function (st) { return byS[st].reduce(function (t, i) { return t + col(log[i], 6); }, 0); };
          var st = sts.reduce(function (m, x) { return qOf(x) > qOf(m) ? x : m; }, sts[0]), i0 = byS[st][0];
          var c = cellOf(prBlockOf(b.line, col(log[i0], 3)), fgBomS(b.fg, b.model), str(b.F), st);
          [doneIn(b, 'Day'), doneIn(b, 'Night'), doneIn(b, '')].forEach(function (u, sh) { c.u[sh] += u; });
        });
        // pieces only (not a plan part / no FG) and shot blasting: as recorded, pieces when Parts # are given
        log.forEach(function (r, i) {
          var x = logX[i]; if (!isOk(i) || col(r, 0) !== RD || !isNum(col(r, 6)) || isDlv(i)) return;
          var pcsOnly = logIJ[i][0].indexOf(PCS_ONLY) === 0; if (!pcsOnly && !x.shot) return;
          var c = cellOf(prBlockOf(logIJ[i][1], col(r, 3)), blank(col(r, 4)) ? '(standard part)' : fgbOf(i), str(col(r, 5)), stOf(i)), sh = eq(col(r, 1), 'Night') ? 1 : 0;
          if (pcsOnly || x.nos.length) { var q = col(r, 6) * Math.max(x.nos.length, 1); c.p[sh] += q; c.p[2] += q; }
          else { c.u[sh] += col(r, 6); c.u[2] += col(r, 6); }
        });
        // TX delivery = MTR lines supplied on the report day (no shift in the MTR sheet: whole day only)
        var soiO = {}, moO = {};
        orders.forEach(function (o) { if (o.tab !== 'TX') return; if (!blank(o.AN) && !soiO[lc(trimS(o.AN))]) soiO[lc(trimS(o.AN))] = o; if (o.AO) moO[normMO(o.AO)] = o; });
        inp.mtr.forEach(function (m) {
          if (!eq(col(m, 0), RD) || !isNum(col(m, 7))) return;
          var o = (!blank(col(m, 9)) && moO[normMO(col(m, 9))]) || soiO[lc(trimS(col(m, 2)))], pt = mtrMap[lc(trimS(col(m, 4)))];
          var c = cellOf(PR_BLOCKS[0], o ? fgBom(o) : 'SOI ' + trimS(col(m, 2)), !blank(pt) && pt !== undefined ? str(pt) : trimS(col(m, 4)), 'Delivery');
          c.u[2] += col(m, 7); c.d = true;
        });
      }
      // manpower per area (Attendance): totals for Day and Night
      function man(area) {
        var v = [[0, 0], [0, 0], [0, 0], [0, 0], [0, 0], [0, 0], [0, 0]], dep = {};
        for (var i = 1; i < lists.length; i++) { var d = col(lists[i], 28); if (!blank(d)) dep[lc(d)] = str(col(lists[i], 29)); }
        if (rdNum) inp.att.forEach(function (r) {
          if (!eq(col(r, 0), RD) || !eq(dep[lc(str(col(r, 2)))], area)) return;
          var sh = eq(col(r, 1), 'Night') ? 1 : 0, P = N(col(r, 3)), A = N(col(r, 4)), V = N(col(r, 5)), dn = lc(str(col(r, 2)));
          v[0][sh] += P + A + V; v[1][sh] += A + V; v[2][sh] += P; v[3][sh] += N(col(r, 7));
          v[5][sh] += N(col(r, 6)); // rental: every department
          if (/material handler/.test(dn)) v[4][sh] += P;
          if (/forklift/.test(dn)) v[6][sh] += P;
        });
        return v;
      }
      var MAN = ['Total Man Power', 'Total Absent', 'Total Present', 'Total Overtime', 'Material Handlers', 'Rental', 'Forklift'];
      var rem = {}; // Challenges & Remarks of the day per product: Remarks tab A Date, B Shift, C Product, D text
      (inp.rem || []).forEach(function (r) {
        if (!rdNum || !eq(col(r, 0), RD) || blank(col(r, 3))) return;
        var p = lc(trimS(col(r, 2))); if (p === 'fp' || p === 'feeder pillar') return; // not made now (Beda 06-12 13:33)
        var b = PR_BLOCKS.filter(function (x) { return lc(x.name) === p || (p === 'tx' && x.id === 'T') || (p === 'mb' && x.id === 'M'); })[0];
        var t = (blank(col(r, 1)) ? '' : str(col(r, 1)) + ':  ') + str(col(r, 3));
        (b ? [b] : PR_BLOCKS).forEach(function (x) { (rem[x.id] = rem[x.id] || []).push(t); }); // no / unknown product: under every block
      });
      // Beda 06-12 13:42: whole units only; pieces that made no complete unit are not written here (Machine Logs keeps them)
      function val(c, sh) { if (!c) return ''; var u = c.u[sh]; if (c.d && sh < 2) return ''; return u || ''; }
      function hasUnits(r) { return Object.keys(r.v).some(function (s) { var c = r.v[s]; return c && (c.u[0] || c.u[1] || c.u[2]); }); }
      var out = [];
      PR_BLOCKS.forEach(function (blk) {
        var T = blk.id, mine = order.filter(function (k) { return rows[k].blk === blk; }).map(function (k) { return rows[k]; }).filter(hasUnits);
        mine.sort(function (a, b) {
          if (a.code !== b.code) return byName(a.code, b.code);
          var ord = blk.ord.map(lc), ia = ord.indexOf(lc(a.desc)), ib = ord.indexOf(lc(b.desc)); ia = ia < 0 ? 99 : ia; ib = ib < 0 ? 99 : ib;
          return (ia - ib) || byName(a.desc, b.desc);
        });
        var mv = blk.area && !blk.shared ? man(blk.area) : null; // meter box: Area 3 shown once, on USS (Beda 07-12 05:09: keep it there)
        var boxT = blk.shared ? 'MANPOWER  ·  with ' + PR_BLOCKS.filter(function (x) { return x.id === blk.shared; })[0].name + ' (one Area 3 crew)' : (mv ? 'MANPOWER  ·  ' + (blk.area === 'TR' ? 'AREA 2 (TX)' : 'AREA 3 (USS + METER BOX)') : 'MANPOWER');
        var g = [T + 'G', 'Product', '', ''], h = [T + 'H', '', 'CODE', 'Description'];
        blk.st.forEach(function (s) { g.push(PR_HEAD[s] || s, '', ''); h.push('Day', 'Night', 'Total'); }); // title in the group's first cell: merged over Day | Night | Total (Beda 07-12 05:34)
        out.push(g.concat(['', boxT, mv ? 'Day' : '', mv ? 'Night' : '']));
        var band = 0, lastCode = null, data = []; // Beda 06-12 13:41: one shade per FG / BOM code, alternating ('d' = shaded; tag tests stay case-blind)
        mine.forEach(function (r) {
          if (lc(r.code) !== lastCode) {
            band++; lastCode = lc(r.code);
            if (T === 'M') data.push([T + 'B', '', r.code]); // meter box: the FG / BOM code once, as a header over its parts (Beda 07-12 05:15)
          }
          var code = T === 'M' ? MB_PCODE[lc(trimS(r.desc))] || '—' : r.code; // '—': a meter-box part with no code on the paper yet
          var d = [T + (band % 2 ? 'D' : 'd'), '', code, blk.id === 'T' && r.desc === 'Core' ? 'Core Frame' : r.desc];
          blk.st.forEach(function (s) { var c = r.v[s]; d.push(val(c, 0), val(c, 1), val(c, 2)); });
          data.push(d);
        });
        if (!data.length) data.push([T + 'D', '', '', 'No production recorded on this date']);
        while (data.length < MAN.length - 1) data.push([T + 'D']);
        data[Math.floor((data.length - 1) / 2)][1] = blk.name;
        var all = [h].concat(data);
        all.forEach(function (r, i) {
          r = padRow(r, 22);
          if (i < MAN.length) r = r.concat(['', MAN[i], mv ? mv[i][0] : '', mv ? mv[i][1] : '']);
          out.push(padRow(r, 26));
        });
        out.push([T + 'R', '', 'Challenges & Remarks']);
        (rem[T] && rem[T].length ? rem[T] : ['—']).forEach(function (t) { out.push([T + 'X', '', t]); });
        out.push(['E']);
      });
      return out.map(function (r) { return padRow(r, 26); });
    }
    // Sheet 2: SOI / MO planned, completed, remaining (whole units). Items of each MO (Beda 06-12 13:33, simpler look 13:41): one column per component right of the MO's numbers
    // (TX Core Frame .. Fins; MB BODY .. Aluminum; USS ENCLOSURE, SKID BASE). A cell says where that component stands:
    // 'Done' when every stage is complete, '—' when nothing is recorded, else the first stage still open with its whole
    // units to date / planned ('Welding 12/30') and '+n' when that stage moved on the report day. Units as recorded,
    // to date rolled back from later stages (Calc); TX supply = MTR (Delivery). Colours: conditional rules on the word.
    var SOI_ST = { Cutting: 'Cutting', Bending: 'Bending', Welding: 'Welding', Painting: 'Painting', Delivery: 'Supply' };
    var SOI_COMP = { T: TXP.slice(0, 7), U: LVP, M: MBP }, SOI_NAME = { Core: 'Core Frame', 'Arrester Bracket': 'Arrester' }, SOI_W = 22;
    function un(c, f) { // whole units of a Calc row; a component with no pieces-per-unit (Core, Mono Box, Fins) counts its pieces as units
      if (isNum(c[f])) return c[f];
      return f === 'Y' ? c.R : (f === 'Y0' ? c.RE : (f === 'Y1' ? c.RF : c.P));
    }
    function soiStages(o, comp) { // the component's plan stages in order; Core Frame + Fins end at welding (txFinish); LV / MB have no delivery
      var last = o.tab === 'TX' ? (eq(comp, 'Core') || eq(comp, 'Fins') ? 2 : 4) : 3;
      return (calcByKey[lc(o.key)] || []).filter(function (c) { var k = STAGES.indexOf(str(c.F)); return eq(c.G, comp) && k >= 0 && k <= last; })
        .sort(function (a, b) { return STAGES.indexOf(str(a.F)) - STAGES.indexOf(str(b.F)); });
    }
    function soiToday(c) { return c.AA !== '' && isNum(c.AE) ? (isNum(c.AG) ? c.AG - c.AH : c.AE - c.AF) : un(c, 'Y1') - un(c, 'W0'); } // supply today = MTR; the other stages by record (RULE 4)
    function soiCell(o, comp) { // plan view: where the component stands
      var st = soiStages(o, comp); if (!st.length) return '';
      var open = st.filter(function (c) { return un(c, 'Y') < o.AS; })[0];
      if (!open) return 'Done';
      if (!st.some(function (c) { return un(c, 'Y') > 0; })) return '—';
      var t = soiToday(open);
      return SOI_ST[str(open.F)] + ' ' + fmtInt(un(open, 'Y')) + '/' + fmtInt(o.AS) + (t > 0 ? '  +' + fmtInt(t) : '');
    }
    var SOI_DAY = { Cutting: 'Cut', Bending: 'Bent', Welding: 'Welded', Painting: 'Painted', Delivery: 'Supplied' };
    function soiDayCell(o, comp) { // day view: whole units of the component made at each stage on the report day
      return soiStages(o, comp).map(function (c) { var t = soiToday(c); return t > 0 ? SOI_DAY[str(c.F)] + ' ' + fmtInt(t) : ''; }).filter(String).join('  ·  ');
    }
    // Two views (Beda 06-12 14:02): 'all' = the plan as it stands on the report day, every open MO (+ the ones done this month),
    // items = where each stands; 'day' = only the MOs worked on the report day, what each item made that day per stage.
    // The SOI tab's day picker offers 'All days' (plan view) above the recorded days. Status at col K, items from col L.
    function soiReport(mode) {
      var out = [], day = mode === 'day';
      PR_BLOCKS.forEach(function (blk) {
        var comps = SOI_COMP[blk.id] || [];
        var list = orders.filter(function (o) { return blk.lines.some(function (l) { return eq(l, trimS(o.AL)); }) && o.AS > 0; });
        list = list.filter(day ? function (o) { return o.AZ > 0 || comps.some(function (c) { return soiDayCell(o, c) !== ''; }); }
          : function (o) { return o.BI > 0 || o.AMo > 0 || o.AZ > 0; });
        list.sort(function (a, b) { return byName(lc(str(a.AN)), lc(str(b.AN))) || (a.BJ - b.BJ); });
        out.push(['S', blk.name.toUpperCase() + '   ·   ' + list.length + ' MO' + (list.length === 1 ? '' : 's') + (list.length ? (day ? ' worked on this day' : '') : (day ? '   ·   nothing made this day' : '   ·   no open orders'))]);
        if (!list.length) { out.push(['E']); return; }
        var head = day ? ['SOI', 'MO', 'FG / BOM', 'Planned qty', 'Completed Day', 'Completed Night', 'Completed (day total)', 'Completed to date', 'Remaining balance', 'Status']
          : ['SOI', 'MO', 'FG / BOM', 'Plan', 'Planned qty', 'Completed this month', 'Completed to date', 'Remaining balance', 'Achievement', 'Status'];
        out.push(['H'].concat(head, comps.map(function (c) { return SOI_NAME[c] || c; })));
        var t = [0, 0, 0, 0, 0, 0];
        list.forEach(function (o) {
          var tag = o.BF === 'Delayed' ? 'D' : (o.BF === 'Completed' ? 'K' : 'R'), v = day ? [o.AS, o.AX, o.AY, o.AZ, o.AW, o.BI] : [o.AS, o.AMo, o.AW, o.BI];
          v.forEach(function (x, i) { t[i] += N(x); });
          var mid = day ? [o.AS, o.AX || '', o.AY || '', o.AZ || '', o.AW, o.BI] : [str(o.AT), o.AS, o.AMo || '', o.AW, o.BI, pctTxt(o.BG)];
          out.push([tag, o.AN, o.AO, fgBom(o)].concat(mid, [o.BF], comps.map(function (c) { return day ? soiDayCell(o, c) : soiCell(o, c); })));
        });
        out.push(day ? ['Z', 'Total ' + blk.name, '', ''].concat(t, [''])
          : ['Z', 'Total ' + blk.name, '', '', '', t[0], t[1], t[2], t[3], t[0] ? pctTxt(Math.min(1, t[2] / t[0])) : '', '']);
        out.push(['E']);
      });
      return out.map(function (r) { return padRow(r, SOI_W); });
    }
    var prRows = prodReport(), soiRows = soiReport('day'), soiAll = soiReport('all');
    // Delayed MOs (Beda 06-12 13:36): the dashboard's delayed list as its own report sheet, every delayed MO, with the expected
    // delivery (typed in MO Follow-up, else computed), the delay reason (fixed list) and the action to recover. Reason and
    // action are typed on this tab (Code.gs saves them to MO Follow-up); col Q = the MO key for that.
    function delayedTab() {
      var del = stableSort(orders.filter(function (o) { return o.BF === 'Delayed' && PR_BLOCKS.some(function (b) { return b.lines.some(function (l) { return eq(l, trimS(o.AL)); }); }); }).map(function (o) { return [o, isNum(o.AU) ? o.AU : 9e9, -N(o.BI)]; }), [[1, true], [2, true]]).map(function (x) { return x[0]; });
      var out = [['H', 'MO', 'SOI', 'Line', 'Planned', 'Done', 'Left', 'Due', 'Days late', 'Achieved', 'Product  ·  FG / BOM', 'Why late', 'Still open', 'Expected delivery', 'Delay reason', 'Action to recover', '']];
      del.forEach(function (o) {
        var w = openOf(o);
        out.push(['D', detLink(o, o.AO), o.AN, o.AL, o.AS, o.AW, o.BI, isNum(o.AU) ? fmtDMY(o.AU) : '', isNum(o.AU) && rdNum ? RD - o.AU : '', pctTxt(o.BG), str(o.AQ) + '  ·  ' + fgBom(o),
          w[0], w[1], isNum(o.BN) ? fmtDMY(o.BN) : '', str(o.BK), str(o.BL), o.AP]);
      });
      if (!del.length) out.push(['N', 'No delayed MOs']);
      // For review (Beda 07-12 13:01 + 13:06): Log qty that is counted on no MO, up to the report day. It stays in the Log and
      // in the department output of its day; here it waits for a correction of the row or of the plan.
      var rev = [];
      log.forEach(function (r, i) {
        if (!isOk(i) || logX[i].step || !isNum(col(r, 6)) || !isNum(col(r, 0)) || (rdNum && col(r, 0) > RD)) return;
        var w = notPlacedWhy(i), sh = placedRow[i] && placedRow[i].rows; if (!w || (sh && sh[0] !== i)) return; // units of part rows: one line
        rev.push(['V', fmtDMY(col(r, 0)), str(col(r, 1)), '', sh ? '' : col(r, 6), sh ? '' : col(r, 6) - w[0], sh ? fmtInt(w[0]) + (w[0] === 1 ? ' unit' : ' units') : w[0], str(logX[i].C), '', '',
          [str(col(r, 4)), logX[i].bom, str(col(r, 5))].filter(String).join('  ·  '),
          (sh ? (sh.length > 1 ? 'Log rows ' : 'Log row ') + sh.map(function (j) { return j + 2; }).join(', ') : 'Log row ' + (i + 2)) + (blank(col(r, 3)) ? '' : '  ·  ' + str(col(r, 3))) + (blank(col(r, 9)) ? '' : '  ·  MO ' + str(col(r, 9))),
          w[1].replace(/^.* not placed: /, '') + (sh ? '  ·  units made from part rows' : '')]); // the long text sits in the wide column (M)
      });
      if (SHOW_REVIEW && rev.length) {
        out.push(['E'], ['T', 'FOR REVIEW  ·  ' + rev.length + ' Log entries with qty counted on no MO  ·  the qty is over what the MOs of its BoM need, or those MOs were already finished  ·  it still counts in the department output of its day'],
          ['H', 'Date', 'Shift', '', 'Recorded', 'Counted', 'Not counted', 'Stage', '', '', 'FG  ·  BoM  ·  Part', 'Where in the Log', 'Why', '', '', '', '']);
        rev.forEach(function (r) { out.push(r); });
      }
      return { n: del.length, rows: out.map(function (r) { return padRow(r, 17); }), top: del.length + ' delayed MOs' + (SHOW_REVIEW && rev.length ? '   ·   ' + rev.length + ' Log entries for review under the list' : '') };
    }

    // ---------- Dashboard (visual, Beda 05-12 17:06 + 17:08): cards, by-department, charts, component heatmaps ----------
    // Fixed layout (rows / columns below match vdash/build_dash.py, which draws the formats and the charts).
    // dash.blocks = [row, col, values] written as they are.
    // The numbers are gathered first (raw, plain JSON: the month view adds days up, ENG.monthDash), then laid out by buildDash.
    var LN3 = [['Transformers', ['TX']], ['LV panels', ['USS', 'PSS']], ['Meter boxes', ['MB']]];
    function noOrd(ls) { return so('AS', ls) === 0; }
    function tgtL(ls) { var t = 0, any = false; ls.forEach(function (l) { if (!noOrd([l])) { var v = tgtOrBlank(l); if (N(v)) { t += v; any = true; } } }); return any ? t : ''; }
    var mkF = SHF === 'Day' ? 'AX' : (SHF === 'Night' ? 'AY' : 'AZ');
    var raw = { v: VER, shf: SHF, rd: rdNum ? RD : null, wk: wkCur, lines: [] };
    // 1. each plan where it stands now; made on the report day
    function planLines() { return LN3.map(function (x) {
      var ls = x[1];
      return { none: noOrd(ls), req: so('AS', ls), dn: so('AW', ls), st: so('AWs', ls), op: so('AW0', ls), sup: SHF === 'Night' ? 0 : so('AZm', ls), supA: so('AZm', ls), // sup: the MTR has no shift, shown with the day shift; supA: whole day (tie-out)
        ach: so('BGq', ls), left: so('BI', ls), mk: so(mkF, ls), mkD: so('AX', ls), mkN: so('AY', ls), tg: tgtL(ls),
        nMO: co(ls, function (o) { return o.AS > 0; }), open: co(ls, function (o) { return o.AS > 0 && o.BF !== 'Completed'; }),
        del: co(ls, function (o) { return o.BF === 'Delayed'; }), done: co(ls, function (o) { return o.BF === 'Completed'; }), prog: co(ls, function (o) { return o.BF === 'In Progress'; }) };
    }); }
    raw.lines = planLines();
    // 2. the report day: what was recorded in the Log, the MTR sheet and Attendance
    var pcs = {}, pcsSh = {}, logToday = 0, logIssues = 0, wSteps = 0, mtrQ = 0, mtrN = 0, att = { TR: [0, 0], LV: [0, 0] }, deptArea = {};
    ['Cutting', 'Bending', 'Welding', 'Painting'].forEach(function (s) { pcs[s] = 0; pcsSh[s] = [0, 0]; });
    log.forEach(function (r, i) {
      if (!rdNum || !eq(col(r, 0), RD) || !isOk(i) || !isNum(col(r, 6))) return;
      var st = str(col(r, 2)), ws = isWStep(st), s = ws ? 'Welding' : st, q = col(r, 6) * Math.max(logX[i].nos.length, 1);
      if (!pcs.hasOwnProperty(s)) return;
      var tx = logIJ[i][1] === 'TX'; if (tx && s === 'Bending') return; // TX bending = cutting (D148): its pieces come from the cutting rows
      var early = ws && ws !== 'Grinding'; // earlier meter-box weld steps: not finished welds (tile and chart alike)
      (tx && s === 'Cutting' ? ['Cutting', 'Bending'] : [s]).forEach(function (s2) {
        if (!early) pcsSh[s2][eq(col(r, 1), 'Night') ? 1 : 0] += q; // both shifts, for the Day vs Night chart
        if (SHF && !eq(col(r, 1), SHF)) return;
        if (early) wSteps += q; else pcs[s2] += q;
      });
    });
    log.forEach(function (r, i) {
      if (!rdNum || !eq(col(r, 0), RD) || (SHF && !eq(col(r, 1), SHF))) return;
      if (isOk(i)) logToday++; if (logIJ[i][0].charAt(0) === '⚠') logIssues++;
    });
    inp.mtr.forEach(function (m) { if (rdNum && eq(col(m, 0), RD) && isNum(col(m, 7))) { mtrQ += col(m, 7); mtrN++; } });
    for (var li = 1; li < lists.length; li++) if (!blank(col(lists[li], 28))) deptArea[lc(str(col(lists[li], 28)))] = str(col(lists[li], 29));
    inp.att.forEach(function (r) {
      if (!rdNum || !eq(col(r, 0), RD) || (SHF && !eq(col(r, 1), SHF))) return;
      var a = att[deptArea[lc(str(col(r, 2)))]]; if (!a) return; a[0] += N(col(r, 3)); a[1] += N(col(r, 4));
    });
    raw.mach = Object.keys(mcMach); raw.logN = logToday; raw.logIss = logIssues; raw.pcs = pcs; raw.pcsSh = pcsSh; raw.wSteps = wSteps;
    raw.mtrQ = mtrQ; raw.mtrN = mtrN; raw.att = att;
    // 3. units finished in the period vs the line's own target, ALL MOs (the factory's output does not depend on the plan
    // month of the MO): complete units whose last component was finished that day (D106). The 'made per department' table
    // is off the Dashboard (Beda 07-12 12:42).
    raw.tgt = raw.lines.map(function (L) { return L.none ? '' : L.tg; });
    // done to date per stage: complete units that reached the stage / planned. Row over B:P in the tile groups
    // (3, 3, 2, 3, 3 columns): % on the group's first cell, 'units / planned' on its last.
    function planDone() { return LN3.map(function (x) {
      var ls = x[1], none = noOrd(ls), req = so('AS', ls), row = [x[0]];
      STAGES.forEach(function (s, k) {
        var off = none || (s === 'Delivery' && ls[0] !== 'TX') || !ls.some(function (l) { return hasLS(l, s); });
        var v = off ? 0 : orders.filter(function (o) { return onLine(o, ls) && inScope(o); }).reduce(function (a, o) { return a + minifs(o.key, s, 'Y'); }, 0);
        var cell = [off ? '—' : (req ? Math.min(1, v / req) : ''), off ? '' : fmtInt(v) + ' / ' + fmtInt(req)];
        row.push(cell[0]); if (DONE_W[k] === 3) row.push(''); row.push(cell[1]);
      });
      return row;
    }); }
    raw.dDone = planDone();
    // 4. component progress (rows 63-76): pieces done up to the report day / pieces required, per component x stage. The same
    // MO cells as MO Items 'DONE TO DATE' (field R), so an earlier day shows where things stood on that day (audit 07-12 15:25;
    // it read AI = to the newest Log day whatever the day picked). heatLog: the all-MOs cells, for the consistency check.
    var heatLog = [];
    function heat(items, stages) {
      return items.map(function (it) {
        return [it[0]].concat(stages.map(function (s) {
          if ((it[1] !== 'TX' && s === 'Delivery') || noOrd([it[1]])) return '—';
          var I = cp('I', it[1], s, it[2]), v = I === 0 ? '—' : Math.min(1, cp('R', it[1], s, it[2]) / I);
          if (!MSCOPE) heatLog.push([it[0], it[1], s, it[2], v]);
          return v;
        }));
      });
    }
    // Beda 05-12 20:11: each delayed MO gets a second line: why it is late (first stage still open) + what is not finished yet
    var SVERB = { Cutting: 'Cut', Bending: 'Bend', Welding: 'Weld', Painting: 'Paint', Delivery: 'Deliver' };
    function openOf(o) {
      var rows = calcByKey[lc(o.key)] || [], comp = {}, any = false;
      rows.forEach(function (c) {
        var p = str(c.G); if (eq(p, 'Mono Frame') || eq(p, 'Drain Valve') || STAGES.indexOf(str(c.F)) < 0) return;
        if (o.tab !== 'TX' && eq(c.F, 'Delivery')) return;
        if (o.tab === 'TX' && (eq(p, 'Core') || eq(p, 'Fins')) && STAGES.indexOf(str(c.F)) > 2) return; // Core Frame + Fins end at welding
        if (!isNum(c.I) || c.I <= 0) return;
        var d = isNum(c.R) ? c.R : 0; if (d > 0) any = true; // up to the report day, like the MO's Done
        if (d >= c.I) return;
        var si = STAGES.indexOf(str(c.F)); if (!comp[p] || si < comp[p].si) comp[p] = { si: si, q: c.I - d };
      });
      var parts = Object.keys(comp); if (!parts.length) return ['', ''];
      var first = Math.min.apply(null, parts.map(function (p) { return comp[p].si; }));
      var why = !any ? 'Not started' : (STAGES[first] === 'Delivery' ? 'Not delivered' : STAGES[first] + ' not finished');
      var order = o.tab === 'TX' ? TXP : (o.tab === 'MB' ? MBP : LVP);
      var txt = STAGES.map(function (st, si) {
        var ps = order.filter(function (p) { return comp[p] && comp[p].si === si; });
        return ps.length ? SVERB[st] + ': ' + ps.map(function (p) { return (o.tab === 'TX' && p === 'Core' ? 'Core Frame' : p) + ' ' + fmtInt(comp[p].q); }).join(', ') : '';
      }).filter(String).join('   |   ');
      return [why, txt];
    }
    function planFixed() { var fx = []; // blocks that show where things stand (to date): the month view has its own (its MOs)
    fx.push([63, 2, heat(TXP.filter(function (p) { return p !== 'Mono Frame' && p !== 'Drain Valve'; }).map(function (p) { return [p === 'Core' ? 'Core Frame' : p, 'TX', p]; }), STAGES)]);
    fx.push([63, 10, heat(MBP.map(function (p) { return [p, 'MB', p]; }), STAGES4).map(function (r) { return [r[0], ''].concat(r.slice(1)); })]); // name over J:K
    var lvItems = []; ['USS', 'PSS'].forEach(function (l) { if (!noOrd([l])) LVP.forEach(function (p) { lvItems.push([l + '  ·  ' + p, l, p]); }); });
    fx.push([73, 2, dashPad(heat(lvItems, STAGES4), 4, 5)]);
    // 5. delayed MOs (rows 78-90), oldest due date first
    var del = orders.filter(function (o) { return o.BF === 'Delayed' && inScope(o); });
    del = stableSort(del.map(function (o) { return [o, isNum(o.AU) ? o.AU : 9e9, -N(o.BI)]; }), [[1, true], [2, true]]).map(function (x) { return x[0]; });
    // every delayed MO is listed (Beda 07-12 11:28), DASH_DEL at most (the sheet is formatted that far); the rest: Delayed MOs tab
    fx.push([78, 2, [['DELAYED MOs  ·  ' + del.length + (del.length > DASH_DEL ? '  ·  the ' + DASH_DEL + ' oldest here, all in the Delayed MOs tab' : (del.length ? '  ·  all listed, oldest due first' : ''))]]]);
    var delRows = [];
    del.slice(0, DASH_DEL).forEach(function (o) {
      delRows.push([o.AO, o.AN, '', o.AL, o.AS, o.AW, o.BI, isNum(o.AU) ? fmtDM(o.AU) : '', isNum(o.AU) && rdNum ? RD - o.AU : '', isNum(o.BG) ? o.BG : '', str(o.AQ) + '  ·  ' + fgBom(o)]);
      var w = openOf(o); delRows.push([w[0], w[1], '', '', '', '', '', '', '', '', '']);
    });
    if (!del.length) delRows.push(['No delayed MOs', '', '', '', '', '', '', '', '', '', '']);
    fx.push([80, 2, dashPad(delRows, Math.max(20, delRows.length), 12).map(function (r) { return r.slice(0, 11); })]);
    // 7. chart data (hidden columns S:V): MOs by status, plan progress
    fx.push([31, 19, LN3.map(function (x) { return [x[0]].concat(['Completed', 'In Progress', 'Delayed'].map(function (st) { return co(x[1], function (o) { return o.BF === st; }); })); })]);
    fx.push([36, 19, LN3.map(function (x) { return [x[0], so('AW', x[1]), so('BI', x[1])]; })]);
    return fx; }
    raw.fixed = planFixed();
    // the same plan blocks for the MOs of each plan month (o.AT: 'Dec-2026' / a date), for the Dashboard month view
    raw.byMon = {};
    var monKeys = {};
    orders.forEach(function (o) { var mv = isNum(o.AT) ? o.AT : monthValue(o.AT); if (mv === null || !(o.AS > 0)) return; var lb = monthLabel(mv); (monKeys[lb] = monKeys[lb] || {})[lc(o.key)] = 1; });
    Object.keys(monKeys).forEach(function (lb) {
      MSCOPE = { label: lb, keys: monKeys[lb] };
      try { raw.byMon[lb] = { lines: planLines(), dDone: planDone(), fixed: planFixed() }; } finally { MSCOPE = null; }
    });
    var dash = buildDash(raw, null);

    // MO Status (management email 05-12): one row per MO, by line, delayed first. Columns B..Y, tag in A.
    var MSL = [['TX', 'TRANSFORMERS (TX)'], ['USS', 'LV PANELS (USS)'], ['PSS', 'LV PANELS (PSS)'], ['MB', 'METER BOXES (SMB / DMB)']];
    var SORD = { 'Delayed': 0, 'In Progress': 1, 'Completed': 2 };
    var msRows = [], msCount = { 'Delayed': 0, 'In Progress': 0, 'Completed': 0 };
    MSL.forEach(function (ln) {
      var list = orders.filter(function (o) { return eq(o.AL, ln[0]) && o.AS > 0; });
      if (!list.length) return;
      list.sort(function (a, b) {
        var d = (SORD[a.BF] === undefined ? 3 : SORD[a.BF]) - (SORD[b.BF] === undefined ? 3 : SORD[b.BF]); if (d) return d;
        var da = isNum(a.AU) ? a.AU : 9e9, db = isNum(b.AU) ? b.AU : 9e9; if (da !== db) return da - db;
        return a.BJ - b.BJ;
      });
      var st = { 'Delayed': 0, 'In Progress': 0, 'Completed': 0 };
      list.forEach(function (o) { if (o.BF in st) { st[o.BF]++; msCount[o.BF]++; } });
      msRows.push(['L', ln[1], '', '', '', list.length + ' MOs   ·   ' + st['Delayed'] + ' delayed   ·   ' + st['In Progress'] + ' in progress   ·   ' + st['Completed'] + ' completed   ·   supplied to ' + list[0].BA]);
      var t = [0, 0, 0, 0, 0, 0, 0, 0, 0];
      list.forEach(function (o) {
        var v = [o.AS, o.AW, o.AX, o.AY, o.BB, o.BC, o.BD, o.BI, o.BE];
        v.forEach(function (x, i) { t[i] += N(x); });
        var plan = str(o.AT) + (o.wk ? '  ·  W' + o.wk.w0 : ''); // plan month + first weekly sheet that planned it
        var late = o.BF === 'Delayed' && isNum(o.AU) && rdNum ? RD - o.AU : '';
        msRows.push([o.BF === 'Delayed' ? 'D' : (o.BF === 'Completed' ? 'K' : 'R'), o.AO, o.AN, o.AM, ln[0], o.AQ, fgBom(o), plan, o.AU,  // MO first: the only frozen column (phone)
          o.AS, o.AW, SHF === 'Night' ? '' : o.AX || '', SHF === 'Day' ? '' : o.AY || '', o.BA, o.BB || '', o.BC, o.BD || '', o.BI, o.BE, o.BF, late, o.BG, o.BH, o.BN, '', '']); // delay reason / recovery plan off the reports for now (Beda 05-12 16:56)
      });
      if (ln[0] !== 'TX') { t[4] = '—'; t[5] = '—'; }
      msRows.push(['Z', 'Total ' + ln[0], '', '', '', '', '', '', '', t[0], t[1], SHF === 'Night' ? '' : t[2], SHF === 'Day' ? '' : t[3], '', t[4], t[5], t[6], t[7], t[8], '', '',
        t[0] ? Math.min(1, t[1] / t[0]) : '', t[0] ? 1 - Math.min(1, t[1] / t[0]) : '', '', '', '']);
      if (ln[0] === 'TX' && wkMissing.length) {
        msRows.push(['L', 'NOT IN MONTHLY PLAN', '', '', '', 'in weekly sheet W' + wkCur + ' but not in TX Plan  ·  not counted in status or totals']);
        wkMissing.forEach(function (m) { msRows.push(['X', m.mo, m.soi, '', 'TX', m.bom, '', 'W' + m.last, '', m.lastQty || '']); });
      }
      msRows.push(['E']);
    });
    var msTop = [rdNum ? fmtDMY(RD) : '', msCount['Delayed'], msCount['In Progress'], msCount['Completed'], SHF];

    // Plan progress per MO row: Plan qty | Done | Remaining | Achievement, after the hidden Key column (TX: Beda 05-12 17:18;
    // MB + LV the same: Beda 07-12 12:46). sumTot = the TOT row of MB / LV: the totals, Achievement weighted by qty (= the
    // Dashboard tile of the line).
    ['TX', 'MB', 'LV'].forEach(function (tab) {
      var P = PLAN[tab], byR = {}, sum = (planOut[tab].sum = []), t = [0, 0, 0, 0];
      orders.forEach(function (o) { if (o.tab === tab) byR[o.r] = o; });
      for (var r = 3; r < P.lastData; r++) {
        var o = byR[r], on = o && o.AS > 0; sum.push(on ? [o.AS, o.AW, o.BI, o.BG] : ['', '', '', '']);
        if (on) { t[0] += o.AS; t[1] += o.AW; t[2] += o.BI; t[3] += o.BGq; }
      }
      planOut[tab].sumTot = [t[0], t[1], t[2], t[0] ? Math.min(1, t[3] / t[0]) : ''];
    });
    // MB / LV Plan sub-items (Beda 05-12 21:37): under the plan, one block per MO with every sub-item (part) and where it stands:
    // done per stage, left per stage, and the first stage still open. Values = the plan cells (done to date, units).
    ['MB', 'LV'].forEach(function (tab) {
      var P = PLAN[tab], out = [], parts = tab === 'MB' ? MBP : LVP, VERB = { Cutting: 'cut', Bending: 'bend', Welding: 'weld', Painting: 'paint' };
      if (P.totRow < 0) { planOut[tab].sub = { start: 0, rows: [] }; return; }
      out.push(['T', 'SUB-ITEMS PER MO']);
      orders.filter(function (o) { return o.tab === tab && o.AS > 0; }).sort(function (a, b) { return a.r - b.r; }).forEach(function (o) {
        var rows = calcByKey[lc(o.key)] || [], by = {};
        rows.forEach(function (c) { if (STAGES4.indexOf(str(c.F)) >= 0) by[lc(str(c.G)) + '|' + str(c.F)] = c; });
        out.push(['M', str(o.AO) + '   ·   ' + str(o.AN), '', str(col(o.row, P.fg)) + '   ·   Qty ' + fmtInt(o.AS) + '   ·   ' + (o.BI > 0 ? fmtInt(o.AW) + ' done  ·  ' + fmtInt(o.BI) + ' left' : 'Finished')]);
        var bp = tab === 'MB' ? 'Bend / Press' : 'Bend';
        out.push(['H', 'Sub-item', 'Required', 'Now at', 'Cut', bp, 'Weld', 'Paint', 'Left: Cut', bp, 'Weld', 'Paint']);
        parts.forEach(function (p) {
          var cs = STAGES4.map(function (st) { return by[lc(p) + '|' + st]; }); if (!cs.some(function (c) { return c && isNum(c.I) && c.I > 0; })) return;
          var req = Math.max.apply(null, cs.map(function (c) { return c && isNum(c.I) ? c.I : 0; }));
          var done = cs.map(function (c) { return c && isNum(c.AI) ? c.AI : 0; }), left = cs.map(function (c, j) { return c && isNum(c.I) ? Math.max(0, c.I - done[j]) : 0; });
          var j0 = -1; left.forEach(function (l, j) { if (j0 < 0 && l > 0) j0 = j; });
          var now = j0 < 0 ? 'Finished' : (done.every(function (d) { return d === 0; }) ? 'Not started  ·  ' + fmtInt(left[0]) + ' to cut' : STAGES4[j0] + '  ·  ' + fmtInt(left[j0]) + ' to ' + VERB[STAGES4[j0]]);
          out.push(['R', p, req, now].concat(done, left));
        });
        out.push(['E']);
      });
      planOut[tab].sub = { start: P.totRow + 3, rows: out }; // 0-based TOT row + 3 = two rows under TOT (1-based)
    });
    // MB / LV Plan Done | Remaining (cols J:K) computed from the stage cells (were static values from the old sheet; Beda 05-12 19:56)
    ['MB', 'LV'].forEach(function (tab) {
      var P = PLAN[tab], byR = {}, dk = (planOut[tab].dk = []); if (P.totRow < 0) return;
      orders.forEach(function (o) { if (o.tab === tab) byR[o.r] = o; });
      for (var r = 3; r < P.lastData; r++) { var o = byR[r]; dk.push(o && o.AS > 0 ? [o.AW, o.BI] : ['', '']); }
      var t = planOut[tab].tot; if (t && t.length > 2) { t[1] = 0; t[2] = 0; dk.forEach(function (d) { if (isNum(d[0])) t[1] += d[0]; if (isNum(d[1])) t[2] += d[1]; }); }
    });
    // Log drop-down lists (Lists AF:AH): MO / BOM / Part = the plans' values + what the Log rows that pass the Check
    // already use, so the sheet's red 'not in the list' corner shows only where the Check column flags the row too
    var pick = { mo: {}, bom: {}, part: {} };
    function pickAdd(m, v) { v = trimS(str(v)); if (v !== '') m[lc(v)] = v; }
    orders.forEach(function (o) { pickAdd(pick.mo, col(o.row, PLAN[o.tab].mo)); pickAdd(pick.bom, o.bom); });
    listCol(3).forEach(function (p) { pickAdd(pick.part, p); });
    log.forEach(function (r, i) {
      if (logIJ[i][0].charAt(0) !== '✓') return;
      pickAdd(pick.mo, logX[i].mo); pickAdd(pick.bom, logX[i].bom); pickAdd(pick.part, col(r, 5));
    });
    var planPart = {}; listCol(3).forEach(function (p, i) { planPart[lc(trimS(str(p)))] = i + 1; }); // plan components stay on top, as in Lists D
    ['mo', 'bom', 'part'].forEach(function (k) {
      pick[k] = Object.keys(pick[k]).sort(function (a, b) { var d = k === 'part' ? (planPart[a] || 1e9) - (planPart[b] || 1e9) : 0; return d || (a < b ? -1 : a > b ? 1 : 0); }).map(function (q) { return pick[k][q]; });
    });
    // ---------- consistency check (Beda 07-12 12:17): the same number is the same wherever it shows ----------
    // rows [check, 'OK' | 'FAIL', what was compared (+ what is off)]; Code.gs shows them on the hidden 'Rules' tab and
    // warns on a FAIL. Each check compares two places that are computed apart, or a rule the numbers must keep.
    function selfCheck(dlOut) {
      var out = [], live = orders.filter(function (o) { return o.AS > 0; });
      function chk(name, bad, what) { out.push(checkRow(name, bad, what)); }
      function mo(o) { return o.AO || o.key; }
      chk('Tie-out per MO', live.filter(function (o) { return N(o.AWs) + N(o.AX) + N(o.AY) + N(o.AZm) !== N(o.AW); }).map(mo),
        'Done at start + Finished by record + Supplied, no painting record = Done (' + live.length + ' MOs)');
      chk('Done inside the plan', live.filter(function (o) { return !(0 <= N(o.AW0) && N(o.AW0) <= N(o.AWs) && N(o.AWs) <= N(o.AW) && N(o.AW) <= o.AS); }).map(mo),
        '0 <= opening <= Done at start <= Done <= Planned');
      chk('Remaining per MO', live.filter(function (o) { return N(o.BI) !== Math.max(0, o.AS - N(o.AW)); }).map(mo), 'Remaining = Planned - Done');
      var scopes = [['all MOs', raw.lines]].concat(Object.keys(raw.byMon).map(function (lb) { return [lb, raw.byMon[lb].lines]; })), offT = [], offR = [];
      scopes.forEach(function (sc) { sc[1].forEach(function (L, i) {
        if (L.st + L.mkD + L.mkN + L.supA !== L.dn) offT.push(LN3[i][0] + ' ' + sc[0] + ': ' + L.st + ' + ' + (L.mkD + L.mkN) + ' + ' + L.supA + ' <> ' + L.dn);
        if (L.left !== L.req - L.dn) offR.push(LN3[i][0] + ' ' + sc[0]);
      }); });
      chk('Tie-out per line', offT, 'the same three terms on the Dashboard lines, all MOs and each plan month (' + scopes.length + ' scopes)');
      chk('Tiles: Planned - Done = Remaining', offR, 'per line, all MOs and each plan month');
      var offP = [];
      [['TX', 0], ['LV', 1], ['MB', 2]].forEach(function (x) {
        var po = planOut[x[0]], t = [0, 0]; if (!po || !po.sum) return;
        po.sum.forEach(function (r) { t[0] += N(r[0]); t[1] += N(r[1]); });
        var L = raw.lines[x[1]];
        if (t[0] !== L.req || t[1] !== L.dn) offP.push(x[0] + ' Plan ' + t[0] + ' / ' + t[1] + ' <> tile ' + L.req + ' / ' + L.dn);
      });
      chk('Plan tabs = Dashboard tiles', offP, 'Planned and Done summed down each plan tab = the line on the Dashboard (all MOs)');
      var nDel = 0; raw.lines.forEach(function (L) { nDel += L.del; });
      chk('Delayed MOs tab = tiles', dlOut.n === nDel ? [] : ['tab ' + dlOut.n + ' <> tiles ' + nDel], 'the MOs listed on Delayed MOs = the Delayed count of the three lines');
      var offS = [];
      Object.keys(rollGrp).forEach(function (k) { var later = null; rollGrp[k].forEach(function (c) { // last stage first
        if (later && c.R < Math.min(later.R, c.I)) offS.push(str(c.A) + ' ' + str(c.G) + ' ' + str(c.F));
        later = c;
      }); });
      chk('Stage order', offS, 'an earlier stage of a component never shows less than a later one');
      var offB = [], dayBal = {}; // TX: bending = cutting (D148): the day's units, its pieces, and the plan cells
      var txParts2 = {}; calc.forEach(function (c) { if (c.o.tab === 'TX' && (eq(c.F, 'Cutting') || eq(c.F, 'Bending'))) txParts2[str(c.G)] = 1; });
      Object.keys(txParts2).forEach(function (p) {
        ['Day', 'Night'].forEach(function (sh) { if (lineShift('TX', 'Bending', p, sh) !== lineShift('TX', 'Cutting', p, sh)) offB.push(p + ' ' + lc(sh) + ' units'); });
      });
      partsProgress().forEach(function (x) {
        var cut = eq(x.stage, 'Cutting'); if (x.line !== 'TX' || !(cut || eq(x.stage, 'Bending'))) return;
        var k = str(x.ref) + ' ' + str(x.part); dayBal[k] = (dayBal[k] || 0) + (cut ? 1 : -1) * (x.units * 1e6 + x.leftPcs);
      });
      Object.keys(dayBal).forEach(function (k) { if (dayBal[k]) offB.push(k + ' pieces of the day'); });
      txTwins(function (b, c) { if (['Hn', 'R', 'AI', 'S', 'T', 'U'].some(function (f) { return b[f] !== c[f]; })) offB.push(str(c.A) + ' ' + str(c.G) + ' MO cells'); });
      chk('TX bending = cutting', offB, 'transformers: units and pieces of the report day at Bending = at Cutting, per component; per MO + component the opening, the day and the pieces done at Bending = at Cutting');
      var byMO = {}, offH = []; // the component table against the MO cells it must add up (as on MO Items, up to the report day)
      orders.forEach(function (o) { (calcByKey[lc(o.key)] || []).forEach(function (c) {
        var k = ek(o.AL) + '|' + ek(c.F) + '|' + ek(c.G), t = (byMO[k] = byMO[k] || [0, 0]); t[0] += N(c.R); t[1] += N(c.I);
      }); });
      heatLog.forEach(function (h) {
        var t = byMO[ek(h[1]) + '|' + ek(h[2]) + '|' + ek(h[3])] || [0, 0], e = t[1] === 0 ? '—' : Math.min(1, t[0] / t[1]);
        if (e !== h[4] && !(isNum(e) && isNum(h[4]) && Math.abs(e - h[4]) < 1e-9)) offH.push(h[0] + ' ' + h[2] + ': table ' + h[4] + ' <> MO cells ' + e);
      });
      chk('Component progress = MO cells', offH, 'each cell of the Dashboard component table = pieces done up to the report day / required, summed over the MOs (' + heatLog.length + ' cells)');
      var gSup = gapsOut.raw.sup, gOpen = gapsOut.raw.supOpen, gOp = gapsOut.raw.opUnits, gOp0 = gapsOut.raw.opUnits0; // gapsOut.off: a day before tracking has no gap list
      chk('Paper gaps = Dashboard', gapsOut.off || (gSup === raw.lines[0].supA && gOpen <= raw.lines[0].dn && gOp <= gOp0) ? [] : ['tab ' + gSup + ' / open ' + gOpen + ' <> line ' + raw.lines[0].supA + ' / done ' + raw.lines[0].dn + ' · opening not confirmed ' + gOp + ' > ' + gOp0],
        'TX units supplied with no painting record listed on Paper gaps = the Dashboard line; still open and opening not confirmed stay inside Done and the opening');
      chk('Log rows checked', log.map(function (r, i) { return isNum(col(r, 0)) && isNum(col(r, 6)) && blank(logIJ[i][0]) ? 'Log row ' + (i + 2) : ''; }).filter(String), 'every dated Log row with a qty has its Check text');
      return out;
    }
    // ---------- Paper gaps (Rescue plan v1, S3; Beda's cards 07-12 17:21, 17:23 and 17:31) ----------
    // What the report day's numbers rest on beyond the papers, per department, so each supervisor corrects his own paper:
    //   1. papers expected (Lists AO:AR: department x line, day / night) against the Log rows of the day, with the attendance
    //      of the department beside them (present with nothing recorded, production with no attendance sheet);
    //   2. TX units supplied to Area 2 (MTR) whose painting record is missing (o.AZm on the day, o.AZc still open);
    //   3. an MO component recorded at a stage below what a later stage records;
    //   4. how much each rule that infers (D148, D131, D136, D127, D141) added, on the day and since tracking started;
    //   5. TX opening units the MTR supply alone does not confirm yet (o.AZo; passive tracking).
    // Output only, whole day (no shift filter): nothing here feeds a plan, a tile or another tab.
    function deptOf(r, line) { // the Attendance department a Log row belongs to (the same reading as tools/inbox/att_carry.py, D127)
      var st = lc(trimS(col(r, 2))), m = lc(trimS(col(r, 3))), tx = line === 'TX';
      if (st === 'cutting') return m.indexOf('bodor') >= 0 ? 'Laser Cutting TX' : (m.indexOf('gf') === 0 ? 'Laser Cutting LV/MB' : (m || !tx ? 'Punching LV/MB' : 'Laser Cutting TX'));
      if (st === 'bending') return r.press || m.indexOf('press') >= 0 ? 'Robot Press Machine' : (tx ? 'Bending TX' : 'Bending LV/MB');
      if (st === 'welding') return m.indexOf('fin') >= 0 || lc(trimS(col(r, 5))).indexOf('fin') === 0 ? 'Fin Folding' : (tx ? 'Welding TX' : 'Welding USS/LV');
      if (isWStep(col(r, 2))) return 'Welding USS/LV';
      if (st === lc(SHOT)) return SHOT;
      if (st === 'painting') return tx ? 'Transformer Painting' : 'USS/MB Painting';
      return '';
    }
    function stageDept(c) { // the department that records an MO component at a stage
      var tx = c.o.tab === 'TX';
      if (eq(c.F, 'Cutting')) return tx ? 'Laser Cutting TX' : 'Laser Cutting / Punching LV/MB';
      if (eq(c.F, 'Bending')) return tx ? 'Bending TX' : (c.o.tab === 'MB' && MB_PRESS[lc(str(c.G))] ? 'Robot Press Machine' : 'Bending LV/MB');
      if (eq(c.F, 'Welding')) return tx ? (eq(c.G, 'Fins') ? 'Fin Folding' : 'Welding TX') : 'Welding USS/LV';
      return tx ? 'Transformer Painting' : 'USS/MB Painting';
    }
    function gapsTab() {
      var W = 12, out = [], gx = { expected: 0, toClose: 0, noPaper: [], attNoProd: [], prodNoAtt: [], sup: 0, supOpen: 0, below: [0, 0, 0], rules: {}, opUnits0: 0, opMOs0: 0, opUnits: 0, opMOs: 0 };
      if (!rdNum || RD < TRACK_START || SHF) { // a whole-day view: kept only for the whole-day run (rsPartsFor_ drops it under a shift filter)
        return { top: '', rows: [padRow(['N', SHF ? 'Whole day only' : (rdNum ? 'Recording starts on ' + fmtDMY(TRACK_START) + ': no papers are expected before it' : 'Pick a report day')], W)], raw: gx, off: true };
      }
      var SHN = ['Day', 'Night'], since = 'since ' + fmtDM(TRACK_START), S0 = TRACK_START * 2 - 1, S1 = RD * 2 - 1, S2 = RD * 2 + 1; // slots: before tracking, the day's start, its end
      function shIdx(v) { return eq(v, 'Day') ? 0 : (eq(v, 'Night') ? 1 : -1); }
      function pos(x) { return Math.max(0, x); }
      function push(r) { out.push(padRow(r, W)); }
      function n1(n, one, many) { return fmtInt(n) + ' ' + (n === 1 ? one : many); }
      function recv(n) { return 'Received  ·  ' + n1(n, 'row', 'rows'); }
      function fill2(f) { var open = pos(f[2] - f[0]); return [Math.min(open, pos(f[2] - f[1])), open]; } // f = at the opening, the day's start, its end -> [new on the day, open since tracking]
      // 1. papers and attendance
      var exp = [], nLine = {}, got = {}, gotD = {}, att = {}, attAll = {}, zero = {}, carried = [0, 0, 0]; // carried: slots on the day, their workers, slots since tracking
      for (var i = 1; i < lists.length; i++) {
        var d = trimS(col(lists[i], 40)); if (!d) continue;
        exp.push({ d: d, l: trimS(col(lists[i], 41)), on: [eq(col(lists[i], 42), 'Yes'), eq(col(lists[i], 43), 'Yes')] }); nLine[lc(d)] = (nLine[lc(d)] || 0) + 1;
      }
      log.forEach(function (r, i) {
        if (col(r, 0) !== RD || !isNum(col(r, 6))) return;
        var s = shIdx(col(r, 1)); if (s < 0) return;
        var dp = deptOf(r, logIJ[i][1]); if (!dp) return;
        var k = lc(dp + '|' + logIJ[i][1]); (got[k] = got[k] || [0, 0, dp, logIJ[i][1]])[s]++; (gotD[lc(dp)] = gotD[lc(dp)] || [0, 0])[s]++;
      });
      inp.att.forEach(function (r) {
        var s = shIdx(col(r, 1)), m = /carried from (\d\d-\d\d-\d{4})/.exec(str(col(r, 9))), dt = col(r, 0); if (!isNum(dt) || s < 0 || blank(col(r, 2)) || dt < TRACK_START || dt > RD) return;
        var k = dt + '|' + s + '|' + lc(trimS(col(r, 2))), a = (attAll[k] = attAll[k] || { p: 0, cp: 0, real: 0, from: '' });
        if (m) { a.cp += N(col(r, 3)); a.from = m[1]; } else { a.p += N(col(r, 3)); a.real++; }
      });
      Object.keys(attAll).forEach(function (k) { // a slot is carried only while it has no real row (att_carry.py drops its row once the sheet arrives)
        var a = attAll[k], q = k.split('|'); if (a.real) a.from = ''; else { a.p = a.cp; carried[2]++; }
        if (+q[0] !== RD) return;
        (att[q[2]] = att[q[2]] || [null, null])[+q[1]] = a; if (!a.real) { carried[0]++; carried[1] += a.p; }
      });
      (inp.zero || []).forEach(function (r) { var s = shIdx(col(r, 1)); if (eq(col(r, 0), RD) && s >= 0) zero[lc(trimS(col(r, 2)) + '|' + trimS(col(r, 3))) + '|' + s] = 1; });
      function isZero(dp, l, s) { return !!(zero[lc(dp + '|' + l) + '|' + s] || zero[lc(dp) + '||' + s]); } // a zero paper with no line covers the department
      var offDay = isOff(RD, weekend), seen = {}, onSeen = {}, pRows = [], both = 0;
      exp.forEach(function (e) {
        var kd = lc(e.d), first = !seen[kd], a = att[kd] || [null, null], cells = [], attc = [], issues = [];
        (seen[kd] = seen[kd] || {})[lc(e.l)] = 1;
        [0, 1].forEach(function (s) {
          var nd = (gotD[kd] || [0, 0])[s], n = nLine[kd] === 1 ? nd : (got[lc(e.d + '|' + e.l)] || [0, 0])[s], worked = !!a[s] && !a[s].from && a[s].p > 0, missing = false, t;
          // a day off (Lists W): a paper is expected only from a department that worked (real attendance) and recorded nothing,
          // once per department: on its first line that hands a paper in that shift
          var firstOn = e.on[s] && !onSeen[kd + '|' + s]; if (e.on[s]) onSeen[kd + '|' + s] = 1;
          var due = e.on[s] && (!offDay || (worked && !nd && firstOn));
          if (n) t = recv(n) + (e.on[s] ? '' : '  ·  not on the list');
          else if (isZero(e.d, e.l, s)) t = 'Zero paper';
          else if (!e.on[s]) t = '—';
          else if (!due) t = 'Day off';
          else { t = 'NOT RECEIVED'; missing = true; gx.noPaper.push({ dept: e.d, line: e.l, shift: SHN[s] }); issues.push(SHN[s] + ' paper not received' + (worked && !nd ? ' (' + a[s].p + ' present)' : '')); }
          if (due || (e.on[s] && n)) gx.expected++;
          cells.push(t);
          if (!first) { attc.push(''); return; }
          attc.push(a[s] ? (a[s].from ? 'Carried  ·  ' + a[s].p : a[s].p + ' present') : '—');
          var z = exp.some(function (x) { return lc(x.d) === kd && isZero(x.d, x.l, s); });
          if (worked && !nd && !z) { gx.attNoProd.push({ dept: e.d, shift: SHN[s], present: a[s].p }); if (!missing) issues.push(SHN[s] + ': ' + a[s].p + ' present, nothing recorded'); }
          if (nd && (!a[s] || a[s].from)) { gx.prodNoAtt.push({ dept: e.d, shift: SHN[s], from: a[s] ? a[s].from : '' }); issues.push(SHN[s] + ': production recorded, no attendance sheet' + (a[s] ? ' (carried from ' + a[s].from + ')' : '')); }
        });
        pRows.push([issues.length ? 'W' : 'D', e.d, e.l, cells[0], cells[1], attc[0], attc[1], '', '', '', '', issues.join('   ·   ')]);
      });
      gx.attNoProd.forEach(function (x) { // the same department + shift also has a paper not received (on any of its lines): one gap, not two
        x.noPaper = gx.noPaper.some(function (p) { return p.dept === x.dept && p.shift === x.shift; }); if (x.noPaper) both++;
      });
      Object.keys(got).sort().forEach(function (k) { // rows of a line the list does not expect from that department (a department with one line takes them all)
        var g = got[k], kd = lc(g[2]); if (nLine[kd] === 1 || (seen[kd] && seen[kd][lc(g[3])])) return;
        pRows.push(['D', g[2], g[3] || 'no FG', g[0] ? recv(g[0]) : '—', g[1] ? recv(g[1]) : '—', '', '', '', '', '', '', g[3] ? 'this line is not on the expected list of the department' : 'rows with no FG: their line is not known']);
      });
      // 2. TX supplied with no painting record
      var tx = orders.filter(function (o) { return o.tab === 'TX' && o.AS > 0; }), cRows = [];
      stableSort(tx.filter(function (o) { return N(o.AZm) > 0 || N(o.AZc) > 0; }).map(function (o) { return [o, -N(o.AZm), -N(o.AZc)]; }), [[1, true], [2, true]]).forEach(function (x) {
        var o = x[0], miss = [];
        (calcByKey[lc(o.key)] || []).forEach(function (c) { if (eq(c.F, txFinish(c.G)) && c.R - c.R0 > 0) miss.push(str(c.G) + ' ' + fmtInt(c.R - c.R0) + (eq(c.F, 'Painting') ? '' : ' (' + lc(str(c.F)) + ')')); });
        gx.sup += N(o.AZm); gx.supOpen += N(o.AZc);
        cRows.push(['C', 'Transformer Painting', o.AO, o.AN, o.AS, o.AW, N(o.AZm), N(o.AZc), '', '', '', fgBom(o) + (miss.length ? '   ·   no record: ' + miss.join(', ') : '')]);
      });
      // 3. a stage recorded below a later stage (by record only, the MTR as it stood before tracking)
      var bRows = [];
      Object.keys(rollGrp).forEach(function (k) {
        var later = null; // the later stage with the most recorded
        rollGrp[k].forEach(function (c) { // last stage first
          if (c.AA !== '') return;
          var f = fill2([0, 1, 2].map(function (t) { return c.g1r[t] - c.g0[t]; })), nw = f[0], open = f[1];
          if (open > 0) {
            gx.below[0]++; gx.below[1] += open; gx.below[2] += nw;
            bRows.push(['B', stageDept(c), c.o.AO, c.o.AL, str(c.G), str(c.F), c.g0[2], later ? str(later.F) : '', later ? Math.min(later.g0[2], c.I) : '', nw, open, fgBom(c.o)]);
          }
          if (!later || c.g0[2] > later.g0[2]) later = c;
        });
      });
      bRows = stableSort(bRows, [[1, true], [10, false], [2, true], [4, true]]); // by department, the largest first
      // 4. the rules that infer
      var cut = [0, 0], fins = [0, 0], mtrF = [0, 0];
      function addFill(acc, f) { var v = fill2(f); acc[0] += v[0]; acc[1] += v[1]; }
      Object.keys(cutAsBent).forEach(function (z) { // per FG + component: components cut that no bending paper shows yet
        var g = cutAsBent[z];
        addFill(cut, [S0, S1, S2].map(function (s) {
          function cum(l) { return l.reduce(function (t, x) { return t + (x[0] <= s ? x[1] : 0); }, 0); }
          function sets(l) { return l.reduce(function (t, b) { return t + bucketState(b, s).sets; }, 0); }
          return pos(cum(g.c) + sets(g.cb) - cum(g.b) - sets(g.bb));
        }));
      });
      calc.forEach(function (c) {
        if (c.gT) addFill(cut, c.gT);
        if (c.gF) addFill(fins, c.gF);
        if (c.AA === '') addFill(mtrF, [0, 1, 2].map(function (t) { return c.g1[t] - c.g1r[t]; }));
      });
      gx.rules = { D148: cut, D131: fins, D136: [gx.below[2] + mtrF[0], gx.below[1] + mtrF[1]], D127: [carried[0], carried[2]], D141: [gx.sup, gx.supOpen] };
      // 5. TX opening units not confirmed by the MTR supply
      var oRows = [];
      stableSort(tx.filter(function (o) { return o.AZo[0] > 0 || o.AZo[1] > 0; }).map(function (o) { return [o, -o.AZo[1], -o.AZo[0]]; }), [[1, true], [2, true]]).forEach(function (x) {
        var o = x[0];
        if (o.AZo[0] > 0) { gx.opUnits0 += o.AZo[0]; gx.opMOs0++; }
        if (o.AZo[1] > 0) { gx.opUnits += o.AZo[1]; gx.opMOs++; oRows.push(['O', 'TX Plan', o.AO, o.AN, o.AS, o.AW0, o.AW0 - o.AZo[1], o.AZo[1], '', '', '', fgBom(o)]); }
      });
      // layout
      var day = DWD[ymd(RD)[3]] + ' ' + fmtDMY(RD), nFix = gx.toClose = gx.noPaper.length + gx.attNoProd.length - both + gx.prodNoAtt.length;
      push(['S', 'IN SHORT  ·  ' + day + '  ·  whole day']);
      push(['H', 'Gap', '', 'On this day', 'Still open', '', '', '', '', '', '', 'Who closes it']);
      push([gx.noPaper.length ? 'W' : 'D', 'Papers not received', '', gx.noPaper.length, '', '', '', '', '', '', '', exp.length ? 'of ' + gx.expected + ' expected  ·  the department hands the paper, also when it made nothing (zero paper)' : 'the expected-papers list (Lists AO:AR) is empty']);
      push([gx.attNoProd.length ? 'W' : 'D', 'Present, nothing recorded', '', gx.attNoProd.length, '', '', '', '', '', '', '', 'department + shift with workers present and no production row' + (both ? '  ·  ' + both + ' of them in the row above too' : '')]);
      push([gx.prodNoAtt.length ? 'W' : 'D', 'Production, no attendance sheet', '', gx.prodNoAtt.length, '', '', '', '', '', '', '', 'department + shift with production rows and no attendance sheet of its own: the attendance shown is carried from an earlier day (D127), or there is none']);
      push([gx.sup || gx.supOpen ? 'W' : 'D', 'TX units supplied, no painting record', '', gx.sup, gx.supOpen, '', '', '', '', '', '', 'Transformer Painting  ·  units in Done only because the MTR shows them supplied (D141)']);
      push([gx.below[1] ? 'W' : 'D', 'Recorded below a later stage', '', gx.below[2], gx.below[1], '', '', '', '', '', '', 'pieces  ·  ' + n1(gx.below[0], 'MO component', 'MO components') + '  ·  the department of the earlier stage']);
      push(['D', 'TX opening units not confirmed by supply', '', '', gx.opUnits, '', '', '', '', '', '', n1(gx.opMOs, 'MO', 'MOs') + '  ·  tracking only, nothing to correct  ·  it was ' + fmtInt(gx.opUnits0) + ' in ' + n1(gx.opMOs0, 'MO', 'MOs') + ' when tracking started']);
      push(['E']); push(['S', 'PAPERS AND ATTENDANCE  ·  expected against received']);
      push(['H', 'Department', 'Line', 'Day paper', 'Night paper', 'Day attendance', 'Night attendance', '', '', '', '', 'To correct']);
      if (pRows.length) pRows.forEach(push); else push(['N', 'The expected-papers list (Lists AO:AR) is empty']);
      push(['E']); push(['S', 'TRANSFORMERS  ·  SUPPLIED TO AREA 2 WITH NO PAINTING RECORD  ·  ' + n1(gx.sup, 'unit', 'units') + ' on this day  ·  ' + fmtInt(gx.supOpen) + ' still open ' + since]);
      push(['H', 'Department', 'MO', 'SOI', 'Planned', 'Done', 'On this day', 'Still open', '', '', '', 'FG  ·  BoM  ·  components with no record']);
      if (cRows.length) cRows.forEach(push); else push(['N', 'Every supplied unit has its painting record']);
      push(['E']); push(['S', 'RECORDED BELOW A LATER STAGE  ·  ' + fmtInt(gx.below[2]) + ' pcs new on this day  ·  ' + fmtInt(gx.below[1]) + ' pcs open ' + since]);
      push(['H', 'Department', 'MO', 'Line', 'Component', 'Stage', 'Recorded', 'Later stage', 'Recorded there', 'New on this day', 'Open', 'FG  ·  BoM']);
      if (bRows.length) bRows.forEach(push); else push(['N', 'No stage is recorded below a later one']);
      push(['E']); push(['S', 'FILLED BY A RULE, NOT BY A PAPER']);
      push(['H', 'Rule', '', 'On this day', 'Open ' + since, 'Counted in', '', '', '', '', '', 'What the rule does']);
      [['D148', 'Bending = cutting (TX)', 'components', 'bending counted from the cutting papers, with no bending paper of its own'],
        ['D131', 'Tank painted = fins welded (TX)', 'fins pcs', 'fins welding counted from the tank painting record'],
        ['D136', 'A later stage or the MTR is a floor', 'pcs', 'an earlier stage lifted to a later stage record (' + fmtInt(gx.below[1]) + ' open) or to the MTR supply (' + fmtInt(mtrF[1]) + ' open)'],
        ['D127', 'Attendance carried', 'dept x shift', 'no attendance sheet: the last recorded one of that department + shift is shown (' + fmtInt(carried[1]) + ' workers on this day)'],
        ['D141', 'Supplied, no painting record (TX)', 'units', 'whole units in Done only because the MTR shows them supplied']].forEach(function (r) {
        var v = gx.rules[r[0]]; push(['R', r[0] + '  ·  ' + r[1], '', v[0], v[1], r[2], '', '', '', '', '', r[3]]);
      });
      push(['E']); push(['S', 'TRANSFORMERS  ·  OPENING UNITS NOT CONFIRMED BY THE MTR SUPPLY  ·  ' + n1(gx.opUnits, 'unit', 'units') + ' in ' + n1(gx.opMOs, 'MO', 'MOs') + '  ·  tracking only']);
      push(['H', 'Source', 'MO', 'SOI', 'Planned', 'Done at opening', 'Confirmed by supply', 'Not confirmed', '', '', '', 'FG  ·  BoM']);
      if (oRows.length) oRows.forEach(push); else push(['N', 'The MTR supply confirms every opening unit']);
      return { rows: out, raw: gx, top: day + '   ·   ' + (nFix ? n1(nFix, 'paper gap', 'paper gaps') + ' to close' : 'no paper gap') + '   ·   ' + n1(gx.sup, 'TX unit', 'TX units') + ' supplied with no painting record on this day, ' + fmtInt(gx.supOpen) + ' still open' };
    }
    // ---------- Pieces (Beda 08-12 09:39, D153): the MOs with pieces made that do not make a whole unit yet ----------
    // Per MO + component + stage recorded by Parts #: each part of the component (Parts Map of the model), pieces per unit,
    // pieces the MO needs (MO qty x pieces per unit), done to the end of the report day and left. Done = the MO's units
    // complete at that stage (R, as on the plan tabs: opening, Log, floors) x pieces per unit + the loose pieces of the
    // part-level papers: pieces beyond the whole units, per part, given to the MOs of the paper's scope oldest first (its MO,
    // then the other MOs of its BoM; its BoM's MOs, then a paper BoM correction's MOs; any MO of the FG), each up to what it
    // still needs. TX Bending = Cutting (D148): shown once. D159 (Beda 08-12 13:05 + 13:06): pieces no open MO needs are not
    // listed, and the stage column gives the plan qty of the BoM instead (its MOs of the same plan month).
    // The loose pieces of the part-level papers through slot END (pieces beyond whole units, per part), given to the MOs of the
    // paper's scope oldest first, each up to what it still needs beyond its units at field F (R = the report day, AI = to date):
    // { 'plan key|stage|component': { c, map, conv, loose: { part: pcs } } }. The Pieces tab (R) and the Details tab (AI) read it.
    function pcsList(b) { // the MOs a bucket's pieces go on, in the order allocZ places in: the MO, its BoM's MOs (an MO with no BoM: any MO of the FG), the paper BoM correction's MOs
      var all = (byZ[lc(str(b.fg) + '|' + str(b.C) + '|' + str(b.F))] || []).slice().sort(function (a, c) { return a.K - c.K; }), list = [];
      function addL(f) { all.forEach(function (c) { if (f(c) && list.indexOf(c) < 0) list.push(c); }); }
      var bkey = b.pinBOM;
      if (b.pinMO) { addL(function (c) { return lc(c.A) === b.pinMO; }); var own = list[0]; bkey = own ? bomKey(own) : ''; if (own && !bkey) addL(function () { return true; }); }
      if (bkey) { addL(function (c) { return bomKey(c) === bkey; }); var rt = routeOf(bkey, b.F); if (rt) addL(function (c) { return rt.mo[moNo(c)] === 1; }); }
      if (!b.pinMO && !b.pinBOM) addL(function () { return true; });
      return list;
    }
    // NOT KEY parts (Parts Map col L = No, D200): a unit is complete without them, so 'units x pcs' would count pieces never cut (Beda 09-12 09:14,
    // D204). Done = the MO's opening units and whole-component units (nkFull) x pcs + the pieces really cut: a bucket's pieces of the part go
    // oldest MO first (pcsList), each MO up to what its other units need. Units recorded as a whole component (and the opening) count with all parts.
    // Pieces + Details tabs, Sources 'to make whole units'.

    function nkCut(END) {
      if (nkMemo[END]) return nkMemo[END];
      var used = {};
      pBucketList.forEach(function (bk) {
        var b = pBuckets[bk]; if (b.mirror || b.conv || bk.indexOf('NM|') === 0) return;
        var ks = Object.keys(b.map); if (!ks.some(function (n) { return b.map[n].key; })) return;
        var cum = cumThrough(b, END), list = null;
        ks.forEach(function (n) {
          if (b.map[n].key) return;
          var q = cum[n] || 0, p = b.map[n].pcs; list = list || pcsList(b);
          list.forEach(function (c) {
            if (q <= 0) return;
            var k = lc(c.A) + '|' + str(c.F) + '|' + str(c.G) + '|' + n, u = used[k] || 0, t = Math.min(q, Math.max(c.I - nkFull(c, END), 0) * p - u); if (t <= 0) return;
            used[k] = u + t; q -= t;
          });
        });
      });
      return nkMemo[END] = used;
    }
    function nkFull(c, END) { // units of an MO + component made with all their parts: the opening + whole-component Log rows through END
      return N(c.Hn) + (wholeU[lc(c.A) + '|' + str(c.F) + '|' + str(c.G)] || []).reduce(function (t, x) { return t + (x[0] <= END ? x[1] : 0); }, 0);
    }
    function isNK(map, n) { return !map[n].key && Object.keys(map).some(function (k) { return map[k].key; }); } // = keyMark's 'not key'
    function pcsDone(c, map, n, units, loose, END) { // pieces done of part n on an MO + component (Pieces / Details tabs)
      var p = map[n].pcs, need = c.I * p;
      if (isNK(map, n)) return Math.min(nkFull(c, END) * p + (nkCut(END)[lc(c.A) + '|' + str(c.F) + '|' + str(c.G) + '|' + n] || 0), need);
      return Math.min(units * p + (loose || 0), need);
    }
    function pcsGot(END, F) {
      var got = {};
      pBucketList.forEach(function (bk) {
        var b = pBuckets[bk]; if (b.mirror || bk.indexOf('NM|') === 0) return;
        var st = bucketState(b, END), cum = cumThrough(b, END), loose = {}, any = 0;
        Object.keys(b.map).forEach(function (n) { var q = (cum[n] || 0) - st.sets * b.map[n].pcs; if (q > 0) { loose[n] = q; any += q; } });
        if (!any) return;
        var list = pcsList(b);
        Object.keys(loose).forEach(function (n) {
          var q = loose[n], p = b.map[n].pcs;
          list.forEach(function (c) {
            if (q <= 0) return;
            var k = lc(c.A) + '|' + str(c.F) + '|' + str(c.G) + (b.conv ? '|cv' : ''), was = got[k] ? got[k].loose[n] || 0 : 0, t = Math.min(q, Math.max(c.I - c[F], 0) * p - was); if (t <= 0) return;
            var g = (got[k] = got[k] || { c: c, map: {}, conv: b.conv, loose: {}, bks: [] }); Object.keys(b.map).forEach(function (m) { if (!g.map[m]) g.map[m] = b.map[m]; }); // papers of one MO under several maps: every part they name
            g.loose[n] = was + t; q -= t; if (g.bks.indexOf(bk) < 0) g.bks.push(bk); // the buckets behind it (Sources: missing parts link here)
          });
        });
      });
      return got;
    }
    function piecesTab() {
      if (pcsMemo) return pcsMemo;
      var W = 12, out = [], px = { mos: 0, loose: 0, left: 0 }, at = {}; // at: 'line|stage|part' and 'MO key|stage|part' -> the row on the tab (links)
      var fK = '*', fN = ''; // hidden columns M / N = MO key ('*' = always shown) / line|stage|component (kept for the Search tab)
      function push(r) { out.push(padRow(r, W).concat([fK, fN])); }
      function mark(k) { if (!(lc(k) in at)) at[lc(k)] = PCS_R0 + out.length; }
      if (!rdNum) return (pcsMemo = { top: '', rows: [padRow(['N', 'Pick a report day'], W)], raw: px, at: at });
      var END = RD * 2 + 1, got = pcsGot(END, 'R');
      function moLb(c) { var m = str(col(c.o.row, PLAN[c.o.tab].mo)); return m || ('SOI ' + str(col(c.o.row, PLAN[c.o.tab].soi))); }
      var LN = [['TX', 'TRANSFORMERS'], ['MB', 'METER BOXES'], ['LV', 'LV PANELS / USS']];
      LN.forEach(function (ln) {
        var gs = Object.keys(got).map(function (k) { return got[k]; }).filter(function (g) { return g.c.o.tab === ln[0]; });
        if (!gs.length) return;
        gs.sort(function (a, c) { return a.c.K - c.c.K || STAGE_ORDER.indexOf(str(a.c.F)) - STAGE_ORDER.indexOf(str(c.c.F)) || (str(a.c.G) < str(c.c.G) ? -1 : 1); });
        var mos = {}; gs.forEach(function (g) { mos[lc(g.c.A)] = 1; }); var nMo = Object.keys(mos).length; px.mos += nMo;
        fK = '*'; fN = '';
        if (out.length) push(['E']);
        mark(ln[0]);
        push(['S', ln[1] + '  ·  ' + fmtInt(nMo) + ' MO' + (nMo === 1 ? '' : 's') + ' with pieces that do not make a whole unit yet']);
        push(['H', 'MO', 'FG  ·  BoM', 'Component', 'Plan (this BoM)', 'Part #', 'Part  ·  KEY = makes the unit', 'Pcs / unit', 'Needed', 'Done', 'Left', 'Loose pcs']);
        gs.forEach(function (g) {
          var c = g.c, ns = Object.keys(g.map).map(Number).sort(function (a, x) { return a - x; }), units = Math.min(c.R, c.I), rows = [], T = [0, 0, 0], lz = 0;
          var bk = bomKey(c), mon = str(c.o.AT), planU = 0; // the monthly plan's qty of this BoM: its MOs of the same plan month (no BoM: every MO of the FG; MB / LV: the whole plan)
          (byZ[lc(c.Z)] || []).forEach(function (d) { if (bomKey(d) === bk && str(d.o.AT) === mon) planU += d.I || 0; });
          ns.forEach(function (n) {
            var p = g.map[n].pcs, need = c.I * p, l = g.loose[n] || 0, done = pcsDone(c, g.map, n, units, l, END); lz += l;
            T[0] += need; T[1] += done; T[2] += need - done;
            rows.push(['D', '', '', '', fmtInt(planU * p) + ' pcs', g.conv ? '' : n, g.conv ? str(c.G) : (g.map[n].name || legName[lc(str(c.G) + '|' + n)] || '') + keyMark(g.map, n), p, need, done, need - done, l || '']);
          });
          px.loose += lz; px.left += T[2];
          var tx = c.o.tab === 'TX' && eq(c.F, 'Cutting'); // TX Bending = Cutting: no stage word; other stages next to the component
          mark(ln[0] + '|' + str(c.F) + '|' + str(c.G)); mark(c.A + '|' + str(c.F) + '|' + str(c.G)); fK = lc(c.A); fN = lc(ln[0] + '|' + str(c.F) + '|' + str(c.G));
          push(['M', detLink(c.o, moLb(c)), str(c.E) + (c.o.bom ? '  ·  ' + c.o.bom : ''), str(c.G) + (tx ? '' : '  ·  ' + str(c.F)), fmtInt(planU) + ' unit' + (planU === 1 ? '' : 's') + (mon ? '  ·  ' + mon : ''), '', 'Units: ' + fmtInt(c.I) + ' ordered  ·  ' + fmtInt(units) + ' complete  ·  ' + fmtInt(c.I - units) + ' left', '', T[0], T[1], T[2], lz]);
          rows.forEach(push);
        });
      });
      if (!out.length) push(['N', 'No MO has pieces that do not make a whole unit at the end of this day']);
      var day = DWD[ymd(RD)[3]] + ' ' + fmtDMY(RD);
      pcsGotR = got; return pcsMemo = { rows: out, raw: px, at: at, top: 'End of ' + day + '   ·   ' + fmtInt(px.mos) + ' MO' + (px.mos === 1 ? '' : 's') + ' with loose pieces   ·   ' + fmtInt(px.loose) + ' pcs loose   ·   ' + fmtInt(px.left) + ' pcs still to make on these MOs' };
    }
    // Looker Studio export (Looker.gs, Beda 09-12): the plan MOs and the Log rows as the engine counts them, plain values only
    var lsx = {
      orders: orders.map(function (o) {
        var st = {}; STAGES.forEach(function (s) { st[s] = minifs(o.key, s, 'Y'); });
        return { key: o.key, tab: o.tab, line: str(o.AL), mo: str(o.AO), soi: str(o.AN), so: str(o.AM), kva: str(o.AQ), fg: str(o.fg), bom: str(o.bom || ''), mon: str(o.AT),
          AS: o.AS, AW: o.AW, AWs: o.AWs, AW0: o.AW0, BI: o.BI, BGq: o.BGq, AX: o.AX, AY: o.AY, AZ: o.AZ, AZm: o.AZm, BF: o.BF, AV: o.AV, AP: str(o.AP), st: st };
      }),
      dept: Object.keys(lsDeptMap).map(function (k) { return lsDeptMap[k]; }),
      recs: log.map(function (r, i) { var m = srcMOs(i), p = srcPart(i), x = logX[i] || {}; return [m[0], m[1], p[1], isOk(i) ? 1 : 0, str(x.C || ''), x.step ? 1 : 0, x.shot ? 1 : 0, Math.max((x.nos || []).length, 1)]; })
    };
    var piecesOut = piecesTab();
    var gapsOut = gapsTab();
    var dlOut = delayedTab();
    return {
      lsx: lsx,
      gaps: gapsOut, pcs: piecesOut, det: detOut, planLinks: planLinks,
      check: selfCheck(dlOut),
      ms: { top: msTop, rows: msRows.map(function (r) { return padRow(r, 26); }) },
      logIJ: logIJ, fgt: fgtOut, mof: mofOut, listsE: fgList, pick: pick,
      plans: planOut, newKeys: newKeys, newCalc: newCalc, orders: ordersGrid,
      dr: { top: drTop, summary: summary.map(function (r) { return r.slice(0, 7); }), body: body, seps: drB.seps, mo: moB }, // Beda 05-12 11:24: summary shows only up to Achievement
      mc: { top: mcTop, rows: mc.map(function (r) { return padRow(r, 11); }) },
      dash: dash, mtr: mtrTab(), PLAN: PLAN, src: srcView(),
      pr: { rows: prRows }, dl: dlOut, soi: { rows: soiRows, all: soiAll, top: rdNum ? 'Month ' + MON[ymd(RD)[1]] + '-' + ymd(RD)[0] + ' (from ' + fmtDMY(Math.max(MS, TRACK_START)) + ')' : '' },
      _calc: calc
    };
  }
  // ---------- Report days + report book (Beda 05-12 16:03) ----------
  // logDays: the recorded days (Log dates, not after today), newest first = the Daily Report date drop-down.
  // ---------- Dashboard layout (fixed rows / columns: vdash/build_dash.py draws the formats and the charts) ----------
  // raw = the numbers of one report day (computeAll) or of a month (monthRaw_); M = null (a day) or { label, n } (a month:
  // its name and the number of days worked, Beda 07-12 07:47). dash.blocks = [row, col, values] written as they are.
  var LN3N = ['Transformers', 'LV panels', 'Meter boxes'], DWD = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  var DONE_W = [3, 3, 2, 3, 3]; // Dashboard columns per stage group over C:P (the tiles use the same groups)
  var ACH_NOTE = 'average progress of all components'; // the same words wherever Achievement shows (partly done parts count)
  var DASH_DEL = 60; // delayed MOs the Dashboard lists (2 rows each, rows 80..199)
  function dashPad(rows, n, w) { rows = rows.slice(0, n); while (rows.length < n) rows.push(new Array(w).join('.').split('.').map(function () { return ''; })); return rows; }
  function buildDash(raw, M) {
    var SHF = raw.shf, dB = [], n = M ? Math.max(1, M.n) : 1;
    function pc(x) { return isNum(x) ? Math.round(x * 100) + '%' : ''; }
    function fi(x) { return isNum(x) ? fmtInt(x) : x; }
    function bar(f) { var k = Math.max(0, Math.min(10, Math.round(N(f) * 10))); return new Array(k + 1).join('■') + new Array(11 - k).join('□') + '  ' + pc(f); }
    function tiles(row, t, w) { // tiles from C: label / value / hint; w = columns per tile (default 2 each)
      var a = [[], [], []];
      t.forEach(function (x, k) { for (var j = 0; j < 3; j++) { a[j].push(x[j]); for (var c = 1; c < (w ? w[k] : 2); c++) a[j].push(''); } });
      dB.push([row, 3, a]);
    }
    // Five plan tiles per line over C:P, day view and month view alike (Beda 07-12 12:16: 'Made today' / 'Today vs target'
    // removed too; 11:41: their month twins): Planned C:E, Done F:H, Remaining I:J, Achievement K:M, Delayed MOs N:P.
    var PLAN_TILES = [3, 3, 2, 3, 3];
    raw.lines.forEach(function (L, i) {
      var r = 5 + i * 4;
      if (L.none) { tiles(r, ['Planned', 'Done', 'Remaining', 'Achievement', 'Delayed MOs'].map(function (lb) { return [lb, '—', M ? 'no MOs in this plan month' : 'no open orders']; }), PLAN_TILES); return; }
      tiles(r, [
        ['Planned', L.req, 'units  ·  ' + L.nMO + ' MOs  ·  ' + L.open + ' open'],
        ['Done', L.dn, 'all components finished  ·  to date'],
        ['Remaining', L.left, 'Planned − Done'],
        ['Achievement', pc(L.req ? N('ach' in L ? L.ach : L.dn) / L.req : 0), ACH_NOTE], // Beda 07-12 11:42: say how it is counted (was a bar)
        ['Delayed MOs', L.del, (i === 0 ? (raw.wk ? 'late vs W' + raw.wk : 'late vs weekly plan') : 'late vs plan month') + '  ·  ' + L.prog + ' not late  ·  ' + L.done + ' finished']
      ], PLAN_TILES);
    });
    var when = M ? M.label : (isNum(raw.rd) ? DWD[ymd(raw.rd)[3]] + ' ' + fmtDMY(raw.rd) : '');
    function pcsTxt(s) { return SHF ? SHF + ' shift' : 'Day ' + fi(raw.pcsSh[s][0]) + '  ·  Night ' + fi(raw.pcsSh[s][1]); }
    var att = raw.att, wk = M ? 'avg / day  ·  ' : '';
    var per = M ? (M.of || M.label) + ' (' + n + ' day' + (n === 1 ? '' : 's') + ')' : when;
    var days = M && isNum(M.from) && isNum(M.to) && M.from !== M.to ? fmtDM(M.from) + ' to ' + fmtDM(M.to) + ' (' + n + ' days)' : per;
    dB.push([17, 2, [[(M ? 'THE MONTH  ·  ' : 'THE REPORT DAY  ·  ') + when + '  ·  ' + (SHF ? SHF.toUpperCase() + ' SHIFT' : 'DAY + NIGHT')]]]);
    dB.push([18, 2, [[M ? 'MONTH' : 'REPORT DAY'], [M ? M.label : (isNum(raw.rd) ? DWD[ymd(raw.rd)[3]] + ' ' + fmtDM(raw.rd) : '')], [(M ? n + ' days  ·  ' : '') + (SHF ? SHF + ' shift' : 'Day + Night')]]]);
    tiles(18, [
      ['Machines / stations', raw.mach.length, raw.logN + ' log entries' + (raw.logIss ? '  ·  ' + raw.logIss + ' with issues' : '  ·  no issues')],
      ['Pieces cut', raw.pcs.Cutting, pcsTxt('Cutting')],
      ['Pieces bent', raw.pcs.Bending, pcsTxt('Bending')],
      ['Pieces welded', raw.pcs.Welding, raw.wSteps ? '+ ' + fi(raw.wSteps) + ' in MB weld steps' : pcsTxt('Welding')],
      ['Pieces painted', raw.pcs.Painting, pcsTxt('Painting')],
      ['Supplied to Area 2', raw.mtrQ, raw.mtrN + ' MTR lines  ·  ' + (M ? days : 'whole day')],
      ['Workers present', att.TR[0] + att.LV[0], wk + 'TR ' + att.TR[0] + '  ·  LV/MB ' + att.LV[0] + '  ·  absent ' + (att.TR[1] + att.LV[1])]
    ]);
    // section titles say period, unit and scope (Beda 07-12 11:29: no figure may be unclear)
    var scope = M ? 'MOs planned in ' + M.label : 'all plan MOs', upTo = isNum(raw.rd) ? '  ·  up to ' + DWD[ymd(raw.rd)[3]] + ' ' + fmtDMY(raw.rd) : '';
    // each chart has its caption in the cells above it (rows 30 and 45: B, G, L), so it can say the period and the MOs it
    // counts (a chart title cannot follow the pickers)
    function cap3(a) { return [a[0], '', '', '', '', a[1], '', '', '', '', a[2]]; }
    dB.push([30, 2, [cap3(LN3N.map(function (nm) { return nm + '  ·  units finished by record ' + days + (SHF ? '  ·  ' + SHF + ' shift' : '') + '  ·  ' + (M ? 'MOs planned in ' + M.label : 'all MOs') + '  ·  vs target'; }))]]);
    dB.push([45, 2, [cap3(['Number of MOs by status  ·  ' + scope, 'Units done vs remaining  ·  ' + scope, 'Pieces recorded per stage  ·  ' + per + '  ·  Day vs Night'])]]);
    dB.push([4, 2, [['PLAN STATUS  ·  ' + scope + '  ·  units' + upTo]]]);
    dB.push([22, 2, [['DONE PER STAGE  ·  ' + scope + '  ·  complete units ÷ planned' + upTo]]]);
    dB.push([25, 2, raw.dDone]);
    dB.push([29, 2, [['OUTPUT VS TARGET  ·  ' + per + (SHF ? '  ·  ' + SHF + ' shift' : '') + '  ·  complete units']]]);
    dB.push([61, 2, [['COMPONENT PROGRESS  ·  ' + scope + '  ·  units done ÷ units required' + upTo]]]);
    raw.fixed.forEach(function (b) { dB.push(b); });
    // chart data (hidden S:U). Output vs target: one small table per line, in UNITS against the line's own target
    // (Lists R:S targets: 23 transformers, 4 LV panels, 300 meter boxes a day since D201; x the days worked in a month) (Beda 07-12 12:43: was one % axis)
    raw.lines.forEach(function (L, i) { // Finished = the line's units of the MOs in scope (Beda 07-12 13:30: the month view counts the month's MOs only)
      var mk = L.none ? '' : L.mk, tg = N(raw.tgt[i]) * n, lb = N(raw.tgt[i]) ? 'Target  ·  ' + (n > 1 ? n + ' days × ' + fmtInt(raw.tgt[i]) : fmtInt(raw.tgt[i]) + ' a day') : 'Target';
      var rows = [['', 'Finished by record', 'Target', ''], ['Finished by record' + (isNum(mk) && tg ? '  ·  ' + fmtInt(mk) + ' of ' + fmtInt(tg) : ''), isNum(mk) ? mk : 0, '', ''], [lb, '', tg || 0, '']];
      // TX: the units known complete only from the MTR supply (RULE 4) are NOT a bar on the Dashboard (Beda 08-12 06:00, D149):
      // they stay in Done and are listed on Paper gaps. The fourth row is written empty so the old bar's cells are cleared.
      if (i === 0) rows.push(['', '', '', '']);
      dB.push([46 + i * 5, 19, rows]); // rows 46-49, 51-53, 56-58: an empty row between the tables, else a chart's range grows into the next table when the file's cells are written
    });
    dB.push([41, 19, ['Cutting', 'Bending', 'Welding', 'Painting'].map(function (s) { return [s, raw.pcsSh[s][0], raw.pcsSh[s][1]]; })]);
    return { top: (M ? (M.of ? 'Plan month ' + M.label + '   ·   output of ' + M.of + ', ' : 'Month ' + M.label + '   ·   ') + n + ' days worked' : (isNum(raw.rd) ? 'Report day ' + DWD[ymd(raw.rd)[3]] + ' ' + fmtDMY(raw.rd) : '')) + (SHF ? '   ·   ' + SHF + ' shift' : '   ·   day + night'),
      blocks: dB, raw: raw };
  }
  // A month = its days added up (made, pieces, MTR, log entries); machines = all that worked in the month; workers = the
  // average day; where things stand (plans, to date, delayed MOs) = the last day. raws: one per recorded day, oldest first.
  function monthRaw_(raws, label) {
    var last = raws[raws.length - 1], m = JSON.parse(JSON.stringify(last)), mach = {}, aDays = 0;
    function add(get, set) { var t = 0; raws.forEach(function (r) { t += N(get(r)); }); set(t); }
    var mon = label && last.byMon ? last.byMon[label] : null; // Beda 07-12 11:12 (D120): the month view = only the MOs planned in that month
    if (mon) { m.lines = JSON.parse(JSON.stringify(mon.lines)); m.dDone = mon.dDone; m.fixed = mon.fixed; }
    function lineOf(r, i) { return mon && r.byMon ? (r.byMon[label] ? r.byMon[label].lines[i] : {}) : r.lines[i]; } // a day stored before D120 has no byMon
    m.lines.forEach(function (L, i) { ['mk', 'mkD', 'mkN', 'sup'].forEach(function (k) { add(function (r) { return lineOf(r, i)[k]; }, function (t) { L[k] = t; }); }); });
    ['logN', 'logIss', 'wSteps', 'mtrQ', 'mtrN'].forEach(function (k) { add(function (r) { return r[k]; }, function (t) { m[k] = t; }); });
    Object.keys(m.pcs).forEach(function (s) {
      add(function (r) { return r.pcs[s]; }, function (t) { m.pcs[s] = t; });
      [0, 1].forEach(function (k) { add(function (r) { return r.pcsSh[s][k]; }, function (t) { m.pcsSh[s][k] = t; }); });
    });
    raws.forEach(function (r) { r.mach.forEach(function (x) { mach[x] = 1; }); if (r.att.TR[0] + r.att.LV[0] > 0) aDays++; });
    m.mach = Object.keys(mach);
    ['TR', 'LV'].forEach(function (a) { [0, 1].forEach(function (k) { var t = 0; raws.forEach(function (r) { t += r.att[a][k]; }); m.att[a][k] = aDays ? Math.round(t / aDays) : 0; }); });
    return m;
  }
  // raws: [{ rd, raw }] of the recorded days of one month (one shift), any order; label 'Dec-2026'
  function monthDash(raws, label) {
    var rs = raws.slice().sort(function (a, b) { return a.rd - b.rd; }).map(function (x) { return x.raw; });
    if (!rs.length) return null;
    var n = rs.filter(function (r) { return r.logN > 0; }).length, cal = isNum(rs[rs.length - 1].rd) ? monthLabel(rs[rs.length - 1].rd) : label;
    return buildDash(monthRaw_(rs, label), { label: label, n: n, of: cal !== label ? cal : '', from: rs[0].rd, to: rs[rs.length - 1].rd }); // of: the plan month has no days of its own
  }
  // The day chain (same rows as selfCheck): over the recorded days given ([{ rd, raw }], one shift, any order), every day
  // starts where the day before ended, per line, for all MOs and for each plan month. Only days next to each other are
  // compared: a supply on a day with no Log in between moves the start of the next recorded day.
  function chainCheck(raws) {
    var rs = raws.slice().sort(function (a, b) { return a.rd - b.rd; }), bad = [], n = 0;
    for (var k = 1; k < rs.length; k++) {
      if (rs[k].rd - rs[k - 1].rd !== 1) continue;
      var a = rs[k - 1].raw, b = rs[k].raw;
      [['all MOs', a.lines, b.lines]].concat(Object.keys(b.byMon || {}).filter(function (lb) { return a.byMon && a.byMon[lb]; }).map(function (lb) { return [lb, a.byMon[lb].lines, b.byMon[lb].lines]; }))
        .forEach(function (sc) { sc[2].forEach(function (L, i) {
          n++;
          if (L.st !== sc[1][i].dn) bad.push(fmtDM(rs[k].rd) + ' line ' + (i + 1) + ' ' + sc[0] + ': starts ' + L.st + ', the day before ended ' + sc[1][i].dn);
        }); });
    }
    return [checkRow('Day chain', bad, 'Done at start of a day = Done at the end of the day before (' + n + ' line-days)')];
  }
  // One row of the consistency check: [check, 'OK' | 'FAIL', what is compared + what is off]. The Rules tab splits the text at '   ·   '.
  function checkRow(name, bad, what) { return [name, bad.length ? 'FAIL' : 'OK', what + (bad.length ? '   ·   ' + bad.length + ' off: ' + bad.slice(0, 5).join(', ') : '')]; }
  function monthLabel(serial) { var a = ymd(serial); return MON[a[1]] + '-' + a[0]; }
  // the plan months of a day's dashboard numbers ('Nov-2026', 'Dec-2026'), newest first: the Dashboard month picker lists them
  function planMonths(raw) { return monthsSort(Object.keys(raw && raw.byMon || {})); }
  function monthsSort(labels) {
    var seen = {}; return labels.filter(function (l) { if (seen[l] || monthValue(l) === null) return false; seen[l] = 1; return true; })
      .sort(function (a, b) { return monthValue(b) - monthValue(a); });
  }

  function logDays(inp, today, max) {
    var seen = {};
    (inp.log || []).forEach(function (r) { var d = r[0]; if (typeof d === 'number' && d > 0 && (!today || d <= today)) seen[Math.floor(d)] = 1; });
    return Object.keys(seen).map(Number).sort(function (a, b) { return b - a; }).slice(0, max || 1e9);
  }
  // reportBook: the report tabs (Daily Report, MO Status, Machine Logs, Dashboard) of every given day x shift, for the
  // Excel file where the reader filters day + shift (Excel has no script to recalculate). Code.gs stacks the blocks.
  // stop(): optional time guard, checked between days.
  var BOOK_SHIFTS = [['Day + Night', 'Shift: Day + Night'], ['Day', 'Shift: Day'], ['Night', 'Shift: Night']];
  var WDAY = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  function reportBook(inp, days, stop) {
    var blocks = [], done = [], x = {};
    for (var k in inp) x[k] = inp[k];
    for (var i = 0; i < days.length; i++) {
      if (stop && i && stop()) break;
      var d = days[i];
      BOOK_SHIFTS.forEach(function (sh) {
        x.rd = d; x.shift = sh[1];
        var o = computeAll(x);
        blocks.push({ day: d, shift: sh[0], title: WDAY[ymd(d)[3]] + ' ' + fmtDMY(d) + '  ·  ' + (sh[0] === 'Day + Night' ? 'WHOLE DAY (DAY + NIGHT)' : sh[0].toUpperCase() + ' SHIFT'),
          dr: o.dr, ms: o.ms, mc: o.mc, dash: o.dash, mtr: o.mtr });
      });
      done.push(d);
    }
    return { blocks: blocks, days: done };
  }
  return { computeAll: computeAll, PLAN: PLAN, fmtDM: fmtDM, logDays: logDays, reportBook: reportBook, monthDash: monthDash, monthLabel: monthLabel, planMonths: planMonths, monthsSort: monthsSort, chainCheck: chainCheck, REGISTRY: REGISTRY, VER: VER, PCS_GID: PCS_GID, DET_GID: DET_GID, SRC_GID: SRC_GID };
})();
if (typeof module !== 'undefined') module.exports = ENG;
