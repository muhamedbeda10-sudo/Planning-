# #493 (ADR 0057): laser minutes come from the machines' own cut parameters (the library's "Laser cut parameters": one row
# per laser + material class + thickness) and each machine's speed setting in Plant setup.
#   the rule       minutes = cut length / (cut speed x speed setting) + pierces x time per pierce + sheets x handling
#   the plant      one 1500x3000 sheet of 5 mm on the 6000W (nest 14006E15M16-10U-5mm: 21.0 m, 54 pierces) took 38 min
#   a missing row  read from its neighbours and said so; never a stop
#   python -m pytest engine/plan_build/tests/test_cut_time.py
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); PLAN = os.path.join(os.path.dirname(HERE), 'plan'); sys.path.insert(0, PLAN)
sys.path.append(os.path.normpath(os.path.join(HERE, '..', '..', '..')))      # 97_App: the app's own reader of machines.csv (core.library)
import pandas as pd
import pytest
import cut_time as CT
from core import library

ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..', '..'))          # planner/: the library file shipped with it
SHEET = dict(cut_mm=21000.0, pierces=54)                                     # Beda's validation sheet (12-12)
MS = {'BOD1': dict(active=True, thk=[None, None], speed=35), 'BOD2': dict(active=True, thk=[None, 5], speed=35)}


def test_the_plants_sheet_at_the_machines_speed_setting():
    tab = CT.table(ROOT)
    speed, pierce, how = CT.figure(tab, 'BOD1', CT.CARBON, 5.0)
    assert (speed, pierce, how) == (40.0, 1.0, '')
    assert CT.minutes(SHEET['cut_mm'], 0, speed, pierce, 0.35) == pytest.approx(25.0)        # the cut alone at 35 %
    assert CT.minutes(SHEET['cut_mm'], 0, speed, pierce) == pytest.approx(8.75)             # at the parameter speed
    assert CT.minutes(0, SHEET['pierces'], speed, pierce, 0.35) == pytest.approx(0.9)       # the setting slows no pierce
    t = CT.Timer(MS, tab).minutes('Bodor 1', 'MS HR', 5.0, **SHEET)
    assert t == pytest.approx(25.9) and t < 38                                              # the rest: handling the sheet


def test_the_plants_sheet_with_the_handling_of_the_machines_file():
    """D1 of the efficiency plan (Beda 30-12): 8 minutes to load and unload a 1220 x 2440 sheet, on both lasers. The
    plant's sheet is a 1500 x 3000 one = 1.512 of them: 25.9 + 12.1 = the 38 minutes it took"""
    ms, std = library.plan_machines(ROOT), 1500 * 3000 / (1220 * 2440)
    assert [ms[c]['handling'] for c in ('BOD1', 'BOD2')] == [8.0, 8.0]
    tm = CT.Timer(ms, CT.table(ROOT))
    assert tm.minutes('Bodor 1', 'MS HR', 5.0, **SHEET, sheets=std) == pytest.approx(38, abs=1)
    assert tm.minutes('Bodor 1', 'MS HR', 5.0, 0, 0, sheets=1) == tm.minutes('Bodor 2', 'MS HR', 5.0, 0, 0, sheets=1) == 8.0
    assert tm.minutes('Bodor 1', 'MS HR', 5.0, **SHEET) == pytest.approx(25.9)              # a row with no sheets: no handling
    assert tm.notes([('Bodor 1', 'MS HR', 5.0)])['handling_min'] == {'Bodor 1': 8.0}        # said beside the plan's hours


def test_a_plans_rows_carry_the_handling_of_their_sheets(monkeypatch):
    """the way of a build (weigh, share_day): a row's minutes hold 8 x its STANDARD sheets ('std'), not its own sheets; with
    the machines' handling taken out, exactly that much less, on each laser and in the day's hours"""
    monkeypatch.setattr(CT, 'geometry', lambda L: [(21000.0, 54.0)] * len(L))
    big = 1500 * 3000 / (1220 * 2440)
    rows = dict(day='Sun', model=['A', 'B'], thk=5.0, mat='MS HR', sheets=[2.0, 1.0], std=[2 * big, 1.0])

    def day(ms):
        L, tm = pd.DataFrame(rows), CT.Timer(ms, CT.table(ROOT)); tm.weigh(L, ['Bodor 1', 'Bodor 2'])
        return L, tm.share_day(L, ['Bodor 1'])[1]['Bodor 1']
    (L, h), (L0, h0) = day(library.plan_machines(ROOT)), day(MS)
    for k in ('min:Bodor 1', 'min:Bodor 2'):
        assert list(L[k] - L0[k]) == pytest.approx([16 * big, 8])
    assert list(L0['min:Bodor 1']) == pytest.approx([25.9, 25.9]) and h - h0 == pytest.approx(16 * big + 8)


def test_each_laser_reads_its_own_rows():
    tm = CT.Timer(MS, CT.table(ROOT))
    assert tm.minutes('Bodor 1', 'MS HR', 5.0, 60000, 0) == pytest.approx(60000 / (40 * 0.35) / 60)
    assert tm.minutes('Bodor 2', 'MS HR', 5.0, 60000, 0) == pytest.approx(60000 / (26 * 0.35) / 60)   # the 3000W is slower
    assert CT.Timer(None, CT.table(ROOT)).minutes('Bodor 2', 'MS HR', 5.0, 60000, 0) == pytest.approx(60000 / 26 / 60)   # no setting = 100 %


def test_every_material_but_stainless_reads_the_carbon_rows():
    assert [CT.material_class(m) for m in ('MS HR', 'GI', 'Aluzinc', 'Aluminium', float('nan'))] == [CT.CARBON] * 5      # the plan's material names
    assert CT.material_class('SS') == CT.STAINLESS
    tab = CT.table(ROOT)
    assert CT.figure(tab, 'BOD1', CT.STAINLESS, 5.0) == (75.0, 1.0, '')
    assert CT.figure(tab, 'BOD2', CT.STAINLESS, 5.0) == (26.0, 0.33, 'Carbon rows')         # the 3000W has no stainless row yet


def test_a_thickness_with_no_row_is_read_from_its_neighbours_and_said():
    tab = {'BOD2': {CT.CARBON: [(3.0, 35.0, 0.6), (5.0, 26.0, 0.33)]}, 'BOD1': {CT.CARBON: [(8.0, 25.0, None), (16.0, 18.0, 4.0)]}}
    speed, pierce, how = CT.figure(tab, 'BOD2', CT.CARBON, 4.0)
    assert 1 / speed == pytest.approx((1 / 35 + 1 / 26) / 2) and pierce == pytest.approx(0.465)     # a straight line on the time per metre
    assert how == 'between the 3 and 5 mm rows'
    assert CT.figure(tab, 'BOD2', CT.CARBON, 1.0) == (35.0, 0.6, 'the 3 mm row')
    assert CT.figure(tab, 'BOD1', CT.CARBON, 8.0) == (25.0, 4.0, 'pierce time the 16 mm row')      # the pierce not read at 8 mm, and said
    assert CT.figure(tab, 'BOD1', CT.CARBON, 20.0) == (18.0, 4.0, 'the 16 mm row')          # past every laser's rows: its nearest
    assert CT.figure(tab, 'BOD3', CT.CARBON, 4.0)[2] == "BOD1's rows, the 8 mm row, pierce time the 16 mm row"   # a laser with no rows reads another's
    assert CT.figure({}, 'BOD1', CT.CARBON, 4.0) == (None, 0.0, 'no laser parameters in the library')
    assert CT.Timer(MS, {}).minutes('Bodor 1', 'MS HR', 4.0, 1000, 5) == 0.0                # no table: no minutes, never a stop


def test_past_its_thickest_row_a_laser_is_never_faster_than_one_that_has_the_thickness():
    tab = {'BOD2': {CT.CARBON: [(3.0, 35.0, 0.6), (5.0, 26.0, 0.33)]}, 'BOD1': {CT.CARBON: [(8.0, 25.0, None), (16.0, 18.0, 4.0)]}}
    assert CT.figure(tab, 'BOD2', CT.CARBON, 16.0) == (18.0, 4.0, "BOD1's rows, past its own 5 mm row")     # not its 5 mm row's 26
    assert CT.figure(tab, 'BOD2', CT.CARBON, 6.0) == (26.0, 0.33, 'the 5 mm row')           # no laser's rows hold 6 mm
    fast = {'BOD2': tab['BOD2'], 'BOD1': {CT.CARBON: [(8.0, 40.0, 1.0), (16.0, 30.0, 4.0)]}}
    assert CT.figure(fast, 'BOD2', CT.CARBON, 16.0) == (26.0, 0.33, 'the 5 mm row')         # the other is faster: its own row stays
    real = CT.table(ROOT)
    assert [CT.figure(real, 'BOD2', CT.CARBON, t)[0] for t in (8.0, 10.0, 16.0, 20.0)] == [25.0, 25.0, 18.0, 17.0]


def test_a_piece_is_its_outline_else_its_rectangle():
    assert CT.piece(dict(L=200.0, W=100.0), None) == (600.0, 1)
    square = dict(bbox=[100.0, 100.0], outer=[[0, 0], [100, 0], [100, 100], [0, 100]], holes=[[[10, 10], [20, 10], [20, 20], [10, 20]]],
                  circles=[[50, 50, 5.0]])
    mm, n = CT.piece(dict(L=100.0, W=100.0), square)
    assert n == 3 and mm == pytest.approx(400 + 40 + 2 * 3.141592653589793 * 5)             # outer + hole + circle
    mm2, _ = CT.piece(dict(L=200.0, W=200.0), square)                                       # the drawing is twice the outline
    assert mm2 == pytest.approx(2 * (400 + 40 + 2 * 3.141592653589793 * 5))                 # its circles with it, as nesting draws them


def test_the_builds_record_names_each_setting_and_every_estimated_thickness():
    n = CT.Timer(MS, CT.table(ROOT)).notes([('Bodor 1', 'MS HR', 5.0), ('Bodor 2', 'MS HR', 4.0), ('Bodor 2', 'GI', 1.0), ('Bodor 2', 'SS', 5.0)])
    assert n['speed_pct'] == {'Bodor 1': 35.0, 'Bodor 2': 35.0}
    assert n['estimated'] == ['Bodor 2 Carbon 1 mm: the 3 mm row', 'Bodor 2 Carbon 4 mm: between the 3 and 5 mm rows', 'Bodor 2 Stainless 5 mm: Carbon rows']
