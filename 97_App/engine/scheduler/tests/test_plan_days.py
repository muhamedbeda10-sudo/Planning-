# D184 (Beda 04-12): a build of some days is cut out of the plan of the week. make_demand.plan_days = the days of that plan
# (written as _run/plan/sched_week.json when the build makes only some of them).
import ast, os, unittest
HERE = os.path.dirname(os.path.abspath(__file__))


def make_demand():
    """workshop_days / plan_days of make_demand.py, taken from its source (importing it pins the scheduler code in its folder)"""
    src = open(os.path.join(HERE, '..', 'make_demand.py'), encoding='utf-8').read()
    keep = [n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name in ('workshop_days', 'plan_days')]
    ns = {}; exec(compile(ast.Module(body=keep, type_ignores=[]), 'make_demand.py', 'exec'), ns)
    return ns


MD = make_demand()
DATE = {'05-Dec Sat': '2026-12-05', '06-Dec Sun': '2026-12-06', '07-Dec Mon': '2026-12-07', '12-Dec Sat': '2026-12-12'}
REP = dict(sched={d: [] for d in DATE}, kpis=dict(week_end='2026-12-10'))      # 12-Dec = after the week end (overflow)
WEEK = ['05-Dec Sat', '06-Dec Sun', '07-Dec Mon']; ALL = list(DATE)


def days(BD):
    built = MD['workshop_days'](REP, DATE, BD)
    return built, MD['plan_days'](REP, DATE, BD, built)


class PlanDays(unittest.TestCase):
    def test_the_week_build_is_its_own_plan(self):
        self.assertEqual(days(dict(mode='week')), (WEEK, WEEK))
        self.assertEqual(days(dict(mode='all')), (ALL, ALL))

    def test_some_days_are_days_of_the_week(self):
        self.assertEqual(days(dict(mode='first', n=1)), (WEEK[:1], WEEK))
        self.assertEqual(days(dict(mode='dates', dates=['2026-12-07'])), (WEEK[2:], WEEK))

    def test_days_of_a_plan_of_the_whole_quantity(self):
        self.assertEqual(days(dict(mode='dates', dates=['2026-12-06'], plan='all')), (WEEK[1:2], ALL))
        # a chosen day after the week end is no day of the week plan: the plan is every scheduled day
        self.assertEqual(days(dict(mode='dates', dates=['2026-12-07', '2026-12-12'])), (['07-Dec Mon', '12-Dec Sat'], ALL))


if __name__ == '__main__':
    unittest.main()
