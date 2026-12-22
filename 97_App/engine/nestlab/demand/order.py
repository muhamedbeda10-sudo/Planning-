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
from .link import WHY, Drawn, Links


class OpenError(ValueError):
    """Something has to be decided by a person first."""


def count(links: Links, units: int, accept: Set[str] = frozenset(), given: Mapping[str, int] | None = None, leave: Set[str] = frozenset()) -> list[tuple[Drawn, int]]:
    """Every drawn part with its pieces for the whole order. By the name of a part: accept = what is open about its link is
    right; given = its count for a unit, set by a person (a doubtful thickness has to be accepted as well); leave = it is not made for this order.
    What the table wants and no drawing shows is not refused here: it is in the list of differences."""
    given = dict(given or {})
    for n, v in (('units', units), *given.items()):
        if isinstance(v, bool) or not isinstance(v, int) or v < 1: raise ValueError(f'{n}: a whole number of 1 or more, not {v!r}')
    names = {p.name for k in links.links for p in k.parts} | {p.name for p in links.without_row}
    unknown = sorted((set(given) | set(accept) | set(leave)) - names)
    if unknown: raise ValueError(f'no such part: {unknown}')
    twice = sorted(set(leave) & (set(given) | set(accept)))
    if twice: raise ValueError(f'both left out and counted: {twice}')
    out, left = [], []
    for k in links.links:
        told = {r.stock.material for r in k.rows} - {None}
        for p, n in zip(k.parts, k.counts):
            if p.name in leave: continue
            if p.stock and p.stock.material is None and len(told) == 1: p = replace(p, stock=Stock(p.stock.thickness, *told))        # the drawing leaves it open
            if p.name in given and (not p.doubt or p.name in accept): out.append((p, given[p.name] * units))
            elif p.name not in given and n is not None and (not k.open or p.name in accept): out.append((p, n * units))
            else: left.append(f'{p.name}: {"; ".join(WHY[w] for w in k.open)}')
    for p in links.without_row:
        if p.name in given and (not p.doubt or p.name in accept): out.append((p, given[p.name] * units))
        elif p.name not in leave: left.append(f'{p.name}: not in the table' + (f'; {WHY["doubt"]}' if p.doubt else ''))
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
