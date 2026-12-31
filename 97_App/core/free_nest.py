"""#378 Free nesting (ADR 0039): a free list of Bodor parts and quantities nested, drawn and exported as DXF, with no weekly
plan. The engine does the work (engine/plan_build/plan/free_nest.py: the plan's own rows of the parts, the plan's own
nest); the app keeps the jobs in 97_App/data/free_nest/<id>/ (job.json, job.log, work/, out/) and runs one at a time, in
the background at a lower CPU priority. A job never writes to a plan, the backlog or the machines."""
import datetime as dt, hashlib, json, os, re, shutil, subprocess, tempfile, threading, time
from .common import DATA_DIR, background, end_tree
from . import db, nest_settings, project_library, projects, runner
from .library import model_ids

ROOT = os.path.join(DATA_DIR, 'free_nest')
PARTS_DIR = os.path.join(ROOT, '_parts')
KEEP = 20                       # jobs kept on disk, newest first
MAX_LINES, MAX_QTY, MAX_UNITS = 400, 10000, 1000
PARTS_TIMEOUT_S, JOB_TIMEOUT_S = 120, 3 * 3600
ASSYS = tuple(runner.ASSY)
_JOB = dict(id=None, proc=None, started=None)
_QUEUE = []                     # the variants that wait their turn (ids)
_STOPPED = 'STOPPED'            # the mark in the folder of a job that was stopped on request
_DONE = {}                      # (id, mtime of its result / log) -> the list's row of a finished job (it never changes)
_PARTS = {}                     # (model, library stamp) -> parts: the plan's rows of one unit do not change between two library edits
_PARTS_LOCK = threading.Lock()  # one reading at a time (requests come on the server's threads)
BUSY = dict(run='a plan is being built', sim='a what-if runs', compare='a method comparison runs', redraw='sheets are being redrawn',
            manual='a manual plan session is being prepared', dxf='DXF files are being made', nest_lab='a trial of the Nesting lab runs')   # runner.busy() keys that hold a nesting


def _script(cfg):
    return os.path.join(cfg['engine_dir'], 'plan_build', 'plan', 'free_nest.py')


def _env(cfg, folder, **extra):
    return runner.engine_env(folder, CL_ROOT=cfg['library_root'], **extra)


def running():
    return runner._alive(_JOB['proc'])


def models(cfg):
    """the library's TX models, for the model pick"""
    return sorted(model_ids(cfg))


def _stamp(cfg):
    """what a model's parts are read from, as one stamp: the library's cut parts, the confirmed projects and the engine's assemblies / ERP pickles.
    A change gives new parts"""
    base = os.path.join(cfg['engine_dir'], 'plan_build')
    files = [os.path.join(cfg['library_root'], '10_TX_Library', 'tx_cut_parts.csv')] + [os.path.join(base, f) for f in ('A.pkl', 'B.pkl')]
    return (*(os.stat(f).st_mtime_ns for f in files if os.path.exists(f)), project_library.stamp())


def parts(cfg, model, draft=False):
    """{model, parts: [{model, assy, part, thk, mat, size, per_unit, L, W}]}: the Bodor parts of ONE unit of the model, as a plan
    makes them (plan.py). Refused for a model the library does not have.
    draft: of its newest project, not confirmed, as it stands (R23), with what was guessed for it and what cannot be laid"""
    model = str(model or '').strip()
    if draft:
        x = projects.draft(cfg, model)
        with _PARTS_LOCK: return dict(model=model, parts=_read(cfg, [model], {model: x}).get(model, []), draft=_told(x))
    if model not in model_ids(cfg): raise ValueError(f'{model or "(no model)"} is not a model of the library')
    return dict(model=model, parts=parts_of(cfg, [model])[model])


def _told(x): return {k: x[k] for k in ('version', 'sign', 'guessed', 'no_assembly', 'left', 'missing', 'questions')}


def _read(cfg, models, drafts=None):
    """{model: parts} by one engine run"""
    what = ', '.join(models)
    os.makedirs(PARTS_DIR, exist_ok=True)
    tmp = tempfile.mkdtemp(dir=PARTS_DIR); work = os.path.join(tmp, 'work')
    try:
        project_library.write(cfg, tmp, drafts=drafts)
        try:
            r = subprocess.run([cfg['python'], _script(cfg), 'parts', work, *models], cwd=tmp, env=_env(cfg, tmp), capture_output=True,
                               text=True, timeout=PARTS_TIMEOUT_S, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except subprocess.TimeoutExpired:
            raise RuntimeError(f'Reading the parts of {what} took more than {PARTS_TIMEOUT_S // 60} minutes')
        out = os.path.join(work, 'parts.json')
        if r.returncode or not os.path.exists(out):
            raise RuntimeError(f'Could not read the parts of {what}: ' + ((r.stdout or '') + (r.stderr or '')).strip()[-400:])
        with open(out, encoding='utf-8') as f: return json.load(f)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def parts_of(cfg, models):
    """{model: parts} of library models (checked by the caller): the ones not read since the last library edit are read
    in ONE engine run (the plan's rows of one unit do not change between two library edits)"""
    stamp = _stamp(cfg)
    if all((m, stamp) in _PARTS for m in models): return {m: _PARTS[(m, stamp)] for m in models}
    with _PARTS_LOCK:
        for k in [k for k in _PARTS if k[1] != stamp]: del _PARTS[k]       # read before the last library edit
        missing = [m for m in dict.fromkeys(models) if (m, stamp) not in _PARTS]
        if missing:
            got = _read(cfg, missing)
            for m in missing: _PARTS[(m, stamp)] = got.get(m, [])
    return {m: _PARTS[(m, stamp)] for m in models}


def _num(v, name, lo, hi, whole=True):
    try: x = float(v)
    except (TypeError, ValueError): raise ValueError(f'{name}: {v!r} is not a number')
    if whole and x != int(x): raise ValueError(f'{name}: {v!r} is not a whole number')
    if not lo <= x <= hi: raise ValueError(f'{name}: {v!r} is not between {lo} and {hi}')
    return int(x) if whole else x


def lines_value(lines):
    """the lines as the engine takes them; the same part twice becomes one line (pieces and whole units added)"""
    if not isinstance(lines, list) or not lines: raise ValueError('Add at least one part to nest')
    if len(lines) > MAX_LINES: raise ValueError(f'At most {MAX_LINES} lines in one free nesting')
    out = {}
    for i, x in enumerate(lines, 1):
        if not isinstance(x, dict): raise ValueError(f'Line {i}: not a part line')
        ln = dict(model=str(x.get('model') or '').strip(), assy=str(x.get('assy') or ''), part=str(x.get('part') or '').strip(),
                  thk=_num(x.get('thk'), f'Line {i} thickness', 0.1, 100, whole=False), mat=str(x.get('mat') or '').strip(),
                  size=str(x.get('size') or '').strip(), qty=_num(x.get('qty'), f'Line {i} pieces', 1, MAX_QTY),
                  units=_num(x.get('units') or 0, f'Line {i} units', 0, MAX_UNITS))
        if not ln['model'] or not ln['part'] or not ln['mat']: raise ValueError(f'Line {i}: model, part and material are needed')
        if ln['assy'] not in ASSYS: raise ValueError(f'Line {i}: assembly {ln["assy"]!r} is not one of {", ".join(ASSYS)}')
        if not re.fullmatch(r'\d{3,4}x\d{3,4}', ln['size']): raise ValueError(f'Line {i}: sheet size {ln["size"]!r} is not like 1220x2440')
        if sheet := _sheet(x.get('sheet'), f'Line {i}'): ln['sheet'] = sheet
        if _add(out, ln)['qty'] > MAX_QTY: raise ValueError(f'{ln["part"]}: more than {MAX_QTY} pieces')
    return list(out.values())


def _sheet(v, name):
    """the sheet a person chose for a line, the short side first; None: the plan's own"""
    v = str(v or '').strip().lower().replace('×', 'x').replace(' ', '')
    if not v: return None
    if not re.fullmatch(r'\d{3,4}x\d{3,4}', v): raise ValueError(f'{name}: sheet {v!r} is not like 1220x2440')
    a, b = sorted(map(int, v.split('x')))
    if a < 300 or b > 6500: raise ValueError(f'{name}: a sheet of {a}x{b} mm is outside 300 to 6500 mm')
    return f'{a}x{b}'


def _line_key(ln):
    return tuple(ln[f] for f in ('model', 'assy', 'part', 'thk', 'mat', 'size'))


def _add(out, ln):
    """ln into {key: line}: two whole-unit lines of one part add their units; with loose pieces the line is loose -> the line"""
    k = _line_key(ln)
    if k not in out: out[k] = dict(ln); return out[k]
    o = out[k]; o.update({f: ln[f] for f in ('sheet',) if f in ln})
    o['units'] = o['units'] + ln['units'] if o['units'] and ln['units'] else 0; o['qty'] += ln['qty']
    return o


# ---------------------------------------------------------------- a request (D256): orders, mixing, what matters first, wishes, variants
ROLES = ('whole', 'fill')               # comes out complete / only into the free room of the others
MIX = ('saves', 'always', 'never')      # orders on common sheets: only where that needs fewer sheets, always, never
FIRST = ('sheets', 'programs', 'clean', 'due')
WANTS = ('alone', 'together', 'per_sheet', 'clean_end')
MAX_ORDERS, MAX_VARIANTS, MAX_PIECES = 60, 8, 100000


def _one_of(v, name, allowed):
    if v not in allowed: raise ValueError(f'{name}: {v!r} is not one of {", ".join(allowed)}')
    return v


def _text(v, name, most=40):
    v = str(v or '').strip()
    if len(v) > most: raise ValueError(f'{name}: at most {most} characters')
    return v


def orders_value(cfg, orders):
    """-> (the orders as they are kept, their lines, the lines of those that only fill)"""
    if not isinstance(orders, list) or len(orders) > MAX_ORDERS: raise ValueError(f'orders: a list of at most {MAX_ORDERS}')
    known, out, seen = model_ids(cfg), [], set()
    for i, x in enumerate(orders, 1):
        if not isinstance(x, dict): raise ValueError(f'Order {i}: not an order')
        m = _text(x.get('model'), f'Order {i} model'); u = x.get('units')
        if m not in known: raise ValueError(f'Order {i}: {m or "(no model)"} is not a model of the library')
        if isinstance(u, dict):
            if set(u) - set(ASSYS): raise ValueError(f'Order {i}: units of {", ".join(map(str, sorted(set(u) - set(ASSYS))))}: the assemblies are {", ".join(ASSYS)}')
            u = {a: _num(n or 0, f'Order {i} units of {a}', 0, MAX_UNITS) for a, n in u.items()}
            if not any(u.values()): raise ValueError(f'Order {i}: no units')
        else: u = _num(u, f'Order {i} units', 1, MAX_UNITS)
        o = dict(model=m, units=u, so=_text(x.get('so'), f'Order {i} SO'), mo=_text(x.get('mo'), f'Order {i} MO'), due=_text(x.get('due'), f'Order {i} due'), role=_one_of(x.get('role') or 'whole', f'Order {i} role', ROLES))
        if x.get('of') not in (None, ''): o['of'] = _num(x['of'], f'Order {i} units of the month', 1, 100000)
        if o['due']:
            try: dt.date.fromisoformat(o['due'])
            except ValueError: raise ValueError(f"Order {i} due: {o['due']!r} is not a day like 2026-12-31") from None
        if o['mo'] and (m, o['mo']) in seen: raise ValueError(f"Order {i}: {m} with MO {o['mo']} is in the list already")
        seen.add((m, o['mo'])); out.append(o)
    if out and not any(o['role'] == 'whole' for o in out): raise ValueError('One order at least must come out complete: there is no sheet yet whose free room the others could fill')
    parts = parts_of(cfg, list(dict.fromkeys(o['model'] for o in out))) if out else {}; lines, fill = [], []
    for i, o in enumerate(out):
        for p in parts[o['model']]:
            u = o['units'] if isinstance(o['units'], int) else o['units'].get(p['assy'], 0)
            if p['per_unit'] * u > MAX_QTY: raise ValueError(f"Order {i + 1}: {p['part']}: more than {MAX_QTY:,} pieces")
            if u: (lines if o['role'] == 'whole' else fill).append(dict({f: p[f] for f in ('model', 'assy', 'part', 'thk', 'mat', 'size')}, qty=p['per_unit'] * u, units=u, so=o['so'], mo=o['mo'], due=o['due'], order=i))
    return out, lines, fill


def sheets_value(v):
    """[{mat, thk, sheet}]: the sheet of each material and thickness that a person chose"""
    if not isinstance(v or [], list): raise ValueError('sheets: a list of {mat, thk, sheet}')
    out = {}
    for i, x in enumerate(v or [], 1):
        if not isinstance(x, dict): raise ValueError(f'Sheet {i}: not a choice')
        if s := _sheet(x.get('sheet'), f'Sheet {i}'): out[str(x.get('mat') or ''), _num(x.get('thk'), f'Sheet {i} thickness', 0.1, 100, whole=False)] = s
    return out


def wishes_value(v):
    if not isinstance(v or [], list) or len(v or []) > 40: raise ValueError('wishes: a list of at most 40')
    out = []
    for i, x in enumerate(v or [], 1):
        if not isinstance(x, dict): raise ValueError(f'Wish {i}: not a wish')
        w = dict(want=_one_of(x.get('want'), f'Wish {i}', WANTS))
        if w['want'] in ('alone', 'together'):
            ps = x.get('parts')
            if not isinstance(ps, list) or not ps or not all(isinstance(p, dict) for p in ps): raise ValueError(f'Wish {i}: name its parts')
            w['parts'] = [dict(model=str(p.get('model') or ''), assy=str(p.get('assy') or ''), part=str(p.get('part') or ''), mat=str(p.get('mat') or ''), thk=_num(p.get('thk'), f'Wish {i} thickness', 0.1, 100, whole=False)) for p in ps]
        else:
            w.update(mat=_text(x.get('mat'), f'Wish {i} material'), thk=_num(x.get('thk'), f'Wish {i} thickness', 0.1, 100, whole=False))
            if w['want'] == 'per_sheet': w.update(model=_text(x.get('model'), f'Wish {i} model'), n=_num(x.get('n'), f'Wish {i} units a sheet', 1, 100))
            else: w['n'] = _num(x.get('n') or 1000, f'Wish {i} mm', 100, 6000)
        out.append(w)
    return out


def choices_value(b):
    """what a trial may choose otherwise than another one of the same orders"""
    first = b.get('first') or []
    if not isinstance(first, list) or len(set(map(str, first))) != len(first): raise ValueError('first: a list, each once')
    for f in first: _one_of(f, 'first', FIRST)
    first = [*first, *(f for f in FIRST if f not in first)] if first else []
    if not isinstance(b.get('stock', True), bool): raise ValueError('stock: true (stop at the sheets that are there) or false')
    return dict(stock=b.get('stock', True), mix=_one_of(b.get('mix') or 'saves', 'mix', MIX), first=first, sheets=[dict(mat=m, thk=t, sheet=s) for (m, t), s in sheets_value(b.get('sheets')).items()], wishes=wishes_value(b.get('wishes')))


def edge_value(cfg, v):
    """mm kept free at the sheet's edge, for this nesting alone; None: the library's usual edge (NR02). Never under its least one (NR23)"""
    if v in (None, ''): return None
    lib = nest_settings.library(cfg); e = _num(str(v), 'edge', lib['edge_min'], nest_settings.KNOWN['edge']['max'], whole=False)
    return None if e == lib['edge'] else e


def request_value(cfg, b):
    """{lines?, orders?, mix, first, sheets, wishes, stock, edge, variants?} -> [job]: one for each variant (its name and what it chooses otherwise)"""
    if not isinstance(b, dict): raise ValueError('Not a nesting request')
    orders, mine, fill = orders_value(cfg, b.get('orders') or [])
    loose = lines_value(b['lines']) if b.get('lines') or not orders else []
    if len(loose) + len(mine) + len(fill) > 20 * MAX_LINES: raise ValueError('Too many parts in one nesting')
    if sum(x['qty'] for x in [*loose, *mine, *fill]) > MAX_PIECES: raise ValueError(f'At most {MAX_PIECES:,} pieces in one nesting')
    here = {(x['mat'], x['thk']) for x in [*loose, *mine, *fill]}
    vs = b.get('variants') or [{}]
    if not isinstance(vs, list) or len(vs) > MAX_VARIANTS or not all(isinstance(v, dict) for v in vs): raise ValueError(f'variants: a list of at most {MAX_VARIANTS}')
    out = []
    for i, v in enumerate(vs, 1):
        if set(v) - {'name', 'mix', 'first', 'sheets', 'wishes', 'stock', 'edge'}: raise ValueError(f'Variant {i}: only name, mix, first, sheets, wishes, stock and edge may differ')
        c = choices_value({**b, **v}); edge = edge_value(cfg, {**b, **v}.get('edge')); on = {(x['mat'], x['thk']): x['sheet'] for x in c['sheets']}; own = 'sheets' in v
        if gone := sorted(set(on) - here): raise ValueError(f'sheets: nothing of {gone[0][1]:g} mm {gone[0][0]} is nested here')
        def put(ls):                     # a line's own sheet stands, except where a variant is about the sheets
            s = lambda ln: (on.get((ln['mat'], ln['thk'])) or ln.get('sheet')) if own else (ln.get('sheet') or on.get((ln['mat'], ln['thk'])))
            return [{**ln, **({'sheet': z} if (z := s(ln)) else {})} for ln in ls]
        out.append(dict(name=_text(v.get('name') or (f'Variant {i}' if len(vs) > 1 else ''), f'Variant {i} name'), lines=put([*loose, *mine]), orders=orders, fill=dict(lines=put(fill)), **c, **({'edge': edge} if edge is not None else {})))
    return out


def _there(cfg, wanted):
    """the requests with the counted sheets of their materials beside them (D261); one that is not to stop at them, or of which nobody counted a sheet, as it was"""
    if not any(J.get('stock') for J in wanted): return wanted
    from . import today
    conn = db.connect()
    try: rows, unread = today.free(cfg, conn)
    finally: conn.close()
    out = []
    for J in wanted:
        here = {(x['mat'], x['thk']) for x in J['lines']}; mine = [x for x in rows if (x['mat'], x['thk']) in here] if J.get('stock') else []
        out.append(dict(J, there=mine, there_unread=unread) if mine else J)
    return out


def _refuse_if_busy():
    if running(): raise RuntimeError('A free nesting is running; wait until it finishes')
    if _QUEUE: raise RuntimeError('Trials of the last free nesting still wait their turn; wait, or stop them')
    now = runner.busy()
    held = [why for k, why in BUSY.items() if now.get(k)]
    if held: raise RuntimeError(f'The planner is busy ({held[0]}); free nesting waits until it finishes')


def start(cfg, b, draft=None):
    """a new free nesting of the request (a list of lines alone is one too) -> {id, ids}. One at a time, and not while the planner nests
    anything else (a plan build, a what-if, ...): the server has 2 cores. The variants of a request follow one another, each a trial of its own.
    draft: {model: the sign that `parts` gave} whose project is laid as it stands, not confirmed (R23): the job is marked so and gives no
    cutting files. Refused where the list changed since: the pieces of the lines were counted from it"""
    b = dict(lines=b) if isinstance(b, list) else dict(b) if isinstance(b, dict) else b
    if draft and isinstance(b, dict): b['draft'] = draft
    wanted = request_value(cfg, b)
    draft = b.get('draft') or {}
    if not isinstance(draft, dict) or any(m not in {x['model'] for J in wanted for x in J['lines']} for m in draft): raise ValueError('draft: {a model of these lines: the sign of its parts}')
    drafts = {m: projects.draft(cfg, m) for m in draft}
    for m, x in drafts.items():
        if x['sign'] != draft[m]: raise RuntimeError(f'The parts of {m} changed since they were read: put them in again')
        if any(o['model'] == m for o in wanted[0]['orders']): raise ValueError(f'{m}: its drawing is not confirmed, so it cannot be an order; put its parts in as lines')
    if drafts: wanted = [dict(J, draft={m: _told(x) for m, x in drafts.items()}) for J in wanted]
    _refuse_if_busy()
    wanted = _there(cfg, wanted)
    with runner._LOCK:                           # runner.start checks a running free nesting under the same lock
        _refuse_if_busy()
        ids = []
        try:
            for J in wanted: ids.append(_folder_for(cfg, J, drafts))
            _launch(cfg, ids[0])
        except BaseException:                   # nothing started: no folder stays behind as a trial that failed, and none waits for its turn
            for jid in ids: shutil.rmtree(os.path.join(ROOT, jid), ignore_errors=True)
            raise
        _QUEUE.extend(ids[1:])
        _prune()
        return dict(id=ids[0], ids=ids)


def _folder_for(cfg, J, drafts=None):
    jid = base = 'F' + dt.datetime.now().strftime('%Y%m%d-%H%M%S'); n = 2
    while os.path.exists(os.path.join(ROOT, jid)): jid = f'{base}-{n}'; n += 1
    folder = os.path.join(ROOT, jid)
    os.makedirs(folder)
    try:
        project_library.write(cfg, folder, drafts=drafts)          # takes seconds: before job.json, without which the list does not show the folder as a job that failed
        with open(os.path.join(folder, 'job.json'), 'w', encoding='utf-8', newline='\n') as f:
            json.dump(dict(method=runner.NEST_METHOD, created=dt.datetime.now().isoformat(timespec='seconds'), **J), f, indent=1)
    except BaseException: shutil.rmtree(folder, ignore_errors=True); raise
    return jid


def _launch(cfg, jid):
    folder = os.path.join(ROOT, jid); os.makedirs(runner.NEST_CACHE_DIR, exist_ok=True)
    lf = open(os.path.join(folder, 'job.log'), 'w', encoding='utf-8')
    from . import hand_nest
    try: hand = hand_nest.write_input(cfg, folder, '')         # the kept hand nests are one more way (D255)
    except Exception as e: hand = None; lf.write(f'The nests kept by hand could not be read ({type(e).__name__}: {e}): nested without them\n'); lf.flush()
    cmd, kw = background([cfg['python'], '-u', _script(cfg), 'nest', folder])
    if os.name != 'nt': kw['start_new_session'] = True        # its own group: a stop ends its solver workers too
    try:
        proc = subprocess.Popen(cmd, cwd=folder, env=_env(cfg, folder, NEST_CACHE=runner.NEST_CACHE_DIR, **({'HAND_NESTS': hand} if hand else {})), stdout=lf, stderr=subprocess.STDOUT, **kw)
    except OSError:
        lf.close(); shutil.rmtree(folder, ignore_errors=True)
        raise
    _JOB.update(id=jid, proc=proc, started=time.time())
    threading.Thread(target=_wait, args=(cfg, proc, lf), daemon=True).start()


def stop(jid):
    """stop the free nesting that runs now. jid = the one meant: a stop that comes late never ends the one after it"""
    jid, f = _folder(jid); mark = os.path.join(f, _STOPPED)
    with runner._LOCK:
        if jid in _QUEUE: _QUEUE.remove(jid); open(mark, 'w').close(); return dict(ok=True)       # a variant that waits its turn
        proc = _JOB['proc']
        if jid != _JOB['id'] or not runner._alive(proc): raise RuntimeError('This free nesting is not running any more, so there is nothing to stop')
        open(mark, 'w').close(); end_tree(proc)
    proc.wait(10)
    if os.path.exists(os.path.join(f, 'out', 'result.json')):       # it ended at the same moment: its result stands
        os.remove(mark); raise RuntimeError('This free nesting ended at the same moment: its result is in the list')
    return dict(ok=True)


def lines(jid):
    """what a job nested, as it was given: to nest it again"""
    _, f = _folder(jid)
    with open(os.path.join(f, 'job.json'), encoding='utf-8') as h: J = json.load(h)
    return dict(lines=[{k: v for k, v in x.items() if k != 'order'} for x in J['lines'] if x.get('order') is None], **{k: J.get(k) or [] for k in ('orders', 'first', 'sheets', 'wishes')}, mix=J.get('mix') or 'always', stock=J.get('stock', True), edge=J.get('edge'), draft={m: x['sign'] for m, x in (J.get('draft') or {}).items()})


def _kind(mat):
    """'MS HR', 'MS' -> MS; 'SS', 'S.S' -> SS: the operator's programs name a material in more ways than one"""
    return (str(mat or '').replace('.', '').split() or [''])[0]


def operator(cfg, jid):
    """the cutting programs the operator made for the models of a trial, in its thicknesses: how many units each was made for is not
    known, so only the use of the sheet can be held against it"""
    from . import nest_lab
    ls = lines(jid)['lines']; have = {(x['thk'], _kind(x['mat'])) for x in ls}
    return dict(programs=[dict(p, model=m) for m in sorted({x['model'] for x in ls}) for p in nest_lab.operator(cfg, m)
                          if (float(p['thickness']), _kind(p['material'])) in have])


def _settings(lines):
    """what a person set beside the parts, in words"""
    return '; '.join(dict.fromkeys(f"{x['thk']:g} mm {x['mat']} on {x['sheet']}" for x in sorted(lines, key=lambda x: (x['mat'], x['thk'])) if x.get('sheet')))


FIRST_SAID = dict(sheets='fewest sheets', programs='fewest programs', due='earliest order', clean='a clean piece')
WISH_SAID = dict(alone='alone', together='together', per_sheet='units a sheet', clean_end='a clean end')


def _asked(J):
    """the name of a trial and what it was asked beside its sheets, in words"""
    edge = f"{J['edge']:g} mm at the edge" if J.get('edge') is not None else ''           # the page may name the trial so
    said = [J.get('name'), edge if edge not in (J.get('name') or '') else None, 'as if every sheet were there' if J.get('stock') is False else None, None if J.get('name') else {'never': 'orders never mixed', 'always': 'orders mixed'}.get(J.get('mix') if J.get('orders') else None), J.get('first') and f"{FIRST_SAID[J['first'][0]]} first", ', '.join(dict.fromkeys(WISH_SAID[w['want']] for w in J.get('wishes') or []))]
    return '; '.join(x for x in said if x)


def _next(cfg):
    """the variant whose turn it is, once the one before it has ended"""
    with runner._LOCK:
        if not _QUEUE or running() or any(runner.busy().get(k) for k in BUSY): return bool(_QUEUE)
        try: _launch(cfg, _QUEUE.pop(0))
        except Exception: return bool(_QUEUE)               # whatever it is, the ones behind it get their turn
    return False


def _wait(cfg, proc, lf):
    try:
        proc.wait(timeout=JOB_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        end_tree(proc); proc.wait()
        lf.write(f'\nStopped after {JOB_TIMEOUT_S // 3600} hours\n')
    lf.close()
    while _next(cfg): time.sleep(5)            # a plan is being built meanwhile: the variant waits for it


def _prune():
    old = _ids()[KEEP:]
    if not old: return
    c = db.connect()
    try: cut = {r[0] for r in c.execute('SELECT DISTINCT plan FROM program_cuts WHERE undone_at IS NULL')}      # its papers say what was cut (page Today)
    finally: c.close()
    for jid in old:
        if jid != _JOB['id'] and jid not in cut and not os.path.exists(os.path.join(ROOT, jid, 'hand')): shutil.rmtree(os.path.join(ROOT, jid), ignore_errors=True)


def _ids():
    return sorted((d for d in os.listdir(ROOT) if d.startswith('F')), reverse=True) if os.path.isdir(ROOT) else []


def _folder(jid):
    jid = os.path.basename(str(jid or ''))
    f = os.path.join(ROOT, jid)
    if not jid.startswith('F') or not os.path.isdir(f): raise FileNotFoundError(f'free nesting {jid!r}')
    return jid, f


def _tail(p, n=15000):
    """the last n bytes of a log (it grows through a run of hours)"""
    if not os.path.exists(p): return ''
    with open(p, 'rb') as f:
        f.seek(max(0, os.path.getsize(p) - n))
        return f.read().decode('utf-8', errors='replace')


def out_of(f):
    """the folder of a job that holds the result in force: out/, or the last version changed by hand (core/hand_nest)"""
    h = os.path.join(f, 'hand')
    try:
        with open(os.path.join(h, 'now.json'), encoding='utf-8') as x: d = os.path.join(h, os.path.basename(json.load(x)['dir']))
        return d if os.path.exists(os.path.join(d, 'result.json')) else os.path.join(f, 'out')
    except (OSError, ValueError, KeyError, TypeError): return os.path.join(f, 'out')


def _mtime(p):
    return os.path.getmtime(p) if os.path.exists(p) else 0


def _said(lines):
    """what a job nests, in words: '12345E11M11 · 7 units, 3 loose lines'"""
    out = []
    for m in dict.fromkeys(x['model'] for x in lines):
        mine = [x for x in lines if x['model'] == m]; units = {int(x.get('units') or 0) for x in mine} - {0}; loose = sum(not x.get('units') for x in mine)
        said = [f"{n} unit{'s'[:n != 1]}" for n in sorted(units)] + ([f"{loose} loose line{'s'[:loose != 1]}"] if loose else [])
        out.append(m + ' · ' + ', '.join(said))
    return '; '.join(sorted(out))


def _same(lines, draft=None):
    """the same parts in the same numbers give the same key, in whatever order they were put in"""
    return hashlib.sha256(json.dumps(sorted([*_line_key(x), int(x['qty'])] for x in lines) + sorted((draft or {}).items()), default=str).encode()).hexdigest()[:12]


def _job(jid, f):
    """one job as the list shows it: state running / done / stopped / failed, its lines, what it gave. A finished job is read once."""
    res, lg = os.path.join(out_of(f), 'result.json'), os.path.join(f, 'job.log')
    live = jid == _JOB['id'] and running()
    key = (jid, res, _mtime(res), _mtime(lg))
    if not live and jid not in _QUEUE and key in _DONE: return _DONE[key]
    J = json.load(open(os.path.join(f, 'job.json'), encoding='utf-8'))
    log = _tail(lg)
    out = dict(id=jid, created=J.get('created'), method=J['method'], lines=len(J['lines']), pieces=sum(int(x['qty']) for x in J['lines']),
               models=sorted({x['model'] for x in J['lines']}), what=_said(J['lines']), versions={m: v for m, v in project_library.sources(f).items() if any(x['model'] == m for x in J['lines'])}, same=_same([*J['lines'], *J.get('fill', {}).get('lines', [])], J.get('draft')), draft=J.get('draft') or {}, settings=_settings(J['lines']), asked=_asked(J), name=J.get('name') or '', choices={k: J.get(k) or d for k, d in (('mix', 'always'), ('first', []), ('sheets', []), ('wishes', []))}, orders=len(J.get('orders') or []), state='running' if live else 'waiting' if jid in _QUEUE else 'done' if os.path.exists(res) else 'failed')
    if live:
        out.update(progress=runner.progress(log), elapsed_s=int(time.time() - _JOB['started']))
    elif out['state'] == 'waiting': return out
    elif out['state'] == 'done':
        R = json.load(open(res, encoding='utf-8'))
        out.update(totals=R.get('totals'), seconds=R.get('seconds'), missing=len(R.get('missing') or []), hand=any(b.get('hand') for b in R['blocks']))
    elif os.path.exists(os.path.join(f, _STOPPED)):
        out.update(state='stopped')
    else:
        out['error'] = ' | '.join(x.strip() for x in log.splitlines()[-4:] if x.strip())[-400:] or 'it stopped before it began'
    if not live:
        for k in [k for k in _DONE if k[0] == jid]: del _DONE[k]
        _DONE[key] = out
    return out


def jobs():
    """the kept free nestings, newest first, and whether one runs now"""
    out = []
    for jid in _ids():
        try: out.append(_job(jid, os.path.join(ROOT, jid)))
        except (OSError, ValueError, KeyError): continue        # a job folder half written or removed meanwhile
    return dict(running=running(), jobs=out)


def result(cfg, jid):
    """a done job's result: its blocks (figures, parts, each layout's drawing and DXF file) and the lines it took; paths of
    the drawings and files are relative to the library root (read by /api/image and /api/download)"""
    jid, f = _folder(jid)
    out = out_of(f); p = os.path.join(out, 'result.json')
    if not os.path.exists(p): raise RuntimeError('This free nesting has no result yet')
    R = json.load(open(p, encoding='utf-8'))
    base = os.path.relpath(out, cfg['library_root']).replace(os.sep, '/')
    zp = os.path.join(out, 'nest_dxf', 'ALL_DXF.zip'); J = json.load(open(os.path.join(f, 'job.json'), encoding='utf-8'))
    old = any('dxf_missing' not in l for b in R['blocks'] for l in b['layouts'] if l['dxf'])          # nested before 31-12: nesting.old_file
    for b in R['blocks']:
        for l in b['layouts']:
            if old: l.update(dxf=None, dxf_check=0)
            l['image'] = f"{base}/{l['image']}"
            if l['dxf']: l['dxf'] = f"{base}/{l['dxf']}"
        for l in (l for x in b.get('others') or [] for l in x['layouts']): l['image'] = f"{base}/{l['image']}"
    R.update(id=jid, draft=J.get('draft') or {}, base=base, all_dxf=f'{base}/nest_dxf/ALL_DXF.zip' if os.path.exists(zp) and not old else '', dxf_old=old,
             lines=J['lines'], name=J.get('name') or '', mix=J.get('mix') or 'always', first=J.get('first') or [], sheets=J.get('sheets') or [], stop_at_stock=J.get('stock', False), there_unread=J.get('there_unread') or [])
    return R
