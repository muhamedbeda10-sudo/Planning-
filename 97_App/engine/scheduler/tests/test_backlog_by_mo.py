# What a build reads of the backlog, and the files it leaves about it (open_demand.py, make_demand.py)
#   by the MO          a backlog row and a workbook line are one line by model + MO + assembly, whatever the sales order's text
#   pieces             pieces cut ahead under the old sales order are of a line this plan cuts
#   same units         the open rows the workbook lists with the same units are planned once and named in backlog_same.csv
#   late.csv           the report's late units, a row per line + due + planned day, and their total
#   python -m pytest engine/scheduler/tests/test_backlog_by_mo.py
import csv, datetime as dt, importlib.util, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import open_demand as OD
import scheduler as S

D0 = dt.date(2026, 12, 14)


def _order(so, mo, open_, kind='day', model='M1'):
    return dict(model=model, so=so, mo=mo, open=dict(open_), due_given=D0, kind=kind, src='weekly', row=1)


def _files(t, rows, pieces=()):
    for name, cols, body in (('backlog_in.csv', ['model', 'so', 'mo', 'assy', 'open_units', 'source', 'due', 'kind'], rows),
                             ('backlog_pieces_in.csv', ['model', 'so', 'mo', 'assy', 'part_id', 'qty_cut_ahead', 'source_plan'], pieces)):
        with open(os.path.join(t, name), 'w', newline='', encoding='utf-8') as f: csv.writer(f).writerows([cols, *body])


def _row(so, mo, a, n, plan='P1', kind='backlog', model='M1'): return [model, so, mo, a, n, 'backlog', '2026-12-10', f'{kind} {plan}']


def _csv(t, name): return list(csv.DictReader(open(os.path.join(t, name), encoding='utf-8')))


def _got(orders): return [(o['so'], o['kind'], o['open']) for o in orders]


def test_one_mo_under_two_sales_orders_is_planned_once(tmp_path):
    _files(tmp_path, [_row('S1', 'MO1', 'CF', 5)], [['M1', 'S1', 'MO1', 'CF', 'PX', 6, 'P1']])
    orders, cut, info = OD.backlog(str(tmp_path), [_order('S-1', 'MO1', {'CF': 5})], D0)
    assert _got(orders) == [('S-1', 'day', {'CF': 5})]                        # 5, not 10
    assert info['conflicts'] == 0 and info['listed_in_workbook_same'] == 1
    assert (info['cut_ahead_pieces'], info['cut_ahead_not_planned']) == (6, 0) and cut[0]['mo'] == 'MO1'


def test_other_units_under_another_sales_order_are_the_rows_own_conflict(tmp_path):
    _files(tmp_path, [_row('S1', 'MO1', 'CF', 5)])
    orders, _, _ = OD.backlog(str(tmp_path), [_order('S-1', 'MO1', {'CF': 3})], D0)
    assert _got(orders) == [('S-1', 'day', {'CF': 3})]
    assert [(c['plan_id'], c['so'], c['mo'], c['backlog_units'], c['workbook_units']) for c in _csv(tmp_path, 'backlog_conflicts.csv')] == [('P1', 'S1', 'MO1', '5', '3')]


def test_another_mo_of_the_same_sales_order_is_another_line(tmp_path):
    _files(tmp_path, [_row('S1', 'MO1', 'CF', 5)])
    orders, _, info = OD.backlog(str(tmp_path), [_order('S1', 'MO2', {'CF': 5})], D0)
    assert _got(orders) == [('S1', 'backlog P1', {'CF': 5}), ('S1', 'day', {'CF': 5})] and info['conflicts'] == 0


def test_a_line_with_no_mo_is_known_by_its_sales_order(tmp_path):
    for a, b in (('', ''), ('-', '-'), ('-', '')):                             # the app keeps '-', a demand file gives none
        _files(tmp_path, [_row('S1', a, 'CF', 5), _row('S2', a, 'CF', 4)])
        orders, _, info = OD.backlog(str(tmp_path), [_order('S1', b, {'CF': 5}), _order('S-2', b, {'CF': 4})], D0)
        assert _got(orders) == [('S2', 'backlog P1', {'CF': 4}), ('S1', 'day', {'CF': 5}), ('S-2', 'day', {'CF': 4})], (a, b)
        assert info['conflicts'] == 0


def test_two_open_rows_of_one_mo_against_the_workbook(tmp_path):
    two = [_row('S1', 'MO1', 'CF', 5), _row('S-1', 'MO1', 'CF', 3, 'P2')]
    _files(tmp_path, two)
    # their units together are the workbook's: nothing is in doubt
    orders, _, info = OD.backlog(str(tmp_path), [_order('S1', 'MO1', {'CF': 5}), _order('S-1', 'MO1', {'CF': 3})], D0)
    assert sum(o['open']['CF'] for o in orders) == 8 and info['conflicts'] == 0 and len(_csv(tmp_path, 'backlog_same.csv')) == 2
    # a balance larger than them is cut down to the two together (D186)
    orders, _, info = OD.backlog(str(tmp_path), [_order('S1', 'MO1', {'CF': 10}, 'balance wk49')], D0)
    assert _got(orders) == [('S1', 'balance wk49', {'CF': 8})] and info['conflicts'] == 0
    assert [(r['plan_id'], r['app_open']) for r in _csv(tmp_path, 'balance_trimmed.csv')] == [('P1 P2', '8')]
    # the workbook lists one of them: that one is the same units, the other is named
    orders, _, info = OD.backlog(str(tmp_path), [_order('S1', 'MO1', {'CF': 5})], D0)
    assert _got(orders) == [('S1', 'day', {'CF': 5})] and [r['so'] for r in _csv(tmp_path, 'backlog_same.csv')] == ['S1']
    assert [(c['plan_id'], c['so'], c['backlog_units'], c['workbook_units']) for c in _csv(tmp_path, 'backlog_conflicts.csv')] == [('P2', 'S-1', '3', '5')]
    # a balance the two together are more than is not cut down to one of them: the workbook's units, both named
    orders, _, info = OD.backlog(str(tmp_path), [_order('S-1', 'MO1', {'CF': 6}, 'balance wk49')], D0)
    assert _got(orders) == [('S-1', 'balance wk49', {'CF': 6})] and info['balance_trimmed'] == 0
    assert [c['so'] for c in _csv(tmp_path, 'backlog_conflicts.csv')] == ['S1', 'S-1']


def test_a_row_under_its_own_sales_order_is_not_compared_with_the_others(tmp_path):
    _files(tmp_path, [_row('S1', 'MO1', 'CF', 5)])
    orders, _, info = OD.backlog(str(tmp_path), [_order('S1', 'MO1', {'CF': 5}), _order('S2', 'MO1', {'CF': 5})], D0)
    assert sum(o['open']['CF'] for o in orders) == 10 and info['conflicts'] == 0 and info['listed_in_workbook_same'] == 1


def test_the_line_is_found_assembly_by_assembly(tmp_path):
    # S1's CB is open; the CF was cut in full under S_1; the workbook, issued before, still has a balance of it under S-1
    _files(tmp_path, [_row('S1', 'MO1', 'CB', 2), _row('S_1', 'MO1', 'CF', 0, 'P2')])
    orders, _, info = OD.backlog(str(tmp_path), [_order('S-1', 'MO1', {'CF': 8}, 'balance wk49')], D0)
    assert _got(orders) == [('S1', 'backlog P1', {'CB': 2})] and info['balance_trimmed'] == 1      # nothing is cut twice
    # the workbook's TN stands for the pair: S1's TC is of the line with the TN, listed without its TC
    _files(tmp_path, [_row('S1', 'MO1', 'TC', 3)])
    orders, _, _ = OD.backlog(str(tmp_path), [_order('S3', 'MO1', {'TN': 3})], D0)
    assert [o['src'] for o in orders] == ['weekly']
    assert [(c['so'], c['assy'], c['backlog_units'], c['workbook_units']) for c in _csv(tmp_path, 'backlog_conflicts.csv')] == [('S1', 'TC', '3', '0')]


def _plan(t, rows, wbk):
    _files(t, rows); orders, cut, _ = OD.backlog(str(t), wbk, D0)
    return _got(orders), [(c['plan_id'], c['so'], c['assy']) for c in _csv(t, 'backlog_conflicts.csv')]


def test_two_sales_orders_one_plan_holds_side_by_side_stay_two_lines(tmp_path):
    # S1 cut in full, its day quantity is new; S2's units are not on the sheet and are still to be cut
    assert _plan(tmp_path, [_row('S1', 'MO1', 'CF', 0), _row('S2', 'MO1', 'CF', 9)], [_order('S1', 'MO1', {'CF': 9})]) == (
        [('S2', 'backlog P1', {'CF': 9}), ('S1', 'day', {'CF': 9})], [('P1', 'S2', 'CF')])
    # side by side with another assembly
    assert _plan(tmp_path, [_row('S1', 'MO1', 'TN', 3), _row('S2', 'MO1', 'TC', 2)], [_order('S1', 'MO1', {'TN': 3})]) == (
        [('S2', 'backlog P1', {'TC': 2}), ('S1', 'day', {'TN': 3})], [])     # one row of the top cover: nothing beside it
    # neither on the sheet
    assert _plan(tmp_path, [_row('S1', 'MO1', 'CF', 5), _row('S2', 'MO1', 'CF', 4)], []) == (
        [('S1', 'backlog P1', {'CF': 5}), ('S2', 'backlog P1', {'CF': 4})], [('P1', 'S1', 'CF'), ('P1', 'S2', 'CF')])
    # a re-planned plan's too
    assert _plan(tmp_path, [_row('S1', 'MO1', 'CF', 5, 'PA', 'replan'), _row('S2', 'MO1', 'CF', 3, 'PA', 'replan')], [_order('S1', 'MO1', {'CF': 5})]) == (
        [('S2', 'backlog PA', {'CF': 3}), ('S1', 'day', {'CF': 5})], [])
    # of two plans: the same
    got, conf = _plan(tmp_path, [_row('S2', 'MO1', 'CF', 9), _row('S1', 'MO1', 'CF', 0, 'P2')], [_order('S1', 'MO1', {'CF': 9})])
    assert got == [('S2', 'backlog P1', {'CF': 9}), ('S1', 'day', {'CF': 9})] and conf == [('P1', 'S2', 'CF')]
    # both written otherwise, one of them on the sheet
    got, conf = _plan(tmp_path, [_row('S1', 'MO1', 'CF', 5), _row('S2', 'MO1', 'CF', 4)], [_order('s 2', 'MO1', {'CF': 4})])
    assert got == [('S1', 'backlog P1', {'CF': 5}), ('s 2', 'day', {'CF': 4})] and conf == [('P1', 'S1', 'CF')]
    # a sales order the sheet lists is not taken for another one, whatever the assembly and the units
    got, conf = _plan(tmp_path, [_row('S1', 'MO1', 'CF', 5), _row('S1', 'MO1', 'CB', 4)], [_order('S1', 'MO1', {'CF': 5}), _order('S2', 'MO1', {'CB': 9}, 'balance wk49')])
    assert got == [('S1', 'backlog P1', {'CB': 4}), ('S1', 'day', {'CF': 5}), ('S2', 'balance wk49', {'CB': 9})] and conf == [('P1', 'S1', 'CB')]
    # a re-plan's own sheet lists S1, cut in full since and no row of the plan: S2 stood beside it and does again
    got, conf = _plan(tmp_path, [_row('S2', 'MO1', 'CF', 9, 'PA', 'replan')], [_order('S1', 'MO1', {'CF': 5}, 'balance wk49')])
    assert got == [('S2', 'backlog PA', {'CF': 9})] and conf == []


def test_a_row_finds_its_line_among_several(tmp_path):
    bal = lambda so, n, **k: _order(so, 'MO1', {'CF': n, **k}, 'balance wk49')
    two = [_row('S1', 'MO1', 'CF', 10), _row('S2', 'MO1', 'CF', 5)]
    for sheet in ([bal('S-2', 5), bal('S-1', 10)], [bal('S-1', 10), bal('S-2', 5)], [bal('S-2', 12), bal('S-1', 10)]):        # by the text
        got, conf = _plan(tmp_path, two, sheet)
        assert sorted((so, o['CF']) for so, _, o in got) == [('S-1', 10), ('S-2', 5)] and conf == []
    assert _plan(tmp_path, [_row('S_2', 'MO1', 'CF', 5)], [bal('S-1', 10), bal('S-2', 5)])[0] == [('S-1', 'balance wk49', {'CF': 10}), ('S-2', 'balance wk49', {'CF': 5})]
    # one order on each side is one order, whatever its text: the balance is cut down to its units, and the list says whose they are
    got, conf = _plan(tmp_path, [_row('X', 'MO1', 'CF', 3)], [bal('S-1', 10)])
    assert got == [('S-1', 'balance wk49', {'CF': 3})] and conf == [] and _csv(tmp_path, 'balance_trimmed.csv')[0]['note'].endswith('under the sales order X')
    # two spellings of one order are one order, on either side
    got, conf = _plan(tmp_path, [_row('X', 'MO1', 'CF', 3)], [bal('S-1', 10), _order('S 1', 'MO1', {'CB': 2})])
    assert [o for _, _, o in got] == [{'CF': 3}, {'CB': 2}] and conf == []
    got, conf = _plan(tmp_path, [_row('X-1', 'MO1', 'CF', 3), _row('X 1', 'MO1', 'CB', 2)], [bal('S-1', 10, CB=2)])
    assert [o for _, _, o in got] == [{'CF': 3, 'CB': 2}] and conf == []
    # one against two: nothing tells which. Planned beside them and named, no balance cut down on a guess
    got, conf = _plan(tmp_path, [_row('X', 'MO1', 'CF', 5)], [bal('S-1', 10), bal('S-2', 5)])
    assert [o['CF'] for _, _, o in got] == [5, 10, 5] and conf == [('P1', 'X', 'CF')]


def test_the_pieces_of_a_row_that_waits_in_a_replan_stay_with_it(tmp_path):
    pcs = [['M1', 'S1', 'MO1', 'CF', 'PX', 8, 'PB'], ['M1', 'S-1', 'MO1', 'CF', 'PX', 2, 'PA']]
    _files(tmp_path, [_row('S-1', 'MO1', 'CF', 4, 'PA', 'replan'), _row('S1', 'MO1', 'CF', 5, 'PB')], pcs)
    _, cut, _ = OD.backlog(str(tmp_path), [_order('S-1', 'MO1', {'CF': 6})], D0)
    assert [c['so'] for c in _csv(tmp_path, 'backlog_conflicts.csv')] == ['S1'] and [(c['source_plan'], c['pieces']) for c in cut] == [('PA', 2)]


def test_two_open_rows_of_one_mo_the_workbook_does_not_list(tmp_path):
    # S1's TC is left of it, S2 has both: both are planned and a tank keeps its top cover (D074)
    _files(tmp_path, [_row('S1', 'MO1', 'TC', 5), _row('S2', 'MO1', 'TN', 3, 'P2'), _row('S2', 'MO1', 'TC', 3, 'P2')])
    orders, _, info = OD.backlog(str(tmp_path), [], D0)
    assert _got(orders) == [('S1', 'backlog P1', {'TC': 5}), ('S2', 'backlog P2', {'TN': 3, 'TC': 3})]
    assert [(c['plan_id'], c['so'], c['assy'], c['backlog_units'], c['workbook_units']) for c in _csv(tmp_path, 'backlog_conflicts.csv')] == [
        ('P1', 'S1', 'TC', '5', '0'), ('P2', 'S2', 'TC', '3', '0')]


def test_a_replan_knows_its_lines_by_the_mo_too(tmp_path):
    _files(tmp_path, [_row('S1', 'MO1', 'CF', 4, 'PA', 'replan')])
    orders, _, info = OD.backlog(str(tmp_path), [_order('S-1', 'MO1', {'CF': 9})], D0)
    assert _got(orders) == [('S-1', 'day', {'CF': 4})] and info['conflicts'] == 0 and info['replan']['listed'] == 1
    _files(tmp_path, [_row('S1', 'MO1', 'CF', 9, 'PA', 'replan')])
    OD.backlog(str(tmp_path), [_order('S-1', 'MO1', {'CF': 4})], D0)
    assert [(c['plan_id'], c['so']) for c in _csv(tmp_path, 'backlog_conflicts.csv')] == [('PA', 'S1')]      # the row as the app holds it


def test_the_lines_planned_once_are_listed_and_change_nothing(tmp_path):
    # a line of the week with the backlog's own units and no balance remark: the same units (as before), and now named
    _files(tmp_path, [_row('S1', 'MO1', 'CF', 5), _row('S1', 'MO1', 'CB', 5), _row('S3', 'MO3', 'TN', 2, 'P2', model='M3')])
    wbk = [_order('S1', 'MO1', {'CF': 5, 'CB': 4}), _order('S3', 'MO3', {'TN': 2}, 'balance wk49', 'M3')]
    orders, _, info = OD.backlog(str(tmp_path), wbk, D0)
    assert orders == wbk                                                       # the plan's demand is the workbook's
    assert _csv(tmp_path, 'backlog_same.csv') == [dict(plan_id='P1', model='M1', so='S1', mo='MO1', assy='CF', units='5'),
                                                  dict(plan_id='P2', model='M3', so='S3', mo='MO3', assy='TN', units='2')]
    assert [c['assy'] for c in _csv(tmp_path, 'backlog_conflicts.csv')] == ['CB']      # never in the file that waits for a choice
    _files(tmp_path, []); OD.backlog(str(tmp_path), wbk, D0)
    assert _csv(tmp_path, 'backlog_same.csv') == []                            # written with its header when there is none


def _make_demand(tmp_path):
    """make_demand.py as a plan folder holds it: its scheduler folder is there already (its first run copies it)"""
    import shutil
    (tmp_path / '_scheduler').mkdir()
    f = tmp_path / 'make_demand.py'; shutil.copy(os.path.join(os.path.dirname(HERE), 'make_demand.py'), f)
    spec = importlib.util.spec_from_file_location('make_demand_late', f); m = importlib.util.module_from_spec(spec)
    was = list(sys.path)
    try: spec.loader.exec_module(m)
    finally: sys.path[:] = was
    return m


def test_the_late_units_are_a_list_with_a_total(tmp_path):
    MD = _make_demand(tmp_path)
    # two units a day of one assembly: 5 units due on the first day, 3 of them late
    orders = [_order('S1', 'MO1', {'CF': 5})]
    sets = S.make_sets(orders, {}); P = S.Problem(sets, S.set_vectors(sets, {}), D0, per_day_units={'default': 2}, method=S.PLAN_METHODS[0])
    days = S.method_plan(P, lambda *a: None)['days']
    rep = S.report(P, days, orders, P.objectives(days), lambda m, s: '-'); DATE = {x['day']: x['date'] for x in rep['per_day']}
    assert len(rep['late']) == 3 and {r['mo'] for r in rep['late']} == {'MO1'}
    rows = MD.late_list(rep, DATE)
    assert rows == [dict(model='M1', so='S1', mo='MO1', assy='CF', units=2, due='2026-12-14', planned='2026-12-15', days_late=1),
                    dict(model='M1', so='S1', mo='MO1', assy='CF', units=1, due='2026-12-14', planned='2026-12-16', days_late=2),
                    dict(model='TOTAL', so='', mo='', assy='', units=3, due='', planned='', days_late='')]
    old = [{k: v for k, v in r.items() if k != 'mo'} for r in rep['late']]       # a scheduler pinned by an older preview names no MO
    assert [r['mo'] for r in MD.late_list(dict(late=old), DATE)] == ['', '', '']
    assert MD.late_list({}, DATE) == [dict(rows[-1], units=0)]


def test_a_plan_folder_holds_its_late_list_and_its_lines_planned_once(tmp_path):
    """make_demand.py run as a build runs it, on a demand file of 65 units of one assembly, all due before the start"""
    import shutil, subprocess
    import openpyxl, pandas as pd
    here = tmp_path / '90_Plans' / 'P'; (here / '_run' / 'plan').mkdir(parents=True); eng = os.path.dirname(os.path.dirname(HERE))
    shutil.copy(os.path.join(eng, 'scheduler', 'make_demand.py'), here)
    wb = openpyxl.Workbook(); wb.active.append(['Bom', 'SO', 'CF', 'TC', 'TN', 'CB']); wb.active.append(['M1', 'S1', 5]); wb.save(here / 'd.xlsx')
    (here / 'sched_params.json').write_text(json.dumps(dict(start_date='2026-12-14', demand_file='d.xlsx', plan_method='by_model', scenario=dict(
        urgent=[dict(model='M1', so='S9', CF=65, due='2026-12-12')]))))
    _files(here, [_row('S1', '-', 'CF', 5)])
    pd.DataFrame([dict(model='M1', assy='CF', so=s, mo='-', mat='MS HR', thk=3.0, size='1220x2440', sheets=1.0, units=n) for s, n in (('S1', 5), ('S9', 65))]
                 ).to_pickle(here / '_run' / 'plan' / 'L.pkl')
    r = subprocess.run([sys.executable, 'make_demand.py'], cwd=here, env=dict(os.environ, ATC_ENGINE=eng), capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    late = json.load(open(here / 'schedule_report.json', encoding='utf-8'))['late']; rows = _csv(here, 'late.csv')
    assert len(late) == 65 and rows[-1]['model'] == 'TOTAL' and rows[-1]['units'] == '65' and sum(int(x['units']) for x in rows[:-1]) == 65
    assert {(x['so'], x['due']) for x in rows[:-1]} == {('S9', '2026-12-12')} and [x['so'] for x in _csv(here, 'backlog_same.csv')] == ['S1']
