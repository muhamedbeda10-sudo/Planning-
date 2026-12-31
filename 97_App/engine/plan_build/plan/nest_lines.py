# The lines of one cutting program (Beda 30-12: the file goes to the machine as it is, not through the nesting program).
#   1. A round edge is one ARC and a round hole one CIRCLE. The library's outlines (tx_geometry.json) hold points only: an arc of
#      the drawing stands there as short chords with every corner on the arc. `contour` finds those runs and gives the arc back,
#      only where the points say so (on one circle within a few hundredths, turning one way, in even steps).
#   2. A straight edge two pieces share (gap 0, D061) is ONE line. `once` gives it to one of them; the other keeps what is left of its
#      contour as open lines, the way the operator's own CypNest programs leave the program (his 15 exported files: no line twice).
#   3. The order of the file: holes first, a piece that lies in a hole before that hole, outlines last.
# Lead-ins and the kerf stay with the machine's program, as in the operator's files.
import math
import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon

# how far a point may be from the arc it is taken for, the sure ones first: outlines of a cut block are kept to 0.01 mm, those
# of a cutting program to 0.1 mm, those of a view drawn to a scale stand on a grid of up to 0.6 mm (4 chords or more there)
ON_ARC_MM = (0.02, 0.08, 0.2)
SAG_MM = 0.25            # an arc leaves the chord that stands for it by no more than this ...
EVEN_SAG_MM = (0.4, 1.0) # ... or by no more than this (a drawing's outline, one learned from a cutting program: sampled coarser)
EVEN = 1.25              # where its chords are at least 4, even within this ratio
EVEN_TURN = 32.0         # and turn by no more than this (deg) from one to the next
MAX_TURN = 60.0          # deg: a sharper corner is a corner
SHARED_MM = 0.101        # an edge within this of a neighbour's edge is the same cut (nest_tidy.SHARED_MM, and what the numbers are off by: a slanted edge touches at one end)
STUB_MM = 0.2            # a rest this short between two shared stretches is no cut of its own
OVERLAP_MM2 = 0.01       # two pieces share more than this = an overlap (nest_dxf.OVERLAP_MM2, D068)
SAME_MM = 1e-3           # two points this near are one


def _turn(a, b, c):
    """how much the way a -> b -> c turns at b, deg, left positive"""
    return math.degrees(math.remainder(math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0]), 2 * math.pi))


def _circle(P):
    """least squares circle through P -> (cx, cy, r, how far the worst point is off) or None"""
    A = np.asarray(P, float); m = A.mean(axis=0); q = A - m
    M = np.column_stack([2 * q, np.ones(len(q))]); s, _, rank, _ = np.linalg.lstsq(M, (q ** 2).sum(axis=1), rcond=None)
    if rank < 3: return None
    rr = s[2] + s[0] ** 2 + s[1] ** 2
    if rr <= 0: return None
    r = math.sqrt(rr)
    return s[0] + m[0], s[1] + m[1], r, float(np.abs(np.hypot(q[:, 0] - s[0], q[:, 1] - s[1]) - r).max())


def _is_arc(P, tol, most, before=None, after=None):
    """the circle the points P (3 or more, in order) are sampled from, or None. most = how far the arc may leave even chords
    (EVEN_SAG_MM): a big polygon of even sides is a polygon. before / after: the corners next to the points"""
    n = len(P) - 1
    T = [_turn(P[k - 1], P[k], P[k + 1]) for k in range(1, n)]
    if min(T) < 0 < max(T) or min(map(abs, T)) < 0.2 or max(map(abs, T)) > MAX_TURN: return None
    c = _circle(P)
    if c is None or c[3] > tol: return None
    L = [math.dist(p, q) for p, q in zip(P, P[1:])]; r = c[2]
    if max(L) >= 2 * r: return None
    sag = r - math.sqrt(r * r - max(L) ** 2 / 4); small = sag <= SAG_MM
    if n >= 4: ok = small or (sag <= most and max(L) <= EVEN * min(L) and max(map(abs, T)) <= EVEN_TURN)
    elif n == 3: ok = small and max(L) <= 2 * min(L)
    else:                                              # 3 points lie on a circle always: only a rounded corner, smooth at both ends
        ok = small and max(L) <= EVEN * min(L) and before is not None and after is not None and \
             all(0.25 <= e / T[0] <= 0.75 for e in (_turn(before, P[0], P[1]), _turn(P[1], P[2], after)))
    return c if ok else None


def contour(points, arcs=True, rough=False):
    """a closed ring of points -> ('circle', cx, cy, r), or its edges [(start, end, bulge)] with bulge = tan(sweep / 4), 0 =
    straight, left turn positive (a DXF polyline's). The ends of every edge are points of the ring. arcs=False: every edge
    straight, as the points stand. rough: an outline that is not sure (CHECK), its arcs sampled coarser."""
    most = EVEN_SAG_MM[bool(rough)]
    P = [(float(x), float(y)) for x, y in points]
    P = [p for k, p in enumerate(P) if math.dist(p, P[k - 1]) > SAME_MM]
    n = len(P)
    if n < 3: return []
    if not arcs: return [(p, q, 0.0) for p, q in zip(P, P[1:] + P[:1])]
    if n >= 6 and abs(abs(sum(_turn(P[k - 1], P[k], P[(k + 1) % n]) for k in range(n))) - 360) < 1:
        for tol in ON_ARC_MM[:2]:
            if (c := _is_arc(P + P[:1], tol, most)) is not None: return ('circle', *c[:3])
    s = max(range(n), key=lambda k: (round(math.dist(P[k], P[(k + 1) % n]), 3), -k))       # begin on the longest edge: no arc runs over the start
    P = P[s:] + P[:s] + [P[s]]
    # a rough outline read as a sure one falls into pieces of its arcs: the reading with the fewest edges, the sure one first
    return min((_edges(P, ON_ARC_MM, most), _edges(P, ON_ARC_MM[1:], most)), key=len)


def _edges(P, tols, most):
    """the ring P (its first point again at the end) -> its edges, arcs found with each of the allowances in turn"""
    n = len(P) - 1; arcs = {}                                       # start -> end, positions in P
    for tol in tols:
        i = 0
        while i < n:
            if i in arcs: i = arcs[i]; continue
            stop = min((a for a in arcs if a > i), default=n)       # up to the next arc already found
            end = _reach(P, i, stop, tol, most)
            if end: arcs[i] = end
            i = end or i + 1
    out, i = [], 0
    while i < n:
        if i in arcs: out += _arc(P[i:arcs[i] + 1], _circle(P[i:arcs[i] + 1])[2]); i = arcs[i]
        else: out.append((P[i], P[i + 1], 0.0)); i += 1
    return out


def _reach(P, i, stop, tol, most):
    """where the arc that starts at P[i] ends (a position up to `stop`), or None"""
    end = None
    for j in range(i + (4 if tol == ON_ARC_MM[-1] else 3), stop + 1):
        if _is_arc(P[i:j + 1], tol, most) is not None: end = j
        elif j > i + 3: break
    if end is None and tol != ON_ARC_MM[-1] and i + 2 <= stop:
        n = len(P) - 1
        if _is_arc(P[i:i + 3], tol, most, P[i - 1] if i else P[n - 1], P[i + 3] if i + 3 <= n else P[1]) is not None: end = i + 2
    return end


def _arc(P, r):
    """the points of one arc of radius r -> its edges; over half a turn in two, so that every reader of DXF agrees on it"""
    side = 1.0 if _turn(P[0], P[1], P[2]) > 0 else -1.0
    step = [2 * math.asin(min(1.0, math.dist(p, q) / (2 * r))) for p, q in zip(P, P[1:])]
    if sum(step) > math.pi + 0.02 and len(step) > 1:
        half = min(range(1, len(step)), key=lambda k: abs(sum(step[:k]) - sum(step[k:])))
        return [(P[0], P[half], side * math.tan(sum(step[:half]) / 4)), (P[half], P[-1], side * math.tan(sum(step[half:]) / 4))]
    return [(P[0], P[-1], side * math.tan(sum(step) / 4))]


def along(edge, chord=0.005):
    """points of an edge from its start to its end, both there; an arc within `chord` mm"""
    p, q, b = edge
    if not b: return [p, q]
    c = math.dist(p, q); th = 4 * math.atan(b); r = c / (2 * math.sin(abs(th) / 2))
    n = max(2, math.ceil(abs(th) / (2 * math.acos(max(0.0, 1 - chord / r)))))
    h = (1 - b * b) / (4 * b)                                     # the centre: left of the chord for a left turn under half a turn
    cx, cy = (p[0] + q[0]) / 2 - h * (q[1] - p[1]), (p[1] + q[1]) / 2 + h * (q[0] - p[0])
    a = math.atan2(p[1] - cy, p[0] - cx)
    return [p] + [(cx + r * math.cos(a + th * k / n), cy + r * math.sin(a + th * k / n)) for k in range(1, n)] + [q]


def ring(edges):
    """closed edges -> their points"""
    return [x for e in edges for x in along(e)[:-1]]


def _shared(e, others):
    """the stretches (from, to in mm along e) of straight edge e that lie on one of the straight edges `others`"""
    (x0, y0), (x1, y1), _ = e; size = math.dist(e[0], e[1]); ux, uy = (x1 - x0) / size, (y1 - y0) / size
    out = []
    for p, q, _ in others:
        (t0, d0), (t1, d1) = sorted((ux * (x - x0) + uy * (y - y0), uy * (x - x0) - ux * (y - y0)) for x, y in (p, q))
        if t1 - t0 < SAME_MM: continue
        a, b = max(t0, 0.0), min(t1, size)
        if b - a <= SHARED_MM: continue                                       # they meet in a corner
        off = [d0 + (d1 - d0) * (t - t0) / (t1 - t0) for t in (a, b)]
        if max(map(abs, off)) <= SHARED_MM: out.append((a, b))
    return out


def _rest(e, gone):
    """what is left of straight edge e without the stretches `gone` -> edges in its direction"""
    size = math.dist(e[0], e[1]); at = lambda t: e[0] if t <= 0 else e[1] if t >= size else tuple(a + (b - a) * t / size for a, b in zip(e[0], e[1]))
    out, here = [], 0.0
    for a, b in sorted(gone) + [(size, size)]:
        # a rest at the end of the edge goes on into the next edge: kept however short, but for a rounding
        if a - here > (STUB_MM if here > 0 and a < size else SAME_MM * 10): out.append((at(here), at(a), 0.0))
        here = max(here, b)
    return out


def _runs(kept):
    """[the edges left of each edge of a closed contour] -> (edges, closed) of each line without a break"""
    runs = [[]]; touch = lambda a, b: math.dist(a, b) <= SAME_MM * 20
    for es in kept:
        if not es: runs.append([])
        for e in es:
            if runs[-1] and not touch(runs[-1][-1][1], e[0]): runs.append([])
            runs[-1].append(e)
    runs = [r for r in runs if r]
    if len(runs) > 1 and touch(runs[-1][-1][1], runs[0][0][0]): runs[0] = runs.pop() + runs[0]
    return [(r, touch(r[-1][1], r[0][0]) and len(r) > 1) for r in runs]


def _clear(points, others, rough):
    """`contour` of an outline or a hole, but as its points stand where a true arc, a little off its chords, would cut into one of
    the pieces `others` beside it or in the hole: no file holds an overlap (D068)"""
    es = contour(points, rough=rough)
    if not es: return es
    true = Point(es[1:3]).buffer(es[3], quad_segs=64) if es[0] == 'circle' else Polygon(ring(es))
    more = true.symmetric_difference(Polygon(points))
    return contour(points, arcs=False) if any(more.intersection(g).area > OVERLAP_MM2 for g in others) else es


def program(pieces):
    """pieces = [dict(poly, circles [(x, y, r)], exact, letters [ring of points inside a hole], when it has some)] of one sheet, as nest_dxf.layout gives them -> [dict(piece, kind 'circle' /
    'line', ...)] in the order of the file: circle = (x, y, r), line = edges + closed. Every shared stretch is there once."""
    polys = [x['poly'] for x in pieces]; around = shapely.STRtree(polys)
    C = []                                               # every contour of the sheet, with its polygon
    for n, x in enumerate(pieces):
        for g in sorted(map(Polygon, x.get('letters', ())), key=lambda g: g.area):          # the innermost first, before the hole they lie in, round or not; none where another piece lies there
            es = contour(g.exterior.coords)
            if es and not any(j != n and polys[int(j)].intersection(g).area > OVERLAP_MM2 for j in around.query(g, predicate='intersects')): C.append(dict(piece=n, hole=True, shape=g, **(dict(circle=es[1:]) if es[0] == 'circle' else dict(edges=es))))
        C += [dict(piece=n, hole=True, circle=(cx, cy, r), shape=Point(cx, cy).buffer(r)) for cx, cy, r in x['circles']]
        for g in getattr(x['poly'], 'geoms', [x['poly']]):
            near = [polys[int(j)] for j in around.query(g, predicate='dwithin', distance=max(EVEN_SAG_MM)) if j != n]
            for hole, rg in [(False, g.exterior), *((True, h) for h in g.interiors)]:
                es = _clear(rg.coords, near, rough=not x['exact'])
                if es: C.append(dict(piece=n, hole=hole, shape=Polygon(rg), **(dict(circle=es[1:]) if es[0] == 'circle' else dict(edges=es))))
    # who keeps a shared line whole: a sure piece before one to be replaced (CHECK), then the bigger one (its long edges stay
    # in one line and the small neighbours lose whole edges)
    keeps = lambda c: (not pieces[c['piece']]['exact'], -round(c['shape'].area, 1))
    L = [c for c in C if 'edges' in c]
    rank = sorted(range(len(L)), key=lambda k: (keeps(L[k]), L[k]['piece'], k))
    own = [(k, e) for k in rank for e in L[k]['edges'] if not e[2] and math.dist(e[0], e[1]) > SAME_MM]
    place = {k: w for w, k in enumerate(rank)}
    tree = shapely.STRtree([LineString(e[:2]) for _, e in own])
    for k in rank:
        kept = []
        for e in L[k]['edges']:
            if e[2]: kept.append([e]); continue
            near = [own[int(w)] for w in sorted(tree.query(LineString(e[:2]), predicate='dwithin', distance=SHARED_MM))]
            gone = _shared(e, [o for j, o in near if place[j] < place[k] and L[j]['piece'] != L[k]['piece']])
            kept.append(_rest(e, gone) if gone else [e])
        L[k]['runs'] = [(L[k]['edges'], True)] if all(r == [e] for r, e in zip(kept, L[k]['edges'])) else _runs(kept)
    # the order: how many holes each piece lies in; the deepest first, the hole after what lies in it, outlines last
    holes = [c for c in C if c['hole']]
    spots = [pieces[n]['poly'].representative_point() for n in range(len(pieces))]
    deep = [0] * len(pieces); holds = {}
    if holes:
        for n, h in zip(*shapely.STRtree([h['shape'] for h in holes]).query(spots, predicate='within')):
            if holes[int(h)]['piece'] != n: deep[int(n)] += 1; holds.setdefault(int(h), []).append(int(n))
    for w, h in enumerate(holes): h['when'] = (0, 0) if w not in holds else (1, -2 * max(deep[n] for n in holds[w]) + 1)
    for c in C:
        if 'when' not in c: c['when'] = (1, -2 * deep[c['piece']]) if deep[c['piece']] else (2, 0)
    out = []
    first = lambda c: () if c['when'] == (0, 0) else keeps(c)          # who keeps a shared line is cut before who leans on it
    for c in sorted(C, key=lambda c: (c['when'], first(c), c['piece'])):
        if 'circle' in c: out.append(dict(piece=c['piece'], kind='circle', circle=c['circle']))
        else: out += [dict(piece=c['piece'], kind='line', edges=es, closed=closed) for es, closed in c['runs']]
    return out


def length(program):
    """mm the torch cuts"""
    return math.fsum(2 * math.pi * x['circle'][2] if x['kind'] == 'circle' else sum(LineString(along(e)).length for e in x['edges']) for x in program)
