# D250: no two cuts a hair apart on a final sheet (nest_tidy.press), on true shapes and on a full sheet.
import copy, os, sys, unittest
from shapely import affinity
from shapely.geometry import Polygon, box, Point
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan'))
import nest_dxf as X, nest_engine as ne, nest_pairs as NPR, nest_sparrow_adapter as nsa, nest_tidy as NT, nest_ways as NW


def sheet(pieces):
    """a sheet of pieces that stand there by their boxes alone, as the pull-ahead puts them, and the shapes they are cut to"""
    b = ne.Bin(1220, 2440, m=3.0); shapes = {}
    for k, g in enumerate(pieces):
        x0, y0, x1, y1 = g.bounds; b.put(k, x0 - 3, y0 - 3, x1 - x0, y1 - y0, False); shapes[k] = affinity.translate(g, -x0, -y0)
    return b, lambda p: p.geom if getattr(p, 'geom', None) is not None else affinity.translate(shapes[p.key], p.x, p.y)


class Press(unittest.TestCase):
    def setUp(self): self.gap, ne.GAP = ne.GAP, 0.0
    def tearDown(self): ne.GAP = self.gap

    def pressed(self, pieces, least=None):
        b, cut = sheet(pieces); n = NT.press(b, cut, least)
        return n, b, nsa.check([b], {k: 1 for k in range(len(pieces))}), NW.strips([cut(p) for p in b.placed])

    def test_a_piece_in_the_open_corner_of_another_is_no_overlap(self):
        """an L and a small part in its corner, both without a shape of their own on the sheet: moved by the true shapes, checked by them too"""
        L = Polygon([(3, 3), (303, 3), (303, 103), (103, 103), (103, 303), (3, 303)])
        n, b, bad, left = self.pressed([L, box(104, 104, 303, 303)])
        self.assertEqual((n > 0, bad, left, b.m), (True, [], [], 3.0))

    def test_a_full_sheet_gives_up_some_of_its_edge(self):
        across = [box(3, 3, 610, 1000) - box(608.6, 100, 611, 900) - box(0, 100, 4.4, 900), box(610, 3, 1217, 1000)]
        self.assertTrue(NW.strips(across))
        n, b, bad, left = self.pressed(across); self.assertTrue(left)
        n, b, bad, left = self.pressed(across, 0.5); self.assertEqual((n > 0, bad, left, b.m), (True, [], [], 1.0))
        n, b, bad, left = self.pressed(across, 2.9); self.assertTrue(left); self.assertEqual((bad, b.m), ([], 3.0))

    def test_the_round_holes_go_with_their_piece(self):
        """a learned outline keeps them beside its shape: they were lost with the first piece of the sheet that moved"""
        o = dict(bbox=[300, 200], outer=[(0, 0), (300, 0), (300, 200), (40, 200), (0, 160)], holes=[], circles=[[150, 100, 20], [60, 60, 8]])
        b = ne.Bin(1220, 2440, m=3.0); b.put(1, 0, 0, 300, 200, False); b.put(2, 300.8, 0, 300, 200, False); at = lambda p: X._placed_shape(p, o)[1]
        was = [[(x - p.x, y - p.y, r) for x, y, r in at(p)] for p in b.placed]
        self.assertTrue(NT.press(b, lambda p: X._placed_shape(p, o)[0], 0.5, at))
        for p, w in zip(b.placed, was):
            self.assertIsNotNone(p.geom); self.assertEqual(len(at(p)), 2)
            for c, d in zip(at(p), w):
                for u, v in zip(c, (d[0] + p.x, d[1] + p.y, d[2])): self.assertAlmostEqual(u, v, 6)

    def test_the_round_holes_of_a_true_shape_are_drawn(self):
        """a piece laid by its true shape came into the file without the round holes that stand beside its outline, and nothing said so"""
        import types
        o = dict(bbox=[300, 200], outer=[(0, 0), (300, 0), (300, 200), (40, 200), (0, 160)], holes=[], circles=[[150, 100, 20], [60, 60, 8]]); P = Polygon(o['outer'])
        for th, k in ((0, 1), (90, 1), (201.5, 1), (90, 1.05)):          # k: nested at the plan's size, longer than the outline
            f = lambda g: affinity.translate(affinity.rotate(affinity.scale(g, k, 1, origin=(0, 0)), th, origin=(0, 0)), 700, 900)
            p = types.SimpleNamespace(key=1, geom=f(P)); row = types.SimpleNamespace(L=300 * k, W=200, outline='cyp:P'); x = X.piece(p, row, {'cyp:P': o})
            self.assertEqual((x['exact'], len(x['circles'])), (False, 2)); self.assertNotIn('holes', x['reason'])
            for (cx, cy, r), (ox, oy, q) in zip(x['circles'], o['circles']):
                c = f(Point(ox, oy)); self.assertAlmostEqual(cx, c.x, 3); self.assertAlmostEqual(cy, c.y, 3); self.assertAlmostEqual(r, q * (k + 1) / 2, 6)
        x = X.piece(types.SimpleNamespace(key=1, geom=box(0, 0, 300, 200)), row, {'cyp:P': o})
        self.assertEqual(x['circles'], []); self.assertIn('2 of its holes not in this file', x['reason'])

    def test_the_round_holes_turn_with_the_windows(self):
        """a plate fits its own outer line half round too, and one that is nearly square fits it a quarter round when it is pulled: neither may put a hole elsewhere"""
        sq = lambda w, h: [(0, 0), (w, 0), (w, h), (0, h)]
        window = dict(bbox=[600, 200], outer=sq(600, 200), holes=[[(50, 60), (150, 60), (150, 120), (50, 120)]], circles=[[300, 40, 9], [520, 150, 6]])
        square = dict(bbox=[500, 499.6], outer=sq(500, 499.6), holes=[[(50, 60), (150, 60), (150, 120), (50, 120)]], circles=[[300, 40, 9]])
        nearly = dict(bbox=[1034, 984], outer=sq(1034, 984), holes=[], circles=[[100, 60, 9], [800, 60, 9], [100, 700, 6]])
        for o, k in ((window, 1), (window, 1.03), (square, 1), (nearly, 1), (nearly, 1.02)):
            P = X._poly(o); far = lambda C: sorted(round(Point(a[:2]).distance(Point(b[:2])), 2) for i, a in enumerate(C) for b in C[:i])
            for th in (0, 90, 180, 270, 33.3):
                f = lambda g: affinity.translate(affinity.rotate(affinity.scale(g, k, 1, origin=(0, 0)), th, origin=(0, 0)), 700, 900); C = X._beside(o, f(P))
                want = [f(Point(x, y)) for x, y, _ in o['circles']]
                if o['holes']: self.assertTrue(all(w.distance(Point(c[:2])) < 0.01 for w, c in zip(want, C)) and len(C) == len(want), (th, k))
                else: self.assertEqual(far(C), far([(w.x, w.y) for w in want]), (th, k))          # without a window half round is the same part

    def test_a_hair_of_exactly_a_tenth_is_one_line(self):
        """laid until it touches at one end, 0.1 open at the other: said to be two cuts for the last digit of the numbers, and written as two"""
        a, b = box(100, 100, 1300, 300), Polygon([(100, 300), (1300, 300.1 + 4e-10), (1300, 500), (100, 500)])
        self.assertEqual(NW.strips([a, b]), [])
        self.assertEqual(NW.strips([a, affinity.translate(box(100, 300, 1300, 500), 0, 2 - 4e-10)]), [])       # room for two cuts
        self.assertEqual(len(NW.strips([a, affinity.translate(box(100, 300, 1300, 500), 0, 0.11)])), 1)

    def test_a_program_sheet_keeps_its_edge(self):
        b, cut = sheet([box(3, 3, 610, 1000), box(610.8, 3, 1217, 1000)]); b.program, b.program_n = 'P1', 1
        NT.press(b, cut, 0.5); self.assertEqual(b.m, 3.0)

    def test_the_copies_of_a_sheet_have_pairs_of_their_own(self):
        """laid again together, a pair that two copies shared counted once: its pieces were lost"""
        pair = NPR.pair_of(Polygon([(0, 0), (700, 0), (0, 500)]), 0.0, NPR.GAIN); b = ne.first_fit(ne.pieces(1, 700.0, 500.0, 2, pair), 1220, 2440)[0]
        two = [copy.deepcopy(b), copy.deepcopy(b)]; self.assertEqual(len(ne.unplace([p for x in two for p in x.placed])), 2)
        self.assertEqual(len(ne.unplace(two[0].placed)), 1); self.assertIs(two[0].placed[0].geom, b.placed[0].geom)


if __name__ == '__main__': unittest.main()
