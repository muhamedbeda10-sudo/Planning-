"""D190 manual plan API (core/manual_plan.py): a stored session gives the editor's data without the units / rates; a
layout is checked by the engine in its own process and compared with the automatic plan; the draft is kept."""
import json, os, shutil, sys, tempfile, unittest
from unittest import mock

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHED = os.path.join(APP, 'engine', 'scheduler')
sys.path.insert(0, APP); sys.path.insert(0, SCHED); sys.path.insert(0, os.path.join(SCHED, 'tests'))
from core import manual_plan as MP          # noqa: E402
import simulate, manual_session as MS       # noqa: E402
from test_scheduler_rules import case, D0   # noqa: E402


class ManualPlanApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp(); cls.sid = 'M20261204-120000'
        cls.f = os.path.join(cls.root, cls.sid); os.makedirs(cls.f)
        json.dump(dict(start_date=str(D0), lead_days=4, demand_id='x.xlsx'), open(os.path.join(cls.f, 'sched_params.json'), 'w'))
        O, rate = case()
        with mock.patch.object(simulate, 'rates_pass', lambda W, P: (O, {}, D0, rate, lambda m, s: '-', {})):
            MS.start(cls.f)
        cls.cfg = dict(python=sys.executable, scheduler_dir=SCHED)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def setUp(self):
        p = mock.patch.object(MP, 'ROOT', self.root); p.start(); self.addCleanup(p.stop)

    def test_session_has_no_units_or_rates(self):
        J = MP.session(self.sid)
        self.assertNotIn('units', J); self.assertNotIn('rates', J)
        self.assertEqual(set(J['methods']), set(MS.AUTO_METHODS)); self.assertIsNone(J['draft'])
        self.assertTrue(MP.status(self.sid)['ready'])

    def test_check_and_compare(self):
        J = MP.session(self.sid); lay = J['methods'][J['best']]['layout']
        r = MP.check(self.cfg, self.sid, lay)
        self.assertTrue(r['ok']); self.assertEqual(r['compare']['best'], J['best'])
        self.assertTrue(all(x['delta'] == 0 for x in r['compare']['rows']))
        d0 = sorted(lay)[0]; bad = dict(lay); bad[d0] = lay[d0][1:]
        r = MP.check(self.cfg, self.sid, bad)
        self.assertFalse(r['ok']); self.assertIn('missing', {i['rule'] for i in r['issues']})

    def test_a_session_from_before_the_removal_is_read(self):
        # ADR 0073: a stored session that also holds the removed methods gives the editor and the check the kept ones
        p = os.path.join(self.f, MP.SESSION); was = open(p, encoding='utf-8').read()
        self.addCleanup(lambda: open(p, 'w', encoding='utf-8').write(was))
        J = json.loads(was); J['methods']['least_scrap'] = J['methods']['by_model']; J['best'] = 'least_scrap'
        json.dump(J, open(p, 'w', encoding='utf-8'))
        S = MP.session(self.sid)
        self.assertEqual((list(S['methods']), S['best']), (list(MS.AUTO_METHODS), 'by_model'))
        r = MP.check(self.cfg, self.sid, S['methods']['by_model']['layout'])
        self.assertTrue(r['ok']); self.assertEqual(r['compare']['best'], 'by_model')
        self.assertEqual(list(r['compare']['rows'][0]['methods']), list(MS.AUTO_METHODS))

    def test_draft_kept(self):
        lay = MP.session(self.sid)['methods']['by_model']['layout']
        MP.save(self.sid, lay, 'try 1'); self.addCleanup(os.remove, os.path.join(self.f, MP.DRAFT))
        d = MP.session(self.sid)['draft']
        self.assertEqual(d['note'], 'try 1'); self.assertEqual(sorted(d['layout']), sorted(lay))

    def test_save_never_writes_over_a_newer_draft(self):
        # ADR 0058: the assistant saves on the stamp it read; a save made since (the editor) wins, never lost
        self.addCleanup(lambda: os.path.exists(os.path.join(self.f, MP.DRAFT)) and os.remove(os.path.join(self.f, MP.DRAFT)))
        first = MP.save(self.sid, {}, 'mine', if_saved=None)['stamp']
        with self.assertRaises(RuntimeError): MP.save(self.sid, {}, 'late', if_saved=None)
        second = MP.save(self.sid, {}, 'editor')['stamp']
        self.assertNotEqual(first, second)
        with self.assertRaises(RuntimeError): MP.save(self.sid, {}, 'stale', if_saved=first)
        MP.save(self.sid, {}, 'fresh', if_saved=second)
        self.assertEqual(MP.session(self.sid)['draft']['note'], 'fresh')

    def test_bad_input(self):
        with self.assertRaises(FileNotFoundError): MP.session('../etc')
        with self.assertRaises(ValueError): MP.save(self.sid, {'not a date': []})
        for bad in [None, "row", {"TN": -1}, {"CB": True}, {"TC": 2.5}, {"CF": "invalid"}]:
            with self.assertRaises(ValueError):
                MP.layout_value({"2026-12-05": [bad]}, allow_empty=True)
        with self.assertRaises(ValueError): MP.layout_value({"2026-12-05": []})
        with self.assertRaises(ValueError): MP.layout_value({})             # a build needs a layout
        with self.assertRaises(ValueError): MP.layout_value({'2026-12-05': [], '20261205': []})

    def test_empty_layout_checked_and_saved(self):
        # "Empty (place every unit yourself)": every unit is missing, nothing breaks; the empty draft is kept
        r = MP.check(self.cfg, self.sid, {})
        self.assertFalse(r['ok']); self.assertEqual({i['rule'] for i in r['issues'] if i['level'] == 'error'}, {'missing'})
        MP.save(self.sid, {}); self.addCleanup(os.remove, os.path.join(self.f, MP.DRAFT))
        self.assertEqual(MP.session(self.sid)['draft']['layout'], {})

    def test_dates_normalised(self):
        self.assertEqual(list(MP.layout_value({'20261205': []}, allow_empty=True)), ['2026-12-05'])

    def test_status_after_app_restart(self):
        # a session the app lost track of: running while its log is fresh, failed once it shows a traceback
        sid = 'M20261204-130000'; f = os.path.join(self.root, sid); os.makedirs(f); self.addCleanup(shutil.rmtree, f, True)
        lg = os.path.join(f, 'session.log'); open(lg, 'w').write('rates pass\n')
        self.assertTrue(MP.status(sid)['running'])
        open(lg, 'a').write('Traceback (most recent call last):\n')
        st = MP.status(sid); self.assertFalse(st['running']); self.assertIn('Traceback', st['error'])


class ManualBuildTest(unittest.TestCase):
    """D190 the build path: manual is a plan method of the build, never of the comparison; its layout is in sched_params
    and in the plan's run parameters, and Generate nesting builds the same layout again"""
    def test_method_and_params(self):
        from core import runner as R
        self.assertEqual(R.plan_method_value('manual'), 'manual')
        self.assertNotIn('manual', R.OBJECTIVES)
        lay = {'2026-12-05': [dict(model='M1', so='S1', mo='MO1', CF=2, TC=1, TN=1)]}
        cfg = dict(so_fix={})
        P = R.sched_params(cfg, '2026-12-05', [], None, None, 4, None, None, 'manual', None, lay)
        self.assertEqual(P['plan_method'], 'manual'); self.assertEqual(P['manual_days']['2026-12-05'][0]['CB'], 0)
        self.assertNotIn('manual_days', R.sched_params(cfg, '2026-12-05', [], None, None, 4, None, None, 'by_model'))
        with self.assertRaises(ValueError): R.sched_params(cfg, '2026-12-05', [], None, None, 4, None, None, 'manual')

    def test_generate_nesting_keeps_the_layout(self):
        from core import runner as R
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d, True)
        xl = os.path.join(d, 'Cutting_Plan_TX_x_v1.xlsx'); open(xl, 'w').close()
        lay = {'2026-12-05': [dict(model='M1', so='S1', mo='MO1', CF=2, TC=1, TN=1, CB=0)]}
        json.dump(dict(run_id='R1', demand_id='d.xlsx', mode='auto', start_date='2026-12-05', plan_method='manual', manual_days=lay,
                       nesting=False, build_days={'mode': 'week'}), open(os.path.join(d, 'app_run_params.json'), 'w'))
        with mock.patch.object(R, 'plan_file', return_value=xl), mock.patch.object(R, 'start', return_value={}) as st:
            R.nest_existing({}, 'x')
        kw = st.call_args.kwargs
        self.assertEqual(kw['plan_method'], 'manual'); self.assertEqual(kw['manual_days'], lay)


if __name__ == '__main__':
    unittest.main()
