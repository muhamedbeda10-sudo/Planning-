# D098 operator pattern library: the sheet layouts (cutting programs) the operator really cut in CypNest, read from the
# .nsds project files by 97_App/tools/nest_patterns/build_patterns.py into 10_TX_Library/nesting/patterns/
# tx_nest_patterns.json.gz (one record per program: sheet W x H, plan count, utilization, every piece's true placed
# outline in the sheet frame, x along the short side as nesting.py bins).
# cover(): before the engine nests a block, the operator's programs whose pieces are all parts of the block are reused,
# best utilization first, as many copies as the block's pieces allow. A piece is a block part when its bbox is within
# max(3 mm, 2 %) and its true area within 3 % (fast filter), and OUR part (library outline at the plan size, D073) laid on
# it by a rotation (never a mirror) differs from it by <= 1 % of its area (same shape, same hand, same holes; any model or
# thickness: the same geometry fits the same way). The sheet then carries our part at the operator's place, so the cut
# contour is always the drawing's at the plan size. Each program is checked once (inside the sheet minus the block's
# edge, gap NR01, no overlap: nest_sparrow_adapter.check) and skipped if it fails. The pieces left go to the engine as
# before; nesting.py keeps the result only if it needs no more sheets than the engine alone.
# Deterministic: programs in a fixed order (utilization, then id), pieces to rows by a fixed rule. No file = no reuse.
import gzip, json, math, os
from collections import Counter
from shapely import affinity
from shapely.geometry import Polygon
import nest_engine as ne
import clroot as _CLR

PATH = os.environ.get('NEST_PATTERNS') or os.path.join(_CLR.CL, '10_TX_Library', 'nesting', 'patterns', 'tx_nest_patterns.json.gz')
DIM_MM, DIM_REL, AREA_REL, SHAPE_REL = 3.0, 0.02, 0.03, 0.01
_LIB = {}


def library(path=None):
    """{(W, H): [program]} of the pattern file (W = short side), best utilization first; {} when there is no file."""
    path = path or PATH
    if path not in _LIB:
        lib = {}
        if os.path.exists(path):
            with gzip.open(path, 'rt', encoding='utf-8') as f:
                D = json.load(f)
            for p in sorted(D.get('programs', []), key=lambda p: (-float(p.get('util') or 0), p['id'])):
                if p.get('pieces'): lib.setdefault((round(p['W']), round(p['H'])), []).append(p)
        _LIB[path] = lib
    return _LIB[path]


def _same(row, pc):
    """fast filter: the operator's piece pc has the bbox and true area of the block row."""
    a, b = sorted((float(row['L']), float(row['W'])), reverse=True); c, d = sorted((pc['bw'], pc['bh']), reverse=True)
    if abs(a - c) > max(DIM_MM, DIM_REL * a) or abs(b - d) > max(DIM_MM, DIM_REL * b): return False
    ar = float(row.get('area') or 0)
    return ar > 0 and abs(ar - float(pc['area'])) <= AREA_REL * ar


def _axis(g):
    """angle (deg) of the long side of g's minimum rotated rectangle."""
    c = list(g.minimum_rotated_rectangle.exterior.coords)
    e = max(zip(c, c[1:]), key=lambda s: math.dist(*s))
    return math.degrees(math.atan2(e[1][1] - e[0][1], e[1][0] - e[0][0]))


def _ours(row, outlines):
    """our part as cut: the library outline scaled to the plan size (D073) with its holes, else the L x W rectangle."""
    from nest_sparrow_adapter import _part
    o = outlines.get(row.get('outline')) if isinstance(row.get('outline'), str) else None
    pt = _part(o, float(row['L']), float(row['W']), str(row['rid']))
    return Polygon(pt.poly.exterior.coords, [h.exterior.coords for h in pt.holes]) if pt.holes else pt.poly


def _fit(q, pc):
    """our part q laid on the operator's piece pc by a rotation (no mirror) -> that placed polygon, or None when the shapes
    differ by more than SHAPE_REL of the piece's area."""
    P = Polygon(pc['outer'], pc.get('holes') or []).buffer(0)
    if P.is_empty or P.area <= 0: return None
    a0, best = _axis(P) - _axis(q), None
    for k in range(4):
        g = affinity.rotate(q, a0 + 90 * k, origin='centroid')
        g = affinity.translate(g, P.centroid.x - g.centroid.x, P.centroid.y - g.centroid.y)
        d = g.symmetric_difference(P).area
        if best is None or d < best[0] - 1e-6: best = (d, g)
    return best[1] if best[0] <= SHAPE_REL * P.area else None


def _assign(prog, rows, left, match):
    """[(rid, placed polygon)] of one copy of prog, or None if a piece has no row left of its shape. A piece goes to the
    row of its shape with the most pieces left (then the lower rid)."""
    need, out = Counter(), []
    for i, pc in enumerate(prog['pieces']):
        cand = [(int(r['rid']), g) for r in rows if left[int(r['rid'])] - need[int(r['rid'])] > 0
                for g in [match(i, pc, r)] if g is not None]
        if not cand: return None
        rid, g = min(cand, key=lambda c: (-(left[c[0]] - need[c[0]]), c[0]))
        need[rid] += 1; out.append((rid, g))
    return out


def _sheet(prog, pieces, SW, SH, edge):
    """one bin of prog: our part of each block row at the operator's place; .program names the program."""
    from nest_sparrow_adapter import SBin
    b = SBin(SW, SH, m=edge); b.program = prog['id']
    for rid, g in pieces:
        x0, y0, x1, y1 = g.bounds
        b.put(rid, x0 - b.m, y0 - b.m, (x1 - x0) + ne.GAP, (y1 - y0) + ne.GAP, False); b.placed[-1].geom = g
    b.program_n = len(b.placed)
    return b


def cover(R, SW, SH, edge, gap=None, path=None, outlines=None):
    """-> (bins of the operator programs reused, {rid: pieces left for the engine}, [program ids used]).
    R = block rows (rid, L, W, area, qty, outline); outlines = the library outlines (lib.O). Nothing reused ->
    ([], all pieces, [])."""
    import copy
    from nest_sparrow_adapter import check
    rows = [r for r in R.to_dict('records') if int(r['qty']) > 0]
    left = {int(r['rid']): int(r['qty']) for r in rows}
    ours, fits = {}, {}

    def match(i, pc, r):                         # our part of row r laid on piece pc, or None (memo per piece x row)
        key = (id(pc), int(r['rid']))
        if key not in fits:
            g = None
            if _same(r, pc):
                if int(r['rid']) not in ours: ours[int(r['rid'])] = _ours(r, outlines or {})
                g = _fit(ours[int(r['rid'])], pc)
            fits[key] = g
        return fits[key]

    bins, used = [], []
    for prog in library(path).get((int(SW), int(SH)), []):
        pieces = _assign(prog, rows, left, match)
        if not pieces: continue
        need = Counter(rid for rid, _ in pieces)
        n = min(left[k] // q for k, q in need.items())
        one = _sheet(prog, pieces, SW, SH, edge)
        if check([one], dict(need), gap, edge): continue    # outside the edge / overlap / not the gap
        bins += [copy.deepcopy(one) for _ in range(n)]
        for k, q in need.items(): left[k] -= q * n
        used.append(f"{prog['id']} x{n}")
    return bins, {k: v for k, v in left.items() if v > 0}, used


def programs_in(bins):
    """['<program id> xN'] of the operator programs among the final sheets (in sheet order), for nest_blocks.csv. A sheet
    a pull-ahead added pieces to is no longer the operator's program."""
    c = Counter(b.program for b in bins if getattr(b, 'program', None) and len(b.placed) == getattr(b, 'program_n', -1))
    return [f'{k} x{n}' for k, n in c.items()]
