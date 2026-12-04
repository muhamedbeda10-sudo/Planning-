"""spec #124 decision 18: with Production Control connected, an accepted plan's actual cuts are read live from its
machine records there (core/runner.pull_actuals, core/backlog.live_cuts) -- no Send, no typing."""
import os, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import backlog, db, main_app, runner


def _w(path, text):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


ROW = dict(model='M1', so='S1', mo='MO1', assy='TC', planned_units=4, due='2026-12-05', status='open', cut_source='assumed')


class LiveCuts(unittest.TestCase):
    def test_complete_units_go_to_the_rows_of_their_mo_and_assembly(self):
        rows = [ROW, dict(ROW, assy='TN', planned_units=3), dict(ROW, model='M2', so='S2', mo='MO2', assy='CF', planned_units=2),
                dict(ROW, assy='CB', status='carried')]                                 # a later plan took it: not given
        units = [dict(order='MO1', assy='TC', complete=3), dict(order='MO1', assy='TN', complete=9),
                 dict(order='MO9', assy='CF', complete=5)]                              # another MO's units count nowhere here
        got = {r['assy']: r['cut'] for r in backlog.live_cuts(rows, units)}
        self.assertEqual(got, {'TC': 3, 'TN': 3, 'CF': 0})                            # never past what a row planned

    def test_model_level_units_go_earliest_due_first(self):
        rows = [dict(ROW, so='S2', mo='', due='2026-12-09'), dict(ROW, so='S1', mo='', due='2026-12-03'), dict(ROW, so='S3', mo='', due=None)]
        cut = {r['so']: r['cut'] for r in backlog.live_cuts(rows, [dict(order='BOM:M1', assy='TC', complete=6)])}
        self.assertEqual(cut, {'S1': 4, 'S2': 2, 'S3': 0})


class Pull(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.folder = os.path.join(self.root, '90_Plans', 'TX_APP_1')
        os.makedirs(self.folder)
        _w(os.path.join(self.folder, 'demand_all.csv'), 'model,so,mo,assy,open_units,source,due,kind\n'
           'M1,S1,MO1,TN,4,weekly plan,2026-12-05,new\nM1,S1,MO1,TC,4,weekly plan,2026-12-05,new\n')
        _w(os.path.join(self.folder, 'Cutting_Plan_TX_A.xlsx'), '')
        self.dbp = os.path.join(self.root, 'atc.db')
        c = db.connect(self.dbp); db.migrate(c); backlog.record_plan(c, 'P1', self.folder); c.close()
        self.cfg = dict(library_root=self.root)
        self.env = mock.patch.dict(os.environ, {'ATC_DB_PATH': self.dbp, 'PLANNING_SHARED_KEY': 'k'})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def rows(self):
        c = db.connect(self.dbp)
        try:
            return {r['assy']: (r['cut_units'], r['open_units'], r['status'], r['actual_at'] is not None)
                    for r in c.execute('SELECT * FROM open_demand WHERE plan_id=?', ('P1',))}
        finally:
            c.close()

    def test_reads_the_machines_and_saves_the_cuts(self):
        units = dict(onMachines=True, units=[dict(order='MO1', assy='TN', planned=4, complete=4),
                                             dict(order='MO1', assy='TC', planned=4, complete=1)])
        with mock.patch.object(main_app, 'plan_units', return_value={'P1': units}) as pu:
            self.assertEqual(runner.pull_actuals(self.cfg), [dict(plan_id='P1', on_machines=True, updated=2)])
            pu.assert_called_once_with(['P1'])                                          # one call for every open plan
            self.assertEqual(runner.pull_actuals(self.cfg), [dict(plan_id='P1', on_machines=True, updated=0)])   # unchanged: nothing written
        self.assertEqual(self.rows(), {'TN': (4, 0, 'closed', True), 'TC': (1, 3, 'open', True)})
        # the floor moves on: the next read follows it (a minus too)
        units['units'][1]['complete'] = 3
        with mock.patch.object(main_app, 'plan_units', return_value={'P1': units}):
            runner.pull_actuals(self.cfg)
        self.assertEqual(self.rows()['TC'], (3, 1, 'open', True))

    def test_a_plan_not_on_the_machines_keeps_waiting(self):
        with mock.patch.object(main_app, 'plan_units', return_value={'P1': dict(onMachines=False, units=[])}):
            self.assertEqual(runner.pull_actuals(self.cfg), [dict(plan_id='P1', on_machines=False, updated=0)])
        self.assertEqual(self.rows()['TC'], (0, 4, 'open', False))

    def test_alone_reads_nothing(self):
        with mock.patch.dict(os.environ, {'PLANNING_SHARED_KEY': ''}), mock.patch.object(main_app, 'plan_units') as pu:
            self.assertIsNone(runner.pull_actuals(self.cfg))
            pu.assert_not_called()

    def test_a_screen_shows_why_it_could_not_read(self):
        with mock.patch.object(main_app, 'plan_units', side_effect=RuntimeError('Production Control not reachable')):
            self.assertEqual(runner.pull_actuals_quietly(self.cfg), 'Production Control not reachable')
            with self.assertRaises(RuntimeError):
                runner.pull_actuals(self.cfg)


class BuildWaits(unittest.TestCase):
    def start(self):
        return runner.start(dict(library_root=tempfile.mkdtemp()), 'd.xlsx', 'auto', 0, '2026-12-07', [], False)

    def test_connected_the_build_waits_for_the_plan_on_the_machines(self):
        with mock.patch.object(runner, 'reap_excel'), mock.patch.object(runner, 'pull_actuals', return_value=[]), \
                mock.patch.object(runner, 'pending_actuals', return_value=[dict(plan_id='P1')]):
            with self.assertRaisesRegex(ValueError, 'onto the machines in Production Control'):
                self.start()

    def test_connected_but_not_answering_the_build_waits(self):
        with mock.patch.object(runner, 'reap_excel'), mock.patch.object(runner, 'pull_actuals', side_effect=RuntimeError('Production Control not reachable')):
            with self.assertRaisesRegex(ValueError, 'not reachable.*plan waits'):
                self.start()

    def test_alone_it_asks_to_type_the_cuts(self):
        with mock.patch.object(runner, 'reap_excel'), mock.patch.object(runner, 'pull_actuals', return_value=None), \
                mock.patch.object(runner, 'pending_actuals', return_value=[dict(plan_id='P1')]):
            with self.assertRaisesRegex(ValueError, 'Enter the actual cuts'):
                self.start()


if __name__ == '__main__':
    unittest.main()
