"""Capability R1: one judge for every layout, whoever made it.

    report = validate(layout, profile)
    report.valid, report.violations, report.shared

Two limits do not depend on any profile: parts do not go into each other, and no part leaves the sheet. How far they do is
measured as a depth in mm, never as an area: a long hairline is as shallow as it is, a thin spike as deep as it reaches."""
from __future__ import annotations
import math
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import shapely

from ..geometry.model import Point
from .layout import CHORD, Layout, Piece
from .lines import Shared, cuts, shared
from .profile import Profile
from .turning import allowed

TOL = 0.005                              # mm: the one allowance for numbers, ten times CHORD. Not a choice: it is in no profile

VIOLATIONS = {'overlap': 'two parts go into each other',
              'off_sheet': 'a part leaves the sheet',
              'zone': 'a part lies on a place that must stay free',
              'stock': 'the part is of another material or thickness than the sheet',
              'margin': 'a part lies in the margin of the sheet',
              'gap': 'two parts are closer than the gap',
              'turned': 'the part may not lie at this angle',
              'mirrored': 'the part is turned over and may not be',
              'hole_closed': 'a part lies in a hole that must stay empty',
              'hole_small': 'a part lies in a hole smaller than the smallest one allowed',
              'hole_depth': 'parts lie in the holes of parts that lie in holes themselves, deeper than allowed',
              'hole_clearance': 'a part is closer to the edge of the hole than allowed',
              'common_line': 'two parts share a cutting line where that is not allowed',
              'sheet_line': 'a part uses the edge of the sheet as its own edge where that is not allowed',
              'short_line': 'a shared cutting line is shorter than allowed',
              'crowded_line': 'more parts on one unbroken cutting line than allowed'}
FIXED = ('overlap', 'off_sheet', 'zone', 'stock')            # wrong under every profile


@dataclass(frozen=True, slots=True)
class Violation:
    code: str                            # a key of VIOLATIONS
    pieces: tuple[int, ...]              # positions in the layout, smallest first; in a hole: the host, then the part inside
    point: Point                         # on the sheet
    size: float                          # overlap, off_sheet, zone, margin: mm too far; gap, hole_clearance: mm left between them;
    limit: float                         # hole_small, short_line: mm; turned: degrees; depth and crowded: a count. limit: what is allowed


@dataclass(frozen=True, slots=True)
class Report:
    layout: Layout
    profile: Profile
    violations: tuple[Violation, ...]
    shared: tuple[Shared, ...]           # cutting lines two parts share, or a part and the edge of the sheet
    touching: tuple[tuple[int, int], ...]        # pairs that touch, in a corner or along a line or a curve
    hosts: tuple[int | None, ...]        # for each piece the one whose hole it lies in

    @property
    def valid(self) -> bool: return not self.violations

    @property
    def possible(self) -> bool:
        """It could be cut, whatever the profile says."""
        return not any(v.code in FIXED for v in self.violations)

    def counts(self) -> dict[str, int]: return dict(sorted(Counter(v.code for v in self.violations).items()))


def validate(layout: Layout, profile: Profile) -> Report:
    return _Validate(layout, profile).run()


class _Validate:
    def __init__(self, layout: Layout, profile: Profile):
        self.layout, self.profile, self.pieces = layout, profile, layout.pieces
        self.shapes = [p.polygon for p in self.pieces]
        self.cores = _cores(self.pieces)
        self.out: list[Violation] = []

    def run(self) -> Report:
        for n in range(len(self.pieces)): self.on_sheet(n); self.turned(n)
        self.hosted()
        reach = max(self.profile.gap, self.profile.holes.clearance) + TOL
        i, k = shapely.STRtree(self.shapes).query(self.shapes, predicate='dwithin', distance=reach) if self.shapes else ((), ())
        touching, self.stretches = [], []
        for a, b in sorted((int(a), int(b)) for a, b in zip(i, k) if a < b):
            if self.neighbours(a, b): touching.append((a, b)); self.stretches += shared(a, self.pieces[a].straight, b, self.pieces[b].straight, TOL)
        self.common_lines()
        order = {c: n for n, c in enumerate(VIOLATIONS)}
        self.out.sort(key=lambda v: (order[v.code], v.pieces, v.point))
        return Report(self.layout, self.profile, tuple(self.out), tuple(self.stretches), tuple(touching), tuple(self.host))

    def add(self, code: str, pieces: tuple[int, ...], point, size: float, limit: float = 0.0):
        self.out.append(Violation(code, pieces, (float(point[0]), float(point[1])), float(size), float(limit)))

    # ------------------------------------------------------------------ R2
    def on_sheet(self, n: int):
        sheet, m, shape = self.layout.sheet, self.profile.margins, self.shapes[n]
        xy = shapely.get_coordinates(shape.exterior)
        for beyond, margin in ((-xy[:, 0], m.left), (xy[:, 0] - sheet.length, m.right), (-xy[:, 1], m.bottom), (xy[:, 1] - sheet.width, m.top)):
            w = int(beyond.argmax())
            if beyond[w] > TOL: self.add('off_sheet', (n,), xy[w], beyond[w])
            elif beyond[w] + margin > TOL: self.add('margin', (n,), xy[w], beyond[w] + margin, margin)
        for z in sheet.zones:
            if (deep := _deepest(shape, z)): self.add('zone', (n,), *deep)
        mine = self.pieces[n].shape.stock
        if mine is not None and sheet.stock is not None and mine != sheet.stock: self.add('stock', (n,), _spot(shape), 0.0)

    # ------------------------------------------------------------------ R4
    def turned(self, n: int):
        piece = self.pieces[n]
        wrong = allowed(piece.shape, piece.at, piece.shape.turning or self.profile.turning, TOL)
        if wrong: self.add(wrong, (n,), _spot(self.shapes[n]), piece.at.angle % 360.0)

    # ------------------------------------------------------------------ R5
    def hosted(self):
        """Which piece lies in which hole of which other one. A part lies in a hole when all of it does; one that reaches
        over the edge of the hole is judged as an overlap."""
        rule, count = self.profile.holes, len(self.pieces)
        holes = [(n, h, shapely.Polygon(r)) for n, s in enumerate(self.shapes) for h, r in enumerate(s.interiors)]
        inside: list[list[tuple[float, int, int]]] = [[] for _ in range(count)]
        spots = [s.representative_point() for s in self.shapes]
        if holes and spots:
            for k, n in zip(*shapely.STRtree([h[2] for h in holes]).query(spots, predicate='within')):
                host, h, hole = holes[int(n)]
                if host != k and shapely.Polygon(self.shapes[k].exterior).area < hole.area + TOL * hole.length: inside[k].append((hole.area, host, h))
        self.host = [min(x)[1] if x else None for x in inside]
        self.around = [{host for _, host, _ in x} for x in inside]
        for k, x in enumerate(inside):
            if not x: continue
            _, host, h = min(x)
            shape = self.pieces[host].shape
            if not rule.allowed or h in shape.closed_holes: self.add('hole_closed', (host, k), _spot(self.shapes[k]), 0.0)
            elif shape.hole_sizes[h] < rule.min_size - TOL: self.add('hole_small', (host, k), _spot(self.shapes[k]), shape.hole_sizes[h], rule.min_size)
            if len(x) > rule.max_depth: self.add('hole_depth', (host, k), _spot(self.shapes[k]), len(x), rule.max_depth)

    # ------------------------------------------------------------------ R1, R3
    def neighbours(self, a: int, b: int) -> bool:
        """Overlap and distance of two pieces near each other. True = they touch and nothing more."""
        s, t = self.shapes[a], self.shapes[b]
        # no common point is deeper than TOL in either of them when neither reaches the core of the other
        if shapely.intersects(self.cores[a], t) or shapely.intersects(self.cores[b], s):
            deep = max(filter(None, (_deepest(s, t), _deepest(t, s))), key=lambda x: x[1], default=None)
            if deep: self.add('overlap', (a, b), *deep); return False
        in_hole = b in self.around[a] or a in self.around[b]
        limit, left = self.profile.holes.clearance if in_hole else self.profile.gap, shapely.distance(s, t)
        if left < limit - TOL:
            p, q = shapely.get_coordinates(shapely.shortest_line(s, t))
            pair = (b, a) if b in self.around[a] else (a, b)
            self.add('hole_clearance' if in_hole else 'gap', pair, (p + q) / 2, left, limit)
        return left <= TOL

    # ------------------------------------------------------------------ R6
    def common_lines(self):
        rule, sheet = self.profile.lines, self.layout.sheet
        x, y = sheet.length, sheet.width
        edge = np.array([(0, 0, 0, y), (0, y, x, y), (x, y, x, 0), (x, 0, 0, 0)], float)       # clockwise: the sheet lies on the right
        between = list(self.stretches)
        for n, s in enumerate(self.shapes):
            x1, y1, x2, y2 = s.bounds
            if min(x1, y1, x - x2, y - y2) <= TOL: self.stretches += shared(n, self.pieces[n].straight, None, edge, TOL)
        for s in self.stretches:
            pieces = (s.a,) if s.b is None else (s.a, s.b)
            if s.b is None and not rule.sheet_edge: self.add('sheet_line', pieces, s.middle, s.length)
            elif not rule.allowed: self.add('common_line', pieces, s.middle, s.length)
            elif s.length < rule.min_length - TOL: self.add('short_line', pieces, s.middle, s.length, rule.min_length)
        if rule.allowed and rule.max_parts is not None:
            for cut in cuts(between, 2 * TOL):
                on = tuple(sorted({n for s in cut for n in (s.a, s.b)}))
                if len(on) > rule.max_parts: self.add('crowded_line', on, max(cut, key=lambda s: s.length).middle, len(on), rule.max_parts)


# ---------------------------------------------------------------------- depth
def _cores(pieces: tuple[Piece, ...]) -> list[shapely.Geometry]:
    """What is left of each piece without a rim of TOL; a shape used many times is worked out once."""
    done: dict[int, shapely.Geometry] = {}
    out = []
    for p in pieces:
        core = done.setdefault(id(p.shape), None) or _core(p.shape.polygon, TOL)
        done[id(p.shape)] = core
        out.append(shapely.transform(core, p.at.motion))
    shapely.prepare(out)
    return out


def _core(shape: shapely.Geometry, rim: float) -> shapely.Geometry: return shapely.buffer(shape, -rim, quad_segs=16)


def _deepest(a: shapely.Geometry, b: shapely.Geometry) -> tuple[Point, float] | None:
    """The point of a that lies deepest in b, and how deep; None where that is within TOL."""
    common = shapely.make_valid(shapely.intersection(a, b))
    if shapely.is_empty(common): return None
    rim = b.boundary
    shapely.prepare(rim)
    # it is at least this deep at a corner of what they have in common ...
    points = shapely.points(shapely.get_coordinates(shapely.segmentize(common, max(1.0, common.length / 500))))
    how = shapely.distance(points, rim)
    w = int(how.argmax())
    deep, at = float(how[w]), points[w]
    # ... and may be deeper inside it
    low, step = deep, max(2 * CHORD, deep * 0.02)
    while True:
        rest = shapely.intersection(common, _core(b, low + step))
        if shapely.is_empty(rest): break
        low += step; step *= 2; deep, at = low, rest.representative_point()
        step = min(step, 1e6)
    high = low + step
    while high - low > max(CHORD, low * 0.005):
        mid = (low + high) / 2
        rest = shapely.intersection(common, _core(b, mid))
        if shapely.is_empty(rest): high = mid
        else: low, deep, at = mid, mid, rest.representative_point()
    return ((at.x, at.y), deep) if deep > TOL else None


def _spot(shape: shapely.Polygon) -> Point:
    p = shape.representative_point()
    return p.x, p.y
