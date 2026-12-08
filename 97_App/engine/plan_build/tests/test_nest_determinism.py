"""D168: a Nestbolt run that hits the wall-clock safety limit is never retried with another budget (the layout would
depend on the PC's load). Usage: python tests/test_nest_determinism.py   (exit code 0 = pass)"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan'))
import nest_hybrid as NH


class Determinism(unittest.TestCase):
    def test_timeout_is_not_retried(self):
        # every retry / fallback in nest_hybrid catches RuntimeError only: NestTimeout must pass through them
        self.assertFalse(issubclass(NH.NestTimeout, RuntimeError))

    def test_hybrid_cache_tag(self):
        # review 03-12: the D168 simplify dropped nest_hybrid.VERSION / MAX_COPIES; every hybrid nest then raised
        # AttributeError in the cache key and was drawn with rectangles (laptop bench: 75 sheets vs the operator's 50)
        import nest_sparrow_adapter as nsa
        nb = nsa.nestbolt_version; nsa.nestbolt_version = lambda: 'test'
        try: self.assertEqual(nsa._hyb_ver(), f'hybrid test {NH.VERSION}')
        finally: nsa.nestbolt_version = nb
        self.assertGreater(NH.MAX_COPIES, 0)

    def test_report_timeout(self):
        self.assertFalse(NH.timed_out(dict(elapsed_s=30, repeatable=True), 600))      # a normal run
        self.assertTrue(NH.timed_out(dict(elapsed_s=600, repeatable=True), 600))
        self.assertTrue(NH.timed_out(dict(elapsed_s=10, repeatable=False), 600))     # Nestbolt: not repeatable = limit hit
        self.assertFalse(NH.timed_out(None, 600))                                      # no report: an ordinary failure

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
        self.assertIn('D168', bk['nest_choice']['flag'])
        self.assertTrue(any('D168' in x for x in bk['review']))

    def test_safety_limit_from_rule(self):
        if 'NB_TL_X' not in os.environ:
            self.assertEqual(NH.TL_X, 20.0)                          # NR35


if __name__ == '__main__':
    unittest.main()
