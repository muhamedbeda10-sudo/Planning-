"""A trial of a project that nobody confirmed (docs/tasks/README.md, R23, T018)."""
import os, sys, tempfile, time
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_projects import *  # noqa: E402,F403
from test_projects import Case, M  # noqa: E402
from core import free_nest  # noqa: E402

del Store, Proposed  # noqa: F821        # their tests run in their own file


class Draft(Case):
    def setUp(self):
        real = app.CFG['library_root']; super().setUp(); q = mock.patch.dict(app.CFG, library_root=real); q.start(); self.addCleanup(q.stop)          # the engine reads the repo's own library
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(d.cleanup)
        for k, v in dict(ROOT=d.name, PARTS_DIR=os.path.join(d.name, '_parts')).items(): p = mock.patch.object(free_nest, k, v); p.start(); self.addCleanup(p.stop)

    def free(self, what, body=None):
        s, a = self.call('free_nest/' + what, body); return s, json.loads(a)

    def test_trial_of_an_unconfirmed_project_gives_no_files(self):
        """laid as it stands: what has no count is taken for 1 and said, what has no thickness is left and said; marked in the list and in the result"""
        self.new(*plate(0, 0, 777), text('5mm', 50, 160), *plate(5000, 0, 333)); x = self.one(); self.assertTrue(x['questions']); self.assertEqual(self.free('parts?model=' + M)[0] == 200 and any(p['L'] == 777 for p in self.free('parts?model=' + M)[1]['parts']), False)
        s, got = self.free(f'parts?model={M}&draft=1'); self.assertEqual(s, 200, got); d = got['draft']; p = next(p for p in got['parts'] if p['L'] == 777); self.assertEqual((p['per_unit'], p['thk'], d['version'], d['questions']), (1, 5, 1, len(x['questions'])))
        self.assertTrue(any(g in p['part'] for g in d['guessed']), (d, p)); self.assertEqual([round(q['length']) for q in d['left']], [333], d)
        line = {k: p[k] for k in ('model', 'assy', 'part', 'thk', 'mat', 'size')} | dict(qty=2, units=2); s, r = self.free('start', dict(lines=[line], draft=[M])); self.assertEqual(s, 200, r); end = time.monotonic() + 90
        while free_nest.running(): self.assertLess(time.monotonic(), end); time.sleep(.2)
        j = self.free('jobs')[1]['jobs'][0]; self.assertEqual((j['state'], j['draft'][M]['version'], j['versions'].get(M)), ('done', 1, 1), j); s, out = self.free('result?id=' + r['id'])
        self.assertEqual((out['missing'], out['totals']['placed'], out['all_dxf'], out['dxf_error'], [l['dxf'] for b in out['blocks'] for l in b['layouts']]), ([], 2, '', '', [None])); self.assertEqual(list(out['draft']), [M])
        self.assertEqual([f for _, _, fs in os.walk(os.path.join(free_nest.ROOT, r['id'])) for f in fs if f.endswith(('.dxf', '.zip'))], []); self.assertEqual(self.free('lines?id=' + r['id'])[1]['draft'], [M]); self.assertIsNone(self.one()['use'])
        self.assertNotEqual(free_nest._same([line]), free_nest._same([line], j['draft']))

    def test_refused_plainly(self):
        with mock.patch.dict(app.CFG, library_root=os.path.join(self.d, 'lib')): self.new(); self.confirm(self.settle(self.one()))
        s, r = self.free(f'parts?model={M}&draft=1'); self.assertEqual(s, 400); self.assertIn('is confirmed', r['error']); self.assertNotEqual(self.free('parts?model=99999E99M99&draft=1')[0], 200)
        s, r = self.free('start', dict(lines=[dict(model='A', assy='TN', part='x', thk=3, mat='MS HR', size='1220x2440', qty=1)], draft=[M])); self.assertEqual(s, 400); self.assertIn('models of these lines', r['error'])
