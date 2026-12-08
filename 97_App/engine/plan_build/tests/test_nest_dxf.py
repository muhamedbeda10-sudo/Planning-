# Nest DXF export (nest_dxf.py, Beda 08-12): one cut-ready DXF per layout; exact drawing geometry placed rigidly on layer
# CUT, every unsure piece on the red CHECK layer + _CHECK in the file name, sheet frame on SHEET, no text, same bytes twice.
import io, math, os, sys, tempfile, unittest, zipfile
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
        self.assertTrue(r['file'].endswith('_CHECK.dxf')); self.assertIn(X.L_CHECK, layers); self.assertNotIn(X.L_CUT, layers)
        self.assertEqual(r['check_pieces'], 1); self.assertIn('no drawing outline', r['check'])

    def test_stretched_outline_goes_to_check(self):
        r, _ = self.name_and_layers(block([P(1, 3, 3, 330, 120)], [dict(L=330.0)]))      # plan 330 x 120, drawing 320 x 120 (D073 stretch)
        self.assertIn('not the plan size', r['check'])

    def test_cypnest_learned_outline_goes_to_check(self):
        r, _ = self.name_and_layers(block([P(1, 3, 3, 320, 120)], [dict(outline='PM:M:PLATE')]))
        self.assertIn('CypNest', r['check'])

    def test_medium_confidence_drawing_goes_to_check(self):       # D042: Medium geometry is on hold until the drawing is checked
        r, _ = self.name_and_layers(block([P(1, 3, 3, 320, 120)], [dict(geo_conf='Medium')]))
        self.assertIn('Medium confidence', r['check'])
        r, _ = self.name_and_layers(block([P(1, 3, 3, 320, 120)], [dict(geo_conf='High')]))
        self.assertEqual(r['check_pieces'], 0)

    def test_shape_that_does_not_match_goes_to_check(self):
        g = Polygon([(0, 0), (320, 0), (320, 120), (0, 120)])                  # a plain rectangle where the drawing has a notch
        r, _ = self.name_and_layers(block([P(1, 0, 0, 1, 1, geom=affinity.translate(g, 500, 500))], [{}]))
        self.assertIn('differs from the drawing', r['check'])

    def test_overlap_marks_both(self):
        bk = block([P(1, 3, 3, 320, 120), P(2, 103, 3, 320, 120)], [dict(no=1), dict(no=2)])
        pcs = X.layout(bk, bk['lay'][0][0], O)
        self.assertEqual([x['reason'] for _, x in pcs], ['drawing outline overlaps another piece'] * 2)

    def test_kerf_thin_sliver_is_not_an_overlap(self):
        # a drawing 0.1 mm over its plan size beside a gap-0 neighbour: centred in its rectangle, a 0.05 mm sliver, not an overlap
        O2 = dict(O, **{'geo:GBIG': dict(PLATE, bbox=[320.0, 120.1], outer=[[0, 0], [320, 0], [320, 120.1], [0, 120.1], [0, 0]], circles=[])})
        bk = block([P(1, 3, 3, 320, 120), P(2, 3, 123, 320, 120)], [dict(no=1, outline='geo:GBIG'), dict(no=2)])
        pcs = X.layout(bk, bk['lay'][0][0], O2)
        self.assertTrue(all(x['exact'] for _, x in pcs), [x['reason'] for _, x in pcs])
        self.assertAlmostEqual(pcs[0][1]['poly'].bounds[1], 2.95, places=6)

    def test_exact_piece_over_a_check_piece_goes_to_check(self):
        # piece 2 has no outline (CHECK, drawn as its rectangle); piece 1's drawing runs 100 mm into it
        bk = block([P(1, 3, 3, 320, 120), P(2, 223, 3, 320, 120)], [dict(no=1), dict(no=2, outline=None)])
        self.assertEqual([x['reason'] for _, x in X.layout(bk, bk['lay'][0][0], O)],
                         ['drawing outline overlaps another piece', 'no drawing outline: rectangle of the plan size'])

    def test_outside_the_sheet_goes_to_check(self):
        bk = block([P(1, 1100, 3, 320, 120)], [{}])
        self.assertEqual(X.layout(bk, bk['lay'][0][0], O)[0][1]['reason'], 'drawing outline leaves the sheet')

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
            frame = [x for x in e if x.dxf.layer == X.L_SHEET]
            self.assertEqual(sorted(tuple(p) for p in frame[0].get_points('xy')), [(0, 0), (0, 2440), (1220, 0), (1220, 2440)])

    def test_same_input_same_bytes(self):
        out = []
        for _ in range(2):
            with tempfile.TemporaryDirectory() as d:
                X.write_all([block([P(1, 3, 3, 320, 120)], [{}])], d, O)
                out.append({f: open(os.path.join(d, f), 'rb').read() for f in sorted(os.listdir(d))})
        self.assertEqual(out[0], out[1])


if __name__ == '__main__':
    unittest.main()
