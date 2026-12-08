# Adapter: Sparrow true-shape nesting -> the bins nesting.py already uses (nest_engine.Bin), so _finish / pull-ahead /
# placements / draw keep working. Drop next to nesting.py + nest_engine.py + nest_sparrow.py (99_Scripts/tx).
# - Each Sparrow piece is registered in a nest_engine.Bin by its bounding box (free space for the D036 pull-ahead stays
#   CONSERVATIVE: a pulled piece never touches a placed shape) and keeps its true placed polygon in p.geom for the drawing.
# - Deterministic (D035): fixed seed + evaluation budget + 1 worker; result cached by a content hash (same block -> same
#   file -> same placements, and the nest_pre.py loop does not pay the solve twice).
import clroot as _CLR  # D059 portable paths
import os, json, hashlib, pickle
import shapely
from shapely.geometry import Polygon, box
from shapely import affinity
import nest_engine as ne
import nest_sparrow as NS

CACHE = os.environ.get('NEST_CACHE', _CLR.BUILD + '/plan/nest_cache')


class SBin(ne.Bin):
    """nest_engine.Bin whose placed pieces carry their true shape (p.geom, sheet frame) -> used() = true area."""
    def used(self):
        return sum((p.geom.area if getattr(p, 'geom', None) is not None else p.w * p.h) for p in self.placed)


def _part(o, L, W, key):
    """Library outline o (or None) scaled to the plan size L x W when the plan has it (same rule as nesting._xf)."""
    if o and len(o.get('outer', [])) > 2:
        pt = NS.make_part(key, o['outer'], o.get('holes', []))
        bw, bh = pt.poly.bounds[2], pt.poly.bounds[3]
        a, b = (max(L, W), min(L, W)); ra, rb = (max(bw, bh), min(bw, bh))
        if abs(a - ra) > 0.05 or abs(b - rb) > 0.05:    # D073: always nested at the plan size (was: only beyond the 2 % tolerance)
            sx, sy = (L / bw, W / bh) if (bw >= bh) == (L >= W) else (W / bw, L / bh)
            if not (0.85 <= sx <= 1.15 and 0.85 <= sy <= 1.15):   # outline is another shape (key collision): rectangle
                return NS.make_part(key, None, (), (float(L), float(W)))
            pt.poly = affinity.scale(pt.poly, sx, sy, origin=(0, 0))
            pt.holes = [affinity.scale(h, sx, sy, origin=(0, 0)) for h in pt.holes]
        return pt
    return NS.make_part(key, None, (), (float(L), float(W)))


def _shape_sig(pt):
    """the whole part shape for the cache key: every outer point and every hole (audit 03-12: two parts with the same
    outline, one with a hole, shared a cached layout; the outline was also cut at 200 points)."""
    r = lambda cs: [(round(x, 3), round(y, 3)) for x, y in cs]
    holes = [r(h.exterior.coords if hasattr(h, 'exterior') else h) for h in (pt.holes or [])]
    raw = json.dumps([r(pt.poly.exterior.coords), [r(i.coords) for i in pt.poly.interiors], sorted(holes)])
    return hashlib.sha256(raw.encode()).hexdigest()


def _key(R, SW, SH, outlines, cfg, engine_ver=None):
    types, qty = {}, {}
    for x in R.itertuples():
        k = str(int(x.rid)); o = outlines.get(x.outline) if isinstance(x.outline, str) else None
        types[k] = _part(o, x.L, x.W, k); qty[k] = qty.get(k, 0) + int(x.qty)
    sig = json.dumps([sorted((k, v, _shape_sig(types[k])) for k, v in qty.items()),
                      SW, SH, cfg.__dict__, engine_ver or getattr(NS.spyrrow, '__version__', '?')], default=str)
    return types, qty, os.path.join(CACHE, hashlib.sha256(sig.encode()).hexdigest()[:24] + '.pkl')


def _hyb_ver():
    """Hybrid cache-key engine tag: Nestbolt version + pipeline revision (nest_hybrid.VERSION, D068)."""
    import nest_hybrid as HY
    return f'hybrid {nestbolt_version()} {HY.VERSION}'


def cache_path(R, SW, SH, outlines, cfg, engine_ver=None):
    """the cache file nest_rows reads / writes for these rows (it exists = the nest is solved)."""
    if getattr(cfg, 'engine', '') == 'hybrid': engine_ver = engine_ver or _hyb_ver()
    return _key(R, SW, SH, outlines, cfg, engine_ver)[2]


_NBVER = {}


def nestbolt_version():
    """'nestbolt x.y.z' of the pinned binary (tools/nestbolt, NESTBOLT env) - part of the hybrid cache key (D060)."""
    if 'v' not in _NBVER:
        import subprocess, nest_hybrid as HY
        try: _NBVER['v'] = subprocess.run([HY.EXE, '--version'], capture_output=True, text=True, timeout=60).stdout.strip() or '?'
        except Exception: _NBVER['v'] = '?'
    return _NBVER['v']


def _hybrid_solve(qty, types, SW, SH, cfg):
    """D060 hybrid nesting (nest_hybrid.hybrid, Nestbolt --repeatable, fixed seed) -> expanded rows [[(rid, polygon)]] in the
    long-side-x frame (like Sparrow). Composite hosts 'rid##PIPn' -> rid; their hole parts are separate pieces. Any geometry
    problem raises, so nesting.py draws that block with rectangles and says so in Review."""
    import copy, tempfile, shutil, nest_hybrid as HY
    c = copy.copy(cfg); c.work = tempfile.mkdtemp(prefix='hyb_')
    try:
        res = HY.hybrid(qty, types, SH, SW, c, log=lambda s: None)
    finally:
        shutil.rmtree(c.work, ignore_errors=True)
    if res['bad']: raise RuntimeError(f"hybrid geometry check: {res['bad'][0]}")
    return [[(k.split('##')[0], g) for k, g in s] for s in res['sheets']]


def nest_rows(R, SW, SH, outlines, cfg=None, engine_ver=None):
    """R = block rows (nesting._row dicts as DataFrame: rid, L, W, qty, outline, filler). SW x SH as in nesting.py
    (SW = short side = sheet x, SH = long side = sheet y). Returns [SBin] in nesting.py's frame.
    cfg.engine == 'hybrid' (D060): the hybrid pipeline instead of Sparrow; cache key = rows + sheet + cfg (gap, edge, seed,
    seconds, S1 settings) + 'hybrid ' + Nestbolt version."""
    cfg = cfg or NS.Cfg(gap=ne.GAP, edge=ne.MARGIN)
    hyb = getattr(cfg, 'engine', '') == 'hybrid'
    types, qty, path = _key(R, SW, SH, outlines, cfg, engine_ver or (_hyb_ver() if hyb else None))
    if os.path.exists(path):
        sheets, T = pickle.load(open(path, 'rb'))
    else:
        if hyb: sheets, T = _hybrid_solve(qty, types, SW, SH, cfg), None
        else: sheets, T = NS.nest_block(qty, types, SH, SW, cfg)          # Sparrow frame: x along the long side
        os.makedirs(CACHE, exist_ok=True); tmp = path + f'.{os.getpid()}.tmp'
        pickle.dump((sheets, T), open(tmp, 'wb')); os.replace(tmp, path)   # atomic: parallel workers never see half a file
    bins = [to_bin([(int(k), affinity.translate(affinity.rotate(g, 90, origin=(0, 0)), SW, 0)) for k, g in row], SW, SH, cfg.edge)
            for row in (sheets if hyb else NS.expand(sheets, T))]           # long side -> sheet y (no mirror)
    # S4 again on the layout exactly as it leaves here (plan frame, true outlines incl. holes, cached or new; D068):
    # any overlap > OVERLAP_TOL, piece outside the sheet or missing piece raises -> nesting.py draws the block with
    # rectangles and flags it in Review. A layout with an overlap is never returned.
    bad = check(bins, {int(k): int(v) for k, v in qty.items()}, cfg.gap, cfg.edge)
    if bad: raise RuntimeError(f'S4 geometry check: {bad[0]}' + (f' (+{len(bad) - 1} more)' if len(bad) > 1 else ''))
    return bins


def to_bin(pieces, SW, SH, edge):
    """[(key, placed polygon in the sheet frame)] -> one SBin: each piece registered by its bounding box (+ gap) and its
    true shape in p.geom (also used for the D164 operator program sheets)."""
    b = SBin(SW, SH, m=edge)
    for k, g in pieces:
        x0, y0, x1, y1 = g.bounds
        b.put(k, x0 - b.m, y0 - b.m, (x1 - x0) + ne.GAP, (y1 - y0) + ne.GAP, False)
        b.placed[-1].geom = g
    return b


def check(bins, need, gap=None, edge=None):
    """Geometry check on true shapes (replaces ne.check for SBin blocks; rectangle pieces from a pull-ahead are boxes).
    On a sheet with .hairline > 0 (an operator program, NR40) two pieces clash only if they still do when shrunk by that
    hairline, and the edge is that much wider."""
    gap = ne.GAP if gap is None else gap
    bad, got = [], {}
    for n, b in enumerate(bins, 1):
        e = (getattr(b, 'm', None) if edge is None else edge)
        e = ne.MARGIN if e is None else e                     # D061: each sheet keeps the edge it was nested with (NR02 / NR23)
        t = getattr(b, 'hairline', 0) or 0                       # NR40 hairline: an operator program sheet (nest_patterns.cover)
        inner = box(e - 0.05 - t, e - 0.05 - t, b.W - e + 0.05 + t, b.H - e + 0.05 + t)
        G = [(p.key, getattr(p, 'geom', None) or box(p.x, p.y, p.x + p.w, p.y + p.h)) for p in b.placed]
        thin = {}                                             # piece index -> the piece shrunk by the hairline (clashing pieces only)
        def shrunk(i):
            if i not in thin: thin[i] = G[i][1].buffer(-t, join_style='mitre')
            return thin[i]
        tree = shapely.STRtree([g for _, g in G])
        for i, (k, g) in enumerate(G):
            got[k] = got.get(k, 0) + 1
            if not inner.contains(g): bad.append(f'sheet {n}: {k} outside the sheet')
            for j in tree.query(g.buffer(gap - 0.05) if gap > NS.COMMON_LINE else g):
                # gap 0 (D061): touching is fine, overlap > 0.01 mm2 is not (D068); NR40: not on the shrunk pieces either
                if j > i and NS.clash(g, G[j][1], gap) and not (t > 0 and not NS.clash(shrunk(i), shrunk(j), gap)):
                    bad.append(f'sheet {n}: {k} overlaps {G[j][0]} ({g.intersection(G[j][1]).area:.3f} mm2)')
    for k, q in need.items():
        if got.get(k, 0) != q: bad.append(f'{k}: placed {got.get(k, 0)} of {q}')
    return bad
