"""New plan from a demand file. The app does NOT plan anything itself: it calls the existing demand-file runner
(run_thu.py and the scheduler's adapter make_demand.py, which run the ONE build of
99_Scripts/tx/plan_build unchanged) in a NEW plan folder, with the run parameters Beda picks in the app:
first plan day, plan method, priority list (option B), nesting on/off.
The parameters go to the build in sched_params.json and its environment; the folder's own copies of the scripts are
the engine's, unchanged (ADR 0073: every rule of the build is the scripts' own text)."""
import contextlib, datetime as dt, functools, json, os, re, shutil, subprocess, threading, time
from .common import DATA_DIR, append_row, update_row, read_csv, inside, background, end_tree
from .library import model_ids
from . import project_library
from .plans import parse_check, release_ok

RUNS_CSV = os.path.join(DATA_DIR, 'app_runs.csv')
RUN_COLS = ['run_id', 'created_at', 'demand_file', 'mode', 'per_day', 'start_date', 'priority_first', 'nesting',
            'folder', 'status', 'exit_code', 'seconds', 'excel', 'release', 'error', 'nest_of']      # nest_of: the plan this build nests
ASSY = ['CF', 'TC', 'TN', 'CB']
_STATE = dict(run_id=None, proc=None, log=None, started=None, folder=None, waiter=None)
_LOCK = threading.Lock()


# ---------------- shared helpers ----------------
def plan_file(cfg, rel):
    """the absolute path of a plan Excel under 90_Plans (the one path gate of the plan calls), else FileNotFoundError"""
    xl = os.path.join(cfg['library_root'], rel)
    if not inside(os.path.join(cfg['library_root'], '90_Plans'), xl) or not os.path.isfile(xl):
        raise FileNotFoundError(rel)
    return xl


EXCEL_PIDS = os.path.join(DATA_DIR, 'excel_pids.txt')     # office.py: the Excel processes the engine started (PC 03-12)


_DAY_RUNS = 0          # one-day sheet exports running now (make_day.py, Excel) - busy() counts them


@functools.lru_cache(maxsize=None)
def _engine_module(engine_dir, name, sub=('plan_build', 'plan')):
    """an engine module of plan_build/plan (nest_modes, office), loaded once from the engine itself, never a second copy
    (sub = () reads `name` from the folder given, the scheduler's)"""
    import importlib.util, sys
    pdir = os.path.join(engine_dir, *sub)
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
        if os.name != 'nt' or _alive(_STATE['proc']) or now['day_sheet']: return 0          # not now['run']: this is called from the thread it counts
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


PLAN_ROWS = '2'          # D250: a plan's nesting lays its blocks in the operator's rows too, looked at twice at most (nest_ways.rows_on)


def engine_env(folder=None, **extra):
    """the env of every engine process: UTF-8, PYTHONHASHSEED=0 (same inputs = same plan: ties between MOs of equal length
    were broken by the string hash), and no Plant setup of an earlier build leaking in (only a build sets PLAN_MACHINES).
    folder = the plan's (or trial's) own: its engine reads the confirmed projects it was made from (project_library, T022)"""
    env = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8', PYTHONHASHSEED='0', OFFICE_PIDFILE=EXCEL_PIDS, **extra)
    env.pop('PLAN_MACHINES', None); env.pop('PLAN_LIBRARY', None); env.pop('FREE_NEST_EDGE', None)      # the last is set by a free nesting for itself alone (D265)
    if 'HAND_NESTS' not in extra: env.pop('HAND_NESTS', None)
    own = folder and project_library.of_plan(folder)
    if own: env['PLAN_LIBRARY'] = os.path.abspath(own)
    return env


def plan_machines(preview=None):
    """#256 (ADR 0033): the machines for a build, {plan code: {active, thk: [thinnest, thickest] mm}} (the engine's
    PLAN_MACHINES, engine/plan_build/plan/machines.py; thk = #492, ADR 0054: a thickness goes only on a laser that cuts
    it), from the planner's own 02_Machines/machines.csv (ADR 0110); None when no machine has a plan code: the plan uses
    every machine, as before.
    preview = the app_run_params.json of the preview a nested build comes from: its list, the same plan as the preview
    (one made before #492 holds the active flags alone: no thickness limit, as it was planned)."""
    if preview is not None:
        return preview.get('machines') or None
    from . import library
    return library.plan_machines()      # ADR 0110: the planner's own file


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


# The plan methods (ADR 0073: one way to plan, Batch by model; the opt-in Fit the nesting; Beda's own layout) and the one
# way to nest (Repeat + fill): explicit engine logic (scheduler.py PLAN_METHODS, nest_modes.METHOD); these are the app's
# copy of the names (held equal to the engine's by tests/test_fit_plan.py).
AUTO_PLAN_METHODS = ('by_model',)
FIT_METHOD = 'fit_nesting'                           # ADR 0067: by_model's plan by sheets a day, whole BoMs brought forward (settings: fit)
PLAN_METHODS = AUTO_PLAN_METHODS + (FIT_METHOD, 'manual')      # D190: manual = Beda's own layout (manual_days), checked by the engine
NEST_METHOD = 'repeat_fill'                          # kept in a run's parameters and in the plan folder's name
DEFAULT_PLAN_METHOD = 'by_model'


def plan_method_value(v):
    v = v or DEFAULT_PLAN_METHOD
    if v not in PLAN_METHODS: raise ValueError(f'Unknown plan method {v!r} (one of {", ".join(PLAN_METHODS)})')
    return v


def fit_value(cfg, plan_method, v):
    """ADR 0067 the settings of the plan method Fit the nesting ({sheets_per_day, change_min}; ADR 0069: orders_first and
    oven_days, the plan's own inputs on its order lines), read by the engine's own rule (scheduler/fit_nesting.params:
    defaults, ranges, the lines' shape) -> the dict kept in sched_params, None for any other method. Settings sent
    with another method are refused: they would be silently unused. A picked line the plan has nothing to cut for is
    left out and named by the plan (the engine reads the demand)."""
    if plan_method != FIT_METHOD:
        if v: raise ValueError('Sheets a day, program change time, orders first and typed oven days go with the plan method Fit the nesting only')
        return None
    return _fit(cfg).params(v)


def _fit(cfg):
    """the engine's own rule of the plan method Fit the nesting (scheduler/fit_nesting.py): its settings and its day check"""
    return _engine_module(cfg['scheduler_dir'], 'fit_nesting', ())


def removed_nest_method(v):
    """True for a nesting method a caller or an old preview names that is not the one way to nest (ADR 0073)"""
    return v not in (None, '', NEST_METHOD)


def refuse_removed_nest_method(v):
    """the API's check: no nesting method, or the one way; a removed one is refused by name (ADR 0073)"""
    if removed_nest_method(v):
        raise ValueError(f'The nesting method {v!r} was removed: the nesting is Repeat + fill')


BUILD_DAY_MODES = ('week', 'all', 'first', 'dates')
NEST_CACHE_DIR = os.path.join(DATA_DIR, 'nest_cache')      # D082 shared content-hash nest cache: a later range reuses finished blocks


def build_days_value(v):
    """D082 the days a build makes: None / {'mode': 'week'} = the plan week (default) | {'mode': 'all'} = the whole
    quantity (overflow days too) | {'mode': 'first', 'n': N} | {'mode': 'dates', 'dates': [ISO dates]}. D184: the days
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


def _folder_json(folder, name):
    """a JSON file of a plan folder, None when it is not there"""
    f = os.path.join(folder, name)
    if not os.path.exists(f): return None
    with open(f, encoding='utf-8') as fh: return json.load(fh)


def _schedule_report(folder):
    return _folder_json(folder, 'schedule_report.json')


def built_days(folder):
    """[(day label, ISO date)] of the days a plan folder's build made (schedule_report.json workshop_days)"""
    r = _schedule_report(folder)
    if not r: return []
    w = set(r.get('workshop_days') or [x['day'] for x in r['per_day']])
    return [(x['day'], str(x['date'])) for x in r['per_day'] if x['day'] in w]


def sched_params(cfg, start_date, first, tracker_file, scenario, lead_days=4, weekly_plan_file=None, per_day_units=None,
                 plan_method=None, build_days=None, manual_days=None, fit=None):
    """sched_params.json for the scheduler (99_Scripts/tx/scheduler). plan_method (ADR 0073): by_model | manual
    (D190: manual_days = Beda's layout {ISO date: [{model, so, mo, CF, TC, TN, CB}]}, checked by the engine) |
    fit_nesting (ADR 0067: fit = {sheets_per_day, change_min})."""
    lead_days = lead_value(lead_days)
    plan_method = plan_method_value(plan_method)
    if plan_method == 'manual':
        from .manual_plan import layout_value
        manual_days = layout_value(manual_days)
    fit = fit_value(cfg, plan_method, fit)
    return dict(demand_file='input/pLAN 1.xlsx', tracker_file=tracker_file, start_date=start_date, lead_days=lead_days,
                priority_first=first, so_fix=cfg.get('so_fix') or {}, scenario=scenario or {},
                weekly_plan_file=weekly_plan_file,       # D068: weekly plan = demand + due dates (tracker not needed)
                plan_method=plan_method,
                build_days=build_days_value(build_days),        # D082
                **({'manual_days': manual_days} if plan_method == 'manual' else {}),
                **({'fit': fit} if fit else {}),                # ADR 0067
                **({'per_day_units': day_units(per_day_units)} if day_units(per_day_units) else {}))


def list_demand(cfg):
    names = [n for n in sorted(os.listdir(inbox()), reverse=True) if n.lower().endswith(('.xlsx', '.xlsm'))]
    return [dict(id=x['id'], name=x['id'].split('__', 1)[-1], received=x['id'].split('__', 1)[0],
                 size=os.path.getsize(os.path.join(inbox(), x['id'])), copies=x['copies']) for x in _dedupe(inbox(), names)]


def week_value(v):
    """a weekly plan's number as asked (1..53), None = the newest"""
    if v in (None, ''):
        return None
    try:
        n = int(str(v).strip())
    except ValueError:
        n = 0
    if not 1 <= n <= 53:
        raise ValueError(f'Week must be a number from 1 to 53 (got {v!r})')
    return n


def plan_stem(orig):
    """the demand file's name as a plan's folder and file name carry it (20 characters at most): Production Control's
    weekly plan "Production_Control_WEEK-50_<sha>.xlsx" -> "WEEK-50" (cut to 20 it read "Production_Control_W", the
    week lost and every plan of every week named the same)"""
    base = os.path.splitext(orig)[0].replace(' ', '')
    base = re.sub(r'_[0-9a-f]{10}$', '', re.sub(r'^Production_Control_', '', base))
    return re.sub(r'[^\w-]', '', base)[:20] or 'demand'


def _demand_path(did):
    p = os.path.join(inbox(), os.path.basename(did))
    if not os.path.exists(p):
        raise FileNotFoundError(did)
    return p


def _plan_input(folder, name):
    """a file the plan folder keeps under input/, None when it is not there"""
    p = os.path.join(folder, 'input', os.path.basename(name or ''))
    return p if os.path.isfile(p) else None


def _own_demand(folder, p):
    """the demand file as it was received, from the plan folder's own copies (p = its app_run_params.json): a plan is built
    again from them, so deleting the upload does not stop it. None for a plan that keeps none: the upload is read."""
    own = p.get('demand') or ''
    if own.lower() == 'tracker.xlsx' and p.get('tracker'): own = ''      # that name holds the plan's Plan Tracker
    return _plan_input(folder, 'weekly_plan.xlsx') or _plan_input(folder, own)


def _wp_module(cfg):
    import sys
    if cfg['scheduler_dir'] not in sys.path:
        sys.path.insert(0, cfg['scheduler_dir'])
    import weekly_plan
    return weekly_plan


def _order_lines(orders):
    """ADR 0069 the order lines (model + SO + MO) of a weekly plan's orders, as New plan offers them for the plan's own
    inputs: the open units per assembly, the oven days the sheet gives the line and whether it carries a balance"""
    out = {}
    for o in orders:
        k = (o['model'], o['so'], o['mo'])
        r = out.setdefault(k, dict(model=k[0], so=k[1], mo=k[2], units={a: 0 for a in ASSY}, oven_days=[], balance=False))
        for a, n in o['open'].items(): r['units'][a] += n
        if o['kind'] == 'day': r['oven_days'] = sorted({*r['oven_days'], o['oven']})
        else: r['balance'] = True
    return list(out.values())


def _gaps(rows):
    """what the plan does not know of the demand's models"""
    has = {r['model']: r['status'] for r in rows if r['status']}; of = lambda t: [m for m, s in has.items() if s == t]; missing, alone = of(project_library.MISSING), of(project_library.ONLY_DRAWN)
    partial = [m for m, s in has.items() if not s.startswith('COMPLETE') and m not in missing + alone]
    return ([f'{len(partial)} models are PARTIAL in the library (some part sizes estimated; listed in the plan flags)'] if partial else []) + (
        [f"No part list for some assemblies; units of these are listed in the plan as not planned: {', '.join(missing)}"] if missing else []) + (
        [f"Known from the drawing alone, so their profiles and fins are not planned: {', '.join(alone)}"] if alone else [])


def preview_weekly(cfg, did, lead_days=4, sheet=None, path=None, own=None):
    """Beda's weekly plan workbook (WEEK-nn sheet, D068): one row per model + SO with the units this plan will cut
    (day quantities + carried balances); rows with no day, models not in the library -> warnings (left out)."""
    W = _wp_module(cfg)
    lib, drawn = model_ids(cfg, own), project_library.statuses(cfg, own)
    wp = W.read_weekly_plan(path or _demand_path(did), set(lib), lead_value(lead_days), sheet or None)
    rows = []
    for r in W.as_demand_rows(wp):
        row = dict(model=r['Bom'], so=r['SO'], **{a: r[a] for a in ASSY})
        row['sets'] = max([row[a] or 0 for a in ASSY]); row['in_library'] = True
        row['status'] = drawn.get(row['model']) or lib.get(row['model'], {}).get('status', '')
        rows.append(row)
    warns = list(wp['warnings'])
    if wp['not_in_library']:
        warns.append(f"{len(wp['not_in_library'])} rows left out, model not in the library: " +
                     ', '.join(sorted({x['model'] for x in wp['not_in_library']})))
    if wp['undated']:
        warns.append(f"{len(wp['undated'])} rows left out, no oven day and no balance remark: " +
                     ', '.join(f"{x['model']} ({x['mo']})" for x in wp['undated']))
    bal = [o for o in wp['orders'] if o['kind'] != 'day']
    warns += _gaps(rows)
    return dict(ok=bool(rows), errors=[] if rows else ['No plannable rows in the weekly plan'], warnings=warns, rows=rows,
                total_sets=sum(r['sets'] for r in rows), totals={a: sum(r[a] or 0 for r in rows) for a in ASSY}, lines=_order_lines(wp['orders']),
                default_first=[], kind='weekly_plan', weekly=dict(sheet=wp['sheet'], sheets=wp['sheets'], week=wp['week'], oven_days=wp['oven_days'],
                orders=len(wp['orders']), balances=len(bal), undated=wp['undated'], not_in_library=wp['not_in_library']))


def is_weekly(cfg, did, path=None):
    return _wp_module(cfg).is_weekly_plan(path or _demand_path(did))


def preview(cfg, did, sheet=None, path=None, own=None):
    """Profile the demand file before it is used (columns, empty/odd values, models not in the library). path = the file
    itself, a plan folder's own copy of the upload `did` (_own_demand). own = that folder: the models are those its library knows"""
    import pandas as pd
    p = path or _demand_path(did)
    if is_weekly(cfg, did, path):
        return preview_weekly(cfg, did, sheet=sheet, path=path, own=own)
    D = pd.read_excel(p)
    D.columns = [str(c).strip() for c in D.columns]
    miss = [c for c in ['Bom', 'SO'] + ASSY if c not in D.columns]
    if miss:
        return dict(ok=False, errors=['Missing columns: ' + ', '.join(miss) + ' (needed: Bom, SO, CF, TC, TN, CB)'],
                    columns=list(D.columns))
    D = D[D.Bom.notna()].copy()
    D['Bom'] = D.Bom.astype(str).str.strip(); D['SO'] = D.SO.astype(str).str.strip()
    lib, drawn = model_ids(cfg, own), project_library.statuses(cfg, own)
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
        row['status'] = drawn.get(r.Bom) or lib.get(r.Bom, {}).get('status', '')
        if not row['in_library']:
            errors.append(f'{r.Bom} is not in the library (tx_models.csv)')
        rows.append(row)
    dup = D.Bom[D.Bom.duplicated()].unique().tolist()
    if dup:
        errors.append('Model on more than one row (the script counts a model once): ' + ', '.join(dup))
    empty = [r['model'] for r in rows if r['sets'] == 0]
    if empty:
        warns.append('Models with every cell blank (finished), left out of the plan: ' + ', '.join(empty))
    warns += _gaps(rows)
    total = sum(r['sets'] for r in rows)
    return dict(ok=not errors, errors=errors, warnings=warns, rows=rows, total_sets=total,
                totals={a: sum(r[a] or 0 for r in rows) for a in ASSY},
                # ADR 0069: a demand file has one line per row (no MO), its SO as the scheduler reads it (so_fix)
                lines=[dict(model=r['model'], so=_fit(cfg).so_fixed(cfg.get('so_fix'), r['model'], r['so']), mo='', units={a: r[a] or 0 for a in ASSY}, oven_days=[], balance=False)
                       for r in rows if r['sets'] and r['in_library']],
                default_first=[m for m in cfg.get('default_priority_first', []) if m in {r['model'] for r in rows}])


def week_over(pv, start_date, build_days):
    """why a plan of these inputs would have no day: the days a build makes end with the file's last oven day (scheduler.week_end_of),
    and the first cutting day is after it. None when there is a day, or the whole quantity is asked"""
    ovens = (pv.get('weekly') or {}).get('oven_days') or []
    if not ovens or build_days_value(build_days)['mode'] not in ('week', 'first') or start_date <= max(ovens): return None
    return (f"{pv['weekly']['sheet']} ended on {dt.date.fromisoformat(max(ovens)):%d %b %Y}, before the first cutting day, so no day of it is left to plan. "
            "Take the new week's file, an earlier first day, or the whole quantity under Days to build")


def work_days(start, n):
    out, d = [], start
    while len(out) < n:
        if d.weekday() != 4:            # Friday off (same rule as make_demand.py)
            out.append(d)
        d += dt.timedelta(days=1)
    return out


def _write_demand(did, pv, dest, path=None):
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
        D = pd.read_excel(path or _demand_path(did)); D.columns = [str(c).strip() for c in D.columns]
        D = D[D.Bom.notna() & ~D.Bom.astype(str).str.strip().isin(empty)]
        D.to_excel(dest, index=False)
    else:
        shutil.copy(path or _demand_path(did), dest)


# ---------------- what-if simulation (no Excel) ----------------
_SIM = dict(proc=None, id=None, folder=None, started=None)


def sim_machines(scenario):
    """ADR 0056: Plant setup's machines for a What-if / compare / manual plan folder, read before the folder is made.
    A What-if with a laser down needs them (a failed read stops it, as a build); any other one runs without them when
    Production Control does not answer (every laser, every thickness: as before ADR 0056)."""
    try:
        return plan_machines()
    except ValueError:
        if (scenario or {}).get('laser_down'):
            raise
        return None


def _sim_folder(cfg, did, pv, folder, start_date, first, tracker_id, scenario, lead_days, per_day_units=None,
                plan_method=None, nest_preview=False, nest_whatif=False, machines=None, fit=None, replan=None):
    """one simulate.py work folder: input/pLAN 1.xlsx (+ weekly plan, tracker) and sched_params.json. machines =
    sim_machines(scenario), read by the caller before its lock (None = not known)"""
    os.makedirs(os.path.join(folder, 'input'))
    _write_demand(did, pv, os.path.join(folder, 'input', 'pLAN 1.xlsx'))
    wpf = None
    if pv.get('kind') == 'weekly_plan':
        wpf = 'input/weekly_plan.xlsx'; shutil.copy(_demand_path(did), os.path.join(folder, wpf))
    tf = None
    if tracker_id:
        shutil.copy(_tracker_path(cfg, tracker_id), os.path.join(folder, 'input', 'tracker.xlsx')); tf = 'input/tracker.xlsx'
    P = sched_params(cfg, start_date, first, tf, scenario, lead_days, wpf, per_day_units, plan_method, fit=fit)
    if wpf: P['weekly_sheet'] = pv['weekly']['sheet']
    P.update(demand_id=did, tracker_id=tracker_id)
    if nest_preview: P['nest_preview'] = True                  # D081 the rough nesting preview of the plan (the methods compared)
    P['machines'] = machines                  # ADR 0056: Plant setup's lasers and ranges, as a build gets them (None = not known)
    if nest_whatif: P['nest_whatif'] = True   # ADR 0056: nest base and what-if (Repeat + fill, rough), asked on the What-if
    project_library.write(cfg, folder)
    _write_backlog(cfg, folder, replan=replan) # audit 03-12: the what-if takes the same open backlog as a build
    json.dump(P, open(os.path.join(folder, 'sched_params.json'), 'w', encoding='utf-8', newline='\n'), indent=1, ensure_ascii=False)
    return P


def _write_backlog(cfg, folder, snapshot_from=None, as_of=None, replan=None):
    """backlog_in.csv + backlog_pieces_in.csv of a build / what-if folder. snapshot_from = an earlier folder of the same
    plan (Generate nesting): its files are copied, so the nested plan is scheduled from the same backlog as its preview
    (audit 03-12). Refused while an accepted plan waits for its actual cuts (backlog.PendingActuals). as_of = the build
    day (default today): an accepted plan keeps the units of its days from then on (ADR 0032). replan (ADR 0072) =
    dict(of, frozen): the build plans again what the accepted plan `of` has not cut and does not keep on its frozen day."""
    if snapshot_from:
        for f in ('backlog_in.csv', 'backlog_pieces_in.csv'):
            if os.path.exists(os.path.join(snapshot_from, f)):
                shutil.copy(os.path.join(snapshot_from, f), os.path.join(folder, f))
        return
    from . import backlog, db
    c = db.connect()
    try:
        db.migrate(c)
        with _cuts_read(cfg, c, replan, as_of) as told:
            backlog.write_input(c, folder, future=futures(cfg, c, as_of, replan), replan=_replan_ctx(cfg, c, replan, told))
    finally:
        c.close()


@contextlib.contextmanager
def _cuts_read(cfg, conn, replan, as_of=None):
    """the open units with what page Today recorded as cut taken in (plan_change.sync, its answer), for a read: nothing of it stays"""
    from . import plan_change
    conn.execute('BEGIN IMMEDIATE')
    try:
        yield plan_change.sync(cfg, conn, _whole_of(replan), as_of)
    finally:
        conn.execute('ROLLBACK')


def _whole_of(replan):
    """the accepted plan a change takes over whole from its first day on (D253), None for any other build"""
    return replan['of'] if replan and replan.get('whole') else None


def futures(cfg, conn, as_of=None, replan=None):
    """ADR 0032: {plan_id: {key: units}} each open accepted plan's workshop file schedules on as_of or later -- the units
    of its days still to come, which stay its own (a plan built meanwhile takes only its past days' shortfall). A plan
    whose folder is gone keeps nothing. as_of: default today. ADR 0072: a plan a re-plan took over keeps its days up to
    its frozen day only; for the build that re-plans a plan (replan = dict(of, frozen)) that plan keeps what it still has
    to cut on its frozen day (backlog.frozen_units)."""
    from . import backlog
    as_of = as_of or dt.date.today(); out = {}; kept = backlog.replanned(conn)
    for (pid,) in conn.execute("SELECT DISTINCT plan_id FROM open_demand WHERE status='open'"):
        folder = _folder_of_run(cfg, pid)
        if folder:
            f = ({} if pid == _whole_of(replan) else backlog.frozen_units(conn, pid, folder, dt.date.fromisoformat(replan['frozen'])) if replan and pid == replan['of']
                 else backlog.future_units(folder, as_of, kept.get(pid)))
            if f:
                out[pid] = f
    return out


def _folder_of_run(cfg, run_id):
    """the plan folder of an app run, None when it is gone. By its own row first: a folder whose Excel was moved away still
    has the days its plan holds"""
    own = next((r['folder'] for r in read_csv(RUNS_CSV)[1] if r.get('run_id') == run_id and r.get('folder')), None)
    if own and os.path.isdir(os.path.join(cfg['library_root'], own)):
        return os.path.join(cfg['library_root'], own)
    rel = excel_of_run(cfg, run_id)
    return os.path.dirname(os.path.join(cfg['library_root'], rel)) if rel else None


def _replan_ctx(cfg, conn, replan, told=''):
    """ADR 0072: what a re-plan reads beside the backlog (backlog.replan_of), from a build's `replan` = dict(of = the
    accepted plan's run id, frozen = the ISO day it keeps); None for any other build. A change of the whole plan (D253) takes a nesting's
    pieces cut ahead as cut only on the days before `told`, which a person's actual cuts tell of; of the others the programs do"""
    if not replan:
        return None
    from . import backlog
    folder = _folder_of_run(cfg, replan['of'])
    if not folder:
        raise ValueError(f"Plan {replan['of']}, which this plan re-plans, is gone")
    own = [(replan['of'], folder, [d for _, d in built_days(folder)])] if (_folder_json(folder, 'app_run_params.json') or {}).get('nesting') else []
    nests = own or nests_of(cfg, replan['of']); days = ()
    if _whole_of(replan):
        from . import today
        days = {*today.cut_sheets(conn, replan['of']), *(d for _, _, ds in nests for d in ds if d >= told)}
    ctx = backlog.replan_of(conn, replan['of'], folder, dt.date.fromisoformat(replan['frozen']), nests, cut_days=days)
    return dict(ctx, first={}) if _whole_of(replan) else ctx       # it keeps no unit of a day of its own: every piece cut comes off


def backlog_as_of(p):
    """the day a build read the backlog (its app_run_params.json), None for a build made before ADR 0032 (it read every
    plan's units as owed: its accept reads them the same way)"""
    return dt.date.fromisoformat(p['backlog_as_of'][:10]) if p.get('backlog_as_of') else None


def _futures_of(cfg, conn, p):
    """futures() as the build p read the backlog, None for a build made before ADR 0032"""
    d = backlog_as_of(p)
    return futures(cfg, conn, d, p.get('replan')) if d else None


def pending_actuals():
    from . import backlog, db
    c = db.connect()
    try:
        db.migrate(c)
        return backlog.pending_actuals(c)
    finally:
        c.close()


def _sim_proc(cfg, folder, script='simulate.py', args=(), log='sim.log'):
    """an engine script of the scheduler folder run in `folder` in the background, its output in `log`"""
    lf = open(os.path.join(folder, log), 'w', encoding='utf-8')
    cmd, kw = background([cfg['python'], '-u', os.path.join(cfg['scheduler_dir'], script), *args, folder])
    proc = subprocess.Popen(cmd, cwd=folder, env=engine_env(folder), stdout=lf, stderr=subprocess.STDOUT, **kw)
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


def simulate(cfg, did, start_date, first, tracker_id=None, scenario=None, lead_days=4, sheet=None, per_day_units=None,
             plan_method=None, nest=False, fit=None):
    """99_Scripts/tx/scheduler/simulate.py in 97_App/data/sims/<id>: base plan vs the what-if (urgent order, lower
    capacity, material shortage, laser down). Writes simulation.json; nothing in the library or 90_Plans. nest (ADR 0056):
    also nest base and what-if with Repeat + fill (the rough nesting, each day's laser), off by default."""
    ms = sim_machines(scenario)               # a read of Production Control: before the lock
    with _LOCK:
        p = _SIM['proc']
        if _alive(p):
            raise RuntimeError('a simulation is already running')
        pv, first = _sim_check(cfg, did, start_date, first, sheet)
        sid = 'S' + dt.datetime.now().strftime('%Y%m%d-%H%M%S')
        folder = os.path.join(DATA_DIR, 'sims', sid)
        if plan_method == 'manual': plan_method = None    # D190: a what-if changes the demand, so it plans by the default method
        _sim_folder(cfg, did, pv, folder, start_date, first, tracker_id, scenario, lead_days, per_day_units, plan_method,
                    nest_whatif=nest, machines=ms, fit=fit)
        proc = _sim_proc(cfg, folder)
        _SIM.update(proc=proc, id=sid, folder=folder, started=dt.datetime.now().isoformat(timespec='seconds'))
        return dict(sim_id=sid)


# ---------------- compare the plan methods (Beda 03-12, D080 / D081; ADR 0073) ----------------
OBJECTIVES = AUTO_PLAN_METHODS + (FIT_METHOD,)   # one compare folder per plan method, each with its rough nesting
_CMP = dict(id=None, procs={})


def compare_objectives(cfg, did, start_date, first, tracker_id=None, lead_days=4, sheet=None, per_day_units=None, fit=None):
    """The same demand planned once per plan method, in parallel (scheduler + fast rough nesting preview,
    no Excel): 97_App/data/compares/<id>/<plan method>/simulation.json -> one row per plan method. fit = the settings of Fit the nesting (ADR 0067; None = its defaults). Nothing in the library or 90_Plans."""
    ms = sim_machines(None)                   # a read of Production Control: before the lock
    with _LOCK:
        if any(p.poll() is None for p in _CMP['procs'].values()):
            raise RuntimeError('a comparison is already running')
        pv, first = _sim_check(cfg, did, start_date, first, sheet)
        cid = 'C' + dt.datetime.now().strftime('%Y%m%d-%H%M%S')
        root = os.path.join(DATA_DIR, 'compares', cid)
        procs = {}
        for w in OBJECTIVES:
            _sim_folder(cfg, did, pv, os.path.join(root, w), start_date, first, tracker_id, None, lead_days, per_day_units,
                        w, nest_preview=True, machines=ms, fit=fit if w == FIT_METHOD else None)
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
        if w == FIT_METHOD and not os.path.isdir(f): continue      # a comparison made before ADR 0067 has none of it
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
            # a comparison stored before ADR 0073 holds every method's totals (`nest_compare`) and the preview of the one picked then
            nest = (J.get('nest_compare') or {}).get(NEST_METHOD) or (J.get('nest_preview') or {}).get('totals')
            r.update(kpis=k, per_day=pdays, score=base.get('score'), seed=base.get('seed'), nest=nest,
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
def _alive(p):
    return p is not None and p.poll() is None


def busy():
    """what runs now (the stop / update scripts check this before they end the app): build, simulation, compare, redraw,
    one-day sheet, free nesting, a trial of the Nesting lab, the reading of a project's drawing"""
    out = dict(run=_alive(_STATE['proc']) or _ending(), sim=_alive(_SIM['proc']), compare=any(_alive(p) for p in list(_CMP['procs'].values())),
               redraw=_REDRAW.locked(), day_sheet=_DAY_RUNS > 0, manual=_manual_running(), dxf=_dxf_running(),
               free_nest=_free_running(), nest_lab=_lab_running(), project=_project_running())
    out['busy'] = any(out.values())
    return out


def _ending():
    """a build's process has ended and its release check, or the start of the nesting it goes on into, has not: the app is not ended now"""
    w = _STATE['waiter']
    return w is not None and w.is_alive()


def _dxf_running():
    from . import nesting
    return nesting.dxf_running()


def _free_running():
    from . import free_nest
    return free_nest.running()


def _project_running():
    from . import projects
    return projects.running()


def _lab_running():
    from . import nest_lab
    return nest_lab.running()


def _manual_running():
    from . import manual_plan
    return manual_plan.running()


def status():
    p = _STATE['proc']
    running = _alive(p)
    log = ''
    if _STATE['log'] and os.path.exists(_STATE['log']):
        log = open(_STATE['log'], encoding='utf-8', errors='replace').read()[-15000:]
    return dict(running=running, run_id=_STATE['run_id'], started=_STATE['started'], log=log, progress=progress(log) if running else '',
                elapsed_s=int((dt.datetime.now() - dt.datetime.fromisoformat(_STATE['started'])).total_seconds()) if running and _STATE['started'] else None,
                runs=[r for r in reversed(read_csv(RUNS_CSV)[1]) if r.get('status') != 'deleted'][:30])


def progress(log):
    """#377 where a running build is: its last step or nesting line (run_thu 'step: ', nesting.progress 'nesting: '), as said there."""
    m = re.findall(r'^(?:step|nesting): (.+)$', log, re.M)
    return m[-1].strip() if m else ''


def start(cfg, did, start_date, first, nesting, tracker_id=None, scenario=None,
          nest_vals=None, db_conn=None, lead_days=4, sheet=None, per_day_units=None, snapshot_from=None,
          plan_method=None, build_days=None, manual_days=None, batch_picks=None, nest_of=None, fit=None,
          replan=None, by=None, then_nest=False, change_of=None):
    """One build: the scheduler decides the days by the plan method (ADR 0073; the fixed split per day of the demand-file
    runner is gone). snapshot_from = the preview folder whose backlog files and pinned scheduler this build reuses
    (Generate nesting). nest_of (#429) = the run id of the plan this build nests (Generate nesting): when that plan is
    accepted, a done nesting is linked to it.
    replan (ADR 0072, replan_plan) = dict(of, frozen): the build is a re-plan of the accepted plan `of`. by = the name of
    the token that asked for it (core/api_token), kept in its parameters. then_nest = the build goes on into the nesting of
    its plan by itself, once its release check is passed. change_of (plan_change.build) = the plan it changes, what changed and the way picked."""
    if then_nest and nesting: raise ValueError('This build nests already: then_nest is for a plan built without its nesting')
    with _LOCK:
        p = _STATE['proc']
        if _alive(p):
            raise RuntimeError('A plan is being built now; wait until it finishes')
        if _free_running():          # #378 the 2-core server nests one thing at a time
            raise RuntimeError('A free nesting is running (Planning > Nest); wait until it finishes, or stop it there')
        if _lab_running():
            raise RuntimeError('A trial of the Nesting lab is running (started through the API): stop it there, or wait until it finishes')
        try: reap_excel(cfg)
        except Exception as e: print('Excel cleanup failed (the build goes on):', e)
        if not snapshot_from:
            wait = ', '.join(w['plan_id'] for w in pending_actuals() if w['plan_id'] != _whole_of(replan))
            if wait:
                raise ValueError(f'Enter the actual cuts of the accepted plan {wait} first (Plans -> that plan -> Actual cuts)'
                                 ' and its open units are the backlog of this plan')
        prev = (_folder_json(snapshot_from, 'app_run_params.json') or {}) if snapshot_from else None
        src = (_own_demand(snapshot_from, prev) if snapshot_from else None) or _demand_path(did)
        tracker = tracker_id and ((_plan_input(snapshot_from, 'tracker.xlsx') if snapshot_from else None) or _tracker_path(cfg, tracker_id))
        pv = preview(cfg, did, sheet, path=src, own=snapshot_from)
        if not pv['ok']:
            raise ValueError('The demand file has errors: ' + ' | '.join(pv['errors']))
        sd = dt.date.fromisoformat(start_date)
        if sd.weekday() == 4:
            raise ValueError('The first plan day is a Friday (day off). Pick another day')
        plan_method = plan_method_value(plan_method)
        build_days = build_days_value(build_days)
        if plan_method == 'manual':      # D190: refused before the plan folder is made
            from .manual_plan import layout_value
            manual_days = layout_value(manual_days)
        fit = fit_value(cfg, plan_method, fit)      # ADR 0067: refused before the plan folder is made
        if not snapshot_from and (over := week_over(pv, start_date, build_days)): raise ValueError(over.split(' Take ')[0] if replan else over)      # else it stops after the batch study, minutes later
        if snapshot_from and build_days and build_days != build_days_value(None):
            # D082: a nesting range = days the preview built (never a day the preview does not have)
            have = {d for _, d in built_days(snapshot_from)}
            if build_days['mode'] != 'dates' or not set(build_days['dates']) <= have:
                raise ValueError('Nesting days must be days of the plan: ' + ', '.join(sorted(have)))
        models = {r['model'] for r in pv['rows'] if r['sets'] > 0}
        first = [m for m in first if m in models]
        machines = plan_machines(prev)      # #256: read before anything is saved; a nested build keeps its preview's
        if nesting and nest_vals:      # Beda 02-12 13:16: nesting choices of this plan -> nest_settings.json, read by the build
            from . import nest_settings
            nest_settings.save(cfg, nest_vals, busy=False, conn=db_conn)
        src_dir = cfg['runner_dir']
        for f in cfg['runner_files']:
            if not os.path.exists(os.path.join(src_dir, f)):
                raise FileNotFoundError(f'Runner script not found: {f}')
        # ADR 0032: the day the backlog is read (a nested build keeps its preview's)
        as_of = backlog_as_of(prev) if snapshot_from else dt.date.today()
        orig = os.path.basename(did).split('__', 1)[-1]
        stem = plan_stem(orig)
        now = dt.datetime.now()
        taken = {r['run_id'] for r in read_csv(RUNS_CSV)[1]}
        while True:         # an id is a second: a build started in the second of one that was stopped takes the next free one
            run_id = 'R' + now.strftime('%Y%m%d-%H%M%S')
            folder = os.path.join(cfg['library_root'], '90_Plans', f"TX_APP_{now:%Y-%m-%d_%H%M%S}_{stem}")
            if run_id not in taken and not os.path.exists(folder): break
            now += dt.timedelta(seconds=1)
        os.makedirs(os.path.join(folder, 'input'))
        shutil.copy(src, os.path.join(folder, 'input', orig))           # as received
        _write_demand(did, pv, os.path.join(folder, 'input', 'pLAN 1.xlsx'), src)           # the runner reads input/pLAN 1.xlsx
        for f in cfg['runner_files']:
            shutil.copy(os.path.join(src_dir, f), folder)
        tracker_file = None
        if tracker:
            shutil.copy(tracker, os.path.join(folder, 'input', 'tracker.xlsx')); tracker_file = 'input/tracker.xlsx'
        shutil.copy(os.path.join(cfg['scheduler_dir'], 'make_demand.py'), os.path.join(folder, 'make_demand.py'))   # scheduler adapter
        wpf = None
        if pv.get('kind') == 'weekly_plan':
            wpf = 'input/weekly_plan.xlsx'; shutil.copy(src, os.path.join(folder, wpf))
        SP = sched_params(cfg, start_date, first, tracker_file, scenario, lead_days, wpf, per_day_units, plan_method, build_days,
                          manual_days, fit)
        if wpf: SP['weekly_sheet'] = pv['weekly']['sheet']        # the week sheet Beda picked (D069)
        json.dump(SP, open(os.path.join(folder, 'sched_params.json'), 'w', encoding='utf-8', newline='\n'), indent=1, ensure_ascii=False)
        name = (f"{stem}_{plan_method}-{NEST_METHOD}{build_days_tag(build_days)}" +
                ('_replan' if replan else '') + ('_nest' if nesting else ''))
        project_library.write(cfg, folder, like=snapshot_from)         # T022: the nesting of a preview reads what the preview read
        env = engine_env(folder, PLAN_NAME=name, PLAN_ISSUE=f'{now:%d-%b-%Y}', NEST='1' if nesting else '0')   # the day text: run_thu.py, from the schedule
        if nesting: env.setdefault('NEST_ROWS', PLAN_ROWS)
        if nesting and not os.environ.get('NEST_CACHE'):
            os.makedirs(NEST_CACHE_DIR, exist_ok=True); env['NEST_CACHE'] = NEST_CACHE_DIR   # D082 shared by every build
        env.update(_batch_setup(folder, snapshot_from, batch_picks))    # D211 batch per model
        if nesting:
            from . import hand_nest
            hand = hand_nest.write_input(cfg, folder, nest_of or '', db_conn)            # D255: what a hand changed in this plan's nesting
            if hand: env['HAND_NESTS'] = hand
        if machines:
            env['PLAN_MACHINES'] = json.dumps(machines, sort_keys=True)
        from . import nest_settings
        json.dump(dict(run_id=run_id, demand=orig, nest_settings=nest_settings.read(cfg)['values'] if nesting else None,
                       tracker=tracker_id, scenario=scenario,
                       start_date=start_date, priority_first=first, nesting=bool(nesting), plan_name=name,
                       runner_source=os.path.relpath(src_dir, cfg['library_root']), created=now.isoformat(timespec='seconds'),
                       demand_id=did, lead_days=lead_days, sheet=sheet, per_day_units=per_day_units, nest_vals=nest_vals,
                       plan_method=plan_method, nest_method=NEST_METHOD, build_days=build_days,
                       manual_days=SP.get('manual_days'), batch_picks=batch_picks or None,
                       **({'fit': fit} if fit else {}),               # ADR 0067: kept for a rebuild (Generate nesting, batch picks)
                       **({'by': by} if by else {}),
                       **({'change_of': change_of} if change_of else {}),
                       **({'then_nest': True} if then_nest else {}),
                       **({'replan': replan} if replan else {}),      # ADR 0072: the accepted plan it plans again and the day that plan keeps
                       snapshot_from=os.path.relpath(snapshot_from, cfg['library_root']) if snapshot_from else None,
                       backlog_as_of=as_of and as_of.isoformat(), machines=machines, nest_of=nest_of),
                  open(os.path.join(folder, 'app_run_params.json'), 'w', encoding='utf-8', newline='\n'), indent=1, ensure_ascii=False)
        # rolling carry-over (Beda 03-12): open units of older plans. A failure stops the build (a plan without its
        # backlog would lose units); Generate nesting reuses the preview's files and pinned scheduler (audit 03-12)
        try:
            _write_backlog(cfg, folder, snapshot_from, as_of, replan)
            if snapshot_from and os.path.isdir(os.path.join(snapshot_from, '_scheduler')):
                shutil.copytree(os.path.join(snapshot_from, '_scheduler'), os.path.join(folder, '_scheduler'))
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        log = os.path.join(folder, 'app_run.log')
        lf = open(log, 'w', encoding='utf-8')
        cmd, kw = background([cfg['python'], '-u', 'run_thu.py', 'v1'])
        if os.name != 'nt': kw['start_new_session'] = True        # its own group: cancel ends it with its solver workers and LibreOffice
        proc = subprocess.Popen(cmd, cwd=folder, env=env, stdout=lf, stderr=subprocess.STDOUT, **kw)
        _STATE.update(run_id=run_id, proc=proc, log=log, started=now.isoformat(timespec='seconds'), folder=folder)
        row = dict(run_id=run_id, created_at=now.isoformat(timespec='seconds'), demand_file=orig,
                   mode='auto', per_day=0, start_date=start_date, priority_first=' '.join(first), nesting='yes' if nesting else 'no',
                   folder=os.path.relpath(folder, cfg['library_root']), status='running', exit_code='', seconds='', excel='', nest_of=nest_of or '')
        append_row(RUNS_CSV, RUN_COLS, row)
        xl = os.path.join(folder, f'Cutting_Plan_TX_{name}_v1.xlsx')

        def wait():
            t0 = time.time(); rc = proc.wait(); lf.close()
            if rc and _CLOSING.is_set(): return      # the app ends and took the build with it: the next start closes its row (close_cut_builds)
            if rc and run_id in _CANCEL:
                with open(os.path.join(folder, CANCELLED), 'w', encoding='utf-8') as f: f.write(CANCEL_TEXT + '\n')
                with open(log, 'a', encoding='utf-8') as f: f.write('\n' + CANCEL_TEXT + '\n')      # the bell sends to the log for the reason
                update_row(RUNS_CSV, RUN_COLS, 'run_id', run_id, dict(status='cancelled', exit_code=str(rc), seconds=str(int(time.time() - t0)), error=CANCEL_TEXT))
                end_excel_helper(cfg)
                return
            ck = os.path.join(folder, f'{name}_v1_release_check.txt')
            # D082: a nesting build is scheduled as its preview (a D211 new-batch build moves days on purpose: not compared)
            st, err, rel = finish_status(rc, xl, ck, log, os.path.join(snapshot_from, '_run', 'plan', 'sched.json') if snapshot_from and nesting else None,
                                         os.path.join(folder, '_run', 'plan', 'sched.json'))
            update_row(RUNS_CSV, RUN_COLS, 'run_id', run_id, dict(status=st, exit_code=str(rc), seconds=str(int(time.time() - t0)),
                                                                  excel=os.path.relpath(xl, cfg['library_root']) if os.path.exists(xl) else '',
                                                                  release=rel, error=err))
            if st == 'done' and nest_of:     # #429: the nesting of an accepted plan (its row reads done now): its pieces cut ahead go on that plan
                try: link_nests(cfg, nest_of)
                except Exception as e:
                    update_row(RUNS_CSV, RUN_COLS, 'run_id', run_id, dict(error=f'nested, but its pieces cut ahead are not recorded on plan {nest_of}: {e}'))
            end_excel_helper(cfg)
            if then_nest and st == 'done' and run_id not in _CANCEL and not _CLOSING.is_set():      # a stop that came as it ended still means: no more
                try: nest_existing(cfg, os.path.relpath(xl, cfg['library_root']), by=by, may_set=bool(nest_vals))      # settings a token was let bring with this build are its nesting's too
                except Exception as e: update_row(RUNS_CSV, RUN_COLS, 'run_id', run_id, dict(error=f'{NOT_NESTED}: {e}'))
        _STATE['waiter'] = threading.Thread(target=wait, daemon=True); _STATE['waiter'].start()
        return dict(run_id=run_id, folder=row['folder'])


CANCELLED = 'CANCELLED'      # the mark in the folder of a build that was stopped on request: it holds no whole plan
CANCEL_TEXT = 'Stopped on request before it was finished'
_CLOSING = threading.Event()
_CANCEL = set()              # the run ids a stop was asked for: their waiter closes the row as cancelled


def is_cancelled(folder):
    return os.path.exists(os.path.join(folder, CANCELLED))


def cancel(cfg, run_id, conn=None, by='Beda (app)'):
    """Stop the build that runs now, with everything it started: its row reads cancelled, its folder carries the mark
    CANCELLED, and the next build can start. run_id = the build meant: a stop pressed twice, or one that comes late, never
    ends the build after it. The nesting of a plan, an accepted one too, can be stopped at any moment: it is built in a
    folder of its own, and its pieces cut ahead reach the plan's records only after it is done (link_nests)."""
    with _LOCK:
        proc, waiter = _STATE['proc'], _STATE['waiter']
        if run_id != _STATE['run_id'] or not _alive(proc):
            raise RuntimeError('This build is not running any more, so there is nothing to stop')
        _CANCEL.add(run_id); end_tree(proc)
    waiter.join(10)
    row = next((r for r in read_csv(RUNS_CSV)[1] if r['run_id'] == run_id), {})
    if row.get('status') != 'cancelled':
        raise RuntimeError('This build ended at the same moment: look at its result in the builds list')
    if conn is not None:
        from . import db
        # 'builds', never 'app_runs': the way back needs it (trash.delete_run)
        db._audit(conn, by, 'builds', run_id, 'update', dict(status='running'), dict(status='cancelled'), 'app', 'build stopped on request'); conn.commit()
    return dict(run_id=run_id, status='cancelled')


def close():
    """the app ends: the build that runs ends with it (its group is its own, so nothing else would end it on a PC)"""
    _CLOSING.set(); end_tree(_STATE['proc'])


NOT_NESTED = 'The plan is built, but its nesting did not start'
CUT_BUILD = 'Build it again: the planner was stopped while this build ran (an update or a restart)'


def close_cut_builds(cfg):
    """The app starts: a build an earlier run of the app left 'running' has no process any more -> its row becomes 'failed'
    with the reason, so it can be deleted or built again (D223). Before the first request, so no build of this run is
    there yet. In a rolling update the old container may still end its build after this: its own result then stands. Outside
    a container (a PC) the build of a killed app can run on by itself; nobody takes its result, so its row is closed too.
    -> the run ids closed"""
    import glob
    out = []
    for r in read_csv(RUNS_CSV)[1]:
        if r.get('status') != 'running' or r['run_id'] == _STATE['run_id']:
            continue
        xl = [x for x in glob.glob(os.path.join(cfg['library_root'], r['folder'], 'Cutting_Plan*.xlsx')) if not os.path.basename(x).startswith('~$')] if r.get('folder') else []
        if r.get('folder') and is_cancelled(os.path.join(cfg['library_root'], r['folder'])):      # stopped on request, the app ended before its row was closed
            update_row(RUNS_CSV, RUN_COLS, 'run_id', r['run_id'], dict(status='cancelled', error=CANCEL_TEXT)); out.append(r['run_id'])
            continue
        update_row(RUNS_CSV, RUN_COLS, 'run_id', r['run_id'],
                   dict(status='failed', error=CUT_BUILD, excel=os.path.relpath(max(xl, key=os.path.getmtime), cfg['library_root']) if xl else ''))
        out.append(r['run_id'])
    rows = [r for r in read_csv(RUNS_CSV)[1] if r.get('folder')]
    if rows and rows[-1].get('status') == 'done' and rows[-1]['run_id'] != _STATE['run_id'] and not rows[-1].get('error'):       # the app ended between a build and the nesting it goes on into: only the last one can be it
        if (_folder_json(os.path.join(cfg['library_root'], rows[-1]['folder']), 'app_run_params.json') or {}).get('then_nest'):
            update_row(RUNS_CSV, RUN_COLS, 'run_id', rows[-1]['run_id'], dict(error=f'{NOT_NESTED}: the planner was stopped (an update or a restart)')); out.append(rows[-1]['run_id'])
    return out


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
    rel = parse_check(ck)['verdict'] or ''
    tail = ''
    if log and os.path.exists(log):
        tail = ' | '.join(x.strip() for x in open(log, encoding='utf-8', errors='replace').read().splitlines()[-6:] if x.strip())[-600:]
    if rc != 0 or not os.path.exists(xl):
        return 'failed', f'build stopped (exit {rc}): {tail}', rel
    if not rel:
        return 'release_failed', f'the release check gave no verdict: {tail}', ''
    if not release_ok(rel):
        return 'release_failed', rel, rel
    if preview_sched and _sha(preview_sched) and not _same_days(preview_sched, own_sched):
        return 'release_failed', 'the nested plan is not scheduled like its preview (same inputs must give the same days)', rel
    return 'done', '', rel


_ACCEPT_LOCK = threading.Lock()      # one accept at a time: a retry that comes while the first still runs waits for it
ACCEPTED_JSON = 'accepted.json'      # in the plan folder: who asked (request_id) and what the accept recorded


def accept_plan(cfg, rel, conn, request_id=None):
    """Beda accepts a plan as the one being cut: its units become open demand and the backlog it took is settled.
    An app plan (scheduler, auto) whose release check is OK, with or without nesting (#429, ADR 0046: the plan first, the
    nesting after it, linked to it by nest_of). One accepted record per plan.
    request_id (the Idempotency-Key Production Control sends, audit DEBT-22): the same request sent again, after its
    answer was lost to a timeout, gets the first answer back with already=True; any other second accept is refused."""
    rid = (request_id or '').strip()[:100] or None
    with _ACCEPT_LOCK:
        return _accept_plan(cfg, rel, conn, rid)


def _accept_plan(cfg, rel, conn, rid):
    from . import backlog
    from .db import _atomic_write
    xl = plan_file(cfg, rel)
    folder = os.path.dirname(xl)
    p = _folder_json(folder, 'app_run_params.json')
    if p is None:
        raise ValueError('Only a plan built by the app can be accepted')
    done = os.path.join(folder, ACCEPTED_JSON)
    if rid and os.path.exists(done) and backlog.is_accepted(conn, p['run_id']):
        try:
            with open(done, encoding='utf-8') as f:
                was = json.load(f)
        except (OSError, ValueError):
            was = {}
        if was.get('request_id') == rid and was.get('plan_id') == p['run_id'] and isinstance(was.get('result'), dict):
            return dict(was['result'], already=True)
    src, week = _accept_guards(xl, folder, p)
    # PLN-1 (ADR 0030): another accepted plan of the same week (a second preview, or D082 another day range of the same
    # preview), or a backlog that changed since the build, is refused in the accept's own transaction
    from . import plan_change
    with backlog.Tx(conn):
        told = plan_change.sync(cfg, conn, _whole_of(p.get('replan')), backlog_as_of(p))         # what Today recorded as cut, kept with the accept
        res = backlog.after_release(conn, p['run_id'], folder, src, check=True, week=week, future=_futures_of(cfg, conn, p),
                                    replan=_replan_ctx(cfg, conn, p.get('replan'), told))
    try:            # #429: nestings made before the accept (the accept is committed: a failure here is told, not raised)
        res['pieces'] += link_nests(cfg, p['run_id'], conn)
    except Exception as e:
        res['pieces_error'] = f'its nesting\'s pieces cut ahead are not recorded: {e}'
    try:            # the accept is recorded; this note only lets the same request be answered again
        _atomic_write(done, json.dumps(dict(request_id=rid, plan_id=p['run_id'], result=res, at=dt.datetime.now().isoformat(timespec='seconds')),
                                       ensure_ascii=False).encode('utf-8'))
    except OSError as e:
        print('accepted.json not written:', e)
    return res


def _fixed_split(p):
    """a plan folder's parameters say it was built by the fixed split per day (removed, ADR 0073); no mode = the scheduler"""
    return (p.get('mode') or 'auto') != 'auto'


def _accept_guards(xl, folder, p):
    """the plan's own reasons it cannot be accepted (ValueError) -> (its source = demand file / week sheet, the same when
    the week sheet is known else None)"""
    if _fixed_split(p):
        raise ValueError('Only a plan built by the scheduler (auto) can be accepted')
    if is_cancelled(folder):        # stopped in its last moment, its Excel and its RELEASE OK can be there
        raise ValueError('This build was stopped before it was finished, so it is no plan. Build it again')
    if _whole_of(p.get('replan')) and dt.date.today().isoformat() > p['start_date']:       # D253: the plan it takes over went on meanwhile
        raise ValueError(f"This plan takes plan {p['replan']['of']} over from {p['start_date']}, and that day is over: what was cut since is not in it. Work the change out again")
    m = re.fullmatch(r'Cutting_Plan_TX_(.+)\.xlsx', os.path.basename(xl))
    ck = os.path.join(folder, f'{m.group(1)}_release_check.txt') if m else ''
    rel_line = parse_check(ck)['verdict'] or ''
    if not release_ok(rel_line):
        raise ValueError(f'The release check is not OK ({rel_line or "no check"})')
    # D184: a build of later days of the week without the days before them: the pieces those days cut for its units are in no
    # file (cut_on_earlier_day.csv of the build), so cutting from it alone would leave the units short
    early = read_csv(os.path.join(folder, 'cut_on_earlier_day.csv'))[1]
    if early:
        n = sum(int(float(r.get('qty') or 0)) for r in early); ds = ', '.join(sorted({r.get('cut_day') or '' for r in early}))
        raise ValueError(f'This plan is cut out of the week plan without its earlier days: {n} pieces of its units are cut on {ds} in the week plan '
                         '(pull-ahead) and are in no file. Generate nesting from the first day of the week up to these days, and accept that plan')
    sheet = _week_sheet(folder, p)
    src = (p.get('demand') or '') + (f' / {sheet}' if sheet else '')
    if p.get('nest_of'):    # #429: a nesting made on a plan is never accepted itself: the plan is, its nesting is linked to it
        raise ValueError(f"This is the nesting of plan {p['nest_of']}: accept that plan (Accept plan on it); its open units, actual "
                         'cuts and pieces cut ahead are recorded there')
    return src, (src if sheet else None)


def nests_of(cfg, run_id):
    """#429: the done nesting builds of plan run_id (Generate nesting on it), oldest first -> [(run id, folder, [ISO days])].
    A nested plan is never nested again (_built_params), so the plan itself has no pieces of its own to keep."""
    out = []
    for r in read_csv(RUNS_CSV)[1]:
        if r.get('status') != 'done' or r.get('nesting') != 'yes' or not r.get('folder'): continue
        folder = os.path.join(cfg['library_root'], r['folder'])
        if (_folder_json(folder, 'app_run_params.json') or {}).get('nest_of') == run_id:
            out.append((r['run_id'], folder, [d for _, d in built_days(folder)]))
    return sorted(out, key=lambda x: x[0])


def link_nests(cfg, run_id, conn=None):
    """#429 (ADR 0046): an accepted plan's done nestings -> its pieces cut ahead (backlog.record_nest_pieces). Nothing when the
    plan is not accepted (its accept links them). -> pieces rows recorded"""
    from . import backlog, db
    c = conn or db.connect()
    try:
        if conn is None: db.migrate(c)
        if not backlog.is_accepted(c, run_id): return 0
        if backlog.taken_by_later(c, run_id):
            raise ValueError(f'a later plan already took the backlog of plan {run_id}: its pieces cut ahead stay as they were')
        return backlog.record_nest_pieces(c, run_id, nests_of(cfg, run_id))
    finally:
        if conn is None: c.close()


def accept_check(cfg, rel, conn):
    """would an accept of this plan go through now? -> {ok, reason}: the accept's own checks, read only (the approval card
    of Production Control asks before it offers the accept; the accept checks again)"""
    from . import backlog
    try:
        xl = plan_file(cfg, rel); folder = os.path.dirname(xl)
        p = _folder_json(folder, 'app_run_params.json')
        if p is None:
            raise ValueError('Only a plan built by the app can be accepted')
        week = _accept_guards(xl, folder, p)[1]
        if backlog.is_accepted(conn, p['run_id']):
            raise ValueError('This plan is already accepted')
        with _cuts_read(cfg, conn, p.get('replan'), backlog_as_of(p)) as told:
            why = backlog.accept_refusal(conn, p['run_id'], folder, week, _futures_of(cfg, conn, p), _replan_ctx(cfg, conn, p.get('replan'), told))
    except (ValueError, KeyError, OSError) as e:      # a plan folder it cannot read is a reason too, never a 500
        why = str(e) if isinstance(e, ValueError) else f'The plan cannot be read ({e})'
    return dict(ok=not why, reason=why or None)


def _week_sheet(folder, p):
    """the week sheet a build read: the one picked, else the newest the scheduler took (sched_params.json, D069)"""
    return p.get('sheet') or (_folder_json(folder, 'sched_params.json') or {}).get('weekly_sheet')


def _accepted(cfg, rel, conn):
    """(plan folder, run id) of an app plan, from its Excel path. #429: the nesting of an accepted plan answers for that plan
    (its folder and id: one record of open units and actual cuts)."""
    from . import backlog
    xl = plan_file(cfg, rel)
    p = _folder_json(os.path.dirname(xl), 'app_run_params.json')
    if p is None:
        raise ValueError('Only a plan built by the app has actual cuts')
    if p.get('nest_of') and p.get('snapshot_from') and backlog.is_accepted(conn, p['nest_of']):
        return os.path.join(cfg['library_root'], p['snapshot_from']), p['nest_of']
    return os.path.dirname(xl), p['run_id']


def excel_of_run(cfg, run_id):
    """the plan Excel (relative to library_root) of an app run: from app_runs.csv, else from the plan folders'
    app_run_params.json (a builds row may be gone). None when the plan is not there any more"""
    for r in read_csv(RUNS_CSV)[1]:
        if r.get('run_id') == run_id and r.get('excel') and os.path.exists(os.path.join(cfg['library_root'], r['excel'])):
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


def plan_actuals(cfg, rel, conn):
    """the Actual cuts table of an accepted plan (empty rows = not accepted)"""
    from . import backlog
    folder, rid = _accepted(cfg, rel, conn)
    out = backlog.actuals(conn, rid, folder)
    out['accepted'] = bool(out['rows'])
    rp = conn.execute('SELECT plan_id, kept_until FROM plan_replans WHERE replaced_by=?', (rid,)).fetchone()
    if rp:      # ADR 0072: Production Control brings a re-plan onto the machines from the day after the one that plan keeps
        out['replan'] = dict(of=rp[0], kept_until=rp[1])
    return out


def save_actuals(cfg, rel, cuts, conn, seen, by='Beda'):
    """seen = the mark plan_actuals gave the screen (backlog.set_actuals). now = the
    records after it, for the screen to go on with"""
    from . import backlog
    _, rid = _accepted(cfg, rel, conn)
    return dict(backlog.set_actuals(conn, rid, cuts or [], by, seen), now=plan_actuals(cfg, rel, conn))


def nest_existing(cfg, rel, db_conn=None, nest_vals=None, days=None, by=None, may_set=False, cut_ok=False):
    """Beda 03-12 two-step flow: the plan is built first without nesting (scheduler only, fast); 'Generate nesting'
    builds the same plan again with nesting, from the same inputs (app_run_params.json). Same inputs = same days.
    It is a full rebuild with NEST=1 (the one build: there is no nesting-only script). days (D082) = ISO dates of the plan to
    nest (default: every day the preview built). D184: each of them is that day of the preview's plan (the week): it takes
    pieces of any later day of the week and has lost what the earlier days take, nested or not. by = a token's name: its
    nesting saves no settings (but with may_set), so a plan that holds other ones than those in force is nested on the screen.
    cut_ok: a day with sheets recorded as cut (page Today) is nested again on purpose; without it that is refused."""
    xl = plan_file(cfg, rel)
    folder = os.path.dirname(xl); p = _built_params(folder)
    if db_conn is not None:              # #429: an accepted plan is nested while it is cut, not once the next plan took its backlog
        from . import backlog
        if backlog.taken_by_later(db_conn, p['run_id']):
            raise ValueError('A later plan already took the backlog of this plan: it is cut, there is nothing left to nest')
        if not cut_ok:
            from . import today
            today.before_nest(db_conn, p['run_id'], days)
    own = nest_vals or p.get('nest_vals')
    if by and own and not may_set:
        from . import nest_settings
        now = nest_settings.read(cfg)['values']
        if any(now.get(k) != v for k, v in own.items()):
            raise ValueError('This plan has nesting settings of its own, other than those in force: generate its nesting on the planner\'s own page')
        own = None
    return _rebuild(cfg, folder, p, True, by=by, nest_vals=own, db_conn=db_conn,
                    build_days=_nest_days(folder, p.get('build_days'), days),
                    batch_picks=p.get('batch_picks'), nest_of=p['run_id'])


def _built_params(folder):
    """app_run_params.json of a preview build that can be built again (Generate nesting, D211 new batch sizes)"""
    p = _folder_json(folder, 'app_run_params.json')
    if p is None:
        raise ValueError('This plan was not built by the app, so its inputs are unknown')
    if is_cancelled(folder):
        raise ValueError('This build was stopped before it was finished; build the plan again from New plan')
    if p.get('nesting'):
        raise ValueError('This plan already has nesting')
    if not p.get('demand_id'):
        raise ValueError('This plan was built before the two-step flow; build it again from New plan')
    if _fixed_split(p) or p.get('plan_method') not in PLAN_METHODS:      # ADR 0073
        raise ValueError('This plan was built in a way that was removed (a fixed split per day, or a plan method other than '
                         'Batch by model, Fit the nesting and Manual); build it again from New plan')
    return p


def _rebuild(cfg, folder, p, nesting, **over):
    """the plan of `folder` built again from its own inputs (p = its app_run_params.json, the same backlog and pinned
    scheduler), with nesting or not; `over` = the start() arguments that change (demand_id and start_date too)"""
    kw = dict(tracker_id=p.get('tracker'), scenario=p.get('scenario'), nest_vals=p.get('nest_vals'),
              lead_days=p.get('lead_days', 4), sheet=p.get('sheet'), per_day_units=p.get('per_day_units'), snapshot_from=folder,
              plan_method=p.get('plan_method'), manual_days=p.get('manual_days'),
              build_days=p.get('build_days'), fit=p.get('fit'), replan=p.get('replan'))
    kw.update(over)
    return start(cfg, kw.pop('demand_id', p['demand_id']), kw.pop('start_date', p['start_date']),
                 p.get('priority_first') or [], nesting, **kw)


# ---------------- ADR 0072 a re-plan of an accepted plan ----------------
def replan_check(cfg, rel, conn, today=None):
    """ADR 0072: can the accepted plan of this path be re-planned now? -> dict(ok, reason, offer = it is an accepted plan
    of the method Fit the nesting (the action is its own), plan, frozen_day = the day it keeps (its first day still to
    come), first_day = the re-plan's first day (the working day after it), units = what the re-plan would take by the
    cuts last read; replaced_by / kept_until when an accepted re-plan took its later days over). Read only; replan_plan
    checks again."""
    from . import backlog
    folder, rid = _accepted(cfg, rel, conn)
    acc = backlog.is_accepted(conn, rid); fit = (_folder_json(folder, 'app_run_params.json') or {}).get('plan_method') == FIT_METHOD
    by = conn.execute('SELECT replaced_by, kept_until FROM plan_replans WHERE plan_id=?', (rid,)).fetchone()
    day = backlog.frozen_day(folder, today or dt.date.today())
    why = ('Only an accepted plan is planned again: accept it first' if not acc else
           'Only a plan of the method Fit the nesting is planned again' if not fit else
           f'Plan {by[0]} already planned this plan again: re-plan that one' if by else
           'A later plan already took units of this plan: re-plan that one' if backlog.taken_by_later(conn, rid) else
           'This plan has no day still to come: build a new plan' if day is None else None)
    out = dict(ok=not why, reason=why, offer=acc and fit, plan=rid, frozen_day=None, first_day=None, units=None)
    if by:
        out.update(replaced_by=by[0], kept_until=by[1])
    if not why:
        rp = dict(of=rid, frozen=day.isoformat())
        chain = backlog.replan_chain(conn, rid); units = dict.fromkeys(ASSY, 0)
        for b in backlog.open_rows(conn, None, futures(cfg, conn, today, rp)):
            if b['plan_id'] in chain: units[b['assy']] += b['open_units']
        out.update(frozen_day=rp['frozen'], first_day=work_days(day + dt.timedelta(days=1), 1)[0].isoformat(), units=units)
    return out


def replan_plan(cfg, rel, conn, by=None, cut_ok=False):
    """ADR 0072 "Re-plan from recorded production" on an accepted Fit-the-nesting plan: a new plan of its own inputs
    (demand file and week sheet, method and settings; the machines as they are now) from the working day after the
    day it keeps, of the units it has not cut and does not keep (start: the cuts are read first). No nesting: it is a
    plan like any other (Accept, then Generate nesting)."""
    chk = replan_check(cfg, rel, conn)
    if not chk['ok']:
        raise ValueError(chk['reason'])
    folder, rid = _accepted(cfg, rel, conn)
    if not cut_ok:
        from . import today
        today.before_replan(conn, rid, chk['frozen_day'])
    p = _folder_json(folder, 'app_run_params.json')
    try:
        did = os.path.basename(_demand_path(p.get('demand_id') or ''))
    except FileNotFoundError:        # the upload was deleted: the plan's own copy of it
        with open(os.path.join(folder, 'input', p['demand']), 'rb') as f:
            did = save_upload(p['demand'], f.read())
    days = p.get('build_days') if (p.get('build_days') or {}).get('mode') == 'all' else None      # a range of days is the plan's own
    return _rebuild(cfg, folder, p, False, snapshot_from=None, demand_id=did, start_date=chk['first_day'], db_conn=conn, build_days=days,
                    sheet=_week_sheet(folder, p), by=by, replan=dict(of=rid, frozen=chk['frozen_day']))


def _line_days(folder, after=None):
    """{(model, so, mo, assy): {ISO day: units}} of a plan's workshop file on the days after `after` (ISO; None = all),
    with the units it leaves past its week (overflow.csv) under ''"""
    out = {}
    for r in read_csv(os.path.join(folder, 'demand_days.csv'))[1]:
        if after is None or r['date'] > after:
            d = out.setdefault((r['model'], r['so'], r['mo'], r['assy']), {}); d[r['date']] = d.get(r['date'], 0) + int(float(r['units'] or 0))
    for r in read_csv(os.path.join(folder, 'overflow.csv'))[1]:
        d = out.setdefault((r['model'], r['so'], r['mo'], r['assy']), {}); d[''] = d.get('', 0) + int(float(r['units'] or 0))
    return out


def _day_label(iso):
    """an ISO day as the plans name their days ('14-Dec Mon'); '' = the units a plan leaves past its week"""
    return dt.date.fromisoformat(iso).strftime('%d-%b %a') if iso else 'Past the week'


def replan_moved(old, new, frozen):
    """ADR 0072 decision 8: what a re-plan (folder `new`) moved against the accepted plan (folder `old`) on its days after
    the frozen one -> dict(days = per day the units before / after per assembly (date '' = past the week), lines = the
    lines whose days or units changed (before / after = [{date, day, units}]; change: more = units the accepted plan had
    not cut, fewer = units cut ahead, else sooner / later by the day the line ends, days = other days with the same end;
    ends: sooner / later / same = the day the line ends, whatever its units; the lines that end later first, then by
    change in that order), totals (sooner / later = the lines by `ends`: every changed line counts, a line with more or
    fewer units too))."""
    A, B = _line_days(old, frozen), _line_days(new)
    days = {}
    for side, plan in (('before', A), ('after', B)):
        for k, ds in plan.items():
            for d, n in ds.items():
                x = days.setdefault(d, dict(date=d, day=_day_label(d), before={a: 0 for a in ASSY}, after={a: 0 for a in ASSY}))
                x[side][k[3]] = x[side].get(k[3], 0) + n
    end = lambda ds: max((d or '9999' for d, n in ds.items() if n), default='')      # past the week ends last
    cut = lambda ds: [dict(date=d, day=_day_label(d), units=n) for d, n in sorted(ds.items(), key=lambda x: x[0] or '9999')]
    lines, tot = [], dict(lines=0, sooner=0, later=0, more_units=0, fewer_units=0)
    for k in sorted({*A, *B}):
        a, b = A.get(k, {}), B.get(k, {})
        if a == b:
            continue
        ua, ub = sum(a.values()), sum(b.values())
        ends = 'sooner' if end(b) < end(a) else 'later' if end(b) > end(a) else 'same'
        change = 'more' if ub > ua else 'fewer' if ub < ua else 'days' if ends == 'same' else ends
        lines.append(dict(model=k[0], so=k[1], mo=k[2], assy=k[3], units_before=ua, units_after=ub, change=change, ends=ends,
                          before=cut(a), after=cut(b)))
        tot['lines'] += 1; tot['more_units'] += max(0, ub - ua); tot['fewer_units'] += max(0, ua - ub)
        if ends != 'same': tot[ends] += 1
    lines.sort(key=lambda x: -1 if x['ends'] == 'later' else ('more', 'fewer', 'sooner', 'days').index(x['change']))      # stable: by line inside
    return dict(days=sorted(days.values(), key=lambda x: x['date'] or '9999'), lines=lines, totals=tot)


def _is_accepted(conn, rid):
    from . import backlog
    return backlog.is_accepted(conn, rid)


def plan_replan(cfg, rel, conn, today=None):
    """ADR 0072 the re-plan side of a plan page -> replan_check (can it be planned again, on `today`, else today), with
    - replaced_by / replaced_by_path / kept_until when an accepted re-plan took its later days over;
    - of = dict(plan, path, frozen_day, first_day, moved = replan_moved, None while that plan is gone) when the plan is
      itself a re-plan (or the nesting of one: what moved is read from the re-plan itself, since a nesting made for some
      of its days holds only those days), else None."""
    here = os.path.dirname(plan_file(cfg, rel))
    p = _folder_json(here, 'app_run_params.json') or {}
    if p.get('nest_of') and p.get('snapshot_from'):
        here = os.path.join(cfg['library_root'], p['snapshot_from'])
    chg = p.get('change_of') or (_folder_json(here, 'app_run_params.json') or {}).get('change_of')         # D253: a nesting says what the plan it was made on changes
    try:
        out = replan_check(cfg, rel, conn, today)
    except ValueError as e:         # not a plan of the app
        return dict(ok=False, reason=str(e), offer=False, of=None, change=chg)
    out['change'] = dict(chg, accept_by=p['start_date'] if _whole_of(p.get('replan')) and not any(_is_accepted(conn, r) for r in (p['run_id'], p.get('nest_of')) if r) else None) if chg else None
    if out.get('replaced_by'):
        out['replaced_by_path'] = excel_of_run(cfg, out['replaced_by'])
    rp = p.get('replan'); xl = excel_of_run(cfg, rp['of']) if rp else None
    out['of'] = rp and dict(plan=rp['of'], path=xl, frozen_day=rp['frozen'], first_day=p.get('start_date'),
                            moved=replan_moved(os.path.dirname(os.path.join(cfg['library_root'], xl)), here, rp['frozen']) if xl else None)
    return out


# ---------------- D211 batch per model ----------------
def _batch_env(folder):
    """the env of an engine process on a plan folder: its batch size per model (batch_k.json, D211) and those a person picked
    (batch_picks.json: only a pick holds against the best way of a block, R12), when it has them"""
    files = {'NEST_BATCH_K': 'batch_k.json', 'NEST_BATCH_PICKS': 'batch_picks.json'}
    return {k: open(os.path.join(folder, f), encoding='utf-8').read() for k, f in files.items() if os.path.exists(os.path.join(folder, f))}


def _batch_setup(folder, snapshot_from, picks):
    """D211: a new build of a plan (Generate nesting, new batch picks) reuses its batch study (same inputs); a plan made
    before D211 (no study) is built again without batches, as it was. picks {model: K} -> batch_picks.json. -> env."""
    if picks: json.dump({str(m): int(k) for m, k in picks.items()}, open(os.path.join(folder, 'batch_picks.json'), 'w', encoding='utf-8', newline='\n'), sort_keys=True)
    if not snapshot_from: return {}
    f = os.path.join(snapshot_from, 'batch_study.json')
    if not os.path.exists(f): return {'BATCH_STUDY': '0'}
    shutil.copy(f, os.path.join(folder, 'batch_study.json'))
    return {}


def plan_batch(cfg, rel):
    """D211 the plan's batch study: per model the options of K (sheets, utilization, scrap, programs), the best K, Beda's
    pick and the K the plan was built with; what the scheduler could not put on one day."""
    folder = os.path.dirname(plan_file(cfg, rel))
    st = _folder_json(folder, 'batch_study.json')
    if st is None: return dict(available=False)
    picks, used = _folder_json(folder, 'batch_picks.json') or {}, _folder_json(folder, 'batch_k.json') or {}
    rep = (_schedule_report(folder) or {}).get('batch') or {}
    nob = lambda o: {k: v for k, v in o.items() if k != 'blocks'}
    models = [dict(model=m, units=r['units'], best_k=r['best_k'], picked=picks.get(m), used_k=used.get(m),
                   options=[nob(o) for o in r['options']], today=nob(r['today'])) for m, r in st.items()]
    return dict(available=True, models=models, split=rep.get('split') or [],
                nested=bool((_folder_json(folder, 'app_run_params.json') or {}).get('nesting')))


def rebatch(cfg, rel, picks, by=None):
    """D211: Beda's batch sizes {model: K} (0 / empty = back to the best K) -> the same plan built again (no nesting) with
    them: same demand, days, method and backlog; the new plan is a new folder, as every build."""
    folder = os.path.dirname(plan_file(cfg, rel))
    st = _folder_json(folder, 'batch_study.json')
    if st is None: raise ValueError('This plan has no batch study; build it again from New plan')
    p = _built_params(folder)
    clean = {}
    for m, k in (picks or {}).items():
        if m not in st: raise ValueError(f'{m} is not a model of this plan')
        try: k = int(k)
        except (TypeError, ValueError): raise ValueError(f'{m}: the batch size must be a whole number')
        top = min(int(st[m]['units']), 30)                  # Beda may type any K (D211); a batch above 30 cannot be one day
        if k < 0 or k > top: raise ValueError(f'{m}: the batch size must be 1 to {top} (0 = the best)')
        if k: clean[m] = k
    return _rebuild(cfg, folder, p, False, build_days=_nest_days(folder, p.get('build_days'), None), batch_picks=clean, by=by)


def _plan_is_all(folder, pv):
    """D184: is the preview's plan the whole quantity (days after the week end too)? Its build days say so (mode / plan 'all'),
    or its schedule report does (plan_all: chosen days after the week end made the plan every scheduled day)."""
    return 'all' in (pv.get('mode'), pv.get('plan')) or bool((_schedule_report(folder) or {}).get('plan_all'))


def _nest_days(folder, preview_days, days):
    """D082 build days of a Generate nesting: the chosen dates, else every day the preview built. D184: they stay days of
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
                           env=engine_env(folder), creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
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
    preview again on the plan's own inputs (_run/plan/L_rates.pkl + sched.json, the build's env) and take
    over only the rectangles, when every sheet is the same as before (~20 s, one at a time)."""
    from .db import _atomic_write
    folder = os.path.dirname(plan_file(cfg, rel)); f = os.path.join(folder, 'nest_preview.json')
    if not os.path.exists(f):
        raise ValueError('This plan has no rough nesting preview')
    with open(f, encoding='utf-8') as fh:
        old = json.load(fh)
    if old.get('pictures'):
        return dict(redrawn=False)
    if removed_nest_method(old.get('method')):            # ADR 0073: the sheets of a removed method cannot be drawn again
        raise ValueError('This preview was nested with a method that was removed; build the plan again to see the sheets')
    pl, ok = _preview_inputs(folder)
    if not ok:
        raise ValueError('The plan inputs are not kept; build the plan again to see the sheets')
    if not _REDRAW.acquire(blocking=False):
        raise RuntimeError('Another sheet drawing is running; try again in a minute')
    tmp = f + '.redraw.tmp'
    try:
        script = os.path.join(cfg['engine_dir'], 'plan_build', 'plan', 'nest_preview.py')
        try:
            cmd, kw = background([cfg['python'], script, os.path.join(pl, 'L_rates.pkl'), os.path.join(pl, 'sched.json'), tmp])
            r = subprocess.run(cmd, cwd=pl, capture_output=True, text=True, timeout=900,
                               env=engine_env(folder, CL_ROOT=cfg['library_root'], **_batch_env(folder)), **kw)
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


def plan_fit(cfg, rel):
    """ADR 0067 a Fit-the-nesting plan as the operator will meet it: per day the rule's sheets, the units brought
    forward, the rough preview's expected sheets / use / programs / change time and the days that would nest badly
    (the engine's own reading, scheduler/fit_nesting.day_check). available False = a plan of another method."""
    folder = os.path.dirname(plan_file(cfg, rel))
    r = _schedule_report(folder)
    if not r or not r.get('fit'):
        return dict(available=False)
    out = _fit(cfg).day_check(r, _folder_json(folder, 'nest_preview.json'))
    out['available'] = True
    return out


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
        out['can_draw'] = not removed_nest_method(out.get('method')) and _preview_inputs(os.path.dirname(xl))[1]
    return out
