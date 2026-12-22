"""The nesting bench (tools/nest_bench) covers every operator program of the pattern library, and one block runs end to end
with rectangles (no Nestbolt needed). #465: the operator's orders as jobs (orders.csv), one small order pinned whole and day
by day, and a nest without Nestbolt said to be rectangles. Run: python -m pytest tests/test_nest_bench.py"""
import json, os, subprocess, sys, tempfile
import pandas as pd

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(APP)
TOOL = os.path.join(APP, 'tools', 'nest_bench')


def test_blocks_cover_every_operator_program():
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'blocks.csv')
        subprocess.run([sys.executable, os.path.join(TOOL, 'make_blocks.py'), ROOT, out], check=True, capture_output=True)
        B = pd.read_csv(out)
        O = pd.read_csv(os.path.join(d, 'orders.csv'))
    committed = pd.read_csv(os.path.join(TOOL, 'blocks.csv'))
    assert B.block.tolist() == committed.block.tolist()   # block ids stay stable
    assert B.block.is_unique and len(B) == 153
    assert int(B.op_sheets.sum()) == 2338 and int(B.op_programs.sum()) == 308   # every program of the file, once
    # #465 orders: every block in exactly one order job, ids stable, the report's six orders marked
    assert O.order.tolist() == pd.read_csv(os.path.join(TOOL, 'orders.csv')).order.tolist()
    assert sorted(b for x in O.blocks for b in x.split(';')) == sorted(B.block)
    assert int(O.op_sheets.sum()) == 2338 and O.folder.nunique() == 53
    assert O[O.case == 1].folder.nunique() == 6
    assert O.set_index('folder').units.to_dict()['Nov- Bom Plan/12007 E17M15 - 210U'] == 210


def test_one_block_rectangles():
    with tempfile.TemporaryDirectory() as d:
        env = dict(os.environ, CL_ROOT=ROOT, PYTHONHASHSEED='0',
                   NEST_SETTINGS=os.path.join(d, 'no_local_settings.json'))   # as run.py: never the PC's own settings
        r = subprocess.run([sys.executable, os.path.join(TOOL, 'bench.py'), 'rect', 'B025', d], env=env, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        with open(os.path.join(d, 'rect__B025__new.json')) as f:
            res = json.load(f)
    assert res['placed_ok'] and res['n_bad'] == 0
    assert res['op_sheets'] == 9 and res['lb'] <= res['sheets']


def _bench(method, job, d, nestbolt=None):
    env = dict(os.environ, CL_ROOT=ROOT, PYTHONHASHSEED='0', NEST_SETTINGS=os.path.join(d, 'no_local_settings.json'))
    if nestbolt is not None: env['NESTBOLT'] = nestbolt
    r = subprocess.run([sys.executable, os.path.join(TOOL, 'bench.py'), method, job, d], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    with open(os.path.join(d, f'{method}__{job}__new.json')) as f:
        return json.load(f)


def test_one_order_whole_and_by_day_rectangles():
    """#465 fixture: 71005E14M16 (5 units), 3 mm on 1220x2440 = one operator file, 8 pieces on 3 sheets."""
    with tempfile.TemporaryDirectory() as d:
        whole, by_day = _bench('rect', 'O124', d), _bench('rect', 'O124-u2', d)
        rep = subprocess.run([sys.executable, os.path.join(TOOL, 'report.py'), d, 'orders'], capture_output=True, text=True)
        assert rep.returncode == 0, rep.stdout + rep.stderr
        T = pd.read_csv(os.path.join(d, 'orders_report.csv'))
    assert (whole['op_sheets'], whole['op_programs'], whole['op_util'], whole['op_weak']) == (3, 3, 65.97, 0)
    assert (whole['sheets'], whole['programs'], whole['util'], whole['weak'], whole['days']) == (3, 3, 65.97, 0, 1)
    assert whole['placed_ok'] and whole['n_bad'] == 0 and whole['qty'] == 8
    assert (by_day['days'], by_day['per_day'], by_day['qty']) == (3, 2, 8) and by_day['placed_ok']   # 2 + 2 + 1 units
    assert (by_day['sheets'], by_day['weak']) == (5, 2) and by_day['sheets'] >= whole['sheets']
    r = T.iloc[0]
    assert (r.order, r.whole_sheets, r.by_day_sheets, r.shapes) == ('O124', 3, 5, 'rectangles')


def test_no_nestbolt_is_said():
    """the build's way without Nestbolt nests with rectangles and the report says so (never read as true shapes)."""
    with tempfile.TemporaryDirectory() as d:
        res = _bench('repeat_fill', 'O124', d, nestbolt=os.path.join(d, 'no_nestbolt'))
        subprocess.run([sys.executable, os.path.join(TOOL, 'report.py'), d, 'orders'], check=True, capture_output=True)
        T = pd.read_csv(os.path.join(d, 'orders_report.csv'))
    assert 'hybrid engine unavailable' in res['fallback'] and not res['true_shapes']
    assert T.shapes.iloc[0] == 'rectangles (Nestbolt missing)'
