"""D164 operator pattern library: an operator program whose pieces are in the block is reused (same shapes, any model),
with OUR part at the plan size at the operator's place; a program that breaks the edge, a mirrored or resized piece and
a piece matching two rows are handled; no file = no reuse. Usage: python tests/test_nest_patterns.py"""
import gzip, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan'))
import pandas as pd
from shapely.geometry import Polygon
import nest_patterns as NP
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tools', 'nest_patterns'))
import build_patterns as BP, nsds


def _rect(x, y, w, h): return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


def _file(progs, version=2):
    """a pattern file as build_patterns.py writes it (each piece's size = its minimum rotated rectangle)."""
    progs = [dict(p, pieces=[dict(size=BP.size_of(Polygon(q['outer'])), **q) for q in p['pieces']]) for p in progs]
    d = tempfile.mkdtemp(); p = os.path.join(d, 'pat.json.gz')
    with gzip.open(p, 'wt', encoding='utf-8') as f: json.dump(dict(version=version, programs=progs), f)
    return p


# the operator's program: 3 plates 1200 x 780 stacked on a 1220 x 2440 sheet, 3 mm edge
GOOD = dict(id='op#1', W=1220, H=2440, plan=2, util=94.2, pieces=[
    dict(name='plate', area=1200 * 780, outer=_rect(5, 5 + 800 * i, 1200, 780), holes=[], exact=True) for i in range(3)])
BAD = dict(GOOD, id='op#0', util=99.0, pieces=[dict(GOOD['pieces'][0], outer=_rect(0, 0, 1200, 780))] * 3)   # inside the 3 mm edge


class Cover(unittest.TestCase):
    def rows(self, qty):
        return pd.DataFrame([dict(rid=7, L=1200.0, W=780.0, area=1200.0 * 780, qty=qty, units=qty, outline=None)])

    def test_reuse(self):
        p = _file([BAD, GOOD])
        bins, left = NP.cover(self.rows(7), 1220, 2440, 3.0, 0.0, p)
        self.assertEqual(len(bins), 2)                     # 2 copies of the 3-plate program, BAD skipped (edge)
        self.assertEqual(left, {7: 1})                     # 1 plate left for the engine
        self.assertTrue(all(int(pl.key) == 7 and pl.geom is not None for b in bins for pl in b.placed))
        self.assertEqual(NP.programs_in(bins + [object()]), ['op#1 x2'])     # engine sheets carry no program

    def test_other_shape_or_no_file(self):
        p = _file([GOOD])
        R = pd.DataFrame([dict(rid=1, L=1200.0, W=700.0, area=1200.0 * 700, qty=6, units=6, outline=None)])   # another plate
        self.assertEqual(NP.cover(R, 1220, 2440, 3.0, 0.0, p)[0], [])
        self.assertEqual(NP.cover(self.rows(6), 1500, 3000, 3.0, 0.0, p)[0], [])                 # another sheet size
        self.assertEqual(NP.cover(self.rows(6), 1220, 2440, 3.0, 0.0, '/nonexistent.json.gz')[0], [])

    def test_mirror_is_not_reused(self):
        # an L-shaped part: the operator cut the right hand, the block has the left hand (same bbox and area)
        L_ = [[0, 0], [600, 0], [600, 200], [200, 200], [200, 700], [0, 700]]
        M_ = [[600 - x, y] for x, y in L_][::-1]
        op = lambda pts: dict(id='op#L', W=1220, H=2440, plan=1, util=50.0, pieces=[
            dict(name='L', area=Polygon(pts).area, outer=[[x + 10, y + 10] for x, y in pts], holes=[], exact=True)])
        O = {'left': dict(outer=L_, holes=[])}
        R = pd.DataFrame([dict(rid=3, L=700.0, W=600.0, area=Polygon(L_).area, qty=2, units=2, outline='left')])
        self.assertEqual(NP.cover(R, 1220, 2440, 3.0, 0.0, _file([op(M_)]), O)[0], [])        # other hand: no reuse
        bins = NP.cover(R, 1220, 2440, 3.0, 0.0, _file([op(L_)]), O)[0]                       # same hand: reused
        self.assertEqual(len(bins), 2)
        self.assertLess(bins[0].placed[0].geom.symmetric_difference(Polygon([[x + 10, y + 10] for x, y in L_])).area, 1.0)

    def test_plan_size_is_cut(self):
        # the operator's plate is 1199.5 long (DXF rounding); the plan says 1200: our 1200 plate is placed, not 1199.5;
        # a plate 10 mm shorter (old drawing) is another part: not reused (D169: same part, same size)
        old = dict(GOOD, id='op#O', pieces=[dict(p, area=1190 * 780, outer=_rect(10, 5 + 800 * i, 1190, 780))
                                             for i, p in enumerate(GOOD['pieces'])])
        self.assertEqual(NP.cover(self.rows(3), 1220, 2440, 3.0, 0.0, _file([old]))[0], [])
        op = dict(GOOD, id='op#S', pieces=[dict(p, area=1199.5 * 780, outer=_rect(10, 5 + 800 * i, 1199.5, 780))
                                            for i, p in enumerate(GOOD['pieces'])])
        bins = NP.cover(self.rows(3), 1220, 2440, 3.0, 0.0, _file([op]))[0]
        self.assertEqual(len(bins), 1)
        x0, y0, x1, y1 = bins[0].placed[0].geom.bounds
        self.assertAlmostEqual(max(x1 - x0, y1 - y0), 1200.0, places=1)

    def test_piece_matching_two_rows(self):
        # piece A fits rows 1 and 2, piece B only row 1 (review 03-12: one assignment for the count and the sheet)
        R = pd.DataFrame([dict(rid=1, L=1200.0, W=780.0, area=1200.0 * 780, qty=1, units=1, outline=None),
                          dict(rid=2, L=1199.2, W=780.0, area=1199.2 * 780, qty=5, units=5, outline=None)])
        op = dict(GOOD, id='op#2', pieces=[dict(GOOD['pieces'][0], area=1199.6 * 780, outer=_rect(10, 5, 1199.6, 780)),
                                           dict(GOOD['pieces'][1], area=1200.5 * 780, outer=_rect(10, 805, 1200.5, 780))])
        bins, left = NP.cover(R, 1220, 2440, 3.0, 0.0, _file([op]))
        self.assertEqual(NP.programs_in(bins), ['op#2 x1'])
        self.assertEqual(sorted(int(p.key) for p in bins[0].placed), [1, 2])

    def test_holes_are_not_compared_and_near_sheet(self):
        # the library keeps a part's round holes apart from its outline: the operator's piece with holes is the same part;
        # a program cut on a 1210 x 2430 sheet is tried on the 1220 x 2440 block
        op = dict(GOOD, id='op#H', W=1210, H=2430, pieces=[dict(p, holes=[_rect(300, 105 + 800 * i, 400, 300)]) for i, p in enumerate(GOOD['pieces'])])
        self.assertEqual(len(NP.cover(self.rows(3), 1220, 2440, 3.0, 0.0, _file([op]))[0]), 1)
        self.assertEqual(NP.cover(self.rows(3), 1250, 2500, 3.0, 0.0, _file([op]))[0], [])       # too far from the sheet

    def test_piece_cut_at_an_odd_angle(self):
        # the operator placed the L part turned by 30 degrees: same part (size by the minimum rotated rectangle)
        from shapely import affinity
        L_ = [[0, 0], [600, 0], [600, 200], [200, 200], [200, 700], [0, 700]]
        g = affinity.translate(affinity.rotate(Polygon(L_), 30, origin=(0, 0)), 500, 100)
        x0, y0, x1, y1 = g.bounds
        op = dict(id='op#A', W=1220, H=2440, plan=1, util=20.0, pieces=[dict(name='L', area=g.area,
                  outer=[list(c) for c in g.exterior.coords[:-1]], holes=[], exact=True)])
        R = pd.DataFrame([dict(rid=3, L=700.0, W=600.0, area=Polygon(L_).area, qty=1, units=1, outline='left')])
        bins = NP.cover(R, 1220, 2440, 3.0, 0.0, _file([op]), {'left': dict(outer=L_, holes=[])})[0]
        self.assertEqual(len(bins), 1)
        self.assertLess(bins[0].placed[0].geom.symmetric_difference(g).area, 0.01 * g.area)
        self.assertAlmostEqual(bins[0].placed[0].angle % 90, 30, places=3)       # the release check turns the piece back

    def test_plate_is_laid_the_way_its_holes_sit(self):
        # D173: a rectangular top plate with a window near one end; the operator cut it turned by 180 degrees and nested
        # a small part inside the window. Our plate must be laid with its window there (its outline fits both ways),
        # and its area in the pattern file (net of the holes) differs from the block row's area: still the same part
        win = _rect(100, 100, 300, 200); plate = _rect(0, 0, 1000, 600)
        turn = lambda pts: [[1010 - x, 610 - y] for x, y in pts]                 # 180 degrees, plate at (10, 10)
        op = dict(id='op#W', W=1220, H=2440, plan=1, util=30.0, pieces=[
            dict(name='plate', area=600000 - 60000, outer=turn(plate), holes=[turn(win)], exact=True),
            dict(name='small', area=100 * 50, outer=_rect(650, 350, 100, 50), holes=[], exact=True)])   # inside the window
        O = {'plate': dict(outer=plate, holes=[win])}
        R = pd.DataFrame([dict(rid=1, L=1000.0, W=600.0, area=600000.0, qty=1, units=1, outline='plate'),
                          dict(rid=2, L=100.0, W=50.0, area=5000.0, qty=1, units=1, outline=None)])
        bins, left = NP.cover(R, 1220, 2440, 3.0, 0.0, _file([op]), O)
        self.assertEqual((NP.programs_in(bins), left), (['op#W x1'], {}))
        hole = Polygon(next(p for p in bins[0].placed if int(p.key) == 1).geom.interiors[0])
        self.assertTrue(hole.contains(next(p for p in bins[0].placed if int(p.key) == 2).geom))

    def test_best_rotation_without_holes(self):
        # a plate with one chamfered corner, cut by the operator turned by 180 degrees: both rotations pass NR38 (the
        # chamfer is 0.1 % of the area), our plate is laid with its chamfer on his
        ch = [[0, 0], [1000, 0], [1000, 600], [40, 600], [0, 560]]
        op = dict(id='op#C', W=1220, H=2440, plan=1, util=25.0, pieces=[
            dict(name='c', area=Polygon(ch).area, outer=[[1010 - x, 610 - y] for x, y in ch], holes=[], exact=True)])
        R = pd.DataFrame([dict(rid=1, L=1000.0, W=600.0, area=Polygon(ch).area, qty=1, units=1, outline='c')])
        bins = NP.cover(R, 1220, 2440, 3.0, 0.0, _file([op]), {'c': dict(outer=ch, holes=[])})[0]
        self.assertLess(bins[0].placed[0].geom.symmetric_difference(Polygon(op['pieces'][0]['outer'])).area, 1.0)

    def test_piece_goes_to_the_row_with_its_holes(self):
        # two rows of one outline, a solid plate and a plate with a window (tank wall HV / LV): the operator's windowed
        # piece (a small part nested in its window) takes the windowed row, however many solid plates the block has
        win, plate = _rect(100, 100, 300, 200), _rect(0, 0, 1000, 600)
        sh = lambda pts: [[x + 10, y + 10] for x, y in pts]
        op = dict(id='op#W', W=1220, H=2440, plan=1, util=30.0, pieces=[
            dict(name='plate', area=540000, outer=sh(plate), holes=[sh(win)], exact=True),
            dict(name='small', area=5000, outer=_rect(160, 160, 100, 50), holes=[], exact=True)])
        R = pd.DataFrame([dict(rid=1, L=1000.0, W=600.0, area=600000.0, qty=5, units=1, outline=None),
                          dict(rid=2, L=1000.0, W=600.0, area=540000.0, qty=1, units=1, outline='plate'),
                          dict(rid=3, L=100.0, W=50.0, area=5000.0, qty=1, units=1, outline=None)])
        bins, left = NP.cover(R, 1220, 2440, 3.0, 0.0, _file([op]), {'plate': dict(outer=plate, holes=[win])})
        self.assertEqual(NP.programs_in(bins), ['op#W x1'])
        self.assertEqual((sorted(int(p.key) for p in bins[0].placed), left), ([2, 3], {1: 5}))

    def test_program_reused_again_when_the_nearest_row_runs_out(self):
        # the operator's 3-plate program; the block has 1 plate of 1200.0 (his size) and 8 of 1200.5 (NR37: the same
        # piece): the nearest row gives one piece, the program is assigned again from the other row -> 3 sheets, 9 pieces
        op = dict(id='op#A', W=1220, H=2440, plan=2, util=94.2, pieces=[
            dict(name='plate', area=1200 * 780, outer=_rect(5, 5 + 800 * i, 1200, 780), holes=[], exact=True) for i in range(3)])
        R = pd.DataFrame([dict(rid=r, L=L, W=780.0, area=L * 780, qty=q, units=1, outline=None) for r, L, q in ((1, 1200.0, 1), (2, 1200.5, 8))])
        bins, left = NP.cover(R, 1220, 2440, 3.0, 0.0, _file([op]))
        self.assertEqual((NP.programs_in(bins), left), (['op#A x3'], {}))

    def test_hairline_overlap_rule(self):
        # NR40: the operator's two plates enter each other by 0.04 mm (his own drawings do): 0 = not reused (D068 limit),
        # 0.05 = reused; a real overlap (1 mm) is never reused
        from nest_sparrow_adapter import check
        op = lambda d: dict(id='op#T', W=1220, H=2440, plan=1, util=60.0, pieces=[
            dict(name='plate', area=1200 * 780, outer=_rect(5, 5 + (780 - d) * i, 1200, 780), holes=[], exact=True) for i in range(2)])
        keep = NP.HAIRLINE_MM
        try:
            for hair, d, n in ((0.0, 0.04, 0), (0.05, 0.04, 1), (0.05, 1.0, 0)):
                NP.HAIRLINE_MM = hair
                bins = NP.cover(self.rows(2), 1220, 2440, 3.0, 0.0, _file([op(d)]))[0]
                self.assertEqual(len(bins), n, (hair, d))
                if n: self.assertEqual(check(bins, {7: 2}, 0.0, 3.0), [])            # the final check knows the sheet
        finally:
            NP.HAIRLINE_MM = keep

    def test_thickness_and_switch(self):
        p = _file([dict(GOOD, thk=3.0)])
        R5 = self.rows(6).assign(thk=5.0)
        self.assertEqual(NP.cover(R5, 1220, 2440, 3.0, 0.0, p)[0], [])                         # a 3 mm program, 5 mm block
        self.assertEqual(len(NP.cover(R5.assign(thk=3.0), 1220, 2440, 3.0, 0.0, p)[0]), 2)
        on = NP.ON; NP.ON = False                                                              # NR36 = 0: off
        try: self.assertEqual(NP.cover(R5.assign(thk=3.0), 1220, 2440, 3.0, 0.0, p)[0], [])
        finally: NP.ON = on


class Preview(unittest.TestCase):
    def test_preview_uses_operator_programs(self):
        # D174: two L parts the operator interlocked on ONE sheet; their rectangles need a sheet each. The rough preview
        # counts the operator's sheet, as the final nest will; with no outlines library it stays on rectangles
        import nesting, nest_preview as PV
        L_ = [[0, 0], [1200, 0], [1200, 400], [400, 400], [400, 1500], [0, 1500]]
        up = [[x + 10, y + 10] for x, y in L_]; down = [[1210 - x, 1920 - y] for x, y in L_]
        op = dict(id='op#LL', W=1220, H=2440, plan=1, util=45.0, pieces=[
            dict(name='L', area=Polygon(L_).area, outer=q, holes=[], exact=True) for q in (up, down)])
        R = pd.DataFrame([dict(rid=0, model='M', so='S', mo='MO1', assy='TC', grp='TC', part='L', units=2, qty=2, sheets=2.0,
                               filler=False, pull_from='', L=1500.0, W=1200.0, area=Polygon(L_).area, outline='left',
                               conf='High', src='test')])
        lib = type('Lib', (), dict(O={'left': dict(outer=L_, holes=[])}))()
        keep = NP.PATH, nesting.TRUE_SHAPES
        NP.PATH, nesting.TRUE_SHAPES = _file([op]), True
        try:
            for m in PV.METHODS:
                self.assertEqual(len(PV._nest_block(R, 1220, 2440, m, 3.0)[0]), 2, m)          # rectangles only
                bins = PV._nest_block(R, 1220, 2440, m, 3.0, lib)[0]
                self.assertEqual([NP.program_of(b) for b in bins], ['op#LL'], m)
        finally:
            NP.PATH, nesting.TRUE_SHAPES = keep

    def test_last_sheet_program_is_left_out_when_reuse_loses(self):
        # D177 (order T4a): the operator's file holds a full program (3 plates) and his last sheet with one small piece
        # (4 % filled). A block with 3 plates + 5 of that piece: every program = 1 + 5 sheets, more than the engine alone
        # (2 sheets, 58 % filled) -> once again without the poorly filled program: 1 operator sheet + the rest = 2
        import nesting
        last = dict(id='op#9', W=1220, H=2440, plan=1, util=4.4, pieces=[
            dict(name='small', area=720 * 183, outer=_rect(5, 5, 720, 183), holes=[], exact=True)])
        R = pd.DataFrame([dict(rid=1, L=1200.0, W=780.0, area=1200.0 * 780, qty=3, units=3, outline=None),
                          dict(rid=2, L=720.0, W=183.0, area=720.0 * 183, qty=5, units=5, outline=None)])
        lib = type('Lib', (), dict(O={}))(); asked = []
        def rest(S): asked.append(dict(zip(S.rid, S.qty))); return ['rest sheet']
        keep = NP.PATH, nesting.TRUE_SHAPES
        NP.PATH, nesting.TRUE_SHAPES = _file([GOOD, last]), True
        try:
            alone = ['a', 'b']
            bins = nesting._patterns_first(lib, R, 1220, 2440, 3.0, alone, rest)
            self.assertEqual(([NP.program_of(b) for b in bins[:-1]], bins[-1], asked), (['op#1'], 'rest sheet', [{2: 5}]))
            one = ['a']; self.assertIs(nesting._patterns_first(lib, R, 1220, 2440, 3.0, one, rest), one)   # cannot win: the engine's nest
        finally:
            NP.PATH, nesting.TRUE_SHAPES = keep


class Builder(unittest.TestCase):
    """build_patterns.py (review 03-12 on the laptop library: 49 pieces had a wrong outer ring)."""
    B, N = BP, nsds

    def test_open_polylines_make_one_outer(self):
        # a 1026 x 955 plate drawn as 4 open polylines (one reversed, 3 mm gaps between two of them) + a 40 x 40 closed
        # hole + a stray marking line far away
        W, H = 1026.0, 955.0
        chains = [[(0, 0), (W, 0)], [(W, H), (W, 3)], [(W, H), (0, H)], [(0, H), (0, 0)], [(5000, 0), (5000, 9)]]
        hole = [(100, 100), (140, 100), (140, 140), (100, 140)]
        rings, left = self.B.stitch([hole], chains)
        self.assertEqual(left, [[(5000, 0), (5000, 9)]])
        outer, holes, net, exact = self.B.piece_shape(rings, W * H - 1600)
        self.assertAlmostEqual(Polygon(outer).area, W * H, places=0)
        self.assertEqual(len(holes), 1); self.assertTrue(exact)
        self.assertFalse(self.B.piece_shape([hole], W * H - 1600)[3])        # only the hole read: not exact, never reused

    def test_double_contour_and_duplicate_dropped(self):
        outer = [(0, 0), (500, 0), (500, 500), (0, 500)]
        hole = [(100, 100), (400, 100), (400, 400), (100, 400)]
        inner = [(200, 200), (300, 200), (300, 300), (200, 300)]            # a second contour inside the hole
        o, holes, net, exact = self.B.piece_shape([outer, hole, list(hole), inner], 500 * 500 - 300 * 300)
        self.assertEqual(len(holes), 1); self.assertTrue(exact)
        self.assertTrue(Polygon(o, holes).is_valid)
        # CypNest does not take the small holes off its part area (top plates): still the right outline
        small = [(10, 10), (20, 10), (20, 20), (10, 20)]
        self.assertTrue(self.B.piece_shape([outer, hole, small], 500 * 500 - 300 * 300)[3])

    def test_polyline_flags(self):
        import struct
        body = lambda flags: struct.pack('<qii', 0, flags, 2) + b''.join(struct.pack('<idddi', k, x, y, 0.0, 0) for k, (x, y) in enumerate([(0, 0), (9, 0)]))
        self.assertEqual([self.N.decode('LwPolyline', body(f))[1] for f in (0, 1, 4, 6)], [0, 1, 0, 0])   # 4 / 6 = open

    def test_line_and_bezier_decode(self):
        import struct
        pt = lambda x, y: struct.pack('<idd', 0x00020010, x, y)
        g = self.N.decode('Line', pt(0.01, 119.925) + pt(645.01, 119.925))
        self.assertEqual(g, ('L', [(0.01, 119.925), (645.01, 119.925)]))
        seg = lambda i, cps: struct.pack('<i', i) + b''.join(pt(*c) for c in cps) + struct.pack('<i', 0)
        body = struct.pack('<qiii', 0, 1, 0, 2) + seg(1, [(0, 0), (1, 0), (2, 0), (3, 0)]) + seg(2, [(3, 0), (3, 1), (3, 2), (3, 3)])
        g = self.N.decode('PolyBezier', body)
        self.assertEqual(g[0], 'B'); self.assertEqual(g[1][1][3], (3.0, 3.0))
        closed, pts = self.B.contour(g)
        self.assertFalse(closed); self.assertEqual(pts[0], (0.0, 0.0)); self.assertEqual(pts[-1], (3.0, 3.0))

    def test_program_with_a_wrong_piece_is_not_reused(self):
        bad = dict(GOOD, id='op#X', pieces=[dict(p, exact=(i > 0)) for i, p in enumerate(GOOD['pieces'])])
        R = pd.DataFrame([dict(rid=7, L=1200.0, W=780.0, area=1200.0 * 780, qty=6, units=6, outline=None)])
        self.assertEqual(NP.cover(R, 1220, 2440, 3.0, 0.0, _file([bad]))[0], [])
        old = dict(GOOD, id='op#V1', pieces=[{k: v for k, v in p.items() if k != 'exact'} for p in GOOD['pieces']])
        self.assertEqual(NP.cover(R, 1220, 2440, 3.0, 0.0, _file([old]))[0], [])       # no `exact` key: not trusted

    def test_old_file_version_is_not_used(self):
        self.assertEqual(NP.library(_file([GOOD], version=1)), [])

    def test_same_files_same_bytes(self):
        import hashlib, tempfile as tf
        d = tf.mkdtemp(); src = os.path.join(d, 'src'); os.makedirs(src)
        h = []
        for name in ('a.json.gz', 'b.json.gz'):
            self.B.main(src, os.path.join(d, name)); h.append(hashlib.sha256(open(os.path.join(d, name), 'rb').read()).hexdigest())
        self.assertEqual(h[0], h[1])                       # the library file hash is in Build info (D035)

    def test_outer_drawn_twice_and_bezier_loop(self):
        sq = [(0, 0), (500, 0), (500, 500), (0, 500)]
        o, holes, net, exact = self.B.piece_shape([sq, [(0.06, 0), (500, 0), (500, 500), (0.06, 500)]], 250000)
        self.assertEqual(holes, []); self.assertTrue(exact)
        closed, pts = self.B.contour(('B', [[(0, 0), (50, 50), (-50, 50), (0, 0)]]))    # one cubic that returns to its start
        self.assertGreater(len(pts), 4)
        self.assertEqual(self.N.decode('Line', b'\0' * 40)[0], '?')                    # another record layout: not read


if __name__ == '__main__':
    unittest.main()
