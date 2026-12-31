"""Capabilities S3 and S5: which way of laying is taken, and an order laid with it.

    made, left = produce(order, engines, later, model='A'); made.way, made.tried

There is nothing to pick by hand: every way that fits is laid (`ways`) and `pick` takes one by its figures, for a block of a plan and
for a trial alike."""
from __future__ import annotations
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from ..place import EngineError
from ..place.job import Engine
from ..place.settle import settle
from .programs import Order, Result
from .pull import Later, fill
from .ways import Block, Search, laid

WORTH = 5                                # programs one sheet more must save (the owner's word, 2026-12-30)
CLEAN = 0.1                              # of a sheet: a clean piece larger by less than this decides nothing
ROWS = 'rows'                            # the way of `arrange.py`


@dataclass(frozen=True, slots=True)
class Offer:
    """One way a block can be laid, by its figures. what: whatever the caller wants back."""
    name: str
    sheets: int
    programs: int
    kit: int = 0                         # units of its kit; 0 = none
    what: object = None


def pick(offers: Sequence[Offer], length: Callable[[Offer], float] = lambda o: 0.0, more: Callable[[int, int], bool] = lambda n, least: True, worth: int = WORTH,
         clean: Callable[[Offer], float] = lambda o: 0.0, extra: int = 1, clean_first: bool = False) -> tuple[Offer, str]:
    """The one choice between the ways of a block, of a plan and of a trial alike, and its reason: the fewest sheets, among those
    the fewest programs, among those the one that leaves the largest clean piece of a sheet (in steps of CLEAN), then the way in rows,
    then the shortest cut, then the smaller kit; what is still equal goes to the one given first.
    One sheet more than the fewest is taken where `more(sheets, fewest)` allows it and it saves `worth` programs or more (0: never);
    extra: at most so many more, each for `worth` programs. clean_first: the clean piece is asked before the programs.
    length and clean are asked only of the ways they have to decide between."""
    if not offers: raise ValueError('no way to choose from')

    def best(n: int) -> Offer | None:
        some = [o for o in offers if o.sheets == n]
        if clean_first and len(some) > 1: ends = [round(clean(o) / CLEAN) for o in some]; some = [o for o, e in zip(some, ends) if e == max(ends)]
        few = min((o.programs for o in some), default=0)
        some = [o for o in some if o.programs == few]
        if len(some) < 2: return some[0] if some else None
        room = {id(o): round(clean(o) / CLEAN) for o in some}; most = max(room.values())
        some = [o for o in some if room[id(o)] == most]
        some = [o for o in some if o.name == ROWS] or some
        return min(some, key=lambda o: (round(length(o), 1), o.kit)) if len(some) > 1 else some[0]
    least = min(o.sheets for o in offers)
    a = best(least)
    took = a
    for n in range(least + 1, least + 1 + extra) if worth > 0 else ():
        b = best(n) if more(n, least) else None
        if b is not None and took.programs - b.programs >= worth * (n - took.sheets): took = b
    if took is not a:
        return took, f"{took.name}: {took.sheets} sheets, {took.programs} programs; {'one sheet' if took.sheets == least + 1 else f'{took.sheets - least} sheets'} more than {a.name} for {a.programs - took.programs} programs fewer"
    return a, f'{a.name}: {a.sheets} sheets, {a.programs} programs, the fewest sheets and then {"the largest clean piece" if clean_first else "the fewest programs"}'


def produce(order: Order, engines: Sequence[Engine], later: Sequence[Later] = (), model: str = '', how: Search = Search()) -> tuple[Result, list[Later]]:
    """The programs of the order, laid the best way, and what is left of the later days whose pieces fill the free room."""
    b = Block(order.job(order.units, True).needs, order.sheet, order.profile, engines, how)
    found = laid(b, {n.shape.name: n.count for n in order.each}, order.units)
    if not found: raise EngineError('no engine laid the order: ' + '; '.join(dict.fromkeys(b.why)))
    o, why = pick([Offer(w.name, w.sheets, w.unique, w.kit, w) for w in found])
    # every layout that is kept is pushed together (P5): the engines leave the pieces of a half full sheet where they fell
    made = Result(order, tuple(replace(p, run=settle(p.run)) for p in o.what.programs), o.kit or None, order.units % o.kit if o.kit else 0, notes=(why,), way=o.name,
                  tried=tuple((w.name, w.sheets, w.unique) for w in found))
    return fill(made, later, engines, model, how) if later else (made, [])
