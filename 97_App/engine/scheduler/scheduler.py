# The cutting scheduler (Beda 02-12 11:35 + 11:54 approval; see ADR 0012 in docs/adr/; ADR 0073: one way to plan).
# The planner decides by itself which complete sets are cut on which day (the plan method, below). A plan is measured on
# three figures, reported with it; nothing is chosen by them:
#   delivery  - cut due date = Plan Tracker FAB need date - 1 day; lateness in working days (L + 0.1 L^2 per assembly
#               unit, so the most overdue weigh most)
#   sets      - complete sets as early as possible (sum of the completion day of every set)
#   sheets    - sheet use: empty part of the last sheet of every material + thk + sheet size block per day
#               (ceil(net) - net) + 0.5 per block (one more program), the cost make_demand.py used (Beda 02-12 10:00)
# score = sum(measure / measure of the reference plan), the three at equal weight (reference = due-date order).
# Day capacity (D074, Beda 03-12 07:53): the ONLY limit is 30 units of EACH assembly per day (per_day_units, per assembly;
# capacity_overrides per date, 0 = holiday). No sheets-per-day or Bodor-hours limit until Beda adds machine parameters
# (sheet use stays a measure of the score, hours stay information). What-if: urgent orders, units per date, material shortage (block
# not available before a date), a laser down (laser_down.py, ADR 0056: a plate no laser up cuts waits for another day). An urgent
# order is cut on its day before every other one, the overdue too (D253); keep_plan.py changes a plan that runs as little as it can.
# Horizon (D075, Beda 03-12 08:05): ONE WEEK. Order = backlog first (oldest plan / week first, D069), then due date; due
# dates set the ORDER only, never the day. Days are
# packed full from the first day (30 of each assembly). What does not fit by the week's last working day (week_end) is
# reported as overflow (MO, assembly, units), not spread silently. Calendar: Friday off (is_off); holidays = capacity_overrides.
# sched_params week_priority = backlog_first (default) | week_first (the week's own demand first, backlog fills the rest).
# CB (cable box) is its own set (cb_own_days, default true, coordinator 03-12): it fills free CB capacity up to 30/day on
# any day in the same order as its unit; CF / TC / TN of a unit stay one set, TN + TC paired.
# A set = one unit of an order whose open assemblies are cut together (make_demand.py rule: set k needs every assembly
# with open units >= k). Deterministic: a fixed order, no search -> same inputs, same plan.
import bisect, datetime as dt, functools, json, math, os
from collections import defaultdict
from tracker_due import read_tracker, unit_dues, LEAD_DAYS
import fit_nesting as FN

ASSY = ['CF', 'TC', 'TN', 'CB']
WEEK_PRIORITY = ('backlog_first', 'week_first')         # D075 sched_params week_priority (default backlog_first, D069)
BLOCK_W = 0.5
PER_DAY_UNITS = 30         # D074: units of EACH assembly per day (complete sets, D025); the only day limit
WEIGHTS = (1, 1, 1)        # the score: its three measures at equal weight (ADR 0073: reported, nothing is chosen by it)
# The plan method (D079, sched_params plan_method; ADR 0073, Beda 12-12: one way to plan, As file / Complete sets / Least
# scrap and the scheduler with no method were removed). Hard rules: at most per_day_units of each assembly per day, no set
# later than its cut due date when the capacity allows it (deadline guard below), TN + TC of one line on the same day
# (pair_tn_tc, AR with TC, MB with TN through the plan groups), one-week horizon (week_end, overflow reported), backlog
# first (oldest first).
#   by_model      = batch by model across the week: the days are packed full, the sets of one model together, models in
#                   the order of their earliest due date
PLAN_METHODS = ('by_model',)
DEFAULT_METHOD = 'by_model'
# ADR 0067 (Beda 12-12, #516): plan_method = fit_nesting is by_model's plan and then one step, fit_nesting.fit_days: the
# days by sheets a day, whole later BoMs brought forward onto a light day. Its own name, not in PLAN_METHODS: the manual
# session and verify_plan read that list, and a fit_nesting day may hold more than the day's units.
FIT = FN.NAME
# D190 (Beda 04-12): plan_method = manual takes Beda's own layout (sched_params manual_days) instead of a method; manual.py
MANUAL = 'manual'
ALL_METHODS = PLAN_METHODS + (FIT, MANUAL)       # every name solve() takes (ADR 0073); the app's list is held equal to it


def is_off(d): return d.weekday() == 4          # Friday off (Sat-Thu week)


def work_days_from(start, n):
    out, d = [], start
    while len(out) < n:
        if not is_off(d): out.append(d)
        d += dt.timedelta(days=1)
    return out


@functools.lru_cache(maxsize=None)          # the fill and the reports ask for the same pairs many times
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
        m = str(r['Bom']).strip(); so = FN.so_fixed(so_fix, m, str(r['SO']).strip())
        op = {a: int(r[a]) for a in ASSY if a in D.columns and r[a] == r[a] and r[a] is not None and r[a] > 0}
        if op: out.append(dict(model=m, so=so, open=op, due_given=None, src='demand', row=i + 2))
    return out


def mo_lookup(old_sched):
    def mo_of(m, so):
        c = {u['mo'] for v in old_sched.values() for u in v if u['model'] == m and so in str(u['so']).split('\n')}
        return sorted(c, key=len)[-1] if c else '-'
    return mo_of


def make_sets(orders, need, priority_first=(), lead=LEAD_DAYS, cb_own=True, marks=None, urgent=None):
    """Sets of every order; due per assembly unit from the tracker (or the urgent order's own date). cb_own (D075 b,
    03-12): the cable box (CB) of a unit is its own set, so CB fills free CB capacity (up to 30/day) on any day, in the same
    order (class, due) as its unit; CF / TC / TN stay one set, TN + TC paired (D074). marks (ADR 0069, a fit_nesting
    plan's own inputs, fit_nesting.picks) = (first {order line: place}, due {order line: cutting due}): a set of a line
    in `first` carries its place (pick: its own class before the backlog, Problem.okey), a line in `due` takes that
    cutting due in place of its own: on every unit, and as its date among the backlog when it is a balance.
    urgent = {order line: the day asked} (D253): its sets go on that day before every other (Problem._latest_days)."""
    sets, used = [], defaultdict(int)
    pick, typed = marks or ({}, {}); urgent = urgent or {}
    for oi, o in enumerate(orders):
        dues = {}; ln = FN.line_key(o)
        for a, n in o['open'].items():
            if o['due_given']:
                dues[a] = [o['due_given']] * n
            else:   # tracker need of (model, assy) is shared by the orders of that model in file order
                allv = unit_dues(need, o['model'], a, used[(o['model'], a)] + n, lead)
                dues[a] = allv[used[(o['model'], a)]:]; used[(o['model'], a)] += n
            if ln in typed: dues[a] = [typed[ln]] * n            # ADR 0069: the oven day typed for this plan
        for k in range(1, max(o['open'].values()) + 1):
            asy = tuple(a for a in ASSY if o['open'].get(a, 0) >= k)
            due = {a: dues[a][k - 1] for a in asy}
            sets.append(dict(i=len(sets), order=oi, model=o['model'], so=o['so'], mo=o.get('mo'), k=k, assy=asy, due=due,
                             due_min=min([d for d in due.values() if d] or [None], key=lambda x: x or dt.date.max),
                             prio=(list(priority_first).index(o['model']) if o['model'] in priority_first else len(priority_first)),
                             pick=pick.get(ln),                    # ADR 0069: an order first (None = not picked)
                             urgent=urgent.get(plain_line(ln)),    # D253: the day a person asked an urgent order for
                             # D069 (Beda: balances from earlier weeks first, oldest first): class 0 = weekly-plan balance
                             # or backlog of an older plan (D076, app backlog_in.csv); a week row already past due is
                             # NOT backlog (D170): it stays a late set, in the method's order (D161)
                             first=(0, str(typed.get(ln) or o['due_given'])) if str(o.get('kind', '')).startswith(('balance', 'backlog')) else (1, '')))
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
    def __init__(self, sets, vec, start, cap=None, shortage=None, max_days=200, per_day_units=None, week_end=None,
                 week_priority='backlog_first', method=None, laser=None):
        """method = the plan method that fills the days (PLAN_METHODS); None = the days are given (a manual layout,
        manual.py): the limits, the measures and the report are read from it, nothing is filled.
        cap = capacity_overrides {date: {assy: units}} (0 = holiday; an omitted assembly uses per_day_units).
        per_day_units = {assy: units} (D074: the ONLY day limit, 30 of each assembly; no sheets / hours limit).
        laser = laser_down.LaserDown (ADR 0056): a set with a laser plate of a thickness closed on a date is not cut then."""
        self.S, self.V, self.start, self.max_days = sets, vec, start, max_days
        self.U = per_day_units_of(per_day_units)
        self.SA = [tuple(s['assy']) for s in sets]
        self.firstk = [s.get('first', (1, '')) for s in sets]        # D069: balances placed before everything else
        # D075: fill order key = (backlog class + week, due date)
        # D075 order: backlog_first (D069 default: class 0 = balances / backlog, oldest first, then the week's own demand) or
        # week_first (sched_params week_priority: the week's own demand first, backlog fills what is left); then due date
        if week_priority not in WEEK_PRIORITY: raise SystemExit(f'week_priority must be one of {WEEK_PRIORITY}, got {week_priority!r}')
        flip = (lambda f: f) if week_priority == 'backlog_first' else (lambda f: (1 - f[0], f[1]))
        # ADR 0069: an order first (pick = its place among the orders picked) is a class of its own before both
        # D253: an urgent order is a class before them all
        cls = lambda s: (-2, str(s['urgent'])) if s.get('urgent') else (-1, s['pick']) if s.get('pick') is not None else flip(s.get('first', (1, '')))
        self.okey = [(cls(s), s['due_min'] or dt.date.max) for s in sets]
        self.week_priority = week_priority
        self.week_end = week_end
        self.cap = cap or {}                     # date -> {assy: units} for that day (what-if / holiday)
        self.short = shortage or []              # [(block, available_from_date)]
        self.dates = work_days_from(start, max_days)
        self.laser = laser
        self._lblock = {}                        # day index -> the sets a laser down keeps off that day (ADR 0056)
        if laser is not None and laser.closed:
            lt = [laser.of_set(s) for s in sets]
            for d, dd in enumerate(self.dates):
                c = laser.closed.get(dd)
                if c: self._lblock[d] = frozenset(s for s in range(len(sets)) if lt[s] & c)
        self._restricted = bool(self.short or self._lblock)       # the fill asks allowed() only then
        if method is not None and method not in PLAN_METHODS: raise SystemExit(f'plan_method must be one of {PLAN_METHODS}, got {method!r}')
        self.method = method
        # a Problem is not changed after it is made: worked out once
        self._dues = [tuple(s['due'].values()) for s in sets]; self._loads = [tuple(v.items()) for v in vec]   # for objectives()
        if method:
            self.LF, self.alap_late = self._latest_days(); self.late_set = set(self.alap_late)
            # what the fill reads at every call, worked out once
            self._ai = [tuple(ASSY.index(a) for a in sa) for sa in self.SA]
            self._am = [sum(1 << k for k in ks) for ks in self._ai]; self._all = (1 << len(ASSY)) - 1      # the same as bit masks
            rank = {c: k for k, c in enumerate(sorted({k[0] for k in self.okey}))}
            self._cls = [rank[k[0]] for k in self.okey]                 # the class of a set, as its place in the class order
            # 0 first class, 1 cannot be on time, 2 the rest; an urgent one is in none: its day keeps its room, it is cut on it
            self._tier = [None if self.S[s].get('urgent') else 1 if s in self.late_set else 0 if self.is_first(s) else 2 for s in range(len(sets))]
            self._bucket = defaultdict(list)             # day -> the sets whose latest feasible day it is, in tier-1 order
            for s in self.latest_order():
                if s not in self.late_set: self._bucket[self.LF[s]].append(s)

    def is_first(self, s):
        """the set is in the first class (D069 backlog / balances; the week's own demand with week_first; ADR 0069 an
        order first, ahead of them)"""
        return self.okey[s][0][0] <= 0

    def day_units(self, d):
        """units per assembly on day d: the date's override, else per_day_units (D074)."""
        o = self.cap.get(self.dates[d]) or {}
        return {a: int(o.get(a, self.U[a])) for a in ASSY}

    def allowed(self, s, d):
        if not self._restricted: return True
        dd = self.dates[d]
        return not any(b in self.V[s] and dd < frm for b, frm in self.short) and not self.laser_closed(s, d)

    def laser_closed(self, s, d):
        """ADR 0056: on day d no laser up cuts a laser plate of set s"""
        return s in self._lblock.get(d, ())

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
        for s in sorted([s for s in range(n) if self.S[s].get('urgent')], key=lambda s: (self.okey[s], s)):
            top = max(0, self.due_index(self.S[s]['urgent']))      # D253: the latest day not after the day asked with room, else the first after it
            LF[s] = d = next((d for d in [*range(top, -1, -1), *range(top + 1, self.max_days)] if fits(s, d)), self.max_days - 1)
            for a in self.SA[s]: use[d][a] += 1
        first = sorted([s for s in range(n) if self.is_first(s) and s not in LF], key=lambda s: (self.okey[s], s))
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

    def latest_order(self):
        """the sets by their latest feasible day: the order a day's on-time sets are read in"""
        return sorted(range(len(self.S)), key=lambda s: (self.LF[s], self.okey[s], s))

    def order_by_model(self):
        """the method's fixed order: model by model, models by their earliest due"""
        S = self.S; far = dt.date.max; first_due = {}
        for s in range(len(S)): first_due[S[s]['model']] = min(first_due.get(S[s]['model'], far), S[s]['due_min'] or far)
        return sorted(range(len(S)), key=lambda s: (self.okey[s][0], first_due[S[s]['model']], S[s]['model'],
                                                     S[s]['due_min'] or far, S[s]['order'], S[s]['k'], s))

    def fill(self, order):
        """D079 guarded fill of a Problem with a method: day d takes first every set whose latest feasible day is d (or
        earlier) - so no set is later than its due when the capacity allows it - then the rest of the first class
        (backlog, D089: as early as its first-fit day), then the sets that cannot be on time, then packs the free capacity
        with the other sets in the order given. D074: a day takes a set while every assembly of the set stays under its
        day units (30 of each of CF / TC / TN / CB); a TN + TC pair counts on both. No sheets or hours limit.
        Tiers of a day: 1 on-time sets whose latest feasible day is reached (their room was kept after the first class),
        2 the rest of the first class (backlog, oldest first: the hard rule, laptop test 03-12 - a set that is late anyway
        never takes the backlog's room), 3 the sets that cannot be on time, as early as possible in the order given,
        4 the packing. The tier lists only lose what a day took; tests/test_plan_methods.py checks it against the plain
        version."""
        rem = sorted(order, key=self._cls.__getitem__)          # stable: by class, then the order given
        rank = {s: k for k, s in enumerate(rem)}
        tiers = [], [], []                                      # tiers 2, 3 (in the order given), 4
        for s in rem:
            if self._tier[s] is not None: tiers[self._tier[s]].append(s)
        taken = bytearray(b'\1') * len(self.S)                  # a set that is not in the order counts as taken
        for s in rem: taken[s] = 0
        days, carry, left, d = [], [], len(rem), 0
        while left and d < self.max_days:
            took, carry = self._day(d, taken, carry, tiers)
            took.sort(key=rank.__getitem__); left -= len(took)
            if took: tiers = [[s for s in x if not taken[s]] for x in tiers]
            days.append(took); d += 1
        if left: raise RuntimeError(f'{left} sets could not be placed in {self.max_days} days (shortage / capacity)')
        while days and not days[-1]: days.pop()
        return days

    def _day(self, d, taken, carry, tiers):
        """one day of the guarded fill -> the sets it takes (marked in taken), the on-time sets still waiting for room.
        carry = those of the days before; tiers = the lists of tiers 2, 3, 4 (what is left of them)."""
        U, ai, am, restricted, every = self._units[d], self._ai, self._am, self._restricted, self._all
        cnt = [0] * len(U); took, wait, full = [], [], 0           # full: bit k = ASSY[k] is at its day units
        for k, u in enumerate(U):
            if u <= 0: full |= 1 << k
        for s in carry + [x for x in self._bucket.get(d, ()) if not taken[x]]:          # tier 1
            if am[s] & full or (restricted and not self.allowed(s, d)): wait.append(s); continue
            for k in ai[s]:
                cnt[k] += 1
                if cnt[k] >= U[k]: full |= 1 << k
            taken[s] = 1; took.append(s)
        for tier in tiers:               # an on-time set whose latest day has come was tried above: it cannot fit now either
            for s in tier:
                if full == every: break
                if taken[s] or am[s] & full or (restricted and not self.allowed(s, d)): continue
                for k in ai[s]:
                    cnt[k] += 1
                    if cnt[k] >= U[k]: full |= 1 << k
                taken[s] = 1; took.append(s)
        return took, wait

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


def _weighted(o, ref):
    """the score of the measures o against the reference plan's"""
    return sum(w * x / r for w, x, r in zip(WEIGHTS, o, ref))


def due_order(P):
    """the sets in due-date order: the order of the reference plan a score is measured against"""
    S = P.S; far = dt.date.max
    return sorted(range(len(S)), key=lambda s: (S[s]['due_min'] or far, S[s]['prio'], S[s]['order'], S[s]['k']))


def method_plan(P, log=print):
    """-> the plan of P's method: days, its measures, its score against the reference plan (the due-date order, filled
    the same way) and the order it came from. A fixed order, no search (D079: the method IS the order)."""
    r0 = P.objectives(P.fill(due_order(P)))
    ref = (max(r0[0], 1.0), max(r0[1], 1.0), max(r0[2], 1e-6))      # reference plan = due-date order
    days = P.fill(P.order_by_model()); o = P.objectives(days); sc = _weighted(o, ref)
    log(f"  method {P.method}: score {sc:.4f}  delivery {o[0]:.1f}  sets {o[1]:.0f}  sheets {o[2]:.2f}")
    return dict(score=sc, obj=o, seed=P.method, ref=ref, days=days)


# ---------------------------------------------------------------- report
def complete_units(S, days, mo_of=lambda m, s: '-'):
    """Complete units per day and line (audit 03-12): a unit of a model + SO + MO line is complete on the day its LAST
    required assembly is cut. Unit k of a line needs every assembly with >= k units on that line (make_demand.py rule),
    whatever sets it was split into (CB own days, TN + TC pairs). -> {day index: {(model, so, mo): units}}."""
    line = lambda x: (x['model'], x['so'], x.get('mo') or mo_of(x['model'], x['so']))
    need = defaultdict(lambda: defaultdict(int))
    for x in S:
        for a in x['assy']: need[line(x)][a] += 1
    cum = defaultdict(lambda: defaultdict(int)); done = defaultdict(int); out = {}
    for d, ss in enumerate(days):
        touched = {}                                        # the day's lines in the order met (a set's order varies by process)
        for s in ss:
            x = S[s]; touched[line(x)] = 1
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
                if L: late_u += 1; late_rows.append(dict(day=k, model=x['model'], so=x['so'], mo=x.get('mo') or mo_of(x['model'], x['so']), assy=a, set_k=x['k'], due=str(x['due'][a]), late_days=L))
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
             week_priority=P.week_priority, plan_method=P.method or MANUAL,
             due_infeasible_sets=len(getattr(P, 'alap_late', []) or []), per_day_units=P.U,
             laser_down=P.laser.info() if P.laser is not None else None, capacity_overrides={str(k): v for k, v in sorted(P.cap.items())}, tn_tc_joined=sum(s.get('paired', 0) for s in S))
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
    """D079 hard rules on the final days: units of each assembly per day <= the day's units; a TN + TC pair is one set
    (placed whole, pair_tn_tc), so it is never split; no set is later than its latest feasible day (= on time unless the
    capacity before its due is short, then counted in due_infeasible_sets)."""
    for d, ss in enumerate(days):
        U = P.day_units(d)
        for a in ASSY:
            n = sum(1 for s in ss if a in P.SA[s])
            if n > U[a]: raise AssertionError(f'day {d}: {a} {n} units > limit {U[a]}')
    if P.method:                         # a manual layout's Problem (no method) has no latest days: its units only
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


def batch_days(P, days, batch):
    """D211 batch per model (Beda 09-12): the units of a model with a batch size K are cut in whole batches of K on one
    day, on every thickness, so a batch closes K complete units. After the plan is filled, the model's sets of one
    assembly kind (in day order, then set order) go in chunks of K units (the last chunk = what is left), and each chunk is
    moved onto one day of its own sets: the earliest one with free room for the whole chunk (the day units per assembly,
    D074). A set is never moved past its latest feasible day, nor across the week end, and no other set is moved, so the
    method's plan and its rules stay as they were. A chunk that fits no day stays split (reported).
    -> (days, report dict(batch_k, moved_sets, split [{model, assy, units, days}]))."""
    if not batch: return days, None
    where = {s: d for d, ss in enumerate(days) for s in ss}
    use = [[sum(1 for s in ss if a in P.SA[s]) for a in ASSY] for ss in days]
    inweek = lambda d: P.week_end is None or P.dates[d] <= P.week_end
    groups = defaultdict(list)
    for s in sorted(where, key=lambda s: (where[s], s)):
        m = P.S[s]['model']
        if batch.get(m): groups[(m, P.SA[s], inweek(where[s]))].append(s)

    def may(s, d):                       # s may be cut on day d: room checked by the caller
        if not P.allowed(s, d): return False
        if d <= where[s]: return True    # earlier: never later than before
        return s not in P.late_set and d <= P.LF[s]

    moved, split = 0, []
    for (m, sa, _), ss in sorted(groups.items(), key=lambda g: (g[0][0], g[0][1], not g[0][2])):
        K = int(batch[m])
        for c in range(0, len(ss), K):
            ch = ss[c:c + K]; ds = sorted({where[s] for s in ch})
            if len(ds) == 1: continue
            for d in ds:
                mv = [s for s in ch if where[s] != d]; U = P.day_units(d)
                if any(use[d][ASSY.index(a)] + len(mv) > U[a] for a in sa) or not all(may(s, d) for s in mv): continue
                for s in mv:
                    for a in sa: use[where[s]][ASSY.index(a)] -= 1; use[d][ASSY.index(a)] += 1
                    where[s] = d
                moved += len(mv); break
            else:
                split.append(dict(model=m, assy='+'.join(sa), units=len(ch), days=[label(P.dates[d]) for d in ds]))
    out = [[] for _ in days]
    for d, ss in enumerate(days):
        for s in ss: out[where[s]].append(s)
    while out and not out[-1]: out.pop()
    return out, dict(batch_k=dict(sorted(batch.items())), moved_sets=moved, split=split)


def solve(orders, need, rate, start, priority_first=(), cap=None, shortage=None, mo_of=lambda m, s: '-', log=print,
          lead_days=LEAD_DAYS, per_day_units=None, week_end=None, week_priority='backlog_first', cb_own=True,
          plan_method=None, manual_days=None, batch=None, laser=None, fit=None, urgent=None):
    """the plan of the open orders -> its report. plan_method: by_model (the default), fit_nesting (ADR 0067) or manual
    (D190); any other name stops the run (ADR 0073: the other methods were removed)."""
    plan_method = plan_method or DEFAULT_METHOD
    if plan_method not in ALL_METHODS:
        raise SystemExit(f'plan_method must be one of {ALL_METHODS}, got {plan_method!r}')
    if plan_method == MANUAL:            # D190: Beda's own layout, checked and reported like a method's plan (manual.py)
        import manual
        return manual.solve_manual(orders, need, rate, start, priority_first, cap, shortage, mo_of, log, lead_days,
                                   per_day_units, week_end, week_priority, cb_own, manual_days, laser)
    def plan(marks=None, log=log):
        sets = make_sets(orders, need, priority_first, lead_days, cb_own, marks, urgent if plan_method != FIT else None)      # its days are its sheets': orders first there (ADR 0069)
        P = Problem(sets, set_vectors(sets, rate), start, cap, shortage, per_day_units=per_day_units, week_end=week_end,
                    week_priority=week_priority, method=DEFAULT_METHOD if plan_method == FIT else plan_method, laser=laser)
        return P, method_plan(P, log)
    fitp = FN.params(fit) if plan_method == FIT else None
    marks = FN.picks(orders, fitp, lead_days) if fitp else None          # ADR 0069: orders first, oven days typed for this plan
    P, res = plan(marks)
    brep = frep = None
    if plan_method == FIT:                                    # ADR 0067: by_model's days by sheets a day, whole BoMs brought forward
        days, frep = FN.fit_days(P, res['days'], fitp)        # no D211 batch step: a BoM moves whole
        FN.check(P, days, frep)
        if any(fitp.get(k) for k in FN.LINES):                # the plan's own inputs and their price: the same plan without them
            P0, days0 = P, days
            if any(marks): P0, res0 = plan(log=lambda *a: None); days0 = FN.fit_days(P0, res0['days'], fitp)[0]
            frep['picks'] = FN.picks_report(P, days, fitp, marks, P0, days0)
    else:
        days, brep = batch_days(P, res['days'], batch)        # D211: whole batches of a model on one day
        hard_checks(P, days)
    obj, score = res['obj'], res['score']
    if brep or frep: obj = P.objectives(days); score = _weighted(obj, res['ref'])      # of the days after the step
    rep = report(P, days, orders, obj, mo_of)
    rep.update(seed=res['seed'], score=round(score, 4), weights=list(WEIGHTS))
    if brep: rep['batch'] = brep
    if frep: FN.into_report(rep, frep)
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
def parts_source(cl):
    """the build's reader of the library's cut parts (plan_build/plan/parts_source.py, ADR 0053), loaded by its path: the
    scheduler and the build live in two folders and read ONE parts list"""
    import importlib.util
    f = os.path.join(os.environ.get('ATC_ENGINE') or os.path.join(cl, '99_Scripts', 'tx'), 'plan_build', 'plan', 'parts_source.py')
    spec = importlib.util.spec_from_file_location('parts_source', f); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def load_inputs(P, here):
    """P = sched_params.json. -> orders (demand + urgent what-if orders), tracker need, start date."""
    start = dt.date.fromisoformat(P['start_date'])
    if P.get('weekly_plan_file'):       # D068: Beda's weekly plan workbook = demand + due dates (orders carry their MO)
        import csv, weekly_plan
        cl = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
        PS = parts_source(cl)
        with open(PS.file('tx_models.csv', cl), encoding='utf-8-sig') as f:
            lib = {r['model_id'] for r in csv.DictReader(f)}
        wp = weekly_plan.read_weekly_plan(os.path.join(here, P['weekly_plan_file']), lib, int(P.get('lead_days', LEAD_DAYS)),
                                          P.get('weekly_sheet'))
        orders = wp.pop('orders')
        # an assembly with a cut part whose quantity is missing in the library cannot be built (plan.py stops): left out, listed
        LP = PS.load(cl)
        LP = LP[LP.qty_per_unit.isna() & LP.in_cut_set.isin(PS.CUT)]
        bad = {(r.model, r.grp): r.part for r in LP.itertuples()}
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
        if op: orders.append(dict(model=u['model'], so=u.get('so') or 'URGENT', open=op, **({'mo': u['mo']} if u.get('mo') else {}),
                                  due_given=dt.date.fromisoformat(u['due']) if u.get('due') else start, src='what-if', added=bool(u.get('added'))))
    need = {}
    if P.get('tracker_file'):
        need, _, _ = read_tracker(os.path.join(here, P['tracker_file']), start)
    return orders, need, start


def write_rates(orders, runplan, mo_of):
    """the rates pass's pseudo-day: every open unit, ONE entry per order line (model, SO, MO, assembly). An MO the weekly
    sheet dates on several days is several orders of one line: as one entry each they were two blocks of rates rows
    under one key, and what reads the rows by that key (the rough nesting preview, the batch study, rates_of) counted
    the MO's pieces once per order (#510)."""
    os.makedirs(runplan, exist_ok=True)
    lines = {}
    for o in orders:
        for a, n in o['open'].items():
            k = (o['model'], o['so'], o.get('mo') or mo_of(o['model'], o['so']), a); lines[k] = lines.get(k, 0) + n
    json.dump({'RATES': [dict(model=m, so=so, mo=mo, assy=a, units=n) for (m, so, mo, a), n in lines.items()]},
              open(os.path.join(runplan, 'sched.json'), 'w', newline='\n'), indent=1)


def read_rates(runplan):
    import pandas as pd
    LR = pd.read_pickle(os.path.join(runplan, 'L.pkl'))
    LR = LR.assign(blk=LR.mat.fillna('MS HR') + '|' + LR.thk.astype(str) + '|' + LR['size'])
    return rates_of(LR)


def laser_of(P, runplan, start, max_days=200):
    """ADR 0056: the What-if's lasers down (sched_params scenario laser_down) as the Problem reads them, from the rates
    pass rows (<runplan>/L.pkl) and Plant setup (PLAN_MACHINES). None = no laser down."""
    import laser_down as LD
    wins = LD.windows(P.get('scenario'))
    if not wins: return None
    import pandas as pd
    return LD.of_params(P, wins, pd.read_pickle(os.path.join(runplan, 'L.pkl')), work_days_from(start, max_days))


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
                **({'urgent': x} if (x := urgent_of(P)) else {}),            # D253
                **({'batch': P['batch_k']} if P.get('batch_k') else {}),     # D211 batch_k.json (run_thu.py: none for a manual plan)
                **({'fit': P.get('fit') or {}} if P.get('plan_method') == FIT else {}),      # ADR 0067: sheets a day, change minutes
                **({'manual_days': P.get('manual_days') or {}} if P.get('plan_method') == MANUAL else {}))   # D190


def plain_line(ln):
    """an order line with no MO is one line, written '' or '-'"""
    return ln[:2] + ('' if ln[2] == '-' else ln[2],)


def urgent_of(P):
    """{order line: the day asked} of the scenario's urgent orders: those added to the demand (urgent) and the lines of the demand a
    person marked (first)"""
    sc = P.get('scenario') or {}
    rows = [dict(u, so=u.get('so') or 'URGENT') for u in sc.get('urgent') or []] + list(sc.get('first') or [])
    return {plain_line(FN.line_key(u)): dt.date.fromisoformat(u.get('due') or P['start_date']) for u in rows}


def week_end_of(P):
    w = P.get('week_end') or max((P.get('_weekly_plan') or {}).get('oven_days') or [''])
    return dt.date.fromisoformat(str(w)) if w else None
