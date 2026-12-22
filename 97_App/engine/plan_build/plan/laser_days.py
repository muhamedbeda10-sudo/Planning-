# Each laser's work per day of a schedule (#496, ADR 0056): the What-if's before / after per laser. The rates rows of the
# plan build (L.pkl of the rates pass) are made into the day rows of a schedule (nest_preview.day_rows), and each day is
# shared between the lasers up that day by the plan build's own share and laser time (cut_time.Timer, #493 / ADR 0057),
# so the What-if shows what a build would put on each laser. A laser down that day is left out of the day's lasers.
# Hours are information only (ADR 0012, D074) and provisional until Beda validates the laser parameters.
import pandas as pd
import cut_time as CT
import machines as MC
import nest_preview as NV
import nesting as N


def share(D, ms, down=None, split=False, ahead=None):
    """D = day_rows; down = {day label: plan codes down}; split = the plan splits a heavy group between the lasers by
    units (#550, ADR 0070: a plan of the method Fit the nesting); ahead = {day: the rows that lost pieces cut already,
    cut_time.ahead_rows}: their group is not split. Sets D.machine per day (the lasers up that day) ->
    (D, per laser per day [{day, laser, name, sheets, pieces, minutes, down}], not cut [{day, model, thk, sheets, pieces,
    why}], notes). A laser down that day has its row, empty and marked down.
    Rows of a day with no laser up, or of a thickness none of them cuts in Plant setup, are "not cut": the build keeps them
    on a laser and flags them (ADR 0054), here they count on no laser."""
    down, ahead = down or {}, ahead or {}
    if not len(D):
        return D, [], [], None
    TM = CT.Timer(ms); every = MC.lasers(ms)
    TM.weigh(D, every)
    rows, nocut, shared = [], [], []
    for day, dl in D.groupby('day', sort=False):
        up = [m for m in every if MC.CODE[m] not in down.get(day, ())]
        dl, _, none, _ = TM.share_day(dl, up or every, split, ahead.get(day, ()))      # every laser down: as plan.py, on all of them, flagged
        shared.append(dl)
        gone = set(none) if up else None
        cut = [(m, float(t)) not in (gone or ()) for m, t in zip(dl.model, dl.thk)]      # a row no laser cuts counts on none
        for m in every:
            r = dl[[c and x == m and m in up for c, x in zip(cut, dl.machine)]]
            rows.append(dict(day=day, laser=MC.CODE[m], name=m, sheets=round(float(r.sheets.sum()), 2), pieces=int(r.qty.sum()),
                             minutes=round(float(r['min:' + m].sum()), 1), down=m not in up))
        for (m, t), g in dl.groupby(['model', 'thk'], sort=True):
            if gone is None or (m, float(t)) in gone:
                nocut.append(dict(day=day, model=m, thk=float(t), sheets=round(float(g.sheets.sum()), 2), pieces=int(g.qty.sum()),
                                  why='no laser up' if gone is None else 'no laser up cuts this thickness in Plant setup'))
    D = pd.concat(shared, ignore_index=True)
    notes = TM.notes(list(zip(D.machine, D.mat, D.thk)))
    notes['params'] = bool(TM.tab)          # no laser parameters at all = the share went by sheets: no hours to show
    return D, rows, nocut, notes


def plan_rows(L, sched, ms, down=None, split=False, ahead=None):
    """#559 the rows the rough nesting of a plan's days reads (nest_preview.preview's `rows`): the day rows of its
    schedule. split (a plan of the method Fit the nesting, ADR 0070): each day shared between the lasers up that day as
    the build shares it (share), a split group as two blocks; ahead = cut_time.ahead_rows of the build's ledger (the
    pieces cut already stay in these rows, whole units; the groups the build keeps whole for them stay whole). Any
    other plan: left on the lasers of the rates pass (one share over the whole demand), as before."""
    D = NV.day_rows(L, sched)
    return share(D, ms, down, True, ahead)[0] if split else D


def nest(D, lib):
    """the rough nesting (rectangles, D081) of the shared day rows: sheets per day and laser + the totals.
    lib = one nest_preview._Lib for the What-if's base and change"""
    if not len(D):
        return dict(totals=None, by_day=[])
    out = NV.preview(None, None, lib, keep_sheets=False, rows=D)
    by = {}
    for b in out['blocks']:
        k = (b['day'], MC.CODE.get(b['machine'], b['machine']))
        by[k] = by.get(k, 0) + int(b['sheets'])
    return dict(totals=out['totals'], by_day=[dict(day=d, laser=l, sheets=n) for (d, l), n in by.items()], warnings=out.get('warnings') or [])


def what_if(L, scheds, ms, down, nest_too=False, split=False):
    """the What-if's laser view: scheds = {'base': sched, 'scenario': sched or None}; down = {day label: codes} of the
    scenario (the base has every laser up); split = share(). -> {base / scenario: {lasers, not_cut, nest?}, notes}"""
    out, lib = {}, NV._Lib(N.library()) if nest_too else None
    for k, s in scheds.items():
        if s is None: continue
        D, rows, nocut, notes = share(NV.day_rows(L, s), ms, down if k == 'scenario' else None, split)
        out[k] = dict(lasers=rows, not_cut=nocut)
        if nest_too: out[k]['nest'] = nest(D, lib)
        out['notes'] = notes or out.get('notes')         # the what-if's rows when there is one (they hold the base's parts)
    return out

