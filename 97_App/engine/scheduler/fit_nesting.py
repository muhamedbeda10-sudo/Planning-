# ADR 0067 plan method fit_nesting (Beda 12-12, #516): a plan made for the operator's nesting. It is by_model's plan,
# with every rule of it, and then one step (fit_days):
#   1 sheets a day     the days are filled again in that plan's order: a day takes a set while each of its assemblies is
#                      under the day's units (D074) AND the day's net sheets (the rates) stay within sheets_per_day. A set
#                      that does not fit waits and the sets behind it fill the day, as the units fill does. A day with no
#                      sheets yet takes any set, so a unit bigger than a day is still cut. On every day the sets by_model
#                      had put by then whose latest day has come go first, so the limit moves the ones with room.
#   2 over the units   a day still under its sheets takes more, over the day's units on purpose (`over` per day and
#                      assembly): first the sets due that day which the units left out, then whole LATER units, a BoM
#                      (model + its assemblies) at a time, so no BoM is cut on more days than it was: a) the rest of the
#                      BoMs the day already cuts (the same programs run longer), b) whole BoMs that fit, the one with the
#                      largest share of itself going into the day's open sheets first (ceil - net per block, the
#                      scheduler's own measure; ties in the plan's order), c) one part of the next BoM in the plan's
#                      order. The batch size K of D211 plays no part: a preview (no batch study) and the build must give
#                      the same plan.
# Per day two figures, not the same thing: `ahead` = the units cut on an earlier day than by_model put them (what the
# departments after cutting get early), `over` = the units over the day's units (what the release check and the capacity
# view allow the day).
# Delivery first: nothing is later than by_model put it except what the sheets limit moved (counted and listed); a unit
# brought forward only gets earlier. A day whose units were typed for its date (a holiday, a what-if) takes nothing
# over them: that day's units are the planner's own word. Sets with no laser sheets are never taken over the units (the
# limit is the lasers'). Deterministic: fixed order, no clock, no randomness.
# ADR 0069 (#517) the plan's own inputs on its order lines (model + SO + MO), in the same settings:
#   orders_first   the lines cut before everything else, the backlog included, in the order picked: a class of their own
#                  ahead of the backlog class (scheduler.Problem.okey), so every rule of the first class holds for them
#   oven_days      an oven loading day typed for a line, for this plan only: the line's cutting due is that day less the
#                  lead (the weekly sheet's own rule) in place of the sheet's days of the line
# The plan lists them and their price: the units late with them and without them (`picks` in the report). A picked
# line the plan has nothing to cut for is left out and named, never an error.
# This module is also read by the app (core/runner.py) for the parameters, so it imports the scheduler only inside
# its functions.
from collections import defaultdict

NAME = 'fit_nesting'
SHEETS_PER_DAY = 90        # Beda 12-12: about 90 sheets a day are really cut on the two lasers
CHANGE_MIN = 15            # Beda 12-12: "قول 15" minutes to change a program (information: programs x minutes per day)
LIMITS = dict(sheets_per_day=(1, 500), change_min=(0, 120))
LINES = dict(orders_first=False, oven_days=True)      # ADR 0069: the settings that list order lines (True: each with a day)
MAX_LINES = 60
LOW_USE_PCT = 60.0         # a day whose expected sheets are used under this would nest badly
OVER_LIMIT = 1.10          # ... or whose expected whole sheets pass the limit by more than a tenth
EPS = 1e-9


def splits_lasers(plan_method):
    """#550 (ADR 0070): this method puts whole BoMs on a day, so the plan build splits a BoM that is most of a day between
    the lasers by units (plan_build cut_time.by_units). The other methods keep a (model, thk) group whole on one laser."""
    return plan_method == NAME


def params(v):
    """sched_params 'fit' -> dict(sheets_per_day, change_min), the defaults for what is not given, and the order lines
    of orders_first / oven_days when any are given. ValueError when a value is not a number in its range (sheets a
    day: a whole number) or a list is not order lines (_lines)."""
    v = dict(v or {})
    bad = [k for k in v if k not in LIMITS and k not in LINES]
    if bad: raise ValueError(f'fit: unknown setting {bad} (use {list(LIMITS) + list(LINES)})')
    out = {k: x for k, x in ((k, _lines(v.get(k), k, day)) for k, day in LINES.items()) if x}
    for k, dflt in (('sheets_per_day', SHEETS_PER_DAY), ('change_min', CHANGE_MIN)):
        lo, hi = LIMITS[k]; x = v.get(k)
        if x in (None, ''): out[k] = dflt; continue
        try: x = float(x)
        except (TypeError, ValueError): x = float('nan')
        if not lo <= x <= hi or (k == 'sheets_per_day' and not x.is_integer()):
            raise ValueError(f"fit {k}: a {'whole ' if k == 'sheets_per_day' else ''}number from {lo} to {hi}, got {v.get(k)!r}")
        out[k] = int(x) if x.is_integer() else x
    return out


def _lines(rows, name, day):
    """ADR 0069 a list of order lines [{model, so, mo}] (day: each with an ISO `day`) -> the same, as text. ValueError:
    not such a list, more than MAX_LINES, a line twice, a day that is no date."""
    import datetime as dt
    if rows in (None, ''): return []
    if not isinstance(rows, list) or len(rows) > MAX_LINES: raise ValueError(f'fit {name}: a list of at most {MAX_LINES} order lines')
    out, seen = [], set()
    for r in rows:
        if not isinstance(r, dict) or not str(r.get('model') or '').strip(): raise ValueError(f'fit {name}: every order line needs its model (and its SO and MO)')
        x = {k: str(r.get(k) or '').strip() for k in ('model', 'so', 'mo')}; k = line_key(x)
        if k in seen: raise ValueError(f"fit {name}: the order line {line_text(x)} is listed twice")
        seen.add(k)
        if day:
            try: x['day'] = str(dt.date.fromisoformat(str(r.get('day'))))
            except ValueError: raise ValueError(f"fit {name}: the order line {line_text(x)} needs a day (YYYY-MM-DD), got {r.get('day')!r}") from None
        out.append(x)
    return out


def line_key(o):
    """the order line of an order, a set or a picked line: model, SO, MO as text ('' = none)"""
    return o['model'], str(o.get('so') or '').strip(), str(o.get('mo') or '').strip()


def line_text(x):
    """an order line as the log names it"""
    return ' / '.join(line_key(x))


def so_fixed(so_fix, model, so):
    """the SO of a demand file's row as the plan reads it: config so_fix {model: {from, to}} renames one SO of a model"""
    fx = (so_fix or {}).get(model)
    return fx['to'] if fx and fx.get('from') == so else so


def picks(orders, fit, lead):
    """ADR 0069 the plan's own inputs of fit = params() on the demand's order lines -> (first {line: its place in
    orders_first}, due {line: the cutting due of its typed oven day}); make_sets reads them. The orders are not
    changed. A picked line the plan has nothing to cut for (cut already, its parts not in the library, another week
    sheet: the build leaves such orders out after New plan listed them) marks nothing: the plan is made without it
    and says so (picks_report `left_out`)."""
    import datetime as dt
    from tracker_due import cut_due
    have = {line_key(o) for o in orders}
    first = {line_key(x): i for i, x in enumerate(fit.get('orders_first') or []) if line_key(x) in have}
    due = {line_key(x): cut_due(dt.date.fromisoformat(x['day']), lead) for x in fit.get('oven_days') or [] if line_key(x) in have}
    return first, due


def _late(P, days):
    """units cut after their cutting due, per order line"""
    import scheduler as S
    out = defaultdict(int)
    for d, ss in enumerate(days):
        for s in ss:
            x = P.S[s]; n = sum(1 for a in x['assy'] if S.late_days(x['due'][a], P.dates[d]))
            if n: out[line_key(x)] += n
    return out


def picks_report(P, days, fit, marks, P0, days0):
    """ADR 0069 what the plan says of its own inputs (marks = picks()): each line of orders_first / oven_days with its
    units per assembly, the days it is cut on and its units cut after their cutting due (oven_days: + the cutting due of
    the typed day, which `late` is counted against, and the cutting dues the sheet gave the line), the picked lines the
    plan has nothing to cut for (`left_out`), and the price: the units late in this plan and in the same plan without
    those inputs (P0, days0), with the lines that have more late now. A line with a typed oven day is late against that
    day here and against the sheet's days in the plan without the inputs."""
    import scheduler as S
    at = defaultdict(list); units = defaultdict(lambda: dict.fromkeys(S.ASSY, 0))
    for d, ss in enumerate(days):
        for s in ss:
            k = line_key(P.S[s]); at[k].append(d)
            for a in P.S[s]['assy']: units[k][a] += 1
    now, was = _late(P, days), _late(P0, days0)
    pick, due = marks
    asked = (fit.get('orders_first') or [], pick), (fit.get('oven_days') or [], due)
    first, typed = ([x for x in rows if line_key(x) in m] for rows, m in asked)
    def row(x):
        k = line_key(x); ds = at[k]; day = lambda end: S.label(P.dates[end(ds)]) if ds else ''
        return dict(x, units={a: n for a, n in units[k].items() if n}, first_day=day(min), last_day=day(max), late=now.get(k, 0))
    sheet = defaultdict(set)
    for x in P0.S: sheet[line_key(x)].update(str(v) for v in x['due'].values() if v)
    out = {line_key(x): {k: x[k] for k in ('model', 'so', 'mo')} for rows, m in asked for x in rows if line_key(x) not in m}
    return dict(orders_first=[row(x) for x in first],
                oven_days=[dict(row(x), cut_due=str(due[line_key(x)]), sheet_due=sorted(sheet[line_key(x)])) for x in typed],
                left_out=list(out.values()), late_units=sum(now.values()), late_units_without=sum(was.values()),
                later=[dict(model=m, so=so, mo=mo, late=n, late_without=was.get((m, so, mo), 0))
                       for (m, so, mo), n in sorted(now.items()) if n > was.get((m, so, mo), 0)])


def _waste(load, ceil2):
    """the empty part of the last sheet of every block of a day (the scheduler's sheets measure, without the block weight)"""
    return sum(ceil2(x) - x for x in load.values() if x > 0.004)


def fit_days(P, days, fit):
    """P = the Problem of by_model's plan `days`; fit = params().
    -> (days, report dict(sheets_per_day, change_min, days [per day: sheets, ahead {assy: units}, over {assy: units}],
    ahead_units {assy}, ahead_sets, over_units {assy}, later_sets, later [{model, so, mo, assy, units, was, now}]))."""
    import scheduler as S
    cap = float(fit['sheets_per_day']); ceil2 = S.ceil2
    net = [sum(v.values()) for v in P.V]
    kind = lambda s: (P.S[s]['model'], P.SA[s])
    was = {s: d for d, ss in enumerate(days) for s in ss}
    # due on day d: by_model had the set by then and its latest day has come (it is late already, or d is its last day)
    due = lambda s, d: was[s] <= d and (s in P.late_set or P.LF[s] <= d)
    rem = [s for ss in days for s in ss]                                 # the plan's own order
    out, rows, d = [], [], 0
    while rem:
        if d >= P.max_days: raise RuntimeError(f'{len(rem)} sets could not be placed in {P.max_days} days (sheets a day {cap:g})')
        rem.sort(key=lambda s: not due(s, d))                            # stable: the due sets first, so the limit moves the ones with room
        U = P.day_units(d); cnt = dict.fromkeys(S.ASSY, 0); tot = 0.0; cur, keep = [], []; load = defaultdict(float)

        def take(s):
            nonlocal tot
            cur.append(s); tot += net[s]
            for a in P.SA[s]: cnt[a] += 1
            for b, x in P.V[s].items(): load[b] += x

        room = lambda s, t: t <= EPS or t + net[s] <= cap + EPS
        for s in rem:                                                    # 1 the plan's order: the day's units and sheets
            if P.allowed(s, d) and all(cnt[a] < U[a] for a in P.SA[s]) and room(s, tot): take(s)
            else: keep.append(s)
        if any(U.values()) and P.dates[d] not in P.cap:                  # 2 over the units, onto a day under its sheets
            fwd = lambda s: net[s] > EPS and P.allowed(s, d) and tot + net[s] <= cap + EPS
            mine = {kind(s) for s in cur}; rest = []
            for s in keep:                                               # the sets due today, then a) the rest of the BoMs of the day
                if (due(s, d) or kind(s) in mine) and fwd(s): take(s)
                else: rest.append(s)
            keep = rest
            G = {}                                                       # the BoMs left, in the plan's order
            for s in keep: G.setdefault(kind(s), []).append(s)
            ng = {k: sum(net[s] for s in ss) for k, ss in G.items()}
            whole = [k for k, ss in G.items() if ng[k] > EPS and all(P.allowed(s, d) for s in ss)]
            gone = set()
            while True:                                                  # b) whole BoMs, the best fill of the open sheets first
                whole = [k for k in whole if tot + ng[k] <= cap + EPS]   # the day only fills: a BoM too big now stays too big
                w0 = _waste(load, ceil2); best = None
                for k in whole:
                    L = dict(load)
                    for s in G[k]:
                        for b, x in P.V[s].items(): L[b] = L.get(b, 0.0) + x
                    g = (w0 - _waste(L, ceil2)) / ng[k]
                    if best is None or g > best[0] + EPS: best = (g, k)
                if best is None: break
                whole.remove(best[1])
                for s in G.pop(best[1]): take(s); gone.add(s)
            for ss in G.values():                                        # c) one part of the next BoM in the plan's order
                n = 0; t = tot
                for s in ss:
                    if net[s] <= EPS or not P.allowed(s, d) or t + net[s] > cap + EPS: break
                    t += net[s]; n += 1
                if n:
                    for s in ss[:n]: take(s); gone.add(s)
                    break
            keep = [s for s in keep if s not in gone]
        early = [s for s in cur if was[s] > d]
        ahead = {a: sum(1 for s in early if a in P.SA[s]) for a in S.ASSY}
        rows.append(dict(sheets=round(tot, 2), ahead={a: n for a, n in ahead.items() if n}, ahead_sets=len(early),
                         over={a: cnt[a] - U[a] for a in S.ASSY if cnt[a] > U[a]}))
        out.append(cur); rem = keep; d += 1
    while out and not out[-1]: out.pop(); rows.pop()
    now = {s: d for d, ss in enumerate(out) for s in ss}
    later = defaultdict(int)
    for s in sorted(now, key=lambda s: (now[s], s)):
        if now[s] > was[s]:
            x = P.S[s]; later[(x['model'], x['so'], x.get('mo') or '-', '+'.join(P.SA[s]), was[s], now[s])] += 1
    rep = dict(sheets_per_day=fit['sheets_per_day'], change_min=fit['change_min'], days=rows,
               ahead_units={a: sum(r['ahead'].get(a, 0) for r in rows) for a in S.ASSY}, ahead_sets=sum(r['ahead_sets'] for r in rows),
               over_units={a: sum(r['over'].get(a, 0) for r in rows) for a in S.ASSY},
               later_sets=sum(later.values()), days_before=len(days), days_after=len(out),
               later=[dict(model=m, so=so, mo=mo, assy=a, units=n, was=S.label(P.dates[w]), now=S.label(P.dates[t]))
                      for (m, so, mo, a, w, t), n in later.items()])
    return out, rep


def check(P, days, rep):
    """the method's hard rules on its final days: the units of an assembly a day, less the day's `over` units, within the
    day's units; a day's net sheets within the limit unless one set alone makes them; no set on a day it is not
    allowed on (shortage, laser down); a day with typed units takes nothing over them. Raises AssertionError."""
    import scheduler as S
    cap = float(rep['sheets_per_day'])
    for d, ss in enumerate(days):
        U = P.day_units(d); r = rep['days'][d]
        for a in S.ASSY:
            n = sum(1 for s in ss if a in P.SA[s]) - r['over'].get(a, 0)
            if n > U[a]: raise AssertionError(f'day {d}: {a} {n} units > limit {U[a]} (the units over it on purpose not counted)')
        if r['over'] and P.dates[d] in P.cap: raise AssertionError(f'day {d}: units over the limit on a day with typed units')
        loaded = [s for s in ss if sum(P.V[s].values()) > EPS]
        if r['sheets'] > cap + 0.01 and len(loaded) > 1: raise AssertionError(f"day {d}: {r['sheets']} sheets > limit {cap:g}")
        bad = [s for s in ss if not P.allowed(s, d)]
        if bad: raise AssertionError(f'day {d}: {len(bad)} sets on a day they are not allowed on')


def into_report(rep, frep):
    """the scheduler's report of a fit_nesting plan: the method's name, its own block (`fit`) and each day's units cut
    ahead and units over the day's units"""
    rep['kpis']['plan_method'] = NAME
    for x, r in zip(rep['per_day'], frep['days']): x['ahead'] = r['ahead']; x['over'] = r['over']
    rep['fit'] = frep
    return rep


def day_check(report, preview=None):
    """The plan as the operator will meet it: schedule_report.json of a fit_nesting plan + its rough nesting preview
    (nest_preview.json; None = not made) -> dict(sheets_per_day, change_min, ahead_units, later_sets, later,
    days [dict(day, date, sheets (net, the rule's), ahead {assy: units}, over {assy: units}, expected {sheets, use_pct,
    programs, change_h} or None, flags [low_use | over_limit])], warnings [a sentence per flagged day], picks (the plan's
    own inputs, picks_report; None = none)). The expected figures are the
    preview's own (whole sheets, programs); nothing is nested again. A day of the plan the build did not make has no
    expected figures and no flag."""
    fit = report['fit']; lim = fit['sheets_per_day']; cm = float(fit['change_min'])
    exp = {}
    for b in (preview or {}).get('blocks') or []:
        e = exp.setdefault(b['day'], dict(sheets=0, programs=0, used=0.0, area=0.0))
        e['sheets'] += b['sheets']; e['programs'] += b['programs']
    for sh in (preview or {}).get('sheets') or []:
        w, h = (float(x) for x in str(sh['size']).split('x')); e = exp.get(sh['day'])
        if e is not None: e['area'] += w * h; e['used'] += w * h * float(sh['util']) / 100.0
    days, warn = [], []
    for x, r in zip(report['per_day'], fit['days']):
        e = exp.get(x['day']); flags = []; ex = None
        if e and e['sheets']:
            use = round(100.0 * e['used'] / e['area'], 1) if e['area'] else None
            ex = dict(sheets=e['sheets'], use_pct=use, programs=e['programs'], change_h=round(e['programs'] * cm / 60.0, 1))
            if use is not None and use < LOW_USE_PCT:
                flags.append('low_use'); warn.append(f"{x['day']}: the expected sheets are used {use:g}% (under {LOW_USE_PCT:g}%)")
            if e['sheets'] > lim * OVER_LIMIT + EPS:
                flags.append('over_limit'); warn.append(f"{x['day']}: {e['sheets']} expected sheets, more than a tenth over the {lim} a day")
        days.append(dict(day=x['day'], date=x['date'], sheets=r['sheets'], ahead=r['ahead'], over=r['over'], expected=ex, flags=flags))
    return dict(sheets_per_day=lim, change_min=fit['change_min'], ahead_units=fit['ahead_units'],
                later_sets=fit['later_sets'], later=fit['later'], days_before=fit['days_before'], days_after=fit['days_after'],
                days=days, warnings=warn, picks=fit.get('picks'))
