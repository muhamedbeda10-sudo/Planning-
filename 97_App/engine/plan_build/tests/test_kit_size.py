"""D097 kit size (Beda 03-12, Q2): the unit repeat chooses how many units one repeat kit holds, the size that needs the
fewest sheets (the operator cuts 3 units per 3 mm sheet, 3 units on two 5 mm sheets). Block-level test with the rectangle
engine (seconds, no Nestbolt). Usage: python tests/test_kit_size.py   (exit code 0 = pass)"""
import os, sys, math, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); PLAN = os.path.join(os.path.dirname(HERE), 'plan')
sys.path.insert(0, PLAN)
import pandas as pd
import nest_modes as NM


class KitSizes(unittest.TestCase):
    def test_order_by_bound(self):
        # one unit = 0.59 sheet (12003E16M15 5 mm): 3 units fit 2 sheets -> 50 sheets for 75 units; 1 or 2 units -> 75
        order = NM.kit_sizes(0.59, 75, 1.0)
        self.assertEqual(order[0], (50, 3))                    # lowest bound first
        self.assertEqual(dict((k, lb) for lb, k in order)[1], 75)
        self.assertNotIn(6, [k for _, k in order])            # same bound as K = 3 -> only the smaller kit is kept
        self.assertNotIn(2, [k for _, k in order])            # same bound as K = 1
        self.assertEqual(len({lb for lb, _ in order}), len(order))
        self.assertTrue(all(k <= 6 for _, k in order))         # up to about 4 sheets of pieces
        self.assertEqual(NM.kit_sizes(2.5, 4, 1.0), [(12, 1)])  # one unit already fills 4 sheets: 1 only
        self.assertEqual([k for _, k in NM.kit_sizes(0.1, 2, 1.0)], [2, 1])   # never more than the units
        self.assertEqual(NM.kit_sizes(0.0, 10, 1.0), [(10, 1)])                # no known area: K = 1, no crash
        self.assertEqual(NM.kit_sizes(float('nan'), 10, 1.0), [(10, 1)])
        self.assertEqual(NM.kit_floor(0.59, 75, 3, 1.0), 50)
        self.assertEqual(NM.kit_floor(0.495, 100, 2, 1.0), 50)                 # 99 % fill: the floor does not cut K = 2

    def test_kit_per_type(self):
        rows = [dict(rid=0, model='A', mo='M1', units=6, qty=6, pull_from='', assy='TC', part='a'),
                dict(rid=1, model='B', mo='M2', units=2, qty=2, pull_from='', assy='TC', part='b')]
        P = NM.plan_repeat(rows, {'A': 3})
        self.assertEqual({k['model']: (k['k'], len(k['copies'])) for k in P['kits']}, {'A': (3, 2), 'B': (1, 2)})
        self.assertEqual(P['rest'], {})
        T = NM.kit_types([dict(r, area=a) for r, a in zip(rows, (0.59, 0.4))])
        self.assertEqual([t['model'] for t in T], ['A', 'B'])
        seen = []
        NM.search_kit(rows, 1.0, lambda kmap, k: seen.append(kmap) or dict(k=k, sheets=9, programs=1), area={0: 0.59, 1: 0.4})
        self.assertEqual(seen[0], {'A': 3, 'B': 2})            # A searched, B its own lowest-bound K (2 units on 1 sheet)

    def test_best_kit(self):
        c = [dict(name='unit_repeat_1', k=1, sheets=75, programs=1), dict(name='unit_repeat_3', k=3, sheets=50, programs=2),
             dict(name='unit_repeat_6', k=6, sheets=50, programs=3)]
        self.assertEqual(NM.best_kit(c)['k'], 3)
        self.assertEqual(NM.best_kit([dict(c[2], programs=2), c[1]])['k'], 3)   # tie -> smaller kit
        self.assertIsNone(NM.best_kit([]))

    def test_search_stops_at_bound(self):
        rows = [dict(rid=0, model='M', mo='MO1', units=75, qty=75, pull_from='', assy='TC', part='p')]
        seen, bound = [], {k: lb for lb, k in NM.kit_sizes(0.59, 75, 1.0)}
        def layout(kmap, k):                                     # a solver that reaches each bound exactly
            seen.append(k); return dict(k=k, sheets=bound[k], programs=1)
        best, tried = NM.search_kit(rows, 1.0, layout, area={0: 0.59})
        self.assertEqual(best['k'], 3)
        self.assertEqual(seen[0], 3)                             # lowest bound first
        self.assertNotIn(1, seen)                                # K = 1: floor 75 > best 50, not nested
        self.assertTrue(all(NM.kit_floor(0.59, 75, k, 1.0) <= 50 for k in seen))
        self.assertIs(tried[0], best)
        seen.clear()
        best, tried = NM.search_kit(rows, 1.0, layout, area={0: 0.59}, cap=80, always=(1,))   # hybrid_repeat: K = 1 kept
        self.assertIn(1, seen); self.assertEqual(tried[0]['k'], 3); self.assertEqual(len(tried), len(seen))
        self.assertEqual(NM.search_kit([dict(rows[0], pull_from='D2')], 1.0, layout, area={0: 0.59}), (None, []))
        got = []; NM.search_kit(rows, 1.0, lambda kmap, k: got.append(kmap) or dict(k=k, sheets=1, programs=1), ks=(2,))
        self.assertEqual(got, [2])                               # unit_repeat_2: K = 2 for every type, no search

    def test_same_bound_kits_when_bound_missed(self):
        # D110 (13 orders bench, T2b): 81 units of 0.94 sheet. Every K has the bound 81, so D097 nested K = 1 only; its
        # unit does not fit one sheet (2 each = 162 sheets) while the operator cuts 81. The bigger kits are tried then.
        self.assertEqual(NM.kit_sizes(0.94, 81, 1.0), [(81, 1)])
        self.assertEqual(NM.kit_sizes(0.94, 81, 1.0, spares=True), [(81, 1), (81, 2), (81, 3), (81, 4)])
        self.assertEqual(NM.kit_sizes(0.0, 10, 1.0, spares=True), [(10, 1)])
        rows = [dict(rid=0, model='M', mo='MO1', units=81, qty=81, pull_from='', assy='TC', part='p')]
        seen = []
        def layout(sheets):
            return lambda kmap, k: seen.append(k) or dict(k=k, sheets=sheets[k], programs=k)
        best, tried = NM.search_kit(rows, 1.0, layout({1: 162, 2: 121, 3: 81, 4: 81}), area={0: 0.94})
        self.assertEqual(seen, [1, 2, 3])                        # K = 3 reaches the bound: K = 4 is not nested
        self.assertEqual((best['k'], best['sheets']), (3, 81))
        seen.clear()
        best, _ = NM.search_kit(rows, 1.0, layout({1: 81}), area={0: 0.94})
        self.assertEqual(seen, [1])                              # the first kit fills its sheets: no further search
        # the other rows of the block count: 81 + 10 loose pieces of 0.3 sheet (4 sheets at 97 %) = 85 is the bound
        rows2 = rows + [dict(rid=1, model='X', mo='MO9', units=0, qty=10, pull_from='', assy='TC', part='x')]
        self.assertEqual(NM.kit_plan(rows2, 1.0, area={0: 0.94, 1: 0.3})[0]['rest'], 3.0)
        self.assertIsNone(NM.kit_plan(rows2, 1.0, area={0: 0.94, 1: 0.0})[0]['rest'])   # a loose piece without area
        seen.clear(); NM.search_kit(rows2, 1.0, layout({1: 85}), area={0: 0.94, 1: 0.3})
        self.assertEqual(seen, [1])
        seen.clear(); NM.search_kit(rows2, 1.0, layout({1: 86, 2: 85, 3: 85}), area={0: 0.94, 1: 0.3})
        self.assertEqual(seen, [1, 2])
        seen.clear(); NM.search_kit(rows2, 1.0, layout({1: 86}), area={0: 0.94, 1: 0.0})
        self.assertEqual(seen, [1])                              # unknown area of the rest: as D097, no further search
        # the prefetch plans the D097 layouts only (the search may never nest a bigger kit of a bound)
        self.assertEqual([k for _, k in NM.kit_plan(rows, 1.0, area={0: 0.94}, spares=False)[1]], [1])
        self.assertEqual([k for _, k in NM.kit_plan(rows, 1.0, area={0: 0.94})[1]], [1, 2, 3, 4])

    def test_same_bound_kit_before_a_higher_bound(self):
        # 6 units of 0.45 sheet + a loose strip: K = 2 (bound 3) nests in 4 with the strip; K = 4 has the same bound and
        # its leftover units share one nest with the strip (3 sheets at 97 %): it is nested, before K = 3 (bound 4)
        rows = [dict(rid=0, model='M', mo='MO1', units=6, qty=6, pull_from='', assy='TC', part='p'),
                dict(rid=1, model='X', mo='MO9', units=0, qty=1, pull_from='', assy='TC', part='x')]
        seen = []
        best, _ = NM.search_kit(rows, 1.0, lambda kmap, k: seen.append(k) or dict(k=k, sheets={2: 4, 4: 3}.get(k, 9), programs=k),
                                area={0: 0.45, 1: 0.05})
        self.assertEqual(seen[:2], [2, 4]); self.assertEqual((best['k'], best['sheets']), (4, 3))
        self.assertNotIn(6, seen)                                # bound 3 again; with the strip it needs 4: cannot beat 3
        # NR34: `tries` kit sizes at most; the D097 kit sizes (one per bound: 2, 3, 1) keep their places, a same-bound
        # kit takes a place they leave; K = 1 of `always` only if the search did not have it
        nine = lambda kmap, k: seen.append(k) or dict(k=k, sheets=9, programs=k)
        seen.clear(); NM.search_kit(rows[:1], 1.0, nine, area={0: 0.45}, tries=2)
        self.assertEqual(seen, [2, 3])
        seen.clear(); NM.search_kit(rows[:1], 1.0, nine, area={0: 0.45}, tries=4)
        self.assertEqual(seen, [2, 4, 3, 1])
        seen.clear(); NM.search_kit(rows[:1], 1.0, nine, area={0: 0.45}, tries=2, always=(1,))
        self.assertEqual(seen, [2, 3, 1])
        # a same-bound kit above the cap is not nested and takes no place (as D097: 29 units of 0.4 sheet, cap 10.5)
        r29 = [dict(rid=0, model='M', mo='MO1', units=29, qty=29, pull_from='', assy='TC', part='p')]
        seen.clear(); best, _ = NM.search_kit(r29, 1.0, lambda kmap, k: seen.append(k) or dict(k=k, sheets=17, programs=1), area={0: 0.4}, cap=10.5)
        self.assertEqual((seen, best['k']), ([5], 5))

    def test_search_opts(self):
        self.assertEqual(NM.search_opts(dict(nest_mode='unit_repeat_best'), 10), {})
        o = NM.search_opts(dict(nest_mode='hybrid_repeat', repeat_extra_max='max(1,3%)'), 10)
        self.assertEqual(o, dict(cap=11.0, always=(1,)))
        self.assertEqual(NM.kit_plan([], 1.0, (1,)), (None, [(1, 1)]))       # fixed K: no search

    def test_modes(self):
        self.assertEqual(NM.repeat_ks('unit_repeat_best'), (NM.BEST,))
        self.assertEqual(NM.repeat_ks('hybrid_repeat'), (NM.BEST,))
        self.assertEqual(NM.repeat_ks('unit_repeat_1'), (1,))
        self.assertEqual(NM.NEST_METHODS['operator']['nest_mode'], 'repeat_first')           # D117
        self.assertEqual(NM.NEST_METHODS['repeat_fill']['nest_mode'], 'repeat_first')        # D114
        self.assertEqual(NM.repeat_ks('repeat_first'), (NM.BEST,))
        self.assertEqual(NM.OPTIONS['nest_mode'], tuple(NM.REPEAT_KS))                      # one list of the modes
        self.assertEqual(NM.search_opts(dict(nest_mode='repeat_first'), 10), {})
        self.assertEqual(NM.method_env('repeat_fill')['NEST_MODE'], 'repeat_first')
        self.assertEqual(NM.method_env('operator')['NEST_MODE'], 'repeat_first')


def nest_block(mode, rows):
    """nesting._nest of one block of `rows` (their Library rows by rid) under nest_mode `mode`, by rectangles (fast, no
    Nestbolt); the mode is patched on the module only for the call, so the other tests keep the default settings."""
    import nesting
    keep = (nesting.TRUE_SHAPES, nesting.NM_KS, nesting.NSET, nesting._row)
    nesting.TRUE_SHAPES, nesting.NM_KS = False, NM.repeat_ks(mode)
    nesting.NSET = dict(nesting.NSET, nest_mode=mode, sheet_limit='none')
    nesting._row = lambda lib, r, t: rows[int(r.rid)]
    try:
        return nesting._nest(nesting.Library(), 'D1', 'Bodor', 'MS HR', 5.0, '1220x2440', pd.DataFrame({'rid': list(range(len(rows)))}))
    finally:
        nesting.TRUE_SHAPES, nesting.NM_KS, nesting.NSET, nesting._row = keep


class BlockSeam(unittest.TestCase):
    """nesting._nest on a block of 6 units, one 1200 x 780 piece per unit: one unit per sheet = 6 sheets,
    3 units stacked fill a 1220 x 2440 sheet -> 2 sheets with a kit of 3 units."""
    def test_block_picks_three_units(self):
        bk = nest_block('unit_repeat_best', [dict(rid=0, model='M', so='S', mo='MO1', assy='TC', grp='TC', part='plate (1200x780)', units=6, qty=6,
                                                  sheets=6.0, filler=False, pull_from='', L=1200.0, W=780.0, area=1200.0 * 780, outline=None, conf='High', src='test')])
        self.assertEqual(len(bk['bins']), 2)
        self.assertEqual(bk['nest_choice']['layout'], 'unit_repeat_3')
        self.assertEqual(sum(len(b.placed) for b in bk['bins']), 6)

    def test_preview_same_search(self):
        # the rough preview (D081) nests the operator / auto methods with the same kit search (rectangles)
        import nest_preview as PV
        R = pd.DataFrame([dict(rid=0, model='M', so='S', mo='MO1', assy='TC', grp='TC', part='plate', units=6, qty=6, sheets=6.0,
                               filler=False, pull_from='', L=1200.0, W=780.0, area=1200.0 * 780, outline=None, conf='High', src='test')])
        bins, lay = PV._nest_block(R, 1220, 2440, 'operator', 3.0)
        self.assertEqual((len(bins), lay), (2, 'repeat'))
        bins, lay = PV._nest_block(R, 1220, 2440, 'auto', 3.0)
        self.assertEqual(len(bins), 2)


class MixedWhenCheaper(unittest.TestCase):
    """D114: 2 units of one 1200 x 1500 plate + 2 loose 1200 x 900 plates (pulled from a later day) on 1220 x 2440. The
    repeat layout keeps the kits apart from the loose pieces: 2 kit sheets + 1 = 3 sheets / 2 programs; mixed, a plate of
    each kind shares a sheet: 2 sheets / 1 program."""
    ROWS = [dict(rid=0, model='M', so='S', mo='MO1', assy='TC', grp='TC', part='plate (1200x1500)', units=2, qty=2, sheets=2.0,
                 filler=False, pull_from='', L=1200.0, W=1500.0, area=1200.0 * 1500, outline=None, conf='High', src='test'),
            dict(rid=1, model='M', so='S', mo='MO2', assy='TC', grp='TC', part='plate (1200x900)', units=2, qty=2, sheets=1.0,
                 filler=False, pull_from='D2', L=1200.0, W=900.0, area=1200.0 * 900, outline=None, conf='High', src='test')]

    def test_default_method_takes_the_mixed_layout(self):
        bk = nest_block('repeat_first', self.ROWS); ch = bk['nest_choice']
        self.assertEqual((len(bk['bins']), ch['layout'], ch['sheets'], ch['programs']), (2, 'hybrid', 2, 1))
        self.assertIn('D114', ch['note']); self.assertIn('unit_repeat_', ch['cands'])
        self.assertEqual(sum(len(b.placed) for b in bk['bins']), 4)

    def test_pure_repeat_mode_keeps_the_repeat(self):
        bk = nest_block('unit_repeat_best', self.ROWS)                  # the mode stays a user option; no method uses it (D117)
        self.assertEqual(len(bk['bins']), 3); self.assertTrue(bk['nest_choice']['layout'].startswith('unit_repeat_'))

    def test_preview_follows_the_build(self):
        import nest_preview as PV
        R = pd.DataFrame(self.ROWS)
        self.assertEqual([(len(b), lay) for b, lay in (PV._nest_block(R, 1220, 2440, m, 3.0) for m in ('repeat_fill', 'operator', 'hybrid', 'auto'))],
                         [(2, 'hybrid')] * 4)                 # operator too (D117)
        # the mixed layout with fewer sheets but MORE programs than the repeat (2 / 1 against a repeat of 3 / 0): repeat stays
        keep = PV._repeat_layouts; rep = dict(name='unit_repeat_1', k=1, sheets=3, programs=0, net_mm=None, bins=['a', 'b', 'c'])
        PV._repeat_layouts = lambda *a, **k: [rep]
        try:
            self.assertEqual(PV._nest_block(R, 1220, 2440, 'repeat_fill', 3.0), (rep['bins'], 'repeat'))
        finally:
            PV._repeat_layouts = keep

    def test_operator_method_on_a_day_of_many_models(self):
        # D117: the operator method's own case, no pulls: one unit each of two models. The pure repeat opens a sheet per unit
        # type (2 sheets / 2 programs); the two plates share one sheet, so the method takes the mixed layout (1 / 1).
        import nest_preview as PV
        rows = [dict(self.ROWS[0], units=1, qty=1, sheets=1.0), dict(self.ROWS[1], model='M2', units=1, qty=1, sheets=0.5, pull_from='')]
        self.assertEqual(len(nest_block('unit_repeat_best', rows)['bins']), 2)
        bk = nest_block(NM.NEST_METHODS['operator']['nest_mode'], rows)
        self.assertEqual((len(bk['bins']), bk['nest_choice']['layout']), (1, 'hybrid')); self.assertIn('D114', bk['nest_choice']['note'])
        self.assertEqual([(len(b), lay) for b, lay in [PV._nest_block(pd.DataFrame(rows), 1220, 2440, 'operator', 3.0)]], [(1, 'hybrid')])
        # the rest of the method is unchanged: no pull-ahead, the library edge (no NEST_EDGE), no extra-sheet allowance
        env = NM.method_env('operator')
        self.assertEqual((env['NEST_MODE'], env['PULL_AHEAD']), ('repeat_first', '0')); self.assertNotIn('NEST_EDGE', env)

    def test_preview_counts_programs_as_the_build(self):
        # two sheets with the same rectangles but different parts are two cutting programs (nesting._gsig), in the preview's
        # choice too: by positions only they were one, and the preview took a mixed layout the build does not take
        import nest_preview as PV
        from types import SimpleNamespace as NS
        R = pd.DataFrame([dict(self.ROWS[0], rid=0, part='a (1200x1500)'), dict(self.ROWS[0], rid=1, part='b (1200x1500)', outline='other')])
        sheet = lambda rid: NS(placed=[NS(key=rid, x=3.0, y=3.0, w=1200.0, h=1500.0)])
        keep = (PV._solve, PV._repeat_layouts); rep = dict(name='unit_repeat_1', k=1, sheets=3, programs=1, net_mm=None, bins=['a', 'b', 'c'])
        PV._solve, PV._repeat_layouts = (lambda *a, **k: [sheet(0), sheet(1)]), (lambda *a, **k: [rep])
        try:
            self.assertEqual(PV._nest_block(R, 1220, 2440, 'repeat_fill', 3.0), (rep['bins'], 'repeat'))     # mixed 2 sheets / 2 programs
        finally:
            PV._solve, PV._repeat_layouts = keep


if __name__ == '__main__':
    unittest.main()
