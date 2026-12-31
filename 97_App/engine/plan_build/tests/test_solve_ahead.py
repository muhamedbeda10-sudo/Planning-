"""D182: the cold nesting path does the same work faster. (1) part-in-hole: same fill as the test of every grid position
against the placed pieces, and once per hybrid solve; (2) the workers take each job once, biggest first; (3) a nest that
depends on another one is queued while the other jobs still run, and a job that fails does not hold the build.
Usage: python tests/test_solve_ahead.py   (exit code 0 = pass)"""
import os, sys, random, tempfile, threading, time
from unittest import mock
import numpy as np, shapely
from shapely import affinity
from shapely.geometry import Polygon, box
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'plan'))
import nest_sparrow as NS, nest_hybrid as NH, nest_worker, nest_ways, nesting


def _fill_hole_whole_grid(region, cands, avail, types, gap, step):
    """the fill as it was before D182: every grid position of every rotation tested against the placed pieces, each time."""
    out, placed = [], None
    rx0, ry0, rx1, ry1 = region.bounds
    for k in cands:
        pt = types[k]
        while avail.get(k, 0) > 0:
            best = None
            for rot in NS.ROTS:
                g = NS._norm(affinity.rotate(pt.poly, rot, origin=(0, 0))); w, h = g.bounds[2], g.bounds[3]
                if w > rx1 - rx0 + 1e-6 or h > ry1 - ry0 + 1e-6: continue
                xs = np.arange(rx0, rx1 - w + 1e-6, step); ys = np.arange(ry0, ry1 - h + 1e-6, step)
                if not len(xs) or not len(ys): continue
                X, Y = np.meshgrid(xs, ys); off = np.stack([X.ravel(), Y.ravel()], 1)
                cand = shapely.polygons(np.asarray(g.exterior.coords)[None, :, :] + off[:, None, :])
                ok = shapely.contains(region, cand)
                if placed is not None:
                    if gap > NS.COMMON_LINE: ok &= shapely.distance(cand, placed) >= gap - 1e-6
                    else: ok &= shapely.area(shapely.intersection(cand, placed)) <= NS.PLACE_TOL
                idx = np.flatnonzero(ok)
                if len(idx):
                    i = idx[0]; sc = (off[i, 1], off[i, 0], rot)
                    if best is None or sc < best[0]:
                        r0 = affinity.rotate(pt.poly, rot, origin=(0, 0)).bounds
                        best = (sc, off[i, 0] - r0[0], off[i, 1] - r0[1], rot, cand[i])
            if best is None: break
            _, x, y, rot, geom = best
            out.append((k, float(x), float(y), float(rot)))
            placed = geom if placed is None else shapely.union(placed, geom); avail[k] -= 1
    return out


def _shape(rnd):
    """a rectangle, an L or a plate with a cut corner, sizes in 0.5 mm steps."""
    w, h = (round(rnd.uniform(15, 140) * 2) / 2 for _ in '12'); kind = rnd.choice('RLC')
    if kind == 'R': return box(0, 0, w, h)
    a, b = round(w * rnd.uniform(0.3, 0.7), 1), round(h * rnd.uniform(0.3, 0.7), 1)
    if kind == 'L': return Polygon([(0, 0), (w, 0), (w, b), (a, b), (a, h), (0, h)])
    return Polygon([(0, 0), (w, 0), (w, b), (a, h), (0, h)])


def test_hole_fill_same_as_whole_grid():
    rnd = random.Random(116); placed = 0
    for case in range(18):
        W, H = rnd.choice([120, 205, 310.5]), rnd.choice([90, 180, 260])
        region = box(7.5, 3, 7.5 + W, 3 + H) if case % 3 else Polygon([(0, 0), (W, 0), (W, H * 0.6), (W * 0.5, H), (0, H)])
        types = {str(n): NS.PartType(str(n), _shape(rnd), [], False) for n in range(rnd.randint(1, 5))}
        cands = sorted(types, key=lambda k: (-types[k].poly.area, k)); avail = {k: rnd.randint(0, 9) for k in cands}
        for gap in (0.0, 2.0):
            a, b = dict(avail), dict(avail)
            old = _fill_hole_whole_grid(region, cands, a, types, gap, 5.0); new = NS._fill_hole(region, cands, b, types, gap, 5.0)
            assert old == new and a == b, (case, gap, old, new)
            placed += len(new)
    assert placed > 100, placed


def test_part_in_hole_once_per_hybrid_solve():
    host = NS.PartType('1', box(0, 0, 600, 400), [box(100, 100, 500, 300)], False)
    types = {'1': host, '2': NS.PartType('2', box(0, 0, 90, 60), [], False)}; qty = {'1': 2, '2': 9}
    def one_sheet(parts, sheets, cfg, *a, **k):            # stands for Nestbolt: one sheet with every piece (S4 will refuse it)
        return [(0, [(key, NH.solid(NH.TYPES[key])) for key, n in parts.items() for _ in range(n)])]
    cfg = NH.Cfg(gap=0.0, edge=3.0); cfg.work = tempfile.gettempdir()
    with mock.patch.object(NS, 'part_in_hole', wraps=NS.part_in_hole) as pip, mock.patch.object(NH, 'nestbolt', one_sheet), \
            mock.patch.object(NH, 'run', wraps=NH.run) as run:
        NH.hybrid(qty, types, 3000, 1500, cfg, log=lambda s: None)
    assert run.call_count == 2 and pip.call_count == 1, (run.call_count, pip.call_count)
    assert qty == {'1': 2, '2': 9} and set(types) == {'1', '2'}                       # the caller's pieces are not changed
    cfg.s1 = False                                         # a run on its own still fills the holes itself
    with mock.patch.object(NS, 'part_in_hole', wraps=NS.part_in_hole) as pip, mock.patch.object(NH, 'nestbolt', one_sheet):
        NH.run(qty, types, 3000, 1500, cfg, log=lambda s: None)
    assert pip.call_count == 1


class _Thread(threading.Thread):
    """a worker 'process' for the tests: nest_worker.serve in a thread."""
    def __init__(self, q, w, solve): super().__init__(target=nest_worker.serve, args=(q, str(w), solve, 0.01), daemon=True); self.start()
    def poll(self): return None if self.is_alive() else 0
    def wait(self): self.join(30)


def test_workers_take_each_job_once_biggest_first():
    import pickle
    for workers in (1, 4):
        q = tempfile.mkdtemp(prefix='q_'); done = []
        names = [f'{10 ** 7 - pcs:08d}_job{pcs}' for pcs in (5, 300, 40, 41, 7, 120, 9, 64)]
        for n in names: pickle.dump((n,), open(os.path.join(q, n + '.job'), 'wb'))
        def solve(n):
            if n.endswith('job40'): raise RuntimeError('this one fails')
            time.sleep(0.01); done.append(n)
        ts = [_Thread(q, w, solve) for w in range(workers)]
        open(os.path.join(q, 'stop'), 'w').close()
        for t in ts: t.wait()
        assert sorted(done) == sorted(n for n in names if not n.endswith('job40')), done       # each once
        if workers == 1: assert done == sorted(done) and done[0].endswith('job300'), done      # biggest first
        assert sorted(os.listdir(q)) == sorted([n + ('.fail' if n.endswith('job40') else '.done') for n in names] + ['stop'])   # each marked


def test_dependent_nest_is_queued_while_others_run():
    """blocks: A needs nest A then A2 (A2 is only known when A is solved); B needs B, which ends only when A2 is solved
    (or after 20 s); C needs Cfail (fails in the worker) then C2 (so never asked for here); D needs Dlost (its solve ends
    well but leaves no nest). A2 must be solved while B still runs, and nothing may hang."""
    tmp = tempfile.mkdtemp(prefix='ahead_'); path = lambda s: os.path.join(tmp, s + '.pkl'); order = []; a2 = threading.Event()
    needs = dict(A=['A', 'A2'], B=['B'], C=['Cfail', 'C2'], D=['Dlost'])
    def solve(s):
        if s == 'B': a2.wait(20)
        if s.endswith('fail'): order.append(s); raise RuntimeError('fails')
        if s.endswith('lost'): order.append(s); return
        open(path(s) + '.tmp', 'w').close(); os.replace(path(s) + '.tmp', path(s)); order.append(s)
        if s == 'A2': a2.set()
    job = lambda lib, d, S, SW, SH, edge: None if os.path.exists(path(S)) else (path(S), {'B': 9}.get(S, 1), (S,))
    def ahead(lib, d, F, SW, SH, edge):
        for s in needs[F]: nesting._cached_engine(lib, d, s, SW, SH, edge)
    jobs = {path(s): (9 if s == 'B' else 1, (s,)) for s in ('A', 'B', 'Cfail', 'Dlost')}
    blocks = [(F, 0, 0, 0) for F in 'ABCD']
    with mock.patch.multiple(nesting, _true_job=job, _ahead=ahead, _engine=lambda *a: [], NEST_WORKERS=2,
                             _worker=lambda q, w: _Thread(q, w, solve)), mock.patch.object(tempfile, 'tempdir', tmp):
        nesting._solve_ahead(None, 'D1', jobs, blocks, poll=0.02)
    assert sorted(order) == ['A', 'A2', 'B', 'Cfail', 'Dlost'], order        # each once; C2 is left to the build
    assert order.index('A2') < order.index('B'), order                       # A2 was solved next to B, not after it
    assert sorted(os.listdir(tmp)) == ['A.pkl', 'A2.pkl', 'B.pkl'], os.listdir(tmp)       # job folder removed


def test_build_asks_for_no_nest_the_look_ahead_left_out():
    """the real look-ahead against the real build on the 2-day fixture, with a stand-in solver (the rectangle nest of the
    rows, 'solved' = its cache file exists): after _prefetch, _nest must find every nest it asks for already solved,
    also the ones that depend on earlier results (rest after the operator programs, later kit sizes)."""
    import pandas as pd, nest_sparrow_adapter as nsa
    L = pd.read_pickle(os.path.join(HERE, 'fixtures', 'L_base_app_pLAN1_06_07Dec.pkl'))
    tmp = tempfile.mkdtemp(prefix='ahead_'); late, asked = [], set()
    def mark(*job): open(job[1] if isinstance(job[0], str) else nsa.cache_path(*job), 'w').close()              # the worker's solve
    def ways(path, d):                                          # the other ways of a block: solved by a worker too
        asked.add(path)
        if not os.path.exists(path): late.append(('ways', len(d['parts']))); open(path, 'w').close()
        return []
    def nest_rows(R, SW, SH, O, cfg=None, engine_ver=None):
        p = nsa.cache_path(R, SW, SH, O, cfg); asked.add(p)
        if not os.path.exists(p): late.append((int(R.qty.sum()), len(R))); open(p, 'w').close()         # solved by the build itself
        return nesting._nrect(R, SW, SH, cfg.edge)
    pre = nesting._prefetch; rounds = []; said = []
    def prefetch(lib, d, groups): pre(lib, d, groups); rounds.append((len(os.listdir(tmp)), len(late)))
    with mock.patch.multiple(nesting, ENGINE='hybrid', TRUE_SHAPES=True, _NSCFG=NH.Cfg(gap=nesting.ne.GAP, edge=nesting.ne.MARGIN),
                             NW=mock.Mock(job=nest_ways.job, solve=ways, OutOfTime=nest_ways.OutOfTime, first=lambda: ()), nsa=nsa, NEST_WORKERS=4, _worker=lambda q, w: _Thread(q, w, mark), _prefetch=prefetch, _LIB=[], progress=said.append, create=True), \
            mock.patch.object(nsa, 'CACHE', tmp), mock.patch.object(nsa, 'nest_rows', nest_rows), mock.patch.object(tempfile, 'tempdir', tmp):
        nesting._RECTS.clear(); nesting.build(L, pull=False)
    assert rounds and rounds[0][0] >= 2, rounds                 # the workers did solve nests on the first day
    assert not late, late                                       # and the build solved none itself
    assert asked <= {os.path.join(tmp, f) for f in os.listdir(tmp)}
    # #377 the build says where it is: each day with its blocks, the nests solved ahead, each block nested
    days = [m for m in said if m.startswith('day ')]
    assert len(days) == 2 and days[0].startswith('day 1 of 2, ') and days[1].startswith('day 2 of 2, '), said
    assert any(' nests solved' in m for m in said) and any(m.endswith(' nested') and ': block 1 of ' in m for m in said), said


def test_progress_goes_to_the_build_log():
    import contextlib, io
    err, out = io.StringIO(), io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out), mock.patch.object(nesting, 'PROGRESS', True):
        nesting.progress('day 1 of 2, Thu 03-Dec: 4 blocks')
    with contextlib.redirect_stderr(err): nesting.progress('the release check says nothing')
    assert err.getvalue() == 'nesting: day 1 of 2, Thu 03-Dec: 4 blocks\n' and out.getvalue() == '', (err.getvalue(), out.getvalue())


def test_job_folder_error_is_left_to_the_build():
    tmp = tempfile.mkdtemp(prefix='ahead_')
    def no_worker(q, w): raise OSError('cannot start a worker')
    with mock.patch.object(nesting, '_worker', no_worker), mock.patch.object(tempfile, 'tempdir', tmp):
        nesting._solve_ahead(None, 'D1', {os.path.join(tmp, 'a.pkl'): (1, ('a',)), os.path.join(tmp, 'b.pkl'): (1, ('b',))}, [])
    assert os.listdir(tmp) == []


if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'): f(); print('PASS', n)
