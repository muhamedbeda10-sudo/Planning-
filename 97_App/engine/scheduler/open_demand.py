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
#   0 a line is known by its MO: a backlog row whose sales order the workbook writes differently (S1, S-1) is the workbook's line of
#     the same model + MO (same_line). A line under its own sales order is taken first, then the one with the same text but for
#     spaces and signs, the one with the same units, the only one left. Two sales orders that one plan holds side by side are two
#     lines: when the workbook lists one of them the other is planned beside it, as ever. A row left with no line that is surely its
#     own takes the workbook's units as a conflict does, and no balance is cut down on that guess; only when the workbook's balance
#     holds all the rows' units together are they that balance's. Every row in doubt, and every row of an MO planned under two sales
#     orders, is named in backlog_conflicts.csv: where they are planned side by side and are one order, Beda closes one there before
#     Accept and builds the plan again. The sales order is kept as written and shown. A line with no MO ('' or '-') is known by its
#     sales order alone.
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
# or a balance cut down to them: planned once, as the workbook's; for information, nothing to choose; not the rows of the plan a re-plan plans again; always written, header only when none); pulled_ahead.csv (model, so, mo, assy, part_id, qty_cut_ahead, qty_needed, cut_day, from_day) is written by
# build_xlsx3.py from the pull-ahead ledger; the app records both after RELEASE OK.
import csv, datetime as dt, os, re
from collections import defaultdict

ASSY = ['CF', 'TC', 'TN', 'CB']
CONFLICT_COLS = ['plan_id', 'model', 'so', 'mo', 'assy', 'backlog_units', 'workbook_units', 'note']     # app contract 03-12
SAME_COLS = ['plan_id', 'model', 'so', 'mo', 'assy', 'units']
TRIM_COLS = ['plan_id', 'model', 'so', 'mo', 'assy', 'file_balance', 'app_open', 'used', 'note']           # D186


def _rows(path):
    if not os.path.exists(path): return []
    with open(path, encoding='utf-8-sig', newline='') as f:
        return [{k: (v or '').strip() for k, v in r.items()} for r in csv.DictReader(f)]


def _mo(v):
    """an MO as a key: '' and '-' both mean none"""
    v = str(v or '').strip()
    return '' if v == '-' else v


def _ok(o, a): return o['model'], o['so'], _mo(o.get('mo')), a


def _plain(so): return re.sub(r'[\W_]+', '', str(so)).casefold()          # S1, S-1 and 's 1' are one text


def same_line(rows, orders):
    """rule 0 -> (line, spare): line[(model, so, mo, assy)] = the sales order of the workbook's line a backlog row belongs to
    (its own when the workbook lists the assembly, or its TN / TC pair, under it, or lists it nowhere under that MO); spare =
    the rows whose MO + assembly the workbook lists, but with no line that is surely theirs (True: which one of several is open)"""
    listed, have, units = defaultdict(dict), defaultdict(lambda: defaultdict(int)), defaultdict(int)
    plans = defaultdict(set)                                       # the plans that hold a row of the MO under a sales order
    for o in orders:
        for a in {'TN', 'TC'} | set(o['open']) if {'TN', 'TC'} & set(o['open']) else o['open']:
            k = (o['model'], _mo(o.get('mo')), a)
            if k[1]: listed[k][o['so']] = 1; units[(*k, o['so'])] += o['open'].get(a, 0)
    for r in rows:
        k = (r['model'], _mo(r['mo']), r['assy']); have[k][r['so']] += max(0, _n(r.get('open_units'))); plans[(*k[:2], r['so'])].add(_pid(r))
    line, spare, took = {}, {}, {}                              # took: a sales order takes one line with all its assemblies
    for (m, mo, a), sos in have.items():
        k = (m, mo, a); wb = listed.get(k, {}); free = [x for x in wb if x not in sos]
        for so in sos:
            if so in wb or not wb: line[(m, so, mo, a)] = so
        # a plan holds both, and not as two spellings of one text: two lines
        two = lambda so, x: plans[(m, mo, so)] & plans[(m, mo, x)] and _plain(so) != _plain(x)
        # a free line: the same text but for spaces and signs, the line taken for another assembly, the same units, the only one free
        for hint in (lambda so, x: _plain(so) == _plain(x), lambda so, x: took.get((m, so, mo)) == x,
                     lambda so, x: sos[so] and sos[so] == units[(*k, x)], lambda so, x: len(free) == 1):
            for so in sos:
                hit = [x for x in free if hint(so, x) and not two(so, x)] if (m, so, mo, a) not in line else ()
                if len(hit) == 1: line[(m, so, mo, a)] = took[(m, so, mo)] = hit[0]; free.remove(hit[0])
        for so in sos:
            if (m, so, mo, a) in line: continue
            if any(two(so, x) for x in wb): line[(m, so, mo, a)] = so          # beside the workbook's line, as in that plan
            else: line[(m, so, mo, a)] = (free or list(wb))[0]; spare[(m, so, mo, a)] = bool(free)
    return line, spare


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


def _replan(orders, rows, others, key):
    """rule 4 -> (orders cut down to the units the open rows hold, the rows to add as backlog rows, the other plans' rows
    left to rules 1 - 2, conflict rows, info). key(row) = its line (rule 0). rows = the re-planned plans' rows; others = every other plan's rows."""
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
    line, spare = same_line(B, orders)                               # rule 0
    ident = lambda r: (r['model'], r['so'], _mo(r['mo']), r['assy'])
    def key(r): m, so, mo, a = k = ident(r); return m, line.get(k, so), mo, a
    RP = [r for r in B if (r.get('kind') or '').startswith(REPLAN)]      # ADR 0072: the rows of the plan(s) a re-plan plans again
    own, rconf, rinfo = [], [], None
    if RP:
        orders, own, B, rconf, rinfo = _replan(orders, RP, [r for r in B if not (r.get('kind') or '').startswith(REPLAN)], key)
    wb, bal = defaultdict(int), defaultdict(int)
    for o in orders:
        for a, n in o['open'].items():
            k = _ok(o, a); wb[k] += n
            if _bal(o): bal[k] += n
    pair = {k[:3] for k in wb if k[3] in ('TN', 'TC')}
    app, over = defaultdict(int), defaultdict(int)       # the app's open units of a line, all its rows together; those of its spare rows
    for r in B: (over if ident(r) in spare else app)[key(r)] += max(0, _n(r.get('open_units')))
    doubt = {key(r) for r in B if spare.get(ident(r))}
    together = {k for k, n in over.items() if n and k in bal and k not in doubt and app[k] + n <= bal[k]}      # rule 0
    for k in together: app[k] += over[k]
    held = defaultdict(list)                               # D186: the rows of a balance line
    for r in B:
        if key(r) in bal and (ident(r) not in spare or key(r) in together): held[key(r)].append(_own(r))
    excess = {k: bal[k] - app[k] for k in held if bal[k] > app[k] and (k in together or not over[k])}       # a row left over: the workbook's units stand
    trims = [dict(held[k][0], plan_id=' '.join(dict.fromkeys(x['plan_id'] for x in held[k])), file_balance=bal[k], app_open=app[k], used=app[k],
                  note='balance larger than the open units (cut after the workbook was issued): the smaller used') for k in excess]
    add, conflicts, same, sos = {}, list(rconf), [], defaultdict(dict)
    # the conflict rows that belong to a line under another sales order: they keep their pieces until the choice
    kept = {(c['plan_id'], *ident(c)) for c in rconf if key(c)[1] != c['so']}
    for i, r in enumerate(own + B):
        k = key(r); n = _n(r.get('open_units'))
        if r['assy'] not in ASSY or n <= 0: continue
        # a re-planned plan's own line the workbook does not list (i < len(own)) is added as it was (rule 4)
        if i >= len(own) and (k in wb or (k[3] in ('TN', 'TC') and k[:3] in pair)):
            w = bal.get(k, wb.get(k, 0))        # D185: the workbook's unfinished units are its balance
            if k in together or (ident(r) not in spare and (w == n or k in excess)):      # D186: a balance cut down to the app's units is no conflict
                same.append(dict(_own(r), units=n)); continue
            if k[1] != r['so']: kept.add((_pid(r), *ident(r)))
            conflicts.append(dict(_own(r), backlog_units=n, workbook_units=w,
                                  note=(f'the workbook has this MO under the sales order {k[1]}: ' if k[1] != r['so'] else '') +
                                       'workbook units used for this build; stays open in the app until Beda chooses'))
            continue
        kind = r.get('kind') or 'backlog'
        o = add.setdefault((kind, r['model'], r['so'], r['mo']), dict(model=r['model'], so=r['so'], mo=r['mo'], open={}, src='backlog', row=0,
                                                                      due_given=_date(r.get('due')) or start, kind=kind))
        o['open'][k[3]] = o['open'].get(k[3], 0) + n
        d = _date(r.get('due'))
        if d and d < o['due_given']: o['due_given'] = d
        if k[2]: sos[(k[0], k[2], k[3])].setdefault(r['so'], []).append((i, r, n))
    for (m, mo, a), x in sos.items():       # rule 0: one MO, two sales orders, planned side by side
        others = list(dict.fromkeys([*x, *(w[1] for w in wb if (w[0], w[2], w[3]) == (m, mo, a))]))
        for so, rs in x.items() if len(others) > 1 else ():
            conflicts += [dict(_own(r), backlog_units=n, workbook_units=0,
                               note=f"this MO is planned under the sales order {', '.join(y for y in others if y != so)} too, and these units beside it. If they are "
                                    'one order, choose Workbook here before Accept and build the plan again') for i, r, n in rs if i >= len(own)]
    _write(os.path.join(here, 'backlog_same.csv'), SAME_COLS, same)
    _write(os.path.join(here, 'backlog_conflicts.csv'), CONFLICT_COLS, conflicts)
    _write(os.path.join(here, 'balance_trimmed.csv'), TRIM_COLS, trims)
    if excess: orders = _trim(orders, excess)
    bo = list(add.values())                 # file order = oldest plan first (app), kept
    # ADR 0071: the lines this plan cuts, the backlog's and the workbook's own (after D186 cut a balance down)
    live = {_ok(o, a) for o in bo + orders for a in o['open']}
    cut_ahead = []
    for p in _rows(os.path.join(here, 'backlog_pieces_in.csv')):
        # a row left open for the choice because of its sales order keeps its pieces: the plan that takes its units takes them off
        if (p.get('source_plan', ''), *ident(p)) in kept: continue
        q = int(float(p.get('qty_cut_ahead') or 0))
        more = {k: _n(p.get(c)) for k, c in (('first', 'units_first'), ('held', 'units_held'), ('sure', 'qty_sure')) if _n(p.get(c)) > 0}   # rule 4
        if q > 0 or more.get('sure'):
            cut_ahead.append(dict(model=p['model'], so=p['so'], mo=p['mo'], assy=p['assy'], part=p['part_id'], pieces=q,
                                  source_plan=p.get('source_plan', ''), **more))
    cut_ahead.sort(key=lambda x: (x['model'], x['so'], x['mo'], x['assy'], x['part']))
    planned = lambda x: key(x) in live
    info = dict(backlog_rows=len(B), added_units={a: sum(o['open'].get(a, 0) for o in bo) for a in ASSY},
                listed_in_workbook_same=len(same) + (rinfo['listed'] if rinfo else 0), conflicts=len(conflicts),
                balance_trimmed=len(trims), balance_trimmed_units={a: sum(t['file_balance'] - t['used'] for t in trims if t['assy'] == a) for a in ASSY},
                cut_ahead_pieces=sum(x['pieces'] for x in cut_ahead if planned(x)),
                cut_ahead_not_planned=sum(x['pieces'] for x in cut_ahead if not planned(x)),
                **({'replan': rinfo} if rinfo else {}))
    return bo + orders, cut_ahead, info
