"""ADR 0072 (#518) a re-plan of an accepted plan: the plan keeps the day being cut (its frozen day) and every day before
it; the re-plan takes the units it has not cut and does not keep. Store + runner, with the engine's own reading of the
files the store writes (open_demand.backlog) in place of a build:
  frozen day     the plan's first day still to come; its units less what was cut beyond the days before it
  rows           every row of the plan as kind 'replan <plan>' with the units the re-plan takes (0 = none)
  pieces         the papers' pieces with the units that take them first / the frozen day's units; the pieces a nesting of
                 the kept days pulls ahead for the re-plan's units; a nesting made before ADR 0072 refuses the re-plan
  accept         one transaction: the plan's rows carried (the frozen day's units stay), plan_replans, its recorded pulled
                 pieces cut down to its kept days; the same-week refusal does not count the plan it re-plans
  after          the plan keeps its frozen day until it is over; a re-plan of the re-plan reads both as one plan
  machines       a re-plan not yet on the machines reads its cuts through the plan it re-planned
  what moved     the re-plan's days against the plan's days after the frozen one"""
import datetime as dt, json, os, sys, tempfile, unittest
from unittest import mock
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP); sys.path.insert(0, os.path.join(APP, 'engine', 'scheduler'))
from core import backlog, db, runner
from core.common import append_row, read_csv
import open_demand as OD

SUN, MON = dt.date(2026, 12, 13), dt.date(2026, 12, 14)
LINES = dict(M1=('S1', 'MO1', 'CF'), M2=('S2', 'MO2', 'TN'), M3=('S3', 'MO3', 'CB'), M4=('S4', 'MO4', 'TC'), M5=('S5', 'MO5', 'CF'))
# the accepted plan: units per line, and its workshop days (M1 has one unit past the week)
PLAN = dict(M1=10, M2=4, M3=3, M4=2, M5=1)
DAYS = [('2026-12-12', dict(M1=4, M5=1)), ('2026-12-13', dict(M1=2, M2=1, M4=2)), ('2026-12-14', dict(M1=3, M2=3, M3=3))]


def _w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


def _line(m):
    return f'{m},{",".join(LINES[m])}'


class Replan(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(); self.cfg = dict(library_root=self.root)
        self.c = db.connect(':memory:'); db.migrate(self.c)
        self.runs = os.path.join(self.root, 'app_runs.csv')
        p = mock.patch.object(runner, 'RUNS_CSV', self.runs); p.start(); self.addCleanup(p.stop)
        self.a = self.plan('A', PLAN, DAYS)
        runner.accept_plan(self.cfg, self.a, self.c)
        self.cut(M1=3, M5=1)                        # Saturday: 3 of M1's 4 units, M5 whole

    def folder(self, name):
        return os.path.join(self.root, '90_Plans', name)

    def plan(self, name, units, days=(), method=runner.FIT_METHOD, as_of='2026-12-12', overflow=None, week='WEEK-50', **more):
        """a released plan folder as a build leaves it: demand_all.csv (units = {model: n} or the rows themselves), its
        workshop days, the units past its week"""
        f = self.folder(name)
        rows = units if isinstance(units, list) else [f'{_line(m)},{n},weekly plan,2026-12-12,day' for m, n in units.items()]
        _w(os.path.join(f, 'demand_all.csv'), 'model,so,mo,assy,open_units,source,due,kind\n' + ''.join(r + '\n' for r in rows))
        _w(os.path.join(f, 'demand_days.csv'), 'day,date,model,so,mo,assy,units\n' + ''.join(f'{d[5:]},{d},{_line(m)},{n}\n' for d, us in days for m, n in us.items()))
        _w(os.path.join(f, 'overflow.csv'), 'model,so,mo,assy,demand,units\n' + ''.join(f'{_line(m)},day,{n}\n' for m, n in (overflow or {}).items()))
        if not os.path.exists(os.path.join(f, 'backlog_in.csv')):
            _w(os.path.join(f, 'backlog_in.csv'), 'model,so,mo,assy,open_units,source,due,kind\n')
            _w(os.path.join(f, 'backlog_pieces_in.csv'), 'model,so,mo,assy,part_id,qty_cut_ahead,source_plan\n')
        _w(os.path.join(f, f'Cutting_Plan_TX_{name}_v1.xlsx'), 'x')
        _w(os.path.join(f, f'{name}_v1_release_check.txt'), 'RELEASE OK (13/13)\n')
        _w(os.path.join(f, 'app_run_params.json'), json.dumps(dict(run_id=f'R_{name}', demand='WEEK.xlsx', mode='auto', nesting=False, sheet=week,
                                                                   plan_method=method, backlog_as_of=as_of, start_date=as_of, **more)))
        return f'90_Plans/{name}/Cutting_Plan_TX_{name}_v1.xlsx'

    def cut(self, plan='R_A', **cuts):
        rows = [dict(r) for r in self.c.execute('SELECT model, so, mo, assy, cut_units FROM open_demand WHERE plan_id=?', (plan,))]
        backlog.set_actuals(self.c, plan, [dict(model=r['model'], so=r['so'], mo=r['mo'], assy=r['assy'], cut=cuts.get(r['model'], r['cut_units'])) for r in rows])

    def nest(self, name, days, pulled, cols='model,so,mo,assy,part_id,qty_cut_ahead,qty_needed,cut_day,from_day'):
        """a done nesting of plan A: the days it made and its pulled_ahead.csv rows"""
        f = self.folder(name)
        _w(os.path.join(f, 'app_run_params.json'), json.dumps(dict(run_id=f'R_{name}', nesting=True, nest_of='R_A', snapshot_from='90_Plans/A')))
        _w(os.path.join(f, 'schedule_report.json'), json.dumps(dict(per_day=[dict(day=d[5:], date=d) for d, _ in DAYS], workshop_days=[d[5:] for d in days])))
        _w(os.path.join(f, 'pulled_ahead.csv'), cols + '\n' + ''.join(r + '\n' for r in pulled))
        append_row(self.runs, runner.RUN_COLS, dict(run_id=f'R_{name}', nesting='yes', status='done', folder=f'90_Plans/{name}'))

    def replan(self, name='B', of='A', today=SUN, days=None, wbk=None):
        """the re-plan of plan `of` built on `today`: the store writes its backlog files, the engine cuts the workbook
        (the accepted plan's own lines, each dated twice) down to them -> (the plan's path, the engine's info)"""
        chk = runner.replan_check(self.cfg, f'90_Plans/{of}/Cutting_Plan_TX_{of}_v1.xlsx', self.c, today)
        self.assertTrue(chk['ok'], chk)
        rp = dict(of=chk['plan'], frozen=chk['frozen_day'])
        f = self.folder(name); os.makedirs(f)
        backlog.write_input(self.c, f, future=runner.futures(self.cfg, self.c, today, rp), replan=runner._replan_ctx(self.cfg, self.c, rp))
        due = lambda i: dt.date(2026, 12, 12) + dt.timedelta(days=i)
        wbk = wbk or [dict(model=m, so=LINES[m][0], mo=LINES[m][1], open={LINES[m][2]: n}, due_given=due(i), kind='day', src='weekly', row=1)
                      for m, total in PLAN.items() for i, n in enumerate((total - total // 2, total // 2)) if n]
        orders, _, info = OD.backlog(f, wbk, dt.date.fromisoformat(chk['first_day']))
        rows = [f'{o["model"]},{o["so"]},{o["mo"]},{a},{n},{o["src"]},{o["due_given"]},{o["kind"]}' for o in orders for a, n in o['open'].items()]
        rel = self.plan(name, rows, days or [], as_of=today.isoformat(), replan=rp)
        return rel, info

    def rows(self, plan):
        q = 'SELECT model, planned_units, cut_units, open_units, carried_units, status, carried_to_plan FROM open_demand WHERE plan_id=? ORDER BY model'
        return [tuple(r) for r in self.c.execute(q, (plan,))]

    # ---------------- the frozen day and the rows a re-plan reads
    def test_the_frozen_day_is_the_first_day_still_to_come(self):
        f = self.folder('A')
        self.assertEqual(backlog.frozen_day(f, SUN), SUN)
        self.assertEqual(backlog.frozen_day(f, dt.date(2026, 12, 11)), dt.date(2026, 12, 12))
        self.assertIsNone(backlog.frozen_day(f, dt.date(2026, 12, 15)))
        chk = runner.replan_check(self.cfg, self.a, self.c, SUN)
        self.assertEqual(chk, dict(ok=True, reason=None, offer=True, plan='R_A', frozen_day='2026-12-13', first_day='2026-12-14',
                                   units={'CF': 5, 'TC': 0, 'TN': 3, 'CB': 3}))
        # Thursday's frozen day: the re-plan starts on Saturday (Friday off)
        self.assertEqual(runner.replan_check(self.cfg, self.plan('T', dict(M1=2), [('2026-12-17', dict(M1=2))]), self.c, SUN)['reason'],
                         'Only an accepted plan is planned again: accept it first')
        self.assertEqual(runner.work_days(dt.date(2026, 12, 18), 1)[0], dt.date(2026, 12, 19))

    def test_the_frozen_days_units_fill_after_the_days_before_it(self):
        f = self.folder('A'); units = lambda: backlog.frozen_units(self.c, 'R_A', f, SUN)
        m1 = ('M1',) + LINES['M1']
        self.assertEqual(units()[m1], 2)                     # Saturday owes a unit: none of Sunday's is cut
        self.cut(M1=4); self.assertEqual(units()[m1], 2)
        self.cut(M1=5); self.assertEqual(units()[m1], 1)     # Sunday cut in part: the re-plan's units stay the same
        self.assertEqual(sum(b['open_units'] for b in backlog.open_rows(self.c, None, {'R_A': units()}) if b['model'] == 'M1'), 4)
        self.cut(M1=6); self.assertNotIn(m1, units())
        self.assertEqual(sum(b['open_units'] for b in backlog.open_rows(self.c, None, {'R_A': units()}) if b['model'] == 'M1'), 4)

    def test_the_replan_reads_every_row_of_the_plan(self):
        rel, info = self.replan()
        got = [(r['model'], r['open_units'], r['kind']) for r in read_csv(os.path.join(self.folder('B'), 'backlog_in.csv'))[1]]
        self.assertEqual(sorted(got), [('M1', '5', 'replan R_A'), ('M2', '3', 'replan R_A'), ('M3', '3', 'replan R_A'),
                                       ('M4', '0', 'replan R_A'), ('M5', '0', 'replan R_A')])
        # the engine: M1's earliest units go first (5 + 5 listed, 5 taken), M4 (kept) and M5 (cut) are left out
        plan = {(r['model'], r['due']): int(r['open_units']) for r in read_csv(os.path.join(self.folder('B'), 'demand_all.csv'))[1]}
        self.assertEqual(plan, {('M1', '2026-12-13'): 5, ('M2', '2026-12-12'): 1, ('M2', '2026-12-13'): 2, ('M3', '2026-12-12'): 2, ('M3', '2026-12-13'): 1})
        self.assertEqual(info['replan']['cut_down_units'], {'CF': 6, 'TC': 2, 'TN': 1, 'CB': 0})
        self.assertEqual(info['conflicts'], 0)

    def test_refusals(self):
        check = lambda rel, today=SUN: runner.replan_check(self.cfg, rel, self.c, today)['reason']
        other = self.plan('O', dict(M1=1), [('2026-12-14', dict(M1=1))], method='by_model', week='WEEK-51')
        backlog.record_plan(self.c, 'R_O', self.folder('O'))
        self.assertEqual(check(other), 'Only a plan of the method Fit the nesting is planned again')
        self.assertEqual(check(self.a, dt.date(2026, 12, 15)), 'This plan has no day still to come: build a new plan')
        self.c.execute("UPDATE open_demand SET carried_to_plan='R_X' WHERE plan_id='R_A' AND model='M3'")
        self.assertEqual(check(self.a), 'A later plan already took units of this plan: re-plan that one')
        with self.assertRaisesRegex(ValueError, 'later plan already took'):
            runner.replan_plan(self.cfg, self.a, self.c)

    def test_nothing_left_to_plan_again_is_refused(self):
        self.cut(M1=10, M2=4, M3=3, M4=2)
        f = self.folder('Z'); os.makedirs(f); rp = dict(of='R_A', frozen='2026-12-13')
        with self.assertRaisesRegex(ValueError, 'Nothing is left to plan again'):
            backlog.write_input(self.c, f, future=runner.futures(self.cfg, self.c, SUN, rp), replan=runner._replan_ctx(self.cfg, self.c, rp))
        self.assertEqual(os.listdir(f), [])

    # ---------------- the pieces
    def pieces(self, folder='B'):
        return [tuple(r.get(c) or '' for c in ('model', 'part_id', 'qty_cut_ahead', 'units_first', 'units_held', 'qty_sure'))
                for r in read_csv(os.path.join(self.folder(folder), 'backlog_pieces_in.csv'))[1]]

    def test_a_nesting_made_before_the_pieces_named_their_day_refuses_the_replan(self):
        self.nest('N', ['2026-12-12'], [f'{_line("M2")},Lid,2,8,2026-12-12'], cols='model,so,mo,assy,part_id,qty_cut_ahead,qty_needed,cut_day')
        with self.assertRaisesRegex(ValueError, 'nesting R_N of 2026-12-12 was made before'):
            runner._replan_ctx(self.cfg, self.c, dict(of='R_A', frozen='2026-12-13'))

    # ---------------- accept
    def test_accept_settles_the_two_plans_in_one_transaction(self):
        self.nest('N', ['2026-12-12', '2026-12-13', '2026-12-14'], [f'{_line("M2")},Lid,2,8,2026-12-13,2026-12-14', f'{_line("M1")},Rib,3,20,2026-12-12,2026-12-13',
                                                                  f'{_line("M3")},Foot,4,6,2026-12-14,2026-12-15'])
        runner.link_nests(self.cfg, 'R_A', self.c)
        self.assertEqual(self.c.execute('SELECT SUM(qty_cut_ahead) FROM open_demand_pieces').fetchone()[0], 9)
        self.cut(M1=4)                                       # Saturday is cut whole
        rel, _ = self.replan(days=[('2026-12-14', dict(M1=4, M2=3, M3=3))])
        self.assertEqual(runner.accept_check(self.cfg, rel, self.c), dict(ok=True, reason=None))       # the same week, on purpose
        self.cut(M1=5)                                       # the frozen day is cut in part meanwhile: still accepted
        res = runner.accept_plan(self.cfg, rel, self.c)
        self.assertEqual((res['recorded'], res['carried'], res['workbook'], res['conflicts']), (3, 3, 0, 0))
        self.assertEqual(self.rows('R_A'), [('M1', 10, 5, 1, 4, 'open', 'R_B'),      # one unit of the frozen day left
                                            ('M2', 4, 0, 1, 3, 'open', 'R_B'), ('M3', 3, 0, 3, 0, 'carried', 'R_B'),
                                            ('M4', 2, 0, 2, 0, 'open', None), ('M5', 1, 1, 0, 0, 'closed', None)])
        self.assertEqual([r[:2] for r in self.rows('R_B')], [('M1', 4), ('M2', 3), ('M3', 3)])
        self.assertEqual(self.c.execute('SELECT plan_id, replaced_by, kept_until FROM plan_replans').fetchone()[:], ('R_A', 'R_B', '2026-12-13'))
        # of the plan's recorded pulled pieces only those cut and owed on its kept days stay
        self.assertEqual([tuple(r) for r in self.c.execute('SELECT model, part_id, qty_cut_ahead FROM open_demand_pieces')], [('M1', 'Rib', 3)])
        with self.assertRaises(RuntimeError):
            runner.accept_plan(self.cfg, rel, self.c)

    def test_accept_is_refused_when_the_units_it_took_changed(self):
        rel, _ = self.replan()
        self.cut(M1=4)                                       # a unit owed from Saturday is cut after the build
        chk = runner.accept_check(self.cfg, rel, self.c)
        self.assertFalse(chk['ok']); self.assertIn('backlog changed since this plan was built', chk['reason'])
        with self.assertRaisesRegex(ValueError, 'backlog changed'):
            runner.accept_plan(self.cfg, rel, self.c)
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM plan_replans').fetchone()[0], 0)

    def test_another_plans_open_units_on_a_line_are_planned_after_the_plans_own(self):
        self.plan('9', dict(M2=2), [('2026-12-06', dict(M2=2))], method='by_model', week='WEEK-49', as_of='2026-12-05')
        backlog.record_plan(self.c, 'R_9', self.folder('9')); self.cut('R_9')         # an older plan left 2 units of M2 open
        wbk = [dict(model=m, so=LINES[m][0], mo=LINES[m][1], open={LINES[m][2]: n}, due_given=dt.date(2026, 12, 12), kind='day', src='weekly', row=1)
               for m, n in dict(PLAN, M2=6).items()]
        rel, info = self.replan(days=[('2026-12-14', dict(M1=5, M2=5, M3=3))], wbk=wbk)
        plan = {r['model']: int(r['open_units']) for r in read_csv(os.path.join(self.folder('B'), 'demand_all.csv'))[1]}
        self.assertEqual((plan['M2'], info['conflicts']), (5, 0))                      # 3 of the plan + the older plan's 2: none cut down
        res = runner.accept_plan(self.cfg, rel, self.c)
        self.assertEqual((res['carried'], res['workbook'], res['conflicts']), (3, 1, 0))
        self.assertEqual(self.rows('R_A')[1], ('M2', 4, 0, 1, 3, 'open', 'R_B'))      # the frozen day's unit stays
        self.assertEqual([tuple(r) for r in self.c.execute("SELECT status, cut_source FROM open_demand WHERE plan_id='R_9'")], [('closed', 'workbook')])

    def test_another_plan_of_the_week_is_still_refused(self):
        rel, _ = self.replan()
        runner.accept_plan(self.cfg, rel, self.c)
        second = self.plan('S', dict(M1=1))
        self.assertIn('R_A, R_B of the same week plan', runner.accept_check(self.cfg, second, self.c)['reason'])

    # ---------------- after the accept
    def test_the_plan_keeps_its_frozen_day_until_it_is_over(self):
        rel, _ = self.replan(days=[('2026-12-14', dict(M1=5, M2=3, M3=3))])
        runner.accept_plan(self.cfg, rel, self.c)
        self.assertEqual(runner.replan_check(self.cfg, self.a, self.c, SUN)['reason'], 'Plan R_B already planned this plan again: re-plan that one')
        m1, m4 = ('M1',) + LINES['M1'], ('M4',) + LINES['M4']
        fut = runner.futures(self.cfg, self.c, SUN)
        self.assertEqual((fut['R_A'][m1], fut['R_A'][m4]), (2, 2))                     # Sunday's units, not Monday's
        self.assertEqual({b['plan_id'] for b in backlog.open_rows(self.c, None, fut)}, set())
        fut = runner.futures(self.cfg, self.c, MON)
        self.assertNotIn('R_A', fut)                                                    # Monday is the re-plan's
        self.assertEqual(sorted((b['plan_id'], b['model'], b['open_units']) for b in backlog.open_rows(self.c, None, fut) if b['plan_id'] == 'R_A'),
                         [('R_A', 'M1', 2), ('R_A', 'M2', 1), ('R_A', 'M4', 2)])        # what Sunday did not cut is backlog

    def test_a_replan_of_the_replan_reads_both_plans_as_one(self):
        rel, _ = self.replan(days=[('2026-12-14', dict(M1=3, M2=3, M3=3)), ('2026-12-15', dict(M1=2))])
        runner.accept_plan(self.cfg, rel, self.c)
        self.cut('R_B')                                      # its cuts are read: nothing cut yet
        tue = dt.date(2026, 12, 15)
        chk = runner.replan_check(self.cfg, rel, self.c, tue)                           # Monday went by with nothing cut
        self.assertEqual((chk['frozen_day'], chk['first_day']), ('2026-12-15', '2026-12-16'))
        self.assertEqual(chk['units'], {'CF': 5, 'TC': 2, 'TN': 4, 'CB': 3})          # B's Monday + what A's Sunday left
        rel2, info = self.replan('C', 'B', tue)
        got = sorted((r['model'], r['open_units'], r['kind']) for r in read_csv(os.path.join(self.folder('C'), 'backlog_in.csv'))[1])
        self.assertEqual(got, [('M1', '2', 'replan R_A'), ('M1', '3', 'replan R_B'), ('M2', '1', 'replan R_A'), ('M2', '3', 'replan R_B'),
                               ('M3', '0', 'replan R_A'), ('M3', '3', 'replan R_B'), ('M4', '2', 'replan R_A'), ('M5', '0', 'replan R_A')])
        self.assertEqual(runner.accept_check(self.cfg, rel2, self.c), dict(ok=True, reason=None))
        res = runner.accept_plan(self.cfg, rel2, self.c)
        self.assertEqual(res['recorded'], 4)
        self.assertEqual(self.rows('R_B'), [('M1', 5, 0, 2, 3, 'open', 'R_C'), ('M2', 3, 0, 3, 0, 'carried', 'R_C'), ('M3', 3, 0, 3, 0, 'carried', 'R_C')])
        self.assertEqual([r[5:] for r in self.rows('R_A')[:2]], [('carried', 'R_C'), ('carried', 'R_C')])
        self.assertEqual(backlog.replan_chain(self.c, 'R_C'), ['R_C', 'R_B', 'R_A'])

    # ---------------- what moved
    def test_what_moved_against_the_plans_days_after_the_frozen_one(self):
        rel, _ = self.replan(days=[('2026-12-14', dict(M1=4, M3=3)), ('2026-12-15', dict(M1=1, M2=3))])
        _w(os.path.join(self.folder('A'), 'overflow.csv'), f'model,so,mo,assy,demand,units\n{_line("M1")},day,1\n')
        got = runner.plan_replan(self.cfg, rel, self.c)
        self.assertEqual((got['ok'], got['offer'], got['reason']), (False, False, 'Only an accepted plan is planned again: accept it first'))
        mv = got['of'].pop('moved')
        self.assertEqual(got['of'], dict(plan='R_A', path=self.a, frozen_day='2026-12-13', first_day='2026-12-13'))
        self.assertEqual([(d['date'], d['before']['CF'], d['after']['CF'], d['before']['TN'], d['after']['TN']) for d in mv['days']],
                         [('2026-12-14', 3, 4, 3, 0), ('2026-12-15', 0, 1, 0, 3), ('', 1, 0, 0, 0)])
        # M1 has a unit more (not cut on Saturday) and still ends sooner than past the week: the end is counted on its own
        # and the line that ends later is listed first
        self.assertEqual([(x['model'], x['units_before'], x['units_after'], x['change'], x['ends']) for x in mv['lines']],
                         [('M2', 3, 3, 'later', 'later'), ('M1', 4, 5, 'more', 'sooner')])
        self.assertEqual(mv['lines'][1]['after'], [dict(date='2026-12-14', day='14-Dec Mon', units=4), dict(date='2026-12-15', day='15-Dec Tue', units=1)])
        self.assertEqual(mv['lines'][1]['before'][-1], dict(date='', day='Past the week', units=1))
        self.assertEqual(mv['totals'], dict(lines=2, sooner=1, later=1, more_units=1, fewer_units=0))
        # the re-plan's nesting made for one of its days holds that day alone: what moved is still the re-plan's
        n = self.folder('BN')
        _w(os.path.join(n, 'app_run_params.json'), json.dumps(dict(run_id='R_BN', nesting=True, nest_of='R_B', snapshot_from='90_Plans/B', start_date='2026-12-13',
                                                                   plan_method=runner.FIT_METHOD, replan=dict(of='R_A', frozen='2026-12-13'))))
        _w(os.path.join(n, 'demand_days.csv'), f'day,date,model,so,mo,assy,units\n12-14,2026-12-14,{_line("M1")},4\n')
        _w(os.path.join(n, 'overflow.csv'), f'model,so,mo,assy,demand,units\n{_line("M1")},day,1\n{_line("M2")},day,3\n')
        _w(os.path.join(n, 'Cutting_Plan_TX_BN_v1.xlsx'), 'x')
        self.assertEqual(runner.plan_replan(self.cfg, '90_Plans/BN/Cutting_Plan_TX_BN_v1.xlsx', self.c)['of']['moved'], mv)
        # the accepted plan's side: it can be planned again; once the re-plan is accepted it points to it
        mine = runner.plan_replan(self.cfg, self.a, self.c, SUN)
        self.assertEqual((mine['offer'], mine['ok'], mine['of']), (True, True, None))
        runner.accept_plan(self.cfg, rel, self.c)
        mine = runner.plan_replan(self.cfg, self.a, self.c, SUN)
        self.assertEqual((mine['ok'], mine['replaced_by'], mine['replaced_by_path'], mine['kept_until']), (False, 'R_B', rel, '2026-12-13'))
        again = runner.plan_replan(self.cfg, rel, self.c, SUN)                # the accepted re-plan can be planned again itself
        self.assertEqual((again['offer'], again['of']['plan']), (True, 'R_A'))
        self.assertEqual(runner.plan_actuals(self.cfg, rel, self.c)['replan'], dict(of='R_A', kept_until='2026-12-13'))
        self.assertNotIn('replan', runner.plan_actuals(self.cfg, self.a, self.c))


if __name__ == '__main__':
    unittest.main()
