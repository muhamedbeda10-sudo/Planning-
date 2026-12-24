"""Exact measurements on single curve segments (capability G2): end points, length, area contribution, distance,
overlap and crossing. A segment is a Line, Arc, Circle, Ellipse or Spline of the canonical model.

Lines, arcs and circles are handled analytically. Ellipse area is analytic too; ellipse length and everything on a
spline is integrated numerically (Gauss-Legendre, far below the 1e-6 relative limit). Only for crossings and distances
are ellipses and splines replaced by chords (`pieces`), short enough to stay within a given distance of the curve."""
from __future__ import annotations
import math
from collections.abc import Callable
from dataclasses import replace
from functools import lru_cache

import numpy as np
from ezdxf.math import BSpline, fit_points_to_cad_cv

from .model import Arc, BBox, Circle, Ellipse, Line, Point, Polyline, Spline, bbox

Segment = Line | Arc | Circle | Ellipse | Spline


class BadCurve(ValueError):
    """The spline's definition gives no curve."""


_GX, _GW = np.polynomial.legendre.leggauss(16)


# ---------------------------------------------------------------------- evaluation
@lru_cache(maxsize=4096)
def _curve(s: Spline) -> tuple[BSpline, tuple[float, ...]]:
    """The B-spline and the distinct knots of the range it is drawn on. BadCurve when there is none."""
    try:
        if s.control_points:
            c = BSpline(s.control_points, order=s.degree + 1, knots=s.knots or None, weights=s.weights or None)
        else:
            pts = [p for i, p in enumerate(s.fit_points) if i == 0 or p != s.fit_points[i - 1]]
            if s.closed and pts[0] != pts[-1]: pts.append(pts[0])
            tangents = [s.start_tangent, s.end_tangent] if s.start_tangent and s.end_tangent else None
            c = fit_points_to_cad_cv(pts, tangents=tangents)
        k = c.knots()
        lo, hi = k[c.order - 1], k[c.count]
        knots = tuple(sorted({t for t in k if lo <= t <= hi}))
        usable = len(knots) > 1 and all(math.isfinite(v) for t in knots for w in c.derivative(t, 1) for v in (w.x, w.y))
    except Exception as err:                                 # whatever ezdxf raises on a senseless definition
        raise BadCurve(f'{type(err).__name__}: {err}') from err
    if not usable: raise BadCurve('no finite curve')
    return c, knots


def is_closed(s: Segment) -> bool:
    """A curve that is a contour by itself: a circle, a full ellipse, an arc of 360 degrees."""
    return isinstance(s, Circle) or (isinstance(s, Arc) and s.sweep == 360.0) or (isinstance(s, Ellipse) and s.span == math.tau)


def _xy(p) -> Point: return (p.x, p.y)


def along(s: Segment) -> Callable[[float], Point]:
    """The curve as a function of u = 0 .. 1 along the segment's own parameter."""
    if isinstance(s, Line):
        (x, y), dx, dy = s.start, s.end[0] - s.start[0], s.end[1] - s.start[1]
        return lambda u: (x + dx * u, y + dy * u)
    if isinstance(s, Arc): return lambda u: s.point(s.start_angle + s.sweep * u)
    if isinstance(s, Circle): return lambda u: (s.center[0] + s.radius * math.cos(math.tau * u), s.center[1] + s.radius * math.sin(math.tau * u))
    if isinstance(s, Ellipse): return lambda u: s.point(s.start_param + s.span * u)
    c, knots = _curve(s)
    return lambda u: _xy(c.point(knots[0] + (knots[-1] - knots[0]) * u))


def at(s: Segment, u: float) -> Point:
    return along(s)(u)


def ends(s: Segment) -> tuple[Point, Point]:
    if isinstance(s, Line): return s.start, s.end
    return at(s, 0.0), at(s, 1.0)


def extent(s: Segment) -> BBox:
    """The box of the curve itself. `bbox` of a spline is the box of its stored points, which is another one."""
    if not isinstance(s, Spline): return bbox(s)
    xs, ys = zip(*polyline(s, 1e-3))
    return (min(xs), min(ys), max(xs), max(ys))


# ---------------------------------------------------------------------- length and area
def _quadrature(a: float, b: float, parts: int):
    """Nodes and weights of a composite Gauss-Legendre rule on [a, b]."""
    h = (b - a) / parts
    for i in range(parts):
        for x, w in zip(_GX, _GW): yield a + h * (i + (x + 1) / 2), w * h / 2


def length(s: Segment) -> float:
    if isinstance(s, Line): return math.dist(s.start, s.end)
    if isinstance(s, Arc): return s.radius * math.radians(s.sweep)
    if isinstance(s, Circle): return s.radius * math.tau
    if isinstance(s, Ellipse):
        a = math.hypot(*s.major); b = a * s.ratio
        return math.fsum(w * math.hypot(a * math.sin(t), b * math.cos(t)) for t, w in _quadrature(s.start_param, s.start_param + s.span, 32))
    c, knots = _curve(s)
    return math.fsum(w * c.derivative(t, 1)[1].magnitude for lo, hi in zip(knots, knots[1:]) for t, w in _quadrature(lo, hi, 4))


def swept_area(s: Segment, origin: Point) -> float:
    """Half the integral of x dy - y dx from the start to the end, seen from origin. Summed over a closed contour this
    is its area, positive when the contour runs counter-clockwise."""
    ox, oy = origin
    if isinstance(s, Circle): return math.pi * s.radius ** 2
    if isinstance(s, Spline):
        c, knots = _curve(s)
        total = []
        for lo, hi in zip(knots, knots[1:]):
            for t, w in _quadrature(lo, hi, 4):
                p, d = c.derivative(t, 1)
                total.append(w * ((p.x - ox) * d.y - (p.y - oy) * d.x))
        return math.fsum(total) / 2
    (x1, y1), (x2, y2) = ends(s)
    if isinstance(s, Line): return ((x1 - ox) * (y2 - oy) - (x2 - ox) * (y1 - oy)) / 2
    if isinstance(s, Arc): rr, turn = s.radius ** 2, math.radians(s.sweep)
    else: rr, turn = math.hypot(*s.major) ** 2 * s.ratio, s.span
    # the triangle under the chord, plus the cap between chord and curve: exact also for a nearly straight arc of huge radius
    return ((x1 - ox) * (y2 - oy) - (x2 - ox) * (y1 - oy) + rr * _minus_sin(turn)) / 2


def _minus_sin(t: float) -> float:
    """t - sin t without losing the digits of a small t."""
    return t - math.sin(t) if t > 0.1 else t ** 3 / 6 * (1 - t * t / 20 * (1 - t * t / 42 * (1 - t * t / 72)))


# ---------------------------------------------------------------------- pieces: lines and arcs only
def pieces(s: Segment, tol: float) -> tuple[Line | Arc, ...]:
    """The segment as lines and arcs: itself, a circle as a full arc, an ellipse or spline as chords that stay within
    about a tenth of tol of the curve."""
    if isinstance(s, (Line, Arc)): return (s,)
    if isinstance(s, Circle): return (Arc(s.center, s.radius, 0.0, 360.0, s.meta),)
    return _chords(s, tol)


@lru_cache(maxsize=4096)
def _chords(s: Ellipse | Spline, tol: float) -> tuple[Line, ...]:
    if isinstance(s, Ellipse): cuts = [i / 16 for i in range(17)]
    else:
        _, k = _curve(s)
        cuts = [(lo + (hi - lo) * i / 4 - k[0]) / (k[-1] - k[0]) for lo, hi in zip(k, k[1:]) for i in range(4)] + [1.0]
    curve = lru_cache(maxsize=None)(along(s))                # a stretch cut in two looks at the same points again
    pts = [curve(cuts[0])]
    todo = [(lo, hi, 0) for lo, hi in zip(cuts, cuts[1:])][::-1]
    while todo:
        lo, hi, depth = todo.pop()
        p, q = pts[-1], curve(hi)
        inner = (curve(lo + (hi - lo) * f) for f in (0.5, 0.25, 0.75))
        if depth < 14 and any((distance(Line(p, q), m) if p != q else math.dist(p, m)) > tol / 10 for m in inner):
            mid = lo + (hi - lo) * 0.5
            todo += [(mid, hi, depth + 1), (lo, mid, depth + 1)]
        elif p != q: pts.append(q)
    return tuple(Line(p, q, s.meta) for p, q in zip(pts, pts[1:]))


def polyline(s: Segment, tol: float) -> list[Point]:
    """Points along the segment, from its start to its end, whose chords stay within about a tenth of tol of it."""
    if isinstance(s, Line): return [s.start, s.end]
    if isinstance(s, (Arc, Circle)):
        turn = math.radians(s.sweep) if isinstance(s, Arc) else math.tau
        step = 2 * math.acos(max(0.0, 1 - tol / 10 / s.radius)) if s.radius > 0 else math.tau
        n = max(math.ceil(turn / min(step, math.pi / 4)), 1)
        curve = along(s)
        return [curve(i / n) for i in range(n + 1)]
    ps = pieces(s, tol)
    return [ps[0].start if ps else at(s, 0.0)] + [p.end for p in ps]           # no chords: all of the curve is one point


def stretch(s: Segment, u0: float, u1: float) -> Segment:
    """The part of the segment from u0 to u1, exact. A spline cannot be cut."""
    if (u0, u1) == (0.0, 1.0): return s
    if isinstance(s, Line): return Line(at(s, u0), at(s, u1), s.meta)
    if isinstance(s, Circle): return Arc(s.center, s.radius, 360.0 * u0, 360.0 * u1, s.meta)
    if isinstance(s, Arc): return Arc(s.center, s.radius, s.start_angle + s.sweep * u0, s.start_angle + s.sweep * u1, s.meta)
    if isinstance(s, Ellipse): return replace(s, start_param=s.start_param + s.span * u0, end_param=s.start_param + s.span * u1)
    raise TypeError('a spline cannot be cut')


def place(s: Segment, p: Point) -> float:
    """u of a point p that lies on the segment (not for splines)."""
    if isinstance(s, (Line, Arc)): return param(s, p)
    if isinstance(s, Circle): return param(Arc(s.center, s.radius, 0.0, 360.0), p)
    if isinstance(s, Ellipse):
        dx, dy = p[0] - s.center[0], p[1] - s.center[1]
        (ax, ay), (bx, by) = s.major, s.minor
        t = (math.atan2((dx * bx + dy * by) / (bx * bx + by * by), (dx * ax + dy * ay) / (ax * ax + ay * ay)) - s.start_param) % math.tau
        return _share(t, s.span, math.tau)
    raise TypeError('a spline cannot be cut')


def param(s: Line | Arc, p: Point) -> float:
    """u of the point of s nearest to p (0 .. 1)."""
    if isinstance(s, Line):
        dx, dy = s.end[0] - s.start[0], s.end[1] - s.start[1]
        return min(1.0, max(0.0, ((p[0] - s.start[0]) * dx + (p[1] - s.start[1]) * dy) / (dx * dx + dy * dy)))
    turn = (math.degrees(math.atan2(p[1] - s.center[1], p[0] - s.center[0])) - s.start_angle) % 360.0
    return _share(turn, s.sweep, 360.0)


def _share(turn: float, span: float, full: float) -> float:
    """How far along the span; outside it, the nearer end."""
    if turn <= span: return turn / span
    return 1.0 if turn - span < full - turn else 0.0


def distance(s: Line | Arc, p: Point) -> float:
    return math.dist(p, at(s, param(s, p)))


def overlap(a: Line | Arc, b: Line | Arc, tol: float) -> tuple[float, Point] | None:
    """(length, middle point) of the longest stretch of a that lies on b within tol, or None."""
    cuts = sorted({0.0, 1.0} | {param(a, p) for p in ends(b)})
    best = None
    for lo, hi in zip(cuts, cuts[1:]):
        if all(distance(b, at(a, lo + (hi - lo) * f)) <= tol for f in (0.0, 0.25, 0.5, 0.75, 1.0)):
            n = length(a) * (hi - lo)
            if best is None or n > best[0]: best = (n, at(a, (lo + hi) / 2))
    return best


def same_curve(a: Segment, b: Segment, tol: float) -> bool:
    """True when a and b draw the same stretch within tol, whatever their types, directions and (closed) start points."""
    (a1, a2), (b1, b2) = ends(a), ends(b)
    round_a, round_b = math.dist(a1, a2) <= tol, math.dist(b1, b2) <= tol
    if round_a != round_b: return False
    if not round_a and not any(math.dist(a1, p) <= tol and math.dist(a2, q) <= tol for p, q in ((b1, b2), (b2, b1))): return False
    return all(any(distance(piece, at(s, i / 16)) <= tol for piece in pieces(other, tol))
               for s, other in ((a, b), (b, a)) for i in range(17))


def crossings(a: Line | Arc, b: Line | Arc, tol: float) -> list[Point]:
    """Every point where a and b cross or touch (an end of one within tol of the other counts as touching).
    Stretches lying on each other are the business of `overlap`; here only their ends show up."""
    found = [p for p in ends(a) if distance(b, p) <= tol] + [p for p in ends(b) if distance(a, p) <= tol]
    if isinstance(a, Arc) and isinstance(b, Line): a, b = b, a
    if isinstance(b, Line): cand = _line_line(a, b)
    elif isinstance(a, Line): cand = _line_circle(a, b, tol)
    else: cand = _circle_circle(a, b, tol)
    found += [p for p in cand if distance(a, p) <= tol and distance(b, p) <= tol]
    out: list[Point] = []
    for p in found:
        if all(math.dist(p, q) > tol for q in out): out.append(p)
    return out


def _line_line(a: Line, b: Line) -> list[Point]:
    (x, y), (ux, uy) = a.start, (a.end[0] - a.start[0], a.end[1] - a.start[1])
    vx, vy = b.end[0] - b.start[0], b.end[1] - b.start[1]
    det = ux * vy - uy * vx
    if abs(det) <= 1e-12 * math.hypot(ux, uy) * math.hypot(vx, vy): return []          # parallel
    t = ((b.start[0] - x) * vy - (b.start[1] - y) * vx) / det
    return [(x + ux * t, y + uy * t)]


def _line_circle(a: Line, c: Arc, tol: float) -> list[Point]:
    n = math.dist(a.start, a.end)
    ux, uy = (a.end[0] - a.start[0]) / n, (a.end[1] - a.start[1]) / n
    along = (c.center[0] - a.start[0]) * ux + (c.center[1] - a.start[1]) * uy
    fx, fy = a.start[0] + ux * along, a.start[1] + uy * along                             # foot of the centre on the line
    off = math.dist((fx, fy), c.center)
    if off > c.radius + tol: return []
    h = math.sqrt(max(0.0, c.radius ** 2 - off ** 2))
    return [(fx + ux * h, fy + uy * h), (fx - ux * h, fy - uy * h)]


def _circle_circle(a: Arc, b: Arc, tol: float) -> list[Point]:
    d = math.dist(a.center, b.center)
    if d <= tol or d > a.radius + b.radius + tol or d < abs(a.radius - b.radius) - tol: return []
    ux, uy = (b.center[0] - a.center[0]) / d, (b.center[1] - a.center[1]) / d
    along = (d * d + a.radius ** 2 - b.radius ** 2) / (2 * d)
    h = math.sqrt(max(0.0, a.radius ** 2 - along ** 2))
    mx, my = a.center[0] + ux * along, a.center[1] + uy * along
    return [(mx - uy * h, my + ux * h), (mx + uy * h, my - ux * h)]


def directed_segments_of(e) -> tuple[tuple[Segment, bool], ...]:
    """The curve segments of an entity in drawing order, each with True when it is run backwards; () for text."""
    if isinstance(e, Polyline): return e.directed_segments()
    return ((e, False),) if isinstance(e, Segment) else ()
