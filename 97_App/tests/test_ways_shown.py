"""ways shown: how a block of a plan's nesting was laid comes through core/nesting.read_nesting as nest_blocks.csv says it, and
nothing of it for a plan built before those columns.  Run:  python 97_App/tests/test_ways_shown.py"""
import csv, os, sys, tempfile
import openpyxl
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
from core.nesting import read_nesting

BLOCK = 'Mon N1 4mm'
BEFORE = dict(day='01-Dec Tue', block=BLOCK, machine='Laser', material='MS', thk_mm=4, sheet='1000x2000', layouts=1, drawing_sheets=15,
              nest_layout='kit 2', programs=3, nest_choice='kit 2: 15 sheets, 3 programs, the fewest sheets and then the fewest programs')
WAYS = 'hybrid 15/9; repeated +0.00 15/6; kit 2 15/3'


def shown(row):
    with tempfile.TemporaryDirectory() as root:
        folder = os.path.join(root, '90_Plans', 'P'); os.makedirs(folder)
        wb = openpyxl.Workbook(); wb.active.title = '01-Dec Tue'
        for name in ('Nesting', 'Remnants', BLOCK): wb.create_sheet(name)
        wb.save(os.path.join(folder, 'Cutting_Plan_X.xlsx'))
        with open(os.path.join(folder, 'nest_blocks.csv'), 'w', newline='') as f:
            w = csv.DictWriter(f, list(row)); w.writeheader(); w.writerow(row)
        r = read_nesting(dict(library_root=root), '90_Plans/P')
        assert r['available'], r.get('reason')
        return r['days'][0]['blocks'][0]


def test_ways_shown():
    b = shown(BEFORE | dict(ways=WAYS, programs_cut=4))
    assert (b['way'], b['way_programs'], b['ways'], b['choice'], b['programs_cut']) == ('kit 2', 3, WAYS, BEFORE['nest_choice'], 4)
    old = shown(BEFORE)
    assert not {'way', 'way_programs', 'ways', 'choice', 'programs_cut'} & set(old)
    assert old['drawn_sheets'] == 15


if __name__ == '__main__':
    test_ways_shown()
