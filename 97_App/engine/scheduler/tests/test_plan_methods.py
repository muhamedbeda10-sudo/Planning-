# D079 plan methods (scheduler.py plan_method): as_file / by_model / complete_sets / least_scrap.
# Every method: <= 30 of each assembly per day, TN + TC of one line on the same day, no set later than its due when the
# capacity allows, backlog first, same inputs = same plan. as_file cuts on the due day (earlier only when that day is full);
# by_model keeps a model's sets together.        python tests/test_plan_methods.py   (exit 0 = pass)
import datetime as dt, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import scheduler as S
from test_scheduler_rules import case, per_day_units, D0


def run(method, params=None):
    O, rate = case(); P = dict(params or {}, plan_method=method)
    cap, short = S.scenario_args(P)
    return S.solve(O, {}, rate, D0, S.weights_of(P), (), cap, short, lambda m, s: '-', lambda *a: None, 4, workers=1, **S.capacity_of(P))


def backlog_first():
    """laptop test 03-12 (W49, by_model): week CF was cut while older balances still waited. Backlog sets in order, each on
    its earliest day with room (first fit), so a newer week set never takes the room an older balance could use."""
    O = []
    def o(m, op, due, kind):
        O.append(dict(model=m, so='S' + m, mo='MO' + m, open=op, due_given=due, kind=kind, src='test', row=len(O) + 1))
    o('B1', {'TN': 30, 'TC': 30}, D0 - dt.timedelta(days=10), 'balance wk46')        # fills TN / TC of day 1
    o('B2', {'CF': 10, 'TN': 10, 'TC': 10}, D0 - dt.timedelta(days=5), 'balance wk47')  # waits for day 2 (TN full)
    o('B3', {'CF': 30}, D0 - dt.timedelta(days=3), 'balance wk48')                      # fits day 1 (CF free)
    o('W1', {'CF': 30}, D0 + dt.timedelta(days=6), 'day')                               # the week's own CF
    o('W2', {'CF': 5}, D0 - dt.timedelta(days=1), 'day')        # week CF already past its due: late anyway, after backlog
    rate = {(m, a): {'MS HR|3.0|1220x2440': 0.1} for m in ('B1', 'B2', 'B3', 'W1', 'W2') for a in S.ASSY}
    for m in S.PLAN_METHODS:
        r = S.solve(O, {}, rate, D0, S.weights_of({}), (), {}, [], lambda m, s: '-', lambda *a: None, 4, workers=1, plan_method=m)
        day = {d: k for k, d in enumerate(r['sched'])}
        cf = [(day[d], u['model'], u['units']) for d, v in r['sched'].items() for u in v if u['assy'] == 'CF']
        last_b = max(k for k, mdl, _ in cf if mdl.startswith('B'))
        early = sum(n for k, mdl, n in cf if mdl.startswith('W') and k < last_b)
        assert early == 0, (m, 'week CF before the balances', cf)
        assert last_b == 1, (m, 'balances not packed', cf)
    print('backlog first (first fit): PASS')


def late_sets_follow_the_method():
    """laptop 03-12: sets that cannot be on time went in due order for every method, so as_file and by_model made almost
    the same plan on W49. They go in the method's own order: as_file by due, by_model model by model."""
    O = []
    def o(m, so, n, late):
        O.append(dict(model=m, so=so, mo='MO' + so, open={'CF': n}, due_given=D0 - dt.timedelta(days=late), kind='day',
                      src='test', row=len(O) + 1))
    o('A', 'S1', 20, 3); o('B', 'S2', 20, 2); o('A', 'S3', 20, 1)          # all past due: none can be on time
    rate = {(m, a): {'MS HR|3.0|1220x2440': 0.1} for m in ('A', 'B') for a in S.ASSY}
    first = {}
    for m in ('as_file', 'by_model'):
        r = S.solve(O, {}, rate, D0, S.weights_of({}), (), {}, [], lambda m, s: '-', lambda *a: None, 4, workers=1, plan_method=m)
        first[m] = {u['model'] for u in next(iter(r['sched'].values()))}
    assert first == {'as_file': {'A', 'B'}, 'by_model': {'A'}}, first
    print('late sets in the method order: PASS')


def past_due_week_rows_after_backlog():
    """Beda 03-12 (D092): a week row already past due at the plan start is NOT backlog; it stays a late set, cut after the
    balances in the method's order. verify_plan's backlog check holds on every method and catches a late week set put
    in a balance's room."""
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import verify_plan as V
    O = []
    def o(m, op, due, kind):
        O.append(dict(model=m, so='S' + m, mo='MO' + m, open=op, due_given=due, kind=kind, src='test', row=len(O) + 1))
    o('B1', {'CF': 30, 'TN': 30, 'TC': 30}, D0 - dt.timedelta(days=9), 'balance wk47')
    o('B2', {'CF': 20, 'TN': 20, 'TC': 20}, D0 - dt.timedelta(days=4), 'balance wk48')
    o('W1', {'CF': 25, 'TN': 25, 'TC': 25}, D0 - dt.timedelta(days=2), 'day')      # past due at the start: late, not backlog
    rate = {(m, a): {'MS HR|3.0|1220x2440': 0.1} for m in ('B1', 'B2', 'W1') for a in S.ASSY}
    sets = S.make_sets(O, {}, [], 4, True)
    for m in S.PLAN_METHODS:
        Pr = S.Problem(sets, S.set_vectors(sets, rate), D0, S.weights_of({}), method=m)
        days = Pr.fill(S.optimise(Pr, lambda *a: None, 1)['order'])
        got = {Pr.S[s]['model']: [] for s in range(len(sets))}
        for d, ss in enumerate(days):
            for s in ss: got[Pr.S[s]['model']].append(d)
        assert max(got['B2']) < max(got['W1']) and min(got['W1']) >= max(got['B1']), (m, got)
        assert not any(Pr.is_first(s) for s in range(len(sets)) if Pr.S[s]['model'] == 'W1'), m
        assert V.c_backlog(Pr, days) == [], (m, V.c_backlog(Pr, days))
        b2 = next(s for s in days[1] if Pr.S[s]['model'] == 'B2'); w1 = next(s for s in days[2] if Pr.S[s]['model'] == 'W1')
        bad = [list(ss) for ss in days]; bad[1].remove(b2); bad[2].remove(w1); bad[1].append(w1); bad[2].append(b2)
        assert V.c_backlog(Pr, bad), (m, 'a late week set in a balance room not caught')
    print('past-due week rows after the backlog: PASS')


def main():
    backlog_first()
    late_sets_follow_the_method()
    past_due_week_rows_after_backlog()
    for m in S.PLAN_METHODS:
        r = run(m); k = r['kpis']
        U = per_day_units(r['sched'])
        for day, c in U.items(): assert max(c.values()) <= 30, (m, day, c)
        # TN + TC of M1 / MO1 (given on different days) on the same day
        for day, v in r['sched'].items():
            tn = sum(u['units'] for u in v if u['model'] == 'M1' and u['assy'] == 'TN')
            tc = sum(u['units'] for u in v if u['model'] == 'M1' and u['assy'] == 'TC')
            assert tn == tc, (m, day, tn, tc)
        # backlog (M3 balance TC) on the first day
        first = list(r['sched'])[0]
        assert any(u['model'] == 'M3' and u['assy'] == 'TC' for u in r['sched'][first]), (m, 'balance not first')
        assert k['plan_method'] == m
        # no late unit where the capacity allows (this case has room)
        assert k['due_infeasible_sets'] == 0 and k['late_units'] == 0, (m, k['late_units'], k['due_infeasible_sets'])
        assert run(m)['sched'] == r['sched'], (m, 'not deterministic')
        print(f"{m:14s} days {k['days']}  late {k['late_units']}  issued {k['issued']}  waste {k['waste']}  avg set day {k['avg_set_day']}")
    # as_file: nothing earlier than needed -> its average set day is the latest; packed methods start day 1 full
    a, b = run('as_file')['kpis'], run('by_model')['kpis']
    assert a['avg_set_day'] >= b['avg_set_day'], (a['avg_set_day'], b['avg_set_day'])
    # legacy (no plan_method) unchanged path still works
    O, rate = case(); r0 = S.solve(O, {}, rate, D0, (1, 1, 1), (), {}, [], lambda m, s: '-', lambda *a: None, 4, workers=1)
    assert r0['kpis']['plan_method'] == 'legacy (D075)'
    print('plan methods: PASS')


if __name__ == '__main__':
    main()
