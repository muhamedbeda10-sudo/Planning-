# Test of the D073 stable part ids (part_ids.py, extends D053).
#   python tests/test_part_ids.py                       unit test: a part added in the middle of a model does not move any other id;
#                                                       no library file = the old numbering (model - plan_group - seq)
#   python tests/test_part_ids.py BEFORE.csv AFTER.csv [MODEL ...] [--removed=FILE]
#                                                       library check after a rebuild: every part_id of BEFORE that is still there
#                                                       names the same part (model, plan group, design code, part name), no BEFORE id
#                                                       is lost (except the ids listed in FILE, one per line, # = comment: parts that
#                                                       left the library on purpose; each of them must be gone), every part_id in
#                                                       AFTER is unique, every MODEL given has rows
# Exit code 0 = pass.
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import pandas as pd
from part_ids import assign


def P(rows):
    return pd.DataFrame([dict(model=m, set_group=g, fb=fb, part=p) for m, g, fb, p in rows])


def test_part_ids_unit():
    base = P([('11111E11M11', 'TN', 'FB-022-11111E11M11', 'Tank base'), ('11111E11M11', 'TN', 'FB-022-11111E11M11', 'Tank wall'),
              ('11111E11M11', 'TN', 'FB-022-11111E11M11', 'Tank wall'), ('11111E11M11', 'CF', 'FB-058-11111E11M11', 'Base foot')])
    ids0, old0 = assign(base, None)
    assert list(ids0) == ['11111E11M11-TN-001', '11111E11M11-TN-002', '11111E11M11-TN-003', '11111E11M11-CF-001'], list(ids0)   # old numbering
    assert old0 == set()
    lib = base.assign(part_id=ids0, plan_group=base.set_group, design_code=base.fb.str[3:]).rename(columns={'model': 'model_id', 'part': 'part_name'})
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, 'tx_cut_parts.csv'); lib.to_csv(f, index=False)
        new = pd.concat([base, P([('11111E11M11', 'TN', 'FB-022-11111E11M11', 'Lifting lug'), ('22222E11M11', 'TN', 'FB-022-22222E11M11', 'Tank base')])], ignore_index=True)
        ids, old = assign(new, f, reserved=['11111E11M11-TN-004'])
        assert list(ids[:4]) == list(ids0), list(ids)                       # existing ids unchanged
        assert ids[4] == '11111E11M11-TN-005', ids[4]                        # 'Lifting lug' sorts before 'Tank wall' but gets the next free id after the reserved one
        assert ids[5] == '22222E11M11-TN-001' and old == set(ids0)
    print('PASS unit')


def library(before, after, models, removed=()):
    a = pd.read_csv(before, dtype=str, keep_default_na=False); b = pd.read_csv(after, dtype=str, keep_default_na=False)
    assert not b.part_id.duplicated().any(), f'duplicate part_id: {sorted(b.part_id[b.part_id.duplicated()])[:10]}'
    removed = set(removed); still = sorted(removed & set(b.part_id))
    assert not still, f'{len(still)} ids listed as removed are still in AFTER: {still[:10]}'
    lost = sorted(set(a.part_id) - set(b.part_id) - removed)
    assert not lost, f'{len(lost)} part_ids of BEFORE are gone: {lost[:10]}'
    a = a[~a.part_id.isin(removed)]
    k = ['model_id', 'plan_group', 'design_code', 'part_name']
    m = a.set_index('part_id')[k].join(b.set_index('part_id')[k], rsuffix='_new')
    moved = m[(m[k].values != m[[c + '_new' for c in k]].values).any(axis=1)]
    assert not len(moved), f'{len(moved)} ids now name another part: {list(moved.index[:10])}'
    empty = [x for x in models if not (b.model_id == x).any()]
    assert not empty, f'models without rows: {empty}'
    print(f'PASS library: {len(a)} ids kept, {len(b) - len(a)} new, {len(removed)} removed as listed, all {len(b)} unique' + (f', {len(models)} models have rows' if models else ''))


if __name__ == '__main__':
    rm = [x.split('=', 1)[1] for x in sys.argv[1:] if x.startswith('--removed=')]; args = [x for x in sys.argv[1:] if not x.startswith('--removed=')]
    ids = [l.strip() for f in rm for l in open(f, encoding='utf-8') if l.strip() and not l.startswith('#')]
    if len(args) >= 2: library(args[0], args[1], args[2:], ids)
    else: test_part_ids_unit()
