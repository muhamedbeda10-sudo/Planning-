"""G8 on real drawings. They are private and are not in the repository: this file names none of them.
Runs only with NESTLAB_FIXTURES (see test_g1_factory.py)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

from nestlab.geometry import connect, measure, read_drawing, recognise # noqa: E402
from test_g1_factory import FIXTURES, files                            # noqa: E402
from test_g8_tessellate import check_bound                             # noqa: E402


@unittest.skipUnless(FIXTURES and os.path.isdir(FIXTURES), 'NESTLAB_FIXTURES is not set: no private drawings to read')
class FactoryBounds(unittest.TestCase):
    def test_every_part(self):
        for path in files():
            if not path.lower().endswith('.dwg'): continue
            for n, c in enumerate(measure(recognise(connect(read_drawing(path)))).parts):
                with self.subTest(file=os.path.relpath(path, FIXTURES), part=n + 1):
                    if c.valid: check_bound(self, c.part, 0.02, 0.01)


if __name__ == '__main__':
    unittest.main()
