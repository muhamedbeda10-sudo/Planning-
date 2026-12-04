# D115: the rectangle nest and the part shape are looked up once per process, and Bin.put compares only the new free
# rectangles. All three must give exactly what the engine gave (same plan, same placements): the memo hands out its own copy
# every time (callers add pieces to the sheets) and misses when anything the engine reads changes. Rectangles only (no
# Nestbolt), runs in seconds.
# Usage: python tests/test_rect_memo.py   (exit code 0 = pass)
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'plan'))
import pandas as pd
import nesting
import nest_engine as ne

ROW = dict(model='M', so='S', mo='MO1', assy='TC', grp='TC', part='plate', units=3, qty=6, sheets=2.0, filler=False, pull_from='',
           L=1200.0, W=780.0, area=1200.0 * 780, outline=None, conf='High', src='test')
R = pd.DataFrame([dict(ROW, rid=0), dict(ROW, rid=1, model='N', L=600.0, W=400.0, qty=5, units=0), dict(ROW, rid=2, L=90.0, W=50.0, qty=8, filler=True)])
placed = lambda bins: [[(p.key, p.x, p.y, p.w, p.h, p.rot) for p in b.placed] for b in bins]


def counted():
    """nesting._rect_solve wrapped to count its calls -> (calls list, restore)."""
    keep, calls = nesting._rect_solve, []
    def solve(*a):
        calls.append(1); return keep(*a)
    nesting._rect_solve = solve
    return calls, lambda: setattr(nesting, '_rect_solve', keep)


def test_same_sheets_solved_once_own_copy():
    nesting._RECTS.clear(); want = placed(nesting._rect_solve(R, 1220, 2440)); calls, restore = counted()
    try:
        a = nesting._rect(R, 1220, 2440); a[0].placed.clear(); a.append('x')     # a caller changing its sheets (pull-ahead)
        b = nesting._rect(R.copy(), 1220, 2440)
        nesting._rect(R.assign(part='other name', mo='MO9', sheets=9.0), 1220, 2440)   # not read by the engine: same nest
        assert placed(b) == want and len(calls) == 1, (len(calls), placed(b)[:1])
        # anything the engine reads gives another nest: pieces, kit units, size, filler, model, row number, row order, sheet
        other = [R.assign(qty=R.qty + 1), R.assign(units=1), R.assign(L=R.L + 0.5), R.assign(W=R.W - 0.5), R.assign(filler=False),
                 R.assign(model='M'), R.assign(rid=R.rid + 10), R.iloc[::-1], R.iloc[:2]]
        for X in other: nesting._rect(X, 1220, 2440)
        nesting._rect(R, 1500, 3000)
        for name in ('MARGIN', 'GAP'):                              # the block's edge (D061) and the gap
            v = getattr(ne, name); setattr(ne, name, v + 1.5)
            try: nesting._rect(R, 1220, 2440)
            finally: setattr(ne, name, v)
        assert len(calls) == 1 + len(other) + 3, len(calls)
    finally:
        restore(); nesting._RECTS.clear()
    assert nesting._rect(R.iloc[:0], 1220, 2440) == []


def _put_all_pairs(self, key, x, y, w, h, rot):
    """Bin.put as it was before D115 (every pair of free rectangles compared): the reference of test_put_same_free_list."""
    new = []
    for (fx, fy, fw, fh) in self.free:
        if x >= fx + fw or x + w <= fx or y >= fy + fh or y + h <= fy:
            new.append((fx, fy, fw, fh)); continue
        if x > fx: new.append((fx, fy, x - fx, fh))
        if x + w < fx + fw: new.append((x + w, fy, fx + fw - (x + w), fh))
        if y > fy: new.append((fx, fy, fw, y - fy))
        if y + h < fy + fh: new.append((fx, y + h, fw, fy + fh - (y + h)))
    new = [r for r in new if r[2] > 1 and r[3] > 1]
    self.free = [a for i, a in enumerate(new)
                 if not any(i != j and a[0] >= b[0] and a[1] >= b[1] and a[0] + a[2] <= b[0] + b[2] and a[1] + a[3] <= b[1] + b[3]
                            and (a != b or i > j) for j, b in enumerate(new))]
    self.placed.append(ne.Placed(key, x + self.m, y + self.m, w - ne.GAP, h - ne.GAP, rot))


def test_put_same_free_list():
    """random sheets, gaps, edges and pieces: placed where find() says, or anywhere as the true-shape sheets register their
    pieces (boxes that overlap, repeat or stick out) -> the free list after every piece = the all-pairs reference."""
    import random
    rnd = random.Random(7); gap = ne.GAP; steps = 0
    try:
        for case in range(600):
            ne.GAP = rnd.choice([0, 0, 5, 1.5]); m = rnd.choice([3, 1.5, 5])
            A = ne.Bin(rnd.choice([1220, 1500, 37.3]), rnd.choice([2440, 3000, 911.7]), m=m); B = ne.Bin(A.W, A.H, m=m)
            grid = rnd.choice([1, 10, 50, 0.1, 0.37])
            for n in range(rnd.randint(1, 60)):
                w, h = [max(grid, round(rnd.uniform(5, rnd.choice([80, 400, 1300])) / grid) * grid) for _ in '12']
                if rnd.random() < 0.7:
                    f = A.find(w, h, rnd.choice(ne.MODES))
                    if not f: continue
                    args = f[1:]
                else:
                    args = (round(rnd.uniform(-20, A.W) / grid) * grid, round(rnd.uniform(-20, A.H) / grid) * grid, w, h, False)
                    if rnd.random() < 0.2 and A.placed: p = A.placed[-1]; args = (p.x - m, p.y - m, p.w + ne.GAP, p.h + ne.GAP, False)
                _put_all_pairs(A, n, *args); B.put(n, *args); steps += 1
                assert A.free == B.free and A.placed == B.placed, (case, n, args)
    finally:
        ne.GAP = gap
    assert steps > 5000, steps


def test_shape_looked_up_once():
    lib = nesting.Library(); keep, calls = lib._shape, []
    lib._shape = lambda *a: (calls.append(1), keep(*a))[1]
    r = pd.Series(dict(model='M', part='no such part (1200×780)', L=1200.0, W=780.0, thk=5.0, sheets=1.0, qty=2, size='1220x2440'))
    a = lib.shape(r, 'TC'); a['L'] = -1; b = lib.shape(r, 'TC')
    assert b['L'] == 1200.0 and len(calls) == 1
    lib.shape(r.replace({1200.0: 1100.0}), 'TC'); lib.shape(r, 'TN')                # another size, another group
    u = r.copy(); u['L'] = float('nan'); lib.shape(u, 'TC'); lib.shape(u, 'TC')     # no drawing size: looked up each time
    assert len(calls) == 5, len(calls)
    assert lib.shape(u.drop(['thk', 'qty', 'sheets']).rename({'size': 'pc_area'}).replace({'1220x2440': 5e5}), 'TC')['conf'] == 'Low'   # reads no more than before
    assert nesting.library() is nesting.library()


def test_build_same_plan_as_without_memo():
    """the 2-day fixture with pull-ahead (sheets are changed by the pulls): fingerprints with the memo = without it."""
    L = pd.read_pickle(os.path.join(HERE, 'fixtures', 'L_base_app_pLAN1_06_07Dec.pkl'))
    def fp():
        bl, W, LG = nesting.build(L, pull=True); bl = nesting.number(bl, W)
        return (nesting.fingerprint(W[['day', 'machine', 'mat', 'thk', 'size', 'model', 'so', 'mo', 'assy', 'part', 'units', 'qty', 'sheets']].astype(str)),
                nesting.fingerprint(nesting.placements(bl)), len(LG))
    keep = (nesting.TRUE_SHAPES, nesting._rect, nesting.Library.shape, list(nesting._LIB))
    nesting.TRUE_SHAPES = False; nesting._RECTS.clear(); del nesting._LIB[:]
    try:
        memo = fp(); again = fp()                                    # second build: every rectangle nest from the memo
        nesting._rect = nesting._rect_solve; del nesting._LIB[:]
        nesting.Library.shape = lambda self, r, g: self._shape(r, g, not (pd.isna(r.L) or pd.isna(r.W) or r.L <= 0 or r.W <= 0))
        plain = fp()
    finally:
        nesting.TRUE_SHAPES, nesting._rect, nesting.Library.shape = keep[:3]; nesting._LIB[:] = keep[3]
    assert memo == again == plain and memo[2] > 0, (memo, again, plain)


if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'): f(); print('PASS', n)
