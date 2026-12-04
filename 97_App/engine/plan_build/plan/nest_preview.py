# D081 fast rough nesting preview (Beda 03-12: "the preview needs no exact drawing"). Gives, in seconds, per expected sheet:
# day, machine, material + thk + sheet size, contents (model, assembly, part, pieces), approx utilization, and the totals the
# compare table needs (sheets, scrap %, programs). Rectangles (MaxRects of nesting.py, the same rows and part sizes the
# real build uses) + the operator's own programs where the build would reuse them (D108: nesting._patterns_first, the
# rest after the programs by rectangles); the true-shape hybrid runs only on "Generate nesting". The four nesting methods (nest_modes.NEST_METHODS,
# D080) are applied the same way the build applies them:
#   operator    = unit-repeat kits (kit size K searched per block, D097; the mixed layout instead when it needs fewer sheets
#                 with not more programs, D117), edge NR02 3 mm (D100), no pull-ahead
#   repeat_fill = unit-repeat kits (the mixed layout instead when it needs fewer sheets with not more programs, D114), then
#                 the free space of each sheet takes same material + thk + size pieces of the later days of the week: a model
#                 already on that sheet first, then fillers (D101 / NR31); pulled pieces leave their own day (that day's
#                 nest is reduced)
#   hybrid      = mixed rectangles per block (kits by model, loose, fillers; all-mixed if fewer sheets), pull-ahead
#   auto        = per block the repeat layout if sheets <= hybrid + max(1, 3%) and fewer programs, else hybrid; pull-ahead
# Expected gap vs the final nest: the true-area lower bound per block (ceil(true area / sheet area)) is reported next to the
# preview sheets; the final true-shape nest falls between the two (median sheet gap of rectangles vs true shapes ~5.5%).
# Deterministic: fixed row order, no clock, no randomness.
import copy, math, os
import pandas as pd
import nesting as N
import nest_engine as ne
import nest_modes as NM

METHODS = tuple(NM.NEST_METHODS)
TYPICAL_GAP_PCT = 5.5          # median sheet gap rectangles -> true shapes (D058 bench, coordinator 03-12)


def day_rows(L, sched):
    """L = rates rows of plan.py (day 'RATES': model, so, mo, assy, units of the order line, qty for all its units, sheets...);
    sched = {day: [dict(model, so, mo, assy, units)]} of the scheduler. -> plan rows per day (qty = pieces per unit x units of
    the day, sheets likewise), in day order, Bodor rows only (what the nest covers)."""
    L = L[L.machine.astype(str).str.startswith('Bodor') & (L.qty > 0) & (L.units > 0)].copy()
    by_line = {k: g for k, g in L.groupby(['model', 'so', 'mo', 'assy'], sort=False)}
    by_ma = {k: g for k, g in L.groupby(['model', 'assy'], sort=False)}
    out = []
    for day, us in sched.items():
        for u in us:
            g = by_line.get((u['model'], u['so'], u['mo'], u['assy']))
            if g is None:
                g = by_ma.get((u['model'], u['assy']))
                if g is None: continue
                g = g[g.so == g.so.iloc[0]]                              # one order line of the model as the unit pattern
            for r in g.itertuples(index=False):
                pcs = r.qty / r.units
                q = int(round(pcs * u['units']))
                if q <= 0: continue
                d = r._asdict(); d.update(day=day, so=u['so'], mo=u['mo'], units=int(u['units']), qty=q,
                                          sheets=round(float(r.sheets) / r.units * u['units'], 4))
                out.append(d)
    D = pd.DataFrame(out)
    if len(D):
        D['o'] = D.mat.map(N.ORDER_M).fillna(9)
        D = D.reset_index(drop=True)
    return D


class _Lib:
    """nesting.Library with shape() memoised per part pattern (the preview asks the same part thousands of times; the answer
    depends only on these fields, so the result is identical and the preview ~5x faster)."""
    def __init__(self, lib=None):
        self.lib = lib or N.Library(); self.O = self.lib.O; self._c = {}; self.warn = []

    def util(self, *a): return self.lib.util(*a)

    def shape(self, r, g):
        g_ = (lambda k: getattr(r, k, None)) if not isinstance(r, pd.Series) else r.get
        q = max(int(g_('qty') or 1), 1)
        k = (g_('model'), N.base_part(g_('part')), float(g_('thk')), g_('L'), g_('W'), g, g_('size'),
             round(float(g_('sheets') or 0) / q, 6), g_('pc_area'))
        k = tuple(None if (isinstance(x, float) and x != x) else x for x in k)
        if k not in self._c: self._c[k] = self.lib.shape(r, g)
        return self._c[k]


def _rows(lib, blk, t):
    return pd.DataFrame([N._row(lib, r, t) for r in blk.itertuples()])


def _solve(lib, R, SW, SH, edge):
    """rectangles of R, the operator's programs first when that needs no more sheets (D098 / D108: the same rule as the
    build, nesting._patterns_first; the rest after the programs by rectangles). lib None = rectangles only. As in the
    build a reuse that fails keeps the rectangles; the reason goes to lib.warn (the preview's `warnings`)."""
    rect = lambda S: N._rect(S, SW, SH)
    alone = rect(R)
    if lib is None: return alone
    try:
        return N._patterns_first(lib, R, SW, SH, edge, alone, rect)
    except Exception as e:
        w = f'operator pattern reuse failed ({type(e).__name__}: {str(e)[:60]}): rectangles'
        if hasattr(lib, 'warn') and w not in lib.warn: lib.warn.append(w)
        return alone


def _repeat_layouts(lib, R, SW, SH, edge, opts=None):
    """D097: the repeat layouts as the build nests them (nest_modes.search_kit), rectangles -> [best first]."""
    def layout(k, k_main):
        bins = NM.compose(NM.plan_repeat(rows, k), lambda pcs, kk: _solve(lib, N._sub(R, pcs, kk), SW, SH, edge), N._relabel)
        return dict(name=f'unit_repeat_{k_main}', k=k_main, sheets=len(bins), programs=len({sig(b) for b in bins}),
                    net_mm=None, bins=bins)
    rows = R.to_dict('records'); sig = N._gsig(R)                        # programs counted as the build counts them
    return NM.search_kit(rows, SW * SH, layout, **(opts or {}))[1]


def _sig(b):
    """a sheet's program by positions only: for the reported count of a block, whose sheets may hold pulled pieces of other
    days; the choice between layouts counts with nesting._gsig, as the build does."""
    return tuple(sorted((round(p.x), round(p.y), round(p.w), round(p.h)) for p in b.placed))


def _nest_block(R, SW, SH, method, edge, lib=None):
    """the block's sheets by `method` and the layout kind; lib (its outlines) = also the operator's programs (D108)."""
    m = NM.NEST_METHODS[method]; mode = m['nest_mode']
    m0 = ne.MARGIN; ne.MARGIN = edge
    try:
        h = _solve(lib, R, SW, SH, edge); sig = N._gsig(R)
        if mode == 'hybrid': return h, 'hybrid'
        s = dict(nest_mode=mode, repeat_extra_max=m['repeat_extra_max'] or '0', cut_path='off',
                 sheet_limit='none')                                    # repeat vs hybrid by the build's own rule (D097 / D114)
        base = dict(name='hybrid', sheets=len(h), programs=len({sig(b) for b in h}), net_mm=None, bins=h)
        c, _ = NM.choose(base, _repeat_layouts(lib, R, SW, SH, edge, NM.search_opts(s, len(h))), s)
        return c['bins'], ('hybrid' if c is base else 'repeat')
    finally:
        ne.MARGIN = m0


def _pull(lib, bins, D, di, days, key, t, done):
    """fill the free space of `bins` with pieces of the same material + thk + size from the later days of the week; D rows
    of the source days lose those pieces. Which pieces as the build (nesting.PULL_SCOPE, NR31): same_model_fillers (D101) =
    a model already on that sheet first, then fillers on any sheet, nearest day first, bigger first; any = D045 (any model,
    nearest day first, bigger first). -> {rid: pcs} placed (rid = source row)."""
    mt, sz = key
    src = D[D.day.isin(days[di + 1:]) & (D.mat == mt) & ((D.thk - t).abs() < 1e-6) & (D['size'] == sz) & (D.qty > 0)]
    if not len(src): return {}
    model_of = lambda key: D.at[key if key >= 0 else -1 - key, 'model']
    main = lambda key: not N.is_filler(N.group_of(D.loc[key if key >= 0 else -1 - key]), t)
    on = N.sheet_models(bins, model_of, main); on_all = set().union(*on) if on else set()
    cand = []
    for r in src.itertuples():
        g_ = N.group_of(r)
        rank = N.pull_rank(r.model, g_, t, on_all) if N.PULL_SCOPE != 'any' else 0     # any: nearest day, bigger first
        if rank is None: continue
        s_ = lib.shape(r, g_); cand.append(((rank, days.index(r.day), -(s_['L'] * s_['W']), r.Index), s_))
    got = {}
    for (rank, _, _, ix), s_ in sorted(cand, key=lambda c: c[0]):
        q = int(D.at[ix, 'qty']); m_ = D.at[ix, 'model']
        order = [i for i in sorted(range(len(bins)), key=lambda i: (bins[i].used(), i)) if not N.needs_sheet(rank) or m_ in on[i]]
        n = 0
        while n < q:
            placed = False
            for i in order:
                f = bins[i].find(s_['L'] + ne.GAP, s_['W'] + ne.GAP)
                if f:
                    bins[i].put(-1 - ix, *f[1:]); placed = True; break
            if not placed: break
            n += 1
        if n:
            D.at[ix, 'qty'] = q - n; D.at[ix, 'sheets'] = float(D.at[ix, 'sheets']) * (q - n) / q
            D.at[ix, 'pulled'] = int(D.at[ix, 'pulled']) + n
            got[ix] = n
    return got


def preview(L, sched, method, lib=None, keep_sheets=True, rects=True, days=None):
    """-> dict(method, totals, sheets [...], blocks [...]) for the schedule `sched` and nesting method `method`; rects = the
    piece rectangles per sheet for its picture (a plan's own preview; not needed by simulate / compare).
    days (D118) = the days to show when `sched` is the whole week: each as the week makes it (nesting.build): it takes
    pieces of any later day of the week and has lost what the earlier days took. None = every day of `sched`."""
    rects_on = keep_sheets and rects
    if method not in METHODS: raise ValueError(f'nest method {method!r}: not one of {METHODS}')
    lib = lib if isinstance(lib, _Lib) else _Lib(lib)
    D = day_rows(L, sched)
    if not len(D):
        return dict(method=method, totals=dict(sheets=0, lower_bound=0, scrap_pct=0.0, programs=0, pulled_pcs=0, operator_sheets=0), sheets=[], blocks=[], warnings=[])
    D['pulled'] = 0
    made = set(D.day if days is None else days); days = list(dict.fromkeys(D.day)); pull = NM.NEST_METHODS[method]['pull']
    last = max((i for i, d in enumerate(days) if d in made), default=-1)
    edge_all = float(N._NR['NR23']) if NM.NEST_METHODS[method]['edge'] == 'NR23' else None
    sheets, blocks = [], []
    T = dict(sheets=0, lower_bound=0, area=0.0, sheet_area=0.0, programs=0, pulled_pcs=0, operator_sheets=0)
    for di, d in enumerate(days[:last + 1]):
        if d not in made and not pull: continue         # without pull-ahead a day depends on its own rows only
        G = D[(D.day == d) & (D.qty > 0)]
        for (mch, o_, mt, t, sz), blk in G.groupby(['machine', 'o', 'mat', 'thk', 'size'], sort=True):
            SW, SH = [int(x) for x in sz.split('x')]
            R = _rows(lib, blk.assign(rid=blk.index, pull_from=''), t)
            edge = edge_all if edge_all is not None else N._edge_for(R, SW, SH)
            bins, lay = _nest_block(R, SW, SH, method, edge, lib)
            got = {}
            if pull:
                m0 = ne.MARGIN; ne.MARGIN = edge
                try: got = _pull(lib, bins, D, di, days, (mt, sz), t, None)
                finally: ne.MARGIN = m0
            if d not in made: continue                  # an earlier day of the week: only what it takes from the shown days
            # contents per sheet: own rows (rid = D index) and pulled pieces (key = -1 - source index)
            area = {int(x.rid): float(x.area) for x in R.itertuples()}
            for ix in got:
                s_ = lib.shape(D.loc[ix], N.group_of(D.loc[ix])); area[-1 - ix] = float(s_['area'])
            sa = SW * SH; prog = len({_sig(b) for b in bins})
            lb = math.ceil(sum(area[int(p.key)] for b in bins for p in b.placed) / sa - 1e-9) if bins else 0
            T['sheets'] += len(bins); T['lower_bound'] += lb; T['programs'] += prog; T['pulled_pcs'] += sum(got.values())
            T['sheet_area'] += len(bins) * sa
            ops = [N.NP.program_of(b) or '' for b in bins]; n_op = sum(1 for x in ops if x); T['operator_sheets'] += n_op
            blocks.append(dict(day=d, machine=mch, mat=mt, thk=float(t), size=sz, edge=edge, layout=lay, sheets=len(bins),
                               lower_bound=lb, programs=prog, pulled_pcs=sum(got.values()), operator_sheets=n_op))
            for k, b in enumerate(bins, 1):
                a = sum(area[int(p.key)] for p in b.placed); T['area'] += a
                if not keep_sheets: continue
                cont, idx, rects = {}, {}, []
                for p in b.placed:
                    key = int(p.key); src = D.loc[-1 - key] if key < 0 else D.loc[key]
                    c = (src.model, src.assy, N.base_part(src.part), (src.day if key < 0 else ''))
                    cont[c] = cont.get(c, 0) + 1
                    # Beda 03-12 "I want pictures here": the rectangle of each piece (mm, sheet origin bottom-left) and
                    # the index of its row in parts, so the screen can draw the sheet (a sketch, not the true shapes)
                    if rects_on: rects.append([round(float(p.x)), round(float(p.y)), round(float(p.w)), round(float(p.h)), idx.setdefault(c, len(idx))])
                sh = dict(day=d, machine=mch, mat=mt, thk=float(t), size=sz, n=k, of=len(bins), layout=lay, util=round(a / sa * 100, 1),
                          operator_program=ops[k - 1],
                          parts=[dict(model=m, assy=a_, part=pt, qty=q, pulled_from=pf) for (m, a_, pt, pf), q in cont.items()])
                if rects_on: sh['rects'] = rects
                sheets.append(sh)
    scrap = 100.0 * (1 - T['area'] / T['sheet_area']) if T['sheet_area'] else 0.0
    gap = T['sheets'] - T['lower_bound']
    totals = dict(sheets=T['sheets'], lower_bound=T['lower_bound'], scrap_pct=round(scrap, 1), programs=T['programs'],
                  pulled_pcs=T['pulled_pcs'], util_pct=round(100 - scrap, 1), operator_sheets=T['operator_sheets'],
                  expected_gap=dict(sheets_over_bound=gap, pct_over_bound=round(100.0 * gap / max(T['sheets'], 1), 1),
                                    typical_pct=TYPICAL_GAP_PCT,
                                    note=f"rectangles{' + %d operator program sheets' % T['operator_sheets'] if T['operator_sheets'] else ''}; the final "
                                         f"true-shape nest is expected between {T['lower_bound']} (true-area bound) "
                                         f"and {T['sheets']} sheets, typically ~{TYPICAL_GAP_PCT:g}% fewer than this preview"))
    return dict(method=method, totals=totals, sheets=sheets, blocks=blocks, pictures=rects_on, warnings=list(lib.warn))


def _one(a):
    L, sched, m, keep = a
    return m, preview(L, sched, m, None, keep_sheets=keep)


def compare(L, sched, selected=None, workers=None):
    """the four nesting methods on one schedule, each in its own process (Beda: use the cores). -> (totals per method,
    the full preview of `selected`). Deterministic: every method is computed on its own, in a fixed order of results."""
    from concurrent.futures import ProcessPoolExecutor
    jobs = [(L, sched, m, m == selected) for m in METHODS]
    if workers == 1:
        res = dict(map(_one, jobs))
    else:
        with ProcessPoolExecutor(max_workers=workers or len(jobs)) as ex:
            res = dict(ex.map(_one, jobs))
    return {m: res[m]['totals'] for m in METHODS}, (res[selected] if selected else None)


if __name__ == '__main__':          # run_thu.py (preview build): python nest_preview.py L_rates.pkl sched.json <method> <out.json>
    import json, os, sys, time
    t0 = time.time()
    L_ = pd.read_pickle(sys.argv[1]); S_ = json.load(open(sys.argv[2], encoding='utf-8'))
    wk_ = os.path.join(os.path.dirname(os.path.abspath(sys.argv[2])), 'sched_week.json')      # D118: the plan these days are days of
    out = preview(L_, json.load(open(wk_, encoding='utf-8')), sys.argv[3], days=list(S_)) if os.path.exists(wk_) else preview(L_, S_, sys.argv[3])
    out['seconds'] = round(time.time() - t0, 1)
    with open(sys.argv[4], 'w', encoding='utf-8', newline='\n') as f_:      # compact: the piece rectangles make it large
        json.dump(out, f_, ensure_ascii=False, separators=(',', ':'), default=str)
    t = out['totals']; print(f"rough nesting preview ({sys.argv[3]}): {t['sheets']} sheets (true-area bound {t['lower_bound']}), "
                            f"scrap {t['scrap_pct']}%, {t['programs']} programs, {out['seconds']} s")
