# D190 manual plan session (Beda 04-12), no Excel. Two commands on a work folder made by the app like a what-if folder
# (input/, sched_params.json, backlog_in.csv):
#   python manual_session.py start <folder>                  rates pass (simulate.rates_pass) + the four automatic methods
#                                                            -> <folder>/manual_session.json: the demand lines, the days and
#                                                            their limits, each method's layout + numbers, the best method,
#                                                            and the units + rates the check needs (no second rates pass)
#   python manual_session.py check <folder> <layout.json> <out.json>
#                                                            Beda's layout -> manual.evaluate on the stored units: the plan's
#                                                            report, its issues and the comparison with the four methods
import bisect, datetime as dt, json, os, shutil, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import scheduler as S
import manual as M

SESSION = 'manual_session.json'
AUTO_METHODS = S.PLAN_METHODS
EXTRA_DAYS = 3          # working days shown after the last planned day / week end, so Beda can push units out


# ---------------------------------------------------------------- the numbers one plan is compared on
def summary(rep):
    """complete sets in the week (and per day), late units, sheets to issue and scrap (estimate before nesting), units
    after the week end. The same for a method's plan and for the manual layout."""
    k = rep['kpis']; wk = k.get('week_end')
    inweek = [x for x in rep['per_day'] if not wk or str(x['date']) <= str(wk)]
    return dict(complete_sets_week=sum(int(x['complete_sets']) for x in inweek),
                complete_sets_total=sum(int(x['complete_sets']) for x in rep['per_day']),
                complete_sets_per_day={str(x['date']): int(x['complete_sets']) for x in rep['per_day']},
                late_units=int(k['late_units']), late_unit_days=int(k['late_unit_days']), issued=int(k['issued']),
                waste=round(float(k['waste']), 2), overflow_units=sum((k.get('overflow_units') or {}).values()), days=int(k['days']))


def best_of(rows):
    """the best automatic method: most complete sets in the week, then fewest late units, sheets, scrap (then the method
    order) -> its name"""
    return min(rows, key=lambda m: (-rows[m]['complete_sets_week'], rows[m]['late_units'], rows[m]['issued'], rows[m]['waste'],
                                    AUTO_METHODS.index(m)))


def compare(manual_sum, methods):
    """per measure: the manual value, each method's, the best method's and manual - best (lower is better, sets: higher)"""
    best = best_of(methods); b = methods[best]
    keys = ('complete_sets_week', 'late_units', 'issued', 'waste', 'overflow_units')
    return dict(best=best, rows=[dict(measure=k, manual=manual_sum[k], best=b[k], delta=round(manual_sum[k] - b[k], 2),
                                      better='higher' if k == 'complete_sets_week' else 'lower',
                                      methods={m: v[k] for m, v in methods.items()}) for k in keys])


# ---------------------------------------------------------------- JSON of the stored units / rates
def _d(x): return dt.date.fromisoformat(x) if x else None


def units_json(units):
    return [dict(model=u['model'], so=u['so'], mo=u['mo'], k=u['k'], order=u['order'], assy=list(u['assy']),
                 due={a: str(d) if d else None for a, d in u['due'].items()}, first=list(u['first']), prio=u['prio'],
                 src_set=u['src_set']) for u in units]


def units_from(js):
    out = []
    for i, u in enumerate(js):
        due = {a: _d(d) for a, d in u['due'].items()}
        out.append(dict(u, i=i, assy=tuple(u['assy']), due=due, due_min=min([d for d in due.values() if d] or [None], key=lambda x: x or dt.date.max),
                        first=tuple(u['first'])))
    return out


def rates_json(rate): return [[m, a, v] for (m, a), v in sorted(rate.items())]


def rates_from(js): return {(m, a): v for m, a, v in js}


# ---------------------------------------------------------------- start
def lines_of(P, units):
    """the demand lines of the editor: model, SO, MO, open units per assembly, backlog or not, first / last cut due"""
    out = {}
    for s, u in enumerate(units):
        k = M.line_of(u); a = u['assy'][0]
        r = out.setdefault(k, dict(model=k[0], so=k[1], mo=k[2], backlog=P.is_first(s), units={x: 0 for x in S.ASSY}, due_first=None, due_last=None))
        r['units'][a] += 1
        d = u['due_min']
        if d:
            r['due_first'] = str(min(_d(r['due_first']) or d, d)); r['due_last'] = str(max(_d(r['due_last']) or d, d))
    return sorted(out.values(), key=lambda r: (not r['backlog'], r['due_first'] or '9999', r['model'], r['so'], r['mo']))


def start(W):
    T0 = time.time()
    import simulate
    P = json.load(open(os.path.join(W, 'sched_params.json'), encoding='utf-8-sig'))
    try:
        orders, need, start_d, rate, mo_of, od_info = simulate.rates_pass(W, P)
    finally:
        shutil.rmtree(os.path.join(W, '_sim'), ignore_errors=True)
    cap, short = S.scenario_args(P); ld = int(P.get('lead_days', S.LEAD_DAYS)); pf = P.get('priority_first') or []
    CAP = S.capacity_of(P); CAP.pop('plan_method', None); CAP.pop('manual_days', None)
    from concurrent.futures import ThreadPoolExecutor        # each solve runs its searches in its own processes (a full pool
    # each: measured 20 s against 55 s with the cores split between the four, W49 in the cloud)
    with ThreadPoolExecutor(len(AUTO_METHODS)) as ex:
        fut = {m: ex.submit(S.solve, orders, need, rate, start_d, S.weights_of(dict(P, plan_method=m)), pf, cap, short, mo_of,
                            lambda *a: None, ld, plan_method=m, **CAP) for m in AUTO_METHODS}
        reps = {m: f.result() for m, f in fut.items()}
    units = M.unit_sets(S.make_sets(orders, need, pf, ld, CAP['cb_own']), mo_of)
    Pu = S.Problem(units, S.set_vectors(units, rate), start_d, (1, 1, 1), cap, short, per_day_units=CAP['per_day_units'],
                   week_end=CAP['week_end'], week_priority=CAP['week_priority'])
    last = max([len(r['per_day']) for r in reps.values()] + [bisect.bisect_right(Pu.dates, CAP['week_end']) if CAP['week_end'] else 0])
    days = [dict(date=str(Pu.dates[d]), label=S.label(Pu.dates[d]), limit=Pu.day_units(d),
                 in_week=not CAP['week_end'] or Pu.dates[d] <= CAP['week_end']) for d in range(last + EXTRA_DAYS)]
    methods = {m: dict(layout=M.layout_of(r['sched'], r['per_day']), summary=summary(r), kpis=r['kpis'], per_day=r['per_day'])
               for m, r in reps.items()}
    sums = {m: v['summary'] for m, v in methods.items()}
    out = dict(params=dict(start_date=str(start_d), week_end=str(CAP['week_end']) if CAP['week_end'] else None, lead_days=ld,
                           per_day_units=CAP['per_day_units'], week_priority=CAP['week_priority'], cb_own=CAP['cb_own'],
                           capacity_overrides={str(k): v for k, v in sorted(cap.items())},
                           shortage=[[b, str(d)] for b, d in short]),
               days=days, lines=lines_of(Pu, units), methods=methods, best=best_of(sums), open_demand=od_info,
               weekly_plan={k: v for k, v in (P.get('_weekly_plan') or {}).items() if k in ('blocked', 'warnings')},
               units=units_json(units), rates=rates_json(rate), seconds=round(time.time() - T0, 1))
    tmp = os.path.join(W, SESSION + '.tmp')
    json.dump(out, open(tmp, 'w', encoding='utf-8', newline='\n'), default=str, separators=(',', ':'))
    os.replace(tmp, os.path.join(W, SESSION))
    print('done', out['seconds'], 's | best method', out['best'])


# ---------------------------------------------------------------- check
def check(W, layout):
    """Beda's layout against the stored session -> {ok, errors, warnings, issues, per_day, summary, compare}"""
    J = json.load(open(os.path.join(W, SESSION), encoding='utf-8'))
    p = J['params']
    cap = {_d(k): v for k, v in p['capacity_overrides'].items()}
    short = [(b, _d(d)) for b, d in p['shortage']]
    rep = M.evaluate(units_from(J['units']), rates_from(J['rates']), _d(p['start_date']), layout, cap, short,
                     p['per_day_units'], _d(p['week_end']), p['week_priority'])
    sm = summary(rep)
    return dict(ok=rep['ok'], errors=rep['errors'], warnings=rep['warnings'], issues=rep['issues'], per_day=rep['per_day'], summary=sm,
                compare=compare(sm, {m: v['summary'] for m, v in J['methods'].items()}))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'start' and len(sys.argv) == 3: return start(os.path.abspath(sys.argv[2]))
    if cmd == 'check' and len(sys.argv) == 5:
        out = check(os.path.abspath(sys.argv[2]), json.load(open(sys.argv[3], encoding='utf-8')))
        json.dump(out, open(sys.argv[4], 'w', encoding='utf-8', newline='\n'), default=str, separators=(',', ':'))
        return print('ok' if out['ok'] else f"{out['errors']} errors")
    sys.exit('usage: manual_session.py start <folder> | check <folder> <layout.json> <out.json>')


if __name__ == '__main__':      # Windows spawns worker processes for the method searches
    main()
