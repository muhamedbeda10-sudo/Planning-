"""Capability G6: which outlines are the same part, which are its left and right hand, and which only look the same.

    found = identify([sheet_a, sheet_b])          # sheets of measure(); one drawing or several

Two parts are the same when one can be turned and moved, never flipped, so that every contour lies within `tol` of the
contour of the other. How the contour was drawn (one line or two, polyline or arcs) does not matter. A part that fits only
when it is flipped is the other hand: linked as a pair, never merged, since only the user knows whether the plate may be
turned over. Parts whose outlines agree within `near` but that are not the same are listed with every difference."""
from __future__ import annotations
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np
import shapely

from .curves import pieces, polyline
from .faces import polygon
from .measures import MeasureSheet
from .model import Arc, Point
from .parts import Part
from .topology import Edge, Loop

MATCH_TOL = 0.05                         # mm: contours this close are the same contour
NEAR = 2.0                               # mm: outlines this close belong to parts that are easily taken for each other
DIFFERENCES = {'outline': 'the outline differs here', 'moved': 'a hole lies elsewhere', 'size': 'a hole has another size or shape',
               'missing': 'a hole that only the first part has', 'extra': 'a hole that only the second part has'}


@dataclass(frozen=True, slots=True, order=True)
class Ref:
    """One outline: the position of its sheet, and of the part in it."""
    sheet: int
    part: int


@dataclass(frozen=True, slots=True)
class Motion:
    """Turns by angle (radians) round the origin, then moves. mirrored: flipped first (x becomes -x)."""
    angle: float
    shift: Point
    mirrored: bool = False

    def __call__(self, xy: np.ndarray) -> np.ndarray:
        c, s = math.cos(self.angle), math.sin(self.angle)
        if self.mirrored: xy = xy * (-1.0, 1.0)
        return xy @ np.array([[c, s], [-s, c]]) + self.shift


@dataclass(frozen=True, slots=True)
class Difference:
    code: str                            # a key of DIFFERENCES
    point: Point                         # in the drawing of the first part
    size: float                          # mm: how far apart; for a missing or extra hole its width


@dataclass(frozen=True, slots=True)
class Near:
    a: Ref
    b: Ref
    mirrored: bool                       # True = b is compared flipped
    motion: Motion                       # lays b on a
    differences: tuple[Difference, ...]


@dataclass(frozen=True, slots=True)
class Kind:
    """Outlines that are the same part. The first member stands for all: every other one was compared with it."""
    members: tuple[Ref, ...]
    symmetric: bool                      # equal to its own mirror image: it has no left and right hand
    twin: int | None = None              # position in Identity.kinds of the other hand


@dataclass(frozen=True, slots=True)
class Identity:
    sheets: tuple[MeasureSheet, ...]
    tol: float
    near_limit: float
    kinds: tuple[Kind, ...]              # in the order of their first members
    near: tuple[Near, ...]               # between the first members
    not_compared: tuple[Ref, ...]        # outlines with a defect

    def part(self, ref: Ref) -> Part: return self.sheets[ref.sheet].parts[ref.part].part


def identify(sheets: MeasureSheet | Sequence[MeasureSheet], tol: float = MATCH_TOL, near: float = NEAR) -> Identity:
    if isinstance(sheets, MeasureSheet): sheets = [sheets]
    if not 0 < tol <= near < math.inf: raise ValueError(f'tol must be above 0 and not above near, not {tol!r} and {near!r}')
    refs = [Ref(i, n) for i, s in enumerate(sheets) for n in range(len(s.parts))]
    shapes = {r: _Shape(sheets[r.sheet], r.part) for r in refs if sheets[r.sheet].parts[r.part].valid}
    groups: list[list[Ref]] = []
    for r, s in shapes.items():
        home = next((g for g in groups if same(shapes[g[0]], s, tol)), None)
        if home is None: groups.append([r])
        else: home.append(r)
    first = [shapes[g[0]] for g in groups]
    symmetric = [same(s, s.flipped(), tol) is not None for s in first]
    twin: dict[int, int] = {}
    close: list[Near] = []
    for i, a in enumerate(first):
        for k in range(i + 1, len(first)):
            b = first[k]
            if i not in twin and k not in twin and not symmetric[i] and same(a, b.flipped(), tol): twin[i], twin[k] = k, i
            elif twin.get(i) != k and (found := _nearly(a, b, tol, near, (False,) if symmetric[i] or symmetric[k] else (False, True))):
                close.append(Near(groups[i][0], groups[k][0], *found))
    return Identity(tuple(sheets), tol, near, tuple(Kind(tuple(g), symmetric[n], twin.get(n)) for n, g in enumerate(groups)), tuple(close),
                    tuple(r for r in refs if r not in shapes))


# ---------------------------------------------------------------------- a part, ready to be compared
class _Shape:
    """Contours as points close enough to be compared by them: [0] is the outline."""

    def __init__(self, sheet: MeasureSheet, n: int):
        part, m, snap = sheet.parts[n].part, sheet.parts[n].measures, sheet.recognition.topology.snap_tol
        levels = _levels(part)
        self.levels = [depth for depth, _ in levels]
        polygons = [polygon(l, snap) for _, l in levels]
        self.rings = [shapely.get_coordinates(shapely.segmentize(p.exterior, min(25.0, p.exterior.length / 100))) for p in polygons]
        self.middles = np.array([(p.centroid.x, p.centroid.y) for p in polygons])
        self.lengths = [l.length for _, l in levels]
        self.area, self.box = m.outer_area, np.array(m.box.corners)
        hull = shapely.get_coordinates(polygons[0].convex_hull)
        self.span = float(np.hypot(*(hull[:, None] - hull[None]).transpose(2, 0, 1)).max())     # the longest way across: the box is not the same for every turn
        self.corners = np.array(_corners(part.outline, self.middles[0], snap)).reshape(-1, 2)
        self.mirrored = False

    def flipped(self) -> '_Shape':
        out, over = object.__new__(_Shape), Motion(0.0, (0.0, 0.0), True)
        out.__dict__.update(self.__dict__, rings=[over(r) for r in self.rings], middles=over(self.middles), box=over(self.box), corners=over(self.corners),
                            mirrored=not self.mirrored)
        return out

    def handles(self) -> list[np.ndarray]:
        """Groups of points that turn with the part, each at one distance from the middle of the outline. The holes only
        serve where the outline has no corner: a hole that sits a little off must not turn the whole part."""
        out = []
        for points in ([self.corners] if len(self.corners) else [self.middles[[k for k, l in enumerate(self.levels) if l == depth]] for depth in sorted(set(self.levels[1:]))]):
            r = np.hypot(*(points - self.middles[0]).T)
            order = np.argsort(r, kind='stable')
            out += [points[g] for g in np.split(order, np.flatnonzero(np.diff(r[order]) > 0.2) + 1)]
        return out


def _levels(part: Part, depth: int = 0) -> list[tuple[int, object]]:
    return [(depth, part.outline), *((depth + 1, h) for h in part.holes), *(x for i in part.islands for x in _levels(i, depth + 2))]


def _corners(outline: Loop, middle, tol: float) -> list[Point]:
    """Corners, and the points of arcs farthest from the middle. A joint where nothing turns is no corner: it depends on
    how the line was drawn."""
    out, n = [], len(outline.edges)
    for e, f in zip(outline.edges, outline.edges[1:] + outline.edges[:1]):
        if n > 1 and abs(math.remainder(_heading(f, True) - _heading(e, False), math.tau)) > 0.05: out.append(e.end)
        for a in pieces(e.segment, tol):
            if not isinstance(a, Arc): continue
            dx, dy = a.center[0] - middle[0], a.center[1] - middle[1]
            angle = math.degrees(math.atan2(dy, dx))
            if math.hypot(dx, dy) > 0.01 * a.radius + 1e-6 and (angle - a.start_angle) % 360.0 <= a.sweep: out.append(a.point(angle))
    return out


def _heading(e: Edge, start: bool) -> float:
    """Direction in which the contour leaves the start of an edge, or arrives at its end."""
    line = polyline(e.segment, 1e-3)
    if e.backwards: line = line[::-1]
    p, q = line[:2] if start else line[-2:]
    return math.atan2(q[1] - p[1], q[0] - p[0])


# ---------------------------------------------------------------------- comparing
def same(a: _Shape, b: _Shape, tol: float) -> Motion | None:
    """The motion that lays b on a with every contour within tol, or None."""
    if sorted(a.levels) != sorted(b.levels) or abs(a.area - b.area) > 1.1 * tol * max(a.lengths[0], b.lengths[0]) + 1e-6: return None
    if abs(a.span - b.span) > 4 * tol: return None
    for m in _motions(a, b, tol):
        if _apart(a.rings[0], m(b.rings[0])) <= tol and all(d <= tol for *_, d in _match(a, b, m, tol)): return m
    return None


def _motions(a: _Shape, b: _Shape, tol: float) -> Iterable[Motion]:
    """Ways to lay b on a that are worth trying, the likely ones first. A corner of one part may be no corner of the other
    (an arc drawn as short lines), so it is tried from both sides."""
    yield from _by_handles(a, b, tol)
    for m in _by_handles(b, a, tol):
        x, y = Motion(-m.angle, (0.0, 0.0))(-np.array(m.shift)[None])[0]
        yield Motion(-m.angle, (float(x), float(y)))
    yield from _by_boxes(a, b)


def _by_handles(a: _Shape, b: _Shape, tol: float) -> Iterable[Motion]:
    """Motions that lay the middle of the outline on the other and one point of a on each point b has at that distance."""
    reach = float(np.hypot(*(a.rings[0] - a.middles[0]).T).max())
    groups = [(g, float(np.hypot(*(g[0] - a.middles[0])))) for g in a.handles()]
    groups = [(g, r) for g, r in groups if r > 1.0]
    if not groups: return
    g, r = min(groups, key=lambda x: (x[1] < reach / 3, len(x[0]), -x[1]))
    others = b.corners if len(a.corners) else b.middles[1:]
    others = others[abs(np.hypot(*(others - b.middles[0]).T) - r) <= 0.2 + 2 * tol]
    start = math.atan2(*(g[0] - a.middles[0])[::-1])
    seen: list[float] = []
    for p in others:
        angle = (start - math.atan2(*(p - b.middles[0])[::-1])) % math.tau
        if all(abs(math.remainder(angle - s, math.tau)) * reach > tol / 10 for s in seen): seen.append(angle); yield _onto(a.middles[0], b.middles[0], angle)


def _width(ring: np.ndarray) -> float: return float(np.ptp(ring, axis=0).max())


def _onto(target, point, angle: float) -> Motion:
    x, y = Motion(angle, (0.0, 0.0))(np.asarray(point)[None])[0]
    return Motion(angle, (float(target[0] - x), float(target[1] - y)))


def _apart(p: np.ndarray, q: np.ndarray) -> float:
    """How far two contours are from each other at the worst place."""
    return float(max(_reach(p, q).max(), _reach(q, p).max()))


def _reach(p: np.ndarray, q: np.ndarray) -> np.ndarray:
    line = shapely.LinearRing(q)
    shapely.prepare(line)
    return shapely.distance(shapely.points(p), line)


def _match(a: _Shape, b: _Shape, m: Motion, tol: float) -> list[tuple[int | None, int | None, float]]:
    """Holes and islands in pairs, nearest first: (in a, in b, how far apart). None = the other part has none there."""
    there, out = m(b.middles), []
    for depth in sorted(set(a.levels[1:]) | set(b.levels[1:])):
        i, k = ([n for n, l in enumerate(s.levels) if l == depth and n] for s in (a, b))
        if i and k:
            gap = np.hypot(*(a.middles[i][:, None] - there[k][None]).transpose(2, 0, 1))
            # of contours round one middle those of the same length belong together
            rank = gap + 1e-3 * abs(np.array(a.lengths)[i][:, None] - np.array(b.lengths)[k][None])
            for f in np.argsort(rank, axis=None, kind='stable'):
                r, c = divmod(int(f), len(k))
                if i[r] is None or k[c] is None: continue
                p, q = a.rings[i[r]], m(b.rings[k[c]])
                small, large = sorted((_width(p), _width(q)))
                if gap[r, c] > max(small, 5.0) or large > 2 * small + 5.0: continue        # another hole, not this one changed
                out.append((i[r], k[c], _apart(p, q))); i[r] = k[c] = None
        out += [(n, None, math.inf) for n in i if n is not None] + [(None, n, math.inf) for n in k if n is not None]
    return out


def _nearly(a: _Shape, b: _Shape, tol: float, near: float, hands: Iterable[bool]) -> tuple[bool, Motion, tuple[Difference, ...]] | None:
    """The way of laying b on a that leaves the fewest differences, if the outlines agree within near."""
    if abs(a.span - b.span) > 3 * near or abs(a.area - b.area) > 1.5 * near * max(a.lengths[0], b.lengths[0]): return None
    best = None
    for mirrored in hands:
        s = b.flipped() if mirrored else b
        for m in (*_by_boxes(a, s), *_by_handles(a, s, near)):
            there, back = _reach(m(s.rings[0]), a.rings[0]), _reach(a.rings[0], m(s.rings[0]))
            if max(there.max(), back.max()) > near: continue
            off = float((there > tol).mean() + (back > tol).mean())
            pairs = _match(a, s, m, tol)
            score = (sum(d > tol for *_, d in pairs) + 4 * off, float(there.sum() + back.sum()))
            if best is None or score < best[0]: best = score, mirrored, m, s, pairs
    if best is None: return None
    _, mirrored, m, s, pairs = best
    return mirrored, Motion(m.angle, m.shift, mirrored), tuple(_differences(a, s, m, pairs, tol))


def _by_boxes(a: _Shape, b: _Shape) -> Iterable[Motion]:
    """The boxes corner on corner and middle on middle, in every quarter turn: where one side was changed, the corner
    opposite to it still fits."""
    angle = lambda s: math.atan2(*(s.box[1] - s.box[0])[::-1])
    for quarter in range(4):
        turn = angle(a) - angle(b) + quarter * math.pi / 2
        flat = lambda s, extra: Motion(-angle(a) + extra, (0.0, 0.0))(s.box)
        pa, pb = flat(a, 0.0), flat(b, turn)
        back = Motion(turn, (0.0, 0.0))
        for fx in (0.0, 0.5, 1.0):
            for fy in (0.0, 0.5, 1.0):
                if (fx == 0.5) != (fy == 0.5): continue
                spot = lambda p: p.min(0) * (1 - np.array([fx, fy])) + p.max(0) * np.array([fx, fy])
                move = Motion(angle(a), (0.0, 0.0))((spot(pa) - spot(pb))[None])[0]
                yield Motion(back.angle, (float(move[0]), float(move[1])))


def _sides(ring: np.ndarray) -> list[np.ndarray]:
    """The contour from corner to corner, each side as points that keep clear of its corners: a corner moves with either
    of its two sides and would blame both."""
    p = ring[:-1]
    step = np.roll(p, -1, 0) - p
    heading = np.arctan2(step[:, 1], step[:, 0])
    turn = np.abs(np.remainder(heading - np.roll(heading, 1) + math.pi, math.tau) - math.pi)
    corners = np.flatnonzero(turn > 0.3)
    if not len(corners): return [p]
    p = np.roll(p, -corners[0], 0)
    cuts = [*(corners - corners[0]), len(p)]
    out = []
    for i, k in zip(cuts, cuts[1:]):
        line = shapely.LineString(np.vstack([p[i:k], p[k % len(p)]]))
        out.append(shapely.get_coordinates(shapely.line_interpolate_point(line, np.linspace(0.04, 0.96, max(12, int(line.length / 25))), normalized=True)))
    return out


def _differences(a: _Shape, b: _Shape, m: Motion, pairs, tol: float) -> Iterable[Difference]:
    ring = m(b.rings[0])
    told: list[np.ndarray] = []
    for p, q in ((a.rings[0], ring), (ring, a.rings[0])):
        for side in _sides(p):
            d = _reach(side, q)
            k = int(d.argmax())
            if d[k] <= tol or any(np.hypot(*(side[:, None] - t[None]).transpose(2, 0, 1)).min() <= 2 * d[k] for t in told): continue
            told.append(side)
            yield Difference('outline', (float(side[k][0]), float(side[k][1])), float(d[k]))
    if not told and (d := _reach(a.rings[0], ring)).max() > tol:                 # only a corner
        k = int(d.argmax())
        yield Difference('outline', (float(a.rings[0][k][0]), float(a.rings[0][k][1])), float(d[k]))
    there = m(b.middles)
    for i, k, d in pairs:
        if d <= tol: continue
        x, y = a.middles[i] if i is not None else there[k]
        if k is None: code, size = 'missing', _width(a.rings[i])
        elif i is None: code, size = 'extra', _width(b.rings[k])
        else:
            offset = a.middles[i] - there[k]
            code, size = ('moved', float(np.hypot(*offset))) if _apart(a.rings[i], m(b.rings[k]) + offset) <= tol else ('size', float(d))
        yield Difference(code, (float(x), float(y)), size)
