"""Capability S1: an order of units, the cutting programs that make it, and how many units they complete.

    order = Order(sheet, [Need(shape, 2), ...], units=30, profile=profile)        # the counts are for one unit
    made = result(order, [programs(run)])                                          # a program is one layout and how often it is cut
    made.sheets, made.unique, made.complete

A unit is complete when every one of its parts is there. Pieces that are cut for something else (S4) complete nothing."""
from __future__ import annotations
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace

from ..place import Job, Need, Run, metrics
from ..rules import Profile, Report, Sheet


@dataclass(frozen=True)
class Order:
    """Complete units of one thing, on one sheet size of one thickness and material."""
    sheet: Sheet
    each: tuple[Need, ...]               # the pieces of one unit
    units: int
    profile: Profile
    extra: tuple[Need, ...] = ()         # pieces beyond complete units: what is left of an order that was begun
    cut: Mapping[str, int] = field(default_factory=dict)         # pieces that are there already, by the names of the shapes; they are not made again
    goal: int | None = None              # units that are complete with those; None = the units above

    def __post_init__(self):
        object.__setattr__(self, 'each', tuple(self.each)); object.__setattr__(self, 'extra', tuple(self.extra))
        if not self.each: raise ValueError('a unit without a part')
        if any(n.count < 1 for n in (*self.each, *self.extra)): raise ValueError('a part that is not wanted')
        if isinstance(self.units, bool) or not isinstance(self.units, int) or self.units < 0: raise ValueError(f'units: a whole number, not {self.units!r}')
        if not self.units and not self.extra: raise ValueError('an order of nothing')
        if self.goal is None: object.__setattr__(self, 'goal', self.units)
        if self.goal < self.units: raise ValueError(f'{self.units} units are made, but only {self.goal} are wanted')
        for needs in (self.each, self.extra):
            if len({n.shape.name for n in needs}) < len(needs): raise ValueError('a part is given twice')
        shapes = {n.shape.name: n.shape for n in self.each}
        if any(shapes.get(n.shape.name, n.shape) is not n.shape for n in self.extra): raise ValueError('two shapes of one order have the same name')
        self.job(1)

    def job(self, units: int, extra: bool = False) -> Job:
        """The pieces of so many units, with the extra ones or without."""
        counts = Counter({n.shape.name: n.count * units for n in self.each})
        if extra: counts.update({n.shape.name: n.count for n in self.extra})
        shapes = {n.shape.name: n.shape for n in (*self.each, *(self.extra if extra else ()))}
        return Job(self.sheet, [Need(shapes[k], c) for k, c in counts.items() if c], self.profile)

    @property
    def wanted(self) -> dict[str, int]: return self.job(self.units, True).wanted

    def less(self, done: Mapping[str, int]) -> Order | None:
        """The order without pieces that are already cut (by the names of its shapes): the units nothing was taken from, and the
        pieces that are left beyond them. It still counts the units of the whole order as complete. None: nothing is left."""
        left = Counter(self.wanted)
        for name, n in done.items():
            if not 0 <= n <= left.get(name, 0): raise ValueError(f'{name}: {n} pieces cannot be taken off {left.get(name, 0)}')
            left[name] -= n
        units = min(self.units, min(left[n.shape.name] // n.count for n in self.each))
        for n in self.each: left[n.shape.name] -= n.count * units
        shapes = {n.shape.name: n.shape for n in (*self.each, *self.extra)}
        extra = tuple(Need(shapes[k], c) for k, c in left.items() if c)
        return replace(self, units=units, extra=extra, cut=dict(Counter(self.cut) + Counter(done))) if units or extra else None


@dataclass(frozen=True)
class Program:
    """One layout, cut `runs` times."""
    run: Run                             # with this one sheet
    runs: int
    part: str                            # kit, repeated, rest or mixed

    @property
    def report(self) -> Report: return self.run.reports[0]

    @property
    def key(self) -> tuple:
        """The same for two sheets that are cut in the same way."""
        return _key(self.report)

    @property
    def pieces(self) -> Counter: return Counter(p.shape.name for p in self.report.layout.pieces)


def _key(report: Report) -> tuple:
    return tuple(sorted((p.shape.name, round(p.at.x, 3), round(p.at.y, 3), round(p.at.angle % 360.0, 4), p.at.mirrored) for p in report.layout.pieces))


def programs(run: Run, times: int = 1, part: str = 'mixed') -> list[Program]:
    """The sheets of a run, equal ones as one program, the most often cut first. times: the whole run is cut so often."""
    found: dict[tuple, list] = {}
    for r in run.reports:
        found.setdefault(_key(r), []).append(r)
    return [Program(replace(run, reports=(rs[0],), missing={}), len(rs) * times, part) for rs in sorted(found.values(), key=len, reverse=True)]


@dataclass(frozen=True)
class Result:
    order: Order
    programs: tuple[Program, ...]
    kit: int | None = None               # units laid together and repeated; None = all laid freely
    rest: int = 0                        # units after the last whole kit
    pulled: dict[str, int] = field(default_factory=dict)         # pieces for something else, by the name they were given
    notes: tuple[str, ...] = ()
    way: str = ''                        # how it was laid, and every way that was tried: (name, sheets, programs)
    tried: tuple[tuple[str, int, int], ...] = ()

    @property
    def sheets(self) -> int: return sum(p.runs for p in self.programs)

    @property
    def unique(self) -> int:
        """Programs to write: a sheet of the rest that is the same as one of the kit is no other program."""
        return len({p.key for p in self.programs})

    @property
    def made(self) -> Counter:
        """Pieces of this order."""
        out: Counter = Counter()
        for p in self.programs:
            for name, n in p.pieces.items():
                if name not in self.pulled: out[name] += n * p.runs
        return out

    @property
    def missing(self) -> dict[str, int]:
        """Below 0: more than was wanted."""
        made, wanted = self.made, self.order.wanted
        return {n: wanted.get(n, 0) - made[n] for n in sorted(wanted.keys() | made.keys()) if wanted.get(n, 0) != made[n]}

    @property
    def valid(self) -> bool: return all(p.report.valid for p in self.programs)

    @property
    def ok(self) -> bool: return self.valid and not self.missing

    @property
    def complete(self) -> int: return complete(self.order, self.made)

    def finished(self) -> list[int]:
        """Complete units after each sheet, when one kit is cut after the other and then the rest."""
        kits = [p for p in self.programs if p.part == 'kit']
        rounds = self.order.units // self.kit if self.kit and kits else 0
        sheets = [p for _ in range(rounds) for p in kits for _ in range(p.runs // rounds)] + [p for p in self.programs if p.part != 'kit' for _ in range(p.runs)]
        out, have = [], Counter()                                              # `complete` adds what was there before
        for p in sheets:
            have.update({n: c for n, c in p.pieces.items() if n not in self.pulled})
            out.append(complete(self.order, have))
        return out

    def numbers(self) -> dict:
        """What the programs of one result add up to, in the meaning of `metrics`."""
        ms = [(metrics(p.run), p.runs) for p in self.programs]
        total = lambda name: sum(getattr(m, name) * n for m, n in ms)
        area = total('sheet_area')
        return {'sheets': self.sheets, 'programs': self.unique, 'kit': self.kit, 'rest': self.rest, 'complete': self.complete, 'utilisation': total('part_area') / area if area else 0.0,
                'offcut': total('offcut'), 'cut_length': total('cut_length'), 'pierces': total('pierces'), 'pulled': sum(self.pulled.values()), 'ok': self.ok}


def _units(order: Order, have: Counter, n: Need) -> int:
    """Units this part is there for, with what was cut before."""
    return (have[n.shape.name] + order.cut.get(n.shape.name, 0)) // n.count


def complete(order: Order, have: Counter) -> int: return min(order.goal, *(_units(order, have, n) for n in order.each))


def complete_units(results: Sequence[Result]) -> int:
    """Units that are complete over several thicknesses: the one that is furthest behind decides."""
    if not results: raise ValueError('no result to count')
    return min(r.complete for r in results)


def limiting(results: Sequence[Result]) -> list[str]:
    """The parts that keep the next unit from being complete."""
    n = complete_units(results)
    out = []
    for r in results:
        if n >= r.order.goal: continue
        made = r.made
        out += [e.shape.name for e in r.order.each if _units(r.order, made, e) == n]
    return out
