"""G7: headings, tables and what is left open. Synthetic drawings only."""
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

from nestlab.geometry import Circle, Text, confirm, connect, disagree, draft, identify, measure, propose, recognise, settle, write_dxf      # noqa: E402
from nestlab.geometry.__main__ import main as cli                     # noqa: E402
from nestlab.geometry.grouping import read_stock                      # noqa: E402
from test_g1_geometry import Base                                     # noqa: E402
from test_g2_topology import drawing                                  # noqa: E402
from test_g3_parts import box                                         # noqa: E402


def text(s, x, y): return Text((float(x), float(y)), 20.0, 0.0, s)


def plate(x, y, w=200, h=100): return [*box(x, y, w, h), Circle((x + 30, y + 30), 8)]


class Grouped(Base):
    def go(self, *entities, source='t.dxf', **kw): return propose(measure(recognise(connect(replace(drawing(*entities), source=source, sha256='x')), **kw)))

    def said(self, g): return [str(p.stock) if p.stock else None for p in g.places]


class Headings(Grouped):
    def test_what_is_a_heading(self):
        for t, want in (('5M', '5mm'), ('5 mm', '5mm'), ('3.0MM', '3mm'), ('2,5mm', '2.5mm'), ('S.S', 'SS'), ('5mm S.S', '5mm SS'), ('8mm_MS', '8mm MS'), ('12mm.', '12mm')):
            self.assertEqual(str(read_stock(t)), want, t)
        for t in ('10017E11M11 - 7U', 'PLATE', '5', '', '5M x 3', 'M5', 'ASSY'): self.assertIsNone(read_stock(t), t)

    def test_a_text_on_a_part_is_no_heading(self):
        g = self.go(*plate(0, 0), text('5mm', 100, 60))
        self.assertEqual((self.said(g), g.other_texts), ([None], ('5mm',)))

    def test_loose_groups(self):
        """Two columns under their headings; the lowest plate of the left one is nearer to the right heading than to its own."""
        left = [e for k in range(6) for e in plate(0, -150 * k)]
        right = [e for k in range(2) for e in plate(900, -700 - 150 * k, 210)]
        g = self.go(*left, *right, text('5mm', 50, 130), text('3mm', 950, -570))
        self.assertEqual(sorted(self.said(g)), ['3mm'] * 2 + ['5mm'] * 6)
        self.assertFalse(any(p.open for p in g.places))

    def test_between_two_groups(self):
        g = self.go(*plate(0, 0), *plate(1000, 0, 201), *plate(500, 0, 202), text('5mm', 50, 130), text('3mm', 1050, 130))
        doubt = [c.part.outline.bbox[0] for c, p in zip(g.sheet.parts, g.places) if 'between' in p.open]
        self.assertEqual(doubt, [500])

    def test_file_name(self):
        for name, want in (('5mm S.S.dwg', '5mm SS'), ('8mm.dxf', '8mm'), ('Drawing5.dwg', None)):
            g = self.go(*plate(0, 0), source=name)
            self.assertEqual(self.said(g), [want])
            self.assertEqual(g.places[0].basis, 'file name' if want else '')


class Tables(Grouped):
    def table(self, *texts):
        """Four cells side by side with a plate in each."""
        return self.go(*(e for k in range(4) for e in box(1000 * k, 0, 1000, 800)), *(e for k in range(4) for e in plate(1000 * k + 300, 200, 200 + k)), *texts)

    def test_cells(self):
        g = self.table(text('5mm', 50, 700), text('S.S', 1050, 700), text('3mm', 2050, 700), text('4mm', 2950, 600), text('TITLE', 0, 900))
        by_x = {round(c.part.outline.bbox[0]): p for c, p in zip(g.sheet.parts, g.places)}
        self.assertEqual([str(by_x[x].stock) if by_x[x].stock else None for x in (300, 1300, 2300, 3300)], ['5mm', 'SS', None, None])
        self.assertEqual([by_x[x].open for x in (300, 1300, 2300, 3300)], [(), ('no_thickness',), ('two_headings',), ('no_heading',)])
        self.assertEqual(g.other_texts, ('TITLE',))

    def test_the_same_heading_twice(self):
        g = self.table(text('5mm', 50, 700), text('5 MM', 60, 100), text('3mm', 1050, 700), text('3mm', 2050, 700), text('3mm', 3050, 700))
        self.assertEqual(sorted(self.said(g)), ['3mm'] * 3 + ['5mm'])


class TheList(Grouped):
    def setUp(self):
        super().setUp()
        self.g = self.go(*plate(0, 0), *plate(1000, 0, 201), *plate(500, 0, 202), text('5mm', 50, 130), text('3mm', 1050, 130))
        self.open = next(n + 1 for n, p in enumerate(self.g.places) if p.open)

    def test_refused_while_something_is_open(self):
        with self.assertRaisesRegex(ValueError, f'part {self.open}'): confirm(draft(self.g), self.g.sheet, 'A')
        with self.assertRaises(ValueError): confirm(draft(self.g), self.g.sheet, '  ', accept={self.open})
        with self.assertRaises(ValueError): confirm(draft(self.g), self.g.sheet, 'A', {99: '5mm'}, {self.open})
        with self.assertRaises(ValueError): confirm(draft(self.g), self.g.sheet, 'A', {self.open: 'thick'})
        with self.assertRaises(ValueError): confirm(draft(self.g), self.g.sheet, 'A', {self.open: 'SS'})

    def test_confirmed(self):
        before = draft(self.g)
        done = confirm(before, self.g.sheet, 'A', {self.open: '4mm SS'})
        row = done['parts'][self.open - 1]
        self.assertEqual((done['status'], done['confirmed_by'], row['thickness_mm'], row['material'], row['basis']), ('confirmed', 'A', 4.0, 'SS', 'changed'))
        self.assertEqual((before['status'], before['parts'][self.open - 1]['basis']), ('draft', 'near'))
        self.assertEqual(confirm(before, self.g.sheet, 'A', accept={self.open})['status'], 'confirmed')

    def test_another_version_of_the_drawing(self):
        with self.assertRaisesRegex(ValueError, 'another version'): confirm(draft(self.g) | {'sha256': 'y'}, self.g.sheet, 'A', accept={self.open})

    def test_a_defect_is_not_confirmed(self):
        g = self.go(*box(0, 0, 300, 200), Circle((80, 100), 40), Circle((120, 100), 40), source='5mm.dxf')
        with self.assertRaisesRegex(ValueError, 'defect'): confirm(draft(g), g.sheet, 'A')

    def test_no_quantity(self): self.assertFalse([k for k in draft(self.g)['parts'][0] if 'q' in k.lower().split('_')[0] or 'unit' in k])

    def test_one_shape_under_two_stocks(self):
        a, b, c = (self.go(*plate(0, 0), source=s) for s in ('5mm.dxf', '3mm.dxf', 'x.dxf'))
        found = identify([g.sheet for g in (a, b, c)])
        self.assertEqual([(n, sorted(map(str, said.values()))) for n, said in disagree(found, [a, b, c])], [(0, ['3mm', '5mm'])])
        self.assertEqual(disagree(identify([a.sheet, c.sheet]), [a, c]), [])

    def test_the_drawing_per_thickness_is_right(self):
        """Complete drawing: A as it is, B 1 mm shorter than its own drawing, C nowhere else, D under another thickness.
        The drawing per thickness also has E."""
        a, b, b2, c, d, e = plate(0, 0), plate(0, 500, 300), plate(0, 500, 301), plate(0, 900, 400), plate(0, 1300, 250), plate(0, 1700, 500)
        whole = self.go(*a, *b, *c, *d, text('5mm', -40, 60), source='all.dxf')
        three, five = self.go(*d, source='3mm.dxf'), self.go(*a, *b2, *e, source='5mm.dxf')
        lists = [whole, three, five]
        width = lambda r: round(lists[r.sheet].sheet.parts[r.part].measures.box.length)
        got = {(width(x.use), x.use.sheet, str(x.stock), x.how) for x in settle(identify([g.sheet for g in lists]), lists)}
        self.assertEqual(got, {(200, 2, '5mm', 'same'), (301, 2, '5mm', 'replaced'), (400, 0, '5mm', 'only_complete'), (250, 1, '3mm', 'same'), (500, 2, '5mm', 'only_thickness')})

    def test_command_line(self):
        src, lst, png = (os.path.join(self.tmp, n) for n in ('a.dxf', 'a.json', 'a.png'))
        write_dxf(self.g.sheet.recognition.topology.drawing, src)
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
            self.assertEqual(cli([src, '--groups', '--png', png, '--save-list', lst]), 0)
            self.assertIn('another heading is nearly as close', out.getvalue())
            with open(lst) as f: self.assertEqual(json.load(f)['status'], 'draft')
            os.remove(lst)
            self.assertEqual(cli([src, '--groups', '--confirm', 'A', '--save-list', lst]), 2)
            self.assertFalse(os.path.exists(lst))
            self.assertEqual(cli([src, '--groups', '--confirm', 'A', '--set', f'{self.open}=3mm', '--save-list', lst]), 0)
        with open(lst) as f: self.assertEqual(json.load(f)['confirmed_by'], 'A')
        self.assertGreater(os.path.getsize(png), 1000)
        write_dxf(drawing(*plate(0, 0)), src)
        with redirect_stdout(io.StringIO()) as out: self.assertEqual(cli([src, '--groups']), 0)
        self.assertIn('unassigned', out.getvalue())


if __name__ == '__main__':
    unittest.main()
