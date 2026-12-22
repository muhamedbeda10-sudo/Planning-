"""G4 measures: shapes whose numbers are known by calculation. No factory file is needed or referenced."""
import io
import json
import math
import os
import random
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

from nestlab.geometry import Arc, Circle, Ellipse, Line, connect, measure, recognise      # noqa: E402
from nestlab.geometry.__main__ import main as cli                     # noqa: E402
from nestlab.geometry.measures import DEFECTS, WARNINGS               # noqa: E402
from nestlab.geometry.render import MAX_CARDS, render_measures                   # noqa: E402
from test_g1_geometry import Base                                     # noqa: E402
from test_g2_topology import drawing, path                            # noqa: E402
from test_g3_parts import box                                         # noqa: E402


def slot(x, y, long, wide):
    """A slot along x whose straight sides are `long`; x, y = middle of its left end arc."""
    r = wide / 2
    return [Line((x, y - r), (x + long, y - r)), Arc((x + long, y), r, -90, 90), Line((x + long, y + r), (x, y + r)), Arc((x, y), r, 90, 270)]


def nose(long, small, big):
    """Two sides that taper towards a round nose: tangent to a circle at 0 and to a bigger one at `long`."""
    a = math.asin((big - small) / long)
    at = lambda x, r, up: (x - r * math.sin(a), up * r * math.cos(a))
    d = 90 + math.degrees(a)
    return [Line(at(0, small, 1), at(long, big, 1)), Line(at(0, small, -1), at(long, big, -1)), Arc((0, 0), small, d, 360 - d), Arc((long, 0), big, -d, d)]


def turned(entity, angle, dx, dy):
    """The entity moved as a rigid body; angle in degrees."""
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    to = lambda p: (p[0] * c - p[1] * s + dx, p[0] * s + p[1] * c + dy)
    if isinstance(entity, Line): return Line(to(entity.start), to(entity.end))
    if isinstance(entity, Circle): return Circle(to(entity.center), entity.radius)
    return Arc(to(entity.center), entity.radius, entity.start_angle + angle, entity.end_angle + angle)


class Measured(Base):
    def sheet(self, *entities, **limits): return measure(recognise(connect(drawing(*entities))), **limits)

    def one(self, *entities, **limits):
        s = self.sheet(*entities, **limits)
        self.assertEqual(len(s.parts), 1)
        self.assertTrue(s.valid, s.counts())
        return s.parts[0].measures

    def near(self, got, want, rel=1e-6): self.assertLessEqual(abs(got - want), rel * max(abs(want), 1.0), f'{got} is not {want}')

    def size(self, place, want, tol=1e-6):
        """The width, and that the two contact points are that far apart."""
        self.assertIsNotNone(place)
        self.assertAlmostEqual(place.size, want, delta=tol)
        self.assertLessEqual(math.dist(place.a, place.b), place.size + 1e-6)
        self.assertGreaterEqual(math.dist(place.a, place.b), place.size * math.cos(math.radians(15.01)))


class Numbers(Measured):
    def test_rectangle(self):
        m = self.one(*box(10, 20, 300, 120))
        for got, want in ((m.outer_area, 36000), (m.net_area, 36000), (m.perimeter, 840), (m.cut_length, 840), (m.width, 300), (m.height, 120),
                          (m.box.length, 300), (m.box.width, 120), (m.box.angle, 0)): self.near(got, want)
        self.assertEqual((m.holes, m.holes_length, m.opening), (0, 0.0, None))
        self.size(m.material, 120)

    def test_upright_rectangle_has_its_long_side_upright(self):
        b = self.one(*box(0, 0, 20, 90)).box
        self.near(b.length, 90); self.near(b.width, 20); self.near(b.angle, 90)

    def test_disc(self):
        m = self.one(Circle((5, 5), 50))
        for got, want in ((m.net_area, math.pi * 2500), (m.perimeter, 100 * math.pi), (m.box.length, 100), (m.box.width, 100), (m.width, 100)): self.near(got, want)
        self.size(m.material, 100)

    def test_annulus(self):
        m = self.one(Circle((0, 0), 50), Circle((0, 0), 20))
        self.near(m.outer_area, math.pi * 2500); self.near(m.net_area, math.pi * 2100)
        self.near(m.holes_length, 40 * math.pi); self.near(m.cut_length, 140 * math.pi)
        self.size(m.material, 30); self.size(m.opening, 40)

    def test_hole_off_centre(self):
        m = self.one(Circle((0, 0), 50), Circle((3, 4), 20))
        self.size(m.material, 25); self.size(m.opening, 40)

    def test_angle_shape(self):
        m = self.one(*path((0, 0), (100, 0), (100, 20), (30, 20), (30, 80), (0, 80)))
        self.near(m.net_area, 3800); self.near(m.perimeter, 360)
        self.size(m.material, 20)
        self.assertIsNone(m.opening)

    def test_slot_shape(self):
        m = self.one(*slot(0, 0, 80, 20))
        self.near(m.net_area, 1600 + 100 * math.pi); self.near(m.perimeter, 160 + 20 * math.pi)
        self.near(m.box.length, 100); self.near(m.box.width, 20)
        self.size(m.material, 20)

    def test_ellipse(self):
        m = self.one(Ellipse((0, 0), (60, 0), 0.5, 0, math.tau))
        self.near(m.net_area, math.pi * 1800); self.near(m.box.length, 120); self.near(m.box.width, 60)
        self.size(m.material, 60, 0.02)

    def test_box_of_a_turned_slot(self):
        for angle in (1e-3, 17, 45, 90, 133.7, 179.9):
            b = self.one(*(turned(e, angle, 1e4, -2e4) for e in slot(0, 0, 80, 20))).box
            self.near(b.length, 100); self.near(b.width, 20)
            self.assertAlmostEqual((b.angle - angle + 90) % 180 - 90, 0, delta=1e-3)
            for p, q in zip(b.corners, b.corners[1:]): self.assertIn(round(math.dist(p, q), 4), (100, 20))

    def test_box_of_a_half_disc(self):
        b = self.one(Arc((0, 0), 50, 30, 210), Line(Arc((0, 0), 50, 30, 210).end, Arc((0, 0), 50, 30, 210).start)).box
        self.near(b.length, 100); self.near(b.width, 50); self.assertAlmostEqual(b.angle, 30, delta=1e-4)

    def test_islands_are_counted_apart(self):
        s = self.sheet(*box(0, 0, 200, 200), *box(50, 50, 60, 60), *box(70, 70, 20, 20))
        m = s.parts[0].measures
        self.near(m.net_area, 40000 - 3600); self.near(m.cut_length, 800 + 240); self.near(m.islands_length, 80)
        self.size(m.opening, 20); self.size(m.material, 50)

    def test_moving_and_turning_change_nothing(self):
        shape = [*box(-50, -50, 200, 120), *slot(0, 0, 80, 20), Circle((120, 40), 8), Circle((100, 45), 5)]
        first = self.one(*shape)
        rng = random.Random(4)
        for _ in range(5):
            m = self.moved(shape, rng)
            for name in ('outer_area', 'net_area', 'perimeter', 'holes_length'): self.near(getattr(m, name), getattr(first, name))
            self.near(m.box.length, first.box.length); self.near(m.box.width, first.box.width)
            self.assertAlmostEqual(m.material.size, first.material.size, delta=1e-5)
            self.assertAlmostEqual(m.opening.size, first.opening.size, delta=1e-5)

    def moved(self, shape, rng):
        angle, dx, dy = rng.uniform(0, 360), rng.uniform(-5e3, 5e3), rng.uniform(-5e3, 5e3)
        shape = [turned(e, angle, dx, dy) for e in shape]
        rng.shuffle(shape)
        return self.one(*shape)


class NarrowPlaces(Measured):
    def test_bridge_between_holes(self):
        p = self.one(*box(0, 0, 200, 100), Circle((80, 50), 10), Circle((103, 50), 10)).material
        self.size(p, 3)
        self.assertEqual(sorted(round(v, 6) for v in (p.a[0], p.b[0])), [90, 93])

    def test_hole_near_the_edge(self):
        self.size(self.one(*box(0, 0, 200, 100), Circle((100, 14), 10)).material, 4)

    def test_hole_near_a_corner_of_a_window(self):
        self.size(self.one(*box(0, 0, 200, 200), *box(80, 80, 60, 60), Circle((74, 72), 5)).material, 5)

    def test_neck_between_two_notches(self):
        self.size(self.one(*path((0, 0), (50, 20), (100, 0), (100, 60), (50, 35), (0, 60))).material, 15)

    def test_tongue(self):
        self.size(self.one(*path((0, 0), (100, 0), (100, 40), (60, 40), (60, 100), (54, 100), (54, 40), (0, 40))).material, 6)

    def test_notch_and_slit(self):
        self.size(self.one(*path((0, 0), (100, 0), (100, 80), (52, 80), (52, 30), (51, 30), (51, 80), (0, 80))).opening, 1)

    def test_shallow_step_is_no_opening(self):
        self.assertIsNone(self.one(*path((0, 0), (100, 0), (100, 80), (60, 80), (60, 79), (40, 79), (40, 80), (0, 80))).opening)

    def test_tapered_tongue_with_a_flat_tip(self):
        t = math.atan(10 / 200)                                             # the sides are at 10 + x tan t from the middle
        r = 10 * math.cos(t) / (1 - math.sin(t))                            # touches both sides and the tip
        self.size(self.one(*path((0, -10), (200, -20), (200, 20), (0, 10))).material, 2 * r, 2 * r * 1e-3)

    def test_tapered_tongue_with_a_round_tip(self):
        self.size(self.one(*nose(100, 5, 15)).material, 10)

    def test_point_has_no_narrowest_place(self):
        self.assertIsNone(self.one(*path((0, 0), (100, 0), (0, 60))).material)
        self.assertIsNone(self.one(*path((0, 0), (200, -10), (200, 10))).material)

    def test_sides_in_many_pieces(self):
        """How a side is split must not matter."""
        whole = self.one(*path((0, -10), (200, -20), (200, 20), (0, 10)))
        split = self.one(*path(*((x, -10 - x / 20) for x in range(0, 201, 5)), *((x, 10 + x / 20) for x in range(200, -1, -10))))
        self.assertAlmostEqual(split.material.size, whole.material.size, delta=whole.material.size * 1e-3)
        self.assertIsNone(self.one(*path((0, 0), (100, -5), (200, -10), (200, 10), (50, 2.5))).material)

    def test_disc_drawn_with_many_lines(self):
        n = 180
        m = self.one(*path(*((50 * math.cos(i * math.tau / n), 50 * math.sin(i * math.tau / n)) for i in range(n))))
        self.size(m.material, 100 * math.cos(math.pi / n), 0.02)

    def test_wide_plate_between_many_holes(self):
        """The sides of the plate face each other, but there is always a hole in between."""
        m = self.one(*box(0, 0, 400, 100), *(Circle((x, 50), 4) for x in range(20, 400, 20)))
        self.size(m.material, 12); self.size(m.opening, 8)

    def test_row_of_curved_holes(self):
        """Hundreds of chords per hole, and the narrowest places are far wider than a chord is long."""
        m = self.one(*box(0, 0, 500, 300), *(Ellipse((100 * i + 100, 150), (30, 0), 0.5, 0, math.tau) for i in range(4)))
        self.size(m.material, 40, 0.02); self.size(m.opening, 30, 0.02)

    def test_random_slots(self):
        """A slot in a plate at a known distance from the edge, turned at random."""
        rng = random.Random(11)
        for _ in range(25):
            wide, long, edge, angle = rng.uniform(1, 30), rng.uniform(5, 100), rng.uniform(0.5, 25), rng.uniform(0, 360)
            m = self.one(*(turned(e, angle, 300, 70) for e in (*box(0, 0, 300, 200), *slot(80, edge + wide / 2, long, wide))))
            self.size(m.opening, wide, 1e-5); self.size(m.material, edge, 1e-5)


class Checks(Measured):
    def codes(self, *entities): return [sorted({f.code for f in c.defects}) for c in self.sheet(*entities).parts]

    def test_hole_touching_the_edge(self):
        s = self.sheet(*box(0, 0, 100, 100), Circle((10, 50), 10))
        self.assertEqual(s.counts(), {'contact': 1})
        self.assertFalse(s.valid)
        self.assertIsNone(s.parts[0].measures)
        x, y = s.parts[0].defects[0].point
        self.assertAlmostEqual(x, 0, delta=0.01); self.assertAlmostEqual(y, 50, delta=0.6)

    def test_holes_that_cross(self):
        self.assertEqual(self.codes(*box(0, 0, 100, 100), Circle((40, 50), 10), Circle((55, 50), 10)), [['contact']])

    def test_hole_across_the_edge(self):
        self.assertEqual(self.codes(*box(0, 0, 100, 100), Circle((0, 50), 10)), [['overlap'], ['overlap']])
        self.assertEqual(self.codes(*box(0, 0, 100, 100), Circle((0, 50), 3)), [['overlap']])       # too small to be a part itself

    def test_parts_side_by_side_do_not_overlap(self):
        s = self.sheet(*path((0, 0), (100, 0), (100, 100), (0, 100)), Line((100, 0), (180, 0)), Line((180, 0), (180, 100)), Line((180, 100), (100, 100)))
        self.assertEqual((len(s.parts), s.valid), (2, True))
        self.assertFalse(s.recognition.certain)                                                      # sound, and still a guess of G3

    def test_very_thin_material_is_measured(self):
        self.size(self.one(*box(0, 0, 100, 100), Circle((10.05, 50), 10)).material, 0.05)

    def broken(self, **change):
        """A plate with two holes whose parts are exchanged by hand: G3 would not make such a part."""
        r = recognise(connect(drawing(*box(0, 0, 100, 100), Circle((30, 50), 10), Circle((70, 50), 10), *box(200, 0, 50, 50))))
        plate, other = r.parts
        change = {k: v(plate, other) for k, v in change.items()}
        s = measure(replace(r, parts=(replace(plate, **change),)))
        self.assertIsNone(s.parts[0].measures)
        return list(s.counts())

    def test_parts_made_by_hand(self):
        self.assertEqual(self.broken(holes=lambda p, o: (*p.holes, o.outline)), ['hole_outside'])
        inner = connect(drawing(Circle((30, 50), 6))).loops[0]
        self.assertEqual(self.broken(holes=lambda p, o: (*p.holes, inner)), ['hole_in_hole'])
        self.assertEqual(self.broken(outline=lambda p, o: replace(p.outline, edges=p.outline.edges[:-1])), ['not_closed'])
        self.assertEqual(self.broken(outline=lambda p, o: replace(p.outline, edges=())), ['not_closed'])
        self.assertEqual(self.broken(outline=lambda p, o: replace(p.outline, simple=False)), ['crosses_itself'])
        bow = replace(connect(drawing(*path((0, 0), (100, 0), (0, 100), (100, 100)))).loops[0], simple=True)
        self.assertEqual(self.broken(outline=lambda p, o: bow, holes=lambda p, o: ()), ['crosses_itself'])

    def test_every_code_has_a_meaning(self):
        self.assertFalse(set(DEFECTS) & set(WARNINGS))

    def test_nothing_drawn(self):
        s = self.sheet(Line((0, 0), (5, 5)))
        self.assertEqual((s.parts, s.valid, s.counts()), ((), True, {}))


class Limits(Measured):
    PLATE = (*box(0, 0, 200, 100), Circle((100, 14), 10), Circle((50, 50), 2))

    def test_no_limit_no_warning(self):
        self.assertEqual(self.sheet(*self.PLATE).counts(), {})

    def test_warnings_leave_the_numbers(self):
        s = self.sheet(*self.PLATE, min_material=5, min_opening=4.5)
        self.assertEqual(s.counts(), {'narrow_opening': 1, 'thin_material': 1})
        self.assertTrue(s.valid)
        self.size(s.parts[0].measures.material, 4)
        thin = next(f for f in s.parts[0].warnings if f.code == 'thin_material')
        self.assertAlmostEqual(thin.point[0], 100); self.assertAlmostEqual(thin.point[1], 2); self.assertAlmostEqual(thin.size, 4)

    def test_a_place_as_wide_as_the_limit_is_fine(self):
        self.assertEqual(self.sheet(*self.PLATE, min_material=4 - 1e-6, min_opening=4 - 1e-6).counts(), {})

    def test_senseless_limits(self):
        for bad in (0, -1, math.nan, math.inf):
            with self.assertRaises(ValueError): self.sheet(*self.PLATE, min_material=bad)
            with self.assertRaises(ValueError): self.sheet(*self.PLATE, min_opening=bad)


class PictureAndCommandLine(Measured):
    def test_command_line(self):
        def fill(doc, m):
            m.add_lwpolyline([(0, 0), (200, 0), (200, 100), (0, 100)], close=True); m.add_circle((100, 14), 10)
            m.add_lwpolyline([(300, 0), (400, 0), (400, 100), (300, 100)], close=True); m.add_circle((310, 50), 10)
        f, png, out = self.make(fill), os.path.join(self.tmp, 'measures.png'), io.StringIO()
        with redirect_stdout(out): self.assertEqual(cli([f, '--measures', '--min-material', '5', '--json', '--png', png]), 0)
        s = json.loads(out.getvalue())
        self.assertEqual((s['outlines_drawn'], s['valid'], s['counts']), (2, 1, {'contact': 1, 'thin_material': 1}))
        self.assertEqual((s['measures'][0]['narrowest_material']['size_mm'], s['measures'][1]['valid'], 'net_area_mm2' in s['measures'][1]), (4.0, False, False))
        self.assertGreater(os.path.getsize(png), 10000)
        with redirect_stdout(io.StringIO()) as text: self.assertEqual(cli([f, '--measures']), 0)
        self.assertIn('NOT VALID', text.getvalue())
        with redirect_stderr(io.StringIO()) as err: self.assertEqual(cli([f, '--measures', '--min-opening', '-1']), 2)
        self.assertIn('min_opening', err.getvalue())
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit): cli([f, '--parts', '--min-material', '5'])

    def test_picture_of_many_parts_shows_the_faulty_ones(self):
        plates = [e for i in range(MAX_CARDS + 5) for e in box(i * 100, 0, 60, 60)]
        s = self.sheet(*plates, *box(0, 200, 40, 40), Circle((5, 220), 5))
        self.assertEqual((len(s.parts), s.parts[-1].valid), (MAX_CARDS + 6, False))
        titles = []
        with mock.patch('matplotlib.axes.Axes.set_title', lambda ax, text, **kw: titles.append(text)): render_measures(s, os.path.join(self.tmp, 'many.png'))
        self.assertEqual((len(titles), titles[-1].split('\n')), (MAX_CARDS, [f'{MAX_CARDS + 6}   NOT VALID', 'contact']))

    def test_picture_without_parts(self):
        png = os.path.join(self.tmp, 'none.png')
        self.assertEqual(render_measures(self.sheet(Line((0, 0), (5, 5))), png), png)


if __name__ == '__main__':
    unittest.main()
