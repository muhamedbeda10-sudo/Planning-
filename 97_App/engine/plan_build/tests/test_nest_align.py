# #501 (Beda 12-12, W50 review: "#339 / #340 / #341 mixed long and across"): a rectangular part's pieces are laid out in rows
# of one turn (nest_tidy.align), kept only if every piece fits and the common line grows.
import copy, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan'))
from shapely.geometry import Polygon
import nest_engine as ne
import nest_tidy as NT
from test_nest_tidy import sheet, shapes, no_overlap


def turns(b, key):
    return {p.w > p.h for p in b.placed if p.key == key}


class Align501(unittest.TestCase):
    def setUp(self):
        self.gap = ne.GAP; ne.GAP = 0.0          # D061 common line (nesting.py sets it from NR01 = 0)

    def tearDown(self):
        ne.GAP = self.gap

    def mixed(self):
        # part A 100 x 50: a row of four lying, then three standing scattered beside a big B
        return sheet([('B', 3, 3, 400, 300)] + [('A', 403 + 100 * k, 3, 100, 50) for k in range(4)]
                     + [('A', 403, 103, 50, 100), ('A', 503, 153, 50, 100), ('A', 653, 203, 50, 100)], W=1000, H=500)

    def test_mixed_part_laid_in_rows_of_one_turn(self):
        b = self.mixed(); used = b.used(); cl0 = NT.common_line(shapes(b))[0]
        self.assertGreater(NT.align(b), 0)
        self.assertEqual(len(turns(b, 'A')), 1)                          # one turn for the whole part
        self.assertGreater(NT.common_line(shapes(b))[0], cl0)
        self.assertTrue(no_overlap(b))
        self.assertTrue(all(3 - 1e-6 <= p.x and p.x + p.w <= 997 + 1e-6 and 3 - 1e-6 <= p.y and p.y + p.h <= 497 + 1e-6 for p in b.placed))
        self.assertAlmostEqual(b.used(), used)
        self.assertEqual([round(p.x) for p in b.placed if p.key == 'B'], [3])  # B (one way already) did not need to move
        self.assertTrue(all(f[2] > 0 and f[3] > 0 for f in b.free))       # free space worked out again

    def test_same_sheet_same_result(self):
        a, b = self.mixed(), self.mixed()
        NT.align(a); NT.align(b)
        self.assertEqual([(p.key, p.x, p.y, p.w, p.h) for p in a.placed], [(p.key, p.x, p.y, p.w, p.h) for p in b.placed])

    def test_one_way_already_left_alone(self):
        b = sheet([('A', 3 + 100 * k, 3, 100, 50) for k in range(5)], W=1000, H=500)
        before = [(p.x, p.y, p.w, p.h) for p in b.placed]
        self.assertEqual(NT.align(b), 0)
        self.assertEqual([(p.x, p.y, p.w, p.h) for p in b.placed], before)

    def test_no_room_stays_put(self):
        # the standing A fills the gap between two full-width parts: lying down it cannot fit, nothing changes
        b = sheet([('A', 3, 3, 100, 50), ('A', 103, 3, 100, 50), ('C', 203, 3, 794, 50), ('B', 3, 53, 944, 444),
                   ('A', 947, 53, 50, 100), ('A', 947, 153, 50, 100)], W=1000, H=500)
        before = [(p.x, p.y, p.w, p.h) for p in b.placed]
        self.assertEqual(NT.align(b), 0)
        self.assertEqual([(p.x, p.y, p.w, p.h) for p in b.placed], before)

    def test_a_piece_cut_to_another_shape_never_moves(self):
        # A is cut as a triangle (its drawing), placed as a box: it is not a rectangle, so align leaves it
        b = self.mixed(); before = [(p.x, p.y, p.w, p.h) for p in b.placed]
        tri = lambda p: Polygon([(p.x, p.y), (p.x + p.w, p.y), (p.x, p.y + p.h)])
        self.assertEqual(NT.align(b, cut=lambda p: tri(p) if p.key == 'A' else NT._shape(p)), 0)
        self.assertEqual([(p.x, p.y, p.w, p.h) for p in b.placed], before)

    def test_operator_program_pieces_never_move(self):
        b = self.mixed(); b.program = 'X.nsds#1'; b.program_n = len(b.placed)
        before = [(p.x, p.y, p.w, p.h) for p in b.placed]
        self.assertEqual(NT.align(b), 0)
        self.assertEqual([(p.x, p.y, p.w, p.h) for p in b.placed], before)


if __name__ == '__main__':
    unittest.main()
