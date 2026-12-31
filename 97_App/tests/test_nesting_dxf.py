# Nesting view (core/nesting.read_nesting) shows the cut-ready DXF of every layout (nest_dxf/index.csv of the build),
# the day's ZIP and the plan's ALL_DXF.zip, and a DXF export failure as a warning (Beda 08-12).
import csv, os, tempfile, time, unittest
from unittest import mock
import openpyxl
from core import nesting as NZ

TAB = 'Thu N01 B1 MS3 1220x2440'


def _csv(path, rows):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, list(rows[0])); w.writeheader(); w.writerows(rows)


def plan(root, dxf=True, error=False, old=False):
    d = os.path.join(root, '90_Plans', 'TX_APP_test'); os.makedirs(os.path.join(d, 'nest_dxf'))
    wb = openpyxl.Workbook(); wb.active.title = '10-Dec Thu'
    for n in ('Nesting', 'Remnants', TAB): wb.create_sheet(n)
    wb.save(os.path.join(d, 'Cutting_Plan_TX_test.xlsx'))
    _csv(os.path.join(d, 'nest_blocks.csv'), [dict(day='10-Dec Thu', block=TAB, machine='Bodor 1', material='MS', thk_mm=3, sheet='1220x2440',
                                                    plan_net_sheets=1.5, plan_issue=2, expected_sheets=2, drawing_sheets=2, layouts=2,
                                                    util_used_pct=80, drawing_util_pct=60, pieces=5, review='')])
    _csv(os.path.join(d, 'nest_placements.csv'), [dict(block=TAB, layout=1, repeat=1), dict(block=TAB, layout=2, repeat=1)])
    if dxf:
        rows = [dict(file='a_L01_x1.dxf', day='Thu 10-Dec-2026', nest_day='10-Dec Thu', block=TAB, layout=1, check_pieces=0, missing='', thk_mm=16, day_zip='Thu_10-Dec-2026_DXF.zip'),
                dict(file='a_L02_x1_NOT-READY.dxf', day='Thu 10-Dec-2026', nest_day='10-Dec Thu', block=TAB, layout=2, check_pieces=1, missing='[{"no": 3}]', thk_mm=16, day_zip='Thu_10-Dec-2026_DXF.zip')]
        if old: rows = [{k: v for k, v in r.items() if k != 'missing'} for r in rows]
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
            self.assertEqual([(os.path.basename(x['dxf']), x['dxf_check']) for x in L], [('a_L01_x1.dxf', 0), ('a_L02_x1_NOT-READY.dxf', 1)])
            self.assertEqual((L[0]['dxf_missing'], L[1]['dxf_missing'], r['dxf_old']), ([], [dict(no=3)], False))
            self.assertEqual(os.path.basename(r['days'][0]['dxf_zip']), 'Thu_10-Dec-2026_DXF.zip')     # index label as run_thu.py writes it
            self.assertEqual(os.path.basename(r['files']['ALL_DXF.zip']), 'ALL_DXF.zip')
            self.assertFalse(r['warnings'])

    def test_files_from_before_31_12_are_not_offered(self):
        """the sheet's frame is in them and the machine would cut it: no file, no ZIP, and Make DXF files is shown again"""
        with tempfile.TemporaryDirectory() as root:
            r = NZ.read_nesting(dict(library_root=root), plan(root, old=True))
            self.assertEqual([(x['dxf'], x['dxf_check']) for x in r['days'][0]['blocks'][0]['layout_list']], [(None, 0)] * 2)
            self.assertTrue(r['dxf_old']); self.assertIsNone(r['days'][0]['dxf_zip']); self.assertNotIn('ALL_DXF.zip', r['files'])

    def test_plan_without_dxf_still_reads(self):           # plans built before the export: no DXF, no warning
        with tempfile.TemporaryDirectory() as root:
            r = NZ.read_nesting(dict(library_root=root), plan(root, dxf=False))
            self.assertEqual([x['dxf'] for x in r['days'][0]['blocks'][0]['layout_list']], [None, None])
            self.assertIsNone(r['days'][0]['dxf_zip']); self.assertNotIn('ALL_DXF.zip', r['files']); self.assertFalse(r['warnings'])

    def test_export_failure_is_a_warning(self):
        with tempfile.TemporaryDirectory() as root:
            r = NZ.read_nesting(dict(library_root=root), plan(root, dxf=False, error=True))
            self.assertTrue(r['available']); self.assertIn('DXF export failed', r['warnings'][0])


class MakeDxf(unittest.TestCase):
    """#376: Make DXF files runs the engine's nest_dxf.py on the plan's nesting folder in the background, at a lower CPU
    priority; the view says it runs, then shows the files, or the reason in nest_dxf/ERROR.txt."""
    def run_job(self, root, rel, write=None, boom=None):
        cfg = dict(library_root=root, engine_dir='/eng', python='py')
        got = {}

        def fake(cmd, **kw):
            got.update(cmd=cmd, env=kw['env'], timeout=kw['timeout'])
            self.assertTrue(NZ.read_nesting(cfg, rel)['dxf_running']); self.assertTrue(NZ.dxf_running())
            with self.assertRaises(ValueError): NZ.make_dxf(cfg, rel)        # one at a time per plan
            if boom: raise boom
            if write: write(os.path.join(cmd[-1], 'nest_dxf'))
            return mock.Mock(returncode=0)
        with mock.patch.object(NZ.subprocess, 'run', side_effect=fake):
            self.assertEqual(NZ.make_dxf(cfg, rel), dict(started=True))
            for _ in range(100):
                if not NZ.dxf_running(): break
                time.sleep(0.02)
        return cfg, got

    def test_makes_the_files_of_an_old_plan(self):
        def write(d):           # what nest_dxf.py writes (the ZIP last)
            _csv(os.path.join(d, 'index.csv'), [dict(file='a_L01_x1.dxf', day='Thu 10-Dec-2026', nest_day='10-Dec Thu', block=TAB, layout=1,
                                                       check_pieces=0, missing='', day_zip='')])
            for f in ('a_L01_x1.dxf', 'ALL_DXF.zip'): open(os.path.join(d, f), 'w').close()
        with tempfile.TemporaryDirectory() as root:
            rel = plan(root, dxf=False)
            cfg, got = self.run_job(root, rel, write)
            self.assertEqual(got['cmd'][-2:], [os.path.join('/eng', 'plan_build', 'plan', 'nest_dxf.py'), os.path.join(root, '90_Plans', 'TX_APP_test')])
            if os.name != 'nt': self.assertEqual(got['cmd'][1:3], ['-n', '10'])        # lower priority (nice)
            self.assertEqual((got['env']['CL_ROOT'], got['timeout']), (root, NZ.DXF_TIMEOUT_S))
            r = NZ.read_nesting(cfg, rel)
            self.assertNotIn('dxf_running', r); self.assertIs(NZ.read_nesting(cfg, rel), r)      # the cache again
            self.assertEqual(os.path.basename(r['days'][0]['blocks'][0]['layout_list'][0]['dxf']), 'a_L01_x1.dxf')
            self.assertIn('ALL_DXF.zip', r['files'])

    def test_a_job_that_cannot_run_leaves_the_reason(self):
        with tempfile.TemporaryDirectory() as root:
            rel = plan(root, dxf=False)
            cfg, _ = self.run_job(root, rel, boom=NZ.subprocess.TimeoutExpired('py', 1))
            self.assertEqual(NZ.read_nesting(cfg, rel)['warnings'], [f'DXF export failed: stopped after {NZ.DXF_TIMEOUT_S // 60} minutes'])

    def test_a_plan_without_nesting_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            d = os.path.join(root, '90_Plans', 'TX_APP_x'); os.makedirs(d)
            openpyxl.Workbook().save(os.path.join(d, 'Cutting_Plan_TX_x.xlsx'))
            with self.assertRaises(ValueError): NZ.make_dxf(dict(library_root=root), os.path.join('90_Plans', 'TX_APP_x', 'Cutting_Plan_TX_x.xlsx'))


if __name__ == '__main__':
    unittest.main()
