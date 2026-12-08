# Nest DXF export (Beda 08-12, thread "Export nesting results as DXF"): one cut-ready DXF per LAYOUT of every nesting block
# (a layout = one cutting program, cut `n` times, like a CypCut "Result"), written beside the PNG drawings at every build.
#   * Format as the operator's own CypCut nest exports: DXF R2004, mm, origin = sheet corner, X = sheet short side (sheet x),
#     Y = long side (sheet y). No text in the file (a laser could cut it); what is on each sheet is in index.csv.
#   * Layers: CUT = parts drawn from their DRAWING geometry (10_TX_Library/geometry, 'geo:' outlines matched with High
#     confidence, D042 index) at their true size,
#     only turned and moved to where the nest placed them (no stretch); holes as true CIRCLEs. CHECK (red) = a piece whose
#     exact shape is not sure (Beda's card 12:56Z): no drawing outline (rectangle stand-in), outline learned from a CypNest
#     program, drawing geometry of Medium confidence, drawing size not the plan size (the nest stretched it, D073), placed
#     shape that does not match the drawing, or a piece that would overlap another / leave the sheet. It is drawn as the nest placed it and the file name gets
#     _CHECK, so the operator replaces it in CypCut. SHEET (grey) = the sheet outline, not a cut.
#   * Lead-in, kerf compensation and cut order are NOT in the file: CypCut adds them per machine and material.
#   * Deterministic: same blocks -> same bytes (fixed DXF header metadata, sorted pieces, fixed ZIP dates).
import csv, io, math, os, re, zipfile
import shapely
from shapely import affinity
from shapely.geometry import Polygon, box

SIZE_TOL_MM = 0.5        # drawing bbox vs plan L x W: within this the drawing is cut as drawn (else CHECK)
MATCH_MM = 1.0           # drawing outline placed over the nested shape: max Hausdorff distance (nest outlines are simplified 0.2 mm)
OVERLAP_MM = 0.25        # two exact pieces that still overlap when each is shrunk by this -> both CHECK. Gap 0 common lines
                         # touch, and a drawing up to SIZE_TOL_MM over the plan size may overlap its neighbour by a sliver
                         # thinner than the laser kerf: that is not an overlap
L_CUT, L_CHECK, L_SHEET = 'CUT', 'CHECK', 'SHEET'
_ZIP_DATE = (2026, 1, 1, 0, 0, 0)
INDEX_COLS = ['file', 'day', 'nest_day', 'block', 'machine', 'material', 'thk_mm', 'sheet', 'layout', 'repeat', 'pieces', 'check_pieces',
              'parts', 'check', 'day_zip']


def safe(s):
    """a file-name-safe form of s (letters, digits, - . x kept; the rest one '_')."""
    return re.sub(r'_+', '_', re.sub(r'[^A-Za-z0-9.\-]+', '_', str(s))).strip('_')


def _poly(o):
    """library outline -> Polygon (outer + polyline holes) in its own frame, or None."""
    if not o or len(o.get('outer') or []) < 3: return None
    p = Polygon(o['outer'], [h for h in (o.get('holes') or []) if len(h) > 2]).buffer(0)
    return p if p.geom_type == 'Polygon' and p.area > 0 else None


def _size_ok(o, L, W):
    """the drawing's bbox is the plan size L x W (either way round) within SIZE_TOL_MM."""
    bw, bh = (float(v) for v in o['bbox'])
    a, b = sorted((bw, bh), reverse=True); A, B = sorted((float(L), float(W)), reverse=True)
    return abs(a - A) <= SIZE_TOL_MM and abs(b - B) <= SIZE_TOL_MM


def _angle(g):
    """direction (deg) of the long side of g's minimum rotated rectangle."""
    c = list(g.minimum_rotated_rectangle.exterior.coords)
    e = max(((c[i], c[i + 1]) for i in range(2)), key=lambda s: math.dist(*s))
    return math.degrees(math.atan2(e[1][1] - e[0][1], e[1][0] - e[0][0]))


def _register(P0, G):
    """rigid transform (rotation about (0,0), then move) putting drawing polygon P0 over the placed shape G (no mirror,
    no scale) -> (deg, dx, dy, hausdorff mm). Tries the turns that bring P0's long side onto G's (4 x 90 deg); the move
    centres the bounding boxes (a 0.2 mm simplified outline keeps its extreme points, so its box is the drawing's)."""
    base = _angle(G) - _angle(P0); best = None
    for k in range(4):
        th = round((base + 90 * k) % 360, 9)
        R = affinity.rotate(P0, th, origin=(0, 0))
        (a0, b0, a1, b1), (g0, h0, g1, h1) = R.bounds, G.bounds
        dx, dy = (g0 + g1 - a0 - a1) / 2, (h0 + h1 - b0 - b1) / 2
        d = affinity.translate(R, dx, dy).hausdorff_distance(G)
        if best is None or d < best[3] - 1e-9: best = (th, dx, dy, d)
    return best


def _tf(th, dx, dy):
    c, s = math.cos(math.radians(th)), math.sin(math.radians(th))
    return lambda pts: [(c * x - s * y + dx, s * x + c * y + dy) for x, y in pts]


def _xf_rigid(o, p):
    """rectangle placement (MaxRects / pull-ahead piece) of a drawing outline: the nesting._xf turn (90 deg when the
    drawing and the placed rectangle lie the other way) at scale 1, moved to the rectangle corner."""
    bw, bh = (float(v) for v in o['bbox']); rot = (bw >= bh) != (p.w >= p.h) and abs(bw - bh) > 1e-6
    dw, dh = (bh, bw) if rot else (bw, bh)
    cx, cy = p.x + (p.w - dw) / 2, p.y + (p.h - dh) / 2     # centred: a drawing 0.1 mm over the plan size splits the 0.1 mm
    if rot: return _tf(-90.0, cx, cy + bw)           # (u, v) -> (v, bw - u) as nesting._xf: turned like the PNG drawing
    return _tf(0.0, cx, cy)


def _placed_shape(p, o):
    """the shape the nest placed (sheet frame): true shape, else the outline stretched into its rectangle, else the rectangle."""
    g = getattr(p, 'geom', None)
    if g is not None: return g, []
    if o and len(o.get('outer') or []) > 2:
        import nesting as N
        f, s = N._xf(o, p.x, p.y, p.w, p.h)
        g = Polygon(f(o['outer']), [f(h) for h in (o.get('holes') or []) if len(h) > 2]).buffer(0)
        circ = [(*f([(cx, cy)])[0], r * s) for cx, cy, r in (o.get('circles') or [])]
        if g.geom_type == 'Polygon' and g.area > 0: return g, circ
    return box(p.x, p.y, p.x + p.w, p.y + p.h), []


def piece(p, row, O):
    """-> dict(exact, reason, poly (sheet frame), circles [(x, y, r)]) of one placed piece. row = its block row
    (L, W, outline). Exact only from the part's drawing geometry ('geo:' outline) at the plan size, placed rigidly."""
    key = row.outline if isinstance(row.outline, str) and row.outline else None
    o = O.get(key) if key else None
    P0 = _poly(o)
    def check(reason):
        g, circ = _placed_shape(p, o)
        return dict(exact=False, reason=reason, poly=g, circles=circ)
    if P0 is None: return check('no drawing outline: rectangle of the plan size')
    if not key.startswith('geo:'): return check('outline learned from a CypNest program, not the drawing')
    gc = getattr(row, 'geo_conf', None)
    if isinstance(gc, str) and gc and gc != 'High': return check(f'drawing geometry of {gc} confidence: check the drawing')
    if not _size_ok(o, row.L, row.W):
        bw, bh = (float(v) for v in o['bbox'])
        return check(f'drawing {bw:g} x {bh:g} is not the plan size {float(row.L):g} x {float(row.W):g}')
    g = getattr(p, 'geom', None)
    if g is not None:
        th, dx, dy, d = _register(P0, g)
        if d > MATCH_MM: return check(f'placed shape differs from the drawing by {d:.1f} mm')
        f = _tf(th, dx, dy)
    else:
        f = _xf_rigid(o, p)
    poly = Polygon(f(o['outer']), [f(h) for h in (o.get('holes') or []) if len(h) > 2]).buffer(0)
    circ = [(*f([(cx, cy)])[0], float(r)) for cx, cy, r in (o.get('circles') or [])]
    return dict(exact=True, reason='', poly=poly, circles=circ)


def layout(bk, b, O):
    """the pieces of one layout sheet b -> [(row no, piece dict)] in a fixed order, with the sheet checks applied:
    an exact piece outside the sheet or overlapping another exact piece becomes CHECK."""
    RW = bk['rows'].set_index('no')
    out = [(int(p.key), piece(p, RW.loc[p.key], O)) for p in sorted(b.placed, key=lambda q: (int(q.key), round(q.x, 3), round(q.y, 3)))]
    sheet = box(-0.05, -0.05, bk['W'] + 0.05, bk['H'] + 0.05)
    ex = [i for i, (_, x) in enumerate(out) if x['exact']]
    for i in ex:
        if not sheet.contains(out[i][1]['poly']): out[i][1].update(exact=False, reason='drawing outline leaves the sheet')
    while True:     # an exact piece whose drawing overlaps any other piece (exact, or a CHECK piece as nested) -> CHECK
        core = [x['poly'].buffer(-OVERLAP_MM, join_style='mitre') for _, x in out]
        tree = shapely.STRtree(core)
        bad = {i for i, (_, x) in enumerate(out) if x['exact'] and any(j != i and core[i].intersects(core[j]) for j in tree.query(core[i]))}
        if not bad: return out
        for i in bad: out[i][1].update(exact=False, reason='drawing outline overlaps another piece')


def _ring(msp, coords, layer):
    pts = [(round(x, 4), round(y, 4)) for x, y in coords]
    if len(pts) > 1 and pts[0] == pts[-1]: pts = pts[:-1]
    if len(pts) > 2: msp.add_lwpolyline(pts, close=True, dxfattribs=dict(layer=layer))


def to_dxf(bk, pieces):
    """-> DXF text of one layout: SHEET frame, CUT / CHECK contours (outer + holes as closed polylines, holes as circles)."""
    import ezdxf
    keep = ezdxf.options.write_fixed_meta_data_for_testing
    ezdxf.options.write_fixed_meta_data_for_testing = True        # no clock / random GUID in the file (deterministic)
    try:
        doc = ezdxf.new('R2004'); doc.header['$INSUNITS'] = 4; doc.header['$MEASUREMENT'] = 1
        doc.layers.add(L_CUT, color=7); doc.layers.add(L_CHECK, color=1); doc.layers.add(L_SHEET, color=8)
        msp = doc.modelspace()
        _ring(msp, [(0, 0), (bk['W'], 0), (bk['W'], bk['H']), (0, bk['H'])], L_SHEET)
        for _, x in pieces:
            lay = L_CUT if x['exact'] else L_CHECK
            for g in (x['poly'].geoms if hasattr(x['poly'], 'geoms') else [x['poly']]):
                _ring(msp, g.exterior.coords, lay)
                for h in g.interiors: _ring(msp, h.coords, lay)
            for cx, cy, r in x['circles']:
                msp.add_circle((round(cx, 4), round(cy, 4)), round(r, 4), dxfattribs=dict(layer=lay))
        s = io.StringIO(); doc.write(s); return s.getvalue()
    finally:
        ezdxf.options.write_fixed_meta_data_for_testing = keep


def clear(out_dir):
    """remove the last build's DXF / ZIP / index / ERROR files of out_dir (a failed export never leaves old programs linked)."""
    os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):
        if f.lower().endswith(('.dxf', '.zip')) or f in ('index.csv', 'ERROR.txt'): os.remove(os.path.join(out_dir, f))


def write_all(blocks, out_dir, O, day_labels=None):
    """every layout of every block -> out_dir/<file>.dxf, one ZIP per day + ALL_DXF.zip, index.csv. Old .dxf / .zip files of
    out_dir are removed first (a new build replaces the last one). -> index rows (dicts, INDEX_COLS)."""
    day_labels = day_labels or {}
    clear(out_dir)
    rows, by_day = [], {}           # by_day: day ZIP names in build order
    for bk in blocks:
        dl = day_labels.get(bk['day'], bk['day']); dz = safe(dl) + '_DXF.zip'
        for k, (b, n) in enumerate(bk['lay'], 1):
            pcs = layout(bk, b, O)
            chk = [(no, x['reason']) for no, x in pcs if not x['exact']]
            name = safe(f"{dl}_{bk['machine']}_{bk['mat']}_{bk['thk']:g}mm_{bk['size']}_N{bk['i']:02d}_L{k:02d}_x{n}") + ('_CHECK' if chk else '') + '.dxf'
            with open(os.path.join(out_dir, name), 'w', encoding='utf-8', newline='\n') as f: f.write(to_dxf(bk, pcs))
            cnt, RW = {}, bk['rows'].set_index('no')
            for no, _ in pcs: cnt[no] = cnt.get(no, 0) + 1
            why = {}
            for no, r in chk: why.setdefault(no, r)
            rows.append(dict(file=name, day=dl, nest_day=bk['day'], block=bk['tab'], machine=bk['machine'], material=bk['mat'], thk_mm=bk['thk'],
                             sheet=bk['size'], layout=k, repeat=n, pieces=len(pcs), check_pieces=len(chk),
                             parts='; '.join(f"#{no} {RW.at[no, 'model']} {RW.at[no, 'assy']} {RW.at[no, 'part']} x{c}" for no, c in sorted(cnt.items())),
                             check='; '.join(f'#{no}: {r}' for no, r in sorted(why.items())), day_zip=dz))
            by_day[dz] = True
    def index(rs):
        s = io.StringIO(); w = csv.DictWriter(s, INDEX_COLS, lineterminator='\n'); w.writeheader(); w.writerows(rs); return s.getvalue()
    with open(os.path.join(out_dir, 'index.csv'), 'w', encoding='utf-8', newline='') as f: f.write(index(rows))
    def zipf(name, rs):            # the layouts of rs + their own index.csv
        with zipfile.ZipFile(os.path.join(out_dir, name), 'w', zipfile.ZIP_DEFLATED) as z:
            for fn in [r['file'] for r in rs]:
                with open(os.path.join(out_dir, fn), 'rb') as fh: z.writestr(zipfile.ZipInfo(fn, _ZIP_DATE), fh.read(), zipfile.ZIP_DEFLATED)
            z.writestr(zipfile.ZipInfo('index.csv', _ZIP_DATE), index(rs).encode('utf-8'), zipfile.ZIP_DEFLATED)
    for dz in by_day: zipf(dz, [r for r in rows if r['day_zip'] == dz])
    if rows: zipf('ALL_DXF.zip', rows)
    return rows
