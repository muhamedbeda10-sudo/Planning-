"""D098 operator pattern library: an operator program whose pieces are in the block is reused (same shapes, any model),
with OUR part at the plan size at the operator's place; a program that breaks the edge, a mirrored or resized piece and
a piece matching two rows are handled; no file = no reuse. Usage: python tests/test_nest_patterns.py"""
import gzip, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan'))
import pandas as pd
from shapely.geometry import Polygon
import nest_patterns as NP


def _rect(x, y, w, h): return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


def _file(progs):
    d = tempfile.mkdtemp(); p = os.path.join(d, 'pat.json.gz')
    with gzip.open(p, 'wt', encoding='utf-8') as f: json.dump(dict(version=1, programs=progs), f)
    return p


# the operator's program: 3 plates 1200 x 780 stacked on a 1220 x 2440 sheet, 3 mm edge
GOOD = dict(id='op#1', W=1220, H=2440, plan=2, util=94.2, pieces=[
    dict(name='plate', area=1200 * 780, bw=1200, bh=780, outer=_rect(5, 5 + 800 * i, 1200, 780), holes=[]) for i in range(3)])
BAD = dict(GOOD, id='op#0', util=99.0, pieces=[dict(GOOD['pieces'][0], outer=_rect(0, 0, 1200, 780))] * 3)   # inside the 3 mm edge


class Cover(unittest.TestCase):
    def rows(self, qty):
        return pd.DataFrame([dict(rid=7, L=1200.0, W=780.0, area=1200.0 * 780, qty=qty, units=qty, outline=None)])

    def test_reuse(self):
        p = _file([BAD, GOOD])
        bins, left = NP.cover(self.rows(7), 1220, 2440, 3.0, 0.0, p)
        self.assertEqual(len(bins), 2)                     # 2 copies of the 3-plate program, BAD skipped (edge)
        self.assertEqual(left, {7: 1})                     # 1 plate left for the engine
        self.assertTrue(all(int(pl.key) == 7 and pl.geom is not None for b in bins for pl in b.placed))
        self.assertEqual(NP.programs_in(bins + [object()]), ['op#1 x2'])     # engine sheets carry no program

    def test_other_shape_or_no_file(self):
        p = _file([GOOD])
        R = pd.DataFrame([dict(rid=1, L=1200.0, W=700.0, area=1200.0 * 700, qty=6, units=6, outline=None)])   # another plate
        self.assertEqual(NP.cover(R, 1220, 2440, 3.0, 0.0, p)[0], [])
        self.assertEqual(NP.cover(self.rows(6), 1500, 3000, 3.0, 0.0, p)[0], [])                 # another sheet size
        self.assertEqual(NP.cover(self.rows(6), 1220, 2440, 3.0, 0.0, '/nonexistent.json.gz')[0], [])

    def test_mirror_is_not_reused(self):
        # an L-shaped part: the operator cut the right hand, the block has the left hand (same bbox and area)
        L_ = [[0, 0], [600, 0], [600, 200], [200, 200], [200, 700], [0, 700]]
        M_ = [[600 - x, y] for x, y in L_][::-1]
        op = lambda pts: dict(id='op#L', W=1220, H=2440, plan=1, util=50.0, pieces=[
            dict(name='L', area=Polygon(pts).area, bw=600, bh=700, outer=[[x + 10, y + 10] for x, y in pts], holes=[])])
        O = {'left': dict(outer=L_, holes=[])}
        R = pd.DataFrame([dict(rid=3, L=700.0, W=600.0, area=Polygon(L_).area, qty=2, units=2, outline='left')])
        self.assertEqual(NP.cover(R, 1220, 2440, 3.0, 0.0, _file([op(M_)]), O)[0], [])        # other hand: no reuse
        bins = NP.cover(R, 1220, 2440, 3.0, 0.0, _file([op(L_)]), O)[0]                       # same hand: reused
        self.assertEqual(len(bins), 2)
        self.assertLess(bins[0].placed[0].geom.symmetric_difference(Polygon([[x + 10, y + 10] for x, y in L_])).area, 1.0)

    def test_plan_size_is_cut(self):
        # the operator's plate is 1199.5 long (DXF rounding); the plan says 1200: our 1200 plate is placed, not 1199.5;
        # a plate 10 mm shorter (old drawing) is another part: not reused (D103: same part, same size)
        old = dict(GOOD, id='op#O', pieces=[dict(p, bw=1190, area=1190 * 780, outer=_rect(10, 5 + 800 * i, 1190, 780))
                                             for i, p in enumerate(GOOD['pieces'])])
        self.assertEqual(NP.cover(self.rows(3), 1220, 2440, 3.0, 0.0, _file([old]))[0], [])
        op = dict(GOOD, id='op#S', pieces=[dict(p, bw=1199.5, area=1199.5 * 780, outer=_rect(10, 5 + 800 * i, 1199.5, 780))
                                            for i, p in enumerate(GOOD['pieces'])])
        bins = NP.cover(self.rows(3), 1220, 2440, 3.0, 0.0, _file([op]))[0]
        self.assertEqual(len(bins), 1)
        x0, y0, x1, y1 = bins[0].placed[0].geom.bounds
        self.assertAlmostEqual(max(x1 - x0, y1 - y0), 1200.0, places=1)

    def test_piece_matching_two_rows(self):
        # piece A fits rows 1 and 2, piece B only row 1 (review 03-12: one assignment for the count and the sheet)
        R = pd.DataFrame([dict(rid=1, L=1200.0, W=780.0, area=1200.0 * 780, qty=1, units=1, outline=None),
                          dict(rid=2, L=1199.2, W=780.0, area=1199.2 * 780, qty=5, units=5, outline=None)])
        op = dict(GOOD, id='op#2', pieces=[dict(GOOD['pieces'][0], bw=1199.6, area=1199.6 * 780, outer=_rect(10, 5, 1199.6, 780)),
                                           dict(GOOD['pieces'][1], bw=1200.5, area=1200.5 * 780, outer=_rect(10, 805, 1200.5, 780))])
        bins, left = NP.cover(R, 1220, 2440, 3.0, 0.0, _file([op]))
        self.assertEqual(NP.programs_in(bins), ['op#2 x1'])
        self.assertEqual(sorted(int(p.key) for p in bins[0].placed), [1, 2])

    def test_thickness_and_switch(self):
        p = _file([dict(GOOD, thk=3.0)])
        R5 = self.rows(6).assign(thk=5.0)
        self.assertEqual(NP.cover(R5, 1220, 2440, 3.0, 0.0, p)[0], [])                         # a 3 mm program, 5 mm block
        self.assertEqual(len(NP.cover(R5.assign(thk=3.0), 1220, 2440, 3.0, 0.0, p)[0]), 2)
        on = NP.ON; NP.ON = False                                                              # NR36 = 0: off
        try: self.assertEqual(NP.cover(R5.assign(thk=3.0), 1220, 2440, 3.0, 0.0, p)[0], [])
        finally: NP.ON = on


if __name__ == '__main__':
    unittest.main()
