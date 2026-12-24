"""Capability R6, first half: straight cutting lines that two parts share, or a part and the edge of the sheet.

Two edges share a stretch where they run against each other, material on opposite sides, no farther apart than tol. Edges
that meet in a corner or along a curve share nothing: they only touch."""
from __future__ import annotations
import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from ..geometry.model import Point

POINT = 1.0                              # mm: what is shorter is a point, not a line
_ALONG = 0.9999                          # cosine: edges less than 0.8 degrees apart run along each other


@dataclass(frozen=True, slots=True)
class Shared:
    a: int                               # position of the piece in the layout
    b: int | None                        # None = the edge of the sheet
    start: Point
    end: Point

    @property
    def length(self) -> float: return math.dist(self.start, self.end)

    @property
    def middle(self) -> Point: return (self.start[0] + self.end[0]) / 2, (self.start[1] + self.end[1]) / 2


def shared(a: int, one: np.ndarray, b: int | None, two: np.ndarray, tol: float) -> list[Shared]:
    """Every stretch the straight edges of two pieces share, in the order they lie along the edges of the first."""
    if not len(one) or not len(two): return []
    p, d = one[:, None, :2], one[:, 2:] - one[:, :2]
    size = np.hypot(*d.T)
    u = (d / size[:, None])[:, None]
    e = two[:, 2:] - two[:, :2]
    against = (u * (e / np.hypot(*e.T)[:, None])[None]).sum(-1) <= -_ALONG
    # each end of the second edge, seen from the first: how far along it, how far beside it
    along = lambda q: (u * (q - p)).sum(-1)
    beside = lambda q: u[..., 0] * (q - p)[..., 1] - u[..., 1] * (q - p)[..., 0]
    q1, q2 = two[None, :, 2:], two[None, :, :2]              # the second edge backwards: it then runs with the first
    t1, t2, s1, s2 = along(q1), along(q2), beside(q1), beside(q2)
    with np.errstate(divide='ignore', invalid='ignore'):
        slope = np.where(t2 - t1 > 0, (s2 - s1) / (t2 - t1), 0.0)
        x, y = t1 + (-tol - s1) / slope, t1 + (tol - s1) / slope               # where it comes within tol
    flat = slope == 0.0
    lo = np.maximum(np.maximum(t1, 0.0), np.where(flat, -np.inf, np.minimum(x, y)))
    hi = np.minimum(np.minimum(t2, size[:, None]), np.where(flat, np.inf, np.maximum(x, y)))
    ok = against & (hi > lo) & (~flat | (abs(s1) <= tol))
    found = []
    for i, k in zip(*np.nonzero(ok)):
        at = lambda t: (float(one[i, 0] + u[i, 0, 0] * t), float(one[i, 1] + u[i, 0, 1] * t))
        found.append(Shared(a, b, at(lo[i, k]), at(hi[i, k])))
    return [s for s in _joined([s for s in found if s.length > 2 * tol], tol) if s.length >= POINT]       # a corner on an edge leaves a speck without a direction


def _joined(found: Sequence[Shared], tol: float) -> list[Shared]:
    """Stretches of the same two pieces that follow each other on one line are one: an edge may be drawn in pieces."""
    out = list(found)
    k = 0
    while k < len(out):
        s = out[k]
        n = next((n for n in range(len(out)) if n != k and _in_line(s, out[n], 2 * tol)), None)
        if n is None: k += 1; continue
        ends = (s.start, s.end, out[n].start, out[n].end)
        i = _unit(max((s, out[n]), key=lambda x: x.length))
        ends = sorted(ends, key=lambda q: q[0] * i[0] + q[1] * i[1])
        out[k] = Shared(s.a, s.b, ends[0], ends[-1]); del out[n]; k = 0
    return out


def _unit(s: Shared) -> Point:
    n = s.length or 1.0
    return (s.end[0] - s.start[0]) / n, (s.end[1] - s.start[1]) / n


def _in_line(s: Shared, t: Shared, tol: float) -> bool:
    """On one line, and touching or over each other."""
    if s.length < t.length: s, t = t, s
    u = _unit(s)
    beside = lambda q: abs(u[0] * (q[1] - s.start[1]) - u[1] * (q[0] - s.start[0]))
    along = sorted(u[0] * (q[0] - s.start[0]) + u[1] * (q[1] - s.start[1]) for q in (t.start, t.end))
    return max(beside(t.start), beside(t.end)) <= tol and along[0] <= s.length + tol and along[1] >= -tol


def cuts(stretches: Sequence[Shared], tol: float) -> list[tuple[Shared, ...]]:
    """The stretches that one unbroken straight cut makes, each group once."""
    left, out = list(range(len(stretches))), []
    while left:
        group, grew = [left.pop(0)], True
        while grew:
            more = [n for n in left if any(_in_line(stretches[g], stretches[n], tol) for g in group)]
            group += more; left = [n for n in left if n not in more]; grew = bool(more)
        out.append(tuple(stretches[n] for n in sorted(group)))
    return out
