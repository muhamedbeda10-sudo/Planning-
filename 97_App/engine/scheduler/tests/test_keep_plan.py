# D253: a running plan with a laser down or an urgent order in it, changed as little as it can be (keep_plan.py). The days here are
# plain: 30 units of each assembly, Fridays off, every model cut by the first laser alone unless a test says so.
import datetime as dt, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault('ATC_ENGINE', os.path.normpath(os.path.join(HERE, '..', '..')))
import pytest
import keep_plan as K

DAYS = [dt.date(2026, 12, 12) + dt.timedelta(days=i) for i in (0, 1, 2, 3, 4, 5, 7, 8)]       # Saturday to Thursday, Saturday, Sunday
A, B, C, D, E = map(str, DAYS[:5])


class Days:
    """what keep_plan asks of a scheduler Problem"""
    dates, week_end = DAYS, DAYS[5]
    def __init__(self, cap=30, shut=()): self.cap, self.shut = cap, set(shut)      # shut: (model, day)
    def day_units(self, d): return dict.fromkeys(K.ASSY, self.cap)
    def due_index(self, day): return max((i for i, x in enumerate(self.dates) if x <= day), default=-1)
    def allowed(self, i, d): return (self.model[i], str(self.dates[d])) not in self.shut


def row(m, n, tc=None, cb=0): return dict(model=m, so='S', mo='MO/' + m, CF=n, TC=n if tc is None else tc, TN=n, CB=cb)


def change(P, before, due=None, first=A, units=None, urgent=()):
    """units = {model: units still to cut} when it is not what `before` holds"""
    need = units or {}
    if not units:
        for rows in before.values():
            for r in rows: need[r['model']] = max(need.get(r['model'], 0), 0) + r['CF']
    U = [dict(i=0, model=m, so='S', mo='MO/' + m, assy=(a,), due_min=dt.date.fromisoformat((due or {}).get(m, C))) for m, n in need.items() for a in K.MAIN for _ in range(n)]
    for i, u in enumerate(U): u['i'] = i
    P.model = [u['model'] for u in U]
    return K.change(P, U, before, dt.date.fromisoformat(first), [((m, 'S', 'MO/' + m), dt.date.fromisoformat(d)) for m, d in urgent])


def days(layout): return {(d, r['model']): r['CF'] for d, rows in layout.items() for r in rows}


def test_nothing_new_changes_nothing():
    was = {A: [row('M1', 20), row('M2', 10)], B: [row('M1', 5), row('M3', 25)]}
    assert days(change(Days(), was)) == days(was)


def test_a_laser_down_moves_what_it_alone_cuts_and_fills_its_place():
    out = days(change(Days(shut={('M1', A)}), {A: [row('M1', 10), row('M2', 20)], B: [row('M3', 30)], C: [row('M4', 5)]}))
    assert out == {(A, 'M2'): 20, (A, 'M3'): 10, (B, 'M1'): 10, (B, 'M3'): 20, (C, 'M4'): 5}      # a day of room taken back: nobody but M1 ends later


def test_as_few_orders_as_possible_end_later():
    # B holds 10 too many: M3 has units on C anyway, so M3 goes on, and nobody else ends later
    was = {A: [row('M1', 10)], B: [row('M2', 15), row('M3', 15)], C: [row('M3', 5)]}
    out = days(change(Days(shut={('M1', A), ('M2', A), ('M3', A)}), was, due=dict(M2=E, M3=A)))
    assert out == {(B, 'M1'): 10, (B, 'M2'): 15, (B, 'M3'): 5, (C, 'M3'): 15}


def test_a_laser_down_for_days_waits_for_the_first_day_it_is_back():
    out = days(change(Days(shut={('M1', A), ('M1', B)}), {A: [row('M1', 4)], B: [row('M2', 3)]}))
    assert out == {(A, 'M2'): 3, (C, 'M1'): 4}


def test_an_urgent_order_goes_before_the_overdue_ones():
    out = days(change(Days(), {A: [row('OLD', 30)], B: [row('M2', 5)]}, due=dict(OLD='2026-12-01'), units=dict(OLD=30, M2=5, NEW=3), urgent=[('NEW', A)]))
    assert out == {(A, 'NEW'): 3, (A, 'OLD'): 27, (B, 'OLD'): 3, (B, 'M2'): 5}


def test_an_order_of_the_plan_marked_urgent_comes_forward():
    out = days(change(Days(), {A: [row('M1', 30)], B: [row('M2', 5)]}, urgent=[('M2', A)]))
    assert out == {(A, 'M2'): 5, (A, 'M1'): 25, (B, 'M1'): 5}


def test_an_urgent_order_waits_for_the_day_a_laser_can_cut_it():
    assert days(change(Days(shut={('M2', A)}), {A: [row('M1', 30)], C: [row('M2', 5)]}, urgent=[('M2', A)])) == {(A, 'M1'): 30, (B, 'M2'): 5}


def test_what_a_day_gone_by_owes_comes_first_and_what_was_cut_does_not_come():
    was = {A: [row('M1', 6)], B: [row('M1', 4), row('M2', 5)], C: [row('M2', 5)]}
    P = Days(); P.dates = DAYS[1:]
    out = days(change(P, was, first=B, units=dict(M1=7, M2=8)))                # 3 of M1 were cut on A, 2 of M2 ahead
    assert out == {(B, 'M1'): 7, (B, 'M2'): 3, (C, 'M2'): 5}


def test_a_tank_and_its_cover_move_together_and_every_unit_stays():
    was = {A: [row('M1', 10, cb=3)], B: [row('M2', 30)], C: [row('M3', 30)], D: [row('M4', 30)]}
    P = Days(shut={('M1', A)}); out = change(P, was)
    for d, rows in out.items():
        for r in rows: assert r['CF'] == r['TC'] == r['TN']
        assert sum(r['CF'] for r in rows) <= 30
    n = {}
    for (_, m), q in days(out).items(): n[m] = n.get(m, 0) + q
    assert n == dict(M1=10, M2=30, M3=30, M4=30)


def test_an_order_marked_before_and_cut_by_now_stops_nothing():
    import change_plan as C
    old, new = ('M1', 'URGENT', '-'), ('M2', 'S', 'MO/M2'); marks = {C.S.plain_line(old): 1, C.S.plain_line(new): 2}; here = {C.S.plain_line(new)}
    assert C.still(here, marks, []) == ({C.S.plain_line(new): 2}, [])
    assert C.still(here, marks, [list(new)]) == ({C.S.plain_line(new): 2}, [])
    assert C.still(here, marks, [['M1', 'URGENT', '']])[1] == [C.S.plain_line(old)] == C.still(here, marks)[1]


def test_the_names_of_who_ends_later():
    before, after = {A: [row('M1', 5)], B: [row('M2', 5)], '': [row('M3', 1)]}, {A: [row('M2', 5)], '2026-12-19': [row('M1', 5), row('M3', 1)], B: [row('NEW', 2)]}
    got = {r['model']: r for r in K.orders(before, after, {('M1', 'S', 'MO/M1'): DAYS[1]}, str(DAYS[5]), [(('NEW', 'S', 'MO/NEW'), DAYS[1])])}
    assert set(got) == {'M1', 'M2', 'NEW'}                                      # M3 was past the week, and still is
    assert (got['M1']['days'], got['M1']['late']) == (6, 5) and got['M2']['days'] == -1 and got['NEW']['new'] and got['NEW']['urgent']
