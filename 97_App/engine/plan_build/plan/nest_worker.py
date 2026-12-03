# D058 worker: solves a list of true-shape blocks into the content-hash cache (NEST_CACHE). Called by nesting._prefetch.
# Each job = (rows, SW, SH, outlines, cfg); cfg carries the block's gap / edge (D061: NR01 / NR02 or NR23).
import os, sys, pickle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nest_sparrow_adapter as nsa
jobs = pickle.load(open(sys.argv[1], 'rb'))
for R, SW, SH, O, cfg in jobs:
    try: nsa.nest_rows(R, SW, SH, O, cfg)
    except Exception as e: print('worker: block failed', type(e).__name__, file=sys.stderr)
