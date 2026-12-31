# The lines of a cutting program (nest_lines.py, Beda 30-12): arcs are arcs, an edge two pieces share is one line, holes come first.
import io, json, math, os, sys, unittest
PLAN = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan')
sys.path.insert(0, PLAN)
import ezdxf, shapely
from ezdxf import path as dxfpath
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
import nest_lines as L
import nest_dxf as X

GEO = os.path.join(PLAN, '..', '..', '..', '..', '10_TX_Library', 'geometry', 'tx_geometry.json')


def arc(cx, cy, r, a, b, n):
    """n chords from angle a to b (deg), kept to 0.01 mm as the library keeps them"""
    return [(round(cx + r * math.cos(math.radians(a + (b - a) * k / n)), 2), round(cy + r * math.sin(math.radians(a + (b - a) * k / n)), 2)) for k in range(n + 1)]


def slot(x, y, w=10, long=16):
    """an upright slot w wide, its ends half circles of 8 chords: what Beda's file of 30-12 held"""
    r = w / 2
    return arc(x + r, y + long - r, r, 0, 180, 8) + arc(x + r, y + r, r, 180, 360, 8)


def radius(e):
    return math.dist(e[0], e[1]) / (2 * math.sin(2 * math.atan(abs(e[2]))))


def piece(poly, exact=True, circles=()):
    return dict(poly=poly, circles=list(circles), exact=exact)


def lines(cuts):
    return [shapely.LineString([p for e in c['edges'] for p in L.along(e)]) for c in cuts if c['kind'] == 'line']


def twice(cuts):
    """mm of line that stand there more than once"""
    G = lines(cuts)
    return sum(p.length for i, a in enumerate(G) for b in G[i + 1:] for s in [a.intersection(b.buffer(0.02, cap_style='flat'))]
               for p in getattr(s, 'geoms', [s]) if p.length > 1)


class Arcs(unittest.TestCase):
    def test_a_slot_is_two_arcs_and_two_lines(self):
        es = L.contour(slot(100, 200))
        self.assertEqual(sorted(bool(e[2]) for e in es), [False, False, True, True])
        for e in es:
            if e[2]: self.assertAlmostEqual(e[2], 1.0, places=2); self.assertAlmostEqual(radius(e), 5.0, places=2)

    def test_a_round_hole_of_points_is_a_circle(self):
        kind, cx, cy, r = L.contour(arc(50, 60, 20, 0, 360, 24)[:-1])
        self.assertEqual(kind, 'circle')
        for got, want in ((cx, 50), (cy, 60), (r, 20)): self.assertAlmostEqual(got, want, places=2)

    def test_a_rounded_corner_of_two_chords_needs_smooth_ends(self):
        r = 1.5
        smooth = [(0, 0), (40, 0)] + arc(40, r, r, -90, 0, 2)[1:] + [(41.5, 30), (0, 30)]
        self.assertEqual([round(radius(e), 1) for e in L.contour(smooth) if e[2]], [1.5])
        bent = [(0, 0), (40, 0), (41, 0.6), (41.6, 1.6), (60, 30), (0, 30)]
        self.assertFalse(any(e[2] for e in L.contour(bent)))

    def test_corners_stay_corners(self):
        for name, p in dict(rectangle=[(0, 0), (90, 0), (90, 40), (0, 40)], octagon=[(10, 0), (20, 0), (30, 10), (30, 20), (20, 30), (10, 30), (0, 20), (0, 10)],
                            cut_corners=[(5, 0), (95, 0), (100, 5), (100, 45), (95, 50), (5, 50), (0, 45), (0, 5)], small_chamfer=[(0, 0), (99, 0), (100, 1), (100, 50), (0, 50)],
                            two_steps=[(0, 0), (60, 0), (80, 8), (92, 24), (96, 60), (0, 60)]).items():
            es = L.contour(p)
            self.assertEqual((len(es), any(e[2] for e in es)), (len(p), False), name)

    def test_a_big_polygon_of_even_sides_is_a_polygon(self):
        ngon = lambda n, r: arc(400, 400, r, 0, 360, n)[:-1]
        for n in (8, 12, 16, 24):
            for rough in (False, True):
                es = L.contour(ngon(n, 300), rough=rough)
                self.assertEqual((len(es), any(e[2] for e in es)), (n, False), (n, rough))
        bent = [(0, 0), (200, 0), (388, 68), (541, 197), (641, 370), (641, 900), (0, 900)]            # edges of 200 bent 20 deg each
        self.assertFalse(any(e[2] for e in L.contour(bent)))
        self.assertEqual(L.contour(ngon(16, 40), rough=True)[0], 'circle')                         # CypNest's own coarse arcs: 0.77 mm
        self.assertEqual(len(L.contour(ngon(16, 40))), 16)

    def test_more_than_half_a_turn_is_drawn_in_two(self):
        p = arc(50, 50, 30, -60, 240, 20)
        es = [e for e in L.contour(p + [(35, -40), (65, -40)]) if e[2]]
        self.assertEqual(len(es), 2)
        for e in es: self.assertLess(abs(e[2]), 1.0); self.assertAlmostEqual(radius(e), 30, places=1)

    def test_turned_and_either_way_round(self):
        for way in (1, -1):
            for th in (0, 37.3, 180):
                g = affinity.rotate(Polygon(slot(100, 200)), th, origin=(0, 0))
                es = L.contour(list(g.exterior.coords)[::way])
                a = [e for e in es if e[2]]
                self.assertEqual((len(es), len(a)), (4, 2), (way, th))
                self.assertAlmostEqual(Polygon(L.ring(es)).area, 6 * 10 + math.pi * 25, delta=0.3)

    def test_every_drawing_of_the_library_keeps_its_shape(self):
        # an arc stands for its chords only where it runs through their corners: no outline moves by more than 0.4 mm
        S = json.load(open(GEO, encoding='utf-8')); arcs = 0
        for k, o in S.items():
            for r in [o['outer'], *(o.get('holes') or [])]:
                es = L.contour(r)
                if len(r) < 4: continue
                if es[0] == 'circle': continue
                q = L.ring(es); line = LineString(q + q[:1]); arcs += sum(1 for e in es if e[2])
                self.assertTrue(Polygon(q).is_valid, k)
                self.assertLess(shapely.distance(shapely.points(r), line).max(), 0.2, k)
                self.assertLess(LineString(r).hausdorff_distance(line), 0.4, k)
        self.assertGreater(arcs, 2000)


class CommonLine(unittest.TestCase):
    def test_two_plates_side_by_side_share_one_line(self):
        cuts = L.program([piece(box(3, 3, 323, 123)), piece(box(323, 3, 643, 123))])
        self.assertEqual([c['closed'] for c in cuts], [True, False])
        self.assertAlmostEqual(L.length(cuts), 2 * 880 - 120, places=6)
        self.assertEqual(twice(cuts), 0)

    def test_a_part_of_an_edge_is_shared(self):
        # a small plate in the middle of a long edge; two more that meet on it: every line once, nothing missing
        P = [box(0, 0, 100, 1000), box(100, 200, 180, 300), box(100, 400, 180, 500), box(100, 500, 180, 620)]
        cuts = L.program([piece(p) for p in P])
        self.assertAlmostEqual(L.length(cuts), shapely.union_all([p.boundary for p in P]).length, places=6)
        self.assertEqual(twice(cuts), 0)
        whole = shapely.union_all(lines(cuts))
        for p in P: self.assertLess(p.boundary.hausdorff_distance(whole.intersection(p.boundary.buffer(0.01))), 0.02)

    def test_an_edge_a_hair_off_is_the_same_cut_and_a_gap_is_not(self):
        near = L.program([piece(box(0, 0, 100, 100)), piece(box(100.05, 0, 180, 100))])
        self.assertAlmostEqual(L.length(near), 400 + 2 * 79.95 + 100, places=6)
        apart = L.program([piece(box(0, 0, 100, 100)), piece(box(102, 0, 180, 100))])
        self.assertEqual([c['closed'] for c in apart], [True, True])

    def test_a_sure_piece_stays_whole_beside_one_to_be_replaced(self):
        # the CHECK piece is the bigger one, and still the sure piece keeps the shared line: taking the red lines out leaves it whole
        cuts = L.program([piece(box(100, 0, 500, 400), exact=False), piece(box(0, 0, 100, 100))])
        self.assertEqual({c['piece']: c['closed'] for c in cuts}, {0: False, 1: True})

    def test_a_piece_all_round_shared_has_no_line_of_its_own(self):
        P = [box(0, 0, 300, 100), box(0, 200, 300, 300), box(0, 100, 100, 200), box(200, 100, 300, 200), box(100, 100, 200, 200)]
        cuts = L.program([piece(p) for p in P])
        self.assertAlmostEqual(L.length(cuts), shapely.union_all([p.boundary for p in P]).length, places=6)

    def test_a_slanted_common_line(self):
        a = Polygon([(0, 0), (75, 0), (0, 65)]); b = Polygon([(75, 65), (0, 65), (75, 0)])
        for th in (0, 23.7):
            cuts = L.program([piece(affinity.rotate(g, th, origin=(0, 0))) for g in (a, b)])
            self.assertAlmostEqual(L.length(cuts), 2 * (75 + 65) + math.hypot(75, 65), places=4)

    def test_no_arc_runs_into_a_neighbour(self):
        # two pieces that touch along a chord of the first: the true arc would cut 0.1 mm into the second
        disc = Polygon(arc(0, 0, 60, 0, 360, 48)[:-1]); a, b = disc.exterior.coords[0], disc.exterior.coords[1]
        out = [(p[0] + (b[1] - a[1]) * 5, p[1] - (b[0] - a[0]) * 5) for p in (b, a)]
        beside = Polygon([a, b, *out])
        self.assertLess(disc.intersection(beside).area, 1e-6)
        cuts = L.program([piece(disc), piece(beside)])
        self.assertEqual([c['kind'] for c in cuts], ['line', 'line'])
        self.assertFalse(any(e[2] for c in cuts for e in c['edges']))
        self.assertEqual([c['kind'] for c in L.program([piece(disc), piece(affinity.translate(beside, 5, 0))])], ['circle', 'line'])


    def test_no_arc_of_a_hole_runs_into_the_piece_in_it(self):
        bump = arc(100, 0, 20, 180, 0, 8)                                      # the hole's edge comes 20 mm into the hole
        host = Polygon(box(-50, -50, 300, 300).exterior, [[(0, 0), *bump, (200, 0), (200, 200), (0, 200)]])
        a, b = bump[4], bump[5]; dx, dy = b[1] - a[1], a[0] - b[0]
        inner = Polygon([a, b, (b[0] - dx * 3, b[1] - dy * 3), (a[0] - dx * 3, a[1] - dy * 3)])
        self.assertTrue(Polygon(host.interiors[0]).buffer(1e-6).covers(inner)); self.assertLess(host.intersection(inner).area, 1e-6)
        bows = lambda cuts: sum(1 for c in cuts if c['kind'] == 'line' for e in c['edges'] if e[2])
        self.assertEqual(bows(L.program([piece(host), piece(inner)])), 0)
        self.assertGreater(bows(L.program([piece(host), piece(affinity.translate(inner, 0, 30))])), 0)


class Order(unittest.TestCase):
    def test_holes_first_and_what_lies_in_a_hole_before_it(self):
        frame = Polygon(box(0, 0, 500, 500).exterior, [box(100, 100, 400, 400).exterior, slot(20, 20)])
        inner = Polygon(box(100, 100, 300, 300).exterior, [slot(150, 150)])
        cuts = L.program([piece(frame, circles=[(450, 450, 8)]), piece(inner, circles=[(250, 250, 5)])])
        def what(c):
            if c['kind'] == 'circle': return 'hole'
            b = shapely.union_all([LineString(L.along(e)) for e in c['edges']]).bounds
            return 'hole' if b[2] - b[0] < 50 else {0: 'frame', 1: 'inner'}[c['piece']] + ('' if b[0] < 1 else ' in')
        got = [what(c) for c in cuts]
        self.assertEqual(got[:4], ['hole'] * 4)
        self.assertEqual(got[-1], 'frame')
        self.assertLess(got.index('inner in'), max(k for k, g in enumerate(got) if g == 'frame in') + 1)
        self.assertEqual(got[4], 'inner in')

    def test_the_inside_of_a_letter(self):
        """a line within a hole, cut before it; not where another piece lies in that hole"""
        a = Polygon(box(0, 0, 500, 500).exterior, [box(100, 100, 140, 160).exterior]); letter = dict(piece(a), letters=[list(box(110, 120, 130, 140).exterior.coords)])
        size = lambda c: round(shapely.union_all([LineString(L.along(e)) for e in c['edges']]).length)
        self.assertEqual([size(c) for c in L.program([letter])], [80, 200, 2000]); self.assertEqual([size(c) for c in L.program([letter, piece(box(105, 105, 125, 125))])], [80, 200, 2000])
        self.assertEqual([c['piece'] for c in L.program([letter, piece(box(105, 105, 125, 125))])], [1, 0, 0])

    def test_letters_from_the_inside_out(self):
        """nothing is cut in a disc that has fallen out: also in a round hole, and a loop within a loop"""
        ring = lambda r: list(Point(200, 200).buffer(r, quad_segs=16).exterior.coords)
        got = L.program([dict(piece(box(0, 0, 500, 500), circles=[(200, 200, 45)]), letters=[ring(20), ring(8), ring(14)])]); self.assertEqual([round(c['circle'][2]) if c['kind'] == 'circle' else 'out' for c in got], [8, 14, 20, 45, 'out'])

    def test_it_opens_on_its_sheet(self):
        d = ezdxf.read(io.StringIO(X.to_dxf(dict(W=1220, H=2440), [(1, piece(box(3, 3, 323, 123)))]))); self.assertEqual((tuple(d.header['$EXTMIN'])[:2], tuple(d.header['$EXTMAX'])[:2]), ((0, 0), (1220, 2440)))

    def test_the_file_reads_back(self):
        a = Polygon(box(3, 3, 323, 123).exterior, [slot(20, 20)]); b = box(323, 3, 643, 123)
        pcs = [(1, piece(a, circles=[(200, 60, 10)])), (2, piece(b, exact=False))]
        e = list(ezdxf.read(io.StringIO(X.to_dxf(dict(W=1220, H=2440), pcs))).modelspace())
        self.assertEqual([(x.dxftype(), x.dxf.layer) for x in e], [('LWPOLYLINE', 'SHEET'), ('CIRCLE', 'CUT'), ('LWPOLYLINE', 'CUT'), ('LWPOLYLINE', 'CUT'), ('LWPOLYLINE', 'CHECK')])
        bow = [p for p in e[2].get_points('xyb') if p[2]]
        self.assertEqual((len(bow), e[2].closed, e[3].closed, e[4].closed), (2, True, True, False))
        got = shapely.LineString([(v.x, v.y) for v in dxfpath.make_path(e[2]).flattening(0.001)])
        self.assertAlmostEqual(got.length, 2 * 6 + 10 * math.pi, places=1)
        self.assertEqual([tuple(p)[:2] for p in e[4].get_points('xy')], [(323, 3), (643, 3), (643, 123), (323, 123)] if e[4].get_points('xy')[0][1] == 3 else [(323, 123), (643, 123), (643, 3), (323, 3)])


if __name__ == '__main__':
    unittest.main()
