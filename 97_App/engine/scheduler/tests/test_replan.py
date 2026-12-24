# ADR 0072 (#518) a re-plan: rows of kind "replan <plan>" in backlog_in.csv are every row of the accepted plan(s) the
# build plans again, with the units it takes. open_demand.backlog cuts the workbook's lines down to them:
#   earliest first      a line's balances go first, then its dated orders by date (the units cut and the frozen day's units
#                       are the line's earliest); the caller's orders are not changed
#   not held            a workbook line those plans do not hold is left out and counted
#   not listed          a row whose line the workbook does not list is added as a backlog order of that plan
#   conflict            more units than the workbook lists: the workbook value is used, one conflict row per plan
#   another plan        its open units on a listed line are that line's too: planned after the re-planned plans', never
#                       compared with the workbook again (no balance is cut down by them), more than the line = its conflict
#   pieces              units_first / units_held / qty_sure of a pieces row go on to plan.py with the pieces
#   python -m pytest engine/scheduler/tests/test_replan.py
import csv, datetime as dt, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import open_demand as OD

D0 = dt.date(2026, 12, 14)
COLS = ['model', 'so', 'mo', 'assy', 'open_units', 'source', 'due', 'kind']
PCOLS = ['model', 'so', 'mo', 'assy', 'part_id', 'qty_cut_ahead', 'source_plan']


def _order(m, open_, day=0, kind='day'):
    return dict(model=m, so='S' + m[1:], mo='MO' + m[1:], open=dict(open_), due_given=D0 + dt.timedelta(days=day), kind=kind, src='weekly', row=1)


def _files(t, rows, pieces=(), pcols=PCOLS):
    with open(os.path.join(t, 'backlog_in.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow(COLS)
        for m, a, n, kind in rows: w.writerow([m, 'S' + m[1:], 'MO' + m[1:], a, n, 'backlog', '2026-12-10', kind])
    with open(os.path.join(t, 'backlog_pieces_in.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow(pcols); w.writerows(pieces)


def _units(orders, m, a):
    return [(o['kind'], o['due_given'].isoformat(), o['open'][a]) for o in orders if o['model'] == m and a in o['open']]


def test_a_replan_cuts_the_workbook_lines_down_to_its_units_earliest_first(tmp_path):
    wbk = [_order('M1', {'CF': 3}, 0, 'balance wk50'), _order('M1', {'CF': 4, 'TN': 4}, 2), _order('M1', {'CF': 5}, 1),
           _order('M2', {'CB': 6}, 1),                       # a line the accepted plan does not hold
           _order('M3', {'TN': 2, 'TC': 2}, 3)]              # every unit of it is cut or kept: 0
    before = [dict(o, open=dict(o['open'])) for o in wbk]
    _files(tmp_path, [('M1', 'CF', 6, 'replan PA'), ('M1', 'TN', 4, 'replan PA'), ('M3', 'TN', 0, 'replan PA'), ('M3', 'TC', 0, 'replan PA'),
                      ('M4', 'CB', 3, 'replan PA'),          # the plan took it from an older plan: not in the workbook
                      ('M4', 'CF', 0, 'replan PA'),
                      ('M9', 'CF', 2, 'backlog P40')])       # another plan's backlog, as before
    orders, _, info = OD.backlog(str(tmp_path), wbk, D0)
    assert wbk == before                                                         # the caller's list is as it was
    # 12 units listed, 6 taken: the balance (3) and the earliest dated order (5 on day 1 -> 2) go first
    assert _units(orders, 'M1', 'CF') == [('day', '2026-12-16', 4), ('day', '2026-12-15', 2)]
    assert _units(orders, 'M1', 'TN') == [('day', '2026-12-16', 4)]
    assert not [o for o in orders if o['model'] in ('M2', 'M3')]
    added = [(o['kind'], o['model'], o['open']) for o in orders if o['src'] == 'backlog']
    assert added == [('backlog PA', 'M4', {'CB': 3}), ('backlog P40', 'M9', {'CF': 2})], added
    assert info['replan'] == dict(rows=6, cut_down_units={'CF': 6, 'TC': 2, 'TN': 2, 'CB': 6}, not_held_units={'CF': 0, 'TC': 0, 'TN': 0, 'CB': 6}, listed=2), info
    assert info['conflicts'] == 0 and info['listed_in_workbook_same'] == 2 and info['added_units'] == {'CF': 2, 'TC': 0, 'TN': 0, 'CB': 3}, info


def test_a_replan_row_with_more_units_than_the_workbook_is_a_conflict(tmp_path):
    _files(tmp_path, [('M1', 'CF', 9, 'replan PA'), ('M1', 'CF', 2, 'replan P0')])       # the plan and the plan it re-planned
    orders, _, info = OD.backlog(str(tmp_path), [_order('M1', {'CF': 7})], D0)
    assert _units(orders, 'M1', 'CF') == [('day', '2026-12-14', 7)]                       # the workbook value is used
    conf = list(csv.DictReader(open(os.path.join(tmp_path, 'backlog_conflicts.csv'), encoding='utf-8')))
    assert [(c['plan_id'], c['backlog_units'], c['workbook_units']) for c in conf] == [('PA', '11', '7'), ('P0', '11', '7')], conf
    assert info['conflicts'] == 2


def test_another_plans_open_units_on_a_listed_line_are_planned_with_the_replans(tmp_path):
    # last week's plan P40 was still running when PA was built and fell 2 units short on M1 since; it closed M2 (all cut)
    wbk = [_order('M1', {'CF': 5}, 0, 'balance wk50'), _order('M1', {'CF': 4}, 2), _order('M2', {'TN': 3}, 0, 'balance wk50'), _order('M2', {'TN': 2}, 1)]
    _files(tmp_path, [('M1', 'CF', 6, 'replan PA'), ('M2', 'TN', 4, 'replan PA'), ('M1', 'CF', 2, 'backlog P40'), ('M2', 'TN', 0, 'backlog P40')])
    orders, _, info = OD.backlog(str(tmp_path), wbk, D0)
    # 6 + 2 of the 9 listed: one unit off the balance; the 0 row of P40 cuts nothing of M2's balance (4 of 5 kept)
    assert _units(orders, 'M1', 'CF') == [('balance wk50', '2026-12-14', 4), ('day', '2026-12-16', 4)]
    assert _units(orders, 'M2', 'TN') == [('balance wk50', '2026-12-14', 2), ('day', '2026-12-15', 2)]
    assert not [o for o in orders if o['src'] == 'backlog'] and info['conflicts'] == 0 and info['balance_trimmed'] == 0, info
    assert info['replan']['listed'] == 3 and info['listed_in_workbook_same'] == 3, info
    assert not list(csv.DictReader(open(os.path.join(tmp_path, 'balance_trimmed.csv'), encoding='utf-8')))


def test_another_plans_units_beyond_the_line_are_its_own_conflict(tmp_path):
    # PA holds the whole line; P40's 3 units were a conflict when PA was built and still are: PA's row is not one
    _files(tmp_path, [('M1', 'CF', 7, 'replan PA'), ('M1', 'CF', 3, 'backlog P40')])
    orders, _, info = OD.backlog(str(tmp_path), [_order('M1', {'CF': 7})], D0)
    assert _units(orders, 'M1', 'CF') == [('day', '2026-12-14', 7)]
    conf = list(csv.DictReader(open(os.path.join(tmp_path, 'backlog_conflicts.csv'), encoding='utf-8')))
    assert [(c['plan_id'], c['backlog_units'], c['workbook_units']) for c in conf] == [('P40', '3', '0')], conf


def test_the_plans_of_a_chain_count_as_one(tmp_path):
    _files(tmp_path, [('M1', 'CF', 3, 'replan PB'), ('M1', 'CF', 2, 'replan PA')])        # a re-plan and what the first plan left open
    orders, _, info = OD.backlog(str(tmp_path), [_order('M1', {'CF': 4}, 0), _order('M1', {'CF': 4}, 1)], D0)
    assert _units(orders, 'M1', 'CF') == [('day', '2026-12-14', 1), ('day', '2026-12-15', 4)]
    assert info['replan']['listed'] == 1 and info['conflicts'] == 0


def test_the_pieces_of_a_replan_carry_what_the_frozen_day_keeps(tmp_path):
    _files(tmp_path, [('M1', 'TN', 5, 'replan PA')],
           [('M1', 'S1', 'MO1', 'TN', 'Wall', 14, 'PA', 1, 2, 4), ('M1', 'S1', 'MO1', 'TN', 'Lid', 0, 'PA', 0, 2, 6), ('M1', 'S1', 'MO1', 'TN', 'Rib', 3, 'PA', 0, 0, 0)],
           PCOLS + ['units_first', 'units_held', 'qty_sure'])
    _, ca, info = OD.backlog(str(tmp_path), [_order('M1', {'TN': 9})], D0)
    line = dict(model='M1', so='S1', mo='MO1', assy='TN', source_plan='PA')
    assert ca == [dict(line, part='Lid', pieces=0, held=2, sure=6),              # no paper piece, pulled ahead on a kept day
                  dict(line, part='Rib', pieces=3),                              # as any pieces cut already (ADR 0071)
                  dict(line, part='Wall', pieces=14, first=1, held=2, sure=4)], ca
    assert info['cut_ahead_pieces'] == 17
