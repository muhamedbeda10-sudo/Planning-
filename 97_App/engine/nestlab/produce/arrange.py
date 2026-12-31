"""Capability S8: which sheets are made in straight rows (`rows.py`) and how often each is cut, the operator's way.

    programs = arranged(block, thickness)        # block: ways.Block; [Program], or None where the rows cannot lay it

One rule for every order: a sheet is chosen for how often it repeats as well as for how full it is; what is left is laid the same way,
until the last sheets, which are pressed to one end. Several orders of doing it are followed side by side and the best is kept: the
fewest sheets, then the fewest programs, one sheet more only for five programs, then the longest clean end. Each sheet is then laid
many times over and the tidiest is kept. The tries are counted and each draws from its own seed: the work may be shared between
processes, and the same block gives the same sheets on any computer."""
from __future__ import annotations
import ctypes
import math
import multiprocessing
import os
import random
import signal
import sys
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

from ..place import EngineError, Job, Need, Run
from ..rules import Layout, Piece, Placement, Turning, validate
from .programs import Program
from .rows import Rows

TRIES = 245                              # sheets laid in rows for one offer; a second look at it takes 98 and the engine
PRESSED = 600                            # tries to press the last sheet
NEAT = 900, 4                            # tries for the tidiest sheet, and seeds
OFFERS = 6, 9, 9, 9, 9, 9                # offers a step looks at, pass by pass, until one finds nothing better and no sheet could be saved
BEAM = 4
LASTS = 2                                # ways of equal sheets and programs whose last sheets are laid again
MANY = 12                                # a way of more programs than this is not laid again in rows
WORTH = 5                                # programs one sheet more must save
NEARLY = 0.965                           # what fills a sheet to less than this may go on one

_AT: tuple = ()                          # what a process works on: (Rows, engine, profile)


def _start(*a):
    global _AT
    _AT = a


def _helper(*a):
    if sys.platform == 'linux': ctypes.CDLL(None).prctl(1, signal.SIGKILL)             # it ends with the process that asked for it, however that ends
    _start(*a)


def _rows(b, thickness: float):
    m = b.profile.margins; true = next((e for e in b.engines if e.name == 'nestbolt'), None)
    r = Rows({k: (s.polygon, b.wanted[k]) for k, s in b.shapes.items()}, b.sheet.length, b.sheet.width, max(m.left, m.right, m.bottom, m.top), thickness)
    return (r if all(r.tiles.values()) else None), true


def _shared(r, true, b, processes: int | None, do):
    n = processes or min(4, os.cpu_count() or 1)
    if n > 1 and 'fork' in multiprocessing.get_all_start_methods():
        with ProcessPoolExecutor(n, multiprocessing.get_context('fork'), _helper, (r, true, b.profile)) as pool: return do(pool.map)          # a process that dies is an error, not a wait
    _start(r, true, b.profile); return do(map)


def once_more(b, thickness: float, processes: int | None = None) -> Program | None:
    """What lies on ONE sheet already, laid again as a whole: a sheet that got its pieces one after another (pulled ahead, a filler, an
    engine that knows no rows). Pressed to one end, then the tidiest. None where it does not go on one sheet in rows; who asks compares it
    with the sheet as it was."""
    r, true = _rows(b, thickness)
    if r is None: return None

    def do(share):
        got = sorted((g for g in share(_pressed, [(dict(r.n), 500 + j, PRESSED, 1, False) for j in range(4)]) if g), key=lambda g: g[0])
        if not got: return None
        most = min(r.L, got[0][0] + r.edge + max(25, 0.02 * r.L)); start = [s for e, s in got if e <= most]          # a fiftieth of the sheet for the looks
        work = [(s, 9000 + 10 * i + w, NEAT[0], most) for i, s in enumerate(start) for w in range(max(1, 8 // len(start)))]
        return [(1, min(share(_tidiest, work), key=lambda x: x[0])[1])]
    done = _shared(r, true, b, processes, do)
    return _programs(r, b, done)[0] if done else None


def arranged(b, thickness: float, processes: int | None = None, others: Sequence = (), passes: int = len(OFFERS), worth: int = WORTH, clean_first: bool = False) -> list[Program] | None:
    """worth: programs one sheet more must save; clean_first: the clean end is asked before the programs. passes: how often the whole block is looked at again, at most (a week of many blocks takes fewer). others: ways (`ways.Way`) that were laid already. One whose every sheet can be laid again in rows is a way of doing it too."""
    r, true = _rows(b, thickness)
    if r is None: return None
    done = _shared(r, true, b, processes, lambda share: _Plan(r, share, worth, clean_first).made(others, passes))
    return None if done is None else _programs(r, b, done)


def _programs(r, b, done) -> list[Program]:
    out = []
    # a slanted part lies along one of its own long sides, as the operator lays it: that turn and its quarters are the ways it may lie
    shapes = {k: s if r.angle[k] % 90 == 0 else replace(s, turning=Turning(angles=tuple(sorted({(a + q) % 360 for a in (0.0, r.angle[k]) for q in (0, 90, 180, 270)})))) for k, s in b.shapes.items()}
    for runs, sheet in done:
        pieces = [Piece(f'{k}#{i}', shapes[k], Placement(x, y, a)) for i, (k, x, y, a) in enumerate(r.placed(sheet))]
        report = validate(Layout(b.sheet, pieces), b.profile)
        job = Job(b.sheet, [Need(shapes[k], c) for k, c in Counter(p.shape.name for p in pieces).items()], b.profile, 1)
        out.append(Program(Run(job, 'rows', '1', b.how.seed, 0.0, 0.0, True, (report,), {}), runs, 'rows'))
    made = Counter()
    for p in out: made.update({k: c * p.runs for k, c in p.pieces.items()})
    if made != b.wanted or not all(p.report.valid for p in out): raise EngineError('the way in rows laid a sheet that does not hold')          # a fault of ours: never kept as an answer
    return out


# ---------------------------------------------------------------------- the work of one process
def _full(a):
    """The best sheets of an offer: [(worth, end, sheet)]."""
    r, engine, profile = _AT; counts, seed, tries, solves = a; rng = random.Random(seed); best = {}; room = r.L * r.H; want = sum(counts.values())

    def add(sheet):
        if not sheet: return
        c = r.counts(sheet); key = tuple(sorted(c.items())); e = r.end(sheet)
        if key not in best or e < best[key][1]: best[key] = r.worth(c) + r.whole(c) * room, e, sheet
    for _ in range(tries): add(r.rows(counts, rng))
    one = r.filled(counts) < NEARLY * room
    if any(len(s) == want for *_, s in best.values()): engine = None              # all of it lies there already
    for i in range(solves * (2 if one else 1) if engine else 0): add(r.solve(counts, rng, engine, profile, None, one and i % 2 == 0))
    return sorted(best.values(), key=lambda x: (-round(x[0] / 3000), x[1]))[:3]


def _pressed(a):
    """All of it on one sheet, as short as it goes: in rows, and by the engine only where that is 30 mm shorter. fits: that it lies there is enough."""
    r, engine, profile = _AT; counts, seed, tries, solves, fits = a; rng = random.Random(seed); best = None; length = r.L
    for _ in range(tries):
        s = r.rows(counts, rng, length, True)
        if s and (best is None or r.end(s) < best[0] - 0.5): best = r.end(s), s; length = best[0] + r.edge - 1
    least = r.filled(counts) / (r.H - 2 * r.edge); ask = r.L if best is None else best[0] * 0.6 + least * 0.4
    for _ in range(solves if engine else 0):
        if best and (fits or best[0] - 30 <= least + r.edge): break                # no layout can be so much shorter
        s = r.solve(counts, rng, engine, profile, min(r.L, ask + r.edge), True)
        if s is None: ask = r.L if best is None else (ask + best[0]) / 2; continue
        e = r.end(s)
        if best is None or e < best[0] - 30: best = e, s; ask = e * 0.6 + least * 0.4
    return best


def _tidiest(a):
    r = _AT[0]; sheet, seed, tries, length = a; rng = random.Random(seed); counts = r.counts(sheet); r.neat = True; best = r.untidy(sheet), sheet
    for _ in range(tries):
        s = r.rows(counts, rng, length, True)
        if s and (u := r.untidy(s)) < best[0] - 0.01: best = u, s
    r.neat = False
    return best


# ---------------------------------------------------------------------- what is done with it
def _runs(left: dict[str, int]) -> list[int]:
    """How often a sheet may be cut: as often as a part is still wanted, or a part of that."""
    return sorted({v // k for v in left.values() for k in (1, 2, 3, 4, 6)} - {0} | {1, 2}, reverse=True)


class _Plan:
    """A way of making the block is a list of (runs, sheet)."""

    def __init__(self, r: Rows, share, worth: int = WORTH, clean_first: bool = False):
        self.price, self.clean_first = worth, clean_first
        self.r, self.share, self.room, self.seed = r, share, r.L * r.H, 0
        self.known: dict[tuple, list] = {}; self.done: list[list] = []

    def _again(self, others: Sequence):
        """The sheets of other ways, laid in rows."""
        r = self.r; ways = []
        for w in others:
            if w.unique > MANY: continue
            sheets = [(p.runs, r.joined(p.pieces)) for p in w.programs]
            if all(c for _, c in sheets): ways.append(sheets)
        kinds = {tuple(sorted(c.items())): c for sheets in ways for _, c in sheets}
        work = [(k, (c, 500 + 10 * i + j, PRESSED, 2, True)) for i, (k, c) in enumerate(kinds.items()) for j in range(2)]; best = {}
        for (k, _), got in zip(work, self.share(_pressed, [x for _, x in work])):
            if got and (k not in best or got[0] < best[k][0]): best[k] = got
        for sheets in ways:
            laid = [(m, best.get(tuple(sorted(c.items())))) for m, c in sheets]
            if all(s for _, s in laid): self.done.append([(m, s[1]) for m, s in laid])

    def made(self, others: Sequence = (), passes: int = len(OFFERS)) -> list | None:
        self._again(others)
        least = math.ceil(self.r.filled(self.r.full) / self.room - 1e-6); best = None
        for i, offers in enumerate(OFFERS[:passes]):                                    # a pass knows the sheets of those before it, and starts with another one
            self._search(offers, 2 * max(0, i - 1)); before = best
            best = min(((self._sheets(d), len(d)) for d in self.done), default=None)
            if i and best and best == before and (best[0] <= least or best[1] == 1): break
        if not self.done: return None
        least = min(self._sheets(d) for d in self.done)
        cost = lambda d: (self._sheets(d) - least) * (self.price - 0.5) + len(d) + (1000 * (self._sheets(d) > least) + 100 * self._left(d)[0] if self.clean_first else 0); few = min(map(cost, self.done))
        return self._neat(min((self._last(d) for d in sorted((d for d in self.done if cost(d) == few), key=self._left)[:min(LASTS, max(1, passes - 1))]), key=self._left))

    def _left(self, d) -> tuple[float, float]:
        """The clean ends: the longest (in tenths of a sheet), then all of them together. The more the better: the least first."""
        ends = [(m, self.r.L - self.r.end(s)) for m, s in d]
        return -round(max(e for _, e in ends) / self.r.L * 10), -round(sum(m * e for m, e in ends), 1)

    @staticmethod
    def _sheets(d) -> int: return sum(m for m, _ in d)

    def _offers(self, left: dict[str, int], most: int) -> list[tuple[int, dict, tuple]]:
        """(runs, what every one of them could hold, the same as a key)"""
        out, seen = [], set(); largest = max(self.r.area[k] for k in left)
        for runs in _runs(left):
            offer = {k: n // runs for k, n in left.items() if n // runs}
            if not offer or runs > 1 and self.r.filled(offer) < 0.4 * self.room and max(self.r.area[k] for k in offer) < largest: continue
            offer = {k: min(n, int(self.room / self.r.area[k]) + 1) for k, n in offer.items()}            # more than a sheet holds says nothing
            key = tuple(sorted(offer.items()))
            if key not in seen: seen.add(key); out.append((runs, offer, key))
        return out if len(out) <= most else [out[round(j * (len(out) - 1) / (most - 1))] for j in range(most)]

    def _search(self, most: int, later: int = 0):
        """later: the first sheet is not the fullest one found, but one that comes so many places after it: it leaves other parts to be laid."""
        r, room = self.r, self.room; asked = set(); states = [(tuple(sorted(r.n.items())), [])]
        bound = lambda state: r.worth(dict(state)) / room
        for level in range(10 ** 6):
            if not states: return
            offers = [self._offers(dict(state), most) for state, _ in states]; keys, work = [], []
            for _, offer, key in (o for of in offers for o in of):
                if key in asked: continue
                asked.add(key); self.known.setdefault(key, [])
                for tries, solves in ((TRIES, 0), (TRIES * 2 // 5, 1)): self.seed += 1; keys.append(key); work.append((offer, self.seed, tries, solves))
            for key, best in zip(keys, self.share(_full, work)): self.known[key] += best
            after: dict[tuple, tuple] = {}
            for (state, made), offered in zip(states, offers):
                left = dict(state); found = []
                for key in dict.fromkeys(key for *_, key in offered):
                    best = list({tuple(sorted(r.counts(x[2]).items())): x for x in sorted(self.known[key], key=lambda x: x[0])}.values())[::-1]
                    for worth, _, sheet in (best[later:later + 2] if not made else ()) or best[:2]:
                        c = r.counts(sheet); found.append((worth / room, min(left[k] // n for k, n in c.items()), sheet, c))
                if not found: continue
                fullest = max(f[0] for f in found)
                self.done += [[*made, (m, sheet)] for _, m, sheet, c in found if all(c.get(k, 0) * m == n for k, n in left.items())]
                for less in (0.005, 0.03, 0.06, 0.1, 0.18):                       # the fuller, or the more often cut
                    _, m, sheet, c = max((x for x in found if x[0] >= fullest - less), key=lambda x: (x[1], x[0]))
                    rest = tuple(sorted((k, n - c.get(k, 0) * m) for k, n in left.items() if n > c.get(k, 0) * m)); now = [*made, (m, sheet)]
                    if not rest: self.done.append(now); continue
                    cost = self._sheets(now) + 0.2 * len(now)
                    if rest not in after or cost < after[rest][0]: after[rest] = cost, now
            guess = lambda x: x[1][0] + 0.15 * len(x[1][1]) + bound(x[0]) / 0.93 + 0.12 * math.log2(1 + bound(x[0]))
            order = sorted(after.items(), key=guess)
            states = [(k, v[1]) for k, v in order[:BEAM] + sorted(order[BEAM:], key=lambda x: (bound(x[0]), guess(x)))[:2]]          # the best, and the two that leave least to do
            if self.done:
                fewest = min(map(self._sheets, self.done))
                states = [s for s in states if self._sheets(s[1]) + math.ceil(r.filled(dict(s[0])) / room - 1e-6) <= fewest]
            if level > 5: states = states[:1]

    def _last(self, d: list) -> list:
        """The two sheets cut once that come last, laid again together: one as full as it goes, the other pressed to one end."""
        r = self.r; d = sorted(d, key=lambda x: (-x[0], -r.filled(r.counts(x[1])))); once = [x for x in d if x[0] == 1]
        if not once: return d
        head, last = [x for x in d if x[0] > 1] + once[:-2], once[-2:]; best = r.end(last[-1][1]), last
        pool = sum((r.counts(s) for _, s in last), Counter()); ways = {}
        if len(last) == 1: ways[()] = 0, None, pool
        else:
            offer = {k: min(n, int(self.room / r.area[k]) + 1) for k, n in pool.items()}
            sheets = [s for one in self.share(_full, [(offer, 7000 + i, 700, 2) for i in range(8)]) for *_, s in one] + [s for _, s in last]
            for s in sheets:
                rest = pool - r.counts(s)
                if rest: ways[tuple(sorted(rest.items()))] = r.filled(r.counts(s)), s, rest
        ways = sorted(ways.values(), key=lambda x: -x[0])[:8]; each = max(1, 8 // max(1, len(ways)))
        work = [(i, (dict(w[2]), 900 + i * 10 + j, PRESSED, 6, False)) for i, w in enumerate(ways) for j in range(each)]
        for (i, _), got in zip(work, self.share(_pressed, [w for _, w in work])):
            if got and got[0] < best[0] - 0.5: best = got[0], ([(1, ways[i][1])] if ways[i][1] else []) + [(1, got[1])]
        return head + best[1]

    def _neat(self, d: list) -> list:
        """The same pieces on the same sheets; the last one gives up at most a twentieth of its clean end for it."""
        r = self.r; tries, seeds = NEAT; end = r.end(d[-1][1]); end = min(r.L, end + r.edge + max(25, 0.05 * (r.L - end)))
        work = [(i, (s, 9000 + 10 * i + w, tries, r.L if i < len(d) - 1 else end)) for i, (_, s) in enumerate(d) for w in range(seeds)]; best: dict[int, tuple] = {}
        for (i, _), got in zip(work, self.share(_tidiest, [w for _, w in work])):
            if i not in best or got[0] < best[i][0]: best[i] = got
        return [(m, best[i][1]) for i, (m, _) in enumerate(d)]
