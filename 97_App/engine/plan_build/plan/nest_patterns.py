# D098 / D103 / D106 operator pattern library: the sheet layouts (cutting programs) the operator really cut in CypNest,
# read from the .nsds project files by 97_App/tools/nest_patterns/build_patterns.py into 10_TX_Library/nesting/patterns/
# tx_nest_patterns.json.gz (one record per program: sheet W x H, plan count, utilization, every piece's true placed
# outline in the sheet frame, x along the short side as nesting.py bins).
# cover(): before the engine nests a block, the operator's programs of the block's thickness and sheet (NR39: or a sheet
# a few mm smaller) whose pieces are all parts of the block are reused, best utilization first, as many copies as the
# block's pieces allow. A piece is a block part when its size (long x short side of the minimum rotated rectangle: the
# operator also cuts parts at odd angles) is within NR37 mm of OUR part (library outline at the plan size, D073), and
# our part's outline laid on its outline by a rotation (never a mirror) differs from it by <= NR38 of its area: the same
# part, same size, outline and hand. Holes and areas are not compared (the library keeps round holes apart from the
# outline, CypNest drawings carry double contours and its area keeps small holes), and the model does not matter (a
# shared part is the same part). The sheet then carries our part, with our holes, at the operator's place, so the cut contour is always
# the drawing's at the plan size. Each program is checked once (inside the sheet minus the block's edge, gap NR01, no
# overlap: nest_sparrow_adapter.check) and skipped if it fails. NR40 > 0: on a program sheet two parts may enter each
# other by that hairline per part (our outline laid on the operator's differs by hundredths of a mm, and his own
# drawings carry such overlaps); 0 = the engine's own limit (D068). The pieces left go to the engine as before; nesting.py
# keeps the result only if it needs no more sheets than the engine alone.
# A program with a piece whose outline the builder could not read right (piece `exact` false) is never loaded.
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
DIM_MM = NM.rule('pattern_size_mm', 1.0)              # NR37: size of the operator's piece vs our part at the plan size, mm
SHAPE_REL = NM.rule('pattern_shape_rel', 0.01)        # NR38: outline difference allowed, share of the piece's area
SHEET_MM = NM.rule('pattern_sheet_under_mm', 12.0)    # NR39: a program cut on a sheet up to this much smaller per side
HAIRLINE_MM = NM.rule('pattern_hairline_mm', 0.0)     # NR40: how far our parts may enter each other on a program sheet
SHEET_OVER_MM = 1.5                                   # ... or this much bigger (1221 x 2440) is tried on the block's sheet
THK_MM = 0.01
FILE_VERSION = 2                                      # build_patterns.VERSION: pieces carry `size` and `exact`
_LIB, _OURS, _PIECE, _FIT = {}, {}, {}, {}            # memos for the life of the process (same inputs -> same values)


def library(path=None):
    """[program] of the pattern file whose pieces were all read right, best utilization first, then id; [] when there is
    no file or it is an older version (some outlines read wrong: rebuild it)."""
    path = path or PATH
    if path not in _LIB:
        D = {}
        if os.path.exists(path):
            with gzip.open(path, 'rt', encoding='utf-8') as f:
                D = json.load(f)
            if D.get('version') != FILE_VERSION:
                print(f'nest_patterns: {path} is version {D.get("version")}, needs {FILE_VERSION} (build_patterns.py): no reuse', file=sys.stderr)
                D = {}
        _LIB[path] = [p for p in sorted(D.get('programs', []), key=lambda p: (-float(p.get('util') or 0), p['id']))
                      if p.get('pieces') and all(pc.get('exact') for pc in p['pieces'])]
    return _LIB[path]


def _frame(g):
    """(angle in deg of the long side, long side, short side) of g's minimum rotated rectangle: the size of a shape
    whatever angle it is placed at."""
    c = list(g.minimum_rotated_rectangle.exterior.coords)
    e = sorted(zip(c, c[1:3]), key=lambda s: -math.dist(*s))
    return (math.degrees(math.atan2(e[0][1][1] - e[0][0][1], e[0][1][0] - e[0][0][0])),) + tuple(math.dist(*x) for x in e)


def _key(row):
    o = row.get('outline'); return (o if isinstance(o, str) else None, float(row['L']), float(row['W']))


def _ours(row, outlines):
    """our part as cut -> (polygon with holes, its outline, the outline's frame): the library outline scaled to the plan
    size (D073), else the L x W rectangle."""
    k = _key(row)
    if k not in _OURS:
        from nest_sparrow_adapter import _part
        from nest_hybrid import solid
        q = solid(_part(outlines.get(k[0]), k[1], k[2], str(row['rid']))); o = Polygon(q.exterior)
        _OURS[k] = (q, o, _frame(o))
    return _OURS[k]


def _same(row, pc, outlines):
    """fast filter: the operator's piece pc has the size (NR37) of the block row's part. Areas are not compared: the
    library's true area and CypNest's count small holes differently (top plates), and _fit compares the outlines."""
    f = _ours(row, outlines)[2]
    return abs(pc['size'][0] - f[1]) <= DIM_MM and abs(pc['size'][1] - f[2]) <= DIM_MM


def _fit(pc, row, outlines):
    """our part of the block row laid on the operator's piece pc by a rotation (no mirror) -> (that placed polygon, the
    rotation in deg, its difference to his piece in mm2, holes included), or None when the outlines differ by more than
    SHAPE_REL of the piece's area. Of the rotations that fit, the one with the smallest difference: a rectangular plate
    is laid the way its holes fall on the operator's holes (he nests small parts inside them)."""
    key = (id(pc),) + _key(row)
    if key not in _FIT:
        if id(pc) not in _PIECE:
            P = Polygon(pc['outer']).buffer(0)
            _PIECE[id(pc)] = (P, _frame(P)[0], P.centroid) if P.geom_type == 'Polygon' and P.area > 0 else None
        best = None
        if _PIECE[id(pc)]:
            (P, aP, cP), (q, o, fo) = _PIECE[id(pc)], _ours(row, outlines)
            c = o.centroid; move = lambda g, a: affinity.translate(affinity.rotate(g, a, origin=c), cP.x - c.x, cP.y - c.y)
            ok = [(d, a) for d, a in ((move(o, a).symmetric_difference(P).area, a) for a in (aP - fo[0] + 90 * k for k in range(4)))
                  if d <= SHAPE_REL * P.area]
            if ok and (q.interiors or pc.get('holes')):       # the whole shapes, holes included, decide
                H = Polygon(pc['outer'], [h for h in pc.get('holes') or [] if len(h) > 2]).buffer(0)
                ok = [(move(q, a).symmetric_difference(H).area, a) for _, a in ok]
            ok.sort(key=lambda c: round(c[0]))      # smallest difference; equal to the mm2 (numeric noise): the rotation order
            if ok: best = (move(q, ok[0][1]), ok[0][1] % 360, ok[0][0])
        _FIT[key] = best
    return _FIT[key]


def _assign(prog, rows, left, outlines):
    """[(rid, placed polygon, rotation deg, difference mm2)] of one copy of prog, or None if a piece has no row left of
    its shape. A piece goes to the row whose part is nearest to it, holes included (a plate with a window is not a
    solid plate of the same outline), then the row with the most pieces left, then the lower rid."""
    if not all(any(_same(r, pc, outlines) for r in rows) for pc in prog['pieces']): return None     # cheap reject
    need, out = Counter(), []
    for pc in prog['pieces']:
        cand = []
        for r in rows:
            if left[r['rid']] - need[r['rid']] > 0 and _same(r, pc, outlines):
                g = _fit(pc, r, outlines)
                if g is not None: cand.append((r['rid'],) + g)
        if not cand: return None
        best = min(cand, key=lambda c: (round(c[3]), -(left[c[0]] - need[c[0]]), c[0]))
        need[best[0]] += 1; out.append(best)
    return out


def cover(R, SW, SH, edge, gap=None, path=None, outlines=None, min_fill=0.0):
    """-> (sheets of the operator programs reused, {rid: pieces left for the engine}). Each sheet carries .program (its id),
    .program_n (its piece count), .fill (true area of its pieces / sheet area) and .hairline (NR40, how far its pieces may
    enter each other); each piece .angle. R = block rows (rid, L, W, qty, outline, thk); outlines = the library outlines
    (lib.O); min_fill (D111): a program whose sheet is filled less is not reused. Nothing reused -> ([], all pieces)."""
    import copy
    from nest_sparrow_adapter import check, to_bin
    rows = [dict(r, rid=int(r['rid'])) for r in R.to_dict('records') if int(r['qty']) > 0]
    left = {r['rid']: int(r['qty']) for r in rows}; area = {r['rid']: r.get('area') for r in rows}     # true area of one piece
    thk = float(rows[0]['thk']) if rows and rows[0].get('thk') is not None else None
    bins = []
    fits = lambda a, b: -SHEET_OVER_MM <= b - a <= SHEET_MM       # program side a on block side b (NR39)
    for prog in (library(path) if ON else []):
        if not (fits(prog['W'], SW) and fits(prog['H'], SH)): continue
        if thk is not None and float(prog.get('thk') or 0) > 0 and abs(float(prog['thk']) - thk) > THK_MM: continue
        while True:     # again while it gives copies: the row nearest to a piece may run out before another row of its shape
            pieces = _assign(prog, rows, left, outlines or {})
            if not pieces: break
            need = Counter(x[0] for x in pieces)
            fill = sum(a if a and a > 0 else x[1].area for x, a in ((x, area.get(x[0])) for x in pieces)) / (SW * SH)
            if fill < min_fill: break
            one = to_bin([x[:2] for x in pieces], SW, SH, edge)
            one.program, one.program_n, one.fill, one.hairline = prog['id'], len(pieces), fill, HAIRLINE_MM
            for pl, x in zip(one.placed, pieces): pl.angle = round(x[2], 6)       # release check: the piece turned back = part size
            if check([one], dict(need), gap, edge): break    # outside the edge / overlap / not the gap
            n = min(left[k] // q for k, q in need.items())
            bins += [copy.deepcopy(one) for _ in range(n)]
            for k, q in need.items(): left[k] -= q * n
    return bins, {k: v for k, v in left.items() if v > 0}


def program_of(b):
    """the operator program id of sheet b, None when it is not one: a sheet a pull-ahead added pieces to is no longer the
    operator's program."""
    return b.program if getattr(b, 'program', None) and len(b.placed) == getattr(b, 'program_n', -1) else None


def programs_in(bins):
    """['<program id> xN'] of the operator programs among the final sheets (in sheet order), for nest_blocks.csv."""
    return [f'{k} x{n}' for k, n in Counter(filter(None, map(program_of, bins))).items()]
