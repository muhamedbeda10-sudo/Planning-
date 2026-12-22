"""G2 on real drawings. They are private and are not in the repository: this file names none of them.
Runs only with NESTLAB_FIXTURES (see test_g1_factory.py). NESTLAB_SNAPSHOT_G2 is the JSON file of contour counts, areas
and defects per file, kept outside the repository."""
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

import shapely                                                         # noqa: E402
from nestlab.geometry import connect, read_drawing                     # noqa: E402
from nestlab.geometry.curves import at                                 # noqa: E402
from test_g1_factory import FIXTURES, compare_snapshot, files          # noqa: E402
from test_g2_topology import check                                     # noqa: E402

SNAPSHOT = os.environ.get('NESTLAB_SNAPSHOT_G2', '')


def _polygon(loop, n=720):
    """The contour as a plain polygon, so that another library can measure it."""
    pts = []
    for e in loop.edges:
        k = 1 if e.segment.kind == 'LINE' else n
        us = [i / k for i in range(k)]
        pts += [at(e.segment, 1.0 - u if e.backwards else u) for u in us]
    return shapely.Polygon(pts)


def _record(t) -> dict:
    sweep = {str(tol): [len(x.loops), len(x.chains), len(x.networks)]
             for tol, x in ((0.001, connect(t.drawing, 0.001)), (0.01, t), (0.1, connect(t.drawing, 0.1)))}
    return {'loops': len(t.loops), 'chains': len(t.chains), 'networks': len(t.networks), 'set_aside': len(t.set_aside),
            'area_mm2': round(math.fsum(l.area for l in t.loops), 3), 'length_mm': round(math.fsum(l.length for l in t.loops), 3),
            'issues': [[i.code, round(i.point[0], 4), round(i.point[1], 4), round(i.size, 4)] for i in t.issues],
            'clean': t.clean, 'loops_chains_networks_by_tolerance': sweep}


@unittest.skipUnless(FIXTURES and os.path.isdir(FIXTURES), 'NESTLAB_FIXTURES is not set: no private drawings to read')
class FactoryContours(unittest.TestCase):
    def test_every_drawing(self):
        found, records = files(), {}
        self.assertTrue(found, 'no DWG or DXF under NESTLAB_FIXTURES')
        for path in found:
            rel = os.path.relpath(path, FIXTURES)
            with self.subTest(file=rel):
                t = connect(read_drawing(path), 0.01)
                check(self, t, snap_tol=0.01)
                # another geometry library measures the same area and agrees which contours do not cross themselves
                for l in t.loops:
                    p = _polygon(l)
                    if l.simple: self.assertTrue(p.is_valid, l.bbox)
                    if l.simple: self.assertAlmostEqual(p.area, l.area, delta=l.area * 2e-5 + 1e-6)
                    for e, f in zip(l.edges, l.edges[1:] + l.edges[:1]): self.assertLessEqual(math.dist(e.end, f.start), t.snap_tol)
                records[rel] = _record(t)
        compare_snapshot(self, SNAPSHOT, records)


if __name__ == '__main__':
    unittest.main()
