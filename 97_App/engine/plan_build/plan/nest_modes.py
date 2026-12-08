# D072 nest settings = user options per run (Beda 02-12 16:14 / 16:23 / 16:25, via coordinator). One module for the plan
# build (nesting.py) and the bench, so both choose the same way.
#   nest_mode        hybrid | hybrid_repeat | repeat_first | unit_repeat_best | unit_repeat_1 | unit_repeat_2   (default hybrid_repeat)
#                    hybrid        = D060 hybrid per block (true shapes vs rectangles, fewer sheets wins)
#                    unit_repeat_K = the parts of K units of each unit type (same model + same parts per unit, any MO)
#                                    nested once and that nest repeated units // K times (one cutting program); the units left
#                                    over and the loose rows (pull-ahead rows, rows that are not whole units) in one mixed nest
#                    unit_repeat_best = D163 (Beda 03-12): the kit size K (units per repeat kit) is searched per block, the one
#                                    with the fewest sheets wins (then fewest programs, then the smaller K), as the operator
#                                    cuts 3 units per 3 mm sheet or 3 units on two 5 mm sheets (kit_sizes / best_kit)
#                    hybrid_repeat = hybrid, plus the best unit-repeat layout (D163 kit size search; was K = 1 and 2); taken when its
#                                    sheets <= hybrid sheets + repeat_extra_max and it has fewer unique programs (or fewer
#                                    sheets); otherwise hybrid
#                    repeat_first = D180 (Beda 04-12; methods repeat_fill and, D183, operator): the unit_repeat_best layout, unless the hybrid needs FEWER sheets with
#                                    NOT MORE unique programs: then the hybrid (a repeat kit that wastes sheets and saves
#                                    no program is not worth it). Same sheets, or a hybrid with more programs: the repeat
#   repeat_extra_max sheets a repeat layout may add per block (machine / material / thk / sheet size / day) over the hybrid:
#                    '0' | '<n>' sheets | '<p>%' of the hybrid sheets | 'max(<a>,<b>)' of those     (default max(1,3%))
#   cut_path         off | short. short = tie-breaker only: among layouts with the same sheets (and programs) the one with the
#                    longest shared common-line edge (gap 0, D061) = shortest net cut length; inside the hybrid it also
#                    compares the S1 run when it does not add a sheet. Never adds sheets.                  (default short)
#   sheet_limit      none | zero_extra | pct:<n>: cap on any non-hybrid layout vs the block's hybrid sheets      (default none)
#                    zero_extra is also a HARD cap on the sheets issued (Beda 03-12, audit): a block is never raised over its
#                    plan figure (ceil of its net sheets); a layout that fits the figure is preferred; a block whose drawing
#                    still needs more is flagged and fails the release check
# Values: built-in default < tx_nest_rules.csv (NR27-NR30 'value') < nest_settings.json (or the file in env NEST_SETTINGS) <
# env NEST_MODE / REPEAT_EXTRA_MAX / CUT_PATH / SHEET_LIMIT < command line --nest-mode= --repeat-extra-max= --cut-path=
# --sheet-limit=. gap / edge / edge_min / nestbolt_seconds / seed (the keys the app writes into nest_settings.json) are the
# library rules NR01 / NR02 / NR23 / NR22 / NR24 of tx_nest_rules.csv (the release check reads them there): settings() reports
# them; a value in the settings file that differs from the rule stops the build (a per-run override of these is not built yet,
# change the rule with a decision row instead) - never a plan that silently ignores a setting.
import os, sys, re, json, copy, math
import clroot as _CLR

NEST = _CLR.CL + '/10_TX_Library/nesting'
KEYS = ('nest_mode', 'repeat_extra_max', 'cut_path', 'sheet_limit')
DEFAULTS = dict(nest_mode='hybrid_repeat', repeat_extra_max='max(1,3%)', cut_path='short', sheet_limit='none')
BEST = 'best'          # REPEAT_KS value: the kit size is searched per block (D163)
REPEAT_KS = {'hybrid': (), 'hybrid_repeat': (BEST,), 'repeat_first': (BEST,), 'unit_repeat_best': (BEST,), 'unit_repeat_1': (1,),
             'unit_repeat_2': (2,)}             # nest_mode -> units per repeat kit of its repeat layouts (the list of the modes)
OPTIONS = dict(nest_mode=tuple(REPEAT_KS), cut_path=('off', 'short'))
ENV = dict(nest_mode='NEST_MODE', repeat_extra_max='REPEAT_EXTRA_MAX', cut_path='CUT_PATH', sheet_limit='SHEET_LIMIT')
RULE_KEYS = dict(gap='NR01', edge='NR02', edge_min='NR23', nestbolt_seconds='NR22', seed='NR24')


def settings_file():
    return os.environ.get('NEST_SETTINGS') or os.path.join(NEST, 'nest_settings.json')


def settings(argv=None):
    """-> (values {key: str}, source {key: where it came from}). Raises ValueError on an unknown value."""
    import pandas as pd
    s = dict(DEFAULTS); src = {k: 'built-in default' for k in s}
    R = pd.read_csv(os.path.join(NEST, 'tx_nest_rules.csv'))
    P = R.set_index('parameter').value
    for k in KEYS:
        if k in P.index and str(P[k]).strip(): s[k] = str(P[k]).strip(); src[k] = 'tx_nest_rules.csv'
    f = settings_file(); J = {}
    if os.path.exists(f):
        J = json.load(open(f, encoding='utf-8'))
        for k in KEYS:
            if k in J and str(J[k]).strip(): s[k] = str(J[k]).strip(); src[k] = os.path.basename(f)
    for k, e in ENV.items():
        if os.environ.get(e, '').strip(): s[k] = os.environ[e].strip(); src[k] = f'env {e}'
    for a in (sys.argv if argv is None else argv):
        m = re.fullmatch(r'--(nest-mode|repeat-extra-max|cut-path|sheet-limit)=(.+)', a)
        if m:
            k = m.group(1).replace('-', '_'); s[k] = m.group(2).strip(); src[k] = 'command line'
            os.environ[ENV[k]] = s[k]                  # child steps of the build (nest_pre, build_xlsx3, workers) get the same value
    for k, opts in OPTIONS.items():
        if s[k] not in opts: raise ValueError(f'{k} = {s[k]!r}: not one of {opts}')
    allowance(s['repeat_extra_max'], 10); limit_ok(1, 1, s['sheet_limit'])          # validate the expressions
    Rv = R.set_index('rule_id').value
    rules = {k: str(Rv[r]) for k, r in RULE_KEYS.items() if r in Rv.index}
    for k, v in rules.items():
        if k in J and str(J[k]).strip() not in ('', 'None'):
            try: same = abs(float(J[k]) - float(v)) < 1e-9
            except ValueError: same = str(J[k]).strip() == v
            if not same: raise ValueError(f'{os.path.basename(f)}: {k} = {J[k]} but the library rule {RULE_KEYS[k]} = {v}; '
                                          f'{k} is a library rule (tx_nest_rules.csv, changed with a decision row), not a per-run setting yet')
    return s, src, rules


def allowance(expr, base):
    """Extra sheets allowed over `base` hybrid sheets: '0', '1', '2%', 'max(1,3%)' (spaces / 'sheet(s)' ignored)."""
    e = re.sub(r'\s+|sheets?', '', str(expr).lower())
    if e in ('', 'none'): return 0.0
    m = re.fullmatch(r'max\((.+)\)', e)
    terms = m.group(1).split(',') if m else [e]
    out = []
    for t in terms:
        if re.fullmatch(r'\d+(\.\d+)?%', t): out.append(float(t[:-1]) / 100.0 * base)
        elif re.fullmatch(r'\d+(\.\d+)?', t): out.append(float(t))
        else: raise ValueError(f'repeat_extra_max {expr!r}: use 0, <n>, <p>% or max(<a>,<b>)')
    return max(out)


def limit_ok(n, base, lim):
    """sheet_limit: none | zero_extra | pct:<n> -> is n sheets allowed against the hybrid's base sheets?"""
    lim = str(lim).strip().lower()
    if lim == 'none': return True
    if lim == 'zero_extra': return n <= base
    m = re.fullmatch(r'pct:(\d+(\.\d+)?)', lim)
    if not m: raise ValueError(f'sheet_limit {lim!r}: use none, zero_extra or pct:<n>')
    return n <= base * (1 + float(m.group(1)) / 100.0) + 1e-9


# D080 nesting METHODS (Beda 03-12): one fixed choice per plan, each = explicit engine switches (env of the build, applied by
# the app runner; env beats nest_settings.json, nest_modes.settings order). edge = the plate margin of every block (mm): None =
# library rule NR02 (3 mm, NR23 1.5 mm only for a block that needs it); 'NR23' = the operator's 1.5 mm on every block.
#   operator    = unit-repeat like CypNest: the parts of K units (D163: K searched, fewest sheets) nested once per thickness and repeated, gap 0 (NR01),
#                 edge NR02 3 mm like the operator (D166; was NR23 1.5 mm), no pull-ahead; a block whose mixed hybrid needs fewer
#                 sheets with not more programs takes the hybrid (D183, Beda 04-12: the D180 rule, as repeat_fill; was the pure repeat)
#   repeat_fill = unit-repeat (D163 kit size) + the free space of every sheet filled with same material + thk + sheet size parts pulled from
#                 the nearest later days of the same week (D045 / D049); the source day keeps only what was not pulled, so
#                 the last batch of a model gets a reduced nest (its pulled pieces are loose rows, not whole units)  [default]
#                 D180 (Beda 04-12): a block whose mixed hybrid needs fewer sheets with not more programs takes the hybrid
#                 (nest_mode repeat_first)
#   hybrid      = full mixed D060 hybrid per block (fewest sheets), pull-ahead on
#   auto        = per block: the repeat layout when it adds <= max(1 sheet, 3%) over the hybrid and has fewer programs,
#                 else the hybrid (D072 hybrid_repeat), pull-ahead on
NEST_METHODS = {
    'operator':    dict(nest_mode='repeat_first', pull=False, edge=None, repeat_extra_max=None),
    'repeat_fill': dict(nest_mode='repeat_first', pull=True, edge=None, repeat_extra_max=None),
    'hybrid':      dict(nest_mode='hybrid', pull=True, edge=None, repeat_extra_max=None),
    'auto':        dict(nest_mode='hybrid_repeat', pull=True, edge=None, repeat_extra_max='max(1,3%)'),
}
DEFAULT_NEST_METHOD = 'repeat_fill'


def method_env(method, rules=None):
    """D080: env switches of a nesting method for the build: NEST_MODE, PULL_AHEAD, NEST_EDGE, REPEAT_EXTRA_MAX."""
    if method not in NEST_METHODS: raise ValueError(f'nest method {method!r}: not one of {tuple(NEST_METHODS)}')
    m = NEST_METHODS[method]; env = dict(NEST_MODE=m['nest_mode'], PULL_AHEAD='1' if m['pull'] else '0', NEST_METHOD=method)
    if m['edge'] == 'NR23':
        if rules is None:
            import pandas as pd
            rules = pd.read_csv(os.path.join(NEST, 'tx_nest_rules.csv')).set_index('rule_id').value
        env['NEST_EDGE'] = str(float(rules['NR23']))
    if m['repeat_extra_max']: env['REPEAT_EXTRA_MAX'] = m['repeat_extra_max']
    return env


def repeat_ks(mode):
    return REPEAT_KS[mode]


def rule(param, default):
    """a parameter of tx_nest_rules.csv as the type of `default` (the default if the row, the value or the file is
    missing). Kit search NR32-NR34 (D163), Nestbolt safety limit NR35 (D168)."""
    import csv
    try:
        with open(os.path.join(NEST, 'tx_nest_rules.csv'), encoding='utf-8') as f:
            v = next((r.get('value') for r in csv.DictReader(f) if r.get('parameter') == param), None)
        return type(default)(float(v)) if v not in (None, '') else default
    except (OSError, ValueError):
        return default


class NestTimeout(Exception):
    """D168: a Nestbolt run hit the wall-clock safety limit (NR35). Not a RuntimeError on purpose: nest_hybrid retries
    RuntimeErrors with another budget, and that layout would depend on the PC's load. Never cached; nesting.py draws the
    block with rectangles (or drops the kit search) and flags it for review."""


KIT_FILL_MAX = rule('kit_fill_max', 0.97)     # NR32: no operator sheet is filled above ~97 % (308 layouts)
KIT_MAX_SHEETS = rule('kit_max_sheets', 4.0)  # NR33: kits up to about 4 sheets of pieces are tried
KIT_TRIES = rule('kit_tries', 6)              # NR34: kit sizes of the main unit type nested per block at most


def _sheets(n, unit_area, sheet_area, fill):
    """sheets n units of unit_area need at `fill` (0 for n = 0)."""
    return math.ceil(n * unit_area / (sheet_area * fill) - 1e-9) if n else 0


def kit_sizes(unit_area, units, sheet_area, max_sheets=KIT_MAX_SHEETS, fill=KIT_FILL_MAX, spares=False):
    """D163: kit sizes K to try for `units` units of one unit type of `unit_area` each -> [(bound, K)] in the order to try:
    bound = sheets of the repeat layout if every kit and the rest fill their sheets to `fill` (copies x kit sheets + rest
    sheets); lowest bound first, then the smaller K; one K per bound (the smallest: a bigger kit with the same bound only
    adds programs), or with spares (D176) every K: search_kit nests a bigger kit of a bound only when it can still beat
    the best layout. K runs from 1 to the size whose pieces need `max_sheets` sheets, never above the units. A unit
    without a known area (0 / NaN) -> K = 1 only. (nest_engine.pack_kit is the older rectangles-only form of the rule.)"""
    units = int(units)
    if not unit_area > 0 or units < 1: return [(units, 1)]
    kmax = max(1, min(units, int(max_sheets * sheet_area // unit_area)))
    out, seen = [], set()
    for b, k in sorted((_kit_bound(k, unit_area, units, sheet_area, fill), k) for k in range(1, kmax + 1)):
        if spares or b not in seen: out.append((b, k))
        seen.add(b)
    return out


def _kit_bound(k, unit_area, units, sheet_area, fill=KIT_FILL_MAX, rest=0.0):
    """sheets of `units` units as kits of k when every nest fills its sheets to `fill`: the kit copies + one nest of the
    units left over and `rest` (area of whatever else the block holds)."""
    return (units // k) * _sheets(k, unit_area, sheet_area, fill) + _sheets(1, (units % k) * unit_area + rest, sheet_area, fill)


def kit_floor(unit_area, units, k, sheet_area):
    """D163: sheets the kit copies of K units cannot go below (each copy on its own sheets, filled 100 %)."""
    return (int(units) // k) * _sheets(k, unit_area, sheet_area, 1.0) if unit_area > 0 else 0


def best_kit(cands):
    """D163: fewest sheets, then fewest cutting programs, then the smaller kit. cands = [dict(k, sheets, programs)]."""
    return min(cands, key=lambda c: (c['sheets'], c['programs'], c['k'])) if cands else None


def kit_types(rows, area=None):
    """D163: the unit types of a block -> [dict(model, units, ua = true area of one unit)], biggest (units x ua) first.
    rows = block rows (as plan_repeat) with their `area` (true area of one piece), or `area` = {rid: area}."""
    return _types(rows, area)[0]


def _types(rows, area=None):
    """-> (kit_types, area of the loose pieces of the block or None when one of them has no known area)."""
    rows = [r if isinstance(r, dict) else r._asdict() for r in rows]
    area = area if area is not None else {int(r['rid']): r.get('area') for r in rows}
    def total(pcs):                               # a part without a known area -> unknown
        a = [float(area.get(r) or 0) for r in pcs]
        return sum(v * n for v, n in zip(a, pcs.values())) if all(v > 0 for v in a) else None
    P = plan_repeat(rows, 1)
    T = [dict(model=x['model'], units=x['units'], ua=total(x['canon']) or 0.0) for x in P['kits']]   # unknown: 0 (K = 1)
    return sorted(T, key=lambda t: (-t['units'] * t['ua'], t['model'])), total(P['rest'])


def kit_plan(rows, sheet_area, ks=(BEST,), area=None, tries=KIT_TRIES, always=(), spares=True):
    """D163: the repeat layouts to nest for a block, in order -> (main unit type or None, [(k for plan_repeat, K main)]).
    ks = repeat_ks of the mode: fixed K (unit_repeat_1 / _2) -> those K for every unit type; (BEST,) -> the main unit
    type (most units x unit area) takes the K of kit_sizes and every other unit type its own first K of kit_sizes (lowest
    sheet bound), as {model: K}; then each K in `always` for every unit type (K = 1: one program each). spares (D176):
    every K of the main type, for search_kit, which keeps to `tries` and `always` itself; without (the prefetch): the
    first `tries` K, one per bound, as D163 nested them (also main['first']). main['rest'] = area of the block's other
    pieces (None: a part without a known area)."""
    if tuple(ks) != (BEST,): return None, [(k, k) for k in ks]
    T, loose = _types(rows, area)
    if not T: return None, []
    kmap = {t['model']: kit_sizes(t['ua'], t['units'], sheet_area)[0][1] for t in reversed(T)}
    known = loose is not None and all(t['ua'] > 0 for t in T[1:])
    first = [k for _, k in kit_sizes(T[0]['ua'], T[0]['units'], sheet_area)][:tries]
    main = dict(T[0], rest=loose + sum(t['units'] * t['ua'] for t in T[1:]) if known else None, first=first)
    mk = [k for _, k in kit_sizes(main['ua'], main['units'], sheet_area, spares=True)] if spares else first
    return main, [(dict(kmap, **{main['model']: k}), k) for k in mk] + [(k, k) for k in always if spares or k not in mk]


def search_opts(s, base_sheets):
    """D163: kit search options of the nest settings `s` for a block whose hybrid needs base_sheets: hybrid_repeat weighs
    every layout up to the hybrid + repeat_extra_max (the same allowance as choose) and always K = 1 (one program)."""
    if s['nest_mode'] != 'hybrid_repeat': return {}
    return dict(cap=base_sheets + allowance(s['repeat_extra_max'], base_sheets), always=(1,))


def search_kit(rows, sheet_area, layout, ks=(BEST,), area=None, cap=None, always=(), tries=KIT_TRIES):
    """D163 kit size search of one block: the layouts of kit_plan in order, the first `tries` kit sizes of the main unit
    type, one per sheet bound; a searched K whose kit_floor is above `cap` (default: the best layout found so far) is
    skipped (not nested), the next K is still tried. D176: a K whose sheet bound a smaller K already had is nested too,
    in a place of `tries` the D163 kit sizes do not need, while it can beat the best layout so far (best sheets > its
    kit copies + one nest of everything else at NR32 fill): a kit that fills its sheets is not searched further, one
    that does not (a unit just under one sheet that needs two) is. An `always` K is nested unless the search had it.
    layout(k, k_main) -> dict(k, sheets, programs, ...) or None (that layout cannot be nested).
    -> (best_kit or None, [every layout nested, best first])."""
    main, plan = kit_plan(rows, sheet_area, ks, area, tries, always)
    best, tried, bounds, had = None, [], set(), set()         # had = the main K that took one of the `tries`
    for k, km in plan:
        if main and isinstance(k, dict):
            ua, units = main['ua'], main['units']; b = _kit_bound(km, ua, units, sheet_area)
            lim = cap if cap is not None else (best['sheets'] if best else None)
            over = lim is not None and kit_floor(ua, units, km, sheet_area) > lim
            if b in bounds:                                    # D176: a bigger kit of a bound a smaller kit had
                if over or len(had | set(main['first'])) >= tries: continue
                if best and (main['rest'] is None or best['sheets'] <= _kit_bound(km, ua, units, sheet_area, rest=main['rest'])): continue
            elif km not in main['first']: continue
            bounds.add(b); had.add(km)
            if over: continue
        elif main and km in had: continue
        c = layout(k, km)
        if c is None: continue
        tried.append(c); best = best_kit([x for x in (best, c) if x])
    return best, ([best] + [x for x in tried if x is not best]) if best else []


# ------------------------------------------------------------------ unit kits
def plan_repeat(rows, k):
    """k = units per kit: one K for every unit type, or {model: K} (D163; a model not in it: 1).
    rows = iterable of dicts / namedtuples with rid, model, mo, units, qty, pull_from, assy, part (block rows).
    A unit = the rows of one model + MO + units count whose pieces are whole units (pull-ahead rows and rows that are not
    whole units are loose). Units of the same model with the same parts and pieces per unit are the same unit type, whatever
    their MO: K units of a type are nested ONCE (kit, with the rows of the type's first MO as canonical rows) and that nest is
    repeated (units of the type // K) times; each copy's pieces go to the MOs of the K units it covers (placement order).
    The units left over (units % K) and the loose rows go to one mixed rest nest.
    -> dict(kits=[dict(model, k, canon {rid: pcs}, copies [{canon rid: [(rid, pcs), ...]}], units)], rest {rid: pcs})
    with every row's pcs = its pieces over all copies + rest (checked by the S4 / release piece count)."""
    from collections import Counter
    by_unit, rest = {}, {}
    for r in rows:
        g = r if isinstance(r, dict) else r._asdict()
        u, q, rid = int(g['units']), int(g['qty']), int(g['rid'])
        if u > 0 and q % u == 0 and not str(g.get('pull_from', '') or ''):
            by_unit.setdefault((str(g['model']), str(g['mo']), u), []).append(((str(g['assy']), str(g['part'])), rid, q // u))
        else:
            rest[rid] = rest.get(rid, 0) + q
    types = {}
    for (m, mo, u), parts in sorted(by_unit.items()):
        if len({pid for pid, _, _ in parts}) != len(parts):           # same part twice in one unit: keep it loose
            for _, rid, p in parts: rest[rid] = rest.get(rid, 0) + p * u
            continue
        comp = tuple(sorted((pid, p) for pid, _, p in parts))
        types.setdefault((m, comp), []).append((mo, u, {pid: rid for pid, rid, _ in parts}))
    kits, kof = [], (lambda m: int(k.get(m, 1))) if isinstance(k, dict) else (lambda m: int(k))
    for (m, comp), mem in sorted(types.items(), key=lambda kv: repr(kv[0])):
        seq = [i for i, (_, u, _) in enumerate(mem) for _ in range(u)]   # unit slots in MO order -> member index
        k_ = kof(m); n = len(seq) // k_; canon = mem[0][2]
        if n:
            copies = []
            for j in range(n):
                cnt = sorted(Counter(seq[j * k_:(j + 1) * k_]).items())
                copies.append({canon[pid]: [(mem[i][2][pid], p * c) for i, c in cnt] for pid, p in comp})
            kits.append(dict(model=m, k=k_, canon={canon[pid]: p * k_ for pid, p in comp}, copies=copies, units=n * k_))
        for i, c in sorted(Counter(seq[n * k_:]).items()):
            for pid, p in comp:
                rid = mem[i][2][pid]; rest[rid] = rest.get(rid, 0) + p * c
    return dict(kits=kits, rest=dict(sorted(rest.items())))


def assign(copy_map):
    """{canon rid: [(rid, pcs), ...]} -> f(canon rid) = the real rid of the next piece of that part (placement order)."""
    q = {c: [r for r, n in lst for _ in range(n)] for c, lst in copy_map.items()}; pos = {c: 0 for c in q}
    def f(c):
        i = pos[c]; pos[c] += 1; return q[c][i]
    return f


def compose(plan, solve, relabel):
    """solve({rid: pcs}, k) -> sheets (k = units per kit, 0 = the mixed rest); relabel(deep copy of sheets, f) -> the same
    sheets with every piece key c -> f(c). -> sheets of the repeat layout (kit copies in kit order, then the rest nest)."""
    sheets = []
    for kit in plan['kits']:
        one = solve(kit['canon'], kit['k'])
        for cp in kit['copies']: sheets += relabel(copy.deepcopy(one), assign(cp))
    if plan['rest']: sheets += solve(plan['rest'], 0)
    return sheets


# ------------------------------------------------------------------ measures
def programs(sigs):
    """sigs = one geometric signature per sheet (parts by geometry, not by MO) -> unique cutting programs."""
    return len(set(sigs))


def cut_metrics(sheets, touch=0.1):
    """sheets = [[polygon]] -> dict(pierces, gross_mm, shared_mm, net_mm). pierces = closed contours (outer + holes); shared =
    contour length lying on a neighbour's contour (gap 0 common line, within `touch` mm), net = gross - shared."""
    import shapely
    P = G = S = 0.0
    for polys in sheets:
        for g in polys:
            for q in (g.geoms if hasattr(g, 'geoms') else [g]):
                P += 1 + len(q.interiors); G += q.exterior.length + sum(r.length for r in q.interiors)
        tr = shapely.STRtree(polys)
        for i, g in enumerate(polys):
            for j in tr.query(g.buffer(touch)):
                if j > i: S += g.boundary.intersection(polys[j].buffer(touch)).length
    return dict(pierces=int(P), gross_mm=round(G, 1), shared_mm=round(S, 1), net_mm=round(G - S, 1))


def choose(base, cands, s):
    """base / cands: dict(name, sheets, programs, net_mm or None). -> (chosen dict, reason). Rules: see the header."""
    mode, short = s['nest_mode'], s['cut_path'] == 'short'
    cap = s.get('issue_cap')
    if cap is not None and base['sheets'] > cap:          # zero_extra hard cap: a layout inside the plan's issue wins
        fit = [c for c in cands if c['sheets'] <= cap]
        if fit:
            c = min(fit, key=lambda c: (c['sheets'], c['programs'], c['name']))
            return c, f"zero_extra: {c['name']} keeps the issue {cap} ({c['sheets']} sheets; hybrid needs {base['sheets']})"
    if mode == 'hybrid' or not cands: return base, ''
    ok = [c for c in cands if limit_ok(c['sheets'], base['sheets'], s['sheet_limit'])]
    if mode != 'hybrid_repeat':                  # unit_repeat_*, repeat_first: the repeat layout first
        if not ok: return base, f"{mode}: over sheet_limit {s['sheet_limit']} ({cands[0]['sheets']} vs hybrid {base['sheets']}), hybrid kept"
        c = ok[0]
        if mode == 'repeat_first' and base['sheets'] < c['sheets'] and base['programs'] <= c['programs']:        # D180
            return base, (f"repeat_first: hybrid {base['sheets']} sheets / {base['programs']} programs vs {c['name']} "
                          f"{c['sheets']} / {c['programs']} (fewer sheets, not more programs, D180)")
        return c, f"{mode}: {c['name']}"
    al = allowance(s['repeat_extra_max'], base['sheets'])
    ok = [c for c in ok if c['sheets'] <= base['sheets'] + al + 1e-9]
    key = lambda c: (c['sheets'], c['programs'], c['net_mm'] if short and c.get('net_mm') is not None else 0, c.get('k', 0), c['name'])
    better = [c for c in ok if c['sheets'] < base['sheets'] or c['programs'] < base['programs'] or
              (short and c['sheets'] == base['sheets'] and c['programs'] == base['programs'] and c.get('net_mm') is not None
               and base.get('net_mm') is not None and c['net_mm'] < base['net_mm'] - 1e-6)]
    if not better: return base, ''
    c = min(better, key=key)                       # fewest sheets, then fewest programs, then (short) shortest net cut
    return c, (f"hybrid_repeat: {c['name']} {c['sheets']} sheets / {c['programs']} programs vs hybrid {base['sheets']} / "
               f"{base['programs']} (allowance {s['repeat_extra_max']} = {al:g})")
