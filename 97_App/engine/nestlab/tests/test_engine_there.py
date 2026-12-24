"""D223: where the app ships Nestbolt (the image, a PC after Setup), the tests of the true-shape engine run: they are skipped only
where there is no engine at all. Before, the build's tests skipped 18 of them although the image has the engine."""
import os
import sys
import unittest
from pathlib import Path

SHIPPED = Path(__file__).resolve().parents[2] / 'nestbolt' / ('nestbolt.exe' if os.name == 'nt' else 'nestbolt')


@unittest.skipUnless(SHIPPED.is_file(), 'no Nestbolt shipped here')
@unittest.skipUnless('pytest' in sys.modules, 'conftest.py is read by pytest only')
class EngineThere(unittest.TestCase):
    def test_the_tests_see_the_shipped_engine(self):
        self.assertTrue(os.path.isfile(os.environ.get('NESTBOLT', '')), 'the tests of the true-shape engine would be skipped (tests/conftest.py)')
