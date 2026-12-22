"""Capability D4: the jobs of an order.

    todo = count(links, units=22, accept={'5mm.dwg #5'}, given={'8mm.dwg #2': 14})
    for stock, job in jobs(todo, sheets={Stock(5.0, 'MS'): Sheet(length, width)}, profile=profile).items(): ...

Nothing is laid on a guess: while a part is open, `count` refuses and says what is open."""
from __future__ import annotations
from collections.abc import Mapping, Set
from dataclasses import replace

from ..geometry import Stock
from ..place import Job, Need
from ..rules import Profile, Shape, Sheet
from .link import NOT_DRAWN, WHY, Drawn, Links


class OpenError(ValueError):
    """Something has to be decided by a person first."""


def count(links: Links, units: int | Mapping[str, int], accept: Set[str] = frozenset(), given: Mapping[str, int] | None = None, leave: Set[str] = frozenset(),
          groups: Mapping[str, str] | None = None) -> list[tuple[Drawn, int]]:
    """Every drawn part with its pieces for the whole order.

    units: complete units, or how many of each assembly of the plan ({'CF': 12, 'TN': 7}); an assembly that is not named is not
    made. By the name of a part: accept = what is open about its link is right; given = its count for a unit, set by a person
    (a doubtful thickness has to be accepted as well); groups = its assembly, where no row tells it; leave = it is not made for
    this order. A row to cut that no drawing shows stops the order as well: it is left out by its id."""
    given, groups, by_group = dict(given or {}), dict(groups or {}), isinstance(units, Mapping)
    if by_group and not units: raise ValueError('units: no assembly is named')
    for n, v in ((('units', units),) if not by_group else tuple(units.items())) + tuple(given.items()):
        if isinstance(v, bool) or not isinstance(v, int) or v < 1: raise ValueError(f'{n}: a whole number of 1 or more, not {v!r}')
    rows = [r for k in links.links for r in k.rows] + list(links.without_part)
    names = {p.name for k in links.links for p in k.parts} | {p.name for p in links.without_row}
    unknown = sorted((set(given) | set(accept) | set(groups)) - names | set(leave) - names - {r.id for r in links.without_part})
    if unknown: raise ValueError(f'no such part: {unknown}')
    twice = sorted(set(leave) & (set(given) | set(accept)))
    if twice: raise ValueError(f'both left out and counted: {twice}')
    empty = sorted(set(units) - {r.group for r in rows} - set(groups.values())) if by_group else []
    if empty: raise OpenError(f'the table has no parts to cut for {empty}')
    out, left = [], []

    def add(p: Drawn, each: int, of: set[str | None]) -> None:
        if not by_group: out.append((p, each * units)); return
        if p.name in groups: of = {groups[p.name]}
        many = {units.get(g, 0) for g in of}
        if None in of or len(many) > 1: left.append(f'{p.name}: which assembly it belongs to is not known')
        elif many != {0}: out.append((p, each * many.pop()))

    for k in links.links:
        told, of = {r.stock.material for r in k.rows}, {r.group for r in k.rows}
        if by_group and None not in of and not of & set(units) and not any(p.name in groups for p in k.parts): continue          # nothing of it is made: what is open does not matter
        for p, n in zip(k.parts, k.counts):
            if p.name in leave: continue
            if p.stock and p.stock.material is None and len(told) == 1 and None not in told: p = replace(p, stock=Stock(p.stock.thickness, *told))        # the drawing leaves it open and every row says the same
            if p.name in given and (not p.doubt or p.name in accept): add(p, given[p.name], of)
            elif p.name not in given and n is not None and (not k.open or p.name in accept): add(p, n, of)
            else: left.append(f'{p.name}: {"; ".join(WHY[w] for w in k.open)}')
    for p in links.without_row:
        if p.name in given and (not p.doubt or p.name in accept): add(p, given[p.name], {None})
        elif p.name not in leave: left.append(f'{p.name}: not in the table' + (f'; {WHY["doubt"]}' if p.doubt else ''))
    for r in links.without_part:
        if r.id not in leave and not (by_group and r.group is not None and r.group not in units): left.append(f'{r.id}: {links.reasons.get(r.id, NOT_DRAWN)}')
    if left: raise OpenError('still open: ' + ' / '.join(left))
    return out


def jobs(todo: list[tuple[Drawn, int]], sheets: Mapping[Stock, Sheet], profile: Profile) -> dict[Stock, Job]:
    """One job for each thickness and material."""
    by: dict[Stock, list[Need]] = {}
    for p, n in todo:
        if p.stock is None or p.stock.thickness is None: raise OpenError(f'{p.name}: {WHY["no_stock"]}')
        by.setdefault(p.stock, []).append(Need(Shape.of(p.name, p.part, stock=p.stock), n))
    missing = sorted(map(str, set(by) - set(sheets)))
    if missing: raise OpenError(f'no sheet size for {missing}')
    return {s: Job(sheets[s], needs, profile) for s, needs in by.items()}
