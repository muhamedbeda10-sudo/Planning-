# #450 (Beda 12-12, W50 8 mm review): a part's pieces split off from their group move next to it (nest_tidy).
import copy, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan'))
from shapely.geometry import box
import nest_engine as ne
import nest_tidy as NT
import nest_sparrow as NS


def sheet(pieces, W=1000, H=500, m=3.0):
    """[(key, x, y, w, h)] in sheet coordinates -> a Bin with those pieces (registered as the nest does: box + gap)"""
    b = ne.Bin(W, H, m=m)
    for k, x, y, w, h in pieces: b.put(k, x - m, y - m, w + ne.GAP, h + ne.GAP, False)
    return b


def shapes(b):
    return [box(p.x, p.y, p.x + p.w, p.y + p.h) for p in b.placed]


def no_overlap(b):
    S = shapes(b)
    return all(S[i].intersection(S[j]).area <= NS.OVERLAP_TOL for i in range(len(S)) for j in range(i + 1, len(S)))


class Tidy450(unittest.TestCase):
    def setUp(self):
        self.gap = ne.GAP; ne.GAP = 0.0          # D061 common line (nesting.py sets it from NR01 = 0)

    def tearDown(self):
        ne.GAP = self.gap

    def test_stray_piece_joins_its_row(self):
        b = sheet([('A', 3, 3, 100, 50), ('A', 103, 3, 100, 50), ('A', 203, 3, 100, 50), ('B', 3, 53, 400, 200), ('A', 800, 400, 100, 50)])
        used = b.used()
        self.assertEqual(NT.tidy(b), 1)
        a = [p for p in b.placed if p.key == 'A']
        self.assertEqual((round(a[-1].x), round(a[-1].y)), (303, 3))      # next to the row, touching (common line)
        self.assertAlmostEqual(b.used(), used)
        self.assertTrue(no_overlap(b))
        self.assertGreater(NT.common_line(shapes(b))[0], 0)
        self.assertTrue(all(f[2] > 0 and f[3] > 0 for f in b.free))       # free space worked out again

    def test_no_room_stays_put(self):
        # the row fills the sheet's width and B blocks the side: the stray A has nowhere to touch its row
        b = sheet([('A', 3, 3, 497, 50), ('A', 500, 3, 497, 50), ('B', 3, 53, 994, 300), ('A', 3, 400, 100, 50)], W=1000, H=500)
        before = [(p.x, p.y) for p in b.placed]
        self.assertEqual(NT.tidy(b), 0)
        self.assertEqual([(p.x, p.y) for p in b.placed], before)

    def test_all_or_nothing(self):
        # two split-off A pieces, room beside the row for one only: neither moves
        b = sheet([('A', 3, 3, 100, 50), ('A', 103, 3, 100, 50), ('C', 203, 3, 794, 50), ('B', 3, 53, 994, 397),
                   ('A', 3, 450, 100, 47), ('A', 103, 450, 100, 47)], W=1000, H=500)
        # the row's only free neighbour place: none (C and B close it); the split pair stays together where it is
        before = [(p.x, p.y) for p in b.placed]
        self.assertEqual(NT.tidy(b), 0)
        self.assertEqual([(p.x, p.y) for p in b.placed], before)

    def test_operator_program_pieces_never_move(self):
        b = sheet([('A', 3, 3, 100, 50), ('A', 800, 400, 100, 50)])
        b.program, b.program_n = 'op.nsds#1', 2
        self.assertEqual(NT.tidy(b), 0)
        b2 = sheet([('A', 3, 3, 100, 50), ('A', 103, 3, 100, 50), ('X', 300, 300, 50, 50), ('X', 3, 200, 50, 50), ('X', 53, 200, 50, 50)])
        b2.program, b2.program_n = 'op.nsds#1', 2                       # the X pieces came later (pull-ahead): they may move
        self.assertEqual(NT.tidy(b2), 1)
        self.assertEqual([(round(p.x), round(p.y)) for p in b2.placed[:2]], [(3, 3), (103, 3)])

    def test_same_sheet_same_result(self):
        b = sheet([('A', 3, 3, 100, 50), ('A', 103, 3, 100, 50), ('A', 700, 300, 100, 50), ('A', 500, 400, 100, 50)])
        c = copy.deepcopy(b)
        NT.tidy(b); NT.tidy(c)
        self.assertEqual(b.signature(), c.signature())

    def test_piece_in_a_hole_stays(self):
        b = sheet([('A', 3, 3, 100, 50), ('A', 103, 3, 100, 50), ('F', 400, 200, 300, 250), ('A', 500, 300, 100, 50)])
        b.placed[2].geom = box(400, 200, 700, 450).difference(box(450, 250, 650, 400))       # a frame holding the stray A
        self.assertEqual(NT.tidy(b), 0)

    def test_part_gap_kept_and_it_ends(self):
        ne.GAP = 5.0
        b = sheet([('A', 3, 3, 100, 50), ('A', 108, 3, 100, 50), ('A', 800, 400, 100, 50)])
        self.assertEqual(NT.tidy(b), 1)
        S = shapes(b)
        self.assertAlmostEqual(min(S[2].distance(S[0]), S[2].distance(S[1])), 5.0, delta=0.1)

    def test_group_that_cannot_all_move_is_put_back_whole(self):
        # a stray pair of A: one free place beside the row (103, 3), none for the second piece -> neither moves
        b = sheet([('A', 3, 3, 100, 50), ('A', 3, 53, 100, 50), ('E', 203, 3, 794, 50), ('C', 103, 53, 894, 50),
                   ('D', 3, 103, 994, 300), ('A', 800, 420, 100, 50), ('A', 700, 420, 100, 50)], W=1000, H=500)
        before = [(p.x, p.y, p.w, p.h, hasattr(p, 'geom')) for p in b.placed]
        self.assertEqual(NT.tidy(b), 0)
        self.assertEqual([(p.x, p.y, p.w, p.h, hasattr(p, 'geom')) for p in b.placed], before)

    def test_common_line_length(self):
        b = sheet([('A', 3, 3, 100, 50), ('A', 103, 3, 100, 50), ('B', 3, 53, 200, 40)])
        self.assertAlmostEqual(NT.common_line(shapes(b))[0], 50 + 200, delta=1)


if __name__ == '__main__':
    unittest.main()
