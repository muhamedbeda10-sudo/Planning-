# D211 batch per model (Beda 09-12): the study gives per model the options of K (sheets, utilization, programs) and the
# best K; Beda's pick wins over the best; the build cuts a model in kits of exactly its K on every block (env NEST_BATCH_K)
# and keeps that layout; without NEST_BATCH_K the build is unchanged.
# Fixture = the plan rows of 06-Dec + 07-Dec of an app run (as test_day_of_week), nested with rectangles.
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'plan'))
import pandas as pd
import nesting
import nest_modes as NM
import nest_preview as NV
import batch_study as BS

D1, D2 = '06-Dec Sun', '07-Dec Mon'
LINE = ['model', 'so', 'mo', 'assy']


def fixture():
    L = pd.read_pickle(os.path.join(HERE, 'fixtures', 'L_base_app_pLAN1_06_07Dec.pkl'))
    R = L[L.day == L.groupby(LINE, sort=False).day.transform('first')].assign(day='RATES')      # one unit's rows per order line
    S = {d: [dict(zip(LINE + ['units'], k)) for k in L[L.day == d][LINE + ['units']].drop_duplicates().itertuples(index=False)]
         for d in (D1, D2)}
    return R, S


class env:
    """NEST_BATCH_K set (or removed) inside the block, all of it picked by a person unless picks says otherwise (NEST_BATCH_PICKS);
    the old values back after it."""
    KEYS = ('NEST_BATCH_K', 'NEST_BATCH_PICKS')
    def __init__(self, v, picks=None): self.v = (v, v if picks is None else picks)
    def __enter__(self):
        self.old = [os.environ.pop(k, None) for k in self.KEYS]
        for k, v in zip(self.KEYS, self.v):
            if v is not None: os.environ[k] = json.dumps(v)
    def __exit__(self, *a):
        for k, v in zip(self.KEYS, self.old):
            os.environ.pop(k, None)
            if v is not None: os.environ[k] = v


def test_model_units_and_kit_sizes():
    _, S = fixture()
    assert BS.model_units(S) == {'10017E11M11': 2, '12007E15M13': 6, '14002E13M13': 1, '14006E15M16': 10,
                                 '44003E19M13': 1, '44003E19M14': 13}
    assert BS.kit_sizes(1) == [1] and BS.kit_sizes(6) == [1, 2, 3, 4, 5, 6]
    assert BS.kit_sizes(13) == list(range(1, 14))
    assert BS.kit_sizes(40) == list(range(1, 31))                  # a batch above 30 cannot be one day (D074)


def test_study_options_best_and_picks():
    R, S = fixture()
    keep = nesting.TRUE_SHAPES; nesting.TRUE_SHAPES = False
    try:
        r = BS.study_model(R, S, '12007E15M13', 6, ks=[1, 2, 3, 6])
    finally:
        nesting.TRUE_SHAPES = keep
    assert r['units'] == 6 and [o['k'] for o in r['options']] == [1, 2, 3, 6]
    for o in r['options']:
        assert o['sheets'] == sum(b['sheets'] for b in o['blocks']) and 0 < o['util_pct'] <= 100
        assert abs(o['util_pct'] + o['scrap_pct'] - 100) < 0.11 and o['programs'] >= len(o['blocks'])
    b = min(r['options'], key=lambda o: (o['sheet_area_m2'], o['programs'], o['k']))
    assert r['best_k'] == b['k']
    by = {o['k']: o for o in r['options']}
    assert by[6]['sheets'] < by[1]['sheets']                       # batches use the sheet better than one unit at a time
    st = {'12007E15M13': r, 'X': dict(best_k=4)}
    assert BS.chosen(st) == {'12007E15M13': r['best_k'], 'X': 4}
    assert BS.chosen(st, {'12007E15M13': 2}) == {'12007E15M13': 2, 'X': 4}      # Beda's pick wins, the rest = best
    assert BS.chosen(st, {'12007E15M13': '0'}) == {'12007E15M13': r['best_k'], 'X': 4}   # 0 = no pick


def test_study_in_processes_is_the_same():
    R, S = fixture()
    small = ['10017E11M11', '14002E13M13', '44003E19M13']
    keep = nesting.TRUE_SHAPES; nesting.TRUE_SHAPES = False
    try:
        a = BS.study(R, S, small, workers=1); b = BS.study(R, S, small, workers=3)
    finally:
        nesting.TRUE_SHAPES = keep
    assert list(a) == small and a == b                              # deterministic, in model order


def test_pool_workers_nest_with_the_parents_switches():
    # a forkserver / spawn worker imports nesting afresh: without the switches handed over it nested with its defaults
    # (true shapes on the server image) while the parent ran rectangles (CI 10-12)
    from concurrent.futures import ProcessPoolExecutor
    keep = (nesting.ENGINE, nesting.TRUE_SHAPES)
    nesting.ENGINE, nesting.TRUE_SHAPES = 'switched', not keep[1]
    try:
        with ProcessPoolExecutor(max_workers=1, **NV.pool_args()) as ex:
            got = ex.submit(eval, "(__import__('nesting').ENGINE, __import__('nesting').TRUE_SHAPES)").result()
    finally:
        nesting.ENGINE, nesting.TRUE_SHAPES = keep
    assert got == ('switched', not keep[1])


def test_batch_k_env():
    assert NM.batch_k({}) == {} and NM.batch_k({'NEST_BATCH_K': ' '}) == {}
    assert NM.batch_k({'NEST_BATCH_K': '{"A": 6, "B": "3", "C": 0}'}) == {'A': 6, 'B': 3}
    with env({'A': 2}): assert NM.batch_k() == {'A': 2}
    with env(None): assert NM.batch_k() == {}


def rows_of(model_units, parts=2):
    """block rows: per model `units` whole units of `parts` parts (1 piece each), one MO each."""
    out, rid = [], 0
    for m, n in model_units.items():
        for p in range(parts):
            out.append(dict(rid=rid, model=m, mo=f'MO-{m}', units=n, qty=n, pull_from='', assy='TN', part=f'P{p}', area=1e5)); rid += 1
    return out


def test_kit_plan_and_choose_keep_the_batch():
    rows = rows_of({'A': 12, 'B': 4})
    with env(None):
        main, plans = NM.kit_plan(rows, 3e6)
        assert len(plans) > 1 and main['batch'] == 0                # today: the kit size search
    with env({'A': 6, 'B': 4}):
        main, plans = NM.kit_plan(rows, 3e6)
        assert main['model'] == 'A' and main['first'] == [6] and plans == [({'A': 6, 'B': 4}, 6)]   # no search
        assert main['batch'] == 6                                  # every unit type has its whole batch
        lay = lambda k, km: dict(name=f'unit_repeat_{km}', k=km, sheets=7, programs=3)
        assert NM.search_kit(rows, 3e6, lay)[1][0]['batch'] == 6   # the batch layout is tagged for choose
    with env({'A': 6, 'B': 4}, {'A': 6}): assert NM.kit_plan(rows, 3e6)[0]['batch'] == 0     # the study's best, nobody picked it: one way of many (R12)
    with env({'A': 6}): assert NM.kit_plan(rows, 3e6)[0]['batch'] == 0     # B has no batch: the block keeps today's choice
    with env({'A': 6, 'B': 5}):                                    # B: 4 units < its batch 5 = its last part batch
        main, plans = NM.kit_plan(rows, 3e6); kmap, k = plans[0]
        assert main['batch'] == 0 and k == 6 and kmap['A'] == 6 and kmap['B'] != 5
    with env({'A': 20}):                                           # fewer units than the batch: today's kit size search
        assert len(NM.kit_plan(rows, 3e6)[1]) > 1
    base = dict(name='hybrid', sheets=5, programs=2)
    rep = dict(name='unit_repeat_6', k=6, sheets=7, programs=3)
    s = dict(sheet_limit='none', cut_path='off')
    assert NM.choose(base, [rep], s)[0] is base                    # D209: the hybrid dominates
    c, why = NM.choose(base, [dict(rep, k=1, name='unit_repeat_1'), dict(rep, batch=6)], s)
    assert c['batch'] == 6 and 'D211' in why                       # the model's batch, chosen on all its thicknesses
    assert NM.choose(base, [dict(rep, batch=6)], dict(s, sheet_limit='zero_extra'))[0] is base   # over the user's limit


def test_preview_with_batches_and_without():
    R, S = fixture()
    with env(None): today = NV.preview(R, S)
    with env({}): assert NV.preview(R, S) == today                # empty batch = today
    mu = BS.model_units(S)
    with env({m: n for m, n in mu.items()}): whole = NV.preview(R, S)
    pcs = lambda pv: sum(p['qty'] for s in pv['sheets'] for p in s['parts'])
    assert pcs(whole) == pcs(today)                                # the same pieces, cut in other kits


def test_cli_reuses_the_study_and_applies_picks():
    import tempfile
    d = tempfile.mkdtemp()
    f = lambda n: os.path.join(d, n)
    opt = lambda k: dict(k=k, sheets=10 - k, util_pct=50.0, programs=k)
    json.dump({'A': dict(units=4, best_k=4, options=[opt(1), opt(4)], today=dict(sheets=7, programs=2))}, open(f('st.json'), 'w'))
    BS.main(['x', f('none.pkl'), f('none.json'), f('st.json'), f('picks.json'), f('bk.json')])     # no inputs read: reused
    assert json.load(open(f('bk.json'))) == {'A': 4}
    json.dump({'A': 1}, open(f('picks.json'), 'w'))
    BS.main(['x', f('none.pkl'), f('none.json'), f('st.json'), f('picks.json'), f('bk.json')])
    assert json.load(open(f('bk.json'))) == {'A': 1}
