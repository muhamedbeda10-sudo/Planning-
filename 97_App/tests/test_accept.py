# ADR 0030: one accepted plan per week, accepted only on the backlog it was built from (PLN-1, #254).
"""Only an accepted, released app plan becomes open demand; a build never records by itself (UI thread 03-12). #429 (ADR 0046):
the plan is accepted with or without nesting; a nesting made on it after the accept is linked to it (nest_of)."""
import inspect, json, os, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import db, runner


def _w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


class Accept(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(); self.cfg = dict(library_root=self.root)
        self.c = db.connect(':memory:'); db.migrate(self.c)

    def plan(self, name, nesting, release, sheet='WEEK-49'):
        f = os.path.join(self.root, '90_Plans', name)
        _w(os.path.join(f, 'backlog_in.csv'), 'model,so,mo,assy,open_units,source,due,kind\n')
        _w(os.path.join(f, f'Cutting_Plan_TX_{name}_v1.xlsx'), 'x')
        _w(os.path.join(f, f'{name}_v1_release_check.txt'), f'item 1 PASS\n{release}\n')
        _w(os.path.join(f, 'demand_all.csv'), 'model,so,mo,assy,open_units,source,due,kind\nM1,S1,MO1,CF,2,weekly plan,2026-12-05,new\n')
        _w(os.path.join(f, 'app_run_params.json'), json.dumps(dict(run_id=f'R_{name}', demand='WEEK.xlsx', mode='auto', nesting=nesting, sheet=sheet)))
        return f'90_Plans/{name}/Cutting_Plan_TX_{name}_v1.xlsx'

    def test_plan_source_requires_run_metadata(self):
        from core import plans
        rel = self.plan('TX_APP_old', False, 'RELEASE OK')
        params = os.path.join(self.root, os.path.dirname(rel), 'app_run_params.json')
        self.assertTrue(plans.list_plans(self.cfg)[0]['app_run'])
        for invalid in ('{}', 'bad json'):
            _w(params, invalid)
            self.assertFalse(plans.list_plans(self.cfg)[0]['app_run'])
        self.plan('renamed', False, 'RELEASE OK')
        self.assertEqual([p['folder'] for p in plans.list_plans(self.cfg) if p['app_run']], ['renamed'])

    def rows(self):
        return self.c.execute('SELECT COUNT(*) FROM open_demand').fetchone()[0] + self.c.execute('SELECT COUNT(*) FROM open_demand_pieces').fetchone()[0]

    def test_plan_without_nesting_is_accepted(self):
        # #429 (Beda 12-12 card): the plan first, the nesting after it
        rel = self.plan('PREV', False, 'RELEASE OK (8/8)')
        self.assertEqual(runner.accept_check(self.cfg, rel, self.c), dict(ok=True, reason=None))
        self.assertEqual(runner.accept_plan(self.cfg, rel, self.c)['recorded'], 1)
        self.assertEqual(self.c.execute('SELECT plan_id FROM open_demand').fetchone()[0], 'R_PREV')

    def test_build_end_does_not_record(self):
        src = inspect.getsource(runner.start)                      # the build's wait() must not touch the backlog
        self.assertNotIn('after_release', src); self.assertNotIn('record_plan', src)

    def test_blocked_refused(self):
        rel = self.plan('BLK', True, 'RELEASE BLOCKED (7/8)')
        with self.assertRaises(ValueError):
            runner.accept_plan(self.cfg, rel, self.c)
        self.assertEqual(self.rows(), 0)

    def test_nested_ok_records_once(self):
        rel = self.plan('NEST', True, 'RELEASE OK (8/8)')
        r = runner.accept_plan(self.cfg, rel, self.c)
        self.assertEqual(r['recorded'], 1)
        self.assertEqual(self.c.execute('SELECT plan_id, source_plan FROM open_demand').fetchone()[:], ('R_NEST', 'WEEK.xlsx / WEEK-49'))
        with self.assertRaises(RuntimeError):
            runner.accept_plan(self.cfg, rel, self.c)

    def test_same_request_again_gets_the_first_answer(self):
        # DEBT-22: Production Control timed out waiting and sent the same accept again (same Idempotency-Key)
        rel = self.plan('IDEM', True, 'RELEASE OK (8/8)')
        first = runner.accept_plan(self.cfg, rel, self.c, request_id='req-1')
        again = runner.accept_plan(self.cfg, rel, self.c, request_id='req-1')
        self.assertTrue(again.pop('already')); self.assertEqual(again, first)
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM open_demand').fetchone()[0], 1)   # recorded once
        with self.assertRaises(RuntimeError):                                            # another request: refused
            runner.accept_plan(self.cfg, rel, self.c, request_id='req-2')
        with self.assertRaises(RuntimeError):                                            # no key: refused as before
            runner.accept_plan(self.cfg, rel, self.c)

    def test_failed_accept_keeps_no_answer(self):
        # a refused accept stores nothing: the same key after the fix accepts for real
        rel = self.plan('FIX', True, 'RELEASE BLOCKED (7/8)')
        with self.assertRaises(ValueError):
            runner.accept_plan(self.cfg, rel, self.c, request_id='req-1')
        _w(os.path.join(self.root, '90_Plans', 'FIX', 'FIX_v1_release_check.txt'), 'RELEASE OK (8/8)\n')
        r = runner.accept_plan(self.cfg, rel, self.c, request_id='req-1')
        self.assertNotIn('already', r); self.assertEqual(r['recorded'], 1)

    def test_later_days_without_the_earlier_ones_refused(self):
        # D184: pieces of its units are cut on an earlier day of the week plan that this build does not make
        rel = self.plan('LATE', True, 'RELEASE OK (8/8)'); f = os.path.join(self.root, '90_Plans', 'LATE', 'cut_on_earlier_day.csv')
        _w(f, 'model,so,mo,assy,part_id,qty,day,cut_day\nM1,S1,MO1,CF,Plate,4,2026-12-07,2026-12-06\n')
        with self.assertRaisesRegex(ValueError, '4 pieces .* 2026-12-06'):
            runner.accept_plan(self.cfg, rel, self.c)
        self.assertEqual(self.rows(), 0)
        _w(f, 'model,so,mo,assy,part_id,qty,day,cut_day\n')                # header only = complete on its own
        self.assertEqual(runner.accept_plan(self.cfg, rel, self.c)['recorded'], 1)

    def test_second_plan_of_the_same_week_refused(self):
        # PLN-1 probe A -> B -> C: two previews of one week both nested before either is accepted
        a, b = self.plan('A', True, 'RELEASE OK (8/8)'), self.plan('B', True, 'RELEASE OK (8/8)')
        self.assertEqual(runner.accept_check(self.cfg, b, self.c), dict(ok=True, reason=None))
        runner.accept_plan(self.cfg, a, self.c)
        chk = runner.accept_check(self.cfg, b, self.c)
        self.assertFalse(chk['ok']); self.assertIn('R_A', chk['reason'])
        with self.assertRaisesRegex(ValueError, 'R_A .*same parts twice'):
            runner.accept_plan(self.cfg, b, self.c)
        self.assertEqual(self.c.execute("SELECT DISTINCT plan_id FROM open_demand").fetchall()[0][0], 'R_A')
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM open_demand").fetchone()[0], 1)      # the week's units once
        self.assertEqual(runner.accept_check(self.cfg, a, self.c)['reason'], 'This plan is already accepted')

    def test_backlog_changed_since_the_build_refused(self):
        # PLN-1: plan C of the next week was built while plan A waited; A accepted after C's build -> C reads a stale backlog
        a = self.plan('A', True, 'RELEASE OK (8/8)')
        c = self.plan('C', True, 'RELEASE OK (8/8)', sheet='WEEK-50')
        runner.accept_plan(self.cfg, a, self.c)
        with self.assertRaisesRegex(ValueError, 'R_A was accepted after this plan read the backlog'):
            runner.accept_plan(self.cfg, c, self.c)
        from core import backlog
        backlog.set_actuals(self.c, 'R_A', [dict(model='M1', so='S1', mo='MO1', assy='CF', cut=1)])   # 1 of 2 cut
        with self.assertRaisesRegex(ValueError, 'backlog changed since this plan was built'):
            runner.accept_plan(self.cfg, c, self.c)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM open_demand WHERE plan_id='R_C'").fetchone()[0], 0)
        # built again from the backlog as it is now: accepted
        backlog.write_input(self.c, os.path.join(self.root, '90_Plans', 'C'), exclude_plan='R_C')
        self.assertTrue(runner.accept_check(self.cfg, c, self.c)['ok'])
        self.assertEqual(runner.accept_plan(self.cfg, c, self.c)['recorded'], 1)

    def test_week_sheet_the_build_read(self):
        # no sheet picked: the week is the sheet the scheduler took (sched_params.json); a demand file with no week sheet
        # (its name may stay the same every week) is never refused as "the same week", only by its backlog
        a, b = self.plan('A', True, 'RELEASE OK (8/8)', sheet=None), self.plan('B', True, 'RELEASE OK (8/8)', sheet=None)
        for n in ('A', 'B'):
            _w(os.path.join(self.root, '90_Plans', n, 'sched_params.json'), json.dumps(dict(weekly_sheet='WEEK-50')))
        runner.accept_plan(self.cfg, a, self.c)
        self.assertEqual(self.c.execute('SELECT DISTINCT source_plan FROM open_demand').fetchone()[0], 'WEEK.xlsx / WEEK-50')
        self.assertRegex(runner.accept_check(self.cfg, b, self.c)['reason'], 'same week plan')
        self.assertEqual(runner._accept_guards(*self._xl('B'), dict(nesting=True, mode='auto', demand='plan.xlsx')), ('plan.xlsx / WEEK-50', 'plan.xlsx / WEEK-50'))
        os.remove(os.path.join(self.root, '90_Plans', 'B', 'sched_params.json'))
        self.assertEqual(runner._accept_guards(*self._xl('B'), dict(nesting=True, mode='auto', demand='plan.xlsx')), ('plan.xlsx', None))
        self.assertRegex(runner.accept_check(self.cfg, b, self.c)['reason'], 'R_A was accepted after this plan read the backlog')

    def _xl(self, name):
        f = os.path.join(self.root, '90_Plans', name)
        return os.path.join(f, f'Cutting_Plan_TX_{name}_v1.xlsx'), f

    def test_unreadable_plan_is_a_reason(self):
        rel = self.plan('BAD', True, 'RELEASE OK (8/8)')
        _w(os.path.join(self.root, '90_Plans', 'BAD', 'app_run_params.json'), json.dumps(dict(demand='WEEK.xlsx', mode='auto', nesting=True)))
        self.assertRegex(runner.accept_check(self.cfg, rel, self.c)['reason'], 'cannot be read')

    def test_no_backlog_record_refused(self):
        rel = self.plan('OLD', True, 'RELEASE OK (8/8)')
        os.remove(os.path.join(self.root, '90_Plans', 'OLD', 'backlog_in.csv'))
        with self.assertRaisesRegex(ValueError, 'no record of the backlog'):
            runner.accept_plan(self.cfg, rel, self.c)


class NestAfterAccept(unittest.TestCase):
    """#429: Generate nesting on an accepted plan makes a new build linked to it (nest_of); its days and units are the plan's,
    its pieces cut ahead are recorded on the plan per day (the newest nesting of a day counts), its actual cuts are the plan's."""
    DAYS = [('Sat 12-Dec', '2026-12-12'), ('Sun 13-Dec', '2026-12-13')]

    def setUp(self):
        self.root = tempfile.mkdtemp(); self.cfg = dict(library_root=self.root)
        self.c = db.connect(':memory:'); db.migrate(self.c)
        self.runs = os.path.join(self.root, 'app_runs.csv')
        p = mock.patch.object(runner, 'RUNS_CSV', self.runs); p.start(); self.addCleanup(p.stop)
        self.pv = Accept.plan(self, 'PV', False, 'RELEASE OK (8/8)')
        runner.accept_plan(self.cfg, self.pv, self.c)

    def nest(self, name, days, pulled):
        """a done nesting of plan R_PV: its days and the pieces it pulled ahead (cut_day, pieces)"""
        rel = Accept.plan(self, name, True, 'RELEASE OK (8/8)')
        f = os.path.join(self.root, '90_Plans', name)
        _w(os.path.join(f, 'app_run_params.json'), json.dumps(dict(run_id=f'R_{name}', demand='WEEK.xlsx', mode='auto', nesting=True, sheet='WEEK-49',
                                                                   nest_of='R_PV', snapshot_from='90_Plans/PV')))
        _w(os.path.join(f, 'schedule_report.json'), json.dumps(dict(per_day=[dict(day=d, date=x) for d, x in self.DAYS], workshop_days=[d for d, x in self.DAYS if x in days])))
        _w(os.path.join(f, 'pulled_ahead.csv'), 'model,so,mo,assy,part_id,qty_cut_ahead,qty_needed,cut_day\n' +
           ''.join(f'M1,S1,MO1,CF,Plate,{n},8,{d}\n' for d, n in pulled))
        from core.common import append_row
        append_row(self.runs, runner.RUN_COLS, dict(run_id=f'R_{name}', nesting='yes', status='done', folder=f'90_Plans/{name}'))
        return rel

    def pieces(self):
        return [tuple(r) for r in self.c.execute('SELECT plan_id, part_id, qty_cut_ahead, qty_needed, cut_day, source FROM open_demand_pieces')]

    def test_nesting_day_by_day_records_its_pieces_on_the_plan(self):
        self.nest('N1', ['2026-12-12'], [('2026-12-12', 3)])
        self.assertEqual(runner.link_nests(self.cfg, 'R_PV', self.c), 1)
        self.assertEqual(self.pieces(), [('R_PV', 'Plate', 3, 8, '2026-12-12', 'nest R_N1')])
        self.nest('N2', ['2026-12-13'], [('2026-12-12', 9), ('2026-12-13', 2)])    # its 12-12 is not its own day: N1's counts
        runner.link_nests(self.cfg, 'R_PV', self.c)
        self.assertEqual(self.pieces(), [('R_PV', 'Plate', 5, 8, '2026-12-12', 'nest R_N1 R_N2')])
        self.nest('N3', ['2026-12-12', '2026-12-13'], [('2026-12-12', 1)])         # nested again, both days: the newest counts
        runner.link_nests(self.cfg, 'R_PV', self.c)
        self.assertEqual(self.pieces(), [('R_PV', 'Plate', 1, 8, '2026-12-12', 'nest R_N3')])

    def test_nesting_made_before_the_accept_is_linked_by_it(self):
        self.c.execute("DELETE FROM open_demand"); os.remove(os.path.join(self.root, '90_Plans', 'PV', runner.ACCEPTED_JSON))
        self.nest('N1', ['2026-12-12'], [('2026-12-12', 4)])
        self.assertEqual(runner.link_nests(self.cfg, 'R_PV', self.c), 0)            # not accepted: nothing
        self.assertEqual(runner.accept_plan(self.cfg, self.pv, self.c)['pieces'], 1)
        self.assertEqual(self.pieces()[0][2], 4)

    def test_the_nesting_answers_for_the_accepted_plan(self):
        rel = self.nest('N1', ['2026-12-12'], [])
        chk = runner.accept_check(self.cfg, rel, self.c)
        self.assertFalse(chk['ok']); self.assertIn('nesting of plan R_PV: accept that plan', chk['reason'])
        with self.assertRaisesRegex(ValueError, 'nesting of plan R_PV'):
            runner.accept_plan(self.cfg, rel, self.c)
        a = runner.plan_actuals(self.cfg, rel, self.c)                             # one record: the plan's actual cuts
        self.assertTrue(a['accepted']); self.assertEqual(a['plan_id'], 'R_PV')
        saved = runner.save_actuals(self.cfg, rel, [dict(model='M1', so='S1', mo='MO1', assy='CF', cut=2)], self.c, a['seen'])
        self.assertEqual(self.c.execute("SELECT plan_id, cut_units FROM open_demand").fetchall()[0][:], ('R_PV', 2))
        self.assertEqual((saved['updated'], saved['now']['rows'][0]['cut_units'], saved['now']['seen'] != a['seen']), (1, 2, True))
        with self.assertRaisesRegex(RuntimeError, 'another screen'):       # a second screen that read them before this save
            runner.save_actuals(self.cfg, rel, [dict(model='M1', so='S1', mo='MO1', assy='CF', cut=0)], self.c, a['seen'])
        self.assertEqual(self.c.execute("SELECT cut_units FROM open_demand").fetchone()[0], 2)

    def test_a_nesting_is_never_accepted_itself(self):
        # the plan is accepted, not its nesting, also while the plan is not accepted yet (later nestings link to the plan)
        self.c.execute("DELETE FROM open_demand"); os.remove(os.path.join(self.root, '90_Plans', 'PV', runner.ACCEPTED_JSON))
        rel = self.nest('N1', ['2026-12-12'], [])
        with self.assertRaisesRegex(ValueError, 'accept that plan'):
            runner.accept_plan(self.cfg, rel, self.c)

    def test_nothing_linked_or_nested_once_a_later_plan_took_the_backlog(self):
        self.nest('N1', ['2026-12-12'], [('2026-12-12', 3)]); runner.link_nests(self.cfg, 'R_PV', self.c)
        self.c.execute("UPDATE open_demand SET status='carried', carried_to_plan='R_NEXT' WHERE plan_id='R_PV'")
        self.nest('N2', ['2026-12-12'], [('2026-12-12', 9)])
        with self.assertRaisesRegex(ValueError, 'later plan already took'):
            runner.link_nests(self.cfg, 'R_PV', self.c)
        self.assertEqual(self.pieces(), [('R_PV', 'Plate', 3, 8, '2026-12-12', 'nest R_N1')])     # as they were
        with mock.patch.object(runner, '_built_params', return_value=dict(run_id='R_PV')), \
                self.assertRaisesRegex(ValueError, 'later plan already took'):
            runner.nest_existing(self.cfg, self.pv, db_conn=self.c)

    def test_the_build_links_a_done_nesting_once_its_row_says_done(self):
        src = inspect.getsource(runner.start)
        self.assertIn('link_nests(cfg, nest_of)', src); self.assertIn("nest_of=p['run_id']", inspect.getsource(runner.nest_existing))
        self.assertLess(src.index("dict(status=st"), src.index('link_nests(cfg, nest_of)'))   # nests_of reads done rows only


if __name__ == '__main__':
    unittest.main()
