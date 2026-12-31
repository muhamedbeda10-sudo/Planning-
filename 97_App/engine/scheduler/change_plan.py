# A plan with something new in it (D253): a laser down, an urgent order. No Excel, nothing written but the answer:
#   python change_plan.py <folder>        <folder> = a what-if folder (sched_params.json with the scenario, input/, backlog_in.csv) and
#                                         running.json {layout {ISO day: rows}, first_day}: the plan as it stands (core/plan_change.py)
#   -> <folder>/change.json: two ways, each with its day layout, the orders whose last day changes, its numbers and each laser's day
#        keep    every order stays on its day but what must move (keep_plan.py)
#        again   the rest of the plan made again by the plan method
#      and the plan as it stands (`now`) to hold them against.
import datetime as dt, json, os, shutil, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import scheduler as S, manual as M, laser_down as LD, keep_plan as K, simulate
from manual_session import summary

BAD = lambda issues: [i for i in issues if i['level'] == M.ERROR]


def still(here, marked, asked=None):
    """(the marks of orders with something left, the orders marked just now with nothing left). here = the lines still to cut; asked = the
    lines marked in this change, as JSON gives them (None: all of them)"""
    now = set(marked) if asked is None else {S.plain_line(tuple(x)) for x in asked}
    return {m: d for m, d in marked.items() if m in here}, [m for m in marked if m not in here and m in now]


def run(W):
    T0 = time.time()
    P = json.load(open(os.path.join(W, 'sched_params.json'), encoding='utf-8-sig'))
    R = json.load(open(os.path.join(W, 'running.json'), encoding='utf-8')); PLAN = os.path.join(W, '_sim', 'plan')
    orders, need, start, rate, mo_of, info = simulate.rates_pass(W, P)
    laser = S.laser_of(P, PLAN, start); cap, short = S.scenario_args(P); ld = int(P.get('lead_days', S.LEAD_DAYS)); pf = P.get('priority_first') or []
    CAP = S.capacity_of(P)
    for k in ('plan_method', 'manual_days', 'urgent', 'fit', 'batch'): CAP.pop(k, None)
    marked = S.urgent_of(P); units = M.unit_sets(S.make_sets(orders, need, pf, ld, CAP['cb_own']), mo_of)
    lines = {M.line_of(u) for u in units}; urgent = [(ln, marked[S.plain_line(ln)]) for ln in sorted(lines) if S.plain_line(ln) in marked]
    # an order marked in an earlier change that is cut by now is over; one marked now must have something left
    marked, gone = still({S.plain_line(ln) for ln in lines}, marked, R.get('asked'))
    if gone: raise SystemExit('Nothing is left to cut of ' + ', '.join(f'{m} {mo or so}' for m, so, mo in gone))
    Q = S.Problem(units, S.set_vectors(units, rate), start, cap, short, per_day_units=CAP['per_day_units'], week_end=CAP['week_end'], week_priority=CAP['week_priority'], laser=laser)
    layouts = dict(keep=K.change(Q, units, R['layout'], dt.date.fromisoformat(R['first_day']), urgent))
    rep = S.solve(orders, need, rate, start, pf, cap, short, mo_of, lambda *a: None, ld, plan_method=S.DEFAULT_METHOD, laser=laser, urgent=marked, **CAP)
    layouts['again'] = M.layout_of(rep['sched'], rep['per_day'])
    due = {}
    for u in units:
        if u['due_min']: due[M.line_of(u)] = max(due.get(M.line_of(u), u['due_min']), u['due_min'])
    first = R['first_day']; now = {d: v for d, v in R['layout'].items() if not d or d >= first}
    out = dict(first_day=first, week_end=str(CAP['week_end']) if CAP['week_end'] else None, orders=len(lines), urgent=[dict(zip(('model', 'so', 'mo'), ln), day=str(d)) for ln, d in urgent],
               laser_down=laser.info() if laser else None, open_demand=info, ways={})
    scheds = {}
    for k, lay in layouts.items():
        r = M.evaluate(units, rate, start, lay, cap, short, CAP['per_day_units'], CAP['week_end'], CAP['week_priority'], mo_of, laser)
        ch = K.orders(now, lay, due, out['week_end'], urgent)
        out['ways'][k] = dict(ok=r['ok'], errors=[i['text'] for i in BAD(r['issues'])], layout=lay, summary=summary(r), per_day=r['per_day'], last_day=r['kpis'].get('last_day') or max(lay),
                              orders=ch, later=sum(1 for x in ch if (x['days'] or 0) > 0), sooner=sum(1 for x in ch if (x['days'] or 0) < 0), late_orders=sum(1 for x in ch if x['late']))
        scheds[k] = r
    # the lasers' days as the plan stands, to set the two ways against: its own units, the lasers that were down in it, nothing marked now
    had = {K._line(r) for rows in now.values() for r in rows}; old = [u for u in units if M.line_of(u) in had]
    had_down = S.laser_of(dict(P, scenario=dict(P.get('scenario') or {}, laser_down=R.get('down') or [])), PLAN, start)
    if old:
        was = S.Problem(old, S.set_vectors(old, rate), start, cap, short, per_day_units=CAP['per_day_units'], week_end=CAP['week_end'], week_priority=CAP['week_priority'], laser=had_down)
        scheds = dict(now=M.evaluate(old, rate, start, K.change(was, old, R['layout'], dt.date.fromisoformat(first)), cap, short, CAP['per_day_units'], CAP['week_end'], CAP['week_priority'], mo_of, had_down), **scheds)
    out['lasers'] = lasers(P, PLAN, dict.fromkeys(layouts, laser) | dict(now=had_down), scheds)
    shutil.rmtree(os.path.join(W, '_sim'), ignore_errors=True)
    out['seconds'] = round(time.time() - T0, 1)
    tmp = os.path.join(W, 'change.json.tmp')
    json.dump(out, open(tmp, 'w', encoding='utf-8', newline='\n'), default=str, separators=(',', ':')); os.replace(tmp, os.path.join(W, 'change.json'))
    print('done', out['seconds'], 's')


def lasers(P, PLAN, laser, reps):
    """{way, and now = as the plan stands: [{date, laser, name, minutes, sheets, down}]}, as the build shares a day between the lasers up that day; an error is said, the answer stands"""
    with simulate._in_plan(PLAN):
        try:
            import pandas as pd, laser_days as LY, nest_preview as NV
            L = pd.read_pickle(os.path.join(PLAN, 'L.pkl')); out = {}
            for k, r in reps.items():
                date = {x['day']: str(x['date']) for x in r['per_day']}
                _, rows, nocut, _ = LY.share(NV.day_rows(L, r['sched']), LD.plant(P), LD.down_by_day(laser[k].wins, date) if laser[k] else None)
                out[k] = dict(days=[dict(x, date=date[x['day']]) for x in rows], not_cut=nocut)
            return out
        except Exception as e:          # noqa: BLE001 - the days stand without the hours; the page says what failed
            return dict(error=f'{type(e).__name__}: {e}')


if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit('usage: change_plan.py <folder>')
    run(os.path.abspath(sys.argv[1]))
