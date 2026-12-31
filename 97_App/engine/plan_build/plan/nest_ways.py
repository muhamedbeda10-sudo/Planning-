# The ways of a block (R11 to R14 of docs/tasks/README.md): the one door from a plan's nesting to the nesting lab (nestlab.produce).
# nesting.py hands over the rows of a block and gets back its layouts as sheets of its own (nest_engine.Bin): the free layout and one
# full sheet that is repeated (kits of whole units are nest_modes.search_kit's), and with NEST_ROWS over 0 the operator's way in
# straight rows (nestlab.produce.arrange). The lab lays them and judges every
# sheet with its validator; the plan's own check (nest_sparrow_adapter.check) judges them again here. Which way is taken is
# nestlab.produce.strategy.pick, asked by nest_modes.choose.
#   - A part type = the plan's own program signature (nesting._gsig: outline, L, W): two rows of one drawing are one type, so a
#     sheet repeated over several orders stays one program. The pieces go to the rows in the order of the day sheet.
#   - Deterministic (R13): the work is counted (Nestbolt --repeatable, a fixed budget a layout, a fixed number of tries).
#   - Solved once: the answer lies in the nest cache under the shapes, the counts, the sheet and the rules (D035 / D058), and the
#     worker processes solve the blocks of a day side by side.
import clroot as _CLR
import collections, copy, functools, glob, hashlib, json, os, pickle, sys
from dataclasses import replace

import shapely
from shapely.geometry import Polygon
from shapely import affinity

import nest_sparrow_adapter as nsa

_ENGINE = next((d for d in (os.environ.get('ATC_ENGINE'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'), os.path.join(_CLR.CL, '97_App', 'engine'))
                if d and os.path.isdir(os.path.join(d, 'nestlab'))), '')      # a plan folder holds copies of this folder's scripts only
if _ENGINE and _ENGINE not in sys.path: sys.path.append(_ENGINE)
from nestlab.place import close, EngineError, Need, Nestbolt, OutOfTime, Rectangles, strips       # noqa: E402
from nestlab.produce import arranged, Block, once_more, room, Search                                      # noqa: E402
from nestlab.produce.ways import laid                                        # noqa: E402
from nestlab.produce.strategy import ROWS, WORTH, Offer, pick                 # noqa: E402
from nestlab.rules import Margins, Placement, Profile, Shape, Sheet           # noqa: E402
# for a nest changed by hand (hand_nest.py, hand_ops.py, D255): it asks the lab through this door too
from nestlab.place import Job, run                                            # noqa: E402,F401
from nestlab.place.settle import _fall, _segments                             # noqa: E402,F401
from nestlab.place.strips import ROUND, curved                                # noqa: E402,F401
from nestlab.produce.rows import APART                                        # noqa: E402,F401
from nestlab.rules import Layout, LineRule, Piece, Turning, validate          # noqa: E402,F401


class RowsFailed(Exception):
    """the way in rows gave an error; ways: the others, which were laid. Nothing is kept in the cache."""
    def __init__(self, why, ways): super().__init__(why, ways); self.why, self.ways = why, ways


def rows_on():
    """the way in rows is one of the ways, and how often it looks at a block again, at most: free nesting 6 times (free_nest.py); a plan build
    twice (runner.PLAN_ROWS, D250): on the blocks of week 49 the passes after the first one found nothing better"""
    n = os.environ.get('NEST_ROWS', '').strip()
    return int(n) if n.isdigit() else 0


def first():
    """what a person puts first (free nesting): some of sheets, programs, clean, due in their order; empty: R12 as it stands"""
    return [x for x in os.environ.get('NEST_FIRST', '').split(',') if x]


def before(a, b):
    f = first(); return a in f and b in f and f.index(a) < f.index(b)


BESIDE_ROWS = 2.0                        # NR22 where the way in rows is on: the mixed layout and its kits are one way of many then, and more than half of
                                         # the time went to them. Week 49 came out the same with 30, 6 and 2: 544 sheets, 167 programs
BUDGET = 2.0                             # Nestbolt's work for one sheet; twice that for a whole layout


def lab_files():
    """the programs of the lab that a plan depends on (they stand in the build record too: run_thu.py)"""
    return sorted(f for d in ('geometry', 'place', 'produce', 'rules') for f in glob.glob(os.path.join(_ENGINE, 'nestlab', d, '**', '*.py'), recursive=True))


@functools.cache
def _code():
    """part of the cache key: another search, here or in the lab, is another file"""
    h = hashlib.sha256()
    for f in [os.path.abspath(__file__), *lab_files()]:
        with open(f, 'rb') as g: h.update(g.read())
    return h.hexdigest()[:16]


def type_of(r):
    """the part type of a block row, as nesting._gsig counts programs"""
    return (r.outline if isinstance(r.outline, str) else '', round(float(r.L), 1), round(float(r.W), 1))


def _polygon(outlines, r):
    pt = nsa._part(outlines.get(r.outline) if isinstance(r.outline, str) else None, r.L, r.W, 'x')
    holes = [h.exterior.coords for h in pt.holes] or [i.coords for i in pt.poly.interiors]
    g = Polygon(pt.poly.exterior, holes).buffer(0)
    return g if g.geom_type == 'Polygon' else Polygon(pt.poly.exterior)


def job(R, SW, SH, outlines, edge, gap, seed):
    """(cache file, plain data of the block for solve(), {name: [(rid, pieces)]})."""
    rows = collections.OrderedDict()
    for r in R.sort_values('rid').itertuples():
        if int(r.qty) > 0: rows.setdefault(type_of(r), []).append(r)
    shape = {t: _polygon(outlines, rs[0]) for t, rs in rows.items()}
    order = sorted(rows, key=lambda t: (-shape[t].area, t)); name = {t: f'T{k:03d}' for k, t in enumerate(order)}
    parts = [(name[t], shapely.to_wkb(shape[t]), sum(int(r.qty) for r in rows[t])) for t in order]
    data = dict(parts=parts, W=SW, H=SH, edge=float(edge), gap=float(gap), seed=int(seed), thk=float(R.thk.iloc[0]) if 'thk' in R.columns else 0.0,
                rows=0 if gap else rows_on(), worth=_worth(), clean_first=before('clean', 'programs'))                 # in rows the parts touch: a block with a gap is not laid so
    raw = json.dumps([_code(), BUDGET, nsa.nestbolt_version(), [(n, hashlib.sha256(g).hexdigest(), q) for n, g, q in parts], SW, SH, float(edge), float(gap), int(seed), _rules(), *((data['thk'], ROWS, data['rows']) if data['rows'] else ()), *((data['worth'], data['clean_first']) if first() else ())], default=str)
    path = os.path.join(nsa.CACHE, 'ways_' + hashlib.sha256(raw.encode()).hexdigest()[:24] + '.pkl')
    return path, data, {name[t]: [(int(r.rid), int(r.qty)) for r in rs] for t, rs in rows.items()}


def _worth():
    import nest_modes as NM
    return NM.worth()


_PROFILE = []


def _profile(edge=None, gap=None):
    """the fixed rules of a layout (NR01 to NR03), with the edge of this block (NR02 or NR23)"""
    if not _PROFILE: _PROFILE.append(Profile.from_rules(os.path.join(_CLR.CL, '10_TX_Library', 'nesting', 'tx_nest_rules.csv')))
    p = _PROFILE[0]
    return p if edge is None else replace(p, margins=Margins.all(edge), gap=gap)


def _rules(): return _profile().hash


def solve(path, d):
    """the ways of a block -> [(name, kit, [([(type name, x, y, angle)], runs)])], kept in the cache file"""
    if os.path.exists(path):
        with open(path, 'rb') as f: return pickle.load(f)
    import nest_hybrid as HY
    needs = [Need(Shape.of_polygon(n, shapely.from_wkb(g)), q) for n, g, q in d['parts']]
    b = Block(needs, Sheet(float(max(d['W'], d['H'])), float(min(d['W'], d['H']))), _profile(d['edge'], d['gap']), (Rectangles(), Nestbolt(HY.EXE)), Search(seed=d['seed'], budget=BUDGET))
    got = laid(b)
    if b.why: raise EngineError(b.why[0])                    # an engine that failed is no answer: nothing is kept, the block is laid as today and marked
    out = [(w.name, w.kit, [([(p.shape.name, p.at.x, p.at.y, p.at.angle) for p in g.report.layout.pieces], g.runs) for g in w.programs]) for w in got]
    if d.get('rows'):
        try: g = arranged(b, d['thk'], others=got, passes=d['rows'], worth=d.get('worth', WORTH), clean_first=d.get('clean_first', False))
        except Exception as e: raise RowsFailed(f'{type(e).__name__}: {str(e)[:60]}', out) from e
        if g: out.append((ROWS, 0, [([(p.shape.name, p.at.x, p.at.y, p.at.angle) for p in x.report.layout.pieces], x.runs) for x in g]))
    os.makedirs(nsa.CACHE, exist_ok=True); tmp = path + f'.{os.getpid()}.tmp'
    with open(tmp, 'wb') as f: pickle.dump(out, f)
    os.replace(tmp, path)
    return out


def _sheet(pieces, shapes, SW, SH, edge):
    """one sheet of the lab (long side = x) as a sheet of the plan (short side = x, no mirror), as nest_rows turns it; a piece's key =
    its type name until sheets() gives it a row"""
    b = nsa.to_bin([(n, affinity.translate(affinity.rotate(shapely.transform(shapes[n], Placement(x, y, a).motion), 90, origin=(0, 0)), SW, 0)) for n, x, y, a in pieces], SW, SH, edge)
    for p, (*_, a) in zip(b.placed, pieces):
        if abs((a + 45) % 90 - 45) > 1e-6: p.angle = round((a + 90) % 360, 6)          # a slanted part: the release check turns it back and finds the part's size
    return b


def sheets(way, d, rows):
    """the sheets of one way with every piece given to a row of the block. Raises when the plan's own check finds a fault."""
    shapes = {n: shapely.from_wkb(g) for n, g, _ in d['parts']}
    left = {n: [rid for rid, q in rs for _ in range(q)][::-1] for n, rs in rows.items()}
    out = []
    for pieces, runs in way[2]:
        one = _sheet(pieces, shapes, d['W'], d['H'], d['edge'])
        for _ in range(runs):
            b = copy.deepcopy(one)
            for p in b.placed: p.key = left[p.key].pop()
            out.append(b)
    bad = nsa.check(out, {rid: q for rs in rows.values() for rid, q in rs}, d['gap'], d['edge'])
    if bad: raise RuntimeError(f'check of the way {way[0]}: {bad[0]}')
    return out


def again(path, d):
    """one sheet's own pieces (job() of its rows with what lies on it) laid again whole, in rows -> [(type name, x, y, angle)] or None;
    kept in the cache file"""
    path = os.path.join(os.path.dirname(path), os.path.basename(path).replace('ways_', 'again_'))
    if os.path.exists(path):
        with open(path, 'rb') as f: return pickle.load(f)
    import nest_hybrid as HY
    b = Block([Need(Shape.of_polygon(n, shapely.from_wkb(g)), q) for n, g, q in d['parts']], Sheet(float(max(d['W'], d['H'])), float(min(d['W'], d['H']))),
              _profile(d['edge'], d['gap']), (Rectangles(), Nestbolt(HY.EXE)), Search(seed=d['seed'], budget=BUDGET))
    g = once_more(b, d['thk']); out = g and [(p.shape.name, p.at.x, p.at.y, p.at.angle) for p in g.report.layout.pieces]
    os.makedirs(nsa.CACHE, exist_ok=True); tmp = path + f'.{os.getpid()}.tmp'
    with open(tmp, 'wb') as f: pickle.dump(out, f)
    os.replace(tmp, path)
    return out


def beside(R, bins, small, SW, SH, outlines, edge):
    """what fits on the sheets of a block beside its own pieces: R = its rows, bins = its sheets, small = rows that wait for a smaller sheet
    -> {rid of small: pieces}. Every run of a program takes the same (nestlab.produce.room)"""
    import nest_hybrid as HY
    of, shape, rows = {}, {}, collections.OrderedDict()
    for frame, mine in ((R, True), (small, False)):
        for r in frame.sort_values('rid').itertuples():
            t = type_of(r); name = of.setdefault(t, f'T{len(of):03d}'); shape.setdefault(name, _polygon(outlines, r))
            if mine: of[int(r.rid)] = name
            elif int(r.qty) > 0: rows.setdefault(name, []).append([int(r.rid), int(r.qty)])
    runs = collections.Counter(tuple(sorted(collections.Counter(of[int(p.key)] for p in b.placed).items())) for b in bins)
    programs = [(n, dict(c)) for c, n in sorted(runs.items(), key=lambda x: (-x[1], x[0]))]
    more = room(shape, programs, {k: sum(q for _, q in v) for k, v in rows.items()}, Sheet(float(max(SW, SH)), float(min(SW, SH))), _profile(edge, 0.0),
                float(R.thk.iloc[0]), Nestbolt(HY.EXE))
    out = collections.Counter()
    for (n, _), m in zip(programs, more):
        for k, q in m.items():
            q *= n
            for row in rows[k]:
                take = min(q, row[1])
                if take: out[row[0]] += take; row[1] -= take; q -= take
    return dict(out)
