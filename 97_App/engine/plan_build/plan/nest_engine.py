# Illustrative rectangle nesting engine (bounding boxes, MaxRects, 90 deg rotation allowed).
# DEMO ONLY: real nests are made in CypNest from the true part outlines. Pure Python, no I/O, so it can be reused later.
from dataclasses import dataclass, field

GAP = 5      # mm between parts
MARGIN = 5   # mm sheet edge


@dataclass
class Piece:
    key: str      # part type key inside the block
    w: float
    h: float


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

    def put(self, key, x, y, w, h, rot):
        new = []
        for (fx, fy, fw, fh) in self.free:
            if x >= fx + fw or x + w <= fx or y >= fy + fh or y + h <= fy:
                new.append((fx, fy, fw, fh)); continue
            if x > fx: new.append((fx, fy, x - fx, fh))
            if x + w < fx + fw: new.append((x + w, fy, fx + fw - (x + w), fh))
            if y > fy: new.append((fx, fy, fw, y - fy))
            if y + h < fy + fh: new.append((fx, y + h, fw, fy + fh - (y + h)))
        new = [r for r in new if r[2] > 1 and r[3] > 1]
        keep = []
        for i, a in enumerate(new):
            if not any(i != j and a[0] >= b[0] and a[1] >= b[1] and a[0] + a[2] <= b[0] + b[2] and a[1] + a[3] <= b[1] + b[3]
                       and (a != b or i > j) for j, b in enumerate(new)):
                keep.append(a)
        self.free = keep
        self.placed.append(Placed(key, x + self.m, y + self.m, w - GAP, h - GAP, rot))

    def used(self):
        return sum(p.w * p.h for p in self.placed)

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
                b.put(p.key, *f[1:]); break
        else:
            b = Bin(W, H); f = b.find(w, h, mode)
            if f is None:
                raise ValueError(f'part {p.key} {p.w}x{p.h} does not fit the sheet {W}x{H}')
            b.put(p.key, *f[1:]); bins.append(b)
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
        loose = [Piece(p.key, p.h if p.rot else p.w, p.w if p.rot else p.h) for b in tail for p in b.placed]
        best = None
        for key in SORTS.values():
            import copy
            bins = first_fit(sorted(loose, key=key), W, H, copy.deepcopy(keep))
            if best is None or score(bins) < score(best):
                best = bins
        keep = best
    return keep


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
    rows = [(key, w, h, qty_per_unit)]. Tries a pattern of k units (k = 1..kmax), repeats it, nests the remainder units
    apart; keeps the k with the fewest sheets (then the fewest different layouts)."""
    import copy
    def pcs(n): return [Piece(k, w, h) for (k, w, h, q) in rows for _ in range(int(q) * n)]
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
            loose = [Piece(p.key, p.h if p.rot else p.w, p.w if p.rot else p.h) for b in tail for p in b.placed]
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
