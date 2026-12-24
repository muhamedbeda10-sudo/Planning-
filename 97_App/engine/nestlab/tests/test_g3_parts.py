"""G3 parts: synthetic drawings with a known number of parts and holes. No factory file is needed or referenced."""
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

from nestlab.geometry import Arc, Circle, Ellipse, Line, Meta, Polyline, Spline, Text, connect, recognise      # noqa: E402
from nestlab.geometry.__main__ import main as cli                     # noqa: E402
from nestlab.geometry.curves import directed_segments_of, length      # noqa: E402
from nestlab.geometry.parts import FINDINGS                           # noqa: E402
from nestlab.geometry.render import render_parts                      # noqa: E402
from test_g1_geometry import Base                                     # noqa: E402
from test_g2_topology import drawing, path, square                    # noqa: E402


def box(x, y, w, h): return path((x, y), (x + w, y), (x + w, y + h), (x, y + h))


def contours(r):
    """Every contour of the result, each once."""
    return [l for p in (*r.parts, *r.small) for l in p.loops()] + list(r.frames)


def result(r):
    """Everything that must not depend on the order of the entities, on layers or on handles."""
    bare = lambda s: replace(s, meta=Meta())
    loop = lambda l: ([(bare(e.segment), e.backwards) for e in l.edges], l.area, l.length)
    part = lambda p: (loop(p.outline), [loop(h) for h in p.holes], [part(i) for i in p.islands], p.findings)
    return ([part(p) for p in r.parts], [loop(l) for l in r.frames], [part(p) for p in r.small],
            [(m.kind, bare(m.edge.segment)) for m in r.marks], r.findings)


def check(case, r, seeds=(7,), **kw):
    """What must hold for every drawing: nothing is lost, every guess is named, order and layer names change nothing."""
    t, entities = r.topology, r.topology.drawing.entities
    placed = {e.entity for l in contours(r) for e in l.edges} | {m.edge.entity for m in r.marks} | {e.entity for e in t.set_aside}
    case.assertEqual(placed, {i for i, e in enumerate(entities) if directed_segments_of(e)})
    # the drawn length is all there: contours (an edge between two of them counts once) + marks
    seen = {}
    for l in contours(r):
        for e in l.edges: seen[repr(replace(e.segment, meta=Meta())), e.entity] = length(e.segment)
    total = math.fsum(length(e.segment) for g in (t.loops, t.chains, t.networks) for x in g for e in x.edges)
    marked = math.fsum(length(m.edge.segment) for m in r.marks)
    shared = len(r.frames) > 1 or any(f.code == 'shared_edge' for f in r.findings)          # such an edge counts once per contour
    if not shared: case.assertAlmostEqual(math.fsum(seen.values()) + marked, total, delta=0.1 + total * 1e-6)
    else: case.assertGreaterEqual(math.fsum(seen.values()) + marked, total - 0.1 - total * 1e-6)
    for f in r.findings: case.assertIn(f.code, FINDINGS)
    for n, p in enumerate(r.parts): case.assertEqual(set(p.findings), {f.code for f in r.findings if f.part == n})
    for l in contours(r): case.assertGreater(l.area, 0.0)
    case.assertEqual(r.certain, not r.findings and not t.not_read)
    names = ['ALL_AXES', 'FRAME', 'TEXT', 'DEFPOINTS', '0']
    for seed in seeds:
        rng = random.Random(seed)
        mixed = [replace(e, meta=replace(e.meta, layer=rng.choice(names))) for e in entities]
        rng.shuffle(mixed)
        case.assertEqual(result(recognise(connect(replace(t.drawing, entities=tuple(mixed)), t.snap_tol), **kw)), result(r))


class Parts(Base):
    def go(self, *entities, dashed=(), **kw):
        """Recognise and check. dashed: positions of the entities drawn with the linetype DASHED."""
        d = drawing(*entities)
        d = replace(d, entities=tuple(replace(e, meta=replace(e.meta, linetype='DASHED')) if i in dashed else e for i, e in enumerate(d.entities)))
        r = recognise(connect(d), **kw)
        check(self, r, (7, 8, 9), **kw)
        return r

    def holes(self, r): return [len(p.holes) for p in r.parts]


class PartsAndHoles(Parts):
    def test_plate_with_holes(self):
        r = self.go(*square(), Circle((20, 20), 5), Circle((80, 80), 5), *box(40, 40, 20, 10))
        self.assertEqual(self.holes(r), [3])
        self.assertTrue(r.certain)
        self.assertAlmostEqual(r.parts[0].net_area, 10000 - 50 * math.pi - 200, places=6)

    def test_every_curve_type_can_be_an_outline_or_a_hole(self):
        spline = Spline(3, ((20, 20), (30, 20), (30, 30), (20, 30), (20, 20)), (0, 0, 0, 0, 1, 2, 2, 2, 2), (), (), True)
        r = self.go(Circle((0, 0), 200), Ellipse((-50, 0), (30, 0), 0.5, 0, math.tau), Polyline(((60, 0, 1.0), (80, 0, 1.0)), True), spline)
        self.assertEqual(self.holes(r), [3])

    def test_two_parts_side_by_side(self):
        r = self.go(*square(), Circle((50, 50), 5), *square(200, 0, 50))
        self.assertEqual(self.holes(r), [1, 0])                       # largest first
        self.assertTrue(r.certain)

    def test_hole_on_a_layer_named_like_an_axis_layer(self):
        d = drawing(*square(), Circle((50, 50), 5))
        d = replace(d, entities=tuple(replace(e, meta=replace(e.meta, layer='ALL_AXES')) if isinstance(e, Circle) else e for e in d.entities))
        self.assertEqual(self.holes(recognise(connect(d))), [1])

    def test_island_is_reported_and_not_a_part(self):
        r = self.go(*square(), Circle((50, 50), 30), Circle((50, 50), 10))
        self.assertEqual((len(r.parts), self.holes(r), len(r.parts[0].islands)), (1, [1], 1))
        self.assertIn('island', r.parts[0].findings)
        self.assertAlmostEqual(r.parts[0].net_area, 10000 - 900 * math.pi, places=6)      # the island is not added back

    def test_island_with_its_own_hole(self):
        r = self.go(*square(0, 0, 400), Circle((200, 200), 150), Circle((200, 200), 100), Circle((200, 200), 50))
        self.assertEqual([len(i.holes) for i in r.parts[0].islands], [1])

    def test_same_drawing_twice_is_two_outlines_not_a_quantity(self):
        self.assertEqual(len(self.go(*square(), *square(500)).parts), 2)

    def test_small_outline_alone_is_listed(self):
        r = self.go(*square(), Circle((300, 0), 2))
        self.assertEqual((len(r.parts), len(r.small), r.finding_counts()), (1, 1, {'small': 1}))
        self.assertEqual(len(self.go(*square(), Circle((300, 0), 2), min_part_area=1).parts), 2)

    def test_curves_that_touch_in_one_point(self):
        """The areas between them are thinner than the tolerance: too small for a part, and no reason to stop."""
        r = recognise(connect(drawing(Ellipse((140.0, 100.0), (40.0, 0.0), 0.5, 1.0, 2.0), Arc((140.0, 80.0), 40.0, 0.0, 271.0), Line((20.0, 120.0), (160.0, 120.0)))))
        self.assertFalse(r.parts)
        self.assertFalse(r.certain)

    def test_smallest_area_must_be_a_number(self):
        for bad in (math.nan, math.inf, -1.0):
            with self.subTest(bad), self.assertRaises(ValueError): recognise(connect(drawing(*square())), min_part_area=bad)

    def test_hole_that_touches_the_outline_from_inside(self):
        r = self.go(*square(), Circle((50, 5), 5))
        self.assertEqual(self.holes(r), [1])

    def test_far_from_the_origin(self):
        r = self.go(*square(2e6, 2e6), Circle((2e6 + 50, 2e6 + 50), 5))
        self.assertEqual(self.holes(r), [1])

    def test_nothing_drawn(self):
        r = self.go(Text((0, 0), 5, 0, 'only text'))
        self.assertEqual((r.parts, r.marks, r.certain), ((), (), True))


class CompletedOutlines(Parts):
    def one(self, *entities, area=10000.0, codes, **kw):
        r = self.go(*entities, **kw)
        self.assertEqual(len(r.parts), 1)
        self.assertAlmostEqual(r.parts[0].outline.area, area, places=6)
        self.assertEqual(set(r.parts[0].findings), set(codes))
        return r

    def test_long_edge_over_its_own_pieces(self):
        r = self.one(Line((0, 0), (100, 0)), Line((0, 0), (40, 0)), Line((40, 0), (100, 0)), *square()[1:], codes=['completed'])
        self.assertEqual({m.kind for m in r.marks}, {'repeated'})
        self.assertAlmostEqual(sum(length(m.edge.segment) for m in r.marks), 100)

    def test_sides_run_past_the_corner(self):
        r = self.one(Line((0, 0), (100, 0)), Line((100, -0.1), (100, 100)), Line((100, 100), (0, 100)), Line((0, 100), (0, -0.1)),
                     Circle((50, 50), 5), codes=['completed', 'trimmed'])
        self.assertEqual(self.holes(r), [1])
        self.assertEqual([round(f.size, 6) for f in r.findings if f.code == 'trimmed'], [0.1, 0.1])

    def test_gap_is_never_closed(self):
        r = self.go(Line((0, 0), (100, 0)), Line((100, 0), (100, 100)), Line((100, 100), (0, 100)), Line((0, 100), (0, 0.1)))
        self.assertEqual((len(r.parts), r.finding_counts()), (0, {'open_line': 4}))

    def test_exact_curves_survive_the_cut(self):
        # a half disc: the arc runs past the base line on both sides
        r = self.go(Arc((0, 0), 50, 350, 190), Line((-60, 0), (60, 0)))
        self.assertAlmostEqual(r.parts[0].outline.area, math.pi * 1250, places=6)
        self.assertEqual(sorted(e.segment.kind for e in r.parts[0].outline.edges), ['ARC', 'LINE'])

    def test_ellipse_is_cut_exactly(self):
        r = self.go(Ellipse((0, 0), (50, 0), 0.5, -0.2, math.pi + 0.2), Line((-60, 0), (60, 0)))
        self.assertAlmostEqual(r.parts[0].outline.area, math.pi * 625, delta=1e-3)

    def test_spline_met_on_its_side_is_reported(self):
        spline = Spline(3, ((0, 0), (30, 40), (70, -40), (100, 0)), (0, 0, 0, 0, 1, 1, 1, 1), (), (), False)
        r = self.go(spline, Line((50, -80), (50, 80)), Line((0, 0), (0, 80)), Line((0, 80), (50, 80)))
        self.assertIn('not_cut', r.finding_counts())

    def test_hole_completed_inside_a_closed_plate_that_another_line_touches(self):
        # the stray line touches the plate, the hole needs completing: both in one drawing must not hide the hole
        hole = [Line((40, 40), (60, 40)), Line((60, 39.9), (60, 60)), Line((60, 60), (40, 60)), Line((40, 60), (40, 39.9))]
        r = self.go(*square(), Line((0, 50), (-30, 50)), *hole)
        self.assertEqual(self.holes(r), [1])

    def test_line_across_a_closed_plate(self):
        r = self.one(*square(), Line((0, 30), (100, 30)), codes=['divided', 'open_line'])
        self.assertEqual([m.kind for m in r.marks], ['line'])

    def test_lines_across_that_meet_are_listed_once(self):
        r = self.one(*square(), Line((0, 50), (100, 50)), Line((40, 0), (40, 50)), codes=['divided', 'open_line'])
        self.assertEqual([(m.kind, length(m.edge.segment)) for m in r.marks], [('line', 100), ('line', 50)])

    def test_line_that_ends_inside(self):
        self.one(*square(), Line((0, 30), (50, 30)), codes=['open_line'])

    def test_speck_at_a_corner(self):
        plate = path((0, 0), (100, 0), (100, 100.01), (100.01, 100), (0, 100))
        self.assertEqual(self.holes(self.go(*plate, Circle((50, 50), 5))), [1])
        self.assertIn('crossing', self.go(*plate, Circle((100, 100), 10)).finding_counts())

    def test_long_open_chain(self):
        r = recognise(connect(drawing(*(Line((i, i % 7), (i + 1, (i + 1) % 7)) for i in range(5000)))))
        self.assertEqual((len(r.parts), len(r.marks)), (0, 5000))

    def test_curve_that_could_not_be_read_makes_the_part_uncertain(self):
        broken = Spline(3, ((40, 40), (60, 40), (60, 60), (40, 60)), (0, 0, 0, 0, 0, 0, 0, 0), (), (), False)
        r = self.go(*square(), broken)
        self.assertEqual(r.topology.issue_counts(), {'bad_curve': 1})
        self.assertEqual(r.parts[0].findings, ('bad_curve',))

    def test_line_drawn_over_a_closed_outline(self):
        r = self.one(*square(), Line((20, 0), (60, 0)), codes=[])
        self.assertEqual([m.kind for m in r.marks], ['repeated'])


class SharedEdges(Parts):
    def test_two_parts_with_one_cut_between_them(self):
        r = self.go(*path((0, 0), (100, 0), (200, 0), (200, 100), (100, 100), (0, 100)), Line((100, 0), (100, 100)))
        # the outer outline is closed by itself or not depending on G2: either way it must be said that it may be two
        self.assertFalse(r.certain)
        self.assertTrue({'shared_edge', 'divided'} & set(r.finding_counts()))

    def test_edge_drawn_twice_between_two_parts(self):
        r = self.go(*square(), *square(100))
        self.assertEqual(len(r.parts), 2)
        for p in r.parts: self.assertIn('shared_edge', p.findings)

    def test_edges_that_overlap_partly(self):
        r = self.go(*square(), *square(100, 30))
        self.assertEqual(len(r.parts), 2)
        for p in r.parts: self.assertIn('shared_edge', p.findings)

    def test_touching_at_one_corner(self):
        r = self.go(*square(), *square(100, 100))
        self.assertEqual(len(r.parts), 2)
        self.assertNotIn('shared_edge', r.finding_counts())

    def test_grid_of_four(self):
        lines = [Line((0, v), (200, v)) for v in (0, 100, 200)] + [Line((v, 0), (v, 200)) for v in (0, 100, 200)]
        r = self.go(*lines)                                          # the outer square is closed by itself: one part with lines across
        self.assertEqual(([round(p.outline.area, 6) for p in r.parts], r.parts[0].findings), ([40000.0], ('divided', 'open_line')))
        r = self.go(*(Line(l.start if k else m, m if k else l.end) for l in lines for m in [((l.start[0] + l.end[0]) / 2, (l.start[1] + l.end[1]) / 2)]
                      for k in (0, 1)))                              # the same picture in pieces: four parts with shared edges
        self.assertEqual([round(p.outline.area, 6) for p in r.parts], [10000.0] * 4)
        for p in r.parts: self.assertEqual(p.findings, ('completed', 'shared_edge'))

    def test_overlapping_outlines_cross(self):
        r = self.go(Circle((0, 0), 50), Circle((60, 0), 40))
        self.assertEqual((len(r.parts), r.finding_counts()), (2, {'crossing': 2}))
        r = self.go(Circle((0, 0), 50), Circle((60, 0), 50))          # the same size: neither can be the outer one
        self.assertEqual((len(r.parts), r.finding_counts()), (2, {'crossing': 2}))

    def test_the_same_outline_drawn_in_two_ways_is_not_certain(self):
        r = self.go(Circle((0, 0), 50), Arc((0, 0), 50, 30, 200), Arc((0, 0), 50, 200, 390))
        self.assertFalse(any(p.certain for p in r.parts))


class Frames(Parts):
    PLATE = (*box(100, 100, 200, 100), Circle((150, 150), 10))

    def test_part_inside_a_frame(self):
        inside = (*box(0, 0, 1000, 800), *self.PLATE)
        r = self.go(*inside)
        self.assertEqual(r.parts[0].findings, ('island', 'possible_frame'))
        r = self.go(*inside, frames='all')
        self.assertEqual((self.holes(r), len(r.frames), r.finding_counts()), ([1], 1, {'frame': 1}))

    TABLE = (Line((0, 0), (1000, 0)), Line((0, 500), (1000, 500)), Line((0, 0), (0, 500)), Line((500, 0), (500, 500)), Line((1000, 0), (1000, 500)))

    def test_labelled_table(self):
        table = (*self.TABLE, Text((50, 450), 20, 0, 'heading'), *self.PLATE, *box(700, 100, 50, 50), Circle((725, 125), 5))
        r = self.go(*table)
        self.assertEqual((self.holes(r), len(r.frames)), ([1, 1], 1))
        in_pieces = (Line((0, 0), (500, 0)), Line((500, 0), (1000, 0)), Line((0, 500), (500, 500)), Line((500, 500), (1000, 500)), *table[2:])
        self.assertEqual((self.holes(self.go(*in_pieces)), len(self.go(*in_pieces).frames)), ([1, 1], 2))
        self.assertTrue(all(p.certain for p in r.parts))
        self.assertEqual(self.go(*table, frames='off').frames, ())

    def test_table_without_a_heading_is_not_taken_as_one(self):
        r = self.go(*self.TABLE, *self.PLATE)
        self.assertEqual((len(r.frames), r.certain), (0, False))

    def test_plate_with_a_bend_line_and_letters_is_not_a_table(self):
        ring = (Circle((200, 200), 40), Circle((200, 200), 20))
        r = self.go(*box(0, 0, 1000, 500), Line((0, 400), (1000, 400)), Text((600, 100), 20, 0, 'note'), *ring)
        self.assertEqual((len(r.parts), len(r.frames)), (1, 0))
        self.assertIn('divided', r.parts[0].findings)

    def test_unknown_mode(self):
        with self.assertRaises(ValueError): self.go(*square(), frames='maybe')


class Marks(Parts):
    BOLTS = tuple(Circle((200 + 70 * math.cos(math.radians(a)), 200 + 70 * math.sin(math.radians(a))), 5) for a in range(0, 360, 60))

    def test_pitch_circle_is_a_mark(self):
        r = self.go(*square(0, 0, 400), Circle((200, 200), 70), Circle((200, 200), 40), *self.BOLTS)
        self.assertEqual((self.holes(r), len(r.parts[0].islands)), ([7], 0))
        self.assertEqual([m.kind for m in r.marks], ['pitch_circle'])
        self.assertEqual(r.parts[0].findings, ('pitch_circle',))

    def test_two_holes_do_not_make_a_pitch_circle(self):
        r = self.go(*square(0, 0, 400), Circle((200, 200), 70), *self.BOLTS[:2])
        self.assertEqual((r.marks, set(r.parts[0].findings)), ((), {'crossing'}))

    def test_disc_with_holes_on_its_rim_stays_a_part(self):
        r = self.go(Circle((200, 200), 70), *self.BOLTS)
        self.assertEqual((r.marks, round(r.parts[0].outline.area)), ((), round(4900 * math.pi)))
        self.assertIn('crossing', r.parts[0].findings)

    def test_dashed_closed_contour_is_kept_and_named(self):
        r = self.go(*square(), Circle((50, 50), 5), dashed=(4,))
        self.assertEqual((self.holes(r), r.parts[0].findings), ([1], ('dashed',)))

    def test_linetypes_are_a_setting(self):
        self.assertTrue(self.go(*square(), Circle((50, 50), 5), dashed=(4,), mark_linetypes=frozenset({'CENTER'})).certain)
        self.assertFalse(self.go(*square(), Circle((50, 50), 5), dashed=(4,), mark_linetypes=frozenset({'Dashed'})).certain)

    def test_dashed_line_across_does_not_divide(self):
        r = self.go(*square(), Line((-10, 50), (110, 50)), dashed=(4,))
        self.assertEqual(([m.kind for m in r.marks], r.parts[0].findings), (['dashed'], ('dashed',)))


class PictureAndCommandLine(Parts):
    def test_command_line(self):
        def fill(doc, m):
            m.add_lwpolyline([(0, 0), (100, 0), (100, 100), (0, 100)], close=True)
            m.add_circle((50, 50), 5); m.add_line((0, 30), (100, 30))
        f, png = self.make(fill), os.path.join(self.tmp, 'parts.png')
        out = io.StringIO()
        with redirect_stdout(out): self.assertEqual(cli([f, '--parts', '--json', '--png', png]), 0)
        s = json.loads(out.getvalue())
        self.assertEqual((s['outlines_drawn'], s['holes'], s['certain'], s['parts'][0]['findings']), (1, 1, False, ['divided', 'open_line']))
        self.assertGreater(os.path.getsize(png), 10000)
        with redirect_stdout(io.StringIO()) as text: self.assertEqual(cli([f, '--parts']), 0)
        self.assertIn('open_line', text.getvalue())
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit): cli([f, '--parts', '--contours'])

    def test_picture_of_every_group(self):
        r = self.go(*Frames.TABLE, Text((50, 450), 20, 0, 'a $ b'), *Frames.PLATE, Circle((600, 100), 2), *square(700, 100), Circle((750, 150), 30),
                    Circle((750, 150), 10), Line((700, 120), (800, 120)))
        png = os.path.join(self.tmp, 'all.png')
        self.assertEqual(render_parts(r, png), png)


if __name__ == '__main__':
    unittest.main()
