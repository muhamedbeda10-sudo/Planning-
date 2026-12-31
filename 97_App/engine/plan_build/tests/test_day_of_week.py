# D184 (Beda 04-12): a build of some days of the week makes each of them exactly as the week build does. With pull-ahead a
# day takes pieces of any later day of the week and has lost what the earlier days took, whether those days are made or not.
# Fixture = the plan rows of 06-Dec + 07-Dec of an app run (as test_pull_keeps_units), nested with rectangles.
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'plan'))
import pandas as pd
import nesting

D1, D2 = '06-Dec Sun', '07-Dec Mon'
SORT = ['day', 'machine', 'o', 'thk', 'size', 'model', 'mo', 'assy', 'part']
ROW = ['day', 'machine', 'mat', 'thk', 'size', 'model', 'so', 'mo', 'assy', 'part', 'units', 'qty', 'sheets', 'pull_from', 'rid']


def build(pull, days=None, scope='any', whole=True):
    """-> (rows, placements, ledger) of nesting.build on the fixture, numbered as the plan build numbers them"""
    L = pd.read_pickle(os.path.join(HERE, 'fixtures', 'L_base_app_pLAN1_06_07Dec.pkl'))
    keep = (nesting.TRUE_SHAPES, nesting.PULL_SCOPE, nesting.WHOLE); nesting.TRUE_SHAPES, nesting.PULL_SCOPE, nesting.WHOLE = False, scope, whole
    try:
        bl, W, LG = nesting.build(L, pull=pull, days=days)
    finally:
        nesting.TRUE_SHAPES, nesting.PULL_SCOPE, nesting.WHOLE = keep
    W = W.sort_values(SORT, key=lambda c: c.map({D1: 0, D2: 1}) if c.name == 'day' else c).reset_index(drop=True)
    return W, nesting.placements(nesting.number(bl, W)), LG


def same(a, b):
    return a.reset_index(drop=True).astype(str).equals(b.reset_index(drop=True).astype(str))


def test_each_day_alone_is_that_day_of_the_week():
    alone(False); alone(True)


def alone(whole):
    """whole False = the pulls in the order of before D259: only there one unit of 07-Dec is all cut a day early"""
    W, P, LG = build(True, whole=whole)
    assert len(LG) and set(LG.to_day) == {D1} and set(LG.from_day) == {D2}        # the week: 06-Dec takes pieces of 07-Dec
    for d in (D1, D2):
        Wd, Pd, LGd = build(True, [d], whole=whole)
        assert set(Wd.day) == {d} and set(Pd.day) == {d}
        assert same(Wd[ROW], W[W.day == d][ROW]), d
        assert same(Pd, P[P.day == d]), d                                      # the same sheets, piece by piece
        assert same(LGd, LG), d                                                # every pull of this week touches both days
    W1, _, _ = build(True, [D1], whole=whole)
    assert (W1.pull_from == D2).any()                                          # pieces of a day that is not made
    # the old way (only the made day's rows) is another plan: 07-Dec alone would cut what 06-Dec already cuts
    L = pd.read_pickle(os.path.join(HERE, 'fixtures', 'L_base_app_pLAN1_06_07Dec.pkl'))
    W2, _, LG2 = build(True, [D2], whole=whole)
    assert int(W2.qty.sum()) == int(L[L.day == D2].qty.sum()) - int(LG.pieces.sum())
    # a unit of 07-Dec all cut on 06-Dec has no row left in the build of 07-Dec: the ledger still counts it on its day
    k = ('12007E15M13', 'PF01/MO/46492', 'TC')
    if not whole: assert k not in nesting.day_units(W2, D2).index and int(nesting.day_units(W2, D2, LG2)[k]) == 1
    b = L[L.day == D2].groupby(['model', 'mo', 'assy']).units.max().astype(int)
    assert nesting.day_units(W2, D2, LG2).to_dict() == b.to_dict()


def test_without_pulls_only_the_made_days_are_nested():
    W, P, _ = build(False)
    seen = []; keep = nesting._nest
    nesting._nest = lambda lib, d, *a, **k: (seen.append(d), keep(lib, d, *a, **k))[1]
    try:
        W2, P2, LG2 = build(False, [D2])
    finally:
        nesting._nest = keep
    assert set(seen) == {D2} and not len(LG2)
    assert same(W2[ROW], W[W.day == D2][ROW]) and same(P2, P[P.day == D2])


def test_days_after_the_last_made_day_are_not_nested():
    seen = []; keep = nesting._nest
    nesting._nest = lambda lib, d, *a, fast=False, **k: (seen.append((d, fast)), keep(lib, d, *a, fast=fast, **k))[1]
    try:
        build(True, [D1])
    finally:
        nesting._nest = keep
    assert (D1, False) in seen and (D2, False) not in seen       # 07-Dec only in the quick 'later days not raised' test of a pull


def test_rough_preview_of_a_day_is_that_day_of_the_week():
    """the rough preview of a build of some days (nest_preview.py reads sched_week.json) follows the same rule"""
    import nest_preview as NV
    L = pd.read_pickle(os.path.join(HERE, 'fixtures', 'L_base_app_pLAN1_06_07Dec.pkl'))
    line = ['model', 'so', 'mo', 'assy']
    R = L[L.day == L.groupby(line, sort=False).day.transform('first')].assign(day='RATES')      # rates rows: one unit's rows per order line
    S = {d: [dict(zip(line + ['units'], k)) for k in L[L.day == d][line + ['units']].drop_duplicates().itertuples(index=False)] for d in (D1, D2)}
    pcs = lambda pv, d: sum(p['qty'] for s in pv['sheets'] if s['day'] == d for p in s['parts'])
    wk = NV.preview(R, S)
    assert wk['totals']['pulled_pcs'] > 0                                      # the week: 06-Dec takes pieces of 07-Dec
    for d in (D1, D2):
        one = NV.preview(R, S, days=[d])
        assert {s['day'] for s in one['sheets']} == {d}
        assert one['sheets'] == [s for s in wk['sheets'] if s['day'] == d], d
        assert one['blocks'] == [b for b in wk['blocks'] if b['day'] == d], d
    alone = NV.preview(R, {D2: S[D2]})                           # the old way: 07-Dec without its week
    assert pcs(alone, D2) == pcs(wk, D2) + wk['totals']['pulled_pcs']
