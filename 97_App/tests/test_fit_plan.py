"""ADR 0067 the plan method Fit the nesting in the app (core/runner.py): its settings are read by the engine's own rule
and kept for a rebuild, only that method takes them, it is one of the methods compared, and a plan's days are read for
the operator (the engine's day check on the plan folder's own files)."""
import json, os, shutil, sys, tempfile, unittest
from unittest import mock

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHED = os.path.join(APP, 'engine', 'scheduler')
sys.path.insert(0, APP); sys.path.insert(0, SCHED); sys.path.insert(0, os.path.join(SCHED, 'tests'))
from core import runner as R, capacity as C     # noqa: E402
import test_fit_nesting as TF                   # noqa: E402

CFG = dict(so_fix={}, scheduler_dir=SCHED)
ARGS = ('2026-12-05', [], None, None, 4, None, None)


class FitSettingsTest(unittest.TestCase):
    def test_the_method_and_its_settings(self):
        self.assertEqual(R.plan_method_value('fit_nesting'), 'fit_nesting')
        self.assertIn('fit_nesting', R.OBJECTIVES)                           # compared beside Batch by model
        P = R.sched_params(CFG, *ARGS, 'fit_nesting', fit={'sheets_per_day': '80'})
        self.assertEqual(P['plan_method'], 'fit_nesting'); self.assertEqual(P['fit'], dict(sheets_per_day=80, change_min=15))
        self.assertEqual(R.sched_params(CFG, *ARGS, 'fit_nesting')['fit'], dict(sheets_per_day=90, change_min=15))     # the defaults are written

    def test_only_that_method_takes_them(self):
        self.assertNotIn('fit', R.sched_params(CFG, *ARGS, 'by_model'))
        with self.assertRaises(ValueError) as e: R.sched_params(CFG, *ARGS, 'by_model', fit={'sheets_per_day': 80})
        self.assertIn('Fit the nesting only', str(e.exception))
        for bad in ({'sheets_per_day': 0}, {'sheets_per_day': 80.5}, {'change_min': 500}, {'hours': 3}):
            with self.assertRaises(ValueError): R.sched_params(CFG, *ARGS, 'fit_nesting', fit=bad)

    def test_generate_nesting_keeps_the_settings(self):
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d, True)
        xl = os.path.join(d, 'Cutting_Plan_TX_x_v1.xlsx'); open(xl, 'w').close()
        fit = dict(sheets_per_day=80, change_min=15)
        json.dump(dict(run_id='R1', demand_id='d.xlsx', mode='auto', start_date='2026-12-05', plan_method='fit_nesting', fit=fit,
                       nesting=False, build_days={'mode': 'week'}), open(os.path.join(d, 'app_run_params.json'), 'w'))
        with mock.patch.object(R, 'plan_file', return_value=xl), mock.patch.object(R, 'start', return_value={}) as st:
            R.nest_existing({}, 'x')
        self.assertEqual(st.call_args.kwargs['plan_method'], 'fit_nesting'); self.assertEqual(st.call_args.kwargs['fit'], fit)


class FitPlanTest(unittest.TestCase):
    def folder(self, method='fit_nesting', preview=None):
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d, True)
        xl = os.path.join(d, 'Cutting_Plan_TX_x_v1.xlsx'); open(xl, 'w').close()
        O, rate = TF.floor_case(); rep = TF.solve(O, rate, method)
        json.dump({k: v for k, v in rep.items() if k != 'sched'}, open(os.path.join(d, 'schedule_report.json'), 'w'), default=str)
        if preview: json.dump(preview, open(os.path.join(d, 'nest_preview.json'), 'w'))
        p = mock.patch.object(R, 'plan_file', return_value=xl); p.start(); self.addCleanup(p.stop)
        return d

    def test_the_days_for_the_operator(self):
        self.folder(preview=dict(blocks=[dict(day='05-Dec Sat', sheets=12, programs=3)], sheets=[dict(day='05-Dec Sat', size='1220x2440', util=80.0)] * 12))
        f = R.plan_fit(CFG, 'x')
        self.assertTrue(f['available']); self.assertEqual(f['sheets_per_day'], 10); self.assertEqual(f['later_sets'], 10)
        sat, sun = f['days'][0], f['days'][1]
        self.assertEqual(sat['expected'], dict(sheets=12, use_pct=80.0, programs=3, change_h=0.8)); self.assertEqual(sat['flags'], ['over_limit'])
        self.assertEqual((sun['ahead'], sun['over']), ({'CF': 20}, {'CF': 30})); self.assertIsNone(sun['expected'])   # a day the build did not make
        self.assertEqual(len(f['warnings']), 1)
        json.dumps(f, allow_nan=False)                                       # valid JSON for the screen

    def test_before_the_rough_preview_and_for_another_method(self):
        self.folder()
        f = R.plan_fit(CFG, 'x')
        self.assertTrue(f['available']); self.assertEqual(f['warnings'], []); self.assertTrue(all(x['expected'] is None for x in f['days']))
        self.folder('by_model')
        self.assertEqual(R.plan_fit(CFG, 'x'), dict(available=False))

    def test_the_app_names_the_engines_plan_methods(self):       # ADR 0073: the runner's copy of the names is the scheduler's
        S = TF.S
        self.assertEqual(R.AUTO_PLAN_METHODS, S.PLAN_METHODS); self.assertEqual(R.FIT_METHOD, S.FIT)
        self.assertEqual(R.PLAN_METHODS, S.ALL_METHODS); self.assertEqual(R.DEFAULT_PLAN_METHOD, S.DEFAULT_METHOD)

    def test_the_app_names_the_engines_way_to_nest(self):        # ADR 0073: one way to nest, one name for it
        self.assertEqual(R._engine_module(os.path.join(APP, 'engine'), 'nest_modes').METHOD, R.NEST_METHOD)


class FitCompareTest(unittest.TestCase):
    def test_a_comparison_made_before_the_method_reads_without_it(self):
        root = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, root, True)
        p = mock.patch.object(R, 'DATA_DIR', root); p.start(); self.addCleanup(p.stop)
        for cid, methods in (('C-old', R.AUTO_PLAN_METHODS), ('C-new', R.OBJECTIVES)):
            for m in methods:
                os.makedirs(os.path.join(root, 'compares', cid, m))
                json.dump(dict(base=dict(kpis=dict(days=3), per_day=[], score=1, seed='s')), open(os.path.join(root, 'compares', cid, m, 'simulation.json'), 'w'))
        self.assertEqual([r['plan_method'] for r in R.compare_status('C-old')['rows']], list(R.AUTO_PLAN_METHODS))
        self.assertEqual([r['plan_method'] for r in R.compare_status('C-new')['rows']], list(R.AUTO_PLAN_METHODS) + ['fit_nesting'])

    def test_a_comparison_made_before_one_way_to_nest_gives_repeat_fill(self):       # ADR 0073
        root = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, root, True)
        p = mock.patch.object(R, 'DATA_DIR', root); p.start(); self.addCleanup(p.stop)
        base = dict(kpis=dict(days=3), per_day=[], score=1, seed='s')
        for cid, more in (('C-old', dict(nest_preview=dict(method='hybrid', totals=dict(sheets=335)), nest_compare=dict(hybrid=dict(sheets=335), repeat_fill=dict(sheets=340)))),
                          ('C-new', dict(nest_preview=dict(method='repeat_fill', totals=dict(sheets=340))))):
            os.makedirs(os.path.join(root, 'compares', cid, 'by_model'))
            json.dump(dict(base=base, **more), open(os.path.join(root, 'compares', cid, 'by_model', 'simulation.json'), 'w'))
            self.assertEqual(R.compare_status(cid)['rows'][0]['nest'], dict(sheets=340), cid)


class RedrawTest(unittest.TestCase):
    def test_a_preview_of_a_removed_nesting_method_is_not_drawn_again(self):          # ADR 0073
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d, True)
        json.dump(dict(method='operator', sheets=[]), open(os.path.join(d, 'nest_preview.json'), 'w'))
        with mock.patch.object(R, 'plan_file', lambda cfg, rel: os.path.join(d, 'plan.xlsx')):
            with self.assertRaisesRegex(ValueError, 'removed'):
                R.redraw_nest_preview(CFG, 'x')
            with mock.patch.object(R, 'built_days', lambda folder: []), mock.patch.object(R, '_preview_inputs', lambda folder: (folder, True)):
                self.assertFalse(R.plan_nest_preview(CFG, 'x')['can_draw'])      # the screen offers no drawing it would refuse


class FitCapacityTest(unittest.TestCase):
    def test_the_units_over_the_day_limit_make_the_day_read_full_and_are_named(self):
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d, True); os.makedirs(os.path.join(d, '_run', 'plan'))
        json.dump(dict(per_day_units=dict(CF=30, TC=30, TN=30, CB=20), sheets_per_day_limit=90, units_over_limit={'06-Dec Sun': dict(CF=12, TN=4)}),
                  open(os.path.join(d, '_run', 'plan', 'capacity.json'), 'w'))
        days = {'05-Dec Sat': '2026-12-05', '06-Dec Sun': '2026-12-06'}
        L = C.day_limits(d, days); over = C.units_over_limit(d)
        self.assertEqual(L['06-Dec Sun'], dict(CF=30, TC=30, TN=30, CB=20))      # the day limit itself is the plan's own
        self.assertEqual(over, {'06-Dec Sun': dict(CF=12, TN=4)})
        lib = dict(machines={}, cut=[], fin=[], kva={})
        plan = dict(days=list(days), issue={}, fins=[], profiles=[], finished=[dict(day='05-Dec Sat', CF=30), dict(day='06-Dec Sun', CF=42, TN=34)])
        r = C.compute(plan, lib, L, {x: {} for x in days}, None, over)
        cell = {(c['day'], c['resource']): c for c in r['cells']}
        self.assertEqual((cell[('06-Dec Sun', 'CF')]['capacity'], cell[('06-Dec Sun', 'CF')]['util']), (42, 1.0))
        self.assertEqual((cell[('06-Dec Sun', 'TN')]['capacity'], cell[('05-Dec Sat', 'CF')]['capacity']), (34, 30))
        cf = next(x for x in r['resources'] if x['id'] == 'CF')
        self.assertEqual(cf['over_days'], 0); self.assertIn('12 units cut over it on purpose', cf['source'])
        self.assertTrue(any('CF 12, TN 4 units are cut over the day limit on purpose' in n for n in r['notes']))
        # every other plan: no word of it
        r = C.compute(plan, lib, L, {x: {} for x in days})
        self.assertFalse(any('Fit the nesting' in n for n in r['notes']))
        self.assertEqual(next(x for x in r['resources'] if x['id'] == 'CF')['source'], 'the plan day limit (per_day_units, D074)')

class FitPicksTest(unittest.TestCase):
    """ADR 0069 the plan's own inputs on its order lines: the orders first and the oven days typed for one plan"""
    FIT = dict(orders_first=[TF.NEW], oven_days=[dict(TF.NEW, day='2026-12-10')])

    def test_the_settings_keep_them_and_only_that_method_takes_them(self):
        self.assertEqual(R.sched_params(CFG, *ARGS, 'fit_nesting', fit=self.FIT)['fit'], dict(self.FIT, sheets_per_day=90, change_min=15))
        with self.assertRaises(ValueError) as e: R.sched_params(CFG, *ARGS, 'by_model', fit=self.FIT)
        self.assertIn('orders first and typed oven days go with the plan method Fit the nesting only', str(e.exception))
        for bad in (dict(orders_first=[TF.NEW, TF.NEW]), dict(oven_days=[TF.NEW]), dict(orders_first='NEW')):
            with self.assertRaises(ValueError): R.sched_params(CFG, *ARGS, 'fit_nesting', fit=bad)

    def test_the_order_lines_new_plan_offers(self):
        o = lambda m, mo, open_, oven, kind='day': dict(model=m, so='S-' + m, mo=mo, open=open_, oven=oven, kind=kind)
        got = R._order_lines([o('A', 'M1', {'TN': 5, 'TC': 5}, '2026-12-14'), o('A', 'M1', {'TN': 3, 'TC': 3}, '2026-12-12'),
                              o('A', 'M1', {'CF': 2}, '2026-12-07', 'balance wk49'), o('B', 'M2', {'CB': 4}, '2026-12-15')])
        self.assertEqual(got, [
            dict(model='A', so='S-A', mo='M1', units=dict(CF=2, TC=8, TN=8, CB=0), oven_days=['2026-12-12', '2026-12-14'], balance=True),
            dict(model='B', so='S-B', mo='M2', units=dict(CF=0, TC=0, TN=0, CB=4), oven_days=['2026-12-15'], balance=False)])

    def test_the_plan_reads_its_own_inputs_and_their_price(self):
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d, True)
        xl = os.path.join(d, 'Cutting_Plan_TX_x_v1.xlsx'); open(xl, 'w').close()
        O, rate = TF.picks_case()
        def read(**f):
            json.dump({k: v for k, v in TF.fit(O, rate, **f).items() if k != 'sched'}, open(os.path.join(d, 'schedule_report.json'), 'w'), default=str)
            with mock.patch.object(R, 'plan_file', return_value=xl): return R.plan_fit(CFG, 'x')
        p = read(orders_first=[TF.NEW])['picks']
        self.assertEqual(p['orders_first'], [dict(TF.NEW, units={'CF': 10}, first_day='05-Dec Sat', last_day='05-Dec Sat', late=0)])
        self.assertEqual((p['oven_days'], p['late_units_without']), ([], 30))
        self.assertIsNone(read()['picks'])                                   # a plan with none says nothing of them

    def test_a_demand_files_line_has_the_so_the_scheduler_reads(self):
        fix = {'10017E11M11': {'from': 'S01328-10', 'to': 'S01360-2'}}       # one rule: scheduler.read_demand renames with it too
        so = R._fit(CFG).so_fixed
        self.assertEqual(so(fix, '10017E11M11', 'S01328-10'), 'S01360-2')
        self.assertEqual((so(fix, '10017E11M11', 'S09999-1'), so(None, 'X', 'S1')), ('S09999-1', 'S1'))

if __name__ == '__main__':
    unittest.main()
