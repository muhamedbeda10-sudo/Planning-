"""P1 verification matrix (Beda 03-12: "the plan is correct per day, and every option does what it promises").

Every plan method x order priority x backlog (with the app's backlog_in.csv / without it, when the folder has one) on a
plan folder's own inputs (sched_params.json, input/, _run/plan/L.pkl); each build range is checked on every schedule
(the range only cuts the same schedule, D082). The checks use the final days only, not the scheduler's own numbers:
  cap        <= the day's units of each assembly (per_day_units, 30 of CF / TC / TN / CB by default, D074)
  tn_tc      TN and TC of one line on the same day, as many pairs as the line has (D074; AR goes with TC, MB with TN
             inside those assemblies)
  late       a set after its cut due (oven - 4) only when every day up to its due was full for one of its assemblies
             (the first class - mostly past due already - is held by 'backlog')
  backlog    the first class (balances / backlog, oldest first; the week with week_first): no first-class set is on a
             later day while an earlier day had room for it after the older ones (D069 / D089)
  week       no set due in the week after the week end while a week day has room for it; the overflow the scheduler
             reports = the units after the week end (D075)
  totals     units planned = units open, per model + SO + assembly
  determ     the same inputs give the same schedule (run twice)
  ranges     every build range (week / all / first 1 / first 3 / one date): the right days, built + not built =
             everything (make_demand's own workshop_days / not_built, read from its source)
  method     as_file: an on-time set has no free day later before its due (as late as it can); by_model: (model,
             day) pieces at most as_file's + 5% (a day end can cut one model's group); complete_sets: best 'sets'
             score, least_scrap: best 'sheets' score of the four methods (SKIP when its peers were not run)

  python verify_plan.py <plan folder>[::<demand file>] ... [--workers N] [--methods as_file,by_model]
         [--priority backlog_first] [--out verify_report.json]
  e.g.   python verify_plan.py ../../../90_Plans/<W49 plan> "../../../90_Plans/<W49 plan>::input/pLAN 1.xlsx"
  -> a pass / fail table on stdout and the rows in --out; exit 0 = every check passed (SKIP counts as passed).
Nothing in a plan folder is changed. Heavy (complete_sets / least_scrap search every seed): Beda's PC / laptop."""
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
    """-> P, {backlog variant: orders}, need, start, rate. OD.backlog runs on a scratch copy of the backlog files (it
    writes backlog_conflicts.csv and balance_trimmed.csv: build outputs that stay as the build left them)."""
    import shutil, tempfile
    with open(os.path.join(folder, 'sched_params.json'), encoding='utf-8-sig') as f: P = json.load(f)
    if demand_file:
        P.pop('weekly_plan_file', None); P.pop('weekly_sheet', None); P['demand_file'] = demand_file
    orders, need, start = S.load_inputs(P, folder)
    variants = {'without': orders}                      # OD.backlog returns a new list, the workbook's orders stay
    with tempfile.TemporaryDirectory() as tmp:
        for n in ('backlog_in.csv', 'backlog_pieces_in.csv'):
            if os.path.exists(os.path.join(folder, n)): shutil.copy(os.path.join(folder, n), tmp)
        withb, _, info = OD.backlog(tmp, orders, start)
    if info.get('backlog_rows'): variants = {'with': withb, **variants}
    else: variants = {'none': withb}                    # no app backlog: one variant (the workbook balances stay)
    return P, variants, need, start, S.read_rates(os.path.join(folder, '_run', 'plan'))


def solve(P, orders, need, start, rate, method, priority, workers):
    """-> (Problem, days) exactly as solve() makes them"""
    cap, short = S.scenario_args(P); C = S.capacity_of(P)
    sets = S.make_sets(orders, need, P.get('priority_first') or [], int(P.get('lead_days', S.LEAD_DAYS)), C['cb_own'])
    Pr = S.Problem(sets, S.set_vectors(sets, rate), start, S.weights_of(dict(P, plan_method=method)), cap, short, per_day_units=C['per_day_units'],
                   week_end=C['week_end'], week_priority=priority, method=method)
    days = S.optimise(Pr, lambda *a: None, workers)['days']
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


def has_room(Pr, load, U, s, d):
    """set s may go on day d and every one of its assemblies still has a free unit there"""
    return Pr.allowed(s, d) and all(load[d][a] < U[d][a] for a in Pr.SA[s])


def c_late(Pr, days):
    load = [Counter(a for s in ss for a in Pr.SA[s]) for ss in days]; U = [Pr.day_units(d) for d in range(len(days))]
    bad = []
    for s in late_sets(Pr, days):
        if Pr.is_first(s): continue
        last = Pr.due_index(Pr.S[s]['due_min'])
        free = [d for d in range(0, min(last, len(days) - 1) + 1)
                if has_room(Pr, load, U, s, d)]
        if free: bad.append((s, free[0]))
    return [f'{len(bad)} sets after their cut due while a day before it had room (e.g. {Pr.S[bad[0][0]]["model"]}, '
            f'room on {Pr.dates[bad[0][1]]})'] if bad else []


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
        free = [d for d in range(D) if has_room(Pr, load, U, s, d)]
        if free: bad.append((s, free[0]))
        for a in Pr.SA[s]: load[D][a] += 1
    return [f'{len(bad)} first-class sets later than a day with room (e.g. {Pr.S[bad[0][0]]["model"]} '
            f'{Pr.dates[got[bad[0][0]]]}, room on {Pr.dates[bad[0][1]]})'] if bad else []


def c_week(Pr, days, orders):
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
    after = sum(sum(o['open'].values()) for o in orders) - sum(len(Pr.SA[s]) for d, ss in enumerate(days)
                                                                if Pr.dates[d] <= Pr.week_end for s in ss)    # open - in the week
    said = sum(r['units'] for r in report_of(Pr, days, orders)['overflow'])
    if after != said: out.append(f'overflow reported {said} units, after the week end {after}')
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
    """-> problems, or None = SKIP (the methods it compares with were not run)"""
    m = Pr.method; out = []
    if m == 'as_file':           # as late as it can: no free day after its day and up to its due
        load = [Counter(a for s in ss for a in Pr.SA[s]) for ss in days]; U = [Pr.day_units(d) for d in range(len(days))]
        early = []
        for d, ss in enumerate(days):
            for s in ss:
                last = Pr.due_index(Pr.S[s]['due_min'])
                if Pr.is_first(s) or s in Pr.late_set or last is None or d >= last: continue
                if any(Pr.allowed(s, e) and all(load[e][a] < U[e][a] for a in Pr.SA[s]) for e in range(d + 1, min(last, len(days) - 1) + 1)):
                    early.append(s)
        if early: out.append(f'{len(early)} sets earlier than needed (a later day up to the due had room)')
    if m == 'by_model':
        if 'as_file' not in peers: return None
        if peers[m]['pieces'] > peers['as_file']['pieces'] * 1.05:     # day ends cut a model group: +-1 is not a failure
            out.append(f"{peers[m]['pieces']} model-day pieces > as_file {peers['as_file']['pieces']} + 5%")
    k = {'complete_sets': 1, 'least_scrap': 2}.get(m)
    if k is not None:
        if set(peers) != set(S.PLAN_METHODS): return None
        o = peers[m]['obj']; best = min(p['obj'][k] for p in peers.values())
        if o[k] > best + 1e-6: out.append(f"{('sets', 'sheets')[k - 1]} score {o[k]:.2f} > best {best:.2f}")
    return out


def status(v):
    return 'SKIP' if v is None else 'PASS' if not v else 'FAIL'


def run(folder, methods, priorities, workers, demand_file=None):
    P, variants, need, start, rate = load(folder, demand_file)
    plan = os.path.basename(folder.rstrip('/\\')) + (f' ({os.path.basename(demand_file)})' if demand_file else ''); rows = []
    for bl, orders in variants.items():
        for pr in priorities:
            done = {}
            for m in methods:
                key = dict(plan=plan, backlog=bl, method=m, priority=pr)
                try:
                    t = time.perf_counter(); Pr, days = solve(P, orders, need, start, rate, m, pr, workers); sec = time.perf_counter() - t
                    _, again = solve(P, orders, need, start, rate, m, pr, workers)
                    done[m] = (Pr, days, again, sec)
                except (Exception, SystemExit) as e:          # one schedule that cannot be made is a FAIL row
                    rows.append(dict(key, days=0, late_sets=0, seconds=0, measures={}, checks={c: 'FAIL' for c in CHECKS},
                                     problems={'solve': [f'{e.__class__.__name__}: {e}']}))
            peers = {m: dict(obj=Pr.objectives(days), pieces=pieces(Pr, days)) for m, (Pr, days, _, _) in done.items()}
            for m, (Pr, days, again, sec) in done.items():
                res = dict(cap=c_cap(Pr, days), tn_tc=c_tn_tc(Pr, days), late=c_late(Pr, days), backlog=c_backlog(Pr, days),
                           week=c_week(Pr, days, orders), totals=c_totals(Pr, days, orders),
                           determ=[] if again == days else ['two runs gave different schedules'],
                           ranges=c_ranges(Pr, days, orders), method=c_method(Pr, days, peers))
                rows.append(dict(plan=plan, backlog=bl, method=m, priority=pr, days=len(days), late_sets=len(late_sets(Pr, days)),
                                 seconds=round(sec, 1), measures=dict(zip(('delivery', 'sets', 'sheets'), (round(x, 2) for x in peers[m]['obj']))),
                                 checks={c: status(v) for c, v in res.items()},
                                 problems={c: v for c, v in res.items() if v}))
    return rows


def table(rows):
    head = ['plan', 'backlog', 'method', 'priority', 'days', 'late', 's', 'sets', 'sheets'] + list(CHECKS)
    lines = [' | '.join(head), ' | '.join('---' for _ in head)]
    for r in rows:
        lines.append(' | '.join([r['plan'][-30:], r['backlog'], r['method'], r['priority'], str(r['days']), str(r['late_sets']), str(r['seconds']),
                                 str(r['measures'].get('sets', '-')), str(r['measures'].get('sheets', '-'))]
                                + [r['checks'][c] for c in CHECKS]))
    for r in rows:
        for c, v in r['problems'].items():
            lines.append(f"  {r['plan'][-30:]} {r['backlog']}/{r['method']}/{r['priority']} {c}: " + ' | '.join(v[:3]))
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('folders', nargs='+')
    ap.add_argument('--workers', type=int, default=None)
    ap.add_argument('--methods', default=','.join(S.PLAN_METHODS))
    ap.add_argument('--priority', default=','.join(S.WEEK_PRIORITY))
    ap.add_argument('--out', default='verify_report.json')
    ap.add_argument('--demand-file', default=None, help='the demand file instead of the weekly plan, for every folder')
    a = ap.parse_args(argv)
    want = dict(methods=a.methods.split(','), priority=a.priority.split(','))
    for k, v in want.items():
        bad = [x for x in v if x not in CHOICES[k]]
        if bad: ap.error(f'unknown {k}: {bad} (choose from {list(CHOICES[k])})')
    methods = [m for m in S.PLAN_METHODS if m in want['methods']]       # as_file first: the others compare with it
    rows = []
    for f in a.folders:
        folder, _, demand = f.partition('::')
        rows += run(os.path.abspath(folder), methods, want['priority'], a.workers, demand or a.demand_file)
    with open(a.out, 'w', encoding='utf-8') as fh: json.dump(rows, fh, indent=1, default=str)
    print(table(rows))
    ok = bool(rows) and all(v != 'FAIL' for r in rows for v in r['checks'].values())
    print('VERIFY', 'PASS' if ok else 'FAIL', f'({len(rows)} schedules, {len(rows) * len(CHECKS)} checks)')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
