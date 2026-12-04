"""Production-Control (the main app) as the ONE source of machines and of the week's demand (D085-D087, Beda 03-12:
one integrated app, no duplicated data). The planner reads; it never writes there.

  GET {ATC_APP_URL}/api/planning/machines     Plant setup machines: [{planCode, name, dept, center, thkMinMm, thkMaxMm,
                                              lines: ["TR","LV"], active}] (planCode = the library's machine_id)
  GET {ATC_APP_URL}/api/planning/weekly-plan  the week's plan: per MO/model the CF/TC/TN/CB units per oven loading day,
                                              plus the balances carried from earlier weeks (shape in weekly_workbook)
  GET {ATC_APP_URL}/api/planning/actuals?plan=<id>&plan=<id>   the complete units each plan's own machine records make:
                                              {plans: {<id>: {onMachines, units: [{order, assy, complete, ...}]}}} (spec #124)

Both with the header X-Planning-Key = env PLANNING_SHARED_KEY. ATC_APP_URL defaults to http://127.0.0.1:3000 (both
apps on one machine / one server). Without the key the main app is 'not connected' and the planner works alone on its
library files (machines.csv, uploaded weekly plan files): the same fallback as before the merge.
Short timeout + a small cache: a page never waits long on the main app, and a failed call is reported, never hidden."""
import datetime as dt, hashlib, hmac, json, os, threading, time, urllib.error, urllib.parse, urllib.request

TIMEOUT = 5
TTL = 30                     # seconds a good answer is reused (Beda edits Plant setup rarely; a build reads it once)
_CACHE, _LOCK = {}, threading.Lock()
_LAST = dict(ok=None, error=None, at=None)


def base_url():
    return (os.environ.get('ATC_APP_URL') or 'http://127.0.0.1:3000').rstrip('/')


def key():
    return (os.environ.get('PLANNING_SHARED_KEY') or '').strip()      # as Production Control reads it (trimmed)


def public_url():
    """where a person's browser reaches Production Control (ATC_PUBLIC_URL; else ATC_APP_URL, the same machine)"""
    return (os.environ.get('ATC_PUBLIC_URL') or base_url()).rstrip('/')


def configured():
    return bool(key())


def key_ok(given):
    """a call from the main app carries the same shared key (constant-time compare); no key set = nobody matches"""
    k = key()
    return bool(k) and bool(given) and hmac.compare_digest(str(given).strip().encode('utf-8'), k.encode('utf-8'))


def status():
    return dict(configured=configured(), url=base_url() if configured() else None, ok=_LAST['ok'], error=_LAST['error'], checked=_LAST['at'])


def _get(path, fresh=False):
    """JSON from the main app, or raises RuntimeError with a plain reason. Not configured -> None."""
    if not configured():
        return None
    now = time.time()
    with _LOCK:
        hit = _CACHE.get(path)
        if hit and not fresh and now - hit[0] < TTL:
            return hit[1]
    req = urllib.request.Request(base_url() + path, headers={'X-Planning-Key': key(), 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        err = f'Production Control answered {e.code} on {path}' + (' (check PLANNING_SHARED_KEY on both apps)' if e.code in (401, 403) else '')
        _note(False, err); raise RuntimeError(err)
    except (urllib.error.URLError, OSError, ValueError) as e:
        err = f'Production Control not reachable at {base_url()} ({getattr(e, "reason", e)})'
        _note(False, err); raise RuntimeError(err)
    _note(True, None)
    with _LOCK:
        _CACHE[path] = (now, data)
    return data


def plan_units(plan_ids):
    """the complete units of these accepted plans on the machines in Production Control, in one call (always fresh:
    the floor records move) -> {plan_id: {onMachines, units: [{order, assy, complete, ...}]}}; None when not connected"""
    got = _get('/api/planning/actuals?' + urllib.parse.urlencode([('plan', p) for p in plan_ids]), fresh=True)
    return None if got is None else got.get('plans') or {}


def _note(ok, err):
    _LAST.update(ok=ok, error=err, at=dt.datetime.now().isoformat(timespec='seconds'))


# ---------------- machines (D085) ----------------
IDENTITY = ('machine_name', 'section', 'type', 'thickness_range_mm', 'lines', 'active')   # Plant setup owns these


def _thk(lo, hi):
    f = lambda v: ('%g' % float(v)) if isinstance(v, (int, float)) else ''
    lo, hi = f(lo), f(hi)
    return f'{lo}-{hi}' if lo and hi else (f'>={lo}' if lo else (f'<={hi}' if hi else ''))


def machines():
    """{planCode: identity row} from Plant setup, or None when not connected. Raises RuntimeError when it fails."""
    data = _get('/api/planning/machines')
    if data is None:
        return None
    rows = data.get('machines', data) if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise RuntimeError('Production Control machines: not a list')
    out = {}
    for m in rows:
        code = str((m or {}).get('planCode') or '').strip()
        if not code:
            continue                       # a machine the plan does not put work on (no library id)
        out[code] = dict(machine_id=code, machine_name=str(m.get('name') or ''), section=str(m.get('dept') or ''),
                         type=str(m.get('center') or ''), thickness_range_mm=_thk(m.get('thkMinMm'), m.get('thkMaxMm')),
                         lines=','.join(m.get('lines') or []) if isinstance(m.get('lines'), list) else str(m.get('lines') or ''),
                         active='yes' if m.get('active', True) else 'no')
    return out


def merge_machines(csv_rows):
    """the machine list = Plant setup (identity, active); machines.csv adds only the capacity columns (hours, rates).
    -> (rows, source, notes). Not connected / failed -> the library rows as they are (source 'library')."""
    try:
        pc = machines()
    except RuntimeError as e:
        return [dict(r, source='library') for r in csv_rows], 'library', [f'{e}; machines shown from the library file']
    if not pc:
        note = [] if pc is None else ['Plant setup has no machine with a planning code yet; machines shown from the library file']
        return [dict(r, source='library') for r in csv_rows], 'library', note
    lib = {r.get('machine_id'): r for r in csv_rows}
    rows, notes = [], []
    for code, ident in pc.items():
        base = lib.get(code)
        row = dict(base or {k: '' for k in (csv_rows[0].keys() if csv_rows else ())})
        row.update(ident, source='Production Control')
        if base is None:
            notes.append(f'{code}: in Plant setup but no capacity in the library (machines.csv)')
        rows.append(row)
    left = sorted(set(lib) - set(pc))
    if left:
        notes.append('Not in Plant setup, left out: ' + ', '.join(left))
    return rows, 'Production Control', notes


# ---------------- weekly plan (D087) ----------------
ASSY = ('CF', 'TC', 'TN', 'CB')


def weekly_plan(fresh=True):
    return _get('/api/planning/weekly-plan', fresh=fresh)


def _date(v):
    return dt.date.fromisoformat(str(v)[:10])


def _qty(v):
    try:
        n = float(v)
    except (TypeError, ValueError):
        return 0
    return int(n) if n > 0 else 0


def weekly_workbook(wp, path):
    """write the main app's weekly plan as the WEEK-nn workbook the engine already reads (weekly_plan.py, D068), so the
    plan keeps ONE demand reader and a plan's input stays a file in its snapshot (same inputs = same plan).
    wp = {week, start, end, ovenDays: [ISO], rows: [{model, so, mo, kva, kv, total,
          days: {ISO: {CF, TC, TN, CB}}, balance: {CF, TC, TN, CB, fromWeek} | null, remark}]}"""
    import openpyxl
    week = int(wp['week'])
    days = sorted({_date(d) for d in (wp.get('ovenDays') or [])} | {_date(d) for r in wp.get('rows') or [] for d in (r.get('days') or {})})
    if not days:
        raise ValueError('The weekly plan from Production Control has no oven loading days')
    start = _date(wp.get('start') or days[0])
    end = _date(wp.get('end') or days[-1])
    if days[0] < start or (days[-1] - start).days > 27:
        raise ValueError(f'Oven days {days[0]}..{days[-1]} are outside the week {start}..{end}')
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f'WEEK-{week:02d}'
    ncol = 6 + 4 * len(days)
    # the layout weekly_plan.py reads: the date range above, then the "OVEN LOADING DATE" row with the day number in
    # each day's CF column (+ REMARKS), then CF / TC / TN / CB under each day, then one row per model + MO
    ws.append([f'WEEK-{week:02d} PLAN (from Production Control)', None, f'{start:%d/%m/%Y} TO {end:%d/%m/%Y}'])
    ws.append(['OVEN LOADING DATE'] + [None] * 5 + [d.day if k == 0 else None for d in days for k in range(4)] + ['REMARKS'])
    ws.append(['BOM', 'SO', 'MO', 'KVA', 'KV', 'TOTAL QTY'] + [a for _ in days for a in ASSY] + [None])
    n = 0
    for r in sorted(wp.get('rows') or [], key=lambda x: (str(x.get('model')), str(x.get('mo') or ''), str(x.get('so') or ''))):
        cells = [str(r.get('model') or '').strip(), str(r.get('so') or ''), str(r.get('mo') or ''), r.get('kva'), r.get('kv'), r.get('total')]
        dmap = {str(_date(k)): v or {} for k, v in (r.get('days') or {}).items()}
        for d in days:
            q = dmap.get(str(d), {})
            cells += [_qty(q.get(a)) or None for a in ASSY]
        cells.append(_remark(r))
        assert len(cells) == ncol + 1
        ws.append(cells); n += 1
    wb.properties.creator = 'Production Control'
    wb.properties.created = wb.properties.modified = dt.datetime(2000, 1, 1)
    wb.save(path)
    return n


def _remark(r):
    """a carried balance as the remark the reader parses: '26 CF, 7 TN, 7 TC BLNC FRM WEEK-48'"""
    b = r.get('balance') or {}
    parts = [f'{_qty(b.get(a))} {a}' for a in ASSY if _qty(b.get(a))]
    if parts:
        wk = b.get('fromWeek')
        return ', '.join(parts) + ' BLNC FRM WEEK-' + (f'{int(wk):02d}' if wk else '')
    rem = str(r.get('remark') or '').strip()
    return rem or None


def canonical_sha(wp):
    return hashlib.sha1(json.dumps(wp, sort_keys=True, ensure_ascii=False, default=str).encode('utf-8')).hexdigest()[:10]
