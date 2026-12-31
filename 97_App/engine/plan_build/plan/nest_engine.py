# Illustrative rectangle nesting engine (bounding boxes, MaxRects, 90 deg rotation allowed).
# DEMO ONLY: real nests are made in CypNest from the true part outlines. Pure Python, no I/O, so it can be reused later.
import copy
from dataclasses import dataclass, field

GAP = 5      # mm between parts
MARGIN = 5   # mm sheet edge


@dataclass
class Piece:
    key: str      # part type key inside the block
    w: float
    h: float
    pair: object = None   # #431: a nest_pairs.Pair = TWO pieces of the part (one turned 180 deg) in one w x h box


@dataclass
class Placed:
    key: str
    x: float
    y: float
    w: float
    h: float
    rot: bool


@dataclass
class Bin:
    W: float
    H: float
    free: list = field(default_factory=list)
    placed: list = field(default_factory=list)
    m: float = None          # sheet edge of THIS sheet (D061: NR02, or NR23 edge_min for a block with a part that needs it)

    def __post_init__(self):
        if self.m is None: self.m = MARGIN
        # usable area, inflated by one gap because every piece is inflated by one gap
        self.free = [(0.0, 0.0, self.W - 2 * self.m + GAP, self.H - 2 * self.m + GAP)]

    def __deepcopy__(self, memo):
        """the sheet and its pieces are new, the shapes are the same: a shape never changes, a piece that moves gets another"""
        new = copy.copy(self); new.free, new.placed = list(self.free), [copy.copy(p) for p in self.placed]; memo[id(self)] = new
        for p in new.placed:                     # the two pieces of a pair share one mark, and no other sheet has it (unplace)
            if getattr(p, 'pair', None) is not None: p.pair = memo.setdefault(id(p.pair), list(p.pair))
        return new

    def find(self, w, h, mode='bssf'):
        """Best free rectangle for the piece, both orientations. mode: bssf = best short side fit, baf = best area fit,
        bl = bottom-left (along the long side first). Returns (score, x, y, w, h, rot) or None."""
        best = None
        for (fx, fy, fw, fh) in self.free:
            for rot, (pw, ph) in ((False, (w, h)), (True, (h, w))):
                if pw <= fw + 1e-6 and ph <= fh + 1e-6:
                    if mode == 'bssf': sc = (min(fw - pw, fh - ph), max(fw - pw, fh - ph), fy, fx)
                    elif mode == 'baf': sc = (fw * fh - pw * ph, min(fw - pw, fh - ph), fy, fx)
                    else: sc = (fy + ph, fx, 0, 0)
                    if best is None or sc < best[0]:
                        best = (sc, fx, fy, pw, ph, rot)
        return best

    def put(self, key, x, y, w, h, rot, pair=None):
        """Take the piece's rectangle out of the free rectangles (MaxRects split) and drop every free rectangle that lies
        inside another one (of two equal ones the first stays). D181: only pairs with a NEW rectangle are compared. The free
        list has no such pair when it comes in (it starts as one rectangle and only this method changes it) and the
        rectangles the piece does not touch keep their values and order, so a pair of them gives the answer it gave
        before: the same list as comparing every pair. box = the corners (x0, y0, x1, y1) of `new`, added once."""
        new, box, fresh = [], [], []             # fresh = positions in `new` of the rectangles split off here
        xw, yh = x + w, y + h
        for r in self.free:
            fx, fy, fw, fh = r; fx1, fy1 = fx + fw, fy + fh
            if x >= fx1 or xw <= fx or y >= fy1 or yh <= fy:
                if fw > 1 and fh > 1: new.append(r); box.append((fx, fy, fx1, fy1))
                continue
            if fh > 1:
                if x > fx and x - fx > 1: fresh.append(len(new)); new.append((fx, fy, x - fx, fh)); box.append((fx, fy, fx + (x - fx), fy1))
                if xw < fx1 and fx1 - xw > 1: fresh.append(len(new)); new.append((xw, fy, fx1 - xw, fh)); box.append((xw, fy, xw + (fx1 - xw), fy1))
            if fw > 1:
                if y > fy and y - fy > 1: fresh.append(len(new)); new.append((fx, fy, fw, y - fy)); box.append((fx, fy, fx1, fy + (y - fy)))
                if yh < fy1 and fy1 - yh > 1: fresh.append(len(new)); new.append((fx, yh, fw, fy1 - yh)); box.append((fx, yh, fx1, yh + (fy1 - yh)))
        if fresh:
            dead = [False] * len(new); fs = set(fresh); old = [i for i in range(len(new)) if i not in fs]
            for i in fresh:
                a0, a1, a2, a3 = box[i]; a = new[i]
                for j, (b0, b1, b2, b3) in enumerate(box):         # a new rectangle inside any other
                    if a0 >= b0 and a1 >= b1 and a2 <= b2 and a3 <= b3 and i != j and (i > j or a != new[j]): dead[i] = True; break
                for j in old:                                       # an old rectangle inside this new one
                    b0, b1, b2, b3 = box[j]
                    if b0 >= a0 and b1 >= a1 and b2 <= a2 and b3 <= a3 and (j > i or new[j] != a): dead[j] = True
            new = [a for a, d in zip(new, dead) if not d]
        self.free = new
        if pair is None:
            self.placed.append(Placed(key, x + self.m, y + self.m, w - GAP, h - GAP, rot)); return
        tag = [pair]                                                # #431: a pair = its two pieces, each with its true shape;
        for g in pair.placed(x + self.m, y + self.m, rot):          # both carry the same tag (unplace puts them back as one)
            gx0, gy0, gx1, gy1 = g.bounds
            q = Placed(key, gx0, gy0, gx1 - gx0, gy1 - gy0, rot); q.geom = g; q.area = g.area; q.pair = tag
            self.placed.append(q)

    def used(self):
        return sum(getattr(p, 'area', None) or (p.geom.area if getattr(p, 'geom', None) is not None else p.w * p.h) for p in self.placed)

    def util(self):
        return self.used() / (self.W * self.H)

    def signature(self):
        """same signature = same sheet (one drawing, repeated). The true placed shape is part of it (audit 03-12: an
        asymmetric part turned 180 deg in the same rectangle gave the same signature, so two different sheets were drawn
        as one repeated sheet)."""
        return tuple(sorted((p.key, round(p.x), round(p.y), round(p.w), round(p.h), bool(p.rot), geo_sig(p)) for p in self.placed))


def geo_sig(p):
    """fingerprint of a placed piece's true shape in the sheet frame ('' = rectangle only)"""
    g = getattr(p, 'geom', None)
    if g is None:
        return ''
    known = getattr(p, '_sig', None)             # asked many times of a piece that did not move: kept with the shape it is of
    if known is None or known[0] is not g: known = p._sig = (g, _shape_sig(g))
    return known[1]


def _shape_sig(g):
    import hashlib, shapely
    try:
        g = shapely.normalize(shapely.set_precision(g, 0.01))
        return hashlib.sha1(shapely.to_wkb(g, hex=False)).hexdigest()[:16]
    except Exception:
        return hashlib.sha1(g.wkt.encode()).hexdigest()[:16]


SORTS = {
    'area': lambda p: (-(p.w * p.h), -max(p.w, p.h), p.key),
    'long': lambda p: (-max(p.w, p.h), -min(p.w, p.h), p.key),
    'short': lambda p: (-min(p.w, p.h), -max(p.w, p.h), p.key),
}


MODES = ('bssf', 'baf', 'bl')


def first_fit(pieces, W, H, bins=None, mode='bssf'):
    """Place every piece in the first sheet where it fits; open a new sheet when none fits."""
    bins = [] if bins is None else bins
    for p in pieces:
        w, h = p.w + GAP, p.h + GAP
        for b in bins:
            f = b.find(w, h, mode)
            if f:
                b.put(p.key, *f[1:], pair=p.pair); break
        else:
            b = Bin(W, H); f = b.find(w, h, mode)
            if f is None:
                raise ValueError(f'part {p.key} {p.w}x{p.h} does not fit the sheet {W}x{H}')
            b.put(p.key, *f[1:], pair=p.pair); bins.append(b)
    return bins


def score(bins):
    last = min((b.used() for b in bins), default=0)
    return (len(bins), last)


def pack(pieces, W, H):
    """Try the sort orders and keep the result with the fewest sheets (then the emptiest tail sheet)."""
    best = None
    for name, key in SORTS.items():
        srt = sorted(pieces, key=key)
        for mode in MODES:
            bins = first_fit(srt, W, H, mode=mode)
            if best is None or score(bins) < score(best):
                best = bins
    return best


def pack_by_group(groups, W, H, tail_util=0.5):
    """D007: one nest per model (group). Then low-utilisation tail sheets of all models are re-nested together,
    first into the free space of the kept sheets, then on new mixed sheets."""
    keep, tail = [], []
    for g in groups:
        for b in pack(g, W, H):
            (tail if b.util() < tail_util else keep).append(b)
    if tail:
        loose = unplace([p for b in tail for p in b.placed])
        best = None
        for key in SORTS.values():
            import copy
            bins = first_fit(sorted(loose, key=key), W, H, copy.deepcopy(keep))
            if best is None or score(bins) < score(best):
                best = bins
        keep = best
    return keep


def unplace(placed):
    """placed pieces -> the pieces to place again (own size, unturned); the two pieces of a pair (#431) -> one pair piece"""
    out, seen = [], set()
    for p in placed:
        pr = getattr(p, 'pair', None)
        if pr is None:
            out.append(Piece(p.key, p.h if p.rot else p.w, p.w if p.rot else p.h))
        elif id(pr) not in seen:
            seen.add(id(pr)); out.append(Piece(p.key, pr[0].w, pr[0].h, pr[0]))
    return out


def box_of(w, h, pair):
    """the box one placement takes: the pair's (two pieces) or the part's own (one piece) -> (w, h, pieces)"""
    return (pair.w, pair.h, 2) if pair is not None else (w, h, 1)


def pieces(key, w, h, n, pair=None):
    """n pieces of a part: as pairs (#431) when it has one, an odd piece alone"""
    if pair is None: return [Piece(key, w, h) for _ in range(n)]
    return [Piece(key, pair.w, pair.h, pair) for _ in range(n // 2)] + [Piece(key, w, h) for _ in range(n % 2)]


def check(bins, need):
    """Validity: inside the sheet, no overlap, every piece placed once. Returns list of problems (empty = OK)."""
    bad = []; got = {}
    for n, b in enumerate(bins, 1):
        for p in b.placed:
            got[p.key] = got.get(p.key, 0) + 1
            if p.x < b.m - 1e-6 or p.y < b.m - 1e-6 or p.x + p.w > b.W - b.m + 1e-6 or p.y + p.h > b.H - b.m + 1e-6:
                bad.append(f'sheet {n}: {p.key} outside the sheet')
        for i, a in enumerate(b.placed):
            for c in b.placed[i + 1:]:
                if a.x < c.x + c.w + GAP - 1e-6 and c.x < a.x + a.w + GAP - 1e-6 and a.y < c.y + c.h + GAP - 1e-6 and c.y < a.y + a.h + GAP - 1e-6:
                    bad.append(f'sheet {n}: {a.key} overlaps {c.key}')
    for k, q in need.items():
        if got.get(k, 0) != q: bad.append(f'{k}: placed {got.get(k, 0)} of {q}')
    return bad


def pack_kit(rows, units, W, H, kmax=12):
    """Repeat layout for one kit (parts of one model cut for the same number of units).
    rows = [(key, w, h, qty_per_unit, pair or None)] (#431: pieces of a part with a pair are cut in pairs). Tries a pattern of k units (k = 1..kmax), repeats it, nests the remainder units
    apart; keeps the k with the fewest sheets (then the fewest different layouts)."""
    import copy
    def pcs(n): return [x for k, w, h, q, pr in rows for x in pieces(k, w, h, int(q) * n, pr)]
    best = None
    for k in range(1, min(units, kmax) + 1):
        pat = pack(pcs(k), W, H); reps, rem = divmod(units, k)
        tail = pack(pcs(rem), W, H) if rem else []
        cand = (len(pat) * reps + len(tail), len(pat) + len(tail), k)
        if best is None or cand < best[0]:
            best = (cand, pat, reps, tail)
    _, pat, reps, tail = best
    return [copy.deepcopy(b) for _ in range(reps) for b in pat] + tail


def nest_block(kits, W, H, tails=(0.5, 0.65, 0.8)):
    """Block = one machine + material + thickness + sheet size. Each kit gets its repeat layout (D007: a model's parts
    of one thickness stay together); sheets below the tail utilisation are then re-nested together (mixed tail sheets),
    first into the free space of the kept sheets. Keeps the tail threshold that gives the fewest sheets."""
    import copy
    base = [b for rows, units in kits for b in pack_kit(rows, units, W, H)]
    best = None
    for tu in tails:
        keep = [b for b in base if b.util() >= tu]; tail = [b for b in base if b.util() < tu]
        res = keep
        if tail:
            loose = unplace([p for b in tail for p in b.placed])
            res = None
            for key in SORTS.values():
                srt = sorted(loose, key=key)
                for mode in MODES:
                    bins = first_fit(srt, W, H, copy.deepcopy(keep), mode)
                    if res is None or score(bins) < score(res):
                        res = bins
        cand = (len(res), len({b.signature() for b in res}))
        if best is None or cand < best[0]:
            best = (cand, res)
    return best[1]


def add_fillers(bins, fillers, W, H):
    """R2 (D032): fillers never open a sheet of their own while there is room. They go into the free space of the
    block's sheets first (all sort orders x fit rules tried, fewest sheets kept); a new sheet only if nothing fits."""
    import copy
    if not fillers:
        return bins
    best = None
    for key in SORTS.values():
        srt = sorted(fillers, key=key)
        for mode in MODES:
            res = first_fit(srt, W, H, copy.deepcopy(bins), mode)
            if best is None or score(res) < score(best):
                best = res
    return best
