"""Capability G5: one self-contained page that shows what was read from a drawing, to be looked at before it is trusted.

    write_view(measure(recognise(connect(read_drawing('part.dxf')))), 'part.html')

The page needs no server, no network and no other file, and it changes nothing. Every entity of the drawing is drawn in
exactly one category (`CATEGORIES`); one that no category claims is shown as `unplaced`, never left out. What the model
could not hold has no shape to draw and is listed by type. Lines and arcs are drawn as such; ellipses and splines as
chords within `CHORD_TOL`, for display only."""
from __future__ import annotations
import json
import math
import os
from collections import Counter
from statistics import median

from .curves import BadCurve, Segment, at, directed_segments_of, ends, extent, length, polyline
from .grouping import propose
from .measures import DEFECTS, WARNINGS, MeasureSheet
from .model import Arc, BBox, Circle, Drawing, Line, Point, Spline, Text, bbox, union_bbox
from .parts import FINDINGS, Part
from .topology import CODES, Loop

CHORD_TOL = 0.05                         # mm: polyline() stays within about a tenth of it
TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'viewer.html')
# An entity that serves two contours (a shared edge, a frame that is also a side) belongs to the first one named here.
CATEGORIES = {'outline': 'Outline', 'hole': 'Hole', 'island': 'Inside a hole', 'small': 'Too small for a part', 'frame': 'Frame',
              'mark': 'Not a contour', 'repeated': 'Drawn twice or no length', 'text': 'Text', 'unplaced': 'Not placed'}


def categories(sheet: MeasureSheet) -> list[str]:
    """The category of each entity, in the order of Drawing.entities."""
    r = sheet.recognition
    claims: dict[str, set[int]] = {name: set() for name in CATEGORIES}

    def claim(name: str, loops: list[Loop]): claims[name].update(e.entity for l in loops for e in l.edges)

    for p in r.parts:
        claim('outline', [p.outline])
        claim('hole', list(p.holes))
        claim('island', [l for i in p.islands for l in i.loops()])
    claim('small', [l for p in r.small for l in p.loops()])
    claim('frame', list(r.frames))
    for m in r.marks: claims['repeated' if m.kind == 'repeated' else 'mark'].add(m.edge.entity)
    claims['repeated'].update(e.entity for e in r.topology.set_aside)
    for i, e in enumerate(r.topology.drawing.entities):
        if isinstance(e, Text): claims['text'].add(i)
        elif not directed_segments_of(e): claims['repeated'].add(i)          # a polyline whose points are all the same
    return [next((name for name in CATEGORIES if i in claims[name]), 'unplaced') for i in range(len(r.topology.drawing.entities))]


# ---------------------------------------------------------------------- shapes as SVG path data
def _number(v: float) -> str:
    text = f'{v:.4f}'.rstrip('0').rstrip('.')
    return '0' if text == '-0' else text


def _box(e) -> BBox:
    """The box of the curve itself: a spline may leave the box of its fit points."""
    try: return extent(e) if isinstance(e, Spline) else bbox(e)
    except BadCurve: return bbox(e)


class _Page:
    """Coordinates of the page: mm from where most of the drawing lies, y downwards. Browsers draw in single precision, so
    what lies far from the origin is moved and shakes when it is magnified. The middle entity is taken and not the middle
    of the box: one stray line far away must not move the origin away from the parts."""

    def __init__(self, drawing: Drawing):
        boxes = [_box(e) for e in drawing.entities]
        self.box = union_bbox(boxes) or (0.0, 0.0, 0.0, 0.0)
        self.x0, self.y0 = (median((b[k] + b[k + 2]) / 2 for b in boxes) if boxes else 0.0 for k in (0, 1))

    def xy(self, p: Point) -> str: return f'{_number(p[0] - self.x0)} {_number(self.y0 - p[1])}'

    def place(self, p: Point) -> list[float]: return [round(p[0] - self.x0, 4), round(self.y0 - p[1], 4)]

    def frame(self, box) -> list[float]:
        """x, y, width, height."""
        return [*self.place((box[0], box[3])), round(box[2] - box[0], 4), round(box[3] - box[1], 4)]

    def run(self, s: Segment, backwards: bool = False) -> str:
        """The segment from its start on, without the move to it."""
        if isinstance(s, Line): return f'L{self.xy(ends(s)[not backwards])}'
        if isinstance(s, (Arc, Circle)):
            # an SVG arc is given by its ends: from half a turn on that does not fix the centre well, so none turns by more than a third
            r, sweep, n = _number(s.radius), int(backwards), math.ceil((s.sweep if isinstance(s, Arc) else 360.0) / 120.0)
            return ''.join(f'A{r} {r} 0 0 {sweep} {self.xy(at(s, 1 - i / n if backwards else i / n))}' for i in range(1, n + 1))
        try: points = polyline(s, CHORD_TOL)
        except BadCurve: points = list(s.control_points or s.fit_points)     # it defines no curve: show its points
        return ''.join(f'L{self.xy(p)}' for p in (points[::-1] if backwards else points))

    def open(self, segments) -> str:
        out, last = [], None
        for s, backwards in segments:
            try: a, b = ends(s)[::-1] if backwards else ends(s)
            except BadCurve: a = b = (s.control_points or s.fit_points or ((self.x0, self.y0),))[0]
            if a != last: out.append(f'M{self.xy(a)}')
            out.append(self.run(s, backwards)); last = b
        return ''.join(out)

    def closed(self, loops) -> str:
        return ''.join(f'M{self.xy(l.edges[0].start)}{"".join(self.run(e.segment, e.backwards) for e in l.edges)}Z' for l in loops if l.edges)


# ---------------------------------------------------------------------- what the page shows
def view_data(sheet: MeasureSheet) -> dict:
    r = sheet.recognition
    t = r.topology
    d, page = t.drawing, _Page(t.drawing)
    kinds = categories(sheet)
    counts = Counter(kinds)
    return {
        'source': d.source, 'sha256': d.sha256, 'reader': d.reader, 'unit': d.unit, 'unit_stated': d.unit_stated,
        'box': page.frame(page.box), 'origin': [page.x0, page.y0], 'snap_mm': t.snap_tol,
        'categories': [{'key': k, 'name': name, 'count': counts[k]} for k, name in CATEGORIES.items() if counts[k] or k == 'unplaced'],
        'entities': [_entity(e, kind, page) for e, kind in zip(d.entities, kinds)],
        'parts': [_part(c, page) | {'stock': str(p.stock) if p.stock else ''} for c, p in zip(sheet.parts, propose(sheet).places)],
        'small': [page.closed(p.loops()) for p in r.small],
        'pieces': [{'kind': m.kind, 'd': page.open([(m.edge.segment, m.edge.backwards)])} for m in r.marks if m.kind in ('tail', 'repeated')],
        'notes': _notes(sheet, page),
        'not_drawn': [{'type': k, 'count': n} for k, n in d.unsupported_counts().items()], 'not_read': len(t.not_read),
        'warnings': [n.text for n in d.warnings]}


def _entity(e, kind: str, page: _Page) -> dict:
    row = {'c': kind, 'k': e.kind, 'l': e.meta.layer, 't': e.meta.linetype, 'h': e.meta.handle}
    if isinstance(e, Text): return row | {'text': e.text, 'at': page.place(e.insert), 'size': round(e.height, 4), 'turn': round(-e.rotation, 4)}
    segments = directed_segments_of(e)
    try: row['mm'] = round(math.fsum(length(s) for s, _ in segments), 3)
    except BadCurve: row['mm'] = None
    return row | {'d': page.open(segments) if segments else f'M{page.xy(e.vertices[0][:2])}h0'}


def _part(c, page: _Page) -> dict:
    p, m = c.part, c.measures
    islands: list[Part] = list(p.islands)
    for i in islands: islands += i.islands                                   # the list grows while it is walked
    row = {'d': page.closed([p.outline, *p.holes]), 'islands': page.closed([l for i in islands for l in (i.outline, *i.holes)]),
           'box': page.frame(p.outline.bbox), 'holes': len(p.holes), 'loose': len(islands), 'valid': c.valid, 'certain': p.certain,
           'look': [FINDINGS[code] for code in p.findings], 'bad': [DEFECTS[code] for code in sorted({f.code for f in c.defects})],
           'warn': [WARNINGS[f.code] for f in c.warnings]}
    if m is None: return row
    place = lambda w: w and {'mm': round(w.size, 3), 'a': page.place(w.a), 'b': page.place(w.b)}
    return row | {'length': round(m.box.length, 2), 'width': round(m.box.width, 2), 'net_mm2': round(m.net_area, 1), 'cut_mm': round(m.cut_length, 1),
                  'smallest_box': [page.place(q) for q in m.box.corners], 'material': place(m.material), 'opening': place(m.opening)}


def _notes(sheet: MeasureSheet, page: _Page) -> list[dict]:
    """Every defect, repair and guess of G2, G3 and G4 with its place; one that G3 passes on from G2 is listed once."""
    r = sheet.recognition
    out, passed_on = [], {(f.code, f.point) for f in r.findings}
    for step, words, found in (('contours', CODES, [i for i in r.topology.issues if (i.code, i.point) not in passed_on]), ('parts', FINDINGS, r.findings),
                               ('measures', DEFECTS | WARNINGS, [f for c in sheet.parts for f in c.defects + c.warnings])):
        for f in found:
            out.append({'code': f.code, 'step': step, 'text': words[f.code], 'at': page.place(f.point), 'mm': round(f.size, 4), 'part': getattr(f, 'part', None)})
    return out


def view_html(sheet: MeasureSheet) -> str:
    with open(TEMPLATE, encoding='utf-8') as f: template = f.read()
    # plain ASCII: a text with bytes that are no letters cannot be written otherwise
    data = json.dumps(view_data(sheet), separators=(',', ':'), allow_nan=False)
    # a text of the drawing must not be able to end the script it stands in
    for char in '<>&': data = data.replace(char, f'\\u{ord(char):04x}')
    return template.replace('/*DATA*/null', data, 1)


def write_view(sheet: MeasureSheet, path: str) -> str:
    html = view_html(sheet)
    with open(path, 'w', encoding='utf-8', newline='\n') as f: f.write(html)
    return path
