"""Capability G3: which contours are parts, which are their holes, and what is not a contour at all.

    recognition = recognise(connect(read_drawing('part.dxf')))

Nested contours are read in turn as part, hole, island. Outlines that G2 could not close alone (lines over each other,
lines running past a corner, an edge shared by two outlines) are completed from the drawn curves only: a line may be cut
where it meets another one, never moved or extended. Everything that is a guess is a Finding, and a part with a finding
is not `certain`. Layer names are never looked at. Nothing is left out: what is no contour is listed in `marks`."""
from __future__ import annotations
import math
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
import shapely

from .curves import at, ends, length, polyline
from .faces import enclosed, polygon
from .model import BBox, Circle, Point, Text
from .topology import CODES, Edge, Loop, Topology, sort_key

PASSED_ON = ('bad_curve', 'curve_interpolated', 'snap_chained')              # G2 defects that G3 does not settle
MIN_PART_AREA = 100.0                    # mm2: a smaller outline standing alone is listed, not made a part
FRAMES = ('auto', 'off', 'all')

FINDINGS = {'completed': 'the outline was put together from lines that branch or overlap',
            'trimmed': 'a line ran past the outline; the tail was left out',
            'shared_edge': 'two outlines share an edge: two parts cut by one line, or one part with a line across',
            'divided': 'lines run across this contour from side to side: a bend line, or several parts',
            'island': 'a contour inside a hole: a letter, a loose piece, or a part of its own',
            'pitch_circle': 'a circle through the centres of three or more holes: taken as the layout line of the holes',
            'possible_frame': 'a rectangle holding contours that have contours inside: a plate, or a frame around parts',
            'dashed': 'drawn with a linetype used for marks: taken as a real contour, it may be a mark',
            'touching': 'a hole shares a stretch with the outline around it: a notch, or a drawing error',
            'crossing': 'two contours cross each other: neither was put inside the other',
            'small': 'an outline standing alone below the smallest part area: not made a part',
            'open_line': 'lines that enclose nothing',
            'not_cut': 'a spline that another line meets on its side: it cannot be cut there',
            'frame': 'taken as a frame, not as a part'} | {code: CODES[code] for code in PASSED_ON}


@dataclass(frozen=True, slots=True)
class Finding:
    code: str                            # a key of FINDINGS
    point: Point
    size: float = 0.0                    # mm: length of the line concerned, where there is one
    part: int | None = None              # position in Recognition.parts; None = belongs to no part


@dataclass(frozen=True, slots=True)
class Part:
    """An outline with its holes. Contours inside a hole are islands: listed, not counted as parts."""
    outline: Loop
    holes: tuple[Loop, ...]
    islands: tuple['Part', ...]
    findings: tuple[str, ...]            # codes, each once

    @property
    def certain(self) -> bool: return not self.findings

    @property
    def net_area(self) -> float: return self.outline.area - sum(h.area for h in self.holes)

    def loops(self) -> list[Loop]:
        return [self.outline, *self.holes, *(l for i in self.islands for l in i.loops())]


@dataclass(frozen=True, slots=True)
class Mark:
    """Curves that belong to no contour."""
    kind: str                            # line, dashed, tail (cut off an outline), repeated (lies on another), pitch_circle
    edge: Edge


@dataclass(frozen=True, slots=True)
class Recognition:
    topology: Topology
    parts: tuple[Part, ...]              # largest outline first
    frames: tuple[Loop, ...]
    small: tuple[Part, ...]              # outlines below the smallest part area
    marks: tuple[Mark, ...]
    findings: tuple[Finding, ...]
    cells: tuple[BBox, ...] = ()         # of the tables among the frames; a border around the drawing is no table

    @property
    def certain(self) -> bool:
        return not self.findings and not self.topology.not_read

    def finding_counts(self) -> dict[str, int]:
        return dict(sorted(Counter(f.code for f in self.findings).items()))


@dataclass(slots=True)
class _Contour:
    loop: Loop
    shape: shapely.Polygon
    codes: set[str]
    shares: frozenset[int] = frozenset()         # positions of contours that share an edge with it

    @property
    def corner(self) -> Point: return self.loop.bbox[:2]


def recognise(topology: Topology, min_part_area: float = MIN_PART_AREA, mark_linetypes: frozenset[str] | None = None,
              frames: str = 'auto') -> Recognition:
    """mark_linetypes: linetypes that suggest a mark; None = every one but CONTINUOUS.
    frames: 'auto' = only a table of rectangles with a text in it; 'off' = never; 'all' = also every outermost rectangle
    around other contours (a sheet outline, a drawing border): not for loose plates, they would be taken as frames too."""
    if mark_linetypes is not None: mark_linetypes = frozenset(name.upper() for name in mark_linetypes)
    if not 0 <= min_part_area < math.inf: raise ValueError(f'min_part_area must be a number of 0 or more, not {min_part_area!r}')
    if frames not in FRAMES: raise ValueError(f'frames must be one of {FRAMES}, not {frames!r}')
    return _Recognise(topology, min_part_area, mark_linetypes, frames).run()


class _Recognise:
    """The steps of recognise(). A contour is known by its position in self.contours."""

    def __init__(self, topology: Topology, min_part_area: float, mark_linetypes, frames: str):
        self.t, self.tol = topology, topology.snap_tol
        self.min_part_area, self.mark_linetypes, self.frames = min_part_area, mark_linetypes, frames
        self.entities = topology.drawing.entities
        self.contours = [_Contour(l, polygon(l, self.tol), set()) for l in topology.loops if l.simple]
        self.marks: list[Mark] = []
        self.uncut: tuple[int, ...] = ()
        self.crossing: list[tuple[int, int]] = []
        self.cells: dict[int, list[shapely.Polygon]] = defaultdict(list)     # contour -> the areas lines divide it into
        self.aside: set[int] = set()                         # frames and pitch circles: contours that hold nothing

    def run(self) -> Recognition:
        self.complete()
        for c in self.contours:
            if any(self.dashed(e) for e in c.loop.edges): c.codes.add('dashed')
        self.nest()
        framed = self.table_frames() if self.frames != 'off' else set()
        table = sorted(tuple(float(v) for v in shape.bounds) for n in framed for shape in self.cells.get(n, [self.contours[n].shape]))
        if self.frames == 'all': framed |= self.outer_rectangles(framed)
        self.set_aside(framed)
        self.set_aside(self.pitch_circles())
        self.compare_neighbours()

        self.children: dict[int | None, list[int]] = defaultdict(list)
        for n in sorted(set(range(len(self.contours))) - self.aside, key=self.order): self.children[self.parent[n]].append(n)
        tops = self.children[None]
        chosen = [n for n in tops if self.contours[n].loop.area >= self.min_part_area]
        small = [n for n in tops if self.contours[n].loop.area < self.min_part_area]
        found = [Finding('frame', self.contours[n].corner) for n in framed] + [Finding('small', self.contours[n].corner) for n in small]
        found += self.findings({n: i for i, n in enumerate(chosen)}, chosen + small)
        codes = defaultdict(set)
        for f in found: codes[f.part].add(f.code)
        return Recognition(self.t, tuple(self.part(n, codes[i]) for i, n in enumerate(chosen)),
                           tuple(self.contours[n].loop for n in sorted(framed, key=self.order)), tuple(self.part(n) for n in small),
                           tuple(sorted(self.marks, key=lambda m: (m.kind, sort_key(m.edge.segment)))),
                           tuple(sorted(found, key=lambda f: (f.code, f.point, f.size, -1 if f.part is None else f.part))), tuple(table))

    def order(self, n: int): return (-self.contours[n].loop.area, [sort_key(e.segment) for e in self.contours[n].loop.edges])

    def dashed(self, e: Edge) -> bool:
        name = self.entities[e.entity].meta.linetype.upper()
        return name not in ('CONTINUOUS', '') if self.mark_linetypes is None else name in self.mark_linetypes

    # ------------------------------------------------------------------ outlines G2 could not close alone
    def complete(self):
        open_lines = [e for group in (self.t.chains, self.t.networks) for x in group for e in x.edges]
        self.marks += [Mark('dashed', e) for e in open_lines if self.dashed(e)]
        lines = [e for e in open_lines if not self.dashed(e)] + [e for l in self.t.loops if not l.simple for e in l.edges]
        if not lines: return
        closed = self.contours
        near = shapely.STRtree([c.shape.exterior for c in closed])
        drawn = [shapely.LineString(polyline(e.segment, self.tol)) for e in lines]
        touched = sorted({int(n) for n in near.query(drawn, predicate='dwithin', distance=2 * self.tol)[1]})
        f = enclosed(lines, self.tol, [e for n in touched for e in closed[n].loop.edges])
        self.uncut = f.uncut

        # an area cut out of a contour that is closed by itself is no new contour: the lines only run across it
        shapes = [polygon(l, self.tol) for l in f.loops]
        drawn_by = [set()] * len(shapes)                     # the entities around an area and all areas joined to it
        for group in _joined(f.neighbours):
            entities = {e.entity for i in group for e in f.loops[i].edges}
            for i in group: drawn_by[i] = entities
        around = [[] for _ in shapes]
        inner = np.array([p.representative_point() for p in shapes], object)
        for i, k in zip(*shapely.STRtree([closed[n].shape for n in touched]).query(inner, predicate='within')):
            if closed[touched[k]].loop.edges[0].entity in drawn_by[i]: around[i].append(touched[k])
        host = [min(sorted(ns), key=lambda n: closed[n].loop.area, default=None) for ns in around]
        for i, h in enumerate(host):
            if h is not None: self.cells[h].append(shapes[i])
        self.cells = {n: cells for n, cells in self.cells.items() if len(cells) > 1}
        for n in self.cells: closed[n].codes.add('divided')
        fresh = [i for i, h in enumerate(host) if h is None]
        place = {i: len(closed) + k for k, i in enumerate(fresh)} | {i: h for i, h in enumerate(host) if h is not None}
        new = [_Contour(f.loops[i], shapes[i], {'completed'}, frozenset(place[m] for m in f.neighbours[i])) for i in fresh]
        self.contours = closed + new
        for k, c in enumerate(new, len(closed)):             # neighbours know each other both ways
            for n in c.shares: self.contours[n].shares |= {k}

        # what is left of the lines
        used = {e.entity for c in new for e in c.loop.edges}
        known = {e.entity for n in touched for e in closed[n].loop.edges}
        across = frozenset().union(*(f.borders[i] for i, h in enumerate(host) if h is not None)).difference(*(f.borders[i] for i in fresh))
        left = [('line', e) for e in f.stretches(across)] + [('repeated', e) for e in f.stretches(f.repeated)]
        left += [('tail' if e.entity in used else 'line', e) for e in f.stretches(f.unused)]
        self.marks += [Mark(kind, e) for kind, e in left if e.entity not in known]

    # ------------------------------------------------------------------ what lies inside what
    def nest(self):
        shapes = [c.shape for c in self.contours]
        shapely.prepare(shapes)
        self.tree = shapely.STRtree(shapes)
        area = [c.loop.area for c in self.contours]
        self.parent: list[int | None] = []
        for n, s in enumerate(shapes):
            around = [int(m) for m in self.tree.query(s) if (area[m], m) > (area[n], n) and self.inside(n, int(m))]
            self.parent.append(min(around, key=lambda m: area[m], default=None))

    def inside(self, n: int, m: int) -> bool:
        a, b = self.contours[n], self.contours[m]
        if b.shape.contains_properly(a.shape): return True
        if b.shape.disjoint(a.shape): return False
        common, band = a.shape.intersection(b.shape).area, 2 * self.tol * a.loop.length        # they touch: allow the tolerance
        if common <= band: return False
        if common >= a.loop.area - band: return True
        self.crossing.append((n, m))
        return False

    def around(self, p: Point) -> int | None:
        """The innermost contour around a point."""
        hits = {int(n) for n in self.tree.query(shapely.Point(p), predicate='within')} - self.aside
        return min(hits, key=lambda n: self.contours[n].loop.area, default=None)

    # ------------------------------------------------------------------ contours that are not cut
    def table_frames(self) -> set[int]:
        """Tables: rectangles side by side, or a rectangle divided into rectangles, with a text standing free in one cell
        and, in two cells or more, contours that have contours inside. Less is not enough: a plate with a bend line and
        engraved letters looks like a table with one filled cell."""
        with_text = {self.around(e.insert) for e in self.entities if isinstance(e, Text)}
        deep = [n for n in {p for p in self.parent if p is not None} if self.parent[n] is not None]
        framed: set[int] = set()
        for group in _joined([c.shares for c in self.contours]):
            cells = [shape for n in group for shape in self.cells.get(n, [self.contours[n].shape])]
            if len(cells) < 2 or not group & with_text or not all(_is_rectangle(s, self.tol) for s in cells): continue
            inside = np.array([self.contours[n].shape.representative_point() for n in deep if self.parent[n] in group], object)
            if len(set(shapely.STRtree(cells).query(inside, predicate='within')[1])) >= 2: framed |= group
        return framed

    def outer_rectangles(self, framed: set[int]) -> set[int]:
        parents = {p for p in self.parent if p is not None} - framed
        return {n for n in parents if _is_rectangle(self.contours[n].shape, self.tol) and (self.parent[n] is None or self.parent[n] in framed)}

    def pitch_circles(self) -> set[int]:
        """Circles inside a contour that pass through the centres of three or more circles: the line the holes are laid
        out on. It cannot be cut as drawn, since every one of those holes would break into it."""
        hits = defaultdict(int)
        for pair in self.crossing:
            for n, m in (pair, pair[::-1]):
                a, b = (self.contours[k].loop.edges[0].segment for k in (n, m))
                if isinstance(a, Circle) and isinstance(b, Circle) and abs(math.dist(a.center, b.center) - a.radius) <= self.tol: hits[n] += 1
        found = {n for n, k in hits.items() if k >= 3 and self.parent[n] is not None}
        self.marks += [Mark('pitch_circle', self.contours[n].loop.edges[0]) for n in found]
        return found

    def set_aside(self, found: set[int]):
        """What lies inside one of these belongs to whatever is around it."""
        self.aside |= found
        for n in range(len(self.parent)):
            while self.parent[n] in found: self.parent[n] = self.parent[self.parent[n]]

    # ------------------------------------------------------------------ findings
    def compare_neighbours(self):
        for pair in self.crossing:
            if not self.aside & set(pair):
                for n in pair: self.contours[n].codes.add('crossing')
        of = defaultdict(set)
        for n, c in enumerate(self.contours):
            if n in self.aside: continue
            for e in c.loop.edges: of[e.entity].add(n)
        together = {(n, m) for n, c in enumerate(self.contours) if n not in self.aside for m in c.shares - self.aside}
        together |= {(n, m) for i in self.t.issues if i.code == 'overlap' for a in i.entities for b in i.entities for n in of[a] for m in of[b] if n != m}
        for n, m in together:
            self.contours[n].codes.add('touching' if self.parent[n] == m or self.parent[m] == n else 'shared_edge')

    def findings(self, position: dict[int, int], tops: list[int]) -> list[Finding]:
        out, part_of = [], {}
        for top in tops:
            part, todo = position.get(top), [(top, 0)]
            while todo:
                n, depth = todo.pop()
                c, part_of[n] = self.contours[n], part
                out += [Finding(code, c.corner, 0.0, part) for code in c.codes]
                if depth and depth % 2 == 0: out.append(Finding('island', c.corner, 0.0, part))
                todo += [(m, depth + 1) for m in self.children[n]]
            if any(self.children[h] for h in self.children[top]) and _is_rectangle(self.contours[top].shape, self.tol):
                out.append(Finding('possible_frame', self.contours[top].corner, 0.0, part))
        completed = defaultdict(set)
        for n, part in part_of.items():
            if 'completed' in self.contours[n].codes:
                for e in self.contours[n].loop.edges: completed[e.entity].add(part)
        for m in self.marks:
            middle, size = at(m.edge.segment, 0.5), length(m.edge.segment)
            if m.kind == 'tail': out += [Finding('trimmed', middle, size, p) for p in completed[m.edge.entity]]
            elif m.kind != 'repeated':
                if m.kind == 'pitch_circle': middle = m.edge.segment.center
                out.append(Finding('open_line' if m.kind == 'line' else m.kind, middle, size, part_of.get(self.around(middle))))
        of = {e.entity: part_of[n] for n in part_of for e in self.contours[n].loop.edges}
        for i in self.t.issues:
            if i.code in PASSED_ON:
                parts = {of[k] for k in i.entities if k in of} or {part_of.get(self.around(i.point))}
                out += [Finding(i.code, i.point, i.size, p) for p in parts]
        out += [Finding('not_cut', ends(e)[0]) for i in self.uncut for e in [self.entities[i]]]
        return out

    def part(self, n: int, codes: Iterable[str] = ()) -> Part:
        holes = self.children[n]
        return Part(self.contours[n].loop, tuple(self.contours[h].loop for h in holes),
                    tuple(self.part(i) for h in holes for i in self.children[h]), tuple(sorted(codes)))


def _is_rectangle(shape: shapely.Polygon, tol: float) -> bool:
    """Four sides along the axes (seen on the area, so extra points on a side do not matter)."""
    x1, y1, x2, y2 = shape.bounds
    return abs((x2 - x1) * (y2 - y1) - shape.area) <= tol * shape.length


def _joined(neighbours) -> list[set[int]]:
    """Groups of positions that are connected through their neighbours, directly or through others."""
    groups, seen = [], set()
    for n in range(len(neighbours)):
        if n in seen: continue
        group, todo = set(), [n]
        while todo:
            k = todo.pop()
            if k not in group: group.add(k); todo += neighbours[k] - group
        seen |= group; groups.append(group)
    return groups
