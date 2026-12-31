"""The library of one plan (docs/tasks/README.md, T022, T023; R15 to R18, R21): the files of 10_TX_Library that the confirmed projects
change, written once into <folder>/library, which the engine reads in place of the library's own (env PLAN_LIBRARY, parts_source.file).

For a model with a confirmed project in use the drawing is the whole of its sheet parts: every laser row of today's data, and every sheet
that the saw cuts there, goes out, and the confirmed parts come in with their own shape, thickness, material and count. Its profiles and fins
stay today's data's. 10_TX_Library itself is only read. With no project in use nothing is written and every build is as before."""
import csv, functools, importlib.util, json, math, os, re, shutil
import pandas as pd
from . import projects
from .common import APP_DIR, read_csv

NAME = 'library'                                    # in a plan's folder
SOURCES = 'projects.json'                           # there: {model: version}
UNDRAWN = 'undrawn.json'                            # there: {model: its assemblies of which no drawn part is cut}
NAMES = 'names.json'                                # there: how a part was called before, parts_source.renamed
PARTS, MODELS, SHAPES, INDEX = 'tx_cut_parts.csv', 'tx_models.csv', 'geometry/tx_geometry.json', 'geometry/tx_part_geometry_index.csv'
KIND = 'Drawn part'                                 # parts_source.DRAWN
STOCK = dict(MS='MS HR', SS='SS', GI='GI', AL='Aluminium', ALUZINC='Aluzinc')          # a drawing's material -> the plan's
ESTIMATED = re.compile(r'PARTIAL - \d+ item\(s\) estimated/to confirm')
MISSING = 'PARTIAL - part list missing for some assemblies'
ONLY_DRAWN = 'DRAWING ONLY - its profiles and fins are not planned'
SAG = 0.01                                          # mm: R16


def in_use():
    """{model: the version of its project that the plan reads}, those of today's data left out"""
    try: names = os.listdir(projects.ROOT)
    except FileNotFoundError: return {}
    use = {m: projects._project(m).get('use') for m in sorted(names) if projects.MODEL.fullmatch(m)}
    return {m: v for m, v in use.items() if v}


def model_ids(rows, folder=None):
    """library.model_ids with the models that only a confirmed project names: those in use now, or those that the plan in `folder` was made from"""
    return {**{m: dict(model_id=m, status=ONLY_DRAWN) for m in (in_use() if folder is None else sources(folder))}, **rows}


@functools.lru_cache(maxsize=None)
def _parts_source():
    spec = importlib.util.spec_from_file_location('_project_parts_source', os.path.join(APP_DIR, 'engine', 'plan_build', 'plan', 'parts_source.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def statuses(cfg, folder=None):
    """{model: status} of the drawn models as a plan made now says it, or as the plan in `folder` did"""
    if folder is not None:
        d = of_plan(folder); return {r['model_id']: r['status'] for r in read_csv(os.path.join(d, MODELS))[1] if r['model_id'] in sources(folder)} if d else {}
    use = in_use()
    if not use: return {}
    cols, rows, lists = _rows(cfg, use); return _statuses(cols, rows, read_csv(_home(cfg, MODELS))[1], lists)


def _statuses(cols, rows, models, lists):
    """the sizes that the library estimates are its sheet parts', which come from the drawing now. An assembly without a part list, by the
    build's own rule (parts_source.listed: its units are said as not planned, and the release check looks for that), is a list missing"""
    have, was = _parts_source().listed(pd.DataFrame([r for r in rows if r['model_id'] in lists], columns=cols), set(lists)), {r['model_id']: r['status'] for r in models}
    lacks = lambda m, x: _undrawn(x) or any((m, g) not in have for g in projects.GROUPS)
    return {m: ONLY_DRAWN if m not in was else MISSING if lacks(m, x) else 'COMPLETE' if ESTIMATED.fullmatch(was[m]) else was[m] for m, x in lists.items()}


def _undrawn(x):
    """the assemblies whose sheet parts a confirmed list does not cut though today's data has them"""
    return [g for g in projects.GROUPS if g in x['missing'] or any(p['group'] == g for p in x['parts']) and not any(p['group'] == g and p['machine'] != 'none' for p in x['parts'])]


def _home(cfg, name): return os.path.join(cfg['library_root'], '10_TX_Library', name)


def _rows(cfg, use, drafts=None):
    """-> the columns and the rows of the cut parts with the drawn models' sheet parts in place of today's, and the confirmed lists"""
    cols, rows = read_csv(_home(cfg, PARTS)); lists = {m: (drafts or {}).get(m) or projects._load(projects._at(m, v, 'confirmed.json')) for m, v in use.items()}
    rows = [r for r in rows if r['model_id'] not in use or not projects.sheet_part(r)]
    for m, x in lists.items():
        for p in x['parts']:
            if p['machine'] == 'none': continue
            stock = STOCK[p['material']]; t, a, b = p['thickness'], p['length'], p['width']; laser = p['machine'] == 'laser'
            rows.append(dict(part_id=_id(m, x, p), model_id=m, plan_group=p['group'], design_code=m, assembly=p['assembly'] or p['group'], part_name=_called(p),
                             size_text=f'{t:g} x {b:g} x {a:g}' + ('' if laser else f' {stock}'), thk_mm=t, L_mm=a, W_mm=b, area_mm2=p['area'], material=stock, qty_per_assy=p['pieces'], qty_per_unit=p['pieces'], kind=KIND,
                             machine='Bodor laser' if laser else 'Saw / manual', in_cut_set='Yes', source=f"project drawing, version {x['version']}", drawing='', confidence='High'))
    return cols, rows, lists


def _id(m, x, p): return f"{m}-D{x['version']}-{p['thickness']:g}{p['material']}{p['number']}"


def stamp():
    """changes when a build would read other parts"""
    return tuple(in_use().items())


def of_plan(folder):
    """a plan's own library folder, None for a plan that reads today's data alone"""
    d = os.path.join(folder, NAME); return d if os.path.isdir(d) else None


def above(d):
    """the plan folder that an output folder of it stands in (<plan>/_run/out), None where none has a library of its own"""
    d = os.path.abspath(d)
    for _ in range(4):
        if of_plan(d): return d
        d = os.path.dirname(d)


def sources(folder, name=SOURCES):
    """{model: version} a plan was made from; name=UNDRAWN: {model: [assembly without a drawn part]}"""
    return projects._load(os.path.join(folder, NAME, name), {})


def drawings(folder, models):
    """[{model, version, use, undrawn}] of a plan's models: the version of the project it was made from and the one in use now, None =
    today's data; its assemblies whose sheet parts the drawing does not show, so the plan does not cut them; loose: pieces cut ahead
    under a name that the plan does not have, which it may cut again (plan.py; said of a model with a project, in use or not).
    Empty where no drawing plays a part: the plan reads none and none of its models has one in use."""
    was, now, not_drawn = sources(folder), in_use(), sources(folder, UNDRAWN); loose = projects._load(os.path.join(folder, 'cut_loose.json'), {})
    loose = {m: loose[m] for m in models if loose.get(m) and projects._versions(m)}
    return [dict(model=m, version=was.get(m), use=now.get(m), undrawn=not_drawn.get(m, []), loose=loose.get(m, 0)) for m in models] if any(m in was or m in now or m in loose for m in models) else []


def write(cfg, folder, like=None, drafts=None):
    """-> <folder>/library for the projects in use now, None when there is none. like: the plan folder whose sources it keeps (its nesting).
    drafts: {model: projects.draft} laid as they stand, for a trial alone (R23): no plan is ever written with them"""
    out = os.path.join(folder, NAME); home = functools.partial(_home, cfg)
    if like is not None:
        if not of_plan(like): return None
        shutil.copytree(of_plan(like), out); return out
    use = in_use() | {m: x['version'] for m, x in (drafts or {}).items()}
    if not use: return None
    cols, rows, lists = _rows(cfg, use, drafts)
    os.makedirs(os.path.join(out, 'geometry'))
    undrawn = {m: _undrawn(x) for m, x in lists.items()}
    icols, index = read_csv(home(INDEX)); mcols, models = read_csv(home(MODELS))
    with open(home(SHAPES), encoding='utf-8') as f: shapes = json.load(f)
    index = [r for r in index if r['model_id'] not in use]
    status = _statuses(cols, rows, models, lists); known = {r['model_id'] for r in models}
    models = [r | dict(status=status.get(r['model_id'], r['status'])) for r in models] + [dict(model_id=m, status=s) for m, s in status.items() if m not in known]
    for m, x in lists.items():
        for p in x['parts']:
            if p['machine'] != 'laser': continue
            id, stock, t, a, b = _id(m, x, p), STOCK[p['material']], p['thickness'], p['length'], p['width']
            shapes[id] = o = shape(p)
            index.append(dict(part_id=id, model_id=m, plan_group=p['group'], design_code=m, part_name=p['label'], thk_mm=t, material=stock, lib_L_mm=a, lib_W_mm=b, lib_confidence='High', geom_id=id, geom_L_mm=o['bbox'][0], geom_W_mm=o['bbox'][1],
                              net_area_mm2=o['net_area_mm2'], gross_area_mm2=o['gross_area_mm2'], n_holes=p['holes'], match_method='project', geometry_confidence='High'))
    for name, c, rs in ((PARTS, cols, rows), (INDEX, icols, index), (MODELS, mcols, models)): _write(os.path.join(out, name), c, rs)
    with open(os.path.join(out, SHAPES), 'w', encoding='utf-8', newline='\n') as f: f.write(json.dumps(shapes))          # dumps: many times quicker than dump
    with open(os.path.join(out, SOURCES), 'w', encoding='utf-8', newline='\n') as f: json.dump(use, f)
    with open(os.path.join(out, NAMES), 'w', encoding='utf-8', newline='\n') as f: json.dump(_names({m: v for m, v in use.items() if m not in (drafts or {})}), f, ensure_ascii=False)
    with open(os.path.join(out, UNDRAWN), 'w', encoding='utf-8', newline='\n') as f: json.dump({m: g for m, g in undrawn.items() if g}, f)
    return out


def _called(p):
    """a drawn part's name in the plan. A saw part carries its size, as the plan writes it by itself behind a laser part's name"""
    return p['label'] + ('' if p['machine'] == 'laser' else f" ({round(p['length'])}×{round(p['width'])})")


def _names(use):
    """[[model, a part under its name in another version, the same part in this plan]]: the pieces of it that were cut ahead carry the name
    of the plan that cut them. The same part has the same thickness, material, assembly and shape, holes and all, and is one alone on
    either side. The names of today's data are left out on purpose: its plan may have cut a row in the thickness or material of the ERP, so
    the plan says how many pieces it may cut again (`loose`), and a person decides."""
    out = []; same = lambda p: (p['thickness'], p['material'], p['group'], projects._shape(p['key']), sorted((e['id'], e['how']) for e in p.get('erased', ())))
    side = lambda p: dict(group=p['group'], name=_called(p), L=p['length'], W=p['width'], laser=p['machine'] == 'laser')
    for m, target in use.items():
        lists = {v: [p for p in x['parts'] if p['machine'] != 'none'] for v in projects._versions(m) if (x := projects._load(projects._at(m, v, 'confirmed.json')))}; now = lists.pop(target)
        for old in lists.values():
            for p in old:
                to = [q for q in now if same(q) == same(p)]
                if len(to) == 1 and sum(same(q) == same(p) for q in old) == 1: out.append([m, side(p), side(to[0])])
    return out


def _write(path, cols, rows):
    with open(path, 'w', encoding='utf-8', newline='') as f: w = csv.DictWriter(f, cols, restval='', lineterminator='\n'); w.writeheader(); w.writerows(rows)


# ---------------------------------------------------------------- a drawn outline as the library holds one: points from 0, 0, its long side along x

def shape(p):
    outer, holes, circles = _points(p['outline']), [], []
    for c in p['inside']:
        if len(c) == 1 and c[0][0] == 'C': circles.append(c[0][1:])
        else: holes.append(_points(c))
    turn = _turn(outer, p['length'], p['width']); cos, sin = math.cos(turn), math.sin(turn); f = lambda q: (q[0] * cos - q[1] * sin, q[0] * sin + q[1] * cos)
    outer = [f(q) for q in outer]; x0, y0 = min(q[0] for q in outer), min(q[1] for q in outer); g = lambda q: [round(q[0] - x0, 3), round(q[1] - y0, 3)]      # to the box's own 0.001 mm: two frames laid edge to edge by their boxes touch
    outer = [g(q) for q in outer]; w, h = max(q[0] for q in outer), max(q[1] for q in outer)
    return dict(drawn=True, bbox=[round(w, 3), round(h, 3)], outer=outer, holes=[[g(f(q)) for q in c] for c in holes], letters=[[g(f(q)) for q in _points(c)] for c in p.get('letters', [])], marks=[[g(f(q)) for q in _points(c)] for c in p.get('marks', [])], circles=[[*g(f((x, y))), r] for x, y, r in circles], net_area_mm2=p['area'], gross_area_mm2=round(w * h, 1), used_by_parts=1)


def _points(contour):
    """a contour of lines and arcs -> its corners, an arc as chords no further than SAG from it, even and enough of them for the export to
    find the arc again (nest_lines.contour)"""
    out = []
    for c in contour:
        if c[0] == 'L': out.append((c[1], c[2])); continue
        x, y, r = c[1:4]; a, b, back = (0, 360, 0) if c[0] == 'C' else c[4:7]
        sweep = (b - a) % 360 or 360; step = math.degrees(2 * math.acos(1 - SAG / r)) if r > SAG else 90
        n = max(4, math.ceil(sweep / min(step, 24))); at = [math.radians(a + sweep * k / n) for k in range(n)] if not back else [math.radians(a + sweep * (n - k) / n) for k in range(n)]
        out += [(x + r * math.cos(t), y + r * math.sin(t)) for t in at]
    return out


def _turn(pts, length, width):
    """the angle that lays an outline along its own length and width: it may stand slanted on the drawing"""
    pts = sorted(set(pts)); hull = []
    for run in (pts, pts[::-1]):
        part = []
        for q in run:
            while len(part) > 1 and (part[-1][0] - part[-2][0]) * (q[1] - part[-2][1]) <= (part[-1][1] - part[-2][1]) * (q[0] - part[-2][0]): part.pop()
            part.append(q)
        hull += part[:-1]

    def off(t):
        c, s = math.cos(t), math.sin(t); xs, ys = [q[0] * c - q[1] * s for q in hull], [q[0] * s + q[1] * c for q in hull]
        return round(abs(max(xs) - min(xs) - length) + abs(max(ys) - min(ys) - width), 2)
    turns = [0.0, math.pi / 2] + [-math.atan2(b[1] - a[1], b[0] - a[0]) + k for a, b in zip(hull, hull[1:] + hull[:1]) for k in (0, math.pi / 2)]
    return min(turns, key=off)                      # the first of equals: as drawn where that fits
