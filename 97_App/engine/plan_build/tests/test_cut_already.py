# ADR 0071 (#463): the pieces cut already for a line of this plan (a nesting's pieces pulled ahead in an older plan, D076,
# and the pieces the cutting papers recorded beyond the order's complete units) come off the plan, part by part:
#   plan.py      its cut-ahead block run on a small plan: sheet rows and profile lines lose the pieces in day order (the
#                order's own SO first), a row cut already in full is dropped and kept in the ledger with its units, a row
#                that keeps pieces keeps a row's rounding, the flags name each day's pieces and the pieces no row takes
#   release      item 4 reads a profile line with the pieces taken off it (the ledger's kind 'profile'); item 6 counts
#                a line whose rows are all cut already on its day (the ledger's units)
#   python -m pytest engine/plan_build/tests/test_cut_already.py
import collections, json, os, re
import pandas as pd
from test_active_machines import CT, MC, PLAN, _block, _lasers, _release
import parts_source as PS

LINE = dict(model='M1', so='S1', mo='MO1', assy='TN')
SHEET = dict(thk=3.0, mat='MS HR', size='1220x2440')
WALLS = dict(day=['Sun', 'Mon', 'Sun'], model='M1', so='S1', mo=['MO1', 'MO1', 'MO2'], assy='TN', part='Wall', **SHEET,
             units=[2, 2, 1], qty=[8, 8, 4], sheets=[2.0, 2.0, 1.0], net=[1.6, 1.6, 0.8], floor=[1.8, 1.8, 0.9])


def _plan(tmp_path, monkeypatch, pieces, rows=WALLS, prof=None):
    """plan.py's cut-ahead block on a small plan -> the block's names. No rows given: two days of one order line (a wall
    4 a unit, an angle 3 a unit, a rod 1 a unit) and a second order's wall"""
    monkeypatch.chdir(tmp_path)
    bar = lambda day, part, qty: dict(LINE, day=day, machine='Saw', part=part, size='40 x 40 x 4', units=2, qty=qty)
    if prof is None: prof = dict(Sun=[bar('Sun', 'Angle PCs', 6), bar('Sun', 'Rod', 2)], Mon=[bar('Mon', 'Angle PCs', 6)])
    json.dump(pieces, open('cut_ahead.json', 'w'))
    g = dict(pd=pd, json=json, re=re, collections=collections, CT=CT, L=pd.DataFrame(rows), prof=collections.OrderedDict(prof), flags=[], parts_source=PS,
             canon_name=lambda p: p)
    exec(_block(os.path.join(PLAN, 'plan.py'), 'import os as _os', '# ---- Bodor assignment'), g)
    g['ledger'] = g['CA']                                    # written as cut_ahead_applied.json once the lasers are shared
    return g


def _piece(part, n, **line): return dict(LINE, part=part, pieces=n, source_plan='P1', **line)


def test_no_pieces_cut_already_leaves_the_plan_as_it_was(tmp_path, monkeypatch):
    g = _plan(tmp_path, monkeypatch, [])
    assert list(g['L'].qty) == [8, 8, 4] and [pl['qty'] for v in g['prof'].values() for pl in v] == [6, 2, 6]
    assert g['flags'] == [] and g['ledger'] == []


def test_pieces_cut_already_come_off_the_sheet_rows_and_the_profile_lines(tmp_path, monkeypatch):
    g = _plan(tmp_path, monkeypatch, [_piece('Wall', 10), _piece('Angle', 7), _piece('Rod', 5), _piece('Lug', 2, model='M9', mo='MO9', assy='CF')])
    L = g['L']
    # the first day's wall is cut in full (dropped), the second day's keeps 6 of 8 and three quarters of its sheets;
    # the other order's wall is not touched
    assert [(r.day, r.mo, r.qty, r.sheets, r.units) for r in L.itertuples()] == [('Mon', 'MO1', 6, 1.5, 2), ('Sun', 'MO2', 4, 1.0, 1)]
    assert {d: [(pl['part'], pl['qty']) for pl in v] for d, v in g['prof'].items()} == {'Sun': [], 'Mon': [('Angle PCs', 5)]}
    # the ledger keeps each row's units (a row cut in full still counts on its day) and what the Machine plan's line needs
    assert [(x['day'], x['so'], x['part'], x['pieces'], x['units'], x.get('kind'), x['source_plan']) for x in g['ledger']] == [
        ('Sun', 'S1', 'Wall', 8, 2, None, 'P1'), ('Mon', 'S1', 'Wall', 2, 2, None, 'P1'),
        ('Sun', 'S1', 'Angle', 6, 2, 'profile', 'P1'), ('Mon', 'S1', 'Angle', 1, 2, 'profile', 'P1'), ('Sun', 'S1', 'Rod', 2, 2, 'profile', 'P1')]
    assert [(x['thk'], x['mat'], x['size']) for x in g['ledger'][:2]] == [(3.0, 'MS HR', '1220x2440')] * 2
    assert [x.get('left') for x in g['ledger']] == [0, 6, None, None, None]      # #559: what a sheet part's rows keep that day (0 = no row left)
    assert [(x['machine'], x['size']) for x in g['ledger'][2:]] == [('Saw', '40 x 40 x 4')] * 3
    assert g['flags'] == [
        ('', 'M1', 'TN', '', 'MO MO1: 3 pcs of Rod cut already, no row of this plan takes them (D076)', 0, 0),
        ('', 'M9', 'CF', '', 'MO MO9: 2 pcs of Lug cut already, no row of this plan takes them (D076)', 0, 0),
        ('Sun', 'M1', 'TN', '', 'MO MO1: 16 pcs of 3 parts cut already, taken off the rows of Sun (ADR 0071)', 0, 0),
        ('Mon', 'M1', 'TN', '', 'MO MO1: 3 pcs of 2 parts cut already, taken off the rows of Mon (ADR 0071)', 0, 0)]
    assert all(len(f) == 7 for f in g['flags'])                                  # the flags sheet's seven columns


def test_a_row_that_keeps_pieces_keeps_a_rows_rounding(tmp_path, monkeypatch):
    """20 lugs on 0.08 sheets, 19 cut already: the one lug left is never a row of 0.00 sheets (release item 2), and a
    row is never under its net area"""
    row = lambda part, sheets, floor: dict(LINE, **SHEET, day='Sun', part=part, units=1, qty=20, sheets=sheets, net=floor, floor=floor)
    g = _plan(tmp_path, monkeypatch, [_piece('Lug', 19), _piece('Plate', 10)], rows=[row('Lug', 0.08, 0.0), row('Plate', 1.0, 0.9)], prof={})
    assert [(r.part, r.qty, r.sheets) for r in g['L'].itertuples()] == [('Lug', 1, 0.01), ('Plate', 10, 0.5)]
    assert g['L'].floor.round(3).tolist() == [0.0, 0.45]
    assert g['flags'] == [('Sun', 'M1', 'TN', '', 'MO MO1: 29 pcs of 2 parts cut already, taken off the rows of Sun (ADR 0071)', 0, 0)]
    one = _plan(tmp_path, monkeypatch, [_piece('Lug', 1)], rows=[row('Lug', 0.08, 0.0)], prof={})
    assert one['flags'][0][4] == 'MO MO1: 1 pcs of 1 part cut already, taken off the rows of Sun (ADR 0071)'


def test_an_orders_pieces_come_off_its_own_so_first_then_its_other_lines(tmp_path, monkeypatch):
    """Production Control keys an order by its MO, or its BoM when it has none: the pieces name one SO of it"""
    row = lambda day, so: dict(SHEET, model='M1', so=so, mo='', assy='TN', day=day, part='Wall', units=1, qty=4, sheets=1.0, net=0.8, floor=0.9)
    bar = lambda day, so: dict(model='M1', so=so, mo='', assy='TN', day=day, machine='Saw', part='Angle PCs', size='40 x 40 x 4', units=1, qty=3)
    g = _plan(tmp_path, monkeypatch, [_piece('Wall', 6, so='S2', mo=''), _piece('Angle', 4, so='S2', mo='')],
              rows=[row('Sun', 'S1'), row('Mon', 'S2')], prof=dict(Sun=[bar('Sun', 'S1')], Mon=[bar('Mon', 'S2')]))
    assert [(r.day, r.so, r.qty) for r in g['L'].itertuples()] == [('Sun', 'S1', 2)]
    assert g['flags'][0] == ('Mon', 'M1', 'TN', '', 'MO -: 7 pcs of 2 parts cut already, taken off the rows of Mon (ADR 0071)', 0, 0)
    assert {d: [(pl['so'], pl['qty']) for pl in v] for d, v in g['prof'].items()} == {'Sun': [('S1', 2)], 'Mon': []}
    assert [(x['day'], x['so'], x['part'], x['pieces']) for x in g['ledger']] == [
        ('Mon', 'S2', 'Wall', 4), ('Sun', 'S1', 'Wall', 2), ('Mon', 'S2', 'Angle', 3), ('Sun', 'S1', 'Angle', 1)]


def test_a_profile_part_cut_in_more_than_one_size_keeps_its_pieces(tmp_path, monkeypatch):
    """the papers name the part, not its size: which of the two sizes is cut already cannot be told"""
    rod = lambda size: dict(LINE, day='Sun', machine='Saw', part='Rod', size=size, units=2, qty=4)
    g = _plan(tmp_path, monkeypatch, [_piece('Rod', 3)], rows=dict(WALLS), prof=dict(Sun=[rod('8 x 560'), rod('8 x 1280')]))
    assert [pl['qty'] for pl in g['prof']['Sun']] == [4, 4] and g['ledger'] == []
    assert g['flags'] == [('', 'M1', 'TN', '', 'MO MO1: 3 pcs of Rod cut already, not taken off: this plan cuts the part in more than one size (ADR 0071)', 0, 0)]


def test_a_replan_leaves_the_frozen_days_pieces_with_the_accepted_plan(tmp_path, monkeypatch):
    """ADR 0072: the pieces cut beyond the complete units belong to the units owed from before the frozen day (first),
    then to the units that day still cuts (held), then to the rest: the re-plan takes off the first and the last, by the
    pieces one unit of the line takes (a wall 4, an angle 3, a rod 1), and never less than a kept day's nesting pulled
    ahead for it (sure)"""
    g = _plan(tmp_path, monkeypatch, [_piece('Wall', 14, first=1, held=2, sure=4),      # 4 of the unit owed + 2 past the day's 8
                                      _piece('Angle', 5, held=1),                         # 3 are the day's, 2 past it
                                      _piece('Rod', 1, held=2, sure=2),                   # the day's own; a nesting pulled 2 ahead
                                      _piece('Lug', 5, held=1)])                          # no row of this plan: none taken, none flagged as left
    assert [(r.day, r.mo, r.qty) for r in g['L'].itertuples()] == [('Sun', 'MO1', 2), ('Mon', 'MO1', 8), ('Sun', 'MO2', 4)]
    assert {d: [(pl['part'], pl['qty']) for pl in v] for d, v in g['prof'].items()} == {'Sun': [('Angle PCs', 4)], 'Mon': [('Angle PCs', 6)]}
    assert [(x['part'], x['pieces']) for x in g['ledger']] == [('Wall', 6), ('Angle', 2), ('Rod', 2)]
    kept = [f[4] for f in g['flags'] if 'ADR 0072' in f[4]]
    assert kept == ['MO MO1: 8 pcs of Wall cut already stay with the day the accepted plan keeps (ADR 0072)',
                    'MO MO1: 3 pcs of Angle cut already stay with the day the accepted plan keeps (ADR 0072)',
                    'MO MO1: 5 pcs of Lug cut already stay with the day the accepted plan keeps (ADR 0072)'], g['flags']
    assert not [f for f in g['flags'] if 'no row of this plan' in f[4]]


def test_pieces_of_a_replan_with_no_frozen_units_come_off_whole(tmp_path, monkeypatch):
    """a line the accepted plan keeps no unit of on its frozen day: its pieces are the re-plan's, as ADR 0071"""
    g = _plan(tmp_path, monkeypatch, [_piece('Wall', 10, first=2)])
    assert [(r.day, r.mo, r.qty) for r in g['L'].itertuples()] == [('Mon', 'MO1', 6), ('Sun', 'MO2', 4)]


def test_the_ledger_names_the_laser_of_each_row(tmp_path, monkeypatch):
    """the row's own laser; a row cut already in full: its (model, thickness) group's that day, else the first laser
    that cuts the thickness. The Machine plan puts the line on it"""
    monkeypatch.chdir(tmp_path)
    L = pd.DataFrame(dict(day='Sun', model='M1', so='S1', mo='MO1', assy='TN', part=['Lid', 'Wall'], thk=3.0, machine=['Bodor 2', 'Bodor 1']))
    entry = lambda part, thk, **more: dict(LINE, day='Sun', part=part, thk=thk, pieces=1, **more)
    CA = [entry('Wall', 3.0), entry('Base', 3.0), entry('Rib', 8.0), entry('Rod', None, kind='profile', machine='Saw')]
    g = dict(json=json, L=L, CA=CA, MC=MC, MS=MC._records(_lasers(BOD1=[None, 5])), BOD=list(MC.BODORS))
    exec(_block(os.path.join(PLAN, 'plan.py'), '_own={}; _grp={}', 'json.dump(CA,'), g)
    assert [c['machine'] for c in CA] == ['Bodor 1', 'Bodor 2', 'Bodor 2', 'Saw']
    assert json.load(open(tmp_path / 'cut_ahead_applied.json')) == CA


def test_release_item_4_reads_a_profile_line_with_its_pieces_cut_already(tmp_path, monkeypatch):
    """2 units x 3 angles, 1 cut already: the line asks 5. Whole units only with the ledger's piece"""
    prof = [[1, 'Saw', 'M1', 'S1', 'MO1', 'TN', 'Angle PCs', '40 x 40 x 4', 2, 5, None, '']]
    check = lambda **more: _release(tmp_path, monkeypatch, _lasers(), [], prof, **more)['res'][4]
    assert check() == [('Sun', 'profile', 'Angle PCs', 2, 5)]
    assert check(CAP=collections.Counter({('Sun', 'M1', 'S1', 'MO1', 'TN', 'angle'): 1})) == []
    assert check(CAP=collections.Counter({('Mon', 'M1', 'S1', 'MO1', 'TN', 'angle'): 1})) != []    # another day's line
    assert check(CAP=collections.Counter({('Sun', 'M1', 'S2', 'MO1', 'TN', 'angle'): 1})) != []    # another SO's line
    prof[0][8] = 0                                                               # a line with no units is never whole units
    assert check() == [('Sun', 'profile', 'Angle PCs', 0, 5)]


def test_the_older_rows_pieces_come_off_the_line_of_the_same_mo(tmp_path, monkeypatch):
    """By the MO: the backlog has the order as S1, this week's sheet as S-1: the pieces cut for it come off the new line, a re-plan's
    (units the accepted plan keeps) by what a unit of that line takes"""
    rows = dict(WALLS, so='S-1')
    g = _plan(tmp_path, monkeypatch, [_piece('Wall', 10)], rows=rows, prof={})
    assert [(r.day, r.mo, r.so, r.qty) for r in g['L'].itertuples()] == [('Mon', 'MO1', 'S-1', 6), ('Sun', 'MO2', 'S-1', 4)]
    g = _plan(tmp_path, monkeypatch, [_piece('Wall', 10, held=1)], rows=rows, prof={})          # a wall is 4 a unit: 4 stay with the kept day
    assert [(r.day, r.mo, r.qty) for r in g['L'].itertuples()] == [('Sun', 'MO1', 2), ('Mon', 'MO1', 8), ('Sun', 'MO2', 4)]
    # without an MO the sales order says which line it is
    g = _plan(tmp_path, monkeypatch, [_piece('Wall', 10, held=1, mo='-')], rows=dict(rows, mo='-'), prof={})
    assert list(g['L'].qty) == [8, 8, 4]


def test_pieces_cut_under_an_earlier_name_come_off_the_same_part(tmp_path, monkeypatch):
    """T022: cut ahead by a plan of today's data, or of another version of the project; a name that would mean two parts means none, and
    a part whose name stands in the plan keeps it"""
    side = lambda name, laser=True, group='TN': dict(name=name, group=group, L=400.0, W=299.6, laser=laser)
    (tmp_path / 'names.json').write_text(json.dumps([['M1', side('Wall'), side('5mm MS 1')], ['M1', side('Old', False, 'CF'), side('5mm MS 2 (9×9)', False)],
        ['M1', side('Two'), side('5mm MS 1')], ['M1', side('Two'), side('5mm MS 3')], ['M1', side('5mm MS 1'), side('5mm MS 3')]])); monkeypatch.setenv('PLAN_LIBRARY', str(tmp_path))
    row = dict(LINE, **SHEET, day='Sun', part='5mm MS 1 (400×300)', units=2, qty=8, sheets=2.0, net=1.6, floor=1.8)
    g = _plan(tmp_path, monkeypatch, [_piece('Wall (400×300)', 3), _piece('Old', 1, assy='CF'), _piece('Two (400×300)', 1), _piece('5mm MS 1 (400×300)', 1)], rows=[row],
              prof=dict(Sun=[dict(LINE, day='Sun', machine='Saw', part='5mm MS 2 (9×9)', size='x', units=2, qty=4)]))
    assert list(g['L'].qty) == [4] and [pl['qty'] for pl in g['prof']['Sun']] == [3] and [f[4] for f in g['flags'] if 'no row' in f[4]] == ['MO MO1: 1 pcs of Two (400×300) cut already, no row of this plan takes them (D076)']


def test_pieces_under_a_name_the_plan_does_not_have_are_said_and_counted(tmp_path, monkeypatch):
    """the line is in the plan, its part has another name in it: cut again. A re-plan says so too, and never that all of them stay with
    the day it keeps. Pieces beyond the need, and those of a line that is not in the plan, are not among them"""
    held = dict(held=1, first=1); json.dump(dict(M1=1), open(tmp_path / 'projects.json', 'w')); monkeypatch.setenv('PLAN_LIBRARY', str(tmp_path))
    g = _plan(tmp_path, monkeypatch, [_piece('Old wall', 10, **held), _piece('Old bar', 3), _piece('Wall', 99), _piece('Lug', 2, model='M9', mo='MO9')])
    assert dict(g['LOOSE']) == {'M1': 13}
    assert [f[4] for f in g['flags'] if 'Old wall' in f[4]] == ['MO MO1: 10 pcs of Old wall cut already, no row of this plan takes them (D076)']
