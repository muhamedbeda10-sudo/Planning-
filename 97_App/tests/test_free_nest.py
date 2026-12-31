"""#378 Free nesting in the app (core/free_nest.py): the lines are checked and merged, one job runs at a time (and not while a
plan is built), at a lower CPU priority with the shared nest cache, and the job list says running / done / failed."""
import json, os, subprocess, sys, tempfile, threading, time, unittest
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
        self.cfg = dict(python=sys.executable, engine_dir=self.d, library_root=self.d); F.db.open_db(os.environ['ATC_DB_PATH']).close()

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

    def test_variants_follow_one_another(self):
        runs, ended = [], []
        class P:
            def __init__(self, cmd, **kw): self.end = threading.Event(); runs.append(os.path.basename(cmd[-1])); ended.append(self.end)
            def poll(self): return 0 if self.end.is_set() else None
            def wait(self, timeout=None): self.end.wait(timeout); return 0
        J = lambda n: dict(name=n, lines=[LINE], orders=[], fill=dict(lines=[]), mix='saves', first=[], sheets=[], wishes=[])
        def until(n):
            for _ in range(200):
                if len(runs) == n: return
                time.sleep(0.02)
            self.fail(f'{len(runs)} runs, not {n}')
        with mock.patch.object(subprocess, 'Popen', P), mock.patch.dict(runner._STATE, proc=None), mock.patch.object(F, '_QUEUE', []), mock.patch.object(F, 'request_value', lambda cfg, b: [J('a'), J('b'), J('c')]), mock.patch.object(F.project_library, 'write'):
            ids = F.start(self.cfg, {})['ids']; self.assertEqual((len(set(ids)), runs), (3, ids[:1]))
            self.assertEqual({j['id']: j['state'] for j in F.jobs()['jobs']}, dict(zip(ids, ('running', 'waiting', 'waiting'))))
            with self.assertRaisesRegex(RuntimeError, 'running'): F.start(self.cfg, {})
            with self.assertRaises(RuntimeError): trash.delete_free_nest(self.cfg, ids[2])
            F.stop(ids[1]); ended[0].set(); until(2)                    # the one stopped while it waited is passed over
            self.assertEqual(runs, [ids[0], ids[2]]); ended[1].set()
            self.assertEqual(next(j['state'] for j in F.jobs()['jobs'] if j['id'] == ids[1]), 'stopped')

    def test_the_hand_nests_that_cannot_be_read_hold_no_trial(self):
        from core import hand_nest
        class P:
            def __init__(self, cmd, **kw): self.env = kw['env']; seen.append(self)
            def poll(self): return 0
            def wait(self, timeout=None): return 0
        seen = []
        with mock.patch.object(subprocess, 'Popen', P), mock.patch.dict(runner._STATE, proc=None), mock.patch.object(F, '_QUEUE', []), mock.patch.object(F, 'request_value', lambda cfg, b: [dict(name='a', lines=[LINE], orders=[], fill=dict(lines=[]), mix='saves', first=[], sheets=[], wishes=[])]), \
                mock.patch.object(F.project_library, 'write'), mock.patch.object(hand_nest, 'write_input', side_effect=RuntimeError('database is locked')):
            jid = F.start(self.cfg, {})['id']
        self.assertEqual(len(seen), 1); self.assertNotIn('HAND_NESTS', seen[0].env)
        with open(os.path.join(self.d, jid, 'job.log'), encoding='utf-8') as h: self.assertIn('nested without them', h.read())

    def test_a_trial_keeps_its_settings_and_the_operators_programs_stand_beside_it(self):
        f = os.path.join(self.d, 'F20260101-000000'); os.makedirs(f)
        with open(os.path.join(f, 'job.json'), 'w', encoding='utf-8') as h: json.dump(dict(method='repeat_fill', lines=[dict(LINE, thk=3.0, sheet='1250x2500')]), h)
        self.assertEqual({k: v for k, v in F.lines('F20260101-000000').items() if v}, dict(lines=[dict(LINE, thk=3.0, sheet='1250x2500')], mix='always', stock=True))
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


PARTS = {'M1': [dict(model='M1', assy='CB', part='Front cover', thk=3.0, mat='MS HR', size='1220x2440', per_unit=2), dict(model='M1', assy='TN', part='Lug', thk=8.0, mat='MS HR', size='1220x2440', per_unit=4)],
         'M2': [dict(model='M2', assy='CB', part='Cover', thk=3.0, mat='MS HR', size='1220x2440', per_unit=1)]}


@mock.patch.object(F, 'model_ids', lambda cfg: PARTS)
@mock.patch.object(F, 'parts_of', lambda cfg, ms: {m: PARTS[m] for m in ms})
class Requests(unittest.TestCase):
    """D256: what a person asks, one request for the screen and for /api/v1/"""
    ORDERS = [dict(model='M1', units=5, mo='A', of=25), dict(model='M2', units=3, role='fill', due='2026-12-05')]

    def test_orders_become_lines(self):
        J, = F.request_value(None, dict(orders=self.ORDERS, sheets=[dict(mat='MS HR', thk=3, sheet='1500x3000')]))
        self.assertEqual([(x['part'], x['qty'], x['units'], x['order'], x.get('sheet')) for x in J['lines']], [('Front cover', 10, 5, 0, '1500x3000'), ('Lug', 20, 5, 0, None)])
        self.assertEqual([(x['part'], x['qty'], x['order'], x['sheet']) for x in J['fill']['lines']], [('Cover', 3, 1, '1500x3000')])
        self.assertEqual((J['mix'], J['first'], J['wishes'], J['orders'][0]['of']), ('saves', [], [], 25))
        J, = F.request_value(None, dict(orders=[dict(model='M1', units=dict(TN=2))])); self.assertEqual([(x['part'], x['qty']) for x in J['lines']], [('Lug', 8)])      # one assembly alone

    def test_loose_lines_go_as_before(self):
        J, = F.request_value(None, dict(lines=[LINE])); self.assertEqual((len(J['lines']), J['orders'], J['fill']['lines']), (1, [], []))
        J, = F.request_value(None, dict(lines=[LINE], orders=self.ORDERS)); self.assertEqual([x.get('order') for x in J['lines']], [None, 0, 0])

    def test_variants_choose_otherwise_over_the_same_orders(self):
        a, b, c = F.request_value(None, dict(orders=self.ORDERS, mix='never', variants=[{}, dict(name='Mixed', mix='always'), dict(first=['programs'], sheets=[dict(mat='MS HR', thk=3, sheet='1500x3000')])]))
        self.assertEqual([(x['name'], x['mix']) for x in (a, b, c)], [('Variant 1', 'never'), ('Mixed', 'always'), ('Variant 3', 'never')]); self.assertEqual(c['first'][0], 'programs'); self.assertEqual(len(c['first']), 4)
        self.assertEqual([x['lines'][0].get('sheet') for x in (a, b, c)], [None, None, '1500x3000']); self.assertEqual(F._same(a['lines']), F._same(c['lines']))

    def test_a_lines_own_sheet_stands_beside_the_orders(self):
        asked = dict(lines=[dict(LINE, sheet='1250x2500')], orders=self.ORDERS, sheets=[dict(mat='MS HR', thk=3, sheet='1500x3000')])
        a, b = F.request_value(None, dict(asked, variants=[{}, dict(sheets=[dict(mat='MS HR', thk=3, sheet='1220x2440')])]))
        self.assertEqual([[x.get('sheet') for x in J['lines'][:2]] for J in (a, b)], [['1250x2500', '1500x3000'], ['1220x2440', '1220x2440']])

    def test_a_start_that_fails_leaves_nothing_behind(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(F, 'ROOT', d), mock.patch.object(F, '_refuse_if_busy'), mock.patch.object(F.project_library, 'write') as w, mock.patch.object(F.subprocess, 'Popen', side_effect=OSError('no')), \
                mock.patch.object(F, '_script', return_value='x'), mock.patch.object(F, '_env', return_value={}), mock.patch.object(F, '_there', lambda cfg, wanted: wanted):
            for fault in (None, [None, OSError('disk')]):
                w.side_effect = fault
                with self.assertRaises(OSError): F.start(dict(python='python3'), dict(lines=[LINE], variants=[{}, dict(mix='never')]))
                self.assertEqual((F._QUEUE, os.listdir(d)), ([], []))

    def test_the_counted_sheets_go_with_the_request(self):
        from core import today
        rows = [dict(mat='MS HR', thk=t, sheet='1220x2440', have=5, kept=2, free=3) for t in (3.0, 99.0)]
        with mock.patch.object(today, 'free', return_value=(rows, ['W: broken'])), mock.patch.object(F.db, 'connect'):
            a, b = F._there(None, F.request_value(None, dict(lines=[LINE], variants=[{}, dict(stock=False)])))
            self.assertEqual(([x['thk'] for x in a['there']], a['there_unread'], 'there' in b), ([3.0], ['W: broken'], False)); self.assertIn('every sheet were there', F._asked(b)); self.assertNotIn('every sheet', F._asked(a))
        with mock.patch.object(today, 'free', return_value=([], [])), mock.patch.object(F.db, 'connect'): self.assertNotIn('there', F._there(None, F.request_value(None, dict(lines=[LINE])))[0])
        with self.assertRaisesRegex(ValueError, 'stock'): F.request_value(None, dict(lines=[LINE], stock='no'))

    def test_another_sheet_edge_is_asked_for_one_nesting(self):
        """the library's 3 mm stays; another one goes with the request that says it, and never under the library's least edge"""
        cfg = dict(library_root=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))); ask = lambda **k: F.request_value(cfg, dict(lines=[LINE], **k))
        for k in ({}, dict(edge=None), dict(edge=3)): self.assertNotIn('edge', ask(**k)[0])
        self.assertEqual((ask(edge=0.5)[0]['edge'], ask(edge='1.5')[0]['edge']), (0.5, 1.5)); self.assertEqual(F._asked(ask(edge=0.5)[0]), '0.5 mm at the edge')
        a, b, c = ask(variants=[dict(name='3 mm at the edge', edge=3), dict(name='0.5 mm at the edge', edge=0.5), dict(name='Mixed', edge=0.5)])
        self.assertEqual([x.get('edge') for x in (a, b, c)], [None, 0.5, 0.5]); self.assertEqual([F._asked(x) for x in (a, b, c)], ['3 mm at the edge', '0.5 mm at the edge', 'Mixed; 0.5 mm at the edge'])
        self.assertEqual([x.get('edge') for x in ask(edge=0.5, variants=[{}, dict(edge=None)])], [0.5, None])
        for bad in (0.2, 31, 'x', -1, True, float('nan')):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'edge'): ask(edge=bad)

    def test_no_edge_reaches_a_plan(self):
        with mock.patch.dict(os.environ, FREE_NEST_EDGE='0.5'): self.assertNotIn('FREE_NEST_EDGE', runner.engine_env())

    def test_refused_plainly(self):
        o = self.ORDERS[0]; ask = lambda **k: F.request_value(None, dict(dict(orders=[o]), **k))
        for k, msg in ((dict(orders=[dict(o, model='X')]), 'not a model of the library'), (dict(orders=[dict(o, units=0)]), 'units'), (dict(orders=[dict(o, units=dict(TN=0))]), 'no units'), (dict(orders=[dict(o, units=dict(ZZ=1))]), 'assemblies'),
                       (dict(orders=[o, dict(o)]), 'in the list already'), (dict(orders=[dict(o, role='fill')]), 'One order at least'), (dict(orders=[dict(o, due='5/12')]), 'not a day'), (dict(orders=[dict(o, role='x')]), 'role'), (dict(mix='x'), 'mix'), (dict(first=['x']), 'first'),
                       (dict(first=['due', 'due']), 'each once'), (dict(sheets=[dict(mat='MS HR', thk=3, sheet='A4')]), 'sheet'), (dict(wishes=[dict(want='x')]), 'Wish 1'), (dict(wishes=[dict(want='alone', parts=[])]), 'name its parts'),
                       (dict(wishes=[dict(want='per_sheet', model='M1', mat='MS HR', thk=3, n=0)]), 'units a sheet'), (dict(variants=[dict(orders=[])]), 'may differ'), (dict(variants=[{}] * 99), 'at most'), (dict(sheets=[dict(mat='MS', thk=3, sheet='1500x3000')]), 'nothing of 3 mm MS is nested'),
                       (dict(orders=[dict(o, units=1000, mo=f'{i}') for i in range(1, 60)]), '100,000 pieces')):
            with self.subTest(msg=msg), self.assertRaisesRegex(ValueError, msg): ask(**k)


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
