"""D190 manual plan method (Beda 04-12): Beda places the units on the days himself. The app keeps a manual session per
demand + inputs in 97_App/data/manual/<id>/ (a what-if folder: input/, sched_params.json, backlog_in.csv) and calls the
engine's scheduler/manual_session.py: 'start' (rates pass + the automatic plan of each scheduler.PLAN_METHODS, its layout and numbers) and
'check' (a layout on the stored session: issues, the plan's numbers and the comparison with the automatic plan). The draft
layout is kept in the session folder (draft.json). The build itself is the normal /api/run/start with plan_method =
manual and the layout. These are also the in-app AI's tools: start / status / session / check / save."""
import datetime as dt, hashlib, json, os, shutil, subprocess, tempfile, threading, time
from .common import DATA_DIR
from . import runner

ROOT = os.path.join(DATA_DIR, 'manual')
SESSION = 'manual_session.json'
DRAFT = 'draft.json'
KEY = 'inputs_key.txt'       # the New plan inputs the session was made for (find() on another device)
_JOBS = {}                 # session id -> start process
_LOCK = threading.Lock()
CHECK_TIMEOUT = 120
KEEP = 20                  # sessions kept on disk
ORPHAN_QUIET = 300          # s without a log line before a session the app lost track of counts as failed


def _folder(sid):
    sid = os.path.basename(str(sid or ''))
    f = os.path.join(ROOT, sid)
    if not sid or not os.path.isdir(f): raise FileNotFoundError(f'manual session {sid!r}')
    return sid, f


def _script(cfg):
    return os.path.join(cfg['scheduler_dir'], 'manual_session.py')


def running():
    return any(runner._alive(p) for p in _JOBS.values())


def inputs_key(did, start_date, first=(), tracker_id=None, lead_days=4, sheet=None, per_day_units=None, scenario=None):
    """the New plan inputs of a session as one key: the same inputs on any device find the same session"""
    v = dict(did=did, start_date=start_date, first=list(first or []), tracker_id=tracker_id, lead_days=lead_days, sheet=sheet,
             per_day_units=per_day_units, scenario=scenario)
    return hashlib.sha1(json.dumps(v, sort_keys=True, default=str).encode()).hexdigest()


def find(*inputs, **kw):
    """the newest session made for these inputs that is ready or still being prepared -> {session_id: id | None}"""
    k = inputs_key(*inputs, **kw)
    for sid in sorted(os.listdir(ROOT), reverse=True) if os.path.isdir(ROOT) else []:
        p = os.path.join(ROOT, sid, KEY)
        if os.path.exists(p) and open(p, encoding='utf-8').read().strip() == k and not status(sid).get('error'):
            return dict(session_id=sid)
    return dict(session_id=None)


def start(cfg, did, start_date, first=(), tracker_id=None, lead_days=4, sheet=None, per_day_units=None, scenario=None):
    """a new manual session for the demand + inputs of New plan -> {session_id}. One start runs at a time."""
    key = inputs_key(did, start_date, first, tracker_id, lead_days, sheet, per_day_units, scenario)
    ms = runner.sim_machines(scenario)        # ADR 0056: Plant setup's lasers, read before the lock
    with _LOCK:
        if running(): raise RuntimeError('A manual session is being prepared; wait until it finishes')
        pv, first = runner._sim_check(cfg, did, start_date, list(first or []), sheet)
        sid = 'M' + dt.datetime.now().strftime('%Y%m%d-%H%M%S')
        folder = os.path.join(ROOT, sid)
        # plan_method of the folder's sched_params: a valid name for the shared writer; the session plans the automatic methods itself
        runner._sim_folder(cfg, did, pv, folder, start_date, first, tracker_id, scenario, lead_days, per_day_units, 'by_model',
                           machines=ms)
        open(os.path.join(folder, KEY), 'w', encoding='utf-8').write(key)
        _JOBS[sid] = runner._sim_proc(cfg, folder, 'manual_session.py', ('start',), 'session.log')
        _prune()
        return dict(session_id=sid)


def _prune():
    """keep the newest KEEP sessions (a session is only the editor's working state; a built plan is in 90_Plans)"""
    for sid in sorted(os.listdir(ROOT), reverse=True)[KEEP:]:
        if not runner._alive(_JOBS.get(sid)): shutil.rmtree(os.path.join(ROOT, sid), ignore_errors=True); _JOBS.pop(sid, None)


def status(sid):
    """{session_id, running, ready, error}"""
    sid, f = _folder(sid)
    p = _JOBS.get(sid); ready = os.path.exists(os.path.join(f, SESSION))
    lg = os.path.join(f, 'session.log')
    log = open(lg, encoding='utf-8', errors='replace').read()[-1500:] if os.path.exists(lg) else ''
    if p is not None: run = runner._alive(p)
    else:   # started before the app restarted: still running while its log grows and shows no error
        run = not ready and bool(log) and 'Traceback' not in log and time.time() - os.path.getmtime(lg) < ORPHAN_QUIET
    out = dict(session_id=sid, running=run, ready=ready)
    if not run and not ready: out['error'] = log or 'not found'
    return out


def session(sid):
    """the editor's data: params, days, lines, each method's layout + numbers, the best method, the saved draft and the
    inputs it was made from (the stored units / rates stay on the server)"""
    sid, f = _folder(sid)
    p = os.path.join(f, SESSION)
    if not os.path.exists(p): raise RuntimeError('The manual session is not ready yet')
    J = json.load(open(p, encoding='utf-8'))
    for k in ('units', 'rates'): J.pop(k, None)
    # a session stored before ADR 0073 also holds the removed methods: the editor gets the kept ones
    J['methods'] = {m: v for m, v in J['methods'].items() if m in runner.AUTO_PLAN_METHODS}
    if J.get('best') not in J['methods']: J['best'] = runner.DEFAULT_PLAN_METHOD
    for m in J['methods'].values(): m.pop('kpis', None)
    d = os.path.join(f, DRAFT)
    J['draft'] = json.load(open(d, encoding='utf-8')) if os.path.exists(d) else None
    J['inputs'] = {k: v for k, v in json.load(open(os.path.join(f, 'sched_params.json'), encoding='utf-8')).items()
                   if k in ('demand_id', 'tracker_id', 'start_date', 'lead_days', 'weekly_sheet', 'per_day_units', 'priority_first', 'scenario')}
    J['session_id'] = sid
    return J


def layout_value(layout, allow_empty=False):
    """a layout as the engine takes it: {ISO date: [{model, so, mo, CF, TC, TN, CB}]} (shape only; the engine checks
    the rules). Dates come back as YYYY-MM-DD. A check or a draft may be empty (every unit 'not placed'); a build not."""
    if not isinstance(layout, dict) or (not layout and not allow_empty): raise ValueError('The manual layout is empty')
    out = {}
    for d, rows in layout.items():
        try: day = dt.date.fromisoformat(str(d)).isoformat()
        except ValueError: raise ValueError(f'Layout: {d!r} is not a date (YYYY-MM-DD)')
        if not isinstance(rows, list): raise ValueError(f'Layout {d}: a list of rows')
        if day in out: raise ValueError(f'Layout: the day {day} is given twice')
        out[day] = []
        for i, r in enumerate(rows, 1):
            if not isinstance(r, dict):
                raise ValueError(f'Layout {day}, row {i}: expected an order')
            entry = {k: str(r.get(k, '')) for k in ('model', 'so', 'mo')}
            for a in runner.ASSY:
                value = r.get(a, 0)
                if isinstance(value, str) and value.strip().isdecimal():
                    value = int(value.strip())
                if type(value) not in (int, float) or not 0 <= value <= 9007199254740991 or value != int(value):
                    raise ValueError(f'Layout {day}, row {i}: {a} needs a non-negative whole quantity')
                entry[a] = int(value)
            out[day].append(entry)
    if not allow_empty and not any(r[a] for rows in out.values() for r in rows for a in runner.ASSY):
        raise ValueError('The manual layout is empty')
    return out


def check(cfg, sid, layout):
    """the engine's check of a layout on the session -> {ok, errors, warnings, issues, kpis, per_day, sched, summary,
    compare}"""
    sid, f = _folder(sid)
    if not os.path.exists(os.path.join(f, SESSION)): raise RuntimeError('The manual session is not ready yet')
    lay = layout_value(layout, allow_empty=True)
    with tempfile.TemporaryDirectory(dir=f) as t:
        li, lo = os.path.join(t, 'layout.json'), os.path.join(t, 'check.json')
        json.dump(lay, open(li, 'w', encoding='utf-8'))
        try:
            r = subprocess.run([cfg['python'], _script(cfg), 'check', f, li, lo], cwd=f, env=runner.engine_env(f), capture_output=True,
                               text=True, timeout=CHECK_TIMEOUT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except subprocess.TimeoutExpired:
            raise RuntimeError('The check took too long')
        if r.returncode or not os.path.exists(lo):
            raise RuntimeError('The check failed: ' + ((r.stdout or '') + (r.stderr or '')).strip()[-600:])
        return json.load(open(lo, encoding='utf-8'))


_ANY = object()


def save(sid, layout, note=None, if_saved=_ANY):
    """the draft layout of the session (Beda leaves the page and comes back on another device). ADR 0058: with if_saved
    (the draft's `saved` stamp it was read at, None = no draft yet) a draft saved by someone else since is never written
    over: RuntimeError (409). The stamp has microseconds, so two quick saves differ."""
    sid, f = _folder(sid)
    lay = layout_value(layout, allow_empty=True)
    with _LOCK:
        if if_saved is not _ANY:
            d = os.path.join(f, DRAFT)
            now = json.load(open(d, encoding='utf-8')).get('saved') if os.path.exists(d) else None
            if now != if_saved:
                raise RuntimeError('The Day layout was saved by someone else meanwhile: read it again')
        tmp = os.path.join(f, DRAFT + '.tmp')
        stamp = dt.datetime.now().isoformat(timespec='microseconds')
        json.dump(dict(layout=lay, saved=stamp, note=note or ''), open(tmp, 'w', encoding='utf-8'), ensure_ascii=False)
        os.replace(tmp, os.path.join(f, DRAFT))
    return dict(session_id=sid, saved=True, stamp=stamp)

