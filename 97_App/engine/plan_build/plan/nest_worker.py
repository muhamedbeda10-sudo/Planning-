# D058 worker: solves true-shape blocks into the content-hash cache (NEST_CACHE). Started by nesting._solve_ahead.
# D116: the jobs are files '<order>_<key>.job' in one folder (argument 1), each a pickle of (rows, SW, SH, outlines, cfg);
# cfg carries the block's gap / edge (D061: NR01 / NR02 or NR23). A worker (number = argument 2) takes the first job in
# name order by renaming it to '.run<number>' (only one rename wins) and removes that file when the solve ends.
# It stops when the folder holds 'stop' and no job, or when the build stopped touching 'alive' (it is gone).
import os, sys, pickle, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def serve(q, w, solve, idle=0.2, lost=600.0):
    stale = lambda: time.time() - os.path.getmtime(os.path.join(q, 'alive')) > lost
    while True:
        try:
            if stale():                              # looked at twice: after the PC slept, the build touches it again at once
                time.sleep(10 * idle)
                if stale(): return
            names = sorted(n for n in os.listdir(q) if n.endswith('.job'))
        except OSError: return                       # the folder is gone
        for n in names:
            mine = os.path.join(q, n[:-4] + f'.run{w}')
            try: os.rename(os.path.join(q, n), mine)
            except OSError: continue                 # another worker took it
            try:
                with open(mine, 'rb') as f: job = pickle.load(f)
                solve(*job)
            except Exception as e: print('worker: block failed', type(e).__name__, file=sys.stderr)
            os.remove(mine); break
        else:
            if os.path.exists(os.path.join(q, 'stop')): return
            time.sleep(idle)


if __name__ == '__main__':
    import nest_sparrow_adapter as nsa
    serve(sys.argv[1], sys.argv[2], nsa.nest_rows)
