"""G3 on real drawings. They are private and are not in the repository: this file names none of them.
Runs only with NESTLAB_FIXTURES (see test_g1_factory.py). NESTLAB_SNAPSHOT_G3 is the JSON file of part and hole counts,
net areas and findings per file, kept outside the repository."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

import shapely                                                         # noqa: E402
from nestlab.geometry import connect, read_drawing, recognise          # noqa: E402
from test_g1_factory import FIXTURES, compare_snapshot, files          # noqa: E402
from test_g2_factory import _polygon                                   # noqa: E402
from test_g3_parts import check                                        # noqa: E402

SNAPSHOT = os.environ.get('NESTLAB_SNAPSHOT_G3', '')


def _record(r) -> dict:
    return {'parts': [[len(p.holes), len(p.islands), round(p.net_area, 2), list(p.findings)] for p in r.parts],
            'frames': len(r.frames), 'small': len(r.small), 'marks': len(r.marks), 'finding_counts': r.finding_counts()}


@unittest.skipUnless(FIXTURES and os.path.isdir(FIXTURES), 'NESTLAB_FIXTURES is not set: no private drawings to read')
class FactoryParts(unittest.TestCase):
    def test_every_drawing(self):
        found, records = files(), {}
        self.assertTrue(found, 'no DWG or DXF under NESTLAB_FIXTURES')
        for path in found:
            rel = os.path.relpath(path, FIXTURES)
            with self.subTest(file=rel):
                t = connect(read_drawing(path))
                for mode in ('auto', 'all'):
                    r = recognise(t, frames=mode)
                    check(self, r, frames=mode)
                    # another geometry library agrees: holes lie in their part, clear of each other, and the net area is the same
                    for p in r.parts:
                        if {'crossing', 'touching', 'shared_edge'} & set(p.findings): continue
                        outer, holes = _polygon(p.outline, 180), [_polygon(h, 180) for h in p.holes]
                        self.assertTrue(outer.is_valid)
                        for h in holes: self.assertTrue(outer.buffer(0.02).contains(h), h.bounds)
                        self.assertAlmostEqual(outer.difference(shapely.unary_union(holes)).area, p.net_area, delta=p.outline.area * 4e-4)
                    records[f'{rel} {mode}'] = _record(r)
        compare_snapshot(self, SNAPSHOT, records)


if __name__ == '__main__':
    unittest.main()
