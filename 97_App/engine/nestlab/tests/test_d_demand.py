"""D1 to D4: part tables, links, differences and orders, on drawings and tables written here."""
import csv
import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from dataclasses import replace as but

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

from nestlab.demand import (OpenError, TableError, asked, compare, count, differences, drawn, family, from_library, jobs, link, material, needed, read_parts, read_table,  # noqa: E402
                            revisions, write_changes, write_differences)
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
        with self.assertRaisesRegex(ValueError, 'same file name'): drawn(identify([s, s]), [propose(s)] * 2, None, leave={name})         # it would leave out both

    def test_doubt_of_another_drawing(self):
        def of(source, *texts): return measure(recognise(connect(but(drawing(box(100, 40), *(Text(at, 5.0, 0.0, t) for t, at in texts)), source=source)), min_part_area=0.0, frames='off'))
        def one(*sheets, complete=0): return drawn(identify(sheets), [propose(s) for s in sheets], complete)[0]
        whole = of('all.dxf', ('5mm', (50, 60)), ('8mm', (50, -21)))
        self.assertTrue(one(whole, of('x.dxf')).doubt); self.assertTrue(one(whole, of('x.dxf', ('S.S', (50, 60)))).doubt)
        self.assertFalse(one(whole, of('5mm.dxf')).doubt)
        p = one(of('a.dxf', ('5mm', (50, 60))), of('b.dxf', ('5mm SS', (50, 60)), ('5mm MS', (50, -21))), complete=None)
        self.assertEqual((p.stock, p.doubt), (Stock(5.0, 'SS'), True))
        a, b, c = of('a.dxf', ('5mm MS', (50, 60))), of('b.dxf', ('8mm SS', (50, 60))), of('c.dxf', ('5mm SS', (50, 60)), ('3mm GI', (50, -21)))
        found = {p.stock: p.doubt for p in drawn(identify([a, b, c]), [propose(s) for s in (a, b, c)], None)}        # two other stocks do not make this one sure
        self.assertEqual(found, {Stock(5.0, 'MS'): False, Stock(8.0, 'SS'): False, Stock(5.0, 'SS'): True})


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

    def test_a_material_only_some_rows_name(self):
        l = link([part('a', 100, 40)], [row('1', 100, 40, 2, stock='5mm SS'), row('2', 100, 40, 3, stock='5mm ?')])
        self.assertEqual(count(l, 1, accept={'a'})[0][0].stock, Stock(5.0, None))
        with self.assertRaisesRegex(OpenError, 'material is not said'): jobs(count(l, 1, accept={'a'}), {Stock(5.0, None): Sheet(1000, 500)}, Profile('p'))
        self.assertEqual(count(link([part('a', 100, 40)], [row('1', 100, 40, 2, stock='5mm SS')]), 1)[0][0].stock, Stock(5.0, 'SS'))

    def test_jobs(self):
        todo = count(self.links, 5, accept={'c'}, leave={'b'})
        made = jobs(todo, {Stock(5.0, 'MS'): Sheet(1000, 500), Stock(8.0, 'MS'): Sheet(1200, 600)}, Profile('p', Margins.all(3)))
        self.assertEqual({str(s): j.wanted for s, j in made.items()}, {'5mm MS': {'a': 10}, '8mm MS': {'c': 15}})
        self.assertTrue(all(run(j, Rectangles()).ok for j in made.values()))
        with self.assertRaisesRegex(OpenError, 'no sheet size'): jobs(todo, {Stock(5.0, 'MS'): Sheet(1000, 500)}, Profile('p'))
        with self.assertRaises(OpenError): jobs(count(link([part('a', 100, 40, None)], []), 1, given={'a': 1}), {}, Profile('p'))

    def test_a_row_without_a_drawing(self):
        l = link([part('a', 100, 40)], [row('1', 100, 40, 2), row('2', 77, 66, 1)])
        with self.assertRaisesRegex(OpenError, '2: in the table, not drawn'): count(l, 1)
        self.assertEqual(len(count(l, 1, leave={'2'})), 1)

    def test_units_of_each_assembly(self):
        l = link([part('a', 100, 40), part('b', 300, 40), part('c', 500, 50)], [but(row('1', 100, 40, 2), group='CF'), but(row('2', 300, 40, 3), group='TN')])
        of = lambda u, **k: {p.name: n for p, n in count(l, u, **k)}
        self.assertEqual(of({'CF': 5, 'TN': 2}, leave={'c'}), {'a': 10, 'b': 6})
        self.assertEqual(of({'TN': 2}, leave={'c'}), {'b': 6})
        self.assertEqual(of({'TN': 2}, given={'c': 4}, groups={'c': 'TN'}), {'b': 6, 'c': 8})
        self.assertEqual(of({'TN': 2}, given={'c': 4}, groups={'c': 'CF'}), {'b': 6})
        with self.assertRaisesRegex(OpenError, 'which assembly'): of({'TN': 2}, given={'c': 4})
        with self.assertRaisesRegex(OpenError, 'no parts to cut for .*CB'): of({'CB': 2}, leave={'c'})
        with self.assertRaisesRegex(ValueError, 'no such assembly'): of({'TN': 2}, given={'c': 4}, groups={'c': 'tn'})
        with self.assertRaisesRegex(ValueError, 'tells the assembly already'): of({'CF': 5}, leave={'c'}, groups={'b': 'CF'})
        for bad in ({}, {'CF': 0}, {'CF': True}):
            with self.assertRaises(ValueError): of(bad, leave={'c'})

    def test_open_in_an_assembly_that_is_not_made(self):
        l = link([part('a', 100, 40), part('b', 300, 40)], [but(row('1', 100, 40, 2), group='CF'), but(row('2', 300, 40, None), group='TN'), but(row('3', 9, 9), group='TN')])
        self.assertEqual(len(count(l, {'CF': 1})), 1)
        with self.assertRaisesRegex(OpenError, 'b: the table has no count / 3: '): count(l, {'CF': 1, 'TN': 1})

    def test_one_part_in_two_assemblies(self):
        l = link([part('a', 100, 40)], [but(row('1', 100, 40, 2), group='CF'), but(row('2', 100, 40, 3), group='TN')])
        of = lambda u, **k: [n for _, n in count(l, u, accept={'a'}, **k)]
        self.assertEqual([of({'CF': 5, 'TN': 2}), of({'CF': 5}), of({'TN': 2}), of(4)], [[16], [10], [6], [20]])
        with self.assertRaisesRegex(OpenError, 'which assembly'): of({'CF': 5}, given={'a': 7})
        l = link([part('a', 100, 40)], [but(row('1', 100, 40, 2), group='CF'), row('2', 100, 40, 3)])
        with self.assertRaisesRegex(OpenError, 'which assembly'): of({'CF': 5, })
        self.assertEqual(of({'CF': 5}, groups={'a': 'CF'}), [25])

    def test_equal_parts_of_two_assemblies(self):
        l = link([part('a', 100, 40, hole=3), part('b', 100, 40)], [but(row('1', 100, 40, 2), group='CF'), but(row('2', 100, 40, 2), group='TN')])
        self.assertEqual([n for _, n in count(l, {'CF': 3, 'TN': 3})], [6, 6])
        with self.assertRaisesRegex(OpenError, 'which assembly'): count(l, {'CF': 3, 'TN': 4})


class Library(unittest.TestCase):
    """Shapes from the component library."""
    SQUARE = [[0, 0], [0, 40], [100, 40], [100, 0], [0, 0]]

    def read(self, rows, shapes, index):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        a, b = os.path.join(d.name, 'i.csv'), os.path.join(d.name, 's.json')
        with open(a, 'w', newline='') as f: w = csv.writer(f); w.writerow(['part_id', 'geom_id', 'geometry_confidence', 'net_area_mm2', 'nest_check']); w.writerows(index)
        with open(b, 'w') as f: json.dump({k: {'outer': o, 'holes': h, 'circles': c} for k, (o, h, c) in shapes.items()}, f)
        return from_library(rows, a, b)

    def test_shapes(self):
        l = self.read([row('1', 100, 40, 2), row('2', 100, 40, 3), row('3', 100, 40, cut=False)], {'g': (self.SQUARE, [[[5, 5], [5, 9], [9, 9], [9, 5]]], [[50, 20, 10]])}, [['1', 'g', 'High', ''], ['2', 'g', 'High', '']])
        self.assertEqual([(k.parts[0].name, k.counts, k.open) for k in l.links], [('1', (2,), ()), ('2', (3,), ())])
        self.assertEqual(len(l.links[0].parts[0].part.holes), 2)
        self.assertAlmostEqual(l.links[0].parts[0].area, 4000 - 16 - 314.159265, 3)
        self.assertEqual([n for _, n in count(l, 10)], [20, 30])

    def test_open(self):
        g = {'g': (self.SQUARE, [], []), 'cut': ([[0, 0], [0, 45], [40, 45], [120, 9], [120, 0]], [], [])}
        for r, i, open_ in ((row('1', 100, 40), ['1', 'g', 'Low', '4000'], ('shape',)), (row('1', 100, 42), ['1', 'g', 'High', ''], ('size',)), (row('1', 100, 40), ['1', 'g', 'High', '3000'], ('area',)), (row('1', 100, 40, area=3000), ['1', 'g', 'High', ''], ('area',)),
                            (row('1', None, None), ['1', 'g', 'High', ''], ('no_size',)), (row('1', 100, 40, None), ['1', 'g', 'High', ''], ('no_count',)), (row('1', 100, 40, doubt='unsure', stock='5mm ?'), ['1', 'g', 'High', ''], ('unsure', 'row_material')),
                            (row('1', 100, 40), ['1', 'g', 'High', '', 'agree'], ()), (row('1', 100, 40), ['1', 'g', 'High', '', 'bbox_agree_area_differs'], ('cut_differs',)),
                            (row('1', 120, 45), ['1', 'cut', 'High', ''], ())):                # its smallest rectangle lies another way than its sides
            self.assertEqual(self.read([r], g, [i]).links[0].open, open_)

    def test_another_stock_in_the_index(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        a, b = os.path.join(d.name, 'i.csv'), os.path.join(d.name, 's.json')
        with open(b, 'w') as f: json.dump({'g': {'outer': self.SQUARE, 'holes': [], 'circles': []}}, f)
        for thick, made_of, open_ in (('5.0', 'M.S', ()), ('', '', ()), ('8.0', 'M.S', ('other_stock',)), ('5', 'S.S', ('other_stock',))):
            with open(a, 'w', newline='') as f: csv.writer(f).writerows([['part_id', 'geom_id', 'geometry_confidence', 'net_area_mm2', 'thk_mm', 'material'], ['1', 'g', 'High', '', thick, made_of]])
            self.assertEqual(from_library([row('1', 100, 40)], a, b).links[0].open, open_)

    def test_without_a_shape(self):
        shapes = {'two': (self.SQUARE, [[[200, 0], [200, 9], [209, 9]]], []), 'bad': (self.SQUARE, [], [[50, 20, 10], [55, 20, 10]])}
        l = self.read([row(n, 100, 40) for n in '12345'], shapes, [['1', '', 'High', ''], ['2', 'gone', 'High', ''], ['3', 'two', 'High', ''], ['4', 'bad', 'High', '']])
        self.assertEqual((l.links, [r.id for r in l.without_part]), ((), list('12345')))
        for n, why in zip('12345', ('no shape for it', 'does not hold', 'outlines, not one', 'not sound', 'no shape for it')): self.assertIn(why, l.reasons[n])
        self.assertIn('not sound', differences(l)[3]['what'])
        with self.assertRaisesRegex(OpenError, 'does not hold'): count(l, 1)
        with self.assertRaisesRegex(TableError, 'two shapes'): self.read([row('1', 100, 40)], shapes, [['1', 'two', 'High', '']] * 2)


class Plans(unittest.TestCase):
    ORDER = {'model': '10001E11M11', 'mo': 'A', 'row': 7, 'open': {'CF': 3, 'TN': 0, 'TC': 2}, 'due_given': dt.date(2026, 3, 1)}

    def plan(self, *orders, **more): return asked({'orders': list(orders), 'undated': [], 'not_in_library': [], 'warnings': [], **more})

    def test_units(self):
        p = self.plan(self.ORDER, {**self.ORDER, 'due_given': dt.date(2026, 3, 5), 'open': {'CF': 4}}, {**self.ORDER, 'model': 'B'}, undated=[{'model': 'C', 'mo': 'x', 'row': 9}])
        self.assertEqual(p.units(), {'10001E11M11': {'CF': 7, 'TC': 2}, 'B': {'CF': 3, 'TC': 2}})
        self.assertEqual(p.units(dt.date(2026, 3, 4))['10001E11M11'], {'CF': 3, 'TC': 2})
        self.assertEqual(p.undated, (('C', 'x', 9),))

    def test_refused(self):
        with self.assertRaisesRegex(ValueError, 'left out'): self.plan(not_in_library=[{}])
        with self.assertRaisesRegex(ValueError, 'line 7'): self.plan({**self.ORDER, 'open': {'CF': 1.5}})
        with self.assertRaisesRegex(ValueError, 'not a plan'): asked({'orders': []})

    def test_needed(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        path = os.path.join(d.name, 't.csv')
        with open(path, 'w', newline='') as f:
            w = csv.writer(f); w.writerow([*LIBRARY, 'plan_group'])
            for id, model, n, cut, group in (('1', '10001E11M11', '2', 'Yes', 'CF'), ('2', '10001E11M11', '', 'Yes', 'CF'), ('3', '10001E11M11', '4', 'Yes', 'TN'), ('4', '10001E11M11', '4', 'No', 'TC'), ('5', '10002E11M11', '1', 'Yes', 'CF')):
                w.writerow([id, model, 'p', '5', '40', '100', '', 'MS', n, cut, 's', group])
        pieces, open_ = needed({'10001E11M11': {'CF': 3, 'TC': 1}, '10002E12M12': {'CF': 1}, '10003E11M11': {'CF': 1}}, path)
        self.assertEqual([(p.row.id, p.units, p.pieces) for p in pieces], [('1', 3, 6)])
        self.assertEqual([x for x, _ in open_], ['2', '10001E11M11', '10002E12M12', '10003E11M11'])
        self.assertIn('10002E11M11', open_[2][1]); self.assertNotIn('revisions', open_[3][1])
        with open(path, 'w', newline='') as f: csv.writer(f).writerows([[*LIBRARY, 'plan_group', 'confidence'], ['1', 'M', 'p', '5', '40', '100', '', 'MS', '2', 'Yes', 's', 'CF', 'Medium (inferred)']])
        pieces, open_ = needed({'M': {'CF': 3}}, path)
        self.assertEqual((pieces[0].pieces, open_), (6, [('1', 'the table itself is not sure of this row')]))

    def test_another_revision(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        path = os.path.join(d.name, 't.csv')
        with open(path, 'w', newline='') as f: csv.writer(f).writerows([LIBRARY, *([str(n), m, 'p', '5', '4', '1', '', 'MS', '1', 'Yes', ''] for n, m in enumerate(('10001E11M11', '10002E11M11')))])
        with self.assertRaisesRegex(TableError, 'other revisions of it: 10002E11M11'): read_parts(path, '10002E12M12')
        self.assertEqual(sorted(read_table(path)), ['10001E11M11', '10002E11M11'])


class Revisions(unittest.TestCase):
    def test_compare(self):
        r = lambda id, w, h, n=1, name=None, design=None, group='CF', **k: but(row(id, w, h, n, **k), name=name or f'n{id}', design=design, group=group)
        a = [r('a1', 100, 40, name='Plate', design='D1'), r('a2', 200, 50, 2, name='Rib  1'), r('a3', 300, 60, 2, name='Beam'), r('a4', 70, 70, name='Lug'), r('a5', 90, 90, name='Foot'), r('a6', None, None, name='Clip'), r('a7', 11, 11, name='Old')]
        b = [r('b1', 100, 40, name='plate', design='D1'), r('b2', 200, 50, 2, name='rib 1', design='D2'), r('b3', 330, 60, 2, name='Beam'), r('b4', 70, 70, 3, name='Lug'), r('b5', 90, 90, name='Base'), r('b6', None, None, name='Clip'), r('b7', 12, 90, name='New'), r('b8', 11, 11, name='Old', group='TN')]
        c = compare(a, b)
        self.assertEqual([(p.a.id, p.b.id) for p in c.one_drawing], [('a1', 'b1')]); self.assertEqual([(p.a.id, p.b.id) for p in c.same_in_table], [('a2', 'b2')])
        self.assertEqual({(p.a.id, p.b.id): p.what for p in c.changed}, {('a3', 'b3'): ('size',), ('a4', 'b4'): ('count',), ('a5', 'b5'): ('name',), ('a6', 'b6'): ('size not known',)})
        self.assertEqual(([x.id for x in c.only_a], [x.id for x in c.only_b]), (['a7'], ['b7', 'b8']))
        with tempfile.TemporaryDirectory() as d:
            with open(write_changes(c, os.path.join(d, 'x.csv')), encoding='utf-8-sig', newline='') as f: self.assertEqual(len(list(csv.DictReader(f))), 9)

    def test_closest_size_of_one_name(self):
        a = [row('1', 100, 40), row('2', 200, 40)]; b = [row('3', 210, 40), row('4', 104, 40)]
        a, b = ([but(x, name='Rib') for x in s] for s in (a, b))
        near = compare([but(row('1', 100, 40, 2), name='Rib')], [but(row('2', 500, 40, 2), name='Rib'), but(row('3', 101.5, 40, 3), name='Rib')])
        self.assertEqual(near.pairs[0].b.id, '3')
        self.assertEqual({(p.a.id, p.b.id) for p in compare(a, b).pairs}, {('1', '4'), ('2', '3')})

    def test_rows_without_a_size(self):
        r = lambda id, stock, n, design=None: but(row(id, None, None, n, stock=stock), name='Clip', design=design)
        c = compare([r('1', '5mm MS', 2), r('2', '3mm MS', 4)], [r('3', '3mm MS', 4), r('4', '5mm MS', 2)])
        self.assertEqual({(p.a.id, p.b.id): p.what for p in c.pairs}, {('1', '4'): ('size not known',), ('2', '3'): ('size not known',)})
        self.assertEqual(len(compare([r('1', '5mm MS', 2, 'D')], [r('2', '5mm MS', 2, 'D')]).one_drawing), 1)

    def test_area(self):
        a, b = (but(row('1', 100, 40, area=x), name='Plate') for x in (4000, 3000))
        self.assertEqual(compare([a], [b]).changed[0].what, ('area',))

    def test_family(self):
        self.assertEqual((family('12345E11M11'), family('other')), ('12345', 'other'))
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        path = os.path.join(d.name, 't.csv')
        with open(path, 'w', newline='') as f: csv.writer(f).writerows([LIBRARY, *([str(n), m, 'p', '5', '4', '1', '', 'MS', '1', 'Yes', ''] for n, m in enumerate(('1E12M11', '1E11M11', '2E11M11')))])
        self.assertEqual(revisions(path), {'1': ['1E11M11', '1E12M11']})


if __name__ == '__main__':
    unittest.main()
