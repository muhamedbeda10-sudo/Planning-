"""Capability D7: what two revisions of a model have in common, and what differs.

    held = revisions('tx_cut_parts.csv')                                  # family -> its models in the table
    changes = compare(read_parts(table, a), read_parts(table, b))
    write_changes(changes, 'changes.csv')

It compares what the table says of the parts that are cut. Two rows with the same drawing number are one drawing. Two rows that only
have the same size may still differ in a hole or an outline, so they are kept apart from those."""
from __future__ import annotations
import csv
import re
from collections.abc import Sequence
from dataclasses import dataclass

from .link import AREA, SAME
from .table import Row, family, read_table

FIELDS = {'name': 'name', 'count': 'count for a unit', 'size': 'size', 'area': 'area', 'thickness': 'thickness', 'material': 'material', 'size not known': 'no size to compare'}


@dataclass(frozen=True, slots=True)
class Pair:
    a: Row
    b: Row
    what: tuple[str, ...]                # keys of FIELDS that differ; empty = the same
    drawing: bool                        # both rows name the same drawing

    @property
    def sure(self) -> bool: return not (self.a.doubt or self.b.doubt)


@dataclass(frozen=True, slots=True)
class Changes:
    pairs: tuple[Pair, ...]
    only_a: tuple[Row, ...]
    only_b: tuple[Row, ...]

    @property
    def one_drawing(self) -> list[Pair]: return [p for p in self.pairs if not p.what and p.drawing]

    @property
    def same_in_table(self) -> list[Pair]: return [p for p in self.pairs if not p.what and not p.drawing]

    @property
    def changed(self) -> list[Pair]: return [p for p in self.pairs if p.what]


def revisions(path: str) -> dict[str, list[str]]:
    """family -> the revisions of it the table holds, where there is more than one."""
    out: dict[str, list[str]] = {}
    for m in read_table(path): out.setdefault(family(m), []).append(m)
    return {f: sorted(ms) for f, ms in sorted(out.items()) if len(ms) > 1}


def compare(a: Sequence[Row], b: Sequence[Row]) -> Changes:
    """Rows of the same assembly are paired, the surest first: everything the same; the same name and size; the same size; the
    same name, the closest size first and then the one with the fewest differences. Whatever is left is only in one of them."""
    left_a, left_b = [r for r in a if r.cut], [r for r in b if r.cut]
    pairs = []
    steps = (lambda x, y, w: not w and _drawing(x, y), lambda x, y, w: not w, lambda x, y, w: 'name' not in w and _sized(w),
             lambda x, y, w: _sized(w), lambda x, y, w: 'name' not in w)
    for fits in steps:
        found = sorted(((_off(x, y), len(_what(x, y)), i, j) for i, x in enumerate(left_a) for j, y in enumerate(left_b) if x.group == y.group and fits(x, y, _what(x, y))))
        used_a, used_b = set(), set()
        for *_, i, j in found:
            if i in used_a or j in used_b: continue
            used_a.add(i); used_b.add(j)
            pairs.append(Pair(left_a[i], left_b[j], _what(left_a[i], left_b[j]), _drawing(left_a[i], left_b[j])))
        left_a = [r for i, r in enumerate(left_a) if i not in used_a]; left_b = [r for j, r in enumerate(left_b) if j not in used_b]
    return Changes(tuple(pairs), tuple(left_a), tuple(left_b))


def _drawing(x: Row, y: Row) -> bool: return x.design is not None and x.design == y.design


def _sized(what: tuple[str, ...]) -> bool: return not {'size', 'size not known', 'thickness', 'material'} & set(what)


def _off(x: Row, y: Row) -> float:
    """How far apart two sizes are; nothing to compare = as far as can be."""
    if x.length and y.length and x.width and y.width: return max(abs(x.length - y.length), abs(x.width - y.width))
    return float('inf')


def _word(name: str) -> str: return re.sub(r'\W+', ' ', name).strip().lower()


def _what(x: Row, y: Row) -> tuple[str, ...]:
    off, bare = _off(x, y), not any((x.length, x.width, y.length, y.width))
    return tuple(k for k, differs in (('name', _word(x.name) != _word(y.name)), ('count', x.count is None or x.count != y.count),
                                      ('size', SAME < off < float('inf')), ('size not known', off == float('inf') and not (bare and _drawing(x, y))),       # one drawing: the size is on it
                                      ('area', x.area is not None and y.area is not None and abs(x.area - y.area) > AREA * x.area),
                                      ('thickness', x.stock.thickness != y.stock.thickness), ('material', x.stock.material != y.stock.material)) if differs)


COLUMNS = ('what', 'assembly', 'row a', 'name a', 'size a', 'stock a', 'count a', 'row b', 'name b', 'size b', 'stock b', 'count b', 'table not sure')


def write_changes(changes: Changes, path: str) -> str:
    """Everything, what is the same as well."""
    side = lambda r: (r.id, r.name, f'{r.length:g} x {r.width:g}' if r.length and r.width else '', str(r.stock), '' if r.count is None else r.count) if r else ('',) * 5
    line = lambda what, a, b: (what, (a or b).group or '', *side(a), *side(b), ' | '.join(dict.fromkeys(r.doubt for r in (a, b) if r and r.doubt)))
    with open(path, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f); w.writerow(COLUMNS)
        for p in changes.pairs:
            w.writerow(line('; '.join(FIELDS[k] for k in p.what) or ('one drawing' if p.drawing else 'the same in the table, two drawings'), p.a, p.b))
        w.writerows([line('only in a', r, None) for r in changes.only_a] + [line('only in b', None, r) for r in changes.only_b])
    return path
