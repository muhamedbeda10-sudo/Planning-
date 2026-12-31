"""The library of one plan (docs/tasks/README.md, T022, T023; R15 to R18, R21): the files of 10_TX_Library that the confirmed projects
change, written once into <folder>/library, which the engine reads in place of the library's own (env PLAN_LIBRARY, parts_source.file).

For a model with a confirmed project in use the drawing is the whole of its sheet parts: every laser row of today's data, and every sheet
that the saw cuts there, goes out, and the confirmed parts come in with their own shape, thickness, material and count. Its profiles and fins
stay today's data's. 10_TX_Library itself is only read. With no project in use nothing is written and every build is as before.

A drawing that was uploaded and is not confirmed gives one thing (Beda 31-12: a cutting file goes straight into the machine): the shape of
the parts of today's data that have no sure one (outlines), its own model's first, then those of other models that draw the part alike. The
same for a part whose own drawing shows another shape than today's data has (a top plate without its bushing bolts' holes): the drawing wins
(D042), and where it does not say which shape it is, the part has no sure one. No count, thickness, size or name changes by it."""
import csv, functools, hashlib, importlib.util, json, math, os, re, shutil
from collections import defaultdict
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
LENT = ('uploaded drawing', 'drawings of other models')          # match_method of a shape that no confirmed project gave
UNLIKE = 'not as it is drawn'                        # match_method of a shape of today's data that a drawing does not bear out: it is not sure
DESIGN = ('cut_size', 'view_size', 'cut_block', 'drawing_view', 'label_cut')          # match_method of a shape read from a model's design drawing, which others share
SAG = 0.01                                          # mm: R16
OUTLINES = 'outlines.json'                          # there: {model: the version whose drawing gave shapes to parts of today's data}
SURE, CLOSE = 0.5, 1.0                              # mm: a library drawing is a part's own up to SURE off its size (nest_dxf.SIZE_TOL_MM), an uploaded one up to CLOSE (nest_dxf.READ_TOL_MM)
SAME_HOLE = 0.1                                     # mm: and their round holes have one radius
ALIKE = 0.5                                         # mm: two drawn parts are one shape when no line of one is further from the other's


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
    return (*in_use().items(), *((m, v, *projects.sign(m, v)) for m, v in _read_models().items()), *sorted(_out_of_use()))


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
        if of_plan(like): shutil.copytree(of_plan(like), out)
        return _outlined(cfg, folder)
    use = in_use() | {m: x['version'] for m, x in (drafts or {}).items()}
    if not use: return _outlined(cfg, folder)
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
    return _outlined(cfg, folder)


# ---------------------------------------------------------------- a drawing that is not confirmed gives the shapes that today's data lacks

def _read_models():
    """{model: the newest version of its drawing} of the models that the plan reads from today's data. Not one whose project a person took out of use"""
    try: names = os.listdir(projects.ROOT)
    except FileNotFoundError: return {}
    return {m: vs[-1] for m in sorted(names) if projects.MODEL.fullmatch(m) and projects._project(m).get('use') is None and (vs := projects._versions(m))}


def _outlined(cfg, folder):
    """the shapes of the uploaded drawings put into <folder>/library -> the library folder of the plan, None when it has none. Asked again at the
    nesting of a plan that was built before the drawing came: a shape changes no count, so the plan stays what it was"""
    d = of_plan(folder); own = sources(folder); now = _read_models(); every = in_use() | now; again = bool(d) and os.path.exists(os.path.join(d, OUTLINES))
    if not every and not again: return d
    at = lambda name: os.path.join(d, name) if d and os.path.exists(os.path.join(d, name)) else _home(cfg, name)
    icols, index = read_csv(at(INDEX))
    if again:                                       # what an earlier version or another model gave goes out first: a corrected drawing is read anew
        lent = {r['part_id'] for r in index if r['match_method'] in (*LENT, UNLIKE)}
        index = [r for r in index if r['part_id'] not in lent] + [r for r in read_csv(_home(cfg, INDEX))[1] if r['part_id'] in lent]
    with open(at(SHAPES), encoding='utf-8') as f: shapes = {k: o for k, o in json.load(f).items() if not o.get('read')}
    got, unlike = outlines(read_csv(at(PARTS))[1], index, {m: _drawn(cfg, m, v) for m, v in every.items()}, leave=set(own) | _out_of_use(), shapes=shapes)
    if not got and not unlike and not again: return d
    taken, add = {row['part_id'] for row, *_ in got}, []
    index = [r | dict(geometry_confidence='Medium', match_method=UNLIKE) if r['part_id'] in unlike else r for r in index]
    for row, p, of in got:
        m = row['model_id']; o = shape(p); id = f"{row['part_id']}-O{hashlib.sha256(json.dumps([o[k] for k in ('outer', 'holes', 'letters', 'marks', 'circles')]).encode()).hexdigest()[:8]}"          # by what it is: the same shape in a later drawing keeps its name, and with it a nest that a hand made
        shapes[id] = o = o | dict(drawn=False, read=True) | (dict(of=of) if of[0] != m else {})
        add.append(dict(part_id=row['part_id'], model_id=m, plan_group=row['plan_group'], design_code=row['design_code'], part_name=row['part_name'], thk_mm=row['thk_mm'], material=row['material'], lib_L_mm=row['L_mm'], lib_W_mm=row['W_mm'], lib_confidence=row.get('confidence', ''),
                        geom_id=id, geom_L_mm=o['bbox'][0], geom_W_mm=o['bbox'][1], net_area_mm2=o['net_area_mm2'], gross_area_mm2=o['gross_area_mm2'], n_holes=p['holes'], match_method=LENT[of[0] != m], geometry_confidence='High'))
    out = os.path.join(folder, NAME); os.makedirs(os.path.join(out, 'geometry'), exist_ok=True)
    for name in (PARTS, MODELS):
        if not os.path.exists(os.path.join(out, name)): shutil.copyfile(_home(cfg, name), os.path.join(out, name))
    _write(os.path.join(out, INDEX), icols, add + [r for r in index if r['part_id'] not in taken])
    with open(os.path.join(out, SHAPES), 'w', encoding='utf-8', newline='\n') as f: f.write(json.dumps(shapes))
    with open(os.path.join(out, OUTLINES), 'w', encoding='utf-8', newline='\n') as f: json.dump({m: every[m] for m in sorted({m for *_, of in got for m in of})}, f)
    return out


_DRAWN = {}                                         # {(root, model): (what it was read from, its settled parts)}


def _out_of_use():
    """the models whose project a person took out of use: they read today's data as it is"""
    try: return {m for m in os.listdir(projects.ROOT) if projects.MODEL.fullmatch(m) and projects._project(m).get('use') == 0}
    except FileNotFoundError: return set()


def _drawn(cfg, model, version):
    """the parts of a drawing, `asked` on those whose shape or thickness is not settled: a shape is never taken from them. None: it could not be read"""
    projects.rows(cfg); k = (projects.ROOT, model); now = (version, projects.sign(model, version), projects._DATA['sign'])          # many drawings are asked again and again
    if (_DRAWN.get(k) or [None])[0] != now:
        try: done = projects._load(projects._at(model, version, 'confirmed.json')); x = done or projects._look(cfg, model, version)
        except (OSError, ValueError, KeyError) as e: print(f'The drawing of {model} could not be read, its shapes are left out: {type(e).__name__}: {e}'); x = None          # one damaged file stops no other model's plan
        asked = _asked(x) if x else (); under = {p['key']: {q and q[0] for q in (p.get('column'), p.get('nearest'))} for p in projects._all(x['found'])} if x and 'found' in x else {}
        _DRAWN[k] = now, x and [p | dict(asked=not p['thickness'] or p['key'] in asked, under=under.get(p['key'])) for p in x['parts']]
    return _DRAWN[k][1]


def _asked(x):
    """the parts whose shape or thickness a question of the drawing still touches: a hole or a cut may be missing in what was read"""
    out = set(); over = lambda a, b: a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]
    for q in x.get('questions', ()):
        if q['kind'] == 'title': return {p['key'] for p in x['parts']}
        if q['kind'] in ('gap', 'defect'): out |= {p['key'] for p in x['parts'] for it in q['items'] if over(p['box'], it['box'])}
        elif q['kind'] in ('opened', 'mark', 'thickness', 'no_heading'): out |= {it['part'] for it in q['items']}
    return out


def outlines(parts, index, drawn, leave=(), shapes=None):
    """[(row of today's data, the drawn part that is its shape, [the models whose drawings have it])]: the laser parts that have no sure drawing,
    and those whose shape in today's data (shapes) is not the one that their own drawing has; and the parts of the second kind, which are not sure any more.
    drawn: {model: its settled parts}. Taken where one shape alone of the model's own drawing has the part's thickness and size. Where that
    drawing has nothing of the size, or there is none, the shape of the other models, if two or more have the size in that thickness and
    all draw it alike. Two shapes that fit, the size in another thickness, a question that is
    open on it, or an area that is not the data's: none, it stays open. leave: models that are not looked at"""
    has = defaultdict(list); unlike, wrong, right, alone = set(), set(), set(), []; own = lambda r, a, b: (projects._number(r[a]), projects._number(r[b])); out, seen = [], {}
    every = defaultdict(list)
    for r in index: every[r['part_id']].append((own(r, 'geom_L_mm', 'geom_W_mm'), r))
    for p, rs in every.items(): has[p] = [x for x in rs if x[1]['geometry_confidence'].startswith('High')]
    for r in parts:
        m, size, t = r['model_id'], own(r, 'L_mm', 'W_mm'), projects._number(r['thk_mm'])
        if m in leave or not projects._of_laser(r) or not r['in_cut_set'].strip().startswith('Yes') or None in size or not t or drawn.get(m, ()) is None: continue
        mine = [q for p in drawn.get(m, ()) for q in [_laid(p, size)] if q]; sure = [i for g, i in has[r['part_id']] if _alike(g, size, SURE)]
        area = projects._number(r.get('area_mm2')); filled = lambda q: not area or abs(area - q['area']) <= projects.SAME_AREA * area          # another area says another part, whatever its size (projects._fits)
        thick = lambda p: any(v is None or abs(v - t) < 1e-6 for v in ([p['thickness']] if p['thickness'] else p.get('under') or [None]))          # one whose thickness is asked counts with the headings above and nearest to it, one under none with any
        if sure:                                        # a shape today's data is sure of stays, unless the model's own drawing has the part in another
            shown, ids = [q for q in mine if thick(q) and _alike((q['length'], q['width']), size, SURE) and ('row' not in q.get('answered', ()) or q.get('row') == r['part_id'])], {i.get('geom_id') for i in sure}          # not what a person said another part is
            shown = [q for q in shown if 'row' in q.get('answered', ())] or shown
            if not shapes or not shown: alone.append((r['part_id'], sure)); continue
            group = [x for x in parts if x['model_id'] == m and projects._of_laser(x) and x['in_cut_set'].strip().startswith('Yes') and projects._number(x['thk_mm']) == t and _alike(own(x, 'L_mm', 'W_mm'), size, SURE)]
            data = {i.get('geom_id') for x in group for g, i in every[x['part_id']] if _alike(g, size, SURE) and i.get('geom_id') in shapes}; settled = [q for q in shown if not q.get('asked')]          # a hole that was not read may be what makes the two alike
            if any(_as_drawn(shapes[g], q) for g in ids for q in settled) and all(any(_as_drawn(shapes[g], q) for g in data) for q in shown): right |= ids; continue          # each shape drawn is some part's: one left over is the shape of a part that has another today
            unlike.add(r['part_id']); wrong |= {g for g in ids if not any(_as_drawn(shapes[g], q) for q in shown)}
            if len(group) > 1 and any(q.get('row') != r['part_id'] for q in shown): continue          # it may be the other part's
            mine = shown
        fit = [q for q in mine if thick(q) and filled(q)]
        fit = [q for q in fit if q.get('row') == r['part_id'] and 'row' in q.get('answered', ())] or fit                  # a person said which one it is
        if fit:
            if not any(q.get('asked') for q in fit) and _one_shape(fit): out.append((r, fit[0], [m]))
            continue
        if mine: continue
        k = (*sorted(size), t)
        if k not in seen:
            others = [(o, q) for o, ps in drawn.items() for p in ps or () if thick(p) for q in [_laid(p, size)] if q]
            seen[k] = (others[0][1], sorted({o for o, _ in others})) if len({o for o, _ in others}) > 1 and not any(q.get('asked') for _, q in others) and _one_shape([q for _, q in others]) else None
        if seen[k] and filled(seen[k][0]): out.append((r, *seen[k]))
    # a shape of a design drawing that one model's own drawing goes against, and none bears out, is not sure in the models that show none either
    unlike |= {p for p, sure in alone if any(i.get('geom_id') in wrong - right and i['match_method'] in DESIGN for i in sure)}
    return _of_twins(out, parts), unlike


def _norm(name): return re.sub('[^a-z0-9]', '', re.sub(r'^\s*\((\d[^)]*)\)\s*(\S.*)$', r'\2 (\1)', name).lower())          # nesting.norm, held to it by a test


def _of_twins(got, parts):
    """without the shapes of parts that the plan cannot tell apart, one name, thickness and size in a model (nesting.Library._serves), unless all of them have one shape"""
    k = lambda r: (r['model_id'], _norm(r['part_name']), projects._number(r['thk_mm']), *sorted(projects._number(r[c]) or 0 for c in ('L_mm', 'W_mm'))); have, all_ = defaultdict(list), defaultdict(int)
    for r, p, _ in got: have[k(r)].append(p)
    for r in parts:
        if projects._of_laser(r) and r['in_cut_set'].strip().startswith('Yes') and k(r) in have: all_[k(r)] += 1
    good = {x for x, ps in have.items() if len(ps) >= all_[x] and _one_shape(ps)}
    return [g for g in got if k(g[0]) in good]


def _one_shape(ps):
    """the drawn parts are one shape: their lines lie on one another, turned or turned over (a flat part is the same from its back)"""
    if len(ps) == 1: return True
    n, round_, first = _lines(shape(ps[0]))
    return all(k == n and all(abs(x - y) <= SAME_HOLE for x, y in zip(r, round_)) and _on(g, first) for k, r, g in (_lines(shape(p)) for p in ps[1:]))


def _as_drawn(o, p):
    """a shape of today's data is what the drawing has: as many holes, and every line where it is drawn. Today's data has a letter among its holes or not at all, and no marks"""
    d = shape(p); a, ra, g = _lines(dict(o, letters=[], marks=[]))
    for letters in ([], d['letters']):
        b, rb, h = _lines(dict(d, holes=[*d['holes'], *letters], letters=[], marks=[]))
        if a[0] == b[0] and (a[3] != b[3] or all(abs(x - y) <= SAME_HOLE for x, y in zip(ra, rb))) and _on(h, g): return True
    return False


def _lines(o):
    """how many contours of each kind a shape has, the radii of its round holes, and its lines about its middle"""
    from shapely import MultiLineString, affinity
    a, b = o['bbox']; rings = [o['outer'], *o['holes'], *([(x + r * math.cos(k * math.pi / 32), y + r * math.sin(k * math.pi / 32)) for k in range(64)] for x, y, r in o['circles'])]
    cut = [*rings, *o['letters'], *o['marks']]
    return (len(rings), len(o['letters']), len(o['marks']), len(o['circles'])), sorted(r for *_, r in o['circles']), affinity.translate(MultiLineString([[*q, q[0]] for q in cut]).segmentize(max(a, b) / 100), -a / 2, -b / 2)          # measured along the lines, not at their corners alone


def _on(g, first):
    """the lines lie on those of the first and the other way round, turned or turned over: no corner further than ALIKE from the other's lines"""
    import shapely
    from shapely import affinity
    near = lambda a, b: bool(shapely.dwithin(a, shapely.points(shapely.get_coordinates(b)), ALIKE).all()); shapely.prepare(first)          # as shapely's hausdorff_distance <= ALIKE, a hundred times quicker
    for h in (g, affinity.scale(g, -1, 1, origin=(0, 0))):
        for turn in (0, 90, 180, 270):
            t = affinity.rotate(h, turn, origin=(0, 0))
            if near(first, t):
                shapely.prepare(t)
                if near(t, first): return True
    return False


def _laid(p, size):
    """the part as one of this size, None where it has another: the data has a shape's box as it is drawn, which is not its least rectangle where that lies slanted"""
    b = p['box']; drawn = sorted((b[2] - b[0], b[3] - b[1]), reverse=True)
    return next((p | dict(length=a, width=w) for a, w in ((p['length'], p['width']), drawn) if _alike((a, w), size, CLOSE)), None)


def _alike(a, b, off): return None not in (*a, *b) and all(abs(x - y) <= off for x, y in zip(sorted(a), sorted(b)))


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
