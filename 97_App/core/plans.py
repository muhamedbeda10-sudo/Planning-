"""Plan viewer. Reads a plan Excel that the build produced (its hidden Data_* sheets and the day issue tables, values
already calculated by Excel/LibreOffice) plus the release-check text next to it. Nothing is recalculated here."""
import glob, json, os, re, threading, warnings
from .common import inside

warnings.filterwarnings('ignore', category=UserWarning, module='openpyxl')
CHECK_RE = re.compile(r'^\s*(\d+)\.\s+(PASS|FAIL)\b\s*(.*)$')
_CACHE, _CLOCK = {}, threading.Lock()
ASSY = ['TN', 'CB', 'TC', 'CF']


def _plan_files(folder, xlsx):
    """release check / flags files that belong to this Excel (same version text)."""
    base = os.path.splitext(os.path.basename(xlsx))[0]
    m = re.match(r'Cutting_Plan_(?:W48_)?(?:TX_)?(.+)$', base)
    tag = m.group(1) if m else base
    out = {}
    for kind, pat in (('check', 'release_check'), ('flags', 'plan_flags')):
        c = [p for p in glob.glob(os.path.join(folder, f'*{pat}*')) if tag in os.path.basename(p)]
        if not c:
            v = re.search(r'(v[\d.]+[\w.-]*)$', tag)
            if v:
                c = [p for p in glob.glob(os.path.join(folder, f'*{pat}*')) if os.path.basename(p).split(f'_{pat}')[0].endswith(v.group(1))]
        out[kind] = sorted(c)[0] if c else None
    return out


# the files a plan offers beside its Excel, each when its build wrote it: id -> path in the plan folder. The PDF is the one
# the release check prints of the whole workbook, nest drawings included; times, late.csv and backlog_same.csv are the
# build's and the scheduler's own.
PLAN_FILES = (('pdf', '_run/plan/ftest/pdf/*.pdf'), ('stage_times', 'stage_times.json'), ('late', 'late.csv'), ('backlog_same', 'backlog_same.csv'))


def offered_files(cfg, folder):
    """[{id, name, path (library-relative, for /api/download), size}] of the PLAN_FILES a plan folder has now"""
    out = []
    for fid, pat in PLAN_FILES:
        for p in sorted(glob.glob(os.path.join(glob.escape(folder), *pat.split('/')))):
            out.append(dict(id=fid, name=os.path.basename(p), path=os.path.relpath(p, cfg['library_root']).replace(os.sep, '/'), size=os.path.getsize(p)))
    return out


def release_ok(verdict):
    """Only the builder's affirmative verdict, including older counted reports."""
    m = re.fullmatch(r'RELEASE OK(?: \((\d+)/(\d+)\))?', (verdict or '').strip())
    return bool(m and (m[1] is None or (int(m[1]) == int(m[2]) > 0)))


def parse_check(path):
    items, verdict = [], None
    if path and os.path.exists(path):
        cur = None
        for line in open(path, encoding='utf-8', errors='replace'):
            line = line.rstrip('\n')
            m = CHECK_RE.match(line)
            if m:
                cur = dict(n=int(m.group(1)), status=m.group(2), text=m.group(3).strip(), detail=[])
                items.append(cur)
            elif line.startswith('RELEASE'):
                verdict = line.strip() if verdict is None else 'RELEASE BLOCKED (multiple verdicts)'
                cur = None
            elif cur is not None and line.startswith('      ') and len(cur['detail']) < 12:
                cur['detail'].append(line.strip())
    passed = sum(1 for i in items if i['status'] == 'PASS')
    if passed < len(items) and release_ok(verdict):
        verdict = 'RELEASE BLOCKED (failed checks)'
    return dict(items=items, verdict=verdict, passed=passed, total=len(items))


def _has_run(folder):
    """Actual cuts belong to a planner run, not to a folder name."""
    try:
        with open(os.path.join(folder, 'app_run_params.json'), encoding='utf-8') as fh:
            params = json.load(fh)
        return isinstance(params, dict) and bool(params.get('run_id'))
    except (OSError, ValueError):
        return False


def list_plans(cfg):
    root = os.path.join(cfg['library_root'], '90_Plans')
    out = []
    for p in glob.glob(os.path.join(root, '**', 'Cutting_Plan*.xlsx'), recursive=True):
        if os.sep + '_run' in p or os.path.basename(p).startswith('~$'):
            continue
        if os.path.exists(os.path.join(os.path.dirname(p), 'CANCELLED')):        # runner.CANCELLED: a build stopped on request is no plan
            continue
        f = _plan_files(os.path.dirname(p), p)
        chk = parse_check(f['check'])
        out.append(dict(name=os.path.basename(p), folder=os.path.relpath(os.path.dirname(p), root),
                        path=os.path.relpath(p, cfg['library_root']), size=os.path.getsize(p), mtime=os.path.getmtime(p),
                        app_run=_has_run(os.path.dirname(p)),
                        check=dict(passed=chk['passed'], total=chk['total'], verdict=chk['verdict'])))
    out.sort(key=lambda x: -x['mtime'])
    return out


def _rows(ws):
    it = ws.iter_rows(values_only=True)
    head = next(it, None)
    if not head:
        return []
    head = [str(h) if h is not None else '' for h in head]
    return [dict(zip(head, r)) for r in it if any(c is not None for c in r)]


def _num(v):
    return v if isinstance(v, (int, float)) else 0


def _cut_in_full(x, kind):
    """ADR 0071: a row of a build's cut_already.csv whose plan row is cut already in full (x, its pieces summed) as the
    plan answers a row of its kind (Data_Bodor / Data_Profiles), with nothing left to cut"""
    row = {'kind': kind, 'Day': x['day'], 'Machine': x.get('machine') or '', 'Model (BOM)': x['model'], 'MO': x['mo'], 'Assy': x['assy'], 'Part': x['part_id'],
           'Units': int(float(x.get('units') or 0)), 'Qty (pcs)': 0, 'Note': 'Cut already before this plan', 'Cut already (pcs)': x['qty']}
    if kind == 'profile':
        return dict(row, Size=x.get('size') or '')
    thk = float(x['thk_mm']) if x.get('thk_mm') not in (None, '') else None
    return dict(row, Material=x.get('material') or '', **{'Thk (mm)': int(thk) if thk is not None and thk.is_integer() else thk,
                'Sheet size': str(x.get('size') or '').replace('x', ' x '), 'Sheets': 0})


def _with_now(cfg, folder, res):
    """what is looked up each time: a file may come after the Excel, a project may get a new version after the plan"""
    from . import project_library
    return dict(res, files=offered_files(cfg, folder), drawings=project_library.drawings(folder, res['models']))


def read_plan(cfg, rel):
    path = os.path.join(cfg['library_root'], rel)
    if not inside(os.path.join(cfg['library_root'], '90_Plans'), path) or not os.path.exists(path):
        raise FileNotFoundError(rel)
    folder = os.path.dirname(path)
    chkf = _plan_files(folder, path)
    # The workbook can stay unchanged when the builder writes the release report.
    check = parse_check(chkf['check'])
    app_run = _has_run(folder)
    key = (path, os.stat(path).st_mtime_ns, chkf['check'], chkf['flags'], json.dumps(check), app_run)
    with _CLOCK:
        if key in _CACHE:
            return _with_now(cfg, folder, _CACHE[key])
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    names = wb.sheetnames
    need = [n for n in ('Data_Bodor', 'Data_Units', 'Data_Sets') if n not in names]
    if need:
        raise ValueError('This plan file has no data sheets: ' + ', '.join(need))
    bodor = _rows(wb['Data_Bodor']); units = _rows(wb['Data_Units']); sets = _rows(wb['Data_Sets'])
    prof = _rows(wb['Data_Profiles']) if 'Data_Profiles' in names else []
    fins = _rows(wb['Data_Fins']) if 'Data_Fins' in names else []
    title = wb[names[0]]['A1'].value
    days = []
    for r in units + sets + bodor:
        d = r.get('Day')
        if d and d not in days:
            days.append(d)
    days = [d for d in names if d in days] + [d for d in days if d not in names]   # sheet order
    issue = {}
    for d in days:
        if d not in names:
            continue
        tab, hdr = [], None
        for r in wb[d].iter_rows(min_row=1, max_row=200, max_col=7, values_only=True):
            if hdr is None:
                if r[1] == 'Machine':
                    hdr = True
                continue
            if r[1] == 'Total':
                tab.append(dict(machine='Total', issue=r[5], net=r[6]))
                break
            if r[1] is None:
                break
            tab.append(dict(machine=r[1], material=r[2], thk=r[3], size=r[4], issue=r[5], net=r[6]))
        issue[d] = tab
    wb.close()
    # finished today per model: complete sets (Data_Sets) + complete assemblies (Data_Units), as on the day sheets
    fin = {}
    for r in sets:
        k = (r['Day'], r['Model (BOM)'])
        fin.setdefault(k, dict(day=r['Day'], model=r['Model (BOM)'], sets=0, **{a: 0 for a in ASSY}))['sets'] += _num(r.get('Sets'))
    for r in units:
        k = (r['Day'], r['Model (BOM)'])
        x = fin.setdefault(k, dict(day=r['Day'], model=r['Model (BOM)'], sets=0, **{a: 0 for a in ASSY}))
        if r.get('Assy') in ASSY:
            x[r['Assy']] += _num(r.get('Units'))
    models = sorted({r['Model (BOM)'] for r in units + sets + bodor if r.get('Model (BOM)')})
    # ADR 0071 (#463): the pieces a row does not cut because they are cut already (the build's cut_already.csv), on the
    # row of their day and order line they were taken off: its Qty is what is left to cut. Pieces no row of their day
    # holds (a row cut already in full is in no sheet of the workbook) are listed in cut_in_full, shaped as a row of
    # their kind with nothing left to cut, so the Machine plan keeps the line
    from . import backlog
    done = backlog.cut_already(os.path.dirname(path)); gone = []
    text = lambda v: str(v or '').strip()
    for rows_, kind in ((bodor, 'sheet'), (prof, 'profile')):
        left = {}
        for x in done:
            if (x.get('kind') or 'sheet') == kind:
                e = left.setdefault((x['day'], x['model'], x['so'], x['mo'], x['assy'], text(x['part_id'])), dict(x, qty=0)); e['qty'] += int(float(x.get('qty') or 0))
        for r in rows_:
            r['Cut already (pcs)'] = left.pop((r.get('Day'), r.get('Model (BOM)'), text(r.get('SO')), text(r.get('MO')), r.get('Assy'), text(r.get('Part'))), {}).get('qty', 0)
        gone += [_cut_in_full(x, kind) for x in left.values()]
    clean = lambda rows, cols: [{c: r.get(c) for c in cols} for r in rows]
    res = dict(
        path=rel, name=os.path.basename(path), title=title, days=days, models=models,
        finished=sorted(fin.values(), key=lambda x: (days.index(x['day']) if x['day'] in days else 99, -x['sets'], x['model'])),
        issue=issue,
        bodor=clean(bodor, ['Day', 'Machine', 'Material', 'Thk (mm)', 'Sheet size', 'Model (BOM)', 'MO', 'Assy', 'Part', 'Part size (mm)', 'Units', 'Qty (pcs)', 'Sheets', 'Note', 'Cut already (pcs)']),
        profiles=clean(prof, ['Day', 'Machine', 'Model (BOM)', 'MO', 'Assy', 'Part', 'Size', 'Units', 'Qty (pcs)', 'Note', 'Cut already (pcs)']),
        cut_already=done, cut_in_full=gone,
        fins=clean(fins, ['Day', 'Machine', 'Model (BOM)', 'MO', 'Assy', 'Part', 'Size', 'Units', 'Panels']),
        check=check, app_run=app_run,
        check_path=os.path.relpath(chkf['check'], cfg['library_root']) if chkf['check'] else None,
        flags_path=os.path.relpath(chkf['flags'], cfg['library_root']) if chkf['flags'] else None,
        day_excel=all(re.fullmatch(r'\d\d-[A-Z][a-z]{2} [A-Z][a-z]{2}', d) for d in days),
    )
    with _CLOCK:
        _CACHE.clear(); _CACHE[key] = res
    return _with_now(cfg, folder, res)
