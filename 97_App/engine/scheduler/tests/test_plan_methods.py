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
        Pr = S.Problem(sets, S.set_vectors(sets, rate), D0, S.weights_of({}), method=m)
        days = S.optimise(Pr, lambda *a: None, 1)['days']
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


def weeks(n=6, step=0.001):
    """n made-up weeks (fixed random seeds): balances, week rows already past due, on-time rows, mixed assemblies, models
    that share sheet blocks, sometimes a holiday and a sheet that arrives late -> Problems of every method x priority.
    step = the grid of the sheets a set takes (0.005: day loads at k.005 sheets, where the rounding of the sheets
    measure depends on the order the loads are added in)"""
    import random
    for seed in range(n):
        R = random.Random(seed); O = []; models = [f'M{i}' for i in range(8)]
        for i in range(R.randint(14, 22)):
            m = R.choice(models); kind = R.choice(['balance wk47', 'balance wk48', 'day', 'day', 'day'])
            due = D0 + dt.timedelta(days=R.randint(-6, -1) if kind != 'day' else R.randint(-2, 9))
            O.append(dict(model=m, so=f'S{i}', mo=f'MO{i}', open={a: R.randint(3, 28) for a in R.sample(S.ASSY, R.randint(1, 4))},
                          due_given=due, kind=kind, src='test', row=i + 1))
        blocks = [f'MS HR|{th}|1220x2440' for th in (2.0, 3.0, 4.0, 5.0, 6.0)]
        rate = {(m, a): {b: round(round(R.uniform(0.02, 0.3) / step) * step, 3) for b in R.sample(blocks, R.randint(1, 3))} for m in models for a in S.ASSY}
        sets = S.make_sets(O, {}, [], 4, True); vec = S.set_vectors(sets, rate)
        cap = {D0 + dt.timedelta(days=2): {a: 0 for a in S.ASSY}} if seed % 3 == 1 else {}
        short = [(blocks[0], D0 + dt.timedelta(days=3))] if seed % 3 == 2 else []
        for prio in S.WEEK_PRIORITY:
            yield seed, prio, {m: S.Problem(sets, vec, D0, S.weights_of({'plan_method': m}), cap, short,
                                            week_end=D0 + dt.timedelta(days=6), week_priority=prio, method=m) for m in S.PLAN_METHODS}


def plain_fill(P, order, pack):
    """the D079 guarded fill written the plain way (every tier rebuilt every day): the reference of the fast one"""
    pos = {s: k for k, s in enumerate(order)}
    rem = sorted(order, key=lambda s: (P.okey[s][0], pos[s])); days, d = [], 0
    while rem and d < P.max_days:
        U = P.day_units(d); cnt = {a: 0 for a in S.ASSY}; took = set()
        ontime = sorted([s for s in rem if P.LF[s] <= d and s not in P.late_set], key=lambda s: (P.LF[s], P.okey[s], s))
        backlog = [s for s in rem if P.LF[s] > d and P.is_first(s)]
        cannot = [s for s in rem if s in P.late_set]
        rest = [s for s in rem if P.LF[s] > d and not P.is_first(s)] if pack else []
        for s in ontime + backlog + cannot + rest:
            if not P.allowed(s, d) or any(cnt[a] >= U[a] for a in P.SA[s]): continue
            took.add(s)
            for a in P.SA[s]: cnt[a] += 1
        days.append([s for s in rem if s in took]); rem = [s for s in rem if s not in took]; d += 1
    while days and not days[-1]: days.pop()
    return days


def fast_fill_is_the_plain_fill():
    """D179: the fill the search calls thousands of times gives the same days as the plain one, and a plan depends only
    on the order inside the groups the search moves (_segments)"""
    import random
    R = random.Random(1); n = 0
    for seed, prio, Ps in weeks():
        for m, P in Ps.items():
            orders = list(S.method_seeds(P).values()) + [P.method_order()]
            for _ in range(6): o = list(range(len(P.S))); R.shuffle(o); orders.append(o)
            for o in orders:
                for pack in (True, False):
                    assert P._fill_method(o, pack) == plain_fill(P, o, pack), (seed, prio, m, pack)
                assert P.fill(o) == plain_fill(P, o, m != 'as_file'), (seed, prio, m)
                fixed, segs = S._segments(P, o)
                again = P.fill(fixed + [s for g in segs for c in g for s in c])
                assert [sorted(x) for x in again] == [sorted(x) for x in P.fill(o)], (seed, prio, m, 'segments')
                n += 1
    print(f'fast fill = plain fill ({n} orders): PASS')


def short_replan_is_the_full_plan():
    """the search works out a moved chunk's plan only from the first day it can change to the day the plans meet again
    (laptop 04-12: 76 and 87 s on W49): same days as the full fill and the same score as objectives(), move after move"""
    import random
    R = random.Random(2); W = S.PRESETS['sheets']; ref = (7.0, 300.0, 11.0); n = short = 0
    for seed, prio, Ps in weeks(12, 0.005):
        P = Ps['least_scrap']
        for order in list(S.method_seeds(P).values())[::2]:
            fixed, segs = S._segments(P, order); tier = [P._tier[g[0][0]] for g in segs]
            sets = lambda t: [s for g, x in zip(segs, tier) if x == t for c in g for s in c]
            plan = S._Trial(P, W, ref, fixed)
            for _ in range(40):
                before = P.fill(fixed + sets(1) + sets(2))
                assert abs(plan.base(sets(1), sets(2)) - S._weighted(W, P.objectives(before), ref)) < 1e-9, (seed, prio)
                k = R.choice([k for k, g in enumerate(segs) if len(g) > 1] or [None])
                if k is None: break
                g = segs[k]; i = R.randrange(len(g)); c = g.pop(i)
                j = R.choice([x for x in range(max(0, i - S.WINDOW), min(len(g), i + S.WINDOW) + 1) if x != i]); g.insert(j, c)
                got = plan.moved(sets(tier[k]), c, j > i, tr := []); d, worked, met = tr
                days = P.fill(fixed + sets(1) + sets(2))
                assert abs(got - S._weighted(W, P.objectives(days), ref)) < 1e-9, (seed, prio, i, j)
                pieced = before[:d] + worked + (before[d + len(worked):] if met else [])
                assert [sorted(x) for x in pieced] == [sorted(x) for x in days], (seed, prio, i, j, d)
                n += 1; short += len(worked) < len(days)
                if R.random() < 0.5: g.pop(j); g.insert(i, c)          # half the moves are kept: a new remembered plan
    assert short > n / 2, (short, n)                  # and it is a short cut: most moves leave some days alone
    print(f'short re-plan of a move = the full plan ({n} moves, {short} with days left alone): PASS')


def best_on_its_own_measure():
    """Beda 03-12 (D179): complete_sets has the best 'sets' score and least_scrap the best 'sheets' score of the four
    methods, on every week and priority (laptop: least_scrap was 101.19 against 99.69) - whatever the search budget,
    because both pick from one pool that holds the other methods' plans; and the plan does not depend on the number of
    worker processes"""
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import verify_plan as V
    quiet = lambda *a: None
    for seed, prio, Ps in weeks(3):
        res = {m: S.optimise(P, quiet, 1, max_evals=40) for m, P in Ps.items()}    # a short search: no lucky long one
        peers = {m: dict(obj=Ps[m].objectives(r['days'])) for m, r in res.items()}
        for m in ('complete_sets', 'least_scrap'):
            assert V.c_method(Ps[m], res[m]['days'], peers) == [], (seed, prio, m, V.c_method(Ps[m], res[m]['days'], peers))
            S.hard_checks(Ps[m], res[m]['days'])
            if seed == 0:          # searches stopped by the budget, in worker processes
                assert S.optimise(Ps[m], quiet, 2, max_evals=40)['days'] == res[m]['days'], (prio, m, 'workers change the plan')
    O, rate = case(); sets = S.make_sets(O, {}, [], 4, True)          # and searches that run to their end (a small week)
    P = S.Problem(sets, S.set_vectors(sets, rate), D0, S.weights_of({'plan_method': 'least_scrap'}), method='least_scrap')
    assert S.optimise(P, quiet, 1)['days'] == S.optimise(P, quiet, 2)['days'], 'workers change the plan'
    print('complete_sets / least_scrap best on their own measure, same plan with 1 or 2 workers: PASS')


def main():
    backlog_first()
    fast_fill_is_the_plain_fill()
    short_replan_is_the_full_plan()
    best_on_its_own_measure()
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
        if m not in S.METHOD_WEIGHTS: assert run(m)['sched'] == r['sched'], (m, 'not deterministic')   # the search: above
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
