"""G5 page: every entity is shown once, where it is, and the page needs nothing from outside. Synthetic drawings only."""
import io
import json
import math
import os
import re
import sys
import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

from nestlab.geometry import Arc, Circle, Ellipse, Line, Polyline, Spline, Text, Unsupported, connect, measure, recognise, write_dxf      # noqa: E402
from nestlab.geometry.__main__ import main as cli                     # noqa: E402
from nestlab.geometry.model import bbox                               # noqa: E402
from nestlab.geometry.viewer import CATEGORIES, categories, view_data, view_html      # noqa: E402
from test_g1_geometry import Base                                     # noqa: E402
from test_g2_topology import drawing                                  # noqa: E402
from test_g3_parts import box                                         # noqa: E402

TOKEN = re.compile(r'([MLAhZ])([^MLAhZ]*)')


def trace(d, chords=64):
    """Path data drawn by the rules of SVG, written here a second time: the points of the curve, y downwards."""
    out, at = [], None
    for op, rest in TOKEN.findall(d):
        v = [float(x) for x in re.split(r'[ ,]+', rest.strip()) if x]
        if op in 'ML': at = (v[0], v[1]); out.append(at)
        elif op == 'A':
            r, sweep, end = v[0], v[4], (v[5], v[6])
            dx, dy = end[0] - at[0], end[1] - at[1]
            half = math.hypot(dx, dy) / 2
            if half == 0: continue
            up = math.sqrt(max(r * r - half * half, 0)) / (2 * half) * (1 if sweep else -1)        # the short way round
            c = ((at[0] + end[0]) / 2 - dy * up, (at[1] + end[1]) / 2 + dx * up)
            a0, a1 = (math.atan2(p[1] - c[1], p[0] - c[0]) for p in (at, end))
            turn = (a1 - a0) % math.tau if sweep else -((a0 - a1) % math.tau)
            out += [(c[0] + r * math.cos(a0 + turn * i / chords), c[1] + r * math.sin(a0 + turn * i / chords)) for i in range(1, chords + 1)]
            at = end
    return out


class Viewer(Base):
    def sheet(self, *entities, unsupported=(), **kw):
        return measure(recognise(connect(replace(drawing(*entities), unsupported=tuple(unsupported))), **kw))

    def check(self, sheet):
        """What must hold for every drawing. Returns the data of the page."""
        d, data = sheet.recognition.topology.drawing, view_data(sheet)
        self.assertEqual(len(data['entities']), len(d.entities))
        self.assertEqual({c['key']: c['count'] for c in data['categories'] if c['count']}, dict(Counter(categories(sheet))))
        self.assertEqual(data['categories'][-1], {'key': 'unplaced', 'name': CATEGORIES['unplaced'], 'count': 0})
        x0, y0 = data['origin']
        for e, row in zip(d.entities, data['entities']):
            if isinstance(e, Text): self.assertEqual((row['c'], row['text']), ('text', e.text)); continue
            points = [(x + x0, y0 - y) for x, y in trace(row['d'])]
            if isinstance(e, Spline): continue                                # bbox() of a spline is not the box of its curve
            got = (min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points))
            for a, b in zip(got, bbox(e)): self.assertAlmostEqual(a, b, delta=0.02 + 1e-3 * getattr(e, 'radius', 0))
        return data

    def kinds(self, *entities, **kw): return [row['c'] for row in self.check(self.sheet(*entities, **kw))['entities']]


class OneCategoryEach(Viewer):
    def test_part_hole_island(self):
        self.assertEqual(self.kinds(*box(0, 0, 400, 300), Circle((200, 150), 60), Circle((200, 150), 20), Text((10, 10), 5, 0, 'A')),
                         ['outline'] * 4 + ['hole', 'island', 'text'])

    def test_what_is_no_part(self):
        self.assertEqual(self.kinds(*box(0, 0, 400, 300), Line((500, 0), (600, 50)), *box(700, 0, 5, 5)), ['outline'] * 4 + ['mark'] + ['small'] * 4)

    def test_a_line_drawn_twice(self):
        kinds = self.kinds(*box(0, 0, 400, 300), Line((0, 0), (400, 0)))
        self.assertEqual(sorted((kinds[0], kinds[4])), ['outline', 'repeated'])
        self.assertEqual(kinds[1:4], ['outline'] * 3)

    def test_frame(self):
        kinds = self.kinds(*box(0, 0, 1000, 800), *box(100, 100, 300, 200), Circle((200, 200), 20), frames='all')
        self.assertEqual(kinds, ['frame'] * 4 + ['outline'] * 4 + ['hole'])

    def test_a_shared_edge_is_shown_once(self):
        self.assertEqual(self.kinds(*box(0, 0, 200, 100), Line((200, 0), (400, 0)), Line((400, 0), (400, 100)), Line((400, 100), (200, 100))), ['outline'] * 7)

    def test_a_curve_without_length(self):
        self.assertEqual(self.kinds(*box(0, 0, 200, 100), Polyline(((50, 50, 0), (50, 50, 0)))), ['outline'] * 4 + ['repeated'])

    def test_a_spline_that_is_no_curve(self):
        bad = Spline(3, ((0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (3.0, 0.0)), (0.0,) * 8)
        data = view_data(self.sheet(*box(0, 0, 200, 100), bad))
        self.assertEqual((data['entities'][-1]['c'], data['entities'][-1]['mm']), ('repeated', None))
        self.assertTrue(data['entities'][-1]['d'])

    def test_nothing_goes_missing_in_silence(self):
        """An entity that no step claims is counted as not placed and still drawn."""
        s = self.sheet(*box(0, 0, 200, 100), Line((300, 0), (400, 0)))
        s = replace(s, recognition=replace(s.recognition, marks=()))
        data = view_data(s)
        self.assertEqual(data['entities'][-1]['c'], 'unplaced')
        self.assertEqual(data['categories'][-1]['count'], 1)

    def test_what_was_not_held_is_listed(self):
        data = self.check(self.sheet(*box(0, 0, 200, 100), unsupported=[Unsupported('HATCH', 'not_held', ''), Unsupported('REGION', 'not_held', '')]))
        self.assertEqual((len(data['not_drawn']), data['not_read']), (2, 1))


class Shapes(Viewer):
    def test_every_curve_lies_where_it_was_drawn(self):
        """check() compares the box of each path, drawn again by the rules of SVG, with the box of the entity."""
        for turn in (0, 35, 170, 250):
            with self.subTest(turn=turn):
                self.check(self.sheet(Arc((1e5, -4e4), 50, turn, turn + 40), Arc((1e5 + 200, -4e4), 50, turn, turn + 180), Arc((1e5 + 400, -4e4), 50, turn, turn + 300),
                                      Circle((1e5 + 600, -4e4), 50), Ellipse((1e5 + 800, -4e4), (30.0, 40.0), 0.5, 0.0, 2.0 + turn / 100),
                                      Polyline(((1e5, 0, 0.4), (1e5 + 90, 10, -0.7), (1e5 + 80, 90, 0)), True), Polyline(((1e5 + 300, 0, 1.0), (1e5 + 400, 0, 1.0)), True)))

    def test_the_fill_of_a_part_has_its_area(self):
        """The outline runs one way, the holes are left out by the even-odd rule: the traced areas give the net area."""
        s = self.sheet(*box(0, 0, 300, 200), Circle((80, 100), 40), Circle((200, 100), 30))
        areas = []
        for contour in self.check(s)['parts'][0]['d'].split('Z')[:-1]:
            p = trace(contour)
            areas.append(abs(math.fsum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1]))) / 2)
        self.assertAlmostEqual(max(areas) * 2 - sum(areas), s.parts[0].measures.net_area, delta=10)

    def test_curves_that_are_one_point(self):
        for dot in (Spline(3, ((5.0, 5.0),) * 4), Ellipse((5.0, 5.0), (0.0, 0.0), 1.0)):
            with self.subTest(kind=dot.kind): self.assertEqual(self.kinds(*box(0, 0, 200, 100), dot), ['outline'] * 4 + ['repeated'])

    def test_a_stray_line_does_not_cost_the_parts_their_place(self):
        data = self.check(self.sheet(Line((0, 0), (10, 0)), *box(1e7, 1e7, 200.2, 100.2)))
        self.assertLess(max(abs(v) for v in data['parts'][0]['box']), 1000)

    def test_the_whole_drawing_holds_a_curve_that_leaves_its_points(self):
        data = self.check(self.sheet(Spline(3, fit_points=((0, 0), (100, 0), (100, 100), (0, 100)), closed=True)))
        (x, y, w, h), (px, py, pw, ph) = data['box'], data['parts'][0]['box']
        self.assertGreater(pw, 110)
        self.assertTrue(x <= px + 0.01 and y <= py + 0.01 and x + w >= px + pw - 0.01 and y + h >= py + ph - 0.01)

    def test_an_empty_drawing(self):
        self.assertEqual(self.check(self.sheet())['parts'], [])


class Page(Viewer):
    def test_findings_and_numbers(self):
        s = self.sheet(*box(0, 0, 300, 200), Circle((80, 100), 40), Circle((80, 100), 10), Line((400, 0), (500, 0)))
        data = self.check(s)
        self.assertEqual({(n['code'], n['part']) for n in data['notes'] if n['step'] == 'parts'}, {('island', 0), ('possible_frame', 0), ('open_line', None)})
        self.assertEqual((data['parts'][0]['length'], data['parts'][0]['holes'], data['parts'][0]['loose']), (300, 1, 1))

    def test_a_part_with_a_defect_has_no_numbers(self):
        s = self.sheet(*box(0, 0, 300, 200), Circle((80, 100), 40), Circle((120, 100), 40))
        data = view_data(s)
        self.assertFalse(data['parts'][0]['valid'])
        self.assertTrue(data['parts'][0]['bad'])
        self.assertNotIn('net_mm2', data['parts'][0])

    def test_every_part_with_a_finding_is_named(self):
        data = view_data(self.sheet(*box(0, 0, 200, 100), *box(100, 0, 200, 100)))
        overlaps = [(n['step'], n['part']) for n in data['notes'] if n['code'] == 'overlap']
        self.assertEqual(sorted(p for step, p in overlaps if step == 'measures'), [0, 1])
        self.assertEqual(len({n['text'] for n in data['notes'] if n['code'] == 'overlap'}), len({step for step, _ in overlaps}))

    def test_a_finding_passed_on_is_listed_once(self):
        s = self.sheet(Spline(3, fit_points=((0, 0), (100, 0), (100, 100), (0, 100)), closed=True))
        self.assertEqual([(n['step'], n['part']) for n in view_data(s)['notes'] if n['code'] == 'curve_interpolated'], [('parts', 0)])

    def test_a_text_with_a_broken_byte(self):
        html = view_html(self.sheet(*box(0, 0, 300, 200), Text((5, 5), 5, 0, 'a\udce9b')))
        self.assertTrue(html.encode('utf-8'))

    def test_a_text_cannot_leave_the_script(self):
        evil = '</script><img src=x onerror=alert(1)>\u2028<!--'
        html = view_html(self.sheet(*box(0, 0, 300, 200), Text((5, 5), 5, 0, evil)))
        self.assertEqual(html.count('</script>'), 1)
        self.assertNotIn('<img', html)
        line = next(l for l in html.splitlines() if l.startswith('const D = '))
        self.assertEqual(json.loads(line[len('const D = '):])['entities'][-1]['text'], evil)

    def test_needs_nothing_from_outside(self):
        html = view_html(self.sheet(*box(0, 0, 300, 200)))
        self.assertEqual(set(re.findall(r'https?://[^\s\'"]+', html)), {'http://www.w3.org/2000/svg'})
        self.assertIn("default-src 'none'", html)

    def test_order_of_the_file_changes_no_category(self):
        entities = [*box(0, 0, 400, 300), Circle((200, 150), 60), Circle((200, 150), 20), Line((500, 0), (600, 50))]
        self.assertEqual(self.kinds(*entities), self.kinds(*entities[::-1])[::-1])

    def test_command_line(self):
        src, page = os.path.join(self.tmp, 'a.dxf'), os.path.join(self.tmp, 'a.html')
        write_dxf(drawing(*box(0, 0, 300, 200), Circle((80, 100), 40)), src)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli([src, '--measures', '--html', page]), 0)
            self.assertEqual(cli([src, '--measures', '--html', os.path.join(self.tmp, 'none', 'a.html')]), 1)
            with self.assertRaises(SystemExit): cli([src, '--parts', '--html', page])
        self.assertIn('page not written', err.getvalue())
        with open(page, encoding='utf-8') as f: self.assertIn('a.dxf', f.read())


if __name__ == '__main__':
    unittest.main()
