"""Lines that a person takes off a drawn part before Confirm (D247): a hole, a letter or a line of its outline, deleted, or drawn on the sheet as a
mark that is not cut. The drawing as it was read (read.json) never changes: what was taken off is one answer of the part, `lines` =
{the line: 'gone' or 'mark'}, with 'join': true where the two ends that a deleted stretch of the outline leaves are joined straight.
A line is named by its place in the part; in a later drawing of the same part it is found by where it lies (carry). Whatever reads a confirmed list
reads the part as it is left here."""
import math
from shapely.geometry import Point, Polygon

SOLID = 1.0                             # mm
ENDS = 0.05                             # mm: two ends this close meet
SAME = 0.05                             # mm: a line of a later drawing that lies this close to the old one is the same line


def _flat(c):
    from .project_library import _points
    return _points(c)


def _box(pts): xs, ys = [q[0] for q in pts], [q[1] for q in pts]; return min(xs), min(ys), max(xs), max(ys)


def of(p):
    """{name: (where: outline / inside / letters, its curves)} of a part as the drawing has it"""
    out = {}; x0, y0 = p['box'][:2]
    for where, some in (('outline', [[c] for c in p['outline']]), ('inside', p['inside']), ('letters', p.get('letters', []))):
        for c in some:
            pts = [(q[1], q[2]) for q in c] + [(c[-1][3], c[-1][4])] if all(q[0] == 'L' for q in c) else _flat(c); a, b, d, e = _box(pts)
            name = f"{where[0]}{(a + d) / 2 - x0:.0f}_{(b + e) / 2 - y0:.0f}_{d - a:.0f}x{e - b:.0f}"; n = 2; first = name
            while name in out: name = f'{first}~{n}'; n += 1
            out[name] = (where, c)
    return out


def checked(p, lines):
    """the answer as it may be kept, or why not"""
    if not isinstance(lines, dict): raise ValueError('lines: the lines taken off, each gone or mark')
    has = of(p)
    for k, how in lines.items():
        if k == 'join' and how is True: continue
        if k not in has: raise ValueError(f'This part has no line {str(k)[:40]!r}')
        if how not in ('gone', 'mark') or how == 'mark' and has[k][0] == 'outline': raise ValueError('A line is gone or mark; one of the outline can only be gone')
    if lines.get('join') and not any(has[k][0] == 'outline' for k in lines if k != 'join'): raise ValueError('Nothing is open to be joined')
    return lines


def _ends(c):
    """where a line or an arc of an outline starts and ends"""
    if c[0] == 'L': return (c[1], c[2]), (c[3], c[4])
    if c[0] == 'C': return None, None
    x, y, r, a, b, back = c[1:7]; at = lambda t: (x + r * math.cos(math.radians(t)), y + r * math.sin(math.radians(t)))
    return (at(b), at(a)) if back else (at(a), at(b))


def _length(c): return math.fsum(2 * math.pi * q[3] if q[0] == 'C' else math.dist(*_ends(q)) if q[0] == 'L' else math.radians((q[5] - q[4]) % 360 or 360) * q[3] for q in c)


def _area(c): return math.pi * c[0][3] ** 2 if c[0][0] == 'C' else Polygon(_flat(c)).area


def _plain(outline):
    """a rectangle with nothing cut deeper than SOLID into its edges, as the reading of a drawing says it (nestlab geometry/project.py, solid)"""
    own = Polygon(_flat(outline)); box = own.minimum_rotated_rectangle
    far = lambda a, b: max(b.exterior.distance(Point(q)) for q in a.exterior.coords)
    return far(own, box) <= SOLID and far(box, own) <= SOLID


def edit(p, lines):
    """-> (the part without them, what stands open: None, or dict(size of the opening, can: it can be joined straight))."""
    has = of(p); lines = {k: v for k, v in (lines or {}).items() if k == 'join' or k in has}; off = {k for k in lines if k != 'join'}
    if not off: return p, None
    inside = {k: c for k, (w, c) in has.items() if w == 'inside'}; letters = {k: c for k, (w, c) in has.items() if w == 'letters'}
    for h in [k for k in inside if k in off]:                                      # what stands in a hole goes with it: the inside of a letter
        ring = Polygon(_flat(inside[h])).buffer(0.01)
        for k, c in letters.items():
            if k not in off and ring.contains(Polygon(_flat(c))): lines[k] = lines[h]; off.add(k)
    erased = [dict(id=k, how=lines[k], where=has[k][0], curves=has[k][1]) for k in has if k in off]
    keep = lambda some: [c for k, c in some.items() if k not in off]
    out = dict(p, inside=keep(inside), letters=keep(letters), erased=erased, marks=[e['curves'] for e in erased if e['how'] == 'mark'])
    away = [c for k, c in inside.items() if k in off]
    out.update(holes=len(out['inside']), cut=round(p['cut'] - math.fsum(_length(e['curves']) for e in erased), 1), area=round(p['area'] + math.fsum(map(_area, away)), 1)); open_ = None
    if any(e['where'] == 'outline' for e in erased):
        kept = [c[0] for k, (w, c) in has.items() if w == 'outline' and k not in off]
        gaps = [(i, a, b) for i in range(len(kept)) if (a := _ends(kept[i])[1]) and math.dist(a, b := _ends(kept[(i + 1) % len(kept)])[0]) > ENDS]
        said = lambda can: dict(size=round(math.dist(*gaps[0][1:]), 1) if gaps else 0, can=can)
        shape = None
        if len(kept) > 1 and len(gaps) == 1:
            i, a, b = gaps[0]; line = ['L', *(round(v, 6) for v in (*a, *b))]; shape = [*kept[:i + 1], line, *kept[i + 1:]]
        elif len(kept) > 1 and not gaps: shape = kept
        whole = Polygon(_flat(shape)) if shape else None
        fine = bool(whole) and whole.is_valid and whole.area > 1 and all(whole.contains(Polygon(_flat(c))) for c in (*out['inside'], *out['marks']))
        if fine and (not gaps or lines.get('join')):
            r = whole.minimum_rotated_rectangle.exterior.coords; sides = sorted((math.dist(r[0], r[1]), math.dist(r[1], r[2])), reverse=True)
            out.update(outline=shape, box=[round(v, 3) for v in whole.bounds], length=round(sides[0], 3), width=round(sides[1], 3), area=round(whole.area - math.fsum(map(_area, out['inside'])), 1),
                       cut=round(out['cut'] + (_length([line]) if gaps else 0), 1))
        else: open_ = said(fine)
    out['solid'] = p['solid'] and out['outline'] is p['outline'] and not open_ or not (out['inside'] or out['marks'] or p['notes'] or open_) and _plain(out['outline'])
    return out, open_


def _spots(c, x0, y0):
    """points of a line or a loop from the corner of its part, the same ones whichever way it is drawn"""
    pts = [(q[k], q[k + 1]) for q in c for k in (1, 3)] if all(q[0] == 'L' for q in c) else [*_flat(c), *([e] if (e := _ends(c[-1])[1]) else [])]
    return [(x - x0, y - y0) for x, y in pts]


def _alike(a, b):
    """two lines of two drawings of one part lie on each other"""
    near = lambda some, all_: all(min(math.dist(p, q) for q in all_) <= SAME for p in some)
    return near(a, b) and near(b, a)


def carry(old, new, lines):
    """what was taken off a part, for the same part of a later drawing: by where the lines lie, not by their names. None: that part does not
    stand as it stood (turned, flipped, or a line is another one), so nothing is taken off it unasked"""
    side = lambda p: [(k, w, _spots(c, *p['box'][:2])) for k, (w, c) in of(p).items()]
    left, name = side(new), {}
    for k, w, pts in side(old):
        x = next((x for x in left if x[1] == w and _alike(pts, x[2])), None)
        if x is None: return None
        left.remove(x); name[k] = x[0]
    return None if left or set(lines) - {'join'} - set(name) else {name.get(k, k): how for k, how in lines.items()}
