# Rolling carry-over, engine side (D076, Beda 03-12 08:05; contract with the app 03-12 05:22, app code
# 97_App/core/backlog.py + db/migrations/0002_open_demand.sql: the app owns the open-demand store, the engine only reads
# the files the app writes into the plan folder and writes one file back).
#
# Inputs (plan folder, written by the app before the build; missing file = no backlog):
#   backlog_in.csv          demand_all.csv layout: model, so, mo, assy, open_units, source, due, kind
#                           (kind = "backlog <plan_id>", oldest plan first); open_units 0 = a line the app saw fully cut
#                           (D186: it only cuts a balance down, it is never added)
#   backlog_pieces_in.csv   model, so, mo, assy, part_id, qty_cut_ahead, source_plan: pieces already cut ahead (in an
#                           older plan) for backlog units -> not cut again (part_id = the plan's part label, as written in
#                           pulled_ahead.csv)
# Rules
#   0 a line is its model + MO + assembly wherever this file sets a backlog row against the workbook or another row (match_key):
#     one sales order written in two ways (S1, S-1) is one line, planned once. The sales order is kept as it was written and
#     is shown. A line with no MO ('' or '-') is known by its sales order. Two open rows of one line under two sales orders
#     are read together: their units against the workbook's (equal, or a balance cut down to them = no conflict), else each
#     goes to backlog_conflicts.csv. A line the workbook does not list is planned from the oldest plan's sales order; the
#     rows under another sales order are not planned with it: they go to backlog_conflicts.csv and stay open until Beda chooses.
#   1 a backlog row is added only when the workbook does not list the same model + SO + MO + assembly (any workbook row:
#     day quantity or balance remark); TN and TC of one SO/MO go together (if the workbook lists one of the pair, both
#     count as listed). Listed with different units -> backlog_conflicts.csv, the WORKBOOK value is used; equal -> no
#     duplicate, nothing written. D185: when the workbook gives that assembly a BALANCE (kind 'balance wkNN', D069), the
#     backlog is compared with the balance only: the same row's new-week day quantities are new demand, not unfinished units.
#     D186: a balance LARGER than the backlog's open units (all its rows; units cut after the workbook was issued) -> the
#     plan takes the smaller: the balance orders are cut down to the backlog's units (the workbook's last balance order
#     first; 0 for a line the latest plan's actual cuts closed) and the line goes to balance_trimmed.csv; its backlog rows
#     count as listed (closed 'workbook' after release). TN and TC are each cut down by their own units (a unit's TC may be
#     cut while its TN is not). A balance smaller than the backlog stays a conflict (above: the workbook value, the
#     smaller, is used; Beda chooses).
#   2 one backlog order per (kind, model, SO, MO): its assemblies are cut as sets, TN + TC paired (D074); it is placed
#     before the week's own demand (D069 / D075 class 0), oldest due first; its kind stays in demand_all.csv.
#   3 backlog_pieces_in.csv -> _run/plan/cut_ahead.json: plan.py takes the pieces off those units' first day
#     (cut_ahead_applied.json), release item 9: cut + pulled + carried ahead = demand. ADR 0071 (#463): for every line
#     this plan cuts, whether the backlog brought it or the workbook lists it (a balance or the week's own units): the
#     pieces are cut and no complete unit used them, whichever row plans the unit they belong to. Pieces of a line this
#     plan does not cut go through as well: plan.py finds no row for them and names them in the plan's flags.
#   4 ADR 0072 (#518) a re-plan: rows of kind "replan <plan_id>" are every row of the accepted plan(s) the build plans
#     again, with the units it takes (0 = none: cut, or kept on the plan's frozen day). Every line of the workbook is cut
#     down to those units, the earliest first (its balances, then its dated orders by date: the units cut and the frozen
#     day's units are the line's earliest); a workbook line those plans do not hold is left out (0) and counted. A row
#     whose line the workbook does not list is added as a backlog order of kind "backlog <plan_id>" (the plan took it
#     from an older plan). More units than the workbook lists = a conflict (the workbook value is used). Another plan's
#     row on a line the workbook lists (a plan that was still running when the re-planned one was built, and fell short
#     since) holds units of that line too: they are planned after the re-planned plans', up to what the workbook lists
#     (more = a conflict of that row), and rules 1 and D186 do not read it again (the workbook is the re-planned plan's,
#     older than the store: it cannot say what was cut since). The pieces rows of such a build may carry units_first /
#     units_held / qty_sure (the app's contract): passed on to plan.py, which knows the pieces one unit takes.
# Outputs: balance_trimmed.csv (plan_id, model, so, mo, assy, file_balance, app_open, used, note; always written, header
# only when none); backlog_conflicts.csv (plan_id, model, so, mo, assy, backlog_units, workbook_units, note; always written, header
# only when none); backlog_same.csv (plan_id, model, so, mo, assy, units: the open rows the workbook lists with the same units,
# or a balance cut down to them: planned once, as the workbook's; for information, nothing to choose; always written, header only when none); pulled_ahead.csv (model, so, mo, assy, part_id, qty_cut_ahead, qty_needed, cut_day, from_day) is written by
# build_xlsx3.py from the pull-ahead ledger; the app records both after RELEASE OK.
import csv, datetime as dt, os
from collections import defaultdict

ASSY = ['CF', 'TC', 'TN', 'CB']
CONFLICT_COLS = ['plan_id', 'model', 'so', 'mo', 'assy', 'backlog_units', 'workbook_units', 'note']     # app contract 03-12
SAME_COLS = ['plan_id', 'model', 'so', 'mo', 'assy', 'units']
TRIM_COLS = ['plan_id', 'model', 'so', 'mo', 'assy', 'file_balance', 'app_open', 'used', 'note']           # D186


def _rows(path):
    if not os.path.exists(path): return []
    with open(path, encoding='utf-8-sig', newline='') as f:
        return [{k: (v or '').strip() for k, v in r.items()} for r in csv.DictReader(f)]


def match_key(model, so, mo, assy):
    """rule 0: the line a backlog row or an order's assembly belongs to: model + MO + assembly, whatever the sales order's
    text; without an MO ('' or '-') by its sales order (core/backlog.py match_key is the app's side of it)"""
    mo = str(mo or '').strip()
    return (model, '', mo, assy) if mo not in ('', '-') else (model, str(so or '').strip(), '', assy)


def _rk(r): return match_key(r['model'], r['so'], r['mo'], r['assy'])


def _ok(o, a): return match_key(o['model'], o['so'], o.get('mo'), a)


def _own(r):
    """a backlog row as the app holds it: its plan, sales order and MO as they are written there"""
    return dict(plan_id=_pid(r), model=r['model'], so=r['so'], mo=r['mo'], assy=r['assy'])


def _date(s):
    try: return dt.date.fromisoformat(str(s)[:10])
    except ValueError: return None


REPLAN = 'replan '              # ADR 0072: the kind of a row of the plan a re-plan plans again


def _pid(r):
    k = r.get('kind') or ''
    return (k[len(REPLAN):] if k.startswith(REPLAN) else k.replace('backlog', '', 1)).strip()


def _n(v):
    return int(float(v or 0))


def _write(path, cols, rows):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, cols, lineterminator='\n'); w.writeheader(); w.writerows(rows)


def _bal(o):
    return str(o.get('kind') or '').startswith('balance')


def _take(orders, excess, order):
    """take excess[k] units off the orders of line k, visited in `order` (their indices). New dicts for the orders it
    changes: the caller's list stays as it was (verify_plan builds both backlog variants from one list)."""
    out = list(orders)
    for i in order:
        o = out[i]
        for a in list(o['open']):
            k = _ok(o, a); x = min(excess.get(k, 0), o['open'][a])
            if x <= 0: continue
            if o is orders[i]: o = out[i] = dict(o, open=dict(o['open']))
            o['open'][a] -= x; excess[k] -= x
            if not o['open'][a]: del o['open'][a]
    return [o for o in out if o['open']]


def _trim(orders, excess):
    """D186: take excess[k] units off the balance orders of k, the workbook's last balance order first"""
    return _take(orders, excess, [i for i in reversed(range(len(orders))) if _bal(orders[i])])


def _trim_first(orders, excess):
    """ADR 0072: take excess[k] units off the orders of line k, the earliest first: its balances (cut first, D069), then
    its dated orders by date, an order with no date last, each in file order"""
    return _take(orders, excess, sorted(range(len(orders)), key=lambda i: (not _bal(orders[i]), orders[i].get('due_given') or dt.date.max, i)))


def _replan(orders, rows, others):
    """rule 4 -> (orders cut down to the units the open rows hold, the rows to add as backlog rows, the other plans' rows
    left to rules 1 - 2, conflict rows, info). rows = the re-planned plans' rows; others = every other plan's rows."""
    key = _rk
    mine, plans, theirs, tplans, wb = defaultdict(int), defaultdict(list), defaultdict(int), defaultdict(list), defaultdict(int)
    for o in orders:
        for a, n in o['open'].items(): wb[_ok(o, a)] += n
    for r in rows:
        k = key(r); mine[k] += max(0, _n(r.get('open_units')))
        if _own(r) not in plans[k]: plans[k].append(_own(r))
    for r in others:                         # a listed line's units another plan left open: after the re-planned plans'
        k = key(r)
        if k not in wb: continue
        theirs[k] += max(0, _n(r.get('open_units')))
        if _own(r) not in tplans[k]: tplans[k].append(_own(r))
    room = {k: max(0, n - mine.get(k, 0)) for k, n in wb.items()}          # what the re-planned plans leave of the line
    held = {k: mine.get(k, 0) + theirs.get(k, 0) for k in wb}               # the units the open rows hold of it
    excess = {k: n - held[k] for k, n in wb.items() if n > held[k]}
    info = dict(rows=len(rows), cut_down_units={a: sum(n for k, n in excess.items() if k[3] == a) for a in ASSY},
                not_held_units={a: sum(n for k, n in wb.items() if k[3] == a and k not in mine and not theirs.get(k)) for a in ASSY},
                listed=sum(1 for k, n in mine.items() if n > 0 and k in wb and n <= wb[k]) + sum(1 for k, n in theirs.items() if 0 < n <= room[k]))
    conflicts = [dict(row, backlog_units=n, workbook_units=wb[k],
                      note='the re-planned plan holds more units than the workbook lists: workbook units used; stays open in the app until Beda chooses')
                 for k, n in mine.items() if k in wb and n > wb[k] for row in plans[k]]
    conflicts += [dict(row, backlog_units=n, workbook_units=room[k],
                       note='more units than the workbook leaves this plan after the re-planned plan: workbook units used; stays open in the app until Beda chooses')
                  for k, n in theirs.items() if n > room[k] for row in tplans[k]]
    rest = [dict(r, kind='backlog ' + _pid(r)) for r in rows if key(r) not in wb]
    return _trim_first(orders, excess), rest, [r for r in others if key(r) not in wb], conflicts, info


def backlog(here, orders, start):
    """-> (backlog orders + orders, cut_ahead, info). orders = the week's own demand (workbook)."""
    B = _rows(os.path.join(here, 'backlog_in.csv'))
    RP = [r for r in B if (r.get('kind') or '').startswith(REPLAN)]      # ADR 0072: the rows of the plan(s) a re-plan plans again
    own, rconf, rinfo = [], [], None
    if RP:
        orders, own, B, rconf, rinfo = _replan(orders, RP, [r for r in B if not (r.get('kind') or '').startswith(REPLAN)])
    wb, bal = defaultdict(int), defaultdict(int)
    for o in orders:
        for a, n in o['open'].items():
            k = _ok(o, a); wb[k] += n
            if _bal(o): bal[k] += n
    pair = {k[:3] for k in wb if k[3] in ('TN', 'TC')}
    app, held = defaultdict(int), defaultdict(list)      # D186: the app's open units of a balance line, all its rows together
    line, sos = defaultdict(int), defaultdict(set)       # rule 0: the open units of a line and the sales orders they are under
    for r in B:
        k = _rk(r); n = max(0, _n(r.get('open_units')))
        if n: line[k] += n; sos[k].add(r['so'])
        if k not in bal: continue
        app[k] += n; held[k].append(_own(r))
    excess = {k: bal[k] - n for k, n in app.items() if bal[k] > n}
    trims = [dict(held[k][0], plan_id=' '.join(dict.fromkeys(x['plan_id'] for x in held[k])), file_balance=bal[k], app_open=app[k], used=app[k],
                  note='balance larger than the open units (cut after the workbook was issued): the smaller used') for k in excess]
    add, conflicts, same, first, over = {}, list(rconf), [], {}, []
    for i, r in enumerate(own + B):
        k = _rk(r); n = _n(r.get('open_units'))
        if r['assy'] not in ASSY or n <= 0: continue
        # a re-planned plan's own line the workbook does not list (i < len(own)) is added as it was (rule 4)
        if i >= len(own) and (k in wb or (k[3] in ('TN', 'TC') and k[:3] in pair)):
            w = bal.get(k, wb.get(k, 0))        # D185: the workbook's unfinished units are its balance
            two = len(sos[k]) > 1                  # rule 0: one line under two sales orders is read as one
            if w != (line[k] if two else n) and k not in excess:      # D186: a balance cut down to the app's units is no conflict
                conflicts.append(dict(_own(r), backlog_units=n, workbook_units=w,
                                      note=(f'open under {len(sos[k])} sales orders of the same MO: ' if two else '') +
                                           'workbook units used for this build; stays open in the app until Beda chooses'))
            else: same.append(dict(_own(r), units=n))
            continue
        if first.setdefault(k, r['so']) != r['so'] and i >= len(own):      # rule 0: planned once, from the first sales order
            over.append((k, r, n)); continue
        kind = r.get('kind') or 'backlog'
        o = add.setdefault((kind, r['model'], r['so'], r['mo']), dict(model=r['model'], so=r['so'], mo=r['mo'], open={}, src='backlog', row=0,
                                                                      due_given=_date(r.get('due')) or start, kind=kind))
        o['open'][k[3]] = o['open'].get(k[3], 0) + n
        d = _date(r.get('due'))
        if d and d < o['due_given']: o['due_given'] = d
    for k, r, n in over:
        conflicts.append(dict(_own(r), backlog_units=n, workbook_units=sum(o['open'].get(k[3], 0) for o in add.values() if _ok(o, k[3]) == k),
                              note=f'the same MO is open under the sales order {first[k]} too: this build plans the units of that one; '
                                   'stays open in the app until Beda chooses'))
    _write(os.path.join(here, 'backlog_same.csv'), SAME_COLS, same)
    _write(os.path.join(here, 'backlog_conflicts.csv'), CONFLICT_COLS, conflicts)
    _write(os.path.join(here, 'balance_trimmed.csv'), TRIM_COLS, trims)
    if excess: orders = _trim(orders, excess)
    bo = list(add.values())                 # file order = oldest plan first (app), kept
    # ADR 0071: the lines this plan cuts, the backlog's and the workbook's own (after D186 cut a balance down)
    live = {_ok(o, a) for o in bo + orders for a in o['open']}
    cut_ahead = []
    for p in _rows(os.path.join(here, 'backlog_pieces_in.csv')):
        q = int(float(p.get('qty_cut_ahead') or 0))
        more = {k: _n(p.get(c)) for k, c in (('first', 'units_first'), ('held', 'units_held'), ('sure', 'qty_sure')) if _n(p.get(c)) > 0}   # rule 4
        if q > 0 or more.get('sure'):
            cut_ahead.append(dict(model=p['model'], so=p['so'], mo=p['mo'], assy=p['assy'], part=p['part_id'], pieces=q,
                                  source_plan=p.get('source_plan', ''), **more))
    cut_ahead.sort(key=lambda x: (x['model'], x['so'], x['mo'], x['assy'], x['part']))
    planned = lambda x: _rk(x) in live
    info = dict(backlog_rows=len(B), added_units={a: sum(o['open'].get(a, 0) for o in bo) for a in ASSY},
                listed_in_workbook_same=len(same) + (rinfo['listed'] if rinfo else 0), conflicts=len(conflicts),
                balance_trimmed=len(trims), balance_trimmed_units={a: sum(t['file_balance'] - t['used'] for t in trims if t['assy'] == a) for a in ASSY},
                cut_ahead_pieces=sum(x['pieces'] for x in cut_ahead if planned(x)),
                cut_ahead_not_planned=sum(x['pieces'] for x in cut_ahead if not planned(x)),
                **({'replan': rinfo} if rinfo else {}))
    return bo + orders, cut_ahead, info
