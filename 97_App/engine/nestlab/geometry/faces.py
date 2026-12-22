"""Capability G3, first half: curves that meet in branches, run past each other or lie on each other -> the closed
areas they enclose.

The curves are cut where they meet (exactly: a cut line is a line, a cut arc is an arc), copies are taken out, and
every smallest enclosed area becomes a Loop. shapely finds the areas on a chord model; the loops are built from the
exact curves."""
from __future__ import annotations
import math
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace

import shapely

from .curves import at, crossings, ends, length, pieces, place, polyline, same_curve, stretch
from .model import Point, Spline
from .topology import Edge, Loop, boxes, clusters, pairs, signed_area, sort_key


@dataclass(frozen=True, slots=True)
class _Cut:
    """The stretch u0 .. u1 of curve `ref`, between two meeting points."""
    ref: int
    u0: float
    u1: float
    nodes: tuple[int, int]


@dataclass(frozen=True, slots=True)
class Faces:
    """Stretches are given by number; `stretches` turns them into edges."""
    loops: tuple[Loop, ...]
    borders: tuple[frozenset[int], ...]      # for each loop: the stretches around it
    neighbours: tuple[frozenset[int], ...]   # for each loop: the loops it shares a stretch with
    unused: frozenset[int]                   # stretches that enclose nothing: tails, open lines
    repeated: frozenset[int]                 # stretches that lie on another one
    uncut: tuple[int, ...]                   # entities (splines) another curve meets on its side: they could not be cut
    cuts: tuple[_Cut, ...]
    edges: tuple[Edge, ...]

    def stretches(self, numbers: Iterable[int]) -> list[Edge]:
        """As edges, neighbours on the same curve joined."""
        out: list[list] = []
        for c in sorted((self.cuts[k] for k in numbers), key=lambda c: (c.ref, c.u0)):
            if out and out[-1][0] == c.ref and out[-1][2] == c.u0: out[-1][2] = c.u1
            else: out.append([c.ref, c.u0, c.u1])
        return [Edge(stretch(self.edges[r].segment, u0, u1), False, self.edges[r].entity) for r, u0, u1 in out]


def loop_from(edges: list[Edge]) -> Loop:
    """A simple closed contour from its edges in order: counter-clockwise, starting at its smallest edge."""
    area = signed_area(edges)
    if area < 0: edges, area = [replace(e, backwards=not e.backwards) for e in reversed(edges)], -area
    n = min(range(len(edges)), key=lambda i: sort_key(edges[i].segment))
    return Loop(tuple(edges[n:] + edges[:n]), area, math.fsum(length(e.segment) for e in edges), True)


def polygon(loop: Loop, tol: float) -> shapely.Polygon:
    """The contour as a polygon that stays within about a tenth of tol of it. G2 lets a contour cross itself within a few
    tolerances of a corner; shapely does not, so such a speck is taken off."""
    pts: list[Point] = []
    for e in loop.edges:
        line = polyline(e.segment, tol)
        pts += line[:0:-1] if e.backwards else line[:-1]
    shape = shapely.Polygon(pts)
    if shape.is_valid: return shape
    return max((g for g in shapely.get_parts(shapely.make_valid(shape)) if isinstance(g, shapely.Polygon)), key=lambda g: g.area, default=shape)


def enclosed(edges: list[Edge], tol: float, closed: list[Edge] = ()) -> Faces:
    """closed: edges of contours that are fine already; where another edge lies on one of these, the other is the copy."""
    edges = [e for group in (closed, edges) for e in sorted(group, key=lambda e: sort_key(e.segment))]
    cuts, middle, uncut = _cut(edges, tol)
    segment = [stretch(edges[c.ref].segment, c.u0, c.u1) for c in cuts]
    keep, repeated = _without_copies(cuts, segment, tol)
    keep, tails = _without_tails(cuts, keep)

    # chord model: every stretch as a line between its meeting points; each chord remembers its stretch
    owner: dict[tuple[Point, Point], tuple[int, bool]] = {}
    lines = []
    for k in keep:
        pts = polyline(segment[k], tol)
        pts[0], pts[-1] = middle[cuts[k].nodes[0]], middle[cuts[k].nodes[1]]
        for p, q in zip(pts, pts[1:]): owner[p, q], owner[q, p] = (k, False), (k, True)
        lines.append(shapely.LineString(pts))
    found = []
    for face in shapely.polygonize(lines).geoms if lines else ():
        ring = list(face.exterior.coords)
        path = [owner[p, q] for p, q in zip(ring, ring[1:])]
        found.append([step for i, step in enumerate(path) if step != path[i - 1] or len(path) == 1] or path[:1])
    on = defaultdict(set)
    for n, path in enumerate(found):
        for k, _ in path: on[k].add(n)
    borders = tuple(frozenset(k for k, _ in path) for path in found)
    neighbours = tuple(frozenset(m for k in border for m in on[k]) - {n} for n, border in enumerate(borders))
    return Faces(tuple(loop_from(_joined(path, cuts, edges)) for path in found), borders, neighbours,
                 frozenset(tails).union(k for k in keep if k not in on), frozenset(repeated), uncut, tuple(cuts), tuple(edges))


def _cut(edges: list[Edge], tol: float):
    """Every curve cut at its meeting points: (cuts, position of each meeting point, entities that could not be cut)."""
    small, owner = [], []
    for r, e in enumerate(edges):
        for p in pieces(e.segment, tol): small.append(p); owner.append(r)
    long = [length(e.segment) for e in edges]
    at_u: list[set[float]] = [{0.0, 1.0} for _ in edges]
    uncut = set()
    for i, j in pairs(shapely.STRtree(boxes(small, tol))):
        if owner[i] == owner[j]: continue
        for p in crossings(small[i], small[j], tol):
            for r in (owner[i], owner[j]):
                s = edges[r].segment
                if min(math.dist(p, q) for q in ends(s)) <= tol: continue          # it meets there already
                if isinstance(s, Spline): uncut.add(edges[r].entity)
                else: at_u[r].add(place(s, p))
    spots = [(r, u) for r, us in enumerate(at_u) for u in sorted(us)]
    points = [at(edges[r].segment, u) for r, u in spots]
    groups = clusters(points, tol)
    node = {m: n for n, g in enumerate(groups) for m in g}
    middle = [(math.fsum(points[m][0] for m in g) / len(g), math.fsum(points[m][1] for m in g) / len(g)) for g in groups]
    cuts, start = [], 0
    for m in range(1, len(spots)):
        (r0, u0), (r, u1) = spots[start], spots[m]
        if r != r0: start = m; continue
        if node[start] == node[m] and (u1 - u0) * long[r] <= 4 * tol: continue      # two meeting points in one spot
        cuts.append(_Cut(r, u0, u1, (node[start], node[m])))
        start = m
    return cuts, middle, tuple(sorted(uncut))


def _without_copies(cuts, segment, tol):
    keep, repeated, between = [], [], defaultdict(list)
    for k, c in enumerate(cuts):
        same = between[frozenset(c.nodes)]
        if any(same_curve(segment[k], segment[o], tol) for o in same): repeated.append(k)
        else: same.append(k); keep.append(k)
    return keep, repeated


def _without_tails(cuts, keep):
    """Take out, again and again, stretches with an end where nothing else arrives."""
    at_node = defaultdict(set)
    for k in keep:
        for n in cuts[k].nodes: at_node[n].add(k)
    closed = {k for k in keep if cuts[k].nodes[0] == cuts[k].nodes[1]}            # a ring of its own is no tail
    todo, tails = [n for n, ks in at_node.items() if len(ks) == 1 and not ks & closed], set()
    while todo:
        n = todo.pop()
        if len(at_node[n]) != 1 or at_node[n] & closed: continue
        k = at_node[n].pop()
        tails.add(k)
        other = next(m for m in cuts[k].nodes if m != n)
        at_node[other].discard(k)
        todo.append(other)
    return [k for k in keep if k not in tails], sorted(tails)


def _joined(path, cuts, edges) -> list[Edge]:
    """The steps of a face as edges; steps that continue on the same curve become one again."""
    out: list[list] = []                                                       # ref, u0, u1, backwards
    for k, back in path:
        c = cuts[k]
        if out and out[-1][0] == c.ref and out[-1][3] == back and out[-1][1 if back else 2] == (c.u1 if back else c.u0):
            out[-1][1 if back else 2] = c.u0 if back else c.u1
        else: out.append([c.ref, c.u0, c.u1, back])
    if len(out) > 1 and out[0][0] == out[-1][0] and out[0][3] == out[-1][3]:
        first, last, back = out[0], out[-1], out[0][3]
        if last[1 if back else 2] == first[2 if back else 1]:
            first[2 if back else 1] = last[2 if back else 1]; out.pop()
    return [Edge(stretch(edges[r].segment, u0, u1), back, edges[r].entity) for r, u0, u1, back in out]
