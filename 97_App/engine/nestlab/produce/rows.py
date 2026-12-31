"""Capability S7: one sheet laid the way the operator lays it, in straight rows. Nothing here knows a model: no name, size or count
is written in.

    b = Rows({name: (polygon, count)}, length, width, margin, thickness)
    b.rows(counts, random)       # a sheet of straight blocks: [(name, x, y, angle)]
    b.solve(counts, random, engine)     # the same blocks laid by the engine of true shapes
    b.untidy(sheet)              # a figure: how unlike an engineer's sheet it looks

Equal parts face each other or follow each other as short as their outlines let them (tiles); small parts go into the windows and the
open corners of big ones, in straight rows of one part, those of its own unit together where they all fit (sets); two big ones whose
open corners make one larger window lie face to face; parts of one outline whose holes alone differ are
laid as one part; parts that touch share the line, but a round part stands apart, the thicker the plate the more. A piece is
(name, x, y, angle): the polygon turned about the origin by a quarter turn and moved.

`arrange.py` decides which sheets are made and how often each is cut. Every try is counted and drawn from a seed, never timed."""
from __future__ import annotations
import math
import random
from collections import Counter, defaultdict, deque
from dataclasses import replace

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from ..place import EngineError, Job, Need, OutOfTime
from ..place.strips import ROUND, curved
from ..rules import Margins, Profile, Shape, Sheet

APART = 0.3, 2.5, 5.0                    # a round part (`curved`) keeps thickness x 0.3 mm on each side, 2.5 to 5: `strips` closes less
WINDOW = (3.0, 0.6)                      # mm, and times the thickness: how far a part in a window stays from its edge
SMALL = 0.05                             # a part this much smaller than its host may belong into its windows
BUDGET = 1.5                             # the engine's work for one sheet

Piece = tuple                            # (name, x, y, angle)


def turned(p, a): return affinity.rotate(p, a, origin=(0, 0)) if a else p
def at_zero(p): return affinity.translate(p, -p.bounds[0], -p.bounds[1])
def size(p) -> tuple[float, float]: x1, y1, x2, y2 = p.bounds; return x2 - x1, y2 - y1



class Rows:
    def __init__(self, parts: dict[str, tuple[Polygon, int]], length: float, width: float, margin: float, thickness: float = 0.0):
        self.L, self.H, self.edge = float(length), float(width), float(margin)
        self.first = {k: p for k, (p, _) in parts.items()}                       # as they came; `angle` turns them into what is laid
        self.angle = dict.fromkeys(parts, 0.0)
        self.true = {k: at_zero(p) for k, (p, _) in parts.items()}                # with holes
        self.out = {k: Polygon(p.exterior) for k, p in self.true.items()}         # the outline that is laid: with its distance for a round part
        self.full = {k: n for k, (_, n) in parts.items()}; self.n = dict(self.full)
        self.area = {k: p.area for k, p in self.true.items()}
        self.inset = max(WINDOW[0], WINDOW[1] * thickness)
        self.neat = self.own = False; self._lying: dict[tuple, tuple] | None = None
        self._filled: dict[tuple, list[Piece]] = {}; self._windows: dict[str, list] = {}; self._facing: dict[str, tuple | None] = {}; self._joined: dict[tuple, tuple] = {}
        least = min(p.area for p in self.out.values()); self._holed = lambda k: any(Polygon(h).area > least for h in self.true[k].interiors)
        self.apart = {k: min(APART[2], max(APART[1], APART[0] * thickness)) for k, p in self.true.items() if thickness and curved(p) > ROUND}
        for k in self.apart: self._stand_apart(k)
        self.tiles = {k: [self._exact(t) for t in self._tiles(k)] for k in self.true}
        for k in self.true: self._lay_along(k)
        self.like: dict[str, str] = {}
        self._same_outline()
        # the room a part takes in rows: what fits badly counts for more
        self.value = {k: self.area[k] / max(0.55, self._dense(k)) for k in self.true}
        self.small = sorted(self.true, key=lambda k: (-self.area[k], k))
        self.sets: dict[str, list[Piece]] = {}
        self._units(); self._lying = {}; self._joined = {}                                          # from here on the outlines do not change

    # ------------------------------------------------------------------ what is known of the parts before anything is laid
    def _stand_apart(self, k: str):
        o = self.true[k].buffer(self.apart[k]); x, y, *_ = o.bounds
        self.out[k] = affinity.translate(Polygon(o.exterior), -x, -y); self.true[k] = affinity.translate(self.true[k], -x, -y)

    def _dense(self, k: str) -> float: return max(self.area[k] * len(t[0]) / (t[1] * t[2]) for t in self.tiles[k])

    def _lay_along(self, k: str):
        """A slanted part is laid along the one of its long sides that pairs best."""
        best = self._dense(k)
        if best > 0.9: return
        q = self.out[k].simplify(0.5); c = list(q.exterior.coords); seen = [0.0]; base = self.first[k]
        for (x0, y0), (x1, y1) in zip(c, c[1:]):
            if math.hypot(x1 - x0, y1 - y0) < 0.12 * q.length: continue
            a = math.degrees(math.atan2(y1 - y0, x1 - x0)) % 90
            if any(min(abs(a - b), 90 - abs(a - b)) < 0.3 for b in seen) or len(seen) > 4: continue
            seen.append(a); keep = self.true[k], self.out[k], self.tiles[k]
            self.true[k] = at_zero(turned(base, -a)); self.out[k] = Polygon(self.true[k].exterior)
            if k in self.apart: self._stand_apart(k)
            self.tiles[k] = [self._exact(t) for t in self._tiles(k)]
            if self._dense(k) > best + 0.02: best = self._dense(k); self.angle[k] = -a
            else: self.true[k], self.out[k], self.tiles[k] = keep

    def _same_outline(self):
        for i, a in enumerate(names := list(self.true)):
            if a in self.like or self._holed(a): continue
            for b in names[i + 1:]:
                if b in self.like or self._holed(b) or abs(self.out[a].area - self.out[b].area) > 0.002 * self.out[a].area: continue
                if max(abs(x - y) for x, y in zip(size(self.out[a]), size(self.out[b]))) > 0.05: continue
                for t in (0, 180):
                    q = at_zero(turned(self.out[b], t))
                    if q.hausdorff_distance(self.out[a]) > 0.004: continue           # as exactly as the validator judges
                    if t:
                        x, y, *_ = turned(self.out[b], 180).bounds
                        self.true[b] = affinity.translate(turned(self.true[b], 180), -x, -y); self.out[b] = q; self.angle[b] += 180
                        self.tiles[b] = [self._exact(x) for x in self._tiles(b)]
                    self.like[b] = a
                    break

    def _units(self):
        """A big part whose windows hold every small part of its own unit: they stay together as one part."""
        for k in self.small:
            if k not in self.n or not self.windows(k): continue
            kin = {q: self.n[q] // self.n[k] for q in self.n if q != k and self.area[q] < SMALL * self.area[k] and self.n[q] % self.n[k] == 0}
            if not kin: continue
            for by in (0, 1):
                kids = self._fill(k, Counter(kin), by)
                if len(kids) == 1 + sum(kin.values()) and self._as_one(k, kids):
                    self.sets[k] = kids; self._windows[k] = []; self.n = {q: n for q, n in self.n.items() if q not in kin}
                    break
        self.small = [k for k in self.small if k in self.n]; self.like = {b: a for b, a in self.like.items() if a in self.n and b in self.n and a not in self.sets and b not in self.sets}

    def _as_one(self, k: str, kids: list[Piece]) -> bool:
        """The outline of a set. Small parts in the open corners belong to it: a neighbour, and the tiles, keep off them."""
        host = self.out[k]; within = [self.shape(c) for c in kids[1:]]
        if all(host.covers(p) for p in within): return True
        o = unary_union([host, *within]).buffer(self.inset + 0.01, join_style='mitre').buffer(-self.inset - 0.01, join_style='mitre')
        if o.geom_type != 'Polygon': return False
        o = unary_union([o, host, *within])
        if o.geom_type != 'Polygon' or not box(*host.bounds).buffer(1e-6).covers(o): return False
        self.out[k] = Polygon(o.exterior); self.tiles[k] = [self._exact(t) for t in self._tiles(k)]
        self.value[k] = self.area[k] / max(0.55, self._dense(k))
        return True

    # ------------------------------------------------------------------ pieces
    def _lies(self, k: str, a: float) -> tuple[Polygon, tuple]:
        """An outline turned, and its box."""
        if self._lying is None: p = turned(self.out[k], a); return p, p.bounds
        if (k, a) not in self._lying: p = turned(self.out[k], a); self._lying[k, a] = p, p.bounds
        return self._lying[k, a]

    def shape(self, c: Piece) -> Polygon: return affinity.translate(self._lies(c[0], c[3])[0], c[1], c[2])

    def opened(self, sheet: list[Piece]) -> list[Piece]:
        """The sheet with the parts of the sets written out."""
        out = []
        for k, x, y, a in sheet:
            out.append((k, x, y, a)); t = math.radians(a); c, s = round(math.cos(t), 12), round(math.sin(t), 12)
            for z, dx, dy, b in self.sets.get(k, [])[1:]: out.append((z, c * dx - s * dy + x, s * dx + c * dy + y, (a + b) % 360))
        return out

    def placed(self, sheet: list[Piece]) -> list[Piece]:
        """The same for the parts as they came: (name, x, y, angle) with the polygon turned about the origin, then moved."""
        out = []
        for k, x, y, a in self.opened(sheet):
            want = affinity.translate(turned(self.true[k], a), x, y).bounds; t = (a + self.angle[k]) % 360.0; have = turned(self.first[k], t).bounds
            out.append((k, want[0] - have[0], want[1] - have[1], t))
        return out

    def counts(self, sheet) -> Counter: return Counter(k for k, *_ in sheet)
    def joined(self, counts) -> dict[str, int] | None:
        """The counts with the small parts of the sets left out, as `rows` takes them. None where they are not whole sets."""
        out = {k: n for k, n in counts.items() if k in self.n}; within = Counter()
        for k, kids in self.sets.items():
            for z, *_ in kids[1:]: within[z] += out.get(k, 0)
        return out if out and all(counts.get(z, 0) == within[z] for z in self.full if z not in self.n) else None

    def filled(self, counts) -> float: return sum(self.area[k] * n for k, n in counts.items())
    def worth(self, counts) -> float: return sum(self.value[k] * n for k, n in counts.items())
    def end(self, sheet) -> float: return max(self._lies(k, a)[1][2] + x for k, x, _, a in sheet)

    def _exact(self, t):
        """A tile with its box taken from the pieces themselves."""
        kids, w, h, sx, sy = t; b = unary_union([self.shape(c) for c in kids]).bounds
        return [(k, x - b[0], y - b[1], r) for k, x, y, r in kids], b[2] - b[0], b[3] - b[1], max(sx, sx - w + b[2] - b[0]), max(sy, sy - h + b[3] - b[1])

    def _tiles(self, k: str):
        """[(pieces, width, height, step along, step up)]: what a row of the part is made of. Alone; two that face each other where
        that is a fuller rectangle; a chain whose steps are shorter than the tile."""
        p = self.out[k].simplify(0.05); w, h = size(p); one = [(k, 0.0, 0.0, 0.0)], w, h, w, h; alone = p.area / (w * h)
        if self.angle[k] % 90:                               # laid along a slanted side for the sake of its pairs: one by itself lies straight
            x, y, X, Y = turned(self.out[k], -self.angle[k]).bounds
            if (X - x) * (Y - y) < w * h * 1.001: one = [(k, -x, -y, -self.angle[k] % 360)], X - x, Y - y, X - x, Y - y
        if alone > 0.985: return [one]
        q0 = at_zero(turned(p, 180)); shapely.prepare(p); shapely.prepare(q0); r0 = turned(self.out[k], 180).bounds

        def touch(a, b, axis, off, far):
            """how far b must go along the axis until it only touches a"""
            lo, hi = 0.0, far
            for _ in range(30):
                m = (lo + hi) / 2
                if a.intersection(affinity.translate(b, *((m, off) if axis == 0 else (off, m)))).area > 1e-6: lo = m
                else: hi = m
            return hi
        chain = None
        for axis in (0, 1):
            span, far = (h, w * 1.001) if axis == 0 else (w, h * 1.001)
            d0 = touch(p, p, axis, 0.0, far); f = p.area / (d0 * span)
            if chain is None or f > chain[0] + 1e-4: chain = f, [(k, 0.0, 0.0, 0.0)], w, h, *((d0, h) if axis == 0 else (w, d0))
            for i in range(-12, 13):
                off = span * 0.4 * i / 12; d1 = touch(p, q0, axis, off, far); d2 = max(touch(q0, p, axis, -off, far), d0 - d1); wide = span + abs(off)
                f = 2 * p.area / ((d1 + d2) * wide)
                if f <= chain[0] + 1e-4: continue
                o = max(0.0, -off); q, a = ((d1, off + o), (0.0, o)) if axis == 0 else ((off + o, d1), (o, 0.0))
                kids = [(k, *a, 0.0), (k, q[0] - r0[0], q[1] - r0[1], 180.0)]; b = unary_union([self.shape(c) for c in kids]).bounds
                chain = f, kids, b[2], b[3], *((d1 + d2, wide) if axis == 0 else (wide, d1 + d2))
        best = None
        for axis in (0, 1):
            span, far = (h, w * 1.001) if axis == 0 else (w, h * 1.001)
            for sign in (1, -1):
                for i in range(61):
                    off = span * 0.6 * (i - 30) / 30; lo, hi = 0.0, far
                    there = lambda v: affinity.translate(q0, *((sign * v, off) if axis == 0 else (off, sign * v)))
                    for _ in range(30):
                        m = (lo + hi) / 2
                        if p.intersection(there(m)).area > 1e-6: lo = m
                        else: hi = m
                    q = there(hi); x1, y1, x2, y2 = p.union(q).bounds; f = 2 * p.area / ((x2 - x1) * (y2 - y1))
                    if best is None or f > best[0] + 1e-4:
                        best = f, [(k, -x1, -y1, 0.0), (k, q.bounds[0] - r0[0] - x1, q.bounds[1] - r0[1] - y1, 180.0)], x2 - x1, y2 - y1
        out = [(best[1], best[2], best[3], best[2], best[3])] if best[0] > alone + 0.02 else []
        if chain[0] > max(alone, best[0] if out else 0) + 0.02: out.insert(0, chain[1:])
        return [*out, one]

    @staticmethod
    def quarter(kids, w, h):
        """A block turned a quarter."""
        return [(k, h - dy, dx, (r + 90) % 360) for k, dx, dy, r in kids], h, w

    # ------------------------------------------------------------------ windows
    def windows(self, k: str) -> list[Polygon]:
        """The holes and open corners of a part where another one can lie."""
        if k not in self._windows:
            p = self.true[k]; x1, y1, x2, y2 = p.bounds; free = box(x1, y1, x2, y2).difference(p.simplify(0.05)); least = min(self.area.values())
            self._windows[k] = [q for g in shapely.get_parts(free) for q in shapely.get_parts(g.buffer(-self.inset)) if q.geom_type == 'Polygon' and q.area >= least]
        return self._windows[k]

    def facing(self, k: str) -> tuple | None:
        """Two of a part with their open corners towards each other, where that makes one larger window of two small ones: (pieces, the
        windows). None where it does not."""
        if k not in self._facing:
            self._facing[k] = None; p = self.true[k]; w, h = size(self.out[k]); x, y, *_ = turned(self.out[k], 180).bounds; q = affinity.translate(turned(p, 180), -x, -y)
            most = 1.3 * max((g.area for g in self.windows(k)), default=0.0); least = min(self.area.values())
            for dx, dy in ((w, 0.0), (-w, 0.0), (0.0, h), (0.0, -h)) if k not in self.sets else ():
                both = unary_union([p, affinity.translate(q, dx, dy)]); X, Y = min(0.0, dx), min(0.0, dy)
                free = [g for f in shapely.get_parts(box(X, Y, X + w + abs(dx), Y + h + abs(dy)).difference(both.simplify(0.05))) for g in shapely.get_parts(f.buffer(-self.inset)) if g.geom_type == 'Polygon' and g.area >= least]
                if free and (big := max(g.area for g in free)) > most:
                    most = big; self._facing[k] = [(k, -X, -Y, 0.0), (k, dx - x - X, dy - y - Y, 180.0)], [affinity.translate(g, -X, -Y) for g in free]
        return self._facing[k]

    def _host(self, k: str, counts: Counter, rng: random.Random, two: bool = False) -> list[Piece]:
        """The part, or two that face each other, with small parts in the windows; they are taken off the counts."""
        room = sum(q.area for q in (self.facing(k)[1] if two else self.windows(k))); by = rng.randrange(4)
        have = {z: min(n, self.n[z] // self.n[k] * (1 + two)) for z, n in counts.items()} if self.own else counts       # every host the small parts of its own unit
        key = k, two, by, tuple(min(have.get(z, 0), int(room / self.area[z]) + 1) if z != k and self.area[z] < room else 0 for z in self.small)
        if key not in self._filled: self._filled[key] = self._fill(k, Counter(dict(zip(self.small, key[3]))), by, two)
        for c in self._filled[key][1 + two:]: counts[c[0]] -= 1
        return self._filled[key]

    def _together(self, *a) -> tuple:
        """The pieces of a block as one polygon, and its corners."""
        if a[:-1] not in self._joined: g = unary_union([self.shape(x) for x in a[-1]]); self._joined[a[:-1]] = g, shapely.get_coordinates(g)
        return self._joined[a[:-1]]

    def _block_in(self, left: Polygon, z: str, n: int, by: int) -> tuple[list[Piece], Polygon] | None:
        """The largest straight block of a part that goes into what is left of a window: (pieces, what is left then)."""
        if self.area[z] > left.area: return None
        a, b, c, d = left.bounds; ways = []; around = left.buffer(1e-4); shapely.prepare(around)
        for i, (tile, w, h, sx, sy) in enumerate(self.tiles[z]):
            for turn, (W, H, dx, dy) in enumerate(((w, h, sx, sy), (h, w, sy, sx))):
                if W > c - a or H > d - b or n < len(tile): continue
                for nx in range(1, int((c - a - W) / dx + 1e-9) + 2):
                    for ny in range(1, int((d - b - H) / dy + 1e-9) + 2):
                        if nx * ny * len(tile) <= n: ways.append((-nx * ny * len(tile), W + (nx - 1) * dx + H + (ny - 1) * dy, i, turn, nx, ny))
        c0 = shapely.get_coordinates(left).round(6)
        for _, _, i, turn, nx, ny in sorted(ways)[:12] + sorted(ways)[12:][-4:]:
            tile, w, h, sx, sy = self.tiles[z][i]; one, W, H = self.quarter(tile, w, h) if turn else (tile, w, h); dx, dy = (sy, sx) if turn else (sx, sy)
            block = [(q, x + u * dx, y + v * dy, r) for u in range(nx) for v in range(ny) for q, x, y, r in one]; W += (nx - 1) * dx; H += (ny - 1) * dy
            whole, at = self._together(z, i, turn, nx, ny, block)
            xs, ys = (np.unique(np.concatenate([v, (v - s).round(6)])) for v, s in ((c0[:, 0], W), (c0[:, 1], H)))
            xs = xs[(xs >= a - 1e-6) & (xs + W <= c + 1e-6)]; ys = ys[(ys >= b - 1e-6) & (ys + H <= d + 1e-6)]
            if len(xs) * len(ys) > 800: xs = xs[::max(1, len(xs) // 25)]; ys = ys[::max(1, len(ys) // 25)]
            spots = np.stack(np.meshgrid(xs, ys, indexing='ij' if by else 'xy'), -1).reshape(-1, 2)        # along one side first
            for v in (at[::max(1, len(at) // 4)], at):             # some corners first, all spots at once: most fall out here
                if len(spots): spots = spots[shapely.contains_xy(around, spots[:, :1] + v[:, 0], spots[:, 1:] + v[:, 1]).all(axis=1)]
            for x, y in spots.tolist():
                q = affinity.translate(whole, x, y)
                if not around.contains(q): continue
                square = box(*q.bounds)
                return [(kk, x + X, y + Y, r) for kk, X, Y, r in block], left.difference(square if around.covers(square) else q)
        return None

    def _straight(self, z: str, window: Polygon, n: int) -> float:
        """How much of a window n of a part cover in straight rows."""
        x, y, X, Y = window.bounds; most = 0
        for tile, w, h, sx, sy in self.tiles[z]:
            for a, b, da, db in ((w, h, sx, sy), (h, w, sy, sx)):
                if a <= X - x and b <= Y - y: most = max(most, min(n // len(tile), (int((X - x - a) / da) + 1) * (int((Y - y - b) / db) + 1)) * len(tile))
        return most * self.area[z] / window.area

    def _fill(self, k: str, counts: Counter, by: int, two: bool = False) -> list[Piece]:
        """by: 1 = along the other side first; 2 = each window first with the part that covers most of it in straight rows, not the largest."""
        kids, windows = (list(x) for x in self.facing(k)) if two else ([(k, 0.0, 0.0, 0.0)], self.windows(k))
        for left in windows:
            for z in sorted(self.small, key=lambda z: -round(self._straight(z, left, counts.get(z, 0)), 2)) if by & 2 else self.small:
                while z != k and counts.get(z, 0) and not left.is_empty and (put := self._block_in(left, z, counts[z], by & 1)):
                    kids += put[0]; counts[z] -= len(put[0]); left = put[1]
        return kids

    # ------------------------------------------------------------------ blocks
    def blocks(self, counts, rng: random.Random):
        """[(pieces, width, height)]: the pieces as rectangles. Big parts with their windows filled, equal parts in blocks, parts of
        one width end to end."""
        self.own = rng.random() < 0.6; neat = self.neat and rng.random() < 0.8; most = self.L - 2 * self.edge, self.H - 2 * self.edge
        counts = Counter({k: n for k, n in counts.items() if n > 0}); out = []; kin = defaultdict(list)
        for k in sorted(counts):
            if k in self.like or k in self.like.values(): kin[self.like.get(k, k)] += [k] * counts[k]
        for k in list(counts):
            if k in self.like: counts[self.like[k]] += counts.pop(k)
        if rng.random() < 0.85:
            for k in self.small:
                if not self.windows(k) and not self.facing(k): continue
                if counts[k] > 1 and self.facing(k) and rng.random() < 0.6:
                    for _ in range(counts[k] // 2): counts[k] -= 2; out.append((kids := self._host(k, counts, rng, True), *self._box(kids)))
                for _ in range(counts[k]):
                    counts[k] -= 1; kids = self._host(k, counts, rng)
                    if len(kids) == 1: counts[k] += 1; break
                    out.append((kids, *size(self.out[k])))
        if rng.random() < 0.5: self._end_to_end(counts, rng, out)
        big = 0.12 * self.L * self.H
        for k, n in counts.items():
            tiles = self.tiles[k]
            if len(tiles) > 1 and rng.random() < 0.35: tiles = tiles[rng.randrange(1, len(tiles)):]
            for tile, w, h, sx, sy in tiles:
                m = len(tile); left = n // m
                while left > 0:
                    b = min(left, rng.choice((left, left, left, (left + 1) // 2)) if neat else rng.choice((1, 1, 2, 3, 4, 6, 8, 12, left) if self.area[k] * m < big else (1, 1, 1, 2)))
                    fits = lambda b, d: max(w + (d - 1) * sx, h + (b // d - 1) * sy) <= most[0] and min(w + (d - 1) * sx, h + (b // d - 1) * sy) <= most[1]
                    ways = [d for d in range(1, b + 1) if b % d == 0]; rng.shuffle(ways); nx = None
                    for d in ways:
                        X, Y = w + (d - 1) * sx, h + (b // d - 1) * sy
                        if b == 1 or max(X, Y) <= most[0] and min(X, Y) <= most[1] and X * Y < (0.8 if neat else 0.5) * self.L * self.H: nx = d; break
                    if nx is None:                           # no even block holds them: a neat sheet takes one piece less, any other one alone
                        b = b - 1 if neat and b > 1 else 1; ok = [d for d in range(1, b + 1) if b % d == 0 and fits(b, d)]
                        if not ok: b, ok = 1, [1]
                        nx = rng.choice(ok)
                    ny = b // nx
                    out.append(([(q, dx + i * sx, dy + j * sy, r) for i in range(nx) for j in range(ny) for q, dx, dy, r in tile], w + (nx - 1) * sx, h + (ny - 1) * sy)); left -= b
                n %= m
        if kin: out = [([(kin[k].pop(0) if kin.get(k) else k, x, y, a) for k, x, y, a in kids], w, h) for kids, w, h in out]
        return out

    def _box(self, kids) -> tuple[float, float]: b = [self._lies(k, a)[1] for k, _, _, a in kids[:2]]; return max(q[2] + c[1] for q, c in zip(b, kids)), max(q[3] + c[2] for q, c in zip(b, kids))

    def _end_to_end(self, counts: Counter, rng: random.Random, out: list):
        by = defaultdict(list)
        for k in counts:
            w, h = size(self.out[k])
            if counts[k] > 0 and self.out[k].area > 0.6 * w * h: by[round(min(w, h))].append(k)
        for same in by.values():
            if len(same) < 2: continue
            for _ in range(20):
                pool = [k for k in same for _ in range(min(3, counts[k]))]
                if len(pool) < 2: break
                rng.shuffle(pool); pick = pool[:rng.choice((2, 2, 3))]
                if len(set(pick)) < 2 or sum(max(size(self.out[k])) for k in pick) > rng.choice((self.H, self.L)) - 2 * self.edge: continue
                x = high = 0.0; kids = []
                for k in pick:
                    w, h = size(self.out[k]); r = 0.0 if w >= h else 90.0; b = turned(self.out[k], r).bounds
                    kids.append((k, x - b[0], -b[1], r)); x += b[2] - b[0]; high = max(high, b[3] - b[1]); counts[k] -= 1
                out.append((kids, x, high))
                if rng.random() < 0.4: break

    def _split(self, block):
        """A block that found no place, one step smaller."""
        kids, *_ = block
        if len(kids) == 1: return []
        out = []
        for k, n in Counter(k for k, *_ in kids).items():
            for tile, w, h, *_ in self.tiles[k]:
                while n >= len(tile) and len(tile) < len(kids): out.append((tile, w, h)); n -= len(tile)
        return out

    # ------------------------------------------------------------------ a sheet
    def rows(self, counts, rng: random.Random, length: float | None = None, whole: bool = False) -> list[Piece] | None:
        """The blocks straight into the largest free rectangles. whole: all of the counts, or None."""
        length = length or self.L; e = self.edge; free = [(e, e, length - e, self.H - e)]; blocks = self.blocks(counts, rng)
        loose, how = rng.choice((0, 0, 0.15, 0.35)), rng.choice((0, 0, 1, 2, 3))
        by = rng.choice((lambda b: b[1] * b[2], lambda b: max(b[1], b[2]), lambda b: min(b[1], b[2]) * 3 + max(b[1], b[2])))
        blocks.sort(key=lambda b: -by(b) * (1 + loose * rng.uniform(-1, 1))); out: list[Piece] = []; todo = deque(blocks)
        lead = min((min(b[1], b[2]) for b in blocks), default=0)
        while todo:
            b = todo.popleft(); best = None
            for turn, (w, h) in enumerate(((b[1], b[2]), (b[2], b[1]))):
                for x0, y0, x1, y1 in free:
                    if w > x1 - x0 + 1e-6 or h > y1 - y0 + 1e-6: continue
                    dx, dy = x1 - x0 - w, y1 - y0 - h
                    v = (x0 + w, y0) if how == 0 else (min(dx, dy), x0) if how == 1 else (x0, min(dx, dy)) if how == 2 else (y0 + h, x0)
                    if dy < 1 or dx < 1: v = v[0] - lead * 0.3, v[1]
                    if best is None or v < best[0]: best = v, x0, y0, w, h, turn
            if best is None:
                less = self._split(b)
                if whole and not less: return None
                todo.extendleft(less); continue
            _, x, y, w, h, turn = best; kids = self.quarter(*b)[0] if turn else b[0]
            out += [(k, x + dx, y + dy, r) for k, dx, dy, r in kids]; free = _cut(free, (x, y, x + w, y + h), 5, 0)
        return out

    def solve(self, counts, rng: random.Random, engine, profile: Profile, length: float | None = None, whole: bool = False) -> list[Piece] | None:
        """The same blocks laid by the engine of true shapes; whole: all of the counts, or None."""
        need: Counter = Counter(); shapes, inside = {}, {}
        for kids, *_ in self.blocks(counts, rng):
            sign = tuple((k, round(x), round(y), r) for k, x, y, r in kids) if len(kids) > 1 else kids[0][0]
            if sign not in shapes:
                if len(kids) == 1: kids = [(sign, 0.0, 0.0, kids[0][3] if kids[0][3] % 90 else 0.0)]; u = self.shape(kids[0])
                else:
                    u = unary_union([self.shape(c).buffer(0.02, join_style='mitre') for c in kids])
                    if u.geom_type != 'Polygon': u = u.buffer(1.0, join_style='mitre').buffer(-1.0, join_style='mitre')
                    u = Polygon(u.exterior) if u.geom_type == 'Polygon' else box(*u.bounds)
                x, y, *_ = u.bounds; shapes[sign] = affinity.translate(u, -x, -y); inside[sign] = [(k, dx - x, dy - y, r) for k, dx, dy, r in kids]
            need[sign] += 1
        names = {f'b{i:03d}': s for i, s in enumerate(shapes)}; sheet = Sheet(min(self.L, length or self.L), self.H)
        job = Job(sheet, [Need(Shape.of_polygon(n, shapes[s]), need[s]) for n, s in names.items()], replace(profile, margins=Margins.all(self.edge)), 1)
        try: got = engine.place(job, rng.randrange(1, 999), BUDGET)
        except OutOfTime: raise
        except EngineError: return None
        if not got.sheets or whole and len(got.sheets[0]) < sum(need.values()): return None
        out = []
        for n, at in got.sheets[0]:
            t = math.radians(at.angle); c, s = round(math.cos(t), 12), round(math.sin(t), 12)
            for k, dx, dy, r in inside[names[n]]: out.append((k, c * dx - s * dy + at.x, s * dx + c * dy + at.y, (r + at.angle) % 360.0))
        return out

    # ------------------------------------------------------------------ figures
    def clear(self, shapes) -> float:
        """The largest empty rectangle: the piece of the sheet that stays whole."""
        free = [(0.0, 0.0, self.L, self.H)]
        for p in sorted(shapes, key=lambda p: -p.area): free = _cut(free, p.bounds, 40, 1)
        return max(((x2 - x1) * (y2 - y1) for x1, y1, x2, y2 in free), default=0.0)

    def untidy(self, sheet: list[Piece]) -> float:
        """Pieces that stand alone although they pair, pieces of one part in two directions, one part in several places, small parts beside a
        window that is there for them, many different lines, free room in bits."""
        shapes = [self.shape(c) for c in sheet]; tree = shapely.STRtree(shapes); by = defaultdict(list); groups = within = 0
        hosts = [(p.area * SMALL, box(*p.bounds)) for p, c in zip(shapes, sheet) if self.windows(c[0]) or self.facing(c[0])]
        gaps = [tuple(sorted(size(g))) for k in {c[0] for c in sheet} for g in self.windows(k) + (self.facing(k) or [0, []])[1]]
        goes_in = lambda k: any(min(t[1], t[2]) <= g[0] and max(t[1], t[2]) <= g[1] for t in self.tiles[k] for g in gaps)       # it could lie in one
        lies = [next((h for h, (a, b) in enumerate(hosts) if p.area < 4 * a and b.contains(p.centroid)), None) if hosts else None for p in shapes]
        for i, c in enumerate(sheet): by[c[0]].append(i)
        odd = sum(len(v) - max(Counter(round(sheet[i][3] % 180, 3) % 180 for i in v).values()) for v in by.values())
        for v in by.values():
            inside = {lies[i] for i in v if lies[i] is not None}; within += 0.5 * len(inside); left = {i for i in v if lies[i] is None}; groups += not left
            if hosts and goes_in(sheet[v[0]][0]): within += 0.5 * len(left)
            while left:
                todo = [left.pop()]; groups += 1
                while todo:
                    for j in tree.query(shapes[i := todo.pop()], predicate='dwithin', distance=8):
                        if j in left: left.discard(int(j)); todo.append(int(j))
        big = [p.bounds for p in shapes if p.area > 0.004 * self.L * self.H]; lines = sum(len({round(b[i] / 2) for b in big}) for i in range(4))
        free = self.L * self.H - shapely.union_all([box(*p.bounds) for p in shapes]).area
        return 2 * self.single(sheet) + 3 * odd + 4 * (groups - len(by)) + within + 0.6 * lines + 25 * (1 - self.clear(shapes) / max(1.0, free))

    def single(self, sheet: list[Piece]) -> int:
        """Pieces that stand by themselves although two of their part would lie in each other; one that is left over is none."""
        by = defaultdict(list); out = 0
        for k, x, y, a in sheet: by[k].append((x, y, a))
        for k, all_ in by.items():
            pairs = [t[0] for t in self.tiles[k] if len(t[0]) == 2]
            if not pairs or len(all_) < 2: continue
            left = {(round(x), round(y), round(a) % 360): 1 for x, y, a in all_}; n = 0
            for x, y, a in all_:
                for (_, x0, y0, _), (_, x1, y1, b) in pairs:
                    t = math.radians(a); c, s = math.cos(t), math.sin(t); X, Y = x + c * (x1 - x0) - s * (y1 - y0), y + s * (x1 - x0) + c * (y1 - y0); q = round(a + b) % 360
                    if any((u, v, q) in left for u in (math.floor(X), math.ceil(X)) for v in (math.floor(Y), math.ceil(Y))): n += 1; break
            out += max(0, len(all_) - len(all_) % 2 - n)
        return out

    def whole(self, counts) -> float:
        """A little more for a sheet that holds of every part on it the same share of the order."""
        share = [n / self.n[k] for k, n in counts.items()]
        return 0.004 + 0.008 * len(counts) / len(self.n) if max(share) - min(share) < 1e-9 else 0.0


def _cut(free, r, least: float, near: float):
    """The largest free rectangles after one is taken."""
    x, y, X, Y = r; out = set()
    for f in free:
        if x >= f[2] - near or X <= f[0] + near or y >= f[3] - near or Y <= f[1] + near: out.add(f); continue
        if x - f[0] > least and f[3] - f[1] > least: out.add((f[0], f[1], x, f[3]))
        if f[2] - X > least and f[3] - f[1] > least: out.add((X, f[1], f[2], f[3]))
        if y - f[1] > least and f[2] - f[0] > least: out.add((f[0], f[1], f[2], y))
        if f[3] - Y > least and f[2] - f[0] > least: out.add((f[0], Y, f[2], f[3]))
    out = sorted(out)
    return [a for a in out if not any(b is not a and b[0] <= a[0] and b[1] <= a[1] and b[2] >= a[2] and b[3] >= a[3] for b in out)]
