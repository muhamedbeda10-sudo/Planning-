# the weekly plan workbook: a BOM merged over several MO rows (WEEK-52), and a row with no BOM at all
import os, sys
import openpyxl
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import weekly_plan as W


def book(tmp_path, merge, total=(None, 101, 0, 1, 1, 27)):
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = 'WEEK-52'
    ws['F1'] = '26/12/2026 TO 31/12/2026'; ws['D3'] = 'OVEN LOADING DATE'; ws['G3'] = 26; ws['K1'] = 'REMARKS'
    for c, a in zip('GHIJ', W.ASSY): ws[f'{c}4'] = a
    ws.append(['12006E19M15', 'S01328-26', 'MO/1', 300, '33/0.4', 50, None, None, None, None, '44 TN & TC BLNC FRM WK-51'])
    ws.append([None, 'S01328-26', 'MO/2', None, None, 40, None, None, None, 17, '40 CF ,TN TC BLNC FRM WK-51'])
    ws.append(['14005E15M13', 'S01185-3', 'MO/3', 1000, '13.8/0.4', 11, None, 1, 1, 10])
    ws.append([total[0], None, None, None, None, *total[1:]])
    if merge: ws.merge_cells(merge)
    f = str(tmp_path / 'w.xlsx'); wb.save(f); return f


def test_a_merged_bom_covers_each_of_its_mo_rows(tmp_path):
    w = W.read_weekly_plan(book(tmp_path, 'A5:A6'))
    assert [(o['model'], o['mo'], o['kind'], o['open']) for o in w['orders']] == [
        ('12006E19M15', 'MO/1', 'balance wk51', {'TN': 44, 'TC': 44}), ('12006E19M15', 'MO/2', 'day', {'CB': 17}),
        ('12006E19M15', 'MO/2', 'balance wk51', {'CF': 40, 'TN': 40, 'TC': 40}), ('14005E15M13', 'MO/3', 'day', {'TC': 1, 'TN': 1, 'CB': 10})]
    assert w['warnings'] == []


def test_a_row_with_no_bom_is_named_not_dropped_unseen(tmp_path):
    w = W.read_weekly_plan(book(tmp_path, None))
    assert {o['mo'] for o in w['orders']} == {'MO/1', 'MO/3'}
    assert w['warnings'] == ["The rows read do not add up to WEEK-52's Total row: units 101 in the sheet, 61 read; CB 27 in the sheet, 10 read",
                             'row 6 MO/2: 40 units left out, the row has no BOM']


def test_the_total_row_is_known_by_its_word_and_a_merge_over_it_makes_no_order(tmp_path):
    w = W.read_weekly_plan(book(tmp_path, 'A5:A6', ('Total', 101, 0, 1, 1, 27)))
    assert len(w['orders']) == 4 and w['warnings'] == [], w
    w = W.read_weekly_plan(book(tmp_path, 'A7:A8'))
    assert {o['mo'] for o in w['orders']} == {'MO/1', 'MO/3'} and w['undated'] == []


def test_a_total_that_leaves_rows_out_is_not_a_loss_and_a_missing_one_is_said(tmp_path):
    w = W.read_weekly_plan(book(tmp_path, 'A5:A6', (None, 90, 0, 1, 1, 27)))
    assert w['warnings'] == ["WEEK-52's Total row leaves rows out: units 90 in the sheet, 101 read"]
    w = W.read_weekly_plan(book(tmp_path, 'A5:A6', (None, None, None, None, None, None)))
    assert w['warnings'] == ['WEEK-52 has no Total row with figures to hold the rows against']
