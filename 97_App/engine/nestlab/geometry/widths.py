"""Capability G4: the narrowest place of a part, in its material and in its openings.

A place is a circle that touches the contours on two opposite sides and holds nothing of them inside: its diameter is
the width there. In the material it is the bridge between two holes, the strip beside an edge or a narrow tongue; in
the open it is the width of a hole, a slot or a notch.

Such circles sit between two points that face each other squarely, or between two straight sides that taper by at most
TAPER. Every such pair is looked at and the smallest circle that really fits counts. Between lines and arcs
the answer is exact, up to 0.1 % where sides taper; ellipses and splines are read as chords within the tolerance."""
from __future__ import annotations
import math
from dataclasses import dataclass

import numpy as np
import shapely

from .curves import Arc, Line, pieces
from .model import Point
from .topology import Loop

TAPER = math.radians(30)                 # two straight sides facing each other within this angle have a width between them
_SQUARE = 0.0002                         # rad: how far from square a contact may be and still count as square
_WORTH = 0.001                           # sides that taper are only looked at where they may be narrower by this share
MATERIAL, OPENING, NEITHER = 0, 1, -1
_BESIDE = np.array([(MATERIAL, OPENING), (OPENING, MATERIAL), (NEITHER, OPENING)])   # left and right of a contour run counter-clockwise: outline, hole, island
_ROWS, _BATCH = 512, 256                 # curves paired with the others at once; circles tried at once


@dataclass(frozen=True, slots=True)
class Place:
    size: float                          # mm: diameter of the circle
    a: Point                             # where it touches
    b: Point


def narrowest(outline: Loop, holes: list[Loop], islands: list[Loop], shapes: list[shapely.Polygon], tol: float) -> tuple[Place | None, Place | None]:
    """(material, opening) of one part whose contours keep clear of each other. shapes: the polygons of the outline, the
    holes and the islands, in this order. None = nothing in the part faces anything."""
    return _Widths([outline, *holes, *islands], len(holes), shapes, tol).run()


def _dot(a, b): return a[..., 0] * b[..., 0] + a[..., 1] * b[..., 1]


def _side(e): return np.stack([-e[..., 1], e[..., 0]], -1)


def _unit(angle): return np.stack([np.cos(angle), np.sin(angle)], -1)


class _Widths:
    """All curves of the part as arrays. ..of = the contour a curve belongs to (0 = the outline)."""

    def __init__(self, loops: list[Loop], holes: int, shapes: list[shapely.Polygon], tol: float):
        self.tol = tol
        lines, arcs, corners = [], [], []
        for n, loop in enumerate(loops):
            run = [(p, e.backwards) for e in loop.edges for p in (pieces(e.segment, tol)[::-1] if e.backwards else pieces(e.segment, tol))]
            run = [(p, back) for p, back in run if not isinstance(p, Line) or p.start != p.end]
            for p, back in run:
                if isinstance(p, Line): lines.append((*p.start, *p.end, n, back))
                else: arcs.append((*p.center, p.radius, math.radians(p.start_angle), math.radians(p.sweep), n))
            if len(run) == 1 and isinstance(run[0][0], Arc) and run[0][0].sweep == 360.0: continue       # a circle has no corner
            for before, after in zip(run[-1:] + run[:-1], run):
                corners.append((*_leaving(*after)[0], *_leaving(*after)[1], *_leaving(before[0], not before[1])[1], n))
        a, c, v = (np.array(rows, float).reshape(-1, width) for rows, width in ((lines, 6), (arcs, 6), (corners, 7)))
        self.start, span, self.line_of = a[:, :2], a[:, 2:4] - a[:, :2], a[:, 4]
        self.beside = _BESIDE[(self.line_of > 0) + 0 + (self.line_of > holes)]
        self.beside = np.where(a[:, 5:] > 0, self.beside[:, ::-1], self.beside)          # left and right of the line as it is drawn
        self.long = np.hypot(span[:, 0], span[:, 1]); self.along = span / self.long[:, None]
        self.centre, self.radius, self.first, self.sweep, self.arc_of = c[:, :2], c[:, 2], c[:, 3], c[:, 4], c[:, 5]
        self.corner, self.ways, self.corner_of = v[:, :2], (v[:, 2:4], v[:, 4:6]), v[:, 6]

        chords = np.concatenate([np.stack([c[:-1], c[1:]], 1) for s in shapes for c in [shapely.get_coordinates(s.exterior)]])
        self.near = shapely.STRtree(shapely.linestrings(chords))                         # for distances; within a tenth of the tolerance

        a, b = self.centre - self.radius[:, None], self.centre + self.radius[:, None]
        ends = self.start + span
        self.boxes = {'corner': (self.corner, self.corner), 'line': (np.minimum(self.start, ends), np.maximum(self.start, ends)), 'arc': (a, b)}
        self.trees = {name: shapely.STRtree(shapely.box(*lo.T, *hi.T)) for name, (lo, hi) in self.boxes.items()}

        # an opening lies in one hole (with the islands in it) or outside the outline
        self.outline, self.holes, self.islands = shapes[0], shapes[1:1 + holes], shapes[1 + holes:]
        home = list(range(1 + holes)) + [next((k for k, h in enumerate(self.holes, 1) if h.contains(i.representative_point())), -1) for i in self.islands]
        self.home = np.array(home)

    def run(self) -> tuple[Place | None, Place | None]:
        """Only curves near each other are paired, then curves twice as far apart, until both places are found: a circle
        no wider than the reach touches two curves within it, so what is found within the reach is the narrowest."""
        x1, y1, x2, y2 = self.outline.bounds
        whole = math.hypot(x2 - x1, y2 - y1)
        reach, best = whole / 256, {}
        while len(best) < 2:
            if reach >= whole: reach = math.inf
            found = [t for t in self.squared(reach) if len(t[0])]
            size, p, q, one, two = (np.concatenate([t[k] for t in found]) if found else np.empty((0, 2) if k in (1, 2) else 0) for k in range(5))
            kind, sides = self.where((p + q) / 2, one, two), self.tapered(reach)
            for wanted in {MATERIAL, OPENING} - best.keys():
                place = self.smallest(wanted, size, p, q, kind, sides)
                if reach == math.inf or place and place.size < reach * (1 - 2 * _WORTH): best[wanted] = place
            reach *= 2
        return best[MATERIAL], best[OPENING]

    def pairs(self, first: str, second: str, reach: float):
        """Numbers (i, j) of the curves of two kinds whose boxes are within reach, each pair of one kind once."""
        lo, hi = self.boxes[first]
        for at in range(0, len(lo), _ROWS):
            rows = slice(at, at + _ROWS)
            if reach == math.inf: i, j = (k.ravel() for k in np.indices((len(lo[rows]), len(self.boxes[second][0]))))
            else: i, j = self.trees[second].query(shapely.box(*(lo[rows] - reach).T, *(hi[rows] + reach).T))
            i = i + at
            yield (i[i < j], j[i < j]) if first == second else (i, j)

    def smallest(self, wanted: int, size, p, q, kind, sides) -> Place | None:
        """The smallest circle that fits, trying the smallest first: square contacts, then sides that taper."""
        best = None
        for tapers, bound, of in ((False, size, kind), (True, sides[0], sides[-1])):
            order = np.flatnonzero(of == wanted)
            order = order[np.argsort(bound[order], kind='stable')]
            for at in range(0, len(order), _BATCH):
                now = order[at:at + _BATCH]
                if best is not None: now = now[bound[now] < best.size * (1 - _WORTH * tapers)]
                if not len(now): break
                if tapers: width, a, b = self.pushed(*(t[now] for t in sides[1:-1]))
                else:
                    now = now[self.clear((p[now] + q[now]) / 2) >= size[now] / 2 - self.tol]
                    width, a, b = size[now], p[now], q[now]
                if len(width) and (best is None or width.min() < best.size):
                    m = int(np.argmin(width))
                    best = Place(float(width[m]), _point(a[m]), _point(b[m]))
        return best

    def where(self, middle, one, two):
        """Does the circle lie in the material, in one opening, or in neither."""
        x, y = middle[:, 0], middle[:, 1]
        in_outline = shapely.contains_xy(self.outline, x, y)
        in_hole, in_island = (np.any([shapely.contains_xy(s, x, y) for s in shapes], 0) if shapes else np.zeros(len(x), bool) for shapes in (self.holes, self.islands))
        together = self.home[one.astype(int)] == self.home[two.astype(int)]
        return np.where(in_outline & ~in_hole, MATERIAL, np.where(together & (~in_outline | in_hole & ~in_island), OPENING, NEITHER))

    def clear(self, m):
        """Distance from each point to the nearest curve."""
        best = np.empty(len(m))
        if len(m): best[:] = self.near.query_nearest(shapely.points(m), return_distance=True, all_matches=False)[1]
        return best

    def on_arc(self, angle, k):
        turn = (angle - self.first[k]) % math.tau
        return (turn <= self.sweep[k] + 1e-9) | (turn >= math.tau - 1e-9)

    # ------------------------------------------------------------------ points that face each other squarely
    def squared(self, reach: float):
        """Tables (distance, point, point, contour, contour) of the pairs up to reach apart."""
        def table(p, q, one, two, ok):
            p, q, one, two = p[ok], q[ok], one[ok], two[ok]
            size = _far(p, q)
            use = (size > self.tol) & (size <= reach)
            return size[use], p[use], q[use], one[use], two[use]

        def square(k, d):
            """At a corner no side may run towards the other point, d away."""
            far = np.hypot(d[:, 0], d[:, 1])
            return np.all([_dot(d, w[k]) <= _SQUARE * far for w in self.ways], 0)

        for i, j in self.pairs('corner', 'corner', reach):
            p, q = self.corner[i], self.corner[j]
            yield table(p, q, self.corner_of[i], self.corner_of[j], square(i, q - p) & square(j, p - q))
        for i, j in self.pairs('corner', 'line', reach):
            p = self.corner[i]
            u = _dot(p - self.start[j], self.along[j])
            q = self.start[j] + self.along[j] * u[:, None]
            yield table(p, q, self.corner_of[i], self.line_of[j], square(i, q - p) & (u > 0) & (u < self.long[j]))
        for i, j in self.pairs('corner', 'arc', reach):
            p = self.corner[i]
            d = p - self.centre[j]
            for turn in (0.0, math.pi):
                angle = np.arctan2(d[:, 1], d[:, 0]) + turn
                q = self.centre[j] + self.radius[j, None] * _unit(angle)
                yield table(p, q, self.corner_of[i], self.arc_of[j], square(i, q - p) & self.on_arc(angle, j))
        for i, j in self.pairs('arc', 'line', reach):
            u = _dot(self.centre[i] - self.start[j], self.along[j])
            foot = self.start[j] + self.along[j] * u[:, None]
            for turn in (0.0, math.pi):
                angle = np.arctan2(self.along[j, 0], -self.along[j, 1]) + turn
                p = self.centre[i] + self.radius[i, None] * _unit(angle)
                yield table(p, foot, self.arc_of[i], self.line_of[j], (u >= 0) & (u <= self.long[j]) & self.on_arc(angle, i))
        for i, j in self.pairs('arc', 'arc', reach):
            d = self.centre[j] - self.centre[i]
            one_centre = np.hypot(d[:, 0], d[:, 1]) <= self.tol
            for a, b in zip(i[one_centre], j[one_centre]):
                angles = self.common(a, b)
                n = len(angles[0])
                yield table(self.centre[a] + self.radius[a] * _unit(angles[0]), self.centre[b] + self.radius[b] * _unit(angles[1]),
                            np.full(n, self.arc_of[a]), np.full(n, self.arc_of[b]), np.ones(n, bool))
            i, j, angle = i[~one_centre], j[~one_centre], np.arctan2(d[:, 1], d[:, 0])[~one_centre]
            for turn in (0.0, math.pi):
                p, mine = self.centre[i] + self.radius[i, None] * _unit(angle + turn), self.on_arc(angle + turn, i)
                for other in (0.0, math.pi):
                    q = self.centre[j] + self.radius[j, None] * _unit(angle + other)
                    yield table(p, q, self.arc_of[i], self.arc_of[j], mine & self.on_arc(angle + other, j))

        round_ = (self.sweep >= math.pi - TAPER) & (2 * self.radius <= reach)        # an arc that turns back: the circle it is part of
        across = _unit(self.first[round_] + self.sweep[round_] / 2 + math.pi / 2) * self.radius[round_, None]
        yield 2 * self.radius[round_], self.centre[round_] + across, self.centre[round_] - across, self.arc_of[round_], self.arc_of[round_]

    def common(self, i: int, j: int):
        """Directions from their common centre in which two arcs lie one behind the other, or opposite each other."""
        out = []
        for turn in (0.0, math.pi):
            marks = np.sort(np.concatenate([[self.first[i], self.first[i] + self.sweep[i]], [self.first[j] - turn, self.first[j] + self.sweep[j] - turn]]) % math.tau)
            middles = (marks + np.append(marks[1:], marks[0] + math.tau)) / 2
            out += [(a, a + turn) for a in middles if self.on_arc(a, i) and self.on_arc(a + turn, j)]
        return np.array(out).reshape(-1, 2).T

    # ------------------------------------------------------------------ straight sides that taper
    def tapered(self, reach: float):
        """Pairs of lines facing each other within TAPER, seen along the line halfway between them, narrow end first:
        (smallest diameter, x and y direction, height of the middle, half the gap at x = 0, half the taper, first and last
        contact, what lies between them)."""
        out = []
        for i, j in self.pairs('line', 'line', reach):
            facing = np.abs(_dot(self.along[i], self.along[j])) >= math.cos(TAPER)
            i, j = i[facing], j[facing]
            a, b = self.along[i], self.along[j]
            b = b * np.sign(_dot(a, b))[:, None]
            x = (a + b) / np.hypot(*(a + b).T)[:, None]
            y1, y2 = _dot(self.start[i], _side(x)), _dot(self.start[j], _side(x))
            slope = _dot(a, _side(x)) / _dot(a, x)                               # of the first line; the second has the opposite one
            zero1, zero2 = y1 - slope * _dot(self.start[i], x), y2 + slope * _dot(self.start[j], x)
            half = (zero1 - zero2) / 2
            ends = np.stack([_dot(self.start[k] + self.along[k] * s, x) for k in (i, j) for s in (0.0, self.long[k, None])])
            first, last = np.maximum(np.minimum(*ends[:2]), np.minimum(*ends[2:])), np.minimum(np.maximum(*ends[:2]), np.maximum(*ends[2:]))
            up = np.where(half + slope * (first + last) / 2 >= 0, 1.0, -1.0)      # the first line above or below the second
            half, slope = half * up, slope * up
            back = slope < 0                                                     # look from the narrow end
            x, first, last = np.where(back[:, None], -x, x), np.where(back, -last, first), np.where(back, -first, last)
            taper, height = np.arctan(np.abs(slope)), (zero1 + zero2) / 2 * np.where(back, -1.0, 1.0)
            least = 2 * (half + np.abs(slope) * first) / np.cos(taper)
            middle = x * first[:, None] + _side(x) * height[:, None]
            kind, other = (np.where(_dot(middle - self.start[k], _side(self.along[k])) > 0, *self.beside[k].T) for k in (i, j))
            together = (kind == MATERIAL) | (self.home[self.line_of[i].astype(int)] == self.home[self.line_of[j].astype(int)])
            ok = (last > first) & (least > self.tol) & (least <= reach) & (kind == other) & together
            out.append([v[ok] for v in (least, x, height, half, taper, first, last, kind)])
        return [np.concatenate(v) for v in zip(*out)] if out else [np.empty(0), np.empty((0, 2)), *(np.empty(0) for _ in range(6))]

    def pushed(self, x, height, half, taper, first, last):
        """Push a circle from the narrow end between two sides until it fits. One that fits at once between tapering sides
        is not the narrowest there: the sides go on narrower."""
        sin, cos = np.sin(taper), np.cos(taper)
        radius = lambda s: half * cos + s * sin                                  # s = position of the middle along x
        s = first + (half + np.tan(taper) * first) / cos * sin
        end = last + (half + np.tan(taper) * last) / cos * sin
        middle = lambda k: x[k] * s[k, None] + _side(x[k]) * height[k, None]
        moving, fits = np.ones(len(s), bool), np.zeros(len(s), bool)
        for turn in range(200):
            k = np.flatnonzero(moving)
            if not len(k): break
            lack = radius(s)[k] - self.clear(middle(k))
            stop = lack <= self.tol / 2
            fits[k[stop]] = (turn > 0) | (taper[k[stop]] <= _SQUARE)
            s[k] += np.where(stop, 0.0, lack / (1 - sin[k]))                     # cannot jump over a place where it fits
            moving[k] = ~stop & (s[k] <= end[k])
        k = np.flatnonzero(fits)
        r, m, up, away = radius(s)[k], middle(k), _side(x[k]) * cos[k, None], x[k] * sin[k, None]
        return 2 * r, m + (up - away) * r[:, None], m - (up + away) * r[:, None]


def _far(a, b):
    d = a - b
    return np.hypot(d[..., 0], d[..., 1])


def _point(p) -> Point: return float(p[0]), float(p[1])


def _leaving(p: Line | Arc, back: bool) -> tuple[Point, Point]:
    """The end a piece starts from and the direction it leaves in; back = seen from its other end."""
    if isinstance(p, Line):
        n = math.dist(p.start, p.end)
        d = ((p.end[0] - p.start[0]) / n, (p.end[1] - p.start[1]) / n)
        return (p.end, (-d[0], -d[1])) if back else (p.start, d)
    t = math.radians(p.end_angle if back else p.start_angle)
    return (p.end, (math.sin(t), -math.cos(t))) if back else (p.start, (-math.sin(t), math.cos(t)))
