"""Capability S4: the free room of today's sheets, filled with pieces of later days.

    result, left = fill(result, later, engines, model='A')

Today's pieces stay where they are, and no sheet is added. The pieces of the model that is on the sheet come first, and then the
fillers of any model, of each the nearest day first (D167); with the scope `any` the nearest day comes before the model (D045).
The programs that are cut most often choose first, since they need a piece for every run. A piece taken is taken off its own day: `left` is what is still to be made there."""
from __future__ import annotations
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace

import shapely

from ..place import EngineError, Job, Need, run
from ..place.job import Engine
from ..place.nestbolt import opened
from ..place.sizes import least_width
from ..rules import Layout, Piece, Shape, Sheet, validate
from .programs import Program, Result
from .repeat import Search

SCOPES = ('same_model_fillers', 'any')


@dataclass(frozen=True, slots=True)
class Later:
    """Pieces that are due on a later day: day 1 is the next one."""
    day: int
    model: str
    shape: Shape
    count: int
    filler: bool = False                 # may lie on a sheet of any model

    @property
    def name(self) -> str: return f'{self.shape.name} of {self.model}, day {self.day}'


def fill(result: Result, later: Sequence[Later], engines: Sequence[Engine], model: str, how: Search = Search(), scope: str = 'same_model_fillers', days: int | None = None) -> tuple[Result, list[Later]]:
    """days: how many days ahead; None = all that are given. A program that is cut several times takes the same pieces each time,
    so it never takes more than the later day needs."""
    if scope not in SCOPES: raise ValueError(f'scope is one of {SCOPES}, not {scope!r}')
    if any(x.day < 1 or x.count < 1 for x in later): raise ValueError('later pieces need a day of 1 or more and a count of 1 or more')
    names = [x.name for x in later]
    if len(set(names)) < len(names): raise ValueError('the same pieces are given twice for one day')
    if set(names) & set(result.order.wanted): raise ValueError('later pieces have the name of a part of the order')
    left = {x.name: x.count for x in later}
    # what is not known to be the same stock stays away
    stock = result.order.sheet.stock or next((n.shape.stock for n in result.order.each if n.shape.stock is not None), None)
    fit = lambda x: (days is None or x.day <= days) and (scope == 'any' or x.model == model or x.filler) and x.shape.stock == stock
    kind = lambda x: 0 if x.model == model else 1 if x.filler else 2
    key = (lambda x: (x.day, kind(x))) if scope == 'any' else lambda x: (kind(x), x.day)
    groups: dict[tuple, list[Later]] = {}
    for x in sorted((x for x in later if fit(x)), key=key): groups.setdefault(key(x), []).append(x)
    programs, notes = list(result.programs), list(result.notes)
    free = lambda p: p.report.layout.sheet.length * p.report.layout.sheet.width - sum(q.shape.polygon.area for q in p.report.layout.pieces)
    # the same sheet in the kit and in the rest is one program and stays one
    same: dict[tuple, list[int]] = {}
    for k, p in enumerate(programs): same.setdefault(p.key, []).append(k)
    runs = {ks[0]: sum(programs[k].runs for k in ks) for ks in same.values()}
    for group in groups.values():
        for ks in sorted(same.values(), key=lambda ks: (-runs[ks[0]], -free(programs[ks[0]]))):                  # then the emptiest sheet
            old, times = programs[ks[0]], runs[ks[0]]
            offer = [(x, left[x.name] // times) for x in group if left[x.name] >= times and x.shape.polygon.area <= free(old) * (1 + 1e-6)]
            if not offer: continue
            more, note = _onto(old, offer, engines, how)
            if note: notes.append(f'program {ks[0] + 1}: {note}')
            for name, n in (more.pieces - old.pieces).items(): left[name] -= n * times
            for k in ks: programs[k] = replace(programs[k], run=more.run)
    taken = {x.name: x.count - left[x.name] for x in later if left[x.name] < x.count}
    return replace(result, programs=tuple(programs), pulled=dict(Counter(result.pulled) + Counter(taken)), notes=tuple(notes)), [replace(x, count=left[x.name]) for x in later if left[x.name]]


def _onto(program: Program, offer: list[tuple[Later, int]], engines: Sequence[Engine], how: Search) -> tuple[Program, str | None]:
    """The program with as much of the offer as an engine finds room for; the fullest sheet that is right wins."""
    report, job = program.report, program.run.job
    layout, profile = report.layout, report.profile
    # to the engine the pieces that lie there are places it may not use; the holes parts may go into stay open
    deep = [_depth(report.hosts, i) >= profile.holes.max_depth for i in range(len(layout.pieces))]            # its holes hold nothing more
    zones = tuple(shapely.transform(shapely.Polygon(z.exterior) if d else z, p.at.motion) for p, d in zip(layout.pieces, deep) for z in (opened(job, p.shape),))
    widest = max((size for p, d in zip(layout.pieces, deep) if not d for k, size in enumerate(p.shape.hole_sizes) if k not in p.shape.closed_holes), default=0.0)           # what is wider lies in no hole of today
    room = shapely.get_parts(shapely.difference(layout.sheet.usable(profile.margins).buffer(0.01), shapely.union_all([shapely.transform(p.shape.polygon, p.at.motion) for p in layout.pieces], grid_size=1e-4)))
    offer = [(x, m) for x, n in offer if (m := min(n, _at_most(x.shape.polygon, room)))]
    if not offer: return program, None
    shapes = {x.name: replace(x.shape, name=x.name) for x, _ in offer}
    ask = Job(Sheet(layout.sheet.length, layout.sheet.width, (*layout.sheet.zones, *zones), layout.sheet.stock), [Need(shapes[x.name], n) for x, n in offer], profile, sheets=1)
    best, why = None, []
    for e in engines:
        now = ask
        while True:                                                            # like `run`: a common line with a piece that lies there may break a rule
            try: got = run(now, e, how.seed, how.budget)
            except EngineError as x: why.append(f'{e.name}: {x}'); pieces = []; break
            pieces = [replace(p, shape=shapes[p.shape.name]) for r in got.reports for p in r.layout.pieces]
            whole = validate(Layout(layout.sheet, (*layout.pieces, *(Piece(f'{p.name} +{len(layout.pieces) + i}', p.shape, p.at) for i, p in enumerate(pieces)))), profile)
            again = replace(now, apart=now.apart or bool(whole.counts().keys() & {'short_line', 'crowded_line'}), flat=now.flat or 'hole_depth' in whole.counts())
            if (again.apart, again.flat) == (now.apart, now.flat): break
            if again.flat and not now.flat: again = replace(again, needs=[_shut(n) if least_width(n.shape.polygon) <= widest else n for n in again.needs])
            now = again
        if not pieces: continue
        if not whole.valid: why.append(f'{e.name}: the filled sheet breaks a rule: {", ".join(whole.counts())}'); continue
        area = sum(p.shape.polygon.area for p in pieces)
        if best is None or area > best[0]: best = area, whole
    if best is None: return program, '; '.join(why) or None
    every = Job(job.sheet, [*job.needs, *(Need(s, 1) for n, s in shapes.items() if n not in job.shapes)], job.profile)
    return replace(program, run=replace(program.run, job=every, reports=(best[1],), steps=(*program.run.steps, 'filled with later pieces'))), None


def _shut(n: Need) -> Need: return replace(n, shape=replace(n.shape, closed_holes=frozenset(range(len(n.shape.polygon.interiors)))))


def _depth(hosts: Sequence[int | None], i: int) -> int:
    n = 0
    while (i := hosts[i]) is not None: n += 1
    return n


def _at_most(piece: shapely.Polygon, room: Sequence[shapely.Polygon]) -> int:
    """More pieces than this cannot lie in these places, so no engine is asked for them: a place must have room for the largest
    circle in the piece, and its area for all of them."""
    r = max(shapely.maximum_inscribed_circle(piece, tolerance=0.5).length - 0.01, 0.0)
    return sum(int(g.area / piece.area + 1e-6) for g in room if g.area >= piece.area * (1 - 1e-6) and not g.buffer(-r, quad_segs=32).is_empty)
