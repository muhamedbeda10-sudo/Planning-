# Laser minutes of a plan row, from the machines' own cut parameters (#493, ADR 0057; Beda 12-12).
# The library keeps one row per laser + material class + thickness (02_Machines/laser_cut_params.csv, Production
# Control's "Laser cut parameters" table, ADR 0043): the cut speed and the time of one pierce as the machine's Layer
# Setting screen shows them. Plant setup keeps each machine's speed setting (%): the Bodors really run at 35 % of the
# parameter speed (machines.speed), and its handling time per sheet (machines.handling, #526, ADR 0068; 8 minutes on both
# lasers since 30-12, Beda; nothing typed = 0). The ONE rule:
#     minutes = cut length / (cut speed x speed setting) + pierces x time per pierce + sheets x handling per sheet
# (sheets in 1220 x 2440 sheets). Checked on the plant's own sheet: 21.0 m and 54 pierces of 5 mm carbon on the 6000W took
# 38 min; the rule gives 25.0 + 0.9 min at 35 % (8.75 + 0.9 at 100 %) + 12.1 of handling (a 1500 x 3000 sheet = 1.512
# standard ones x 8). No factor.
# A thickness with no row is read from its neighbours and said so (notes): the planner never stops on a missing row.
# plan.py is the one caller: the rows' minutes share a day's nests between the Bodors and are the plan's Bodor hours
# (information only, ADR 0012).
import csv, math, os
import machines as MC

FILE = os.path.join('02_Machines', 'laser_cut_params.csv')
CARBON, STAINLESS = 'Carbon', 'Stainless'


def material_class(mat):
    """the parameter rows a plan row reads, by its material as the plan names it (plan.py pmat / matc): stainless its
    own, every other material the carbon steel rows (Beda 12-12)"""
    return STAINLESS if mat == 'SS' else CARBON


def _num(v):
    try:
        x = float(str(v).strip())
        return x if math.isfinite(x) and x > 0 else None
    except (TypeError, ValueError):
        return None


def table(root=None):
    """the library's laser parameters: {plan code: {material class: [(thk mm, cut speed mm/s, pierce s or None)]}}, each
    list by thickness. A row with no thickness, no speed or another material class is not read. No file (a library older
    than #493) = {}"""
    if root is None:
        import clroot              # here, not at the top: a test reads a table of its own
        root = clroot.CL
    path, tab = os.path.join(root, FILE), {}
    if not os.path.exists(path):
        return tab
    with open(path, encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            thk, speed, cls = _num(r.get('thk_mm')), _num(r.get('cut_speed_mm_s')), str(r.get('material')).strip()
            if thk and speed and cls in (CARBON, STAINLESS):
                tab.setdefault(str(r.get('machine_id')).strip(), {}).setdefault(cls, []).append((thk, speed, _num(r.get('pierce_s'))))
    for m in tab.values():
        for rows in m.values():
            rows.sort()
    return tab


def _at(points, thk, per_metre=False):
    """a figure at this thickness from (thk, value) points: its own row, a straight line between the two rows around it
    (on the time per metre for a speed), else the nearest row -> (value, how); how '' = its own row"""
    if not points:
        return None, ''
    lo = max((p for p in points if p[0] <= thk), default=None); hi = min((p for p in points if p[0] >= thk), default=None)
    if lo and hi:
        if lo[0] == hi[0]:
            return lo[1], ''
        f = (thk - lo[0]) / (hi[0] - lo[0])
        v = 1 / (1 / lo[1] + (1 / hi[1] - 1 / lo[1]) * f) if per_metre else lo[1] + (hi[1] - lo[1]) * f
        return v, f'between the {lo[0]:g} and {hi[0]:g} mm rows'
    p = lo or hi
    return p[1], f'the {p[0]:g} mm row'


def _read(rows, thk):
    """(cut speed, pierce s or None, how the speed was read, how the pierce was read) of one laser's rows of a class"""
    speed, how = _at([(t, s) for t, s, _ in rows], thk, per_metre=True)
    pierce, how_p = _at([(t, p) for t, _, p in rows if p is not None], thk)
    return speed, pierce, how, how_p


def figure(tab, code, cls, thk):
    """(cut speed mm/s, pierce s, how) of a laser for a material class and thickness. Its own rows first; a class with
    no row on it reads its Carbon rows; a laser with no rows reads another laser's. Past its thickest row it never reads
    faster than a laser whose rows hold that thickness (a 3 kW's 5 mm row is not its speed on 16 mm). how '' = the
    machine's own row of that thickness, speed and pierce; None speed = no parameters at all"""
    for c, k, said in [(code, cls, ''), (code, CARBON, 'Carbon rows')] + [(o, k, f"{o}'s rows") for o in sorted(tab) if o != code for k in (cls, CARBON)]:
        rows = (tab.get(c) or {}).get(k)
        if not rows:
            continue
        speed, pierce, how, how_p = _read(rows, thk)
        if thk > rows[-1][0]:
            for o in sorted(tab):
                other = tab[o].get(k) or []
                if o != c and other and other[0][0] <= thk <= other[-1][0]:
                    s2, p2, _, _ = _read(other, thk)
                    if s2 < speed:
                        speed, pierce, how, how_p = s2, max(pierce or 0.0, p2 or 0.0), f"{o}'s rows, past its own {rows[-1][0]:g} mm row", ''
        pierce_said = 'no pierce time' if pierce is None else how_p != how and how_p and 'pierce time ' + how_p
        return speed, pierce or 0.0, ', '.join(x for x in (said, how, pierce_said) if x)
    return None, 0.0, 'no laser parameters in the library'


def terms(cut_mm, pierces, speed, pierce_s, setting=1.0):
    """the rule's cut and pierce terms, in minutes: (cut length / (cut speed x speed setting), pierces x time per pierce);
    no speed = no parameters = (0, 0)"""
    return (cut_mm / (speed * setting) / 60, pierces * pierce_s / 60) if speed else (0.0, 0.0)


def minutes(cut_mm, pierces, speed, pierce_s, setting=1.0, sheets=0.0, handling=0.0):
    """the rule: cut length / (cut speed x speed setting) + pierces x time per pierce + sheets x handling, in minutes"""
    return sum(terms(cut_mm, pierces, speed, pierce_s, setting)) + sheets * handling


def _contour(points):
    return sum(math.dist(points[i], points[(i + 1) % len(points)]) for i in range(len(points)))


def piece(shape, outline):
    """(cut mm, pierces) of one piece: its outline's contours when the library has one (outer + holes + circles, scaled
    to the drawing size; one pierce a contour), else its rectangle and one pierce. shape = nesting.Library.shape's
    answer, outline = that library's record of shape['outline'] (None = no outline)"""
    L, W = float(shape['L']), float(shape['W'])
    if not outline:
        return 2 * (L + W), 1
    bw, bh = outline['bbox']
    k = (max(L, W) / max(bw, bh) + min(L, W) / max(min(bw, bh), 1e-6)) / 2
    holes, circles = [*(outline.get('holes') or []), *(outline.get('letters') or [])], outline.get('circles') or []
    return ((_contour(outline['outer']) + sum(_contour(h) for h in holes) + sum(2 * math.pi * c[2] for c in circles)) * k,
            1 + len(holes) + len(circles))


def geometry(L):
    """per row of the plan: (cut mm, pierces) of all its pieces. A part's outline is found by the one resolver nesting
    already uses (nesting.Library.shape), so a time and a nest never read two shapes of a part"""
    import nesting                 # here: the tests of the rule need no nesting engine
    lib, out = nesting.library(), []
    for _, r in L.iterrows():
        mm, n, _ = shaped(lib, r)
        out.append((mm * float(r.qty), n * float(r.qty)))
    return out


def shaped(lib, r):
    """(cut mm, pierces, shape) of ONE piece of a plan row by the nesting library's resolver (nesting.Library.shape)"""
    from nesting import group_of
    s = lib.shape(r, group_of(r))
    return (*piece(s, lib.O.get(s.get('outline'))), s)


def row_sheets(sheets, floor):
    """a row's sheets as plan.py rounds them: two decimals, never under the row's net area (floor), never 0.00"""
    fl = floor if floor is not None and floor == floor else 0.0
    return max(0.01, math.ceil(fl * 100 - 1e-6) / 100, round(sheets, 2))


def by_units(D, W, asg, can, by, ahead=()):
    """#550 (ADR 0070) the day's rows D, each on its group's laser, with the groups machines.split names split by
    units. W, asg, can = the day's weights, share and lasers per thickness (share_day); by = {laser: the rows' weight
    column on it}. A unit of a (model, thk) group = unit k of one of its order lines (SO + MO): every row of that line
    with at least k units (an assembly with fewer units has no unit k), so a unit's pieces of that thickness stay on one
    laser. The rows of the units that move go to the other laser; a row with units on both comes back as two rows, each
    with its own units, pieces, sheets and minutes (the two parts' sheets add up to the row's, each at least its net
    area and 0.01). Every row keeps the units its order line cuts that day in machines.LINE_UNITS (what a count of the
    day's units reads, machines.line_units). A group stays whole when its rows are not whole units or name no order
    line, or when one of them is in `ahead`: the (model, SO, MO, assembly, part) of the day's rows that lost pieces cut
    ahead in an older plan (D076: what is left of such a row is not its units x the pieces a unit takes).
    -> (rows, [(model, thk, {laser: units})] the groups split)"""
    import pandas as pd
    rows_of = {}                # group -> its units in the plan's order, each the labels of the rows that cut it

    def units(g):
        R = D[(D.model == g[0]) & (D.thk == g[1])]
        if not (R.units > 0).all() or (R.qty % R.units).any() or R[['so', 'mo']].isna().any().any(): return ()
        if ahead and any(k in ahead for k in zip(R.model, R.so, R.mo, R.assy, R.part)): return ()
        us = []
        for _, r in R.groupby(['so', 'mo'], sort=False):
            for k in range(1, int(r.units.max()) + 1):
                x = r[r.units >= k]                       # the rows that cut unit k of this order line
                us.append((list(x.index), {m: float((x[c] / x.units).sum()) for m, c in by.items()}))
        rows_of[g] = [i for i, _ in us]
        return [w for _, w in us]

    cuts = MC.split(W, asg, units, can)
    D = D.assign(**{MC.LINE_UNITS: D.units})
    if not cuts: return D, []
    go = {}                     # row label -> [the other laser, the row's units that go to it]
    for g, (b, at) in cuts.items():
        for i in (i for k in at for i in rows_of[g][k]): go.setdefault(i, [b, 0])[1] += 1
    part = [c for c in D.columns if c in ('sheets', 'floor', 'net', 'std') or c.startswith('min:')]

    def share(r, n, rest=None):
        """n of the row's units: their pieces, and the row's sheets, area and minutes in proportion; rest = the sheets
        the row's other part left it. Sheets rounded as plan.py rounds a row's: never under its net area or 0.01"""
        x = dict(r, units=n, qty=r['qty'] // r['units'] * n, **{c: r[c] * n / r['units'] for c in part})
        x['sheets'] = row_sheets(x['sheets'] if rest is None else rest, x.get('floor'))
        if 'std' in x and r['sheets']: x['std'] = r['std'] * x['sheets'] / r['sheets']
        return x

    rows = []
    for i, r in zip(D.index, D.to_dict('records')):
        b, n = go.get(i, (None, 0))
        if 0 < n < r['units']:
            stay = share(r, r['units'] - n); rows += [stay, dict(share(r, n, r['sheets'] - stay['sheets']), machine=b)]
        else: rows.append(dict(r, machine=b) if n else r)
    return (pd.DataFrame(rows, columns=D.columns).astype(D.dtypes),
            [(g[0], g[1], {asg[g]: len(rows_of[g]) - len(at), b: len(at)}) for g, (b, at) in cuts.items()])


def ahead_rows(ledger):
    """by_units' `ahead` per day, from a build's ledger of the pieces cut already (plan.py's cut_ahead_applied.json): the
    (model, SO, MO, assembly, part) of each day's laser rows that lost pieces and keep some (the ledger's `left`: a part
    cut already in full has no row left in the build; a ledger older than #559 has none and is read as keeping some)
    -> {day: {keys}}"""
    out = {}
    for x in ledger:
        if x.get('kind') != 'profile' and x.get('left', 1) > 0:
            out.setdefault(x['day'], set()).add((x['model'], x['so'], x['mo'], x['assy'], x['part']))
    return out


class Timer:
    """the rows' minutes on a laser, with what was read for them (the library's parameters, each machine's setting)"""

    def __init__(self, ms, tab=None):
        self.ms, self.tab = ms, table() if tab is None else tab

    def minutes(self, machine, mat, thk, cut_mm, pierces, sheets=0.0):
        speed, pierce, _ = figure(self.tab, MC.CODE.get(machine), material_class(mat), float(thk))
        return minutes(cut_mm, pierces, speed, pierce, MC.speed(machine, self.ms), sheets, MC.handling(machine, self.ms))

    def weigh(self, L, lasers):
        """each row's minutes on each of `lasers`, kept on the rows as the columns 'min:<laser>' (its sheets: 'std', the
        1220 x 2440 sheets, else 'sheets')"""
        geo, sh = geometry(L), L['std'] if 'std' in L else L['sheets'] if 'sheets' in L else [0.0] * len(L)
        for k in lasers:
            L['min:' + k] = [self.minutes(k, r.mat, r.thk, mm, n, float(s)) for r, (mm, n), s in zip(L.itertuples(index=False), geo, sh)]

    def share_day(self, dl, lasers, split=False, ahead=()):
        """One day's laser rows (weighed, with their sheets in 'std') between `lasers`, the lasers that take work that
        day: a (model, thk) nest group goes whole to one laser that cuts its thickness in Plant setup, by its minutes
        on each (machines.share; a library with no parameters at all: by its sheets). A thickness none of them cuts
        stays planned on them and is listed. split (#550, ADR 0070): a group that leaves one laser with most of the
        day is then split between the lasers by units (machines.split, by_units above; ahead = by_units').
        -> (the day's rows with their laser in 'machine', {laser: its minutes}, [(model, thk)] no laser cuts,
            [(model, thk, {laser: units})] the groups split)"""
        cut = {t: [k for k in lasers if MC.cuts(k, t, self.ms)] for t in dl.thk.unique()}
        by = {k: 'min:' + k if self.tab else 'std' for k in lasers}
        W = {k: dl.groupby(['model', 'thk'])[by[k]].sum().to_dict() for k in lasers}
        asg = MC.share(W, cut.get)
        D, cuts = dl.assign(machine=[asg[g] for g in zip(dl.model, dl.thk)]), []
        if split: D, cuts = by_units(D, W, asg, cut.get, by, ahead)
        return D, {k: float(D.loc[D.machine == k, 'min:' + k].sum()) for k in lasers}, [g for g in asg if not cut[g[1]]], cuts

    def notes(self, rows):
        """what the plan's hours rest on, for the build's record: each laser's speed setting, and every (machine,
        material class, thickness) of the rows that had no row of its own. rows = (machine, material, thk) of the plan"""
        seen = sorted({(m, material_class(mat), float(t)) for m, mat, t in rows})
        est = [f'{m} {cls} {t:g} mm: {how}' for m, cls, t in seen for how in [figure(self.tab, MC.CODE.get(m), cls, t)[2]] if how]
        ms = sorted({m for m, _, _ in seen})
        return dict(source='laser cut parameters (library) x each machine\'s speed setting (Plant setup); cut, pierces and handling per sheet',
                    speed_pct={m: round(MC.speed(m, self.ms) * 100, 1) for m in ms},
                    handling_min={m: round(MC.handling(m, self.ms), 2) for m in ms}, estimated=est)
