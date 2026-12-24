# python report.py <out_dir>          -> per method: blocks, our sheets vs the operator's, lower bound, programs, failures
# python report.py <out_dir> kits     -> batch study: per block, sheets / programs / scrap of every kit size K and the mix
# python report.py <out_dir> orders   -> #465: per order job (order x material x thickness x sheet), the operator's nest, the
#                                        engine's whole order and, when run, the same order day by day (O###-uN), each with
#                                        sheets, use, weak sheets and programs; writes orders_report.csv + orders_report.md
import json, glob, os, sys
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import keys
OUT = sys.argv[1]
R = pd.DataFrame([json.load(open(f)) for f in sorted(glob.glob(os.path.join(OUT, '*.json')))])
if 'error' not in R: R['error'] = None
fail, R = R[R.error.notna()], R[R.error.isna()]
for b in fail.itertuples(): print('FAILED', b.method, b.block, str(b.error).strip().splitlines()[-1][:120])
MODE = sys.argv[2] if len(sys.argv) > 2 else ''
R = R[R.block.str.startswith('O' if MODE == 'orders' else 'B')] if len(R) else R     # O### order jobs, B### blocks
if R.empty: sys.exit(f'no {"order" if MODE == "orders" else "block"} results in {OUT}')
if MODE == 'orders':
    for c, v in (('fallback', ''), ('true_shapes', False), ('weak', 0), ('op_weak', 0)):
        if c not in R: R[c] = v                    # results of a bench run before #465
    J = R.block.map(keys.job)                      # (order id, units a day or 0)
    R = R.assign(job=J.str[0], per_day=J.str[1], shapes=[('rectangles' if m == 'rect' else 'rectangles (Nestbolt missing)' if f else 'true shapes' if t else 'rectangles')
                                             for m, f, t in zip(R.method, R.fallback.fillna(''), R.true_shapes)])
    O = pd.read_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'orders.csv')).set_index('order')
    out = []
    for (m, j), g in R.groupby(['method', 'job'], sort=True):
        o = O.loc[j]; w = g[g.per_day == 0]; d = g[g.per_day > 0]
        r = dict(method=m, order=j, folder=o.folder, mat=o.mat, thk=o.thk, sheet=o.sheet, units=o.units, case=o.case,
                 op_sheets=o.op_sheets, op_use=g.op_util.iloc[0], op_weak=g.op_weak.iloc[0], op_programs=o.op_programs)
        for tag, x in (('whole', w), ('by_day', d)):
            x = x.sort_values('per_day').head(1)
            if len(x):
                x = x.iloc[0]
                r.update({f'{tag}_sheets': x.sheets, f'{tag}_use': x.util, f'{tag}_weak': x.weak, f'{tag}_programs': x.programs, f'{tag}_lb': x.lb})
                if tag == 'by_day': r.update(per_day=x.per_day, days=x.days)
                r['shapes'] = x.shapes
        out.append(r)
    T = pd.DataFrame(out)
    T.to_csv(os.path.join(OUT, 'orders_report.csv'), index=False)

    def cell(r, tag):
        return '—' if pd.isna(r.get(f'{tag}_sheets')) else f"{int(r[f'{tag}_sheets'])} / {r[f'{tag}_use']:.1f}% / {int(r[f'{tag}_weak'])} / {int(r[f'{tag}_programs'])}"
    md = ['Sheets / use / weak sheets / programs. Weak = a sheet used under the low-use limit (NR42). By day = the same pieces, N units a day.', '',
          '| Method | Order | Mat thk | Sheet | Units | Operator | Engine, whole order | Engine, by day | Shapes |', '|---|---|---|---|---|---|---|---|---|']
    for r in T.to_dict('records'):
        by = cell(r, 'by_day') + (f" ({int(r['per_day'])}/day, {int(r['days'])} days)" if not pd.isna(r.get('per_day')) else '')
        md.append(f"| {r['method']} | {r['folder'].split('/')[-1]} | {r['mat']} {r['thk']:g} | {r['sheet']} | {r['units']} | "
                  f"{r['op_sheets']} / {r['op_use']:.1f}% / {r['op_weak']} / {r['op_programs']} | {cell(r, 'whole')} | {by} | {r.get('shapes', '')} |")
    open(os.path.join(OUT, 'orders_report.md'), 'w', encoding='utf-8').write('\n'.join(md) + '\n')
    print('\n'.join(md))
    sys.exit()
if MODE == 'kits':
    for b, g in R.groupby('block'):
        r0 = g.iloc[0]; SW, SH = map(int, r0['size'].split('x')); SA = SW * SH
        print(f"{b} {r0.file.split('/')[-1][:40]} units {r0.units} | operator {r0.op_sheets} sheets / {r0.op_programs} programs, "
              f"scrap {100 - r0.op_util:.1f}% | lower bound {r0.lb}")
        for r in g.sort_values('method', key=lambda s: s.map(keys.kit_k)).itertuples():
            c = r.choice if isinstance(r.choice, dict) else {}
            k = keys.kit_k(r.method)
            if not k: s, p = r.sheets, r.programs
            else:                                  # the K layout itself (the run's choice may be the mixed layout)
                x = [t for t in (c.get('cands') or '').split('; ') if t.startswith(f'unit_repeat_{k} ')]
                if not x: print(f'   {r.method:12s} (no unit_repeat_{k} layout in the run\'s candidates)'); continue
                s, p = map(int, x[0].split(' ')[1].split('/'))
            print(f"   {r.method:12s} sheets {s:3d} programs {p:3d} scrap {100 - 100 * r.true_area / (s * SA):5.1f}%  ({r.runtime_s:.0f} s)")
    sys.exit()
for m, g in R.groupby('method'):
    d = g.sheets - g.op_sheets
    print(f"{m:12s} blocks {len(g):3d} | ours {g.sheets.sum()} operator {g.op_sheets.sum()} lower bound {g.lb.sum()} "
          f"({100 * (g.sheets.sum() / g.op_sheets.sum() - 1):+.1f}%) | fewer {(d < 0).sum()} same {(d == 0).sum()} more {(d > 0).sum()} "
          f"| programs {g.programs.sum()} vs {g.op_programs.sum()} | overlaps {(g.n_bad > 0).sum()} unplaced {(~g.placed_ok).sum()} "
          f"| seconds median {g.runtime_s.median():.0f} max {g.runtime_s.max():.0f}")
    g = g.assign(d=d)
    print(g[g.d != 0].sort_values('d')[['block', 'thk', 'size', 'units', 'sheets', 'op_sheets', 'lb', 'programs', 'op_programs', 'runtime_s']].to_string(index=False))
