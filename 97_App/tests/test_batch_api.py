"""D211 batch per model, app side (core/runner.py): the plan's study as the screen shows it, Beda's picks checked and
sent to a new build of the same plan, Generate nesting keeps the plan's picks and study, a plan made before D211 is built
again without batches, and the plan folder's batch sizes reach the redrawn preview."""
import json, os, shutil, sys, tempfile, unittest
from unittest import mock

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
from core import runner as R     # noqa: E402

OPT = lambda k, sh: dict(k=k, sheets=sh, sheet_area_m2=sh * 4.5, util_pct=60.0, scrap_pct=40.0, programs=k + 1, blocks=[])
STUDY = {'M1': dict(model='M1', units=6, best_k=6, options=[OPT(1, 20), OPT(6, 12)], today=dict(k='per thickness', sheets=13, util_pct=55.0, scrap_pct=45.0, programs=4, blocks=[])),
         'M2': dict(model='M2', units=2, best_k=2, options=[OPT(1, 5), OPT(2, 4)], today=dict(k='per thickness', sheets=4, util_pct=50.0, scrap_pct=50.0, programs=2, blocks=[]))}
PARAMS = dict(run_id='R1', demand_id='d.xlsx', mode='auto', start_date='2026-12-05', plan_method='by_model', nesting=False,
              build_days={'mode': 'week'}, nest_method='repeat_fill')


class BatchApiTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.d, True)
        self.xl = os.path.join(self.d, 'Cutting_Plan_TX_x_v1.xlsx'); open(self.xl, 'w').close()
        self.w = lambda n, v: json.dump(v, open(os.path.join(self.d, n), 'w'))
        self.w('app_run_params.json', PARAMS)
        p = mock.patch.object(R, 'plan_file', return_value=self.xl); p.start(); self.addCleanup(p.stop)

    def test_no_study(self):
        self.assertEqual(R.plan_batch({}, 'x'), dict(available=False))
        with self.assertRaises(ValueError): R.rebatch({}, 'x', {'M1': 2})

    def test_study_as_shown(self):
        self.w('batch_study.json', STUDY); self.w('batch_picks.json', {'M1': 1}); self.w('batch_k.json', {'M1': 1, 'M2': 2})
        self.w('schedule_report.json', dict(batch=dict(moved_sets=3, split=[dict(model='M1', assy='CB', units=1, days=['a', 'b'])])))
        out = R.plan_batch({}, 'x')
        self.assertTrue(out['available']); self.assertEqual(len(out['split']), 1)
        m1 = out['models'][0]
        self.assertEqual((m1['model'], m1['best_k'], m1['picked'], m1['used_k']), ('M1', 6, 1, 1))
        self.assertEqual([o['k'] for o in m1['options']], [1, 6]); self.assertNotIn('blocks', m1['options'][0])
        self.assertEqual(out['models'][1]['picked'], None)

    def test_rebatch_checks_and_builds(self):
        self.w('batch_study.json', STUDY)
        for bad in ({'X': 2}, {'M1': 7}, {'M1': -1}, {'M1': 'a'}):
            with self.assertRaises(ValueError): R.rebatch({}, 'x', bad)
        with mock.patch.object(R, 'start', return_value={'run_id': 'R2'}) as st:
            R.rebatch({}, 'x', {'M1': '3', 'M2': 0})          # 3 was not studied: Beda may type any K
        a, kw = st.call_args.args, st.call_args.kwargs
        self.assertEqual(kw['batch_picks'], {'M1': 3}); self.assertEqual(kw['snapshot_from'], self.d)
        self.assertFalse(a[4]); self.assertEqual(kw['plan_method'], 'by_model')       # no nesting, same method
        self.w('app_run_params.json', dict(PARAMS, nesting=True))
        with self.assertRaises(ValueError): R.rebatch({}, 'x', {'M1': 2})

    def test_a_plan_built_in_a_removed_way_is_not_built_again(self):
        # ADR 0073: a fixed split per day and the plan methods other than Batch by model, Fit the nesting and Manual are gone
        self.w('batch_study.json', STUDY)
        for old in (dict(mode='sets', per_day=30), dict(mode='sheets', per_day=90), dict(plan_method='least_scrap'),
                    dict(plan_method='as_file'), dict(plan_method='complete_sets'), dict(plan_method=None)):
            self.w('app_run_params.json', dict(PARAMS, **old))
            for again in (lambda: R.rebatch({}, 'x', {'M1': 2}), lambda: R.nest_existing({}, 'x')):
                with self.assertRaisesRegex(ValueError, 'removed'): again()
        for kept in R.PLAN_METHODS:                           # a plan with no mode in its parameters is one of today's
            self.w('app_run_params.json', {k: v for k, v in dict(PARAMS, plan_method=kept).items() if k != 'mode'})
            self.assertEqual(R._built_params(self.d)['plan_method'], kept)
        for gone in ('as_file', 'complete_sets', 'least_scrap'):
            with self.assertRaises(ValueError): R.plan_method_value(gone)

    def test_generate_nesting_keeps_the_picks(self):
        self.w('app_run_params.json', dict(PARAMS, batch_picks={'M1': 2}))
        with mock.patch.object(R, 'start', return_value={}) as st:
            R.nest_existing({}, 'x')
        self.assertEqual(st.call_args.kwargs['batch_picks'], {'M1': 2})

    def test_setup_and_env(self):
        new = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, new, True)
        self.assertEqual(R._batch_setup(new, None, None), {})                       # a new plan: run_thu.py studies it
        self.assertEqual(R._batch_setup(new, self.d, None), {'BATCH_STUDY': '0'})   # a plan made before D211: as it was
        self.w('batch_study.json', STUDY)
        self.assertEqual(R._batch_setup(new, self.d, {'M1': 3}), {})
        self.assertTrue(os.path.exists(os.path.join(new, 'batch_study.json')))     # the study reused (same inputs)
        self.assertEqual(json.load(open(os.path.join(new, 'batch_picks.json'))), {'M1': 3})
        self.assertEqual(R._batch_env(self.d), {})
        self.w('batch_k.json', {'M1': 6})
        self.assertEqual(json.loads(R._batch_env(self.d)['NEST_BATCH_K']), {'M1': 6})


if __name__ == '__main__':
    unittest.main()
