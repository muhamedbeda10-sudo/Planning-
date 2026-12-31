"""Today: which programs each laser cuts next, whether the plate for them is there, and what was cut.

A plan here is a plan and its nestings together (Generate nesting builds a folder of its own: runner.nests_of): each day is
read from its newest nesting, a day with none gives the plan's own figure of sheets, marked as an estimate. A free nesting is
one too, of one day. Nothing is nested or changed: the programs are the build's own files.

A program = one layout of one block. Its name (16Dec-N01-L01) is on its paper; its mark is of its own content, so a new nesting
that lays the same sheet keeps what was cut of it, and one that lays another does not take it for its own.

The plate there is = the last count typed + what came in after it - the sheets cut after it (db: plate_counts, program_cuts).
A sheet nobody counted is not checked. The accepted plans that still wait for their actual cuts take the plate first, day by day."""
import csv, datetime as dt, hashlib, json, math, os, re, threading
from . import backlog, capacity, closing, db, free_nest, nesting, plans, runner

SHIFT_H = 11.0                  # when machines.csv does not give a laser's hours: half its day (2 shifts)
MAX_SHEETS, MAX_MINUTES = 100000, 100000
_CACHE, _LOCK = {}, threading.Lock()
MATERIALS = ('MS HR', 'GI', 'SS', 'Aluzinc', 'Aluminium')          # as the plans name them (nesting.ORDER_M)
KEEP = 60                       # nestings kept read


class CutAlready(RuntimeError):
    """days with sheets recorded as cut are nested again only when it was said (cut_ok)"""


# ---------------- a nesting's programs ----------------
def _read(path):
    if not os.path.exists(path): return []
    with open(path, encoding='utf-8-sig', newline='') as f: return list(csv.DictReader(f))


def _stamp(*paths):
    return tuple(os.stat(p).st_mtime_ns if os.path.exists(p) else 0 for p in paths)


def _kept(key, stamp, make):
    """make() once for a key while its files stand as they are"""
    with _LOCK:
        got = _CACHE.get(key)
        if got and got[0] == stamp: return got[1]
    out = make()
    with _LOCK:
        while len(_CACHE) >= KEEP: _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = (stamp, out)
    return out


def _size(sheet):
    a, b = sorted(int(x) for x in re.findall(r'\d+', str(sheet))[:2])
    return f'{a}x{b}'


def _shape(r):
    import shapely
    from shapely.geometry import box
    if r.get('geom_wkt'): return shapely.from_wkt(r['geom_wkt'])
    x, y, w, h = (float(r[k]) for k in ('x_mm', 'y_mm', 'w_mm', 'h_mm'))
    return box(x, y, x + w, y + h)


def _part(name): return re.sub(r'\s*-\s*pull-ahead from .*$', '', str(name or '')).strip()


def _times(cfg):
    """what a sheet's planned minutes are read from: the laser parameters, and each laser's speed setting and handling"""
    ct = runner._engine_module(cfg['engine_dir'], 'cut_time'); root = cfg['library_root']
    files = os.path.join(root, ct.FILE), os.path.join(root, '02_Machines', 'machines.csv')
    def make():
        m = {r['machine_id']: r for r in _read(files[1])}
        return ct, ct.table(root), {k: (capacity._f(r.get('speed_pct'), 100) / 100, capacity._f(r.get('handling_min_sheet'), 0), capacity._f(r.get('hours_per_day'), 2 * SHIFT_H) / 2,
                                        r.get('machine_name') or k) for k, r in m.items()}
    return _kept('times', _stamp(*files), make)


def _minutes(cfg, machine, material, thk, sheet, rows):
    """one sheet of these placed pieces with their round holes (a column of their own; none in a nesting made before 2026-12-31), by the plan's own rule (cut_time.py); None with no laser parameters"""
    ct, tab, mach = _times(cfg); code = capacity._bodor_id(machine)
    speed, pierce, _ = ct.figure(tab, code, ct.material_class(material), thk)
    if not speed: return None
    setting, handling = mach.get(code, (1, 0))[:2]; a, b = (int(x) for x in sheet.split('x'))
    polys = [p for r in rows for s in [_shape(r)] for p in getattr(s, 'geoms', [s])]; n, mm = (sum(float(r.get(k) or 0) for r in rows) for k in ('round_n', 'round_mm'))
    return round(ct.minutes(mm + sum(p.length for p in polys), n + sum(1 + len(p.interiors) for p in polys), speed, pierce, setting or 1, a * b / (1220 * 2440), handling), 1)


def _programs(cfg, out, dates, mo_of, name):
    """the programs of a nesting's output folder, in the order it wrote them. dates {its day label: ISO}; mo_of(day, row) -> the
    order of a placed row; name(ISO day) -> how its programs' names begin. The shapes stay in the files (pieces())"""
    root = cfg['library_root']; dxf_dir = os.path.join(out, 'nest_dxf')
    files = {(r['block'], int(r['layout'])): r for r in _read(os.path.join(dxf_dir, 'index.csv'))}
    by = {}
    for r in _read(os.path.join(out, 'nest_placements.csv')): by.setdefault((r['block'], int(r['layout'])), []).append(r)
    res = []
    for i, ((block, layout), rows) in enumerate(by.items()):
        a = rows[0]; iso = dates.get(a['day'])
        if iso is None: continue
        n = re.search(r' N(\d+) ', block); thk = float(a['thk_mm']); f = files.get((block, layout)) or {}
        mark = hashlib.sha1(json.dumps([[a['material'], thk, a['sheet']]] + sorted([r['model_id'], r['assy'], _part(r['part']), r['x_mm'], r['y_mm'], r['w_mm'], r['h_mm'], r.get('geom_wkt') or ''] for r in rows)).encode()).hexdigest()[:4]
        got = {}
        for r in rows:
            k = (r['model_id'], mo_of(a['day'], r) or '', r['assy'], _part(r['part']), float(r['L_mm']), float(r['W_mm'])); got[k] = got.get(k, 0) + 1
        orders = {}
        for (model, mo, *_, L, W), q in got.items(): orders[(model, mo)] = orders.get((model, mo), 0) + q * L * W
        letter = {k: _letter(j) for j, (k, _) in enumerate(sorted(orders.items(), key=lambda x: (-x[1], x[0])))}
        parts, count = [], {}
        for k in sorted(got, key=lambda k: (list(letter).index(k[:2]), -k[4] * k[5], k)):
            count[k[:2]] = count.get(k[:2], 0) + 1
            parts.append(dict(label=f'{letter[k[:2]]}{count[k[:2]]}', model=k[0], mo=k[1], assy=k[2], part=k[3], L=k[4], W=k[5], qty=got[k]))
        was = nesting.old_file(f)
        res.append(dict(name=f'{name(iso)}-N{int(n[1]) if n else i + 1:02d}-L{layout:02d}', mark=mark, day=iso, machine=a['machine'], material=a['material'], thk=thk, sheet=_size(a['sheet']),
                        runs=int(a['repeat']), pieces=len(rows), orders=[dict(letter=v, model=k[0], mo=k[1]) for k, v in letter.items()], parts=parts,
                        minutes=_minutes(cfg, a['machine'], a['material'], thk, _size(a['sheet']), rows),
                        file=f.get('file') or '', check=0 if was else int(float(f.get('check_pieces') or 0)), missing=nesting.missing(f), borrowed=json.loads(f.get('borrowed') or '[]'), old=was, near=int(float(f.get('near_cuts') or 0)), near_text=f.get('near_text') or '',
                        dxf=os.path.relpath(os.path.join(dxf_dir, f['file']), root).replace(os.sep, '/') if f.get('file') and not was and os.path.exists(os.path.join(dxf_dir, f['file'])) else None,
                        _at=(out, block, layout), _parts={(p['model'], p['mo'], p['assy'], p['part'], p['L'], p['W']): p['label'] for p in parts}, _mo=mo_of))
    return res


def _letter(i):
    s = ''
    while i >= 0: s = chr(65 + i % 26) + s; i = i // 26 - 1
    return s


def pieces(p):
    """[(label, shape)] of a program's sheet, in mm from its corner"""
    out, block, layout = p['_at']
    return [(p['_parts'][(r['model_id'], p['_mo'](r['day'], r) or '', r['assy'], _part(r['part']), float(r['L_mm']), float(r['W_mm']))], _shape(r))
            for r in _read(os.path.join(out, 'nest_placements.csv')) if r['block'] == block and int(r['layout']) == layout]


# ---------------- plans ----------------
def _plan_nest(cfg, path, folder):
    """{ISO day: its programs} of a nested build"""
    out = os.path.join(folder, '_run', 'out')
    dates = dict(runner.built_days(folder))
    def make():
        rows = {}
        for r in plans.read_plan(cfg, path)['bodor']: rows.setdefault(r['Day'], []).append(r)
        def mo_of(day, r):          # plan_row counts the rows of its day (nesting.number); a row of another part gives no order
            k = int(r['plan_row']) - 1; b = rows.get(day, [])[k:k + 1]
            return (b[0]['MO'] or '') if b and b[0]['Model (BOM)'] == r['model_id'] and b[0]['Assy'] == r['assy'] and _part(b[0]['Part']) == _part(r['part']) else ''
        res = {d: [] for d in dates.values()}
        for p in _programs(cfg, out, dates, mo_of, lambda iso: dt.date.fromisoformat(iso).strftime('%d%b')): res[p['day']].append(p)
        return res
    return _kept(('nest', folder), _stamp(os.path.join(out, 'nest_placements.csv'), os.path.join(out, 'nest_dxf', 'index.csv'), os.path.join(cfg['library_root'], path)) + (_times(cfg)[1:],), make)


def _estimate(cfg, path, folder):
    """{ISO day: {sheet: sheets}} the plan itself asks for: what stands for a day that is not nested yet"""
    def make():
        dates = dict(runner.built_days(folder)); out = {d: {} for d in dates.values()}
        for label, rows in plans.read_plan(cfg, path)['issue'].items():
            for r in rows:
                if label in dates and r.get('material') and r.get('thk') and r.get('issue') and re.fullmatch(r'\s*\d+\s*x\s*\d+\s*', str(r.get('size'))):
                    k = (r['material'], float(r['thk']), _size(r['size'])); out[dates[label]][k] = out[dates[label]].get(k, 0) + int(math.ceil(r['issue']))
        return out
    return _kept(('plan', folder), _stamp(os.path.join(cfg['library_root'], path)), make)


def _groups(cfg, conn):
    """{id: dict(id, name, kind, path, made, accepted, live, _base, _nests)} of every plan that passed its release check, with its
    nestings, and every free nesting that is done, but one of a drawing not confirmed: it is a trial and nothing is cut by it (R23); newest first"""
    out, nests = {}, {}
    waits = {w['plan_id'] for w in backlog.pending_actuals(conn)}; kept = {k: d.isoformat() for k, d in backlog.replanned(conn).items()}
    for p in plans.list_plans(cfg):
        if not p['app_run'] or not plans.release_ok(p['check']['verdict']): continue
        folder = os.path.join(cfg['library_root'], '90_Plans', p['folder'])
        try: q = runner._folder_json(folder, 'app_run_params.json')
        except ValueError: continue
        nested = bool(q.get('nesting')) and os.path.exists(os.path.join(folder, '_run', 'out', 'nest_placements.csv'))
        at = (q['run_id'], p['path'], folder)
        if nested: nests.setdefault(q.get('nest_of') or q['run_id'], []).append(at)
        if not q.get('nest_of'):
            out[q['run_id']] = dict(id=q['run_id'], kind='plan', name=str(q.get('sheet') or q.get('plan_name') or p['name']), path=p['path'], made=q.get('created') or '',
                                    accepted=backlog.is_accepted(conn, q['run_id']), live=q['run_id'] in waits, _base=at)
    for rid in out: out[rid]['_until'] = kept.get(rid)          # planned again (ADR 0072): its later days are the new plan's
    for rid, ns in nests.items():
        if rid not in out:              # its plan is gone, the nesting stands
            r, path, folder = max(ns); q = runner._folder_json(folder, 'app_run_params.json')
            out[rid] = dict(id=rid, kind='plan', name=str(q.get('sheet') or q.get('plan_name')), path=path, made=q.get('created') or '', accepted=backlog.is_accepted(conn, rid), live=rid in waits, _base=None, _until=kept.get(rid))
        out[rid]['_nests'] = sorted(ns)
    for j in free_nest.jobs()['jobs']:
        if j['state'] == 'done' and not j.get('draft'): out[j['id']] = dict(id=j['id'], kind='free', name=j['what'], path=None, made=j['created'] or '', accepted=False, live=False)
    return dict(sorted(out.items(), key=lambda x: x[1]['made'], reverse=True))


def _free(cfg, g):
    folder = os.path.join(free_nest.ROOT, g['id']); out = free_nest.out_of(folder); iso = g['made'][:10]          # a hand may have changed it (D255)
    def make():
        with open(os.path.join(out, 'result.json'), encoding='utf-8') as f: mo = {(b['block'], p['no']): p.get('mo') or '' for b in json.load(f)['blocks'] for p in b['parts']}
        days = {r['day']: iso for r in _read(os.path.join(out, 'nest_blocks.csv'))}
        return {iso: _programs(cfg, out, days, lambda _, r: mo.get((r['block'], int(r['plan_row']))), lambda _: 'F' + g['id'][5:14])}
    return _kept(('free', g['id']), (out,) + _stamp(os.path.join(out, 'nest_placements.csv')) + (_times(cfg)[1:],), make)


def _days(cfg, g):
    """{ISO day: programs, or {sheet: sheets} of a day not nested yet} of a plan, in date order"""
    if g['kind'] == 'free': return _free(cfg, g)
    out = dict(_estimate(cfg, *g['_base'][1:])) if g['_base'] else {}
    for _, path, folder in g.get('_nests', []): out.update(_plan_nest(cfg, path, folder))
    return {d: x for d, x in sorted(out.items()) if not g.get('_until') or d <= g['_until']}


# ---------------- whole assemblies (D259) ----------------
ORDERS = ('whole', 'plate')     # the order of a day's programs: whole assemblies first, or plate by plate as the nesting wrote them


def _key_of(x, thk): return x['model'], x['assy'], x['part'], round(float(thk), 3)


def _plan_lines(cfg, path, folder):
    """{ISO day: [row]} of the days this build made: what the lasers cut for the assemblies of that day, also the pieces an earlier day
    took (the ledger of the nesting), and the units the plan asks of each (demand_days.csv: an assembly all pulled ahead has no row of
    its own left). A piece pulled from a day that was not made here is of no line: that day's own build has it"""
    ledger = os.path.join(folder, '_run', 'out', 'pull_ahead.csv'); asked = os.path.join(folder, 'demand_days.csv'); dues = os.path.join(folder, 'demand_all.csv')
    def make():
        dates = dict(runner.built_days(folder)); due, units = {}, {}
        for r in _read(dues):
            k = (r.get('model'), r.get('mo'), r.get('assy'))
            if r.get('due'): due[k] = min(due.get(k) or r['due'], r['due'])
        for r in _read(asked): k = (r['day'], r['model'], r['mo'], r['assy']); units[k] = units.get(k, 0) + int(float(r['units'] or 0))
        out = {d: [] for d in dates.values()}

        def add(label, model, mo, assy, part, thk, qty, had, n):
            if label in dates and qty > 0:
                out[dates[label]].append(dict(model=model, mo=mo or '', assy=assy, order=0, part=_part(part), thk=thk, day=dates[label], due=due.get((model, mo or '', assy)) or dates[label],
                                              units=units.get((label, model, mo or '', assy)) or n, qty=qty, had=had))
        for r in plans.read_plan(cfg, path)['bodor']:
            if ' - pull-ahead from ' not in (r['Part'] or ''): add(r['Day'], r['Model (BOM)'], r['MO'], r['Assy'], r['Part'], r.get('Thk (mm)'), int(r.get('Qty (pcs)') or 0), int(r.get('Cut already (pcs)') or 0), int(r.get('Units') or 0))
        for r in _read(ledger): add(r['from_day'], r['model'], r['mo'], r['assy'], r['part'], r['thk_mm'], int(float(r['pieces'])), 0, 0)
        return out
    return _kept(('lines', folder), _stamp(os.path.join(cfg['library_root'], path), ledger, asked, dues), make)


def _free_lines(g):
    f = os.path.join(free_nest.ROOT, g['id'], 'job.json'); iso = g['made'][:10]
    def make():
        try:
            with open(f, encoding='utf-8') as x: lines = json.load(x)['lines']
        except (OSError, ValueError, KeyError): return {iso: []}
        of = lambda l: (l['model'], l.get('mo') or '', l['assy'], l.get('order') or 0); whole = {of(l) for l in lines if l.get('units')}        # loose parts alone are no assembly
        return {iso: [dict(model=l['model'], mo=l.get('mo') or '', assy=l['assy'], order=l.get('order') or 0, part=_part(l['part']), thk=l['thk'], day=iso, due=l.get('due') or iso, units=int(l.get('units') or 0), qty=int(l['qty']), had=0) for l in lines if of(l) in whole]}
    return _kept(('lines', g['id']), _stamp(f), make)


def _lines(cfg, g):
    """the assemblies a plan makes on the laser: a line for each order, assembly and day, as closing.py reads them"""
    if g['kind'] == 'free': by = _free_lines(g)
    else:
        by = {}
        for _, path, folder in ([g['_base']] if g['_base'] else []) + g.get('_nests', [])[::-1]:         # each day once: the plan's own rows, else those of its newest nesting
            for d, rows in _plan_lines(cfg, path, folder).items(): by.setdefault(d, rows)
    out = {}
    for d, rows in by.items():
        if g.get('_until') and d > g['_until']: continue
        for r in rows:
            l = out.setdefault((d, r['model'], r['mo'], r['assy'], r['order']), dict({k: r[k] for k in ('day', 'model', 'mo', 'assy', 'due', 'order')}, units=0, parts={}))
            k = _key_of(r, r['thk']); q, had = l['parts'].get(k, (0, 0)); l['units'] = max(l['units'], r['units']); l['parts'][k] = (q + r['qty'], had + r['had'])
    return [l for l in out.values() if l['units']]


def _as_cut(p):
    n = {}
    for x in p['parts']: k = _key_of(x, p['thk']); n[k] = n.get(k, 0) + x['qty']
    return dict(laser=p['machine'], plate=(p['material'], p['thk']), minutes=p['minutes'], runs=p['runs'], pieces=n)


def _turns(cfg, g, days, day, order=None):
    """a day's programs in the order to cut them: [(program, its turn on its laser, the assemblies whole once it is cut)]. It is worked out from the plan,
    the days before as cut: what is recorded meanwhile does not renumber the papers"""
    order = order or 'whole'
    if order not in ORDERS: raise ValueError(f'The order of the programs is one of {", ".join(ORDERS)}, not {order!r}')
    ps = days[day]; lines = _lines(cfg, g)
    def make():
        have = closing.collections.Counter()
        for d, x in days.items():
            if d >= day: continue
            if not isinstance(x, dict): have.update(closing.pieces(map(_as_cut, x)))
            else:
                for l in lines:
                    if l['day'] == d: have.update({k: q for k, (q, _) in l['parts'].items()})
        D = closing.Day([_as_cut(p) for p in ps], closing.units(lines), have)
        now = D.best() if order == 'whole' else list(range(len(ps)))
        return now, D.closes(now)
    marks = tuple((d, tuple((p['name'], p['mark'], p['runs']) for p in x) if not isinstance(x, dict) else None) for d, x in days.items() if d <= day)
    now, closes = _kept(('turns', g['id'], day, order), (marks, str(lines), _times(cfg)[1:]), make)
    turn, out = {}, []
    for i in now:
        m = ps[i]['machine']; turn[m] = turn.get(m, 0) + 1; n = {}
        for u in closes.get(i, []): k = (u['model'], u['mo'], u['assy']); n[k] = n.get(k, 0) + 1
        out.append((ps[i], turn[m], [dict(model=k[0], mo=k[1], assy=k[2], units=v) for k, v in n.items()]))
    return out


def _open(cfg, g, days, day, cuts, first=()):
    """the assemblies of a plan up to a day against what is recorded as cut: how many are whole, and of the others what each still
    lacks and in which programs that comes, in the order they are cut (first = the programs of this day in their turn)"""
    have, left = {}, {}
    for c in cuts:
        if c['plan'] != g['id']: continue
        for x in json.loads(c['pieces_json'] or '[]'): k = _key_of(x, c['thk_mm']); have[k] = have.get(k, 0) + x['qty'] * c['sheets']
    done = _done(cuts)
    for d, x in days.items():
        for p in [] if isinstance(x, dict) else first if d == day and first else x:
            n = p['runs'] - done.get((g['id'], d, p['name'], p['mark']), 0)
            for k, q in _as_cut(p)['pieces'].items() if n > 0 else (): left.setdefault(k, []).append([p['name'], q * n])

    def comes(k, n):            # taken from the next programs that hold it, so an assembly after this one is told of the ones after them
        out, ps = [], left.get(k, [])
        while n > 0 and ps:
            q = min(n, ps[0][1]); n -= q; ps[0][1] -= q; out.append(ps[0][0])
            if not ps[0][1]: ps.pop(0)
        return out
    rows = [l for l in closing.state(_lines(cfg, g), have) if l['day'] <= day]; out = []
    for l in rows:
        lacks = [dict(part=k[2], thk=k[3], pieces=n, programs=comes(k, n)) for k, n in sorted(l['lacks'].items(), key=lambda x: (-x[1], x[0]))]
        if l['whole'] < l['units']: out.append(dict({k: l[k] for k in ('model', 'mo', 'assy', 'order', 'day', 'due', 'units')}, open=l['units'] - l['whole'], lacks=lacks))
    return dict(units=sum(l['units'] for l in rows), whole=sum(l['whole'] for l in rows), open=sorted(out, key=lambda r: (len(r['lacks']), r['due'], r['model'], r['mo'], r['assy'])))


# ---------------- what was cut, what there is ----------------
def _cuts(conn, plan=None):
    """the cuts not taken back, oldest first"""
    return [dict(r) for r in conn.execute('SELECT * FROM program_cuts WHERE undone_at IS NULL' + (' AND plan=?' if plan else '') + ' ORDER BY id', (plan,) if plan else ())]


def _done(cuts):
    n = {}
    for c in cuts: k = (c['plan'], c['day'], c['program'], c['mark']); n[k] = n.get(k, 0) + c['sheets']
    return n


def on_hand(conn):
    """{(material, thickness, sheet): dict(have, at, actor, seen)} of the sheets somebody counted. have can go under 0: more was
    cut than there was, so the count was wrong. seen = the mark of the figure, for a screen that changes it: another one after every
    count, cut and take-back of that sheet"""
    last = {}
    for r in conn.execute('SELECT * FROM plate_counts ORDER BY id'):
        k = (r['material'], r['thk_mm'], r['sheet'])
        if r['kind'] == 'count': last[k] = dict(have=r['qty'], at=r['at'], actor=r['actor'], after=r['after_cut'], seen=r['id'])
        elif last.get(k, {}).get('have') is not None: last[k].update(have=last[k]['have'] + r['qty'], at=r['at'], actor=r['actor'], seen=r['id'])
    out = {k: v for k, v in last.items() if v['have'] is not None}
    moved = {}
    for c in conn.execute('SELECT id, material, thk_mm, sheet, sheets, undone_at FROM program_cuts'):
        k = (c['material'], c['thk_mm'], c['sheet']); m = moved.setdefault(k, [0, 0]); m[0] += 1; m[1] += bool(c['undone_at']); x = out.get(k)
        if x and c['id'] > x['after'] and not c['undone_at']: x['have'] -= c['sheets']
    for k, x in out.items(): x['seen'] = '.'.join(map(str, [x['seen']] + moved.get(k, [0, 0])))
    return out


def free(cfg, conn):
    """[dict(mat, thk, sheet, have, kept, free)] of every counted sheet: kept = what the accepted plans still cut of it, so a new
    nesting does not take it; and the plans that could not be read"""
    have, done = on_hand(conn), _done(_cuts(conn)); kept, unread = {}, []
    for o in _groups(cfg, conn).values() if have else ():
        if not o['live']: continue
        try:
            for _, k, n, _ in _left(o, _days(cfg, o), done): kept[k] = kept.get(k, 0) + n
        except Exception as e: unread.append(f"{o['name']}: {e}")
    return [dict(mat=k[0], thk=k[1], sheet=k[2], have=x['have'], kept=kept.get(k, 0), free=max(0, x['have'] - kept.get(k, 0))) for k, x in sorted(have.items())], unread


def _left(g, days, done):
    """[(ISO day, sheet, sheets still to cut, it is an estimate)] of a plan"""
    out = []
    for iso, d in days.items():
        need = {}
        if isinstance(d, dict): need = d
        else:
            for p in d:
                k = (p['material'], p['thk'], p['sheet']); need[k] = need.get(k, 0) + max(0, p['runs'] - done.get((g['id'], iso, p['name'], p['mark']), 0))
        out += [(iso, k, n, isinstance(d, dict)) for k, n in need.items()]
    return out


def _stock(cfg, conn, groups, g, days, day, cuts):
    """the plate of a plan's day against what there is: a row for each sheet the plan still needs or somebody counted"""
    have, done = on_hand(conn), _done(cuts); mine = _left(g, days, done) if g else []; others, unread = [], []
    for o in groups.values():
        if o['live'] and (not g or o['id'] != g['id']):
            try: others += [(iso, k, n, e, o['name']) for iso, k, n, e in _left(o, _days(cfg, o), done)]
            except Exception as e: unread.append(f"{o['name']}: {e}")
    rows = []
    for k in sorted({x[1] for x in mine} | set(have)):
        my = {iso: (n, e) for iso, kk, n, e in mine if kk == k}; h = have.get(k); first = None; taken = held = 0
        # an accepted plan's days share the plate by date with the other accepted ones; a plan not accepted comes after all of them
        before = lambda iso: sum(x[2] for x in others if x[1] == k and (not g['live'] or x[0] <= iso))
        for iso in sorted(my):
            n = my[iso][0]; held = before(iso)
            if h:
                short = min(n, max(0, held + taken + n - max(0, h['have'])))
                if short and first is None: first = dict(day=iso, short=short)
                if iso == day: today_short = short
            taken += n
        need, est = my.get(day, (0, False))
        rows.append(dict(material=k[0], thk=k[1], sheet=k[2], need=need, estimate=est, plan_need=taken, reserved=(before(max(my)) if my else sum(x[2] for x in others if x[1] == k)),
                         have=h and h['have'], counted_at=h and h['at'], counted_by=h and h['actor'], seen=h and h['seen'],
                         short=(today_short if h and day in my else 0 if h else None), first_short=first))
    return rows, sorted({x[4] for x in others}), unread


# ---------------- the page ----------------
def _public(p, cut):
    return dict({k: v for k, v in p.items() if not k.startswith('_')}, id=f"{p['name']}-{p['mark']}", cut=cut, left=max(0, p['runs'] - cut))


def _pick(groups, plan):
    if plan:
        g = groups.get(plan) or next((x for x in groups.values() if any(n[0] == plan for n in x.get('_nests', [])) or x['path'] and os.path.normcase(x['path']) == os.path.normcase(plan)), None)
        if g is None: raise FileNotFoundError(f'There is no nested or released plan {plan!r}')
        return g
    nested = [g for g in groups.values() if g['kind'] == 'free' or g.get('_nests')]
    return next((g for g in nested if g['live']), None) or next(iter(nested), None) or next(iter(groups.values()), None)


def view(cfg, conn, plan=None, day=None, order=None):
    """the page: the plans to pick from; of the one picked a day's programs by laser, with what fills the next shift, and its plate"""
    groups = _groups(cfg, conn); g = _pick(groups, plan); cuts = _cuts(conn)
    out = dict(plans=[dict({k: x[k] for k in ('id', 'kind', 'name', 'made', 'accepted', 'live', 'path')}, nested=x['kind'] == 'free' or bool(x.get('_nests'))) for x in groups.values()],
               plan=g and g['id'], day=None, days=[], order=order or 'whole', lasers=[], assemblies=None, other_cuts=[])
    days = _days(cfg, g) if g else {}
    done = _done(cuts)
    if days:
        left = {}
        for iso, _, n, _ in _left(g, days, done): left[iso] = left.get(iso, 0) + n
        if day and day not in days: raise FileNotFoundError(f'This plan has no day {day}')
        day = day or next((d for d in days if left.get(d) and not isinstance(days[d], dict)), None) or next((d for d in days if left.get(d)), None) or list(days)[-1]
        out['day'] = day
        out['days'] = [dict(day=d, nested=not isinstance(x, dict), sheets=sum(x.values()) if isinstance(x, dict) else sum(p['runs'] for p in x), left=left.get(d, 0)) for d, x in days.items()]
    _, _, mach = _times(cfg); mine = [c for c in cuts if g and c['plan'] == g['id']]
    turns = []
    if day and not isinstance(days[day], dict):
        turns = _turns(cfg, g, days, day, order)
        for p, turn, closes in turns:
            L = next((x for x in out['lasers'] if x['machine'] == p['machine']), None)
            if L is None:
                _, _, hours, name = mach.get(capacity._bodor_id(p['machine']), (1, 0, SHIFT_H, p['machine']))
                L = dict(machine=p['machine'], title=name, shift_h=hours, programs=[], _full=False, _min=0.0); out['lasers'].append(L)
            q = _public(p, done.get((g['id'], day, p['name'], p['mark']), 0)); q.update(turn=turn, closes=closes); need = q['left'] * (p['minutes'] or 0)
            q['cuts'] = [dict(id=c['id'], sheets=c['sheets'], minutes=c['minutes'], at=c['at'], actor=c['actor']) for c in mine if (c['day'], c['program'], c['mark']) == (day, p['name'], p['mark'])]
            if q['left'] and not L['_full']:            # the programs in their order until the shift is full; the first one always
                if L['_min'] and L['_min'] + need > L['shift_h'] * 60: L['_full'] = True
                else: L['_min'] += need
            q['next'] = bool(q['left']) and not L['_full']; L['programs'].append(q)
        out['lasers'] = [{k: v for k, v in L.items() if not k.startswith('_')} for L in sorted(out['lasers'], key=lambda x: x['machine'])]
    if day: out['assemblies'] = _open(cfg, g, days, day, cuts, [p for p, *_ in turns])
    laid = {(d, p['name'], p['mark']) for d, x in days.items() if not isinstance(x, dict) for p in x}      # cut of a layout the plan has no more
    out['other_cuts'] = [dict(id=c['id'], program=c['program'], day=c['day'], sheets=c['sheets'], at=c['at']) for c in mine if (c['day'] == day or c['day'] not in days) and (c['day'], c['program'], c['mark']) not in laid]
    out['stock'], out['reserved_by'], out['unread'] = _stock(cfg, conn, groups, g, days, day, cuts)
    return out


def _spoken(name):
    """(name, mark or None) of a program as it is written on a paper, said by a person, or the name of its cutting file"""
    s = re.sub(r'[\s_/·.]+', '-', str(name or '').strip()).upper()
    m = re.fullmatch(r'(F\d{4}-\d{4}|\d{1,2}-?[A-Z]{3})-?N0*(\d+)-?L0*(\d+)(?:-([0-9A-F]{4}))?', s)
    if not m: return None
    day = m[1] if m[1][0] == 'F' else re.sub(r'(\d+)-?([A-Z]{3})', lambda x: f'{int(x[1]):02d}{x[2]}', m[1])
    return f'{day}-N{int(m[2]):02d}-L{int(m[3]):02d}', m[4] and m[4].lower()


def find(cfg, conn, name, plan=None):
    """(its plan, the program) by the name on its paper, with or without the mark, or by its file's name. Of several plans with
    that name the accepted one that is being cut stands first; else it is asked which"""
    groups = _groups(cfg, conn); said = _spoken(name); stem = re.sub(r'\.dxf$', '', str(name or '').strip(), flags=re.I).lower(); hit, unread = [], []
    for g in [_pick(groups, plan)] if plan else groups.values():
        try: days = _days(cfg, g)
        except Exception as e: unread.append(f"{g['name']}: {e}"); continue
        for ps in days.values():
            for p in [] if isinstance(ps, dict) else ps:
                if said and p['name'].upper() == said[0] and said[1] in (None, p['mark']) or p['file'] and os.path.splitext(p['file'])[0].lower() == stem: hit.append((g, p))
    if len(hit) > 1 and sum(g['live'] for g, _ in hit) == 1: hit = [x for x in hit if x[0]['live']]
    if not hit: raise FileNotFoundError(f'No program is named {name!r} in the nestings of today' + (f'. Not read: {"; ".join(unread)}' if unread else '') + ('. The mark at its end is of another nesting: the day was nested again after that paper' if said and said[1] else ''))
    if len(hit) > 1: raise ValueError(f'{len(hit)} plans have a program {name}: say which plan (' + '; '.join(f"{g['id']} {g['name']}, {p['name']}-{p['mark']}" for g, p in hit) + ')')
    return hit[0]


def program(cfg, conn, name, plan=None):
    g, p = find(cfg, conn, name, plan)
    mine = [c for c in _cuts(conn, g['id']) if (c['day'], c['program'], c['mark']) == (p['day'], p['name'], p['mark'])]
    return dict(_public(p, sum(c['sheets'] for c in mine)), plan=g['id'], plan_name=g['name'], cuts=[{k: c[k] for k in ('id', 'at', 'actor', 'sheets', 'minutes')} for c in mine])


def papers(cfg, conn, names, plan=None, order=None):
    """(PDF, its file name) of these programs' papers, a page each"""
    from . import sheet_paper
    names = [x for x in (names.split(',') if isinstance(names, str) else names or []) if x.strip()]
    if not names: raise ValueError('Pick at least one program')
    if len(names) > 100: raise ValueError('At most 100 papers at a time')
    done, turns, got = {}, {}, []
    for n in names:
        g, p = find(cfg, conn, n, plan); at = (g['id'], p['day'])
        if at not in turns: turns[at] = _turns(cfg, g, _days(cfg, g), p['day'], order)
        _, turn, closes = next(x for x in turns[at] if (x[0]['name'], x[0]['mark']) == (p['name'], p['mark'])); of = sum(x[0]['machine'] == p['machine'] for x in turns[at])
        if g['id'] not in done: done[g['id']] = _done(_cuts(conn, g['id']))
        got.append((dict(_public(p, done[g['id']].get((g['id'], p['day'], p['name'], p['mark']), 0)), turn=turn, of=of, closes=closes, plan_name=g['name'], title=_times(cfg)[2].get(capacity._bodor_id(p['machine']), (0, 0, 0, p['machine']))[3]), pieces(p)))
    return sheet_paper.pdf(got), f"Papers_{got[0][0]['name']}{f'_and_{len(got) - 1}_more' if len(got) > 1 else ''}.pdf"


# ---------------- changes ----------------
def _whole(v, what, lo, hi):
    if isinstance(v, bool) or v is None or isinstance(v, str) and not v.strip(): raise ValueError(f'{what}: a whole number is needed')
    try: x = float(v)
    except (TypeError, ValueError): raise ValueError(f'{what}: {v!r} is not a number')
    if not (math.isfinite(x) and x == int(x) and lo <= x <= hi): raise ValueError(f'{what}: {v!r} is not a whole number from {lo} to {hi}')
    return int(x)


def _took(v):
    if v is None or v == '': return None
    try: x = float(v)
    except (TypeError, ValueError): x = math.nan
    if isinstance(v, bool) or not (math.isfinite(x) and 0 < x <= MAX_MINUTES): raise ValueError(f'Minutes: {v!r} is not a number over 0')
    return round(x, 1)


def _key(b):
    mat = ' '.join(str(b.get('material') or '').split()); m = re.fullmatch(r'\s*(\d{3,5})\s*[x×X*]\s*(\d{3,5})\s*', str(b.get('sheet') or ''))
    try: thk = float(b.get('thk'))
    except (TypeError, ValueError): thk = math.nan
    mat = next((x for x in MATERIALS if x.lower() == mat.lower()), None)
    if not mat: raise ValueError(f'Material: {b.get("material")!r} is not one of {", ".join(MATERIALS)}')
    if not (math.isfinite(thk) and 0 < thk <= 100): raise ValueError(f'Thickness: {b.get("thk")!r} is not a number of mm')
    if not m: raise ValueError(f'Sheet size: {b.get("sheet")!r} is not like 1220x2440')
    return mat, thk, _size(b['sheet'])


def set_stock(conn, b, by='Beda (app)'):
    """what a person says of one sheet: count = there are so many now (null: not followed any more), or received = so many came in.
    seen = the mark of the figure the screen showed (null: none); another one there now is not written over"""
    k = _key(b)
    if ('count' in b) == ('received' in b): raise ValueError('Give count (how many there are) or received (how many came in)')
    kind = 'count' if 'count' in b else 'received'
    qty = None if kind == 'count' and b['count'] is None else _whole(b[kind], 'Sheets', 0 if kind == 'count' else 1, MAX_SHEETS)
    with backlog.Tx(conn):
        now = on_hand(conn).get(k)
        if 'seen' in b and (now and now['seen']) != b['seen']:
            raise RuntimeError(f"{k[0]} {k[1]:g} mm {k[2]} was changed meanwhile: {'not counted' if not now else now['have']} now. Look again, nothing was saved")
        if kind == 'received' and not now: raise ValueError(f'{k[0]} {k[1]:g} mm {k[2]} was never counted: say how many there are first')
        last = conn.execute('SELECT COALESCE(MAX(id), 0) FROM program_cuts').fetchone()[0]
        conn.execute('INSERT INTO plate_counts (at, actor, material, thk_mm, sheet, kind, qty, after_cut) VALUES (?,?,?,?,?,?,?,?)', (db.now_utc(), by, *k, kind, qty, last))
        new = on_hand(conn).get(k)
        db._audit(conn, by, 'plate_counts', f'{k[0]}/{k[1]:g}/{k[2]}', 'update', dict(have=now and now['have']), dict(have=new and new['have'], **{kind: qty}), 'app')
    return dict(material=k[0], thk=k[1], sheet=k[2], have=new and new['have'], seen=new and new['seen'])


def stock_list(cfg, conn):
    """every sheet that was counted, with its last 200 changes: counts, what came in, what was cut"""
    rows = [dict(material=k[0], thk=k[1], sheet=k[2], have=v['have'], at=v['at'], actor=v['actor'], seen=v['seen']) for k, v in sorted(on_hand(conn).items())]
    moves = [dict(r) for r in conn.execute("""SELECT * FROM (
        SELECT at, actor, material, thk_mm AS thk, sheet, kind AS what, qty, '' AS program FROM plate_counts
        UNION ALL SELECT at, actor, material, thk_mm, sheet, 'cut', -sheets, program FROM program_cuts
        UNION ALL SELECT undone_at, undone_by, material, thk_mm, sheet, 'taken back', sheets, program FROM program_cuts WHERE undone_at IS NOT NULL)
        ORDER BY at DESC LIMIT 200""")]
    return dict(stock=rows, moves=moves)


def set_done(cfg, conn, name, sheets=None, minutes=None, plan=None, cut_before=None, by='Beda (app)'):
    """sheets of a program are cut (none said: all that is left), and the minutes they took, when known. cut_before = how many the screen
    showed as cut: another number there now means somebody else recorded it"""
    g, p = find(cfg, conn, name, plan); took = _took(minutes)
    each = {}
    for x in p['parts']: k = (x['model'], x['mo'], x['assy'], x['part']); each[k] = each.get(k, 0) + x['qty']
    with backlog.Tx(conn):
        cut = _done(_cuts(conn, g['id'])).get((g['id'], p['day'], p['name'], p['mark']), 0); left = p['runs'] - cut
        if cut_before is not None and _whole(cut_before, 'cut_before', 0, MAX_SHEETS) != cut: raise RuntimeError(f"{p['name']} was changed meanwhile: {cut} of {p['runs']} sheets are cut. Look again, nothing was saved")
        if left <= 0: raise RuntimeError(f"All {p['runs']} sheets of {p['name']} are recorded as cut already")
        n = left if sheets in (None, '') else _whole(sheets, 'Sheets cut', 1, MAX_SHEETS)
        if n > left: raise ValueError(f"{p['name']} has {left} sheet{'s'[:left != 1]} left to cut, not {n}")
        rec = dict(at=db.now_utc(), actor=by, plan=g['id'], day=p['day'], program=p['name'], mark=p['mark'], file=p['file'], machine=p['machine'], material=p['material'], thk_mm=p['thk'],
                   sheet=p['sheet'], sheets=n, minutes=took, planned_min=p['minutes'], pieces_json=json.dumps([dict(zip(('model', 'mo', 'assy', 'part'), k), qty=q) for k, q in each.items()], ensure_ascii=False))
        rid = conn.execute(f"INSERT INTO program_cuts ({','.join(rec)}) VALUES ({','.join('?' * len(rec))})", list(rec.values())).lastrowid
        db._audit(conn, by, 'program_cuts', str(rid), 'insert', None, {k: v for k, v in rec.items() if k != 'pieces_json'}, 'app')
    now = on_hand(conn).get((p['material'], p['thk'], p['sheet']))
    return dict(id=rid, program=p['name'], plan=g['id'], sheets=n, minutes=took, cut=cut + n, left=left - n, have=now and now['have'])


def _cut_row(conn, cid):
    r = conn.execute('SELECT * FROM program_cuts WHERE id=?', (_whole(cid, 'id', 1, 10 ** 12),)).fetchone()
    if r is None: raise FileNotFoundError(f'There is no recorded cut {cid}')
    if r['undone_at']: raise RuntimeError('This was taken back already')
    return dict(r)


def set_time(conn, cid, minutes, by='Beda (app)'):
    """what the sheets of a recorded cut took (null: not known)"""
    took = _took(minutes)
    with backlog.Tx(conn):
        r = _cut_row(conn, cid); conn.execute('UPDATE program_cuts SET minutes=? WHERE id=?', (took, r['id']))
        db._audit(conn, by, 'program_cuts', str(r['id']), 'update', dict(minutes=r['minutes']), dict(minutes=took), 'app')
    return dict(id=r['id'], program=r['program'], sheets=r['sheets'], minutes=took)


def undo(conn, cid, by='Beda (app)'):
    """a recorded cut was not so: its sheets are to cut again, and back in the plate, unless it was counted since (the count was true
    when it was made)"""
    with backlog.Tx(conn):
        r = _cut_row(conn, cid)
        from . import plan_change
        if r['id'] <= plan_change.settled(conn, r['plan']): raise RuntimeError(f"A plan that was accepted since counts with what was cut of {r['plan']}, so it cannot be taken back: its pieces would be in no plan. Nest or plan the missing pieces instead")
        k = (r['material'], r['thk_mm'], r['sheet']); a = on_hand(conn).get(k)
        conn.execute('UPDATE program_cuts SET undone_at=?, undone_by=? WHERE id=?', (db.now_utc(), by, r['id']))
        b = on_hand(conn).get(k); db._audit(conn, by, 'program_cuts', str(r['id']), 'update', dict(undone=False), dict(undone=True), 'app')
    return dict(id=r['id'], program=r['program'], sheets=r['sheets'], have=b and b['have'], given_back=bool(a and b['have'] != a['have']))


def cuts(conn, plan=None):
    """every recorded cut that was not taken back, newest first"""
    return [dict({k: v for k, v in c.items() if k not in ('pieces_json', 'undone_at', 'undone_by')}, pieces=json.loads(c['pieces_json'])) for c in reversed(_cuts(conn, plan))]


# ---------------- before a nesting is made again or deleted ----------------
def cut_sheets(conn, plan):
    """{ISO day: sheets recorded as cut} of a plan"""
    out = {}
    for c in _cuts(conn, plan): out[c['day']] = out.get(c['day'], 0) + c['sheets']
    return out


def _refuse(got, what):
    if got: raise CutAlready(f"{sum(got.values())} sheet(s) of {', '.join(sorted(got))} are recorded as cut on Today. {what} their pieces again, so they would be cut twice")


def before_nest(conn, plan, days):
    """days with something cut are not nested again unsaid. A day takes pieces of the days after it too (D184), so those count"""
    _refuse({d: n for d, n in cut_sheets(conn, plan).items() if not days or d >= min(days)}, 'A new nesting can lay')


def before_replan(conn, plan, frozen):
    """nor are the days after the one a plan keeps planned again: Done is no actual cut, so the new plan would take those units"""
    _refuse({d: n for d, n in cut_sheets(conn, plan).items() if d > frozen}, 'A new plan of those days takes')


def why_kept(conn, ids):
    """why a plan or a free nesting is not deleted while sheets are recorded as cut from it, None when none are"""
    n = sum(sum(cut_sheets(conn, i).values()) for i in ids if i)
    return f"{n} sheet{'s'[:n != 1]} {'is' if n == 1 else 'are'} recorded as cut from it, so it cannot be deleted: its papers say what was in them. Take them back on Today first if they were not cut" if n else None
