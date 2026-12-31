"""D254, the request «say what you want»: orders mixed only where that saves a sheet, orders that only fill free room, wishes on parts and
what each costs in sheets. The parts are rectangles of the plan size (no drawing), so a sheet's count can be worked out by hand."""
import collections, contextlib, os, sys, unittest
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'plan'))
import pandas as pd
import free_nest as FN, nesting as N, nest_wishes as W

DAY = 'Free'; W_MIX = 'saves', 'always', 'never'


def rows(*xs):
    """(model, mo, part, L, W, pieces, units) -> the rows of a request"""
    return pd.DataFrame([dict(rid=i, day=DAY, due='', machine='Bodor', mat='MS HR', thk=5.0, size='1220x2440', model=m, so='FREE', mo=mo, assy='TC', part=f'{part} ({L}x{w})', units=u, qty=q,
                              sheets=round(1.15 * q * L * w / (1220 * 2440), 4), net=round(q * L * w / (1220 * 2440), 4), o=0, pc_area=L * w, L=float(L), W=float(w), filler=False, pull_from='')
                         for i, (m, mo, part, L, w, q, u) in enumerate(xs, 1)])


def pieces(blocks):
    got = collections.Counter(); left = collections.Counter()
    for bk in blocks:
        for r in bk['rows'].itertuples(): left[r.model, r.part.split(' ')[0]] += int(r.qty)
        name = {int(r.rid): (r.model, r.part.split(' ')[0]) for r in bk['rows'].itertuples()}
        for b in bk['bins']:
            for p in b.placed: got[name[int(p.key)]] += 1
    assert got == left, (got, left)                      # every row's pieces lie on its block's sheets
    return dict(got)


def sheets(blocks): return W.count(blocks)


@mock.patch.object(N, 'TRUE_SHAPES', False)
class Asked(unittest.TestCase):
    HALF = [('M1', 'A', 'plate', 1200, 1200, 1, 1), ('M2', 'B', 'plate', 1200, 1200, 1, 1)]             # half a sheet each
    FULL = [('M1', 'A', 'plate', 1200, 2400, 2, 2), ('M2', 'B', 'plate', 1200, 2400, 1, 1)]             # a sheet each

    def test_orders_share_a_sheet_only_where_it_saves_one(self):
        for mix, n in (('saves', 1), ('always', 1), ('never', 2)):
            bl, _ = W.nest(rows(*self.HALF), [], DAY, mix); self.assertEqual((mix, sheets(bl)), (mix, n)); self.assertEqual(pieces(bl), {('M1', 'plate'): 1, ('M2', 'plate'): 1})
        bl, _ = W.nest(rows(*self.FULL), [], DAY, 'saves'); self.assertEqual((sheets(bl), len(bl)), (3, 2))          # nothing to save: each order by itself
        self.assertEqual([b['rows'].model.nunique() for b in bl], [1, 1])

    def test_only_the_emptiest_sheets_are_shared(self):
        bl, _ = W.nest(rows(('M1', 'A', 'plate', 1200, 1200, 5, 5), ('M2', 'B', 'plate', 1200, 1200, 5, 5)), [], DAY, 'saves')
        both = [b for bk in bl for b in bk['bins'] if len({bk['rows'].set_index('rid').model[int(p.key)] for p in b.placed}) > 1]
        self.assertEqual((sheets(bl), len(both)), (5, 1)); self.assertEqual(pieces(bl), {('M1', 'plate'): 5, ('M2', 'plate'): 5})

    def test_a_part_alone_and_its_cost(self):
        S = rows(('M1', 'A', 'plate', 1200, 1200, 1, 1), ('M1', 'A', 'rib', 600, 400, 2, 1)); wish = dict(want='alone', parts=[dict(model='M1', assy='TC', part='rib (600x400)', thk=5, mat='MS HR')])
        bl, told = W.nest(S, [wish], DAY); self.assertEqual((sheets(bl), told[0]['sheets'], told[0]['without'], told[0]['cost']), (2, 2, 1, 1))
        self.assertEqual(sorted(tuple(sorted(set(b['rows'].part))) for b in bl), [('plate (1200x1200)',), ('rib (600x400)',)]); self.assertTrue(all(b['closed'] for b in bl if 'rib (600x400)' in set(b['rows'].part)))

    def test_units_on_a_sheet(self):
        S = rows(('M1', 'A', 'plate', 1200, 800, 5, 5)); w = dict(want='per_sheet', model='M1', mat='MS HR', thk=5.0, n=2)
        bl, told = W.nest(S, [w], DAY); self.assertEqual(sorted(len(b.placed) for bk in bl for b in bk['bins']), [1, 2, 2]); self.assertEqual((pieces(bl), told[0]['cost']), ({('M1', 'plate'): 5}, 1))
        for n, u, say in ((4, 5, 'do not fit'), (6, 5, 'fewer units'), (2, 0, 'loose pieces')):
            bl, told = W.nest(rows(('M1', 'A', 'plate', 1200, 800, 5, u)), [dict(w, n=n)], DAY); self.assertIn(say, told[0]['said']); self.assertEqual((sheets(bl), pieces(bl), told[0]['cost']), (2, {('M1', 'plate'): 5}, 0))

    def test_a_clean_end(self):
        w = dict(want='clean_end', mat='MS HR', thk=5.0, n=1000); S = rows(('M1', 'A', 'plate', 1200, 600, 7, 7))         # 4 a sheet: 4 and 3; the emptiest one laid on 1440 mm holds 2
        bl, told = W.nest(S, [w], DAY); self.assertEqual(pieces(bl), {('M1', 'plate'): 7}); self.assertEqual((told[0]['without'], told[0]['said']), (2, ''))
        self.assertGreaterEqual(max(W._end(b) for bk in bl for b in bk['bins']), 1000); self.assertTrue(all(b.H == 2440 for bk in bl for b in bk['bins']))
        bl, told = W.nest(rows(('M1', 'A', 'plate', 1200, 2400, 2, 2)), [w], DAY); self.assertIn('longer than the rest', told[0]['said']); self.assertEqual((sheets(bl), told[0]['cost']), (2, 0))

    def test_a_clean_end_of_a_sheet_that_two_orders_share(self):
        """the shared sheet's rows were named anew by an earlier step: no piece of them may be lost for it (found by the reader of pull request 160)"""
        w = dict(want='clean_end', mat='MS HR', thk=5.0, n=1000)
        for wishes in ([w], [w, dict(w, n=900)]):
            for S in (rows(('M1', 'A', 'plate', 1200, 700, 1, 1), ('M2', 'B', 'plate', 1200, 700, 1, 1)), rows(('M1', 'A', 'plate', 1200, 600, 5, 5), ('M2', 'B', 'plate', 1200, 600, 6, 6))):
                bl, told = W.nest(S, wishes, DAY, 'saves'); self.assertEqual(pieces(bl), {(r.model, 'plate'): r.qty for r in S.itertuples()}); W.check(bl, S, [], {})
                self.assertGreaterEqual(max(W._end(b) for bk in bl for b in bk['bins']), 1000)

    def test_loose_parts_are_one_group_and_need_no_mixing(self):
        S = rows(('M1', 'FREE', 'plate', 1200, 1200, 1, 0), ('M2', 'FREE', 'plate', 1200, 1200, 1, 0))
        for mix in W_MIX: self.assertEqual((mix, sheets(W.nest(S, [], DAY, mix)[0])), (mix, 1))

    def test_orders_never_mixed_are_not_mixed_by_a_wish(self):
        rib = dict(model='M1', assy='TC', part='rib (600x400)', thk=5, mat='MS HR'); S = rows(('M1', 'A', 'rib', 600, 400, 2, 1), ('M1', 'B', 'rib', 600, 400, 2, 1))
        for want in ('alone', 'together'):
            bl, told = W.nest(S, [dict(want=want, parts=[rib])], DAY, 'never'); self.assertEqual((want, sheets(bl), told[0]['cost']), (want, 2, 0)); self.assertTrue(all(b['rows'].mo.nunique() == 1 for b in bl))
            self.assertEqual(sheets(W.nest(S, [dict(want=want, parts=[rib])], DAY, 'saves')[0]), 1)

    def test_units_on_a_sheet_are_counted_for_each_order(self):
        S = rows(('M1', 'A', 'plate', 1200, 1200, 1, 1), ('M1', 'B', 'plate', 1200, 1200, 1, 1)); w = dict(want='per_sheet', model='M1', mat='MS HR', thk=5.0, n=1)
        bl, told = W.nest(S, [w], DAY, 'saves'); self.assertEqual((sheets(bl), told[0]['cost'], told[0]['said']), (2, 1, ''))

    def test_an_order_without_a_day_fills_after_those_that_have_one(self):
        S = rows(('M1', 'A', 'plate', 1200, 1200, 1, 1)); F = rows(('M2', 'B', 'rib', 600, 400, 6, 6), ('M3', 'C', 'rib', 600, 400, 6, 6)).assign(rid=[50, 51], due=['', '2026-12-05'])
        bl, _ = W.nest(S, [], DAY); W.rows_now(bl, S)
        with mock.patch.dict(os.environ, NEST_FIRST='due,sheets'), self.fillable({50: 6, 51: 6}): bl, got = W.fill(bl, F, DAY)
        self.assertEqual((got[51] > 0, got[50]), (True, 0))

    def test_a_piece_that_went_astray_stops_the_trial(self):
        S = rows(*self.FULL); bl, _ = W.nest(S, [], DAY, 'saves'); W.check(bl, S, [], {})
        for wrong in (lambda r: r.assign(qty=r.qty - 1), lambda r: r.assign(mo='Z')):
            bad = [dict(bl[0], rows=wrong(bl[0]['rows'])), *bl[1:]]
            with self.assertRaisesRegex(AssertionError, 'do not add up'): W.check(bad, S, [], {})

    def test_a_wish_after_one_that_took_everything(self):
        S = rows(('M1', 'A', 'plate', 1200, 800, 2, 2), ('M1', 'A', 'rib', 600, 400, 2, 2)); part = lambda n, d: dict(model='M1', assy='TC', part=f'{n} ({d})', thk=5, mat='MS HR')
        both = [part('plate', '1200x800'), part('rib', '600x400')]; units = dict(want='per_sheet', model='M1', mat='MS HR', thk=5.0, n=1)
        for wishes in ([dict(want='together', parts=both), units], [dict(want='alone', parts=both), dict(want='together', parts=both)], [dict(want='together', parts=both)] * 2, [units, units]):
            for mix in W_MIX:
                bl, told = W.nest(S, wishes, DAY, mix); self.assertEqual(pieces(bl), {('M1', 'plate'): 2, ('M1', 'rib'): 2}); self.assertEqual(len(told), 2)

    def test_a_wish_of_nothing_is_said(self):
        _, told = W.nest(rows(*self.HALF), [dict(want='per_sheet', model='M9', mat='MS HR', thk=5.0, n=1)], DAY); self.assertEqual(told[0]['said'], 'none of its parts is laid here')

    def test_together_takes_the_rest_only_for_a_sheet_less(self):
        part = lambda m: dict(model=m, assy='TC', part='rib (600x400)', thk=5, mat='MS HR'); w = dict(want='together', parts=[part('M1'), part('M2')])
        S = rows(('M1', 'A', 'rib', 600, 400, 2, 1), ('M2', 'B', 'rib', 600, 400, 2, 1), ('M1', 'A', 'plate', 1200, 1200, 1, 1))
        bl, told = W.nest(S, [w], DAY); self.assertEqual((sheets(bl), told[0]['cost']), (2, 1))                             # rectangles alone: nothing lies beside
        with self.fillable({3: 1}): bl, told = W.nest(S, [w], DAY)
        self.assertEqual((sheets(bl), told[0]['cost']), (1, 0)); self.assertEqual(pieces(bl), {('M1', 'rib'): 2, ('M2', 'rib'): 2, ('M1', 'plate'): 1})

    def fillable(self, more):
        """the search for free room answers `more`; the sheets are laid as rectangles all the same"""
        real = N.nest_groups
        def nest(*a):
            with mock.patch.object(N, 'TRUE_SHAPES', False): return real(*a)
        @contextlib.contextmanager
        def on():
            with mock.patch.multiple(W.NW, rows_on=lambda: 6, beside=lambda R, bins, T, *a: {r: min(n, int(T.set_index('rid').qty[r])) for r, n in more.items() if r in set(T.rid)}), \
                    mock.patch.multiple(N, nest_groups=nest, _prefetch=lambda *a: None, TRUE_SHAPES=True): yield
        return on()

    def test_an_order_that_fills_never_opens_a_sheet(self):
        S = rows(('M1', 'A', 'plate', 1200, 1200, 1, 1)); F = rows(('M2', 'B', 'rib', 600, 400, 9, 9)).assign(rid=[50])
        for offer, taken in ((4, 4), (9, 7), (0, 0)):                                      # 9 do not fit beside the plate; a part of them does
            bl, _ = W.nest(S, [], DAY); W.rows_now(bl, S)
            with self.fillable({50: offer}): bl, got = W.fill(bl, F, DAY)
            self.assertEqual(sheets(bl), 1); self.assertLessEqual(got[50], 6); self.assertEqual(got[50] > 0, taken > 0); self.assertEqual(pieces(bl).get(('M2', 'rib'), 0), got[50])

    def test_what_is_left_of_each_order_is_named(self):
        orders = [dict(model='M1', mo='A', role='whole', units=1), dict(model='M2', mo='', role='fill', units=9)]
        S = rows(('M1', 'A', 'plate', 1200, 1200, 1, 1), ('M2', 'FREE1', 'rib', 600, 400, 4, 0)); bl, _ = W.nest(S, [], DAY)
        line = lambda i, m, part, q: dict(order=i, model=m, assy='TC', part=part, thk=5, mat='MS HR', size='1220x2440', qty=q, units=1)
        a, b = FN.orders_now(orders, [line(0, 'M1', 'plate (1200x1200)', 1), line(1, 'M2', 'rib (600x400)', 9)], bl)
        self.assertEqual((a['pieces'], a['placed'], a['left']), (1, 1, [])); self.assertEqual((b['pieces'], b['placed'], b['left'][0]['qty']), (9, 4, 5))

    def test_the_earliest_order_is_cut_first_and_has_its_colour(self):
        S = rows(*self.FULL); bl, _ = W.nest(S, [], DAY, 'always'); W.by_due(bl, {('M1', 'A'): '2026-12-09', ('M2', 'B'): '2026-12-02'})
        model = dict(zip(S.rid, S.model)); self.assertEqual([model[int(b.placed[0].key)] for b in bl[0]['bins']], ['M2', 'M1', 'M1'])
        bk = dict(bl[0], rows=bl[0]['rows'].assign(no=bl[0]['rows'].rid)); W.colours(bk, [dict(model='M1', mo='A'), dict(model='M2', mo='B')], lambda i, x: x['mo'])
        self.assertEqual([bk['orders'][k][0] for k in sorted(bk['orders'])], ['1: M1 A', '2: M2 B']); self.assertEqual(len(set(bk['colour'].values())), 2)


class First(unittest.TestCase):
    def test_what_matters_first(self):
        import nest_modes as NM
        for said, worth in (('', 5), ('programs,sheets,due,clean', 1), ('sheets,programs,due,clean', 5)):
            with mock.patch.dict(os.environ, NEST_FIRST=said): self.assertEqual(NM.worth(), worth)


if __name__ == '__main__': unittest.main()
