"""Capability P2: the baseline. Every part is taken as the box around it, turned to its allowed angles, and boxes are laid by
the MaxRects rule (Jylanki 2010): the free room is kept as the largest rectangles that fit in it. Exact arithmetic on boxes,
no search time and no chance: what a better engine has to beat."""
from __future__ import annotations
from collections.abc import Iterable
from dataclasses import dataclass

import shapely

from ..rules import Placement, orientations
from .job import EngineError, Job, Proposal, distances

Rect = tuple[float, float, float, float]         # x1, y1, x2, y2
EPS = 1e-6                               # as the plan judges whether a part fits (nesting._edge_for)
SORTS = (lambda w, h: (-w * h, -max(w, h)), lambda w, h: (-max(w, h), -min(w, h)), lambda w, h: (-min(w, h), -max(w, h)))
SCORES = (lambda r, w, h: (min(r[2] - r[0] - w, r[3] - r[1] - h), max(r[2] - r[0] - w, r[3] - r[1] - h), r[1], r[0]),
          lambda r, w, h: ((r[2] - r[0]) * (r[3] - r[1]) - w * h, r[1], r[0]),
          lambda r, w, h: (r[1] + h, r[0]))


@dataclass(frozen=True, slots=True)
class _Way:
    """One allowed way of laying a shape, as a box."""
    angle: float
    mirrored: bool
    x: float                             # corner of the box when the shape is placed at 0, 0
    y: float
    w: float
    h: float


class _Bin:
    def __init__(self, room: Rect, zones: Iterable[Rect]):
        self.free = [room] if room[2] > room[0] and room[3] > room[1] else []
        self.laid: list[tuple[str, Placement]] = []
        self.used = 0.0
        for z in zones: self.take(z)

    def best(self, ways: list[_Way], gap: float, score):
        """The gap lies right of and above every box; the room is that much larger there."""
        found = [(score(r, w.w + gap, w.h + gap), n, r, w) for n, w in enumerate(ways) for r in self.free
                 if w.w + gap <= r[2] - r[0] + EPS and w.h + gap <= r[3] - r[1] + EPS]
        return min(found, key=lambda f: f[:2]) if found else None

    def take(self, box: Rect):
        x1, y1, x2, y2 = box
        kept, new = [], []
        for r in self.free:
            if x1 >= r[2] - EPS or x2 <= r[0] + EPS or y1 >= r[3] - EPS or y2 <= r[1] + EPS: kept.append(r); continue
            if x1 > r[0] + EPS: new.append((r[0], r[1], x1, r[3]))
            if x2 < r[2] - EPS: new.append((x2, r[1], r[2], r[3]))
            if y1 > r[1] + EPS: new.append((r[0], r[1], r[2], y1))
            if y2 < r[3] - EPS: new.append((r[0], y2, r[2], r[3]))
        within = lambda a, b: a[0] >= b[0] and a[1] >= b[1] and a[2] <= b[2] and a[3] <= b[3]
        new = sorted(set(new))
        new = [a for a in new if not any(b != a and within(a, b) for b in new) and not any(within(a, b) for b in kept)]
        self.free = [k for k in kept if not any(within(k, a) for a in new)] + new


class Rectangles:
    name = 'rectangles'
    version = '1'

    def place(self, job: Job, seed: int = 1, budget: float = 0.0) -> Proposal:
        """seed and budget change nothing: there is no chance in it."""
        s, (m, gap, _) = job.sheet, distances(job.profile, job.apart)
        room = (m.left, m.bottom, s.length - m.right + gap, s.width - m.top + gap)
        zones = [(z.bounds[0], z.bounds[1], z.bounds[2] + gap, z.bounds[3] + gap) for z in s.zones]          # left of it and below it a box has its own gap
        ways = {n.shape.name: self._ways(job, n.shape) for n in job.needs}
        best = None
        for sort in SORTS:
            order = sorted((name for name in ways), key=lambda name: (*sort(ways[name][0].w, ways[name][0].h), name))
            for score in SCORES:
                bins: list[_Bin] = []
                for name in order:
                    for _ in range(job.wanted[name]):
                        for b in bins:
                            if (f := b.best(ways[name], gap, score)): break
                        else:
                            if job.sheets is not None and len(bins) == job.sheets: break                 # the piece is missing
                            b = _Bin(room, zones); bins.append(b); f = b.best(ways[name], gap, score)
                            if f is None:
                                if job.sheets is None: raise EngineError(f'{name} does not fit on the sheet')
                                bins.pop(); break                                                            # so is this one: as many as possible are asked for
                        _, _, r, w = f
                        b.laid.append((name, Placement(r[0] - w.x, r[1] - w.y, w.angle, w.mirrored)))
                        b.used += w.w * w.h; b.take((r[0], r[1], r[0] + w.w + gap, r[1] + w.h + gap))
                laid = sum(len(b.laid) for b in bins)
                rank = (-laid, len(bins), min((b.used for b in bins), default=0.0))
                if best is None or rank < best[0]: best = rank, bins
        return Proposal(tuple(tuple(b.laid) for b in best[1]) if best else (), True)

    def _ways(self, job: Job, shape) -> list[_Way]:
        turning = job.turning(shape)
        if turning.free: turning = type(turning)(step=90.0, mirror=turning.mirror)      # boxes gain nothing from odd angles worth the time
        out: list[_Way] = []
        for angle, mirrored in orientations(shape, turning):
            x1, y1, x2, y2 = shapely.transform(shape.polygon, Placement(0.0, 0.0, angle, mirrored).motion).bounds
            if not any(abs(w.w - x2 + x1) < 1e-6 and abs(w.h - y2 + y1) < 1e-6 for w in out): out.append(_Way(angle, mirrored, x1, y1, x2 - x1, y2 - y1))
        return out
