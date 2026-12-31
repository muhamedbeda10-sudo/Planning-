# Beda's weekly plan workbook ("WEEK - 49 PLAN.xlsx", S014) as demand + due dates for the scheduler (D068).
# Sheet layout (WEEK-31 .. WEEK-49): row with "OVEN LOADING DATE" = day numbers of the week, 4 columns per day in the
# order CF, TC, TN, CB; data rows: BOM, SO, MO, kVA, KV, total qty, per-day quantities, REMARKS.
# Rules (D068, Beda 02-12 13:33 "تمام ابنى كدا"):
#   1 every day cell > 0 -> one order (model, SO, MO) with those units, cutting due = oven loading date - lead days (D067)
#   2 a balance carried from an earlier week (remark "<n> CF, TN & TC BLNC FRM WEEK-47") -> one order with the remark's
#     quantities and assemblies, cutting due = (last oven day of that week) - lead days, so the oldest balances go first
#   3 a row with no day quantity and no balance remark is NOT planned this week (listed as 'undated'); Medium
#   4 a model not in tx_models.csv cannot be planned (no parts) -> listed as 'not_in_library' (tx_gaps rows); so is an order
#     row whose BOM is no model id at all (#257)
#     The BOM and SO cells merged over several MO rows (WEEK-52: 12006E19M15, four MOs) are read on each of them; a row
#     with an MO and a quantity and no BOM of its own is named in a warning, never dropped unseen
#     What the rows read add up to is held against the sheet's own Total row; units it has and the rows do not are the first warning
#   5 a remark may carry several balances (a repeated MO's remarks joined): each is an order, and a warning says so (#257)
# Pure reader: no library writes. Deterministic (file order).
import datetime as dt, re
from tracker_due import cut_due, LEAD_DAYS

ASSY = ['CF', 'TC', 'TN', 'CB']
WEEK_RE = re.compile(r'(?:WEEK|WK)\s*-?\s*(\d{1,2})', re.I)
BAL_RE = re.compile(r'\bB\s*A?\s*L|\bFRO?M\s+(?:WEEK|WK)', re.I)   # BALANCE / BLNCE / BLNC / BAL, or '11 CF FRM WEEK-48'
TOK_RE = re.compile(r'(\d+)|(CF|TN|TC|CB)|(?<![A-Z])(F)(?![A-Z])')


def _txt(v):
    return str(v).replace('\xa0', ' ').strip() if v is not None else ''


TOTAL_RE = re.compile(r'(?:GRAND\s+)?TOTAL\b', re.I)
DATE_RE = re.compile(r'(\d{1,2})/(\d{1,2})/(\d{4})')


def sheet_start(ws, rows=15):
    """the week's first date (dd/mm/yyyy above the day row), or None."""
    for r in ws.iter_rows(max_row=rows, max_col=40, values_only=True):
        for c in r:
            if isinstance(c, (dt.date, dt.datetime)):
                return c.date() if isinstance(c, dt.datetime) else c
            m = DATE_RE.search(_txt(c))
            if m:
                try: return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
                except ValueError: continue
    return None


def week_sheets(wb):
    """WEEK-nn sheet names, newest first: by the week's own start date (WEEK-01 of a new year is newer than WEEK-52,
    audit 03-12), then by the week number when a sheet has no date."""
    wk = []
    for n in wb.sheetnames:
        m = re.fullmatch(r'\s*WEEK\s*-\s*(\d+)\s*', n, re.I)
        if m:
            wk.append((sheet_start(wb[n]) or dt.date.min, int(m.group(1)), n))
    return [n for _, _, n in sorted(wk, reverse=True)]


def find_sheet(wb, sheet=None):
    """the requested sheet, else the newest WEEK-nn sheet (by its dates)."""
    if sheet:
        return wb[sheet]
    names = week_sheets(wb)
    if not names:
        raise ValueError('No WEEK-nn sheet in the weekly plan file')
    return wb[names[0]]


def balance_oven(wb, wk, weekno, first, last_oven):
    """last oven day of the earlier week a balance comes from: from that week's own sheet in the workbook (its start date +
    the same offset as this week), else by whole weeks back (ISO weeks across the year end)."""
    n = next((x for x in wb.sheetnames if re.fullmatch(rf'\s*WEEK\s*-\s*0*{int(wk)}\s*', x, re.I)), None)
    st = sheet_start(wb[n]) if n else None
    if st and st < first:
        return st + (last_oven - first)
    return last_oven - dt.timedelta(days=7 * weeks_back(weekno, wk, first.year))


def weeks_back(weekno, wk, year):
    """whole weeks from week wk back to this sheet's week weekno, across a year end (week 52/53 -> week 1)."""
    if wk <= weekno:
        return weekno - wk
    return weekno + dt.date(year - 1, 12, 28).isocalendar()[1] - wk


def is_weekly_plan(path):
    try:
        import openpyxl
        wb = openpyxl.load_workbook(open(path, 'rb'), read_only=True, data_only=True)
        find_sheet(wb); return True
    except Exception:
        return False


def merged_down(ws, cols=2):
    """{(row, column) from 0: value} of the cells under the top one of a merged range in the first cols columns (BOM, SO):
    Excel keeps the value in the top cell alone."""
    return {(r - 1, c - 1): ws.cell(m.min_row, m.min_col).value for m in ws.merged_cells.ranges if m.max_col <= cols
            for r in range(m.min_row, m.max_row + 1) for c in range(m.min_col, m.max_col + 1)}


def parse_balances(remark):
    """every balance a remark carries, each its quantities before its marker and the week after it (#257: a repeated MO's
    remarks come joined, '26 CF BLNC FRM WEEK-47 · 10 TN BLNC FRM WEEK-48'):
    '26 CF, 7-TN & TC BLNC FRM WEEK-48' -> [({'CF': 26, 'TN': 7, 'TC': 7}, 48)]; no balance -> []."""
    r = _txt(remark).upper()
    out, at = [], 0
    while (m := BAL_RE.search(r, at)):
        wk = WEEK_RE.search(r, m.start())
        q, n = {}, None
        for num, a, f in TOK_RE.findall(r[at:m.start()]):
            if num: n = int(num)
            elif n is not None: q[a or 'CF'] = n            # a lone "F" = CF (typo in the sheet)
        if q: out.append((q, int(wk.group(1)) if wk else None))
        at = wk.end() if wk else len(r)
    return out


def read_weekly_plan(path, models=None, lead=LEAD_DAYS, sheet=None):
    """-> dict(orders, week, oven_days, undated, not_in_library, warnings). models = library model ids (None = no check)."""
    import openpyxl
    wb = openpyxl.load_workbook(open(path, 'rb'), data_only=True)
    ws = find_sheet(wb, sheet)
    R = [list(r) + [None] * 40 for r in ws.iter_rows(values_only=True)]
    hdr = next((i for i, r in enumerate(R) if any(_txt(c).upper().startswith('OVEN LOADING') for c in r[:40])), None)
    if hdr is None:
        raise ValueError(f'{ws.title}: no "OVEN LOADING DATE" row')
    rng = next((m for r in R[:hdr] for c in r[:40] for m in [re.search(r'(\d{1,2})/(\d{1,2})/(\d{4})', _txt(c))] if m), None)
    if rng is None:
        raise ValueError(f'{ws.title}: no week date range (dd/mm/yyyy TO dd/mm/yyyy) above the day row')
    first = dt.date(int(rng.group(3)), int(rng.group(2)), int(rng.group(1)))
    days = []                                                        # (column of CF, oven date)
    for c, v in enumerate(R[hdr][:40]):
        if isinstance(v, (int, float)) and 1 <= v <= 31:
            d = first.replace(day=int(v)) if v >= first.day else (first.replace(day=1) + dt.timedelta(days=32)).replace(day=int(v))
            days.append((c, d))
    if not days:
        raise ValueError(f'{ws.title}: no day numbers in the OVEN LOADING DATE row')
    sub = next((i for i in range(hdr + 1, hdr + 3) if _txt(R[i][days[0][0]]).upper() in ASSY), None)
    order = [_txt(R[sub][days[0][0] + k]).upper() for k in range(4)] if sub is not None else ASSY
    if sorted(order) != sorted(ASSY):
        raise ValueError(f'{ws.title}: day columns are not CF / TC / TN / CB ({order})')
    rem_col = next((c for r in R[:hdr + 1] for c, v in enumerate(r[:40]) if _txt(v).upper().startswith('REMARK')), None)
    weekno = int(re.search(r'(\d+)', ws.title).group(1))
    last_oven = max(d for _, d in days)
    out = dict(sheet=ws.title, sheets=week_sheets(wb), week=weekno, oven_days=[str(d) for _, d in days], orders=[], undated=[], not_in_library=[], warnings=[])
    model_re = re.compile(r'^\d{5}E\d\dM\d\d$')
    merged = merged_down(ws)
    num = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0
    counts = lambda r: [num(r[5])] + [sum(num(r[c + k]) for c, _ in days) for k in range(4)]        # the row's units, then its day cells per assembly
    read, told = [0] * 5, None                                       # of the rows read, and the sheet's own Total row
    for i in range((sub if sub is not None else hdr) + 1, len(R)):
        r = R[i]; mo, total = _txt(r[2]), r[5]
        m, so = (_txt(merged.get((i, c), r[c]) if mo else r[c]) for c in (0, 1))        # a merge that runs on over a row with no MO (blank, total) fills nothing there
        if not m and mo and isinstance(total, (int, float)) and total > 0:
            out['warnings'].append(f'row {i + 1} {mo}: {int(total)} units left out, the row has no BOM')
        if (not m and not mo) or any(TOTAL_RE.match(_txt(c)) for c in r[:5]):
            if num(total) > (told or [0])[0] and days[0][0] > 5: told = counts(r)       # WEEK-31's older layout has no units column there
            continue                                                 # a blank row or the Total row
        if not m or not (model_re.match(m) or mo):
            continue                                                 # a title row (no MO), or a row with no BOM
        read = [a + b for a, b in zip(read, counts(r))]
        remark = _txt(r[rem_col]) if rem_col is not None else ''
        base = dict(model=m, so=so, mo=mo, row=i + 1, remark=remark, total=total)
        # #257: an order row whose BOM is no library model id (US05-S134M12) is listed, never dropped unseen
        if not model_re.match(m) or (models is not None and m not in models):
            out['not_in_library'].append(base); continue
        per_assy = {a: 0 for a in ASSY}; got = False
        for c, d in days:
            op = {}
            for k, a in enumerate(order):
                v = r[c + k]
                if isinstance(v, (int, float)) and v > 0:
                    if float(v) != int(v): out['warnings'].append(f'row {i + 1} {m}: {a} {v} not a whole number (rounded down)')
                    op[a] = int(v); per_assy[a] += int(v)
            if op:
                got = True
                out['orders'].append(dict(base, open=op, due_given=cut_due(d, lead), oven=str(d), kind='day', src='weekly plan'))
        bals = parse_balances(remark)
        for bal, wk in bals:
            wk = wk or (weekno - 1 if weekno > 1 else dt.date(first.year - 1, 12, 28).isocalendar()[1])
            oven = balance_oven(wb, wk, weekno, first, last_oven)
            out['orders'].append(dict(base, open=bal, due_given=cut_due(oven, lead), oven=str(oven), kind=f'balance wk{wk}', src='weekly plan'))
            for a, n in bal.items(): per_assy[a] += n
        if len(bals) > 1:
            out['warnings'].append(f'row {i + 1} {m} {mo}: {len(bals)} balances in the remark, each planned: ' +
                                   '; '.join(f"{', '.join(f'{n} {a}' for a, n in q.items())} from week {wk or '?'}" for q, wk in bals))
        if not bals and not got:
            out['undated'].append(base)
        if isinstance(total, (int, float)) and max(per_assy.values()) > total:
            out['warnings'].append(f'row {i + 1} {m} {mo}: planned {per_assy} more than the row total {int(total)}')
        if remark and not bals and BAL_RE.search(remark):
            out['warnings'].append(f'row {i + 1} {m}: balance remark not understood: {remark!r}')
    off = [(f'{a} {t:g} in the sheet, {n:g} read', t > n) for a, t, n in zip(['units', *order], told or read, read) if round(t - n, 6)]
    if any(less for _, less in off):         # first of all: an order lost on the way must be seen before the plan is built
        out['warnings'].insert(0, f"The rows read do not add up to {ws.title}'s Total row: {'; '.join(x for x, _ in off)}")
    elif off:                                # every row is read and the sheet's own sum leaves some out
        out['warnings'].append(f"{ws.title}'s Total row leaves rows out: {'; '.join(x for x, _ in off)}")
    if told is None: out['warnings'].append(f'{ws.title} has no Total row with figures to hold the rows against')
    return out


def as_demand_rows(wp):
    """one row per (model, SO): open units per assembly (the runner's input/pLAN 1.xlsx view of the weekly plan)."""
    agg = {}
    for o in wp['orders']:
        k = (o['model'], o['so'])
        a = agg.setdefault(k, {x: 0 for x in ASSY})
        for x, n in o['open'].items(): a[x] += n
    return [dict(Bom=m, SO=so, **{x: (v[x] or None) for x in ASSY}) for (m, so), v in agg.items()]


if __name__ == '__main__':          # quick look: python weekly_plan.py <file> [lead]
    import sys, json
    w = read_weekly_plan(sys.argv[1], lead=int(sys.argv[2]) if len(sys.argv) > 2 else LEAD_DAYS)
    print(json.dumps({k: v for k, v in w.items() if k != 'orders'}, indent=1, default=str, ensure_ascii=False))
    for o in w['orders']:
        print(o['row'], o['model'], o['mo'], o['kind'], o['oven'], '-> cut due', o['due_given'], o['open'])
