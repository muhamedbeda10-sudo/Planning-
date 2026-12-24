"""D223: an accepted plan is not deleted. Seen 24-12: deleted before its actual cuts were in, it held every later build
('Enter the actual cuts of the accepted plan ... first') and the page to enter them was gone with it."""
import json, os, sys, tempfile, threading, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import backlog, db, runner, trash
from core.common import append_row, read_csv, update_row


def _w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='') as f: f.write(text)


class DeleteAccepted(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.root = d.name; self.cfg = dict(library_root=d.name)
        p = mock.patch.object(runner, 'RUNS_CSV', os.path.join(d.name, 'app_runs.csv')); p.start(); self.addCleanup(p.stop)
        self.c = db.connect(':memory:'); self.addCleanup(self.c.close); db.migrate(self.c)

    def plan(self, name, **params):
        f = os.path.join(self.root, '90_Plans', name); rel = f'90_Plans/{name}/Cutting_Plan_TX_{name}_v1.xlsx'
        _w(os.path.join(f, 'backlog_in.csv'), 'model,so,mo,assy,open_units,source,due,kind\n')
        _w(os.path.join(self.root, rel), 'x')
        _w(os.path.join(f, f'{name}_v1_release_check.txt'), 'RELEASE OK (13/13)\n')
        _w(os.path.join(f, 'demand_all.csv'), 'model,so,mo,assy,open_units,source,due,kind\nM1,S1,MO1,CF,2,weekly plan,2026-12-05,new\n')
        _w(os.path.join(f, 'app_run_params.json'), json.dumps(dict(run_id=f'R_{name}', demand='WEEK.xlsx', mode='auto', sheet=f'WEEK-{name}', **params)))
        append_row(runner.RUNS_CSV, runner.RUN_COLS, dict(run_id=f'R_{name}', folder=f'90_Plans/{name}', status='done', excel=rel))
        return rel

    def there(self, rel): return os.path.exists(os.path.join(self.root, rel))

    def cut(self, name, n):
        backlog.set_actuals(self.c, f'R_{name}', [dict(model='M1', so='S1', mo='MO1', assy='CF', cut=n)])

    def test_refused_and_nothing_moves(self):
        rel = self.plan('A'); runner.accept_plan(self.cfg, rel, self.c)
        for go in (lambda: trash.delete_plan(self.cfg, rel, self.c), lambda: trash.delete_run(self.cfg, 'R_A', self.c)):
            with self.assertRaisesRegex(RuntimeError, 'accepted, so it cannot be deleted.*Actual cuts'): go()
        self.assertTrue(self.there(rel)); self.assertFalse(self.there('98_Backup'))
        self.assertEqual(read_csv(runner.RUNS_CSV)[1][0]['status'], 'done')
        # the way on works: the reason names the plan whose Actual cuts open, and they are entered
        for ck in (trash.delete_check(self.cfg, self.c, rel=rel), trash.delete_check(self.cfg, self.c, run_id='R_A')):
            self.assertFalse(ck['ok']); self.assertEqual(ck['actuals'], rel)
        self.assertTrue(runner.plan_actuals(self.cfg, ck['actuals'], self.c)['accepted'])
        self.cut('A', 1); self.assertEqual(backlog.pending_actuals(self.c), [])

    def test_refused_after_its_actual_cuts_too(self):
        rel = self.plan('A'); runner.accept_plan(self.cfg, rel, self.c); self.cut('A', 2)
        with self.assertRaisesRegex(RuntimeError, 'what the next plans are built from'): trash.delete_plan(self.cfg, rel, self.c)
        self.assertTrue(self.there(rel))

    def test_known_as_accepted_without_its_builds_row_or_its_params(self):
        rel = self.plan('A'); runner.accept_plan(self.cfg, rel, self.c)
        params = os.path.join(self.root, '90_Plans', 'A', 'app_run_params.json'); os.remove(params)
        with self.assertRaises(RuntimeError): trash.delete_plan(self.cfg, rel, self.c)
        _w(params, json.dumps(dict(run_id='R_A'))); os.remove(runner.RUNS_CSV)
        with self.assertRaises(RuntimeError): trash.delete_plan(self.cfg, rel, self.c)

    def test_a_plan_that_is_not_accepted_goes_as_before(self):
        a, b = self.plan('A'), self.plan('B'); runner.accept_plan(self.cfg, a, self.c)
        self.assertEqual(trash.delete_check(self.cfg, self.c, rel=b), dict(ok=True, reason=None, actuals=None))
        r = trash.delete_plan(self.cfg, b, self.c)
        self.assertTrue(r['whole_folder']); self.assertFalse(self.there(b)); self.assertTrue(self.there(a))

    def test_the_nesting_of_an_accepted_plan_stays_with_it(self):
        a = self.plan('A'); n, n2 = (self.plan(x, nest_of='R_A', snapshot_from='90_Plans/A') for x in ('N', 'N2')); f = self.plan('F', nest_of='R_A')
        days = lambda x, *ds: _w(os.path.join(self.root, '90_Plans', x, 'schedule_report.json'), json.dumps(dict(per_day=[dict(day=d, date=d) for d in ds])))
        days('N', '2026-12-05', '2026-12-06'); days('N2', '2026-12-06')
        for i, st in (('R_N', 'done'), ('R_N2', 'done'), ('R_F', 'release_failed')): update_row(runner.RUNS_CSV, runner.RUN_COLS, 'run_id', i, dict(nesting='yes', status=st))
        self.assertTrue(trash.delete_check(self.cfg, self.c, rel=n)['ok'])           # its plan is not accepted yet
        runner.accept_plan(self.cfg, a, self.c)
        for go in (lambda: trash.delete_plan(self.cfg, n, self.c), lambda: trash.delete_run(self.cfg, 'R_N', self.c)):
            with self.assertRaisesRegex(RuntimeError, 'the nesting of an accepted plan'): go()
        for ck in (trash.delete_check(self.cfg, self.c, rel=n), trash.delete_check(self.cfg, self.c, run_id='R_N')):
            self.assertEqual((ck['ok'], ck['actuals']), (False, a))
        self.assertTrue(self.there(n)); self.assertEqual(len(runner.nests_of(self.cfg, 'R_A')), 2)
        trash.delete_run(self.cfg, 'R_F', self.c)                                     # one that failed is not linked to the plan
        self.assertFalse(self.there(f))
        # a newer nesting made every day of it: it counts nothing any more, the newer one does
        days('N2', '2026-12-05', '2026-12-06'); trash.delete_plan(self.cfg, n, self.c); self.assertFalse(self.there(n))
        with self.assertRaises(RuntimeError): trash.delete_plan(self.cfg, n2, self.c)

    def test_a_plan_whose_excel_was_moved_away_keeps_its_folder(self):
        rel = self.plan('A'); os.remove(os.path.join(self.root, rel))       # no link, but its days still count for the next build
        self.assertIsNone(runner.excel_of_run(self.cfg, 'R_A'))
        self.assertTrue(os.path.samefile(runner._folder_of_run(self.cfg, 'R_A'), os.path.join(self.root, '90_Plans', 'A')))

    def test_a_delete_waits_for_an_accept_that_runs(self):
        rel = self.plan('A'); done = []

        def go():
            try: trash.delete_plan(self.cfg, rel)
            finally: done.append(1)
        t = threading.Thread(target=go, daemon=True)
        with runner._ACCEPT_LOCK:
            t.start(); t.join(0.3); self.assertEqual((done, self.there(rel)), ([], True))
        t.join(10); self.assertFalse(self.there(rel))

    def test_one_deleted_before_this_rule_says_where_it_is(self):
        rel = self.plan('A'); trash.delete_plan(self.cfg, rel, self.c)
        self.assertIsNone(runner.excel_of_run(self.cfg, 'R_A'))                  # no link to a page that is gone
        to = trash.deleted_to(self.cfg, self.c, 'R_A')
        self.assertTrue(to.startswith('98_Backup/') and self.there(to)); self.assertIsNone(trash.deleted_to(self.cfg, self.c, 'R_X'))
        os.rename(os.path.join(self.root, to), os.path.join(self.root, '90_Plans', 'A'))      # put back by hand
        self.assertEqual(runner.excel_of_run(self.cfg, 'R_A'), rel); self.assertIsNone(trash.deleted_to(self.cfg, self.c, 'R_A'))

    def test_outside_the_plans_folder(self):
        with self.assertRaises(FileNotFoundError): trash.delete_check(self.cfg, self.c, rel='../x/Cutting_Plan_x.xlsx')


if __name__ == '__main__':
    unittest.main()
