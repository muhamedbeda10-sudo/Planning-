"""G6 on real drawings. They are private and are not in the repository: this file names none of them.
Runs only with NESTLAB_FIXTURES (see test_g1_factory.py). The drawings of one folder tree are compared with each other."""
import os
import sys
import unittest
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

from nestlab.geometry import connect, identify, measure, read_drawing, recognise # noqa: E402
from test_g1_factory import FIXTURES, files                            # noqa: E402


@unittest.skipUnless(FIXTURES and os.path.isdir(FIXTURES), 'NESTLAB_FIXTURES is not set: no private drawings to read')
class FactoryIdentity(unittest.TestCase):
    def test_the_drawings_of_each_order(self):
        orders = defaultdict(list)
        for path in files():
            if path.lower().endswith('.dwg'): orders[os.path.relpath(path, FIXTURES).split(os.sep)[1]].append(path)
        self.assertTrue(orders)
        for order, paths in orders.items():
            with self.subTest(order=order):
                f = identify([measure(recognise(connect(read_drawing(p)))) for p in paths])
                self.assertEqual(sum(len(k.members) for k in f.kinds) + len(f.not_compared), sum(len(s.parts) for s in f.sheets))
                of = lambda r: f.sheets[r.sheet].parts[r.part].measures
                for k in f.kinds:                                      # numbers that do not come from the comparison agree
                    a = of(k.members[0])
                    for r in k.members[1:]:
                        b = of(r)
                        self.assertEqual(a.holes, b.holes)
                        self.assertAlmostEqual(a.net_area, b.net_area, delta=f.tol * a.cut_length)
                        self.assertAlmostEqual(a.cut_length, b.cut_length, delta=0.01 + a.cut_length * 1e-3)
                for x in f.near: self.assertTrue(x.differences)
                if len(paths) > 1: self.assertTrue(any(len({r.sheet for r in k.members}) > 1 for k in f.kinds))


if __name__ == '__main__':
    unittest.main()
