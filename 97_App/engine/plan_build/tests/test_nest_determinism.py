"""D168: a Nestbolt run that hits the wall-clock safety limit is never retried with another budget (the layout would
depend on the PC's load); ADR 0011: the same block nested in two fresh processes gives the same placements.
Usage: python tests/test_nest_determinism.py   (exit code 0 = pass)"""
import json, os, subprocess, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan'))
import nest_hybrid as NH


# a block of mixed plate sizes and quantities, two of them pulled from a later day (rectangles, no Nestbolt)
_PARTS = [(1200, 1500, 2, ''), (1200, 900, 2, 'D2'), (800, 600, 7, ''), (450, 300, 13, ''), (1000, 250, 9, 'D3'), (600, 600, 5, '')]
BLOCK = [dict(rid=i, model='M', so='S', mo=f'MO{i}', assy='TC', grp='TC', part=f'plate ({L}x{W})', units=n, qty=n, sheets=n * L * W / (1220 * 2440),
              filler=False, pull_from=pf, L=float(L), W=float(W), area=float(L * W), outline=None, conf='High', src='test')
         for i, (L, W, n, pf) in enumerate(_PARTS)]


def emit():          # child process: the block's placements as canonical JSON on stdout
    from test_kit_size import nest_block
    bk = nest_block(BLOCK)
    print(json.dumps(dict(choice=bk['nest_choice'], sheets=[[(int(p.key), round(p.x, 6), round(p.y, 6), round(p.w, 6), round(p.h, 6), bool(p.rot))
                                                              for p in b.placed] for b in bk['bins']]), sort_keys=True, default=str))


class Determinism(unittest.TestCase):
    def test_same_block_same_placements(self):
        """ADR 0011: the same inputs give the same nesting: one block nested in two fresh processes, PYTHONHASHSEED
        varied, gives byte-identical placements (no random step, no time limit)."""
        outs = []
        for seed in ('0', '4242'):
            p = subprocess.run([sys.executable, os.path.abspath(__file__), 'emit'], capture_output=True, text=True,
                               env=dict(os.environ, PYTHONHASHSEED=seed))
            self.assertEqual(p.returncode, 0, p.stderr[-1500:])
            outs.append(p.stdout)
        self.assertEqual(outs[0], outs[1])
        placed = json.loads(outs[0])['sheets']
        self.assertGreater(len(placed), 1)
        self.assertEqual(sum(len(s) for s in placed), sum(n for _, _, n, _ in _PARTS))    # every piece placed once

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
        self.assertFalse(NH.timed_out(None, 600, 3))                                   # no report: an ordinary failure
        self.assertTrue(NH.timed_out(None, 600, 600))                                  # no report after the whole time: the clock ended it
        self.assertEqual((NH.Cfg(seconds=2, clock=30).clock, NH.Cfg(seconds=30).clock), (30, 30))      # a small budget keeps the limit

    def test_kit_timeout_keeps_hybrid(self):
        # a kit solve that times out voids the kit search: the hybrid layout is kept and the block says why (Review)
        import pandas as pd, nesting, nest_modes as NM
        rows = {0: dict(rid=0, model='M', so='S', mo='MO1', assy='TC', grp='TC', part='plate (1200x780)', units=6, qty=6,
                        sheets=6.0, filler=False, pull_from='', L=1200.0, W=780.0, area=1200.0 * 780, outline=None, conf='High', src='test')}
        keep = (nesting._row, nesting._solve, nesting.TRUE_SHAPES, nesting.NM_KS, nesting.NSET)
        def boom(*a, **k): raise NH.NestTimeout('test')
        nesting._row = lambda lib, r, t: rows[int(r.rid)]; nesting._solve = boom
        nesting.TRUE_SHAPES, nesting.NM_KS = False, NM.REPEAT_KS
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
    emit() if sys.argv[1:] == ['emit'] else unittest.main()
