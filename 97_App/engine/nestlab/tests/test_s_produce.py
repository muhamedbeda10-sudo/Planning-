"""S1 to S5: programs, kits, the rule between them, later pieces and presets, on shapes written here. Rectangles is the engine;
the true-shape one is used where NESTBOLT is set."""
import os
import sys
import unittest
from collections import Counter
from dataclasses import replace

import shapely

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from nestlab.place import EngineError, Need, Nestbolt, Rectangles, run                       # noqa: E402
from nestlab.produce import (PRESETS, Later, Order, Result, Search, Strategy, choose, compare, complete_units, fill, limiting, mixed, produce, programs, repeated,  # noqa: E402
                             search)
from nestlab.rules import LineRule, Margins, Profile, Shape, Sheet               # noqa: E402

FLAT = Profile('flat', lines=LineRule(sheet_edge=True))
E = [Rectangles()]


def box(name, w, h, hole=None):
    p = shapely.box(0, 0, w, h)
    return Shape.of_polygon(name, p.difference(shapely.box(*hole)) if hole else p)


def order(*each, units=1, sheet=(100, 100), extra=(), profile=FLAT): return Order(Sheet(*sheet), [Need(s, n) for s, n in each], units, profile, [Need(s, n) for s, n in extra])


class Dear:
    """An engine that needs a sheet for every piece."""
    name, version = 'dear', '1'

    def place(self, job, seed, budget):
        from nestlab.place.job import Proposal
        from nestlab.rules import Placement
        return Proposal(tuple(((n, Placement(0, 0)),) for n, c in job.wanted.items() for _ in range(c)), True)


class Broken:
    name, version = 'broken', '1'

    def place(self, job, seed, budget): raise EngineError('is not there')


class Programs(unittest.TestCase):
    def test_equal_sheets_are_one_program(self):
        a = box('a', 50, 50)
        r = Result(o := order((a, 1), units=9), tuple(programs(run(o.job(9), Rectangles()))))
        self.assertEqual((r.sheets, [p.runs for p in r.programs], r.made, r.missing, r.ok, r.complete), (3, [2, 1], {'a': 9}, {}, True, 9))

    def test_complete_units(self):
        a, b = box('a', 50, 50), box('b', 100, 50)
        o = order((a, 2), (b, 1), units=3)
        r = repeated(o, E, 1)
        self.assertEqual((r.complete, r.finished()), (3, [1, 2, 3]))
        short = replace(r, programs=(replace(r.programs[0], runs=2),))
        self.assertEqual((short.complete, short.missing, short.ok), (2, {'a': 2, 'b': 1}, False))
        self.assertEqual((complete_units([r, short]), limiting([r, short])), (2, ['a', 'b']))
        self.assertEqual(limiting([r]), [])
        with self.assertRaises(ValueError): complete_units([])

    def test_numbers(self):
        r = repeated(order((box('a', 50, 100), 2), units=4), E, 1).numbers()
        self.assertEqual((r['sheets'], r['programs'], r['utilisation'], r['complete'], r['ok']), (4, 1, 1.0, 4, True))
        self.assertAlmostEqual(r['cut_length'], 400)                    # the shared line of every sheet

    def test_what_is_left_of_an_order(self):
        """Pieces taken for another day: a unit something was taken from is no whole unit any more."""
        a, b = box('a', 50, 50), box('b', 100, 50)
        o = order((a, 2), (b, 1), units=5)
        for done, units, extra in (({}, 5, {}), ({'a': 1}, 4, {'a': 1, 'b': 1}), ({'a': 4, 'b': 1}, 3, {'b': 1}), ({'a': 10}, 0, {'b': 5})):
            left = o.less(done)
            self.assertEqual((left.units, {n.shape.name: n.count for n in left.extra}), (units, extra))
            self.assertEqual(Counter(left.wanted) + Counter(done), Counter(o.wanted))
            self.assertTrue(produce(left, PRESETS[0], E)[0].ok)
        self.assertEqual(o.less({'a': 1}).less({'a': 1}).wanted, {'a': 8, 'b': 5})
        self.assertIsNone(o.less(o.wanted))
        for bad in ({'a': 11}, {'c': 1}, {'a': -1}):
            with self.assertRaises(ValueError): o.less(bad)

    def test_refused(self):
        a = box('a', 50, 50)
        for bad in (lambda: order(units=1), lambda: order((a, 1), units=0), lambda: order((a, 1), units=0), lambda: order((a, 1), units=True), lambda: search(order((a, 1), units=0, extra=((a, 1),)), E), lambda: order((a, 0)), lambda: order((a, 1), extra=((box('a', 9, 9), 1),))):
            with self.assertRaises(ValueError): bad()


class Kits(unittest.TestCase):
    def test_whole_kits_and_the_rest(self):
        """22 units, three on a sheet: seven times three and one on its own."""
        o = order((box('a', 100, 30), 1), units=22)
        r = repeated(o, E, 3)
        self.assertEqual(([(p.part, p.runs, sum(p.pieces.values())) for p in r.programs], r.kit, r.rest), ([('kit', 7, 3), ('rest', 1, 1)], 3, 1))
        self.assertTrue(r.ok); self.assertEqual(r.finished(), [3, 6, 9, 12, 15, 18, 21, 22])

    def test_every_kit_makes_exactly_what_is_wanted(self):
        o = order((box('a', 100, 30), 1), (box('b', 40, 20), 3), units=10)
        for k in range(1, 7):
            r = repeated(o, E, k)
            self.assertEqual((r.ok, r.made, r.complete), (True, o.wanted, 10), k)
        for bad in (0, 11, True, 1.5):
            with self.assertRaises(ValueError): repeated(o, E, bad)

    def test_pieces_beyond_whole_units(self):
        a, b, c = box('a', 100, 30), box('b', 40, 20), box('c', 10, 10)
        o = order((a, 1), (b, 1), units=4, extra=((b, 3), (c, 2)))
        r = repeated(o, E, 2)
        self.assertEqual((r.ok, r.made, r.complete), (True, {'a': 4, 'b': 7, 'c': 2}, 4))
        self.assertEqual([p.part for p in r.programs], ['kit', 'rest'])
        self.assertTrue(mixed(o, E).ok)

    def test_search(self):
        r, tried = search(order((box('a', 100, 30), 1), units=12), E)
        self.assertEqual((r.kit, r.sheets, len(r.programs)), (3, 4, 1))
        r, tried = search(order((box('a', 100, 60), 1), units=5), E)      # two never fit: one unit, one sheet
        self.assertEqual((r.kit, r.sheets), (1, 5))
        r, tried = search(order((box('a', 100, 60), 1), (box('b', 100, 45), 1), units=4), E)             # more than one sheet for a unit
        self.assertEqual((r.sheets, r.complete), (6, 4)); self.assertEqual(r.kit, 2)
        self.assertLessEqual(len(search(order((box('a', 7, 7), 1), units=50), E, Search(tries=2))[1]), 2)

    def test_engines(self):
        o = order((box('a', 50, 50), 1), units=4)
        self.assertEqual(mixed(o, [Dear()]).sheets, 4); self.assertEqual(mixed(o, [Dear(), Broken(), Rectangles()]).sheets, 1)
        with self.assertRaisesRegex(EngineError, 'broken: is not there'): mixed(o, [Broken()])
        with self.assertRaises(ValueError): mixed(o, [])

    def test_smaller_margin(self):
        o = order((box('a', 98, 50), 1), units=2, profile=Profile('p', Margins.all(3.0)))
        with self.assertRaises(EngineError): mixed(o, E)
        r, _ = search(o, E, Search(least_margin=0.5))
        self.assertTrue(r.ok); self.assertEqual(r.programs[0].report.profile.margins.left, 1.0)


class Pull(unittest.TestCase):
    def test_nearest_day_and_own_model_first(self):
        r = repeated(order((box('a', 100, 60), 1), units=2), E, 1)      # 40 mm are free, twice
        s = box('s', 50, 40)
        later = [Later(2, 'A', s, 9), Later(1, 'B', box('t', 50, 40), 9), Later(1, 'B', box('f', 50, 40), 2, filler=True), Later(1, 'A', s, 2)]
        got, left = fill(r, later, E, 'A')
        self.assertTrue(got.ok); self.assertEqual((got.sheets, len(got.programs)), (2, 1))
        self.assertEqual(got.pulled, {'s of A, day 1': 2, 'f of B, day 1': 2})
        self.assertEqual({x.name: x.count for x in left}, {'s of A, day 2': 9, 't of B, day 1': 9})
        self.assertEqual((got.made, got.complete), (r.made, 2))
        before, after = (x.programs[0].report.layout.pieces for x in (r, got))
        self.assertEqual([(p.shape.name, p.at) for p in before], [(p.shape.name, p.at) for p in after[:len(before)]])          # today's pieces stay

    def test_never_more_than_the_later_day_needs(self):
        r = repeated(order((box('a', 100, 60), 1), units=3), E, 1)
        for n, pulled in ((2, {}), (3, {'s of A, day 1': 3}), (5, {'s of A, day 1': 3}), (100, {'s of A, day 1': 6})):
            got, left = fill(r, [Later(1, 'A', box('s', 50, 40), n)], E, 'A')
            self.assertEqual((got.pulled, sum(x.count for x in left)), (pulled, n - sum(pulled.values())))

    def test_what_may_be_pulled(self):
        r = repeated(order((box('a', 100, 60), 1)), E, 1)
        one = lambda x, **k: fill(r, [x], E, 'A', **k)[0].pulled
        s = box('s', 50, 40)
        self.assertEqual(one(Later(1, 'B', s, 1)), {}); self.assertTrue(one(Later(1, 'B', s, 1), scope='any')); self.assertTrue(one(Later(1, 'B', s, 1, filler=True)))
        self.assertEqual(one(Later(3, 'A', s, 1), days=2), {}); self.assertTrue(one(Later(3, 'A', s, 1), days=3))
        r = repeated(Order(Sheet(100, 100, stock='5mm'), [Need(box('a', 100, 60), 1)], 1, FLAT), E, 1)
        self.assertEqual(one(Later(1, 'A', replace(s, stock='8mm'), 1)), {})
        self.assertEqual(one(Later(1, 'A', s, 1)), {}); self.assertTrue(one(Later(1, 'A', replace(s, stock='5mm'), 1)))               # an unknown stock stays away
        for bad in ([Later(0, 'A', s, 1)], [Later(1, 'A', s, 0)], [Later(1, 'A', s, 1)] * 2):
            with self.assertRaises(ValueError): fill(r, bad, E, 'A')
        with self.assertRaises(ValueError): fill(r, [], E, 'A', scope='all')

    def test_a_part_without_room_does_not_keep_the_others_away(self):
        r = repeated(order((box('a', 100, 60), 1)), E, 1)
        self.assertEqual(fill(r, [Later(1, 'A', box('l', 39, 90), 1), Later(1, 'A', box('z', 41, 41), 1), Later(1, 'A', box('s', 9, 40), 1)], E, 'A')[0].pulled, {'l of A, day 1': 1, 's of A, day 1': 1})

    def test_twice(self):
        r = repeated(order((box('a', 100, 60), 1), units=2), E, 1)
        x = Later(1, 'A', box('s', 50, 20), 2)
        once, _ = fill(r, [x], E, 'A'); again, _ = fill(once, [x], E, 'A')
        self.assertEqual((once.pulled, again.pulled, again.ok), ({x.name: 2}, {x.name: 4}, True))

    @unittest.skipUnless(os.environ.get('NESTBOLT'), 'NESTBOLT is not set')
    def test_into_a_hole(self):
        r = repeated(order((box('a', 100, 100, (20, 20, 80, 80)), 1), units=2), E, 1)
        got, _ = fill(r, [Later(1, 'A', box('s', 50, 50), 5)], [Nestbolt()], 'A', Search(budget=2.0))
        self.assertEqual((got.pulled, got.ok), ({'s of A, day 1': 2}, True)); self.assertEqual(got.numbers()['pulled'], 2)


class Rules(unittest.TestCase):
    def fake(self, o, sheets, kinds, kit=None):
        p = repeated(o, E, 1).programs[0]
        return Result(o, tuple(replace(p, runs=sheets - kinds + 1 if k == 0 else 1) for k in range(kinds)), kit)

    def test_choose(self):
        o = order((box('a', 100, 100), 1), units=40)
        for rule, kit, free, takes in (('repeat_first', (10, 3), (9, 3), 'free'), ('repeat_first', (10, 3), (9, 4), 'kit'), ('repeat_first', (10, 3), (10, 1), 'kit'), ('repeat_first', (14, 2), (10, 3), 'kit'), ('repeat', (20, 5), (1, 1), 'kit'), ('mixed', (1, 1), (9, 9), 'free'),
                                       ('within', (11, 2), (10, 9), 'kit'), ('within', (12, 2), (10, 9), 'free'), ('within', (103, 2), (100, 9), 'kit'), ('within', (104, 2), (100, 9), 'free')):
            k, f = self.fake(o, *kit, kit=2), self.fake(o, *free)
            got = choose(k, f, Strategy('x', rule))
            self.assertEqual(got.kit, 2 if takes == 'kit' else None, (rule, kit, free)); self.assertIn(rule, got.notes[-1])

    def test_strategy(self):
        for bad in ({'rule': 'best'}, {'extra_sheets': -1}, {'scope': 'other'}):
            with self.assertRaises(ValueError): Strategy('x', **bad)
        o = order((box('a', 100, 30), 1), units=5)
        self.assertEqual(produce(o, Strategy('x', 'repeat', kit=2), E)[0].kit, 2); self.assertEqual(produce(o, Strategy('x', 'repeat', kit=9), E)[0].kit, 5)

    def test_compare(self):
        o = order((box('a', 100, 30), 1), units=4)
        later = [Later(1, 'A', box('s', 100, 10), 50)]
        rows = {r['strategy']: r for r in compare(o, PRESETS, E, later, 'A')}
        self.assertEqual({n: (r['ok'], r['complete'], r['sheets']) for n, r in rows.items()}, {p.name: (True, 4, 2) for p in PRESETS})
        self.assertEqual((rows['operator']['pulled'], rows['operator']['later_left']), (0, 50))
        self.assertGreater(rows['repeat_fill']['pulled'], 0); self.assertEqual(rows['repeat_fill']['pulled'] + rows['repeat_fill']['later_left'], 50)
        self.assertEqual([r['ok'] for r in compare(o, PRESETS, [Broken()])], [False] * 4)


if __name__ == '__main__':
    unittest.main()
