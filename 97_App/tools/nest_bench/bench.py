# Nesting bench (09-12): re-nest EVERY operator CypNest file x sheet size (153 blocks, 2,338 sheets) with our engine, on the SAME
# geometry the operator cut (his exact piece outlines from tx_nest_patterns.json.gz, injected as library outlines).
#   python bench.py <method> <job> <out_dir> [variant]
#   method : repeat_fill (the build's way) | rect, hybrid (rectangles / true shapes mixed, no repeat layouts: the bench's
#            own lanes) | kK (fixed kit of K whole units, e.g. k1 k2 k3 k4 k6 k8: batch study) | lab (the lab engine,
#            engine/nestlab, by its own defaults: lab_lane.py; whole jobs only)
#   job    : B### = one block of blocks.csv (make_blocks.py); O### = one order of orders.csv (#465: the order's files of one
#            material, thickness and sheet size nested as ONE job, as the operator nests a whole order); O###-uN = the same
#            pieces nested day by day, N units a day (keys.day_shares), each day its own block, as a plan nests them
#   variant: new (default) = the order's own programs are NOT reused (a new order); all = every program reusable
#   env SHAPES=lib: the part's LIBRARY outline where one matches the operator's piece (bbox + area), else its rectangle
#   (closer to a real plan, which nests library / drawing outlines); default = the operator's own outlines.
# env CL_ROOT = planner root (the Production-Control/planner folder); NESTBOLT = binary when not in engine/nestbolt.
# Read-only on the library: caches and results go to out_dir. Use, weak sheets: nesting.kpis (the plan's own rule).
import os, sys, json, time, math
METHOD, JOB, OUT = sys.argv[1:4]
OUT = os.path.abspath(OUT)   # the job chdirs into OUT; every path below must stay valid
VAR = sys.argv[4] if len(sys.argv) > 4 else 'new'
CL = os.environ['CL_ROOT']
PLAN = os.path.join(CL, '97_App', 'engine', 'plan_build', 'plan')
sys.path.insert(0, PLAN)
os.makedirs(OUT, exist_ok=True)
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import keys
BID, PER_DAY = keys.job(JOB)
LIBV = os.environ.get('SHAPES') == 'lib'          # lib: the LIBRARY outline of the part (as a real plan nests), else a rectangle
TAG = keys.tag(METHOD, JOB, VAR)
os.environ['NEST_CACHE'] = os.path.join(OUT, 'cache', TAG)
KFIX = keys.kit_k(METHOD)
if not KFIX and METHOD not in ('rect', 'hybrid', 'repeat_fill', 'lab'): sys.exit(f'method {METHOD!r}: rect, hybrid, repeat_fill, lab or kK')
if METHOD == 'lab' and (PER_DAY or LIBV): sys.exit('method lab: whole jobs with the operator\'s outlines only')
os.chdir(OUT)
import pandas as pd
from shapely.geometry import Polygon
from shapely import affinity
import nesting, nest_modes as NM, nest_patterns as NP

if METHOD == 'rect': nesting.TRUE_SHAPES = False
if METHOD in ('rect', 'hybrid'): nesting.NM_KS = ()      # the mixed layout alone
if KFIX: nesting.NM_KS = (KFIX,)

BL = pd.read_csv(os.path.join(HERE, 'blocks.csv')).set_index('block')
if BID[0] == 'O':                                    # #465 an order: its blocks of one material, thickness and sheet size
    b = pd.read_csv(os.path.join(HERE, 'orders.csv')).set_index('order').loc[BID]
    BIDS = b['blocks'].split(';'); FILE = b['folder']
else:
    b = BL.loc[BID]; BIDS = [BID]; FILE = b['file']
FILES = set(BL.loc[BIDS, 'file'])
SIZE, THK, U = b['sheet'], float(b['thk']), int(b['units'])
SW, SH = map(int, SIZE.split('x'))
D = keys.patterns(NP.PATH, NP.FILE_VERSION)        # every program of the file (library() leaves some out)
progs = [p for p in D['programs'] if p['file'] in FILES and keys.size_key(p) == SIZE]; del D
assert progs, JOB
op_sheets = sum(int(p['plan']) for p in progs)

if VAR == 'new':                                      # leave the order's own programs out of the reuse library
    NP._LIB[NP.PATH] = [p for p in NP.library() if p['file'] not in FILES]     # library()'s memo: what cover() reads


GRP = {k: v for x in BIDS for k, v in json.loads(BL.loc[x, 'grp_map'] if isinstance(BL.loc[x, 'grp_map'], str) else '{}').items()}
lib = nesting.Library(); O = lib.O
types = {}                                            # shape signature -> dict(outline key, pcs, L, W, area)
for p in progs:
    for pc in p['pieces']:
        sig = keys.piece_sig(pc)
        if sig not in types:
            P = Polygon(pc['outer'], [h for h in pc.get('holes') or [] if len(h) > 2]).buffer(0)
            if P.geom_type != 'Polygon': P = max(P.geoms, key=lambda g: g.area)
            a = NP._frame(Polygon(P.exterior))[0]; c = P.centroid
            Q = affinity.rotate(P, -a, origin=c); x0, y0, x1, y1 = Q.bounds
            Q = affinity.translate(Q, -x0, -y0); w, h = x1 - x0, y1 - y0
            key = f'OP:{BID}:{len(types)}'
            O[key] = dict(bbox=[round(w, 2), round(h, 2)], outer=[list(map(float, xy)) for xy in Q.exterior.coords],
                          holes=[[list(map(float, xy)) for xy in i.coords] for i in Q.interiors], circles=[],
                          true_area_mm2=float(P.area), flags=[])
            types[sig] = dict(key=key, pcs=0, L=max(w, h), W=min(w, h), area=float(P.area), geom=Q, grp=GRP.get(keys.bbox_key(w, h), 'UNK'))
        types[sig]['pcs'] += int(p['plan'])

MODEL = str(b['model'])
if LIBV:
    LP = pd.read_csv(os.path.join(CL, '10_TX_Library', 'nesting', 'tx_nest_layout_parts.csv'))
    LL = pd.read_csv(os.path.join(CL, '10_TX_Library', 'nesting', 'tx_nest_layouts.csv'))
    LP = LP[LP.layout_id.isin(LL[LL.file.isin(FILES)].layout_id)].drop_duplicates('part_key')
    LP = LP.assign(a=LP[['bbox_w', 'bbox_h']].max(axis=1), c=LP[['bbox_w', 'bbox_h']].min(axis=1))

    def lib_key(t):
        """the library outline of the part of this size (2 % / 3 mm) and true area (3 %), or None (its rectangle)."""
        near = LP[((LP.a - t['L']).abs() <= max(3, 0.02 * t['L'])) & ((LP.c - t['W']).abs() <= max(3, 0.02 * t['W']))]
        for pk in near.part_key:
            for kk in (f'{pk}@{THK:g}{b["mat"][:2]}', pk):
                o = O.get(kk)
                if o and 'outer_from_bbox' not in (o.get('flags') or []) and abs(float(o.get('true_area_mm2') or 0) - t['area']) <= 0.03 * t['area']:
                    return kk
        return None

    for t in types.values(): t['key'] = lib_key(t)
    print('library outlines', sum(t['key'] is not None for t in types.values()), 'of', len(types))
tot = sum(t['area'] * t['pcs'] for t in types.values())
if METHOD == 'lab':
    import lab_lane
    base = dict(method=METHOD, block=JOB, variant=VAR, file=FILE, size=SIZE, thk=THK, mat=b['mat'], units=U, per_day=0, days=1, op_sheets=op_sheets,
                op_programs=len(progs), true_area=tot, lb=math.ceil(tot / (SW * SH) - 1e-6), op_util=round(100 * tot / (op_sheets * SW * SH), 2),
                op_weak=sum(int(p['plan']) for p in progs if p['util'] < 100 * nesting.LOW_USE), qty=sum(int(t['pcs']) for t in types.values()))
    try:
        with open(os.path.join(CL, '97_App', 'config.json'), encoding='utf-8') as f: least = json.load(f)['nest_lab']['least_margin_mm']
        base |= lab_lane.lay(CL, list(types.values()), U, (SW, SH), least, nesting.LOW_USE)
        base['util'] = round(100 * tot / (base['sheets'] * SW * SH), 2)
    except Exception as e: base['error'] = f'{type(e).__name__}: {e}'
    with open(os.path.join(OUT, f'{TAG}.json'), 'w') as f: json.dump(base, f, default=str)
    print(TAG, base); sys.exit(0)
TYPES = sorted(types.values(), key=lambda t: (-t['area'], t['key'] or ''))
ROWS = {}
PER = PER_DAY or U                                     # a whole order = one day of all its units
DAY_RIDS = []                                          # each day's rows (day k cuts units k*PER+1 .. its last)
for k, qs in enumerate(zip(*(keys.day_shares(int(t['pcs']), U, PER) for t in TYPES))):
    du, rids = min(PER, U - PER * k), []                  # the day's own units (the last day may hold fewer)
    for i, (t, q) in enumerate(zip(TYPES, qs)):
        if not q: continue
        rid = len(ROWS); rids.append(rid)
        ROWS[rid] = dict(rid=rid, model=MODEL, so='SO', mo='MO1', assy=t['grp'], grp=t['grp'], part=f"P{i} ({t['L']:.0f}x{t['W']:.0f})",
                         units=du, qty=q, sheets=op_sheets * t['area'] * q / tot, filler=nesting.is_filler(t['grp'], THK),
                         pull_from='', L=float(t['L']), W=float(t['W']), area=t['area'], outline=t['key'], conf='High', src='operator piece',
                         thk=THK)
    if rids: DAY_RIDS.append(rids)
nesting._row = lambda lib_, r, t: ROWS[int(r.rid)]
t0 = time.time(); err = ''; bks = []
try:
    for rids in DAY_RIDS:
        bks.append(nesting._nest(lib, f'D{len(bks) + 1}', 'Bodor', b['mat'], THK, SIZE, pd.DataFrame({'rid': rids})))
except Exception as e:
    import traceback; err = traceback.format_exc()
    bks = None
dt = time.time() - t0
if bks == []: err, bks = 'no pieces to nest', None
fallback = getattr(nesting, '_NS_ERR', '')            # Nestbolt missing / not the pinned version: rectangles only
if bks is None:
    res = dict(method=METHOD, block=JOB, variant=VAR, error=err, runtime_s=round(dt, 1), op_sheets=op_sheets)
else:
    bins = [x for bk in bks for x in bk['bins']]
    sigs = []                                          # one per layout of each day; a program cut on two days is one program
    for bk in bks:
        sig = nesting._gsig(bk['rows']); sigs += [sig(x) for x, _ in bk['lay']]
    K = nesting.kpis(bks).iloc[-1]                     # the 'all' row: weak sheets by the plan's own rule (use = parts' true area, as his)
    ta = sum(bk['true_area'] for bk in bks); placed = sum(len(x.placed) for x in bins); qty = sum(int(bk['rows'].qty.sum()) for bk in bks)
    choice = bks[0].get('nest_choice') if len(bks) == 1 else None
    res = dict(method=METHOD, block=JOB, variant=VAR, file=FILE, size=SIZE, thk=THK, mat=b['mat'], units=U, per_day=PER_DAY, days=len(bks),
               op_sheets=op_sheets, op_programs=len(progs), true_area=ta, lb=math.ceil(ta / (SW * SH) - 1e-6),
               sheets=len(bins), programs=NM.programs(sigs), util=round(100 * ta / (len(bins) * SW * SH), 2),
               op_util=round(100 * ta / (op_sheets * SW * SH), 2), weak=int(K.weak_sheets),
               op_weak=sum(int(p['plan']) for p in progs if p['util'] < 100 * nesting.LOW_USE),
               engine=nesting.ENGINE, true_shapes=nesting.TRUE_SHAPES, fallback=fallback,
               edge=max(bk['edge'] for bk in bks), runtime_s=round(dt, 1), choice=choice, note='; '.join(dict.fromkeys(bk['engine_note'] for bk in bks if bk.get('engine_note'))),
               review=[r for bk in bks for r in bk['review']], bad=[str(x) for bk in bks for x in bk['bad']][:5], n_bad=sum(len(bk['bad']) for bk in bks),
               pattern_sheets=sum(1 for x in bins if getattr(x, 'program', None)),
               true_pieces=sum(1 for x in bins for p in x.placed if getattr(p, 'geom', None) is not None),
               pieces=placed, qty=qty, placed_ok=placed == qty, nest_settings=nesting.NSET)
with open(os.path.join(OUT, f'{TAG}.json'), 'w') as f:
    json.dump(res, f, default=str)
print(TAG, {k: res.get(k) for k in ('sheets', 'op_sheets', 'lb', 'programs', 'util', 'op_util', 'weak', 'op_weak', 'runtime_s', 'n_bad', 'note')})
if err: print(err)
