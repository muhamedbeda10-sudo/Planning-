"""Capacity of a built plan, day by day, from the library's machine data (Beda 03-12: one app, the same plan).

Resources and their day capacity (library 02_Machines, read at request time):
  Bodor 1 / Bodor 2   hours_per_day of BOD1 / BOD2 (machines.csv, 22 h = 2 x (8 + 3 OT)). Load = the engine's own Bodor
                      hours of the plan (_run/plan/other.json 'load' = build_xlsx3: minutes of every row, the same figure
                      the release check prints), so the app shows ONE number (audit 03-12, Beda: no duplicated logic).
                      What those minutes rest on is the build's own note (other.json 'cut_time', #493, ADR 0057: the
                      library's laser cut parameters x each machine's speed setting), shown in the notes.
                      A plan without that file (built before the engine kept its hours): no Bodor load, said in the
                      notes (the old per-thickness estimate left with Sheet cut times, #774)
  Fin machine         one day per day; a fin set of a unit uses 1 / rate of the day, rate by kVA (fin_capacity.csv, D030)
  Hegstar             frame sets per day = the lower figure of machines.csv HEG rate (45-50 -> 45); load = TN units on
                      Hegstar that day (one frame set per tank)
  Assemblies CF / TC / TN / CB   units per day = per_day_units of the plan (capacity.json of the build, overrides per
                      date, D074); load = units cut that day (Data_Units)
Utilisation = load / capacity. The bottleneck is the resource + day with the highest utilisation. Nothing here changes
the plan: it reads the plan file and the library. Confidence of each figure is the library's own (machines.csv)."""
import csv, json, math, os, re
from .common import inside

ASSY = ('CF', 'TC', 'TN', 'CB')


def _machine_figures(lib):
    """where the machines' hours and rates come from: Plant setup (ADR 0043 step 5), or the library file when not connected"""
    return 'Plant setup' if lib.get('machine_source') == 'Production Control' else '02_Machines/machines.csv'


def _csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def _f(v, d=None):
    try:
        x = float(str(v).strip())
        return x if math.isfinite(x) else d
    except (TypeError, ValueError):
        return d


def library(cfg):
    """machine figures from the library (read each time: Beda edits them in the library)"""
    root = cfg['library_root']
    rows, msrc, mnotes = [dict(r, source='library') for r in _csv(os.path.join(root, '02_Machines', 'machines.csv'))], 'library', []   # ADR 0110: its own file
    mach = {r['machine_id']: r for r in rows}
    fin = [(_f(r['kva_min'], 0), _f(r['kva_max_excl']), _f(r['units_per_day'])) for r in _csv(os.path.join(root, '02_Machines', 'fin_capacity.csv'))]
    kva = {r['model_id']: _f(r.get('kva')) for r in _csv(os.path.join(root, '10_TX_Library', 'tx_models.csv'))}
    return dict(machines=mach, fin=[b for b in fin if b[2]], kva=kva,
                machine_source=msrc, machine_notes=mnotes)


def fin_rate(fin, kva):
    if kva is None:
        return None
    for lo, hi, r in fin:
        if kva >= lo and (hi is None or kva < hi):
            return r
    return None


def _bodor_id(machine):
    m = re.search(r'(\d+)\s*$', str(machine or ''))
    return f'BOD{m.group(1)}' if m and str(machine).lower().startswith('bodor') else None


def _rate_low(v):
    m = re.match(r'\s*(\d+(?:\.\d+)?)', str(v or ''))
    return float(m.group(1)) if m else None


def cut_time_notes(ct):
    """what the plan's Bodor hours rest on, in the build's own words (other.json 'cut_time'; none on a plan built
    before #493)"""
    if not ct:
        return []
    hm = ct.get('handling_min') or {}
    pct = ', '.join(f'{m} at {p:g} %' + (f', {hm[m]:g} min a 1220 x 2440 sheet' if hm.get(m) else '') for m, p in sorted((ct.get('speed_pct') or {}).items()))
    out = [f"Bodor hours: {ct.get('source')}" + (f' ({pct})' if pct else '')]
    if ct.get('estimated'):
        out.append('No laser parameters of their own, read from another row: ' + '; '.join(ct['estimated']))
    return out


def compute(plan, lib, day_limits, bodor_load=None, cut_time=None, over=None):
    """plan = plans.read_plan() result; lib = library(); day_limits = {day label: {assy: units}};
    bodor_load = {day label: {'Bodor 1': h, 'Bodor 2': h}} of the engine (other.json), None = no Bodor load; cut_time = the
    build's note on those hours (other.json); over = {day label: {assy: units}} a Fit-the-nesting plan cuts over the day
    limit on purpose (ADR 0067) -> capacity view."""
    days = list(plan['days'])
    res, cells, notes = {}, [], list(lib.get('machine_notes') or []) + cut_time_notes(cut_time)
    off = sorted(m for m, r in lib['machines'].items() if r.get('active') == 'no')
    if off:
        notes.append('Not active in Plant setup (no capacity): ' + ', '.join(off))

    def res_add(rid, **kw):
        res.setdefault(rid, dict(id=rid, **kw))

    # Bodor hours: the engine's own figure (other.json); a plan built before the engine kept them shows no Bodor load
    if bodor_load is None:
        notes.append('No Bodor hours: this plan was built before the engine kept them (rebuild it to see them)')
    for d in ([] if bodor_load is None else days):
        load = {}
        for mch, h in (bodor_load.get(d) or {}).items():
            mid = _bodor_id(mch)
            if mid:
                load[mid] = load.get(mid, 0) + (_f(h, 0) or 0)
        for mid in sorted(set(load) | {m for m in lib['machines'] if m.startswith('BOD')}):
            m = lib['machines'].get(mid, {})
            cap = 0.0 if m.get('active') == 'no' else _f(m.get('hours_per_day'))
            res_add(mid, name=m.get('machine_name') or mid, kind='machine', unit='h', confidence=m.get('confidence') or '',
                    source=f"{_machine_figures(lib)} hours_per_day; load = the plan's Bodor minutes (same as the release check)")
            cells.append(dict(day=d, resource=mid, load=round(load.get(mid, 0), 2), capacity=cap))

    # Fin machine: day share of the fin sets of the day (1 / rate by kVA)
    fm = lib['machines'].get('FIN', {})
    no_kva = set()
    if plan.get('fins'):
        res_add('FIN', name=fm.get('machine_name') or 'Fin machine', kind='machine', unit='day share', confidence=fm.get('confidence') or '',
                source='02_Machines/fin_capacity.csv: a unit uses 1 / (units per day of its kVA band) of the day')
        for d in days:
            seen, share = set(), 0.0
            for r in plan['fins']:
                if r.get('Day') != d:
                    continue
                k = (r.get('Model (BOM)'), r.get('MO'))
                if k in seen:
                    continue
                seen.add(k)
                rate = fin_rate(lib['fin'], lib['kva'].get(r.get('Model (BOM)')))
                if not rate:
                    no_kva.add(r.get('Model (BOM)')); continue
                share += (_f(r.get('Units'), 0) or 0) / rate
            cells.append(dict(day=d, resource='FIN', load=round(share, 3), capacity=1.0))
    if no_kva:
        notes.append(f'No kVA band for {", ".join(sorted(map(str, no_kva)))}: their fins are not counted')

    # Hegstar: frame sets (TN units on Hegstar) per day against the lower figure of its rate
    hm = lib['machines'].get('HEG', {})
    hcap = _rate_low(hm.get('rate_value'))
    heg = [r for r in plan.get('profiles') or [] if str(r.get('Machine') or '').lower().startswith('hegstar')]
    if heg and hcap:
        res_add('HEG', name=hm.get('machine_name') or 'Hegstar', kind='machine', unit='frame sets', confidence=hm.get('confidence') or '',
                source=f"{_machine_figures(lib)} HEG rate {hm.get('rate_value')} {hm.get('rate_unit') or ''} (lower figure)".strip())
        for d in days:
            u = {}
            for r in heg:
                if r.get('Day') == d and r.get('Assy') == 'TN':
                    k = (r.get('Model (BOM)'), r.get('MO'))
                    u[k] = max(u.get(k, 0), _f(r.get('Units'), 0) or 0)
            cells.append(dict(day=d, resource='HEG', load=sum(u.values()), capacity=hcap))

    # Assemblies: units per day against the plan's own day limit
    units = {}
    for r in plan.get('finished') or []:
        for a in ASSY:
            units[(r['day'], a)] = units.get((r['day'], a), 0) + (_f(r.get(a), 0) or 0)
    # ADR 0067: the units a Fit-the-nesting plan cuts over the day limit on purpose are part of that day's limit here,
    # so the day reads full, not over capacity; the source and a note say so (the week's capacity holds them too)
    over = over or {}
    over_on = lambda d, a: int((over.get(d) or {}).get(a, 0))
    more = {a: sum(over_on(d, a) for d in days) for a in ASSY}
    for a in ASSY:
        res_add(a, name={'CF': 'Core frame (CF)', 'TC': 'Top cover (TC)', 'TN': 'Tank (TN)', 'CB': 'Cable box (CB)'}[a],
                kind='assembly', unit='units', confidence='High',
                source='the plan day limit (per_day_units, D074)' + (f' + the {more[a]} units cut over it on purpose (Fit the nesting, ADR 0067)' if more[a] else ''))
        for d in days:
            lim = (day_limits.get(d) or {}).get(a)
            cells.append(dict(day=d, resource=a, load=units.get((d, a), 0), capacity=None if lim is None else lim + over_on(d, a)))
    if any(more.values()):
        notes.append('Fit the nesting (ADR 0067): ' + ', '.join(f'{a} {n}' for a, n in more.items() if n)
                     + " units are cut over the day limit on purpose. A day's limit here includes them, so the day reads full")

    for c in cells:
        cap = c['capacity']
        c['util'] = None if cap is None else (round(c['load'] / cap, 4) if cap > 0 else (None if c['load'] <= 0 else float('inf')))
    hot = [c for c in cells if c['util'] is not None and c['load'] > 0]
    worst = max(hot, key=lambda c: c['util'], default=None)
    by = []
    for rid, r in res.items():
        cs = [c for c in cells if c['resource'] == rid]
        lt = sum(c['load'] for c in cs); ct = sum(c['capacity'] or 0 for c in cs)
        pk = max((c for c in cs if c['util'] is not None), key=lambda c: c['util'], default=None)
        by.append(dict(r, load=round(lt, 2), capacity=round(ct, 2), util=round(lt / ct, 4) if ct > 0 else None,
                       peak_day=pk['day'] if pk else None, peak_util=pk['util'] if pk else None,
                       over_days=sum(1 for c in cs if c['util'] is not None and c['util'] > 1 + 1e-9)))
    by.sort(key=lambda r: -(r['peak_util'] or 0))
    for x in cells + by:                      # JSON has no infinity: load with no capacity is flagged instead
        for k in ('util', 'peak_util'):
            if x.get(k) == float('inf'):
                x[k] = None; x['no_capacity'] = True
    return dict(days=days, resources=by, cells=cells, notes=notes,
                bottleneck=dict(resource=worst['resource'], name=res[worst['resource']]['name'], day=worst['day'],
                                util=None if worst['util'] == float('inf') else worst['util']) if worst else None)


def _plan_capacity_json(folder):
    """capacity.json of a plan folder (_run/plan): the day limits the plan was made with ({} = a plan with none)"""
    p = os.path.join(folder, '_run', 'plan', 'capacity.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}


def day_limits(folder, days_dates):
    """per day label: {assy: units} of the plan (capacity.json in _run/plan; overrides per date)"""
    cap = _plan_capacity_json(folder)
    pu = cap.get('per_day_units') or {a: 30 for a in ASSY}
    ov = {o['date']: o.get('units') or {} for o in cap.get('capacity_overrides') or []}
    return {d: {a: int(ov.get(days_dates.get(d), {}).get(a, pu.get(a, 30))) for a in ASSY} for d in days_dates}


def units_over_limit(folder):
    """per day label: {assy: units} a Fit-the-nesting plan cuts over the day limit on purpose (ADR 0067); {} for every other plan"""
    return _plan_capacity_json(folder).get('units_over_limit') or {}


def plan_capacity(cfg, rel):
    from . import plans
    xl = os.path.join(cfg['library_root'], rel)
    if not inside(os.path.join(cfg['library_root'], '90_Plans'), xl) or not os.path.isfile(xl):
        raise FileNotFoundError(rel)
    plan = plans.read_plan(cfg, rel)
    folder = os.path.dirname(xl)
    sr = os.path.join(folder, 'schedule_report.json')
    dates = {x['day']: x['date'] for x in json.load(open(sr, encoding='utf-8'))['per_day']} if os.path.exists(sr) else {}
    oj = os.path.join(folder, '_run', 'plan', 'other.json')
    other = {}
    if os.path.exists(oj):
        try:
            other = json.load(open(oj, encoding='utf-8'))
        except (OSError, ValueError):
            other = {}
    out = compute(plan, library(cfg), day_limits(folder, {d: dates.get(d) for d in plan['days']}), other.get('load'), other.get('cut_time'),
                  units_over_limit(folder))
    out['dates'] = {d: dates.get(d) for d in plan['days']}
    ov = os.path.join(folder, 'overflow.csv')
    out['overflow'] = []
    if os.path.exists(ov):
        out['overflow'] = _csv(ov)
    return out
