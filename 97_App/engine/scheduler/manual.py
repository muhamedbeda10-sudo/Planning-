# Manual plan method (D190, Beda 04-12): Beda places the units of each order line on the days himself; the engine checks
# the layout and reports it exactly like an automatic method (scheduler.report), so the build, nesting, Excel and release
# check run on it unchanged (plan first, nesting after: only the day of each unit is his).
#
# Layout = {"YYYY-MM-DD": [{"model", "so", "mo", "CF", "TC", "TN", "CB"}, ...]}: units of each assembly of one line on
# that day; the list order is the order inside the day. The units of a line + assembly are the scheduler's own sets
# (make_sets: backlog class, TN + TC pairing, CB own set), split into one-assembly units and taken in the scheduler's
# order (due, class, set number): the earliest due unit goes on the earliest day the layout gives that line + assembly.
#
# Rules (Beda 04-12 decision card):
#   error (the build stops)  - more units of an assembly on a day than its units (30, or the date's override; 0 holiday),
#                              TN + TC of one line not on the same day, a unit not placed / placed twice / not in the
#                              demand, a day that is not a working day of the plan, a block not available that day
#   warning (build allowed)  - a unit after its cut due day (late), a backlog unit cut after a newer unit of the same
#                              assembly (backlog not first)
import datetime as dt
from collections import defaultdict
import scheduler as S

ASSY = S.ASSY
ERROR, WARNING = 'error', 'warning'


class ManualPlanError(SystemExit):
    """the layout breaks a hard rule: the build stops with the reasons"""


def line_of(x, mo_of=lambda m, s: '-'):
    return x['model'], x['so'], x.get('mo') or mo_of(x['model'], x['so'])


def layout_of(sched, per_day):
    """an automatic plan's schedule (report sched {day label: [{model, so, mo, assy, units}]} + per_day) -> a layout"""
    date = {x['day']: str(x['date']) for x in per_day}
    out = {}
    for label, rows in sched.items():
        day = {}
        for u in rows:
            k = (u['model'], u['so'], u['mo'])
            r = day.setdefault(k, dict(model=k[0], so=k[1], mo=k[2], **{a: 0 for a in ASSY}))
            r[u['assy']] += int(u['units'])
        if day: out[date[label]] = list(day.values())
    return out


def unit_sets(sets, mo_of=lambda m, s: '-'):
    """the scheduler's sets split into one-assembly units (each keeps its own due, class and set number)"""
    out = []
    for s in sets:
        for a in s['assy']:
            due = s['due'].get(a)
            out.append(dict(s, assy=(a,), due={a: due}, due_min=due, mo=line_of(s, mo_of)[2], i=len(out), src_set=s['i']))
    return out


def _issue(level, rule, text, **k):
    return dict(level=level, rule=rule, text=text, **{x: k.get(x) for x in ('date', 'model', 'so', 'mo', 'assy', 'units')})


def _int(v):
    if v in (None, ''): return 0
    x = float(v)
    if x < 0 or not x.is_integer(): raise ValueError(v)
    return int(x)


def place(P, layout):
    """-> (days [[unit index]], issues). P = a scheduler Problem on unit_sets. Every check of the layout is here."""
    U = P.S; issues = []; idx = {d: k for k, d in enumerate(P.dates)}
    # (line, assy) -> its units, earliest cut due first (then the scheduler's class order); the layout says how many of a
    # line's units a day cuts, match() says which ones
    queue = defaultdict(list)
    for s in sorted(range(len(U)), key=lambda s: (U[s]['due_min'] or dt.date.max, P.okey[s], U[s]['k'], s)):
        queue[(line_of(U[s]), U[s]['assy'][0])].append(s)
    want = {k: len(v) for k, v in queue.items()}
    got = defaultdict(int); slots = defaultdict(list)   # (line, assy) -> [(day index, row rank)] in date order
    pos = defaultdict(lambda: (0, 0))
    for date in sorted(layout or {}):
        rows = layout[date] or []
        try:
            d = idx.get(dt.date.fromisoformat(str(date)))
        except ValueError:
            d = None
        for r_i, r in enumerate(rows):
            ln = (str(r.get('model', '')).strip(), str(r.get('so', '')).strip(), str(r.get('mo', '')).strip())
            for a in ASSY:
                try:
                    n = _int(r.get(a))
                except (TypeError, ValueError):
                    issues.append(_issue(ERROR, 'units', f'{ln[0]} {ln[2]} {a} on {date}: units must be a whole number >= 0, got {r.get(a)!r}',
                                         date=date, model=ln[0], so=ln[1], mo=ln[2], assy=a)); continue
                if not n: continue
                if d is None:
                    issues.append(_issue(ERROR, 'day', f'{date} is not a working day of this plan (Friday, before the start or not a date): {n} {a} of {ln[0]} {ln[2]}',
                                         date=date, model=ln[0], so=ln[1], mo=ln[2], assy=a, units=n)); continue
                if (ln, a) not in want:
                    issues.append(_issue(ERROR, 'unknown', f'{ln[0]} SO {ln[1]} MO {ln[2]} has no open {a} in this demand ({n} units on {date})',
                                         date=date, model=ln[0], so=ln[1], mo=ln[2], assy=a, units=n)); continue
                got[(ln, a)] += n; slots[(ln, a)] += [(d, r_i)] * n
    for k, n in want.items():
        (m, so, mo), a = k
        if got[k] > n:
            issues.append(_issue(ERROR, 'extra', f'{m} {mo} {a}: {got[k]} units placed, the demand has {n}', model=m, so=so, mo=mo, assy=a, units=got[k] - n))
        elif got[k] < n:
            issues.append(_issue(ERROR, 'missing', f'{m} {mo} {a}: {n - got[k]} of {n} units not placed', model=m, so=so, mo=mo, assy=a, units=n - got[k]))
    day_of = {}
    for k, sl in slots.items():
        for s, (d, r_i) in match(P, queue[k], sl):
            day_of[s] = d; pos[s] = (r_i, ASSY.index(U[s]['assy'][0]))
    last = max(day_of.values(), default=-1)
    days = [[] for _ in range(last + 1)]
    for s, d in day_of.items(): days[d].append(s)
    for ss in days: ss.sort(key=lambda s: (pos[s], s))
    issues += _rules(P, days, day_of)
    return days, issues


def match(P, units, slots):
    """which units of one line + assembly go on its days: its backlog units on its first days (backlog first, oldest
    first), then the most units on time (each day, in date order, takes the unit with the earliest due it is still on
    time for; a unit that is late anyway waits), then the late ones earliest due first on the days left (least late
    days). Units in due order, slots in date order -> [(unit, slot)]."""
    back = [s for s in units if P.is_first(s)]      # backlog first, oldest first (firm rule): its units take the first days
    out = list(zip(back, slots)); slots = slots[len(back):]
    left, free = [s for s in units if not P.is_first(s)], []
    for sl in slots:
        date = P.dates[sl[0]]
        k = next((i for i, s in enumerate(left) if P.S[s]['due_min'] is None or P.S[s]['due_min'] >= date), None)
        if k is None: free.append(sl)
        else: out.append((left.pop(k), sl))
    return out + list(zip(left, free))


def _rules(P, days, day_of):
    U = P.S; out = []; lab = lambda d: str(P.dates[d])
    for d, ss in enumerate(days):                                       # day limit (D074) + shortage
        lim = P.day_units(d); cnt = defaultdict(int)
        for s in ss: cnt[U[s]['assy'][0]] += 1
        for a in ASSY:
            if cnt[a] > lim[a]:
                out.append(_issue(ERROR, 'day_limit', f'{lab(d)}: {cnt[a]} {a} units, the day limit is {lim[a]}', date=lab(d), assy=a, units=cnt[a] - lim[a]))
        bad = defaultdict(int)
        for s in ss:
            if not P.allowed(s, d): bad[(line_of(U[s]), U[s]['assy'][0], 'laser_down' if P.laser_closed(s, d) else 'shortage')] += 1
        for (ln, a, rule), n in sorted(bad.items()):
            why = 'needs a plate no laser up cuts that day (laser down)' if rule == 'laser_down' else 'needs a sheet that is not available before its date'
            out.append(_issue(ERROR, rule, f'{lab(d)}: {ln[0]} {ln[2]} {a} {why} ({n} units)',
                              date=lab(d), model=ln[0], so=ln[1], mo=ln[2], assy=a, units=n))
    per = defaultdict(lambda: defaultdict(lambda: [0, 0]))              # TN + TC of one line on the same day (D074),
    tot = defaultdict(lambda: [0, 0])                                   # of the placed units (not placed = 'missing')
    for s, d in day_of.items():
        a = U[s]['assy'][0]
        if a in ('TN', 'TC'):
            tot[line_of(U[s])][a == 'TC'] += 1; per[line_of(U[s])][d][a == 'TC'] += 1
    for ln, (tn, tc) in sorted(tot.items()):
        need = min(tn, tc); same = sum(min(x) for x in per[ln].values())
        if same < need:
            split = sorted(lab(d) for d, (a, b) in per[ln].items() if a != b)
            out.append(_issue(ERROR, 'tn_tc', f'{ln[0]} {ln[2]}: {need - same} TN + TC pairs not on the same day ({", ".join(split)})',
                              model=ln[0], so=ln[1], mo=ln[2], assy='TN+TC', units=need - same, date=split[0] if split else None))
    late = defaultdict(lambda: [0, 0])                                  # warnings: late, backlog not first
    for s, d in day_of.items():
        L = S.late_days(U[s]['due_min'], P.dates[d])
        if L:
            k = (lab(d), line_of(U[s]), U[s]['assy'][0]); late[k][0] += 1; late[k][1] = max(late[k][1], L)
    for (date, ln, a), (n, L) in sorted(late.items()):
        out.append(_issue(WARNING, 'late', f'{date}: {n} {a} of {ln[0]} {ln[2]} after the cut due day (up to {L} working days late)',
                          date=date, model=ln[0], so=ln[1], mo=ln[2], assy=a, units=n))
    first_new = {}                                                      # earliest day of a non-backlog unit per assembly
    for s, d in day_of.items():
        if not P.is_first(s):
            a = U[s]['assy'][0]; first_new[a] = min(first_new.get(a, d), d)
    behind = defaultdict(int)
    for s, d in day_of.items():
        a = U[s]['assy'][0]
        if P.is_first(s) and a in first_new and first_new[a] < d: behind[(lab(d), line_of(U[s]), a)] += 1
    for (date, ln, a), n in sorted(behind.items()):
        out.append(_issue(WARNING, 'backlog_not_first', f'{date}: {n} backlog {a} of {ln[0]} {ln[2]} cut after newer {a} units',
                          date=date, model=ln[0], so=ln[1], mo=ln[2], assy=a, units=n))
    return out


def evaluate(sets, vec, start, layout, cap=None, shortage=None, per_day_units=None, week_end=None,
             week_priority='backlog_first', mo_of=lambda m, s: '-', laser=None):
    """sets = make_sets output (or their units), vec = sheets per (model, assy) per block. -> the report of the layout as
    scheduler.report gives it for the automatic method, plus 'issues' and 'ok' (no error)."""
    units = sets if all(len(s['assy']) == 1 and 'src_set' in s for s in sets) else unit_sets(sets, mo_of)
    V = S.set_vectors(units, vec)
    P = S.Problem(units, V, start, cap, shortage, per_day_units=per_day_units, week_end=week_end, week_priority=week_priority,
                  laser=laser)
    days, issues = place(P, layout)
    obj = P.objectives(days)
    rep = S.report(P, days, [], obj, mo_of)
    rep.update(seed=S.MANUAL, score=None, weights=list(S.WEIGHTS), issues=issues,
               ok=not any(i['level'] == ERROR for i in issues),
               errors=sum(1 for i in issues if i['level'] == ERROR), warnings=sum(1 for i in issues if i['level'] == WARNING))
    return rep


def solve_manual(orders, need, rate, start, priority_first=(), cap=None, shortage=None, mo_of=lambda m, s: '-', log=print,
                 lead_days=S.LEAD_DAYS, per_day_units=None, week_end=None, week_priority='backlog_first', cb_own=True, manual_days=None,
                 laser=None):
    """scheduler.solve for plan_method = manual: the layout must keep every hard rule, else the build stops."""
    if not manual_days: raise ManualPlanError('plan method manual: no layout (manual_days) in sched_params')
    sets = S.make_sets(orders, need, priority_first, lead_days, cb_own)
    rep = evaluate(sets, rate, start, manual_days, cap, shortage, per_day_units, week_end, week_priority, mo_of, laser)
    for i in rep['issues']: log(f"  manual {i['level']}: {i['text']}")
    if not rep['ok']:
        raise ManualPlanError(f"The manual layout breaks {rep['errors']} hard rule(s): " + ' | '.join(i['text'] for i in rep['issues'] if i['level'] == ERROR)[:2000])
    return rep
