"""nest_blocks.csv `fallback`: a block nested on rectangles because its true-shape solve failed, timed out or had no engine
says so in a column of its own; empty for every other block (the release check lists the filled ones)."""
import os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'plan'))
import pandas as pd
import nesting, nest_modes as NM

ROW = dict(rid=0, model='M', so='S', mo='MO1', assy='TC', grp='TC', part='plate (1200x780)', units=0, qty=6, sheets=6.0, filler=False,
           pull_from='', L=1200.0, W=780.0, area=1200.0 * 780, outline=None, conf='High', src='test', no=1)


class Fallback(unittest.TestCase):
    def setUp(self):
        keep = {k: nesting.__dict__.get(k) for k in ('_row', 'TRUE_SHAPES', 'NM_KS', 'nsa', '_want_true_shapes', '_cfg', '_NS_ERR', '_patterns_first', '_repeat')}
        def back():
            for k, v in keep.items():
                if v is None: nesting.__dict__.pop(k, None)
                else: setattr(nesting, k, v)
        self.addCleanup(back)
        nesting._row = lambda lib, r, t: dict(ROW); nesting.__dict__.pop('_NS_ERR', None)
        nesting.TRUE_SHAPES, nesting.NM_KS = True, ()
        nesting._want_true_shapes = lambda *a, **k: True; nesting._cfg = lambda edge: None
        nesting._patterns_first = lambda lib, R, SW, SH, edge, alone, rest: alone

    def nest(self, solve):
        nesting.nsa = type('Solver', (), dict(nest_rows=staticmethod(solve), check=staticmethod(lambda *a: [])))
        bk = nesting._nest(nesting.library(), 'Tue 01-Dec', 'Bodor 1', 'MS HR', 5.0, '1220x2440', pd.DataFrame({'rid': [0]}))
        bk['tab'] = 'Tue N01'
        return bk, nesting.summary([bk]).iloc[0]

    def boom(self, e):
        def f(*a, **k): raise e
        return f

    def test_a_failed_and_a_timed_out_solve(self):
        for e, why in ((RuntimeError('S4 overlap'), 'true-shape nest failed (RuntimeError)'), (NM.NestTimeout('600 s'), 'true-shape nest timed out')):
            bk, row = self.nest(self.boom(e))
            self.assertEqual(row.fallback, why); self.assertEqual(sum(len(b.placed) for b in bk['bins']), 6)
            self.assertIn('drawn with rectangles', row.review)

    def test_a_solved_block_is_empty(self):
        rects = lambda R, SW, SH, O, cfg: nesting._rect(R, SW, SH)
        self.assertEqual(self.nest(rects)[1].fallback, '')

    def test_another_layout_took_its_place(self):
        nesting.NM_KS = NM.REPEAT_KS
        def repeat(lib, d, R, SW, SH, edge, bins, no_extra=False):
            return list(bins), dict(layout='unit_repeat_3', sheets=len(bins), programs=1, sheets_hybrid=len(bins), programs_hybrid=1, note='', flag='')
        nesting._repeat = repeat
        self.assertEqual(self.nest(self.boom(RuntimeError('x')))[1].fallback, '')

    def test_no_engine(self):
        nesting.TRUE_SHAPES = False; nesting._want_true_shapes = lambda *a, **k: False
        nesting._NS_ERR = 'hybrid engine unavailable (FileNotFoundError: nestbolt): drawn with rectangles'
        self.assertEqual(self.nest(None)[1].fallback, 'hybrid engine unavailable')


if __name__ == '__main__':
    unittest.main()
