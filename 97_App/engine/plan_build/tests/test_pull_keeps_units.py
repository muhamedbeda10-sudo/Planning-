# Regression test, release item 6 (D068): a unit whose parts were ALL pulled ahead to an earlier day must still be counted
# on its scheduled day (unit cards = day tables = schedule).
# Case: app run TX_APP_2026-12-02_151012_pLAN1. Every TC part of the 1-unit 12007E15M13 (PF01/MO/46492) on 07-Dec Mon was
# pulled ahead into 06-Dec Sun; nesting.build dropped the 0-pcs source rows and release item 6 counted day-table units from
# the day's own rows only, so 07-Dec showed 7 TC units against 8 scheduled.
# Fix: pull rows carry units_src (units of their source row); nesting.day_units() counts the unit on its own day.
# Fixture = the plan rows (L_base) of 06-Dec + 07-Dec of that run; nested with rectangles (fast, deterministic), pull-ahead on.
# Usage: python tests/test_pull_keeps_units.py   (exit code 0 = pass)
import os, sys, re
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'plan'))
import pandas as pd
import nesting

MO, DAY, PREV = 'PF01/MO/46492', '07-Dec Mon', '06-Dec Sun'
KEY = ['model', 'mo', 'assy']


def run(scope='any', whole=False):
    # scope 'any' = the D045 pull order of the app run this fixture comes from (the case needs other-model pulls);
    # same_model_fillers (D167 / NR31) is checked in test_pull_scope_same_model
    nesting.TRUE_SHAPES = False                     # rectangles: the pull logic is the same, the test runs in seconds
    L = pd.read_pickle(os.path.join(HERE, 'fixtures', 'L_base_app_pLAN1_06_07Dec.pkl'))
    # whole False = the order of before D259, which pulls every TC piece of this unit; the counting it checks is the same with it
    keep = nesting.PULL_SCOPE, nesting.WHOLE; nesting.PULL_SCOPE, nesting.WHOLE = scope, whole
    try:
        bl, W, LG = nesting.build(L, pull=True)
    finally:
        nesting.PULL_SCOPE, nesting.WHOLE = keep
    return L, W, LG, bl


def test_pull_keeps_units():
    L, W, LG, _ = run()
    # the edge case is exercised: no TC row of this unit is left on 07-Dec, all its pieces are on pull rows of 06-Dec
    assert len(L[(L.day == DAY) & (L.mo == MO) & (L.assy == 'TC')]) > 0
    assert W[(W.day == DAY) & (W.mo == MO) & (W.assy == 'TC')].empty, 'expected the case where all TC pieces were pulled ahead'
    pr = W[(W.day == PREV) & (W.mo == MO) & (W.assy == 'TC') & (W.pull_from == DAY)]
    assert len(pr) > 0 and (pr.units == 0).all() and (pr.units_src == 1).all(), pr[['part', 'units', 'units_src']]
    # day tables count it on its scheduled day (release item 6), and every day equals the plan's own units
    assert int(nesting.day_units(W, DAY).get(('12007E15M13', MO, 'TC'), 0)) == 1
    for d in L.day.unique():
        b = L[L.day == d].groupby(KEY).units.max(); w = nesting.day_units(W, d)
        assert b.astype(int).to_dict() == w[w > 0].to_dict(), (d, set(b.index) ^ set(w[w > 0].index))
        assert b.groupby('assy').sum().to_dict() == w.groupby('assy').sum()[lambda x: x > 0].to_dict()
    # pull rows carry no units; nothing is cut twice (pieces per part conserved over own + pull rows)
    assert (W[W.pull_from != ''].units == 0).all() and (W[W.pull_from == ''].units_src == 0).all()
    base_part = lambda p: re.sub(r' - pull-ahead from .*$', '', p)
    pcs0 = L.groupby(KEY + ['part']).qty.sum()
    pcs1 = W.assign(part=W.part.map(base_part)).groupby(KEY + ['part']).qty.sum()
    assert pcs0.to_dict() == pcs1.to_dict(), 'pieces not conserved'
    assert (W.qty > 0).all(), 'release item 2: every row has pcs > 0'


def whole_ahead(L, W):
    """the units of DAY of which every piece is cut on PREV"""
    n = 0; W = W[(W.day == PREV) & (W.pull_from == DAY)].assign(part=lambda x: x.part.map(lambda p: re.sub(r' - pull-ahead from .*$', '', p)))
    got = W.groupby(KEY + ['part']).qty.sum().to_dict()
    for k, g in L[L.day == DAY].groupby(KEY): n += min(got.get((*k, p), 0) * int(g.units.max()) // q for p, q in g.groupby('part').qty.sum().items())
    return n


def test_free_room_goes_first_to_what_makes_a_unit_whole():
    """D259: more units of the later day are whole a day early, on the same sheets"""
    out = []
    for whole in (False, True):
        L, W, _, bl = run(whole=whole); out.append((whole_ahead(L, W), sum(len(b['bins']) for b in bl), sum(b['issue'] for b in bl)))
        for d in L.day.unique():                     # its units stay on their own day, also those all cut a day early
            assert L[L.day == d].groupby(KEY).units.max().astype(int).to_dict() == nesting.day_units(W, d)[lambda x: x > 0].to_dict(), d
    assert out[0][0] == 5 and out[1][0] >= 8, out                # 7 when the units of a line are tried one by one: a program cut twice refuses one unit's odd piece
    assert out[1][1:] <= out[0][1:], out


def test_pull_scope_same_model():
    """D167 (Beda 03-12): a sheet takes later-day pieces of a model already on it, or fillers; never another model."""
    L, W, LG, bl = run('same_model_fillers')
    assert len(LG), 'the fixture should still pull something'
    assert set(LG.priority) <= {'same model', 'filler'}, set(LG.priority)
    for bk in bl:
        R = bk['rows']; model = dict(zip(R.rid.astype(int), R.model)); pulled = dict(zip(R.rid.astype(int), R.pull_from != ''))
        filler = dict(zip(R.rid.astype(int), R.filler))
        for b in bk['bins']:
            own = {model[int(p.key)] for p in b.placed if not pulled[int(p.key)]}
            for p in b.placed:
                k = int(p.key)
                if pulled[k] and not filler[k]: assert model[k] in own, (bk['day'], model[k], own)
    assert L.groupby(KEY + ['part']).qty.sum().to_dict() == W.assign(part=W.part.map(nesting.base_part)).groupby(KEY + ['part']).qty.sum().to_dict()


if __name__ == '__main__':
    test_pull_keeps_units(); test_free_room_goes_first_to_what_makes_a_unit_whole(); test_pull_scope_same_model(); print('PASS test_pull_keeps_units')
