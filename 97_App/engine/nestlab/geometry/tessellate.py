"""Capability G8: polygons for solvers and collision checks that are safe.

    b = outer_bound(part, 0.02)                  # b.polygon holds all of the true part; b.deviation <= 0.02 mm

Two parts whose polygons do not overlap do not overlap in reality. So an arc with the material inside it is replaced by
tangents, which lie outside, and an arc that cuts into the material by chords, which lie in the open; a hole comes out never
larger than it is. Exports never use these polygons: the exact curves stay in `Part.outline` and `Part.holes`."""
from __future__ import annotations
import math
from dataclasses import dataclass

import shapely

from .curves import BadCurve, polyline
from .model import Arc, Circle, Line, Point
from .parts import Part
from .topology import Edge, Loop

BOUND_TOL = 0.02                         # mm
_FREE = (Line, Arc, Circle)              # the rest is known only by chords
_MITRE = 1.5                             # moving a contour out moves its corners by at most this much more


@dataclass(frozen=True, slots=True)
class Bound:
    polygon: shapely.Polygon             # with the holes; islands are not in it
    deviation: float                     # mm: no point of its boundary is farther from the true contour. Above tol only where
                                         # the contour was drawn with ends that pass each other (within the snap tolerance)
    tol: float                           # what was asked for


def outer_bound(part: Part, tol: float = BOUND_TOL) -> Bound:
    if not 1e-4 <= tol <= 1.0: raise ValueError(f'tol must be between 0.0001 and 1 mm, not {tol!r}')
    outer, d = _ring(part.outline, True, tol)
    if not _areas(outer): raise ValueError('the outline is flatter than the tolerance')
    # tangents may meet across a notch narrower than the tolerance: what they enclose is filled, which is safe
    shell, holes = shapely.Polygon(max(_areas(outer), key=lambda g: g.area).exterior), []
    if not outer.is_valid:                                   # where two ends pass each other within the snap tolerance a speck sticks out
        out = float(shapely.distance(shapely.points(shapely.get_coordinates(outer)), shell).max())
        if out > 0.0: shell, d = shapely.Polygon(_moved(shell, out).exterior), d + out * _MITRE
    for h in part.holes:
        ring, e = _ring(h, False, tol)
        areas = _areas(ring)
        if areas: holes.append(max(areas, key=lambda g: g.area))             # a hole that falls apart keeps its largest piece
        d = max(d, e)
    return Bound(shapely.Polygon(shell.exterior, [h.exterior for h in holes]), d, tol)


def _areas(p: shapely.Polygon) -> list[shapely.Polygon]:
    return [g for g in shapely.get_parts(p if p.is_valid else shapely.make_valid(p)) if isinstance(g, shapely.Polygon) and g.area > 0]


def _moved(shape: shapely.Polygon, off: float) -> shapely.Polygon:
    """The largest piece of the shape with its contour moved out (in, if off is below 0)."""
    return max(_areas(shapely.buffer(shape, off, join_style='mitre', mitre_limit=_MITRE)), key=lambda g: g.area, default=shapely.Polygon())


def _ring(loop: Loop, solid: bool, tol: float) -> tuple[shapely.Polygon, float]:
    """solid: the material is inside the contour. Contours run counter-clockwise."""
    chorded = any(not isinstance(e.segment, _FREE) for e in loop.edges)
    points: list[Point] = []
    worst = 0.0
    for e in loop.edges:
        line, d = _outside(e, solid, tol / 2 if chorded else tol)
        points += line; worst = max(worst, d)
    points = [p for p, q in zip(points, points[1:] + points[:1]) if p != q]
    if len(set(points)) < 3: return shapely.Polygon(), max(worst, tol)         # flatter than the tolerance: a hole that is left out
    ring = shapely.Polygon(points)
    if not chorded or not _areas(ring): return ring, worst
    # chords of a free curve lie on either side of it: the whole contour is moved by as much as they may be off
    off = tol / 10
    return _moved(max(_areas(ring), key=lambda g: g.area), off if solid else -off), max(worst, off) + off * _MITRE


def _outside(e: Edge, solid: bool, tol: float) -> tuple[list[Point], float]:
    """The edge as points, on the side away from the material, and how far they are off."""
    s = e.segment
    if isinstance(s, Line): return [e.start, e.end], 0.0
    if not isinstance(s, _FREE):
        try: line = polyline(s, tol / 2)                                      # within a tenth of that, by its own measure
        except BadCurve: line = [e.start, e.end]
        return (line[::-1] if e.backwards else line), 0.0
    start, sweep = (0.0, 360.0) if isinstance(s, Circle) else (s.start_angle, s.sweep)
    at = lambda angle, r: (s.center[0] + r * math.cos(math.radians(angle)), s.center[1] + r * math.sin(math.radians(angle)))
    if e.backwards != solid:                                                  # the material lies on the side of the centre
        half = math.acos(s.radius / (s.radius + tol))
        n = max(math.ceil(math.radians(sweep) / (2 * half)), math.ceil(sweep / 90.0))
        far = s.radius / math.cos(math.radians(sweep) / (2 * n))
        points = [at(start + sweep * (i + 0.5) / n, far) for i in range(n)]
        if sweep < 360.0: points = [at(start, s.radius), *points, at(start + sweep, s.radius)]
        off = far - s.radius
    else:
        half = math.acos(max(1 - tol / s.radius, 0.0))
        n = max(math.ceil(math.radians(sweep) / (2 * half)), math.ceil(sweep / 120.0))
        points = [at(start + sweep * i / n, s.radius) for i in range(n + (sweep < 360.0))]
        off = s.radius * (1 - math.cos(math.radians(sweep) / (2 * n)))
    return (points[::-1] if e.backwards else points), off
