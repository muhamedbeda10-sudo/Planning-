# Multi-objective cutting scheduler (Beda 02-12 11:35 + 11:54 approval; decision row in 01_Decisions_Log.csv).
# The planner decides by itself which complete sets are cut on which day, scoring every candidate plan on:
#   delivery  - cut due date = Plan Tracker FAB need date - 1 day; lateness in working days (L + 0.1 L^2 per assembly
#               unit, so the most overdue go first)
#   sets      - complete sets as early as possible (sum of the completion day of every set; small sets fill days)
#   sheets    - sheet use: empty part of the last sheet of every material + thk + sheet size block per day
#               (ceil(net) - net) + 0.5 per block (one more program), the cost make_demand.py used (Beda 02-12 10:00)
# score = sum(weight x objective / objective of the reference plan)  (reference = due-date order).
# Default weights balanced 1 / 1 / 1; one objective = 1 / 0.01 / 0.01; or any mix.
# Day capacity (D074, Beda 03-12 07:53): the ONLY limit is 30 units of EACH assembly per day (per_day_units, per assembly;
# capacity_overrides per date, 0 = holiday). No sheets-per-day or Bodor-hours limit until Beda adds machine parameters
# (sheet use stays an objective, hours stay information). What-if: urgent orders, units per date (machine down), material
# shortage (block not available before a date).
# Horizon (D075, Beda 03-12 08:05): ONE WEEK. Order = backlog first (oldest plan / week first, D069), then due date; due
# dates set the ORDER only, never the day (the search may reorder sets of the same class + due, e.g. for sheet use). Days are
# packed full from the first day (30 of each assembly). What does not fit by the week's last working day (week_end) is
# reported as overflow (MO, assembly, units), not spread silently. Calendar: Friday off (is_off); holidays = capacity_overrides.
# sched_params week_priority = backlog_first (default) | week_first (the week's own demand first, backlog fills the rest).
# CB (cable box) is its own set (cb_own_days, default true, coordinator 03-12): it fills free CB capacity up to 30/day on
# any day in the same order as its unit; CF / TC / TN of a unit stay one set, TN + TC paired.
# A set = one unit of an order whose open assemblies are cut together (make_demand.py rule: set k needs every assembly
# with open units >= k). Deterministic: fixed seeds, fixed move order, work budget (no clock) -> same inputs, same plan.
import bisect, datetime as dt, functools, hashlib, json, math, os, struct
from collections import defaultdict
from tracker_due import read_tracker, unit_dues, LEAD_DAYS

ASSY = ['CF', 'TC', 'TN', 'CB']
WEEK_PRIORITY = ('backlog_first', 'week_first')         # D075 sched_params week_priority (default backlog_first, D069)
BLOCK_W = 0.5
PER_DAY_UNITS = 30         # D074: units of EACH assembly per day (complete sets, D025); the only day limit
CHUNK = 5                  # sets moved together in the search
MAX_PASSES = 6
WINDOW = 15                # D069: move range of a chunk in big plans (see _search)
BIG = 80                   # D069: chunks above which the move range is limited
MAX_EVALS = 10000          # D113: plans one search of complete_sets / least_scrap may try (a work budget, no clock)
PRESETS = {'balanced': (1, 1, 1), 'delivery': (1, .01, .01), 'sets': (.01, 1, .01), 'sheets': (.01, .01, 1)}
# D079 plan methods (Beda 03-12, sched_params plan_method). Hard rules for every method: at most per_day_units of each
# assembly per day, no set later than its cut due date when the capacity allows it (deadline guard below), TN + TC of one
# line on the same day (pair_tn_tc, AR with TC, MB with TN through the plan groups), one-week horizon (week_end, overflow
# reported), backlog first (oldest first). The methods differ only in which sets fill the free capacity:
#   as_file       = day by day as the weekly plan file: every set on its cut due day (oven day - lead days); earlier only
#                   when that day is full (latest feasible day), never later; days are NOT packed
#   by_model      = batch by model across the week: the days are packed full, the sets of one model together, models in
#                   the order of their earliest due date
#   complete_sets = the plan with the best 'sets' score (most complete sets earliest)   } D113: both pick from ONE pool
#   least_scrap   = the plan with the best 'sheets' score (least sheet scrap)           } of plans - as_file's plan,
#                   every start order packed full (by_model's is one) and what the search makes of each start - so each
#                   wins or ties on its own measure against the other three methods
# No plan_method = the D075 scheduler as before (reproduces older plan folders).
PLAN_METHODS = ('as_file', 'by_model', 'complete_sets', 'least_scrap')
# D122 (Beda 04-12): plan_method = manual takes Beda's own layout (sched_params manual_days) instead of a method; manual.py
METHOD_WEIGHTS = {'complete_sets': 'sets', 'least_scrap': 'sheets'}


def is_off(d): return d.weekday() == 4          # Friday off (Sat-Thu week)


def work_days_from(start, n):
    out, d = [], start
    while len(out) < n:
        if not is_off(d): out.append(d)
        d += dt.timedelta(days=1)
    return out


@functools.lru_cache(maxsize=None)          # the search asks for the same pairs thousands of times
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


def make_sets(orders, need, priority_first=(), lead=LEAD_DAYS, cb_own=True):
    """Sets of every order; due per assembly unit from the tracker (or the urgent order's own date). cb_own (D075 b,
    03-12): the cable box (CB) of a unit is its own set, so CB fills free CB capacity (up to 30/day) on any day, in the same
    order (class, due) as its unit; CF / TC / TN stay one set, TN + TC paired (D074)."""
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
            sets.append(dict(i=len(sets), order=oi, model=o['model'], so=o['so'], mo=o.get('mo'), k=k, assy=asy, due=due,
                             due_min=min([d for d in due.values() if d] or [None], key=lambda x: x or dt.date.max),
                             prio=(list(priority_first).index(o['model']) if o['model'] in priority_first else len(priority_first)),
                             # D069 (Beda: balances from earlier weeks first, oldest first): class 0 = weekly-plan balance
                             # or backlog of an older plan (D076, app backlog_in.csv); a week row already past due is
                             # NOT backlog (D104): it stays a late set, in the method's order (D091)
                             first=(0, str(o['due_given'])) if str(o.get('kind', '')).startswith(('balance', 'backlog')) else (1, '')))
    sets = pair_tn_tc(sets)
    return split_cb(sets) if cb_own else sets


def split_cb(sets):
    """D075 b: CB of a set with other assemblies -> its own set right after it (same class, due of its CB unit)."""
    out = []
    for s in sets:
        if 'CB' in s['assy'] and len(s['assy']) > 1:
            cb = dict(s, assy=('CB',), due={'CB': s['due'].get('CB')}, paired=0, cb_own=1)
            cb['due_min'] = cb['due']['CB']
            s = dict(s, assy=tuple(a for a in s['assy'] if a != 'CB'), due={a: d for a, d in s['due'].items() if a != 'CB'})
            s['due_min'] = min([d for d in s['due'].values() if d] or [None], key=lambda x: x or dt.date.max)
            out += [s, cb]
        else:
            out.append(s)
    for i, s in enumerate(out): s['i'] = i
    return out


def pair_tn_tc(sets):
    """D074 (Beda 03-12): the tank (TN) and its top cover (TC) of one unit are cut on the same day. Within one model + SO +
    MO line, a set holding TN without TC and a set holding TC without TN (e.g. weekly plan: TN on one oven day, TC on
    another) are joined into one set, earliest first (balance class, due, set order). The joined set keeps the earlier set's
    due / class: the later assembly is pulled forward. Sets are moved and placed whole, so a pair never splits."""
    key = lambda s: (s['first'], s['due_min'] or dt.date.max, s['i'])
    grp = {}
    for s in sets:
        if ('TN' in s['assy']) != ('TC' in s['assy']):
            g = grp.setdefault((s['model'], s['so'], s['mo']), ([], []))
            g[0 if 'TN' in s['assy'] else 1].append(s)
    gone = set()
    for (tn, tc) in grp.values():
        for a, b in zip(sorted(tn, key=key), sorted(tc, key=key)):
            dst, src, mv = (a, b, 'TC') if key(a) <= key(b) else (b, a, 'TN')
            dst['due'] = dict(dst['due'], **{mv: src['due'][mv]}); dst['assy'] = tuple(x for x in ASSY if x in dst['assy'] or x == mv)
            dst['paired'] = dst.get('paired', 0) + 1
            src['due'] = {x: v for x, v in src['due'].items() if x != mv}; src['assy'] = tuple(x for x in src['assy'] if x != mv)
            for x in (dst, src):
                x['due_min'] = min([d for d in x['due'].values() if d] or [None], key=lambda y: y or dt.date.max)
            if not src['assy']: gone.add(src['i'])
    out = [s for s in sets if s['i'] not in gone]
    for i, s in enumerate(out): s['i'] = i
    return out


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
    def __init__(self, sets, vec, start, weights, cap=None, shortage=None, max_days=200, per_day_units=None, week_end=None,
                 week_priority='backlog_first', method=None):
        """cap = capacity_overrides {date: {assy: units}} (0 = holiday; an omitted assembly uses per_day_units).
        per_day_units = {assy: units} (D074: the ONLY day limit, 30 of each assembly; no sheets / hours limit)."""
        self.S, self.V, self.start, self.max_days = sets, vec, start, max_days
        self.U = per_day_units_of(per_day_units)
        self.SA = [tuple(s['assy']) for s in sets]
        self.firstk = [s.get('first', (1, '')) for s in sets]        # D069: balances placed before everything else
        # D075: fill order key = (backlog class + week, due date); the search order only breaks ties of the same key
        # D075 order: backlog_first (D069 default: class 0 = balances / backlog, oldest first, then the week's own demand) or
        # week_first (sched_params week_priority: the week's own demand first, backlog fills what is left); then due date
        if week_priority not in WEEK_PRIORITY: raise SystemExit(f'week_priority must be one of {WEEK_PRIORITY}, got {week_priority!r}')
        flip = (lambda f: f) if week_priority == 'backlog_first' else (lambda f: (1 - f[0], f[1]))
        self.okey = [(flip(s.get('first', (1, ''))), s['due_min'] or dt.date.max) for s in sets]
        self.week_priority = week_priority
        self.week_end = week_end
        self.W = weights
        self.cap = cap or {}                     # date -> {assy: units} for that day (what-if / holiday)
        self.short = shortage or []              # [(block, available_from_date)]
        self.dates = work_days_from(start, max_days)
        if method is not None and method not in PLAN_METHODS: raise SystemExit(f'plan_method must be one of {PLAN_METHODS}, got {method!r}')
        self.method = method
        # a Problem is not changed after it is made: these keep what the search asks for thousands of times
        self._dues = [tuple(s['due'].values()) for s in sets]; self._loads = [tuple(v.items()) for v in vec]   # for objectives()
        if method:
            self.LF, self.alap_late = self._latest_days(); self.late_set = set(self.alap_late)
            # what the method fill reads at every call, worked out once (the search fills thousands of orders)
            self._ai = [tuple(ASSY.index(a) for a in sa) for sa in self.SA]
            self._am = [sum(1 << k for k in ks) for ks in self._ai]; self._all = (1 << len(ASSY)) - 1      # the same as bit masks
            rank = {c: k for k, c in enumerate(sorted({k[0] for k in self.okey}))}
            self._cls = [rank[k[0]] for k in self.okey]                 # the class of a set, as its place in the class order
            self._tier = [1 if s in self.late_set else 0 if self.is_first(s) else 2 for s in range(len(sets))]   # 0 first class, 1 cannot be on time, 2 the rest
            self._bucket = defaultdict(list)             # day -> the sets whose latest feasible day it is, in tier-1 order
            for s in self.order_as_file():
                if s not in self.late_set: self._bucket[self.LF[s]].append(s)

    def is_first(self, s):
        """the set is in the first class (D069 backlog / balances; the week's own demand with week_first)"""
        return self.okey[s][0][0] == 0

    def day_units(self, d):
        """units per assembly on day d: the date's override, else per_day_units (D074)."""
        o = self.cap.get(self.dates[d]) or {}
        return {a: int(o.get(a, self.U[a])) for a in ASSY}

    def allowed(self, s, d):
        dd = self.dates[d]
        return not any(b in self.V[s] and dd < frm for b, frm in self.short)

    # ------------------------------------------------ D079 plan methods: latest feasible day + guarded fill
    def due_index(self, due):
        """index of the last working day <= due (-1 = before the first plan day); None = no due date."""
        if due is None: return None
        return bisect.bisect_right(self.dates, due) - 1

    def _latest_days(self):
        """-> (LF {set: latest day index}, sets that cannot be on time). The first class (backlog first, D069; the week's own
        demand with week_first) is placed in its order, each set on its earliest day with room (first fit, D089); every other set as LATE as its due day allows
        (latest due first), on the latest day <= its due with capacity for all its assemblies. A set with no due date gets the
        week end (else day 0). A set that fits no day <= its due is late: LF = 0 (cut as early as possible, reported)."""
        n = len(self.S); use = defaultdict(lambda: {a: 0 for a in ASSY}); LF = {}; late = []
        units = [self.day_units(d) for d in range(self.max_days)]
        self._units = [[u[a] for a in ASSY] for u in units]        # kept for the fill
        fits = lambda s, d: self.allowed(s, d) and all(use[d][a] < units[d][a] for a in self.SA[s])
        first = sorted([s for s in range(n) if self.is_first(s)], key=lambda s: (self.okey[s], s))
        for s in first:            # in order, each on the earliest day with room (first fit): an older set is never later
            d = 0                  # because of a newer one, and no room is left for the week's demand to take before them
            while d < self.max_days - 1 and not fits(s, d): d += 1
            LF[s] = d
            for a in self.SA[s]: use[d][a] += 1
        we = self.due_index(self.week_end) if self.week_end else None
        def di(s):
            x = self.due_index(self.S[s]['due_min'])
            return (we if we is not None else 0) if x is None else x
        rest = sorted([s for s in range(n) if s not in LF], key=lambda s: (di(s), self.okey[s], s), reverse=True)
        for s in rest:
            top = min(di(s), self.max_days - 1); d = top
            while d >= 0 and not fits(s, d): d -= 1
            if d < 0: LF[s] = 0; late.append(s); continue
            LF[s] = d
            for a in self.SA[s]: use[d][a] += 1
        return LF, late

    def order_as_file(self):
        """as_file's fixed order: by latest feasible day"""
        return sorted(range(len(self.S)), key=lambda s: (self.LF[s], self.okey[s], s))

    def order_by_model(self, by_assy=False):
        """by_model's fixed order: model by model, models by their earliest due (by_assy: a model's assemblies together,
        a start order of the D113 search)"""
        S = self.S; far = dt.date.max; first_due = {}
        for s in range(len(S)): first_due[S[s]['model']] = min(first_due.get(S[s]['model'], far), S[s]['due_min'] or far)
        return sorted(range(len(S)), key=lambda s: (self.okey[s][0], first_due[S[s]['model']], S[s]['model'],
                                                     tuple(S[s]['assy']) if by_assy else (),
                                                     S[s]['due_min'] or far, S[s]['order'], S[s]['k'], s))

    def method_order(self):
        """the fixed preference order of as_file / by_model (no search)."""
        return self.order_by_model() if self.method == 'by_model' else self.order_as_file()

    def _fill_method(self, order, pack):
        """D079 guarded fill: day d takes first every set whose latest feasible day is d (or earlier) - so no set is later than
        its due when the capacity allows it - then the rest of the first class (backlog, D089: every method, as_file too,
        as early as its first-fit day), then the sets that cannot be on time, then (all methods but as_file) packs the free
        capacity with the other sets in the method's order. Same per-day units limit as fill().
        Tiers of a day: 1 on-time sets whose latest feasible day is reached (their room was kept after the first class),
        2 the rest of the first class (backlog, oldest first: the hard rule, laptop test 03-12 - a set that is late anyway
        never takes the backlog's room), 3 the sets that cannot be on time, as early as possible IN THE METHOD'S ORDER
        (laptop 03-12: they were in due order for every method, so on a week with many late sets as_file and by_model made
        almost the same plan), 4 the packing (pack = False: none, as_file's plan). The tier lists only lose what a day
        took; tests/test_plan_methods.py checks it against the plain version."""
        rem = sorted(order, key=self._cls.__getitem__)          # stable: by class, then the order given
        rank = {s: k for k, s in enumerate(rem)}
        tiers = [], [], []                                      # tiers 2, 3 (in the order given), 4
        for s in rem: tiers[self._tier[s]].append(s)
        if not pack: tiers[2].clear()
        taken = bytearray(b'\1') * len(self.S)                  # a set that is not in the order counts as taken
        for s in rem: taken[s] = 0
        days = [x[1] for x in self._days(0, taken, [], tiers, len(rem), rank)]
        while days and not days[-1]: days.pop()
        return days

    def _days(self, d, taken, carry, tiers, left, rank, masks=None):
        """the days of the guarded fill from day d on, one at a time -> (the day, its sets in the order of rank, the
        on-time sets still waiting, the tier lists and the number of sets left after it). The one loop of the fill and
        of the search (_Trial), which stops reading when its plan meets the remembered one. masks gets, per day, the
        full assemblies before each tier (_day)."""
        while left and d < self.max_days:
            m = None if masks is None else []
            took, carry = self._day(d, taken, carry, tiers, m)
            took.sort(key=rank.__getitem__); left -= len(took)
            if took: tiers = [[s for s in x if not taken[s]] for x in tiers]
            if m is not None: masks.append(m)
            yield d, took, carry, tiers, left
            d += 1
        if left: raise RuntimeError(f'{left} sets could not be placed in {self.max_days} days (shortage / capacity)')

    def _day(self, d, taken, carry, tiers, masks=None):
        """one day of the guarded fill -> the sets it takes (marked in taken), the on-time sets still waiting for room.
        carry = those of the days before; tiers = the lists of tiers 2, 3, 4 (what is left of them). masks gets the
        assemblies that are full (bit k = ASSY[k]) before each tier is read: what the search needs to know from which
        day a moved set can change the plan."""
        U, ai, am, short, every = self._units[d], self._ai, self._am, self.short, self._all
        cnt = [0] * len(U); took, wait, full = [], [], 0
        for k, u in enumerate(U):
            if u <= 0: full |= 1 << k
        for s in carry + [x for x in self._bucket.get(d, ()) if not taken[x]]:          # tier 1
            if am[s] & full or (short and not self.allowed(s, d)): wait.append(s); continue
            for k in ai[s]:
                cnt[k] += 1
                if cnt[k] >= U[k]: full |= 1 << k
            taken[s] = 1; took.append(s)
        for tier in tiers:               # an on-time set whose latest day has come was tried above: it cannot fit now either
            if masks is not None: masks.append(full)
            for s in tier:
                if full == every: break
                if taken[s] or am[s] & full or (short and not self.allowed(s, d)): continue
                for k in ai[s]:
                    cnt[k] += 1
                    if cnt[k] >= U[k]: full |= 1 << k
                taken[s] = 1; took.append(s)
        return took, wait

    def day_cost(self, d, ss):
        """what the sets ss cut on day d add to objectives(): (delivery, sets, sheets)"""
        date = self.dates[d]; dl = 0.0; load = defaultdict(float); dues, loads = self._dues, self._loads
        for s in ss:
            for due in dues[s]:
                L = late_days(due, date); dl += L + 0.1 * L * L
            for b, x in loads[s]: load[b] += x
        return dl, float((d + 1) * len(ss)), sum(ceil2(x) - x + BLOCK_W for x in load.values() if x > 0.004)

    def fill(self, order):
        """D074 / D074: each day takes the sets in priority order while every assembly of the set stays <= its day units
        (30 of each of CF / TC / TN / CB); a set that would pass one waits for the next day and the sets behind it fill the
        day; a TN + TC pair counts on both, so pairs per day <= min(TN, TC). The day closes when every assembly is at its
        units or has nothing left. Weekly-plan balances (D069) go first, oldest week first. No sheets or hours limit."""
        if self.method: return self._fill_method(order, self.method != 'as_file')       # D079 plan methods
        rem = sorted(order, key=lambda s: self.okey[s])          # D075: backlog oldest first, then due date (stable)
        SA, left = self.SA, {a: 0 for a in ASSY}
        for s in rem:
            for a in SA[s]: left[a] += 1
        days, d = [], 0
        while rem and d < self.max_days:
            U = self.day_units(d); cnt = {a: 0 for a in ASSY}; cur, keep = [], []
            for i, s in enumerate(rem):
                if all(cnt[a] >= U[a] or left[a] == 0 for a in ASSY): keep.extend(rem[i:]); break
                if not self.allowed(s, d) or any(cnt[a] >= U[a] for a in SA[s]): keep.append(s); continue
                cur.append(s)
                for a in SA[s]: cnt[a] += 1; left[a] -= 1
            rem = keep; days.append(cur); d += 1
        while days and not days[-1]: days.pop()
        if rem: raise RuntimeError(f'{len(rem)} sets could not be placed in {self.max_days} days (shortage / capacity)')
        return days


    def objectives(self, days):
        dl = st = sh = 0.0; dues, loads = self._dues, self._loads
        for d, ss in enumerate(days):
            date = self.dates[d]; load = defaultdict(float); st += (d + 1) * len(ss)
            for s in ss:
                for due in dues[s]:
                    L = late_days(due, date); dl += L + 0.1 * L * L
                for b, x in loads[s]: load[b] += x
            sh += sum(ceil2(x) - x + BLOCK_W for x in load.values() if x > 0.004)
        return dl, st, sh

    def score(self, order, ref):
        o = self.objectives(self.fill(order))
        return _weighted(self.W, o, ref), o


def _weighted(W, o, ref):
    """the weighted score of objectives o against the reference plan's"""
    return sum(w * x / r for w, x, r in zip(W, o, ref))


def _pmap(fn, workers, *cols):
    """fn over the columns, every call in its own process (Beda: use the PC's cores; workers = 1: in this one), results in
    the order given -> the same whatever the number of processes"""
    if workers == 1: return list(map(fn, *cols))
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=min(workers or os.cpu_count() or 1, len(cols[0]))) as ex:
        return list(ex.map(fn, *cols))


def _kind(x):
    """sets of one order line with the same assemblies and dues are the same set to the plan"""
    return x['order'], x['assy'], tuple(sorted(x['due'].items(), key=str))


def _chunks(order, S):
    """consecutive identical sets (same order, assemblies, due) moved together, up to CHUNK."""
    out, cur = [], []
    for s in order:
        if cur and (len(cur) >= CHUNK or _kind(S[s]) != _kind(S[cur[-1]])):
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
            # big plans (D069, > BIG chunks, e.g. a weekly plan with balances): a chunk moves at most WINDOW chunks earlier
            # or later per move (still deterministic); smaller plans (W48 / pLAN 1: 52 chunks) search every position as before
            js = range(len(ch)) if len(ch) <= BIG else range(max(0, i - WINDOW), min(len(ch), i + WINDOW + 2))
            for j in js:
                if j == i or j == i + 1: continue
                c2 = ch[:i] + ch[i + 1:]; jj = j if j < i else j - 1
                c2 = c2[:jj] + [ch[i]] + c2[jj:]
                sc, oo = P.score(flat(c2), ref); evals += 1
                if sc < cur - 1e-9:
                    ch, cur, o, improved = c2, sc, oo, True
                    break
            i += 1
    return dict(name=name, score=cur, order=flat(ch), obj=o, passes=passes, evals=evals)


def optimise(P, log=print, workers=None, max_evals=MAX_EVALS):
    """-> the plan: days, objectives, score, the seed it came from. Every seed searched in its own process; best score
    wins, ties -> seed order. max_evals: the D113 work budget of one search (complete_sets / least_scrap)."""
    sd = seeds(P)
    r0 = P.objectives(P.fill(sd['due date']))
    ref = (max(r0[0], 1.0), max(r0[1], 1.0), max(r0[2], 1e-6))      # reference plan = due-date order
    if P.method in ('as_file', 'by_model'):        # D079: a fixed order, no search (the method IS the order)
        days = P.fill(P.method_order()); o = P.objectives(days); sc = _weighted(P.W, o, ref)
        log(f"  method {P.method}: score {sc:.4f}  delivery {o[0]:.1f}  sets {o[1]:.0f}  sheets {o[2]:.2f}")
        return dict(score=sc, obj=o, seed=P.method, ref=ref, days=days)
    if P.method: return _optimise_method(P, ref, log, workers, max_evals)        # D113: complete_sets / least_scrap
    names = list(sd)
    res = _pmap(_search, workers, [P] * len(names), names, [sd[n] for n in names], [ref] * len(names))
    best = None
    for r in res:
        o = r['obj']
        log(f"  seed {r['name']:17s} score {r['score']:.4f}  delivery {o[0]:.1f}  sets {o[1]:.0f}  sheets {o[2]:.2f}  ({r['passes']} passes, {r['evals']} plans tried)")
        if best is None or r['score'] < best['score'] - 1e-9: best = r
    return dict(score=best['score'], obj=best['obj'], seed=best['name'], ref=ref, days=P.fill(best['order']))


# ---------------------------------------------------------------- D113: the search of complete_sets / least_scrap
def method_seeds(P):
    """start orders of the method search: the four seeds + the two that keep a model together (by_model's own order, and
    the same with a model's assemblies together): a model's sets share sheets, the best starts for least scrap."""
    return dict(seeds(P), **{'by model': P.order_by_model(), 'model, assembly': P.order_by_model(by_assy=True)})


def _segments(P, order):
    """what the method fill reads from an order: the first class always lands on its first-fit day (D089) and the fill
    sorts by class before the order, so a plan depends only on the order INSIDE each (cannot be on time or can, class)
    group of the other sets. -> the first class in its own order, the chunks of every group (groups in fill order)."""
    seg = defaultdict(list)
    for s in order:
        if not P.is_first(s): seg[(s not in P.late_set, P.okey[s][0])].append(s)
    return sorted((s for s in order if P.is_first(s)), key=lambda s: (P.okey[s], s)), [_chunks(seg[k], P.S) for k in sorted(seg)]


class _Trial:
    """the plan of the search's current order, remembered day by day, so that the plan of that order with ONE chunk moved
    is worked out only from the first day the move can change to the day the two plans are the same again (a weekly
    plan: 2 to 4 days out of 13). Same days as Problem._fill_method and, to the last digits, the same score as
    objectives(): a day's sets are added up in the order of _fill_method's day (the sheets measure rounds a day's load,
    and a load at k.005 sheets rounds either way with the order it was added in). tests/test_plan_methods.py checks
    both. The order (first + late + rest) holds every set of P.S; late and rest are in class order (_segments)."""

    def __init__(self, P, W, ref, first):
        self.P, self.W, self.ref, self.first = P, W, ref, first
        self.costs = {}                                           # (day, its sets in order) -> day_cost: most moves bring days seen before

    def day_cost(self, d, took):
        k = d, tuple(took); c = self.costs.get(k)
        if c is None: c = self.costs[k] = self.P.day_cost(d, took)
        return c

    def base(self, late, rest):
        """the whole plan of the order (its tier 3 and tier 4 lists) -> its weighted score"""
        P = self.P; n = len(P.S); taken = bytearray(n); state = bytes(taken), [], [self.first, late, rest], n
        self.rank = [0] * n                                       # the place of each set in a day of _fill_method
        for k, s in enumerate(sorted(self.first + late + rest, key=P._cls.__getitem__)): self.rank[s] = k
        self.places = [None, sorted(map(self.rank.__getitem__, late)), sorted(map(self.rank.__getitem__, rest))]
        self.at, self.masks, self.cost, self.day_of = [], [], [], [0] * n       # per day: the state before it, the full
        for d, took, *after in P._days(0, taken, *state[1:], self.rank, self.masks):    # assemblies, its cost; the day of each set
            for s in took: self.day_of[s] = d
            self.at.append(state); self.cost.append(self.day_cost(d, took)); state = (bytes(taken), *after)
        self.upto = [(0.0, 0.0, 0.0)]                             # cost of the days before day d / from day d on
        for c in self.cost: self.upto.append(tuple(x + y for x, y in zip(self.upto[-1], c)))
        self.after = [(0.0, 0.0, 0.0)]
        for c in reversed(self.cost): self.after.append(tuple(x + y for x, y in zip(self.after[-1], c)))
        self.after.reverse()
        return _weighted(self.W, self.upto[-1], self.ref)

    def moved(self, sets, chunk, later, trace=None):
        """the weighted score of the order with chunk moved inside its tier (sets = the tier's new list). The days
        before the chunk's first day stay as they are when it moved later (it did not fit there and finds less room
        now); when it moved earlier, also the days on which one of its assemblies was full before its tier was read.
        From then on day by day, until the chunk is cut and the same sets are left as in the remembered plan: the rest
        of that plan follows unchanged. trace (the test) gets the first day worked out, the days worked out and
        whether the remembered plan was met again."""
        P = self.P; tier = P._tier[chunk[0]]; d = first = min(self.day_of[s] for s in chunk)
        if not later:
            m = P._am[chunk[0]]
            d = next((e for e in range(first) if not m & self.masks[e][tier]), first)
        rank = self.rank[:]                                       # the tier's places, taken in its new order
        for k, s in zip(self.places[tier], sets): rank[s] = k
        taken, carry, tiers, left = self.at[d]
        taken = bytearray(taken); tiers = list(tiers); tiers[tier] = [s for s in sets if not taken[s]]
        tot = list(self.upto[d]); d0, days, met = d, [], False
        for d, took, carry, _, _ in P._days(d, taken, carry, tiers, left, rank):
            days.append(took)
            for k, x in enumerate(self.day_cost(d, took)): tot[k] += x
            if d + 1 < len(self.at) and taken == self.at[d + 1][0] and carry == self.at[d + 1][1] and all(taken[s] for s in chunk):
                for k, x in enumerate(self.after[d + 1]): tot[k] += x
                met = True; break
        if trace is not None: trace[:] = d0, days, met
        return _weighted(self.W, tot, self.ref)


def _search_method(P, name, order, ref, preset, max_evals):
    """first-improvement insert moves of chunks inside their own group (a move across groups cannot change the plan), at
    most WINDOW places away, in a fixed order, until no move helps or max_evals plans were tried (a work budget, no
    clock) -> deterministic, the same on every machine. An order that only swaps equal sets (one order line, the same
    latest day) is a plan already tried: not filled again, not counted."""
    fixed, segs = _segments(P, order); tier = [P._tier[g[0][0]] for g in segs]                  # tier 3 / tier 4 groups
    ids = {}; kind = [ids.setdefault((_kind(x), P.LF[s]), len(ids)) for s, x in enumerate(P.S)]   # equal sets: same line AND latest day
    sets = lambda t: [s for g, x in zip(segs, tier) if x == t for c in g for s in c]
    sig = {id(c): struct.pack(f'{len(c)}I', *(kind[s] for s in c)) for g in segs for c in g}        # a chunk's kinds, packed once
    look = lambda: hashlib.blake2b(b''.join(sig[id(c)] for g in segs for c in g), digest_size=16).digest()
    plan = _Trial(P, PRESETS[preset], ref, fixed)
    cur, evals, improved, seen = plan.base(sets(1), sets(2)), 1, True, {look()}
    while improved and evals < max_evals:
        improved = False
        for g, t in zip(segs, tier):
            for i in range(len(g)):
                c = g.pop(i); moved = False
                for j in range(max(0, i - WINDOW), min(len(g), i + WINDOW) + 1):
                    if j == i: continue
                    if evals >= max_evals: break
                    g.insert(j, c); k = look()
                    if k not in seen:
                        seen.add(k); evals += 1
                        if plan.moved(sets(t), c, j > i) < cur - 1e-9:
                            cur, improved, moved = plan.base(sets(1), sets(2)), True, True; break
                    g.pop(j)
                if not moved: g.insert(i, c)
    return dict(name=f'{name} / {preset}', order=fixed + sets(1) + sets(2), evals=evals)


def _optimise_method(P, ref, log, workers, max_evals):
    """complete_sets / least_scrap (D113). ONE pool of plans for both methods: as_file's plan, every start order (by_model's
    plan is one of them) and what the search makes of every start under both weightings (sets, sheets), each search in
    its own process. The method takes the plan that is best on ITS OWN measure (sets / sheets; ties -> its weighted
    score, then the pool order). So it wins or ties on that measure against the other three methods by construction,
    not by the luck of a search, and both methods cost the same time."""
    sd = method_seeds(P); seen = set(); tasks = []; presets = sorted(set(METHOD_WEIGHTS.values()))
    for n, o in sd.items():                        # two starts the fill reads the same way are searched once
        key = repr(_segments(P, o)[1])
        if key not in seen: seen.add(key); tasks += [(P, n, o, ref, pre, max_evals) for pre in presets]
    res = _pmap(_search_method, workers, *zip(*tasks))
    pool = [dict(name='as file', order=P.order_as_file(), pack=False)] + [dict(name=n, order=o) for n, o in sd.items()] + res
    own = ('delivery', 'sets', 'sheets').index(METHOD_WEIGHTS[P.method])
    for c in pool:
        c['days'] = P._fill_method(c['order'], c.get('pack', True)); o = c['obj'] = P.objectives(c['days'])
        c['score'] = _weighted(P.W, o, ref)
        log(f"  {c['name']:26s} score {c['score']:.4f}  delivery {o[0]:.1f}  sets {o[1]:.0f}  sheets {o[2]:.2f}" +
            (f"  ({c['evals']} plans tried)" if 'evals' in c else ''))
    best = min(pool, key=lambda c: (round(c['obj'][own], 6), round(c['score'], 9)))     # min is stable: ties -> the pool order
    return dict(score=best['score'], obj=best['obj'], seed=best['name'], ref=ref, days=best['days'])

# ---------------------------------------------------------------- report
def complete_units(S, days, mo_of=lambda m, s: '-'):
    """Complete units per day and line (audit 03-12): a unit of a model + SO + MO line is complete on the day its LAST
    required assembly is cut. Unit k of a line needs every assembly with >= k units on that line (make_demand.py rule),
    whatever sets the search split it into (CB own days, TN + TC pairs). -> {day index: {(model, so, mo): units}}."""
    line = lambda x: (x['model'], x['so'], x.get('mo') or mo_of(x['model'], x['so']))
    need = defaultdict(lambda: defaultdict(int))
    for x in S:
        for a in x['assy']: need[line(x)][a] += 1
    cum = defaultdict(lambda: defaultdict(int)); done = defaultdict(int); out = {}
    for d, ss in enumerate(days):
        touched = set()
        for s in ss:
            x = S[s]; touched.add(line(x))
            for a in x['assy']: cum[line(x)][a] += 1
        for ln in touched:
            n = need[ln]; c = cum[ln]
            k = 0
            while k < max(n.values()) and all(c[a] >= k + 1 for a in n if n[a] >= k + 1): k += 1
            if k > done[ln]:
                out.setdefault(d, {})[ln] = k - done[ln]; done[ln] = k
    return out


def report(P, days, orders, obj, mo_of):
    S, V = P.S, P.V
    per_day, sched, sets_plan, late_rows = [], {}, [], []
    comp = complete_units(S, days, mo_of)
    for d, ss in enumerate(days):
        date = P.dates[d]; k = label(date); load = defaultdict(float); late_u = 0
        units = defaultdict(int); nsets = defaultdict(int)
        for (m, _so, _mo), n in comp.get(d, {}).items(): nsets[m] += n      # complete units of the day, per model
        for s in ss:
            x = S[s]
            for a in x['assy']:
                units[(x['model'], x['so'], x.get('mo') or mo_of(x['model'], x['so']), a)] += 1
                L = late_days(x['due'][a], date)
                if L: late_u += 1; late_rows.append(dict(day=k, model=x['model'], so=x['so'], assy=a, set_k=x['k'], due=str(x['due'][a]), late_days=L))
            for b, v in V[s].items(): load[b] += v
        sched[k] = [dict(model=m, so=so, mo=mo, assy=a, units=n) for (m, so, mo, a), n in units.items()]
        sets_plan += [dict(model=m, day=k, sets=n) for m, n in nsets.items()]
        ua = {a: sum(1 for s in ss if a in S[s]['assy']) for a in ASSY}
        per_day.append(dict(day=k, date=str(date), sets=len(ss), units=ua, complete_sets=sum(comp.get(d, {}).values()),
                            issued=sum(ceil2(x) for x in load.values() if x > 0.004),
                            net=round(sum(load.values()), 2), blocks=sum(1 for x in load.values() if x > 0.004),
                            waste=round(sum(ceil2(x) - x for x in load.values() if x > 0.004), 2), late_units=late_u,
                            capacity=P.day_units(d)))
    due_units = sum(1 for s in S for d in s['due'].values() if d)
    late_units = len(late_rows)
    k = dict(days=len(days), sets=len(S), issued=sum(x['issued'] for x in per_day), net=round(sum(x['net'] for x in per_day), 2),
             waste=round(sum(x['waste'] for x in per_day), 2), blocks=sum(x['blocks'] for x in per_day),
             late_units=late_units, late_unit_days=sum(r['late_days'] for r in late_rows),
             max_late_days=max([r['late_days'] for r in late_rows] or [0]), units_with_due=due_units,
             units_without_due=sum(1 for s in S for d in s['due'].values() if not d),
             avg_set_day=round(sum((d + 1) * len(ss) for d, ss in enumerate(days)) / max(1, len(S)), 2),
             obj_delivery=round(obj[0], 2), obj_sets=round(obj[1], 2), obj_sheets=round(obj[2], 2),
             week_priority=P.week_priority, plan_method=P.method or 'legacy (D075)',
             due_infeasible_sets=len(getattr(P, 'alap_late', []) or []), per_day_units=P.U, capacity_overrides={str(k): v for k, v in sorted(P.cap.items())}, tn_tc_joined=sum(s.get('paired', 0) for s in S))
    k.update(week_report(P, days))
    ov = defaultdict(int)
    if P.week_end:
        for d, ss in enumerate(days):
            if P.dates[d] <= P.week_end: continue
            for s in ss:
                x = S[s]
                for a in x['assy']:
                    ov[(x['model'], x['so'], x.get('mo') or mo_of(x['model'], x['so']), a,
                        'backlog' if x.get('first', (1, ''))[0] == 0 else 'this week')] += 1
    overflow = [dict(model=m, so=so, mo=mo, assy=a, demand=c, units=n) for (m, so, mo, a, c), n in sorted(ov.items())]
    k['overflow_units'] = {a: sum(r['units'] for r in overflow if r['assy'] == a) for a in ASSY}
    return dict(kpis=k, per_day=per_day, sched=sched, sets_plan=sets_plan, late=late_rows, overflow=overflow)


def hard_checks(P, days):
    """D079 hard rules on the final days (every method): units of each assembly per day <= the day's units; a TN + TC pair
    is one set (placed whole, pair_tn_tc), so it is never split; with a plan method no set is later than its latest feasible
    day (= on time unless the capacity before its due is short, then counted in due_infeasible_sets)."""
    for d, ss in enumerate(days):
        U = P.day_units(d)
        for a in ASSY:
            n = sum(1 for s in ss if a in P.SA[s])
            if n > U[a]: raise AssertionError(f'day {d}: {a} {n} units > limit {U[a]}')
    if P.method:
        late = [s for d, ss in enumerate(days) for s in ss if d > P.LF[s] and s not in P.alap_late]
        if late: raise AssertionError(f'{len(late)} sets after their latest feasible day ({P.method})')


def week_report(P, days):
    """D075: the week's capacity (working days start..week_end x day units) against what was planned."""
    if not P.week_end: return dict(week_end=None)
    wd = [d for d in range(len(P.dates)) if P.dates[d] <= P.week_end]
    cap = {a: sum(P.day_units(d)[a] for d in wd) for a in ASSY}
    last = P.dates[len(days) - 1] if days else None
    return dict(week_end=str(P.week_end), week_working_days=len(wd), week_capacity=cap, last_day=str(last) if last else None,
                fits_in_week=bool(last is None or last <= P.week_end))


def solve(orders, need, rate, start, weights, priority_first=(), cap=None, shortage=None, mo_of=lambda m, s: '-', log=print,
          lead_days=LEAD_DAYS, per_day_units=None, workers=None, week_end=None, week_priority='backlog_first', cb_own=True,
          plan_method=None, manual_days=None):
    if plan_method == 'manual':          # D122: Beda's own layout, checked and reported like a method's plan (manual.py)
        import manual
        return manual.solve_manual(orders, need, rate, start, weights, priority_first, cap, shortage, mo_of, log, lead_days,
                                   per_day_units, week_end, week_priority, cb_own, manual_days)
    sets = make_sets(orders, need, priority_first, lead_days, cb_own)
    vec = set_vectors(sets, rate)
    P = Problem(sets, vec, start, weights, cap, shortage, per_day_units=per_day_units, week_end=week_end, week_priority=week_priority,
                method=plan_method)
    res = optimise(P, log, workers)
    days = res['days']
    hard_checks(P, days)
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
    if P.get('weekly_plan_file'):       # D068: Beda's weekly plan workbook = demand + due dates (orders carry their MO)
        import csv, weekly_plan
        cl = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
        with open(os.path.join(cl, '10_TX_Library', 'tx_models.csv'), encoding='utf-8-sig') as f:
            lib = {r['model_id'] for r in csv.DictReader(f)}
        wp = weekly_plan.read_weekly_plan(os.path.join(here, P['weekly_plan_file']), lib, int(P.get('lead_days', LEAD_DAYS)),
                                          P.get('weekly_sheet'))
        orders = wp.pop('orders')
        # an assembly with a cut part whose quantity is missing in the library cannot be built (plan.py stops): left out, listed
        import pandas as pd
        LP = pd.read_pickle(os.path.join((os.environ.get('ATC_ENGINE') or os.path.join(cl, '99_Scripts', 'tx')), 'plan_build', 'P.pkl'))
        LP = LP[LP.qty_per_unit.isna() & (LP.in_cut_set.astype(str) == 'Yes')]
        bad = {(r.model, r.set_group): r.part for r in LP.itertuples()}
        wp['blocked'] = []
        for o in orders:
            for a in [a for a in o['open'] if (o['model'], a) in bad]:
                wp['blocked'].append(dict(model=o['model'], so=o['so'], mo=o['mo'], row=o['row'], assy=a, units=o['open'].pop(a),
                                          reason=f'part qty missing in tx_cut_parts: {bad[(o["model"], a)]}'))
        orders = [o for o in orders if o['open']]
        P['_weekly_plan'] = wp         # undated rows / models not in the library / warnings -> schedule_report.json
    else:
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
    json.dump({'RATES': [dict(model=o['model'], so=o['so'], mo=o.get('mo') or mo_of(o['model'], o['so']), assy=a, units=n)
                         for o in orders for a, n in o['open'].items()]},
              open(os.path.join(runplan, 'sched.json'), 'w', newline='\n'), indent=1)


def read_rates(runplan):
    import pandas as pd
    LR = pd.read_pickle(os.path.join(runplan, 'L.pkl'))
    LR = LR.assign(blk=LR.mat.fillna('MS HR') + '|' + LR.thk.astype(str) + '|' + LR['size'])
    return rates_of(LR)


def rates_of(LR):
    """sheets per unit per (model, assy) and block = the block's sheets / the units of its order lines, each line counted
    once (audit 03-12: dividing by the largest single order inflated the rate when a model sat on several MO / SO lines,
    e.g. 2 orders x 10 units at 2.5 sheets each gave 0.50 instead of 0.25 sheet per unit)."""
    line = [c for c in ('day', 'so', 'mo') if c in LR.columns]
    sheets = LR.groupby(['model', 'assy', 'blk']).sheets.sum()
    units = LR.groupby(['model', 'assy', 'blk'] + line).units.max().groupby(level=[0, 1, 2]).sum()
    rate = defaultdict(dict)
    for (m, a, b), x in sheets.items():
        u = float(units.get((m, a, b), 0) or 0)
        if u > 0: rate[(m, a)][b] = float(x) / u
    return dict(rate)


def per_day_units_of(x):
    """D074 contract: per_day_units = {"default": 30, "CF": 30, "TC": 30, "TN": 30, "CB": 30} (a missing assembly uses
    default; a plain number = every assembly) -> {assy: units}."""
    if x is None or x == '': x = {}
    if not isinstance(x, dict): x = {'default': x}
    dflt = int(x.get('default', PER_DAY_UNITS))
    return {a: int(x.get(a, dflt)) for a in ASSY}


def scenario_args(P):
    """-> (capacity_overrides {date: {assy: units}}, shortage). sched_params capacity_overrides = [{"date": "YYYY-MM-DD",
    "units": {"CF": n, ...}}] (0 = holiday; an omitted assembly uses per_day_units). Old what-if scenario.capacity
    {date, factor} = per_day_units x factor; a {date, sheets} entry has no basis any more (D074) and stops the run."""
    U = per_day_units_of(P.get('per_day_units')); cap = {}
    for c in (P.get('scenario') or {}).get('capacity', []):
        if c.get('sheets') not in (None, ''): raise SystemExit('capacity in sheets per day was removed (D074): give units per assembly in capacity_overrides')
        if c.get('units') is not None:       # the What-if screen: units per assembly of that day (0 = no cutting)
            cap[dt.date.fromisoformat(c['date'])] = _units_row(c['units'], c.get('date'))
        elif c.get('factor') is not None:
            cap[dt.date.fromisoformat(c['date'])] = {a: int(round(U[a] * float(c['factor']))) for a in ASSY}
        else:
            raise SystemExit(f"what-if capacity {c.get('date')}: give units per assembly (or a factor)")
    for c in P.get('capacity_overrides') or []:
        cap[dt.date.fromisoformat(c['date'])] = _units_row(c.get('units') or {}, c.get('date'))
    short = [(f"{s['material']}|{float(s['thk'])}|{s['size']}", dt.date.fromisoformat(s['until'])) for s in (P.get('scenario') or {}).get('shortage', [])]
    return cap, short


def _units_row(u, date):
    """{assy: units} of one date: known assemblies only, whole numbers >= 0 (an omitted assembly uses per_day_units)."""
    bad = [k for k in u if k not in ASSY]
    if bad: raise SystemExit(f'capacity {date}: unknown assembly {bad} (use {ASSY})')
    out = {}
    for a in ASSY:
        if a not in u or u[a] in (None, ''): continue
        x = float(u[a])
        if x < 0 or not x.is_integer(): raise SystemExit(f'capacity {date} {a}: a whole number of units >= 0, got {u[a]!r}')
        out[a] = int(x)
    return out


def capacity_of(P):
    """D074: the day limit for solve(): per_day_units (dict per assembly). D075: week_end = sched_params week_end, else the
    weekly plan's last oven day (load_inputs must have run), else None (no week check)."""
    return dict(per_day_units=per_day_units_of(P.get('per_day_units')), week_end=week_end_of(P),
                week_priority=P.get('week_priority') or 'backlog_first', cb_own=bool(P.get('cb_own_days', True)),
                plan_method=P.get('plan_method') or None,
                **({'manual_days': P.get('manual_days') or {}} if P.get('plan_method') == 'manual' else {}))   # D122


def week_end_of(P):
    w = P.get('week_end') or max((P.get('_weekly_plan') or {}).get('oven_days') or [''])
    return dt.date.fromisoformat(str(w)) if w else None


def weights_of(P):
    w = METHOD_WEIGHTS.get(P.get('plan_method')) or P.get('weights') or 'balanced'      # D079: the method sets the preset
    return tuple(PRESETS[w]) if isinstance(w, str) else tuple(float(x) for x in w)
