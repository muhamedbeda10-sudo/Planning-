"""D098 operator pattern library: an operator program whose pieces are in the block is reused (same shapes, any model);
a program that breaks the edge is skipped; no file = no reuse. Usage: python tests/test_nest_patterns.py"""
import gzip, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan'))
import pandas as pd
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
        return pd.DataFrame([dict(rid=7, L=1200.0, W=780.0, area=1200.0 * 780, qty=qty, units=qty)])

    def test_reuse(self):
        p = _file([BAD, GOOD])
        bins, left, used = NP.cover(self.rows(7), 1220, 2440, 3.0, 0.0, p)
        self.assertEqual(len(bins), 2)                     # 2 copies of the 3-plate program, BAD skipped (edge)
        self.assertEqual(left, {7: 1})                     # 1 plate left for the engine
        self.assertEqual(used, ['op#1 x2'])
        self.assertTrue(all(int(pl.key) == 7 and pl.geom is not None for b in bins for pl in b.placed))
        self.assertEqual(NP.programs_in(bins + [object()]), ['op#1 x2'])     # engine sheets carry no program

    def test_other_shape_or_no_file(self):
        p = _file([GOOD])
        R = pd.DataFrame([dict(rid=1, L=1200.0, W=700.0, area=1200.0 * 700, qty=6, units=6)])   # another plate
        self.assertEqual(NP.cover(R, 1220, 2440, 3.0, 0.0, p)[0], [])
        self.assertEqual(NP.cover(self.rows(6), 1500, 3000, 3.0, 0.0, p)[0], [])                 # another sheet size
        self.assertEqual(NP.cover(self.rows(6), 1220, 2440, 3.0, 0.0, '/nonexistent.json.gz')[0], [])


if __name__ == '__main__':
    unittest.main()
