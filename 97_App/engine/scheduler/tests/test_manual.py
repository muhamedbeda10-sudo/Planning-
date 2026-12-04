# D119 manual plan method (manual.py): Beda's layout -> the same report as a method's plan + issues.
# An automatic plan's own layout gives the same days; each hard rule is an error (the build stops); late and backlog not
# first are warnings only; same layout = same plan.        python tests/test_manual.py   (exit 0 = pass)
import copy, datetime as dt, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import scheduler as S
import manual as M
from test_scheduler_rules import case, D0


def auto(method='by_model', params=None):
    O, rate = case(); P = dict(params or {}, plan_method=method)
    cap, short = S.scenario_args(P)
    return O, rate, S.solve(O, {}, rate, D0, S.weights_of(P), (), cap, short, lambda m, s: '-', lambda *a: None, 4, workers=1, **S.capacity_of(P))


def manual(layout, params=None, O=None, rate=None):
    if O is None: O, rate = case()
    P = dict(params or {}, plan_method='manual', manual_days=layout)
    cap, short = S.scenario_args(P)
    CAP = S.capacity_of(P); CAP.pop('plan_method'); md = CAP.pop('manual_days')
    sets = S.make_sets(O, {}, (), 4, CAP.pop('cb_own'))
    return M.evaluate(sets, rate, D0, md, cap, short, CAP['per_day_units'], CAP['week_end'], CAP['week_priority'])


def units(sched):
    return sorted((d, u['model'], u['so'], u['mo'], u['assy'], u['units']) for d, v in sched.items() for u in v if u['units'])


def rules(rep, level):
    return sorted({i['rule'] for i in rep['issues'] if i['level'] == level})


def same_as_method():
    for m in S.PLAN_METHODS:
        _, _, a = auto(m)
        lay = M.layout_of(a['sched'], a['per_day'])
        r = manual(lay)
        assert r['ok'], (m, r['issues'])
        assert units(r['sched']) == units(a['sched']), m
        for k in ('complete_sets', 'issued', 'units'):
            assert [x[k] for x in r['per_day']][:len(a['per_day'])] == [x[k] for x in a['per_day']], (m, k)
        assert r['kpis']['late_units'] <= a['kpis']['late_units'], m
        assert r['kpis']['plan_method'] == 'manual'
    print('a method plan fed back as a layout: same days, sets and sheets: PASS')


def hard_rules():
    _, _, a = auto()
    base = M.layout_of(a['sched'], a['per_day'])
    d0, d1 = sorted(base)[:2]
    # day limit: every unit of day 2 moved onto day 1
    lay = copy.deepcopy(base); lay[d0] += lay.pop(d1)
    assert 'day_limit' in rules(manual(lay), 'error')
    # TN without its TC: one TN unit moved to another day
    lay = copy.deepcopy(base)
    r0 = next(r for r in lay[d0] if r['TN'] and r['TC'])
    r0['TN'] -= 1; lay[d1].append(dict(r0, CF=0, TC=0, CB=0, TN=1))
    rep = manual(lay)
    assert 'tn_tc' in rules(rep, 'error') and not rep['ok'], rules(rep, 'error')
    # a unit lost / doubled / not in the demand / on a Friday
    lay = copy.deepcopy(base); next(r for r in lay[d0] if r['CF'])['CF'] -= 1
    assert rules(manual(lay), 'error') == ['missing']
    lay = copy.deepcopy(base); lay[d1].append(dict(model='M2', so='S2', mo='MO2', CF=1, TC=0, TN=0, CB=0))
    assert 'extra' in rules(manual(lay), 'error')
    lay = copy.deepcopy(base); lay[d1].append(dict(model='X9', so='S9', mo='MO9', CF=1, TC=0, TN=0, CB=0))
    assert 'unknown' in rules(manual(lay), 'error')
    fri = next(str(D0 + dt.timedelta(days=k)) for k in range(7) if (D0 + dt.timedelta(days=k)).weekday() == 4)
    lay = copy.deepcopy(base); lay[fri] = lay.pop(d1)
    assert 'day' in rules(manual(lay), 'error')
    lay = copy.deepcopy(base); next(r for r in lay[d0] if r['CF'])['CF'] = 1.5
    assert 'units' in rules(manual(lay), 'error')
    # a holiday override = 0 units that day
    rep = manual(base, dict(capacity_overrides=[dict(date=d0, units={a: 0 for a in S.ASSY})]))
    assert 'day_limit' in rules(rep, 'error')
    # the build stops with the reasons
    O, rate = case()
    try:
        S.solve(O, {}, rate, D0, (1, 1, 1), (), {}, [], lambda m, s: '-', lambda *a: None, 4, workers=1, plan_method='manual', manual_days=lay)
        raise AssertionError('a broken layout was built')
    except M.ManualPlanError as e:
        assert 'hard rule' in str(e)
    print('hard rules are errors and stop the build: PASS')


def soft_rules():
    _, _, a = auto()
    base = M.layout_of(a['sched'], a['per_day'])
    days = sorted(base)
    # everything of M5 / M4 (latest dues) first, the balance + early sets pushed back: late + backlog not first, still ok
    rows = [r for d in days for r in base[d]]
    move = [r for r in rows if r['model'] in ('M5', 'M4')]; rest = [r for r in rows if r['model'] not in ('M5', 'M4')]
    # one row a day, the latest dues first: within 30 a day, but late + backlog not first
    lay = {}
    work = S.work_days_from(D0, 30)
    for r, d in zip(move + rest, work):
        lay.setdefault(str(d), []).append(r)
    rep = manual(lay)
    assert rep['ok'], rep['issues']
    assert {'late', 'backlog_not_first'} <= set(rules(rep, 'warning')), rules(rep, 'warning')
    assert rep['kpis']['late_units'] > 0
    print('late and backlog not first are warnings only: PASS')


def order_in_day_and_same_plan():
    _, _, a = auto()
    lay = M.layout_of(a['sched'], a['per_day']); d0 = sorted(lay)[0]
    lay[d0] = list(reversed(lay[d0]))
    r1, r2 = manual(lay), manual(copy.deepcopy(lay))
    first = [(u['model'], u['so']) for u in r1['sched'][next(iter(r1['sched']))]]
    want = [(r['model'], r['so']) for r in lay[d0]]
    assert [x for i, x in enumerate(first) if x not in first[:i]] == want, (first, want)
    assert json.dumps(r1, default=str, sort_keys=True) == json.dumps(r2, default=str, sort_keys=True)
    print('order inside a day kept, same layout = same plan: PASS')


def most_units_on_time():
    """a line with one unit due before the plan (late anyway) and one due on day 5, cut on days 1 and 6: the on-time unit
    goes on day 1 and only the overdue one is late (earliest due first would make both late)"""
    O = [dict(model='A', so='S', mo='MO', open={'CF': 1}, due_given=D0 - dt.timedelta(days=3), kind='day', src='t', row=1),
         dict(model='A', so='S', mo='MO', open={'CF': 1}, due_given=D0 + dt.timedelta(days=4), kind='day', src='t', row=2)]
    rate = {('A', a): {'MS HR|3.0|1220x2440': 0.1} for a in S.ASSY}
    days = S.work_days_from(D0, 7)
    lay = {str(days[0]): [dict(model='A', so='S', mo='MO', CF=1)], str(days[5]): [dict(model='A', so='S', mo='MO', CF=1)]}
    r = manual(lay, O=O, rate=rate)
    assert r['ok'] and r['kpis']['late_units'] == 1, r['kpis']['late_units']
    print('most units on time inside a line: PASS')


def build_hook():
    _, _, a = auto()
    lay = M.layout_of(a['sched'], a['per_day']); O, rate = case()
    P = dict(plan_method='manual', manual_days=lay)
    r = S.solve(O, {}, rate, D0, S.weights_of(P), (), {}, [], lambda m, s: '-', lambda *a: None, 4, workers=1, **S.capacity_of(P))
    assert r['ok'] and units(r['sched']) == units(a['sched']) and r['seed'] == 'manual'
    print('solve(plan_method=manual) through capacity_of: PASS')


if __name__ == '__main__':
    same_as_method(); hard_rules(); soft_rules(); order_in_day_and_same_plan(); most_units_on_time(); build_hook()
