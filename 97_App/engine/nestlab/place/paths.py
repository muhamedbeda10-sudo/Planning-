"""The lines to cut on one sheet, exact, each once. A straight line that two parts share is in the path of the first of them
only; one on the edge of the sheet is no cut at all. The numbers of a run (P6) and the file for the machine (P8) both come
from here, so they cannot disagree."""
from __future__ import annotations
import math
from collections import defaultdict
from dataclasses import dataclass, replace

import numpy as np
import shapely

from ..geometry.curves import ends, length, polyline
from ..geometry.model import Arc, Circle, Ellipse, Line, Point, Spline
from ..geometry.topology import clusters
from ..rules import Piece, Placement, Report, TOL

Edge = tuple[object, bool]               # a curve and whether the path runs through it backwards


@dataclass(frozen=True, slots=True)
class Path:
    piece: int                           # position in the layout
    edges: tuple[Edge, ...]
    closed: bool

    @property
    def length(self) -> float: return math.fsum(length(s) for s, _ in self.edges)

    def points(self, tol: float = TOL) -> list[Point]:
        out: list[Point] = []
        for s, back in self.edges:
            line = polyline(s, tol)
            out += line[::-1] if back else line
        return out


def moved(s, at: Placement):
    """The curve where the placement puts it, exact."""
    m, turn = at.motion, at.angle % 360.0
    spot = lambda p: tuple(map(float, m(np.array([p], float))[0]))
    way = lambda p: tuple(a - b for a, b in zip(spot(p), spot((0.0, 0.0))))
    if isinstance(s, Line): return replace(s, start=spot(s.start), end=spot(s.end))
    if isinstance(s, Circle): return replace(s, center=spot(s.center))
    if isinstance(s, Arc):
        start = ((180.0 - s.end_angle if at.mirrored else s.start_angle) + turn) % 360.0
        return replace(s, center=spot(s.center), start_angle=start, end_angle=start + s.sweep)      # the sweep is kept: a full turn stays one
    if isinstance(s, Ellipse):
        a, b = (-s.end_param, -s.start_param) if at.mirrored else (s.start_param, s.end_param)
        return replace(s, center=spot(s.center), major=way(s.major), start_param=a, end_param=b)
    if isinstance(s, Spline):
        return replace(s, control_points=tuple(map(spot, s.control_points)), fit_points=tuple(map(spot, s.fit_points)),
                       start_tangent=None if s.start_tangent is None else way(s.start_tangent), end_tangent=None if s.end_tangent is None else way(s.end_tangent))
    raise TypeError(f'not a curve: {s!r}')


def _flips(s, at: Placement) -> bool:
    """Arcs and ellipses always run counter-clockwise: turned over, their ends change places."""
    return at.mirrored and isinstance(s, (Arc, Circle, Ellipse))


def contours(piece: Piece) -> list[list[Edge]]:
    """The outline and the holes of a piece where it lies."""
    part = piece.shape.part
    if part is None:
        lines = (shapely.get_coordinates(r) for r in (piece.polygon.exterior, *piece.polygon.interiors))
        return [[(Line(tuple(map(float, p)), tuple(map(float, q))), False) for p, q in zip(c, c[1:])] for c in lines]
    return [[(moved(e.segment, piece.at), e.backwards != _flips(e.segment, piece.at)) for e in l.edges] for l in (part.outline, *part.holes)]


def cut_paths(report: Report, once: bool = True) -> list[Path]:
    """once=False: every contour whole and closed, as each part is drawn: a shared line then stands there twice."""
    pieces = report.layout.pieces
    gone = defaultdict(list)
    if once:
        for s in report.shared: gone[s.a if s.b is None else s.b].append((s.start, s.end))
    out: list[Path] = []
    for n, piece in enumerate(pieces):
        for contour in contours(piece):
            kept = [_without(e, gone[n]) for e in contour]
            if all(k == [e] for k, e in zip(kept, contour)): out.append(Path(n, tuple(contour), True)); continue
            # what is left falls into runs; the run over the start of the contour is one
            runs: list[list[Edge]] = [[]]
            for e, k in zip(contour, kept):
                head = _from(e)
                for i, r in enumerate(k):
                    if math.dist(_from(r), head) > 2 * TOL and runs[-1]: runs.append([])
                    runs[-1].append(r); head = _to(r)
                if (not k or math.dist(head, _to(e)) > 2 * TOL) and runs[-1]: runs.append([])
            whole_end = bool(runs[-1])
            runs = [r for r in runs if r]
            if len(runs) > 1 and whole_end and math.dist(_to(runs[-1][-1]), _from(runs[0][0])) <= 0.02: runs[0] = runs.pop() + runs[0]
            out += [Path(n, tuple(r), False) for r in runs]
    return out


def _from(e: Edge) -> Point: return ends(e[0])[e[1]]
def _to(e: Edge) -> Point: return ends(e[0])[not e[1]]


def _without(e: Edge, stretches) -> list[Edge]:
    """What is left of an edge when the shared stretches on it are taken off."""
    s, back = e
    if not isinstance(s, Line) or not stretches: return [e]
    a, b = _from(e), _to(e)
    size = math.dist(a, b)
    if size <= TOL: return [e]
    ux, uy = (b[0] - a[0]) / size, (b[1] - a[1]) / size
    off = []
    for p, q in stretches:
        if max(abs(ux * (r[1] - a[1]) - uy * (r[0] - a[0])) for r in (p, q)) > 3 * TOL: continue
        t = sorted(ux * (r[0] - a[0]) + uy * (r[1] - a[1]) for r in (p, q))
        if t[1] > TOL and t[0] < size - TOL: off.append((max(t[0], 0.0), min(t[1], size)))
    if not off: return [e]
    at = lambda t: a if t <= 0 else b if t >= size else (a[0] + ux * t, a[1] + uy * t)
    out, here = [], 0.0
    for t0, t1 in sorted(off):
        if t0 - here > 2 * TOL: out.append((Line(at(here), at(t0)), False))
        here = max(here, t1)
    if size - here > 2 * TOL: out.append((Line(at(here), b), False))
    return out


def strokes(paths: list[Path]) -> int:
    """The fewest times the torch must start to cut the paths without going over any of them twice: one for each group of
    paths that hang together, or half the places where an odd number of lines end, if that is more."""
    if not paths: return 0
    lines = shapely.linestrings([p for x in paths for p in x.points()], indices=np.repeat(np.arange(len(paths)), [len(x.points()) for x in paths]))
    group = list(range(len(paths)))
    def root(k):
        while group[k] != k: k = group[k]
        return k
    tips = [(k, p) for k, x in enumerate(paths) if not x.closed for p in (_from(x.edges[0]), _to(x.edges[-1]))]
    if tips:
        for t, k in zip(*shapely.STRtree(lines).query(shapely.points([p for _, p in tips]), predicate='dwithin', distance=4 * TOL)):
            a, b = sorted((root(tips[t][0]), root(int(k))))
            group[b] = a
    odd = defaultdict(int)
    for c in clusters([p for _, p in tips], 4 * TOL) if tips else []:
        if len(c) % 2: odd[root(tips[c[0]][0])] += 1
    return sum(max(1, odd[g] // 2) for g in {root(k) for k in range(len(paths))})
