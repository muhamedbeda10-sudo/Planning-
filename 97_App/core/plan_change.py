"""A plan with something new in it (D253): a laser is down, or an order is urgent.

start    works it out on the side (engine scheduler/change_plan.py, about 20 seconds): the plan with as few orders as possible ending
         later (keep), and the rest of the plan made again (again), each with the orders that change by name and each laser's day
build    makes the one picked a plan like any other, by the one build. Nothing changes until that plan is accepted

An accepted plan keeps its days up to yesterday; the new plan takes over from today on, so what stands on today and is not cut
moves or waits like the rest. What was cut is read from page Today, piece by piece (sync): the complete units come off, and the pieces
beyond them are not cut again. A plan that is not accepted is only a proposal: its change is a second one beside it."""
import datetime as dt, hashlib, json, os, shutil, threading
from . import backlog, capacity, db, hand_nest, plans, runner, today
from .common import DATA_DIR
from .plans import ASSY

ROOT = os.path.join(DATA_DIR, 'changes')
LASERS = ('BOD1', 'BOD2')
KEEP, MAX_ROWS, MAX_UNITS = 20, 20, 999
WAYS = ('keep', 'again')
NOTE = 'cut units read from the programs recorded on Today'
_JOB, _LOCK = {}, threading.Lock()


# ---------------- what was cut ----------------
def _mo(v): return '' if str(v or '').strip() == '-' else str(v or '').strip()


def _per_unit(cfg, rid):
    """{(model, assembly): {laser part: pieces a unit}} as the plan cuts them; ValueError when its file cannot be read"""
    rel = runner.excel_of_run(cfg, rid)
    if not rel: raise ValueError(f'The file of plan {rid} is gone, so what was cut of it cannot be worked out')
    try: rows = plans.read_plan(cfg, rel)['bodor']
    except Exception as e: raise ValueError(f'The file of plan {rid} cannot be read ({type(e).__name__}: {e}), so what was cut of it cannot be worked out')
    got, out = {}, {}
    for r in rows:
        g = got.setdefault((r['Model (BOM)'], r['Assy'], today._part(r['Part']), r['Day'], _mo(r['MO'])), {}).setdefault(str(r.get('Part size (mm)')), [0, 0])
        g[0] += int(r['Qty (pcs)'] or 0) + int(r.get('Cut already (pcs)') or 0); g[1] += int(r['Units'] or 0)
    for (m, a, p, _, _), sizes in got.items():
        q = sum(round(n / u) for n, u in sizes.values() if u)
        if q: at = out.setdefault((m, a), {}); at[p] = max(at.get(p, 0), q)
    return out


def _before(cfg, chain):
    """{plan: {key: pieces}} the plans of a chain left out because they were cut before them (the build's cut_already.csv): of a plan outside the
    chain, all of them; of a plan of the chain, those no program tells of (its nesting's, backlog_pieces_in.csv qty_sure)"""
    out = {}
    def add(r, n): k = (r['model'], _mo(r['mo']), r['assy'], today._part(r['part_id'])); at[k] = at.get(k, 0) + int(float(n or 0))
    for rid in chain:
        at = out.setdefault(rid, {})
        folder = runner._folder_of_run(cfg, rid)
        if not folder: continue
        for r in runner.read_csv(os.path.join(folder, 'cut_already.csv'))[1]:
            if r.get('kind') != 'profile' and r.get('source_plan') not in chain: add(r, r['qty'])
        for r in runner.read_csv(os.path.join(folder, 'backlog_pieces_in.csv'))[1]:
            if r.get('source_plan') in chain and r.get('qty_sure'): add(r, r['qty_sure'])
    return out


def sync(cfg, conn, of=None, as_of=None):
    """the pieces of the programs recorded as cut on Today, beyond the complete units, as the pieces the next build leaves out
    (open_demand_paper_pieces, ADR 0071). of = the accepted plan being changed: its rows get their complete units as well (a unit is complete
    when all its laser parts are cut). Of any other plan only when its days are over (as_of, today): what a running plan cuts belongs to its
    own days, and its units are the count a person entered. Written again from the programs at every read; the caller holds the transaction.
    -> the day up to which the actual cuts entered by a person tell what `of` cut ('' = none entered)"""
    cut, told, cuts = {}, '', today._cuts(conn)
    for c in cuts:
        for p in json.loads(c['pieces_json']):
            k = (p['model'], _mo(p['mo']), p['assy'], today._part(p['part'])); at = cut.setdefault(c['plan'], {}); at[k] = at.get(k, 0) + c['sheets'] * p['qty']
    now, kept = as_of or dt.date.today(), backlog.replanned(conn)
    # the newest plan of a chain first: what its older plans cut counts for the same units
    for pid in [r[0] for r in conn.execute("SELECT DISTINCT plan_id FROM open_demand WHERE plan_id NOT IN (SELECT plan_id FROM plan_replans) ORDER BY plan_id DESC")]:
        chain, mine = backlog.replan_chain(conn, pid), pid == of
        if not mine:
            if not any(p in cut for p in chain): continue
            folder = runner._folder_of_run(cfg, pid)
            if folder and backlog.future_units(folder, now, kept.get(pid)): continue
        try:
            per = {}
            for p in chain:
                for k, parts in _per_unit(cfg, p).items():
                    for part, q in parts.items(): at = per.setdefault(k, {}); at[part] = max(at.get(part, 0), q)
            done = _before(cfg, chain)
        except ValueError as e:                     # an old plan stops no build of another: its pieces stay as they were read last
            if mine: raise
            print(f'WARNING {e}', flush=True); continue
        for p in chain:
            conn.execute('DELETE FROM open_demand_paper_pieces WHERE plan_id=?', (p,))
            for k, q in cut.get(p, {}).items(): done[p][k] = done[p].get(k, 0) + q
        rows, old = {}, {}
        for r in map(dict, conn.execute('SELECT * FROM open_demand WHERE plan_id=?', (pid,))): rows.setdefault((r['model'], _mo(r['mo']), r['assy']), []).append(r)
        if mine: told = _told(conn, pid)
        for p in chain[1:]:
            for r in conn.execute('SELECT model, mo, assy, cut_units FROM open_demand WHERE plan_id=?', (p,)): k = (p, r['model'], _mo(r['mo']), r['assy']); old[k] = old.get(k, 0) + r['cut_units']
        for (m, mo, a), rs in rows.items():
            need = per.get((m, a)) or {}; rs.sort(key=backlog._queue)
            left = {}                               # a plan hands on to the next what its own units did not use; units a person counted take no pieces of a later plan
            for part, q in need.items():
                over = 0
                for p in reversed(chain[1:]): over = max(0, over + done[p].get((m, mo, a, part), 0) - q * old.get((p, m, mo, a), 0))
                left[part] = over + done[pid].get((m, mo, a, part), 0)
            whole = min((left[p] // q for p, q in need.items()), default=0); units = sum(r['cut_units'] for r in rs)
            if mine and units < min(whole, sum(r['planned_units'] for r in rs)) and any(r['actual_at'] for r in rs):
                raise ValueError(f'{m} {mo or rs[0]["so"]} {a}: the actual cuts say {units} units, the programs recorded on Today make {whole}. Correct the actual cuts, or take back on Today what was not cut')
            if mine:
                units = 0
                for r in rs:
                    if backlog._editable(r):
                        was = r['cut_units']; take = max(was, min(backlog._kept(r), whole - units)); k = (pid, r['model'], r['so'], r['mo'], r['assy'])
                        r.update(cut_units=take, open_units=backlog._kept(r) - take); r['status'] = 'open' if r['open_units'] else 'closed'
                        conn.execute('UPDATE open_demand SET cut_units=?, open_units=?, status=?, actual_at=COALESCE(actual_at, ?), updated_at=? WHERE plan_id=? AND model=? AND so=? AND mo=? AND assy=?',
                                     (take, r['open_units'], r['status'], backlog._now(), backlog._now(), *k))
                        if take != was: backlog._audit(conn, k, 'update', dict(cut_units=was), dict(cut_units=take), NOTE)
                    units += r['cut_units']
            open_ = [r for r in rs if r['open_units'] > 0 and r['status'] == 'open']
            for p, q in need.items():
                more = left[p] - q * max(units, whole)                # fewer units counted than the programs make = scrap: it is cut again whole
                for r in open_:                                       # a row takes no more of a part than its open units ask
                    give = min(more, q * r['open_units'])
                    if give <= 0: continue
                    conn.execute('INSERT INTO open_demand_paper_pieces (plan_id, model, so, mo, assy, part_id, qty, read_at) VALUES (?,?,?,?,?,?,?,?)', (pid, m, r['so'], r['mo'], a, p, give, backlog._now())); more -= give
        for p in chain:                             # kept with an accept only: what it settled is not taken back after it (today.undo)
            top = max((c['id'] for c in cuts if c['plan'] == p), default=0)
            if top > settled(conn, p): db._audit(conn, 'Beda (app)', 'program_cuts', p, 'update', None, dict(settled=top), 'app', SETTLED)
    return told


SETTLED = 'an accepted plan counts with these cuts'


def settled(conn, plan):
    """the last recorded cut (id) of the plan that an accept counted with, 0 = none"""
    r = conn.execute("SELECT after_json FROM audit_log WHERE table_name='program_cuts' AND row_key=? AND note=? ORDER BY id DESC LIMIT 1", (plan, SETTLED)).fetchone()
    return json.loads(r[0])['settled'] if r else 0


def _told(conn, rid):
    """the day a person entered the plan's actual cuts, '' while some of it waits for them: they tell what was cut on the days before"""
    at = [r[0] for r in conn.execute("SELECT actual_at FROM open_demand WHERE plan_id=? AND status!='carried'", (rid,))]
    return max(at)[:10] if at and all(at) else ''


def not_told(cfg, conn, rid, before):
    """{ISO day: sheets} of the accepted plan's days before `before` nobody recorded as cut, while its actual cuts were not entered either:
    whether they are cut is not known. A day never nested counts with the plan's own figure"""
    since = _told(conn, rid)
    g = today._pick(today._groups(cfg, conn), rid); out = {}
    for iso, _, n, _ in today._left(g, today._days(cfg, g), today._done(today._cuts(conn, rid))):
        if since <= iso < before and n: out[iso] = out.get(iso, 0) + n
    return out


# ---------------- what is asked ----------------
def _date(v, what):
    try: d = dt.date.fromisoformat(str(v or ''))
    except ValueError: raise ValueError(f'{what}: a day is needed (YYYY-MM-DD)')
    if d.weekday() == 4: raise ValueError(f'{what}: {d} is a Friday, a day off')
    return d.isoformat()


def _list(b, k):
    v = b.get(k) or []
    if not isinstance(v, list) or len(v) > MAX_ROWS or not all(isinstance(x, dict) for x in v): raise ValueError(f'{k}: a list of at most {MAX_ROWS}')
    return v


def asked(b, lines, models, first_day):
    """what a person says changed, checked -> dict(laser_down, urgent, first). lines = the plan's order lines {(model, so, mo)}"""
    out = dict(laser_down=[], urgent=[], first=[])
    for i, x in enumerate(_list(b, 'laser_down'), 1):
        w = f'Laser down {i}'; code = str(x.get('machine') or '').strip().upper()
        if code not in LASERS: raise ValueError(f'{w}: say which laser ({", ".join(LASERS)})')
        a = _date(x.get('from'), w); z = _date(x.get('to') or a, w)
        if z < a: raise ValueError(f'{w}: the last day is before the first')
        if z < first_day: raise ValueError(f'{w}: {z} is before {first_day}, the first day that can still change')
        out['laser_down'].append({'machine': code, 'from': a, 'to': z})
    for i, x in enumerate(_list(b, 'urgent'), 1):
        w = f'Urgent order {i}'; model = str(x.get('model') or '').strip().upper(); so, mo = (' '.join(str(x.get(k) or '').split())[:60] for k in ('so', 'mo'))
        if model not in models: raise ValueError(f'{w}: {model or "no model"} is not a model of the library')
        n = {a: today._whole(x.get(a) or 0, f'{w}, {a}', 0, MAX_UNITS) for a in ASSY}
        if not any(n.values()): raise ValueError(f'{w}: say how many units')
        so = so or 'URGENT'
        if any((model, so, _mo(mo)) == (m, s, _mo(o)) for m, s, o in lines) or any((model, so, mo) == (u['model'], u['so'], u.get('mo', '')) for u in out['urgent']):
            raise ValueError(f'{w}: {model} {mo or so} is in the plan already. Mark that order as urgent, or give these units an SO of their own')
        out['urgent'].append(dict(model=model, so=so, **({'mo': mo} if mo else {}), **n, due=max(_date(x.get('due'), w), first_day), added=True))
    for i, x in enumerate(_list(b, 'first'), 1):
        w = f'Order to bring forward {i}'; k = tuple(str(x.get(c) or '').strip() for c in ('model', 'so', 'mo'))
        hit = [ln for ln in lines if ln[0] == k[0] and _mo(ln[2]) == _mo(k[2]) and (not k[1] or ln[1] == k[1])]
        if len(hit) != 1: raise ValueError(f'{w}: {k[0]} {k[2] or k[1]} is ' + ('not in what the plan has still to cut' if not hit else 'more than one order: say its SO too'))
        out['first'].append(dict(zip(('model', 'so', 'mo'), hit[0]), due=max(_date(x.get('due'), w), first_day)))
    keys = [(x['model'], x['so'], x['mo']) for x in out['first']]
    if len(set(keys)) < len(keys): raise ValueError('An order is picked twice: give it one day')
    if not any(out.values()): raise ValueError('Say what changed: a laser down, or an urgent order')
    return out


def _running(folder):
    """the plan as it stands: {ISO day: rows}, the units it leaves past its week under ''"""
    out = {}
    for (m, so, mo, a), days in runner._line_days(folder).items():
        for d, n in days.items(): out.setdefault(d, {}).setdefault((m, so, mo), dict(model=m, so=so, mo=mo, **{x: 0 for x in ASSY}))[a] += n
    return {d: list(r.values()) for d, r in sorted(out.items())}


def _plan(cfg, rel, conn, now=None):
    """the plan a page shows, or the one its nesting was made on -> dict(id, folder, p, accepted, first_day, frozen, why = it cannot be changed)"""
    folder = os.path.dirname(runner.plan_file(cfg, str(rel or ''))); p = runner._folder_json(folder, 'app_run_params.json')
    if p is None: raise ValueError('Only a plan built by the app can be changed')
    if p.get('nest_of'):
        base = runner._folder_of_run(cfg, p['nest_of'])
        if not base: raise ValueError(f"Plan {p['nest_of']}, which this nesting was made on, is gone")
        folder = base; p = runner._folder_json(folder, 'app_run_params.json')
    rid = p['run_id']; acc = backlog.is_accepted(conn, rid); now = now or dt.date.today()
    days = sorted(d for _, d in runner.built_days(folder)); by = conn.execute('SELECT replaced_by FROM plan_replans WHERE plan_id=?', (rid,)).fetchone()
    first = p['start_date']
    if acc and (not days or days[0] < now.isoformat()): first = runner.work_days(now, 1)[0].isoformat()
    why = (f'Plan {by[0]} took its later days over: change that one' if by else
           'A later plan already took units of this plan: change that one' if acc and backlog.taken_by_later(conn, rid) else
           'Its days are over: build a new plan' if acc and (not days or days[-1] < first) else
           'It was built in a way that was removed: build it again from New plan' if runner._fixed_split(p) or p.get('plan_method') not in runner.PLAN_METHODS else None)
    return dict(id=rid, folder=folder, p=p, accepted=acc, first_day=first, frozen=(dt.date.fromisoformat(first) - dt.timedelta(days=1)).isoformat(), why=why)


def _demand(folder, p):
    """the plan's demand file in the inbox; an upload that was deleted comes back from the plan's own copy"""
    try: return os.path.basename(runner._demand_path(p.get('demand_id') or ''))
    except FileNotFoundError:
        with open(os.path.join(folder, 'input', p['demand']), 'rb') as f: return runner.save_upload(p['demand'], f.read())


def view(cfg, conn, rel):
    """what the page starts from: can the plan be changed, from which day, its orders, and the days nobody said anything about"""
    x = _plan(cfg, rel, conn); lines = {}
    if not x['why']:
        for (m, so, mo, a), days in runner._line_days(x['folder']).items():
            e = lines.setdefault((m, so, mo), dict(model=m, so=so, mo=mo, units={k: 0 for k in ASSY}, last_day=''))
            n = sum(q for d, q in days.items() if not d or d >= x['first_day']); e['units'][a] += n
            if n: e['last_day'] = max(e['last_day'], *(d or '9999' for d, q in days.items() if q))
    return dict(plan=x['id'], name=x['p'].get('sheet') or x['p'].get('plan_name'), accepted=x['accepted'], first_day=x['first_day'], reason=x['why'], lasers=list(LASERS),
                not_told=not_told(cfg, conn, x['id'], x['first_day']) if x['accepted'] and not x['why'] else {},
                orders=sorted((dict(e, last_day=None if e['last_day'] == '9999' else e['last_day']) for e in lines.values() if any(e['units'].values())), key=lambda e: (e['model'], e['mo'])))


def _scenario(p, b, accepted):
    """the scenario a changed plan is built with: what the plan had, and the new. Units added before are the plan's own by now: once it is accepted its record
    says how many are left of them"""
    was = p.get('scenario') or {}
    old = [dict(u, added=not accepted) for u in was.get('urgent') or []]
    first = {(x['model'], x['so'], x['mo']): x for x in [*(was.get('first') or []), *b['first']]}
    return dict({k: v for k, v in was.items() if v}, urgent=old + b['urgent'], first=list(first.values()), laser_down=(was.get('laser_down') or []) + b['laser_down'])


def start(cfg, conn, b, by=None):
    """work a change out -> {id}. b = {path, laser_down, urgent, first, cut_ok}"""
    x = _plan(cfg, b.get('path') or '', conn); p, folder = x['p'], x['folder']
    if x['why']: raise ValueError(x['why'])
    untold = not_told(cfg, conn, x['id'], x['first_day']) if x['accepted'] else {}
    if untold and b.get('cut_ok') is not True:
        raise today.CutAlready(f"Nobody said whether {sum(untold.values())} sheet(s) of {', '.join(untold)} were cut. Record on Today what was cut, or go on: they are then planned again")
    did = _demand(folder, p); sheet = runner._week_sheet(folder, p); pv = runner.preview(cfg, did, sheet)
    if not pv['ok']: raise ValueError('The demand file has errors: ' + ' | '.join(pv['errors']))
    lines = {k[:3] for k, days in runner._line_days(folder).items() if any(q for d, q in days.items() if not d or d >= x['first_day'] or x['accepted'])}
    change = asked(b, lines, {str(m) for m in runner.model_ids(cfg)}, x['first_day']); sc = _scenario(p, change, x['accepted'])
    replan = dict(of=x['id'], frozen=x['frozen'], whole=True) if x['accepted'] else None
    machines = runner.sim_machines(sc)
    with _LOCK:
        if runner._alive(_JOB.get('proc')): raise RuntimeError('Another change is being worked out: wait a little')
        now = dt.datetime.now(); cid = 'P' + now.strftime('%Y%m%d-%H%M%S'); W = os.path.join(ROOT, cid)
        while os.path.exists(W): now += dt.timedelta(seconds=1); cid = 'P' + now.strftime('%Y%m%d-%H%M%S'); W = os.path.join(ROOT, cid)
        try:
            runner._sim_folder(cfg, did, pv, W, x['first_day'] if x['accepted'] else p['start_date'], p.get('priority_first') or [], p.get('tracker'), sc, p.get('lead_days', 4), p.get('per_day_units'), 'by_model', machines=machines, replan=replan)
            with open(os.path.join(W, 'running.json'), 'w', encoding='utf-8') as f: json.dump(dict(layout=_running(folder), first_day=x['first_day'] if x['accepted'] else p['start_date'], down=(p.get('scenario') or {}).get('laser_down') or [], asked=[[u['model'], u['so'], u.get('mo', '')] for u in change['urgent'] + change['first']]), f, ensure_ascii=False)
            with open(os.path.join(W, 'asked.json'), 'w', encoding='utf-8') as f:
                json.dump(dict(plan=x['id'], path=os.path.relpath(runner.plan_file(cfg, b['path']), cfg['library_root']).replace(os.sep, '/'), accepted=x['accepted'], change=change, scenario=sc, replan=replan, demand_id=did, sheet=sheet, all_days=(p.get('build_days') or {}).get('mode') == 'all', cuts=_cut_mark(conn, x['id'])), f, ensure_ascii=False)
        except Exception: shutil.rmtree(W, ignore_errors=True); raise
        _JOB.update(id=cid, proc=runner._sim_proc(cfg, W, 'change_plan.py', log='change.log'))
        for old in sorted(os.listdir(ROOT), reverse=True)[KEEP:]: shutil.rmtree(os.path.join(ROOT, old), ignore_errors=True)
    return dict(id=cid)


def _cut_mark(conn, rid):
    """a mark of everything recorded as cut of a plan"""
    return hashlib.sha1(repr([(c['id'], c['sheets']) for p in backlog.replan_chain(conn, rid) for c in today._cuts(conn, p)] + [tuple(r) for r in conn.execute('SELECT model, so, mo, assy, cut_units FROM open_demand WHERE plan_id=? ORDER BY 1, 2, 3, 4', (rid,))]).encode()).hexdigest()[:12]


def _folder(cid):
    cid = os.path.basename(str(cid or '')); W = os.path.join(ROOT, cid)
    if not cid or not os.path.exists(os.path.join(W, 'asked.json')): raise FileNotFoundError(f'There is no change {cid!r}')
    return cid, W


def _json(W, name):
    with open(os.path.join(W, name), encoding='utf-8') as f: return json.load(f)


def by_hand(cfg, conn, a, r, now):
    """A047 on each way `hand`: the nests a hand changed on the days that can change: [{day (ISO), machine, material, thk, size, same}]. same: that day keeps
    its orders and its lasers, so the pieces should be the same ones; else what still fits is kept when the new plan is nested (hand_said.json says it)"""
    folder = runner._folder_of_run(cfg, a['plan']); iso = dict(runner.built_days(folder)) if folder else {}
    es = [e for e in hand_nest.lasts(conn, a['plan'], hand_nest.older(cfg, a['plan'])) if iso.get(e['day'], '') >= r['first_day']]
    of = lambda rows: sorted((x['model'], x['so'], x.get('mo') or '', *(int(x.get(k) or 0) for k in ASSY)) for x in rows or [])
    down = {d for l in a['change']['laser_down'] for d in iso.values() if l['from'] <= d <= l['to']}
    for w in r['ways'].values():
        w['hand'] = [dict({k: e[k] for k in ('machine', 'material', 'thk', 'size')}, day=iso[e['day']], same=iso[e['day']] not in down and of(now.get(iso[e['day']])) == of(w['layout'].get(iso[e['day']]))) for e in es]


def status(cfg, conn, cid):
    """{id, running, error, asked, result}: the result without its day layouts"""
    cid, W = _folder(cid); a = _json(W, 'asked.json'); run = _JOB.get('id') == cid and runner._alive(_JOB.get('proc'))
    out = dict(id=cid, running=run, error=None, plan=a['plan'], path=a['path'], accepted=a['accepted'], asked=a['change'], result=None)
    if run: return out
    if os.path.exists(os.path.join(W, 'change.json')):
        r = _json(W, 'change.json'); by_hand(cfg, conn, a, r, _json(W, 'running.json')['layout'])
        for w in r['ways'].values(): w.pop('layout')
        m = capacity.library(cfg)['machines']; out['result'] = dict(r, best=best(r), laser_hours={c: capacity._f(m.get(c, {}).get('hours_per_day')) for c in LASERS}, all_days=a.get('all_days'), stale=a['cuts'] != _cut_mark(conn, a['plan']))
    else:
        lg = os.path.join(W, 'change.log'); out['error'] = (open(lg, encoding='utf-8', errors='replace').read().strip().splitlines() or ['It stopped before it was finished'])[-1][-400:] if os.path.exists(lg) else 'It stopped before it was finished'
    return out


def best(r):
    """the way that is put forward: the fewest orders end later, then the least days late; keep of two alike"""
    ok = [w for w in WAYS if r['ways'].get(w, {}).get('ok')]
    return min(ok, key=lambda w: (r['ways'][w]['later'], r['ways'][w]['summary']['late_unit_days'], WAYS.index(w)), default=None)


def build(cfg, conn, cid, way, by=None, then_nest=False):
    """the change picked becomes a plan: its day layout, through the one build (its release check included) -> runner.start's answer"""
    cid, W = _folder(cid); a = _json(W, 'asked.json')
    if way not in WAYS: raise ValueError(f'way: one of {", ".join(WAYS)}')
    if not os.path.exists(os.path.join(W, 'change.json')): raise RuntimeError('This change is not worked out yet')
    w = _json(W, 'change.json')['ways'][way]
    if not w['ok']: raise ValueError('This way breaks a rule of the plan: ' + ' | '.join(w['errors'][:3]))
    x = _plan(cfg, a['path'], conn)
    if x['why']: raise ValueError(x['why'])
    if a['cuts'] != _cut_mark(conn, a['plan']) or x['accepted'] != a['accepted'] or a['replan'] and a['replan']['frozen'] != x['frozen']:
        raise RuntimeError('Something was cut, or the day changed, after this was worked out: work it out again')
    p = x['p']
    return runner._rebuild(cfg, x['folder'], p, False, snapshot_from=None, demand_id=a['demand_id'], start_date=x['first_day'] if x['accepted'] else p['start_date'], db_conn=conn, sheet=a['sheet'], build_days=p.get('build_days') if (p.get('build_days') or {}).get('mode') == 'all' else None,
                           plan_method='manual', manual_days=w['layout'], scenario=a['scenario'], fit=None, replan=a['replan'], by=by, then_nest=then_nest, change_of=dict(plan=a['plan'], path=a['path'], change=a['change'], way=way, before=[pid for pid, _ in hand_nest.older(cfg, a['plan'])][::-1]))
