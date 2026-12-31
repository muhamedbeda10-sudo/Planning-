# A nest changed by hand (A044, D255): the person moves pieces on the sheets of a finished nesting; what is cut never changes.
#   - A finished nesting (nest_blocks.csv + nest_placements.csv) is read as a DOC for the screen: every shape once, every sheet with its
#     pieces as (shape, x, y, angle). The doc is kept beside the nesting; the screen sends back places only, never a shape or a count.
#   - `laid` makes the sheets of a block from places, `judge` is the one check of them: the plan's own (nest_sparrow_adapter.check), the
#     counts, the room round a piece, and the lab's validator for the rules of a common line. Nothing with a fault is written.
#   - A free nesting gets its new files at once (`save`). A plan's nesting is made again with the hand nests as an INPUT (`cover`, asked by
#     nesting.build through env HAND_NESTS): the same input gives the same plan, and the release check judges it like any other sheet.
#   - A kept hand nest may serve a later block (`reuse`): one more way of the block, chosen by R12 like the others.
# Frames. The plan: x = the short side, y = the long side. The screen: X = the long side to the right, Y = the short side downward, as
# nesting.draw. (x, y) -> (y, x) between them, on shapes and places alike: a turn by a is a turn by -a there, and nothing is mirrored.
#   python hand_nest.py doc <PLAN_OUT of a nesting> <doc.json>
#   python hand_nest.py check <job folder>         job.json {doc, blocks} -> answer.json (nothing else is written)
#   python hand_nest.py save <job folder>          the same, with {src, out}: a free nesting's files made again into out
#   python hand_nest.py do <job folder>            job.json {doc, block, sheets, ops, picture} -> answer.json: the draft after the ops (hand_ops)
#   python hand_nest.py lay <job folder>           job.json {doc, block, sheet, want, area, sheets} -> answer.json: pieces laid round what stands
import collections, copy, json, math, os, shutil, sys

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import MultiPolygon, Polygon, box

ENV = 'HAND_NESTS'
VERSION = 2                      # of the doc (core/hand_nest reads it). What is saved names a shape by its place in `parts`: a change here keeps their order
SINK = 0.05                      # mm: two pieces that a screen laid into each other by no more are brought apart (`_apart`); deeper is a fault
SAME_MM = 0.05                   # a placed shape is the doc's shape within this
CHANGED_MM = 0.3                 # a part whose outline today is farther than this from the hand nest's is another part
EDGE_TOL = 0.05                  # mm, as nest_sparrow_adapter.check
MAX_SHEETS, MAX_PIECES, MAX_RUNS = 400, 3000, 5000        # of one block
GAPS = 0.0, 100.0


def swap(cs): return [(y, x) for x, y in cs]


def _ring(cs): return [[round(float(y), 6), round(float(x), 6)] for x, y in list(cs)[:-1]][::-1]          # turned round, so the outline runs counter-clockwise in X, Y too


def flags(p): return p[4] if len(p) > 4 else {}


def _plan_poly(part):
    """the doc's shape as a polygon in the plan's frame"""
    return Polygon(swap(part['out']), [swap(h) for h in part['holes']])


def put(poly, piece):
    """a shape in the screen's frame at its place [shape, X, Y, angle, ...], in that frame"""
    _, X, Y, a = piece[:4]; a %= 360.0
    c, s = {0.0: (1, 0), 90.0: (0, 1), 180.0: (-1, 0), 270.0: (0, -1)}.get(a) or (math.cos(math.radians(a)), math.sin(math.radians(a)))
    return shapely.transform(poly, lambda q: np.column_stack([c * q[:, 0] - s * q[:, 1] + X, s * q[:, 0] + c * q[:, 1] + Y]))


def _set(b, pieces, was, circles, lies=None):
    """the pieces of a sheet laid by hand get their turn, and the round holes that a learned outline keeps beside its shape (nest_tidy.press does the
    same): was = the polygon each was put as, circles = its round holes as it lies unturned, both in the plan's frame. lies = the turn that each shape
    has against its drawing before it is put: the angle counts from the drawing (release check item 11 turns the piece back by it)"""
    for p, q, g, C, t in zip(b.placed, pieces, was, circles, lies or [0.0] * len(pieces)):
        a = (t - q[3]) % 360.0; p.angle = round(a, 6) if min(a % 90, 90 - a % 90) > 1e-3 else ''
        if not C: continue
        dx, dy = p.geom.bounds[0] - g.bounds[0], p.geom.bounds[1] - g.bounds[1]; at = [_put(shapely.Point(x, y), q) for x, y, _ in C]
        p.circles = p.geom, [(c.x + dx, c.y + dy, r) for c, (_, _, r) in zip(at, C)]


def _put(poly, piece):
    """the same for a shape in the plan's frame -> its polygon on the plan's sheet"""
    k, X, Y, a = piece[:4]
    return put(poly, (k, Y, X, -a))


# ------------------------------------------------------------------ the doc of a finished nesting
def read_blocks(out_dir, conf=None):
    """the blocks of a finished nesting (nest_dxf.from_outputs) with what the doc and a new set of files need beside it"""
    import pandas as pd
    import nest_dxf, parts_source
    conf = nest_dxf.geo_confidence(parts_source.file('geometry/' + nest_dxf.GEO_INDEX)) if conf is None else conf
    blocks = nest_dxf.from_outputs(out_dir, conf)
    NB = {r['block']: r for r in pd.read_csv(os.path.join(out_dir, 'nest_blocks.csv'), dtype=str, keep_default_na=False).to_dict('records')}
    PL = pd.read_csv(os.path.join(out_dir, 'nest_placements.csv'), dtype=str, keep_default_na=False)
    first = PL.drop_duplicates(['block', 'plan_row']).set_index(['block', 'plan_row'])
    prog = PL.drop_duplicates(['block', 'layout']).set_index(['block', 'layout']) if 'operator_program' in PL.columns else None
    for bk in blocks:
        rec = NB[bk['tab']]; bk['rec'] = rec; bk['edge'] = float(rec.get('edge_mm') or 0)
        R = bk['rows']; R['outline'] = [o if isinstance(o, str) else '' for o in R.outline]; row = lambda no: first.loc[(bk['tab'], str(no))]
        R['grp'] = [row(n).get('group', '') for n in R.no]; R['conf'] = [row(n).get('shape_confidence', '') for n in R.no]
        R['filler'] = [int(row(n).get('filler') or 0) for n in R.no]
        q = collections.Counter()
        for k, (b, n) in enumerate(bk['lay'], 1):
            b.m = bk['edge']; b.program = (prog.loc[(bk['tab'], str(k))]['operator_program'] or None) if prog is not None else None
            if not b.program: b.m = _own_edge([_geom(p) for p in b.placed], b.W, b.H, bk['edge'])
            for p in b.placed: q[int(p.key)] += n
        R['qty'] = [q[int(n)] for n in R.no]
    return blocks


def _own_edge(G, W, H, edge):
    """the edge a sheet of the nesting keeps: the block's, or the narrower one that nest_tidy.press left it (D251, NR23) where a piece lies nearer"""
    from nest_tidy import NARROWER
    B = [g.bounds for g in G]; d = min((min(b[0], b[1], W - b[2], H - b[3]) for b in B), default=edge) + EDGE_TOL
    return min(edge, next((m for m in (edge, *NARROWER) if m <= d), NARROWER[-1]))


def _low(bl):
    """the narrowest edge that a sheet of the block has: a hand sets none under it"""
    return min([bl['edge'], *(s.get('edge', bl['edge']) for s in bl['sheets'])])


def _edge_of(bl, s):
    """the edge a sheet is kept with: the nesting's own where its pieces lie as the nesting laid them (a draft from before D255's repair says the block's)"""
    return min([s['edge'], *(t['edge'] for t in bl['sheets'] if 'edge' in t and _same_places(t['pieces'], s['pieces']))])


def _apart_of(poly, thk):
    """mm that a round part keeps free on each side (the lab's APART), 0 for any other"""
    from nest_ways import APART, ROUND, curved                    # the door to the lab
    return min(APART[2], max(APART[1], APART[0] * thk)) if curved(poly) > ROUND else 0.0


def _shape_of(p, row, O):
    """(polygon as cut, circles) of a placed piece on its sheet (nest_dxf.piece: the drawing, or what the nest placed)"""
    import nest_dxf
    x = nest_dxf.piece(p, row, O)
    return x['poly'], x['circles'], x['exact']


def doc_of(out_dir, O):
    """-> the doc: {v, blocks: [{tab, i, day, machine, material, thk, size, W, H, edge, parts: [shape], rows: [row], sheets: [sheet]}]}.
    A row here = one TYPE of piece, named by the first plan row that asks for it (`of` = all of them): the same shape for two orders is one piece to a
    hand, and sheets that differ in nothing else are one program. A shape = a type's piece as cut, in the screen's frame, its box's corner at 0, 0; a
    type that was laid in two shapes has two. A sheet's `lay` = the nesting's own layouts it stands for."""
    import nest_dxf
    out = []
    for bk in read_blocks(out_dir):
        RW = bk['rows'].set_index('no'); parts, rows, sheets = [], [], []; of = collections.defaultdict(list)
        first, by = {}, {}                                                       # a type's first row; the type of a row
        for r in bk['rows'].sort_values('no').itertuples():
            t = (*_type(r.outline, r.L, r.W), str(getattr(r, 'geo_conf', None) or '')); no = int(r.no); one = dict(no=no, model=r.model, assy=r.assy, part=r.part, qty=int(r.qty))
            if t not in first:
                first[t] = no; rows.append(dict(no=no, part=r.part, L=float(r.L), W=float(r.W), qty=0, outline=r.outline or '', group=r.grp, of=[]))
            by[no] = first[t]; x = next(x for x in rows if x['no'] == first[t]); x['of'].append(one); x['qty'] += one['qty']

        def shape(no, g, circ, exact):
            """(index of the shape, angle, dx, dy) of polygon g of row no: one that is there, turned and moved, else a new one"""
            for k in of[no]:
                P = parts[k]['_poly']; best = None
                if len(P.interiors) != len(g.interiors): continue
                for th in (0.0, 90.0, 180.0, 270.0, None):
                    if th is None: th, dx, dy, d = nest_dxf._register(P, g)
                    else:
                        R = affinity.rotate(P, th, origin=(0, 0)); b, c = R.bounds, g.bounds
                        if abs((b[2] - b[0]) - (c[2] - c[0])) > 0.2 or abs((b[3] - b[1]) - (c[3] - c[1])) > 0.2: continue
                        dx, dy = (c[0] + c[2] - b[0] - b[2]) / 2, (c[1] + c[3] - b[1] - b[3]) / 2; d = affinity.translate(R, dx, dy).hausdorff_distance(g)
                    if d <= SAME_MM and _circles_fit(parts[k]['_circ'], circ, th, dx, dy) and (best is None or d < best[3] - 1e-9): best = (th, dx, dy, d)
                    if best and best[3] < 1e-4: break
                if best: return (k, *best[:3])
            x0, y0 = g.bounds[:2]; P = shapely.orient_polygons(affinity.translate(g, -x0, -y0)); thk = float(bk['thk'])
            sw = Polygon(swap(P.exterior.coords), [swap(h.coords) for h in P.interiors]); lab = shapely.maximum_inscribed_circle(sw, tolerance=1.0); c = lab.coords[0]
            ap = _apart_of(P, thk)
            parts.append(dict(no=no, out=_ring(P.exterior.coords), holes=[_ring(h.coords) for h in P.interiors], circles=[[round(cy - y0, 4), round(cx - x0, 4), round(r, 4)] for cx, cy, r in circ],
                              area=round(P.area, 1), apart=ap, exact=bool(exact), label=[round(c[0], 1), round(c[1], 1), round(lab.length, 1)], _poly=P, _circ=[(cx - x0, cy - y0, r) for cx, cy, r in circ]))
            of[no].append(len(parts) - 1)
            return len(parts) - 1, 0.0, x0, y0
        seen = {}
        for i, (b, n) in enumerate(bk['lay']):
            pcs = []
            for p in b.placed:
                k, th, dx, dy = shape(by[int(p.key)], *_shape_of(p, RW.loc[int(p.key)], O))
                pcs.append([k, round(dy, 6), round(dx, 6), round(-th % 360.0, 9)])
            pcs.sort(key=lambda q: (q[0], round(q[1], 2), round(q[2], 2), q[3])); key = (b.program, tuple((q[0], round(q[1], 2), round(q[2], 2), round(q[3], 2)) for q in pcs))
            if key in seen: seen[key]['runs'] += int(n); seen[key]['lay'].append(i); continue
            seen[key] = dict(runs=int(n), pieces=pcs, lay=[i], **({'program': b.program} if b.program else {}), **({'edge': b.m} if b.m < bk['edge'] else {})); sheets.append(seen[key])
        bl = dict(tab=bk['tab'], i=bk['i'], day=bk['day'], machine=bk['machine'], material=bk['mat'], thk=float(bk['thk']), size=bk['size'], W=bk['H'], H=bk['W'], edge=bk['edge'], rows=rows,
                  parts=[{a: v for a, v in p.items() if a[0] != '_'} for p in parts], sheets=sheets)
        if _low(bl) < bl['edge']: bl['low'] = _low(bl)
        _room(bl); out.append(bl)
    return dict(v=VERSION, blocks=out)


def _circles_fit(A, B, th, dx, dy):
    if len(A) != len(B): return False
    if not A: return True
    c, s = math.cos(math.radians(th)), math.sin(math.radians(th))
    a = np.array([(c * x - s * y + dx, s * x + c * y + dy, r) for x, y, r in A]); b = np.array(B)
    return bool((np.abs(a[:, None] - b[None]).max(axis=2).min(axis=1) < 0.2).all())


def _room(bl):
    """a round part keeps its room only where the nesting itself kept it"""
    if not any(p['apart'] for p in bl['parts']): return
    P = [_plan_poly(p) for p in bl['parts']]
    for s in bl['sheets']:
        G = [_put(P[q[0]], q) for q in s['pieces']]; ap = [bl['parts'][q[0]]['apart'] for q in s['pieces']]
        for i, j in _near(G, 2 * max(ap)):
            if ap[i] + ap[j] and G[i].distance(G[j]) < ap[i] + ap[j] - 0.1 and not _hosted(G[i], G[j]):
                for q in (s['pieces'][i], s['pieces'][j]): bl['parts'][q[0]]['apart'] = 0.0


def room(s, p, q, bl, hosted=False):
    """mm that pieces p and q of sheet s keep between them: 0 = one cut for both. The sheet's gap, the room of a piece set apart, a round part's own"""
    f, g = (x[4] if len(x) > 4 else {} for x in (p, q))
    r = 0.0 if f.get('set') and f.get('set') == g.get('set') else max(s['gap'], s['sep'] if f.get('apart') or g.get('apart') else 0.0)
    return max(r, 0.0 if hosted else bl['parts'][p[0]]['apart'] + bl['parts'][q[0]]['apart'])


def _hosted(a, b): return bool(a.interiors and Polygon(a.exterior).contains(b) or b.interiors and Polygon(b.exterior).contains(a))


def _near(G, d):
    if len(G) < 2: return []
    i, j = shapely.STRtree(G).query(G, predicate='dwithin', distance=max(d, 0.001))
    return sorted((int(a), int(b)) for a, b in zip(i, j) if a < b)


# ------------------------------------------------------------------ places -> sheets
class Fault(ValueError):
    """what came is not a layout of this block at all"""


def _num(v, lo, hi, what):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi: raise Fault(f'{what}: {v!r} is not a number from {lo:g} to {hi:g}')
    return float(v)


def clean(bl, sheets, draft=False):
    """the sheets of a block as they are kept: only what is known, each value in its bounds. draft: a sheet still empty stays"""
    if not isinstance(sheets, list) or not 1 <= len(sheets) <= MAX_SHEETS: raise Fault(f"{bl['tab']}: 1 to {MAX_SHEETS} programs")
    out, count = [], 0
    for s in sheets:
        if not isinstance(s, dict) or not isinstance(s.get('pieces'), list): raise Fault(f"{bl['tab']}: a program without pieces")
        runs = _num(s.get('runs'), 1, MAX_RUNS, 'how often a program is cut')
        if runs != int(runs): raise Fault('how often a program is cut must be a whole number')
        x = dict(runs=int(runs), gap=_num(s.get('gap') or 0, *GAPS, 'room between pieces'), sep=_num(s.get('sep', 5), *GAPS, 'room round a piece'),
                 edge=_num(s.get('edge', bl['edge']), _low(bl), 100.0, 'room at the edge'), least=_num(s.get('least') or 0, 0, 5000, 'the shortest shared cut'),
                 most=int(_num(s.get('most') or 0, 0, 100, 'pieces on one cut')))
        if x['most'] == 1: raise Fault('pieces on one cut: 2 or more, or 0 for any number')
        if s.get('program'): x['program'] = str(s['program'])[:80]
        pcs = []
        for p in s['pieces']:
            if not isinstance(p, list) or not 4 <= len(p) <= 5: raise Fault('a piece is not [shape, x, y, angle]')
            k = p[0]
            if isinstance(k, bool) or not isinstance(k, int) or not 0 <= k < len(bl['parts']): raise Fault(f'there is no shape {k!r}')
            f = p[4] if len(p) > 4 and isinstance(p[4], dict) else {}
            keep = {a: 1 for a in ('apart', 'lock') if f.get(a)}
            for a in ('set', 'group', 'id'):                        # one cut whatever the sheet's gap, moved together, the piece's name in the draft
                if f.get(a): keep[a] = int(_num(f[a], 1, 1e9, a))
            pcs.append([k, _num(p[1], -10000, 10000, 'x'), _num(p[2], -10000, 10000, 'y'), _num(p[3], -36000, 36000, 'angle') % 360.0, *([keep] if keep else [])])
        count += len(pcs)
        if pcs or draft: out.append(dict(x, pieces=pcs, **({} if pcs else {'new': 1})))
    if count > MAX_PIECES: raise Fault(f"{bl['tab']}: more than {MAX_PIECES} pieces")
    return out


def _program(bl, s):
    """the operator program this sheet still is a sheet of (NR40: its pieces may enter each other by the hairline)"""
    return s.get('program') if s.get('program') and any(o.get('program') == s['program'] for o in bl['sheets']) else None


def _plain(s):
    """no rule of a person's own on this sheet: it is the nesting's as it was"""
    return not (s['gap'] or s['least'] or s['most'] or any({'apart', 'set'} & set(flags(p)) for p in s['pieces']))


def _same_places(a, b): return len(a) == len(b) and all(x[0] == y[0] and abs(x[1] - y[1]) < 1e-5 and abs(x[2] - y[2]) < 1e-5 and abs((x[3] - y[3] + 180) % 360 - 180) < 1e-6 for x, y in zip(a, b))


def _apart(G, W, H, edge, hair, still=()):
    """two pieces that lie in each other by a hair (the screen counts in hundredths) are brought apart, a hair each; nothing moves farther than
    SINK in all, and a true overlap stays for the judge. G: polygons on the plan's sheet"""
    import nest_sparrow as NS
    G = list(G); moved = np.zeros((len(G), 2)); core = lambda g: g.buffer(-hair, join_style='mitre') if hair else g
    pairs = _near(G, 0.2)
    for _ in range(60):
        bad = [(i, j) for i, j in pairs if G[i].intersects(G[j]) and G[i].intersection(G[j]).area > 0.002 and not (hair and not NS.clash(core(G[i]), core(G[j]), 0.0))]
        if not bad: break
        go = np.zeros_like(moved); n = np.zeros(len(G))
        for i, j in bad:
            x = G[i].intersection(G[j]); q = shapely.get_coordinates(shapely.minimum_rotated_rectangle(x))
            if len(q) < 4: continue
            a, b = q[1] - q[0], q[2] - q[1]; la, lb = np.hypot(*a), np.hypot(*b)
            deep, along = (la, b / (lb or 1)) if la < lb else (lb, a / (la or 1))
            if deep > SINK: continue
            v = np.array([-along[1], along[0]])
            ci, cj, cx = (np.array(g.representative_point().coords[0]) for g in (G[i], G[j], x))
            side = np.dot(ci - cx, v) - np.dot(cj - cx, v)
            if _hosted(G[i], G[j]):                                # in a window: away from the wall it stands in
                inner, outer = (i, j) if G[i].area < G[j].area else (j, i); s = np.sign(np.dot(np.array(G[inner].centroid.coords[0]) - cx, v)) or 1.0
                go[inner] += s * v * (deep + 2e-5); n[inner] += 1; continue
            s = np.sign(side) or 1.0; share = 0.0 if i in still else 1.0 if j in still else 0.5
            go[i] += s * v * (deep + 2e-5) * share; go[j] -= s * v * (deep + 2e-5) * (1 - share); n[i] += share > 0; n[j] += share < 1
        if not go.any(): break
        for k in np.flatnonzero(np.abs(go).sum(axis=1)):
            d = go[k] / max(n[k], 1); b = G[k].bounds; e = edge - EDGE_TOL / 2
            d = np.array([min(max(d[0], min(0.0, e - b[0])), max(0.0, W - e - b[2])), min(max(d[1], min(0.0, e - b[1])), max(0.0, H - e - b[3]))])
            if np.hypot(*(moved[k] + d)) > 2 * SINK: continue
            G[k] = affinity.translate(G[k], *d); moved[k] += d
    return G


def laid(bl, sheets, base=None):
    """clean sheets of block bl -> for each its layouts [(sheet of the plan (SBin), runs)], each piece's key = a plan row. base: the nesting's own block
    (read_blocks): a sheet that nobody touched stays that very sheet, orders and all; the rest takes the rows' other pieces, the first row first."""
    import nest_patterns as NP
    import nest_sparrow_adapter as nsa
    P = [_plan_poly(p) for p in bl['parts']]; SW, SH = int(bl['H']), int(bl['W']); out = [None] * len(sheets); free = set(range(len(bl['sheets'])))
    pool = {r['no']: collections.deque([o['no'], o['qty']] for o in r['of']) for r in bl['rows']} if all('of' in r for r in bl['rows']) else {r['no']: collections.deque([[r['no'], r['qty']]]) for r in bl['rows']}

    def take(no):
        q = pool[no]
        while q and not q[0][1]: q.popleft()
        if not q: return no                                            # more than are asked for: the judge says so
        q[0][1] -= 1
        return q[0][0]
    for i, s in enumerate(sheets) if base is not None else ():
        k = next((k for k in sorted(free) if _plain(s) and bl['sheets'][k]['runs'] == s['runs'] and _same_places(bl['sheets'][k]['pieces'], s['pieces']) and s['edge'] <= bl['edge'] + 1e-9), None)
        if k is None: continue
        free.discard(k); out[i] = [(copy.deepcopy(base['lay'][j][0]), base['lay'][j][1]) for j in bl['sheets'][k]['lay']]
        used = collections.Counter()
        for b, n in out[i]:
            for p in b.placed: used[int(p.key)] += n
        for q in pool.values():
            for o in q: o[1] = max(0, o[1] - used.pop(o[0], 0))
    for i, s in enumerate(sheets):
        if out[i] is not None: continue
        own = _program(bl, s); hair = NP.HAIRLINE_MM if own else 0.0; nos = [bl['parts'][q[0]]['no'] for q in s['pieces']]
        was = [_put(P[q[0]], q) for q in s['pieces']]; G = _apart(was, SW, SH, s['edge'], hair, {k for k, q in enumerate(s['pieces']) if flags(q).get('lock')})
        one = nsa.to_bin(list(zip(nos, G)), SW, SH, min(s['edge'], bl['edge'])); one.hand = True; out[i] = []; last = None
        _set(one, s['pieces'], was, [[(x, y, r) for y, x, r in bl['parts'][q[0]]['circles']] for q in s['pieces']])
        if own: one.program, one.program_n, one.hairline = own, 0, hair
        for _ in range(s['runs']):
            keys = [take(no) for no in nos]
            if keys == last: out[i][-1] = (out[i][-1][0], out[i][-1][1] + 1); continue
            b = copy.deepcopy(one); last = keys; out[i].append((b, 1))
            for p, k in zip(b.placed, keys): p.key = k
    return out


# ------------------------------------------------------------------ the one check
def judge(bl, sheets, bins):
    """(faults, warnings) of a block's sheets: [{sheet (its place in the list), pieces (places on it), code, text}]. A fault is never saved."""
    import nest_dxf, nest_lines, nest_ways
    import nest_sparrow_adapter as nsa
    faults, warns = [], []; row = {r['no']: r for r in bl['rows']}
    add = lambda to, k, pcs, code, text: to.append(dict(block=bl['tab'], sheet=k, pieces=sorted(int(i) for i in pcs), code=code, text=text))
    got = collections.Counter()
    for s in sheets:
        for q in s['pieces']: got[bl['parts'][q[0]]['no']] += s['runs']
    for no, r in row.items():
        d = got[no] - r['qty']
        if d: add(faults, None, (), 'count', f"#{no} {r['part']}: {abs(d)} piece{'s' if abs(d) > 1 else ''} {'too many' if d > 0 else 'not on a sheet'}")
    for k, (lays, s) in enumerate(zip(bins, sheets)):
        b = lays[0][0]
        G = [_geom(p) for p in b.placed]; t = getattr(b, 'hairline', 0) or 0; e = s['edge']
        inner = box(e - EDGE_TOL - t, e - EDGE_TOL - t, b.W - e + EDGE_TOL + t, b.H - e + EDGE_TOL + t); own = not getattr(b, 'hand', False)
        for i, g in enumerate(G):
            if not inner.contains(g) and not own: add(faults, k, (i,), 'edge', f'#{b.placed[i].key} is nearer than {e:g} mm to the edge of the sheet')
        import nest_sparrow as NS
        core = lambda g: g.buffer(-t, join_style='mitre') if t else g
        for i, j in _near(G, max(s['gap'], s['sep'], 2 * max((p['apart'] for p in bl['parts']), default=0))):
            if NS.clash(G[i], G[j], 0.0) and (not t or NS.clash(core(G[i]), core(G[j]), 0.0)):
                add(faults, k, (i, j), 'overlap', f'#{b.placed[i].key} and #{b.placed[j].key} lie on each other'); continue
            if own: continue
            r = room(s, s['pieces'][i], s['pieces'][j], bl, _hosted(G[i], G[j]))
            if r and (d := G[i].distance(G[j])) < r - 0.1: add(faults, k, (i, j), 'room', f'#{b.placed[i].key} and #{b.placed[j].key} are {d:.1f} mm apart, {r:g} are asked for')
        if own: continue
        if s['least'] or s['most']:
            for v in _line_faults(G, b, s): add(faults, k, *v)
        if not any(f['sheet'] == k for f in faults):
            by = collections.defaultdict(list)
            for length, near, wide, _, i, j in nest_ways.strips(G):
                if wide > nest_lines.SHARED_MM: by[(i, j)].append((length, wide))
            for (i, j), v in sorted(by.items()):
                add(warns, k, (i, j), 'near', f"#{b.placed[i].key} and #{b.placed[j].key}: two cuts {max(w for _, w in v):.1f} mm apart over {sum(l for l, _ in v):.0f} mm")
    if not faults:                                                    # the plan's own check has the last word
        bad = nsa.check([b for lays in bins for b, n in lays for _ in range(n)], {o['no']: o['qty'] for r in row.values() for o in r.get('of') or [r]}, 0.0)               # each sheet by its own edge
        for x in bad[:20]: add(faults, None, (), 'check', x)
    return faults, warns


def _line_faults(G, b, s):
    """a common line shorter than asked for, or with more pieces on it (the lab's validator, R6)"""
    import nest_ways                                              # the door to the lab
    from nest_ways import Layout, LineRule, Margins, Piece, Placement, Profile, Shape, Sheet, Turning, validate
    from dataclasses import replace
    pr = replace(nest_ways._profile(0.0, 0.0), margins=Margins.all(0.0), turning=Turning(step=0), lines=LineRule(True, s['least'], s['most'] or None, True))
    r = validate(Layout(Sheet(float(b.W), float(b.H)), [Piece(str(i), Shape.of_polygon(str(i), g), Placement(0.0, 0.0)) for i, g in enumerate(G)]), pr)
    for v in r.violations:
        if v.code == 'short_line': yield v.pieces, 'short', f"#{' and #'.join(str(b.placed[i].key) for i in v.pieces)} share a cut of {v.size:.0f} mm, shorter than {v.limit:g}"
        elif v.code == 'crowded_line': yield v.pieces, 'crowded', f'{v.size:g} pieces on one cut, {v.limit:g} are allowed'


def figures(bl, sheets, bins, metres=None):
    """sheets, programs, use, metres to cut (a line two pieces share once) and pierces of a block; metres: a list that takes those of each program"""
    import nest_modes as NM
    n = used = mm = pierces = 0; circ = {}
    for p in bl['parts']: c = (len(p['circles']), sum(2 * math.pi * r for *_, r in p['circles'])); circ[p['no']] = max(circ.get(p['no'], (0, 0.0)), c)
    for lays, s in zip(bins, sheets):
        b, r = lays[0][0], s['runs']; m = NM.cut_metrics([[_geom(p) for p in b.placed]]); nos = [bl['parts'][q[0]]['no'] for q in s['pieces']]
        n += r; used += r * sum(bl['parts'][q[0]]['area'] for q in s['pieces']); mm += r * (m['net_mm'] + sum(circ[no][1] for no in nos)); pierces += r * (m['pierces'] + sum(circ[no][0] for no in nos))
        if metres is not None: metres.append(round((m['net_mm'] + sum(circ[no][1] for no in nos)) / 1000, 1))
    return dict(sheets=n, programs=len(sheets), use_pct=round(100 * used / max(n * bl['W'] * bl['H'], 1), 1), cut_m=round(mm / 1000, 1), pierces=pierces)


def _geom(p):
    g = getattr(p, 'geom', None)
    return g if g is not None else box(p.x, p.y, p.x + p.w, p.y + p.h)


def _doc(path):
    with open(path, encoding='utf-8') as f: return json.load(f)


def check(job):
    """job {doc, blocks: {tab: [sheet]}} -> (answer, {tab: (clean sheets, bins)})"""
    D = {b['tab']: b for b in _doc(job['doc'])['blocks']}; faults, warns, figs, made = [], [], {}, {}
    if not isinstance(job.get('blocks'), dict): raise Fault('no blocks')
    base = {b['tab']: b for b in read_blocks(job['src'])} if job.get('src') else {}
    for tab, sheets in job['blocks'].items():
        if tab not in D: raise Fault(f'there is no block {tab!r} in this nesting')
        s = clean(D[tab], sheets); bins = laid(D[tab], s, base.get(tab)); f, w = judge(D[tab], s, bins); faults += f; warns += w; made[tab] = (s, bins)
        o = clean(D[tab], D[tab]['sheets']); figs[tab] = dict(figures(D[tab], s, laid(D[tab], s)), before=figures(D[tab], o, laid(D[tab], o)))          # both by the drawings' own outlines, as the page counts them
    return dict(ok=not faults, faults=faults, warnings=warns, figures=figs, blocks={t: s for t, (s, _) in made.items()}, inputs=[entry(D[t], s) for t, (s, _) in made.items()] if not faults else []), made


# ------------------------------------------------------------------ a free nesting's files, made again
def save(job):
    """check, then every file of a free nesting (nest_blocks.csv, nest_placements.csv, drawings, DXF, result.json) into job['out']"""
    import pandas as pd
    import free_nest, nest_dxf, nest_wishes, nesting
    ans, made = check(job)
    if not ans['ok']: return ans
    src, out = job['src'], job['out']; os.makedirs(os.path.join(out, 'nest_img'), exist_ok=True)
    with open(os.path.join(src, 'result.json'), encoding='utf-8') as f: R = json.load(f)
    blocks = read_blocks(src); O = nesting.outlines(); rec = []
    for bk in blocks:
        s = made.get(bk['tab'])
        if s: bk['lay'] = [x for lays in s[1] for x in lays]
        bk['bins'] = [b for b, n in bk['lay'] for _ in range(n)]; f = ans['figures'].get(bk['tab'])
        low = [k for k, (b, _) in enumerate(bk['lay'], 1) if b.util() < nesting.LOW_USE]; bk['low_use'] = low
        nest_wishes.colour(bk, R.get('orders') or [], {int(p['no']): p.get('order') for b in R['blocks'] if b['block'] == bk['tab'] for p in b['parts']})
        for k, (b, n) in enumerate(bk['lay'], 1): nesting.draw(bk, k, b, n, os.path.join(out, free_nest._png(bk, k)), O, bk['day'])
        util = sum(b.used() for b in bk['bins']) / max(len(bk['bins']) * bk['W'] * bk['H'], 1); bk['util'] = util
        rec.append(dict(bk['rec'], **(dict(nest_layout='hand', nest_choice='changed by hand') if s else {}), drawing_sheets=len(bk['bins']), layouts=len(bk['lay']), drawing_util_pct=round(util * 100),
                        **({'programs': len(bk['lay'])} if s else {}), programs_cut=len(set(map(nesting._gsig(bk['rows']), bk['bins']))), remnant_layouts=';'.join(map(str, low))))
    pd.DataFrame(rec).to_csv(os.path.join(out, 'nest_blocks.csv'), index=False, lineterminator='\n')
    nesting.placements(blocks).to_csv(os.path.join(out, 'nest_placements.csv'), index=False, lineterminator='\n')
    dxf, dd = {}, os.path.join(out, 'nest_dxf')
    try:
        for r in [] if job.get('draft') else nest_dxf.write_all(blocks, dd, O, {bk['day']: bk['day'] for bk in blocks}): dxf[(r['block'], int(r['layout']))] = r
    except Exception as e: nest_dxf.write_error(dd, nest_dxf.failed(e))
    new = {bk['tab']: bk for bk in blocks}
    for b in R['blocks']:
        bk = new[b['block']]
        b.update(sheets=len(bk['bins']), util_pct=round(bk['util'] * 100, 1), programs=len(set(map(nesting._gsig(bk['rows']), bk['bins']))), layouts=free_nest.layouts_of(bk, dxf))
        if b['block'] in made:
            b.update(hand=True, way='hand', way_programs=len(bk['lay']), choice='changed by hand')
            for l, n in zip(b['layouts'], [n for n, lays in enumerate(made[b['block']][1], 1) for _ in lays]): l['program'] = n          # the drawing's sheet in the saved nest
        for f in {l['image'] for x in b.get('others') or [] for l in x['layouts']}:          # the ways not taken keep their drawings
            p, q = os.path.join(src, f), os.path.join(out, f)
            if os.path.exists(p) and not os.path.exists(q): os.makedirs(os.path.dirname(q), exist_ok=True); shutil.copyfile(p, q)
    R['dxf_error'] = free_nest._read(os.path.join(dd, 'ERROR.txt'))
    R['totals'].update(sheets=sum(b['sheets'] for b in R['blocks']), layouts=sum(b.get('programs', len(b['layouts'])) for b in R['blocks']), **free_nest.figures(blocks, O))
    for x in R.get('stock') or []: x['used'] = sum(b['sheets'] for b in R['blocks'] if (b['material'], round(float(b['thk']), 3), b['size']) == (x['mat'], round(float(x['thk']), 3), x['sheet']))          # a hand may have put a sheet more (D261)
    tmp = os.path.join(out, 'result.json.tmp')
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f: json.dump(R, f, indent=1, default=str)
    os.replace(tmp, os.path.join(out, 'result.json'))
    ans['totals'] = R['totals']; ans['dxf_error'] = R['dxf_error']
    return ans


# ------------------------------------------------------------------ pieces laid round what stands
def lay(job):
    """job {doc, block, sheet, want: {shape: n}, area: [x0, y0, x1, y1] of the screen or null, sheets: how many new empty sheets may be used}
    -> {sheets: [[piece]], left: {shape: n}}: the first list = the pieces laid on `sheet` round what stands there, the next ones = new sheets.
    The lab's engines, whose sheets its validator has judged; the pieces that stand are places no piece may use."""
    import nest_hybrid as HY, nest_ways
    from nest_ways import EngineError, Job, Need, Nestbolt, Rectangles, Shape, Sheet, Turning, run
    from dataclasses import replace
    bl = job.get('D') or next((b for b in _doc(job['doc'])['blocks'] if b['tab'] == job['block']), None)
    if bl is None: raise Fault('there is no such block')
    s = dict(job['sheet']); stands = clean(bl, [dict(s, runs=1)])[0]['pieces'] if s.get('pieces') else []; s = dict(clean(bl, [dict(s, runs=1, pieces=[[0, 0, 0, 0]])])[0], pieces=stands)
    want = {int(k): int(_num(n, 1, MAX_PIECES, 'pieces')) for k, n in (job.get('want') or {}).items()}
    if not want or any(not 0 <= k < len(bl['parts']) for k in want): raise Fault('no piece to lay')
    L, H, out, gap = float(bl['W']), float(bl['H']), [], s['gap']
    # the lab counts y upward: the screen's sheet turned over its long side would mirror, so its frame is turned half a turn's way: (X, Y) -> (X, H - Y) on
    # shapes and places alike is a mirror of both, which the polygons take back here
    poly = {k: Polygon([(x, -y) for x, y in bl['parts'][k]['out']], [[(x, -y) for x, y in h] for h in bl['parts'][k]['holes']]) for k in set(want) | {p[0] for p in stands}}

    def at(p, big=0.0):
        g = shapely.transform(poly[p[0]], lambda q: q); g = affinity.translate(affinity.rotate(g, -p[3], origin=(0, 0)), p[1], H - p[2])
        return shapely.make_valid(g.buffer(big, join_style='mitre')) if big else g
    grown = {k: (lambda g, a: Polygon(shapely.orient_polygons(g.buffer(a, quad_segs=8)).exterior, g.interiors) if a else g)(poly[k], bl['parts'][k]['apart']) for k in want}
    angles = Turning(angles=(0.0, 90.0, 180.0, 270.0)); prof = replace(nest_ways._profile(max(s['edge'], 0.0), gap), turning=angles)
    left = dict(want)
    more = max(0, min(int(job.get('sheets') or 0), 50))
    for no in range(1 + more):
        if not any(left.values()) or len(out) > more: break
        zones = []
        if no == 0:
            for p in stands:
                a = bl['parts'][p[0]]['apart']; g = at(p, max(a, 0.0))
                zones += [q for q in shapely.get_parts(g) if q.geom_type == 'Polygon']
            if job.get('area'):
                x0, y0, x1, y1 = [_num(v, -1e4, 1e4, 'the area') for v in job['area']]
                rest = box(0, 0, L, H).difference(box(min(x0, x1), H - max(y0, y1), max(x0, x1), H - min(y0, y1)))
                zones += [q for q in shapely.get_parts(rest) if q.geom_type == 'Polygon' and q.area > 1]
        needs = [Need(Shape.of_polygon(f'S{k}', grown[k]), n) for k, n in sorted(left.items()) if n]
        ask = Job(Sheet(L, H, tuple(zones)), needs, prof, sheets=1); best = None
        for e in (Rectangles(), Nestbolt(HY.EXE)):
            try: r = run(ask, e, 1, 4.0)
            except EngineError: continue
            if not r.valid or not r.reports: continue
            pcs = r.reports[0].layout.pieces; end = max(p.polygon.bounds[2] for p in pcs)
            v = (-sum(poly[int(p.shape.name[1:])].area for p in pcs), end)
            if best is None or v < best[0]: best = (v, pcs)
        if best is None: break
        got = [[int(p.shape.name[1:]), p.at.x, H - p.at.y, -p.at.angle % 360.0] for p in best[1]]
        again = max(1, min([left[k] // c for k, c in collections.Counter(g[0] for g in got).items()] + [more + 1 - len(out)])) if no else 1      # a new sheet is cut again while there are pieces for it: no program more
        for g in got: left[g[0]] -= again
        out += [copy.deepcopy(got) for _ in range(again)]
    return dict(ok=True, sheets=out, left={str(k): n for k, n in left.items() if n})


# ------------------------------------------------------------------ the draft worked on by calls
def do(job):
    """job {doc, block, sheets, ops: [op] or none, whole: all of them or none, only: [program], picture: [program, path]} -> the draft after the ops (hand_ops) and what a caller needs to go on"""
    import hand_ops
    bl = next((b for b in _doc(job['doc'])['blocks'] if b['tab'] == job['block']), None)
    if bl is None: raise Fault('there is no such block')
    said = []; sheets = clean(bl, job['sheets'], draft=True)
    if job.get('ops'): B, said = hand_ops.run(bl, sheets, job['ops'], job.get('whole'))
    else: B = hand_ops.Board(bl, sheets)
    full = clean(bl, B.S, draft=True); part = {r['no']: r['part'] for r in bl['rows']}; off = {no: n for no, n in B.tray().items() if n}
    if job.get('picture'): picture(bl, full, *job['picture'], said=said)
    some = [s for s in full if s['pieces']]; cut = []; bins = laid(bl, some); f = figures(bl, some, bins, cut) if some else {}; view = B.view(job.get('only')); at = iter(zip(cut, bins, some))
    for x in view:
        x['cut_m'] = 0
        if not x['count']: continue
        x['cut_m'], lays, s = next(at)
        if not x['fault'] and (s['least'] or s['most']) and (v := next(_line_faults([_geom(p) for p in lays[0][0].placed], lays[0][0], s), None)): x['fault'] = v[2]; x['wrong'] = [flags(s['pieces'][int(i)])['id'] for i in v[0]]
    if job.get('before'): o = clean(bl, bl['sheets']); f['before'] = figures(bl, o, laid(bl, o))
    return dict(ok=all(x['ok'] for x in said), said=said, sheets=full, programs=view, off=[dict(no=no, part=part[no], pieces=n) for no, n in off.items()], figures=f)


def picture(bl, sheets, n, path, said=()):
    """program n as a caller sees it: every piece with its name (the id an op takes), red where it is wrong"""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import hand_ops
    from matplotlib.patches import PathPatch
    from matplotlib.path import Path
    if not 1 <= n <= len(sheets): raise Fault(f'there is no program {n}: they are 1 to {len(sheets)}')
    B = hand_ops.Board(bl, sheets); s = B.S[n - 1]; L, H = bl['W'], bl['H']; bad = B.fault(n - 1) if s['pieces'] else None; wrong = set(map(int, __import__('re').findall(r'piece (\d+)', bad or '')))
    fig = plt.figure(figsize=(14, 14 * H / L + 0.6), dpi=100); ax = fig.add_axes([0.03, 0.04, 0.94, 0.9]); ax.set_xlim(-10, L + 10); ax.set_ylim(H + 10, -10); ax.set_aspect('equal')
    ax.add_patch(plt.Rectangle((0, 0), L, H, fill=False, lw=1.2)); C = [c for i, c in enumerate(plt.get_cmap('Set3').colors) if i != 3]          # its red says wrong here
    for p in s['pieces']:
        g = B.poly(p); V, K = [], []
        for r in (g.exterior, *g.interiors): q = list(r.coords); V += q; K += [Path.MOVETO] + [Path.LINETO] * (len(q) - 2) + [Path.CLOSEPOLY]
        f = p[4]; ax.add_patch(PathPatch(Path(V, K), fc=(0.95, 0.2, 0.15) if f['id'] in wrong else C[bl['parts'][p[0]]['no'] % len(C)], ec='black', lw=0.7, hatch='//' if f.get('lock') else None))
        x, y = shapely.get_coordinates(shapely.maximum_inscribed_circle(g, tolerance=2.0))[0]; ax.text(x, y, str(f['id']), ha='center', va='center', fontsize=8)
    ax.tick_params(labelsize=7); v = B.view([])[n - 1]
    ax.set_title(f"{bl['tab']}  program {n}, cut {s['runs']} times, {len(s['pieces'])} pieces, use {v.get('use_pct', 0)} %, clean end {v.get('clean_end_mm', L)} mm" + (f'  FAULT: {bad}' if bad else ''), fontsize=9)
    fig.savefig(path, format='png'); plt.close(fig)


# ------------------------------------------------------------------ a hand nest as an input of a build
def entry(bl, sheets):
    """what a build needs of a block's hand nest: its shapes and its sheets in the plan's own frame, no name of an order"""
    used = sorted({p[0] for s in sheets for p in s['pieces']}); row = {r['no']: r for r in bl['rows']}
    types = [dict(outline=row[bl['parts'][k]['no']]['outline'], L=row[bl['parts'][k]['no']]['L'], W=row[bl['parts'][k]['no']]['W'], part=row[bl['parts'][k]['no']]['part'], **{x: bl['parts'][k][x] for x in ('out', 'holes', 'circles')}) for k in used]
    at = {k: i for i, k in enumerate(used)}
    return dict(day=bl['day'], machine=bl['machine'], material=bl['material'], thk=bl['thk'], size=bl['size'], edge=bl['edge'], types=types,
                sheets=[dict(runs=s['runs'], edge=_edge_of(bl, s), hair=bool(_program(bl, s)), program=_program(bl, s) or '', pieces=[[at[p[0]], *p[1:4]] for p in s['pieces']],
                             still=[i for i, p in enumerate(s['pieces']) if len(p) > 4 and p[4].get('lock')]) for s in sheets])


_IN = {}
def inputs():
    """the hand nests this build reads (env HAND_NESTS = the plan folder's hand_nests.json): {blocks: [entry], keep: [entry]}"""
    p = os.environ.get(ENV) or ''
    if not p or not os.path.exists(p): return dict(blocks=[], keep=[])
    if p not in _IN:
        with open(p, encoding='utf-8') as f: _IN[p] = json.load(f)
    return _IN[p]


def _type(outline, L, W): return (outline or '', round(float(L), 1), round(float(W), 1))


def _here(t, first):
    """the type of this block that a saved type is: the lists of a nesting give a size to 0.1 mm, and 132.35 is 132.3 or 132.4 by who rounds it"""
    if t in first: return t
    return min((u for u in first if u[0] == t[0] and max(abs(u[1] - t[1]), abs(u[2] - t[2])) < 0.11), key=lambda u: (abs(u[1] - t[1]) + abs(u[2] - t[2]), u), default=t)


def cover(e, R, SW, SH, edge, outlines, again=False):
    """the sheets of hand nest e that the rows R (rid, outline, L, W, qty) still ask for -> (bins, {rid: pieces left}, why sheets fell).
    again: a sheet may be cut as often as the block has pieces for it (a kept nest); else no oftener than its runs."""
    import nest_patterns as NP
    import nest_sparrow_adapter as nsa
    import nest_ways as NW
    left, first = collections.defaultdict(collections.deque), {}
    for r in R.sort_values('rid').itertuples():
        t = _type(r.outline if isinstance(r.outline, str) else '', r.L, r.W); first.setdefault(t, r)
        if int(r.qty) > 0: left[t].append([int(r.rid), int(r.qty)])
    why, ok = [], {}
    for i, x in enumerate(e['types']):
        t = _here(_type(x['outline'], x['L'], x['W']), first); r = first.get(t)
        if r is None: why.append(f"{x['part']}: not in this block"); continue
        mine = shapely.orient_polygons(Polygon(swap(x['out']), [swap(h) for h in x['holes']])); now = NW._polygon(outlines, r)
        if not _alike(mine, now): why.append(f"{x['part']}: another outline today"); continue
        mine, circles, same, lies = _today(mine, x.get('circles'), now, r, outlines)
        if not same: why.append(f"{x['part']}: other holes today, cut as the drawing is now")
        ok[i] = (t, mine, circles, lies)
    bins = []
    for n, s in enumerate(e['sheets'], 1):
        need = collections.Counter(p[0] for p in s['pieces'])
        if any(i not in ok for i in need): why.append(f'program {n}: a part of it changed'); continue
        have = lambda i: sum(q for _, q in left[ok[i][0]]); by = collections.Counter()
        for i, q in need.items(): by[ok[i][0]] += q
        times = min(sum(q for _, q in left[t]) // q for t, q in by.items()); times = times if again else min(times, s['runs'])
        if times < s['runs'] and not again: why.append(f"program {n}: {times} of {s['runs']} sheets, fewer pieces are asked for")
        if not times: continue
        was = [_put(ok[p[0]][1], p) for p in s['pieces']]; G = _apart(was, SW, SH, s['edge'], NP.HAIRLINE_MM if s['hair'] else 0.0, set(s.get('still') or ()))
        one = nsa.to_bin([(p[0], g) for p, g in zip(s['pieces'], G)], SW, SH, min(s['edge'], edge)); one.hand = True; _set(one, s['pieces'], was, [ok[p[0]][2] for p in s['pieces']], [ok[p[0]][3] for p in s['pieces']])
        if s['hair']: one.program, one.program_n, one.hairline = s['program'], 0, NP.HAIRLINE_MM
        bad = nsa.check([one], dict(need), 0.0)
        if bad: why.append(f'program {n}: {bad[0]}'); continue
        for _ in range(times):
            b = copy.deepcopy(one)
            for p in b.placed:
                q = left[ok[p.key][0]]; p.key = q[0][0]; q[0][1] -= 1
                if not q[0][1]: q.popleft()
            bins.append(b)
    rest = collections.Counter()
    for q in left.values():
        for rid, n in q: rest[rid] += n
    return bins, dict(rest), why


def _alike(a, b):
    """the same outline, whatever way it lies in its file and with or without the holes the nest leaves out"""
    import nest_dxf
    A, B = Polygon(a.exterior), Polygon(b.exterior)
    return abs(A.area - B.area) <= max(5.0, 0.002 * B.area) and nest_dxf._register(A, B)[3] <= CHANGED_MM


def _today(mine, circles, now, r, outlines):
    """(the part as it is cut today, lying as the hand nest's piece `mine` lies; its round holes beside that shape; whether its holes are still the same;
    the turn it has there against the drawing). A window that is smaller
    now, or gone, must not hold a piece"""
    import types, nest_dxf
    x0, y0, x1, y1 = now.bounds; x = nest_dxf.piece(types.SimpleNamespace(key=0, geom=now, x=x0, y=y0, w=x1 - x0, h=y1 - y0), r, outlines); P, C = x['poly'], x['circles']
    A, B = Polygon(P.exterior), Polygon(mine.exterior); th0 = nest_dxf._register(A, B)[0]; b = B.bounds; best = None; mc = None if circles is None else [(cy, cx, q) for cx, cy, q in circles]
    hole = lambda g: shapely.union_all([Polygon(h) for h in g.interiors]) if g.interiors else Polygon()
    for k in range(4):
        th = round((th0 + 90 * k) % 360, 9); c = affinity.rotate(A, th, origin=(0, 0)).bounds; dx, dy = (b[0] + b[2] - c[0] - c[2]) / 2, (b[1] + b[3] - c[1] - c[3]) / 2
        g = affinity.translate(affinity.rotate(P, th, origin=(0, 0)), dx, dy)
        if Polygon(g.exterior).hausdorff_distance(B) > CHANGED_MM: continue
        off = hole(g).symmetric_difference(hole(mine)).buffer(-CHANGED_MM, join_style='mitre').area; tol = 0.01; fit = mc is None or _circles_fit(C, mc, th, dx, dy)
        if best is None or (off > tol, not fit, off) < best[0]: best = (off > tol, not fit, off), g, th, dx, dy
    own = [(cy, cx, q) for cx, cy, q in circles or []]
    if best is None: return mine, own, True, nest_dxf._register(Polygon(now.exterior), B)[0]                             # _alike said it is
    if best[0][:2] == (False, False): return mine, own, True, best[2]
    c, s = math.cos(math.radians(best[2])), math.sin(math.radians(best[2]))
    return shapely.orient_polygons(best[1]), [(c * a - s * b + best[3], s * a + c * b + best[4], q) for a, b, q in C], False, best[2]


def of_block(bk):
    """the hand nest of this day's block, or None"""
    return next((e for e in inputs()['blocks'] if (e['day'], e['machine'], e['material'], round(e['thk'], 3), e['size']) == (bk['day'], bk['machine'], bk['mat'], round(float(bk['thk']), 3), bk['size'])), None)


def apply(bk, outlines, rest):
    """a nested block bk laid as its hand nest says: rest(rows left) -> sheets of the engine for what the hand nest does not cover.
    Says in the block's note what was kept and what fell; without a hand nest nothing changes. -> True when it changed"""
    e = of_block(bk)
    if e is None: return False
    R = bk['rows']; bins, left, why = cover(e, R, bk['W'], bk['H'], bk['edge'], outlines); own = len(bk['bins'])
    all_ = sum(s['runs'] for s in e['sheets'])
    if bins and left:
        try: bins = bins + rest(left)
        except Exception as x: why.append(f'the rest could not be nested ({type(x).__name__}: {str(x)[:80]})'); bins = []
    if bins and len(bins) > own + int(e.get('more') or 0): why.insert(0, f'with the hand nest {len(bins)} sheets, without it {own}'); bins = []          # a sheet more only on a yes (D255)
    note = f"changed by hand: version {e.get('version', '?')}" if bins and not left else f"changed by hand: {sum(1 for b in bins if getattr(b, 'hand', False))} of {all_} sheets kept, the rest nested again" if bins else 'the hand nest does not fit this block any more: nested by the engine'
    if left or not bins or why: note += f" ({'; '.join(dict.fromkeys(why[:4])) or 'the pieces changed'})"; 
    bk['engine_note'] = '; '.join(filter(None, [bk.get('engine_note'), note]))
    bk['hand_said'] = dict(kept=sum(1 for b in bins if getattr(b, 'hand', False)), why='; '.join(dict.fromkeys(why[:4])))
    if not bins: return False
    bk['bins'] = bins; bk['hand'] = True
    bk['nest_choice'] = dict(bk.get('nest_choice') or {}, layout='hand', note=note, sheets=len(bins))
    return True


def said(blocks, made, week):
    """what became of each hand nest this build was given: [{day, machine, material, thk, size, of (the plan it was made on, None = this one), sheets, kept, why}].
    made: the days this build makes, week: every day of the plan. A day of the plan that this build does not make is not spoken of"""
    out = []
    for e in inputs()['blocks']:
        if e['day'] in week and e['day'] not in made: continue
        bk = next((b for b in blocks if of_block(b) is e), None)
        x = bk.get('hand_said') or dict(kept=0, why='') if bk else dict(kept=0, why='nothing is cut there any more: no such plate on that day, laser and sheet size')
        out.append(dict({k: e[k] for k in ('day', 'machine', 'material', 'thk', 'size')}, of=e.get('of'), sheets=sum(s['runs'] for s in e['sheets']), **x))
    return out


def reuse(R, SW, SH, edge, mat, thk, size, outlines, rest):
    """the kept hand nests as ways of a block -> [(name, sheets)]: the two that lay the most of it, whole sheets only"""
    got = []
    for n, e in enumerate(inputs()['keep'], 1):
        if (e['material'], round(e['thk'], 3), e['size']) != (mat, round(float(thk), 3), size) or e['edge'] < edge - 1e-9: continue
        bins, left, _ = cover(e, R, SW, SH, edge, outlines, again=True)
        if bins: got.append((-sum(b.used() for b in bins), n, f"kept_{e.get('id', n)}", bins, left))
    return [(name, bins + (rest(left) if left else [])) for _, _, name, bins, left in sorted(got, key=lambda g: g[:2])[:2]]


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'doc' and len(sys.argv) == 4:
        import nesting
        D = doc_of(os.path.abspath(sys.argv[2]), nesting.outlines()); tmp = sys.argv[3] + f'.{os.getpid()}.tmp'
        with open(tmp, 'w', encoding='utf-8', newline='\n') as f: json.dump(D, f, separators=(',', ':'))
        os.replace(tmp, sys.argv[3])
    elif cmd in ('check', 'save', 'lay', 'do') and len(sys.argv) == 3:
        with open(os.path.join(sys.argv[2], 'job.json'), encoding='utf-8') as f: J = json.load(f)
        try: A = check(J)[0] if cmd == 'check' else save(J) if cmd == 'save' else do(J) if cmd == 'do' else lay(J)
        except Fault as x: A = dict(ok=False, faults=[dict(block=None, sheet=None, pieces=[], code='input', text=str(x))], warnings=[], refused=True)
        with open(os.path.join(sys.argv[2], 'answer.json.tmp'), 'w', encoding='utf-8', newline='\n') as f: json.dump(A, f, default=str)
        os.replace(os.path.join(sys.argv[2], 'answer.json.tmp'), os.path.join(sys.argv[2], 'answer.json'))
    else: sys.exit('usage: hand_nest.py doc <PLAN_OUT> <doc.json> | check | save | lay <job folder>')


if __name__ == '__main__':
    import hand_nest                                                 # one module, whoever imports it: hand_ops raises the Fault that is caught here
    hand_nest.main()
