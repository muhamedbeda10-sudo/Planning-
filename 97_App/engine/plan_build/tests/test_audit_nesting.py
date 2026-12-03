"""Tests of the 03-12 audit fixes in nesting / release check (exit code 0 = pass):
   release item 11   a thin overlap (0.08 mm wide, 0.8 mm2) fails although the box overlap is under 0.11 mm
   cache key         a part with a hole and the same outline without it get different cache keys
   sheet signature   an asymmetric part turned 180 deg in the same rectangle is another sheet (not one repeated drawing)
   zero_extra        a layout inside the plan's issue is chosen; the cap is reported"""
import ast, os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); PLAN = os.path.join(os.path.dirname(HERE), 'plan')
sys.path.insert(0, PLAN)
import shapely
from shapely import affinity
import nest_engine as ne, nest_modes as NM


def _release_fn():
    """pair_violation from release_check2.py (a script: only that function is taken)"""
    src = open(os.path.join(PLAN, 'release_check2.py'), encoding='utf-8').read()
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == 'pair_violation')
    g = {}; exec(compile(ast.Module([fn], []), 'release_check2', 'exec'), g)
    return g['pair_violation']


class AuditNesting(unittest.TestCase):
    def test_thin_overlap_fails(self):
        pv = _release_fn()
        a, b = (0, 0, 100, 10), (99.92, 0, 100, 10)                          # 0.08 mm wide, 10 mm high = 0.8 mm2
        self.assertTrue(pv(0.0, 0.01, a, b))
        self.assertFalse(pv(0.0, 0.01, (0, 0, 100, 10), (100, 0, 100, 10)))  # common line: touching is allowed
        ga = shapely.box(0, 0, 100, 10); gb = shapely.box(99.92, 0, 199.92, 10)
        self.assertTrue(pv(0.0, 0.01, a, b, ga, gb))
        self.assertFalse(pv(0.0, 0.01, a, b, ga, affinity.translate(gb, 0.08, 0)))
        self.assertTrue(pv(5.0, 0.01, (0, 0, 10, 10), (12, 0, 10, 10)))      # gap rule: 2 mm < 5 mm
        self.assertFalse(pv(5.0, 0.01, (0, 0, 10, 10), (15, 0, 10, 10)))

    def test_cache_key_sees_holes(self):
        try:
            import nest_sparrow_adapter as nsa, nest_sparrow as NS
        except Exception as e:
            self.skipTest(f'spyrrow not installed: {e}')
        outer = [(0, 0), (100, 0), (100, 60), (0, 60)]
        a = NS.make_part('1', outer, [])
        b = NS.make_part('1', outer, [[(20, 20), (40, 20), (40, 40), (20, 40)]])
        self.assertNotEqual(nsa._shape_sig(a), nsa._shape_sig(b))
        self.assertEqual(nsa._shape_sig(a), nsa._shape_sig(NS.make_part('1', outer, [])))

    def test_signature_sees_rotation(self):
        L = shapely.Polygon([(0, 0), (100, 0), (100, 10), (10, 50), (0, 50)])     # asymmetric in its 100 x 50 box
        R = affinity.rotate(L, 180, origin=(50, 25))
        def sheet(g):
            b = ne.Bin(1220, 2440); p = ne.Placed('1', 0, 0, 100, 50, False); p.geom = g; b.placed.append(p); return b
        self.assertNotEqual(sheet(L).signature(), sheet(R).signature())
        self.assertEqual(sheet(L).signature(), sheet(shapely.Polygon(L.exterior.coords)).signature())
        self.assertNotEqual(abs(L.symmetric_difference(R).area), 0)

    def test_zero_extra_cap(self):
        s = dict(nest_mode='hybrid_repeat', repeat_extra_max='max(1,3%)', cut_path='off', sheet_limit='zero_extra', issue_cap=1)
        base = dict(name='hybrid', sheets=2, programs=2, net_mm=None)
        c, why = NM.choose(base, [dict(name='unit_repeat_1', sheets=1, programs=1, net_mm=None)], s)
        self.assertEqual(c['name'], 'unit_repeat_1'); self.assertIn('zero_extra', why)
        c, _ = NM.choose(base, [dict(name='unit_repeat_1', sheets=2, programs=1, net_mm=None)], s)
        self.assertLessEqual(c['sheets'], 2)                                    # nothing fits: the build flags it (cap_exceeded)


if __name__ == '__main__':
    unittest.main()
