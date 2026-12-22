"""How large a part is when it is turned."""
from __future__ import annotations

import numpy as np
import shapely


def least_width(p: shapely.Polygon) -> float:
    """Between two parallel lines, over all directions: what is narrower lets it through in no way."""
    return float(min(sizes(p, edge_angles(p))[:, 1], default=0.0))


def edge_angles(p: shapely.Polygon) -> np.ndarray:
    """The turns, in degrees, that lay an edge of its hull flat."""
    d = np.diff(shapely.get_coordinates(shapely.convex_hull(p)), axis=0)
    return -np.degrees(np.arctan2(d[:, 1], d[:, 0]))


def sizes(p: shapely.Polygon, angles) -> np.ndarray:
    """The box around it at each of these angles: (n, 2)."""
    c, a = shapely.get_coordinates(shapely.convex_hull(p)), np.radians(np.asarray(angles, dtype=float))[:, None]
    x, y = c[:, 0] * np.cos(a) - c[:, 1] * np.sin(a), c[:, 0] * np.sin(a) + c[:, 1] * np.cos(a)
    return np.stack([np.ptp(x, axis=1), np.ptp(y, axis=1)], axis=1)
