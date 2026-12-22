"""Capability P4: the holes first. What is cut out of a hole is lost anyway, so holes are filled before the sheets are: in one
search over all holes of all hosts, true shape in true hole. A host then goes on the sheet as a full plate and takes along
what lies in it. No part in a hole holds a part itself."""
from __future__ import annotations
import math
from collections import Counter, defaultdict
from dataclasses import replace

import shapely

from ..rules import Placement, Turning
from .job import EngineError, Job, Proposal, distances
from .nestbolt import ROOM, Nestbolt, opened
from .sizes import least_width


class InHoles:
    name = 'nestbolt, holes first'

    def __init__(self, engine: Nestbolt, share: float = 0.3):
        """share: the part of the budget for the holes."""
        self.engine, self.share = engine, share

    @property
    def version(self) -> str: return self.engine.version

    def place(self, job: Job, seed: int = 1, budget: float = 30.0) -> Proposal:
        filled, left = self._fill(job, seed, budget * self.share)
        solid = {n: shapely.Polygon(job.shapes[n].bound.exterior) for n in left}
        rest = self.engine.place_shapes(job, solid, left, seed, budget * (1 - self.share) if filled else budget)
        sheets = []
        for sheet in rest.sheets:
            out = []
            for name, at in sheet:
                out.append((name, at))
                if filled[name]: out += [(child, _inside(at, c)) for child, c in filled[name].pop(0)]
            sheets.append(tuple(out))
        first = Proposal(tuple(sheets), rest.repeatable)
        if not any(filled.values()): return first
        # a host found no sheet, and what lies in it has none either: once more with only the hosts that found one
        laid = Counter(n for x in sheets for n, _ in x)
        fewer = [replace(n, count=c) for n in job.needs if (c := laid[n.shape.name] if filled[n.shape.name] else n.count)]
        if not fewer: return first
        try: again = self.place(replace(job, needs=fewer), seed, budget / 2)      # half each time: all of them together take no more than the first
        except EngineError: return first
        area = lambda p: sum(job.shapes[n].polygon.area for x in p.sheets for n, _ in x)
        return max((first, again), key=area)

    def _fill(self, job: Job, seed: int, budget: float):
        """host -> for each of its copies what lies in it, in the drawing of the host; and how many of each shape are left."""
        filled: dict[str, list] = defaultdict(list)
        left = dict(job.wanted)
        size = {n: least_width(s.polygon) for n, s in job.shapes.items()}
        holes = {n: [shapely.Polygon(h) for h in opened(job, s).interiors] for n, s in job.shapes.items()}
        smallest = min(size.values(), default=0.0)
        holes = {n: [h for h in hs if least_width(h) >= smallest - 2 * ROOM] for n, hs in holes.items()}
        hosts = [n for n, hs in holes.items() if hs]
        children = {n: t for n in job.shapes if n not in hosts and (t := _with_hosts(job, n, hosts))}
        if not hosts or not children: return filled, left
        _, gap, _ = distances(job.profile, job.apart)
        rows, where = [], {}
        for n in hosts:
            for k, h in enumerate(holes[n]):
                h = shapely.buffer(h, ROOM, join_style='mitre')                # `opened` took off what the clearance is above the gap
                for g in shapely.get_parts(h):
                    x1, y1, x2, y2 = g.bounds
                    where[i := f'h{len(rows)}'] = n, x1, y1
                    rows.append({'id': i, 'width_mm': x2 - x1, 'height_mm': y2 - y1, 'count': job.wanted[n],
                                 'outline_mm': [{'outer': [[x - x1, y - y1] for x, y in g.exterior.coords[:-1]], 'holes': []}]})
        shapes = {n: shapely.Polygon(job.shapes[n].bound.exterior) for n in children}
        got, _ = self.engine.lay(shapes, {n: job.wanted[n] for n in children}, children, rows, gap, seed, budget, 'fill_area')
        by_hole: dict[str, list] = defaultdict(list)
        for i, laid in got: by_hole[i].append([(c, Placement(at.x + where[i][1], at.y + where[i][2], at.angle, at.mirrored)) for c, at in laid])
        for i, copies in by_hole.items():
            home = filled[where[i][0]]
            for k, laid in enumerate(sorted(copies, key=len, reverse=True)):         # the fullest ones go into the same copies
                if k == len(home): home.append([])
                home[k] += laid
        for copies in filled.values():
            for child, n in Counter(c for laid in copies for c, _ in laid).items(): left[child] -= n
        return filled, {n: c for n, c in left.items() if c}


def _with_hosts(job: Job, name: str, hosts: list[str]) -> Turning | None:
    """The ways a part may lie in the drawing of a host, so that it is right for every way the host may lie itself."""
    own = job.turning(job.shapes[name])
    others = [job.turning(job.shapes[h]) for h in hosts if h != name]
    if any(t.mirror for t in others) and not own.mirror: return None
    if own.free: return own
    if any(t.free for t in others): return None
    allowed = own.listed()
    right = lambda a: any(abs(math.remainder(a - b, 360.0)) < 1e-9 for b in allowed)
    angles = tuple(a for a in allowed if all(right(h + a) and (not t.mirror or right(h - a)) for t in others for h in t.listed()))
    return Turning(angles=angles, mirror=own.mirror) if angles else None


def _inside(host: Placement, child: Placement) -> Placement:
    """Where a piece lies on the sheet that lies in the drawing of its host."""
    x, y = (float(v) for v in host.motion(shapely.get_coordinates(shapely.Point(child.x, child.y)))[0])
    return Placement(x, y, (host.angle + (-child.angle if host.mirrored else child.angle)) % 360.0, host.mirrored != child.mirrored)
