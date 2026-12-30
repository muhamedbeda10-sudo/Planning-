"""Capability P1: what is to be laid, what an engine is, and the record of a run.

    r = run(Job(sheet, [Need(shape, 12), ...], profile), Nestbolt(path), seed=1, budget=30)
    r.ok                    # every piece is laid and the validator found nothing

An engine only proposes. Every sheet it gives is judged by the validator, and every piece is counted. An engine that is not
there or fails is an error; taking another one instead happens only through `run_first`, and the record says so."""
from __future__ import annotations
import hashlib
import json
import math
import time
from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field, fields, replace
from functools import cached_property
from typing import Protocol

import numpy as np
import shapely

from ..rules import TOL, Layout, Margins, Piece, Placement, Profile, Report, Shape, Sheet, Turning, validate
from .sizes import edge_angles, sizes


HAIR = 2 * TOL                           # mm: two things this far apart touch no more


def distances(p: Profile, apart: bool = False) -> tuple[Margins, float, float]:
    """The margins, the gap and the clearance in holes an engine must keep: where a line may not be shared, not to touch is
    part of the rule. apart: nothing touches."""
    sides = {f.name: getattr(p.margins, f.name) for f in fields(Margins)}
    if apart or not p.lines.sheet_edge: sides = {k: v or HAIR for k, v in sides.items()}
    least = HAIR if apart or not p.lines.allowed else 0.0
    return Margins(**sides), max(p.gap, least), max(p.hole_clearance, least)


class EngineError(RuntimeError):
    """The engine is not there, refused the job or did not finish."""


class OutOfTime(EngineError):
    """The clock stopped the engine: on a computer with less to do it might have finished."""


@dataclass(frozen=True)
class Need:
    shape: Shape
    count: int


@dataclass(frozen=True)
class Job:
    sheet: Sheet
    needs: tuple[Need, ...]
    profile: Profile
    sheets: int | None = None            # how many there are; None = as many as it takes
    apart: bool = False                  # for the engine: no part may touch another one ...
    flat: bool = False                   # ... and what may lie in a hole holds nothing itself. `run` asks for it where the rules need it

    def __post_init__(self):
        object.__setattr__(self, 'needs', tuple(self.needs))
        names = [n.shape.name for n in self.needs]
        if len(set(names)) < len(names): raise ValueError('two shapes of one job have the same name')
        for v, least in (*((n.count, 1) for n in self.needs), *(() if self.sheets is None else ((self.sheets, 1),))):
            if isinstance(v, bool) or not isinstance(v, int) or v < least: raise ValueError(f'a count must be a whole number of {least} or more, not {v!r}')
        for n in self.needs:
            if n.shape.stock is not None and self.sheet.stock is not None and n.shape.stock != self.sheet.stock: raise ValueError(f'{n.shape.name}: of another stock than the sheet')

    def turning(self, shape: Shape) -> Turning: return shape.turning or self.profile.turning

    @cached_property
    def shapes(self) -> dict[str, Shape]: return {n.shape.name: n.shape for n in self.needs}

    @cached_property
    def wanted(self) -> dict[str, int]: return {n.shape.name: n.count for n in self.needs}

    @cached_property
    def hash(self) -> str:
        """The same for the same task, whatever the order of the parts."""
        plain = lambda g: shapely.to_wkb(shapely.normalize(g), hex=True)
        turn = lambda t: [list(map(float, t.angles)), None if t.step is None else float(t.step), t.mirror]
        needs = sorted([n.shape.name, n.count, plain(n.shape.polygon), turn(self.turning(n.shape)), sorted(n.shape.closed_holes), repr(n.shape.stock)] for n in self.needs)
        s = self.sheet
        text = json.dumps([[float(s.length), float(s.width), sorted(map(plain, s.zones)), repr(s.stock)], needs, self.profile.hash, self.sheets])
        return hashlib.sha256(text.encode()).hexdigest()[:12]


@dataclass(frozen=True)
class Proposal:
    """What an engine gives back."""
    sheets: tuple[tuple[tuple[str, Placement], ...], ...]         # for each sheet the name of each shape and where it lies
    repeatable: bool                                              # the same job, seed and budget give the same sheets


def with_room(job: Job, least: float) -> Job:
    """The job with a smaller margin where a part does not fit otherwise: as much as the largest part leaves, never below
    `least`. A job whose parts all fit stays as it is; a margin is not given up to save material."""
    m = job.profile.margins
    sides = np.array([[m.left, m.right], [m.bottom, m.top]])
    room = np.full(len(job.needs), math.inf)
    for k, n in enumerate(job.needs):
        turning = job.turning(n.shape)
        angles = np.concatenate([flat := edge_angles(n.shape.polygon), flat + 90.0, np.arange(0.0, 180.0, 0.5)]) if turning.free else np.array(turning.listed())
        if turning.mirror: angles = np.concatenate([angles, -angles])
        spare = np.array([job.sheet.length, job.sheet.width]) - sizes(n.shape.polygon, angles)
        # the smaller side gives nothing until the other one has come down to it
        need = np.where(sides.sum(axis=1) <= spare + TOL, math.inf, np.where(spare / 2 <= sides.min(axis=1), spare / 2, spare - sides.min(axis=1)))
        room[k] = need.min(axis=1).max()
    if not len(room) or math.isinf(room.min()): return job
    most = math.floor(room.min() * 100 + 1e-6) / 100
    if most < least: raise EngineError(f'{job.needs[int(room.argmin())].shape.name} does not fit on the sheet with a margin of {least:g} mm')
    margins = Margins(**{f.name: min(getattr(m, f.name), most) for f in fields(Margins)})
    return replace(job, profile=replace(job.profile, margins=margins, name=f'{job.profile.name}, margin {most:g}'))


class Engine(Protocol):
    name: str
    version: str

    def place(self, job: Job, seed: int, budget: float) -> Proposal: ...


@dataclass(frozen=True)
class Run:
    job: Job
    engine: str
    version: str
    seed: int
    budget: float                        # seconds of search given
    seconds: float                       # what it took
    repeatable: bool
    reports: tuple[Report, ...]          # one for each sheet
    missing: dict[str, int]              # pieces that were not laid; below 0: laid too often
    degraded: str | None = None          # why this is not the engine that was asked for first
    steps: tuple[str, ...] = field(default=())       # what was done to the layout after the engine
    apart: bool = False                  # laid so that nothing touches

    @property
    def layouts(self) -> tuple[Layout, ...]: return tuple(r.layout for r in self.reports)

    @property
    def valid(self) -> bool: return all(r.valid for r in self.reports)

    @property
    def ok(self) -> bool: return self.valid and not self.missing

    def record(self) -> dict:
        """Everything needed to run it again and to know what came out, as plain data."""
        return {'job': self.job.hash, 'profile': self.job.profile.name, 'profile_hash': self.job.profile.hash, 'engine': self.engine, 'version': self.version, 'seed': self.seed,
                'budget_s': self.budget, 'seconds': round(self.seconds, 2), 'repeatable': self.repeatable, 'steps': list(self.steps), 'degraded': self.degraded,
                'sheets': len(self.reports), 'pieces': sum(len(r.layout.pieces) for r in self.reports), 'missing': self.missing, 'valid': self.valid,
                'violations': dict(sum((Counter(r.counts()) for r in self.reports), Counter()))}


def run(job: Job, engine: Engine, seed: int = 1, budget: float = 30.0) -> Run:
    """An engine knows no rule about short or crowded common lines and none about the depth in holes. Where its sheets break
    one, it lays the job once more in a way that cannot; the record says so."""
    r = _run(job, engine, seed, budget)
    seconds, now, steps = r.seconds, job, ()
    while True:
        again = stricter(now, {c for x in r.reports for c in x.counts()})
        if again is None: break
        steps += (*(['laid again without touching'] if again.apart and not now.apart else []), *(['laid again without depth'] if again.flat and not now.flat else []))
        now = again
        start = time.perf_counter()
        try: r = _run(now, engine, seed, budget)
        except OutOfTime: raise                                                # the clock decides nothing
        except EngineError as e:                                               # what there is stays, with its violations
            steps += (f'not possible: {e}',); seconds += time.perf_counter() - start
            break
        seconds += r.seconds
    return replace(r, job=job, seconds=seconds, steps=steps, apart=r.job.apart)


def stricter(job: Job, codes: Collection[str]) -> Job | None:
    """The job so that these violations, of rules no engine knows, cannot come again; None = nothing is left to change."""
    apart, flat = job.apart or not {'short_line', 'crowded_line'}.isdisjoint(codes), job.flat or 'hole_depth' in codes
    return None if (apart, flat) == (job.apart, job.flat) else replace(job, apart=apart, flat=flat)


def _run(job: Job, engine: Engine, seed: int, budget: float) -> Run:
    start = time.perf_counter()
    proposal = engine.place(job, seed, budget)
    seconds = time.perf_counter() - start
    reports = [validate(Layout(job.sheet, [Piece(f'{name}#{k}', job.shapes[name], at) for k, (name, at) in enumerate(sheet)]), job.profile) for sheet in proposal.sheets if sheet]
    laid = Counter(name for sheet in proposal.sheets for name, _ in sheet)
    missing = {name: n - laid[name] for name, n in job.wanted.items() if n != laid[name]}
    if job.sheets is not None and len(reports) > job.sheets: raise EngineError(f'{engine.name} used {len(reports)} sheets of {job.sheets}')
    return Run(job, engine.name, engine.version, seed, budget, seconds, proposal.repeatable, tuple(reports), missing)


def run_first(job: Job, engines: Sequence[Engine], seed: int = 1, budget: float = 30.0) -> Run:
    """The first engine whose result is ok. The record of any other than the first says why it was taken."""
    why: list[str] = []
    for engine in engines:
        try: r = run(job, engine, seed, budget)
        except EngineError as e: why.append(f'{engine.name}: {e}'); continue
        if r.ok: return replace(r, degraded='; '.join(why) or None)
        why.append(f'{engine.name}: {"violations" if not r.valid else "pieces missing"}')
    raise EngineError('no engine laid the job: ' + '; '.join(why))
