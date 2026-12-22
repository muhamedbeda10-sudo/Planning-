# #559: the rough nesting of a plan's days reads the rows on the lasers the build nests them on. A plan that splits a
# heavy group between the lasers by units (the method Fit the nesting, ADR 0070) is previewed on each day's own laser
# share, a split group as two blocks; a plan of any other method keeps the lasers of the rates pass, as before.
#   laser_days.plan_rows   the one step (the build's preview, the methods compared)
#   cut_time.ahead_rows    the build's ledger: the rows that lost pieces cut already and keep some (plan.py's `left`)
#   nest_preview.py        the build's preview reads the plan's machines, lasers down, split and rows cut already
#   simulate.nest_view     the scheduler's preview of the base schedule (the methods compared)
# Fixture = the plan rows of 06-Dec + 07-Dec of an app run (test_batch_study.fixture), nested with rectangles.
#   python -m pytest engine/plan_build/tests/test_preview_rows.py
import json, os, runpy, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), 'scheduler'))
import pytest
from test_active_machines import CT, MC, PLAN, _lasers, _Minutes
from test_batch_study import D2 as MON, fixture
import laser_days as LY, nest_preview as NV

HEAVY = ('44003E19M14', 5.0)             # most of Monday's laser work: the group a plan that splits shares between the lasers
BOTH = set(MC.BODORS)
KEY = ('model', 'so', 'mo', 'assy', 'part')


@pytest.fixture(autouse=True)
def no_pull(monkeypatch):
    """nothing is pulled ahead here, so a day's sheets hold that day's pieces only"""
    monkeypatch.setattr(NV.N, 'PULL_SCOPE', 'same_model_fillers'); monkeypatch.setattr(NV.N, 'pull_rank', lambda *a, **k: None)


@pytest.fixture
def week(monkeypatch):
    """-> (rates rows, schedule) of the two days; the lasers' minutes are the test's own (a row's sheets x the minutes
    a sheet of its thickness)"""
    monkeypatch.setattr(CT, 'geometry', lambda L: [(std, 0) for std in L['std']])
    monkeypatch.setattr(CT, 'Timer', _Minutes().Timer)
    return fixture()


def _on(rows, day, group=HEAVY):
    return set(rows[(rows.day == day) & (rows.model == group[0]) & (rows.thk == group[1])].machine)


def _blocks(pv, day, thk=HEAVY[1]):
    """the lasers of the day's blocks of this thickness"""
    return {b['machine'] for b in pv['blocks'] if b['day'] == day and b['thk'] == thk}


def _pieces(pv):
    out = {}
    for s in pv['sheets']:
        for p in s['parts']: out[(s['day'], p['model'], p['assy'], p['part'])] = out.get((s['day'], p['model'], p['assy'], p['part']), 0) + p['qty']
    return out


def _heavy_row(R, S):
    """by_units' key of a row of the heavy group on Monday"""
    r = NV.day_rows(R, S)[lambda x: (x.day == MON) & (x.model == HEAVY[0]) & (x.thk == HEAVY[1])].iloc[0]
    return tuple(r[k] for k in KEY)


def test_a_plan_that_does_not_split_keeps_the_lasers_of_the_rates_pass(week, monkeypatch):
    R, S = week
    monkeypatch.setattr(LY, 'share', lambda *a, **k: pytest.fail('a plan that does not split is not shared again'))
    rows = LY.plan_rows(R, S, MC._records(_lasers()), {MON: ['BOD2']})
    assert rows.equals(NV.day_rows(R, S)) and _on(rows, MON) == {'Bodor 2'}


def test_a_plan_that_splits_is_previewed_on_each_days_own_lasers(week):
    R, S = week
    rows = LY.plan_rows(R, S, MC._records(_lasers()), split=True); was = rows.copy()
    assert _on(rows, MON) == BOTH and set(rows[rows.day == MON].machine) == BOTH
    whole, split = NV.preview(R, S), NV.preview(None, None, rows=rows)
    assert _blocks(whole, MON) == {'Bodor 2'} and _blocks(split, MON) == BOTH    # the split group: two blocks
    assert _pieces(split) == _pieces(whole)                                      # the same pieces on the same days
    assert rows.equals(was)                                                      # the rows can be nested again


def test_the_lasers_down_and_the_rows_cut_already_are_the_builds(week):
    R, S = week; ms = MC._records(_lasers()); key = _heavy_row(R, S)
    assert set(LY.plan_rows(R, S, ms, {MON: ['BOD1']}, True)[lambda x: x.day == MON].machine) == {'Bodor 2'}
    on = lambda ahead: _on(LY.plan_rows(R, S, ms, None, True, ahead), MON)
    assert len(on({MON: {key}})) == 1                    # a row that lost pieces cut already: its group stays whole, as in the build
    assert on({'06-Dec Sun': {key}}) == BOTH             # cut already on another day's rows


def test_the_ledger_names_the_laser_rows_that_lost_pieces_and_keep_some():
    wall = dict(day='Sun', model='A', so='S1', mo='MO1', assy='TN', part='Wall')
    led = [dict(wall, pieces=4, left=2), dict(wall, pieces=2, left=2),                     # two takes from the part's rows
           dict(wall, part='Cover', pieces=3, left=0),                                     # cut already in full: no row left in the build
           dict(wall, assy='CF', part='Bar', pieces=2, kind='profile'),
           dict(day='Mon', model='B', so='S2', mo='MO2', assy='TC', part='Lid', pieces=1)]  # a ledger older than #559: read as keeping some
    assert CT.ahead_rows(led) == {'Sun': {('A', 'S1', 'MO1', 'TN', 'Wall')}, 'Mon': {('B', 'S2', 'MO2', 'TC', 'Lid')}}
    assert CT.ahead_rows([]) == {}


def _build_preview(tmp_path, monkeypatch, R, S, **files):
    """the build's preview step (run_thu.py: python nest_preview.py L_rates.pkl sched.json <out.json>) in a
    plan folder that holds `files`"""
    monkeypatch.chdir(tmp_path)
    for f in ('laser_split.json', 'laser_down.json', 'cut_ahead_applied.json', 'machines.json'):
        if os.path.exists(f): os.remove(f)
    R.to_pickle('L_rates.pkl'); json.dump(S, open('sched.json', 'w'))
    for name, v in files.items(): json.dump(v, open(name + '.json', 'w'))
    monkeypatch.setattr(sys, 'argv', ['nest_preview.py', 'L_rates.pkl', 'sched.json', 'out.json'])
    runpy.run_path(os.path.join(PLAN, 'nest_preview.py'), run_name='__main__')
    return json.load(open('out.json'))


def test_the_builds_preview_reads_the_plans_own_switches(week, tmp_path, monkeypatch):
    R, S = week; ms = _lasers(); key = _heavy_row(R, S)
    blocks = lambda **more: NV.preview(None, None, rows=LY.plan_rows(R, S, MC._records(ms), split=True, **more))['blocks']
    whole = _build_preview(tmp_path, monkeypatch, R, S, machines=ms)                               # no laser_split.json: any other method
    assert {k: whole[k] for k in ('totals', 'blocks')} == {k: v for k, v in NV.preview(R, S).items() if k in ('totals', 'blocks')}
    split = blocks()
    assert _build_preview(tmp_path, monkeypatch, R, S, machines=ms, laser_split=dict(by='units'))['blocks'] == split != whole['blocks']
    down = _build_preview(tmp_path, monkeypatch, R, S, machines=ms, laser_split={}, laser_down={MON: ['BOD1']})
    assert {b['machine'] for b in down['blocks'] if b['day'] == MON} == {'Bodor 2'}
    led = [dict(zip(KEY, key), day=MON, pieces=1, left=1)]
    kept = _build_preview(tmp_path, monkeypatch, R, S, machines=ms, laser_split={}, cut_ahead_applied=led)
    assert kept['blocks'] == blocks(ahead={MON: {key}}) != split                                   # the group the build keeps whole
    gone = _build_preview(tmp_path, monkeypatch, R, S, machines=ms, laser_split={}, cut_ahead_applied=[dict(led[0], left=0)])
    assert gone['blocks'] == split                                                                 # a row cut already in full keeps nothing whole


def test_the_schedulers_preview_follows_the_plan_method(week, tmp_path, monkeypatch):
    monkeypatch.setenv('ATC_ENGINE', os.path.dirname(os.path.dirname(HERE)))      # where the scheduler finds the build's machines
    import simulate
    monkeypatch.setenv('CL_ROOT', simulate.CL); monkeypatch.syspath_prepend(str(tmp_path))      # what nest_view sets: undone after the test
    R, S = week; R.to_pickle(tmp_path / 'L.pkl')
    P = dict(nest_preview=True, machines=_lasers())
    fit = simulate.nest_view(dict(P, plan_method='fit_nesting'), str(tmp_path), S)
    assert list(fit) == ['nest_preview'] and _blocks(fit['nest_preview'], MON) == BOTH
    pv = simulate.nest_view(dict(P, plan_method='by_model'), str(tmp_path), S)['nest_preview']
    assert _blocks(pv, MON) == {'Bodor 2'} and pv == NV.preview(R, S, keep_sheets=False)                 # the preview it has always had
