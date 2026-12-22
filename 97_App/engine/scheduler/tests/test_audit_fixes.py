# Tests of the 03-12 audit fixes in the scheduler (exit code 0 = pass):
#   rates       sheets per unit = block sheets / units of the order lines (not the largest single order)
#   one line    an MO the weekly sheet dates on several days is one rates line, its pieces read once (#510)
#   what-if     scenario capacity rows in units per assembly are used (0 = no cutting that day)
#   sets        complete units counted per MO line, CB own set included (one unit = one complete set)
#   weekly plan the newest WEEK sheet by its dates (WEEK-01 after WEEK-52); a balance from week 52 into week 1
import datetime as dt, json, os, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import pandas as pd
import scheduler as S, weekly_plan as WP

D0 = dt.date(2026, 12, 3)


class Audit(unittest.TestCase):
    def test_rate_uses_all_lines(self):
        # two orders of the same model, 10 units each, 2.5 sheets each -> 0.25 sheet per unit (was 0.50)
        L = pd.DataFrame([dict(day='d', model='M', so='S1', mo='A', assy='TN', blk='MS|5.0|1220x2440', units=10, sheets=1.5),
                          dict(day='d', model='M', so='S1', mo='A', assy='TN', blk='MS|5.0|1220x2440', units=10, sheets=1.0),
                          dict(day='d', model='M', so='S2', mo='B', assy='TN', blk='MS|5.0|1220x2440', units=10, sheets=2.5)])
        self.assertAlmostEqual(S.rates_of(L)[('M', 'TN')]['MS|5.0|1220x2440'], 0.25)

    def test_an_mo_dated_on_several_days_is_one_rates_line(self):
        # #510: the weekly sheet dates MO A on two days (6 + 7 units): one rates entry of 13, so its pieces are read once
        orders = [dict(model='M1', so='S1', mo='A', open=dict(CF=6, TC=6)), dict(model='M1', so='S1', mo='A', open=dict(CF=7)),
                  dict(model='M2', so='S2', mo=None, open=dict(CB=2))]
        with tempfile.TemporaryDirectory() as d:
            S.write_rates(orders, d, lambda m, so: 'looked up')
            with open(os.path.join(d, 'sched.json'), encoding='utf-8') as f: got = json.load(f)['RATES']
        self.assertEqual(got, [dict(model='M1', so='S1', mo='A', assy='CF', units=13), dict(model='M1', so='S1', mo='A', assy='TC', units=6),
                               dict(model='M2', so='S2', mo='looked up', assy='CB', units=2)])

    def test_whatif_units_zero(self):
        P = dict(scenario=dict(capacity=[dict(date='2026-12-03', units=dict(CF=0, TC=0, TN=0, CB=0))]))
        cap, _ = S.scenario_args(P)
        self.assertEqual(cap[D0], dict(CF=0, TC=0, TN=0, CB=0))
        orders = [dict(model='M1', so='S1', mo='A', open=dict(CF=5, TC=5, TN=5, CB=5), due_given=D0, kind='day', src='t', row=1)]
        sets = S.make_sets(orders, {}, ())
        Pb = S.Problem(sets, [{} for _ in sets], D0, cap, method=S.DEFAULT_METHOD)
        days = Pb.fill(list(range(len(sets))))
        self.assertEqual(days[0], [])                        # nothing on the 0-capacity day
        self.assertEqual(sum(len(d) for d in days), len(sets))
        with self.assertRaises(SystemExit):
            S.scenario_args(dict(scenario=dict(capacity=[dict(date='2026-12-03', units=dict(CF=1.5))])))
        with self.assertRaises(SystemExit):
            S.scenario_args(dict(scenario=dict(capacity=[dict(date='2026-12-03')])))

    def test_complete_units_with_cb_own(self):
        orders = [dict(model='M1', so='S1', mo='A', open=dict(CF=1, TC=1, TN=1, CB=1), due_given=D0, kind='day', src='t', row=1)]
        sets = S.make_sets(orders, {}, (), cb_own=True)
        self.assertEqual(len(sets), 2)                       # CB is its own set
        comp = S.complete_units(sets, [[0, 1]])
        self.assertEqual(comp, {0: {('M1', 'S1', 'A'): 1}})  # one unit, complete on day 1 (was counted 0 or 2)
        comp = S.complete_units(sets, [[0], [1]])
        self.assertEqual(comp, {1: {('M1', 'S1', 'A'): 1}})  # complete only when its CB is cut

    def test_report_counts_units(self):
        orders = [dict(model='M1', so='S1', mo='A', open=dict(CF=2, TC=2, TN=2, CB=2), due_given=D0, kind='day', src='t', row=1)]
        rep = S.solve(orders, {}, {}, D0, cb_own=True)
        self.assertEqual(rep['per_day'][0]['complete_sets'], 2)
        self.assertEqual(sum(x['sets'] for x in rep['sets_plan']), 2)

    def _book(self, sheets):
        import openpyxl
        wb = openpyxl.Workbook(); wb.remove(wb.active)
        for name, d in sheets:
            ws = wb.create_sheet(name); ws['A1'] = f'{d:%d/%m/%Y} TO {d + dt.timedelta(days=6):%d/%m/%Y}'
        p = os.path.join(tempfile.mkdtemp(), 'w.xlsx'); wb.save(p)
        return openpyxl.load_workbook(p)

    def test_newest_sheet_across_year(self):
        wb = self._book([('WEEK-52', dt.date(2026, 12, 26)), ('WEEK-01', dt.date(2027, 1, 2)), ('WEEK-51', dt.date(2026, 12, 19))])
        self.assertEqual(WP.week_sheets(wb), ['WEEK-01', 'WEEK-52', 'WEEK-51'])
        self.assertEqual(WP.find_sheet(wb).title, 'WEEK-01')

    def test_weeks_back_across_year(self):
        self.assertEqual(WP.weeks_back(49, 47, 2026), 2)
        self.assertEqual(WP.weeks_back(1, 53, 2027), 1)       # ISO 2026 has 53 weeks
        self.assertEqual(WP.weeks_back(1, 52, 2027), 2)
        self.assertEqual(WP.weeks_back(1, 52, 2026), 1)       # ISO 2025 has 52 weeks
        # the workbook's own WEEK-52 sheet wins over week arithmetic
        wb = self._book([('WEEK-52', dt.date(2026, 12, 26)), ('WEEK-01', dt.date(2027, 1, 2))])
        first, last = dt.date(2027, 1, 2), dt.date(2027, 1, 7)
        self.assertEqual(WP.balance_oven(wb, 52, 1, first, last), dt.date(2026, 12, 31))
        self.assertEqual(WP.balance_oven(wb, 50, 1, first, last), last - dt.timedelta(days=7 * 4))   # no sheet: weeks back


if __name__ == '__main__':
    unittest.main()
