# D082 day-range selection: build days values, the nesting range check and the preview comparison
import json, os, tempfile, unittest
from core import runner as R


class BuildDays(unittest.TestCase):
    def test_values(self):
        self.assertEqual(R.build_days_value(None), {'mode': 'week'})
        self.assertEqual(R.build_days_value({'mode': 'first', 'n': '3'}), {'mode': 'first', 'n': 3})
        self.assertEqual(R.build_days_value({'mode': 'dates', 'dates': ['2026-12-07', '2026-12-05', '2026-12-07']}),
                         {'mode': 'dates', 'dates': ['2026-12-05', '2026-12-07']})
        # D184: chosen days of a plan of the whole quantity keep 'plan': 'all' (a nesting range of an 'all' preview)
        self.assertEqual(R.build_days_value({'mode': 'dates', 'dates': ['2026-12-12'], 'plan': 'all'}), {'mode': 'dates', 'dates': ['2026-12-12'], 'plan': 'all'})
        self.assertEqual(R.build_days_value({'mode': 'dates', 'dates': ['2026-12-12'], 'plan': 'x'}), {'mode': 'dates', 'dates': ['2026-12-12']})
        for bad in ({'mode': 'month'}, {'mode': 'first', 'n': 0}, {'mode': 'dates', 'dates': []}, {'mode': 'dates', 'dates': ['5-Dec']}):
            with self.assertRaises(ValueError): R.build_days_value(bad)

    def test_tag(self):
        self.assertEqual(R.build_days_tag({'mode': 'week'}), '')
        self.assertEqual(R.build_days_tag({'mode': 'first', 'n': 2}), '_d2')
        self.assertEqual(R.build_days_tag({'mode': 'dates', 'dates': ['2026-12-05', '2026-12-07']}), '_2d1205')

    def test_same_days_and_nest_days(self):
        d = tempfile.mkdtemp()
        pv, own = os.path.join(d, 'pv.json'), os.path.join(d, 'own.json')
        json.dump({'05-Dec Sat': [{'u': 1}], '07-Dec Mon': [{'u': 2}]}, open(pv, 'w'))
        json.dump({'07-Dec Mon': [{'u': 2}]}, open(own, 'w'))
        self.assertTrue(R._same_days(pv, own))
        json.dump({'07-Dec Mon': [{'u': 3}]}, open(own, 'w'))
        self.assertFalse(R._same_days(pv, own))
        json.dump({'per_day': [{'day': '05-Dec Sat', 'date': '2026-12-05'}, {'day': '07-Dec Mon', 'date': '2026-12-07'}],
                   'workshop_days': ['05-Dec Sat', '07-Dec Mon']}, open(os.path.join(d, 'schedule_report.json'), 'w'))
        self.assertEqual(R._nest_days(d, {'mode': 'week'}, None), {'mode': 'week'})
        self.assertEqual(R._nest_days(d, {'mode': 'first', 'n': 2}, None), {'mode': 'dates', 'dates': ['2026-12-05', '2026-12-07']})
        self.assertEqual(R._nest_days(d, None, ['2026-12-07']), {'mode': 'dates', 'dates': ['2026-12-07']})
        # D184: the nested days stay days of the preview's plan (the whole quantity when the preview made it)
        self.assertEqual(R._nest_days(d, {'mode': 'all'}, ['2026-12-07']), {'mode': 'dates', 'dates': ['2026-12-07'], 'plan': 'all'})
        self.assertEqual(R._nest_days(d, {'mode': 'all'}, None), {'mode': 'dates', 'dates': ['2026-12-05', '2026-12-07'], 'plan': 'all'})
        self.assertEqual(R._nest_days(d, {'mode': 'dates', 'dates': ['2026-12-05', '2026-12-07'], 'plan': 'all'}, ['2026-12-05']),
                         {'mode': 'dates', 'dates': ['2026-12-05'], 'plan': 'all'})
        # a preview of chosen days that go past the week end was cut out of the plan of every scheduled day (plan_days)
        json.dump({'per_day': [{'day': '05-Dec Sat', 'date': '2026-12-05'}, {'day': '12-Dec Sat', 'date': '2026-12-12'}],
                   'workshop_days': ['05-Dec Sat', '12-Dec Sat'], 'plan_all': True}, open(os.path.join(d, 'schedule_report.json'), 'w'))
        self.assertEqual(R._nest_days(d, {'mode': 'dates', 'dates': ['2026-12-05', '2026-12-12']}, ['2026-12-05']), {'mode': 'dates', 'dates': ['2026-12-05'], 'plan': 'all'})

    def test_a_week_that_is_over(self):
        # the build would find no day, after minutes of batch study (seen live 30-12)
        pv = {'weekly': {'sheet': 'WEEK-50', 'oven_days': ['2026-12-14', '2026-12-17']}}
        for days in (None, {'mode': 'week'}, {'mode': 'first', 'n': 2}):
            self.assertIn('WEEK-50 ended on 17 Dec 2026', R.week_over(pv, '2026-12-18', days))
            self.assertIsNone(R.week_over(pv, '2026-12-17', days))
        for days in ({'mode': 'all'}, {'mode': 'dates', 'dates': ['2026-12-31']}): self.assertIsNone(R.week_over(pv, '2026-12-31', days))
        self.assertIsNone(R.week_over({'rows': []}, '2026-12-31', None))       # a file without a week sheet

    def test_start_refuses_a_week_that_is_over(self):
        from unittest import mock
        class Went(Exception): pass
        pv = {'ok': True, 'rows': [{'model': 'M', 'sets': 1}], 'weekly': {'sheet': 'WEEK-50', 'oven_days': ['2026-12-14', '2026-12-17']}}
        def start(day, days):
            with mock.patch.object(R, '_demand_path', return_value='x.xlsx'), mock.patch.object(R, 'preview', return_value=pv), mock.patch.object(R, 'pending_actuals', return_value=[]), mock.patch.object(R, 'plan_machines', side_effect=Went):
                R.start({}, 'x.xlsx', day, [], False, build_days=days)
        for days in (None, {'mode': 'week'}, {'mode': 'first', 'n': 2}):
            with self.assertRaisesRegex(ValueError, 'WEEK-50 ended on 17 Dec 2026'): start('2026-12-19', days)
            with self.assertRaises(Went): start('2026-12-17', days)
        with self.assertRaises(Went): start('2026-12-19', {'mode': 'all'})


if __name__ == '__main__':
    unittest.main()
