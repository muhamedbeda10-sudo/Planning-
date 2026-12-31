"""P9, S7 and S8: no two cuts a hair apart, a sheet in straight rows, and which sheets are made of them. Shapes written here; no engine is needed."""
import os
import random
import sys
import unittest
from collections import Counter

import shapely
from shapely import affinity

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from nestlab.place import Need, Rectangles                                                     # noqa: E402
from nestlab.place.strips import close, curved, strips                                                 # noqa: E402
from nestlab.produce import Block, Offer, pick                                                 # noqa: E402
from nestlab.produce import arrange                                                            # noqa: E402
from nestlab.produce.arrange import arranged                                                   # noqa: E402
from nestlab.produce.rows import Rows                                                          # noqa: E402
from nestlab.rules import Margins, Profile, Shape, Sheet                                       # noqa: E402

box, SHEET = shapely.box, (2440.0, 1220.0)
WINDOW = box(0, 0, 900, 600).difference(box(100, 100, 500, 400))
CORNER = shapely.Polygon([(0, 0), (200, 0), (0, 120)])
RING = shapely.Point(0, 0).buffer(50)


def moved(P, moves):
    out = []
    for p, m in zip(P, moves):
        if m and m[2]: x1, y1, x2, y2 = p.bounds; p = affinity.rotate(p, 180, origin=((x1 + x2) / 2, (y1 + y2) / 2))
        out.append(affinity.translate(p, *m[:2]) if m else p)
    return out


class Strips(unittest.TestCase):
    def test_two_edges_a_hair_apart_come_onto_one_line(self):
        P = [box(3, 3, 203, 103), box(203.3, 3, 403.3, 103)]
        self.assertEqual([round(v, 3) for v in strips(P)[0][:3]], [100, 0.3, 0.3])
        Q = moved(P, close(P, SHEET, 3)); self.assertEqual(strips(Q), []); self.assertAlmostEqual(Q[0].distance(Q[1]), 0, 6)

    def test_slightly_slanted_edges_are_moved_apart_or_turned(self):
        P = [box(3, 3, 203, 203), shapely.Polygon([(203, 3), (400, 3), (400, 203), (204.5, 203)])]
        self.assertTrue(strips(P)); Q = moved(P, close(P, SHEET, 3)); self.assertEqual(strips(Q), []); self.assertAlmostEqual(shapely.intersection(*Q).area, 0, 4)

    def test_what_touches_and_what_has_room_is_left(self):
        self.assertIsNone(close([box(3, 3, 203, 103), box(203, 3, 403, 103), box(403, 110, 500, 210)], SHEET, 3))

    def test_a_piece_that_is_held_stays_and_nothing_leaves_the_sheet(self):
        P = [box(3, 3, 203, 103), box(203.3, 3, 403.3, 103)]
        self.assertIsNone(close(P, SHEET, 3, fixed=(0, 1)))
        self.assertIsNone(close(P, SHEET, 3, fixed=(1,))[1])
        for q in moved(P, close(P, SHEET, 3)): self.assertTrue(box(2.99, 2.99, 2437.01, 1217.01).covers(q))


    def test_what_would_be_left_a_hair_behind_comes_along(self):
        # a wall on the right, one 0.5 mm from it, and two that touch that one on two different lines behind: a gap closed for one opens for the next
        P = [box(803.5, 3, 2437, 1217), box(403, 3, 803, 1217), box(203, 3, 403, 610), box(3, 3, 203, 610), box(103, 610, 403, 1217)]
        Q = moved(P, close(P, SHEET, 3, fixed=(0,))); self.assertEqual(strips(Q), []); self.assertAlmostEqual(shapely.union_all(Q).area, sum(p.area for p in P), 1)

    def test_a_side_drawn_in_short_steps_is_one_side(self):
        steps = shapely.Polygon([(100, y) for y in range(0, 61, 10)] + [(0, 60), (0, 0)]); self.assertEqual(len(strips([steps, box(100.5, 0, 200, 60)])), 1)

    def test_gussets_in_pairs_slide_along_their_row(self):
        # pairs face to face, back to back with the next, under a plate that lies on them: only a slide along the row closes the slanted gaps
        row = [q for k in range(6) for x in [3 + 52.5 * k] for q in (shapely.Polygon([(x, 3), (x + 50, 3), (x, 53)]), shapely.Polygon([(x + 52.5, 53), (x + 2.5, 53), (x + 52.5, 3)]))]
        P = [*row, box(3, 53, 1500, 1217)]; self.assertEqual(len(strips(P)), 6)
        Q = moved(P, close(P, SHEET, 3)); self.assertEqual(strips(Q), []); self.assertAlmostEqual(shapely.union_all(Q).area, sum(p.area for p in P), 1)

    def test_a_wedge_at_the_side_of_the_sheet_leaves_straight_down(self):
        wedge = shapely.Polygon([(3, 300), (203, 300), (203, 310), (3, 320)][::-1]); P = [wedge, box(3, 233, 70, 300 - 0.0)]        # along the slant the box would leave the margin
        P[0] = shapely.Polygon([(3, 303.4), (203, 293), (203, 320), (3, 320)]); P[1] = box(3, 200, 70, 299.9)
        self.assertTrue(strips(P)); Q = moved(P, close(P, SHEET, 3)); self.assertEqual(strips(Q), [])

    def test_a_round_part_keeps_its_distance(self):
        P = [box(3, 3, 203, 203), shapely.Polygon([(203, 3), (400, 3), (400, 203), (204.5, 203)]), shapely.Point(455, 103).buffer(50)]
        Q = moved(P, close(P, SHEET, 3)); self.assertEqual(strips(Q), []); self.assertGreaterEqual(Q[1].distance(Q[2]), 1.99)


class InRows(unittest.TestCase):
    def job(self, **parts): return Rows({k: (p, n) for k, (p, n) in parts.items()}, *SHEET, 3, 3)

    def sound(self, r, sheet, parts):
        P = [affinity.translate(affinity.rotate(parts[k][0], a, origin=(0, 0)), x, y) for k, x, y, a in r.placed(sheet)]
        self.assertTrue(all(box(2.99, 2.99, 2437.01, 1217.01).covers(p) for p in P))
        self.assertLess(sum(p.area for p in P) - shapely.union_all(P).area, 0.05)

    def test_small_parts_go_into_the_window_of_their_own_unit(self):
        parts = dict(plate=(WINDOW, 2), small=(box(0, 0, 80, 60), 8)); r = self.job(**parts)
        self.assertEqual(len(r.sets['plate']), 5)
        sheet = r.rows(r.n, random.Random(1), whole=True)
        self.assertEqual(Counter(k for k, *_ in r.opened(sheet)), {'plate': 2, 'small': 8}); self.sound(r, sheet, parts)

    def test_slanted_parts_face_each_other(self):
        r = self.job(gusset=(CORNER, 10)); self.assertGreater(CORNER.area * len(r.tiles['gusset'][0][0]) / (r.tiles['gusset'][0][1] * r.tiles['gusset'][0][2]), 0.7)
        self.sound(r, r.rows({'gusset': 10}, random.Random(2)), dict(gusset=(CORNER, 10)))

    def test_small_parts_in_an_open_corner_are_not_laid_over(self):
        for host in (shapely.Polygon([(0, 0), (800, 0), (800, 300), (600, 500), (0, 500)]), box(0, 0, 800, 500).difference(box(300, 200, 500, 500))):
            parts = dict(host=(host, 10), small=(box(0, 0, 80, 60), 20)); r = self.job(**parts)
            for seed in range(25): self.sound(r, r.rows(r.n, random.Random(seed)), parts)

    def test_round_parts_stand_apart(self):
        parts = dict(ring=(RING, 6)); r = self.job(**parts); s = [affinity.translate(affinity.rotate(RING, a, origin=(0, 0)), x, y) for _, x, y, a in r.placed(r.rows({'ring': 6}, random.Random(1)))]
        self.assertGreater(min(a.distance(b) for i, a in enumerate(s) for b in s[i + 1:]), 4.9)      # far enough for two cuts

    def test_a_part_that_pairs_does_not_stand_alone(self):
        stiffener = shapely.Polygon([(0, 112), (78, 112), (90, 100), (90, 12), (78, 0), (28, 0)]); hook = box(0, 0, 90, 45).union(box(0, 45, 40, 155))
        for part, n in ((stiffener, 6), (hook, 40)):
            r = self.job(a=(part, n)); rng = random.Random(1); sheets = [s for s in (r.rows({'a': n}, rng, None, True) for _ in range(60)) if s]
            alone = [('a', 3.0 + 100 * i, 3.0, 0.0) for i in range(n)]; self.assertEqual(r.single(alone), n); r.neat = True
            best = min(sheets, key=r.untidy); self.assertEqual(r.single(best), 0); self.sound(r, best, {'a': (part, n)})

    def test_a_window_is_filled_in_straight_pairs(self):
        host = box(0, 0, 700, 500).difference(box(100, 100, 260, 430)); gusset = shapely.Polygon([(0, 0), (90, 0), (90, 12), (30, 72), (0, 72)])
        r = self.job(plate=(host, 1), g=(gusset, 11))
        kids = r._fill('plate', Counter(g=11), 2)[1:]; pairs = max(len(t[0]) for t in r.tiles['g']); self.assertEqual(pairs, 2)
        self.assertGreaterEqual(len(kids), 6); self.assertLessEqual(r.single(kids), len(kids) % 2)
        for c in kids: self.assertTrue(affinity.translate(box(103, 103, 257, 427), 0, 0).buffer(0.001).covers(r.shape(c)))
        for i, c in enumerate(kids):
            for d in kids[:i]: self.assertLess(r.shape(c).intersection(r.shape(d)).area, 0.01)

    def test_two_with_open_corners_face_each_other_round_one_window(self):
        beam = box(0, 0, 800, 230).difference(box(320, 140, 480, 230)); r = self.job(beam=(beam, 2), g=(box(0, 0, 150, 160), 1), plate=(box(0, 0, 300, 300), 1))
        two, windows = r.facing('beam'); self.assertEqual((r.windows('beam'), len(windows)), ([], 1)); self.assertIsNone(r.facing('plate'))
        kids = r._fill('beam', Counter(g=1), 0, True); self.assertEqual([c[0] for c in kids], ['beam', 'beam', 'g'])         # too high for the corner of one
        self.assertEqual(len(r._fill('beam', Counter(g=1), 0)), 1); self.sound(r, [(k, x + 3, y + 3, a) for k, x, y, a in kids], dict(beam=(beam, 2), g=(box(0, 0, 150, 160), 1)))

    def test_a_straight_part_with_rounded_corners_is_no_round_part(self):
        soft = lambda p, r: p.buffer(-r).buffer(r); beam = box(0, 0, 870, 230)
        for x in (100, 330, 560): beam = beam.difference(box(x, 140, x + 130, 230))
        beam = soft(beam, 7.5).buffer(7.5).buffer(-7.5); plate = soft(box(0, 0, 1170, 620), 20)
        r = self.job(beam=(beam, 2), plate=(plate, 1), ring=(RING, 1), lug=(soft(box(0, 0, 155, 90), 40), 1)); self.assertEqual(set(r.apart), {'ring', 'lug'})
        self.assertGreater(curved(RING), 0.95); self.assertLess(curved(beam), 0.1)

    def test_the_same_seed_gives_the_same_sheet(self):
        r = self.job(a=(box(0, 0, 300, 200), 9), b=(CORNER, 9)); self.assertEqual(r.rows(r.n, random.Random(5)), r.rows(r.n, random.Random(5)))


class Arranged(unittest.TestCase):
    def setUp(self): self.kept = arrange.TRIES, arrange.PRESSED, arrange.NEAT, arrange.OFFERS; arrange.TRIES, arrange.PRESSED, arrange.NEAT, arrange.OFFERS = 40, 40, (40, 2), (4, 6)
    def tearDown(self): arrange.TRIES, arrange.PRESSED, arrange.NEAT, arrange.OFFERS = self.kept

    def block(self, **parts): return Block([Need(Shape.of_polygon(k, p), n) for k, (p, n) in parts.items()], Sheet(*SHEET), Profile('t', margins=Margins.all(3)), [Rectangles()])

    def test_one_unit_a_sheet_is_one_program(self):
        b = self.block(wall=(box(0, 0, 2000, 900), 5), rib=(box(0, 0, 400, 100), 20)); made = arranged(b, 3, 1)
        self.assertEqual([p.runs for p in made], [5])

    def test_every_piece_is_made_once_and_every_sheet_is_sound(self):
        b = self.block(plate=(WINDOW, 7), gusset=(CORNER, 31), small=(box(0, 0, 80, 60), 23), ring=(RING, 5)); made = arranged(b, 4, 1); got = Counter()
        for p in made: got.update({k: n * p.runs for k, n in p.pieces.items()})
        self.assertEqual(got, b.wanted); self.assertTrue(all(p.report.valid for p in made))
        again = arranged(b, 4, 2); self.assertEqual([(p.runs, p.key) for p in made], [(p.runs, p.key) for p in again])       # shared between processes or not

    def test_a_slanted_part_may_lie_along_its_long_side(self):
        lug = affinity.rotate(box(0, 0, 300, 80), 21); made = arranged(self.block(lug=(lug, 12)), 3, 1)
        self.assertTrue(all(p.report.valid for p in made)); self.assertEqual({round(q.at.angle % 90) for p in made for q in p.report.layout.pieces}, {69})

    def test_a_small_part_of_a_set_whose_twin_has_another_hole(self):
        small, other = box(0, 0, 80, 60), box(0, 0, 80, 60).difference(shapely.Point(40, 30).buffer(5))
        b = self.block(a=(WINDOW, 2), c=(box(0, 0, 700, 500).difference(box(100, 100, 400, 300)), 3), s1=(small, 4), s2=(other, 5)); made = arranged(b, 3, 1)
        self.assertEqual(sum((Counter({k: n * p.runs for k, n in p.pieces.items()}) for p in made), Counter()), b.wanted)

    def test_twins_of_which_one_holds_small_parts(self):
        host = lambda r: box(0, 0, 800, 500).difference(box(300, 200, 500, 500)).difference(shapely.Point(100, 100).buffer(r)); parts = dict(a=(host(10), 2), b=(host(14), 5), s=(box(0, 0, 60, 40), 5), z=(box(0, 0, 90, 50), 36))
        r = Rows(parts, *SHEET, 3, 3)
        for seed in range(30): InRows.sound(self, r, r.rows(r.n, random.Random(seed)), parts)

    def test_a_part_that_no_sheet_holds_gives_no_way(self): self.assertIsNone(arranged(self.block(long=(box(0, 0, 3000, 100), 1)), 3, 1))


class Pick(unittest.TestCase):
    def test_after_sheets_and_programs_the_clean_piece_then_the_rows(self):
        o = lambda name, clean, cut: Offer(name, 3, 2, 0, (clean, cut)); took = lambda *k: pick(k, lambda x: x.what[1], clean=lambda x: x.what[0])[0].name
        self.assertEqual(took(o('free', 0.1, 5), o('rows', 0.6, 9)), 'rows'); self.assertEqual(took(o('free', 0.9, 9), o('rows', 0.6, 5)), 'free')
        self.assertEqual(took(o('free', 0.62, 5), o('rows', 0.6, 9)), 'rows'); self.assertEqual(took(o('free', 0.62, 5), o('kit', 0.6, 9)), 'free')
        self.assertEqual(pick([Offer('rows', 4, 1), Offer('free', 3, 3)])[0].name, 'free')


if __name__ == '__main__': unittest.main()
