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
        self.new(*plate(0, 0, 777), text('5mm', 50, 160), *plate(5000, 0, 333), *ring((0, -900), (400, -900), (400, -700), (0, -700), (0, -899))[:-1]); x = self.one(); self.assertTrue(x['questions'])
        s, got = self.free('parts?model=' + M); self.assertFalse(s == 200 and any(p['L'] == 777 for p in got['parts']))
        s, got = self.free(f'parts?model={M}&draft=1'); self.assertEqual(s, 200, got); d = got['draft']; p = next(p for p in got['parts'] if p['L'] == 777); self.assertEqual((p['per_unit'], p['thk'], d['version'], d['questions']), (1, 5, 1, len(x['questions'])))
        self.assertEqual((d['guessed'], d['no_assembly']), ([p['part']], [p['part']])); self.assertEqual(sorted((q['kind'], round(q['length'])) for q in d['left']), [('gap', 400), ('no_heading', 333)], d)
        key = self.part(x, 777)['key']; self.say(x, (dict(key='part:' + key, seen=0), dict(pieces=3))); again = lambda: self.free(f'parts?model={M}&draft=1')[1]; g = again(); q = next(q for q in g['parts'] if q['L'] == 777); self.assertEqual((q['per_unit'], g['draft']['guessed'], g['draft']['no_assembly']), (3, [], [q['part']]))          # a typed count stands
        line = {k: p[k] for k in ('model', 'assy', 'part', 'thk', 'mat', 'size')} | dict(qty=2, units=2); s, r = self.free('start', dict(lines=[line], draft={M: d['sign']})); self.assertEqual(s, 409, r); self.assertIn('changed since', r['error'])
        s, r = self.free('start', dict(lines=[line], draft={M: g['draft']['sign']})); self.assertEqual(s, 200, r); end = time.monotonic() + 90
        while free_nest.running(): self.assertLess(time.monotonic(), end); time.sleep(.2)
        j = self.free('jobs')[1]['jobs'][0]; self.assertEqual((j['state'], j['draft'][M]['version'], j['versions'].get(M)), ('done', 1, 1), j); s, out = self.free('result?id=' + r['id'])
        self.assertEqual((out['missing'], out['totals']['placed'], out['all_dxf'], out['dxf_error'], [l['dxf'] for b in out['blocks'] for l in b['layouts']]), ([], 2, '', '', [None])); self.assertEqual(list(out['draft']), [M])
        self.assertEqual([f for _, _, fs in os.walk(os.path.join(free_nest.ROOT, r['id'])) for f in fs if f.endswith(('.dxf', '.zip'))], []); self.assertIsNone(self.one()['use']); self.assertNotEqual(free_nest._same([line]), free_nest._same([line], j['draft']))
        old = self.free('lines?id=' + r['id'])[1]; self.assertEqual(old['draft'], {M: g['draft']['sign']}); self.say(x, (dict(key='part:' + key, seen=1), dict(pieces=4, group='TC', assembly='')))
        self.assertEqual(self.free('start', old)[0], 409)                                             # laid again after an answer: its pieces were counted from the old list

    def test_a_part_that_others_saw(self):
        """its count open, it is on the saw already as it will be once answered"""
        with mock.patch.dict(app.CFG, library_root=os.path.join(self.d, 'lib')):
            self.data([*DATA, row('s1', 'M7', 5, 640, 100, 2, machine='Saw / manual'), row('s2', 'M8', 5, 640, 100, 3, machine='Saw / manual')]); self.new(*plate(0, 0, 640), *plate(0, -150, 210), text('5mm', 50, 160))
            q = self.part(self.one(), 640); self.assertEqual((q['pieces'], q['machine'], q['open']), (None, 'saw', 'pieces')); self.assertNotIn(640, [round(p['length']) for p in projects.draft(app.CFG, M)['parts'] if p['machine'] == 'laser'])

    def test_a_count_given_twice_is_not_taken_twice(self):
        """two outlines were both answered with the same rows together: the later one is open again, so it is taken for 1 and said"""
        with mock.patch.dict(app.CFG, library_root=os.path.join(self.d, 'lib')):
            self.data([row('l', M, 5, 640, 100, 2, 'Left'), row('r', M, 5, 640, 100, 3, 'Right')]); self.new(*plate(0, 0, 640), *plate(0, -150, 640), text('5mm', 50, 160)); x = self.one(); both = [p['key'] for p in x['parts']]; self.assertEqual(len(both), 2)
            for k in both: self.say(x, (dict(key='part:' + k, seen=0), dict(row='l', also=['r'], pieces=5)))
            d = projects.draft(app.CFG, M); self.assertEqual((sorted(p['pieces'] for p in d['parts']), len(d['guessed'])), ([1, 5], 1), [p['pieces'] for p in d['parts']])

    def test_refused_plainly(self):
        with mock.patch.dict(app.CFG, library_root=os.path.join(self.d, 'lib')): self.new(); self.confirm(self.settle(self.one()))
        s, r = self.free(f'parts?model={M}&draft=1'); self.assertEqual(s, 400); self.assertIn('is confirmed', r['error']); self.assertNotEqual(self.free('parts?model=99999E99M99&draft=1')[0], 200)
        s, r = self.free('start', dict(lines=[dict(model='A', assy='TN', part='x', thk=3, mat='MS HR', size='1220x2440', qty=1)], draft={M: ''})); self.assertEqual(s, 400); self.assertIn('model of these lines', r['error'])
        for bad in ([['a']], [{}], 'x', [M]): self.assertEqual(self.free('start', dict(lines=[dict(model='A', assy='TN', part='x', thk=3, mat='MS HR', size='1220x2440', qty=1)], draft=bad))[0], 400)
