"""Capability P5: a finished layout pushed together, so that straight edges meet and can be cut once, and the free room ends up
in one place.

    better = settle(run, towards=('bottom', 'left'))

Each piece slides straight towards one side until it meets the margin or another piece, then towards the other, over and over
until nothing moves. A piece takes along what lies in its holes; those pieces are then pushed together in the hole. No piece
turns or changes its sheet. What comes out is judged again; it is kept only where it is still right."""
from __future__ import annotations
import math
from dataclasses import replace

import numpy as np
import shapely

from ..geometry.tessellate import BOUND_TOL
from ..rules import TOL, Layout, Piece, Report, validate
from .job import Run, distances

SIDES = {'bottom': 0, 'left': 1, 'top': 2, 'right': 3}       # quarter turns that bring the side down
STILL = 1e-4                             # mm: less is no movement
ROUNDS = 40
SUNK = TOL + 2 * BOUND_TOL             # mm: the polygons of two curved parts that touch may go into each other by this much


def settle(run: Run, towards: tuple[str, ...] = ('bottom', 'left')) -> Run:
    if not towards or any(s not in SIDES for s in towards) or len({SIDES[s] % 2 for s in towards}) < len(towards): raise ValueError(f'towards one or two sides that meet, not {towards!r}')
    done: dict[tuple, list | None] = {}                                        # sheets that are the same are pushed together once
    def one(r: Report) -> Report:
        pieces = r.layout.pieces
        key = tuple((p.shape.name, p.at) for p in pieces)
        if key not in done:
            new = _settled(r, towards, run.apart)
            done[key] = None if new is r else [p.at for p in new.layout.pieces]
            return new
        at = done[key]
        return r if at is None else validate(Layout(r.layout.sheet, [replace(p, at=a) for p, a in zip(pieces, at)]), r.profile)
    reports = tuple(one(r) if r.valid else r for r in run.reports)
    return replace(run, reports=reports, steps=(*run.steps, f'settled {" ".join(towards)}'))


def _settled(report: Report, towards, apart: bool) -> Report:
    layout, profile, host = report.layout, report.profile, report.hosts
    margins, gap, clearance = distances(profile, apart)
    n = len(layout.pieces)
    shift = np.zeros((n, 2))
    inside = lambda k: [i for i in range(n) if _under(host, i, k)]
    bounds = [shapely.transform(p.shape.bound, p.at.motion) for p in layout.pieces]
    usable = (margins.left, margins.bottom, layout.sheet.length - margins.right, layout.sheet.width - margins.top)
    for h in [None, *sorted({x for x in host if x is not None}, key=lambda x: (depth(host, x), x))]:
        group = [k for k in range(n) if host[k] == h]
        solids = {k: _segments(shapely.Polygon(bounds[k].exterior)) + np.tile(shift[k], 2) for k in group}
        if h is None:
            x1, y1, x2, y2 = usable
            walls = [_segments(shapely.box(x1, y1, x2, y2), False), *(_segments(z) for z in layout.sheet.zones)]
        else:
            # the hole a piece lies in, smaller by the clearance
            walls = [_segments(g, False) + np.tile(shift[h], 2) for r in bounds[h].interiors for g in shapely.get_parts(shapely.buffer(shapely.Polygon(r), -clearance, quad_segs=64))]
        fat = {k: _segments(shapely.buffer(shapely.Polygon(bounds[k].exterior), gap, quad_segs=64)) + np.tile(shift[k], 2) if gap else solids[k] for k in group}
        for _ in range(ROUNDS):
            moved = 0.0
            for side in towards:
                quarter = SIDES[side]
                spin = lambda a: _spun(a, quarter)
                turned, wide, fixed = {k: spin(solids[k]) for k in group}, {k: spin(fat[k]) for k in group}, [spin(w) for w in walls]
                for k in sorted(group, key=lambda k: (turned[k][:, 1::2].min(), turned[k][:, 0::2].min(), k)):
                    fall = min((_fall(turned[k], o) for o in (*fixed, *(wide[i] for i in group if i != k))), default=math.inf)
                    if not STILL < fall < math.inf: continue
                    turned[k] = turned[k] - (0, fall, 0, fall); wide[k] = wide[k] - (0, fall, 0, fall)
                    d = _spun(np.array([[0.0, -fall, 0.0, 0.0]]), -quarter)[0, :2]
                    solids[k] = solids[k] + np.tile(d, 2); fat[k] = fat[k] + np.tile(d, 2)
                    for i in (k, *inside(k)): shift[i] += d
                    moved = max(moved, fall)
            if moved <= STILL: break
    pieces = [Piece(p.name, p.shape, replace(p.at, x=p.at.x + float(d[0]), y=p.at.y + float(d[1]))) for p, d in zip(layout.pieces, shift)]
    new = validate(Layout(layout.sheet, pieces), profile)
    return new if new.valid else report


def depth(host, k) -> int: return 0 if host[k] is None else 1 + depth(host, host[k])
def _under(host, i, k) -> bool: return host[i] is not None and (host[i] == k or _under(host, host[i], k))


def _segments(p: shapely.Polygon, solid: bool = True) -> np.ndarray:
    """The edges of the outline, n x 4, what is solid on their left: the inside, or everything around it."""
    c = shapely.get_coordinates(shapely.orient_polygons(shapely.Polygon(p.exterior), exterior_cw=not solid))
    return np.hstack([c[:-1], c[1:]])


def _spun(a: np.ndarray, quarter: int) -> np.ndarray:
    """Turned by quarter turns, exactly: left comes down with one."""
    x, y = a[:, 0::2], a[:, 1::2]
    u, v = ((x, y), (-y, x), (-x, -y), (y, -x))[quarter % 4]
    return np.stack([u, v], -1).reshape(-1, 4)


def _fall(a: np.ndarray, b: np.ndarray) -> float:
    """How far a can go straight down before it meets b: the undersides of a against the tops of b. Edges that only run past
    each other do not meet."""
    a, b = a[a[:, 2] - a[:, 0] > 0], b[b[:, 0] - b[:, 2] > 0]
    i, k = np.nonzero(np.minimum(a[:, 2, None], b[:, 0]) - np.maximum(a[:, 0, None], b[:, 2]) > STILL)
    if not len(i): return math.inf
    p, q = a[i], b[k]
    lo, hi = np.maximum(p[:, 0], q[:, 2]), np.minimum(p[:, 2], q[:, 0])
    height = lambda s, x: s[:, 1] + (s[:, 3] - s[:, 1]) * (x - s[:, 0]) / (s[:, 2] - s[:, 0])
    way = np.minimum(height(p, lo) - height(q, lo), height(p, hi) - height(q, hi))
    way = way[way >= -SUNK]                                                   # the rest of b lies above a
    return max(float(way.min()), 0.0) if len(way) else math.inf
