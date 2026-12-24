# python run.py <CL_ROOT> <out_dir> <N workers> <methods comma> <jobs> [variant]
#   jobs: B### / O### ids (comma) | all (every block) | filter:expr (blocks.csv) | orders (every order job) | cases (the
#   report's six orders, keys.REPORT_ORDERS); '-uN' after orders, cases or an O### id = those orders nested day by day,
#   N units a day (#465), e.g. cases-u30.
# Runs bench.py for every method x job, N at a time, biggest jobs first (so the long ones do not end the run alone).
import os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
import keys
CL, OUT, N = sys.argv[1], sys.argv[2], int(sys.argv[3])
MS = sys.argv[4].split(','); SEL = sys.argv[5]; VAR = sys.argv[6] if len(sys.argv) > 6 else 'new'
HERE = os.path.dirname(os.path.abspath(__file__))
B = pd.read_csv(os.path.join(HERE, 'blocks.csv'))
O = pd.read_csv(os.path.join(HERE, 'orders.csv')).rename(columns={'order': 'block'})
big = os.environ.get('ORDER', 'big') != 'small'
grp = re.fullmatch(r'(orders|cases)(?:-u(\d+))?', SEL)
if SEL.startswith('filter:'): B = B.query(SEL[7:])
elif grp: B = (O if grp[1] == 'orders' else O[O.case == 1]).assign(block=lambda x: x.block + (f'-u{grp[2]}' if grp[2] else ''))
if SEL == 'all' or SEL.startswith('filter:') or grp: ids = list(B.sort_values('pieces', ascending=not big).block)
else:                                                  # ids as given (B### / O### / O###-uN)
    P = pd.concat([B, O]).set_index('block').pieces
    ids = sorted(SEL.split(','), key=lambda j: P[keys.job(j)[0]], reverse=big)
jobs = [(m, b) for b in ids for m in MS if not os.path.exists(os.path.join(OUT, keys.tag(m, b, VAR) + '.json'))]
os.makedirs(os.path.join(OUT, 'logs'), exist_ok=True)
# NEST_SETTINGS -> a file that does not exist: every PC runs the methods' own settings, not its local nest_settings.json
env = dict(os.environ, CL_ROOT=CL, PYTHONUTF8='1', PYTHONIOENCODING='utf-8', PYTHONHASHSEED='0', NEST_WORKERS='1',
           NEST_SETTINGS=os.path.join(os.path.abspath(OUT), 'no_local_settings.json'))
t0, lock = time.time(), threading.Lock(); log = open(os.path.join(OUT, 'run.log'), 'a', encoding='utf-8')
print(f'{len(jobs)} jobs', file=log, flush=True)


def job(mb):
    m, b = mb; t = time.time()
    with open(os.path.join(OUT, 'logs', keys.tag(m, b, VAR) + '.log'), 'w', encoding='utf-8') as f:
        rc = subprocess.run([sys.executable, os.path.join(HERE, 'bench.py'), m, b, OUT, VAR], env=env, stdout=f, stderr=subprocess.STDOUT).returncode
    with lock: print(f'{time.time() - t0:7.0f}s done {m} {b} exit {rc} ({time.time() - t:.0f}s)', file=log, flush=True)


with ThreadPoolExecutor(N) as ex: list(ex.map(job, jobs))
print(f'ALL DONE {time.time() - t0:.0f}s', file=log, flush=True)
