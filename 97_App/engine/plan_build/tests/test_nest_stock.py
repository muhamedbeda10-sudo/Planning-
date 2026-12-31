"""D261: a free nesting stops at the sheets that are there. Rectangles of a plan size, so the sheets can be counted by hand: a plate of
1200 x 1200 is half a sheet of 1220 x 2440, one of 1200 x 2400 a whole one."""
import json, os, sys, tempfile, unittest
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, '..', 'plan')]
import nesting as N, nest_stock as K, nest_wishes as W, free_nest as FN
from test_nest_wishes import DAY, pieces, rows, sheets

A, B = '1220x2440', '1500x3000'


def there(**k): return [dict(mat='MS HR', thk=5.0, sheet=z.strip('_'), have=n, kept=0, free=n) for z, n in k.items()]


@mock.patch.object(N, 'TRUE_SHAPES', False)
class Held(unittest.TestCase):
    def held(self, S, have, wishes=(), mix='saves'):
        S = S.assign(chosen=False); bl, told = W.nest(S, list(wishes), DAY, mix); got, left, said = K.hold(S, bl, list(wishes), DAY, mix, have, told)
        for z, n in K.by_size(got).items(): self.assertLessEqual(n, next((x['free'] for x in have if x['sheet'] == z), 10**6))
        rids = [int(r) for b in got for r in b['rows'].rid] + [int(r) for r in left.rid]; self.assertEqual(len(rids), len(set(rids)))
        W.check(got, S, S.iloc[:0], {}, left)                                                   # laid + left out = asked
        return got, {(r.model, r.part.split(' ')[0]): int(r.qty) for r in left.itertuples()}, said, told

    def test_enough_or_not_counted_changes_nothing(self):
        S = rows(('M1', 'A', 'plate', 1200, 2400, 3, 3)).assign(chosen=False); bl, _ = W.nest(S, [], DAY)
        for have in (there(**{A: 3}), there(**{B: 0})):
            got, left, said = K.hold(S, bl, [], DAY, 'saves', have); self.assertTrue(all(a is b for a, b in zip(got, bl))); self.assertEqual((sheets(got), len(left)), (3, 0))
        self.assertEqual([(x['sheet'], x['need'], x['used']) for x in K.hold(S, bl, [], DAY, 'saves', there(**{A: 9}))[2]], [(A, 3, 3)])

    def test_the_earliest_order_first_in_whole_units(self):
        S = rows(('M1', 'A', 'plate', 1200, 1200, 4, 4), ('M2', 'B', 'plate', 1200, 1200, 4, 4)).assign(due=['2027-01-09', '2027-01-04'])
        got, left, said, _ = self.held(S, there(**{A: 3})); self.assertEqual((pieces(got), left), ({('M1', 'plate'): 2, ('M2', 'plate'): 4}, {('M1', 'plate'): 2}))
        self.assertEqual((said[0]['need'], said[0]['used'], said[0]['moved']), (4, 3, {}))

    def test_what_does_not_fit_goes_to_another_size_that_is_there(self):
        S = rows(('M1', 'A', 'plate', 1200, 2400, 5, 5)); got, left, said, _ = self.held(S, there(**{A: 2, B: 2}))
        self.assertEqual((dict(K.by_size(got)), left), ({A: 2, B: 2}, {('M1', 'plate'): 1})); self.assertEqual({x['sheet']: (x['need'], x['used'], x['moved']) for x in said}, {A: (5, 2, {B: 2}), B: (0, 2, {})})
        got, left, *_ = self.held(rows(('M1', 'A', 'plate', 1200, 2400, 5, 5)), there(**{A: 2, '1000x2000': 9})); self.assertEqual((dict(K.by_size(got)), left), ({A: 2}, {('M1', 'plate'): 3}))         # it does not fit that one

    def test_another_material_or_thickness_is_never_taken(self):
        for other in (dict(mat='SS'), dict(thk=6.0)):
            got, left, *_ = self.held(rows(('M1', 'A', 'plate', 1200, 2400, 2, 2)), there(**{A: 1}) + [dict(there(**{B: 9})[0], **other)]); self.assertEqual((dict(K.by_size(got)), left), ({A: 1}, {('M1', 'plate'): 1}))

    def test_a_unit_larger_than_the_plate_that_is_there(self):
        got, left, *_ = self.held(rows(('M1', 'A', 'plate', 1200, 2400, 3, 1), ('M1', 'A', 'rib', 600, 400, 2, 1)), there(**{A: 1})); self.assertEqual((sheets(got), left[('M1', 'plate')]), (1, 2))

    def test_none_is_there(self):
        got, left, *_ = self.held(rows(('M1', 'A', 'plate', 1200, 2400, 3, 3)), there(**{A: 0})); self.assertEqual((got, left), ([], {('M1', 'plate'): 3}))

    def test_a_wish_and_orders_apart_hold(self):
        S = rows(('M1', 'A', 'plate', 1200, 1200, 3, 3), ('M2', 'B', 'plate', 1200, 1200, 3, 3)); got, left, *_ = self.held(S, there(**{A: 3}), mix='never')
        self.assertTrue(all(len({bk['rows'].set_index('rid').model[int(p.key)] for p in b.placed}) == 1 for bk in got for b in bk['bins'])); self.assertEqual(sum(pieces(got).values()), 5)
        w = dict(want='per_sheet', model='M1', mat='MS HR', thk=5.0, n=1); got, left, _, told = self.held(rows(('M1', 'A', 'plate', 1200, 1200, 3, 3)), there(**{A: 2}), [w]); self.assertEqual((pieces(got), left), ({('M1', 'plate'): 2}, {('M1', 'plate'): 1})); self.assertIn('before the nest stopped', told[0]['said'])

    def test_loose_pieces_and_the_sheets_that_are_missing(self):
        S = rows(('M1', 'FREE', 'plate', 1200, 1200, 7, 0)).assign(chosen=False); got, left, *_ = self.held(S, there(**{A: 2})); self.assertEqual((pieces(got), left), ({('M1', 'plate'): 4}, {('M1', 'plate'): 3}))
        self.assertEqual(dict(K.short(K.hold(S, W.nest(S, [], DAY)[0], [], DAY, 'saves', there(**{A: 2}))[1], [], DAY, 'saves')), {('MS HR', 5.0, A): 2})

    def test_what_is_left_is_named_with_its_order(self):
        S = rows(('M1', 'FREE', 'plate', 1200, 1200, 2, 0), ('M2', 'B', 'plate', 1200, 1200, 1, 1)); x, = FN.left_out(S, [dict(model='M2', mo='B')], {('MS HR', 5.0, A): 2})
        self.assertEqual((x['sheet'], x['sheets'], x['qty'], [(p['model'], p['mo'], p['order'], p['qty']) for p in x['parts']]), (A, 2, 3, [('M1', '', None, 2), ('M2', 'B', 0, 1)]))


@mock.patch.object(N, 'TRUE_SHAPES', False)
class Whole(unittest.TestCase):
    """through free_nest.nest: what is left out never goes beside the others against what the person asked. nest() sets PROGRESS and KEEP_WAYS: they are put back for the tests after it"""
    def nest(self, S, **job):
        with tempfile.TemporaryDirectory() as d, mock.patch.multiple(N, PROGRESS=False, KEEP_WAYS=0), mock.patch.object(FN, 'unit_rows', return_value=None), mock.patch.object(FN, 'rows_of', return_value=(S.assign(chosen=S.get('chosen', False)), [])), mock.patch.dict(os.environ, NEST_CACHE=d):
            with open(os.path.join(d, 'job.json'), 'w') as f: json.dump(dict(dict(method='x', draft={'M1': 1}, lines=[dict(model='M1', qty=1, order=None)], there=there(**{A: 1})), **job), f)
            R = FN.nest(d)
        return {(p['model'], p['part'].split(' ')[0]): p['placed'] for b in R['blocks'] for p in b['parts']}, {(p['model'], p['part'].split(' ')[0]): p['qty'] for x in R['left'] for p in x['parts']}, sum(x['sheets'] for x in R['left']), R['totals']

    def test_what_is_left_goes_beside_only_where_it_may(self):
        S = rows(('M1', 'A', 'plate', 1200, 1700, 1, 1), ('M2', 'B', 'rib', 500, 500, 4, 4)); rib = dict(want='alone', parts=[dict(model='M2', assy='TC', part='rib (500x500)', thk=5, mat='MS HR')])
        laid, left, short, t = self.nest(S, mix='always'); self.assertEqual((laid[('M2', 'rib')], left, short, t['pieces'], t['placed']), (2, {('M2', 'rib'): 2}, 1, 5, 3))
        for k in (dict(mix='never'), dict(mix='always', wishes=[rib])): laid, left, *_ = self.nest(S, **k); self.assertEqual((laid, left), ({('M1', 'plate'): 1}, {('M2', 'rib'): 4}))
        w = dict(want='per_sheet', model='M1', mat='MS HR', thk=5.0, n=1); laid, left, short, _ = self.nest(rows(('M1', 'A', 'plate', 1200, 700, 4, 4)), wishes=[w]); self.assertEqual((laid, left, short), ({('M1', 'plate'): 1}, {('M1', 'plate'): 3}, 3))

    def test_orders_apart_lack_a_sheet_each(self):
        *_, short, _ = self.nest(rows(('M0', 'Z', 'plate', 1200, 2400, 1, 1), ('M1', 'A', 'plate', 1200, 1200, 1, 1), ('M2', 'B', 'plate', 1200, 1200, 1, 1)), mix='never'); self.assertEqual(short, 2)

    def test_a_chosen_sheet_is_kept(self):
        S = rows(('M1', 'A', 'plate', 1200, 2400, 3, 3)).assign(chosen=True); laid, left, *_ = self.nest(S, there=there(**{A: 1, B: 5})); self.assertEqual((laid, left), ({('M1', 'plate'): 1}, {('M1', 'plate'): 2}))

    def test_nothing_is_there(self):
        laid, left, short, t = self.nest(rows(('M1', 'A', 'plate', 1200, 2400, 3, 3)), there=there(**{A: 0})); self.assertEqual((laid, left, short, t['sheets'], t['pieces']), ({}, {('M1', 'plate'): 3}, 3, 0, 3))


if __name__ == '__main__': unittest.main()
