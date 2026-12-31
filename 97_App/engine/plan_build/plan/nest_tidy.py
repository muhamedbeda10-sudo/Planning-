# #450 (Beda 12-12, W50 8 mm review: "why is one piece dropped far away?"): the operator keeps the pieces of one part
# together on a sheet (a row or a block, touching = common line, D061). The nest (Nestbolt) and the pull-ahead put a piece
# in any free place that fits, so a part's pieces can end up split (#83 182 x 45: a pair 300 mm away from its row). Once a
# sheet is final this pass moves each split-off group of a part next to the part's main group:
#   * a piece moves only to a place touching the main group (the shape and turn of the piece it touches), inside the sheet
#     edge (Bin.m), part gap kept (nest_sparrow.clash, D068);
#   * all the pieces of the split-off group move and join the main group, or none move;
#   * a #431 pair moves as one; the pieces of an operator program (D164) and a piece in another piece's hole never move;
#   * pieces of one part are one group when their boxes touch (a row of angled pairs placed box to box);
#   * the sheet keeps its pieces and its use; its free rectangles (pull-ahead / remnants) are worked out again.
# Deterministic: the same sheet gives the same result, so repeated sheets stay one layout. Pure geometry, no I/O.
import collections, functools
import shapely
from shapely import affinity
from shapely.geometry import Polygon, box

import nest_engine as ne
import nest_sparrow as NS
import nest_ways as NW                              # the door to the lab

TOUCH_MM = 0.5          # two pieces (their boxes) this close are one group (the operator's touching pieces: 0 mm)
SLIDE_STEPS = 18        # bisection steps of the slide back toward the anchor (to touching)
SHARED_MM = 0.1         # an edge within this of a neighbour's edge is shared (nest_modes.cut_metrics, D209)


def _shape(p):
    g = getattr(p, 'geom', None)
    return g if g is not None else box(p.x, p.y, p.x + p.w, p.y + p.h)


class _Sheet:
    def __init__(self, b):
        self.gap = ne.GAP
        self.near = max(self.gap - 0.05, 0.0)               # boxes further apart than this cannot clash
        self.join = TOUCH_MM + max(self.gap, 0.0)           # a piece moved next to its group sits one part gap away
        self.shapes = [_shape(p) for p in b.placed]
        self.inside = box(b.m - 1e-6, b.m - 1e-6, b.W - b.m + 1e-6, b.H - b.m + 1e-6)

    def hull(self, u):
        """the unit's box: pieces of a part placed box to box (a row of angled pairs) are one group"""
        B = [self.shapes[i].bounds for i in u]
        return box(min(b[0] for b in B), min(b[1] for b in B), max(b[2] for b in B), max(b[3] for b in B))

    def groups(self, units):
        """units -> groups whose boxes are within `join` (lists of units, in order), biggest first, then lowest (y, x)"""
        H = [self.hull(u) for u in units]; parent = list(range(len(units)))

        def root(i):
            while parent[i] != i: parent[i] = parent[parent[i]]; i = parent[i]
            return i
        for a in range(len(units)):
            for b in range(a + 1, len(units)):
                if root(a) != root(b) and H[a].distance(H[b]) < self.join: parent[root(a)] = root(b)
        out = collections.defaultdict(list)
        for i in range(len(units)): out[root(i)].append(i)
        order = sorted(out.values(), key=lambda g: (-sum(len(units[i]) for i in g), min(H[i].bounds[1::-1] for i in g)))
        return [[units[i] for i in g] for g in order]

    def free(self, gs, skip):
        """the shapes gs fit: inside the sheet edge, clear of every piece but those in `skip`"""
        d = self.near
        for g in gs:
            if not self.inside.contains(g): return False
            gx0, gy0, gx1, gy1 = g.bounds
            for j, o in enumerate(self.shapes):
                if j in skip: continue
                ox0, oy0, ox1, oy1 = o.bounds
                if ox0 >= gx1 + d or ox1 <= gx0 - d or oy0 >= gy1 + d or oy1 <= gy0 - d: continue     # boxes apart
                if NS.clash(g, o, self.gap): return False
        return True

    def spot(self, u, anchors, same):
        """best place for unit u (a piece, or a #431 pair) touching one of `anchors` (units of the same part, kind and shape
        state): (shapes, anchor) or None. A place = the anchor's shapes moved one box over (x or y, either way), then slid
        back toward the anchor until they touch."""
        best = None; skip = set(u)
        for a in anchors:
            ga = [self.shapes[i] for i in a]; x0, y0, x1, y1 = self.hull(a).bounds
            mv = lambda f, dx, dy: [affinity.translate(g, dx * f, dy * f) for g in ga]
            w, h = x1 - x0 + self.gap, y1 - y0 + self.gap
            for dx, dy in ((w, 0.0), (-w, 0.0), (0.0, h), (0.0, -h)):
                if not self.free(mv(1.0, dx, dy), skip): continue
                lo, hi = 0.0, 1.0                                    # hi = a free fraction of the move, lo = not free (on the anchor)
                for _ in range(SLIDE_STEPS):
                    mid = (lo + hi) / 2
                    if self.free(mv(mid, dx, dy), skip): hi = mid
                    else: lo = mid
                gs = mv(hi, dx, dy); gb = box(*shapely.union_all(gs).bounds)
                touch = sum(1 for v in same if v != u and gb.distance(self.hull(v)) < self.join)
                sc = (-touch, round(gb.bounds[1], 3), round(gb.bounds[0], 3))
                if best is None or sc < best[0]: best = (sc, gs, a)
        return None if best is None else best[1:]


def _units(b, fixed, shapes):
    """the pieces of sheet b that may move, as units: a #431 pair = its two pieces (they share one tag), else one piece;
    not the first `fixed` (an operator program's own) nor a piece whose centre is in another piece's hole.
    -> {key: [unit]} (a unit = tuple of indices into b.placed)"""
    holes = [(k, Polygon(h)) for k, g in enumerate(shapes) for h in getattr(g, 'interiors', [])]
    in_hole = {i for i, g in enumerate(shapes) if any(k != i and h.contains(g.centroid) for k, h in holes)}
    seen, by = {}, collections.defaultdict(list)
    for i, p in enumerate(b.placed[fixed:], fixed):
        if i in in_hole: continue
        t = getattr(p, 'pair', None)
        if t is not None:
            if id(t) in seen: seen[id(t)].append(i); continue
            seen[id(t)] = [i]; by[p.key].append(seen[id(t)])
        else:
            by[p.key].append([i])
    return {k: [tuple(u) for u in us] for k, us in by.items()}


def _kind(b, u):
    """the shape state of a unit: its piece count and which pieces carry a true shape (a piece takes its anchor's shape)"""
    return tuple(getattr(b.placed[i], 'geom', None) is not None for i in u)


def tidy(b):
    """b = one nested sheet (nest_engine.Bin / SBin). Moves split-off groups of a part next to its main group (see the
    header) -> the number of pieces moved. b is changed in place only where pieces move."""
    fixed = int(getattr(b, 'program_n', 0) or 0) if getattr(b, 'program', None) else 0
    if len(b.placed) - fixed < 2: return 0
    S = _Sheet(b)
    moved = 0
    for _, same in sorted(_units(b, fixed, S.shapes).items(), key=lambda kv: str(kv[0])):
        if len(same) < 2: continue
        tried = set()                                                  # split-off groups that could not join (all or none)
        G = S.groups(same)
        while True:
            rest = [g for g in G[1:] if tuple(g) not in tried]
            if not rest: break
            grp = rest[-1]                                             # the smallest split-off group first
            main = list(G[0])                                          # anchors: the main group only (+ what joins it)
            shapes, moves = list(S.shapes), []
            for u in sorted(grp, key=lambda u: S.hull(u).bounds[1::-1]):
                f = S.spot(u, [a for a in main if _kind(b, a) == _kind(b, u)], same)
                if f is None: break
                gs, a = f
                for i, j, g in zip(u, a, gs): S.shapes[i] = g; moves.append((i, j))
                main.append(u)
            G2 = S.groups(same) if len(moves) == sum(len(u) for u in grp) else G
            if len(G2) < len(G):                                       # all of it moved and joined: apply to the pieces
                for i, j in moves:
                    p, pa, g = b.placed[i], b.placed[j], S.shapes[i]; gx0, gy0, gx1, gy1 = g.bounds
                    if getattr(p, 'geom', None) is not None:
                        p.geom = g; p.x, p.y, p.w, p.h = gx0, gy0, gx1 - gx0, gy1 - gy0
                        if hasattr(p, 'area'): p.area = g.area
                    else:
                        p.x, p.y, p.w, p.h = gx0, gy0, pa.w, pa.h
                    p.rot = pa.rot
                moved += len(moves); G = G2
            else:
                S.shapes = shapes; tried.add(tuple(grp))
    if moved: _refree(b)
    return moved


@functools.lru_cache(maxsize=64)
def _close(shapes, W, H, edge, fixed):
    """(the moves, mm of such places left): a program cut many times is asked once"""
    S = [shapely.from_wkb(g) for g in shapes]; moves = NW.close(S, (W, H), edge, range(fixed))
    left = sum(s[0] for s in NW.strips([_moved(g, m) for g, m in zip(S, moves or [None] * len(S))]) if s[4] >= fixed or s[5] >= fixed)
    return moves, round(left, 1)


def _moved(g, m):
    if m is None: return g
    x0, y0, x1, y1 = g.bounds
    return affinity.translate(affinity.rotate(g, 180, origin=((x0 + x1) / 2, (y0 + y1) / 2)) if m[2] else g, m[0], m[1])


NARROWER = 2.0, 1.0, 0.5          # mm: the sheet edges tried after the sheet's own, down to NR23


def press(b, cut, least=None, circles=lambda p: []):
    """b = one final sheet. No two cuts a hair apart (P9 of the sheet laser's plan): the pieces of such a place are moved until they touch, or
    apart, or one is turned half round -> the number of pieces moved. The pieces of an operator program stay. cut(p) = the shape as cut.
    circles(p) = the round holes that a learned outline keeps beside its shape, (x, y, r): they go with the piece.
    least = the smallest sheet edge (NR23): a full sheet that keeps such a place with its own edge gives up what it takes of it."""
    if ne.GAP > 0: return 0
    S = [cut(p) for p in b.placed]
    fixed = range(int(getattr(b, 'program_n', 0) or 0)) if getattr(b, 'program', None) else ()
    if any(g.geom_type != 'Polygon' for g in S): return 0
    raw = tuple(shapely.to_wkb(g) for g in S); best = None
    for m in dict.fromkeys(max(e, min(b.m, least or b.m)) for e in (b.m, *(e for e in NARROWER if e < b.m and not len(fixed)))):
        moves, left = _close(raw, b.W, b.H, m, len(fixed))
        if best is None or left < best[0] - 1: best = left, moves, m
        if left == 0: break
    _, moves, b.m = best
    if not moves: return 0
    n = 0
    for p, g, m in zip(b.placed, S, moves):
        dx, dy, half = m or (0.0, 0.0, False); x0, y0, x1, y1 = g.bounds; n += m is not None
        if half or not g.equals(shapely.box(x0, y0, x1, y1)) or getattr(p, 'geom', None) is not None:      # moved by its true shape, a piece keeps it from here on: by its box it may lie in a neighbour's
            at, cx, cy = circles(p), x0 + x1, y0 + y1; p.geom = _moved(g, m)
            if at: p.circles = p.geom, [((cx - x if half else x) + dx, (cy - y if half else y) + dy, r) for x, y, r in at]
        p.x += dx; p.y += dy
    _refree(b)
    return n


def _refree(b):
    """the free rectangles of b again from its pieces' boxes, registered as the nest does (box + one part gap)"""
    placed = b.placed
    b.free = [(0.0, 0.0, b.W - 2 * b.m + ne.GAP, b.H - 2 * b.m + ne.GAP)]; b.placed = []
    for p in placed:
        x0, y0, x1, y1 = _shape(p).bounds
        b.put(p.key, x0 - b.m, y0 - b.m, (x1 - x0) + ne.GAP, (y1 - y0) + ne.GAP, False)
    b.placed = placed


def common_line(shapes):
    """shapes = the pieces of one sheet as cut -> (length in mm of the edges two pieces share, the same rule as
    nest_modes.cut_metrics' shared_mm: cut once, D061; those edges over 5 mm long [LineString], to draw)"""
    tree = shapely.STRtree(shapes); total, out = 0.0, []
    for i, g in enumerate(shapes):
        for j in tree.query(g.buffer(SHARED_MM)):
            if j > i:
                s = g.boundary.intersection(shapes[j].buffer(SHARED_MM)); total += s.length
                out += [ln for ln in getattr(s, 'geoms', [s]) if ln.geom_type == 'LineString' and ln.length > 5]
    return total, out


# #501 (Beda 12-12, W50 review: "#339 / #340 / #341 mixed long and across"): the operator lays the pieces of one rectangular
# part in rows (or columns) all turned the same way, so they touch along whole edges (common line) and leave no slivers. The
# nest (MaxRects / Nestbolt) turns each piece on its own to fit the space left. Once a sheet is final this pass lays its
# rectangular pieces out again, part by part, each part turned one way, around the pieces that stay (true shapes, pairs,
# operator program pieces, pieces in or around a hole); it keeps the new layout only if every piece fits (inside the edge,
# no overlap) and the common line is longer. Deterministic.
ALIGN_MIN_MM = 50.0     # keep a new layout only if the sheet's common line grows by this much
ALIGN_PASSES = 3        # passes over the parts while one of them is laid out again
RECT_FILL = 0.995        # a piece whose outline fills its box this much is a rectangle


def _is_rect(g):
    x0, y0, x1, y1 = g.bounds
    return (x1 - x0) * (y1 - y0) > 0 and Polygon(g.exterior).area >= RECT_FILL * (x1 - x0) * (y1 - y0) if g.geom_type == 'Polygon' else False


def _place(bn, w, h, axis, mine, anchor):
    """a free corner of Bin bn for a w x h box (turned, gap included): touching a box of `mine` (this part's pieces placed,
    bin frame) first, the lowest row (axis 'x') or the leftmost column (axis 'y') of those; else the corner nearest `anchor`
    (where the part was) -> (x, y) or None"""
    best = None; J = TOUCH_MM
    for fx, fy, fw, fh in bn.free:
        if w <= fw + 1e-6 and h <= fh + 1e-6:
            x1, y1 = fx + w, fy + h
            touch = any(not (fx > mx1 + J or x1 < mx0 - J or fy > my1 + J or y1 < my0 - J) for mx0, my0, mx1, my1 in mine)
            if touch: sc = (0, fy + h, fx) if axis == 'x' else (0, fx + w, fy)
            else: sc = (1, abs(fx - anchor[0]) + abs(fy - anchor[1]), 0)
            if best is None or sc < best[0]: best = (sc, fx, fy)
    return None if best is None else best[1:]


def _layout(b, keep, groups, axis):
    """lay the groups [(key, [i], long, short, anchor)] out around the shapes `keep` -> {i: (x, y, w, h)} (sheet frame, no
    gap) or None"""
    G = ne.GAP
    bn = ne.Bin(b.W, b.H, m=b.m)
    for g in keep:
        x0, y0, x1, y1 = g.bounds
        bn.put(None, max(x0 - b.m, 0.0), max(y0 - b.m, 0.0), (x1 - x0) + G, (y1 - y0) + G, False)
    bn.placed = []
    out = {}
    for _, idx, w, h, anchor in groups:
        best = None
        for tw, th in ((w, h), (h, w)) if abs(w - h) > 1e-6 else ((w, h),):
            t = ne.Bin(b.W, b.H, m=b.m); t.free = list(bn.free); spots, mine = [], []
            for i in idx:
                f = _place(t, tw + G, th + G, axis, mine, anchor)
                if f is None: break
                t.put(i, f[0], f[1], tw + G, th + G, False); spots.append((i, f[0] + b.m, f[1] + b.m, tw, th))
                mine.append((f[0], f[1], f[0] + tw + G, f[1] + th + G))
            else:
                X0, Y0 = min(s_[1] for s_ in spots), min(s_[2] for s_ in spots)
                X1, Y1 = max(s_[1] + s_[3] for s_ in spots), max(s_[2] + s_[4] for s_ in spots)
                sc = (X1 - X0) * (Y1 - Y0)                                 # the tighter block wins
                if best is None or sc < best[0]: best = (sc, t.free, spots)
        if best is None: return None
        bn.free = best[1]
        for i, x, y, w_, h_ in best[2]: out[i] = (x, y, w_, h_)
    return out


def _parts(S, idx, join):
    """how many groups the pieces idx make (boxes within `join` are one group)"""
    B = [box(*S[i].bounds) for i in idx]; parent = list(range(len(B)))

    def root(i):
        while parent[i] != i: parent[i] = parent[parent[i]]; i = parent[i]
        return i
    for a in range(len(B)):
        for c in range(a + 1, len(B)):
            if root(a) != root(c) and B[a].distance(B[c]) < join: parent[root(a)] = root(c)
    return len({root(i) for i in range(len(B))})


def _try(b, S, idx, by, measure):
    """lay the pieces of the parts in `by` (key -> [i]) out again around every other shape -> the best new shapes (by common
    line, measured on the shapes as cut: measure(shapes)) with each part turned one way, or None when they do not all fit"""
    ms = set(idx); keep = [g for i, g in enumerate(S) if i not in ms]
    wh = lambda i: (S[i].bounds[2] - S[i].bounds[0], S[i].bounds[3] - S[i].bounds[1])
    groups = [(k, sorted(v, key=lambda i: S[i].bounds[1::-1]), max(max(wh(i)) for i in v), max(min(wh(i)) for i in v),     # (long, short)
               (min(S[i].bounds[0] for i in v) - b.m, min(S[i].bounds[1] for i in v) - b.m)) for k, v in by.items()]
    best = None
    for order in (lambda g: (-g[2] * g[3] * len(g[1]), str(g[0])), lambda g: (-max(g[2], g[3]), str(g[0]))):
        for axis in ('x', 'y'):
            got = _layout(b, keep, sorted(groups, key=order), axis)
            if got is None: continue
            S2 = list(S)
            for i, (x, y, w, h) in got.items():
                g = S[i]; x0, y0, x1, y1 = g.bounds
                if ((x1 - x0) > (y1 - y0)) != (w > h): g = affinity.rotate(g, 90, origin='centroid')     # turned to the slot
                gx0, gy0 = g.bounds[:2]; S2[i] = affinity.translate(g, x - gx0, y - gy0)
            cl = common_line(measure(S2))[0]
            if best is None or cl > best[0]: best = (cl, S2)
    return best


def align(b, cut=None):
    """b = one nested sheet. Lays the pieces of each rectangular part turned both ways out again in rows of one turn (with
    the rectangular parts that touch it), see the header above -> the number of pieces moved (0 = the sheet is as it was).
    cut(p) = the piece's shape as cut (a piece placed as a box is cut to its drawing's outline; default its box): only a
    piece cut as a rectangle moves."""
    fixed = int(getattr(b, 'program_n', 0) or 0) if getattr(b, 'program', None) else 0
    S = [_shape(p) for p in b.placed]
    wide = lambda i: (S[i].bounds[2] - S[i].bounds[0]) - (S[i].bounds[3] - S[i].bounds[1])
    mixed = lambda v: any(wide(i) > 1e-6 for i in v) and any(wide(i) < -1e-6 for i in v)          # a square is neither way

    def parts(ok):
        by_ = collections.defaultdict(list)
        for i, p in enumerate(b.placed):
            if i >= fixed and getattr(p, 'pair', None) is None and ok(i): by_[p.key].append(i)
        return by_
    if not any(mixed(v) for v in parts(lambda i: _is_rect(S[i])).values()): return 0             # nothing lies both ways
    C = S if cut is None else [cut(p) for p in b.placed]                                         # the shapes as cut
    holes = [(k, Polygon(h)) for k, g in enumerate(C) for h in getattr(g, 'interiors', [])]
    tied = {i for i, g in enumerate(S) for k, h in holes if k != i and h.contains(g.centroid)}
    tied |= {k for k, h in holes if any(i != k and h.contains(g.centroid) for i, g in enumerate(S))}
    by = parts(lambda i: i not in tied and _is_rect(C[i]))
    if not any(mixed(v) for v in by.values()): return 0
    mov = sorted(i for v in by.values() for i in v); ms = set(mov)
    measure = lambda S_: [S_[i] if i in ms else C[i] for i in range(len(S_))]                    # rectangles as placed, the rest as cut
    S0 = list(S); cl = common_line(measure(S))[0]; inside = box(b.m - 1e-6, b.m - 1e-6, b.W - b.m + 1e-6, b.H - b.m + 1e-6)
    join = TOUCH_MM + max(ne.GAP, 0.0)
    pieces = lambda S_, keys: sum(_parts(S_, by[k2], join) for k2 in keys)              # groups of these parts' pieces
    for _ in range(ALIGN_PASSES):
        done = False
        for k in sorted((k for k, v in by.items() if mixed(v)), key=lambda k: (-len(by[k]), str(k))):
            if not mixed(by[k]): continue                         # (S may have changed since: wide reads the current S)
            hull = shapely.union_all([S[i] for i in by[k]]).buffer(join)
            near = {k} | {k2 for k2, v in by.items() if k2 != k and any(hull.intersects(S[i]) for i in v)}
            for keys in ([k], sorted(near, key=str)) if len(near) > 1 else ([k],):
                sub = {k2: by[k2] for k2 in keys}; idx = [i for v in sub.values() for i in v]
                got = _try(b, S, idx, sub, measure)
                if got is None or got[0] < cl + ALIGN_MIN_MM or pieces(got[1], keys) > pieces(S, keys): continue
                S2 = got[1]; tree = shapely.STRtree(S2)
                if all(inside.contains(S2[i]) and not any(j != i and NS.clash(S2[i], S2[j], ne.GAP) for j in tree.query(S2[i].buffer(max(ne.GAP, 0.0) + 0.1)))
                       for i in idx):
                    S, cl, done = S2, got[0], True; break
        if not done: break
    n = 0
    for i in mov:
        p, g = b.placed[i], S[i]
        if g.equals_exact(S0[i], 1e-6): continue
        gx0, gy0, gx1, gy1 = g.bounds; was = (p.w >= p.h)
        if getattr(p, 'geom', None) is not None:
            p.geom = g
            if hasattr(p, 'area'): p.area = g.area
        p.x, p.y, p.w, p.h = gx0, gy0, gx1 - gx0, gy1 - gy0
        if (p.w >= p.h) != was and abs(p.w - p.h) > 1e-6: p.rot = not p.rot
        n += 1
    if n: _refree(b)
    return n
