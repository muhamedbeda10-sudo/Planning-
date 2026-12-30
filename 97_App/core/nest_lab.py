"""The Nesting lab screen: trials of the nesting engine engine/nestlab (docs/nesting/) on the library's parts, laid, compared
and explained. Nothing here writes to a plan, the backlog, the library or the machines: a trial is numbers and pictures.

Data, in 97_App/data/nest_lab/: decisions.json (what a person decided: open parts, sheet sizes; every change also in
decisions_log.jsonl), settings.json (made from the library and the decisions, read by the lab), experiments/, pictures/<id>/.
A trial is laid by a program of its own (nestlab.copilot run), one at a time and at a low priority, so the planner's pages
stay quick and a crash of the engine does not reach them. The copilot needs the package anthropic and ANTHROPIC_API_KEY in the
environment of the server; without them everything else works."""
import atexit, contextlib, csv, dataclasses, datetime as dt, importlib.util, json, os, re, shutil, signal, subprocess, sys, threading, time, uuid
from concurrent.futures import ThreadPoolExecutor
from .common import DATA_DIR, background
from . import runner

ROOT = os.path.join(DATA_DIR, 'nest_lab')
MAX_TRIALS = 6                  # started by one click
MAX_TALKS = 20                  # conversations kept in memory, the oldest leaves
MAX_TEXT = 4000
_L = threading.RLock()
_LAB = dict(sign=None, lab=None, gone=None)
_QUEUE = ThreadPoolExecutor(1, 'nest-lab')
_JOBS = {}                      # experiment -> its place in the queue
_PROC = dict(id=None, proc=None)
_STOPPED = set()                # stopped by a person
_SAID = {}                      # the last words of a program that ended before the experiment had a result
_TALKS = {}
_CLOSED = threading.Event()


def _paths(cfg):
    tx = os.path.join(cfg['library_root'], '10_TX_Library')
    return dict(table=os.path.join(tx, 'tx_cut_parts.csv'), index=os.path.join(tx, 'geometry', 'tx_part_geometry_index.csv'),
                shapes=os.path.join(tx, 'geometry', 'tx_geometry.json'), patterns=os.path.join(tx, 'nesting', 'patterns', 'tx_nest_patterns.json.gz'),
                rules=os.path.join(tx, 'nesting', 'tx_nest_rules.csv'), used=os.path.join(tx, 'nesting', 'tx_nest_util.csv'))


def _nestlab(cfg):
    """the package engine/nestlab.copilot (its first import takes a second or two, so not at the app's start)"""
    d = cfg.get('engine_dir') or ''
    if d not in sys.path: sys.path.insert(0, d)
    import nestlab.copilot as n
    return n


# ---------------------------------------------------------------- what a person decided

def _decisions():
    def read():
        with open(os.path.join(ROOT, 'decisions.json'), encoding='utf-8') as f: return json.load(f)
    try: d = _patient(read)
    except FileNotFoundError: d = {}
    return dict(parts=d.get('parts') or {}, sheets=d.get('sheets') or {})


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f'{path}.{uuid.uuid4().hex[:8]}.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(data, f, ensure_ascii=False, indent=1)
    _patient(lambda: os.replace(tmp, path))


def _patient(do):
    """Windows refuses to replace a file that is being read: that lasts a moment"""
    for _ in range(9):
        try: return do()
        except PermissionError: time.sleep(0.05)
    return do()


def _decided(d, what, by):
    by = str(by or '').strip()[:60]
    if not by: raise ValueError('Write your name: a decision keeps who made it')
    row = dict(at=dt.datetime.now().isoformat(timespec='seconds'), by=by, **what)
    _write(os.path.join(ROOT, 'decisions.json'), d)
    with open(os.path.join(ROOT, 'decisions_log.jsonl'), 'a', encoding='utf-8') as f: f.write(json.dumps(row, ensure_ascii=False) + '\n')
    return row


def _used_sheets(path):
    """{stock: sizes} the operator's programs were cut on (tx_nest_util.csv), the most used first; a size with a low
    confidence (a few sheets) is left to a person"""
    n = {}
    with open(path, encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            if r['layout_type'] == 'all' and r['confidence'] in ('High', 'Medium'):
                n.setdefault(f"{float(r['thk_mm']):g}mm {r['material']}", []).append((-int(r['sheets']), _size(r['sheet'])))
    return {k: [s for _, s in sorted(v)] for k, v in n.items()}


def _size(text):
    """'1220x2440' -> '2440x1220', as the lab writes it"""
    m = re.fullmatch(r'\s*(\d{3,4}(?:\.\d)?)\s*[xX×*]\s*(\d{3,4}(?:\.\d)?)\s*', str(text or ''))
    if not m: raise ValueError(f'A sheet size is written 2440x1220, not {text!r}')
    a, b = sorted((float(m[1]), float(m[2])), reverse=True)
    if b < 100: raise ValueError(f'A sheet is 100 mm or more on each side, not {text!r}')
    return f'{a:g}x{b:g}'


def _stock(text):
    """'5mm MS' -> (5.0, 'MS')"""
    m = re.fullmatch(r'(\d+(?:\.\d+)?)mm ([A-Z]{2,10})', str(text or ''))
    if not m: raise ValueError(f"A stock is written '5mm MS', not {text!r}")
    return float(m[1]), m[2]


def _settings(cfg, d, gone=()):
    """gone: (model, part, decision) of those about something the library does not hold any more: kept, not used"""
    p = _paths(cfg); own = cfg.get('nest_lab') or {}
    sheets = _used_sheets(p['used'])
    for stock, sizes in d['sheets'].items(): sheets[stock] = list(dict.fromkeys([*sheets.get(stock, []), *sizes]))
    parts = {}
    for model, rows in d['parts'].items():
        x = parts[model] = dict(accept=[], given={}, leave=[], stock={})
        for part, r in rows.items():
            if (model, part, r['decision']) in gone: continue
            if r['decision'] == 'leave': x['leave'].append(part); continue
            x['accept'].append(part)
            if r.get('count'): x['given'][part] = r['count']
            if r.get('stock'): x['stock'][part] = r['stock']
    out = dict(table=p['table'], index=p['index'], shapes=p['shapes'], folder=os.path.join(ROOT, 'experiments'), profiles={'factory': p['rules']}, sheets=sheets, parts=parts)
    if os.path.isfile(p['patterns']): out['patterns'] = p['patterns']
    if own.get('least_margin_mm') is not None: out['least_margin'] = own['least_margin_mm']
    return out


# ---------------------------------------------------------------- the lab

def _kind(n):
    """the lab as the app uses it: laid by a program of its own; the copilot's run_nesting comes here as well"""
    class AppLab(n.Lab):
        def run(self, id, wait=None):
            _start(self, id)
            job = _JOBS.get(id)
            if job is not None:
                try: job.result(wait)
                except Exception: pass                      # still running, stopped before its turn, or in the experiment's `why`
            return self.results(id)

        def configure(self, config, by='person'):
            e = super().configure(config, by); self._ready.pop(e['id'], None)       # the program that lays it prepares it itself
            return e

        def laid(self, id): return self._get(id)['status'] == 'done'

        def _short(self, e):
            out = n.Lab._short(e); job = _JOBS.get(e['id'])
            if out['status'] == 'done' and job is not None and not job.done(): out['status'] = 'running'       # its drawings are being made
            if out['status'] not in ('configured', 'failed'): return out
            if job is not None and not job.done(): out.update(status='queued', why=None)
            elif e['id'] in _STOPPED: out.update(status='failed', why='stopped')
            elif out['status'] == 'configured' and _SAID.get(e['id']): out.update(status='failed', why=_SAID[e['id']])
            return out
    return AppLab


def _sign(cfg):
    return tuple((k, os.stat(p).st_mtime_ns if os.path.exists(p) else 0) for k, p in [*_paths(cfg).items(), ('decisions', os.path.join(ROOT, 'decisions.json'))])


def lab(cfg):
    """made again when the library or a decision changed"""
    with _L:
        sign = _sign(cfg)
        if _LAB['lab'] is None or _LAB['sign'] != sign:
            _put_back()
            n = _nestlab(cfg); path = os.path.join(ROOT, 'settings.json'); d = _decisions()
            old = _LAB['sign']; same = _LAB['lab'] is not None and old[:-1] == sign[:-1]        # the last one is the file of the decisions
            gone, source = (_LAB['gone'], _LAB['lab'].source) if same else (None, None)
            def load(gone):
                own = _settings(cfg, d, gone); _write(path, own)
                x = n.load(path, _kind(n)); x.own = own
                if source is not None: x.source = source                    # the library did not change: what was read of it stays
                return x
            x = load(gone or ())
            if gone is None:
                gone = _gone(x, d)
                source = x.source
                if gone: x = load(gone)
            _LAB.update(lab=x, sign=sign, cfg=cfg, gone=gone)
        return _LAB['lab']


def _gone(x, d):
    """{(model, part, decision)}: a part that left the library, or one to be used that has no drawing any more"""
    out, models = set(), set(x.models())
    for model, rows in d['parts'].items():
        try: size = {p['part']: p['size'] for p in x.parts(model)['parts']} if model in models else {}
        except (OSError, ValueError, KeyError): continue                      # the data of this model are wrong: said where the model is asked for
        out |= {(model, part, r['decision']) for part, r in rows.items() if part not in size or r['decision'] == 'use' and size[part] is None}
    return out


def _nesting_now():
    """what the planner nests for real now, as words for the screen; '' = nothing. A trial waits for it: the server has 2 cores"""
    now = runner.busy()
    if now['run']: return 'A plan is being built now: start the trial when it is finished'
    if now['free_nest']: return 'A free nesting is running now: start the trial when it is finished'
    return ''


def _start(lab_, id):
    """in the queue, once; nothing happens where it is done or runs already"""
    with _L:
        if lab_.results(id)['status'] in ('done', 'running', 'queued'): return
        with runner._LOCK:                                  # runner.start and free_nest.start look for a running trial under the same lock
            if w := _nesting_now(): raise lab_error(w)
            _STOPPED.discard(id); _SAID.pop(id, None)
            _write(_own(id), lab_.own)                      # a decision made while it waits does not reach it
            _JOBS[id] = _QUEUE.submit(_lay, _LAB['cfg'], id)


def _stored(id): return os.path.join(ROOT, 'experiments', f'{id}.json')


def _made(path): os.makedirs(os.path.dirname(path), exist_ok=True); return path


def _own(id): return os.path.join(ROOT, 'queue', f'{id}.json')


def lab_error(text):
    from nestlab.copilot import LabError
    return LabError(text)


def _lay(cfg, id):
    try:
        while _nesting_now() and id not in _STOPPED and not _CLOSED.wait(2): pass        # real work of the planner first
        _run(cfg, id)
    finally: _after(id)


def _after(id):
    """laid, stopped or broken: its own settings go, and one that was to be laid again keeps the result it had where there is no new one"""
    try: os.remove(_own(id))
    except OSError: pass
    before, path = _before(id), _stored(id)
    if not os.path.exists(before): return
    try:
        with open(path, encoding='utf-8') as f: done = json.load(f)['status'] == 'done'
    except (OSError, ValueError, KeyError): done = False
    if done: os.remove(before)
    else: _made(path); _patient(lambda: os.replace(before, path))


def _before(id):
    """the result of a trial that is laid again, in a file: the app can end at any moment"""
    return os.path.join(ROOT, 'before', f'{id}.json')


def _put_back():
    """the results of trials that were being laid again when the app ended"""
    with contextlib.suppress(FileNotFoundError):
        for name in os.listdir(os.path.join(ROOT, 'before')):
            id, job = name[:-5], _JOBS.get(name[:-5])
            if name.endswith('.json') and (job is None or job.done()): _after(id)


def _run(cfg, id):
    log = os.path.join(ROOT, 'run.log')
    cmd = [cfg['python'], '-m', 'nestlab.copilot', _own(id), 'run', id, '--png', os.path.join(ROOT, 'pictures', id)]
    cmd, own = background(cmd)
    if os.name != 'nt': own['start_new_session'] = True          # _kill ends it with the engine it started
    with open(log, 'w', encoding='utf-8') as f:
        with _L:
            if id in _STOPPED or _CLOSED.is_set(): return
            env = {k: v for k, v in os.environ.items() if not k.startswith('ANTHROPIC') and k != 'PLANNING_SHARED_KEY'}       # an engine needs no keys
            p = subprocess.Popen(cmd, cwd=cfg['engine_dir'], env=env | {'PYTHONUTF8': '1'}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=f, **own)
            _PROC.update(id=id, proc=p)
        try: p.wait()
        finally: _PROC.update(id=None, proc=None)
    with open(log, encoding='utf-8', errors='replace') as f: _SAID[id] = (f.read().strip().splitlines() or [''])[-1][:300]


def _kill(p):
    if p is None or p.poll() is not None: return
    if os.name == 'nt': subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True)       # with the engine it started
    else:
        try: os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError: pass


def close():
    """the app ends: what waits is not laid any more, what runs is stopped"""
    _CLOSED.set(); _QUEUE.shutdown(wait=False, cancel_futures=True)
    with _L: _kill(_PROC['proc'])
    for id in list(_JOBS):
        if _PROC['id'] != id: _after(id)


atexit.register(lambda: _kill(_PROC['proc']))


def running(): return _PROC['proc'] is not None or any(not j.done() for j in list(_JOBS.values()))


# ---------------------------------------------------------------- what the screen asks for

def _reasons():
    from nestlab.demand.link import WHY
    return dict(WHY)


def overview(cfg):
    try: x = lab(cfg)
    except (OSError, ImportError, KeyError, ValueError) as e: return dict(ready=False, why=str(e) or type(e).__name__)
    r = x.rules()
    return dict(ready=True, models=x.models(), strategies=[dict(name=n, kit=s['rule'] != 'mixed', pull=s['pull']) for n, s in r['strategies'].items()], engines=r['engines'], goals=r['goals'],
                sheets={m['stock']: m['sheets'] for m in x.materials()}, added=_decisions()['sheets'], reasons=_reasons(), most_units=r['most_units'], most_seconds=r['most_seconds'], least_margin=r['least_margin'], profile=r['profiles']['factory'],
                true_shapes='nestbolt' in r['engines'], waiting=sum(p['status'].startswith('waits') for p in x.proposals()), copilot=copilot(cfg))


def parts(cfg, model): return lab(cfg).parts(model)


def experiments(cfg, model=None):
    es = lab(cfg).experiments(model or None)
    return dict(experiments=es[:100], older=max(len(es) - 100, 0), running=any(e['status'] in ('queued', 'running') for e in es))


def experiment(cfg, id):
    x = lab(cfg); e = x.results(id)
    if e['status'] != 'done': return dict(e, programs={}, violations={})
    here = os.path.join(ROOT, 'pictures', id)
    programs = {s: [dict(p, picture=p['picture'] if os.path.isfile(os.path.join(here, p['picture'])) else None) for p in ps] for s, ps in x.programs(id).items()}
    return dict(e, programs=programs, violations={s: v['violations'] for s, v in x.validation(id)['by_stock'].items()})


def picture(id, name):
    """the path of a picture; the names are checked, so a request reaches nothing else"""
    if not re.fullmatch(r'E[0-9a-f]{10}', id or '') or not re.fullmatch(rf'{id}_[0-9A-Za-z._]+\.png', name or ''): raise FileNotFoundError(name)
    p = os.path.join(ROOT, 'pictures', id, name)
    if not os.path.isfile(p): raise FileNotFoundError(name)
    return p


def _config(cfg, d):
    n = _nestlab(cfg)
    if not isinstance(d, dict): raise ValueError('No settings of a trial')
    if more := set(d) - {f.name for f in dataclasses.fields(n.Config)}: raise ValueError(f'Unknown settings: {sorted(more)}')
    for k in ('assemblies', 'stocks', 'later'):
        if d.get(k) is not None and not isinstance(d[k], list): raise ValueError(f'{k}: a list')
    for k in ('model', 'strategy', 'sheet', 'engine', 'profile'):
        if d.get(k) is not None and not isinstance(d[k], str): raise ValueError(f'{k} is a text, not {d[k]!r}')
    try: return n.Config(**{k: v for k, v in d.items() if v is not None})
    except TypeError as e: raise ValueError(f'The settings of the trial are not complete: {e}') from None


def start(cfg, configs):
    """checks all of them first: either every trial starts or none"""
    if not isinstance(configs, list) or not 1 <= len(configs) <= MAX_TRIALS: raise ValueError(f'1 to {MAX_TRIALS} trials at once')
    x = lab(cfg); cs = [_config(cfg, c) for c in configs]
    for c in cs:
        if wrong := x.check(c): raise ValueError('; '.join(wrong))
    if w := _nesting_now(): raise RuntimeError(w)
    ids = [x.configure(c)['id'] for c in cs]
    for i in ids: _start(x, i)
    return dict(ids=ids)


def again(cfg, id):
    """the same settings with the library and the decisions of now (it may become another trial). One that is done is laid again only
    where drawings are missing: its program ended before they were made. started = whether anything runs now"""
    with _L:
        x = lab(cfg); e = experiment(cfg, id)
        if e['status'] in ('queued', 'running'): return dict(ids=[id], started=False)
        c = _config(cfg, e['config'])
        if wrong := x.check(c): raise ValueError('; '.join(wrong))
        new = x.configure(c)['id']
        if new == id and e['status'] == 'done':
            if all(p['picture'] for ps in e['programs'].values() for p in ps): return dict(ids=[id], started=False)
            if w := _nesting_now(): raise RuntimeError(w)
            shutil.copyfile(_stored(id), _made(_before(id))); x.forget(id); shutil.rmtree(os.path.join(ROOT, 'pictures', id), ignore_errors=True); x.configure(c)      # drawings of the old layout are not those of the new one
        _start(x, new)
    return dict(ids=[new], started=True)


def stop(cfg, id):
    with _L:
        job = _JOBS.get(id)
        if job is None or job.done(): raise RuntimeError('It does not run any more')
        if lab(cfg).laid(id): raise RuntimeError('It is laid, its drawings are being made: a moment')
        _STOPPED.add(id)
        if job.cancel(): _after(id)
        elif _PROC['id'] == id: _kill(_PROC['proc'])
    return dict(ok=True)


def take_out(cfg, id, dest):
    """a trial leaves the list with its drawings; dest(path) = where a file or folder of it is kept (trash.delete_trial). The decisions
    about parts and sheets do not stand on a trial: they stay"""
    with _L:
        x = lab(cfg); job = _JOBS.get(id); e = x.results(id); pictures = os.path.join(ROOT, 'pictures', id)
        if (job and not job.done()) or e['status'] in ('queued', 'running'): raise RuntimeError('This trial runs or waits its turn: stop it first')
        if os.path.exists(_stored(id)): shutil.copyfile(_stored(id), dest(_stored(id)))      # kept before it goes
        x.forget(id)
        if os.path.isdir(pictures): shutil.move(pictures, dest(pictures))
        _SAID.pop(id, None); _STOPPED.discard(id)
    return e


def compare(cfg, ids, goals):
    x = lab(cfg)
    if not isinstance(ids, list) or not isinstance(goals, list) or not all(isinstance(i, str) for i in ids + goals): raise ValueError('ids and goals are lists of texts')
    return dict(x.compare(ids, operator=True), recommendation=x.recommend(ids, goals))


def decide_part(cfg, model, part, decision, by, count=None, stock=None):
    """use = it is right as it is linked (count = its pieces for a unit where they are open), leave = not made with this
    model's units here, open = the decision is taken back"""
    with _L:
        d = _decisions(); rows = d['parts'].setdefault(model, {})
        row = next((r for r in lab(cfg).parts(model)['parts'] if r['part'] == part), None)
        if row is None: raise ValueError(f'{model} has no part {part}')
        if decision == 'open': rows.pop(part, None)
        elif decision == 'leave': rows[part] = dict(decision='leave')
        elif decision == 'use':
            if row['size'] is None: raise ValueError(f'{part} has no drawing: it cannot be laid, only left out')
            if count is not None and (isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 1000): raise ValueError('Pieces for a unit: a whole number from 1 to 1000')
            thickness, material, linked = _library_part(cfg, model, part)
            if count is None and linked is None: raise ValueError(f'{part}: how many pieces one unit takes is not known; write it')
            if stock:
                thick, mat = _stock(stock)
                if thickness not in (None, thick) or material not in (None, mat): raise ValueError(f'{part} is {row["stock"]} in the library, not {stock}')
            elif None in (thickness, material): raise ValueError(f'{part}: its thickness or material is not known; write it')
            rows[part] = {k: v for k, v in dict(decision='use', count=count, stock=stock if None in (thickness, material) else None).items() if v is not None}
        else: raise ValueError(f'Unknown decision {decision!r}')
        if not rows: d['parts'].pop(model)
        _decided(d, dict(what='part', model=model, part=part, decision=decision, count=count, stock=stock, was_open=row['open']), by)
    return parts(cfg, model)


def _library_part(cfg, model, part):
    """(thickness, material, pieces for a unit) as the library links it, without any decision; None = not known"""
    p, n = next((p, n) for k in lab(cfg).source.links(model).links for p, n in zip(k.parts, k.counts) if p.name == part)
    return (p.stock.thickness, p.stock.material, n) if p.stock else (None, None, n)


def decide_sheet(cfg, stock, size, on, by):
    _stock(stock); size = _size(size)
    with _L:
        d = _decisions(); sizes = [s for s in d['sheets'].get(stock, []) if s != size]
        if on: sizes.append(size)
        elif size not in d['sheets'].get(stock, []): raise ValueError(f'{size} comes from the operator\'s programs, it was not added here')
        d['sheets'][stock] = sizes
        if not sizes: d['sheets'].pop(stock)
        _decided(d, dict(what='sheet', stock=stock, size=size, on=bool(on)), by)
    return overview(cfg)


def proposals(cfg): return lab(cfg).proposals()


def decide_proposal(cfg, number, yes, by):
    if isinstance(number, bool) or not isinstance(number, int): raise ValueError('Which proposal?')
    return lab(cfg).decide(number, bool(yes), str(by or ''))


# ---------------------------------------------------------------- the copilot

def _log(): return os.path.join(ROOT, 'usage.jsonl')


def _today():
    """$ of the copilot today (UTC, as the log is written)"""
    day, usd = time.strftime('%Y-%m-%d', time.gmtime()), 0.0
    try:
        with open(_log(), encoding='utf-8') as f:
            for line in f:
                try: r = json.loads(line)
                except ValueError: continue
                if str(r.get('at', '')).startswith(day): usd += float(r.get('usd') or 0)
    except FileNotFoundError: pass
    return usd


def copilot(cfg):
    own = cfg.get('nest_lab') or {}
    why = "the package anthropic is not installed" if importlib.util.find_spec('anthropic') is None else "ANTHROPIC_API_KEY is not set" if not os.environ.get('ANTHROPIC_API_KEY') else None
    return dict(available=why is None, why=why, usd_talk=float(own.get('usd_per_conversation', 1.0)), usd_day=float(own.get('usd_per_day', 5.0)), usd_today=round(_today(), 4))


def ask(cfg, text, talk=None):
    """the answer comes with `talk`: a question can take minutes"""
    text = str(text or '').strip()
    if not text or len(text) > MAX_TEXT: raise ValueError(f'A question of 1 to {MAX_TEXT} characters')
    c = copilot(cfg)
    if not c['available']: raise RuntimeError(f'The copilot is off: {c["why"]}. Everything can be done by hand')
    x = lab(cfg); n = _nestlab(cfg)
    with _L:
        busy = [t for t in _TALKS.values() if t['busy']]                        # each may still use what is left of its conversation
        if talk in _TALKS and _TALKS[talk]['busy']: raise RuntimeError('The last question is still being answered')
        if len(busy) >= 3: raise RuntimeError('Three questions are being answered now: try again in a minute')
        if _today() + sum(max(0, c['usd_talk'] - t['copilot'].spent) for t in busy) >= c['usd_day']: raise RuntimeError(f"The copilot has used today's ${c['usd_day']:.2f}, with the questions being answered now. Everything can be done by hand")
        if talk is None:
            while len(_TALKS) >= MAX_TALKS and (old := next((k for k, t in _TALKS.items() if not t['busy']), None)): _TALKS.pop(old)
            talk = uuid.uuid4().hex
            model = (cfg.get('nest_lab') or {}).get('model')
            _TALKS[talk] = dict(busy=False, messages=[], copilot=n.Copilot(x, n.Claude(model) if model else n.Claude(), n.Budget(usd=c['usd_talk']), _log()))
        t = _TALKS.get(talk)
        if t is None: raise FileNotFoundError('This conversation is over: start a new one')
        t['busy'] = True; t['copilot'].lab = x; t['messages'].append(dict(role='user', text=text))
    threading.Thread(target=_answer, args=(t, text), daemon=True).start()
    return dict(talk=talk)


def _answer(t, text):
    try:
        a = t['copilot'].ask(text)
        m = dict(role='copilot', text=a.text, stop=a.stop, why=a.why, unsourced=list(a.unsourced), used=list(a.used))
    except Exception as e: m = dict(role='copilot', text='', stop='broken', why=f'{type(e).__name__}', unsourced=[], used=[])
    with _L: t['messages'].append(m); t['busy'] = False


def talk(id):
    with _L:
        t = _TALKS.get(id)
        if t is None: raise FileNotFoundError('This conversation is over: start a new one')
        return dict(busy=t['busy'], messages=list(t['messages']), usd=round(t['copilot'].spent, 4))


def get(cfg, what, q):
    """GET /api/nest_lab/<what>"""
    calls = {'overview': lambda: overview(cfg), 'parts': lambda: parts(cfg, q['model']), 'experiments': lambda: experiments(cfg, q.get('model')), 'experiment': lambda: experiment(cfg, q['id']),
             'proposals': lambda: proposals(cfg), 'talk': lambda: talk(q['id'])}
    if what not in calls: raise FileNotFoundError(what)
    return calls[what]()


def post(cfg, what, b):
    """POST /api/nest_lab/<what>"""
    calls = {'start': lambda: start(cfg, b.get('configs')), 'again': lambda: again(cfg, b['id']), 'stop': lambda: stop(cfg, b['id']), 'compare': lambda: compare(cfg, b.get('ids'), b.get('goals')),
             'decide_part': lambda: decide_part(cfg, b['model'], b['part'], b.get('decision'), b.get('by'), b.get('count'), b.get('stock')),
             'decide_sheet': lambda: decide_sheet(cfg, b.get('stock'), b.get('size'), b.get('on'), b.get('by')),
             'decide_proposal': lambda: decide_proposal(cfg, b.get('number'), b.get('yes'), b.get('by')), 'ask': lambda: ask(cfg, b.get('text'), b.get('talk'))}
    if what not in calls: raise FileNotFoundError(what)
    if not isinstance(b, dict): raise ValueError('An object is expected')
    for k in ('id', 'model', 'part', 'stock', 'size', 'text', 'talk'):
        if b.get(k) is not None and not isinstance(b[k], str): raise ValueError(f'{k} is a text, not {b[k]!r}')
    return calls[what]()
