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


def alike(shape: Shape, a: tuple[float, bool], b: tuple[float, bool]) -> bool:
    """The part lies the same both ways, holes included, wherever it is moved to."""
    p, q = (_lying(shape, *w) for w in (a, b))
    return len(p.interiors) == len(q.interiors) and all(abs(u - v) <= MATCH_TOL for u, v in zip(p.bounds, q.bounds)) and _apart(p.boundary, q.boundary) <= MATCH_TOL


def allowed(shape: Shape, at: Placement, turning: Turning, tol: float) -> str | None:
    """None, or what is wrong: 'turned' or 'mirrored'. An angle is right when no point of the part is off by more than tol."""
    slack = math.degrees(tol / shape.reach)
    near = lambda a: abs(math.remainder(at.angle - a, 360.0)) <= slack
    if (turning.free or any(near(a) for a in turning.listed())) and (turning.mirror or not at.mirrored): return None
    # a way that is not on the list may look like one that is
    way = (at.angle, at.mirrored)
    if turning.free: return None if own_mirror_image(shape) else 'mirrored'
    if any(alike(shape, way, (a, m)) for m in ((False, True) if turning.mirror else (False,)) for a in turning.listed()): return None
    return 'mirrored' if at.mirrored and not turning.mirror else 'turned'


def own_mirror_image(shape: Shape) -> bool:
    """Turned over it can be turned so that it looks as before."""
    middle, corners = shape.middle, shapely.get_coordinates(shape.polygon.exterior)[:-1]
    holes = shapely.get_coordinates(shapely.centroid([shapely.Polygon(h) for h in shape.polygon.interiors])) if shape.polygon.interiors else corners[:0]
    # one point farthest from the middle must come to lie on another such point: a corner, or a hole of a round part
    for points in (corners, holes):
        v = points - middle
        r = np.hypot(*v.T)
        if len(v) and r.max() > 1.0 and np.ptp(r) > MATCH_TOL: break
        if points is holes and len(v) and r.max() > 1.0: break
    else: return alike(shape, (0.0, True), (0.0, False))                       # round, and so is every hole round its middle
    far = v[r >= r.max() - 2 * MATCH_TOL]
    heading = np.degrees(np.arctan2(far[:, 1], far[:, 0]))
    return any(alike(shape, (0.0, True), (float(180.0 - h - heading[0]), False)) for h in heading)


def _lying(shape: Shape, angle: float, mirrored: bool) -> shapely.Polygon:
    return shapely.transform(shape.polygon, lambda xy: Placement(0.0, 0.0, angle, mirrored).motion(xy - shape.middle))


def _apart(a, b) -> float: return max(shapely.hausdorff_distance(a, b), 0.0)
