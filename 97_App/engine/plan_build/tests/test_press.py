# D246: no two cuts a hair apart on a final sheet (nest_tidy.press), on true shapes and on a full sheet.
import os, sys, unittest
from shapely import affinity
from shapely.geometry import Polygon, box
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan'))
import nest_engine as ne, nest_sparrow_adapter as nsa, nest_tidy as NT, nest_ways as NW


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


if __name__ == '__main__': unittest.main()
