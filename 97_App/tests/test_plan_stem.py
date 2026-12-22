"""#699 a plan's folder and file name keep the week of Production Control's weekly plan (cut to 20 it read
'Production_Control_W', every week the same)."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.runner import plan_stem     # noqa: E402


class PlanStemTest(unittest.TestCase):
    def test_weekly_plan_keeps_its_week(self):
        self.assertEqual(plan_stem('Production_Control_WEEK-50_281c2b2a0f.xlsx'), 'WEEK-50')
        self.assertEqual(plan_stem('Production_Control_WEEK-07_0123456789.xlsx'), 'WEEK-07')

    def test_other_files_as_before(self):
        self.assertEqual(plan_stem('pLAN 1.xlsx'), 'pLAN1')
        self.assertEqual(plan_stem('WEEK 50 sheet (final) for the shop.xlsx'), 'WEEK50sheetfinalfort')
        self.assertEqual(plan_stem('(1).xlsx'), '1'); self.assertEqual(plan_stem(''), 'demand')


if __name__ == '__main__':
    unittest.main()
