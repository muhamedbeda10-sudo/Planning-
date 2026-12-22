"""G4 on real drawings. They are private and are not in the repository: this file names none of them.
Runs only with NESTLAB_FIXTURES (see test_g1_factory.py). NESTLAB_SNAPSHOT_G4 is the JSON file of the measures per part,
kept outside the repository."""
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

import shapely                                                         # noqa: E402
from nestlab.geometry import connect, measure, read_drawing, recognise   # noqa: E402
from test_g1_factory import FIXTURES, compare_snapshot, files          # noqa: E402
from test_g2_factory import _polygon                                   # noqa: E402

SNAPSHOT = os.environ.get('NESTLAB_SNAPSHOT_G4', '')


def _record(c) -> list:
    m = c.measures
    if m is None: return sorted({f.code for f in c.defects})
    return [round(v, 2) for v in (m.net_area, m.cut_length, m.box.length, m.box.width)] + [m.holes] + [p and round(p.size, 2) for p in (m.material, m.opening)]


@unittest.skipUnless(FIXTURES and os.path.isdir(FIXTURES), 'NESTLAB_FIXTURES is not set: no private drawings to read')
class FactoryMeasures(unittest.TestCase):
    def test_every_drawing(self):
        found, records = files(), {}
        self.assertTrue(found, 'no DWG or DXF under NESTLAB_FIXTURES')
        for path in found:
            rel = os.path.relpath(path, FIXTURES)
            with self.subTest(file=rel):
                # a source drawing as it is; a result file holds loose parts in a sheet outline
                s = measure(recognise(connect(read_drawing(path)), frames='all' if path.lower().endswith('.dxf') else 'auto'))
                for c in s.parts:
                    if c.measures: self.compare(c)
                records[rel] = [_record(c) for c in s.parts]
        compare_snapshot(self, SNAPSHOT, records)

    def compare(self, c):
        """Another geometry library agrees."""
        m, outer, holes = c.measures, _polygon(c.part.outline, 180), [_polygon(h, 180) for h in c.part.holes]
        material = outer.difference(shapely.unary_union(holes))
        self.assertAlmostEqual(material.area, m.net_area, delta=m.outer_area * 4e-4)
        self.assertAlmostEqual(outer.length, m.perimeter, delta=0.1 + m.perimeter * 1e-3)
        self.assertLessEqual(m.box.length * m.box.width, shapely.minimum_rotated_rectangle(outer).area * (1 + 1e-3) + 0.1)
        if holes:                                            # the bridge between two contours is material too
            rings = [outer.exterior, *(h.exterior for h in holes)]
            self.assertLessEqual(m.material.size, min(a.distance(shapely.MultiLineString([b for b in rings if b is not a])) for a in rings) + 0.02)
            self.assertLessEqual(m.opening.size, min(2 * shapely.maximum_inscribed_circle(h).length for h in holes) + 0.1)
        contours = shapely.MultiLineString([g.exterior for g in (outer, *holes, *(_polygon(i.outline, 180) for i in c.part.islands))])
        for place, inside in ((m.material, True), (m.opening, False)):
            if place is None: continue
            for p in (place.a, place.b): self.assertLess(contours.distance(shapely.Point(p)), 0.05)
            # the circle through both contact points holds no contour; between tapering sides its centre is beside their middle
            (ax, ay), (bx, by), r = place.a, place.b, place.size / 2
            far = math.dist(place.a, place.b)
            off = math.sqrt(max(r * r - far * far / 4, 0)) / far
            centres = [shapely.Point((ax + bx) / 2 + k * (ay - by), (ay + by) / 2 + k * (bx - ax)) for k in (off, -off)]
            centre = max(centres, key=contours.distance)
            self.assertGreaterEqual(contours.distance(centre), r - 0.05)
            self.assertEqual(material.contains(centre), inside)


if __name__ == '__main__':
    unittest.main()
