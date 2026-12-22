"""G2 contours: synthetic drawings with known contours and planted defects. No factory file is needed or referenced."""
import io
import json
import math
import os
import random
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

from ezdxf.math import BSpline                                        # noqa: E402
from nestlab.geometry import Arc, Circle, Drawing, Ellipse, Line, Meta, Polyline, Spline, Text, Unsupported, connect      # noqa: E402
from nestlab.geometry.__main__ import main as cli                     # noqa: E402
from nestlab.geometry.curves import directed_segments_of              # noqa: E402
from nestlab.geometry.topology import CODES                           # noqa: E402
from nestlab.geometry.render import MARKERS, render_topology                           # noqa: E402
from test_g1_geometry import Base                                     # noqa: E402

REL = 1e-6                                                            # the acceptance limit for area and length


def drawing(*entities) -> Drawing:
    """A Drawing with the given entities; each gets its own handle, as in a real file."""
    ents = tuple(replace(e, meta=Meta(handle=f'{i + 16:X}')) for i, e in enumerate(entities))
    return Drawing('test', '', 'DXF', 'R2010', '', 'mm', True, 1.0, ents, (), {}, {}, ())


def path(*points, close=True):
    pts = list(points) + ([points[0]] if close else [])
    return [Line(p, q) for p, q in zip(pts, pts[1:])]


def square(x=0.0, y=0.0, a=100.0):
    return path((x, y), (x + a, y), (x + a, y + a), (x, y + a))


def shape(t):
    """Everything that must not depend on the order of the entities in the file."""
    edge = lambda e: (e.segment, e.backwards)
    return ([([edge(e) for e in l.edges], l.area, l.length, l.simple) for l in t.loops], [([edge(e) for e in c.edges], c.length) for c in t.chains],
            [([edge(e) for e in n.edges], n.length) for n in t.networks], [edge(e) for e in t.set_aside],
            [(i.code, i.point, i.size) for i in t.issues], t.largest_snap)


def check(case, t, seeds=(7,), **kw):
    """What must hold for every drawing: each curve is in exactly one place and unchanged, and shuffling the entities gives the identical result."""
    d = t.drawing
    placed = [e.segment for g in (t.loops, t.chains, t.networks) for x in g for e in x.edges] + [e.segment for e in t.set_aside]
    case.assertEqual(sorted(map(repr, placed)), sorted(repr(s) for e in d.entities for s, _ in directed_segments_of(e)))
    for i in t.issues: case.assertIn(i.code, CODES)
    for l in t.loops: case.assertGreaterEqual(l.area, 0.0)
    if t.chains or t.networks: case.assertFalse(t.clean)
    for seed in seeds:
        mixed = list(d.entities)
        random.Random(seed).shuffle(mixed)
        case.assertEqual(shape(connect(replace(d, entities=tuple(mixed)), **kw)), shape(t))


class Topo(Base):
    def go(self, *entities, **kw):
        """Connect and check; also with every line drawn the other way round."""
        d = drawing(*entities)
        t = connect(d, **kw)
        check(self, t, (7, 8, 9), **kw)
        turned = connect(replace(d, entities=tuple(replace(e, start=e.end, end=e.start) if isinstance(e, Line) else e for e in d.entities)), **kw)
        self.assertEqual((turned.issue_counts(), [round(l.area, 6) for l in turned.loops], len(turned.chains), len(turned.networks)),
                         (t.issue_counts(), [round(l.area, 6) for l in t.loops], len(t.chains), len(t.networks)))
        return t

    def points(self, t, code): return [i.point for i in t.issues if i.code == code]

    def rel(self, got, want): self.assertAlmostEqual(got, want, delta=abs(want) * REL)


class Closed(Topo):
    def test_square_in_any_direction(self):
        a, b, c, d = square()
        t = self.go(a, Line(b.end, b.start), c, Line(d.end, d.start))
        self.assertTrue(t.clean)
        self.assertEqual((len(t.loops), t.loops[0].area, t.loops[0].length, t.issues), (1, 10000.0, 400.0, ()))
        self.assertEqual(t.loops[0].bbox, (0.0, 0.0, 100.0, 100.0))
        edges = t.loops[0].edges
        for e, f in zip(edges, edges[1:] + edges[:1]): self.assertEqual(e.end, f.start)

    def test_every_curve_type_has_exact_area_and_length(self):
        r, w = 5.0, 40.0
        slot = [Line((0, 0), (w, 0)), Arc((w, r), r, 270, 90), Line((w, 2 * r), (0, 2 * r)), Arc((0, r), r, 90, 270)]
        slot_area, slot_len = 2 * r * w + math.pi * r * r, 2 * w + math.tau * r
        # one far from the origin, as factory drawings are
        far = [Line((s.start[0] + 3e4, s.start[1] + 9e3), (s.end[0] + 3e4, s.end[1] + 9e3)) if isinstance(s, Line)
               else Arc((s.center[0] + 3e4, s.center[1] + 9e3), s.radius, s.start_angle, s.end_angle) for s in slot]
        rounded = Polyline(((0, 0, 0), (w, 0, 1.0), (w, 2 * r, 0), (0, 2 * r, 1.0)), True)
        bite = Polyline(((0, 0, 0), (30, 0, 0), (30, 30, -1.0), (0, 30, 0)), True)            # half circle cut into the top edge
        for ents, area, n in ((slot, slot_area, slot_len), (far, slot_area, slot_len), ([rounded], slot_area, slot_len),
                              ([bite], 900 - math.pi * 225 / 2, 90 + math.pi * 15), ([Circle((9, 9), 3)], 9 * math.pi, 6 * math.pi),
                              ([Arc((9, 9), 3, 30, 390)], 9 * math.pi, 6 * math.pi)):
            t = self.go(*ents)
            self.assertTrue(t.clean, t.issues)
            self.rel(t.loops[0].area, area); self.rel(t.loops[0].length, n)

    def test_ellipse_and_spline(self):
        t = self.go(Ellipse((500, 500), (30, 40), 0.5, 0.0, math.tau))
        self.rel(t.loops[0].area, math.pi * 50 * 25)
        a, b = 50.0, 25.0                                                                     # perimeter: Gauss-Kummer series
        h, c, s = ((a - b) / (a + b)) ** 2, 1.0, 1.0
        for k in range(1, 40):
            c *= (0.5 - k + 1) / k; s += c * c * h ** k
        self.rel(t.loops[0].length, math.pi * (a + b) * s)
        half = self.go(Ellipse((0, 0), (50, 0), 0.5, 0.0, math.pi), Line((-50, 0), (50, 0)))
        self.assertTrue(half.clean, half.issues)
        self.rel(half.loops[0].area, math.pi * 50 * 25 / 2)
        # the parabola y = x (100 - x) / 100 as a spline, closed by its chord
        s = Spline(2, ((0, 0), (50, 50), (100, 0)), (0, 0, 0, 1, 1, 1), (), (), False, None, None)
        t = self.go(s, Line((100, 0), (0, 0)))
        self.assertTrue(t.clean, t.issues)
        self.rel(t.loops[0].area, 100 ** 3 / 6 / 100)
        self.rel(t.loops[0].length, 100 + 50 * (math.sqrt(2) + math.asinh(1)))

    def test_closed_spline_and_polyline_that_returns_to_its_start(self):
        c = BSpline([(0, 0), (0, 60), (80, 60), (80, 0), (0, 0)], order=4)
        t = self.go(Spline(3, tuple((p.x, p.y) for p in c.control_points), tuple(c.knots()), (), (), True, None, None))
        self.assertEqual((t.clean, len(t.loops)), (True, 1))
        t = self.go(Polyline(((0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 0, 0)), False))
        self.assertEqual((t.clean, t.loops[0].area), (True, 50.0))

    def test_nested_frames_and_text(self):
        t = self.go(*square(0, 0, 100), *square(10, 10, 50), Circle((30, 30), 5), Text((1, 1), 5, 0, 'NOT GEOMETRY'))
        self.assertTrue(t.clean)
        self.assertEqual([round(l.area, 3) for l in t.loops], [10000.0, 2500.0, round(25 * math.pi, 3)])

    def test_two_loops_touching_at_a_side_stay_two(self):
        t = self.go(Polyline(((0, 0, 0), (50, 0, 0), (50, 50, 0), (0, 50, 0)), True), Polyline(((50, 10, 0), (90, 10, 0), (90, 40, 0), (50, 40, 0)), True))
        self.assertEqual((len(t.loops), t.issue_counts()), (2, {'overlap': 1}))
        self.assertAlmostEqual(t.issues[0].size, 30.0)

    def test_nothing_to_connect(self):
        t = self.go()
        self.assertEqual((t.loops, t.chains, t.issues, t.clean), ((), (), (), True))


class Gaps(Topo):
    def with_gap(self, g): return path((0, 0), (100, 0), (100, 100), (0, 100), (0, g), close=False)

    def test_gap_inside_the_tolerance_closes_and_is_listed(self):
        t = self.go(*self.with_gap(0.005))
        self.assertTrue(t.clean)
        self.assertEqual((len(t.loops), t.issue_counts()), (1, {'snapped': 1}))
        self.assertAlmostEqual(t.largest_snap, 0.005)
        self.near(self.points(t, 'snapped')[0], (0.0, 0.0025))
        self.rel(t.loops[0].area, 10000.0)                            # the gap is bridged for the area, not for the length
        self.assertAlmostEqual(t.loops[0].length, 399.995)

    def test_gap_below_the_reporting_threshold_is_not_listed(self):
        t = self.go(*self.with_gap(0.0005))
        self.assertEqual((len(t.loops), t.issues), (1, ()))
        self.assertAlmostEqual(t.largest_snap, 0.0005)

    def test_wider_gap_stays_open(self):
        t = self.go(*self.with_gap(0.5))
        self.assertEqual((len(t.loops), len(t.chains), t.issue_counts(), t.clean), (0, 1, {'open_end': 2}, False))
        self.assertEqual(self.points(t, 'open_end'), [(0.0, 0.0), (0.0, 0.5)])
        self.assertEqual({i.size for i in t.issues}, {0.5})

    def test_tolerance_sweep(self):
        ents = self.with_gap(0.05)
        self.assertEqual([len(connect(drawing(*ents), tol).loops) for tol in (0.001, 0.01, 0.1)], [0, 0, 1])
        for bad in (5.0, 0.11, 0.0, -1.0, math.nan):
            with self.assertRaises(ValueError): connect(drawing(*ents), bad)

    def test_a_row_of_ends_wider_than_the_tolerance_is_flagged(self):
        t = self.go(Line((0, 0), (-50, 0)), Line((0.008, 0), (0.008, 50)), Line((0.016, 0), (50, 0)))
        self.assertEqual(t.issue_counts()['snap_chained'], 1)
        self.assertFalse(t.clean)


class Defects(Topo):
    def test_doubled_edge(self):
        sq = square()
        for copy in (sq[1], Line(sq[1].end, sq[1].start)):
            t = self.go(*sq, copy)
            self.assertEqual((len(t.loops), len(t.set_aside), t.issue_counts(), t.clean), (1, 1, {'duplicate': 1}, False))
            self.assertEqual((t.issues[0].point, t.issues[0].size), ((100.0, 50.0), 100.0))
            self.assertEqual(t.loops[0].area, 10000.0)

    def test_whole_contour_drawn_twice(self):
        poly = Polyline(((0, 0, 0), (100, 0, 0), (100, 100, 0), (0, 100, 0)), True)
        turned = Polyline(((100, 100, 0), (100, 0, 0), (0, 0, 0), (0, 100, 0)), True)
        for pair in ([*square(), *square()], [poly, turned], [*square(), poly], [Circle((0, 0), 5), Circle((0, 0), 5)]):
            t = self.go(*pair)
            self.assertEqual((len(t.loops), set(t.issue_counts())), (1, {'duplicate'}))
            self.assertEqual(len(t.set_aside), len(t.loops[0].edges))

    def test_partial_overlap(self):
        t = self.go(*square(), Line((20, 0), (60, 0)))
        self.assertEqual(t.issue_counts(), {'overlap': 1, 't_junction': 2})
        over = next(i for i in t.issues if i.code == 'overlap')
        self.near(over.point, (40.0, 0.0)); self.assertAlmostEqual(over.size, 40.0)
        self.assertEqual((len(t.loops), len(t.chains)), (1, 1))
        t = self.go(Circle((0, 0), 10), Arc((0, 0), 10, 0, 90))
        self.assertAlmostEqual(next(i for i in t.issues if i.code == 'overlap').size, 5 * math.pi)

    def test_t_junction(self):
        t = self.go(*square(), Line((50, 0), (50, 40)))
        self.assertEqual((len(t.loops), len(t.chains), t.issue_counts()), (1, 1, {'open_end': 1, 't_junction': 1}))
        self.assertEqual((self.points(t, 't_junction'), self.points(t, 'open_end')), ([(50.0, 0.0)], [(50.0, 40.0)]))
        self.assertEqual([len(i.entities) for i in t.issues if i.code == 't_junction'], [2])

    def test_branch_is_delivered_whole(self):
        t = self.go(*square(), Line((0, 0), (100, 100)))
        self.assertEqual((len(t.loops), len(t.networks), t.issue_counts()), (0, 1, {'branch': 2}))
        self.assertEqual(self.points(t, 'branch'), [(0.0, 0.0), (100.0, 100.0)])
        self.assertAlmostEqual(t.networks[0].length, 400 + 100 * math.sqrt(2))

    def test_figure_eight(self):
        t = self.go(*path((0, 0), (100, 100), (100, 0), (0, 100)))
        self.assertEqual((len(t.loops), t.loops[0].simple, t.clean), (1, False, False))
        self.assertEqual(t.issue_counts(), {'self_intersection': 1})
        self.near(self.points(t, 'self_intersection')[0], (50.0, 50.0))

    def test_crossings_of_curves(self):
        cases = [
            # a circle-like polyline cut by its own closing line: line through an arc
            ([Arc((0, 0), 10, 0, 270), Line((0, -10), (0, 20)), Line((0, 20), (30, 20)), Line((30, 20), (10, 0))], [(0.0, 10.0)]),
            # two arcs crossing
            ([Arc((0, 0), 10, 270, 90), Arc((12, 0), 10, 90, 270), Line((0, 10), (12, 10)), Line((0, -10), (12, -10))], [(6.0, -8.0), (6.0, 8.0)]),
            # half an ellipse crossed by a line
            ([Ellipse((0, 0), (50, 0), 0.5, 0.0, math.pi), Line((-50, 0), (0, 50)), Line((0, 50), (0, -20)), Line((0, -20), (50, 0))], [(0.0, 25.0)])]
        for ents, where in cases:
            t = self.go(*ents)
            got = self.points(t, 'self_intersection')
            for w in where: self.assertTrue(any(math.dist(w, g) < 0.01 for g in got), (w, got))
            self.assertFalse(t.loops[0].simple)

    def test_rounded_corners_are_not_crossings(self):
        """Tangent joins, with the noise of a drawing written to 4 decimals."""
        r, a = 3.0, 100.0
        corner = lambda cx, cy, s: Arc((cx, cy), r, s, s + 90)
        ents = [Line((r, 0.0004), (a - r, 0)), corner(a - r, r, 270), Line((a, r), (a, a - r)), corner(a - r, a - r, 0),
                Line((a - r, a), (r, a)), corner(r, a - r, 90), Line((0, a - r), (0, r)), corner(r, r, 180)]
        t = self.go(*ents)
        self.assertTrue(t.clean, t.issues)
        self.assertTrue(t.loops[0].simple)
        self.assertAlmostEqual(t.loops[0].area, a * a - (4 - math.pi) * r * r, delta=0.05)

    def test_sharp_corner_is_not_a_crossing(self):
        self.assertTrue(self.go(*path((0, 0), (100, 0), (100, 1))).clean)

    def test_zero_length(self):
        t = self.go(*square(), Line((100, 100), (100, 100)), Line((50, 50), (50.004, 50)), Polyline(((7, 7, 0), (7, 7, 0)), False))
        self.assertEqual((len(t.loops), len(t.set_aside), t.issue_counts(), t.clean), (1, 2, {'zero_length': 3}, True))
        self.assertIn((7.0, 7.0), self.points(t, 'zero_length'))

    def test_fit_point_spline_is_flagged(self):
        t = self.go(Spline(3, (), (), (), ((0, 0), (50, 30), (100, 0)), False, None, None), Line((0, 0), (100, 0)))
        self.assertEqual((len(t.loops), t.issue_counts(), t.clean), (1, {'curve_interpolated': 1}, False))


class ReviewFindings(Topo):
    """Cases found by the code review of G2; each one was reported clean, crashed or misnamed before."""
    def test_nearly_straight_bulge(self):
        for x, y in ((0, 0), (3000, 900)):
            for b in (1e-3, 1e-5, 1e-7, 1e-8, 1e-9, 1e-12, 1e-16, -1e-9, -1e-6):
                t = self.go(Polyline(((x, y, b), (x + 100, y, 0), (x + 100, y + 100, 0), (x, y + 100, 0)), True))
                self.assertTrue(t.clean, (b, t.issues))
                self.rel(t.loops[0].area, 10000.0 + b * 100 ** 2 / 3); self.rel(t.loops[0].length, 400.0)

    def test_full_turn_written_rounded_up(self):
        for a, b in ((0, 6.28318530717959), (0, 6.28319), (3.14159265358979, 9.42477796076938)):
            t = self.go(Ellipse((0, 0), (500, 0), 0.5, a, b))
            self.assertTrue(t.clean); self.rel(t.loops[0].area, math.pi * 500 * 250)
        t = self.go(Arc((0, 0), 10, 0, 360.0000001))
        self.assertTrue(t.clean); self.rel(t.loops[0].area, math.pi * 100)
        self.assertAlmostEqual(Arc((0, 0), 10, 359.9999999, 1e-7).sweep, 2e-7, delta=1e-9)            # a tiny arc stays tiny

    def test_what_was_not_read_is_not_clean(self):
        d = drawing(*square())
        lost = Unsupported('CIRCLE', 'tilted_plane', 'x', Meta())
        self.assertFalse(connect(replace(d, unsupported=(lost,))).clean)
        self.assertTrue(connect(replace(d, unsupported=(replace(lost, dxftype='DIMENSION', code='not_held'),))).clean)

    def test_same_closed_curve_from_another_start(self):
        circle = Spline(3, (), (), (), tuple((50 * math.cos(math.tau * i / 90), 50 * math.sin(math.tau * i / 90)) for i in range(91)), True, None, None)
        for pair in ((Ellipse((0, 0), (50, 0), 0.5), Ellipse((0, 0), (-50, 0), 0.5)), (Ellipse((0, 0), (0, 50), 1.0), Circle((0, 0), 50)),
                     (Arc((0, 0), 50, 10, 370), Circle((0, 0), 50)), (circle, Circle((0, 0), 50))):
            t = self.go(*pair)
            self.assertEqual((len(t.loops), t.issue_counts()['duplicate']), (1, 1))
        t = self.go(Ellipse((0, 0), (50, 0), 0.5, 0, 2), Ellipse((0, 0), (-50, 0), 0.5, math.pi, math.pi + 2))
        self.assertEqual((len(t.chains), t.issue_counts()['duplicate']), (1, 1))
        self.assertTrue(self.go(Circle((0, 0), 50), Circle((0, 0), 49.95), Ellipse((0, 0), (50, 0), 0.99)).clean)

    def test_t_junction_over_the_whole_tolerance(self):
        for y in (0.003, 0.007, 0.0099, -0.0099):
            t = self.go(*square(), Line((50, y), (50, 40)))
            self.assertEqual(t.issue_counts(), {'open_end': 1, 't_junction': 1}, y)
        self.assertEqual(self.go(*square(), Line((50, 0.011), (50, 40))).issue_counts(), {'open_end': 2})

    def test_touch_on_a_large_ellipse(self):
        half = Ellipse((0, 0), (1000, 0), 0.5, 0.0, math.pi)
        p = half.point(math.pi / 2 + math.pi / 384)
        t = self.go(half, Line((-1000, 0), p), Line(p, (0, -20)), Line((0, -20), (1000, 0)))
        self.assertFalse(t.loops[0].simple)
        self.assertLess(min(math.dist(p, q) for q in self.points(t, 'self_intersection')), 0.02)
        e = Ellipse((0, 0), (200, 0), 0.9)
        t = self.go(e, Line(e.point(1.2345), (500, 500)))
        self.assertEqual(t.issue_counts(), {'open_end': 1, 't_junction': 1})

    def test_senseless_spline_is_reported_and_the_rest_goes_on(self):
        for bad in (Spline(3, ((0, 0), (1, 1))), Spline(3, (), (), (), ((5, 5), (5, 5))), Spline(3, ((0, 0), (1, 1), (2, 0), (3, 1)), (0, 1))):
            t = self.go(*square(), bad)
            self.assertEqual((len(t.loops), len(t.set_aside), t.issue_counts(), t.clean), (1, 1, {'bad_curve': 1}, False))
            render_topology(t, os.path.join(self.tmp, 'bad.png'))
        t = self.go(Spline(3, (), (), (), ((0, 0), (0, 0), (50, 30), (100, 0))))                     # a repeated fit point is harmless
        self.assertEqual((len(t.chains), t.issue_counts()), (1, {'curve_interpolated': 1, 'open_end': 2}))

    def test_closed_fit_point_spline_closes(self):
        t = self.go(Spline(3, (), (), (), ((0, 0), (50, 50), (100, 0), (50, -50)), True))
        self.assertEqual((len(t.loops), t.issue_counts()), (1, {'curve_interpolated': 1}))

    def test_short_shared_stretch(self):
        t = self.go(*square(), *path((100, 99.91), (150, 99.91), (150, 150), (100, 150)))
        self.assertEqual(t.issue_counts(), {'overlap': 1})
        self.assertAlmostEqual(t.issues[0].size, 0.09)

    def test_command_line_says_what_was_not_read_and_takes_any_file_name(self):
        def build(doc, msp):
            msp.add_circle((0, 0), 5)
            msp.add_circle((50, 0), 5, dxfattribs={'extrusion': (1, 0, 1)})
        dxf, png = self.make(build, 'p$x_{$.dxf', units=0), os.path.join(self.tmp, 'q.png')
        out = io.StringIO()
        with redirect_stdout(out): self.assertEqual(cli([dxf, '--contours', '--json', '--png', png]), 0)
        s = json.loads(out.getvalue())
        self.assertEqual((s['clean'], s['not_read'], s['unsupported']), (False, 1, {'CIRCLE (tilted_plane)': 1}))
        self.assertTrue(any(w.startswith('unit_assumed') for w in s['warnings']))
        self.assertTrue(os.path.exists(png))


class Contracts(Topo):
    """What the next capability (G3) relies on."""
    def test_box_of_a_contour_is_the_box_of_the_curve(self):
        t = self.go(Spline(2, ((0, 0), (50, 50), (100, 0)), (0, 0, 0, 1, 1, 1)), Line((100, 0), (0, 0)))
        self.near(t.loops[0].bbox, (0, 0, 100, 25), 1e-3)

    def test_t_junction_names_the_ending_curve_first(self):
        stub = Line((50, 0), (50, 40))
        for ents in ((stub, *square()), (*square(), stub)):
            t = connect(drawing(*ents))
            i = next(i for i in t.issues if i.code == 't_junction')
            self.assertEqual((t.drawing.entities[i.entities[0]].start, i.blocks), (stub.start, True))

    def test_a_chain_of_two_that_touches_its_own_start(self):
        t = self.go(Line((0, 0), (100, 0)), Polyline(((100, 0, 0), (50, 50, 0), (0, 0.005, 0), (-50, 20, 0)), False))
        self.assertIn('self_intersection', t.issue_counts())


class CommandLine(Topo):
    def test_contours(self):
        def build(doc, msp):
            for l in square(): msp.add_line(l.start, l.end)
            msp.add_line((50, 0), (50, 40))
        dxf, png = self.make(build), os.path.join(self.tmp, 'c.png')
        out = io.StringIO()
        with redirect_stdout(out): self.assertEqual(cli([dxf, '--contours', '--json', '--png', png]), 0)
        s = json.loads(out.getvalue())
        self.assertEqual((s['closed_contours'], s['open_chains'], s['clean'], s['issue_counts']), (1, 1, False, {'open_end': 1, 't_junction': 1}))
        self.assertTrue(all(i['handles'] for i in s['issues']))
        self.assertGreater(os.path.getsize(png), 10_000)
        out = io.StringIO()
        with redirect_stdout(out): self.assertEqual(cli([dxf, '--contours']), 0)
        self.assertIn('t_junction', out.getvalue())
        err = io.StringIO()
        with redirect_stderr(err): self.assertEqual(cli([dxf, '--contours', '--snap', '5']), 2)
        self.assertIn('0.1', err.getvalue())

    def test_every_code_has_a_marker(self):
        self.assertEqual(set(MARKERS), set(CODES))


if __name__ == '__main__':
    unittest.main()
