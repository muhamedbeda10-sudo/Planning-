# Free nesting (#378, ADR 0039): a free list of Bodor parts and quantities nested and drawn, with its DXF files, without a
# weekly plan. Nothing here is a second planner: a part's rows are the plan's own (plan.py on ONE unit of its model: material,
# thickness and sheet size per ERP, drawing size, D073 names), and the nest is the plan's own (nesting.nest_groups with the
# build's nest settings, the drawings of nesting.draw, the DXF of nest_dxf.write_all). What a plan adds is left out: no
# pull-ahead, no D039 raise to the plan figure, no backlog, no machines' load; every block goes on one 'Bodor' (the operator
# picks the laser), so the same material + thickness + sheet size of every model is nested together.
#   python free_nest.py parts <work folder> <model> [model ...]  -> <work>/parts.json: each model's Bodor parts per unit
#   python free_nest.py nest <job folder>                         -> nests <job>/job.json ({method, lines}) into <job>/out/
# A line = {model, assy, part, thk, mat, size, qty, units}: one of the parts above (the key) and its pieces; units = the
# whole units the line is part of (a quick add of N units of a model), 0 = loose pieces. Progress on stderr (nesting:).
# sheet in a line = the sheet a person chose for it in place of the plan's own size.
# D256: job.json may carry orders [{model, so, mo, due, role: whole | fill, ...}] (a line's `order` = its place in that list), mix, first and
# wishes (nest_wishes.py). fill.lines = the lines of the orders that only fill: beside what lies on the sheets, never a new sheet. The result
# names the order of every part and says what of each order is still to cut.
import json, os, runpy, shutil, sys, time
import parts_source
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.dirname(HERE)
DAY = 'Free'                                     # the one 'day' of a free nesting (its blocks, drawings and file names)
ASSYS = parts_source.PLAN_GROUPS                 # plan.py's plan groups
KEY = ('model', 'assy', 'part', 'thk', 'mat', 'size')
MACHINE = 'Bodor'
OTHER_WAYS = 3                                   # the ways not taken that a block's drawings show too, the best first


def unit_rows(models, work):
    """the plan's own Bodor rows of ONE unit of each model, every plan group (plan.py run in `work`) -> DataFrame"""
    import pandas as pd
    os.makedirs(work, exist_ok=True)
    P = parts_source.load(); laser = set(P.model[P.machine.astype(str).str.startswith(parts_source.LASER)])
    models = [m for m in models if m in laser]
    if not models: return pd.DataFrame()         # a model the library names without one laser part: plan.py has no row to work on
    for f in ('A.pkl', 'B.pkl'): shutil.copy(os.path.join(SRC, f), os.path.dirname(os.path.abspath(work)))
    with open(os.path.join(work, 'sched.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump({DAY: [dict(model=m, assy=a, units=1, so='FREE', mo='FREE') for m in models for a in ASSYS]}, f)
    cwd = os.getcwd(); os.chdir(work)
    try:
        with open(os.devnull, 'w') as quiet, redirect_stdout(quiet):
            runpy.run_path(os.path.join(HERE, 'plan.py'), run_name='plan')
        L = pd.read_pickle('L.pkl')
    finally:
        os.chdir(cwd)
    return L[L.qty > 0].reset_index(drop=True) if len(L) else L


def parts(models, work):
    """{model: [part]} of the models: the key fields, pieces per unit and drawing size (mm), in the plan's order"""
    L = unit_rows(models, work)
    out = {m: [] for m in models}
    for r in L.itertuples():
        out[r.model].append(dict(model=r.model, assy=r.assy, part=r.part, thk=float(r.thk), mat=r.mat, size=r.size, per_unit=int(r.qty),
                                 L=_mm(r.L), W=_mm(r.W)))
    return out


def _mm(v):
    return None if v != v else round(float(v), 1)


def _key(r):
    return tuple(round(float(r[k]), 3) if k == 'thk' else str(r[k]) for k in KEY)


def rows_of(lines, U):
    """the nesting rows of the lines (each from its part's unit row, the pieces and sheets scaled) and the lines that are not
    a Bodor part of their model in today's library"""
    import pandas as pd
    rows, missing, unit = [], [], {}
    for r in U.to_dict('records'): unit.setdefault(_key(r), r)
    for ln in lines:
        r = unit.get(_key(ln))
        if r is None:
            missing.append(dict(ln, reason='not a Bodor part of this model in the library today')); continue
        q = int(ln['qty']); per = float(r['sheets']) / max(int(r['qty']), 1); size = str(ln.get('sheet') or r['size'])
        if not _holds(size, r): missing.append(dict(ln, reason=f'it does not fit a sheet of {size}')); continue       # one such part would stop them all
        if size != r['size']:                      # the sheet a person chose
            per *= _area(r['size']) / _area(size)
        rows.append(dict(r, day=DAY, so=ln.get('so') or 'FREE', mo=ln.get('mo') or f"FREE{ln.get('order', '')}", machine=MACHINE, o=nesting_order(r['mat']), qty=q, size=size,
                         chosen=bool(ln.get('sheet')), units=int(ln.get('units') or 0), sheets=max(0.01, round(per * q, 2)), pull_from='', due=ln.get('due') or ''))
    W = pd.DataFrame(rows)
    if len(W): W['rid'] = range(len(W))
    return W, missing


def _area(size):
    a, b = map(int, size.split('x')); return a * b


def _holds(size, r):
    """with the smallest sheet edge there is; a part without a size is left to the nest"""
    import nesting
    a, b = sorted(map(int, size.split('x'))); L, W = float(r['L']), float(r['W']); e = 2 * nesting.EDGE_MIN - 1e-6
    return L != L or W != W or min(L, W) <= a - e and max(L, W) <= b - e


def _filler(fill, work):
    """the filler lines' rows (rows_of; a line the library no longer has is simply not offered). Best effort: when their
    models cannot be read the job is nested without filler and fill['note'] says why."""
    import pandas as pd
    if not fill.get('lines'): return pd.DataFrame()
    try:
        return rows_of(fill['lines'], unit_rows(sorted({str(x['model']) for x in fill['lines']}), work))[0]
    except Exception as e:
        fill['week'] = None; fill['note'] = f'No filling: the parts of the plan could not be read ({type(e).__name__}: {str(e)[:200]})'
        return pd.DataFrame()


def nesting_order(mat):
    import nesting
    return nesting.ORDER_M.get(mat, 9)                             # the build's material order (build_xlsx3, nest_preview)


NO_DAY = '9999-12-31'                                             # stands for no day while the orders are sorted by theirs
GROUP = ['machine', 'o', 'mat', 'thk', 'size']


def _said(nesting, bk, e):
    why = f"the free room of these sheets was not offered to the smaller ones ({type(e).__name__}: {str(e)[:80]})"
    nesting.progress(why); bk['engine_note'] = '; '.join(filter(None, [bk.get('engine_note'), why]))


def _larger_first(W, blocks, rids=None):
    """A material and thickness on sheets of more than one size: the free room of the larger sheets takes pieces of the smaller ones, where
    that opens fewer sheets and not one more of the larger. The pieces taken are rows of their own. A piece whose sheet a person chose
    stays on it. -> (rows, blocks)"""
    import pandas as pd
    import nesting, nest_ways
    if not nest_ways.rows_on() or nesting.ne.GAP or not nesting.TRUE_SHAPES: return W, blocks
    lib = nesting.library(); stocks = {}
    for bk in blocks: stocks.setdefault((bk['mat'], float(bk['thk'])), []).append(bk)
    for stock, own in stocks.items():
        for size in sorted({bk['size'] for bk in own}, key=_area, reverse=True)[:-1]:
            now = {bk['size']: bk for bk in blocks if (bk['mat'], float(bk['thk'])) == stock}
            if size not in now: continue
            R = W[(W.mat == stock[0]) & (W.thk.astype(float) == stock[1])]; big = now[size]
            small = R[[_area(z) < _area(size) and not c for z, c in zip(R['size'], R.chosen)]]
            if not len(small): continue
            nesting.progress(f'{stock[0]} {stock[1]:g} mm: the free room of the {size} sheets')
            SW, SH = map(int, size.split('x'))
            shaped = pd.DataFrame([nesting._row(lib, r, stock[1]) for r in small.itertuples()])
            try: got = nest_ways.beside(big['rows'], big['bins'], shaped, SW, SH, lib.O, big.get('edge') or nesting.ne.MARGIN)
            except Exception as e: _said(nesting, big, e); continue
            if not got: continue
            T = W.copy(); moved = T[T.rid.isin(got)].copy(); take = moved.rid.map(got)
            for F, q in ((T, T.qty - T.rid.map(got).fillna(0).astype(int)), (moved, take)):
                F['sheets'] = [max(0.01, round(float(s) * int(n) / max(int(o), 1), 2)) for s, n, o in zip(F.sheets, q, F.qty)]; F['qty'] = q.astype(int)
            moved['sheets'] = [max(0.01, round(s * _area(z) / _area(size), 2)) for s, z in zip(moved.sheets, moved['size'])]
            moved['size'] = size; moved['rid'] = [next(rids) for _ in range(len(moved))] if rids else range(int(W.rid.max()) + 1, int(W.rid.max()) + 1 + len(moved))
            T = pd.concat([T[T.qty > 0], moved], ignore_index=True); touched = {size, *small['size'][small.rid.isin(got)]}
            groups = [g for g in T.groupby(GROUP, sort=True) if (g[0][2], float(g[0][3])) == stock and g[0][4] in touched]
            try: new = nesting.nest_groups(lib, DAY, groups)
            except Exception as e: _said(nesting, big, e); continue
            count = lambda B, z=None: sum(len(b['bins']) for b in B if z in (None, b['size']))
            old = [now[z] for z in touched]
            if any(b.get('bad') for b in new) or count(new, size) > count(old, size) or count(new) >= count(old): continue
            W, blocks = T, [b for b in blocks if not any(b is x for x in old)] + new
    order = {k: i for i, (k, _) in enumerate(W.groupby(GROUP, sort=True))}
    return W, sorted(blocks, key=lambda b: next(i for k, i in order.items() if (k[0], k[2], float(k[3]), k[4]) == (b['machine'], b['mat'], float(b['thk']), b['size'])))


def _png(bk, k, way=0):
    return f'nest_img/N{bk["i"]:02d}{f"_W{way}" if way else ""}_L{k:02d}.png'


def nest(job):
    """job/job.json -> job/out/: nest_blocks.csv, nest_placements.csv, nest_img/*.png, nest_dxf/ and result.json"""
    t0 = time.time()
    J = json.load(open(os.path.join(job, 'job.json'), encoding='utf-8'))
    os.environ.setdefault('NEST_CACHE', os.path.join(job, 'work', 'nest_cache'))   # the app passes its shared cache (D082)
    os.environ.setdefault('NEST_ROWS', '6')          # the way in rows too (nest_ways.rows_on)
    if J.get('edge') is not None: os.environ['FREE_NEST_EDGE'] = str(J['edge'])          # this nesting's own sheet edge; else the library's (NR02)
    if J.get('first'): os.environ['NEST_FIRST'] = ','.join(J['first'])
    import pandas as pd
    import nesting, nest_dxf, nest_stock, nest_wishes
    nesting.PROGRESS = True; nesting.KEEP_WAYS = OTHER_WAYS
    nesting.progress('reading the parts')
    lines = J['lines']; fill = dict(J.get('fill') or {})
    U = unit_rows(sorted({str(x['model']) for x in lines}), os.path.join(job, 'work'))
    W, missing = rows_of(lines, U)
    F = _filler(fill, os.path.join(job, 'work_fill')) if len(W) else pd.DataFrame()
    out = os.path.join(job, 'out'); img = os.path.join(out, 'nest_img'); os.makedirs(img, exist_ok=True)
    blocks = []
    orders, wishes = J.get('orders') or [], []; got, held, left, lack = {}, [], W, {}
    if len(W):
        nesting.progress(f'{len(W.groupby(GROUP))} blocks')
        blocks, wishes = nest_wishes.nest(W, J.get('wishes') or [], DAY, J.get('mix') or 'always')
        asked = W; left = W.iloc[:0]
        if J.get('there'): blocks, left, held = nest_stock.hold(W, blocks, J.get('wishes') or [], DAY, J.get('mix') or 'always', J['there'], wishes)
    if len(W) and blocks:
        W = nest_wishes.rows_now(blocks, W)
        if len(left):                                # what the plate is too little for still goes where there is room, before the other orders
            nesting.progress('what was left out, into the free room')
            may = pd.Series(nest_stock.may_fill(left, blocks, J.get('wishes') or [], J.get('mix') or 'always'), index=left.index, dtype=bool); stay = left[~may]
            if may.any():
                blocks, some, took = _into_room(blocks, left[may]); left = pd.concat([nest_wishes._part(some, [int(r.qty) - took[int(r.rid)] for r in some.itertuples()]), stay], ignore_index=True)
        if len(F):
            nesting.progress('other orders into the free room')
            blocks, F, got = _into_room(blocks, F)
        nest_wishes.check(blocks, asked, F, got, left)
        if nest_wishes.NW.before('due', 'programs'): nest_wishes.by_due(blocks, {(x['model'], order_mo(i, x)): x.get('due') or '' for i, x in enumerate(orders)})
        nesting.tidy_blocks(blocks)                  # #450: a part's pieces kept together, as in the plan's nests
        Lf = pd.concat([b['rows'].assign(day=DAY, machine=MACHINE, o=nesting_order(b['mat']), mat=b['mat'], size=b['size']) for b in blocks], ignore_index=True)
        blocks = nesting.number(blocks, Lf.sort_values(['machine', 'o', 'thk', 'size', 'model', 'mo', 'assy', 'part'], kind='stable').reset_index(drop=True))
        nesting.progress('drawings' if J.get('draft') else 'drawings and DXF files')
        nesting.placements(blocks).to_csv(os.path.join(out, 'nest_placements.csv'), index=False, lineterminator='\n')
        nesting.summary(blocks).to_csv(os.path.join(out, 'nest_blocks.csv'), index=False, lineterminator='\n')
        nesting.kpis(blocks).to_csv(os.path.join(out, 'nest_kpis.csv'), index=False, lineterminator='\n')   # #465
    if len(left): nesting.progress('the sheets that are missing'); lack = nest_stock.short(left, J.get('wishes') or [], DAY, J.get('mix') or 'always')
    O = nesting.library().O if blocks else {}
    for bk in blocks:
        nest_wishes.colours(bk, orders, order_mo)
        for k, (b, n) in enumerate(bk['lay'], 1):
            nesting.draw(bk, k, b, n, os.path.join(out, _png(bk, k)), O, DAY)
        draw_others(nesting, bk, out, O)
    dxf = {}
    try:
        for r in nest_dxf.write_all(blocks, os.path.join(out, 'nest_dxf'), O, {DAY: DAY}) if blocks and not J.get('draft') else []:      # R23: a project that nobody confirmed gives no cutting files
            dxf[(r['block'], int(r['layout']))] = r
    except Exception as e:                                         # the drawings and figures stand without the DXF files
        nest_dxf.write_error(os.path.join(out, 'nest_dxf'), nest_dxf.failed(e))
    res = dict(method=J['method'], seconds=round(time.time() - t0, 1), missing=missing, blocks=[result_block(bk, dxf, {(x['model'], order_mo(i, x)): i for i, x in enumerate(orders)}) for bk in blocks], wishes=wishes, orders=orders_now(orders, lines + (fill.get('lines') or []), blocks),
               dxf_error=_read(os.path.join(out, 'nest_dxf', 'ERROR.txt')),
               fill=dict(horizon=fill.get('horizon', 'none'), week=fill.get('week'), note=fill.get('note') or '', offered=len(fill.get('lines') or [])))
    res['stock'] = held; res['left'] = left_out(left, orders, lack) if len(W) else []
    res['totals'] = dict(sheets=sum(b['sheets'] for b in res['blocks']), pieces=sum(b['pieces'] for b in res['blocks']) + sum(x['qty'] for x in res['left']),
                         placed=sum(b['placed'] for b in res['blocks']), layouts=sum(b['programs'] for b in res['blocks']),        # cutting programs: a sheet of the same geometry for another order is the same one
                         filler=sum(p['qty'] for b in res['blocks'] for p in b['parts'] if p['order'] is not None and orders[p['order']]['role'] == 'fill'), **figures(blocks, O))
    tmp = os.path.join(out, 'result.json.tmp')
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f: json.dump(res, f, indent=1, default=str)
    os.replace(tmp, os.path.join(out, 'result.json'))
    return res


def _into_room(blocks, F):
    """rows into the free room of the sheets, never on one more -> (blocks, the rows as they are named now, {rid: pieces taken})"""
    import nesting, nest_wishes
    first = max(int(r) for b in blocks for r in b['rows'].rid) + 100000; F = F.assign(rid=range(first, first + len(F)))
    blocks, got = nest_wishes.fill(blocks, F, DAY)
    rest = F.assign(qty=[int(r.qty) - got[int(r.rid)] for r in F.itertuples()]); rest['rid'] += len(F); rest = rest[rest.qty > 0].assign(due=lambda x: x.due.replace('', NO_DAY))       # what is left, into the free rectangles, the earliest day first
    more = nesting.fill_free(nesting.library(), [b for b in blocks if not b.get('closed')], rest) if len(rest) else rest
    if len(more): got.update({int(r.rid) - len(F): int(r.qty) for r in more.itertuples()})
    for b in blocks:
        if 'due' in b['rows']: b['rows']['due'] = b['rows']['due'].replace(NO_DAY, '')
    return blocks, F, got


def left_out(left, orders, lack):
    """what the plate is too little for, by material, thickness and sheet: the pieces, the sheets it would take, and whose they are"""
    of = {(x['model'], order_mo(i, x)): i for i, x in enumerate(orders)}; out = {}
    for r in left.itertuples():
        x = out.setdefault((r.mat, round(float(r.thk), 3), r.size), dict(mat=r.mat, thk=float(r.thk), sheet=r.size, sheets=lack.get((r.mat, round(float(r.thk), 3), r.size), 0), qty=0, parts=[]))
        i = of.get((r.model, r.mo)); x['qty'] += int(r.qty); x['parts'].append(dict(model=r.model, mo='' if r.mo.startswith('FREE') else r.mo, order=i, assy=r.assy, part=r.part, qty=int(r.qty)))
    return [out[k] for k in sorted(out)]


def orders_now(orders, lines, blocks):
    """each order of the request with its pieces, those that are laid, and what of it is still to cut (lines as they were given)"""
    import collections
    got = collections.Counter(); of = {(x['model'], order_mo(i, x)): i for i, x in enumerate(orders)}
    for bk in blocks:
        for r in bk['rows'].itertuples(): got[of.get((r.model, r.mo)), r.assy, r.part, round(float(bk['thk']), 3), bk['mat']] += int(r.qty)
    out = []
    for i, x in enumerate(orders):
        mine = [ln for ln in lines if ln.get('order') == i]; left = []
        for ln in mine:
            k = i, ln['assy'], ln['part'], round(float(ln['thk']), 3), ln['mat']; n = min(int(ln['qty']), got[k]); got[k] -= n
            if n < int(ln['qty']): left.append({**{f: ln[f] for f in KEY}, 'qty': int(ln['qty']) - n})
        pieces = sum(int(ln['qty']) for ln in mine); out.append(dict(x, pieces=pieces, placed=pieces - sum(y['qty'] for y in left), left=left))
    return out


def draw_others(nesting, bk, out, O):
    """the ways of the block that were not taken, drawn as they were laid: before later units filled their free room. No cutting file"""
    no = dict(zip(bk['rows'].rid.astype(int), bk['rows'].no))
    for w, x in enumerate((bk.get('nest_choice') or {}).get('others') or [], 1):
        for b in x['bins']:
            for p in b.placed: p.key = no[int(p.key)]
        seen = {}
        for b in x['bins']: seen.setdefault(b.signature(), [b, 0])[1] += 1
        o = dict(bk, lay=list(seen.values()), rem={}); x['layouts'] = []
        for k, (b, n) in enumerate(o['lay'], 1):
            nesting.draw(o, k, b, n, os.path.join(out, _png(bk, k, w)), O, DAY)
            x['layouts'].append(dict(layout=k, sheets=n, pieces=len(b.placed), image=_png(bk, k, w)))


def figures(blocks, O):
    """what trials of the same parts are compared by, beside their sheets and programs: plate used (% of all the sheets), metres to cut
    (an edge that two parts share once) and pierces, as they are drawn. None where a shape cannot be measured: the nesting stands without"""
    if not blocks: return {}
    import nesting, nest_modes
    area = sum(len(b['bins']) * b['W'] * b['H'] for b in blocks); mm = holes = 0
    try:
        for bk in blocks:
            of = dict(zip(bk['rows'].no, bk['rows'].outline))
            for b, n in bk['lay']:
                m = nest_modes.cut_metrics([[nesting._placed_shape(p, O.get(of[p.key]) if isinstance(of.get(p.key), str) else None)[0] for p in b.placed]]); mm += n * m['net_mm']; holes += n * m['pierces']
                for p in b.placed: k, c = nesting.round_holes(O.get(of[p.key]) if isinstance(of.get(p.key), str) else None); mm += n * c; holes += n * k      # beside the shape
        cut = dict(cut_m=round(mm / 1000, 1), pierces=holes)
    except Exception as e: nesting.progress(f'cut length not measured: {type(e).__name__}'); cut = {}
    return dict(use_pct=round(100 * sum(b['util'] * len(b['bins']) * b['W'] * b['H'] for b in blocks) / max(area, 1), 1), **cut)


def _read(p):
    return open(p, encoding='utf-8').read().strip() if os.path.exists(p) else ''


def order_mo(i, x): return x.get('mo') or f'FREE{i}'             # an order without an MO keeps its place in the list as its name


def layouts_of(bk, dxf):
    """each layout of a block as the screens show it. dxf: {(block, layout): its row of nest_dxf.write_all}"""
    lay = []
    for k, (b, n) in enumerate(bk['lay'], 1):
        x = dxf.get((bk['tab'], k)) or {}
        lay.append(dict(layout=k, sheets=n, pieces=len(b.placed), image=_png(bk, k), dxf=f"nest_dxf/{x['file']}" if x.get('file') else None,
                        dxf_check=int(x.get('check_pieces') or 0), dxf_missing=json.loads(x.get('missing') or '[]'), dxf_borrowed=json.loads(x.get('borrowed') or '[]'),
                        dxf_near=int(x.get('near_cuts') or 0), dxf_near_text=x.get('near_text', '')))
    return lay


def result_block(bk, dxf, at={}):
    """one block as the Free nesting screen shows it: figures, its parts and each layout as a plan's Nesting tab has it
    (NestLayout: sheets = times the layout is cut; image and dxf relative to out/, core.free_nest.result adds the base)"""
    import collections, nesting
    got = collections.Counter(p.key for b in bk['bins'] for p in b.placed)
    R = bk['rows']; c = bk.get('nest_choice') or {}
    return dict(block=bk['tab'], i=bk['i'], material=bk['mat'], thk=bk['thk'], size=bk['size'], sheets=len(bk['bins']),
                util_pct=round(bk['util'] * 100, 1), pieces=int(R.qty.sum()), placed=sum(got.values()), note=bk.get('engine_note') or '',
                programs=len(set(map(nesting._gsig(R), bk['bins']))),        # sheets of one geometry are one program, whichever order's pieces they are
                layouts=layouts_of(bk, dxf), ways=c.get('cands', ''), way=c.get('layout', ''), way_programs=c.get('programs'), choice=c.get('note', ''),
                others=[{k: x[k] for k in ('name', 'sheets', 'programs', 'layouts')} for x in c.get('others') or []],
                parts=[dict(no=int(r.no), model=r.model, assy=r.assy, part=r.part, L=_mm(r.L), W=_mm(r.W), qty=int(r.qty), placed=got[int(r.no)],
                            shape=r.src, so='' if r.so == 'FREE' else r.so, mo='' if r.mo.startswith('FREE') else r.mo, due=r.due if isinstance(getattr(r, 'due', None), str) else '', order=at.get((r.model, r.mo))) for r in R.itertuples()])


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'parts' and len(sys.argv) > 3:
        res = parts(sys.argv[3:], sys.argv[2])
        with open(os.path.join(sys.argv[2], 'parts.json'), 'w', encoding='utf-8', newline='\n') as f: json.dump(res, f)
    elif cmd == 'nest' and len(sys.argv) == 3:
        nest(os.path.abspath(sys.argv[2]))
    else:
        sys.exit('usage: free_nest.py parts <work folder> <model>... | nest <job folder>')
