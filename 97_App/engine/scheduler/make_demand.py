# Scheduler entry for the demand-file runner (run_thu.py calls "make_demand.py rates" then "make_demand.py").
# Copied by the app into a plan folder <CL>/90_Plans/<plan>/ next to run_thu.py + nonest.py; reads sched_params.json
# from that folder and writes what make_demand.py wrote: _run/plan/sched.json, sets_plan.csv, demand_days.csv,
# demand_all.csv, plus schedule_report.json (objectives, KPIs per day, late units).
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
    files['plan_build/P.pkl'] = os.path.join((os.environ.get('ATC_ENGINE') or os.path.join(CL, '99_Scripts', 'tx')), 'plan_build', 'P.pkl')
    files['plan_build/plan/sched.json (MO lookup)'] = os.path.join((os.environ.get('ATC_ENGINE') or os.path.join(CL, '99_Scripts', 'tx')), 'plan_build', 'plan', 'sched.json')
    files['_run/plan/L.pkl (rates)'] = os.path.join(runplan, 'L.pkl')
    files['_run/plan/cut_ahead.json'] = os.path.join(runplan, 'cut_ahead.json')
    files['backlog_in.csv'] = os.path.join(HERE, 'backlog_in.csv'); files['backlog_pieces_in.csv'] = os.path.join(HERE, 'backlog_pieces_in.csv')
    h = {k: _h(v) for k, v in files.items()}
    h['fingerprint'] = hashlib.sha256(json.dumps(h, sort_keys=True).encode()).hexdigest()[:16]
    return h

def legacy_main(P, RUNPLAN):
    """sched_mode = legacy: the D065 scheduler of 02-12 (scheduler_legacy.py) and the outputs its make_demand.py wrote,
    unchanged (90 issued sheets per day, no units limit, no TN + TC pairing, no week horizon / overflow, no backlog files).
    Reproduces plans built with it (pLAN1 fixD067). capacity.json tells plan / nesting / release check the mode."""
    import scheduler_legacy as SL
    OLD = os.path.join((os.environ.get('ATC_ENGINE') or os.path.join(CL, '99_Scripts', 'tx')), 'plan_build', 'plan', 'sched.json')
    mo_of = SL.mo_lookup(json.load(open(OLD)) if os.path.exists(OLD) else {})
    orders, need, start = (S if P.get('weekly_plan_file') else SL).load_inputs(P, HERE)   # weekly plan input: new reader
    os.makedirs(RUNPLAN, exist_ok=True)
    json.dump([], open(os.path.join(RUNPLAN, 'cut_ahead.json'), 'w', encoding='utf-8', newline='\n'))
    json.dump(dict(sched_mode='legacy', day_sheets=SL.DAY_SHEETS, bodor_hours_limit=22, per_day_units=None, tn_tc_same_day=False),
              open(os.path.join(RUNPLAN, 'capacity.json'), 'w', newline='\n'), indent=1)
    if len(sys.argv) > 1 and sys.argv[1] == 'rates':
        SL.write_rates(orders, RUNPLAN, mo_of); sys.exit(0)
    rate = SL.read_rates(RUNPLAN)
    cap, short = SL.scenario_args(P)
    W = SL.weights_of(P)
    print('LEGACY scheduler (sched_mode = legacy) | weights (delivery, sets, sheets):', W, '| day capacity:', SL.DAY_SHEETS, 'sheets',
          '| tracker:', P.get('tracker_file') or '-', '| cutting due = weekly plan date -', int(P.get('lead_days', SL.LEAD_DAYS)), 'days')
    rep = SL.solve(orders, need, rate, start, W, P.get('priority_first') or [], cap, short, mo_of, lead_days=int(P.get('lead_days', SL.LEAD_DAYS)))
    json.dump(rep['sched'], open(os.path.join(RUNPLAN, 'sched.json'), 'w', newline='\n'), indent=1)
    SP = pd.DataFrame(rep['sets_plan']).groupby(['model', 'day'], sort=False).sets.sum().reset_index()
    for p in (os.path.join(RUNPLAN, 'sets_plan.csv'), os.path.join(HERE, 'sets_plan.csv')):
        SP.to_csv(p, index=False, lineterminator='\n')
    pd.DataFrame([dict(day=k, **u) for k, v in rep['sched'].items() for u in v]).to_csv(os.path.join(HERE, 'demand_days.csv'), index=False, lineterminator='\n')
    pd.DataFrame([dict(model=o['model'], so=o['so'], mo=mo_of(o['model'], o['so']), assy=a, open_units=n, source=o['src'])
                  for o in orders for a, n in o['open'].items()]).to_csv(os.path.join(HERE, 'demand_all.csv'), index=False, lineterminator='\n')
    rep['inputs'] = inputs_fingerprint(P, RUNPLAN); rep['sched_mode'] = 'legacy'
    json.dump({k: v for k, v in rep.items() if k != 'sched'}, open(os.path.join(HERE, 'schedule_report.json'), 'w', encoding='utf-8', newline='\n'), indent=1, default=str)
    print('chosen:', rep['seed'], 'score', rep['score'], json.dumps(rep['kpis']))
    print('inputs fingerprint:', rep['inputs']['fingerprint'], '| schedule:', _h(os.path.join(RUNPLAN, 'sched.json')))
    print(pd.DataFrame(rep['sets_plan']).pivot_table(index='model', columns='day', values='sets', aggfunc='sum', sort=False).fillna(0).astype(int).to_string())


def main():
    P = json.load(open(os.path.join(HERE, 'sched_params.json'), encoding='utf-8-sig'))
    RUNPLAN = os.path.join(HERE, '_run', 'plan')
    mode = P.get('sched_mode') or 'default'
    if mode not in ('default', 'legacy'): sys.exit(f"sched_mode must be 'default' or 'legacy', got {mode!r}")
    if mode == 'legacy': return legacy_main(P, RUNPLAN)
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
          OD_INFO['listed_in_workbook_same'], '| conflicts (workbook used)', OD_INFO['conflicts'], '| pieces cut ahead', OD_INFO['cut_ahead_pieces'])

    if len(sys.argv) > 1 and sys.argv[1] == 'rates':          # pass 1: plan.py gives sheets per unit per block
        S.write_rates(orders, RUNPLAN, mo_of); sys.exit(0)

    rate = S.read_rates(RUNPLAN)
    cap, short = S.scenario_args(P)
    W = S.weights_of(P)
    print('weights (delivery, sets, sheets):', W, '| tracker:', P.get('tracker_file') or '-',
          '| cutting due = weekly plan date -', int(P.get('lead_days', S.LEAD_DAYS)), 'days')
    CAP = S.capacity_of(P)
    print('day capacity (D074, the only limit): units per assembly', CAP['per_day_units'], '| overrides:', {str(k): v for k, v in sorted(cap.items())} or '-', '| no sheets / hours limit', '| order (D075):', CAP['week_priority'], '| CB own days:', CAP['cb_own'])
    INP = inputs_fingerprint(P, RUNPLAN)
    rep = S.solve(orders, need, rate, start, W, P.get('priority_first') or [], cap, short, mo_of, lead_days=int(P.get('lead_days', S.LEAD_DAYS)), **CAP)
    rep['inputs'] = INP
    # Build info (build_xlsx3.py reads _run/plan/capacity.json): the day limits this plan was made with
    json.dump(dict(per_day_units=CAP['per_day_units'], capacity_overrides=[dict(date=str(k), units=v) for k, v in sorted(cap.items())],
                   sched_mode='default', tn_tc_same_day=True, week_priority=CAP['week_priority'], cb_own_days=CAP['cb_own'], sheets_per_day_limit=None, bodor_hours_limit=None, inputs_fingerprint=INP['fingerprint'],
                   week_end=rep['kpis'].get('week_end'), week_capacity=rep['kpis'].get('week_capacity'), overflow_units=rep['kpis'].get('overflow_units')),
              open(os.path.join(RUNPLAN, 'capacity.json'), 'w', newline='\n'), indent=1)
    os.makedirs(RUNPLAN, exist_ok=True)
    # audit 03-12 (Beda: overflow stays OUT of the workshop file): the build gets only the days up to the week end; the
    # units scheduled after it are listed in overflow.csv and stay open demand of this plan (backlog after the actual cuts)
    DATE = {x['day']: x['date'] for x in rep['per_day']}
    wk = rep['kpis'].get('week_end')
    inweek = [d for d in rep['sched'] if not wk or DATE[d] <= wk]
    if not inweek: sys.exit(f'Nothing is scheduled on or before the week end {wk}: check the first day and the week sheet')
    pd.DataFrame(rep.get('overflow') or [], columns=['model', 'so', 'mo', 'assy', 'demand', 'units']).to_csv(
        os.path.join(HERE, 'overflow.csv'), index=False, lineterminator='\n')
    json.dump({d: rep['sched'][d] for d in inweek}, open(os.path.join(RUNPLAN, 'sched.json'), 'w', newline='\n'), indent=1)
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
    print('units per assembly per day:', '; '.join(f"{x['day']} " + '/'.join(f"{a}{x['units'][a]}" for a in S.ASSY) + f" sets {x['sets']}" for x in rep['per_day']))
    print(pd.DataFrame(rep['sets_plan']).pivot_table(index='model', columns='day', values='sets', aggfunc='sum', sort=False).fillna(0).astype(int).to_string())


if __name__ == '__main__':      # Windows spawns worker processes for the seed search
    main()
