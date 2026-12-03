# D060 (Beda 02-12, via coordinator): ONE hybrid nesting method, each engine used for what it does best -> one nest.
#   S0 bounds  : LB = max(ceil(true area / usable sheet area), pieces bigger than half the sheet). Stop when reached.
#   PIP        : small parts into the holes of big parts first (nest_sparrow.part_in_hole: composite hosts).
#   S1 big     : near-rectangular big parts (and very big parts) as bounding boxes, 2-stage guillotine patterns
#                (strips across the sheet, bounded knapsack of pieces along each strip, strips stacked greedily by
#                area per mm of height), strips along either sheet side; densest pattern per sheet, sheet by sheet.
#   S2 fill    : everything else, true shapes. S2a: Nestbolt mode fill_area on the S1 sheets only, their placed big
#                parts are fixed obstacles (defects_mm, spacing kept) -> as much part area as fits around them.
#                S2b: what is left, Nestbolt mode all on new plain sheets. Nestbolt does part-in-hole for parts with holes.
#   S3 tail    : try to empty the emptiest sheet into the free space of the 8 emptiest other sheets (Nestbolt, all
#                other parts fixed); kept only if every piece is placed.
#   S4 check   : inside the sheet minus edge, gap kept (gap 0: no overlap > nest_sparrow.OVERLAP_TOL = 0.01 mm2 between
#                the true outlines incl. holes, D068), every piece placed.
# Deterministic (D035): fixed seed, Nestbolt --repeatable work budget (a run that hits the wall-clock safety limit
# NR35 raises NestTimeout, D102: never retried with another budget, never cached), every sort has a full tie-break. Frame: sheet W (long) x H (short), x along W, y-up, origin (0, 0).
import os, json, math, shutil, subprocess, tempfile, time
import numpy as np
import shapely
from shapely.geometry import Polygon, box
from shapely import affinity
import nest_sparrow as NS

def _find_exe():
    """Nestbolt binary: NESTBOLT env, else the copy shipped with the app (97_App/engine/nestbolt), else the old E:\\CL layout
    (tools/nestbolt next to the library). Audit 03-12: the app ships it in engine/nestbolt, the old path did not exist there,
    so every hybrid nest fell back to rectangles."""
    if os.environ.get('NESTBOLT'):
        return os.environ['NESTBOLT']
    here = os.path.dirname(os.path.abspath(__file__))
    exe = 'nestbolt.exe' if os.name == 'nt' else 'nestbolt'      # D078: macOS / Linux build has no .exe
    cands = [os.path.join(here, '..', '..', 'nestbolt', exe),
             os.path.join(here, '..', '..', '..', '..', 'tools', 'nestbolt', exe)]
    cands = [os.path.normpath(c) for c in cands]
    return next((c for c in cands if os.path.isfile(c)), cands[0])


EXE = _find_exe()


def _nr(param, default):
    """a parameter of tx_nest_rules.csv (built-in default if the row or the file is missing)."""
    import csv
    try:
        import clroot as _CLR
        with open(os.path.join(_CLR.CL, '10_TX_Library', 'nesting', 'tx_nest_rules.csv'), encoding='utf-8') as f:
            v = next((r['value'] for r in csv.DictReader(f) if r['parameter'] == param), None)
        return float(v) if v not in (None, '') else default
    except (OSError, ImportError, ValueError, KeyError):
        return default


# NR35 (D102, determinism): the wall-clock SAFETY limit of a Nestbolt run = NR22 seconds x this. The search itself is a
# repeatable work budget (same inputs + seed = same layout); only a run that cannot finish its work inside the safety limit
# differs, so the limit is far above any normal run (a busy PC once hit 4 x 30 s and got another layout).
TL_X = float(os.environ.get('NB_TL_X') or _nr('nestbolt_time_limit_x', 20))


class NestTimeout(Exception):
    """D102: a Nestbolt run hit the wall-clock safety limit. Not a RuntimeError on purpose: no retry with another budget
    (that layout would depend on the machine's load); the block is drawn with rectangles and flagged for review, and
    nothing is cached."""


def check_report(rep, limit, returncode=0):
    """D102: a Nestbolt report that shows the wall-clock safety limit was reached (elapsed >= limit, or not repeatable:
    Nestbolt reports a run as repeatable unless the real-time limit was reached) -> NestTimeout, checked BEFORE any other
    failure so a timeout is never handled as a RuntimeError (those are retried with another budget)."""
    if rep is not None and (rep.get('elapsed_s', 0) >= limit - 0.5 or rep.get('repeatable') is False):
        raise NestTimeout(f'Nestbolt hit the safety time limit {limit:g} s (NR35)')
    if returncode: raise RuntimeError('nest: exit code %d' % returncode)

MAX_COPIES = 10000
# Pipeline revision, part of the hybrid cache key (nest_sparrow_adapter): a layout cached by an older revision is solved again.
# 'D068': part-in-hole places with no overlap (nest_sparrow.PLACE_TOL), S4 overlap tolerance 0.01 mm2.
# 'D102': a layout made after a hit of the old 4 x safety limit (another budget) may be cached: solved again once.
VERSION = 'D102'


class Cfg:
    def __init__(self, gap=2.5, edge=2.5, seed=1, seconds=30.0, rect_fill=0.85, rect_min_frac=0.02, big_frac=0.15,
                 s1=True, s3_tries=2, s2_reduce=3, pip=True, work=None, s1_min_fill=0.6):
        self.gap, self.edge, self.seed, self.seconds = float(gap), float(edge), int(seed), float(seconds)
        self.rect_fill, self.rect_min_frac, self.big_frac = rect_fill, rect_min_frac, big_frac
        self.s1, self.s3_tries, self.s2_reduce, self.pip, self.work = s1, s3_tries, s2_reduce, pip, work
        self.s1_min_fill = s1_min_fill        # S1 opens a sheet only for a pattern filling >= this share; the rest -> S2


def solid(pt):
    return Polygon(pt.poly.exterior.coords, [h.exterior.coords for h in pt.holes]) if pt.holes else pt.poly


# ------------------------------------------------------------------ S1: 2-stage guillotine of bounding boxes
def _knap(cands, cap):
    """Bounded knapsack along one strip. cands = [(key, length_int, value, max_n)] -> (value, {key: n})."""
    dp = np.zeros(cap + 1); take = []
    for j, (k, ln, v, n) in enumerate(cands):
        c = 1
        while n > 0:                                   # binary split of the bound
            m = min(c, n); n -= m; L_, V_ = ln * m, v * m
            if L_ <= cap:
                cand = np.full(cap + 1, -1.0); cand[L_:] = dp[:cap + 1 - L_] + V_
                better = cand > dp + 1e-9
                take.append((j, m, better)); dp = np.where(better, cand, dp)
            c *= 2
    best = int(np.argmax(dp)); val = float(dp[best]); got = {}; cpos = best
    for j, m, better in reversed(take):
        if better[cpos]:
            k = cands[j][0]; got[k] = got.get(k, 0) + m; cpos -= cands[j][1] * m
    return val, got


def _orient(a, b, h, gap, Lx):
    """Orientation of a bbox a x b in a strip of height h: (length along x, rot) with the shortest length, or None."""
    opts = [o for o in ((a, b, 0), (b, a, 90)) if o[1] + gap <= h + 1e-6 and o[0] + gap <= Lx + 1e-6]
    return min(opts, key=lambda o: (o[0], o[2])) if opts else None


def _pattern(rem, dims, area, Lx, Hy, gap):
    """One sheet pattern: strips of height h along x. Returns (value, [(h, [(key, rot, n)])])."""
    rem = dict(rem); strips = []; used_h = 0; total = 0.0
    while True:
        best = None
        hs = sorted({int(math.ceil(d + gap)) for k in rem if rem[k] > 0 for d in dims[k] if d + gap <= Hy - used_h + 1e-6})
        for h in hs:
            cands = []
            for k in sorted(rem):
                if rem[k] <= 0: continue
                o = _orient(*dims[k], h, gap, Lx)
                if o: cands.append((k, int(math.ceil(o[0] + gap)), area[k], rem[k]))
            if not cands: continue
            v, got = _knap(cands, int(math.floor(Lx)))
            if v <= 0: continue
            score = (v / h, v, -h)
            if best is None or score > best[0]: best = (score, h, got)
        if best is None: break
        _, h, got = best; row = []
        for k in sorted(got, key=lambda k: (-dims[k][0], k)):
            o = _orient(*dims[k], h, gap, Lx); row.append((k, o[0], got[k])); rem[k] -= got[k]   # o[0] = length along x
        strips.append((h, row)); used_h += h; total += sum(area[k] * n for k, _, n in row)
    return total, strips


def s1_big(qty, types, W, H, cfg):
    """-> (sheets [[(key, polygon)]], qty left). Rect-stage keys: bbox fill >= rect_fill and bbox >= rect_min_frac of the
    usable sheet, or bbox >= big_frac of the usable sheet."""
    SA = (W - 2 * cfg.edge) * (H - 2 * cfg.edge); dims, area, big = {}, {}, {}
    for k, n in qty.items():
        x0, y0, x1, y1 = types[k].poly.bounds; a, b = max(x1 - x0, y1 - y0), min(x1 - x0, y1 - y0)
        dims[k] = (a, b); area[k] = types[k].poly.area
        if (area[k] / max(a * b, 1e-9) >= cfg.rect_fill and a * b >= cfg.rect_min_frac * SA) or a * b >= cfg.big_frac * SA: big[k] = n
    sheets = []; rem = dict(qty)
    while any(v > 0 for v in big.values()):
        cur = {k: v for k, v in big.items() if v > 0}; res = []
        for swap in (False, True):                      # strips along the long side, or along the short side
            Lx, Hy = ((H, W) if swap else (W, H))
            v, strips = _pattern(cur, dims, area, Lx - 2 * cfg.edge + cfg.gap, Hy - 2 * cfg.edge + cfg.gap, cfg.gap)
            res.append((v, -int(swap), swap, strips))
        v, _, swap, strips = max(res, key=lambda r: (r[0], r[1]))
        if v <= 0: raise RuntimeError('S1: a big part does not fit the sheet')
        if v < cfg.s1_min_fill * SA: break              # leftovers of the big parts go to the true-shape fill (S2)
        sheet = []; y = cfg.edge
        for h, row in strips:
            x = cfg.edge
            for k, lx, n in row:
                nx0, _, nx1, _ = types[k].poly.bounds
                rot = 0 if abs((nx1 - nx0) - lx) < 1e-6 else 90          # native frame already has that length along x?
                for _ in range(n):
                    g = affinity.rotate(types[k].poly, rot, origin=(0, 0)); gx0, gy0, gx1, gy1 = g.bounds
                    g = affinity.translate(g, x - gx0, y - gy0); x += (gx1 - gx0) + cfg.gap
                    if swap: g = affinity.translate(affinity.rotate(g, 90, origin=(0, 0)), W, 0)   # strips along y: turn 90 deg
                    sheet.append((k, g))
                big[k] -= n; rem[k] -= n
            y += h
        sheets.append(sheet)
    return sheets, {k: v for k, v in rem.items() if v > 0}


# ------------------------------------------------------------------ composites (part in hole)
TYPES = {}


def _tf(dy, ang, tr):
    return lambda g: affinity.translate(affinity.rotate(affinity.translate(g, 0, dy), ang, origin=(0, 0), use_radians=True), *tr)


def _children(pt, T):
    return [(k, T(affinity.translate(affinity.rotate(TYPES[k].poly, r, origin=(0, 0)), dx, dy))) for (k, dx, dy, r) in pt.hole_parts]


def _expand_s1(sheet):
    """S1 placements of composite hosts -> host (with holes) + its hole parts (host rotation + translation)."""
    out = []
    for k, g in sheet:
        if '##' not in k: out.append((k, g)); continue
        pt = TYPES[k]
        for rot in (0, 90, 180, 270):
            r = affinity.rotate(pt.poly, rot, origin=(0, 0)); dx, dy = g.bounds[0] - r.bounds[0], g.bounds[1] - r.bounds[1]
            if affinity.translate(r, dx, dy).symmetric_difference(g).area < 1e-3 * g.area + 1e-6:
                T = (lambda rot, dx, dy: lambda q: affinity.translate(affinity.rotate(q, rot, origin=(0, 0)), dx, dy))(rot, dx, dy)
                out.append((k, T(solid(pt)))); out += _children(pt, T); break
        else:
            raise RuntimeError(f'S1: host transform of {k} not found')
    return out


def _top_level(sheet):
    """Pieces of a sheet as nestable units: composite hosts carry their hole parts (those are not moved alone)."""
    skip = {}
    for k, _ in sheet:
        if '##' in k:
            for (c, *_r) in TYPES[k].hole_parts: skip[c] = skip.get(c, 0) + 1
    out = []
    for k, _ in sheet:
        if '##' not in k and skip.get(k, 0) > 0: skip[k] -= 1; continue
        out.append(k)
    return out


# ------------------------------------------------------------------ Nestbolt runner (sheets with fixed obstacles)
def _ring(pts, H):
    return 'M' + ' L'.join(f'{x:.4f} {H - y:.4f}' for x, y in pts) + ' Z'


def nestbolt(parts, sheets, cfg, seconds=None, tag='nb', mode='all', placed=None):
    """parts = {key: n}; sheets = [dict(count=None|int, defects=[polygon])], all cfg.W x cfg.H.
    mode 'all' = every piece must be placed (raises otherwise); 'fill_area' = as much part area as the given sheets take
    (placed = dict filled with the pieces placed per key). -> [(entry index, [(key, placed polygon)])] in layout order
    (composites expanded)."""
    seconds = seconds or cfg.seconds
    limit = max(seconds, cfg.seconds * TL_X)     # D102: one safety limit per call (NR22 x NR35), also for the longer retries
    if sum(parts.values()) > MAX_COPIES: raise RuntimeError('over Nestbolt copy limit')
    os.makedirs(cfg.work, exist_ok=True); d = tempfile.mkdtemp(prefix=tag + '_', dir=cfg.work)
    try:
        keys = sorted(parts, key=lambda k: (len(k), k)); svgs, ids, sol = [], {}, {}
        for j, k in enumerate(keys):
            pt = TYPES[k]
            s = pt.poly if '##' in k else solid(pt)          # composite host: holes already used -> solid outer
            sol[k] = s; x0, y0, x1, y1 = s.bounds; h = y1 - y0
            path = ' '.join([_ring(list(s.exterior.coords)[:-1], h)] + [_ring(list(r.coords)[:-1], h) for r in s.interiors])
            f = f'p{j:04d}.svg'
            with open(os.path.join(d, f), 'w', newline='\n') as fh:
                fh.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{x1:.4f}mm" height="{h:.4f}mm" viewBox="0 0 {x1:.4f} {h:.4f}">'
                         f'<path fill-rule="evenodd" d="{path}"/></svg>\n')
            svgs.append(f); ids[f'p{j:04d}-1'] = k
        r = subprocess.run([EXE, 'import', *svgs, '--output', 'library.json'], cwd=d, capture_output=True, text=True)
        if r.returncode: raise RuntimeError('import: ' + r.stderr.strip()[-200:])
        LIB = {p['id']: p for p in json.load(open(os.path.join(d, 'library.json')))['parts']}
        if sorted(LIB) != sorted(ids): raise RuntimeError('import: part count differs')
        rot = {'kind': 'list', 'degrees': [0, 90, 180, 270]}; sh = []
        for i, s in enumerate(sheets):
            e = dict(id=f's{i:03d}', width_mm=float(cfg.W), height_mm=float(cfg.H))
            if s.get('count') is not None: e['count'] = int(s['count'])
            if s.get('defects'):
                e['defects_mm'] = [dict(outer=[[round(x, 4), round(y, 4)] for x, y in list(g.exterior.coords)[:-1]]) for g in s['defects']]
            sh.append(e)
        req = dict(parts=[dict(id=i, quantity=int(parts[k]), rotations=rot) for i, k in sorted(ids.items())],
                   sheets=sh, spacing_mm=cfg.gap, edge_spacing_mm=cfg.edge, mode=mode)
        json.dump(req, open(os.path.join(d, 'request.json'), 'w', newline='\n'))
        r = subprocess.run([EXE, 'nest', '--library', 'library.json', '--request', 'request.json', '--out-dir', 'out',
                            '--seconds', f'{seconds:g}', '--seed', str(cfg.seed), '--repeatable', '--time-limit', f'{limit:g}'],
                           cwd=d, capture_output=True, text=True)
        rp = os.path.join(d, 'out', 'report.json'); rep = json.load(open(rp)) if os.path.exists(rp) else None
        try: check_report(rep, limit, r.returncode)
        except RuntimeError: raise RuntimeError('nest: ' + r.stderr.strip()[-160:])
        if rep is None: raise RuntimeError('nest: no report')
        m = rep['validation']['metrics']
        if not rep.get('repeatable'): raise RuntimeError('not repeatable')
        if not rep['validation']['valid']: raise RuntimeError('not valid')
        if mode == 'all' and m['placed_parts'] != m['requested_parts']: raise RuntimeError('not complete')
        lay = json.load(open(os.path.join(d, 'out', 'layout.json')))
        order = {s['id']: n for n, s in enumerate(lay['sheets'])}; stock = {s['id']: s['stock_id'] for s in lay['sheets']}
        out = {n: [] for n in range(len(lay['sheets']))}
        for p in lay['placements']:
            if p['transform'].get('mirrored'): raise RuntimeError('mirrored placement')
            k = ids[p['part_id']]; lp = LIB[p['part_id']]['polygon']
            dy = -(sol[k].bounds[3] - sol[k].bounds[1])
            if affinity.translate(Polygon(sol[k].exterior), 0, dy).symmetric_difference(Polygon(lp['outer'])).area > 0.005 * sol[k].area + 1.0:
                raise RuntimeError(f'import changed {k}')
            T = _tf(dy, p['transform']['rotation_radians'], p['transform']['translation'])
            pl = [(k, T(solid(TYPES[k])))] + (_children(TYPES[k], T) if '##' in k else [])
            out[order[p['sheet_id']]].append(pl)
            if placed is not None: placed[k] = placed.get(k, 0) + 1
        res = []
        for s in lay['sheets']:
            n = order[s['id']]
            if out[n]: res.append((int(stock[s['id']][1:]), [x for pl in out[n] for x in pl]))
        return res
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ------------------------------------------------------------------ S4 geometry check
def check(sheets, W, H, need, gap, edge):
    inner = box(edge - 0.05, edge - 0.05, W - edge + 0.05, H - edge + 0.05)
    bad, got = [], {}
    for n, row in enumerate(sheets, 1):
        G = [g for _, g in row]; tree = shapely.STRtree(G)
        for i, (k, g) in enumerate(row):
            b = k.split('##')[0]; got[b] = got.get(b, 0) + 1
            if not inner.contains(g): bad.append(f'sheet {n}: {k} outside')
            for j in tree.query(g.buffer(gap - 0.05) if gap > 0.05 else g):
                if j <= i: continue
                if gap > 0.05:
                    if g.distance(G[j]) < gap - 0.05: bad.append(f'sheet {n}: {k} too close to {row[j][0]}')
                elif g.intersection(G[j]).area > NS.OVERLAP_TOL:          # D068: 0.01 mm2 (was 0.5)
                    bad.append(f'sheet {n}: {k} overlaps {row[j][0]} ({g.intersection(G[j]).area:.3f} mm2)')
    for k, q in need.items():
        if got.get(k, 0) != q: bad.append(f'{k}: placed {got.get(k, 0)} of {q}')
    return bad


# ------------------------------------------------------------------ the pipeline
def run(qty, types, W, H, cfg, log=print):
    """qty = {key: pieces}, types = {key: nest_sparrow.PartType}. W x H any order.
    Returns dict(sheets=[[(key, polygon)]], lb, steps, bad, util)."""
    W, H = max(W, H), min(W, H); cfg.W, cfg.H = W, H; t0 = time.time(); steps = {}
    types = dict(types); need = {k: int(v) for k, v in qty.items() if v > 0}
    usable = (W - 2 * cfg.edge) * (H - 2 * cfg.edge)
    def _true(t):      # true part area: the outline minus its holes (02-12 fix: the outer area alone made LB too high on parts
        # with big holes, e.g. ord011 LB 2 vs operator 1, and then S3 / S1 were skipped as if the bound was reached)
        return t.poly.area if t.poly.interiors else t.poly.area - sum(h.area for h in (getattr(t, 'holes', None) or ()))
    area = sum(_true(types[k]) * n for k, n in need.items())
    one = sum(n for k, n in need.items() if _true(types[k]) > 0.5 * usable)
    lb = max(math.ceil(area / usable - 1e-9), one); steps['lb'] = lb
    rem = dict(need)
    if cfg.pip:
        rem, extra = NS.part_in_hole(rem, types, NS.Cfg(gap=max(cfg.gap, 0.0), edge=cfg.edge)); types.update(extra)
    TYPES.clear(); TYPES.update(types)
    s1 = []
    if cfg.s1:
        s1, rem = s1_big(rem, types, W, H, cfg); s1 = [_expand_s1(s) for s in s1]
        if not s1 and getattr(cfg, 's1_skip_empty', False): raise RuntimeError('S1: no big-part pattern')   # D072: same as the no-S1 run
    steps['s1_sheets'] = len(s1); steps['s1_s'] = round(time.time() - t0, 1)
    sheets = [list(s) for s in s1]
    if rem and s1:                                      # S2a: fill the opened sheets around the fixed big parts
        got = {}
        res = nestbolt(rem, [dict(count=1, defects=[g for _, g in s]) for s in s1], cfg, tag='s2a', mode='fill_area', placed=got)
        for i, p in res: sheets[i] += p
        rem = {k: v - got.get(k, 0) for k, v in rem.items() if v - got.get(k, 0) > 0}
        steps['s2a_pcs'] = sum(got.values())
    if rem:                                             # S2b: the rest on new sheets
        try:
            res = nestbolt(rem, [dict(count=None)], cfg, tag='s2b')
        except RuntimeError as e:
            log(f'S2b retry 4x seconds ({e})'); res = nestbolt(rem, [dict(count=None)], cfg, cfg.seconds * 4, tag='s2c'); steps['s2_retry'] = 1
        for i, p in res: sheets.append(list(p))
        steps['s2b_new'] = len(res)
    steps['s2_sheets'] = len(sheets); steps['s2_s'] = round(time.time() - t0, 1)
    for _ in range(cfg.s3_tries):                       # S3: empty the emptiest sheet into the others
        if len(sheets) <= lb or len(sheets) < 2: break
        used = [sum(g.area for _, g in s) for s in sheets]
        last = min(range(len(sheets)), key=lambda i: (used[i], -i))
        mv = {}
        for k in _top_level(sheets[last]): mv[k] = mv.get(k, 0) + 1
        others = sorted([i for i in range(len(sheets)) if i != last], key=lambda i: (used[i], i))[:8]
        try: res = nestbolt(mv, [dict(count=1, defects=[g for _, g in sheets[i]]) for i in others], cfg, tag='s3')
        except RuntimeError: break
        for i, p in res: sheets[others[i]] += p
        sheets.pop(last); steps['s3_removed'] = steps.get('s3_removed', 0) + 1
    steps['final'] = len(sheets); steps['s'] = round(time.time() - t0, 1)
    bad = check(sheets, W, H, need, cfg.gap, cfg.edge)
    return dict(sheets=sheets, lb=lb, steps=steps, bad=bad, util=area / (len(sheets) * W * H) if sheets else 0.0)


def hybrid(qty, types, W, H, cfg, log=print):
    """The method: the pipeline with the S1 rectangle stage and without it; S1 is kept only where it saves a sheet
    (bench 02-12: the guillotine stage fixes big parts that the true-shape fill would interlock better on most orders).
    Both runs are deterministic, so the choice is too."""
    import copy
    short = getattr(cfg, 'cut_path', 'off') == 'short'      # D072 cut_path=short: on equal sheets the shorter net cut wins
    c0 = copy.copy(cfg); c0.s1 = False; a = run(qty, types, W, H, c0, log)
    a['steps'] = {**{f'off_{k}': v for k, v in a['steps'].items()}, 'chosen': 'no S1'}
    if not cfg.s1 or (len(a['sheets']) <= a['lb'] and not a['bad'] and not short): return a
    c1 = copy.copy(cfg); c1.s1 = True
    if short: c1.s1_skip_empty = True
    try: b = run(qty, types, W, H, c1, log)
    except RuntimeError as e: a['steps']['s1_err'] = str(e)[:80]; return a
    st = {**a['steps'], **{f'on_{k}': v for k, v in b['steps'].items()}}
    if not b['bad'] and (a['bad'] or len(b['sheets']) < len(a['sheets'])): b['steps'] = {**st, 'chosen': 'S1'}; return b   # D068: a clean run beats one that fails S4
    if short and not a['bad'] and not b['bad'] and len(b['sheets']) == len(a['sheets']):
        import nest_modes as NM
        na, nb = (NM.cut_metrics([[g for _, g in s] for s in x['sheets']])['net_mm'] for x in (a, b))
        st.update(net_off=na, net_on=nb)
        if nb < na - 1e-6: b['steps'] = {**st, 'chosen': 'S1 (shorter cut)'}; return b
    a['steps'] = st; return a


def nestbolt_only(qty, types, W, H, cfg):
    """Baseline on the same shapes / settings: Nestbolt alone on plain sheets (part-in-hole by Nestbolt)."""
    W, H = max(W, H), min(W, H); cfg.W, cfg.H = W, H; t0 = time.time()
    TYPES.clear(); TYPES.update(types); need = {k: int(v) for k, v in qty.items() if v > 0}
    try: res = nestbolt(need, [dict(count=None)], cfg, tag='nb')
    except RuntimeError: res = nestbolt(need, [dict(count=None)], cfg, cfg.seconds * 4, tag='nbb')
    sheets = [p for _, p in res]
    return dict(sheets=sheets, bad=check(sheets, W, H, need, cfg.gap, cfg.edge), s=round(time.time() - t0, 1))
