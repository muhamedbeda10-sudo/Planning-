# What-if / preview without building the Excel: rates pass (plan.py of the ONE build, unchanged, in a working copy)
# then the scheduler for the base case and for the scenario. Usage:  python simulate.py <work folder>
# <work folder>/sched_params.json: demand_file, tracker_file, start_date, priority_first, so_fix, scenario.
# Writes <work folder>/simulation.json = {base: report, scenario: report or null}.
import contextlib, glob, json, os, shutil, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); CL = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, HERE)
import scheduler as S

def rates_pass(W, P):
    """the what-if's inputs: orders (+ urgent what-if orders and the open backlog a build takes), tracker need, start, MO
    lookup and the sheets per unit per block from plan.py of the ONE build (in <W>/_sim, removed by the caller).
    -> (orders, need, start, rate, mo_of, backlog info). Shared with manual_session.py (D190)."""
    SRC = os.path.join((os.environ.get('ATC_ENGINE') or os.path.join(CL, '99_Scripts', 'tx')), 'plan_build'); RUN = os.path.join(W, '_sim'); PLAN = os.path.join(RUN, 'plan')
    shutil.rmtree(RUN, ignore_errors=True); os.makedirs(PLAN)
    for f in ('A.pkl', 'B.pkl'): shutil.copy(os.path.join(SRC, f), RUN)
    for f in glob.glob(os.path.join(SRC, 'plan', '*.py')): shutil.copy(f, PLAN)
    OLD = os.path.join(SRC, 'plan', 'sched.json')
    mo_of = S.mo_lookup(json.load(open(OLD)) if os.path.exists(OLD) else {})
    orders, need, start = S.load_inputs(P, W)                 # includes urgent what-if orders (rates for all of them)
    # the same open backlog a real build takes (audit 03-12: the what-if ignored it): backlog_in.csv written by the app
    import open_demand as OD
    orders, _cut_ahead, od_info = OD.backlog(W, orders, start)
    S.write_rates(orders, PLAN, mo_of)
    env = dict(os.environ, CL_ROOT=CL, PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
    if P.get('machines'): env['PLAN_MACHINES'] = json.dumps(P['machines'], sort_keys=True)     # ADR 0056: as a build
    r = subprocess.run([sys.executable, 'plan.py'], cwd=PLAN, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if r.returncode: sys.exit('plan.py (rates) failed: ' + r.stderr[-800:])
    return orders, need, start, S.read_rates(PLAN), mo_of, od_info


@contextlib.contextmanager
def _in_plan(PLAN):
    """a step on the rates pass's working copy, run as the build runs its own: cwd = PLAN, its code importable, CL_ROOT set"""
    cwd = os.getcwd(); os.environ['CL_ROOT'] = CL
    if PLAN not in sys.path: sys.path.insert(0, PLAN)
    os.chdir(PLAN)
    try:
        yield
    finally:
        os.chdir(cwd)


def laser_view(P, PLAN, out, laser):
    """ADR 0056: each laser's sheets, pieces and minutes per day, base and what-if (the plan build's share and laser time,
    a laser down left out of its days), the rows no laser up cuts, and - when asked (nest_whatif) - the rough Repeat + fill
    nesting of both. An error is shown on the What-if, its schedule still is."""
    import laser_down as LD
    with _in_plan(PLAN):
        try:
            import pandas as pd, laser_days as LY
            down = LD.down_by_day(laser.wins, {x['day']: x['date'] for x in out['scenario']['per_day']}) if laser is not None and out['scenario'] else {}
            return LY.what_if(pd.read_pickle(os.path.join(PLAN, 'L.pkl')),
                              dict(base=out['base']['sched'], scenario=out['scenario']['sched'] if out['scenario'] else None),
                              LD.plant(P), down, bool(P.get('nest_whatif')), split=S.FN.splits_lasers(P.get('plan_method')))
        except Exception as e:          # noqa: BLE001 - the What-if's schedule stands; the screen says what failed
            return dict(error=f'{type(e).__name__}: {e}')


def nest_view(P, PLAN, sched):
    """D081 the fast rough nesting preview of the base schedule `sched` (rectangles, seconds; sched_params
    nest_preview asks for it). #559: a plan that splits by units is previewed on each day's own lasers (laser_days.plan_rows; the
    base has every laser up). The pieces cut already are not known here (they come off at the build): whole units, and
    a group the build keeps whole for them is split."""
    import laser_down as LD
    with _in_plan(PLAN):
        import pandas as pd, nest_preview as NV, laser_days as LY
        lib = NV.N.Library()
        rows = LY.plan_rows(pd.read_pickle(os.path.join(PLAN, 'L.pkl')), sched, LD.plant(P), split=S.FN.splits_lasers(P.get('plan_method')))
        return dict(nest_preview=NV.preview(None, None, lib, keep_sheets=False, rows=rows))   # the totals: the comparison reads only them


def main():
    W = os.path.abspath(sys.argv[1]); T0 = time.time()
    P = json.load(open(os.path.join(W, 'sched_params.json'), encoding='utf-8-sig'))
    RUN = os.path.join(W, '_sim'); PLAN = os.path.join(RUN, 'plan')
    orders, need, start, rate, mo_of, od_info = rates_pass(W, P)
    pf = P.get('priority_first') or []
    base_orders = [o for o in orders if o['src'] != 'what-if']
    out = {}
    sc = P.get('scenario') or {}
    has_sc = any(sc.get(k) for k in ('urgent', 'capacity', 'shortage', 'laser_down'))
    cap, short = S.scenario_args(P)
    laser = S.laser_of(P, PLAN, start)                      # ADR 0056: the scenario's lasers down (the base has none)
    ld = int(P.get('lead_days', S.LEAD_DAYS))      # D067 cutting lead before the weekly plan date
    out['base'] = S.solve(base_orders, need, rate, start, pf, None, None, mo_of, lambda *a: None, ld, **S.capacity_of(P))
    out['scenario'] = S.solve(orders, need, rate, start, pf, cap, short, mo_of, lambda *a: None, ld, laser=laser, **S.capacity_of(P)) if has_sc else None
    if out['scenario']:
        b = {(u['model'], u['so'], u['assy'], d): u['units'] for d, v in out['base']['sched'].items() for u in v}
        s = {(u['model'], u['so'], u['assy'], d): u['units'] for d, v in out['scenario']['sched'].items() for u in v}
        out['moved'] = [dict(model=k[0], so=k[1], assy=k[2], day=k[3], base=b.get(k, 0), scenario=s.get(k, 0))
                        for k in sorted(set(b) | set(s), key=lambda k: (k[3][3:6], k[3][:2], k[0], k[2])) if b.get(k, 0) != s.get(k, 0)]
    out['lasers'] = laser_view(P, PLAN, out, laser)
    if P.get('nest_preview'):
        t1 = time.time(); out.update(nest_view(P, PLAN, out['base']['sched'])); out['nest_preview_seconds'] = round(time.time() - t1, 1)
    for v in (out['base'], out['scenario']):
        if v: v.pop('sched', None)
    out['open_demand'] = od_info
    out['seconds'] = round(time.time() - T0, 1)
    out['need_rows'] = sum(len(v) for v in need.values())
    json.dump(out, open(os.path.join(W, 'simulation.json'), 'w', encoding='utf-8', newline='\n'), indent=1, default=str)
    shutil.rmtree(RUN, ignore_errors=True)
    print('done', out['seconds'], 's')


if __name__ == '__main__':
    main()
