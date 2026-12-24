"""Capabilities D2 and D3: which row of the table each drawn part is, and a list of what does not agree.

    parts = drawn(identify(sheets), [propose(s) for s in sheets])         # what G7 settled: the drawing per thickness is right
    links = link(parts, rows)
    write_differences(links, 'differences.csv')

A row and a drawn part belong together when size, thickness and material agree. What agrees in all but one of them is linked as
well, but stays open until somebody accepts it. Names are not compared: the drawings carry none."""
from __future__ import annotations
import csv
from collections.abc import Mapping, Sequence, Set
from dataclasses import dataclass, field, replace

from ..geometry import Grouping, Identity, Part, Stock, settle
from ..geometry.grouping import Place
from .table import Row, material

SAME = 1.0                               # mm: two sizes this close are the same size
AREA = 0.002                             # part of an area: two areas this close are the same area
NEAR = 15.0                              # mm: two sizes this close may be the same part in two versions
TURNED = 0.2                             # part of a size: how far the boxes of one part may differ, by the way it was measured

# what a link rests on: the first ones are sure, the others are open
SURE = {'size': 'size, thickness and material agree', 'area': 'area, thickness and material agree; the size was measured another way'}
OPEN = {'thickness': 'the same part in another thickness', 'material': 'the same part in another material', 'near': 'nearly the same size'}
WHY = {**OPEN, 'not_shared_out': 'the count cannot be shared out among the drawn parts', 'no_count': 'the table has no count', 'derived': 'the count was worked out from a nest, not read from a drawing',
       'similar': 'the count is that of another model', 'unsure': 'the table itself is not sure of this row', 'several_rows': 'several rows have this size and one part is drawn', 'one_each': 'one row for several drawn parts: one of each?',
       'area': 'the size is the same, the area is not', 'two_materials': 'the rows name more than one material', 'row_material': 'the table names no material that is known', 'doubt': 'another heading is nearly as close: the thickness or the material is doubtful',
       'complete_only': 'drawn only in the complete drawing, not in a drawing for its thickness', 'no_stock': 'the thickness is not said',
       'shape': 'the library is not sure of the shape', 'other_stock': 'the library holds the shape for another thickness or material than the table', 'cut_differs': 'the library notes that another shape was cut', 'size': 'the shape has another size than the table', 'no_size': 'the table gives no size to check the shape with'}

NOT_DRAWN = 'in the table, not drawn'


@dataclass(frozen=True, slots=True)
class Drawn:
    """One part to make, as stage 1 settled it."""
    name: str
    part: Part
    stock: Stock | None
    length: float
    width: float
    area: float
    how: str                             # of G7: same, replaced, only_complete, only_thickness; library = not from a drawing of the order
    doubt: bool = False                  # no drawing says the stock without a doubt


@dataclass(frozen=True, slots=True)
class Link:
    """Rows and drawn parts that are the same thing. Usually one of each."""
    parts: tuple[Drawn, ...]
    rows: tuple[Row, ...]
    basis: str                           # a key of SURE or OPEN; library = by the id of the row
    counts: tuple[int | None, ...]       # for one unit, for each of the parts
    open: tuple[str, ...]                # keys of WHY: what somebody has to accept

    @property
    def settled(self) -> bool: return bool(self.parts and self.rows) and not self.open


@dataclass(frozen=True, slots=True)
class Links:
    links: tuple[Link, ...]              # with both sides
    without_row: tuple[Drawn, ...]       # drawn, but the table has nothing like it
    without_part: tuple[Row, ...]        # cut from sheet by the table, but not drawn
    reasons: Mapping[str, str] = field(default_factory=dict)        # id of such a row -> why, where more is known than NOT_DRAWN


def drawn(found: Identity, groupings: Sequence[Grouping], complete: int | None = 0, stocks: Mapping[str, Stock] | None = None,
          leave: Set[str] = frozenset()) -> list[Drawn]:
    """complete: which of the drawings is the complete one; None = there is none. stocks: file name -> its stock, for a drawing
    that does not say it; what a drawing says itself is not changed. leave: outlines with a defect that are not needed, by name;
    any other one stops the order, since it would be missing from it."""
    out, stocks = [], dict(stocks or {})
    source = lambda sheet: sheet.recognition.topology.drawing.source
    named = [source(g.sheet) for g in groupings]
    unclear = sorted(n for n in stocks if named.count(n) != 1)
    if unclear: raise ValueError(f'not the name of exactly one drawing: {unclear}')
    defects = [_name(found.sheets[r.sheet], r.part) for r in found.not_compared]
    bad = set(defects)
    if len(bad) < len(defects): raise ValueError(f'two drawings have the same file name: {sorted(n for n in bad if defects.count(n) > 1)}')
    if set(leave) - bad: raise ValueError(f'no outline with a defect: {sorted(set(leave) - bad)}')
    if bad - set(leave): raise ValueError('outlines with a defect, which would be missing from the order: ' + ', '.join(sorted(bad - set(leave))))
    groupings = [replace(g, places=tuple(_filled(p, stocks.get(n)) for p in g.places)) for n, g in zip(named, groupings)]
    whole = -1 if complete is None else complete
    kind_of = {r: k for k in found.kinds for r in k.members}
    for s in settle(found, groupings, whole):
        sheet = found.sheets[s.use.sheet]
        c = sheet.parts[s.use.part]
        name = _name(sheet, s.use.part)
        if any(d.name == name for d in out): name = f'{name} ({s.stock})'
        if any(d.name == name for d in out): raise ValueError(f'two drawings have the same file name: {name}')
        place = lambda refs: [groupings[r.sheet].places[r.part] for r in refs]
        places = place(r for r in kind_of[s.use].members if s.how == 'only_complete' or r.sheet != whole), place(s.complete)
        out.append(Drawn(name, c.part, s.stock, c.measures.box.length, c.measures.box.width, c.measures.net_area, s.how, any(_doubtful(s.stock, x, *places) for x in ('thickness', 'material'))))
    return out


def _doubtful(stock: Stock | None, name: str, own: list[Place], complete: list[Place]) -> bool:
    """Whether no drawing that says this thickness or material does so without a doubt. One that names another stock says nothing
    about this one; the complete one counts only where the others say nothing."""
    v = stock and getattr(stock, name)
    if v is None: return False
    fits = lambda p: p.stock is not None and getattr(p.stock, name) == v and all(None in x or x[0] == x[1] for x in ((p.stock.thickness, stock.thickness), (p.stock.material, stock.material)))
    says = [p for p in own if fits(p)] or [p for p in complete if fits(p)]
    return bool(says) and all('between' in p.open for p in says)


def _filled(p: Place, given: Stock | None) -> Place:
    """What the drawing leaves open from what the caller says; and the material in the words of the tables."""
    s = p.stock or Stock(None, None)
    word = lambda m: material(m) or m
    both = Stock(s.thickness if s.thickness is not None or not given else given.thickness, word(s.material) or (word(given.material) if given else None))
    if both == s: return p
    return replace(p, stock=both, **({'basis': 'changed', 'open': tuple(o for o in p.open if o == 'between')} if both.thickness is not None and s.thickness is None else {}))


def _name(sheet, n: int) -> str: return f'{sheet.recognition.topology.drawing.source} #{n + 1}'


def link(parts: Sequence[Drawn], rows: Sequence[Row]) -> Links:
    """Step by step, the surest first; what is linked in one step is out of the next."""
    left_parts, left_rows, out = list(range(len(parts))), [k for k, r in enumerate(rows) if r.cut], []
    for basis in ('both', *SURE, *OPEN):
        pairs = [(p, r) for p in left_parts for r in left_rows if _fits(basis, parts[p], rows[r])]
        if basis == 'near': pairs = _closest(pairs, parts, rows)
        for ps, rs in _together(pairs):
            out.append(_linked([parts[p] for p in ps], [rows[r] for r in rs], 'size' if basis == 'both' else basis))
            left_parts = [p for p in left_parts if p not in ps]; left_rows = [r for r in left_rows if r not in rs]
    return Links(tuple(out), tuple(parts[p] for p in left_parts), tuple(rows[r] for r in left_rows))


def _off(p: Drawn, r: Row) -> float | None:
    return max(abs(p.length - r.length), abs(p.width - r.width)) if r.length and r.width else None


def _near_area(p: Drawn, r: Row) -> bool: return r.area is not None and abs(p.area - r.area) <= AREA * r.area


def _fits(basis: str, p: Drawn, r: Row) -> bool:
    off = _off(p, r)
    size, area = off is not None and off <= SAME, _near_area(p, r)
    # an area alone is a number many shapes can have: the size must not speak against it
    alike = size or area and (off is None or off <= TURNED * p.length)
    same = lambda a, b: a is None or b is None or a == b
    thick = p.stock is not None and p.stock.thickness is not None and p.stock.thickness == r.stock.thickness
    made_of = p.stock is None or same(p.stock.material, r.stock.material)
    if basis == 'both': return thick and made_of and size and area
    if basis == 'size': return thick and made_of and size
    if basis == 'area': return thick and made_of and alike
    if basis == 'thickness': return not thick and made_of and alike
    if basis == 'material': return thick and not made_of and alike
    return thick and made_of and off is not None and off <= NEAR


def _closest(pairs, parts, rows):
    """One row for one part, the closest pairs first."""
    out = []
    for p, r in sorted(pairs, key=lambda x: (_off(parts[x[0]], rows[x[1]]), x)):
        if all(p != q and r != s for q, s in out): out.append((p, r))
    return out


def _together(pairs: list[tuple[int, int]]) -> list[tuple[list[int], list[int]]]:
    """Pairs that hang together make one group."""
    groups: list[tuple[set[int], set[int]]] = []
    for p, r in pairs:
        touched = [g for g in groups if p in g[0] or r in g[1]]
        groups = [g for g in groups if g not in touched] + [({p}.union(*(g[0] for g in touched)), {r}.union(*(g[1] for g in touched)))]
    return sorted((sorted(a), sorted(b)) for a, b in groups)


def _linked(parts: list[Drawn], rows: list[Row], basis: str) -> Link:
    counts, why = _shared_out(parts, rows)
    open_ = [*([basis] if basis in OPEN else []), *why, *dict.fromkeys(r.doubt for r in rows if r.doubt)]
    if any(r.stock.material is None for r in rows): open_.append('row_material')
    if basis == 'size' and any(r.area is not None and not any(_near_area(p, r) for p in parts) for r in rows): open_.append('area')
    if any(p.doubt for p in parts): open_.append('doubt')
    if any(p.stock is None or p.stock.thickness is None for p in parts): open_.append('no_stock')
    if any(p.how == 'only_complete' for p in parts): open_.append('complete_only')
    return Link(tuple(parts), tuple(rows), basis, counts, tuple(open_))


def _shared_out(parts: list[Drawn], rows: list[Row]) -> tuple[tuple[int | None, ...], list[str]]:
    """A count for each part, and why somebody has to look at it. Settled is only what can be meant in one way."""
    n, counts = len(parts), [r.count for r in rows]
    if len({r.stock.material for r in rows} - {None}) > 1: return (None,) * n, ['two_materials']
    if None in counts: return (None,) * n, ['no_count']
    if n == len(counts) and len(set(counts)) == 1: return tuple(counts), []                    # whichever row is which part
    if n == 1: return (sum(counts),), ['several_rows']
    if sum(counts) == n: return (1,) * n, ['one_each']
    return (None,) * n, ['not_shared_out']


COLUMNS = ('what', 'drawn as', 'drawn size', 'drawn thickness', 'row', 'name in the table', 'size in the table', 'thickness in the table', 'count for a unit', 'cut for a unit')


def differences(links: Links, cut: Mapping[str, float] | None = None) -> list[dict]:
    """One line for everything that is not settled. cut: name of a drawn part -> how many were cut for a unit; a settled count
    that is not what was cut is then in the list too. What was cut is shown, it decides nothing."""
    cut = dict(cut or {})
    each = lambda v: ' | '.join(map(str, v))                                   # numbers stand in the order of the names: none is dropped
    was = lambda ps: each(f'{cut[p.name]:g}' if p.name in cut else '-' for p in ps)
    size = lambda x: f'{x.length:.1f} x {x.width:.1f}' if x.length and x.width else f'area {x.area:.0f} mm2' if x.area else 'no size'
    said = lambda v: 'not said' if v is None or v.thickness is None else str(v)
    join = lambda v: ' | '.join(dict.fromkeys(map(str, v)))
    lines = []
    for k in links.links:
        other = [p for p, n in zip(k.parts, k.counts) if n is not None and p.name in cut and abs(cut[p.name] - n) > 1e-9]
        if k.settled and not other: continue
        lines.append(('; '.join([WHY[w] for w in k.open] + (['another count was cut'] if other else [])), each(p.name for p in k.parts), join(size(p) for p in k.parts), join(said(p.stock) for p in k.parts), each(r.id for r in k.rows), join(r.name for r in k.rows),
                      join(size(r) for r in k.rows), join(said(r.stock) for r in k.rows), each('-' if r.count is None else r.count for r in k.rows), was(k.parts)))
    for p in links.without_row:
        lines.append(('drawn, not in the table' + ('; ' + WHY['doubt'] if p.doubt else '') + ('; ' + WHY['complete_only'] if p.how == 'only_complete' else ''), p.name, size(p), said(p.stock), '', '', '', '', '', was([p])))
    for r in links.without_part: lines.append((links.reasons.get(r.id, NOT_DRAWN), '', '', '', r.id, r.name, size(r), said(r.stock), '-' if r.count is None else r.count, ''))
    return [dict(zip(COLUMNS, x)) for x in lines]


def write_differences(links: Links, path: str, cut: Mapping[str, float] | None = None) -> str:
    with open(path, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, COLUMNS); w.writeheader(); w.writerows(differences(links, cut))
    return path
