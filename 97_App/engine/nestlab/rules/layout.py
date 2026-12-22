"""What is laid where: a sheet, and pieces at rigid placements. Nothing in here judges."""
from __future__ import annotations
import math
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import cached_property

import numpy as np
import shapely

from ..geometry.faces import polygon
from ..geometry.identity import Motion
from ..geometry.model import Line
from ..geometry.parts import Part
from ..geometry.tessellate import outer_bound
from ..geometry.topology import Loop
from .profile import Margins, Turning

CHORD = 0.0005                           # mm: how far the polygon of a shape may be from its true curves


@dataclass(frozen=True)
class Shape:
    """One part as it is drawn. polygon: with holes, within CHORD of the true contour. straight: its straight edges,
    n x 4 (x1, y1, x2, y2), the material on the left."""
    name: str
    polygon: shapely.Polygon
    straight: np.ndarray = field(repr=False, compare=False)
    turning: Turning | None = None                   # None = as the profile says
    closed_holes: frozenset[int] = frozenset()       # holes, by position, that must stay empty
    stock: object = None                             # material and thickness; None = not told
    part: Part | None = field(default=None, repr=False, compare=False)      # the exact curves; None = known by its points only

    def __post_init__(self):
        if not isinstance(self.polygon, shapely.Polygon) or self.polygon.is_empty or not self.polygon.is_valid: raise ValueError(f'{self.name}: not a sound outline')
        if not np.isfinite(shapely.get_coordinates(self.polygon)).all(): raise ValueError(f'{self.name}: an outline needs finite numbers')
        if any(not 0 <= k < len(self.polygon.interiors) for k in self.closed_holes): raise ValueError(f'{self.name}: it has no such hole')

    @classmethod
    def of(cls, name: str, part: Part, **more) -> 'Shape':
        """A part of G3. Loose pieces inside its holes are not part of it and are left out."""
        shell, *holes = (polygon(l, 10 * CHORD) for l in (part.outline, *part.holes))
        straight = [r for l, solid in ((part.outline, True), *((h, False) for h in part.holes)) for r in _straight(l, solid)]
        return cls(name, shapely.orient_polygons(shapely.Polygon(shell.exterior, [h.exterior for h in holes])), np.array(straight, float).reshape(-1, 4), part=part, **more)

    @classmethod
    def of_polygon(cls, name: str, shape: shapely.Polygon, **more) -> 'Shape':
        """A shape known only by its points: every edge counts as straight, the chords of an arc too."""
        shape = shapely.orient_polygons(shape)                    # outline counter-clockwise, holes clockwise: material on the left
        rows = [np.hstack([p[:-1], p[1:]]) for p in (shapely.get_coordinates(r) for r in (shape.exterior, *shape.interiors))]
        return cls(name, shape, np.vstack(rows), **more)

    @cached_property
    def bound(self) -> shapely.Polygon:
        """For an engine: a polygon with few points that holds all of the part (G8)."""
        return self.polygon if self.part is None else outer_bound(self.part).polygon

    @cached_property
    def hole_sizes(self) -> tuple[float, ...]:
        """For each hole the smaller side of the smallest box around it."""
        out = []
        for h in self.polygon.interiors:
            p = shapely.get_coordinates(shapely.minimum_rotated_rectangle(shapely.Polygon(h)))
            out.append(float(min(math.dist(p[0], p[1]), math.dist(p[1], p[2]))))
        return tuple(out)

    @cached_property
    def middle(self) -> np.ndarray:
        """Middle of the outline."""
        c = shapely.Polygon(self.polygon.exterior).centroid
        return np.array([c.x, c.y])

    @cached_property
    def reach(self) -> float:
        """mm from the middle to the farthest point: a wrong angle moves nothing by more than reach x angle."""
        return float(np.hypot(*(shapely.get_coordinates(self.polygon.exterior) - self.middle).T).max())


def _straight(loop: Loop, solid: bool) -> Iterable[tuple[float, float, float, float]]:
    for e in loop.edges:
        if isinstance(e.segment, Line) and e.start != e.end: yield (*e.start, *e.end) if solid else (*e.end, *e.start)


@dataclass(frozen=True, slots=True)
class Placement:
    """Turned over first (x becomes -x) if mirrored, then turned by angle (degrees, counter-clockwise) round the origin of
    the drawing, then moved by x, y. Never stretched: there is no way to say it."""
    x: float
    y: float
    angle: float = 0.0
    mirrored: bool = False

    def __post_init__(self):
        if not all(math.isfinite(v) for v in (self.x, self.y, self.angle)): raise ValueError(f'a placement needs finite numbers, not {self!r}')

    @property
    def motion(self) -> Motion: return Motion(math.radians(self.angle % 360.0), (self.x, self.y), self.mirrored)


@dataclass(frozen=True)
class Piece:
    name: str                            # one name for each piece on the sheet
    shape: Shape
    at: Placement

    @cached_property
    def polygon(self) -> shapely.Polygon: return shapely.transform(self.shape.polygon, self.at.motion)

    @cached_property
    def straight(self) -> np.ndarray:
        """As in Shape, where they lie on the sheet; turned over, the ends change places so that the material stays left."""
        p = self.at.motion(self.shape.straight.reshape(-1, 2)).reshape(-1, 4)
        return p[:, [2, 3, 0, 1]] if self.at.mirrored else p


@dataclass(frozen=True)
class Sheet:
    """Lies from 0, 0 to length, width. zones: places on it that no part may use (a clamp, a cut-out of a remnant)."""
    length: float
    width: float
    zones: tuple[shapely.Polygon, ...] = ()
    stock: object = None

    def __post_init__(self):
        if not all(0 < v < math.inf for v in (self.length, self.width)): raise ValueError(f'a sheet needs a length and a width above 0, not {self.length!r} x {self.width!r}')
        if any(not z.is_valid or z.is_empty for z in self.zones): raise ValueError('a zone is not a sound outline')

    def usable(self, margins: Margins) -> shapely.Geometry:
        """Where parts may lie: the sheet without its margins and zones. Empty where the margins leave nothing."""
        x1, y1, x2, y2 = margins.left, margins.bottom, self.length - margins.right, self.width - margins.top
        if x1 >= x2 or y1 >= y2: return shapely.Polygon()
        return shapely.box(x1, y1, x2, y2).difference(shapely.union_all(self.zones)) if self.zones else shapely.box(x1, y1, x2, y2)


@dataclass(frozen=True)
class Layout:
    sheet: Sheet
    pieces: tuple[Piece, ...]

    def __post_init__(self):
        object.__setattr__(self, 'pieces', tuple(self.pieces))
        names = [p.name for p in self.pieces]
        if len(set(names)) < len(names): raise ValueError('two pieces have the same name')
