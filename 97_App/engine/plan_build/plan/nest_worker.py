# D058 worker: solves true-shape blocks into the content-hash cache (NEST_CACHE). Started by nesting._solve_ahead.
# D182: the jobs are files '<order>_<key>.job' in one folder (argument 1), each a pickle of (rows, SW, SH, outlines, cfg);
# cfg carries the block's gap / edge (D061: NR01 / NR02 or NR23); or ('ways', cache file, block) = the ways of a block (nest_ways.py). A worker (number = argument 2) takes the first job in
# name order by renaming it to '.run<number>' (only one rename wins); when the solve ends it renames that file to '.done',
# or to '.fail' when the solve raised. It stops when the folder holds 'stop' and no job, and at once when the build that
# started it is gone (its end of the worker's stdin closes).
import os, sys, pickle, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def serve(q, w, solve, idle=0.2):
    while True:
        try: names = sorted(n for n in os.listdir(q) if n.endswith('.job'))
        except OSError: return                       # the folder is gone
        for n in names:
            mine = os.path.join(q, n[:-4] + f'.run{w}')
            try: os.rename(os.path.join(q, n), mine)
            except OSError: continue                 # another worker took it
            end = '.done'
            try:
                with open(mine, 'rb') as f: job = pickle.load(f)
                solve(*job)
            except Exception as e:
                print('worker: block failed', type(e).__name__, file=sys.stderr); end = '.fail'
            os.replace(mine, mine.rpartition('.run')[0] + end); break
        else:
            if os.path.exists(os.path.join(q, 'stop')): return
            time.sleep(idle)


if __name__ == '__main__':
    import threading
    import nest_sparrow_adapter as nsa
    def gone():                                      # blocks until the build's end of stdin closes: the build is gone
        while os.read(0, 4096): pass
        os._exit(1)
    threading.Thread(target=gone, daemon=True).start()
    def solve(*job):
        if isinstance(job[0], str):
            import nest_ways
            nest_ways.solve(*job[1:])
        else: nsa.nest_rows(*job)
    serve(sys.argv[1], sys.argv[2], solve)
