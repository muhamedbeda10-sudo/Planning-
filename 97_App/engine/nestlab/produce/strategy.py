"""Capabilities S3 and S5: which way of laying an order is taken, as a rule somebody wrote down, and several ways side by side.

    made, left = produce(order, REPEAT_FILL, engines, later, model='A')
    for row in compare(order, PRESETS, engines, later, model='A'): print(row)

Repeat first: a repeated kit is taken, unless the free layout needs fewer sheets with no more programs. Within: the kit is taken
while it needs at most so many sheets more than the free layout and saves programs (or sheets)."""
from __future__ import annotations
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from ..place import EngineError
from ..place.job import Engine
from .programs import Order, Result
from .pull import SCOPES, Later, fill
from .repeat import Search, mixed, repeated, search

WORTH = 5                                # programs one sheet more must save (the owner's word, 2026-12-30)

RULES = ('repeat', 'mixed', 'repeat_first', 'within')


@dataclass(frozen=True, slots=True)
class Strategy:
    name: str
    rule: str = 'repeat_first'
    kit: int | None = None               # units of a kit; None = searched
    extra_sheets: int = 1                # rule within: the larger of the two counts
    extra_share: float = 0.03
    pull: bool = False                   # fill the free room with pieces of later days
    scope: str = 'same_model_fillers'
    days: int | None = None

    def __post_init__(self):
        if self.rule not in RULES: raise ValueError(f'rule is one of {RULES}, not {self.rule!r}')
        if self.scope not in SCOPES: raise ValueError(f'scope is one of {SCOPES}, not {self.scope!r}')
        if self.extra_sheets < 0 or self.extra_share < 0: raise ValueError('what is allowed must be 0 or more')


# the nesting methods of the planner under their names (D080; operator and repeat_fill take a cheaper free layout, D180, D183)
OPERATOR = Strategy('operator')
REPEAT_FILL = Strategy('repeat_fill', pull=True)
HYBRID = Strategy('hybrid', 'mixed', pull=True)
AUTO = Strategy('auto', 'within', pull=True)
PRESETS = (OPERATOR, REPEAT_FILL, HYBRID, AUTO)


def choose(kit: Result, free: Result, strategy: Strategy) -> Result:
    """The one the rule takes, with the reason in its notes."""
    if strategy.rule == 'repeat_first': take = not (free.sheets < kit.sheets and free.unique <= kit.unique)
    elif strategy.rule == 'within': take = kit.sheets <= free.sheets + max(strategy.extra_sheets, strategy.extra_share * free.sheets) and (kit.sheets < free.sheets or kit.unique < free.unique)
    else: take = strategy.rule == 'repeat'
    said = f'kit of {kit.kit}: {kit.sheets} sheets, {kit.unique} programs; laid freely: {free.sheets} sheets, {free.unique} programs'
    r = kit if take else free
    return replace(r, notes=(*r.notes, f'{said}; taken: {"the kit" if take else "laid freely"} ({strategy.rule})'))


def produce(order: Order, strategy: Strategy, engines: Sequence[Engine], later: Sequence[Later] = (), model: str = '', how: Search = Search(), _done: dict | None = None) -> tuple[Result, list[Later]]:
    """The programs of the order and what is left of the later days."""
    done = {} if _done is None else _done

    def once(key, make):
        if key not in done: done[key] = make()
        return done[key]
    kit = lambda: once(strategy.kit, lambda: search(order, engines, how)[0] if strategy.kit is None else repeated(order, engines, min(strategy.kit, order.units), how))
    free = lambda: once('mixed', lambda: mixed(order, engines, how))
    if not order.units: r = free()                                             # only single pieces are left
    elif strategy.rule == 'repeat': r = kit()
    elif strategy.rule == 'mixed': r = free()
    else:
        found, why = {}, []
        for name, make in (('kit', kit), ('free', free)):
            try: found[name] = make()
            except EngineError as e: why.append(f'{name}: {e}')
        if not found: raise EngineError('; '.join(why))
        r = choose(found['kit'], found['free'], strategy) if len(found) == 2 else replace(next(iter(found.values())), notes=tuple(why))
    return fill(r, later, engines, model, how, strategy.scope, strategy.days) if strategy.pull and later else (r, list(later))


def compare(order: Order, strategies: Sequence[Strategy], engines: Sequence[Engine], later: Sequence[Later] = (), model: str = '', how: Search = Search()) -> list[dict]:
    """The numbers of every strategy for the same order, in the order given. The same layout is not searched twice."""
    done: dict = {}
    out = []
    for s in strategies:
        try: r, left = produce(order, s, engines, later, model, how, done)
        except EngineError as e: out.append({'strategy': s.name, 'ok': False, 'why': str(e)}); continue
        out.append({'strategy': s.name, **r.numbers(), 'later_left': sum(x.count for x in left), 'why': '; '.join(r.notes)})
    return out


@dataclass(frozen=True, slots=True)
class Offer:
    """One way a block can be laid, by its figures. what: whatever the caller wants back."""
    name: str
    sheets: int
    programs: int
    kit: int = 0                         # units of its kit; 0 = none
    what: object = None


def pick(offers: Sequence[Offer], length: Callable[[Offer], float] = lambda o: 0.0, more: Callable[[int, int], bool] = lambda n, least: True, worth: int = WORTH) -> tuple[Offer, str]:
    """The one choice between the ways of a block, of a plan and of a trial alike, and its reason: the fewest sheets, among those
    the fewest programs, among those the shortest cut, then the smaller kit; what is still equal goes to the one given first.
    One sheet more than the fewest is taken where `more(sheets, fewest)` allows it and it saves `worth` programs or more (0: never).
    length is asked only of the ways it has to decide between."""
    if not offers: raise ValueError('no way to choose from')

    def best(n: int) -> Offer | None:
        some = [o for o in offers if o.sheets == n]
        few = min((o.programs for o in some), default=0)
        some = [o for o in some if o.programs == few]
        return min(some, key=lambda o: (round(length(o), 1), o.kit)) if len(some) > 1 else some[0] if some else None
    least = min(o.sheets for o in offers)
    a = best(least)
    b = best(least + 1) if worth > 0 and more(least + 1, least) else None
    if b is not None and a.programs - b.programs >= worth:
        return b, f'{b.name}: {b.sheets} sheets, {b.programs} programs; one sheet more than {a.name} for {a.programs - b.programs} programs fewer'
    return a, f'{a.name}: {a.sheets} sheets, {a.programs} programs, the fewest sheets and then the fewest programs'
