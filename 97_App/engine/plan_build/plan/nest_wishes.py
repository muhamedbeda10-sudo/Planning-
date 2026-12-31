# What a person asks of a free nesting beside its parts (D256): orders of which some must come out whole and some only fill free room,
# what matters first, and wishes on parts. free_nest.py hands over its rows; every sheet is laid and judged as any other
# (nesting.nest_groups, nest_ways). A wish changes only which rows are laid together:
#   alone      each of its parts on sheets of its own
#   together   its parts with one another first; what else fits lies beside them where that takes a sheet away
#   per_sheet  n whole units of a model (one material and thickness) on every sheet; what is left over on a sheet of its own
#   clean_end  the last sheet of a material and thickness keeps n mm of its length whole
# What a wish costs is counted, never guessed: the same rows laid once more without it.
import collections, copy
import pandas as pd
import nesting, nest_ways as NW

GROUP = ['machine', 'o', 'mat', 'thk', 'size']
WANTS = 'alone', 'together', 'per_sheet', 'clean_end'
CLEAN_MM = 1000


def stock(r): return r.mat, round(float(r.thk), 3)


def _rows(S, keep):
    """the rows of S for which keep holds; none of them is still a table with its columns (an earlier wish may have taken all)"""
    return S[pd.Series([bool(keep(r)) for r in S.itertuples()], index=S.index, dtype=bool)]


def _of(w, S):
    """the rows of S that a wish names"""
    if w['want'] in ('alone', 'together'):
        names = {(p['model'], p['assy'], p['part'], round(float(p['thk']), 3), p['mat']) for p in w['parts']}
        return _rows(S, lambda r: (r.model, r.assy, r.part, round(float(r.thk), 3), r.mat) in names)
    S = _rows(S, lambda r: stock(r) == (w['mat'], round(float(w['thk']), 3)))
    return S[S.model == w['model']] if w['want'] == 'per_sheet' else S


def order(r): return r.model, r.mo


def _nest(S, day, closed=False):
    """the rows of one or more stocks laid as always; closed: nothing may be put beside them later"""
    out = nesting.nest_groups(nesting.library(), day, list(S.groupby(GROUP, sort=True))) if len(S) else []
    for bk in out: bk['closed'] = closed
    return out


def count(blocks): return sum(len(b['bins']) for b in blocks)


def _whole(S, day, rids):
    """rows that may lie together, the free room of a larger sheet first (free_nest._larger_first)"""
    import free_nest
    return free_nest._larger_first(S, _nest(S, day), rids)[1] if len(S) else []


def _whose(S):
    """the order of each row; the loose parts are one group, whatever their models"""
    return [('', '') if r.mo == 'FREE' else (r.model, r.mo) for r in S.itertuples()]


def _apart(S):
    who = _whose(S); return [S[[w == k for w in who]] for k in sorted(set(who))]


def laid(S, day, mix, rids):
    """the rows of one stock: the orders on common sheets, or each on its own. mix: always | never | saves = only where that needs fewer sheets"""
    each = _apart(S) if len(S) else []
    if len(each) < 2 or mix == 'always': return _whole(S, day, rids)
    apart = [b for G in each for b in _whole(G, day, rids)]
    if mix == 'never': return apart
    both = _whole(S, day, rids)
    if count(both) >= count(apart): return apart
    ends = _ends(S, apart, day, rids)
    return ends if ends and count(ends) <= count(both) and programs(ends) < programs(both) + nesting.NM.worth() else both


def programs(blocks): return sum(len({nesting._gsig(b['rows'])(x) for x in b['bins']}) for b in blocks)


def _ends(S, apart, day, rids):
    """as few orders on one sheet as it can be: every order on its own sheets, and only the emptiest one of each laid together"""
    out, pool = [], []; of = {int(r['rid']): r for r in S.to_dict('records')}
    if len({bk['size'] for bk in apart}) > 1 or any(int(r) not in of for bk in apart for r in bk['rows'].rid): return None
    for bk in apart:
        i = min(range(len(bk['bins'])), key=lambda i: bk['bins'][i].used()); take = collections.Counter(int(p.key) for p in bk['bins'][i].placed)
        rows, rest = bk['rows'], [b for j, b in enumerate(bk['bins']) if j != i]
        mine = pd.DataFrame([of[int(x)] for x in rows.rid if take[int(x)]]); mine = _part(mine, [take[int(x)] for x in mine.rid]).copy(); mine['rid'] = [next(rids) for _ in range(len(mine))]; pool.append(mine)
        if rest: out.append(nesting._finish(_cut(bk, bins=rest, rows=_less(rows, take))))
    return out + _nest(pd.concat(pool, ignore_index=True), day)


def _cut(bk, **k):
    """a block made of a part of bk's sheets, or of its sheet repeated: the ways that were not taken were laid for other pieces, so they go"""
    return dict(bk, laid=True, **k, nest_choice={**(bk.get('nest_choice') or {}), 'others': []})


def _less(rows, take):
    """a block's rows without the pieces taken off it"""
    left = rows.assign(qty=[int(q) - take[int(r)] for r, q in zip(rows.rid, rows.qty)])
    left['sheets'] = [max(0.01, round(float(s) * int(n) / max(int(q), 1), 4)) for s, n, q in zip(rows.sheets, left.qty, rows.qty)]
    return left[left.qty > 0].reset_index(drop=True)


def ahead(W, mix, day):
    """every nest that `laid` will ask for, solved side by side into the cache"""
    few = [G for _, S in W.groupby(['mat', 'thk']) for G in ([S] if mix != 'never' else []) + (_apart(S) if mix != 'always' and len(_apart(S)) > 1 else [])]
    nesting._prefetch(nesting.library(), day, [g for S in few for g in S.groupby(GROUP, sort=True)])


def _part(S, pcs):
    """the rows of S with so many pieces of each (a list as long as S), their share of the sheets with them"""
    S = S.copy(); S['sheets'] = [max(0.01, round(float(s) * n / max(int(q), 1), 4)) for s, q, n in zip(S.sheets, S.qty, pcs)]; S['qty'] = [int(n) for n in pcs]
    return S[S.qty > 0]


def _per_sheet(S, k, day, said):
    """k whole units on every sheet -> (blocks, the rows that go the usual way)"""
    out, keep = [], []
    for _, B in S.groupby(GROUP + ['mo', 'units'], sort=True):          # each order by itself
        u = int(B.units.iloc[0]); what = f'{k} unit{"s"[:k != 1]} of {B.model.iloc[0]}{"" if B.mo.iloc[0].startswith("FREE") else " " + B.mo.iloc[0]} on a sheet of {B["size"].iloc[0]}, {B.thk.iloc[0]:g} mm'
        if u < k or (B.qty % max(u, 1)).any(): said.append(f'{what}: ' + ('fewer units are asked for' if 0 < u < k else 'these are loose pieces, not whole units')); keep.append(B); continue
        got = _nest(_part(B, [q // u * k for q in B.qty]), day)
        if len(got) != 1 or len(got[0]['bins']) != 1: said.append(f'{what}: they do not fit on one sheet'); keep.append(B); continue
        bk = got[0]
        bins = [copy.deepcopy(bk['bins'][0]) for _ in range(u // k)]
        if u % k: bins += [b for x in _nest(_part(B, [q // u * (u % k) for q in B.qty]), day) for b in x['bins']]
        full = {int(r.rid): (int(r.qty), float(r.sheets)) for r in B.itertuples()}
        bk['rows'] = bk['rows'].assign(qty=[full[int(i)][0] for i in bk['rows'].rid], sheets=[full[int(i)][1] for i in bk['rows'].rid])
        out.append(nesting._finish(_cut(bk, bins=bins)))
    return out, keep


def _end(b):
    """mm of the sheet's length that stay whole at its better end"""
    G = [p.geom.bounds if getattr(p, 'geom', None) is not None else (p.x, p.y, p.x + p.w, p.y + p.h) for p in b.placed]
    return max(min(g[1] for g in G), b.H - max(g[3] for g in G))


def _clean_end(S, blocks, w, day, said, rids):
    """one sheet of the stock keeps w['n'] mm whole: the one that does, or the emptiest one laid again on a sheet so much shorter"""
    mine = [bk for bk in blocks if (bk['mat'], round(float(bk['thk']), 3)) == (w['mat'], round(float(w['thk']), 3)) and bk['bins']]; n = float(w['n'])
    if not mine: return blocks
    bk, i = min(((bk, i) for bk in mine for i in range(len(bk['bins']))), key=lambda x: -_end(x[0]['bins'][x[1]]))
    if _end(bk['bins'][i]) < n:
        bk, i = min(((bk, i) for bk in mine for i in range(len(bk['bins']))), key=lambda x: x[0]['bins'][x[1]].used())
        if bk['H'] - n < 300: said.append(f"{n:g} mm whole of a sheet of {bk['H']}: too little is left of it"); return blocks
    take = collections.Counter(int(p.key) for p in bk['bins'][i].placed); R = rows_now([dict(bk)], S); R = R[R.rid.isin(list(take))]          # as the block holds them now: an earlier step may have named them anew
    own = _part(R, [take[int(r)] for r in R.rid]).copy(); of = {int(r): next(rids) for r in own.rid}; own['rid'] = [of[int(r)] for r in own.rid]
    sheet = bk['bins'][i]
    if _end(sheet) >= n:
        for p in sheet.placed: p.key = of[int(p.key)]
        bins = [sheet]
    else:
        short = own.assign(size=f"{bk['W']}x{int(bk['H'] - n)}")
        if not all(nesting_holds(z, r) for z, r in zip(short['size'], short.to_dict('records'))): said.append(f"{n:g} mm whole of a sheet of {bk['size']}: a part of the last sheet is longer than the rest of it"); return blocks
        bins = [b for x in _nest(short, day) for b in x['bins']]
        for b in bins: b.H = bk['H']
    rest = [b for j, b in enumerate(bk['bins']) if j != i]; keep = [b for b in blocks if b is not bk]
    new = _cut(bk, bins=bins, rows=pd.DataFrame([nesting._row(nesting.library(), r, bk['thk']) for r in own.itertuples()]), closed=True)
    if rest: keep.append(nesting._finish(_cut(bk, bins=rest, rows=_less(bk['rows'], take))))
    return keep + [nesting._finish(new)]


def _with(blocks, mine, rest, day, mix, rids):
    """parts wished together and what is left of their stock -> (their blocks, the rest). The rest joins them only where the whole then needs fewer sheets"""
    for bk in blocks: bk['source'] = mine[mine.rid.isin(bk['rows'].rid)].assign(size=bk['size'])
    apart = [dict(bk) for bk in blocks]
    if len(rest):
        R = rest.copy(); more, got = fill(blocks, R, day)
        if got:
            left = _part(rest, [int(r.qty) - got[int(r.rid)] for r in rest.itertuples()]).copy(); left['rid'] = [next(rids) for _ in range(len(left))]
            if count(more) + count(laid(left, day, mix, rids)) < count(apart) + count(laid(rest, day, mix, rids)): return _closed(more), left
    return _closed(apart), rest


def _closed(blocks):
    for bk in blocks: bk['closed'] = True
    return blocks


def nesting_holds(size, r):
    import free_nest
    return free_nest._holds(size, r)


def _lay(S, wishes, day, said, rids, mix):
    """the rows of one stock laid with the wishes that touch it -> blocks"""
    out, rest = [], S
    split = lambda G: _apart(G) if mix == 'never' and len(G) else [G]            # orders that are never to share a sheet do not share one for a wish either
    for w in (w for w in wishes if w['want'] == 'alone'):
        mine = _of(w, rest); rest = rest[~rest.rid.isin(mine.rid)]
        for G in split(mine):
            for _, one in G.groupby(['model', 'assy', 'part'], sort=True): out += _nest(one, day, True)
    for w in (w for w in wishes if w['want'] == 'together'):
        mine = _of(w, rest); rest = rest[~rest.rid.isin(mine.rid)]
        for G in split(mine):
            if not len(G): continue
            near = pd.Series([mix != 'never' or x in set(_whose(G)) for x in _whose(rest)], index=rest.index, dtype=bool); other = rest[~near]
            got, left = _with(_nest(G, day), G, rest[near], day, mix, rids); out += got; rest = pd.concat([left, other])
    for w in (w for w in wishes if w['want'] == 'per_sheet'):
        mine = _of(w, rest); got, keep = _per_sheet(mine, int(w['n']), day, said); rest = pd.concat([rest[~rest.rid.isin(mine.rid)], *keep]) if keep else rest[~rest.rid.isin(mine.rid)]; out += got
    out += laid(rest, day, mix, rids)
    for w in (w for w in wishes if w['want'] == 'clean_end'): out = _clean_end(S, out, w, day, said, rids)
    return out


def rows_now(blocks, W):
    """the rows of W as the blocks hold them (one may be split between two); each block keeps its own under `source`"""
    of = {int(r['rid']): r for r in W.to_dict('records')}; out = []
    for bk in blocks:
        first = len(out)
        for r in bk['rows'].itertuples():
            base = of.get(int(r.rid)) or next(x for x in of.values() if (x['model'], x['so'], x['mo'], x['assy'], x['part'], round(float(x['thk']), 3), x['mat']) == (r.model, r.so, r.mo, r.assy, r.part, round(float(r.thk), 3), bk['mat']))
            out.append(dict(base, rid=int(r.rid), qty=int(r.qty), sheets=float(r.sheets), size=bk['size']))
        bk['source'] = pd.DataFrame(out[first:])
    return pd.DataFrame(out)


def nest(W, wishes, day, mix='always'):
    """-> (the blocks, what each wish cost [dict(sheets, without, cost, said)]). A stock that no wish touches is laid as `laid` says"""
    import itertools
    ahead(W, mix, day)
    blocks, told = [], [dict(w, sheets=0, without=0, cost=0, said='') for w in wishes]; rids = itertools.count(int(W.rid.max()) + 1000)
    for st, S in sorted(((st, W[[stock(r) == st for r in W.itertuples()]]) for st in {stock(r) for r in W.itertuples()}), key=lambda x: x[0]):
        mine = [i for i, w in enumerate(wishes) if len(_of(w, S))]
        said = []; got = _lay(S, [wishes[i] for i in mine], day, said, rids, mix); blocks += got
        for i in mine:
            nesting.progress(f'{st[0]} {st[1]:g} mm: what the wish costs'); own = []
            if len(mine) == 1: without = count(_lay(S, [], day, [], rids, mix)); own = said
            else: _lay(S, [wishes[i]], day, own, rids, mix); without = count(_lay(S, [wishes[j] for j in mine if j != i], day, [], rids, mix))
            t = told[i]; t['sheets'] += count(got); t['without'] += without; t['cost'] = t['sheets'] - t['without']; t['said'] = '; '.join(filter(None, [t['said'], *own]))
    for t in told:
        if not t['sheets']: t['said'] = 'none of its parts is laid here'
    return blocks, told


def check(blocks, asked, fill, got, left=None):
    """no piece is lost, doubled or put under another order, thickness or material: what the blocks hold is what was asked, and of the orders
    that fill what was taken; left = the rows the plate was too little for (nest_stock). A difference is a fault of the program: the trial fails and says which part"""
    key = lambda r, st: (r.model, r.mo, r.assy, r.part, *st); want, has, laid = (collections.Counter() for _ in range(3))
    for r in asked.itertuples(): want[key(r, stock(r))] += int(r.qty)
    for r in left.itertuples() if left is not None and len(left) else (): want[key(r, stock(r))] -= int(r.qty)
    for r in fill.itertuples() if len(fill) else (): want[key(r, stock(r))] += int(got.get(int(r.rid), 0))
    for bk in blocks:
        st = bk['mat'], round(float(bk['thk']), 3); of = {int(r.rid): key(r, st) for r in bk['rows'].itertuples()}
        for r in bk['rows'].itertuples(): has[key(r, st)] += int(r.qty)
        for b in bk['bins']:
            for p in b.placed: laid[of.get(int(p.key), ('?', '', '', str(p.key)))] += 1
    wrong = [f'{k[0]} {k[1]} {k[3]}: {want[k]} asked, {has[k]} kept, {laid[k]} laid' for k in {*want, *has, *laid} if has[k] != want[k] or laid[k] > want[k]]
    if wrong: raise AssertionError('Pieces do not add up, so nothing of this trial is given out: ' + '; '.join(sorted(wrong)[:5]))


# ---------------------------------------------------------------- the orders that only fill
def fill(blocks, F, day):
    """F = the rows of the orders that fill: their pieces go beside what lies there, never on a sheet more -> (blocks, {rid: pieces taken})"""
    lib = nesting.library(); left = {int(r.rid): int(r.qty) for r in F.itertuples()}; got = collections.Counter(); out = []
    due = NW.before('due', 'sheets')
    for bk in blocks:
        if bk.get('closed') or bk.get('laid') or not bk['bins'] or not NW.rows_on() or nesting.ne.GAP or not nesting.TRUE_SHAPES: out.append(bk); continue
        S = F[[stock(r) == (bk['mat'], round(float(bk['thk']), 3)) and left[int(r.rid)] > 0 and nesting_holds(bk['size'], r._asdict()) for r in F.itertuples()]]
        for d in (sorted(set(S.due), key=lambda d: d or '9') if due else [None]):          # no day: after those that have one
            T = S if d is None else S[S.due == d]
            if len(T): bk = _beside(lib, bk, T, left, got, day)
        out.append(bk)
    return out, got


def _beside(lib, bk, T, left, got, day):
    """the block laid again with what fits beside its pieces; as it was where that opens a sheet or costs more programs than it saves sheets"""
    nesting.progress(f"{bk['mat']} {bk['thk']:g} mm: other orders into the free room")
    T = _part(T, [left[int(r)] for r in T.rid]); shaped = pd.DataFrame([nesting._row(lib, r, bk['thk']) for r in T.itertuples()]); area = dict(zip(shaped.rid.astype(int), shaped.area))
    try: more = NW.beside(bk['rows'], bk['bins'], shaped, bk['W'], bk['H'], lib.O, bk.get('edge') or nesting.ne.MARGIN)
    except Exception as e: import free_nest; free_nest._said(nesting, bk, e); return bk
    sig = lambda b: len({nesting._gsig(b['rows'])(x) for x in b['bins']}); was = sig(bk); per = bk['W'] * bk['H']
    for share in (1.0, 0.8, 0.5):                                   # what lay there in the search may not all lie there again: then less of it
        want = {r: int(q * share) for r, q in more.items() if int(q * share) > 0}
        if not want: return bk
        add = T[T.rid.isin(list(want))]; add = _part(add, [want[int(r)] for r in add.rid])
        base = bk['source']; R = pd.concat([base, add.assign(size=bk['size'], units=0)], ignore_index=True)
        try: new = nesting.nest_groups(lib, day, list(R.groupby(GROUP, sort=True)))
        except Exception as e: import free_nest; free_nest._said(nesting, bk, e); return bk
        gain = sum(area[r] * q for r, q in want.items()) / per
        if len(new) != 1 or new[0].get('bad') or len(new[0]['bins']) > len(bk['bins']) or sig(new[0]) - was > nesting.NM.worth() * max(gain, 0.2): continue
        for r, q in want.items(): left[r] -= q; got[r] += q
        new[0]['source'] = R; return new[0]
    return bk


COLOURS = '#9ECAE1', '#FCBBA1', '#C7E9C0', '#FDD49E', '#DADAEB', '#FFF2AE', '#B3E2CD', '#F4CAE4', '#CBD5E8', '#E6D8AD'


def colours(bk, orders, mo):
    """the pieces of more than one order in one drawing: each order its own colour, and which is which. orders as asked; mo(i, order) = its name in the rows"""
    of = {(x['model'], mo(i, x)): i for i, x in enumerate(orders)}
    colour(bk, orders, {int(r.no): of.get((r.model, r.mo)) for r in bk['rows'].itertuples()})


def colour(bk, orders, at):
    """the same for a nest a hand changed (D255), whose rows are known by their number alone: at = {row: its order's place in the list, or None}"""
    if len(orders) < 2: return
    name = lambda i: 'loose parts' if i is None else ' '.join(filter(None, [f'{i + 1}:', orders[i]['model'], (orders[i].get('mo') or '').rsplit('/', 1)[-1]]))          # the number of the MO without its book, as the page writes it
    bk['colour'] = {k: '#E0E0E0' if i is None else COLOURS[i % len(COLOURS)] for k, i in at.items()}
    bk['orders'] = {k: (name(i), bk['colour'][k]) for k, i in at.items()}


def by_due(blocks, due):
    """the programs in the order of the earliest order that lies on them. due = {(model, mo): a day, '' = none}"""
    for bk in blocks:
        of = {int(r.rid): due.get((r.model, r.mo)) or '9' for r in bk['rows'].itertuples()}
        bk['bins'].sort(key=lambda b: min(of[int(p.key)] for p in b.placed)); nesting._finish(bk)
