# Nest DXF export (Beda 08-12, thread "Export nesting results as DXF"): one cut-ready DXF per LAYOUT of every nesting block
# (a layout = one cutting program, cut `n` times), written beside the PNG drawings at every build. The file goes straight into the
# machine (Beda 31-12): no nesting program stands between it and the cut.
#   * DXF R2004, mm, origin = sheet corner, X = sheet short side (sheet x), Y = long side (sheet y). Everything in the file is cut, but
#     the layer MARK: no text, and no frame of the sheet (the machine would cut it); the header says the sheet's size.
#   * Layers: CUT = parts drawn from their DRAWING geometry (10_TX_Library/geometry, or the project's drawing; 'geo:' outlines matched
#     with High confidence, D042 index) at their true size, only turned and moved to where the nest placed them (no stretch).
#   * A piece whose exact shape is not known (no drawing of it, an outline learned from an old cutting program, a drawing of Medium
#     confidence or of another size, a placed shape that does not match, a piece that would overlap another / leave the sheet) makes the
#     layout NOT READY: its file is a draft, _NOT-READY in its name, with that piece as the nest placed it on the layer NO_DRAWING; it
#     stands in no ZIP, and index.csv names each such part and why (missing). A part cut by the shape that
#     other models draw it with (core/project_library.outlines) is sure, and is named with those models (borrowed).
#   * The lines are ready for the machine (nest_lines.py, Beda 30-12): arcs are true arcs (a polyline's bulge) and round holes true
#     CIRCLEs; a straight edge two pieces share is there ONCE, whole in one of them (a CUT piece before one without a drawing), the other an open
#     line; holes come before outlines.
#   * Two straight cuts of two pieces less than 2 mm apart (D250: nest_tidy.press brings them together or apart where the sheet has the
#     room) are said place by place in index.csv (near_cuts, near_text) and the file name gets _GAP: no surprise at the machine.
#   * Lead-in and kerf compensation are NOT in the file: the machine adds them per material.
#   * Deterministic: same blocks -> same bytes (fixed DXF header metadata, sorted pieces, fixed ZIP dates).
import csv, datetime, io, json, math, os, re, zipfile
from collections import Counter
import shapely
from shapely import affinity
from shapely.geometry import Polygon, box
import nest_lines

SIZE_TOL_MM = 0.5        # drawing bbox vs plan L x W: within this the drawing is cut as drawn
READ_TOL_MM = 1.0        # ... of an outline out of an uploaded drawing (core/project_library.outlines): the drawing's own size is cut, the plan rounds
MATCH_MM = 1.0           # drawing outline placed over the nested shape: max Hausdorff distance (nest outlines are simplified 0.2 mm)
OVERLAP_MM2 = 0.01       # #430 (D068 / release item 11): two pieces may touch (gap 0 common line, D061); a shared area above
                         # this is an overlap, however thin. The nest places an exact piece at its drawing size
                         # (nesting.cut_size), so the drawing cannot reach its neighbour. Only an operator program sheet
                         # (D164) lets its pieces enter each other by its NR40 hairline (D175).
L_CUT, L_NONE, L_MARK = 'CUT', 'NO_DRAWING', 'MARK'
_ZIP_DATE = (2026, 1, 1, 0, 0, 0)
INDEX_COLS = ['file', 'day', 'nest_day', 'block', 'machine', 'material', 'thk_mm', 'sheet', 'layout', 'repeat', 'pieces', 'check_pieces',
              'parts', 'check', 'missing', 'borrowed', 'near_cuts', 'near_text', 'day_zip', 'use_pct', 'remnant']


def safe(s):
    """a file-name-safe form of s (letters, digits, - . x kept; the rest one '_')."""
    return re.sub(r'_+', '_', re.sub(r'[^A-Za-z0-9.\-]+', '_', str(s))).strip('_')


def _poly(o):
    """library outline -> Polygon (outer + polyline holes) in its own frame, or None."""
    if not o or len(o.get('outer') or []) < 3: return None
    p = Polygon(o['outer'], [h for h in (o.get('holes') or []) if len(h) > 2]).buffer(0)
    return p if p.geom_type == 'Polygon' and p.area > 0 else None


def _shape(o, f, s=1.0):
    """drawing outline o mapped by f (point list -> point list) -> (Polygon, circles [(x, y, r * s)])."""
    g = Polygon(f(o['outer']), [f(h) for h in (o.get('holes') or []) if len(h) > 2]).buffer(0)
    return g, [(*f([(cx, cy)])[0], float(r) * s) for cx, cy, r in (o.get('circles') or [])]


def size_ok(o, L, W):     # #430: also nesting.cut_size (a part cut as drawn is nested at the drawing's size)
    """the drawing's bbox is the plan size L x W (either way round) within SIZE_TOL_MM."""
    tol = (READ_TOL_MM if o.get('read') else SIZE_TOL_MM) + 1e-6
    bw, bh = (float(v) for v in o['bbox'])
    a, b = sorted((bw, bh), reverse=True); A, B = sorted((float(L), float(W)), reverse=True)
    return abs(a - A) <= tol and abs(b - B) <= tol


def _angle(g):
    """direction (deg) of the long side of g's minimum rotated rectangle (nest_patterns._frame)."""
    from nest_patterns import _frame
    return _frame(g)[0]


def _register(P0, G):
    """rigid transform (rotation about (0,0), then move) putting drawing polygon P0 over the placed shape G (no mirror,
    no scale) -> (deg, dx, dy, hausdorff mm). Tries the turns that bring P0's long side onto G's (4 x 90 deg); the move
    centres the bounding boxes (a 0.2 mm simplified outline keeps its extreme points, so its box is the drawing's). Of turns that
    fit alike (a rectangle whose holes the nest left out) the smallest is taken, not the one that rounding makes nearer by a hair: the
    file made again from the nesting's own tables is the same file."""
    if P0.interiors and not G.interiors: P0 = Polygon(P0.exterior)      # a way of nesting that lays the outline alone: its holes are no difference
    base = _angle(G) - _angle(P0); best = None; tried = []
    # last the four square turns, when none fits: a corner that the nest rounded off (0.2 mm) can tilt the long side of a shape that is not square
    for th in [round((base + 90 * k) % 360, 9) for k in range(4)] + [0.0, 90.0, 180.0, 270.0]:
        if len(tried) >= 4 and best[3] <= MATCH_MM: break
        tried.append(th); R = affinity.rotate(P0, th, origin=(0, 0))
        (a0, b0, a1, b1), (g0, h0, g1, h1) = R.bounds, G.bounds
        dx, dy = (g0 + g1 - a0 - a1) / 2, (h0 + h1 - b0 - b1) / 2
        d = affinity.translate(R, dx, dy).hausdorff_distance(G)
        if best is None or d < best[3] - 1e-4 or d < best[3] + 1e-4 and round(th, 3) % 360 < round(best[0], 3) % 360: best = (th, dx, dy, d)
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


def _beside(o, g):
    """the round holes of outline o on the shape g that the nest placed: a true shape goes to the nest without them (they are beside the outline)
    -> [(x, y, r)], none when g is another shape. Turn and stretch (D073: nested at the plan size) are found from the shapes: of the turns whose outer
    lines fit, those where the whole shape differs least (a plate lies alike half round, its windows do not); of these the one that is stretched
    least, which is how the plan size is laid on an outline (longer side on longer side: a plate that is nearly square is turned, not pulled)."""
    if not o or not o.get('circles') or g.geom_type != 'Polygon': return []
    P0 = _poly(o)
    if P0 is None: return []
    if not g.interiors: P0 = Polygon(P0.exterior)
    (a0, b0, a1, b1), base, fit = P0.bounds, _angle(g) - _angle(P0), []
    for th in dict.fromkeys(round(t % 360, 6) % 360 for t in (0, 90, 180, 270, *(base + 90 * k for k in range(4)))):
        U = affinity.rotate(g, -th, origin=(0, 0)); u0, v0, u1, v1 = U.bounds; sx, sy = (u1 - u0) / (a1 - a0), (v1 - v0) / (b1 - b0)
        if not (0.85 <= sx <= 1.15 and 0.85 <= sy <= 1.15): continue          # nest_sparrow_adapter._part: beyond it the outline is not used
        m = sx, 0, 0, sy, u0 - a0 * sx, v0 - b0 * sy; P = affinity.affine_transform(P0, m)
        if Polygon(P.exterior).hausdorff_distance(Polygon(U.exterior)) <= MATCH_MM: fit.append((P.symmetric_difference(U).area, round(abs(math.log(sx)) + abs(math.log(sy)), 5), th, m))
    if not fit: return []
    least = min(f[0] for f in fit); _, _, th, (sx, _, _, sy, dx, dy) = min((f for f in fit if f[0] <= least + 1), key=lambda f: f[1:3]); f = _tf(th, 0, 0)
    return [(*f([(x * sx + dx, y * sy + dy)])[0], float(r) * (sx + sy) / 2) for x, y, r in o['circles']]


def _placed_shape(p, o):
    """the shape the nest placed (sheet frame): true shape, else the outline stretched into its rectangle, else the rectangle."""
    g = getattr(p, 'geom', None)
    if g is not None:
        kept = getattr(p, 'circles', None)        # (the shape they are of, its round holes): nest_tidy.press
        return g, kept[1] if kept and kept[0] is g else _beside(o, g)
    if o and len(o.get('outer') or []) > 2:
        import nesting as N
        g, circ = _shape(o, *N._xf(o, p.x, p.y, p.w, p.h))
        if g.geom_type == 'Polygon' and g.area > 0: return g, circ
    return box(p.x, p.y, p.x + p.w, p.y + p.h), []


def piece(p, row, O):
    """-> dict(exact, reason, poly (sheet frame), circles [(x, y, r)]) of one placed piece. row = its block row
    (L, W, outline). Exact only from the part's drawing geometry ('geo:' outline) at the plan size, placed rigidly."""
    key = row.outline if isinstance(row.outline, str) and row.outline else None
    o = O.get(key) if key else None
    P0 = _poly(o)
    nested = _placed_shape(p, o)                     # the shape the nest placed (what a piece without a sure drawing is drawn as)
    n = len([h for h in o.get('holes') or [] if len(h) > 2]) + len(o.get('circles') or []) - len(nested[0].interiors) - len(nested[1]) if P0 is not None else 0
    short = f'; {n} of its holes not in this file' if n > 0 else ''          # said wherever the piece is drawn as the nest placed it
    def check(reason):
        return dict(exact=False, reason=reason + short, poly=nested[0], circles=nested[1], nested=nested)
    if P0 is None: return check('no drawing of it')
    if not key.startswith('geo:'): return check('its shape is known from an old cutting program only')
    gc = getattr(row, 'geo_conf', None)
    if isinstance(gc, str) and gc and gc != 'High': return check('its drawing was not matched for sure')
    if not size_ok(o, row.L, row.W):
        bw, bh = (float(v) for v in o['bbox'])
        return check(f'its drawing is {bw:g} x {bh:g}, the plan has {float(row.L):g} x {float(row.W):g}')
    g = getattr(p, 'geom', None)
    if g is not None:
        th, dx, dy, d = _register(P0, g)
        if d > MATCH_MM: return check(f'it was laid with a shape that differs from its drawing by {d:.1f} mm')
        f = _tf(th, dx, dy)
    else:
        f = _xf_rigid(o, p)
    poly, circ = _shape(o, f)
    return dict(exact=True, reason='', poly=poly, circles=circ, nested=nested, short=short, letters=[f(c) for c in o.get('letters') or []], marks=[f(c) for c in o.get('marks') or []])          # the insides of letters: lines within its holes


def _order(p): return int(p.key), round(p.x, 3), round(p.y, 3)          # the pieces of a sheet as layout() gives them


def layout(bk, b, O, RW=None, left=None):
    """the pieces of one layout sheet b -> [(row no, piece dict)] in a fixed order, with the sheet checks applied:
    an exact piece outside the sheet or overlapping another piece is one without a sure drawing. RW = bk['rows'] by 'no' (built once per block).
    left (a list): gets the overlaps that remain (the nest itself overlaps; write_all writes no file then)."""
    if RW is None: RW = bk['rows'].set_index('no')
    out = [(int(p.key), piece(p, RW.loc[p.key], O)) for p in sorted(b.placed, key=_order)]
    sheet = box(-0.05, -0.05, bk['W'] + 0.05, bk['H'] + 0.05)
    for _, x in out:
        if x['exact'] and not sheet.contains(x['poly']): _as_nested(x, 'by its drawing it leaves the sheet: nest again')
    # an exact piece whose drawing overlaps any other piece (exact, or drawn as nested) is drawn as nested too.
    # That changes its shape, so the overlaps are looked for again until none is left among exact pieces; overlaps() is
    # the last word on the layout (write_all refuses one).
    while True:
        bad = overlaps([x for _, x in out], getattr(b, 'hairline', 0.0))
        pairs = [(i, j) for i, j in bad if out[i][1]['exact'] or out[j][1]['exact']]
        if not pairs:
            if left is not None: left[:] = bad
            return out
        i, j = pairs[0]                    # one piece at a time: the one whose drawing leaves the place the nest gave it
        _as_nested(max((out[q][1] for q in (i, j) if out[q][1]['exact']), key=_outside), 'by its drawing it overlaps another piece: nest again')


def _outside(x):
    """area of piece x's cut shape outside the shape the nest placed"""
    return x['poly'].difference(x['nested'][0]).area


def _as_nested(x, reason):
    """piece x has no sure drawing here: drawn as the nest placed it (the shape the nest checked against its neighbours and the sheet)."""
    x.update(exact=False, reason=reason + x.get('short', ''), poly=x['nested'][0], circles=x['nested'][1], letters=[], marks=[])


def near_cuts(pcs, theirs=()):
    """pcs = layout()'s pieces -> a line for every two pieces whose straight cuts run a hair apart (nest_ways.strips, the rule of the press), the
    longest first; not where nest_lines writes one line for both. theirs: the places in pcs of an operator program's own pieces, cut as the operator laid them"""
    import nest_ways                                 # the door to the lab
    P = [x['poly'] for _, x in pcs]; by = {}
    for length, near, wide, _, a, b in nest_ways.strips(P):
        if wide > nest_lines.SHARED_MM and not (a in theirs and b in theirs): by.setdefault((a, b), []).append((length, near, wide))
    out = []
    for (a, b), s in sorted(by.items(), key=lambda kv: (-round(sum(x[0] for x in kv[1]), 1), kv[0])):
        c = P[a].buffer(2).intersection(P[b].buffer(2)).centroid; lo, hi = max(0.0, min(x[1] for x in s)), max(x[2] for x in s)
        out.append(f"#{pcs[a][0]} and #{pcs[b][0]} near x {c.x:.0f}, y {c.y:.0f}: {lo:.2f}{f' to {hi:.2f}' if hi - lo > 0.05 else ''} mm apart over {sum(x[0] for x in s):.0f} mm")
    return out


def overlaps(pieces, hairline=0.0):
    """pairs (i, j) of pieces whose shapes share more than OVERLAP_MM2 (touching is fine). hairline > 0 (an operator program
    sheet, NR40): each piece shrunk by it first."""
    core = [x['poly'].buffer(-hairline, join_style='mitre') if hairline > 0 else x['poly'] for x in pieces]
    tree = shapely.STRtree(core); out = []
    for i, g in enumerate(core):
        for j in tree.query(g, predicate='intersects'):
            if j > i and g.intersection(core[j]).area > OVERLAP_MM2: out.append((i, int(j)))
    return out


def _line(msp, edges, closed, layer):
    """edges [(start, end, bulge)] as one polyline, its arcs true arcs"""
    pts = [(round(p[0], 4), round(p[1], 4), round(b, 9)) for p, _, b in edges]
    if not closed: pts.append((round(edges[-1][1][0], 4), round(edges[-1][1][1], 4), 0.0))
    msp.add_lwpolyline(pts, format='xyb', close=closed, dxfattribs=dict(layer=layer))


def to_dxf(bk, pieces):
    """-> DXF text of one layout: the lines in cutting order (nest_lines.program): holes as circles,
    arcs as arcs, an edge two pieces share once."""
    import ezdxf
    keep = ezdxf.options.write_fixed_meta_data_for_testing
    ezdxf.options.write_fixed_meta_data_for_testing = True        # no clock / random GUID in the file (deterministic)
    try:
        doc = ezdxf.new('R2004'); doc.header['$INSUNITS'] = 4; doc.header['$MEASUREMENT'] = 1
        size = (0, 0, 0), (bk['W'], bk['H'], 0); doc.modelspace().reset_extents(*size); doc.header['$EXTMIN'], doc.header['$EXTMAX'] = size; doc.set_modelspace_vport(1.05 * bk['H'], (bk['W'] / 2, bk['H'] / 2))          # it opens on its sheet
        doc.layers.add(L_CUT, color=7)
        if not all(x['exact'] for _, x in pieces): doc.layers.add(L_NONE, color=8)
        msp = doc.modelspace()
        marks = [nest_lines.contour(m) for _, x in pieces for m in x.get('marks', ())]          # what a person said is marked and not cut: a layer of its own, before the cuts
        if marks: doc.layers.add(L_MARK, color=3)
        for m in filter(None, marks):
            if m[0] == 'circle': msp.add_circle((round(m[1], 4), round(m[2], 4)), round(m[3], 4), dxfattribs=dict(layer=L_MARK))
            else: _line(msp, m, True, L_MARK)
        for c in nest_lines.program([x for _, x in pieces]):
            lay = L_CUT if pieces[c['piece']][1]['exact'] else L_NONE
            if c['kind'] == 'line': _line(msp, c['edges'], c['closed'], lay); continue
            cx, cy, r = c['circle']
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
    rows = []
    for bk in blocks:
        dl = day_labels.get(bk['day'], bk['day']); dz = safe(dl) + '_DXF.zip'
        RW = bk['rows'].set_index('no')
        for k, (b, n) in enumerate(bk['lay'], 1):
            bad = []; pcs = layout(bk, b, O, RW, bad)
            chk = [(no, x['reason']) for no, x in pcs if not x['exact']]
            own = int(getattr(b, 'program_n', 0) or 0) if getattr(b, 'program', None) else 0
            near = [] if bad else near_cuts(pcs, {i for i, q in enumerate(sorted(range(len(b.placed)), key=lambda q: _order(b.placed[q]))) if q < own})
            name = safe(f"{dl}_{bk['machine']}_{bk['mat']}_{bk['thk']:g}mm_{bk['size']}_N{bk['i']:02d}_L{k:02d}_x{n}") + ('_NOT-READY' if chk else '') + ('_GAP' if near else '') + '.dxf'
            if bad:                        # #430: never a cut file with an overlap (the nest itself overlaps: a nest bug).
                name = ''                  # The layout gets no file; its index row says why, the other layouts go on.
                chk = [(pcs[i][0], f'NOT WRITTEN: overlaps #{pcs[j][0]} (nest this block again)') for i, j in bad]
            else:
                with open(os.path.join(out_dir, name), 'w', encoding='utf-8', newline='\n') as f: f.write(to_dxf(bk, pcs))
            cnt = Counter(no for no, _ in pcs)
            why = {}
            for no, r in chk: why.setdefault(no, r)
            missing = [dict(no=no, model=str(RW.at[no, 'model']), part=str(RW.at[no, 'part']), thk=float(bk['thk']), pieces=sum(n == no for n, _ in chk), why=r) for no, r in sorted(why.items())]
            lent = [dict(no=no, model=str(RW.at[no, 'model']), part=str(RW.at[no, 'part']), of=O[RW.at[no, 'outline']]['of']) for no in sorted(cnt) if no not in why and isinstance(RW.at[no, 'outline'], str) and O.get(RW.at[no, 'outline'], {}).get('of')]
            rows.append(dict(file=name, day=dl, nest_day=bk['day'], block=bk['tab'], machine=bk['machine'], material=bk['mat'], thk_mm=bk['thk'],
                             sheet=bk['size'], layout=k, repeat=n, pieces=len(pcs), check_pieces=len(chk),
                             parts='; '.join(f"#{no} {RW.at[no, 'model']} {RW.at[no, 'assy']} {RW.at[no, 'part']} x{c}" for no, c in sorted(cnt.items())),
                             check='; '.join(f'#{no}: {r}' for no, r in sorted(why.items())), missing=json.dumps(missing, ensure_ascii=False) if missing else '', borrowed=json.dumps(lent, ensure_ascii=False) if lent else '', near_cuts=len(near), near_text='; '.join(near), day_zip=dz,
                             use_pct=round(100 * b.used() / (bk['W'] * bk['H'])),          # #432: under NR42 = cut from a remnant
                             remnant='cut from a remnant' if k in bk.get('low_use', ()) else ''))
    def index(rs):
        s = io.StringIO(); w = csv.DictWriter(s, INDEX_COLS, lineterminator='\n'); w.writeheader(); w.writerows(rs); return s.getvalue()
    with open(os.path.join(out_dir, 'index.csv'), 'w', encoding='utf-8', newline='') as f: f.write(index(rows))
    def zipf(name, rs):            # the layouts of rs that are ready to cut + the index.csv of all of them
        with zipfile.ZipFile(os.path.join(out_dir, name), 'w', zipfile.ZIP_DEFLATED) as z:
            for fn in [r['file'] for r in rs if r['file'] and not r['check_pieces']]:
                with open(os.path.join(out_dir, fn), 'rb') as fh: z.writestr(zipfile.ZipInfo(fn, _ZIP_DATE), fh.read(), zipfile.ZIP_DEFLATED)
            z.writestr(zipfile.ZipInfo('index.csv', _ZIP_DATE), index(rs).encode('utf-8'), zipfile.ZIP_DEFLATED)
    for dz in dict.fromkeys(r['day_zip'] for r in rows): zipf(dz, [r for r in rows if r['day_zip'] == dz])
    if rows: zipf('ALL_DXF.zip', rows)
    return rows


# ---- DXF of a nesting already made (#376): plans nested before the export (08-12) or whose export failed get their DXF
# from the build's own files, without nesting again: nest_blocks.csv (blocks) + nest_placements.csv (every piece: where,
# its true shape, its outline key) + the library outlines. The pieces are the build's to 1e-6 mm (the csv rounding), so the
# files are the ones the build writes with today's drawings: a drawing changed since the nesting is checked against the
# placed shape as at the build (true shapes), and a rectangle-engine nest takes today's drawing where its size still fits.
GEO_INDEX = 'tx_part_geometry_index.csv'


def day_label(d):
    """the build's day label of a nest day, as it names the files: build_xlsx3.py's DL ('03-Dec Thu' -> 'Thu 03-Dec-2026') and
    build_xlsx3.py's own ('Tue 01-Dec' -> 'Tue 01-Dec-2026', the W48 build); other forms as they are. The year is the first one from
    2026 on in which that date is that week day ('02-Jan Sat' -> 2027): the next such year is five or more later."""
    p = str(d).split()
    if len(p) == 2 and re.fullmatch(r'\d\d-[A-Z][a-z]{2}', p[0]): p = p[::-1]
    if len(p) != 2 or not re.fullmatch(r'\d\d-[A-Z][a-z]{2}', p[1]): return str(d)
    for y in range(2026, 2054):                     # every date falls on every week day within 28 years
        try:
            if datetime.datetime.strptime(f'{p[1]}-{y}', '%d-%b-%Y').strftime('%a') == p[0]: return f'{p[0]} {p[1]}-{y}'
        except ValueError: pass                     # 29-Feb of a common year
    return f'{p[0]} {p[1]}-2026'


def geo_confidence(path):
    """{(model, geom_id): confidence, geom_id: confidence} of the drawing geometry index (nesting.Library: D196 Medium = no sure drawing).
    Parts of one model can share a drawing and not be equally sure: the least sure one counts, for a nesting that does not say it itself."""
    out = {}
    if not os.path.exists(path): return out
    with open(path, encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            g, c = r.get('geom_id') or '', str(r.get('geometry_confidence') or '').split(' ')[0]
            if g and c:
                for k in ((r.get('model_id') or '', g), g): out[k] = c if out.get(k, 'High') == 'High' else out[k]
    return out


PLACED_COLS = ('block', 'layout', 'repeat', 'plan_row', 'model_id', 'assy', 'part', 'L_mm', 'W_mm', 'x_mm', 'y_mm', 'w_mm', 'h_mm')


def _hairline():
    import nest_patterns
    return nest_patterns.HAIRLINE_MM


def from_outputs(out_dir, conf):
    """the blocks of a finished nesting (out_dir = the build's PLAN_OUT), in the shape write_all takes. conf = geo_confidence(), for a
    nesting made before its pieces said it themselves (geo_conf)."""
    import pandas as pd
    import nest_engine as ne
    NB = pd.read_csv(os.path.join(out_dir, 'nest_blocks.csv'), dtype=str, keep_default_na=False)
    PL = pd.read_csv(os.path.join(out_dir, 'nest_placements.csv'), dtype=str, keep_default_na=False)
    for c in ('geom_wkt', 'outline_key'):
        if c not in PL.columns: PL[c] = ''          # a rectangle nest / a nesting older than the drawing outlines
    miss = [c for c in PLACED_COLS if c not in PL.columns] + [c for c in ('day', 'block', 'machine', 'material', 'thk_mm', 'sheet') if c not in NB.columns]
    if miss: raise ValueError(f'this nesting is too old for a DXF (its files have no {", ".join(miss)}): generate the nesting again')
    by = dict(tuple(PL.groupby('block', sort=False)))
    out = []
    for b in NB.itertuples():
        P = by.get(b.block)
        if P is None or not len(P): continue
        m = re.search(r' N(\d+) ', b.block)
        W, H = (int(v) for v in b.sheet.split('x'))
        rows, lay = {}, {}
        for p in P.itertuples():
            no = int(p.plan_row)
            if no not in rows:
                ok = p.outline_key or None
                own = getattr(p, 'geo_conf', None)          # the part's own, as the build had it
                gc = (own or None) if own is not None else conf.get((p.model_id, ok[4:]), conf.get(ok[4:])) if ok and ok.startswith('geo:') else None
                rows[no] = dict(no=no, model=p.model_id, assy=p.assy, part=p.part, outline=ok, L=float(p.L_mm), W=float(p.W_mm), geo_conf=gc)
            sheet = lay.setdefault(int(p.layout), (ne.Bin(W, H), int(p.repeat)))[0]
            if getattr(p, 'operator_program', ''): sheet.hairline = _hairline()
            pc = ne.Placed(no, float(p.x_mm), float(p.y_mm), float(p.w_mm), float(p.h_mm), False)
            if p.geom_wkt: pc.geom = shapely.from_wkt(p.geom_wkt)
            if p.geom_wkt and getattr(p, 'circles', ''): pc.circles = pc.geom, [tuple(map(float, c.split())) for c in p.circles.split(';')]
            sheet.placed.append(pc)
        out.append(dict(day=b.day, machine=b.machine, mat=b.material, thk=float(b.thk_mm), size=b.sheet, W=W, H=H,
                        i=int(m.group(1)) if m else len(out) + 1, tab=b.block, rows=pd.DataFrame(list(rows.values())),
                        lay=[lay[k] for k in sorted(lay)],
                        low_use=[int(k) for k in str(getattr(b, 'remnant_layouts', '') or '').split(';') if k]))   # #432, as the build
    return out


def write_error(out_dir, text):
    """a failed export: no program of the last build stays linked, ERROR.txt says why (the app shows it as a warning)."""
    clear(out_dir)
    with open(os.path.join(out_dir, 'ERROR.txt'), 'w', encoding='utf-8') as fh: fh.write(text + '\n')


def failed(e):
    return f'DXF export failed: {type(e).__name__}: {e}'


def write_from_outputs(out_dir, O, geo_index):
    """nest_dxf/ of a finished nesting from its files (from_outputs) -> index rows. A failure leaves ERROR.txt, as the build."""
    dd = os.path.join(out_dir, 'nest_dxf')
    try:
        bl = from_outputs(out_dir, geo_confidence(geo_index))
        if not bl: raise ValueError('the nesting files hold no placed piece')
        return write_all(bl, dd, O, {b['day']: day_label(b['day']) for b in bl})
    except Exception as e:
        write_error(dd, failed(e))
        raise


if __name__ == '__main__':          # python nest_dxf.py <PLAN_OUT of a nested build>   (the app's "Make DXF files", #376)
    import sys, traceback
    import nesting, parts_source
    try:
        rs = write_from_outputs(os.path.abspath(sys.argv[1]), nesting.outlines(), parts_source.file('geometry/' + GEO_INDEX))
    except Exception as e:
        traceback.print_exc()
        sys.exit(failed(e))
    print(f'{len(rs)} DXF files, {sum(int(r["check_pieces"]) for r in rs)} pieces without a sure drawing')
