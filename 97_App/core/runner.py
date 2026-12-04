"""New plan from a demand file. The app does NOT plan anything itself: it calls the existing demand-file runner
(90_Plans/TX_W49_Thu_2026-12-03: run_thu.py + make_demand.py + nonest.py, which run the ONE build of
99_Scripts/tx/plan_build unchanged) in a NEW plan folder, with the run parameters Beda picks in the app:
first plan day, sets per day or sheets per day, priority list (option B), nesting on/off.
Parameters are set by exact text replacements in the folder's own copy (each must match exactly once, else stop),
the same way nonest.py patches W48 constants. When the writer thread adds the D062 switches to run_all.py,
only this file changes."""
import datetime as dt, functools, json, math, os, re, shutil, subprocess, threading, time
from .common import DATA_DIR, append_row, update_row, read_csv, inside
from .library import model_ids

RUNS_CSV = os.path.join(DATA_DIR, 'app_runs.csv')
RUN_COLS = ['run_id', 'created_at', 'demand_file', 'mode', 'per_day', 'start_date', 'priority_first', 'nesting',
            'folder', 'status', 'exit_code', 'seconds', 'excel', 'release', 'error']
ASSY = ['CF', 'TC', 'TN', 'CB']
_STATE = dict(run_id=None, proc=None, log=None, started=None, folder=None)
_LOCK = threading.Lock()


# ---------------- shared helpers ----------------
def plan_file(cfg, rel):
    """the absolute path of a plan Excel under 90_Plans (the one path gate of the plan calls), else FileNotFoundError"""
    xl = os.path.join(cfg['library_root'], rel)
    if not inside(os.path.join(cfg['library_root'], '90_Plans'), xl) or not os.path.isfile(xl):
        raise FileNotFoundError(rel)
    return xl


ENGINE_SWITCHES = ('NEST_MODE', 'NEST_EDGE', 'REPEAT_EXTRA_MAX', 'SHEETS_PER_DAY')   # only a nesting method / build sets these


EXCEL_PIDS = os.path.join(DATA_DIR, 'excel_pids.txt')     # office.py: the Excel processes the engine started (PC 03-12)


_DAY_RUNS = 0          # one-day sheet exports running now (make_day.py, Excel) - busy() counts them


@functools.lru_cache(maxsize=None)
def _engine_module(engine_dir, name):
    """an engine module of plan_build/plan (nest_modes, office), loaded once from the engine itself, never a second copy"""
    import importlib.util, sys
    pdir = os.path.join(engine_dir, 'plan_build', 'plan')
    if pdir not in sys.path: sys.path.insert(0, pdir)
    spec = importlib.util.spec_from_file_location('_engine_' + name, os.path.join(pdir, name + '.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def reap_excel(cfg):
    """end the hidden EXCEL.EXE a killed build left behind (office.reap: only recorded ones whose build is gone).
    Windows only; call only when nothing runs."""
    if os.name != 'nt' or not os.path.exists(EXCEL_PIDS) or busy()['busy']: return 0
    return _engine_module(cfg['engine_dir'], 'office').reap(EXCEL_PIDS)


def end_excel_helper(cfg):
    """close the normal Excel window the engine opened so Excel starts on Microsoft 365 (office.py helper), once no build
    and no one-day sheet runs: only they use Excel, and each calls this when it ends; so do the app's start and exit.
    Never raises."""
    try:
        now = busy()
        if os.name != 'nt' or now['run'] or now['day_sheet']: return 0
        return _engine_module(cfg['engine_dir'], 'office').end_helpers(EXCEL_PIDS)
    except Exception as e:
        print('Could not close the helper Excel:', e); return 0


def warm_excel(cfg):
    """the app's start, in its own thread: close a helper a killed app left, then start Excel once and close it again
    (office.warm: the first Excel start after a long idle ends by itself, laptop 03-12 - better here than in the first
    build). A build that starts meanwhile keeps the window until it ends (end_excel_helper). Never raises."""
    end_excel_helper(cfg)
    try:
        if os.name == 'nt': _engine_module(cfg['engine_dir'], 'office').warm(EXCEL_PIDS)
    except Exception as e:
        print('Could not warm Excel up:', e)
    return end_excel_helper(cfg)


def engine_env(**extra):
    """the env of every engine process: UTF-8, PYTHONHASHSEED=0 (same inputs = same plan: ties between MOs of equal length
    were broken by the string hash), and none of the app's own nesting switches leaking in"""
    env = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8', PYTHONHASHSEED='0', OFFICE_PIDFILE=EXCEL_PIDS, **extra)
    for k in ENGINE_SWITCHES: env.pop(k, None)
    return env


# ---------------- demand file ----------------
def inbox():
    d = os.path.join(DATA_DIR, 'demand_inbox'); os.makedirs(d, exist_ok=True)
    return d


def save_upload(name, data):
    name = re.sub(r'[^\w.\- ()]', '_', os.path.basename(name or 'demand.xlsx'))[:100]
    if not name.lower().endswith(('.xlsx', '.xlsm')):
        raise ValueError('The demand file must be Excel (.xlsx)')
    same = _same_upload(inbox(), name, data)
    if same:                    # the same file again: no second copy (Beda 03-12)
        return same
    p = os.path.join(inbox(), dt.datetime.now().strftime('%Y-%m-%d_%H%M%S') + '__' + name)
    with open(p, 'wb') as f:
        f.write(data)
    return os.path.basename(p)


def _same_upload(d, name, data):
    import hashlib
    h = hashlib.sha1(data).hexdigest()
    from .trash import sha1
    for n in sorted(os.listdir(d), reverse=True):
        p = os.path.join(d, n)
        if n.split('__', 1)[-1] == name and os.path.getsize(p) == len(data) and sha1(p) == h:
            return n
    return None


def _dedupe(d, names):
    """newest first; identical copies (same bytes) shown once, with how many there are"""
    from .trash import sha1
    seen, out = {}, []
    for n in names:
        h = sha1(os.path.join(d, n))
        if h in seen:
            seen[h]['copies'] += 1
            continue
        seen[h] = dict(id=n, copies=1); out.append(seen[h])
    return out


def tracker_inbox(cfg):
    """Plan Tracker files (due dates). Seeded once with the W48 tracker the library already has."""
    d = os.path.join(DATA_DIR, 'tracker_inbox'); os.makedirs(d, exist_ok=True)
    seed = cfg.get('tracker_seed')
    if seed and os.path.exists(seed) and not any(n.lower().endswith('.xlsx') for n in os.listdir(d)):
        shutil.copy(seed, os.path.join(d, '2026-12-01_000000__Plan_Tracker_W48.xlsx'))
    return d


def save_tracker(cfg, name, data):
    name = re.sub(r'[^\w.\- ()]', '_', os.path.basename(name or 'tracker.xlsx'))[:100]
    if not name.lower().endswith(('.xlsx', '.xlsm')):
        raise ValueError('Plan Tracker must be an Excel file (.xlsx)')
    same = _same_upload(tracker_inbox(cfg), name, data)
    if same:
        return same
    p = os.path.join(tracker_inbox(cfg), dt.datetime.now().strftime('%Y-%m-%d_%H%M%S') + '__' + name)
    with open(p, 'wb') as f:
        f.write(data)
    return os.path.basename(p)


def list_trackers(cfg):
    d = tracker_inbox(cfg)
    names = [n for n in sorted(os.listdir(d), reverse=True) if n.lower().endswith(('.xlsx', '.xlsm'))]
    return [dict(id=x['id'], name=x['id'].split('__', 1)[-1], received=x['id'].split('__', 1)[0], copies=x['copies']) for x in _dedupe(d, names)]


def _tracker_path(cfg, tid):
    p = os.path.join(tracker_inbox(cfg), os.path.basename(tid))
    if not os.path.exists(p):
        raise FileNotFoundError(tid)
    return p


def day_units(v):
    """per_day_units for the scheduler (engine contract 03-12): {"default": n, "CF": n, ...}; a missing assembly uses
    default; None = the engine's own (30 complete units of each assembly, Beda 03-12)."""
    if not v:
        return None
    out = {}
    for k, x in dict(v).items():
        if k not in ('default',) + tuple(ASSY):
            raise ValueError(f'unknown assembly in the day limit: {k}')
        x = float(x)
        if not (0 <= x <= 1000 and x.is_integer()):
            raise ValueError(f'Day limit {k}: a whole number 0-1000')
        out[k] = int(x)
    return out


def lead_value(v):
    """cutting lead in whole working days 0-30 (audit 03-12: 3.9 was silently cut to 3)"""
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError('Cutting lead time must be a whole number of days 0-30')
    if not (0 <= x <= 30 and x.is_integer()):
        raise ValueError(f'Cutting lead time must be a whole number of days 0-30 (got {v})')
    return int(x)


# D079 plan methods / D080 nesting methods (Beda 03-12): one fixed choice each, explicit engine logic (scheduler.py
# PLAN_METHODS, nest_modes.NEST_METHODS); these lists are the app's copy of the names, checked against the engine at start.
AUTO_PLAN_METHODS = ('as_file', 'by_model', 'complete_sets', 'least_scrap')
PLAN_METHODS = AUTO_PLAN_METHODS + ('manual',)      # D124: manual = Beda's own layout (manual_days), checked by the engine
NEST_METHODS = ('operator', 'repeat_fill', 'hybrid', 'auto')
DEFAULT_PLAN_METHOD, DEFAULT_NEST_METHOD = 'by_model', 'repeat_fill'


def plan_method_value(v):
    v = v or DEFAULT_PLAN_METHOD
    if v not in PLAN_METHODS: raise ValueError(f'Unknown plan method {v!r} (one of {", ".join(PLAN_METHODS)})')
    return v


def nest_method_value(v):
    v = v or DEFAULT_NEST_METHOD
    if v not in NEST_METHODS: raise ValueError(f'Unknown nesting method {v!r} (one of {", ".join(NEST_METHODS)})')
    return v


BUILD_DAY_MODES = ('week', 'all', 'first', 'dates')
NEST_CACHE_DIR = os.path.join(DATA_DIR, 'nest_cache')      # D082 shared content-hash nest cache: a later range reuses finished blocks


def build_days_value(v):
    """D082 the days a build makes: None / {'mode': 'week'} = the plan week (default) | {'mode': 'all'} = the whole
    quantity (overflow days too) | {'mode': 'first', 'n': N} | {'mode': 'dates', 'dates': [ISO dates]}. D118: the days
    made are days OF the week plan (pull-ahead and cut-ahead pieces as in the week); 'plan': 'all' on chosen dates = of the
    plan of the whole quantity (a nesting range of a preview that made it)."""
    v = dict(v or {'mode': 'week'})
    m = v.get('mode') or 'week'
    if m not in BUILD_DAY_MODES: raise ValueError(f'Unknown build days {m!r} (one of {", ".join(BUILD_DAY_MODES)})')
    if m == 'first':
        n = int(v.get('n') or 0)
        if not 1 <= n <= 31: raise ValueError('Number of days must be 1 to 31')
        return dict(mode=m, n=n)
    if m == 'dates':
        ds = sorted({dt.date.fromisoformat(str(x)).isoformat() for x in v.get('dates') or []})
        if not ds or len(ds) > 31: raise ValueError('Pick 1 to 31 days')
        return dict(mode=m, dates=ds, **({'plan': 'all'} if v.get('plan') == 'all' else {}))
    return dict(mode=m)


def build_days_tag(v):
    """plan name suffix of the build days ('' = the week)"""
    if not v or v['mode'] == 'week': return ''
    if v['mode'] == 'all': return '_all'
    if v['mode'] == 'first': return f"_d{v['n']}"
    return f"_{len(v['dates'])}d{v['dates'][0][5:].replace('-', '')}"


def _schedule_report(folder):
    f = os.path.join(folder, 'schedule_report.json')
    return json.load(open(f, encoding='utf-8')) if os.path.exists(f) else None


def built_days(folder):
    """[(day label, ISO date)] of the days a plan folder's build made (schedule_report.json workshop_days)"""
    r = _schedule_report(folder)
    if not r: return []
    w = set(r.get('workshop_days') or [x['day'] for x in r['per_day']])
    return [(x['day'], str(x['date'])) for x in r['per_day'] if x['day'] in w]


def nest_method_env(cfg, method):
    """D080: the build's env switches of a nesting method, from the engine (nest_modes.method_env), never a second copy."""
    m = _engine_module(cfg['engine_dir'], 'nest_modes')
    if tuple(m.NEST_METHODS) != NEST_METHODS: raise RuntimeError('nesting methods of the app and the engine differ')
    return m.method_env(method)


def sched_params(cfg, start_date, first, weights, tracker_file, scenario, lead_days=4, weekly_plan_file=None, per_day_units=None,
                 plan_method=None, build_days=None, manual_days=None):
    """sched_params.json for the scheduler (99_Scripts/tx/scheduler). weights: preset name or [delivery, sets, sheets].
    plan_method (D079): as_file | by_model | complete_sets | least_scrap (the method sets the objective preset) | manual
    (D124: manual_days = Beda's layout {ISO date: [{model, so, mo, CF, TC, TN, CB}]}, checked by the engine)."""
    if isinstance(weights, str):
        if weights not in ('balanced', 'delivery', 'sets', 'sheets'):
            raise ValueError('unknown objective preset')
    else:
        weights = [float(x) for x in weights]
        if len(weights) != 3 or min(weights) < 0 or sum(weights) <= 0:
            raise ValueError('weights must be 3 numbers >= 0')
    lead_days = lead_value(lead_days)
    plan_method = plan_method_value(plan_method)
    if plan_method == 'manual':
        from .manual_plan import layout_value
        manual_days = layout_value(manual_days)
    return dict(demand_file='input/pLAN 1.xlsx', tracker_file=tracker_file, start_date=start_date, weights=weights, lead_days=lead_days,
                priority_first=first, so_fix=cfg.get('so_fix') or {}, scenario=scenario or {},
                weekly_plan_file=weekly_plan_file,       # D068: weekly plan = demand + due dates (tracker not needed)
                plan_method=plan_method,
                build_days=build_days_value(build_days),        # D082
                **({'manual_days': manual_days} if plan_method == 'manual' else {}),
                **({'per_day_units': day_units(per_day_units)} if day_units(per_day_units) else {}))


def list_demand(cfg):
    names = [n for n in sorted(os.listdir(inbox()), reverse=True) if n.lower().endswith(('.xlsx', '.xlsm'))]
    return [dict(id=x['id'], name=x['id'].split('__', 1)[-1], received=x['id'].split('__', 1)[0],
                 size=os.path.getsize(os.path.join(inbox(), x['id'])), copies=x['copies']) for x in _dedupe(inbox(), names)]


def demand_from_main_app(cfg):
    """D087: the week's plan (demand + oven loading days + balances) from Production Control, written as the WEEK-nn
    workbook the engine reads (one demand reader; the file stays the plan's input in its snapshot). The same plan again
    = the same file (no second copy). -> {id, name, rows}"""
    from . import main_app
    if not main_app.configured():
        raise ValueError('Production Control is not connected (PLANNING_SHARED_KEY is not set); upload the weekly plan file')
    wp = main_app.weekly_plan()
    if not isinstance(wp, dict) or not wp.get('week'):
        raise RuntimeError('Production Control has no weekly plan to send yet')
    sha = main_app.canonical_sha(wp)
    name = f"Production_Control_WEEK-{int(wp['week']):02d}_{sha}.xlsx"
    for n in sorted(os.listdir(inbox()), reverse=True):
        if n.split('__', 1)[-1] == name:
            return dict(id=n, name=name, new=False)
    tmp = os.path.join(inbox(), '.' + name + '.tmp')
    rows = main_app.weekly_workbook(wp, tmp)
    did = dt.datetime.now().strftime('%Y-%m-%d_%H%M%S') + '__' + name
    os.replace(tmp, os.path.join(inbox(), did))
    return dict(id=did, name=name, new=True, rows=rows)


def _demand_path(did):
    p = os.path.join(inbox(), os.path.basename(did))
    if not os.path.exists(p):
        raise FileNotFoundError(did)
    return p


def _wp_module(cfg):
    import sys
    if cfg['scheduler_dir'] not in sys.path:
        sys.path.insert(0, cfg['scheduler_dir'])
    import weekly_plan
    return weekly_plan


def preview_weekly(cfg, did, lead_days=4, sheet=None):
    """Beda's weekly plan workbook (WEEK-nn sheet, D068): one row per model + SO with the units this plan will cut
    (day quantities + carried balances); rows with no day, models not in the library -> warnings (left out)."""
    W = _wp_module(cfg)
    lib = model_ids(cfg)
    wp = W.read_weekly_plan(_demand_path(did), set(lib), lead_value(lead_days), sheet or None)
    rows = []
    for r in W.as_demand_rows(wp):
        row = dict(model=r['Bom'], so=r['SO'], **{a: r[a] for a in ASSY})
        row['sets'] = max([row[a] or 0 for a in ASSY]); row['in_library'] = True
        row['status'] = lib.get(row['model'], {}).get('status', '')
        rows.append(row)
    warns = list(wp['warnings'])
    if wp['not_in_library']:
        warns.append(f"{len(wp['not_in_library'])} rows left out, model not in the library: " +
                     ', '.join(sorted({x['model'] for x in wp['not_in_library']})))
    if wp['undated']:
        warns.append(f"{len(wp['undated'])} rows left out, no oven day and no balance remark: " +
                     ', '.join(f"{x['model']} ({x['mo']})" for x in wp['undated']))
    bal = [o for o in wp['orders'] if o['kind'] != 'day']
    warns.append(f"Weekly plan {wp['sheet']}: oven loading {wp['oven_days'][0]} to {wp['oven_days'][-1]}; "
                 f"{len(wp['orders']) - len(bal)} day orders + {len(bal)} balances from earlier weeks (cut first); "
                 f"cutting due = oven day - {int(lead_days)} days")
    partial = [r['model'] for r in rows if r['status'] and not r['status'].startswith('COMPLETE')]
    if partial:
        warns.append(f'{len(set(partial))} models are PARTIAL in the library (some part sizes estimated; listed in the plan flags)')
    return dict(ok=bool(rows), errors=[] if rows else ['No plannable rows in the weekly plan'], warnings=warns, rows=rows,
                total_sets=sum(r['sets'] for r in rows), totals={a: sum(r[a] or 0 for r in rows) for a in ASSY},
                default_first=[], kind='weekly_plan', weekly=dict(sheet=wp['sheet'], sheets=wp['sheets'], week=wp['week'], oven_days=wp['oven_days'],
                orders=len(wp['orders']), balances=len(bal), undated=wp['undated'], not_in_library=wp['not_in_library']))


def is_weekly(cfg, did):
    return _wp_module(cfg).is_weekly_plan(_demand_path(did))


def preview(cfg, did, sheet=None):
    """Profile the demand file before it is used (columns, empty/odd values, models not in the library)."""
    import pandas as pd
    p = _demand_path(did)
    if is_weekly(cfg, did):
        return preview_weekly(cfg, did, sheet=sheet)
    D = pd.read_excel(p)
    D.columns = [str(c).strip() for c in D.columns]
    miss = [c for c in ['Bom', 'SO'] + ASSY if c not in D.columns]
    if miss:
        return dict(ok=False, errors=['Missing columns: ' + ', '.join(miss) + ' (needed: Bom, SO, CF, TC, TN, CB)'],
                    columns=list(D.columns))
    D = D[D.Bom.notna()].copy()
    D['Bom'] = D.Bom.astype(str).str.strip(); D['SO'] = D.SO.astype(str).str.strip()
    lib = model_ids(cfg)
    errors, warns, rows = [], [], []
    for i, r in D.iterrows():
        row = dict(model=r.Bom, so=r.SO)
        for a in ASSY:
            v = r[a]
            if v != v or v is None:
                row[a] = None
            elif not isinstance(v, (int, float)) or v < 0 or float(v) != int(v):
                errors.append(f'Row {i + 2}: {r.Bom} {a} = {v!r} (must be a whole number >= 0 or blank)'); row[a] = None
            else:
                row[a] = int(v)
        row['sets'] = max([row[a] or 0 for a in ASSY])
        row['in_library'] = r.Bom in lib
        row['status'] = lib.get(r.Bom, {}).get('status', '')
        if not row['in_library']:
            errors.append(f'{r.Bom} is not in the library (tx_models.csv)')
        rows.append(row)
    dup = D.Bom[D.Bom.duplicated()].unique().tolist()
    if dup:
        errors.append('Model on more than one row (the script counts a model once): ' + ', '.join(dup))
    empty = [r['model'] for r in rows if r['sets'] == 0]
    if empty:
        warns.append('Models with every cell blank (finished), left out of the plan: ' + ', '.join(empty))
    partial = [r['model'] for r in rows if r['in_library'] and r['status'] and not r['status'].startswith('COMPLETE')]
    if partial:
        warns.append(f'{len(partial)} models are PARTIAL in the library (some part sizes estimated; listed in the plan flags)')
    total = sum(r['sets'] for r in rows)
    return dict(ok=not errors, errors=errors, warnings=warns, rows=rows, total_sets=total,
                totals={a: sum(r[a] or 0 for r in rows) for a in ASSY},
                default_first=[m for m in cfg.get('default_priority_first', []) if m in {r['model'] for r in rows}])


def work_days(start, n):
    out, d = [], start
    while len(out) < n:
        if d.weekday() != 4:            # Friday off (same rule as make_demand.py)
            out.append(d)
        d += dt.timedelta(days=1)
    return out


def _write_demand(did, pv, dest):
    """the demand file as the runner reads it; a row with every cell blank = already finished (dropped: the runner
    cannot take a model with no open unit). A weekly plan -> its plannable units per model + SO (the scheduler reads the
    weekly plan itself for the due dates and MOs; this file is the run's record)."""
    if pv.get('kind') == 'weekly_plan':
        import pandas as pd
        pd.DataFrame([dict(Bom=r['model'], SO=r['so'], **{a: r[a] for a in ASSY}) for r in pv['rows']]).to_excel(dest, index=False)
        return
    empty = [r['model'] for r in pv['rows'] if r['sets'] == 0]
    if empty:
        import pandas as pd
        D = pd.read_excel(_demand_path(did)); D.columns = [str(c).strip() for c in D.columns]
        D = D[D.Bom.notna() & ~D.Bom.astype(str).str.strip().isin(empty)]
        D.to_excel(dest, index=False)
    else:
        shutil.copy(_demand_path(did), dest)


# ---------------- what-if simulation (no Excel) ----------------
_SIM = dict(proc=None, id=None, folder=None, started=None)


def _sim_folder(cfg, did, pv, folder, start_date, first, weights, tracker_id, scenario, lead_days, per_day_units=None,
                plan_method=None, nest_method=None, nest_preview=None):
    """one simulate.py work folder: input/pLAN 1.xlsx (+ weekly plan, tracker) and sched_params.json"""
    os.makedirs(os.path.join(folder, 'input'))
    _write_demand(did, pv, os.path.join(folder, 'input', 'pLAN 1.xlsx'))
    wpf = None
    if pv.get('kind') == 'weekly_plan':
        wpf = 'input/weekly_plan.xlsx'; shutil.copy(_demand_path(did), os.path.join(folder, wpf))
    tf = None
    if tracker_id:
        shutil.copy(_tracker_path(cfg, tracker_id), os.path.join(folder, 'input', 'tracker.xlsx')); tf = 'input/tracker.xlsx'
    P = sched_params(cfg, start_date, first, weights, tf, scenario, lead_days, wpf, per_day_units, plan_method)
    if wpf: P['weekly_sheet'] = pv['weekly']['sheet']
    P.update(demand_id=did, tracker_id=tracker_id, nest_method=nest_method_value(nest_method))
    if nest_preview: P['nest_preview'] = nest_preview          # D081 rough nesting preview: 'all' (compare) or the method
    _write_backlog(folder)                     # audit 03-12: the what-if takes the same open backlog as a build
    json.dump(P, open(os.path.join(folder, 'sched_params.json'), 'w', encoding='utf-8', newline='\n'), indent=1, ensure_ascii=False)
    return P


def _write_backlog(folder, snapshot_from=None):
    """backlog_in.csv + backlog_pieces_in.csv of a build / what-if folder. snapshot_from = an earlier folder of the same
    plan (Generate nesting): its files are copied, so the nested plan is scheduled from the same backlog as its preview
    (audit 03-12). Refused while an accepted plan waits for its actual cuts (backlog.PendingActuals)."""
    if snapshot_from:
        for f in ('backlog_in.csv', 'backlog_pieces_in.csv'):
            if os.path.exists(os.path.join(snapshot_from, f)):
                shutil.copy(os.path.join(snapshot_from, f), os.path.join(folder, f))
        return
    from . import backlog, db
    c = db.connect()
    try:
        db.migrate(c)
        backlog.write_input(c, folder)
    finally:
        c.close()


def pending_actuals():
    from . import backlog, db
    c = db.connect()
    try:
        db.migrate(c)
        return backlog.pending_actuals(c)
    finally:
        c.close()


def plan_excels(cfg, run_id):
    """every plan Excel of an app run's folder (relative to library_root): the one on the machines may be any of them"""
    import glob
    xl = excel_of_run(cfg, run_id)
    if not xl:
        return []
    folder = os.path.dirname(os.path.join(cfg['library_root'], xl))
    xs = [x for x in glob.glob(os.path.join(folder, 'Cutting_Plan*.xlsx')) if not os.path.basename(x).startswith('~$')]
    rel = [os.path.relpath(x, cfg['library_root']) for x in xs]
    return [xl] + sorted(r for r in rel if r != xl)


def pull_actuals(cfg, only=None):
    """spec #124 decision 18: with Production Control connected, the actual cuts of every accepted plan with open rows
    are read live from its machine records (no Send) and saved (set_actuals). A plan not on the machines there keeps
    its rows as they are (still waiting, the build says so). None when not connected; RuntimeError when Production
    Control does not answer. -> [{plan_id, on_machines, updated}]"""
    from . import backlog, db, main_app
    if not main_app.configured():
        return None
    c = db.connect()
    try:
        db.migrate(c)
        ids = [r[0] for r in c.execute("SELECT DISTINCT plan_id FROM open_demand WHERE status='open'" +
                                       (' AND plan_id=?' if only else '') + ' ORDER BY plan_id', (only,) if only else ())]
        out = []
        for pid in ids:
            got = None
            for rel in plan_excels(cfg, pid):
                a = main_app.plan_units(rel)
                if a and a.get('onMachines'):
                    got = a
                    break
            if got is None:
                out.append(dict(plan_id=pid, on_machines=False, updated=0))
                continue
            cuts = backlog.live_cuts(backlog.live_rows(c, pid), got.get('units'))
            r = backlog.set_actuals(c, pid, cuts, by='Production Control (machine records)')
            out.append(dict(plan_id=pid, on_machines=True, updated=r['updated']))
        return out
    finally:
        c.close()


def _sim_proc(cfg, folder, script='simulate.py', args=(), log='sim.log'):
    """an engine script of the scheduler folder run in `folder` in the background, its output in `log`"""
    lf = open(os.path.join(folder, log), 'w', encoding='utf-8')
    proc = subprocess.Popen([cfg['python'], '-u', os.path.join(cfg['scheduler_dir'], script), *args, folder], cwd=folder,
                            env=engine_env(), stdout=lf, stderr=subprocess.STDOUT,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    threading.Thread(target=lambda: (proc.wait(), lf.close()), daemon=True).start()
    return proc


def _sim_check(cfg, did, start_date, first, sheet):
    pv = preview(cfg, did, sheet)
    if not pv['ok']:
        raise ValueError('The demand file has errors: ' + ' | '.join(pv['errors']))
    if dt.date.fromisoformat(start_date).weekday() == 4:
        raise ValueError('The first day is a Friday (day off). Pick another day')
    models = {r['model'] for r in pv['rows'] if r['sets'] > 0}
    return pv, [m for m in first if m in models]


def simulate(cfg, did, start_date, first, weights='balanced', tracker_id=None, scenario=None, lead_days=4, sheet=None, per_day_units=None,
             plan_method=None, nest_method=None):
    """99_Scripts/tx/scheduler/simulate.py in 97_App/data/sims/<id>: base plan vs the what-if (urgent order, lower
    capacity / machine down, material shortage). Writes simulation.json; nothing in the library or 90_Plans."""
    with _LOCK:
        p = _SIM['proc']
        if _alive(p):
            raise RuntimeError('a simulation is already running')
        pv, first = _sim_check(cfg, did, start_date, first, sheet)
        sid = 'S' + dt.datetime.now().strftime('%Y%m%d-%H%M%S')
        folder = os.path.join(DATA_DIR, 'sims', sid)
        if plan_method == 'manual': plan_method = None    # D124: a what-if changes the demand, so it plans automatically
        _sim_folder(cfg, did, pv, folder, start_date, first, weights, tracker_id, scenario, lead_days, per_day_units, plan_method, nest_method)
        proc = _sim_proc(cfg, folder)
        _SIM.update(proc=proc, id=sid, folder=folder, started=dt.datetime.now().isoformat(timespec='seconds'))
        return dict(sim_id=sid)


# ---------------- compare plan methods x nesting methods (Beda 03-12, D079 / D080 / D081) ----------------
OBJECTIVES = AUTO_PLAN_METHODS   # one compare folder per plan method; each also previews the four nesting methods
_CMP = dict(id=None, procs={})


def compare_objectives(cfg, did, start_date, first, tracker_id=None, lead_days=4, sheet=None, per_day_units=None, nest_method=None):
    """The same demand planned once per plan method, the four in parallel (scheduler + fast rough nesting preview of the
    four nesting methods, no Excel): 97_App/data/compares/<id>/<plan method>/simulation.json -> 16 combinations.
    Nothing in the library or 90_Plans."""
    with _LOCK:
        if any(p.poll() is None for p in _CMP['procs'].values()):
            raise RuntimeError('a comparison is already running')
        pv, first = _sim_check(cfg, did, start_date, first, sheet)
        cid = 'C' + dt.datetime.now().strftime('%Y%m%d-%H%M%S')
        root = os.path.join(DATA_DIR, 'compares', cid)
        procs = {}
        for w in OBJECTIVES:
            _sim_folder(cfg, did, pv, os.path.join(root, w), start_date, first, 'balanced', tracker_id, None, lead_days, per_day_units,
                        w, nest_method, 'all')
        for w in OBJECTIVES:
            procs[w] = _sim_proc(cfg, os.path.join(root, w))
        _CMP.update(id=cid, procs=procs)
        return dict(compare_id=cid)


def compare_status(cid=None):
    cid = os.path.basename(cid or _CMP['id'] or '')
    if not cid:
        return dict(compare_id=None, running=False, rows=[])
    root = os.path.join(DATA_DIR, 'compares', cid)
    if not os.path.isdir(root):
        raise FileNotFoundError(cid)
    rows, params = [], None
    for w in OBJECTIVES:
        f = os.path.join(root, w)
        p = _CMP['procs'].get(w) if _CMP['id'] == cid else None
        running = _alive(p)
        r = dict(objective=w, plan_method=w, running=running)
        js = os.path.join(f, 'simulation.json')
        if not running and os.path.exists(js):
            J = json.load(open(js, encoding='utf-8')); base = J['base']
            k = dict(base.get('kpis') or {})
            pdays = base.get('per_day') or []
            k['complete_sets_total'] = sum(int(x.get('complete_sets') or 0) for x in pdays)
            k['complete_sets_per_day'] = round(k['complete_sets_total'] / max(len(pdays), 1), 1)
            r.update(kpis=k, per_day=pdays, score=base.get('score'), seed=base.get('seed'), nest=J.get('nest_compare'),
                     seconds=J.get('seconds'), nest_seconds=J.get('nest_preview_seconds'))
        elif not running:
            lg = os.path.join(f, 'sim.log')
            r['error'] = open(lg, encoding='utf-8', errors='replace').read()[-800:] if os.path.exists(lg) else 'not found'
        if params is None and os.path.exists(os.path.join(f, 'sched_params.json')):
            params = json.load(open(os.path.join(f, 'sched_params.json'), encoding='utf-8'))
        rows.append(r)
    return dict(compare_id=cid, running=any(r['running'] for r in rows), rows=rows, params=params)


def list_compares():
    d = os.path.join(DATA_DIR, 'compares')
    return sorted(os.listdir(d), reverse=True)[:30] if os.path.isdir(d) else []


def sim_status(sid=None):
    sid = os.path.basename(sid or _SIM['id'] or '')
    if not sid:
        return dict(running=False, sim_id=None)
    folder = os.path.join(DATA_DIR, 'sims', sid)
    running = _SIM['id'] == sid and _SIM['proc'] is not None and _SIM['proc'].poll() is None
    out = dict(sim_id=sid, running=running)
    js = os.path.join(folder, 'simulation.json')
    if not running and os.path.exists(js):
        out['result'] = json.load(open(js, encoding='utf-8'))
        out['params'] = json.load(open(os.path.join(folder, 'sched_params.json'), encoding='utf-8'))
    elif not running:
        lg = os.path.join(folder, 'sim.log')
        out['error'] = open(lg, encoding='utf-8', errors='replace').read()[-1500:] if os.path.exists(lg) else 'not found'
    return out


def list_sims():
    d = os.path.join(DATA_DIR, 'sims')
    return sorted(os.listdir(d), reverse=True)[:30] if os.path.isdir(d) else []


# ---------------- run ----------------
def _sub_once(src, old, new, label):
    n = src.count(old) if isinstance(old, str) else len(old.findall(src))
    if n != 1:
        raise RuntimeError(f'The runner script changed: "{label}" not found exactly once ({n}). The app needs an update.')
    return src.replace(old, new) if isinstance(old, str) else old.sub(lambda m: new, src)


def _alive(p):
    return p is not None and p.poll() is None


def busy():
    """what runs now (the stop / update scripts check this before they end the app): build, simulation, compare, redraw,
    one-day sheet"""
    out = dict(run=_alive(_STATE['proc']), sim=_alive(_SIM['proc']), compare=any(_alive(p) for p in list(_CMP['procs'].values())),
               redraw=_REDRAW.locked(), day_sheet=_DAY_RUNS > 0, manual=_manual_running())
    out['busy'] = any(out.values())
    return out


def _manual_running():
    from . import manual_plan
    return manual_plan.running()


def status():
    p = _STATE['proc']
    running = _alive(p)
    log = ''
    if _STATE['log'] and os.path.exists(_STATE['log']):
        log = open(_STATE['log'], encoding='utf-8', errors='replace').read()[-15000:]
    return dict(running=running, run_id=_STATE['run_id'], started=_STATE['started'], log=log, runs=[r for r in reversed(read_csv(RUNS_CSV)[1]) if r.get('status') != 'deleted'][:30])


def start(cfg, did, mode, per_day, start_date, first, nesting, weights='balanced', tracker_id=None, scenario=None,
          nest_vals=None, db_conn=None, lead_days=4, sheet=None, per_day_units=None, snapshot_from=None,
          plan_method=None, nest_method=None, build_days=None, manual_days=None):
    """mode 'auto' (default in the app) = the scheduler decides the days (delivery dates / complete sets / sheet use,
    Beda 02-12 11:35); 'sets' / 'sheets' = the fixed per-day split of the demand-file runner. snapshot_from = the
    preview folder whose backlog files and pinned scheduler this build reuses (Generate nesting)."""
    with _LOCK:
        p = _STATE['proc']
        if _alive(p):
            raise RuntimeError('A plan is being built now; wait until it finishes')
        try: reap_excel(cfg)
        except Exception as e: print('Excel cleanup failed (the build goes on):', e)
        if not snapshot_from:
            try:     # spec #124: the backlog is what the machines did, read now (a stale one would cut parts twice)
                live = pull_actuals(cfg)
            except RuntimeError as e:
                raise ValueError(f'{e}. The actual cuts come from the machines there: the plan waits for it')
            wait = pending_actuals()
            if wait and live is not None:
                raise ValueError('Bring the accepted plan ' + ', '.join(w['plan_id'] for w in wait) + ' onto the machines in '
                                 'Production Control first (Machine plan -> From Planning): its actual cuts come from there '
                                 'and its open units are the backlog of this plan')
            if wait:
                raise ValueError('Enter the actual cuts of the accepted plan ' + ', '.join(w['plan_id'] for w in wait) +
                                 ' first (Plans -> that plan -> Actual cuts): its open units are the backlog of this plan')
        pv = preview(cfg, did, sheet)
        if not pv['ok']:
            raise ValueError('The demand file has errors: ' + ' | '.join(pv['errors']))
        sd = dt.date.fromisoformat(start_date)
        if sd.weekday() == 4:
            raise ValueError('The first plan day is a Friday (day off). Pick another day')
        per_day = int(per_day or 0) if mode != 'auto' else 0
        plan_method = plan_method_value(plan_method) if mode == 'auto' else None
        nest_method = nest_method_value(nest_method)
        nenv = nest_method_env(cfg, nest_method)
        build_days = build_days_value(build_days) if mode == 'auto' else None
        if plan_method == 'manual':      # D124: refused before the plan folder is made
            from .manual_plan import layout_value
            manual_days = layout_value(manual_days)
        if snapshot_from and build_days and build_days != build_days_value(None):
            # D082: a nesting range = days the preview built (never a day the preview does not have)
            have = {d for _, d in built_days(snapshot_from)}
            if build_days['mode'] != 'dates' or not set(build_days['dates']) <= have:
                raise ValueError('Nesting days must be days of the plan: ' + ', '.join(sorted(have)))
        if mode not in ('auto', 'sets', 'sheets') or (mode != 'auto' and (per_day <= 0 or per_day > 1000)):
            raise ValueError('Invalid mode or per-day number')
        models = {r['model'] for r in pv['rows'] if r['sets'] > 0}
        first = [m for m in first if m in models]
        if nesting and nest_vals:      # Beda 02-12 13:16: nesting choices of this plan -> nest_settings.json, read by the build
            from . import nest_settings
            nest_settings.save(cfg, nest_vals, busy=False, conn=db_conn)
        src_dir = cfg['runner_dir']
        for f in cfg['runner_files']:
            if not os.path.exists(os.path.join(src_dir, f)):
                raise FileNotFoundError(f'Runner script not found: {f}')
        orig = os.path.basename(did).split('__', 1)[-1]
        stem = re.sub(r'[^\w-]', '', os.path.splitext(orig)[0].replace(' ', ''))[:20] or 'demand'
        now = dt.datetime.now()
        run_id = 'R' + now.strftime('%Y%m%d-%H%M%S')
        folder = os.path.join(cfg['library_root'], '90_Plans', f"TX_APP_{now:%Y-%m-%d_%H%M%S}_{stem}")
        os.makedirs(os.path.join(folder, 'input'))
        shutil.copy(_demand_path(did), os.path.join(folder, 'input', orig))           # as received
        _write_demand(did, pv, os.path.join(folder, 'input', 'pLAN 1.xlsx'))           # the runner reads input/pLAN 1.xlsx
        for f in cfg['runner_files']:
            shutil.copy(os.path.join(src_dir, f), folder)
        # run parameters (exact replacements in this folder's copy only)
        rt = open(os.path.join(folder, 'run_thu.py'), encoding='utf-8').read()
        rt = _sub_once(rt, re.compile(r"PLAN_ISSUE='\d\d-[A-Z][a-z]{2}-\d{4}'"), f"PLAN_ISSUE='{now:%d-%b-%Y}'", 'PLAN_ISSUE')
        nn = open(os.path.join(folder, 'nonest.py'), encoding='utf-8').read()
        if nesting:     # nesting = the adopted hybrid engine of the ONE build (D060), not the old rectangle engine
            nn = _sub_once(nn, "if NEST: nesting.ENGINE = 'maxrects'", "if NEST: pass                     # app: engine of the build = hybrid (D060)", 'NEST engine')
            nn = _sub_once(nn, "if k.startswith(('Nesting engine', 'True-shape', 'Sparrow', 'spyrrow')):", "if not NEST and k.startswith(('Nesting engine', 'True-shape', 'Sparrow', 'spyrrow')):", 'engine label')   # keep the build's own engine rows
            nn = _sub_once(nn, "'nesting = old rectangle engine (MaxRects), no pull-ahead' if NEST", "'nesting = library engine (NR15 hybrid, D060), pull-ahead ' + ('on' if os.environ.get('PULL_AHEAD') == '1' else 'off') if NEST", 'mode label')
        tracker_file = None
        if mode == 'auto':
            if tracker_id:
                shutil.copy(_tracker_path(cfg, tracker_id), os.path.join(folder, 'input', 'tracker.xlsx')); tracker_file = 'input/tracker.xlsx'
            shutil.copy(os.path.join(cfg['scheduler_dir'], 'make_demand.py'), os.path.join(folder, 'make_demand.py'))   # scheduler adapter
            wpf = None
            if pv.get('kind') == 'weekly_plan':
                wpf = 'input/weekly_plan.xlsx'; shutil.copy(_demand_path(did), os.path.join(folder, wpf))
            SP = sched_params(cfg, start_date, first, weights, tracker_file, scenario, lead_days, wpf, per_day_units, plan_method, build_days,
                              manual_days)
            if wpf: SP['weekly_sheet'] = pv['weekly']['sheet']        # the week sheet Beda picked (D069)
            json.dump(SP, open(os.path.join(folder, 'sched_params.json'), 'w', encoding='utf-8', newline='\n'), indent=1, ensure_ascii=False)
            # release item 6: the day target is the scheduler's planned complete sets of that day (not a fixed 30)
            nn = _sub_once(nn, "\"if U['SET'][2 + k] != min(SETS_PER_DAY, int(SETS.sets.sum()) - SETS_PER_DAY * k):\"",
                           "\"if U['SET'][2 + k] != int(SETS[SETS.day == d].sets.sum()):\"", 'item 6 target')
            nn = _sub_once(nn, "('mrow.get(m, [None] * 7)[6]', 'mrow.get(m, [None] * 99)[3 + len(DAYS)]'),",
                           "('mrow.get(m, [None] * 7)[6]', 'mrow.get(m, [None] * 99)[3 + len(DAYS)]'),\n        (\"res[6].append((d, 'complete sets', U['SET'][2 + k], 'target', SETS_PER_DAY))\", \"res[6].append((d, 'complete sets', U['SET'][2 + k], 'target (scheduler)', int(SETS[SETS.day == d].sets.sum())))\"),",
                           'item 6 message')
            # the day range is known only after the scheduler ran: title text from schedule_report.json
            rt = _sub_once(rt, "print(open(os.path.join(HERE, f'{NAME}_{VER}_day_grouping.txt'), encoding='utf-8').read())\n",
                           "print(open(os.path.join(HERE, f'{NAME}_{VER}_day_grouping.txt'), encoding='utf-8').read())\n"
                           "import datetime as _dt; _R = json.load(open(os.path.join(HERE, 'schedule_report.json'), encoding='utf-8')); _W = set(_R.get('workshop_days') or [x['day'] for x in _R['per_day']]); _D = [_dt.date.fromisoformat(x['date']) for x in _R['per_day'] if x['day'] in _W]\n"
                           "env['PLAN_DAYTXT'] = f'{_D[0]:%a %d-%b-%Y}' + (f' to {_D[-1]:%a %d-%b-%Y}' if len(_D) > 1 else '')\n", 'day text')
        else:
            md = open(os.path.join(folder, 'make_demand.py'), encoding='utf-8').read()
            md = _sub_once(md, re.compile(r'^SETS_PER_DAY = \d+; START = dt\.date\(\d+, \d+, \d+\)$', re.M),
                           f'SETS_PER_DAY = {per_day if mode == "sets" else 30}; START = dt.date({sd.year}, {sd.month}, {sd.day})', 'SETS_PER_DAY / START')
            md = _sub_once(md, re.compile(r'^FIRST = \[[^\]]*\]', re.M), 'FIRST = ' + json.dumps(first), 'FIRST')
            open(os.path.join(folder, 'make_demand.py'), 'w', encoding='utf-8', newline='\n').write(md)
        open(os.path.join(folder, 'run_thu.py'), 'w', encoding='utf-8', newline='\n').write(rt)
        open(os.path.join(folder, 'nonest.py'), 'w', encoding='utf-8', newline='\n').write(nn)
        if mode == 'auto':
            daytxt = f"from {sd:%a %d-%b-%Y}"           # replaced by the scheduler's real day range during the run
        elif mode == 'sets':
            ndays = math.ceil(pv['total_sets'] / per_day); days = work_days(sd, ndays)
            daytxt = f"{days[0]:%a %d-%b-%Y}" + (f" to {days[-1]:%a %d-%b-%Y}" if len(days) > 1 else '')
        else:
            daytxt = f"from {sd:%a %d-%b-%Y}"
        wtag = plan_method
        name = (f"{stem}_{wtag}-{nest_method}{build_days_tag(build_days)}" if mode == 'auto' else f"{stem}_{per_day}{'sets' if mode == 'sets' else 'sheets'}") + ('_nest' if nesting else '')
        env = engine_env(PLAN_NAME=name, PLAN_DAYTXT=daytxt, NEST='1' if nesting else '0', PULL_AHEAD='1' if nesting else '0')
        if nesting: env.update(nenv)                   # D080: the nesting method's engine switches (env > nest_settings.json)
        if nesting and not os.environ.get('NEST_CACHE'):
            os.makedirs(NEST_CACHE_DIR, exist_ok=True); env['NEST_CACHE'] = NEST_CACHE_DIR   # D082 shared by every build
        env['NEST_METHOD'] = nest_method               # D081: the preview build's rough nest uses the same method
        if mode == 'sheets':
            env['SHEETS_PER_DAY'] = str(per_day)
        from . import nest_settings
        json.dump(dict(run_id=run_id, demand=orig, mode=mode, per_day=per_day, nest_settings=nest_settings.read(cfg)['values'] if nesting else None, weights=weights if mode == 'auto' else None,
                       tracker=tracker_id if mode == 'auto' else None, scenario=scenario if mode == 'auto' else None,
                       start_date=start_date, priority_first=first, nesting=bool(nesting), plan_name=name, day_text=daytxt,
                       runner_source=os.path.relpath(src_dir, cfg['library_root']), created=now.isoformat(timespec='seconds'),
                       demand_id=did, lead_days=lead_days, sheet=sheet, per_day_units=per_day_units, nest_vals=nest_vals,
                       plan_method=plan_method, nest_method=nest_method, nest_env=nenv if nesting else None, build_days=build_days,
                       manual_days=SP.get('manual_days') if mode == 'auto' else None,
                       snapshot_from=os.path.relpath(snapshot_from, cfg['library_root']) if snapshot_from else None),
                  open(os.path.join(folder, 'app_run_params.json'), 'w', encoding='utf-8', newline='\n'), indent=1, ensure_ascii=False)
        # rolling carry-over (Beda 03-12): open units of older plans. A failure stops the build (a plan without its
        # backlog would lose units); Generate nesting reuses the preview's files and pinned scheduler (audit 03-12)
        try:
            _write_backlog(folder, snapshot_from)
            if snapshot_from and os.path.isdir(os.path.join(snapshot_from, '_scheduler')):
                shutil.copytree(os.path.join(snapshot_from, '_scheduler'), os.path.join(folder, '_scheduler'))
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        log = os.path.join(folder, 'app_run.log')
        lf = open(log, 'w', encoding='utf-8')
        proc = subprocess.Popen([cfg['python'], '-u', 'run_thu.py', 'v1'], cwd=folder, env=env, stdout=lf, stderr=subprocess.STDOUT,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        _STATE.update(run_id=run_id, proc=proc, log=log, started=now.isoformat(timespec='seconds'), folder=folder)
        row = dict(run_id=run_id, created_at=now.isoformat(timespec='seconds'), demand_file=orig,
                   mode=mode, per_day=per_day, start_date=start_date, priority_first=' '.join(first), nesting='yes' if nesting else 'no',
                   folder=os.path.relpath(folder, cfg['library_root']), status='running', exit_code='', seconds='', excel='')
        append_row(RUNS_CSV, RUN_COLS, row)
        xl = os.path.join(folder, f'Cutting_Plan_TX_{name}_v1.xlsx')

        def wait():
            t0 = time.time(); rc = proc.wait(); lf.close()
            ck = os.path.join(folder, f'{name}_v1_release_check.txt')
            st, err, rel = finish_status(rc, xl, ck, log, os.path.join(snapshot_from, '_run', 'plan', 'sched.json') if snapshot_from else None,
                                         os.path.join(folder, '_run', 'plan', 'sched.json'))
            update_row(RUNS_CSV, RUN_COLS, 'run_id', run_id, dict(status=st, exit_code=str(rc), seconds=str(int(time.time() - t0)),
                                                                  excel=os.path.relpath(xl, cfg['library_root']) if os.path.exists(xl) else '',
                                                                  release=rel, error=err))
            end_excel_helper(cfg)
        threading.Thread(target=wait, daemon=True).start()
        return dict(run_id=run_id, folder=row['folder'])


def _sha(p):
    import hashlib
    return hashlib.sha256(open(p, 'rb').read()).hexdigest() if p and os.path.exists(p) else None


def _same_days(preview_sched, own_sched):
    """D082: every day of the nested build is scheduled exactly as in its preview (a nesting range = some of its days)"""
    try:
        pv, own = json.load(open(preview_sched, encoding='utf-8')), json.load(open(own_sched, encoding='utf-8'))
    except (OSError, ValueError):
        return False
    return bool(own) and all(d in pv and pv[d] == own[d] for d in own)


def finish_status(rc, xl, ck, log, preview_sched=None, own_sched=None):
    """-> (status, error, release line) of a finished build (audit 03-12: a release check that stopped left 'done').
    done = plan file + a release verdict that is OK; release_failed = the verdict is not OK, or the check gave none;
    failed = the build stopped. A nesting build whose schedule differs from its preview is release_failed too."""
    rel = next((l.strip() for l in open(ck, encoding='utf-8', errors='replace') if l.startswith('RELEASE')), '') if os.path.exists(ck) else ''
    tail = ''
    if log and os.path.exists(log):
        tail = ' | '.join(x.strip() for x in open(log, encoding='utf-8', errors='replace').read().splitlines()[-6:] if x.strip())[-600:]
    if rc != 0 or not os.path.exists(xl):
        return 'failed', f'build stopped (exit {rc}): {tail}', rel
    if not rel:
        return 'release_failed', f'the release check gave no verdict: {tail}', ''
    if 'OK' not in rel or 'BLOCKED' in rel:
        return 'release_failed', rel, rel
    if preview_sched and _sha(preview_sched) and not _same_days(preview_sched, own_sched):
        return 'release_failed', 'the nested plan is not scheduled like its preview (same inputs must give the same days)', rel
    return 'done', '', rel


def accept_plan(cfg, rel, conn):
    """Beda accepts a plan as the one being cut: its units become open demand and the backlog it took is settled.
    Only an app plan WITH nesting whose release check is OK (a preview / scheduler-only build never records,
    whatever its release says). One accepted record per plan."""
    from . import backlog
    xl = plan_file(cfg, rel)
    folder = os.path.dirname(xl)
    pj = os.path.join(folder, 'app_run_params.json')
    if not os.path.exists(pj):
        raise ValueError('Only a plan built by the app can be accepted')
    p = json.load(open(pj, encoding='utf-8'))
    if not p.get('nesting'):
        raise ValueError('Generate nesting first: a plan without nesting is a preview and is never accepted')
    if p.get('snapshot_from'):
        # D082: several nested builds (day ranges) of one preview; their units are the same plan, so only one is accepted
        for q in _siblings(cfg, p['snapshot_from'], p['run_id']):
            if conn.execute('SELECT 1 FROM open_demand WHERE plan_id=? LIMIT 1', (q,)).fetchone():
                raise ValueError(f'Plan {q} of the same preview is already accepted: its actual cuts cover these days too')
    if (p.get('mode') or 'auto') != 'auto':
        raise ValueError('Only a plan built by the scheduler (auto) can be accepted')
    m = re.fullmatch(r'Cutting_Plan_TX_(.+)\.xlsx', os.path.basename(xl))
    ck = os.path.join(folder, f'{m.group(1)}_release_check.txt') if m else ''
    rel_line = next((l.strip() for l in open(ck, encoding='utf-8', errors='replace') if l.startswith('RELEASE')), '') if ck and os.path.exists(ck) else ''
    if 'OK' not in rel_line or 'BLOCKED' in rel_line:
        raise ValueError(f'The release check is not OK ({rel_line or "no check"})')
    # D118: a build of later days of the week without the days before them: the pieces those days cut for its units are in no
    # file (cut_on_earlier_day.csv of the build), so cutting from it alone would leave the units short
    early = read_csv(os.path.join(folder, 'cut_on_earlier_day.csv'))[1]
    if early:
        n = sum(int(float(r.get('qty') or 0)) for r in early); ds = ', '.join(sorted({r.get('cut_day') or '' for r in early}))
        raise ValueError(f'This plan is cut out of the week plan without its earlier days: {n} pieces of its units are cut on {ds} in the week plan '
                         '(pull-ahead) and are in no file. Generate nesting from the first day of the week up to these days, and accept that plan')
    src = (p.get('demand') or '') + (f" / {p['sheet']}" if p.get('sheet') else '')
    return backlog.after_release(conn, p['run_id'], folder, src)


def _siblings(cfg, snap_rel, run_id):
    """run ids of the other nested builds made from the same preview folder"""
    root = os.path.join(cfg['library_root'], '90_Plans'); out = []
    for n in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        f = os.path.join(root, n, 'app_run_params.json')
        if not os.path.exists(f): continue
        try:
            q = json.load(open(f, encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if q.get('snapshot_from') == snap_rel and q.get('run_id') != run_id: out.append(q.get('run_id'))
    return out


def _accepted(cfg, rel):
    """(plan folder, run id) of an app plan, from its Excel path"""
    xl = plan_file(cfg, rel)
    pj = os.path.join(os.path.dirname(xl), 'app_run_params.json')
    if not os.path.exists(pj):
        raise ValueError('Only a plan built by the app has actual cuts')
    return os.path.dirname(xl), json.load(open(pj, encoding='utf-8'))['run_id']


def excel_of_run(cfg, run_id):
    """the plan Excel (relative to library_root) of an app run: from app_runs.csv, else from the plan folders'
    app_run_params.json (a builds row may be gone)"""
    for r in read_csv(RUNS_CSV)[1]:
        if r.get('run_id') == run_id and r.get('excel'):
            return r['excel']
    import glob
    for pj in glob.glob(os.path.join(cfg['library_root'], '90_Plans', '*', 'app_run_params.json')):
        try:
            if json.load(open(pj, encoding='utf-8')).get('run_id') != run_id:
                continue
        except Exception:
            continue
        xs = [x for x in glob.glob(os.path.join(os.path.dirname(pj), 'Cutting_Plan*.xlsx')) if not os.path.basename(x).startswith('~$')]
        if xs:
            return os.path.relpath(max(xs, key=os.path.getmtime), cfg['library_root'])
    return None


def pull_actuals_quietly(cfg, only=None):
    """pull_actuals for a screen: never fails the page -> the reason it could not read the machines, else None"""
    try:
        pull_actuals(cfg, only)
        return None
    except Exception as e:      # a page shows the last saved cuts and says why they may be old
        return str(e)


def plan_actuals(cfg, rel, conn, live=False):
    """the Actual cuts table of an accepted plan (empty rows = not accepted); live = read the machines first"""
    from . import backlog
    folder, rid = _accepted(cfg, rel)
    live_error = pull_actuals_quietly(cfg, rid) if live else None
    out = backlog.actuals(conn, rid, folder)
    out['accepted'] = bool(out['rows'])
    out['live_error'] = live_error
    return out


def save_actuals(cfg, rel, cuts, conn, by='Beda'):
    from . import backlog
    _, rid = _accepted(cfg, rel)
    return backlog.set_actuals(conn, rid, cuts or [], by)


def nest_existing(cfg, rel, db_conn=None, nest_vals=None, nest_method=None, days=None):
    """Beda 03-12 two-step flow: the plan is built first without nesting (scheduler only, fast); 'Generate nesting'
    builds the same plan again with nesting, from the same inputs (app_run_params.json). Same inputs = same days.
    Until the engine's nest_plan.py lands this is a full rebuild with NEST=1. days (D082) = ISO dates of the plan to
    nest (default: every day the preview built). D118: each of them is that day of the preview's plan (the week): it takes
    pieces of any later day of the week and has lost what the earlier days take, nested or not."""
    xl = plan_file(cfg, rel)
    pj = os.path.join(os.path.dirname(xl), 'app_run_params.json')
    if not os.path.exists(pj):
        raise ValueError('This plan was not built by the app, so its inputs are unknown')
    p = json.load(open(pj, encoding='utf-8'))
    if p.get('nesting'):
        raise ValueError('This plan already has nesting')
    if not p.get('demand_id'):
        raise ValueError('This plan was built before the two-step flow; build it again from New plan')
    if (p.get('mode') or 'auto') == 'auto' and not p.get('plan_method'):
        raise ValueError('This plan was built before the plan methods (D079); build it again from New plan')
    return start(cfg, p['demand_id'], p.get('mode') or 'auto', p.get('per_day'), p['start_date'], p.get('priority_first') or [], True,
                 p.get('weights') or 'balanced', p.get('tracker'), p.get('scenario'), nest_vals or p.get('nest_vals'), db_conn,
                 p.get('lead_days', 4), p.get('sheet'), p.get('per_day_units'), snapshot_from=os.path.dirname(xl),
                 plan_method=p.get('plan_method'), nest_method=nest_method or p.get('nest_method'),
                 manual_days=p.get('manual_days'), build_days=_nest_days(os.path.dirname(xl), p.get('build_days'), days))


def _plan_is_all(folder, pv):
    """D118: is the preview's plan the whole quantity (days after the week end too)? Its build days say so (mode / plan 'all'),
    or its schedule report does (plan_all: chosen days after the week end made the plan every scheduled day)."""
    return 'all' in (pv.get('mode'), pv.get('plan')) or bool((_schedule_report(folder) or {}).get('plan_all'))


def _nest_days(folder, preview_days, days):
    """D082 build days of a Generate nesting: the chosen dates, else every day the preview built. D118: they stay days of
    the preview's plan: the whole quantity when the preview made it ('plan': 'all'), else the week."""
    pv = preview_days or {}
    plan = {'plan': 'all'} if _plan_is_all(folder, pv) else {}
    if days: return {'mode': 'dates', 'dates': list(days), **plan}
    if pv.get('mode') in (None, 'week'): return preview_days
    return {'mode': 'dates', 'dates': [d for _, d in built_days(folder)], **plan}


# ---------------- one-day Excel ----------------
def day_excel(cfg, rel, day):
    """Beda's 'tomorrow's sheet only': the plan folder's make_day.py (Excel COM) on a delivered plan."""
    src = os.path.join(cfg['library_root'], rel)
    if not inside(os.path.join(cfg['library_root'], '90_Plans'), src) or not os.path.exists(src):
        raise FileNotFoundError(rel)
    if not re.fullmatch(r'\d\d-[A-Z][a-z]{2} [A-Z][a-z]{2}', day):
        raise ValueError('Invalid day name')
    folder = os.path.dirname(src)
    md = os.path.join(folder, 'make_day.py')
    if not os.path.exists(md):
        md = os.path.join(cfg['runner_dir'], 'make_day.py')
    outdir = os.path.join(DATA_DIR, 'day_exports'); os.makedirs(outdir, exist_ok=True)
    base = os.path.splitext(os.path.basename(src))[0]
    # audit 03-12: two plans with the same file name in different folders shared one export. The key = the plan's own
    # folder and the content hash of its Excel, so a day sheet always comes from the plan asked for.
    import hashlib
    tag = hashlib.sha256((os.path.normcase(os.path.relpath(folder, cfg['library_root'])) + '|' + (_sha(src) or '')).encode()).hexdigest()[:12]
    out = os.path.join(outdir, f"{base}_{tag}_{day.replace(' ', '_')}.xlsx")
    if os.path.exists(out):
        return out
    global _DAY_RUNS
    with _LOCK: _DAY_RUNS += 1
    try:
        r = subprocess.run([cfg['python'], md, src, day, out], cwd=folder, capture_output=True, text=True, timeout=600,
                           env=engine_env(), creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    finally:
        with _LOCK: _DAY_RUNS -= 1
        threading.Thread(target=end_excel_helper, args=(cfg,), daemon=True).start()     # the sheet does not wait for it
    if r.returncode != 0 or not os.path.exists(out):
        raise RuntimeError('Could not make the one-day sheet: ' + (r.stderr or r.stdout)[-400:])
    return out


# ---------------- D081 rough nesting preview of a built plan ----------------
_REDRAW = threading.Lock()


def _preview_inputs(folder):
    pl = os.path.join(folder, '_run', 'plan')
    return pl, all(os.path.exists(os.path.join(pl, n)) for n in ('L_rates.pkl', 'sched.json'))


def redraw_nest_preview(cfg, rel):
    """Beda 03-12 'pictures here': a preview made before the sheet pictures existed has no piece rectangles. Run the rough
    preview again on the plan's own inputs (_run/plan/L_rates.pkl + sched.json, same method, the build's env) and take
    over only the rectangles, when every sheet is the same as before (~20 s, one at a time)."""
    from .db import _atomic_write
    folder = os.path.dirname(plan_file(cfg, rel)); f = os.path.join(folder, 'nest_preview.json')
    if not os.path.exists(f):
        raise ValueError('This plan has no rough nesting preview')
    with open(f, encoding='utf-8') as fh:
        old = json.load(fh)
    if old.get('pictures'):
        return dict(redrawn=False)
    pl, ok = _preview_inputs(folder)
    if not ok:
        raise ValueError('The plan inputs are not kept; build the plan again to see the sheets')
    if not _REDRAW.acquire(blocking=False):
        raise RuntimeError('Another sheet drawing is running; try again in a minute')
    tmp = f + '.redraw.tmp'
    try:
        script = os.path.join(cfg['engine_dir'], 'plan_build', 'plan', 'nest_preview.py')
        try:
            r = subprocess.run([cfg['python'], script, os.path.join(pl, 'L_rates.pkl'), os.path.join(pl, 'sched.json'), old['method'], tmp],
                               cwd=pl, capture_output=True, text=True, timeout=900, env=engine_env(CL_ROOT=cfg['library_root']),
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except subprocess.TimeoutExpired:
            raise RuntimeError('Drawing the sheets took more than 15 minutes and was stopped')
        if r.returncode or not os.path.exists(tmp):
            raise RuntimeError('Drawing the sheets failed: ' + ((r.stdout or '') + (r.stderr or '')).strip()[-400:])
        with open(tmp, encoding='utf-8') as fh:
            new = json.load(fh)
        # the picture must be of THIS preview: every sheet the same (day, machine, sheet, number, contents); only the piece
        # rectangles are taken over, the stored table stays as it was built
        ident = lambda x: {k: x[k] for k in ('day', 'machine', 'mat', 'thk', 'size', 'n', 'of', 'parts')}
        os_, ns_ = old.get('sheets') or [], new.get('sheets') or []
        if len(os_) != len(ns_) or any(ident(a) != ident(b) for a, b in zip(os_, ns_)):
            raise ValueError('The engine gives a different preview now than when this plan was built; build the plan again to see the sheets')
        for a, b in zip(os_, ns_):
            a['rects'] = b['rects']
        old['pictures'] = True
        _atomic_write(f, json.dumps(old, ensure_ascii=False, separators=(',', ':'), default=str).encode('utf-8'))
        return dict(redrawn=True, sheets=len(os_))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
        _REDRAW.release()


def plan_nest_preview(cfg, rel):
    """nest_preview.json of an app plan folder (written by run_thu.py for a preview build): per expected sheet the day,
    machine, material + thk + size, contents and approx utilization, plus the totals and the expected gap to the final nest."""
    xl = plan_file(cfg, rel)
    f = os.path.join(os.path.dirname(xl), 'nest_preview.json')
    days = [dict(day=d, date=x) for d, x in built_days(os.path.dirname(xl))]      # D082: the days Generate nesting can take
    if not os.path.exists(f):
        return dict(available=False, days=days)
    with open(f, encoding='utf-8') as fh:
        out = json.load(fh)
    out.update(available=True, days=days)
    if not out.get('pictures'):         # an older preview: its pictures can be drawn while its inputs are kept
        out['can_draw'] = _preview_inputs(os.path.dirname(xl))[1]
    return out
