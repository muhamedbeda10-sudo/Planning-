"""D5 to D7 on the component library and the weekly plan of the repository. No model is named here: the one with the fewest open
parts is taken. The planner's reader of the plan is used as it is."""
import glob
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(HERE)), 'scheduler'))

import openpyxl                                                        # noqa: E402
import weekly_plan                                                     # noqa: E402
from nestlab.demand import OpenError, asked, compare, count, from_library, jobs, needed, read_table, revisions          # noqa: E402
from nestlab.place import Rectangles, run, with_room                   # noqa: E402
from nestlab.rules import Margins, Profile, Sheet                      # noqa: E402

ROOT = os.path.join(HERE, *['..'] * 4)
LIBRARY = os.path.join(ROOT, '10_TX_Library')
TABLE, INDEX, SHAPES = (os.path.join(LIBRARY, *p) for p in (('tx_cut_parts.csv',), ('geometry', 'tx_part_geometry_index.csv'), ('geometry', 'tx_geometry.json')))
PLAN = sorted(glob.glob(os.path.join(ROOT, '97_App', 'engine', 'plan_build', 'inputs', 'uploads', '*', 'WEEK*PLAN.xlsx')))


class Library(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = read_table(TABLE)
        cls.links = {m: from_library(rows, INDEX, SHAPES) for m, rows in cls.table.items()}

    def test_every_row_once(self):
        for m, l in self.links.items():
            self.assertEqual(sorted([k.rows[0].id for k in l.links] + [r.id for r in l.without_part]), sorted(r.id for r in self.table[m] if r.cut))
            self.assertEqual(set(l.reasons), {r.id for r in l.without_part})

    def test_an_order_of_the_most_complete_model(self):
        """Refused while a part is open; what is settled is laid without a violation, every piece."""
        share = lambda l: sum(k.settled for k in l.links) / max(1, len(l.links) + len(l.without_part))
        l = max(self.links.values(), key=share)
        self.assertGreater(share(l), 0.9)
        open_ = {p.name for k in l.links if not k.settled for p in k.parts} | {r.id for r in l.without_part}
        if open_:
            with self.assertRaises(OpenError): count(l, 5)
        todo = count(l, 5, leave=open_)
        self.assertEqual(sum(n for _, n in todo), 5 * sum(k.counts[0] for k in l.links if k.settled))
        long, wide = max(p.length for p, _ in todo) + 10, max(p.width for p, _ in todo) + 10
        for j in jobs(todo, {p.stock: Sheet(long, wide) for p, _ in todo}, Profile('p', Margins.all(3.0))).values():
            r = run(with_room(j, 0.5), Rectangles())
            self.assertTrue(r.ok, r.record())

    def test_revisions(self):
        for models in revisions(TABLE).values():
            for a, b in zip(models, models[1:]):
                c = compare(self.table[a], self.table[b])
                self.assertEqual(sorted([p.a.id for p in c.pairs] + [r.id for r in c.only_a]), sorted(r.id for r in self.table[a] if r.cut))
                self.assertEqual(sorted([p.b.id for p in c.pairs] + [r.id for r in c.only_b]), sorted(r.id for r in self.table[b] if r.cut))
                back = compare(self.table[b], self.table[a])
                self.assertEqual([len(x) for x in (c.one_drawing, c.same_in_table, c.changed)], [len(x) for x in (back.one_drawing, back.same_in_table, back.changed)])
            same = compare(self.table[models[0]], self.table[models[0]])
            self.assertFalse(same.only_a or same.only_b or [p for p in same.changed if set(p.what) - {'size not known', 'count'}])


@unittest.skipUnless(PLAN, 'no weekly plan in the repository')
class WeeklyPlan(unittest.TestCase):
    def test_units(self):
        read = weekly_plan.read_weekly_plan(PLAN[-1])
        units = asked(read).units()
        sheet = openpyxl.load_workbook(PLAN[-1], data_only=True)[read['sheet']]
        days = {'CF': 0, 'TC': 0, 'TN': 0, 'CB': 0}
        head = next(r for r in sheet.iter_rows() if [c.value for c in r].count('CF') > 1)
        for c in head:                                                 # the plan's own cells, added up without its reader
            if c.value in days: days[c.value] += sum(sheet.cell(r, c.column).value or 0 for r in range(head[0].row + 2, sheet.max_row + 1) if str(sheet.cell(r, 1).value or '').strip())
        carried = {g: sum(o['open'].get(g, 0) for o in read['orders'] if o['kind'] != 'day') for g in days}
        self.assertEqual({g: sum(u.get(g, 0) for u in units.values()) for g in days}, {g: days[g] + carried[g] for g in days})
        pieces, open_ = needed(units, TABLE)
        self.assertTrue(pieces)
        table = read_table(TABLE)
        for m, by in units.items():                                    # every row of every assembly that is asked for: counted or open
            for g, n in by.items():
                rows = [r for r in table.get(m, ()) if r.cut and r.group == g]
                got = {p.row.id: p.pieces for p in pieces if p.model == m and p.row.group == g}
                self.assertEqual(got, {r.id: n * r.count for r in rows if r.count is not None})
                if len(got) < max(1, len(rows)): self.assertTrue([x for x, _ in open_ if x == m or x in {r.id for r in rows}])


if __name__ == '__main__':
    unittest.main()
