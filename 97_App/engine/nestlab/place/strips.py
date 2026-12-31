"""Capability P9: no two cuts that run almost on each other.

    moves = close(polygons, (length, width), margin)          # for each piece (dx, dy, turned) or None; None = nothing to do

Two straight edges that face each other and are a hair apart are cut twice, and the strip between them falls into the machine: they
belong on one line, or far enough apart for two cuts. For each such strip a piece is moved until it touches, or away by `CLEAR`, or
turned half round in its own box; with it go the pieces of its row, or all that lie beyond it, where that leaves a straighter sheet.
A move that brings pieces into each other, off the margin, or no fewer strips is not made. Counted work: the same sheet, the same answer."""
from __future__ import annotations
import math
from collections.abc import Collection, Sequence

import numpy as np
import shapely
from shapely import affinity

NEAR, WIDE = 0.02, 2.0                   # mm: NEAR = the fault of the numbers; from WIDE on there is room for two cuts
ONE = 0.101                              # mm: two edges nowhere further apart than this are cut as one line (nest_lines.SHARED_MM): 0.1 and what the numbers are off by
ROUND = 0.2                              # a part with this share of its outline in curves is a round one: a move leaves it its distance
LEAST = 12.0                             # mm: a shorter strip is a corner
CLEAR = 5.0, 2.1                         # mm: what is moved apart is moved so far, or just far enough
ROUNDS = 120
_ALONG = 0.9985                          # cosine: edges up to 3 degrees apart run along each other
_READ = 1e-3                             # mm: the numbers are off by less
_AREA = 0.005                            # mm2: two pieces that touch may share this much by the numbers


def curved(p: Polygon) -> float:
    """The share of the outline that is curves: short edges that turn a little towards another about as long. A straight side between two
    rounded corners turns a little into each of them, but is many times as long as their steps: it is no curve, and two may share its cut."""
    c = shapely.get_coordinates(p.exterior)[:-1]; n = len(c)
    if n < 8: return 0.0
    way = [math.atan2(*(c[(i + 1) % n] - c[i])[::-1]) for i in range(n)]
    turn = [abs(math.remainder(way[i] - way[i - 1], math.tau)) for i in range(n)]
    long = [math.dist(c[i], c[(i + 1) % n]) for i in range(n)]
    step = lambda i, j, t: 1e-4 < t < 0.45 and long[i] <= 3 * long[j]
    return sum(long[i] for i in range(n) if long[i] < 0.12 * p.length and (step(i, i - 1, turn[i]) or step(i, (i + 1) % n, turn[(i + 1) % n]))) / p.length


def _edges(p: shapely.Polygon) -> np.ndarray:
    """The straight edges of all its rings, n x 4, the piece on their left."""
    out = []
    for r in (q := shapely.orient_polygons(p.simplify(0.005))).interiors, (q.exterior,):
        for ring in r:
            c = shapely.get_coordinates(ring); e = np.hstack([c[:-1], c[1:]]); out.append(e[np.hypot(e[:, 2] - e[:, 0], e[:, 3] - e[:, 1]) >= LEAST])
    return np.vstack(out) if out else np.zeros((0, 4))


def _between(one: np.ndarray, two: np.ndarray) -> list[tuple[float, float, float, np.ndarray]]:
    """(length, narrowest, widest, direction from the first to the second) of every strip between two pieces."""
    if not len(one) or not len(two): return []
    d = one[:, 2:] - one[:, :2]; size = np.hypot(*d.T); u = d / size[:, None]
    e = two[:, 2:] - two[:, :2]; v = e / np.hypot(*e.T)[:, None]
    out = []
    for i, k in zip(*np.nonzero(u @ v.T <= -_ALONG)):
        p, w = one[i, :2], u[i]; right = np.array([w[1], -w[0]])
        a, b = two[k, 2:] - p, two[k, :2] - p; t1, t2, s1, s2 = a @ w, b @ w, a @ right, b @ right
        lo, hi = max(0.0, t1), min(size[i], t2)
        if hi - lo < LEAST: continue
        at = lambda t: s1 + (s2 - s1) * (t - t1) / (t2 - t1)
        g, h = sorted((at(lo), at(hi)))
        if g > -NEAR and h > ONE and (g + h) / 2 < WIDE - _READ: out.append((float(hi - lo), float(g), float(h), right))
    return out


def strips(polygons: Sequence[shapely.Polygon]) -> list[tuple]:
    """(length, narrowest, widest, direction, piece, other piece), the longest first."""
    if len(polygons) < 2: return []
    e = [_edges(p) for p in polygons]
    i, k = shapely.STRtree(polygons).query(polygons, predicate='dwithin', distance=WIDE)
    return sorted(((*s, a, b) for a, b in sorted((int(a), int(b)) for a, b in zip(i, k) if a < b) for s in _between(e[a], e[b])), key=lambda s: (-round(s[0], 3), s[4], s[5]))


def _lines(P) -> int:
    """How many different lines the boxes of the pieces lie on: fewer = straighter."""
    b = np.round(shapely.bounds(np.array(P)) * 2)
    return sum(len(np.unique(b[:, k])) for k in range(4))


def _carried(P, k: int) -> list[int]:
    """The piece and what lies in its holes."""
    if not P[k].interiors: return [k]
    full = shapely.Polygon(P[k].exterior)
    return [k, *(i for i, q in enumerate(P) if i != k and full.contains(q.representative_point()))]


def _groups(P, k: int, n: np.ndarray):
    """The pieces that may move with k along n: k alone, the row it stands in, all that lies beyond its near side."""
    x = 0 if abs(n[0]) > abs(n[1]) else 1; ahead = n[x] > 0
    B = shapely.bounds(np.array(P)); side = B[:, x] if ahead else -B[:, x + 2]
    alone = _carried(P, k); yield alone
    row, todo = set(alone), [k]
    while todo:
        a = todo.pop()
        for i in range(len(P)):
            if i not in row and abs(side[i] - side[k]) < 0.05 and P[i].distance(P[a]) < 0.05: row.update(_carried(P, i)); todo.append(i)
    if len(row) > len(alone): yield sorted(row)
    far = sorted({c for i in range(len(P)) if side[i] > side[k] - 0.05 for c in _carried(P, i)} | set(alone))
    if len(far) > len(row): yield far


def _along(P, E, tree, idx: list[int], d, not_: int) -> list[int] | None:
    """idx, and what must come along when they move by d: what is in the way, and what would be left a hair behind, and so on; not_ stays."""
    own = set(idx); todo = list(idx); step = np.array([*d, *d])
    while todo:
        i = todo.pop(); q = affinity.translate(P[i], *d)
        for j in tree.query(q, predicate='dwithin', distance=WIDE):
            if j in own: continue
            if shapely.area(shapely.intersection(q, P[j])) <= _AREA and (j == not_ or not _between(E[i] + step, E[j])): continue
            if j == not_: return None
            new = set(_carried(P, int(j))) - own; own |= new; todo += new
    return sorted(own) if len(own) > len(idx) else None


def _ways(n: np.ndarray, by: float) -> list[np.ndarray]:
    """The moves that open a strip with the direction n by so much: along n, and where it is a slanted one along the sheet, so that
    what stands in rows slides in its row."""
    return [n * by, *(np.array([by / n[0], 0.0] if k == 0 else [0.0, by / n[1]]) for k in (0, 1) if abs(n[k]) > 0.1 and abs(n[1 - k]) > 1e-3)]


def close(polygons: Sequence[shapely.Polygon], size: tuple[float, float], margin: float, fixed: Collection[int] = ()) -> list | None:
    """fixed: pieces that stay where they are."""
    P, held = list(polygons), set(fixed)
    room = shapely.box(margin - 1e-6, margin - 1e-6, size[0] - margin + 1e-6, size[1] - margin + 1e-6)
    done = [[0.0, 0.0, False] for _ in P]; stuck = set(); round_ = [curved(p) > ROUND for p in P]
    if not (found := strips(P)): return None
    E = [_edges(p) for p in P]

    def tried(idx, change, shift):
        """(the moved pieces, their edges, the strips then), None where they do not fit"""
        if held.intersection(idx): return None
        inside = set(idx); Q = {i: change(P[i]) for i in idx}
        if not all(room.covers(q) for q in Q.values()): return None
        new = [s for s in found if (s[4] in inside) == (s[5] in inside)] if shift is not None else [s for s in found if s[4] not in inside and s[5] not in inside]
        F = {i: E[i] + shift if shift is not None else _edges(Q[i]) for i in idx}
        for i in idx:
            q = Q[i]
            for j in tree.query(q, predicate='dwithin', distance=WIDE):
                if j in inside: continue
                if (round_[i] or round_[j]) and q.distance(P[j]) < min(WIDE, P[i].distance(P[j])) - 1e-3: return None
                if shapely.area(shapely.intersection(q, P[j])) > _AREA: return None
                a, b = (i, int(j)) if i < j else (int(j), i)
                new += [(*s, a, b) for s in _between(*((F[i], E[j]) if i < j else (E[j], F[i])))]
        return Q, F, new

    order = lambda s: (-round(s[0], 3), s[4], s[5])
    for _ in range(ROUNDS):
        now = sum(s[0] for s in found); best = None
        s = next((s for s in found if (s[4], s[5]) not in stuck), None)
        if s is None: break
        _, near, wide, n, a, b = s
        offers = []; tree = shapely.STRtree(P); together = [-near] if wide - near < ONE else []
        for k, way in ((b, n), (a, -n)):                                       # n points from a to b: b goes away along n, a against it
            for by in [*together, *(c - near for c in CLEAR)]:
                for d in _ways(way, by):
                    offers += [(idx, d, False) for idx in _groups(P, k, d if by > 0 else -d)]
                    if idx := _along(P, E, tree, _carried(P, k), d, a if k == b else b): offers.append((idx, d, False))
            if len(_carried(P, k)) == 1: offers.append(([k], None, True))
        for idx, d, turn in offers:
            if turn: x1, y1, x2, y2 = P[idx[0]].bounds; got = tried(idx, lambda p: affinity.rotate(p, 180, origin=((x1 + x2) / 2, (y1 + y2) / 2)), None)
            else: got = tried(idx, lambda p: affinity.translate(p, *d), np.array([*d, *d]))
            if got is None: continue
            total = sum(x[0] for x in got[2])
            if total > now - 1.0: continue
            Q = list(P)
            for i, q in got[0].items(): Q[i] = q
            rank = round(total, 1), _lines(Q), turn, len(idx)
            if best is None or rank < best[0]: best = rank, idx, d, turn, Q, got
        if best is None: stuck.add((a, b)); continue
        _, idx, d, turn, P, got = best; found = sorted(got[2], key=order)
        for i in idx:
            E[i] = got[1][i]
            if turn: done[i][2] = not done[i][2]
            else: done[i][0] += float(d[0]); done[i][1] += float(d[1])
        stuck.clear()
    return [None if m == [0.0, 0.0, False] else tuple(m) for m in done] if any(m != [0.0, 0.0, False] for m in done) else None
