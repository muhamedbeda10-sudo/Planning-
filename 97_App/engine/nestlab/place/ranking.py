"""Capability P7: which of several runs is the better one, by an objective somebody wrote down.

    Objective(('sheets', 'material', 'cut_length'))                       # in this order, the later ones only between equals
    Objective(('cut_length',), allow={'sheets': 1})                       # the shortest cut that takes at most one sheet more

A run with a violation or a missing piece never wins. Nothing is weighed against each other in secret: how much of one number
may be given up for another is written in `allow`, in units of that number."""
from __future__ import annotations
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import cmp_to_key

from .job import Run
from .metrics import Metrics, metrics

LESS = ('sheets', 'material', 'cut_length', 'pierces')
MORE = ('utilisation', 'offcut', 'shared_length', 'in_holes')
SAME = 1e-6                              # part of a value: closer than this is equal


@dataclass(frozen=True, slots=True)
class Objective:
    order: tuple[str, ...] = ('sheets', 'material', 'cut_length', 'pierces')
    allow: dict[str, float] = field(default_factory=dict)        # how much worse than the best run a number may be

    def __post_init__(self):
        names = (*self.order, *self.allow)
        if not self.order or any(n not in LESS + MORE for n in names): raise ValueError(f'an objective is made of {LESS + MORE}, not {names}')
        if any(not v >= 0 for v in self.allow.values()): raise ValueError('what is allowed must be 0 or more')

    def key(self, m: Metrics) -> tuple[float, ...]:
        return tuple(float(getattr(m, n)) * (1 if n in LESS else -1) for n in self.order)


def rank(runs: Sequence[Run], objective: Objective = Objective()) -> list[tuple[Run, Metrics, str | None]]:
    """Best first. The text says why a run is out: it then comes after all others."""
    rows = [(r, metrics(r)) for r in runs]
    good = [m for r, m in rows if r.ok]
    out = []
    for r, m in rows:
        why = 'violations' if not r.valid else 'pieces missing' if r.missing else None
        for n, more in objective.allow.items():
            if why: break
            sign = 1 if n in LESS else -1
            best = min(sign * getattr(g, n) for g in good)
            if sign * getattr(m, n) > best + more + SAME * max(abs(best), 1.0): why = f'{n} more than {more:g} worse than the best'
        out.append((r, m, why))
    def beats(a, b) -> int:
        for x, y in zip(objective.key(a), objective.key(b)):
            if abs(x - y) > SAME * max(abs(x), abs(y), 1.0): return -1 if x < y else 1
        return 0
    return sorted(out, key=cmp_to_key(lambda p, q: (p[2] is not None) - (q[2] is not None) or beats(p[1], q[1])))


def better(runs: Sequence[Run], objective: Objective = Objective()) -> Run:
    ranked = rank(runs, objective)
    if not ranked or ranked[0][2]: raise ValueError('none of the runs can be taken')
    return ranked[0][0]
