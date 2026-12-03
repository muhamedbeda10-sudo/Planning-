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
        runner._write_backlog(b, snapshot_from=a)
        self.assertEqual(open(os.path.join(b, 'backlog_in.csv')).read(), 'model,so\nM,S\n')

    def test_release_patches_match_once(self):
        """every text nonest.py replaces in release_check2.py is there exactly once (run_sub stops the build otherwise)"""
        import ast, re
        eng = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'engine')
        src = open(os.path.join(eng, 'plan_build', 'plan', 'release_check2.py'), encoding='utf-8').read()
        nn = open(os.path.join(eng, 'runner', 'nonest.py'), encoding='utf-8').read()
        block = nn[nn.index("run_sub(script, [\n        ('EXPECTED_UNITS"):nn.index('] + NA)')]
        pairs = []
        for m in re.findall(r"^\s*(\(.*\)),", block, re.M):
            t = ast.parse(m, mode='eval').body
            pairs.append((ast.literal_eval(t.elts[0]), None if isinstance(t.elts[1], ast.JoinedStr) else ast.literal_eval(t.elts[1])))
        self.assertGreaterEqual(len(pairs), 4)
        for a, _ in pairs:
            self.assertEqual(src.count(a), 1, a)
        self.assertIn('Bodor hours = information', dict(pairs)['30 sets/day; Bodor <= 22 h/machine;'])


if __name__ == '__main__':
    unittest.main()
