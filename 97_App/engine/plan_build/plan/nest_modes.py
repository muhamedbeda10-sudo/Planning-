# D072 nest settings = user options per run (Beda 02-12 16:14 / 16:23 / 16:25, via coordinator). One module for the plan
# build (nesting.py) and the bench, so both choose the same way.
#   nest_mode        hybrid | hybrid_repeat | unit_repeat_best | unit_repeat_1 | unit_repeat_2   (default hybrid_repeat)
#                    hybrid        = D060 hybrid per block (true shapes vs rectangles, fewer sheets wins)
#                    unit_repeat_K = the parts of K units of each unit type (same model + same parts per unit, any MO)
#                                    nested once and that nest repeated units // K times (one cutting program); the units left
#                                    over and the loose rows (pull-ahead rows, rows that are not whole units) in one mixed nest
#                    unit_repeat_best = D091 (Beda 03-12): the kit size K (units per repeat kit) is searched per block, the one
#                                    with the fewest sheets wins (then fewest programs, then the smaller K), as the operator
#                                    cuts 3 units per 3 mm sheet or 3 units on two 5 mm sheets (kit_sizes / best_kit)
#                    hybrid_repeat = hybrid, plus the best unit-repeat layout (D091 kit size search; was K = 1 and 2); taken when its
#                                    sheets <= hybrid sheets + repeat_extra_max and it has fewer unique programs (or fewer
#                                    sheets); otherwise hybrid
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
OPTIONS = dict(nest_mode=('hybrid', 'hybrid_repeat', 'unit_repeat_best', 'unit_repeat_1', 'unit_repeat_2'), cut_path=('off', 'short'))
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
#   operator    = pure unit-repeat like CypNest: the parts of K units (D091: K searched, fewest sheets) nested once per thickness and repeated, gap 0 (NR01),
#                 edge 1.5 mm (NR23), no pull-ahead
#   repeat_fill = unit-repeat (D091 kit size) + the free space of every sheet filled with same material + thk + sheet size parts pulled from
#                 the nearest later days of the same week (D045 / D049); the source day keeps only what was not pulled, so
#                 the last batch of a model gets a reduced nest (its pulled pieces are loose rows, not whole units)  [default]
#   hybrid      = full mixed D060 hybrid per block (fewest sheets), pull-ahead on
#   auto        = per block: the repeat layout when it adds <= max(1 sheet, 3%) over the hybrid and has fewer programs,
#                 else the hybrid (D072 hybrid_repeat), pull-ahead on
NEST_METHODS = {
    'operator':    dict(nest_mode='unit_repeat_best', pull=False, edge='NR23', repeat_extra_max=None),
    'repeat_fill': dict(nest_mode='unit_repeat_best', pull=True, edge=None, repeat_extra_max=None),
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


BEST = 'best'          # repeat_ks value: the kit size is searched per block (D091)


def repeat_ks(mode):
    return {'hybrid': (), 'hybrid_repeat': (BEST,), 'unit_repeat_best': (BEST,), 'unit_repeat_1': (1,), 'unit_repeat_2': (2,)}[mode]


KIT_MAX_SHEETS = 4.0   # D091: kits up to about 4 sheets of pieces are tried
KIT_FILL_MAX = 0.97    # D091: no operator sheet is filled above ~97 % (308 layouts), so a kit needs >= area / 97 % sheets


def kit_sizes(unit_area, units, sheet_area, max_sheets=KIT_MAX_SHEETS, fill=KIT_FILL_MAX):
    """D091: kit sizes K to try for a block of `units` units of `unit_area` each -> [(bound, K)] in the order to try:
    bound = sheets of the whole repeat layout if every kit and the rest fill their sheets to `fill` (copies x kit sheets +
    rest sheets); lowest bound first, then the smaller K. K runs from 1 to the size whose pieces need `max_sheets` sheets,
    and never above the units. The caller stops once a bound is above the best layout found."""
    need = lambda n: math.ceil(n * unit_area / (sheet_area * fill) - 1e-9) if n else 0
    kmax = max(1, min(int(units), int(max_sheets * sheet_area // unit_area)))
    return sorted(((units // k) * need(k) + need(units % k), k) for k in range(1, kmax + 1))


def best_kit(cands):
    """D091: fewest sheets, then fewest cutting programs, then the smaller kit. cands = [dict(k, sheets, programs)]."""
    return min(cands, key=lambda c: (c['sheets'], c['programs'], c['k'])) if cands else None


def kit_order(rows, area, sheet_area):
    """D091: [(bound, K)] to try for a block (kit_sizes of its main unit type = most units x unit area); [] if no whole
    units. rows = block rows (as plan_repeat), area = {rid: true area of one piece}."""
    kits = plan_repeat(rows, 1)['kits']
    if not kits: return []
    ua = lambda x: sum(area[r] * n for r, n in x['canon'].items())
    main = max(kits, key=lambda x: x['units'] * ua(x))
    return kit_sizes(ua(main), main['units'], sheet_area)


def search_kit(rows, area, sheet_area, layout):
    """D091 kit size search of one block: K in kit_order, stop once a bound is above the best found. layout(k) ->
    dict(k, sheets, programs, ...) or None (that K cannot be nested). -> (best or None, [every layout tried])."""
    best, tried = None, []
    for bound, k in kit_order(rows, area, sheet_area):
        if best is not None and bound > best['sheets']: break
        c = layout(k)
        if c is None: continue
        tried.append(c); best = best_kit([x for x in (best, c) if x])
    return best, tried


# ------------------------------------------------------------------ unit kits
def plan_repeat(rows, k):
    """rows = iterable of dicts / namedtuples with rid, model, mo, units, qty, pull_from, assy, part (block rows).
    A unit = the rows of one model + MO + units count whose pieces are whole units (pull-ahead rows and rows that are not
    whole units are loose). Units of the same model with the same parts and pieces per unit are the same unit type, whatever
    their MO: K units of a type are nested ONCE (kit, with the rows of the type's first MO as canonical rows) and that nest is
    repeated (units of the type // K) times; each copy's pieces go to the MOs of the K units it covers (placement order).
    The units left over (units % K) and the loose rows go to one mixed rest nest.
    -> dict(kits=[dict(model, canon {rid: pcs}, copies [{canon rid: [(rid, pcs), ...]}], units)], rest {rid: pcs})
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
    kits = []
    for (m, comp), mem in sorted(types.items(), key=lambda kv: repr(kv[0])):
        seq = [i for i, (_, u, _) in enumerate(mem) for _ in range(u)]   # unit slots in MO order -> member index
        n = len(seq) // k; canon = mem[0][2]
        if n:
            copies = []
            for j in range(n):
                cnt = sorted(Counter(seq[j * k:(j + 1) * k]).items())
                copies.append({canon[pid]: [(mem[i][2][pid], p * c) for i, c in cnt] for pid, p in comp})
            kits.append(dict(model=m, canon={canon[pid]: p * k for pid, p in comp}, copies=copies, units=n * k))
        for i, c in sorted(Counter(seq[n * k:]).items()):
            for pid, p in comp:
                rid = mem[i][2][pid]; rest[rid] = rest.get(rid, 0) + p * c
    return dict(k=k, kits=kits, rest=dict(sorted(rest.items())))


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
        one = solve(kit['canon'], plan['k'])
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
    if mode.startswith('unit_repeat_'):
        if ok: return ok[0], f"{mode}: {ok[0]['name']}"
        return base, f"{mode}: over sheet_limit {s['sheet_limit']} ({cands[0]['sheets']} vs hybrid {base['sheets']}), hybrid kept"
    al = allowance(s['repeat_extra_max'], base['sheets'])
    ok = [c for c in ok if c['sheets'] <= base['sheets'] + al + 1e-9]
    key = lambda c: (c['sheets'], c['programs'], c['net_mm'] if short and c.get('net_mm') is not None else 0, c['name'])
    better = [c for c in ok if c['sheets'] < base['sheets'] or c['programs'] < base['programs'] or
              (short and c['sheets'] == base['sheets'] and c['programs'] == base['programs'] and c.get('net_mm') is not None
               and base.get('net_mm') is not None and c['net_mm'] < base['net_mm'] - 1e-6)]
    if not better: return base, ''
    c = min(better, key=key)                       # fewest sheets, then fewest programs, then (short) shortest net cut
    return c, (f"hybrid_repeat: {c['name']} {c['sheets']} sheets / {c['programs']} programs vs hybrid {base['sheets']} / "
               f"{base['programs']} (allowance {s['repeat_extra_max']} = {al:g})")
