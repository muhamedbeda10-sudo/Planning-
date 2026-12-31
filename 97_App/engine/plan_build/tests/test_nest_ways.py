"""R11 to R13 on the plan's side: the ways the nesting lab lays for a block of a plan become sheets of the plan with every piece on
its row, a program that is cut several times takes pieces of a later day only as a whole, and a block out of time is laid as today."""
import collections, os, sys, tempfile, unittest
from types import SimpleNamespace as NS
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'plan'))
import pandas as pd
import nesting as N, nest_modes as NM, nest_ways as NW
from nestlab.place import EngineError, Rectangles


def row(rid, L, W, qty, **k):
    return dict(dict(rid=rid, model='M', so='S', mo=f'MO{rid}', assy='TC', grp='TC', part=f'plate {rid}', units=0, qty=qty, sheets=qty * L * W / (1220 * 2440), filler=False,
                     pull_from='', L=float(L), W=float(W), area=float(L * W), outline=None, conf='High', src='test'), **k)


class Broken(Rectangles):
    """an engine that fails: killed, or its disk is full"""
    name = 'broken'
    def place(self, *a, **k): raise EngineError('killed')


def block(rows, no_extra=False, ways=None, cache=None, engine=Rectangles):
    """nesting._nest of a block, the ways laid by the lab's rectangles (or given as `ways`)"""
    tmp = cache or tempfile.mkdtemp(prefix='ways_')
    with mock.patch.multiple(N, TRUE_SHAPES=True, _want_true_shapes=lambda *a, **k: False, _patterns_first=lambda lib, R, SW, SH, e, alone, rest: alone,
                             _NSCFG=NS(seed=1), _row=lambda lib, r, t: dict(rows[int(r.rid)]), NSET=dict(N.NSET, sheet_limit='none'), NW=NW, create=True), \
            mock.patch.object(NW.nsa, 'CACHE', tmp), mock.patch.object(NW.nsa, 'nestbolt_version', lambda: 'none'), \
            mock.patch.object(NW, 'Nestbolt', lambda exe: engine()), mock.patch.object(NW, 'solve', ways or NW.solve):
        return N._nest(N.library(), 'D1', 'Bodor 2', 'MS HR', 5.0, '1220x2440', pd.DataFrame({'rid': list(range(len(rows)))}), no_extra=no_extra)


class OnThePlan(unittest.TestCase):
    ROWS = [row(0, 1200, 1500, 5), row(1, 1200, 1500, 4), row(2, 1200, 900, 9, model='M2')]

    def test_every_piece_goes_to_its_row(self):
        bk = block(self.ROWS); ch = bk['nest_choice']
        got = collections.Counter(int(p.key) for b in bk['bins'] for p in b.placed)
        self.assertEqual(got, {0: 5, 1: 4, 2: 9}); self.assertEqual(bk['bad'], [])
        self.assertEqual((ch['sheets'], ch['programs']), (9, 1))                # two rows of one drawing are one program
        self.assertIn('free 9/1', ch['cands'])

    def test_same_ways_from_the_cache(self):
        tmp = tempfile.mkdtemp(prefix='ways_'); a = block(self.ROWS, cache=tmp)
        with mock.patch.object(NW, 'laid', side_effect=AssertionError('laid again')): b = block(self.ROWS, cache=tmp)
        place = lambda bk: [[(p.key, p.x, p.y, p.w, p.h) for p in s.placed] for s in bk['bins']]
        self.assertEqual(place(a), place(b)); self.assertEqual(a['nest_choice']['cands'], b['nest_choice']['cands'])

    def test_an_engine_that_failed_is_not_kept(self):
        tmp = tempfile.mkdtemp(prefix='ways_'); rows = [row(0, 1200, 1500, 5)]; bk = block(rows, cache=tmp, engine=Broken)
        self.assertIn('ways failed', bk['nest_choice']['flag']); self.assertEqual(os.listdir(tmp), [])
        self.assertIn('free 5/1', block(rows, cache=tmp)['nest_choice']['cands'])                # the next build lays it whole

    def test_out_of_time_is_said(self):
        def slow(path, d): raise NW.OutOfTime('the clock')
        bk = block(self.ROWS, ways=slow)
        self.assertNotIn('free', bk['nest_choice']['cands']); self.assertIn('R13', bk['nest_choice']['flag'])
        self.assertTrue(any('R13' in x for x in bk['review']), bk['review'])

    def test_a_way_with_a_fault_is_not_taken(self):
        two = lambda path, d: [('free', 0, [([(n, 10.0, 10.0, 0.0) for n, _, _ in d['parts']], 1)])]      # pieces on each other
        bk = block(self.ROWS, ways=two)
        self.assertNotIn('free', bk['nest_choice']['cands']); self.assertIn('ways failed', bk['nest_choice']['note']); self.assertEqual(bk['bad'], [])


class SamePiecesEveryRun(unittest.TestCase):
    """R12a: 6 sheets that are one program, and a later day with pieces that fit beside them"""
    def pulled(self, *later):
        row_ = lambda d, mo, part, L, W, q: dict(day=d, machine='Bodor 2', mat='MS HR', thk=5.0, size='1220x2440', model='M', so='S', mo=mo, assy='TC', part=part, units=q, qty=q,
                                                 sheets=round(1.15 * q * L * W / (1220 * 2440), 4), net=round(q * L * W / (1220 * 2440), 4), o=0, pc_area=L * W, L=float(L), W=float(W))
        L = pd.DataFrame([row_('01-Dec Tue', 'A', 'big (1200x2000)', 1200, 2000, 6), *(row_('02-Dec Wed', f'B{i}', f'small (1200x{w})', 1200, w, n) for i, (n, w) in enumerate(x if isinstance(x, tuple) else (x, 400) for x in later))])
        with mock.patch.multiple(N, TRUE_SHAPES=False, PULL_SCOPE='any'):
            bl, W, _ = N.build(L, pull=True)
        first = next(b for b in bl if b['day'].startswith('01')); sig = N._gsig(first['rows'])
        self.assertEqual(int(W.qty.sum()), 6 + sum(x[0] if isinstance(x, tuple) else x for x in later))
        return len(first['bins']), len({sig(b) for b in first['bins']}), int(W[W.pull_from != ''].qty.sum())

    def test_all_runs_or_none(self):
        self.assertEqual(self.pulled(6), (6, 1, 6))
        self.assertEqual(self.pulled(8), (6, 1, 6))                             # two stay on their own day
        self.assertEqual(self.pulled(5), (6, 1, 0))                             # not one for every run

    def test_one_run_alone_when_it_saves_a_sheet(self):
        self.assertEqual(self.pulled(1), (6, 2, 1))                             # one program more, and the later day has no sheet left to cut
        self.assertEqual(self.pulled((1, 100), (1, 90), (1, 80)), (6, 2, 3))    # three parts on the same run: one program more, not three
        with mock.patch.object(N.NM, 'worth', lambda: 1): self.assertEqual(self.pulled(1), (6, 1, 0))

    def test_a_filler_goes_on_every_run_or_none(self):
        for n, placed in ((5, 0), (6, 6), (8, 6)):
            bk = block([row(0, 1200, 2000, 6)]); F = pd.DataFrame([dict(rid=9, model='M', so='S', mo='F', assy='TC', part='filler', units=0, qty=n, sheets=0.0, due='2026-12-20',
                                                                       mat='MS HR', thk=5.0, size='1220x2440')])
            shape = dict(L=1200.0, W=300.0, outline=None)
            with mock.patch.object(N, 'group_of', lambda r: 'TC'), mock.patch.object(N, '_row', lambda lib, r, t: row(9, 1200, 300, int(r.qty))):
                got = N.fill_free(NS(shape=lambda r, g: shape), [bk], F)
            self.assertEqual((int(got.qty.sum()) if len(got) else 0, len(N.same_program(bk))), (placed, 1))


class PickedBatch(unittest.TestCase):
    def test_the_edge_with_fewer_sheets(self):
        """D211: the picked batch at the edge that needs fewer sheets, whichever edge was tried first; a tie keeps the usual edge (NR23)"""
        c = lambda name, n, p, **k: dict(name=name, sheets=n, programs=p, bins=[], **k)
        lay = lambda e, *cs: dict(edge=e, base=c('hybrid', 10, 9), cands=list(cs), err=[], flag='')
        lays = [lay(3.0, c('unit_repeat_3', 30, 1, batch=3)), lay(0.5, c('unit_repeat_3', 10, 1, batch=3))]
        got, ch = N._choose(lays); self.assertEqual((got['lay']['edge'], ch['sheets']), (0.5, 10))
        far = [lay(3.0, c('unit_repeat_3', 12, 1, batch=3)), lay(0.5, c('unit_repeat_3', 12, 1, batch=3))]; far[1]['base']['sheets'] = 8
        self.assertEqual(N._choose(far, no_extra=True)[1]['sheets'], 8)         # a batch that may not be taken does not pick the edge
        with mock.patch.object(N, '_length', lambda c: 0):
            got, _ = N._choose([lay(3.0, c('free', 10, 5)), lay(0.5, c('free', 10, 1))]); self.assertEqual(got['lay']['edge'], 3.0)


class SlantedPart(unittest.TestCase):
    def test_a_piece_laid_along_its_slant_says_its_turn(self):
        """the release check turns a piece back by it and finds the part's own size"""
        g = NW.shapely.Polygon([(0, 0), (90, 0), (100, 20), (20, 60)]); L, W = 100, 60
        a, b = NW._sheet([('s0', 100, 100, 26.565), ('s0', 400, 100, 90.0)], {'s0': g}, 1220, 2440, 3.0).placed
        x0, y0, x1, y1 = NW.affinity.rotate(a.geom, -a.angle, origin='centroid').bounds
        self.assertGreater(abs(max(a.w, a.h) - L), 1); self.assertAlmostEqual(max(x1 - x0, y1 - y0), L, 3); self.assertAlmostEqual(min(x1 - x0, y1 - y0), W, 3)
        self.assertFalse(hasattr(b, 'angle'))


class LaidAgain(unittest.TestCase):
    """D257: a sheet that got its pieces one by one (pulled ahead, a filler) is laid again whole, in rows"""
    ROWS = [row(0, 1800, 900, 1), row(1, 200, 100, 4), row(2, 200, 100, 8, pull_from='D2')]
    LOOSE = [(910, 10, 1), (910, 700, 0), (1010, 220, 0), (30, 1830, 1), (400, 1900, 0), (700, 2100, 1), (910, 1200, 1), (1000, 1500, 0), (300, 2200, 1), (30, 2300, 0), (500, 2230, 1), (1000, 2300, 0)]

    def sheet(self, **k):
        b = N.ne.Bin(1220, 2440, m=3.0); one = lambda key, x, y, w, h: b.placed.append(N.ne.Placed(key, x, y, w, h, False)); one(0, 3, 3, 900, 1800)
        for n, (x, y, t) in enumerate(self.LOOSE): one(1 if n < 4 else 2, x, y, *((100, 200) if t else (200, 100)))
        return N._finish(dict(dict(day='D1', machine='Bodor 2', mat='MS HR', thk=5.0, size='1220x2440', W=1220, H=2440, rows=pd.DataFrame(self.ROWS), bins=[b], U=0.8, usrc='', edge=3.0,
                                   nest_choice=dict(layout='rows'), own=frozenset({0, 1})), **k))

    def again(self, bk, rows='2', engine=Rectangles):
        with mock.patch.multiple(N, TRUE_SHAPES=True, _NSCFG=NS(seed=1)), mock.patch.object(NW.nsa, 'CACHE', tempfile.mkdtemp(prefix='ways_')), mock.patch.object(NW.nsa, 'nestbolt_version', lambda: 'none'), \
                mock.patch.object(NW, 'Nestbolt', lambda exe: engine()), mock.patch.dict(os.environ, NEST_ROWS=rows):
            return N.lay_again(bk)

    def test_the_small_parts_come_together(self):
        bk = self.sheet(); self.assertEqual(bk['bad'], []); was = bk['bins'][0]; self.assertEqual(self.again(bk), 1); now = bk['bins'][0]
        self.assertEqual(collections.Counter(int(p.key) for p in now.placed), {0: 1, 1: 4, 2: 8}); self.assertEqual(bk['bad'], [])
        self.assertGreater(N._end(now), N._end(was) + 0.05)
        small = [(p.x, p.y, p.x + p.w, p.y + p.h) for p in now.placed if p.w * p.h < 30000]; parts = N.NT._parts([N.NT.box(*b) for b in small], range(len(small)), 1.0)
        self.assertLessEqual(parts, 2)

    def test_an_error_leaves_the_sheet_and_the_build_goes_on(self):
        bk = self.sheet(); was = bk['bins'][0]
        with mock.patch.object(NW, 'once_more', side_effect=ValueError('a shape')): self.assertEqual(self.again(bk), 0)
        self.assertIs(bk['bins'][0], was); self.assertIn('ValueError', bk['engine_note'])

    def test_what_stays_as_it_lies(self):
        for k in (dict(closed=True), dict(own=frozenset({0, 1, 2}))): bk = self.sheet(**k); was = bk['bins'][0]; self.assertEqual(self.again(bk), 0); self.assertIs(bk['bins'][0], was)       # a wish; no piece came after its nest
        bk = self.sheet(); bk['bins'][0].program = 'P1'; self.assertEqual(self.again(bk), 0)                            # an operator program
        self.assertEqual(self.again(self.sheet(), rows='0'), 0)                                                       # the way in rows is off

if __name__ == '__main__':
    unittest.main()
