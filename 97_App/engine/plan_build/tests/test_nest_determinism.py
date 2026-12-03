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

    def test_report_timeout_first(self):
        NH.check_report(dict(elapsed_s=30, repeatable=True), 600)                     # a normal run passes
        with self.assertRaises(NH.NestTimeout): NH.check_report(dict(elapsed_s=600, repeatable=True), 600)
        with self.assertRaises(NH.NestTimeout): NH.check_report(dict(elapsed_s=10, repeatable=False), 600, 1)   # before the exit code
        with self.assertRaises(RuntimeError): NH.check_report(None, 600, 2)

    def test_kit_timeout_keeps_hybrid(self):
        # a kit solve that times out voids the kit search: the hybrid layout is kept and the block says why (Review)
        import pandas as pd, nesting, nest_modes as NM
        rows = {0: dict(rid=0, model='M', so='S', mo='MO1', assy='TC', grp='TC', part='plate (1200x780)', units=6, qty=6,
                        sheets=6.0, filler=False, pull_from='', L=1200.0, W=780.0, area=1200.0 * 780, outline=None, conf='High', src='test')}
        keep = (nesting._row, nesting._solve, nesting.TRUE_SHAPES, nesting.NM_KS, nesting.NSET)
        def boom(*a, **k): raise NH.NestTimeout('test')
        nesting._row = lambda lib, r, t: rows[int(r.rid)]; nesting._solve = boom
        nesting.TRUE_SHAPES, nesting.NM_KS = False, NM.repeat_ks('unit_repeat_best')
        nesting.NSET = dict(nesting.NSET, nest_mode='unit_repeat_best')
        try:
            bk = nesting._nest(nesting.Library(), 'D1', 'Bodor', 'MS HR', 5.0, '1220x2440', pd.DataFrame({'rid': [0]}))
        finally:
            nesting._row, nesting._solve, nesting.TRUE_SHAPES, nesting.NM_KS, nesting.NSET = keep
        self.assertEqual(bk['nest_choice']['layout'], 'hybrid')
        self.assertIn('D102', bk['nest_choice']['flag'])
        self.assertTrue(any('D102' in x for x in bk['review']))

    def test_safety_limit_from_rule(self):
        if 'NB_TL_X' not in os.environ:
            self.assertEqual(NH.TL_X, 20.0)                          # NR35
        self.assertEqual(NH.VERSION, 'D102')                         # caches made before are solved once again


if __name__ == '__main__':
    unittest.main()
