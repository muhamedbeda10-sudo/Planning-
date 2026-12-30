# Scheduler entry for the demand-file runner (run_thu.py calls "make_demand.py rates" then "make_demand.py").
# Copied by the app into a plan folder <CL>/90_Plans/<plan>/ next to run_thu.py; reads sched_params.json
# from that folder and writes the plan: _run/plan/sched.json, sets_plan.csv, demand_days.csv, demand_all.csv, overflow.csv,
# late.csv and schedule_report.json (the score's measures, KPIs per day, late units).
# D074 (D035 same inputs = same plan): the scheduler code is PINNED in the plan folder (_scheduler/, copied from
# 99_Scripts/tx/scheduler on the folder's first run), so a later code change cannot change a re-run of this folder; the
# code + input hashes are written to schedule_report.json 'inputs' (fingerprint) for every run.
import glob, hashlib, json, os, shutil, sys
HERE = os.path.dirname(os.path.abspath(__file__)); CL = os.path.normpath(os.path.join(HERE, '..', '..'))
PIN = os.path.join(HERE, '_scheduler')
if not os.path.isdir(PIN):
    os.makedirs(PIN)
    for f in sorted(glob.glob(os.path.join((os.environ.get('ATC_ENGINE') or os.path.join(CL, '99_Scripts', 'tx')), 'scheduler', '*.py'))): shutil.copy(f, PIN)
sys.path.insert(0, PIN)
import pandas as pd
import scheduler as S


def _h(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()[:16] if p and os.path.exists(p) else None


def inputs_fingerprint(P, runplan):
    """every file the schedule depends on -> sha256[:16]; 'fingerprint' = hash of the whole list."""
    files = {os.path.relpath(f, HERE): f for f in sorted(glob.glob(os.path.join(PIN, '*.py')))}
    files['make_demand.py'] = os.path.abspath(__file__); files['sched_params.json'] = os.path.join(HERE, 'sched_params.json')
    for k in ('weekly_plan_file', 'demand_file', 'tracker_file'):
        if P.get(k): files[P[k]] = os.path.join(HERE, P[k])
    files['10_TX_Library/tx_models.csv'] = os.path.join(CL, '10_TX_Library', 'tx_models.csv')
    files['10_TX_Library/tx_cut_parts.csv'] = os.path.join(CL, '10_TX_Library', 'tx_cut_parts.csv')      # ADR 0053: the parts list the build reads
    files['plan_build/plan/sched.json (MO lookup)'] = os.path.join((os.environ.get('ATC_ENGINE') or os.path.join(CL, '99_Scripts', 'tx')), 'plan_build', 'plan', 'sched.json')
    files['_run/plan/L.pkl (rates)'] = os.path.join(runplan, 'L.pkl')
    files['_run/plan/cut_ahead.json'] = os.path.join(runplan, 'cut_ahead.json')
    files['batch_k.json'] = os.path.join(HERE, 'batch_k.json')           # D211: the batch size per model (run_thu.py)
    files['backlog_in.csv'] = os.path.join(HERE, 'backlog_in.csv'); files['backlog_pieces_in.csv'] = os.path.join(HERE, 'backlog_pieces_in.csv')
    h = {k: _h(v) for k, v in files.items()}
    h['fingerprint'] = hashlib.sha256(json.dumps(h, sort_keys=True).encode()).hexdigest()[:16]
    return h


BUILD_DAY_MODES = ('week', 'all', 'first', 'dates')


def build_days_of(P):
    """D082 the days a build makes, from sched_params 'build_days': {'mode': 'week'} (default: the plan week, D075) |
    {'mode': 'all'} (every scheduled day, the overflow too) | {'mode': 'first', 'n': N} (the first N working days of
    the week) | {'mode': 'dates', 'dates': ['YYYY-MM-DD', ...]} (chosen days). The schedule itself is always solved for
    the whole demand, so a range build has the same days and units as the full plan (same inputs = same plan).
    'plan': 'all' on chosen days (D184) = they are days of a plan that makes the whole quantity (see plan_days)."""
    BD = dict(P.get('build_days') or {'mode': 'week'})
    m = BD.get('mode') or 'week'
    if m not in BUILD_DAY_MODES: sys.exit(f'build_days mode must be one of {BUILD_DAY_MODES}, got {m!r}')
    if m == 'first':
        n = int(BD.get('n') or 0)
        if n < 1: sys.exit('build_days first: n must be 1 or more')
        return dict(mode=m, n=n)
    if m == 'dates':
        ds = sorted({str(x) for x in BD.get('dates') or []})
        if not ds: sys.exit('build_days dates: no day given')
        return dict(mode=m, dates=ds, **({'plan': 'all'} if BD.get('plan') == 'all' else {}))
    return dict(mode=m)


def workshop_days(rep, DATE, BD):
    """the scheduled days (in order) that go into this build's workshop file"""
    days = list(rep['sched'])
    wk = rep['kpis'].get('week_end')
    inweek = [d for d in days if not wk or DATE[d] <= wk]
    if BD['mode'] == 'all': return days
    if BD['mode'] == 'first': return inweek[:BD['n']]
    if BD['mode'] == 'dates': return [d for d in days if DATE[d] in set(BD['dates'])]
    return inweek


def plan_days(rep, DATE, BD, built):
    """D184 (Beda 04-12): the days of the plan that the built days are days OF. A build of some days is cut out of the plan of
    the week (every scheduled day when the plan makes the whole quantity: mode 'all', or chosen days with 'plan': 'all'), so
    the cut-ahead pieces and the pull-ahead of each built day are those of the week plan, not of the built days alone."""
    plan = workshop_days(rep, DATE, {'mode': 'all' if 'all' in (BD['mode'], BD.get('plan')) else 'week'})
    return plan if set(built) <= set(plan) else list(rep['sched'])


def not_built(rep, DATE, built):
    """overflow.csv: the units scheduled on days this build does not make. They stay open demand of the plan. demand =
    'backlog' / 'this week' after the week end (as the scheduler reports them), 'outside the chosen days' inside it."""
    wk = rep['kpis'].get('week_end')
    lab = {(r['model'], r['so'], r['mo'], r['assy']): r['demand'] for r in rep.get('overflow') or []}
    acc = {}
    for d, units in rep['sched'].items():
        if d in built: continue
        for u in units:
            k = (u['model'], u['so'], u['mo'], u['assy'])
            c = lab.get(k, 'this week') if wk and DATE[d] > wk else 'outside the chosen days'
            acc[k + (c,)] = acc.get(k + (c,), 0) + int(u['units'])
    return [dict(model=m, so=so, mo=mo, assy=a, demand=c, units=n) for (m, so, mo, a, c), n in sorted(acc.items())]


LATE_COLS = ['model', 'so', 'mo', 'assy', 'units', 'due', 'planned', 'days_late']


def late_list(rep, DATE):
    """late.csv: the units the plan cuts after their cutting due (the report's `late`, one entry a unit), the units of one
    line with the same due and the same planned day as one row, in the plan's order; the last row is the total. days_late =
    the report's working days. A unit planned past the week end is late too when its due is before that day."""
    acc = {}
    for r in rep.get('late') or []:              # a scheduler pinned by an older preview names no MO (D035: its own code)
        k = (r['model'], r['so'], r.get('mo') or '', r['assy'], str(r['due']), str(DATE.get(r['day'], r['day'])), int(r['late_days']))
        acc[k] = acc.get(k, 0) + 1
    out = [dict(zip(LATE_COLS, k[:4] + (n,) + k[4:])) for k, n in acc.items()]
    return out + [dict(dict.fromkeys(LATE_COLS, ''), model='TOTAL', units=sum(r['units'] for r in out))]


def main():
    P = json.load(open(os.path.join(HERE, 'sched_params.json'), encoding='utf-8-sig'))
    RUNPLAN = os.path.join(HERE, '_run', 'plan')
    mode = P.get('sched_mode') or 'default'
    WKF = os.path.join(RUNPLAN, 'sched_week.json')            # D184: written below, only for a build of some days of its plan
    if os.path.exists(WKF): os.remove(WKF)                    # never an older pass's file (plan.py reads it when it is there)
    LSF = os.path.join(RUNPLAN, 'laser_split.json')           # #550 (ADR 0070): written below, only for a plan that splits a heavy BoM
    if os.path.exists(LSF): os.remove(LSF)                    # between the lasers; never in the rates pass (whole units, whole groups)
    if mode != 'default': sys.exit(f"sched_mode must be 'default' (the legacy scheduler was removed 10-12), got {mode!r}")
    OLD = os.path.join((os.environ.get('ATC_ENGINE') or os.path.join(CL, '99_Scripts', 'tx')), 'plan_build', 'plan', 'sched.json')
    mo_of = S.mo_lookup(json.load(open(OLD)) if os.path.exists(OLD) else {})
    orders, need, start = S.load_inputs(P, HERE)
    # D076 rolling carry-over: backlog_in.csv (the app's open demand of older plans) is added where the workbook does not
    # list the line + assembly (TN + TC as a pair); different units -> backlog_conflicts.csv, workbook used.
    # backlog_pieces_in.csv -> pieces cut ahead, taken off by plan.py
    import open_demand as OD
    orders, cut_ahead, OD_INFO = OD.backlog(HERE, orders, start)
    os.makedirs(RUNPLAN, exist_ok=True)
    if sys.argv[1:2] == ['rates']: cut_ahead = []           # rates pass: whole units (sheets per unit)
    json.dump(cut_ahead, open(os.path.join(RUNPLAN, 'cut_ahead.json'), 'w', encoding='utf-8', newline='\n'), indent=1)
    print('backlog (D076): rows in', OD_INFO['backlog_rows'], '| added units', OD_INFO['added_units'], '| listed in the workbook (same)',
          OD_INFO['listed_in_workbook_same'], '| conflicts (workbook used)', OD_INFO['conflicts'],
          '| balances cut to the open units (D186)', OD_INFO['balance_trimmed'], '| pieces cut ahead', OD_INFO['cut_ahead_pieces'],
          '| of lines not in this plan', OD_INFO.get('cut_ahead_not_planned', 0))

    if len(sys.argv) > 1 and sys.argv[1] == 'rates':          # pass 1: plan.py gives sheets per unit per block
        S.write_rates(orders, RUNPLAN, mo_of); sys.exit(0)

    rate = S.read_rates(RUNPLAN)
    cap, short = S.scenario_args(P)
    print('tracker:', P.get('tracker_file') or '-', '| cutting due = weekly plan date -', int(P.get('lead_days', S.LEAD_DAYS)), 'days')
    BK = os.path.join(HERE, 'batch_k.json')                       # D211: batch per model, written by run_thu.py (batch_study.py)
    if os.path.exists(BK): P['batch_k'] = json.load(open(BK, encoding='utf-8'))
    CAP = S.capacity_of(P)
    print('day capacity (D074, the only limit): units per assembly', CAP['per_day_units'], '| overrides:', {str(k): v for k, v in sorted(cap.items())} or '-', ('| sheets a day (ADR 0067) ' + str(CAP['fit'].get('sheets_per_day') or 'default') + ', no hours limit') if CAP.get('fit') is not None else '| no sheets / hours limit', '| order (D075):', CAP['week_priority'], '| CB own days:', CAP['cb_own'])
    INP = inputs_fingerprint(P, RUNPLAN)
    # ADR 0056: a What-if's laser down used in the plan (a scheduler pinned by a preview made before it has none)
    laser = S.laser_of(P, RUNPLAN, start) if hasattr(S, 'laser_of') else None
    if laser: print('laser down (ADR 0056):', json.dumps(laser.info()))
    # a scheduler pinned by a preview made before ADR 0073 takes the score's weights as an argument (D035: its own code)
    W = (S.weights_of(P),) if hasattr(S, 'weights_of') else ()
    rep = S.solve(orders, need, rate, start, *W, P.get('priority_first') or [], cap, short, mo_of, lead_days=int(P.get('lead_days', S.LEAD_DAYS)),
                  **({'laser': laser} if laser else {}), **CAP)
    rep['inputs'] = INP
    FITR = rep.get('fit')                   # ADR 0067: a fit_nesting plan's own block (None for every other method)
    if FITR: print('fit_nesting (ADR 0067): sheets a day', FITR['sheets_per_day'], '| units cut ahead', FITR['ahead_units'], '| units over the day limit', FITR['over_units'],
                   '| sets moved later by the sheets limit', FITR['later_sets'], '| days', FITR['days_before'], '->', FITR['days_after'])
    PICKS = (FITR or {}).get('picks')       # ADR 0069: the plan's own inputs on its order lines (None = none), as the build names them
    PICKS = PICKS and dict(orders_first=[S.FN.line_text(x) for x in PICKS['orders_first']], oven_days=[f"{S.FN.line_text(x)} = {x['day']}" for x in PICKS['oven_days']],
                           left_out=[S.FN.line_text(x) for x in PICKS['left_out']], late_units=PICKS['late_units'], late_units_without=PICKS['late_units_without'])
    if PICKS: print("the plan's own inputs (ADR 0069): orders first", PICKS['orders_first'] or '-', '| oven days typed', PICKS['oven_days'] or '-',
                    '| picked, nothing to cut in this plan', PICKS['left_out'] or '-', '| late units', PICKS['late_units'], f"(without them {PICKS['late_units_without']})")
    # Build info (build_xlsx3.py reads _run/plan/capacity.json): the day limits this plan was made with
    json.dump(dict(per_day_units=CAP['per_day_units'], capacity_overrides=[dict(date=str(k), units=v) for k, v in sorted(cap.items())],
                   sched_mode='default', tn_tc_same_day=True, week_priority=CAP['week_priority'], cb_own_days=CAP['cb_own'], sheets_per_day_limit=FITR['sheets_per_day'] if FITR else None, bodor_hours_limit=None, inputs_fingerprint=INP['fingerprint'],
                   week_end=rep['kpis'].get('week_end'), week_capacity=rep['kpis'].get('week_capacity'), overflow_units=rep['kpis'].get('overflow_units'), build_days=build_days_of(P),
                   # ADR 0067: the units a fit_nesting day holds over its day limit on purpose, per day and assembly
                   **({'units_over_limit': {x['day']: x['over'] for x in rep['per_day'] if x.get('over')}} if FITR else {}),
                   **({'plan_picks': PICKS} if PICKS else {})),        # ADR 0069: shown by the release check and the workbook
              open(os.path.join(RUNPLAN, 'capacity.json'), 'w', newline='\n'), indent=1)
    os.makedirs(RUNPLAN, exist_ok=True)
    # audit 03-12 (Beda: overflow stays OUT of the workshop file): the build gets only the days up to the week end; the
    # units scheduled after it are listed in overflow.csv and stay open demand of this plan (backlog after the actual cuts)
    DATE = {x['day']: x['date'] for x in rep['per_day']}
    wk = rep['kpis'].get('week_end')
    BD = build_days_of(P)
    inweek = workshop_days(rep, DATE, BD)       # D082: the days this build makes (default: the whole week)
    if not inweek: sys.exit(f'No scheduled day is in the chosen build days {BD} (week end {wk}): check the days and the week sheet')
    over = not_built(rep, DATE, inweek)
    pd.DataFrame(over, columns=['model', 'so', 'mo', 'assy', 'demand', 'units']).to_csv(
        os.path.join(HERE, 'overflow.csv'), index=False, lineterminator='\n')
    pd.DataFrame(late_list(rep, DATE), columns=LATE_COLS).to_csv(os.path.join(HERE, 'late.csv'), index=False, lineterminator='\n')
    rep['build_days'] = BD
    json.dump({d: rep['sched'][d] for d in inweek}, open(os.path.join(RUNPLAN, 'sched.json'), 'w', newline='\n'), indent=1)
    # ADR 0056: the lasers down per plan day, for the day's laser share in plan.py (no file = every laser up)
    LDF = os.path.join(RUNPLAN, 'laser_down.json')
    if os.path.exists(LDF): os.remove(LDF)
    if laser:
        import laser_down as LD
        json.dump(LD.down_by_day(laser.wins, {k: DATE[k] for k in rep['sched']}), open(LDF, 'w', newline='\n'), indent=1)
    # #550 (ADR 0070): a plan whose method puts whole BoMs on a day has its heavy BoM split between the lasers by units,
    # in plan.py's day share (no file = whole groups on one laser, as every other method)
    splits = getattr(getattr(S, 'FN', None), 'splits_lasers', None)      # a scheduler pinned before #550 has none: whole groups (D035)
    if splits and splits(P.get('plan_method')): json.dump(dict(by='units'), open(LSF, 'w', newline='\n'))
    # D184: a build of some days also gets the schedule of the plan they are days of (sched_week.json): plan.py makes its
    # rows, the nesting walks through it, and only the days of sched.json are written. No file = the build makes its whole plan
    week = plan_days(rep, DATE, BD, inweek)
    if week != inweek: json.dump({d: rep['sched'][d] for d in week}, open(WKF, 'w', newline='\n'), indent=1)
    rep['plan_days'] = week; rep['plan_all'] = len(week) > len(workshop_days(rep, DATE, {'mode': 'week'}))      # the plan goes past the week (core/runner._nest_days)
    SPr = [x for x in rep['sets_plan'] if x['day'] in inweek]
    SP = (pd.DataFrame(SPr).groupby(['model', 'day'], sort=False).sets.sum().reset_index() if SPr
          else pd.DataFrame(columns=['model', 'day', 'sets']))
    for p in (os.path.join(RUNPLAN, 'sets_plan.csv'), os.path.join(HERE, 'sets_plan.csv')):
        SP.to_csv(p, index=False, lineterminator='\n')
    # demand_days.csv: the workshop days with their full date (year change, audit 03-12)
    pd.DataFrame([dict(day=k, date=DATE[k], **u) for k in inweek for u in rep['sched'][k]],
                 columns=['day', 'date', 'model', 'so', 'mo', 'assy', 'units']).to_csv(os.path.join(HERE, 'demand_days.csv'), index=False, lineterminator='\n')
    rep['workshop_days'] = inweek
    pd.DataFrame([dict(model=o['model'], so=o['so'], mo=o.get('mo') or mo_of(o['model'], o['so']), assy=a, open_units=n, source=o['src'],
                       due=str(o.get('due_given') or ''), kind=o.get('kind', ''))
                  for o in orders for a, n in o['open'].items()]).to_csv(os.path.join(HERE, 'demand_all.csv'), index=False, lineterminator='\n')
    if P.get('_weekly_plan'): rep['weekly_plan'] = P['_weekly_plan']        # D068: rows not planned + why
    rep['open_demand'] = OD_INFO                                             # D076 store, backlog, conflicts
    json.dump({k: v for k, v in rep.items() if k != 'sched'}, open(os.path.join(HERE, 'schedule_report.json'), 'w', encoding='utf-8', newline='\n'), indent=1, default=str)
    print('chosen:', rep['seed'], 'score', rep['score'], json.dumps(rep['kpis']))
    k = rep['kpis']
    print('week (D075):', k.get('week_end'), '| working days', k.get('week_working_days'), '| capacity', k.get('week_capacity'),
          '| last day', k.get('last_day'), '| fits' if k.get('fits_in_week') else f"| OVERFLOW units {k.get('overflow_units')} -> overflow.csv")
    print('inputs fingerprint:', INP['fingerprint'], '| schedule:', _h(os.path.join(RUNPLAN, 'sched.json')))
    print('units per assembly per day:', '; '.join(f"{x['day']} " + '/'.join(f"{a}{x['units'][a]}" for a in S.ASSY) + f" complete sets {x['complete_sets']}" for x in rep['per_day']))
    print(pd.DataFrame(rep['sets_plan']).pivot_table(index='model', columns='day', values='sets', aggfunc='sum', sort=False).fillna(0).astype(int).to_string())


if __name__ == '__main__':
    main()
