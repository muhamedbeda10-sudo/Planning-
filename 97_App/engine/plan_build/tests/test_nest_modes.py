# Tests of the nest settings logic (plan/nest_modes.py, ADR 0073: one mode): settings precedence, sheet_limit parsing,
# unit kits across MOs (pieces conserved), the choice rules. Pure logic, runs in a second.
# Usage: python tests/test_nest_modes.py   (exit code 0 = pass)
import os, sys, json, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'plan'))
import nest_modes as NM


def test_limit():
    assert NM.limit_ok(12, 10, 'none') and NM.limit_ok(10, 10, 'zero_extra') and not NM.limit_ok(11, 10, 'zero_extra')
    assert NM.limit_ok(11, 10, 'pct:10') and not NM.limit_ok(12, 10, 'pct:10')
    try: NM.limit_ok(1, 1, 'half'); raise AssertionError('bad limit accepted')
    except ValueError: pass


def test_settings_precedence():
    keep = {k: os.environ.pop(k, None) for k in list(NM.ENV.values()) + ['NEST_SETTINGS', 'NEST_MODE', 'REPEAT_EXTRA_MAX']}
    try:
        f = os.path.join(tempfile.mkdtemp(), 's.json'); json.dump(dict(sheet_limit='zero_extra', cut_path='off'), open(f, 'w'))
        os.environ['NEST_SETTINGS'] = f
        s, src, rules = NM.settings([])
        assert s == dict(cut_path='off', sheet_limit='zero_extra') and src['cut_path'] == 's.json'
        assert set(rules) == {'gap', 'edge', 'edge_min', 'nestbolt_seconds', 'seed'}
        os.environ['CUT_PATH'] = 'short'
        s, src, _ = NM.settings([]); assert s['cut_path'] == 'short' and src['cut_path'] == 'env CUT_PATH'
        s, src, _ = NM.settings(['plan.py', '--cut-path=off', '--sheet-limit=pct:5'])
        assert s['cut_path'] == 'off' and s['sheet_limit'] == 'pct:5' and src['cut_path'] == 'command line'
        try: NM.settings(['--cut-path=long']); raise AssertionError('bad value accepted')
        except ValueError: pass
    finally:
        for k, v in keep.items():
            os.environ.pop(k, None)
            if v is not None: os.environ[k] = v


def test_the_mode_is_not_a_setting():
    # ADR 0073: a nest_mode / repeat_extra_max left in an old settings file, the environment or the command line is not read
    keep = {k: os.environ.pop(k, None) for k in list(NM.ENV.values()) + ['NEST_SETTINGS', 'NEST_MODE', 'REPEAT_EXTRA_MAX']}
    try:
        f = os.path.join(tempfile.mkdtemp(), 's.json'); json.dump(dict(nest_mode='hybrid', repeat_extra_max='5'), open(f, 'w'))
        os.environ.update(NEST_SETTINGS=f, NEST_MODE='unit_repeat_2', REPEAT_EXTRA_MAX='9')
        s, src, _ = NM.settings(['plan.py', '--nest-mode=hybrid'])
        assert set(s) == set(src) == set(NM.KEYS) == {'cut_path', 'sheet_limit'}
        assert (NM.MODE, NM.METHOD, NM.REPEAT_KS) == ('repeat_first', 'repeat_fill', (NM.BEST,))
    finally:
        for k, v in keep.items():
            os.environ.pop(k, None)
            if v is not None: os.environ[k] = v


def test_plan_repeat_across_mos():
    # model A: MO1 3 units, MO2 2 units (same parts / unit) -> one unit type of 5 units; model B 1 unit; a pull row; a part row
    rows = []
    def add(rid, model, mo, units, part, qty, pull=''):
        rows.append(dict(rid=rid, model=model, mo=mo, units=units, assy='TC', part=part, qty=qty, pull_from=pull))
    add(1, 'A', 'MO1', 3, 'p', 6); add(2, 'A', 'MO1', 3, 'q', 3)
    add(3, 'A', 'MO2', 2, 'p', 4); add(4, 'A', 'MO2', 2, 'q', 2)
    add(5, 'B', 'MO3', 1, 'r', 2)
    add(6, 'A', 'MO4', 2, 'p', 3)                                  # not whole units -> loose
    add(7, 'B', 'MO9', 0, 'r', 1, pull='08-Dec')                   # pull-ahead row -> loose
    need = {r['rid']: r['qty'] for r in rows}
    for k in (1, 2):
        P = NM.plan_repeat(rows, k)
        got = dict(P['rest'])
        for kit in P['kits']:
            assert sum(n for lst in kit['copies'][0].values() for _, n in lst) == sum(kit['canon'].values())
            for cp in kit['copies']:
                for c, lst in cp.items():
                    assert sum(n for _, n in lst) == kit['canon'][c]
                    for rid, n in lst: got[rid] = got.get(rid, 0) + n
        assert got == need, (k, got)
        A = [x for x in P['kits'] if x['model'] == 'A'][0]
        assert len(A['copies']) == 5 // k and A['units'] == 5 // k * k
        assert set(A['canon']) == {1, 2}                           # canonical rows = the first MO's rows
    P2 = NM.plan_repeat(rows, 2)
    A = [x for x in P2['kits'] if x['model'] == 'A'][0]
    assert A['copies'][1] == {1: [(1, 2), (3, 2)], 2: [(2, 1), (4, 1)]}     # 2nd copy = unit 3 of MO1 + unit 1 of MO2
    assert P2['rest'][3] == 2 and P2['rest'][4] == 1               # the 5th unit (MO2) goes to the rest
    assert not [x for x in P2['kits'] if x['model'] == 'B']        # 1 unit of B: no 2-unit kit


def test_compose_relabels():
    P = NM.plan_repeat([dict(rid=1, model='A', mo='M1', units=1, assy='', part='p', qty=2, pull_from=''),
                        dict(rid=2, model='A', mo='M2', units=1, assy='', part='p', qty=2, pull_from='')], 1)
    sheets = NM.compose(P, lambda pcs, k: [[(c, 'g') for c, n in pcs.items() for _ in range(n)]],
                        lambda sh, f: [[(f(c), g) for c, g in s] for s in sh])
    assert sheets == [[(1, 'g'), (1, 'g')], [(2, 'g'), (2, 'g')]]


def test_choose():
    # D180 (Beda 04-12) + D209 (09-12): the repeat layout is kept unless the hybrid is no worse on sheets and programs and
    # better on one of them
    s = dict(cut_path='off', sheet_limit='none')
    base = dict(name='hybrid', sheets=26, programs=2, net_mm=None)
    rep = lambda sheets, programs: dict(name='unit_repeat_3', sheets=sheets, programs=programs, net_mm=None)
    c, why = NM.choose(base, [rep(41, 4)], s)                                   # order H2: 41 sheets / 4 programs vs 26 / 2
    assert c is base and 'D180' in why and '41' in why
    assert NM.choose(base, [rep(41, 2)], s)[0] is base                          # same programs, fewer sheets: hybrid
    assert NM.choose(base, [rep(41, 1)], s)[0]['name'] == 'unit_repeat_3'       # the hybrid has more programs: repeat
    assert NM.choose(base, [rep(26, 4)], s)[0] is base                          # D209: same sheets, more programs: hybrid
    assert NM.choose(base, [rep(26, 2)], s)[0]['name'] == 'unit_repeat_3'       # same sheets + programs: repeat
    assert NM.choose(base, [rep(26, 1)], s)[0]['name'] == 'unit_repeat_3'       # same sheets, fewer programs: repeat
    assert NM.choose(base, [rep(25, 9)], s)[0]['name'] == 'unit_repeat_3'       # repeat has fewer sheets: repeat
    assert NM.choose(base, [], s) == (base, '')                                 # nothing to repeat
    c, why = NM.choose(base, [rep(41, 1)], dict(s, sheet_limit='zero_extra'))   # sheet_limit: the repeat is over it
    assert c is base and 'over sheet_limit' in why
    assert NM.choose(base, [rep(41, 1), rep(26, 1)], dict(s, sheet_limit='zero_extra'))[0]['sheets'] == 26   # the first one inside it
    # zero_extra as a hard cap on the issue: a layout inside the plan's figure wins over a hybrid that is over it
    c, why = NM.choose(base, [rep(25, 9)], dict(s, sheet_limit='zero_extra', issue_cap=25))
    assert c['sheets'] == 25 and why.startswith('zero_extra')


def test_cut_metrics():
    from shapely.geometry import box, Polygon
    a = box(0, 0, 10, 10); b = box(10, 0, 20, 10)                              # touch on a 10 mm common line
    h = Polygon([(30, 0), (40, 0), (40, 10), (30, 10)], [[(32, 2), (38, 2), (38, 8), (32, 8)]])
    m = NM.cut_metrics([[a, b, h]])
    assert m['pierces'] == 4 and abs(m['gross_mm'] - (40 + 40 + 40 + 24)) < 0.5 and abs(m['shared_mm'] - 10) < 0.5


if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'): f()
    print('PASS test_nest_modes')
