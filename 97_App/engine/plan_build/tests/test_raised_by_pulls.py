"""Release check item 9, "pull raised sheets to issue": the base plan without the pulls is nested only for the blocks a pull went
into and that issue more sheets than their own rows ask for (B3); a block that issues more for its pulls is still found.
Usage: python -m pytest 97_App/engine/plan_build/tests/test_raised_by_pulls.py"""
import ast, math, os, sys, unittest
from unittest import mock
import pandas as pd
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan', 'release_check2.py')


def _fn():
    tree = ast.parse(open(SRC, encoding='utf-8').read())
    g = dict(math=math); exec(compile(ast.Module([n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'raised_by_pulls'], []), SRC, 'exec'), g)
    return g['raised_by_pulls']


def plan(**sheets):
    """rows of three blocks: A and B on Tue, C on Wed, with these sheets each"""
    at = dict(A=('Tue', 'BOD1', 'CS', 4.0), B=('Tue', 'BOD1', 'CS', 6.0), C=('Wed', 'BOD2', 'SS', 4.0))
    return pd.DataFrame([dict(zip(('day', 'machine', 'mat', 'thk'), at[k]), size='1500x3000', sheets=v) for k, v in sheets.items()])


PULL = ['Tue', 'Wed', 'BOD1', 'CS', '4', '1500x3000', 'M', 'SO', 'MO', 'AS', 'P1', 2, 0.2, '']      # a ledger row: into A


class Raised(unittest.TestCase):
    def check(self, before, now, pulls, drawn=None):
        """drawn = the base plan after its drawing raised it (None: as it was)"""
        self.asked = []
        def base(X):
            self.asked.append(sorted(zip(X.day, X.thk))); D = X if drawn is None else drawn
            return D[[k in self.asked[-1] for k in zip(D.day, D.thk)]]
        return _fn()(before, now, pulls, base)

    def test_a_block_raised_by_its_pulls_is_found(self):
        bad = self.check(plan(A=1.8, B=3.0, C=1.0), plan(A=2.1, B=3.0, C=1.0), [PULL])
        self.assertEqual(bad, [('pull raised sheets to issue', ('Tue', 'CS', 4.0, '1500x3000'), 2, 3)])
        self.assertEqual(self.asked, [[('Tue', 4.0)]])      # only the block of the pull was nested again

    def test_pulls_that_fit_the_sheets_pass_without_a_nest(self):
        self.assertEqual(self.check(plan(A=1.8, B=3.0), plan(A=2.0, B=3.0), [PULL]), []); self.assertEqual(self.asked, [])

    def test_a_block_raised_by_its_own_drawing_is_nested_again_and_passes(self):
        self.assertEqual(self.check(plan(A=1.8, B=3.0), plan(A=3.0, B=3.0), [PULL], drawn=plan(A=3.0, B=3.0)), []); self.assertEqual(self.asked, [[('Tue', 4.0)]])
        self.assertEqual(self.check(plan(A=1.8), plan(A=4.0), [PULL], drawn=plan(A=3.0))[0][2:], (3, 4))      # and the pulls' own sheet on top of it is found

    def test_a_drawing_never_lowers_the_sheets_of_its_rows(self):
        """what the check rests on when it does not nest a block again: rows of a real plan, nested with rectangles"""
        sys.path.insert(0, os.path.dirname(SRC)); import nesting
        L = pd.read_pickle(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures', 'L_base_app_pLAN1_06_07Dec.pkl'))
        with mock.patch.object(nesting, 'TRUE_SHAPES', False): W = nesting.build(L, pull=False)[1]
        own, now = (X.groupby(['day', 'machine', 'mat', 'thk', 'size']).sheets.sum().round(2) for X in (L, W))
        self.assertEqual(set(own.index), set(now.index)); self.assertTrue((now >= own).all()); self.assertTrue((now > own).any())      # some were raised

    def test_a_new_sheet_size_in_the_block_is_found(self):
        self.assertEqual(self.check(plan(A=1.8), pd.concat([plan(A=1.8), plan(A=0.4).assign(size='1220x2440')]), [PULL]), [('pull raised sheets to issue', ('Tue', 'CS', 4.0, '1220x2440'), 0, 1)])

    def test_a_block_that_was_not_there_before_its_pulls_is_found(self):
        self.assertEqual(self.check(plan(B=3.0), plan(A=0.4, B=3.0), [PULL]), [('pull raised sheets to issue', ('Tue', 'CS', 4.0, '1500x3000'), 0, 1)]); self.assertEqual(self.asked, [])

    def test_a_block_without_pulls_is_not_this_items(self): self.assertEqual(self.check(plan(A=1.0, B=3.0), plan(A=1.0, B=4.0), [PULL]), [])

    def test_no_pulls_no_nesting(self): self.assertEqual(self.check(plan(A=1.0), plan(A=2.0), []), []); self.assertEqual(self.asked, [])

    def test_the_check_asks_it_with_the_days_made(self):      # the function is of no use when the check does not read it
        src = open(SRC, encoding='utf-8').read()
        self.assertIn('res[9] += raised_by_pulls(LB, L, PLG_IN, ', src); self.assertIn('PLG_IN = ', src)


if __name__ == '__main__':
    unittest.main()
