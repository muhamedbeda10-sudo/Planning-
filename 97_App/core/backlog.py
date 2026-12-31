"""Rolling carry-over (Beda 03-12): every plan is one week at 30 complete units of each assembly per day; what a plan
did not cut stays open and the next plan schedules it first (oldest plan first, TN+TC as a pair).

Tables: db/migrations/0002_open_demand.sql. Rules:
- record_plan() writes a plan's rows only after its build passed the release check (never mid-run).
- What was cut = the ACTUAL cut units Beda enters per row after the week (audit 03-12, Beda's choice; 'actual', High).
  Until they are entered (actual_at NULL) the plan's rows are not backlog and the next plan is not built: nothing is
  carried twice or lost. The screen offers the workshop-file units (days up to the week end) as a starting value only.
  A newer weekly workbook that lists the same SO/MO/assembly already carries the balance itself: that row is closed as
  'workbook' so it is never counted twice.
- carry() marks the rows a new plan took as backlog (status 'carried', carried_to_plan).
- A plan still running (days of its workshop file still to come, PLN-2 / ADR 0032) keeps the units of those days: a
  plan built meanwhile takes only what it owes for its past days (`future`: {plan_id: {key: units}}, as of the build
  day). The row stays open with those units as carried_units, so its later cuts are still credited to it.
- Accepting a plan is ONE transaction (record + carry + pieces): a failure leaves nothing half-written, so a retry works.
- A re-plan (ADR 0072, #518) plans again what an accepted plan has not cut and does not keep: the plan keeps the day
  being cut (its frozen day, frozen_units) and every day before it; the re-plan takes the rest of its rows' open units
  (rows of kind 'replan <plan>' in backlog_in.csv: the engine cuts the workbook's lines down to them). Its accept marks
  the plan re-planned (plan_replans): after its frozen day it keeps nothing."""
import csv, datetime as dt, hashlib, os
from .common import read_csv

ASSY = ('CF', 'TC', 'TN', 'CB')
KEY = ('model', 'so', 'mo', 'assy')
ACTOR = 'Beda (app)'


def _now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')


def _key(r):
    return tuple((r.get(k) or '').strip() for k in KEY)


def match_key(k):
    """(model, so, mo, assy) -> the line by its MO, whatever the sales order's text (one order written S1 in a week and S-1 in the
    next was planned twice); a line with no MO ('' or '-') by its sales order. Accept asks by it for an
    older row the plan neither carries nor names as a conflict; which line a row belongs to is the build's word
    (engine/scheduler/open_demand.py same_line)"""
    m, so, mo, a = k
    return (m, '', mo, a) if mo not in ('', '-') else (m, so, '', a)


def _audit(conn, key, op, before, after, note):
    from . import db
    db._audit(conn, ACTOR, 'open_demand', '|'.join(key), op, before, after, 'app', note)


def _day_date(label, near):
    """'03-Dec Thu' -> the date with that day + month nearest to `near` (older plan files name days without the year;
    a plan around the year end has December and January days, audit 03-12)."""
    best = None
    for y in (near.year - 1, near.year, near.year + 1):
        try: d = dt.datetime.strptime(f'{label.split()[0]}-{y}', '%d-%b-%Y').date()
        except ValueError: continue
        if best is None or abs((d - near).days) < abs((best - near).days): best = d
    return best


def _row_date(r, near):
    """the day's full date: demand_days.csv 'date' column (written since 03-12), else from the label"""
    if r.get('date'):
        return dt.date.fromisoformat(r['date'][:10])
    return _day_date(r['day'], near)


class Tx:
    """BEGIN IMMEDIATE ... COMMIT around a block; nested use joins the outer transaction (one commit at the end)."""
    def __init__(self, conn):
        self.c = conn; self.own = False

    def __enter__(self):
        if not self.c.in_transaction:
            self.c.execute('BEGIN IMMEDIATE'); self.own = True
        return self.c

    def __exit__(self, et, ev, tb):
        if self.own:
            self.c.execute('ROLLBACK' if et else 'COMMIT')
        return False


def plan_rows(folder):
    """(model, so, mo, assy) -> dict(planned, due, kind) from a plan folder's demand_all.csv"""
    _, rows = read_csv(os.path.join(folder, 'demand_all.csv'))
    out = {}
    for r in rows:
        if r.get('assy') not in ASSY:
            continue
        k = _key(r)
        o = out.setdefault(k, dict(planned=0, due=r.get('due') or None, kind=r.get('kind') or ''))
        o['planned'] += int(float(r.get('open_units') or 0))
        if r.get('due') and (o['due'] is None or r['due'] < o['due']):
            o['due'] = r['due']
    return out


def _scheduled(folder, near, when):
    """units of each key the plan's WORKSHOP file (demand_days.csv = days up to the week end; overflow is not in it)
    schedules on the days `when(date)` holds; {} for a folder with no such file"""
    out = {}
    for r in read_csv(os.path.join(folder, 'demand_days.csv'))[1]:
        if when(_row_date(r, near)):
            out[_key(r)] = out.get(_key(r), 0) + int(float(r.get('units') or 0))
    return out


def scheduled_before(folder, as_of, near=None):
    """units of each key the plan's workshop file schedules on days before as_of"""
    return _scheduled(folder, near or as_of, lambda d: d < as_of)


def future_units(folder, as_of, until=None):
    """units of each key the plan's workshop file schedules on as_of or later (the days the plan still has). until
    (ADR 0072) = the last day a re-planned plan keeps: its later days are the re-plan's"""
    out = _scheduled(folder, as_of, lambda d: d >= as_of and (until is None or d <= until))
    return {k: n for k, n in out.items() if n > 0}


def frozen_day(folder, as_of):
    """ADR 0072: the day a re-plan of this plan freezes = its first workshop day on as_of or later (the day being cut
    when the plan cuts today), None when it has no day to come"""
    days = {_row_date(r, as_of) for r in read_csv(os.path.join(folder, 'demand_days.csv'))[1]}
    return min((d for d in days if d >= as_of), default=None)


def frozen_split(conn, plan_id, folder, day):
    """ADR 0072: an accepted plan's units around `day`, the day its re-plan freezes -> (first, held), each {key: units}.
    What the papers cut fills the plan's days in their order, so:
    - first = the units of the days before the frozen day that are not cut (the re-plan takes them; the papers' pieces
      beyond the complete units belong to them first);
    - held = the units the plan still has to cut on the frozen day: the day's units of its workshop file less what was
      cut beyond the days before it. A day cut in part while the re-plan is built or accepted gives the same units."""
    before = scheduled_before(folder, day); on = _scheduled(folder, day, lambda d: d == day)
    first, held = {}, {}
    for k, cut in _cut_units(conn, plan_id).items():
        b = before.get(k, 0); h = on.get(k, 0) - max(0, cut - b)
        if b > cut: first[k] = b - cut
        if h > 0: held[k] = h
    return first, held


def frozen_units(conn, plan_id, folder, day):
    """ADR 0072: the units an accepted plan still has to cut on `day`, the day its re-plan freezes (frozen_split's held)"""
    return frozen_split(conn, plan_id, folder, day)[1]


def _cut_units(conn, plan_id):
    """{key: the complete units cut} of an accepted plan's rows"""
    return {tuple(r)[:4]: r[4] for r in conn.execute('SELECT model, so, mo, assy, cut_units FROM open_demand WHERE plan_id=?', (plan_id,))}


def replanned(conn):
    """ADR 0072: {plan id: the last day it keeps} of the accepted plans a re-plan took over"""
    return {r['plan_id']: dt.date.fromisoformat(r['kept_until']) for r in conn.execute('SELECT plan_id, kept_until FROM plan_replans')}


def replan_chain(conn, plan_id):
    """ADR 0072: the plan and the plans it re-planned itself (and those they re-planned), itself first: a re-plan of it
    reads the open rows of them all as one plan's"""
    out = [plan_id]
    for p in out:
        out += [r[0] for r in conn.execute('SELECT plan_id FROM plan_replans WHERE replaced_by=? ORDER BY plan_id', (p,)) if r[0] not in out]
    return out


def replan_of(conn, plan_id, folder, day, nests, cut_days=()):
    """ADR 0072: what a re-plan of the accepted plan `plan_id` (its folder, frozen day `day`) reads beside the backlog ->
    dict(plan, day, chain, first, sure, nests):
    - chain = replan_chain: their rows are written as kind 'replan <plan>';
    - first = frozen_split's: the papers' pieces beyond the complete units belong to them first, then to the frozen
      day's units, then to the units after it (the engine takes off the first and the last);
    - sure = {(plan, model, so, mo, assy, part): pieces} a nesting of the kept days pulls ahead from a day after the
      frozen one (nests = [(run id, folder, [ISO days])] of the plan's done nestings, oldest first, or the plan itself
      when it was built nested; each day is the newest nesting's): cut on a kept day for units the re-plan takes. Not those of
      cut_days: what was cut on them is known program by program (plan_change.sync).
    ValueError when a nesting of the kept days names no day for its pulled pieces (made before ADR 0072)."""
    first = frozen_split(conn, plan_id, folder, day)[0]
    sure, iso = {}, day.isoformat()
    for rid, k, _, qa, cut_day, from_day in _nest_pieces(conn, plan_id, nests):
        if cut_day > iso or qa <= 0 or cut_day in cut_days:
            continue
        if not from_day:
            raise ValueError(f'The nesting {rid} of {cut_day} was made before a re-plan could read it (its pieces cut ahead name no day of '
                             'their own), so this plan cannot be re-planned')
        if from_day > iso:
            sure[(plan_id,) + k] = sure.get((plan_id,) + k, 0) + qa
    return dict(plan=plan_id, day=day, chain=replan_chain(conn, plan_id), first=first, sure=sure, nests=nests)


def workshop_units(folder):
    """units of each key in the plan's workshop file (all its days; overflow excluded)"""
    return scheduled_before(folder, dt.date.max - dt.timedelta(days=400), dt.date.today())


def is_accepted(conn, plan_id):
    """the plan's units are recorded as open demand (it was accepted)"""
    return conn.execute('SELECT 1 FROM open_demand WHERE plan_id=? LIMIT 1', (plan_id,)).fetchone() is not None


def taken_by_later(conn, plan_id):
    """a later accepted plan took some of the plan's rows (carried as its backlog, or closed by its workbook): what the
    plan cut ahead is settled (#429)"""
    return conn.execute('SELECT 1 FROM open_demand WHERE plan_id=? AND carried_to_plan IS NOT NULL LIMIT 1', (plan_id,)).fetchone() is not None


def record_plan(conn, plan_id, folder, source_plan='', note=''):
    """the plan's units as open demand, waiting for the actual cuts (call once the build passed release). Re-recording
    the same plan is refused."""
    if is_accepted(conn, plan_id):
        raise RuntimeError(f'Plan {plan_id} is already accepted')
    rows = plan_rows(folder); ts = _now()
    with Tx(conn):
        for k, v in sorted(rows.items()):
            rec = dict(plan_id=plan_id, model=k[0], so=k[1], mo=k[2], assy=k[3], planned_units=v['planned'], cut_units=0,
                       open_units=v['planned'], due=v['due'], source_plan=source_plan, status='open', carried_to_plan=None,
                       cut_source='assumed', cut_confidence='Medium', updated_at=ts, note=note or None, actual_at=None)
            conn.execute(f'INSERT INTO open_demand ({",".join(rec)}) VALUES ({",".join("?" * len(rec))})', list(rec.values()))
            _audit(conn, (plan_id,) + k, 'insert', None, rec, 'plan accepted: open demand, waiting for the actual cuts')
    return len(rows)


def assume_cut(conn, plan_id, folder, as_of):
    """cut_units = units scheduled before as_of, for rows not confirmed by actual cuts (tests / tools only: the app takes
    the actual cuts, set_actuals)"""
    as_of = dt.date.fromisoformat(str(as_of))
    done = scheduled_before(folder, as_of)
    n = 0; ts = _now()
    conn.execute('BEGIN IMMEDIATE')
    try:
        for r in conn.execute("SELECT * FROM open_demand WHERE plan_id=? AND cut_source='assumed' AND status!='closed'", (plan_id,)).fetchall():
            k = (r['model'], r['so'], r['mo'], r['assy'])
            cut = min(r['planned_units'], done.get(k, 0))
            if cut != r['cut_units']:
                after = dict(cut_units=cut, open_units=r['planned_units'] - cut, status='closed' if cut >= r['planned_units'] else r['status'])
                conn.execute('UPDATE open_demand SET cut_units=?, open_units=?, status=?, updated_at=? WHERE plan_id=? AND model=? AND so=? AND mo=? AND assy=?',
                             (after['cut_units'], after['open_units'], after['status'], ts, plan_id) + k)
                _audit(conn, (plan_id,) + k, 'update', dict(cut_units=r['cut_units'], open_units=r['open_units'], status=r['status']), after,
                       f'assumed cut: scheduled before {as_of}')
                n += 1
        conn.execute('COMMIT')
    except Exception:
        conn.execute('ROLLBACK'); raise
    return n


def open_rows(conn, exclude_plan=None, future=None):
    """backlog: open rows with units left AND their actual cuts entered, oldest plan first, then earliest due. A
    'carried' row is not backlog any more: the later plan's own rows hold those units (its demand_all lists them as kind
    'backlog <plan>'). Rows still waiting for actual cuts are not backlog (pending_actuals). future = {plan_id: {key:
    units}} the plans still have on their days to come (ADR 0032): those units stay the plan's, open_units is the rest."""
    q = ("SELECT * FROM open_demand WHERE status='open' AND open_units>0 AND actual_at IS NOT NULL" +
         (' AND plan_id!=?' if exclude_plan else '') + ' ORDER BY plan_id, due IS NULL, due, model, so, mo, assy')
    out = []
    for r in map(dict, conn.execute(q, (exclude_plan,) if exclude_plan else ())):
        r['future'] = min(r['open_units'], ((future or {}).get(r['plan_id']) or {}).get(_key(r), 0))
        r['open_units'] -= r['future']
        if r['open_units'] > 0:
            out.append(r)
    return out


def done_rows(conn, exclude_plan=None):
    """D186: lines the actual cuts closed (all units cut), as open_units 0: the engine cuts a workbook balance of such a
    line down to 0 (cut after the workbook was issued) and never adds them as backlog. Only the LATEST plan's lines (the
    plan whose actual cuts were entered last, the week the new workbook's balances come from): a line closed weeks ago
    says nothing about a balance the new workbook gives it (spec review: it could zero real demand)."""
    ex = (' AND plan_id!=?' if exclude_plan else ''); args = (exclude_plan,) if exclude_plan else ()
    last = conn.execute('SELECT plan_id FROM open_demand WHERE actual_at IS NOT NULL' + ex + ' ORDER BY actual_at DESC, plan_id DESC LIMIT 1', args).fetchone()
    if last is None:
        return []
    q = ("SELECT plan_id, model, so, mo, assy, due, 0 AS open_units FROM open_demand WHERE plan_id=? AND status='closed' "
         "AND IFNULL(cut_source, '')!='workbook' AND actual_at IS NOT NULL ORDER BY model, so, mo, assy")
    return [dict(r) for r in conn.execute(q, (last[0],))]


def pending_actuals(conn, exclude_plan=None):
    """accepted plans whose actual cuts are not entered yet -> [{plan_id, source_plan, rows, units}]"""
    q = ("SELECT plan_id, MIN(source_plan) AS source_plan, COUNT(*) AS rows, SUM(planned_units) AS units FROM open_demand "
         "WHERE status='open' AND actual_at IS NULL" + (' AND plan_id!=?' if exclude_plan else '') + ' GROUP BY plan_id ORDER BY plan_id')
    return [dict(r) for r in conn.execute(q, (exclude_plan,) if exclude_plan else ())]


def _editable(r):
    """a row whose cut can still change: not taken by a later plan (carried), not closed by the workbook"""
    return r['status'] != 'carried' and r['cut_source'] != 'workbook'


def actuals(conn, plan_id, folder):
    """the Actual cuts screen of one accepted plan: per row planned, in the workshop file, cut (entered or not)"""
    shop = workshop_units(folder)
    rows = [dict(r) for r in conn.execute('SELECT * FROM open_demand WHERE plan_id=? ORDER BY model, so, mo, assy', (plan_id,))]
    for r in rows:
        k = (r['model'], r['so'], r['mo'], r['assy'])
        r['in_workshop'] = min(int(shop.get(k, 0)), r['planned_units'])
        r['overflow'] = r['planned_units'] - r['in_workshop']
        r['entered'] = r['actual_at'] is not None
        r['editable'] = _editable(r)
    return dict(plan_id=plan_id, rows=rows, seen=_seen(rows), entered=bool(rows) and all(r['entered'] or not r['editable'] for r in rows),
                totals={a: dict(planned=sum(r['planned_units'] for r in rows if r['assy'] == a),
                                in_workshop=sum(r['in_workshop'] for r in rows if r['assy'] == a)) for a in ASSY})


_ANY = object()
STALE = 'Not saved: these actual cuts changed after this page was opened (saved from another screen, or taken by a later plan)'


def _seen(rows):
    """a mark of what an Actual cuts screen shows: any other cut, status or units taken by a later plan gives another mark"""
    return hashlib.sha256(repr(sorted([r[x] for x in ('model', 'so', 'mo', 'assy', 'planned_units')] + [r.get('carried_units') or 0, r['cut_units'],
                               r['status'], r['cut_source'] or '', r['actual_at'] or ''] for r in rows)).encode()).hexdigest()[:16]


def set_actuals(conn, plan_id, cuts, by='Beda', seen=_ANY):
    """Beda's actual cut units of an accepted plan: cuts = [{model, so, mo, assy, cut}]. Every open row of the plan must
    be given (whole numbers 0..planned). One transaction; audit per changed row. A row a later plan already took
    (carried) or the workbook closed cannot change. seen = the mark the screen was read with (actuals): when the records are
    not those any more, nothing is written (RuntimeError, 409), so a later save never wipes an earlier one unseen."""
    with Tx(conn):      # read and written in one transaction: two saves at the same moment go one after the other
        return _set_actuals(conn, plan_id, cuts, by, seen)


def _set_actuals(conn, plan_id, cuts, by, seen):
    rows = {(r['model'], r['so'], r['mo'], r['assy']): dict(r) for r in
            conn.execute('SELECT * FROM open_demand WHERE plan_id=?', (plan_id,))}
    if not rows:
        raise FileNotFoundError(f'Plan {plan_id} is not accepted')
    key = lambda c: tuple((c.get(x) or '').strip() for x in ('model', 'so', 'mo', 'assy'))
    if seen is not _ANY and seen != _seen(rows.values()):
        # the same figures as recorded are no conflict: a save sent again after its answer was lost
        if any(r['actual_at'] is None and _editable(r) for r in rows.values()) or any(c.get('cut') != rows.get(key(c), {}).get('cut_units') for c in cuts):
            raise RuntimeError(STALE)
    given = {}
    for c in cuts:
        k = key(c)
        if k not in rows:
            raise ValueError(f'{"/".join(k)} is not a row of plan {plan_id}')
        v = c.get('cut'); top = _kept(rows[k])
        if isinstance(v, bool) or not isinstance(v, (int, float)) or float(v) != int(v) or not 0 <= int(v) <= top:
            raise ValueError(f'{"/".join(k)}: actual cut must be a whole number 0..{top}, got {v!r}')
        given[k] = int(v)
    need = [k for k, r in rows.items() if r['status'] == 'open' and r['cut_source'] != 'workbook' and r['actual_at'] is None]
    miss = [k for k in need if k not in given]
    if miss:
        raise ValueError(f'{len(miss)} rows have no actual cut value (first: {"/".join(miss[0])})')
    ts = _now(); changes = []
    for k, cut in sorted(given.items()):
        r = rows[k]
        if not _editable(r):
            if cut != r['cut_units']:
                raise ValueError(f'{"/".join(k)}: a later plan already took this row; it cannot change')
            continue
        after = dict(cut_units=cut, open_units=_kept(r) - cut, status='closed' if cut >= _kept(r) else 'open',
                     cut_source='actual', cut_confidence='High', actual_at=ts)
        if not (all(r.get(x) == after[x] for x in ('cut_units', 'open_units', 'status', 'cut_source')) and r['actual_at']):
            changes.append((k, r, after))
    for k, r, after in changes:
        conn.execute('UPDATE open_demand SET cut_units=?, open_units=?, status=?, cut_source=?, cut_confidence=?, actual_at=?, updated_at=? '
                     'WHERE plan_id=? AND model=? AND so=? AND mo=? AND assy=?',
                     (after['cut_units'], after['open_units'], after['status'], 'actual', 'High', ts, ts, plan_id) + k)
        _audit(conn, (plan_id,) + k, 'update', {x: r.get(x) for x in ('cut_units', 'open_units', 'status', 'cut_source', 'actual_at')}, after,
               f'actual cut units entered by {by}')
    return dict(updated=len(changes), open_units={a: sum(_kept(rows[k]) - given.get(k, rows[k]['cut_units']) for k in rows if k[3] == a
                                              and rows[k]['status'] == 'open') for a in ASSY})


def _order_key(r):
    """a row as Production Control keys an order's assembly: its MO, or BOM:<model> without one (blank or '-', the
    scheduler's mark for no MO: else every model's '-' rows would share one key, #258) -- lib/domain/cutPlan.ts orderKey"""
    mo = str(r['mo'] or '').strip()
    return (mo if mo not in ('', '-') else 'BOM:' + r['model'], r['assy'])


def _queue(r):
    """a plan's rows in the order they take what the papers cut for an order (its complete units, its pieces beyond
    them): earliest due first (decision 20)"""
    return (r['due'] is None, r['due'] or '', r['so'], r['mo'], r['model'], r['assy'])


def _kept(r):
    """the units a row still holds for its own plan: planned less what later plans took (carried_units, ADR 0032)"""
    return r['planned_units'] - (r.get('carried_units') or 0)


def merge(conn, new_demand, new_plan_id=None):
    """the new demand plus the backlog it does not already list. Returns (rows, carried_keys, in_workbook_keys).
    new_demand: dicts with model, so, mo, assy, open_units, due. TN and TC of one SO/MO go together: if the workbook
    lists one of the pair, both count as listed."""
    have = {x for r in new_demand for x in (_key(r), match_key(_key(r)))}
    pair = {k[:3] for k in have if k[3] in ('TN', 'TC')}
    rows = [dict(r) for r in new_demand]; carried = []; listed = []
    for b in open_rows(conn, exclude_plan=new_plan_id):
        k = _key(b); mk = match_key(k)
        pk = (b['plan_id'],) + k
        if mk in have or (b['assy'] in ('TN', 'TC') and mk[:3] in pair):
            listed.append(pk); continue
        rows.append(dict(model=k[0], so=k[1], mo=k[2], assy=k[3], open_units=b['open_units'], source='backlog',
                         due=b['due'] or '', kind=f'backlog {b["plan_id"]}'))
        carried.append(pk)
    return rows, carried, listed


def carry(conn, to_plan, carried, listed=(), part=None):
    """after the new plan passed release: backlog rows it took -> carried; rows its workbook already lists -> closed.
    part = {pk: units} of rows whose plan still runs (ADR 0032): only those units go, as carried_units; the row stays open
    with the units of its days to come."""
    ts = _now(); part = part or {}
    with Tx(conn):
        for pk in [pk for pk in [*carried, *listed] if pk in part]:
            conn.execute('UPDATE open_demand SET carried_units=carried_units+?, open_units=open_units-?, carried_to_plan=?, updated_at=? '
                         'WHERE plan_id=? AND model=? AND so=? AND mo=? AND assy=?', (part[pk], part[pk], to_plan, ts) + tuple(pk))
            _audit(conn, pk, 'update', None, dict(carried_units=f'+{part[pk]}', carried_to_plan=to_plan),
                   'its past days\' shortfall taken by the next plan; the days still to come stay this plan\'s')
        carried = [pk for pk in carried if pk not in part]; listed = [pk for pk in listed if pk not in part]
        for pk in carried:
            conn.execute("UPDATE open_demand SET status='carried', carried_to_plan=?, updated_at=? WHERE plan_id=? AND model=? AND so=? AND mo=? AND assy=?", (to_plan, ts) + tuple(pk))
            _audit(conn, pk, 'update', None, dict(status='carried', carried_to_plan=to_plan), 'taken by the next plan as backlog')
        for pk in listed:
            conn.execute("UPDATE open_demand SET status='closed', cut_source='workbook', carried_to_plan=?, updated_at=? WHERE plan_id=? AND model=? AND so=? AND mo=? AND assy=?", (to_plan, ts) + tuple(pk))
            _audit(conn, pk, 'update', None, dict(status='closed', cut_source='workbook', carried_to_plan=to_plan), 'the next weekly workbook lists this balance itself')


def summary(conn, future=None):
    """for the Backlog panel: open units per plan and assembly, and the rows (future: open_rows)"""
    rows = open_rows(conn, future=future)
    by = {}
    for r in rows:
        p = by.setdefault(r['plan_id'], dict(plan_id=r['plan_id'], source_plan=r['source_plan'], units={a: 0 for a in ASSY}, oldest_due=r['due']))
        p['units'][r['assy']] += r['open_units']
        if r['due'] and (not p['oldest_due'] or r['due'] < p['oldest_due']):
            p['oldest_due'] = r['due']
    # ADR 0071: the pieces of each row's open units that are cut already (what the next plan leaves out)
    cut = {}
    for k, n in cut_pieces(conn, rows).items():
        cut[k[:5]] = cut.get(k[:5], 0) + n
    for r in rows:
        r['cut_pcs'] = cut.get((r['plan_id'],) + _key(r), 0)
    return dict(plans=list(by.values()), rows=rows, total={a: sum(p['units'][a] for p in by.values()) for a in ASSY},
                cut_pcs=sum(cut.values()), pending=pending_actuals(conn))


DEMAND_COLS = ['model', 'so', 'mo', 'assy', 'open_units', 'source', 'due', 'kind']
PIECE_COLS = ['model', 'so', 'mo', 'assy', 'part_id', 'qty_cut_ahead', 'source_plan']
REPLAN_COLS = ['units_first', 'units_held', 'qty_sure']      # ADR 0072: more columns of a re-plan's pieces file
PIECE_NUMS = ('qty_cut_ahead', *REPLAN_COLS)


def write_csv(rows, path, cols=DEMAND_COLS):
    """rows as a CSV (default: the merged demand in demand_all.csv layout, what the engine reads)"""
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore'); w.writeheader(); w.writerows(rows)


def input_rows(conn, exclude_plan=None, future=None, replan=None):
    """the backlog a build reads now -> (rows of backlog_in.csv, rows of backlog_pieces_in.csv). Refused while an
    accepted plan waits for its actual cuts (its open units are not known yet). future: open_rows.
    replan (ADR 0072, replan_of) = the build is a re-plan: every row of the plans it re-plans is written, as kind
    'replan <plan>' with the units the re-plan takes (0 = none: cut, or kept on the frozen day), so the engine cuts the
    workbook's lines down to them. The pieces of the re-planned plan's rows carry the units that take them first
    (units_first), the frozen day's units that take them next (units_held) and the pieces its kept days' nestings pull
    ahead for the re-plan's units (qty_sure, in place of the plan's recorded pulled pieces)."""
    wait = pending_actuals(conn, exclude_plan)
    if wait:
        raise PendingActuals([w['plan_id'] for w in wait], 'Enter the actual cuts of the accepted plan' + ('s ' if len(wait) > 1 else ' ') +
                             ', '.join(w['plan_id'] for w in wait) + ' first (Plans -> the plan -> Actual cuts): its open units are the '
                             "next plan's backlog")
    ob = open_rows(conn, exclude_plan, future)
    zero = done_rows(conn, exclude_plan)
    held = {(b['plan_id'],) + _key(b): b['future'] for b in ob}      # each open row, with the units its plan still keeps
    chain = replan['chain'] if replan else ()
    if chain:
        zero = [z for z in zero if z['plan_id'] not in chain]
        for pid in chain:
            zero += [dict(r, open_units=0) for r in map(dict, conn.execute('SELECT * FROM open_demand WHERE plan_id=? ORDER BY model, so, mo, assy', (pid,)))
                     if (pid,) + _key(r) not in held]
    rows = [dict(model=b['model'], so=b['so'], mo=b['mo'], assy=b['assy'], open_units=b['open_units'], source='backlog',
                 due=b['due'] or '', kind=('replan ' if b['plan_id'] in chain else 'backlog ') + b['plan_id']) for b in ob + zero]
    own = replan['plan'] if replan else None
    cut = cut_pieces(conn, ob, own)
    sure = {k: n for k, n in replan['sure'].items() if k[:5] in held} if replan else {}
    pcs = []
    for k in sorted({*cut, *sure}):
        x = dict(model=k[1], so=k[2], mo=k[3], assy=k[4], part_id=k[5], qty_cut_ahead=cut.get(k, 0), source_plan=k[0])
        if k[0] == own:
            x.update(units_first=replan['first'].get(k[1:5], 0), units_held=held.get(k[:5], 0), qty_sure=sure.get(k, 0))
        pcs.append(x)
    return rows, pcs


def cut_pieces(conn, ob, own=None):
    """the pieces already cut for the open rows a build reads (ob = open_rows): the engine takes them off the plan (engine
    thread 03-12; ADR 0071, #463) -> {(plan_id, model, so, mo, assy, part_id): pieces}. Two sources, per part the larger
    (a piece a nesting pulled ahead counts as cut until the papers say more):
    - a nesting's pieces pulled ahead (open_demand_pieces). Not those of a row whose plan still runs (ADR 0032): they
      were pulled for the days it keeps; nor those of the plan a re-plan is built for (own, ADR 0072: its nestings
      of the kept days are read apart, replan_of 'sure');
    - the papers' pieces beyond the complete units (open_demand_paper_pieces), of every row: a unit short of one part
      is planned again for that part only. The engine takes no more than the plan cuts of a part."""
    nest = {(b['plan_id'],) + _key(b) for b in ob if not b['future'] and b['plan_id'] != own}
    paper = {(b['plan_id'],) + _key(b) for b in ob}
    qty = {}
    for table, col, keys in (('open_demand_pieces', 'qty_cut_ahead', nest), ('open_demand_paper_pieces', 'qty', paper)):
        for r in conn.execute(f'SELECT plan_id, model, so, mo, assy, part_id, {col} AS n FROM {table} WHERE {col}>0'):
            k = tuple(r)[:6]            # once in each table (their primary key)
            if k[:5] in keys: qty[k] = max(qty.get(k, 0), r['n'])
    return qty


def write_input(conn, folder, exclude_plan=None, future=None, replan=None):
    """before a build: the open backlog as backlog_in.csv in the plan folder (demand_all layout, kind 'backlog <plan>')
    and the pieces cut ahead for it as backlog_pieces_in.csv. The engine adds the rows whose SO/MO/assembly the workbook
    does not list (TN+TC as a pair). replan: input_rows; ValueError when the plans it plans again leave it no unit."""
    rows, pcs = input_rows(conn, exclude_plan, future, replan)
    if replan and not any(r['open_units'] > 0 for r in rows if r['kind'].startswith('replan ')):
        raise ValueError('Nothing is left to plan again: every unit of the plan is cut, or is on the day it keeps')
    write_csv(rows, os.path.join(folder, 'backlog_in.csv'))
    write_csv(pcs, os.path.join(folder, 'backlog_pieces_in.csv'), PIECE_COLS + (REPLAN_COLS if replan else []))
    return len(rows)


def _same_rows(have, now, cols, nums):
    """the rows of a backlog file and the backlog now, compared as text (numbers as whole numbers), order ignored"""
    def norm(r):
        return tuple(str(int(float(r.get(c) or 0))) if c in nums else str(r.get(c) if r.get(c) is not None else '').strip() for c in cols)
    return sorted(map(norm, have)) == sorted(map(norm, now))


def accept_refusal(conn, plan_id, folder, week=None, future=None, replan=None):
    """PLN-1 (review 10-12): why accepting this plan would plan parts twice or leave some out, else None.
    - another accepted plan of the same week = the same source_plan (demand file / week sheet; given only when the week
      sheet is known: a demand file without one may keep its name every week): its units are open demand already;
    - the backlog changed since the build (backlog_in.csv / backlog_pieces_in.csv differ from the backlog now): another plan
      was accepted, or actual cuts came in, after this plan read it.
    replan (ADR 0072, replan_of) = this plan is a re-plan: the plan it re-plans, and the plans that one re-planned, are
    of the same week on purpose (it takes their units over); the backlog is read as the re-plan read it."""
    if week:
        mine = {plan_id, *(replan['chain'] if replan else ())}
        other = [r[0] for r in conn.execute('SELECT DISTINCT plan_id FROM open_demand WHERE source_plan=? ORDER BY plan_id', (week,)) if r[0] not in mine]
        if other:
            return (f'Plan {", ".join(other)} of the same week plan ({week}) is already accepted: '
                    'accepting this one too would plan the same parts twice')
    rebuild = ('build the plan again from New plan, so it plans from the backlog as it is now (no part planned twice or left out); '
               'Generate nesting on the old preview reuses its old backlog')
    if not os.path.exists(os.path.join(folder, 'backlog_in.csv')):
        return 'This plan has no record of the backlog it was built from: ' + rebuild
    try:
        rows, pcs = input_rows(conn, plan_id, future, replan)
    except PendingActuals as e:
        return f'Plan {", ".join(e.plans)} was accepted after this plan read the backlog, so the backlog changed: ' + rebuild
    same = (_same_rows(read_csv(os.path.join(folder, 'backlog_in.csv'))[1], rows, DEMAND_COLS, ('open_units',)) and
            _same_rows(read_csv(os.path.join(folder, 'backlog_pieces_in.csv'))[1], pcs, PIECE_COLS + REPLAN_COLS, PIECE_NUMS))
    return None if same else 'The backlog changed since this plan was built (a plan was accepted or actual cuts came in): ' + rebuild


class PendingActuals(ValueError):
    """plans = the accepted plans still waiting for their actual cuts"""
    def __init__(self, plans, msg):
        super().__init__(msg); self.plans = plans


def conflicts(folder):
    """backlog_conflicts.csv the engine writes when the workbook and the backlog give different units for one
    SO/MO/assembly (the build used the workbook value). Shown to Beda; never settled silently."""
    return read_csv(os.path.join(folder, 'backlog_conflicts.csv'))[1]


def balance_trimmed(folder):
    """D186: balance_trimmed.csv the engine writes when the workbook's balance is larger than the app's open units (cut
    after the workbook was issued): the build used the smaller. Shown to Beda for information; nothing to choose."""
    return read_csv(os.path.join(folder, 'balance_trimmed.csv'))[1]


def _conflict_keys(folder):
    out = set()
    for r in conflicts(folder):
        k = _key(r)
        pid = (r.get('plan_id') or r.get('source_plan') or (r.get('kind') or '').replace('backlog ', '')).strip()
        out.add((pid,) + k if pid else k)
    return out


_PIECE_SQL = ('INSERT INTO open_demand_pieces (plan_id, model, so, mo, assy, part_id, qty_needed, qty_cut_ahead, cut_day, source) '
              'VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT (plan_id, model, so, mo, assy, part_id) DO UPDATE SET '
              'qty_needed=MAX(qty_needed, excluded.qty_needed), qty_cut_ahead=qty_cut_ahead+excluded.qty_cut_ahead, '
              'cut_day=MIN(IFNULL(cut_day, excluded.cut_day), IFNULL(excluded.cut_day, cut_day))')    # one row per cut day (#429)


def cut_already(folder):
    """ADR 0071: cut_already.csv of a build = the pieces its rows do not cut because they are cut already (day, model,
    so, mo, assy, part_id, qty, kind sheet | profile, source_plan); [] for a build made before it"""
    return read_csv(os.path.join(folder, 'cut_already.csv'))[1]


def _own_pieces(conn, plan_id, folder):
    """the rows of a build's pulled_ahead.csv for the plan's own open demand -> [(key + part, qty needed, qty cut ahead, cut
    day, the day the pieces belong to: '' in a file written before ADR 0072)]"""
    p = os.path.join(folder, 'pulled_ahead.csv')
    if not os.path.exists(p):
        return []
    own = {(r['model'], r['so'], r['mo'], r['assy']) for r in conn.execute('SELECT model, so, mo, assy FROM open_demand WHERE plan_id=?', (plan_id,))}
    out = []
    for r in read_csv(p)[1]:
        k = _key(r)
        if k not in own or not r.get('part_id'):
            continue
        qa = int(float(r.get('qty_cut_ahead') or r.get('qty') or 0))
        out.append((k + (r['part_id'],), int(float(r.get('qty_needed') or qa)), qa, r.get('cut_day') or r.get('day') or None, r.get('from_day') or ''))
    return out


def record_pieces(conn, plan_id, folder):
    """the plan's parts pulled ahead (engine's pulled_ahead.csv) -> open_demand_pieces of its own rows"""
    rows = _own_pieces(conn, plan_id, folder)
    with Tx(conn):
        for k, qn, qa, day, _ in rows:
            conn.execute(_PIECE_SQL, (plan_id,) + k + (qn, qa, day, 'pulled_ahead.csv'))
    return len(rows)


def _nest_pieces(conn, plan_id, nests):
    """the pieces a plan's nestings pulled ahead on their own days -> (run id, key + part, qty needed, qty cut ahead, cut
    day, the day the pieces belong to). nests = [(run id, folder, [ISO days it made])], oldest first: a day belongs to
    the newest nesting that made it, so an older nesting's rows of that day are left out."""
    owner = {d: rid for rid, _, days in nests for d in days}
    for rid, folder, _ in nests:
        if rid in owner.values():
            for x in _own_pieces(conn, plan_id, folder):
                if owner.get(x[3]) == rid:
                    yield (rid,) + x


def record_nest_pieces(conn, plan_id, nests, until=None):
    """#429 (ADR 0046): an accepted plan nested after its accept. nests = [(run id, folder, [ISO days it made])] of its done
    nesting builds, oldest first. Each day belongs to the newest nesting that made it; the pieces each pulled ahead on its
    own days (pulled_ahead.csv, one row per cut day and day they belong to) become the plan's pieces cut ahead
    (open_demand_pieces, source 'nest <run ids>'), in place of those an earlier link recorded. Only rows of the plan's own
    open demand. until (ADR 0072, an ISO day) = the plan was re-planned and keeps its days up to it: of all its recorded
    pieces (nests = replan_of's: its own build's too) only those cut and owed on those days stay; the rest went to the
    re-plan, or their days are no longer its own. -> pieces rows."""
    rows = [(rid, k, qn, qa, day) for rid, k, qn, qa, day, owed in _nest_pieces(conn, plan_id, nests) if until is None or max(day, owed) <= until]
    src = ('nest ' + ' '.join(dict.fromkeys(r[0] for r in rows)))[:200]
    with Tx(conn):
        conn.execute('DELETE FROM open_demand_pieces WHERE plan_id=?' + ('' if until else " AND source LIKE 'nest %'"), (plan_id,))
        for _, k, qn, qa, day in rows:
            conn.execute(_PIECE_SQL, (plan_id,) + k + (qn, qa, day, src))
    return len({r[1] for r in rows})


def after_release(conn, plan_id, folder, source_plan='', check=False, week=None, future=None, replan=None):
    """a build passed release: record its units, then settle the backlog it saw. A backlog row the plan lists as
    kind 'backlog <plan>' -> carried; one its workbook lists itself -> closed ('workbook'), both by the line (match_key: its
    MO, whatever the sales order's text); one the plan does not cut and names in backlog_conflicts.csv stays open; of a plan still running
    (future, as the build read it) only its past days' units (carry part). check (the app's accept) =
    refuse what accept_refusal(week) names (ValueError), read in the same write transaction as the record.
    ONE transaction (audit 03-12: a data error after record_plan left the plan recorded and the old backlog changed, and
    the retry was refused as "already recorded"): everything or nothing, so a retry after a fix works.
    replan (ADR 0072, replan_of) = the build is a re-plan, with `future` holding the re-planned plan's frozen day's
    units: the rows of the plans it plans again that it lists are carried to it, whatever kind its workbook gives the
    line (those that keep units of the frozen day give the rest, the carry part), and the plan is marked re-planned
    (plan_replans: after its frozen day it keeps nothing); its recorded pulled pieces are cut down to those of the
    days it keeps."""
    used = {}
    for r in read_csv(os.path.join(folder, 'demand_all.csv'))[1]:
        used.setdefault(_key(r), set()).add(r.get('kind') or '')
    lines = {x for k in used for x in (k, match_key(k))}          # each line the plan holds, by its own key and by its MO
    pairs = {k[:3] for k in lines if k[3] in ('TN', 'TC')}
    conf = _conflict_keys(folder)
    with Tx(conn):
        if check and not is_accepted(conn, plan_id):
            why = accept_refusal(conn, plan_id, folder, week, future, replan)
            if why:
                raise ValueError(why)
        carried, listed, held, part = [], [], [], {}
        chain = replan['chain'] if replan else ()
        for b in open_rows(conn, plan_id, future):
            k = _key(b); pk = (b['plan_id'],) + k; mk = match_key(k)
            if b['future']:
                part[pk] = b['open_units']
            if f'backlog {b["plan_id"]}' in used.get(k, ()) or (b['plan_id'] in chain and mk in lines and pk not in conf):
                carried.append(pk)
            elif pk in conf or k in conf:
                held.append(pk)               # workbook and backlog disagree: stays open until Beda chooses (resolve())
            elif mk in lines or (mk[3] in ('TN', 'TC') and mk[:3] in pairs):
                listed.append(pk)
        n = record_plan(conn, plan_id, folder, source_plan)     # an accepted plan again: RuntimeError
        carry(conn, plan_id, carried, listed, part)
        if held:
            ts = _now()
            for pk in held:
                conn.execute("UPDATE open_demand SET note=?, updated_at=? WHERE plan_id=? AND model=? AND so=? AND mo=? AND assy=?",
                             (f'conflict with plan {plan_id}: workbook and backlog units differ (see backlog_conflicts.csv)', ts) + tuple(pk))
        pcs = record_pieces(conn, plan_id, folder)
        if replan:
            old = replan['plan']; day = replan['day'].isoformat()
            conn.execute('INSERT INTO plan_replans (plan_id, replaced_by, kept_until, at) VALUES (?,?,?,?)', (old, plan_id, day, _now()))
            _audit(conn, (old,), 'update', None, dict(replaced_by=plan_id, kept_until=day), 're-planned: it keeps its days up to this one')
            record_nest_pieces(conn, old, replan['nests'], until=day)
    return dict(recorded=n, carried=len(carried), workbook=len(listed), conflicts=len(held), pieces=pcs)


WORKBOOK_RIGHT = ': the workbook value is right'       # after who chose it


def resolve(conn, plan_id, model, so, mo, assy, keep, by='Beda'):
    """the choice on a conflict, kept with who made it (by): 'workbook' = the workbook value is right (close the backlog row);
    'backlog' = keep the backlog units open (the next plan takes them again)."""
    if keep not in ('workbook', 'backlog'):
        raise ValueError("keep must be 'workbook' or 'backlog'")
    k = (plan_id, model, so, mo, assy)
    with Tx(conn):
        return _resolve(conn, k, keep, by)


def _resolve(conn, k, keep, by):
    r = conn.execute('SELECT * FROM open_demand WHERE plan_id=? AND model=? AND so=? AND mo=? AND assy=?', k).fetchone()
    if r is None:
        raise FileNotFoundError('|'.join(k))
    # taken as backlog, or closed because the later plan's workbook lists it: opened again it would be cut a second time. A row
    # closed by the choice itself can still be chosen the other way
    if r['status'] == 'carried' or (r['status'] == 'closed' and r['carried_to_plan'] and not (r['note'] or '').endswith(WORKBOOK_RIGHT)):
        raise RuntimeError(f'Plan {r["carried_to_plan"]} already took these units, so there is nothing left to choose')
    after = dict(status='closed', cut_source='workbook', note=by + WORKBOOK_RIGHT) if keep == 'workbook' \
        else dict(status='open', cut_source=r['cut_source'], note=f'{by}: keep the backlog units')
    conn.execute('UPDATE open_demand SET status=?, cut_source=?, note=?, updated_at=? WHERE plan_id=? AND model=? AND so=? AND mo=? AND assy=?',
                 (after['status'], after['cut_source'], after['note'], _now()) + k)
    _audit(conn, k, 'update', dict(status=r['status'], cut_source=r['cut_source'], note=r['note']), after, f'conflict resolved by {by}: keep {keep}')
    return after
