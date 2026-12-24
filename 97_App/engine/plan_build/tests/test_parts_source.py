# The plan's parts list = the library's cut parts (ADR 0053, #462): plan.py reads 10_TX_Library/tx_cut_parts.csv through
# parts_source.load(), the file the app's Planning library writes before every engine run, not a frozen pickle.
#   loader     the columns the build reads, laser rows of the cut set only, the detailed group from the assembly
#   plan       one unit of EVERY model of the library: the plan's laser pieces = the library's (release check item 12)
#   edit       a quantity changed, a part taken out of the cut set and a part added in the library are in the next plan
#   one list   nothing on the build path opens the old pickle (the file stays for schedulers pinned in older plan folders)
#   loud       a row the build could only drop without a word (unknown plan group, a laser row with an unknown in_cut_set) stops it
# Run: python -m pytest engine/plan_build/tests/test_parts_source.py      (plan.py runs in its own process: it reads the
# library root once, at import)
import functools, json, os, re, subprocess, sys, tempfile
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); BUILD = os.path.dirname(HERE); PLAN = os.path.join(BUILD, 'plan')
APP = os.path.dirname(os.path.dirname(BUILD)); ROOT = os.path.dirname(APP)
sys.path.insert(0, PLAN)
import parts_source as PS

KEY = ('assy', 'part', 'thk')


def unit_parts(root, models):
    """{model: [part]}: the plan's laser parts of one unit of each model (free_nest.py parts = plan.py), library root `root`"""
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run([sys.executable, os.path.join(PLAN, 'free_nest.py'), 'parts', os.path.join(d, 'work'), *models], cwd=d,
                           env=dict(os.environ, CL_ROOT=root), capture_output=True, text=True, timeout=900)
        assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
        with open(os.path.join(d, 'work', 'parts.json'), encoding='utf-8') as f:
            return json.load(f)


@functools.lru_cache(maxsize=None)
def library_units():
    """(models, {model: [part]}) of the library as it is: one plan.py run for the tests that need it"""
    models = tuple(sorted(PS.load(ROOT).model.unique()))
    return models, unit_parts(ROOT, models)


def library_copy(d, change):
    """a library root in `d`: the library as it is (its other files and folders linked), the cut parts file after
    change(rows) -> rows. The plan times its laser rows from the parts' outlines (#493), so it reads the whole library"""
    C = change(pd.read_csv(PS.path(ROOT)))
    lib = os.path.dirname(PS.FILE); os.makedirs(os.path.join(d, lib))
    for top, names in ((lib, os.listdir(os.path.join(ROOT, lib))), ('', ['02_Machines'])):
        for n in names:
            if n != os.path.basename(PS.FILE): os.symlink(os.path.join(ROOT, top, n), os.path.join(d, top, n))
    C.to_csv(PS.path(d), index=False, lineterminator='\n')
    return d


def test_loader_reads_the_cut_set():
    C = pd.read_csv(PS.path(ROOT)); P = PS.load(ROOT)
    laser = P.machine.astype(str).str.startswith(PS.LASER)
    assert laser.any() and P[laser].in_cut_set.isin(PS.CUT).all()             # a laser row outside the cut set is not cut
    left_out = C[C.machine.astype(str).str.startswith(PS.LASER) & ~C.in_cut_set.isin(PS.CUT)]
    assert len(P) == len(C) - len(left_out)                                    # every other row of the library is read
    assert {'model', 'grp', 'set_group', 'fb', 'assembly', 'part', 'thk_mm', 'L_mm', 'W_mm', 'material', 'qty_per_unit', 'kind', 'machine',
            'in_cut_set', 'size_text'} <= set(P.columns)
    assert set(P.grp) <= set(PS.PLAN_GROUPS) and (P.set_group.map(PS.GRP) == P.grp).all() and P.fb.str.startswith('FB-').all()
    detail = P[P.set_group != P.grp]                                           # MB, FF, AR: named by the assembly, planned in TN / TC
    assert len(detail) and (detail.assembly.str.strip().str[:2].str.upper() == detail.set_group).all()
    assert P.part_id.is_unique and list(P.part_id) == list(P.sort_values(['model', 'part_id'], kind='stable').part_id)


def test_plan_of_every_model_is_the_library():
    P = PS.load(ROOT); lib = P[P.machine.astype(str).str.startswith(PS.LASER)]
    models, got = library_units()
    plan = {m: sum(p['per_unit'] for p in got[m]) for m in models}
    want = lib.groupby('model').qty_per_unit.sum()
    diff = {m: (plan[m], float(want.get(m, 0))) for m in models if abs(plan[m] - float(want.get(m, 0))) > 1e-6}
    assert not diff, diff                                                      # item 12: every laser part, its pieces per unit
    assert models and sum(plan.values()) == int(want.sum()) > 0


def test_a_library_edit_is_in_the_next_plan():
    P = PS.load(ROOT); lib = P[P.machine.astype(str).str.startswith(PS.LASER) & P.L_mm.notna() & (P.qty_per_unit > 0)]
    model = lib.groupby('model').size().idxmax()
    before = {tuple(p[k] for k in KEY): p for p in library_units()[1][model]}
    rows = lib[lib.model == model]
    rows = rows[~rows.part.str.lower().duplicated(keep=False)]                 # parts whose name is on one row of the model
    more, gone = rows.iloc[0], rows.iloc[1]

    def change(C):
        C.loc[C.part_id == more.part_id, 'qty_per_unit'] = more.qty_per_unit + 3
        C.loc[C.part_id == gone.part_id, 'in_cut_set'] = 'No (dropped in a test)'
        new = C[C.part_id == more.part_id].copy()
        new['part_id'] = 'TEST-NEW-PART'; new['part_name'] = 'Test plate added in the library'; new['qty_per_unit'] = 2
        return pd.concat([C, new], ignore_index=True)

    with tempfile.TemporaryDirectory() as d:
        after = unit_parts(library_copy(d, change), [model])[model]
    name = lambda r: re.sub(r'\s*\([^()]*[×x][^()]*\)$', '', r['part'])         # the plan's label = name (L×W)
    by_name = lambda parts, n: [p for p in parts if name(p).lower() == str(n).lower()]
    was, now = by_name(before.values(), more.part), by_name(after, more.part)
    assert len(was) == len(now) == 1 and now[0]['per_unit'] == was[0]['per_unit'] + 3, (was, now)
    assert by_name(before.values(), gone.part) and not by_name(after, gone.part)
    added = by_name(after, 'Test plate added in the library')
    assert len(added) == 1 and added[0]['per_unit'] == 2 and added[0]['thk'] == now[0]['thk']
    assert len(after) == len(before)                                           # one part out, one in, the rest as they were


def test_a_row_the_build_would_drop_stops_it():
    first = PS.load(ROOT).part_id.iloc[0]
    laser = lambda C: C.index[C.machine.astype(str).str.startswith(PS.LASER) & C.in_cut_set.isin(PS.CUT)][0]

    def refused(change, said):
        with tempfile.TemporaryDirectory() as d:
            try: PS.load(library_copy(d, change))
            except ValueError as e: assert said in str(e) and 'Planning library' in str(e), e
            else: raise AssertionError(f'read without a word: {said}')

    def group(C): C.loc[C.part_id == first, 'plan_group'] = 'tn'; return C
    def cut(C): C.loc[laser(C), 'in_cut_set'] = 'yes'; return C
    def blank(C): C.loc[laser(C), 'in_cut_set'] = None; return C
    refused(group, 'plan_group must be one of'); refused(cut, 'in_cut_set of a laser part'); refused(blank, 'in_cut_set of a laser part')

    def spaces(C): C['plan_group'] = C.plan_group + ' '; C.loc[laser(C), 'in_cut_set'] = ' Yes '; return C
    with tempfile.TemporaryDirectory() as d:                                   # spaces around a value are not another value
        a, b = PS.load(ROOT), PS.load(library_copy(d, spaces))
    assert list(a.part_id) == list(b.part_id) and list(a.set_group) == list(b.set_group) and list(a.in_cut_set) == list(b.in_cut_set)


def test_nothing_on_the_build_path_opens_the_old_pickle():
    offline = {'parts.py', 'geom_apply.py', 'lib.py', 'excel.py'}      # the old library-making scripts (not run by a build, #464)
    hits = []
    for top in (os.path.join(APP, 'core'), os.path.join(APP, 'engine')):
        for d, _, files in os.walk(top):
            if os.path.basename(d) == 'tests': continue
            for f in files:
                if f.endswith('.py') and not (d == BUILD and f in offline) and f != 'parts_source.py':
                    with open(os.path.join(d, f), encoding='utf-8-sig') as fh:
                        if 'P.pkl' in fh.read(): hits.append(os.path.relpath(os.path.join(d, f), APP))
    assert not hits, hits


if __name__ == '__main__':
    test_loader_reads_the_cut_set(); test_plan_of_every_model_is_the_library(); test_a_library_edit_is_in_the_next_plan()
    test_a_row_the_build_would_drop_stops_it(); test_nothing_on_the_build_path_opens_the_old_pickle()
    print('PASS test_parts_source (loader, every model = the library, a library edit reaches the plan, loud on a bad row, no old pickle)')
