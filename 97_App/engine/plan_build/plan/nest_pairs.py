# #431 (Beda 12-12, W50 review: #180, #206, #208, #470): an angled or cut-corner part is cut in PAIRS, one piece turned
# 180 deg against the other, so the two close into a tighter rectangle (a rib triangle and its turned copy make one box).
# The rectangle engine (nest_engine) places a pair as one box and keeps both true shapes (Placed.geom), so the DXF cuts
# exactly what was nested. Pure geometry: shapely only, no I/O.
from dataclasses import dataclass
import shapely
from shapely import affinity
from shapely.geometry import Polygon

GAIN = 0.9          # NR41 default: a pair is used only when its box is at most this share of two single boxes
STEPS = 40          # coarse steps of the slide along x (then bisection to 0.01 mm)
OFFSETS = 9         # offsets of the turned piece across the slide (-h .. h)
TOUCH = 1e-6        # mm2: gap 0 (D061 common line) = the two touch; kept far under the 0.01 mm2 of an overlap (D068)


@dataclass(frozen=True)
class Pair:
    w: float        # box of the pair (sheet x)
    h: float
    shapes: tuple   # the two pieces' shapes (outer + holes) inside the box [0, w] x [0, h]: piece as drawn, piece turned 180

    def __deepcopy__(self, memo): return self      # never changed: copies of a sheet share it

    def placed(self, x, y, rot):
        """the two shapes in the sheet frame: the box's corner at (x, y), turned 90 deg when rot (box h along x)."""
        out = []
        for g in self.shapes:
            if rot: g = affinity.translate(affinity.rotate(g, 90, origin=(0, 0)), self.h, 0)
            out.append(affinity.translate(g, x, y))
        return out


def _free(a, b, gap):
    return a.distance(b) >= gap - 1e-6 if gap > 0.05 else a.intersection(b).area <= TOUCH


def _slide(A, B, w, gap):
    """smallest dx >= 0 that moves B clear of A (B starts on top of A), or None"""
    prev, step = 0.0, w / STEPS
    if _free(A, B, gap): return 0.0
    for k in range(1, 2 * STEPS + 1):
        dx = k * step
        if _free(A, affinity.translate(B, dx, 0), gap):
            lo, hi = prev, dx
            for _ in range(20):
                mid = (lo + hi) / 2
                if _free(A, affinity.translate(B, mid, 0), gap): hi = mid
                else: lo = mid
            return hi
        prev = dx
    return None


def pair_of(poly, gap=0.0, gain=GAIN):
    """poly = the part's cut shape (any position). -> Pair when the part and its copy turned 180 deg fit a box of at most
    gain x two single boxes (both ways round tried: slide along x, and along y), else None."""
    if poly is None or poly.is_empty or poly.geom_type != 'Polygon': return None
    x0, y0, x1, y1 = poly.bounds
    A = affinity.translate(poly, -x0, -y0); w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0: return None
    if 2 * Polygon(poly.exterior).area > gain * 2 * w * h: return None     # two pieces can never fit the box: no search
    best = None
    for turn in (0, 90):            # slide along the box's x, then along its y (turn the part, find, turn back)
        P = affinity.rotate(A, turn, origin=(0, 0)) if turn else A
        px0, py0, px1, py1 = P.bounds; P = affinity.translate(P, -px0, -py0); pw, ph = px1 - px0, py1 - py0
        Ph = Polygon(P.exterior)            # the turned piece may not sit in a hole of the other (no part-in-hole here)
        B0 = affinity.rotate(P, 180, origin=(pw / 2, ph / 2)); Bh0 = Polygon(B0.exterior)
        for k in range(OFFSETS):
            dy = -ph + 2 * ph * k / (OFFSETS - 1)
            dx = _slide(Ph, affinity.translate(Bh0, 0, dy), pw, gap)
            if dx is None: continue
            B = affinity.translate(B0, dx, dy)
            bx0, by0, bx1, by1 = shapely.union(P, B).bounds
            area = (bx1 - bx0) * (by1 - by0)
            if best is None or area < best[0] - 1e-6:
                g1, g2 = (affinity.translate(g, -bx0, -by0) for g in (P, B))
                if turn:                    # back to the part's own turn: the box turns with it
                    g1, g2 = (affinity.translate(affinity.rotate(g, -90, origin=(0, 0)), 0, bx1 - bx0) for g in (g1, g2))
                    bw, bh = by1 - by0, bx1 - bx0
                else:
                    bw, bh = bx1 - bx0, by1 - by0
                best = (area, Pair(round(bw, 6), round(bh, 6), (g1, g2)))
    if best is None or best[0] > gain * 2 * w * h + 1e-6: return None
    return best[1]
