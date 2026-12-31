"""Nesting view. Reads the nesting outputs a plan build wrote (nest_blocks.csv, nest_placements.csv, pull_ahead.csv,
remnants.csv, nest_img/*.png, nest_dxf/index.csv + its DXF / ZIP files). Nothing is nested or recalculated here: figures are the build's own, only summed.

Where the outputs are (PLAN_OUT of the build):
  - a plan folder of the first build script (run_all.py, removed 13-12, ADR 0073): the plan folder itself (beside Cutting_Plan_W48_TX_<ver>.xlsx)
  - run_thu.py (demand-file runner, also the app's TX_APP_* folders): <plan folder>/_run/out. run_thu.py deletes _run at
    every run, so only the LAST run's outputs are there; hand-kept copies are named _run_<tag>/out.
The outputs are matched to the Excel by its block tabs (the Excel's nesting tabs = nest_blocks.csv 'block'), so outputs
of another run in the same folder are never shown as this plan's nesting."""
import csv, glob, json, os, re, subprocess, threading
from .common import background, inside

_CACHE, _CLOCK = {}, threading.Lock()
DXF_TIMEOUT_S = 1800                       # a week's DXF takes seconds to a minute
_DXF, _DXF_LOCK = set(), threading.Lock()  # #376 Make DXF files: the nesting output folders whose DXF is being made
_DAY_A = re.compile(r'^(\d\d-[A-Z][a-z]{2}) ([A-Z][a-z]{2})$')     # '03-Dec Thu' (demand-file runner)
_DAY_B = re.compile(r'^([A-Z][a-z]{2}) (\d\d-[A-Z][a-z]{2})$')     # 'Tue 01-Dec' (W48 build)
_AFTER_BLOCKS = ('Build info',)


def _f(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def _i(v, d=0):
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return d


def _ways(r):
    """how a block of nest_blocks.csv was laid: the way taken, every way tried as the file writes it, the reason and the
    programs of the sheets as cut. Nothing of a plan built before these columns."""
    if 'ways' not in r or 'programs_cut' not in r:
        return {}
    return dict(way=r.get('nest_layout') or '', way_programs=_i(r.get('programs'), None), ways=r['ways'] or '',
                choice=r.get('nest_choice') or '', programs_cut=_i(r['programs_cut']))


def _day_key(s):
    """('03-Dec', 'Thu') from either day label form; None if neither."""
    s = str(s).strip()
    m = _DAY_A.match(s)
    if m:
        return m.group(1), m.group(2)
    m = _DAY_B.match(s)
    return (m.group(2), m.group(1)) if m else None


def _read(path):
    if not os.path.exists(path) or os.path.getsize(path) < 5:
        return []
    with open(path, encoding='utf-8-sig', errors='replace', newline='') as f:
        return list(csv.DictReader(f))


def _resolve(cfg, plan_rel):
    """plan Excel (or plan folder -> its newest Cutting_Plan*.xlsx) inside 90_Plans."""
    root = os.path.join(cfg['library_root'], '90_Plans')
    p = os.path.normpath(os.path.join(cfg['library_root'], plan_rel))
    if not inside(root, p) or not os.path.exists(p):
        raise FileNotFoundError(plan_rel)
    if os.path.isdir(p):
        xs = [x for x in glob.glob(os.path.join(p, 'Cutting_Plan*.xlsx')) if not os.path.basename(x).startswith('~$')]
        if not xs:
            raise FileNotFoundError(plan_rel)
        p = max(xs, key=os.path.getmtime)
    return p


def _excel_info(xlsx):
    """Sheet names of the plan Excel: day sheets, nesting block tabs, nesting engine (Build info). Read-only, no formulas."""
    import warnings
    import openpyxl
    warnings.filterwarnings('ignore', category=UserWarning, module='openpyxl')
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    try:
        names = wb.sheetnames
        stop = next((i for i, n in enumerate(names) if n in _AFTER_BLOCKS or n.startswith('Data_')), len(names))
        days = [n for n in names[:stop] if _day_key(n)]
        tabs = names[names.index('Remnants') + 1:stop] if 'Nesting' in names and 'Remnants' in names else []
        engine, mode = None, None
        if 'Build info' in names:
            for r in wb['Build info'].iter_rows(max_col=2, values_only=True):
                k = str(r[0] or '') if r else ''
                if k.startswith('Nesting engine'):
                    engine = r[1]
                elif k == 'Mode':
                    mode = r[1]
        return dict(has_nesting='Nesting' in names, days=days, tabs=tabs, engine=engine, mode=mode)
    finally:
        wb.close()


def _candidates(xlsx):
    folder = os.path.dirname(xlsx)
    c = [folder, os.path.join(folder, '_run', 'out')] + sorted(glob.glob(os.path.join(folder, '_run*', 'out')))
    out, seen = [], set()
    for d in (os.path.abspath(x) for x in c):
        if os.path.normcase(d) in seen:
            continue
        seen.add(os.path.normcase(d))
        nb = os.path.join(d, 'nest_blocks.csv')
        if os.path.exists(nb):
            out.append((d, os.path.getmtime(nb), os.path.getsize(nb)))
    return out


def _pick(xlsx, info, cands):
    """The output folder whose blocks are exactly the Excel's nesting tabs (nearest in time if several)."""
    tabs = set(info['tabs']); xm = os.path.getmtime(xlsx)
    best, near = None, None
    for d, m, size in cands:
        rows = _read(os.path.join(d, 'nest_blocks.csv'))
        if not rows:
            continue
        blocks = {r.get('block') for r in rows}
        if blocks == tabs:
            if best is None or abs(m - xm) < abs(best[1] - xm):
                best = (d, m, rows)
        elif tabs and len(blocks & tabs) >= 0.9 * len(tabs) and len(blocks) == len(tabs):
            near = near or (d, m, rows)     # same blocks but some tab renamed (duplicate tab name made unique by openpyxl)
    return best, near


def read_nesting(cfg, plan_rel):
    """Nesting of one plan, by day (plan day labels) and block, with per-day and total summaries and the block images
    (paths relative to library_root, served by /api/download?path=). {'available': False, 'reason': ...} if there is none."""
    root = cfg['library_root']
    try:
        xlsx = _resolve(cfg, plan_rel)
    except FileNotFoundError:
        return dict(available=False, reason=f'plan not found: {plan_rel}')
    cands = _candidates(xlsx)
    # its DXF files change without a new nesting (#376): both ends of an export write their last file (ALL_DXF.zip / ERROR.txt)
    ends = tuple(_mtime(os.path.join(d, 'nest_dxf', f)) for d, _, _ in cands for f in ('ALL_DXF.zip', 'ERROR.txt'))
    key = (xlsx, os.path.getmtime(xlsx), tuple(cands), ends)
    with _CLOCK:
        res = _CACHE.get(key)
    if res is None:
        res = _build(root, xlsx, cands)
        with _CLOCK:
            if len(_CACHE) > 20:
                _CACHE.clear()
            _CACHE[key] = res
    with _DXF_LOCK:
        running = res.get('available') and os.path.join(root, res['source']) in _DXF
    return dict(res, dxf_running=True) if running else res        # the cached result itself otherwise


def _mtime(p):
    return os.path.getmtime(p) if os.path.exists(p) else 0


def missing(x):
    """[{no, model, part, thk, pieces, why}] of a row of nest_dxf/index.csv: its parts without a sure drawing. A nesting made before
    31-12 has them as text alone: the parts are named, the reason is that of today"""
    if x.get('missing'): return json.loads(x['missing'])
    if not _i(x.get('check_pieces')): return []
    named = {int(m[1]): m for p in re.split(r'; (?=#\d+ )', x.get('parts') or '') if (m := re.fullmatch(r'#(\d+) (\S+) \S* ?(.*) x(\d+)', p))}
    return [dict(no=n, model=named[n][2], part=named[n][3], thk=_f(x.get('thk_mm')), pieces=int(named[n][4]), why='no sure drawing of it')
            for n in map(int, re.findall(r'(?:^|; )#(\d+): ', x.get('check') or '')) if n in named]


def dxf_running():
    """a Make DXF files job runs now (the stop / update scripts wait for it)"""
    with _DXF_LOCK:
        return bool(_DXF)


def make_dxf(cfg, plan_rel):
    """#376: the cut-ready DXF files of a plan nested before the DXF export (08-12), or whose export failed, made from its
    own nesting files (engine nest_dxf.py on the build's output folder, in the background): nothing is nested again and
    no figure of the plan changes. The Nesting tab shows the files once it ends (dxf_running meanwhile), or nest_dxf/ERROR.txt."""
    res = read_nesting(cfg, plan_rel)
    if not res.get('available'):
        raise ValueError('This plan has no nesting: generate the nesting first')
    out_dir = os.path.join(cfg['library_root'], res['source'])
    with _DXF_LOCK:
        if out_dir in _DXF:
            raise ValueError('The DXF files of this plan are being made')
        _DXF.add(out_dir)
    threading.Thread(target=_dxf_job, args=(cfg, out_dir), daemon=True).start()
    return dict(started=True)


def _dxf_job(cfg, out_dir):
    from . import project_library
    from .runner import engine_env
    script = os.path.join(cfg['engine_dir'], 'plan_build', 'plan', 'nest_dxf.py')
    cmd, kw = background([cfg['python'], '-u', script, out_dir])
    err = None                  # the engine writes nest_dxf/ERROR.txt itself when the export fails
    try:
        subprocess.run(cmd, cwd=os.path.dirname(script), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       env=engine_env(project_library.above(out_dir), CL_ROOT=cfg['library_root']), timeout=DXF_TIMEOUT_S, **kw)
    except subprocess.TimeoutExpired:      # never 'running' for ever (busy() would hold the app's stop / update)
        err = f'DXF export failed: stopped after {DXF_TIMEOUT_S // 60} minutes'
    except Exception as e:      # the engine could not be started
        err = f'DXF export failed: {type(e).__name__}: {e}'
    if err:
        try:
            d = os.path.join(out_dir, 'nest_dxf'); os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, 'ERROR.txt'), 'w', encoding='utf-8') as fh: fh.write(err[:300] + '\n')
        except OSError: pass
    with _DXF_LOCK:
        _DXF.discard(out_dir)


def _build(root, xlsx, cands):
    rel = lambda p: os.path.relpath(p, root)
    base = dict(plan=rel(xlsx))
    try:
        info = _excel_info(xlsx)
    except Exception as e:
        return dict(base, available=False, reason=f'plan Excel could not be read ({type(e).__name__}: {e})'[:300])
    if not info['has_nesting']:
        return dict(base, available=False, reason='plan built without nesting (no Nesting sheet in the Excel)', engine=info['engine'])
    if not cands:
        return dict(base, available=False, reason='nesting outputs (nest_blocks.csv) not found beside the plan or in _run/out', engine=info['engine'])
    best, near = _pick(xlsx, info, cands)
    warnings = []
    if best is None and near is not None:
        best = near
        warnings.append('nest_blocks.csv blocks and the Excel nesting tabs differ in some names; shown from the closest output')
    if best is None:
        return dict(base, available=False, engine=info['engine'],
                    reason='nesting outputs on disk belong to another run (blocks differ from this Excel; run_thu.py keeps only the last run in _run/out)')
    out_dir, _, blocks = best
    PL = _read(os.path.join(out_dir, 'nest_placements.csv'))
    PU = _read(os.path.join(out_dir, 'pull_ahead.csv'))
    RM = _read(os.path.join(out_dir, 'remnants.csv'))
    true_shapes = bool(PL) and 'geom_wkt' in PL[0] and any(r.get('geom_wkt') for r in PL)

    # nest day label -> plan day label (sheet name of the plan Excel)
    pk = {_day_key(d): d for d in info['days']}
    nest_days = list(dict.fromkeys(r['day'] for r in blocks))
    dmap = {d: (d if d in info['days'] else pk.get(_day_key(d), d)) for d in nest_days}
    unmatched = [d for d in nest_days if dmap[d] not in info['days']]
    if unmatched:
        warnings.append('nest days not among the plan day sheets: ' + ', '.join(unmatched))

    # images: nest_img/<day[:3]>_N<i>_L<k>.png (nesting.add_to_workbook). Two days with the same first 3 characters
    # (e.g. 'Thu 03-Dec' and 'Thu 10-Dec') write the same file names: the later day overwrites the earlier one.
    pref = {}
    for d in nest_days:
        pref.setdefault(d[:3], []).append(d)
    clash = {d for ds in pref.values() if len(ds) > 1 for d in ds[:-1]}
    if clash:
        warnings.append('drawings of ' + ', '.join(dmap[d] for d in sorted(clash, key=nest_days.index)) +
                        ' were overwritten by a later day with the same file prefix (build naming): not shown')
    img_dir = os.path.join(out_dir, 'nest_img')
    # cut-ready DXF per layout (nest_dxf.py, Beda 08-12): nest_dxf/index.csv -> file + the parts it has no sure drawing of (its file is a draft then)
    dxf_dir = os.path.join(out_dir, 'nest_dxf')
    dxf = {(r['block'], _i(r.get('layout'))): r for r in _read(os.path.join(dxf_dir, 'index.csv'))}
    day_zip = {}                                      # by the nest day (nest_blocks.csv 'day'); the label may differ (run_thu.py)
    for r in dxf.values():
        day_zip.setdefault(r.get('nest_day') or r['day'], r.get('day_zip') or '')
    if os.path.exists(os.path.join(dxf_dir, 'ERROR.txt')):
        with open(os.path.join(dxf_dir, 'ERROR.txt'), encoding='utf-8', errors='replace') as f:
            warnings.append(f.read().strip()[:300])

    lay = {}
    for r in PL:
        k = (r['block'], _i(r.get('layout')))
        x = lay.setdefault(k, dict(layout=k[1], sheets=_i(r.get('repeat'), 1), pieces=0))
        x['pieces'] += 1
    rem = {}
    for r in RM:
        x = rem.setdefault(r['block'], dict(remnant_sheets=0, offcuts=0, offcut_m2=0.0))
        if r.get('kind') == 'full sheet':
            x['remnant_sheets'] += 1
        elif r.get('kind') == 'offcut':
            x['offcuts'] += 1; x['offcut_m2'] += _f(r.get('area_m2'))
    pulled = {}
    for r in PU:
        k = (r['to_day'], r['machine'], r['material'], _f(r['thk_mm']), r['sheet'])
        pulled[k] = pulled.get(k, 0) + _i(r.get('pieces'))

    by_day = {}
    for r in blocks:
        d, tab = r['day'], r['block']
        m = re.search(r' N(\d+) ', tab)
        sw, sh = (int(v) for v in r['sheet'].split('x'))
        n_lay = _i(r.get('layouts'))
        lays = sorted((v for (b, _), v in lay.items() if b == tab), key=lambda v: v['layout']) or \
            [dict(layout=k, sheets=None, pieces=None) for k in range(1, n_lay + 1)]
        for L in lays:
            p = os.path.join(img_dir, f'{d[:3]}_N{int(m.group(1)):02d}_L{L["layout"]:02d}.png') if m else None
            L['image'] = rel(p) if p and d not in clash and os.path.exists(p) else None
            x = dxf.get((tab, L['layout'])) or {}
            f = os.path.join(dxf_dir, x['file']) if x.get('file') else None      # #430: a layout with an overlap has no file
            L['dxf'] = rel(f) if f and os.path.exists(f) else None
            L['dxf_check'] = _i(x.get('check_pieces'))
            L['dxf_missing'], L['dxf_borrowed'] = missing(x), json.loads(x.get('borrowed') or '[]')
            L['dxf_near'], L['dxf_near_text'] = _i(x.get('near_cuts')), x.get('near_text') or ''          # none in a nesting made before D250
        drawn = _i(r.get('drawing_sheets')); util = _f(r.get('drawing_util_pct'))
        rm = rem.get(tab, dict(remnant_sheets=0, offcuts=0, offcut_m2=0.0))
        by_day.setdefault(d, []).append(dict(
            tab=tab, machine=r['machine'], material=r['material'], thk_mm=_f(r['thk_mm']), sheet=r['sheet'],
            net_sheets=round(_f(r.get('plan_net_sheets')), 2), issue_sheets=_i(r.get('plan_issue')),
            raised_from_net=r.get('raised_from_net') or None,
            expected_sheets=_i(r.get('expected_sheets')), drawn_sheets=drawn, layouts=n_lay,
            util_used_pct=_f(r.get('util_used_pct')), util_source=r.get('util_source', ''), drawing_util_pct=util,
            pieces=_i(r.get('pieces')), real_outline_pct=_i(r.get('pct_pieces_real_outline')), edge_mm=_f(r.get('edge_mm')),
            review=bool((r.get('review') or '').strip()), review_text=(r.get('review') or '').strip(),
            pulled_in_pieces=pulled.get((d, r['machine'], r['material'], _f(r['thk_mm']), r['sheet']), 0),
            remnant_sheets=rm['remnant_sheets'], offcuts=rm['offcuts'], offcut_m2=round(rm['offcut_m2'], 2),
            images=[L['image'] for L in lays if L['image']], layout_list=lays,
            **_ways(r),
            _area=sw * sh, _parts_area=util / 100.0 * drawn * sw * sh))

    def summ(bl):
        drawn_a = sum(b['drawn_sheets'] * b['_area'] for b in bl)
        issue_a = sum(b['issue_sheets'] * b['_area'] for b in bl)
        parts_a = sum(b['_parts_area'] for b in bl)
        return dict(blocks=len(bl), net_sheets=round(sum(b['net_sheets'] for b in bl), 2),
                    issue_sheets=sum(b['issue_sheets'] for b in bl), expected_sheets=sum(b['expected_sheets'] for b in bl),
                    drawn_sheets=sum(b['drawn_sheets'] for b in bl), layouts=sum(b['layouts'] for b in bl),
                    pieces=sum(b['pieces'] for b in bl), review=sum(b['review'] for b in bl),
                    remnant_sheets=sum(b['remnant_sheets'] for b in bl), offcuts=sum(b['offcuts'] for b in bl),
                    util_drawn_pct=round(100 * parts_a / drawn_a, 1) if drawn_a else None,     # parts area / drawn sheets area
                    util_issued_pct=round(100 * parts_a / issue_a, 1) if issue_a else None,    # parts area / issued sheets area
                    parts_m2=round(parts_a / 1e6, 1), issued_m2=round(issue_a / 1e6, 1))

    order = {d: i for i, d in enumerate(info['days'])}
    days = []
    for d in sorted(by_day, key=lambda x: (order.get(dmap[x], 99), nest_days.index(x))):
        bl = by_day[d]
        pulls = [dict(from_day=dmap.get(p['from_day'], pk.get(_day_key(p['from_day']), p['from_day'])), machine=p['machine'],
                      material=p['material'], thk_mm=_f(p['thk_mm']), sheet=p['sheet'], model=p['model'], mo=p.get('mo', ''),
                      assy=p['assy'], part=p['part'], pieces=_i(p['pieces']), sheets=_f(p['sheets']))
                 for p in PU if p['to_day'] == d]
        z = os.path.join(dxf_dir, day_zip[d]) if day_zip.get(d) else None
        days.append(dict(day=dmap[d], nest_day=d, summary=summ(bl), pulls_in=pulls, images_overwritten=d in clash, blocks=bl,
                         dxf_zip=rel(z) if z and os.path.exists(z) else None))
    allb = [b for x in days for b in x['blocks']]
    total = summ(allb)
    total['pull_pieces'] = sum(_i(p.get('pieces')) for p in PU)
    total['pull_sheets'] = round(sum(_f(p.get('sheets')) for p in PU), 2)
    for b in allb:
        b.pop('_area'); b.pop('_parts_area')
    kpis = [dict(material=r['material'], thk_mm=_f(r['thk_mm'], None), sheet=r['sheet'], blocks=_i(r['blocks']), sheets=_i(r['sheets']),
                 use_pct=_f(r['use_pct']), operator_pct=_f(r['operator_pct'], None), diff_pts=_f(r['diff_pts'], None),
                 compared_sheets=_i(r['compared_sheets']), compared_use_pct=_f(r['compared_use_pct'], None),
                 weak_sheets=_i(r['weak_sheets']), programs=_i(r['programs']), operator_source=r['operator_source'], note=r['note'])
            for r in _read(os.path.join(out_dir, 'nest_kpis.csv'))]      # #465; none for a nesting made before it
    files = {n: rel(os.path.join(out_dir, n)) for n in ('nest_blocks.csv', 'nest_kpis.csv', 'nest_placements.csv', 'pull_ahead.csv', 'remnants.csv')
             if os.path.exists(os.path.join(out_dir, n))}
    if os.path.exists(os.path.join(dxf_dir, 'ALL_DXF.zip')):
        files['ALL_DXF.zip'] = rel(os.path.join(dxf_dir, 'ALL_DXF.zip'))
    return dict(base, available=True, source=rel(out_dir), files=files, engine=info['engine'], mode=info['mode'],
                true_shapes=true_shapes, days=days, total=total, kpis=kpis, warnings=warnings)
