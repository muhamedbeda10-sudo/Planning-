"""P1 verification matrix (Beda 03-12: "the plan is correct per day, and every option does what it promises").

Every plan method x order priority on a plan folder's own inputs (sched_params.json, input/, backlog_in.csv,
_run/plan/L.pkl), each schedule checked against the hard rules by code written apart from the scheduler:
  cap        <= the day's units of each assembly (30 of CF / TC / TN / CB, D074)
  tn_tc      TN and TC of one line on the same day, as many pairs as the line has (D074)
  late       no set after its cut due (oven - 4) unless the scheduler proved the room before the due was short (the
             first class - mostly past due already - is held to its first-fit day by 'backlog')
  backlog    the first class (balances / backlog, oldest first; the week with week_first): no first-class set is on a
             later day while an earlier day had room for it after the older ones (D069 / D089: a newer set never takes
             room an older one could use)
  week       no set due in the week cut after the week end while a day of the week still has room for all its
             assemblies (D075)
  totals     units planned = units open, per model + SO + assembly
  determ     the same inputs give the same schedule (run twice)
  ranges     every build range (week / all / first 1 / first 3 / one date): the right days, built + not built =
             everything (make_demand's own workshop_days / not_built, read from its source)
  method     as_file: each on-time set on its latest feasible day; by_model: no more (model, day) pieces than as_file;
             complete_sets: best 'sets' score; least_scrap: best 'sheets' score (of the four methods, same priority)

  python verify_plan.py <plan folder> [<plan folder> ...] [--workers N] [--methods as_file,by_model] [--priority backlog_first]
         [--demand-file "input/pLAN 1.xlsx"]  (the demand file instead of the weekly plan: the pLAN1 case)
  -> a pass / fail table on stdout and verify_report.json in each folder; exit 0 = every check passed.
Heavy (complete_sets / least_scrap search every seed): run it on Beda's PC / laptop, not the cloud."""
import argparse, datetime as dt, json, os, sys, time
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault('ATC_ENGINE', os.path.dirname(HERE))
import scheduler as S, open_demand as OD          # noqa: E402

CHOICES = dict(methods=S.PLAN_METHODS, priority=S.WEEK_PRIORITY)


def _build_range_functions():
    """make_demand.py's workshop_days / not_built (the build-range code under test), taken from its source without
    running its top level (that pins a _scheduler copy next to it)"""
    import ast, types
    src = open(os.path.join(HERE, 'make_demand.py'), encoding='utf-8').read()
    keep = [n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name in ('workshop_days', 'not_built')]
    ns = {}; exec(compile(ast.Module(body=keep, type_ignores=[]), 'make_demand.py', 'exec'), ns)
    return types.SimpleNamespace(**ns)


MD = _build_range_functions()

CHECKS = ('cap', 'tn_tc', 'late', 'backlog', 'week', 'totals', 'determ', 'ranges', 'method')
RANGES = ({'mode': 'week'}, {'mode': 'all'}, {'mode': 'first', 'n': 1}, {'mode': 'first', 'n': 3}, {'mode': 'dates'})


def load(folder, demand_file=None):
    with open(os.path.join(folder, 'sched_params.json'), encoding='utf-8-sig') as f: P = json.load(f)
    if demand_file:
        P.pop('weekly_plan_file', None); P.pop('weekly_sheet', None); P['demand_file'] = demand_file
    orders, need, start = S.load_inputs(P, folder)
    keep = os.path.join(folder, 'backlog_conflicts.csv')       # a build output the app records: never changed here
    old = open(keep, 'rb').read() if os.path.exists(keep) else None
    st = os.stat(keep) if old is not None else None
    try:
        orders, _, _ = OD.backlog(folder, orders, start)
    finally:
        if old is None:
            if os.path.exists(keep): os.remove(keep)
        else:
            with open(keep, 'wb') as f: f.write(old)
            os.utime(keep, ns=(st.st_atime_ns, st.st_mtime_ns))
    rate = S.read_rates(os.path.join(folder, '_run', 'plan'))
    return P, orders, need, start, rate


def solve(P, orders, need, start, rate, method, priority, workers):
    """-> (Problem, days) exactly as solve() makes them"""
    cap, short = S.scenario_args(P); C = S.capacity_of(P)
    sets = S.make_sets(orders, need, P.get('priority_first') or [], int(P.get('lead_days', S.LEAD_DAYS)), C['cb_own'])
    Pr = S.Problem(sets, S.set_vectors(sets, rate), start, S.weights_of(dict(P, plan_method=method)), cap, short, per_day_units=C['per_day_units'],
                   week_end=C['week_end'], week_priority=priority, method=method)
    days = Pr.fill(S.optimise(Pr, lambda *a: None, workers)['order'])
    S.hard_checks(Pr, days)                   # the scheduler's own guard too (raises -> a FAIL row)
    return Pr, days


# ---------------------------------------------------------------- the checks (each -> list of problems, empty = pass)
def c_cap(Pr, days):
    out = []
    for d, ss in enumerate(days):
        n = Counter(a for s in ss for a in Pr.SA[s]); U = Pr.day_units(d)
        out += [f'{Pr.dates[d]} {a} {n[a]} > {U[a]}' for a in n if n[a] > U[a]]
    return out


def c_tn_tc(Pr, days):
    tn, tc = defaultdict(Counter), defaultdict(Counter)
    for d, ss in enumerate(days):
        for s in ss:
            x = Pr.S[s]; k = (x['model'], x['so'], x['mo'])
            if 'TN' in Pr.SA[s]: tn[k][d] += 1
            if 'TC' in Pr.SA[s]: tc[k][d] += 1
    out = []
    for k in set(tn) | set(tc):
        same = sum(min(tn[k][d], tc[k][d]) for d in tn[k])
        want = min(sum(tn[k].values()), sum(tc[k].values()))
        if same != want: out.append(f'{k[0]} {k[1]}: {want - same} TN/TC pairs on different days')
    return out


def c_late(Pr, days):
    bad = [s for s in late_sets(Pr, days) if s not in Pr.late_set and not Pr.is_first(s)]    # the first class: checked by c_backlog
    return [f'{len(bad)} sets after their cut due although there was room (e.g. {Pr.S[bad[0]]["model"]})'] if bad else []


def c_backlog(Pr, days):
    """first fit as a property of the final days: a first-class set on day D found, on every earlier day, one of its
    assemblies already full with first-class sets before it in the order (oldest first) - else it took a later day while
    an older-first room was free, or a newer set took the room it needed"""
    first = sorted([s for s in range(len(Pr.S)) if Pr.is_first(s)], key=lambda s: (Pr.okey[s], s))
    got = {s: d for d, ss in enumerate(days) for s in ss}
    U = [Pr.day_units(d) for d in range(len(days))]
    load = defaultdict(Counter); bad = []
    for s in first:                                   # load = first-class sets before s, on their final days
        D = got[s]
        free = [d for d in range(D) if Pr.allowed(s, d) and all(load[d][a] < U[d][a] for a in Pr.SA[s])]
        if free: bad.append((s, free[0]))
        for a in Pr.SA[s]: load[D][a] += 1
    return [f'{len(bad)} first-class sets later than a day with room (e.g. {Pr.S[bad[0][0]]["model"]} '
            f'{Pr.dates[got[bad[0][0]]]}, room on {Pr.dates[bad[0][1]]})'] if bad else []


def c_week(Pr, days):
    if not Pr.week_end: return []
    load = [Counter(a for s in ss for a in Pr.SA[s]) for ss in days]; U = [Pr.day_units(d) for d in range(len(days))]
    inweek = [d for d in range(len(days)) if Pr.dates[d] <= Pr.week_end]
    out = []
    for d, ss in enumerate(days):
        if Pr.dates[d] <= Pr.week_end: continue
        for s in ss:
            due = Pr.S[s]['due_min']
            if due and due > Pr.week_end: continue          # due after the week: may be cut after it (as_file does)
            free = [e for e in inweek if Pr.allowed(s, e) and all(load[e][a] < U[e][a] for a in Pr.SA[s])]
            if free: out.append(f'{Pr.S[s]["model"]} on {Pr.dates[d]} after the week end, room on {Pr.dates[free[0]]}')
    return out[:5] + ([f'... {len(out) - 5} more'] if len(out) > 5 else [])


def c_totals(Pr, days, orders):
    got = Counter()
    for ss in days:
        for s in ss:
            for a in Pr.SA[s]: got[(Pr.S[s]['model'], Pr.S[s]['so'], a)] += 1
    want = Counter()
    for o in orders:
        for a, n in o['open'].items(): want[(o['model'], o['so'], a)] += n
    diff = {k: got[k] - want[k] for k in set(got) | set(want) if got[k] != want[k]}
    return [f'{len(diff)} lines planned != open (e.g. {next(iter(diff.items()))})'] if diff else []


def report_of(Pr, days, orders):
    """the scheduler's own report (sched by day label, kpis), as make_demand.py gets it"""
    return S.report(Pr, days, orders, Pr.objectives(days), lambda m, s: '-')


def c_ranges(Pr, days, orders):
    rep = report_of(Pr, days, orders)
    DATE = {x['day']: x['date'] for x in rep['per_day']}
    labels = list(rep['sched']); total = sum(u['units'] for v in rep['sched'].values() for u in v)
    wk = rep['kpis'].get('week_end'); inweek = [d for d in labels if not wk or DATE[d] <= wk]
    if not labels: return []
    out = []
    for BD in RANGES:
        if BD['mode'] == 'dates': BD = dict(mode='dates', dates=[str(DATE[labels[min(1, len(labels) - 1)]])])
        built = MD.workshop_days(rep, DATE, BD)
        want = {'week': inweek, 'all': labels, 'first': inweek[:BD.get('n', 0)],
                'dates': [d for d in labels if str(DATE[d]) in set(BD.get('dates', []))]}[BD['mode']]
        if built != want: out.append(f'{BD}: days {built} != {want}')
        b = sum(u['units'] for d in built for u in rep['sched'][d])
        o = sum(r['units'] for r in MD.not_built(rep, DATE, built))
        if b + o != total: out.append(f'{BD}: built {b} + not built {o} != {total}')
    return out


def pieces(Pr, days):
    """(model, day) pieces: how scattered the models are"""
    return len({(Pr.S[s]['model'], d) for d, ss in enumerate(days) for s in ss})


def late_sets(Pr, days):
    return [s for d, ss in enumerate(days) for s in ss if Pr.S[s]['due_min'] and Pr.dates[d] > Pr.S[s]['due_min']]


def c_method(Pr, days, peers):
    m = Pr.method; out = []
    got = {s: d for d, ss in enumerate(days) for s in ss}
    if m == 'as_file':
        off = [s for s in got if not Pr.is_first(s) and s not in Pr.late_set and got[s] != Pr.LF[s]]
        if off: out.append(f'{len(off)} on-time sets not on their latest feasible day')
    if m == 'by_model' and 'as_file' in peers and peers[m]['pieces'] > peers['as_file']['pieces']:
        out.append(f"{peers[m]['pieces']} model-day pieces > as_file {peers['as_file']['pieces']}")
    o = peers[m]['obj']; k = {'complete_sets': 1, 'least_scrap': 2}.get(m)
    if k is not None:
        best = min([o[k]] + [p['obj'][k] for p in peers.values()])        # every method of this priority
        if o[k] > best + 1e-6: out.append(f"{('sets', 'sheets')[k - 1]} score {o[k]:.2f} > best {best:.2f}")
    return out


def run(folder, methods, priorities, workers, demand_file=None):
    P, orders, need, start, rate = load(folder, demand_file)
    plan = os.path.basename(folder.rstrip('/\\')); rows = []
    for pr in priorities:
        done = {}
        for m in methods:
            try:
                t = time.perf_counter(); Pr, days = solve(P, orders, need, start, rate, m, pr, workers); sec = time.perf_counter() - t
                _, again = solve(P, orders, need, start, rate, m, pr, workers)
                done[m] = (Pr, days, again, sec)
            except (Exception, SystemExit) as e:          # one schedule that cannot be made is a FAIL row, not a lost run
                rows.append(dict(plan=plan, method=m, priority=pr, days=0, late_sets=0, seconds=0,
                                 checks={c: 'FAIL' for c in CHECKS}, problems={'solve': [f'{e.__class__.__name__}: {e}']}))
        peers = {m: dict(obj=Pr.objectives(days), pieces=pieces(Pr, days)) for m, (Pr, days, _, _) in done.items()}
        for m, (Pr, days, again, sec) in done.items():
            res = dict(cap=c_cap(Pr, days), tn_tc=c_tn_tc(Pr, days), late=c_late(Pr, days), backlog=c_backlog(Pr, days),
                       week=c_week(Pr, days), totals=c_totals(Pr, days, orders),
                       determ=[] if again == days else ['two runs gave different schedules'],
                       ranges=c_ranges(Pr, days, orders), method=c_method(Pr, days, peers))
            rows.append(dict(plan=plan, method=m, priority=pr, days=len(days), late_sets=len(late_sets(Pr, days)), seconds=round(sec, 1),
                             checks={c: ('PASS' if not v else 'FAIL') for c, v in res.items()},
                             problems={c: v for c, v in res.items() if v}))
    with open(os.path.join(folder, 'verify_report.json'), 'w', encoding='utf-8') as f:
        json.dump(rows, f, indent=1, default=str)
    return rows


def table(rows):
    head = ['plan', 'method', 'priority', 'days', 'late', 's'] + list(CHECKS)
    lines = [' | '.join(head), ' | '.join('---' for _ in head)]
    for r in rows:
        lines.append(' | '.join([r['plan'][-22:], r['method'], r['priority'], str(r['days']), str(r['late_sets']), str(r['seconds'])]
                                + [r['checks'][c] for c in CHECKS]))
    for r in rows:
        for c, v in r['problems'].items():
            lines.append(f"  {r['method']}/{r['priority']} {c}: " + ' | '.join(v[:3]))
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('folders', nargs='+')
    ap.add_argument('--workers', type=int, default=None)
    ap.add_argument('--methods', default=','.join(S.PLAN_METHODS))
    ap.add_argument('--priority', default=','.join(S.WEEK_PRIORITY))
    ap.add_argument('--demand-file', default=None)
    a = ap.parse_args(argv)
    want = dict(methods=a.methods.split(','), priority=a.priority.split(','))
    for k, v in want.items():
        bad = [x for x in v if x not in CHOICES[k]]
        if bad: ap.error(f'unknown {k}: {bad} (choose from {list(CHOICES[k])})')
    methods = [m for m in S.PLAN_METHODS if m in want['methods']]       # as_file first: the others compare with it
    rows = []
    for f in a.folders:
        rows += run(os.path.abspath(f), methods, want['priority'], a.workers, a.demand_file)
    print(table(rows))
    ok = bool(rows) and all(v == 'PASS' for r in rows for v in r['checks'].values())
    print('VERIFY', 'PASS' if ok else 'FAIL', f'({len(rows)} schedules, {len(rows) * len(CHECKS)} checks)')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
