# D039 feedback (plans are code): nest the plan once (no drawings) and see what the drawn-nest raise adds to the Bodors.
# If a machine-day goes over 22 h, the extra hours of that day go to nest_extra.json; balance.py then plans that day
# lower (D025 moves units forward without changing sets) and run_all.sh rebuilds. Exit 0 = every machine-day <= 22 h.
import json, os, sys, pandas as pd
os.environ['NEST_LOOP'] = '1'          # D060: inside the D039 loop the hybrid engine nests with rectangles (hybrid once after the loop)
import nesting
L = pd.read_pickle('L.pkl'); S = json.load(open('sched.json')); DAYS = list(S)
CTX = list(json.load(open('sched_week.json'))) if os.path.exists('sched_week.json') else DAYS      # D118: L.pkl = the rows of the whole plan
L['mat'] = L.mat.fillna('MS HR'); L['o'] = L.mat.map(nesting.ORDER_M)
L = L.sort_values(['day', 'machine', 'o', 'thk', 'size', 'model', 'mo', 'assy', 'part'],
                  key=lambda c: c.map({d: i for i, d in enumerate(CTX)}) if c.name == 'day' else c).reset_index(drop=True)
PULL = os.environ.get('PULL_AHEAD', '1') == '1'
BL, W, _ = nesting.build(L, pull=PULL, days=DAYS)
ld = (W.groupby(['day', 'machine'])['min'].sum() / 60)
EX = json.load(open('nest_extra.json')) if os.path.exists('nest_extra.json') else {}
over = False
for d in DAYS:
    exc = max([ld.get((d, m), 0.0) - 22.0 for m in ('Bodor 1', 'Bodor 2')])
    if exc > 0.049:
        EX[d] = round(EX.get(d, 0.0) + exc + 0.1, 2); over = True
    print(d, {m: round(ld.get((d, m), 0.0), 2) for m in ('Bodor 1', 'Bodor 2')}, 'extra h for balance', EX.get(d, 0.0))
for b in BL:
    if b.get('raised'): print('raised', b['day'], b['machine'], b['mat'], b['thk'], b['size'], b['raised'])
json.dump(EX, open('nest_extra.json', 'w', newline='\n'), indent=1)
sys.exit(3 if over else 0)
