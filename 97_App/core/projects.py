"""Projects: the combined drawing of a model, uploaded once, is the source of its sheet parts (docs/tasks/README.md, T015, T016).

Data, in 97_App/data/projects/<model>/: project.json (which version is in use: none, or 0 = today's data again) and one folder a
version: drawing.dwg / .dxf (as it came), version.json (file, day, the version before it), read.json (what the reader found),
answers.json (what a person answered, each with a number that grows), confirmed.json (the list, once; never written again). A version is never
changed after it was confirmed: another list is another version. Nothing is deleted here, and today's data (10_TX_Library) is only read.

The reader is a program of its own (python -m nestlab.geometry … --project), one at a time, held to a time, so a drawing that breaks
it does not reach the planner. A drawing says shapes, thickness and material; pieces for a unit and the assembly are proposed from
today's data. A solid rectangle goes to the saw, whatever its size, until a person gives it to the laser. All of it counts only once a
person confirmed the list."""
import atexit, bisect, datetime as dt, hashlib, json, math, os, re, shutil, subprocess, threading, uuid
from collections import Counter, defaultdict
from . import project_lines
from .common import DATA_DIR, background, end_tree, read_csv

ROOT = os.path.join(DATA_DIR, 'projects')
MODEL = re.compile(r'\d{5}E\d{2}M\d{2}')            # H002: nothing else becomes a folder
READ_SECONDS = 180
SAME_AREA, PLAIN = 0.03, 0.9                         # a row's area says the same within 3 %; a part that fills less of its rectangle is a shape: its size alone does not tell what it is
FIT = 2.0                                           # mm: a drawn part and a row of today's data this close in length and width are the same size
GROUPS = ('TN', 'TC', 'CF', 'CB')
MACHINES = ('laser', 'saw', 'none')
MATERIALS = ('MS', 'SS', 'GI', 'AL', 'ALUZINC')
MOST_PIECES = 1000
_L = threading.RLock()
_READ = dict(id=None, proc=None)
_IN = {}                                            # uploads of this run of the app: read, not yet kept
_DATA = dict(sign=None, rows=None)
_SEEN = {}                                          # {(model, version): (what it was counted from, {parts, open})}
_CLOSED = threading.Event()


# ---------------------------------------------------------------- files

def _load(path, other=None):
    try:
        with open(path, encoding='utf-8') as f: return json.load(f)
    except FileNotFoundError: return other


def _save(path, data):
    tmp = f'{path}.{uuid.uuid4().hex[:8]}.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8') as f: json.dump(data, f, ensure_ascii=False); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp): os.remove(tmp)
        raise


def _now(): return dt.datetime.now().isoformat(timespec='seconds')


def _model(model):
    m = str(model or '').strip().upper()
    if not MODEL.fullmatch(m): raise ValueError(f'{str(model or "")[:40]!r} is no model: it is written like 12345E11M11')
    return m


def _versions(model):
    try: names = os.listdir(os.path.join(ROOT, model))
    except FileNotFoundError: return []
    return sorted(int(n) for n in names if n.isdigit() and os.path.isfile(os.path.join(ROOT, model, n, 'version.json')))


def _at(model, version, name=''):
    """the folder of a version, or a file in it"""
    model = _model(model)
    if isinstance(version, bool) or not str(version).isdigit() or int(version) not in _versions(model): raise FileNotFoundError(f'{model} has no version {version}')
    return os.path.join(ROOT, model, str(int(version)), name) if name else os.path.join(ROOT, model, str(int(version)))


def sign(model, version):
    """changes when what the drawing says is read otherwise: another answer"""
    try: s = os.stat(_at(model, version, 'answers.json')); return s.st_mtime_ns, s.st_size
    except FileNotFoundError: return ()


def _project(model): return _load(os.path.join(ROOT, model, 'project.json'), {}) | {}


# ---------------------------------------------------------------- today's data, only read

def material(text):
    """the library writes a material in many ways; the plan of the sheets knows these"""
    t = re.sub(r'\s+', ' ', str(text or '')).upper()
    if re.search(r'(?<![A-Z])S\.? ?S(?![A-Z])|STAINLESS', t): return 'SS'
    if 'ALUZ' in t: return 'ALUZINC'
    if re.search(r'(?<![A-Z])ALU?(?![A-Z])|ALUMIN', t): return 'AL'
    return 'GI' if re.search(r'(?<![A-Z])G\.? ?I(?![A-Z])', t) else 'MS'


def _number(x):
    try: return float(x)
    except (TypeError, ValueError): return None


def _of_laser(r): return r['machine'].startswith('Bodor laser')


def sheet_part(r):
    """a row of today's data that a drawing takes the place of: whatever the laser is said to cut, and what the saw cuts of a sheet"""
    return _of_laser(r) or 'saw' in r['machine'].lower() and r['kind'] in ('Sheet part', 'Flat bar')


def rows(cfg):
    """the sheet parts of today's data, [{id, model, name, group, assembly, thickness, material, length, width, area, pieces, machine}]: what the
    laser cuts, and what the saw cuts of a sheet"""
    path = os.path.join(cfg['library_root'], '10_TX_Library', 'tx_cut_parts.csv')
    sign = (path, os.stat(path).st_mtime_ns, os.stat(path).st_size)
    with _L:
        if _DATA['sign'] != sign:
            out = []
            for r in read_csv(path)[1]:
                laser = _of_laser(r)
                if not sheet_part(r) or not r['in_cut_set'].strip().startswith('Yes'): continue
                a, b = _number(r['L_mm']), _number(r['W_mm'])
                out.append(dict(id=r['part_id'], model=r['model_id'], name=r['part_name'], group=r['plan_group'].strip(), assembly=r['assembly'].strip(), thickness=_number(r['thk_mm']), material=material(r['material']),
                                length=max(a, b) if a and b else None, width=min(a, b) if a and b else None, area=_number(r.get('area_mm2')), pieces=_number(r['qty_per_unit']), machine='laser' if laser else 'saw'))
            _DATA.update(sign=sign, rows=out)
        return _DATA['rows']


# ---------------------------------------------------------------- an upload is read, then kept

def upload(cfg, name, body):
    """-> {id}: the reading runs by itself, reading(id) says how it stands. Refused: nothing is kept"""
    name = re.sub(r'[\x00-\x1f<>:"/\\|?*]', '_', os.path.basename(str(name or '').replace('\\', '/'))).strip()[-120:]
    ext = os.path.splitext(name)[1].lower()
    if ext not in ('.dxf', '.dwg'): raise ValueError('A drawing is a DXF or a DWG file')
    if not body: raise ValueError('The file is empty')
    if ext == '.dwg' and not body.startswith(b'AC10'): raise ValueError('This file is no DWG drawing. Save it as DXF and upload that')
    with _L:
        if _READ['id']: raise RuntimeError('Another drawing is being read now: a moment, then upload again')
        _tidy()
        id = uuid.uuid4().hex; d = _incoming(id); os.makedirs(d)
        with open(os.path.join(d, 'drawing' + ext), 'wb') as f: f.write(body)
        _IN[id] = dict(state='reading', file=name, ext=ext, sha256=hashlib.sha256(body).hexdigest(), size=len(body), at=_now(), why='')
        _READ.update(id=id, proc=None)
    threading.Thread(target=_read, args=(cfg, id), daemon=True).start()
    return dict(id=id)


def _incoming(id): return os.path.join(ROOT, '.incoming', id)


def _tidy():
    """uploads that nobody kept: those of an earlier run of the app, and all but the newest 100 of this one (several drawings are uploaded at
    once, and one without a model waits for a person). What was said of an upload that is gone is kept longer, it takes no room"""
    for id in [i for i, x in _IN.items() if x['state'] == 'read'][:-100] + list(_IN)[:-400]: _drop(id)
    try: names = os.listdir(os.path.join(ROOT, '.incoming'))
    except FileNotFoundError: return
    for n in names:
        if n not in _IN: shutil.rmtree(_incoming(n), ignore_errors=True)


def _drop(id): _IN.pop(id, None); shutil.rmtree(_incoming(id), ignore_errors=True)


def _read(cfg, id):
    x, d = _IN[id], _incoming(id); out, log, late = os.path.join(d, 'read.json'), os.path.join(d, 'read.log'), False
    try:
        cmd, own = background([cfg['python'], '-m', 'nestlab.geometry', os.path.join(d, 'drawing' + x['ext']), '--project', out])
        if os.name != 'nt': own['start_new_session'] = True
        env = {k: v for k, v in os.environ.items() if not k.startswith('ANTHROPIC') and k != 'PLANNING_SHARED_KEY'}          # a reader needs no keys
        with open(log, 'w', encoding='utf-8') as f:
            with _L:
                if _CLOSED.is_set(): return
                p = _READ['proc'] = subprocess.Popen(cmd, cwd=cfg['engine_dir'], env=env | {'PYTHONUTF8': '1', 'TMPDIR': d}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=f, **own)
            try: p.wait(READ_SECONDS)
            except subprocess.TimeoutExpired: late = True; end_tree(p); p.wait()
        found = _load(out) if p.returncode == 0 else None
        if found is None:
            with open(log, encoding='utf-8', errors='replace') as f: said = (f.read().strip().splitlines() or [''])[-1]
            why = f'The drawing could not be read in {READ_SECONDS // 60} minutes' if late else 'This DWG could not be opened' if x['ext'] == '.dwg' else 'This file could not be read as a drawing'
            print('Project drawing not read:', said[:300])
            raise ValueError(why + ('. Save it as DXF and upload that' if x['ext'] == '.dwg' else '. Save it again as DXF (2010 or later) and upload that'))
        if not found['parts'] and not found['gaps'] and not any(x['parts'] for x in found['left_out']): raise ValueError('No part was found in this drawing: nothing in it closes to an outline')
        found['source'] = x['file']; found['sha256'] = x['sha256']; _save(out, found)
        with _L: x.update(state='read', model=found['model'], units=found['units'], parts=len(found['parts']))
    except ValueError as e:
        with _L: x.update(state='refused', why=str(e)); shutil.rmtree(d, ignore_errors=True)
    except Exception as e:
        print('Project drawing not read:', repr(e))
        with _L: x.update(state='refused', why='The drawing could not be read here'); shutil.rmtree(d, ignore_errors=True)
    finally:
        with _L: _READ.update(id=None, proc=None)


def reading(cfg, id):
    x = _IN.get(id)
    if x is None: raise FileNotFoundError('This upload is gone: upload the drawing again')
    out = {k: x.get(k) for k in ('state', 'file', 'why', 'model', 'units', 'parts')} | dict(id=id)
    if x['state'] == 'read': out['known'] = x['model'] in {r['model'] for r in rows(cfg)} if x['model'] else None
    return out


def named(id): return (_IN.get(id) or {}).get('file') if isinstance(id, str) else None


def drop(cfg, id):
    with _L:
        if _READ['id'] == id: end_tree(_READ['proc'])
        else: _drop(id)
    return dict(ok=True)


def keep(cfg, id, model):
    """the upload becomes the model's next version, with the answers of the one before for the parts that are the same. The same file
    as the newest version is that version; the file of an earlier one takes that one up again, with its own answers"""
    model = _model(model)
    with _L:
        x = _IN.get(id)
        if x and x.get('kept') and x['kept']['model'] == model: return x['kept']         # pressed twice
        if x is None or x['state'] != 'read': raise FileNotFoundError('This upload is gone: upload the drawing again')
        vs = _versions(model)
        like = next((v for v in reversed(vs) if _load(_at(model, v, 'version.json'))['sha256'] == x['sha256']), None)
        if like and like == vs[-1]: return _kept(id, dict(model=model, version=like, same=True))
        v = _add(model, _incoming(id), {k: x[k] for k in ('file', 'ext', 'sha256', 'size')}, _load(os.path.join(_incoming(id), 'read.json')), like or (vs[-1] if vs else None))
        return _kept(id, dict(model=model, version=v, same=False))


def _kept(id, said): _IN[id].update(state='kept', kept=said); shutil.rmtree(_incoming(id), ignore_errors=True); return said


def _add(model, source, said, found, before):
    """a new version from the drawing in `source`, with the answers of version `before`; all of its files stand before version.json makes it one"""
    v = max(_versions(model), default=0) + 1; d = os.path.join(ROOT, model, str(v))
    shutil.rmtree(d, ignore_errors=True); os.makedirs(d)                    # no version.json: what an app that ended in between left
    shutil.copyfile(os.path.join(source, 'drawing' + said['ext']), os.path.join(d, 'drawing' + said['ext']))
    old, said_before = (_load(_at(model, before, 'read.json')), _answers(model, before)) if before else (None, {})
    same, lost, placed = _same(old, found, said_before) if before else ({}, 0, ())
    answers, less = _carried(said_before, old, found, same, placed) if before else ({}, 0); lost += less
    _save(os.path.join(d, 'read.json'), found)
    _save(os.path.join(d, 'answers.json'), answers)
    _save(os.path.join(d, 'version.json'), dict(said, at=_now(), before=before, same=same, lost=lost))
    return v


def change(cfg, model, version, newest):
    """a confirmed list is not changed, and an earlier version is not confirmed: the same drawing as a new version, its answers with it.
    newest: the newest version the page knew, so that a second press makes no second one"""
    model = _model(model)
    with _L:
        d, vs = _at(model, version), _versions(model); said = _load(os.path.join(d, 'version.json'))
        if newest != vs[-1]: raise RuntimeError(f'There is a version {vs[-1]} already: open that')
        if int(version) == newest and not os.path.isfile(os.path.join(d, 'confirmed.json')): return dict(model=model, version=newest)
        return dict(model=model, version=_add(model, d, {k: said[k] for k in ('file', 'ext', 'sha256', 'size')}, _load(os.path.join(d, 'read.json')), int(version)))


# ---------------------------------------------------------------- the same part in another version

def _shape(key): return key.partition('-')[0]


def _all(found): return [*found['parts'], *(p for x in (*found['gaps'], *found['left_out']) for p in (*x['parts'], *x.get('holds', ())))]


def _same(old, new, answers):
    """({part of the new version: the same part of the old one}, how many could not be told apart though one of them was answered, those
    found by their place): of one
    shape, and moved as most of the drawing was; or at the same place; or where its heading, or one answer for all of them, leaves no question"""
    was, now, out, lost = defaultdict(list), defaultdict(list), {}, 0; placed = set()
    for p in _all(old): was[_shape(p['key'])].append(p)
    for p in _all(new): now[_shape(p['key'])].append(p)
    by = lambda p, q: (p['box'][0] - q['box'][0], p['box'][1] - q['box'][1])
    under = lambda p: (p['column'], p['nearest'])
    value = lambda q: json.dumps((answers.get('part:' + q['key']) or {}).get('value'), sort_keys=True)
    jumps = Counter(tuple(round(x) for x in by(p, q)) for shape, ps in now.items() for p in ps for q in was.get(shape, []))
    jump = max(jumps, key=lambda j: (jumps[j], -abs(j[0]) - abs(j[1]), j), default=(0, 0))
    if jumps[jump] * 2 <= len(_all(new)): jump = (0, 0)                                            # no more than chance
    for shape, ps in now.items():
        ps, qs = list(ps), list(was.get(shape, []))

        def pair(p, q): out[p['key']] = q['key']; ps.remove(p); qs.remove(q)
        for go in (jump, (0, 0)):
            for p in list(ps):
                q = next((q for q in qs if math.dist(by(p, q), go) <= 2), None)
                if q: pair(p, q)
        placed |= {p['key'] for p in now[shape] if p['key'] in out}
        for same_heading in (True, False):
            for p in list(ps):
                like = [q for q in qs if not same_heading or under(q) == under(p)]
                if like and len({value(q) for q in like}) == 1: pair(p, like[0])
        if any((answers.get('part:' + q['key']) or {}).get('value') for q in qs): lost += len(ps)
    return out, lost, placed


def _carried(answers, old, found, same, placed):
    """(the answers of the new version, how many parts lost the lines that were taken off them): an answer about a part goes with the part
    where the drawing says of it what it said"""
    was, lost = {p['key']: p for p in _all(old)}, 0
    size = {g['key']: g['size'] for g in old['gaps']}
    places = {'left:' + x['key'] for x in found['left_out']} | {'gap:' + g['key'] for g in found['gaps'] if abs(size.get(g['key'], -1) - g['size']) < 0.01}
    out = {k: dict(a, rev=1) for k, a in answers.items() if k == 'title' and a.get('of') == found['model'] or k in places}
    for p in _all(found):
        a = answers.get('part:' + same.get(p['key'], ''))
        if not a or not a.get('value'): continue
        if a['value'].get('lines'):
            now = project_lines.carry(was[same[p['key']]], p, a['value']['lines']); lost += now is None; a = dict(a, value={k: v for k, v in a['value'].items() if k != 'lines'} | ({} if now is None else dict(lines=now)))
            if not a['value']: continue
        if a.get('of') == [p['column'], p['nearest']]: out['part:' + p['key']] = dict(a, rev=1)
        elif stays := {k: v for k, v in a['value'].items() if k in ('machine', 'lines') or k == 'out' and p['key'] in placed}: out['part:' + p['key']] = dict(a, rev=1, value=stays, of=[p['column'], p['nearest']])      # another heading: what was said of its shape still holds
    return out, lost


# ---------------------------------------------------------------- what the drawing does not say is proposed

def _answers(model, version): return _load(_at(model, version, 'answers.json'), {})


def _sized(p, r):
    """a part and a row of the data (or another part) are of one size. The data has a shape's box as it is drawn, which is not its least
    rectangle where that lies slanted: either will do. A plain rectangle has one size however it lies"""
    if r['length'] is None: return False
    b = p['box']; drawn = sorted((b[2] - b[0], b[3] - b[1]), reverse=True)
    return any(abs(r['length'] - a) <= FIT and abs(r['width'] - w) <= FIT for a, w in ((p['length'], p['width']), *([] if _plain(p) else [drawn])))


def _near(data, model):
    """part -> the rows of the data that can matter to it, in the data's order: this model's, and those of others about as long. Looking at
    every row for every part took a second for eight projects"""
    mine = [i for i, r in enumerate(data) if r['model'] == model]; long = sorted((r['length'], i) for i, r in enumerate(data) if r['length'] is not None)

    def near(p):
        b = p['box']; at = set(mine)
        for a in {p['length'], max(b[2] - b[0], b[3] - b[1])}: at.update(i for _, i in long[bisect.bisect_left(long, (a - FIT - .001, 0)):bisect.bisect_right(long, (a + FIT + .001, 0))])
        return [data[i] for i in sorted(at)]
    return near


def _fits(p, r): return _sized(p, r) and not (r.get('area') and abs(r['area'] - p['area']) > SAME_AREA * r['area'])          # an area that both have decides against it


def _plain(p): return p['area'] >= PLAIN * p['length'] * p['width']


def _stock(s): return None if s is None else (s[0], material(s[1]))


def _said(r): return dict(row=r['id'], name=r['name'], pieces=r['pieces'], group=r['group'], assembly=r['assembly'], thickness=r['thickness'], material=r['material'], machine=r['machine'])


def _stock_choice(t, m): return dict(thickness=t, material=m, value=dict(thickness=t, material=m))


def _whole(n): return n is not None and n >= 1 and n == int(n)


LARGEST = 2999.0, 1499.0                       # mm that the largest sheet holds, 3000 x 1500 less its least edge on both sides (NR23)


def _too_large(p): return max(p['length'], p['width']) > LARGEST[0] or min(p['length'], p['width']) > LARGEST[1]


def _machine(p, said):
    """a part larger than every sheet stays in the project and is not cut by the laser: it would stop every nesting it stands in. The saw takes any size"""
    return 'none' if said == 'laser' and _too_large(p) else said


def _part(p, a, model, data, taken=(), alone=True, held=()):
    """(the part as it stands now, its question or None). a: what a person answered of it; taken: rows of the data that another part was
    answered with; held: those of them that it counted together with its own, so nobody else takes them; alone: no other outline of this size is drawn"""
    here = [r for r in data if r['model'] == model and _fits(p, r)]; odd = [] if here else [r for r in data if r['model'] == model and _sized(p, r)]; own = [r for r in here if r['id'] not in held]; free = lambda rs: [r for r in rs if r['id'] not in taken] or rs
    out = dict({k: p[k] for k in ('key', 'box', 'length', 'width', 'area', 'cut', 'holes', 'islands', 'solid', 'notes', 'outline', 'inside')}, letters=p.get('letters', []), erased=[], marks=[], thickness=None, material=None, pieces=None, group=None, assembly='',
               machine=_machine(p, a.get('machine') or ('saw' if p['solid'] else 'laser')), name='', row=None, basis='', answered=sorted(a))
    col, near = _stock(p['column']), _stock(p['nearest'])
    elsewhere = [] if own or odd else [r for r in data if r['model'] != model and _fits(p, r) and (_plain(p) or r['area'])]                # a size that no row of this model has: what other models cut it of
    had = Counter((r['thickness'], r['material']) for r in own or odd or elsewhere if r['thickness'])
    if a.get('thickness'): stock = (a['thickness'], a['material'])
    elif col is not None and col == near and col[0] and (col[0] in {t for t, _ in had} if had else not p.get('far')): stock = col
    else:                                                                         # headings that agree are asked too where every row of this size is of another thickness: its own heading may be missing. So may that of a part that stands far from all of them
        said = [s for s in dict.fromkeys((col, near)) if s]
        some = [s for s in said if s[0]]; bare = [s[1] for s in said if not s[0]]
        likely = Counter((r['thickness'], r['material']) for r in (own or odd or elsewhere or [r for r in data if _fits(p, r)]) if r['thickness'] and (had or not said or r['material'] in {s[1] for s in said}))
        choices = some + [s for s, _ in likely.most_common(4) if s not in some and (had or bare or not said)]
        return out, dict(kind='material' if bare and not some else 'thickness' if said and (had or not p.get('far')) else 'no_heading', of=[f'{s[0] or 0:g}{s[1]}' for s in said], bare=bare[:1], other=bool(bare and had and not any(m in bare for _, m in had)), choices=[_stock_choice(*s) | dict(heading=[w for w, h in (('above', col), ('nearest', near)) if h == s]) for s in choices])
    out['thickness'], out['material'] = stock; out['led'] = p['led'] and not a.get('thickness')
    sawn = lambda rs: dict(machine='saw') if rs and not a.get('machine') and all(r['machine'] == 'saw' for r in rs) else {}         # today's data cuts it there, whatever its count is
    shut = saw = False; row = next((r for r in data if r['id'] == a.get('row') and r['model'] == model), None)
    if row and a.get('thickness') and stock not in ((row['thickness'], row['material']), col, near):        # said to be that part first, then given a thickness that neither the part nor a heading has: it is another
        row = None; a = {k: v for k, v in a.items() if k != 'row' and not (a.get('also') and k in ('also', 'pieces'))}
    if row is None:
        same = free([r for r in own if (r['thickness'], r['material']) == stock])                  # none left: it shares the count of the one that is taken
        away = [r for r in here if r['id'] in held]                               # rows of its size whose count another outline has: no other row stands in for them, a person types it
        shut = bool(away) and (not same or any((r['thickness'], r['material']) == stock for r in away))
        if shut:
            if not (a.get('pieces') and a.get('group')): return out, dict(kind='pieces', choices=[])
        elif len(same) == 1: row = same[0]
        elif same:
            choices = [_said(r) | dict(value=dict(row=r['id'])) for r in same]
            if alone and len({r['group'] for r in same}) == 1 and all(_whole(r['pieces']) for r in same):         # drawn once for all of them: a left and a right one, say
                n = sum(int(r['pieces']) for r in same); choices.append(_said(same[0]) | dict(of='together', name=', '.join(r['name'] for r in same), pieces=n, value=dict(row=same[0]['id'], pieces=n, also=[r['id'] for r in same[1:]])))
            return out | sawn(same), dict(kind='row', choices=choices)
        elif len(own) == 1 and stock in (col, near): row = own[0]                 # the drawing is right about the thickness; the page says that the data had another
        elif odd and stock in {(r['thickness'], r['material']) for r in odd} | {col, near} and not (a.get('pieces') and a.get('group')):          # its size, another area: only a person can say that it is that part
            return out | sawn(odd), dict(kind='pieces', choices=[dict(name=r['name'], pieces=int(r['pieces']), group=r['group'], assembly=r['assembly'], value=dict(row=r['id'])) for r in odd if _whole(r['pieces'])])
        elif own and stock in (col, near): return out | sawn(own), dict(kind='row', choices=[_said(r) | dict(value=dict(row=r['id'])) for r in own])
    if row is not None:
        out.update(row=row['id'], name=row['name'], group=row['group'], assembly=row['assembly'], pieces=int(row['pieces']) if _whole(row['pieces']) else None, basis='model', share='row ' + row['id'], data=[row['thickness'], row['material']])
        saw = row['machine'] == 'saw'
    elif not shut:                                                                # typed, where shut: it takes no name of another part
        others = [r for r in data if r['model'] != model and _fits(p, r) and (r['thickness'], r['material']) == stock and _whole(r['pieces'])]
        by = Counter((int(r['pieces']), r['group'], r['assembly']) for r in others); saw = bool(others) and all(r['machine'] == 'saw' for r in others)
        name = Counter(r['name'] for r in others).most_common(1)[0][0] if others else ''
        choices = [dict(pieces=n, group=g, assembly=s, models=k, value=dict(pieces=n, group=g, assembly=s)) for (n, g, s), k in by.most_common(4)]
        if len(by) == 1 and (_plain(p) or any(r['area'] for r in others)): out.update(name=name, pieces=choices[0]['pieces'], group=choices[0]['group'], assembly=choices[0]['assembly'], basis='others', models=choices[0]['models'], share='size', fits={r['id'] for r in others})
        elif not (a.get('pieces') and a.get('group')): return out | dict(name=name) | sawn(others), dict(kind='pieces', choices=choices)
        else: out['name'] = name
    if a.get('pieces'): out.update(pieces=a['pieces'], basis='typed')
    if 'name' in a: out['name'] = a['name'].strip()
    if a.get('group'): out.update(group=a['group'], assembly=a.get('assembly', out['assembly'] if a['group'] == out['group'] else ''))
    if saw and not a.get('machine'): out['machine'] = _machine(p, 'saw')                          # today's data cuts it there already
    if not out['pieces'] or not out['group']: return out, dict(kind='pieces', choices=[])
    return out, None


def _look(cfg, model, version, answers=None):
    """a version as it stands: its parts, what is open, what was settled; `answers`: as it would stand with these"""
    found, data = _load(_at(model, version, 'read.json')), rows(cfg)
    if answers is None: answers = _answers(model, version)
    said = lambda k: (answers.get(k) or {}).get('value') or {}
    rev = lambda k: (answers.get(k) or {}).get('rev', 0)
    item = lambda k, **more: dict(key=k, seen=rev(k), **more)
    marks = []; parts, gone, asked = list(found['parts']), set(), defaultdict(list)          # asked: {what makes it one question: [(its item, the question)]}
    ask = lambda one, it, **q: asked[json.dumps(one)].append((it, q))
    if found['model'] and found['model'] != model and not said('title').get('ok'): ask(['title'], item('title'), kind='title', named=found['model'])
    for g in found['gaps']:
        a = said('gap:' + g['key'])
        if a.get('close') and g['parts']: parts += g['parts']; gone |= set(g['without'])
        elif not a.get('out'): ask(['gap', g['key']], item('gap:' + g['key'], at=g['at'], box=g['box']), kind='gap', size=g['size'], hole=bool(g['without']), can_close=bool(g['parts']))
    for x in found['left_out']:
        a = said('left:' + x['key'])
        if a.get('back') and x['parts']: parts += x['parts']; gone |= set(x['without'])
        elif a.get('out') and x.get('holds'): parts += x['holds']                    # it was a frame: what stands in it are parts
        elif x['kind'] == 'mark' and not a.get('out'): marks.append((['mark', x['key']], item('left:' + x['key'], box=x['box'], part=x['on'])))
        elif x['kind'] == 'defect' and not a.get('out'): ask(['defect', x['key']], item('left:' + x['key'], box=x['box']), kind='defect', why=x['why'])
    listed, out = [], []
    parts = [p for p in parts if p['key'] not in gone]
    for one, it in marks:
        if any(p['key'] == it['part'] for p in parts) and not said('part:' + it['part']).get('out'): ask(one, it, kind='mark')
    of, rowed, also, lost = {}, {}, {}, {}                                                  # what was answered of each part; {row: the part that has it}, by itself or counted together with others
    for p in parts:
        a = of[p['key']] = dict(said('part:' + p['key'])); mine = {a.get('row'), *a.get('also', ())} - {None}
        if a.get('out'): continue
        if mine & set(also) or a.get('also') and mine & set(rowed):               # two outlines were given one row and one of them counts several: the later one is asked again
            lost[p['key']] = mine
            for k in ('row', 'also', *(() if answers['part:' + p['key']].get('typed') else ('pieces',))): a.pop(k, None)
            continue
        rowed |= dict.fromkeys(mine, p['key']); also |= dict.fromkeys(a.get('also', ()), p['key'])
    near = _near(data, model)
    for p in parts:
        k = 'part:' + p['key']; a = of[p['key']]; one, q = _part(p, a, model, near(p), set(rowed), not any(q is not p and _fits(p, q) for q in parts), {i for i, n in also.items() if n != p['key']} | lost.get(p['key'], set())); one['seen'] = rev(k)
        done, opened = project_lines.edit(one, a.get('lines'))
        if done is not one and any(x['kind'] == 'mark' and x['on'] == p['key'] for x in found['left_out']): done['solid'] = False                # lines lie on it that close no outline: no saw part either way
        if done['solid'] != one['solid'] and not a.get('machine'): done['machine'] = 'saw' if done['solid'] else 'laser'
        one = done
        if a.get('out'): out.append(one); continue
        listed.append(one)
        if opened: one.setdefault('open', 'opened'); ask(['opened', k], item(k, part=p['key']), kind='opened', size=opened['size'], can_close=opened['can'], lines=a['lines'])
        if q is None: continue
        one['open'] = q['kind']
        same = [q['kind'], q.get('bare'), *([q['choices']] if q['other'] else [])] if q['kind'] == 'material' else [q['kind'], q['of'], q['choices']] if q['kind'] in ('thickness', 'no_heading') else ['pieces'] if q['kind'] == 'pieces' and not q['choices'] else [k]
        ask(same, item(k, part=p['key']), **q)
    _share(listed, asked, item)
    for p in (*listed, *out): p.pop('fits', None); p.pop('share', None)
    has = {p['group'] for p in listed}                                            # the drawing is the whole of the project: an assembly that it has nothing of is said, and stops nothing
    missing = [] if None in has or not listed else [g for g in GROUPS if g not in has and (g != 'CB' or any(r['model'] == model and r['group'] == g for r in data))]
    questions = []
    for one, its in asked.items():
        q = dict(its[0][1])
        if q['kind'] == 'material':                                          # one answer for all of them: what any of them could be
            q['material'] = q['bare'][0]; q['choices'] = [_stock_choice(t, m) for (t, m), _ in Counter((c['thickness'], c['material']) for _, x in its for c in x['choices']).most_common(4)]
        questions.append(dict(id=hashlib.sha256(one.encode()).hexdigest()[:10], items=[i for i, _ in its], **{k: v for k, v in q.items() if k not in ('of', 'bare', 'other')}))
    return dict(found=found, answers=answers, parts=listed, out=out, missing=missing, questions=questions)


def _share(listed, asked, item):
    """outlines of one size on one row of the data share its count: it is one question, how the count is divided"""
    by = defaultdict(list)
    for p in listed:
        if not p.get('share') or 'open' in p: continue
        if p['share'] == 'size':                              # one row of the data was found for it and for another outline: they share its count
            like = {q['share'] for q in listed if q is not p and q.get('fits', set()) & p['fits'] and q['share'] in by}
            p['share'] = 'size ' + p['key']
            for k in like: by[p['share']] += by.pop(k)
            for q in by[p['share']]: q['share'] = p['share']
        by[p['share']].append(p)
    for share, ps in by.items():
        free = [p for p in ps if 'pieces' not in p['answered']]
        if len(ps) < 2 or not free: continue
        whole = free[0]['pieces']; given = sum(p['pieces'] for p in ps if p not in free); total = max(whole - given, 0)          # what the typed ones leave
        for p in free: p.update(open='share', pieces=None)
        asked[json.dumps(['share', share])] = [(item('part:' + p['key'], part=p['key']), dict(kind='share', total=total, whole=whole, given=given, outlines=len(free), each=total // len(free) if total and total % len(free) == 0 else None)) for p in free]


def _sign(x):
    """says what a person looked at: another answer, or other data, gives another"""
    return hashlib.sha256(json.dumps([x['parts'], [q['id'] for q in x['questions']]], sort_keys=True).encode()).hexdigest()[:16]


# ---------------------------------------------------------------- what the page asks for

def names():
    """the models that have a drawing"""
    try: return [m for m in sorted(os.listdir(ROOT)) if MODEL.fullmatch(m) and _versions(m)]
    except FileNotFoundError: return []


def listed(cfg):
    out = []
    for m in names():
        vs = _versions(m); v = _version(cfg, m, vs[-1]); use = _project(m).get('use')
        out.append(dict(model=m, use=use, latest=v, file=v['file'], versions=len(vs)))
    now = _READ['id']
    return dict(projects=out, without=sorted({r['model'] for r in rows(cfg)} - {p['model'] for p in out}), reading=reading(cfg, now) if now else None)


def _version(cfg, model, v):
    said, done = _load(_at(model, v, 'version.json')), _load(_at(model, v, 'confirmed.json'))
    out = dict(version=v, file=said['file'], at=said['at'], confirmed=done and done['at'])
    if done: return out | dict(parts=len(done['parts']), open=0)
    path = os.path.join(_at(model, v), 'answers.json'); s = os.stat(path) if os.path.isfile(path) else None; rows(cfg)
    sign = (said['at'], s and (s.st_mtime_ns, s.st_size), _DATA['sign'], ROOT)          # the list of projects asks this of every one again and again
    if (_SEEN.get((model, v)) or [None])[0] != sign:
        x = _look(cfg, model, v); _SEEN[model, v] = (sign, dict(parts=len(x['parts']), open=len(x['questions'])))
    return out | _SEEN[model, v][1]


def one(cfg, model, version=None):
    """a project's version, the newest where none is named"""
    model = _model(model); vs = _versions(model)
    if not vs: raise FileNotFoundError(f'{model} has no drawing yet')
    v = int(version) if version not in (None, '') and str(version).isdigit() else vs[-1]
    found, done = _load(_at(model, v, 'read.json')), _load(_at(model, v, 'confirmed.json'))
    if done: x = {k: done[k] for k in ('parts', 'out', 'missing')} | dict(questions=[], sign=done['sign'])
    else: x = _look(cfg, model, v); x['sign'] = _sign(x)
    answers = _answers(model, v); said = lambda k: (answers.get(k) or {}).get('value') or {}
    aside = [dict({k: g[k] for k in ('key', 'at', 'size', 'box', 'lines')}, kind='gap', id='gap:' + g['key'], seen=(answers.get('gap:' + g['key']) or {}).get('rev', 0), can=bool(g['parts']), taken=bool(said('gap:' + g['key']).get('close'))) for g in found['gaps']]
    aside += [dict({k: g[k] for k in ('key', 'why', 'count', 'box', 'lines', 'kind')}, id='left:' + g['key'], seen=(answers.get('left:' + g['key']) or {}).get('rev', 0), can=bool(g['parts']), taken=bool(said('left:' + g['key']).get('back'))) for g in found['left_out']]
    return dict(model=model, version=v, use=_project(model).get('use'), versions=[_version(cfg, model, n) for n in reversed(vs)], confirmed=done and done['at'], known=model in {r['model'] for r in rows(cfg)},
                title=dict(model=found['model'], units=found['units']), reader=found['reader'], warnings=[*found['warnings'], *_lost(_load(_at(model, v, 'version.json')))], not_read=found['not_read'], headings=found['headings'], aside=aside,
                **{k: x[k] for k in ('parts', 'out', 'missing', 'questions', 'sign')})


def lines(model, version, part):
    """every line of a part as the drawing has it, each with its name, and what was taken off: {id: gone or mark}"""
    model = _model(model); p = next((p for p in _all(_load(_at(model, version, 'read.json'))) if p['key'] == part), None)
    if p is None: raise FileNotFoundError('The drawing has no such part')
    a = _answers(model, version).get('part:' + part) or {}
    return dict(key=part, box=p['box'], seen=a.get('rev', 0), off=(a.get('value') or {}).get('lines') or {}, lines=[dict(id=k, where=w, curves=c) for k, (w, c) in project_lines.of(p).items()])


def _lost(said):
    n = said.get('lost')
    if n: yield f"{n} part{'s' if n > 1 else ''} moved so that the answers of version {said['before']} could not be given to {'them' if n > 1 else 'it'}: look at the pieces, the machine and the lines taken off in the outlines of one size"


def file(model, version):
    """(path, name) of the drawing as it was uploaded"""
    said = _load(_at(model, version, 'version.json')); return _at(model, version, 'drawing' + said['ext']), said['file']


def _checked(key, v, found, data, model):
    """an answer as it may be kept, or why not"""
    if not isinstance(v, dict): raise ValueError('An answer is a list of what was chosen')
    kind, _, what = key.partition(':'); yes = lambda *names: len(v) == 1 and next(iter(v)) in names and isinstance(next(iter(v.values())), bool)
    if kind == 'title' and not what and yes('ok'): return v
    if kind == 'gap' and (g := next((g for g in found['gaps'] if g['key'] == what), None)) and yes('close', 'out'):
        if v.get('close') and not g['parts']: raise ValueError(f"This opening is {g['size']:g} mm: only one up to 0.5 mm is closed here. Repair it in the drawing and upload that")
        return v
    if kind == 'left' and (g := next((g for g in found['left_out'] if g['key'] == what), None)) and yes('back', 'out'):
        if v.get('back') and not g['parts']: raise ValueError('Nothing in this can be cut as it is drawn')
        return v
    if kind == 'part' and any(p['key'] == what for p in _all(found)) and v and not set(v) - {'thickness', 'material', 'pieces', 'group', 'assembly', 'row', 'also', 'machine', 'name', 'out', 'lines'}:
        if 'lines' in v: project_lines.checked(next(p for p in _all(found) if p['key'] == what), v['lines'])
        number = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
        if ('thickness' in v) != ('material' in v): raise ValueError('Thickness and material go together')
        if 'thickness' in v and not (number(v['thickness']) and 0.3 <= v['thickness'] <= 60): raise ValueError('A thickness is a number from 0.3 to 60 mm')
        if 'material' in v and v['material'] not in MATERIALS: raise ValueError('The material is one of ' + ', '.join(MATERIALS))
        if 'pieces' in v and not (number(v['pieces']) and v['pieces'] == int(v['pieces']) and 1 <= v['pieces'] <= MOST_PIECES): raise ValueError(f'Pieces for a unit: a whole number from 1 to {MOST_PIECES}')
        if 'group' in v and v['group'] not in GROUPS: raise ValueError('The assembly is one of ' + ', '.join(GROUPS))
        if 'assembly' in v and not (isinstance(v['assembly'], str) and len(v['assembly']) <= 60): raise ValueError('The name of an assembly is a text')
        if 'name' in v and not (isinstance(v['name'], str) and len(v['name']) <= 60 and v['name'].isprintable()): raise ValueError('The name of a part is a text of up to 60 letters')
        if 'machine' in v and v['machine'] not in MACHINES: raise ValueError('The machine is one of ' + ', '.join(MACHINES))
        if v.get('machine') == 'laser' and _too_large(next(p for p in _all(found) if p['key'] == what)): raise ValueError('It is larger than every sheet: divide it in the drawing and upload that')
        if 'also' in v and not ('row' in v and 'pieces' in v and isinstance(v['also'], list) and all(isinstance(i, str) and any(r['id'] == i and r['model'] == model for r in data) for i in v['also'])): raise ValueError('also: other rows of this model, with the row and the pieces')
        if 'row' in v and not any(r['id'] == v['row'] and r['model'] == model for r in data): raise ValueError(f"{model} has no part {str(v['row'])[:40]} in today's data")
        if 'out' in v and not isinstance(v['out'], bool): raise ValueError('out is yes or no')
        return v | ({'pieces': int(v['pieces'])} if 'pieces' in v else {})
    raise ValueError(f'No such question: {key[:60]!r}')


def answer(cfg, model, version, answers):
    """all of them or none. `seen` is the number the page had for that answer: another screen that answered in between is not written over (H001)"""
    model = _model(model)
    if not isinstance(answers, list) or not 1 <= len(answers) <= 500 or not all(isinstance(a, dict) and isinstance(a.get('key'), str) for a in answers): raise ValueError('1 to 500 answers at once')
    with _L: _save(_at(model, version, 'answers.json'), _answered(cfg, model, version, answers))
    return one(cfg, model, version)


def _answered(cfg, model, version, answers):
    """the version's answers with these among them, not saved yet"""
    if os.path.isfile(_at(model, version, 'confirmed.json')): raise RuntimeError('This list is confirmed and does not change any more: press Change the list first')
    found, data, now = _load(_at(model, version, 'read.json')), rows(cfg), _answers(model, version)
    of = {'part:' + p['key']: [p['column'], p['nearest']] for p in _all(found)} | dict(title=found['model'])         # what the drawing said when it was answered
    for a in answers:
        k, was = a['key'], now.get(a['key']) or {}
        if a.get('seen') != was.get('rev', 0): raise RuntimeError(f"Another screen answered this first ({_words(was.get('value'))}). Nothing was saved: the page shows it now")
        v = None if a.get('value') is None else _checked(k, a['value'], found, data, model)
        if v is not None and k.startswith('part:'): v = ({x: y for x, y in (was.get('value') or {}).items() if 'row' not in v or x != 'also' and (x != 'pieces' or was.get('typed'))}) | v          # another row: the count of the rows before it goes with them
        typed = v is not None and 'row' not in a['value'] and ('pieces' in a['value'] or was.get('typed', False))         # the pieces are a person's own number, not that of a row
        now[k] = dict(rev=was.get('rev', 0) + 1, at=_now(), value=v, typed=typed) | (dict(of=of[k]) if k in of else {})
    return now


def _words(v): return ', '.join(f'{len(x)} lines taken off' if k == 'lines' else f'{k} {x:g}' if isinstance(x, (int, float)) and not isinstance(x, bool) else f'{k} {x}' if not isinstance(x, bool) else k if x else f'not {k}' for k, x in (v or {}).items()) or 'taken back'


def confirm(cfg, model, version, sign):
    """the list as the page showed it becomes the one in use"""
    model = _model(model)
    with _L:
        path = _at(model, version, 'confirmed.json')
        if os.path.isfile(path): return one(cfg, model, version)                    # pressed twice
        vs, x = _versions(model), _look(cfg, model, version)
        if x['questions']: raise RuntimeError(f"{len(x['questions'])} question{'s wait' if len(x['questions']) > 1 else ' waits'} for an answer: " + ', '.join(sorted({KINDS[q['kind']] for q in x['questions']})))
        if not x['parts']: raise RuntimeError('No part is left in this list')
        if any(not p['pieces'] for p in x['parts']): raise RuntimeError('A part has no number of pieces')             # each is a question already; nothing without a count goes on
        if sign != _sign(x): raise RuntimeError('The list changed since this page was opened. Nothing was confirmed: look at it again')
        if int(version) != vs[-1]: raise RuntimeError(f'Version {vs[-1]} is newer than this one: confirm that')
        said = _load(_at(model, version, 'version.json')); most = _number_parts(model, said, x['parts'])
        _save(path, dict(model=model, most=most, version=int(version), at=_now(), sign=sign, sha256=said['sha256'], parts=x['parts'], out=x['out'], missing=x['missing']))
        _use(model, int(version))
    return one(cfg, model, version)


KINDS = dict(title='another model in the title', opened='an outline that a deleted line leaves open', gap='an outline that does not close', defect='an outline that cannot be cut', mark='lines on a part that close no outline', thickness='a thickness', no_heading='a part under no heading', material='a material with no thickness',
             row='two parts of one size', pieces='pieces for a unit', share='a count that outlines share')


def draft(cfg, model):
    """R23: the newest version as it stands, not confirmed, for a trial alone; nothing is written. What the trial takes on itself is said:
    guessed: the parts whose count is open, taken for 1 (a count that was typed stands); no_assembly: those that stand under the tank until
    their assembly is known; left: what is not laid, a part without a thickness, an outline that is open or cannot be cut (or a hole, which
    its part is then laid without); missing: assemblies of which the drawing has nothing; sign: what it was read from"""
    model = _model(model); v = max(_versions(model), default=0)
    if not v: raise FileNotFoundError(f'{model} has no project')
    if os.path.isfile(_at(model, v, 'confirmed.json')): raise ValueError(f'{model} is confirmed: lay it as it is')
    said = _answers(model, v); x = _look(cfg, model, v, said); sign = _sign(x); of = lambda *kinds: [(q, i) for q in x['questions'] if q['kind'] in kinds for i in q['items']]
    opened = {i['part'] for _, i in of('opened')}; ready = lambda p: p['thickness'] and p['material'] and p['key'] not in opened; parts = [p for p in x['parts'] if ready(p)]
    left = [dict(key=p['key'], kind='opened' if p['key'] in opened else p.get('open'), length=p['length'], width=p['width']) for p in x['parts'] if not ready(p)]
    left += [dict(key=i['key'], kind=q['kind'], length=round(max(b[2] - b[0], b[3] - b[1]), 1), width=round(min(b[2] - b[0], b[3] - b[1]), 1)) for q, i in of('gap', 'defect') for b in (i['box'],)]
    _number_parts(model, _load(_at(model, v, 'version.json')), parts); name = lambda p: f"{p['label']} ({round(p['length'])}×{round(p['width'])})"
    for p in parts: a = said.get('part:' + p['key']) or {}; p['pieces'] = p['pieces'] or a.get('typed') and (a.get('value') or {}).get('pieces')         # not a count that two outlines were both given: that one is asked again
    laser = [p for p in parts if p['machine'] == 'laser']; guessed, no_assembly = [name(p) for p in laser if not p['pieces']], [name(p) for p in laser if not p['group']]
    if not laser: raise ValueError(f'{model}: no part for the laser has a thickness yet')
    for p in parts: p.update(pieces=p['pieces'] or 1, group=p['group'] or 'TN')
    return dict(model=model, version=v, sign=sign, parts=parts, out=x['out'], missing=x['missing'], guessed=guessed, no_assembly=no_assembly, left=left, questions=len(x['questions']))


def _number_parts(model, said, parts):
    """R24: a part is named by its thickness and a number that it keeps in later versions; numbers are never used twice"""
    before = _load(_at(model, said['before'], 'confirmed.json')) if said['before'] else None; most = Counter()
    for n in _versions(model):                                                     # also of a version that was not taken further
        for k, m in (_load(_at(model, n, 'confirmed.json'), {}).get('most') or {}).items(): most[k] = max(most[k], m)
    v, same = said['before'], said['same']                                          # the last confirmed list may lie some versions back
    while v and before is None:
        w = _load(_at(model, v, 'version.json')); same = {k: w['same'][o] for k, o in same.items() if o in w['same']}; v = w['before']; before = _load(_at(model, v, 'confirmed.json')) if v else None
    old = {p['key']: p for p in before['parts']} if before else {}
    for p in parts:
        k = f"{p['thickness']:g}{p['material']}"; q = old.get(same.get(p['key']))
        if q and (q['thickness'], q['material']) == (p['thickness'], p['material']): p['number'] = q['number']
        else: most[k] += 1; p['number'] = most[k]
        p['label'] = f"{p['thickness']:g}mm {p['material']} {p['number']}" + (f" {p['name']}" if p['name'] else '')
    return dict(most)


def _use(model, version): _save(os.path.join(ROOT, model, 'project.json'), _project(model) | dict(use=version, use_at=_now()))


def use(cfg, model, version, seen):
    """a confirmed version becomes the one in use, 0 = today's data again. seen: the one the page showed as in use"""
    model = _model(model)
    with _L:
        if not _versions(model): raise FileNotFoundError(f'{model} has no drawing yet')
        now = _project(model).get('use')
        if seen != now: raise RuntimeError(f"Another screen changed it first: {'today' + chr(39) + 's data' if not now else 'version ' + str(now)} is in use")
        if version != 0 and not os.path.isfile(_at(model, version, 'confirmed.json')): raise RuntimeError(f'Version {version} is not confirmed yet')
        _use(model, int(version))
    return one(cfg, model)


def get(cfg, what, q):
    """GET /api/projects/<what>"""
    calls = {'list': lambda: listed(cfg), 'one': lambda: one(cfg, q['model'], q.get('version')), 'lines': lambda: lines(q['model'], q['version'], q['part']), 'reading': lambda: reading(cfg, q['id'])}
    if what not in calls: raise FileNotFoundError(what)
    return calls[what]()


def post(cfg, what, b):
    """POST /api/projects/<what>"""
    calls = {'keep': lambda: keep(cfg, b['id'], b['model']), 'drop': lambda: drop(cfg, b['id']), 'answer': lambda: answer(cfg, b['model'], b['version'], b['answers']), 'confirm': lambda: confirm(cfg, b['model'], b['version'], b['sign']),
             'use': lambda: use(cfg, b['model'], b['version'], b['seen']), 'change': lambda: change(cfg, b['model'], b['version'], b['newest'])}
    if what not in calls: raise FileNotFoundError(what)
    if 'version' in b and (isinstance(b['version'], bool) or not isinstance(b['version'], int)): raise ValueError('version is a number')
    if 'id' in b and not (isinstance(b['id'], str) and re.fullmatch(r'[0-9a-f]{32}', b['id'])): raise ValueError('id: not an upload')
    return calls[what]()


def running(): return _READ['id'] is not None


def close():
    _CLOSED.set()
    with _L: end_tree(_READ['proc'])


atexit.register(lambda: end_tree(_READ['proc']))
