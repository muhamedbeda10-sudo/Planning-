# D211 batch per model (Beda 09-12 15:50 / card 15:59 'yes, and the best is applied by itself'): the units of one model are
# cut in batches of K whole units on EVERY thickness of the model, so each batch closes K complete units (cut, delivered,
# then the next model), as the operator cuts 6 sets together for near-optimal scrap. The engine finds the best K per model
# and shows the options; Beda may pick any K (bigger or smaller); without a pick the best K is applied.
#
# Options of a model = for each K: its week's units as kits of K units (nest_modes.plan_repeat, K for every unit type of
# the model), nested once per kit and repeated, the units left over in one nest, on every material + thk + sheet size block
# of the model; summed over the blocks: sheets, sheet area, true area -> utilization / scrap, cutting programs. The nest is
# the rough preview's (nest_preview: rectangles + the operator's own programs where the build reuses them, D174), so the
# study takes seconds; the final true-shape nest falls between the true-area bound and these sheets.
# Best K = least sheet area (= best utilization), then fewest programs, then the smaller K. Next to the options: the
# layout of today's rule (each block's own kit size, D163) as the reference.
# Deterministic: fixed model / block / K order, no clock, no randomness.
import json, os, sys
import pandas as pd
import nesting as N
import nest_engine as ne
import nest_preview as PV

MAX_K = 30         # kit sizes tried: 1 .. the model's units, at most the plan's 30 units of each assembly a day (D074):
                   # a bigger batch cannot be one day


def model_units(sched):
    """{model: units of the week} = per model the most units of one assembly over the week (a unit = one set)."""
    per = {}
    for us in sched.values():
        for u in us:
            k = (u['model'], u['assy']); per[k] = per.get(k, 0) + int(u['units'])
    out = {}
    for (m, _), n in per.items(): out[m] = max(out.get(m, 0), n)
    return dict(sorted(out.items()))


def model_rows(L, sched, model):
    """the plan rows (nest_preview.day_rows) of all the week's units of `model`, as one day: one order line keeps its rows,
    so kits group units of the same parts whatever their MO (plan_repeat)."""
    merged = {}
    for us in sched.values():
        for u in us:
            if u['model'] != model: continue
            k = (u.get('so'), u.get('mo'), u['assy']); merged[k] = merged.get(k, 0) + int(u['units'])
    entries = [dict(model=model, so=s, mo=mo, assy=a, units=n) for (s, mo, a), n in merged.items()]
    return PV.day_rows(L, {'BATCH': entries})


def kit_sizes(units):
    return list(range(1, min(int(units), MAX_K) + 1))


def _blocks(lib, D):
    """the model's blocks: (machine, mat, thk, size) -> rows R, sheet W x H, edges to nest with, piece areas, program key."""
    out = []
    for (mch, _, mt, t, sz), blk in D.groupby(['machine', 'o', 'mat', 'thk', 'size'], sort=True):
        SW, SH = [int(x) for x in sz.split('x')]
        R = PV._rows(lib, blk.assign(rid=blk.index, pull_from=''), t)
        out.append(dict(machine=mch, mat=mt, thk=float(t), size=sz, R=R, SW=SW, SH=SH, edges=N._edges(R, SW, SH),
                        rows=R.to_dict('records'), area={int(x.rid): float(x.area) for x in R.itertuples()}, sig=N._gsig(R)))
    return out


def _nest(lib, b, k):
    """the block's sheets as kits of k units (every unit type of the block), the rest in one nest; k None = today's rule
    (the D163 kit size search, the build's choice). Of the block's sheet edges the one with fewer sheets, the usual one first."""
    return min((_nest_at(lib, b, k, e) for e in b['edges']), key=len)


def _nest_at(lib, b, k, edge):
    R, SW, SH = b['R'], b['SW'], b['SH']
    m0 = ne.MARGIN; ne.MARGIN = edge
    try:
        if k is None: return PV._nest_block(R, SW, SH, edge, lib)[0]
        return PV.kit_layout(lib, R, SW, SH, edge, k, b['rows'])
    finally:
        ne.MARGIN = m0


def _measure(lib, blocks, k):
    """the sheets, sheet area, piece area and programs of the model's blocks nested with kit size k."""
    S = dict(sheets=0, sheet_area=0.0, area=0.0, programs=0, blocks=[])
    for b in blocks:
        bins = _nest(lib, b, k)
        a = sum(b['area'][int(p.key)] for s in bins for p in s.placed); sa = b['SW'] * b['SH']
        prog = len({b['sig'](s) for s in bins})
        S['sheets'] += len(bins); S['sheet_area'] += len(bins) * sa; S['area'] += a; S['programs'] += prog
        S['blocks'].append(dict(mat=b['mat'], thk=b['thk'], size=b['size'], sheets=len(bins), programs=prog))
    util = 100.0 * S['area'] / S['sheet_area'] if S['sheet_area'] else 0.0
    return dict(k=k, sheets=S['sheets'], sheet_area_m2=round(S['sheet_area'] / 1e6, 3), util_pct=round(util, 1),
                scrap_pct=round(100.0 - util, 1) if S['sheet_area'] else 0.0, programs=S['programs'], blocks=S['blocks'])


def best(options):
    """least sheet area (best utilization), then fewest programs, then the smaller K."""
    return min(options, key=lambda o: (o['sheet_area_m2'], o['programs'], o['k'])) if options else None


def study_model(L, sched, model, units, ks=None, lib=None):
    """-> dict(model, units, options [per K], best_k, today (each block's own kit size, D163)) or None (no Bodor rows)."""
    lib = lib if isinstance(lib, PV._Lib) else PV._Lib(lib)
    D = model_rows(L, sched, model)
    if not len(D): return None
    blocks = _blocks(lib, D)
    opts = [_measure(lib, blocks, k) for k in (ks or kit_sizes(units))]
    today = _measure(lib, blocks, None); today['k'] = 'per thickness'
    b = best(opts)
    return dict(model=model, units=units, options=opts, best_k=b['k'] if b else None, today=today)


_LIB = None


def _one(job):
    """one model in a worker process (one library per process)"""
    global _LIB
    if _LIB is None: _LIB = PV._Lib(None)
    return study_model(*job, lib=_LIB)


def study(L, sched, models=None, workers=None):
    """the options of every model of the week (or of `models`), each model in its own process (the models are
    independent) -> {model: study_model}, in model order."""
    mu = model_units(sched)
    jobs = [(L, sched, m, mu[m]) for m in (models or mu)]
    if workers == 1 or len(jobs) < 2:
        res = [study_model(*j, lib=PV._Lib(None)) for j in jobs]
    else:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=min(workers or os.cpu_count() or 1, len(jobs)), **PV.pool_args()) as ex:
            res = list(ex.map(_one, jobs))
    return {j[2]: r for j, r in zip(jobs, res) if r}


def chosen(study_out, picks=None):
    """D211: the batch size per model the build applies: Beda's pick where he made one, else the best K."""
    picks = {m: int(k) for m, k in (picks or {}).items() if int(k) >= 1}
    return {m: picks.get(m, r['best_k']) for m, r in study_out.items() if picks.get(m, r['best_k'])}


def main(argv):
    """run_thu.py (scheduler plans, after the rates pass): batch_study.py L_rates.pkl sched.json(rates) study.json picks.json
    batch_k.json. A study already in the folder (Generate nesting / new batch picks of the same plan: same inputs) is reused;
    batch_k.json = Beda's picks (picks.json {model: K}, when there) over the best K of each model."""
    L_, S_, out_f, picks_f, bk_f = argv[1:6]
    if os.path.exists(out_f):
        out = json.load(open(out_f, encoding='utf-8'))
    else:
        out = study(pd.read_pickle(L_), N.week_sched(json.load(open(S_, encoding='utf-8'))))
        with open(out_f, 'w', encoding='utf-8', newline='\n') as f_:
            json.dump(out, f_, ensure_ascii=False, indent=1, default=str)
    picks = json.load(open(picks_f, encoding='utf-8')) if os.path.exists(picks_f) else {}
    bk = chosen(out, picks)
    with open(bk_f, 'w', encoding='utf-8', newline='\n') as f_:
        json.dump(bk, f_, ensure_ascii=False, indent=1, sort_keys=True)
    for m, r in out.items():
        b = next(o for o in r['options'] if o['k'] == r['best_k'])
        print(f"{m}: {r['units']} units, best batch {r['best_k']} = {b['sheets']} sheets, {b['util_pct']}% used, "
              f"{b['programs']} programs (each thickness its own kit: {r['today']['sheets']} sheets / {r['today']['programs']} "
              f"programs) -> batch {bk.get(m)}" + (' (picked)' if m in picks else ''))


if __name__ == '__main__':
    main(sys.argv)
