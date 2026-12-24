"""Capability G2: entities -> closed contours, and a report of everything that does not close.

    topology = connect(read_drawing('part.dxf'))

What it does: joins curve ends that lie within the snap tolerance, follows them into closed loops and open chains, and
lists every defect with its position. What it never does: move a coordinate, close a gap wider than the tolerance, drop
an entity without saying so, or decide what is a part, a hole or a mark (capability G3). Layers and linetypes are not
looked at. The result does not depend on the order of the entities in the file."""
from __future__ import annotations
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, fields, replace

import shapely

from .curves import (BadCurve, Segment, at, crossings, directed_segments_of, distance, ends, extent, is_closed, length, overlap, param,
                     pieces, same_curve, swept_area)
from .model import BBox, Drawing, Ellipse, Line, Point, Polyline, Spline, Unsupported, bbox, union_bbox

SNAP_TOL = 0.01                          # mm: two ends this close are the same point
MAX_SNAP_TOL = 0.1                       # mm: a wider tolerance would join edges that are really apart
REPORT_ABOVE = 0.001                     # mm: joins wider than this are listed

CODES = {'open_end': 'a curve ends here and nothing continues it', 't_junction': 'a curve ends on the side of another one',
         'branch': 'more than two curves meet here', 'self_intersection': 'a contour crosses or touches itself',
         'duplicate': 'the same curve is drawn twice; one copy was set aside', 'overlap': 'two curves share a stretch',
         'zero_length': 'a curve shorter than the tolerance was set aside',
         'snap_chained': 'a row of ends joined into one point that is wider than the tolerance',
         'bad_curve': 'a spline whose definition gives no curve; it was set aside',
         'curve_interpolated': 'a spline given by fit points only: another CAD may draw it slightly differently',
         'snapped': 'ends joined over a small gap'}
_HARMLESS = {'snapped', 'zero_length'}
_CHORDED = (Ellipse, Spline)             # measured for crossings on short chords, not looked at for shared stretches


@dataclass(frozen=True, slots=True)
class Edge:
    """One curve segment of the drawing, in the direction the contour runs. The segment itself is untouched."""
    segment: Segment
    backwards: bool                      # True = the contour runs from the segment's end to its start
    entity: int                          # index in Drawing.entities

    @property
    def start(self) -> Point: return ends(self.segment)[self.backwards]

    @property
    def end(self) -> Point: return ends(self.segment)[not self.backwards]


@dataclass(frozen=True, slots=True)
class Loop:
    """A closed contour, counter-clockwise, starting at its smallest edge (so equal loops compare equal)."""
    edges: tuple[Edge, ...]
    area: float                          # mm2, exact curves; gaps inside the tolerance are closed by a straight line
    length: float                        # mm, of the curves as drawn
    simple: bool                         # False = it crosses or touches itself: the area is then not a real area

    @property
    def bbox(self) -> BBox: return union_bbox(extent(e.segment) for e in self.edges)


@dataclass(frozen=True, slots=True)
class Chain:
    """Connected curves that do not close: exactly two loose ends."""
    edges: tuple[Edge, ...]
    length: float


@dataclass(frozen=True, slots=True)
class Network:
    """Connected curves that meet in branches. Which contours they form is ambiguous, so none is chosen here."""
    edges: tuple[Edge, ...]              # every segment in the direction its entity draws it
    length: float


@dataclass(frozen=True, slots=True)
class Issue:
    code: str                            # a key of CODES
    point: Point
    size: float                          # mm: width of the join, length of the repeated, shared or set-aside curve, or 0.0;
                                         # open_end: distance to the nearest other loose end, 0.0 if there is none
    entities: tuple[int, ...]            # indexes in Drawing.entities; t_junction: the curve that ends comes first

    @property
    def blocks(self) -> bool:
        """True = the drawing is not clean while this is there."""
        return self.code not in _HARMLESS


@dataclass(frozen=True, slots=True)
class Topology:
    drawing: Drawing
    snap_tol: float
    loops: tuple[Loop, ...]              # largest area first
    chains: tuple[Chain, ...]
    networks: tuple[Network, ...]
    set_aside: tuple[Edge, ...]          # duplicates, zero-length curves and splines that define no curve
    issues: tuple[Issue, ...]
    largest_snap: float                  # mm: the widest gap that was joined

    @property
    def not_read(self) -> tuple[Unsupported, ...]:
        """What G1 could not hold and may be part of a contour."""
        return tuple(u for u in self.drawing.unsupported if not u.annotation)

    @property
    def clean(self) -> bool:
        """Every curve was read, belongs to a closed, simple contour, and nothing needs a decision."""
        return not self.not_read and not self.chains and not self.networks and not any(i.blocks for i in self.issues)

    def issue_counts(self) -> dict[str, int]:
        return dict(sorted(Counter(i.code for i in self.issues).items()))


def connect(drawing: Drawing, snap_tol: float = SNAP_TOL, report_above: float = REPORT_ABOVE) -> Topology:
    if not 0.0 < snap_tol <= MAX_SNAP_TOL:
        raise ValueError(f'snap_tol must be above 0 and at most {MAX_SNAP_TOL} mm, not {snap_tol}: '
                         'a wider tolerance joins edges that are really apart')
    return _Connect(drawing, snap_tol, report_above).run()


class _Connect:
    """The steps of connect(). An edge is known by its position in self.edges ("ref"); a path is a list of (ref, turned).
    A unit is a list of refs the drawing itself connects, one curve or one polyline: it is never split."""

    def __init__(self, drawing: Drawing, tol: float, report_above: float):
        self.drawing, self.tol, self.report_above = drawing, tol, report_above
        self.issues: list[Issue] = []
        self.largest_snap = 0.0
        self.edges: list[Edge] = []
        self.lengths: list[float] = []
        self.keys: list[tuple] = []                          # sort key of each edge
        self.aside: set[int] = set()

    def run(self) -> Topology:
        opened, closed = self.read()
        self.index_pieces()
        self.compare()
        self.set_aside_repeats(opened)
        loops, chains, networks = self.follow([u for u in opened if u[0] not in self.aside])
        loops += [[(r, False) for r in u] for u in closed]
        self.set_aside_repeats([[r for r, _ in l] for l in loops])
        loops = [self.loop(l) for l in loops if l[0][0] not in self.aside]
        chains = [self.chain(c) for c in chains]
        networks = [Network(tuple(self.edges[r] for r in sorted(n, key=self.keys.__getitem__)), self.total(n)) for n in networks]
        self.report_overlaps()
        by_edges = lambda item: [sort_key(e.segment) for e in item.edges]
        return Topology(self.drawing, self.tol,
                        tuple(sorted(loops, key=lambda l: (-l.area, by_edges(l)))), tuple(sorted(chains, key=by_edges)),
                        tuple(sorted(networks, key=by_edges)),
                        tuple(self.edges[r] for r in sorted(self.aside, key=self.keys.__getitem__)),
                        tuple(sorted(self.issues, key=lambda i: (i.code, i.point, i.size, i.entities))), self.largest_snap)

    def issue(self, code: str, point: Point, size: float, refs):
        self.issues.append(Issue(code, point, size, tuple(sorted({self.edges[r].entity for r in refs}))))

    def length(self, segment: Segment) -> float:
        try: return length(segment)
        except BadCurve: return math.nan

    def total(self, refs) -> float:
        return math.fsum(self.lengths[r] for r in refs)

    # ------------------------------------------------------------------ reading and comparing
    def read(self) -> tuple[list[list[int]], list[list[int]]]:
        """The units with two ends, and those that are contours by themselves."""
        opened, closed = [], []
        for i, e in enumerate(self.drawing.entities):
            refs = []
            for segment, backwards in directed_segments_of(e):
                refs.append(len(self.edges))
                self.edges.append(Edge(segment, backwards, i))
                self.keys.append((sort_key(segment), e.meta.handle))
                self.lengths.append(self.length(segment))
            if any(math.isnan(self.lengths[r]) for r in refs):
                self.aside.update(refs)
                self.issue('bad_curve', bbox(e)[:2], 0.0, refs)
                continue
            if not refs:
                if isinstance(e, Polyline): self.issues.append(Issue('zero_length', e.vertices[0][:2], 0.0, (i,)))
                continue
            if self.total(refs) <= self.tol:
                self.aside.update(refs)
                self.issue('zero_length', self.edges[refs[0]].start, self.total(refs), refs)
                continue
            if isinstance(e, Spline) and not e.control_points:
                self.issue('curve_interpolated', self.edges[refs[0]].start, 0.0, refs)
            by_itself = e.closed if isinstance(e, Polyline) else is_closed(e)
            (closed if by_itself else opened).append(refs)
        return opened, closed

    def index_pieces(self):
        """Every curve as lines and arcs in one spatial index."""
        self.pieces, self.piece_of = [], []
        for r, e in enumerate(self.edges):
            if r in self.aside: continue
            for p in pieces(e.segment, self.tol):
                self.pieces.append(p); self.piece_of.append(r)
        self.tree = shapely.STRtree(boxes(self.pieces, self.tol))

    def compare(self):
        """Pairs of edges that are the same curve (twins), or that share a stretch (lines, arcs and circles only)."""
        self.twins: dict[int, set[int]] = defaultdict(set)
        self.shared: dict[tuple[int, int], tuple[float, Point]] = {}
        compared = set()
        for a, b in pairs(self.tree):
            ra, rb = sorted((self.piece_of[a], self.piece_of[b]), key=self.keys.__getitem__)
            if ra == rb or (ra, rb) in compared: continue
            compared.add((ra, rb))
            sa, sb = self.edges[ra].segment, self.edges[rb].segment
            if same_curve(sa, sb, self.tol):
                self.twins[ra].add(rb); self.twins[rb].add(ra)
                self.shared[ra, rb] = (self.lengths[ra], at(sa, 0.5))
            elif not isinstance(sa, _CHORDED) and not isinstance(sb, _CHORDED):
                hit = overlap(pieces(sa, self.tol)[0], pieces(sb, self.tol)[0], self.tol)
                if hit and hit[0] > self.tol: self.shared[ra, rb] = hit

    def set_aside_repeats(self, groups: list[list[int]]):
        """Of groups of edges that draw the same curves, keep the first by sort key and set the others aside."""
        group_of = {r: n for n, g in enumerate(groups) for r in g}
        order = sorted(range(len(groups)), key=lambda n: sorted(self.keys[r] for r in groups[n]))
        for n in order:
            mine = groups[n]
            if mine[0] in self.aside: continue
            same = set.intersection(*({group_of[t] for t in self.twins.get(r, ()) if t in group_of} for r in mine)) - {n}
            for m in same:
                if len(groups[m]) != len(mine) or groups[m][0] in self.aside: continue
                self.aside.update(groups[m])
                self.issue('duplicate', at(self.edges[min(mine, key=self.keys.__getitem__)].segment, 0.5), self.total(mine), mine + groups[m])

    def report_overlaps(self):
        for (a, b), (size, point) in self.shared.items():
            if a not in self.aside and b not in self.aside: self.issue('overlap', point, size, (a, b))

    # ------------------------------------------------------------------ connecting
    def follow(self, units: list[list[int]]):
        """Join the ends of the open units and walk through them: paths of loops, paths of chains, refs of networks."""
        tips = [p for u in units for p in (self.edges[u[0]].start, self.edges[u[-1]].end)]     # 2k, 2k + 1 = unit k
        tip_ref = [r for u in units for r in (u[0], u[-1])]
        nodes = clusters(tips, self.tol)
        node_at = {m: members for members in nodes for m in members}
        for members in nodes:
            points, refs = [tips[m] for m in members], [tip_ref[m] for m in members]
            width = max((math.dist(p, q) for i, p in enumerate(points) for q in points[:i]), default=0.0)
            middle = centre(points)
            self.largest_snap = max(self.largest_snap, width)
            if width > self.tol: self.issue('snap_chained', middle, width, refs)
            elif width > self.report_above: self.issue('snapped', middle, width, refs)
            if len(members) > 2: self.issue('branch', middle, width, refs)
        self.report_loose([(tips[m[0]], tip_ref[m[0]]) for m in nodes if len(m) == 1])

        loops, chains, networks, done = [], [], [], set()
        for k in range(len(units)):
            if k in done: continue
            done.add(k)
            group, stack = [], [k]
            while stack:
                g = stack.pop(); group.append(g)
                for other in {m // 2 for tip in (2 * g, 2 * g + 1) for m in node_at[tip]} - done:
                    done.add(other); stack.append(other)
            ours = [tip for g in group for tip in (2 * g, 2 * g + 1)]
            if any(len(node_at[m]) > 2 for m in ours):
                networks.append([r for g in group for r in units[g]])
                continue
            free = [m for m in ours if len(node_at[m]) == 1]
            tip, path = min(free, key=lambda m: tips[m]) if free else 2 * k, []
            for _ in group:                                  # enter a unit at `tip`, leave it at its other end
                refs = units[tip // 2]
                path += [(r, True) for r in reversed(refs)] if tip % 2 else [(r, False) for r in refs]
                out = tip ^ 1
                tip = next((m for m in node_at[out] if m != out), -1)
            (chains if free else loops).append(path)
        return loops, chains, networks

    def report_loose(self, loose: list[tuple[Point, int]]):
        """A loose end on the side of another curve is a t_junction; any other is an open_end with the distance to the
        nearest other loose end, which is the gap to look at."""
        if not loose: return
        dots = shapely.points([p for p, _ in loose])
        others = shapely.STRtree(dots)
        pairs, dist = others.query_nearest(dots, exclusive=True, return_distance=True, all_matches=False)
        gaps = {int(i): float(g) for i, g in zip(pairs[0], dist)}
        for n, (p, ref) in enumerate(loose):
            hits = {self.piece_of[i] for i in self.tree.query(dots[n], predicate='dwithin', distance=self.tol)
                    if self.piece_of[i] != ref and self.piece_of[i] not in self.aside and distance(self.pieces[i], p) <= self.tol}
            if hits:
                own = self.edges[ref].entity
                self.issues.append(Issue('t_junction', p, 0.0, (own, *sorted({self.edges[r].entity for r in hits} - {own}))))
            else: self.issue('open_end', p, gaps.get(n, 0.0), (ref,))

    # ------------------------------------------------------------------ results
    def path_edges(self, path) -> list[Edge]:
        return [replace(self.edges[r], backwards=self.edges[r].backwards != turned) for r, turned in path]

    def chain(self, path) -> Chain:
        self.crosses_itself(path, closed=False)
        return Chain(tuple(self.path_edges(path)), self.total(r for r, _ in path))

    def loop(self, path) -> Loop:
        n = min(range(len(path)), key=lambda i: self.keys[path[i][0]])
        path = path[n:] + path[:n]
        if self.edges[path[0][0]].backwards != path[0][1]: path = _turned(path)        # a fixed direction first, so that
        area = signed_area(self.path_edges(path))                                            # a zero area also gives one answer
        if area < 0: path, area = _turned(path), -area
        return Loop(tuple(self.path_edges(path)), area, self.total(r for r, _ in path), not self.crosses_itself(path, closed=True))

    def crosses_itself(self, path, closed: bool) -> bool:
        """Report every place where the path crosses or touches itself. Two places closer along the path than a few
        tolerances are the ordinary meeting of neighbours, not a crossing."""
        run, starts, position = [], [], 0.0                  # (piece, backwards, ref) in path order; distance along the path
        for (r, _), e in zip(path, self.path_edges(path)):
            ps = pieces(e.segment, self.tol)
            for p in reversed(ps) if e.backwards else ps:
                run.append((p, e.backwards, r)); starts.append(position); position += length(p)

        def along(i, p):
            u = param(run[i][0], p)
            return starts[i] + (1.0 - u if run[i][1] else u) * length(run[i][0])

        def apart(i, j, p):
            d = abs(along(i, p) - along(j, p))
            return min(d, position - d) if closed else d
        found: list[Point] = []
        for i, j in pairs(shapely.STRtree(boxes([p for p, _, _ in run], self.tol))):
            a, b = run[i][0], run[j][0]
            joints = [1.0] * (j - i == 1) + [0.0] * (closed and i == 0 and j == len(run) - 1)      # ends of a where b continues
            for p in crossings(a, b, self.tol):
                if apart(i, j, p) <= 4 * self.tol or any(math.dist(p, q) <= self.tol for q in found): continue
                if any(self.hugs(run[i], run[j], end, p) for end in joints): continue
                found.append(p)
                self.issue('self_intersection', p, 0.0, (run[i][2], run[j][2]))
        return bool(found)

    def hugs(self, one, other, end: float, p: Point) -> bool:
        """Neighbours that leave their common point almost tangent (a fillet) can cut each other a little further on
        while staying within the tolerance of each other all the way: that is drawing noise, not a crossing.
        end = where the common point is on `one`, in travel direction (0.0 its start, 1.0 its end)."""
        (a, backwards, _), b = one, other[0]
        u0, u1 = (1.0 - end if backwards else end), param(a, p)
        return all(distance(b, at(a, u0 + (u1 - u0) * f)) <= self.tol for f in (0.0, 0.25, 0.5, 0.75))


# ---------------------------------------------------------------------- helpers
def sort_key(s: Segment) -> tuple:
    """Sort key made of the numbers of a segment only, never of its place in the file."""
    return (bbox(s), s.kind, tuple(repr(getattr(s, f.name)) for f in fields(s) if f.name != 'meta'))


def _turned(path):
    """The closed path the other way round, still starting with its first edge."""
    return [(r, not turned) for r, turned in path[:1] + path[:0:-1]]


def signed_area(edges: list[Edge]) -> float:
    """Signed area. Coordinates are taken from the contour's own corner: far from the origin digits would be lost."""
    origin = union_bbox(bbox(e.segment) for e in edges)[:2]
    parts = [-swept_area(e.segment, origin) if e.backwards else swept_area(e.segment, origin) for e in edges]
    parts += [swept_area(Line(e.end, f.start), origin) for e, f in zip(edges, edges[1:] + edges[:1])]
    return math.fsum(parts)


def boxes(curves, tol: float):
    if not curves: return []
    x1, y1, x2, y2 = zip(*(bbox(c) for c in curves))
    grow = tol / 2
    return shapely.box([v - grow for v in x1], [v - grow for v in y1], [v + grow for v in x2], [v + grow for v in y2])


def pairs(tree: shapely.STRtree):
    """Positions (i < j) whose boxes touch, in order."""
    if len(tree.geometries) < 2: return []
    left, right = tree.query(tree.geometries)
    return sorted((int(i), int(j)) for i, j in zip(left, right) if i < j)


def centre(points: list[Point]) -> Point:
    return math.fsum(p[0] for p in points) / len(points), math.fsum(p[1] for p in points) / len(points)


def clusters(points: list[Point], tol: float) -> list[list[int]]:
    """Points within tol of each other, directly or through others, as lists of positions."""
    parent = list(range(len(points)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    if points:
        dots = shapely.points(points)
        for i, j in zip(*shapely.STRtree(dots).query(dots, predicate='dwithin', distance=tol)):
            parent[root(int(i))] = root(int(j))
    members: dict[int, list[int]] = {}
    for i in range(len(points)): members.setdefault(root(i), []).append(i)
    return list(members.values())
