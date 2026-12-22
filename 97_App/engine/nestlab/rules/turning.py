"""Capability R4: the ways a part may lie. Two angles at which a part looks the same are one way, not two."""
from __future__ import annotations
import math

import numpy as np
import shapely

from ..geometry.identity import MATCH_TOL
from .layout import Placement, Shape
from .profile import Turning


def orientations(shape: Shape, turning: Turning) -> tuple[tuple[float, bool], ...]:
    """(angle, mirrored) of every allowed way that looks different, the smallest angles first."""
    out: list[tuple[float, bool]] = []
    for way in ((a, m) for m in ((False, True) if turning.mirror else (False,)) for a in turning.listed()):
        if not any(alike(shape, way, w) for w in out): out.append(way)
    return tuple(out)


def alike(shape: Shape, a: tuple[float, bool], b: tuple[float, bool], tol: float = MATCH_TOL) -> bool:
    """The part lies the same both ways, holes included, wherever it is moved to: no point of the one is farther than tol
    from the other."""
    p, q = (_lying(shape, *w) for w in (a, b))
    if any(abs(u - v) > 1.01 * tol for u, v in zip(p.bounds, q.bounds)): return False
    return bool(shapely.buffer(q, tol).covers(p) and shapely.buffer(p, tol).covers(q))


def allowed(shape: Shape, at: Placement, turning: Turning, tol: float) -> str | None:
    """None, or what is wrong: 'turned' or 'mirrored'. An angle is right when no point of the part is off by more than tol."""
    slack = math.degrees(tol / shape.reach)
    near = lambda a: abs(math.remainder(at.angle - a, 360.0)) <= slack
    if (turning.free or any(near(a) for a in turning.listed())) and (turning.mirror or not at.mirrored): return None
    # a way that is not on the list may look like one that is, as exactly as the angle itself is judged
    way = (at.angle, at.mirrored)
    if turning.free: return None if own_mirror_image(shape, tol) else 'mirrored'
    if any(alike(shape, way, (a, m), tol) for m in ((False, True) if turning.mirror else (False,)) for a in turning.listed()): return None
    return 'mirrored' if at.mirrored and not turning.mirror else 'turned'


def own_mirror_image(shape: Shape, tol: float) -> bool:
    """Turned over it can be turned so that it looks as before."""
    ring = shapely.get_coordinates(shape.polygon.exterior)
    points = ring[:-1] - shape.middle
    r, halfway = np.hypot(*points.T), np.hypot(*((ring[1:] + ring[:-1]) / 2 - shape.middle).T)
    if r.max() - halfway.min() <= MATCH_TOL:                                   # round: its holes tell how it lies
        if not shape.polygon.interiors: return True
        points = shapely.get_coordinates(shapely.centroid([shapely.Polygon(h) for h in shape.polygon.interiors])) - shape.middle
        r = np.hypot(*points.T)
        if r.max() <= tol: points, r = points[:0], r[:0]                       # a hole in its very middle tells nothing: tried as it is
    # a point farthest from the middle must come to lie on another such point
    far = points[r >= r.max(initial=0.0) - 2 * MATCH_TOL]
    heading = np.degrees(np.arctan2(far[:, 1], far[:, 0])) if len(far) else np.zeros(1)
    return any(alike(shape, (0.0, True), (float(180.0 - h - heading[0]), False), tol) for h in heading)


def _lying(shape: Shape, angle: float, mirrored: bool) -> shapely.Polygon:
    return shapely.transform(shape.polygon, lambda xy: Placement(0.0, 0.0, angle, mirrored).motion(xy - shape.middle))
