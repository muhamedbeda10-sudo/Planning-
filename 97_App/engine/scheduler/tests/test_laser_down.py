# ADR 0056 (#496): a laser down in the What-if. laser_down.closed = the plate thicknesses no laser up cuts on a date; the
# scheduler keeps a set with a Bodor part of such a thickness off that date (the plan method places it on another day),
# and leaves every other set where the plan puts it. A thickness no active laser cuts at all is never closed (ADR 0054).
import datetime as dt, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault('ATC_ENGINE', os.path.normpath(os.path.join(HERE, '..', '..')))
import pandas as pd
import pytest
import laser_down as LD
import scheduler as S

D0 = dt.date(2026, 12, 13)                    # a Sunday
D1, D2 = D0 + dt.timedelta(days=1), D0 + dt.timedelta(days=2)
# Plant setup as the build reads it: BOD1 (the 6 kW) open, BOD2 (the 3 kW) up to 5 mm
MS = LD.machines()._records({'BOD1': dict(active=True, thk=[None, None]), 'BOD2': dict(active=True, thk=[None, 5])})
THK = [3.0, 5.0, 8.0, 16.0]


def wins(*rows):
    return LD.windows(dict(laser_down=[dict(machine=c, **{'from': str(a), 'to': str(b)}) for c, a, b in rows]))


def test_the_thick_plates_close_when_the_only_laser_for_them_is_down():
    assert LD.closed(wins(('BOD1', D0, D1)), MS, THK, [D0, D1, D2]) == {D0: frozenset({8.0, 16.0}), D1: frozenset({8.0, 16.0})}


def test_nothing_closes_when_the_laser_left_cuts_everything():
    assert LD.closed(wins(('BOD2', D0, D0)), MS, THK, [D0]) == {}


def test_both_lasers_down_close_every_laser_thickness():
    assert LD.closed(wins(('BOD1', D0, D0), ('bod2', D0, D0)), MS, THK, [D0]) == {D0: frozenset(THK)}


def test_no_plant_setup_means_both_lasers_cut_everything():
    assert LD.closed(wins(('BOD1', D0, D0)), None, THK, [D0]) == {}
    assert LD.closed(wins(('BOD1', D0, D0), ('BOD2', D0, D0)), None, THK, [D0]) == {D0: frozenset(THK)}


def test_a_thickness_no_active_laser_cuts_is_never_closed():
    ms = LD.machines()._records({'BOD1': dict(active=True, thk=[None, 10]), 'BOD2': dict(active=True, thk=[None, 5])})
    assert LD.closed(wins(('BOD1', D0, D0)), ms, THK, [D0]) == {D0: frozenset({8.0})}       # 16 mm: ADR 0054 flags it


def test_the_only_active_laser_down_closes_all():
    ms = LD.machines()._records({'BOD1': dict(active=True, thk=[None, None]), 'BOD2': dict(active=False, thk=[None, None])})
    assert LD.closed(wins(('BOD1', D0, D0)), ms, THK, [D0]) == {D0: frozenset(THK)}
    assert LD.closed(wins(('BOD2', D0, D0)), ms, THK, [D0]) == {}          # an inactive laser down changes nothing


@pytest.mark.parametrize('row,msg', [
    (dict(machine='HEG', **{'from': '2026-12-13', 'to': '2026-12-13'}), 'not a laser plan code'),
    (dict(machine='BOD1', **{'from': '2026-12-14', 'to': '2026-12-13'}), 'is before'),
    (dict(machine='BOD1', **{'from': 'x', 'to': '2026-12-13'}), 'must be dates'),
    ('BOD1', 'give {machine, from, to}'),
])
def test_a_wrong_row_stops_the_run(row, msg):
    with pytest.raises(SystemExit, match=msg):
        LD.windows(dict(laser_down=[row]))


def test_set_thicknesses_come_from_the_bodor_rows():
    L = pd.DataFrame([dict(model='A', assy='CF', machine='Bodor 1', thk=8.0, qty=4), dict(model='A', assy='CF', machine='Hegstar', thk=16.0, qty=2),
                      dict(model='A', assy='TN', machine='Bodor 2', thk=3.0, qty=1), dict(model='A', assy='TN', machine='Bodor 2', thk=5.0, qty=0)])
    assert LD.set_thk(L) == {('A', 'CF'): frozenset({8.0}), ('A', 'TN'): frozenset({3.0})}


def orders():
    O = []
    for m in ('THICK', 'THIN'):
        O.append(dict(model=m, so='S', mo='MO' + m, open={'CF': 10, 'TC': 10, 'TN': 10}, due_given=D2, kind='day', src='test', row=len(O) + 1))
    rate = {(m, a): {f'MS HR|{3.0 if m == "THIN" else 8.0}|1500x3000': 0.2} for m in ('THICK', 'THIN') for a in S.ASSY}
    thk = {(m, a): frozenset({3.0 if m == 'THIN' else 8.0}) for m in ('THICK', 'THIN') for a in ('CF', 'TC', 'TN')}
    return O, rate, thk


def by_day(rep):
    return {d: {u['model'] for u in v} for d, v in rep['sched'].items()}


def test_the_scheduler_moves_only_the_sets_a_laser_down_cannot_cut():
    O, rate, thk = orders()
    laser = LD.LaserDown(LD.closed(wins(('BOD1', D0, D0)), MS, [3.0, 8.0], [D0]), thk, wins(('BOD1', D0, D0)))
    args = (O, {}, rate, D0, (), None, None, lambda m, s: '-', lambda *a: None, 0)
    base = S.solve(*args)
    down = S.solve(*args, laser=laser)
    first = S.label(D0)
    assert 'THICK' in by_day(base)[first]
    assert 'THICK' not in by_day(down).get(first, set()) and 'THIN' in by_day(down)[first]
    assert sum(u['units'] for v in down['sched'].values() for u in v) == sum(u['units'] for v in base['sched'].values() for u in v)
    assert down['kpis']['laser_down']['closed'] == {str(D0): [8.0]}
    assert base['kpis']['laser_down'] is None


def test_a_manual_layout_on_a_closed_day_is_an_error():
    import manual as M
    O, rate, thk = orders()
    laser = LD.LaserDown({D0: frozenset({8.0})}, thk, wins(('BOD1', D0, D0)))
    sets = S.make_sets(O, {}, (), 0)
    layout = {str(D0): [dict(model='THICK', so='S', mo='MOTHICK', CF=1, TC=0, TN=0, CB=0)]}
    rep = M.evaluate(sets, rate, D0, layout, laser=laser)
    assert any(i['rule'] == 'laser_down' for i in rep['issues']) and not rep['ok']


def test_kept_in_a_session_and_read_back():
    O, rate, thk = orders()
    x = LD.LaserDown({D0: frozenset({8.0})}, thk, wins(('BOD1', D0, D1)))
    y = LD.from_json(LD.to_json(x))
    assert (y.closed, y.thk, y.wins) == (x.closed, x.thk, x.wins)
    assert LD.from_json(LD.to_json(None)) is None
