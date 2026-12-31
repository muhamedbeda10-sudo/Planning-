# D264: the round holes of a part lie beside the shape that is nested; the figures of a nesting count them all the same.
import math, os, sys, unittest
from types import SimpleNamespace as NS
from unittest import mock
import pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan'))
import free_nest, nest_engine as ne, nesting

PLATE = dict(bbox=[300, 200], outer=[(0, 0), (300, 0), (300, 200), (0, 200)], holes=[[(20, 20), (40, 20), (40, 40), (20, 40)]], circles=[[150, 100, 20], [60, 60, 8]])


class RoundHoles(unittest.TestCase):
    def block(self):
        b = ne.Bin(1220, 2440, m=3.0); b.put(1, 0, 0, 300, 200, False); b.put(2, 400, 0, 300, 200, False)
        rows = pd.DataFrame([dict(no=n, outline=o, model='M', assy='TN', grp='', part='P', L=300.0, W=200.0, filler=0, conf='') for n, o in ((1, 'plate'), (2, None))])
        return dict(day='Mon', tab='Mon N01', machine='Bodor 1', mat='MS HR', thk=5.0, size='1220x2440', W=1220, H=2440, rows=rows, util=0.1, bins=[b, b, b], lay=[(b, 3)])

    def test_they_are_counted_and_measured(self):
        n, mm = nesting.round_holes(PLATE); self.assertEqual(n, 2); self.assertAlmostEqual(mm, 2 * math.pi * 28); self.assertEqual(nesting.round_holes(None), (0, 0))
        with mock.patch.object(nesting, 'library', lambda: NS(O={'plate': PLATE})), mock.patch.object(nesting, 'TRUE_SHAPES', True):
            d = nesting.placements([self.block()]); self.assertEqual(list(d.round_n), [2, 0]); self.assertEqual(list(d.round_mm), [round(mm, 1), 0.0])
            self.assertEqual(len(nesting.placements([])), 0)

    def test_a_free_nesting_says_them(self):
        f = free_nest.figures([self.block()], {'plate': PLATE}); self.assertEqual(f['pierces'], 3 * (2 + 2 + 1))
        self.assertAlmostEqual(f['cut_m'], 3 * (1000 + 80 + 2 * math.pi * 28 + 1000) / 1000, delta=0.06)


if __name__ == '__main__': unittest.main()
