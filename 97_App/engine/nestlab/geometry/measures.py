"""Capability G4: is a part's geometry sound, and what are its numbers.

    sheet = measure(recognise(connect(read_drawing('part.dxf'))))

A part with a defect gets no numbers at all, only the reason and the place. The numbers of a sound part come from the
exact curves. Whether the drawing was read as the draughtsman meant it is another question: that is `Part.certain`
(capability G3). A thin or narrow place is a warning, and only against a limit the caller gives: there is no built-in one."""
from __future__ import annotations
import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field

import numpy as np
import shapely

from .curves import ends, pieces
from .faces import chord_polygon, polygon
from .model import Arc, Ellipse, Line, Point
from .parts import Finding, Part, Recognition
from .topology import Loop
from .widths import Place, narrowest

DEFECTS = {'not_closed': 'the ends of a contour do not meet',
           'crosses_itself': 'a contour crosses itself',
           'contact': 'two contours of the part touch or cross',
           'hole_outside': 'a hole lies outside the outline',
           'hole_in_hole': 'a hole lies inside another hole',
           'overlap': 'the outline overlaps the outline of something else that is drawn'}
WARNINGS = {'thin_material': 'the narrowest material of the part is below the limit given; other places may be too',
            'narrow_opening': 'the narrowest hole, slot or notch of the part is below the limit given; others may be too'}


@dataclass(frozen=True, slots=True)
class Box:
    """The rectangle of smallest area around the outline."""
    length: float                        # mm, the longer side
    width: float
    angle: float                         # degrees, direction of the longer side, 0 <= angle < 180
    corners: tuple[Point, ...]


@dataclass(frozen=True, slots=True)
class Measures:
    """Lengths in mm, areas in mm2, of the part as drawn."""
    outer_area: float
    net_area: float                      # without the holes; islands are not added back
    perimeter: float                     # of the outline
    holes_length: float                  # of all hole contours
    islands_length: float                # of the contours inside holes; not in cut_length
    width: float                         # along x as drawn
    height: float                        # along y as drawn
    box: Box
    holes: int
    material: Place | None               # narrowest material; None = no two sides face each other
    opening: Place | None                # narrowest hole, slot or notch

    @property
    def cut_length(self) -> float: return self.perimeter + self.holes_length


@dataclass(frozen=True, slots=True)
class Checked:
    part: Part
    measures: Measures | None            # None = the part has a defect
    defects: tuple[Finding, ...] = ()
    warnings: tuple[Finding, ...] = ()

    @property
    def valid(self) -> bool: return not self.defects


@dataclass(frozen=True, slots=True)
class MeasureSheet:
    recognition: Recognition
    parts: tuple[Checked, ...]           # in the order of Recognition.parts
    limits: dict[str, float | None] = field(default_factory=dict)

    @property
    def valid(self) -> bool: return all(c.valid for c in self.parts)

    def counts(self) -> dict[str, int]:
        return dict(sorted(Counter(f.code for c in self.parts for f in c.defects + c.warnings).items()))


def measure(recognition: Recognition, min_material: float | None = None, min_opening: float | None = None) -> MeasureSheet:
    """min_material, min_opening: mm; a narrower place gives a warning. None = no warning."""
    limits = {'min_material': min_material, 'min_opening': min_opening}
    for name, value in limits.items():
        if value is not None and not 0 < value < math.inf: raise ValueError(f'{name} must be a number above 0, not {value!r}')
    tol, out = recognition.topology.snap_tol, []
    overlaps = _overlaps([*recognition.parts, *recognition.small], tol)
    for n, part in enumerate(recognition.parts):
        shapes = [polygon(l, tol) for l in part.loops()] if all(l.edges for l in part.loops()) else []
        defects = [Finding(code, point, size, n) for code, point, size in [*_defects(part, shapes, tol), *overlaps[n]]]
        if defects: out.append(Checked(part, None, tuple(defects))); continue
        m = _measures(part, shapes, tol)
        warnings = [Finding(code, _middle(place), place.size, n) for code, place, limit in
                    (('thin_material', m.material, min_material), ('narrow_opening', m.opening, min_opening)) if place and limit and place.size < limit]
        out.append(Checked(part, m, (), tuple(warnings)))
    return MeasureSheet(recognition, tuple(out), limits)


def _middle(p: Place) -> Point: return (p.a[0] + p.b[0]) / 2, (p.a[1] + p.b[1]) / 2


# ---------------------------------------------------------------------- is the geometry sound
def _defects(part: Part, shapes: list[shapely.Polygon], tol: float) -> list[tuple[str, Point, float]]:
    """(code, place, size) of everything that makes the numbers of the part meaningless."""
    loops, out = part.loops(), []
    for l in loops:
        if not l.edges: return [('not_closed', (0.0, 0.0), 0.0)]
        gap, where = max((math.dist(e.end, f.start), e.end) for e, f in zip(l.edges, l.edges[1:] + l.edges[:1]))
        if gap > tol * 1.000001: out.append(('not_closed', where, gap))
        elif not l.simple or not _sound(l, tol): out.append(('crosses_itself', l.edges[0].start, 0.0))
    if out: return out
    rings = [s.exterior for s in shapes]
    for i, j in zip(*shapely.STRtree(rings).query(rings, predicate='dwithin', distance=tol)):
        if i < j:
            a, b = shapely.shortest_line(rings[i], rings[j]).coords
            out.append(('contact', ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), math.dist(a, b)))
    if out: return out
    # the contours keep clear of each other, so one point of a hole says where all of it lies
    outer, holes = shapes[0], shapes[1:1 + len(part.holes)]
    for k, h in enumerate(holes):
        p = shapely.Point(h.exterior.coords[0])
        if not outer.contains(p): out.append(('hole_outside', (p.x, p.y), 0.0))
        elif any(o.contains(p) for m, o in enumerate(holes) if m != k): out.append(('hole_in_hole', (p.x, p.y), 0.0))
    return out


def _sound(loop: Loop, tol: float) -> bool:
    """G2 lets a contour cross itself within a few tolerances of a corner: such a speck is not a defect."""
    return chord_polygon(loop, tol).is_valid or abs(polygon(loop, tol).area - loop.area) <= 2 * tol * loop.length


def _overlaps(parts: list[Part], tol: float) -> list[list[tuple[str, Point, float]]]:
    """For each part the outlines that cover some of it. A shared edge is no overlap."""
    out = [[] for _ in parts]
    usable = [n for n, p in enumerate(parts) if p.outline.edges and p.outline.simple]
    shapes = np.array([polygon(parts[n].outline, tol) for n in usable], object)
    for i, j in zip(*shapely.STRtree(shapes).query(shapes, predicate='intersects')):
        if i == j: continue
        common, less = shapes[i].intersection(shapes[j]), min(shapes[i].length, shapes[j].length)
        if common.area > 2 * tol * less:
            p = common.representative_point()
            out[usable[i]].append(('overlap', (p.x, p.y), 0.0))
    return out


# ---------------------------------------------------------------------- the numbers
def _measures(part: Part, shapes: list[shapely.Polygon], tol: float) -> Measures:
    x1, y1, x2, y2 = part.outline.bbox
    islands = part.loops()[1 + len(part.holes):]
    material, opening = narrowest(part.outline, list(part.holes), islands, shapes, tol)
    total = lambda loops: math.fsum(l.length for l in loops)
    return Measures(part.outline.area, part.net_area, part.outline.length, total(part.holes), total(islands), x2 - x1, y2 - y1,
                    smallest_box(part.outline, shapes[0], tol), len(part.holes), material, opening)


def smallest_box(loop: Loop, shape: shapely.Polygon, tol: float) -> Box:
    """Along the axes where that is as good as any other direction."""
    reach = _reach([p for e in loop.edges for p in ([e.segment] if isinstance(e.segment, Ellipse) else pieces(e.segment, tol))])

    def size(angle):
        """Extent along the direction and across it."""
        sides = np.stack([reach(angle + k * math.pi / 2) for k in range(4)])
        return sides[0] + sides[2], sides[1] + sides[3], sides

    def area(angle): a, b, _ = size(np.array([angle])); return float(a[0] * b[0])

    # round a shape of straight sides the smallest box lies along one of them; with arcs it may lie between two chords
    ring = np.array(shape.convex_hull.exterior.coords)
    step = np.diff(ring, axis=0)
    angles = np.unique(np.append(np.arctan2(step[:, 1], step[:, 0]) % (math.pi / 2), 0.0))
    a, b, _ = size(angles)
    around = np.concatenate([[angles[-1] - math.pi / 2], angles, [angles[0] + math.pi / 2]])
    options = [(area(0.0) * (1 - 1e-9), 0.0)]
    for k in np.argsort(a * b, kind='stable')[:4]:
        options.append((float(a[k] * b[k]), float(angles[k])))
        for lo, hi in ((around[k], around[k + 1]), (around[k + 1], around[k + 2])): options.append(_lowest(area, lo, hi))
    angle = min(options)[1]
    along, across, sides = (v[..., 0] for v in size(np.array([angle])))
    x, y = np.array([math.cos(angle), math.sin(angle)]), np.array([-math.sin(angle), math.cos(angle)])
    corners = tuple((float(p[0]), float(p[1])) for p in (-x * sides[2] - y * sides[3], x * sides[0] - y * sides[3], x * sides[0] + y * sides[1], -x * sides[2] + y * sides[1]))
    if across > along * (1 + 1e-12): along, across, angle = across, along, angle + math.pi / 2
    return Box(float(along), float(across), math.degrees(angle) % 180.0, corners)


def _reach(curves: Iterable[Line | Arc | Ellipse]):
    """How far the curves reach in a direction (an array of angles), exact."""
    points = np.array([p for c in curves for p in ends(c)])
    # an arc or ellipse as centre + a cos t + b sin t, from t0 over a span
    rows = [(*c.center, *c.major, *c.minor, c.start_param, c.span) if isinstance(c, Ellipse) else
            (*c.center, c.radius, 0.0, 0.0, c.radius, math.radians(c.start_angle), math.radians(c.sweep)) for c in curves if not isinstance(c, Line)]
    bent = np.array(rows).reshape(-1, 8)

    def reach(angle):
        cos, sin = np.cos(angle)[:, None], np.sin(angle)[:, None]
        best = (points[:, 0] * cos + points[:, 1] * sin).max(1)
        if len(bent):
            middle, a, b = (bent[:, k] * cos + bent[:, k + 1] * sin for k in (0, 2, 4))
            on = (np.arctan2(b, a) - bent[:, 6]) % math.tau <= bent[:, 7]
            best = np.maximum(best, np.where(on, middle + np.hypot(a, b), -np.inf).max(1))
        return best
    return reach


def _lowest(f, lo: float, hi: float) -> tuple[float, float]:
    """(value, place) of the lowest point of f between lo and hi (golden section)."""
    g = (math.sqrt(5) - 1) / 2
    a, b = hi - g * (hi - lo), lo + g * (hi - lo)
    fa, fb = f(a), f(b)
    while hi - lo > 1e-9:
        if fa <= fb: hi, b, fb = b, a, fa; a = hi - g * (hi - lo); fa = f(a)
        else: lo, a, fa = a, b, fb; b = lo + g * (hi - lo); fb = f(b)
    return min((fa, a), (fb, b))
