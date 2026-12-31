"""Capability S9: the free room of a larger sheet goes to pieces of a smaller one. Some parts of a thickness need the larger sheet; next
to them there is often room for what would open smaller sheets.

    more = room(shapes, programs, left, sheet, profile, thickness, engine)     # [Counter] a program: what each of its runs takes too

A run takes only what every run of its program can have, so no program is added to the larger sheets. Which pieces lie where is not
said: the block is laid again with them, and who asks compares the sheets. Counted tries from fixed seeds, the same answer everywhere."""
from __future__ import annotations
import multiprocessing
import os
import random
from collections import Counter
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor

from shapely.geometry import Polygon

from ..place.job import Engine
from ..rules import Profile, Sheet
from .arrange import _helper
from . import arrange
from .rows import Rows

TRIES = 400, 3                           # sheets laid in rows for one program, and by the engine, in each of the shares
SHARES = 4


def _best(a) -> tuple[float, dict]:
    """The most that lies on the sheet beside the pieces it has: (area, counts)."""
    r, engine, profile = arrange._AT; own, seed = a; rng = random.Random(seed); best = 0.0, {}
    for i in range(sum(TRIES)):
        s = r.rows(r.n, rng) if i < TRIES[0] else r.solve(r.n, rng, engine, profile) if engine else None
        if not s: continue
        c = r.counts(r.opened(s))
        if any(c[k] < n for k, n in own.items()): continue
        if (v := r.filled(c)) > best[0] + 1: best = v, dict(c)
    return best


def room(shapes: Mapping[str, Polygon], programs: Sequence[tuple[int, Mapping[str, int]]], left: Mapping[str, int], sheet: Sheet, profile: Profile,
         thickness: float, engine: Engine | None, processes: int | None = None) -> list[Counter]:
    m = profile.margins; edge = max(m.left, m.right, m.bottom, m.top); have = Counter(left); out = []
    n = processes or min(SHARES, os.cpu_count() or 1)
    for runs, own in programs:
        free = sheet.length * sheet.width - sum(shapes[k].area * q for k, q in own.items()); offer = Counter(own)
        for k, q in have.items():
            if (most := min(q // runs, int(free // shapes[k].area))) > 0: offer[k] += most
        if offer == Counter(own): out.append(Counter()); continue
        r = Rows({k: (shapes[k], q) for k, q in offer.items()}, sheet.length, sheet.width, edge, thickness); work = [(dict(own), 40 + i) for i in range(SHARES)]
        if not all(r.tiles.values()): out.append(Counter()); continue
        if n > 1 and 'fork' in multiprocessing.get_all_start_methods():
            with ProcessPoolExecutor(n, multiprocessing.get_context('fork'), _helper, (r, engine, profile)) as pool: got = list(pool.map(_best, work))
        else: arrange._start(r, engine, profile); got = [_best(w) for w in work]
        more = Counter(max(got, key=lambda x: x[0])[1]) - Counter(own); out.append(more)
        have.subtract({k: q * runs for k, q in more.items()})
    return out
