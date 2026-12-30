"""B1: the true-shape nest cache goes by the shapes and their quantities, not by the rows' ids. The same kit under other row
ids (the next day, another plan) is one nest: solved once, and the layout that comes back names the rows that asked.
Usage: python -m pytest 97_App/engine/plan_build/tests/test_nest_cache_by_shape.py"""
import os, sys, tempfile, unittest
from unittest import mock
import pandas as pd
from shapely import affinity
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'plan'))
import nest_hybrid as HY, nest_sparrow_adapter as nsa, stage_clock

SW, SH = 1220, 2440
TRI = dict(outer=[[0, 0], [400, 0], [0, 300]], holes=[])
ELL = dict(outer=[[0, 0], [500, 0], [500, 100], [100, 100], [100, 300], [0, 300]], holes=[])
HOLED = dict(outer=[[0, 0], [400, 0], [0, 300]], holes=[[[50, 50], [100, 50], [100, 100], [50, 100]]])
HAIR = dict(outer=[[0, 0], [400, 0], [0, 300.0003]], holes=[])      # a third of a micron: the same shape to the eye, not to the solver
O = dict(tri=TRI, ell=ELL, holed=HOLED, hair=HAIR)


def rows(*r):
    """r = (rid, outline or None, L, W, pieces)"""
    return pd.DataFrame([dict(rid=i, outline=o, L=float(l), W=float(w), qty=q) for i, o, l, w, q in r])


DAY1 = rows((3, 'tri', 400, 300, 4), (4, 'ell', 500, 300, 2), (9, None, 600, 200, 3))
DAY2 = rows((58, 'tri', 400, 300, 4), (60, 'ell', 500, 300, 2), (71, None, 600, 200, 3))      # the same kit: other ids


def in_a_row(qty, types, W, H, cfg, log=None, pip=None):
    """a solver for the tests: the pieces one after the other along the sheet, a new sheet when it is full"""
    sheets, x = [[]], cfg.edge
    for k in sorted(qty, key=lambda k: (len(k), k)):
        for _ in range(qty[k]):
            g = types[k].poly; w = g.bounds[2]
            if x + w > max(W, H) - cfg.edge: sheets.append([]); x = cfg.edge
            sheets[-1].append((k, affinity.translate(HY.solid(types[k]), x, cfg.edge))); x += w + 1
    return dict(sheets=sheets, bad=[])


class ByShape(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.log = os.path.join(self.tmp.name, 'count')
        self.solver = mock.Mock(side_effect=in_a_row)
        for p in (mock.patch.object(nsa, 'CACHE', self.tmp.name), mock.patch.object(HY, 'hybrid', self.solver),
                  mock.patch.object(nsa, 'nestbolt_version', lambda: 'test'), mock.patch.dict(os.environ, NEST_COUNT=self.log)):
            p.start(); self.addCleanup(p.stop)
        self.cfg = HY.Cfg(gap=0.0, edge=3.0)

    def nest(self, R, **kw): return nsa.nest_rows(R, SW, SH, O, kw.get('cfg', self.cfg))
    def path(self, R, sw=SW, cfg=None): return nsa.cache_path(R, sw, SH, O, cfg or self.cfg)

    def test_the_same_kit_under_other_ids_is_not_solved_again(self):
        self.assertEqual(self.path(DAY1), self.path(DAY2))
        a, b = self.nest(DAY1), self.nest(DAY2)
        self.assertEqual(self.solver.call_count, 1)
        self.assertEqual(stage_clock.counts(self.log)[:3], (1, 0, 0))      # one solve; its own nest again is no hit of an earlier stage
        self.assertEqual([[p.geom.wkt for p in s.placed] for s in a], [[p.geom.wkt for p in s.placed] for s in b])      # the same sheets
        to = {3: 58, 4: 60, 9: 71}                                         # row of day 1 -> the row of day 2 with that shape
        self.assertEqual([[to[p.key] for p in s.placed] for s in a], [[p.key for p in s.placed] for s in b])
        got = pd.Series([p.key for s in b for p in s.placed]).value_counts().to_dict()
        self.assertEqual(got, {71: 3, 60: 2, 58: 4})

    def test_the_solver_never_sees_a_row_id(self):
        self.nest(DAY1); self.assertEqual(sorted(self.solver.call_args.args[0]), ['0000', '0001', '0002'])      # and they sort as the rows do, as text too: the solver's own ties go as they always went

    def test_two_rows_of_one_shape_and_quantity_keep_their_own_pieces(self):
        R = rows((5, 'tri', 400, 300, 2), (8, 'tri', 400, 300, 2), (6, 'tri', 400, 300, 1))
        got = pd.Series([p.key for s in self.nest(R) for p in s.placed]).value_counts().to_dict()
        self.assertEqual(got, {5: 2, 8: 2, 6: 1})

    def test_what_changes_the_nest_changes_the_file(self):
        base = self.path(DAY1)
        other = dict(quantity=rows((3, 'tri', 400, 300, 5), (4, 'ell', 500, 300, 2), (9, None, 600, 200, 3)),
                     hole=rows((3, 'holed', 400, 300, 4), (4, 'ell', 500, 300, 2), (9, None, 600, 200, 3)),
                     size=rows((3, 'tri', 404, 300, 4), (4, 'ell', 500, 300, 2), (9, None, 600, 200, 3)),
                     hair=rows((3, 'hair', 400, 300, 4), (4, 'ell', 500, 300, 2), (9, None, 600, 200, 3)),      # else the nest would hang on who asked first
                     swapped=rows((3, 'tri', 400, 300, 2), (4, 'ell', 500, 300, 4), (9, None, 600, 200, 3)))      # the quantities change places
        for why, R in other.items(): self.assertNotEqual(self.path(R), base, why)
        self.assertNotEqual(self.path(DAY1, sw=1500), base)
        self.assertNotEqual(self.path(DAY1, cfg=HY.Cfg(gap=0.0, edge=0.5)), base)

    def test_a_nest_that_failed_is_not_kept(self):
        self.solver.side_effect = RuntimeError('no')
        for R in (DAY1, DAY2):
            with self.assertRaises(RuntimeError): self.nest(R)
        self.assertEqual(self.solver.call_count, 2); self.assertEqual(stage_clock.counts(self.log)[:3], (2, 2, 0))


@unittest.skipUnless(os.path.isfile(HY.EXE), 'Nestbolt is not here')
class RealSolver(unittest.TestCase):
    def test_the_second_day_starts_no_solver(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(nsa, 'CACHE', d):
            cfg = HY.Cfg(gap=0.0, edge=3.0, seconds=1.0)
            a = nsa.nest_rows(DAY1, SW, SH, O, cfg)
            with mock.patch.object(HY, 'nestbolt', side_effect=AssertionError('the solver was started')): b = nsa.nest_rows(DAY2, SW, SH, O, cfg)
        self.assertEqual(len(a), len(b)); self.assertEqual({p.key for s in b for p in s.placed}, {71, 58, 60})


if __name__ == '__main__':
    unittest.main()
