# LEGACY scheduler (sched_params sched_mode = legacy; freeze 03-12): the D065 scheduler exactly as it ran on 02-12 16:34
# (98_Backup/2026-12-02_week49_plan), kept unchanged so a legacy run reproduces the plans built with it (pLAN1 fixD067).
# Day capacity 90 issued sheets (DAY_SHEETS), no per-assembly units limit, no TN+TC pairing, no week horizon, no CB
# own days. Do not edit: new behaviour goes into scheduler.py behind sched_params settings.

# Multi-objective cutting scheduler (Beda 02-12 11:35 + 11:54 approval; decision row in 01_Decisions_Log.csv).
# The planner decides by itself which complete sets are cut on which day, scoring every candidate plan on:
#   delivery  - cut due date = Plan Tracker FAB need date - 1 day; lateness in working days (L + 0.1 L^2 per assembly
#               unit, so the most overdue go first)
#   sets      - complete sets as early as possible (sum of the completion day of every set; small sets fill days)
#   sheets    - sheet use: empty part of the last sheet of every material + thk + sheet size block per day
#               (ceil(net) - net) + 0.5 per block (one more program), the cost make_demand.py used (Beda 02-12 10:00)
# score = sum(weight x objective / objective of the reference plan)  (reference = due-date order).
# Default weights balanced 1 / 1 / 1; one objective = 1 / 0.01 / 0.01; or any mix.
# Day capacity: PROVISIONAL ~90 Bodor sheets to issue per day (Beda's average, 02-12 10:12) until the cutting parameters
# arrive (Beda 11:54: capacity "not now"). What-if: urgent orders, capacity factor per day (machine down), material
# shortage (block not available before a date).
# A set = one unit of an order whose open assemblies are cut together (make_demand.py rule: set k needs every assembly
# with open units >= k). Deterministic: fixed seeds, fixed move order, work budget (no clock) -> same inputs, same plan.
import datetime as dt, json, math, os
from collections import defaultdict
from tracker_due import read_tracker, unit_dues, LEAD_DAYS

ASSY = ['CF', 'TC', 'TN', 'CB']
BLOCK_W = 0.5
DAY_SHEETS = 90            # provisional (see header)
CHUNK = 5                  # sets moved together in the search
MAX_PASSES = 6
PRESETS = {'balanced': (1, 1, 1), 'delivery': (1, .01, .01), 'sets': (.01, 1, .01), 'sheets': (.01, .01, 1)}


def is_off(d): return d.weekday() == 4          # Friday off (Sat-Thu week)


def work_days_from(start, n):
    out, d = [], start
    while len(out) < n:
        if not is_off(d): out.append(d)
        d += dt.timedelta(days=1)
    return out


def late_days(due, day):
    """working days the cut is after its due date (0 if on time)."""
    if due is None or day <= due: return 0
    n, d = 0, due
    while d < day:
        d += dt.timedelta(days=1)
        if not is_off(d): n += 1
    return n


def ceil2(x): return math.ceil(round(x, 2) - 1e-9)


def label(d): return d.strftime('%d-%b %a')


# ---------------------------------------------------------------- inputs
def read_demand(path, so_fix=None):
    """Beda's demand file: Bom, SO, CF, TC, TN, CB (open units; blank = finished). -> list of orders."""
    import pandas as pd
    D = pd.read_excel(path); D.columns = [str(c).strip() for c in D.columns]
    out = []
    for i, r in D.iterrows():
        if r.get('Bom') != r.get('Bom') or r.get('Bom') is None: continue
        m, so = str(r['Bom']).strip(), str(r['SO']).strip()
        fx = (so_fix or {}).get(m)
        if fx and fx.get('from') == so: so = fx['to']
        op = {a: int(r[a]) for a in ASSY if a in D.columns and r[a] == r[a] and r[a] is not None and r[a] > 0}
        if op: out.append(dict(model=m, so=so, open=op, due_given=None, src='demand', row=i + 2))
    return out


def mo_lookup(old_sched):
    def mo_of(m, so):
        c = {u['mo'] for v in old_sched.values() for u in v if u['model'] == m and so in str(u['so']).split('\n')}
        return sorted(c, key=len)[-1] if c else '-'
    return mo_of


def make_sets(orders, need, priority_first=(), lead=LEAD_DAYS):
    """Sets of every order; due per assembly unit from the tracker (or the urgent order's own date)."""
    sets, used = [], defaultdict(int)
    for oi, o in enumerate(orders):
        dues = {}
        for a, n in o['open'].items():
            if o['due_given']:
                dues[a] = [o['due_given']] * n
            else:   # tracker need of (model, assy) is shared by the orders of that model in file order
                allv = unit_dues(need, o['model'], a, used[(o['model'], a)] + n, lead)
                dues[a] = allv[used[(o['model'], a)]:]; used[(o['model'], a)] += n
        for k in range(1, max(o['open'].values()) + 1):
            asy = tuple(a for a in ASSY if o['open'].get(a, 0) >= k)
            due = {a: dues[a][k - 1] for a in asy}
            sets.append(dict(i=len(sets), order=oi, model=o['model'], so=o['so'], k=k, assy=asy, due=due,
                             due_min=min([d for d in due.values() if d] or [None], key=lambda x: x or dt.date.max),
                             prio=(list(priority_first).index(o['model']) if o['model'] in priority_first else len(priority_first))))
    return sets


def set_vectors(sets, rate):
    """sheets of every material + thk + size block that one set needs (from plan.py rates pass)."""
    V = []
    for s in sets:
        v = defaultdict(float)
        for a in s['assy']:
            for b, r in rate.get((s['model'], a), {}).items(): v[b] += r
        V.append(dict(v))
    return V


# ---------------------------------------------------------------- core
class Problem:
    def __init__(self, sets, vec, start, weights, cap=None, shortage=None, max_days=200):
        self.S, self.V, self.start, self.max_days = sets, vec, start, max_days
        self.W = weights
        self.cap = cap or {}                     # date -> sheets for that day (what-if)
        self.short = shortage or []              # [(block, available_from_date)]
        self.dates = work_days_from(start, max_days)

    def capacity(self, d): return self.cap.get(self.dates[d], DAY_SHEETS)

    def allowed(self, s, d):
        dd = self.dates[d]
        return not any(b in self.V[s] and dd < frm for b, frm in self.short)

    def fill(self, order):
        """sets in priority order fill each day up to its capacity (issued sheets); a set not allowed yet waits."""
        rem, days, d = list(order), [], 0
        while rem and d < self.max_days:
            cur, load, iss, cap, skipped = [], defaultdict(float), 0, self.capacity(d), []
            for s in rem:
                if not self.allowed(s, d): skipped.append(s); continue
                v = self.V[s]
                new = iss + sum(ceil2(load[b] + x) - ceil2(load[b]) for b, x in v.items())
                if cur and new > cap: break
                cur.append(s); iss = new
                for b, x in v.items(): load[b] += x
                if cap <= 0: break
            if cur:
                taken = set(cur); rem = [s for s in rem if s not in taken]
            days.append(cur); d += 1
        while days and not days[-1]: days.pop()
        if rem: raise RuntimeError(f'{len(rem)} sets could not be placed in {self.max_days} days (shortage / capacity)')
        return days

    def objectives(self, days):
        dl = st = sh = 0.0
        for d, ss in enumerate(days):
            date = self.dates[d]; load = defaultdict(float)
            for s in ss:
                st += d + 1
                for a, due in self.S[s]['due'].items():
                    L = late_days(due, date); dl += L + 0.1 * L * L
                for b, x in self.V[s].items(): load[b] += x
            sh += sum(ceil2(x) - x + BLOCK_W for x in load.values() if x > 0.004)
        return dl, st, sh

    def score(self, order, ref):
        o = self.objectives(self.fill(order))
        return sum(w * x / r for w, x, r in zip(self.W, o, ref)), o


def _chunks(order, S):
    """consecutive identical sets (same order, assemblies, due) moved together, up to CHUNK."""
    out, cur = [], []
    for s in order:
        if cur and (len(cur) >= CHUNK or (S[s]['order'], S[s]['assy'], tuple(sorted(S[s]['due'].items(), key=str))) !=
                    (S[cur[-1]]['order'], S[cur[-1]]['assy'], tuple(sorted(S[cur[-1]]['due'].items(), key=str)))):
            out.append(cur); cur = []
        cur.append(s)
    if cur: out.append(cur)
    return out


def seeds(P):
    S, V = P.S, P.V
    far = dt.date.max
    tot = lambda s: sum(V[s].values())
    dom = lambda s: max(V[s].items(), key=lambda kv: kv[1])[0] if V[s] else ''
    return {
        'due date': sorted(range(len(S)), key=lambda s: (S[s]['due_min'] or far, S[s]['prio'], S[s]['order'], S[s]['k'])),
        'priority list': sorted(range(len(S)), key=lambda s: (S[s]['prio'], S[s]['order'], S[s]['k'])),
        'small sets first': sorted(range(len(S)), key=lambda s: (round(tot(s), 2), S[s]['due_min'] or far, S[s]['order'], S[s]['k'])),
        'by sheet block': sorted(range(len(S)), key=lambda s: (dom(s), S[s]['due_min'] or far, S[s]['order'], S[s]['k'])),
    }


def _search(P, name, order, ref):
    """first-improvement insert moves of chunks, fixed order, work budget MAX_PASSES (no clock) -> deterministic."""
    ch = _chunks(order, P.S)
    flat = lambda c: [s for x in c for s in x]
    cur, o = P.score(flat(ch), ref)
    passes, evals, improved = 0, 0, True
    while improved and passes < MAX_PASSES:
        improved = False; passes += 1
        i = 0
        while i < len(ch):
            for j in range(len(ch)):
                if j == i or j == i + 1: continue
                c2 = ch[:i] + ch[i + 1:]; jj = j if j < i else j - 1
                c2 = c2[:jj] + [ch[i]] + c2[jj:]
                sc, oo = P.score(flat(c2), ref); evals += 1
                if sc < cur - 1e-9:
                    ch, cur, o, improved = c2, sc, oo, True
                    break
            i += 1
    return dict(name=name, score=cur, order=flat(ch), obj=o, passes=passes, evals=evals)


def optimise(P, log=print, workers=None):
    """every seed searched in its own process (Beda: use the PC's cores); best score wins, ties -> seed order."""
    sd = seeds(P)
    r0 = P.objectives(P.fill(sd['due date']))
    ref = (max(r0[0], 1.0), max(r0[1], 1.0), max(r0[2], 1e-6))      # reference plan = due-date order
    names = list(sd)
    if workers == 1:
        res = [_search(P, n, sd[n], ref) for n in names]
    else:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=workers or len(names)) as ex:
            res = list(ex.map(_search, [P] * len(names), names, [sd[n] for n in names], [ref] * len(names)))
    best = None
    for r in res:
        o = r['obj']
        log(f"  seed {r['name']:17s} score {r['score']:.4f}  delivery {o[0]:.1f}  sets {o[1]:.0f}  sheets {o[2]:.2f}  ({r['passes']} passes, {r['evals']} plans tried)")
        if best is None or r['score'] < best['score'] - 1e-9: best = r
    return dict(score=best['score'], order=best['order'], obj=best['obj'], seed=best['name'], ref=ref)

# ---------------------------------------------------------------- report
def report(P, days, orders, obj, mo_of):
    S, V = P.S, P.V
    per_day, sched, sets_plan, late_rows = [], {}, [], []
    for d, ss in enumerate(days):
        date = P.dates[d]; k = label(date); load = defaultdict(float); late_u = 0
        units = defaultdict(int); nsets = defaultdict(int)
        for s in ss:
            x = S[s]; nsets[x['model']] += 1
            for a in x['assy']:
                units[(x['model'], x['so'], a)] += 1
                L = late_days(x['due'][a], date)
                if L: late_u += 1; late_rows.append(dict(day=k, model=x['model'], so=x['so'], assy=a, set_k=x['k'], due=str(x['due'][a]), late_days=L))
            for b, v in V[s].items(): load[b] += v
        sched[k] = [dict(model=m, so=so, mo=mo_of(m, so), assy=a, units=n) for (m, so, a), n in units.items()]
        sets_plan += [dict(model=m, day=k, sets=n) for m, n in nsets.items()]
        per_day.append(dict(day=k, date=str(date), sets=len(ss), issued=sum(ceil2(x) for x in load.values() if x > 0.004),
                            net=round(sum(load.values()), 2), blocks=sum(1 for x in load.values() if x > 0.004),
                            waste=round(sum(ceil2(x) - x for x in load.values() if x > 0.004), 2), late_units=late_u,
                            capacity=P.capacity(d)))
    due_units = sum(1 for s in S for d in s['due'].values() if d)
    late_units = len(late_rows)
    k = dict(days=len(days), sets=len(S), issued=sum(x['issued'] for x in per_day), net=round(sum(x['net'] for x in per_day), 2),
             waste=round(sum(x['waste'] for x in per_day), 2), blocks=sum(x['blocks'] for x in per_day),
             late_units=late_units, late_unit_days=sum(r['late_days'] for r in late_rows),
             max_late_days=max([r['late_days'] for r in late_rows] or [0]), units_with_due=due_units,
             units_without_due=sum(1 for s in S for d in s['due'].values() if not d),
             avg_set_day=round(sum((d + 1) * len(ss) for d, ss in enumerate(days)) / max(1, len(S)), 2),
             obj_delivery=round(obj[0], 2), obj_sets=round(obj[1], 2), obj_sheets=round(obj[2], 2))
    return dict(kpis=k, per_day=per_day, sched=sched, sets_plan=sets_plan, late=late_rows)


def solve(orders, need, rate, start, weights, priority_first=(), cap=None, shortage=None, mo_of=lambda m, s: '-', log=print,
          lead_days=LEAD_DAYS):
    sets = make_sets(orders, need, priority_first, lead_days)
    vec = set_vectors(sets, rate)
    P = Problem(sets, vec, start, weights, cap, shortage)
    res = optimise(P, log)
    days = P.fill(res['order'])
    rep = report(P, days, orders, res['obj'], mo_of)
    rep.update(seed=res['seed'], score=round(res['score'], 4), weights=list(weights))
    # check: every open unit planned exactly once
    got = defaultdict(int)
    for v in rep['sched'].values():
        for u in v: got[(u['model'], u['so'], u['assy'])] += u['units']
    want = defaultdict(int)
    for o in orders:
        for a, n in o['open'].items(): want[(o['model'], o['so'], a)] += n
    assert dict(got) == dict(want), 'scheduler lost or doubled units'
    return rep


# ---------------------------------------------------------------- params / rates (shared by make_demand.py + simulate.py)
def load_inputs(P, here):
    """P = sched_params.json. -> orders (demand + urgent what-if orders), tracker need, start date."""
    start = dt.date.fromisoformat(P['start_date'])
    orders = read_demand(os.path.join(here, P['demand_file']), P.get('so_fix'))
    for u in (P.get('scenario') or {}).get('urgent', []):
        op = {a: int(u.get(a) or 0) for a in ASSY if int(u.get(a) or 0) > 0}
        if op: orders.append(dict(model=u['model'], so=u.get('so') or 'URGENT', open=op,
                                  due_given=dt.date.fromisoformat(u['due']) if u.get('due') else start, src='what-if'))
    need = {}
    if P.get('tracker_file'):
        need, _, _ = read_tracker(os.path.join(here, P['tracker_file']), start)
    return orders, need, start


def write_rates(orders, runplan, mo_of):
    os.makedirs(runplan, exist_ok=True)
    json.dump({'RATES': [dict(model=o['model'], so=o['so'], mo=mo_of(o['model'], o['so']), assy=a, units=n)
                         for o in orders for a, n in o['open'].items()]},
              open(os.path.join(runplan, 'sched.json'), 'w', newline='\n'), indent=1)


def read_rates(runplan):
    import pandas as pd
    LR = pd.read_pickle(os.path.join(runplan, 'L.pkl'))
    LR = LR.assign(blk=LR.mat.fillna('MS HR') + '|' + LR.thk.astype(str) + '|' + LR['size'])
    R = (LR.groupby(['model', 'assy', 'blk']).sheets.sum() / LR.groupby(['model', 'assy', 'blk']).units.max())
    rate = defaultdict(dict)
    for (m, a, b), r in R.items(): rate[(m, a)][b] = float(r)
    return dict(rate)


def scenario_args(P):
    sc = P.get('scenario') or {}
    cap = {}
    for c in sc.get('capacity', []):        # {date, factor} or {date, sheets}
        d = dt.date.fromisoformat(c['date'])
        cap[d] = round(float(c['sheets'])) if c.get('sheets') not in (None, '') else round(DAY_SHEETS * float(c.get('factor', 1)))
    short = [(f"{s['material']}|{float(s['thk'])}|{s['size']}", dt.date.fromisoformat(s['until'])) for s in sc.get('shortage', [])]
    return cap, short


def weights_of(P):
    w = P.get('weights') or 'balanced'
    return tuple(PRESETS[w]) if isinstance(w, str) else tuple(float(x) for x in w)
