"""G5 on real drawings. They are private and are not in the repository: this file names none of them.
Runs only with NESTLAB_FIXTURES (see test_g1_factory.py)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

from nestlab.geometry import connect, measure, read_drawing, recognise # noqa: E402
from test_g1_factory import FIXTURES, files                            # noqa: E402
from test_g5_viewer import Viewer                                      # noqa: E402


@unittest.skipUnless(FIXTURES and os.path.isdir(FIXTURES), 'NESTLAB_FIXTURES is not set: no private drawings to read')
class FactoryPages(Viewer):
    def test_every_drawing(self):
        found = files()
        self.assertTrue(found, 'no DWG or DXF under NESTLAB_FIXTURES')
        for path in found:
            with self.subTest(file=os.path.relpath(path, FIXTURES)):
                self.check(measure(recognise(connect(read_drawing(path)), frames='all' if path.lower().endswith('.dxf') else 'auto')))


if __name__ == '__main__':
    unittest.main()
