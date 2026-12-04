# No-nesting / quantities-only mode for the ONE build (coordinator 02-12; Beda 02-12: "no nesting now", "plan by quantities").
# Runs an UNCHANGED script of 99_Scripts/tx/plan_build/plan with these switches, until the writer thread adds them (D062):
#   - nesting.build -> no blocks, no pull-ahead; issue = ceil(net sheets) per day + machine + material + thk + size (Calc!H)
#   - nesting.add_to_workbook -> no expected-nesting tabs, no Nesting / Remnants sheets
#   - tracker.need -> {}; tracker.sets_by_day -> sets_plan.csv (complete sets from the demand file: blank = already finished,
#     nested remainders, see make_demand.py)
#   - build_xlsx3: day labels for the days of sched.json (W48 labels hard-coded) and titles fixed at save
#   - release_check2: W48 constants replaced (see SUB below); Bodor hours are information only (quantities only)
# Usage (cwd = the _run/plan working copy):  python nonest.py <script.py> [args]
import os, sys, json, runpy, pandas as pd, openpyxl
sys.path.insert(0, os.getcwd())
import nesting, tracker

PULL_COLS = ['to_day', 'from_day', 'machine', 'material', 'thk_mm', 'sheet', 'model', 'so', 'mo', 'assy', 'part', 'pieces', 'sheets', 'priority', 'rid_from', 'rid_to']


def build(L, pull=False, days=None):
    W = L[(L.qty > 0) & (L.day.isin(days) if days is not None else True)].copy().reset_index(drop=True)      # D118: days = the days made
    W['pull_from'] = ''; W['rid'] = range(len(W))
    for c in ('qty', 'units', 'rid'): W[c] = W[c].astype(int)
    return [], W, pd.DataFrame(columns=PULL_COLS)


def add_to_workbook(wb, blocks, *a, **k):
    wb.create_sheet('Nesting'); wb.create_sheet('Remnants')      # build_xlsx3 orders these by name; removed again at save
    return {}


_SP = pd.read_csv('sets_plan.csv')


def sets_by_day(S, nd=None):
    """Complete sets per (model, day) from the demand file (make_demand.py), for the days of S."""
    x = _SP[_SP.day.isin(list(S))]
    return x[['model', 'day', 'sets']].reset_index(drop=True)


NEST = os.environ.get('NEST', '0') == '1'      # Beda 02-12 10:06: nesting with the OLD rectangle engine (MaxRects), not Sparrow
if NEST: nesting.ENGINE = 'maxrects'
else: nesting.build = build; nesting.add_to_workbook = add_to_workbook; nesting.ENGINE = 'off'
tracker.need = lambda: {}; tracker.sets_by_day = sets_by_day

DAYTXT = os.environ.get('PLAN_DAYTXT', 'Thu 03-Dec-2026'); ISSUE = os.environ.get('PLAN_ISSUE', '02-Dec-2026')
_save = openpyxl.Workbook.save


def _day_summary(wb):
    """Beda 02-12 10:34: beside the 'Sheets to issue' table of every day, a summary per model of what that day finishes:
    complete sets (Data_Sets) and, Beda 02-12 10:46, complete assemblies per model (TN / CB / TC / CF units of the day,
    Data_Units) instead of Bodor pieces. Stays inside columns A:K (D050). Formulas follow the BOM filter."""
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    if 'Data_Bodor' not in wb.sheetnames: return
    DB, DS = wb['Data_Bodor'], wb['Data_Sets']
    nB, nS = DB.max_row, DS.max_row
    hb = [c.value for c in DB[1]]; hs = [c.value for c in DS[1]]
    from openpyxl.utils import get_column_letter as CLm
    cB = {k: CLm(hb.index(k) + 1) for k in ('Day', 'Model (BOM)', 'Qty (pcs)', 'Show')}
    cS = {k: CLm(hs.index(k) + 1) for k in ('Day', 'Model (BOM)', 'Sets', 'Show')}
    DU = wb['Data_Units']; nU = DU.max_row; hu = [c.value for c in DU[1]]
    cU = {k: CLm(hu.index(k) + 1) for k in ('Day', 'Model (BOM)', 'Assy', 'Units', 'Show')}
    ASSY = {'TN': 'Tank', 'CB': 'Cable box', 'TC': 'Top cover', 'CF': 'Core frame'}   # tx_assemblies.csv names; Beda's order
    sets = {}
    for r in DS.iter_rows(min_row=2, values_only=True): sets[(r[0], r[1])] = sets.get((r[0], r[1]), 0) + (r[2] or 0)
    pcs = {}
    for r in DB.iter_rows(min_row=2, values_only=True): pcs[(r[hb.index('Day')], r[hb.index('Model (BOM)')])] = pcs.get((r[hb.index('Day')], r[hb.index('Model (BOM)')]), 0) + (r[hb.index('Qty (pcs)')] or 0)
    thin = Side(style='thin', color='BFBFBF'); BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
    HF = Font(name='Arial', bold=True, color='FFFFFF', size=10); HDR = PatternFill('solid', fgColor='1F3864'); TOT = PatternFill('solid', fgColor='FFF2CC')
    S = json.load(open('sched.json'))
    for d in S:
        if d not in wb.sheetnames: continue
        w = wb[d]
        hr = next(r for r in range(1, 40) if w.cell(r, 2).value == 'Machine')          # header row of the issue table
        tr = next(r for r in range(hr + 1, hr + 200) if w.cell(r, 2).value == 'Total')
        models = sorted({m for (dd, m) in pcs if dd == d} | {m for (dd, m) in sets if dd == d}, key=lambda m: (-sets.get((d, m), 0), m))
        if len(models) > tr - hr: models = models[:tr - hr]      # never write into the Bodor section below (all models fit in practice)
        w.column_dimensions['I'].width = 13
        w.cell(hr - 1, 9, 'Finished today').font = Font(name='Arial', bold=True, size=11)
        w.cell(hr - 1, 11, 'TN tank · CB cable box · TC top cover · CF core frame').font = Font(name='Arial', italic=True, size=8)
        for j, t in enumerate(['Model (BOM)', 'Complete sets', 'Complete assemblies (units)'], 9):
            c = w.cell(hr, j, t); c.font = HF; c.fill = HDR; c.border = BOX; c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

        def units(a, mref):
            """Complete assemblies a of the day (Data_Units, BOM filter); mref = model cell, None = all models."""
            m_ = f',Data_Units!${cU["Model (BOM)"]}$2:${cU["Model (BOM)"]}${nU},{mref}' if mref else ''
            return (f'SUMIFS(Data_Units!${cU["Units"]}$2:${cU["Units"]}${nU},Data_Units!${cU["Day"]}$2:${cU["Day"]}${nU},"{d}"{m_},'
                    f'Data_Units!${cU["Assy"]}$2:${cU["Assy"]}${nU},"{a}",Data_Units!${cU["Show"]}$2:${cU["Show"]}${nU},1)')

        def text(mref):      # Beda 02-12 10:46: how many tanks, cable boxes, ... come out complete (only assemblies > 0)
            return '=MID(' + '&'.join(f'IF({units(a, mref)}>0,"  ·  {a} "&{units(a, mref)},"")' for a in ASSY) + ',6,200)'
        r = hr + 1
        for m in models:
            w.cell(r, 9, m)
            w.cell(r, 10, f'=SUMIFS(Data_Sets!${cS["Sets"]}$2:${cS["Sets"]}${nS},Data_Sets!${cS["Day"]}$2:${cS["Day"]}${nS},"{d}",Data_Sets!${cS["Model (BOM)"]}$2:${cS["Model (BOM)"]}${nS},I{r},Data_Sets!${cS["Show"]}$2:${cS["Show"]}${nS},1)')
            w.cell(r, 11, text(f'I{r}'))
            for j in (9, 10, 11):
                c = w.cell(r, j); c.border = BOX; c.font = Font(name='Arial', size=10); c.alignment = Alignment(horizontal='center', vertical='center')
                if j == 10: c.number_format = '0;-0;"-"'
            r += 1
        w.cell(r, 9, 'Total'); w.cell(r, 10, f'=SUM(J{hr + 1}:J{r - 1})'); w.cell(r, 11, text(None))
        for j in (9, 10, 11):
            c = w.cell(r, j); c.border = BOX; c.fill = TOT; c.font = Font(name='Arial', bold=True, size=10); c.alignment = Alignment(horizontal='center')
            if j == 10: c.number_format = '0'


def save(self, fn):
    if os.path.basename(str(fn)) == 'raw_plan.xlsx':
        for n in (() if NEST else ('Nesting', 'Remnants')):
            if n in self.sheetnames: del self[n]
        for ws in self.worksheets:
            for ref in ('A1', 'A2', 'A3'):
                v = ws[ref].value
                if isinstance(v, str) and not v.startswith('='):
                    ws[ref].value = (v.replace('WEEK 48', DAYTXT.upper()).replace('Issue date: 01-Dec-2026', f'Issue date: {ISSUE}')
                                      .replace('Tue 01-Dec-2026 to Thu 03-Dec-2026', DAYTXT))
        _day_summary(self)
        if 'Build info' in self.sheetnames:
            bi = self['Build info']
            for r in range(4, bi.max_row + 1):
                k = str(bi.cell(r, 1).value or '')
                if k.startswith(('Nesting engine', 'True-shape', 'Sparrow', 'spyrrow')): bi.cell(r, 2).value = ('maxrects (old rectangle engine, Beda 02-12)' if NEST and k.startswith('Nesting engine') else ('-' if NEST else 'off (Beda 02-12: no nesting in this plan)'))
            r = bi.max_row + 1
            bi.cell(r, 1, 'Mode'); bi.cell(r, 2, 'quantities only (no Bodor hours limit, no balance); ' + ('nesting = old rectangle engine (MaxRects), no pull-ahead' if NEST else 'no nesting') + '; sets from the demand file')
    _save(self, fn)


openpyxl.Workbook.save = save


def run_sub(script, SUB):
    """Exact text replacements (each must match exactly once, else stop), then run the script."""
    src = open(script, encoding='utf-8').read()
    for a, b in SUB:
        n = src.count(a)
        if n != 1: sys.exit(f'nonest: {script} text not found exactly once ({n}): {a!r}')
        src = src.replace(a, b)
    exec(compile(src, script, 'exec'), {'__name__': '__main__', '__file__': os.path.abspath(script)})


script = sys.argv[1]; sys.argv = sys.argv[1:]
S_ = json.load(open('sched.json')); UNITS_ = sum(u['units'] for v in S_.values() for u in v)
if os.path.basename(script) == 'build_xlsx3.py':
    run_sub(script, [("DL = {'Tue 01-Dec': 'Tue 01-Dec-2026', 'Wed 02-Dec': 'Wed 02-Dec-2026', 'Thu 03-Dec': 'Thu 03-Dec-2026'}",
                      "DL = {d: d.split()[1] + ' ' + d.split()[0] + '-2026' for d in CTX}")])              # day labels of this plan (D118: of every day of its week)
elif os.path.basename(script) == 'release_check2.py':
    NA = [] if NEST else [
        ('if os.path.exists(NP):\n', 'if False:\n'),                                         # item 9: no nesting -> nested = planned N/A
        ("else: res[9].append(('nest_placements.csv missing', NP))", "else: info.append(('Item 9 nested pieces = planned pieces: N/A (no nesting in this plan)', ''))"),
        ('if os.path.exists(NP) and os.path.exists(NB):', 'if False:'),                      # item 11: no nest drawing
        ("else: res[11].append(('nest csv missing', NP, NB))", "else: info.append(('Item 11 nest drawing / remnants: N/A (no nesting in this plan, Beda 02-12)', ''))"),
        ("11: 'Nest drawing:", "11: 'N/A in this plan (no nesting, Beda 02-12) - Nest drawing:"),
    ]
    run_sub(script, [
        ('EXPECTED_UNITS = 396', f'EXPECTED_UNITS = {UNITS_}'),                              # demand units, not the W48 tracker
        ('SETS_PER_DAY = 30; BODOR_H = 22', 'SETS_PER_DAY = 30; BODOR_H = float("inf")'),   # quantities only: hours = information
        ("if U['SET'][2 + k] != SETS_PER_DAY:", "if U['SET'][2 + k] != min(SETS_PER_DAY, int(SETS.sets.sum()) - SETS_PER_DAY * k):"),   # last day = what is left
        ('mrow.get(m, [None] * 7)[6]', 'mrow.get(m, [None] * 99)[3 + len(DAYS)]'),          # status column for any number of days
        ('30 sets/day; Bodor <= 22 h/machine;', 'day sets = schedule; units per assembly <= day limit (D074); Bodor hours = information (Capacity tab);'),   # audit 03-12: the label said a 22 h limit that is not checked
    ] + NA)
else:
    runpy.run_path(script, run_name='__main__')

