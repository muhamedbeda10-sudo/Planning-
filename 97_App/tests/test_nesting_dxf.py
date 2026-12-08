# Nesting view (core/nesting.read_nesting) shows the cut-ready DXF of every layout (nest_dxf/index.csv of the build),
# the day's ZIP and the plan's ALL_DXF.zip, and a DXF export failure as a warning (Beda 08-12).
import csv, os, tempfile, unittest
import openpyxl
from core import nesting as NZ

TAB = 'Thu N01 B1 MS3 1220x2440'


def _csv(path, rows):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, list(rows[0])); w.writeheader(); w.writerows(rows)


def plan(root, dxf=True, error=False):
    d = os.path.join(root, '90_Plans', 'TX_APP_test'); os.makedirs(os.path.join(d, 'nest_dxf'))
    wb = openpyxl.Workbook(); wb.active.title = '10-Dec Thu'
    for n in ('Nesting', 'Remnants', TAB): wb.create_sheet(n)
    wb.save(os.path.join(d, 'Cutting_Plan_TX_test.xlsx'))
    _csv(os.path.join(d, 'nest_blocks.csv'), [dict(day='10-Dec Thu', block=TAB, machine='Bodor 1', material='MS', thk_mm=3, sheet='1220x2440',
                                                    plan_net_sheets=1.5, plan_issue=2, expected_sheets=2, drawing_sheets=2, layouts=2,
                                                    util_used_pct=80, drawing_util_pct=60, pieces=5, review='')])
    _csv(os.path.join(d, 'nest_placements.csv'), [dict(block=TAB, layout=1, repeat=1), dict(block=TAB, layout=2, repeat=1)])
    if dxf:
        rows = [dict(file='a_L01_x1.dxf', day='Thu 10-Dec-2026', nest_day='10-Dec Thu', block=TAB, layout=1, check_pieces=0, check='', day_zip='Thu_10-Dec-2026_DXF.zip'),
                dict(file='a_L02_x1_CHECK.dxf', day='Thu 10-Dec-2026', nest_day='10-Dec Thu', block=TAB, layout=2, check_pieces=1, check='#3: no drawing outline', day_zip='Thu_10-Dec-2026_DXF.zip')]
        _csv(os.path.join(d, 'nest_dxf', 'index.csv'), rows)
        for f in [r['file'] for r in rows] + ['Thu_10-Dec-2026_DXF.zip', 'ALL_DXF.zip']: open(os.path.join(d, 'nest_dxf', f), 'w').close()
    if error: open(os.path.join(d, 'nest_dxf', 'ERROR.txt'), 'w').write('DXF export failed: ValueError: x\n')
    return os.path.relpath(os.path.join(d, 'Cutting_Plan_TX_test.xlsx'), root)


class NestingDxf(unittest.TestCase):
    def test_layout_files_day_zip_and_all(self):
        with tempfile.TemporaryDirectory() as root:
            r = NZ.read_nesting(dict(library_root=root), plan(root))
            self.assertTrue(r['available'], r.get('reason'))
            L = r['days'][0]['blocks'][0]['layout_list']
            self.assertEqual([(os.path.basename(x['dxf']), x['dxf_check']) for x in L], [('a_L01_x1.dxf', 0), ('a_L02_x1_CHECK.dxf', 1)])
            self.assertEqual(L[1]['dxf_check_text'], '#3: no drawing outline')
            self.assertEqual(os.path.basename(r['days'][0]['dxf_zip']), 'Thu_10-Dec-2026_DXF.zip')     # index label as run_thu.py writes it
            self.assertEqual(os.path.basename(r['files']['ALL_DXF.zip']), 'ALL_DXF.zip')
            self.assertFalse(r['warnings'])

    def test_plan_without_dxf_still_reads(self):           # plans built before the export: no DXF, no warning
        with tempfile.TemporaryDirectory() as root:
            r = NZ.read_nesting(dict(library_root=root), plan(root, dxf=False))
            self.assertEqual([x['dxf'] for x in r['days'][0]['blocks'][0]['layout_list']], [None, None])
            self.assertIsNone(r['days'][0]['dxf_zip']); self.assertNotIn('ALL_DXF.zip', r['files']); self.assertFalse(r['warnings'])

    def test_export_failure_is_a_warning(self):
        with tempfile.TemporaryDirectory() as root:
            r = NZ.read_nesting(dict(library_root=root), plan(root, dxf=False, error=True))
            self.assertTrue(r['available']); self.assertIn('DXF export failed', r['warnings'][0])


if __name__ == '__main__':
    unittest.main()
