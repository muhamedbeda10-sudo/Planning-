"""R1 to R7 on the programs really cut. They are private and are not in the repository: this file names none of them.
Runs only with NESTLAB_FIXTURES (see test_g1_factory.py)."""
import glob
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

from cypnest import programs                                           # noqa: E402
from nestlab.rules import Layout, LineRule, Piece, Placement, Profile, validate       # noqa: E402
from test_g1_factory import FIXTURES                                   # noqa: E402


@unittest.skipUnless(FIXTURES and os.path.isdir(FIXTURES), 'NESTLAB_FIXTURES is not set: no private drawings to read')
class FactoryPrograms(unittest.TestCase):
    def test_what_was_cut_could_be_cut(self):
        """The machine cut them, so they break no fixed limit; a piece moved by 0.02 mm into its neighbour does."""
        loose = Profile('loose', lines=LineRule(sheet_edge=True))
        moved = 0
        for path in sorted(glob.glob(os.path.join(glob.escape(FIXTURES), '**', '*.nsds'), recursive=True)):
            for name, _, layout in programs(path):
                with self.subTest(program=name):
                    self.assertGreater(len(layout.pieces), 0)
                    r = validate(layout, loose)
                    self.assertEqual(r.violations, ())
                    for s in r.shared[:3]:
                        if s.b is None or s.length < 5: continue
                        dx, dy = (s.end[0] - s.start[0]) / s.length, (s.end[1] - s.start[1]) / s.length
                        # the material of the first piece lies left of the line: to the right it runs into the other one
                        at = Placement(0.02 * dy, -0.02 * dx)
                        pieces = [Piece(p.name, p.shape, at) if n == s.a else p for n, p in enumerate(layout.pieces)]
                        found = [v for v in validate(Layout(layout.sheet, pieces), loose).violations if v.code == 'overlap' and v.pieces == tuple(sorted((s.a, s.b)))]
                        self.assertEqual(len(found), 1); self.assertGreater(found[0].size, 0.012); moved += 1
        self.assertGreater(moved, 0)


if __name__ == '__main__':
    unittest.main()
