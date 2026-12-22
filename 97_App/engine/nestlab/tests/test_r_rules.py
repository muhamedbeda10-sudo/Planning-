"""R1 to R7: planted violations against answers worked out by hand."""
import json
import math
import os
import random
import sys
import tempfile
import unittest
from dataclasses import replace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

import numpy as np                                                     # noqa: E402
import shapely                                                         # noqa: E402
from nestlab.geometry import Circle, Line, Polyline, connect, recognise                # noqa: E402
from nestlab.rules import (HoleRule, Layout, LineRule, Margins, Piece, Placement, Profile, ProfileError, Shape, Sheet, TOL, Turning, VIOLATIONS,      # noqa: E402
                           orientations, render_layout, validate)
from test_g2_topology import drawing, path                                   # noqa: E402

LOOSE = Profile('loose')                                               # nothing but the fixed limits, and quarter turns


def rect(w, h, name='rect', **more): return Shape.of_polygon(name, shapely.box(0, 0, w, h), **more)
def poly(*points, name='poly', holes=(), **more): return Shape.of_polygon(name, shapely.Polygon(points, holes), **more)
def part(*entities, name='part', **more):
    parts = recognise(connect(drawing(*entities))).parts
    assert len(parts) == 1
    return Shape.of(name, parts[0], **more)
def frame(w, h, x, y, hw, hh, **more): return poly((0, 0), (w, 0), (w, h), (0, h), holes=[[(x, y), (x + hw, y), (x + hw, y + hh), (x, y + hh)]], name='frame', **more)
def laid(*rows, sheet=(1000, 500), **more):
    """rows: shape, x, y, angle, mirrored"""
    return Layout(Sheet(*sheet, **more), [Piece(f'p{n}', r[0], Placement(*r[1:])) for n, r in enumerate(rows)])


class Base(unittest.TestCase):
    def judge(self, layout, profile=LOOSE, **expected):
        """expected: code=number of times. Many of the layouts lie on the edge of the sheet: that is left out unless expected."""
        r = validate(layout, profile)
        counts = {c: n for c, n in r.counts().items() if c != 'sheet_line' or c in expected}
        self.assertEqual(counts, dict(sorted(expected.items())), r.violations)
        self.assertEqual(r.valid, not r.violations)
        return r

    def one(self, layout, profile, code):
        return next(v for v in self.judge(layout, profile, **{code: 1}).violations if v.code == code)


class Overlap(Base):                                                   # R1
    def test_touching_and_a_hair_apart(self):
        self.judge(laid((rect(100, 50), 10, 10), (rect(100, 50), 110, 10)))
        self.judge(laid((rect(100, 50), 10, 10), (rect(100, 50), 110.001, 10)))

    def test_a_long_hairline_is_as_deep_as_it_is_wide(self):
        v = self.one(laid((rect(900, 50), 10, 10), (rect(900, 50), 10, 59.98)), LOOSE, 'overlap')
        self.assertAlmostEqual(v.size, 0.02, delta=1e-3); self.assertEqual(v.pieces, (0, 1))
        self.assertAlmostEqual(v.point[1], 59.99, delta=0.011)
        self.judge(laid((rect(900, 50), 10, 10), (rect(900, 50), 10, 59.996)))          # its area is 3.6 mm2

    def test_a_thin_spike_is_as_deep_as_it_reaches(self):
        spike = poly((0, 0), (50, 0), (50, 10), (25.02, 10), (25, 40), (24.98, 10), (0, 10))
        v = self.one(laid((spike, 100, 100), (rect(200, 100), 50, 110)), LOOSE, 'overlap')
        self.assertAlmostEqual(v.size, 30, delta=0.3); self.assertLess(30 * 0.02, 1)     # 0.6 mm2 of common area

    def test_depth_in_the_middle_of_the_common_area(self):
        v = self.one(laid((rect(300, 300), 0, 0), (rect(100, 100), 100, 100)), LOOSE, 'overlap')
        self.assertAlmostEqual(v.size, 150, delta=1); self.assertAlmostEqual(v.point[0], 150, delta=2)

    def test_same_part_twice_in_one_place(self):
        v = self.one(laid((rect(100, 60), 5, 5), (rect(100, 60), 5, 5)), LOOSE, 'overlap')
        self.assertAlmostEqual(v.size, 30, delta=0.3)

    def test_round_parts(self):
        r = part(Circle((0, 0), 60))
        self.judge(laid((r, 100, 100), (r, 220, 100)))
        v = self.one(laid((r, 100, 100), (r, 219.97, 100)), LOOSE, 'overlap')
        self.assertAlmostEqual(v.size, 0.03, delta=2e-3)

    def test_an_arc_in_the_same_arc(self):
        # a disc in a round pocket of the same radius: no false alarm from the chords
        pocket = part(Polyline(((0, 0, 0), (50, 0, -1), (150, 0, 0), (200, 0, 0), (200, 100, 0), (0, 100, 0)), True))
        r = part(Circle((0, 0), 50))
        self.judge(laid((pocket, 0, 200), (r, 100, 200)))

    def test_turning_and_order_of_the_pieces_change_nothing(self):
        rnd = random.Random(4)
        shapes = [rect(80, 40), part(Circle((0, 0), 30), Circle((0, 0), 12)), poly((0, 0), (90, 0), (0, 60)), frame(150, 150, 20, 20, 110, 110)]
        rows = [(s, rnd.uniform(60, 700), rnd.uniform(60, 350), rnd.choice((0, 90, 180, 270))) for s in shapes * 4]
        layout = laid(*rows)
        profile = replace(LOOSE, gap=5, margins=Margins.all(40), holes=HoleRule(min_size=120))
        plain = lambda r: sorted((v.code, tuple(sorted(r.layout.pieces[n].name for n in v.pieces)), round(v.size, 2)) for v in r.violations)
        first = plain(validate(layout, profile))
        self.assertGreater(len({c for c, *_ in first}), 2)
        for _ in range(4):
            pieces = list(layout.pieces); rnd.shuffle(pieces)
            self.assertEqual(plain(validate(Layout(layout.sheet, pieces), profile)), first)

    def test_a_valid_layout_stays_valid_when_all_of_it_is_moved(self):
        rnd = random.Random(7)
        free = replace(LOOSE, turning=Turning(step=0), gap=2)
        shapes = [part(Circle((0, 0), 20)), rect(60, 30), poly((0, 0), (70, 0), (70, 20), (20, 20), (20, 60), (0, 60))]
        pieces = []
        for k in range(200):
            p = Piece(f'{k}', rnd.choice(shapes), Placement(rnd.uniform(100, 500), rnd.uniform(100, 500), rnd.uniform(0, 360)))
            if not validate(Layout(Sheet(700, 700), [*pieces, p]), free).violations: pieces.append(p)
            if len(pieces) == 25: break
        self.assertGreater(len(pieces), 15)
        for _ in range(3):
            a, dx, dy = rnd.uniform(0, 360), rnd.uniform(900, 1100), rnd.uniform(900, 1100)
            c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
            moved = [Piece(p.name, p.shape, Placement(c * p.at.x - s * p.at.y + dx, s * p.at.x + c * p.at.y + dy, p.at.angle + a)) for p in pieces]
            self.assertEqual(validate(Layout(Sheet(3000, 3000), moved), free).violations, ())

    def test_not_a_layout(self):
        for bad in (lambda: Placement(math.nan, 0), lambda: Placement(0, 0, math.inf), lambda: Sheet(0, 10), lambda: laid((rect(1, 1), 0, 0), sheet=(math.inf, 5)),
                    lambda: poly((0, 0), (10, 10), (10, 0), (0, 10)), lambda: rect(5, 5, closed_holes=frozenset({0})),
                    lambda: Layout(Sheet(10, 10), [Piece('a', rect(1, 1), Placement(0, 0))] * 2)):
            with self.assertRaises(ValueError): bad()
        self.assertTrue(validate(laid(), LOOSE).valid)

    def test_other_stock(self):
        self.judge(laid((rect(10, 10, stock='3 mm'), 0, 0), stock='3 mm'))
        self.judge(laid((rect(10, 10, stock='5 mm'), 0, 0), stock='3 mm'), stock=1)
        self.judge(laid((rect(10, 10), 0, 0), stock='3 mm'))


class OnSheet(Base):                                                   # R2
    M = replace(LOOSE, margins=Margins(left=3, right=5, bottom=7, top=11))

    def test_each_side(self):
        for x, y, side, limit in ((3, 100, (-1, 0), 3), (895, 100, (1, 0), 5), (200, 7, (0, -1), 7), (200, 439, (0, 1), 11)):
            with self.subTest(side=side):
                self.judge(laid((rect(100, 50), x, y)), self.M)
                v = self.one(laid((rect(100, 50), x + 0.01 * side[0], y + 0.01 * side[1])), self.M, 'margin')
                self.assertAlmostEqual(v.size, 0.01, 6); self.assertEqual(v.limit, limit)
                far = limit + 0.01
                v = self.one(laid((rect(100, 50), x + far * side[0], y + far * side[1])), self.M, 'off_sheet')
                self.assertAlmostEqual(v.size, 0.01, 6)

    def test_usable_region(self):
        s = Sheet(1000, 500, zones=(shapely.box(0, 0, 100, 100),))
        self.assertAlmostEqual(s.usable(self.M.margins).area, 992 * 482 - 97 * 93)
        self.assertTrue(Sheet(10, 10).usable(Margins.all(5)).is_empty)

    def test_zone(self):
        zone = (shapely.box(400, 200, 600, 300),)
        self.judge(laid((rect(100, 50), 300, 200), zones=zone))
        v = self.one(laid((rect(100, 50), 302, 200), zones=zone), LOOSE, 'zone')
        self.assertAlmostEqual(v.size, 2, delta=0.02)

    def test_fixed_limits_need_no_profile(self):
        r = validate(laid((rect(100, 50), 0, 0), (rect(100, 50), 100, 0)), replace(LOOSE, gap=10))
        self.assertTrue(r.possible); self.assertFalse(r.valid)
        self.assertFalse(validate(laid((rect(100, 50), -1, 0)), LOOSE).possible)


class Gap(Base):                                                       # R3
    G = replace(LOOSE, gap=5)

    def test_gap(self):
        a = rect(100, 50)
        self.judge(laid((a, 0, 0), (a, 105, 0)), self.G)
        v = self.one(laid((a, 0, 0), (a, 104.99, 0)), self.G, 'gap')
        self.assertAlmostEqual(v.size, 4.99, 6); self.assertEqual(v.limit, 5); self.assertAlmostEqual(v.point[0], 102.495, 3)
        self.judge(laid((a, 0, 0), (a, 103, 54)), self.G)                                # 3-4-5 from corner to corner
        self.judge(laid((a, 0, 0), (a, 103, 53.98)), self.G, gap=1)

    def test_curves(self):
        r = part(Circle((0, 0), 40))
        self.judge(laid((r, 100, 100), (r, 185, 100)), self.G)
        d = 85 / math.sqrt(2)
        self.judge(laid((r, 100, 100), (r, 100 + d, 100 + d)), self.G)
        v = self.one(laid((r, 100, 100), (r, 100 + d - 0.01, 100 + d)), self.G, 'gap')
        self.assertAlmostEqual(v.size, 5 - 0.01 / math.sqrt(2), delta=1.5e-3)

    def test_in_a_pocket(self):
        u = poly((0, 0), (200, 0), (200, 100), (130, 100), (130, 30), (70, 30), (70, 100), (0, 100))
        self.judge(laid((u, 0, 0), (rect(50, 60), 75, 35)), self.G)
        self.judge(laid((u, 0, 0), (rect(50, 60), 74.9, 35)), self.G, gap=1)
        self.assertEqual(validate(laid((u, 0, 0), (rect(50, 60), 75, 35)), self.G).hosts, (None, None))       # a pocket is no hole


class Turned(Base):                                                    # R4
    L = poly((0, 0), (100, 0), (100, 20), (30, 20), (30, 60), (0, 60), name='L')

    def test_angles(self):
        for angle, wrong in ((0, 0), (90, 0), (-90, 0), (450, 0), (45, 1), (90.1, 1), (0.01, 1), (89.9999999, 0)):
            with self.subTest(angle=angle): self.judge(laid((self.L, 300, 300, angle)), **({'turned': 1} if wrong else {}))

    def test_the_part_says_it_itself(self):
        only = replace(self.L, turning=Turning(angles=(0, 180)))
        self.judge(laid((only, 300, 300, 180)))
        self.judge(laid((only, 300, 300, 90)), turned=1)
        self.judge(laid((replace(self.L, turning=Turning(step=0)), 300, 300, 33.3)))

    def test_turned_over(self):
        self.judge(laid((self.L, 300, 300, 0, True)), mirrored=1)
        self.judge(laid((replace(self.L, turning=Turning(step=90, mirror=True)), 300, 300, 0, True)))
        self.judge(laid((replace(self.L, turning=Turning(step=0)), 300, 300, 12, True)), mirrored=1)
        # a part that is its own mirror image looks the same turned over
        for turning in (Turning(step=90), Turning(step=0)):
            self.judge(laid((rect(100, 50, turning=turning), 300, 300, 90, True)))
            self.judge(laid((replace(part(Circle((3, 4), 20)), turning=turning), 300, 300, 10, True)))

    def test_its_own_mirror_image_at_any_angle(self):
        free = lambda s: replace(s, turning=Turning(step=0))
        plug = part(Circle((0, 0), 50), Circle((30, 10), 8))
        two = part(Circle((0, 0), 50), Circle((30, 10), 8), Circle((-20, 5), 4))
        hexagon = poly(*((50 * math.cos(math.pi * (k + 0.3) / 3), 50 * math.sin(math.pi * (k + 0.3) / 3)) for k in range(6)))
        tilted = part(*path((0, 0), (80, 60), (50, 100), (-30, 40)))
        house = poly((0, 0), (60, 0), (60, 40), (30, 70), (0, 40))
        slot = part(Polyline(((0, 0, 0), (80, 0, 1), (80, 30, 0), (0, 30, 1)), True), Circle((0, 15), 5))
        for shape, own in ((plug, True), (two, False), (house, True), (slot, True), (self.L, False), (rect(80, 80), True), (hexagon, True), (tilted, True)):
            for angle in (0, 33):
                with self.subTest(shape=shape.name, own=own, angle=angle):
                    self.judge(laid((free(shape), 300, 300, angle, True)), **({} if own else {'mirrored': 1}))

    def test_ways_that_look_the_same(self):
        self.assertEqual(orientations(self.L, Turning(step=90)), ((0, False), (90, False), (180, False), (270, False)))
        self.assertEqual(orientations(self.L, Turning(step=90, mirror=True)).__len__(), 8)
        self.assertEqual(orientations(rect(100, 50), Turning(step=90, mirror=True)), ((0, False), (90, False)))
        self.assertEqual(orientations(rect(50, 50), Turning(step=90)), ((0, False),))
        self.assertEqual(orientations(part(Circle((0, 0), 20)), Turning(step=15)), ((0, False),))
        self.assertEqual(len(orientations(frame(100, 100, 10, 10, 20, 20), Turning(step=90))), 4)      # the hole tells them apart
        self.judge(laid((rect(100, 50, turning=Turning(angles=(0,))), 300, 300, 180)))
        # every corner of an H lies on an edge of the I it becomes, and it is still not the same
        h = poly((0, 0), (10, 0), (10, 10), (20, 10), (20, 0), (30, 0), (30, 30), (20, 30), (20, 20), (10, 20), (10, 30), (0, 30))
        self.assertEqual(orientations(h, Turning(step=90)), ((0, False), (90, False)))
        self.judge(laid((replace(h, turning=Turning(angles=(0,))), 300, 300, 90)), turned=1)


class InHole(Base):                                                    # R5
    F = frame(300, 300, 50, 50, 200, 200)
    H = replace(LOOSE, gap=1, holes=HoleRule(clearance=5, min_size=100))

    def test_clearance(self):
        r = self.judge(laid((self.F, 0, 0), (rect(80, 80), 55, 55)), self.H)
        self.assertEqual(r.hosts, (None, 0))
        v = self.one(laid((rect(80, 80), 54.99, 60), (self.F, 0, 0)), self.H, 'hole_clearance')
        self.assertEqual(v.pieces, (1, 0)); self.assertAlmostEqual(v.size, 4.99, 5)
        self.judge(laid((self.F, 0, 0), (rect(80, 80), 50, 50)), LOOSE)                  # touching, clearance 0
        self.judge(laid((self.F, 0, 0), (rect(80, 80), 49, 60)), LOOSE, overlap=1)
        # two parts in one hole keep the gap, not the clearance
        self.judge(laid((self.F, 0, 0), (rect(80, 80), 55, 55), (rect(80, 80), 136, 55)), self.H)

    def test_which_holes(self):
        small = frame(300, 300, 50, 50, 200, 90)
        v = self.one(laid((small, 0, 0), (rect(50, 50), 60, 60)), self.H, 'hole_small')
        self.assertAlmostEqual(v.size, 90)
        self.judge(laid((replace(self.F, closed_holes=frozenset({0})), 0, 0), (rect(50, 50), 60, 60)), hole_closed=1)
        self.judge(laid((self.F, 0, 0), (rect(50, 50), 60, 60)), replace(LOOSE, holes=HoleRule(allowed=False)), hole_closed=1)

    def test_depth(self):
        inner = frame(180, 180, 10, 10, 160, 160)
        layout = laid((rect(100, 100), 90, 90), (self.F, 0, 0), (inner, 60, 60))
        v = self.one(layout, LOOSE, 'hole_depth')
        self.assertEqual((v.pieces, v.size), ((2, 0), 2))
        self.assertEqual(self.judge(layout, replace(LOOSE, holes=HoleRule(max_depth=2))).hosts, (2, None, 1))

    def test_a_part_across_the_hole(self):
        r = self.judge(laid((self.F, 100, 0), (rect(500, 20), 0, 140)), replace(LOOSE, holes=HoleRule(allowed=False)), overlap=1)
        self.assertEqual(r.hosts, (None, None))

    def test_the_gap_is_the_clearance_unless_told(self):
        self.judge(laid((self.F, 0, 0), (rect(80, 80), 54, 55)), replace(LOOSE, gap=5, holes=HoleRule(min_size=10)), hole_clearance=1)

    def test_a_part_that_covers_the_hole(self):
        r = self.judge(laid((self.F, 0, 0), (rect(220, 220), 40, 40)), overlap=1)
        self.assertEqual(r.hosts, (None, None))


class CommonLine(Base):                                                # R6
    A = rect(100, 50)

    def shared(self, layout, *lengths, profile=LOOSE, **expected):
        r = self.judge(layout, profile, **expected)
        self.assertEqual([round(s.length, 3) for s in r.shared], list(lengths))
        return r

    def test_lengths(self):
        self.shared(laid((self.A, 10, 10), (self.A, 110, 10)), 50)
        self.shared(laid((self.A, 10, 10), (self.A, 110, 30)), 30)
        self.shared(laid((self.A, 10, 10), (self.A, 60, 60)), 50)
        self.assertEqual(self.shared(laid((self.A, 10, 10), (self.A, 110, 60))).touching, ((0, 1),))          # corner on corner
        self.shared(laid((self.A, 10, 10), (self.A, 110.02, 10)))
        self.shared(laid((self.A, 200, 200, 90), (self.A, 200, 200, 270)), profile=LOOSE)                     # they meet in one corner

    def test_curves_share_nothing(self):
        r = part(Circle((0, 0), 40))
        self.assertEqual(self.shared(laid((r, 100, 100), (rect(200, 50), 10, 140))).touching, ((0, 1),))
        self.shared(laid((r, 100, 100), (r, 180, 100)))

    def test_two_corners_make_no_line(self):
        u = poly((0, 0), (120, 0), (120, 60), (110, 50), (110, 20), (10, 20), (10, 50), (0, 60))
        free, bar, rnd = replace(LOOSE, turning=Turning(step=0)), poly((0, 0), (100, 0), (100, 40), (0, 40)), random.Random(5)
        for _ in range(200):
            a = rnd.uniform(0, 360); c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
            r = validate(laid((u, 300, 200, a), (bar, 300 + c * 10 - s * 50, 200 + s * 10 + c * 50, a)), free)
            self.assertEqual((r.shared, r.touching), ((), ((0, 1),)))

    def test_an_edge_drawn_in_pieces(self):
        b = poly((0, 0), (30, 0), (70, 0), (100, 0), (100, 50), (0, 50))
        self.shared(laid((self.A, 10, 10), (b, 10, 60)), 100)
        notch = poly((0, 0), (30, 0), (30, 10), (70, 10), (70, 0), (100, 0), (100, 50), (0, 50))
        self.shared(laid((self.A, 10, 10), (notch, 10, 60)), 30, 30)

    def test_a_tilted_edge(self):
        # 0.05 degrees: the edges are within 0.005 mm of each other for 5.73 mm
        free = replace(LOOSE, turning=Turning(step=0))
        r = self.judge(laid((self.A, 10, 10), (self.A, 10, 60, 0.05)), free)
        self.assertAlmostEqual(r.shared[0].length, TOL / math.sin(math.radians(0.05)), delta=0.02)

    def test_turned_over_and_from_a_drawing(self):
        d = part(Polyline(((0, 0, 0), (100, 0, 0), (100, 30, 1), (100, 50, 0), (0, 50, 0)), True), turning=Turning(step=90, mirror=True))
        self.shared(laid((d, 150, 10), (rect(100, 30), 250, 10)), 30)
        self.shared(laid((d, 150, 10, 0, True), (self.A, 150, 10)), 50)

    def test_rules(self):
        two = laid((self.A, 10, 10), (self.A, 110, 30))
        no, short = replace(LOOSE, lines=LineRule(allowed=False)), replace(LOOSE, lines=LineRule(min_length=30.01))
        self.shared(two, 30, profile=no, common_line=1)
        self.shared(two, 30, profile=short, short_line=1)
        self.shared(laid((self.A, 10, 10), (self.A, 110, 60)), profile=no)               # a corner is no line

    def test_parts_on_one_line(self):
        three = laid((rect(200, 50), 10, 10), (self.A, 10, 60), (self.A, 110, 60))
        limit = lambda n: replace(LOOSE, lines=LineRule(max_parts=n))
        self.shared(three, 100, 100, 50, profile=limit(3))
        r = self.shared(three, 100, 100, 50, profile=limit(2), crowded_line=1)
        self.assertEqual(r.violations[0].pieces, (0, 1, 2))
        apart = laid((rect(300, 50), 10, 10), (self.A, 10, 60), (self.A, 111, 60))
        self.shared(apart, 100, 100, profile=limit(2))                                   # two cuts, not one
        grid = laid(*((self.A, 10 + 100 * i, 10 + 50 * k) for i in range(2) for k in range(2)))
        self.judge(grid, limit(3), crowded_line=2)

    def test_edge_of_the_sheet(self):
        yes = replace(LOOSE, lines=LineRule(sheet_edge=True))
        corner = laid((self.A, 0, 0), (self.A, 900, 450))
        self.assertEqual(sorted(round(s.length) for s in self.judge(corner, yes).shared), [50, 50, 100, 100])
        self.judge(corner, LOOSE, sheet_line=4)


class Profiles(Base):                                                  # R7
    def test_wrong_values(self):
        for bad in (lambda: Margins(left=-1), lambda: Margins(top=math.nan), lambda: Profile('x', gap=-0.1), lambda: Profile('x', gap=True), lambda: Turning(step=50),
                    lambda: Turning(), lambda: Turning(angles=(0,), step=90), lambda: Turning(angles=(400,)), lambda: HoleRule(max_depth=0), lambda: HoleRule(allowed='no'),
                    lambda: LineRule(max_parts=1), lambda: Profile('x', lines=LineRule(allowed=False, sheet_edge=True)),
                    lambda: Profile('x', margins=Margins.all(3), lines=LineRule(sheet_edge=True))):
            with self.assertRaises(ProfileError): bad()

    def test_round_trip_and_hash(self):
        p = Profile('one', Margins(1, 2, 3, 4), 2.5, Turning(angles=(0, 180), mirror=True), HoleRule(True, 3, 60, 2), LineRule(True, 20, 4))
        q = Profile.from_json(p.to_json())
        self.assertEqual((p, p.hash), (q, q.hash))
        self.assertEqual(replace(p, name='two').hash, p.hash); self.assertNotEqual(replace(p, gap=2).hash, p.hash)
        self.assertEqual(Profile('a', gap=2).hash, Profile('a', gap=2.0).hash)
        self.assertEqual(p.differences(replace(p, gap=1, holes=HoleRule(True, 3, 60, 1))), {'gap': (2.5, 1), 'holes.max_depth': (2, 1)})
        d = json.loads(p.to_json()); d['gap'] = 9
        for text in (json.dumps(d), '{}', '[]', json.dumps({**json.loads(p.to_json()), 'more': 1})):
            with self.assertRaises(ProfileError): Profile.from_json(text)

    def test_one_layout_under_two_profiles(self):
        layout = laid((rect(100, 50), 2, 2), (rect(100, 50), 104, 2))
        self.judge(layout, LOOSE)
        self.judge(layout, replace(LOOSE, margins=Margins.all(3)), margin=3)
        self.judge(layout, replace(LOOSE, gap=2.5), gap=1)

    def test_rule_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'rules.csv')
            rows = 'rule_id,parameter,value,unit\nNR01,part_gap,1.5,mm\nNR02,sheet_edge,4,mm\nNR03,rotation,{},deg\n'
            with open(path, 'w') as f: f.write(rows.format(90))
            p = Profile.from_rules(path, holes=HoleRule(min_size=70))
            self.assertEqual((p.gap, p.margins, p.turning.listed(), p.holes.min_size), (1.5, Margins.all(4), (0, 90, 180, 270), 70))
            with open(path, 'w') as f: f.write(rows.format('any'))
            with self.assertRaises(ProfileError): Profile.from_rules(path)
            with open(path, 'w') as f: f.write('rule_id,parameter,value\nNR01,part_gap,0\n')
            with self.assertRaises(ProfileError): Profile.from_rules(path)

    def test_the_rule_file_in_use_can_be_read(self):
        path = os.path.join(HERE, *['..'] * 4, '10_TX_Library', 'nesting', 'tx_nest_rules.csv')
        if not os.path.exists(path): self.skipTest('no rule file here')
        self.assertTrue(Profile.from_rules(path).hash)


class Picture(Base):
    def test_every_violation_has_a_text_and_a_picture_comes_out(self):
        r = validate(laid((frame(300, 300, 50, 50, 200, 200), 10, 10), (rect(80, 80), 60, 60), (rect(80, 80), 100, 100), (rect(80, 80), 950, 0, 45)), replace(LOOSE, gap=3))
        self.assertTrue({v.code for v in r.violations} <= set(VIOLATIONS))
        with tempfile.TemporaryDirectory() as d: self.assertGreater(os.path.getsize(render_layout(r, os.path.join(d, 'a.png'))), 10000)


if __name__ == '__main__':
    unittest.main()
