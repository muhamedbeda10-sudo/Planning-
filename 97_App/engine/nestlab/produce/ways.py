"""Capability S6: the ways of laying a block, that is all pieces of one day, laser, material, thickness and sheet size, of one model
or of several together.

    for way in ways(needs, sheet, profile, engines): way.name, way.sheets, way.unique

    free        everything laid once; every sheet may be another program
    kit 1 to 3  whole units laid together and that layout cut again and again, the rest laid on its own (a block of one model)
    repeated    one full sheet that can be cut many times is taken off, then the next one, and what is left is laid freely

Which of them is taken is the rule of `strategy.pick`; here is no choice. Every sheet is judged by the validator, and a way that does
not make exactly the pieces wanted is not given back. The work of a block is counted (`TRIES` layouts a sheet, a fixed budget of the
engine for each), never timed: the same block gives the same ways on any computer, or OutOfTime."""
from __future__ import annotations
import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ..place import EngineError, Job, Need, OutOfTime, Run, run, with_room
from ..place.job import Engine
from ..rules import Profile, Sheet
from .programs import Program, programs

FULLER = (0.03, 0.0, -0.04, -0.08)       # how much fuller than the sheets of the free layout a repeated sheet must be: each is a way
KITS = (1, 2, 3)                         # units of a kit
TRIES = 14                               # layouts that are tried for one repeated sheet
FULL = (0.5, 0.97)                       # a sheet is not reckoned emptier or fuller than this when the runs are guessed


@dataclass(frozen=True, slots=True)
class Search:
    seed: int = 1
    budget: float = 2.0                  # work for one sheet and engine; twice that for a whole layout
    least_margin: float | None = None    # mm: how far the margin may come down for a part that does not fit otherwise


@dataclass(frozen=True)
class Way:
    name: str
    programs: tuple[Program, ...]
    kit: int = 0                         # units of its kit; 0 = none

    @property
    def sheets(self) -> int: return sum(p.runs for p in self.programs)

    @property
    def unique(self) -> int: return len({p.key for p in self.programs})


class Block:
    """What is to be laid, and the layouts made for it so far: the ways ask for many of them twice."""

    def __init__(self, needs: Sequence[Need], sheet: Sheet, profile: Profile, engines: Sequence[Engine], how: Search = Search()):
        if not engines: raise ValueError('no engine is given')
        if how.least_margin is not None: profile = with_room(Job(sheet, needs, profile), how.least_margin).profile
        self.sheet, self.profile, self.engines, self.how = sheet, profile, tuple(engines), how
        self.why: list[str] = []                                          # what kept an engine from laying something
        self.shapes = {n.shape.name: n.shape for n in needs}
        self.wanted = Counter({n.shape.name: n.count for n in needs})
        self._area = {k: s.polygon.area for k, s in self.shapes.items()}
        self._room = sheet.length * sheet.width
        self._laid: dict[tuple, Run | None] = {}

    def fill(self, pieces: Mapping[str, int]) -> float:
        """The pieces' area in sheets."""
        return sum(self._area[k] * n for k, n in pieces.items()) / self._room

    def lay(self, pieces: Mapping[str, int], one: bool = False) -> Run | None:
        """The best sound layout of all engines: of all pieces the one with the fewest sheets, of one sheet the fullest, which may
        leave pieces out. None: no engine laid them."""
        pieces = {k: pieces[k] for k in self.shapes if pieces.get(k, 0) > 0}
        key = one, tuple(pieces.items())
        if key not in self._laid: self._laid[key] = self._lay(pieces, one)
        return self._laid[key]

    def _lay(self, pieces: dict[str, int], one: bool) -> Run | None:
        job = Job(self.sheet, [Need(self.shapes[k], n) for k, n in pieces.items()], self.profile, 1 if one else None)
        best, worth = None, None
        for e in self.engines:
            try: r = run(job, e, self.how.seed, self.how.budget * (1 if one else 2))
            except OutOfTime: raise                                      # what it would have found is not known: no choice by the load of the computer
            except EngineError as x: self.why.append(f'{e.name}: {x}'); continue
            if not r.reports or not r.valid or r.missing and not one: continue
            w = -sum(self._area[p.shape.name] for p in r.reports[0].layout.pieces) if one else len(r.reports)
            if best is None or w < worth - 1e-6: best, worth = r, w
            if not r.missing and len(r.reports) <= math.ceil(self.fill(pieces) - 1e-9): break                # nothing can be better
        return best

    def rest(self, laid: Sequence[Program]) -> list[Program] | None:
        """The programs with what they leave laid freely; None when that cannot be laid."""
        left = Counter(self.wanted)
        for p in laid:
            for k, n in p.pieces.items(): left[k] -= n * p.runs
        if min(left.values()) < 0: raise ValueError('more pieces than wanted')
        if not any(left.values()): return list(laid)
        r = self.lay(left)
        return None if r is None else [*laid, *programs(r, part='rest' if laid else 'mixed')]


def ways(needs: Sequence[Need], sheet: Sheet, profile: Profile, engines: Sequence[Engine], how: Search = Search(), unit: Mapping[str, int] | None = None,
         units: int = 0) -> list[Way]:
    """unit: the pieces of one unit where the block holds `units` whole units of one model. A block that cannot be laid gives none."""
    return laid(Block(needs, sheet, profile, engines, how), unit, units)


def laid(b: Block, unit: Mapping[str, int] | None = None, units: int = 0) -> list[Way]:
    """The ways of a block, `ways` in other words for who asks the block itself afterwards."""
    out = []

    def add(name: str, made_of: list[Program] | None, kit: int = 0):
        if made_of is None: return
        w = Way(name, _joined(made_of), kit)
        made: Counter = Counter()
        for p in w.programs:
            for k, n in p.pieces.items(): made[k] += n * p.runs
        if made == b.wanted and all(p.report.valid for p in w.programs): out.append(w)
    free = b.rest([])
    add('free', free)
    if free is None or len(free) == 1: return out                        # one program already: nothing to repeat
    sheets = sum(p.runs for p in free)
    for more in FULLER: add(f'repeated {more:+.2f}', b.rest(_repeated(b, b.fill(b.wanted) / sheets + more)))
    if unit and units > 1:
        for k in KITS:
            if k <= units and _kit_bound(b, unit, units, k) <= sheets + 1: add(f'kit {k}', _kit(b, unit, units, k), k)
    return out


def _joined(laid: Sequence[Program]) -> tuple[Program, ...]:
    """Equal programs of one part as one, the most often cut first."""
    found: dict[tuple, Program] = {}
    for p in laid: found[k] = Program(p.run, found[k].runs + p.runs if (k := (p.part, p.key)) in found else p.runs, p.part)
    return tuple(sorted(found.values(), key=lambda p: -p.runs))


def _repeated(b: Block, least: float) -> list[Program]:
    """The sheet that is cut most often among those at least as full as `least`; it is taken off and the next one is looked for,
    until none is cut twice."""
    out: list[Program] = []
    left = Counter(b.wanted)
    while any(left.values()):
        about = max(1, round(b.fill(left) / max(FULL[0], min(FULL[1], least))))
        large = sorted((k for k in left if left[k]), key=lambda k: -b._area[k])[:5]
        guesses = {about, *(math.ceil(about / k) for k in (2, 3, 4, 6)), *(left[k] // n for k in large for n in (1, 2, 3, 4))}
        seen, hit = set(), None
        for runs in sorted((r for r in guesses if 2 <= r <= 2 * about), reverse=True)[:TRIES]:
            offer = {k: min(left[k] // runs, int(b._room // b._area[k]) + 1) for k in b.shapes if left[k] // runs}
            key = tuple(offer.items())
            if key in seen or b.fill(offer) < least: continue
            seen.add(key)
            r = b.lay(offer, one=True)
            if r is None: continue
            p = programs(r, part='repeated')[0]
            if b.fill(p.pieces) < least - 1e-9: continue
            hit = Program(p.run, min(left[k] // n for k, n in p.pieces.items()), p.part)
            break
        if hit is None: break
        out.append(hit)
        left.subtract({k: n * hit.runs for k, n in hit.pieces.items()})
    return out


def _kit_bound(b: Block, unit: Mapping[str, int], units: int, kit: int) -> int:
    times, rest = divmod(units, kit)
    left = {k: n - unit.get(k, 0) * kit * times for k, n in b.wanted.items()}
    return math.ceil(b.fill(unit) * kit - 1e-9) * times + math.ceil(b.fill(left) - 1e-9)


def _kit(b: Block, unit: Mapping[str, int], units: int, kit: int) -> list[Program] | None:
    r = b.lay({k: n * kit for k, n in unit.items()})
    return None if r is None else b.rest(programs(r, units // kit, 'kit'))

