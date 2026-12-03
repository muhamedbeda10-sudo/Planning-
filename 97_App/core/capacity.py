"""Capacity of a built plan, day by day, from the library's machine data (Beda 03-12: one app, the same plan).

Resources and their day capacity (library 02_Machines, read at request time):
  Bodor 1 / Bodor 2   hours_per_day of BOD1 / BOD2 (machines.csv, 22 h = 2 x (8 + 3 OT)). Load = the engine's own Bodor
                      hours of the plan (_run/plan/other.json 'load' = build_xlsx3: minutes of every row, the same figure
                      the release check prints), so the app shows ONE number (audit 03-12, Beda: no duplicated logic).
                      A plan without that file (older builds): estimate = sheets to issue x minutes per sheet of the
                      thickness (sheet_cut_times.csv, 1220x2440, scaled by sheet area), flagged in the notes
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
STD_AREA = 1220 * 2440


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
    from . import main_app      # D085 identity + active from Production Control Plant setup, capacity from machines.csv
    rows, msrc, mnotes = main_app.merge_machines(_csv(os.path.join(root, '02_Machines', 'machines.csv')))
    mach = {r['machine_id']: r for r in rows}
    cut = sorted((_f(r['thk_mm']), _f(r['min_per_sheet_1220x2440']), r.get('confidence', ''))
                 for r in _csv(os.path.join(root, '02_Machines', 'sheet_cut_times.csv')) if _f(r.get('thk_mm')) is not None)
    fin = [(_f(r['kva_min'], 0), _f(r['kva_max_excl']), _f(r['units_per_day'])) for r in _csv(os.path.join(root, '02_Machines', 'fin_capacity.csv'))]
    kva = {r['model_id']: _f(r.get('kva')) for r in _csv(os.path.join(root, '10_TX_Library', 'tx_models.csv'))}
    return dict(machines=mach, cut=[c for c in cut if c[1] is not None], fin=[b for b in fin if b[2]], kva=kva,
                machine_source=msrc, machine_notes=mnotes)


def min_per_sheet(cut, thk):
    """minutes for one 1220x2440 sheet of this thickness: the table, linear between two rows, the nearest row outside"""
    if not cut or thk is None:
        return None
    if thk <= cut[0][0]:
        return cut[0][1]
    if thk >= cut[-1][0]:
        return cut[-1][1]
    for (t0, m0, _), (t1, m1, _) in zip(cut, cut[1:]):
        if t0 <= thk <= t1:
            return m0 if t1 == t0 else m0 + (m1 - m0) * (thk - t0) / (t1 - t0)
    return None


def fin_rate(fin, kva):
    if kva is None:
        return None
    for lo, hi, r in fin:
        if kva >= lo and (hi is None or kva < hi):
            return r
    return None


def _sheet_area(size):
    m = re.fullmatch(r'\s*(\d+)\s*[xX×]\s*(\d+)\s*', str(size or ''))
    return int(m.group(1)) * int(m.group(2)) if m else None


def _bodor_id(machine):
    m = re.search(r'(\d+)\s*$', str(machine or ''))
    return f'BOD{m.group(1)}' if m and str(machine).lower().startswith('bodor') else None


def _rate_low(v):
    m = re.match(r'\s*(\d+(?:\.\d+)?)', str(v or ''))
    return float(m.group(1)) if m else None


def compute(plan, lib, day_limits, bodor_load=None):
    """plan = plans.read_plan() result; lib = library(); day_limits = {day label: {assy: units}};
    bodor_load = {day label: {'Bodor 1': h, 'Bodor 2': h}} of the engine (other.json), None = estimate -> capacity view."""
    days = list(plan['days'])
    res, cells, notes = {}, [], list(lib.get('machine_notes') or [])
    off = sorted(m for m, r in lib['machines'].items() if r.get('active') == 'no')
    if off:
        notes.append('Not active in Plant setup (no capacity): ' + ', '.join(off))

    def res_add(rid, **kw):
        res.setdefault(rid, dict(id=rid, **kw))

    # Bodor hours: the engine's own figure when the build wrote it, else sheets to issue x minutes per sheet
    miss_thk = set()
    if bodor_load is None:
        notes.append('Bodor hours estimated from the sheets to issue (this plan has no engine hours file)')
    for d in days:
        load = {}
        if bodor_load is not None:
            for mch, h in (bodor_load.get(d) or {}).items():
                mid = _bodor_id(mch)
                if mid:
                    load[mid] = load.get(mid, 0) + (_f(h, 0) or 0)
        for r in ([] if bodor_load is not None else plan['issue'].get(d, [])):
            mid = _bodor_id(r.get('machine'))
            if not mid or r.get('machine') == 'Total':
                continue
            n = _f(r.get('issue'), 0) or 0
            mps = min_per_sheet(lib['cut'], _f(r.get('thk')))
            area = _sheet_area(r.get('size')) or STD_AREA
            if mps is None:
                miss_thk.add(r.get('thk')); continue
            load[mid] = load.get(mid, 0) + n * mps * area / STD_AREA / 60
        for mid in sorted(set(load) | {m for m in lib['machines'] if m.startswith('BOD')}):
            m = lib['machines'].get(mid, {})
            cap = 0.0 if m.get('active') == 'no' else _f(m.get('hours_per_day'))
            res_add(mid, name=m.get('machine_name') or mid, kind='machine', unit='h', confidence=m.get('confidence') or '',
                    source=f"{lib.get('machine_source') or 'library'}: machine; 02_Machines/machines.csv hours_per_day; load = " + ("the plan's Bodor minutes (same as the release check)"
                                                                                 if bodor_load is not None else 'sheets to issue x sheet_cut_times.csv minutes'))
            cells.append(dict(day=d, resource=mid, load=round(load.get(mid, 0), 2), capacity=cap))
    if miss_thk:
        notes.append(f'No cutting time for thickness {sorted(miss_thk, key=str)} in sheet_cut_times.csv: those sheets are not counted')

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
                source=f"02_Machines/machines.csv HEG rate {hm.get('rate_value')} {hm.get('rate_unit') or ''} (lower figure)".strip())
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
    for a in ASSY:
        res_add(a, name={'CF': 'Core frame (CF)', 'TC': 'Top cover (TC)', 'TN': 'Tank (TN)', 'CB': 'Cable box (CB)'}[a],
                kind='assembly', unit='units', confidence='High', source='the plan day limit (per_day_units, D074)')
        for d in days:
            cells.append(dict(day=d, resource=a, load=units.get((d, a), 0), capacity=(day_limits.get(d) or {}).get(a)))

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


def day_limits(folder, days_dates):
    """per day label: {assy: units} of the plan (capacity.json in _run/plan; overrides per date)"""
    p = os.path.join(folder, '_run', 'plan', 'capacity.json')
    cap = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
    pu = cap.get('per_day_units') or {a: 30 for a in ASSY}
    ov = {o['date']: o.get('units') or {} for o in cap.get('capacity_overrides') or []}
    return {d: {a: int(ov.get(days_dates.get(d), {}).get(a, pu.get(a, 30))) for a in ASSY} for d in days_dates}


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
    bl = None
    if os.path.exists(oj):
        try:
            bl = json.load(open(oj, encoding='utf-8')).get('load')
        except (OSError, ValueError):
            bl = None
    out = compute(plan, library(cfg), day_limits(folder, {d: dates.get(d) for d in plan['days']}), bl)
    out['dates'] = {d: dates.get(d) for d in plan['days']}
    ov = os.path.join(folder, 'overflow.csv')
    out['overflow'] = []
    if os.path.exists(ov):
        out['overflow'] = _csv(ov)
    return out
