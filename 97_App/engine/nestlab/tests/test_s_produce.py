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

from nestlab.place import EngineError, InHoles, Need, Nestbolt, Rectangles, run                       # noqa: E402
from nestlab.place import OutOfTime                                                            # noqa: E402
from nestlab.produce import (PRESETS, Later, Offer, Order, Program, Result, Search, Strategy, choose, compare, complete_units, fill, lay, limiting, mixed, pick, produce, programs, repeated,  # noqa: E402
                             search, ways)
from nestlab.rules import Layout, LineRule, Margins, Piece, Placement, Profile, Shape, Sheet, validate               # noqa: E402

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


class Strewn:
    """An engine that leaves every piece somewhere on the sheet."""
    name, version = 'strewn', '1'

    def place(self, job, seed, budget):
        from nestlab.place.job import Proposal
        at = [Placement(55, 60), Placement(15, 20)]
        return Proposal((tuple((n, at.pop()) for n, c in job.wanted.items() for _ in range(c)),), True)


class Programs(unittest.TestCase):
    def test_what_an_engine_strews_is_pushed_together(self):
        o = order((box('a', 30, 30), 2))
        r = lay(o.job(1), [Strewn()]).reports
        self.assertEqual(sorted((round(p.at.x, 3), round(p.at.y, 3)) for p in r[0].layout.pieces), [(0, 0), (30, 0)])
        self.assertTrue(r[0].valid); self.assertEqual(len(r[0].shared), 4)          # three on the edge of the sheet, one between them

    def test_equal_sheets_are_one_program(self):
        a = box('a', 50, 50)
        r = Result(o := order((a, 1), units=9), tuple(programs(run(o.job(9), Rectangles()))))
        self.assertEqual((r.sheets, [p.runs for p in r.programs], r.made, r.missing, r.ok, r.complete), (3, [2, 1], {'a': 9}, {}, True, 9))

    def test_the_same_sheet_in_kit_and_rest_is_one_program(self):
        r = repeated(order((box('big', 100, 100), 1), (box('s', 100, 30), 1), units=7), E, 3)
        self.assertEqual((r.sheets, r.numbers()['programs'], len(r.programs), r.unique), (10, 3, 4, 3))
        # and it stays one when later pieces are laid on it: 7 runs take 7 pieces or none
        r = repeated(order((box('big', 100, 60), 1), (box('s', 100, 50), 1), units=7), E, 3)
        for n, pulled in ((100, 10), (7, 7), (6, 3)):
            got, left = fill(r, [Later(1, 'A', box('t', 100, 40), n)], E, 'A')
            self.assertEqual((got.unique, sum(got.pulled.values()), got.ok, sum(x.count for x in left)), (r.unique, pulled, True, n - pulled), n)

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
            r = produce(left, PRESETS[0], E)[0]
            self.assertEqual((r.ok, r.complete, complete_units([r, repeated(o, E, 1)]), r.finished()[-1]), (True, 5, 5, 5))
        self.assertEqual(o.less({'a': 1}).less({'a': 1}).wanted, {'a': 8, 'b': 5})
        self.assertIsNone(o.less(o.wanted))
        self.assertEqual(o.less({'b': 5}).less({'a': 1, 'b': 0}).wanted, {'a': 9})
        for bad in ({'a': 11}, {'c': 1}, {'a': -1}):
            with self.assertRaises(ValueError): o.less(bad)

    def test_refused(self):
        a = box('a', 50, 50)
        for bad in (lambda: order(units=1), lambda: order((a, 1), units=0), lambda: order((a, 1), units=0), lambda: order((a, 1), units=True), lambda: search(order((a, 1), units=0, extra=((a, 1),)), E), lambda: order((a, 0)), lambda: order((a, 1), (a, 2)), lambda: order((a, 1), (box('a', 9, 9), 1)), lambda: order((a, 1), extra=((a, 1), (a, 1))), lambda: replace(order((a, 1), units=3), goal=2), lambda: order((a, 1), extra=((box('a', 9, 9), 1),))):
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
        self.assertLessEqual(len(search(order((box('a', 7, 7), 1), units=50), E, Search(tries=2))[1]), 3)
        o = order((box('a', 51, 51), 1), (box('b', 20, 20), 1), units=210)          # any kit: one sheet for one unit
        self.assertEqual((search(o, E)[0].kit, search(o, E)[0].sheets), (1, 210))
        with self.assertRaisesRegex(EngineError, 'no room'): search(order((box('a', 5, 5), 1), profile=Profile('m', Margins.all(50.0))), E)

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
    def test_order_of_the_later_pieces(self):
        """One place: with fillers the own model comes before the day, with any model the day before the model."""
        r = repeated(order((box('a', 100, 60), 1), (box('b', 50, 40), 1)), E, 1)
        s = box('s', 50, 40)
        later = [Later(1, 'B', s, 1, filler=True), Later(2, 'A', s, 1), Later(3, 'A', s, 1)]
        self.assertEqual(fill(r, later, E, 'A')[0].pulled, {'s of A, day 2': 1}); self.assertEqual(fill(r, later, E, 'A', scope='any')[0].pulled, {'s of B, day 1': 1})

    def test_programs_cut_often_choose_first(self):
        o = order((box('a', 100, 60), 1), units=3, extra=((box('c', 100, 55), 1),))
        got, left = fill(repeated(o, E, 1), [Later(1, 'A', box('s', 50, 40), 3), Later(2, 'A', box('t', 50, 40), 9)], E, 'A')
        self.assertEqual(got.pulled['s of A, day 1'], 3); self.assertEqual([x.day for x in left], [2] if left else [])

    def test_lines_with_the_pieces_that_lie_there(self):
        """A line too short, or with too many parts, against a piece of the day: laid again without touching."""
        for rule, needs, n in ((LineRule(min_length=30), box('s', 20, 20), 1), (LineRule(max_parts=2), box('s', 20, 30), 4)):
            r = repeated(order((box('a', 100, 60), 1), sheet=(106, 106), profile=Profile('x', Margins.all(3.0), lines=rule)), E, 1)
            got, _ = fill(r, [Later(1, 'A', needs, n)], E, 'A')
            self.assertEqual((got.ok, bool(got.pulled)), (True, True), rule)

    def test_the_free_place_is_filled_to_the_edge(self):
        """Rounding of the areas does not keep a piece away that fits exactly."""
        for k in range(1, 40):
            w, h, a = 100 + k * 7.3, 90 + k * 3.1, round(41.7 + k * 1.1, 1)
            r = repeated(order((box('a', w, a), 1), sheet=(w, h)), E, 1)
            self.assertTrue(fill(r, [Later(1, 'A', box('s', w, h - a), 1)], E, 'A')[0].pulled, k)

    def test_nearest_day_and_own_model_first(self):
        r = repeated(order((box('a', 100, 60), 1), units=2), E, 1)      # 40 mm are free, twice
        s = box('s', 50, 40)
        later = [Later(2, 'B', s, 9), Later(1, 'B', box('t', 50, 40), 9), Later(1, 'B', box('f', 50, 40), 2, filler=True), Later(1, 'A', s, 2)]
        got, left = fill(r, later, E, 'A')
        self.assertTrue(got.ok); self.assertEqual((got.sheets, len(got.programs)), (2, 1))
        self.assertEqual(got.pulled, {'s of A, day 1': 2, 'f of B, day 1': 2})
        self.assertEqual({x.name: x.count for x in left}, {'s of B, day 2': 9, 't of B, day 1': 9})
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

    @unittest.skipUnless(os.environ.get('NESTBOLT'), 'NESTBOLT is not set')
    def test_a_piece_in_a_hole_holds_nothing_more(self):
        big, ring = box('a', 100, 100, (10, 10, 90, 90)), box('r', 70, 70, (10, 10, 60, 60))
        r = repeated(order((big, 1), (ring, 1)), [Nestbolt()], 1, Search(budget=1.0))
        p = r.programs[0]
        whole = validate(Layout(p.report.layout.sheet, (Piece('a', big, Placement(0, 0)), Piece('r', ring, Placement(15, 15)))), FLAT)
        self.assertTrue(whole.valid)
        r = replace(r, programs=(replace(p, runs=1, run=replace(p.run, reports=(whole,))),))
        got, _ = fill(r, [Later(1, 'A', box('s', 40, 40), 1)], [Nestbolt()], 'A', Search(budget=1.0))
        self.assertEqual((got.pulled, got.ok, got.notes), ({}, True, ()))
        # a later ring in a hole of today's frame: nothing goes into the ring, but the ring is taken
        frame, ring = box('f', 200, 200, (5, 5, 195, 195)), box('r', 170, 170, (25, 25, 145, 145))
        r = repeated(order((frame, 1), sheet=(200, 200)), [Nestbolt()], 1, Search(budget=1.0))
        for engine in (Nestbolt(), InHoles(Nestbolt())):
            got, _ = fill(r, [Later(1, 'A', ring, 1), Later(1, 'A', box('s', 60, 60), 4)], [engine], 'A', Search(budget=1.0))
            self.assertEqual((got.pulled, got.ok), ({'r of A, day 1': 1}, True))
        # a frame too large for the hole keeps its own hole open for the small ones
        r = repeated(order((frame, 1), sheet=(400, 200)), [Nestbolt()], 1, Search(budget=1.0))
        got, _ = fill(r, [Later(1, 'A', box('g', 196, 196, (20, 20, 176, 176)), 1), Later(1, 'A', ring, 1), Later(1, 'A', box('s', 60, 60), 4)], [InHoles(Nestbolt())], 'A', Search(budget=1.0))
        self.assertEqual((got.pulled, got.ok), ({'g of A, day 1': 1, 'r of A, day 1': 1, 's of A, day 1': 4}, True))


class Ways(unittest.TestCase):
    """S6: every way makes exactly the pieces of the block, and the choice is by the figures."""
    def ways(self, *each, sheet=(100, 100), engines=E, **k):
        needs = [Need(s, n) for s, n in each]
        got = ways(needs, Sheet(*sheet), FLAT, engines, Search(budget=1.0), **k)
        for w in got:
            made = Counter()
            for p in w.programs:
                self.assertTrue(p.report.valid, w.name)
                for name, n in p.pieces.items(): made[name] += n * p.runs
            self.assertEqual(made, {s.name: n for s, n in each}, w.name)
        return {w.name: w for w in got}

    def test_a_sheet_is_repeated(self):
        class Loose(Rectangles):                                       # lays one sheet well and a whole block badly
            def place(self, job, seed, budget): return (super() if job.sheets == 1 else Dear()).place(job, seed, budget)
        w = self.ways((box('a', 100, 60), 12), (box('b', 100, 40), 13), engines=[Loose()])
        self.assertEqual((w['free'].sheets, w['free'].unique), (25, 2))
        self.assertEqual({(v.sheets, tuple(p.runs for p in v.programs)) for n, v in w.items() if n.startswith('repeated')}, {(13, (12, 1))})

    def test_mixed_block(self):
        """two models on one sheet, where neither fills one: each on its own needs 8 sheets, together 4"""
        w = self.ways((box('of A', 100, 55), 4), (box('of B', 100, 45), 4))
        self.assertEqual((w['free'].sheets, w['free'].unique), (4, 1))
        self.assertEqual(w['free'].programs[0].pieces, {'of A': 1, 'of B': 1})

    def test_kit_within_the_rule(self):
        """a kit is 1 to 3 whole units, and only of a block of whole units of one model"""
        each = (box('a', 100, 30), 12),
        w = self.ways(*each, (box('b', 60, 10), 12), unit={'a': 1, 'b': 1}, units=12)
        kits = {v.kit for n, v in w.items() if v.kit}
        self.assertTrue(kits and kits <= {1, 2, 3}, kits)
        self.assertFalse(any(v.kit for v in self.ways(*each).values()))

    def test_the_work_is_counted(self):
        class Counted(Rectangles):
            asked = 0
            def place(self, job, seed, budget): Counted.asked += 1; return super().place(job, seed, budget)
        each = [(box(f'p{i}', 20 + 7 * i, 90 - 11 * i), 9 + i) for i in range(6)]
        a = self.ways(*each, engines=[Counted()]); n = Counted.asked; Counted.asked = 0
        b = self.ways(*each, engines=[Counted()])
        figures = lambda x: {k: [(p.key, p.runs) for p in w.programs] for k, w in x.items()}
        self.assertEqual((figures(a), n), (figures(b), Counted.asked))

    def test_out_of_time_gives_no_way(self):
        class Slow(Broken):
            def place(self, job, seed, budget): raise OutOfTime('the clock')
        with self.assertRaises(OutOfTime): self.ways((box('a', 50, 50), 9), engines=[Slow(), *E])

    def test_what_cannot_be_laid(self): self.assertEqual(self.ways((box('a', 300, 50), 9)), {})


class Choice(unittest.TestCase):
    took = lambda self, *offers, **k: pick([Offer(*o) for o in offers], **k)[0].name

    def test_way_taken(self):
        self.assertEqual(self.took(('free', 26, 21), ('few', 26, 4), ('more', 28, 1)), 'few')
        self.assertEqual(self.took(('kit', 41, 1), ('free', 26, 9)), 'free')

    def test_tie_on_sheets(self):
        self.assertEqual(self.took(('a', 9, 5), ('b', 9, 3)), 'b')
        self.assertEqual(self.took(('long', 9, 3), ('short', 9, 3), length=lambda o: {'long': 2.0, 'short': 1.0}[o.name]), 'short')
        self.assertEqual(self.took(('three', 9, 3, 3), ('two', 9, 3, 2)), 'two')
        self.assertEqual(self.took(('first', 9, 3), ('second', 9, 3)), 'first')

    def test_a_sheet_for_five_programs(self):
        self.assertEqual(self.took(('least', 9, 8), ('one more', 10, 4)), 'least')
        self.assertEqual(self.took(('least', 9, 8), ('one more', 10, 3)), 'one more')
        self.assertEqual(self.took(('least', 9, 8), ('two more', 11, 1)), 'least')

    def test_no_extra_sheet_kept(self):
        self.assertEqual(self.took(('least', 9, 8), ('one more', 10, 1), more=lambda n, least: False), 'least')
        self.assertEqual(self.took(('least', 9, 8), ('one more', 10, 1), worth=0), 'least')


class Rules(unittest.TestCase):
    def fake(self, o, sheets, kinds, kit=None):
        p = repeated(o, E, 1).programs[0]
        moved = lambda k: replace(p.run, reports=(validate(Layout(p.report.layout.sheet, (Piece('a', o.each[0].shape, Placement(k, 0)),)), FLAT),))              # as many different ones as asked
        return Result(o, tuple(Program(moved(k), sheets - kinds + 1 if k == 0 else 1, 'mixed') for k in range(kinds)), kit)

    def test_choose(self):
        o = order((box('a', 100, 100), 1), units=40)
        for rule, kit, free, takes in (('repeat_first', (10, 3), (9, 3), 'free'), ('repeat_first', (10, 3), (9, 4), 'kit'), ('repeat_first', (10, 3), (10, 1), 'kit'), ('repeat_first', (14, 2), (10, 3), 'kit'), ('repeat', (20, 5), (1, 1), 'kit'), ('mixed', (1, 1), (9, 9), 'free'),
                                       ('within', (11, 2), (10, 9), 'kit'), ('within', (12, 2), (10, 9), 'free'), ('within', (11, 5), (10, 3), 'free'), ('within', (10, 3), (10, 3), 'free'), ('within', (9, 3), (10, 3), 'kit'), ('within', (103, 2), (100, 9), 'kit'), ('within', (104, 2), (100, 9), 'free')):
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
