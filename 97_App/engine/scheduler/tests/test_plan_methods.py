# The plan method (scheduler.py plan_method; ADR 0073: Batch by model is the one automatic method, As file / Complete
# sets / Least scrap and the scheduler with no method were removed).
# <= 30 of each assembly per day, TN + TC of one line on the same day, no set later than its due when the capacity allows,
# backlog first, same inputs = same plan; by_model keeps a model's sets together; the plans it made before the removal
# are pinned.        python tests/test_plan_methods.py   (exit 0 = pass)
import datetime as dt, hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import scheduler as S
import test_scheduler_rules as T
from test_scheduler_rules import case, per_day_units, D0


def run(method, params=None):
    return T.run(dict(params or {}, plan_method=method))


def test_backlog_first():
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
        r = S.solve(O, {}, rate, D0, (), {}, [], lambda m, s: '-', lambda *a: None, 4, plan_method=m)
        day = {d: k for k, d in enumerate(r['sched'])}
        cf = [(day[d], u['model'], u['units']) for d, v in r['sched'].items() for u in v if u['assy'] == 'CF']
        last_b = max(k for k, mdl, _ in cf if mdl.startswith('B'))
        early = sum(n for k, mdl, n in cf if mdl.startswith('W') and k < last_b)
        assert early == 0, (m, 'week CF before the balances', cf)
        assert last_b == 1, (m, 'balances not packed', cf)
    print('backlog first (first fit): PASS')


def test_late_sets_follow_the_method():
    """laptop 03-12: sets that cannot be on time went in due order whatever the method. They go in the method's own
    order: by_model model by model (the due-date order would start with A and B)."""
    O = []
    def o(m, so, n, late):
        O.append(dict(model=m, so=so, mo='MO' + so, open={'CF': n}, due_given=D0 - dt.timedelta(days=late), kind='day',
                      src='test', row=len(O) + 1))
    o('A', 'S1', 20, 3); o('B', 'S2', 20, 2); o('A', 'S3', 20, 1)          # all past due: none can be on time
    rate = {(m, a): {'MS HR|3.0|1220x2440': 0.1} for m in ('A', 'B') for a in S.ASSY}
    r = S.solve(O, {}, rate, D0, (), {}, [], lambda m, s: '-', lambda *a: None, 4, plan_method='by_model')
    first = {u['model'] for u in next(iter(r['sched'].values()))}
    assert first == {'A'}, first
    print('late sets in the method order: PASS')


def test_past_due_week_rows_after_backlog():
    """Beda 03-12 (D170): a week row already past due at the plan start is NOT backlog; it stays a late set, cut after the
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
        Pr = S.Problem(sets, S.set_vectors(sets, rate), D0, method=m)
        days = S.method_plan(Pr, lambda *a: None)['days']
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


def weeks():
    """6 made-up weeks (fixed random seeds): balances, week rows already past due, on-time rows, mixed assemblies, models
    that share sheet blocks (the sheets a set takes on a 0.001 grid), sometimes a holiday and a sheet that arrives late
    -> Problems of every method x priority."""
    import random
    for seed in range(6):
        R = random.Random(seed); O = []; models = [f'M{i}' for i in range(8)]
        for i in range(R.randint(14, 22)):
            m = R.choice(models); kind = R.choice(['balance wk47', 'balance wk48', 'day', 'day', 'day'])
            due = D0 + dt.timedelta(days=R.randint(-6, -1) if kind != 'day' else R.randint(-2, 9))
            O.append(dict(model=m, so=f'S{i}', mo=f'MO{i}', open={a: R.randint(3, 28) for a in R.sample(S.ASSY, R.randint(1, 4))},
                          due_given=due, kind=kind, src='test', row=i + 1))
        blocks = [f'MS HR|{th}|1220x2440' for th in (2.0, 3.0, 4.0, 5.0, 6.0)]
        rate = {(m, a): {b: round(round(R.uniform(0.02, 0.3) / 0.001) * 0.001, 3) for b in R.sample(blocks, R.randint(1, 3))} for m in models for a in S.ASSY}
        sets = S.make_sets(O, {}, [], 4, True); vec = S.set_vectors(sets, rate)
        cap = {D0 + dt.timedelta(days=2): {a: 0 for a in S.ASSY}} if seed % 3 == 1 else {}
        short = [(blocks[0], D0 + dt.timedelta(days=3))] if seed % 3 == 2 else []
        for prio in S.WEEK_PRIORITY:
            yield seed, prio, {m: S.Problem(sets, vec, D0, cap, short,
                                            week_end=D0 + dt.timedelta(days=6), week_priority=prio, method=m) for m in S.PLAN_METHODS}


def plain_fill(P, order):
    """the D079 guarded fill written the plain way (every tier rebuilt every day): the reference of the fast one"""
    pos = {s: k for k, s in enumerate(order)}
    rem = sorted(order, key=lambda s: (P.okey[s][0], pos[s])); days, d = [], 0
    while rem and d < P.max_days:
        U = P.day_units(d); cnt = {a: 0 for a in S.ASSY}; took = set()
        ontime = sorted([s for s in rem if P.LF[s] <= d and s not in P.late_set], key=lambda s: (P.LF[s], P.okey[s], s))
        backlog = [s for s in rem if P.LF[s] > d and P.is_first(s)]
        cannot = [s for s in rem if s in P.late_set]
        rest = [s for s in rem if P.LF[s] > d and not P.is_first(s)]
        for s in ontime + backlog + cannot + rest:
            if not P.allowed(s, d) or any(cnt[a] >= U[a] for a in P.SA[s]): continue
            took.add(s)
            for a in P.SA[s]: cnt[a] += 1
        days.append([s for s in rem if s in took]); rem = [s for s in rem if s not in took]; d += 1
    while days and not days[-1]: days.pop()
    return days


def test_fast_fill_is_the_plain_fill():
    """the fill gives the same days as the plain one, for the method's order, the reference plan's and any other"""
    import random
    R = random.Random(1); n = 0
    for seed, prio, Ps in weeks():
        for m, P in Ps.items():
            orders = [P.order_by_model(), S.due_order(P), P.latest_order()]
            for _ in range(6): o = list(range(len(P.S))); R.shuffle(o); orders.append(o)
            for o in orders:
                assert P.fill(o) == plain_fill(P, o), (seed, prio, m)
                n += 1
    print(f'fast fill = plain fill ({n} orders): PASS')


PLANS = '3f3dea6ed4489beb'       # the days, measures and scores below, taken on the code before ADR 0073 removed the other methods


def test_plans_are_the_ones_before_the_removal():
    """ADR 0073: removing As file, Complete sets, Least scrap and the search changed nothing of Batch by model: the days,
    the three measures and the score of every made-up week are the ones the code before it gave"""
    out = []
    for seed, prio, Ps in weeks():
        r = S.method_plan(Ps['by_model'], lambda *a: None)
        out.append([seed, prio, r['days'], [round(x, 6) for x in r['obj']], round(r['score'], 9)])
    got = hashlib.sha256(json.dumps(out).encode()).hexdigest()[:16]
    assert got == PLANS, got
    print(f'Batch by model unchanged ({len(out)} weeks): PASS')


def test_removed_methods_are_refused():
    """ADR 0073: a removed plan method stops the run with the names that are left; no method = Batch by model"""
    O, rate = case()
    for m in ('as_file', 'complete_sets', 'least_scrap', 'legacy'):
        try:
            S.solve(O, {}, rate, D0, plan_method=m); raise AssertionError(f'{m} accepted')
        except SystemExit as e:
            assert 'by_model' in str(e) and m in str(e), e
    quiet = lambda *a: None
    assert S.solve(O, {}, rate, D0, log=quiet)['sched'] == S.solve(O, {}, rate, D0, log=quiet, plan_method='by_model')['sched']
    try:
        sets = S.make_sets(O, {}, [], 4, True); S.Problem(sets, S.set_vectors(sets, rate), D0, method='as_file')
        raise AssertionError('a Problem of a removed method')
    except SystemExit: pass
    print('removed plan methods refused: PASS')


def test_every_method_keeps_the_rules():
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
    print('plan method: PASS')


def main():
    test_backlog_first()
    test_fast_fill_is_the_plain_fill()
    test_plans_are_the_ones_before_the_removal()
    test_removed_methods_are_refused()
    test_late_sets_follow_the_method()
    test_past_due_week_rows_after_backlog()
    test_every_method_keeps_the_rules()


if __name__ == '__main__':
    main()
