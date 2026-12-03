# TX cutting demand from Beda's "pLAN 1.xlsx" (S013): all open quantities spread over the working days, 30 complete sets/day.
# Writes demand_all.csv (every open item, blank = already finished), sets_plan.csv (sets per model per day),
# demand_days.csv and _run/plan/sched.json.
# Sets rule (Medium, coordinator 02-12): remainders are nested. Set k of a model (k = 1..max open units) needs every
# assembly whose open units >= k, so set 1 needs the most assemblies; a set is complete when those assemblies are cut.
# Priority (Beda 02-12, option B): small leftovers + whole orders first, then the file order. Friday off (Sat-Thu week).
# SO fix (Beda 02-12): 10017E11M11 is SO S01360-2 (file said S01328-10).
import os, sys, json, datetime as dt, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
SETS_PER_DAY = 30; START = dt.date(2026, 12, 3)
SO_FIX = {'10017E11M11': 'S01360-2'}
FIRST = ['44003E19M13', '44008E11M11', '10017E11M11', '14006E15M16', '44002E17M14']      # option B: small leftovers + whole orders
D = pd.read_excel(os.path.join(HERE, 'input', 'pLAN 1.xlsx')); D.columns = [c.strip() for c in D.columns]
D['Bom'] = D.Bom.str.strip(); D['SO'] = D.SO.str.strip(); D['SO'] = [SO_FIX.get(m, s) for m, s in zip(D.Bom, D.SO)]
OLD = json.load(open(os.path.join((os.environ.get('ATC_ENGINE') or os.path.join(HERE, '..', '..', '99_Scripts', 'tx')), 'plan_build', 'plan', 'sched.json')))
def mo_of(m, so):
    """MO from the W48 plan for the same model whose SO list contains this SO (inferred, Medium); else '-' (not given)."""
    c = {u['mo'] for v in OLD.values() for u in v if u['model'] == m and so in str(u['so']).split('\n')}
    return sorted(c, key=len)[-1] if c else '-'
ASSY = ['CF', 'TC', 'TN', 'CB']
rows = []
for _, r in D.iterrows():
    for a in ASSY:
        if r[a] == r[a] and r[a] > 0: rows.append(dict(model=r.Bom, so=r.SO, mo=mo_of(r.Bom, r.SO), assy=a, open_units=int(r[a])))
A = pd.DataFrame(rows); A.to_csv(os.path.join(HERE, 'demand_all.csv'), index=False, lineterminator='\n')
order = FIRST + [m for m in D.Bom if m not in FIRST]
# set queue: (model, k) in priority order
Q = [(m, k) for m in order for k in range(1, int(A[A.model == m].open_units.max()) + 1)]
days, d = [], START
while len(days) * SETS_PER_DAY < len(Q):
    if d.weekday() != 4: days.append(d)          # Friday off
    d += dt.timedelta(days=1)
DK = [x.strftime('%d-%b %a') for x in days]      # date first: nest tab names use the day's first 3 characters (Thu 03 / Thu 10 clash)
RUNPLAN = os.path.join(HERE, '_run', 'plan')
if len(sys.argv) > 1 and sys.argv[1] == 'rates':
    # pass 1: one pseudo-day with every open unit -> plan.py gives sheets per unit per (model, assy, material, thk, size)
    os.makedirs(RUNPLAN, exist_ok=True)
    json.dump({'RATES': [dict(model=x.model, so=x.so, mo=x.mo, assy=x.assy, units=x.open_units) for x in A.itertuples()]},
              open(os.path.join(RUNPLAN, 'sched.json'), 'w', newline='\n'), indent=1)
    sys.exit(0)
# pass 2 (Beda 02-12 10:00: "distribute so nesting is easy"): start from the priority queue (30 sets/day), then swap sets of
# different models between neighbouring days only (priority kept within +-1 day) while the day blocks get easier to nest:
# cost per day = sum over material + thk + sheet-size blocks of (ceil(net) - net) [empty part of the last sheet]
#              + BLOCK_W per block [each block is one more nest/program]. First improvement, fixed order -> deterministic.
BLOCK_W = 0.5; WINDOW = 1
import pickle, math
LR = pd.read_pickle(os.path.join(RUNPLAN, 'L.pkl'))
LR = LR.assign(blk=LR.mat.fillna('MS HR') + '|' + LR.thk.astype(str) + '|' + LR['size'])
RATE = (LR.groupby(['model', 'assy', 'blk']).sheets.sum() / LR.groupby(['model', 'assy', 'blk']).units.max()).to_dict()
NEED = {(m, k): [x.assy for x in A[A.model == m].itertuples() if x.open_units >= k] for m, k in Q}
def vec(s):
    m, k = s; v = {}
    for a in NEED[s]:
        for (mm, aa, b), r in RATE.items():
            if mm == m and aa == a: v[b] = v.get(b, 0) + r
    return v
VEC = {s: vec(s) for s in Q}
def _tot(day_sets):
    t = {}
    for s in day_sets:
        for b, r in VEC[s].items(): t[b] = t.get(b, 0) + r
    return t
def cost(day_sets):
    t = _tot(day_sets)
    return sum(math.ceil(round(x, 2) - 1e-9) - x + BLOCK_W for x in t.values() if x > 0.004)
CAP = float(os.environ.get('SHEETS_PER_DAY', '0'))                 # Beda 02-12 10:12: he cuts ~90 sheets/day on average
if CAP:   # option: fill each day in priority order up to ~CAP sheets to issue (sets per day then vary)
    DS, cur = [], []
    for s in Q:
        if cur and sum(math.ceil(round(x, 2) - 1e-9) for x in _tot(cur + [s]).values()) > CAP:
            DS.append(cur); cur = []
        cur.append(s)
    DS.append(cur); days, d = [], START
    while len(days) < len(DS):
        if d.weekday() != 4: days.append(d)
        d += dt.timedelta(days=1)
    DK = [x.strftime('%d-%b %a') for x in days]
else:
    DS = [Q[i * SETS_PER_DAY:(i + 1) * SETS_PER_DAY] for i in range(len(DK))]
qd = {s: i for i, x in enumerate(DS) for s in x}                 # queue day of each set
C = [cost(x) for x in DS]; c0 = sum(C); improved = True; it = 0
while improved and it < 200:
    improved = False; it += 1
    for i in range(len(DS) - 1):
        for j in range(i + 1, min(len(DS), i + 1 + WINDOW)):
            for a in sorted(set(DS[i]), key=Q.index):
                if abs(j - qd[a]) > WINDOW: continue
                best = None
                for b in sorted(set(DS[j]), key=Q.index):
                    if b[0] == a[0] or abs(i - qd[b]) > WINDOW: continue
                    di = [x for x in DS[i] if x != a] + [b]; dj = [x for x in DS[j] if x != b] + [a]
                    g = C[i] + C[j] - cost(di) - cost(dj)
                    if g > 1e-6 and (best is None or g > best[0]): best = (g, b, di, dj)
                if best:
                    _, b, DS[i], DS[j] = best; C[i], C[j] = cost(DS[i]), cost(DS[j]); improved = True
print(f'day cost (empty sheet parts + {BLOCK_W} per block): queue {c0:.2f} -> {sum(C):.2f} after {it} passes')
DS = [sorted(x, key=Q.index) for x in DS]
sched = {k: [] for k in DK}; SP = []
for i, k_ in enumerate(DK):
    chunk = DS[i]
    for m in dict.fromkeys(x[0] for x in chunk):
        ks = [k for mm, k in chunk if mm == m]; SP.append(dict(model=m, day=k_, sets=len(ks)))
        for x in A[A.model == m].itertuples():
            n = sum(1 for k in ks if k <= x.open_units)
            if n: sched[k_].append(dict(model=m, so=x.so, mo=x.mo, assy=x.assy, units=n))
os.makedirs(os.path.join(HERE, '_run', 'plan'), exist_ok=True)
json.dump(sched, open(os.path.join(HERE, '_run', 'plan', 'sched.json'), 'w', newline='\n'), indent=1)
pd.DataFrame(SP).to_csv(os.path.join(HERE, '_run', 'plan', 'sets_plan.csv'), index=False, lineterminator='\n')
pd.DataFrame(SP).to_csv(os.path.join(HERE, 'sets_plan.csv'), index=False, lineterminator='\n')
pd.DataFrame([dict(day=k_, **u) for k_, v in sched.items() for u in v]).to_csv(os.path.join(HERE, 'demand_days.csv'), index=False, lineterminator='\n')
# check: every open unit planned exactly once
got = pd.DataFrame([u for v in sched.values() for u in v]).groupby(['model', 'assy']).units.sum()
want = A.set_index(['model', 'assy']).open_units
assert got.sort_index().equals(want.sort_index()), (got, want)
print('days', DK, 'sets', len(Q)); print(pd.DataFrame(SP).pivot_table(index='model', columns='day', values='sets', aggfunc='sum', sort=False).fillna(0).astype(int).to_string())
