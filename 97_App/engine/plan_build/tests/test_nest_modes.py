# Tests of the D072 nest settings logic (plan/nest_modes.py): settings precedence, repeat_extra_max / sheet_limit parsing,
# unit kits across MOs (pieces conserved), the choice rules. Pure logic, runs in a second.
# Usage: python tests/test_nest_modes.py   (exit code 0 = pass)
import os, sys, json, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'plan'))
import nest_modes as NM


def test_allowance_and_limit():
    assert NM.allowance('0', 40) == 0 and NM.allowance('1', 40) == 1 and NM.allowance('2 sheets', 40) == 2
    assert abs(NM.allowance('3%', 40) - 1.2) < 1e-9 and NM.allowance('max(1,3%)', 10) == 1 and abs(NM.allowance('max(1, 3%)', 100) - 3) < 1e-9
    for bad in ('x', '3%%', 'max(1;3%)'):
        try: NM.allowance(bad, 10); raise AssertionError(bad)
        except ValueError: pass
    assert NM.limit_ok(12, 10, 'none') and NM.limit_ok(10, 10, 'zero_extra') and not NM.limit_ok(11, 10, 'zero_extra')
    assert NM.limit_ok(11, 10, 'pct:10') and not NM.limit_ok(12, 10, 'pct:10')


def test_settings_precedence():
    keep = {k: os.environ.pop(k, None) for k in list(NM.ENV.values()) + ['NEST_SETTINGS']}
    try:
        f = os.path.join(tempfile.mkdtemp(), 's.json'); json.dump(dict(nest_mode='unit_repeat_2', cut_path='off'), open(f, 'w'))
        os.environ['NEST_SETTINGS'] = f
        s, src, rules = NM.settings([])
        assert s['nest_mode'] == 'unit_repeat_2' and s['cut_path'] == 'off' and src['nest_mode'] == 's.json'
        assert s['repeat_extra_max'] == 'max(1,3%)' and s['sheet_limit'] == 'none'        # NR28 / NR30 (or built-in)
        assert set(rules) == {'gap', 'edge', 'edge_min', 'nestbolt_seconds', 'seed'}
        os.environ['NEST_MODE'] = 'hybrid'
        s, src, _ = NM.settings([]); assert s['nest_mode'] == 'hybrid' and src['nest_mode'] == 'env NEST_MODE'
        s, src, _ = NM.settings(['plan.py', '--nest-mode=hybrid_repeat', '--sheet-limit=pct:5'])
        assert s['nest_mode'] == 'hybrid_repeat' and s['sheet_limit'] == 'pct:5' and src['nest_mode'] == 'command line'
        try: NM.settings(['--cut-path=long']); raise AssertionError('bad value accepted')
        except ValueError: pass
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
    s = dict(nest_mode='hybrid_repeat', repeat_extra_max='max(1,3%)', cut_path='short', sheet_limit='none')
    base = dict(name='hybrid', sheets=10, programs=10, net_mm=1000.0)
    c1 = dict(name='unit_repeat_1', sheets=11, programs=2, net_mm=1100.0)
    c2 = dict(name='unit_repeat_2', sheets=12, programs=1, net_mm=1200.0)
    assert NM.choose(base, [c1, c2], s)[0]['name'] == 'unit_repeat_1'           # +2 is over max(1, 0.3)
    assert NM.choose(base, [c1, c2], dict(s, repeat_extra_max='0'))[0]['name'] == 'hybrid'
    assert NM.choose(base, [c1, c2], dict(s, repeat_extra_max='2'))[0]['name'] == 'unit_repeat_1'   # fewer sheets first
    tie = dict(name='unit_repeat_2', sheets=10, programs=10, net_mm=900.0)
    assert NM.choose(base, [tie], s)[0]['name'] == 'unit_repeat_2'               # cut_path short: shorter net cut on a tie
    assert NM.choose(base, [tie], dict(s, cut_path='off'))[0]['name'] == 'hybrid'
    assert NM.choose(base, [c2], dict(s, nest_mode='unit_repeat_2'))[0]['name'] == 'unit_repeat_2'
    assert NM.choose(base, [c2], dict(s, nest_mode='unit_repeat_2', sheet_limit='zero_extra'))[0]['name'] == 'hybrid'
    assert NM.choose(base, [c1], dict(s, nest_mode='hybrid'))[0]['name'] == 'hybrid'


def test_choose_repeat_hybrid():
    # D112 (Beda 04-12): the default method keeps the repeat layout unless the hybrid needs fewer sheets with not more programs
    s = dict(nest_mode='repeat_hybrid', repeat_extra_max='max(1,3%)', cut_path='off', sheet_limit='none')
    base = dict(name='hybrid', sheets=26, programs=2, net_mm=None)
    rep = lambda sheets, programs: dict(name='unit_repeat_3', sheets=sheets, programs=programs, net_mm=None)
    c, why = NM.choose(base, [rep(41, 4)], s)                                   # order H2: 41 sheets / 4 programs vs 26 / 2
    assert c is base and 'D112' in why and '41' in why
    assert NM.choose(base, [rep(41, 2)], s)[0] is base                          # same programs, fewer sheets: hybrid
    assert NM.choose(base, [rep(41, 1)], s)[0]['name'] == 'unit_repeat_3'       # the hybrid has more programs: repeat
    assert NM.choose(base, [rep(26, 4)], s)[0]['name'] == 'unit_repeat_3'       # same sheets: repeat
    assert NM.choose(base, [rep(25, 9)], s)[0]['name'] == 'unit_repeat_3'       # repeat has fewer sheets: repeat
    assert NM.choose(base, [], s) == (base, '')                                 # nothing to repeat
    assert NM.choose(base, [rep(41, 4)], dict(s, nest_mode='unit_repeat_best'))[0]['name'] == 'unit_repeat_3'   # operator: pure repeat
    assert NM.choose(base, [rep(41, 1)], dict(s, sheet_limit='zero_extra'))[0] is base                           # sheet_limit as before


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
