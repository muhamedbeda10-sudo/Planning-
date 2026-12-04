"""D118 manual plan API (core/manual_plan.py): a stored session gives the editor's data without the units / rates; a
layout is checked by the engine in its own process and compared with the four methods; the draft is kept."""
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

    def test_draft_kept(self):
        lay = MP.session(self.sid)['methods']['as_file']['layout']
        MP.save(self.sid, lay, 'try 1'); self.addCleanup(os.remove, os.path.join(self.f, MP.DRAFT))
        d = MP.session(self.sid)['draft']
        self.assertEqual(d['note'], 'try 1'); self.assertEqual(sorted(d['layout']), sorted(lay))

    def test_bad_input(self):
        with self.assertRaises(FileNotFoundError): MP.session('../etc')
        with self.assertRaises(ValueError): MP.check(self.cfg, self.sid, {})
        with self.assertRaises(ValueError): MP.save(self.sid, {'not a date': []})


if __name__ == '__main__':
    unittest.main()
