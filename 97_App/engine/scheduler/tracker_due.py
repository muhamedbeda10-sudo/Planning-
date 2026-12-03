# Due dates from Beda's Plan Tracker (weekly FAB plan): per day block, per model row, per assembly Req / Fab.
# Open FAB need = Req - Fab > 0 on that day. Cutting due date = weekly plan (FAB need) date - LEAD_DAYS (Beda 02-12
# 13:28: cutting works the weekly plan 4 days before it, D067; was 1 day, README 2 rule 10); a Friday due becomes Thursday. Generic day headers ("Sat 28 Nov"); the year comes from the plan start date.
import collections, datetime as dt, re

DAY_RE = re.compile(r'^(Sat|Sun|Mon|Tue|Wed|Thu|Fri)[a-z]*\s+(\d{1,2})\s+([A-Za-z]{3})', re.I)
MODEL_RE = re.compile(r'(\d{5})\s*(E\d\dM\d\d)')
MONTHS = {m: i for i, m in enumerate(['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], 1)}
ASSY = ['CF', 'TC', 'TN', 'CB']


def _date(d, mon, ref):
    x = dt.date(ref.year, MONTHS[mon.lower()], int(d))
    if (x - ref).days > 180: x = x.replace(year=ref.year - 1)
    if (ref - x).days > 180: x = x.replace(year=ref.year + 1)
    return x


LEAD_DAYS = 4          # D067 default; sched_params.json 'lead_days' overrides


def cut_due(need_date, lead=LEAD_DAYS):
    d = need_date - dt.timedelta(days=lead)
    return d - dt.timedelta(days=1) if d.weekday() == 4 else d       # Friday off -> Thursday


def read_tracker(path, ref_date):
    """-> need {(model, assy): [(fab_need_date, units), ...] sorted}, so {model: set of SO}, rows read."""
    import openpyxl
    ws = openpyxl.load_workbook(open(path, 'rb'), data_only=True).active
    day, need, so, rows = None, collections.defaultdict(lambda: collections.defaultdict(int)), collections.defaultdict(set), 0
    for r in ws.iter_rows(values_only=True):
        r = list(r) + [None] * 16
        m = DAY_RE.match(str(r[0]).strip()) if isinstance(r[0], str) else None
        if m: day = _date(m.group(2), m.group(3), ref_date)
        cells = [str(x) if x is not None else '' for x in r[:4]]
        mi = [i for i, c in enumerate(cells[:3]) if MODEL_RE.match(c.strip())]
        if not mi or day is None: continue
        mm = MODEL_RE.match(cells[mi[0]].strip()); model = mm.group(1) + mm.group(2)
        s = [c.strip() for c in cells if re.match(r'^S\d{4,}', c.strip())]
        if s: so[model].add(s[0])
        rows += 1
        for k, a in enumerate(ASSY):
            req, fab = r[7 + 2 * k], r[8 + 2 * k]
            req = req if isinstance(req, (int, float)) else 0; fab = fab if isinstance(fab, (int, float)) else 0
            if req - fab > 0: need[(model, a)][day] += int(req - fab)
    return {k: sorted(v.items()) for k, v in need.items()}, dict(so), rows


def unit_dues(need, model, assy, n_open, lead=LEAD_DAYS):
    """Cutting due date of each of the n_open units of (model, assy): earliest open FAB needs first (Medium: units
    already cut but not yet fabricated are not known, so the earliest needs are kept = the safe side). Units beyond the
    tracker's open need get None (no date)."""
    out = []
    for d, u in need.get((model, assy), []):
        out += [cut_due(d, lead)] * u
    out = out[:n_open]
    return out + [None] * (n_open - len(out))
