"""A project's combined drawing: every part of one model in one file, under headings that name the thickness.

    found = read_project(read_drawing('model.dxf'))        # Read
    found.parts, found.gaps, found.left_out                # what is cut, what does not close, what was not taken

It adds to G1 to G7 what such a drawing holds beside its parts (docs/tasks/README.md, R2 to R5):
- a picture of the whole (many loose ends) and a frame (larger than every sheet) are left out: listed, never dropped unseen,
  and each says which parts it would give if a person takes it back;
- an outline that does not close is no part. Its gap is listed with its place, and up to MAX_CLOSE with the part it would be:
  a straight line of that length is added, nothing is moved. Only a person decides to use it;
- a part stands under a thickness where the heading above it in its column and nearness agree; else both are given. Nearness is
  read twice, straight to a heading and from outline to outline up to a heading (G7), and one of the two is enough: in a long
  column the heading at its top is not the nearest one, but its outlines lead to it. `led` says that only the second did;
- lines drawn on a part that close no outline are no cut: they are listed with the part they lie on, and such a part is not `solid`.
Nothing here is a quantity. The same file gives the same list, in the same order."""
from __future__ import annotations
import hashlib
import math
import re
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace

import shapely

from .curves import directed_segments_of, ends, pieces, polyline
from .faces import polygon
from .grouping import Heading, Stock, _grow, read_stock
from .measures import Checked, measure
from .model import Arc, BBox, Circle, Drawing, Entity, Line, Point, Text, bbox, union_bbox
from .parts import Part, Recognition, recognise
from .topology import Loop, connect

LARGEST_SHEET = (3010.0, 1510.0)         # mm: 3000 x 1500 is the largest sheet cut; an outline over it is a frame
PICTURE_ENDS, PICTURE_SHARE = 50, 0.3    # a heap of joined lines is a picture with more loose ends than this, and for this share of its lines
MAX_PICTURE = 600                        # lines: a larger heap is a view of the whole, it gives no part and is not searched (a minute's work)
MAX_CLOSE = 0.5                          # mm: a gap up to this may be closed by a person's press (R4)
MAX_GAP = 25.0                           # mm: a wider opening is no gap in an outline, the lines are just loose
LEAST_OUTLINE = 10.0                     # mm: lines smaller than this both ways are no outline with a gap
FAR_HEADING, FAR_PART = 2000.0, 1200.0   # mm: a part further than this from every heading, and from every part that a heading leads to, stands under none
FACES, TOUCH = 3, 1.0                    # this many parts that touch (mm) are the faces of a view: parts to cut are drawn apart
PLATE_ROUND, PLATE_OPEN = 0.6, 0.15      # an outline larger than every sheet is a plate, not a frame, where this share of what is in it is round holes, all of it little, and no text
PLAIN = 'MS'                             # what a heading means that names no material (R2)
SOLID = 1.0                              # mm: nothing may be cut deeper than this into a rectangle that a saw could cut
LETTER = 100.0, 50.0                     # mm: a loop up to the second both ways, in a hole up to the first, is the inside of a letter (P, R, O): a line of the part, cut with it
CHORD = 0.01                             # mm: curves that are no line and no arc are followed this closely (R16)
MODEL = r'\d{5}E\d{2}M\d{2}'
LEFT = {'picture': 'a picture: joined lines with very many loose ends', 'frame': 'a frame: larger than every sheet',
        'open': 'lines that close no outline', 'small': 'an outline smaller than any part', 'defect': 'an outline that cannot be cut as it is drawn',
        'mark': 'lines on a part that close no outline: a mark, or a cut that was not drawn to its end', 'pitch': 'the circle that holes stand on',
        'faces': 'outlines that touch each other: the faces of a view',
        'island': 'an outline inside a hole: it falls out with it'}


@dataclass(frozen=True, slots=True)
class Drawn:
    """An outline that can be cut."""
    key: str                             # says the shape, not the place: the same in a later version of the drawing
    checked: Checked
    column: Stock | None                 # the heading above it in its column
    nearest: Stock | None                # the heading it stands nearest to; `column` where nearness agrees with it
    notes: tuple[str, ...] = ()          # codes of parts.FINDINGS: what a person may want to look at
    led: bool = False                    # another heading stands nearer: only its neighbours say that `column` is right
    far: bool = False                    # no heading stands near it, nor near the parts beside it: its own may be missing
    marked: bool = False                 # lines that close no outline lie on it: listed as a `mark`

    @property
    def stock(self) -> Stock | None:
        """None = open: the two headings differ, or there is none"""
        return self.column if self.column == self.nearest else None

    @property
    def box(self) -> BBox: return self.checked.part.outline.bbox

    @property
    def solid(self) -> bool:
        """a rectangle with nothing cut in it, inside or at its edges: a saw could cut it as well"""
        p = self.checked.part
        if p.holes or self.marked or {'open_line', 'divided', 'dashed'} & set(self.notes): return False
        own = polygon(p.outline, CHORD); box = shapely.minimum_rotated_rectangle(own)
        far = lambda a, b: max(shapely.distance(shapely.points(shapely.get_coordinates(a)), b.exterior))
        return bool(far(own, box) <= SOLID and far(box, own) <= SOLID)


@dataclass(frozen=True, slots=True)
class Gap:
    key: str
    a: Point
    b: Point
    size: float                          # mm
    box: BBox                            # of the lines it belongs to
    lines: tuple[Entity, ...]
    parts: tuple[Drawn, ...] = ()        # what closing it gives; none = too wide, or no sound part comes of it
    without: tuple[str, ...] = ()        # the key of the part it is a hole of: closing it puts `parts` in its place

    @property
    def closable(self) -> bool: return bool(self.parts)


@dataclass(frozen=True, slots=True)
class Left:
    key: str
    kind: str                            # a key of LEFT
    box: BBox
    lines: tuple[Entity, ...]
    parts: tuple[Drawn, ...] = ()        # what it gives if a person takes it back
    without: tuple[str, ...] = ()        # keys of parts that stand inside it and go when it is taken back
    why: str = ''                        # defect: a key of measures.DEFECTS
    on: str = ''                         # mark: the key of the part it lies on
    holds: tuple[Drawn, ...] = ()        # a plate: its holes as the parts they are if it is a frame after all


@dataclass(frozen=True, slots=True)
class Read:
    drawing: Drawing
    parts: tuple[Drawn, ...]             # by column from the left, then from the top
    gaps: tuple[Gap, ...]
    left_out: tuple[Left, ...]
    headings: tuple[Heading, ...]
    texts: tuple[str, ...]               # that are no heading
    model: str | None                    # as a text of the drawing names it, else the file's name (R5: it decides nothing)
    units: int | None


def read_project(drawing: Drawing) -> Read:
    texts = [e for e in drawing.entities if isinstance(e, Text)]
    lines = [e for e in drawing.entities if not isinstance(e, Text)]
    said = [(t, s) for t in texts if (s := read_stock(t.text)) and s != Stock(None, None)]
    heads = [(t, Stock(s.thickness, s.material or PLAIN)) for t, s in said]
    pictures, rest = _pictures(lines)
    frames, plates, r = _frames(drawing, rest, texts)
    parts, defects = _drawn(r, heads)
    parts, faces = _faces(parts, r)
    near = _near([d.box for d in parts], heads)
    parts = _named([replace(d, far=bool(heads) and not n) for d, n in zip(parts, near)])
    around = [d.box for d in parts]
    make = lambda r_: _drawn(r_, heads, around)
    left = [_picture(drawing, c, make) for c in pictures] + [_frame(p, parts, make, r0) for p, r0 in frames]
    left += [Left(k := _place_key('faces', b), 'faces', b, tuple(e for d in ds for e in _of(d.checked.part, r)), _own(ds, k)) for ds in faces for b in [union_bbox([d.box for d in ds])]]
    left += [Left(k := _place_key('defect', p.outline.bbox), 'defect', p.outline.bbox, _of(p, r0), _own(make(replace(r0, parts=(p,), small=(), findings=()))[0], k), why='oversize', holds=_own(_holes(p, r0, drawing, make), k + 'h')) for p, r0 in plates]
    left += [Left(_place_key('defect', c.part.outline.bbox), 'defect', c.part.outline.bbox, _of(c.part, r), why=c.defects[0].code) for c in defects]
    left += [Left(_place_key('small', p.outline.bbox), 'small', p.outline.bbox, _of(p, r), *_sound(p, parts, make, r)) for p in r.small]
    gaps, loose, held = _gaps(drawing, r, parts, make)
    parts = [d for d in parts if d.key not in held]
    parts, gaps, marks = _marks(r, parts, gaps); left += marks
    parts_ = [d.checked.part for d in (*parts, *(p for g in gaps for p in g.parts))]; written = {_place_key('island', i.outline.bbox) for p in parts_ for i in _letters(p)}
    falls = {_place_key('island', p.outline.bbox): p for q in parts_ for p in q.islands}
    left += [Left(k, 'island', p.outline.bbox, _of(p, r), *_sound(p, [], make, r)) for k, p in falls.items() if k not in written]
    others = tuple(t.text for t in texts if t.text and not any(t is h for h, _ in heads))
    model, units = _title([*others, drawing.source])
    stand = [d.box for d in parts if not d.far]
    there = lambda ds: tuple(replace(d, far=bool(heads) and not _near([d.box, *stand], heads)[0]) for d in ds)          # what a person may take back stands under a heading or not, like the rest
    gaps = [replace(g, parts=there(g.parts)) for g in gaps]; left = [replace(x, parts=there(x.parts), holds=there(x.holds)) for x in left]
    return Read(drawing, tuple(parts), tuple(sorted(gaps, key=lambda g: g.key)), tuple(sorted(left + loose, key=lambda x: (x.kind, x.key))),
                tuple(Heading(t.text, t.insert, s) for t, s in heads), others, model, units)


# ---------------------------------------------------------------- what is no part

def _clusters(lines: Sequence[Entity], gap: float = 1.0) -> list[list[Entity]]:
    """lines whose boxes touch (within gap), together"""
    if not lines: return []
    boxes = [shapely.box(a - gap / 2, b - gap / 2, c + gap / 2, d + gap / 2) for a, b, c, d in map(bbox, lines)]
    of = list(range(len(lines)))

    def top(i):
        while of[i] != i: of[i] = of[of[i]]; i = of[i]
        return i
    for i, j in zip(*shapely.STRtree(boxes).query(boxes, predicate='intersects')): of[top(int(i))] = top(int(j))
    out = defaultdict(list)
    for i, e in enumerate(lines): out[top(i)].append(e)
    return list(out.values())


def _ends(e: Entity) -> tuple[Point, ...]:
    """its two ends; none for a closed curve"""
    got = directed_segments_of(e)
    if not got: return ()
    a = ends(got[0][0])[got[0][1]]; b = ends(got[-1][0])[not got[-1][1]]
    return () if math.dist(a, b) < 0.05 else (a, b)


def _loose_ends(c: Sequence[Entity]) -> int:
    n = Counter((round(p[0], 1), round(p[1], 1)) for e in c for p in _ends(e))
    return sum(v % 2 for v in n.values())


def _pictures(lines: Sequence[Entity]) -> tuple[list[list[Entity]], list[Entity]]:
    pictures, rest = [], []
    for c in _clusters(lines):
        odd = _loose_ends(c)
        (pictures if odd > PICTURE_ENDS and odd > PICTURE_SHARE * len(c) else rest).append(c)
    hulls = [shapely.convex_hull(shapely.MultiPoint([p for e in c for p in _corners(e)])) for c in pictures]
    inside = [c for c in rest if any(h.contains(shapely.box(*union_bbox(map(bbox, c)))) for h in hulls)]     # a loose piece of the picture: an entry of its own
    return pictures + inside, [e for c in rest if not any(c is i for i in inside) for e in c]


def _corners(e: Entity) -> list[Point]:
    x1, y1, x2, y2 = bbox(e); return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]


def _oversize(b: BBox) -> bool:
    w, h = sorted((b[2] - b[0], b[3] - b[1]), reverse=True)
    return w > LARGEST_SHEET[0] or h > LARGEST_SHEET[1]


def _frames(drawing: Drawing, lines: list[Entity], texts: Sequence[Text] = ()) -> tuple[list[tuple[Part, Recognition]], list[tuple[Part, Recognition]], Recognition]:
    """the outlines larger than every sheet, each with the reading it stood in, the plates among them (their
    holes are no parts), and the reading without them. A frame inside a
    frame shows only once the outer one is gone"""
    frames: list[tuple[Part, Recognition]] = []; plates: list[tuple[Part, Recognition]] = []
    while True:
        r = recognise(connect(replace(drawing, entities=tuple(lines))), frames='off')
        big = [p for p in r.parts if _oversize(p.outline.bbox)]
        if not big: return frames, plates, r
        whole = [p for p in big if _plate(p, texts)]; plates += [(p, r) for p in whole]
        frames += [(p, r) for p in big if p not in whole]
        used = {e.entity for p in big for l in (p.loops() if p in whole else [p.outline]) for e in l.edges}
        lines = [e for n, e in enumerate(r.topology.drawing.entities) if n not in used]


def _plate(p: Part, texts: Sequence[Text]) -> bool:
    x1, y1, x2, y2 = p.outline.bbox; round_ = sum(4 * math.pi * h.area > 0.99 * h.length ** 2 for h in p.holes)
    return (max(x2 - x1, y2 - y1) <= LARGEST_SHEET[0] and round_ >= max(1, PLATE_ROUND * len(p.holes)) and not p.islands and p.outline.area - p.net_area <= PLATE_OPEN * p.outline.area
            and not any(x1 <= t.insert[0] <= x2 and y1 <= t.insert[1] <= y2 for t in texts))


def _holes(p: Part, r: Recognition, drawing: Drawing, make) -> list[Drawn]:
    e = r.topology.drawing.entities
    return make(recognise(connect(replace(drawing, entities=tuple(e[n] for n in sorted({x.entity for h in p.holes for x in h.edges})))), frames='off'))[0]


def _faces(parts: list[Drawn], r: Recognition) -> tuple[list[Drawn], list[list[Drawn]]]:
    """(the parts, the views): FACES parts and more that touch, with whatever else stands among them"""
    if len(parts) < FACES: return parts, []
    shapes = [polygon(d.checked.part.outline, r.topology.snap_tol) for d in parts]
    of = list(range(len(parts)))
    for i, j in zip(*shapely.STRtree(shapes).query(shapes, predicate='dwithin', distance=TOUCH)):
        if of[i] != of[j]: a, b = of[i], of[j]; of = [b if o == a else o for o in of]
    many = [k for k, n in sorted(Counter(of).items()) if n >= FACES]
    for k in many:
        hull = shapely.union_all([s for s, o in zip(shapes, of) if o == k]).convex_hull
        of = [k if o not in many and hull.contains(s) else o for s, o in zip(shapes, of)]
    return [d for d, o in zip(parts, of) if o not in many], [[d for d, o in zip(parts, of) if o == k] for k in many]


def _near(boxes: list[BBox], heads: list[tuple[Text, Stock]]) -> list[bool]:
    """does a heading stand by it, or by a part that leads to it"""
    gap = lambda a, b: math.hypot(max(0.0, a[0] - b[2], b[0] - a[2]), max(0.0, a[1] - b[3], b[1] - a[3]))
    near = [any(gap(b, (_span(t)[0], t.insert[1], _span(t)[1], t.insert[1] + t.height)) <= FAR_HEADING for t, _ in heads) for b in boxes]
    todo = [b for b, n in zip(boxes, near) if n]
    while todo:
        a = todo.pop()
        for i, b in enumerate(boxes):
            if not near[i] and gap(a, b) <= FAR_PART: near[i] = True; todo.append(b)
    return near


def _of(p: Part, r: Recognition) -> tuple[Entity, ...]:
    e = r.topology.drawing.entities
    return tuple(e[n] for n in sorted({x.entity for l in p.loops() for x in l.edges}))


def _letters(p: Part) -> list[Part]:
    """its islands that are the insides of letters"""
    size = lambda b: max(b[2] - b[0], b[3] - b[1]); small = [h.bbox for h in p.holes if size(h.bbox) <= LETTER[0]]
    return [i for i in p.islands if size(i.outline.bbox) <= LETTER[1] and any(_within(i.outline.bbox, b, 0.0) for b in small)]


def _frame(p: Part, parts: list[Drawn], make, r: Recognition) -> Left:
    lines = tuple(r.topology.drawing.entities[n] for n in sorted({e.entity for e in p.outline.edges}))
    return Left(_place_key('frame', p.outline.bbox), 'frame', p.outline.bbox, lines, *_sound(p, parts, make, r))


def _sound(p: Part, parts: list[Drawn], make, r: Recognition) -> tuple[tuple[Drawn, ...], tuple[str, ...]]:
    """(the part, if it can be cut; the keys of the parts that stand inside it)"""
    if p.outline.area < 1: return (), ()                    # one line drawn twice runs out and back: nothing to cut
    got, _ = make(replace(r, parts=(p,), small=(), findings=()))
    shape = polygon(p.outline, r.topology.snap_tol)
    return _own(got, _place_key('frame', p.outline.bbox)), tuple(d.key for d in parts if shape.contains(shapely.box(*d.box).centroid) and d.box != p.outline.bbox) if got else ()


def _picture(drawing: Drawing, c: list[Entity], make) -> Left:
    """taken back it is what its largest closed outline holds: a part that was drawn with very many loose lines on it. The
    search is held to its closed contours, a picture of a thousand lines can be put together in a thousand ways"""
    box = union_bbox(map(bbox, c))
    if len(c) > MAX_PICTURE: return Left(_place_key('picture', box), 'picture', box, tuple(c))
    t = connect(replace(drawing, entities=tuple(c)))
    r = recognise(replace(t, chains=(), networks=()), frames='off')
    got = [d for d in make(r)[0] if not _oversize(d.box)][:1] if not _oversize(box) or r.parts else []
    return Left(_place_key('picture', box), 'picture', box, tuple(c), _own(got, _place_key('picture', box)))


# ---------------------------------------------------------------- what does not close

def _gaps(drawing: Drawing, r: Recognition, parts: list[Drawn], make) -> tuple[list[Gap], list[Left], set[str]]:
    """every loose end whose nearest other loose end lies within MAX_GAP; the rest of the loose lines is listed. The last one:
    keys of the parts inside an outline that does not close: they are its holes, and no parts"""
    t, gaps, loose, held = r.topology, [], [], set()
    entities = t.drawing.entities
    shapes = [(d, polygon(d.checked.part.outline, t.snap_tol)) for d in parts]
    used = {e.entity for p in (*r.parts, *r.small) for l in p.loops() for e in l.edges}
    chains, networks = ([x for x in group if not all(e.entity in used for e in x.edges)] for group in (t.chains, t.networks))
    tips = [(n, x.edges[0].start) for n, x in enumerate(chains)] + [(n, x.edges[-1].end) for n, x in enumerate(chains)]
    pairs, taken = [], set()
    for d, i, j in sorted((math.dist(p, q), i, j) for i, (_, p) in enumerate(tips) for j, (_, q) in enumerate(tips) if i < j and math.dist(p, q) <= MAX_GAP):
        if i not in taken and j not in taken: taken |= {i, j}; pairs.append((d, i, j))
    of = list(range(len(chains)))

    def top(i):
        while of[i] != i: i = of[i]
        return i

    def spare(lines, box):
        """lines that make no outline: loose, but for those on a part (_marks) and those that lie over an edge that is cut anyway"""
        drawn = shapely.union_all([_line(e) for e in lines])
        near = [m for d, s in shapes if s.intersects(shapely.box(*box)) for m in [_material(d, t.snap_tol)]]
        if not any(_lies_on(drawn, m) or drawn.within(m.boundary.buffer(0.1)) for m in near): loose.append(Left(_place_key('open', box), 'open', box, lines))
    for _, i, j in pairs: of[top(tips[i][0])] = top(tips[j][0])
    for g in sorted({top(n) for n in range(len(chains))}):
        members = [n for n in range(len(chains)) if top(n) == g]
        mine = [(d, tips[i][1], tips[j][1]) for d, i, j in pairs if tips[i][0] in members]
        ids = sorted({e.entity for n in members for e in chains[n].edges})
        lines = tuple(entities[n] for n in ids); box = union_bbox(map(bbox, lines))
        if len(mine) != len(members) or max(box[2] - box[0], box[3] - box[1]) < LEAST_OUTLINE or max(d for d, *_ in mine) > 0.1 * sum(chains[n].length for n in members):
            spare(lines, box); continue
        d, a, b = max(mine)
        got, without = (), ()
        inside, key = _holder(box, shapes), _place_key('gap', box)
        if inside is None:
            hull = shapely.MultiPoint([q for n in members for e in chains[n].edges for q in polyline(e.segment, 1.0)]).convex_hull
            holds = [p for p, s in shapes if hull.contains(s.centroid)]; held |= {p.key for p in holds}
        else: holds = []
        if d <= MAX_CLOSE and (one := _closed(drawing, lines + tuple(Line(p, q) for _, p, q in mine), r, make, inside)):
            got, without = _own([one], key), (inside.key,) if inside else ()
        gaps.append(Gap(key, a, b, d, box, lines + tuple(e for p in holds for e in _of(p.checked.part, r)), got, without))
    for x in networks:
        ids = sorted({e.entity for e in x.edges}); lines = tuple(entities[n] for n in ids); box = union_bbox(map(bbox, lines))
        spare(lines, box)
    seen = used | {e.entity for group in (t.chains, t.networks) for x in group for e in x.edges}
    round_holes = {m.edge.entity for m in r.marks if m.kind == 'pitch_circle'} - seen
    for n in sorted(round_holes): b = bbox(entities[n]); loose.append(Left(_place_key('pitch', b), 'pitch', b, (entities[n],)))
    seen |= round_holes
    for c in _clusters([e for n, e in enumerate(entities) if n not in seen and not isinstance(e, Text)]): spare(tuple(c), union_bbox(map(bbox, c)))       # closed with an edge of a part, but no contour of its own
    return gaps, loose, held


def _material(d: Drawn, tol: float) -> shapely.Geometry:
    """what is left of a part once its holes are cut"""
    p = d.checked.part; return polygon(p.outline, tol).difference(shapely.union_all([polygon(h, tol) for h in p.holes]))


def _lies_on(line: shapely.Geometry, material: shapely.Geometry) -> bool:
    """half a millimetre of it, or a tenth of a line that is shorter than that: a mark may be made of very short lines"""
    return line.intersection(material.buffer(-0.1)).length > min(0.5, 0.1 * line.length)


def _marks(r: Recognition, parts: list[Drawn], gaps: list[Gap]) -> tuple[list[Drawn], list[Gap], list[Left]]:
    """whatever is drawn across the material of a part and is no edge of it: listed for each part it lies on, also for one that comes of
    closing a gap. The lines of a gap are asked about with the gap; the circle that holes stand on is known"""
    known = {m.edge.entity for m in r.marks if m.kind == 'pitch_circle'}
    ents = [e for n, e in enumerate(r.topology.drawing.entities) if n not in known and not isinstance(e, Text)]
    lines = [_line(e) for e in ents]; tree = shapely.STRtree(lines); found = []

    def look(d: Drawn, own: Sequence[Entity]) -> Drawn:
        m = _material(d, r.topology.snap_tol)
        on = [ents[i] for i in sorted(int(i) for i in tree.query(m)) if _lies_on(lines[i], m) and not any(ents[i] is e for e in own)]
        ask = tuple(e for e in on if not any(e is x for g in gaps for x in g.lines))
        if ask:
            box = union_bbox(map(bbox, ask)); long = sum(_line(e).length for e in ask)
            found.append(Left(f"{_place_key('mark', box)}-{d.key}-{len(ask)}-{long:.0f}", 'mark', box, ask, on=d.key))
        return replace(d, marked=True) if on else d
    parts = [look(d, ()) for d in parts]
    return parts, [replace(g, parts=tuple(look(d, g.lines) for d in g.parts)) for g in gaps], found


def _holder(box: BBox, shapes) -> Drawn | None:
    around = [(s.area, n) for n, (_, s) in enumerate(shapes) if s.contains(shapely.box(*box).centroid)]
    return shapes[min(around)[1]][0] if around else None


def _line(e: Entity) -> shapely.Geometry:
    return shapely.union_all([shapely.LineString(pts) for seg, _ in directed_segments_of(e) if len(pts := polyline(seg, 0.05)) > 1])


def _closed(drawing: Drawing, closed: tuple[Entity, ...], r: Recognition, make, inside: Drawn | None) -> Drawn | None:
    """the part a closed outline becomes, with everything drawn inside it; `inside`: it is a hole of that part"""
    box = union_bbox(map(bbox, closed)) if inside is None else inside.box
    near = tuple(e for e in r.topology.drawing.entities if not any(e is c for c in closed) and _within(bbox(e), box, 0.1))
    got, _ = make(recognise(connect(replace(drawing, entities=near + closed)), frames='off'))
    return max((d for d in got if _within(box, d.box, 1.0)), key=lambda d: d.checked.measures.outer_area, default=None)


def _within(b: BBox, around: BBox, tol: float) -> bool: return b[0] >= around[0] - tol and b[1] >= around[1] - tol and b[2] <= around[2] + tol and b[3] <= around[3] + tol


# ---------------------------------------------------------------- the parts and their names

def _drawn(r: Recognition, heads: list[tuple[Text, Stock]], around: Sequence[BBox] = ()) -> tuple[list[Drawn], list[Checked]]:
    """(what can be cut, what cannot); around: the boxes of the other parts of the drawing"""
    checked = measure(r).parts
    good, bad = [c for c in checked if c.valid], [c for c in checked if not c.valid]
    boxes = [c.part.outline.bbox for c in good]
    led = _grow([*boxes, *(b for b in around if b not in boxes)], [Heading(t.text, t.insert, s) for t, s in heads])
    out = []
    for c, b, p in zip(good, boxes, led):
        column, nearest = _column(b, heads), _nearest(b, heads)
        out.append(Drawn(_shape_key(c, r.topology.snap_tol), c, column, column if p.stock == column else nearest, c.part.findings, p.stock == column != nearest))
    return out, bad


def _shape_key(c: Checked, tol: float) -> str:
    """from what turning, moving and flipping leave as it is"""
    m, mid = c.measures, polygon(c.part.outline, tol).centroid
    far = sorted(round(polygon(h, tol).centroid.distance(mid), 1) + 0.0 for h in c.part.holes)
    said = [m.box.length, m.box.width, m.perimeter, m.holes_length, m.net_area / 100, *far]
    return hashlib.sha256(' '.join(f'{v:.1f}' for v in said).encode()).hexdigest()[:10]


def _named(parts: list[Drawn]) -> list[Drawn]:
    """in reading order; outlines of one shape get a number: '3fa…', '3fa…-2'"""
    seen, out = Counter(), []
    for d in sorted(parts, key=lambda d: (round(d.box[0], 3), -round(d.box[3], 3), d.key)):
        key = d.key.partition('-')[0]; seen[key] += 1
        out.append(replace(d, key=key if seen[key] == 1 else f'{key}-{seen[key]}'))
    return out


def _own(parts: Sequence[Drawn], place: str) -> tuple[Drawn, ...]:
    """parts that come of a gap or of what was left out: named after it, so that no other part of the drawing has the name"""
    return tuple(replace(d, key=f"{d.key.partition('-')[0]}-{place[-4:]}{n or ''}") for n, d in enumerate(parts))


def _place_key(kind: str, b: BBox) -> str: return f'{kind}-' + hashlib.sha256(' '.join(f'{v:.0f}' for v in b).encode()).hexdigest()[:8]


def _span(t: Text) -> tuple[float, float]:
    """about where the text stands along x"""
    return t.insert[0], t.insert[0] + 0.8 * t.height * len(t.text)


def _column(b: BBox, heads: list[tuple[Text, Stock]]) -> Stock | None:
    """the heading above the part whose column it stands in; the lowest of those over each other"""
    mid = (b[0] + b[2]) / 2
    off = lambda t: max(0.0, _span(t)[0] - mid, mid - _span(t)[1])
    above = [(off(t), t.insert[1] - b[3], s) for t, s in heads if t.insert[1] >= b[3] - 1]
    if not above: return None
    near = min(o for o, _, _ in above)
    return min((h, str(s), s) for o, h, s in above if o <= near + 1e-6)[2]


def _nearest(b: BBox, heads: list[tuple[Text, Stock]]) -> Stock | None:
    def far(t):
        x1, x2 = _span(t); y1, y2 = t.insert[1], t.insert[1] + t.height
        return math.hypot(max(0.0, x1 - b[2], b[0] - x2), max(0.0, y1 - b[3], b[1] - y2))
    return min(((far(t), str(s), s) for t, s in heads), default=(0, '', None))[2]


def _title(texts: Sequence[str]) -> tuple[str | None, int | None]:
    """'… 10017E11M11 - 7U …' -> the model and the units it names"""
    for t in texts:
        if m := re.search(rf'(?<![0-9A-Za-z])({MODEL})(?![0-9A-Za-z])', t, re.IGNORECASE):
            u = re.search(r'(?<![0-9A-Za-z])(\d{1,4})\s*U(?:NITS?)?(?![A-Za-z0-9])', t, re.IGNORECASE)
            return m[1].upper(), int(u[1]) if u else None
    return None, None


# ---------------------------------------------------------------- as data

def _curves(l: Loop) -> list[list]:
    """the contour as exact lines and arcs, in the order it runs: ['L', x1, y1, x2, y2], ['A', cx, cy, radius, from, to, 1 = it
    runs from `to` to `from`] (degrees, counter-clockwise from `from`), ['C', cx, cy, radius]"""
    out = []
    for e in l.edges:
        if isinstance(e.segment, Circle): out.append(['C', *e.segment.center, e.segment.radius]); continue
        some = pieces(e.segment, CHORD)
        for p in reversed(some) if e.backwards else some:
            if isinstance(p, Arc): out.append(['A', *p.center, p.radius, p.start_angle, p.end_angle, int(e.backwards)])
            elif e.backwards: out.append(['L', *p.end, *p.start])
            else: out.append(['L', *p.start, *p.end])
    return [[x if isinstance(x, (str, int)) else round(x, 6) for x in c] for c in out]


def as_data(found: Read) -> dict:
    """the reading as JSON holds it, for the program that asked for it"""
    stock = lambda s: s and [s.thickness, s.material]
    box = lambda b: [round(v, 3) for v in b]

    def part(d: Drawn) -> dict:
        m, p = d.checked.measures, d.checked.part
        return dict(key=d.key, box=box(d.box), length=round(m.box.length, 3), width=round(m.box.width, 3), area=round(m.net_area, 1), cut=round(m.cut_length, 1), holes=m.holes,
                    islands=len(p.islands), solid=d.solid, led=d.led, far=d.far, column=stock(d.column), nearest=stock(d.nearest), notes=list(d.notes), outline=_curves(p.outline), inside=[_curves(h) for h in p.holes],
                    letters=[_curves(l) for i in _letters(p) for l in i.loops()])

    def drawn(lines) -> list[list]:
        """only to be looked at: [x1, y1, x2, y2, …] for each line, no finer than the eye sees it (a picture has thousands)"""
        x1, y1, x2, y2 = union_bbox(map(bbox, lines)); fine = max(math.hypot(x2 - x1, y2 - y1) / 2000, 0.1)
        out = {}
        for e in lines:
            pts = [q for seg, back in directed_segments_of(e) for q in (reversed(polyline(seg, fine)) if back else polyline(seg, fine))]
            if len(pts) < 2: continue
            line = shapely.LineString(pts).simplify(fine)
            if line.length > fine: out[tuple(round(v, 1) for q in line.coords for v in q)] = None
        return [list(k) for k in out]
    d = found.drawing
    return dict(source=d.source, sha256=d.sha256, format=d.source_format, reader=d.reader, unit=d.unit, unit_stated=d.unit_stated, model=found.model, units=found.units,
                warnings=[n.text for n in d.warnings], not_read=sorted(Counter(u.dxftype for u in d.unsupported if not u.annotation).items()),
                headings=[dict(text=h.text, at=[round(v, 1) for v in h.point], stock=stock(h.stock)) for h in found.headings], texts=list(found.texts)[:50],
                parts=[part(p) for p in found.parts],
                gaps=[dict(key=g.key, at=[round(v, 3) for v in g.a], size=round(g.size, 3), box=box(g.box), lines=drawn(g.lines), parts=[part(p) for p in g.parts], without=list(g.without)) for g in found.gaps],
                left_out=[dict(key=x.key, kind=x.kind, why=x.why, on=x.on, count=len(x.lines), box=box(x.box), lines=drawn(x.lines), parts=[part(p) for p in x.parts], without=list(x.without), holds=[part(p) for p in x.holds]) for x in found.left_out])
