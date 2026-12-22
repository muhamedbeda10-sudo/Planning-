"""D1 to D4 on real orders: drawings, the part tables of the repository and the programs really cut. The drawings and programs
are private; this file names none of them. An order is a folder whose programs are called <model>-<units>U-<thickness>. Runs
only with NESTLAB_FIXTURES (see test_g1_factory.py)."""
import glob
import math
import os
import re
import sys
import unittest
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

from cypnest import programs                                           # noqa: E402
from nestlab.demand import TableError, count, differences, drawn, jobs, link, read_parts          # noqa: E402
from nestlab.geometry import Stock, connect, identify, measure, propose, read_drawing, recognise   # noqa: E402
from nestlab.place import Rectangles, run, with_room                   # noqa: E402
from nestlab.rules import Margins, Profile                             # noqa: E402
from test_g1_factory import FIXTURES                                   # noqa: E402

ROOT = os.path.join(HERE, *['..'] * 4)
TABLES = [os.path.join(ROOT, '10_TX_Library', 'tx_cut_parts.csv'), os.path.join(ROOT, '97_App', 'engine', 'plan_build', 'inputs', 'part_master', 'tx_cut_parts.csv')]


def orders():
    """{(model, units): (complete drawing, {drawing: thickness its folder says}, {program: thickness})}"""
    out = {}
    for path in sorted(glob.glob(os.path.join(glob.escape(FIXTURES), '**', '*.nsds'), recursive=True)):
        name = os.path.basename(path)
        model, units, mm = re.match(r'(\w+)', name)[1], re.search(r'(\d+)U', name), re.search(r'(\d+)\s*mm', name)
        _, _, cut = out.setdefault((model, int(units[1])), ({}, {}, {}))
        older = next((p for p in cut if os.path.basename(p) == name), None)                            # a copy of a program: the larger one is the whole one
        if older and os.path.getsize(older) >= os.path.getsize(path): continue
        cut.pop(older, None)
        cut[path] = float(mm[1])
    for (model, _), (whole, single, cut) in out.items():
        top = os.path.commonpath(list(cut))
        while not glob.glob(os.path.join(glob.escape(top), '*.dwg')): top = os.path.dirname(top)
        whole.update({p: None for p in glob.glob(os.path.join(glob.escape(top), '*.dwg'))})
        folder = {os.path.dirname(p): t for p, t in cut.items()}
        single.update({p: folder.get(os.path.dirname(p)) for p in sorted(glob.glob(os.path.join(glob.escape(top), '**', '*.dwg'), recursive=True)) if p not in whole})
    return out


def load(path): return measure(recognise(connect(read_drawing(path))))


def was_cut(path):
    """Each piece of a program: (area, number of holes) -> times cut; and the sheet."""
    out, sheet = Counter(), None
    for _, n, l in programs(path):
        sheet = l.sheet
        for p in l.pieces: out[round(p.shape.polygon.area), len(p.shape.polygon.interiors)] += n
    return out, sheet


def order(key, whole, single, cut, tables):
    """The drawn parts, and how many of each were cut for a unit."""
    paths = [*whole, *single]
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool: sheets, done = list(pool.map(load, paths)), list(pool.map(was_cut, cut))
    told = {os.path.basename(p): Stock(t, None) for p, t in single.items() if t}
    parts = drawn(identify(sheets), [propose(s) for s in sheets], stocks=told)
    seen = {}
    for (pieces, _), mm in zip(done, cut.values()):
        # a program may be cut for a few units more or less than the order, or be made for one unit only
        whole_order = all(abs(c / key[1] - round(c / key[1])) <= 0.04 * round(c / key[1]) for c in pieces.values())
        units = key[1] if whole_order else math.gcd(*pieces.values())
        for p in parts:
            if p.stock and p.stock.thickness == mm:
                n = sum(c for (area, holes), c in pieces.items() if holes == len(p.part.holes) and abs(area - p.area) <= 3 + 1e-4 * p.area)
                if n: seen[p.name] = seen.get(p.name, 0) + (round(n / units) if whole_order else n / units)
    rows = {}
    for t in tables:
        try: rows[t] = read_parts(t, key[0])
        except TableError: pass
    return parts, seen, rows, {mm: s for (_, s), mm in zip(done, cut.values())}


@unittest.skipUnless(FIXTURES and os.path.isdir(FIXTURES), 'NESTLAB_FIXTURES is not set: no private drawings to read')
class RealOrders(unittest.TestCase):
    def test_every_order(self):
        for key, (whole, single, cut) in orders().items():
            with self.subTest(units=key[1]):
                parts, seen, rows, sheets = order(key, whole, single, cut, TABLES)
                self.assertTrue(rows); self.assertTrue(seen)
                for table in rows.values():
                    links = link(parts, table)
                    names = [p.name for k in links.links for p in k.parts] + [p.name for p in links.without_row]
                    self.assertEqual(sorted(names), sorted(p.name for p in parts))                     # every part once
                    ids = [r.id for k in links.links for r in k.rows] + [r.id for r in links.without_part]
                    self.assertEqual(sorted(ids), sorted(r.id for r in table if r.cut))                # every row once
                    lines = differences(links, seen)
                    for k in links.links:                                                              # what is settled was cut that often, or is in the list
                        for p, n in zip(k.parts, k.counts):
                            if k.settled and p.name in seen and seen[p.name] != n: self.assertTrue(any(p.name in x['drawn as'] for x in lines))
                    sure = {p.name for k in links.links if k.settled for p in k.parts}
                    todo = count(links, key[1], leave=set(names) - sure | {r.id for r in links.without_part})
                    self.assertEqual(len(todo), len(sure))
                    if not todo: continue
                    size = {p.stock: sheets[p.stock.thickness] for p, _ in todo}
                    for j in jobs(todo, size, Profile('p', Margins.all(3.0))).values():
                        r = run(with_room(j, 0.5), Rectangles())
                        self.assertTrue(r.ok, r.record())


if __name__ == '__main__':
    unittest.main()
