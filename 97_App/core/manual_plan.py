"""D118 manual plan method (Beda 04-12): Beda places the units on the days himself. The app keeps a manual session per
demand + inputs in 97_App/data/manual/<id>/ (a what-if folder: input/, sched_params.json, backlog_in.csv) and calls the
engine's scheduler/manual_session.py: 'start' (rates pass + the four automatic methods, their layouts and numbers) and
'check' (a layout on the stored session: issues, the plan's numbers and the comparison with the four methods). The draft
layout is kept in the session folder (draft.json). The build itself is the normal /api/run/start with plan_method =
manual and the layout. These are also the in-app AI's tools: start / status / session / check / save."""
import datetime as dt, json, os, subprocess, tempfile, threading
from .common import DATA_DIR
from . import runner

ROOT = os.path.join(DATA_DIR, 'manual')
SESSION = 'manual_session.json'
DRAFT = 'draft.json'
_JOBS = {}                 # session id -> start process
_LOCK = threading.Lock()
CHECK_TIMEOUT = 120


def _folder(sid):
    sid = os.path.basename(str(sid or ''))
    f = os.path.join(ROOT, sid)
    if not sid or not os.path.isdir(f): raise FileNotFoundError(f'manual session {sid!r}')
    return sid, f


def _script(cfg):
    return os.path.join(cfg['scheduler_dir'], 'manual_session.py')


def running():
    return any(p.poll() is None for p in _JOBS.values())


def start(cfg, did, start_date, first=(), tracker_id=None, lead_days=4, sheet=None, per_day_units=None, scenario=None):
    """a new manual session for the demand + inputs of New plan -> {session_id}. One start runs at a time."""
    with _LOCK:
        if running(): raise RuntimeError('A manual session is being prepared; wait until it finishes')
        pv, first = runner._sim_check(cfg, did, start_date, list(first or []), sheet)
        sid = 'M' + dt.datetime.now().strftime('%Y%m%d-%H%M%S')
        folder = os.path.join(ROOT, sid)
        # plan_method of the folder's sched_params: a valid name for the shared writer; the session plans all four itself
        runner._sim_folder(cfg, did, pv, folder, start_date, first, 'balanced', tracker_id, scenario, lead_days, per_day_units, 'by_model')
        lf = open(os.path.join(folder, 'session.log'), 'w', encoding='utf-8')
        p = subprocess.Popen([cfg['python'], '-u', _script(cfg), 'start', folder], cwd=folder, env=runner.engine_env(),
                             stdout=lf, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        threading.Thread(target=lambda: (p.wait(), lf.close()), daemon=True).start()
        _JOBS[sid] = p
        return dict(session_id=sid)


def status(sid):
    """{session_id, running, ready, error}"""
    sid, f = _folder(sid)
    p = _JOBS.get(sid); run = p is not None and p.poll() is None
    ready = os.path.exists(os.path.join(f, SESSION))
    out = dict(session_id=sid, running=run, ready=ready)
    if not run and not ready:
        lg = os.path.join(f, 'session.log')
        out['error'] = open(lg, encoding='utf-8', errors='replace').read()[-1500:] if os.path.exists(lg) else 'not found'
    return out


def session(sid):
    """the editor's data: params, days, lines, each method's layout + numbers, the best method, the saved draft and the
    inputs it was made from (the stored units / rates stay on the server)"""
    sid, f = _folder(sid)
    p = os.path.join(f, SESSION)
    if not os.path.exists(p): raise RuntimeError('The manual session is not ready yet')
    J = json.load(open(p, encoding='utf-8'))
    for k in ('units', 'rates'): J.pop(k, None)
    for m in J['methods'].values(): m.pop('kpis', None)
    d = os.path.join(f, DRAFT)
    J['draft'] = json.load(open(d, encoding='utf-8')) if os.path.exists(d) else None
    J['inputs'] = {k: v for k, v in json.load(open(os.path.join(f, 'sched_params.json'), encoding='utf-8')).items()
                   if k in ('demand_id', 'tracker_id', 'start_date', 'lead_days', 'weekly_sheet', 'per_day_units', 'priority_first', 'scenario')}
    J['session_id'] = sid
    return J


def layout_value(layout):
    """a layout as the engine takes it: {ISO date: [{model, so, mo, CF, TC, TN, CB}]} (shape only; the engine checks
    the rules)"""
    if not isinstance(layout, dict) or not layout: raise ValueError('The manual layout is empty')
    out = {}
    for d, rows in layout.items():
        dt.date.fromisoformat(str(d))
        if not isinstance(rows, list): raise ValueError(f'Layout {d}: a list of rows')
        out[str(d)] = [dict(model=str(r.get('model', '')), so=str(r.get('so', '')), mo=str(r.get('mo', '')),
                            **{a: r.get(a) or 0 for a in runner.ASSY}) for r in rows if isinstance(r, dict)]
    return out


def check(cfg, sid, layout):
    """the engine's check of a layout on the session -> {ok, errors, warnings, issues, kpis, per_day, sched, summary,
    compare}"""
    sid, f = _folder(sid)
    if not os.path.exists(os.path.join(f, SESSION)): raise RuntimeError('The manual session is not ready yet')
    lay = layout_value(layout)
    with tempfile.TemporaryDirectory(dir=f) as t:
        li, lo = os.path.join(t, 'layout.json'), os.path.join(t, 'check.json')
        json.dump(lay, open(li, 'w', encoding='utf-8'))
        try:
            r = subprocess.run([cfg['python'], _script(cfg), 'check', f, li, lo], cwd=f, env=runner.engine_env(), capture_output=True,
                               text=True, timeout=CHECK_TIMEOUT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except subprocess.TimeoutExpired:
            raise RuntimeError('The check took too long')
        if r.returncode or not os.path.exists(lo):
            raise RuntimeError('The check failed: ' + ((r.stdout or '') + (r.stderr or '')).strip()[-600:])
        return json.load(open(lo, encoding='utf-8'))


def save(sid, layout, note=None):
    """the draft layout of the session (Beda leaves the page and comes back on another device)"""
    sid, f = _folder(sid)
    lay = layout_value(layout)
    tmp = os.path.join(f, DRAFT + '.tmp')
    json.dump(dict(layout=lay, saved=dt.datetime.now().isoformat(timespec='seconds'), note=note or ''), open(tmp, 'w', encoding='utf-8'), ensure_ascii=False)
    os.replace(tmp, os.path.join(f, DRAFT))
    return dict(session_id=sid, saved=True)


def list_sessions():
    return sorted(os.listdir(ROOT), reverse=True)[:30] if os.path.isdir(ROOT) else []
