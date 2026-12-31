# Week 50 nest review (Beda 12-12, #428): the cases Beda found on the v1 nests, kept as regressions.
#   #430 overlaps: a drawing a few tenths over its plan size was nested at the plan size and cut at its own size, so it ran
#        into its gap-0 neighbour (17-12 N05 8 mm: TN Base channel outer short side of 14003E16M17, drawing 1132.16 x 348.32,
#        plan 1132 x 348).
#   #431 pairs: angled / cut-corner parts placed one per box, all the same way (12-12 N17 8 mm: #470 rib of 44004E13M12;
#        #206 rib and #208 stiffener of 14006E16M16; #180 stiffener of 14006E15M16).
#   #432 fill / merge / flag: thick sheets nearly empty (12-12 16 mm at 4%, 17-12 20 mm at 5%) because a sheet took later
#        pieces of its own model only (D167) and of its own sheet size only. Fixture L_base_W50_v1_thick.pkl = the v1 plan rows
#        of 8 / 10 / 16 / 20 mm before pull-ahead (Data_Bodor with the pulled pieces put back on their day, Data_Pull).
import math, os, sys, tempfile, types, unittest, unittest.mock
PLAN = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan')
sys.path.insert(0, PLAN)
import pandas as pd
import pytest
import nest_engine as ne
import nesting as N
import nest_pairs as NPR
import nest_dxf as X
import nest_sparrow_adapter as nsa


def row(model, part, L, W, thk):
    return types.SimpleNamespace(model=model, part=part, L=L, W=W, thk=thk, rid=1)


class Overlap430(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = N.library()

    def test_base_channel_is_nested_at_its_drawing_size(self):
        s = self.lib.shape(row('14003E16M17', 'Base channel outer short side', 1132.0, 348.0, 8.0), 'TN')
        self.assertEqual(s['outline'], 'geo:GC7CA3D20E2')
        self.assertEqual((s['L'], s['W']), (1132.16, 348.32))

    def test_turned_plan_size_keeps_the_plan_turn(self):
        s = self.lib.shape(row('14003E16M17', 'Base channel outer short side', 348.0, 1132.0, 8.0), 'TN')
        self.assertEqual((s['L'], s['W']), (348.32, 1132.16))

    def test_w50_sheet_cuts_with_no_overlap(self):
        # four base channels stacked on a common line (gap 0), as on 17-12 N05: every one exact, none overlapping
        s = self.lib.shape(row('14003E16M17', 'Base channel outer short side', 1132.0, 348.0, 8.0), 'TN')
        b = ne.Bin(1220, 2440, m=3.0)
        b.placed = [ne.Placed(k, 3.0, 3.0 + (k - 1) * s['W'], s['L'], s['W'], False) for k in range(1, 5)]
        R = pd.DataFrame([dict(no=k, model='14003E16M17', assy='TN', part='Base channel outer short side', L=s['L'], W=s['W'],
                               outline=s['outline'], conf='High', geo_conf='High') for k in range(1, 5)])
        bk = dict(day='17-Dec Thu', machine='Bodor 2', mat='MS HR', thk=8.0, size='1220x2440', W=1220, H=2440, i=5,
                  tab='17- N05 B2 MS8 1220x2440', rows=R, lay=[(b, 1)])
        pcs = X.layout(bk, b, self.lib.O)
        self.assertTrue(all(x['exact'] for _, x in pcs), [x['reason'] for _, x in pcs])
        self.assertEqual(X.overlaps([x for _, x in pcs]), [])
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(X.write_all([bk], d, self.lib.O)[0]['check_pieces'], 0)


def rows(lib, specs):
    """block rows (the columns the rectangle engine reads) of [(model, assy, part, L, W, qty, units)]"""
    out = []
    for i, (model, assy, part, L, W, qty, units) in enumerate(specs, 1):
        s = lib.shape(row(model, part, L, W, 8.0), assy)
        out.append(dict(rid=i, no=i, model=model, assy=assy, part=part, L=s['L'], W=s['W'], qty=qty, units=units, filler=False,
                        outline=s['outline'], area=s['area'], conf='High', geo_conf='High'))
    return pd.DataFrame(out)


class Pairs431(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = N.library()

    def test_w50_angled_parts_pair(self):
        # (model, part, L, W) -> the pair box is at most this share of two single boxes
        for model, part, L, W, most in [('44004E13M12', 'Inner/Outer Supporting Rod Angle Rib', 75, 65, 0.6),       # #470
                                        ('14006E16M16', 'Inner/Outer Supporting Rod Rib', 140, 70, 0.6),            # #206
                                        ('14006E16M16', 'Lower Pressing Beam Stiffener', 147, 140, 0.8),           # #208
                                        ('14006E15M16', 'Lower Pressing Beam Stiffener', 150, 147, 0.75)]:         # #180
            R = rows(self.lib, [(model, 'CF', part, L, W, 2, 1)])
            x = next(R.itertuples()); pr = N.pair_of(x.outline, x.L, x.W)
            self.assertIsNotNone(pr, part)
            self.assertLessEqual(pr.w * pr.h, most * 2 * L * W, part)
            a, b = pr.shapes
            self.assertLessEqual(a.intersection(b).area, 1e-6, part)      # touching on a common line, never overlapping

    def test_a_rectangular_part_is_not_paired(self):
        R = rows(self.lib, [('14003E16M17', 'TN', 'Base channel outer short side', 1132, 348, 2, 1)])
        x = next(R.itertuples()); self.assertIsNone(N.pair_of(x.outline, x.L, x.W))

    def test_a_pair_longer_than_the_sheet_is_two_pieces(self):
        """71047E11M11, 16 mm: two parts of 2150 side by side made a pair of 2725, and the whole nesting stopped"""
        R = rows(self.lib, [('44004E13M12', 'CF', 'Inner/Outer Supporting Rod Angle Rib', 75, 65, 2, 1)]); two = N.pair_of
        long = NPR.Pair(2725.0, 262.0, two(R.outline.iloc[0], 75, 65).shapes)
        with unittest.mock.patch.object(N, 'pair_of', lambda *a: long): bins = N._rect_solve(R, 1220, 2440)
        self.assertEqual([getattr(p, 'pair', None) for b in bins for p in b.placed], [None, None])

    def test_w50_ribs_nest_in_pairs_and_cut_exact(self):
        # 89 #470 ribs (12-12 N17: one per 75 x 65 box, 88 boxes) -> 44 pairs + 1 alone, true shapes, no overlap, all exact
        R = rows(self.lib, [('44004E13M12', 'CF', 'Inner/Outer Supporting Rod Angle Rib', 75, 65, 89, 89)])
        bins = N._rect_solve(R, 1220, 2440)
        placed = [p for b in bins for p in b.placed]
        self.assertEqual(len(placed), 89)
        self.assertEqual(len({id(p.pair) for p in placed if getattr(p, 'pair', None)}), 44)
        self.assertEqual(nsa.check(bins, {1: 89}), [])
        self.assertLess(sum(b.used() for b in bins), 89 * 75 * 65 * 0.6)                   # true area, not 89 boxes
        bk = dict(day='12-Dec Sat', machine='Bodor 2', mat='MS HR', thk=8.0, size='1220x2440', W=1220, H=2440, i=17,
                  tab='12- N17 B2 MS8 1220x2440', rows=R, lay=[(b, 1) for b in bins])
        for b, _ in bk['lay']:
            pcs = X.layout(bk, b, self.lib.O)
            self.assertTrue(all(x['exact'] for _, x in pcs), [x['reason'] for _, x in pcs if not x['exact']][:3])
            self.assertEqual(X.overlaps([x for _, x in pcs]), [])

    def test_pairs_come_back_as_pairs(self):
        # a tail sheet re-nested (nest_block) or a repeat kit keeps its pairs: unplace gives one pair piece per pair
        R = rows(self.lib, [('14006E16M16', 'CF', 'Inner/Outer Supporting Rod Rib', 140, 70, 5, 5)])
        bins = N._rect_solve(R, 1220, 2440)
        again = N.ne.unplace([p for b in bins for p in b.placed])
        self.assertEqual(sorted(p.pair is not None for p in again), [False, True, True])


HERE = os.path.dirname(os.path.abspath(__file__))


@pytest.mark.xdist_group('w50_fill')      # one worker builds it once (half a minute to two)
class FillMergeFlag432(unittest.TestCase):
    """the thick plates of W50, nested with rectangles (the pull logic is the same, the test runs in seconds), pull-ahead on.
    Before #432 (D167, same sheet size): 44 sheets drawn, 13 under 40% (16 mm 4%, 20 mm 5%)."""
    @classmethod
    def setUpClass(cls):
        cls.L = pd.read_pickle(os.path.join(HERE, 'fixtures', 'L_base_W50_v1_thick.pkl'))
        keep = (N.TRUE_SHAPES, N.PULL_SCOPE); N.TRUE_SHAPES, N.PULL_SCOPE = False, 'any'
        try:
            cls.bl, cls.W, cls.LG = N.build(cls.L, pull=True)
        finally:
            N.TRUE_SHAPES, N.PULL_SCOPE = keep

    def sheets(self, **k):
        return [b.used() / (bk['W'] * bk['H']) for bk in self.bl if all(bk[c] == v for c, v in k.items()) for b in bk['bins']]

    def test_w50_thick_sheets_filled(self):
        self.assertEqual(N.PULL_SCOPE, 'any')                                  # NR31 (ADR 0044)
        self.assertLessEqual(sum(len(bk['bins']) for bk in self.bl), 34)      # was 44
        self.assertTrue(all(u >= N.LOW_USE for u in self.sheets(day='12-Dec Sat', thk=16.0)), self.sheets(day='12-Dec Sat', thk=16.0))
        self.assertEqual(len(self.sheets(thk=20.0)), 2)                        # was 3, the last at 5%
        self.assertLessEqual(sum(u < N.LOW_USE for u in self.sheets()), 3)     # was 13
        self.assertIn('other model', set(self.LG.priority))                    # any model, not one model per sheet (D167)

    def test_a_piece_may_fill_another_sheet_size(self):
        # 8 mm: pieces of 1220 x 2440 rows of later days fill 1500 x 3000 sheets of 12-12; the pull row takes the sheet's size
        # and its share of sheets in sheets of that size
        L = self.L.reset_index(drop=True)
        x = self.LG[[L.at[r, 'size'] != s for r, s in zip(self.LG.rid_from, self.LG.sheet)]]
        self.assertTrue(len(x))
        for r in x.itertuples():
            w = self.W[self.W.rid == r.rid_to].iloc[0]
            self.assertEqual(w['size'], r.sheet)
            self.assertAlmostEqual(w.sheets, self.LG[self.LG.rid_to == r.rid_to].sheets.sum())          # a row can be pulled in two steps (D259)

    def test_nothing_cut_twice_and_pulls_only_ahead(self):
        base = lambda p: p.split(N.PULLTAG)[0]
        K = ['model', 'mo', 'assy']
        self.assertEqual(self.L.groupby(K + ['part']).qty.sum().to_dict(), self.W.assign(part=self.W.part.map(base)).groupby(K + ['part']).qty.sum().to_dict())
        days = list(dict.fromkeys(self.L.day))
        self.assertTrue(all(days.index(a) < days.index(b) for a, b in zip(self.LG.to_day, self.LG.from_day)))
        self.assertTrue(((self.W.pull_from == '') | (self.W.units == 0)).all())
        for bk in self.bl:
            self.assertEqual(bk['bad'], [], bk['day'])
            self.assertGreaterEqual(bk['issue'], len(bk['bins']), bk['day'])

    def test_a_whole_sheet_day_is_filled_without_a_new_sheet(self):
        # #458 (ADR 0047, Beda 12-12): a block whose own plan is whole sheets still takes later pieces; the pulled row rides on
        # the sheets already issued (carries at most the block's spare), so the day's issue does not go up
        full = [bk for bk in self.bl if ((bk['rows'].pull_from != '') & (bk['rows'].sheets == 0)).any()]
        self.assertTrue(full, 'the fixture should fill a block whose sheets were all spoken for')
        for bk in self.bl:
            pulled = bk['rows'][bk['rows'].pull_from != '']
            self.assertTrue((pulled.sheets >= 0).all())
            self.assertEqual(bk['issue'], math.ceil(round(float(bk['rows'].sheets.sum()), 2) - 1e-6))
            self.assertLessEqual(max(bk['issue'], len(bk['bins'])), max(math.ceil(round(bk['net_own'], 2) - 1e-6), bk['drawn_own']), bk['day'])
        self.assertLess(self.W.sheets.sum(), self.L.sheets.sum())             # the pulled shares that rode on issued sheets leave the plan
        got = self.LG.groupby('rid_to').sheets.sum()                          # a part pulled twice into one block is one row (its ledger lines add up)
        self.assertTrue(((got - self.W.set_index('rid').loc[got.index, 'sheets']).abs() < 0.011).all())
        self.assertFalse(self.W.duplicated(['day', 'machine', 'model', 'mo', 'assy', 'thk', 'size', 'part']).any())

    def test_a_sheet_still_low_is_cut_from_a_remnant(self):
        low = [(bk, k) for bk in self.bl for k, (b, _) in enumerate(bk['lay'], 1) if b.used() / (bk['W'] * bk['H']) < N.LOW_USE]
        self.assertTrue(low)                                                   # 17-12 is the week's last day: nothing to pull
        for bk, k in low:
            self.assertIn(k, bk['low_use'])
            self.assertTrue(any(f'layout {k} uses' in r and 'cut from a remnant' in r for r in bk['review']), bk['review'])
        bk, k = low[0]
        N.number(self.bl, self.W)
        with tempfile.TemporaryDirectory() as d:
            rows = [r for r in X.write_all([bk], d, N.library().O) if r['layout'] == k]
        self.assertEqual(rows[0]['remnant'], 'cut from a remnant')
        self.assertLess(rows[0]['use_pct'], 100 * N.LOW_USE)


class Consolidate432(unittest.TestCase):
    def test_the_emptiest_sheet_goes_into_the_free_space(self):
        # 3 sheets: two half full, one with a small piece -> the small piece fits beside the others: 2 sheets
        bins = N.ne.first_fit([N.ne.Piece(1, 1200, 1200)], 1220, 2440) + N.ne.first_fit([N.ne.Piece(2, 1200, 1200)], 1220, 2440) \
            + N.ne.first_fit([N.ne.Piece(3, 300, 200)], 1220, 2440)
        out = N.consolidate(bins, 1220, 2440, 5.0)
        self.assertEqual(len(out), 2)
        self.assertEqual(sorted(p.key for b in out for p in b.placed), [1, 2, 3])
        self.assertEqual(N.ne.check(out, {1: 1, 2: 1, 3: 1}), [])

    def test_low_sheets_nested_again_together(self):
        # two sheets, each with one 1200 x 950 plate (38%) placed in the middle (as a true-shape engine may leave it): neither
        # fits in the other's free space, nested again together they share one sheet
        def mid(k):
            b = N.ne.Bin(1220, 2440, m=5.0); b.put(k, 0, 700, 1200 + N.ne.GAP, 950 + N.ne.GAP, False); return b
        out = N.consolidate([mid(1), mid(2)], 1220, 2440, 5.0)
        self.assertEqual(len(out), 1)
        self.assertEqual(sorted(p.key for p in out[0].placed), [1, 2])
        self.assertEqual(N.ne.check(out, {1: 1, 2: 1}), [])

    def test_nothing_gained_nothing_changed(self):
        bins = [N.ne.first_fit([N.ne.Piece(k, 1200, 2400)], 1220, 2440)[0] for k in (1, 2)]
        self.assertIs(N.consolidate(bins, 1220, 2440, 5.0), bins)


if __name__ == '__main__':
    unittest.main()
