"""Capability S2: a few units laid together, and that layout cut again and again.

    result = repeated(order, engines, kit=3)                              # 22 units: seven times three, and one on its own
    result, tried = search(order, engines)                                # which kit takes the fewest sheets, then the fewest programs

Every kit holds whole units. What is left over is laid on its own and never rounded up."""
from __future__ import annotations
import math
from collections.abc import Sequence
from dataclasses import dataclass

from ..place import EngineError, Job, Objective, Run, better, run, settle, with_room
from ..place.job import Engine
from .programs import Order, Result, programs


@dataclass(frozen=True, slots=True)
class Search:
    seed: int = 1
    budget: float = 30.0                 # seconds of search for one job and engine
    least_margin: float | None = None    # mm: how far the margin may come down for a part that does not fit otherwise
    fill: float = 1.0                    # part of a sheet nobody fills more than: a lower value leaves out more kits unseen
    sheets: int = 4                      # a kit is not larger than about so many sheets
    tries: int = 6                       # kits that are laid

    def __post_init__(self):
        if not 0 < self.fill <= 1: raise ValueError('fill must be above 0 and at most 1')
        if self.sheets < 1 or self.tries < 1: raise ValueError('sheets and tries must be 1 or more')


def lay(job: Job, engines: Sequence[Engine], how: Search = Search()) -> Run:
    """The best sound run of all engines, each pushed together first (P5): the engines stop as soon as the sheets are the fewest and
    leave the pieces of a half full sheet where they fell. An engine that fails is passed over while another one does it."""
    if not engines: raise ValueError('no engine is given')
    if how.least_margin is not None: job = with_room(job, how.least_margin)
    runs, why = [], []
    for e in engines:
        try: r = run(job, e, how.seed, how.budget)
        except EngineError as x: why.append(f'{e.name}: {x}'); continue
        if r.ok: runs.append(settle(r))
        else: why.append(f'{e.name}: {"violations" if not r.valid else "pieces missing"}')
    if not runs: raise EngineError('no engine laid the job: ' + '; '.join(why))
    return better(runs, Objective(('sheets', 'material', 'cut_length')))


def mixed(order: Order, engines: Sequence[Engine], how: Search = Search()) -> Result:
    """All pieces of all units laid freely."""
    return Result(order, tuple(programs(lay(order.job(order.units, True), engines, how))))


def repeated(order: Order, engines: Sequence[Engine], kit: int, how: Search = Search(), _laid: dict | None = None) -> Result:
    if isinstance(kit, bool) or not isinstance(kit, int) or not 1 <= kit <= order.units: raise ValueError(f'a kit of 1 to {order.units} units, not {kit!r}')
    laid = {} if _laid is None else _laid

    def once(units: int, extra: bool) -> Run:
        if (units, extra) not in laid: laid[units, extra] = lay(order.job(units, extra), engines, how)
        return laid[units, extra]
    times, rest = divmod(order.units, kit)
    out = programs(once(kit, False), times, 'kit')
    if rest or order.extra: out += programs(once(rest, bool(order.extra)), 1, 'rest')
    return Result(order, tuple(out), kit, rest)


def search(order: Order, engines: Sequence[Engine], how: Search = Search()) -> tuple[Result, dict[int, int | None]]:
    """The kit with the fewest sheets, then the fewest programs, then the fewest units; and the sheets of every kit that was
    laid, None where that was not possible. A kit that cannot win by its area alone is not laid. The smallest kit of every such
    bound comes first, then the second one of every bound: a bound no kit reaches does not use up all tries (D163, D176).
    One unit on its own is laid as well where it can win, beyond the tries."""
    if not order.units: raise ValueError('no whole unit to repeat')
    room = order.sheet.usable(order.profile.margins if how.least_margin is None else with_room(order.job(1), how.least_margin).profile.margins).area * how.fill
    if room <= 0: raise EngineError('the margins and zones leave no room on the sheet')
    area = lambda units, extra=(): sum(n.shape.polygon.area * n.count for n in order.each) * units + sum(n.shape.polygon.area * n.count for n in extra)
    least = lambda a: math.ceil(a / room - 1e-9) if a else 0

    def bound(k: int) -> int:
        times, rest = divmod(order.units, k)
        return least(area(k)) * times + least(area(rest, order.extra))
    bounds: dict[int, list[int]] = {}
    for k in range(1, order.units + 1):
        if k == 1 or least(area(k)) <= how.sheets: bounds.setdefault(bound(k), []).append(k)
    kits = sorted((place, low, k) for low, ks in bounds.items() for place, k in enumerate(ks))
    best, tried, laid, failed = None, {}, {}, []
    for _, low, k in sorted(kits, key=lambda x: x[2] == 1):                  # one unit last
        if len(tried) == how.tries and k > 1 or best is not None and low > best.sheets: continue
        try: r = repeated(order, engines, k, how, laid)
        except EngineError as e: failed.append(f'{k}: {e}'); tried[k] = None; continue
        tried[k] = r.sheets
        if best is None or _worth(r) < _worth(best): best = r
    if best is None: raise EngineError('no kit could be laid: ' + '; '.join(failed))
    return best, tried


def _worth(r: Result) -> tuple: return r.sheets, r.unique, r.kit
