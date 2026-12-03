# D098 operator pattern library: the sheet layouts (cutting programs) the operator really cut in CypNest, read from the
# .nsds project files by 97_App/tools/nest_patterns/build_patterns.py into 10_TX_Library/nesting/patterns/
# tx_nest_patterns.json.gz (one record per program: sheet W x H, plan count, utilization, every piece's true placed
# outline in the sheet frame, x along the short side as nesting.py bins).
# cover(): before the engine nests a block, the operator's programs of the block's sheet size and thickness whose pieces
# are all parts of the block are reused, best utilization first, as many copies as the block's pieces allow (D103). A
# piece is a block part when its bbox is within NR37 mm and its true area within 3 % (fast filter), and OUR part (library
# outline at the plan size, D073) laid on it by a rotation (never a mirror) differs from it by <= NR38 of its area (same
# part: same size, shape, hand and holes; the model does not matter, a shared part is the same part). The sheet then
# carries our part at the operator's place, so the cut
# contour is always the drawing's at the plan size. Each program is checked once (inside the sheet minus the block's
# edge, gap NR01, no overlap: nest_sparrow_adapter.check) and skipped if it fails. The pieces left go to the engine as
# before; nesting.py keeps the result only if it needs no more sheets than the engine alone.
# A program with a piece whose outline the builder could not read right (piece `exact` false) is never reused.
# Deterministic: programs in a fixed order (utilization, then id), pieces to rows by a fixed rule. No file or NR36 = 0:
# no reuse.
import gzip, json, math, os, sys
from collections import Counter
from shapely import affinity
from shapely.geometry import Polygon
import clroot as _CLR
import nest_modes as NM

PATH = os.environ.get('NEST_PATTERNS') or os.path.join(_CLR.CL, '10_TX_Library', 'nesting', 'patterns', 'tx_nest_patterns.json.gz')
ON = NM.rule('pattern_reuse', 1) == 1                  # NR36: operator program reuse on (1) / off (0)
DIM_MM = NM.rule('pattern_size_mm', 1.0)              # NR37: bbox of the operator's piece vs the plan size, mm
SHAPE_REL = NM.rule('pattern_shape_rel', 0.01)        # NR38: shape difference allowed, share of the piece's area
AREA_REL = 0.03                                       # fast filter only (the shape check is stricter)
THK_MM = 0.01
FILE_VERSION = 2                                      # build_patterns.VERSION: pieces carry `exact`
_LIB = {}


def library(path=None):
    """{(W, H): [program]} of the pattern file (W = short side), best utilization first; {} when there is no file."""
    path = path or PATH
    if path not in _LIB:
        lib = {}
        if os.path.exists(path):
            with gzip.open(path, 'rt', encoding='utf-8') as f:
                D = json.load(f)
            if D.get('version') != FILE_VERSION:           # an older build read some outlines wrong: rebuild it
                print(f'nest_patterns: {path} is version {D.get("version")}, needs {FILE_VERSION} (build_patterns.py): no reuse', file=sys.stderr)
                D = {}
            for p in sorted(D.get('programs', []), key=lambda p: (-float(p.get('util') or 0), p['id'])):
                if p.get('pieces'): lib.setdefault((round(p['W']), round(p['H'])), []).append(p)
        _LIB[path] = lib
    return _LIB[path]


def _same(row, pc):
    """fast filter: the operator's piece pc has the bbox and true area of the block row."""
    a, b = sorted((float(row['L']), float(row['W'])), reverse=True); c, d = sorted((pc['bw'], pc['bh']), reverse=True)
    if abs(a - c) > DIM_MM or abs(b - d) > DIM_MM: return False
    ar = float(row.get('area') or 0)
    return ar > 0 and abs(ar - float(pc['area'])) <= AREA_REL * ar


def _axis(g):
    """angle (deg) of the long side of g's minimum rotated rectangle."""
    c = list(g.minimum_rotated_rectangle.exterior.coords)
    e = max(zip(c, c[1:]), key=lambda s: math.dist(*s))
    return math.degrees(math.atan2(e[1][1] - e[0][1], e[1][0] - e[0][0]))


def _outline(row):
    o = row.get('outline'); return o if isinstance(o, str) else None


def _ours(row, outlines):
    """our part as cut: the library outline scaled to the plan size (D073) with its holes, else the L x W rectangle."""
    from nest_sparrow_adapter import _part
    from nest_hybrid import solid
    return solid(_part(outlines.get(_outline(row)), float(row['L']), float(row['W']), str(row['rid'])))


_PIECE, _FIT = {}, {}      # per library piece (polygon, axis, centroid) / per piece x part: the placed polygon or None


def _fit(pc, row, outlines):
    """our part of the block row laid on the operator's piece pc by a rotation (no mirror) -> that placed polygon, or None
    when the shapes differ by more than SHAPE_REL of the piece's area. Memo for the life of the library (same inputs)."""
    key = (id(pc), _outline(row), float(row['L']), float(row['W']))
    if key in _FIT: return _FIT[key]
    if id(pc) not in _PIECE:
        P = Polygon(pc['outer'], pc.get('holes') or []).buffer(0)
        _PIECE[id(pc)] = (P, _axis(P), P.centroid) if not P.is_empty and P.area > 0 else None
    best = None
    if _PIECE[id(pc)]:
        P, aP, cP = _PIECE[id(pc)]; q = _ours(row, outlines); a0, c = aP - _axis(q), q.centroid
        for k in range(4):
            g = affinity.rotate(q, a0 + 90 * k, origin=c)
            g = affinity.translate(g, cP.x - c.x, cP.y - c.y)      # rotation about the centroid keeps it in place
            d = g.symmetric_difference(P).area
            if best is None or d < best[0] - 1e-6: best = (d, g)
        best = best[1] if best[0] <= SHAPE_REL * P.area else None
    _FIT[key] = best
    return best


def _assign(prog, rows, left, outlines):
    """[(rid, placed polygon)] of one copy of prog, or None if a piece has no row left of its shape. A piece goes to the
    row of its shape with the most pieces left (then the lower rid)."""
    if not all(any(_same(r, pc) for r in rows) for pc in prog['pieces']): return None     # cheap reject, no shapely
    need, out = Counter(), []
    for pc in prog['pieces']:
        cand = []
        for r in rows:
            if left[r['rid']] - need[r['rid']] > 0 and _same(r, pc):
                g = _fit(pc, r, outlines)
                if g is not None: cand.append((r['rid'], g))
        if not cand: return None
        rid, g = min(cand, key=lambda c: (-(left[c[0]] - need[c[0]]), c[0]))
        need[rid] += 1; out.append((rid, g))
    return out


def cover(R, SW, SH, edge, gap=None, path=None, outlines=None):
    """-> (sheets of the operator programs reused, {rid: pieces left for the engine}). Each sheet carries .program (its id)
    and .program_n (its piece count). R = block rows (rid, L, W, area, qty, outline, thk); outlines = the library outlines
    (lib.O). Nothing reused -> ([], all pieces)."""
    import copy
    from nest_sparrow_adapter import check, to_bin
    rows = [dict(r, rid=int(r['rid'])) for r in R.to_dict('records') if int(r['qty']) > 0]
    left = {r['rid']: int(r['qty']) for r in rows}
    thk = float(rows[0]['thk']) if rows and rows[0].get('thk') is not None else None
    bins = []
    for prog in (library(path).get((int(SW), int(SH)), []) if ON else []):
        if thk is not None and float(prog.get('thk') or 0) > 0 and abs(float(prog['thk']) - thk) > THK_MM: continue
        if not all(pc.get('exact') for pc in prog['pieces']): continue     # a piece outline not read right: never reused
        pieces = _assign(prog, rows, left, outlines or {})
        if not pieces: continue
        need = Counter(rid for rid, _ in pieces)
        one = to_bin(pieces, SW, SH, edge); one.program, one.program_n = prog['id'], len(pieces)
        if check([one], dict(need), gap, edge): continue    # outside the edge / overlap / not the gap
        n = min(left[k] // q for k, q in need.items())
        bins += [copy.deepcopy(one) for _ in range(n)]
        for k, q in need.items(): left[k] -= q * n
    return bins, {k: v for k, v in left.items() if v > 0}


def programs_in(bins):
    """['<program id> xN'] of the operator programs among the final sheets (in sheet order), for nest_blocks.csv. A sheet
    a pull-ahead added pieces to is no longer the operator's program."""
    c = Counter(b.program for b in bins if getattr(b, 'program', None) and len(b.placed) == getattr(b, 'program_n', -1))
    return [f'{k} x{n}' for k, n in c.items()]
