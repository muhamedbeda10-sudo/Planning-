# True-shape expected nesting on DISCRETE sheets with Sparrow (spyrrow, MIT) + own part-in-hole step.
# Pure functions, no file I/O, deterministic: fixed seed, fixed evaluation budget, one worker, every sort has a full
# tie-break. Same inputs -> same placements on the same spyrrow version (pin it in Build info).
# Research sandbox (thread "Compare ready-made nesting libraries", 2026-12-01). Not in the library yet.
from dataclasses import dataclass, field
import math
import numpy as np
import shapely
from shapely.geometry import Polygon, box
from shapely import affinity
import spyrrow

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
    seed: int = 1
    evals: int = 3_000_000      # Sparrow evaluation budget for a sheet solve (machine independent)
    evals_try: int = 600_000    # budget for "does one more piece fit" solves
    tries: int = 4              # max extra pieces tried per sheet after the cut
    fills: tuple = (0.80, 0.55, 0.65, 0.72, 0.76, 0.84, 0.88, 0.92, 0.96, 1.00, 1.04)  # kit fractions tried (x sheet area); first = start
    boost: int = 4              # x evaluations for a near miss (<= 8% too long) on a layout that repeats
    boost_reps: int = 3         # ... that would repeat at least this many sheets
    time_cap: int = 900         # safety cap (s); never reached in normal runs, logged if it is
    pip: bool = True            # part-in-hole step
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


def make_part(key, outer, holes=(), bbox=None):
    if outer and len(outer) >= 3:
        p = Polygon(outer).buffer(0)
        if p.geom_type != 'Polygon':
            p = max(p.geoms, key=lambda g: g.area)
        p = shapely.geometry.polygon.orient(p.simplify(0.2), 1.0)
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
    D116 (same fill, less work): the grid of a part type at a rotation is built once (the hole does not change); a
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


# ------------------------------------------------------------------ sheets
def _strip(items, types, height, cfg, evals):
    """items = {key: count}. Sparrow strip packing (fixed height, minimise length). Returns (length, [Placed])."""
    its = [spyrrow.Item(k, list(types[k].poly.exterior.coords)[:-1], demand=int(c), allowed_orientations=list(ROTS))
           for k, c in sorted(items.items()) if c > 0]
    inst = spyrrow.StripPackingInstance('s', float(height), its)
    conf = spyrrow.StripPackingConfig(total_computation_time=cfg.time_cap, max_evaluations=int(evals),
                                      min_items_separation=cfg.gap, seed=cfg.seed, num_workers=1)
    sol = inst.solve(conf)
    pl = [Placed(p.id, float(p.translation[0]), float(p.translation[1]), float(p.rotation)) for p in sol.placed_items]
    pl.sort(key=lambda p: (round(p.x, 3), round(p.y, 3), p.key))
    return float(sol.width), pl


def _xmax(types, p):
    return placed_poly(types[p.key], p.rot, p.x, p.y).bounds[2]


def nest_block(qty, types, W, H, cfg=Cfg(), log=None):
    """qty = {key: pieces}; W x H sheet (any order). Returns list of sheets, each a list of Placed (sheet frame,
    edge already added). Composite part-in-hole hosts carry hole_parts."""
    W, H = max(W, H), min(W, H)
    L, Hs = W - 2 * cfg.edge, H - 2 * cfg.edge
    types = dict(types)
    for k in qty:
        b = types[k].poly.bounds
        if min(b[2], b[3]) > Hs + 1e-6 or max(b[2], b[3]) > L + 1e-6:
            raise ValueError(f'{k} does not fit the sheet {W}x{H}')
    rem = {k: int(v) for k, v in qty.items() if v > 0}
    if cfg.pip:
        rem, extra = part_in_hole(rem, types, cfg)
        types.update(extra)
    sheets = []
    SA = L * Hs
    while rem:
        area = {k: types[k].poly.area for k in rem}
        tot = sum(area[k] * c for k, c in rem.items())

        def cand_for(target):
            """Proportional kit fraction of what is left, about `target` mm2 (keeps model kits together)."""
            if target >= tot:
                return dict(rem)
            f = target / tot
            c = {k: min(v, int(v * f + 0.5)) for k, v in rem.items()}
            c = {k: v for k, v in c.items() if v > 0}
            return c or {max(rem, key=lambda k: (area[k], k)): 1}

        seen, best = {}, None          # best = (area, comp, placements)

        def probe(c, ev):
            key = tuple(sorted(c.items()))
            if key not in seen:
                try:
                    w, pl = _strip(c, types, Hs, cfg, ev)
                except RuntimeError:          # Sparrow found no start for a tight piece: treat as "does not close"
                    seen[key] = (False, []); return seen[key]
                # a layout that will repeat (>= cfg.boost_reps sheets) deserves more effort before giving up
                reps_est = min(rem[k] // v for k, v in c.items())
                if w > L + 1e-6 and reps_est >= cfg.boost_reps and w <= L * 1.08:
                    w, pl = _strip(c, types, Hs, cfg, ev * cfg.boost)
                seen[key] = (w <= L + 1e-6, pl)
            return seen[key]

        # 1) search the biggest kit fraction that closes within one sheet length
        ok_steps = [s_ for s_ in cfg.fills if s_ * SA < tot * 1.0001] + [tot / SA]
        ok_steps = sorted(set(round(x, 4) for x in ok_steps))
        start = min(range(len(ok_steps)), key=lambda j: abs(ok_steps[j] - cfg.fills[0]))
        j = start
        ok, pl = probe(cand_for(ok_steps[j] * SA), cfg.evals)
        if ok:
            best = (ok_steps[j], cand_for(ok_steps[j] * SA), pl)
            for j2 in range(j + 1, len(ok_steps)):
                ok, pl = probe(cand_for(ok_steps[j2] * SA), cfg.evals)
                if not ok:
                    break
                best = (ok_steps[j2], cand_for(ok_steps[j2] * SA), pl)
        else:
            for j2 in range(j - 1, -1, -1):
                ok, pl = probe(cand_for(ok_steps[j2] * SA), cfg.evals)
                if ok:
                    best = (ok_steps[j2], cand_for(ok_steps[j2] * SA), pl); break
        # 1b) big-first candidate (what CypNest does on repeat sheets: densest pack of the big parts, small parts in the
        #     gaps, the rest of the small parts later). Kept only if it puts more part area on the sheet.
        def big_first(target):
            c, a_ = {}, 0.0
            for k in sorted(rem, key=lambda k: (-area[k], k)):
                n_ = min(rem[k], int(max(0.0, target - a_) // area[k]))
                if n_ > 0:
                    c[k] = n_; a_ += n_ * area[k]
            return c

        def area_of(c):
            return sum(area[k] * v for k, v in c.items())

        if len(rem) > 1 and tot > SA * cfg.fills[0]:
            bb = None
            for fr in sorted(x for x in cfg.fills if x >= cfg.fills[0]):
                c = big_first(fr * SA)
                if not c:
                    break
                ok, pl = probe(c, cfg.evals)
                if not ok:
                    break
                bb = (fr, c, pl)
            if bb and (best is None or area_of(bb[1]) > area_of(best[1]) + 1e-6):
                best = bb
        if best is None:               # even the smallest fraction does not close: biggest piece alone
            k = max(rem, key=lambda k: (area[k], k)); c = {k: 1}
            _, pl = probe(c, cfg.evals_try); best = (0, c, pl)
        comp, keep = dict(best[1]), best[2]
        # 2) top up with single pieces still left (biggest first) while the sheet still closes
        left = sorted({k for k in rem if rem[k] - comp.get(k, 0) > 0}, key=lambda k: (-area[k], k))
        tried = 0
        for k in left:
            if tried >= cfg.tries:
                break
            if area[k] > SA - sum(area[x] * c for x, c in comp.items()):
                continue
            tried += 1
            t = dict(comp); t[k] = t.get(k, 0) + 1
            ok, pl = probe(t, cfg.evals_try)
            if ok:
                comp, keep = t, pl
        comp = {}
        for p in keep:
            comp[p.key] = comp.get(p.key, 0) + 1
        if not comp:                           # Sparrow cannot place even one piece (very tight fit): caller falls back
            raise ValueError('sparrow could not place ' + max(rem, key=lambda k: (area[k], k)))
        reps = min(rem[k] // c for k, c in comp.items())
        for _ in range(max(1, reps)):
            sheets.append([Placed(p.key, p.x + cfg.edge, p.y + cfg.edge, p.rot, -1,
                                  getattr(types[p.key], 'hole_parts', ())) for p in keep])
        for k, c in comp.items():
            rem[k] -= c * max(1, reps)
        rem = {k: v for k, v in rem.items() if v > 0}
        if log:
            log(f'sheet {len(sheets)} x{max(1, reps)} pieces {len(keep)} left {sum(rem.values())}')
    return sheets, types


def expand(sheets, types):
    """Flatten composites: list per sheet of (key, polygon) including pieces cut inside holes."""
    out = []
    for s in sheets:
        row = []
        for p in s:
            t = types[p.key]
            solid = Polygon(t.poly.exterior.coords, [h.exterior.coords for h in t.holes]) if t.holes else t.poly
            hp = affinity.translate(affinity.rotate(solid, p.rot, origin=(0, 0)), p.x, p.y)
            row.append((p.key.split('##')[0], hp))
            for (k, dx, dy, r) in p.hole_parts:
                g = affinity.rotate(affinity.translate(affinity.rotate(types[k].poly, r, origin=(0, 0)), dx, dy),
                                    p.rot, origin=(0, 0))
                row.append((k, affinity.translate(g, p.x, p.y)))
        out.append(row)
    return out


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
