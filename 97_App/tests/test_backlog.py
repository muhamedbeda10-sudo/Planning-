"""core/backlog.py: rolling carry-over on a synthetic plan folder (in-memory database)."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'engine', 'scheduler'))      # open_demand (D185 test)
from core import backlog, db


def _w(path, text):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


class Backlog(unittest.TestCase):
    def setUp(self):
        self.c = db.connect(':memory:'); db.migrate(self.c)
        self.d = tempfile.mkdtemp()
        _w(os.path.join(self.d, 'demand_all.csv'), 'model,so,mo,assy,open_units,source,due,kind\n'
           'M1,S1,MO1,TN,4,weekly plan,2026-12-05,new\nM1,S1,MO1,TC,4,weekly plan,2026-12-05,new\n'
           'M2,S2,MO2,CF,3,weekly plan,2026-12-07,new\nM2,S2,MO2,XX,9,weekly plan,2026-12-07,new\n')
        _w(os.path.join(self.d, 'demand_days.csv'), 'day,model,so,mo,assy,units\n'
           '03-Dec Thu,M1,S1,MO1,TN,4\n03-Dec Thu,M1,S1,MO1,TC,4\n05-Dec Sat,M2,S2,MO2,CF,1\n08-Dec Tue,M2,S2,MO2,CF,2\n')

    def cuts(self, **kw):
        base = dict(TN=4, TC=4, CF=1)
        base.update(kw)
        return [dict(model=m, so=so, mo=mo, assy=a, cut=base[a]) for m, so, mo, a in
                [('M1', 'S1', 'MO1', 'TN'), ('M1', 'S1', 'MO1', 'TC'), ('M2', 'S2', 'MO2', 'CF')]]

    def test_cycle(self):
        self.assertEqual(backlog.record_plan(self.c, 'P1', self.d, 'W49'), 3)          # XX is not an assembly
        with self.assertRaises(RuntimeError):
            backlog.record_plan(self.c, 'P1', self.d)
        # audit 03-12: no backlog until the ACTUAL cuts are entered; the next build is refused meanwhile
        self.assertEqual(backlog.summary(self.c)['total'], {'CF': 0, 'TC': 0, 'TN': 0, 'CB': 0})
        self.assertEqual([p['plan_id'] for p in backlog.pending_actuals(self.c)], ['P1'])
        with self.assertRaises(backlog.PendingActuals):
            backlog.write_input(self.c, tempfile.mkdtemp())
        a = backlog.actuals(self.c, 'P1', self.d)
        self.assertEqual({r['assy']: (r['planned_units'], r['in_workshop'], r['overflow']) for r in a['rows']},
                         {'TN': (4, 4, 0), 'TC': (4, 4, 0), 'CF': (3, 3, 0)})
        self.assertFalse(a['entered'])
        backlog.set_actuals(self.c, 'P1', self.cuts())                                   # CF: 1 of 3 cut
        self.assertEqual(backlog.pending_actuals(self.c), [])
        self.assertTrue(backlog.actuals(self.c, 'P1', self.d)['entered'])
        s = backlog.summary(self.c)
        self.assertEqual(s['total'], {'CF': 2, 'TC': 0, 'TN': 0, 'CB': 0})
        st = dict(self.c.execute("SELECT assy, status FROM open_demand").fetchall())
        self.assertEqual(st, {'TN': 'closed', 'TC': 'closed', 'CF': 'open'})
        # next plan does not list M2/CF: it is carried in as backlog
        rows, car, lis = backlog.merge(self.c, [dict(model='M9', so='S9', mo='MO9', assy='CB', open_units=1, due='2026-12-10')], 'P2')
        self.assertEqual(len(rows), 2); self.assertEqual(car, [('P1', 'M2', 'S2', 'MO2', 'CF')]); self.assertEqual(lis, [])
        self.assertEqual(rows[1]['kind'], 'backlog P1')
        backlog.carry(self.c, 'P2', car, lis)
        self.assertEqual(backlog.open_rows(self.c), [])                                  # P2's own rows hold it now

    def test_workbook_lists_balance(self):
        backlog.record_plan(self.c, 'P1', self.d)
        backlog.set_actuals(self.c, 'P1', self.cuts(TN=0, TC=0, CF=0))
        # the new workbook lists TN of the pair: TN and TC both count as listed (pair), CF is carried
        rows, car, lis = backlog.merge(self.c, [dict(model='M1', so='S1', mo='MO1', assy='TN', open_units=4, due='')], 'P2')
        self.assertEqual(sorted(k[4] for k in lis), ['TC', 'TN'])
        self.assertEqual([k[4] for k in car], ['CF'])
        backlog.carry(self.c, 'P2', car, lis)
        self.assertEqual(dict(self.c.execute("SELECT assy, cut_source FROM open_demand WHERE status='closed'").fetchall()), {'TN': 'workbook', 'TC': 'workbook'})
        self.assertGreater(self.c.execute("SELECT COUNT(*) FROM audit_log WHERE table_name='open_demand'").fetchone()[0], 3)


    def test_actuals_validated(self):
        backlog.record_plan(self.c, 'P1', self.d)
        for bad in (self.cuts(CF=4), self.cuts(CF=-1), self.cuts(CF=1.5), self.cuts(CF=True), self.cuts()[:2]):
            with self.assertRaises(ValueError):
                backlog.set_actuals(self.c, 'P1', bad)
        self.assertEqual(backlog.pending_actuals(self.c)[0]['plan_id'], 'P1')               # nothing half-written
        with self.assertRaises(FileNotFoundError):
            backlog.set_actuals(self.c, 'NOPE', self.cuts())
        r = backlog.set_actuals(self.c, 'P1', self.cuts(TN=0, TC=4, CF=3))
        self.assertEqual(r['open_units'], {'CF': 0, 'TC': 0, 'TN': 4, 'CB': 0})
        backlog.set_actuals(self.c, 'P1', self.cuts(TN=4, TC=4, CF=3))                      # a correction is allowed
        self.assertEqual(backlog.summary(self.c)['total'], {'CF': 0, 'TC': 0, 'TN': 0, 'CB': 0})
        self.assertEqual(self.c.execute("SELECT DISTINCT cut_source FROM open_demand").fetchall()[0][0], 'actual')

    def test_accept_is_atomic(self):
        # audit 03-12: a data error half way left the plan recorded and the retry refused
        backlog.record_plan(self.c, 'P1', self.d); backlog.set_actuals(self.c, 'P1', self.cuts())
        d2 = tempfile.mkdtemp()
        _w(os.path.join(d2, 'demand_all.csv'), 'model,so,mo,assy,open_units,source,due,kind\nM2,S2,MO2,CF,2,backlog,,backlog P1\n')
        _w(os.path.join(d2, 'pulled_ahead.csv'), 'model,so,mo,assy,part_id,qty_cut_ahead,cut_day\nM2,S2,MO2,CF,PX,bad,\n')
        with self.assertRaises(ValueError):
            backlog.after_release(self.c, 'P2', d2)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM open_demand WHERE plan_id='P2'").fetchone()[0], 0)
        self.assertEqual(self.c.execute("SELECT status FROM open_demand WHERE plan_id='P1' AND assy='CF'").fetchone()[0], 'open')
        _w(os.path.join(d2, 'pulled_ahead.csv'), 'model,so,mo,assy,part_id,qty_cut_ahead,cut_day\nM2,S2,MO2,CF,PX,2,\n')
        r = backlog.after_release(self.c, 'P2', d2)                                         # the retry works
        self.assertEqual((r['recorded'], r['carried'], r['pieces']), (1, 1, 1))
        self.assertEqual(self.c.execute("SELECT status FROM open_demand WHERE plan_id='P1' AND assy='CF'").fetchone()[0], 'carried')

    def test_year_change(self):
        d = tempfile.mkdtemp()
        _w(os.path.join(d, 'demand_days.csv'), 'day,model,so,mo,assy,units\n30-Dec Wed,M1,S1,MO1,TN,2\n02-Jan Sat,M1,S1,MO1,TN,3\n')
        self.assertEqual(backlog.scheduled_before(d, backlog.dt.date(2027, 1, 2)), {('M1', 'S1', 'MO1', 'TN'): 2})
        self.assertEqual(backlog.scheduled_before(d, backlog.dt.date(2027, 1, 3)), {('M1', 'S1', 'MO1', 'TN'): 5})
        _w(os.path.join(d, 'demand_days.csv'), 'day,date,model,so,mo,assy,units\n30-Dec Wed,2026-12-30,M1,S1,MO1,TN,2\n02-Jan Sat,2027-01-02,M1,S1,MO1,TN,3\n')
        self.assertEqual(backlog.scheduled_before(d, backlog.dt.date(2027, 1, 1)), {('M1', 'S1', 'MO1', 'TN'): 2})

    def test_pieces_and_conflicts(self):
        backlog.record_plan(self.c, 'P1', self.d)
        _w(os.path.join(self.d, 'pulled_ahead.csv'), 'model,so,mo,assy,part_id,qty_cut_ahead,cut_day\nM2,S2,MO2,CF,PX,6,2026-12-03\nZZ,S,M,CF,PX,1,\n')
        self.assertEqual(backlog.record_pieces(self.c, 'P1', self.d), 1)        # ZZ is not a row of P1
        backlog.set_actuals(self.c, 'P1', self.cuts(TN=0, TC=0, CF=0))         # nothing cut yet: all of P1 is backlog
        out = tempfile.mkdtemp()
        self.assertEqual(backlog.write_input(self.c, out), 3)
        with open(os.path.join(out, 'backlog_pieces_in.csv'), encoding='utf-8') as f:
            self.assertEqual(f.read().splitlines()[1], 'M2,S2,MO2,CF,PX,6,P1')
        # P2 lists M2/CF with other units: conflict -> stays open, noted; Beda keeps the workbook -> closed
        d2 = tempfile.mkdtemp()
        _w(os.path.join(d2, 'demand_all.csv'), 'model,so,mo,assy,open_units,source,due,kind\nM2,S2,MO2,CF,1,weekly plan,,new\n')
        _w(os.path.join(d2, 'backlog_conflicts.csv'), 'plan_id,model,so,mo,assy,backlog_units,workbook_units\nP1,M2,S2,MO2,CF,3,1\n')
        r = backlog.after_release(self.c, 'P2', d2)
        self.assertEqual((r['conflicts'], r['workbook'], r['carried']), (1, 0, 0))   # TN/TC of P1 not in P2: stay open
        row = self.c.execute("SELECT status, note FROM open_demand WHERE plan_id='P1' AND assy='CF'").fetchone()
        self.assertEqual(row[0], 'open'); self.assertIn('conflict', row[1])
        backlog.resolve(self.c, 'P1', 'M2', 'S2', 'MO2', 'CF', 'workbook')
        self.assertEqual(self.c.execute("SELECT status FROM open_demand WHERE plan_id='P1' AND assy='CF'").fetchone()[0], 'closed')

    def test_no_choice_on_a_row_a_later_plan_took(self):
        backlog.record_plan(self.c, 'P1', self.d); backlog.set_actuals(self.c, 'P1', self.cuts(CF=1))
        pk = ('P1', 'M2', 'S2', 'MO2', 'CF'); state = lambda: self.c.execute("SELECT status FROM open_demand WHERE assy='CF'").fetchone()[0]
        backlog.resolve(self.c, *pk, 'workbook'); backlog.resolve(self.c, *pk, 'backlog'); self.assertEqual(state(), 'open')     # one can choose again
        # opened again its 2 units would be cut a second time, whether P2 took them as backlog or its workbook lists them itself
        for took, was in ((dict(carried=[pk]), 'carried'), (dict(carried=[], listed=[pk]), 'closed')):
            self.c.execute("UPDATE open_demand SET status='open', cut_source='actual', carried_to_plan=NULL WHERE assy='CF'")
            backlog.carry(self.c, 'P2', **took)
            for keep in ('backlog', 'workbook'):
                with self.assertRaisesRegex(RuntimeError, 'P2 already took'): backlog.resolve(self.c, *pk, keep)
            self.assertEqual(state(), was)

    def test_balance_and_new_days_counted_once(self):
        # D185 (Beda 04-12): the next week's file carries this plan's remainder as a balance on a row that also has new-week
        # days. The remainder is the balance; the old row is closed by the new plan, never carried again on top of it.
        import datetime as dt, open_demand as OD
        backlog.record_plan(self.c, 'P1', self.d)
        backlog.set_actuals(self.c, 'P1', self.cuts(TN=1, TC=1))                     # M1: 3 TN + 3 TC open; M2 CF 2 open
        d2 = tempfile.mkdtemp(); backlog.write_input(self.c, d2)
        wbk = [dict(model='M1', so='S1', mo='MO1', open={'TN': 3, 'TC': 3}, due_given=dt.date(2026, 12, 12), kind='balance wk49', src='weekly plan', row=1),
               dict(model='M1', so='S1', mo='MO1', open={'TN': 9, 'TC': 9}, due_given=dt.date(2026, 12, 12), kind='day', src='weekly plan', row=1)]
        orders, _, info = OD.backlog(d2, wbk, dt.date(2026, 12, 12))
        self.assertEqual(info['conflicts'], 0)
        self.assertEqual([(o['kind'], o['open']) for o in orders], [('backlog P1', {'CF': 2}), ('balance wk49', {'TN': 3, 'TC': 3}), ('day', {'TN': 9, 'TC': 9})])
        _w(os.path.join(d2, 'demand_all.csv'), 'model,so,mo,assy,open_units,source,due,kind\n' + ''.join(
            f"{o['model']},{o['so']},{o['mo']},{a},{n},{o['src']},,{o['kind']}\n" for o in orders for a, n in o['open'].items()))
        r = backlog.after_release(self.c, 'P2', d2)
        self.assertEqual((r['workbook'], r['carried'], r['conflicts']), (2, 1, 0))
        backlog.set_actuals(self.c, 'P2', [dict(model=m, so=s, mo=mo, assy=a, cut=0) for m, s, mo, a in
                                           self.c.execute("SELECT model, so, mo, assy FROM open_demand WHERE plan_id='P2'").fetchall()])
        self.assertEqual(sorted((b['plan_id'], b['assy'], b['open_units']) for b in backlog.open_rows(self.c)),
                         [('P2', 'CF', 2), ('P2', 'TC', 12), ('P2', 'TN', 12)])      # 3 + 9 once, nothing left on P1

    def next_plan(self, name, wbk):
        """the next week's build and accept: the engine reads the store's backlog against the workbook's orders wbk = [(model,
        so, mo, {assy: units}, kind)] -> (orders the plan cuts, info, the accept's answer, the plan's folder)"""
        import datetime as dt, open_demand as OD
        d = tempfile.mkdtemp(); backlog.write_input(self.c, d)
        orders, ca, info = OD.backlog(d, [dict(model=m, so=s, mo=mo, open=op, due_given=dt.date(2026, 12, 12), kind=kind, src='weekly plan', row=1)
                                          for m, s, mo, op, kind in wbk], dt.date(2026, 12, 12))
        _w(os.path.join(d, 'demand_all.csv'), 'model,so,mo,assy,open_units,source,due,kind\n' + ''.join(
            f"{o['model']},{o['so']},{o['mo']},{a},{n},{o['src']},,{o['kind']}\n" for o in orders for a, n in o['open'].items()))
        return orders, dict(info, cut_ahead=ca), backlog.after_release(self.c, name, d), d

    def cut_none(self, plan):
        rows = self.c.execute('SELECT model, so, mo, assy FROM open_demand WHERE plan_id=?', (plan,)).fetchall()
        backlog.set_actuals(self.c, plan, [dict(zip(backlog.KEY, tuple(r)), cut=0) for r in rows])

    def test_the_same_mo_under_another_so_is_one_line(self):
        # the sales order written S-1 this week and S1 in the backlog: 4 units planned, not 8; the old row is closed
        # by the new plan, so the week after does not bring it back
        backlog.record_plan(self.c, 'P1', self.d); backlog.set_actuals(self.c, 'P1', self.cuts(TN=0, TC=0, CF=3))
        orders, info, r, d2 = self.next_plan('P2', [('M1', 'S-1', 'MO1', {'TN': 4, 'TC': 4}, 'day')])
        self.assertEqual([(o['so'], o['kind'], o['open']) for o in orders], [('S-1', 'day', {'TN': 4, 'TC': 4})])
        self.assertEqual((info['conflicts'], r['workbook'], r['carried'], r['conflicts']), (0, 2, 0, 0))
        self.assertEqual({tuple(x) for x in self.c.execute("SELECT status, carried_to_plan FROM open_demand WHERE plan_id='P1' AND model='M1'")}, {('closed', 'P2')})
        self.cut_none('P2')
        orders, _, r, _ = self.next_plan('P3', [])                                       # the week after: P2's 4 + 4, once
        self.assertEqual([(o['so'], o['kind'], o['open']) for o in orders], [('S-1', 'backlog P2', {'TC': 4, 'TN': 4})])
        self.assertEqual((r['carried'], r['workbook']), (2, 0))

    def test_a_balance_under_another_so_is_cut_down_to_the_open_units(self):
        backlog.record_plan(self.c, 'P1', self.d); backlog.set_actuals(self.c, 'P1', self.cuts(CF=2))       # M2 CF 1 open, M1 closed
        orders, info, r, _ = self.next_plan('P2', [('M2', 'S-2', 'MO2', {'CF': 3}, 'balance wk49'), ('M1', 'S-1', 'MO1', {'TN': 4}, 'balance wk49')])
        self.assertEqual([(o['so'], o['open']) for o in orders], [('S-2', {'CF': 1})])    # M1's balance was cut since: 0
        self.assertEqual((info['conflicts'], info['balance_trimmed'], r['workbook']), (0, 2, 1))

    def test_a_line_with_no_mo_is_known_by_its_so(self):
        for none in ('-', ''):
            with self.subTest(mo=none):
                self.setUp()
                _w(os.path.join(self.d, 'demand_all.csv'), 'model,so,mo,assy,open_units,source,due,kind\n' + ''.join(
                    f'M1,{s},{none},CF,{n},demand,,\n' for s, n in (('S1', 5), ('S2', 3))))
                backlog.record_plan(self.c, 'P1', self.d); self.cut_none('P1')
                orders, info, r, _ = self.next_plan('P2', [('M1', 'S1', none, {'CF': 5}, 'day'), ('M1', 'S-2', none, {'CF': 3}, 'day')])
                self.assertEqual([(o['so'], o['kind'], o['open']['CF']) for o in orders], [('S2', 'backlog P1', 3), ('S1', 'day', 5), ('S-2', 'day', 3)])
                self.assertEqual((info['conflicts'], r['workbook'], r['carried']), (0, 1, 1))

    def two_sales_orders(self):
        _w(os.path.join(self.d, 'demand_all.csv'), 'model,so,mo,assy,open_units,source,due,kind\nM1,S1,MO1,CF,5,weekly plan,,day\nM1,S2,MO1,CF,5,weekly plan,,day\n')
        backlog.record_plan(self.c, 'P1', self.d); self.cut_none('P1')

    def test_one_mo_open_under_two_sales_orders_is_planned_and_named(self):
        # not in the workbook: both are planned (nothing is lost), both named; the choice before Accept leaves one out
        self.two_sales_orders(); d = tempfile.mkdtemp()
        orders, info, r, d2 = self.next_plan('P2', [])
        self.assertEqual([(o['so'], o['open']) for o in orders], [('S1', {'CF': 5}), ('S2', {'CF': 5})])
        self.assertEqual([(x['plan_id'], x['so'], x['backlog_units'], x['workbook_units']) for x in backlog.conflicts(d2)], [('P1', 'S1', '5', '0'), ('P1', 'S2', '5', '0')])
        self.assertEqual((info['conflicts'], r['carried'], r['conflicts']), (2, 2, 0))     # taken by P2: not open a second time
        self.cut_none('P2'); backlog.write_input(self.c, d)
        backlog.resolve(self.c, 'P2', 'M1', 'S2', 'MO1', 'CF', 'backlog'); self.assertIsNone(backlog.accept_refusal(self.c, 'P3', d))      # they are two: go on
        backlog.resolve(self.c, 'P2', 'M1', 'S2', 'MO1', 'CF', 'workbook')
        self.assertIn('build the plan again', backlog.accept_refusal(self.c, 'P3', d))
        orders, info, _, _ = self.next_plan('P3', [])
        self.assertEqual(([(o['so'], o['open']) for o in orders], info['conflicts']), ([('S1', {'CF': 5})], 0))

    def test_two_sales_orders_the_workbook_lists_stay_two_lines(self):
        self.two_sales_orders()
        orders, info, r, _ = self.next_plan('P2', [('M1', 'S1', 'MO1', {'CF': 5}, 'balance wk49'), ('M1', 'S2', 'MO1', {'CF': 5}, 'day')])
        self.assertEqual((sum(o['open']['CF'] for o in orders), info['conflicts'], r['workbook'], r['conflicts']), (10, 0, 2, 0))
        self.assertEqual({b['plan_id'] for b in backlog.open_rows(self.c)}, set())        # P1 is settled, P2 waits for its cuts

    def test_a_conflict_under_another_so_keeps_its_pieces(self):
        # the row stays open for the choice: its pieces come off when its units are planned, not now and again then
        backlog.record_plan(self.c, 'P1', self.d); backlog.set_actuals(self.c, 'P1', self.cuts(CF=0))
        self.c.execute(backlog._PIECE_SQL, ('P1', 'M2', 'S2', 'MO2', 'CF', 'Wall', 12, 8, None, 'pulled_ahead.csv'))
        _, info, r, _ = self.next_plan('P2', [('M2', 'S-2', 'MO2', {'CF': 1}, 'day')])
        self.assertEqual((info['cut_ahead'], r['conflicts']), ([], 1))
        self.cut_none('P2'); backlog.resolve(self.c, 'P2', 'M2', 'S-2', 'MO2', 'CF', 'workbook')
        orders, info, _, _ = self.next_plan('P3', [])
        self.assertEqual(([o['open'] for o in orders], [x['pieces'] for x in info['cut_ahead']]), ([{'CF': 3}], [8]))

    def test_balance_larger_than_open_takes_the_smaller(self):
        # D186 (Beda 04-12, card): units cut after the next week's file was issued -> its balance is larger than the app's
        # open units. The plan takes the smaller (the app's), the difference is listed in balance_trimmed.csv, no conflict,
        # and the old row is closed by the new plan: nothing cut twice, nothing carried on top.
        import datetime as dt, open_demand as OD
        backlog.record_plan(self.c, 'P1', self.d)
        backlog.set_actuals(self.c, 'P1', self.cuts(CF=0))                             # M2 CF 3 open, M1 closed
        d2 = tempfile.mkdtemp(); backlog.write_input(self.c, d2)
        wbk = [dict(model='M2', so='S2', mo='MO2', open={'CF': 5}, due_given=dt.date(2026, 12, 12), kind='balance wk49', src='weekly plan', row=1),
               dict(model='M2', so='S2', mo='MO2', open={'CF': 12}, due_given=dt.date(2026, 12, 12), kind='day', src='weekly plan', row=1)]
        orders, _, info = OD.backlog(d2, wbk, dt.date(2026, 12, 12))
        self.assertEqual((info['conflicts'], info['balance_trimmed'], info['balance_trimmed_units']['CF']), (0, 1, 2))
        self.assertEqual([(o['kind'], o['open']) for o in orders], [('balance wk49', {'CF': 3}), ('day', {'CF': 12})])   # 15, not 17
        self.assertEqual(wbk[0]['open'], {'CF': 5})                                       # the caller's orders stay as they were
        t = backlog.balance_trimmed(d2)                                                   # what the app's plan page shows
        self.assertEqual([(r['plan_id'], r['assy'], r['file_balance'], r['app_open'], r['used']) for r in t], [('P1', 'CF', '5', '3', '3')])
        _w(os.path.join(d2, 'demand_all.csv'), 'model,so,mo,assy,open_units,source,due,kind\n' + ''.join(
            f"{o['model']},{o['so']},{o['mo']},{a},{n},{o['src']},,{o['kind']}\n" for o in orders for a, n in o['open'].items()))
        r = backlog.after_release(self.c, 'P2', d2)
        self.assertEqual((r['workbook'], r['carried'], r['conflicts']), (1, 0, 0))
        backlog.set_actuals(self.c, 'P2', [dict(model='M2', so='S2', mo='MO2', assy='CF', cut=0)])
        self.assertEqual([(b['plan_id'], b['assy'], b['open_units']) for b in backlog.open_rows(self.c)], [('P2', 'CF', 15)])

    def test_balance_smaller_than_open_stays_a_conflict(self):
        # D186: a balance SMALLER than the app's open units: the file value (the smaller) is used and Beda chooses (D076)
        import datetime as dt, open_demand as OD
        backlog.record_plan(self.c, 'P1', self.d)
        backlog.set_actuals(self.c, 'P1', self.cuts(CF=0))                             # M2 CF 3 open
        d2 = tempfile.mkdtemp(); backlog.write_input(self.c, d2)
        wbk = [dict(model='M2', so='S2', mo='MO2', open={'CF': 2}, due_given=dt.date(2026, 12, 12), kind='balance wk49', src='weekly plan', row=1)]
        orders, _, info = OD.backlog(d2, wbk, dt.date(2026, 12, 12))
        self.assertEqual((info['conflicts'], info['balance_trimmed']), (1, 0))
        self.assertEqual([o['open'] for o in orders], [{'CF': 2}])

    def test_balance_of_a_fully_cut_line_is_cut_to_zero(self):
        # D186 (code-review): every unit cut after the file was issued -> the app's row is closed; the balance is cut to 0
        import datetime as dt, open_demand as OD
        backlog.record_plan(self.c, 'P1', self.d)
        backlog.set_actuals(self.c, 'P1', self.cuts(CF=0, TN=1))                       # M1 TN 3 open, TC closed; M2 CF 3 open
        d2 = tempfile.mkdtemp(); backlog.write_input(self.c, d2)
        wbk = [dict(model='M1', so='S1', mo='MO1', open={'TN': 3, 'TC': 3}, due_given=dt.date(2026, 12, 12), kind='balance wk49', src='weekly plan', row=1),
               dict(model='M1', so='S1', mo='MO1', open={'TC': 9}, due_given=dt.date(2026, 12, 12), kind='day', src='weekly plan', row=1)]
        orders, _, info = OD.backlog(d2, wbk, dt.date(2026, 12, 12))
        self.assertEqual((info['conflicts'], info['balance_trimmed'], info['balance_trimmed_units']['TC']), (0, 1, 3))
        self.assertEqual([(o['kind'], o['open']) for o in orders], [('backlog P1', {'CF': 3}), ('balance wk49', {'TN': 3}), ('day', {'TC': 9})])
        self.assertEqual([(r['plan_id'], r['assy'], r['app_open']) for r in backlog.balance_trimmed(d2)], [('P1', 'TC', '0')])

    def test_fully_cut_lines_only_of_the_latest_plan(self):
        # D186 (spec review): a line closed in an OLDER plan does not cut a new balance to 0, only the latest plan's lines
        backlog.record_plan(self.c, 'P1', self.d)
        backlog.set_actuals(self.c, 'P1', self.cuts())                                 # P1 all cut (TN, TC, CF closed)
        _w(os.path.join(self.d, 'demand_all.csv'), 'model,so,mo,assy,open_units,source,due,kind\nM3,S3,MO3,CF,2,weekly plan,2026-12-12,new\n')
        backlog.record_plan(self.c, 'P2', self.d)
        backlog.set_actuals(self.c, 'P2', [dict(model='M3', so='S3', mo='MO3', assy='CF', cut=2)])
        self.assertEqual([(r['plan_id'], r['model'], r['assy']) for r in backlog.done_rows(self.c)], [('P2', 'M3', 'CF')])



class MidWeek(unittest.TestCase):
    """PLN-2 (#255, ADR 0032): plan B built mid-week while plan A still has days to cut. Probe: A plans 60 CF over
    Sun / Tue / Thu (20 each); by Wednesday 30 are cut. B takes only the 10 A owes for its past days; A keeps Thursday's 20
    and its later cuts are still credited (Beda 10-12: everything the papers cut for the MO counts)."""
    K = ('M1', 'S1', 'MO1', 'CF')

    def setUp(self):
        self.c = db.connect(':memory:'); db.migrate(self.c)
        self.a = tempfile.mkdtemp()
        _w(os.path.join(self.a, 'demand_all.csv'), 'model,so,mo,assy,open_units,source,due,kind\nM1,S1,MO1,CF,60,weekly plan,2026-12-10,new\n')
        _w(os.path.join(self.a, 'demand_days.csv'), 'day,date,model,so,mo,assy,units\n06-Dec Sun,2026-12-06,M1,S1,MO1,CF,20\n'
           '08-Dec Tue,2026-12-08,M1,S1,MO1,CF,20\n10-Dec Thu,2026-12-10,M1,S1,MO1,CF,20\n')
        backlog.record_plan(self.c, 'A', self.a, 'W50')
        backlog.set_actuals(self.c, 'A', [dict(model='M1', so='S1', mo='MO1', assy='CF', cut=30)])
        self.wed = backlog.dt.date(2026, 12, 9)
        self.fut = {'A': backlog.future_units(self.a, self.wed)}

    def row(self, plan='A'):
        r = self.c.execute('SELECT cut_units, carried_units, open_units, status FROM open_demand WHERE plan_id=? AND assy=?', (plan, 'CF')).fetchone()
        return tuple(r)

    def test_midweek_build_takes_only_the_past_days_shortfall(self):
        self.assertEqual(self.fut, {'A': {self.K: 20}})
        b = tempfile.mkdtemp()
        backlog.write_input(self.c, b, future=self.fut)
        self.assertEqual([(r['open_units'], r['kind']) for r in backlog.read_csv(os.path.join(b, 'backlog_in.csv'))[1]], [('10', 'backlog A')])
        self.assertIsNone(backlog.accept_refusal(self.c, 'B', b, future=self.fut))
        self.assertIsNotNone(backlog.accept_refusal(self.c, 'B', b))           # read as if A had ended: not what B read
        # B accepted: it holds A's 10, A keeps its Thursday 20 and stays open for its later cuts
        _w(os.path.join(b, 'demand_all.csv'), 'model,so,mo,assy,open_units,source,due,kind\nM1,S1,MO1,CF,10,backlog,2026-12-10,backlog A\n'
           'M2,S2,MO2,CF,30,weekly plan,2026-12-17,new\n')
        r = backlog.after_release(self.c, 'B', b, 'W51', check=True, future=self.fut)
        self.assertEqual((r['recorded'], r['carried']), (2, 1))
        self.assertEqual(self.row(), (30, 10, 20, 'open'))
        self.assertEqual(backlog.open_rows(self.c, future=self.fut), [])                # nothing owed twice

    def test_a_cut_above_what_the_row_holds_is_refused(self):
        b = tempfile.mkdtemp()
        _w(os.path.join(b, 'demand_all.csv'), 'model,so,mo,assy,open_units,source,due,kind\nM1,S1,MO1,CF,10,backlog,2026-12-10,backlog A\n')
        backlog.after_release(self.c, 'B', b, 'W51', future=self.fut)
        with self.assertRaisesRegex(ValueError, '0..50'):
            backlog.set_actuals(self.c, 'A', [dict(model='M1', so='S1', mo='MO1', assy='CF', cut=51)])

    def test_after_its_last_day_the_rest_is_backlog(self):
        sat = backlog.dt.date(2026, 12, 12)
        self.assertEqual(backlog.future_units(self.a, sat), {})
        self.assertEqual([r['open_units'] for r in backlog.open_rows(self.c, future={'A': backlog.future_units(self.a, sat)})], [30])

if __name__ == '__main__':
    unittest.main()


class PlanAnswer(unittest.TestCase):
    """ADR 0071: the plan answer (core/plans.py read_plan) puts a build's cut_already.csv on the rows the pieces were
    taken off, and lists the rows cut already in full, which are in no sheet of the workbook"""

    def test_pieces_cut_already_are_on_their_rows_and_a_row_cut_in_full_is_listed(self):
        import openpyxl
        from core import plans
        root = tempfile.mkdtemp(); folder = os.path.join(root, '90_Plans', 'TX_APP_1'); os.makedirs(folder)
        wb = openpyxl.Workbook(); wb.active.title = 'Summary'; wb['Summary']['A1'] = 'Plan'
        line = ['M1', 'S1', 'MO1', 'TN']
        for name, rows in (
            ('Data_Bodor', [['Day', 'Machine', 'Material', 'Thk (mm)', 'Sheet size', 'Model (BOM)', 'SO', 'MO', 'Assy', 'Part', 'Units', 'Qty (pcs)', 'Sheets'],
                            ['14-Dec Mon', 'Bodor 1', 'MS HR', 3, '1220 x 2440', *line, 'Wall', 2, 6, 1.5]]),
            ('Data_Profiles', [['Day', 'Machine', 'Model (BOM)', 'SO', 'MO', 'Assy', 'Part', 'Size', 'Units', 'Qty (pcs)'],
                               ['14-Dec Mon', 'Saw', *line, 'Angle', '40 x 40 x 4', 2, 5]]),
            ('Data_Units', [['Day', 'Model (BOM)', 'SO', 'MO', 'Assy', 'Units'], ['13-Dec Sun', *line, 2], ['14-Dec Mon', *line, 2]]),
            ('Data_Sets', [['Day', 'Model (BOM)', 'Sets']]),
        ):
            ws = wb.create_sheet(name)
            for r in rows: ws.append(r)
        wb.save(os.path.join(folder, 'Cutting_Plan_TX_W1_v1.xlsx'))
        _w(os.path.join(folder, 'cut_already.csv'), 'day,model,so,mo,assy,part_id,qty,kind,source_plan,units,machine,thk_mm,material,size\n'
           '13-Dec Sun,M1,S1,MO1,TN,Wall,5,sheet,P0,2,Bodor 2,3.0,MS HR,1220x2440\n13-Dec Sun,M1,S1,MO1,TN,Wall,3,sheet,,2,Bodor 2,3.0,MS HR,1220x2440\n'
           '14-Dec Mon,M1,S1,MO1,TN,Wall,2,sheet,P0,2,Bodor 1,3.0,MS HR,1220x2440\n'
           '13-Dec Sun,M1,S1,MO1,TN,Angle,6,profile,P0,2,Saw,,,40 x 40 x 4\n14-Dec Mon,M1,S1,MO1,TN,Angle,1,profile,P0,2,Saw,,,40 x 40 x 4\n')
        p = plans.read_plan(dict(library_root=root), os.path.join('90_Plans', 'TX_APP_1', 'Cutting_Plan_TX_W1_v1.xlsx'))
        self.assertEqual([(r['Part'], r['Qty (pcs)'], r['Cut already (pcs)']) for r in p['bodor'] + p['profiles']], [('Wall', 6, 2), ('Angle', 5, 1)])
        self.assertEqual(len(p['cut_already']), 5)
        wall, angle = p['cut_in_full']                                              # Sunday's rows: nothing left to cut
        self.assertEqual(wall, {'kind': 'sheet', 'Day': '13-Dec Sun', 'Machine': 'Bodor 2', 'Model (BOM)': 'M1', 'MO': 'MO1', 'Assy': 'TN', 'Part': 'Wall',
                                'Units': 2, 'Qty (pcs)': 0, 'Note': 'Cut already before this plan', 'Cut already (pcs)': 8,
                                'Material': 'MS HR', 'Thk (mm)': 3, 'Sheet size': '1220 x 2440', 'Sheets': 0})
        self.assertEqual((angle['kind'], angle['Day'], angle['Machine'], angle['Part'], angle['Size'], angle['Units'], angle['Qty (pcs)'], angle['Cut already (pcs)']),
                         ('profile', '13-Dec Sun', 'Saw', 'Angle', '40 x 40 x 4', 2, 0, 6))
        os.remove(os.path.join(folder, 'cut_already.csv')); os.utime(os.path.join(folder, 'Cutting_Plan_TX_W1_v1.xlsx'), (1, 1))     # a build made before ADR 0071
        p = plans.read_plan(dict(library_root=root), p['path'])
        self.assertEqual((p['cut_already'], p['cut_in_full'], p['bodor'][0]['Cut already (pcs)']), ([], [], 0))
