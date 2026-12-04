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
- Accepting a plan is ONE transaction (record + carry + pieces): a failure leaves nothing half-written, so a retry works."""
import csv, datetime as dt, os
from .common import read_csv

ASSY = ('CF', 'TC', 'TN', 'CB')
KEY = ('model', 'so', 'mo', 'assy')
ACTOR = 'Beda (app)'


def _now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')


def _key(r):
    return tuple((r.get(k) or '').strip() for k in KEY)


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


def scheduled_before(folder, as_of, near=None):
    """units of each key the plan's WORKSHOP file schedules on days before as_of (demand_days.csv = days up to the week
    end; overflow is not in it)"""
    p = os.path.join(folder, 'demand_days.csv')
    if not os.path.exists(p):
        return {}
    _, rows = read_csv(p)
    out = {}
    for r in rows:
        if _row_date(r, near or as_of) < as_of:
            out[_key(r)] = out.get(_key(r), 0) + int(float(r.get('units') or 0))
    return out


def workshop_units(folder):
    """units of each key in the plan's workshop file (all its days; overflow excluded)"""
    return scheduled_before(folder, dt.date.max - dt.timedelta(days=400), dt.date.today())


def record_plan(conn, plan_id, folder, source_plan='', note=''):
    """the plan's units as open demand, waiting for the actual cuts (call once the build passed release). Re-recording
    the same plan is refused."""
    if conn.execute('SELECT 1 FROM open_demand WHERE plan_id=? LIMIT 1', (plan_id,)).fetchone():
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


def open_rows(conn, exclude_plan=None):
    """backlog: open rows with units left AND their actual cuts entered, oldest plan first, then earliest due. A
    'carried' row is not backlog any more: the later plan's own rows hold those units (its demand_all lists them as kind
    'backlog <plan>'). Rows still waiting for actual cuts are not backlog (pending_actuals)."""
    q = ("SELECT * FROM open_demand WHERE status='open' AND open_units>0 AND actual_at IS NOT NULL" +
         (' AND plan_id!=?' if exclude_plan else '') + ' ORDER BY plan_id, due IS NULL, due, model, so, mo, assy')
    return [dict(r) for r in conn.execute(q, (exclude_plan,) if exclude_plan else ())]


def done_rows(conn, exclude_plan=None):
    """D120: lines the actual cuts closed (all units cut), as open_units 0: the engine cuts a workbook balance of such a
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


def actuals(conn, plan_id, folder):
    """the Actual cuts screen of one accepted plan: per row planned, in the workshop file, cut (entered or not)"""
    shop = workshop_units(folder)
    rows = [dict(r) for r in conn.execute('SELECT * FROM open_demand WHERE plan_id=? ORDER BY model, so, mo, assy', (plan_id,))]
    for r in rows:
        k = (r['model'], r['so'], r['mo'], r['assy'])
        r['in_workshop'] = min(int(shop.get(k, 0)), r['planned_units'])
        r['overflow'] = r['planned_units'] - r['in_workshop']
        r['entered'] = r['actual_at'] is not None
        r['editable'] = r['status'] != 'carried' and r['cut_source'] != 'workbook'
    return dict(plan_id=plan_id, rows=rows, entered=bool(rows) and all(r['entered'] or not r['editable'] for r in rows),
                totals={a: dict(planned=sum(r['planned_units'] for r in rows if r['assy'] == a),
                                in_workshop=sum(r['in_workshop'] for r in rows if r['assy'] == a)) for a in ASSY})


def set_actuals(conn, plan_id, cuts, by='Beda'):
    """Beda's actual cut units of an accepted plan: cuts = [{model, so, mo, assy, cut}]. Every open row of the plan must
    be given (whole numbers 0..planned). One transaction; audit per changed row. A row a later plan already took
    (carried) or the workbook closed cannot change."""
    rows = {(r['model'], r['so'], r['mo'], r['assy']): dict(r) for r in
            conn.execute('SELECT * FROM open_demand WHERE plan_id=?', (plan_id,))}
    if not rows:
        raise FileNotFoundError(f'Plan {plan_id} is not accepted')
    given = {}
    for c in cuts:
        k = tuple((c.get(x) or '').strip() for x in ('model', 'so', 'mo', 'assy'))
        if k not in rows:
            raise ValueError(f'{"/".join(k)} is not a row of plan {plan_id}')
        v = c.get('cut')
        if isinstance(v, bool) or not isinstance(v, (int, float)) or float(v) != int(v) or not 0 <= int(v) <= rows[k]['planned_units']:
            raise ValueError(f'{"/".join(k)}: actual cut must be a whole number 0..{rows[k]["planned_units"]}, got {v!r}')
        given[k] = int(v)
    need = [k for k, r in rows.items() if r['status'] == 'open' and r['cut_source'] != 'workbook' and r['actual_at'] is None]
    miss = [k for k in need if k not in given]
    if miss:
        raise ValueError(f'{len(miss)} rows have no actual cut value (first: {"/".join(miss[0])})')
    ts = _now(); n = 0
    with Tx(conn):
        for k, cut in sorted(given.items()):
            r = rows[k]
            if r['status'] == 'carried' or r['cut_source'] == 'workbook':
                if cut != r['cut_units']:
                    raise ValueError(f'{"/".join(k)}: a later plan already took this row; it cannot change')
                continue
            after = dict(cut_units=cut, open_units=r['planned_units'] - cut, status='closed' if cut >= r['planned_units'] else 'open',
                         cut_source='actual', cut_confidence='High', actual_at=ts)
            if all(r.get(x) == after[x] for x in ('cut_units', 'open_units', 'status', 'cut_source')) and r['actual_at']:
                continue
            conn.execute('UPDATE open_demand SET cut_units=?, open_units=?, status=?, cut_source=?, cut_confidence=?, actual_at=?, updated_at=? '
                         'WHERE plan_id=? AND model=? AND so=? AND mo=? AND assy=?',
                         (after['cut_units'], after['open_units'], after['status'], 'actual', 'High', ts, ts, plan_id) + k)
            _audit(conn, (plan_id,) + k, 'update', {x: r.get(x) for x in ('cut_units', 'open_units', 'status', 'cut_source', 'actual_at')}, after,
                   f'actual cut units entered by {by}')
            n += 1
    return dict(updated=n, open_units={a: sum(rows[k]['planned_units'] - given.get(k, rows[k]['cut_units']) for k in rows if k[3] == a
                                              and rows[k]['status'] == 'open') for a in ASSY})


def live_rows(conn, plan_id):
    """the rows of an accepted plan whose cut the machine records give: not taken by a later plan, not closed by the
    workbook"""
    return [dict(r) for r in conn.execute("SELECT * FROM open_demand WHERE plan_id=? AND status!='carried' "
                                          "AND IFNULL(cut_source, '')!='workbook' ORDER BY model, so, mo, assy", (plan_id,))]


def live_cuts(rows, units):
    """spec #124 decision 18: each row's actual cut units from the plan's machine records in Production Control. units
    = [{model, mo, item, complete}] (its complete units per MO and assembly; no MO = per model). They go to the plan's rows
    of that MO's assembly earliest due first (decision 20), none past what a row planned -> [{model, so, mo, assy, cut}]
    for set_actuals."""
    left = {}
    for u in units or []:
        k = ((u.get('mo') or '').strip() or 'BOM:' + (u.get('model') or '').strip(), (u.get('item') or '').strip().upper())
        left[k] = left.get(k, 0) + max(0, int(u.get('complete') or 0))
    out = []
    for r in sorted(rows, key=lambda r: (r['due'] is None, r['due'] or '', r['so'], r['mo'], r['model'], r['assy'])):
        k = (r['mo'] or 'BOM:' + r['model'], r['assy'])
        cut = min(r['planned_units'], left.get(k, 0))
        left[k] = left.get(k, 0) - cut
        out.append(dict(model=r['model'], so=r['so'], mo=r['mo'], assy=r['assy'], cut=cut))
    return out


def merge(conn, new_demand, new_plan_id=None):
    """the new demand plus the backlog it does not already list. Returns (rows, carried_keys, in_workbook_keys).
    new_demand: dicts with model, so, mo, assy, open_units, due. TN and TC of one SO/MO go together: if the workbook
    lists one of the pair, both count as listed."""
    have = {_key(r) for r in new_demand}
    pair = {(k[0], k[1], k[2]) for k in have if k[3] in ('TN', 'TC')}
    rows = [dict(r) for r in new_demand]; carried = []; listed = []
    for b in open_rows(conn, exclude_plan=new_plan_id):
        k = (b['model'], b['so'], b['mo'], b['assy'])
        pk = (b['plan_id'],) + k
        if k in have or (b['assy'] in ('TN', 'TC') and k[:3] in pair):
            listed.append(pk); continue
        rows.append(dict(model=k[0], so=k[1], mo=k[2], assy=k[3], open_units=b['open_units'], source='backlog',
                         due=b['due'] or '', kind=f'backlog {b["plan_id"]}'))
        carried.append(pk)
    return rows, carried, listed


def carry(conn, to_plan, carried, listed=()):
    """after the new plan passed release: backlog rows it took -> carried; rows its workbook already lists -> closed"""
    ts = _now()
    with Tx(conn):
        for pk in carried:
            conn.execute("UPDATE open_demand SET status='carried', carried_to_plan=?, updated_at=? WHERE plan_id=? AND model=? AND so=? AND mo=? AND assy=?", (to_plan, ts) + tuple(pk))
            _audit(conn, pk, 'update', None, dict(status='carried', carried_to_plan=to_plan), 'taken by the next plan as backlog')
        for pk in listed:
            conn.execute("UPDATE open_demand SET status='closed', cut_source='workbook', carried_to_plan=?, updated_at=? WHERE plan_id=? AND model=? AND so=? AND mo=? AND assy=?", (to_plan, ts) + tuple(pk))
            _audit(conn, pk, 'update', None, dict(status='closed', cut_source='workbook', carried_to_plan=to_plan), 'the next weekly workbook lists this balance itself')


def summary(conn):
    """for the Backlog panel: open units per plan and assembly, and the rows"""
    rows = open_rows(conn)
    by = {}
    for r in rows:
        p = by.setdefault(r['plan_id'], dict(plan_id=r['plan_id'], source_plan=r['source_plan'], units={a: 0 for a in ASSY}, oldest_due=r['due']))
        p['units'][r['assy']] += r['open_units']
        if r['due'] and (not p['oldest_due'] or r['due'] < p['oldest_due']):
            p['oldest_due'] = r['due']
    return dict(plans=list(by.values()), rows=rows, total={a: sum(p['units'][a] for p in by.values()) for a in ASSY},
                pending=pending_actuals(conn))


def write_csv(rows, path):
    """the merged demand in demand_all.csv layout (what the engine reads)"""
    cols = ['model', 'so', 'mo', 'assy', 'open_units', 'source', 'due', 'kind']
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore'); w.writeheader(); w.writerows(rows)


def write_input(conn, folder, exclude_plan=None):
    """before a build: the open backlog as backlog_in.csv in the plan folder (demand_all layout, kind 'backlog <plan>').
    The engine adds the rows whose SO/MO/assembly the workbook does not list (TN+TC as a pair). Refused while an
    accepted plan waits for its actual cuts (its open units are not known yet)."""
    wait = pending_actuals(conn, exclude_plan)
    if wait:
        raise PendingActuals('Enter the actual cuts of the accepted plan' + ('s ' if len(wait) > 1 else ' ') +
                             ', '.join(w['plan_id'] for w in wait) + ' first (Plans -> the plan -> Actual cuts): its open units are the '
                             "next plan's backlog")
    ob = open_rows(conn, exclude_plan)
    rows = [dict(model=b['model'], so=b['so'], mo=b['mo'], assy=b['assy'], open_units=b['open_units'], source='backlog',
                 due=b['due'] or '', kind=f'backlog {b["plan_id"]}') for b in ob + done_rows(conn, exclude_plan)]
    write_csv(rows, os.path.join(folder, 'backlog_in.csv'))
    # pieces already cut ahead for those units: the engine subtracts them (engine thread 03-12)
    keys = {(b['plan_id'], b['model'], b['so'], b['mo'], b['assy']) for b in ob}
    pcs = [dict(model=r['model'], so=r['so'], mo=r['mo'], assy=r['assy'], part_id=r['part_id'], qty_cut_ahead=r['qty_cut_ahead'],
                source_plan=r['plan_id'])
           for r in conn.execute('SELECT * FROM open_demand_pieces WHERE qty_cut_ahead>0 ORDER BY plan_id, model, so, mo, assy, part_id')
           if (r['plan_id'], r['model'], r['so'], r['mo'], r['assy']) in keys]
    with open(os.path.join(folder, 'backlog_pieces_in.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=['model', 'so', 'mo', 'assy', 'part_id', 'qty_cut_ahead', 'source_plan']); w.writeheader(); w.writerows(pcs)
    return len(rows)


class PendingActuals(ValueError):
    pass


def conflicts(folder):
    """backlog_conflicts.csv the engine writes when the workbook and the backlog give different units for one
    SO/MO/assembly (the build used the workbook value). Shown to Beda; never settled silently."""
    return read_csv(os.path.join(folder, 'backlog_conflicts.csv'))[1]


def balance_trimmed(folder):
    """D120: balance_trimmed.csv the engine writes when the workbook's balance is larger than the app's open units (cut
    after the workbook was issued): the build used the smaller. Shown to Beda for information; nothing to choose."""
    return read_csv(os.path.join(folder, 'balance_trimmed.csv'))[1]


def _conflict_keys(folder):
    out = set()
    for r in conflicts(folder):
        k = _key(r)
        pid = (r.get('plan_id') or r.get('source_plan') or (r.get('kind') or '').replace('backlog ', '')).strip()
        out.add((pid,) + k if pid else k)
    return out


def record_pieces(conn, plan_id, folder):
    """the plan's parts pulled ahead (engine's pulled_ahead.csv) -> open_demand_pieces of its own rows"""
    p = os.path.join(folder, 'pulled_ahead.csv')
    if not os.path.exists(p):
        return 0
    _, rows = read_csv(p); n = 0
    own = {(r['model'], r['so'], r['mo'], r['assy']) for r in conn.execute('SELECT model, so, mo, assy FROM open_demand WHERE plan_id=?', (plan_id,))}
    with Tx(conn):
        for r in rows:
            k = _key(r)
            if k not in own or not r.get('part_id'):
                continue
            qa = int(float(r.get('qty_cut_ahead') or r.get('qty') or 0))
            qn = int(float(r.get('qty_needed') or qa))
            conn.execute('INSERT INTO open_demand_pieces (plan_id, model, so, mo, assy, part_id, qty_needed, qty_cut_ahead, cut_day, source) '
                         'VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT (plan_id, model, so, mo, assy, part_id) DO UPDATE SET '
                         'qty_needed=qty_needed+excluded.qty_needed, qty_cut_ahead=qty_cut_ahead+excluded.qty_cut_ahead',
                         (plan_id,) + k + (r['part_id'], qn, qa, r.get('cut_day') or r.get('day') or None, 'pulled_ahead.csv'))
            n += 1
    return n


def after_release(conn, plan_id, folder, source_plan=''):
    """a build passed release: record its units, then settle the backlog it saw. A backlog row the plan lists as
    kind 'backlog <plan>' -> carried; one its workbook lists itself -> closed ('workbook')."""
    used = {}
    _, rows = read_csv(os.path.join(folder, 'demand_all.csv'))
    for r in rows:
        used.setdefault(_key(r), set()).add(r.get('kind') or '')
    pairs = {k[:3] for k in used if k[3] in ('TN', 'TC')}
    conf = _conflict_keys(folder)
    carried, listed, held = [], [], []
    for b in open_rows(conn, exclude_plan=plan_id):
        k = (b['model'], b['so'], b['mo'], b['assy']); pk = (b['plan_id'],) + k
        if f'backlog {b["plan_id"]}' in used.get(k, ()):
            carried.append(pk)
        elif pk in conf or k in conf:
            held.append(pk)               # workbook and backlog disagree: stays open until Beda chooses (resolve())
        elif k in used or (k[3] in ('TN', 'TC') and k[:3] in pairs):
            listed.append(pk)
    # ONE transaction (audit 03-12: a data error after record_plan left the plan recorded and the old backlog changed,
    # and the retry was refused as "already recorded"): everything or nothing, so a retry after a fix works
    with Tx(conn):
        n = record_plan(conn, plan_id, folder, source_plan)
        carry(conn, plan_id, carried, listed)
        if held:
            ts = _now()
            for pk in held:
                conn.execute("UPDATE open_demand SET note=?, updated_at=? WHERE plan_id=? AND model=? AND so=? AND mo=? AND assy=?",
                             (f'conflict with plan {plan_id}: workbook and backlog units differ (see backlog_conflicts.csv)', ts) + tuple(pk))
        pcs = record_pieces(conn, plan_id, folder)
    return dict(recorded=n, carried=len(carried), workbook=len(listed), conflicts=len(held), pieces=pcs)


def resolve(conn, plan_id, model, so, mo, assy, keep):
    """Beda's choice on a conflict: 'workbook' = the workbook value is right (close the backlog row);
    'backlog' = keep the backlog units open (the next plan takes them again)."""
    if keep not in ('workbook', 'backlog'):
        raise ValueError("keep must be 'workbook' or 'backlog'")
    k = (plan_id, model, so, mo, assy)
    r = conn.execute('SELECT * FROM open_demand WHERE plan_id=? AND model=? AND so=? AND mo=? AND assy=?', k).fetchone()
    if r is None:
        raise FileNotFoundError('|'.join(k))
    after = dict(status='closed', cut_source='workbook', note='Beda: the workbook value is right') if keep == 'workbook' \
        else dict(status='open', cut_source=r['cut_source'], note='Beda: keep the backlog units')
    conn.execute('BEGIN IMMEDIATE')
    try:
        conn.execute('UPDATE open_demand SET status=?, cut_source=?, note=?, updated_at=? WHERE plan_id=? AND model=? AND so=? AND mo=? AND assy=?',
                     (after['status'], after['cut_source'], after['note'], _now()) + k)
        _audit(conn, k, 'update', dict(status=r['status'], cut_source=r['cut_source'], note=r['note']), after, f'conflict resolved by Beda: keep {keep}')
        conn.execute('COMMIT')
    except Exception:
        conn.execute('ROLLBACK'); raise
    return after
