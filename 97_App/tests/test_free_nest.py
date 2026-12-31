"""#378 Free nesting in the app (core/free_nest.py): the lines are checked and merged, one job runs at a time (and not while a
plan is built), at a lower CPU priority with the shared nest cache, and the job list says running / done / failed."""
import json, os, subprocess, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import db, free_nest as F, runner, trash

LINE = dict(model='M1', assy='CB', part='Front cover', thk=3, mat='MS HR', size='1500x3000', qty=2, units=1)


class Lines(unittest.TestCase):
    def test_same_part_twice_is_one_line(self):
        out = F.lines_value([LINE, dict(LINE, qty=3), dict(LINE, part='Back cover')])
        self.assertEqual([(x['part'], x['qty'], x['units']) for x in out], [('Front cover', 5, 2), ('Back cover', 2, 1)])
        self.assertEqual(F.lines_value([LINE, dict(LINE, units=0)])[0]['units'], 0)

    def test_refused_plainly(self):
        for bad, msg in ((dict(LINE, qty=0), 'pieces'), (dict(LINE, qty=2.5), 'whole'), (dict(LINE, size='A4'), 'sheet size'),
                         (dict(LINE, assy='XX'), 'assembly'), (dict(LINE, model=''), 'model'), (dict(LINE, thk='x'), 'number')):
            with self.assertRaisesRegex(ValueError, msg): F.lines_value([bad])
        with self.assertRaisesRegex(ValueError, 'at least one'): F.lines_value([])
        with self.assertRaisesRegex(ValueError, 'At most'): F.lines_value([dict(LINE, part=str(i)) for i in range(F.MAX_LINES + 1)])


    def test_the_sheet_a_person_chose(self):
        self.assertEqual([F.lines_value([dict(LINE, sheet=v)])[0].get('sheet') for v in ('1220x2440', '2440 × 1220', '', None)], ['1220x2440', '1220x2440', None, None])
        for v in ('A4', '100x2000', '1220x9000'):
            with self.assertRaisesRegex(ValueError, 'sheet'): F.lines_value([dict(LINE, sheet=v)])
        self.assertEqual(F._same([LINE]), F._same([dict(LINE, sheet='1220x2440')]))          # trials of one list on two sheets stand together
        self.assertEqual((F._settings([LINE]), F._settings([dict(LINE, sheet='1220x2440'), dict(LINE, part='Lug', sheet='1220x2440')])), ('', '3 mm MS HR on 1220x2440'))

    def test_the_same_parts_are_one_trial_in_any_order(self):
        a, b = dict(LINE), dict(LINE, part='Lug', units=0, qty=9)
        self.assertEqual(F._same([a, b]), F._same([dict(b), dict(a, units=0)])); self.assertNotEqual(F._same([a]), F._same([dict(a, qty=3)]))
        self.assertEqual(F._said([a, b, dict(LINE, model='M0', units=2, qty=4)]), 'M0 · 2 units; M1 · 1 unit, 1 loose line')


class Jobs(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.p = [mock.patch.dict(os.environ, ATC_DB_PATH=os.path.join(self.d, 'atc.db')), mock.patch.object(F, 'ROOT', self.d), mock.patch.dict(F._JOB, id=None, proc=None, started=None),
                  mock.patch.object(runner, 'NEST_CACHE_DIR', os.path.join(self.d, 'cache')), mock.patch.dict(F._DONE, clear=True)]
        for x in self.p: x.start()
        self.cfg = dict(python=sys.executable, engine_dir=self.d, library_root=self.d)

    def tearDown(self):
        for x in self.p: x.stop()

    def test_start_runs_in_the_background_one_at_a_time(self):
        seen = {}
        class P:
            def __init__(self, cmd, **kw): seen.update(cmd=cmd, kw=kw)
            def poll(self): return None
            def wait(self, timeout=None): return 0
        with mock.patch.object(subprocess, 'Popen', P), mock.patch.dict(runner._STATE, proc=None):
            jid = F.start(self.cfg, [LINE])['id']
            self.assertTrue(F.running())
            with self.assertRaisesRegex(RuntimeError, 'free nesting is running'): F.start(self.cfg, [LINE])
        if os.name != 'nt':
            self.assertEqual(os.path.basename(seen['cmd'][0]), 'nice')
            self.assertTrue(seen['kw']['start_new_session'])
        self.assertEqual(seen['cmd'][-2:], ['nest', os.path.join(self.d, jid)])
        self.assertEqual(seen['kw']['env']['NEST_CACHE'], os.path.join(self.d, 'cache'))
        J = json.load(open(os.path.join(self.d, jid, 'job.json'), encoding='utf-8'))
        self.assertEqual((J['method'], J['lines'][0]['part']), ('repeat_fill', 'Front cover'))
        job = F.jobs()['jobs'][0]
        self.assertEqual((job['id'], job['state'], job['pieces']), (jid, 'running', 2))

    def test_a_trial_keeps_its_settings_and_the_operators_programs_stand_beside_it(self):
        f = os.path.join(self.d, 'F20260101-000000'); os.makedirs(f)
        with open(os.path.join(f, 'job.json'), 'w', encoding='utf-8') as h: json.dump(dict(method='repeat_fill', lines=[dict(LINE, thk=3.0, sheet='1250x2500')]), h)
        self.assertEqual(F.lines('F20260101-000000'), dict(lines=[dict(LINE, thk=3.0, sheet='1250x2500')], draft={}))
        self.assertEqual(F.jobs()['jobs'][0]['settings'], '3 mm MS HR on 1250x2500')
        from core import nest_lab
        cut = lambda t, m: dict(file='x', thickness=t, material=m)
        with mock.patch.object(nest_lab, 'operator', return_value=[cut(3.0, 'MS'), cut(3.0, 'S.S'), cut(4.0, 'MS HR'), cut(3.0, None)]):
            self.assertEqual(F.operator(self.cfg, 'F20260101-000000'), dict(programs=[dict(cut(3.0, 'MS'), model='M1')]))

    def test_waits_for_a_plan_build(self):
        alive = mock.Mock(); alive.poll.return_value = None
        with mock.patch.dict(runner._STATE, proc=alive):
            with self.assertRaisesRegex(RuntimeError, 'plan is being built'): F.start(self.cfg, [LINE])
        for gone in ('operator', 'hybrid', 'auto', 'nope'):            # ADR 0073: the API refuses a removed method by name
            with self.assertRaisesRegex(ValueError, 'was removed'): runner.refuse_removed_nest_method(gone)
        for v in (None, '', 'repeat_fill'): runner.refuse_removed_nest_method(v)
        with mock.patch.object(runner, 'busy', return_value=dict(run=False, sim=True, busy=True)):
            with self.assertRaisesRegex(RuntimeError, 'what-if runs'): F.start(self.cfg, [LINE])

    def test_stopped_nested_again_and_deleted(self):
        with open(os.path.join(self.d, 'job.py'), 'w') as f: f.write('import time; time.sleep(60)')
        cfg = dict(self.cfg, engine_dir=self.d)
        with mock.patch.object(F, '_script', lambda c: os.path.join(self.d, 'job.py')), mock.patch.dict(runner._STATE, proc=None):
            a = F.start(cfg, [LINE])['id']
            with self.assertRaisesRegex(RuntimeError, 'stop it first'): trash.delete_free_nest(cfg, a)
            F.stop(a)
            with self.assertRaisesRegex(RuntimeError, 'nothing to stop'): F.stop(a)
            self.assertFalse(F.running())
            j = F.jobs()['jobs'][0]; self.assertEqual((j['state'], 'error' in j), ('stopped', False))
            b = F.start(cfg, F.lines(a)['lines'])['id']              # the same parts again, and a late stop of the first does not end it
            with self.assertRaisesRegex(RuntimeError, 'nothing to stop'): F.stop(a)
            self.assertTrue(F.running()); F.stop(b)
        self.assertEqual(F.lines(b), F.lines(a))
        moved = trash.delete_free_nest(cfg, a)['moved_to']
        self.assertEqual([j['id'] for j in F.jobs()['jobs']], [b])
        self.assertTrue(moved[0].startswith('98_Backup/') and os.path.isfile(os.path.join(self.d, moved[0], 'job.json')))
        for bad in (a, '..', 'F../x', None):
            with self.assertRaises(FileNotFoundError): trash.delete_free_nest(cfg, bad)

    def test_done_and_failed_jobs(self):
        for jid, res, log in (('F20261210-100000', dict(totals=dict(sheets=3, pieces=9, placed=9, layouts=2), seconds=12.5, missing=[],
                                                     blocks=[dict(layouts=[dict(image='nest_img/N01_L01.png', dxf=None), dict(image='nest_img/N01_L02.png', dxf='nest_dxf/a.dxf', dxf_missing=[])])]), ''),
                              ('F20261210-110000', None, 'Traceback (most recent call last):\nValueError: bad part\n')):
            os.makedirs(os.path.join(self.d, jid, 'out'))
            json.dump(dict(method='operator', lines=[LINE], created='2026-12-10T10:00:00'), open(os.path.join(self.d, jid, 'job.json'), 'w'))
            open(os.path.join(self.d, jid, 'job.log'), 'w').write(log)
            if res: json.dump(res, open(os.path.join(self.d, jid, 'out', 'result.json'), 'w'))
        J = F.jobs()['jobs']
        self.assertEqual([j['state'] for j in J], ['failed', 'done'])
        self.assertIs(F.jobs()['jobs'][1], J[1])                    # a finished job is read once
        self.assertIn('ValueError: bad part', J[0]['error'])
        self.assertEqual((J[1]['totals']['sheets'], J[1]['seconds']), (3, 12.5))
        R = F.result(self.cfg, 'F20261210-100000')
        self.assertEqual((R['base'], R['all_dxf'], R['lines'][0]['part']), ('F20261210-100000/out', '', 'Front cover'))
        self.assertEqual([(l['image'], l['dxf']) for l in R['blocks'][0]['layouts']],
                         [('F20261210-100000/out/nest_img/N01_L01.png', None), ('F20261210-100000/out/nest_img/N01_L02.png', 'F20261210-100000/out/nest_dxf/a.dxf')])
        with self.assertRaisesRegex(RuntimeError, 'no result'): F.result(self.cfg, 'F20261210-110000')
        with self.assertRaises(FileNotFoundError): F.result(self.cfg, '../etc')

    def test_keeps_the_newest(self):
        db.open_db().close()
        for i in range(F.KEEP + 3): os.makedirs(os.path.join(self.d, f'F20261210-{i:06d}'))
        F._prune()
        self.assertEqual(len(F._ids()), F.KEEP)
        self.assertEqual(F._ids()[-1], 'F20261210-000003')

    def test_parts_of_a_model_not_in_the_library(self):
        with mock.patch.object(F, 'model_ids', return_value={'M1': {}}):
            with self.assertRaisesRegex(ValueError, 'not a model of the library'): F.parts(self.cfg, 'X9')


class PartsOfTheLibrary(unittest.TestCase):
    def test_a_models_parts_as_a_plan_makes_them(self):
        from core.common import load_config
        cfg = load_config()
        with mock.patch.object(F, 'PARTS_DIR', tempfile.mkdtemp()), mock.patch.dict(F._PARTS, clear=True):
            P = F.parts(cfg, '14002E13M13')['parts']
            self.assertGreater(len(P), 10)
            self.assertIs(F.parts(cfg, '14002E13M13')['parts'], P)        # read once per library change
        self.assertIn('14002E13M13', F.models(cfg))


def _row(part, assy='CB', per_unit=1, thk=3.0, size='1220x2440', model='M1'):
    return dict(model=model, assy=assy, part=part, thk=thk, mat='MS HR', size=size, per_unit=per_unit, L=100.0, W=50.0)


def _lib(*rows):
    return dict(rows=[dict(model_id='M1', assembly=a, part_name=n) for a, n in rows])


if __name__ == '__main__':
    unittest.main()
