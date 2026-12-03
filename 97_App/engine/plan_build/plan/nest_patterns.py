# D098 operator pattern library: the sheet layouts (cutting programs) the operator really cut in CypNest, read from the
# .nsds project files by 97_App/tools/nest_patterns/build_patterns.py into 10_TX_Library/nesting/patterns/
# tx_nest_patterns.json.gz (one record per program: sheet W x H, plan count, utilization, every piece's true placed
# outline in the sheet frame, x along the short side as nesting.py bins).
# cover(): before the engine nests a block, the operator's programs whose pieces are all in the block (same shape: bbox
# within max(3 mm, 2 %) and true area within 3 %, whatever the model or thickness: the same geometry fits the same way)
# are reused, best utilization first, as many copies as the block's pieces allow. Each program is checked once (inside
# the sheet minus the block's edge, gap NR01, no overlap: nest_sparrow_adapter.check) and skipped if it fails. The pieces
# left go to the engine as before. nesting.py keeps the result only if it needs no more sheets than the engine alone.
# Deterministic: programs in a fixed order (utilization, then id), pieces to rows by a fixed rule. No file = no reuse.
import gzip, json, os
from collections import Counter
from shapely.geometry import Polygon
import nest_engine as ne
import clroot as _CLR

PATH = os.environ.get('NEST_PATTERNS') or os.path.join(_CLR.CL, '10_TX_Library', 'nesting', 'patterns', 'tx_nest_patterns.json.gz')
DIM_MM, DIM_REL, AREA_REL = 3.0, 0.02, 0.03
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
    """the operator's piece pc has the shape of the block row (bbox and true area)."""
    a, b = sorted((float(row['L']), float(row['W'])), reverse=True); c, d = sorted((pc['bw'], pc['bh']), reverse=True)
    if abs(a - c) > max(DIM_MM, DIM_REL * a) or abs(b - d) > max(DIM_MM, DIM_REL * b): return False
    ar = float(row.get('area') or 0)
    return ar > 0 and abs(ar - float(pc['area'])) <= AREA_REL * ar


def _need(prog, rows, left):
    """{rid: pieces} one copy of prog takes from the block, or None if a piece has no row left of its shape. Pieces of
    one shape go to the row of that shape with the most pieces left (then the lower rid)."""
    need = Counter()
    for pc in prog['pieces']:
        cand = [r for r in rows if _same(r, pc) and left[int(r['rid'])] - need[int(r['rid'])] > 0]
        if not cand: return None
        rid = int(min(cand, key=lambda r: (-(left[int(r['rid'])] - need[int(r['rid'])]), int(r['rid'])))['rid'])
        need[rid] += 1
    return need


def _sheet(prog, need, rows, SW, SH, edge):
    """one bin of prog with each piece keyed by its block row (same rule as _need)."""
    from nest_sparrow_adapter import SBin
    b = SBin(SW, SH, m=edge); b.program = prog['id']; used = Counter()
    for pc in prog['pieces']:
        cand = [r for r in rows if _same(r, pc) and used[int(r['rid'])] < need.get(int(r['rid']), 0)]
        rid = int(min(cand, key=lambda r: int(r['rid']))['rid']); used[rid] += 1
        g = Polygon(pc['outer'], pc.get('holes') or [])
        x0, y0, x1, y1 = g.bounds
        b.put(rid, x0 - b.m, y0 - b.m, (x1 - x0) + ne.GAP, (y1 - y0) + ne.GAP, False); b.placed[-1].geom = g
    return b


def cover(R, SW, SH, edge, gap=None, path=None):
    """-> (bins of the operator programs reused, {rid: pieces left for the engine}, [program ids used]).
    R = block rows (rid, L, W, area, qty). Nothing reused -> ([], all pieces, [])."""
    import copy
    from nest_sparrow_adapter import check
    rows = [r for r in R.to_dict('records') if int(r['qty']) > 0]
    left = {int(r['rid']): int(r['qty']) for r in rows}
    bins, used = [], []
    for prog in library(path).get((int(SW), int(SH)), []):
        need = _need(prog, rows, left)
        if not need: continue
        n = min(left[k] // q for k, q in need.items())
        if n < 1: continue
        one = _sheet(prog, need, rows, SW, SH, edge)
        if check([one], dict(Counter(int(p.key) for p in one.placed)), gap, edge): continue    # outside the edge / overlap
        for _ in range(n): bins.append(copy.deepcopy(one))
        for k, q in need.items(): left[k] -= q * n
        used.append(f"{prog['id']} x{n}")
    return bins, {k: v for k, v in left.items() if v > 0}, used


def programs_in(bins):
    """['<program id> xN'] of the operator programs among the final sheets (in sheet order), for nest_blocks.csv."""
    c = Counter(getattr(b, 'program', None) for b in bins); c.pop(None, None)
    return [f'{k} x{n}' for k, n in c.items()]
