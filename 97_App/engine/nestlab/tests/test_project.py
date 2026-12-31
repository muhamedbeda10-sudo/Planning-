"""A project's combined drawing (docs/tasks/README.md, T014). Synthetic drawings only."""
import contextlib
import io
import json
import os
import random
import sys
from dataclasses import replace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

from nestlab.geometry import Circle, Line, read_project, write_dxf                     # noqa: E402
from nestlab.geometry.__main__ import main as cli                     # noqa: E402
from nestlab.geometry.project import as_data                          # noqa: E402
from test_g1_geometry import Base                                     # noqa: E402
from test_g2_topology import drawing, path                            # noqa: E402
from test_g3_parts import box                                         # noqa: E402
from test_g7_grouping import plate, text                              # noqa: E402

COLUMNS = [e for k, w in enumerate((200, 210, 220)) for n in range(4) for e in plate(k * 1000, -150 * n, w)]
HEADS = [text('3mm', 50, 160), text('5M', 1050, 160), text('S.S', 2050, 160)]


def view(x, y, n=300):
    """a picture: lines that cross each other and end anywhere"""
    r = random.Random(1); p = lambda: (x + 800 * r.random(), y + 800 * r.random())
    return [Line(p(), p()) for _ in range(n)]


def gapped(gap, x=0, y=0): return [Line((x, y), (x + 200, y)), Line((x + 200, y), (x + 200, y + 100)), Line((x + 200, y + 100), (x, y + 100)), Line((x, y + 100), (x, y + gap))]


class Project(Base):
    def go(self, *entities, source='t.dxf'): return read_project(replace(drawing(*entities), source=source, sha256='x'))

    def said(self, x): return sorted(str(p.stock) for p in x.parts)

    def test_a_line_over_two_parts(self):
        """each part that a line lies on is asked about"""
        x = self.go(*box(0, 0, 200, 100), *box(210, 0, 200, 100), Line((50, 50), (350, 50)), text('5mm', 50, 160)); marks = [k for k in x.left_out if k.kind == 'mark']
        self.assertEqual({k.on for k in marks}, {p.key for p in x.parts}); self.assertEqual([p.solid for p in x.parts], [False, False])

    def test_a_line_in_an_outline_that_a_gap_opened(self):
        x = self.go(*gapped(0.3), Line((50, 50), (150, 50)), text('5mm', 50, 160)); g, = x.gaps; self.assertEqual({k.on for k in x.left_out if k.kind == 'mark'}, {p.key for p in g.parts})

    def test_a_mark_of_very_short_lines(self):
        for step in (0.4, 0.6):
            x = self.go(*plate(0, 0), *(Line((50 + step * i, 50 + 0.05 * (i % 2)), (50 + step * (i + 1), 50 + 0.05 * ((i + 1) % 2))) for i in range(100)), text('5mm', 50, 160)); self.assertEqual([(k.kind, len(k.lines)) for k in x.left_out], [('mark', 100)])

    def test_a_hole_drawn_twice(self):
        x = self.go(*box(0, 0, 200, 100), Circle((50, 50), 8), Circle((50, 50), 8), text('5mm', 50, 160)); self.assertEqual(([k for k in x.left_out if k.kind == 'mark'], len(x.parts)), ([], 1))

    def test_column_heading(self):
        x = self.go(*COLUMNS, *HEADS)
        self.assertEqual(self.said(x), ['3mm MS'] * 4 + ['5mm MS'] * 4 + ['SS'] * 4)           # no material: MS; a material with no thickness says so
        self.assertEqual((x.gaps, x.left_out), ((), ()))
        self.assertEqual([round(p.checked.measures.box.length) for p in x.parts], [200] * 4 + [210] * 4 + [220] * 4)     # by column, then from the top
        self.assertEqual(len({p.key for p in x.parts}), 12)

    def test_headings_differ(self):
        """a part under one heading, close to the heading of another list below it"""
        x = self.go(*plate(0, 0), text('8mm', 50, 1500), *plate(700, 0, 210), text('3mm', 260, 30))
        p, = [p for p in x.parts if p.box[0] == 0]
        self.assertEqual((p.stock, str(p.column), str(p.nearest)), (None, '8mm MS', '3mm MS'))

    def test_no_heading(self):
        p, = self.go(*plate(0, 0)).parts; self.assertEqual((p.stock, p.column, p.nearest), (None, None, None))

    def test_picture_left_out(self):
        x = self.go(*COLUMNS, *HEADS, *view(5000, 0)); one, = x.left_out
        self.assertEqual((len(x.parts), one.kind, len(one.lines)), (12, 'picture', 300))

    def test_a_part_taken_for_a_picture_can_be_taken_back(self):
        marks = [Line((5010 + 3 * k, 20), (5010 + 3 * k, 60)) for k in range(60)] + [Line((5000, 30), (5195, 30))]
        x = self.go(*COLUMNS, *HEADS, *box(5000, 0, 200, 100), *marks); one, = x.left_out
        self.assertEqual((one.kind, [round(p.checked.measures.box.length) for p in one.parts]), ('picture', [200]))

    def test_frame_left_out(self):
        x = self.go(*COLUMNS, *HEADS, *box(-300, -900, 3400, 1500), *box(-400, -1000, 3600, 1700))
        self.assertEqual([p.kind for p in x.left_out], ['frame', 'frame']); self.assertEqual(self.said(x), ['3mm MS'] * 4 + ['5mm MS'] * 4 + ['SS'] * 4)
        self.assertTrue(all(len(f.without) == 12 for f in x.left_out if f.parts))

    def test_a_plate_larger_than_every_sheet(self):
        """asked about, and its holes are no parts; with a text in it the same outline is a frame"""
        big = [*box(0, 0, 2012, 2035), *(Circle((x, y), 46) for x in (100, 1900) for y in (100, 1900)), *plate(2500, 0), text('6mm', 50, 2100)]
        x = self.go(*big); one, = x.left_out; self.assertEqual((one.kind, one.why, len(one.parts[0].checked.part.holes), len(x.parts)), ('defect', 'oversize', 4, 1))
        self.assertEqual([l.kind for l in self.go(*big, text('A', 500, 500)).left_out], ['frame']); x = self.go(*box(0, 0, 2500, 2000), *box(100, 100, 200, 100), *box(500, 100, 200, 100), text('6mm', 50, 2100)); self.assertEqual(([l.kind for l in x.left_out], len(x.parts)), (['frame'], 2))

    def test_faces_of_a_view(self):
        """three outlines that touch, and what stands among them; two that touch are parts"""
        x = self.go(*plate(0, 0), *box(5000, 0, 100, 100), *box(5100.5, 0, 100, 100), *box(5000, 100.5, 40, 100), *box(5060, 110, 20, 20), text('5mm', 50, 160)); one, = x.left_out
        self.assertEqual((one.kind, len(one.parts), len(x.parts)), ('faces', 4, 1)); self.assertEqual(len(self.go(*box(0, 0, 100, 100), *box(100.5, 0, 100, 100), text('5mm', 50, 160)).parts), 2)

    def test_far_from_every_heading(self):
        """a group whose own heading was forgotten: 1.9 m of nothing before it. A column that goes on by itself is near"""
        x = self.go(*(e for n in range(5) for e in plate(0, -900 * n)), text('10mm', 50, 160), *plate(3000, 0), *plate(3000, -150)); self.assertEqual([p.far for p in x.parts], [False] * 5 + [True] * 2)

    def test_far_also_when_taken_back(self):
        x = self.go(*plate(0, 0), *gapped(0.3, 8000, 0), *gapped(0.3, 0, -300), text('5mm', 50, 160)); self.assertEqual(sorted((g.box[0] > 4000, g.parts[0].far) for g in x.gaps), [(False, False), (True, True)])

    def test_one_line_drawn_twice(self):
        x = self.go(*plate(0, 0), Line((0, 500), (250, 500)), Line((250, 500), (0, 500)), text('5mm', 50, 160)); self.assertEqual((len(x.parts), [l.parts for l in x.left_out]), (1, [()] * len(x.left_out)))

    def test_gap_closed_on_a_press_only(self):
        for gap, can in ((0.3, True), (0.5, True), (0.8, False), (20, False)):
            x = self.go(*COLUMNS, *HEADS, *gapped(gap, 0, -600), Circle((50, -550), 8)); g, = x.gaps
            self.assertEqual((len(x.parts), round(g.size, 3), g.closable), (12, gap, can)); self.assertEqual(sorted((round(g.a[1], 1), round(g.b[1], 1))), [-600, -600 + gap])
            if can:
                p, = g.parts; self.assertEqual((str(p.stock), len(p.checked.part.holes), round(p.checked.measures.outer_area)), ('3mm MS', 1, 20000))

    def test_a_hole_with_a_gap(self):
        x = self.go(*box(0, 0, 500, 300), *gapped(0.2, 100, 100), text('5mm', 100, 350)); g, = x.gaps; whole, = g.parts
        self.assertEqual((g.without, len(whole.checked.part.holes), len(x.parts[0].checked.part.holes)), ((x.parts[0].key,), 1, 0))

    def test_solid(self):
        x = self.go(*box(0, 0, 400, 100), *plate(0, 200), *path((0, 400), (400, 400), (400, 480), (380, 500), (0, 500)), text('5mm', 50, 600))
        self.assertEqual(sorted((p.box[1], p.solid) for p in x.parts), [(0, True), (200, False), (400, False)])

    def test_solid_by_how_deep(self):
        """1 mm at the edge of a large plate is drawing; a notch, a cut corner, a slot or a line on it is a cut"""
        def one(*edge, more=()): p, = self.go(*path((0, 0), (2400, 0), *edge, (0, 900)), *more, text('5mm', 50, 1000)).parts; return p
        whole = ((2400, 900),); self.assertTrue(one(*whole).solid); self.assertTrue(one((2400, 899.5), (2399.5, 900)).solid)
        for edge in (((2400, 883), (2383, 883), (2383, 900)), ((2400, 880), (2380, 900)), ((2400, 450), (2390, 450), (2390, 450.3), (2400, 450.3), (2400, 900))): self.assertFalse(one(*edge).solid, edge)
        for more in ([Line((100, 100), (300, 100))], [Line((1000, 0), (1000, 900))], [Line((1000, 0), (1000, 300)), Line((1000, 300), (1040, 300)), Line((1040, 300), (1040, 0))]):
            x = self.go(*box(0, 0, 2400, 900), *more, text('5mm', 50, 1000)); p, = x.parts; self.assertEqual((p.solid, [(l.kind, l.on) for l in x.left_out]), (False, [('mark', p.key)]), more)

    def test_drawn_twice_is_no_mark(self):
        x = self.go(*box(0, 0, 400, 100), Line((50, 0), (300, 0)), text('5mm', 50, 200)); p, = x.parts; self.assertEqual((p.solid, x.left_out), (True, ()))

    def test_island(self):
        x = self.go(*box(0, 0, 500, 300), *box(100, 100, 200, 100), *box(150, 120, 60, 40), text('5mm', 50, 400)); one, = x.left_out; self.assertEqual((one.kind, len(one.parts), len(x.parts)), ('island', 1, 1))

    def test_the_inside_of_a_letter(self):
        """a small loop in a hole is a line of the part, nothing to ask about"""
        x = self.go(*box(0, 0, 500, 300), *box(100, 100, 40, 60), *box(110, 120, 20, 20), text('5mm', 50, 400)); p, = as_data(x)['parts']
        self.assertEqual((x.left_out, len(p['inside']), len(p['letters']), len(p['letters'][0])), ((), 1, 1, 4))
        x = self.go(*box(0, 0, 500, 300), *box(100, 100, 200, 120), *box(110, 120, 20, 20), text('5mm', 50, 400)); p, = as_data(x)['parts']; self.assertEqual(([l.kind for l in x.left_out], p['letters']), (['island'], []))          # in a window: it may be a part of its own

    def test_led_by_its_neighbours(self):
        """another heading is nearer, the outline beside it leads to the one above: taken, and said"""
        x = self.go(*plate(0, 0), text('8mm', 50, 140), *plate(0, -130), text('3mm', 225, -230)); self.assertEqual([(str(p.stock), p.led) for p in x.parts], [('8mm MS', False), ('8mm MS', True)])

    def test_title(self):
        for texts, source, want in ((['PLATES 12345E11M11 - 7U'], 't.dxf', ('12345E11M11', 7)), ([], '12345E11M11 rev2.dxf', ('12345E11M11', None)), (['912345E11M11'], 't.dxf', (None, None))):
            x = self.go(*plate(0, 0), *[text(t, 0, 900) for t in texts], source=source); self.assertEqual((x.model, x.units), want)

    def test_the_same_twice_and_as_a_program(self):
        ents = [*COLUMNS, *HEADS, *view(5000, 0), *gapped(0.3, 0, -600)]
        f, out = os.path.join(self.tmp, 'a.dxf'), os.path.join(self.tmp, 'a.json')
        write_dxf(replace(drawing(*ents)), f); got = []
        for _ in range(2):
            self.assertEqual(cli([f, '--project', out]), 0)
            with open(out, encoding='utf-8') as j: got.append(json.load(j))
        self.assertEqual(got[0], got[1]); keys = [p['key'] for p in got[0]['parts']]
        moved = read_project(drawing(*reversed(ents))); self.assertEqual([p.key for p in moved.parts], keys)
        self.assertEqual((got[0]['parts'][0]['outline'][0][0], got[0]['parts'][0]['inside'][0][0][0], got[0]['gaps'][0]['size']), ('L', 'C', 0.3)); json.dumps(as_data(moved))

    def test_dwg_refused_without_the_converter(self):
        f = os.path.join(self.tmp, 'a.dwg'); open(f, 'wb').write(b'AC1032'); said = io.StringIO()
        with contextlib.redirect_stderr(said): self.assertEqual(cli([f, '--project', os.path.join(self.tmp, 'o.json'), '--dwg2dxf', '/nowhere/dwg2dxf']), 2)
        self.assertIn('ConverterMissing', said.getvalue()); self.assertFalse(os.path.exists(os.path.join(self.tmp, 'o.json')))
