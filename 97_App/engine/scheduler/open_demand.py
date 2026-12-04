# Rolling carry-over, engine side (D076, Beda 03-12 08:05; contract with the app 03-12 05:22, app code
# 97_App/core/backlog.py + db/migrations/0002_open_demand.sql: the app owns the open-demand store, the engine only reads
# the files the app writes into the plan folder and writes one file back).
#
# Inputs (plan folder, written by the app before the build; missing file = no backlog):
#   backlog_in.csv          demand_all.csv layout: model, so, mo, assy, open_units, source, due, kind
#                           (kind = "backlog <plan_id>", oldest plan first); open_units 0 = a line the app saw fully cut
#                           (D120: it only cuts a balance down, it is never added)
#   backlog_pieces_in.csv   model, so, mo, assy, part_id, qty_cut_ahead, source_plan: pieces already cut ahead (in an
#                           older plan) for backlog units -> not cut again (part_id = the plan's part label, as written in
#                           pulled_ahead.csv)
# Rules
#   1 a backlog row is added only when the workbook does not list the same model + SO + MO + assembly (any workbook row:
#     day quantity or balance remark); TN and TC of one SO/MO go together (if the workbook lists one of the pair, both
#     count as listed). Listed with different units -> backlog_conflicts.csv, the WORKBOOK value is used; equal -> no
#     duplicate, nothing written. D119: when the workbook gives that assembly a BALANCE (kind 'balance wkNN', D069), the
#     backlog is compared with the balance only: the same row's new-week day quantities are new demand, not unfinished units.
#     D120: a balance LARGER than the backlog's open units (units cut after the workbook was issued) -> the plan takes the
#     smaller: the balance orders are cut down to the backlog's units (the newest balance order first; 0 when the app saw
#     the line fully cut) and the line goes to balance_trimmed.csv; its backlog rows count as listed (closed 'workbook'
#     after release). TN and TC are cut down each by its own units (a unit's TC may be cut while its TN is not). A balance smaller than the
#     backlog stays a conflict (rule above: the workbook value, the smaller, is used; Beda chooses).
#   2 one backlog order per (kind, model, SO, MO): its assemblies are cut as sets, TN + TC paired (D074); it is placed
#     before the week's own demand (D069 / D075 class 0), oldest due first; its kind stays in demand_all.csv.
#   3 backlog_pieces_in.csv -> _run/plan/cut_ahead.json: plan.py takes the pieces off those units' first day
#     (cut_ahead_applied.json), release item 9: cut + pulled + carried ahead = demand.
# Outputs: balance_trimmed.csv (plan_id, model, so, mo, assy, file_balance, app_open, used, note; always written, header
# only when none); backlog_conflicts.csv (plan_id, model, so, mo, assy, backlog_units, workbook_units, note; always written, header
# only when none); pulled_ahead.csv (model, so, mo, assy, part_id, qty_cut_ahead, qty_needed, cut_day) is written by
# build_xlsx3.py from the pull-ahead ledger; the app records both after RELEASE OK.
import csv, datetime as dt, os
from collections import defaultdict

ASSY = ['CF', 'TC', 'TN', 'CB']
CONFLICT_COLS = ['plan_id', 'model', 'so', 'mo', 'assy', 'backlog_units', 'workbook_units', 'note']     # app contract 03-12
TRIM_COLS = ['plan_id', 'model', 'so', 'mo', 'assy', 'file_balance', 'app_open', 'used', 'note']           # D120


def _rows(path):
    if not os.path.exists(path): return []
    with open(path, encoding='utf-8-sig', newline='') as f:
        return [{k: (v or '').strip() for k, v in r.items()} for r in csv.DictReader(f)]


def _date(s):
    try: return dt.date.fromisoformat(str(s)[:10])
    except ValueError: return None


def _write(path, cols, rows):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, cols, lineterminator='\n'); w.writeheader(); w.writerows(rows)


def _trim(orders, cut):
    """D120: take cut[k] units off the balance orders of k, the newest (last) balance order first. New dicts for the
    orders it changes: the caller's list stays as it was (verify_plan builds both backlog variants from one list)."""
    out = list(orders)
    for i in range(len(out) - 1, -1, -1):
        o = out[i]
        if not str(o.get('kind') or '').startswith('balance'): continue
        for a in list(o['open']):
            k = (o['model'], o['so'], str(o.get('mo') or ''), a); x = min(cut.get(k, 0), o['open'][a])
            if x <= 0: continue
            if out[i] is o: o = out[i] = dict(o, open=dict(o['open']))
            o['open'][a] -= x; cut[k] -= x
            if not o['open'][a]: del o['open'][a]
    return [o for o in out if o['open']]


def backlog(here, orders, start):
    """-> (backlog orders + orders, cut_ahead, info). orders = the week's own demand (workbook)."""
    B = _rows(os.path.join(here, 'backlog_in.csv'))
    wb, bal = defaultdict(int), defaultdict(int)
    for o in orders:
        for a, n in o['open'].items():
            k = (o['model'], o['so'], str(o.get('mo') or ''), a); wb[k] += n
            if str(o.get('kind') or '').startswith('balance'): bal[k] += n
    pair = {k[:3] for k in wb if k[3] in ('TN', 'TC')}
    app, plans = defaultdict(int), defaultdict(list)     # D120: the app's open units of a balance line, all its rows together
    for r in B:
        k = (r['model'], r['so'], r['mo'], r['assy'])
        if k not in bal: continue
        app[k] += max(0, int(float(r.get('open_units') or 0)))
        pid = (r.get('kind') or '').replace('backlog', '', 1).strip()
        if pid not in plans[k]: plans[k].append(pid)
    cut = {k: bal[k] - n for k, n in app.items() if bal[k] > n}
    trims = [dict(plan_id=' '.join(plans[k]), model=k[0], so=k[1], mo=k[2], assy=k[3], file_balance=bal[k], app_open=app[k], used=app[k],
                  note='balance larger than the open units (cut after the workbook was issued): the smaller used') for k in cut]
    add, conflicts, same = {}, [], 0
    for r in B:
        k = (r['model'], r['so'], r['mo'], r['assy']); n = int(float(r.get('open_units') or 0))
        if r['assy'] not in ASSY or n <= 0: continue
        if k in wb or (k[3] in ('TN', 'TC') and k[:3] in pair):
            w = bal.get(k, wb.get(k, 0))        # D119: the workbook's unfinished units are its balance
            if k in cut: same += 1              # D120: the balance was cut down to the app's units
            elif w != n: conflicts.append(dict(plan_id=(r.get('kind') or '').replace('backlog', '', 1).strip(), model=k[0], so=k[1], mo=k[2],
                                               assy=k[3], backlog_units=n, workbook_units=w,
                                               note='workbook units used for this build; stays open in the app until Beda chooses'))
            else: same += 1
            continue
        kind = r.get('kind') or 'backlog'
        o = add.setdefault((kind, k[0], k[1], k[2]), dict(model=k[0], so=k[1], mo=k[2], open={}, src='backlog', row=0,
                                                           due_given=_date(r.get('due')) or start, kind=kind))
        o['open'][k[3]] = o['open'].get(k[3], 0) + n
        d = _date(r.get('due'))
        if d and d < o['due_given']: o['due_given'] = d
    _write(os.path.join(here, 'backlog_conflicts.csv'), CONFLICT_COLS, conflicts)
    _write(os.path.join(here, 'balance_trimmed.csv'), TRIM_COLS, trims)
    if cut: orders = _trim(orders, cut)
    bo = list(add.values())                 # file order = oldest plan first (app), kept
    live = {(o['model'], o['so'], o['mo'], a) for o in bo for a in o['open']}
    cut_ahead = []
    for p in _rows(os.path.join(here, 'backlog_pieces_in.csv')):
        q = int(float(p.get('qty_cut_ahead') or 0))
        if q > 0 and (p['model'], p['so'], p['mo'], p['assy']) in live:
            cut_ahead.append(dict(model=p['model'], so=p['so'], mo=p['mo'], assy=p['assy'], part=p['part_id'], pieces=q,
                                  source_plan=p.get('source_plan', '')))
    cut_ahead.sort(key=lambda x: (x['model'], x['so'], x['mo'], x['assy'], x['part']))
    info = dict(backlog_rows=len(B), added_units={a: sum(o['open'].get(a, 0) for o in bo) for a in ASSY},
                listed_in_workbook_same=same, conflicts=len(conflicts),
                balance_trimmed=len(trims), balance_trimmed_units={a: sum(t['file_balance'] - t['used'] for t in trims if t['assy'] == a) for a in ASSY}, cut_ahead_pieces=sum(x['pieces'] for x in cut_ahead))
    return bo + orders, cut_ahead, info
