# D115: the rectangle nest and the part shape are looked up once per content. The memo must give exactly what the engine
# gives (same plan, same placements), hand out its own copy every time (callers add pieces to the sheets), and miss when
# anything the engine reads changes. Rectangles only (no Nestbolt), runs in seconds.
# Usage: python tests/test_rect_memo.py   (exit code 0 = pass)
import os, sys, tempfile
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


def fresh():
    for k in [k for k in nesting._RECTS if k != 'code']: del nesting._RECTS[k]


def test_same_sheets_solved_once_own_copy():
    fresh(); want = placed(nesting._rect_solve(R, 1220, 2440)); calls, restore = counted()
    try:
        a = nesting._rect(R, 1220, 2440); a[0].placed.clear(); a.append('x')     # a caller changing its sheets (pull-ahead)
        b = nesting._rect(R.copy(), 1220, 2440)
    finally:
        restore()
    assert placed(b) == want and len(calls) == 1, (len(calls), placed(b)[:1])
    assert nesting._rect(R.iloc[:0], 1220, 2440) == []


def test_key_follows_every_input():
    k = nesting._rect_key(R, 1220, 2440); keys = {k}
    assert nesting._rect_key(R.copy(), 1220, 2440) == k
    assert nesting._rect_key(R.assign(part='other name', mo='MO9', sheets=9.0), 1220, 2440) == k      # not read by the engine
    for X in (R.assign(qty=R.qty + 1), R.assign(units=1), R.assign(L=R.L + 0.5), R.assign(W=R.W - 0.5), R.assign(filler=False),
              R.assign(model='M'), R.assign(rid=R.rid + 10), R.iloc[::-1], R.iloc[:2]):
        keys.add(nesting._rect_key(X, 1220, 2440))
    keys.add(nesting._rect_key(R, 1500, 3000))
    for name in ('MARGIN', 'GAP'):                                  # the block's edge (D061) and the gap
        v = getattr(ne, name); setattr(ne, name, v + 1.5)
        try: keys.add(nesting._rect_key(R, 1220, 2440))
        finally: setattr(ne, name, v)
    assert len(keys) == 13, len(keys)
    code = nesting._RECTS.pop('code'); nesting._RECTS['code'] = 'another engine'
    try: assert nesting._rect_key(R, 1220, 2440) != k                # a changed engine never reads an old answer
    finally: nesting._RECTS['code'] = code


def test_shared_cache_on_disk():
    fresh(); keep = nesting.RECT_DISK; want = placed(nesting._rect_solve(R, 1220, 2440))
    with tempfile.TemporaryDirectory() as d:
        nesting.RECT_DISK = os.path.join(d, 'cache')
        try:
            assert placed(nesting._rect(R, 1220, 2440)) == want
            assert os.listdir(nesting.RECT_DISK) == [f'rect_{nesting._rect_key(R, 1220, 2440)}.pkl']
            fresh(); calls, restore = counted()                     # another process: the file answers, nothing is nested
            try: got = placed(nesting._rect(R, 1220, 2440))
            finally: restore()
            assert got == want and not calls
            nesting.RECT_DISK = None; fresh(); calls, restore = counted()   # NEST_RECT_CACHE=0 / no shared cache: nested here
            try: assert placed(nesting._rect(R, 1220, 2440)) == want and len(calls) == 1
            finally: restore()
        finally:
            nesting.RECT_DISK = keep; fresh()


def test_shape_looked_up_once():
    lib = nesting.Library(); keep, calls = lib._shape, []
    lib._shape = lambda *a: (calls.append(1), keep(*a))[1]
    r = pd.Series(dict(model='M', part='no such part (1200×780)', L=1200.0, W=780.0, thk=5.0, sheets=1.0, qty=2, size='1220x2440'))
    a = lib.shape(r, 'TC'); a['L'] = -1; b = lib.shape(r, 'TC')
    assert b['L'] == 1200.0 and len(calls) == 1
    lib.shape(r.replace({1200.0: 1100.0}), 'TC'); lib.shape(r, 'TN')                # another size, another group
    u = r.copy(); u['L'] = float('nan'); lib.shape(u, 'TC'); u['sheets'] = 2.0; lib.shape(u, 'TC'); lib.shape(u, 'TC')   # no size: area from the row
    assert len(calls) == 5, len(calls)
    assert nesting.library() is nesting.library()


def test_build_same_plan_as_without_memo():
    """the 2-day fixture with pull-ahead (sheets are changed by the pulls): fingerprints with the memo = without it."""
    L = pd.read_pickle(os.path.join(HERE, 'fixtures', 'L_base_app_pLAN1_06_07Dec.pkl'))
    def fp():
        bl, W, LG = nesting.build(L, pull=True); bl = nesting.number(bl, W)
        return (nesting.fingerprint(W[['day', 'machine', 'mat', 'thk', 'size', 'model', 'so', 'mo', 'assy', 'part', 'units', 'qty', 'sheets']].astype(str)),
                nesting.fingerprint(nesting.placements(bl)), len(LG))
    keep = (nesting.TRUE_SHAPES, nesting._rect, nesting.Library.shape, list(nesting._LIB))
    nesting.TRUE_SHAPES = False; fresh(); del nesting._LIB[:]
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
