"""D091 kit size (Beda 03-12, Q2): the unit repeat chooses how many units one repeat kit holds, the size that needs the
fewest sheets (the operator cuts 3 units per 3 mm sheet, 3 units on two 5 mm sheets). Block-level test with the rectangle
engine (seconds, no Nestbolt). Usage: python tests/test_kit_size.py   (exit code 0 = pass)"""
import os, sys, math, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); PLAN = os.path.join(os.path.dirname(HERE), 'plan')
sys.path.insert(0, PLAN)
import pandas as pd
import nest_modes as NM


class KitSizes(unittest.TestCase):
    def test_order_by_bound(self):
        # one unit = 0.59 sheet (12003E16M15 5 mm): 3 units fit 2 sheets -> 50 sheets for 75 units; 1 or 2 units -> 75
        order = NM.kit_sizes(0.59, 75, 1.0)
        ks = [k for _, k in order]
        self.assertEqual(ks[:2], [3, 6])                       # lowest bound first, then the smaller kit
        self.assertEqual(dict((k, lb) for lb, k in order)[3], 50)
        self.assertEqual(dict((k, lb) for lb, k in order)[1], 75)
        self.assertTrue(all(k <= 75 for k in ks) and max(ks) <= 6)   # up to about 4 sheets of pieces
        self.assertEqual(NM.kit_sizes(2.5, 4, 1.0), [(12, 1)])         # one unit already fills 4 sheets: 1 only
        self.assertEqual([k for _, k in NM.kit_sizes(0.1, 2, 1.0)], [2, 1])   # never more than the units

    def test_best_kit(self):
        c = [dict(name='unit_repeat_1', k=1, sheets=75, programs=1), dict(name='unit_repeat_3', k=3, sheets=50, programs=2),
             dict(name='unit_repeat_6', k=6, sheets=50, programs=3)]
        self.assertEqual(NM.best_kit(c)['k'], 3)
        self.assertEqual(NM.best_kit([dict(c[2], programs=2), c[1]])['k'], 3)   # tie -> smaller kit
        self.assertIsNone(NM.best_kit([]))

    def test_search_stops_at_bound(self):
        rows = [dict(rid=0, model='M', mo='MO1', units=75, qty=75, pull_from='', assy='TC', part='p')]
        seen, bound = [], {k: lb for lb, k in NM.kit_sizes(0.59, 75, 1.0)}
        def layout(k):                                           # a solver that reaches each bound exactly
            seen.append(k); return dict(k=k, sheets=bound[k], programs=1)
        best, tried = NM.search_kit(rows, {0: 0.59}, 1.0, layout)
        self.assertEqual(best['k'], 3)
        self.assertEqual(seen[0], 3)                             # lowest bound first
        self.assertTrue(all(bound[k] <= 50 for k in seen))   # nothing above the best
        self.assertEqual(NM.search_kit([dict(rows[0], pull_from='D2')], {0: 0.59}, 1.0, layout), (None, []))

    def test_modes(self):
        self.assertEqual(NM.repeat_ks('unit_repeat_best'), (NM.BEST,))
        self.assertEqual(NM.repeat_ks('hybrid_repeat'), (NM.BEST,))
        self.assertEqual(NM.repeat_ks('unit_repeat_1'), (1,))
        self.assertEqual(NM.NEST_METHODS['operator']['nest_mode'], 'unit_repeat_best')
        self.assertEqual(NM.NEST_METHODS['repeat_fill']['nest_mode'], 'unit_repeat_best')


class BlockSeam(unittest.TestCase):
    """nesting._nest on a block of 6 units, one 1200 x 780 piece per unit: one unit per sheet = 6 sheets,
    3 units stacked fill a 1220 x 2440 sheet -> 2 sheets with a kit of 3 units."""
    def test_block_picks_three_units(self):
        import nesting
        # rectangles (fast, no Nestbolt) and nest_mode unit_repeat_best, patched on the module only for this test so the
        # other tests in the run keep the default settings
        keep_mode = (nesting.TRUE_SHAPES, nesting.NM_KS, nesting.NSET)
        nesting.TRUE_SHAPES, nesting.NM_KS = False, NM.repeat_ks('unit_repeat_best')
        nesting.NSET = dict(nesting.NSET, nest_mode='unit_repeat_best')
        rows = {0: dict(rid=0, model='M', so='S', mo='MO1', assy='TC', grp='TC', part='plate (1200x780)', units=6, qty=6,
                        sheets=6.0, filler=False, pull_from='', L=1200.0, W=780.0, area=1200.0 * 780, outline=None, conf='High', src='test')}
        keep = nesting._row
        nesting._row = lambda lib, r, t: rows[int(r.rid)]
        try:
            bk = nesting._nest(nesting.Library(), 'D1', 'Bodor', 'MS HR', 5.0, '1220x2440', pd.DataFrame({'rid': [0]}))
        finally:
            nesting._row = keep
            nesting.TRUE_SHAPES, nesting.NM_KS, nesting.NSET = keep_mode
        self.assertEqual(len(bk['bins']), 2)
        self.assertEqual(bk['nest_choice']['layout'], 'unit_repeat_3')
        self.assertEqual(sum(len(b.placed) for b in bk['bins']), 6)


if __name__ == '__main__':
    unittest.main()
