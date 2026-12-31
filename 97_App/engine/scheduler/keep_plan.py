# A plan that runs, with a laser down or an urgent order in it, changed as little as it can be (rules M1 - M3, U1, D252).
#
# The plan's own days are the start: every unit stays on its day but
#   urgent    the units of an order a person marked: they go on their day before every other order, the overdue ones too
#             (the latest day not after the day asked with room for them all, urgent ones alone counted)
#   blocked   a unit whose plate no laser up cuts that day (laser_down.closed): it waits for a day a laser can cut it. The room it
#             leaves takes units of the next days that can be cut that day
#   owed      a unit the plan had on a day gone by and did not cut: from the first day on
#   over      what a day then holds over its units (30 of each assembly, D074) goes on to the next day, and so on day by day until
#             a day has room. Who goes on: first a unit whose order does not end later by it (the order has units on a later day
#             anyway), so as few orders as possible end later; then the one that costs delivery least (days late, the latest
#             weighing most, as in the scheduler's score); then the one due last. An order that ends later all the same takes the room left on
#             the days before
# A bundle = the units of one line that the plan cuts on one day as one unit (CF + TC + TN; CB by itself, D075): it moves whole,
# so a tank and its cover never part. What comes out is a day layout (manual.py), and the engine's own check of a layout judges it.
import datetime as dt
from collections import defaultdict
import scheduler as S, manual as M

ASSY = S.ASSY
MAIN = ('CF', 'TC', 'TN')


def _line(r): return str(r.get('model') or '').strip(), str(r.get('so') or '').strip(), str(r.get('mo') or '').strip()


def bundles(counts):
    """{assembly: units} of one line on one day -> its bundles: the k-th holds every main assembly with k units or more"""
    out = [tuple(a for a in MAIN if counts.get(a, 0) >= k) for k in range(1, max([counts.get(a, 0) for a in MAIN]) + 1)]
    return out + [('CB',)] * counts.get('CB', 0)


def days_before(units, before, first_day, P):
    """where the running plan has what is still to cut -> {day index or None (no day of its own): {line: {assembly: units}}}.
    units = the units to plan (manual.unit_sets). What was cut fills a plan's days in their order, so the units left are its last
    ones; more units than its days still hold = owed from a day gone by (None). '' in before = past the plan's week."""
    idx = {d: k for k, d in enumerate(P.dates)}; want = defaultdict(int)
    for u in units: want[(M.line_of(u), u['assy'][0])] += 1
    slots = defaultdict(list)
    for day, rows in sorted(before.items(), key=lambda x: x[0] or '9999'):
        d = idx.get(dt.date.fromisoformat(day)) if day else -1            # -1: past the week, a place is looked for there
        if d is None or day and dt.date.fromisoformat(day) < first_day: continue
        for r in rows:
            for a in ASSY: slots[(_line(r), a)] += [d] * int(r.get(a) or 0)
    out = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    for (ln, a), n in want.items():
        have = slots.get((ln, a), [])
        for d in have[max(0, len(have) - n):]: out[d][ln][a] += 1
        if n > len(have): out[None][ln][a] += n - len(have)
    return out


class Plan:
    """the days being changed: which bundle is where, and the room left"""
    def __init__(self, P, units):
        self.P, self.n = P, len(P.dates)
        self.room = [P.day_units(d) for d in range(self.n)]
        self.at, self.on, self.end = {}, defaultdict(set), defaultdict(lambda: defaultdict(int))      # end: line -> its units a day
        by = defaultdict(list)
        for u in units: by[(M.line_of(u), u['assy'][0])].append(u)
        self.dues = {k: sorted((u['due_min'] or dt.date.max for u in v)) for k, v in by.items()}
        self.any = {k: v[0]['i'] for k, v in by.items()}                  # a unit of the line: what its plates ask of a day
        self.B = []

    def add(self, line, assy, home, urgent=None):
        self.B.append(dict(line=line, assy=assy, home=home, urgent=urgent)); return len(self.B) - 1

    def date_units(self):
        """each bundle's cutting due: a line's units by their due, its bundles by their day"""
        seen = defaultdict(int)
        for b in sorted(self.B, key=lambda b: (b['home'] is not None, self.n if b['home'] == -1 else b['home'] or 0)):
            ds = []
            for a in b['assy']: k = (b['line'], a); ds.append(self.dues[k][seen[k]]); seen[k] += 1
            b['due'] = min(ds)

    def may(self, i, d): return all(self.P.allowed(self.any[(self.B[i]['line'], a)], d) for a in self.B[i]['assy'])
    def fits(self, i, d): return all(self.room[d][a] > 0 for a in self.B[i]['assy'])
    def put(self, i, d):
        self.at[i] = d; self.on[d].add(i); self.end[self.B[i]['line']][d] += 1
        for a in self.B[i]['assy']: self.room[d][a] -= 1
    def take(self, i):
        d = self.at.pop(i); self.on[d].discard(i); e = self.end[self.B[i]['line']]; e[d] -= 1
        if not e[d]: del e[d]
        for a in self.B[i]['assy']: self.room[d][a] += 1
    def cost(self, i, d):
        """what a bundle on day d costs in delivery, as the scheduler counts it (Problem.objectives)"""
        x = self.B[i]['due']; n = S.late_days(None if x == dt.date.max else x, self.P.dates[d]); return (n + 0.1 * n * n) * len(self.B[i]['assy'])
    def passes(self, i, d, over):
        """how well bundle i goes on from day d, which holds too many of `over`, to the next: the least first"""
        b = self.B[i]; last = max(self.end[b['line']], default=-1)
        return b['home'] != -1 and d + 1 > last, len(set(b['assy']) - over), round(self.cost(i, d + 1) - self.cost(i, d), 1), -b['due'].toordinal(), -i


def change(P, units, before, first_day, urgent=()):
    """-> a day layout. P = a Problem on `units` (unit_sets) that knows the lasers down and each day's units; before = the running
    plan's layout {ISO day: rows}, '' = past its week; urgent = [(line, the day asked)]."""
    X = Plan(P, units); want = dict(urgent); past = P.due_index(P.week_end) + 1 if P.week_end else 0
    for d, lines in days_before(units, before, first_day, P).items():
        for ln, n in lines.items():
            for a in bundles(n): X.add(ln, a, d, want.get(ln))
    X.date_units(); B = X.B
    for i in sorted((i for i in range(len(B)) if B[i]['urgent']), key=lambda i: (B[i]['urgent'], i)):      # before every other: only urgent ones are there yet
        top = max(0, P.due_index(B[i]['urgent']))
        d = next((d for d in [*range(top, -1, -1), *range(top + 1, X.n)] if X.fits(i, d) and X.may(i, d)), None)
        if d is None: raise SystemExit(f'No day can take the urgent order {B[i]["line"][0]}')
        X.put(i, d)
    for i, b in enumerate(B):
        if not b['urgent']: X.put(i, 0 if b['home'] is None else past if b['home'] == -1 else b['home'])
    for d in range(X.n - 1):
        out = [i for i in X.on[d] if not X.may(i, d)]
        for i in out: X.take(i); X.put(i, d + 1)
        for i in out:                                                     # the room one leaves takes a unit of the next days
            y = next((y for e in range(d + 1, X.n) for y in sorted(X.on[e]) if not B[y]['urgent'] and set(B[y]['assy']) & set(B[i]['assy']) and X.fits(y, d) and X.may(y, d)), None)
            if y is not None: X.take(y); X.put(y, d)
        while over := {a for a in ASSY if X.room[d][a] < 0}:
            i = min((i for i in X.on[d] if not B[i]['urgent'] and over & set(B[i]['assy'])), key=lambda i: X.passes(i, d, over), default=None)
            if i is None: break                                           # nothing but urgent ones: the check of the layout says it
            X.take(i); X.put(i, d + 1)
    ended = {}                                                            # an order that ends later now takes the room that is left on the way
    for b in B: ended[b['line']] = max(ended.get(b['line'], 0), past if b['home'] == -1 else b['home'] or 0)
    for i in sorted((i for i, d in X.at.items() if not B[i]['urgent'] and d > ended[B[i]['line']]), key=lambda i: (X.at[i], B[i]['due'], i)):
        d = next((d for d in range(X.at[i]) if X.fits(i, d) and X.may(i, d)), None)
        if d is not None: X.take(i); X.put(i, d)
    out = defaultdict(dict)
    for i, d in sorted(X.at.items(), key=lambda x: (x[1], not B[x[0]]['urgent'], B[x[0]]['line'])):
        r = out[str(P.dates[d])].setdefault(B[i]['line'], dict(zip(('model', 'so', 'mo'), B[i]['line']), **{a: 0 for a in ASSY}))
        for a in B[i]['assy']: r[a] += 1
    return {d: list(rows.values()) for d, rows in sorted(out.items())}


# ---------------------------------------------------------------- what it did, order by order
def ends(layout):
    """{line: {assembly: {ISO day: units}}}; '' = past the week, no day named"""
    out = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    for day, rows in layout.items():
        for r in rows:
            for a in ASSY:
                if int(r.get(a) or 0): out[_line(r)][a][day] += int(r[a])
    return out


def orders(before, after, dues, week_end=None, urgent=()):
    """the orders (model + SO + MO) whose last day changed, or that are new -> [{model, so, mo, units, before, after, days (working days later,
    less than 0: earlier), late (working days after its cutting due), urgent}], the latest first. dues = {line: its last cutting due}"""
    A, B = ends(before), ends(after); marked = {ln for ln, _ in urgent}; out = []
    last = lambda x: max((d or '9999' for ds in x.values() for d in ds), default=None)
    for ln, b in B.items():
        a = A.get(ln); x, y = last(a) if a else None, last(b)
        # the plan names no day past its week: a line that ends there before and after has not changed
        same = x == y or x == '9999' and week_end and y > week_end
        if a and same and ln not in marked: continue
        d0 = None if x in (None, '9999') else dt.date.fromisoformat(x); d1 = dt.date.fromisoformat(y); due = dues.get(ln)
        n = None if d0 is None else S.late_days(d0, d1) or -S.late_days(d1, d0)
        out.append(dict(zip(('model', 'so', 'mo'), ln), units=max(sum(v.values()) for v in b.values()), before=x if d0 else ('' if x else None), after=y, days=0 if a and same else n,
                        late=S.late_days(due, d1) if due else 0, due=str(due) if due else None, urgent=ln in marked, new=a is None))
    return sorted(out, key=lambda r: (not r['urgent'], -(r['days'] or 0), r['after'], r['model'], r['mo']))
