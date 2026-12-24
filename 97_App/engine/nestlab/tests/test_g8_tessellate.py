"""G8: the polygon holds the true part, its holes are never too large, and it is no farther off than it says."""
import math
import os
import random
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

import shapely                                                         # noqa: E402
from nestlab.geometry import Arc, Circle, Ellipse, Line, Polyline, Spline, connect, measure, outer_bound, recognise      # noqa: E402
from nestlab.geometry.curves import at                                 # noqa: E402
from test_g1_geometry import Base                                     # noqa: E402
from test_g2_topology import drawing, path                            # noqa: E402
from test_g3_parts import box                                         # noqa: E402
from test_g4_measures import nose, slot                               # noqa: E402

NOISE = 1e-7                             # mm: digits lost in the coordinates


def check_bound(case, part, tol, snap=0.0):
    """Points of the true curves against the polygon; no code of the tessellation is used."""
    b = outer_bound(part, tol)
    case.assertTrue(b.polygon.is_valid)
    case.assertLessEqual(b.deviation, (tol + 1.5 * snap) * (1 + 1e-9))
    case.assertEqual(len(b.polygon.interiors), len(part.holes))
    true = [[shapely.Point(at(e.segment, i / 97)) for e in l.edges for i in range(98)] for l in (part.outline, *part.holes)]
    shell = shapely.Polygon(b.polygon.exterior)
    case.assertLessEqual(max(shell.distance(p) for p in true[0]), NOISE)
    ring_of = {}
    for h, points in zip(part.holes, true[1:]):
        x1, y1, x2, y2 = h.bbox
        inner = [r for r in b.polygon.interiors if shapely.box(x1 - 1e-6, y1 - 1e-6, x2 + 1e-6, y2 + 1e-6).contains(r)]
        ring = max(inner, key=lambda r: shapely.Polygon(r).area)
        ring_of[id(h)] = ring
        solid = shapely.Polygon(ring)
        for p in points: case.assertLessEqual(-NOISE, solid.exterior.distance(p) if not solid.contains(p) else -solid.exterior.distance(p))
        case.assertLessEqual(solid.area, h.area + 1e-6)
    case.assertGreaterEqual(shell.area, part.outline.area - 1e-6)
    # not farther off than it says: every vertex against the true curve, sampled finely
    for ring, l in ((b.polygon.exterior, part.outline), *((ring_of[id(h)], h) for h in part.holes)):
        fine = shapely.MultiLineString([[at(e.segment, i / 2000) for i in range(2001)] for e in l.edges])
        case.assertLessEqual(max(fine.distance(shapely.Point(q)) for q in ring.coords), b.deviation + 1e-3)
    return b


class Bounds(Base):
    def parts(self, *entities): return recognise(connect(drawing(*entities))).parts

    def test_shapes(self):
        r = 40
        cases = {'disc': [Circle((0, 0), 100)], 'annulus': [Circle((0, 0), 100), Circle((0, 0), 60)], 'slot': slot(0, 0, 200, 30), 'nose': nose(300, 20, 60),
                 'bite': [Line((0, 0), (300, 0)), Line((300, 0), (300, 200)), Line((300, 200), (150 + r, 200)), Arc((150, 200), r, 180, 360), Line((150 - r, 200), (0, 200)), Line((0, 200), (0, 0))],
                 'small radius': [Polyline(((0, 0, 0), (100, 0, 0), (100, 49.5, math.tan(math.pi / 8)), (99.5, 50, 0), (0, 50, 0)), True)],
                 'plate': [*box(0, 0, 400, 300), *slot(80, 80, 60, 13), Circle((300, 200), 0.5), Circle((200, 200), 40)],
                 'ellipse': [Ellipse((0, 0), (100, 0), 0.4), Ellipse((0, 0), (30, 0), 0.5)],
                 'spline': [Spline(3, fit_points=((0, 0), (100, 20), (120, 100), (20, 90)), closed=True)],
                 'bump in a hole': [*box(0, 0, 400, 300), Line((100, 100), (300, 100)), Line((300, 100), (300, 200)), Line((300, 200), (220, 200)), Arc((200, 200), 20, 180, 360), Line((180, 200), (100, 200)), Line((100, 200), (100, 100))]}
        for name, entities in cases.items():
            for tol in (0.01, 0.05, 0.5):
                with self.subTest(shape=name, tol=tol):
                    parts = self.parts(*entities)
                    self.assertEqual(len(parts), 1)
                    check_bound(self, parts[0], tol)

    def test_straight_parts_are_exact(self):
        b = outer_bound(self.parts(*path((0, 0), (200, 0), (200, 80), (90, 120), (0, 100)))[0])
        self.assertEqual((b.deviation, len(b.polygon.exterior.coords)), (0.0, 6))

    def test_two_discs_that_touch(self):
        """The fault of the engine in use: simplified discs may be placed so that the real ones overlap."""
        disc = outer_bound(self.parts(Circle((0, 0), 100))[0], 0.05).polygon
        for angle in range(0, 360, 7):
            put = lambda d: shapely.affinity.translate(disc, d * math.cos(math.radians(angle)), d * math.sin(math.radians(angle)))
            self.assertGreater(disc.intersection(put(199.999)).area, 0)      # 0.001 mm into each other: always seen
            self.assertEqual(disc.intersection(put(200.101)).area, 0)        # and never kept farther apart than twice the tolerance

    def test_random_arcs(self):
        rng = random.Random(11)
        for n in range(60):
            r, turn = 10 ** rng.uniform(-0.3, 3.3), rng.uniform(0, 360)
            sweep = rng.uniform(5, 355)
            a = Arc((rng.uniform(-1e4, 1e4), rng.uniform(-1e4, 1e4)), r, turn, turn + sweep)
            parts = recognise(connect(drawing(a, Line(a.end, a.start))), min_part_area=0).parts
            if parts: check_bound(self, parts[0], rng.choice((0.01, 0.02, 0.1)))

    def test_an_end_that_runs_past_the_corner(self):
        parts = self.parts(Line((0, -0.008), (0, 100)), Line((0, 100), (200, 100)), Line((200, 100), (200, 0)), Line((200, 0), (-0.005, 0)))
        check_bound(self, parts[0], 0.02, 0.01)

    def test_a_hole_flatter_than_the_tolerance(self):
        r = (20 ** 2 + 0.04 ** 2) / (2 * 0.04)
        half = math.degrees(math.asin(20 / r))
        flat = [Line((180, 150), (220, 150)), Arc((200, 150 + 0.04 - r), r, 90 - half, 90 + half)]
        parts = recognise(connect(drawing(*box(0, 0, 400, 300), *flat))).parts
        self.assertEqual(len(parts[0].holes), 1)
        self.assertEqual([len(outer_bound(parts[0], tol).polygon.interiors) for tol in (0.01, 0.05)], [1, 0])

    def test_bad_tolerance(self):
        p = self.parts(*box(0, 0, 200, 100))[0]
        for tol in (0, -1, 2, math.nan):
            with self.assertRaises(ValueError): outer_bound(p, tol)


if __name__ == '__main__':
    unittest.main()
