# True-shape helpers of the nesting: part shapes (make_part), part-in-hole (part_in_hole, D058), the overlap rule (clash,
# D061 / D068). Pure functions, no file I/O, deterministic. The Sparrow solver (spyrrow) that once nested with them went with
# the other ways to nest (ADR 0073, #644); the hybrid engine (nest_hybrid.py) uses these helpers.
from dataclasses import dataclass, field
import numpy as np
import shapely
from shapely.geometry import Polygon, box
from shapely import affinity

ROTS = (0, 90, 180, 270)
# D061 common-line cut (part gap 0): pieces may touch, never overlap. Gap <= COMMON_LINE counts as touching;
# overlap allowed only up to OVERLAP_TOL mm2 (numeric noise of the polygon maths).
# D068 (02-12): OVERLAP_TOL 0.5 -> 0.01 mm2 (every check: S4, adapter, release item 11). The old 0.5 let the part-in-hole
# grid place a hole part 0.5 mm2 into its neighbour (app run pLAN1, block 06- N11 B2, #122/#126); placing now allows only
# PLACE_TOL (numeric zero), strictly below the check, so a placement the engine makes always passes the check.
COMMON_LINE = 0.05
OVERLAP_TOL = 0.01
PLACE_TOL = 1e-4


def clash(g, o, gap):
    """True if pieces g and o break the part gap: distance < gap (gap > 0), or overlap (gap 0, touching is fine)."""
    if gap > COMMON_LINE:
        return g.distance(o) < gap - 0.05
    return g.intersects(o) and g.intersection(o).area > OVERLAP_TOL


@dataclass
class Cfg:
    gap: float = 2.5            # NR01 part gap (mm)
    edge: float = 2.5           # NR02 sheet edge (mm)
    pip_step: float = 5.0       # grid step (mm) for placing small parts in holes
    pip_min_hole: float = 60.0  # holes whose inset is narrower than this (mm) are skipped


@dataclass
class PartType:
    key: str
    poly: Polygon               # outer, normalised to bbox min (0,0)
    holes: list = field(default_factory=list)   # hole polygons in the same frame
    rect: bool = False          # True = no outline in library, drawn as its bbox rectangle


@dataclass
class Placed:
    key: str
    x: float
    y: float
    rot: float                  # placed = translate(rotate(poly, rot, origin=(0,0)), x, y)
    host: int = -1              # index of the host piece on the same sheet when cut inside its hole
    hole_parts: tuple = ()      # composite host: ((key, dx, dy, rot), ...) in the host's own frame


def _norm(p):
    x0, y0, *_ = p.bounds
    return affinity.translate(p, -x0, -y0)


def around(points, tol=0.2):
    """A simpler outline that holds the whole of `points`: nothing of the part is cut off, nothing stands out by more than tol
    and the bounding box stays. A round corner outwards gets fewer, longer sides that touch it from outside; one inwards loses
    points. `simplify` cuts into the round corners, and two real drawings laid by it entered each other by up to 0.1 mm."""
    P0 = shapely.geometry.polygon.orient(Polygon(points).buffer(0) if not isinstance(points, Polygon) else points, 1.0)
    x0, y0, x1, y1 = P0.bounds; ring = P0.exterior; P = [tuple(p) for p in ring.coords[:-1]]
    def cross(a, b, c): return (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
    def without(i):
        """(area added, the points in place of point i and the next one) with the side i -> i + 1 taken out, or point i alone"""
        n = len(P); a, b, c, d = P[i - 1], P[i], P[(i + 1) % n], P[(i + 2) % n]; t = cross(a, b, c)
        if t <= 1e-12:                                     # a corner inwards (or none): the straight line past it adds, never cuts
            if shapely.Point(b).distance(shapely.LineString([a, c])) > tol: return None
            return -t / 2, None
        if n < 5 or cross(b, c, d) <= 1e-12: return None
        u, v = (b[0] - a[0], b[1] - a[1]), (d[0] - c[0], d[1] - c[1]); w = u[0] * v[1] - u[1] * v[0]
        if w <= 1e-12: return None                         # the two sides beside it do not meet on the outside
        k = ((c[0] - a[0]) * v[1] - (c[1] - a[1]) * v[0]) / w; q = (a[0] + k * u[0], a[1] + k * u[1])
        if not (x0 - 1e-9 <= q[0] <= x1 + 1e-9 and y0 - 1e-9 <= q[1] <= y1 + 1e-9) or ring.distance(shapely.Point(q)) > tol: return None
        return abs(cross(b, q, c)) / 2, q
    can = [without(i) for i in range(len(P))]
    while len(P) > 4:
        best = min(((r[0], i) for i, r in enumerate(can) if r is not None), default=None)
        if best is None: break
        i = best[1]; q = can[i][1]
        if q is None: gone = i
        else: P[i] = q; gone = (i + 1) % len(P)
        del P[gone], can[gone]
        if gone < i: i -= 1
        for k in range(i - 3, i + 3): can[k % len(P)] = without(k % len(P))     # only the corners beside it changed
    out = Polygon(P)
    return out if out.is_valid and P0.difference(out).area <= PLACE_TOL else P0


def make_part(key, outer, holes=(), bbox=None, whole=False):
    """whole: the outline given to the solver holds the whole drawing (`around`): the parts of a project's own drawing, whose
    round corners are drawn as fine arcs and whose cutting file is the drawing itself"""
    if outer and len(outer) >= 3:
        p = Polygon(outer).buffer(0)
        if p.geom_type != 'Polygon':
            p = max(p.geoms, key=lambda g: g.area)
        p = shapely.geometry.polygon.orient(around(p) if whole else p.simplify(0.2), 1.0)
        x0, y0, *_ = p.bounds
        hs = []
        for h in holes or ():
            if len(h) >= 3:
                hp = Polygon(h).buffer(0)
                if hp.geom_type == 'Polygon' and hp.area > 0:
                    hs.append(affinity.translate(hp, -x0, -y0))
        return PartType(key, _norm(p), hs, False)
    w, h = bbox
    return PartType(key, box(0, 0, w, h), [], True)


def placed_poly(pt, rot, x, y):
    return affinity.translate(affinity.rotate(pt.poly, rot, origin=(0, 0)), x, y)


# ------------------------------------------------------------------ part in hole
def _first_free(cand, idx, start, placed, gap):
    """Position in idx (>= start) of the first candidate, in grid order, that does not clash with the pieces already placed
    in the hole, or None. Same test per candidate as before (D061 / D068); tested in growing chunks until one passes."""
    n = 4
    while start < len(idx):
        c = cand[idx[start:start + n]]
        if gap > COMMON_LINE: ok = shapely.distance(c, placed) >= gap - 1e-6
        else: ok = shapely.area(shapely.intersection(c, placed)) <= PLACE_TOL     # D061/D068: touch, no overlap
        j = np.flatnonzero(ok)
        if len(j): return start + int(j[0])
        start += n; n = min(n * 2, 256)
    return None


def _hole_grid(region, poly, rot, step):
    """One part type at one rotation in one hole region: (grid offsets, candidate polygons, indices of the candidates inside
    the region in bottom-left order, bounds of the rotated part), or None when no position of the part lies in the region."""
    rx0, ry0, rx1, ry1 = region.bounds
    r = affinity.rotate(poly, rot, origin=(0, 0)); g = _norm(r)
    w, h = g.bounds[2], g.bounds[3]                # g.bounds = (0, 0, w, h)
    if w > rx1 - rx0 + 1e-6 or h > ry1 - ry0 + 1e-6: return None
    xs = np.arange(rx0, rx1 - w + 1e-6, step); ys = np.arange(ry0, ry1 - h + 1e-6, step)
    if not len(xs) or not len(ys): return None
    X, Y = np.meshgrid(xs, ys)                    # row-major: y first -> bottom-left order
    off = np.stack([X.ravel(), Y.ravel()], 1)
    cand = shapely.polygons(np.asarray(g.exterior.coords)[None, :, :] + off[:, None, :])
    idx = np.flatnonzero(shapely.contains(region, cand))
    return (off, cand, idx, r.bounds) if len(idx) else None


def _fill_hole(region, cands, avail, types, gap, step):
    """Bottom-left grid fill of one hole region. cands = keys, biggest first. Returns [(key, x, y, rot)].
    D182 (same fill, less work): the grid of a part type at a rotation is built once (the hole does not change); a
    candidate is tested against the placed pieces only if it lies inside the hole, in grid order until one is free; and a
    candidate that clashed is not tested again, because the placed pieces only grow."""
    out, placed = [], None
    for k in cands:
        if avail.get(k, 0) <= 0: continue
        pt = types[k]; grids = {rot: _hole_grid(region, pt.poly, rot, step) for rot in ROTS}
        first = {rot: 0 for rot, G in grids.items() if G}      # rotation -> its first candidate that may still be free
        while avail.get(k, 0) > 0:
            best = None
            for rot in list(first):
                off, cand, idx, r0 = grids[rot]
                if placed is not None: first[rot] = _first_free(cand, idx, first[rot], placed, gap)
                if first[rot] is None: del first[rot]; continue            # no room left for this rotation
                i = idx[first[rot]]; sc = (off[i, 1], off[i, 0], rot)
                if best is None or sc < best[0]:
                    # rotated poly origin shift: placed = rotate(poly) translated so bbox min -> off
                    best = (sc, off[i, 0] - r0[0], off[i, 1] - r0[1], rot, cand[i])
            if best is None:
                break
            _, x, y, rot, geom = best
            out.append((k, float(x), float(y), float(rot)))
            placed = geom if placed is None else shapely.union(placed, geom)
            avail[k] -= 1
    return out


def part_in_hole(qty, types, cfg):
    """Fill the holes of host pieces with small pieces of the same order (biggest first), host type by host type
    (biggest hole first). Each host instance gets the same pattern while stock lasts, then the pattern is rebuilt.
    Returns (qty after, composite types added, list of composites)."""
    qty = dict(qty)
    hosts = []
    for k in sorted(types):
        pt = types[k]
        regs = [h.buffer(-cfg.gap) for h in pt.holes]
        regs = [r for r in regs if r.geom_type == 'Polygon' and not r.is_empty and
                min(r.bounds[2] - r.bounds[0], r.bounds[3] - r.bounds[1]) >= cfg.pip_min_hole]
        if regs and qty.get(k, 0) > 0:
            hosts.append((-sum(r.area for r in regs), k, regs))
    hosts.sort()
    new_types, n = {}, 0
    for _, hk, regs in hosts:
        while qty.get(hk, 0) > 0:
            hole_area = sum(r.area for r in regs)
            cands = sorted([k for k in qty if qty[k] > 0 and k != hk and '##' not in k and types[k].poly.area < hole_area],
                           key=lambda k: (-types[k].poly.area, k))
            if not cands:
                break
            avail = {k: qty[k] for k in cands}
            pat = []
            for r in regs:
                pat += _fill_hole(r, cands, avail, types, cfg.gap, cfg.pip_step)
            if not pat:
                break
            use = {}
            for k, *_ in pat:
                use[k] = use.get(k, 0) + 1
            reps = min([qty[hk]] + [qty[k] // c for k, c in use.items()])
            if reps <= 0:
                break
            n += 1
            ck = f'{hk}##PIP{n}'
            new_types[ck] = PartType(ck, types[hk].poly, types[hk].holes, types[hk].rect)
            new_types[ck].hole_parts = tuple(pat)
            qty[ck] = reps
            qty[hk] -= reps
            for k, c in use.items():
                qty[k] -= c * reps
    return {k: v for k, v in qty.items() if v > 0}, new_types


def check(sheets_flat, W, H, need, cfg=Cfg()):
    """Geometry check (release item 11 style): inside the sheet minus edge, gaps >= gap - 0.05 between pieces that
    are not host/hole pairs, every piece placed exactly its quantity. Returns list of problems."""
    W, H = max(W, H), min(W, H)
    inner = box(cfg.edge - 0.05, cfg.edge - 0.05, W - cfg.edge + 0.05, H - cfg.edge + 0.05)
    bad, got = [], {}
    for n, row in enumerate(sheets_flat, 1):
        geoms = [g for _, g in row]
        for k, g in row:
            got[k] = got.get(k, 0) + 1
            if not inner.contains(g):
                bad.append(f'sheet {n}: {k} outside')
        tree = shapely.STRtree(geoms)
        for i, g in enumerate(geoms):
            for j in tree.query(g.buffer(cfg.gap - 0.05) if cfg.gap > COMMON_LINE else g):
                if j <= i:
                    continue
                o = geoms[j]
                if clash(g, o, cfg.gap):
                    bad.append(f'sheet {n}: {row[i][0]} too close to {row[j][0]} ({g.distance(o):.2f} mm)')
    for k, q in need.items():
        if got.get(k, 0) != q:
            bad.append(f'{k}: placed {got.get(k, 0)} of {q}')
    return bad
