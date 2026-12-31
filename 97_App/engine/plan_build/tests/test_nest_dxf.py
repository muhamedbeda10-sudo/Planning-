# Nest DXF export (nest_dxf.py, Beda 08-12): one cut-ready DXF per layout; exact drawing geometry placed rigidly on layer
# CUT, a file with an unsure piece is a draft (_NOT-READY, in no ZIP, the part named), no frame and no text, same bytes twice.
import io, json, math, os, sys, tempfile, unittest, zipfile
PLAN = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan')
sys.path.insert(0, PLAN)
import pandas as pd
import ezdxf
from shapely import affinity
from shapely.geometry import Polygon, Point
import nest_engine as ne
import nest_dxf as X

# a 320 x 120 plate with an L notch and 2 holes (asymmetric: a mirror or a wrong turn shows)
PLATE = dict(bbox=[320.0, 120.0], outer=[[0, 0], [320, 0], [320, 120], [60, 120], [60, 80], [0, 80], [0, 0]], holes=[],
             circles=[[100.0, 40.0, 10.0], [280.0, 60.0, 5.0]])
O = {'geo:GPLATE': PLATE, 'PM:M:PLATE': dict(PLATE)}


def P(key, x, y, w, h, geom=None):
    p = ne.Placed(key, x, y, w, h, False)
    if geom is not None: p.geom = geom
    return p


def block(placed, rows, W=1220, H=2440, n=3):
    b = ne.Bin(W, H, m=3.0); b.placed = placed
    R = pd.DataFrame([dict(dict(no=1, model='M', assy='TC', part='plate', L=320.0, W=120.0, outline='geo:GPLATE', conf='High'), **r) for r in rows])
    return dict(day='10-Dec Thu', machine='Bodor 1', mat='MS', thk=3.0, size=f'{W}x{H}', W=W, H=H, i=2, tab='Thu N02 B1 MS3 1220x2440',
                rows=R, lay=[(b, n)])


def ents(text):
    doc = ezdxf.read(io.StringIO(text)); return list(doc.modelspace()), doc


def plate_at(th, dx, dy):
    """the drawing plate turned th deg about (0, 0) and moved: what a true-shape engine leaves in p.geom (0.2 mm simplified)."""
    g = Polygon(PLATE['outer']).simplify(0.2)
    return affinity.translate(affinity.rotate(g, th, origin=(0, 0)), dx, dy)


class Exact(unittest.TestCase):
    def test_rectangle_placement_is_the_drawing_at_true_size(self):
        bk = block([P(1, 3.0, 3.0, 320.0, 120.0)], [{}])
        pcs = X.layout(bk, bk['lay'][0][0], O)
        self.assertTrue(pcs[0][1]['exact'], pcs[0][1]['reason'])
        e, doc = ents(X.to_dxf(bk, pcs))
        cut = [x for x in e if x.dxf.layer == X.L_CUT]
        pl = [x for x in cut if x.dxftype() == 'LWPOLYLINE']; ci = [x for x in cut if x.dxftype() == 'CIRCLE']
        self.assertEqual((len(pl), len(ci)), (1, 2))
        xs = [p[0] for p in pl[0].get_points('xy')]; ys = [p[1] for p in pl[0].get_points('xy')]
        self.assertAlmostEqual(max(xs) - min(xs), 320.0, places=3); self.assertAlmostEqual(max(ys) - min(ys), 120.0, places=3)
        self.assertEqual(sorted((round(c.dxf.center.x, 3), round(c.dxf.center.y, 3), c.dxf.radius) for c in ci),
                         [(103.0, 43.0, 10.0), (283.0, 63.0, 5.0)])
        self.assertEqual(doc.dxfversion, 'AC1018'); self.assertEqual(doc.header['$INSUNITS'], 4)

    def test_turned_rectangle_placement_turns_like_the_png(self):
        # placed 120 wide x 320 high: nesting._xf maps (u, v) -> (v, bw - u); the hole at (100, 40) lands at (40, 220)
        bk = block([P(1, 3.0, 3.0, 120.0, 320.0)], [{}])
        pcs = X.layout(bk, bk['lay'][0][0], O); self.assertTrue(pcs[0][1]['exact'])
        c = sorted((round(x, 3), round(y, 3)) for x, y, _ in pcs[0][1]['circles'])
        self.assertEqual(c, [(43.0, 223.0), (63.0, 43.0)])
        self.assertAlmostEqual(pcs[0][1]['poly'].area, Polygon(PLATE['outer']).area, places=3)     # turned, never mirrored or stretched

    def test_an_outline_laid_without_its_slots_is_the_drawing(self):
        """a way of nesting lays the outline alone: the slots of the drawing are cut all the same, and it is no difference"""
        o = dict(PLATE, holes=[[[100, 60], [280, 60], [280, 100], [100, 100]]]); bk = block([P(1, 3.0, 3.0, 320.0, 120.0, plate_at(0, 3, 3))], [{}])
        pcs = X.layout(bk, bk['lay'][0][0], {'geo:GPLATE': o}); self.assertTrue(pcs[0][1]['exact'], pcs[0][1]['reason']); self.assertEqual(len(pcs[0][1]['poly'].interiors), 1)

    def test_true_shape_is_registered_rigidly(self):
        for th in (0.0, 37.0, 90.0, 180.0, 271.5):
            g = plate_at(th, 600.0, 900.0)
            bk = block([P(1, 0, 0, 1, 1, geom=g)], [{}])
            x = X.layout(bk, bk['lay'][0][0], O)[0][1]
            self.assertTrue(x['exact'], (th, x['reason']))
            self.assertLess(x['poly'].hausdorff_distance(g), 0.3, th)
            # the holes follow the same turn: hole 1 at the drawing's (100, 40) turned th
            a = math.radians(th); want = (math.cos(a) * 100 - math.sin(a) * 40 + 600, math.sin(a) * 100 + math.cos(a) * 40 + 900)
            got = [c for c in x['circles'] if abs(c[2] - 10) < 1e-9][0]
            self.assertLess(math.dist(want, got[:2]), 0.3, th)


class Check(unittest.TestCase):
    def name_and_layers(self, bk):
        with tempfile.TemporaryDirectory() as d:
            rows = X.write_all([bk], d, O)
            e, _ = ents(open(os.path.join(d, rows[0]['file']), encoding='utf-8').read())
            return rows[0], {x.dxf.layer for x in e}

    def test_no_outline_goes_to_check(self):
        r, layers = self.name_and_layers(block([P(1, 3, 3, 320, 120)], [dict(outline=None)]))
        self.assertTrue(r['file'].endswith('_NOT-READY.dxf')); self.assertEqual(layers, {X.L_NONE})
        self.assertEqual(r['check_pieces'], 1); self.assertEqual([(m['no'], m['pieces'], m['why']) for m in json.loads(r['missing'])], [(1, 1, 'no drawing of it')])

    def test_stretched_outline_goes_to_check(self):
        r, _ = self.name_and_layers(block([P(1, 3, 3, 330, 120)], [dict(L=330.0)]))      # plan 330 x 120, drawing 320 x 120 (D073 stretch)
        self.assertIn('its drawing is 320 x 120, the plan has 330 x 120', r['check'])

    def test_an_outline_of_an_old_program_is_no_drawing(self):
        r, _ = self.name_and_layers(block([P(1, 3, 3, 320, 120)], [dict(outline='PM:M:PLATE')]))
        self.assertIn('old cutting program', r['check']); self.assertNotIn('Cyp', str(r))

    def test_medium_confidence_drawing_goes_to_check(self):       # D042: Medium geometry is on hold until the drawing is checked
        r, _ = self.name_and_layers(block([P(1, 3, 3, 320, 120)], [dict(geo_conf='Medium')]))
        self.assertIn('not matched for sure', r['check'])
        r, _ = self.name_and_layers(block([P(1, 3, 3, 320, 120)], [dict(geo_conf='High')]))
        self.assertEqual(r['check_pieces'], 0)

    def test_an_uploaded_drawing_is_cut_at_its_own_size(self):
        """the plan rounds a size: a drawing that a person uploaded is taken up to 1 mm off it, one of the library up to 0.5"""
        for read, off in ((True, 0), (False, 1)):
            with tempfile.TemporaryDirectory() as d: r = X.write_all([block([P(1, 3, 3, 320, 120)], [dict(L=320.8)])], d, {k: dict(o, read=read) for k, o in O.items()})[0]
            self.assertEqual(r['check_pieces'], off)

    def test_a_shape_of_other_models_is_named(self):
        with tempfile.TemporaryDirectory() as d: r = X.write_all([block([P(1, 3, 3, 320, 120)], [{}])], d, {k: dict(o, of=['A', 'B']) for k, o in O.items()})[0]
        self.assertEqual((r['check_pieces'], r['missing'], [(x['no'], x['of']) for x in json.loads(r['borrowed'])]), (0, '', [(1, ['A', 'B'])]))

    def test_two_cuts_a_hair_apart_are_said(self):
        """D250: where the sheet has no room to bring them together the file says it; touching, or with room for two cuts, it does not"""
        R = {'geo:R': dict(PLATE, outer=[[0, 0], [100, 0], [100, 60], [0, 60]], holes=[], circles=[], bbox=[100, 60])}; row = dict(L=100.0, W=60.0, outline='geo:R')
        for gap, said in ((0.0, 0), (0.5, 1), (1.6, 1), (3.0, 0)):
            with tempfile.TemporaryDirectory() as d: r = X.write_all([block([P(1, 3, 3, 100, 60), P(2, 103 + gap, 3, 100, 60)], [row, dict(row, no=2)])], d, R)[0]
            self.assertEqual((r['near_cuts'], r['check_pieces'], r['file'].endswith('_GAP.dxf')), (said, 0, bool(said)), gap)
            if gap == 1.6: self.assertEqual(r['near_text'], '#1 and #2 near x 104, y 33: 1.60 mm apart over 60 mm')

    def test_a_hair_beside_an_operator_program_is_said(self):
        """the program's own pieces are cut as the operator laid them; what was put beside them is ours; under 0.1 mm the file has one line already"""
        R = {'geo:R': dict(PLATE, outer=[[0, 0], [100, 0], [100, 60], [0, 60]], holes=[], circles=[], bbox=[100, 60])}; row = dict(L=100.0, W=60.0, outline='geo:R')
        def near(gap, program_n):
            bk = block([P(1, 3, 3, 100, 60), P(1, 103 + gap, 3, 100, 60)], [row]); b = bk['lay'][0][0]
            if program_n: b.program, b.program_n = 'O001', program_n
            with tempfile.TemporaryDirectory() as d: return X.write_all([bk], d, R)[0]['near_cuts']
        self.assertEqual([near(0.5, 0), near(0.5, 1), near(0.5, 2), near(0.05, 0)], [1, 1, 0, 0])

    def test_shape_that_does_not_match_goes_to_check(self):
        g = Polygon([(0, 0), (320, 0), (320, 120), (0, 120)])                  # a plain rectangle where the drawing has a notch
        r, _ = self.name_and_layers(block([P(1, 0, 0, 1, 1, geom=affinity.translate(g, 500, 500))], [{}]))
        self.assertIn('differs from its drawing', r['check'])

    def test_overlap_marks_both(self):
        bk = block([P(1, 3, 3, 320, 120), P(2, 103, 3, 320, 120)], [dict(no=1), dict(no=2)])
        pcs = X.layout(bk, bk['lay'][0][0], O)
        self.assertEqual([x['reason'] for _, x in pcs], ['by its drawing it overlaps another piece: nest again'] * 2)

    def test_thin_sliver_is_an_overlap(self):
        # #430 (W50 17-12 N05: a base channel drawing 1132.16 x 348.32 nested at its plan size 1132 x 348): a drawing 0.1 mm over
        # the rectangle the nest gave it, beside a gap-0 neighbour, overlaps it by a 0.05 mm sliver. Only that piece goes to
        # CHECK, drawn as nested, and the file holds no overlap at all.
        O2 = dict(O, **{'geo:GBIG': dict(PLATE, bbox=[320.0, 120.1], outer=[[0, 0], [320, 0], [320, 120.1], [0, 120.1], [0, 0]], circles=[])})
        bk = block([P(1, 3, 3, 320, 120), P(2, 3, 123, 320, 120)], [dict(no=1, outline='geo:GBIG'), dict(no=2)])
        pcs = X.layout(bk, bk['lay'][0][0], O2)
        self.assertEqual([x['reason'] for _, x in pcs], ['by its drawing it overlaps another piece: nest again', ''])
        self.assertEqual(X.overlaps([x for _, x in pcs]), [])

    def test_operator_program_sheet_keeps_its_hairline(self):
        # D175: on an operator program sheet (NR40) pieces may enter each other by the hairline; elsewhere never
        bk = block([P(1, 3, 3, 320, 120), P(2, 322.96, 3, 320, 120)], [dict(no=1), dict(no=2)])
        b = bk['lay'][0][0]
        self.assertEqual([x['exact'] for _, x in X.layout(bk, b, O)], [False, False])
        b.hairline = 0.05
        self.assertEqual([x['exact'] for _, x in X.layout(bk, b, O)], [True, True])

    def test_a_nest_that_overlaps_writes_no_file(self):
        # two CHECK pieces (no outline: drawn as nested) on top of each other: the nest itself is wrong -> that layout gets no
        # file and its index row says why; the other layouts are written as usual
        bad = block([P(1, 3, 3, 320, 120), P(2, 103, 3, 320, 120)], [dict(no=1, outline=None), dict(no=2, outline=None)])
        good = block([P(1, 3, 3, 320, 120)], [{}])
        with tempfile.TemporaryDirectory() as d:
            rs = X.write_all([bad, good], d, O)
            self.assertEqual(rs[0]['file'], ''); self.assertIn('NOT WRITTEN: overlaps #2', rs[0]['check'])
            self.assertTrue(os.path.exists(os.path.join(d, rs[1]['file'])))
            self.assertEqual(sorted(f for f in os.listdir(d) if f.endswith('.dxf')), [rs[1]['file']])
            with zipfile.ZipFile(os.path.join(d, 'ALL_DXF.zip')) as z: self.assertEqual(sorted(z.namelist()), sorted([rs[1]['file'], 'index.csv']))

    def test_exact_piece_over_a_check_piece_goes_to_check(self):
        # piece 2 has no outline (CHECK, drawn as its rectangle); piece 1's drawing runs 100 mm into it
        bk = block([P(1, 3, 3, 320, 120), P(2, 223, 3, 320, 120)], [dict(no=1), dict(no=2, outline=None)])
        self.assertEqual([x['reason'] for _, x in X.layout(bk, bk['lay'][0][0], O)],
                         ['by its drawing it overlaps another piece: nest again', 'no drawing of it'])

    def test_outside_the_sheet_goes_to_check(self):
        bk = block([P(1, 1100, 3, 320, 120)], [{}])
        self.assertEqual(X.layout(bk, bk['lay'][0][0], O)[0][1]['reason'], 'by its drawing it leaves the sheet: nest again')

    def test_touching_pieces_stay_exact(self):                                  # gap 0 common line (NR01): touching is fine
        bk = block([P(1, 3, 3, 320, 120), P(2, 323, 3, 320, 120)], [dict(no=1), dict(no=2)])
        self.assertTrue(all(x['exact'] for _, x in X.layout(bk, bk['lay'][0][0], O)))


class Files(unittest.TestCase):
    def test_one_file_per_layout_with_repeat_index_and_zips(self):
        bk = block([P(1, 3, 3, 320, 120), P(1, 3, 123, 320, 120)], [{}], n=4)
        b2 = ne.Bin(1220, 2440, m=3.0); b2.placed = [P(1, 3, 3, 320, 120)]; bk['lay'].append((b2, 1))
        with tempfile.TemporaryDirectory() as d:
            for f in ('old_L09.dxf', 'ERROR.txt'): open(os.path.join(d, f), 'w').close()     # files of the last build are removed
            rows = X.write_all([bk], d, O, {'10-Dec Thu': '10-Dec Thu'})
            self.assertEqual([r['file'] for r in rows], ['10-Dec_Thu_Bodor_1_MS_3mm_1220x2440_N02_L01_x4.dxf',
                                                         '10-Dec_Thu_Bodor_1_MS_3mm_1220x2440_N02_L02_x1.dxf'])
            self.assertEqual([(r['pieces'], r['repeat'], r['parts']) for r in rows], [(2, 4, '#1 M TC plate x2'), (1, 1, '#1 M TC plate x1')])
            self.assertEqual(sorted(os.listdir(d)), sorted([r['file'] for r in rows] + ['index.csv', '10-Dec_Thu_DXF.zip', 'ALL_DXF.zip']))
            with zipfile.ZipFile(os.path.join(d, 'ALL_DXF.zip')) as z: self.assertEqual(len(z.namelist()), 3)
            bk2 = block([P(1, 3, 3, 320, 120)], [{}]); bk2['day'] = '11-Dec Fri'
            rows = X.write_all([bk, bk2], d, O)
            with zipfile.ZipFile(os.path.join(d, '10-Dec_Thu_DXF.zip')) as z:      # a day's ZIP: its own layouts + its own index
                self.assertEqual(len(z.namelist()), 3); self.assertNotIn('11-Dec', z.read('index.csv').decode())
            with zipfile.ZipFile(os.path.join(d, 'ALL_DXF.zip')) as z: self.assertEqual(len(z.namelist()), 4)
            e, _ = ents(open(os.path.join(d, rows[0]['file']), encoding='utf-8').read())
            self.assertFalse([x for x in e if x.dxftype() in ('TEXT', 'MTEXT', 'INSERT', 'DIMENSION')])     # nothing a laser could cut as text
            self.assertEqual({x.dxf.layer for x in e}, {X.L_CUT})                                            # no frame of the sheet: the machine would cut it

    def test_same_input_same_bytes(self):
        out = []
        for _ in range(2):
            with tempfile.TemporaryDirectory() as d:
                X.write_all([block([P(1, 3, 3, 320, 120)], [{}])], d, O)
                out.append({f: open(os.path.join(d, f), 'rb').read() for f in sorted(os.listdir(d))})
        self.assertEqual(out[0], out[1])


class FromOutputs(unittest.TestCase):
    """#376: the DXF of a nesting already made (before the export, or after a failed one), from the build's own files."""
    def outputs(self, d, bk):
        import nesting as N
        keep = N.TRUE_SHAPES; N.TRUE_SHAPES = True              # the true-shape engines write geom_wkt (the server's)
        try: PL = N.placements([bk])
        finally: N.TRUE_SHAPES = keep
        PL.to_csv(os.path.join(d, 'nest_placements.csv'), index=False, lineterminator='\n')
        pd.DataFrame([dict(day=bk['day'], block=bk['tab'], machine=bk['machine'], material=bk['mat'], thk_mm=bk['thk'], sheet=bk['size'],
                           remnant_layouts=';'.join(str(k) for k in bk.get('low_use', {})))]).to_csv(
            os.path.join(d, 'nest_blocks.csv'), index=False, lineterminator='\n')
        with open(os.path.join(d, 'geo.csv'), 'w') as f:
            f.write('model_id,geom_id,geometry_confidence\nM,GPLATE,High (cut size)\nM,GMED,Medium\n')

    def test_same_files_as_the_build(self):
        O2 = dict(O, **{'geo:GMED': dict(PLATE)})
        rows = [dict(no=1, geo_conf='High'), dict(no=2, outline=None), dict(no=3, outline='geo:GMED', geo_conf='Medium'), dict(no=4, geo_conf='High')]
        bk = block([P(1, 3, 3, 320, 120), P(2, 3, 130, 320, 120), P(3, 3, 260, 320, 120),
                    P(4, 0, 0, 1, 1, geom=plate_at(90, 900, 600))], [dict(r, grp='TC', filler=False) for r in rows], n=2)
        b2 = ne.Bin(1220, 2440, m=3.0); b2.placed = [P(1, 3, 3, 120, 320)]; bk['lay'].append((b2, 5))
        moved = bk['lay'][0][0].placed[2]; moved.geom = plate_at(0, 3, 260); moved.circles = moved.geom, [(100.5, 300.25, 9.0)]     # moved by the press: its round holes stand beside its shape
        bk['low_use'] = [2]                                                       # #432: layout 2 is cut from a remnant
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            want = X.write_all([bk], os.path.join(a, 'nest_dxf'), O2, {bk['day']: X.day_label(bk['day'])})
            self.outputs(b, bk)
            got = X.write_from_outputs(b, O2, os.path.join(b, 'geo.csv'))
            self.assertEqual(got, want)
            self.assertIn((100.5, 300.25, 9.0), [c for x in X.from_outputs(b, {}) for q in x['lay'][0][0].placed if getattr(q, 'circles', None) for c in q.circles[1]])
            self.assertEqual([r['check_pieces'] for r in got], [2, 0])                       # no outline + Medium: not sure
            with zipfile.ZipFile(os.path.join(b, 'nest_dxf', 'ALL_DXF.zip')) as z: self.assertEqual(sorted(z.namelist()), sorted([got[1]['file'], 'index.csv']))     # a draft is in no ZIP
            self.assertEqual([r['remnant'] for r in got], ['', 'cut from a remnant'])        # the build's flag, read back
            for f in os.listdir(os.path.join(a, 'nest_dxf')):
                self.assertEqual(open(os.path.join(b, 'nest_dxf', f), 'rb').read(), open(os.path.join(a, 'nest_dxf', f), 'rb').read(), f)
            self.assertEqual(got[0]['file'], 'Thu_10-Dec-2026_Bodor_1_MS_3mm_1220x2440_N02_L01_x2_NOT-READY.dxf')     # the build's day label

    def test_a_part_stays_unsure_beside_a_sure_one_of_the_same_drawing(self):
        """two parts of a model share one drawing, matched for sure for the first only: files made again and a sheet saved by hand keep that"""
        import hand_nest, nesting
        rows = [dict(no=1, part='upper', geo_conf='High', grp='TC', filler=False), dict(no=2, part='lower', geo_conf='Medium', grp='TC', filler=False)]
        bk = block([P(1, 3, 3, 320, 120), P(2, 3, 130, 320, 120)], rows)
        for older in (False, True):                                                 # older: made before a piece said it itself
            with self.subTest(older=older), tempfile.TemporaryDirectory() as d:
                self.outputs(d, bk); f = os.path.join(d, 'nest_placements.csv')
                with open(os.path.join(d, 'geo.csv'), 'w') as g: g.write('model_id,geom_id,geometry_confidence\nM,GPLATE,High\nM,GPLATE,Medium\n')
                if older: pd.read_csv(f, dtype=str, keep_default_na=False).drop(columns='geo_conf').to_csv(f, index=False)
                want = 2 if older else 1
                self.assertEqual([r['check_pieces'] for r in X.write_from_outputs(d, O, os.path.join(d, 'geo.csv'))], [want])
                hand = hand_nest.read_blocks(d, X.geo_confidence(os.path.join(d, 'geo.csv')))
                nesting.placements(hand).to_csv(f, index=False)                     # what a hand save writes
                self.assertEqual([r['check_pieces'] for r in X.write_from_outputs(d, O, os.path.join(d, 'geo.csv'))], [want])

    def test_a_failure_leaves_the_reason(self):
        with tempfile.TemporaryDirectory() as d:
            pd.DataFrame(columns=['day', 'block', 'machine', 'material', 'thk_mm', 'sheet']).to_csv(os.path.join(d, 'nest_blocks.csv'), index=False)
            pd.DataFrame(columns=['block', 'plan_row', 'layout']).to_csv(os.path.join(d, 'nest_placements.csv'), index=False)
            with self.assertRaises(ValueError): X.write_from_outputs(d, O, os.path.join(d, 'none.csv'))
            self.assertEqual(os.listdir(os.path.join(d, 'nest_dxf')), ['ERROR.txt'])

    def test_day_label_is_the_builds(self):
        self.assertEqual(X.day_label('03-Dec Thu'), 'Thu 03-Dec-2026')
        self.assertEqual(X.day_label('Tue 01-Dec'), 'Tue 01-Dec-2026')         # build_xlsx3.py's own DL (W48 build)
        self.assertEqual([X.day_label(d) for d in ('31-Dec Thu', '02-Jan Sat', 'Sat 02-Jan', '29-Feb Tue')], ['Thu 31-Dec-2026', 'Sat 02-Jan-2027', 'Sat 02-Jan-2027', 'Tue 29-Feb-2028'])      # the year turns inside a plan
        self.assertEqual(X.day_label('D1'), 'D1')

    def test_an_older_nesting_is_refused_plainly(self):
        with tempfile.TemporaryDirectory() as d:
            pd.DataFrame([dict(day='10-Dec Thu', block='b', machine='B1', material='MS', thk_mm=3, sheet='1220x2440')]).to_csv(os.path.join(d, 'nest_blocks.csv'), index=False)
            pd.DataFrame([dict(block='b', layout=1, repeat=1, plan_row=1)]).to_csv(os.path.join(d, 'nest_placements.csv'), index=False)
            with self.assertRaisesRegex(ValueError, 'too old for a DXF'): X.write_from_outputs(d, O, os.path.join(d, 'none.csv'))


if __name__ == '__main__':
    unittest.main()
