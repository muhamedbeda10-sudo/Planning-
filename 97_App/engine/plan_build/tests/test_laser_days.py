# ADR 0056 (#496): a laser down in the What-if. plan.py's day share leaves the lasers laser_down.json names for that
# day out (every laser down = on all of them, flagged); laser_days gives the What-if each laser's day the same way.
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pandas as pd
from test_active_machines import CT, DAY, MC, _assign, _lasers, _Minutes
import laser_days as LY


def _down(tmp_path, days):
    (tmp_path / 'laser_down.json').write_text(json.dumps(days))


def test_a_laser_down_that_day_gets_no_work(tmp_path, monkeypatch):
    _down(tmp_path, {'Sun': ['BOD1']})
    g = _assign(tmp_path, monkeypatch, _lasers())
    assert set(g['L'].machine) == {'Bodor 2'}
    assert g['load']['Sun']['Bodor 1'] == 0 and g['load']['Sun']['Bodor 2'] > 0


def test_another_day_down_changes_nothing(tmp_path, monkeypatch):
    _down(tmp_path, {'Mon': ['BOD1']})
    g = _assign(tmp_path, monkeypatch, _lasers())
    assert set(g['L'].machine) == {'Bodor 1', 'Bodor 2'} and not g['flags']


def test_every_laser_down_is_flagged(tmp_path, monkeypatch):
    _down(tmp_path, {'Sun': ['BOD1', 'BOD2']})
    g = _assign(tmp_path, monkeypatch, _lasers())
    assert ('Sun', '', '', '', 'no laser up (laser down in the What-if)', 0, 0) in g['flags']


def _rows():
    D = pd.DataFrame(dict(DAY, day='Sun', size='1220x2440', mat='MS HR', qty=[10, 4, 6, 2, 8, 1]))
    return pd.concat([D, D.assign(day='Mon')], ignore_index=True).assign(std=lambda x: x.sheets)


def _share(monkeypatch, ms, down, rows=None, split=False):
    monkeypatch.setattr(CT, 'geometry', lambda L: [(std, 0) for std in L['std']])
    monkeypatch.setattr(LY.CT, 'Timer', _Minutes().Timer)
    return LY.share(_rows() if rows is None else rows, MC._records(ms), down, split)


def test_the_what_if_day_puts_nothing_on_the_laser_down(monkeypatch):
    D, rows, nocut, notes = _share(monkeypatch, _lasers(), {'Sun': ['BOD2']})
    assert set(D[D.day == 'Sun'].machine) == {'Bodor 1'} and set(D[D.day == 'Mon'].machine) == {'Bodor 1', 'Bodor 2'}
    sun = [r for r in rows if r['day'] == 'Sun']
    assert [(r['laser'], r['down']) for r in sun] == [('BOD1', False), ('BOD2', True)]
    assert sun[0]['sheets'] == round(sum(DAY['sheets']), 2) and sun[0]['pieces'] == 31 and sun[1]['sheets'] == 0
    assert nocut == [] and notes['params'] is True


def test_a_plate_only_the_laser_down_cuts_is_listed_not_cut(monkeypatch):
    D, rows, nocut, _ = _share(monkeypatch, _lasers(BOD2=[None, 5]), {'Sun': ['BOD1']})
    assert [(r['day'], r['model'], r['thk']) for r in nocut] == [('Sun', 'M2', 6.0), ('Sun', 'M4', 8.0)]
    assert [(r['laser'], r['down'], r['sheets']) for r in rows if r['day'] == 'Sun'] == [('BOD1', True, 0), ('BOD2', False, 18.0)]


def test_every_laser_down_lists_the_whole_day(monkeypatch):
    D, rows, nocut, _ = _share(monkeypatch, _lasers(), {'Sun': ['BOD1', 'BOD2']})
    sun = [r for r in rows if r['day'] == 'Sun']
    assert all(r['down'] and r['sheets'] == 0 for r in sun) and len(sun) == 2
    assert len(nocut) == 6 and {r['why'] for r in nocut} == {'no laser up'}
