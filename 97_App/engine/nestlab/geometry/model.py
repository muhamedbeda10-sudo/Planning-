"""Canonical drawing geometry (capability G1).

Every later capability reads drawings through these types only. Lengths are millimetres, angles are degrees measured
counter-clockwise, everything lies in the world XY plane. Curves stay exact: an arc is an arc, never a chain of chords.
The types hold what the file says and nothing else: no repair, no judgement about what is cut. The only allowances are
for number noise: a full turn written rounded up (`_turn`) and a bulge too flat to be an arc (`FLAT_BULGE`)."""
from __future__ import annotations
import math
from collections import Counter
from dataclasses import dataclass, fields
from typing import ClassVar

Point = tuple[float, float]
BBox = tuple[float, float, float, float]          # min x, min y, max x, max y


@dataclass(frozen=True, slots=True)
class Meta:
    """Where an entity came from. layer, linetype and color are the EFFECTIVE values (BYLAYER and BYBLOCK resolved).
    handle is the handle of the model-space entity in the source file; block_path names the blocks it was expanded from."""
    layer: str = '0'
    linetype: str = 'CONTINUOUS'
    color: int = 7
    handle: str = ''
    block_path: tuple[str, ...] = ()


FLAT_BULGE = 1e-8                        # below it the bow is under 0.00002 mm on 3 m and the arc's huge radius would cost more digits


def _turn(angle: float, full: float) -> float:
    """The part of a full turn an arc covers, above 0. A file that writes the full turn rounded a little up (6.28319)
    means the full turn, not the tiny rest."""
    return full if 0.0 <= angle - full <= full * 1e-6 else angle % full or full


@dataclass(frozen=True, slots=True)
class Line:
    kind: ClassVar[str] = 'LINE'
    start: Point
    end: Point
    meta: Meta = Meta()


@dataclass(frozen=True, slots=True)
class Circle:
    kind: ClassVar[str] = 'CIRCLE'
    center: Point
    radius: float
    meta: Meta = Meta()


@dataclass(frozen=True, slots=True)
class Arc:
    """Counter-clockwise from start_angle to end_angle (degrees)."""
    kind: ClassVar[str] = 'ARC'
    center: Point
    radius: float
    start_angle: float
    end_angle: float
    meta: Meta = Meta()

    @property
    def sweep(self) -> float:
        return _turn(self.end_angle - self.start_angle, 360.0)

    def point(self, angle: float) -> Point:
        a = math.radians(angle)
        return (self.center[0] + self.radius * math.cos(a), self.center[1] + self.radius * math.sin(a))

    @property
    def start(self) -> Point: return self.point(self.start_angle)

    @property
    def end(self) -> Point: return self.point(self.end_angle)


@dataclass(frozen=True, slots=True)
class Polyline:
    """vertices = (x, y, bulge). The bulge belongs to the segment that starts at the vertex: tan(included angle / 4),
    positive = the segment turns counter-clockwise. closed adds the segment from the last vertex to the first."""
    kind: ClassVar[str] = 'POLYLINE'
    vertices: tuple[tuple[float, float, float], ...]
    closed: bool = False
    meta: Meta = Meta()

    def directed_segments(self) -> tuple[tuple[Line | Arc, bool], ...]:
        """The polyline as exact lines and arcs, in order, each with a flag: True = the polyline runs through it
        backwards. An arc is always stored counter-clockwise, so the arc of a negative bulge is run backwards."""
        v = self.vertices
        pairs = list(zip(v, v[1:])) + ([(v[-1], v[0])] if self.closed and len(v) > 1 else [])
        out = []
        for (x1, y1, b), (x2, y2, _) in pairs:
            if (x1, y1) == (x2, y2): continue
            if abs(b) < FLAT_BULGE: out.append((Line((x1, y1), (x2, y2), self.meta), False))
            else: out.append((bulge_arc((x1, y1), (x2, y2), b, self.meta), b < 0.0))
        return tuple(out)

    def segments(self) -> tuple[Line | Arc, ...]:
        return tuple(s for s, _ in self.directed_segments())


@dataclass(frozen=True, slots=True)
class Ellipse:
    """point(t) = center + major * cos t + minor * sin t, minor = major turned +90 degrees and scaled by ratio.
    start_param and end_param are in radians, counter-clockwise (the DXF definition); 0 .. 2 pi is the full ellipse."""
    kind: ClassVar[str] = 'ELLIPSE'
    center: Point
    major: Point
    ratio: float
    start_param: float = 0.0
    end_param: float = math.tau
    meta: Meta = Meta()

    @property
    def minor(self) -> Point: return (-self.major[1] * self.ratio, self.major[0] * self.ratio)

    @property
    def span(self) -> float:
        """Parameter range actually drawn, in radians (a full ellipse is 2 pi)."""
        return _turn(self.end_param - self.start_param, math.tau)

    def point(self, t: float) -> Point:
        (cx, cy), (ax, ay), (bx, by) = self.center, self.major, self.minor
        return (cx + ax * math.cos(t) + bx * math.sin(t), cy + ay * math.cos(t) + by * math.sin(t))


@dataclass(frozen=True, slots=True)
class Spline:
    """A B-spline exactly as the file defines it: control points, knots and weights, and / or fit points with their
    end tangents (directions; None when the file gives none)."""
    kind: ClassVar[str] = 'SPLINE'
    degree: int
    control_points: tuple[Point, ...] = ()
    knots: tuple[float, ...] = ()
    weights: tuple[float, ...] = ()
    fit_points: tuple[Point, ...] = ()
    closed: bool = False
    start_tangent: Point | None = None
    end_tangent: Point | None = None
    meta: Meta = Meta()


@dataclass(frozen=True, slots=True)
class Text:
    kind: ClassVar[str] = 'TEXT'
    insert: Point
    height: float
    rotation: float
    text: str
    meta: Meta = Meta()


Entity = Line | Circle | Arc | Polyline | Ellipse | Spline | Text


_ANNOTATION = {'DIMENSION', 'ARC_DIMENSION', 'LARGE_RADIAL_DIMENSION', 'HATCH', 'POINT', 'LEADER', 'MULTILEADER', 'MLEADER',
               'TOLERANCE', 'TEXT', 'MTEXT', 'ATTRIB', 'ATTDEF', 'VIEWPORT', 'IMAGE', 'WIPEOUT', 'OLE2FRAME', 'ACAD_TABLE'}


@dataclass(frozen=True, slots=True)
class Unsupported:
    """An entity of the file that the model does not hold. It is listed, never dropped silently.
    code says why, for programs: not_held (a type outside the model: hatch, dimension, point, ...), tilted_plane,
    no_points, not_2d, missing_block, too_deep, not_expanded (inside a block, refused by the expansion).
    reason is the same in words, with the detail."""
    dxftype: str
    code: str
    reason: str
    meta: Meta = Meta()

    @property
    def annotation(self) -> bool:
        """True for types that describe a drawing and are never part of a contour."""
        return self.dxftype in _ANNOTATION


@dataclass(frozen=True, slots=True)
class Note:
    """Something the reader did that the user of the drawing must know. code is for programs: unit_assumed,
    z_dropped, recovered, unknown_layer, unequal_scale, empty_block, curve_fit_polyline, converter_exit."""
    code: str
    text: str


@dataclass(frozen=True, slots=True)
class Drawing:
    source: str                               # file name
    sha256: str                               # of the file as given (the DWG, not its converted copy)
    source_format: str                        # 'DXF' or 'DWG'
    dxf_version: str
    reader: str                               # tools that read it, with versions
    unit: str                                 # unit of the file ('mm', 'in', ...); the entities are always in mm
    unit_stated: bool                         # False = the file names no unit and `unit` was assumed
    unit_factor: float                        # file unit -> mm, already applied
    entities: tuple[Entity, ...]
    unsupported: tuple[Unsupported, ...]
    source_counts: dict[str, int]             # model-space entities of the file by DXF type, before block expansion
    layers: dict[str, tuple[str, int]]        # layer -> (linetype, color)
    warnings: tuple[Note, ...] = ()
    dwg_check: str = ''                       # DWG only: 'equal', 'differs' or 'not_checked' against a second DWG reader
    dwg_check_detail: str = ''

    def counts(self) -> dict[str, int]:
        return dict(sorted(Counter(e.kind for e in self.entities).items()))

    def unsupported_counts(self) -> dict[str, int]:
        return dict(sorted(Counter(f'{u.dxftype} ({u.code})' for u in self.unsupported).items()))

    def has(self, code: str) -> bool:
        return any(n.code == code for n in self.warnings)

    def bbox(self) -> BBox | None:
        return union_bbox(bbox(e) for e in self.entities if e.kind != 'TEXT')


# ------------------------------------------------------------------ exact helpers
def bulge_arc(p1: Point, p2: Point, bulge: float, meta: Meta = Meta()) -> Arc:
    """The arc of a polyline segment from p1 to p2 with the given bulge (not 0)."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    k = (1.0 - bulge * bulge) / (4.0 * bulge)            # centre = chord middle + k * (chord turned +90 degrees)
    c = ((p1[0] + p2[0]) / 2.0 - dy * k, (p1[1] + p2[1]) / 2.0 + dx * k)
    r = math.hypot(p1[0] - c[0], p1[1] - c[1])
    a1 = math.degrees(math.atan2(p1[1] - c[1], p1[0] - c[0])) % 360.0
    a2 = math.degrees(math.atan2(p2[1] - c[1], p2[0] - c[0])) % 360.0
    return Arc(c, r, a1, a2, meta) if bulge > 0 else Arc(c, r, a2, a1, meta)


def _arc_extremes(a: Arc) -> list[Point]:
    """The left, right, top and bottom points of the circle that lie on the arc (exact: no trigonometry)."""
    (cx, cy), r, start, sweep = a.center, a.radius, a.start_angle % 360.0, a.sweep
    quadrant = ((0.0, (cx + r, cy)), (90.0, (cx, cy + r)), (180.0, (cx - r, cy)), (270.0, (cx, cy - r)))
    return [p for angle, p in quadrant if (angle - start) % 360.0 <= sweep]


def bbox(e: Entity) -> BBox:
    """Exact bounding box. A spline: the box of its control points, which always contains the curve; one given by fit
    points only: the box of those points, which the curve may leave between them."""
    if isinstance(e, Line): pts = [e.start, e.end]
    elif isinstance(e, Circle):
        (x, y), r = e.center, e.radius
        return (x - r, y - r, x + r, y + r)
    elif isinstance(e, Arc): pts = [e.start, e.end] + _arc_extremes(e)
    elif isinstance(e, Polyline):                 # the vertices as stored, plus what each arc segment adds
        pts = [(x, y) for x, y, _ in e.vertices] + [p for s in e.segments() if isinstance(s, Arc) for p in _arc_extremes(s)]
    elif isinstance(e, Ellipse):
        (ax, ay), (bx, by) = e.major, e.minor
        crit = [math.atan2(bx, ax), math.atan2(bx, ax) + math.pi, math.atan2(by, ay), math.atan2(by, ay) + math.pi]
        pts = [e.point(e.start_param), e.point(e.end_param)] + [e.point(t) for t in crit if (t - e.start_param) % math.tau <= e.span]
    elif isinstance(e, Spline): pts = list(e.control_points or e.fit_points)
    else: pts = [e.insert]
    return _box(pts)


def _box(pts) -> BBox:
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def union_bbox(boxes) -> BBox | None:
    boxes = list(boxes)
    if not boxes: return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


# ------------------------------------------------------------------ comparison (round trip, regression)
def _numbers(v):
    """Every number of a field value, in order (points and vertex tuples flattened)."""
    if isinstance(v, (int, float)) and not isinstance(v, bool): yield float(v)
    elif isinstance(v, tuple):
        for x in v: yield from _numbers(x)


def entity_diff(a: Entity, b: Entity, tol: float = 1e-9, style: bool = True) -> str | None:
    """None when a and b are the same entity within tol (handle and block path are not compared), else the reason.
    style=False compares the geometry only (not layer, linetype, color)."""
    if a.kind != b.kind: return f'{a.kind} != {b.kind}'
    for f in fields(a):
        va, vb = getattr(a, f.name), getattr(b, f.name)
        if f.name == 'meta':
            if style and (va.layer, va.linetype, va.color) != (vb.layer, vb.linetype, vb.color):
                return f'{a.kind} style {(va.layer, va.linetype, va.color)} != {(vb.layer, vb.linetype, vb.color)}'
        elif va is None or vb is None or isinstance(va, (str, bool)):
            if va != vb: return f'{a.kind}.{f.name} {va!r} != {vb!r}'
        else:
            na, nb = list(_numbers(va)), list(_numbers(vb))
            if len(na) != len(nb): return f'{a.kind}.{f.name} has {len(na)} numbers, the other {len(nb)}'
            worst = max((abs(x - y) for x, y in zip(na, nb)), default=0.0)
            if worst > tol: return f'{a.kind}.{f.name} differs by {worst:.3g}'
    return None


def drawing_diff(a: Drawing, b: Drawing, tol: float = 1e-9, style: bool = True) -> list[str]:
    """Differences between the entities of two drawings, compared in order. Empty list = the same."""
    out = [] if len(a.entities) == len(b.entities) else [f'{len(a.entities)} entities != {len(b.entities)}']
    for i, (x, y) in enumerate(zip(a.entities, b.entities)):
        d = entity_diff(x, y, tol, style)
        if d: out.append(f'entity {i}: {d}')
    return out
