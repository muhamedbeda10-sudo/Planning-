"""A nest changed by hand (A044, D255): the drafts, the saved versions, and the way of both to a cutting file. The engine reads the finished nesting
and judges every change (engine/plan_build/plan/hand_nest.py, hand_ops.py); here is what is kept, who may change what, and what a build is given.
A nesting is named by `nest`: a free nesting's id (F...), or the path of a nested plan's Excel file.
  - one draft per block, in the database: the page and a program (/api/v1/hand_nest/do) work on the same one; a change says the draft it saw (rev)
  - save = a new version, never over an older one. A free nesting gets its new files at once (hand/v0001/ beside out/); a plan's nesting is made
    again with them (nest_again), and every later nesting of the plan takes them (write_input)."""
import base64, datetime as dt, json, os, re, shutil, subprocess, tempfile, threading, time
from .common import DATA_DIR, background
from . import db, free_nest, nesting, project_library, runner

ROOT = os.path.join(DATA_DIR, 'hand_nest')
STEPS = 60                      # changes of a draft that undo can go back over
TIMEOUT_S = 600
INPUT = 'hand_nests.json'       # what a build is given, in its folder
_LOCKS, _GUARD = {}, threading.Lock()


class Broken(Exception):
    """the engine failed: not a thing the caller did, and not a change by somebody else (a 500, with its reason)"""


def _lock(nest):
    with _GUARD: return _LOCKS.setdefault(nest, threading.RLock())


# ---- which nesting
class Nest:
    """a finished nesting: key (its name in the tables), out (its files), folder (the job's or the plan's own), plan ('' for a free nesting)"""
    def __init__(self, cfg, nest):
        nest = str(nest or ''); self.cfg, self.rel = cfg, nest
        if nest.startswith('F') and '/' not in nest and not nest.endswith('.xlsx'):
            self.key, self.folder = free_nest._folder(nest); self.out = os.path.join(self.folder, 'out'); self.plan, self.free = '', True
            if not os.path.exists(os.path.join(self.out, 'result.json')): raise RuntimeError('This free nesting has no result yet')
            return
        N = nesting.read_nesting(cfg, nest); self.free = False
        if not N.get('available'): raise ValueError('This plan has no nesting to change: generate its nesting first')
        self.out = os.path.join(cfg['library_root'], N['source']); xl = runner.plan_file(cfg, nest); self.folder = os.path.dirname(xl); p = runner._folder_json(self.folder, 'app_run_params.json')
        if not p or not p.get('nest_of') or not p.get('snapshot_from'): raise ValueError('Only a nesting that the app generated on a plan can be changed by hand')
        self.key, self.plan, self.params = p['run_id'], p['nest_of'], p

    def doc(self):
        """the doc of the nesting as it was made (engine), read once; made again when its files or the doc's version changed"""
        d = os.path.join(ROOT, self.key); p = os.path.join(d, 'doc.json'); src = os.path.join(self.out, 'nest_placements.csv')
        stamp = [os.stat(src).st_mtime_ns, _doc_version(self.cfg)]
        with _lock(self.key):
            have = runner._folder_json(d, 'stamp.json')
            if have != stamp or not os.path.exists(p):
                os.makedirs(d, exist_ok=True); _engine(self, 'doc', self.out, p)
                with open(os.path.join(d, 'stamp.json'), 'w', encoding='utf-8') as f: json.dump(stamp, f)
        return p

    def trial(self):
        """a free nesting of a drawing that nobody confirmed (R23): it has no cutting files and nothing else is laid by it"""
        return self.free and bool((runner._folder_json(self.folder, 'job.json') or {}).get('draft'))

    def blocks(self):
        with open(self.doc(), encoding='utf-8') as f: return json.load(f)['blocks']


def _doc_version(cfg):
    with open(_script(cfg), encoding='utf-8') as f: return int(re.search(r'^VERSION = (\d+)', f.read(), re.M)[1])


def _script(cfg): return os.path.join(cfg['engine_dir'], 'plan_build', 'plan', 'hand_nest.py')


def _engine(N, *args):
    cmd, kw = background([N.cfg['python'], _script(N.cfg), *args])
    env = runner.engine_env(N.folder, CL_ROOT=N.cfg['library_root'])
    try: r = subprocess.run(cmd, cwd=os.path.dirname(_script(N.cfg)), env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=TIMEOUT_S, **kw)
    except subprocess.TimeoutExpired: raise Broken(f'The nest was not read in {TIMEOUT_S // 60} minutes')
    if r.returncode: raise Broken('The nest could not be worked on: ' + (r.stderr or r.stdout or '').strip()[-300:])


def _ask(N, cmd, job):
    """one question to the engine -> its answer"""
    os.makedirs(ROOT, exist_ok=True); d = tempfile.mkdtemp(prefix='_job', dir=ROOT)
    try:
        with open(os.path.join(d, 'job.json'), 'w', encoding='utf-8') as f: json.dump(dict(job, doc=N.doc()), f)
        _engine(N, cmd, d)
        with open(os.path.join(d, 'answer.json'), encoding='utf-8') as f: A = json.load(f)
    finally: shutil.rmtree(d, ignore_errors=True)
    if A.get('refused'): raise ValueError(A['faults'][0]['text'])
    return A


# ---- what is kept
def _spot(b): return '|'.join(str(v) for v in (b['day'], b['machine'], b['material'], f"{float(b['thk']):g}", b['size']))


def _saved(conn, key, tab=None):
    """{block: its last saved row}"""
    q = 'SELECT block, version, sheets, figures, keep, note, by, at FROM hand_nests WHERE nest=?' + (' AND block=?' if tab else '') + ' ORDER BY version'
    return {r[0]: dict(version=r[1], sheets=json.loads(r[2]) if r[2] else None, figures=json.loads(r[3] or 'null'), keep=bool(r[4]), note=r[5], by=r[6], at=r[7]) for r in conn.execute(q, (key, *([tab] if tab else [])))}


def _draft(conn, key, tab):
    r = conn.execute('SELECT rev, version, at_step, steps, by, at FROM hand_drafts WHERE nest=? AND block=?', (key, tab)).fetchone()
    return r and dict(rev=r[0], version=r[1], at_step=r[2], steps=json.loads(r[3]), by=r[4], at=r[5])


def _who(): return getattr(db._ACTING, 'name', None) or 'Beda'


def _put(conn, key, tab, D):
    now = db.now_utc(); rev = conn.execute('SELECT COALESCE(MAX(rev), 0) FROM hand_drafts WHERE nest=? AND block=?', (key, tab)).fetchone()[0]
    if rev != D['rev']: raise RuntimeError('This nest was changed on another page or by Claude meanwhile: open it again')
    new = rev + 1 if rev else int(time.time() * 1000)            # a new draft never has the rev of one that was dropped or saved
    conn.execute('INSERT INTO hand_drafts (nest, block, rev, version, at_step, steps, by, at) VALUES (?,?,?,?,?,?,?,?) ON CONFLICT (nest, block) DO UPDATE SET rev=excluded.rev, '
                 'version=excluded.version, at_step=excluded.at_step, steps=excluded.steps, by=excluded.by, at=excluded.at', (key, tab, new, D['version'], D['at_step'], json.dumps(D['steps'], separators=(',', ':')), _who(), now)); conn.commit()
    return new


def _block(N, tab):
    b = next((b for b in N.blocks() if b['tab'] == tab), None)
    if b is None: raise ValueError(f'There is no block {tab!r} in this nesting')
    return b


def _now(b, saved): return (saved or {}).get('sheets') or b['sheets']


# ---- read
def state(cfg, nest, conn):
    """what is saved, drafted and waiting, without reading the nesting itself: for a page that asks every few seconds"""
    N = Nest(cfg, nest); said = None if N.free else runner._folder_json(N.out, 'hand_said.json')
    return dict(nest=nest, plan=N.plan or None, carried=[x for x in said or [] if x['of']], saved={t: dict(version=v['version'], changed=bool(v['sheets']), by=v['by'], at=v['at']) for t, v in _saved(conn, N.key).items()},
                drafts={r[0]: dict(rev=r[1], by=r[2], at=r[3]) for r in conn.execute('SELECT block, rev, by, at FROM hand_drafts WHERE nest=?', (N.key,))}, **({} if N.free else waiting(N, conn)))


def overview(cfg, nest, conn):
    """the blocks of a nesting and what a hand changed on each: for the page's list, and for a program to begin with"""
    N = Nest(cfg, nest); S = _saved(conn, N.key); D = {r[0]: r[1] for r in conn.execute('SELECT block, by FROM hand_drafts WHERE nest=?', (N.key,))}
    out = [dict(block=b['tab'], day=b['day'], machine=b['machine'], material=b['material'], thk=b['thk'], size=b['size'], programs=len(_now(b, S.get(b['tab']))), sheets=sum(s['runs'] for s in _now(b, S.get(b['tab']))),
                pieces=sum(r['qty'] for r in b['rows']), version=S.get(b['tab'], {}).get('version', 0), changed=bool(S.get(b['tab'], {}).get('sheets')), by=S.get(b['tab'], {}).get('by'), at=S.get(b['tab'], {}).get('at'), draft=D.get(b['tab'])) for b in N.blocks()]
    return dict(nest=nest, plan=N.plan or None, blocks=out, **({} if N.free else waiting(N, conn)))


def waiting(N, conn):
    """the blocks of the plan whose last change, on it or on the plan it changes, no nesting of the plan was made with yet"""
    seen = max([(runner._folder_json(f, INPUT) or {}).get('seen', 0) for _, f, _ in runner.nests_of(N.cfg, N.plan)], default=0)
    return dict(wait=[spot for spot, i in _newest(conn, N.plan, older(N.cfg, N.plan)).items() if i > seen])


def opened(cfg, nest, tab, conn):
    """one block to work on: its shapes, its sheets as made, the saved versions, and the draft"""
    N = Nest(cfg, nest); b = _block(N, tab); s = _saved(conn, N.key, tab).get(tab); d = _draft(conn, N.key, tab)
    V = [dict(version=r[0], by=r[1], at=r[2], note=r[3], figures=json.loads(r[4] or 'null'), keep=bool(r[5]), original=r[6] is None) for r in
         conn.execute('SELECT version, by, at, note, figures, keep, sheets FROM hand_nests WHERE nest=? AND block=? ORDER BY version DESC', (N.key, tab))]
    return dict(nest=nest, block=b, version=s['version'] if s else 0, sheets=_now(b, s), keep=bool(s and s['keep']), versions=V, plan=N.plan or None, trial=N.trial(),
                draft=d and dict(rev=d['rev'], version=d['version'], sheets=d['steps'][d['at_step']]['sheets'], by=d['by'], at=d['at'], step=d['at_step'], steps=len(d['steps']) - 1), locked=locked(N, b, conn), given=given(N, b, conn))


def given(N, b, conn):
    """the next nesting of this plan lays this block as a hand did: it can be given back to the planner (save with again: true)"""
    return not N.free and any(_spot(e) == _spot(b) for e in lasts(conn, N.plan, older(N.cfg, N.plan)))


def locked(N, b, conn):
    """why this block is not changed any more, None while it may be"""
    if N.free: return None
    from . import backlog
    if not backlog.is_accepted(conn, N.plan): return None
    if backlog.taken_by_later(conn, N.plan): return 'A later plan took the rest of this plan: its nesting stays as it is'
    day = runner_day(N, b['day'])
    if day and day < dt.date.today().isoformat(): return f"{b['day']} is over: what was cut stays as it is"
    return None


def runner_day(N, label): return next((iso for l, iso in runner.built_days(N.folder) if l == label), None)


# ---- change
def do(cfg, b, conn):
    """{nest, block, rev, ops: [op] | sheets: [...] | go: undo | redo | drop | version (with `to`), said, whole: true = all the ops or none, picture: program, only: [program], version: the saved one the caller saw} -> the draft after it.
    A call without rev takes the draft as it is, but not one that somebody else is working on"""
    N = Nest(cfg, b['nest']); tab = b['block']; B = _block(N, tab); whole = lambda v: isinstance(v, int) and not isinstance(v, bool)
    if sum(bool(b.get(k)) for k in ('ops', 'sheets', 'go')) > 1: raise ValueError('ops, sheets or go: one of them in a call')
    if b.get('only') is not None and not (isinstance(b['only'], list) and all(map(whole, b['only']))): raise ValueError('only is a list of program numbers')
    if b.get('picture') is not None and not whole(b['picture']): raise ValueError('picture is the number of a program')
    with _lock(N.key):
        d = _draft(conn, N.key, tab); s = _saved(conn, N.key, tab).get(tab); ver = s['version'] if s else 0; why = locked(N, B, conn); acts = any(b.get(k) for k in ('ops', 'sheets', 'go'))
        if why and acts: raise ValueError(why)
        if d and b.get('rev') is None and acts and d['by'] != _who(): raise RuntimeError(f"{d['by']} is changing this nest and has not saved it: open it (hand_nest/open), then say its rev ({d['rev']}) to go on with it")
        if b.get('rev') is not None and b['rev'] != (d['rev'] if d else 0) or b.get('version') is not None and b['version'] != ver: raise RuntimeError('This nest was changed on another page or by Claude meanwhile: open it again')
        go = b.get('go')
        if go == 'drop':
            conn.execute('DELETE FROM hand_drafts WHERE nest=? AND block=?', (N.key, tab)); conn.commit(); d = None
            _hold(N, conn)
        D = d or dict(rev=0, version=ver, at_step=0, steps=[dict(sheets=_now(B, s), said='', by='', at='')])
        if go in ('undo', 'redo'):
            k = D['at_step'] + (1 if go == 'redo' else -1)
            if not 0 <= k < len(D['steps']): raise ValueError(f'There is nothing to {go}')
            D['at_step'] = k
        elif go == 'version':
            to = b.get('to'); r = conn.execute('SELECT sheets FROM hand_nests WHERE nest=? AND block=? AND version=?', (N.key, tab, to)).fetchone()
            if to != 0 and r is None: raise ValueError(f'There is no version {to!r}')
            _step(D, json.loads(r[0]) if r and r[0] else B['sheets'], f'version {to}' if to else 'the nest as it was made')
        elif go not in (None, 'drop'): raise ValueError(f'go is undo, redo, drop or version, not {go!r}')
        sheets = b.get('sheets') or D['steps'][D['at_step']]['sheets']; pic = b.get('picture'); tmp = os.path.join(ROOT, f'_pic{threading.get_ident()}.png') if pic else None
        try:
            A = _ask(N, 'do', dict(block=tab, sheets=sheets, ops=b.get('ops'), whole=bool(b.get('whole')), only=b.get('only'), before=bool(b.get('before')), picture=[int(pic), tmp] if pic else None))
            png = None
            if pic:
                with open(tmp, 'rb') as f: png = base64.b64encode(f.read()).decode()
        finally:
            if tmp and os.path.exists(tmp): os.remove(tmp)
        if b.get('sheets') or (b.get('ops') and any(x['ok'] for x in A['said'])): _step(D, A['sheets'], str(b.get('said') or '; '.join(x['said'] for x in A['said'] if x['ok']))[:500])
        rev = _put(conn, N.key, tab, D) if acts and go != 'drop' else D['rev']
        if acts and go != 'drop': _hold(N, conn)
    return dict(A, rev=rev, version=ver, draft=bool(d) or (acts and go != 'drop'), undo=D['at_step'], redo=len(D['steps']) - 1 - D['at_step'], **({'png': png} if png else {}))


def _hold(N, conn):
    """a free nesting with a draft or a version stays when the oldest ones are cleared away (free_nest._prune looks for its folder hand/)"""
    if not N.free: return
    h = os.path.join(N.folder, 'hand')
    if conn.execute('SELECT 1 FROM hand_drafts WHERE nest=?', (N.key,)).fetchone(): os.makedirs(h, exist_ok=True)
    elif os.path.isdir(h) and not os.listdir(h): os.rmdir(h)


def _step(D, sheets, said):
    D['steps'] = (D['steps'][:D['at_step'] + 1] + [dict(sheets=sheets, said=said, by=_who(), at=db.now_utc())])[-STEPS:]; D['at_step'] = len(D['steps']) - 1


def lay(cfg, b):
    """pieces laid round what stands on one sheet, for the page's helps: nothing is kept"""
    N = Nest(cfg, b['nest'])
    return _ask(N, 'lay', dict(block=b['block'], sheet=b['sheet'], want=b['want'], area=b.get('area'), sheets=b.get('sheets') or 0))


def save(cfg, b, conn):
    """{nest, block, rev, yes: [codes of what was asked and is all right], keep, note, again: true = the planner nests this block itself again (a plan)} -> a new version, or
    {saved: false, faults} / {saved: false, asks}: more sheets or programs than before, two cuts a hair apart. `yes` names them, so none is said yes to unseen"""
    N = Nest(cfg, b['nest']); tab = b['block']; B = _block(N, tab); yes = set(b.get('yes') or [])
    with _lock(N.key):
        d = _draft(conn, N.key, tab); all_ = _saved(conn, N.key); s = all_.get(tab); ver = s['version'] if s else 0
        if (why := locked(N, B, conn)): raise ValueError(why)
        if b.get('again'):
            if N.free: raise ValueError('A free nesting goes back to the nest as it was made: version 0')
            if d and b.get('rev') != d['rev']: raise RuntimeError('This block has a change that is not saved: save it or drop it first')
            return _keep(conn, N, B, ver, None, None, None, False, 'the planner nests it again')
        if d is None: raise ValueError('Nothing was changed since the last save')
        if b.get('rev') != d['rev']: raise RuntimeError('This nest was changed on another page or by Claude meanwhile: open it again')
        if d['version'] != ver: raise RuntimeError('Another version was saved since this change began: open the nest again')
        now = d['steps'][d['at_step']]['sheets']; draft = N.trial()
        if draft and b.get('keep'): raise ValueError('This trial is of a drawing that nobody confirmed: its nest is not offered to other nestings')
        if N.free:
            blocks = {t: v['sheets'] for t, v in all_.items() if v['sheets']} | {tab: now}; v = _next_dir(N); job = dict(blocks=blocks, src=N.out, out=os.path.join(N.folder, 'hand', v), draft=draft)
        else: blocks, job = {tab: now}, dict(blocks={tab: now}, src=N.out)
        A = _ask(N, 'check', dict(blocks={tab: now}, src=N.out))
        if not A['ok']: return dict(saved=False, faults=A['faults'])
        f = A['figures'][tab]; o = f['before']; asks = []
        if f['sheets'] > o['sheets']: asks.append(dict(code='sheets', text=f"{f['sheets']} sheets, {o['sheets']} before"))
        if f['programs'] > o['programs']: asks.append(dict(code='programs', text=f"{f['programs']} programs, {o['programs']} before"))
        if N.free and (cut := _cut(conn, N, B)): asks.append(dict(code='cut', text=f"{cut} sheet{'s' if cut > 1 else ''} of this block {'are' if cut > 1 else 'is'} recorded as cut on Today. A program that changes, or gets another number, stands there as not cut: it would be cut again"))
        if A['warnings']: asks.append(dict(code='near', text='Two cuts lie a hair apart: ' + '; '.join(w['text'] for w in A['warnings'][:4]) + (f" and {len(A['warnings']) - 4} more" if len(A['warnings']) > 4 else '')))
        if (ask := [a for a in asks if a['code'] not in yes]): return dict(saved=False, asks=ask, figures=f)
        same = _places(A['blocks'][tab], B['edge']) == _places(B['sheets'], B['edge'])                # with its rules: a rule alone is a change too
        if N.free:
            W = _ask(N, 'save', job)
            if not W['ok']: return dict(saved=False, faults=W['faults'])
        e = A['inputs'][0] if A['inputs'] else None
        if e: e['more'] = max(0, f['sheets'] - o['sheets'])                    # sheets more that were said yes to
        out = _keep(conn, N, B, ver, None if same else A['blocks'][tab], None if same and not _by_hand(N, B) and not b.get('keep') else e, f, bool(b.get('keep')), str(b.get('note') or '')[:200], job.get('out'))
        return dict(out, figures=f)


def _cut(conn, N, B):
    """sheets of a free nesting's block that page Today has as cut: they would be cut twice (D249)"""
    a, b = sorted(int(x) for x in str(B['size']).split('x')[:2])
    return conn.execute('SELECT COALESCE(SUM(sheets), 0) FROM program_cuts WHERE undone_at IS NULL AND plan=? AND material=? AND abs(thk_mm - ?) < 0.001 AND sheet=?', (N.key, B['material'], float(B['thk']), f'{a}x{b}')).fetchone()[0]


def _by_hand(N, B):
    """this plan's nesting was already made with a hand nest of block B: the nest as it was made is the hand's own"""
    return not N.free and any(_spot(e) == _spot(B) for e in (runner._folder_json(N.folder, INPUT) or {}).get('blocks', []))


def _places(S, edge):
    own = lambda s: [s.get('gap') or 0, s.get('sep', 5), s.get('edge', edge), s.get('least') or 0, s.get('most') or 0]
    return [(s['runs'], own(s), [[*(round(v, 4) for v in p[:4]), *(k for k in ('apart', 'set') if len(p) > 4 and p[4].get(k))] for p in s['pieces']]) for s in S]


def _keep(conn, N, B, ver, sheets, entry, figures, keep, note, out=None):
    now = db.now_utc(); tab = B['tab']; v = ver + 1; J = lambda x: None if x is None else json.dumps(x, separators=(',', ':')); mark = os.path.join(N.folder, 'hand', 'now.json') if N.free else None
    old = runner._folder_json(os.path.dirname(mark), 'now.json') if mark else None
    try:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('INSERT INTO hand_nests (nest, block, version, plan, spot, sheets, entry, figures, keep, note, by, at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', (N.key, tab, v, N.plan, _spot(B), J(sheets), J(entry), J(figures), int(keep), note, _who(), now))
        conn.execute('DELETE FROM hand_drafts WHERE nest=? AND block=?', (N.key, tab))
        db._audit(conn, 'Beda', 'hand_nests', f'{N.key} {tab} v{v}', 'insert', None, dict(version=v, original=sheets is None, keep=keep, sheets=(figures or {}).get('sheets'), programs=(figures or {}).get('programs')), 'app', note)
        if out: db._atomic_write(mark, json.dumps(dict(dir=os.path.basename(out))).encode())
        conn.commit()
    except BaseException:
        if conn.in_transaction: conn.rollback()
        if out:
            if old: db._atomic_write(mark, json.dumps(old).encode())
            elif os.path.exists(mark): os.remove(mark)
            shutil.rmtree(out, ignore_errors=True)
        raise
    return dict(saved=True, version=v)


def _next_dir(N):
    h = os.path.join(N.folder, 'hand'); n = max([int(d[1:]) for d in (os.listdir(h) if os.path.isdir(h) else []) if d[:1] == 'v' and d[1:].isdigit()], default=0) + 1
    return f'v{n:04d}'


# ---- a build
def older(cfg, plan):
    """the plans that plan `plan` changes (D253), oldest first: [(plan, the labels of its days that `plan` takes over)]"""
    out, start, seen, p = [], '', {plan}, None
    folder = runner._folder_of_run(cfg, plan) if plan else None
    here = [d for d, _ in runner.built_days(folder)] if folder else []
    while folder:
        p = runner._folder_json(folder, 'app_run_params.json') or {}; of = (p.get('change_of') or {}).get('plan') or (p.get('replan') or {}).get('of')
        if not of or of in seen: break
        seen.add(of); start = max(start, str(p.get('start_date') or '')); folder = runner._folder_of_run(cfg, of)
        out.append((of, {l for l, iso in runner.built_days(folder) if iso >= start} if folder else set(here)))          # its folder is gone: the days both have
        if not folder: out += [(x, set(here)) for x in (p.get('change_of') or {}).get('before') or [] if x not in seen]            # and the plans before it, as they were written down
    return out[::-1]


def _newest(conn, plan, before=()):
    """{block: the id of its last row}, one given back to the planner too; plan and before as in lasts()"""
    return {spot: i for pid, days in ([*before, (plan, None)] if plan else ()) for spot, i in conn.execute('SELECT spot, MAX(id) FROM hand_nests WHERE plan=? GROUP BY spot', (pid,)) if days is None or spot.split('|')[0] in days}


def lasts(conn, plan, before=()):
    """the last hand nest of each block of plan `plan`; a block nobody touched on it has the one of the plan it changes (`before` = older()), marked `of`"""
    last = {}
    for pid, days in [*before, (plan, None)] if plan else ():
        for spot, e, i, v in conn.execute('SELECT spot, entry, id, version FROM hand_nests WHERE plan=? ORDER BY id', (pid,)):
            if days is None or spot.split('|')[0] in days: last[spot] = e and dict(json.loads(e), id=i, version=v, **({} if days is None else {'of': pid}))
    return [e for _, e in sorted(last.items()) if e]


def inputs_of(conn, plan, there=lambda nest: True, before=()):
    """what a nesting of plan `plan` is given: the last hand nest of each of its blocks, and the kept ones of any nesting that is still there"""
    kept, seen = [], set()
    for i, e, nest, block, k in conn.execute('SELECT h.id, h.entry, h.nest, h.block, h.keep FROM hand_nests h JOIN (SELECT MAX(id) AS id FROM hand_nests GROUP BY nest, block) l ON l.id = h.id WHERE h.keep = 1 AND h.entry IS NOT NULL ORDER BY h.id DESC'):
        if not there(nest): continue
        x = dict(json.loads(e), id=i); key = json.dumps([x['material'], x['thk'], x['size'], x['sheets']])
        if key not in seen and len(kept) < 200: seen.add(key); kept.append(x)
    seen = max(_newest(conn, plan, before).values(), default=0)
    return dict(blocks=lasts(conn, plan, before), keep=kept, seen=seen)


def _there(cfg):
    runs = {r['run_id']: r.get('folder') for r in runner.read_csv(runner.RUNS_CSV)[1]}
    return lambda nest: os.path.isdir(os.path.join(free_nest.ROOT, nest)) if nest.startswith('F') else bool(runs.get(nest)) and os.path.isdir(os.path.join(cfg['library_root'], runs[nest]))


def write_input(cfg, folder, plan, conn=None):
    """the build's input file, written only when there is something in it -> its path or None"""
    c = conn or db.connect()
    try:
        if conn is None: db.migrate(c)
        x = inputs_of(c, plan, _there(cfg), older(cfg, plan))
    finally:
        if conn is None: c.close()
    if not x['seen'] and not x['keep'] and not x['blocks']: return None
    p = os.path.join(folder, INPUT); db._atomic_write(p, json.dumps(x, separators=(',', ':'), sort_keys=True).encode())
    return p


def nest_again(cfg, nest, conn, by=None, cut_ok=False):
    """a plan's nesting made again with the hand nests: the same plan, the same days. cut_ok: as runner.nest_existing"""
    N = Nest(cfg, nest)
    if N.free: raise ValueError('A free nesting has its files already')
    from . import backlog
    if backlog.taken_by_later(conn, N.plan): raise ValueError('A later plan already took the backlog of this plan: it is cut, there is nothing left to nest')
    if not cut_ok:
        from . import today
        today.before_nest(conn, N.plan, N.params.get('build_days'))
    folder = os.path.join(cfg['library_root'], N.params['snapshot_from']); p = runner._built_params(folder)
    return runner._rebuild(cfg, folder, p, True, by=by, nest_vals=N.params.get('nest_vals'), db_conn=conn, build_days=N.params.get('build_days'), batch_picks=p.get('batch_picks'), nest_of=N.plan)
