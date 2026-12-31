# A free nesting stops at the sheets that are there (D261, rule S3 of the shop-floor plan): it never uses more of a size than was counted
# and is not kept for an accepted plan. Whole units first, the earliest order first, then single sheets of the next unit, as far as the plate
# goes. What does not fit goes to another counted size of the same material and thickness (not a piece whose sheet a person chose); then it is left out and named with its order.
# Never another material or thickness, never silently. A size nobody counted is not held (S1).
# Every sheet is laid as always (nest_wishes._lay); this file only chooses which rows are laid together.
import collections, itertools
import pandas as pd
import nesting, nest_wishes as NWi

TRIES = 7                       # nests tried for one size: each a solve of its own


def limits(there):
    """{(material, thickness): {sheet: sheets free}} of the counted sizes"""
    out = {}
    for x in there: out.setdefault((x['mat'], round(float(x['thk']), 3)), {})[x['sheet']] = max(0, int(x['free']))
    return out


def by_size(blocks):
    n = collections.Counter()
    for b in blocks: n[b['size']] += len(b['bins'])
    return n


def _area(size): a, b = map(int, size.split('x')); return a * b


def steps(T):
    """the units of the rows in the order they are given plate: the earliest due first, then as they were asked; a loose line goes piece by piece"""
    first, many = {}, collections.Counter()
    for i, r in enumerate(T.itertuples()):
        k = NWi.order(r); first.setdefault(k, (r.due or '9', i)); many[k] = max(many[k], _of(r))
    return [k for k in sorted(first, key=first.get) for _ in range(many[k])]


def _of(r): return int(r.units) if int(r.units) > 0 and int(r.qty) % int(r.units) == 0 else int(r.qty)


def split(T, S, k):
    """the rows of T with the first k of its steps S, and with the others"""
    n = collections.Counter(S[:k]); on = [min(_of(r), n[NWi.order(r)]) for r in T.itertuples()]; many = [_of(r) for r in T.itertuples()]
    def part(m):                                    # a row of whole units keeps saying how many it holds: a wish of so many units a sheet reads it
        whole = [int(u) > 0 and int(q) % int(u) == 0 for u, q in zip(T.units, T.qty)]
        return NWi._part(T.assign(units=[x if w else u for x, w, u in zip(m, whole, T.units)]), [int(q) // a * x for q, a, x in zip(T.qty, many, m)])
    return part(on), part([a - x for a, x in zip(many, on)])


def on(T, size):
    """the rows on another sheet"""
    return T.assign(size=size, sheets=[max(0.01, round(float(s) * _area(z) / _area(size), 4)) for s, z in zip(T.sheets, T['size'])])


def fit(T, limit, lay, rids, base=None):
    """rows of one size on at most `limit` sheets -> (their blocks, the rows that did not get plate). base = rows that lie there already and stay"""
    none = T.iloc[:0]; join = lambda A: A if base is None else pd.concat([base, A], ignore_index=True)
    best = lay(base) if base is not None else []; low = NWi.count(best)
    if limit <= low: return best, T
    whole = lay(join(T)); high = NWi.count(whole)
    if high <= limit: return whole, none
    S = steps(T); lo, hi = 0, len(S)
    for _ in range(TRIES):
        if hi - lo < 2: break
        k = min(hi - 1, max(lo + 1, int(lo + (hi - lo) * (limit + 0.5 - low) / max(high - low, 1)))); got = lay(join(split(T, S, k)[0])); n = NWi.count(got)
        if n <= limit: lo, low, best = k, n, got
        else: hi, high = k, n
    rest = split(T, S, lo)[1]; free = limit - low
    if not free or not len(rest): return best, rest
    # sheets are left, too few for a whole unit more: the fullest sheets of the units that come next
    nxt = split(rest, S := steps(rest), min(len(S), max(1, hi - lo)))[0]; nxt = nxt.assign(rid=[next(rids) for _ in range(len(nxt))])
    more = lay(nxt); took = collections.Counter(); name = {int(r.rid): _key(r) for r in nxt.itertuples()}
    take = sorted(((-b.used(), i, j) for i, bk in enumerate(more) for j, b in enumerate(bk['bins'])))[:free]
    for i, bk in enumerate(more):
        bins = [bk['bins'][j] for _, x, j in take if x == i]
        if not bins: continue
        n = collections.Counter(int(p.key) for b in bins for p in b.placed); at = dict(zip(bk['rows'].rid.astype(int), zip(bk['rows'].model, bk['rows'].so, bk['rows'].mo, bk['rows'].assy, bk['rows'].part)))
        best = best + [nesting._finish(NWi._cut(bk, bins=bins, rows=NWi._less(bk['rows'], {r: int(q) - n[r] for r, q in zip(bk['rows'].rid.astype(int), bk['rows'].qty)})))]
        for r, q in n.items(): took[name.get(r) or at[r]] += q
    return best, _off(rest, took)


def _key(r): return r.model, r.so, r.mo, r.assy, r.part


def _off(T, took):
    """the rows without the pieces taken, {_key: pieces}"""
    took = collections.Counter(took); left = []
    for r in T.itertuples(): g = min(int(r.qty), took[_key(r)]); took[_key(r)] -= g; left.append(int(r.qty) - g)
    return NWi._part(T, left)


def hold(W, blocks, wishes, day, mix, there, told=()):
    """the blocks within what is there -> (blocks, the rows left out, [what was done with each counted size])"""
    L = limits(there); rids = itertools.count(max([int(W.rid.max()), *(int(r) for b in blocks for r in b['rows'].rid)]) + 50000)
    out, left, said = [], [], []
    for st in sorted({NWi.stock(r) for r in W.itertuples()}):
        mine = [b for b in blocks if (b['mat'], round(float(b['thk']), 3)) == st]; have = L.get(st) or {}; need = by_size(mine); moved = {}
        over = [z for z in need if z in have and need[z] > have[z]]
        if over:
            S = W[[NWi.stock(r) == st for r in W.itertuples()]]; ws = [w for w in wishes if len(NWi._of(w, S))]
            lay = lambda R: NWi._lay(R, ws, day, [], rids, mix) if len(R) else []
            rows, laid, rest = {}, {}, {}
            for z, T in S.groupby('size', sort=True):
                nesting.progress(f'{st[0]} {st[1]:g} mm: {have[z]} sheets of {z} are there' if z in have else f'{st[0]} {st[1]:g} mm: {z}')
                rows[z] = T; laid[z], gone = fit(T, have[z], lay, rids) if z in have else (lay(T), T.iloc[:0])
                if len(gone): rest[z] = gone
            for z in sorted(rest, key=_area, reverse=True):
                for a in sorted((a for a in have if a != z and a not in rest), key=lambda a: -_area(a) * have[a]):
                    T = rest[z]
                    if not len(T): break
                    ok = [not r['chosen'] and NWi.nesting_holds(a, r) for r in T.to_dict('records')]; go = on(T[ok], a); go['rid'] = [next(rids) for _ in range(len(go))]; stay = T[[not x for x in ok]]; room = have[a] - NWi.count(laid.get(a, []))
                    if room <= 0 or not len(go): continue
                    nesting.progress(f'{st[0]} {st[1]:g} mm: what {z} does not hold, on {a}')
                    base = rows.get(a); got, back = fit(go, have[a], lay, rids, base); n = int(go.qty.sum() - back.qty.sum())
                    if not n: continue
                    laid[a] = got; moved.setdefault(z, {})[a] = moved.get(z, {}).get(a, 0) + n
                    rows[a] = pd.concat([x for x in (base, _off(go, {k: q for k, q in _sum(back).items()})) if x is not None], ignore_index=True)
                    rest[z] = pd.concat([stay, on(back, z)], ignore_index=True)
            for w in told:
                if len(NWi._of(w, S)): w['said'] = '; '.join(filter(None, [w['said'], 'its sheets are counted before the nest stopped at the plate']))
            mine = [b for z in laid for b in laid[z]]; left += [T for T in rest.values() if len(T)]
        out += mine; now = by_size(mine)
        said += [dict(x, need=need[x['sheet']], used=now[x['sheet']], moved=moved.get(x['sheet'], {})) for x in there if (x['mat'], round(float(x['thk']), 3)) == st and (need[x['sheet']] or now[x['sheet']])]
    left = pd.concat(left, ignore_index=True) if left else W.iloc[:0]
    return out, left.assign(rid=[next(rids) for _ in range(len(left))]), said


def _sum(T):
    n = collections.Counter()
    for r in T.itertuples(): n[_key(r)] += int(r.qty)
    return n


def may_fill(left, blocks, wishes, mix):
    """for each row left out, whether it may go beside the others in their free room: not where orders never share a sheet, not a part wished
    alone or by the unit, and one whose sheet a person chose only where its material and thickness lies on that sheet alone"""
    apart = {int(r) for w in wishes if w['want'] in ('alone', 'per_sheet') for r in NWi._of(w, left).rid} if len(left) else set(); on = {}
    for b in blocks: on.setdefault((b['mat'], round(float(b['thk']), 3)), set()).add(b['size'])
    return [mix != 'never' and int(r.rid) not in apart and (not r.chosen or on.get(NWi.stock(r), set()) <= {r.size}) for r in left.itertuples()]


def short(left, wishes, day, mix):
    """{(material, thickness, sheet): sheets it would take to lay what was left out, by the same request}: what to ask the store for"""
    n = collections.Counter(); rids = itertools.count(int(left.rid.max()) + 1000 if len(left) else 0)
    for st in sorted({NWi.stock(r) for r in left.itertuples()}):
        S = left[[NWi.stock(r) == st for r in left.itertuples()]]
        for b in NWi._lay(S, [w for w in wishes if w['want'] != 'clean_end' and len(NWi._of(w, S))], day, [], rids, mix): n[(*st, b['size'])] += len(b['bins'])
    return n
