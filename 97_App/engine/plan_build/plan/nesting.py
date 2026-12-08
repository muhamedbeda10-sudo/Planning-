# Expected nesting for every plan (D032-D035, Beda 2026-12-01).
# - Sheets to ISSUE stay the plan figure (ERP, D020/D022), except D039: when the drawn nest needs MORE sheets than the plan
#   figure, the block's rows are raised to the drawn sheets (issued >= drawn, plan follows the drawing like D020).
#   This module adds, per day + machine + material + thk + sheet size:
#   * expected sheets by the learned rule R3: max(ceil(sum(true_area x qty) / (sheet_area x U)), one-per-sheet pieces)
#   * an expected-nesting drawing: rectangles nested (MaxRects), each part drawn with its REAL outline where the
#     library has one (tx_part_outlines.json, from the CypNest nests), fillers (AR, BP, SP, EA, CB 5 mm) placed last
#     into the free space of their block's sheets (R2).
# - Deterministic: same inputs -> same placements (no random, every sort has a full tie-break). fingerprint() hashes it.
import clroot as _CLR  # D059 portable paths
import os, re, math, json, hashlib, collections, copy, pickle
import pandas as pd
import nest_engine as ne
import shapely

LIB = _CLR.CL + '/10_TX_Library'
NEST = os.path.join(LIB, 'nesting')
ORDER_M = {'MS HR': 0, 'GI': 1, 'SS': 2, 'Aluzinc': 3, 'Aluminium': 4}
MSHORT = {'MS HR': 'MS', 'GI': 'GI', 'SS': 'SS', 'Aluzinc': 'AZ', 'Aluminium': 'AL'}
FILLER = {'AR', 'BP', 'SP', 'EA', '040'}
COL = {'TN': '#9ECAE1', 'TC': '#FDD49E', 'CF': '#C7E9C0', 'CB': '#FCBBA1', 'AR': '#DADAEB', 'BP': '#FFF2AE', 'SP': '#D9D9D9',
       'MB': '#B3E2CD', 'EA': '#F4CAE4', '040': '#E6F5C9'}
U_DEFAULT = 0.85
# NR01 / NR02 from the library: D061 (Beda 02-12) common-line cut, gap 0 + edge 3 mm (was 2.5 / 2.5 of D039).
_NR = pd.read_csv(os.path.join(NEST, 'tx_nest_rules.csv')).set_index('rule_id').value
ne.GAP = float(_NR['NR01']); ne.MARGIN = float(_NR['NR02'])
# D061 (Beda 02-12): common-line cut, NR01 = 0 (parts touch, never overlap); NR02 = 3 mm edge; NR23 edge_min = 1.5 mm
# only for a block with a part that does not fit the sheet with the NR02 edge (as the operator does, #140).
EDGE_MIN = float(_NR['NR23']) if 'NR23' in _NR.index else ne.MARGIN
# D080 nesting methods: NEST_EDGE = one plate margin for every block (method edge 'NR23'; none uses it since D166); never below NR23
if os.environ.get('NEST_EDGE', '').strip():
    _e = float(os.environ['NEST_EDGE'])
    if _e < EDGE_MIN - 1e-9: raise SystemExit(f'NEST_EDGE {_e} mm is below the library edge_min NR23 = {EDGE_MIN} mm')
    ne.MARGIN = _e; EDGE_MIN = min(EDGE_MIN, _e)


def _edge_for(R, SW, SH):
    """Sheet edge of a block: NR02, or NR23 when some part only fits with the smaller edge (D061)."""
    def fits(m):
        return all(min(a, b) <= SW - 2 * m + 1e-6 and max(a, b) <= SH - 2 * m + 1e-6 for a, b in zip(R.L, R.W))
    return ne.MARGIN if fits(ne.MARGIN) or not fits(EDGE_MIN) else EDGE_MIN
# Expected-nesting engine (proposed rule rows, looked up by PARAMETER so the rule ids stay free):
#   nest_engine = maxrects (rectangles, today) | sparrow (true shapes: Sparrow/spyrrow MIT + part-in-hole, nest_sparrow.py)
#   sparrow_seed, sparrow_evals = fixed seed + evaluation budget (D035: same inputs -> same placements)
# Any failure of the sparrow engine falls back to maxrects for that block and says so in the Review column.
_NRP = pd.read_csv(os.path.join(NEST, 'tx_nest_rules.csv')).set_index('parameter').value
ENGINE = str(_NRP.get('nest_engine', 'maxrects')).strip().lower()
if ENGINE == 'sparrow':
    try:
        import nest_sparrow_adapter as nsa
        import nest_sparrow as _nsp
        _NSCFG = _nsp.Cfg(gap=ne.GAP, edge=ne.MARGIN, seed=int(float(_NRP.get('sparrow_seed', 1))),
                          evals=int(float(_NRP.get('sparrow_evals', 2_000_000))),
                          evals_try=int(float(_NRP.get('sparrow_evals_try', 600_000))))
    except Exception as _e:                      # spyrrow not installed -> today's engine
        ENGINE = 'maxrects'; _NS_ERR = f'sparrow engine unavailable ({type(_e).__name__}): drawn with rectangles'
# D060 Adopted (Beda 02-12 14:24): nest_engine = hybrid (nest_hybrid.py: S0 bound, part-in-hole, S1 big-part guillotine
# patterns kept only where they save a sheet, S2 Nestbolt fill + new sheets, S3 tail, S4 geometry check). Nestbolt pinned
# (NR25 nestbolt_version, binary in tools/nestbolt), NR22 nestbolt_seconds work budget with --repeatable, NR24 hybrid_seed,
# NR26 hybrid_s1_min_fill. Per block it still competes with the rectangles (fewer sheets wins, tie -> true shapes).
# Inside the D039 loop (nest_pre.py, NEST_LOOP=1) blocks are nested with rectangles only; the hybrid runs once after the loop.
elif ENGINE == 'hybrid':
    try:
        import nest_sparrow_adapter as nsa
        import nest_hybrid as _nhy
        _NBPIN = str(_NRP.get('nestbolt_version', '')).strip()
        _NBV = nsa.nestbolt_version()
        if _NBPIN and _NBPIN not in _NBV: raise RuntimeError(f'Nestbolt {_NBV} is not the pinned {_NBPIN} (NR25)')
        _NSCFG = _nhy.Cfg(gap=ne.GAP, edge=ne.MARGIN, seed=int(float(_NRP.get('hybrid_seed', 1))),
                          seconds=float(_NRP.get('nestbolt_seconds', 30)), rect_fill=0.85,
                          s1_min_fill=float(_NRP.get('hybrid_s1_min_fill', 0.85)))
        _NSCFG.engine = 'hybrid'
    except Exception as _e:                      # Nestbolt missing / other version -> rectangles, flagged in Review
        ENGINE = 'maxrects'; _NS_ERR = f'hybrid engine unavailable ({type(_e).__name__}: {str(_e)[:80]}): drawn with rectangles'
TRUE_SHAPES = ENGINE in ('sparrow', 'hybrid')
# D072 nest settings = user options (nest_modes.py: nest_mode / repeat_extra_max / cut_path / sheet_limit; command line > env >
# nest_settings.json > tx_nest_rules.csv > built-in default). cut_path=short goes into the hybrid config (and so into its cache
# key) only when on, so nest_mode=hybrid + cut_path=off gives exactly the D068 nest.
import nest_modes as NM
import nest_patterns as NP     # D164 operator pattern library
NSET, NSET_SRC, _ = NM.settings()
NM_KS = NM.repeat_ks(NSET['nest_mode'])
HARD_CAP = str(NSET['sheet_limit']).strip().lower() == 'zero_extra'     # audit 03-12: zero_extra caps the sheets issued
if ENGINE == 'hybrid' and NSET['cut_path'] == 'short': _NSCFG.cut_path = 'short'
IN_LOOP = os.environ.get('NEST_LOOP', '0') == '1'      # set by nest_pre.py (D039 loop)
# D074 (Beda 03-12 07:53): Bodor hours are information only, no limit on pull-ahead (was 22 h, D025). sched_mode legacy
# (capacity.json of make_demand) or no capacity.json (old runners, W48 path) keep the 22 h limit.
_CAPJ = json.load(open('capacity.json', encoding='utf-8')) if os.path.exists('capacity.json') else {'sched_mode': 'legacy'}
BODOR_MIN = 22 * 60 if _CAPJ.get('sched_mode') == 'legacy' else float('inf')
# NR18 pull_horizon (D049, Beda 02-12): pull-ahead takes parts from the REST OF THE WEEK's plan ('week'), or from the next N days
_PH = str(_NRP.get('pull_horizon', 'week')).strip().lower()
# NR31 pull_scope (D167, Beda 03-12 'same model, then fillers only'): same_model_fillers = a sheet's free space takes later-day
# pieces of a model already on THAT sheet first, then fillers (is_filler) on any sheet; no other model (one model per sheet,
# like the operator). any = the D045 order (standard/shared, same model, any other model).
PULL_SCOPE = str(_NRP.get('pull_scope', 'same_model_fillers')).strip().lower()
def _horizon(days, di):
    return days[di + 1:] if _PH == 'week' else days[di + 1:di + 1 + int(float(_PH))]


def canon_name(p):
    # D073: a drawing label that starts with a rating tag '(1KV_4500A) Non magnetic plate' -> 'Non magnetic plate (1KV_4500A)'
    return re.sub(r'^\s*\((\d[^)]*)\)\s*(\S.*)$', r'\2 (\1)', str(p))
def norm(s): return re.sub(r'[^a-z0-9]', '', canon_name(s).lower())       # D073: plan labels use canon_name


PULLTAG = ' - pull-ahead from '
def base_part(p): return str(p).split(PULLTAG)[0]


def group_of(r):
    """Co-nest group of a plan row: assy, refined by the part name for AR / BP / SP / MB / EA (same codes as tx_conest_groups)."""
    n = base_part(r.part).lower()
    if 'arrester' in n: return 'AR'
    if 'bushing plate' in n or 'pushing plate' in n or 'non magnetic' in n: return 'BP'
    if 'support plate' in n: return 'SP'
    if 'earthing' in n: return 'EA'
    if 'monoblock' in n or 'mono block' in n or 'link box' in n or 'cover side wall' in n or 'cover top and front' in n: return 'MB'
    return str(r.assy)


def is_filler(g, thk): return g in FILLER or (g == 'CB' and abs(thk - 5) < 1e-6)


GEO = os.path.join(LIB, 'geometry')


def outlines():
    """Real outlines: CypNest-learned (tx_part_outlines.json) + drawing geometry (geometry/tx_geometry.json, D042) under 'geo:<geom_id>'."""
    O = json.load(open(os.path.join(NEST, 'tx_part_outlines.json')))
    p = os.path.join(GEO, 'tx_geometry.json')
    if os.path.exists(p):
        for k, o in json.load(open(p)).items():
            if len(o.get('outer') or []) > 2: O[f'geo:{k}'] = dict(o, true_area_mm2=o.get('net_area_mm2'))
    return O


class Library:
    def __init__(self):
        self.S = pd.read_csv(os.path.join(NEST, 'tx_part_nest_shape.csv'))
        self.U = pd.read_csv(os.path.join(NEST, 'tx_nest_util.csv'))
        self.AF = pd.read_csv(os.path.join(NEST, 'tx_group_area_factor.csv')).set_index('plan_group').area_factor.to_dict()
        self.O = outlines()
        gi = os.path.join(GEO, 'tx_part_geometry_index.csv')        # D042: drawing geometry first (High / Medium only)
        G = pd.read_csv(gi) if os.path.exists(gi) else pd.DataFrame(columns=['model_id', 'part_name', 'geom_id', 'geom_L_mm', 'geom_W_mm', 'geometry_confidence', 'thk_mm'])
        G = G[G.geometry_confidence.astype(str).str.split(' ').str[0].isin(['High', 'Medium']) & G.geom_id.notna()].copy()
        G = G[G.geom_id.map(lambda k: f'geo:{k}' in self.O)]
        G['n'] = G.part_name.map(norm); G['a'] = G[['geom_L_mm', 'geom_W_mm']].max(axis=1); G['b'] = G[['geom_L_mm', 'geom_W_mm']].min(axis=1)
        self.G = G
        P = pd.read_csv(os.path.join(LIB, 'tx_cut_parts.csv'))
        self.P = P[P.machine.astype(str).str.startswith('Bodor')].copy(); self.P['n'] = self.P.part_name.map(norm)
        S = self.S.copy(); S['fam'] = S.model.astype(str).str[:5]; S['n'] = S.part_name.map(norm)
        S['a'] = S[['bbox_L_mm', 'bbox_W_mm']].max(axis=1); S['b'] = S[['bbox_L_mm', 'bbox_W_mm']].min(axis=1)
        self.S = S.sort_values(['part_key', 'thk_mm']).reset_index(drop=True)
        self._shapes = {}

    def okey(self, row):
        k = row.part_key
        if k in self.O: return k
        alt = f"{k}@{row.thk_mm:g}{row.material}"
        return alt if alt in self.O else None

    def util(self, mat, thk, size):
        m = MSHORT.get(mat, mat); U = self.U[(self.U.layout_type == 'all') & (self.U.material == m) & ((self.U.thk_mm - thk).abs() < 1e-6)]
        u = U[U['sheet'] == size]
        if len(u): return float(u.util_wavg_pct.iloc[0]) / 100, f'learned {m} {thk:g} mm {size} ({u.confidence.iloc[0]})'
        if len(U):
            u = U.sort_values(['sheets', 'sheet'], ascending=[False, True]).iloc[0]
            return float(u.util_wavg_pct) / 100, f'learned {m} {thk:g} mm {u["sheet"]} (other size, Medium)'
        return U_DEFAULT, 'default 85% (no learned nests, Low)'

    def shape(self, r, g):
        """-> dict(L, W, area, outline_key, conf, src). L x W = drawing size when the plan has it. Looked up once per part of
        this library (D181): the same part of another MO, day or pass (prefetch, nest, pull-ahead) reads the first answer."""
        sized = not (pd.isna(r.L) or pd.isna(r.W) or r.L <= 0 or r.W <= 0)
        if not sized: return self._shape(r, g, sized)      # rare (no drawing size): the area comes from the row, looked up each time
        k = (r.model, base_part(r.part), float(r.L), float(r.W), float(r.thk), g)      # all _shape reads of a sized row
        if k not in self._shapes: self._shapes[k] = self._shape(r, g, sized)
        return dict(self._shapes[k])

    def _shape(self, r, g, sized):
        S = self.S
        cands = []
        if sized:
            a, b = max(r.L, r.W), min(r.L, r.W)
            tol = lambda x: max(3.0, 0.02 * x)
            box = S[((S.a - a).abs() <= tol(a)) & ((S.b - b).abs() <= tol(b))]
            cands = [(box[(box.model == r.model) & ((box.thk_mm - r.thk).abs() < 1e-6)], 'High', 'real outline (same model + thk + size)'),
                     (box[box.model == r.model], 'High', 'real outline (same model + size, other thk)'),
                     (box[(box.fam == str(r.model)[:5]) & ((box.thk_mm - r.thk).abs() < 1e-6)], 'Medium', 'real outline (same family + thk + size)')]
        nm = norm(re.sub(r'\s*\(\d+(?:\.\d+)?×\d+(?:\.\d+)?\)$', '', base_part(r.part)))
        if sized:                                                   # D042: this part's own drawing geometry, bbox = plan size
            a, b = max(r.L, r.W), min(r.L, r.W); G = self.G
            g_ = G[(G.model_id == r.model) & (G.n == nm) & ((G.a - a).abs() <= max(3.0, 0.02 * a)) & ((G.b - b).abs() <= max(3.0, 0.02 * b))]
            if len(g_):
                x = g_.iloc[0]; k = f'geo:{x.geom_id}'; o = self.O[k]; bw, bh = o['bbox']
                area = float(o['true_area_mm2'] or r.L * r.W) * (r.L * r.W) / max(bw * bh, 1)
                if 0 < area <= r.L * r.W + 1e-6:
                    return dict(L=float(r.L), W=float(r.W), area=area, outline=k, conf='High', src=f'drawing geometry {x.geom_id} (D042)',
                                geo_conf=str(x.geometry_confidence).split(' ')[0])     # D196: Medium -> DXF CHECK layer
        cands.append((S[(S.model == r.model) & (S.n == nm)], 'Medium', 'real outline (same model + part name)'))
        for c, conf, src in cands:
            # audit 03-12: a size match could take the outline of another part of the same size; an outline of the same
            # part name is taken first, and one of another name is kept only as Medium with the name in the source note
            if len(c) and 'n' in c.columns:
                c = pd.concat([c[c.n == nm], c[c.n != nm]])
            for row in c.itertuples():
                k = self.okey(row)
                if k and 'outer_from_bbox' in (self.O[k].get('flags') or []):
                    k = None
                if k:
                    o = self.O[k]; bw, bh = o['bbox']
                    L_, W_ = (r.L, r.W) if sized else (max(bw, bh), min(bw, bh))
                    area = float(o.get('true_area_mm2') or row.true_area_mm2)
                    if sized: area *= (L_ * W_) / max(bw * bh, 1)
                    if area > L_ * W_ or 'outer_from_bbox' in (o.get('flags') or []):   # bad outline record -> bbox x group factor
                        area = L_ * W_ * self.AF.get(g, 0.91)
                    if getattr(row, 'n', nm) != nm:
                        return dict(L=float(L_), W=float(W_), area=area, outline=k, conf='Medium',
                                    src=f"{src}; outline of another part name ({getattr(row, 'n', '?')}): check the drawing")
                    return dict(L=float(L_), W=float(W_), area=area, outline=k, conf=conf if sized else 'Medium', src=src)
        af = self.AF.get(g, self.AF.get('UNK', 0.91))
        if sized:
            return dict(L=float(r.L), W=float(r.W), area=float(r.L * r.W * af), outline=None, conf='High',
                        src=f'drawing size, area x {af:.2f} ({g} shape factor)')
        lib = self.P[(self.P.model_id == r.model) & (self.P.n == nm)].area_mm2.dropna()
        if len(lib):
            area, conf, src = float(lib.iloc[0]), 'Medium', 'size not on drawing: area from library, drawn 2:1'
        else:
            pa = getattr(r, 'pc_area', None)
            if pa is None or pd.isna(pa):          # piece area fixed once from the BASE plan row (build(): pc_area), so a
                sw, sh = [int(x) for x in (r['size'] if isinstance(r, pd.Series) else r.size).split('x')]   # pull/raise never changes it
                pa = float(r.sheets) * sw * sh * U_DEFAULT / max(r.qty, 1)
            area, conf, src = float(pa), 'Low', 'size not on drawing: area from plan sheets, drawn 2:1'
        W_ = max(20, int(round(math.sqrt(area / 2)))); return dict(L=2 * W_, W=W_, area=area, outline=None, conf=conf, src=src)


_LIB = []


def library():
    """the Library of this process, read once: the release check builds twice and shares the part shapes looked up (D181).
    The library files do not change during a build; a tool that rewrites them and builds again empties _LIB first."""
    if not _LIB: _LIB.append(Library())
    return _LIB[0]


def expected_sheets(parts, SW, SH, U):
    """R3 (D033). parts: [(w, h, true_area, qty)]."""
    SA = SW * SH
    area = sum(ta * q for w, h, ta, q in parts)
    by_area = math.ceil(area / (SA * U) - 1e-9)
    def fit(w, h):
        best = 0
        for a, b in ((w, h), (h, w)):
            nx = int((SW - 2 * ne.MARGIN + ne.GAP) // (a + ne.GAP)); ny = int((SH - 2 * ne.MARGIN + ne.GAP) // (b + ne.GAP)); best = max(best, nx * ny)
        return best
    one = sum(q for w, h, ta, q in parts if fit(w, h) <= 1 and ta > 0.5 * SA)
    return max(by_area, one), by_area, one


def _row(lib, r, t):
    g = group_of(r); s_ = lib.shape(r, g)
    return dict(rid=int(r.rid), model=r.model, so=r.so, mo=r.mo, assy=r.assy, grp=g, part=r.part, units=int(r.units), qty=int(r.qty),
                sheets=float(r.sheets), filler=is_filler(g, t), pull_from=r.pull_from, thk=float(t), **s_)


def _finish(bk):
    """(Re)compute a block's figures from its rows + bins."""
    R, bins, SW, SH = bk['rows'], bk['bins'], bk['W'], bk['H']
    exp, by_area, one = expected_sheets([(x.L, x.W, x.area, x.qty) for x in R.itertuples()], SW, SH, bk['U'])
    lay = collections.OrderedDict()
    for b_ in bins: lay.setdefault(b_.signature(), [b_, 0])[1] += 1
    net = round(float(R.sheets.sum()), 2); issue = math.ceil(net - 1e-6)
    rev = []     # Review rule (README): plan below expected, or plan above expected by more than max(1, 10%), or raised to the drawing
    if bk.get('raised'): rev.append(f"plan raised {bk['raised'][0]:.2f} -> {bk['raised'][1]} sheets: the drawn nest needs {bk['raised'][1]} (D039)")
    if bk.get('drawing_need'): rev.append(f"drawing needs {bk['drawing_need'][1]} sheets for the own parts (plan {bk['drawing_need'][0]:.2f}): the extra sheet space is filled by pull-ahead, not by a raise (D039 / D045)")
    if issue < exp: rev.append(f'plan {issue} below expected {exp}: check ERP sheets/unit or missing drawing parts')
    elif issue - exp > max(1, 0.10 * exp): rev.append(f'plan {issue} above expected {exp} by more than 10%: check ERP sheets/unit')
    if bk.get('cap_exceeded'): rev.append(f"SHEET LIMIT zero_extra: the drawing needs {bk['cap_exceeded'][1]} sheets, the issue stays {bk['cap_exceeded'][0]} - not releasable (hard cap)")
    elif len(bins) > issue: rev.append(f'DRAWING {len(bins)} > ISSUE {issue}')
    if net <= 0.10: rev.append(f'small block ({net:.2f} sheet): cut from a remnant if one is in stock')
    if bk.get('engine_note'): rev.append(bk['engine_note'])
    bk.update(lay=list(lay.values()), net=net, patterns=NP.programs_in(bins), issue=issue, expected=exp, by_area=by_area, one_per_sheet=one, review=rev,
              bad=(nsa.check if any(getattr(p_, 'geom', None) is not None for b_ in bins for p_ in b_.placed) else ne.check)(bins, {int(x.rid): int(x.qty) for x in R.itertuples()}),
              util=(sum(b_.used() for b_ in bins) / (len(bins) * SW * SH)) if bins else 0.0, true_area=float((R.area * R.qty).sum()))
    return bk


# Test switch (Beda 02-12): NEST_SPARROW_DAYS='first' -> true shapes only on the first plan day, other days rectangles
# (same inputs -> same plan still holds). Unset = every day.
_sd = os.environ.get('NEST_SPARROW_DAYS', '').strip()
SPARROW_DAYS = None if not _sd else set(x.strip() for x in _sd.split(','))
_FIRST_DAY = ['']
# D058: NR19 nest_workers (0 = all CPU cores), NR20 sparrow_skip_at_bound
NEST_WORKERS = int(float(_NRP.get('nest_workers', 0))) or (os.cpu_count() or 1)
NEST_WORKERS = int(os.environ.get('NEST_WORKERS', NEST_WORKERS))
SKIP_AT_BOUND = str(_NRP.get('sparrow_skip_at_bound', 'yes')).strip().lower() in ('yes', '1', 'true')


def _nest(lib, d, mch, mt, t, sz, blk, fast=False):
    """fast=True: rectangles only (used by the D045 cost test, which only compares the next days' sheets before / after a pull)."""
    SW, SH = [int(x) for x in sz.split('x')]
    R = pd.DataFrame([_row(lib, r, t) for r in blk.itertuples()])
    U, usrc = lib.util(mt, t, sz)
    note = globals().get('_NS_ERR', ''); sp = None
    edge = _edge_for(R, SW, SH); m0 = ne.MARGIN; ne.MARGIN = edge          # D061: sheets of this block keep this edge (Bin.m)
    try:
        bins = _rect(R, SW, SH)
        if _want_sparrow(d, R, SW, SH, len(bins), fast):  # true shapes; kept below only if they need no more sheets than rectangles
            try:
                sp = nsa.nest_rows(R, SW, SH, lib.O, _cfg(edge))
            except Exception as e:                   # never lose a block: rectangles instead, flagged for review
                note = f'true-shape nest failed ({type(e).__name__}: {str(e)[:90]}): drawn with rectangles'
    finally:
        ne.MARGIN = m0
    if sp is not None:                           # best of both, deterministic: fewer sheets wins, tie -> true shapes
        if len(sp) <= len(bins): bins = sp     # (rectangles winning is normal for box-shaped parts: no Review flag)
    if not fast:                                 # D164: the operator's own programs first, kept if no more sheets
        try:
            bins = _patterns_first(lib, R, SW, SH, edge, bins, lambda S: _engine(lib, d, S, SW, SH, edge))
        except NM.NestTimeout:                   # D168: no load-dependent choice: the engine nest stays, flagged (-> Review)
            note = (note + '; ' if note else '') + 'Nestbolt safety time limit in the operator pattern reuse (D168): re-run on an idle PC'
        except Exception as e:
            note = (note + '; ' if note else '') + f'operator pattern reuse failed ({type(e).__name__}: {str(e)[:60]})'
    choice = None
    if NM_KS and not fast and not IN_LOOP:      # D072: unit-repeat layouts vs this hybrid layout (nest_mode)
        bins, choice = _repeat(lib, d, R, SW, SH, edge, bins)
        if choice['sheets'] > choice['sheets_hybrid']:
            note = (note + '; ' if note else '') + f"{choice['note']}: +{choice['sheets'] - choice['sheets_hybrid']} sheet(s) over the hybrid nest for {choice['programs_hybrid'] - choice['programs']} fewer cutting programs (D072)"
        if choice.get('flag'): note = (note + '; ' if note else '') + choice['flag']
    if edge != ne.MARGIN: note = (note + '; ' if note else '') + f'sheet edge {edge:g} mm (NR23): a part does not fit with {ne.MARGIN:g} mm (D061)'
    return _finish(dict(day=d, machine=mch, mat=mt, thk=float(t), size=sz, W=SW, H=SH, rows=R, bins=bins, U=U, usrc=usrc, engine_note=note, edge=edge, nest_choice=choice))


# ------------------------------------------------------------------ D072 unit-repeat layouts + cut path
def _sub(R, pcs, k):
    """Block rows restricted to {rid: pcs}; units = k (a kit of k units), 0 (mixed rest: all loose) or None (unchanged)."""
    S = R[R.rid.isin(list(pcs))].copy(); S['qty'] = S.rid.map(pcs).astype(int)
    if k is not None: S['units'] = int(k)                     # None: units as in the block (D164 rest after the programs)
    return S.reset_index(drop=True)


def _nrect(S, SW, SH, edge):
    """rectangle nest of rows S with the block's edge (ne.MARGIN restored)."""
    m0 = ne.MARGIN; ne.MARGIN = edge
    try: return _rect(S, SW, SH)
    finally: ne.MARGIN = m0


def _engine(lib, d, S, SW, SH, edge):
    """Same per-block rule as _nest: rectangles vs true shapes (hybrid), fewer sheets wins, tie -> true shapes. Errors raise."""
    b = _nrect(S, SW, SH, edge); sp = None
    if _want_sparrow(d, S, SW, SH, len(b)): sp = nsa.nest_rows(S, SW, SH, lib.O, _cfg(edge))
    return sp if sp is not None and len(sp) <= len(b) else b


def _solve(lib, d, S, SW, SH, edge, engine=None):
    """_engine (or the engine given: _cached_engine of the look-ahead), with the D164 operator programs first when that
    needs no more sheets."""
    eng = lambda X: (engine or _engine)(lib, d, X, SW, SH, edge)
    return _patterns_first(lib, S, SW, SH, edge, eng(S), eng)


def _covered(lib, R, SW, SH, edge, min_fill=0.0):
    """D164 nest_patterns.cover of the block -> (operator program sheets, rows left for the engine or None). Off with
    rectangles only (no true shapes to cut) and inside the D039 loop."""
    if not TRUE_SHAPES or IN_LOOP: return [], None
    pb, rest = NP.cover(R, SW, SH, edge, ne.GAP, outlines=lib.O, min_fill=min_fill)
    return pb, (_sub(R, rest, None) if rest else None)


def _can_win(pb, S, SW, SH, n_alone):
    """the program sheets + an area lower bound of the rest can still need no more sheets than the engine alone."""
    rest = 0 if S is None else math.ceil(float((S.area * S.qty).sum()) / (SW * SH) - 1e-6)
    return len(pb) + rest <= n_alone


def _patterns_first(lib, R, SW, SH, edge, alone, rest):
    """D164: the operator's programs that fit the block (nest_patterns.cover) + rest(rows the programs leave) -> sheets, if
    that needs no more sheets than without the programs (`alone`, its bins), else `alone`. D177: when they need more,
    once again with only the programs whose sheet is filled at least as well as `alone` fills its sheets on average
    (the operator's last sheet with a few pieces is not a program to repeat). rest = _engine in the build, rectangles
    in the rough preview (D174). Pattern sheets carry .program (nest_blocks.csv)."""
    least = 0.0
    for _ in range(2):
        pb, S = _covered(lib, R, SW, SH, edge, least)
        if not pb: break
        if _can_win(pb, S, SW, SH, len(alone)):
            bins = pb + (rest(S) if S is not None else [])
            if len(bins) <= len(alone): return bins
        least = float((R.area * R.qty).sum()) / (len(alone) * SW * SH) if alone else 0.0
        if min(b.fill for b in pb) >= least: break              # nothing to leave out
    return alone


def _relabel(bins, f):
    for b in bins:
        for p in b.placed: p.key = f(int(p.key))
    return bins


def _polys(R, bins, O):
    """Cut contours per sheet: the true placed shape, else the library outline in its rectangle (as drawn), else the rectangle."""
    from shapely.geometry import Polygon, box
    RO = dict(zip(R.rid.astype(int), R.outline)); out = []
    for b in bins:
        ps = []
        for p in b.placed:
            g = getattr(p, 'geom', None)
            if g is None:
                o = O.get(RO.get(int(p.key))) if isinstance(RO.get(int(p.key)), str) else None
                if o and len(o.get('outer', [])) > 2:
                    f, _ = _xf(o, p.x, p.y, p.w, p.h)
                    g = Polygon(f(o['outer']), [f(h) for h in o.get('holes', []) if len(h) > 2]).buffer(0)
                else:
                    g = box(p.x, p.y, p.x + p.w, p.y + p.h)
            ps.append(g)
        out.append(ps)
    return out


def _gsig(R):
    """Geometric sheet signature (cutting program): parts by geometry (outline, L, W), not by row / MO, + positions."""
    gid = {int(x.rid): (x.outline if isinstance(x.outline, str) else '', round(float(x.L), 1), round(float(x.W), 1)) for x in R.itertuples()}
    return lambda b: tuple(sorted((gid[int(p.key)], round(p.x, 1), round(p.y, 1), round(p.w, 1), round(p.h, 1), ne.geo_sig(p)) for p in b.placed))


def _measure(name, bins, R, lib, short):
    sig = _gsig(R)
    return dict(name=name, bins=bins, sheets=len(bins), programs=NM.programs([sig(b) for b in bins]),
                net_mm=(NM.cut_metrics(_polys(R, bins, lib.O))['net_mm'] if short else None))


def _kit_search(lib, d, R, SW, SH, edge, base_sheets, short, err, engine=None):
    """D163 kit size search of the block rows R (nest_modes.search_kit) whose hybrid layout needs base_sheets -> every
    repeat layout it nests, best first [_measure dict + kits, k]. A layout that cannot be nested leaves its note in the
    list err. engine: as _solve."""
    solved = {}; rows = R.to_dict('records')

    def solve(pcs, kk):                          # a kit of an unchanged unit type is solved once for every K of the search
        key = (tuple(sorted(pcs.items())), kk)
        if key not in solved: solved[key] = _solve(lib, d, _sub(R, pcs, kk), SW, SH, edge, engine)
        return solved[key]

    def layout(k, k_main):
        """k = units per kit (int, or {model: K} of the D163 search); k_main = the main unit type's K (its name)."""
        name = f'unit_repeat_{k_main}'; P = NM.plan_repeat(rows, k)
        if not P['kits']: return None
        try:
            sb = NM.compose(P, solve, _relabel)
        except (NM.NestTimeout, _Missing): raise   # D168: voids the whole search (_repeat); D182: a nest to solve first
        except Exception as e:                   # a kit that cannot be nested -> that repeat layout is not a candidate
            err.append(f'{name} failed ({type(e).__name__}: {str(e)[:60]})'); return None
        c = _measure(name, sb, R, lib, short); c['kits'] = len(P['kits']); c['k'] = k_main; return c

    return NM.search_kit(rows, SW * SH, layout, NM_KS, **NM.search_opts(NSET, base_sheets))[1]


def _repeat(lib, d, R, SW, SH, edge, bins):
    """D072 nest_mode: the hybrid layout `bins` vs the unit-repeat layouts of the block (_kit_search: fixed K of
    unit_repeat_1 / _2, or D163 the kit size searched; hybrid_repeat weighs every layout nested, nest_modes.search_opts;
    D180 repeat_first keeps the hybrid when it needs fewer sheets with not more programs, nest_modes.choose).
    -> (chosen bins, choice dict for nest_blocks.csv)."""
    short = NSET['cut_path'] == 'short'
    base = _measure('hybrid', bins, R, lib, short); err = []
    cap = math.ceil(round(float(R.sheets.sum()), 2) - 1e-6) if HARD_CAP else None     # the plan's own issue (zero_extra)
    flag = ''
    try:
        cands = _kit_search(lib, d, R, SW, SH, edge, base['sheets'], short, err)
    except NM.NestTimeout:                       # D168: a kit that timed out may have won on an idle PC: no load-dependent
        cands = []                               # choice, the hybrid layout is kept and the block is flagged (-> Review)
        flag = 'Nestbolt safety time limit in the kit search (D168): repeat layouts dropped, re-run on an idle PC'
    c, why = NM.choose(base, cands, dict(NSET, issue_cap=cap) if cap is not None else NSET)
    note = why or ('hybrid (kit search voided, D168)' if flag else 'hybrid' if cands else 'hybrid (no whole units to repeat)')
    if err: note += ' [' + '; '.join(err) + ']'
    ch = dict(layout=c['name'], sheets=c['sheets'], programs=c['programs'], sheets_hybrid=base['sheets'], programs_hybrid=base['programs'],
              net_mm=c['net_mm'], net_mm_hybrid=base['net_mm'], note=note,
              flag=flag,
              cands='; '.join(f"{x['name']} {x['sheets']}/{x['programs']}" for x in cands))
    return c['bins'], ch


def _cfg(edge):
    """Sparrow config of a block: NR16/17/21 + NR01 gap + the block's edge (cache key includes gap and edge)."""
    if edge == _NSCFG.edge: return _NSCFG
    import copy as _c
    c = _c.copy(_NSCFG); c.edge = edge; return c


_RECTS = {}                      # D181: the rectangle nests of this process, by all that _rect_solve reads -> pickled sheets


def _rect(R, SW, SH):
    """Rectangle nest of the rows, solved once per process (D181): the build asks for the same rows again and again (prefetch,
    block nest, repeat layouts, pull-ahead cost tests) and the release check builds twice; the rectangle engine is a pure
    function of the key (rows in order, sheet, gap, edge). Every call gets its own copy of the sheets (callers add pieces
    to them). Nothing is kept between processes: the release check's re-run (item 10) nests again."""
    k = (tuple(R[['rid', 'model', 'L', 'W', 'qty', 'units', 'filler']].itertuples(index=False, name=None)), SW, SH, ne.GAP, ne.MARGIN)
    if k not in _RECTS: _RECTS[k] = pickle.dumps(_rect_solve(R, SW, SH))
    return pickle.loads(_RECTS[k])               # pickle: several times faster than copy.deepcopy on sheets


def _rect_solve(R, SW, SH):
    """Rectangle engine (MaxRects): kits by model, part units loose, fillers last; all-mixed kept if fewer sheets."""
    whole = (~R.filler) & (R.units > 0) & (R.qty % R.units.clip(lower=1) == 0)
    kits = [([(int(x.rid), x.L, x.W, x.qty // x.units) for x in gm.itertuples()], int(u))
            for (_, u), gm in R[whole].groupby(['model', 'units'], sort=False)]
    bins = ne.nest_block(kits, SW, SH) if kits else []
    loose = [ne.Piece(int(x.rid), x.L, x.W) for x in R[(~whole) & (~R.filler)].itertuples() for _ in range(int(x.qty))]
    bins = ne.add_fillers(bins, loose, SW, SH)                 # part units (after a pull-ahead) are placed loose
    fill = [ne.Piece(int(x.rid), x.L, x.W) for x in R[R.filler].itertuples() for _ in range(int(x.qty))]
    bins = ne.add_fillers(bins, fill, SW, SH)                  # R2: fillers last, into free space first
    if kits:                                                   # all main parts mixed (no kit repeat) if that needs fewer sheets
        mixed = [ne.Piece(int(x.rid), x.L, x.W) for x in R[~R.filler].itertuples() for _ in range(int(x.qty))]
        alt = ne.add_fillers(ne.pack(mixed, SW, SH), fill, SW, SH)
        if len(alt) < len(bins): bins = alt
    return bins


def _want_sparrow(d, R, SW, SH, n_rect, fast=False):
    """D058: true shapes only where they can still save a sheet. Rectangles already at the true-area bound
    ceil(sum(true area x qty) / sheet area) cannot be beaten, so Sparrow is skipped there (same sheets, minutes saved)."""
    if not TRUE_SHAPES or fast: return False
    if ENGINE == 'hybrid' and IN_LOOP: return False             # D060: rectangles inside the D039 loop, hybrid once after it
    if not (SPARROW_DAYS is None or d in SPARROW_DAYS or (SPARROW_DAYS == {'first'} and d == _FIRST_DAY[0])): return False
    lb = math.ceil(float((R.area * R.qty).sum()) / (SW * SH) - 1e-9)
    return not (SKIP_AT_BOUND and n_rect <= max(lb, 1))


PREFETCH_KITS = 2      # D163: searched kit sizes per block solved ahead in parallel (unit_repeat_best, repeat_first; hybrid_repeat: all)


class _Missing(Exception):
    """a true-shape nest that is not in the cache (raised by _cached_engine while _solve_ahead looks ahead); .rows = its rows."""
    def __init__(self, rows): super().__init__('true-shape nest not solved yet'); self.rows = rows


def _true_job(lib, d, S, SW, SH, edge):
    """(cache file, pieces, worker job) of rows S when their true-shape nest still has to be solved, else None."""
    cfg = _cfg(edge)
    if not _want_sparrow(d, S, SW, SH, len(_nrect(S, SW, SH, edge))): return None
    pth = nsa.cache_path(S, SW, SH, lib.O, cfg)
    if os.path.exists(pth): return None
    O = {k: lib.O[k] for k in S.outline.dropna().unique() if k in lib.O}
    return pth, int(S.qty.sum()), (S, SW, SH, O, cfg)             # each job carries its own cfg (edge, D061)


def _cached_engine(lib, d, S, SW, SH, edge):
    """_engine that never solves: a true-shape nest that is not in the cache raises _Missing(rows)."""
    if _true_job(lib, d, S, SW, SH, edge): raise _Missing(S)
    return _engine(lib, d, S, SW, SH, edge)


def _ahead(lib, d, R, SW, SH, edge):
    """Every nest _nest will ask for on the block rows R, in its order, from the cache alone: _Missing(rows) at the first
    one that is not solved yet. The kit search goes by sheets and programs only, so the cut length is not measured."""
    bins = _solve(lib, d, R, SW, SH, edge, _cached_engine)
    if NM_KS and not IN_LOOP: _kit_search(lib, d, R, SW, SH, edge, len(bins), False, [], _cached_engine)


def _worker(q, w):
    """worker process number w on the job folder q (nest_worker.py)."""
    import subprocess, sys                       # stdin = a pipe held by this build: the worker stops when it closes
    return subprocess.Popen([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'nest_worker.py'), q, str(w)],
                            stdin=subprocess.PIPE)


def _prefetch(lib, d, groups):
    """D058: the true-shape solves of one day's blocks are independent -> run them in parallel worker processes first
    (nest_worker.py; results land in the content-hash cache NEST_CACHE); the sequential build then reads the same results
    from the cache. Same inputs -> same plan: each solve has its own fixed seed + budget, order does not matter."""
    if not TRUE_SHAPES or NEST_WORKERS <= 1: return
    jobs, blocks = {}, []                        # cache file -> (pieces, worker job); (block rows, SW, SH, edge)

    def ask(S, SW, SH, edge):
        j = _true_job(lib, d, S, SW, SH, edge)
        if j: jobs.setdefault(j[0], j[1:])

    for (mch, o_, mt, t, sz), blk in groups:
        SW, SH = [int(x) for x in sz.split('x')]
        R = pd.DataFrame([_row(lib, r, t) for r in blk.itertuples()])
        edge = _edge_for(R, SW, SH); frames = [R]; blocks.append((R, SW, SH, edge))
        if NM_KS and not IN_LOOP:                # D072: the kit + rest nests of the unit-repeat layouts are solved in parallel too
            rows = R.to_dict('records'); nr = len(_nrect(R, SW, SH, edge))
            _, plan = NM.kit_plan(rows, SW * SH, NM_KS, always=NM.search_opts(NSET, nr).get('always', ()), spares=False)
            for k, _ in plan[:None if NSET['nest_mode'] == 'hybrid_repeat' else PREFETCH_KITS]:   # D163: as _repeat will nest them
                P = NM.plan_repeat(rows, k)
                if not P['kits']: continue
                frames += [_sub(R, pcs, kk) for pcs, kk in [(x['canon'], x['k']) for x in P['kits']] + ([(P['rest'], 0)] if P['rest'] else [])]
        for F in frames:
            ask(F, SW, SH, edge)
            pb, S = _covered(lib, F, SW, SH, edge)      # D164: the rest after the operator programs, when _patterns_first can keep it
            if pb and S is not None and _can_win(pb, S, SW, SH, len(_nrect(F, SW, SH, edge))): ask(S, SW, SH, edge)
    if jobs: _solve_ahead(lib, d, jobs, blocks)


def _solve_ahead(lib, d, jobs, blocks, poll=0.2):
    """D182: the worker processes take their jobs from one folder, the biggest job still waiting first (before: a fixed
    share per worker, so one worker could still hold two jobs while the others had none). jobs = {cache file: (pieces,
    worker job)} known before any solve; blocks = [(block rows, SW, SH, edge)].
    A nest that depends on the result of another one is not known before that one is solved (the rest after the operator
    programs of D164 / D177 goes by the sheets of the nest alone; the kit sizes after the first PREFETCH_KITS go by the
    layouts before them), and used to be solved alone by the build after all the others: when the job a block waits for
    is done, the block's nests are asked for on the cache alone (_ahead) and the first one missing is queued at once.
    Nothing here changes a result: a solve is a function of its job only, and what is not solved here (a job that failed
    in its worker, a folder that cannot be read) is solved by the build itself, as before."""
    import pickle, shutil, tempfile, time
    q = tempfile.mkdtemp(prefix='nestjobs_'); name, procs = {}, []

    def put(pth, pcs, job):                      # one file per job; the file names sort biggest first
        name[pth] = f'{10 ** 7 - pcs:08d}_{os.path.basename(pth)[:-4]}'; f = os.path.join(q, name[pth])
        with open(f + '.tmp', 'wb') as fh: pickle.dump(job, fh)
        os.replace(f + '.tmp', f + '.job')        # whole file or no file: a worker never reads half a job
        if len(procs) < min(NEST_WORKERS, len(name)): procs.append(_worker(q, len(procs)))

    wait = dict.fromkeys(range(len(blocks)))     # block -> the job it waits for (None: not looked at yet)
    try:
        for pth, j in jobs.items(): put(pth, *j)
        while any(p.poll() is None for p in procs):
            busy, ended = set(), set()                             # jobs waiting or being solved / ended (.done, .fail), by file name
            for f in os.listdir(q):
                b, run, w = f.rpartition('.run')
                if run and procs[int(w)].poll() is not None: os.replace(os.path.join(q, f), os.path.join(q, b + '.fail')); ended.add(b)   # its worker died
                elif run or f.endswith('.job'): busy.add(b or f[:-4])
                elif f.endswith(('.done', '.fail')): ended.add(f[:-5])
            for i, pth in list(wait.items()):
                if name.get(pth) in busy: continue
                try:
                    _ahead(lib, d, *blocks[i]); del wait[i]
                except _Missing as m:
                    j = _true_job(lib, d, m.rows, *blocks[i][1:])
                    if not j: continue                             # solved a moment ago: looked at again next round
                    if j[0] not in name: put(*j); busy.add(name[j[0]])
                    if name[j[0]] in ended: del wait[i]            # its job ended and left no nest (it failed): left to the build
                    else: wait[i] = j[0]
                except OSError: raise
                except Exception:                                  # e.g. a cached layout that fails S4: left to the build
                    del wait[i]
            if not wait and not busy: break
            time.sleep(poll)
    except OSError as e:                         # the job folder cannot be read / written: the build solves what is left
        print(f'nesting: parallel solves stopped ({type(e).__name__}: {str(e)[:80]}); the build solves the rest itself')
    finally:
        try: open(os.path.join(q, 'stop'), 'w').close()
        except OSError: pass
        for p in procs: p.wait()
        shutil.rmtree(q, ignore_errors=True)


def _std_parts():
    """D036 priority 1 = a part whose OWN design code is a standard/shared drawing (no model id in the code, e.g. 024-000xx,
    027-, 045-, 049-, 118-). (model, plan group, part name) keys from tx_cut_parts.csv."""
    P = pd.read_csv(os.path.join(LIB, 'tx_cut_parts.csv'))
    c = P[~P.design_code.astype(str).str.contains(r'\d{5}E\d\dM\d\d|\d{5}E\d\dD\d\d', regex=True) & P.design_code.notna()]
    return {(r.model_id, r.plan_group, norm(r.part_name)) for r in c.itertuples()}


def _raise(bk, W, load):
    """D039: the drawn nest needs more sheets than the plan figure -> the block's rows are raised so the block total = drawn
    sheets (extra shared by true part area). Minutes and std sheets scale with the sheets. Recorded in bk['raised']."""
    R = bk['rows']; target = len(bk['bins']); old = round(float(R.sheets.sum()), 2)
    wt = (R.area * R.qty).astype(float) * (R.pull_from == '').astype(float)      # pulled rows keep their own share (D045)
    wt = wt / wt.sum() if wt.sum() > 0 else pd.Series(1.0 / len(R), index=R.index)
    new = [round(float(s0) + (target - old) * float(w_), 2) for s0, w_ in zip(R.sheets, wt)]
    diff = round(target - sum(new), 2); j = max(range(len(new)), key=lambda i: (new[i], -i)); new[j] = round(new[j] + diff, 2)
    for (ix, r), s1 in zip(R.iterrows(), new):
        i0 = W.index[W.rid == int(r.rid)][0]; s0 = float(W.at[i0, 'sheets']); k = s1 / s0 if s0 > 0 else 1.0
        for c_ in ('std', 'min'):
            if c_ in W.columns and pd.notna(W.at[i0, c_]):
                if c_ == 'min': load[(bk['day'], bk['machine'])] = load.get((bk['day'], bk['machine']), 0.0) + float(W.at[i0, c_]) * (k - 1)
                W.at[i0, c_] = float(W.at[i0, c_]) * k
        W.at[i0, 'sheets'] = s1; R.at[ix, 'sheets'] = s1
    bk['raised'] = (old, target); _finish(bk)


def _final(net, drawn):
    """Sheets a block finally carries: the drawn sheets if they are above ceil(net) (D039), else the net figure."""
    return float(drawn) if drawn > math.ceil(round(net, 2) - 1e-6) else float(net)


def _pull_wide(d, di, days, dbl, W, lib, STD, load, ledger, nxt):
    """D045 (Beda 01-12, replaces the 'last sheet only' part of D036): the FREE SPACE of every drawn sheet of the day
    (all blocks of that material + thk + sheet size, emptiest sheets first) takes parts of the same material + thk + sheet
    size from the rest of the week (D049 / NR18). Which pieces (NR31 pull_scope, D167): same model on the same sheet first,
    then fillers; or (any) standard/shared design, then the same models, then any other model, earlier day first; bigger parts first. A piece moves only if it fits in the free space, the day's sheets to issue do not go up
    (issue = max(ceil(net), drawn)), Bodor stays <= 22 h and its own day keeps >= its net area. Pulled pieces are a
    'pull-ahead from <day>' row, deducted from their own day."""
    Wi = W.set_index('rid')
    for b_ in dbl:
        b_['issue0'] = max(b_['issue'], len(b_['bins']))
        mins = float(Wi.loc[list(b_['rows'].rid), 'min'].sum()) if 'min' in W.columns else 0.0
        b_['mps'] = mins / max(float(b_['rows'].sheets.sum()), 1e-6)
    for m_ in set(b_['machine'] for b_ in dbl):     # day load as it will be AFTER the D039 raise (drawn sheets), so pulls never push it over 22 h
        load[(d, m_)] = sum(_final(b_['net'], len(b_['bins'])) * b_['mps'] for b_ in dbl if b_['machine'] == m_)
    for (mt, t, sz) in dict.fromkeys((b_['mat'], b_['thk'], b_['size']) for b_ in dbl):
        ix = [i for i, b_ in enumerate(dbl) if (b_['mat'], b_['thk'], b_['size']) == (mt, t, sz) and b_['bins']]
        if not ix: continue
        # transactional: pull on copies, keep only if the source days' sheets to issue (incl. D039 drawn) do not go up
        Wc = W.copy(); grpc = [copy.deepcopy(dbl[i]) for i in ix]; loadc = dict(load); ledc = []
        nxt2 = _pull_key(d, di, days, mt, t, sz, grpc, Wc, lib, STD, loadc, ledc, nxt)
        if not ledc: continue
        def cost(X):
            c = 0
            for (dd, mch), blk in X[X.day.isin(_horizon(days, di)) & (X.mat == mt) & ((X.thk - t).abs() < 1e-6) & (X['size'] == sz) & (X.qty > 0)].groupby(['day', 'machine'], sort=True):
                b_ = _nest(lib, dd, mch, mt, t, sz, blk, fast=True); c += max(b_['issue'], len(b_['bins']))
            return c
        if cost(Wc) > cost(W): continue
        W = Wc
        for i, b_ in zip(ix, grpc): dbl[i] = b_
        load.clear(); load.update(loadc); ledger.extend(ledc); nxt = nxt2
    return nxt, W


def pull_rank(model, grp, t, block_models, std=False):
    """D167 / NR31: priority of a later-day piece for the free space of a block -> 1 standard/shared, 2 same model,
    3 other model, 4 filler (lower first), or None = not pulled. same_model_fillers: a model of the block (2, only into a
    sheet that holds that model: needs_sheet) or a filler (4, any sheet, whatever its model); any: the D045 order 1 / 2 / 3."""
    if PULL_SCOPE == 'any': return 1 if std else (2 if model in block_models else 3)
    return 4 if is_filler(grp, t) else (2 if model in block_models else None)     # a filler goes on any sheet


def needs_sheet(rank):
    """D167: a same-model pull goes only into a sheet that already holds that model (one model per sheet)."""
    return rank == 2 and PULL_SCOPE != 'any'


def sheet_models(bins, model_of, main):
    """models of the main (not filler) pieces on each sheet -> [set]; a pulled filler does not open its model's sheet."""
    return [{model_of(p.key) for p in b.placed if main(p.key)} for b in bins]


def _pull_key(d, di, days, mt, t, sz, grp, W, lib, STD, load, ledger, nxt):
    if True:
        models = set(m for b_ in grp for m in b_['rows'][b_['rows'].pull_from == ''].model)
        src = W[W.day.isin(_horizon(days, di)) & (W.mat == mt) & ((W.thk - t).abs() < 1e-6) & (W['size'] == sz) & (W.pull_from == '') & (W.qty > 0)]
        cl = []
        for r in src.itertuples():
            g_ = group_of(r)
            nm_ = norm(re.sub(r'\s*\(\d+(?:\.\d+)?×\d+(?:\.\d+)?\)$', '', base_part(r.part)))
            k = pull_rank(r.model, g_, t, models, (r.model, r.assy, nm_) in STD)
            if k is None: continue
            sh = lib.shape(r, g_)               # any (D045): nearest day first; same_model_fillers (D167): same model first
            key = (days.index(r.day), k) if PULL_SCOPE == 'any' else (k, days.index(r.day))
            cl.append((key + (-(sh['L'] * sh['W']), int(r.rid)), r, k, sh))
        for _, r, k, s_ in sorted(cl, key=lambda x: x[0]):
            for bk in sorted(grp, key=lambda b_: (-sum(b_['W'] * b_['H'] - x.used() for x in b_['bins']), b_['machine'])):
                i0 = W.index[W.rid == r.rid][0]; q0 = int(W.at[i0, 'qty'])
                if q0 <= 0: break
                sh0 = float(W.at[i0, 'sheets']); share = sh0 / q0; mpp = float(W.at[i0, 'min'] or 0) / q0 if 'min' in W.columns else 0.0
                has_net = 'net' in W.columns and pd.notna(W.at[i0, 'net']); net_pc = float(W.at[i0, 'net']) / q0 if has_net else 0.0
                order = sorted(range(len(bk['bins'])), key=lambda i: (bk['bins'][i].used(), i))
                if needs_sheet(k):                   # D167: only the sheets that hold this model
                    R_ = bk['rows']; mo_ = dict(zip(R_.rid.astype(int), R_.model)); fl_ = dict(zip(R_.rid.astype(int), R_.filler))
                    on_ = sheet_models(bk['bins'], lambda key: mo_.get(int(key)), lambda key: not fl_.get(int(key), True))
                    order = [i for i in order if r.model in on_[i]]
                trial = {}; n = 0; drawn = len(bk['bins']); ld = load.get((d, bk['machine']), 0.0)
                rest = None                                                                           # (n, trial) to fall back to if 'take all' fails
                while n < q0:
                    ps = max(0.01, round(share * (n + 1), 2), math.ceil(net_pc * (n + 1) * 100 - 1e-6) / 100)
                    net2 = round(bk['net'] + ps, 2)
                    if max(math.ceil(net2 - 1e-6), drawn) > bk['issue0']: break                       # sheets to issue must not go up
                    add = (_final(net2, drawn) - _final(bk['net'], drawn)) * bk['mps']
                    if ld + add > BODOR_MIN + 1e-6: break                                             # no hours limit (D074)
                    if rest is None and n + 1 < q0 and round(sh0 - ps, 2) + 1e-9 < max(0.01, net_pc * (q0 - n - 1)):
                        # own day would keep less than its net area: no straggler left behind - take ALL remaining pieces or stop here
                        rest = (n, {i: copy.deepcopy(b_) for i, b_ in trial.items()})
                    placed = False
                    for i in order:
                        b_ = trial.get(i) or bk['bins'][i]
                        f = b_.find(s_['L'] + ne.GAP, s_['W'] + ne.GAP)
                        if f:
                            if i not in trial: trial[i] = copy.deepcopy(bk['bins'][i]); b_ = trial[i]
                            b_.put(nxt, *f[1:]); placed = True; break
                    if not placed: break
                    n += 1
                if rest is not None and n < q0: n, trial = rest                                     # 'take all' failed: keep the part before the straggler point
                if not n: continue
                ps = max(0.01, round(share * n, 2), math.ceil(net_pc * n * 100 - 1e-6) / 100)
                add = (_final(round(bk['net'] + ps, 2), drawn) - _final(bk['net'], drawn)) * bk['mps']
                for i, b_ in trial.items(): bk['bins'][i] = b_
                load[(d, bk['machine'])] = load.get((d, bk['machine']), 0.0) + add
                load[(r.day, r.machine)] = load.get((r.day, r.machine), 0.0) - mpp * n
                new = W.loc[i0].copy()
                new['day'] = d; new['machine'] = bk['machine']; new['qty'] = n; new['units'] = 0; new['sheets'] = ps
                new['units_src'] = int(W.at[i0, 'units'])      # D068: units of the source row (day_units)
                new['pull_from'] = r.day; new['rid'] = nxt; new['part'] = f'{r.part} - pull-ahead from {r.day}'
                for c_ in ('net', 'floor', 'min', 'std'):
                    if c_ in W.columns and pd.notna(W.at[i0, c_]):
                        new[c_] = float(W.at[i0, c_]) * n / q0; W.at[i0, c_] = float(W.at[i0, c_]) * (q0 - n) / q0
                W.at[i0, 'qty'] = q0 - n; W.at[i0, 'sheets'] = round(sh0 - ps, 2) if q0 > n else 0.0
                W.loc[len(W)] = new
                ledger.append(dict(to_day=d, from_day=r.day, machine=bk['machine'], material=mt, thk_mm=t, sheet=sz, model=r.model, so=r.so, mo=r.mo,
                                   assy=r.assy, part=r.part, pieces=n, sheets=ps, priority={1: 'standard/shared', 2: 'same model', 3: 'other model', 4: 'filler'}[k],
                                   rid_from=int(r.rid), rid_to=nxt, units_src=int(new['units_src'])))
                A = pd.DataFrame([W.iloc[-1]]); A['rid'] = A.rid.astype(int)
                bk['rows'] = pd.concat([bk['rows'], pd.DataFrame([_row(lib, x, t) for x in A.itertuples()])], ignore_index=True)
                _finish(bk); nxt += 1
    return nxt


LEDGER_COLS = ['to_day', 'from_day', 'machine', 'material', 'thk_mm', 'sheet', 'model', 'so', 'mo', 'assy', 'part', 'pieces', 'sheets', 'priority',
               'rid_from', 'rid_to', 'units_src']      # the pull ledger of build(), also when nothing was pulled


def week_sched(S):
    """D184: the schedule of the plan that the days of S (sched.json, the days this build makes) are days of: sched_week.json of
    the working copy, written by make_demand only when the build makes some of the plan's days; else S itself."""
    return json.load(open('sched_week.json', encoding='utf-8')) if os.path.exists('sched_week.json') else S


def walk_days(days, made, pull):
    """D184: [(index, day)] of the plan's `days` to nest for the days `made`. With pull-ahead: every day up to the last one made
    (an earlier day takes pieces of the later ones); without it a day depends on its own rows only."""
    last = max((i for i, d in enumerate(days) if d in made), default=-1)
    return [(i, d) for i, d in enumerate(days) if d in made or (pull and i < last)]


def build(L, pull=False, days=None):
    """L = plan rows in day-sheet order. Returns (blocks, rows, pull ledger).
    days (D184, Beda 04-12: a day of a build is that day of the week plan): the days this build makes, when L holds more (the
    whole week). The week is nested day by day as always, up to the last of `days`, so every day made is exactly what the
    week build makes of it: it takes pieces of ANY later day of the week and has lost what the earlier days took. Returned:
    the blocks and rows of `days` only, and the ledger rows that touch them (a row whose to_day is outside `days` = pieces of
    a made day that an earlier day cuts). Without pull-ahead a day depends on its own rows only: the other days are skipped.
    pull=True: D045 wide pull-ahead (see _pull_wide): the free space of every drawn sheet of the day takes parts of the same
    material + thk + sheet size from the later days of the week (D049, nearest first); a pull is kept only if the day's sheets to issue, Bodor <= 22 h and the
    next days' sheets do not go up. Then D039: a block whose drawing needs more sheets than issued is raised to its drawing.
    Pulled pieces become a 'pull-ahead' row on day D and are deducted from their own day (nothing is cut twice).
    D068: a pull-ahead row carries 0 units (the unit stays on its scheduled day) and units_src = the units of its source row;
    source rows left with 0 pcs are dropped as before. day_units() counts a unit on its scheduled day from its own rows and,
    where all its pieces were pulled ahead, from the pull rows' units_src (unit cards = day tables = schedule, item 6)."""
    lib = library(); made = set(L.day if days is None else days); days = list(dict.fromkeys(L.day)); STD = _std_parts()
    _FIRST_DAY[0] = days[0] if days else ''
    W = L.copy().reset_index(drop=True); W['pull_from'] = ''; W['rid'] = range(len(W)); nxt = len(W); W['units_src'] = 0
    W['pc_area'] = [float(r.sheets) * int(r.size.split('x')[0]) * int(r.size.split('x')[1]) * U_DEFAULT / max(int(r.qty), 1) for r in W.itertuples()]
    ledger, blocks = [], []
    load = W.groupby(['day', 'machine'])['min'].sum().to_dict() if 'min' in W.columns else {}
    for di, d in walk_days(days, made, pull):
        groups = list(W[(W.day == d) & (W.qty > 0)].groupby(['machine', 'o', 'mat', 'thk', 'size'], sort=True))
        if d not in made and BODOR_MIN == float('inf'):
            # a day that is not made is nested only for what it takes from the later days: its blocks of a material + thk + size
            # that no later day has take nothing (legacy mode keeps them: the day's 22 h load reads every block)
            later = W[W.day.isin(_horizon(days, di)) & (W.pull_from == '') & (W.qty > 0)]
            keys = set(zip(later.mat, later.thk.astype(float).round(3), later['size']))
            groups = [g for g in groups if (g[0][2], round(float(g[0][3]), 3), g[0][4]) in keys]
        _prefetch(lib, d, groups)                # D058: parallel true-shape solves into the cache
        dbl = [_nest(lib, d, mch, mt, t, sz, blk) for (mch, o_, mt, t, sz), blk in groups]
        for bk in dbl: bk['net_own'], bk['drawn_own'] = bk['net'], len(bk['bins'])     # before any pull (release item 11 / review)
        if pull:
            nxt, W = _pull_wide(d, di, days, dbl, W, lib, STD, load, ledger, nxt)
        for bk in (dbl if d in made else []):   # D039: issued sheets >= drawn sheets (after the pulls); a day not made is not written
            if len(bk['bins']) > bk['issue'] and HARD_CAP:
                # sheet_limit zero_extra = a real cap on the sheets ISSUED (Beda 03-12, audit): never raised over the plan
                # figure; the block is flagged and the release check fails (drawn > issued) until the plan is changed
                bk['cap_exceeded'] = (bk['issue'], len(bk['bins'])); _finish(bk)
            elif len(bk['bins']) > bk['issue']: _raise(bk, W, load)
            elif not bk.get('raised') and bk['drawn_own'] > math.ceil(round(bk['net_own'], 2) - 1e-6):
                # the drawing needed more sheets than the own plan BEFORE any pull; pull-ahead filled that space instead of a raise
                bk['drawing_need'] = (round(bk['net_own'], 2), bk['drawn_own']); _finish(bk)
        if d in made: blocks += dbl
    W = W[(W.qty > 0) & W.day.isin(made)].copy()
    ledger = [x for x in ledger if x['to_day'] in made or x['from_day'] in made]
    for c_ in ('qty', 'units', 'rid', 'units_src'): W[c_] = W[c_].astype(int)
    for c_ in ('sheets', 'thk', 'L', 'W', 'net', 'floor', 'min'):
        if c_ in W.columns: W[c_] = pd.to_numeric(W[c_], errors='coerce')
    return blocks, W, pd.DataFrame(ledger, columns=LEDGER_COLS)


def day_units(L, d, ledger=None):
    """D068 units per (model, mo, assy) on day d for the day tables / release item 6: the units of the day's own rows, and for a
    unit whose pieces were ALL pulled ahead to an earlier day (no own row left), the units of its source rows (pull rows of
    that unit with pull_from == d carry them in units_src). ledger (D184) = the build's pull ledger, for a build that makes
    only some days of the week: a unit all cut on an earlier day that is not made has no row in L, its ledger rows have."""
    own = L[(L.day == d) & (L.pull_from.fillna('') == '' if 'pull_from' in L.columns else True)].groupby(['model', 'mo', 'assy']).units.max()
    pulled = ledger[ledger.from_day == d] if ledger is not None else L[L.pull_from == d] if 'units_src' in L.columns and 'pull_from' in L.columns else None
    if pulled is not None:      # the ledger has every pull row of L, and the pieces cut on a day that is not made
        pl = pulled.groupby(['model', 'mo', 'assy']).units_src.max()
        own = pd.concat([own, pl[~pl.index.isin(own.index)]]).sort_index()
    return own.astype(int)


def number(blocks, Lf):
    """Day-sheet numbering (All view): '#' = running row number per day in the order of the day sheet. Also the block tab names."""
    no = {}
    for d in dict.fromkeys(Lf.day):
        k = 0
        for _, blk in Lf[Lf.day == d].groupby(['machine', 'o', 'mat', 'thk', 'size'], sort=True):
            for r in blk.itertuples(): k += 1; no[int(r.rid)] = k
    ix = collections.Counter()
    order = {d: i for i, d in enumerate(dict.fromkeys(Lf.day))}
    for bk in sorted(blocks, key=lambda b_: (order[b_['day']], b_['machine'], ORDER_M.get(b_['mat'], 9), b_['thk'], b_['size'])):
        ix[bk['day']] += 1; bk['i'] = ix[bk['day']]
        bk['rows']['no'] = bk['rows'].rid.map(no).astype(int)
        mc = bk['machine'].replace('Bodor ', 'B')
        bk['tab'] = f"{bk['day'][:3]} N{bk['i']:02d} {mc} {MSHORT.get(bk['mat'], bk['mat'])}{bk['thk']:g} {bk['W']}x{bk['H']}"[:31]
        for b_ in bk['bins']:
            for p in b_.placed: p.key = no[p.key] if p.key in no else p.key
        bk['rows'] = bk['rows'].sort_values('no').reset_index(drop=True)
    blocks.sort(key=lambda b_: (order[b_['day']], b_['i']))
    return blocks


def placements(blocks):
    out = []
    for bk in blocks:
        RW = bk['rows'].set_index('no')
        for k, (b, n) in enumerate(bk['lay'], 1):
            for p in sorted(b.placed, key=lambda p: (p.key, p.x, p.y)):
                r = RW.loc[p.key]
                out.append(dict(day=bk['day'], block=bk['tab'], machine=bk['machine'], material=bk['mat'], thk_mm=bk['thk'], sheet=bk['size'],
                                layout=k, repeat=n, plan_row=int(p.key), model_id=r.model, assy=r.assy, group=r.grp, part=r.part,
                                L_mm=round(r.L, 1), W_mm=round(r.W, 1), x_mm=round(p.x, 6), y_mm=round(p.y, 6), w_mm=round(p.w, 6), h_mm=round(p.h, 6), rotated=int(p.rot),
                                geom_wkt=(shapely.to_wkt(p.geom, rounding_precision=6) if getattr(p, 'geom', None) is not None else ''),
                                filler=int(r.filler), outline_key=r.outline or '', shape_confidence=r.conf,
                                # the sheet's program id as set by nest_patterns.cover (not program_of): a sheet keeps its
                                # NR40 hairline (b.hairline) after a pull-ahead added pieces, and release check item 11 goes by this
                                operator_program=getattr(b, 'program', None) or '', angle_deg=getattr(p, 'angle', '')))
    df = pd.DataFrame(out)
    return df if TRUE_SHAPES else df.drop(columns=['geom_wkt', 'operator_program', 'angle_deg'], errors='ignore')   # rectangles: file unchanged


def remnants(blocks, min_side=None):
    """D040 / D045 (Beda 01-12: issued but not drawn = remnants, not returned to store). Two kinds per block:
    (1) 'full sheet': sheets issued above the drawn sheets (issue - drawn), kept whole;
    (2) 'offcut': free rectangles left on each drawn sheet, both sides >= NR13 (greedy: biggest first, no overlap).
    Every row has a stable id: <block tab>-L<layout>-<copy>-R<n>. Status 'available' until a later plan uses it."""
    ms = float(_NR['NR13']) if min_side is None else min_side
    out = []
    for bk in blocks:
        base = dict(day=bk['day'], block=bk['tab'], machine=bk['machine'], material=bk['mat'], thk_mm=bk['thk'], sheet=bk['size'])
        spare = int(bk['issue']) - len(bk['bins'])
        for j in range(max(spare, 0)):
            out.append(dict(remnant_id=f"{bk['tab']}-S{j + 1}", **base, kind='full sheet', layout=0, copy=0,
                            x_mm=0, y_mm=0, w_mm=bk['W'], h_mm=bk['H'], area_m2=round(bk['W'] * bk['H'] / 1e6, 3), status='available'))
        for k, (b, n) in enumerate(bk['lay'], 1):
            rects, c = [], copy.deepcopy(b)
            while True:
                cand = [(fw - ne.GAP, fh - ne.GAP, fx, fy) for (fx, fy, fw, fh) in c.free if min(fw - ne.GAP, fh - ne.GAP) >= ms]
                if not cand: break
                w, h, fx, fy = max(cand, key=lambda q: (q[0] * q[1], -q[3], -q[2]))
                rects.append((fx + c.m, fy + c.m, w, h)); c.put('R', fx, fy, w + ne.GAP, h + ne.GAP, False)   # c.m = this sheet's edge (D061)
            for cp in range(1, n + 1):
                for i, (x, y, w, h) in enumerate(rects, 1):
                    out.append(dict(remnant_id=f"{bk['tab']}-L{k}-{cp}-R{i}", **base, kind='offcut', layout=k, copy=cp,
                                    x_mm=round(x, 1), y_mm=round(y, 1), w_mm=round(w), h_mm=round(h), area_m2=round(w * h / 1e6, 3), status='available'))
            bk.setdefault('rem', {})[k] = rects
    cols = ['remnant_id', 'day', 'block', 'machine', 'material', 'thk_mm', 'sheet', 'kind', 'layout', 'copy', 'x_mm', 'y_mm', 'w_mm', 'h_mm', 'area_m2', 'status']
    return pd.DataFrame(out, columns=cols)


def summary(blocks):
    return pd.DataFrame([dict(day=b['day'], block=b['tab'], machine=b['machine'], material=b['mat'], thk_mm=b['thk'], sheet=b['size'],
                              plan_net_sheets=b['net'], plan_issue=b['issue'], raised_from_net=(b['raised'][0] if b.get('raised') else ''), own_net_before_pull=round(b.get('net_own', b['net']), 2),
                              own_drawn_before_pull=b.get('drawn_own', len(b['bins'])), drawing_need_filled_by_pull=('yes' if b.get('drawing_need') else ''), sheet_cap_exceeded=(f"{b['cap_exceeded'][1]}>{b['cap_exceeded'][0]}" if b.get('cap_exceeded') else ''), expected_sheets=b['expected'], expected_by_area=b['by_area'],
                              one_per_sheet_floor=b['one_per_sheet'], util_used_pct=round(b['U'] * 100, 1), util_source=b['usrc'],
                              drawing_sheets=len(b['bins']), layouts=len(b['lay']), drawing_util_pct=round(b['util'] * 100),
                              edge_mm=b.get('edge', ne.MARGIN),
                              pieces=int(b['rows'].qty.sum()), pct_pieces_real_outline=round(100 * b['rows'][b['rows'].outline.notna()].qty.sum() / max(1, b['rows'].qty.sum())),
                              nest_mode=NSET['nest_mode'], nest_layout=(b.get('nest_choice') or {}).get('layout', 'hybrid'),
                              programs=(b.get('nest_choice') or {}).get('programs', ''), sheets_hybrid=(b.get('nest_choice') or {}).get('sheets_hybrid', ''),
                              programs_hybrid=(b.get('nest_choice') or {}).get('programs_hybrid', ''), nest_choice=(b.get('nest_choice') or {}).get('note', ''),
                              operator_programs='; '.join(b.get('patterns') or []),      # D164 operator programs reused
                              review='; '.join(b['review'])) for b in blocks])


def fingerprint(df):
    """Content hash of a table (order + values). Same inputs -> same hash."""
    return hashlib.sha256(df.to_csv(index=False, float_format='%.4f', lineterminator='\n').encode()).hexdigest()[:16]


def file_hash(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for ch in iter(lambda: f.read(1 << 20), b''): h.update(ch)
    return h.hexdigest()[:16]


# ------------------------------------------------------------------ drawing
def _xf(o, x, y, w, h):
    """outline points (own frame, bbox bw x bh) -> sheet frame inside the placed rectangle (x, y, w, h); turns 90 deg if needed."""
    bw, bh = o['bbox']; rot = (bw >= bh) != (w >= h) and abs(bw - bh) > 1e-6
    def f(pts):
        out = []
        for u, v in pts:
            if rot: u, v = v, bw - u
            cw, ch = (bh, bw) if rot else (bw, bh)
            out.append((x + u * w / max(cw, 1e-6), y + v * h / max(ch, 1e-6)))
        return out
    return f, (w / max((bh if rot else bw), 1e-6))


def draw(bk, k, b, n, path, lib_outlines, day_label):
    import matplotlib; matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, Polygon, Circle
    W, H = bk['W'], bk['H']                      # drawn landscape: X = long side (sheet y), Y = short side (sheet x)
    figw = 9.6; fh = figw * W / H + 0.75
    fig = plt.figure(figsize=(figw, fh), dpi=100)
    ax = fig.add_axes([0.01, 0.015, 0.98, 1 - 0.75 / fh - 0.02])
    ax.set_xlim(0, H); ax.set_ylim(W, 0); ax.set_aspect('equal'); ax.axis('off')
    ax.add_patch(Rectangle((0, 0), H, W, fc='#E3E3E3', ec='#333333', lw=1.6))
    RW = bk['rows'].set_index('no'); px = figw * 0.98 * 100 / H
    for p in b.placed:
        r = RW.loc[p.key]; c = COL.get(r.grp, '#E0E0E0')
        o = lib_outlines.get(r.outline) if isinstance(r.outline, str) else None
        g = getattr(p, 'geom', None)
        if g is not None:                                              # true shape as nested (sparrow engine)
            sw = lambda pts: [(yy, xx) for xx, yy in pts]          # sheet (x, y) -> drawing (X=y, Y=x)
            ax.add_patch(Polygon(sw(g.exterior.coords), closed=True, fc=c, ec='#1F1F1F', lw=0.6, ls='-' if o else '--'))
            for hh in g.interiors:
                ax.add_patch(Polygon(sw(hh.coords), closed=True, fc='#E3E3E3', ec='#1F1F1F', lw=0.3))
        elif o and len(o.get('outer', [])) > 2:
            f, _ = _xf(o, p.x, p.y, p.w, p.h)
            sw = lambda pts: [(yy, xx) for xx, yy in f(pts)]          # sheet (x, y) -> drawing (X=y, Y=x)
            ax.add_patch(Polygon(sw(o['outer']), closed=True, fc=c, ec='#1F1F1F', lw=0.6))
            for hpts in o.get('holes', []):
                if len(hpts) > 2: ax.add_patch(Polygon(sw(hpts), closed=True, fc='#E3E3E3', ec='#1F1F1F', lw=0.3))
            for cx, cy, rr in o.get('circles', []):
                (X, Y), = sw([(cx, cy)]); _, s = _xf(o, p.x, p.y, p.w, p.h)
                ax.add_patch(Circle((X, Y), rr * s, fc='#E3E3E3', ec='#1F1F1F', lw=0.3))
        else:
            ax.add_patch(Rectangle((p.y, p.x), p.h, p.w, fc=c, ec='#1F1F1F', lw=0.7, ls='-' if r.conf == 'High' else '--'))
        X, Y, w, h = p.y, p.x, p.h, p.w; wp, hp = w * px, h * px
        lab = f'#{p.key}'; dim = f'{r.L:.0f}x{r.W:.0f}'
        rot = 90 if hp > wp * 1.3 else 0; a, cc = (hp, wp) if rot else (wp, hp)
        if a >= len(lab + '  ' + dim) * 4.4 + 4 and cc >= 11:
            ax.text(X + w / 2, Y + h / 2, f'{lab}  {dim}', ha='center', va='center', fontsize=6.5, rotation=rot)
        elif a >= len(lab) * 4.4 + 2 and cc >= 9:
            ax.text(X + w / 2, Y + h / 2, lab, ha='center', va='center', fontsize=6, rotation=rot)
    for j, (x, y, w, h) in enumerate(bk.get('rem', {}).get(k, []), 1):       # D040 offcuts (remnants), green dashed
        ax.add_patch(Rectangle((y, x), h, w, fc='none', ec='#1B7F3B', lw=1.0, ls='--'))
        if min(w, h) * px >= 14: ax.text(y + h / 2, x + w / 2, f'R{j}  {w:.0f}x{h:.0f}', ha='center', va='center', fontsize=6.5, color='#1B7F3B')
    t = f'Layout {k} of {len(bk["lay"])}   |   x {n} sheet{"s" if n > 1 else ""}   |   parts area {round(b.util() * 100)}% of sheet ({"true shapes" if b.placed and getattr(b.placed[0], "geom", None) is not None else "rectangles"})'
    fig.text(0.012, 1 - 0.20 / fh, t, fontsize=12, fontweight='bold', va='center')
    fig.text(0.012, 1 - 0.52 / fh, f'{day_label}  -  {bk["machine"]}  -  {bk["mat"]} {bk["thk"]:g} mm  -  sheet {W} x {H}   |   EXPECTED NESTING (not a CypNest program)',
             fontsize=8.5, color='#C00000', va='center')
    fig.savefig(path, dpi=100, facecolor='white', metadata={'Software': None}); plt.close(fig)
    from PIL import Image as PI
    PI.open(path).convert('RGB').quantize(48).save(path, optimize=True)


def add_to_workbook(wb, blocks, img_dir, day_labels, fonts, pulls=None, remnants_df=None, early=None):
    """Adds the 'Nesting' index sheet + one tab per block. Returns {(day, machine, mat, thk, size): tab}."""
    from openpyxl.drawing.image import Image as XImage
    from openpyxl.styles import Font, PatternFill
    os.makedirs(img_dir, exist_ok=True)
    B, N, RED, LINK, TOT, WARN, hdr, put, widths = (fonts[k] for k in ('B', 'N', 'RED', 'LINK', 'TOT', 'WARN', 'hdr', 'put', 'widths'))
    O = outlines()
    def link(c, tab, text=None):
        c.hyperlink = f"#'{tab}'!A1"; c.font = LINK
        if text: c.value = text
    ix = wb.create_sheet('Nesting')
    ix['A1'] = 'EXPECTED NESTING  -  every day + machine + material + thickness + sheet size'; ix['A1'].font = Font(name='Arial', bold=True, size=13)
    ix['A2'] = ('Sheets to ISSUE = the plan figure (ERP). Expected sheets = learned rule R3 (true part area / actual utilization from the '
                'CypNest nests). The drawing is the expected layout: real part outlines where known, rectangles (dashed if the size is inferred) where not. Shows all BOMs.')
    ix['A2'].font = RED
    hdr(ix, 4, ['Day', 'Machine', 'Material', 'Thk (mm)', 'Sheet size', 'Plan sheets to issue', 'Expected sheets (R3)', 'Drawing sheets',
                'Layouts', 'Utilization used', 'Pieces', 'Real outline %', 'Review', 'Nesting tab',
                'Remnant sheets (issued, not drawn)', 'Offcuts >= NR13 (pcs)', 'Offcut area (m2)'])
    RM = remnants_df if remnants_df is not None else pd.DataFrame(columns=['block', 'kind', 'area_m2'])
    r = 5; tabs = {}
    for bk in blocks:
        tabs[(bk['day'], bk['machine'], bk['mat'], bk['thk'], bk['size'])] = bk['tab']
        R = bk['rows']; pct = round(100 * R[R.outline.notna()].qty.sum() / max(1, R.qty.sum()))
        put(ix, r, [day_labels.get(bk['day'], bk['day']), bk['machine'], bk['mat'], bk['thk'], bk['size'].replace('x', ' x '), bk['issue'], bk['expected'],
                    len(bk['bins']), len(bk['lay']), f"{bk['U'] * 100:.0f}%", int(R.qty.sum()), f'{pct}%', 'Review' if bk['review'] else 'OK', bk['tab'],
                    int((RM[RM.block == bk['tab']].kind == 'full sheet').sum()), int((RM[RM.block == bk['tab']].kind == 'offcut').sum()),
                    round(float(RM[(RM.block == bk['tab']) & (RM.kind == 'offcut')].area_m2.sum()), 2)])
        if bk['review']: ix.cell(r, 13).fill = WARN
        link(ix.cell(r, 14), bk['tab']); r += 1
    put(ix, r, ['Total', '', '', '', '', sum(b['issue'] for b in blocks), sum(b['expected'] for b in blocks), sum(len(b['bins']) for b in blocks),
                sum(len(b['lay']) for b in blocks), '', int(sum(b['rows'].qty.sum() for b in blocks)), '', '', '',
                int((RM.kind == 'full sheet').sum()), int((RM.kind == 'offcut').sum()), round(float(RM[RM.kind == 'offcut'].area_m2.sum()), 2)], font=B, fill=TOT); r += 2
    def pull_table(r, title, rows, fill=None):
        """a table of pull ledger rows from row r -> the next free row"""
        ix.cell(r, 1, title).font = B; r += 1
        hdr(ix, r, ['Cut on', 'Taken from', 'Machine', 'Material', 'Thk (mm)', 'Sheet size', 'Model (BOM)', 'MO', 'Assy', 'Part', 'Pieces', 'Sheets', 'Priority']); r += 1
        if rows is None or not len(rows):
            ix.cell(r, 1, 'No pull-ahead in this plan.').font = N; return r + 2
        for x in rows.itertuples():
            put(ix, r, [day_labels.get(x.to_day, x.to_day), day_labels.get(x.from_day, x.from_day), x.machine, x.material, x.thk_mm, x.sheet.replace('x', ' x '),
                        x.model, x.mo, x.assy, x.part, int(x.pieces), float(x.sheets), x.priority], left=(9,), fill=fill); r += 1
        put(ix, r, ['Total', '', '', '', '', '', '', '', '', '', int(rows.pieces.sum()), round(float(rows.sheets.sum()), 2), ''], font=B, fill=TOT); return r + 2
    r = pull_table(r, 'Pull-ahead (D045): parts of later days of the week (D049) cut in the free space of the drawn sheets of the day (same material + thk + sheet size), emptiest sheets first', pulls)
    if early is not None and len(early):      # D184: a file of some days of the week plan
        r = pull_table(r, 'NOT in this file (D184): pieces of these days that an earlier day of the week plan cuts (pull-ahead). Cut them with that day.', early, WARN)
    for t in ['Expected sheets (R3) = max( ceil( sum(true part area x qty) / (sheet area x utilization) ), pieces that fit only once and are bigger than half the sheet ).',
              'Utilization = actual CypNest utilization by material + thickness + sheet size (Sep-Nov 2026 nests). 85% where no nests exist.',
              'Fillers (arrester brackets, 118 plates, 049 support plates, earthing strips, CB 5 mm welding parts) are placed last into the free space of the block (R2).',
              'Review = plan below expected, or above expected by more than max(1, 10%), or raised to the drawing (D039).',
              'Remnants (D040): sheets issued but not drawn stay as whole remnant sheets; free areas with both sides >= NR13 on drawn sheets are offcuts (green dashed). Both go to the Remnants sheet for later plans.']:
        ix.cell(r, 1, t).font = N; r += 1
    widths(ix, [14, 10, 10, 9, 13, 12, 12, 11, 9, 11, 9, 11, 10, 26, 13, 12, 11])
    rs = wb.create_sheet('Remnants')
    rs['A1'] = 'REMNANTS REGISTER  -  sized leftovers of this plan, to be used by later plans (D040 / D045)'; rs['A1'].font = Font(name='Arial', bold=True, size=13)
    rs['A2'] = 'full sheet = issued but not drawn (kept whole, not returned to store). offcut = free area left on a drawn sheet, x / y from the sheet corner. Expected, not measured.'
    rs['A2'].font = RED
    hdr(rs, 4, ['Remnant ID', 'Day', 'Block (tab)', 'Machine', 'Material', 'Thk (mm)', 'Sheet size', 'Kind', 'Layout', 'Copy', 'x (mm)', 'y (mm)', 'w (mm)', 'h (mm)', 'Area (m2)', 'Status'])
    rr = 5
    for x in RM.itertuples():
        put(rs, rr, [x.remnant_id, day_labels.get(x.day, x.day), x.block, x.machine, x.material, x.thk_mm, x.sheet.replace('x', ' x '), x.kind, x.layout, x.copy,
                     x.x_mm, x.y_mm, x.w_mm, x.h_mm, x.area_m2, x.status], left=(1, 3)); link(rs.cell(rr, 3), x.block, x.block); rr += 1
    put(rs, rr, ['Total', '', '', '', '', '', '', f"{int((RM.kind == 'full sheet').sum())} sheets / {int((RM.kind == 'offcut').sum())} offcuts", '', '', '', '', '', '',
                 round(float(RM.area_m2.sum()), 2), ''], font=B, fill=TOT)
    widths(rs, [34, 14, 30, 10, 9, 8, 12, 10, 7, 6, 8, 8, 8, 8, 9, 10]); rs.freeze_panes = 'A5'; rs.sheet_view.showGridLines = False
    ix.sheet_view.showGridLines = False; ix.freeze_panes = 'A5'
    for bk in blocks:
        w = wb.create_sheet(bk['tab']); R = bk['rows']; dl = day_labels.get(bk['day'], bk['day'])
        w['A1'] = f'EXPECTED NESTING  -  {dl}  -  {bk["machine"]}  -  {bk["mat"]} {bk["thk"]:g} mm  -  sheet {bk["size"].replace("x", " x ")}'
        w['A1'].font = Font(name='Arial', bold=True, size=13)
        w['A2'] = 'Not a CypNest program. Sheets are issued from the plan figure. Real outlines where the library has them; dashed rectangle = size inferred.'; w['A2'].font = RED
        link(w['A3'], 'Nesting', '<< Back to Nesting index')
        hdr(w, 5, ['Plan sheets to issue', 'Expected sheets (R3)', 'Drawing sheets', 'Layouts', 'Utilization used', 'Review'])
        put(w, 6, [bk['issue'], bk['expected'], len(bk['bins']), len(bk['lay']), f"{bk['U'] * 100:.0f}% ({bk['usrc']})", '; '.join(bk['review']) or 'OK'],
            font=B, fill=TOT)
        if bk['review']: w.cell(6, 6).fill = WARN
        w['A8'] = 'Parts in this block (# = row number on the day sheet, All view)'; w['A8'].font = B
        hdr(w, 9, ['#', 'Model (BOM)', 'Assy', 'Part', 'L (mm)', 'W (mm)', 'Qty (pcs)', 'Placed (pcs)', 'Role', 'Shape'])
        got = collections.Counter(p.key for b in bk['bins'] for p in b.placed); r = 10
        for x in R.itertuples():
            put(w, r, [int(x.no), x.model, x.assy if x.grp == x.assy else f'{x.assy} ({x.grp})', x.part, round(x.L), round(x.W), int(x.qty), got[int(x.no)],
                       (f'pull-ahead from {x.pull_from[:3]}' if x.pull_from else ('filler' if x.filler else 'main')), x.src], left=(3, 9), fill=None if x.conf == 'High' else WARN)
            w.cell(r, 3).fill = PatternFill('solid', fgColor=COL.get(x.grp, '#E0E0E0')[1:]); r += 1
        put(w, r, ['Total', '', '', '', '', '', int(R.qty.sum()), sum(got.values()), '', ''], font=B, fill=TOT); r += 2
        for k, (b, n) in enumerate(bk['lay'], 1):
            p_ = os.path.join(img_dir, f'{bk["day"][:3]}_N{bk["i"]:02d}_L{k:02d}.png'); draw(bk, k, b, n, p_, O, dl)
            cnt = collections.Counter(q.key for q in b.placed)
            w.cell(r, 1, f'Layout {k} of {len(bk["lay"])}   |   x {n} sheet{"s" if n > 1 else ""}').font = B
            w.cell(r + 1, 1, 'Parts per sheet:  ' + ',  '.join(f'#{a} x{c}' for a, c in sorted(cnt.items()))).font = N
            im = XImage(p_); w.add_image(im, f'A{r + 2}')
            r += 2 + math.ceil(im.height / 20) + 1
        widths(w, [18, 16, 11, 40, 14, 9, 10, 12, 10, 46])
        for j in range(1, r + 1): w.row_dimensions[j].height = 30 if j in (5, 9) else 15
        w.sheet_view.showGridLines = False
        w.page_setup.orientation = 'landscape'; w.page_setup.fitToWidth = 1; w.page_setup.fitToHeight = 0; w.sheet_properties.pageSetUpPr.fitToPage = True
    return tabs


if __name__ == '__main__':
    import sys, time
    t0 = time.time(); L = pd.read_pickle('L_sorted.pkl'); bl, W, LG = build(L, pull='--pull' in sys.argv); print(LG.to_string() if len(LG) else 'no pulls')
    W = W.sort_values(['day', 'machine', 'o', 'thk', 'size', 'model', 'mo', 'assy', 'part'], key=lambda c: c.map({d: i for i, d in enumerate(dict.fromkeys(L.day))}) if c.name == 'day' else c); bl = number(bl, W)
    S = summary(bl); pd.set_option('display.width', 250); print(S.drop(columns=['util_source']).to_string())
    print('bad', sum(len(b['bad']) for b in bl), 'fingerprint', fingerprint(placements(bl)), f'{time.time() - t0:.0f}s')
