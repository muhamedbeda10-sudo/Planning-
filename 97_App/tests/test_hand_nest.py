"""A044, D255: a nest changed by hand (core/hand_nest.py), over a small free nesting that the engine really makes: the draft and its rev, undo, versions,
what is asked before a save, the files made again, and what a build of the plan is given."""
import json, os, shutil, subprocess, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import db, free_nest as F, hand_nest as H, runner

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); PLAN = os.path.join(APP, 'engine', 'plan_build', 'plan'); MODEL, JOB = '14002E13M13', 'F20261231-000000'


class Hand(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.made = tempfile.mkdtemp(prefix='hand_'); go = lambda *a: subprocess.run([sys.executable, os.path.join(PLAN, 'free_nest.py'), *a], cwd=cls.made, check=True, capture_output=True, timeout=900, env=dict(os.environ, PYTHONHASHSEED='0'))
        go('parts', os.path.join(cls.made, 'w'), MODEL)
        with open(os.path.join(cls.made, 'w', 'parts.json'), encoding='utf-8') as f: P = json.load(f)[MODEL]
        lines = [{k: v for k, v in dict(p, qty=p['per_unit'] * 2, units=2).items() if k not in ('per_unit', 'L', 'W')} for p in P if p['size'] == '1500x3000' and p['thk'] == 3.0]
        job = os.path.join(cls.made, JOB); os.makedirs(job)
        with open(os.path.join(job, 'job.json'), 'w', encoding='utf-8') as f: json.dump(dict(method='repeat_fill', lines=lines), f)
        go('nest', job)

    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.made, ignore_errors=True)

    def setUp(self):
        self.d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.d, True); free = os.path.join(self.d, 'free'); shutil.copytree(os.path.join(self.made, JOB), os.path.join(free, JOB)); self.job = os.path.join(free, JOB)
        for p in (mock.patch.object(F, 'ROOT', free), mock.patch.object(H, 'ROOT', os.path.join(self.d, 'hand')), mock.patch.dict(os.environ, ATC_DB_PATH=os.path.join(self.d, 'p.db'))): p.start(); self.addCleanup(p.stop)
        self.cfg = dict(python=sys.executable, engine_dir=os.path.join(APP, 'engine'), library_root=os.path.dirname(APP)); self.c = db.open_db(); self.addCleanup(self.c.close)
        self.tab = H.overview(self.cfg, JOB, self.c)['blocks'][0]['block']

    def do(self, **k): return H.do(self.cfg, dict(nest=JOB, block=self.tab, **k), self.c)
    def save(self, **k): return H.save(self.cfg, dict(nest=JOB, block=self.tab, **k), self.c)
    def open(self): return H.opened(self.cfg, JOB, self.tab, self.c)
    def dxf(self, base): d = os.path.join(base, 'nest_dxf'); return {n: open(os.path.join(d, n), 'rb').read() for n in sorted(os.listdir(d)) if n.endswith('.dxf')}

    def test_from_the_first_move_to_the_file(self):
        o = self.open(); self.assertEqual((o['version'], o['draft'], o['versions'], o['locked']), (0, None, [], None)); n = len(o['sheets'])
        r = self.do(rev=0, only=[1]); self.assertEqual((r['rev'], r['draft'], r['undo'], r['off']), (0, False, 0, [])); i = r['programs'][0]['pieces'][0]['id']           # looking keeps nothing
        # a move that cannot be is said, and nothing is kept of it
        r = self.do(rev=0, ops=[dict(op='move', id=i, to=[99999, 0])]); self.assertFalse(r['said'][0]['ok'])
        r = self.do(rev=r['rev'], ops=[dict(op='off', id=i)]); rev = r['rev']; self.assertTrue(r['said'][0]['ok']); self.assertTrue(r['off'])
        self.assertEqual(H.state(self.cfg, JOB, self.c)['drafts'][self.tab]['rev'], rev)
        with self.assertRaisesRegex(RuntimeError, 'meanwhile'): self.do(rev=rev - 1, go='undo')                       # another page is behind
        a = self.save(rev=rev); self.assertEqual((a['saved'], a['faults'][0]['code']), (False, 'count')); self.assertEqual(self.open()['version'], 0)        # a piece is missing: never saved
        r = self.do(rev=rev, go='undo'); self.assertEqual((r['off'], r['undo'], r['redo']), ([], r['undo'], 1)); r = self.do(rev=r['rev'], go='redo'); self.assertTrue(r['off']); r = self.do(rev=r['rev'], go='undo')
        # one more program is asked first, by its name
        r = self.do(rev=r['rev'], ops=[dict(op='new'), dict(op='off', id=i), dict(op='finish', new=1)])
        a = self.save(rev=r['rev']); b = a if a['saved'] else self.save(rev=r['rev'], yes=['programs', 'sheets', 'near'], note='mine')
        self.assertTrue(b['saved'], b); self.assertEqual(b['version'], 1)
        if not a['saved']: self.assertIn(a['asks'][0]['code'], ('programs', 'sheets', 'near'))
        self.assertIsNone(self.open()['draft']); self.assertEqual(F.out_of(self.job), os.path.join(self.job, 'hand', 'v0001')); self.assertGreaterEqual(len(self.open()['sheets']), n)
        L = next(x for x in F.result(self.cfg, JOB)['blocks'] if x['block'] == self.tab)['layouts']; S = self.open()['sheets']          # each drawing names its program of the saved nest
        self.assertEqual({l['program'] for l in L}, set(range(1, len(S) + 1))); self.assertTrue(all(l['pieces'] == len(S[l['program'] - 1]['pieces']) for l in L))
        with self.assertRaisesRegex(ValueError, 'Nothing was changed'): self.save(rev=0)
        # back to the nest as it was made: a new version, the very same files
        r = self.do(rev=0, go='version', to=0); b = self.save(rev=r['rev']); self.assertEqual((b['saved'], b['version']), (True, 2)); self.assertEqual(self.dxf(os.path.join(self.job, 'hand', 'v0002')), self.dxf(os.path.join(self.job, 'out')))
        self.assertEqual([v['original'] for v in self.open()['versions']], [True, False])

    def test_a_draft_of_another_is_not_gone_on_with_unseen(self):
        i = self.do(only=[1])['programs'][0]['pieces'][0]['id']; r = self.do(ops=[dict(op='lock', id=i)])
        with mock.patch.object(H, '_who', return_value='claude'):
            with self.assertRaisesRegex(RuntimeError, 'has not saved it'): self.do(ops=[dict(op='unlock', id=i)])
            self.assertTrue(self.do(rev=r['rev'], ops=[dict(op='unlock', id=i)])['said'][0]['ok'])

    def test_a_rule_alone_is_kept_too(self):
        r = self.do(ops=[dict(op='rules', sep=9)]); self.assertTrue(self.save(rev=r['rev'], yes=['near'])['saved']); o = self.open(); self.assertEqual((o['versions'][0]['original'], o['sheets'][0]['sep']), (False, 9))

    def test_what_is_cut_already_is_asked_and_the_papers_follow_the_hand(self):
        from core import today
        B = H.overview(self.cfg, JOB, self.c)['blocks'][0]; g = dict(id=JOB, kind='free', made='2026-12-31T00:00:00')
        programs = lambda: [p for d in today._days(self.cfg, g).values() for p in d]
        was = programs(); self.c.execute("INSERT INTO program_cuts (at, actor, plan, day, program, mark, file, machine, material, thk_mm, sheet, sheets, pieces_json) VALUES ('x', 'x', ?, '2026-12-31', ?, ?, '', 'Bodor', ?, ?, ?, 1, '[]')",
                                         (JOB, was[0]['name'], was[0]['mark'], B['material'], B['thk'], was[0]['sheet']))
        i = self.do(only=[1])['programs'][0]['pieces'][0]['id']; r = self.do(ops=[dict(op='new'), dict(op='off', id=i), dict(op='finish', new=1)])
        a = self.save(rev=r['rev'], yes=['programs', 'sheets', 'near']); self.assertEqual([x['code'] for x in a['asks']], ['cut']); self.assertIn('1 sheet', a['asks'][0]['text'])
        self.assertTrue(self.save(rev=r['rev'], yes=['programs', 'sheets', 'near', 'cut'])['saved'])
        now = programs(); self.assertNotEqual([p['mark'] for p in now], [p['mark'] for p in was]); self.assertTrue(all('/hand/v0001/' in p['dxf'].replace(chr(92), '/') for p in now)); self.assertEqual(sum(p['runs'] * p['pieces'] for p in now), sum(p['runs'] * p['pieces'] for p in was))

    def test_a_drawing_nobody_confirmed_gets_no_cutting_files(self):
        p = os.path.join(self.job, 'job.json'); J = json.load(open(p, encoding='utf-8')); json.dump(dict(J, draft={MODEL: {}}), open(p, 'w', encoding='utf-8')); self.assertTrue(self.open()['trial'])
        r = self.do(ops=[dict(op='rules', sep=9)])
        with self.assertRaisesRegex(ValueError, 'nobody confirmed'): self.save(rev=r['rev'], yes=['near'], keep=True)
        self.assertTrue(self.save(rev=r['rev'], yes=['near'])['saved']); R = F.result(self.cfg, JOB); self.assertEqual(R['all_dxf'], ''); self.assertFalse([l for b in R['blocks'] for l in b['layouts'] if l['dxf']])

    def test_the_round_holes_and_the_other_ways_stay(self):
        circles = lambda base: {n[:-4]: v.count(b'CIRCLE') for n, v in self.dxf(base).items()}; was = F.result(self.cfg, JOB); n = circles(os.path.join(self.job, 'out'))
        r = self.do(ops=[dict(op='rules', sep=9)]); self.assertTrue(self.save(rev=r['rev'], yes=['near'])['saved']); R = F.result(self.cfg, JOB)
        self.assertEqual(sum(circles(F.out_of(self.job)).values()), sum(n.values())); self.assertGreater(sum(n.values()), 0)
        b = next(b for b in R['blocks'] if b['block'] == self.tab); self.assertEqual((b['way'], b['choice']), ('hand', 'changed by hand'))
        for x in (x for b in R['blocks'] for w in b.get('others') or [] for x in w['layouts']): self.assertTrue(os.path.exists(os.path.join(self.cfg['library_root'], x['image'])), x['image'])

    def test_a_rev_is_never_used_twice(self):
        i = self.do(only=[1])['programs'][0]['pieces'][0]['id']; a = self.do(ops=[dict(op='lock', id=i)]); self.do(rev=a['rev'], go='drop'); b = self.do(ops=[dict(op='off', id=i)]); self.assertNotEqual(a['rev'], b['rev'])
        with self.assertRaisesRegex(RuntimeError, 'meanwhile'): self.save(rev=a['rev'])
        with self.assertRaisesRegex(RuntimeError, 'meanwhile'): self.do(rev=b['rev'], version=4, go='undo')

    def test_a_save_that_fails_leaves_all_as_it_was(self):
        r = self.do(ops=[dict(op='rules', least=1)]); real = db._atomic_write
        with mock.patch.object(db, '_atomic_write', side_effect=lambda p, *a: (_ for _ in ()).throw(OSError('full')) if p.endswith('now.json') else real(p, *a)):
            with self.assertRaisesRegex(OSError, 'full'): self.save(rev=r['rev'], yes=['near'])
        o = self.open(); self.assertEqual((o['version'], o['draft']['rev']), (0, r['rev'])); self.assertEqual(os.listdir(os.path.join(self.job, 'hand')), []); self.assertEqual(F.out_of(self.job), os.path.join(self.job, 'out'))
        self.assertTrue(self.save(rev=r['rev'], yes=['near'])['saved'])

    def test_a_nesting_with_a_draft_is_not_cleared_away(self):
        i = self.do(only=[1])['programs'][0]['pieces'][0]['id']; r = self.do(ops=[dict(op='lock', id=i)])
        with mock.patch.object(F, 'KEEP', 0): F._prune(); self.assertTrue(os.path.isdir(self.job)); self.do(rev=r['rev'], go='drop'); F._prune(); self.assertFalse(os.path.isdir(self.job))

    def test_what_a_build_is_given(self):
        put = lambda nest, plan, spot, entry, keep=0: (self.c.execute("INSERT INTO hand_nests (nest, block, version, plan, spot, sheets, entry, figures, keep, note, by, at) VALUES (?,?,(SELECT COALESCE(MAX(version),0)+1 FROM hand_nests WHERE nest=? AND block=?),?,?,'[]',?,NULL,?,'','x','t')",
                                                      (nest, spot, nest, spot, plan, spot, entry and json.dumps(entry), keep)), self.c.commit())
        self.assertIsNone(H.write_input(self.cfg, self.d, 'PLAN1', self.c))                                                    # nothing by hand: the build is as it was
        e = lambda w: dict(material='MS', thk=3, size='1500x3000', sheets=[w]); put('R1', 'PLAN1', 'A', e(1)); put('R1', 'PLAN1', 'A', e(2)); put('R1', 'PLAN1', 'B', e(3), 1); put('R9', 'PLAN2', 'A', e(4)); put('R1', 'PLAN1', 'C', e(5)); put('R1', 'PLAN1', 'C', None); put('F1', '', 'Z', e(6), 1)
        cfg = dict(self.cfg, library_root=self.d); os.makedirs(os.path.join(self.d, 'r1')); os.makedirs(os.path.join(F.ROOT, 'F1')); runs = mock.patch.object(runner, 'read_csv', return_value=([], [dict(run_id='R1', folder='r1'), dict(run_id='R9', folder='gone')])); runs.start(); self.addCleanup(runs.stop)
        with open(H.write_input(cfg, self.d, 'PLAN1', self.c), encoding='utf-8') as f: x = json.load(f)
        self.assertEqual([b['sheets'] for b in x['blocks']], [[2], [3]]); self.assertEqual([k['sheets'] for k in x['keep']], [[6], [3]])      # the last of each place, no other plan's, not the one given back
        with open(H.write_input(cfg, self.d, '', self.c), encoding='utf-8') as f: x = json.load(f)
        self.assertEqual((x['blocks'], len(x['keep'])), ([], 2)); shutil.rmtree(os.path.join(F.ROOT, 'F1')); shutil.rmtree(os.path.join(self.d, 'r1')); self.assertIsNone(H.write_input(cfg, self.d, '', self.c))        # a nesting that was deleted offers nothing

    def test_a_changed_plan_takes_over_what_a_hand_did_on_the_plan_before(self):
        lib = os.path.join(self.d, 'lib'); cfg = dict(self.cfg, library_root=lib); days = {'Sat 02-Jan': '2027-01-02', 'Sun 03-Jan': '2027-01-03', 'Mon 04-Jan': '2027-01-04'}
        def plan(rid, start, of=None):
            f = os.path.join(lib, rid); os.makedirs(f); use = {l: d for l, d in days.items() if d >= start}
            for n, x in (('app_run_params.json', dict(run_id=rid, start_date=start, **({'change_of': dict(plan=of, before=['A'] if of == 'B' else [])} if of else {}))), ('schedule_report.json', dict(per_day=[dict(day=l, date=d) for l, d in use.items()]))):
                with open(os.path.join(f, n), 'w', encoding='utf-8') as h: json.dump(x, h)
        plan('A', '2027-01-02'); plan('B', '2027-01-03', 'A'); plan('C', '2027-01-04', 'B')
        p = mock.patch.object(runner, '_folder_of_run', side_effect=lambda c, r: (f := os.path.join(lib, r)) and os.path.isdir(f) and f or None); p.start(); self.addCleanup(p.stop)
        def put(plan, day, thk, entry=True):
            spot = f'{day}|Bodor 1|MS|{thk}|1500x3000'; e = dict(day=day, machine='Bodor 1', material='MS', thk=thk, size='1500x3000', sheets=[plan])
            self.c.execute("INSERT INTO hand_nests (nest, block, version, plan, spot, sheets, entry, figures, keep, note, by, at) VALUES (?,?,(SELECT COALESCE(MAX(version),0)+1 FROM hand_nests WHERE nest=? AND block=?),?,?,'[]',?,NULL,0,'','x','t')", ('N' + plan, spot, 'N' + plan, spot, plan, spot, json.dumps(e) if entry else None)); self.c.commit()
        got = lambda plan: [(e['day'][:3], e['thk'], e['sheets'][0], e.get('of')) for e in H.lasts(self.c, plan, H.older(cfg, plan))]
        for d in days: put('A', d, 3)
        put('A', 'Mon 04-Jan', 4)
        self.assertEqual(got('A'), [('Mon', 3, 'A', None), ('Mon', 4, 'A', None), ('Sat', 3, 'A', None), ('Sun', 3, 'A', None)])
        self.assertEqual(got('B'), [('Mon', 3, 'A', 'A'), ('Mon', 4, 'A', 'A'), ('Sun', 3, 'A', 'A')])                     # the day that stays with A is A's
        put('B', 'Mon 04-Jan', 3); put('B', 'Mon 04-Jan', 4, entry=False)                                                   # changed again on B, and one given back to the planner
        self.assertEqual(got('B'), [('Mon', 3, 'B', None), ('Sun', 3, 'A', 'A')]); self.assertEqual(got('C'), [('Mon', 3, 'B', 'B')])
        with open(H.write_input(cfg, self.d, 'C', self.c), encoding='utf-8') as f: self.assertEqual(len(json.load(f)['blocks']), 1)      # nothing by hand on C itself
        seen = lambda plan: json.load(open(H.write_input(cfg, self.d, plan, self.c), encoding='utf-8'))['seen']; a = seen('B')
        N = mock.Mock(cfg=cfg, plan='B')
        with mock.patch.object(runner, 'nests_of', return_value=[(0, self.d, 0)]):
            self.assertEqual(H.waiting(N, self.c), {'wait': []}); put('A', 'Sat 02-Jan', 5); self.assertEqual(H.waiting(N, self.c), {'wait': []})          # a day that stays with A
            put('A', 'Sun 03-Jan', 3, entry=False); self.assertEqual(H.waiting(N, self.c), {'wait': ['Sun 03-Jan|Bodor 1|MS|3|1500x3000']}); self.assertGreater(seen('B'), a)       # A was changed after B was nested
        put('A', 'Mon 04-Jan', 6); shutil.rmtree(os.path.join(lib, 'B')); self.assertEqual(got('C'), [('Mon', 3, 'B', 'B'), ('Mon', 6, 'A', 'A')])       # the plan before was deleted: what a hand did on it and before it stays

    def test_what_is_not_there_is_said(self):
        for f in (lambda: H.opened(self.cfg, JOB, 'nix', self.c), lambda: H.opened(self.cfg, 'F../x', self.tab, self.c), lambda: self.do(go='jump'), lambda: self.do(go='undo'), lambda: self.do(go='version', to=7), lambda: self.save(rev=0), lambda: self.do(ops='abc'), lambda: self.do(only=5), lambda: self.do(picture=[1]), lambda: self.do(go='drop', ops=[dict(op='new')])):
            with self.assertRaises((ValueError, RuntimeError, FileNotFoundError)): f()


if __name__ == '__main__': unittest.main()
