"""core/runner.py audit fixes 03-12: build status from the release verdict, one-day export keyed by plan, whole lead days,
the next build waits for the actual cuts, and a nesting build reuses its preview's backlog."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import runner


def _w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


class RunnerAudit(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.xl = os.path.join(self.d, 'p.xlsx'); self.ck = os.path.join(self.d, 'ck.txt'); self.log = os.path.join(self.d, 'log.txt')
        _w(self.xl, 'x'); _w(self.log, 'step 1\nrecalc failed for filter 12\n')

    def test_status_from_release(self):
        self.assertEqual(runner.finish_status(0, self.xl, self.ck, self.log)[0], 'release_failed')      # no verdict (W49 audit case)
        self.assertIn('no verdict', runner.finish_status(0, self.xl, self.ck, self.log)[1])
        _w(self.ck, '1. PASS a\nRELEASE BLOCKED (11/12)\n')
        self.assertEqual(runner.finish_status(0, self.xl, self.ck, self.log)[:3:2], ('release_failed', 'RELEASE BLOCKED (11/12)'))
        _w(self.ck, '1. PASS a\nRELEASE OK (12/12)\n')
        self.assertEqual(runner.finish_status(0, self.xl, self.ck, self.log), ('done', '', 'RELEASE OK (12/12)'))
        self.assertEqual(runner.finish_status(1, self.xl, self.ck, self.log)[0], 'failed')
        os.remove(self.xl)
        self.assertEqual(runner.finish_status(0, self.xl, self.ck, self.log)[0], 'failed')

    def test_release_must_be_unambiguous(self):
        for verdict in ['RELEASE NOT OK', 'RELEASE OK (2/3)', 'RELEASE OK\nRELEASE BLOCKED',
                        '1. FAIL missing cut\nRELEASE OK']:
            _w(self.ck, verdict)
            self.assertEqual(runner.finish_status(0, self.xl, self.ck, self.log)[0], 'release_failed')

    def test_nested_must_match_preview(self):
        _w(self.ck, 'RELEASE OK (12/12)\n'); a, b = os.path.join(self.d, 'a.json'), os.path.join(self.d, 'b.json')
        _w(a, '{"d1": 1}'); _w(b, '{"d1": 1}')
        self.assertEqual(runner.finish_status(0, self.xl, self.ck, self.log, a, b)[0], 'done')
        _w(b, '{"d1": 2}')
        self.assertEqual(runner.finish_status(0, self.xl, self.ck, self.log, a, b)[0], 'release_failed')

    def test_lead_days_whole(self):
        self.assertEqual(runner.lead_value(4), 4); self.assertEqual(runner.lead_value('4'), 4); self.assertEqual(runner.lead_value(4.0), 4)
        for bad in (3.9, -1, 31, 'x', None):
            with self.assertRaises(ValueError):
                runner.lead_value(bad)

    def test_day_export_key_per_plan(self):
        import inspect
        src = inspect.getsource(runner.day_excel)
        self.assertIn('relpath(folder', src); self.assertIn('_sha(src)', src)   # folder + content in the export name

    def test_snapshot_copies_backlog(self):
        a, b = tempfile.mkdtemp(), tempfile.mkdtemp()
        _w(os.path.join(a, 'backlog_in.csv'), 'model,so\nM,S\n'); _w(os.path.join(a, 'backlog_pieces_in.csv'), 'model\nM\n')
        runner._write_backlog({}, b, snapshot_from=a)
        self.assertEqual(open(os.path.join(b, 'backlog_in.csv')).read(), 'model,so\nM,S\n')

    def test_no_script_patched_at_run_time(self):
        """#644: a build runs the scripts as they are (no text replacement, no monkey-patch): no nonest.py, run_thu.py calls
        build_xlsx3.py / release_check2.py itself, and the W48 constants it once replaced are gone from them"""
        eng = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'engine')
        self.assertFalse(os.path.exists(os.path.join(eng, 'runner', 'nonest.py')))
        rt = open(os.path.join(eng, 'runner', 'run_thu.py'), encoding='utf-8').read()
        self.assertNotIn('nonest', rt); self.assertIn("run(['build_xlsx3.py'], stage=", rt); self.assertIn("run(['release_check2.py', XL]", rt)
        plan = os.path.join(eng, 'plan_build', 'plan')
        rc = open(os.path.join(plan, 'release_check2.py'), encoding='utf-8').read()
        bx = open(os.path.join(plan, 'build_xlsx3.py'), encoding='utf-8').read()
        for t in ('EXPECTED_UNITS = 396', 'BODOR_H', 'SETS_PER_DAY', 'from tracker', '_LEGACY'): self.assertNotIn(t, rc, t)
        for t in ('WEEK 48', '01-Dec-2026', 'from tracker'): self.assertNotIn(t, bx, t)
        self.assertFalse(os.path.exists(os.path.join(plan, 'tracker.py')))

if __name__ == '__main__':
    unittest.main()
