# ADR 0067 plan method fit_nesting (Beda 12-12, #516): by_model's plan, the days by sheets a day, whole later BoMs
# brought forward onto a day that is still under its sheets. Checked at the scheduler's seam (solve): what a day holds,
# what moved and why, every unit once, and that the other methods plan as before.
#   python -m pytest tests/test_fit_nesting.py
import datetime as dt, os, sys
import pytest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import scheduler as S, fit_nesting as FN
import test_scheduler_rules as T

D0 = dt.date(2026, 12, 5)                 # a Saturday; the days after it: Sun 06, Mon 07, Tue 08
BLK = 'MS HR|3.0|1220x2440'


def floor_case():
    """a heavy backlog BoM (30 units, half a sheet each = 15 sheets on day 1), a light BoM of 60 units (a tenth of a
    sheet each: 3 sheets a day at 30 units a day), a small BoM due last and one unit bigger than a day"""
    O = []
    def o(m, units, due, sheets, kind='day'):
        O.append(dict(model=m, so='S-' + m, mo='MO-' + m, open={'CF': units}, due_given=due, kind=kind, src='test', row=len(O) + 1))
        rate[(m, 'CF')] = {BLK: sheets}
    rate = {}
    o('BIG', 30, D0, 0.5, 'balance wk49')
    o('LGT', 60, D0 + dt.timedelta(days=4), 0.1)
    o('SML', 5, D0 + dt.timedelta(days=9), 0.2)
    return O, rate


def solve(O, rate, method='fit_nesting', sheets=10, **P):
    P = dict(P, plan_method=method, **({'fit': {'sheets_per_day': sheets}} if method == 'fit_nesting' else {}))
    cap, short = S.scenario_args(P)
    return S.solve(O, {}, rate, D0, (), cap, short, lambda m, s: '-', lambda *a: None, 4, **S.capacity_of(P))


def units(r, model):
    return [sum(u['units'] for u in v if u['model'] == model) for v in r['sched'].values()]


def test_a_heavy_day_stops_at_the_sheets_and_a_light_day_takes_the_rest_of_its_bom():
    O, rate = floor_case()
    b = solve(O, rate, 'by_model'); r = solve(O, rate)
    assert units(b, 'BIG') == [30, 0, 0, 0] and units(b, 'LGT') == [0, 30, 30, 0]            # 15 sheets, then 3 a day
    assert [x['net'] for x in b['per_day']][0] == 15.0
    # day 1: 20 units = 10 sheets, the other 10 wait a day (moved by the limit, listed); day 2: those 10 + 20 of the
    # light BoM fill the day's 30 units at 7 sheets, and the rest of the light BoM comes forward up to 10 sheets
    assert units(r, 'BIG') == [20, 10, 0] and units(r, 'LGT') == [0, 50, 10]
    assert [x['net'] for x in r['per_day']] == [10.0, 10.0, 2.0]
    # two figures: 30 units are over day 2's 30 (the allowance of the release check and the capacity view), and 20 of
    # them are units of a later day cut ahead (the other 10 are day 2's own, which the waiting 10 pushed over the units);
    # the small BoM is a day ahead too, within day 3's units
    assert [x['over'] for x in r['per_day']] == [{}, {'CF': 30}, {}]
    assert [x['ahead'] for x in r['per_day']] == [{}, {'CF': 20}, {'CF': 5}]
    assert units(r, 'SML') == [0, 0, 5]                  # day 2 is full: the small BoM does not jump the light one
    f = r['fit']
    assert r['kpis']['plan_method'] == 'fit_nesting' and f['ahead_units'] == {'CF': 25, 'TC': 0, 'TN': 0, 'CB': 0}
    assert f['over_units'] == {'CF': 30, 'TC': 0, 'TN': 0, 'CB': 0}
    assert f['later_sets'] == 10 and f['days_before'] == 4 and f['days_after'] == 3
    assert r['fit']['later'] == [dict(model='BIG', so='S-BIG', mo='MO-BIG', assy='CF', units=10, was='05-Dec Sat', now='06-Dec Sun')]


def test_a_whole_later_bom_comes_forward_when_it_fits():
    O, rate = floor_case()
    r = solve(O, rate, sheets=12)
    # day 1: 24 heavy units = 12 sheets; day 2: 6 heavy + 24 light = 5.4 sheets, the rest of the light BoM (3.6) and
    # then the whole small BoM (1 sheet), which by_model cut on the last day
    assert units(r, 'BIG') == [24, 6] and units(r, 'LGT') == [0, 60] and units(r, 'SML') == [0, 5]
    assert r['per_day'][1]['over'] == {'CF': 41} and r['per_day'][1]['ahead'] == {'CF': 35} and r['per_day'][1]['net'] == 10.0


def test_a_set_due_on_its_day_is_not_made_late_by_a_waiting_set_that_has_room():
    # one model, a backlog line and a line due much later, cut together on day 1 by by_model (20 units, 10 sheets, of
    # which the limit leaves 10 units waiting); day 2 is another BoM's last day (30 units, 9 sheets)
    O, rate = [], {}
    def o(m, line, n, due, sheets, kind='day'):
        O.append(dict(model=m, so='S-' + line, mo='MO-' + line, open={'CF': n}, due_given=due, kind=kind, src='test', row=len(O) + 1))
        rate[(m, 'CF')] = {BLK: sheets}
    o('M', 'M1', 10, D0, 0.5, 'balance wk49'); o('M', 'M2', 20, D0 + dt.timedelta(days=9), 0.5); o('B', 'B1', 30, D0 + dt.timedelta(days=1), 0.3)
    line = lambda rep, mo: [sum(u['units'] for u in v if u['mo'] == mo) for v in rep['sched'].values()]
    b = solve(O, rate, 'by_model'); r = solve(O, rate)
    assert line(b, 'MO-M2') == [20, 0] and line(b, 'MO-B1') == [0, 30]
    # day 2 cuts its own due BoM first (all 30 units, on time); the waiting line has days to spare: 2 of its units fill
    # the day's last sheet over the units, the other 8 go a day further
    assert line(r, 'MO-B1') == [0, 30, 0] and line(r, 'MO-M2') == [10, 2, 8]
    assert [x['over'] for x in r['per_day']] == [{}, {'CF': 2}, {}] and [x['ahead'] for x in r['per_day']] == [{}, {}, {}]
    assert r['fit']['later_sets'] == 10 and {x['mo'] for x in r['fit']['later']} == {'MO-M2'}


def test_nothing_is_later_than_by_model_but_what_the_limit_moved():
    def days_of(rep):                                    # an order line's assembly -> the day of each of its units
        out = {}
        for d, rows in enumerate(rep['sched'].values()):
            for y in rows: out.setdefault((y['model'], y['so'], y['mo'], y['assy']), []).extend([d] * y['units'])
        return out
    b = T.run(params={'plan_method': 'by_model'}); was = days_of(b)
    for sheets in (500, 12, 8):
        r = T.run(params={'plan_method': 'fit_nesting', 'fit': {'sheets_per_day': sheets}}); now = days_of(r); f = r['fit']
        assert set(was) == set(now) and all(len(was[k]) == len(now[k]) for k in was)       # every unit once
        assert f['later_sets'] == sum(x['units'] for x in r['fit']['later'])               # what the limit moved is listed
        if sheets == 500:                                # the limit never binds: no unit of any line is later
            assert f['later_sets'] == 0 and all(n <= w for k in was for w, n in zip(sorted(was[k]), sorted(now[k])))
            assert r['kpis']['late_unit_days'] <= b['kpis']['late_unit_days']
        else: assert f['later_sets'] > 0 and f['days_after'] >= f['days_before']
        for x in r['per_day']: assert x['net'] <= sheets + 0.01, (sheets, x)


def test_the_other_methods_plan_as_before():
    a = T.run(params={'plan_method': 'by_model'})
    assert 'fit' not in a and 'fit' not in a['kpis'] and all('ahead' not in x for x in a['per_day'])
    assert 'fit' not in S.capacity_of({'plan_method': 'by_model', 'fit': {'sheets_per_day': 5}})        # only the method reads it
    assert S.capacity_of({'plan_method': 'fit_nesting', 'fit': {'sheets_per_day': 5}})['fit'] == {'sheets_per_day': 5}
    assert S.FIT not in S.PLAN_METHODS                   # the manual session and verify_plan go over PLAN_METHODS


def test_same_inputs_same_plan():
    O, rate = floor_case()
    a = solve(O, rate); b = solve(O, rate)
    assert a['sched'] == b['sched'] and a['fit'] == b['fit']


def test_a_unit_bigger_than_a_day_is_still_cut():
    O = [dict(model='HUGE', so='S', mo='MO', open={'CF': 2}, due_given=D0, kind='day', src='test', row=1)]
    r = solve(O, {('HUGE', 'CF'): {BLK: 12.0}}, sheets=10)
    assert units(r, 'HUGE') == [1, 1] and [x['net'] for x in r['per_day']] == [12.0, 12.0]


def test_a_day_with_typed_units_takes_nothing_forward():
    O, rate = floor_case()
    r = solve(O, rate, capacity_overrides=[dict(date='2026-12-06', units={'CF': 30})])
    assert r['per_day'][1]['ahead'] == {} and units(r, 'LGT')[1] == 20          # its 30 units: 10 heavy + 20 light
    assert sum(units(r, 'LGT')) == 60 and sum(units(r, 'BIG')) == 30


def test_a_set_is_not_brought_onto_a_day_it_is_not_allowed_on():
    O, rate = floor_case()
    rate[('SML', 'CF')] = {'MS HR|5.0|1500x3000': 0.2}                          # its plate is not in store before Tuesday
    r = solve(O, rate, sheets=12, scenario=dict(shortage=[dict(material='MS HR', thk=5, size='1500x3000', until='2026-12-08')]))
    assert units(r, 'SML')[:2] == [0, 0] and sum(units(r, 'SML')) == 5
    assert list(r['sched'])[[n > 0 for n in units(r, 'SML')].index(True)] >= '08-Dec Tue'


def test_a_set_is_not_brought_onto_a_day_its_laser_is_down():
    import laser_down as LD
    O, rate = floor_case()
    rate[('SML', 'CF')] = {'MS HR|5.0|1500x3000': 0.2}
    D1 = D0 + dt.timedelta(days=1)                       # ADR 0056: no laser up cuts 5 mm on Sunday
    laser = LD.LaserDown({D1: frozenset({5.0})}, {('SML', 'CF'): frozenset({5.0})}, [('BOD1', D1, D1)])
    P = dict(plan_method='fit_nesting', fit={'sheets_per_day': 12})
    r = S.solve(O, {}, rate, D0, (), None, None, lambda m, s: '-', lambda *a: None, 4, laser=laser, **S.capacity_of(P))
    assert units(r, 'LGT')[1] == 60                      # the light BoM still comes forward onto Sunday
    assert units(r, 'SML')[:2] == [0, 0] and sum(units(r, 'SML')) == 5          # the small one does not (it did, two tests above)


def test_settings():
    assert FN.params(None) == dict(sheets_per_day=90, change_min=15)
    assert FN.params({'sheets_per_day': '75', 'change_min': 12.5}) == dict(sheets_per_day=75, change_min=12.5)
    for bad in ({'sheets_per_day': 0}, {'sheets_per_day': 80.5}, {'sheets_per_day': 501}, {'change_min': -1}, {'change_min': 'x'}, {'hours': 3}):
        with pytest.raises(ValueError): FN.params(bad)


def test_the_days_for_the_operator_and_the_days_that_would_nest_badly():
    O, rate = floor_case()
    r = solve(O, rate)
    sheet = lambda day, util: dict(day=day, size='1220x2440', util=util)
    pv = dict(blocks=[dict(day='05-Dec Sat', sheets=12, programs=3), dict(day='06-Dec Sun', sheets=8, programs=5), dict(day='06-Dec Sun', sheets=2, programs=1)],
              sheets=[sheet('05-Dec Sat', 80.0)] * 12 + [sheet('06-Dec Sun', 55.0)] * 10)
    c = FN.day_check(r, pv)
    assert c['sheets_per_day'] == 10 and c['change_min'] == 15 and c['later_sets'] == 10
    d = {x['day']: x for x in c['days']}
    assert d['05-Dec Sat']['expected'] == dict(sheets=12, use_pct=80.0, programs=3, change_h=0.8) and d['05-Dec Sat']['flags'] == ['over_limit']
    assert d['06-Dec Sun']['expected'] == dict(sheets=10, use_pct=55.0, programs=6, change_h=1.5) and d['06-Dec Sun']['flags'] == ['low_use']
    assert d['06-Dec Sun']['ahead'] == {'CF': 20} and d['06-Dec Sun']['over'] == {'CF': 30} and d['07-Dec Mon']['expected'] is None and d['07-Dec Mon']['flags'] == []
    assert len(c['warnings']) == 2 and c['warnings'][0].startswith('05-Dec Sat: 12 expected sheets')
    assert FN.day_check(r, None)['warnings'] == [] and all(x['expected'] is None for x in FN.day_check(r, None)['days'])


# ---------------------------------------------------------------- ADR 0069 (#517): the plan's own inputs on its order lines
def picks_case():
    """an old balance of 30 units (a day's worth), a week order of 30 due on day 3 and a small order of 10 due last"""
    O, rate = [], {}
    def o(m, units, due, kind='day'):
        O.append(dict(model=m, so='S-' + m, mo='MO-' + m, open={'CF': units}, due_given=due, kind=kind, src='test', row=len(O) + 1))
        rate[(m, 'CF')] = {BLK: 0.1}
    o('OLD', 30, D0 - dt.timedelta(days=7), 'balance wk49')
    o('WEEK', 30, D0 + dt.timedelta(days=2))
    o('NEW', 10, D0 + dt.timedelta(days=9))
    return O, rate


def fit(O, rate, **f):
    P = dict(plan_method='fit_nesting', fit=dict(sheets_per_day=3, **f))       # 3 sheets = the day's 30 units: nothing comes forward
    cap, short = S.scenario_args(P)
    return S.solve(O, {}, rate, D0, (), cap, short, lambda m, s: '-', lambda *a: None, 4, **S.capacity_of(P))


NEW = dict(model='NEW', so='S-NEW', mo='MO-NEW')


def test_an_order_picked_first_is_cut_before_the_older_backlog():
    O, rate = picks_case()
    b = fit(O, rate); r = fit(O, rate, orders_first=[NEW])
    assert units(b, 'OLD')[0] == 30 and units(b, 'NEW')[0] == 0            # backlog first: the balance fills day 1
    assert units(r, 'NEW')[0] == 10 and units(r, 'OLD')[:2] == [20, 10]    # the order first, then the balance
    p = r['fit']['picks']
    assert p['orders_first'] == [dict(NEW, units={'CF': 10}, first_day='05-Dec Sat', last_day='05-Dec Sat', late=0)] and p['oven_days'] == [] and p['left_out'] == []


def test_orders_first_go_in_the_order_picked():
    O, rate = picks_case()
    week = dict(model='WEEK', so='S-WEEK', mo='MO-WEEK')
    r = fit(O, rate, orders_first=[week, NEW])
    assert units(r, 'WEEK')[0] == 30 and units(r, 'NEW')[:2] == [0, 10]    # 30 a day: the first pick fills day 1
    r = fit(O, rate, orders_first=[NEW, week])
    assert units(r, 'NEW')[0] == 10 and units(r, 'WEEK')[:2] == [20, 10]


def test_an_oven_day_typed_for_the_plan_moves_the_line_and_the_sheet_keeps_its_own():
    O, rate = picks_case(); before = [dict(o) for o in O]
    b = fit(O, rate)
    assert units(b, 'NEW')[:2] == [0, 0]                                   # due last: after the balance and the week order
    day = D0 + dt.timedelta(days=5)                                        # oven Thu 10-Dec -> cutting due Sun 06-Dec (lead 4)
    r = fit(O, rate, oven_days=[dict(NEW, day=str(day))])
    assert sum(units(r, 'NEW')[:2]) == 10                                  # on time for the typed day
    p = r['fit']['picks']['oven_days']
    assert p == [dict(NEW, day='2026-12-10', units={'CF': 10}, first_day=p[0]['first_day'], last_day='06-Dec Sun', late=0, cut_due='2026-12-06',
                      sheet_due=[str(D0 + dt.timedelta(days=9))])]
    assert O == before                                                     # the orders (the weekly sheet's days) are not touched


def test_a_typed_oven_day_on_a_balance_line_is_its_date_among_the_backlog():
    O, rate = picks_case(); old = dict(model='OLD', so='S-OLD', mo='MO-OLD')
    O.append(dict(model='OLDER', so='S-OLDER', mo='MO-OLDER', open={'CF': 30}, due_given=D0 - dt.timedelta(days=14), kind='balance wk48', src='test', row=9))
    rate[('OLDER', 'CF')] = {BLK: 0.1}
    b = fit(O, rate)
    assert units(b, 'OLDER')[0] == 30 and units(b, 'OLD')[:2] == [0, 30]            # the backlog oldest first
    r = fit(O, rate, oven_days=[dict(old, day=str(D0 - dt.timedelta(days=17)))])    # its cutting due is now the older one
    assert units(r, 'OLD')[0] == 30 and units(r, 'OLDER')[:2] == [0, 30]
    r = fit(O, rate, oven_days=[dict(old, day=str(D0 + dt.timedelta(days=20)))])    # a far day: still backlog, before the week's lines
    assert units(r, 'OLD')[:2] == [0, 30] and units(r, 'WEEK')[:2] == [0, 0] and r['fit']['picks']['oven_days'][0]['late'] == 0


def test_the_price_of_the_picks_is_listed():
    O, rate = picks_case()
    r = fit(O, rate, oven_days=[dict(NEW, day=str(D0 + dt.timedelta(days=4)))])    # cutting due = day 1, which the balance fills
    p = r['fit']['picks']
    assert p['late_units_without'] == 30                                   # the balance is past due either way
    assert p['late_units'] == p['late_units_without'] + sum(x['late'] - x['late_without'] for x in p['later'])
    assert all(x['late'] > x['late_without'] for x in p['later'])
    # a promise the plan cannot keep is said on its line: the units cut after the typed day's cutting due
    line = p['oven_days'][0]
    assert (line['cut_due'], line['first_day'], line['late']) == (str(D0), '06-Dec Sun', 10)      # due on day 1, cut on day 2: all 10 late


def test_without_picks_the_plan_is_the_same_and_says_nothing_of_them():
    O, rate = picks_case()
    a = fit(O, rate); b = fit(O, rate, orders_first=[], oven_days=[])
    assert a['sched'] == b['sched'] and 'picks' not in a['fit'] and 'picks' not in b['fit']
    by = solve(O, rate, 'by_model')                                        # another method never reads them
    assert by['sched'] == solve(O, rate, 'by_model')['sched']


def test_a_picked_line_the_plan_has_nothing_to_cut_for_is_left_out_and_named():
    O, rate = picks_case(); gone = dict(model='GONE', so='S-GONE', mo='MO-GONE')      # cut already: the build left the order out
    a = fit(O, rate); r = fit(O, rate, orders_first=[gone], oven_days=[dict(gone, day='2026-12-10')])
    assert r['sched'] == a['sched']                                        # the plan is made without it
    p = r['fit']['picks']
    assert p['left_out'] == [gone] and p['orders_first'] == [] and p['oven_days'] == [] and p['late_units'] == p['late_units_without']
    p = fit(O, rate, orders_first=[gone, NEW])['fit']['picks']             # the others keep their place
    assert p['left_out'] == [gone] and [x['mo'] for x in p['orders_first']] == ['MO-NEW']


@pytest.mark.parametrize('bad', [
    dict(orders_first=[NEW, NEW]),                                         # twice
    dict(oven_days=[dict(NEW, day='10/12/2026')]),                         # not a date
    dict(oven_days=[NEW]),                                                 # no day
    dict(orders_first='NEW'),                                              # not a list
])
def test_a_wrong_pick_is_refused(bad):
    O, rate = picks_case()
    with pytest.raises(ValueError, match='fit (orders_first|oven_days)'): fit(O, rate, **bad)
