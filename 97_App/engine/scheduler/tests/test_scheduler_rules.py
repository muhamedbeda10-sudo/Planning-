# Tests of the D074 scheduler rules (99_Scripts/tx/scheduler/scheduler.py):
#   determinism (D035)  the same inputs give a byte-identical schedule in separate processes, with PYTHONHASHSEED varied
#   TN + TC same day    a tank (TN) and its top cover (TC) of one model + SO + MO line, given on different weekly-plan days,
#                       are cut on the same day (the later one pulled forward); never split by the day fill
#   30 per assembly     D074: at most 30 units of each of CF / TC / TN / CB per day (the only limit; no sheets / hours),
#                       days filled to 30 where the demand allows; per_day_units per assembly ({"default": 30, "CB": 20});
#                       capacity_overrides per date (0 = holiday, an omitted assembly uses per_day_units)
#   week (D075)         week_end -> week_capacity, overflow listed; backlog / balance (class 0) first whatever the due date
#   backlog (D076)      open_demand.backlog: backlog_in.csv merge (workbook wins, TN+TC pair, conflicts file), pieces cut ahead
#   lead (D067)         cutting due = oven date - lead_days (4), a Friday due -> Thursday
#   python tests/test_scheduler_rules.py          exit code 0 = pass; pytest runs the test_* functions (ADRs 0011, 0012, 0013)
import datetime as dt, hashlib, json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import scheduler as S

D0 = dt.date(2026, 12, 3)


def case():
    """weekly-plan-like orders: balances, TN / TC of one MO on different days, mixed sets, a CB-only order."""
    O = []
    def o(m, so, mo, op, due, kind='day'):
        O.append(dict(model=m, so=so, mo=mo, open=op, due_given=due, kind=kind, src='test', row=len(O) + 1))
    o('M1', 'S1', 'MO1', {'TN': 6}, D0 + dt.timedelta(days=2))                   # tank on Sat
    o('M1', 'S1', 'MO1', {'TC': 6}, D0 + dt.timedelta(days=5))                   # its top cover on Tue -> same day as TN
    o('M1', 'S1', 'MO1', {'CF': 6, 'CB': 6}, D0 + dt.timedelta(days=3))
    o('M2', 'S2', 'MO2', {'CF': 25, 'TC': 25, 'TN': 25, 'CB': 25}, D0 + dt.timedelta(days=1))
    o('M3', 'S3', 'MO3', {'TN': 9, 'TC': 4}, D0 + dt.timedelta(days=4))          # 5 TN units whose TC was cut before
    o('M3', 'S3', 'MO3', {'TC': 3}, D0 + dt.timedelta(days=1), 'balance wk48')    # balance TC -> joins 3 of the TN units
    o('M4', 'S4', 'MO4', {'CB': 40}, D0 + dt.timedelta(days=6))
    o('M5', 'S5', 'MO5', {'CF': 30, 'TC': 30, 'TN': 30, 'CB': 30}, D0 + dt.timedelta(days=8))
    rate = {(m, a): {f'MS HR|{3.0 + i % 3}|1220x2440': 0.07 + 0.01 * i} for i, (m, a) in enumerate(
        [(m, a) for m in ('M1', 'M2', 'M3', 'M4', 'M5') for a in S.ASSY])}
    return O, rate


def run(params=None):
    O, rate = case(); P = params or {}
    cap, short = S.scenario_args(P)
    return S.solve(O, {}, rate, D0, (), cap, short, lambda m, s: '-', lambda *a: None, 4, **S.capacity_of(P))


def emit():          # child process: schedule as canonical JSON on stdout
    r = run()
    print(json.dumps(dict(sched=r['sched'], per_day=r['per_day'], kpis=r['kpis'], seed=r['seed']), sort_keys=True, default=str))


def per_day_units(sched):
    out = {}
    for day, v in sched.items():
        c = {a: 0 for a in S.ASSY}
        for u in v: c[u['assy']] += u['units']
        out[day] = c
    return out


def test_thirty_units_of_each_assembly_a_day():
    """ADR 0012: the only day limit is 30 units of each assembly (CF / TC / TN / CB) a day, with per-date overrides
    (0 = holiday); sheets are never a limit; a unit's tank (TN) and top cover (TC) are cut on the same day."""
    r = run()
    U = per_day_units(r['sched'])
    for day, c in U.items(): assert max(c.values()) <= 30, (day, c)
    days = list(U)
    for day in days[:-1]:        # every day but the last: at least one assembly at its target of 30
        assert max(U[day].values()) == 30, (day, U[day])
    # TN + TC of one line: units on the same day (pairs = possible pairs)
    for m, mo in (('M1', 'MO1'), ('M3', 'MO3')):
        tn = {d: sum(u['units'] for u in v if u['model'] == m and u['mo'] == mo and u['assy'] == 'TN') for d, v in r['sched'].items()}
        tc = {d: sum(u['units'] for u in v if u['model'] == m and u['mo'] == mo and u['assy'] == 'TC') for d, v in r['sched'].items()}
        same = sum(min(tn[d], tc[d]) for d in tn); want = min(sum(tn.values()), sum(tc.values()))
        assert same == want, (m, tn, tc)
    assert r['kpis']['tn_tc_joined'] == 9, r['kpis']['tn_tc_joined']          # M1 6 + M3 3
    # every open unit planned once (solve asserts it too)
    tot = {a: sum(c[a] for c in U.values()) for a in S.ASSY}
    assert tot == {'CF': 61, 'TC': 68, 'TN': 70, 'CB': 101}, tot
    # per assembly units + date overrides (holiday, one assembly lower; omitted assemblies keep per_day_units)
    d1, d2 = S.work_days_from(D0, 3)[1:3]
    P = dict(per_day_units={'default': 30, 'CB': 20}, capacity_overrides=[dict(date=str(d1), units={a: 0 for a in S.ASSY}),
                                                                           dict(date=str(d2), units={'TN': 12})])
    r2 = run(params=P); U2 = per_day_units(r2['sched']); k = list(U2)
    assert all(c['CB'] <= 20 for c in U2.values()), U2
    assert S.label(d1) not in U2 or not any(U2[S.label(d1)].values()), U2.get(S.label(d1))
    assert U2[S.label(d2)]['TN'] <= 12 and U2[S.label(d2)]['TC'] <= 12 and max(U2[S.label(d2)]['CF'], U2[S.label(d2)]['CB']) > 12, U2[S.label(d2)]
    assert r2['kpis']['per_day_units'] == {'CF': 30, 'TC': 30, 'TN': 30, 'CB': 20}
    try:
        S.scenario_args(dict(scenario=dict(capacity=[dict(date=str(d1), sheets=60)]))); raise AssertionError('sheets capacity accepted')
    except SystemExit: pass


def test_same_inputs_same_schedule():
    """ADR 0011: the same inputs give a byte-identical schedule in two fresh processes, with PYTHONHASHSEED varied (no
    random step, nothing that depends on the machine or its load)."""
    outs = []
    for seed in ('0', '4242'):
        p = subprocess.run([sys.executable, os.path.abspath(__file__), 'emit'], capture_output=True, text=True,
                           env=dict(os.environ, PYTHONHASHSEED=seed))
        assert p.returncode == 0, p.stderr[-1500:]
        outs.append(hashlib.sha256(p.stdout.encode()).hexdigest())
    assert outs[0] == outs[1], outs


def main():
    test_thirty_units_of_each_assembly_a_day()
    test_same_inputs_same_schedule()
    wk = week_and_backlog_order()
    bl = backlog_files()
    test_cutting_due_four_days_before_the_oven()
    print(f'PASS test_scheduler_rules (30/assembly/day, TN+TC same day (9 joined), per-assembly units + date overrides, '
          f'deterministic across processes + hash seeds; {wk}; {bl}; cutting due 4 days before the oven, Friday -> Thursday)')


def test_week_overflow_listed_backlog_first():
    """ADR 0012: each weekly plan is planned to finish inside its week, backlog first; what does not fit is listed as
    overflow, never spread silently; due dates set the order, never the day."""
    week_and_backlog_order()


def test_backlog_in_merge():
    """D076: backlog_in.csv merged into the open demand (the workbook wins, TN + TC kept a pair, conflicts listed), pieces
    cut ahead filtered out."""
    backlog_files()


def week_and_backlog_order():
    """D075 (ADR 0012): week_end -> week_capacity + overflow list (nothing silently spread); backlog / balance (class 0)
    first, even with a later due date than the week's own demand; due dates order, never place."""
    O, rate = case()
    O.append(dict(model='M9', so='S9', mo='MO9', open={'CF': 5, 'TC': 5, 'TN': 5, 'CB': 5}, due_given=D0 + dt.timedelta(days=20),
                  kind='backlog P_OLD', src='backlog', row=99))
    wend = S.work_days_from(D0, 2)[1]                       # 2 working days -> capacity 60 per assembly
    r = S.solve(O, {}, rate, D0, (), {}, [], lambda m, s: '-', lambda *a: None, 4,
                per_day_units=S.per_day_units_of(None), week_end=wend)
    k = r['kpis']; U = per_day_units(r['sched']); first = list(r['sched'])[0]
    assert k['week_end'] == str(wend) and k['week_working_days'] == 2 and k['week_capacity'] == {a: 60 for a in S.ASSY}, k
    tot = {a: sum(c[a] for c in U.values()) for a in S.ASSY}
    inweek = {a: sum(U[S.label(d)][a] for d in S.work_days_from(D0, 2) if S.label(d) in U) for a in S.ASSY}
    assert k['overflow_units'] == {a: tot[a] - inweek[a] for a in S.ASSY}, (k['overflow_units'], tot, inweek)
    assert sum(k['overflow_units'].values()) > 0 and not k['fits_in_week']
    assert sum(x['units'] for x in r['overflow']) == sum(k['overflow_units'].values())
    assert all(x['demand'] in ('backlog', 'this week') for x in r['overflow'])
    # class 0 (backlog, balance) on the first day although due later than every 'day' order
    d1 = [u for u in r['sched'][first]]
    assert {u['assy'] for u in d1 if u['model'] == 'M9'} == set(S.ASSY) and sum(u['units'] for u in d1 if u['model'] == 'M9') == 20, d1
    assert sum(u['units'] for u in d1 if u['model'] == 'M3' and u['assy'] == 'TC') >= 3, d1
    assert not any(x['model'] == 'M9' for x in r['overflow'])
    # CB on its own days: no CB unit is placed on a later day while an earlier day still had free CB capacity
    labels = list(U)
    for i, dl in enumerate(labels[:-1]):
        if U[dl]['CB'] < 30: assert all(U[x]['CB'] == 0 for x in labels[i + 1:]), U
    # week_first: the week's own demand first, backlog (class 0) fills what is left -> M9 backlog passes the week
    rw = S.solve(O, {}, rate, D0, (), {}, [], lambda m, s: '-', lambda *a: None, 4,
                 per_day_units=S.per_day_units_of(None), week_end=wend, week_priority='week_first')
    assert rw['kpis']['week_priority'] == 'week_first' and any(x['model'] == 'M9' and x['demand'] == 'backlog' for x in rw['overflow']), rw['overflow']
    try:
        S.solve(O, {}, rate, D0, (), {}, [], lambda m, s: '-', lambda *a: None, 4, week_priority='due'); raise AssertionError('bad week_priority accepted')
    except SystemExit: pass
    return f'week: capacity 60/assy, overflow {sum(k["overflow_units"].values())} units listed, backlog + balance first, CB fills free days, week_first setting'


def backlog_files():
    """D076 app contract: backlog_in.csv merged by open_demand.backlog (workbook wins, TN + TC pair, conflicts listed),
    backlog_pieces_in.csv -> cut_ahead for every line (ADR 0071): the pieces are cut whichever row plans their unit;
    those of a line this plan does not cut are counted apart (plan.py names them)."""
    import csv, tempfile, open_demand as OD
    wbk = [dict(model='M1', so='S1', mo='MO1', open={'TN': 6}, due_given=D0, kind='day', src='weekly', row=1),
           dict(model='M2', so='S2', mo='MO2', open={'CF': 10, 'CB': 10}, due_given=D0, kind='day', src='weekly', row=2),
           # D185: one row with the last week's balance AND new-week days: the backlog is compared with the balance only
           dict(model='M3', so='S3', mo='MO3', open={'CF': 5}, due_given=D0, kind='balance wk48', src='weekly', row=3),
           dict(model='M3', so='S3', mo='MO3', open={'CF': 8}, due_given=D0, kind='day', src='weekly', row=3)]
    rows = [('M7', 'S7', 'MO7', 'CF', 4, '2026-11-20', 'backlog P47'), ('M7', 'S7', 'MO7', 'TN', 4, '2026-11-25', 'backlog P47'),
            ('M7', 'S7', 'MO7', 'TC', 4, '', 'backlog P47'),
            ('M2', 'S2', 'MO2', 'CF', 10, '', 'backlog P47'),      # listed, same units -> nothing
            ('M2', 'S2', 'MO2', 'CB', 7, '', 'backlog P48'),       # listed, different -> conflict, workbook used
            ('M1', 'S1', 'MO1', 'TC', 6, '', 'backlog P48'),       # pair: the workbook lists the line's TN -> counts as listed
            ('M8', 'S8', 'MO8', 'CB', 3, '', 'backlog P48'),
            ('M3', 'S3', 'MO3', 'CF', 5, '', 'backlog P48')]      # = the workbook's balance (not 5 + 8) -> nothing
    with tempfile.TemporaryDirectory() as t:
        with open(os.path.join(t, 'backlog_in.csv'), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f); w.writerow(['model', 'so', 'mo', 'assy', 'open_units', 'source', 'due', 'kind'])
            for m, so, mo, a, n, due, kind in rows: w.writerow([m, so, mo, a, n, 'backlog', due, kind])
        with open(os.path.join(t, 'backlog_pieces_in.csv'), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f); w.writerow(['model', 'so', 'mo', 'assy', 'part_id', 'qty_cut_ahead', 'source_plan'])
            w.writerow(['M7', 'S7', 'MO7', 'TN', 'Tank side', 8, 'P47']); w.writerow(['M2', 'S2', 'MO2', 'CB', 'Base', 5, 'P48'])
            w.writerow(['M9', 'S9', 'MO9', 'CF', 'Lug', 2, 'P40']); w.writerow(['M7', 'S7', 'MO7', 'TC', 'Lid', 0, 'P47'])
        orders, ca, info = OD.backlog(t, [dict(o) for o in wbk], D0)
        conf = list(csv.DictReader(open(os.path.join(t, 'backlog_conflicts.csv'), encoding='utf-8')))
    added = [o for o in orders if o['src'] == 'backlog']
    assert [(o['kind'], o['model'], o['open']) for o in added] == [('backlog P47', 'M7', {'CF': 4, 'TN': 4, 'TC': 4}),
                                                                    ('backlog P48', 'M8', {'CB': 3})], added
    assert added[0]['due_given'] == dt.date(2026, 11, 20) and added[1]['due_given'] == D0
    assert orders[len(added):] == wbk                           # the week's own demand unchanged, after the backlog
    assert info['listed_in_workbook_same'] == 2 and info['conflicts'] == 2 and info['added_units'] == {'CF': 4, 'TC': 4, 'TN': 4, 'CB': 3}, info
    assert list(conf[0]) == ['plan_id', 'model', 'so', 'mo', 'assy', 'backlog_units', 'workbook_units', 'note'], conf
    assert {(c['plan_id'], c['model'], c['assy'], c['backlog_units'], c['workbook_units']) for c in conf} == {
        ('P48', 'M2', 'CB', '7', '10'), ('P48', 'M1', 'TC', '6', '0')}, conf
    assert ca == [dict(model='M2', so='S2', mo='MO2', assy='CB', part='Base', pieces=5, source_plan='P48'),          # the workbook lists the line
                  dict(model='M7', so='S7', mo='MO7', assy='TN', part='Tank side', pieces=8, source_plan='P47'),     # the backlog added it
                  dict(model='M9', so='S9', mo='MO9', assy='CF', part='Lug', pieces=2, source_plan='P40')], ca       # no line of this plan
    assert info['cut_ahead_pieces'] == 13 and info['cut_ahead_not_planned'] == 2, info
    # no files -> no backlog, orders unchanged
    with tempfile.TemporaryDirectory() as t:
        o2, ca2, i2 = OD.backlog(t, [dict(o) for o in wbk], D0)
    assert o2 == wbk and ca2 == [] and i2['backlog_rows'] == 0
    return 'backlog_in merge (added 2 orders, 1 same, 2 conflicts -> workbook), pieces cut already of every line'


def test_cutting_due_four_days_before_the_oven():
    """ADR 0013: a weekly plan's cutting due date = its oven loading date - lead_days (default 4, a per-plan setting);
    a due date on Friday (day off) moves to Thursday. Read from a weekly plan workbook as the planner reads it."""
    import tempfile, openpyxl, tracker_due as TD, weekly_plan as WP
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = 'WEEK-49'
    ws['A1'] = '05/12/2026 TO 11/12/2026'                    # Sat - Fri
    ws['A2'] = 'OVEN LOADING DATE'
    oven = [(7, dt.date(2026, 12, 7)), (8, dt.date(2026, 12, 8)), (9, dt.date(2026, 12, 9))]     # Mon, Tue, Wed
    for k, (day, _) in enumerate(oven):
        c = 7 + 4 * k                                         # 1-based column of the day's CF
        ws.cell(2, c, day)
        for j, a in enumerate(WP.ASSY): ws.cell(3, c + j, a)
    ws.append(['12345E16M15', 'S1', 'MO1', None, None, 30] + [5, 5, 5, 5] * 3)
    path = os.path.join(tempfile.mkdtemp(), 'week49.xlsx'); wb.save(path)

    def dues(**kw):
        return {o['oven']: o['due_given'] for o in WP.read_weekly_plan(path, **kw)['orders']}
    assert TD.LEAD_DAYS == 4 and S.LEAD_DAYS == 4
    assert dues() == {'2026-12-07': dt.date(2026, 12, 3),    # Mon - 4 = Thu
                      '2026-12-08': dt.date(2026, 12, 3),    # Tue - 4 = Fri (day off) -> Thu
                      '2026-12-09': dt.date(2026, 12, 5)}, dues()   # Wed - 4 = Sat
    assert dues(lead=2) == {'2026-12-07': dt.date(2026, 12, 5), '2026-12-08': dt.date(2026, 12, 6),
                            '2026-12-09': dt.date(2026, 12, 7)}, dues(lead=2)
    assert all(TD.cut_due(dt.date(2026, 12, 1) + dt.timedelta(days=i)).weekday() != 4 for i in range(14))   # never a Friday


if __name__ == '__main__':
    emit() if sys.argv[1:] == ['emit'] else main()
