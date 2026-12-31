# A nest changed by hand (D255): the moves, the one check, a free nesting's files made again, and a plan's block that a hand laid. Parts are made up.
import copy, json, os, random, subprocess, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan'))
import hand_nest as HN
import hand_ops as HO
import shapely
from shapely.geometry import Polygon

SQ = lambda a, b, x=0, y=0: [(x, y), (x + a, y), (x + a, y + b), (x, y + b)]


def part(no, pts, holes=(), circles=()):
    P = shapely.orient_polygons(Polygon(pts, holes)); r = lambda q: [list(map(float, c)) for c in q.coords][:-1]
    return dict(no=no, out=r(P.exterior), holes=[r(h) for h in P.interiors], circles=list(circles), area=P.area, apart=0.0, exact=True, label=[0, 0, 1])


def row(no, name, L, W, qty, outline=''): return dict(no=no, part=name, L=L, W=W, qty=qty, outline=outline, model='M', assy='T', group='')


def block():
    """plates, triangles and a frame with a window on 1220 x 2440, cut twice"""
    return dict(tab='B', i=1, day='Free', machine='Bodor', material='MS', thk=4.0, size='1220x2440', W=2440, H=1220, edge=3.0,
                rows=[row(1, 'plate', 600, 400, 6), row(2, 'triangle', 300, 300, 6, 't'), row(3, 'frame', 500, 500, 2, 'f')],
                parts=[part(1, SQ(600, 400)), part(2, [(0, 0), (300, 0), (0, 300)]), part(3, SQ(500, 500), [SQ(320, 320, 90, 90)[::-1]])],
                sheets=[dict(runs=2, pieces=[[0, 3, 3, 0], [0, 603, 3, 0], [0, 1203, 3, 0], [1, 3, 403, 0], [1, 303, 403, 0], [2, 900, 500, 0], [1, 990, 590, 0]])])


def board():
    D = block(); return D, HO.Board(D, HN.clean(D, D['sheets']))


def judged(D, sheets):
    s = HN.clean(D, sheets); return HN.judge(D, s, HN.laid(D, s))


class RoundHoles(unittest.TestCase):
    """the round holes that a learned outline keeps beside its shape go into the file with a sheet that a hand laid"""
    PL = [(0, 0), (600, 0), (600, 400), (200, 400), (0, 100)]          # lies alike in one turn only

    def holes(self, b, k):
        import nest_dxf
        g, C = nest_dxf._placed_shape(b.placed[k], None); self.assertTrue(all(g.contains(shapely.Point(x, y).buffer(r)) for x, y, r in C)); return sorted((round(shapely.Point(x, y).distance(g.exterior), 1), round(r, 2)) for x, y, r in C)

    def test_they_go_with_the_piece(self):
        import nest_dxf, pandas as pd
        D = dict(block(), rows=[row(1, 'plate', 400, 600, 3, 'cyp:P')], parts=[part(1, self.PL, circles=[[30, 80, 7], [550, 350, 9]])], sheets=[dict(runs=1, pieces=[[0, 3, 3, 0], [0, 1100, 3, 90], [0, 2000, 900, 201.5]])])
        S = HN.clean(D, D['sheets']); b = HN.laid(D, S)[0][0][0]; was = self.holes(b, 0); self.assertEqual(len(was), 2)
        for k in (1, 2): self.assertEqual(self.holes(b, k), was)
        ring = [[y, x] for x, y in self.PL]; O = {'cyp:P': dict(bbox=[400.0, 600.0], outer=ring + ring[:1], holes=[], circles=[[80, 30, 7], [350, 550, 9]])}
        with mock.patch('nest_ways._polygon', return_value=HN._plan_poly(D['parts'][0])):
            bins, left, why = HN.cover(HN.entry(D, S), pd.DataFrame([dict(rid=1, no=1, qty=3, outline='cyp:P', L=400.0, W=600.0, part='plate')]), 1220, 2440, 3.0, O)
        self.assertEqual((len(bins), left), (1, {}), why); self.assertEqual([self.holes(bins[0], k) for k in range(3)], [was] * 3)
        self.assertEqual(why, [])
        for C in ([[80, 60, 7], [350, 550, 9]], [], [[80, 30, 7], [350, 550, 9], [200, 420, 5]], [[80, 30, 11], [350, 550, 9]]):          # corrected in the library since: moved, gone, one more, larger
            with mock.patch('nest_ways._polygon', return_value=HN._plan_poly(D['parts'][0])):
                bins, left, why = HN.cover(HN.entry(D, S), pd.DataFrame([dict(rid=1, no=1, qty=3, outline='cyp:P', L=400.0, W=600.0, part='plate')]), 1220, 2440, 3.0, {'cyp:P': dict(O['cyp:P'], circles=C)})
            want = sorted((round(shapely.Point(x, y).distance(shapely.Polygon(ring).exterior), 1), round(r, 2)) for x, y, r in C)
            self.assertEqual(([self.holes(bins[0], k) for k in range(3)], left), ([want] * 3, {})); self.assertIn('other holes today', why[0])


class NarrowEdge(unittest.TestCase):
    """a full sheet whose edge the nesting made narrower (nest_tidy.press, NR23): it could not be saved, nor any other sheet of its block"""
    def doc(self):
        D = block(); D['sheets'] = [dict(runs=1, pieces=D['sheets'][0]['pieces']), dict(runs=1, edge=1.0, pieces=[[k, x - 2, y - 2, a] for k, x, y, a in D['sheets'][0]['pieces']])]; return D

    def test_the_edge_of_a_sheet_is_read_from_its_pieces(self):
        at = lambda x, e=3.0: HN._own_edge([shapely.box(x, 10, 100, 100)], 1220, 2440, e)
        self.assertEqual([at(x) for x in (3, 2.97, 2.4, 1.99, 1, 0.5, 0.2, 50)], [3, 3, 2, 2, 1, 0.5, 0.5, 3]); self.assertEqual((at(0.5, 0.5), at(9, 0.5)), (0.5, 0.5))

    def test_a_block_with_such_a_sheet_is_saved_and_kept(self):
        import pandas as pd
        D = self.doc(); S = HN.clean(D, D['sheets']); self.assertEqual([s['edge'] for s in S], [3.0, 1.0]); bins = HN.laid(D, S)
        self.assertEqual(HN.judge(D, S, bins)[0], []); self.assertEqual([lays[0][0].m for lays in bins], [3.0, 1.0])
        old = HN.clean(D, [dict(s, edge=3.0) for s in S]); base = dict(lay=[(lays[0][0], 1) for lays in HN.laid(D, S)])          # a draft from before the sheets had an edge of their own
        for b, _ in base['lay']: b.hand = False
        for k, t in enumerate(D['sheets']): t['lay'] = [k]
        self.assertEqual(HN.judge(D, old, HN.laid(D, old, base))[0], []); self.assertEqual([s['edge'] for s in HN.entry(D, old)['sheets']], [3.0, 1.0]); self.assertIsNone(HO.Board(D, old).fault(1)); self.assertIn('10 mm', HO.Board(D, HN.clean(D, [dict(s, edge=10.0) for s in S])).fault(1))
        near = copy.deepcopy(D['sheets']); near[0]['pieces'][0][1] = 1.0; T = HN.clean(D, near)
        self.assertEqual({(f['code'], f['sheet']) for f in HN.judge(D, T, HN.laid(D, T))[0]} - {('overlap', 0)}, {('edge', 0)})
        for e in (0.5, 0.9):
            with self.assertRaises(HN.Fault): HN.clean(D, [dict(S[0], edge=e)])
        R = pd.DataFrame([dict(rid=r['no'], no=r['no'], qty=r['qty'], outline=r['outline'], L=r['L'], W=r['W'], part=r['part']) for r in D['rows']])
        with mock.patch('nest_ways._polygon', side_effect=lambda O, r: HN._plan_poly(D['parts'][int(r.no) - 1])), mock.patch.object(HN, '_today', side_effect=lambda mine, c, *a: (mine, [], True, 0.0)):
            got, left, why = HN.cover(HN.entry(D, S), R, 1220, 2440, 3.0, {})
        self.assertEqual((sorted(b.m for b in got), left, why), ([1.0, 3.0], {}, []))


class Moves(unittest.TestCase):
    def setUp(self): self.D, self.B = board()

    def at(self, i): return next(p for s in self.B.S for p in s['pieces'] if p[4]['id'] == i)
    def do(self, **op): return self.B.do(op)
    def box(self, i): return tuple(round(v, 2) for v in self.B.poly(self.at(i)).bounds)

    def test_a_piece_is_pushed_until_it_touches(self):
        self.do(op='move', id=4, to=[300, 900]); self.do(op='push', id=4, way='left'); self.assertAlmostEqual(self.box(4)[0], 3, places=1)
        self.do(op='push', id=4, way='up'); self.assertAlmostEqual(self.box(4)[1], 403, places=1); self.assertIsNone(self.B.fault(0))

    def test_what_would_lie_on_another_is_refused_and_nothing_moved(self):
        was = copy.deepcopy(self.B.S)
        with self.assertRaises(HO.No): self.do(op='move', id=4, to=[300, 3])
        self.assertEqual(self.B.S, was)

    def test_near_takes_it_to_the_closest_place_that_is_free(self):
        self.do(op='move', id=4, to=[610, 380], near=True); self.assertIsNone(self.B.fault(0)); self.assertAlmostEqual(self.box(4)[1], 403, delta=0.5)

    def test_against_shares_the_cut(self):
        self.do(op='move', id=6, by=[100, 50]); self.do(op='against', id=6, to=3, side='below')
        a, b = self.B.poly(self.at(3)), self.B.poly(self.at(6)); self.assertLess(a.distance(b), 0.02); self.assertLess(a.intersection(b).area, 1)

    def test_a_locked_piece_stays(self):
        self.do(op='lock', id=1); was = list(self.at(1))
        with self.assertRaisesRegex(HO.No, 'lock'): self.do(op='move', id=1, by=[10, 0])
        self.do(op='press', program=1); self.assertEqual(self.at(1)[:4], was[:4]); self.do(op='unlock', id=1)

    def test_the_only_program_is_cleared_and_stays_empty(self):
        self.do(op='drop', program=1); self.assertEqual([(s['runs'], s['pieces']) for s in self.B.S], [(2, [])]); self.assertEqual(self.B.tray(), {1: 6, 2: 6, 3: 2}); self.do(op='finish', new=5); self.assertEqual(self.B.tray(), {})

    def test_a_group_moves_together(self):
        self.do(op='group', ids=[4, 5]); a, b = self.box(4), self.box(5); self.do(op='move', id=4, by=[0, 200]); c, d = self.box(4), self.box(5)
        self.assertEqual((round(c[1] - a[1]), round(d[1] - b[1])), (200, 200))

    def test_off_and_laid_again_the_count_holds(self):
        self.do(op='off', id=5); self.assertEqual(self.B.tray(), {2: 2})                 # the program is cut twice
        self.do(op='finish', new=1); self.assertEqual(self.B.tray(), {}); self.assertEqual(judged(self.D, self.B.S)[0], [])

    def test_what_is_laid_by_itself_touches_a_neighbour_or_keeps_a_way_off(self):
        self.do(op='off', id=5); self.do(op='fill', program=1); G = [self.B.poly(p) for p in self.B.S[0]['pieces']]; self.assertEqual(self.B.tray(), {})
        self.assertFalse([d for a in G[:-1] if 0.03 < (d := a.distance(G[-1])) < 1.9])

    def test_some_runs_are_split_off_and_changed_alone(self):
        self.do(op='split', program=1, runs=1); self.assertEqual([s['runs'] for s in self.B.S], [1, 1])
        ids = [p[4]['id'] for s in self.B.S for p in s['pieces']]; self.assertEqual(len(ids), len(set(ids))); self.assertEqual(self.B.tray(), {})

    def test_room_between_pieces_is_laid_out_and_a_sheet_too_full_is_left(self):
        self.do(op='rules', program=1, common=False, gap=5); self.do(op='spread', program=1); self.assertIsNone(self.B.fault(0)); G = [self.B.poly(p) for p in self.B.S[0]['pieces']]
        self.assertGreaterEqual(min(a.distance(b) for i, a in enumerate(G) for b in G[:i]), 4.89)
        self.do(op='rules', program=1, gap=100, edge=100); was = copy.deepcopy(self.B.S)
        with self.assertRaisesRegex(HO.No, 'find no place'): self.do(op='spread', program=1)
        self.assertEqual(self.B.S, was)

    def test_a_list_of_moves_whole_or_up_to_the_first_that_cannot_be(self):
        ops = [dict(op='move', id=4, to=[300, 900]), dict(op='move', id=5, to=[3, 3]), dict(op='off', id=1)]
        B, said = HO.run(self.D, self.B.S, ops); self.assertEqual([x['ok'] for x in said], [True, False]); self.assertEqual(round(B.S[0]['pieces'][3][2]), 900)
        B, said = HO.run(self.D, self.B.S, ops, True); self.assertEqual([x['ok'] for x in said], [False, False]); self.assertEqual(round(B.S[0]['pieces'][3][2]), 403)

    def test_what_is_no_move_is_said(self):
        for op in ({}, dict(op='nix'), dict(op='move'), dict(op='move', id=99, by=[1, 1]), dict(op='move', id=1, by=['a', 1]), dict(op='turn', id=1, by=float('nan')), dict(op='split', program=9, runs=1),
                   dict(op='runs', program=1, runs=-3), dict(op='rules', program=1, gap=-1), dict(op='push', id=1, way='sideways'), dict(op='fill', program=1, parts=[1]), dict(op='fill', program=1, parts={'a': 1}), 'x', None):
            _, said = HO.run(self.D, self.B.S, [op]); self.assertFalse(said[0]['ok'], op); self.assertTrue(said[0]['said'], op)

    def test_whatever_is_pressed_no_piece_is_lost_or_lies_on_another(self):
        """moves by chance: after each the pieces on the sheets and off them are the order's, and a sheet said to be good is good"""
        need = {r['no']: r['qty'] for r in self.D['rows']}; rnd = random.Random(7); done = 0
        for _ in range(120):
            ids = [p[4]['id'] for s in self.B.S for p in s['pieces']]; n = rnd.randint(1, len(self.B.S)); i = rnd.choice(ids) if ids else 1
            op = rnd.choice([dict(op='move', id=i, by=[rnd.randint(-400, 400), rnd.randint(-300, 300)], near=rnd.random() < .5), dict(op='turn', id=i, by=rnd.choice([90, 180, 270, 37])), dict(op='push', id=i, way=rnd.choice(['left', 'right', 'up', 'down', 30])),
                             dict(op='off', id=i), dict(op='swap', a=i, b=rnd.choice(ids or [1])), dict(op='split', program=n, runs=1), dict(op='press', program=n), dict(op='program', id=i, to=n), dict(op='new')])
            B, _x = HO.run(self.D, self.B.S, [op]); done += _x[0]['ok']; self.B = B if _x[0]['ok'] else self.B
            got = {k: 0 for k in need}
            for s in self.B.S:
                for p in s['pieces']: got[self.D['parts'][p[0]]['no']] += s['runs']
            for no, off in self.B.tray().items(): got[no] += off
            self.assertEqual(got, need, op)
            for k, s in enumerate(self.B.S):
                if self.B.fault(k): continue
                G = [self.B.poly(p) for p in s['pieces']]
                for a in range(len(G)):
                    for b in range(a): self.assertLess(G[a].buffer(-0.06).intersection(G[b].buffer(-0.06)).area, 1.0, op)
        self.assertGreater(done, 50)


class Check(unittest.TestCase):
    def test_the_sheets_as_they_came_are_good(self):
        D = block(); self.assertEqual(judged(D, D['sheets'])[0], [])

    def test_each_wrong_is_named(self):
        for change, code in ((lambda p: p.pop(), 'count'), (lambda p: p.append([1, 1900, 700, 0]), 'count'), (lambda p: p[3].__setitem__(2, 300), 'overlap'), (lambda p: p[0].__setitem__(1, -5), 'edge')):
            D = block(); s = copy.deepcopy(D['sheets']); change(s[0]['pieces']); self.assertIn(code, {f['code'] for f in judged(D, s)[0]})

    def test_two_cuts_a_hair_apart_are_a_warning(self):
        D = block(); s = copy.deepcopy(D['sheets']); s[0]['pieces'][2][1] += 1.0; f, w = judged(D, s); self.assertEqual((f, {x['code'] for x in w}), ([], {'near'}))

    def test_a_rule_holds_for_pieces_that_nobody_moved(self):
        """the sheets are the nesting's own (base given), only their rules are new"""
        D = dict(block(), rows=[row(1, 'plate', 600, 400, 6)], parts=[part(1, SQ(600, 400))], sheets=[dict(runs=2, pieces=[[0, 3, 3, 0], [0, 603, 3, 0], [0, 1203, 3, 0]], lay=[0])]); s = HN.clean(D, D['sheets'])
        base = dict(lay=[(lays[0][0], 2) for lays in HN.laid(D, s)]); base['lay'][0][0].hand = False
        self.assertFalse(getattr(HN.laid(D, s, base)[0][0][0], 'hand', False))
        for rule, code in ((dict(gap=20), 'room'), (dict(least=500), 'short'), (dict(most=2), 'crowded')):
            x = HN.clean(D, [dict(D['sheets'][0], **rule)]); f = HN.judge(D, x, HN.laid(D, x, base))[0]; self.assertIn(code, {y['code'] for y in f} | ({'crowded'} if rule == dict(most=2) else set()), rule)
        with self.assertRaises(HN.Fault): HN.clean(D, [dict(D['sheets'][0], most=1)])

    def test_what_is_no_layout_is_refused(self):
        D = block()
        for s in (None, [], [{}], [dict(runs=1.5, pieces=[])], [dict(runs=0, pieces=[])], [dict(runs=1, pieces=[[9, 0, 0, 0]])], [dict(runs=1, pieces=[[0, 0, 0]])], [dict(runs=1, pieces=[[0, float('nan'), 0, 0]])],
                  [dict(runs=1, pieces=[[True, 0, 0, 0]])], [dict(runs=1, edge=1, pieces=[[0, 9, 9, 0]])]):
            with self.assertRaises(HN.Fault, msg=str(s)): HN.clean(D, s)



class Again(unittest.TestCase):
    """a plan nested again: its block is laid as the hand laid it, as far as the same pieces are asked for"""
    def setUp(self):
        D = dict(block(), rows=[row(1, 'plate', 600, 400, 4)], parts=[part(1, SQ(600, 400))], sheets=[dict(runs=2, pieces=[[0, 703, 303, 0], [0, 1703, 303, 90]])])
        self.e = dict(HN.entry(D, HN.clean(D, D['sheets'])), version=3)

    def rows(self, *q, L=600.0):
        import pandas as pd
        return pd.DataFrame([dict(rid=i, no=i, qty=n, outline='', L=L, W=400.0, part='plate') for i, n in enumerate(q, 1)])

    def test_the_same_pieces_the_same_places_whatever_order_asks_for_them(self):
        bins, left, why = HN.cover(self.e, self.rows(3, 1), 1220, 2440, 3.0, {}); self.assertEqual((len(bins), left, why), (2, {}, []))
        self.assertEqual(sorted(p.key for b in bins for p in b.placed), [1, 1, 1, 2]); self.assertEqual({(round(p.x), round(p.y)) for p in bins[0].placed}, {(303, 703), (303, 1303)})

    def test_fewer_and_more_pieces(self):
        bins, left, why = HN.cover(self.e, self.rows(3), 1220, 2440, 3.0, {}); self.assertEqual((len(bins), left), (1, {1: 1})); self.assertIn('fewer pieces', why[0])
        bins, left, _ = HN.cover(self.e, self.rows(9), 1220, 2440, 3.0, {}); self.assertEqual((len(bins), left), (2, {1: 5}))
        bins, left, _ = HN.cover(self.e, self.rows(9), 1220, 2440, 3.0, {}, again=True); self.assertEqual((len(bins), left), (4, {1: 1}))            # a kept nest is cut as often as there are pieces for it

    def test_a_sheet_more_than_the_planner_needs_only_on_a_yes(self):
        from unittest import mock
        R = self.rows(5); own = lambda n: dict(day='Free', machine='Bodor', mat='MS', thk=4.0, size='1220x2440', W=1220, H=2440, edge=3.0, rows=R, bins=[None] * n); more = lambda left: HN.cover(dict(self.e, sheets=[dict(self.e['sheets'][0], runs=1, pieces=self.e['sheets'][0]['pieces'][:1])]), self.rows(1), 1220, 2440, 3.0, {})[0]
        bk = dict(own(1), rows=self.rows(4))
        with mock.patch.object(HN, 'inputs', return_value=dict(blocks=[self.e], keep=[])): self.assertFalse(HN.apply(bk, {}, more)); self.assertIn('2 sheets, without it 1', bk['engine_note'])      # it covers all, but the planner needs a sheet less today
        for n, extra, ok in ((2, 0, False), (2, 1, True), (3, 0, True)):
            bk = own(n)
            with mock.patch.object(HN, 'inputs', return_value=dict(blocks=[dict(self.e, more=extra)], keep=[])): self.assertEqual(HN.apply(bk, {}, more), ok, (n, extra))
            self.assertEqual(len(bk['bins']), 3 if ok else n); self.assertIn('3 sheets, without it 2' if not ok else 'kept', bk['engine_note'])

    def test_what_became_of_each_is_said(self):
        from unittest import mock
        E = [dict(self.e, day=d, of='P1') for d in ('Sat', 'Sun', 'Mon', 'Tue')]; bk = lambda d, *q: dict(day=d, machine=self.e['machine'], mat=self.e['material'], thk=self.e['thk'], size=self.e['size'], W=1220, H=2440, edge=3.0, rows=self.rows(*q), bins=[None] * 2)
        whole, part = bk('Sat', 4), bk('Sun', 3); engine = lambda bins: [setattr(b, 'hand', False) for b in bins] and bins; more = lambda left: engine(HN.cover(dict(self.e, sheets=[dict(self.e['sheets'][0], runs=1, pieces=self.e['sheets'][0]['pieces'][:1])]), self.rows(1), 1220, 2440, 3.0, {})[0])
        with mock.patch.object(HN, 'inputs', return_value=dict(blocks=E, keep=[])):
            for b in (whole, part): self.assertTrue(HN.apply(b, {}, more))
            got = HN.said([whole, part], {'Sat', 'Sun'}, {'Sat', 'Sun', 'Tue'})
        self.assertEqual([(x['day'], x['of'], x['sheets'], x['kept']) for x in got], [('Sat', 'P1', 2, 2), ('Sun', 'P1', 2, 1), ('Mon', 'P1', 2, 0)])          # Tue is a day of the plan that this build does not make
        self.assertEqual(got[0]['why'], ''); self.assertIn('fewer pieces', got[1]['why']); self.assertIn('nothing is cut there', got[2]['why'])

    def test_a_window_that_is_smaller_today_holds_no_piece(self):
        import pandas as pd
        D = dict(block(), rows=[row(1, 'frame', 500, 500, 2, 'geo:F'), row(2, 'triangle', 300, 300, 2, 'geo:T')], parts=[part(1, SQ(500, 500), [SQ(320, 320, 90, 90)[::-1]]), part(2, [(0, 0), (300, 0), (0, 300)])], sheets=[dict(runs=2, pieces=[[0, 3, 3, 0], [1, 100, 100, 0]])])
        e = HN.entry(D, HN.clean(D, D['sheets'])); R = pd.DataFrame([dict(rid=1, no=1, qty=2, outline='geo:F', L=500.0, W=500.0, part='frame'), dict(rid=2, no=2, qty=2, outline='geo:T', L=300.0, W=300.0, part='triangle')])
        ring = lambda q: [list(map(float, p)) for p in [*q, q[0]]]; O = lambda *holes: {'geo:F': dict(bbox=[500.0, 500.0], outer=ring(SQ(500, 500)), holes=[ring(h) for h in holes], circles=[]), 'geo:T': dict(bbox=[300.0, 300.0], outer=ring([(0, 0), (300, 0), (0, 300)]), holes=[], circles=[])}
        a, b = 90, 410; k = 9.5; corners = [(a, a + k), (a + k, a + k), (a + k, a), (b - k, a), (b - k, a + k), (b, a + k), (b, b - k), (b - k, b - k), (b - k, b), (a + k, b), (a + k, b - k), (a, b - k)]      # 361 mm2 of metal in the corners: the triangle's lies there in every turn
        bins, _, why = HN.cover(e, R, 1220, 2440, 3.0, O(SQ(320, 320, 90, 90))); self.assertEqual((len(bins), why), (2, []))
        for holes in ((SQ(100, 100, 200, 200),), (), (corners,)):
            bins, left, why = HN.cover(e, R, 1220, 2440, 3.0, O(*holes)); self.assertEqual((bins, left), ([], {1: 2, 2: 2}), holes); self.assertIn('other holes today', why[0]); self.assertIn('overlaps', why[1])

    def test_a_corner_that_the_nest_rounds_off_is_no_other_part(self):
        """the long side of what is left lies a little aslant: the part was said to be another one, and its file got _CHECK (geo:G612853507F)"""
        import nest_dxf
        P = Polygon([(154.5, 50), (154.5, 10), (144.5, 0), (15, 0), (0, 15), (0, 45), (149.5, 50)]); g = P.simplify(0.2); self.assertLess(len(g.exterior.coords), len(P.exterior.coords))
        self.assertTrue(HN._alike(P, g)); self.assertTrue(HN._alike(shapely.affinity.rotate(P, 90), g)); self.assertLess(nest_dxf._register(P, shapely.affinity.rotate(g, 270))[3], 0.3)

    def test_a_size_that_is_rounded_the_other_way_is_the_same_part(self):
        first = {('x', 132.3, 40.0): 1, ('x', 102.0, 50.0): 2, ('', 132.4, 40.0): 3}
        self.assertEqual([HN._here(t, first) for t in (('x', 132.4, 40.0), ('x', 132.3, 40.0), ('x', 132.6, 40.0), ('', 132.4, 40.0))], [('x', 132.3, 40.0), ('x', 132.3, 40.0), ('x', 132.6, 40.0), ('', 132.4, 40.0)])

    def test_the_angle_counts_from_the_drawing(self):
        """a part that the nesting laid along its slanted side: the doc's shape is aslant already, and turned back by its angle the piece is the drawing again"""
        import pandas as pd
        P = Polygon([(0, 0), (165, 60), (165, 160), (40, 160), (0, 90)]); aslant = shapely.affinity.rotate(P, 33.3, origin=(0, 0)); x0, y0 = aslant.bounds[:2]
        Q = shapely.affinity.translate(aslant, -x0, -y0); D = dict(block(), rows=[row(1, 'slant', 165, 160, 3, 'x')], parts=[part(1, HN.swap(Q.exterior.coords[:-1]))], sheets=[dict(runs=1, pieces=[[0, 50, 50, 0], [0, 600, 50, 90], [0, 1500, 500, 20]])])
        R = pd.DataFrame([dict(rid=1, no=1, qty=3, outline='x', L=165.0, W=160.0, part='slant')])
        with mock.patch('nest_ways._polygon', return_value=P): bins, left, why = HN.cover(HN.entry(D, HN.clean(D, D['sheets'])), R, 1220, 2440, 3.0, {})
        self.assertEqual((len(bins), left, why), (1, {}, []))
        for p in bins[0].placed:
            b = shapely.affinity.rotate(p.geom, -float(p.angle or 0)).bounds; self.assertEqual(sorted((round(b[2] - b[0], 1), round(b[3] - b[1], 1))), [160.0, 165.0])

    def test_a_part_that_is_another_today_falls(self):
        bins, left, why = HN.cover(self.e, self.rows(4, L=620.0), 1220, 2440, 3.0, {}); self.assertEqual((bins, left), ([], {1: 4})); self.assertIn('not in this block', why[0])


if __name__ == '__main__': unittest.main()
