"""D1 to D4: part tables, links, differences and orders, on drawings and tables written here."""
import csv
import os
import sys
import tempfile
import unittest
from dataclasses import replace as but

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

from nestlab.demand import OpenError, TableError, count, differences, drawn, jobs, link, material, read_parts, write_differences        # noqa: E402
from nestlab.demand.link import Drawn                                  # noqa: E402
from nestlab.demand.table import Row                                   # noqa: E402
from nestlab.geometry import Circle, Polyline, Stock, Text, connect, identify, measure, propose, recognise       # noqa: E402
from nestlab.place import Rectangles, run                              # noqa: E402
from nestlab.rules import Margins, Profile, Sheet                      # noqa: E402
from test_g2_topology import drawing                                   # noqa: E402

LIBRARY = ['part_id', 'model_id', 'part_name', 'thk_mm', 'L_mm', 'W_mm', 'area_mm2', 'material', 'qty_per_unit', 'in_cut_set', 'source']
OLDER = ['model', 'rev', 'part_name', 'thk_mm', 'material', 'L_mm', 'W_mm', 'qty_per_unit', 'qty_source', 'cut_machine']


def box(w, h, x=0.0, y=0.0): return Polyline(((x, y, 0), (x + w, y, 0), (x + w, y + h, 0), (x, y + h, 0)), True)


def part(name, w, h, stock='5mm', hole=0.0, how='same'):
    s = measure(recognise(connect(drawing(box(w, h), *([Circle((w / 2, h / 2), hole)] if hole else []))), min_part_area=0.0, frames='off'))
    c = s.parts[0]
    t = None if stock is None else Stock(float(stock.split()[0].rstrip('m')), (stock.split() + [None])[1])
    return Drawn(name, c.part, t, c.measures.box.length, c.measures.box.width, c.measures.net_area, how)


def row(id, w, h, n=1, stock='5mm MS', area=None, cut=True, doubt=None):
    a, b = stock.split()
    return Row(id, f'name of {id}', Stock(float(a.rstrip('m')), None if b == '?' else b), w and max(w, h), h and min(w, h), area, n, cut, doubt, '')


class Tables(unittest.TestCase):
    def table(self, names, *rows):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        path = os.path.join(d.name, 't.csv')
        with open(path, 'w', newline='', encoding='utf-8-sig') as f: w = csv.writer(f); w.writerow(names); w.writerows(rows)
        return path

    def test_library(self):
        path = self.table(LIBRARY, ['1', 'M1', 'plate', '5.0', '40', '100', '', 'HR (per ERP)', '2.0', 'Yes', 's'], ['2', 'M1', 'rod', '', '', '', '', '', '0.952', 'No', ''],
                          ['3', 'M1', 'by weight', '3', '', '', '1234.5', 'S.S', '1', 'Yes', ''], ['4', 'M2', 'plate', '5', '1', '1', '', '', '1', 'Yes', ''], ['5', 'M1', 'angle', '6', '', '', '', 'MS', '2', 'Yes (profile)', ''])
        a, rod, b, angle = read_parts(path, 'M1')
        self.assertEqual((a.length, a.width, a.stock, a.count, a.cut), (100, 40, Stock(5.0, 'MS'), 2, True))
        self.assertEqual((rod.count, rod.cut, angle.cut), (None, False, False))
        self.assertEqual((b.length, b.area, b.stock.material), (None, 1234.5, 'SS'))

    def test_older(self):
        path = self.table(OLDER, ['1', 'A', 'x', '3', 'MS HR', '10', '20', '2', 'النست ÷ عدد الوحدات', ''], ['1', 'A', 'y', '3', 'SS', '10', '20', '', '', ''], ['1', 'A', 'z', '3', 'SS', '10', '20', '1', 'ملصق الرسمة', ''], ['1', 'A', 's', '3', 'SS', '10', '20', '1', 'BOM موديل مشابه', ''])
        x, y, z, s = read_parts(path, '1A')
        self.assertEqual(s.doubt, 'similar')
        self.assertEqual((x.id, x.doubt, y.count, y.doubt, z.doubt), ('line 2', 'derived', None, None, None))

    def test_the_table_is_not_sure(self):
        names, base = [*LIBRARY, 'confidence'], ['M1', 'plate', '5', '40', '100', '', 'MS', '2', 'Yes', '']
        said = ('High', 'Medium', 'Low (size from similar model)', 'Medium (inferred)', 'Medium (qty = standard, verify)')
        rows = read_parts(self.table(names, *([str(n), *base, c] for n, c in enumerate(said))), 'M1')
        self.assertEqual([r.doubt for r in rows], [None, None, 'unsure', 'unsure', 'unsure'])

    def test_refused(self):
        good = ['1', 'M1', 'plate', '5', '40', '100', '', 'MS', '2', 'Yes', '']
        with self.assertRaisesRegex(TableError, 'M9 is not in'): read_parts(self.table(LIBRARY, good), 'M9')
        with self.assertRaisesRegex(TableError, 'same id'): read_parts(self.table(LIBRARY, good, good), 'M1')
        with self.assertRaisesRegex(TableError, 'not a part table'): read_parts(self.table(['a', 'b'], ['1', '2']), 'M1')
        for at, v in ((8, '1.5'), (8, '-1'), (3, 'five'), (4, 'inf')):
            bad = list(good); bad[at] = v
            with self.assertRaises(TableError, msg=v): read_parts(self.table(LIBRARY, bad), 'M1')

    def test_materials(self):
        for text, m in (('M.S', 'MS'), ('MS HR', 'MS'), ('HR Sheet 4x1220', 'MS'), ('M.S (St 37-2)', 'MS'), ('S.S', 'SS'), ('SS- Sheet 5mm', 'SS'), ('G.I Sheet', 'GI'), ('C.R. sheet', 'CR'), ('Aluminium', 'AL'), ('CRC', 'CR'), ('glavanized', 'GI'), ('galv.', 'GI'), ('AluZinc', 'ALUZINC'), ('ALUMINIUM', 'AL'), ('Al', 'AL'), ('Bakelite', None), ('', None), (None, None)):
            self.assertEqual(material(text), m, text)


class Linked(unittest.TestCase):
    def one(self, p, r):
        l = link([p], [r]).links
        self.assertEqual(len(l), 1); return l[0]

    def test_basis(self):
        p = part('a', 100, 40)
        self.assertTrue(self.one(p, row('r', 100.4, 40)).settled)
        self.assertEqual(self.one(p, row('r', 40, 100, 3)).counts, (3,))
        for r, basis in ((row('r', 100, 40, stock='8mm MS'), 'thickness'), (row('r', 105, 42), 'near')):
            k = self.one(p, r); self.assertEqual((k.basis, k.open, k.settled), (basis, (basis,), False))
        k = self.one(part('a', 100, 40, '5mm SS'), row('r', 100, 40)); self.assertEqual((k.basis, k.settled), ('material', False))
        self.assertTrue(self.one(p, row('r', None, None, area=4000.5)).settled)
        l = link([p], [row('r', 200, 20, area=4000)]); self.assertEqual((len(l.links), len(l.without_row), len(l.without_part)), (0, 1, 1))        # the same area, another part
        self.assertEqual(len(link([p], [row('r', 100, 40, cut=False)]).links), 0)
        self.assertEqual(len(link([p], [row('r', None, None)]).links), 0)

    def test_the_surest_first(self):
        a, b = part('a', 100, 40, hole=5), part('b', 100, 40)
        l = link([a, b], [row('1', 100, 40, 2, area=4000), row('2', 100, 40, 3, area=a.area)])
        self.assertEqual({k.parts[0].name: k.counts for k in l.links}, {'a': (3,), 'b': (2,)})
        l = link([a, part('c', 103, 40)], [row('1', 103, 40, 7), row('2', 100, 40, 1)])
        self.assertEqual({k.parts[0].name: k.counts for k in l.links}, {'a': (1,), 'c': (7,)})
        l = link([a, part('c', 106, 40)], [row('1', 107, 45, 7), row('2', 102, 40, 1)])                 # both are near: the closest pairs
        self.assertEqual({k.parts[0].name: k.counts for k in l.links}, {'a': (1,), 'c': (7,)})

    def test_shared_out(self):
        a, b = part('a', 100, 40, hole=5), part('b', 100, 40)
        for parts, rows, counts, open_ in (([a, b], [row('1', 100, 40, 2), row('2', 100, 40, 2)], (2, 2), ()), ([a, b], [row('1', 100, 40, 2)], (1, 1), ('one_each',)), ([a], [row('1', 100, 40, 2), row('2', 100, 40, 3)], (5,), ('several_rows',)),
                                           ([a, b], [row('1', 100, 40, 4)], (None, None), ('not_shared_out',)), ([a, b], [row('1', 100, 40, 1), row('2', 100, 40, 2)], (None, None), ('not_shared_out',)),
                                           ([a], [row('1', 100, 40, None)], (None,), ('no_count',)), ([a], [row('1', 100, 40, 1, doubt='derived')], (1,), ('derived',))):
            k, = link(parts, rows).links
            self.assertEqual((k.counts, k.open), (counts, open_))

    def test_what_is_not_sure_stays_open(self):
        a = part('a', 100, 40)
        for rows, why, counts in (([row('1', 100, 40, 2), row('2', 100, 40, 3, stock='5mm SS')], 'two_materials', (None,)), ([row('1', 100, 40, 2, stock='5mm ?')], 'row_material', (2,)), ([row('1', 100, 40, 2), row('2', 100, 40, 3, stock='5mm ?')], ('several_rows', 'row_material'), (5,)), ([row('1', 100, 40, 2, area=1500)], 'area', (2,))):
            k, = link([a], rows).links
            self.assertEqual((k.open, k.counts), (why if isinstance(why, tuple) else (why,), counts))
        self.assertEqual(link([part('a', 100, 40)], [row('1', 100, 40, 2, area=4000)]).links[0].open, ())

    def test_equal_numbers_are_all_shown(self):
        x, = differences(link([part('a', 100, 40)], [row('1', 100, 40, 2), row('2', 100, 40, 2)]), {'a': 3})
        self.assertEqual((x['row'], x['count for a unit'], x['cut for a unit']), ('1 | 2', '2 | 2', '3'))

    def test_order_does_not_matter(self):
        parts = [part(f'p{n}', 100 + 7 * n, 40, hole=n % 3) for n in range(8)]
        rows = [row(f'r{n}', 101 + 9 * n, 41, n + 1) for n in range(8)]
        said = lambda l: sorted((tuple(sorted(p.name for p in k.parts)), tuple(sorted(r.id for r in k.rows)), k.basis) for k in l.links)
        self.assertEqual(said(link(parts, rows)), said(link(parts[::-1], rows[::-1])))

    def test_differences(self):
        l = link([part('a', 100, 40), part('b', 300, 40), part('c', 500, 50, how='only_complete')], [row('1', 100, 40, 2), row('2', 500, 50), row('3', 77, 66)])
        lines = differences(l)
        self.assertEqual([x['what'].split(';')[0] for x in lines], ['drawn only in the complete drawing, not in a drawing for its thickness', 'drawn, not in the table', 'in the table, not drawn'])
        lines = differences(l, {'a': 1, 'b': 4.0})
        self.assertEqual((lines[0]['what'], lines[0]['cut for a unit'], lines[2]['cut for a unit']), ('another count was cut', '1', '4'))
        self.assertEqual(len(differences(l, {'a': 2})), 3)
        with tempfile.TemporaryDirectory() as d:
            with open(write_differences(l, os.path.join(d, 'x.csv')), encoding='utf-8-sig', newline='') as f: self.assertEqual(len(list(csv.DictReader(f))), 3)

    def test_from_drawings(self):
        sheet = lambda source, *e: measure(recognise(connect(but(drawing(*e), source=source)), min_part_area=0.0, frames='off'))
        sheets = [sheet('all.dxf', box(100, 40), box(300, 40, 0, 100)), sheet('5mm.dxf', box(100, 40)), sheet('x.dxf', box(80, 60))]
        parts = drawn(identify(sheets), [propose(s) for s in sheets], stocks={'x.dxf': Stock(8.0, None)})
        self.assertEqual({(p.name, str(p.stock), p.how) for p in parts}, {('5mm.dxf #1', '5mm', 'same'), ('all.dxf #1', 'None', 'only_complete'), ('x.dxf #1', '8mm', 'only_thickness')})
        with self.assertRaises(ValueError): drawn(identify(sheets), [propose(s) for s in sheets], stocks={'y.dxf': Stock(8.0, None)})
        with self.assertRaisesRegex(ValueError, 'exactly one drawing'): drawn(identify([sheets[1], sheet('x.dxf', box(9, 9)), sheets[2]]), [propose(s) for s in (sheets[1], sheet('x.dxf', box(9, 9)), sheets[2])], None, {'x.dxf': Stock(3.0, None)})
        self.assertEqual(len(drawn(identify(sheets[1:]), [propose(s) for s in sheets[1:]], None)), 2)


    def test_headings(self):
        def of(*texts, stocks=None):
            s = measure(recognise(connect(drawing(box(100, 40), *(Text(at, 5.0, 0.0, t) for t, at in texts))), min_part_area=0.0, frames='off'))
            return drawn(identify([s]), [propose(s)], None, stocks and {s.recognition.topology.drawing.source: stocks})[0]
        self.assertFalse(of(('5mm', (50, 60))).doubt)
        p = of(('5mm', (50, 60)), ('8mm', (50, -21)))
        self.assertTrue(p.doubt)
        l = link([p], [row('1', 100, 40, 2, stock=f'{p.stock.thickness:g}mm MS')])
        self.assertEqual(l.links[0].open, ('doubt',))
        with self.assertRaises(OpenError): count(l, 1, given={p.name: 1})
        self.assertEqual(count(l, 1, accept={p.name})[0][1], 2); self.assertEqual(count(l, 1, accept={p.name}, given={p.name: 7})[0][1], 7)
        self.assertEqual(of(('S.S', (50, 60)), stocks=Stock(5.0, None)).stock, Stock(5.0, 'SS'))
        self.assertEqual(of(stocks=Stock(5.0, 'S.S')).stock, Stock(5.0, 'SS'))
        self.assertEqual(of(('3mm', (50, 60)), stocks=Stock(5.0, 'SS')).stock, Stock(3.0, 'SS'))
        self.assertEqual(of(('3mm Aluminium', (50, 60))).stock, Stock(3.0, 'AL'))

    def test_outline_with_a_defect(self):
        s = measure(recognise(connect(drawing(box(300, 40, 0, 400), box(300, 200), Circle((80, 100), 40), Circle((120, 100), 40))), min_part_area=0.0, frames='off'))
        self.assertTrue(identify([s]).not_compared)
        with self.assertRaisesRegex(ValueError, 'missing from the order') as e: drawn(identify([s]), [propose(s)], None)
        name = str(e.exception).split(': ')[1]
        self.assertEqual(len(drawn(identify([s]), [propose(s)], None, leave={name})), 1)
        with self.assertRaisesRegex(ValueError, 'no outline with a defect'): drawn(identify([s]), [propose(s)], None, leave={name, 'z'})

    def test_doubt_of_another_drawing(self):
        def of(source, *texts): return measure(recognise(connect(but(drawing(box(100, 40), *(Text(at, 5.0, 0.0, t) for t, at in texts)), source=source)), min_part_area=0.0, frames='off'))
        def one(*sheets, complete=0): return drawn(identify(sheets), [propose(s) for s in sheets], complete)[0]
        whole = of('all.dxf', ('5mm', (50, 60)), ('8mm', (50, -21)))
        self.assertTrue(one(whole, of('x.dxf')).doubt); self.assertTrue(one(whole, of('x.dxf', ('S.S', (50, 60)))).doubt)
        self.assertFalse(one(whole, of('5mm.dxf')).doubt)
        p = one(of('a.dxf', ('5mm', (50, 60))), of('b.dxf', ('5mm SS', (50, 60)), ('5mm MS', (50, -21))), complete=None)
        self.assertEqual((p.stock, p.doubt), (Stock(5.0, 'SS'), True))


class Orders(unittest.TestCase):
    def setUp(self):
        self.links = link([part('a', 100, 40), part('b', 300, 40), part('c', 500, 50, '8mm')], [row('1', 100, 40, 2), row('2', 500, 50, 3)])

    def test_open(self):
        with self.assertRaises(OpenError) as e: count(self.links, 5)
        self.assertIn('b: not in the table', str(e.exception)); self.assertIn('c: the same part in another thickness', str(e.exception)); self.assertNotIn('a:', str(e.exception))
        self.assertEqual({p.name: n for p, n in count(self.links, 5, accept={'c'}, given={'b': 4})}, {'a': 10, 'b': 20, 'c': 15})
        self.assertEqual({p.name: n for p, n in count(self.links, 5, given={'a': 1}, leave={'b', 'c'})}, {'a': 5})
        for bad in ({'accept': {'z'}}, {'given': {'b': 0}}, {'given': {'b': True}}, {'given': {'b': 1}, 'leave': {'b'}}):
            with self.assertRaises(ValueError, msg=bad): count(self.links, 5, **bad)
        with self.assertRaises(ValueError): count(self.links, 0)

    def test_accepting_makes_no_count(self):
        with self.assertRaises(OpenError): count(link([part('a', 100, 40)], [row('1', 100, 40, None)]), 1, accept={'a'})

    def test_jobs(self):
        todo = count(self.links, 5, accept={'c'}, leave={'b'})
        made = jobs(todo, {Stock(5.0, 'MS'): Sheet(1000, 500), Stock(8.0, 'MS'): Sheet(1200, 600)}, Profile('p', Margins.all(3)))
        self.assertEqual({str(s): j.wanted for s, j in made.items()}, {'5mm MS': {'a': 10}, '8mm MS': {'c': 15}})
        self.assertTrue(all(run(j, Rectangles()).ok for j in made.values()))
        with self.assertRaisesRegex(OpenError, 'no sheet size'): jobs(todo, {Stock(5.0, 'MS'): Sheet(1000, 500)}, Profile('p'))
        with self.assertRaises(OpenError): jobs(count(link([part('a', 100, 40, None)], []), 1, given={'a': 1}), {}, Profile('p'))


if __name__ == '__main__':
    unittest.main()
