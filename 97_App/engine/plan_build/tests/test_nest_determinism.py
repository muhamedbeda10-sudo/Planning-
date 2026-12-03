"""D102: a Nestbolt run that hits the wall-clock safety limit is never retried with another budget (the layout would
depend on the PC's load). Usage: python tests/test_nest_determinism.py   (exit code 0 = pass)"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan'))
import nest_hybrid as NH


class Determinism(unittest.TestCase):
    def test_timeout_is_not_retried(self):
        # every retry / fallback in nest_hybrid catches RuntimeError only: NestTimeout must pass through them
        self.assertFalse(issubclass(NH.NestTimeout, RuntimeError))
        self.assertTrue(issubclass(NH.NestTimeout, Exception))       # nesting._nest / the worker still catch it

    def test_safety_limit_from_rule(self):
        if 'NB_TL_X' not in os.environ:
            self.assertEqual(NH.TL_X, 20.0)                          # NR35
        self.assertEqual(NH.VERSION, 'D102')                         # caches made before are solved once again


if __name__ == '__main__':
    unittest.main()
