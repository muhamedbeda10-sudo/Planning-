# #550 (ADR 0070, Beda 12-12 "split by units"): a plan of the method Fit the nesting puts a whole BoM on a day, so one
# (model, thk) nest group can be most of the day's laser work. Such a group is split between the lasers by units:
#   machines.split      which group, and how many of its units go to the other laser
#   cut_time.by_units   the rows of those units on the other laser; a row with units on both lasers = two rows
#   plan.py             only with laser_split.json (make_demand writes it for Fit the nesting); flagged per group
#   laser_days.share    the What-if's day the same way
#   nesting.day_units   counts the order line's units (`line_units`), not a split row's share of them
#   release check 4     the rows of a split part are read together (the pieces pulled out are known per part)
# Every other method plans whole groups, as before.
#   python -m pytest engine/plan_build/tests/test_laser_split.py
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), 'scheduler'))
import pandas as pd
from test_active_machines import CT, MC, _assign, _bodor, _lasers, _Minutes, _release
from test_laser_days import _down, _share

BOTH = lambda thk: ['Bodor 1', 'Bodor 2']
A, B, C = ('A', 5.0), ('B', 3.0), ('C', 5.0)


def _same(n, w):
    """n units of a group, each the same weight on both lasers"""
    return [{'Bodor 1': w, 'Bodor 2': w}] * n


# ---------------- machines.split: the rule ----------------
def test_a_group_that_is_most_of_the_day_gives_its_last_units_to_the_other_laser():
    W = {k: {A: 90, B: 10} for k in MC.BODORS}
    asg = MC.share(W, BOTH)
    assert asg == {A: 'Bodor 1', B: 'Bodor 2'}                                   # whole groups: 90 against 10
    assert MC.split(W, asg, lambda g: _same(10, 9), BOTH) == {A: ('Bodor 2', [6, 7, 8, 9])}   # 54 against 46; a fifth unit would pass it


def test_a_day_shared_within_the_limit_is_not_split():
    W = {k: {A: 55, B: 45} for k in MC.BODORS}
    assert MC.split(W, {A: 'Bodor 1', B: 'Bodor 2'}, lambda g: _same(10, 5.5), BOTH) == {}
    assert MC.SPLIT_OVER == 0.6                                                  # a day is split only past 60 % on one laser


def test_a_thickness_the_other_laser_does_not_cut_stays_whole_and_the_next_group_is_split():
    thick, thin_only = ('A', 8.0), lambda thk: ['Bodor 1'] if thk > 5 else ['Bodor 1', 'Bodor 2']
    W = {k: {thick: 60, C: 30, B: 10} for k in MC.BODORS}
    asked = []
    out = MC.split(W, {thick: 'Bodor 1', C: 'Bodor 1', B: 'Bodor 2'}, lambda g: asked.append(g) or _same(3, 10), thin_only)
    assert out == {C: ('Bodor 2', [1, 2])} and asked == [C]                       # C's first unit stays on its laser


def test_one_laser_or_a_one_unit_group_is_not_split():
    assert MC.split({'Bodor 1': {A: 90}}, {A: 'Bodor 1'}, lambda g: _same(10, 9), lambda thk: ['Bodor 1']) == {}
    W = {k: {A: 90, B: 10} for k in MC.BODORS}
    assert MC.split(W, {A: 'Bodor 1', B: 'Bodor 2'}, lambda g: _same(1, 90), BOTH) == {}
    assert MC.split(W, {A: 'Bodor 1', B: 'Bodor 2'}, lambda g: (), BOTH) == {}       # its rows are not whole units


def test_a_slower_laser_takes_fewer_units():
    """a unit weighs on each laser what that laser needs for it: Bodor 2 at half the speed takes 2 units, not 4"""
    W = {'Bodor 1': {A: 90, B: 10}, 'Bodor 2': {A: 180, B: 20}}
    out = MC.split(W, {A: 'Bodor 1', B: 'Bodor 2'}, lambda g: [{'Bodor 1': 9, 'Bodor 2': 18}] * 10, BOTH)
    assert out == {A: ('Bodor 2', [8, 9])}                                       # 72 against 56; a third unit = 74 against 63


def test_a_unit_too_heavy_to_move_is_passed_over_and_the_ones_before_it_are_tried():
    """the group's last unit alone would bring the other laser to the heavier one's load: it stays, two lighter ones go"""
    W = {k: {A: 100, B: 30} for k in MC.BODORS}
    units = [{'Bodor 1': w, 'Bodor 2': w} for w in (10, 10, 10, 70)]
    assert MC.split(W, {A: 'Bodor 1', B: 'Bodor 2'}, lambda g: units, BOTH) == {A: ('Bodor 2', [1, 2])}      # 80 against 50


# ---------------- cut_time.by_units: the rows ----------------
# A 5 mm (31 min a sheet): order line S1 / MO1 cuts 6 frames, 4 tanks and 4 covers, line S2 / MO2 2 tanks; B 3 mm: 1 sheet
ROWS = dict(model=['A', 'A', 'A', 'A', 'B'], thk=[5.0, 5.0, 5.0, 5.0, 3.0], so=['S1', 'S1', 'S1', 'S2', 'S3'], mo=['MO1', 'MO1', 'MO1', 'MO2', 'MO3'],
            assy=['TN', 'TC', 'CF', 'TN', 'TN'], part=['Tank wall', 'Cover', 'Frame', 'Tank wall', 'Side'],
            units=[4, 4, 6, 2, 1], qty=[8, 4, 12, 4, 2], sheets=[4.0, 2.0, 1.2, 2.0, 1.0])
KEY = ['model', 'so', 'mo', 'assy', 'part']
WHOLE = ['Bodor 1'] * 4 + ['Bodor 2']            # ROWS' lasers with whole groups: A on Bodor 1, B on Bodor 2


def _day(monkeypatch, split, rows=ROWS, ms=None, ahead=(), **slow):
    monkeypatch.setattr(CT, 'geometry', lambda L: [(std, 0) for std in L['std']])
    D = pd.DataFrame(dict(rows, day='Sun', size='1220x2440', mat='MS HR')).assign(std=lambda x: x.sheets)
    TM = _Minutes(**slow).Timer(MC._records(_lasers() if ms is None else ms)); TM.weigh(D, MC.BODORS)
    return (D, *TM.share_day(D, MC.BODORS, split, ahead))


def test_the_units_that_move_take_their_rows_and_a_row_on_both_lasers_is_two_rows(monkeypatch):
    was, D, mins, none, cuts = _day(monkeypatch, True)
    assert cuts == [('A', 5.0, {'Bodor 1': 3, 'Bodor 2': 5})] and none == []       # MO2's 2 units and units 4 to 6 of MO1
    got = {(r.mo, r.assy, r.machine): (r.units, r.qty, r.sheets, r.line_units) for r in D.itertuples()}
    assert got == {('MO1', 'TN', 'Bodor 1'): (3, 6, 3.0, 4), ('MO1', 'TN', 'Bodor 2'): (1, 2, 1.0, 4),
                   ('MO1', 'TC', 'Bodor 1'): (3, 3, 1.5, 4), ('MO1', 'TC', 'Bodor 2'): (1, 1, 0.5, 4),
                   ('MO1', 'CF', 'Bodor 1'): (3, 6, 0.6, 6), ('MO1', 'CF', 'Bodor 2'): (3, 6, 0.6, 6),      # frames 4 to 6: no tank
                   ('MO2', 'TN', 'Bodor 2'): (2, 4, 2.0, 2), ('MO3', 'TN', 'Bodor 2'): (1, 2, 1.0, 1)}
    assert {k: round(v, 1) for k, v in mins.items()} == {'Bodor 1': 158.1, 'Bodor 2': 139.1}     # whole groups: 285.2 against 12
    # nothing is lost: each part's pieces, units and sheets are the plan's
    for c in ('qty', 'units', 'sheets', 'std'):
        assert D.groupby(KEY)[c].sum().round(6).to_dict() == was.groupby(KEY)[c].sum().round(6).to_dict(), c
    assert (D.qty * D.line_units == D.units * D.groupby(KEY).qty.transform('sum')).all()        # pieces a unit: the same on both
    assert list(D.columns) == list(was.columns) + ['machine', 'line_units']
    assert D.dtypes.drop(['machine', 'line_units']).equals(was.dtypes) and D.line_units.dtype == was.units.dtype     # the rows' types are kept


def test_a_unit_of_a_line_stays_on_one_laser(monkeypatch):
    _, D, _, _, _ = _day(monkeypatch, True)
    on = {}                                    # (order line, unit number) -> the lasers that cut a piece of it
    for r in D[D.model == 'A'].itertuples():   # a line's first units stay, its last units move
        first = 1 if r.machine == 'Bodor 1' else r.line_units - r.units + 1
        for k in range(first, first + r.units): on.setdefault((r.mo, k), set()).add(r.machine)
    assert all(len(v) == 1 for v in on.values()) and len(on) == 8
    assert {k for k, v in on.items() if v == {'Bodor 2'}} == {('MO1', 4), ('MO1', 5), ('MO1', 6), ('MO2', 1), ('MO2', 2)}


def test_without_the_split_the_groups_stay_whole_and_the_rows_are_untouched(monkeypatch):
    was, D, mins, none, cuts = _day(monkeypatch, False)
    assert cuts == [] and list(D.machine) == WHOLE and 'line_units' not in D.columns
    assert D.drop(columns='machine').equals(was)
    assert {k: round(v, 1) for k, v in mins.items()} == {'Bodor 1': 285.2, 'Bodor 2': 12.0}


def test_a_balanced_day_asked_to_split_only_gains_the_line_units(monkeypatch):
    rows = dict(ROWS, sheets=[0.2, 0.1, 0.1, 0.1, 1.0])                           # A 15.5 min against B 12 min
    was, D, _, _, cuts = _day(monkeypatch, True, rows)
    assert cuts == [] and list(D.line_units) == ROWS['units'] and D.drop(columns=['machine', 'line_units']).equals(was)


def test_rows_that_are_not_whole_units_or_name_no_order_line_stay_whole(monkeypatch):
    for rows in (dict(ROWS, qty=[7, 4, 12, 4, 2]),                                # pieces cut ahead in an older plan (D076)
                 dict(ROWS, mo=['MO1', None, 'MO1', 'MO2', 'MO3']), dict(ROWS, units=[4, 4, 0, 2, 1]), dict(ROWS, units=[4, 4, None, 2, 1])):
        _, D, _, _, cuts = _day(monkeypatch, True, rows)
        assert cuts == [] and list(D.machine) == WHOLE


def test_a_row_that_lost_pieces_cut_ahead_keeps_its_group_whole(monkeypatch):
    """D076: 4 of the 8 tank walls were cut in an older plan. The 4 left still divide by the 4 units, but they are not
    1 piece a unit: the plan names the row and its group is not split"""
    rows = dict(ROWS, qty=[4, 4, 12, 4, 2])
    _, D, _, _, cuts = _day(monkeypatch, True, rows, ahead={('A', 'S1', 'MO1', 'TN', 'Tank wall')})
    assert cuts == [] and list(D.machine) == WHOLE
    assert _day(monkeypatch, True, rows, ahead={('B', 'S3', 'MO3', 'TN', 'Side')})[4] != []      # another group's row: A is split


def test_the_two_parts_of_a_row_add_up_to_its_sheets(monkeypatch):
    """the part that moves takes what the part that stays left of the row's sheets; only a row too small for two parts
    of 0.01 gains a hundredth"""
    rows = dict(ROWS, sheets=[0.05, 0.07, 0.15, 2.0, 0.1])
    was, D, _, _, cuts = _day(monkeypatch, True, rows)
    assert cuts != [] and len(D) > len(was)
    assert D.groupby(KEY).sheets.sum().round(6).to_dict() == was.groupby(KEY).sheets.sum().round(6).to_dict()
    tiny = dict(ROWS, sheets=[0.01, 0.07, 0.15, 2.0, 0.1])
    _, D, _, _, _ = _day(monkeypatch, True, tiny)
    assert list(D[(D.mo == 'MO1') & (D.assy == 'TN')].sheets) == [0.01, 0.01]


def test_a_thickness_the_other_laser_does_not_cut_is_not_split(monkeypatch):
    _, D, _, none, cuts = _day(monkeypatch, True, ms=_lasers(BOD2=[None, 3]))     # the other Bodor: up to 3 mm
    assert cuts == [] and none == [] and list(D.machine) == WHOLE


def test_a_split_row_keeps_at_least_its_net_area_in_sheets(monkeypatch):
    """a row's sheets never go under its net area (release item 5): the share is rounded as plan.py rounds a row"""
    rows = dict(ROWS, floor=[3.999, 1.999, 1.199, 1.999, 0.9], net=[3.9, 1.9, 1.1, 1.9, 0.8])
    _, D, _, _, _ = _day(monkeypatch, True, rows)
    assert (D.sheets >= D['floor'] - 1e-9).all() and (D['floor'] >= D.net).all()
    cf = D[(D.assy == 'CF')]
    assert list(cf.sheets) == [0.6, 0.6] and list(cf['floor'].round(4)) == [0.5995, 0.5995]


# ---------------- plan.py: only a plan that asks for it ----------------
def test_the_plan_splits_only_with_laser_split_json_and_flags_the_group(tmp_path, monkeypatch):
    whole = _assign(tmp_path, monkeypatch, _lasers(), ROWS)
    assert list(whole['L'].machine) == WHOLE and whole['flags'] == [] and 'line_units' not in whole['L'].columns
    assert whole['load']['Sun'] == {'Bodor 1': 4.8, 'Bodor 2': 0.2}
    (tmp_path / 'laser_split.json').write_text(json.dumps(dict(by='units')))
    g = _assign(tmp_path, monkeypatch, _lasers(), ROWS)
    assert g['flags'] == [('Sun', 'A', '', 5.0, 'split between the lasers by units on Sun (ADR 0070): Bodor 1 3 units, Bodor 2 5 units', 0, 0)]
    assert g['load']['Sun'] == {'Bodor 1': 2.6, 'Bodor 2': 2.3} and len(g['L']) == 8
    assert int(g['L'].qty.sum()) == sum(ROWS['qty']) and list(g['L'].index) == list(range(8))


def test_the_plan_keeps_a_group_with_pieces_cut_ahead_whole(tmp_path, monkeypatch):
    (tmp_path / 'laser_split.json').write_text('{}')
    ca = [dict(day='Sun', model='A', so='S1', mo='MO1', assy='TN', part='Tank wall', pieces=4)]
    g = _assign(tmp_path, monkeypatch, _lasers(), dict(ROWS, qty=[4, 4, 12, 4, 2]), ca=ca)
    assert list(g['L'].machine) == WHOLE and g['flags'] == []
    g = _assign(tmp_path, monkeypatch, _lasers(), ROWS, ca=[dict(ca[0], day='Mon')])           # cut ahead on another day's rows
    assert len(g['L']) == 8


def test_a_laser_down_that_day_leaves_nothing_to_split_with(tmp_path, monkeypatch):
    (tmp_path / 'laser_split.json').write_text('{}'); _down(tmp_path, {'Sun': ['BOD2']})
    g = _assign(tmp_path, monkeypatch, _lasers(), ROWS)
    assert set(g['L'].machine) == {'Bodor 1'} and g['flags'] == [] and len(g['L']) == 5


# ---------------- the What-if's day, the day's units, the method that asks ----------------
def _what_if_rows(**more):
    return pd.DataFrame(dict(ROWS, day='Sun', size='1220x2440', mat='MS HR', **more)).assign(std=lambda x: x.sheets)


def test_the_what_if_day_is_split_the_same_way(monkeypatch):
    D, per, nocut, _ = _share(monkeypatch, _lasers(), None, _what_if_rows(), split=True)
    assert [(r['laser'], r['pieces'], r['minutes']) for r in per] == [('BOD1', 15, 158.1), ('BOD2', 15, 139.1)] and nocut == []
    D, per, _, _ = _share(monkeypatch, _lasers(), None, _what_if_rows())
    assert [(r['laser'], r['pieces'], r['minutes']) for r in per] == [('BOD1', 28, 285.2), ('BOD2', 2, 12.0)]


def test_the_what_if_rows_of_a_line_cut_over_several_days_carry_the_days_own_area(monkeypatch):
    """the rates rows hold an order line's whole quantity: a day's rows take the day's share of its sheets AND of its net
    area, so a row split between the lasers is not lifted to the area of the whole line"""
    import nest_preview as NV
    L = _what_if_rows(machine='Bodor 1').assign(day='RATES', units=[40, 40, 60, 20, 10], qty=[80, 40, 120, 40, 20],
                                               sheets=[40.0, 20.0, 12.0, 20.0, 10.0], floor=[36.0, 18.0, 11.0, 18.0, 9.0], net=[35.0, 17.0, 10.0, 17.0, 8.0])
    sched = {'Sun': [dict(model=m, so=so, mo=mo, assy=a, units=u) for m, so, mo, a, u in zip(ROWS['model'], ROWS['so'], ROWS['mo'], ROWS['assy'], ROWS['units'])]}
    day = NV.day_rows(L, sched)
    assert list(day.sheets) == ROWS['sheets'] and list(day['floor'].round(3)) == [3.6, 1.8, 1.1, 1.8, 0.9] and list(day.net.round(3)) == [3.5, 1.7, 1.0, 1.7, 0.8]
    D, per, _, _ = _share(monkeypatch, _lasers(), None, day, split=True)
    assert round(D.sheets.sum(), 2) == round(sum(ROWS['sheets']), 2) and [r['sheets'] for r in per] == [5.1, 5.1]


def test_the_day_counts_the_units_of_the_order_line_not_of_a_split_row(monkeypatch):
    import nesting
    _, D, _, _, _ = _day(monkeypatch, True)
    units = nesting.day_units(D, 'Sun')
    assert units.to_dict() == {('A', 'MO1', 'CF'): 6, ('A', 'MO1', 'TC'): 4, ('A', 'MO1', 'TN'): 4, ('A', 'MO2', 'TN'): 2, ('B', 'MO3', 'TN'): 1}
    assert nesting.day_units(D.drop(columns='line_units'), 'Sun')[('A', 'MO1', 'TN')] == 3      # what a count of the rows' own units would say


def _part(n, machine, units, qty):
    """a day sheet row of the part 'Plate' (2 pieces a unit) of one order line, as the release check reads it"""
    r = _bodor(n, machine); r[9:12] = ['Plate', units, qty]
    return r


def test_release_item_4_reads_the_rows_of_a_split_part_together(tmp_path, monkeypatch):
    """4 units x 2 pieces, 3 units on Bodor 1 and 1 on Bodor 2; the nesting pulled a piece out of each row to an earlier
    day, and the ledger knows the 2 pieces per part: 5 + 1 left + 2 pulled = 4 units x 2. The plan's rows carry the
    line's 4 units (LU)"""
    k = ('Sun', 'M1', 'MO', 'TN', 'Plate'); po, lu = {k: 2}, {k: 4}
    check = lambda rows, **more: _release(tmp_path, monkeypatch, _lasers(), rows, PO=po, **more)['res'][4]
    assert check([_part(1, 'Bodor 1', 3, 5), _part(2, 'Bodor 2', 1, 1)], LU=lu) == []
    assert check([_part(1, 'Bodor 1', 3, 4), _part(2, 'Bodor 2', 1, 1)], LU=lu) == [('Sun', 1, 'Plate', 3, 4), ('Sun', 2, 'Plate', 1, 1)]    # a piece is missing
    # the row on Bodor 2 was all pulled ahead (2 pieces) and is gone: the row left is still read over the line's 4 units
    assert check([_part(1, 'Bodor 1', 3, 6)], LU=lu) == [] and check([_part(1, 'Bodor 1', 3, 5)], LU=lu) == [('Sun', 1, 'Plate', 3, 5)]
    # a part the library lists on two rows (1 and 2 pieces a unit), split 3 + 1: 3 + 6 + 1 + 2 = 4 units x 3
    rows = [_part(1, 'Bodor 1', 3, 3), _part(2, 'Bodor 1', 3, 6), _part(3, 'Bodor 2', 1, 1), _part(4, 'Bodor 2', 1, 2)]
    assert _release(tmp_path, monkeypatch, _lasers(), rows, LU=lu)['res'][4] == []


def test_release_item_4_of_a_plan_that_is_not_split_reads_row_by_row_as_before(tmp_path, monkeypatch):
    po = {('Sun', 'M1', 'MO', 'TN', 'Plate'): 2}
    check = lambda rows, **more: _release(tmp_path, monkeypatch, _lasers(), rows, **more)['res'][4]
    assert check([_part(1, 'Bodor 1', 4, 6)], PO=po) == [] and check([_part(1, 'Bodor 1', 4, 7)], PO=po) == [('Sun', 1, 'Plate', 4, 7)]
    assert check([_part(1, 'Bodor 1', 4, 4), _part(2, 'Bodor 1', 4, 8)]) == []                    # a part listed on two rows: each whole units
    assert check([_part(1, 'Bodor 1', 4, 5), _part(2, 'Bodor 1', 4, 7)]) == [('Sun', 1, 'Plate', 4, 5), ('Sun', 2, 'Plate', 4, 7)]   # 12 pieces, no row whole
    assert check([_part(1, 'Bodor 1', 0, 2)]) == [('Sun', 1, 'Plate', 0, 2)]                      # no units: listed, not a crash


def test_only_fit_the_nesting_asks_for_the_split():
    import fit_nesting as FN
    assert FN.splits_lasers(FN.NAME) and not any(FN.splits_lasers(m) for m in ('by_model', 'manual', '', None))
