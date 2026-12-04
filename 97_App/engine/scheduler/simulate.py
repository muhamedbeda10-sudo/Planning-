# What-if / preview without building the Excel: rates pass (plan.py of the ONE build, unchanged, in a working copy)
# then the scheduler for the base case and for the scenario. Usage:  python simulate.py <work folder>
# <work folder>/sched_params.json: demand_file, tracker_file, start_date, weights, priority_first, so_fix, scenario.
# Writes <work folder>/simulation.json = {base: report, scenario: report or null}.
import glob, json, os, shutil, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); CL = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, HERE)
import scheduler as S

def rates_pass(W, P):
    """the what-if's inputs: orders (+ urgent what-if orders and the open backlog a build takes), tracker need, start, MO
    lookup and the sheets per unit per block from plan.py of the ONE build (in <W>/_sim, removed by the caller).
    -> (orders, need, start, rate, mo_of, backlog info). Shared with manual_session.py (D118)."""
    SRC = os.path.join((os.environ.get('ATC_ENGINE') or os.path.join(CL, '99_Scripts', 'tx')), 'plan_build'); RUN = os.path.join(W, '_sim'); PLAN = os.path.join(RUN, 'plan')
    shutil.rmtree(RUN, ignore_errors=True); os.makedirs(PLAN)
    for f in ('P.pkl', 'A.pkl', 'B.pkl'): shutil.copy(os.path.join(SRC, f), RUN)
    for f in glob.glob(os.path.join(SRC, 'plan', '*.py')): shutil.copy(f, PLAN)
    OLD = os.path.join(SRC, 'plan', 'sched.json')
    mo_of = S.mo_lookup(json.load(open(OLD)) if os.path.exists(OLD) else {})
    orders, need, start = S.load_inputs(P, W)                 # includes urgent what-if orders (rates for all of them)
    # the same open backlog a real build takes (audit 03-12: the what-if ignored it): backlog_in.csv written by the app
    import open_demand as OD
    orders, _cut_ahead, od_info = OD.backlog(W, orders, start)
    S.write_rates(orders, PLAN, mo_of)
    env = dict(os.environ, CL_ROOT=CL, PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
    r = subprocess.run([sys.executable, 'plan.py'], cwd=PLAN, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if r.returncode: sys.exit('plan.py (rates) failed: ' + r.stderr[-800:])
    return orders, need, start, S.read_rates(PLAN), mo_of, od_info


def main():
    W = os.path.abspath(sys.argv[1]); T0 = time.time()
    P = json.load(open(os.path.join(W, 'sched_params.json'), encoding='utf-8-sig'))
    RUN = os.path.join(W, '_sim'); PLAN = os.path.join(RUN, 'plan')
    orders, need, start, rate, mo_of, od_info = rates_pass(W, P)
    Wt = S.weights_of(P); pf = P.get('priority_first') or []
    base_orders = [o for o in orders if o['src'] != 'what-if']
    out = {}
    sc = P.get('scenario') or {}
    has_sc = any(sc.get(k) for k in ('urgent', 'capacity', 'shortage'))
    cap, short = S.scenario_args(P)
    from concurrent.futures import ThreadPoolExecutor        # each solve runs its seeds in its own processes
    with ThreadPoolExecutor(2) as ex:
        ld = int(P.get('lead_days', S.LEAD_DAYS))      # D067 cutting lead before the weekly plan date
        fb = ex.submit(S.solve, base_orders, need, rate, start, Wt, pf, None, None, mo_of, lambda *a: None, ld, **S.capacity_of(P))
        fs = ex.submit(S.solve, orders, need, rate, start, Wt, pf, cap, short, mo_of, lambda *a: None, ld, **S.capacity_of(P)) if has_sc else None
        out['base'] = fb.result(); out['scenario'] = fs.result() if fs else None
    if out['scenario']:
        b = {(u['model'], u['so'], u['assy'], d): u['units'] for d, v in out['base']['sched'].items() for u in v}
        s = {(u['model'], u['so'], u['assy'], d): u['units'] for d, v in out['scenario']['sched'].items() for u in v}
        out['moved'] = [dict(model=k[0], so=k[1], assy=k[2], day=k[3], base=b.get(k, 0), scenario=s.get(k, 0))
                        for k in sorted(set(b) | set(s), key=lambda k: (k[3][3:6], k[3][:2], k[0], k[2])) if b.get(k, 0) != s.get(k, 0)]
    # D081 fast rough nesting preview of the base schedule (rectangles, seconds): sched_params nest_preview = 'all' -> totals of
    # the four nesting methods (compare) + the sheets of nest_method; = a method name -> that method only
    NPV = P.get('nest_preview')
    if NPV:
        t1 = time.time(); os.environ['CL_ROOT'] = CL; sys.path.insert(0, PLAN); cwd = os.getcwd(); os.chdir(PLAN)
        try:
            import pandas as pd, nest_preview as NV
            L = pd.read_pickle(os.path.join(PLAN, 'L.pkl')); lib = NV.N.Library(); sel = P.get('nest_method') or NV.NM.DEFAULT_NEST_METHOD
            out['nest_preview'] = NV.preview(L, out['base']['sched'], sel, lib, rects=False)   # pictures: a plan's own preview only
            if NPV == 'all':
                out['nest_compare'] = {m: (out['nest_preview']['totals'] if m == sel else NV.preview(L, out['base']['sched'], m, lib, keep_sheets=False)['totals'])
                                       for m in NV.METHODS}
        finally:
            os.chdir(cwd)
        out['nest_preview_seconds'] = round(time.time() - t1, 1)
    for v in (out['base'], out['scenario']):
        if v: v.pop('sched', None)
    out['open_demand'] = od_info
    out['seconds'] = round(time.time() - T0, 1)
    out['need_rows'] = sum(len(v) for v in need.values())
    json.dump(out, open(os.path.join(W, 'simulation.json'), 'w', encoding='utf-8', newline='\n'), indent=1, default=str)
    shutil.rmtree(RUN, ignore_errors=True)
    print('done', out['seconds'], 's')


if __name__ == '__main__':      # Windows spawns worker processes for the seed search
    main()
