"""G6: the same part again, its other hand, and parts that only look the same. Synthetic drawings only."""
import io
import json
import math
import os
import random
import sys
import unittest
from contextlib import redirect_stdout
from dataclasses import replace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

import numpy as np                                                     # noqa: E402
from nestlab.geometry import Arc, Circle, Ellipse, Line, Polyline, connect, identify, measure, recognise, write_dxf      # noqa: E402
from nestlab.geometry.__main__ import main as cli                     # noqa: E402
from test_g1_geometry import Base                                     # noqa: E402
from test_g2_topology import drawing, path                            # noqa: E402
from test_g3_parts import box                                         # noqa: E402
from test_g4_measures import slot, turned                             # noqa: E402

HAND = [*path((0, 0), (300, 0), (300, 80), (120, 80), (120, 200), (0, 200)), Circle((40, 160), 10), Circle((250, 40), 15)]


def flipped(e):
    m = lambda p: (-p[0], p[1])
    if isinstance(e, Ellipse): return e                      # the only one used is symmetric
    if isinstance(e, Line): return Line(m(e.start), m(e.end))
    if isinstance(e, Circle): return Circle(m(e.center), e.radius)
    return Arc(m(e.center), e.radius, 180 - e.end_angle, 180 - e.start_angle)


def moved(part, angle=0.0, dx=0.0, dy=0.0):
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return [Ellipse((dx, dy), (e.major[0] * c, e.major[0] * s), e.ratio) if isinstance(e, Ellipse) else turned(e, angle, dx, dy) for e in part]


class Same(Base):
    def find(self, *drawings, **kw): return identify([measure(recognise(connect(drawing(*d)))) for d in drawings], **kw)

    def groups(self, found): return [[(r.sheet, r.part) for r in k.members] for k in found.kinds]

    def test_turned_and_moved(self):
        for angle in (0.0, 17.3, 90.0, 180.0, 251.0):
            with self.subTest(angle=angle):
                f = self.find(HAND, moved(HAND, angle, 5e4, -3e4))
                self.assertEqual(self.groups(f), [[(0, 0), (1, 0)]])
                self.assertFalse(f.kinds[0].symmetric)
                self.assertEqual(f.near, ())

    def test_the_other_hand(self):
        f = self.find(HAND, moved([flipped(e) for e in HAND], 33, 1000, 0))
        self.assertEqual([k.twin for k in f.kinds], [1, 0])
        self.assertEqual(f.near, ())

    def test_only_the_holes_make_the_hand(self):
        part = [*box(0, 0, 300, 200), Circle((50, 50), 10)]
        self.assertTrue(self.find(part).kinds[0].symmetric is False)
        self.assertEqual([k.twin for k in self.find(part, [flipped(e) for e in part]).kinds], [1, 0])

    def test_symmetric_parts(self):
        ring = [Circle((0, 0), 100), Circle((0, 0), 60)]
        flange = ring + [Circle((80 * math.cos(math.radians(a)), 80 * math.sin(math.radians(a))), 5) for a in range(0, 360, 45)]
        for name, part in (('box', box(0, 0, 300, 200)), ('ring', ring), ('flange', flange), ('slot', slot(0, 0, 100, 30)), ('ellipse', [Ellipse((0, 0), (100, 0), 0.5)]), ('triangle', path((0, 0), (200, 0), (100, 90)))):
            with self.subTest(part=name):
                f = self.find(part, moved([flipped(e) for e in part], 71, 900, 100))
                self.assertEqual(self.groups(f), [[(0, 0), (1, 0)]])
                self.assertTrue(f.kinds[0].symmetric)

    def test_how_it_is_drawn_does_not_matter(self):
        split = [Line((0, 0), (90, 0)), Line((90, 0), (300, 0)), *HAND[1:]]
        poly = [Polyline(((0, 0, 0), (300, 0, 0), (300, 80, 0), (120, 80, 0), (120, 200, 0), (0, 200, 0)), True), *HAND[-2:]]
        self.assertEqual(len(self.find(HAND, split, moved(split, 44), poly).kinds), 1)
        half = [Arc((0, 0), 100, 20, 200), Arc((0, 0), 100, 200, 380)]
        self.assertEqual(len(self.find([Circle((0, 0), 100)], half).kinds), 1)

    def test_a_moved_hole(self):
        other = moved([*HAND[:-1], Circle((250.5, 40), 15)], 120, 700, 700)
        f = self.find(HAND, other)
        self.assertEqual(len(f.kinds), 2)
        self.assertEqual([(d.code, round(d.size, 3)) for d in f.near[0].differences], [('moved', 0.5)])
        self.assertAlmostEqual(math.dist(f.near[0].differences[0].point, (250, 40)), 0, delta=1e-3)

    def test_each_kind_of_difference(self):
        for want, other in ((('size', 1.0), [*HAND[:-1], Circle((250, 40), 16)]), (('missing', 30.0), HAND[:-1]), (('extra', 8.0), [*HAND, Circle((60, 60), 4)]),
                            (('outline', 1.0), [*path((0, 0), (301, 0), (301, 80), (120, 80), (120, 200), (0, 200)), *HAND[-2:]])):
            with self.subTest(want=want):
                f = self.find(HAND, moved(other, 200, 0, 5000))
                self.assertEqual([(d.code, round(d.size, 2)) for d in f.near[0].differences], [want])
                self.assertFalse(f.near[0].mirrored)

    def test_two_sides_that_differ(self):
        f = self.find(HAND, moved([*path((0, 0), (301, 0), (301, 80), (120, 80), (120, 201.5), (0, 201.5)), *HAND[-2:]], 66))
        self.assertEqual(sorted(round(d.size, 2) for d in f.near[0].differences), [1.0, 1.5])

    def test_triangles_in_every_direction(self):
        """The smallest box of a triangle lies along any of its sides: it says nothing about being the same."""
        for corners in (((0, 0), (300, 0), (0, 200)), ((0, 0), (300, 0), (100, 220))):
            whole = path(*corners)
            f = self.find(whole, *(moved(whole, a) for a in range(1, 90, 4)))
            self.assertEqual(len(f.kinds), 1)
        f = self.find(path((0, 0), (300, 0), (100, 220)), moved(path((0, 0), (301, 0), (100, 220)), 40))
        self.assertEqual((len(f.kinds), len(f.near)), (2, 1))

    def test_an_arc_as_short_lines(self):
        end = [(300 + 100 * math.sin(math.pi * k / 50), 100 - 100 * math.cos(math.pi * k / 50)) for k in range(51)]
        chords = path((0, 0), *end, (0, 200))
        arc = [Line((0, 0), (300, 0)), Arc((300, 100), 100, -90, 90), Line((300, 200), (0, 200)), Line((0, 200), (0, 0))]
        for pair in ((chords, moved(arc, 25)), (moved(arc, 25), chords)): self.assertEqual(len(self.find(*pair).kinds), 1)

    def test_nearly_the_other_hand(self):
        f = self.find(HAND, [flipped(e) for e in HAND[:-1]] + [Circle((-250, 41), 15)])
        self.assertEqual((f.near[0].mirrored, [d.code for d in f.near[0].differences]), (True, ['moved']))

    def test_the_limit_is_kept(self):
        """Just inside the tolerance is the same part, just outside is not."""
        for off, kinds in ((0.045, 1), (0.055, 2)):
            self.assertEqual(len(self.find(HAND, moved([*HAND[:-1], Circle((250, 40 + off), 15)], 77)).kinds), kinds)
        self.assertEqual(len(self.find(HAND, [*HAND[:-1], Circle((250, 40.5), 15)], tol=0.6).kinds), 1)

    def test_other_parts_are_not_mentioned(self):
        self.assertEqual(self.find(HAND, box(0, 0, 300, 210)).near, ())

    def test_a_part_with_a_defect_is_not_compared(self):
        f = self.find([*box(0, 0, 300, 200), Circle((80, 100), 40), Circle((120, 100), 40)], HAND)
        self.assertEqual([(r.sheet, r.part) for r in f.not_compared], [(0, 0)])
        self.assertEqual(len(f.kinds), 1)

    def test_many_random_parts(self):
        """Each part as three turned copies and a flipped one: every copy finds its home, nothing else is merged."""
        rng = random.Random(5)
        parts = []
        for n in range(25):
            w, h = rng.uniform(100, 400), rng.uniform(80, 300)
            parts.append([*path((0, 0), (w, 0), (w, h * rng.uniform(0.4, 0.9)), (w * rng.uniform(0.3, 0.7), h), (0, h)),
                          *(Circle((w * (0.15 + 0.2 * k), h * rng.uniform(0.1, 0.35)), rng.uniform(2, 0.04 * h)) for k in range(rng.randint(0, 4)))])
        sheets = [[e for n, p in enumerate(parts) for e in moved(p, rng.uniform(0, 360), 1500 * n, 0)] for _ in range(3)]
        sheets.append([e for n, p in enumerate(parts) for e in moved([flipped(e) for e in p], rng.uniform(0, 360), 1500 * n, 0)])
        f = self.find(*sheets)
        self.assertEqual(sorted(len(k.members) for k in f.kinds), [1] * 25 + [3] * 25)
        for n, k in enumerate(f.kinds): self.assertEqual(f.kinds[k.twin].twin, n)

    def test_the_motion_lays_one_on_the_other(self):
        f = self.find(HAND, moved([*HAND[:-1], Circle((250, 41), 15)], 200, 40, -900))
        x = f.near[0]
        corners = np.array([p for e in f.part(x.b).outline.edges for p in (e.start,)])
        for p in x.motion(corners): self.assertLess(min(math.dist(p, q) for q in ((0, 0), (300, 0), (300, 80), (120, 80), (120, 200), (0, 200))), 1e-3)

    def test_bad_limits(self):
        for kw in ({'tol': 0}, {'tol': 3}, {'near': math.inf}):
            with self.assertRaises(ValueError): self.find(HAND, **kw)

    def test_command_line(self):
        files = []
        for n, part in enumerate((HAND, moved([*HAND[:-1], Circle((250, 41), 15)], 90))):
            files.append(os.path.join(self.tmp, f'{n}.dxf')); write_dxf(replace(drawing(*part), source=f'{n}.dxf'), files[-1])
        png = os.path.join(self.tmp, 'same.png')
        with redirect_stdout(io.StringIO()) as out: self.assertEqual(cli([files[0], '--same', files[1], '--json', '--png', png]), 0)
        s = json.loads(out.getvalue())
        self.assertEqual((s['different_parts'], s['nearly_the_same'], s['near'][0]['differences'][0]['code']), (2, 1, 'moved'))
        self.assertGreater(os.path.getsize(png), 1000)
        with redirect_stdout(io.StringIO()) as out: self.assertEqual(cli([files[0], '--same']), 0)
        self.assertIn('one hand only', out.getvalue())


if __name__ == '__main__':
    unittest.main()
