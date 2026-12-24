"""Capability G7: which material and thickness each outline is drawn under. A proposal, until somebody confirms it.

    g = propose(sheet)                           # of measure()
    save_list(draft(g), 'parts.json')            # status "draft"
    done = confirm(draft(g), sheet, by='name', changes={33: '4mm'})      # status "confirmed", or ValueError with what is open

Where the drawing has a table, an outline belongs to the heading in its cell. Without a table it belongs to the heading its
surroundings lead to: groups grow from the headings, always by the nearest outline. A drawing without headings gets the
group its file name says, if it says one. Nothing here is a quantity: the list says what is drawn, not how many are needed."""
from __future__ import annotations
import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import shapely

from .faces import polygon
from .identity import Identity, Ref
from .measures import MeasureSheet
from .model import BBox, Point, Text

# "5M", "5 mm", "3.0MM", "5mm S.S", "S.S": a thickness, a material, or both, and nothing else in the text
HEADING = r'(?:(?P<thickness>\d+(?:[.,]\d+)?)\s*mm?(?![a-z0-9])\.?)?[\s_-]*(?P<material>s\.?\s?s\.?|m\.?\s?s\.?|g\.?\s?i\.?|al(?:uminium)?)?'
CLOSE = 1.5                              # a group is sure where the next one is at least this many times as far away
BASIS = {'cell': 'the heading stands in the same cell of the table', 'near': 'the nearest group of outlines leads to this heading',
         'file name': 'the drawing has no heading; the file name says it', 'changed': 'set by the person who confirmed the list'}
OPEN = {'no_heading': 'no heading says what this outline is made of', 'two_headings': 'more than one heading stands in this cell',
        'between': 'another heading is nearly as close, to this outline or to one that leads to it', 'no_thickness': 'the heading names a material but no thickness'}


@dataclass(frozen=True, slots=True, order=True)
class Stock:
    """What a heading says. None = it does not say."""
    thickness: float | None
    material: str | None

    def __str__(self) -> str: return ' '.join(([f'{self.thickness:g}mm'] if self.thickness is not None else []) + ([self.material] if self.material else [])) or 'unassigned'


@dataclass(frozen=True, slots=True)
class Heading:
    text: str
    point: Point
    stock: Stock


@dataclass(frozen=True, slots=True)
class Place:
    """The proposal for one outline."""
    stock: Stock | None                  # None = unassigned
    basis: str                           # a key of BASIS, or '' when unassigned
    open: tuple[str, ...] = ()           # keys of OPEN: what somebody has to decide
    cell: int | None = None              # table only: outlines of one cell belong together even without a heading


@dataclass(frozen=True, slots=True)
class Grouping:
    sheet: MeasureSheet
    places: tuple[Place, ...]            # in the order of sheet.parts
    headings: tuple[Heading, ...]
    other_texts: tuple[str, ...]         # texts that are no heading: titles, notes

    def groups(self) -> dict[Stock | None, list[int]]:
        out: dict[Stock | None, list[int]] = {}
        for n, p in enumerate(self.places): out.setdefault(p.stock, []).append(n)
        return dict(sorted(out.items(), key=lambda x: (x[0] is None, x[0].material or '' if x[0] else '', x[0].thickness or 0 if x[0] else 0)))


def read_stock(text: str, pattern: str = HEADING) -> Stock | None:
    """The stock a text names, or None when it is no heading."""
    m = re.fullmatch(pattern, text.strip(), re.IGNORECASE)
    if not m or not (m['thickness'] or m['material']): return None
    if m['thickness'] and not float(m['thickness'].replace(',', '.')) > 0: return None
    material = re.sub(r'[.\s]', '', m['material']).upper() if m['material'] else None
    return Stock(float(m['thickness'].replace(',', '.')) if m['thickness'] else None, material)


def propose(sheet: MeasureSheet, pattern: str = HEADING) -> Grouping:
    r = sheet.recognition
    boxes = [c.part.outline.bbox for c in sheet.parts]
    shapes = [polygon(c.part.outline, r.topology.snap_tol) for c in sheet.parts]
    headings, others = [], []
    for e in r.topology.drawing.entities:
        if not isinstance(e, Text): continue
        stock = read_stock(e.text, pattern)
        if stock and not any(s.contains(shapely.Point(e.insert)) for s in shapes): headings.append(Heading(e.text, e.insert, stock))
        else: others.append(e.text)
    headings.sort(key=lambda h: (h.point, h.text))
    cells = sorted(r.cells, key=lambda b: ((b[2] - b[0]) * (b[3] - b[1]), b))
    if not headings: places = [_from_name(r.topology.drawing.source, pattern)] * len(boxes)
    else:
        cell_of = [next((k for k, c in enumerate(cells) if _holds(c, _middle(b))), None) for b in boxes]
        places = [None if k is None else _in_cell(k, cells, headings) for k in cell_of]
        loose = [n for n, p in enumerate(places) if p is None]
        free = [h for h in headings if not any(_holds(c, h.point) for c in cells)]
        for n, p in zip(loose, _grow([boxes[n] for n in loose], free)): places[n] = p
    return Grouping(sheet, tuple(places), tuple(headings), tuple(others))


def _holds(b: BBox, p: Point) -> bool: return b[0] <= p[0] <= b[2] and b[1] <= p[1] <= b[3]


def _middle(b: BBox) -> Point: return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


def _said(stock: Stock, basis: str, *open_: str, cell: int | None = None) -> Place:
    return Place(stock, basis, tuple(open_) + (('no_thickness',) if stock.thickness is None else ()), cell)


def _from_name(source: str, pattern: str) -> Place:
    stock = read_stock(re.sub(r'\.\w+$', '', source), pattern)
    return _said(stock, 'file name') if stock else Place(None, '', ('no_heading',))


def _in_cell(k: int, cells: list[BBox], headings: list[Heading]) -> Place:
    """cells: the smallest first, so a heading belongs to the first one that holds it."""
    said = {h.stock for h in headings if next((n for n, c in enumerate(cells) if _holds(c, h.point)), None) == k}
    if len(said) == 1: return _said(said.pop(), 'cell', cell=k)
    return Place(None, '', ('two_headings' if said else 'no_heading',), k)


def _grow(boxes: list[BBox], headings: list[Heading]) -> list[Place]:
    """Each heading starts a group; the outline nearest to any group joins it, again and again."""
    if not headings: return [Place(None, '', ('no_heading',))] * len(boxes)
    if not boxes: return []
    b = np.array(boxes)
    gap = lambda q: np.hypot(*(np.maximum(0.0, np.maximum(b[:, k] - q[k + 2], q[k] - b[:, k + 2])) for k in (0, 1)))
    reach = np.array([gap((*h.point, *h.point)) for h in headings])          # of each group to each outline
    owner, own, through = [-1] * len(boxes), np.zeros(len(boxes)), [-1] * len(boxes)
    lead = np.full(reach.shape, -1)                          # the outline each of these distances is measured from; -1 = the heading
    order = []
    for _ in boxes:
        left = [n for n, o in enumerate(owner) if o < 0]
        g, n = divmod(int(reach[:, left].argmin()), len(left))
        k = left[n]
        owner[k], own[k], through[k] = g, reach[g, k], int(lead[g, k])
        order.append(k)
        step = gap(boxes[k])
        lead[g][step < reach[g]] = k
        reach[g] = np.minimum(reach[g], step)
    out: dict[int, Place] = {}
    for n in order:                                          # what hangs on a doubtful outline is as doubtful
        g = owner[n]
        # how far the nearest outline or heading of another stock is
        other = min([float(gap(boxes[k])[n]) for k, o in enumerate(owner) if headings[o].stock != headings[g].stock]
                    + [float(gap((*h.point, *h.point))[n]) for h in headings if h.stock != headings[g].stock], default=math.inf)
        doubt = other < CLOSE * own[n] or (through[n] >= 0 and 'between' in out[through[n]].open)
        out[n] = _said(headings[g].stock, 'near', *(('between',) if doubt else ()))
    return [out[n] for n in range(len(boxes))]


def disagree(found: Identity, groupings: Sequence[Grouping]) -> list[tuple[int, dict[Ref, Stock]]]:
    """Parts drawn under more than one stock: (position in found.kinds, what each outline is drawn under). They may be two
    parts of one shape, or one of the drawings is wrong. A stock that leaves thickness or material open contradicts nothing."""
    out = []
    for n, k in enumerate(found.kinds):
        said = {r: s for r in k.members if (s := groupings[r.sheet].places[r.part].stock)}
        if any(len({v for s in said.values() if (v := getattr(s, name)) is not None}) > 1 for name in ('thickness', 'material')): out.append((n, said))
    return out


def _agree(a: Stock, b: Stock) -> bool:
    return all(x is None or y is None or x == y for x, y in ((a.thickness, b.thickness), (a.material, b.material)))


def _both(a: Stock, b: Stock) -> Stock:
    return Stock(b.thickness if a.thickness is None else a.thickness, a.material or b.material)


def _merged(stocks) -> list[Stock]:
    """Each stock once. One that says less than another and contradicts nothing is no stock of its own: 5mm and 5mm SS."""
    left = sorted({s for s in stocks if s}, key=str)
    while True:
        for s in left:
            fits = [o for o in left if o != s and _agree(s, o)]
            if len(fits) == 1: left = sorted({_both(s, fits[0]), *(o for o in left if o not in (s, fits[0]))}, key=str); break
            if fits and any(_both(s, o) == o for o in fits): left.remove(s); break
        else: return left


@dataclass(frozen=True, slots=True)
class Settled:
    """One part to make, after a complete drawing was compared with the drawings per thickness."""
    use: Ref                             # the outline to cut from
    stock: Stock | None
    complete: tuple[Ref, ...]            # outlines of the complete drawing it stands for
    how: str                             # same, replaced (the drawings differ), only_complete, only_thickness


def settle(found: Identity, groupings: Sequence[Grouping], complete: int = 0) -> list[Settled]:
    """Where the complete drawing and a drawing per thickness differ, the drawing per thickness is right, in shape and in
    stock (Beda, D212). What stands in one of them only is listed as such: it is neither dropped nor made up."""
    stock = lambda r: groupings[r.sheet].places[r.part].stock
    kind_of = {r: n for n, k in enumerate(found.kinds) for r in k.members}
    apart = lambda n: [r for r in found.kinds[n].members if r.sheet != complete]
    whole = lambda n: tuple(r for r in found.kinds[n].members if r.sheet == complete)
    # a part only the complete drawing has, next to one only a drawing per thickness has: the closest pairs first
    near = sorted((sum(d.size for d in x.differences), i, k) for x in found.near if not x.mirrored for i, k in [(kind_of[x.a], kind_of[x.b])])
    replaced: dict[int, int] = {}
    for _, i, k in near:
        old, new = (i, k) if whole(i) and not apart(i) else (k, i)
        if whole(old) and not apart(old) and apart(new) and not whole(new) and old not in replaced and new not in replaced.values(): replaced[old] = new
    by = {new: old for old, new in replaced.items()}
    out = []
    for n in range(len(found.kinds)):
        if n in replaced: continue
        stands_for = whole(by[n]) if n in by else whole(n)
        source = apart(n) or list(whole(n))
        how = 'only_complete' if not apart(n) else 'replaced' if n in by else 'same' if stands_for else 'only_thickness'
        own, there = (_merged(stock(r) for r in refs) for refs in (source, stands_for))
        if len(own) == 1: own = [_both(own[0], t) for t in there if _agree(own[0], t)][:1] or own        # the other drawing may name the material
        for s in own or there or [None]:                     # drawn in two thicknesses: two parts to make
            out.append(Settled(next((r for r in source if stock(r) and _agree(stock(r), s)), source[0]) if s else source[0], s, stands_for, how))
    return out


# ---------------------------------------------------------------------- the list, and its confirmation
def draft(g: Grouping) -> dict:
    d = g.sheet.recognition.topology.drawing
    rows = []
    for n, (c, p) in enumerate(zip(g.sheet.parts, g.places), 1):
        m = c.measures
        rows.append({'part': n, 'thickness_mm': p.stock and p.stock.thickness, 'material': p.stock and p.stock.material, 'basis': p.basis, 'open': list(p.open), 'cell': p.cell,
                     'length_mm': m and round(m.box.length, 3), 'width_mm': m and round(m.box.width, 3), 'net_area_mm2': m and round(m.net_area, 3),
                     'holes': len(c.part.holes), 'valid': c.valid, 'certain': c.part.certain})
    return {'status': 'draft', 'confirmed_by': None, 'source': d.source, 'sha256': d.sha256, 'headings': [h.text for h in g.headings], 'other_texts': list(g.other_texts),
            'note': 'outlines as drawn; not a quantity', 'parts': rows}


def confirm(listed: dict, sheet: MeasureSheet, by: str, changes: Mapping[int, str] | None = None, accept: frozenset[int] | set[int] = frozenset()) -> dict:
    """The list with a name under it. changes: part number -> stock ("5mm SS"). accept: numbers whose proposal is right
    although something was open. Refused while an outline has no stock, no thickness, or an open point nobody settled."""
    if not by.strip(): raise ValueError('a list is confirmed by a person: give the name')
    if listed['sha256'] != sheet.recognition.topology.drawing.sha256: raise ValueError('the list was made from another version of the drawing')
    changes, rows = dict(changes or {}), [dict(r) for r in listed['parts']]
    unknown = sorted((set(changes) | set(accept)) - {r['part'] for r in rows})
    if unknown: raise ValueError(f'no such outline: {unknown}')
    for r in rows:
        if r['part'] in changes:
            stock = read_stock(changes[r['part']])
            if stock is None: raise ValueError(f"part {r['part']}: {changes[r['part']]!r} names no thickness or material")
            # what the change does not name stays as the drawing says it
            if stock.thickness is not None: r['thickness_mm'] = stock.thickness
            if stock.material: r['material'] = stock.material
            r.update(basis='changed', open=[] if stock.thickness is not None else r['open'])        # a material alone settles no doubt about the group
        elif r['part'] in accept and r['thickness_mm'] is not None: r['open'] = []
    left = {r['part']: [OPEN[c] for c in r['open']] for r in rows if r['open'] or r['thickness_mm'] is None}
    if left: raise ValueError('not confirmed, still open: ' + '; '.join(f'part {n}: {", ".join(why)}' for n, why in left.items()))
    bad = [r['part'] for r in rows if not r['valid']]
    if bad: raise ValueError(f'not confirmed, outlines with a defect: {bad}')
    return {**listed, 'status': 'confirmed', 'confirmed_by': by.strip(), 'parts': rows}


def save_list(listed: dict, path: str) -> str:
    text = json.dumps(listed, indent=1)
    with open(path, 'w', encoding='utf-8', newline='\n') as f: f.write(text + '\n')
    return path
